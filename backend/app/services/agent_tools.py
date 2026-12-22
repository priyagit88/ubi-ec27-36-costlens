"""Database and retrieval reads behind the Optimisation Agent's tools, for one anomaly (ai/agent.py)."""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ai.llm import OllamaClient
from app.models import BillingFocus, CostAnomaly, ResourceUsage
from app.services import policy

WINDOW_DAYS = 14
TOP_RESOURCES = 3
POLICY_HITS = 2
# Metadata filter for the agent's policy search: the documents about acting on one anomaly. Budgets and
# tagging are team-level rules, never the reason to stop or resize a single resource.
ANOMALY_POLICIES = ["anomaly-response", "idle-resources", "rightsizing", "approvals"]


def cost_drivers(db: Session, anomaly: CostAnomaly) -> list[dict]:
    """Resources of the anomaly's series, largest increase over their own normal daily cost first."""
    day = func.date(func.timezone("UTC", BillingFocus.charge_period_start)).label("day")
    rows = db.execute(
        select(BillingFocus.resource_id, day, func.sum(BillingFocus.billed_cost))
        .where(BillingFocus.provider == anomaly.provider, BillingFocus.x_team == anomaly.team,
               BillingFocus.x_environment == anomaly.environment,
               BillingFocus.service_name == anomaly.service_name,
               BillingFocus.resource_id.is_not(None),
               day.between(anomaly.usage_date - timedelta(days=WINDOW_DAYS), anomaly.usage_date))
        .group_by(BillingFocus.resource_id, day)
    )
    spike: dict[str, float] = {}
    before: dict[str, list[float]] = {}
    for resource_id, usage_day, cost in rows:
        if usage_day == anomaly.usage_date:
            spike[resource_id] = float(cost)
        else:
            before.setdefault(resource_id, []).append(float(cost))
    drivers = []
    for resource_id, cost in spike.items():
        days = sorted(before.get(resource_id, []))
        normal = days[len(days) // 2] if days else 0.0       # median: earlier spikes don't move it
        drivers.append({"resource_id": resource_id, "normal_daily_cost": round(normal, 4),
                        "spike_day_cost": round(cost, 4), "increase": round(cost - normal, 4)})
    return sorted(drivers, key=lambda d: (-d["increase"], d["resource_id"]))[:TOP_RESOURCES]


def resource_usage(db: Session, anomaly: CostAnomaly, resource_id: str | None) -> dict:
    """Average utilisation over the 14 days up to the anomaly. Some services have no metrics."""
    window = [ResourceUsage.provider == anomaly.provider, ResourceUsage.resource_id == resource_id,
              ResourceUsage.usage_date.between(anomaly.usage_date - timedelta(days=WINDOW_DAYS - 1),
                                               anomaly.usage_date)]
    cpu, peak, memory, days = db.execute(select(
        func.avg(ResourceUsage.cpu_avg_pct), func.max(ResourceUsage.cpu_p95_pct),
        func.avg(ResourceUsage.memory_avg_pct), func.count()).where(*window)).one()
    if not days:
        return {"resource_id": resource_id, "available": False}
    size = db.scalar(select(ResourceUsage.size).where(*window)
                     .order_by(ResourceUsage.usage_date.desc()).limit(1))
    return {"resource_id": resource_id, "available": True, "size": size, "days": days,
            "cpu_avg_pct": round(float(cpu), 1), "cpu_p95_max_pct": round(float(peak), 1),
            "memory_avg_pct": round(float(memory), 1)}


def default_policy_query(anomaly: CostAnomaly) -> str:
    return (f"Cost anomaly of {anomaly.severity} severity on {anomaly.service_name}: "
            "idle or oversized resource, response time and approval")


def policy_sections(db: Session, llm: OllamaClient, anomaly: CostAnomaly,
                    query: str | None = None) -> list[dict]:
    """The search_policy tool: top sections for the query, only from the anomaly-related policies."""
    hits = policy.search(db, llm, query or default_policy_query(anomaly), POLICY_HITS, only=ANOMALY_POLICIES)
    return [{"doc_id": h.doc_id, "title": h.doc_title, "section": h.section, "text": h.content} for h in hits]
