# CostLens database image with the demo data already inside (published to GitHub Container Registry).
# Build context is infra/ghcr/db. costlens.sql.gz is a pg_dump of the demo database taken on 31 Dec 2026:
# the seed-42 synthetic billing data (100,000 rows), usage, anomalies, budgets, demo users, the policy
# embeddings and the recommendations and audit log made while testing. No real accounts or secrets.
#
# Postgres runs the files in /docker-entrypoint-initdb.d once, the first time it starts with an empty data
# volume, so a new volume starts with exactly this data. Later starts keep whatever is in the volume.
FROM pgvector/pgvector:pg16@sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30

COPY costlens.sql.gz /docker-entrypoint-initdb.d/01-costlens.sql.gz
