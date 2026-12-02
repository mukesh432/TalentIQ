from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AI Interview Preparation Platform"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    BACKEND_HOST: str = "127.0.0.1"
    BACKEND_PORT: int = 8000
    FRONTEND_PORT: int = 8501
    BACKEND_URL: str = "http://127.0.0.1:8000"
    CORS_ORIGINS: str = "http://localhost:8501,http://127.0.0.1:8501"

    # Security & JWT
    JWT_SECRET_KEY: str = "dev-insecure-change-me-in-production-32chars"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    RESET_TOKEN_EXPIRE_MINUTES: int = 30

    # MongoDB Atlas
    MONGODB_URI: str = "mongodb://localhost:27017"
    MONGODB_DB_NAME: str = "ai_interview_platform"
    USE_MOCK_DB: bool = False

    # Google Gemini API
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_TEMPERATURE: float = 0.4
    GEMINI_TIMEOUT_SECONDS: int = 45
    MOCK_AI: bool = False

    # Speech & Audio
    TTS_PROVIDER: str = "edge_tts"
    STT_PROVIDER: str = "speech_recognition"
    MAX_AUDIO_UPLOAD_MB: int = 15

    # Resume Upload
    UPLOAD_DIR: str = "uploads"
    MAX_RESUME_SIZE_MB: int = 5

    # SMTP Email
    SMTP_ENABLED: bool = False
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@aiinterviewplatform.local"
    SMTP_USE_TLS: bool = True

    # Coding Sandbox
    CODE_EXEC_TIMEOUT_SECONDS: int = 5

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
