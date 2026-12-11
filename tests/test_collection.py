from fastapi.testclient import TestClient

from hive import create_app


def test_catalog_checkout_survives_intake_outage(tmp_path, monkeypatch):
    checkout = tmp_path / "scrapers"
    catalog = checkout / "auto_download_docs" / "auto_download_docs.py"
    catalog.parent.mkdir(parents=True)
    catalog.write_text('raise RuntimeError("never imported")\nDOC_URLS = {"test": "https://example.com/docs"}')
    monkeypatch.setenv("HIVE_SCRAPER_ROOT", str(checkout))
    raw = b"<p>Unique fixture documents SQLite transactions.</p>"
    fetched = []

    def download(url, limit, scope=None, robots_cache=None):
        fetched.append(url)
        return url, "text/html", raw

    monkeypatch.setattr("scraper_adapters.approved_fetch", download)
    data = tmp_path / "data"
    classifier = lambda *_: ("Technology", "test")
    with TestClient(create_app(data, classifier, run_worker=False)) as client:
        assert next(c for c in client.get("/api/collectors").json() if c["kind"] == "xs-docs")["available"]
        scan = client.post("/api/sources", json=[
            {"kind": "xs-docs", "location": "all", "interval_seconds": 60},
        ]).json()[0]["scan_id"]
        assert client.app.state.sources.tick()
        pending = client.get(f"/api/scans/{scan}").json()["resources"][0]
        assert pending["status"] == "pending"
        assert pending["source"] == "https://example.com/docs"
        assert pending["size"] == len(raw)
        assert client.get("/api/resources").json() == []
    with TestClient(create_app(data, classifier, run_worker=False)) as client:
        assert client.app.state.sources.deliver()
        assert not client.app.state.sources.deliver()
        assert client.app.state.library.process_one()
        result = client.get("/api/resources", params={"q": "SQLite transactions"}).json()[0]
        assert result["id"] == client.get(f"/api/scans/{scan}").json()["resources"][0]["resource_id"]
        source = client.get("/api/sources").json()[0]["id"]
        assert client.post(f"/api/sources/{source}/run").status_code == 200
        assert client.app.state.sources.tick()
        assert client.app.state.sources.deliver()
        assert client.get("/api/scans").json()[0]["duplicates"] == 1
        with client.app.state.library.connect() as db:
            assert db.execute("SELECT payload FROM resources").fetchone()[0] == raw
    assert len(fetched) == 2
    assert catalog.read_text().startswith("raise RuntimeError")


def test_robots_denial_stops_fetch(monkeypatch):
    from scraper_adapters import approved_fetch
    from storage import IntakeError
    import pytest

    requested = []

    def get(url, limit, validate=None):
        validate(url)
        requested.append(url)
        return url, "text/plain", b"User-agent: *\nDisallow: /private\n"

    monkeypatch.setattr("source_network.public_get", get)
    with pytest.raises(IntakeError, match="robots.txt"):
        approved_fetch("https://example.com/private/file", 2000)
    assert requested == ["https://example.com/robots.txt"]
def test_existing_gallery_output_adapter_preserves_jpeg(tmp_path, monkeypatch):
    checkout = tmp_path / "scrapers"
    script = checkout / "gallery_scraper" / "scrape.py"
    script.parent.mkdir(parents=True)
    script.write_text("raise RuntimeError('never executed')")
    output = tmp_path / "gallery-output"
    output.mkdir()
    original = b"\xff\xd8\xff\xe0fixture\xff\xd9"
    (output / "example.jpg").write_bytes(original)
    (output / "ignored.md").write_bytes(b"Not a gallery image")
    monkeypatch.setenv("HIVE_SCRAPER_ROOT", str(checkout))
    app = create_app(tmp_path / "db", classifier=lambda *_: ("Technology", "fixture"), run_worker=False)
    with TestClient(app) as client:
        scan = client.post("/api/sources", json=[{"kind": "xs-gallery", "location": str(output)}]).json()[0]
        assert app.state.sources.tick()
        assert app.state.sources.deliver()
        assert app.state.library.process_one()
        receipts = client.get(f"/api/scans/{scan['scan_id']}").json()["resources"]
        assert len(receipts) == 1
        assert receipts[0]["media_type"] == "image/jpeg"
        assert receipts[0]["processing_status"] == "ready"
        assert (output / "example.jpg").read_bytes() == original
