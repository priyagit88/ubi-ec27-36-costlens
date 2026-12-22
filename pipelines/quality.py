"""Data quality checks on the Silver table (assignment 6.4: >= 5 checks, results stored and surfaced).

8 checks per provider (decisions.md D-028). Two severities:
- error   -> a failure stops the pipeline before Gold, so bad data never reaches the dashboard
- warning -> recorded, the pipeline continues

Results are written to quality/dq_results/provider=<p>/period=<start>_<end>/results.json
(replaced on each run) and loaded into the PostgreSQL dq_results table in Phase 2.

    python -m pipelines.quality --start 2026-09-01 --end 2026-11-29 --providers aws,azure
    (exit code 1 if any error-level check fails)
"""

import argparse
import json
import logging
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime

import pandas as pd

from pipelines.bronze import period_label
from pipelines.log import get_logger, setup_logging
from pipelines.silver import REQUIRED_FOCUS_COLUMNS, UNTAGGED, read_bronze, read_silver
from pipelines.storage import StorageAdapter, get_storage

log = get_logger("quality")

# The raw cost column in each provider's Bronze file (checked BEFORE conversion to numbers).
RAW_COST_COLUMN = {"aws": "lineItem/UnblendedCost", "azure": "CostInBillingCurrency"}
MIN_TAG_COVERAGE = 0.90


@dataclass(frozen=True)
class CheckResult:
    check_name: str
    provider: str
    period: str
    severity: str          # "error" | "warning"
    status: str            # "pass" | "fail" (error) | "warn" (warning)
    failed_rows: int
    total_rows: int
    details: str
    run_at: str


class DataQualityError(Exception):
    """Raised when at least one error-level check fails."""


def _result(name, severity, failed, total, details, ctx) -> CheckResult:
    if failed == 0:
        status = "pass"
    else:
        status = "fail" if severity == "error" else "warn"
    return CheckResult(name, ctx["provider"], ctx["period"], severity, status, int(failed), int(total),
                       details, ctx["run_at"])


def check_provider(
    silver: pd.DataFrame, bronze_raw: pd.DataFrame, provider: str, period: str, run_at: str
) -> list[CheckResult]:
    ctx = {"provider": provider, "period": period, "run_at": run_at}
    n = len(silver)
    results = []

    # 1. Required FOCUS columns present
    missing = [c for c in REQUIRED_FOCUS_COLUMNS if c not in silver.columns]
    details = f"missing: {missing}" if missing else "all 8 required columns present"
    total = len(REQUIRED_FOCUS_COLUMNS)
    results.append(_result("required_focus_columns_present", "error", len(missing), total, details, ctx))

    # 2. BilledCost numeric: raw values that are not empty but cannot be read as a number
    cost_column = next((c for c in (RAW_COST_COLUMN.get(provider), "BilledCost") if c in bronze_raw), None)
    raw = (bronze_raw[cost_column] if cost_column else pd.Series(dtype=str)).astype(str).str.strip()
    bad = raw.ne("") & pd.to_numeric(raw, errors="coerce").isna()
    examples = raw[bad].unique()[:3].tolist()
    results.append(_result("billed_cost_numeric", "error", bad.sum(), len(raw),
                           f"non-numeric examples: {examples}" if examples else "all costs numeric", ctx))

    cost = silver["BilledCost"] if "BilledCost" in silver else pd.Series([None] * n, dtype=float)

    # 3. BilledCost not null (AC-01: 0 nulls)
    nulls = cost.isna().sum()
    results.append(_result("billed_cost_not_null", "error", nulls, n, f"{nulls} null BilledCost values", ctx))

    # 4. ChargePeriodStart before ChargePeriodEnd (missing dates count as failures)
    if {"ChargePeriodStart", "ChargePeriodEnd"} <= set(silver.columns):
        bad_order = ~(silver["ChargePeriodStart"] < silver["ChargePeriodEnd"])
        failed, details = bad_order.sum(), f"{bad_order.sum()} rows where start is not before end"
    else:
        failed, details = n, "ChargePeriodStart/End column missing"
    results.append(_result("charge_period_start_before_end", "error", failed, n, details, ctx))

    # 5. No duplicate line-item ids
    dups = silver["x_LineItemId"].duplicated().sum() if "x_LineItemId" in silver else n
    results.append(_result("no_duplicate_line_ids", "error", dups, n, f"{dups} duplicate line ids", ctx))

    # 6. Row count reconciliation: every Bronze row must arrive in Silver
    diff = abs(len(bronze_raw) - n)
    results.append(_result("bronze_silver_row_count_match", "error", diff, len(bronze_raw),
                           f"bronze={len(bronze_raw)} silver={n}", ctx))

    # 7. BilledCost not negative (credits/refunds can be negative, so only a warning)
    negative = (cost < 0).sum()
    results.append(_result("billed_cost_non_negative", "warning", negative, n,
                           f"{negative} negative BilledCost values", ctx))

    # 8. Tag coverage: share of rows with a team tag must be >= 90%
    untagged = (silver["x_Team"] == UNTAGGED).sum() if "x_Team" in silver else n
    coverage = 1 - untagged / n if n else 0.0
    failed = untagged if coverage < MIN_TAG_COVERAGE else 0
    details = f"coverage {coverage:.1%} (minimum {MIN_TAG_COVERAGE:.0%}), {untagged} untagged rows"
    results.append(_result("tag_coverage", "warning", failed, n, details, ctx))
    return results


def results_key(provider: str, period: str) -> str:
    return f"quality/dq_results/provider={provider}/period={period}/results.json"


def run_quality_checks(
    storage: StorageAdapter, start: date, end: date, providers: list[str]
) -> list[CheckResult]:
    period = period_label(start, end)
    run_at = datetime.now(UTC).isoformat(timespec="seconds")
    all_results = []
    for provider in providers:
        bronze_raw, _ = read_bronze(storage, provider, period)
        results = check_provider(read_silver(storage, provider, period), bronze_raw, provider, period, run_at)
        payload = json.dumps([asdict(r) for r in results], indent=2).encode()
        storage.write_bytes(results_key(provider, period), payload)   # overwrite: idempotent
        all_results.extend(results)
    return all_results


def raise_on_errors(results: list[CheckResult]) -> None:
    failed = [r for r in results if r.status == "fail"]
    if failed:
        summary = "; ".join(f"{r.provider}/{r.check_name}: {r.details}" for r in failed)
        raise DataQualityError(f"{len(failed)} error-level check(s) failed: {summary}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run data quality checks on the Silver table.")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2026, 9, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 11, 29))
    parser.add_argument("--providers", default="aws,azure")
    args = parser.parse_args(argv)
    setup_logging()

    results = run_quality_checks(get_storage(), args.start, args.end, args.providers.split(","))
    for r in results:
        # pass -> INFO, warn -> WARNING, fail -> WARNING (warning-level check) or ERROR (error-level check)
        level = logging.INFO if r.status == "pass" else (
            logging.ERROR if r.severity == "error" else logging.WARNING)
        log.log(level, f"{r.provider} {r.status.upper()} {r.severity} {r.check_name}: {r.details}")
    try:
        raise_on_errors(results)
    except DataQualityError as exc:
        log.error(f"STOP: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
