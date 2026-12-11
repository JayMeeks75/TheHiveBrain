"""Smoke verification of the built UI and real local SSE, using isolated data."""
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import uvicorn

from hive import create_app


def smoke(data):
    app = create_app(data, classifier=lambda *_: ("Databases and Storage", "smoke fixture"))
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8765, log_level="warning",
                                           timeout_graceful_shutdown=8))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = "http://127.0.0.1:8765"
    try:
        cutoff = time.monotonic() + 10
        while not server.started and thread.is_alive() and time.monotonic() < cutoff:
            time.sleep(0.1)
        assert server.started, "Could not bind an isolated smoke server on port 8765"
        with urlopen(base + "/", timeout=5) as response:
            html = response.read().decode()
        match = re.search(r'(/assets/[^"]+\.js)', html)
        assert match is not None
        with urlopen(base + match[1], timeout=5) as response:
            bundle = response.read()
        assert b"Collection Center" in bundle and b"Knowledge Search" in bundle
        with urlopen(base + "/api/stream", timeout=10) as response:
            assert response.headers.get_content_type() == "text/event-stream"
            assert json.loads(response.readline()[6:])["statuses"] == {}
        form = urlencode({"title": "Smoke document", "body": "Unique disposable SQLite web smoke verification"}).encode()
        with urlopen(Request(base + "/api/notes", data=form), timeout=5) as response:
            assert response.status == 202
        cutoff = time.monotonic() + 15
        while time.monotonic() < cutoff:
            with urlopen(base + "/api/search?mode=keyword&q=disposable+SQLite", timeout=5) as response:
                if json.load(response)["hits"]:
                    print("Port 8765 served the production bundle and SSE; background indexing returned the disposable resource.")
                    return
            time.sleep(0.2)
        raise RuntimeError("Timed out waiting for keyword indexing")
    finally:
        server.should_exit = True
        thread.join(timeout=60)
        assert not thread.is_alive(), "Smoke server did not shut down"


if __name__ == "__main__":
    os.environ["HIVE_EMBED_MODEL"] = "hive-smoke-not-installed"
    workspace = Path(__file__).resolve().parents[1] / ".test-runs"
    workspace.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="port-8765-", dir=workspace) as temp:
        smoke(Path(temp) / "data")
