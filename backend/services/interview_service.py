import asyncio
import logging
import time
from typing import Any, Dict, List, Optional
from bson import ObjectId

from backend.database.connection import get_collection
from backend.database.models import serialize_doc, serialize_docs, utc_now
from backend.services.evaluation_service import evaluation_service
from backend.services.gemini_service import gemini_service
from backend.services.resume_service import resume_service
from backend.services.speech_service import speech_service
from backend.utils.validators import validate_object_id
from shared.schemas.interview import InterviewConfigCreate

logger = logging.getLogger(__name__)


class InterviewService:
    """Conversational, context-aware AI Interview Engine."""

    def _get_resume_context(self, user_id: str, resume_id: Optional[str]) -> Optional[Dict[str, Any]]:
        if resume_id:
            res = resume_service.get_resume(user_id, resume_id)
            if res:
                return res.get("analysis")
        latest = get_collection("resumes").find_one({"user_id": user_id}, sort=[("uploaded_at", -1)])
        if latest:
            return latest.get("analysis")
        return None

    def _build_persona(self, interview_type: str, job_role: str, personality: str = "Professional") -> str:
        tone = f"{personality} " if personality and personality != "Professional" else ""
        if interview_type == "HR":
            return f"Senior {tone}HR Talent Partner interviewing for {job_role}"
        if interview_type == "Behavioral":
            return f"{tone}Engineering Manager conducting a Behavioral Assessment for {job_role}"
        return f"Principal {tone}Technical Interviewer for {job_role}"

    async def start_interview(self, user: Dict[str, Any], config: InterviewConfigCreate) -> Dict[str, Any]:
        user_id = user["id"]
        resume_context = self._get_resume_context(user_id, config.resume_id)
        personality = getattr(config, "interviewer_personality", "Professional") or "Professional"
        persona = self._build_persona(
            config.interview_type.value,
            config.job_role,
            personality,
        )

        first_q = gemini_service.generate_first_question(
            job_role=config.job_role,
            interview_type=config.interview_type.value,
            experience_level=config.experience_level.value,
            difficulty=config.difficulty.value,
            language=config.language.value,
            resume_context=resume_context,
            personality=personality,
        )

        candidate_first_name = (user.get("full_name") or "Candidate").split()[0]
        welcome_message = (
            f"Hello {candidate_first_name}, welcome! I am your AI {persona}. "
            f"Today we will cover {config.total_questions} {config.interview_type.value} questions over {config.duration_minutes} minutes. "
            f"{first_q.interviewer_transition}"
        ).strip()

        session_doc = {
            "user_id": user_id,
            "interview_type": config.interview_type.value,
            "job_role": config.job_role,
            "experience_level": config.experience_level.value,
            "difficulty": config.difficulty.value,
            "duration_minutes": config.duration_minutes,
            "total_questions": config.total_questions,
            "language": config.language.value,
            "voice_gender": config.voice_gender.value,
            "voice_id": config.voice_id,
            "accent": config.accent,
            "speaking_speed": config.speaking_speed,
            "pitch": config.pitch,
            "resume_id": config.resume_id,
            "instant_feedback": config.instant_feedback,
            "status": "in_progress",
            "interviewer_persona": persona,
            "interviewer_personality": personality,
            "welcome_message": welcome_message,
            "closing_statement": None,
            "questions_answered": 0,
            "overall_score": None,
            "started_at": utc_now(),
            "completed_at": None,
        }
        session_res = get_collection("interviews").insert_one(session_doc)
        interview_id = str(session_res.inserted_id)

        spoken_text = f"{welcome_message} {first_q.question_text}"
        audio_b64, audio_mime = await speech_service.synthesize_speech(
            text=spoken_text,
            language=config.language.value,
            voice_gender=config.voice_gender.value,
            voice_id=config.voice_id,
            accent=config.accent,
            speaking_speed=config.speaking_speed,
            pitch=config.pitch,
        )

        q_doc = {
            "interview_id": interview_id,
            "user_id": user_id,
            "question_number": 1,
            "question_text": first_q.question_text,
            "interviewer_transition": welcome_message,
            "question_category": first_q.question_category,
            "difficulty_tag": first_q.difficulty_tag,
            "is_follow_up": False,
            "expected_key_points": first_q.expected_key_points,
            "created_at": utc_now(),
        }
        q_res = get_collection("interview_questions").insert_one(q_doc)
        q_doc["_id"] = q_res.inserted_id
        q_serialized = serialize_doc(q_doc)
        assert q_serialized is not None
        q_serialized["audio_base64"] = audio_b64
        q_serialized["audio_mime_type"] = audio_mime

        session_doc["_id"] = session_res.inserted_id
        session_serialized = serialize_doc(session_doc)
        assert session_serialized is not None
        session_serialized["questions"] = [q_serialized]
        session_serialized["answers"] = []
        return session_serialized

    async def submit_answer(
        self,
        user_id: str,
        interview_id: str,
        question_id: str,
        answer_text: str,
        input_mode: str = "text",
        speaking_duration_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        s_oid = validate_object_id(interview_id, "interview_id")
        q_oid = validate_object_id(question_id, "question_id")

        session_raw = get_collection("interviews").find_one({"_id": s_oid, "user_id": user_id})
        if not session_raw:
            raise KeyError("Interview session not found.")
        if session_raw.get("status") != "in_progress":
            raise ValueError("This interview session has already ended.")

        question_raw = get_collection("interview_questions").find_one(
            {"_id": q_oid, "interview_id": interview_id, "user_id": user_id}
        )
        if not question_raw:
            raise KeyError("Question not found in this interview session.")

        session = serialize_doc(session_raw)
        question = serialize_doc(question_raw)
        assert session is not None and question is not None

        existing_ans = get_collection("interview_answers").find_one(
            {"interview_id": interview_id, "question_id": question_id}
        )
        questions_list_pre = serialize_docs(
            get_collection("interview_questions").find({"interview_id": interview_id}).sort("question_number", 1)
        )
        total_questions = int(session.get("total_questions", 6))

        if existing_ans:
            q_num = int(question.get("question_number", 0))
            next_q_missing = q_num >= len(questions_list_pre) and len(questions_list_pre) < total_questions
            final_completion_missing = len(questions_list_pre) >= total_questions and q_num == len(questions_list_pre)
            if not (next_q_missing or final_completion_missing):
                raise ValueError("An answer has already been submitted for this question.")
            # Recovery path: evaluation was saved in a prior attempt, but next question or completion failed.
            logger.info("Recovering saved answer for interview=%s question=%s without re-saving.", interview_id, question_id)
            evaluation = serialize_doc(existing_ans)
            assert evaluation is not None
        else:
            t_eval = time.perf_counter()
            evaluation = evaluation_service.evaluate_and_save_answer(
                user_id=user_id,
                interview_id=interview_id,
                question_doc=question,
                answer_text=answer_text,
                input_mode=input_mode,
                speaking_duration_seconds=speaking_duration_seconds,
                session_config=session,
            )
            logger.info("Answer evaluated & saved in %dms (interview=%s, q=%s)", round((time.perf_counter() - t_eval) * 1000), interview_id, question_id)

        # Build conversation history for adaptive next question
        questions_list = serialize_docs(
            get_collection("interview_questions").find({"interview_id": interview_id}).sort("question_number", 1)
        )
        answers_list = serialize_docs(
            get_collection("interview_answers").find({"interview_id": interview_id}).sort("question_number", 1)
        )
        questions_answered = len(answers_list)
        ans_by_qid = {a["question_id"]: a for a in answers_list}
        qa_pairs = []
        for q in questions_list:
            ans = ans_by_qid.get(q["id"])
            qa_pairs.append(
                {
                    "question_number": q["question_number"],
                    "question_text": q["question_text"],
                    "answer_text": ans["answer_text"] if ans else "",
                    "evaluation": ans if ans else {},
                }
            )

        resume_context = self._get_resume_context(user_id, session.get("resume_id"))

        # Check if interview should conclude
        if questions_answered >= total_questions:
            get_collection("interviews").update_one(
                {"_id": s_oid},
                {"$set": {"questions_answered": questions_answered}},
            )
            report = await self._complete_session(user_id, s_oid, session, qa_pairs, resume_context)
            closing_audio, closing_mime = None, None
            try:
                closing_audio, closing_mime = await asyncio.wait_for(
                    speech_service.synthesize_speech(
                        text=report["closing_statement"],
                        language=session.get("language", "English"),
                        voice_gender=session.get("voice_gender", "Female"),
                        voice_id=session.get("voice_id"),
                        accent=session.get("accent"),
                        speaking_speed=float(session.get("speaking_speed", 1.0)),
                        pitch=int(session.get("pitch", 0)),
                    ),
                    timeout=3.5,
                )
            except Exception as exc:
                logger.warning("Closing TTS skipped (%s).", type(exc).__name__)
            return {
                "interview_id": interview_id,
                "status": "completed",
                "evaluation": evaluation,
                "next_question": None,
                "closing_statement": report["closing_statement"],
                "closing_audio_base64": closing_audio,
                "closing_audio_mime_type": closing_mime,
                "questions_answered": questions_answered,
                "total_questions": total_questions,
            }

        # Generate adaptive next question
        t_nq = time.perf_counter()
        next_q_ai = gemini_service.generate_next_question(
            conversation_history=qa_pairs,
            last_evaluation=evaluation,
            config=session,
            resume_context=resume_context,
            questions_asked_count=len(questions_list),
            total_questions=total_questions,
        )
        logger.info("Next question generated in %dms (interview=%s)", round((time.perf_counter() - t_nq) * 1000), interview_id)

        spoken_next = f"{next_q_ai.interviewer_transition} {next_q_ai.question_text}".strip()
        audio_b64, audio_mime = None, None
        try:
            audio_b64, audio_mime = await asyncio.wait_for(
                speech_service.synthesize_speech(
                    text=spoken_next,
                    language=session.get("language", "English"),
                    voice_gender=session.get("voice_gender", "Female"),
                    voice_id=session.get("voice_id"),
                    accent=session.get("accent"),
                    speaking_speed=float(session.get("speaking_speed", 1.0)),
                    pitch=int(session.get("pitch", 0)),
                ),
                timeout=3.5,
            )
        except Exception as exc:
            logger.warning("Next-question TTS skipped (%s).", type(exc).__name__)

        next_q_doc = {
            "interview_id": interview_id,
            "user_id": user_id,
            "question_number": len(questions_list) + 1,
            "question_text": next_q_ai.question_text,
            "interviewer_transition": next_q_ai.interviewer_transition,
            "question_category": next_q_ai.question_category,
            "difficulty_tag": next_q_ai.difficulty_tag,
            "is_follow_up": next_q_ai.is_follow_up,
            "expected_key_points": next_q_ai.expected_key_points,
            "created_at": utc_now(),
        }
        nq_res = get_collection("interview_questions").insert_one(next_q_doc)
        next_q_doc["_id"] = nq_res.inserted_id
        nq_serialized = serialize_doc(next_q_doc)
        assert nq_serialized is not None
        nq_serialized["audio_base64"] = audio_b64
        nq_serialized["audio_mime_type"] = audio_mime

        # Advance questions_answered atomically ONLY after next_question is persisted
        get_collection("interviews").update_one(
            {"_id": s_oid},
            {"$set": {"questions_answered": questions_answered}},
        )

        return {
            "interview_id": interview_id,
            "status": "in_progress",
            "evaluation": evaluation,
            "next_question": nq_serialized,
            "closing_statement": None,
            "closing_audio_base64": None,
            "closing_audio_mime_type": None,
            "questions_answered": questions_answered,
            "total_questions": total_questions,
        }

    async def end_interview(self, user_id: str, interview_id: str) -> Dict[str, Any]:
        s_oid = validate_object_id(interview_id, "interview_id")
        session_raw = get_collection("interviews").find_one({"_id": s_oid, "user_id": user_id})
        if not session_raw:
            raise KeyError("Interview session not found.")
        session = serialize_doc(session_raw)
        assert session is not None

        if session.get("status") == "completed":
            existing_report = get_collection("evaluation_reports").find_one({"interview_id": interview_id})
            return {
                "interview_id": interview_id,
                "status": "completed",
                "closing_statement": session.get("closing_statement"),
                "report": serialize_doc(existing_report),
            }

        questions_list = serialize_docs(
            get_collection("interview_questions").find({"interview_id": interview_id}).sort("question_number", 1)
        )
        answers_list = serialize_docs(
            get_collection("interview_answers").find({"interview_id": interview_id}).sort("question_number", 1)
        )
        ans_by_qid = {a["question_id"]: a for a in answers_list}
        qa_pairs = [
            {
                "question_number": q["question_number"],
                "question_text": q["question_text"],
                "answer_text": ans_by_qid[q["id"]]["answer_text"] if q["id"] in ans_by_qid else "(No answer submitted)",
                "evaluation": ans_by_qid.get(q["id"], {"score": 0.0}),
            }
            for q in questions_list
        ]

        resume_context = self._get_resume_context(user_id, session.get("resume_id"))
        result = await self._complete_session(user_id, s_oid, session, qa_pairs, resume_context)
        return result

    async def _complete_session(
        self,
        user_id: str,
        s_oid: ObjectId,
        session: Dict[str, Any],
        qa_pairs: List[Dict[str, Any]],
        resume_context: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        report = evaluation_service.finalize_interview_report(
            user_id=user_id,
            session=session,
            qa_pairs=qa_pairs,
            resume_context=resume_context,
        )
        closing_stmt = gemini_service.generate_closing_statement(
            job_role=session.get("job_role", "Developer"),
            language=session.get("language", "English"),
            overall_score=float(report.get("overall_score", 0.0)),
        )
        get_collection("interviews").update_one(
            {"_id": s_oid},
            {
                "$set": {
                    "status": "completed",
                    "closing_statement": closing_stmt,
                    "overall_score": report.get("overall_score", 0.0),
                    "completed_at": utc_now(),
                }
            },
        )
        return {
            "interview_id": session["id"],
            "status": "completed",
            "closing_statement": closing_stmt,
            "report": report,
        }

    def list_interviews(self, user_id: str) -> List[Dict[str, Any]]:
        cursor = get_collection("interviews").find({"user_id": user_id}).sort("started_at", -1)
        return serialize_docs(cursor)

    def get_interview_detail(self, user_id: str, interview_id: str) -> Optional[Dict[str, Any]]:
        s_oid = validate_object_id(interview_id, "interview_id")
        doc = get_collection("interviews").find_one({"_id": s_oid, "user_id": user_id})
        if not doc:
            return None
        serialized = serialize_doc(doc)
        assert serialized is not None
        serialized["questions"] = serialize_docs(
            get_collection("interview_questions").find({"interview_id": interview_id}).sort("question_number", 1)
        )
        serialized["answers"] = serialize_docs(
            get_collection("interview_answers").find({"interview_id": interview_id}).sort("question_number", 1)
        )
        return serialized

    def delete_interview(self, user_id: str, interview_id: str) -> bool:
        s_oid = validate_object_id(interview_id, "interview_id")
        res = get_collection("interviews").delete_one({"_id": s_oid, "user_id": user_id})
        if res.deleted_count == 0:
            return False
        get_collection("interview_questions").delete_many({"interview_id": interview_id, "user_id": user_id})
        get_collection("interview_answers").delete_many({"interview_id": interview_id, "user_id": user_id})
        get_collection("evaluation_reports").delete_many({"interview_id": interview_id, "user_id": user_id})
        evaluation_service._update_user_progress(user_id)
        return True


interview_service = InterviewService()
