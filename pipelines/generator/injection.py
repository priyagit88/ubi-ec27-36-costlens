"""Planted problems in the synthetic data: cost spikes (anomalies) and untagged resources.

- Anomalies: 10 per provider. Each multiplies one resource's cost by 3-6x for 1-3 days.
  Every planted spike is written to anomaly_labels.csv (the "answer key"), so the detector's
  recall can be measured against it (AC-02, recall >= 80%).
- Untagged: ~5% of resources never carry tags, which feeds the untagged-cost report (FR-G01).
All choices are seeded, so the same config always plants the same problems.
"""

import random
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from pipelines.generator.catalog import Resource, build_resources
from pipelines.generator.charges import ChargeLine, build_charge_lines
from pipelines.generator.config import GeneratorConfig

MIN_DAYS, MAX_DAYS = 1, 3
MIN_MULT, MAX_MULT = 3.0, 6.0

LABEL_COLUMNS = [
    "anomaly_id", "provider", "resource_id", "team", "environment",
    "service_name", "service_category", "start_date", "end_date", "multiplier",
]


@dataclass(frozen=True)
class PlannedAnomaly:
    anomaly_id: str
    resource: Resource
    start_date: date
    end_date: date          # inclusive
    multiplier: float

    def covers(self, day: date) -> bool:
        return self.start_date <= day <= self.end_date


def untagged_resource_ids(provider_key: str, cfg: GeneratorConfig) -> frozenset[str]:
    """The resources that never carry tags (same seed -> same set)."""
    resources = build_resources(provider_key, cfg.seed)
    count = round(len(resources) * cfg.untagged_share)
    rng = random.Random(f"{cfg.seed}-{provider_key}-untagged")
    return frozenset(r.resource_id for r in rng.sample(resources, count))


def plan_anomalies(provider_key: str, cfg: GeneratorConfig) -> list[PlannedAnomaly]:
    """Choose which resources spike, when, and by how much."""
    if cfg.anomalies_per_provider == 0:
        return []
    if cfg.days < cfg.baseline_days + MAX_DAYS:
        raise ValueError(f"need at least {cfg.baseline_days + MAX_DAYS} days to plant anomalies")

    untagged = untagged_resource_ids(provider_key, cfg)
    # Only tagged resources: a spike must be attributable to a team to be judged later.
    candidates = [r for r in build_resources(provider_key, cfg.seed) if r.resource_id not in untagged]
    rng = random.Random(f"{cfg.seed}-{provider_key}-anomalies")
    rng.shuffle(candidates)

    planned: list[PlannedAnomaly] = []
    used_groups: set[tuple[str, str, str]] = set()
    for resource in candidates:
        # One spike per team/environment/service group, so two spikes never blur into one.
        group = (resource.team, resource.environment, resource.service.category)
        if group in used_groups:
            continue
        used_groups.add(group)
        length = rng.randint(MIN_DAYS, MAX_DAYS)
        start_index = rng.randint(cfg.baseline_days, cfg.days - MAX_DAYS)
        start = cfg.start_date + timedelta(days=start_index)
        planned.append(
            PlannedAnomaly(
                anomaly_id=f"{provider_key}-anom-{len(planned) + 1:02d}",
                resource=resource,
                start_date=start,
                end_date=start + timedelta(days=length - 1),
                multiplier=round(rng.uniform(MIN_MULT, MAX_MULT), 2),
            )
        )
        if len(planned) == cfg.anomalies_per_provider:
            break
    return planned


def apply_anomalies(lines: list[ChargeLine], anomalies: list[PlannedAnomaly]) -> list[ChargeLine]:
    """Multiply cost (and usage) of every line that falls inside a planted spike."""
    by_resource: dict[str, list[PlannedAnomaly]] = {}
    for a in anomalies:
        by_resource.setdefault(a.resource.resource_id, []).append(a)

    result = []
    for line in lines:
        mult = 1.0
        for a in by_resource.get(line.resource.resource_id, []):
            if a.covers(line.day):
                mult *= a.multiplier
        if mult != 1.0:
            line = replace(
                line,
                billed_cost=round(line.billed_cost * mult, 6),
                effective_cost=round(line.effective_cost * mult, 6),
                usage_quantity=round(line.usage_quantity * mult, 3),
            )
        result.append(line)
    return result


def prepare_lines(provider_key: str, cfg: GeneratorConfig) -> tuple[list[ChargeLine], frozenset[str]]:
    """Charge lines with spikes applied, plus the ids of untagged resources. Used by both writers."""
    lines = apply_anomalies(build_charge_lines(provider_key, cfg), plan_anomalies(provider_key, cfg))
    return lines, untagged_resource_ids(provider_key, cfg)


def write_labels(cfg: GeneratorConfig, providers: list[str], out_dir: Path) -> Path:
    """Write the answer key of planted anomalies for the given providers."""
    rows = []
    for provider_key in providers:
        for a in plan_anomalies(provider_key, cfg):
            rows.append(
                {
                    "anomaly_id": a.anomaly_id,
                    "provider": provider_key,
                    "resource_id": a.resource.resource_id,
                    "team": a.resource.team,
                    "environment": a.resource.environment,
                    "service_name": a.resource.service.name,
                    "service_category": a.resource.service.category,
                    "start_date": a.start_date.isoformat(),
                    "end_date": a.end_date.isoformat(),
                    "multiplier": a.multiplier,
                }
            )
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "anomaly_labels.csv"
    pd.DataFrame(rows, columns=LABEL_COLUMNS).to_csv(path, index=False)
    return path
