import json

import pytest

from fastapi.testclient import TestClient

from hive import create_app
from storage import IntakeError

BOOKS = '''GUTENDEX_URL = "https://gutendex.com/books"
GUTENBERG_TXT_URL = "https://www.gutenberg.org/cache/epub/{id}/pg{id}.txt"
GUTENBERG_SEARCH_TOPICS = ["philosophy classics"]
MAX_RESULTS_PER_GUTENBERG_TOPIC = 2
IA_SEARCH_URL = "https://archive.org/advancedsearch.php"
IA_METADATA_URL = "https://archive.org/metadata/{identifier}"
IA_DOWNLOAD_BASE = "https://archive.org/download/{identifier}/{filename}"
IA_PD_INDICATORS = ["public domain", "cc0"]
IA_SEARCH_TOPICS = ["public domain philosophy"]
MAX_RESULTS_PER_IA_TOPIC = 5
raise RuntimeError("never imported")
'''
HOLY = '''GUTENDEX_SEARCH_URL = "https://gutendex.com/books"
GUTENBERG_TXT_URL = "https://www.gutenberg.org/cache/epub/{id}/pg{id}.txt"
SEARCH_TOPICS = ["bible"]
MAX_SAVED_PER_TOPIC = 1
MAX_CHECKED_PER_TOPIC = 3
'''
GALLERY = 'raise RuntimeError("never imported")\n'
PAGE_LONG = "Plain text of a book. " * 40


def make_root(tmp_path):
    root = tmp_path / "scrapers"
    for path, text in (("old_books_scraper/old_books_scraper.py", BOOKS),
                       ("holy_scraper/HolyScraper.py", HOLY), ("gallery_scraper/scrape.py", GALLERY)):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    return root


def book(book_id, text=True):
    return {"id": book_id, "formats": {"text/plain; charset=utf-8" if text else "application/epub+zip": "x"}}


def fake_web(monkeypatch, routes, seen):
    def fetch(url, limit, scope=None, robots_cache=None, also_allow=(), patient=False):
        seen.append((url, tuple(also_allow)))
        for prefix, reply in routes.items():
            if url.startswith(prefix):
                if isinstance(reply, Exception):
                    raise reply
                mime, body = reply
                return url, mime, body if isinstance(body, bytes) else json.dumps(body).encode()
        raise FileNotFoundError("HTTP status 404")
    monkeypatch.setattr("scraper_adapters.approved_fetch", fetch)


def run(tmp_path, kind, location):
    with TestClient(create_app(tmp_path / "data", lambda *_: ("Technology", "t"), run_worker=False)) as client:
        scan = client.post("/api/sources", json=[{"kind": kind, "location": location}]).json()[0]["scan_id"]
        assert client.app.state.sources.tick()
        return client.get(f"/api/scans/{scan}").json()["resources"]


def test_registry_lists_new_collectors(tmp_path, monkeypatch):
    monkeypatch.setenv("HIVE_SCRAPER_ROOT", str(make_root(tmp_path)))
    with TestClient(create_app(tmp_path / "data", run_worker=False)) as client:
        found = {c["kind"]: c for c in client.get("/api/collectors").json()}
    for kind in ("xs-books-topics", "xs-holy-topics", "xs-archive", "xs-gallery-live"):
        assert found[kind]["available"]
    assert found["xs-books-topics"]["catalog"] == ["philosophy classics"]
    assert found["xs-gallery-live"]["catalog"] == []


def test_gutendex_topic_caps_and_filters(tmp_path, monkeypatch):
    monkeypatch.setenv("HIVE_SCRAPER_ROOT", str(make_root(tmp_path)))
    seen = []
    results = [book(1, text=False), book(2), book(2), book(3), book(4)]
    fake_web(monkeypatch, {"https://gutendex.com/books": ("application/json", {"results": results, "next": None}),
                           "https://www.gutenberg.org/cache/epub/": ("text/plain", PAGE_LONG.encode())}, seen)
    rows = run(tmp_path, "xs-books-topics", "all")
    assert sorted(r["name"] for r in rows) == ["pg2.txt", "pg3.txt"]
    assert not any("pg1.txt" in url or "pg4.txt" in url for url, _ in seen)


def test_holy_topics_use_checked_cap(tmp_path, monkeypatch):
    monkeypatch.setenv("HIVE_SCRAPER_ROOT", str(make_root(tmp_path)))
    seen = []
    results = [book(1, text=False), book(2, text=False), book(3, text=False), book(4)]
    fake_web(monkeypatch, {"https://gutendex.com/books": ("application/json", {"results": results, "next": None}),
                           "https://www.gutenberg.org/": ("text/plain", PAGE_LONG.encode())}, seen)
    assert run(tmp_path, "xs-holy-topics", "all") == []
    assert not any("gutenberg.org" in url for url, _ in seen)


