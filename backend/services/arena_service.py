from datetime import timezone
import json
import logging
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field

from backend.database.connection import get_collection
from backend.database.models import serialize_doc, serialize_docs, utc_now
from backend.services.coding_service import coding_service
from backend.services.gemini_service import gemini_service
from backend.utils.validators import validate_object_id
from shared.schemas.arena import ArenaQuizConfig
from shared.schemas.coding import CodingLanguage, TestCaseItem

logger = logging.getLogger(__name__)

SUBJECT_LIBRARY: Dict[str, List[str]] = {
    "Programming": ["Java", "C++", "Python", "JavaScript"],
    "Computer Science": [
        "DSA", "DBMS", "SQL", "Operating Systems",
        "Computer Networks", "OOP", "Software Engineering",
    ],
    "AI & Data Science": [
        "Artificial Intelligence", "Machine Learning", "Deep Learning", "Data Science",
    ],
    "Web Development": ["HTML", "CSS", "JavaScript"],
    "Other": ["Aptitude", "Logical Reasoning", "General CS Fundamentals", "Custom Subject"],
}

ALL_FORMATS = [
    "single_mcq",
    "multi_mcq",
    "fill_blank",
    "matching",
    "true_false",
    "descriptive",
    "coding",
    "debugging",
]


class _GeneratedQuestionListAI(BaseModel):
    questions: List[Dict[str, Any]] = Field(default_factory=list)


class _DescriptiveEvalAI(BaseModel):
    score: float = Field(default=0.0, ge=0.0, le=1.0)
    feedback: str = ""
    key_points_hit: List[str] = Field(default_factory=list)
    missing_points: List[str] = Field(default_factory=list)


def _norm(val: Any) -> str:
    return re.sub(r"\s+", " ", str(val or "").strip().lower())


