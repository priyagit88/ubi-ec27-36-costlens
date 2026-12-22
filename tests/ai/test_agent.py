# ruff: noqa: E501
import pytest
from fakes import FakeLLM, says

from ai.agent import TOOLS, ToolError, latest_output, ok_calls, run_agent, tool_specs
from ai.llm import ChatReply
from ai.recommend import SIZE_LADDERS, estimate, propose, smaller_size
from pipelines.generator.catalog import AWS_SIZES, AZURE_SIZES

ANOMALY = "anom-1"


def asks(*calls: tuple[str, dict]) -> ChatReply:
    """A model turn that calls tools with arguments."""
    return ChatReply(content="", tool_calls=[{"name": n, "arguments": a} for n, a in calls])


class Harness:
    """Tools bound to one anomaly, like app.services.recommendations.draft builds them."""

    def __init__(self, fail_policy: bool = False):
        self.ran: list[tuple[str, dict]] = []
        self.fail_policy = fail_policy

    def tools(self):
        def get_anomaly(args):
            self.ran.append(("get_anomaly", args))
            if args.get("id") != ANOMALY:
                raise ToolError(f"this run investigates anomaly {ANOMALY} only")
            return {"anomaly_id": ANOMALY, "cost_drivers": [{"resource_id": "i-1"}]}

        def get_resource_usage(args):
            self.ran.append(("get_resource_usage", args))
            if args.get("resource") != "i-1":
                raise ToolError("not one of this anomaly's cost drivers")
            return {"resource_id": "i-1", "cpu_avg_pct": 2.0}

        def search_policy(args):
            self.ran.append(("search_policy", args))
            if self.fail_policy:
                raise RuntimeError("database is down")
            return [{"doc_id": "idle-resources", "title": "Idle", "section": "Stop", "text": "..."}]

        def estimate_savings(args):
            self.ran.append(("estimate_savings", args))
            return {"action": args["action"], "estimated_savings": 300.0}

        return {"get_anomaly": get_anomaly, "get_resource_usage": get_resource_usage,
                "search_policy": search_policy, "estimate_savings": estimate_savings}

    @staticmethod
    def needed():
        return [
            ("get_anomaly", lambda s: None if latest_output(s, "get_anomaly") else {"id": ANOMALY}),
            ("get_resource_usage",
             lambda s: None if latest_output(s, "get_resource_usage", resource="i-1") else {"resource": "i-1"}),
            ("search_policy", lambda s: None if ok_calls(s, "search_policy") else {"query": "idle resources"}),
        ]

    def run(self, llm, **kwargs):
        return run_agent(llm, ANOMALY, self.tools(), self.needed(), lambda s: {"action": "stop"}, **kwargs)


def called(state):
    return [(t["tool"], t["called_by"], t["status"]) for t in state["trace"]]


def test_four_tools_with_arguments_are_offered():
    specs = {s["function"]["name"]: s["function"]["parameters"] for s in tool_specs()}
    assert set(specs) == {"get_anomaly", "get_resource_usage", "search_policy", "estimate_savings"} == set(TOOLS)
    assert specs["get_anomaly"]["required"] == ["id"]
    assert specs["estimate_savings"]["properties"]["action"]["enum"] == ["stop", "resize", "investigate"]


def test_the_model_investigates_with_its_own_arguments():
    llm = FakeLLM([
        asks(("get_anomaly", {"id": ANOMALY})),
        asks(("get_resource_usage", {"resource": "i-1"}), ("search_policy", {"query": "idle VM"})),
        asks(("estimate_savings", {"action": "stop"})),
        says("Idle VM: stop it."), says(" It was idle. "),
    ])
    h = Harness()
    state = h.run(llm)
    assert called(state) == [("get_anomaly", "model", "ok"), ("get_resource_usage", "model", "ok"),
                             ("search_policy", "model", "ok"), ("estimate_savings", "model", "ok")]
    assert state["trace"][2]["input"] == {"query": "idle VM"} and state["trace"][2]["output"][0]["doc_id"]
    assert state["stopped_by"] == "model_done" and state["explanation"] == "It was idle."
    assert [s["kind"] for s in state["steps"]].count("model") == 4
    assert state["steps"][-1]["kind"] == "explain"
    assert '"action": "stop"' in llm.requests[-1]["messages"][-1]["content"]
    assert llm.requests[0]["tools"] == tool_specs()


def test_tools_the_model_skips_are_run_by_the_agent():
    llm = FakeLLM([asks(("get_resource_usage", {"resource": "i-1"})), says("done"), says("Because.")])
    state = Harness().run(llm)
    assert called(state) == [("get_resource_usage", "model", "ok"), ("get_anomaly", "agent", "ok"),
                             ("search_policy", "agent", "ok"), ("estimate_savings", "agent", "ok")]
    assert state["trace"][-1]["input"] == {"action": "stop"}         # the drafted action is always estimated


def test_the_model_is_told_which_evidence_is_still_missing():
    llm = FakeLLM([asks(("get_anomaly", {"id": ANOMALY})),
                   asks(("get_resource_usage", {"resource": "i-1"}), ("search_policy", {"query": "idle"})),
                   asks(("estimate_savings", {"action": "stop"})), says("done"), says("Because.")])
    Harness().run(llm)
    second, third, fourth = (llm.requests[i]["messages"] for i in (1, 2, 3))
    assert second[-1] == {"role": "user", "content": "Evidence still missing: get_resource_usage, "
                                                     "search_policy, estimate_savings. Call those tools next."}
    assert third[-1]["content"] == "Evidence still missing: estimate_savings. Call those tools next."
    assert fourth[-1]["role"] == "tool"                               # nothing missing: no reminder


