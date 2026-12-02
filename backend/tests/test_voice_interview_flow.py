import io
import struct
import wave
from streamlit.testing.v1 import AppTest

from frontend.api_client import api_client
from backend.tests.test_frontend_pages import _bridge_api_client_to_testclient


def _make_dummy_wav(duration_sec: float = 0.5, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    n_samples = int(duration_sec * sample_rate)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack("<" + "h" * n_samples, *([100] * n_samples)))
    buf.seek(0)
    return buf.read()


def test_voice_transcription_duplicate_prevention_and_completion(client, registered_user):
    headers = registered_user["headers"]
    wav_bytes = _make_dummy_wav()

    # 1. Start interview
    start = client.post(
        "/api/interviews/start",
        headers=headers,
        json={
            "interview_type": "Technical",
            "job_role": "Python Developer",
            "total_questions": 2,
            "language": "English",
            "voice_gender": "Female",
        },
    )
    assert start.status_code == 201
    session = start.json()
    interview_id = session["id"]
    q1_id = session["questions"][0]["id"]

    # 2. Automatic speech transcription
    trans = client.post(
        "/api/interviews/speech/transcribe",
        headers=headers,
        data={"language": "English"},
        files={"file": ("answer.wav", wav_bytes, "audio/wav")},
    )
    assert trans.status_code == 200
    transcript = trans.json()["transcript"]
    assert len(transcript) > 0

    # 3. Submit transcribed voice answer
    turn1 = client.post(
        f"/api/interviews/{interview_id}/answer",
        headers=headers,
        json={
            "question_id": q1_id,
            "answer_text": transcript,
            "input_mode": "voice",
            "speaking_duration_seconds": 6.2,
        },
    )
    assert turn1.status_code == 200
    assert turn1.json()["status"] == "in_progress"
    q2_id = turn1.json()["next_question"]["id"]

    # 4. Duplicate submission for same question_id must be rejected
    dup = client.post(
        f"/api/interviews/{interview_id}/answer",
        headers=headers,
        json={"question_id": q1_id, "answer_text": "Duplicate attempt", "input_mode": "voice"},
    )
    assert dup.status_code == 400

    # 5. Submit Q2 voice answer -> completes interview
    turn2 = client.post(
        f"/api/interviews/{interview_id}/answer",
        headers=headers,
        json={
            "question_id": q2_id,
            "answer_text": "I use FastAPI, Pydantic validation, and MongoDB indexes for scalable APIs.",
            "input_mode": "voice",
            "speaking_duration_seconds": 8.4,
        },
    )
    assert turn2.status_code == 200
    assert turn2.json()["status"] == "completed"
    assert turn2.json()["closing_statement"]


def test_audio_validation_errors(client, registered_user):
    headers = registered_user["headers"]

    # Empty audio file
    empty_resp = client.post(
        "/api/interviews/speech/transcribe",
        headers=headers,
        data={"language": "English"},
        files={"file": ("empty.wav", b"", "audio/wav")},
    )
    assert empty_resp.status_code == 400

    # Unsupported audio format
    bad_ext = client.post(
        "/api/interviews/speech/transcribe",
        headers=headers,
        data={"language": "English"},
        files={"file": ("bad.txt", b"not audio", "text/plain")},
    )
    assert bad_ext.status_code == 400


def test_live_interview_ui_controls_pause_and_fallback(client, registered_user, monkeypatch):
    monkeypatch.setattr(api_client, "_request", _bridge_api_client_to_testclient(client))
    headers = registered_user["headers"]

    start = client.post(
        "/api/interviews/start",
        headers=headers,
        json={"interview_type": "Mixed", "job_role": "Full Stack Developer", "total_questions": 2},
    )
    assert start.status_code == 201
    session = start.json()

    at = AppTest.from_file("frontend/app.py", default_timeout=15)
    at.session_state["auth_token"] = registered_user["token"]
    at.session_state["user_email"] = registered_user["email"]
    at.session_state["user_name"] = "Test Candidate"
    at.session_state["user_id"] = registered_user["user_id"]
    at.session_state["nav_page"] = "Live Interview"
    at.session_state["active_interview"] = session
    at.run()

    assert not at.exception
    assert any("Live AI Voice Interview Room" in m.value for m in at.markdown)

    # Toggle Pause Interview
    pause_btn = next(b for b in at.button if b.label == "Pause Interview")
    pause_btn.click().run()
    assert not at.exception
    assert at.session_state["interview_paused"] is True
    assert any(b.label == "Resume Interview" for b in at.button)

    # Resume Interview
    resume_btn = next(b for b in at.button if b.label == "Resume Interview")
    resume_btn.click().run()
    assert at.session_state["interview_paused"] is False

    # End Interview cleanly (with confirmation dialog)
    end_btn = next(b for b in at.button if b.label == "End Interview")
    end_btn.click().run()
    assert not at.exception
    confirm_end_btn = next(b for b in at.button if b.label == "Yes, End & Generate Report")
    confirm_end_btn.click().run()
    assert not at.exception
    assert at.session_state["active_interview"]["status"] == "completed"


