# HIVE user guide

**Feed HIVE** accepts individual files, batches, ZIPs, folder selection and
folder drops in browsers that expose directory entries. A selected folder
retains its relative paths. Paste text creates a normal queued resource.

Use **Collection Center** for local folders, repository and website sources.
Recurrence is configured in seconds. Collection pause and cancel take effect
between items. Bytes already preserved in the intake queue remain eligible
for indexing. See the [collection guide](COLLECTION-USER-GUIDE.md).

Use **Resource Explorer** to filter resources and open the inspector. Edit
classification on an indexed document to supply categories, subcategories and
tags. **Knowledge Search** offers keyword, semantic and hybrid modes and shows
source citations. **System Monitor** shows only measurements the workstation or
service reports.

**Protection and Recovery** provides integrity checks, snapshots and search
rebuild. Agent execution and interactive code editing remain unavailable.

## Environment settings

| Variable | Default or behavior |
|---|---|
| `HIVE_DATA_DIR` | `data` under the project. |
| `HIVE_BACKUP_DIR` | Optional independent snapshot store. |
| `HIVE_BACKUP_INTERVAL` | Snapshot interval in seconds, default 300, minimum 30. |
| `HIVE_RESET_DIR` | Offline archive location, default sibling `HIVE-RECOVERY`. |
| `HIVE_MAX_FILE_BYTES` | 20 MiB. |
| `HIVE_MAX_BATCH_BYTES` | 256 MiB. |
| `HIVE_MAX_BATCH_ITEMS` | 1,000 items. |
| `HIVE_OLLAMA_MODEL` | `qwen3:1.7b`. |
| `HIVE_EMBED_MODEL` | `embeddinggemma`. |
| `HIVE_CLASSIFY_OFFLINE` | Set to `1` to use deterministic classification. |
| `HIVE_SCRAPER_ROOT` | Sibling `XsCRAPERsX` checkout. |
