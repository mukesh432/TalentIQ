from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ResumeAnalysisAI(BaseModel):
    candidate_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    education: List[str] = Field(default_factory=list)
    technical_skills: List[str] = Field(default_factory=list)
    programming_languages: List[str] = Field(default_factory=list)
    projects: List[str] = Field(default_factory=list)
    internship_experience: List[str] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    work_experience: List[str] = Field(default_factory=list)
    strong_skills: List[str] = Field(default_factory=list)
    weak_areas: List[str] = Field(default_factory=list)
    important_projects: List[str] = Field(default_factory=list)
    missing_technical_concepts: List[str] = Field(default_factory=list)
    likely_interview_questions: List[str] = Field(default_factory=list)
    candidate_summary: str = ""


class ResumeResponse(BaseModel):
    id: str
    user_id: str
    filename: str
    file_type: str
    file_size_bytes: int
    raw_text_preview: str
    analysis: ResumeAnalysisAI
    uploaded_at: datetime


class ResumeSummary(BaseModel):
    id: str
    filename: str
    file_type: str
    technical_skills: List[str] = Field(default_factory=list)
    important_projects: List[str] = Field(default_factory=list)
    uploaded_at: datetime


class ResumeSectionScore(BaseModel):
    section_name: str
    score: float
    max_score: float = 10.0
    evidence: str
    explanation: str


class ResumeQualityReport(BaseModel):
    overall_score: float
    section_scores: List[ResumeSectionScore] = Field(default_factory=list)
    strengths: List[str] = Field(default_factory=list)
    issues: List[str] = Field(default_factory=list)
    methodology_note: str


class ATSCheckItem(BaseModel):
    check_name: str
    status: str  # "pass" | "warning" | "issue"
    detail: str


class ATSCompatibilityReport(BaseModel):
    estimated_score: float
    assessment_label: str
    disclaimer: str
    checks: List[ATSCheckItem] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class ResumeImprovementItem(BaseModel):
    id: str
    section: str
    original_text: str
    suggested_text: str
    reason: str
    metric_prompt: Optional[str] = None


class JobMatchRequest(BaseModel):
    job_description: str = Field(..., min_length=20, max_length=20000)


class JobMatchResult(BaseModel):
    match_score: float
    matched_skills: List[str] = Field(default_factory=list)
    partially_matched_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    relevant_keywords: List[str] = Field(default_factory=list)
    relevant_projects: List[str] = Field(default_factory=list)
    experience_alignment: str
    missing_qualifications: List[str] = Field(default_factory=list)
    suggested_improvements: List[str] = Field(default_factory=list)
    criteria_note: str


class ResumeVersionSaveRequest(BaseModel):
    label: str = Field(default="Revised Draft", min_length=1, max_length=80)
    template: str = Field(default="Software Developer")
    summary: str = Field(default="")
    accepted_improvements: List[Dict[str, Any]] = Field(default_factory=list)


class ResumeExportRequest(BaseModel):
    template: str = Field(default="Software Developer")
    candidate_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    summary: Optional[str] = None
    skills: Optional[List[str]] = None
    experience: Optional[List[str]] = None
    projects: Optional[List[str]] = None
    education: Optional[List[str]] = None
    certifications: Optional[List[str]] = None
    accepted_improvements: List[Dict[str, Any]] = Field(default_factory=list)
