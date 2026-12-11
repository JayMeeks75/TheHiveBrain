# Collection API

| Method and route | Use |
|---|---|
| GET `/api/collectors` | Registry, legacy script path, version and availability. |
| GET `/api/collection/directories` | List up to 200 child directories for the native path picker. |
| GET `/api/sources` | Saved source locations and schedules. |
| POST `/api/sources` | JSON list with `kind`, `location`, optional `watched` and `interval_seconds`. |
| PATCH `/api/sources/{id}/watch?enabled=true` | Enable or disable native folder watch. |
| POST `/api/sources/{id}/run` | Queue another run of a saved source. |
| POST `/api/sources/{id}/disable` | Disable future scheduling for a source. |
| GET `/api/scans` | Recent scan status, measurements and errors. |
| GET `/api/scans/{id}` | Receipt metadata, intake status, item errors and collector logs. |
| GET `/api/scans/{id}/report` | Download a JSON collection summary with up to 200 recent records per section. |
| POST `/api/scans/{id}/{action}` | Pause, resume, cancel or retry a failed scan. |

Source intake returns a source ID and scan ID per accepted entry. Supply one
to 50 locations at a time. Repeated scans use separate scan IDs but resources
deduplicate across scans by SHA-256.
