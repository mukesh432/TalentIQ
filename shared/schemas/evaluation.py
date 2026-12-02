from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class AnswerEvaluationAI(BaseModel):
    score: float = Field(..., ge=0.0, le=10.0)
    technical_correctness: float = Field(..., ge=0.0, le=10.0)
    conceptual_understanding: float = Field(..., ge=0.0, le=10.0)
    communication_skills: float = Field(..., ge=0.0, le=10.0)
    relevance: float = Field(..., ge=0.0, le=10.0)
    completeness: float = Field(..., ge=0.0, le=10.0)
    grammar_and_clarity: float = Field(..., ge=0.0, le=10.0)
    confidence_indicator: str = Field(
        default="Moderate",
        description="Observable speech/writing pattern indicator (e.g., Clear & Structured, Hesitant, Concise, Verbose).",
    )
    answer_status: str = Field(
        default="complete",
        description="One of: strong, complete, incomplete, off_topic, incorrect",
    )
    strengths: List[str] = Field(default_factory=list)
    weaknesses: List[str] = Field(default_factory=list)
    missing_points: List[str] = Field(default_factory=list)
    suggested_improved_answer: str = ""
    learning_recommendations: List[str] = Field(default_factory=list)


class AnswerEvaluationOut(AnswerEvaluationAI):
    id: str
    interview_id: str
    question_id: str
    answer_text: str
    input_mode: str
    created_at: datetime


class FinalReportAI(BaseModel):
    overall_score: float = Field(..., ge=0.0, le=100.0)
    technical_knowledge_score: float = Field(..., ge=0.0, le=100.0)
    communication_score: float = Field(..., ge=0.0, le=100.0)
    problem_solving_score: float = Field(..., ge=0.0, le=100.0)
    hr_performance_score: float = Field(..., ge=0.0, le=100.0)
    strengths: List[str] = Field(default_factory=list)
    weaknesses: List[str] = Field(default_factory=list)
    incorrect_answers_summary: List[str] = Field(default_factory=list)
    correct_answer_suggestions: List[str] = Field(default_factory=list)
    recommended_topics: List[str] = Field(default_factory=list)
    improvement_roadmap: List[str] = Field(default_factory=list)
    final_interviewer_feedback: str = ""


class EvaluationReportOut(FinalReportAI):
    id: str
    interview_id: str
    user_id: str
    job_role: str
    interview_type: str
    created_at: datetime
