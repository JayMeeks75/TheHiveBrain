import io
import json
import os
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from hive import create_app
from knowledge import Knowledge, load_registry
from storage import IntakeError

PROJECT = Path(__file__).resolve().parent.parent
TARGETS = {"Python", "uv", "Git", "PowerShell", "Windows", "Ollama", "Hugging Face", "FastAPI", "Pydantic",
           "SQLite", "React", "TypeScript", "LangChain", "LangGraph", "CrewAI", "Model Context Protocol",
           "Retrieval-augmented generation", "Agent skills", "Testing", "Software architecture", "Secure coding"}
REGISTRY = {
    "version": "test-1",
    "subjects": [
        {"id": "sqlite", "name": "SQLite", "priority": 5, "anchors": ["sqlite"],
         "sources": [{"id": "sqlite-docs", "title": "SQLite docs", "url": "https://sqlite.example/",
                      "license": "public-domain", "prefixes": ["https://sqlite.example/"]}],
         "subtopics": [
             {"id": "wal", "name": "WAL", "keywords": ["write-ahead", "wal"], "min_documents": 1,
              "min_authoritative": 1, "max_age_days": 30, "documents": [
                  {"id": "sqlite-wal", "title": "WAL", "source": "sqlite-docs",
                   "urls": ["https://sqlite.example/wal.html", "https://mirror.example/wal.html"]}]},
             {"id": "fts", "name": "FTS", "keywords": ["fts5"], "min_documents": 1, "min_authoritative": 1,
              "max_age_days": 30, "documents": [
                  {"id": "sqlite-fts", "title": "FTS5", "source": "sqlite-docs",
                   "urls": ["https://sqlite.example/fts5.html"]}]}]},
        {"id": "fastapi", "name": "FastAPI", "priority": 3, "anchors": ["fastapi"],
         "sources": [{"id": "fastapi-docs", "title": "FastAPI", "url": "https://fastapi.example/", "license": "MIT",
                      "prefixes": ["https://fastapi.example/"]}],
         "subtopics": [{"id": "tutorial", "name": "Tutorial", "keywords": ["path operation"], "min_documents": 2,
                        "min_authoritative": 1, "max_age_days": 30, "documents": [
                            {"id": "fastapi-tutorial", "title": "Tutorial", "source": "fastapi-docs",
                             "adapter": "crawl", "depth": 1, "urls": ["https://fastapi.example/tutorial/"]}]}]},
        {"id": "tools", "name": "Tools", "priority": 1, "anchors": ["tool"],
         "sources": [{"id": "tool-repo", "title": "Tool repository", "url": "https://github.com/example/tool",
                      "kind": "repository", "prefixes": ["https://github.com/example/tool"]}],
         "subtopics": [{"id": "repo", "name": "Repository", "keywords": ["install"], "documents": [
             {"id": "tool-repo-archive", "title": "Tool repository", "source": "tool-repo", "adapter": "github",
              "urls": ["https://github.com/example/tool"]}]}]},
    ],
}


def html(title, body):
    return "text/html", f"<html><head><title>{title}</title></head><body><p>{body}</p></body></html>".encode()


WAL = html("Write-Ahead Logging - SQLite 3.51", "SQLite write-ahead logging (WAL) lets readers continue while "
           "a writer commits a transaction to the log. " * 6)
FTS = html("FTS5", "The SQLite FTS5 extension provides full-text search with bm25 ranking for documents. " * 6)


class Web:
    def __init__(self, pages):
        self.pages = dict(pages)
        self.fetched = []
        self.hook = None

    def __call__(self, url, limit, scope=None, robots_cache=None):
        self.fetched.append(url)
        if self.hook:
            self.hook(url)
        if url not in self.pages:
            raise FileNotFoundError("HTTP status 404")
        mime, data = self.pages[url]
        return url, mime, data


@pytest.fixture
def env(tmp_path, monkeypatch):
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps(REGISTRY))
    monkeypatch.setenv("HIVE_KNOWLEDGE_REGISTRY", str(registry))
    monkeypatch.setenv("HIVE_KNOWLEDGE_LLM", "0")
    web = Web({"https://sqlite.example/wal.html": WAL, "https://sqlite.example/fts5.html": FTS})
    monkeypatch.setattr("scraper_adapters.approved_fetch", web)

    def offline(url, limit, validate=None):
        raise IntakeError(403, "Network access is disabled in tests")
    monkeypatch.setattr("source_network.public_get", offline)
    return {"root": tmp_path / "data", "web": web, "registry": registry}


