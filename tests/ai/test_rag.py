import pytest
from fakes import FakeLLM, check_reply, json_reply, says

from ai.llm import LLMError
from ai.policy import corpus_hash, load_chunks, topics
from ai.rag import DECLINED, Hit, answer_question, needs_check

HITS = [Hit("tagging", "Tagging", "Mandatory tags", "team, environment, cost-center", 0.8),
        Hit("budgets", "Budgets", "Budget alerts", "over budget", 0.7)]


def test_corpus_is_split_into_titled_sections():
    chunks = load_chunks()
    assert len({c.doc_id for c in chunks}) == 6
    assert all(c.doc_title and c.section and len(c.content) > 40 for c in chunks)
    assert len({(c.doc_id, c.section) for c in chunks}) == len(chunks)
    assert chunks[0].embed_text.startswith("search_document: ")


def test_topics_are_the_documents_with_their_titles():
    found = topics(load_chunks())
    assert list(found) == ["anomaly-response", "approvals", "budgets", "idle-resources", "rightsizing",
                           "tagging"]
    assert found["budgets"] == "Budget and Forecast Policy"


def test_the_policies_answer_the_assignments_example_questions():
    """PDF §6.5 lists three questions the assistant must handle; a section must state each answer."""
    text = {(c.doc_id, c.section): c.content for c in load_chunks()}
    over_20 = text["budgets", "Exceeding the budget by 20 percent or more"]
    assert "20 percent or more above its budget" in over_20
    assert "stopped as soon as its team lead approves" in text["idle-resources", "Stopping idle resources"]
    assert "team, environment and cost-center" in text["tagging", "Mandatory tags"]


def test_the_decline_uses_the_assignments_wording():
    assert DECLINED == "Not found in the available sources."


def test_corpus_hash_changes_with_the_text_or_the_model(tmp_path):
    (tmp_path / "a.md").write_text("# A\n\n## One\nfirst rule\n", encoding="utf-8")
    before = corpus_hash(load_chunks(tmp_path), "m")
    assert corpus_hash(load_chunks(tmp_path), "other") != before
    (tmp_path / "a.md").write_text("# A\n\n## One\nsecond rule\n", encoding="utf-8")
    assert corpus_hash(load_chunks(tmp_path), "m") != before


def test_answer_cites_the_sources_the_model_used_and_ignores_invalid_numbers():
    llm = FakeLLM([json_reply(answer="Three tags.", sources=[1, 1, 9]), check_reply(True)])
    result = answer_question(llm, "Which tags?", HITS)
    assert result.answered and result.answer == "Three tags."
    assert [h.doc_id for h in result.citations] == ["tagging"]
    assert llm.requests[0]["format"]["required"] == ["asks", "quote", "covered", "answer", "sources"]
    check = llm.requests[1]
    assert check["think"] is True and "team, environment, cost-center" in check["messages"][-1]["content"]


@pytest.mark.parametrize("reply", [json_reply(covered=False), json_reply(sources=[]),
                                   json_reply(sources=[7]), json_reply(answer="  "), json_reply(quote=""),
                                   json_reply(quote="all servers are deleted on Fridays at noon")])
def test_declines_when_not_covered_or_without_a_valid_citation_or_quote(reply):
    llm = FakeLLM([reply])
    result = answer_question(llm, "Which tags?", HITS)
    assert not result.answered and result.answer == DECLINED and result.citations == []
    assert result.declined_by == "model" and len(llm.requests) == 1


def test_a_quote_on_the_topic_that_does_not_answer_the_question_is_declined():
    """e.g. "acknowledged within 1 working day" quoted for a question about when it must be resolved."""
    result = answer_question(FakeLLM([json_reply(), check_reply(False)]), "Which tags?", HITS)
    assert not result.answered and result.declined_by == "check"


@pytest.mark.parametrize("bad", ["not json", "{}"])
def test_a_check_reply_in_the_wrong_format_declines(bad):
    result = answer_question(FakeLLM([json_reply(), says(bad)]), "Which tags?", HITS)
    assert not result.answered and result.declined_by == "check"


def test_an_imperfectly_copied_quote_still_counts():
    llm = FakeLLM([json_reply(quote="team, environment and cost-center"), check_reply(True)])
    assert answer_question(llm, "Which tags?", HITS).answered


def test_unrelated_question_is_declined_without_asking_the_model():
    llm = FakeLLM()
    weak = [Hit("tagging", "Tagging", "Mandatory tags", "x", 0.2)]
    result = answer_question(llm, "Best pizza?", weak)
    assert result.declined_by == "retrieval" and llm.requests == []


def test_a_reply_in_the_wrong_format_is_an_error():
    with pytest.raises(LLMError, match="expected format"):
        answer_question(FakeLLM([says("not json")]), "Which tags?", HITS)


def test_a_yes_no_question_skips_the_second_check():
    llm = FakeLLM([json_reply(answer="No.")])
    assert answer_question(llm, "Can a viewer change the tags?", HITS).answered
    assert len(llm.requests) == 1


@pytest.mark.parametrize(("question", "checked"), [("How quickly must it be resolved?", True),
                                                    ("Who approves?", True), ("Can analysts approve?", False),
                                                    ("  Should it be deleted?", False)])
def test_only_questions_asking_for_a_value_get_the_second_check(question, checked):
    assert needs_check(question) is checked
