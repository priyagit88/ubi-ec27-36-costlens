"""Recommendations: the agent drafts them, the owning team's lead decides, then a simulated execution.

The rules are enforced here, on the server, whatever the frontend shows:
- anyone who may review an anomaly (admin, finops, the team's lead) may ask for a draft;
- only the team lead of the owning team may approve or reject it;
- it can be executed only while approved. Execution is SIMULATED: nothing in any cloud changes.
Every step writes an audit row in the same transaction (app/services/audit.py).
"""

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from ai.agent import MAX_MODEL_TURNS, AgentState, ToolError, latest_output, ok_calls, run_agent
from ai.llm import LLMError, OllamaClient
from ai.recommend import ACTIONS, Proposal, estimate, propose
from app.auth import visible_team
from app.core.config import get_settings
from app.models import CostAnomaly, Recommendation, User
from app.schemas.common import Page
from app.schemas.recommendations import (
    RecommendationFilters,
    RecommendationOut,
    SavingsFigure,
    SavingsSummary,
    TeamSavings,
)
from app.services import agent_tools, audit
from app.services.anomalies import EDIT_ROLES
from app.services.errors import AIUnavailableError, ConflictError, NotFoundError, PermissionDeniedError
from app.services.listing import paginate

OPEN_STATUSES = ("pending", "approved")
Creator, Decider, Executor = aliased(User), aliased(User), aliased(User)


def _is_team_lead(user: User, team: str) -> bool:
    return user.role == "team_lead" and user.team_id == team


def _may_execute(user: User, team: str) -> bool:
    return user.role in ("admin", "finops") or _is_team_lead(user, team)


def _query():
    return (select(Recommendation, Creator.full_name, Decider.full_name, Executor.full_name)
            .join(Creator, Recommendation.created_by == Creator.id)
            .join(Decider, Recommendation.decided_by == Decider.id, isouter=True)
            .join(Executor, Recommendation.executed_by == Executor.id, isouter=True))


def _out(user: User, rec: Recommendation, created_by: str, decided_by: str | None,
         executed_by: str | None) -> RecommendationOut:
    fields = ("id", "anomaly_id", "team", "provider", "service_name", "resource_id", "action",
              "current_size", "target_size", "savings_period", "savings_basis", "explanation", "evidence",
              "status",
              "created_at", "decided_at", "decision_note", "executed_at")
    return RecommendationOut(
        **{c: getattr(rec, c) for c in fields},
        estimated_savings=float(rec.estimated_savings),
        created_by=created_by, decided_by=decided_by, executed_by=executed_by,
        can_decide=rec.status == "pending" and _is_team_lead(user, rec.team),
        can_execute=rec.status == "approved" and _may_execute(user, rec.team),
    )


def _load(db: Session, user: User, rec_id: int) -> RecommendationOut:
    return _out(user, *db.execute(_query().where(Recommendation.id == rec_id)).one())


# Status in the database -> name in the savings summary. Rejected recommendations save nothing.
SAVINGS_STATUS = {"executed": "realised", "approved": "approved", "pending": "pending"}


def savings(db: Session, user: User) -> SavingsSummary:
    """Totals of the estimated savings by status (and per team), for the teams this user may see."""
    query = (select(Recommendation.team, Recommendation.status, Recommendation.savings_period,
                    func.count(), func.sum(Recommendation.estimated_savings))
             .where(Recommendation.status.in_(SAVINGS_STATUS))
             .group_by(Recommendation.team, Recommendation.status, Recommendation.savings_period))
    if team := visible_team(user, None):
        query = query.where(Recommendation.team == team)

    def empty() -> dict[str, dict]:
        return {name: {"count": 0, "monthly": 0.0, "one_off": 0.0} for name in SAVINGS_STATUS.values()}

    total, teams = empty(), {}
    for team_id, status, period, count, amount in db.execute(query):
        field = "monthly" if period == "month" else "one_off"
        for figures in (total, teams.setdefault(team_id, empty())):
            figures[SAVINGS_STATUS[status]]["count"] += count
            figures[SAVINGS_STATUS[status]][field] += float(amount)

    def figure(values: dict) -> SavingsFigure:
        return SavingsFigure(count=values["count"], monthly=round(values["monthly"], 2),
                             one_off=round(values["one_off"], 2))

    return SavingsSummary(
        **{name: figure(values) for name, values in total.items()},
        by_team=[TeamSavings(team=t, **{name: figure(v) for name, v in figures.items()})
                 for t, figures in sorted(teams.items())],
    )


