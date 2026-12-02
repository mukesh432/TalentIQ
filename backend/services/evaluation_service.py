import logging
from typing import Any, Dict, List, Optional

from backend.database.connection import get_collection
from backend.database.models import serialize_doc, utc_now
from backend.services.gemini_service import gemini_service

logger = logging.getLogger(__name__)


class EvaluationService:
    """Evaluates individual answers, generates final interview reports, and updates user progress."""

    def evaluate_and_save_answer(
        self,
        user_id: str,
        interview_id: str,
        question_doc: Dict[str, Any],
        answer_text: str,
        input_mode: str,
        speaking_duration_seconds: Optional[float],
        session_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        eval_ai = gemini_service.evaluate_answer(
            question_text=question_doc["question_text"],
            answer_text=answer_text,
            expected_key_points=question_doc.get("expected_key_points", []),
            config=session_config,
            input_mode=input_mode,
            speaking_duration_seconds=speaking_duration_seconds,
        )

        doc = {
            "interview_id": interview_id,
            "user_id": user_id,
            "question_id": question_doc["id"],
            "question_number": question_doc["question_number"],
            "answer_text": answer_text,
            "input_mode": input_mode,
            "speaking_duration_seconds": speaking_duration_seconds,
            **eval_ai.model_dump(),
            "created_at": utc_now(),
        }
        res = get_collection("interview_answers").insert_one(doc)
        doc["_id"] = res.inserted_id
        serialized = serialize_doc(doc)
        assert serialized is not None
        return serialized

    def finalize_interview_report(
        self,
        user_id: str,
        session: Dict[str, Any],
        qa_pairs: List[Dict[str, Any]],
        resume_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        existing = get_collection("evaluation_reports").find_one({"interview_id": session["id"]})
        if existing:
            serialized = serialize_doc(existing)
            assert serialized is not None
            return serialized

        report_ai = gemini_service.generate_final_report(
            session=session,
            qa_pairs=qa_pairs,
            resume_context=resume_context,
        )

        report_doc = {
            "interview_id": session["id"],
            "user_id": user_id,
            "job_role": session["job_role"],
            "interview_type": session["interview_type"],
            **report_ai.model_dump(),
            "created_at": utc_now(),
        }
        res = get_collection("evaluation_reports").insert_one(report_doc)
        report_doc["_id"] = res.inserted_id

        self._update_user_progress(user_id)
        serialized = serialize_doc(report_doc)
        assert serialized is not None
        return serialized

    def _update_user_progress(self, user_id: str) -> None:
        reports = list(get_collection("evaluation_reports").find({"user_id": user_id}))
        total_interviews = get_collection("interviews").count_documents({"user_id": user_id})
        completed_interviews = len(reports)

        if reports:
            avg_score = round(sum(r.get("overall_score", 0.0) for r in reports) / len(reports), 2)
            highest_score = round(max(r.get("overall_score", 0.0) for r in reports), 2)
            avg_tech = round(sum(r.get("technical_knowledge_score", 0.0) for r in reports) / len(reports), 2)
            avg_comm = round(sum(r.get("communication_score", 0.0) for r in reports) / len(reports), 2)
            avg_hr = round(sum(r.get("hr_performance_score", 0.0) for r in reports) / len(reports), 2)
        else:
            avg_score = highest_score = avg_tech = avg_comm = avg_hr = 0.0

        get_collection("user_progress").update_one(
            {"user_id": user_id},
            {
                "$set": {
                    "user_id": user_id,
                    "total_interviews": total_interviews,
                    "completed_interviews": completed_interviews,
                    "average_score": avg_score,
                    "highest_score": highest_score,
                    "technical_performance": avg_tech,
                    "communication_performance": avg_comm,
                    "hr_performance": avg_hr,
                    "updated_at": utc_now(),
                }
            },
            upsert=True,
        )


evaluation_service = EvaluationService()