def start(env, judge=None):
    app = create_app(env["root"], classifier=lambda *_: ("Technology", "test"), run_worker=False)
    if judge:
        app.state.knowledge.judge = judge
    return app, TestClient(app)


def drive(app, rounds=60):
    knowledge, sources, library = app.state.knowledge, app.state.sources, app.state.library
    for _ in range(rounds):
        busy = [knowledge.tick(), not knowledge.blocked() and sources.tick(lambda: knowledge.blocked() is not None),
                sources.deliver(), library.process_one()]
        if not any(busy):
            return
    raise AssertionError("Pipeline did not settle")


def job_for(client, url):
    return next(job for job in client.get("/api/knowledge/jobs").json() if job["url"] == url)


def rows(app, sql, *args):
    with app.state.library.connect() as db:
        return [dict(row) for row in db.execute(sql, args)]


def test_shipped_registry_covers_initial_targets_with_official_sources():
    data, digest = load_registry(PROJECT / "knowledge_registry.json")
    assert {subject["name"] for subject in data["subjects"]} == TARGETS
    assert len(digest) == 64
    for subject in data["subjects"]:
        assert subject["sources"] and subject["subtopics"]
        for topic in subject["subtopics"]:
            assert topic["documents"], (subject["id"], topic["id"])
            for document in topic["documents"]:
                assert all(url.startswith("https://") for url in document["urls"])


def test_registry_validation_rejects_bad_definitions(tmp_path):
    for broken in ({**REGISTRY, "subjects": [REGISTRY["subjects"][0], REGISTRY["subjects"][0]]},
                   json.loads(json.dumps(REGISTRY).replace("https://sqlite.example/wal.html", "ftp://x/wal"))):
        path = tmp_path / "broken.json"
        path.write_text(json.dumps(broken))
        with pytest.raises(ValueError):
            load_registry(path)


def test_analysis_prioritizes_gaps_without_collecting(env):
    app, client = start(env)
    with client:
        drive(app)
        queue = client.get("/api/knowledge/jobs?scope=queue").json()
        assert [job["status"] for job in queue] == ["proposed"] * 4
        assert queue[0]["subject_id"] == "sqlite" and queue[-1]["subject_id"] == "tools"
        assert env["web"].fetched == []
        overview = client.get("/api/knowledge/overview").json()
        assert overview["controls"]["mode"] == "manual" and overview["coverage"] == 0
        assert {gap["type"] for gap in client.get("/api/knowledge/gaps").json()} >= {
            "missing_document", "insufficient_depth", "no_authoritative_source"}
        assert rows(app, "SELECT count(*) AS n FROM kn_growth")[0]["n"] == 3


def test_existing_indexed_resources_satisfy_requirements(env):
    app, client = start(env)
    with client:
        library = app.state.library
        library.submit("wal.html", WAL[1], "https://sqlite.example/wal.html", "https://sqlite.example/wal.html")
        assert library.process_one()
        client.post("/api/knowledge/analyze")
        wal = next(topic for subject in client.get("/api/knowledge/coverage").json()
                   for topic in subject["subtopics"] if topic["id"] == "sqlite/wal")
        assert wal["coverage"] == 1.0 and wal["documents"][0]["present"]
        assert "https://sqlite.example/wal.html" not in [job["url"] for job in client.get("/api/knowledge/jobs").json()]


