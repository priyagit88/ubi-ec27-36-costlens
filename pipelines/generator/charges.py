"""Provider-neutral daily charge lines. Each provider's export writer turns these into its own format.

One "charge line" = one resource, one day, one charge type, one cost.
- Every resource gets a primary "Usage" line every day (480 resources x 90 days = 43,200 lines).
- To reach exactly `rows_per_provider` (50,000) some resource-days also get a secondary line,
  e.g. data transfer or backup, like real bills that split one resource's cost into several lines
  (decisions.md D-019, option A).
"""

import random
from dataclasses import dataclass
from datetime import date, timedelta

from pipelines.generator.catalog import Resource, build_resources
from pipelines.generator.config import GeneratorConfig

# Secondary charge type per service category, and its cost as a share of the primary charge.
SECONDARY_CHARGE: dict[str, tuple[str, float]] = {
    "compute": ("DataTransfer", 0.10),
    "database": ("Backup", 0.15),
    "storage": ("Requests", 0.20),
    "serverless": ("Requests", 0.25),
    "containers": ("DataTransfer", 0.08),
    "cdn": ("DataTransfer", 0.30),
    "nosql": ("Backup", 0.12),
    "cache": ("DataTransfer", 0.05),
}

# Negotiated discount on prod compute-like services: BilledCost stays the list price,
# EffectiveCost (what it really costs after the discount) is lower.
DISCOUNTED_CATEGORIES = {"compute", "database", "containers"}
PROD_DISCOUNT = 0.10


@dataclass(frozen=True)
class ChargeLine:
    line_id: str
    resource: Resource
    day: date
    charge_type: str        # "Usage" or a secondary type such as "DataTransfer"
    billed_cost: float      # list price for the day (FOCUS BilledCost)
    effective_cost: float   # after discounts (FOCUS EffectiveCost)
    usage_quantity: float
    usage_unit: str


def _seasonality(resource: Resource, day: date, day_index: int, total_days: int) -> float:
    """Normal shape of spend: quieter weekends (much quieter outside prod) and slow growth over time."""
    weekend = day.weekday() >= 5
    if weekend:
        factor = 0.85 if resource.environment == "prod" else 0.5
    else:
        factor = 1.0
    growth = 1.0 + 0.05 * (day_index / max(total_days - 1, 1))   # +5% across the period
    return factor * growth


def _usage(resource: Resource, charge_type: str, cost: float) -> tuple[float, str]:
    """A plausible usage quantity for the line, so the bill isn't only money."""
    if charge_type == "Usage" and resource.size:
        return 24.0, "Hours"
    if charge_type == "DataTransfer":
        return round(cost / 0.09, 3), "GB"          # ~$0.09 per GB, illustrative
    if charge_type == "Backup" or resource.service.category == "storage":
        return round(cost / 0.023, 3), "GB-Month"
    return round(cost / 0.0000002, 0), "Requests"


def build_charge_lines(provider_key: str, cfg: GeneratorConfig) -> list[ChargeLine]:
    """All charge lines for one provider, exactly cfg.rows_per_provider of them. Same cfg -> same lines."""
    resources = build_resources(provider_key, cfg.seed)
    days = [cfg.start_date + timedelta(days=i) for i in range(cfg.days)]
    primary_count = len(resources) * len(days)
    extra_count = cfg.rows_per_provider - primary_count
    if extra_count < 0:
        raise ValueError(
            f"rows_per_provider={cfg.rows_per_provider} is below the {primary_count} primary lines "
            f"({len(resources)} resources x {len(days)} days)"
        )

    rng = random.Random(f"{cfg.seed}-{provider_key}-charges")

    # Pick which resource-days get a secondary line, without repeats.
    all_slots = [(r_i, d_i) for r_i in range(len(resources)) for d_i in range(len(days))]
    extra_slots = set(rng.sample(all_slots, extra_count))

    lines: list[ChargeLine] = []
    for r_i, resource in enumerate(resources):
        for d_i, day in enumerate(days):
            noise = rng.lognormvariate(0, 0.08)   # day-to-day wobble, always positive
            primary = resource.base_daily_cost * _seasonality(resource, day, d_i, len(days)) * noise
            charges = [("Usage", primary)]
            if (r_i, d_i) in extra_slots:
                charge_type, share = SECONDARY_CHARGE[resource.service.category]
                charges.append((charge_type, primary * share))

            for charge_type, cost in charges:
                billed = round(cost, 6)
                discount = (
                    PROD_DISCOUNT
                    if resource.environment == "prod" and resource.service.category in DISCOUNTED_CATEGORIES
                    else 0.0
                )
                quantity, unit = _usage(resource, charge_type, billed)
                lines.append(
                    ChargeLine(
                        line_id=f"{provider_key}-{len(lines) + 1:07d}",
                        resource=resource,
                        day=day,
                        charge_type=charge_type,
                        billed_cost=billed,
                        effective_cost=round(billed * (1 - discount), 6),
                        usage_quantity=quantity,
                        usage_unit=unit,
                    )
                )
    return lines
