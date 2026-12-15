# Project map

| Path | Responsibility |
|---|---|
| `hive.py` | HTTP API, local request controls, worker lifetime and SSE. |
| `storage.py` | SQLite, file validation and extraction, FTS5 and backups. |
| `sources.py` | Source scheduling, collection checkpoints, intake receipts and control. |
| `source_network.py` | Bounded HTTP transport and read-only Git/GitHub adapters. |
| `scraper_adapters.py` | XsCRAPERsX registry, literal catalog extraction and scoped crawl. |
| `knowledge.py` | Knowledge registry, coverage, gaps, jobs, budgets, verification, versions and readiness. |
| `knowledge_api.py` | `/api/knowledge` routes. |
| `knowledge_registry.json` | Master knowledge requirements and authoritative sources. |
| `classification.py` | Taxonomy, Ollama classification and deterministic fallback. |
| `retrieval.py` | Chunks, model-specific vectors, job state and hybrid ranking. |
| `monitor.py` | Real workstation and service measurements. |
| `recovery.py`, `RESET-HIVE.cmd`, `RESET-HIVE.PS1` | Verified offline archive and restore. |
| `web/src/` | React command center, Collection Center, monitoring and uploads. |
| `tests/`, `tools/make_test_kit.py` | Isolated acceptance and fixture generation. |
| `data/` | Default runtime state, ignored by Git. |