def test_approved_job_collects_verifies_indexes_and_preserves_provenance(env):
    app, client = start(env)
    with client:
        client.post("/api/knowledge/analyze")
        job = job_for(client, "https://sqlite.example/wal.html")
        assert client.post(f"/api/knowledge/jobs/{job['id']}/approve").json()["status"] == "approved"
        drive(app)
        assert job_for(client, job["url"])["status"] == "complete"
        version = client.get("/api/knowledge/versions?document=sqlite-wal").json()[0]
        assert (version["url"], version["revision"], version["changed"]) == (job["url"], 1, 1)
        assert version["license"] == "public-domain" and version["license_basis"] == "registry-declared"
        assert version["detected_version"] == "3.51" and version["collected"]
        assert version["collector"] == "xs-knowledge" and version["collector_version"].startswith("knowledge-registry-test-1")
        resource = client.get(f"/api/resources/{version['resource_id']}").json()
        assert resource["status"] == "ready"
        assert {"source": job["url"], "path": job["url"]} in [
            {key: item[key] for key in ("source", "path")} for item in resource["provenance"]]
        original = client.get(f"/api/knowledge/versions/{version['id']}/original")
        assert original.content == WAL[1]
        assert original.headers["x-content-type-options"] == "nosniff"
        assert original.headers["content-type"] == "application/octet-stream"
        assert original.headers["content-disposition"].startswith("attachment")
        checks = rows(app, "SELECT checks FROM kn_verifications")[0]["checks"]
        assert all(check["ok"] for check in json.loads(checks))
        freshness = {item["id"]: item for item in client.get("/api/knowledge/freshness").json()}
        assert freshness["sqlite-wal"]["status"] == "fresh"
        assert next(source for source in client.get("/api/knowledge/sources").json()["health"]
                    if source["url"] == job["url"])["status"] == "healthy"


def test_verification_rejects_executables_and_error_pages_and_holds_irrelevant(env):
    judged = []
    app, client = start(env, judge=lambda *args: judged.append(args) or None)
    env["web"].pages.update({
        "https://sqlite.example/tool.txt": ("text/plain", b"MZ\x90\x00" + b"\x00" * 400),
        "https://sqlite.example/missing.html": html("Not found", "404 page not found"),
        "https://sqlite.example/fts5.html": html("Cooking", "Bake the bread at a moderate heat for an hour. " * 10),
    })
    with client:
        exe = client.post("/api/knowledge/requests", json={"topic": "sqlite binary",
                                                           "url": "https://sqlite.example/tool.txt"}).json()
        soft = client.post("/api/knowledge/requests", json={"topic": "sqlite page",
                                                            "url": "https://sqlite.example/missing.html"}).json()
        drive(app)
        fts = job_for(client, "https://sqlite.example/fts5.html")
        client.post(f"/api/knowledge/jobs/{fts['id']}/approve")
        drive(app)
        statuses = {job["url"]: job["status"] for job in client.get("/api/knowledge/jobs").json()}
        assert statuses["https://sqlite.example/tool.txt"] == "failed"
        assert statuses["https://sqlite.example/missing.html"] == "failed"
        assert statuses["https://sqlite.example/fts5.html"] == "review"
        assert judged, "the local model is consulted only when deterministic relevance fails"
        rejected = rows(app, "SELECT name,payload,status FROM collection_outbox WHERE status='rejected' ORDER BY id")
        assert rejected[0]["payload"].startswith(b"MZ"), "rejected originals are preserved, not indexed"
        assert rows(app, "SELECT count(*) AS n FROM resources")[0]["n"] == 0
        reasons = client.get("/api/knowledge/quality").json()["failure_reasons"]
        assert reasons["not_executable"] == 1 and reasons["not_error_page"] == 1 and reasons["relevance"] == 1
        assert {exe["subject_id"], soft["subject_id"]} == {"sqlite"}
        held = client.get("/api/knowledge/review").json()
        assert len(held) == 1
        assert client.post(f"/api/knowledge/review/{held[0]['id']}/approve").json()["status"] == "pending"
        drive(app)
        assert job_for(client, "https://sqlite.example/fts5.html")["status"] == "complete"


