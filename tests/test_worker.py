import subprocess
import sys

from fastapi.testclient import TestClient

from hive import create_app


def test_abrupt_worker_exit_unlocks_and_requeues(tmp_path):
    root = tmp_path / "database"
    application = create_app(root, classifier=lambda *_: ("Technology", "test"), run_worker=False)
    with TestClient(application) as client:
        resource = client.post("/api/notes", data={"title": "Interrupted", "body": "Recover abrupt exit"}).json()
    code = """import os,sys
from pathlib import Path
from recovery import maintenance_lock
from storage import Library
library = Library(Path(sys.argv[1]))
with maintenance_lock(library.root):
    with library.connect() as db:
        db.execute("UPDATE resources SET status='processing',attempts=1")
    os._exit(29)
"""
    child = subprocess.run([sys.executable, "-c", code, str(root)], timeout=15, check=False)
    assert child.returncode == 29
    with TestClient(application) as client:
        assert client.get(f"/api/resources/{resource['id']}").json()["status"] == "queued"
        for action, expected in (("pause", "paused"), ("resume", "queued"), ("cancel", "cancelled")):
            assert client.post(f"/api/resources/{resource['id']}/{action}").json()["status"] == expected
        assert not application.state.library.process_one()


def test_scheduled_scraper_checkpoints_scoped_pages(tmp_path, monkeypatch):
    project = tmp_path / "scrapers"
    script = project / "recursive_crawler" / "1recursive_crawler.py"
    script.parent.mkdir(parents=True)
    script.write_text('START_URLS = [{"url": "https://example.com/docs/", "stay_under": "/docs/"}]\nMAX_DEPTH = 2')
    monkeypatch.setenv("HIVE_SCRAPER_ROOT", str(project))
    downloaded = []

    def fetch(url, *args, **kwargs):
        downloaded.append(url)
        html = b'<p>Fixture</p>'
        if url.endswith("/docs/"):
            html = b'<a href="child.html">Child</a><a href="/unrelated.html">Outside</a>'
        return url, "text/html", html

    monkeypatch.setattr("scraper_adapters.approved_fetch", fetch)
    application = create_app(tmp_path / "db", run_worker=False)
    with TestClient(application) as client:
        source = client.post("/api/sources", json=[
            {"kind": "xs-crawl", "location": "all", "interval_seconds": 60},
        ]).json()[0]
        poll = iter((False, True, True))
        assert application.state.sources.tick(lambda: next(poll, True))
        assert client.get("/api/scans").json()[0]["status"] == "queued"
        assert client.get(f"/api/scans/{source['scan_id']}").json()["resources"][0]["status"] == "pending"
        with application.state.library.connect() as db:
            db.execute("UPDATE scans SET retry_at=0")
        assert application.state.sources.tick()
        while application.state.sources.deliver():
            pass
        assert client.get("/api/scans").json()[0]["accepted"] == 2
        assert downloaded.count("https://example.com/docs/") == 1
        assert not any("unrelated" in url for url in downloaded)
