import pytest
from fakes import FakeLLM, calls, says

from ai.agent import TOOLS, run_agent
from ai.recommend import SIZE_LADDERS, propose, smaller_size
from pipelines.generator.catalog import AWS_SIZES, AZURE_SIZES


def tools(log: list[str]):
    return {name: (lambda n=name: log.append(n) or {"tool": n}) for name in TOOLS}


def called(state):
    return [(t["tool"], t["called_by"]) for t in state["trace"]]


def test_tools_the_model_skips_are_run_by_the_agent():
    llm = FakeLLM([calls("get_resource_usage", "delete_everything"), says("done"), says(" Because. ")])
    log: list[str] = []
    state = run_agent(llm, {"team": "payments"}, tools(log), {"action": "stop"})
    assert called(state) == [("get_resource_usage", "model"), ("get_cost_drivers", "agent"),
                             ("search_policy", "agent")]
    assert state["explanation"] == "Because."
    assert '"action": "stop"' in llm.requests[-1]["messages"][-1]["content"]


def test_each_tool_runs_once_when_the_model_calls_them_all():
    llm = FakeLLM([calls(*TOOLS, "get_cost_drivers"), says("why")])
    log: list[str] = []
    state = run_agent(llm, {}, tools(log), {})
    assert sorted(log) == sorted(TOOLS) and {t["called_by"] for t in state["trace"]} == {"model"}
    assert len(llm.requests) == 2          # nothing left to gather, so no third model call for tools


def test_a_model_that_repeats_one_tool_is_stopped():
    llm = FakeLLM([calls("search_policy")] * 3 + [says("why")])
    state = run_agent(llm, {}, tools([]), {})
    assert state["turns"] == 3 and len(state["trace"]) == 3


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
