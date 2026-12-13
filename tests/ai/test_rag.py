import pytest
from fakes import FakeLLM, json_reply, says

from ai.llm import LLMError
from ai.policy import corpus_hash, load_chunks
from ai.rag import DECLINED, Hit, answer_question

HITS = [Hit("tagging", "Tagging", "Mandatory tags", "team, environment, cost-center", 0.8),
        Hit("budgets", "Budgets", "Budget alerts", "over budget", 0.7)]


def test_corpus_is_split_into_titled_sections():
    chunks = load_chunks()
    assert len({c.doc_id for c in chunks}) == 6
    assert all(c.doc_title and c.section and len(c.content) > 40 for c in chunks)
    assert len({(c.doc_id, c.section) for c in chunks}) == len(chunks)
    assert chunks[0].embed_text.startswith("search_document: ")


def test_corpus_hash_changes_with_the_text_or_the_model(tmp_path):
    (tmp_path / "a.md").write_text("# A\n\n## One\nfirst rule\n", encoding="utf-8")
    before = corpus_hash(load_chunks(tmp_path), "m")
    assert corpus_hash(load_chunks(tmp_path), "other") != before
    (tmp_path / "a.md").write_text("# A\n\n## One\nsecond rule\n", encoding="utf-8")
    assert corpus_hash(load_chunks(tmp_path), "m") != before


def test_answer_cites_the_sources_the_model_used_and_ignores_invalid_numbers():
    llm = FakeLLM([json_reply(answer="Three tags.", sources=[1, 1, 9])])
    result = answer_question(llm, "Which tags?", HITS)
    assert result.answered and result.answer == "Three tags."
    assert [h.doc_id for h in result.citations] == ["tagging"]
    assert llm.requests[0]["format"]["required"] == ["covered", "answer", "sources"]


@pytest.mark.parametrize("reply", [json_reply(covered=False), json_reply(sources=[]),
                                   json_reply(sources=[7]), json_reply(answer="  ")])
def test_declines_when_not_covered_or_without_a_valid_citation(reply):
    result = answer_question(FakeLLM([reply]), "Which tags?", HITS)
    assert not result.answered and result.answer == DECLINED and result.citations == []
    assert result.declined_by == "model"


def test_unrelated_question_is_declined_without_asking_the_model():
    llm = FakeLLM()
    weak = [Hit("tagging", "Tagging", "Mandatory tags", "x", 0.2)]
    result = answer_question(llm, "Best pizza?", weak)
    assert result.declined_by == "retrieval" and llm.requests == []


def test_a_reply_in_the_wrong_format_is_an_error():
    with pytest.raises(LLMError, match="expected format"):
        answer_question(FakeLLM([says("not json")]), "Which tags?", HITS)