def list_recommendations(db: Session, user: User, filters: RecommendationFilters) -> Page[RecommendationOut]:
    conditions = []
    if team := visible_team(user, None):
        conditions.append(Recommendation.team == team)
    for name in ("status", "anomaly_id"):
        if getattr(filters, name):
            conditions.append(getattr(Recommendation, name) == getattr(filters, name))
    query = _query().where(*conditions).order_by(Recommendation.created_at.desc(), Recommendation.id.desc())
    rows, total = paginate(db, query, filters)
    return Page[RecommendationOut](items=[_out(user, *row) for row in rows], total=total,
                                   limit=filters.limit, offset=filters.offset)


def draft(db: Session, llm: OllamaClient, anomaly: CostAnomaly) -> tuple[Proposal, str, dict]:
    """Run the agent for one anomaly: (proposal, explanation, evidence). Nothing is saved, so the
    evaluation can use it too. The four tools are bound to this anomaly (ai/agent.py)."""
    cache: dict[str, object] = {}

    def drivers() -> list[dict]:
        if "drivers" not in cache:
            cache["drivers"] = agent_tools.cost_drivers(db, anomaly)
        return cache["drivers"]  # type: ignore[return-value]

    def top() -> dict | None:
        return drivers()[0] if drivers() else None

    def usage_of(resource: str | None) -> dict:
        key = f"usage:{resource}"
        if key not in cache:
            cache[key] = agent_tools.resource_usage(db, anomaly, resource)
        return cache[key]  # type: ignore[return-value]

    facts = {
        "anomaly_id": anomaly.anomaly_id,
        "team": anomaly.team, "environment": anomaly.environment, "provider": anomaly.provider,
        "service": anomaly.service_name, "date": anomaly.usage_date.isoformat(),
        "actual_cost_usd": round(float(anomaly.actual_cost), 2),
        "expected_cost_usd": round(float(anomaly.expected_cost), 2), "severity": anomaly.severity,
    }

    def get_anomaly(args: dict) -> dict:
        if str(args.get("id", "")).strip() != anomaly.anomaly_id:
            raise ToolError(f"this run investigates anomaly {anomaly.anomaly_id} only")
        return {**facts, "cost_drivers": drivers()}

    def get_resource_usage(args: dict) -> dict:
        resource = str(args.get("resource", "")).strip()
        allowed = [d["resource_id"] for d in drivers()]
        if resource not in allowed:
            raise ToolError("not one of this anomaly's cost drivers; use one of: "
                            + (", ".join(allowed) or "none (no resource ids)"))
        return usage_of(resource)

    def search_policy(args: dict) -> list[dict]:
        query = str(args.get("query", "")).strip()
        if len(query) < 3:
            raise ToolError("query must be at least 3 characters")
        return agent_tools.policy_sections(db, llm, anomaly, query[:300])

    def basis() -> tuple[float, float, str | None, float | None]:
        main = top()
        usage = usage_of(main["resource_id"]) if main else {}
        return (float(anomaly.cost_delta), main["normal_daily_cost"] if main else 0.0,
                usage.get("size"), usage.get("cpu_avg_pct"))

    def estimate_savings(args: dict) -> dict:
        action = str(args.get("action", "")).strip().lower()
        if action not in ACTIONS:
            raise ToolError(f"action must be one of {', '.join(ACTIONS)}")
        return estimate(action, *basis())

    def need_anomaly(state: AgentState) -> dict | None:
        return None if latest_output(state, "get_anomaly") else {"id": anomaly.anomaly_id}

    def need_usage(state: AgentState) -> dict | None:
        main = top()
        if not main or latest_output(state, "get_resource_usage", resource=main["resource_id"]) is not None:
            return None
        return {"resource": main["resource_id"]}

    def need_policy(state: AgentState) -> dict | None:
        query = agent_tools.default_policy_query(anomaly)
        return None if ok_calls(state, "search_policy") else {"query": query}

    settings = get_settings()
    state = run_agent(
        llm, anomaly.anomaly_id,
        tools={"get_anomaly": get_anomaly, "get_resource_usage": get_resource_usage,
               "search_policy": search_policy, "estimate_savings": estimate_savings},
        needed=[("get_anomaly", need_anomaly), ("get_resource_usage", need_usage),
                ("search_policy", need_policy)],
        decide=lambda _state: asdict(propose(*basis())),
        timeout=settings.agent_timeout_seconds, max_tool_calls=settings.agent_max_tool_calls,
    )
    proposal = Proposal(**state["proposal"])
    policies: list[dict] = []
    for call in ok_calls(state, "search_policy"):
        for p in call["output"] if isinstance(call["output"], list) else []:
            cited = {k: p[k] for k in ("doc_id", "title", "section")}
            if cited not in policies:
                policies.append(cited)
    main = top()
    evidence = {
        "anomaly": facts, "cost_drivers": drivers(),
        "usage": usage_of(main["resource_id"] if main else None),
        "tool_calls": state["trace"], "steps": state["steps"], "policies": policies,
        "stopped_by": state["stopped_by"], "model_turns": state["turns"],
        "limits": {"max_model_turns": MAX_MODEL_TURNS, "max_tool_calls": settings.agent_max_tool_calls,
                   "timeout_seconds": settings.agent_timeout_seconds},
    }
    return proposal, state["explanation"] or proposal.savings_basis, evidence