def test_refused_unknown_and_failing_tools_are_recorded_and_the_run_goes_on():
    llm = FakeLLM([
        asks(("get_anomaly", {"id": "anom-of-another-team"}), ("delete_everything", {}),
             ("get_resource_usage", "not a dict"), ("search_policy", {"query": "idle"})),
        says("done"), says("Because."),
    ])
    h = Harness(fail_policy=True)
    state = h.run(llm)
    statuses = called(state)
    assert statuses[:4] == [("get_anomaly", "model", "refused"), ("delete_everything", "model", "refused"),
                            ("get_resource_usage", "model", "refused"), ("search_policy", "model", "error")]
    assert "only" in state["trace"][0]["error"] and "unknown tool" in state["trace"][1]["error"]
    assert "database is down" in state["trace"][3]["error"]
    # the model was told about each error
    tool_messages = [m["content"] for m in llm.requests[1]["messages"] if m["role"] == "tool"]
    assert all('"error"' in m for m in tool_messages)
    # fill still gathers the evidence (policy search fails again and is reported again)
    assert ("get_anomaly", "agent", "ok") in statuses and ("search_policy", "agent", "error") in statuses
    assert state["explanation"] == "Because."


def test_a_repeated_call_is_answered_from_the_trace():
    llm = FakeLLM([asks(("get_anomaly", {"id": ANOMALY})), asks(("get_anomaly", {"id": ANOMALY})),
                   says("done"), says("x")])
    h = Harness()
    state = h.run(llm)
    assert [s for _, _, s in called(state)][:2] == ["ok", "repeat"]
    assert [n for n, _ in h.ran].count("get_anomaly") == 1


def test_the_tool_call_limit_stops_the_loop():
    many = asks(*[("search_policy", {"query": f"q{i}"}) for i in range(10)])
    state = Harness().run(FakeLLM([many, says("x")]), max_tool_calls=3)
    assert state["stopped_by"] == "step_limit"
    assert len([t for t in state["trace"] if t["called_by"] == "model"]) == 3


def test_the_turn_limit_stops_a_model_that_never_finishes():
    turns = [asks(("search_policy", {"query": f"q{i}"})) for i in range(5)]
    state = Harness().run(FakeLLM([*turns, says("x")]), max_turns=3)
    assert state["stopped_by"] == "turn_limit" and state["turns"] == 3


def test_the_time_limit_stops_the_run_and_skips_the_explanation():
    now = [0.0]

    def clock():
        now[0] += 10.0              # every look at the clock: 10 seconds later
        return now[0]

    turns = [asks(("search_policy", {"query": f"q{i}"})) for i in range(5)]
    state = Harness().run(FakeLLM(turns), timeout=35.0, clock=clock)
    assert state["stopped_by"] == "timeout"
    assert state["explanation"] == "" and state["steps"][-1].get("skipped")
    assert latest_output(state, "get_anomaly")                       # evidence still complete


def test_estimate_savings_for_each_action():
    assert estimate("stop", 45.0, 10.0, "m5.large", 3.0) | {} == {
        "action": "stop", "justified": True, "estimated_savings": 300.0, "savings_period": "month",
        "reason": estimate("stop", 45.0, 10.0, "m5.large", 3.0)["reason"]}
    assert estimate("stop", 45.0, 10.0, "m5.large", 40.0)["justified"] is False
    resize = estimate("resize", 45.0, 10.0, "m5.2xlarge", 12.0)
    assert resize["justified"] and resize["target_size"] == "m5.xlarge" and resize["estimated_savings"] == 150.0
    assert estimate("resize", 45.0, 10.0, "t3.medium", 12.0)["justified"] is False
    assert estimate("investigate", 45.0, 10.0, None, None)["estimated_savings"] == 45.0
    with pytest.raises(ValueError):
        estimate("delete", 1, 1, None, None)


@pytest.mark.parametrize(("cpu", "size", "action", "target", "savings"), [
    (3.0, "m5.large", "stop", None, 300.0),
    (12.0, "m5.2xlarge", "resize", "m5.xlarge", 150.0),
    (12.0, "t3.medium", "investigate", None, 45.0),     # already the smallest size
    (55.0, "m5.large", "investigate", None, 45.0),
    (None, None, "investigate", None, 45.0),            # a service without metrics
])
def test_the_action_and_savings_follow_the_usage(cpu, size, action, target, savings):
    proposal = propose(cost_delta=45.0, baseline_daily_cost=10.0, size=size, cpu_avg_pct=cpu)
    assert (proposal.action, proposal.target_size) == (action, target)
    assert proposal.estimated_savings == pytest.approx(savings)
    assert proposal.savings_basis
    assert proposal.savings_period == ("one-off" if action == "investigate" else "month")


def test_size_ladders_match_the_generator():
    assert SIZE_LADDERS == (AWS_SIZES, AZURE_SIZES)
    assert smaller_size("unknown") is None