def test_live_timer_hms_formatting_and_stale_session_clamp():
    from datetime import datetime, timedelta, timezone
    from frontend.pages.live_interview import _elapsed_label, _format_hms

    assert _format_hms(0) == "00:00:00"
    assert _format_hms(3665) == "01:01:05"

    # Stale session from 3 days ago must NOT show 4596:50; clamps to 00:00:00
    three_days_ago = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    label = _elapsed_label(three_days_ago, 20)
    assert label == "00:00:00 / 00:20:00"

    # Recent session started 45s ago formats accurately in HH:MM:SS
    recent = (datetime.now(timezone.utc) - timedelta(seconds=45)).isoformat()
    label_recent = _elapsed_label(recent, 20)
    assert label_recent.endswith("/ 00:20:00")
    assert not label_recent.startswith("4596")


def test_male_voice_never_falls_back_to_female_gtts(monkeypatch):
    import asyncio
    from backend.config import get_settings
    from backend.services.speech_service import speech_service

    settings = get_settings()
    monkeypatch.setattr(settings, "MOCK_AI", False)
    monkeypatch.setattr(settings, "TTS_PROVIDER", "gtts")

    b64, mime = asyncio.run(
        speech_service.synthesize_speech(
            text="Hello candidate.",
            language="English",
            voice_gender="Male",
            voice_id="en-US-GuyNeural",
        )
    )
    assert b64 is None and mime is None
    monkeypatch.setattr(settings, "MOCK_AI", True)


