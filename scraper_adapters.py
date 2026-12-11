"""Read XsCRAPERsX catalogs as data and route them through HIVE's transport."""
import ast
from hashlib import sha256
import os
from pathlib import Path
import posixpath
from urllib.parse import unquote, urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from storage import IntakeError


LEGACY = {
    "xs-docs": ("Curated documentation", "auto_download_docs/auto_download_docs.py", "catalog"),
    "xs-crawl": ("Documentation crawler", "recursive_crawler/1recursive_crawler.py", "catalog"),
    "xs-books": ("Gutenberg fixed books", "old_books_scraper/old_books_scraper.py", "catalog"),
    "xs-holy": ("Religious texts catalog", "holy_scraper/HolyScraper.py", "catalog"),
    "xs-holy-output": ("Collected religious texts", "holy_scraper/HolyScraper.py", "existing output"),
    "xs-gallery": ("Collected gallery images", "gallery_scraper/scrape.py", "existing output"),
    "xs-music-bulk": ("Collected bulk music links", "bulk_musicvideo_find/bulk-musicvideo-find.py", "existing output"),
    "xs-music": ("Collected single music links", "musicvideo-find.py", "existing output"),
}
OUTPUT_PATTERNS = {"xs-holy-output": "*.txt", "xs-gallery": "*.jpg",
                   "xs-music-bulk": "folder_video_links.txt", "xs-music": "library_links.txt"}


def script_bytes(kind):
    base = Path(os.getenv("HIVE_SCRAPER_ROOT", Path(__file__).resolve().parent.parent / "XsCRAPERsX"))
    with (base / LEGACY[kind][1]).open("rb") as stream:
        data = stream.read(131073)
    if len(data) > 131072:
        raise IntakeError(413, "Scraper catalog script exceeds the size limit")
    return data


def registry():
    entries = [
        {"kind": kind, "name": name, "mode": "native", "version": "0.2", "available": True}
        for kind, name in (("folder", "Local folder"), ("git", "Local Git"),
                           ("github", "GitHub"), ("website", "Web page"))
    ]
    for kind, (name, script, mode) in LEGACY.items():
        catalog = []
        try:
            if mode == "catalog":
                config = adapter_config(kind, "all")
                version = config["version"]
                catalog = [item["label"] for item in config["entries"]]
            else:
                version = sha256(script_bytes(kind)).hexdigest()
        except (OSError, ValueError, SyntaxError, TypeError, KeyError):
            version = None
        entries.append({"kind": kind, "name": name, "script": script, "version": version,
                        "mode": mode, "available": version is not None, "catalog": catalog})
    return entries


def settings(kind, fields):
    data = script_bytes(kind)
    result = {}
    for node in ast.parse(data).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            key = node.targets[0].id
            if key in fields:
                result[key] = ast.literal_eval(node.value)
    if result.keys() != fields:
        raise IntakeError(400, "Scraper catalog is missing a required literal setting")
    return result, sha256(data).hexdigest()


def adapter_config(kind, selection):
    if kind == "xs-docs":
        values, version = settings(kind, {"DOC_URLS"})
        entries = [{"label": key, "url": url} for key, url in values["DOC_URLS"].items()]
    elif kind == "xs-books":
        values, version = settings(kind, {"GUTENBERG_FIXED_IDS", "GUTENBERG_TXT_URL"})
        entries = [{"label": key, "url": values["GUTENBERG_TXT_URL"].format(id=int(book))}
                   for key, book in values["GUTENBERG_FIXED_IDS"].items()]
    elif kind == "xs-holy":
        values, version = settings(kind, {"TANZIL_TEXTS", "SACRED_TEXTS_BOOKS"})
        entries = [{"label": key, "url": url} for key, url in values["TANZIL_TEXTS"].items()]
        entries.extend({"label": key, "url": url, "depth": 1,
                        "stay_under": posixpath.dirname(urlsplit(url).path)}
                       for key, url in values["SACRED_TEXTS_BOOKS"].items())
    else:
        values, version = settings(kind, {"START_URLS", "MAX_DEPTH"})
        entries = [{"label": row["url"], **row, "depth": min(2, max(0, int(values["MAX_DEPTH"])))}
                   for row in values["START_URLS"]]
    selected = [entry for entry in entries if selection in {"all", entry["label"], entry["url"]}]
    if not selected:
        raise IntakeError(400, "Choose a URL or label from the scraper catalog, or use all")
    return {"entries": selected, "version": version}


def approved_fetch(url, limit, scope=None, robots_cache=None):
    from source_network import public_get

    parsed = urlsplit(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    cache = robots_cache if robots_cache is not None else {}

    def check_scope(address):
        target = urlsplit(address)
        if (target.scheme, target.netloc) != (parsed.scheme, parsed.netloc):
            raise IntakeError(403, "Cross-origin collector redirect blocked")
        path = posixpath.normpath(unquote(target.path))
        if scope and path != scope.rstrip("/") and not path.startswith(scope.rstrip("/") + "/"):
            raise IntakeError(403, "URL is outside the approved collection path")

    def check(address):
        check_scope(address)
        if origin not in cache:
            parser = RobotFileParser()
            try:
                _, _, raw = public_get(origin + "/robots.txt", 256_000, validate=check_robots)
                parser.parse(raw.decode("utf-8", errors="replace").splitlines())
            except FileNotFoundError:
                parser.parse([])
            cache[origin] = parser
        if not cache[origin].can_fetch("HIVE", address):
            raise IntakeError(403, "robots.txt excludes this resource")

    def check_robots(address):
        target = urlsplit(address)
        if (target.scheme, target.netloc) != (parsed.scheme, parsed.netloc):
            raise IntakeError(403, "Cross-origin robots redirect blocked")

    return public_get(url, limit, validate=check)


def catalog_items(config, limits, cached):
    from collections import deque
    from bs4 import BeautifulSoup
    from source_network import remote_name

    robots = {}
    queue = deque((entry["url"], entry, 0) for entry in config["entries"][:limits["items"]])
    discovered = {url for url, _, _ in queue}
    while queue:
        url, entry, depth = queue.popleft()
        scope = entry.get("stay_under")
        previous = cached(url)
        try:
            actual, mime, content = previous or approved_fetch(url, limits["file"], scope, robots)
            name = remote_name(actual, mime)
        except (IntakeError, FileNotFoundError) as exc:
            yield url, None, None, None, str(exc)
            continue
        yield url, name, mime, content, None
        if mime != "text/html" or depth >= entry.get("depth", 0):
            continue
        root = urlsplit(entry["url"])
        for link in BeautifulSoup(content, "html.parser").find_all("a", href=True):
            candidate = urldefrag(urljoin(actual, link["href"])).url
            parsed = urlsplit(candidate)
            path = posixpath.normpath(unquote(parsed.path))
            if ((parsed.scheme, parsed.netloc) != (root.scheme, root.netloc)
                    or not scope or not (path == scope.rstrip("/") or path.startswith(scope.rstrip("/") + "/"))
                    or Path(path).suffix.lower() not in {"", ".htm", ".html"}):
                continue
            if candidate not in discovered and len(discovered) < limits["items"]:
                discovered.add(candidate)
                queue.append((candidate, entry, depth + 1))
