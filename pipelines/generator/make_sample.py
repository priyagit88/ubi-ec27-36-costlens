"""Cut a small, committable sample out of the full generated data.

The full exports (13-21 MB each) are git-ignored; reviewers can regenerate them with the seeded
generator. This sample lets them look at real rows without running anything.

Default window 14-20 Oct 2026 contains planted spikes (e.g. aws-anom-02, azure-anom-06), so the
sample shows both normal days and anomalies. The full answer key is copied as-is (20 rows).

    python -m pipelines.generator.make_sample --source data/landing --dest data/sample
"""

import argparse
import shutil
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from pipelines.log import get_logger, setup_logging

log = get_logger("sample")

DEFAULT_START = date(2026, 10, 14)
DEFAULT_DAYS = 7


def _in_window(dates: pd.Series, start: date, days: int) -> pd.Series:
    end = start + timedelta(days=days - 1)
    return (dates >= pd.Timestamp(start)) & (dates <= pd.Timestamp(end))


def make_sample(
    source: Path, dest: Path, start: date = DEFAULT_START, days: int = DEFAULT_DAYS
) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    written = []

    # Read everything as text so the sample is byte-for-byte the same values as the source.
    for csv in sorted((source / "aws").glob("*.csv")):
        df = pd.read_csv(csv, dtype=str, keep_default_na=False)
        dates = pd.to_datetime(df["lineItem/UsageStartDate"]).dt.tz_localize(None)
        out = dest / f"sample_{csv.name}"
        df[_in_window(dates, start, days)].to_csv(out, index=False)
        written.append(out)

    for csv in sorted((source / "azure").glob("*.csv")):
        df = pd.read_csv(csv, dtype=str, keep_default_na=False)
        dates = pd.to_datetime(df["Date"], format="%m/%d/%Y")
        out = dest / f"sample_{csv.name}"
        df[_in_window(dates, start, days)].to_csv(out, index=False)
        written.append(out)

    usage_src = source / "resource_usage.csv"
    if usage_src.exists():
        df = pd.read_csv(usage_src, dtype=str, keep_default_na=False)
        out = dest / "sample_resource_usage.csv"
        df[_in_window(pd.to_datetime(df["date"]), start, days)].to_csv(out, index=False)
        written.append(out)

    labels = source / "anomaly_labels.csv"
    if labels.exists():
        written.append(Path(shutil.copy(labels, dest / "anomaly_labels.csv")))
    return written


def main(argv: list[str] | None = None) -> list[Path]:
    parser = argparse.ArgumentParser(description="Cut a small sample from the generated data.")
    parser.add_argument("--source", type=Path, default=Path("data/landing"))
    parser.add_argument("--dest", type=Path, default=Path("data/sample"))
    parser.add_argument("--start", type=date.fromisoformat, default=DEFAULT_START)
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS)
    args = parser.parse_args(argv)
    setup_logging()
    written = make_sample(args.source, args.dest, args.start, args.days)
    for path in written:
        log.info(f"wrote {path}")
    return written


if __name__ == "__main__":
    main()
