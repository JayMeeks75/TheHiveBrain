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
