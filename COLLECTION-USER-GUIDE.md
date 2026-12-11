# Collection Center user guide

Select a collector and enter one absolute Windows path, public URL, or
catalog entry per line. For folders, use the local directory browser or enter the path from File Explorer. The browser folder picker in **Feed HIVE** uploads folder
contents, while a Collection Center directory path supports server-side
recurrence. A zero-second interval starts a one-time collection.

Open a collection run to inspect receipts, per-item failures and its log.
Pause, resume and cancel apply at item boundaries. A failed collection can
be retried. Saved sources can be run again or have their schedules disabled.

Schedule only sources you intend to revisit. XsCRAPERsX catalog selections
take their version from the checkout at registration. Set `HIVE_SCRAPER_ROOT`
before launch if the checkout is elsewhere.
