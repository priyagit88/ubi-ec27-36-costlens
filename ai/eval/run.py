"""Evaluate the policy assistant and the Optimisation Agent against the real local models.

Needs the running stack (database with pipeline data, Ollama with both models). Prints a Markdown report:
    docker compose exec -T backend python -m ai.eval.run > docs/ai-evaluation.md
Nothing is saved to the database except the policy search index.
"""

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from ai.agent import TOOLS
from ai.eval.score import agent_summary, assistant_summary, has_fact, table, ungrounded_numbers
from ai.policy import load_chunks
from app.core.llm import get_llm
from app.db import SessionLocal
from app.models import CostAnomaly
from app.services import policy, recommendations

QUESTIONS = Path(__file__).with_name("questions.json")
AGENT_RUNS = 10


def note(message: str) -> None:
    print(message, file=sys.stderr, flush=True)     # progress, kept out of the report


def evaluate_assistant(db, llm, prefix: str = "") -> list[dict]:
    """`prefix` picks the question set in questions.json: "pdf_" (the assignment's example questions),
    "" (basic) or "hard_" (near misses, rewordings)."""
    data = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    cases = data[f"{prefix}answerable"] + [{"q": q} for q in data[f"{prefix}unanswerable"]]
    rows = []
    for i, case in enumerate(cases, 1):
        hits = policy.search(db, llm, case["q"])
        started = time.perf_counter()
        result = policy.answer(db, llm, case["q"])
        rows.append({
            "question": case["q"], "expected": case.get("source"), "answered": result.answered,
            "retrieved": [f"{h.doc_id}/{h.section}" for h in hits],
            "cited": [f"{h.doc_id}/{h.section}" for h in result.citations],
            "fact_ok": result.answered and "fact" in case and has_fact(result.answer, case["fact"]),
            "answer": result.answer, "seconds": time.perf_counter() - started,
        })
        note(f"question {i}/{len(cases)}: answered={result.answered}")
    return rows


def evaluate_agent(db, llm) -> list[dict]:
    """A fixed sample: every n-th anomaly in id order, so runs are comparable."""
    anomalies = list(db.scalars(select(CostAnomaly).order_by(CostAnomaly.anomaly_id)))
    sample = anomalies[::max(len(anomalies) // AGENT_RUNS, 1)][:AGENT_RUNS]
    texts = {(c.doc_id, c.section): c.content for c in load_chunks()}
    rows = []
    for i, anomaly in enumerate(sample, 1):
        started = time.perf_counter()
        proposal, explanation, evidence = recommendations.draft(db, llm, anomaly)
        seconds = time.perf_counter() - started
        known = [evidence, vars(proposal), [texts[p["doc_id"], p["section"]] for p in evidence["policies"]]]
        valid = [p for p in evidence["policies"] if (p["doc_id"], p["section"]) in texts]
        model_ok = [t["tool"] for t in evidence["tool_calls"]
                    if t["called_by"] == "model" and t["status"] == "ok"]
        rows.append({
            "anomaly_id": anomaly.anomaly_id, "action": proposal.action, "tools": len(TOOLS),
            "by_model": sorted(set(model_ok)), "citations": len(valid),
            "stopped_by": evidence["stopped_by"],
            "ungrounded": ungrounded_numbers(explanation, known), "seconds": seconds,
            "explanation": explanation,
        })
        note(f"agent run {i}/{len(sample)}: {seconds:.0f}s")
    return rows


def assistant_section(title: str, rows: list[dict]) -> list[str]:
    wrong = [r for r in rows if (r["expected"] is None) == r["answered"]
             or (r["answered"] and (r["expected"] not in r["cited"] or not r["fact_ok"]))]
    lines = [f"## Policy assistant: {title}", "", table(assistant_summary(rows)), ""]
    if not wrong:
        return lines + ["No misses.", ""]
    lines += ["| Missed question | Expected | What happened |", "|---|---|---|"]
    for r in wrong:
        happened = f"cited {', '.join(r['cited'])}: {r['answer']}" if r["answered"] else "declined"
        lines.append(f"| {r['question']} | {r['expected'] or 'decline'} | {' '.join(happened.split())} |")
    return lines + [""]


def report(llm, pdf: list[dict], basic: list[dict], hard: list[dict], runs: list[dict]) -> str:
    lines = [
        "# AI evaluation", "",
        f"Run on {datetime.now(UTC):%Y-%m-%d} with chat model `{llm.chat_model}` and embedding model "
        f"`{llm.embed_model}`. Reproduce with `docker compose exec -T backend python -m ai.eval.run`.", "",
        "The policies and the questions were written by the same author on the same day. Treat the basic set "
        "as a smoke test, not as proof of accuracy. The fact check is a simple phrase match.", "",
    ]
    lines += (assistant_section("the assignment's example questions", pdf)
              + assistant_section("basic set", basic) + assistant_section("harder set", hard))
    lines += ["## Optimisation Agent", "", table(agent_summary(runs)), "",
              "The action and savings come from fixed rules, so these measures cover only the model's part. "
              "The "
              "number check finds invented figures, not figures used wrongly.",
              "", "| Anomaly | Action | Tools the model called | Policy sections cited | Stopped by | "
              "Unsupported numbers |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['anomaly_id']} | {r['action']} | {', '.join(r['by_model']) or 'none'} | "
              f"{r['citations']} | {r['stopped_by']} | {', '.join(r['ungrounded']) or 'none'} |"
              for r in runs]
    lines += ["", "### Explanations", ""]
    lines += [f"- **{r['anomaly_id']}:** {' '.join(r['explanation'].split())}" for r in runs]
    return "\n".join(lines)


def main() -> None:
    llm = get_llm()
    with SessionLocal() as db:
        pdf = evaluate_assistant(db, llm, "pdf_")
        basic = evaluate_assistant(db, llm)
        hard = evaluate_assistant(db, llm, "hard_")
        runs = evaluate_agent(db, llm)
    print(report(llm, pdf, basic, hard, runs))


if __name__ == "__main__":
    main()
