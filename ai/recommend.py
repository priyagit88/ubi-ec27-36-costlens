"""The action and the money in a recommendation: plain rules over the evidence, never the language model.

A small local model can write an explanation, but it mustn't invent amounts or decide on its own to stop
something. The thresholds are the ones in the rightsizing and idle resource policies (ai/policies).
"""

from dataclasses import dataclass

IDLE_CPU_PCT = 5.0
OVERSIZED_CPU_PCT = 25.0
DAYS_PER_MONTH = 30

# Hourly price per size, smallest first: the same ladder as pipelines/generator/catalog.py (a test checks).
SIZE_LADDERS: tuple[tuple[tuple[str, float], ...], ...] = (
    (("t3.medium", 0.0416), ("m5.large", 0.096), ("m5.xlarge", 0.192), ("m5.2xlarge", 0.384)),
    (("B2s", 0.0416), ("D2s_v5", 0.096), ("D4s_v5", 0.192), ("D8s_v5", 0.384)),
)


@dataclass(frozen=True)
class Proposal:
    action: str                          # stop | resize | investigate
    current_size: str | None
    target_size: str | None
    estimated_savings: float             # USD, per the period below
    savings_period: str                  # "month" (stop, resize) or "one-off" (investigate)
    savings_basis: str                   # how the number was calculated, shown to the approver


def smaller_size(size: str | None) -> tuple[str, float] | None:
    """The next size down and its price as a share of the current one; None for the smallest or unknown."""
    for ladder in SIZE_LADDERS:
        for i, (name, price) in enumerate(ladder):
            if name == size:
                if i == 0:
                    return None
                below_name, below_price = ladder[i - 1]
                return below_name, below_price / price
    return None


ACTIONS = ("stop", "resize", "investigate")


def estimate(action: str, cost_delta: float, baseline_daily_cost: float, size: str | None,
             cpu_avg_pct: float | None) -> dict:
    """The estimate_savings tool: what one action would save, and whether the usage justifies it.
    The model can ask about any action; the rules in propose() still choose the one that is drafted."""
    if action not in ACTIONS:
        raise ValueError(f"action must be one of {', '.join(ACTIONS)}")
    month = round(baseline_daily_cost * DAYS_PER_MONTH, 2)
    cpu = "unknown (no metrics)" if cpu_avg_pct is None else f"{cpu_avg_pct:.1f}%"
    if action == "stop":
        justified = cpu_avg_pct is not None and cpu_avg_pct < IDLE_CPU_PCT
        return {"action": "stop", "justified": justified, "estimated_savings": month,
                "savings_period": "month",
                "reason": f"average CPU {cpu}; stopping needs it below {IDLE_CPU_PCT:.0f}% (idle policy)"}
    if action == "resize":
        smaller = smaller_size(size)
        if not smaller:
            return {"action": "resize", "justified": False, "estimated_savings": 0.0,
                    "savings_period": "month",
                    "reason": f"no smaller size known for {size or 'this service'}"}
        target, share = smaller
        justified = cpu_avg_pct is not None and cpu_avg_pct < OVERSIZED_CPU_PCT
        return {"action": "resize", "justified": justified, "target_size": target,
                "estimated_savings": round(month * (1 - share), 2), "savings_period": "month",
                "reason": f"average CPU {cpu}; resizing needs it below {OVERSIZED_CPU_PCT:.0f}% "
                          "(rightsizing policy)"}
    return {"action": "investigate", "justified": True, "estimated_savings": round(max(cost_delta, 0.0), 2),
            "savings_period": "one-off", "reason": "the one-day cost above expected, avoided if a repeat is "
                                                   "prevented"}


def propose(cost_delta: float, baseline_daily_cost: float, size: str | None,
            cpu_avg_pct: float | None) -> Proposal:
    """`cost_delta` is the anomaly's excess over its expected cost; `baseline_daily_cost` is the main
    resource's normal daily cost; `cpu_avg_pct` is its average over the last 14 days (None: no metrics)."""
    month = baseline_daily_cost * DAYS_PER_MONTH
    if cpu_avg_pct is not None and cpu_avg_pct < IDLE_CPU_PCT:
        return Proposal("stop", size, None, round(month, 2), "month",
                        f"Idle (average CPU {cpu_avg_pct:.1f}%): normal cost of ${baseline_daily_cost:.2f} "
                        f"a day x {DAYS_PER_MONTH} days.")
    smaller = smaller_size(size)
    if cpu_avg_pct is not None and cpu_avg_pct < OVERSIZED_CPU_PCT and smaller:
        target, share = smaller
        return Proposal("resize", size, target, round(month * (1 - share), 2), "month",
                        f"Oversized (average CPU {cpu_avg_pct:.1f}%): {size} to {target} saves "
                        f"{1 - share:.0%} of ${baseline_daily_cost:.2f} a day over {DAYS_PER_MONTH} days.")
    return Proposal("investigate", size, None, round(max(cost_delta, 0.0), 2), "one-off",
                    "No stop or resize is justified by the usage data. The figure is the one-day cost above "
                    "expected, which is avoided each time a repeat is prevented. It is not a monthly saving.")
