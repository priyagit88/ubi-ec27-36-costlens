from pydantic import BaseModel, Field


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300)


class Citation(BaseModel):
    doc_id: str
    title: str
    section: str
    text: str           # the cited section itself, so the reader can check the answer


class AssistantAnswer(BaseModel):
    answered: bool      # False: declined, the policies don't cover it
    answer: str
    citations: list[Citation]
