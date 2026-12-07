"""Bronze layer: copy raw provider exports from landing/ into bronze/, byte-for-byte unchanged.

Layout (decisions.md D-026):
    bronze/provider=aws/period=2026-09-01_2026-11-29/aws_cur_2026-09-01_2026-11-29.csv
    bronze/provider=aws/period=2026-09-01_2026-11-29/_manifest.json
    bronze/provider=azure/period=.../...
    bronze/usage/period=.../resource_usage.csv          (utilisation data, read later by the agent)

Idempotent: the period folder is emptied before writing, so running the same period twice gives
exactly one copy. The manifest records what was ingested (row count, SHA-256 checksum, time) for lineage.

    python -m pipelines.bronze --start 2026-09-01 --end 2026-11-29 --providers aws,azure
"""

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime

from pipelines.log import get_logger, setup_logging
from pipelines.storage import StorageAdapter, get_storage

log = get_logger("bronze")


@dataclass(frozen=True)
class BronzeResult:
    source: str          # e.g. "aws", "azure", "usage"
    landing_key: str
    bronze_key: str
    rows: int
    sha256: str
    bytes: int


def period_label(start: date, end: date) -> str:
    return f"{start.isoformat()}_{end.isoformat()}"


def _count_rows(data: bytes) -> int:
    """Data rows in a CSV written by pandas (header + one line per row, trailing newline)."""
    return max(data.count(b"\n") - 1, 0)


def _copy_partition(storage: StorageAdapter, source: str, landing_key: str, partition: str) -> BronzeResult:
    data = storage.read_bytes(landing_key)
    storage.delete_prefix(partition)                       # overwrite the whole partition
    bronze_key = f"{partition}/{landing_key.rsplit('/', 1)[-1]}"
    storage.write_bytes(bronze_key, data)
    result = BronzeResult(
        source=source,
        landing_key=landing_key,
        bronze_key=bronze_key,
        rows=_count_rows(data),
        sha256=hashlib.sha256(data).hexdigest(),
        bytes=len(data),
    )
    manifest = {**asdict(result), "ingested_at": datetime.now(UTC).isoformat(timespec="seconds")}
    storage.write_bytes(f"{partition}/_manifest.json", json.dumps(manifest, indent=2).encode())
    return result


def ingest_to_bronze(
    storage: StorageAdapter, start: date, end: date, providers: list[str], include_usage: bool = True
) -> list[BronzeResult]:
    period = period_label(start, end)
    results = []
    for provider in providers:
        matches = [k for k in storage.list(f"landing/{provider}") if k.endswith(f"_{period}.csv")]
        if len(matches) != 1:
            raise FileNotFoundError(
                f"expected exactly 1 landing file for {provider} period {period}, found {len(matches)}: "
                f"run the generator first (python -m pipelines.generator.generate)"
            )
        partition = f"bronze/provider={provider}/period={period}"
        results.append(_copy_partition(storage, provider, matches[0], partition))

    if include_usage and storage.exists("landing/resource_usage.csv"):
        results.append(
            _copy_partition(storage, "usage", "landing/resource_usage.csv", f"bronze/usage/period={period}")
        )
    return results


def main(argv: list[str] | None = None) -> list[BronzeResult]:
    parser = argparse.ArgumentParser(description="Ingest landing files into the Bronze layer.")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2026, 9, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 11, 29))
    parser.add_argument("--providers", default="aws,azure")
    args = parser.parse_args(argv)
    setup_logging()

    results = ingest_to_bronze(get_storage(), args.start, args.end, args.providers.split(","))
    for r in results:
        log.info(f"{r.source}: {r.rows} rows -> {r.bronze_key} (sha256 {r.sha256[:12]}...)")
    return results


if __name__ == "__main__":
    main()
