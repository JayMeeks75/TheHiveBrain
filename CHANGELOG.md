# Changelog

## Unreleased: Knowledge Intelligence

- Added four XsCRAPERsX collectors. `xs-books-topics` and `xs-holy-topics`
  search Gutendex by the scripts' topics and fetch each book's Gutenberg text,
  honoring the per-topic save and check caps. `xs-archive` searches the Internet
  Archive and collects an item's text only when its rights metadata matches the
  scraper's public-domain indicators. `xs-gallery-live` collects matching JPGs
  from one same-site gallery address.
- Archive downloads may redirect only to `*.archive.org` over HTTPS; every other
  cross-origin redirect is still blocked. YouTube search remains standalone.

- Added a master knowledge registry for 21 subjects, 65 subtopics and 81
  required documents from official sources and original repositories.
- Added coverage scoring, gap analysis, prioritized collection and refresh
  jobs, source health with alternative URLs, and manual research requests.
- Knowledge jobs use the XsCRAPERsX crawler and GitHub adapters with per-job
  item and byte budgets. A verification gate runs before indexing.
- Added version history, preserved originals, license basis, freshness,
  quality and growth reports.
- Added concurrency, daily, storage, disk-reserve and window limits, manual
  and automatic modes, a readiness self-test gate, global pause and a
  persistent emergency stop.
- Added the Knowledge Intelligence panel to the web workspace.

## 0.2.0

- Added recursive folder intake, read-only Git, GitHub archives, public web
  collection, safe ZIP intake, watch schedules and source provenance.
- Connected XsCRAPERsX documentation, crawler and fixed Gutenberg catalogs to a
  detachable collector registry and a durable collection-to-ingestion handoff.
- Added 24 default categories with manual subcategories, tags and corrections.
- Added chunked embeddinggemma retrieval, model digest isolation, citations,
  related resources and an API for coding agents.
- Expanded the React workspace with live collection, retrieval, telemetry,
  reports, recovery and explicit availability for future tools.
- Replaced per-document snapshots with scheduled, verified SQLite rotation.
- Added reversible reset, disposable acceptance fixtures and test coverage.
