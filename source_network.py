"""Bounded public HTTP fetches and read-only Git object access."""
import http.client
import ipaddress
import os
from pathlib import PurePosixPath
import socket
import ssl
import subprocess
import threading
from time import monotonic, sleep
from urllib.parse import urljoin, urlsplit

from storage import IntakeError


_rate_lock = threading.Lock()
_last_request = 0.0


def public_get(url, limit, validate=None, deadline_seconds=15, io_seconds=5):
    global _last_request
    for _ in range(5):
        if validate:
            validate(url)
        with _rate_lock:
            sleep(max(0, 1 - (monotonic() - _last_request)))
            _last_request = monotonic()
        deadline = monotonic() + deadline_seconds
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise IntakeError(400, "Expected a public HTTP(S) URL")
        secure = parsed.scheme == "https"
        port = parsed.port or (443 if secure else 80)
        if port != (443 if secure else 80):
            raise IntakeError(400, "Only standard HTTP(S) ports are supported")
        addresses = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
        ips = [ipaddress.ip_address(address[4][0]) for address in addresses]
        if not ips or any(not ip.is_global or ip.is_multicast or ip.is_reserved for ip in ips):
            raise IntakeError(400, "Website addresses must resolve to public IP addresses")
        ip = addresses[0][4][0]
        timeout = max(0.1, min(io_seconds, deadline - monotonic()))
        conn = http.client.HTTPConnection(parsed.hostname, port, timeout=timeout)

        def connect():
            connection = socket.create_connection((ip, port), timeout=timeout)
            if secure:
                try:
                    return ssl.create_default_context().wrap_socket(connection, server_hostname=parsed.hostname)
                except Exception:
                    connection.close()
                    raise
            return connection

        try:
            conn.sock = connect()
            target = parsed.path or "/"
            if parsed.query:
                target += "?" + parsed.query
            conn.request("GET", target, headers={"Accept-Encoding": "identity", "User-Agent": "HIVE/0.2"})
            response = conn.getresponse()
            if response.status in {301, 302, 303, 307, 308}:
                location = response.getheader("Location")
                if not location:
                    raise OSError("Redirect omitted its location")
                url = urljoin(url, location)
                continue
            if response.status != 200:
                if response.status == 404:
                    raise FileNotFoundError("HTTP status 404")
                if response.status in {401, 403}:
                    raise IntakeError(403, "Source denied access")
                raise OSError(f"HTTP status {response.status}")
            content = bytearray()
            while len(content) <= limit:
                if monotonic() > deadline:
                    raise TimeoutError("Website read timed out")
                block = response.read1(min(65536, limit + 1 - len(content)))
                if not block:
                    return url, response.headers.get_content_type(), bytes(content)
                content.extend(block)
            raise IntakeError(413, "Remote resource exceeds byte limit")
        finally:
            conn.close()
    raise IntakeError(400, "Too many redirects")


def remote_name(url, mime):
    suffixes = {"text/html": ".html", "text/plain": ".txt", "text/markdown": ".md",
                "application/pdf": ".pdf", "application/json": ".json", "text/csv": ".csv"}
    if mime not in suffixes:
        raise IntakeError(415, f"Unsupported website content type: {mime}")
    stem = PurePosixPath(urlsplit(url).path).stem or urlsplit(url).hostname
    return stem[:230] + suffixes[mime]


def git_bytes(location, arguments, limit, exact=False):
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_OPTIONAL_LOCKS="0",
               GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    # Git commands only inspect the committed tree and read blobs by object ID.
    with subprocess.Popen(
        ["git", "--no-pager", "-c", "core.hooksPath=" + os.devnull,
         "-c", "protocol.allow=never", "-C", location, *arguments],
        env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        timer = threading.Timer(15, process.kill)
        timer.start()
        try:
            output = process.stdout.read(limit + 1)
            if len(output) > limit:
                process.kill()
                raise IntakeError(413, "Git output exceeds the expected size")
            if process.wait():
                raise OSError("Git could not read the committed source")
        finally:
            timer.cancel()
    if exact and len(output) != limit:
        raise IntakeError(413, "Git output exceeds the expected size")
    return output


def network_items(source, limits):
    location = source["location"]
    if source["kind"] == "git":
        from sources import is_link
        from pathlib import Path
        root = Path(location)
        if is_link(root) or not (root / ".git").is_dir() or is_link(root / ".git"):
            raise IntakeError(400, "Choose a standard local Git checkout")
        try:
            for entry in git_bytes(location, ["ls-tree", "-r", "-z", "-l", "HEAD"], 4_000_000).split(b"\0"):
                if not entry:
                    continue
                metadata, name = entry.split(b"\t", 1)
                mode, kind, oid, size = metadata.split()
                if mode not in {b"100644", b"100755"} or kind != b"blob":
                    continue
                def read(oid=oid.decode("ascii"), size=int(size)):
                    if size > limits["file"]:
                        raise IntakeError(413, "Git blob exceeds byte limit")
                    return git_bytes(location, ["cat-file", "blob", oid], size, exact=True)
                yield name.decode("utf-8"), read
        except subprocess.TimeoutExpired as exc:
            raise OSError("Git source timed out") from exc
    elif source["kind"] == "github":
        from sources import archive_members
        from zipfile import BadZipFile
        path = urlsplit(location).path.strip("/")
        _, _, data = public_get(f"https://codeload.github.com/{path}/zip/HEAD", limits["file"])
        try:
            for name, payload in archive_members(data, limits):
                yield name, lambda payload=payload: payload
        except BadZipFile as exc:
            raise IntakeError(400, "GitHub returned an invalid ZIP") from exc
    else:
        from scraper_adapters import approved_fetch
        url, mime, data = approved_fetch(location, limits["file"])
        yield remote_name(url, mime), lambda: data
