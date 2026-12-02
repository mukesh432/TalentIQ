from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import logging
import uuid
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from backend.database.connection import get_collection
from backend.database.models import serialize_docs, utc_now
from backend.services.gemini_service import gemini_service
from backend.services.resume_service import resume_service

logger = logging.getLogger(__name__)


class _AIInsightsOut(BaseModel):
    focus_areas: List[str] = Field(default_factory=list)
    strong_topics: List[str] = Field(default_factory=list)
    revision_priorities: List[str] = Field(default_factory=list)
    recommended_next_practice: List[str] = Field(default_factory=list)
    summary_note: str = ""


def _parse_dt(val: Any) -> Optional[datetime]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(val).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _in_range(val: Any, start_dt: Optional[datetime], end_dt: Optional[datetime]) -> bool:
    if start_dt is None and end_dt is None:
        return True
    dt = _parse_dt(val)
    if dt is None:
        return False
    if start_dt and dt < start_dt:
        return False
    if end_dt and dt > end_dt:
        return False
    return True


class UnifiedAnalyticsService:
    """Aggregates real user-owned metrics across Interviews, Coding, Practice Arena, Notes, and Resume."""

    def _resolve_range(
        self, days: Optional[int], start_date: Optional[str], end_date: Optional[str]
    ) -> tuple[Optional[datetime], Optional[datetime]]:
        now = datetime.now(timezone.utc)
        if days and days > 0:
            return now - timedelta(days=days), now
        s_dt = _parse_dt(f"{start_date}T00:00:00+00:00") if start_date else None
        e_dt = _parse_dt(f"{end_date}T23:59:59+00:00") if end_date else None
        return s_dt, e_dt

    def get_unified_analytics(
        self,
        user_id: str,
        days: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        s_dt, e_dt = self._resolve_range(days, start_date, end_date)

        # 1. Interviews & Reports
        reports_all = serialize_docs(get_collection("evaluation_reports").find({"user_id": user_id}).sort("created_at", 1))
        reports = [r for r in reports_all if _in_range(r.get("created_at"), s_dt, e_dt)]
        answers_all = serialize_docs(get_collection("interview_answers").find({"user_id": user_id}))
        answers = [a for a in answers_all if _in_range(a.get("created_at"), s_dt, e_dt)]

        # 2. Coding
        coding_all = serialize_docs(get_collection("coding_submissions").find({"user_id": user_id}).sort("submitted_at", 1))
        coding_subs = [c for c in coding_all if _in_range(c.get("submitted_at"), s_dt, e_dt)]

        # 3. Practice Arena & Notes-to-Quiz (shared arena_attempts collection)
        attempts_all = serialize_docs(get_collection("arena_attempts").find({"user_id": user_id}).sort("started_at", 1))
        attempts = [a for a in attempts_all if _in_range(a.get("started_at"), s_dt, e_dt)]
        arena_only = [a for a in attempts if not a.get("source_document_id")]
        notes_attempts = [a for a in attempts if a.get("source_document_id")]

        # 4. Study Documents (Notes)
        docs_all = serialize_docs(get_collection("study_documents").find({"user_id": user_id}).sort("uploaded_at", 1))
        study_docs = [d for d in docs_all if _in_range(d.get("uploaded_at"), s_dt, e_dt)]

        # 5. Resumes
        resumes_all = serialize_docs(get_collection("resumes").find({"user_id": user_id}).sort("uploaded_at", 1))
        resumes = [r for r in resumes_all if _in_range(r.get("uploaded_at"), s_dt, e_dt)]

        # ── Interview Metrics ──
        int_cnt = len(reports)
        int_avg = round(sum(float(r.get("overall_score", 0)) for r in reports) / int_cnt, 1) if int_cnt else None
        hr_avg = round(sum(float(r.get("hr_performance_score", 0)) for r in reports) / int_cnt, 1) if int_cnt else None
        tech_avg = round(sum(float(r.get("technical_knowledge_score", 0)) for r in reports) / int_cnt, 1) if int_cnt else None
        comm_avg = round(sum(float(r.get("communication_score", 0)) for r in reports) / int_cnt, 1) if int_cnt else None
        conf_counts: Dict[str, int] = defaultdict(int)
        for a in answers:
            ci = a.get("confidence_indicator")
            if ci:
                conf_counts[str(ci)] += 1
        int_trend = [
            {"date": str(r.get("created_at", ""))[:10], "score": round(float(r.get("overall_score", 0)), 1), "role": r.get("job_role", "")}
            for r in reports
        ]

        # ── Coding Metrics ──
        c_attempted = len(coding_subs)
        c_solved_pids = {c["problem_id"] for c in coding_subs if c.get("all_passed")}
        c_solved_runs = sum(1 for c in coding_subs if c.get("all_passed"))
        c_rate = round((c_solved_runs / c_attempted) * 100.0, 1) if c_attempted else None
        c_by_diff: Dict[str, Dict[str, int]] = {}
        c_by_topic: Dict[str, Dict[str, int]] = {}
        c_by_lang: Dict[str, int] = defaultdict(int)
        c_errors: Dict[str, int] = defaultdict(int)
        c_trend = []
        for c in coding_subs:
            d = c.get("difficulty", "Medium")
            t = c.get("topic", "Arrays")
            c_by_diff.setdefault(d, {"attempted": 0, "solved": 0})
            c_by_diff[d]["attempted"] += 1
            c_by_topic.setdefault(t, {"attempted": 0, "solved": 0})
            c_by_topic[t]["attempted"] += 1
            if c.get("all_passed"):
                c_by_diff[d]["solved"] += 1
                c_by_topic[t]["solved"] += 1
            c_by_lang[str(c.get("language", "python"))] += 1
            for r in c.get("results", []):
                err = str(r.get("error") or "").lower()
                if err:
                    if "time limit" in err:
                        c_errors["Timeout"] += 1
                    elif "compilation" in err:
                        c_errors["Compilation Error"] += 1
                    else:
                        c_errors["Runtime Error"] += 1
                elif not r.get("passed"):
                    c_errors["Wrong Output"] += 1
            c_trend.append({
                "date": str(c.get("submitted_at", ""))[:10],
                "pass_pct": round((c.get("passed_cases", 0) / max(1, c.get("total_cases", 1))) * 100.0, 1),
            })

        # ── Arena Metrics ──
        arena_done = [a for a in arena_only if a.get("status") == "completed" and a.get("results")]
        a_pcts = [float(a["results"].get("percentage", 0)) for a in arena_done]
        a_avg = round(sum(a_pcts) / len(a_pcts), 1) if a_pcts else None
        a_by_subj: Dict[str, List[float]] = defaultdict(list)
        a_by_topic: Dict[str, Dict[str, float]] = {}
        a_by_diff: Dict[str, Dict[str, float]] = {}
        a_by_fmt: Dict[str, Dict[str, float]] = {}
        a_modes: Dict[str, List[float]] = defaultdict(list)
        for a in arena_done:
            pct = float(a["results"].get("percentage", 0))
            a_by_subj[a.get("subject", "General")].append(pct)
            a_modes[a.get("mode", "learning")].append(pct)
            for tp, vals in (a["results"].get("topic_breakdown") or {}).items():
                a_by_topic.setdefault(tp, {"score": 0.0, "max": 0.0})
                a_by_topic[tp]["score"] += float(vals.get("score", 0))
                a_by_topic[tp]["max"] += float(vals.get("max", 0))
            for df, vals in (a["results"].get("difficulty_breakdown") or {}).items():
                a_by_diff.setdefault(df, {"score": 0.0, "max": 0.0})
                a_by_diff[df]["score"] += float(vals.get("score", 0))
                a_by_diff[df]["max"] += float(vals.get("max", 0))
            for qr in a["results"].get("question_results") or []:
                qt = qr.get("question_type", "single_mcq")
                a_by_fmt.setdefault(qt, {"score": 0.0, "max": 0.0})
                a_by_fmt[qt]["score"] += max(0.0, float(qr.get("score", 0)))
                a_by_fmt[qt]["max"] += float(qr.get("max_score", 1))

        subj_avgs = {k: round(sum(v) / len(v), 1) for k, v in a_by_subj.items()}
        weak_subjs = [k for k, v in subj_avgs.items() if v < 65.0]
        strong_subjs = [k for k, v in subj_avgs.items() if v >= 75.0]

        # ── Resume Metrics ──
        r_count = len(resumes)
        latest_q_score = None
        latest_ats_score = None
        versions_saved = sum(len(r.get("versions", [])) for r in resumes)
        accepted_imps = sum(
            len(v.get("accepted_improvements", []))
            for r in resumes for v in r.get("versions", [])
        )
        if resumes:
            last_r = resumes[-1]
            raw_t = last_r.get("raw_text", "") or last_r.get("raw_text_preview", "")
            q_rep = resume_service.compute_quality_report(raw_t, last_r.get("analysis", {}))
            ats_rep = resume_service.compute_ats_assessment(raw_t, last_r.get("file_type", "pdf"), last_r.get("analysis", {}))
            latest_q_score = q_rep["overall_score"]
            latest_ats_score = ats_rep["estimated_score"]

        # ── Notes-to-Quiz Metrics ──
        notes_done = [a for a in notes_attempts if a.get("status") == "completed" and a.get("results")]
        n_chap_perf: Dict[str, Dict[str, float]] = {}
        for a in notes_done:
            for qr in a["results"].get("question_results") or []:
                ch = "Notes Section"
                for q_obj in a.get("questions", []):
                    if q_obj["id"] == qr["question_id"]:
                        ch = q_obj.get("chapter", ch)
                        break
                n_chap_perf.setdefault(ch, {"score": 0.0, "max": 0.0})
                n_chap_perf[ch]["score"] += max(0.0, float(qr.get("score", 0)))
                n_chap_perf[ch]["max"] += float(qr.get("max_score", 1))

        activity_dist = {
            "Interviews": int_cnt,
            "Coding": c_attempted,
            "Practice Arena": len(arena_done),
            "Notes Quizzes": len(notes_done),
            "Resumes": r_count,
        }

        return {
            "overview": {
                "interviews_completed": int_cnt,
                "coding_attempted": c_attempted,
                "coding_solved": len(c_solved_pids),
                "practice_assessments_completed": len(arena_done),
                "average_practice_score": a_avg,
                "resume_analyses_completed": r_count,
                "notes_quizzes_completed": len(notes_done),
                "total_activity": sum(activity_dist.values()),
            },
            "interview_analytics": {
                "overall_avg": int_avg,
                "hr_avg": hr_avg,
                "technical_avg": tech_avg,
                "communication_avg": comm_avg,
                "confidence_indicators": dict(conf_counts),
                "trend": int_trend,
            },
            "coding_analytics": {
                "attempted": c_attempted,
                "solved_unique": len(c_solved_pids),
                "success_rate": c_rate,
                "by_difficulty": c_by_diff,
                "by_topic": c_by_topic,
                "by_language": dict(c_by_lang),
                "error_categories": dict(c_errors),
                "trend": c_trend,
            },
            "arena_analytics": {
                "completed": len(arena_done),
                "average_score": a_avg,
                "subject_averages": subj_avgs,
                "topic_accuracy": a_by_topic,
                "difficulty_performance": a_by_diff,
                "format_performance": a_by_fmt,
                "learning_vs_exam": {k: round(sum(v) / len(v), 1) for k, v in a_modes.items()},
                "weak_subjects": weak_subjs,
                "strong_subjects": strong_subjs,
            },
            "resume_analytics": {
                "analyses_completed": r_count,
                "latest_quality_score": latest_q_score,
                "latest_ats_score": latest_ats_score,
                "versions_saved": versions_saved,
                "accepted_improvements": accepted_imps,
                "methodology_note": "Quality & estimated ATS scores use TalentIQ's deterministic rubric.",
            },
            "notes_analytics": {
                "documents_uploaded": len(study_docs),
                "quizzes_generated": len(notes_attempts),
                "quizzes_completed": len(notes_done),
                "chapter_performance": n_chap_perf,
            },
            "activity_distribution": activity_dist,
        }

    # ── AI Insights (with Deterministic Fallback) ──────────────────────────
    def generate_ai_insights(self, unified: Dict[str, Any]) -> Dict[str, Any]:
        ov = unified["overview"]
        if ov["total_activity"] == 0:
            return {
                "focus_areas": [],
                "strong_topics": [],
                "revision_priorities": ["Upload a resume or complete your first interview/quiz to unlock insights."],
                "recommended_next_practice": ["Start with a 5-question Learning Mode quiz in AI Practice Arena."],
                "summary_note": "No activity recorded in the selected date range yet.",
                "source": "deterministic",
            }

        if not gemini_service.is_mock:
            try:
                compact = {
                    "overview": ov,
                    "interview_avgs": {k: v for k, v in unified["interview_analytics"].items() if k != "trend"},
                    "coding": {k: v for k, v in unified["coding_analytics"].items() if k != "trend"},
                    "arena": unified["arena_analytics"],
                }
                sys_inst = (
                    "You are a career coach analyzing real candidate metrics. "
                    "Never invent numbers or topics not present in the provided JSON."
                )
                res = gemini_service._generate_structured(
                    f"Metrics JSON:\n{json.dumps(compact)}\nProvide actionable insights.",
                    _AIInsightsOut,
                    sys_inst,
                    temperature=0.25,
                )
                return {**res.model_dump(), "source": "gemini"}
            except Exception as exc:
                logger.warning("Gemini insights fallback triggered: %s", exc)

        # Deterministic metric-grounded fallback
        focus: List[str] = list(unified["arena_analytics"].get("weak_subjects", []))
        strong: List[str] = list(unified["arena_analytics"].get("strong_subjects", []))
        ia = unified["interview_analytics"]
        if ia.get("hr_avg") is not None and ia["hr_avg"] < 70:
            focus.append("HR & Behavioral Delivery")
        if ia.get("technical_avg") is not None and ia["technical_avg"] < 70:
            focus.append("Technical Depth")
        ca = unified["coding_analytics"]
        if ca.get("success_rate") is not None and ca["success_rate"] < 65:
            focus.append("Coding Edge-Case Validation")

        recs = [f"Practice {f}" for f in focus[:3]] or ["Take a Medium/Hard Mixed Mock Interview"]
        return {
            "focus_areas": focus,
            "strong_topics": strong,
            "revision_priorities": recs,
            "recommended_next_practice": recs,
            "summary_note": f"Computed directly from {ov['total_activity']} recorded preparation activities.",
            "source": "deterministic",
        }

    # ── Preparation Plan (Persisted in dedicated `prep_plans` collection) ──
    def get_prep_plan(self, user_id: str, unified: Dict[str, Any]) -> List[Dict[str, Any]]:
        col = get_collection("prep_plans")
        doc = col.find_one({"user_id": user_id})
        if doc and doc.get("tasks"):
            return doc["tasks"]

        tasks: List[Dict[str, Any]] = []
        for ws in unified["arena_analytics"].get("weak_subjects", [])[:3]:
            tasks.append({"id": uuid.uuid4().hex[:8], "topic": ws, "practice_type": "AI Practice Arena", "priority": "High", "completed": False})
        if unified["overview"]["interviews_completed"] == 0:
            tasks.append({"id": uuid.uuid4().hex[:8], "topic": "Mock Interview Baseline", "practice_type": "Live Interview", "priority": "High", "completed": False})
        if unified["overview"]["coding_attempted"] == 0:
            tasks.append({"id": uuid.uuid4().hex[:8], "topic": "Arrays & Hashing", "practice_type": "Coding Lab", "priority": "Medium", "completed": False})
        if unified["overview"]["resume_analyses_completed"] == 0:
            tasks.append({"id": uuid.uuid4().hex[:8], "topic": "Resume Review", "practice_type": "Resume Studio", "priority": "Medium", "completed": False})
        if not tasks:
            tasks.append({"id": uuid.uuid4().hex[:8], "topic": "Hard Mixed Assessment", "practice_type": "AI Practice Arena", "priority": "Low", "completed": False})

        col.update_one(
            {"user_id": user_id},
            {"$set": {"user_id": user_id, "tasks": tasks, "updated_at": utc_now()}},
            upsert=True,
        )
        return tasks

    def toggle_plan_task(self, user_id: str, task_id: str, completed: bool) -> List[Dict[str, Any]]:
        col = get_collection("prep_plans")
        doc = col.find_one({"user_id": user_id})
        if not doc:
            raise KeyError("Preparation plan not found.")
        tasks = doc.get("tasks", [])
        found = False
        for t in tasks:
            if t["id"] == task_id:
                t["completed"] = completed
                found = True
        if not found:
            raise KeyError("Task not found.")
        col.update_one({"user_id": user_id}, {"$set": {"tasks": tasks, "updated_at": utc_now()}})
        return tasks


unified_analytics_service = UnifiedAnalyticsService()
