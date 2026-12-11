# HIVE security

HIVE binds to loopback and checks the HTTP Host and write Origin. It trusts
local processes and is intended for one workstation. Keep the listener local.

Local source adapters skip reparse points and open sources read-only.
Git reads committed objects with transport disabled. Uploads and ZIP members
are treated as data. ZIP extraction reads member bytes in memory within
entry, size and compression limits and rejects unsafe paths, links, devices,
encryption and case-insensitive duplicates.

HTTP collectors use public address checks, a pinned connection per request,
standard ports, bounded reads and redirect validation. Website collection
respects the site's robots rules. Catalog crawling constrains origin and path.
Read the provider's applicable usage and license terms before collection.
HIVE retains original bytes and preserves source metadata where available.

Operational limits include bounded retries, one collection worker, a serialized
Ollama call path, pressure checks before processing, and rotating logs and
snapshots. Collection and document parsers currently run within the HIVE
process. Untrusted downloads are never executed.
