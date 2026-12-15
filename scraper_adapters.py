"""Read XsCRAPERsX catalogs as data and route them through HIVE's transport."""
import ast
from hashlib import sha256
import os
from pathlib import Path
import posixpath
import re
from time import sleep
from urllib.parse import quote, unquote, urldefrag, urlencode, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from storage import IntakeError


LEGACY = {
    "xs-docs": ("Curated documentation", "auto_download_docs/auto_download_docs.py", "catalog"),
    "xs-crawl": ("Documentation crawler", "recursive_crawler/1recursive_crawler.py", "catalog"),
    "xs-books": ("Gutenberg fixed books", "old_books_scraper/old_books_scraper.py", "catalog"),
    "xs-holy": ("Religious texts catalog", "holy_scraper/HolyScraper.py", "catalog"),
    "xs-books-topics": ("Gutenberg topic search", "old_books_scraper/old_books_scraper.py", "catalog"),
    "xs-holy-topics": ("Religious texts topic search", "holy_scraper/HolyScraper.py", "catalog"),
    "xs-archive": ("Internet Archive topic search", "old_books_scraper/old_books_scraper.py", "catalog"),
    "xs-gallery-live": ("Live gallery download", "gallery_scraper/scrape.py", "catalog"),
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
        entries = [{"label": key, "url": url, "name": f"{key}.txt", "as_text": True}
                   for key, url in values["TANZIL_TEXTS"].items()]
        entries.extend({"label": key, "url": url, "depth": 1,
                        "stay_under": posixpath.dirname(urlsplit(url).path)}
                       for key, url in values["SACRED_TEXTS_BOOKS"].items())
    elif kind in {"xs-books-topics", "xs-holy-topics"}:
        entries, version = gutendex_entries(kind)
    elif kind == "xs-archive":
        entries, version = archive_entries()
    elif kind == "xs-gallery-live":
        entries, version = gallery_entries(selection)
        return {"entries": entries, "version": version}
    else:
        values, version = settings(kind, {"START_URLS", "MAX_DEPTH"})
        entries = [{"label": row["url"], **row, "depth": min(2, max(0, int(values["MAX_DEPTH"])))}
                   for row in values["START_URLS"]]
    selected = [entry for entry in entries if selection in {"all", entry["label"], entry["url"]}]
    if not selected:
        raise IntakeError(400, "Choose a URL or label from the scraper catalog, or use all")
    return {"entries": selected, "version": version}


def gutendex_entries(kind):
    """One entry per search topic; the scraper's own caps and URL patterns are read as data."""
    if kind == "xs-books-topics":
        values, version = settings(kind, {"GUTENBERG_SEARCH_TOPICS", "MAX_RESULTS_PER_GUTENBERG_TOPIC",
                                          "GUTENDEX_URL", "GUTENBERG_TXT_URL"})
        topics, saved, search = (values["GUTENBERG_SEARCH_TOPICS"], values["MAX_RESULTS_PER_GUTENBERG_TOPIC"],
                                 values["GUTENDEX_URL"])
        checked = saved * 4
    else:
        values, version = settings(kind, {"SEARCH_TOPICS", "MAX_SAVED_PER_TOPIC", "MAX_CHECKED_PER_TOPIC",
                                          "GUTENDEX_SEARCH_URL", "GUTENBERG_TXT_URL"})
        topics, saved, search = values["SEARCH_TOPICS"], values["MAX_SAVED_PER_TOPIC"], values["GUTENDEX_SEARCH_URL"]
        checked = values["MAX_CHECKED_PER_TOPIC"]
    txt = values["GUTENBERG_TXT_URL"]
    if (urlsplit(search).hostname != "gutendex.com" or urlsplit(txt).hostname != "www.gutenberg.org"
            or not isinstance(saved, int) or not isinstance(checked, int)):
        raise IntakeError(400, "Scraper search settings point outside Gutendex and Project Gutenberg")
    entries = [{"label": str(topic), "url": f"{search}?{urlencode({'search': str(topic)})}", "discover": "gutendex",
                "txt_url": txt, "max_saved": max(0, min(50, saved)), "max_checked": max(1, min(200, checked))}
               for topic in topics]
    return entries, version


def archive_entries():
    values, version = settings("xs-archive", {
        "IA_SEARCH_TOPICS", "MAX_RESULTS_PER_IA_TOPIC", "IA_SEARCH_URL", "IA_METADATA_URL",
        "IA_DOWNLOAD_BASE", "IA_PD_INDICATORS"})
    for key in ("IA_SEARCH_URL", "IA_METADATA_URL", "IA_DOWNLOAD_BASE"):
        if urlsplit(values[key]).hostname != "archive.org" or urlsplit(values[key]).scheme != "https":
            raise IntakeError(400, "Scraper search settings point outside archive.org")
    indicators = [str(item).lower() for item in values["IA_PD_INDICATORS"]]
    if not indicators:
        raise IntakeError(400, "Scraper has no public-domain indicators")
    entries = []
    for topic in values["IA_SEARCH_TOPICS"]:
        rows = max(0, min(50, int(values["MAX_RESULTS_PER_IA_TOPIC"])))
        query = urlencode({"q": f"{topic} AND mediatype:texts", "fl[]": "identifier", "rows": rows, "output": "json"})
        entries.append({"label": str(topic), "url": f"{values['IA_SEARCH_URL']}?{query}", "discover": "archive",
                        "metadata_url": values["IA_METADATA_URL"], "download_url": values["IA_DOWNLOAD_BASE"],
                        "indicators": indicators})
    return entries, version


GALLERY_PAGE = re.compile(r'gallery_"(.*?)"\.html')


def gallery_entries(selection):
    """The live gallery address comes from the person; the scraper's own rules decide what it collects."""
    settings_version = sha256(script_bytes("xs-gallery-live")).hexdigest()
    if selection == "all":
        return [], settings_version
    parsed = urlsplit(selection)
    match = GALLERY_PAGE.search(unquote(parsed.path))
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or not match or not match.group(1):
        raise IntakeError(400, 'Expected a gallery address that contains gallery_"<name>".html')
    return [{"label": match.group(1), "url": selection, "discover": "gallery", "name": match.group(1)}], settings_version


def approved_fetch(url, limit, scope=None, robots_cache=None, also_allow=(), patient=False):
    from source_network import public_get

    # Search services such as Gutendex answer slowly, so they get a longer wait than ordinary pages.
    wait = {"deadline_seconds": 60, "io_seconds": 30} if patient else {}

    parsed = urlsplit(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    cache = robots_cache if robots_cache is not None else {}

    def check_scope(address):
        target = urlsplit(address)
        if (target.scheme, target.netloc) != (parsed.scheme, parsed.netloc) and not (
                target.scheme == "https" and parsed.scheme == "https" and target.hostname
                and any(target.hostname.endswith(suffix) for suffix in also_allow)):
            raise IntakeError(403, "Cross-origin collector redirect blocked")
        path = posixpath.normpath(unquote(target.path))
        if scope and path != scope.rstrip("/") and not path.startswith(scope.rstrip("/") + "/"):
            raise IntakeError(403, "URL is outside the approved collection path")

    def check(address):
        check_scope(address)
        if origin not in cache:
            parser = RobotFileParser()
            try:
                _, _, raw = public_get(origin + "/robots.txt", 256_000, validate=check_robots, **wait)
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

    return public_get(url, limit, validate=check, **wait)


def catalog_items(config, limits, cached):
    from collections import deque
    from bs4 import BeautifulSoup
    from source_network import remote_name

    robots = {}
    queue = deque((entry["url"], entry, 0) for entry in config["entries"][:limits["items"]])
    discovered = {url for url, _, _ in queue}
    while queue:
        url, entry, depth = queue.popleft()
        if entry.get("discover"):
            yield from discover_items(entry, limits, cached, robots)
            continue
        scope = entry.get("stay_under")
        previous = cached(url)
        try:
            actual, mime, content = previous or approved_fetch(url, limits["file"], scope, robots)
            if entry.get("as_text") and mime == "application/octet-stream":
                mime = "text/plain"  # Tanzil serves its text files as a generic download
            name = entry.get("name") or remote_name(actual, mime)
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


def fetch_json(url, limits, robots, also_allow=()):
    import json
    for attempt in range(3):
        try:
            _, _, data = approved_fetch(url, 2 * 1024 * 1024, None, robots, also_allow, patient=True)
            break
        except (TimeoutError, OSError) as exc:
            if isinstance(exc, FileNotFoundError) or attempt == 2:
                raise
            sleep(3)
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise IntakeError(400, "Provider returned invalid JSON") from exc


def discover_items(entry, limits, cached, robots):
    """Search a provider, then fetch each hit through the same bounded transport."""
    from source_network import remote_name

    try:
        if entry["discover"] == "gutendex":
            found = gutendex_hits(entry, limits, robots)
        elif entry["discover"] == "archive":
            found = archive_hits(entry, limits, robots)
        else:
            found = gallery_hits(entry, limits, robots)
        for url, label, allow, scope in found:
            previous = cached(url)
            try:
                actual, mime, content = previous or approved_fetch(url, limits["file"], scope, robots, allow)
                name = label or remote_name(actual, mime)
            except (IntakeError, FileNotFoundError) as exc:
                yield url, None, None, None, str(exc)
                continue
            yield url, name, mime, content, None
    except (IntakeError, FileNotFoundError, OSError) as exc:
        yield entry["url"], None, None, None, f"Search failed: {exc}"


def gutendex_hits(entry, limits, robots):
    seen, saved, checked, url = set(), 0, 0, entry["url"]
    while url and saved < entry["max_saved"] and checked < entry["max_checked"]:
        page = fetch_json(url, limits, robots)
        for book in page.get("results", []):
            if saved >= entry["max_saved"] or checked >= entry["max_checked"]:
                break
            checked += 1
            book_id = book.get("id")
            formats = book.get("formats") or {}
            if (not isinstance(book_id, int) or book_id in seen
                    or not any("text/plain" in key for key in formats)):
                continue
            seen.add(book_id)
            saved += 1
            yield entry["txt_url"].format(id=book_id), None, (), None
        url = page.get("next")
        if url and urlsplit(url).netloc != urlsplit(entry["url"]).netloc:
            break


IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,100}")


def archive_hits(entry, limits, robots):
    docs = fetch_json(entry["url"], limits, robots).get("response", {}).get("docs", [])
    for doc in docs:
        identifier = doc.get("identifier")
        if not isinstance(identifier, str) or not IDENTIFIER.fullmatch(identifier):
            continue
        try:
            item = fetch_json(entry["metadata_url"].format(identifier=identifier), limits, robots)
        except (IntakeError, FileNotFoundError):
            continue
        meta = item.get("metadata", {})
        rights = [str(meta.get(key, "")).lower() for key in ("rights", "licenseurl", "possible-copyright-status")]
        if not any(mark in field for field in rights for mark in entry["indicators"]):
            continue
        filename = next((row.get("name", "") for row in item.get("files", [])
                         if row.get("name", "").lower().endswith(".txt") and "_meta" not in row.get("name", "").lower()),
                        None)
        if not filename:
            continue
        # Archive downloads move to numbered *.archive.org servers, so only that suffix is allowed.
        url = entry["download_url"].format(identifier=identifier, filename=quote(filename))
        yield url, f"{identifier}.txt", (".archive.org",), None


def gallery_hits(entry, limits, robots):
    from bs4 import BeautifulSoup

    start = urlsplit(entry["url"])
    needle = entry["name"].lower()
    _, _, page = approved_fetch(entry["url"], limits["file"], None, robots)
    pages = []
    for link in BeautifulSoup(page, "html.parser").find_all("a", href=True):
        target = urldefrag(urljoin(entry["url"], link["href"])).url
        parsed = urlsplit(target)
        if ((parsed.scheme, parsed.netloc) == (start.scheme, start.netloc) and parsed.path.endswith(".html")
                and target not in pages):
            pages.append(target)
    images = set()
    for sub_url in pages[:limits["items"]]:
        try:
            _, _, content = approved_fetch(sub_url, limits["file"], None, robots)
        except (IntakeError, FileNotFoundError):
            continue
        for tag in BeautifulSoup(content, "html.parser").find_all("img", src=True):
            image = urldefrag(urljoin(sub_url, tag["src"])).url
            parsed = urlsplit(image)
            file = posixpath.basename(unquote(parsed.path))
            if ((parsed.scheme, parsed.netloc) == (start.scheme, start.netloc) and file.lower().endswith(".jpg")
                    and needle in file.lower() and image not in images and len(images) < limits["items"]):
                images.add(image)
                yield image, file[:230], (), None
