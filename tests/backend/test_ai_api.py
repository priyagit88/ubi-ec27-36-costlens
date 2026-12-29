"""Policy assistant, recommendations and approval on a real PostgreSQL, with a fake model."""

import os
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_anomalies_api import ANOMALIES, SPIKE_DAY, START

from ai.llm import ChatReply, LLMError
from ai.policy import load_chunks
from app.auth import create_access_token
from app.core.llm import get_llm
from app.db import get_db
from app.main import app
from app.models import BillingFocus, CostAnomaly, PolicyChunk, Recommendation, ResourceUsage, User
from app.seed import seed
from app.services import agent_tools, policy
from tests.ai.fakes import FakeLLM, check_reply, json_reply

TEST_URL = os.getenv("TEST_DATABASE_URL")
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"
pytestmark = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL not set (throw-away Postgres)")

BUSY, IDLE = "res-payments-busy", "res-payments-spiky"
# Worded like the policy section: the fake embeddings only compare words.
TAGS_QUESTION = ("Mandatory tags: every cloud resource must carry three tags: team, environment "
                 "and cost-center")


class Model(FakeLLM):
    """Calls no tools (so the agent runs them), explains, and answers questions from the first source."""

    down = False

    def chat(self, messages, tools=None, temperature=0.0, format=None, think=None):
        if self.down:
            raise LLMError("down")
        if format:
            return check_reply() if "answers" in format["properties"] else json_reply()
        return ChatReply(content="The resource is idle.")


def focus_row(line, resource, day, cost):
    return {
        "line_item_id": f"line-{line}", "provider": "aws", "provider_name": "AWS", "billing_account_id": "1",
        "sub_account_id": "1", "charge_period_start": f"{day}T00:00:00Z",
        "charge_period_end": f"{day}T23:00:00Z",
        "charge_category": "Usage", "service_name": "Amazon EC2", "service_category": "Compute",
        "resource_id": resource, "billed_cost": Decimal(cost), "effective_cost": Decimal(cost),
        "billing_currency": "USD", "x_team": "payments", "x_environment": "prod", "x_cost_center": "CC-1001",
        "x_source_file": "test.csv", "period": "test",
    }


@pytest.fixture
def env():
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", TEST_URL)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine = create_engine(TEST_URL)
    days = [START + timedelta(days=i) for i in range(21)]
    with Session(engine) as session:
        seed(session, "pw")
        session.execute(CostAnomaly.__table__.insert(), ANOMALIES)
        session.execute(BillingFocus.__table__.insert(), [
            focus_row(f"{r}-{d}", r, d, 40 if r == IDLE and d == SPIKE_DAY else 10)
            for r in (BUSY, IDLE) for d in days])
        session.execute(ResourceUsage.__table__.insert(), [
            {"provider": "aws", "resource_id": IDLE, "usage_date": d, "size": "m5.large", "cpu_avg_pct": 2.0,
             "cpu_p95_pct": 4.0, "memory_avg_pct": 9.0, "hours_running": 24.0, "period": "test"}
            for d in days])
        session.commit()
        users = {u.email.split("@")[0]: u for u in session.scalars(select(User))}

    def test_db():
        with Session(engine) as session:
            yield session

    model = Model()
    app.dependency_overrides[get_db] = test_db
    app.dependency_overrides[get_llm] = lambda: model
    client = TestClient(app)

    def call(who, method, path, **kwargs):
        headers = {"Authorization": f"Bearer {create_access_token(users[who])}"}
        return client.request(method, path, headers=headers, **kwargs)

    yield call, model, engine
    app.dependency_overrides.clear()
    engine.dispose()
    command.downgrade(cfg, "base")


DRAFT = "/recommendations/anom-payments1/draft"


def audit_actions(call):
    return [e["action"] for e in reversed(call("finops", "GET", "/audit").json()["items"])]


def test_assistant_answers_with_a_citation_and_indexes_once(env):
    call, model, engine = env
    for _ in range(2):
        body = call("viewer.checkout", "POST", "/chat",
                    json={"question": TAGS_QUESTION}).json()
    assert body["answered"] and body["citations"][0]["doc_id"] == "tagging"
    assert body["citations"][0]["text"]
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(PolicyChunk)) == len(load_chunks())
    assert len([t for t in model.embedded if t.startswith("search_document")]) == len(load_chunks())