def test_voice_preview_endpoint_returns_engine_metadata(client, registered_user):
    res = client.post(
        "/api/interviews/speech/test-voice",
        headers=registered_user["headers"],
        data={
            "text": "Hello candidate, this is a voice preview.",
            "voice_id": "en-US-AriaNeural",
            "speaking_speed": "1.25",
            "pitch": "0",
            "language": "English",
            "voice_gender": "Female",
            "accent": "American English",
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert "audio_base64" in body
    assert "audio_mime_type" in body
    assert "tts_engine_used" in body
    assert "error" in body


def test_manual_text_answer_submission_and_duplicate_rejection(client, registered_user):
    headers = registered_user["headers"]
    start = client.post(
        "/api/interviews/start",
        headers=headers,
        json={
            "interview_type": "Technical",
            "job_role": "Backend Engineer",
            "total_questions": 2,
            "language": "English",
            "voice_gender": "Male",
        },
    )
    assert start.status_code == 201
    sess = start.json()
    sid = sess["id"]
    q1_id = sess["questions"][0]["id"]

    # Submit manual text answer
    turn1 = client.post(
        f"/api/interviews/{sid}/answer",
        headers=headers,
        json={
            "question_id": q1_id,
            "answer_text": "REST APIs use stateless HTTP methods and status codes.",
            "input_mode": "text",
        },
    )
    assert turn1.status_code == 200
    assert turn1.json()["questions_answered"] == 1
    assert turn1.json()["next_question"] is not None

    # Duplicate submission for same question_id rejected cleanly (400)
    dup = client.post(
        f"/api/interviews/{sid}/answer",
        headers=headers,
        json={
            "question_id": q1_id,
            "answer_text": "Duplicate retry attempt.",
            "input_mode": "text",
        },
    )
    assert dup.status_code == 400


def test_theme_header_branding_css_present(monkeypatch):
    from frontend.styles import theme as theme_mod

    captured = []
    monkeypatch.setattr(theme_mod.st, "markdown", lambda body, **kw: captured.append(body))

    for mode in ("dark", "light"):
        captured.clear()
        theme_mod.inject_theme_css(mode)
        css = captured[0]
        assert 'content: "TalentIQ";' in css
        assert 'content: "AI-Based Interview Preparation Platform";' in css


def test_submit_answer_recovers_after_next_question_gemini_failure_without_duplicate_save(client, registered_user, monkeypatch):
    from backend.services.gemini_service import GeminiServiceError, gemini_service

    headers = registered_user["headers"]
    start = client.post(
        "/api/interviews/start",
        headers=headers,
        json={
            "interview_type": "Technical",
            "job_role": "Backend Engineer",
            "total_questions": 2,
            "language": "English",
            "voice_gender": "Female",
        },
    )
    assert start.status_code == 201
    sid = start.json()["id"]
    q1_id = start.json()["questions"][0]["id"]

    real_gen_next = gemini_service.generate_next_question

    def _fail_next(*args, **kwargs):
        raise GeminiServiceError("429 RESOURCE_EXHAUSTED quota")

    monkeypatch.setattr(gemini_service, "generate_next_question", _fail_next)

    # First attempt: evaluation saves, next_question fails -> 502 (session NOT locked!)
    r_fail = client.post(
        f"/api/interviews/{sid}/answer",
        headers=headers,
        json={"question_id": q1_id, "answer_text": "FastAPI uses ASGI and Pydantic.", "input_mode": "text"},
    )
    assert r_fail.status_code == 502

    # Retry after Gemini recovers: reuses saved evaluation, does NOT duplicate answer, generates Q2!
    monkeypatch.setattr(gemini_service, "generate_next_question", real_gen_next)
    r_ok = client.post(
        f"/api/interviews/{sid}/answer",
        headers=headers,
        json={"question_id": q1_id, "answer_text": "FastAPI uses ASGI and Pydantic.", "input_mode": "text"},
    )
    assert r_ok.status_code == 200, r_ok.text
    body = r_ok.json()
    assert body["questions_answered"] == 1
    assert body["next_question"] is not None
    assert body["next_question"]["question_number"] == 2

    # Subsequent duplicate submission for Q1 is now rejected cleanly (400)
    r_dup = client.post(
        f"/api/interviews/{sid}/answer",
        headers=headers,
        json={"question_id": q1_id, "answer_text": "Duplicate.", "input_mode": "text"},
    )
    assert r_dup.status_code == 400


def test_transcribe_audio_timeout_returns_504(client, registered_user, monkeypatch):
    import time
    from backend.services import speech_service as sp_mod

    wav_bytes = _make_dummy_wav()

    def _slow_stt(*args, **kwargs):
        time.sleep(0.05)
        return "delayed"

    import asyncio as aio
    real_wait_for = aio.wait_for

    async def _fast_timeout(coro, timeout=None):
        if hasattr(coro, "close"):
            coro.close()
        raise aio.TimeoutError()

    monkeypatch.setattr("backend.routes.interviews.asyncio.wait_for", _fast_timeout)
    res = client.post(
        "/api/interviews/speech/transcribe",
        headers=registered_user["headers"],
        data={"language": "English"},
        files={"file": ("answer.wav", wav_bytes, "audio/wav")},
    )
    assert res.status_code == 504
    assert "timed out" in res.json()["detail"].lower()


def test_question_state_synchronization_q1_to_q2_to_q3_and_error_cleanup(client, registered_user, monkeypatch):
    from backend.services.gemini_service import GeminiServiceError, gemini_service
    from frontend.pages.live_interview import _submit_evaluated_answer
    import streamlit as st

    headers = registered_user["headers"]
    start = client.post(
        "/api/interviews/start",
        headers=headers,
        json={
            "interview_type": "Technical",
            "job_role": "Full Stack Developer",
            "total_questions": 4,
            "language": "English",
            "voice_gender": "Female",
        },
    )
    assert start.status_code == 201
    session = start.json()
    sid = session["id"]
    q1_id = session["questions"][0]["id"]

    # Case 3: Simulated failure on Q1 next-question generation must NOT advance questions_answered in DB
    real_gen_next = gemini_service.generate_next_question
    monkeypatch.setattr(gemini_service, "generate_next_question", lambda *a, **kw: (_ for _ in ()).throw(GeminiServiceError("429 quota")))
    r_fail = client.post(
        f"/api/interviews/{sid}/answer",
        headers=headers,
        json={"question_id": q1_id, "answer_text": "My Q1 answer.", "input_mode": "text"},
    )
    assert r_fail.status_code == 502
    detail_after_fail = client.get(f"/api/interviews/{sid}", headers=headers).json()
    assert detail_after_fail["questions_answered"] == 0
    assert len(detail_after_fail["questions"]) == 1

    # Restore Gemini and submit via _submit_evaluated_answer (verifying Case 1 & Case 5 error cleanup)
    monkeypatch.setattr(gemini_service, "generate_next_question", real_gen_next)
    monkeypatch.setattr(api_client, "_request", _bridge_api_client_to_testclient(client))
    st.session_state[f"failed_audio_{q1_id}"] = {"error": "old"}
    st.session_state[f"last_audio_error_{q1_id}"] = {"stage": "Transcribing", "message": "old", "cid": "1234"}
    st.session_state[f"voice_error_nonce_{q1_id}"] = 2

    _submit_evaluated_answer(registered_user["token"], session, q1_id, "My Q1 answer.", "text")
    assert session["questions_answered"] == 1
    assert session["questions"][-1]["question_number"] == 2
    assert f"failed_audio_{q1_id}" not in st.session_state
    assert f"last_audio_error_{q1_id}" not in st.session_state
    assert f"voice_error_nonce_{q1_id}" not in st.session_state

    # Case 2: Submit Q2 -> Q3 displayed everywhere
    q2_id = session["questions"][-1]["id"]
    _submit_evaluated_answer(registered_user["token"], session, q2_id, "My Q2 answer.", "text")
    assert session["questions_answered"] == 2
    assert session["questions"][-1]["question_number"] == 3
    detail_q3 = client.get(f"/api/interviews/{sid}", headers=headers).json()
    assert detail_q3["questions_answered"] == 2
    assert detail_q3["questions"][-1]["id"] == session["questions"][-1]["id"]
