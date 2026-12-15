# Knowledge acquisition architecture

The Knowledge Intelligence subsystem (`knowledge.py`, `knowledge_api.py`,
`knowledge_registry.json`, `web/src/knowledge.tsx`) decides what HIVE should
know, finds what is missing, and collects it through the existing collection
pipeline. Orchestration is deterministic. A local model is used only for one
judgement: relevance, when no registry term matches a document. The model can
approve a document but cannot reject one.

## Pipeline

```
knowledge_registry.json ──seed──▶ kn_subjects / kn_subtopics / kn_sources / kn_documents
          │
   coverage + gap analysis  (FTS5 matches, provenance URLs, version ages)
          │
   prioritized jobs (kn_jobs: proposed → approved → dispatched → verifying → complete)
          │   manual approval, or automatic mode after a passing readiness self-test
          ▼
   dispatch within budgets ──▶ sources / source_settings / scans (kind xs-knowledge or github)
          │
   existing collector loop: XsCRAPERsX catalog crawler (robots, origin and path scope)
          │                 or the GitHub archive adapter
          ▼
   collection_outbox status 'verifying'   ◀── original bytes, URL, collector version, timestamp
          │
   verification gate (kn_verifications)
          ├─ accepted ──▶ 'pending' ──▶ existing delivery ──▶ ingestion and indexing
          ├─ review   ──▶ held until a person approves or rejects
          └─ rejected ──▶ kept with its bytes, never indexed
          ▼
   reconciliation: job status, source health, kn_versions history
```

## Registry and coverage

Each subject has a priority (1–5), anchor terms and authoritative sources
with URL prefixes. Each subtopic has keywords, required documents and coverage
criteria. A required document lists one or more URLs; the first is the
primary and the rest are alternatives. The shipped registry covers the 21
initial targets with 65 subtopics and 81 required documents. Reseeding is
idempotent. Entries removed from the file are marked retired, not deleted.

Subtopic coverage combines three criteria:

| Criterion | Weight | Evidence |
|---|---|---|
| Required documents | 50% | A ready resource whose provenance URL matches a document URL, or a recorded version. |
| Depth | 30% | Ready resources matching `(anchors) AND (keywords)` in FTS5, against `min_documents`. |
| Authority | 20% | Those matching resources whose provenance comes from a registered source prefix. |

Resources indexed before this subsystem existed count, because the analyzer
reads the shared `resources`, `provenance` and `search` tables.

## Jobs and priorities

Gap analysis proposes `collect` jobs for missing documents and `refresh` jobs
for documents older than the subtopic's `max_age_days`. Priority is
`subject priority × 10 + (1 − coverage) × 30 + 15 per open research request for
the subject`, plus 20 for missing documents or 5 plus up to 10 days overdue
for refreshes. Manual research jobs with a URL start at 150. A partial unique
index allows one active job per URL. A failed, cancelled or completed URL is
not proposed again within the retry cooldown, and a rejected URL is
suppressed for the configured number of days.

## Dispatch, budgets and controls

Dispatch is refused, with the reason shown in the UI, when the emergency stop
or global pause is active, outside the collection window, or when it would
exceed the concurrency limit, the daily job or byte budget, the knowledge
storage limit or the free-disk reserve. Byte budgets reserve the per-job
maximum for every active job. Per-job item and byte limits are enforced inside
the scan loop in `sources.py` and survive restarts because they count
checkpointed items.

The global pause stops every collection, including Collection Center scans. An
in-flight scan returns to the queue at its checkpoint. The emergency stop sets
every queued or running scan to paused at the next item boundary, pauses
knowledge jobs, forces manual mode and persists across restarts. Clearing it
leaves collection paused; resuming collection then resumes the scans it halted.

## Verification

Each receipt is checked before indexing: SHA-256 recomputed from the preserved
bytes, size within the job limit, no binary executable signature (PE, ELF,
Mach-O, Java class, OLE/MSI, DEX) or executable extension, an accepted HIVE
format, origin in the job or registered source hosts, extractable text of at
least 200 characters for pages, not a short error page, and relevance to the
subject and subtopic terms. Script files from repositories are accepted as
text and flagged `contains_code`. Licenses are taken from SPDX identifiers or
license phrases in the content when present, otherwise from the registry
declaration, and the basis is recorded.

## Preservation and history

Original bytes stay in `collection_outbox` until delivery and then in
`resources.payload`; rejected and held receipts keep their bytes. Every
accepted receipt adds a `kn_versions` row with URL, digest, revision, changed
flag, license and basis, detected version label, collector and registry
version, and collection timestamp. A changed digest increments the revision
and keeps the older rows. Unchanged refreshes record a confirmation. Originals
are downloadable as `application/octet-stream` attachments with `nosniff` and a
sandbox CSP.

## Checkpoints and recovery

All state is in the HIVE SQLite database and is covered by the existing
rotating backups. Jobs derive their state from scans and receipts on every
reconciliation, so an interrupted process resumes from the scan checkpoint and
the durable outbox. Analysis runs left `running` are marked `interrupted` at
startup. Versions are keyed by receipt ID, so reconciliation is idempotent.

## Readiness gate

`POST /api/knowledge/readiness/run` runs ingestion, storage, recovery,
resource-limit and verification checks against a disposable library and
records the result with a digest of the collection code. Automatic mode and
bulk approval require a passing result for the current code digest; editing
`knowledge.py`, `sources.py`, `storage.py`, `source_network.py` or
`scraper_adapters.py` invalidates it.
