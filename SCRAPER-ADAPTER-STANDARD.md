# Scraper adapter standard

Adapters yield a stable item key, proposed original filename, optional
reported content type, and a bounded byte reader. The key is unique per scan
and is used to checkpoint and suppress repeat delivery. Item readers may
raise a classified validation error or a retryable transport error.

The collection service owns scheduling, discovery limits, pause, resume,
cancel, retry, progress, logs, validation and submission. A collector yields
only data and does not launch subprocesses to run acquired content. The Git
adapter invokes Git solely to inspect its stored objects. Remote adapters
use the common bounded transport and honor scoped URL and access rules.

The receipt stores the collector version, source, timestamp, SHA-256,
content type and size. License is nullable; a matching SPDX identifier in the original content is recorded as declared metadata. Ingestion owns permanent
resource IDs, extracted text, classifications, tags and indexing status.
