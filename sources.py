"""Read-only ingestion adapters and persistent source scans."""
import io
import hashlib
import json
import os
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
import shutil
import sqlite3
import re
import time
from urllib.parse import urlsplit
from zipfile import ZipFile

from storage import IntakeError
from scraper_adapters import LEGACY, OUTPUT_PATTERNS, adapter_config, catalog_items, script_bytes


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
CREATE TABLE IF NOT EXISTS source_settings (
    source_id INTEGER PRIMARY KEY REFERENCES sources(id), config TEXT NOT NULL,
    interval_seconds INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS scan_timing (
    scan_id INTEGER PRIMARY KEY REFERENCES scans(id), seconds REAL NOT NULL DEFAULT 0,
    started REAL, finished REAL, discovered INTEGER
);
CREATE TABLE IF NOT EXISTS collection_outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT, scan_id INTEGER NOT NULL REFERENCES scans(id),
    item_key TEXT NOT NULL, name TEXT NOT NULL, source TEXT NOT NULL, source_type TEXT NOT NULL,
    collector TEXT NOT NULL, version TEXT NOT NULL, collected TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    digest TEXT NOT NULL, media_type TEXT NOT NULL, size INTEGER NOT NULL,
    license TEXT, payload BLOB, status TEXT NOT NULL DEFAULT 'pending',
    resource_id INTEGER, attempts INTEGER NOT NULL DEFAULT 0, retry_at REAL NOT NULL DEFAULT 0,
    UNIQUE(scan_id,item_key)
);
CREATE TABLE IF NOT EXISTS collection_logs (
    id INTEGER PRIMARY KEY, scan_id INTEGER NOT NULL REFERENCES scans(id),
    item_key TEXT, message TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS collection_delivery ON collection_outbox(status,retry_at,id);
CREATE INDEX IF NOT EXISTS collection_log_scan ON collection_logs(scan_id,id);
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
            db.execute("UPDATE scan_timing SET started=NULL WHERE started IS NOT NULL")

    def add(self, kind, location, watched=False, interval_seconds=0):
        if (kind not in {"folder", "git", "github", "website", *LEGACY}
                or (watched and kind != "folder")):
            raise IntakeError(400, "Unknown source or unsupported watch mode")
        config = {}
        if kind in LEGACY and kind not in OUTPUT_PATTERNS:
            try:
                config = adapter_config(kind, location)
            except (OSError, SyntaxError, ValueError, TypeError, KeyError) as exc:
                raise IntakeError(400, f"Invalid or unavailable scraper catalog: {exc}") from exc
            if kind == "xs-gallery-live" and not config["entries"]:
                raise IntakeError(400, "Enter the live gallery address to collect")
        elif kind in {"folder", "git", *OUTPUT_PATTERNS}:
            path = Path(location).absolute()
            if not path.is_dir() or any(is_link(part) for part in (path, *path.parents)):
                raise IntakeError(400, "Choose a local directory without junctions or symbolic links")
            if path.resolve().is_relative_to(self.library.root) or self.library.root.is_relative_to(path.resolve()):
                raise IntakeError(400, "Source overlaps HIVE data")
            location = str(path.resolve())
            if kind in OUTPUT_PATTERNS:
                config = {"pattern": OUTPUT_PATTERNS[kind], "version": hashlib.sha256(script_bytes(kind)).hexdigest()}
        else:
            parsed = urlsplit(location)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
                raise IntakeError(400, "Use a public HTTP(S) URL without credentials")
            if kind == "github" and (parsed.netloc.lower() != "github.com"
                                     or not re.fullmatch(r"/[\w.-]+/[\w.-]+/?", parsed.path)
                                     or any(part in {".", ".."} for part in parsed.path.strip("/").split("/"))
                                     or parsed.query or parsed.fragment):
                raise IntakeError(400, "Use a github.com owner/repository URL")
        with self.library.connect() as db:
            source = db.execute("INSERT INTO sources(kind,location,watched,next_scan) VALUES(?,?,?,?) RETURNING id",
                                (kind, location, watched, time.time() + (interval_seconds or 60))).fetchone()[0]
            db.execute("INSERT INTO source_settings VALUES(?,?,?)", (source, json.dumps(config), interval_seconds))
            scan = db.execute("INSERT INTO scans(source_id) VALUES(?) RETURNING id", (source,)).fetchone()[0]
        return {"id": source, "scan_id": scan}

    def list(self):
        with self.library.connect() as db:
            return [dict(row) for row in db.execute("""
                SELECT sources.*,coalesce(interval_seconds,0) AS interval_seconds
                FROM sources LEFT JOIN source_settings ON source_settings.source_id=sources.id
                ORDER BY id DESC LIMIT 200
            """)]

    def scans(self, scan_id=None):
        with self.library.connect() as db:
            return [dict(row) for row in db.execute("""
                SELECT scans.*, sources.location, sources.kind, count(scan_items.path) AS processed,
                    count(CASE WHEN outcome='queued' THEN 1 END) AS accepted,
                    count(CASE WHEN outcome='duplicate' THEN 1 END) AS duplicates,
                    count(CASE WHEN outcome='error' THEN 1 END) AS failed,
                    count(CASE WHEN outcome='pending' THEN 1 END) AS pending_intake,
                    coalesce(sum(size),0) AS bytes, discovered,
                    coalesce(seconds,0) + CASE WHEN started IS NULL THEN 0 ELSE ?-started END AS elapsed
                FROM scans JOIN sources ON sources.id=scans.source_id
                LEFT JOIN scan_items ON scan_items.scan_id=scans.id
                LEFT JOIN scan_timing ON scan_timing.scan_id=scans.id
                WHERE (? IS NULL OR scans.id=?)
                GROUP BY scans.id ORDER BY scans.id DESC LIMIT 200
            """, (time.time(), scan_id, scan_id))]

    def scan_detail(self, scan):
        with self.library.connect() as db:
            if db.execute("SELECT 1 FROM scans WHERE id=?", (scan,)).fetchone() is None:
                raise IntakeError(404, "Scan not found")
            return {
                "logs": [dict(row) for row in db.execute(
                    "SELECT * FROM collection_logs WHERE scan_id=? ORDER BY id DESC LIMIT 200", (scan,)
                )],
                "errors": [dict(row) for row in db.execute(
                    "SELECT * FROM scan_items WHERE scan_id=? AND outcome='error' ORDER BY path LIMIT 200", (scan,)
                )],
                "resources": [dict(row) for row in db.execute("""
                    SELECT collection_outbox.id,resource_id,item_key,collection_outbox.name,source,
                           source_type,collector,version,collected,collection_outbox.digest,media_type,size,
                           license,collection_outbox.status,resources.status AS processing_status
                    FROM collection_outbox LEFT JOIN resources ON resources.id=resource_id
                    WHERE scan_id=? ORDER BY collection_outbox.id DESC LIMIT 200
                """, (scan,))],
            }

    @staticmethod
    def log(db, scan, message, item=None):
        db.execute("INSERT INTO collection_logs(scan_id,item_key,message) VALUES(?,?,?)", (scan, item, message))

    @staticmethod
    def finish_timing(db, scan, complete=False):
        now = time.time()
        db.execute("""
            UPDATE scan_timing SET seconds=seconds+CASE WHEN started IS NULL THEN 0 ELSE ?-started END,
            started=NULL, finished=?
            WHERE scan_id=?
        """, (now, now if complete else None, scan))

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
            self.finish_timing(db, scan)
            self.log(db, scan, action)
            self.library.event(db, None, f"Scan {scan}: {action}")
        return {"status": target}

    def tick(self, stopping=lambda: False):
        now = time.time()
        with self.library.connect() as db:
            due = db.execute("""
                UPDATE sources SET next_scan=? + coalesce(nullif(
                    (SELECT interval_seconds FROM source_settings WHERE source_id=sources.id),0),60)
                WHERE next_scan<=? AND (watched=1 OR EXISTS(
                    SELECT 1 FROM source_settings WHERE source_id=sources.id AND interval_seconds>0))
                AND NOT EXISTS (SELECT 1 FROM scans WHERE source_id=sources.id
                                AND status IN ('queued','scanning','paused'))
                RETURNING id
            """, (now, now)).fetchall()
            db.executemany("INSERT INTO scans(source_id) VALUES(?)", ((row[0],) for row in due))
            scan = db.execute("""
                UPDATE scans SET status='scanning',attempts=attempts+1
                WHERE id=(SELECT id FROM scans WHERE status='queued' AND retry_at<=? ORDER BY id LIMIT 1)
                RETURNING *
            """, (now,)).fetchone()
            if scan is None:
                return False
            source = db.execute("SELECT * FROM sources WHERE id=?", (scan["source_id"],)).fetchone()
            settings = db.execute("SELECT config FROM source_settings WHERE source_id=?", (source["id"],)).fetchone()
            config = json.loads(settings[0]) if settings else {}
            known_total = (len(config["entries"]) if source["kind"] in {"xs-docs", "xs-books"}
                           or (source["kind"] == "xs-knowledge" and not any(e.get("depth") for e in config["entries"]))
                           else 1 if source["kind"] == "website" else None)
            db.execute("""
                INSERT INTO scan_timing(scan_id,started,discovered) VALUES(?,?,?)
                ON CONFLICT(scan_id) DO UPDATE SET started=excluded.started
            """, (scan["id"], now, known_total))
            self.log(db, scan["id"], f"Collection attempt {scan['attempts']}")
            completed = dict(db.execute("SELECT path,size FROM scan_items WHERE scan_id=?", (scan["id"],)))
        try:
            total = sum(completed.values())
            stored = len(completed)
            budget_items, budget_bytes = config.get("max_items"), config.get("max_bytes")
            items = iter(self.items(scan["id"], source, config))
            for count in range(self.library.limits["items"] + 1):
                with self.library.connect() as db:
                    if db.execute("SELECT status FROM scans WHERE id=?", (scan["id"],)).fetchone()[0] != "scanning":
                        return True
                if stopping():
                    break
                if shutil.disk_usage(self.library.root).free < max(256 * 1024 * 1024, self.library.limits["file"] * 3):
                    raise OSError("Insufficient free disk space for collection")
                item = next(items, None)
                if item is None:
                    break
                if count >= self.library.limits["items"]:
                    raise IntakeError(413, "Source exceeds item limit")
                key, name, mime, read = item
                if key in completed:
                    continue
                if budget_items and stored >= budget_items:
                    with self.library.connect() as db:
                        self.log(db, scan["id"], f"Job item budget of {budget_items} reached")
                    break
                size = 0
                try:
                    data = read()
                    size = len(data)
                    total += size
                    if budget_bytes and total > budget_bytes:
                        with self.library.connect() as db:
                            self.log(db, scan["id"], f"Job byte budget of {budget_bytes} reached", key)
                        break
                    if total > self.library.limits["total"]:
                        raise ScanLimitError("Source exceeds byte limit")
                    detected = self.library.validate(name, data)
                    mime = mime or detected
                    outcome = "pending"
                    detail = None
                except (IntakeError, FileNotFoundError) as exc:
                    outcome, detail = "error", str(exc)
                with self.library.connect() as db:
                    if outcome == "pending":
                        license_match = re.search(rb"SPDX-License-Identifier:\s*([A-Za-z0-9.+-]+)", data[:4096])
                        db.execute("""
                            INSERT INTO collection_outbox(scan_id,item_key,name,source,source_type,collector,
                            version,digest,media_type,size,license,payload,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                        """, (scan["id"], key, name, key if key.startswith(("http://", "https://")) else source["location"],
                              source["kind"], source["kind"], config.get("version", "0.2"),
                              hashlib.sha256(data).hexdigest(), mime, size,
                              license_match[1].decode("ascii") if license_match else None, data,
                              "verifying" if config.get("verify") else "pending"))
                        stored += 1
                    db.execute("INSERT INTO scan_items VALUES(?,?,?,?,?)",
                               (scan["id"], key, outcome, size, detail))
                    if detail:
                        self.log(db, scan["id"], detail, key)
            status, error = ("queued" if stopping() else "complete"), None
        except Exception as exc:
            self.library.log.exception("Collection attempt failed for scan %s", scan["id"])
            status = "failed" if scan["attempts"] >= 3 or isinstance(exc, (IntakeError, ScanLimitError)) else "queued"
            error = str(exc)
        with self.library.connect() as db:
            if db.execute("UPDATE scans SET status=?,error=?,retry_at=? WHERE id=? AND status='scanning'",
                          (status, error, time.time() + 2 ** scan["attempts"], scan["id"])).rowcount:
                self.finish_timing(db, scan["id"], status in {"complete", "failed"})
                if status == "complete":
                    db.execute("""UPDATE scan_timing SET discovered=
                        (SELECT count(*) FROM scan_items WHERE scan_id=?) WHERE scan_id=?""", (scan["id"], scan["id"]))
                self.log(db, scan["id"], error or status)
                self.library.event(db, None, f"Scan {scan['id']}: {status}" + (f" ({error})" if error else ""))
        return True

    def items(self, scan, source, config):
        if (source["kind"] in LEGACY and source["kind"] not in OUTPUT_PATTERNS) or source["kind"] == "xs-knowledge":
            def cached(key):
                with self.library.connect() as db:
                    row = db.execute("""
                        SELECT media_type,coalesce(collection_outbox.payload,resources.payload)
                        FROM collection_outbox LEFT JOIN resources ON resources.id=resource_id
                        WHERE scan_id=? AND item_key=?
                    """, (scan, key)).fetchone()
                    return (key, row[0], row[1]) if row and row[1] is not None else None

            for key, name, mime, data, error in catalog_items(config, self.library.limits, cached):
                def read(data=data, error=error):
                    if error:
                        raise IntakeError(400, error)
                    return data
                yield key, name, mime, read
        else:
            for name, read in iter_source(source, self.library.limits):
                if config.get("pattern") and not fnmatchcase(Path(name).name.lower(), config["pattern"]):
                    continue
                yield name, Path(name).name, None, read

    def deliver(self):
        """Move one durable receipt into ingestion in the same transaction."""
        receipt = None
        try:
            with self.library.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                receipt = db.execute("""
                    SELECT * FROM collection_outbox WHERE status='pending' AND retry_at<=?
                    ORDER BY id LIMIT 1
                """, (time.time(),)).fetchone()
                if receipt is None:
                    return False
                data = receipt["payload"]
                if hashlib.sha256(data).hexdigest() != receipt["digest"]:
                    raise IntakeError(400, "Collected content failed checksum verification")
                result = self.library.submit(receipt["name"], data, receipt["source"],
                                             receipt["item_key"], transaction=db)
                outcome = "duplicate" if result["duplicate"] else "queued"
                db.execute("UPDATE collection_outbox SET status=?,payload=NULL,resource_id=? WHERE id=?",
                           (outcome, result["id"], receipt["id"]))
                db.execute("UPDATE scan_items SET outcome=?, detail=NULL WHERE scan_id=? AND path=?",
                           (outcome, receipt["scan_id"], receipt["item_key"]))
        except (IntakeError, OSError, RuntimeError, sqlite3.Error) as exc:
            if receipt is None:
                raise
            attempts = receipt["attempts"] + 1
            failed = attempts >= 3 or isinstance(exc, IntakeError)
            with self.library.connect() as db:
                db.execute("UPDATE collection_outbox SET status=?,attempts=?,retry_at=? WHERE id=?",
                           ("failed" if failed else "pending", attempts, time.time() + 2 ** attempts, receipt["id"]))
                if failed:
                    db.execute("UPDATE scan_items SET outcome='error',detail=? WHERE scan_id=? AND path=?",
                               (str(exc), receipt["scan_id"], receipt["item_key"]))
                self.log(db, receipt["scan_id"], str(exc), receipt["item_key"])
        return True


class ScanLimitError(ValueError):
    pass


def iter_source(source, limits):
    location = source["location"]
    if source["kind"] in {"folder", *OUTPUT_PATTERNS}:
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
