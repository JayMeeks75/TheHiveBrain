import os

from fastapi.testclient import TestClient
import pytest

import classification
from hive import create_app
import retrieval


def test_taxonomy_manual_tags_and_keyword_rebuild(tmp_path, monkeypatch):
    monkeypatch.setenv("HIVE_CLASSIFY_OFFLINE", "1")
    app = create_app(tmp_path, run_worker=False)
    with TestClient(app) as client:
        assert len(client.get("/api/taxonomy").json()) == 24
        for category, keywords in classification.TAXONOMY.items():
            labels, origin, tags = classification.classify(category, " ".join(keywords))
            assert labels[0][0] == category
            assert origin == "Local rules"
            assert tags
        row = client.post("/api/notes", data={"title": "Pipeline", "body": "pytest test suite regression"}).json()
        assert app.state.library.process_one()
        ident = row["id"]
        resource = client.put(f"/api/resources/{ident}/organization", json={
            "labels": [{"category": "Testing and Quality"}, {"category": "Developer Tools", "subcategory": "CI Diagnostics"}],
            "tags": ["controlledtag"],
        }).json()
        assert len(resource["classifications"]) == 2
        assert resource["tags"] == ["controlledtag"]
        assert client.post("/api/recovery/rebuild").status_code == 200
        hits = client.get("/api/search", params={"q": "controlledtag", "mode": "keyword"}).json()["hits"]
        assert hits[0]["resource_id"] == ident
        assert hits[0]["citations"][0]["source"] == "note"


def test_classification_falls_back_when_ollama_is_unavailable(monkeypatch):
    monkeypatch.delenv("HIVE_CLASSIFY_OFFLINE", raising=False)
    def offline(*args, **kwargs):
        raise OSError("Ollama unavailable")
    monkeypatch.setattr(classification, "urlopen", offline)
    labels, origin, _ = classification.classify("SQLite", "Database storage transaction")
    assert labels[0][0] == "Databases and Storage"
    assert origin == "Local rules"


def test_semantic_index_isolates_model_versions(tmp_path, monkeypatch):
    identity = ["embeddinggemma:latest", "version-a"]
    monkeypatch.setattr(retrieval, "model_version", lambda: tuple(identity))
    monkeypatch.setattr(retrieval, "vectors", lambda model, digest, texts: [
        retrieval.normalized([1, 0, 0] if "sqlite" in body.lower() or "storage" in body.lower() else [0, 1, 0])
        for body in texts
    ])
    app = create_app(tmp_path, classifier=lambda *_: ("Technology", "fixture"), run_worker=False)
    with TestClient(app) as client:
        for title, body in [("Notes", "SQLite transactions are durable"), ("Other", "French pastry")]:
            client.post("/api/notes", data={"title": title, "body": body})
            assert app.state.library.process_one()
        assert app.state.retrieval.embed_one()
        response = client.get("/api/search", params={"q": "storage", "mode": "semantic"}).json()
        assert response["hits"][0]["name"] == "Notes.txt"
        assert response["hits"][0]["start"] == 0
        identity[1] = "version-b"
        response = client.get("/api/search", params={"q": "storage", "mode": "semantic"}).json()
        assert response["model"]["digest"] == "version-b"
        assert response["hits"] == []
        monkeypatch.setattr(retrieval, "model_version", lambda: (_ for _ in ()).throw(OSError("offline")))
        response = client.get("/api/search", params={"q": "SQLite", "mode": "hybrid"}).json()
        assert response["semantic_error"] == "offline"
        assert response["hits"]


@pytest.mark.skipif(os.getenv("HIVE_TEST_OLLAMA") != "1", reason="Requires installed local embeddinggemma")
def test_real_embeddinggemma_retrieval(tmp_path):
    app = create_app(tmp_path, classifier=lambda *_: ("Technology", "fixture"), run_worker=False)
    with TestClient(app) as client:
        for title, body in [
            ("Database", "SQLite durable database transactions, write-ahead logging and crash recovery."),
            ("Recipe", "A pastry recipe with apricots, flour, sugar and a butter glaze."),
        ]:
            client.post("/api/notes", data={"title": title, "body": body})
            assert app.state.library.process_one()
        assert app.state.retrieval.embed_one()
        response = client.get("/api/search", params={"q": "database transaction durability", "mode": "semantic"}).json()
        assert response["semantic_error"] is None
        assert response["model"]["name"] == "embeddinggemma:latest"
        assert response["hits"][0]["name"] == "Database.txt"
