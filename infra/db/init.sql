-- Runs once, the first time the Postgres container starts with an empty data volume.
-- Tables are NOT created here: Alembic migrations create the schema (Phase 2).
-- pgvector stores the RAG embeddings in the same database as the app data.
CREATE EXTENSION IF NOT EXISTS vector;
