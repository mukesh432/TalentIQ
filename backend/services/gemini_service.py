import json
import logging
import re
from typing import Any, Dict, List, Optional, Type, TypeVar
from pydantic import BaseModel, ValidationError

from backend.config import get_settings
from shared.schemas.coding import (
    CodeAIFeedbackAI,
    CodingLanguage,
    CodingProblemAI,
    TestCaseItem,
    TestCaseResult,
)
from shared.schemas.evaluation import AnswerEvaluationAI, FinalReportAI
from shared.schemas.interview import NextQuestionAI
from shared.schemas.resume import ResumeAnalysisAI

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class GeminiServiceError(Exception):
    """Raised when Gemini API fails after retries or returns unrecoverable output."""


class GeminiService:
    """Reusable Google Gemini service using the official google-genai SDK with structured JSON validation."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._client = None

    @property
    def is_mock(self) -> bool:
        return self.settings.MOCK_AI or not self.settings.GEMINI_API_KEY.strip()

    def _get_client(self):
        if self._client is None:
            from google import genai
            from google.genai import types

            self._client = genai.Client(
                api_key=self.settings.GEMINI_API_KEY,
                http_options=types.HttpOptions(
                    timeout=35000,
                    retry_options=types.HttpRetryOptions(
                        attempts=2,
                        initial_delay=0.5,
                        max_delay=2.0,
                    ),
                ),
            )
        return self._client

    def _safe_json(self, obj: Any) -> str:
        """Serialize objects to JSON safely, converting datetime/ObjectId via str."""
        return json.dumps(obj, default=str)

    def _extract_json(self, raw_text: str) -> str:
        """Strip markdown code fences if present and extract JSON payload."""
        cleaned = raw_text.strip()
        fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
        if fence_match:
            cleaned = fence_match.group(1).strip()
        return cleaned

    def _generate_structured(
        self,
        prompt: str,
        schema_cls: Type[T],
        system_instruction: str,
        temperature: Optional[float] = None,
    ) -> T:
        """Call Gemini API and validate structured JSON response against a Pydantic model."""
        from google.genai import types

        client = self._get_client()
        last_error: Optional[Exception] = None

        for attempt in range(2):
            try:
                config = types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=temperature if temperature is not None else self.settings.GEMINI_TEMPERATURE,
                    response_mime_type="application/json",
                    response_schema=schema_cls,
                )
                response = client.models.generate_content(
                    model=self.settings.GEMINI_MODEL,
                    contents=prompt,
                    config=config,
                )
                raw_text = getattr(response, "text", None) or ""
                if not raw_text.strip():
                    raise GeminiServiceError("Gemini returned an empty response.")

                json_str = self._extract_json(raw_text)
                data = json.loads(json_str)
                return schema_cls.model_validate(data)
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
                logger.warning("Gemini structured output validation failed (attempt %d): %s", attempt + 1, exc)
            except Exception as exc:
                last_error = exc
                err_msg = str(exc)
                logger.warning("Gemini API call failed (attempt %d): %s", attempt + 1, exc)
                if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg or "quota" in err_msg.lower():
                    raise GeminiServiceError(
                        "Gemini API quota exhausted (429 RESOURCE_EXHAUSTED). Please check your API quota/billing or wait before retrying."
                    ) from exc

        raise GeminiServiceError(f"Gemini service failed after retries: {last_error}")

    # ------------------------------------------------------------------
    # 1. Resume Analysis
    # ------------------------------------------------------------------
    def analyze_resume(self, resume_text: str, regex_hints: Optional[Dict[str, Any]] = None) -> ResumeAnalysisAI:
        if self.is_mock:
            return self._mock_analyze_resume(resume_text, regex_hints)

        system_instruction = (
            "You are a senior technical recruiter and AI resume analyst. "
            "Extract accurate structured candidate data from the resume text and identify "
            "strong skills, weak areas, important projects, missing technical concepts, and "
            "personalized interview questions. Never invent credentials not supported by the text."
        )
        prompt = (
            f"Analyze the following resume text carefully.\n"
            f"Regex pre-extracted hints: {self._safe_json(regex_hints or {})}\n\n"
            f"RESUME TEXT:\n{resume_text[:18000]}"
        )
        return self._generate_structured(prompt, ResumeAnalysisAI, system_instruction, temperature=0.2)

    _PERSONALITY_DIRECTIVES: Dict[str, str] = {
        "Professional": "Maintain a formal, structured, workplace-oriented interviewer tone.",
        "Friendly": "Maintain a warm, encouraging, supportive, and conversational interviewer tone.",
        "Strict/Formal": "Maintain a direct, concise, rigorous, and challenging interviewer tone.",
        "Calm": "Maintain a patient, composed, and reassuring interviewer tone.",
        "Energetic": "Maintain an engaging, upbeat, and enthusiastic interviewer tone.",
    }

    # ------------------------------------------------------------------
    # 2. Conversational Interview Engine
    # ------------------------------------------------------------------
    def generate_first_question(
        self,
        job_role: str,
        interview_type: str,
        experience_level: str,
        difficulty: str,
        language: str,
        resume_context: Optional[Dict[str, Any]] = None,
        personality: str = "Professional",
    ) -> NextQuestionAI:
        if self.is_mock:
            return self._mock_first_question(job_role, interview_type, difficulty, language, resume_context, personality)

        tone_dir = self._PERSONALITY_DIRECTIVES.get(personality, self._PERSONALITY_DIRECTIVES["Professional"])
        system_instruction = (
            "You are a professional human HR and Technical Interviewer conducting a realistic interview. "
            f"{tone_dir} Conduct the interview in {language}. Ask ONE clear, focused question at a time. "
            "Never ask random or generic trivia when resume context is available."
        )
        prompt = (
            f"Role: {job_role}\n"
            f"Interview Type: {interview_type}\n"
            f"Experience Level: {experience_level}\n"
            f"Difficulty: {difficulty}\n"
            f"Language: {language}\n"
            f"Candidate Resume Context: {self._safe_json(resume_context or {})}\n\n"
            "Generate a warm, professional opening transition (1-2 sentences) and the FIRST interview question. "
            "If resume context is provided, tailor the first question naturally to their background or projects."
        )
        return self._generate_structured(prompt, NextQuestionAI, system_instruction)

    def generate_next_question(
        self,
        conversation_history: List[Dict[str, Any]],
        last_evaluation: Dict[str, Any],
        config: Dict[str, Any],
        resume_context: Optional[Dict[str, Any]] = None,
        questions_asked_count: int = 1,
        total_questions: int = 6,
    ) -> NextQuestionAI:
        if self.is_mock:
            return self._mock_next_question(
                conversation_history, last_evaluation, config, resume_context, questions_asked_count, total_questions
            )

        language = config.get("language", "English")
        personality = config.get("interviewer_personality", "Professional")
        tone_dir = self._PERSONALITY_DIRECTIVES.get(personality, self._PERSONALITY_DIRECTIVES["Professional"])
        system_instruction = (
            "You are a realistic human interviewer conducting an adaptive, context-aware interview. "
            f"{tone_dir} Respond in {language}. Maintain full continuity with previous questions and answers. "
            "Rules:\n"
            "1. Acknowledge the candidate's previous answer naturally in 'interviewer_transition'.\n"
            "2. If answer_status is 'incomplete' or 'off_topic', ask a targeted follow-up/clarification question.\n"
            "3. If answer_status is 'incorrect', ask a foundational conceptual question on the same topic.\n"
            "4. If answer_status is 'strong' and score >= 7.5, either probe deeper into architecture/edge-cases "
            "or transition to another relevant topic from the resume/role.\n"
            "5. NEVER repeat a previously asked question.\n"
            "6. Ask ONE question at a time."
        )
        prompt = (
            f"Interview Config: {self._safe_json(config)}\n"
            f"Progress: Question {questions_asked_count + 1} of {total_questions}\n"
            f"Candidate Resume Context: {self._safe_json(resume_context or {})}\n"
            f"Conversation History (Q&A so far): {self._safe_json(conversation_history[-8:])}\n"
            f"Last Answer Evaluation: {self._safe_json(last_evaluation)}\n\n"
            "Generate the next adaptive question."
        )
        return self._generate_structured(prompt, NextQuestionAI, system_instruction)

    # ------------------------------------------------------------------
    # 3. Answer Evaluation
    # ------------------------------------------------------------------
    def evaluate_answer(
        self,
        question_text: str,
        answer_text: str,
        expected_key_points: List[str],
        config: Dict[str, Any],
        input_mode: str = "text",
        speaking_duration_seconds: Optional[float] = None,
    ) -> AnswerEvaluationAI:
        if self.is_mock:
            return self._mock_evaluate_answer(question_text, answer_text, expected_key_points, input_mode)

        system_instruction = (
            "You are an objective senior interviewer and technical evaluator. "
            "Evaluate the candidate's answer fairly based on technical correctness, conceptual understanding, "
            "relevance, completeness, and clarity. Do NOT reward verbosity over correctness. "
            "Base confidence_indicator strictly on observable text/speech structure (e.g. 'Clear & Structured', "
            "'Concise', 'Hesitant / Fragmented', 'Needs Precision'), never unsupported personality claims."
        )
        prompt = (
            f"Job Role: {config.get('job_role')}\n"
            f"Interview Type: {config.get('interview_type')}\n"
            f"Difficulty: {config.get('difficulty')}\n"
            f"Input Mode: {input_mode} (duration_sec={speaking_duration_seconds})\n"
            f"Question Asked: {question_text}\n"
            f"Expected Key Points: {json.dumps(expected_key_points)}\n"
            f"Candidate Answer: {answer_text}\n\n"
            "Evaluate the answer strictly and return structured feedback."
        )
        return self._generate_structured(prompt, AnswerEvaluationAI, system_instruction, temperature=0.2)

    # ------------------------------------------------------------------
    # 4. Final Interview Report & Closing Statement
    # ------------------------------------------------------------------
    def generate_final_report(
        self,
        session: Dict[str, Any],
        qa_pairs: List[Dict[str, Any]],
        resume_context: Optional[Dict[str, Any]] = None,
    ) -> FinalReportAI:
        if self.is_mock:
            return self._mock_final_report(session, qa_pairs)

        system_instruction = (
            "You are a hiring committee lead generating a comprehensive post-interview evaluation report. "
            "Scores are out of 100 and must reflect actual answer evaluations rather than inflated numbers."
        )
        prompt = (
            f"Session Config: {self._safe_json({k: session.get(k) for k in ('job_role', 'interview_type', 'experience_level', 'difficulty')})}\n"
            f"Resume Context: {self._safe_json(resume_context or {})}\n"
            f"Interview Q&A and Evaluations: {self._safe_json(qa_pairs)}\n\n"
            "Generate the complete final evaluation report with actionable recommendations and roadmap."
        )
        return self._generate_structured(prompt, FinalReportAI, system_instruction, temperature=0.25)

    def generate_closing_statement(self, job_role: str, language: str, overall_score: float) -> str:
        if self.is_mock:
            if language == "Hindi":
                return (
                    f"{job_role} के इस इंटरव्यू में भाग लेने के लिए धन्यवाद। "
                    "आपका विस्तृत प्रदर्शन विश्लेषण और सुधार रोडमैप तैयार कर दिया गया है।"
                )
            if language == "Hinglish":
                return (
                    f"{job_role} interview complete karne ke liye thank you! "
                    "Aapka detailed performance report aur improvement roadmap ready hai."
                )
            return (
                f"Thank you for completing this {job_role} interview. "
                "I appreciate your time and thoughtful responses. Your detailed evaluation report "
                "and personalized improvement roadmap are now ready for review."
            )

        from google.genai import types

        try:
            client = self._get_client()
            resp = client.models.generate_content(
                model=self.settings.GEMINI_MODEL,
                contents=(
                    f"Write a warm, professional 2-sentence closing statement as an interviewer for a "
                    f"{job_role} candidate in {language}. Overall score context: {overall_score:.1f}/100. "
                    "Do not reveal the exact numeric score in the spoken closing."
                ),
                config=types.GenerateContentConfig(temperature=0.4),
            )
            text = (getattr(resp, "text", None) or "").strip()
            if text:
                return text
        except Exception as exc:
            logger.warning("Closing statement generation fallback triggered: %s", exc)

        return (
            f"Thank you for participating in this {job_role} interview today. "
            "Your detailed feedback report is now available on your dashboard."
        )

    # ------------------------------------------------------------------
    # 5. Coding Interview Generation & Review
    # ------------------------------------------------------------------
    def generate_coding_problem(
        self,
        language: CodingLanguage,
        difficulty: str,
        job_role: str,
        resume_skills: Optional[List[str]] = None,
        topic: str = "Arrays",
        mode: str = "standard",
    ) -> CodingProblemAI:
        if self.is_mock:
            return self._mock_coding_problem(language, difficulty, topic=topic, mode=mode)

        mode_note = (
            "Create a DEBUGGING challenge: provide intentionally buggy starter_code (with a logical or edge-case bug), "
            "a clear bug_explanation, and test cases where the buggy code fails until fixed."
            if mode == "debugging"
            else "Create a standard algorithmic coding problem with clean starter_code."
        )
        system_instruction = (
            "You are a senior software engineer creating a practical coding interview problem. "
            "Provide a clear problem statement, stdin/stdout test cases (include at least 2 sample and 2 hidden is_hidden=true), "
            f"3 progressive hints, and starter code that reads from stdin and prints to stdout. {mode_note}"
        )
        prompt = (
            f"Language: {language.value}\n"
            f"Difficulty: {difficulty}\n"
            f"Topic: {topic}\n"
            f"Mode: {mode}\n"
            f"Target Role: {job_role}\n"
            f"Candidate Skills: {json.dumps(resume_skills or [])}\n\n"
            "Generate a self-contained coding problem with stdin/stdout test cases."
        )
        return self._generate_structured(prompt, CodingProblemAI, system_instruction, temperature=0.35)

    def evaluate_code_submission(
        self,
        problem_title: str,
        problem_statement: str,
        language: CodingLanguage,
        source_code: str,
        test_results: List[TestCaseResult],
    ) -> CodeAIFeedbackAI:
        if self.is_mock:
            return self._mock_code_feedback(test_results, source_code)

        system_instruction = (
            "You are a senior code reviewer analyzing a candidate's coding interview submission. "
            "Estimate time and space complexity accurately and provide constructive feedback."
        )
        prompt = (
            f"Problem: {problem_title}\n"
            f"Statement: {problem_statement}\n"
            f"Language: {language.value}\n"
            f"Source Code:\n{source_code}\n\n"
            f"Test Results: {json.dumps([r.model_dump() for r in test_results])}\n\n"
            "Analyze complexity, code quality, strengths, and improvements."
        )
        return self._generate_structured(prompt, CodeAIFeedbackAI, system_instruction, temperature=0.2)

    # ==================================================================
    # Deterministic Mock Implementations (for MOCK_AI=true & pytest)
    # ==================================================================
    def _mock_analyze_resume(
        self, resume_text: str, regex_hints: Optional[Dict[str, Any]] = None
    ) -> ResumeAnalysisAI:
        hints = regex_hints or {}
        lowered = resume_text.lower()
        known_skills = [
            "Python", "FastAPI", "React", "MongoDB", "SQL", "Machine Learning",
            "Docker", "Git", "JavaScript", "Java", "C++", "PyTorch", "TensorFlow",
        ]
        detected = [s for s in known_skills if s.lower() in lowered]
        if not detected:
            detected = ["Python", "SQL", "Git"]

        langs = [s for s in detected if s in {"Python", "JavaScript", "Java", "C++", "SQL"}]
        return ResumeAnalysisAI(
            candidate_name=hints.get("name") or "Candidate",
            email=hints.get("email"),
            phone=hints.get("phone"),
            education=hints.get("education") or ["B.Tech in Computer Science and Engineering"],
            technical_skills=detected,
            programming_languages=langs or ["Python"],
            projects=hints.get("projects") or ["AI-Powered Web Application", "REST API Backend Service"],
            internship_experience=hints.get("internships") or [],
            certifications=hints.get("certifications") or [],
            work_experience=hints.get("experience") or [],
            strong_skills=detected[:3],
            weak_areas=["System Design Scalability", "Distributed Caching"],
            important_projects=hints.get("projects")[:2] if hints.get("projects") else ["AI-Powered Web Application"],
            missing_technical_concepts=["CI/CD Pipelines", "Database Indexing & Query Optimization"],
            likely_interview_questions=[
                f"Walk me through your architecture choices in {detected[0]} projects.",
                "How do you handle error handling, validation, and database indexing?",
                "What bottlenecks did you encounter in your main project and how did you resolve them?",
            ],
            candidate_summary=(
                f"Candidate with foundational skills in {', '.join(detected[:4])} "
                "and hands-on academic/project experience."
            ),
        )

    def _mock_first_question(
        self,
        job_role: str,
        interview_type: str,
        difficulty: str,
        language: str,
        resume_context: Optional[Dict[str, Any]],
        personality: str = "Professional",
    ) -> NextQuestionAI:
        skills = (resume_context or {}).get("technical_skills") or ["Python", "REST APIs"]
        projects = (resume_context or {}).get("important_projects") or []
        top_skill = skills[0] if skills else "software engineering"

        if interview_type == "HR":
            q = (
                f"Tell me about yourself, your motivation for applying as a {job_role}, "
                "and a recent achievement you are proud of."
            )
        elif interview_type == "Project-Based" and projects:
            q = (
                f"I see '{projects[0]}' on your resume. Could you walk me through its architecture, "
                "your specific contributions, and one major technical challenge you solved?"
            )
        else:
            q = (
                f"To start our {interview_type} round for the {job_role} role, can you explain a core "
                f"project or system you built using {top_skill} and how you ensured reliability?"
            )

        transition = (
            f"Welcome! I am your AI interviewer today for the {job_role} position. "
            "Let's begin with a structured conversation."
        )
        if language == "Hinglish":
            transition = (
                f"Welcome! Aaj main aapka {job_role} interview lunga. "
                "Chaliye ek structured conversation se shuru karte hain."
            )

        return NextQuestionAI(
            interviewer_transition=transition,
            question_text=q,
            question_category=interview_type,
            difficulty_tag=difficulty,
            is_follow_up=False,
            expected_key_points=["Clear problem statement", "Architecture/approach", "Concrete outcome or trade-offs"],
            should_end_interview=False,
        )

    def _mock_next_question(
        self,
        conversation_history: List[Dict[str, Any]],
        last_evaluation: Dict[str, Any],
        config: Dict[str, Any],
        resume_context: Optional[Dict[str, Any]],
        questions_asked_count: int,
        total_questions: int,
    ) -> NextQuestionAI:
        asked = {item.get("question_text", "") for item in conversation_history}
        status = last_evaluation.get("answer_status", "complete")
        score = float(last_evaluation.get("score", 6.5))
        job_role = config.get("job_role", "Full Stack Developer")
        difficulty = config.get("difficulty", "Medium")
        skills = (resume_context or {}).get("technical_skills") or ["Databases", "APIs", "Testing"]

        if status in ("incomplete", "off_topic") and questions_asked_count < total_questions:
            return NextQuestionAI(
                interviewer_transition="Thank you for sharing that. Let me dig a little deeper to clarify.",
                question_text=(
                    "Could you elaborate specifically on the technical trade-offs, edge cases, "
                    "or measurable impact of what you just described?"
                ),
                question_category=config.get("interview_type", "Technical"),
                difficulty_tag=difficulty,
                is_follow_up=True,
                follow_up_reason="Previous answer needed more concrete technical detail.",
                expected_key_points=["Specific trade-offs", "Edge case handling", "Concrete example"],
            )

        next_diff = "Hard" if score >= 8.0 else ("Easy" if score < 4.5 else difficulty)
        pool = [
            f"How do you design error handling, authentication, and input validation in a {job_role} application?",
            f"In {skills[min(1, len(skills)-1)]}, how would you diagnose and optimize a slow bottleneck in production?",
            "Describe a situation where you disagreed with a teammate or received critical feedback. How did you handle it?",
            "How do you structure automated tests and ensure code quality before deploying changes?",
            "If your application traffic grew 10x overnight, what architectural changes would you prioritize first?",
            "Where do you see your technical strengths aligning best with this role, and what are you actively improving?",
        ]
        chosen = next((q for q in pool if q not in asked), f"What is the most complex technical concept in {skills[0]} you have applied recently?")

        return NextQuestionAI(
            interviewer_transition="That makes sense. Let's build on that and explore another important area.",
            question_text=chosen,
            question_category=config.get("interview_type", "Technical"),
            difficulty_tag=next_diff,
            is_follow_up=False,
            expected_key_points=["Structured reasoning", "Practical examples", "Best practices"],
        )

    def _mock_evaluate_answer(
        self,
        question_text: str,
        answer_text: str,
        expected_key_points: List[str],
        input_mode: str,
    ) -> AnswerEvaluationAI:
        words = [w for w in answer_text.strip().split() if w]
        word_count = len(words)

        if word_count < 6:
            return AnswerEvaluationAI(
                score=3.5,
                technical_correctness=3.5,
                conceptual_understanding=3.5,
                communication_skills=4.0,
                relevance=5.0,
                completeness=2.5,
                grammar_and_clarity=5.0,
                confidence_indicator="Brief / Incomplete",
                answer_status="incomplete",
                strengths=["Addressed the prompt directly"],
                weaknesses=["Too brief; lacks technical depth and supporting examples"],
                missing_points=expected_key_points or ["Concrete implementation details", "Trade-offs"],
                suggested_improved_answer=(
                    "A stronger response should explain the core concept, walk through a real implementation "
                    "example, and highlight key trade-offs or edge cases."
                ),
                learning_recommendations=["Practice STAR method and structured technical explanations"],
            )

        score = min(9.2, 5.5 + min(word_count, 60) * 0.06)
        status = "strong" if score >= 7.8 else "complete"
        return AnswerEvaluationAI(
            score=round(score, 1),
            technical_correctness=round(score, 1),
            conceptual_understanding=round(min(9.5, score + 0.2), 1),
            communication_skills=round(min(9.5, score + 0.3), 1),
            relevance=8.5,
            completeness=round(score - 0.3, 1),
            grammar_and_clarity=8.2,
            confidence_indicator="Clear & Structured" if word_count >= 20 else "Concise",
            answer_status=status,
            strengths=[
                "Clear explanation with relevant context",
                "Logical flow of ideas",
            ],
            weaknesses=["Could include more quantitative metrics or edge-case analysis"],
            missing_points=["Performance/scalability trade-offs"] if score < 8.5 else [],
            suggested_improved_answer=(
                "Consider framing your answer with: (1) direct definition/context, "
                "(2) concrete architecture or workflow example, and (3) measurable results or trade-offs."
            ),
            learning_recommendations=["Deepen system design trade-offs", "Review production monitoring patterns"],
        )

    def _mock_final_report(self, session: Dict[str, Any], qa_pairs: List[Dict[str, Any]]) -> FinalReportAI:
        scores = [float(item.get("evaluation", {}).get("score", 6.5)) for item in qa_pairs] or [6.5]
        avg_10 = sum(scores) / len(scores)
        overall = round(avg_10 * 10, 1)
        comm_scores = [float(item.get("evaluation", {}).get("communication_skills", avg_10)) for item in qa_pairs]
        tech_scores = [float(item.get("evaluation", {}).get("technical_correctness", avg_10)) for item in qa_pairs]

        comm = round((sum(comm_scores) / len(comm_scores)) * 10, 1) if comm_scores else overall
        tech = round((sum(tech_scores) / len(tech_scores)) * 10, 1) if tech_scores else overall

        return FinalReportAI(
            overall_score=overall,
            technical_knowledge_score=tech,
            communication_score=comm,
            problem_solving_score=round((tech + overall) / 2, 1),
            hr_performance_score=round((comm + overall) / 2, 1),
            strengths=[
                "Maintained consistent engagement throughout the interview",
                "Demonstrated foundational understanding of core concepts",
            ],
            weaknesses=[
                "Some answers could benefit from deeper edge-case and complexity analysis",
            ],
            incorrect_answers_summary=[
                item["question_text"] for item in qa_pairs if float(item.get("evaluation", {}).get("score", 10)) < 5.0
            ],
            correct_answer_suggestions=[
                "Use structured frameworks (Context -> Action -> Architecture -> Result) for technical and behavioral answers."
            ],
            recommended_topics=[
                "System Design Fundamentals",
                "Database Indexing & Query Optimization",
                "API Security & Error Handling",
            ],
            improvement_roadmap=[
                "Week 1: Review core data structures, database indexing, and REST API best practices.",
                "Week 2: Practice explaining 2 flagship projects with clear architecture diagrams and metrics.",
                "Week 3: Complete 3 timed mock interviews focusing on concise, structured delivery.",
            ],
            final_interviewer_feedback=(
                f"Solid performance for a {session.get('experience_level', 'Fresher')} {session.get('job_role', 'Developer')} "
                "candidate. Focus on adding concrete metrics and deeper trade-off discussions to reach top-tier readiness."
            ),
        )

    def _mock_coding_problem(
        self,
        language: CodingLanguage,
        difficulty: str,
        topic: str = "Arrays",
        mode: str = "standard",
    ) -> CodingProblemAI:
        starter_map = {
            CodingLanguage.PYTHON: (
                "import sys\n\n"
                "def solve():\n"
                "    data = sys.stdin.read().strip().split()\n"
                "    if not data:\n"
                "        return\n"
                "    n = int(data[0])\n"
                "    nums = list(map(int, data[1:1+n]))\n"
                "    target = int(data[1+n])\n"
                "    # Print two 0-based indices separated by space, or -1 -1\n"
                "    seen = {}\n"
                "    for i, val in enumerate(nums):\n"
                "        comp = target - val\n"
                "        if comp in seen:\n"
                "            print(seen[comp], i)\n"
                "            return\n"
                "        seen[val] = i\n"
                "    print(-1, -1)\n\n"
                "if __name__ == '__main__':\n"
                "    solve()\n"
            ),
            CodingLanguage.JAVASCRIPT: (
                "const fs = require('fs');\n"
                "const data = fs.readFileSync(0, 'utf8').trim().split(/\\s+/).map(Number);\n"
                "if (data.length) {\n"
                "  const n = data[0];\n"
                "  const nums = data.slice(1, 1 + n);\n"
                "  const target = data[1 + n];\n"
                "  const seen = new Map();\n"
                "  let ans = '-1 -1';\n"
                "  for (let i = 0; i < nums.length; i++) {\n"
                "    const comp = target - nums[i];\n"
                "    if (seen.has(comp)) { ans = `${seen.get(comp)} ${i}`; break; }\n"
                "    seen.set(nums[i], i);\n"
                "  }\n"
                "  console.log(ans);\n"
                "}\n"
            ),
            CodingLanguage.JAVA: (
                "import java.util.*;\n"
                "public class Main {\n"
                "    public static void main(String[] args) {\n"
                "        Scanner sc = new Scanner(System.in);\n"
                "        if (!sc.hasNextInt()) return;\n"
                "        int n = sc.nextInt();\n"
                "        int[] nums = new int[n];\n"
                "        for (int i = 0; i < n; i++) nums[i] = sc.nextInt();\n"
                "        int target = sc.nextInt();\n"
                "        Map<Integer, Integer> seen = new HashMap<>();\n"
                "        for (int i = 0; i < n; i++) {\n"
                "            int comp = target - nums[i];\n"
                "            if (seen.containsKey(comp)) {\n"
                "                System.out.println(seen.get(comp) + \" \" + i);\n"
                "                return;\n"
                "            }\n"
                "            seen.put(nums[i], i);\n"
                "        }\n"
                "        System.out.println(\"-1 -1\");\n"
                "    }\n"
                "}\n"
            ),
            CodingLanguage.CPP: (
                "#include <iostream>\n#include <unordered_map>\n#include <vector>\nusing namespace std;\n"
                "int main() {\n"
                "    int n; if (!(cin >> n)) return 0;\n"
                "    vector<int> nums(n);\n"
                "    for (int i = 0; i < n; i++) cin >> nums[i];\n"
                "    int target; cin >> target;\n"
                "    unordered_map<int, int> seen;\n"
                "    for (int i = 0; i < n; i++) {\n"
                "        int comp = target - nums[i];\n"
                "        if (seen.count(comp)) { cout << seen[comp] << ' ' << i << endl; return 0; }\n"
                "        seen[nums[i]] = i;\n"
                "    }\n"
                "    cout << \"-1 -1\" << endl;\n"
                "    return 0;\n"
                "}\n"
            ),
        }
        if mode == "debugging" and language == CodingLanguage.PYTHON:
            starter = (
                "import sys\n\n"
                "def solve():\n"
                "    data = sys.stdin.read().strip().split()\n"
                "    if not data:\n"
                "        return\n"
                "    n = int(data[0])\n"
                "    nums = list(map(int, data[1:1+n]))\n"
                "    target = int(data[1+n])\n"
                "    seen = {}\n"
                "    for i, val in enumerate(nums):\n"
                "        seen[val] = i  # BUG: inserted before checking complement!\n"
                "        comp = target - val\n"
                "        if comp in seen:\n"
                "            print(seen[comp], i)\n"
                "            return\n"
                "    print(-1, -1)\n\n"
                "if __name__ == '__main__':\n"
                "    solve()\n"
            )
            bug_exp = (
                "Bug: `seen[val] = i` is inserted BEFORE checking `if comp in seen:`. "
                "When `val == target / 2` (e.g., `3 + 3 == 6` on `[3, 2, 4]`), the element pairs with itself (`0 0`)!"
            )
        else:
            starter = starter_map[language]
            bug_exp = None

        return CodingProblemAI(
            title="Two Sum Indices" + (" (Debug Challenge)" if mode == "debugging" else ""),
            difficulty=difficulty,
            topic=topic,
            mode=mode,
            problem_statement=(
                "Given an integer array `nums` of length `n` and an integer `target`, "
                "find two distinct 0-based indices `i` and `j` (`i < j`) such that `nums[i] + nums[j] == target`. "
                "Read `n`, followed by `n` integers, followed by `target` from standard input. "
                "Print `i j` separated by a single space, or `-1 -1` if no pair exists."
            ),
            examples=[
                "Input:\n4\n2 7 11 15\n9\nOutput:\n0 1",
                "Input:\n3\n3 2 4\n6\nOutput:\n1 2",
            ],
            constraints=[
                "2 <= n <= 10^5",
                "-10^9 <= nums[i], target <= 10^9",
                "Target O(n) time complexity.",
            ],
            starter_code=starter,
            function_name="solve",
            test_cases=[
                TestCaseItem(input_data="4\n2 7 11 15\n9\n", expected_output="0 1", is_hidden=False),
                TestCaseItem(input_data="3\n3 2 4\n6\n", expected_output="1 2", is_hidden=False),
                TestCaseItem(input_data="2\n3 3\n6\n", expected_output="0 1", is_hidden=True),
                TestCaseItem(input_data="3\n1 2 3\n10\n", expected_output="-1 -1", is_hidden=True),
            ],
            hints=[
                "Hint 1 (Concept): Avoid O(n^2) nested loops by checking complements in constant time.",
                "Hint 2 (Data Structure): Use a hash map / dictionary mapping value -> index.",
                "Hint 3 (Edge Case): Check for `target - val` in the map BEFORE storing `nums[i]` so an element never pairs with itself.",
            ],
            bug_explanation=bug_exp,
        )

    def _mock_code_feedback(self, test_results: List[TestCaseResult], source_code: str) -> CodeAIFeedbackAI:
        passed = sum(1 for r in test_results if r.passed)
        total = max(len(test_results), 1)
        score = round((passed / total) * 9.0 + (0.5 if len(source_code.splitlines()) > 3 else 0.0), 1)
        return CodeAIFeedbackAI(
            time_complexity="O(n)",
            space_complexity="O(n)",
            code_quality_score=min(10.0, score),
            strengths=["Clean single-pass logic", "Handles standard input/output properly"],
            improvements=["Add explicit edge-case comments and input validation where appropriate"],
            overall_feedback=f"Passed {passed}/{total} test cases. Good algorithmic structure.",
        )


gemini_service = GeminiService()