def test_the_search_can_be_limited_to_one_policy_document(env):
    call, model, engine = env
    topics = call("viewer.checkout", "GET", "/chat/topics").json()
    assert {"id": "budgets", "title": "Budget and Forecast Policy"} in topics
    assert len(topics) == len({c.doc_id for c in load_chunks()})

    with Session(engine) as session:
        everywhere = policy.search(session, model, TAGS_QUESTION)
        only_budgets = policy.search(session, model, TAGS_QUESTION, only=["budgets"])
    assert everywhere[0].doc_id == "tagging"
    assert only_budgets and {h.doc_id for h in only_budgets} == {"budgets"}

    body = call("finops", "POST", "/chat",
                json={"question": TAGS_QUESTION, "topic": "tagging"}).json()
    assert body["answered"] and {c["doc_id"] for c in body["citations"]} == {"tagging"}
    unknown = call("finops", "POST", "/chat", json={"question": TAGS_QUESTION, "topic": "holidays"})
    assert unknown.status_code == 422 and "holidays" in unknown.json()["detail"]


def test_the_agent_searches_only_the_policies_about_acting_on_an_anomaly(env):
    _, model, engine = env
    with Session(engine) as session:
        anomaly = session.scalar(select(CostAnomaly).where(CostAnomaly.anomaly_id == "anom-payments1"))
        sections = agent_tools.policy_sections(session, model, anomaly)
    assert sections and {s["doc_id"] for s in sections} <= set(agent_tools.ANOMALY_POLICIES)


def test_assistant_needs_login_and_reports_a_missing_model(env):
    call, model, _ = env
    assert TestClient(app).post("/chat", json={"question": "hello there"}).status_code == 401
    model.down = True
    question = {"question": TAGS_QUESTION}
    assert call("finops", "POST", "/chat", json=question).status_code == 503
    assert call("finops", "POST", DRAFT).status_code == 503


def test_agent_drafts_from_the_evidence(env):
    call, _, _ = env
    body = call("finops", "POST", DRAFT).json()
    assert body["resource_id"] == IDLE and body["action"] == "stop" and body["status"] == "pending"
    assert body["estimated_savings"] == 300.0
    assert {t["called_by"] for t in body["evidence"]["tool_calls"]} == {"agent"}
    assert body["evidence"]["policies"] and not body["can_decide"]
    assert call("finops", "POST", DRAFT).json()["id"] == body["id"]     # the open one is returned
    assert audit_actions(call) == ["recommendation.created"]


def test_each_run_stores_a_full_tool_trace_for_audit(env):
    """AC-13 / 6.6: tool calls with inputs, outputs and status, every step, the limits and the outcome."""
    call, _, _ = env
    evidence = call("finops", "POST", DRAFT).json()["evidence"]
    calls = evidence["tool_calls"]
    assert [c["tool"] for c in calls] == ["get_anomaly", "get_resource_usage", "search_policy",
                                          "estimate_savings"]
    assert calls[0]["input"] == {"id": "anom-payments1"} and calls[0]["output"]["cost_drivers"]
    assert calls[1]["input"] == {"resource": IDLE} and calls[1]["output"]["cpu_avg_pct"] is not None
    assert calls[3]["input"] == {"action": "stop"} and calls[3]["output"]["justified"] is True
    assert all(c["status"] == "ok" and isinstance(c["ms"], int) for c in calls)
    assert [s["kind"] for s in evidence["steps"]][:2] == ["model", "stop"]
    assert evidence["stopped_by"] == "model_done" and evidence["model_turns"] == 1
    assert evidence["limits"] == {"max_model_turns": 5, "max_tool_calls": 8, "timeout_seconds": 150.0}
    assert evidence["policies"] and all(p["doc_id"] for p in evidence["policies"])


def test_who_may_draft_and_see(env):
    call, _, _ = env
    assert call("viewer.checkout", "POST", DRAFT).status_code == 404            # another team's
    assert call("viewer.checkout", "POST", "/recommendations/anom-checkout1/draft").status_code == 403
    call("finops", "POST", DRAFT)
    assert call("lead.checkout", "GET", "/recommendations").json()["total"] == 0
    assert call("lead.payments", "GET", "/recommendations?status=pending").json()["total"] == 1


