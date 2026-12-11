"""Read-only ingestion adapters and persistent source scans."""
import io
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
import time
from urllib.parse import urlsplit
from zipfile import ZipFile

from storage import IntakeError


SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, location TEXT NOT NULL,
    watched INTEGER NOT NULL DEFAULT 0, next_scan REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id),
    status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
    retry_at REAL NOT NULL DEFAULT 0, error TEXT
);
CREATE TABLE IF NOT EXISTS scan_items (
    scan_id INTEGER NOT NULL REFERENCES scans(id), path TEXT NOT NULL,
    outcome TEXT NOT NULL, size INTEGER NOT NULL DEFAULT 0, detail TEXT,
    PRIMARY KEY(scan_id, path)
);
"""


def folder_files(root):
    for folder, directories, files in os.walk(root, followlinks=False, onerror=raise_walk_error):
        directories[:] = sorted(name for name in directories
                                if name != ".git" and not is_link(Path(folder) / name))
        for name in sorted(files):
            path = Path(folder) / name
            if not is_link(path) and stat.S_ISREG(path.lstat().st_mode):
                yield path.relative_to(root).as_posix(), path


def raise_walk_error(error):
    raise error


def is_link(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def archive_members(payload, limits):
    """Validate the complete directory before reading files, without writing to disk."""
    with ZipFile(io.BytesIO(payload)) as archive:
        entries = archive.infolist()
        if len(entries) > limits["items"]:
            raise IntakeError(413, "Archive has too many entries")
        total = 0
        seen = set()
        for entry in entries:
            raw = entry.orig_filename
            path = PurePosixPath(raw)
            windows = PureWindowsPath(raw)
            parts = raw.rstrip("/").split("/")
            mode = stat.S_IFMT(entry.external_attr >> 16)
            if ("\\" in raw or "\x00" in raw or path.is_absolute() or windows.drive
                    or any(part in {"", ".", ".."} or part.rstrip(" .") != part
                           or PureWindowsPath(part).is_reserved() or ":" in part for part in parts)
                    or mode not in {0, stat.S_IFREG, stat.S_IFDIR}
                    or entry.flag_bits & 1):
                raise IntakeError(400, f"Unsafe archive entry: {raw!r}")
            key = raw.rstrip("/").casefold()
            if key in seen:
                raise IntakeError(400, "Archive has duplicate entry paths")
            seen.add(key)
            total += entry.file_size
            if (entry.file_size > limits["file"] or total > limits["total"]
                    or entry.file_size > 200 * max(1, entry.compress_size)):
                raise IntakeError(413, "Archive exceeds extraction limits")
        for entry in entries:
            if not entry.is_dir():
                with archive.open(entry) as stream:
                    content = stream.read(limits["file"] + 1)
                if len(content) != entry.file_size:
                    raise IntakeError(400, "Archive member size mismatch")
                yield entry.filename, content


class Sources:
    def __init__(self, library):
        self.library = library

    def initialize(self):
        with self.library.connect() as db:
            db.executescript(SCHEMA)
            db.execute("UPDATE scans SET status='queued', attempts=max(0, attempts-1) WHERE status='scanning'")

    def add(self, kind, location, watched=False):
        if kind not in {"folder", "git", "github", "website"} or (watched and kind != "folder"):
            raise IntakeError(400, "Unknown source or unsupported watch mode")
        if kind in {"folder", "git"}:
            path = Path(location).absolute()
            if not path.is_dir() or any(is_link(part) for part in (path, *path.parents)):
                raise IntakeError(400, "Choose a local directory without junctions or symbolic links")
            if path.resolve().is_relative_to(self.library.root) or self.library.root.is_relative_to(path.resolve()):
                raise IntakeError(400, "Source overlaps HIVE data")
            location = str(path.resolve())
        else:
            parsed = urlsplit(location)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
                raise IntakeError(400, "Use a public HTTP(S) URL without credentials")
            if kind == "github" and (parsed.netloc.lower() != "github.com"
                                     or not re.fullmatch(r"/[\w.-]+/[\w.-]+/?", parsed.path)
                                     or parsed.query or parsed.fragment):
                raise IntakeError(400, "Use a github.com owner/repository URL")
        with self.library.connect() as db:
            source = db.execute("INSERT INTO sources(kind,location,watched,next_scan) VALUES(?,?,?,?) RETURNING id",
                                (kind, location, watched, time.time() + 60)).fetchone()[0]
            scan = db.execute("INSERT INTO scans(source_id) VALUES(?) RETURNING id", (source,)).fetchone()[0]
        return {"id": source, "scan_id": scan}

    def list(self):
        with self.library.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM sources ORDER BY id DESC LIMIT 200")]

    def scans(self):
        with self.library.connect() as db:
            return [dict(row) for row in db.execute("""
                SELECT scans.*, sources.location, sources.kind, count(scan_items.path) AS processed,
                    count(CASE WHEN outcome='queued' THEN 1 END) AS accepted,
                    count(CASE WHEN outcome='duplicate' THEN 1 END) AS duplicates,
                    count(CASE WHEN outcome='error' THEN 1 END) AS failed,
                    coalesce(sum(size),0) AS bytes
                FROM scans JOIN sources ON sources.id=scans.source_id
                LEFT JOIN scan_items ON scan_items.scan_id=scans.id
                GROUP BY scans.id ORDER BY scans.id DESC LIMIT 200
            """)]

    def control(self, scan, action):
        transitions = {
            "pause": ("paused", ("queued", "scanning")),
            "resume": ("queued", ("paused",)),
            "cancel": ("cancelled", ("paused", "queued", "scanning")),
            "retry": ("queued", ("failed",)),
        }
        if action not in transitions:
            raise IntakeError(400, "Unknown scan action")
        target, allowed = transitions[action]
        placeholders = ",".join("?" for _ in allowed)
        with self.library.connect() as db:
            changed = db.execute(
                f"UPDATE scans SET status=?,retry_at=0, error=NULL, "
                f"attempts=CASE WHEN ? IN ('retry','resume') THEN 0 ELSE attempts END "
                f"WHERE id=? AND status IN ({placeholders})", (target, action, scan, *allowed)
            ).rowcount
            if not changed:
                raise IntakeError(409, "Scan state does not allow that action")
            self.library.event(db, None, f"Scan {scan}: {action}")
        return {"status": target}

    def tick(self):
        now = time.time()
        with self.library.connect() as db:
            due = db.execute("""
                UPDATE sources SET next_scan=? WHERE watched=1 AND next_scan<=?
                AND NOT EXISTS (SELECT 1 FROM scans WHERE source_id=sources.id
                                AND status IN ('queued','scanning','paused'))
                RETURNING id
            """, (now + 60, now)).fetchall()
            db.executemany("INSERT INTO scans(source_id) VALUES(?)", ((row[0],) for row in due))
            scan = db.execute("""
                UPDATE scans SET status='scanning',attempts=attempts+1
                WHERE id=(SELECT id FROM scans WHERE status='queued' AND retry_at<=? ORDER BY id LIMIT 1)
                RETURNING *
            """, (now,)).fetchone()
            if scan is None:
                return False
            source = db.execute("SELECT * FROM sources WHERE id=?", (scan["source_id"],)).fetchone()
            completed = dict(db.execute("SELECT path,size FROM scan_items WHERE scan_id=?", (scan["id"],)))
        try:
            total = sum(completed.values())
            for count, (name, read) in enumerate(iter_source(source, self.library.limits), start=1):
                if count > self.library.limits["items"]:
                    raise IntakeError(413, "Source exceeds item limit")
                with self.library.connect() as db:
                    if db.execute("SELECT status FROM scans WHERE id=?", (scan["id"],)).fetchone()[0] != "scanning":
                        return True
                if name in completed:
                    continue
                size = 0
                try:
                    data = read()
                    size = len(data)
                    total += size
                    if total > self.library.limits["total"]:
                        raise ScanLimitError("Source exceeds byte limit")
                    result = self.library.submit(Path(name).name, data, source["location"], name)
                    outcome = "duplicate" if result["duplicate"] else "queued"
                    detail = None
                except (IntakeError, FileNotFoundError) as exc:
                    outcome, detail = "error", str(exc)
                with self.library.connect() as db:
                    db.execute("INSERT INTO scan_items VALUES(?,?,?,?,?)",
                               (scan["id"], name, outcome, size, detail))
            status, error = "complete", None
        except (OSError, ValueError, RuntimeError) as exc:
            status = "failed" if scan["attempts"] >= 3 or isinstance(exc, (IntakeError, ScanLimitError)) else "queued"
            error = str(exc)
        with self.library.connect() as db:
            if db.execute("UPDATE scans SET status=?,error=?,retry_at=? WHERE id=? AND status='scanning'",
                          (status, error, time.time() + 2 ** scan["attempts"], scan["id"])).rowcount:
                self.library.event(db, None, f"Scan {scan['id']}: {status}" + (f" ({error})" if error else ""))
        return True


class ScanLimitError(ValueError):
    pass


def iter_source(source, limits):
    location = source["location"]
    if source["kind"] == "folder":
        path = Path(location)
        if any(is_link(part) for part in (path, *path.parents)):
            raise IntakeError(400, "Source contains a reparse point")
        for name, file in folder_files(path):
            yield name, lambda file=file: read_file(file, limits["file"])
        return
    from source_network import network_items
    yield from network_items(source, limits)


def read_file(path, limit):
    if is_link(path):
        raise IntakeError(400, "Cannot ingest a reparse point")
    with path.open("rb") as stream:
        return stream.read(limit + 1)
