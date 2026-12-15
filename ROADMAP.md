# HIVE roadmap

- HIVE 0.2 includes durable native intake, the Collection Center, organization,
  keyword and semantic retrieval, workstation telemetry and rotating recovery.
- Complete end-to-end live validation for GitHub and documentation providers,
  with provider-specific limits and license metadata where sources supply it.
- Validate the Gutendex, Internet Archive and live gallery collectors against
  the real providers on a connected workstation. YouTube music search stays in
  the standalone project because yt-dlp bypasses HIVE's bounded transport.
  Keep existing variants independently available.
- Improve collection checkpointing for remote archives and add provider-aware
  scheduling. Add paginated collection exports and a dedicated vector index
  if the collection outgrows local scans.
- Agent execution and a coding workspace remain future work.
