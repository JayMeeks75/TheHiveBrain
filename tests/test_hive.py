from fastapi.testclient import TestClient

import hive
import storage


def app_at(path, classify=None):
    return hive.create_app(path, classify or (lambda *_: ("Technology", "test classifier")), run_worker=False)


def test_ingestion_search_and_restart(tmp_path):
    app = app_at(tmp_path)
    with TestClient(app) as client:
        response = client.post("/api/resources", files=[
            ("files", ("guide.html", b"<p>SQLite WAL is durable</p><script>hiddenword</script>")),
            ("files", ("invalid.exe", b"binary")),
        ])
        assert response.status_code == 202
        accepted, rejected = response.json()
        assert rejected["error"].startswith("Unsupported")
        duplicate = client.post("/api/resources",
                                files={"files": ("guide.html", b"<p>SQLite WAL is durable</p><script>hiddenword</script>")})
        assert duplicate.json()[0]["duplicate"]
        assert app.state.library.process_one()
        assert client.get("/api/resources", params={"q": "SQLite WAL", "category": "Technology"}).json()[0]["id"] == accepted["id"]
        assert client.get("/api/resources", params={"q": "hiddenword"}).json() == []
        assert client.get("/api/summary").json()["statuses"] == {"ready": 1}
    with TestClient(app_at(tmp_path)) as client:
        assert "SQLite WAL" in client.get(f"/api/resources/{accepted['id']}").json()["body"]


def test_interrupted_job_recovers_after_restart(tmp_path):
    app = app_at(tmp_path)
    with TestClient(app) as client:
        resource = client.post("/api/notes", data={"title": "Recovery", "body": "A durable note"}).json()
        with app.state.library.connect() as db:
            db.execute("UPDATE resources SET status='processing',attempts=1 WHERE id=?", (resource["id"],))
    restarted = app_at(tmp_path)
    with TestClient(restarted) as client:
        assert client.get("/api/summary").json()["statuses"] == {"queued": 1}
        assert restarted.state.library.process_one()
        detail = client.get(f"/api/resources/{resource['id']}").json()
        assert detail["status"] == "ready"
        assert any("Interrupted job recovered" in event["message"] for event in client.get("/api/summary").json()["events"])


def test_second_backup_recovers_corrupt_database(tmp_path):
    app = app_at(tmp_path)
    with TestClient(app) as client:
        resource = client.post("/api/notes", data={"title": "Backup", "body": "Restorable data"}).json()
        app.state.library.backup()
        assert app.state.library.process_one()
        app.state.library.backup()
    (tmp_path / "hive.sqlite3").write_bytes(b"damaged primary")
    (tmp_path / "backup-1.sqlite3").write_bytes(b"damaged latest")
    restarted = app_at(tmp_path)
    with TestClient(restarted) as client:
        assert restarted.state.library.process_one()
        assert client.get(f"/api/resources/{resource['id']}").json()["status"] == "ready"
        assert any("generation 2" in event["message"] for event in client.get("/api/summary").json()["events"])
        assert any(tmp_path.glob("quarantine-*.sqlite3"))


def test_automatic_retry_then_manual_recovery(tmp_path):
    def failing(*_):
        raise RuntimeError("simulated parser failure")

    app = app_at(tmp_path, failing)
    with TestClient(app) as client:
        resource = client.post("/api/notes", data={"title": "Retry", "body": "Retry me"}).json()
        library = app.state.library
        for _ in range(3):
            assert library.process_one()
            with library.connect() as db:
                db.execute("UPDATE resources SET retry_at=0")
        assert client.get("/api/summary").json()["statuses"] == {"failed": 1}
        assert client.post(f"/api/resources/{resource['id']}/retry").status_code == 202
        library.classifier = lambda *_: ("General", "test classifier")
        assert library.process_one()
        assert client.get("/api/summary").json()["statuses"] == {"ready": 1}


def test_offline_categorization(monkeypatch):
    def unavailable(*args, **kwargs):
        raise OSError("Ollama offline")

    monkeypatch.setattr(storage, "urlopen", unavailable)
    assert storage.categorize("notes.txt", "Python software and code") == ("Technology", "Local rules")


def test_cross_origin_write_is_blocked(tmp_path):
    with TestClient(app_at(tmp_path)) as client:
        response = client.post("/api/notes", headers={"Origin": "https://example.org"},
                               data={"title": "A", "body": "B"})
        assert response.status_code == 403
def test_chunked_request_is_bounded(tmp_path, monkeypatch):
    monkeypatch.setenv("HIVE_MAX_BATCH_BYTES", "128")
    with TestClient(app_at(tmp_path)) as client:
        payload = iter((b'{"unused":"', b'x' * (2 * 1024 * 1024 + 129), b'"}'))
        result = client.post("/api/sources", content=payload, headers={"Content-Type": "application/json"})
        assert result.status_code == 413
