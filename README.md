# HIVE 0.2

HIVE is a Windows-native library for technical knowledge. It runs locally on
`http://127.0.0.1:8765` using Python 3.12, FastAPI, SQLite and React. Collection
Center imports files and sources with provenance. Knowledge Search supports
keyword, semantic and hybrid retrieval.

## Run on Windows

1. Install uv, Node.js 20 or newer, and Git for local repository intake.
2. Run `INSTALL.cmd` to provision dependencies and build the frontend.
3. Start Ollama with `qwen3:1.7b` and `embeddinggemma` installed for local
   classification and semantic search. Keyword search and deterministic
   classification work without Ollama.
4. Run `START-HIVE.cmd` and open <http://127.0.0.1:8765>.

Set `HIVE_DATA_DIR` to a new directory before starting a disposable instance.
See [User guide](USER-GUIDE.md), [Recovery guide](RECOVERY-GUIDE.md),
[Implementation status](IMPLEMENTATION-STATUS.md) and [Test report](TEST-REPORT.md).
FastAPI serves interactive API documentation at `/docs`.

Collection Center reads reusable catalogs from the sibling XsCRAPERsX checkout.
See the [scraper inventory](SCRAPER-INVENTORY.md) and
[collection guide](COLLECTION-USER-GUIDE.md).
