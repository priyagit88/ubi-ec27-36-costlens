"""The Optimisation Agent (assignment 6.6): a LangGraph loop in which the model investigates one anomaly
with four tools, then the rules decide the action and the model explains it.

    model -> tools -> model -> ... -> fill -> decide -> explain

Tools (the model picks them and their arguments):
    get_anomaly(id)               the anomaly and the resources that drove the spike   (database)
    get_resource_usage(resource)  CPU and memory of one resource over 14 days          (database)
    search_policy(query)          the policy sections that apply                       (retrieval)
    estimate_savings(action)      what stop / resize / investigate would save          (rules)

Safety and limits:
- every tool is bound to the one anomaly being investigated: another id or a resource outside the spike is
  refused, so the model can't read another team's data;
- at most MAX_MODEL_TURNS model turns and MAX_TOOL_CALLS tool calls, and the whole run stops at the
  time limit; a run that hits a limit still finishes with the evidence gathered so far;
- a tool error (bad arguments, unknown tool, database error) is caught, recorded and shown to the model;
- a small model sometimes skips a tool, so `fill` runs any missing required call (called_by "agent");
- the action and the money come from ai/recommend.py, never from the model; the agent only drafts.

Every step is recorded (`steps`), and every tool call with its input, output, status and duration
(`trace`), so a run can be audited and shown in the app.
"""

# 3. agent.py: investigates one cost spike
# The AI collects evidence using 4 tools. Then fixed rules choose the action and the money, and the AI
#   only explains the result.

# check → model → tools → check → ...  → fill → decide → explain
# ToolError and AgentState (classes). ToolError means a tool refused a request. AgentState is the agent's
#   notebook: messages, tool calls, steps, turns, the proposal and the explanation.

# Small helper functions
# tool_specs. Describes the 4 tools in the format Ollama expects. It takes no parameters and returns a
#   list of tool descriptions.

# ok_calls. Finds the successful calls of one tool. It takes state (the notebook) and tool (its name) and
#   returns a list of those calls.

# latest_output. Finds the newest successful result of one tool. It takes state, tool and match (optional
#   conditions, such as action="stop"). It returns that result, or None if there isn't one.

# _stored. Shortens a very long result before saving it in the record. It takes output and returns the
#   same data, or a preview of the first 4,000 characters.

# The main function
# run_agent. Runs the whole investigation. It returns the completed notebook (AgentState). Its parameters
#   are:

#   Parameter       Meaning
#   llm             The client that talks to the AI
#   anomaly_id      Which cost spike to investigate
#   tools           The real functions behind the 4 tools
#   needed          Evidence that must be collected
#   decide          The function with the fixed rules
#   timeout         Time limit, 150 seconds
#   max_tool_calls  At most 8 tool calls by the AI
#   max_turns       At most 5 AI turns
#   clock           Measures time; tests can use a fake one
# Functions inside run_agent
# Most of these take state, the notebook, and return the updated notebook. Only the ones that differ are
#   described.

# out_of_time. Checks whether the time limit has passed. It takes no parameters and returns True or
#   False.

# call_tool. Runs one tool and records the input, result and time. If a tool fails, it records the error
#   and continues. It takes state, name (the tool), args (its input) and caller (model or agent). It
#   returns the tool's result or an error message.

# stop. Writes down why the investigation part ended. It takes state and reason, such as timeout, and
#   returns nothing. It is different from stop in llm.py, which cancels an AI call.

# check. Runs before every AI turn and checks the time and turn limits.

# model. Asks the AI what to do next and saves its reply.

# model_then. Runs model. If the AI asks for no tools, it marks the AI's part as finished.

# run_tools. Runs the tools the AI asked for, up to the limit, and reminds the AI of any missing
#   evidence.

# fill. Collects required evidence that the AI skipped. This matters because a small AI model sometimes
#   forgets a step.

# decide_node. Uses the fixed rules to choose the action, and makes sure its saving has been calculated.

# explain. Asks the AI to explain the decision in two or three sentences. If time has run out, it skips
#   this.

import json
import time
from collections.abc import Callable
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ai.llm import OllamaClient

MAX_MODEL_TURNS = 5
MAX_TOOL_CALLS = 8
TIMEOUT_SECONDS = 150.0
MAX_OUTPUT_CHARS = 4000          # longest tool output stored in the trace (the model sees all of it)

TOOLS: dict[str, dict] = {
    "get_anomaly": {
        "description": "The cost anomaly: team, service, actual and expected cost, and the resources whose "
                       "cost rose the most that day.",
        "parameters": {"id": {"type": "string", "description": "the anomaly id, e.g. anom-1a2b3c4d5e6f"}},
    },
    "get_resource_usage": {
        "description": "Average CPU and memory use of one resource over the 14 days up to the anomaly.",
        "parameters": {"resource": {"type": "string", "description": "a resource_id from get_anomaly"}},
    },
    "search_policy": {
        "description": "Search the company FinOps policies. Returns the sections that match the query.",
        "parameters": {"query": {"type": "string", "description": "what to look for, in plain words"}},
    },
    "estimate_savings": {
        "description": "Estimated saving of an action for this anomaly, and whether the usage justifies it.",
        "parameters": {"action": {"type": "string", "enum": ["stop", "resize", "investigate"],
                                  "description": "stop, resize or investigate"}},
    },
}

