from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class InterviewType(str, Enum):
    HR = "HR"
    TECHNICAL = "Technical"
    BEHAVIORAL = "Behavioral"
    CODING = "Coding"
    PROJECT_BASED = "Project-Based"
    MIXED = "Mixed"


class ExperienceLevel(str, Enum):
    FRESHER = "Fresher"
    INTERMEDIATE = "Intermediate"
    EXPERIENCED = "Experienced"


class DifficultyLevel(str, Enum):
    EASY = "Easy"
    MEDIUM = "Medium"
    HARD = "Hard"


class LanguageOption(str, Enum):
    ENGLISH = "English"
    HINDI = "Hindi"
    HINGLISH = "Hinglish"


class VoiceGender(str, Enum):
    FEMALE = "Female"
    MALE = "Male"


class InterviewConfigCreate(BaseModel):
    interview_type: InterviewType = InterviewType.MIXED
    job_role: str = Field(default="Full Stack Developer", min_length=2, max_length=100)
    experience_level: ExperienceLevel = ExperienceLevel.FRESHER
    difficulty: DifficultyLevel = DifficultyLevel.MEDIUM
    duration_minutes: int = Field(default=20, ge=5, le=90)
    total_questions: int = Field(default=6, ge=2, le=20)
    language: LanguageOption = LanguageOption.ENGLISH
    voice_gender: VoiceGender = VoiceGender.FEMALE
    voice_id: Optional[str] = None
    accent: Optional[str] = None
    speaking_speed: float = Field(default=1.0, ge=0.5, le=2.0)
    pitch: int = Field(default=0, ge=-10, le=10)
    resume_id: Optional[str] = None
    instant_feedback: bool = True
    company_name: Optional[str] = Field(default=None, max_length=100)
    years_of_experience: Optional[int] = Field(default=None, ge=0, le=50)
    education_level: Optional[str] = Field(default=None, max_length=80)
    relevant_skills: List[str] = Field(default_factory=list)
    tech_stack: List[str] = Field(default_factory=list)
    interview_domain: Optional[str] = Field(default=None, max_length=80)
    topics: List[str] = Field(default_factory=list)
    technical_subject: Optional[str] = Field(default=None, max_length=80)
    coding_language: Optional[str] = Field(default=None, max_length=40)
    interviewer_personality: str = Field(default="Professional", max_length=40)


class NextQuestionAI(BaseModel):
    interviewer_transition: str = Field(
        default="",
        description="Natural conversational acknowledgment/reaction to the candidate's previous answer.",
    )
    question_text: str = Field(..., min_length=5)
    question_category: str = Field(default="Technical")
    difficulty_tag: str = Field(default="Medium")
    is_follow_up: bool = False
    follow_up_reason: Optional[str] = None
    expected_key_points: List[str] = Field(default_factory=list)
    should_end_interview: bool = False


class InterviewQuestionOut(BaseModel):
    id: str
    interview_id: str
    question_number: int
    question_text: str
    interviewer_transition: str = ""
    question_category: str
    difficulty_tag: str
    is_follow_up: bool = False
    audio_base64: Optional[str] = None
    audio_mime_type: Optional[str] = None
    created_at: datetime


class InterviewAnswerSubmit(BaseModel):
    question_id: str
    answer_text: str = Field(..., min_length=1, max_length=8000)
    input_mode: str = Field(default="text", pattern="^(text|voice)$")
    speaking_duration_seconds: Optional[float] = Field(default=None, ge=0.0)


class InterviewTurnResponse(BaseModel):
    interview_id: str
    status: str
    evaluation: Dict[str, Any]
    next_question: Optional[InterviewQuestionOut] = None
    closing_statement: Optional[str] = None
    closing_audio_base64: Optional[str] = None
    closing_audio_mime_type: Optional[str] = None
    questions_answered: int
    total_questions: int


class InterviewSessionOut(BaseModel):
    id: str
    user_id: str
    interview_type: str
    job_role: str
    experience_level: str
    difficulty: str
    duration_minutes: int
    total_questions: int
    language: str
    voice_gender: str
    voice_id: Optional[str] = None
    accent: Optional[str] = None
    speaking_speed: float = 1.0
    pitch: int = 0
    resume_id: Optional[str] = None
    instant_feedback: bool = True
    status: str
    interviewer_persona: str
    interviewer_personality: str = "Professional"
    welcome_message: str
    closing_statement: Optional[str] = None
    questions_answered: int = 0
    overall_score: Optional[float] = None
    started_at: datetime
    completed_at: Optional[datetime] = None
    questions: List[Dict[str, Any]] = Field(default_factory=list)
    answers: List[Dict[str, Any]] = Field(default_factory=list)
