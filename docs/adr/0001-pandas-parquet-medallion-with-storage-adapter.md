# ADR 0001: pandas and Parquet medallion pipeline behind a storage adapter

**Status:** Accepted, December 2026 · **Requirements:** FR-M01 to FR-M04, assignment 6.4 and 6.8

## Context

The pipeline must turn two providers' billing exports (100,000 rows over 90 days) into Bronze, Silver and
Gold layers, run with one command, re-run without duplicates, and feed PostgreSQL. The assignment
recommends S3 prefixes and Lambda, but local execution with Docker Compose must always work, and a
reviewer must run it on an 8 GB laptop.

## Options

| Option | For | Against |
|---|---|---|
| A. PySpark or Databricks with Delta tables | Scales to billions of rows; Delta gives ACID merges | A JVM and Spark in Docker need several GB of RAM; Databricks Free Edition cannot be part of `docker compose up`; far more than 100,000 rows need |
| B. dbt or SQL inside PostgreSQL only | Simple, one engine | No file layers, so Bronze and Silver would not exist as files; ties transformation to the serving database |
| C. pandas + Parquet, partitioned by provider and period, behind a small storage interface | Runs in one small container in seconds; Parquet keeps types; the same code can write to local folders or S3 | Single machine; partition replacement instead of a transactional merge |

## Decision

Option C. Every stage reads and writes through `pipelines/storage.py`, which has a local adapter
(folders under `DATA_ROOT`) and an S3 adapter (`PIPELINE_STORAGE=s3`, any S3-compatible endpoint).
Layers are partitioned as `layer/table/provider=<p>/period=<start>_<end>/`, and each stage replaces its
own partition, which makes re-runs idempotent. `pipelines/lambda_handler.py` runs the same pipeline
from an S3 upload event.

## Consequences

- Measured: 100,000 synthetic rows run end to end in about 25 seconds on S3 (MinIO), and a 100,000-row
  real FOCUS export imports in 36 seconds, both including the database load.
- Re-running the same period gives identical row counts and totals (tested).
- The S3 and Lambda paths were tested only locally: moto in unit tests, MinIO in Docker, and AWS's own
  Lambda emulator image. Nothing ran on a real AWS account.
- Volumes much larger than a few million rows per period would need chunked reads or a move to Spark.
  The storage interface keeps that change contained.