SYSTEM = (
    "You are a FinOps analyst investigating one cloud cost anomaly. Gather evidence with the tools:\n"
    "1. get_anomaly with the anomaly id,\n"
    "2. get_resource_usage for the resource with the largest increase,\n"
    "3. search_policy for the rule that applies (idle, oversized, or unexplained spike),\n"
    "4. estimate_savings for the action you think fits.\n"
    "When you have the evidence, answer in one sentence without calling a tool."
)

EXPLAIN = (
    "Explain to a team lead, in two or three plain sentences, what happened and why the proposed action "
    "fits. Use only the facts below. Copy numbers exactly and do not calculate new ones. Only call a saving "
    "monthly if its savings_period is month."
)


class ToolError(Exception):
    """A tool refused its input (wrong anomaly, unknown resource, bad action). Shown to the model."""


Tool = Callable[[dict], Any]
Needed = Callable[["AgentState"], dict | None]   # args for a call still needed, or None


class AgentState(TypedDict):
    messages: list[dict]
    pending: list[dict]           # tool calls the model just asked for
    trace: list[dict]             # one entry per tool call: tool, called_by, input, output, status, ms
    steps: list[dict]             # everything that happened, in order (model turns, tools, limits)
    turns: int
    stopped_by: str               # model_done | step_limit | turn_limit | timeout
    proposal: dict
    explanation: str


def tool_specs() -> list[dict]:
    """OpenAI-style function schemas, as Ollama expects them."""
    return [{"type": "function", "function": {
        "name": name, "description": spec["description"],
        "parameters": {"type": "object", "properties": spec["parameters"],
                       "required": list(spec["parameters"])}}}
        for name, spec in TOOLS.items()]


def ok_calls(state: AgentState, tool: str) -> list[dict]:
    return [t for t in state["trace"] if t["tool"] == tool and t["status"] == "ok"]


def latest_output(state: AgentState, tool: str, **match: Any) -> Any:
    """Output of the latest successful call of `tool` whose input matches `match`, or None."""
    for entry in reversed(ok_calls(state, tool)):
        if all(entry["input"].get(k) == v for k, v in match.items()):
            return entry["output"]
    return None


def _stored(output: Any) -> Any:
    """The output as kept in the trace: JSON-safe, and cut if very long (the audit needs the gist)."""
    text = json.dumps(output, default=str)
    if len(text) <= MAX_OUTPUT_CHARS:
        return json.loads(text)
    return {"truncated": True, "preview": text[:MAX_OUTPUT_CHARS]}


