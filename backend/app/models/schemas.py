from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ---------- Enums (match spec section 7) ----------

class QuestionType(str, Enum):
    single_correct = "single_correct"
    multiple_correct = "multiple_correct"
    assertion_reason = "assertion_reason"
    clinical_scenario = "clinical_scenario"
    image_based = "image_based"


class Difficulty(str, Enum):
    easy = "easy"
    medium = "medium"
    hard = "hard"


class ExamType(str, Enum):
    neet_ug = "NEET_UG"
    neet_pg = "NEET_PG"
    next_exam = "NEXT"
    ini_cet = "INI_CET"
    aiims = "AIIMS"
    usmle = "USMLE"
    plab = "PLAB"


class TestStatus(str, Enum):
    in_progress = "in_progress"
    submitted = "submitted"
    expired = "expired"


# ---------- Auth ----------

class GoogleLoginRequest(BaseModel):
    credential: str  # Google ID token from Google Identity Services


class DevLoginRequest(BaseModel):
    email: str
    name: str = ""


class PasswordLoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict


# ---------- Questions ----------

class QuestionOption(BaseModel):
    key: str  # "A".."E"
    text: str


class QuestionCreate(BaseModel):
    question_text: str
    options: list[QuestionOption] = Field(min_length=2, max_length=5)
    correct_answers: list[str] = Field(min_length=1)
    explanation: str = ""
    exam_type: ExamType
    subject: str
    topic: str
    subtopic: str = ""
    difficulty: Difficulty
    question_type: QuestionType
    tags: list[str] = []
    year: int | None = None
    image_url: str | None = None
    # ISO-639-1 language code of the question text (e.g. "en", "hi", "te")
    language: str = "en"
    # Assertion-Reason structure (only for that type)
    assertion: str | None = None
    reason: str | None = None


class QuestionUpdate(BaseModel):
    question_text: str | None = None
    options: list[QuestionOption] | None = None
    correct_answers: list[str] | None = None
    explanation: str | None = None
    exam_type: ExamType | None = None
    subject: str | None = None
    topic: str | None = None
    subtopic: str | None = None
    difficulty: Difficulty | None = None
    question_type: QuestionType | None = None
    tags: list[str] | None = None
    year: int | None = None
    image_url: str | None = None
    language: str | None = None
    assertion: str | None = None
    reason: str | None = None


class QuestionOut(QuestionCreate):
    question_id: str
    created_by: str | None = None
    created_at: datetime
    updated_at: datetime
    is_deleted: bool = False


class QuestionPublic(BaseModel):
    """Question as served during a test: NO correct answers, NO explanation."""
    question_id: str
    question_text: str
    options: list[QuestionOption]
    question_type: QuestionType
    subject: str
    topic: str
    difficulty: Difficulty
    language: str = "en"
    year: int | None = None
    image_url: str | None = None
    assertion: str | None = None
    reason: str | None = None


# ---------- Test engine ----------

class TestCreateRequest(BaseModel):
    exam_type: ExamType
    question_count: int = Field(ge=5, le=200)
    duration_minutes: int = Field(ge=5, le=240)
    difficulty: Difficulty | None = None  # None = mixed
    subjects: list[str] = []              # empty = all subjects
    topics: list[str] = []                # empty = all topics
    language: str | None = None           # None = any language


class TestSessionOut(BaseModel):
    test_id: str
    exam_type: ExamType
    duration_minutes: int
    start_time: datetime
    end_time: datetime
    status: TestStatus
    questions: list[QuestionPublic]


class AnswerIn(BaseModel):
    question_id: str
    selected: list[str] = []          # option keys; empty = skipped
    marked_for_review: bool = False


class TestSubmitRequest(BaseModel):
    answers: list[AnswerIn]


class PerQuestionResult(BaseModel):
    question_id: str
    question_text: str
    question_type: QuestionType
    options: list[QuestionOption]
    selected: list[str]
    correct_answers: list[str]
    is_correct: bool
    skipped: bool
    explanation: str
    subject: str
    topic: str
    difficulty: Difficulty
    language: str = "en"
    year: int | None = None
    image_url: str | None = None
    assertion: str | None = None
    reason: str | None = None


class TestResultOut(BaseModel):
    attempt_id: str
    test_id: str
    score: float
    total_questions: int
    correct_count: int
    incorrect_count: int
    skipped_count: int
    accuracy: float
    auto_submitted: bool
    submitted_at: datetime
    results: list[PerQuestionResult]


# ---------- Analytics ----------

class BucketAccuracy(BaseModel):
    name: str
    attempted: int
    correct: int
    accuracy: float


class TrendPoint(BaseModel):
    attempt_id: str
    submitted_at: datetime
    accuracy: float
    score: float
    exam_type: str


class AnalyticsOut(BaseModel):
    overall_attempted: int
    overall_correct: int
    overall_accuracy: float
    subject_accuracy: list[BucketAccuracy]
    topic_accuracy: list[BucketAccuracy]
    difficulty_accuracy: list[BucketAccuracy]
    weak_topics: list[BucketAccuracy]
    trend: list[TrendPoint]


# ---------- Misc ----------

class ImportReport(BaseModel):
    inserted: int
    failed: int
    errors: list[dict[str, Any]]
