# Knowledge acquisition verification

Verification used CPython 3.12.16 and Node.js 20.18.1 on Windows 10, with
disposable SQLite databases. The production `data/` directory, the existing
knowledge folders and the XsCRAPERsX checkout were not used as targets or
modified. Run on 2026-12-11.

## Results

| Check | Result |
|---|---|
| Full backend suite (`pytest`) | **45 passed, 1 skipped** in 44.45 s. Baseline before this work was 30 passed, 1 skipped. |
| Knowledge tests (`tests/test_knowledge.py`) | **15 passed** in about 11 s. |
| Frontend (`npm run lint`, `npm test`, `npm run build`) | Type check clean, **5 Node tests passed** (2 existing, 3 new), Vite build succeeded. |
| Ruff F and E9 on new and changed modules | Passed. A pre-existing duplicate `import re` in `sources.py` (present in `HEAD`) was left as is. |
| `uv lock --check` | Passed. No dependencies were added. |

The skipped test requires a local `embeddinggemma` model, which is not
installed on this workstation. It was skipped in the baseline run as well.

## What the knowledge tests prove

| Requirement | Test evidence |
|---|---|
| Registry (1) | The shipped registry contains all 21 initial targets, every document has HTTPS URLs, and duplicate IDs and non-HTTP URLs are rejected. A broken registry file leaves HIVE online with the previous registry and reports the error. |
| Gap analysis (2) | Existing indexed resources satisfy requirements through provenance URL and FTS5 matches. Gap types: missing, stale, insufficient depth, no authoritative source, sources failed and awaiting review. |
| Prioritized jobs (3) | Jobs are ordered by subject priority and coverage, research requests raise priority, and analysis issues no network requests. |
| Dispatch through adapters (4) | Approved jobs run through the XsCRAPERsX catalog crawler path (`catalog_items`) and the GitHub archive adapter. |
| Verification (5) | A PE-signature file and a soft 404 page were rejected with their bytes preserved and nothing indexed. An off-topic page was held for review, consulted the model hook once and was indexed after manual approval. |
| Preservation (6) | Original bytes, source URL as provenance, collector and registry version, license with basis, detected version label and UTC collection time are recorded. The original download is byte-identical and served as `application/octet-stream` with `nosniff`. |
| Refresh (7) and history (8) | Aged documents produce refresh jobs. A changed page becomes revision 2 and the original row is retained. An unchanged refresh records a confirmation. Both resources remain indexed. |
| Failed sources (9) | Two failures mark a URL failed. The next analysis uses the registered alternative. A document with no working URL is reported as `sources_failed`. Manual retry works. |
| Budgets and limits (10) | The concurrency limit, daily job budget, per-job item limit (crawl stopped at 3 of 7 pages) and per-job byte limit (1.4 MB page refused with nothing stored) are enforced. Storage, daily byte, free-disk and collection-window rules are tested directly. Invalid settings return 400 or 422. |
| Modes (11) | Automatic mode and bulk approval return 409 until readiness passes. Automatic mode approved single pages and left a depth-1 crawl proposed. A code digest change invalidates readiness. |
| Pause and emergency stop (12) | The emergency stop issued during a crawl halted it after exactly one page, persisted across an app restart, blocked resume until cleared, and after resume the crawl fetched only the three remaining pages. A global pause returned an in-flight scan to the queue. |
| Checkpoints and recovery (13) | A child process collected two documents, verified one, left an analysis run open and exited abruptly with `os._exit`. After restart, the run was marked interrupted. Both jobs completed with no repeated fetches, exactly two versions and two indexed resources. A second reconciliation added nothing. |
| No code execution (14) | A GitHub archive containing `install.ps1`, `setup.py` and `payload.exe` was collected with `subprocess` and `os` process functions replaced by failing stubs. Nothing was executed. Scripts were stored byte-identical and flagged `contains_code`. The executable was refused. No payload file was written to the data directory. |

Mutation checks confirmed the tests can fail. Removing the verification hold
failed 5 tests. Disabling the per-job item budget failed the budget test and
the readiness self-test. Disabling the executable check failed the
verification test, and after a fix to its probe, the readiness self-test too.

## Live listener and live collection

A disposable instance on `127.0.0.1:8799` served the built UI (HTTP 200). On
startup, the scheduled analysis proposed 81 jobs and dispatched none in manual
mode. One job was approved manually: `https://www.sqlite.org/wal.html`. It was
fetched through the robots-aware crawler path. All checks passed, it was
indexed as revision 1 (42,143 bytes, license `public-domain` from the registry
declaration), and keyword search for "checkpoint WAL" returned it. SQLite
coverage rose from 0% to 21%. The emergency stop set the collection worker to
"Emergency stop is active", resume returned 409 until the stop was cleared,
and a cross-origin write returned 403. The server log had no errors. No other
live collection was run.

## Remaining limitations

- **Registry URLs are not all live-verified.** Only `sqlite.org/wal.html` was
  fetched. Some URLs are best-known locations that may have moved (for
  example the Ollama `docs/*.md` files, the MCP introduction page and
  LangChain's documentation, which has been reorganized). Failures route to
  the listed alternatives, but documents whose URLs all fail need registry edits.
- **License values are mostly declarations.** Detection covers SPDX tags and a
  few license phrases. Most documentation pages carry neither, so the license
  basis is usually `registry-declared` and should be confirmed by a person.
- **Concurrency is a queue limit, not parallel fetching.** The existing single
  collector loop and the global rate limit of one request per second still
  serialize network access. `max_concurrent_jobs` bounds dispatched jobs.
- **Version detection is heuristic.** Only a version number in the HTML title
  is recorded. Freshness depends on age and content digests, not upstream
  release feeds.
- **Relevance is term-based.** A page from an authoritative host that mentions
  the anchor and keyword terms passes even if it is a thin index page. The
  optional model judgement can approve but never reject. Rejected and held
  items need human attention in the Quality panel.
- **The global pause also stops Collection Center scans**, by design.
- **Large repository archives** (for example CPython or TypeScript) exceed the
  20 MB file limit, so the registry uses documentation pages and raw READMEs
  for those repositories instead of `github` archive jobs.
- **Ollama relevance was not exercised live.** Tests inject the judge, and the
  live run used `HIVE_CLASSIFY_OFFLINE=1`.
