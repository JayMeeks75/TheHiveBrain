# HIVE 0.2: your local technical library

HIVE is a private library for technical knowledge that runs entirely on your own Windows PC. You feed it files, folders, ZIPs,
Git repositories, GitHub projects and web documentation. It keeps the original bytes safe, reads and organizes everything
(categories, tags, sources), and lets you search it by keyword, by meaning, or both. A built-in manager can also work out what knowledge
is **missing** from your library and fetch it from official sources, but only after you approve it.

Nothing leaves your machine except the downloads you approve. Search, classification and recovery all work offline.

| | |
|---|---|
| Address | `http://127.0.0.1:8765` (this PC only) |
| Back end | Python 3.12 (3.12 only), FastAPI, SQLite (WAL + FTS5) |
| Front end | React 19 + Vite, built into `web\dist` |
| Local AI (optional) | [Ollama](https://ollama.com/) with `qwen3:1.7b` (classification) and `embeddinggemma` (semantic search) |
| Folder | `G:\WORKING-PROJECTS\FEED THE HIVE\HIVE` |
| Start from | Project Dock (**HIVE > Start**), or `START-HIVE.cmd` |
| Git | Yes (3 commits: v0.1 checkpoint, ingestion/recovery checkpoint, v0.2) |

---

## 1. What HIVE does

| Area | What you can do |
|---|---|
| **Feed HIVE** | Drop or pick files, whole folders (relative paths kept), ZIP archives, or paste text as a note. |
| **Collection Center** | Collect from a local folder, a Git repository, GitHub, a website, or a catalog entry. Run once or on a repeat schedule. Pause, resume, cancel, retry. |
| **Resource Explorer** | Filter everything you've added, open the inspector (extracted text, source, labels, tags), correct the classification. |
| **Knowledge Search** | Keyword, semantic (meaning) or hybrid search with source citations and "related items." |
| **Knowledge Intelligence** | A registry of what HIVE *should* know (21 subjects, 65 subtopics, 81 required documents from official sources). Scores coverage, lists gaps, proposes and runs approved collection jobs with verification, version history, budgets and an emergency stop. |
| **System Monitor** | Real measurements from your PC and from HIVE's services. Nothing is estimated or faked. |
| **Protection and Recovery** | Integrity check, verified snapshots, search-index rebuild, reversible reset. |
| **Agent tools** | A local retrieval API for coding agents. Running agents and an interactive code editor are not built yet. |

### Everything is kept with its origin
Every item records where it came from (file path, URL, repository, commit, collection run) so you can always trace a fact back to its source.
Files are de-duplicated by SHA-256, so adding the same file twice doesn't create a copy.

### Supported intake
Text and document files, PDFs (via `pypdf`), HTML (via BeautifulSoup), Markdown, source code, ZIP archives (extracted safely in memory), Git repositories (read-only, committed content only), GitHub archives, public web pages.

### The 24 default categories
Programming Languages, Artificial Intelligence and Machine Learning, Agentic AI, Frameworks and Libraries, Databases and Storage, RAG and Knowledge Systems,
Operating Systems, Developer Tools, Software Architecture, Frontend Development, Backend Development, APIs and Integrations, Cybersecurity, Testing and Quality,
DevOps and Deployment, Automation, Agent Skills, Workflows and Playbooks, Research and Papers, Templates and Boilerplates, Education, Code Examples,
Open-Source Projects, Experiential Knowledge. An item can have several labels, plus subcategories and your own tags. Rule-based labels are a heuristic; when Ollama
labels an item, the model name is recorded and confidence is left blank. You can always correct a label by hand.

---

## 2. Install

### Needs
| Tool | Why | Check |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | Builds the Python environment (it can fetch Python 3.12 for you) | `uv --version` |
| [Node.js 20+](https://nodejs.org/) | Builds the web screen once | `npm --version` |
| [Git](https://git-scm.com/) | Only if you want to collect from local Git repositories | `git --version` |
| [Ollama](https://ollama.com/) | Optional: AI labels and semantic search | `ollama --version` |

### Steps
1. Open a terminal in `G:\WORKING-PROJECTS\FEED THE HIVE\HIVE` (Project Dock: **HIVE > Folder**, or Explorer).
2. Run:
   ```
   INSTALL.cmd
   ```
   It finds `uv` (on PATH, in `%USERPROFILE%\.local\bin`, or beside your Python), runs `uv sync --python 3.12` to build `.venv`, then `npm ci` and `npm run build` inside `web\`.
   Caches stay inside the project (`.uv-cache`, `.npm-cache`). It ends with: *Installation complete. Run START-HIVE.cmd.*
3. For AI labels and meaning-based search, install the two models (once):
   ```
   ollama pull qwen3:1.7b
   ollama pull embeddinggemma
   ```
   and keep Ollama running. **Without Ollama HIVE still works**: keyword search and rule-based labels need nothing extra.

Re-run `INSTALL.cmd` any time you change dependencies or the web screen.

---

## 3. Start and stop

| How | Steps |
|---|---|
| **Project Dock** | Open Dock, click **Start** on the HIVE row, then **Open**. **Stop** ends only what Dock started. |
| **Command line** | Run `START-HIVE.cmd`, then open http://127.0.0.1:8765 . Close with `Ctrl+C` (HIVE takes a clean snapshot on shutdown). |

`START-HIVE.cmd` runs `.venv\Scripts\python.exe -m uvicorn hive:app --host 127.0.0.1 --port 8765`. It refuses to start until `INSTALL.cmd` has built `.venv` and `web\dist`.

Interactive API pages: http://127.0.0.1:8765/docs (and `/openapi.json`).

---

## 4. Using HIVE

### Feed HIVE (add things yourself)
- Drag files, a folder, or a ZIP onto the page, or use the pickers. Folders keep their relative paths. *(Folder drops need a browser that supports directory entries, such as Chrome or Edge.)*
- **Paste text** to save a note with a title.
- Items go into a queue, then are read, labeled and indexed. Watch progress in the activity view.

### Collection Center (collect from sources)
1. Pick a **collector**, then type one source per line: an absolute Windows path (`C:\Docs\Manuals`), a public URL, or a catalog entry. A folder browser helps with local paths.
2. Set **recurrence in seconds**. `0` means run once.
3. Open a run to see receipts (what was saved), per-item failures and the log.
4. **Pause / Resume / Cancel** take effect between items. **Retry** reruns a failed collection. Saved sources can be run again or have their schedule switched off.

Schedule only sources you really intend to revisit.

**Collectors** (these use your `XsCRAPERsX` checkout, found at `..\XsCRAPERsX` or at `HIVE_SCRAPER_ROOT`):

| Collector | What it collects | Type |
|---|---|---|
| `xs-docs` | Curated documentation | catalog |
| `xs-crawl` | Documentation crawler (scoped to one site and path) | catalog |
| `xs-books` | Fixed Project Gutenberg books | catalog |
| `xs-holy` | Fixed religious-text catalog | catalog |
| `xs-books-topics` | Gutenberg search by topic | catalog |
| `xs-holy-topics` | Religious texts by topic | catalog |
| `xs-archive` | Internet Archive search, only items whose rights metadata marks them public domain | catalog |
| `xs-gallery-live` | JPG images from one same-site gallery address | catalog |
| `xs-holy-output` | Already-collected religious texts | existing output |
| `xs-gallery` | Already-collected gallery images | existing output |
| `xs-music-bulk`, `xs-music` | Already-collected music link lists | existing output |

The topic and live collectors are tested against stand-in providers only and still need a first real-world run. YouTube search and VLC playback stay in the standalone XsCRAPERsX project.

### Resource Explorer
Filter by text, category, or status. Open an item to see its extracted text, provenance, labels and tags. Edit classification to set categories, subcategories and tags.
Item actions: pause, resume, cancel, retry (where the state allows).

### Knowledge Search
Use the three modes:

| Mode | Best for |
|---|---|
| **Keyword** | Exact words, names, error messages. Works offline with no Ollama. |
| **Semantic** | Ideas described in different words. Needs Ollama + `embeddinggemma`. |
| **Hybrid** | Both, merged. If Ollama is down you still get the keyword half. |

Results show source citations; semantic hits include chunk offsets. Open an item for **related resources**.

### Knowledge Intelligence (let HIVE find what's missing)
1. HIVE starts in **manual** mode. Gap analysis runs at startup and every hour, and only **proposes** jobs. Nothing downloads until you approve.
2. In **Collection priorities**, approve or reject jobs. Approved jobs are collected, verified, then indexed within your limits.
3. In **Schedules and limits**, run the **readiness self-test**. A pass unlocks **automatic** mode and **Approve top 10**.
4. In automatic mode, single-page jobs are approved automatically; crawls still need your approval unless you raise the allowed crawl depth.

Panels: Coverage, Missing knowledge, Collection priorities, Source registry, Active jobs, Schedules and limits, Freshness, Quality, Growth, Research requests.

**Stopping:** *Pause all collection* finishes the current item. *Emergency stop* halts at the next item, pauses every scan, switches to manual, and **stays on after a restart** until you clear it and press Resume.

**Ask for a topic:** use Research requests. With a URL, HIVE collects it now as an approved job. Without one, matching gaps get higher priority.

**Edit the registry:** change `knowledge_registry.json` (or point `HIVE_KNOWLEDGE_REGISTRY` at another file) and restart. Put the preferred URL first in `urls`, alternatives after.
Adapters: `page`, `crawl` (`depth` 1 to 2, optional `stay_under`), `github` (owner/repo URL; repos over the 20 MB archive limit are skipped). If the file is invalid, HIVE keeps the last good registry and shows the error in the control bar and log.
Set `HIVE_KNOWLEDGE_LLM=0` to keep the local model out of relevance checks (documents matching no registry terms then wait for manual review).

### Protection and Recovery
- **Integrity check:** full SQLite check.
- **Back up now:** a verified snapshot.
- **Rebuild search:** recreates the keyword index from stored text.
- Automatic snapshots every 300 seconds (and on clean shutdown), two rotating generations.

---

## 5. Settings (environment variables)

Set these before starting (for example `set HIVE_DATA_DIR=D:\HIVE-Test\data` then `START-HIVE.cmd`).

| Variable | Default | Meaning |
|---|---|---|
| `HIVE_DATA_DIR` | `data` in the project | Where the database and files live. **Use a new folder for a disposable test instance.** |
| `HIVE_BACKUP_DIR` | none | A separate drive/folder for snapshots (best practice). Use a folder dedicated to this install |
| `HIVE_BACKUP_INTERVAL` | `300` | Seconds between snapshots (minimum 30) |
| `HIVE_RESET_DIR` | sibling `HIVE-RECOVERY` | Where reset archives go |
| `HIVE_MAX_FILE_BYTES` | 20 MiB | Largest single file accepted |
| `HIVE_MAX_BATCH_BYTES` | 256 MiB | Largest batch |
| `HIVE_MAX_BATCH_ITEMS` | 1,000 | Most items per batch |
| `HIVE_OLLAMA_MODEL` | `qwen3:1.7b` | Model used for labeling |
| `HIVE_EMBED_MODEL` | `embeddinggemma` | Model used for semantic search |
| `HIVE_CLASSIFY_OFFLINE` | off | `1` = rule-based labels only, never call Ollama |
| `HIVE_SCRAPER_ROOT` | sibling `XsCRAPERsX` | Where the scraper checkout is |
| `HIVE_KNOWLEDGE_REGISTRY` | `knowledge_registry.json` | Alternate knowledge registry file |
| `HIVE_KNOWLEDGE_LLM` | on | `0` = don't use the local model for relevance checks |

Knowledge Intelligence's own limits (mode, budgets, concurrency, storage, disk reserve, daily caps, collection window, intervals) are set in its **Schedules and limits** panel or `GET/PUT /api/knowledge/settings`.
`.env.example` is an empty placeholder; HIVE reads real environment variables.

---

## 6. API quick reference

Everything is on `127.0.0.1:8765`. Full interactive list: `/docs`. Details also in `API-REFERENCE.md` and `COLLECTION-API.md`.

| Method and path | Use |
|---|---|
| POST `/api/resources` | Upload files (multipart `files`) |
| POST `/api/notes` | Save a note (`title`, `body`) |
| GET `/api/resources` | List (filters `q`, `category`, `status`, `offset`) |
| GET `/api/resources/{id}` | Text, source, labels, tags |
| POST `/api/resources/{id}/{action}` | pause, resume, cancel, retry |
| PUT `/api/resources/{id}/organization` | Replace labels and tags |
| GET `/api/taxonomy` | Categories |
| GET `/api/search?q=&mode=keyword\|semantic\|hybrid&limit=1-50` | Search. Returns `hits`, `model`, `semantic_error` |
| GET `/api/resources/{id}/related` | Related items |
| GET `/api/summary`, `/api/stream` | Snapshot, live updates (SSE) |
| GET `/api/settings`, `/api/health` | Active settings, database health |
| GET `/api/recovery/integrity` | Integrity check |
| POST `/api/recovery/backup`, `/api/recovery/rebuild` | Snapshot, rebuild search |
| `/api/knowledge/...` | `overview, coverage, gaps, analyze, jobs, review, sources, freshness, quality, growth, versions, settings, control/*, readiness, requests` |

Example (PowerShell):
```powershell
Invoke-RestMethod "http://127.0.0.1:8765/api/search?q=sqlite%20wal&mode=hybrid&limit=5"
```

---

## 7. Backup, reset and restore

- HIVE verifies its snapshots and keeps two generations. On startup, if the main database fails its check, HIVE tries both backups and preserves the failed one under a quarantine name. If nothing healthy exists, **keep all files** and don't delete anything.
- A crash can lose writes newer than the last snapshot. Put snapshots on another drive with `HIVE_BACKUP_DIR`.
- Keep the `.hive-backup-id` marker with the data folder.

**Reversible reset** (stop HIVE first):
```
RESET-HIVE.cmd
```
This archives the data folder (default: sibling `HIVE-RECOVERY`) and starts an empty database. Nothing is lost.
Choose folders, or restore an archive:
```
RESET-HIVE.cmd --data C:\HIVE-Test\data --recovery C:\HIVE-Test\archive
RESET-HIVE.cmd --data C:\HIVE-Test\data --recovery C:\HIVE-Test\archive --restore C:\HIVE-Test\archive\data-ARCHIVEID
```
The archive and data folders must be on the same drive (a fast atomic rename). Restoring archives whatever it replaces. Reset refuses to run while HIVE is running.
`RESET-HIVE.cmd` works even where PowerShell scripts are disabled.

---

## 8. Tests

```
.venv\Scripts\python.exe -m pytest -q          # back end (needs the dev group: uv sync --group dev)
cd web && npm test                              # front end
.venv\Scripts\python.exe tools\smoke.py         # UI + live updates, isolated data, uses port 8765
.venv\Scripts\python.exe tools\make_test_kit.py --help    # builds a disposable acceptance kit
```
Stop HIVE before `smoke.py`, because both use port 8765. Tests use temporary data and don't touch your library.

---

## 9. Security and good manners

- HIVE listens on loopback only and checks the web **Host** and the **Origin** of writes. Keep it that way; don't expose it to the network.
- Web collection uses public addresses only, standard ports, bounded reads and validated redirects, and obeys `robots.txt`. Redirects from the Internet Archive are allowed only to `*.archive.org` over HTTPS.
- ZIPs are read in memory with size, count and compression limits; unsafe paths, links, devices, encrypted members and case-duplicate names are rejected.
- Local Git is read-only (committed objects, transport off). Downloaded files are never executed.
- Read each provider's terms and license before collecting. HIVE records the license basis where the source supplies one.
- Parsers run inside the HIVE process (no sandbox yet).

---

## 10. Troubleshooting

### Installing and starting
| Problem | Cause | Fix |
|---|---|---|
| `Install uv and put it on PATH.` | `uv` not found | Install uv (`pip install uv` or the installer), reopen the terminal, rerun `INSTALL.cmd` |
| `Install Node.js and put npm on PATH.` | Node missing | Install Node.js 20+, reopen the terminal |
| `uv sync` can't find Python 3.12 | HIVE needs exactly 3.12 (`>=3.12,<3.13`); 3.13 won't do | `uv python install 3.12`, then rerun `INSTALL.cmd` |
| `npm ci` or the build fails | Broken or partial `node_modules` | Delete `web\node_modules`, rerun `INSTALL.cmd`. Check network access to the npm registry |
| `Run INSTALL.cmd first.` | `.venv\Scripts\uvicorn.exe` or `web\dist\index.html` missing | Run `INSTALL.cmd` and let it finish |
| Page loads blank or old | The web screen wasn't rebuilt | Rerun `INSTALL.cmd`, hard-refresh (`Ctrl+F5`) |
| Port 8765 already in use | Another HIVE, `smoke.py`, or another program | Stop it (Dock **Stop**, or end the process in Task Manager). To change the port, edit `--port` in `START-HIVE.cmd` (and the URL in `project-dock.json`) |
| Dock shows "Port taken by something else" | A non-HIVE program has 8765 | Free the port, or move HIVE as above |
| Can't open it using the PC name or a network IP | Host/Origin check blocks it by design | Use `http://127.0.0.1:8765` or `http://localhost:8765` |
| PowerShell says scripts are disabled | Execution policy | Use the `.cmd` launchers; they don't need PowerShell scripts |

### Adding and finding things
| Problem | Cause | Fix |
|---|---|---|
| File rejected as too big | Over the limits | Raise `HIVE_MAX_FILE_BYTES` / `HIVE_MAX_BATCH_BYTES` / `HIVE_MAX_BATCH_ITEMS`, or split the batch |
| Item stuck in queue or error | Interrupted or failed processing | Use **Retry** in Resource Explorer. A restart also recovers interrupted items |
| Dropped folder doesn't keep structure | Browser doesn't expose directories | Use Chrome or Edge, or use Collection Center with a folder path |
| Keyword search misses something you just added | Not indexed yet, or index damaged | Wait for the queue to finish; if still missing, **Protection and Recovery > Rebuild search** |
| Semantic or hybrid search returns nothing or `semantic_error` | Ollama not running, or model missing | Start Ollama, run `ollama pull embeddinggemma`. Keyword search keeps working meanwhile |
| Labels look generic | Ollama unavailable, or offline mode on | Start Ollama and `ollama pull qwen3:1.7b`; make sure `HIVE_CLASSIFY_OFFLINE` isn't `1`. Fix any label by hand |
| Changed the embedding model and results are odd | Vectors are stored per model, digest and size | HIVE builds new vectors for the new model in the background; old ones are kept separate. Give it time |
| Search is slow on a huge library | Semantic search scans the active model's vectors | Known limit (a dedicated vector index is on the roadmap) |

### Collecting
| Problem | Cause | Fix |
|---|---|---|
| Catalog collectors say the scraper checkout is missing | `XsCRAPERsX` isn't beside HIVE | Set `HIVE_SCRAPER_ROOT` to its folder before starting |
| Website collection finds nothing | `robots.txt` blocks it, address isn't public, non-standard port, or a redirect was rejected | Check the run's log and receipts. Only public sites on standard ports work |
| GitHub project skipped | Over the 20 MB archive limit | Collect specific folders or documentation pages instead |
| Local Git repo collects nothing | Only committed content is read; checkout must be standard | Commit the files; point to the repository root |
| Collection doesn't pause immediately | Pause and cancel apply between items | Wait for the current item |
| Scheduled source keeps running | Schedule still on | Disable the schedule on the saved source |

### Knowledge Intelligence
| Problem | Cause | Fix |
|---|---|---|
| Nothing downloads | Manual mode, jobs not approved | Approve jobs in Collection priorities |
| Can't switch to automatic or **Approve top 10** is off | Readiness test hasn't passed | Run the readiness self-test in Schedules and limits |
| Jobs waiting with a reason in the control bar | Outside the collection window, or budgets / disk reserve reached | Read the control bar message; adjust limits |
| Everything stays paused | Emergency stop is still active (it survives restarts) | **Clear stop**, then **Resume collection** |
| "Registry invalid" message | Edited `knowledge_registry.json` has an error | Fix the JSON; HIVE keeps the last good copy meanwhile |
| Documents sit in the review queue | No registry terms matched and the model check is off | Approve/reject in Quality, or leave `HIVE_KNOWLEDGE_LLM` on |

### Recovery
| Problem | Cause | Fix |
|---|---|---|
| Integrity check fails | Database damage | Restart HIVE (it tries both snapshots automatically). Keep every file for inspection |
| `RESET-HIVE.cmd` refuses | HIVE is still running | Stop HIVE, then reset |
| Reset or restore fails across drives | Archive and data must share a drive | Use `--recovery` on the same drive as `--data` |
| Want to undo a reset | | `RESET-HIVE.cmd --restore <archive folder>`, see section 7 |

**Where to look:** with Dock, the **Log** button opens the newest launch log (`project-dock\logs\hive-*.log`). Without Dock, read the console window. The **System Monitor** panel shows live service health.

---

## 11. What's in the folder

| Path | Responsibility |
|---|---|
| `hive.py` | Web API, request checks, background workers, live updates |
| `storage.py` | SQLite, file checks and text extraction, search index, backups |
| `sources.py` | Source scheduling, collection checkpoints, intake receipts |
| `source_network.py` | Safe HTTP, Git and GitHub readers |
| `scraper_adapters.py` | Link to XsCRAPERsX collectors |
| `knowledge.py`, `knowledge_api.py`, `knowledge_registry.json` | Knowledge Intelligence |
| `classification.py` | Categories, Ollama labeling, rule-based fallback |
| `retrieval.py` | Chunks, vectors, hybrid ranking |
| `monitor.py` | Real PC and service measurements |
| `recovery.py`, `RESET-HIVE.cmd`, `.PS1`, `.PY` | Verified archive and restore |
| `INSTALL.cmd`, `START-HIVE.cmd` | Install and run |
| `web\` | React front end (`src`, built output in `dist`) |
| `tests\`, `tools\` | Tests, smoke check, fixture maker |
| `data\` | Your library (ignored by Git). **Back this up.** |
| Design and status docs | `ARCHITECTURE`, `PROJECT-MAP`, `SECURITY`, `IMPLEMENTATION-STATUS`, `ROADMAP`, `CHANGELOG`, `RELEASE-NOTES`, `TEST-REPORT`, `KNOWLEDGE-*`, `COLLECTION-*`, `RECOVERY-GUIDE` |

Some files (`INSTALL.md`, `TROUBLESHOOTING.md`, `CONFIGURATION.md`, `KNOWN-ISSUES.md`, `REQUIREMENTS.md`, `.env.example`) are still empty placeholders. This README covers that ground.

---

## 12. Limits worth knowing

- Agent execution and an interactive coding workspace don't exist yet.
- The topic, archive and live-gallery collectors haven't had a real-provider run.
- One collection worker runs at a time.
- Rule-based category confidence is a heuristic, not a probability.
- Parsers aren't sandboxed. HIVE is for one trusted workstation.
- Bulk knowledge collection has not been run against the production library; one live document was collected on a disposable instance.

See `ROADMAP.md` for what's planned.
