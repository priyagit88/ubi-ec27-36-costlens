from pydantic import BaseModel, Field


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    # Metadata filter: search only this policy document (an id from GET /assistant/topics). None = all.
    topic: str | None = Field(default=None, max_length=50)


class Topic(BaseModel):
    id: str             # e.g. "budgets"
    title: str          # e.g. "Budget and Forecast Policy"


class Citation(BaseModel):
    doc_id: str
    title: str
    section: str
    text: str           # the cited section itself, so the reader can check the answer


class AssistantAnswer(BaseModel):
    answered: bool      # False: declined, the policies don't cover it
    answer: str
    citations: list[Citation]
