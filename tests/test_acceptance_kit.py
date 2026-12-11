from hashlib import sha256
import json
import os
from pathlib import Path

from fastapi.testclient import TestClient

from hive import create_app
from tools.make_test_kit import make_kit


def test_kit_bulk_ingestion_and_original_preservation(tmp_path):
    kit = Path(os.environ["HIVE_TEST_KIT"]) if "HIVE_TEST_KIT" in os.environ else tmp_path / "kit"
    if not kit.exists():
        make_kit(kit)
    manifest = json.loads((kit / "SHA256.json").read_text())
    expected = json.loads((kit / "EXPECTED.json").read_text())
    for name, digest in manifest.items():
        assert sha256((kit / name).read_bytes()).hexdigest() == digest
    app = create_app(tmp_path / "data", classifier=lambda *_: ("Technology", "fixture"), run_worker=False)
    with TestClient(app) as client:
        result = client.post("/api/sources", json=[
            {"kind": "folder", "location": str(kit / "bulk")},
            {"kind": "folder", "location": str(kit / "nested")},
        ]).json()
        assert len(result) == 2 and all("scan_id" in source for source in result)
        for _ in result:
            assert app.state.sources.tick()
        while app.state.sources.deliver():
            pass
        while app.state.library.process_one():
            pass
        scans = client.get("/api/scans").json()
        bulk = next(scan for scan in scans if Path(scan["location"]).name == "bulk")
        nested = next(scan for scan in scans if Path(scan["location"]).name == "nested")
        assert bulk["accepted"] == expected["bulk_files"]
        assert nested["accepted"] == expected["nested_unique"]
        assert nested["duplicates"] == expected["nested_duplicates"]
        assert client.get("/api/search", params={"q": "sentinelbulk499", "mode": "keyword"}).json()["hits"]
        for path in sorted((kit / "archives").glob("unsafe-*.zip")):
            result = client.post("/api/resources", files={"files": (path.name, path.read_bytes())}).json()
            assert "error" in result[0]
        assert client.get("/api/summary").json()["statuses"] == {"ready": 501}
    for name, digest in manifest.items():
        assert sha256((kit / name).read_bytes()).hexdigest() == digest


def test_kit_website_intake_and_access_rules(tmp_path, monkeypatch):
    kit = Path(os.environ["HIVE_TEST_KIT"]) if "HIVE_TEST_KIT" in os.environ else tmp_path / "kit"
    if not kit.exists():
        make_kit(kit)
    requested = []

    def transport(url, limit, validate=None):
        if validate:
            validate(url)
        requested.append(url)
        name = url.rsplit("/", 1)[-1]
        if name == "private":
            raise AssertionError("Denied URL reached the download step")
        body = (kit / "website" / name).read_bytes()
        media = "text/plain" if name == "robots.txt" else "text/html"
        return url, media, body

    monkeypatch.setattr("source_network.public_get", transport)
    app = create_app(tmp_path / "site-data", classifier=lambda *_: ("Education", "fixture"), run_worker=False)
    with TestClient(app) as client:
        result = client.post("/api/sources", json=[
            {"kind": "website", "location": "https://example.com/child.html"},
            {"kind": "website", "location": "https://example.com/private"},
        ]).json()
        assert all(app.state.sources.tick() for _ in result)
        assert app.state.sources.deliver()
        assert app.state.library.process_one()
        match = client.get("/api/search", params={"q": "website acceptance", "mode": "keyword"}).json()["hits"][0]
        assert match["citations"][0]["source"] == "https://example.com/child.html"
        assert next(scan for scan in client.get("/api/scans").json() if scan["id"] == result[1]["scan_id"])["status"] == "failed"
        assert "https://example.com/private" not in requested
