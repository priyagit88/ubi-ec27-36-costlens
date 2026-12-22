from ai.eval.score import agent_summary, assistant_summary, has_fact, table, ungrounded_numbers


def test_fact_matching_uses_whole_words():
    assert has_fact("Within 4 hours.", "4 hours|four hours")
    assert not has_fact("Within 14 hours.", "4 hours")
    assert not has_fact("Nothing is known.", "no|not")


def test_numbers_must_come_from_the_evidence():
    evidence = {"actual": 6.4694, "expected": 3.9571, "date": "2026-11-24"}
    assert ungrounded_numbers("Cost was $6.47 on 2026-11-24, not $3.96.", evidence) == []
    assert ungrounded_numbers("That is 63% more.", evidence) == ["63"]


def test_summaries():
    rows = [
        {"expected": "a/x", "retrieved": ["a/x"], "cited": ["a/x", "b/y"], "answered": True, "fact_ok": True},
        {"expected": "b/y", "retrieved": [], "cited": [], "answered": False, "fact_ok": False},
        {"expected": None, "retrieved": ["a/x"], "cited": [], "answered": False, "fact_ok": False},
    ]
    summary = assistant_summary(rows)
    assert summary["Covered questions answered"] == "1/2 (50%)"
    assert summary["Citations that point at the right section"] == "1/2 (50%)"
    assert summary["Uncovered questions declined"] == "1/1 (100%)"
    runs = agent_summary([{"by_model": ["a"], "tools": 3, "ungrounded": [], "seconds": 12.4}])
    assert runs["Tool calls made by the model itself"] == "1/3 (33%)"
    assert "| Slowest run, seconds | 12 |" in table(runs)


def test_agent_summary_reports_policy_citations():
    rows = [{"by_model": ["a"], "tools": 4, "ungrounded": [], "seconds": 1, "citations": 2},
            {"by_model": [], "tools": 4, "ungrounded": [], "seconds": 1, "citations": 0}]
    assert agent_summary(rows)["Recommendations citing at least 1 policy section"] == "1/2 (50%)"
