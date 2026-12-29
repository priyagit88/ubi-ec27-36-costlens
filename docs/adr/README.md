# Architecture decision records

Each record states the problem, the options considered, what was chosen and what it costs us.
Smaller decisions are in the [decision log](../decisions.md).

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-pandas-parquet-medallion-with-storage-adapter.md) | pandas + Parquet Bronze/Silver/Gold behind a storage adapter (local folders or S3), not Spark or Databricks | Accepted |
| [0002](0002-local-llm-with-ollama.md) | Local open-weight models through Ollama (`qwen3:1.7b`, `nomic-embed-text`), not a hosted LLM API | Accepted |
| [0003](0003-pgvector-and-section-chunking.md) | Policy vectors in PostgreSQL with pgvector, one chunk per policy section | Accepted |
| [0004](0004-anomaly-detection-rolling-baseline.md) | Rolling same-day-type baseline with three thresholds, not an ML model | Accepted |
| [0005](0005-rules-decide-agent-explains.md) | Fixed rules choose the action and saving; the agent gathers evidence and explains; the server enforces approval | Accepted |

Format: context, options, decision, consequences. All dated December 2026.
