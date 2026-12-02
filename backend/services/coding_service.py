import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.config import get_settings
from backend.database.connection import get_collection
from backend.database.models import serialize_doc, serialize_docs, utc_now
from backend.services.gemini_service import gemini_service
from backend.utils.validators import validate_object_id
from shared.schemas.coding import CodingLanguage, TestCaseItem, TestCaseResult

logger = logging.getLogger(__name__)


class CodingService:
    """Handles coding problem generation and isolated subprocess sandbox execution."""

    def get_supported_languages(self) -> List[Dict[str, Any]]:
        """Detect which programming language runtimes are actually installed on this host."""
        return [
            {"language": "python", "label": "Python", "available": True},
            {"language": "javascript", "label": "JavaScript (Node.js)", "available": bool(shutil.which("node"))},
            {"language": "java", "label": "Java (JDK)", "available": bool(shutil.which("javac") and shutil.which("java"))},
            {"language": "cpp", "label": "C++ (g++)", "available": bool(shutil.which("g++"))},
        ]

    def generate_problem(
        self,
        user_id: str,
        language: CodingLanguage,
        difficulty: str,
        job_role: str,
        topic: str = "Arrays",
        mode: str = "standard",
    ) -> Dict[str, Any]:
        latest_resume = get_collection("resumes").find_one({"user_id": user_id}, sort=[("uploaded_at", -1)])
        skills = latest_resume.get("analysis", {}).get("technical_skills", []) if latest_resume else []

        problem_ai = gemini_service.generate_coding_problem(
            language=language,
            difficulty=difficulty,
            job_role=job_role,
            resume_skills=skills,
            topic=topic,
            mode=mode,
        )
        doc = {
            "user_id": user_id,
            "language": language.value,
            **problem_ai.model_dump(),
            "created_at": utc_now(),
        }
        res = get_collection("coding_problems").insert_one(doc)
        doc["_id"] = res.inserted_id
        serialized = serialize_doc(doc)
        assert serialized is not None
        return serialized

    def run_sample_tests(
        self,
        user_id: str,
        problem_id: str,
        language: CodingLanguage,
        source_code: str,
    ) -> Dict[str, Any]:
        """Run code in the isolated sandbox against public sample test cases only (no DB save)."""
        p_oid = validate_object_id(problem_id, "problem_id")
        prob_doc = get_collection("coding_problems").find_one({"_id": p_oid, "user_id": user_id})
        if not prob_doc:
            raise KeyError("Coding problem not found.")

        all_cases = [TestCaseItem(**tc) for tc in prob_doc.get("test_cases", [])]
        sample_cases = [tc for tc in all_cases if not tc.is_hidden] or all_cases[:2]
        results = self._run_in_sandbox(language, source_code, sample_cases)
        passed_cases = sum(1 for r in results if r.passed)
        return {
            "problem_id": problem_id,
            "language": language.value,
            "total_cases": len(results),
            "passed_cases": passed_cases,
            "all_passed": passed_cases == len(results) and len(results) > 0,
            "results": [r.model_dump() for r in results],
        }

    def evaluate_submission(
        self,
        user_id: str,
        problem_id: str,
        language: CodingLanguage,
        source_code: str,
    ) -> Dict[str, Any]:
        p_oid = validate_object_id(problem_id, "problem_id")
        prob_doc = get_collection("coding_problems").find_one({"_id": p_oid, "user_id": user_id})
        if not prob_doc:
            raise KeyError("Coding problem not found.")

        test_cases = [TestCaseItem(**tc) for tc in prob_doc.get("test_cases", [])]
        results = self._run_in_sandbox(language, source_code, test_cases)

        ai_feedback = gemini_service.evaluate_code_submission(
            problem_title=prob_doc["title"],
            problem_statement=prob_doc["problem_statement"],
            language=language,
            source_code=source_code,
            test_results=results,
        )

        # Mask hidden test case raw I/O details in API response while keeping pass/fail & timing
        masked_results: List[Dict[str, Any]] = []
        for r in results:
            d = r.model_dump()
            if r.is_hidden:
                d["input_data"] = "[Hidden Test Case]"
                d["expected_output"] = "[Hidden]"
                d["actual_output"] = "[Hidden]" if r.passed else "[Hidden — Output Mismatch]"
            masked_results.append(d)

        passed_cases = sum(1 for r in results if r.passed)
        submission_doc = {
            "user_id": user_id,
            "problem_id": problem_id,
            "problem_title": prob_doc.get("title", "Coding Problem"),
            "difficulty": prob_doc.get("difficulty", "Medium"),
            "topic": prob_doc.get("topic", "Arrays"),
            "mode": prob_doc.get("mode", "standard"),
            "language": language.value,
            "source_code": source_code,
            "total_cases": len(results),
            "passed_cases": passed_cases,
            "all_passed": passed_cases == len(results) and len(results) > 0,
            "results": masked_results,
            "ai_feedback": ai_feedback.model_dump(),
            "submitted_at": utc_now(),
        }
        get_collection("coding_submissions").insert_one(submission_doc)
        submission_doc.pop("_id", None)
        return submission_doc

    def get_submission_history(self, user_id: str) -> List[Dict[str, Any]]:
        cursor = get_collection("coding_submissions").find({"user_id": user_id}).sort("submitted_at", -1).limit(100)
        return serialize_docs(cursor)

    def get_coding_analytics(self, user_id: str) -> Dict[str, Any]:
        subs = list(get_collection("coding_submissions").find({"user_id": user_id}).sort("submitted_at", -1))
        attempted = len(subs)
        solved_pids = {s["problem_id"] for s in subs if s.get("all_passed")}
        attempted_pids = {s["problem_id"] for s in subs}
        solved_count = sum(1 for s in subs if s.get("all_passed"))
        success_rate = round((solved_count / attempted) * 100.0, 1) if attempted else 0.0

        by_diff: Dict[str, Dict[str, int]] = {}
        by_topic: Dict[str, Dict[str, int]] = {}
        for s in subs:
            d = s.get("difficulty", "Medium")
            t = s.get("topic", "Arrays")
            by_diff.setdefault(d, {"attempted": 0, "solved": 0})
            by_diff[d]["attempted"] += 1
            if s.get("all_passed"):
                by_diff[d]["solved"] += 1

            by_topic.setdefault(t, {"attempted": 0, "solved": 0})
            by_topic[t]["attempted"] += 1
            if s.get("all_passed"):
                by_topic[t]["solved"] += 1

        return {
            "total_submissions": attempted,
            "unique_problems_attempted": len(attempted_pids),
            "unique_problems_solved": len(solved_pids),
            "success_rate": success_rate,
            "by_difficulty": by_diff,
            "by_topic": by_topic,
        }

    def _run_in_sandbox(
        self,
        language: CodingLanguage,
        source_code: str,
        test_cases: List[TestCaseItem],
    ) -> List[TestCaseResult]:
        """Execute user code in an isolated temporary directory subprocess with strict timeout."""
        if len(source_code) > 50_000:
            return [
                TestCaseResult(
                    case_number=idx,
                    passed=False,
                    is_hidden=tc.is_hidden,
                    input_data=tc.input_data,
                    expected_output=tc.expected_output.strip(),
                    actual_output="",
                    error="Source code exceeds maximum allowed length (50,000 characters).",
                    execution_time_ms=0.0,
                )
                for idx, tc in enumerate(test_cases, start=1)
            ]

        settings = get_settings()
        timeout_sec = settings.CODE_EXEC_TIMEOUT_SECONDS
        results: List[TestCaseResult] = []

        with tempfile.TemporaryDirectory(prefix="code_sandbox_") as tmpdir:
            # Minimal sanitized environment so user code cannot read secrets like GEMINI_API_KEY,
            # while providing isolated TEMP/TMP inside the sandbox directory for compilers like g++.
            safe_env = {
                "PATH": os.environ.get("PATH", ""),
                "SystemRoot": os.environ.get("SystemRoot", ""),
                "PYTHONDONTWRITEBYTECODE": "1",
                "TEMP": tmpdir,
                "TMP": tmpdir,
            }
            tmp_path = Path(tmpdir)
            cmd, compile_err = self._prepare_command(language, source_code, tmp_path, safe_env, timeout_sec)
            if compile_err is not None:
                for idx, tc in enumerate(test_cases, start=1):
                    results.append(
                        TestCaseResult(
                            case_number=idx,
                            passed=False,
                            input_data=tc.input_data,
                            expected_output=tc.expected_output.strip(),
                            actual_output="",
                            error=compile_err,
                            execution_time_ms=0.0,
                        )
                    )
                return results

            assert cmd is not None
            for idx, tc in enumerate(test_cases, start=1):
                start = time.perf_counter()
                try:
                    proc = subprocess.run(
                        cmd,
                        input=tc.input_data,
                        capture_output=True,
                        text=True,
                        timeout=timeout_sec,
                        cwd=tmpdir,
                        env=safe_env,
                    )
                    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
                    actual = ((proc.stdout or "")[:10000]).strip()
                    err = ((proc.stderr or "")[:4000]).strip() if proc.returncode != 0 else None
                    passed = proc.returncode == 0 and actual == tc.expected_output.strip()
                    results.append(
                        TestCaseResult(
                            case_number=idx,
                            passed=passed,
                            is_hidden=tc.is_hidden,
                            input_data=tc.input_data,
                            expected_output=tc.expected_output.strip(),
                            actual_output=actual,
                            error=err,
                            execution_time_ms=elapsed_ms,
                        )
                    )
                except subprocess.TimeoutExpired:
                    results.append(
                        TestCaseResult(
                            case_number=idx,
                            passed=False,
                            is_hidden=tc.is_hidden,
                            input_data=tc.input_data,
                            expected_output=tc.expected_output.strip(),
                            actual_output="",
                            error=f"Time Limit Exceeded ({timeout_sec}s)",
                            execution_time_ms=timeout_sec * 1000.0,
                        )
                    )
                except Exception as exc:
                    results.append(
                        TestCaseResult(
                            case_number=idx,
                            passed=False,
                            input_data=tc.input_data,
                            expected_output=tc.expected_output.strip(),
                            actual_output="",
                            error=str(exc),
                            execution_time_ms=0.0,
                        )
                    )
        return results

    def _prepare_command(
        self,
        language: CodingLanguage,
        source_code: str,
        tmp_path: Path,
        safe_env: Dict[str, str],
        timeout_sec: int,
    ) -> tuple[Optional[List[str]], Optional[str]]:
        if language == CodingLanguage.PYTHON:
            script = tmp_path / "solution.py"
            script.write_text(source_code, encoding="utf-8")
            return [sys.executable, "-I", str(script)], None

        if language == CodingLanguage.JAVASCRIPT:
            node_bin = shutil.which("node")
            if not node_bin:
                return None, "Node.js runtime is not installed on this server."
            script = tmp_path / "solution.js"
            script.write_text(source_code, encoding="utf-8")
            return [node_bin, str(script)], None

        if language == CodingLanguage.JAVA:
            javac_bin = shutil.which("javac")
            java_bin = shutil.which("java")
            if not javac_bin or not java_bin:
                return None, "Java JDK (javac/java) is not installed on this server."
            src = tmp_path / "Main.java"
            src.write_text(source_code, encoding="utf-8")
            comp = subprocess.run(
                [javac_bin, str(src)],
                capture_output=True,
                text=True,
                timeout=timeout_sec + 5,
                cwd=str(tmp_path),
                env=safe_env,
            )
            if comp.returncode != 0:
                return None, f"Compilation Error:\n{comp.stderr.strip()[:2000]}"
            return [java_bin, "-Xmx256m", "-cp", str(tmp_path), "Main"], None

        if language == CodingLanguage.CPP:
            gpp_bin = shutil.which("g++")
            if not gpp_bin:
                return None, "C++ compiler (g++) is not installed on this server."
            src = tmp_path / "main.cpp"
            exe = tmp_path / ("main.exe" if os.name == "nt" else "main")
            src.write_text(source_code, encoding="utf-8")
            comp = subprocess.run(
                [gpp_bin, "-O2", str(src), "-o", str(exe)],
                capture_output=True,
                text=True,
                timeout=timeout_sec + 5,
                cwd=str(tmp_path),
                env=safe_env,
            )
            if comp.returncode != 0:
                return None, f"Compilation Error:\n{comp.stderr.strip()[:2000]}"
            return [str(exe)], None

        return None, f"Unsupported language: {language}"


coding_service = CodingService()