def test_nothing_runs_without_the_team_leads_approval(env):
    call, _, _ = env
    rec = call("finops", "POST", DRAFT).json()["id"]
    run = f"/recommendations/{rec}/execute"
    approve, reject = f"/recommendations/{rec}/approve", f"/recommendations/{rec}/reject"
    for who in ("finops", "admin", "lead.payments"):
        response = call(who, "POST", run)
        assert response.status_code == 409 and "approval is required" in response.json()["detail"]
    for who in ("finops", "admin"):                          # not the approver role -> 403 (AC-07)
        assert call(who, "POST", approve).status_code == 403
        assert call(who, "POST", reject).status_code == 403
    assert call("lead.checkout", "POST", approve).status_code == 404
    assert audit_actions(call) == ["recommendation.created"]

    approved = call("lead.payments", "POST", approve, json={"note": "ok"}).json()
    assert approved["status"] == "approved" and approved["decided_by"] == "Pat Lead"
    assert approved["decision_note"] == "ok"
    assert call("lead.payments", "POST", reject).status_code == 409
    assert call("lead.checkout", "POST", run).status_code == 404
    assert call("finops", "POST", run).json()["status"] == "executed"
    assert call("finops", "POST", run).status_code == 409
    assert audit_actions(call) == ["recommendation.created", "recommendation.approved",
                                   "recommendation.executed"]


def test_a_rejected_recommendation_cannot_run_and_can_be_redrafted(env):
    call, _, _ = env
    rec = call("lead.payments", "POST", DRAFT).json()["id"]
    body = {"note": "planned load test"}
    rejected = call("lead.payments", "POST", f"/recommendations/{rec}/reject", json=body).json()
    assert rejected["status"] == "rejected" and rejected["decision_note"] == "planned load test"
    assert call("lead.payments", "POST", f"/recommendations/{rec}/execute").status_code == 409
    assert call("lead.payments", "POST", DRAFT).json()["id"] != rec


def test_savings_are_tracked_by_status_and_team(env):
    call, _, engine = env
    empty = call("finops", "GET", "/recommendations/savings").json()
    assert empty["realised"] == {"count": 0, "monthly": 0.0, "one_off": 0.0} and empty["by_team"] == []

    rec = call("finops", "POST", DRAFT).json()                       # idle resource -> stop, per month
    assert rec["savings_period"] == "month"
    monthly = rec["estimated_savings"]
    pending = call("finops", "GET", "/recommendations/savings").json()
    assert pending["pending"] == {"count": 1, "monthly": monthly, "one_off": 0.0}

    with Session(engine) as session:                                 # two more, written directly
        lead = session.scalar(select(User).where(User.email.like("lead.payments%")))
        base = {"team": "payments", "provider": "aws", "service_name": "Amazon S3", "action": "investigate",
                "estimated_savings": Decimal("12.50"), "savings_period": "one-off", "savings_basis": "spike",
                "explanation": "x", "evidence": {}, "created_by": lead.id}
        session.add_all([
            Recommendation(anomaly_id="anom-old-1", status="rejected", decided_by=lead.id, **base),
            Recommendation(anomaly_id="anom-old-2", status="executed", decided_by=lead.id, **base),
        ])
        session.commit()

    call("lead.payments", "POST", f"/recommendations/{rec['id']}/approve")
    body = call("finops", "GET", "/recommendations/savings").json()
    assert body["pending"]["count"] == 0
    assert body["approved"] == {"count": 1, "monthly": monthly, "one_off": 0.0}
    assert body["realised"] == {"count": 1, "monthly": 0.0, "one_off": 12.5}   # the rejected one: left out

    call("lead.payments", "POST", f"/recommendations/{rec['id']}/execute")
    body = call("lead.payments", "GET", "/recommendations/savings").json()
    assert body["realised"] == {"count": 2, "monthly": monthly, "one_off": 12.5}
    assert [t["team"] for t in body["by_team"]] == ["payments"]
    assert call("lead.checkout", "GET", "/recommendations/savings").json()["realised"]["count"] == 0
    assert TestClient(app).get("/recommendations/savings").status_code == 401


def test_the_database_refuses_an_executed_row_nobody_approved(env):
    call, _, engine = env
    call("finops", "POST", DRAFT)
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(text("UPDATE recommendations SET status = 'executed'"))
