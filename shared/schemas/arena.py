from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ArenaMode(str, Enum):
    LEARNING = "learning"
    EXAM = "exam"


class ArenaQuestionType(str, Enum):
    SINGLE_MCQ = "single_mcq"
    MULTI_MCQ = "multi_mcq"
    FILL_BLANK = "fill_blank"
    MATCHING = "matching"
    TRUE_FALSE = "true_false"
    DESCRIPTIVE = "descriptive"
    CODING = "coding"
    DEBUGGING = "debugging"


class ArenaQuizConfig(BaseModel):
    subject: str = Field(..., min_length=2, max_length=80)
    topic: str = Field(default="General", min_length=1, max_length=100)
    difficulty: str = Field(default="Medium", pattern="^(Easy|Medium|Hard)$")
    num_questions: int = Field(default=5, ge=1, le=30)
    question_formats: List[str] = Field(default_factory=lambda: ["mixed"])
    time_limit_minutes: int = Field(default=15, ge=2, le=120)
    programming_language: str = Field(default="python", pattern="^(python|javascript|java|cpp)$")
    mode: ArenaMode = ArenaMode.LEARNING
    negative_marking: bool = False


class ArenaAnswerSaveRequest(BaseModel):
    question_id: str
    answer: Any = None
    marked_for_review: bool = False


class ArenaCheckRequest(BaseModel):
    question_id: str
    answer: Any = None
    elapsed_seconds: Optional[int] = None


class ArenaAttemptOut(BaseModel):
    id: str
    user_id: str
    subject: str
    topic: str
    difficulty: str
    mode: str
    negative_marking: bool
    time_limit_minutes: int
    programming_language: str
    status: str
    questions: List[Dict[str, Any]] = Field(default_factory=list)
    answers: Dict[str, Any] = Field(default_factory=dict)
    marked_for_review: List[str] = Field(default_factory=list)
    checked_results: Dict[str, Any] = Field(default_factory=dict)
    results: Optional[Dict[str, Any]] = None
    started_at: datetime
    completed_at: Optional[datetime] = None
