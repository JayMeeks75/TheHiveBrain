# Implementation status

## Baseline audit

The v0.1 application had multipart uploads, pasted notes, SHA-256 deduplication,
SQLite FTS5, one category per resource, local Ollama with keyword fallback,
resource retry and restart recovery, two rotating SQLite snapshots, and an SSE
activity view. It lacked persistent source management, archive intake,
classification editing, semantic retrieval, and the full command center.

The baseline Git checkpoint is `65e75d6`. It records the application sources
and a Git reference to the pre-existing nested `.build` repository.

Integrity checks ran on isolated copies, including available WAL files. The
active database and both rotations passed with zero resources. The previous
reset archive's primary, both rotations, and staging database passed with 76
resources each. The reset test swaps temporary databases, tests the active
maintenance lock, restores the archive, and verifies source bytes survive.

## v0.2 implementation

| Area | Implementation and scope |
|---|---|
| Preflight and recovery | Existing data and backups were verified via copies. Reset and restore use an offline lock and isolated tests. Verified backup rotation runs periodically or on clean shutdown. |
| Ingestion | Files, folders, folder drops, ZIP, Git, GitHub, HTTP, recurrence, provenance and durable resource and collection state. Local Git reads committed content from a standard checkout. |
| Organization | 24 default categories, multiple labels, subcategories, tags and manual corrections. Rule confidence is a heuristic. Ollama classifications carry the model name and leave confidence empty. |
| Retrieval | Keyword, semantic and hybrid retrieval, citations, related resources, rebuildable FTS5 and segregated embedding jobs. Vector searches currently scan the active model partition. |
| Operations | React panels, collection control, measured telemetry, audit and SSE. Exact discovery totals and estimates are shown only when available. |
| Legacy scrapers | Active adapters read fixed catalogs and selected existing outputs. Topic collectors (`xs-books-topics`, `xs-holy-topics`, `xs-archive`) and the live gallery collector (`xs-gallery-live`) run through HIVE's bounded transport; they are tested against stand-in providers only and still need a real run. YouTube search and VLC playback stay in the standalone project. |
| Agent tools | Local retrieval API is available. Agent execution and an interactive coding workspace are unavailable. |

No knowledge collections were submitted to HIVE during implementation.

## Knowledge Intelligence

The knowledge acquisition manager is implemented and tested. See
[architecture](KNOWLEDGE-ARCHITECTURE.md) and [verification](KNOWLEDGE-TEST-REPORT.md).
Existing behavior is unchanged except in two places. Collection scans honor
optional per-job `max_items` and `max_bytes` settings and an optional
`verify` hold. The global pause and emergency stop also halt Collection
Center scans. One live document was collected on a disposable instance; no
bulk collection has been run against the production library.
