# Knowledge Intelligence user guide

Open **Knowledge Intelligence** in the HIVE sidebar. The control bar at the top
shows whether collection is running, the mode, the readiness state and why
dispatch is waiting, if it is.

## First run

1. HIVE starts in **manual** mode. Gap analysis runs on startup and every hour
   by default. It only proposes jobs; nothing is downloaded until you approve.
2. Open **Collection priorities** and approve the jobs you want. Each approved
   job is collected, verified and indexed within the configured limits.
3. Open **Schedules and limits** and run the **readiness self-test**. A passing
   result unlocks automatic mode and **Approve top 10**.
4. In automatic mode, analysis-proposed jobs up to the configured crawl depth
   (default: single pages only) are approved automatically. Crawls still need
   manual approval unless you raise that depth.

## Panels

| Panel | Use |
|---|---|
| Coverage | Coverage per subject; select a subject to see subtopic criteria. |
| Missing knowledge | Every gap, why it exists and the URL that would fill it. |
| Collection priorities | Proposed and approved jobs by priority. Approve or reject. |
| Source registry | Registered sources, document URLs with alternatives, and source health. `▶` marks the URL in use. |
| Active jobs | Collecting, verifying, paused and review jobs, with progress and controls. |
| Schedules and limits | Mode, budgets, concurrency, storage, collection window, intervals and readiness. |
| Freshness | Age of each required document against its limit, with version history and original downloads. |
| Quality | Verification outcomes by subject, failed checks, and the manual review queue. |
| Growth | Coverage trend per subject and library growth by day. |
| Research requests | Ask for a topic. With a URL, HIVE collects it now as an approved job. Without one, matching gaps get priority. |

## Stopping collection

- **Pause all collection** finishes the current item and returns running scans
  to the queue. **Resume collection** continues from the checkpoint.
- **Emergency stop** halts all collection at the next item boundary, pauses
  every active scan, switches to manual mode and stays active after restart.
  Clear it, then choose **Resume collection** when ready.

## Editing the registry

Edit `knowledge_registry.json`, or point `HIVE_KNOWLEDGE_REGISTRY` at another
file, and restart HIVE. Use official documentation and original repositories.
Put the preferred URL first in `urls` and alternatives after it. Adapters are
`page`, `crawl` (with `depth` 1–2 and optional `stay_under`) and `github`
(owner/repository URL; large repositories exceed the 20 MB archive limit).
If the file is invalid, HIVE keeps running with the previously loaded registry
and shows the error in the control bar and the log.

Set `HIVE_KNOWLEDGE_LLM=0` to keep the local model out of relevance checks.
Documents that match no registry terms then wait for manual review.