def run_agent(
    llm: OllamaClient,
    anomaly_id: str,
    tools: dict[str, Tool],
    needed: list[tuple[str, Needed]],
    decide: Callable[[AgentState], dict],
    timeout: float = TIMEOUT_SECONDS,
    max_tool_calls: int = MAX_TOOL_CALLS,
    max_turns: int = MAX_MODEL_TURNS,
    clock: Callable[[], float] = time.monotonic,
) -> AgentState:
    """Investigate one anomaly.

    `tools`   name -> function(args), already bound to the anomaly (raise ToolError to refuse an input);
    `needed`  (tool, function(state) -> args or None): calls the evidence must contain, run by `fill`
              when the model skipped them;
    `decide`  function(state) -> proposal dict (the rules); the explanation must match it.
    """
    deadline = clock() + timeout

    def out_of_time() -> bool:
        return clock() >= deadline

    def call_tool(state: AgentState, name: str, args: Any, caller: str) -> Any:
        """Run one tool, record it, and return what the model is told."""
        entry = {"step": len(state["steps"]) + 1, "tool": name, "called_by": caller,
                 "input": args if isinstance(args, dict) else {"raw": args}, "output": None,
                 "status": "ok", "error": None, "ms": 0}
        started = clock()
        repeat = next((t for t in state["trace"] if t["tool"] == name and t["input"] == entry["input"]
                       and t["status"] == "ok"), None)
        try:
            if name not in tools:
                raise ToolError(f"unknown tool {name!r}; use one of {', '.join(tools)}")
            if not isinstance(args, dict):
                raise ToolError("arguments must be a JSON object")
            if repeat is not None:                  # same call again: answer from the trace, don't rerun
                result, entry["status"] = repeat["output"], "repeat"
            else:
                result = tools[name](args)
                entry["output"] = _stored(result)
        except ToolError as exc:
            result, entry["status"], entry["error"] = {"error": str(exc)}, "refused", str(exc)
        except Exception as exc:                    # a database or retrieval failure: report, carry on
            message = f"{type(exc).__name__}: {exc}"[:300]
            result, entry["status"], entry["error"] = {"error": message}, "error", message
        entry["ms"] = round((clock() - started) * 1000)
        state["trace"].append(entry)
        state["steps"].append({"kind": "tool", **{k: entry[k] for k in
                                                  ("step", "tool", "called_by", "input", "status", "error",
                                                   "ms")}})
        state["messages"].append({"role": "tool", "tool_name": name,
                                  "content": json.dumps(result, default=str)})
        return result

    def stop(state: AgentState, reason: str) -> None:
        state["stopped_by"] = reason
        state["steps"].append({"kind": "stop", "step": len(state["steps"]) + 1, "reason": reason})

    def model(state: AgentState) -> AgentState:
        started = clock()
        reply = llm.chat(state["messages"], tools=tool_specs())
        state["turns"] += 1
        state["messages"].append({"role": "assistant", "content": reply.content,
                                  "tool_calls": [{"function": c} for c in reply.tool_calls]})
        state["pending"] = list(reply.tool_calls)
        state["steps"].append({"kind": "model", "step": len(state["steps"]) + 1, "turn": state["turns"],
                               "asked_for": [c.get("name") for c in reply.tool_calls],
                               "text": (reply.content or "").strip()[:500],
                               "ms": round((clock() - started) * 1000)})
        return state

    def run_tools(state: AgentState) -> AgentState:
        for call in state["pending"]:
            if len([t for t in state["trace"] if t["called_by"] == "model"]) >= max_tool_calls:
                stop(state, "step_limit")
                break
            call_tool(state, str(call.get("name")), call.get("arguments", {}), "model")
        state["pending"] = []
        # Small models tend to stop after the first tool: say what evidence is still missing.
        missing = [name for name in dict.fromkeys([*(n for n, _ in needed), "estimate_savings"])
                   if name in tools and not ok_calls(state, name)]
        if missing and not state["stopped_by"]:
            state["messages"].append({"role": "user", "content": "Evidence still missing: "
                                      + ", ".join(missing) + ". Call those tools next."})
        return state

    def fill(state: AgentState) -> AgentState:
        for name, wanted in needed:
            args = wanted(state)
            if args is not None:
                call_tool(state, name, args, "agent")
        return state

    def decide_node(state: AgentState) -> AgentState:
        state["proposal"] = decide(state)
        action = state["proposal"].get("action")
        if action and latest_output(state, "estimate_savings", action=action) is None:
            call_tool(state, "estimate_savings", {"action": action}, "agent")
        return state

    def explain(state: AgentState) -> AgentState:
        if out_of_time():
            state["steps"].append({"kind": "explain", "step": len(state["steps"]) + 1,
                                   "skipped": "time limit reached; the rule's basis is shown instead"})
            return state
        facts = {"anomaly": latest_output(state, "get_anomaly"),
                 "usage": [t["output"] for t in ok_calls(state, "get_resource_usage")],
                 "policies": latest_output(state, "search_policy"),
                 "proposed_action": state["proposal"]}
        started = clock()
        reply = llm.chat([{"role": "system", "content": EXPLAIN},
                          {"role": "user", "content": json.dumps(facts, default=str)}])
        state["explanation"] = reply.content.strip()
        state["steps"].append({"kind": "explain", "step": len(state["steps"]) + 1,
                               "ms": round((clock() - started) * 1000)})
        return state

    def check(state: AgentState) -> AgentState:
        """Before every model turn: stop at the time or turn limit (the step limit is set by run_tools).
        Decisions are made in nodes, because LangGraph keeps only what nodes return."""
        if not state["stopped_by"]:
            if out_of_time():
                stop(state, "timeout")
            elif state["turns"] >= max_turns:
                stop(state, "turn_limit")
        return state

    def model_then(state: AgentState) -> AgentState:
        state = model(state)
        if not state["pending"]:
            stop(state, "model_done")
        return state

    graph = StateGraph(AgentState)
    for name, node in (("check", check), ("model", model_then), ("tools", run_tools), ("fill", fill),
                       ("decide", decide_node), ("explain", explain)):
        graph.add_node(name, node)
    graph.add_edge(START, "check")
    graph.add_conditional_edges("check", lambda s: "fill" if s["stopped_by"] else "model", ["model", "fill"])
    graph.add_conditional_edges("model", lambda s: "tools" if s["pending"] else "fill", ["tools", "fill"])
    graph.add_edge("tools", "check")
    graph.add_edge("fill", "decide")
    graph.add_edge("decide", "explain")
    graph.add_edge("explain", END)

    question = f"Investigate cost anomaly {anomaly_id}."
    return graph.compile().invoke({
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}],
        "pending": [], "trace": [], "steps": [], "turns": 0, "stopped_by": "", "proposal": {},
        "explanation": "",
    }, {"recursion_limit": 4 * max_turns + 10})
