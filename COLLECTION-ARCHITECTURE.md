# Collection architecture

HIVE reads selected literal settings from the sibling XsCRAPERsX checkout and
pins the script digest and settings at source registration. Legacy entry
points have side effects during import. The catalog reader parses assignments
without importing or executing them. Native HIVE adapters provide transport,
original-byte validation and the durable handoff.

Collection scans maintain independent state from ingestion jobs. Each scanned
item and receipt commit together. Delivery checks SHA-256 again and atomically
assigns the permanent HIVE resource ID. Duplicate deliveries attach provenance.
A receipt retains its bytes until delivery commits. On restart, collection
claims return to the queue and committed receipt keys are reused. Crawl
parents can be read from the receipt or indexed resource to recover the
discovery frontier. A site change between attempts can affect undiscovered
links.

The current worker does not continue fetching while the HIVE server is
stopped. Already committed receipt bytes survive that outage. One collection
loop and one ingestion loop run concurrently under the shared maintenance
lock. Operational status is measured from scan checkpoints and database
state. Exact final discovery totals become available when discovery completes.
