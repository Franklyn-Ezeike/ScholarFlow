"""Typed API contracts (Pydantic). The frontend's TypeScript types are generated from the OpenAPI schema these produce."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

_ALL_QTYPES: list[Literal["mcq", "tf", "short"]] = ["mcq", "tf", "short"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---- auth / config
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(default=None, max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(ORM):
    id: uuid.UUID
    email: str
    display_name: str | None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class PublicConfig(BaseModel):
    auth_mode: Literal["local", "supabase"]
    demo_mode: bool
    supabase_url: str | None
    supabase_anon_key: str | None
    llm_provider: str
    generative: bool
    embedding_provider: str
    max_upload_mb: int
    allow_registration: bool


# ---- courses
class CourseIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    color: str = Field(default="#6366f1", pattern=r"^#[0-9a-fA-F]{6}$")
    exam_date: date | None = None


class CoursePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    exam_date: date | None = None


class CourseStats(BaseModel):
    documents: int
    documents_ready: int
    documents_failed: int
    documents_processing: int
    flashcards: int
    flashcards_due: int
    topics: int
    topics_assessed: int
    avg_mastery: float | None
    progress: float


class CourseOut(ORM):
    id: uuid.UUID
    name: str
    description: str
    color: str
    exam_date: date | None
    is_sample: bool
    created_at: datetime
    stats: CourseStats | None = None


# ---- documents
class DocumentOut(ORM):
    id: uuid.UUID
    course_id: uuid.UUID
    filename: str
    content_type: str
    size_bytes: int
    page_kind: str
    status: str
    stage: str
    progress: int
    error: str | None
    page_count: int
    chunk_count: int
    is_sample: bool
    stats: dict[str, Any]
    created_at: datetime
    processed_at: datetime | None


class ChunkOut(ORM):
    id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    page: int
    section: str | None
    text: str
    token_count: int
    injection_score: float


class ChunkContext(BaseModel):
    chunk: ChunkOut
    filename: str
    page_kind: str
    previous: ChunkOut | None
    next: ChunkOut | None


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    k: int = Field(default=6, ge=1, le=20)
    document_ids: list[uuid.UUID] | None = None


class SearchHit(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    page: int
    page_kind: str
    section: str | None
    text: str
    score: float
    cosine: float | None
    fts_rank: float | None


class SearchOut(BaseModel):
    hits: list[SearchHit]
    supported: bool
    query_coverage: float
    best_cosine: float


# ---- tutor
class TutorIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    mode: Literal["teaching", "socratic", "hint", "direct"] = "teaching"
    conversation_id: uuid.UUID | None = None
    document_ids: list[uuid.UUID] | None = None


class MessageOut(ORM):
    id: uuid.UUID
    role: str
    content: str
    mode: str | None
    citations: list[Any]
    meta: dict[str, Any]
    created_at: datetime


class ConversationOut(ORM):
    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


# ---- flashcards
class FlashcardIn(BaseModel):
    front: str = Field(min_length=1, max_length=1500)
    back: str = Field(min_length=1, max_length=3000)
    concept_id: uuid.UUID | None = None


class FlashcardPatch(BaseModel):
    front: str | None = Field(default=None, min_length=1, max_length=1500)
    back: str | None = Field(default=None, min_length=1, max_length=3000)
    concept_id: uuid.UUID | None = None


class FlashcardOut(ORM):
    id: uuid.UUID
    course_id: uuid.UUID
    concept_id: uuid.UUID | None
    front: str
    back: str
    origin: str
    source: dict[str, Any] | None
    ease: float
    interval_days: int
    repetitions: int
    lapses: int
    due_at: datetime
    last_reviewed_at: datetime | None


class FlashcardQueueItem(FlashcardOut):
    next_intervals: dict[str, int]


class FlashcardGenIn(BaseModel):
    count: int = Field(default=10, ge=1, le=40)
    document_ids: list[uuid.UUID] | None = None
    topic: str | None = Field(default=None, max_length=300)


class GenerationReport(BaseModel):
    generator: str | None = None
    requested: int | None = None
    created: int
    usage: dict[str, int] = {}


class FlashcardGenOut(BaseModel):
    cards: list[FlashcardOut]
    report: GenerationReport


class ReviewIn(BaseModel):
    quality: int = Field(ge=0, le=5)


class ReviewOut(BaseModel):
    card: FlashcardOut
    previous_interval: int
    new_interval: int


class FlashcardStats(BaseModel):
    total: int
    due: int
    new: int
    mature: int
    reviews_total: int
    accuracy: float | None
    retention: float | None
    history: list[dict[str, Any]]
    interval_distribution: list[dict[str, Any]]


# ---- exams
class ExamGenIn(BaseModel):
    count: int = Field(default=8, ge=1, le=30)
    types: list[Literal["mcq", "tf", "short"]] = Field(default_factory=lambda: list(_ALL_QTYPES), min_length=1)
    difficulty: Literal["easy", "medium", "hard", "adaptive"] = "adaptive"
    time_limit_min: int | None = Field(default=None, ge=1, le=240)
    document_ids: list[uuid.UUID] | None = None
    topic: str | None = Field(default=None, max_length=300)
    title: str | None = Field(default=None, max_length=200)


class QuestionOut(BaseModel):
    id: uuid.UUID
    position: int
    qtype: str
    prompt: str
    options: list[str] | None
    difficulty: str
    points: float
    concept_id: uuid.UUID | None
    concept_name: str | None = None
    # revealed only after submission:
    answer: str | None = None
    explanation: str | None = None
    sources: list[Any] | None = None
    response: str | None = None
    score: float | None = None
    feedback: str | None = None
    graded_by: str | None = None


class ExamOut(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    status: str
    time_limit_s: int | None
    started_at: datetime | None
    submitted_at: datetime | None
    score: float | None
    max_score: float | None
    created_at: datetime
    config: dict[str, Any]
    question_count: int
    questions: list[QuestionOut] | None = None


class AnswerIn(BaseModel):
    question_id: uuid.UUID
    response: str = Field(default="", max_length=6000)


class SubmitIn(BaseModel):
    answers: list[AnswerIn]


# ---- mastery / graph
class TopicOut(BaseModel):
    concept_id: uuid.UUID
    name: str
    importance: float
    mastery: float
    confidence: float
    lower: float
    status: str
    n_events: int
    due_cards: int
    target_difficulty: str
    explanation: str
    breakdown: dict[str, Any]


class Recommendation(BaseModel):
    kind: str
    priority: float
    title: str
    reason: str
    concept_id: uuid.UUID | None


class GraphNode(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    importance: float
    mastery: float | None
    status: str
    source_count: int


class GraphEdge(BaseModel):
    id: uuid.UUID
    source: uuid.UUID
    target: uuid.UUID
    relation: str
    weight: float


class GraphOut(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class ConceptSourceOut(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    page: int
    page_kind: str
    snippet: str


class ConceptDetail(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    importance: float
    topic: TopicOut
    sources: list[ConceptSourceOut]
    neighbors: list[dict[str, Any]]


class GraphBuildOut(BaseModel):
    concepts: int
    edges: int
    generator: str | None
    usage: dict[str, int]


# ---- planner
class PlanIn(BaseModel):
    exam_date: date
    minutes_per_day: int = Field(ge=10, le=600)
    session_minutes: int = Field(default=30, ge=10, le=120)


class SessionOut(ORM):
    id: uuid.UUID
    concept_id: uuid.UUID | None
    scheduled_for: date
    minutes: int
    activity: str
    title: str
    rationale: str
    status: str
    completed_at: datetime | None


class PlanOut(ORM):
    id: uuid.UUID
    course_id: uuid.UUID
    exam_date: date
    minutes_per_day: int
    created_at: datetime
    sessions: list[SessionOut]


class SessionPatch(BaseModel):
    status: Literal["pending", "done", "skipped"]


# ---- demo
class DemoSeedOut(BaseModel):
    course: CourseOut
    note: str


# ---- analytics
class AnalyticsOut(BaseModel):
    course_id: uuid.UUID | None
    course_name: str | None
    stats: CourseStats | None
    topics: list[TopicOut]
    exam_history: list[dict[str, Any]]
    flashcards: FlashcardStats
    activity: list[dict[str, Any]]
    recommendations: list[Recommendation]
    mastery_distribution: dict[str, int]


class OverviewOut(BaseModel):
    courses: list[CourseOut]
    activity: list[dict[str, Any]]
    due_cards: int
    upcoming_sessions: list[dict[str, Any]]
    streak_days: int
