import io
import subprocess
from zipfile import ZipFile

from fastapi.testclient import TestClient

from hive import create_app


def zip_data(entries):
    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        for name, payload in entries:
            archive.writestr(name, payload)
    return stream.getvalue()


def test_folder_scan_controls_restart_provenance_and_watch(tmp_path):
    folder = tmp_path / "original"
    nested = folder / "nested"
    nested.mkdir(parents=True)
    original = nested / "notes.txt"
    original.write_bytes(b"Original content")
    second = tmp_path / "second"
    second.mkdir()
    (second / "copy.md").write_bytes(original.read_bytes())
    data = tmp_path / "data"
    with TestClient(create_app(data, run_worker=False)) as client:
        results = client.post("/api/sources", json=[
            {"kind": "folder", "location": str(folder), "watched": True},
            {"kind": "folder", "location": str(second)},
        ]).json()
        first, other = (item["scan_id"] for item in results)
        assert client.post(f"/api/scans/{first}/pause").status_code == 200
        assert client.post(f"/api/scans/{other}/cancel").status_code == 200
        assert not client.app.state.sources.tick()
        assert client.post(f"/api/scans/{first}/resume").status_code == 200
        with client.app.state.library.connect() as db:
            db.execute("UPDATE scans SET status='scanning' WHERE id=?", (first,))
    with TestClient(create_app(data, run_worker=False)) as client:
        assert client.app.state.sources.tick()
        while client.app.state.sources.deliver():
            pass
        resource = client.get("/api/resources").json()[0]
        assert client.get(f"/api/resources/{resource['id']}").json()["provenance"][0]["path"] == "nested/notes.txt"
        (folder / "new.txt").write_text("New content")
        with client.app.state.library.connect() as db:
            db.execute("UPDATE sources SET next_scan=0")
        assert client.app.state.sources.tick()
        while client.app.state.sources.deliver():
            pass
        assert client.get("/api/scans").json()[0]["duplicates"] == 1
        assert original.read_bytes() == b"Original content"


def test_archive_validation_and_deduplication(tmp_path):
    with TestClient(create_app(tmp_path / "data", run_worker=False)) as client:
        invalid = zip_data([("valid.txt", b"data"), ("../escape.txt", b"bad")])
        assert "Unsafe archive" in client.post("/api/resources", files={"files": ("bad.zip", invalid)}).json()[0]["error"]
        assert client.get("/api/resources").json() == []
        valid = zip_data([("nested/valid.txt", b"data"), ("another.txt", b"data")])
        first, second = client.post("/api/resources", files={"files": ("safe.zip", valid)}).json()
        assert first["id"] == second["id"]
        assert second["duplicate"]
        assert len(client.get(f"/api/resources/{first['id']}").json()["provenance"]) == 2


def test_local_git_reads_committed_content(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git = ["git", "-C", str(repo)]
    subprocess.run([*git, "init", "-q"], check=True)
    file = repo / "doc.txt"
    file.write_text("Committed version")
    subprocess.run([*git, "add", "doc.txt"], check=True)
    subprocess.run([*git, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "fixture"], check=True)
    file.write_text("Working tree version")
    with TestClient(create_app(tmp_path / "data", run_worker=False)) as client:
        client.post("/api/sources", json=[{"kind": "git", "location": str(repo)}])
        assert client.app.state.sources.tick()
        while client.app.state.sources.deliver():
            pass
        with client.app.state.library.connect() as db:
            assert db.execute("SELECT payload FROM resources").fetchone()[0] == b"Committed version"
        assert file.read_text() == "Working tree version"


def test_network_failure_retries_and_quarantines(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        raise OSError("network unavailable")

    monkeypatch.setattr("source_network.public_get", offline)
    with TestClient(create_app(tmp_path / "data", run_worker=False)) as client:
        scan = client.post("/api/sources", json=[{"kind": "website", "location": "https://example.com/"}]).json()[0]
        for _ in range(3):
            assert client.app.state.sources.tick()
            with client.app.state.library.connect() as db:
                db.execute("UPDATE scans SET retry_at=0")
        assert client.get("/api/scans").json()[0]["status"] == "failed"
        assert client.post(f"/api/scans/{scan['scan_id']}/retry").json()["status"] == "queued"
def test_github_adapter_routes_bounded_zip(tmp_path, monkeypatch):
    data = zip_data([("repo-main/docs/index.md", b"GitHub documentation"), ("repo-main/LICENSE", b"MIT license")])
    def fetch(url, limit):
        assert url == "https://codeload.github.com/example/project/zip/HEAD"
        assert len(data) < limit
        return url, "application/zip", data
    monkeypatch.setattr("source_network.public_get", fetch)
    app = create_app(tmp_path / "data", run_worker=False)
    with TestClient(app) as client:
        scan = client.post("/api/sources", json=[{"kind": "github", "location": "https://github.com/example/project"}]).json()[0]
        assert app.state.sources.tick()
        assert app.state.sources.deliver()
        assert app.state.sources.deliver()
        detail = client.get(f"/api/scans/{scan['scan_id']}").json()
        assert {item["item_key"] for item in detail["resources"]} == {
            "repo-main/docs/index.md", "repo-main/LICENSE",
        }
