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

## Knowledge Intelligence

All routes are under `/api/knowledge`.

| Method and route | Use |
|---|---|
| GET `overview` | Controls, settings, budget usage, readiness, registry and per-subject coverage. |
| GET `coverage`, `gaps` | Full coverage tree and the prioritized missing-knowledge report. |
| POST `analyze` | Run gap analysis now and propose jobs. |
| GET `jobs?scope=all\|queue\|active` | Jobs with scan progress and receipt counts. |
| POST `jobs/{id}/{action}` | `approve`, `reject`, `cancel`, `pause`, `resume` or `retry`. |
| POST `jobs/approve-top?count=` | Bulk approval (1–100). Requires current readiness. |
| GET `review`, POST `review/{receipt}/{approve\|reject}` | Manual review queue. |
| GET `sources`, `freshness`, `quality`, `growth` | Registry with source health, freshness, verification quality and history. |
| GET `versions?document=&url=` | Version history. |
| GET `versions/{id}/original` | Original bytes as an attachment. |
| GET/PUT `settings` | Mode and limits. Unknown fields return 422, out-of-range values 400. |
| POST `control/{pause\|resume\|emergency-stop\|clear-stop}` | Global controls. Emergency stop accepts `{"reason": "..."}`. |
| GET `readiness`, POST `readiness/run` | Readiness self-test status and execution. |
| GET/POST `requests` | Research requests: `topic`, optional `url`, `notes` and `depth` 0–2. |
