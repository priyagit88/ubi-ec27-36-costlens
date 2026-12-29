# ADR 0005: Rules decide the action, the agent explains it, the server enforces approval

**Status:** Accepted, December 2026 · **Requirements:** FR-M07, AC-04, AC-05, AC-13, assignment 6.6

## Context

The Optimisation Agent explains an anomaly and recommends an action with an estimated saving. Stopping or
resizing is simulated and needs the owning team lead's approval. The model must choose its tools, have a
step limit and timeout, and store a full trace. The local model is small (ADR 0002) and its arithmetic
and judgement are not reliable enough to set money amounts.

## Options

| Option | For | Against |
|---|---|---|
| A. The model decides the action and computes the saving | Most "agentic" | A 1.7B model invents or mis-states numbers; results change between runs; hard to audit |
| B. No model: fixed rules only | Deterministic | Not an agent; fails the requirement that the model chooses tools |
| C. The model chooses and calls the tools to gather evidence and writes the explanation; fixed rules in `ai/recommend.py` pick the action and the saving | Evidence-driven and auditable numbers; the model still plans the tool use | The model's freedom is limited; the explanation can still be muddled |

## Decision

Option C, built with LangGraph. The model sees four tools: `get_anomaly` (database), `get_resource_usage`
(database), `search_policy` (retrieval) and `estimate_savings`. Limits: 5 model turns, 8 tool calls,
150 seconds, 4,000 characters of tool output. If the model stops without calling a tool, the agent runs
it, so every draft has complete evidence. Rules: average CPU below 5% means stop, below 25% means resize
one size down, otherwise investigate; savings are monthly for stop and resize (30 days) and the one-day
excess for investigate.

The agent can only create a `pending` recommendation. The server enforces every later step: only the
owning team's lead can approve or reject (others get 403, other teams 404); executing before approval
gives 409; rows are locked during a change; each change and its `audit_log` row are saved in one
transaction. The full step trace is stored in `recommendations.evidence` and shown on the Optimisation
and Approvals pages.

## Consequences

- Measured on 10 runs: 10 of 10 cite a policy section, the model made 37 of 40 tool calls itself, and 10
  of 10 explanations contain no number that is missing from the evidence.
- 31 API checks on the approval rules pass, including concurrent requests and audit order.
- On the seeded data the rules give 31 investigate, 4 stop and no resize over the 35 detected anomalies.
  72 of the 480 measured resources do average 5% to 25% CPU, but none of them is the main cost driver of a
  detected anomaly. Resize is covered by unit tests only.
- Savings are estimates from list prices and CPU averages, and are labelled that way in the UI.
