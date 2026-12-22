"""Import a FOCUS-format cost file (any mix of providers) into the landing area.

A real FOCUS export holds several providers in one file, for example the FinOps Foundation's public
sample (100,000 rows: AWS, Microsoft, Oracle, Google Cloud). This splits it by ProviderName into one
landing file per provider, keeping every column exactly as it came, so Bronze stores it unchanged. The
normal stages then run as usual: the Silver mapper recognises FOCUS columns and uses only the ones it needs.

    python -m pipelines.focus_import data/focus_sample_100000.csv.gz
    python -m pipelines.run_pipeline --focus-file data/focus_sample_100000.csv.gz

The file can be .csv or .csv.gz, on disk or already in storage (an S3 key such as landing/focus/x.csv).
Without --start/--end the period runs from the first day of the earliest month to the last day in the
file. Rows outside an explicit period are left out and counted.
"""

import argparse
import io
import os
from datetime import date

import pandas as pd

from pipelines.bronze import period_label
from pipelines.log import get_logger, setup_logging
from pipelines.silver import REQUIRED_FOCUS_COLUMNS, provider_key
from pipelines.storage import StorageAdapter, check_key, get_storage

log = get_logger("focus_import")

NEEDED = ("ProviderName", "BilledCost", "ChargePeriodStart")


def provider_slug(name: str) -> str:
    """Kept for callers of the first version: same as silver.provider_key."""
    return provider_key(name)


def _is_storage_key(path: str) -> bool:
    """An absolute or "../" path can't be a storage key (the storage refuses it), so a missing local file
    like /tmp/x.csv is reported as not found instead of as an invalid key."""
    try:
        check_key(path)
        return True
    except ValueError:
        return False


def _read(storage: StorageAdapter, path: str) -> pd.DataFrame:
    """dtype=str and no NA guessing: every value arrives exactly as written ("NULL" included)."""
    if os.path.exists(path):
        source: object = path
    elif _is_storage_key(path) and storage.exists(path):
        source = io.BytesIO(storage.read_bytes(path))
    else:
        raise FileNotFoundError(f"{path} is neither a local file nor a key in pipeline storage")
    compression = "gzip" if path.endswith(".gz") else "infer"
    return pd.read_csv(source, dtype=str, keep_default_na=False, compression=compression)


def import_focus_file(storage: StorageAdapter, path: str, start: date | None = None,
                      end: date | None = None) -> dict:
    raw = _read(storage, path)
    missing = [c for c in NEEDED if c not in raw.columns]
    if missing:
        raise ValueError(f"{path} does not look like a FOCUS file: missing {', '.join(missing)}")
    absent = [c for c in REQUIRED_FOCUS_COLUMNS if c not in raw.columns]
    if absent:
        log.warning(f"FOCUS columns not in the file, filled with blanks: {absent}")

    days = pd.to_datetime(raw["ChargePeriodStart"].replace("NULL", ""), utc=True, errors="coerce",
                          format="ISO8601").dt.date
    if days.isna().all():
        raise ValueError("no readable ChargePeriodStart values")
    first, last = days.min(), days.max()
    start, end = start or first.replace(day=1), end or last
    if start > end:
        raise ValueError(f"start {start} is after end {end}")

    # Unreadable dates stay in (the period check in data quality reports them); out-of-period rows go.
    inside = days.isna() | ((days >= start) & (days <= end))
    dropped = int((~inside).sum())
    if dropped:
        log.warning(f"{dropped} rows fall outside {start}..{end} and were left out")
    raw = raw[inside]

    period = period_label(start, end)
    keys = raw["ProviderName"].map(provider_key)
    written: dict[str, int] = {}
    for key, part in raw.groupby(keys, sort=True):
        buffer = io.StringIO()
        part.to_csv(buffer, index=False)
        # Replace only this period's landing files: other periods (synthetic data too) stay.
        for old in storage.list(f"landing/{key}"):
            if old.endswith(f"_{period}.csv"):
                storage.delete_key(old)
        storage.write_bytes(f"landing/{key}/focus_{key}_{period}.csv", buffer.getvalue().encode())
        written[str(key)] = len(part)
    names = raw.groupby(keys)["ProviderName"].first().to_dict()
    log.info(f"imported {len(raw)} rows from {path} for {period}: {written} (names in file: {names})")
    return {"rows": written, "providers": sorted(written), "start": start.isoformat(),
            "end": end.isoformat(), "first_day": first.isoformat(), "last_day": last.isoformat(),
            "dropped_outside_period": dropped}


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description="Split a FOCUS CSV into per-provider landing files.")
    parser.add_argument("file", help="FOCUS .csv or .csv.gz, a local path or a storage key")
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    args = parser.parse_args(argv)
    setup_logging()
    return import_focus_file(get_storage(), args.file, args.start, args.end)


if __name__ == "__main__":
    main()
