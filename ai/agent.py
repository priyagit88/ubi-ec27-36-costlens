"""The Optimisation Agent: a LangGraph loop in which the model gathers evidence with tools, then writes
a short explanation of one anomaly.

    model -> tools -> model -> ... -> fill (run any tool the model skipped) -> explain

The tools take no arguments: they are bound to one anomaly by the caller, so the model can't read another
team's data. A small model sometimes skips a tool; `fill` runs it anyway, and the trace records who called
what (the evaluation measures it). Amounts and the action come from ai/recommend.py, not from the model.
"""

import json
from collections.abc import Callable
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from ai.llm import OllamaClient

MAX_MODEL_TURNS = 3

TOOLS = {
    "get_cost_drivers": "The resources that caused the cost spike, with their normal and spike-day cost.",
    "get_resource_usage": "CPU and memory use of the main resource over the last 14 days.",
    "search_policy": "The company policy sections that apply to this kind of anomaly.",
}

SYSTEM = (
    "You are a FinOps analyst. You investigate one cloud cost anomaly.\n"
    "First gather evidence: call get_cost_drivers, get_resource_usage and search_policy."
)

EXPLAIN = (
    "Explain to a team lead, in two or three plain sentences, what happened and why the proposed action "
    "fits. Use only the facts below. Copy numbers exactly and do not calculate new ones. Only call a saving "
    "monthly if its savings_period is month."
)


class AgentState(TypedDict):
    messages: list[dict]
    pending: list[dict]          # tool calls the model just asked for
    results: dict[str, object]   # tool name -> what it returned
    trace: list[dict]            # {"tool", "called_by": "model" | "agent"}
    turns: int
    explanation: str


def _tool_specs() -> list[dict]:
    return [{"type": "function", "function": {"name": name, "description": text,
                                              "parameters": {"type": "object", "properties": {}}}}
            for name, text in TOOLS.items()]


def run_agent(llm: OllamaClient, anomaly: dict, tools: dict[str, Callable[[], object]],
              proposal: dict) -> AgentState:
    """`proposal` is the action already decided by the rules; the explanation must match it."""

    def call_tool(state: AgentState, name: str, caller: str) -> None:
        if name not in state["results"]:
            state["results"][name] = tools[name]()
            state["trace"].append({"tool": name, "called_by": caller})
        state["messages"].append({"role": "tool", "tool_name": name,
                                  "content": json.dumps(state["results"][name], default=str)})

    def model(state: AgentState) -> AgentState:
        reply = llm.chat(state["messages"], tools=_tool_specs())
        state["messages"].append({"role": "assistant", "content": reply.content,
                                  "tool_calls": [{"function": c} for c in reply.tool_calls]})
        state["pending"] = [c for c in reply.tool_calls if c["name"] in tools]   # ignore made-up names
        state["turns"] += 1
        return state

    def run_tools(state: AgentState) -> AgentState:
        for call in state["pending"]:
            call_tool(state, call["name"], "model")
        return state

    def fill(state: AgentState) -> AgentState:
        for name in TOOLS:
            if name not in state["results"]:
                call_tool(state, name, "agent")
        return state

    def explain(state: AgentState) -> AgentState:
        facts = {"anomaly": anomaly, **state["results"], "proposed_action": proposal}
        reply = llm.chat([{"role": "system", "content": EXPLAIN},
                          {"role": "user", "content": json.dumps(facts, default=str)}])
        state["explanation"] = reply.content.strip()
        return state

    def after_model(state: AgentState) -> str:
        return "tools" if state["pending"] else "fill"

    def after_tools(state: AgentState) -> str:
        done = len(state["results"]) == len(TOOLS) or state["turns"] >= MAX_MODEL_TURNS
        return "fill" if done else "model"

    graph = StateGraph(AgentState)
    for name, node in (("model", model), ("tools", run_tools), ("fill", fill), ("explain", explain)):
        graph.add_node(name, node)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", after_model, ["tools", "fill"])
    graph.add_conditional_edges("tools", after_tools, ["model", "fill"])
    graph.add_edge("fill", "explain")
    graph.add_edge("explain", END)

    question = f"Investigate this anomaly: {json.dumps(anomaly, default=str)}"
    return graph.compile().invoke({
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}],
        "pending": [], "results": {}, "trace": [], "turns": 0, "explanation": "",
    })
