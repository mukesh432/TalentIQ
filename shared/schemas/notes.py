from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from shared.schemas.arena import ArenaMode


class NotesQuizGenerateRequest(BaseModel):
    document_id: str
    selected_chapters: List[str] = Field(default_factory=list)
    selected_topics: List[str] = Field(default_factory=list)
    difficulty: str = Field(default="Medium", pattern="^(Easy|Medium|Hard|Mixed)$")
    num_questions: int = Field(default=5, ge=1, le=30)
    question_formats: List[str] = Field(default_factory=lambda: ["mixed"])
    format_distribution: Optional[Dict[str, int]] = None
    mode: ArenaMode = ArenaMode.LEARNING
    time_limit_minutes: int = Field(default=15, ge=2, le=120)
    negative_marking: bool = False
    programming_language: str = Field(default="python", pattern="^(python|javascript|java|cpp)$")


class NoteDocumentOut(BaseModel):
    id: str
    user_id: str
    filename: str
    file_type: str
    file_size_bytes: int
    page_count: int = 1
    char_count: int = 0
    status: str = "processed"
    chapters: List[Dict[str, Any]] = Field(default_factory=list)
    detected_topics: List[str] = Field(default_factory=list)
    definitions_count: int = 0
    examples_count: int = 0
    raw_text_preview: str = ""
    uploaded_at: datetime
