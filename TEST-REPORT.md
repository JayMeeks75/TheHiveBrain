# HIVE verification report

Verification used CPython 3.12.16 on Windows and disposable SQLite databases.
The production knowledge directories were never used as intake sources.

| Area | Evidence |
|---|---|
| Existing database and recovery copies | All checked copies passed full SQLite integrity checks. Active primary and rotations had zero resources. The archived primary, rotations and staging copy each contained 76 resources. |
| Intake and original preservation | The acceptance kit indexed 500 unique bulk documents and one unique nested document, recorded a nested duplicate, and revalidated every manifest-covered SHA-256 afterward. The tests also exercise upload, watched folders and read-only HEAD ingestion. |
| ZIP safety | Valid ZIP intake and deduplication passed. Traversal, drive-qualified paths, Windows device names and symlink fixtures were rejected. |
| Knowledge organization | The fallback was exercised across all 24 categories and during an Ollama failure. Manual labels, subcategories, tags and FTS rebuild passed. |
| Retrieval | Keyword and hybrid-fallback tests passed. A real local embeddinggemma test ranked a database fixture above an unrelated recipe. Fixture vectors separately verified digest isolation. |
| Lifecycle and recovery | Pause, resume, cancellation, abrupt worker exit, restart recovery, failed-job retry, second-generation restoration, and reversible reset passed. Independent backup identities survived archive restoration. |
| Collection integration | Catalog loading without executing legacy modules, recursive scope, robots exclusion, durable receipt handoff, duplicate provenance, GitHub archive routing through a controlled transport, and intake outage recovery passed. |
| Static and frontend checks | Ruff correctness checks, the uv lock check, TypeScript type/lint checks, Node folder-drop tests and a Vite production build passed. |
| Real listener | A disposable Uvicorn instance served the built assets on port 8765, emitted SSE, indexed a fixture and shut down. The first smoke run exposed a shutdown issue with SSE; the passing run used disconnect handling and a bounded graceful-shutdown timeout. |

Website and GitHub provider behavior was verified through controlled responses.
Public live provider availability and policy behavior require provider-specific
validation. Starlette emitted a deprecation warning for the current TestClient
HTTPX dependency. See [collection verification](COLLECTION-TEST-REPORT.md).

The final backend run passed **31 tests** in **36.55 seconds**, including real
Ollama retrieval and the sibling acceptance kit. The frontend run passed
**2 tests** and produced the Vite build. The port 8765 smoke test passed with
that build. The reset launcher was verified directly on a separate disposable
database. It now calls Python from CMD because this workstation disables
PowerShell script execution by policy.