class ArenaService:
    """AI Practice Arena generation, autosave, multi-format evaluation, and analytics."""

    def get_catalog(self) -> Dict[str, Any]:
        return {
            "subjects": SUBJECT_LIBRARY,
            "formats": [
                {"id": "single_mcq", "label": "Single-Correct MCQ"},
                {"id": "multi_mcq", "label": "Multiple-Select MCQ"},
                {"id": "fill_blank", "label": "Fill in the Blanks"},
                {"id": "matching", "label": "Matching Pairs"},
                {"id": "true_false", "label": "True / False"},
                {"id": "descriptive", "label": "Descriptive Answer"},
                {"id": "coding", "label": "Coding Challenge"},
                {"id": "debugging", "label": "Debugging Challenge"},
            ],
        }

    # ── Question Generation & Validation ───────────────────────────────────
    def _build_questions(self, cfg: ArenaQuizConfig) -> List[Dict[str, Any]]:
        formats = cfg.question_formats or ["mixed"]
        if "mixed" in formats or not formats:
            target_formats = [ALL_FORMATS[i % len(ALL_FORMATS)] for i in range(cfg.num_questions)]
        else:
            valid = [f for f in formats if f in ALL_FORMATS] or ["single_mcq"]
            target_formats = [valid[i % len(valid)] for i in range(cfg.num_questions)]

        if not gemini_service.is_mock:
            try:
                ai_qs = self._generate_with_gemini(cfg, target_formats)
                if len(ai_qs) >= cfg.num_questions:
                    return ai_qs[: cfg.num_questions]
            except Exception as exc:
                logger.warning("Gemini Arena generation fallback triggered: %s", exc)

        return [
            self._deterministic_question(i + 1, fmt, cfg)
            for i, fmt in enumerate(target_formats)
        ]

    def _generate_with_gemini(self, cfg: ArenaQuizConfig, target_formats: List[str]) -> List[Dict[str, Any]]:
        sys_inst = (
            "You are an expert technical assessment author. Generate unique, unambiguous questions "
            "matching the exact requested formats. Never invent factual errors. "
            "For coding/debugging questions, provide stdin/stdout test_cases."
        )
        prompt = (
            f"Subject: {cfg.subject}\nTopic: {cfg.topic}\nDifficulty: {cfg.difficulty}\n"
            f"Language (for coding/debugging): {cfg.programming_language}\n"
            f"Generate {len(target_formats)} questions with types in order: {json.dumps(target_formats)}.\n"
            "Each item must be a JSON object with keys: question_type, question_text, topic, difficulty, "
            "options (list, for single_mcq/multi_mcq), correct_answer (str or list[str]), "
            "accepted_answers (list[str], for fill_blank), left_items/right_items/correct_pairs (dict, for matching), "
            "rubric_keywords (list[str], for descriptive), starter_code & test_cases (list of {input_data, expected_output}, "
            "for coding/debugging), explanation, concept_tag."
        )
        res = gemini_service._generate_structured(prompt, _GeneratedQuestionListAI, sys_inst, temperature=0.35)
        validated: List[Dict[str, Any]] = []
        seen_texts = set()
        for idx, raw in enumerate(res.questions):
            qtype = raw.get("question_type", target_formats[idx % len(target_formats)])
            qtext = str(raw.get("question_text", "")).strip()
            if not qtext or qtext in seen_texts or qtype not in ALL_FORMATS:
                continue
            seen_texts.add(qtext)
            raw["id"] = f"aq_{uuid.uuid4().hex[:8]}"
            raw["question_number"] = len(validated) + 1
            raw.setdefault("topic", cfg.topic)
            raw.setdefault("difficulty", cfg.difficulty)
            raw.setdefault("explanation", "Review the core concept and test edge cases.")
            raw.setdefault("concept_tag", cfg.topic)
            if qtype in ("coding", "debugging") and not raw.get("test_cases"):
                continue
            validated.append(raw)
        return validated

    def _deterministic_question(self, idx: int, qtype: str, cfg: ArenaQuizConfig) -> Dict[str, Any]:
        subj = cfg.subject
        topic = cfg.topic or subj
        qid = f"aq_{idx}_{uuid.uuid4().hex[:6]}"
        base = {
            "id": qid,
            "question_number": idx,
            "question_type": qtype,
            "topic": topic,
            "difficulty": cfg.difficulty,
            "concept_tag": f"{subj} • {topic}",
        }

        if qtype == "single_mcq":
            return {
                **base,
                "question_text": f"[{subj} — {topic}] (Q{idx}) Which property best characterizes optimal algorithmic/system design in {topic}?",
                "options": [
                    "Minimizing time and space complexity while preserving correctness",
                    "Ignoring input validation to save CPU cycles",
                    "Hardcoding outputs for sample cases only",
                    "Duplicating mutable global state across modules",
                ],
                "correct_answer": "Minimizing time and space complexity while preserving correctness",
                "explanation": "Optimal solutions balance time/space efficiency with strict correctness across all edge cases.",
                "option_feedback": {
                    "Ignoring input validation to save CPU cycles": "Skipping validation causes security and runtime failures.",
                    "Hardcoding outputs for sample cases only": "Hardcoding fails hidden/general test cases.",
                    "Duplicating mutable global state across modules": "Shared mutable state introduces race conditions and bugs.",
                },
            }

        if qtype == "multi_mcq":
            return {
                **base,
                "question_text": f"[{subj} — {topic}] (Q{idx}) Select ALL practices that improve reliability and maintainability:",
                "options": [
                    "Handling boundary and empty-input edge cases",
                    "Writing modular, single-responsibility functions",
                    "Using meaningful variable and function names",
                    "Suppressing all exceptions silently without logging",
                ],
                "correct_answer": [
                    "Handling boundary and empty-input edge cases",
                    "Writing modular, single-responsibility functions",
                    "Using meaningful variable and function names",
                ],
                "explanation": "Boundary checks, modularity, and clear naming improve reliability; silent exception swallowing hides defects.",
            }

        if qtype == "fill_blank":
            return {
                **base,
                "question_text": f"[{subj} — {topic}] (Q{idx}) Complete the statement: Binary search on a sorted array of size n runs in O(____) worst-case time.",
                "accepted_answers": ["log n", "log(n)", "log2(n)", "log n"],
                "correct_answer": "log n",
                "explanation": "Binary search halves the search interval at each step, yielding O(log n) time.",
            }

        if qtype == "matching":
            return {
                **base,
                "question_text": f"[{subj} — {topic}] (Q{idx}) Match each data structure / concept to its primary lookup or ordering property:",
                "left_items": ["Hash Map", "Stack", "Queue"],
                "right_items": ["LIFO (Last-In, First-Out)", "FIFO (First-In, First-Out)", "O(1) average key lookup"],
                "correct_pairs": {
                    "Hash Map": "O(1) average key lookup",
                    "Stack": "LIFO (Last-In, First-Out)",
                    "Queue": "FIFO (First-In, First-Out)",
                },
                "correct_answer": {
                    "Hash Map": "O(1) average key lookup",
                    "Stack": "LIFO (Last-In, First-Out)",
                    "Queue": "FIFO (First-In, First-Out)",
                },
                "explanation": "Hash maps provide O(1) average key lookup, stacks follow LIFO, and queues follow FIFO.",
            }

        if qtype == "true_false":
            return {
                **base,
                "question_text": f"[{subj} — {topic}] (Q{idx}) True or False: Indexing a frequently queried database column generally speeds up read queries at the cost of additional write/storage overhead.",
                "options": ["True", "False"],
                "correct_answer": "True",
                "explanation": "Indexes accelerate lookups/scans, while inserts/updates must also maintain the index structure.",
            }

        if qtype == "descriptive":
            return {
                **base,
                "question_text": f"[{subj} — {topic}] (Q{idx}) Explain the trade-offs between time complexity and space complexity in {topic}, giving one concrete example.",
                "rubric_keywords": ["time", "space", "memory", "complexity", "trade-off", "hash", "cache", "example"],
                "correct_answer": "A strong answer defines time vs. space complexity, explains caching/memoization or hash maps trading memory for speed, and gives a concrete example.",
                "explanation": "Key rubric criteria: clear definition of time vs. space, concrete example (e.g., hash map or memoization), and trade-off reasoning.",
            }

        # coding or debugging (executed in real sandbox!)
        is_dbg = qtype == "debugging"
        if is_dbg:
            starter = (
                "import sys\n"
                "nums = list(map(int, sys.stdin.read().split()))\n"
                "# BUG: subtracts instead of summing!\n"
                "total = 0\n"
                "for x in nums:\n"
                "    total -= x\n"
                "print(total)\n"
            )
            stmt = (
                f"[{subj} — {topic}] (Q{idx} Debugging) Fix the buggy Python code so it reads space-separated integers "
                "from stdin and prints their sum."
            )
            expl = "The buggy code used `total -= x` instead of `total += x`."
        else:
            starter = (
                "import sys\n"
                "nums = list(map(int, sys.stdin.read().split()))\n"
                "# Print the sum of all integers\n"
                "print(sum(nums))\n"
            )
            stmt = (
                f"[{subj} — {topic}] (Q{idx} Coding) Read space-separated integers from stdin and print their sum."
            )
            expl = "Sum all parsed integers from standard input and print the total."

        return {
            **base,
            "language": "python",
            "question_text": stmt,
            "starter_code": starter,
            "test_cases": [
                {"input_data": "1 2 3 4\n", "expected_output": "10", "is_hidden": False},
                {"input_data": "-5 10 0\n", "expected_output": "5", "is_hidden": True},
            ],
            "correct_answer": "print(sum(nums))",
            "explanation": expl,
        }

    # ── Attempt Lifecycle ──────────────────────────────────────────────────
    def start_attempt(self, user_id: str, cfg: ArenaQuizConfig) -> Dict[str, Any]:
        questions = self._build_questions(cfg)
        doc = {
            "user_id": user_id,
            "subject": cfg.subject,
            "topic": cfg.topic,
            "difficulty": cfg.difficulty,
            "mode": cfg.mode.value,
            "negative_marking": cfg.negative_marking,
            "time_limit_minutes": cfg.time_limit_minutes,
            "programming_language": cfg.programming_language,
            "question_formats": cfg.question_formats,
            "status": "in_progress",
            "questions": questions,
            "answers": {},
            "marked_for_review": [],
            "checked_results": {},
            "results": None,
            "started_at": utc_now(),
            "completed_at": None,
        }
        res = get_collection("arena_attempts").insert_one(doc)
        doc["_id"] = res.inserted_id
        serialized = serialize_doc(doc)
        assert serialized is not None
        return self._mask_attempt_for_client(serialized)

    def _mask_attempt_for_client(self, attempt: Dict[str, Any]) -> Dict[str, Any]:
        """Never expose correct answers or explanations during an in-progress Exam Mode attempt."""
        if attempt.get("status") == "completed" or attempt.get("mode") != "exam":
            return attempt
        masked_qs = []
        for q in attempt.get("questions", []):
            qc = dict(q)
            for secret_key in ("correct_answer", "accepted_answers", "correct_pairs", "explanation", "option_feedback", "rubric_keywords"):
                qc.pop(secret_key, None)
            if "test_cases" in qc:
                qc["test_cases"] = [
                    {
                        "input_data": tc["input_data"] if not tc.get("is_hidden") else "[Hidden]",
                        "expected_output": tc["expected_output"] if not tc.get("is_hidden") else "[Hidden]",
                        "is_hidden": tc.get("is_hidden", False),
                    }
                    for tc in qc["test_cases"]
                ]
            masked_qs.append(qc)
        out = dict(attempt)
        out["questions"] = masked_qs
        return out

    def list_attempts(self, user_id: str) -> List[Dict[str, Any]]:
        cursor = get_collection("arena_attempts").find({"user_id": user_id}).sort("started_at", -1)
        docs = serialize_docs(cursor)
        return [self._mask_attempt_for_client(d) for d in docs]

    def get_attempt(self, user_id: str, attempt_id: str) -> Optional[Dict[str, Any]]:
        oid = validate_object_id(attempt_id, "attempt_id")
        doc = get_collection("arena_attempts").find_one({"_id": oid, "user_id": user_id})
        if not doc:
            return None
        serialized = serialize_doc(doc)
        assert serialized is not None
        return self._mask_attempt_for_client(serialized)

    def save_answer(self, user_id: str, attempt_id: str, question_id: str, answer: Any, marked_for_review: bool) -> Dict[str, Any]:
        oid = validate_object_id(attempt_id, "attempt_id")
        doc = get_collection("arena_attempts").find_one({"_id": oid, "user_id": user_id})
        if not doc:
            raise KeyError("Practice attempt not found.")
        if doc.get("status") != "in_progress":
            raise ValueError("Attempt is already completed.")

        answers = dict(doc.get("answers", {}))
        if answer is not None:
            answers[question_id] = answer

        marked = set(doc.get("marked_for_review", []))
        if marked_for_review:
            marked.add(question_id)
        else:
            marked.discard(question_id)

        get_collection("arena_attempts").update_one(
            {"_id": oid, "user_id": user_id},
            {"$set": {"answers": answers, "marked_for_review": list(marked)}},
        )
        return {"saved": True, "question_id": question_id, "marked_for_review": marked_for_review}

    # ── Single-Question Evaluation ─────────────────────────────────────────
    def _evaluate_question(self, q: Dict[str, Any], user_ans: Any, negative_marking: bool) -> Dict[str, Any]:
        qtype = q["question_type"]
        max_score = 1.0
        unanswered = user_ans is None or user_ans == "" or user_ans == [] or user_ans == {}

        if unanswered:
            return {
                "question_id": q["id"],
                "question_type": qtype,
                "topic": q.get("topic", "General"),
                "difficulty": q.get("difficulty", "Medium"),
                "user_answer": user_ans,
                "correct_answer": q.get("correct_answer"),
                "is_correct": False,
                "is_unanswered": True,
                "score": 0.0,
                "max_score": max_score,
                "explanation": q.get("explanation", ""),
                "option_feedback": q.get("option_feedback", {}),
                "concept_tag": q.get("concept_tag", q.get("topic", "")),
                "execution_results": None,
            }

        is_correct = False
        score = 0.0
        exec_results = None
        extra_feedback = ""

        if qtype in ("single_mcq", "true_false"):
            is_correct = _norm(user_ans) == _norm(q.get("correct_answer"))
            score = 1.0 if is_correct else (-0.25 if negative_marking else 0.0)

        elif qtype == "multi_mcq":
            expected_set = {_norm(x) for x in (q.get("correct_answer") or [])}
            selected_set = {_norm(x) for x in (user_ans if isinstance(user_ans, list) else [user_ans])}
            if selected_set == expected_set and expected_set:
                is_correct = True
                score = 1.0
            elif selected_set and selected_set.issubset(expected_set):
                # Partial credit when subset has zero incorrect options
                score = round(len(selected_set) / len(expected_set), 2)
            else:
                score = -0.25 if negative_marking else 0.0

        elif qtype == "fill_blank":
            accepted = {_norm(a) for a in (q.get("accepted_answers") or [q.get("correct_answer")])}
            is_correct = _norm(user_ans) in accepted
            score = 1.0 if is_correct else (-0.25 if negative_marking else 0.0)

        elif qtype == "matching":
            correct_pairs = q.get("correct_pairs") or {}
            user_pairs = user_ans if isinstance(user_ans, dict) else {}
            if correct_pairs:
                hits = sum(1 for k, v in correct_pairs.items() if _norm(user_pairs.get(k)) == _norm(v))
                score = round(hits / len(correct_pairs), 2)
                is_correct = hits == len(correct_pairs)

        elif qtype == "descriptive":
            score, extra_feedback = self._evaluate_descriptive(q, str(user_ans))
            is_correct = score >= 0.7

        elif qtype in ("coding", "debugging"):
            lang_str = q.get("language", "python")
            try:
                lang_enum = CodingLanguage(lang_str)
            except ValueError:
                lang_enum = CodingLanguage.PYTHON
            cases = [TestCaseItem(**tc) for tc in (q.get("test_cases") or [])]
            res_objs = coding_service._run_in_sandbox(lang_enum, str(user_ans), cases)
            exec_results = [r.model_dump() for r in res_objs]
            passed = sum(1 for r in res_objs if r.passed)
            total = max(1, len(res_objs))
            is_correct = passed == total and len(res_objs) > 0
            score = round(passed / total, 2)

        return {
            "question_id": q["id"],
            "question_type": qtype,
            "topic": q.get("topic", "General"),
            "difficulty": q.get("difficulty", "Medium"),
            "user_answer": user_ans,
            "correct_answer": q.get("correct_answer"),
            "is_correct": is_correct,
            "is_unanswered": False,
            "score": score,
            "max_score": max_score,
            "explanation": extra_feedback or q.get("explanation", ""),
            "option_feedback": q.get("option_feedback", {}),
            "concept_tag": q.get("concept_tag", q.get("topic", "")),
            "execution_results": exec_results,
        }

    def _evaluate_descriptive(self, q: Dict[str, Any], answer_text: str) -> Tuple[float, str]:
        if not gemini_service.is_mock:
            try:
                prompt = (
                    f"Question: {q.get('question_text')}\n"
                    f"Reference Answer: {q.get('correct_answer')}\n"
                    f"Candidate Answer: {answer_text}\n"
                    "Score from 0.0 to 1.0 fairly based on accuracy and clarity."
                )
                ev = gemini_service._generate_structured(prompt, _DescriptiveEvalAI, "Objective technical grader.", temperature=0.2)
                return round(float(ev.score), 2), ev.feedback
            except Exception as exc:
                logger.warning("Descriptive Gemini grading fallback: %s", exc)

        keywords = q.get("rubric_keywords") or ["time", "space", "example"]
        lowered = answer_text.lower()
        hits = [kw for kw in keywords if kw.lower() in lowered]
        if len(answer_text.strip()) < 15:
            return 0.2, "Answer is too brief. Expand with technical reasoning and an example."
        ratio = min(1.0, len(hits) / max(1, min(4, len(keywords))))
        score = round(max(0.4, ratio), 2)
        return score, f"Matched rubric concepts: {', '.join(hits) if hits else 'partial reasoning'}."

    def check_learning_answer(self, user_id: str, attempt_id: str, question_id: str, answer: Any) -> Dict[str, Any]:
        oid = validate_object_id(attempt_id, "attempt_id")
        doc = get_collection("arena_attempts").find_one({"_id": oid, "user_id": user_id})
        if not doc:
            raise KeyError("Practice attempt not found.")
        if doc.get("mode") != "learning":
            raise ValueError("Per-question answer checking is only enabled in Learning Mode.")

        q = next((item for item in doc.get("questions", []) if item["id"] == question_id), None)
        if not q:
            raise KeyError("Question not found in attempt.")

        # Save answer & evaluation
        answers = dict(doc.get("answers", {}))
        answers[question_id] = answer
        res = self._evaluate_question(q, answer, bool(doc.get("negative_marking", False)))
        checked = dict(doc.get("checked_results", {}))
        checked[question_id] = res

        get_collection("arena_attempts").update_one(
            {"_id": oid, "user_id": user_id},
            {"$set": {"answers": answers, "checked_results": checked}},
        )
        return res

    def submit_attempt(self, user_id: str, attempt_id: str) -> Dict[str, Any]:
        oid = validate_object_id(attempt_id, "attempt_id")
        doc = get_collection("arena_attempts").find_one({"_id": oid, "user_id": user_id})
        if not doc:
            raise KeyError("Practice attempt not found.")
        if doc.get("status") == "completed" and doc.get("results"):
            serialized = serialize_doc(doc)
            assert serialized is not None
            return serialized

        answers = doc.get("answers", {})
        neg = bool(doc.get("negative_marking", False))
        q_results = [
            self._evaluate_question(q, answers.get(q["id"]), neg)
            for q in doc.get("questions", [])
        ]

        raw_total = sum(r["score"] for r in q_results)
        total_score = round(max(0.0, raw_total), 2)
        max_score = float(len(q_results))
        pct = round((total_score / max(1.0, max_score)) * 100.0, 1)

        correct_cnt = sum(1 for r in q_results if r["is_correct"])
        unanswered_cnt = sum(1 for r in q_results if r["is_unanswered"])
        incorrect_cnt = len(q_results) - correct_cnt - unanswered_cnt

        started = doc.get("started_at")
        now = utc_now()
        if started is not None and started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        elapsed_sec = max(1, int((now - started).total_seconds())) if started else 0
        max_sec = int(doc.get("time_limit_minutes", 15)) * 60
        time_taken = min(elapsed_sec, max_sec)

        topic_bd: Dict[str, Dict[str, Any]] = {}
        diff_bd: Dict[str, Dict[str, Any]] = {}
        for r in q_results:
            tp = r["topic"]
            df = r["difficulty"]
            topic_bd.setdefault(tp, {"score": 0.0, "max": 0.0})
            topic_bd[tp]["score"] = round(topic_bd[tp]["score"] + max(0.0, r["score"]), 2)
            topic_bd[tp]["max"] += r["max_score"]

            diff_bd.setdefault(df, {"score": 0.0, "max": 0.0})
            diff_bd[df]["score"] = round(diff_bd[df]["score"] + max(0.0, r["score"]), 2)
            diff_bd[df]["max"] += r["max_score"]

        weak_areas = [t for t, v in topic_bd.items() if v["max"] > 0 and (v["score"] / v["max"]) < 0.65]
        strong_areas = [t for t, v in topic_bd.items() if v["max"] > 0 and (v["score"] / v["max"]) >= 0.75]

        results_payload = {
            "total_score": total_score,
            "max_score": max_score,
            "percentage": pct,
            "correct_count": correct_cnt,
            "incorrect_count": incorrect_cnt,
            "unanswered_count": unanswered_cnt,
            "time_taken_seconds": time_taken,
            "topic_breakdown": topic_bd,
            "difficulty_breakdown": diff_bd,
            "weak_areas": weak_areas,
            "strong_areas": strong_areas,
            "question_results": q_results,
            "recommended_next": [f"Practice {w} (Targeted Revision)" for w in weak_areas]
            or [f"Try Hard {doc.get('subject')} challenges"],
        }

        get_collection("arena_attempts").update_one(
            {"_id": oid, "user_id": user_id},
            {"$set": {"status": "completed", "results": results_payload, "completed_at": now}},
        )
        updated = get_collection("arena_attempts").find_one({"_id": oid, "user_id": user_id})
        serialized = serialize_doc(updated)
        assert serialized is not None
        return serialized

    def get_recommendations(self, user_id: str) -> Dict[str, Any]:
        completed = list(
            get_collection("arena_attempts")
            .find({"user_id": user_id, "status": "completed"})
            .sort("completed_at", -1)
        )
        if not completed:
            return {"weak_topics": [], "strong_topics": [], "suggestions": [], "total_completed": 0}

        topic_totals: Dict[str, Dict[str, float]] = {}
        for att in completed:
            for tp, vals in (att.get("results", {}).get("topic_breakdown") or {}).items():
                topic_totals.setdefault(tp, {"score": 0.0, "max": 0.0})
                topic_totals[tp]["score"] += float(vals.get("score", 0.0))
                topic_totals[tp]["max"] += float(vals.get("max", 0.0))

        weak = [t for t, v in topic_totals.items() if v["max"] > 0 and (v["score"] / v["max"]) < 0.65]
        strong = [t for t, v in topic_totals.items() if v["max"] > 0 and (v["score"] / v["max"]) >= 0.75]
        suggestions = [f"Run a Learning Mode revision quiz on {w}" for w in weak[:4]]
        if strong and not weak:
            suggestions.append(f"Level up to Hard difficulty in {strong[0]}")

        return {
            "weak_topics": weak,
            "strong_topics": strong,
            "suggestions": suggestions,
            "total_completed": len(completed),
        }


arena_service = ArenaService()
