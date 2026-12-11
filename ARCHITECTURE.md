# HIVE architecture

The browser uses FastAPI over loopback. SQLite WAL is the durable store for
original bytes, resource lifecycle state, classifications, audit entries,
collection receipts and vector jobs. Resource insertion and provenance are
transactional. Ingestion writes the extracted text, FTS5 rows, classification
and chunk rows together. Startup recovers interrupted claims under a
cross-process maintenance lock.

One collection loop discovers and preserves items. An independent ingestion
loop delivers receipts, extracts and indexes documents, and batches embeddings.
The SQLite handoff keeps either the receipt payload or the committed resource
payload available through a crash. System telemetry and periodic snapshots
run on separate tasks. SSE supplies live summaries; the frontend bounds
fallback requests to a single in-flight poll with a timeout.

Embeddings are partitioned by Ollama model name, model digest and dimensions.
Semantic retrieval compares vectors in the active partition and chooses the
best matching chunk per document. Hybrid retrieval fuses keyword and semantic
ranks. Source citations identify resource origins and semantic results include
chunk offsets. See [Collection architecture](COLLECTION-ARCHITECTURE.md).
