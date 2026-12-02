import logging
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from backend.config import get_settings
from backend.database.connection import close_db, ensure_indexes_if_needed, get_db_health, ping_db
from backend.routes import analytics, arena, auth, feedback, interviews, notes, questions, resume, users

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logger.info("Starting %s (%s)...", settings.APP_NAME, settings.ENVIRONMENT)
    if ping_db(retries=2, base_delay=0.25):
        ensure_indexes_if_needed()
    else:
        logger.warning("Database unreachable on startup; indexes will be ensured automatically when connectivity returns.")
    yield
    close_db()
    logger.info("Backend shutdown complete.")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="Production-style AI-Powered Smart Interview Preparation Platform API",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept", "X-Correlation-ID"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(PyMongoError)
    async def pymongo_exception_handler(request: Request, exc: PyMongoError):
        cid = request.headers.get("X-Correlation-ID") or uuid.uuid4().hex[:8]
        logger.exception("[%s] Database error on %s %s: %s", cid, request.method, request.url.path, type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={
                "detail": (
                    f"Database service is temporarily unavailable [cid: {cid}]. "
                    "Please verify MongoDB Atlas connectivity and try again."
                ),
                "correlation_id": cid,
            },
        )

    @app.exception_handler(Exception)
    async def sanitized_unhandled_exception_handler(request: Request, exc: Exception):
        cid = request.headers.get("X-Correlation-ID") or uuid.uuid4().hex[:8]
        logger.exception("[%s] Unhandled error on %s %s: %s", cid, request.method, request.url.path, exc)
        return JSONResponse(
            status_code=500,
            content={
                "detail": f"Internal error ({type(exc).__name__}) [cid: {cid}]. Please retry or check server logs.",
                "correlation_id": cid,
            },
        )

    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(resume.router)
    app.include_router(interviews.router)
    app.include_router(questions.router)
    app.include_router(analytics.router)
    app.include_router(feedback.router)
    app.include_router(arena.router)
    app.include_router(notes.router)

    @app.get("/health", tags=["Health"])
    def health_check():
        db_health = get_db_health()
        db_ok = bool(db_health.get("connected"))
        return {
            "status": "healthy" if db_ok else "degraded",
            "database_connected": db_ok,
            "database": db_health,
            "mock_ai": settings.MOCK_AI,
            "gemini_model": settings.GEMINI_MODEL,
        }

    return app


app = create_app()
