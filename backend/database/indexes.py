import logging
from pymongo import ASCENDING, DESCENDING
from backend.database.connection import get_db

logger = logging.getLogger(__name__)


def ensure_indexes() -> None:
    """Create indexes across all MongoDB collections for performance and integrity."""
    db = get_db()
    try:
        # users
        db["users"].create_index([("email", ASCENDING)], unique=True, name="idx_users_email_unique")
        db["users"].create_index([("created_at", DESCENDING)], name="idx_users_created_at")

        # password_resets
        db["password_resets"].create_index([("token", ASCENDING)], unique=True, name="idx_resets_token")
        db["password_resets"].create_index([("user_id", ASCENDING)], name="idx_resets_user")

        # revoked_tokens — TTL index: auto-expire records 3 hours after revocation
        # JWT expiry is 120 min; 10800s (3h) gives a safe buffer before cleanup.
        # No data migration needed — existing docs carry a valid revoked_at datetime.
        db["revoked_tokens"].create_index(
            [("revoked_at", ASCENDING)],
            expireAfterSeconds=10800,
            name="idx_revoked_tokens_ttl",
        )
        db["revoked_tokens"].create_index([("token", ASCENDING)], name="idx_revoked_tokens_token")

        # resumes
        db["resumes"].create_index([("user_id", ASCENDING), ("uploaded_at", DESCENDING)], name="idx_resumes_user_date")

        # interviews
        db["interviews"].create_index(
            [("user_id", ASCENDING), ("started_at", DESCENDING)],
            name="idx_interviews_user_date",
        )
        db["interviews"].create_index([("user_id", ASCENDING), ("status", ASCENDING)], name="idx_interviews_user_status")

        # interview_questions
        db["interview_questions"].create_index(
            [("interview_id", ASCENDING), ("question_number", ASCENDING)],
            name="idx_questions_interview_num",
        )
        db["interview_questions"].create_index([("user_id", ASCENDING)], name="idx_questions_user")

        # interview_answers
        db["interview_answers"].create_index(
            [("interview_id", ASCENDING), ("created_at", ASCENDING)],
            name="idx_answers_interview_date",
        )
        db["interview_answers"].create_index([("user_id", ASCENDING)], name="idx_answers_user")

        # evaluation_reports
        db["evaluation_reports"].create_index([("interview_id", ASCENDING)], unique=True, name="idx_reports_interview")
        db["evaluation_reports"].create_index(
            [("user_id", ASCENDING), ("created_at", DESCENDING)],
            name="idx_reports_user_date",
        )

        # user_progress
        db["user_progress"].create_index([("user_id", ASCENDING)], unique=True, name="idx_progress_user")

        # coding_problems & coding_submissions
        db["coding_problems"].create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], name="idx_coding_prob_user")
        db["coding_submissions"].create_index(
            [("user_id", ASCENDING), ("problem_id", ASCENDING)],
            name="idx_coding_sub_user_prob",
        )
        db["coding_submissions"].create_index(
            [("user_id", ASCENDING), ("submitted_at", DESCENDING)],
            name="idx_coding_sub_user_date",
        )

        # arena_attempts
        db["arena_attempts"].create_index(
            [("user_id", ASCENDING), ("started_at", DESCENDING)],
            name="idx_arena_attempts_user_date",
        )

        # study_documents
        db["study_documents"].create_index(
            [("user_id", ASCENDING), ("uploaded_at", DESCENDING)],
            name="idx_study_docs_user_date",
        )

        # prep_plans
        db["prep_plans"].create_index([("user_id", ASCENDING)], unique=True, name="idx_prep_plans_user")

        # generated_reports
        db["generated_reports"].create_index(
            [("user_id", ASCENDING), ("generated_at", DESCENDING)],
            name="idx_generated_reports_user_date",
        )

        logger.info("MongoDB indexes ensured successfully.")
    except Exception as exc:
        logger.warning("Failed to ensure some MongoDB indexes: %s", exc)
