"""Pydantic schemas for AI-generated artifacts (validated before anything is stored)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator


def _drop_invalid(item_model: type[BaseModel], raw: object) -> list:
    """Validate list items one by one; malformed items are dropped instead of failing the whole batch."""
    if not isinstance(raw, list):
        raise ValueError("expected a list")
    ok = []
    for item in raw:
        try:
            ok.append(item_model.model_validate(item))
        except ValidationError:
            continue
    if raw and not ok:
        raise ValueError("every item failed validation")
    return ok


class CardDraft(BaseModel):
    front: str = Field(min_length=3, max_length=1500)
    back: str = Field(min_length=1, max_length=3000)
    concept: str | None = Field(default=None, max_length=200)
    source: int | None = None  # 1-based index of the numbered source passage


class CardBatch(BaseModel):
    cards: list[CardDraft]

    @field_validator("cards", mode="before")
    @classmethod
    def _lenient(cls, v):
        return _drop_invalid(CardDraft, v)


class QuestionDraft(BaseModel):
    qtype: Literal["mcq", "tf", "short"]
    prompt: str = Field(min_length=5, max_length=2000)
    options: list[str] | None = None
    answer: str = Field(min_length=1, max_length=3000)  # mcq: index "0".."n"; tf: "true"|"false"; short: reference
    explanation: str = Field(default="", max_length=2500)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    concept: str | None = Field(default=None, max_length=200)
    source: int | None = None

    @model_validator(mode="after")
    def _check(self):
        if self.qtype == "mcq":
            if not self.options or not (2 <= len(self.options) <= 6):
                raise ValueError("mcq requires 2-6 options")
            if len(set(o.strip().lower() for o in self.options)) != len(self.options):
                raise ValueError("mcq options must be distinct")
            if not self.answer.isdigit() or int(self.answer) >= len(self.options):
                raise ValueError("mcq answer must be a valid option index")
        elif self.qtype == "tf":
            self.options = None
            a = self.answer.strip().lower()
            if a not in ("true", "false"):
                raise ValueError("tf answer must be 'true' or 'false'")
            self.answer = a
        else:
            self.options = None
        return self


class QuestionBatch(BaseModel):
    questions: list[QuestionDraft]

    @field_validator("questions", mode="before")
    @classmethod
    def _lenient(cls, v):
        return _drop_invalid(QuestionDraft, v)


class GradeResult(BaseModel):
    score: float = Field(ge=0, le=1)
    feedback: str = Field(max_length=1500)
    missing: list[str] = Field(default_factory=list)

    @field_validator("score")
    @classmethod
    def _round(cls, v: float) -> float:
        return round(v, 3)


class ConceptDraft(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=800)
    importance: float = Field(default=0.5, ge=0, le=1)
    sources: list[int] = Field(default_factory=list)  # 1-based indices of source passages


class RelationDraft(BaseModel):
    source: str
    target: str
    relation: str = Field(default="related to", max_length=80)


class ConceptGraphDraft(BaseModel):
    concepts: list[ConceptDraft]
    relations: list[RelationDraft] = Field(default_factory=list)

    @field_validator("concepts", mode="before")
    @classmethod
    def _lenient_c(cls, v):
        return _drop_invalid(ConceptDraft, v)

    @field_validator("relations", mode="before")
    @classmethod
    def _lenient_r(cls, v):
        return _drop_invalid(RelationDraft, v)
