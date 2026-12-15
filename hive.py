import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import re
import shutil
import time

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field
from zipfile import BadZipFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from storage import IntakeError, Library
from recovery import checked_path, maintenance_lock
from sources import Sources, archive_members
from scraper_adapters import registry
from retrieval import Retrieval
from monitor import Monitor, memory
from knowledge import Knowledge
from knowledge_api import router as knowledge_router


ROOT = Path(__file__).resolve().parent


class RequestLimit:
    def __init__(self, app, maximum):
        self.app = app
        self.maximum = maximum

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in {"GET", "HEAD"}:
            await self.app(scope, receive, send)
            return
        size = 0
        exceeded = False

        async def limited_receive():
            nonlocal size, exceeded
            message = await receive()
            size += len(message.get("body", b""))
            if size > self.maximum:
                exceeded = True
                raise HTTPException(413, "Request exceeds batch byte limit.")
            return message

        async def limit_response(message):
            if not exceeded:
                await send(message)
            elif message["type"] == "http.response.start":
                response = JSONResponse({"detail": "Request exceeds batch byte limit."}, status_code=413)
                await response(scope, receive, send)

        await self.app(scope, limited_receive, limit_response)


class SourceInput(BaseModel):
    kind: str
    location: str = Field(min_length=1, max_length=4000)
    watched: bool = False
    interval_seconds: int = Field(default=0, ge=0, le=2_592_000)

class ClassificationInput(BaseModel):
    category: str = Field(min_length=1, max_length=100)
    subcategory: str = Field(default="", max_length=100)


class OrganizationInput(BaseModel):
    labels: list[ClassificationInput] = Field(min_length=1, max_length=24)
    tags: list[str] = Field(default_factory=list, max_length=30)


