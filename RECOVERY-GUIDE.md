# Recovery guide

HIVE takes a verified SQLite snapshot on a schedule and during clean server
shutdown. The default interval is 300 seconds. A crash or storage failure can
lose writes newer than the latest usable snapshot. Configure a separate
volume with `HIVE_BACKUP_DIR` and reserve space for both generations and a
staged database. Use a directory dedicated to this installation. SQLite WAL
supports normal crash recovery without rolling back to a snapshot.

On startup HIVE checks the primary SQLite database and attempts both backup
generations when the primary fails verification. A failed primary is preserved
under a quarantine filename. If no healthy copy is available, retain all files
for inspection.

## Reversible reset

Stop HIVE, then run `RESET-HIVE.cmd`. This archives the data directory and
starts an empty database. The default archive location is the sibling
`HIVE-RECOVERY` directory. The archive and active data directory must share a
volume for an atomic directory rename. To choose directories or restore a
specific archive, run:

```powershell
.\RESET-HIVE.cmd --data C:\HIVE-Test\data --recovery C:\HIVE-Test\archive
.\RESET-HIVE.cmd --data C:\HIVE-Test\data --recovery C:\HIVE-Test\archive --restore C:\HIVE-Test\archive\data-ARCHIVEID
```

Restoration archives the directory it replaces. The maintenance lock prevents
reset while the current HIVE server is running. Separate snapshot storage
remains outside the reset archive. Use separate snapshot paths for disposable
instances.

An external snapshot store uses a database-instance subdirectory. Keep the
`.hive-backup-id` marker with the data directory so startup can locate that
instance's rotation. A reset creates a new identity on the next start.
Restoring the archived data also restores its snapshot identity.

On workstations that disable PowerShell script execution, use the CMD
launcher. It calls the same Python recovery implementation directly.
