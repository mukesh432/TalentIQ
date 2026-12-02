import os
from typing import Any, Dict, List, Optional, Tuple
import requests


class ApiClientError(Exception):
    """Raised when the backend API returns an error or is unreachable."""

    def __init__(self, message: str, status_code: int = 500) -> None:
        super().__init__(message)
        self.status_code = status_code


class ApiClient:
    """REST API client connecting Streamlit frontend to FastAPI backend."""

    def __init__(self, base_url: Optional[str] = None) -> None:
        self.base_url = (base_url or os.getenv("BACKEND_URL", "http://127.0.0.1:8000")).rstrip("/")
        self._correlation_id: Optional[str] = None

    def _headers(self, token: Optional[str] = None) -> Dict[str, str]:
        headers: Dict[str, str] = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if self._correlation_id:
            headers["X-Correlation-ID"] = self._correlation_id
        return headers

    def _handle_response(self, resp: requests.Response) -> Any:
        if 200 <= resp.status_code < 300:
            ctype = resp.headers.get("content-type", "")
            if ctype.startswith("application/pdf") or ctype.startswith(
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ):
                return resp.content
            if not resp.content:
                return {}
            return resp.json()
        try:
            err_data = resp.json()
            detail = err_data.get("detail") or err_data.get("message") or resp.text
        except Exception:
            detail = resp.text or f"HTTP {resp.status_code}"
        raise ApiClientError(str(detail), status_code=resp.status_code)

    def _request(
        self,
        method: str,
        path: str,
        token: Optional[str] = None,
        json_data: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        files: Optional[Dict[str, Any]] = None,
        timeout: int = 60,
    ) -> Any:
        url = f"{self.base_url}{path}"
        try:
            resp = requests.request(
                method=method,
                url=url,
                headers=self._headers(token),
                json=json_data,
                params=params,
                data=data,
                files=files,
                timeout=timeout,
            )
            return self._handle_response(resp)
        except requests.exceptions.ConnectionError as exc:
            raise ApiClientError(
                f"Cannot reach backend server at {self.base_url}. Ensure FastAPI is running.",
                status_code=503,
            ) from exc
        except requests.exceptions.Timeout as exc:
            raise ApiClientError("Request timed out while waiting for AI response.", status_code=504) from exc

    # --- Health ---
    def health(self) -> Dict[str, Any]:
        return self._request("GET", "/health", timeout=5)

    # --- Auth ---
    def register(self, full_name: str, email: str, password: str, target_role: str, experience_level: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            "/api/auth/register",
            json_data={
                "full_name": full_name,
                "email": email,
                "password": password,
                "target_role": target_role,
                "experience_level": experience_level,
            },
        )

    def login(self, email: str, password: str) -> Dict[str, Any]:
        return self._request("POST", "/api/auth/login", json_data={"email": email, "password": password})

    def logout(self, token: str) -> Dict[str, Any]:
        return self._request("POST", "/api/auth/logout", token=token)

    def forgot_password(self, email: str) -> Dict[str, Any]:
        return self._request("POST", "/api/auth/forgot-password", json_data={"email": email})

    def reset_password(self, token: str, new_password: str) -> Dict[str, Any]:
        return self._request("POST", "/api/auth/reset-password", json_data={"token": token, "new_password": new_password})

    def change_password(self, token: str, current_password: str, new_password: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            "/api/auth/change-password",
            token=token,
            json_data={"current_password": current_password, "new_password": new_password},
        )

    # --- Users ---
    def get_profile(self, token: str) -> Dict[str, Any]:
        return self._request("GET", "/api/users/me", token=token)

    def update_profile(self, token: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("PUT", "/api/users/me", token=token, json_data=payload)

    def upload_profile_photo(self, token: str, filename: str, file_bytes: bytes, mime_type: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            "/api/users/me/photo",
            token=token,
            files={"file": (filename, file_bytes, mime_type)},
            timeout=30,
        )

    def delete_profile_photo(self, token: str) -> Dict[str, Any]:
        return self._request("DELETE", "/api/users/me/photo", token=token)

    def get_session_info(self, token: str) -> Dict[str, Any]:
        return self._request("GET", "/api/users/me/session", token=token)

    def export_my_data(self, token: str) -> Dict[str, Any]:
        return self._request("GET", "/api/users/me/export", token=token, timeout=30)

    def delete_account(self, token: str, confirm: bool = True) -> Dict[str, Any]:
        return self._request("DELETE", "/api/users/me", token=token, params={"confirm": str(confirm).lower()})

    # --- Resume ---
    def upload_resume(self, token: str, filename: str, file_bytes: bytes, mime_type: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            "/api/resume/upload",
            token=token,
            files={"file": (filename, file_bytes, mime_type)},
            timeout=90,
        )

    def list_resumes(self, token: str) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/resume/", token=token)

    def get_resume(self, token: str, resume_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/api/resume/{resume_id}", token=token)

    def delete_resume(self, token: str, resume_id: str) -> Dict[str, Any]:
        return self._request("DELETE", f"/api/resume/{resume_id}", token=token)

    def get_resume_studio(self, token: str, resume_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/api/resume/{resume_id}/studio", token=token)

    def match_resume_jd(self, token: str, resume_id: str, job_description: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/api/resume/{resume_id}/match-jd",
            token=token,
            json_data={"job_description": job_description},
        )

    def save_resume_version(self, token: str, resume_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", f"/api/resume/{resume_id}/versions", token=token, json_data=payload)

    def export_resume_file(self, token: str, resume_id: str, fmt: str, payload: Dict[str, Any]) -> bytes:
        return self._request(
            "POST",
            f"/api/resume/{resume_id}/export",
            token=token,
            params={"fmt": fmt},
            json_data=payload,
            timeout=30,
        )

    # --- Interviews ---
    def start_interview(self, token: str, config: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", "/api/interviews/start", token=token, json_data=config, timeout=90)

    def list_interviews(self, token: str) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/interviews/", token=token)

    def get_interview(self, token: str, interview_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/api/interviews/{interview_id}", token=token)

    def submit_answer(
        self,
        token: str,
        interview_id: str,
        question_id: str,
        answer_text: str,
        input_mode: str = "text",
        speaking_duration_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/api/interviews/{interview_id}/answer",
            token=token,
            json_data={
                "question_id": question_id,
                "answer_text": answer_text,
                "input_mode": input_mode,
                "speaking_duration_seconds": speaking_duration_seconds,
            },
            timeout=90,
        )

    def end_interview(self, token: str, interview_id: str) -> Dict[str, Any]:
        return self._request("POST", f"/api/interviews/{interview_id}/end", token=token, timeout=90)

    def delete_interview(self, token: str, interview_id: str) -> Dict[str, Any]:
        return self._request("DELETE", f"/api/interviews/{interview_id}", token=token)

    def transcribe_audio(self, token: str, filename: str, audio_bytes: bytes, language: str = "English") -> str:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "wav"
        mime_map = {
            "wav": "audio/wav",
            "webm": "audio/webm",
            "mp3": "audio/mpeg",
            "ogg": "audio/ogg",
            "m4a": "audio/mp4",
        }
        mime_type = mime_map.get(ext, "audio/wav")
        res = self._request(
            "POST",
            "/api/interviews/speech/transcribe",
            token=token,
            data={"language": language},
            files={"file": (filename, audio_bytes, mime_type)},
            timeout=45,
        )
        return res.get("transcript", "")

    # --- Coding ---
    def get_coding_languages(self, token: str) -> List[Dict[str, Any]]:
        res = self._request("GET", "/api/coding/languages", token=token)
        return res.get("languages", [])

    def generate_coding_problem(
        self,
        token: str,
        language: str,
        difficulty: str,
        job_role: str,
        topic: str = "Arrays",
        mode: str = "standard",
    ) -> Dict[str, Any]:
        return self._request(
            "POST",
            "/api/coding/problem",
            token=token,
            params={
                "language": language,
                "difficulty": difficulty,
                "job_role": job_role,
                "topic": topic,
                "mode": mode,
            },
            timeout=60,
        )

    def run_sample_code(self, token: str, problem_id: str, language: str, source_code: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            "/api/coding/run",
            token=token,
            json_data={"problem_id": problem_id, "language": language, "source_code": source_code},
            timeout=60,
        )

    def submit_code(self, token: str, problem_id: str, language: str, source_code: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            "/api/coding/submit",
            token=token,
            json_data={"problem_id": problem_id, "language": language, "source_code": source_code},
            timeout=60,
        )

    def get_coding_history(self, token: str) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/coding/history", token=token)

    def get_coding_analytics(self, token: str) -> Dict[str, Any]:
        return self._request("GET", "/api/coding/analytics", token=token)

    # --- AI Practice Arena ---
    def get_arena_catalog(self, token: str) -> Dict[str, Any]:
        return self._request("GET", "/api/arena/catalog", token=token)

    def start_arena_attempt(self, token: str, config: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", "/api/arena/start", token=token, json_data=config, timeout=90)

    def list_arena_attempts(self, token: str) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/arena/attempts", token=token)

    def get_arena_attempt(self, token: str, attempt_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/api/arena/attempts/{attempt_id}", token=token)

    def save_arena_answer(
        self, token: str, attempt_id: str, question_id: str, answer: Any, marked_for_review: bool = False
    ) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/api/arena/attempts/{attempt_id}/save",
            token=token,
            json_data={"question_id": question_id, "answer": answer, "marked_for_review": marked_for_review},
        )

    def check_arena_answer(self, token: str, attempt_id: str, question_id: str, answer: Any) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/api/arena/attempts/{attempt_id}/check",
            token=token,
            json_data={"question_id": question_id, "answer": answer},
        )

    def submit_arena_attempt(self, token: str, attempt_id: str) -> Dict[str, Any]:
        return self._request("POST", f"/api/arena/attempts/{attempt_id}/submit", token=token, timeout=90)

    def get_arena_recommendations(self, token: str) -> Dict[str, Any]:
        return self._request("GET", "/api/arena/recommendations", token=token)

    # --- Notes to Quiz ---
    def upload_study_document(self, token: str, filename: str, file_bytes: bytes, mime_type: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            "/api/notes/upload",
            token=token,
            files={"file": (filename, file_bytes, mime_type)},
            timeout=90,
        )

    def list_study_documents(self, token: str) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/notes/", token=token)

    def delete_study_document(self, token: str, doc_id: str) -> Dict[str, Any]:
        return self._request("DELETE", f"/api/notes/{doc_id}", token=token)

    def generate_notes_quiz(self, token: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", "/api/notes/generate-quiz", token=token, json_data=payload, timeout=90)

    def download_notes_quiz_pdf(self, token: str, attempt_id: str) -> bytes:
        return self._request("GET", f"/api/notes/attempts/{attempt_id}/pdf", token=token, timeout=30)

    # --- Analytics & Feedback ---
    def get_dashboard_analytics(self, token: str) -> Dict[str, Any]:
        return self._request("GET", "/api/analytics/dashboard", token=token)

    def get_unified_analytics(
        self,
        token: str,
        days: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        params: Dict[str, Any] = {}
        if days:
            params["days"] = days
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        return self._request("GET", "/api/analytics/unified", token=token, params=params)

    def get_ai_insights(
        self,
        token: str,
        days: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        params: Dict[str, Any] = {}
        if days:
            params["days"] = days
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        return self._request("POST", "/api/analytics/insights", token=token, params=params, timeout=60)

    def get_prep_plan(self, token: str) -> Dict[str, Any]:
        return self._request("GET", "/api/analytics/prep-plan", token=token)

    def toggle_prep_plan_task(self, token: str, task_id: str, completed: bool) -> Dict[str, Any]:
        return self._request("PUT", f"/api/analytics/prep-plan/{task_id}", token=token, json_data={"completed": completed})

    def list_reports(self, token: str) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/feedback/", token=token)

    def get_report(self, token: str, interview_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/api/feedback/{interview_id}", token=token)

    def download_report_pdf(self, token: str, interview_id: str) -> bytes:
        return self._request("GET", f"/api/feedback/{interview_id}/pdf", token=token, timeout=30)

    # --- PDF Report Studio ---
    def get_report_catalog(self, token: str) -> List[Dict[str, Any]]:
        res = self._request("GET", "/api/feedback/studio/catalog", token=token)
        return res.get("categories", [])

    def generate_studio_report(self, token: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", "/api/feedback/studio/generate", token=token, json_data=payload, timeout=60)

    def list_report_history(self, token: str) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/feedback/studio/history", token=token)

    def download_studio_report_pdf(self, token: str, report_id: str) -> bytes:
        return self._request("GET", f"/api/feedback/studio/download/{report_id}", token=token, timeout=30)

    # --- Voice / Speech ---
    def get_voice_catalog(self, token: str) -> dict:
        return self._request("GET", "/api/interviews/speech/voices", token=token)

    def test_voice(
        self,
        token: str,
        voice_id: str = "en-US-AriaNeural",
        speaking_speed: float = 1.0,
        pitch: int = 0,
        language: str = "English",
        voice_gender: str = "Female",
        accent: str = "American English",
        text: str = "Hello! I am your AI interviewer. This is a voice preview.",
    ) -> dict:
        return self._request(
            "POST",
            "/api/interviews/speech/test-voice",
            token=token,
            data={
                "text": text,
                "voice_id": voice_id,
                "speaking_speed": speaking_speed,
                "pitch": pitch,
                "language": language,
                "voice_gender": voice_gender,
                "accent": accent,
            },
            timeout=30,
        )


api_client = ApiClient()