def create_app(root=None, classifier=None, run_worker=True):
    library = Library(Path(root or os.getenv("HIVE_DATA_DIR", ROOT / "data")).resolve(), classifier,
                      os.getenv("HIVE_BACKUP_DIR") if root is None else None)
    sources = Sources(library)
    retrieval = Retrieval(library)
    monitor = Monitor(library)
    knowledge = Knowledge(library, sources)

    async def idle(stop, seconds=1):
        try:
            await asyncio.wait_for(stop.wait(), timeout=seconds)
        except TimeoutError:
            pass

    def heartbeat(worker, stage):
        monitor.heartbeats[worker] = {"stage": stage, "updated_at": time.time()}

    def has_capacity():
        ram = memory()
        return (shutil.disk_usage(library.root).free >= 256 * 1024 * 1024
                and (ram is None or ram["available_bytes"] >= 2 * 1024 ** 3))

    async def worker(stop):
        while not stop.is_set():
            try:
                if not has_capacity():
                    heartbeat("ingestion", "Waiting for free disk or memory")
                    await idle(stop)
                    continue
                await asyncio.to_thread(library.retry_interrupted, "Worker recovered an unfinished status update")
                heartbeat("ingestion", "Extraction and classification")
                if await asyncio.to_thread(library.process_one):
                    continue
                heartbeat("ingestion", "Collection intake")
                if await asyncio.to_thread(sources.deliver):
                    continue
                heartbeat("ingestion", "Embeddings")
                if await asyncio.to_thread(retrieval.embed_one):
                    continue
            except Exception:
                library.log.exception("Worker error. Processing will resume automatically.")
            heartbeat("ingestion", "Idle")
            await idle(stop)

    async def collector(stop):
        while not stop.is_set():
            try:
                if knowledge.blocked():
                    heartbeat("collection", knowledge.blocked())
                elif has_capacity():
                    heartbeat("collection", "Checking or collecting sources")
                    if await asyncio.to_thread(sources.tick, lambda: stop.is_set() or knowledge.blocked() is not None):
                        continue
                    heartbeat("collection", "Idle")
                else:
                    heartbeat("collection", "Waiting for free disk or memory")
            except Exception:
                library.log.exception("Collector error")
            await idle(stop)

    async def intelligence(stop):
        while not stop.is_set():
            try:
                heartbeat("knowledge", "Reconciling, verifying and dispatching")
                if await asyncio.to_thread(knowledge.tick):
                    await idle(stop, 0.2)
                    continue
                heartbeat("knowledge", knowledge.last_blocker or "Idle")
            except Exception:
                library.log.exception("Knowledge manager error")
            await idle(stop, 2)

    async def telemetry(stop):
        while not stop.is_set():
            try:
                await asyncio.to_thread(monitor.sample)
            except Exception:
                library.log.exception("System measurement failed")
            await idle(stop, 5)

    async def backups(stop):
        while not stop.is_set():
            await asyncio.to_thread(library.safeguard)
            await idle(stop, 5)

    @asynccontextmanager
    async def lifespan(app):
        # Windows and POSIX release this lock when the process exits unexpectedly.
        library.root.mkdir(parents=True, exist_ok=True)
        with maintenance_lock(library.root), (library.root / "worker.lock").open("a+b") as lock:
            lock.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            library.initialize()
            sources.initialize()
            knowledge.initialize()
            stop = asyncio.Event()
            tasks = [asyncio.create_task(loop(stop)) for loop in (worker, collector, intelligence, telemetry, backups)] if run_worker else []
            try:
                yield
            finally:
                stop.set()
                await asyncio.gather(*tasks)
                if run_worker:
                    await asyncio.to_thread(library.safeguard, True)
                for handler in library.log.handlers[:]:
                    handler.close()
                    library.log.removeHandler(handler)

    app = FastAPI(title="HIVE", version="0.2.0", lifespan=lifespan)
    app.state.library = library
    app.state.sources = sources
    app.state.retrieval = retrieval
    app.state.knowledge = knowledge
    app.include_router(knowledge_router(knowledge))

    @app.get("/api/search")
    def search(q: str = Query(min_length=1,max_length=1500), mode: str = "hybrid",
               limit: int = Query(default=10,ge=1,le=50)):
        if mode not in {"keyword", "semantic", "hybrid"}:
            raise HTTPException(400, "Unknown retrieval mode")
        return retrieval.search(q, mode, limit)

    @app.get("/api/resources/{resource_id}/related")
    def related(resource_id: int):
        resource = detail(resource_id)
        return retrieval.search(resource["body"][:1500] or resource["name"], "hybrid", 10, related=resource_id)

    @app.exception_handler(IntakeError)
    async def intake_error(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    @app.get("/api/sources")
    def list_sources():
        return sources.list()

    @app.get("/api/collectors")
    def list_collectors():
        return registry()

    @app.get("/api/collection/directories")
    def browse_directories(path: str = Query(default="", max_length=4000)):
        try:
            directory = checked_path(Path(path) if path else ROOT.parent)
            if not directory.is_dir():
                raise ValueError("Choose an existing directory")
            from sources import is_link
            children = []
            with os.scandir(directory) as entries:
                for entry in entries:
                    if len(children) >= 200:
                        break
                    if not entry.name.startswith(".") and entry.is_dir(follow_symlinks=False) and not is_link(Path(entry.path)):
                        children.append({"name": entry.name, "path": entry.path})
            return {"path": str(directory), "parent": str(directory.parent), "directories": sorted(children, key=lambda item: item["name"].casefold())}
        except (ValueError, OSError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/sources", status_code=202)
    def add_sources(items: list[SourceInput]):
        if not items or len(items) > 50:
            raise HTTPException(400, "Provide one to 50 source locations")
        results = []
        for item in items:
            try:
                if 0 < item.interval_seconds < 60:
                    raise IntakeError(400, "Scheduled collections must be at least 60 seconds apart")
                results.append({"location": item.location, **sources.add(**item.model_dump())})
            except (IntakeError, OSError, ValueError) as exc:
                results.append({"location": item.location, "error": str(exc)})
        return results

    @app.patch("/api/sources/{source_id}/watch")
    def watch_source(source_id: int, enabled: bool):
        with library.connect() as db:
            if not db.execute("UPDATE sources SET watched=?,next_scan=0 WHERE id=? AND kind='folder'",
                              (enabled, source_id)).rowcount:
                raise HTTPException(404, "Folder source not found")
        return {"watched": enabled}

    @app.post("/api/sources/{source_id}/{action}")
    def configure_source(source_id: int, action: str):
        with library.connect() as db:
            if not db.execute("SELECT 1 FROM sources WHERE id=?", (source_id,)).fetchone():
                raise HTTPException(404, "Source not found")
            if action == "run":
                db.execute("BEGIN IMMEDIATE")
                if db.execute("""
                    SELECT 1 FROM scans WHERE source_id=? AND status IN ('queued','scanning','paused')
                """, (source_id,)).fetchone():
                    raise HTTPException(409, "Source has an active collection")
                return {"scan_id": db.execute("INSERT INTO scans(source_id) VALUES(?) RETURNING id",
                                             (source_id,)).fetchone()[0]}
            if action == "disable":
                db.execute("UPDATE sources SET watched=0 WHERE id=?", (source_id,))
                db.execute("UPDATE source_settings SET interval_seconds=0 WHERE source_id=?", (source_id,))
                return {"scheduled": False}
        raise HTTPException(400, "Unknown source action")

    @app.get("/api/scans")
    def list_scans():
        return sources.scans()

    @app.get("/api/scans/{scan_id}")
    def scan_detail(scan_id: int):
        return sources.scan_detail(scan_id)

    @app.get("/api/scans/{scan_id}/report")
    def scan_report(scan_id: int):
        report = sources.scan_detail(scan_id)
        return JSONResponse({"collection": sources.scans(scan_id)[0], **report}, headers={
            "Content-Disposition": f'attachment; filename="hive-collection-{scan_id}.json"',
        })
    @app.post("/api/scans/{scan_id}/{action}")
    def control_scan(scan_id: int, action: str):
        return sources.control(scan_id, action)

    @app.middleware("http")
    async def local_requests(request, call_next):
        if request.headers.get("host", "").split(":")[0] not in {"127.0.0.1", "localhost", "testserver"}:
            return JSONResponse({"detail": "Use the local HIVE address."}, status_code=403)
        if request.method not in {"GET", "HEAD"}:
            origin = request.headers.get("origin")
            if origin and origin != f"{request.url.scheme}://{request.headers['host']}":
                return JSONResponse({"detail": "Cross-origin write blocked."}, status_code=403)
            content_length = request.headers.get("content-length")
            if content_length and (not content_length.isdecimal() or len(content_length) > 18
                                   or int(content_length) > library.limits["total"] + 2 * 1024 * 1024):
                return JSONResponse({"detail": "Request exceeds batch byte limit."}, status_code=413)
        return await call_next(request)

    app.add_middleware(RequestLimit, maximum=library.limits["total"] + 2 * 1024 * 1024)

    @app.get("/api/health")
    def health():
        with library.connect() as db:
            db.execute("SELECT 1 FROM resources LIMIT 1")
        return {"status": "ok"}

    @app.get("/api/recovery/integrity")
    def integrity():
        return {"ok": library.healthy(library.db, full=True)}

    @app.post("/api/recovery/backup")
    def backup():
        library.safeguard(force=True)
        if library.backup_error:
            raise HTTPException(503, library.backup_error)
        return {"ok": True}

    @app.post("/api/recovery/rebuild")
    def rebuild():
        library.rebuild_search()
        return {"ok": True}

    @app.get("/api/settings")
    def settings():
        return {"limits": library.limits, "data_directory": str(library.root),
                "backup_directory": str(library.backup_root), "backup_interval": library.backup_interval,
                "classification_model": os.getenv("HIVE_OLLAMA_MODEL", "qwen3:1.7b"),
                "embedding_model": os.getenv("HIVE_EMBED_MODEL", "embeddinggemma")}

    @app.post("/api/resources", status_code=202)
    async def intake(files: list[UploadFile] = File()):
        results = []
        if len(files) > library.limits["items"]:
            raise HTTPException(413, "Upload has too many files")
        total = 0
        for file in files:
            path = (file.filename or "resource").replace("\\", "/")[:4000]
            name = path.split("/")[-1][:255]
            try:
                remaining = max(0, library.limits["total"] - total)
                payload = await file.read(min(remaining, library.limits["file"]) + 1)
                total += len(payload)
                if total > library.limits["total"] or len(payload) > library.limits["file"]:
                    raise IntakeError(413, "Upload exceeds byte limit")
                if Path(name).suffix.lower() == ".zip":
                    def ingest_archive():
                        members = list(archive_members(payload, {**library.limits, "total": remaining}))
                        entries = []
                        for member, content in members:
                            try:
                                entries.append({"name": member, **library.submit(Path(member).name, content, path, member)})
                            except IntakeError as exc:
                                entries.append({"name": member, "error": str(exc)})
                        return entries, sum(len(content) for _, content in members)
                    entries, expanded = await asyncio.to_thread(ingest_archive)
                    total += expanded - len(payload)
                    results.extend(entries)
                else:
                    results.append({"name": name, **await asyncio.to_thread(library.submit, name, payload, "upload", path)})
            except (IntakeError, BadZipFile, NotImplementedError, OSError) as exc:
                results.append({"name": name, "error": str(exc)})
            finally:
                await file.close()
        return results

    @app.post("/api/notes", status_code=202)
    def note(title: str = Form(), body: str = Form()):
        title = title.strip()
        if not title or not body.strip():
            raise HTTPException(400, "Enter a title and some text.")
        try:
            return library.submit(title[:245] + ".txt", body.encode(), "note")
        except IntakeError as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        except OSError as exc:
            raise HTTPException(503, str(exc)) from exc

    @app.get("/api/resources")
    def resources(q: str = "", category: str = "", status: str = "", offset: int = 0):
        terms = re.findall(r"\w+", q[:300])[:20]
        columns = "r.id,r.name,r.category,r.status,r.classifier,r.created,r.attempts"
        sql = f"SELECT {columns} FROM resources r"
        conditions, values = [], []
        if q.strip():
            if not terms:
                return []
            sql += " JOIN search ON search.rowid=r.id"
            conditions.append("search MATCH ?")
            values.append(" AND ".join(f'"{term}"*' for term in terms))
        if category:
            conditions.append("EXISTS(SELECT 1 FROM classifications WHERE resource_id=r.id AND category=?)")
            values.append(category)
        if status:
            conditions.append("r.status=?")
            values.append(status)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        ordering = "bm25(search), r.id DESC" if q.strip() else "r.id DESC"
        with library.connect() as db:
            return [dict(row) for row in db.execute(
                sql + f" ORDER BY {ordering} LIMIT 50 OFFSET ?", (*values, max(0, offset)))]

    @app.get("/api/resources/{resource_id}")
    def detail(resource_id: int):
        with library.connect() as db:
            row = db.execute("SELECT id,name,body,category,status,classifier FROM resources WHERE id=?",
                             (resource_id,)).fetchone()
            if row is None:
                raise HTTPException(404, "Resource not found")
            provenance = [dict(item) for item in db.execute(
                "SELECT source,path,discovered,media_type FROM provenance WHERE resource_id=?", (resource_id,)
            )]
            labels = [dict(item) for item in db.execute(
                "SELECT category,subcategory,confidence,origin FROM classifications WHERE resource_id=?",
                (resource_id,)
            )]
            tags = [item[0] for item in db.execute("SELECT tag FROM resource_tags WHERE resource_id=?", (resource_id,))]
        return {**dict(row), "provenance": provenance, "classifications": labels, "tags": tags}

    @app.get("/api/taxonomy")
    def taxonomy():
        with library.connect() as db:
            return [dict(item) for item in db.execute("SELECT * FROM taxonomy ORDER BY parent,name")]

    @app.put("/api/resources/{resource_id}/organization")
    def organize(resource_id: int, organization: OrganizationInput):
        with library.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM resources WHERE id=? AND status='ready'", (resource_id,)).fetchone()
            if row is None:
                raise HTTPException(409, "Only indexed resources can be edited")
            labels = list(dict.fromkeys((item.category, item.subcategory.strip()) for item in organization.labels))
            tags = list(dict.fromkeys(tag.strip().lower()[:60] for tag in organization.tags if tag.strip()))
            for category, subcategory in labels:
                if not db.execute("SELECT 1 FROM taxonomy WHERE name=? AND parent=''", (category,)).fetchone():
                    raise HTTPException(400, f"Unknown category: {category}")
                if subcategory:
                    db.execute("INSERT OR IGNORE INTO taxonomy VALUES(?,?)", (subcategory, category))
            db.execute("DELETE FROM classifications WHERE resource_id=?", (resource_id,))
            db.execute("DELETE FROM resource_tags WHERE resource_id=?", (resource_id,))
            db.executemany("INSERT INTO classifications VALUES(?,?,?,?,?)",
                           ((resource_id, category, subcategory, None, "manual") for category, subcategory in labels))
            db.executemany("INSERT INTO resource_tags VALUES(?,?)", ((resource_id, tag) for tag in tags))
            db.execute("UPDATE resources SET category=?,classifier='manual' WHERE id=?", (labels[0][0], resource_id))
            db.execute("DELETE FROM search WHERE rowid=?", (resource_id,))
            db.execute("INSERT INTO search(rowid,name,body,category) VALUES(?,?,?,?)",
                       (resource_id, row["name"], row["body"], " ".join([*(label for pair in labels for label in pair), *tags])))
            library.event(db, resource_id, "Classification and tags edited")
        return detail(resource_id)

    @app.post("/api/resources/{resource_id}/retry", status_code=202)
    def retry(resource_id: int):
        with library.connect() as db:
            result = db.execute("UPDATE resources SET attempts=0,retry_at=0,status='queued' "
                                "WHERE id=? AND status='failed'", (resource_id,))
            if not result.rowcount:
                raise HTTPException(409, "Only failed resources can be retried.")
            library.event(db, resource_id, "Manual retry queued")
        return {"status": "queued"}

    @app.post("/api/resources/{resource_id}/{action}", status_code=202)
    def control_resource(resource_id: int, action: str):
        transitions = {"pause": ("paused", ("queued", "processing")), "resume": ("queued", ("paused",)),
                       "cancel": ("cancelled", ("queued", "processing", "paused"))}
        if action not in transitions:
            raise HTTPException(400, "Unknown ingestion action")
        target, allowed = transitions[action]
        placeholders = ",".join("?" for _ in allowed)
        with library.connect() as db:
            if not db.execute(f"UPDATE resources SET status=?,retry_at=0 WHERE id=? AND status IN ({placeholders})",
                              (target, resource_id, *allowed)).rowcount:
                raise HTTPException(409, "Resource state does not allow that action")
            library.event(db, resource_id, f"Ingestion {target}")
        return {"status": target}
    @app.get("/api/summary")
    def summary():
        with library.connect() as db:
            return {
                "statuses": dict(db.execute("SELECT status,count(*) FROM resources GROUP BY status")),
                "categories": dict(db.execute("SELECT category,count(DISTINCT resource_id) FROM classifications "
                                              "GROUP BY category ORDER BY category")),
                "events": [dict(row) for row in db.execute("SELECT * FROM events ORDER BY id DESC LIMIT 100")],
                "scans": sources.scans(),
                "system": monitor.latest,
                "workers": dict(monitor.heartbeats),
                "resource_bytes": dict(db.execute("SELECT status,coalesce(sum(length(payload)),0) FROM resources GROUP BY status")),
                "embedding_jobs": [dict(row) for row in db.execute("""
                    SELECT model,digest,status,count(*) AS count FROM embedding_jobs GROUP BY model,digest,status
                """)],
            }

    @app.get("/api/stream")
    async def stream(request: Request):
        async def updates():
            last = None
            while not await request.is_disconnected():
                snapshot = await asyncio.to_thread(summary)
                if snapshot != last:
                    yield f"data: {json.dumps(snapshot)}\n\n"
                    last = snapshot
                else:
                    yield ": heartbeat\n\n"
                await asyncio.sleep(1)
        return StreamingResponse(updates(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache"})

    dist = ROOT / "web" / "dist"
    if (dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def index():
        if not (dist / "index.html").exists():
            raise HTTPException(503, "Build the frontend with INSTALL.cmd.")
        return FileResponse(dist / "index.html")

    return app


app = create_app()
