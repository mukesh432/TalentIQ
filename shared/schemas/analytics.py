from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class WeeklyProgressPoint(BaseModel):
    week_label: str
    average_score: float
    interviews_count: int


class SkillMetric(BaseModel):
    skill_name: str
    score: float
    trend: str = "stable"


class InterviewComparisonItem(BaseModel):
    interview_id: str
    date: datetime
    job_role: str
    interview_type: str
    overall_score: float
    technical_score: float
    communication_score: float


class DashboardAnalytics(BaseModel):
    total_interviews: int = 0
    completed_interviews: int = 0
    average_score: float = 0.0
    highest_score: float = 0.0
    technical_performance: float = 0.0
    hr_performance: float = 0.0
    communication_performance: float = 0.0
    problem_solving_performance: float = 0.0
    recent_interviews: List[InterviewComparisonItem] = Field(default_factory=list)
    weekly_progress: List[WeeklyProgressPoint] = Field(default_factory=list)
    skill_metrics: List[SkillMetric] = Field(default_factory=list)
    recommended_topics: List[str] = Field(default_factory=list)
