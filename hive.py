import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import re

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from zipfile import BadZipFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from storage import IntakeError, Library
from recovery import maintenance_lock
from sources import Sources, archive_members


ROOT = Path(__file__).resolve().parent


class SourceInput(BaseModel):
    kind: str
    location: str = Field(min_length=1, max_length=4000)
    watched: bool = False


def create_app(root=None, classifier=None, run_worker=True):
    library = Library(Path(root or os.getenv("HIVE_DATA_DIR", ROOT / "data")).resolve(), classifier)
    sources = Sources(library)

    async def worker(stop):
        while not stop.is_set():
            try:
                await asyncio.to_thread(library.retry_interrupted, "Worker recovered an unfinished status update")
                if await asyncio.to_thread(library.process_one):
                    continue
                if await asyncio.to_thread(sources.tick):
                    continue
            except Exception:
                library.log.exception("Worker error. Processing will resume automatically.")
            try:
                await asyncio.wait_for(stop.wait(), timeout=1)
            except TimeoutError:
                pass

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
            stop = asyncio.Event()
            task = asyncio.create_task(worker(stop)) if run_worker else None
            try:
                yield
            finally:
                stop.set()
                if task:
                    await task
                for handler in library.log.handlers[:]:
                    handler.close()
                    library.log.removeHandler(handler)

    app = FastAPI(title="HIVE", lifespan=lifespan)
    app.state.library = library
    app.state.sources = sources

    @app.exception_handler(IntakeError)
    async def intake_error(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    @app.get("/api/sources")
    def list_sources():
        return sources.list()

    @app.post("/api/sources", status_code=202)
    def add_sources(items: list[SourceInput]):
        if not items or len(items) > 50:
            raise HTTPException(400, "Provide one to 50 source locations")
        results = []
        for item in items:
            try:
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

    @app.get("/api/scans")
    def list_scans():
        return sources.scans()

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
        return await call_next(request)

    @app.get("/api/health")
    def health():
        with library.connect() as db:
            db.execute("SELECT 1 FROM resources LIMIT 1")
        return {"status": "ok"}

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
            except (IntakeError, BadZipFile, NotImplementedError) as exc:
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
            conditions.append("r.category=?")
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
        return {**dict(row), "provenance": provenance}

    @app.post("/api/resources/{resource_id}/retry", status_code=202)
    def retry(resource_id: int):
        with library.connect() as db:
            result = db.execute("UPDATE resources SET attempts=0,retry_at=0,status='queued' "
                                "WHERE id=? AND status='failed'", (resource_id,))
            if not result.rowcount:
                raise HTTPException(409, "Only failed resources can be retried.")
            library.event(db, resource_id, "Manual retry queued")
        library.safeguard()
        return {"status": "queued"}

    @app.get("/api/summary")
    def summary():
        with library.connect() as db:
            return {
                "statuses": dict(db.execute("SELECT status,count(*) FROM resources GROUP BY status")),
                "categories": dict(db.execute("SELECT category,count(*) FROM resources "
                                              "WHERE status='ready' GROUP BY category ORDER BY category")),
                "events": [dict(row) for row in db.execute("SELECT * FROM events ORDER BY id DESC LIMIT 100")],
            }

    @app.get("/api/stream")
    async def stream():
        async def updates():
            last = None
            while True:
                snapshot = await asyncio.to_thread(summary)
                revision = snapshot["events"][0]["id"] if snapshot["events"] else 0
                if revision != last:
                    yield f"data: {json.dumps(snapshot)}\n\n"
                    last = revision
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
