# HIVE API reference

Interactive schema is available at `/docs`; the OpenAPI document is
`/openapi.json`. Requests use localhost or 127.0.0.1.

| Method and route | Use |
|---|---|
| POST `/api/resources` | Multipart repeated `files` parts. Returns per-item outcomes. |
| POST `/api/notes` | Form fields `title` and `body`. |
| GET `/api/resources` | Filters `q`, `category`, `status` and `offset`. |
| GET `/api/resources/{id}` | Indexed text, provenance, labels and tags. |
| POST `/api/resources/{id}/{action}` | Pause, resume, cancel or retry eligible states. |
| PUT `/api/resources/{id}/organization` | Replace labels and tags. A label takes `category` and optional `subcategory`. |
| GET `/api/taxonomy` | Categories and subcategories. |
| GET `/api/search` | `q`, `mode` of keyword, semantic or hybrid, and `limit` of 1–50. |
| GET `/api/resources/{id}/related` | Hybrid related-resource ranking. |
| GET `/api/summary`, `/api/stream` | Snapshot and SSE stream. |
| GET `/api/settings`, `/api/health` | Active settings and SQLite availability. |
| GET `/api/recovery/integrity` | Full SQLite integrity check. |
| POST `/api/recovery/backup`, `/api/recovery/rebuild` | Verified snapshot or FTS5 rebuild. |

Retrieval returns `hits`, the active semantic `model` identity where
available, and `semantic_error`. Hybrid returns available keyword results
when Ollama is unavailable. See [Collection API](COLLECTION-API.md).