def test_downloaded_code_is_stored_as_data_and_never_executed(env, monkeypatch):
    archive = io.BytesIO()
    with ZipFile(archive, "w") as bundle:
        bundle.writestr("tool-main/README.md", "# Tool\n\nRun the installer to install the tool.")
        bundle.writestr("tool-main/install.ps1", "Start-Process calc.exe\n")
        bundle.writestr("tool-main/setup.py", "import os\nos.system('calc')\n")
        bundle.writestr("tool-main/payload.exe", b"MZ\x90\x00binary")
    monkeypatch.setattr("source_network.public_get", lambda url, limit, validate=None: (url, "application/zip",
                                                                                         archive.getvalue()))
    app, client = start(env)
    with client:
        client.post("/api/knowledge/analyze")
        job = job_for(client, "https://github.com/example/tool")

        def forbidden(*args, **kwargs):
            raise AssertionError(f"Attempted to execute: {args!r}")

        for name in ("Popen", "run", "call", "check_call", "check_output"):
            monkeypatch.setattr(subprocess, name, forbidden)
        for name in ("system", "startfile", "execv", "execve", "spawnv", "popen"):
            if hasattr(os, name):
                monkeypatch.setattr(os, name, forbidden)
        client.post(f"/api/knowledge/jobs/{job['id']}/approve")
        drive(app)
        assert job_for(client, job["url"])["status"] == "complete"
        stored = {row["name"]: row for row in rows(app, "SELECT name,payload,status FROM resources")}
        assert stored["install.ps1"]["payload"] == b"Start-Process calc.exe\n"
        assert "payload.exe" not in stored
        assert rows(app, "SELECT count(*) AS n FROM kn_verifications WHERE contains_code=1")[0]["n"] == 2
    written = [path.name for path in env["root"].rglob("*") if path.is_file()]
    assert not [name for name in written if Path(name).suffix in {".ps1", ".py", ".exe", ".md"}], written


def test_refresh_detects_changes_and_retains_history(env):
    app, client = start(env)
    with client:
        client.post("/api/knowledge/analyze")
        client.post(f"/api/knowledge/jobs/{job_for(client, 'https://sqlite.example/wal.html')['id']}/approve")
        drive(app)

        def age():
            with app.state.library.connect() as db:
                db.execute("UPDATE kn_versions SET collected='2000-01-01 00:00:00'")
                db.execute("UPDATE provenance SET discovered='2000-01-01 00:00:00'")
                db.execute("UPDATE kn_jobs SET finished=1")
        age()
        assert {item["id"]: item for item in client.get("/api/knowledge/freshness").json()}["sqlite-wal"]["status"] == "stale"
        env["web"].pages["https://sqlite.example/wal.html"] = html(
            "Write-Ahead Logging - SQLite 3.52", "SQLite write-ahead logging now checkpoints automatically. " * 8)
        client.post("/api/knowledge/analyze")
        refresh = job_for(client, "https://sqlite.example/wal.html")
        assert refresh["kind"] == "refresh" and refresh["status"] == "proposed"
        client.post(f"/api/knowledge/jobs/{refresh['id']}/approve")
        drive(app)
        age()
        client.post("/api/knowledge/analyze")
        client.post(f"/api/knowledge/jobs/{job_for(client, 'https://sqlite.example/wal.html')['id']}/approve")
        drive(app)
        history = client.get("/api/knowledge/versions?document=sqlite-wal").json()
        assert [(item["revision"], item["changed"], item["current"]) for item in history] == [(2, 0, 1), (2, 1, 0), (1, 1, 0)]
        assert history[1]["detected_version"] == "3.52" and history[2]["detected_version"] == "3.51"
        assert len({item["resource_id"] for item in history}) == 2
        assert all(item["resource_status"] == "ready" for item in history)


def test_failed_sources_fall_back_to_registered_alternatives(env):
    app, client = start(env)
    del env["web"].pages["https://sqlite.example/wal.html"]
    del env["web"].pages["https://sqlite.example/fts5.html"]
    env["web"].pages["https://mirror.example/wal.html"] = WAL
    with client:
        client.put("/api/knowledge/settings", json={"retry_cooldown_hours": 0})
        for _ in range(2):
            client.post("/api/knowledge/analyze")
            for url in ("https://sqlite.example/wal.html", "https://sqlite.example/fts5.html"):
                client.post(f"/api/knowledge/jobs/{job_for(client, url)['id']}/approve")
            drive(app)
        health = {item["url"]: item for item in client.get("/api/knowledge/sources").json()["health"]}
        assert health["https://sqlite.example/wal.html"]["status"] == "failed"
        assert health["https://sqlite.example/wal.html"]["failures"] == 2
        client.post("/api/knowledge/analyze")
        alternative = job_for(client, "https://mirror.example/wal.html")
        assert alternative["document_id"] == "sqlite-wal"
        gaps = {gap.get("document_id"): gap["type"] for gap in client.get("/api/knowledge/gaps").json()}
        assert gaps["sqlite-fts"] == "sources_failed"
        client.post(f"/api/knowledge/jobs/{alternative['id']}/approve")
        drive(app)
        assert job_for(client, "https://mirror.example/wal.html")["status"] == "complete"
        retried = client.post(f"/api/knowledge/jobs/{job_for(client, 'https://sqlite.example/fts5.html')['id']}/retry")
        assert retried.json()["status"] == "approved"