def test_archive_requires_public_domain_and_text(tmp_path, monkeypatch):
    monkeypatch.setenv("HIVE_SCRAPER_ROOT", str(make_root(tmp_path)))
    seen = []
    docs = [{"identifier": "pd-book"}, {"identifier": "locked"}, {"identifier": "notext"}, {"identifier": "../bad"}]
    fake_web(monkeypatch, {
        "https://archive.org/advancedsearch.php": ("application/json", {"response": {"docs": docs}}),
        "https://archive.org/metadata/pd-book": ("application/json", {
            "metadata": {"rights": "Public Domain"}, "files": [{"name": "a_meta.txt"}, {"name": "my book.txt"}]}),
        "https://archive.org/metadata/locked": ("application/json", {
            "metadata": {"rights": "All rights reserved"}, "files": [{"name": "x.txt"}]}),
        "https://archive.org/metadata/notext": ("application/json", {
            "metadata": {"licenseurl": "https://creativecommons.org/publicdomain/zero/1.0/"}, "files": [{"name": "x.pdf"}]}),
        "https://archive.org/download/": ("text/plain", PAGE_LONG.encode()),
    }, seen)
    rows = run(tmp_path, "xs-archive", "all")
    assert [r["name"] for r in rows] == ["pd-book.txt"]
    downloads = [(url, allow) for url, allow in seen if "/download/" in url]
    assert downloads == [("https://archive.org/download/pd-book/my%20book.txt", (".archive.org",))]


def test_gallery_is_same_site_and_matches_name(tmp_path, monkeypatch):
    monkeypatch.setenv("HIVE_SCRAPER_ROOT", str(make_root(tmp_path)))
    seen = []
    main = b'<a href="p1.html">1</a><a href="https://other.example/x.html">x</a><a href="skip.txt">t</a>'
    sub = (b'<img src="ans1_01.jpg"><img src="other_02.jpg"><img src="ans1_03.png">'
           b'<img src="https://cdn.example/ans1_04.jpg">')
    jpeg = b"\xff\xd8\xff\xe0" + b"0" * 64
    fake_web(monkeypatch, {"https://geepeekay.com/gallery_%22ans1%22.html": ("text/html", main),
                           "https://geepeekay.com/p1.html": ("text/html", sub),
                           "https://geepeekay.com/ans1_01.jpg": ("image/jpeg", jpeg)}, seen)
    rows = run(tmp_path, "xs-gallery-live", 'https://geepeekay.com/gallery_%22ans1%22.html')
    assert [r["name"] for r in rows] == ["ans1_01.jpg"]
    assert not any("other.example" in url or "cdn.example" in url for url, _ in seen)


def test_gallery_needs_address(tmp_path, monkeypatch):
    monkeypatch.setenv("HIVE_SCRAPER_ROOT", str(make_root(tmp_path)))
    with TestClient(create_app(tmp_path / "data", run_worker=False)) as client:
        for location in ("all", "https://example.com/page.html"):
            reply = client.post("/api/sources", json=[{"kind": "xs-gallery-live", "location": location}])
            assert reply.status_code == 400 or "error" in json.dumps(reply.json()).lower(), reply.text
        assert client.get("/api/sources").json() == []


def test_archive_redirect_allows_only_archive_hosts(monkeypatch):
    from scraper_adapters import approved_fetch

    allowed = type("R", (), {"can_fetch": lambda *_: True})()
    hops = {}

    def make(hop):
        def get(url, limit, validate=None):
            validate(hop)
            return hop, "text/plain", b"ok"
        return get

    for hop in ("https://ia800.us.archive.org/x.txt", "https://evil.example/x.txt", "https://notarchive.org/x.txt",
                "http://ia800.us.archive.org/x.txt"):
        monkeypatch.setattr("source_network.public_get", make(hop))
        try:
            approved_fetch("https://archive.org/download/a/b.txt", 100, None,
                           {"https://archive.org": allowed}, (".archive.org",))
            hops[hop] = True
        except IntakeError:
            hops[hop] = False
    assert hops == {"https://ia800.us.archive.org/x.txt": True, "https://evil.example/x.txt": False,
                    "https://notarchive.org/x.txt": False, "http://ia800.us.archive.org/x.txt": False}
    monkeypatch.setattr("source_network.public_get", make("https://ia800.us.archive.org/x.txt"))
    with pytest.raises(IntakeError):
        approved_fetch("https://archive.org/download/a/b.txt", 100, None, {"https://archive.org": allowed})


def test_tanzil_downloads_get_text_names(tmp_path, monkeypatch):
    root = make_root(tmp_path)
    (root / "holy_scraper/HolyScraper.py").write_text(HOLY + 'TANZIL_TEXTS = {"quran_a": "https://tanzil.net/pub/download/index.php?quranType=simple&outType=txt-2&agree=true"}\nSACRED_TEXTS_BOOKS = {}\n')
    monkeypatch.setenv("HIVE_SCRAPER_ROOT", str(root))
    fake_web(monkeypatch, {"https://tanzil.net/": ("application/octet-stream", b"1|1|text of the book\n" * 20)}, [])
    rows = run(tmp_path, "xs-holy", "quran_a")
    assert [r["name"] for r in rows] == ["quran_a.txt"]


def test_search_retries_slow_provider(tmp_path, monkeypatch):
    monkeypatch.setenv("HIVE_SCRAPER_ROOT", str(make_root(tmp_path)))
    monkeypatch.setattr("scraper_adapters.sleep", lambda _: None)
    calls = {"n": 0}

    def fetch(url, limit, scope=None, robots_cache=None, also_allow=(), patient=False):
        if "gutendex" in url:
            assert patient
            calls["n"] += 1
            if calls["n"] < 3:
                raise TimeoutError("The read operation timed out")
            return url, "application/json", json.dumps({"results": [book(7)], "next": None}).encode()
        return url, "text/plain", PAGE_LONG.encode()
    monkeypatch.setattr("scraper_adapters.approved_fetch", fetch)
    assert [r["name"] for r in run(tmp_path, "xs-books-topics", "all")] == ["pg7.txt"]
    assert calls["n"] == 3
