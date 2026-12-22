"""Scoring for the AI evaluation (ai/eval/run.py). Pure functions, so they can be unit tested."""

import json
import re

_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def has_fact(answer: str, fact: str) -> bool:
    """True if the answer contains one of the "|"-separated phrases as whole words."""
    return any(re.search(rf"(?<!\w){re.escape(f)}(?!\w)", answer.lower()) for f in fact.split("|"))


def ungrounded_numbers(explanation: str, evidence: object) -> list[str]:
    """Numbers in the explanation that appear nowhere in the evidence, even after rounding."""
    known = [float(n) for n in _NUMBER.findall(json.dumps(evidence, default=str).replace(",", ""))]
    missing = []
    for text in _NUMBER.findall(explanation.replace(",", "")):
        decimals = len(text.partition(".")[2])
        if not any(abs(round(value, decimals) - float(text)) < 1e-9 for value in known):
            missing.append(text)
    return missing


def share(part: int, whole: int) -> str:
    return f"{part}/{whole} ({part / whole:.0%})" if whole else "0/0"


def assistant_summary(rows: list[dict]) -> dict[str, str]:
    """`rows`: {expected: "doc/section" or None, retrieved: [...], cited: [...], answered, fact_ok}."""
    known = [r for r in rows if r["expected"]]
    unknown = [r for r in rows if not r["expected"]]
    answered = [r for r in known if r["answered"]]
    cited = [c for r in answered for c in r["cited"]]
    return {
        "Right section retrieved": share(sum(r["expected"] in r["retrieved"] for r in known), len(known)),
        "Covered questions answered": share(len(answered), len(known)),
        "Answers citing the right section": share(sum(r["expected"] in r["cited"] for r in answered),
                                                  len(answered)),
        "Citations that point at the right section": share(
            sum(c == r["expected"] for r in answered for c in r["cited"]), len(cited)),
        "Answers containing the expected fact": share(sum(r["fact_ok"] for r in answered), len(answered)),
        "Uncovered questions declined": share(sum(not r["answered"] for r in unknown), len(unknown)),
    }


def agent_summary(rows: list[dict]) -> dict[str, str]:
    """`rows`: {by_model: [distinct tool names], tools: total tools, ungrounded: [numbers], seconds,
    citations: policy sections cited (optional), errors: failed tool calls (optional)}."""
    total = sum(r["tools"] for r in rows)
    by_model = sum(len(r["by_model"]) for r in rows)
    times = sorted(r["seconds"] for r in rows)
    cited = {} if any("citations" not in r for r in rows) else {
        # AC-04: every recommendation cites at least one valid policy section
        "Recommendations citing at least 1 policy section": share(sum(r["citations"] > 0 for r in rows),
                                                                 len(rows)),
    }
    return {
        **cited,
        "Tool calls made by the model itself": share(by_model, total),
        "Runs where the model called every tool": share(sum(len(r["by_model"]) == r["tools"] for r in rows),
                                                        len(rows)),
        "Explanations with no unsupported number": share(sum(not r["ungrounded"] for r in rows), len(rows)),
        "Median seconds per recommendation": f"{times[len(times) // 2]:.0f}" if times else "-",
        "Slowest run, seconds": f"{times[-1]:.0f}" if times else "-",
    }


def table(summary: dict[str, str]) -> str:
    return "\n".join(["| Measure | Result |", "|---|---|", *(f"| {k} | {v} |" for k, v in summary.items())])