def test_budgets_concurrency_and_storage_limits(env):
    app, client = start(env)
    tutorial = "https://fastapi.example/tutorial/"
    links = "".join(f'<a href="page-{index}.html">Page {index}</a>' for index in range(6))
    env["web"].pages[tutorial] = html("FastAPI tutorial", "FastAPI path operation tutorial index. " * 8 + links)
    for index in range(6):
        env["web"].pages[f"{tutorial}page-{index}.html"] = html(
            f"Page {index}", f"FastAPI path operation lesson {index} explains request bodies. " * 8)
    knowledge = app.state.knowledge
    with client:
        assert client.put("/api/knowledge/settings", json={"max_concurrent_jobs": 1, "per_job_max_items": 3}).status_code == 200
        client.post("/api/knowledge/analyze")
        for url in (tutorial, "https://sqlite.example/wal.html"):
            client.post(f"/api/knowledge/jobs/{job_for(client, url)['id']}/approve")
        assert knowledge.dispatch_one()
        assert not knowledge.dispatch_one() and knowledge.last_blocker == "Concurrency limit reached"
        drive(app)
        crawl = job_for(client, tutorial)
        assert crawl["scan"]["processed"] == 3 and crawl["status"] == "complete"
        assert any("item budget of 3" in log["message"] for log in client.get(f"/api/scans/{crawl['scan_id']}").json()["logs"])
        assert job_for(client, "https://sqlite.example/wal.html")["status"] == "complete"
        client.put("/api/knowledge/settings", json={"daily_job_budget": 2})
        client.post(f"/api/knowledge/jobs/{job_for(client, 'https://sqlite.example/fts5.html')['id']}/approve")
        assert not knowledge.dispatch_one() and knowledge.last_blocker == "Daily job budget exhausted"
        settings = knowledge.settings()
        base = {"active_jobs": 0, "jobs_24h": 0, "bytes_24h": 0, "storage_bytes": 0, "free_disk_bytes": 10 ** 15}
        assert Knowledge.budget_blocker({**base, "storage_bytes": settings["storage_limit_bytes"]}, settings).startswith("Knowledge storage")
        assert Knowledge.budget_blocker({**base, "bytes_24h": settings["daily_byte_budget"]}, settings).startswith("Daily byte")
        assert Knowledge.budget_blocker({**base, "free_disk_bytes": 0}, settings).startswith("Free disk")
        assert Knowledge.in_window({"window_start_hour": 22, "window_end_hour": 6}, 23)
        assert not Knowledge.in_window({"window_start_hour": 22, "window_end_hour": 6}, 12)
        assert Knowledge.in_window({"window_start_hour": 0, "window_end_hour": 24}, 12)
        client.put("/api/knowledge/settings", json={"daily_job_budget": 40, "per_job_max_bytes": 1024 * 1024})
        env["web"].pages["https://sqlite.example/fts5.html"] = html("FTS5", "SQLite fts5 " * 120_000)
        drive(app)
        oversized = job_for(client, "https://sqlite.example/fts5.html")
        assert oversized["status"] == "failed"
        assert rows(app, "SELECT count(*) AS n FROM collection_outbox WHERE scan_id=?", oversized["scan_id"])[0]["n"] == 0
        assert client.put("/api/knowledge/settings", json={"per_job_max_items": 0}).status_code == 400
        assert client.put("/api/knowledge/settings", json={"surprise": 1}).status_code == 422
        assert client.put("/api/knowledge/settings", json={"analysis_interval_seconds": 30}).status_code == 400