def create(db: Session, llm: OllamaClient, user: User, anomaly_id: str) -> RecommendationOut:
    """Draft a recommendation for an anomaly, or return the one that is still open."""
    anomaly = db.get(CostAnomaly, anomaly_id)
    team = visible_team(user, None)
    if anomaly is None or (team is not None and anomaly.team != team):
        raise NotFoundError("Anomaly not found")
    if user.role not in EDIT_ROLES:
        raise PermissionDeniedError("Viewers can't request recommendations")

    open_one = select(Recommendation.id).where(Recommendation.anomaly_id == anomaly_id,
                                               Recommendation.status.in_(OPEN_STATUSES))
    if existing := db.scalar(open_one):
        return _load(db, user, existing)
    try:
        proposal, explanation, evidence = draft(db, llm, anomaly)
    except LLMError as exc:
        raise AIUnavailableError("The AI model is unavailable, please try again shortly") from exc

    rec = Recommendation(
        anomaly_id=anomaly_id, team=anomaly.team, provider=anomaly.provider,
        service_name=anomaly.service_name, resource_id=evidence["usage"]["resource_id"],
        explanation=explanation, evidence=evidence, created_by=user.id, **asdict(proposal),
    )
    db.add(rec)
    try:
        db.flush()
    except IntegrityError:          # someone else drafted one while the model was working
        db.rollback()
        return _load(db, user, db.scalar(open_one))
    audit.record(db, user, audit.RECOMMENDATION_CREATED, "recommendation", str(rec.id), old_value=None,
                 new_value={"status": "pending", "action": rec.action, "anomaly_id": anomaly_id,
                            "estimated_savings": proposal.estimated_savings})
    db.commit()
    return _load(db, user, rec.id)


def _locked(db: Session, user: User, rec_id: int) -> Recommendation:
    """The row, locked until commit, so two people can't decide or execute it at the same time."""
    rec = db.get(Recommendation, rec_id, with_for_update=True, populate_existing=True)
    team = visible_team(user, None)
    if rec is None or (team is not None and rec.team != team):
        raise NotFoundError("Recommendation not found")
    return rec


def decide(db: Session, user: User, rec_id: int, decision: Literal["approved", "rejected"],
           note: str | None) -> RecommendationOut:
    rec = _locked(db, user, rec_id)
    if not _is_team_lead(user, rec.team):
        raise PermissionDeniedError("Only the team lead of the owning team can approve or reject")
    if rec.status != "pending":
        raise ConflictError(f"This recommendation is already {rec.status}")
    note = (note or "").strip() or None
    action = (audit.RECOMMENDATION_APPROVED if decision == "approved"
              else audit.RECOMMENDATION_REJECTED)
    audit.record(db, user, action, "recommendation", str(rec.id), old_value={"status": rec.status},
                 new_value={"status": decision}, note=note)
    rec.status, rec.decided_by, rec.decided_at, rec.decision_note = (
        decision, user.id, datetime.now(UTC), note)
    db.commit()
    return _load(db, user, rec.id)


def execute(db: Session, user: User, rec_id: int) -> RecommendationOut:
    """Simulated: records that the approved action was carried out. No cloud resource is touched."""
    rec = _locked(db, user, rec_id)
    if not _may_execute(user, rec.team):
        raise PermissionDeniedError("You can't execute this recommendation")
    if rec.status != "approved":
        raise ConflictError("A team lead's approval is required before any action" if rec.status == "pending"
                            else f"This recommendation is already {rec.status}")
    audit.record(db, user, audit.RECOMMENDATION_EXECUTED, "recommendation", str(rec.id),
                 old_value={"status": rec.status}, new_value={"status": "executed", "simulated": True})
    rec.status, rec.executed_by, rec.executed_at = "executed", user.id, datetime.now(UTC)
    db.commit()
    return _load(db, user, rec.id)
