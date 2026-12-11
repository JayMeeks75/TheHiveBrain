# HIVE

HIVE is a local resource library for Windows. It accepts batches of text, Markdown, CSV, JSON, HTML, log, reStructuredText and text-based PDF files, plus pasted notes. It stores originals and extracted text in SQLite, indexes text and metadata with FTS5, and uses local Ollama for categorization. The library has search, category and status filters, resource previews, a live activity log and a retry action for failed items.

## Install and start

1. Install uv and Node.js 20 or newer.
2. Run `INSTALL.cmd` to create the Python 3.12 environment, install dependencies and build the React frontend. The first install needs access to PyPI and the npm registry.
3. Run `START-HIVE.cmd` and open <http://127.0.0.1:8765>.

With Ollama running on its default local port, HIVE uses `qwen3:1.7b`. Set `HIVE_OLLAMA_MODEL` before starting to select a different installed model. If Ollama is unavailable or returns an invalid category, HIVE uses local keyword rules and records the classifier used.

## Storage and recovery

- `data/hive.sqlite3` contains the upload queue, originals, extracted text, search index and activity history.
- SQLite WAL and transactional updates protect pending jobs and keep ready status synchronized with the search index. A single-worker lock prevents simultaneous worker processes from processing the same database.
- HIVE retries failed processing with a delay. It marks a resource failed after three attempts and exposes a manual retry. On restart it returns interrupted jobs to the queue.
- HIVE verifies rotating SQLite backups and tries both generations if the primary database fails its startup check. It quarantines damaged primary files during restoration. If all copies are unusable, startup fails with the copies preserved.
- `data/hive.log` rotates independently of the activity log. The browser receives progress updates through server-sent events and polls the summary when the stream is disconnected.

## Verification on December 11, 2026

| Check | Actual result |
| --- | --- |
| Python interpreter | CPython 3.12.16 |
| `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_recovery.py -v` | 6 passed in 0.735 s. Covers deduplication, FTS persistence, interrupted jobs, retry, two-copy failure, preservation when all copies are corrupt, and offline categorization. |
| `.\.venv\Scripts\python.exe -m compileall -q hive.py storage.py tests` | Passed. |
| Local Ollama smoke test | Classified a Python and SQLite sample as Technology using Ollama. |
| React TSX syntax | Transpiled using the installed TypeScript 6.0.3 compiler. Full type-check and Vite build require npm dependencies. |
| Python dependency installation | Blocked by sandbox network access to PyPI (Windows socket error 10013). The offline cache resolved 28 packages, but wheel contents were missing or inaccessible. |
| npm dependency installation | Blocked by sandbox network access to the npm registry (EACCES). |
| `.\.venv\Scripts\python.exe -m pytest` | Could not run because pytest was unavailable after dependency installation failed. |
| `START-HIVE.cmd` and port 8765 health check | Startup exited with code 1 because installation was incomplete. The health check could not connect. |

This checkout was built against the requirements available in the task message. Earlier HIVE specifications were unavailable in the conversation and workspace material located during implementation.