def test_automatic_mode_requires_current_readiness_and_skips_bulk_crawls(env, monkeypatch):
    app, client = start(env)
    with client:
        assert client.put("/api/knowledge/settings", json={"mode": "automatic"}).status_code == 409
        assert client.post("/api/knowledge/jobs/approve-top").status_code == 409
        report = client.post("/api/knowledge/readiness/run").json()
        assert report["passed"], report
        assert [check["name"] for check in report["checks"]] == [
            "ingestion", "storage", "recovery", "resource_limits", "verification"]
        assert client.put("/api/knowledge/settings", json={"mode": "automatic"}).json()["mode"] == "automatic"
        drive(app)
        statuses = {job["url"]: job["status"] for job in client.get("/api/knowledge/jobs").json()}
        assert statuses["https://sqlite.example/wal.html"] == "complete"
        assert statuses["https://fastapi.example/tutorial/"] == "proposed", "crawls need manual approval"
        monkeypatch.setattr("knowledge.code_digest", lambda: "changed-code")
        assert not app.state.knowledge.readiness_ok()
        assert client.get("/api/knowledge/readiness").json()["current"] is False


def test_pause_and_emergency_stop_halt_collection_and_persist(env):
    app, client = start(env)
    tutorial = "https://fastapi.example/tutorial/"
    links = "".join(f'<a href="page-{index}.html">Page {index}</a>' for index in range(3))
    env["web"].pages[tutorial] = html("FastAPI tutorial", "FastAPI path operation tutorial index. " * 8 + links)
    for index in range(3):
        env["web"].pages[f"{tutorial}page-{index}.html"] = html(
            f"Page {index}", f"FastAPI path operation lesson {index}. " * 10)
    knowledge = app.state.knowledge
    with client:
        client.post("/api/knowledge/analyze")
        job = job_for(client, tutorial)
        client.post(f"/api/knowledge/jobs/{job['id']}/approve")
        assert knowledge.dispatch_one()
        env["web"].hook = lambda url: url == tutorial and knowledge.control("emergency-stop", "test stop")
        assert app.state.sources.tick(lambda: knowledge.blocked() is not None)
        env["web"].hook = None
        job = job_for(client, tutorial)
        assert job["scan"]["status"] == "paused" and job["scan"]["processed"] == 1
        knowledge.reconcile()
        assert job_for(client, tutorial)["status"] == "paused"
        assert client.post("/api/knowledge/control/resume").status_code == 409
        assert client.post(f"/api/knowledge/jobs/{job['id']}/resume").status_code == 409
        assert client.put("/api/knowledge/settings", json={"mode": "automatic"}).status_code == 409
    app, client = start(env)
    with client:
        knowledge = app.state.knowledge
        controls = client.get("/api/knowledge/overview").json()["controls"]
        assert controls["emergency"]["reason"] == "test stop" and controls["blocked"] == "Emergency stop is active"
        client.post("/api/knowledge/control/clear-stop")
        assert knowledge.blocked() == "Collection is paused"
        assert not knowledge.dispatch_one() and knowledge.last_blocker == "Collection is paused"
        client.post("/api/knowledge/control/resume")
        assert knowledge.blocked() is None
        env["web"].fetched.clear()
        drive(app)
        assert job_for(client, tutorial)["status"] == "complete"
        assert sorted(env["web"].fetched) == sorted(f"{tutorial}page-{index}.html" for index in range(3))
        assert len(client.get("/api/knowledge/versions?document=fastapi-tutorial").json()) == 4
        # A global pause returns an in-flight scan to the queue at its checkpoint.
        client.post("/api/knowledge/analyze")
        client.post(f"/api/knowledge/jobs/{job_for(client, 'https://sqlite.example/fts5.html')['id']}/approve")
        assert knowledge.dispatch_one()
        client.post("/api/knowledge/control/pause")
        assert app.state.sources.tick(lambda: knowledge.blocked() is not None)
        assert job_for(client, "https://sqlite.example/fts5.html")["scan"]["status"] == "queued"


CHILD = """
import json, os, sys
sys.path.insert(0, sys.argv[1])
import scraper_adapters
from fastapi.testclient import TestClient
from hive import create_app
pages = json.loads(open(sys.argv[3], encoding="utf-8").read())
scraper_adapters.approved_fetch = lambda url, *a, **k: (url, pages[url][0], pages[url][1].encode())
app = create_app(sys.argv[2], classifier=lambda *_: ("Technology", "test"), run_worker=False)
with TestClient(app) as client:
    knowledge = app.state.knowledge
    knowledge.analyze()
    for job in client.get("/api/knowledge/jobs?scope=queue").json():
        if job["subject_id"] == "sqlite":
            client.post(f"/api/knowledge/jobs/{job['id']}/approve")
    assert knowledge.dispatch_one() and knowledge.dispatch_one()
    assert app.state.sources.tick() and app.state.sources.tick()
    assert knowledge.verify_one()
    with app.state.library.connect() as db:
        db.execute("INSERT INTO kn_runs(kind,origin,started,status) VALUES('analysis','test',0,'running')")
    os._exit(17)
"""


