from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, EmailStr, Field


class UserPreferences(BaseModel):
    theme: str = Field(default="dark", pattern="^(dark|light)$")
    preferred_language: str = Field(default="English")
    preferred_voice: str = Field(default="Female")
    voice_id: str = Field(default="en-US-AriaNeural")
    accent: str = Field(default="American English")
    speaking_speed: float = Field(default=1.0, ge=0.5, le=2.0)
    pitch: int = Field(default=0, ge=-10, le=10)
    playback_volume: float = Field(default=1.0, ge=0.0, le=1.0)
    auto_play_tts: bool = True
    instant_feedback: bool = True
    speak_feedback: bool = False
    silence_duration_sec: float = Field(default=4.5, ge=3.0, le=8.0)
    silence_threshold: float = Field(default=0.018, ge=0.005, le=0.05)
    max_record_seconds: int = Field(default=120, ge=30, le=300)
    preferred_interview_type: str = Field(default="Mixed")
    default_job_role: str = Field(default="Full Stack Developer")
    default_experience_level: str = Field(default="Fresher")
    preferred_difficulty: str = Field(default="Medium")
    interviewer_personality: str = Field(default="Professional")
    default_duration_minutes: int = Field(default=20, ge=5, le=90)
    default_question_count: int = Field(default=6, ge=2, le=15)
    preferred_technical_subjects: List[str] = Field(default_factory=list)
    preferred_coding_language: str = Field(default="python")
    notify_interview_reminders: bool = False
    notify_practice_reminders: bool = False
    notify_progress_summaries: bool = False
    notify_product_updates: bool = False


class UserProfile(BaseModel):
    id: str
    full_name: str
    email: EmailStr
    target_role: str = "Full Stack Developer"
    experience_level: str = "Fresher"
    skills: List[str] = Field(default_factory=list)
    bio: str = ""
    phone: Optional[str] = None
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None
    education: str = ""
    college: str = ""
    degree: str = ""
    specialization: str = ""
    graduation_year: Optional[int] = Field(default=None, ge=1970, le=2040)
    career_objective: str = ""
    career_interests: List[str] = Field(default_factory=list)
    preferred_job_roles: List[str] = Field(default_factory=list)
    profile_photo_base64: Optional[str] = None
    profile_photo_mime: Optional[str] = None
    preferences: UserPreferences = Field(default_factory=UserPreferences)
    created_at: datetime
    updated_at: datetime


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    target_role: Optional[str] = Field(default=None, max_length=100)
    experience_level: Optional[str] = Field(default=None, max_length=50)
    skills: Optional[List[str]] = None
    bio: Optional[str] = Field(default=None, max_length=500)
    phone: Optional[str] = Field(default=None, max_length=30)
    linkedin_url: Optional[str] = Field(default=None, max_length=200)
    github_url: Optional[str] = Field(default=None, max_length=200)
    education: Optional[str] = Field(default=None, max_length=120)
    college: Optional[str] = Field(default=None, max_length=150)
    degree: Optional[str] = Field(default=None, max_length=120)
    specialization: Optional[str] = Field(default=None, max_length=120)
    graduation_year: Optional[int] = Field(default=None, ge=1970, le=2040)
    career_objective: Optional[str] = Field(default=None, max_length=500)
    career_interests: Optional[List[str]] = None
    preferred_job_roles: Optional[List[str]] = None
    preferences: Optional[UserPreferences] = None
