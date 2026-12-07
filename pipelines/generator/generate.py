"""Command line entry point for the synthetic billing generator.

Example (from the repo root):
    python -m pipelines.generator.generate --seed 42 --start 2026-09-01 --days 90 --rows 50000

Files are written under --out (default data/landing/):
    aws/aws_cur_2026-09-01_2026-11-29.csv
    azure/azure_costdetails_2026-09-01_2026-11-29.csv
    anomaly_labels.csv   <- answer key of planted spikes, used to measure detector recall
    resource_usage.csv   <- daily CPU/memory of resizable resources, read by the agent
"landing" is where provider exports arrive before the pipeline ingests them into Bronze.
"""

import argparse
from datetime import date
from pathlib import Path

from pipelines.generator.aws_export import write_aws_export
from pipelines.generator.azure_export import write_azure_export
from pipelines.generator.config import GeneratorConfig
from pipelines.generator.injection import write_labels
from pipelines.generator.usage import write_usage
from pipelines.log import get_logger, setup_logging

log = get_logger("generator")

WRITERS = {"aws": write_aws_export, "azure": write_azure_export}


def main(argv: list[str] | None = None) -> list[Path]:
    """Write one export per provider plus the labels file. Returns the export paths."""
    defaults = GeneratorConfig()
    parser = argparse.ArgumentParser(description="Generate synthetic multi-cloud billing exports.")
    parser.add_argument("--seed", type=int, default=defaults.seed)
    parser.add_argument("--start", type=date.fromisoformat, default=defaults.start_date)
    parser.add_argument("--days", type=int, default=defaults.days)
    parser.add_argument("--rows", type=int, default=defaults.rows_per_provider, help="rows per provider")
    parser.add_argument("--anomalies", type=int, default=defaults.anomalies_per_provider,
                        help="planted spikes per provider")
    parser.add_argument("--untagged-share", type=float, default=defaults.untagged_share,
                        help="share of resources without tags, e.g. 0.05")
    parser.add_argument("--providers", default=",".join(WRITERS), help="comma separated, e.g. aws,azure")
    parser.add_argument("--out", type=Path, default=Path("data/landing"))
    args = parser.parse_args(argv)
    setup_logging()

    cfg = GeneratorConfig(
        seed=args.seed,
        start_date=args.start,
        days=args.days,
        rows_per_provider=args.rows,
        anomalies_per_provider=args.anomalies,
        untagged_share=args.untagged_share,
    )
    providers = [p.strip() for p in args.providers.split(",")]
    written = []
    for provider in providers:
        path = WRITERS[provider](cfg, args.out / provider)
        log.info(f"{provider}: wrote {path}")
        written.append(path)
    labels = write_labels(cfg, providers, args.out)
    log.info(f"labels: wrote {labels}")
    usage = write_usage(cfg, providers, args.out)
    log.info(f"usage: wrote {usage}")
    return written


if __name__ == "__main__":
    main()