def test_checkpoints_recover_abrupt_exit_exactly_once(env, tmp_path):
    pages = tmp_path / "pages.json"
    pages.write_text(json.dumps({url: [mime, data.decode()] for url, (mime, data) in env["web"].pages.items()}))
    child = subprocess.run([sys.executable, "-c", CHILD, str(PROJECT), str(env["root"]), str(pages)],
                           env={**os.environ}, capture_output=True, timeout=120, check=False)
    assert child.returncode == 17, child.stderr.decode()[-2000:]
    app, client = start(env)
    with client:
        assert rows(app, "SELECT status FROM kn_runs WHERE origin='test'")[0]["status"] == "interrupted"
        assert {row["status"] for row in rows(app, "SELECT status FROM collection_outbox")} == {"pending", "verifying"}
        drive(app)
        assert env["web"].fetched == [], "recovered receipts are not fetched again"
        for url in ("https://sqlite.example/wal.html", "https://sqlite.example/fts5.html"):
            assert job_for(client, url)["status"] == "complete"
        assert rows(app, "SELECT count(*) AS n FROM kn_versions")[0]["n"] == 2
        assert rows(app, "SELECT count(*) AS n FROM resources WHERE status='ready'")[0]["n"] == 2
        knowledge = app.state.knowledge
        knowledge.reconcile()
        assert rows(app, "SELECT count(*) AS n FROM kn_versions")[0]["n"] == 2


def test_manual_research_requests_and_api_surface(env):
    app, client = start(env)
    with client:
        direct = client.post("/api/knowledge/requests", json={
            "topic": "SQLite WAL checkpoints", "url": "https://sqlite.example/wal.html"}).json()
        assert direct["subject_id"] == "sqlite" and direct["job_id"]
        job = job_for(client, "https://sqlite.example/wal.html")
        assert (job["status"], job["priority"], job["kind"]) == ("approved", 150.0, "research")
        assert client.post("/api/knowledge/requests", json={
            "topic": "SQLite again", "url": "https://sqlite.example/wal.html"}).status_code == 409
        idea = client.post("/api/knowledge/requests", json={"topic": "FastAPI streaming responses"}).json()
        assert idea["subject_id"] == "fastapi" and idea["job_id"] is None
        assert client.post("/api/knowledge/requests", json={"topic": "x", "url": "ftp://a"}).status_code == 422
        assert client.post("/api/knowledge/requests", json={"topic": "bad url", "url": "ftp://a/b"}).status_code == 400
        client.post("/api/knowledge/analyze")
        boosted = job_for(client, "https://fastapi.example/tutorial/")
        assert boosted["priority"] > 3 * 10 + 30 + 20
        drive(app)
        assert {item["id"]: item["status"] for item in client.get("/api/knowledge/requests").json()}[direct["id"]] == "complete"
        for path in ("overview", "coverage", "gaps", "jobs", "jobs?scope=active", "sources", "freshness",
                     "versions", "quality", "growth", "settings", "readiness", "requests", "review"):
            assert client.get(f"/api/knowledge/{path}").status_code == 200, path
        growth = client.get("/api/knowledge/growth").json()
        assert growth["library_daily"][0]["resources"] == 1 and "sqlite" in growth["subjects"]
        assert client.post("/api/knowledge/jobs/9999/approve").status_code == 404
        assert client.post(f"/api/knowledge/jobs/{job['id']}/approve").status_code == 409
        assert client.post("/api/knowledge/review/9999/approve").status_code == 409
        assert client.post("/api/knowledge/control/explode").status_code == 422


def test_broken_registry_keeps_previous_definitions_and_library_online(env):
    app, client = start(env)
    with client:
        client.post("/api/knowledge/analyze")
    env["registry"].write_text("{ not json")
    app, client = start(env)
    with client:
        assert client.get("/api/health").json() == {"status": "ok"}
        registry = client.get("/api/knowledge/overview").json()["registry"]
        assert registry["version"] == "test-1" and registry["subjects"] == 3
        assert registry["error"].startswith("JSONDecodeError")
