import base64
import html
import time
import uuid
from datetime import datetime, timezone
import streamlit as st

from frontend.api_client import ApiClientError, api_client
from frontend.components.audio_recorder import render_tts_audio_player
from frontend.components.avatar import get_avatar_data_uri, render_interviewer_avatar
from frontend.components.cards import (
    render_confirmation_dialog,
    render_empty_state,
    render_kpi_card,
    render_page_header,
    render_pills,
)
from frontend.components.voice_interview_widget import render_voice_interview_widget


def _format_hms(total_seconds: int) -> str:
    """Format non-negative seconds strictly as HH:MM:SS."""
    secs_total = max(0, int(total_seconds))
    hours, rem = divmod(secs_total, 3600)
    mins, secs = divmod(rem, 60)
    return f"{hours:02d}:{mins:02d}:{secs:02d}"


def _sync_timer_state(interview_id: str, started_at_str: str, is_paused: bool) -> int:
    """Maintain accurate, pause-aware per-session elapsed seconds across Streamlit reruns."""
    timers = st.session_state.setdefault("interview_timers", {})
    now_ts = time.time()

    if interview_id not in timers:
        init_elapsed = 0
        try:
            started = datetime.fromisoformat(started_at_str.replace("Z", "+00:00"))
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            raw_diff = max(0, int((datetime.now(timezone.utc) - started).total_seconds()))
            # Only seed from started_at if the session was genuinely started recently (<= 10 min);
            # stale resumed sessions from earlier days start fresh from 00:00:00 instead of 4596:50.
            if raw_diff <= 600:
                init_elapsed = raw_diff
        except Exception:
            init_elapsed = 0
        timers[interview_id] = {
            "accumulated_sec": init_elapsed,
            "segment_start": None if is_paused else now_ts,
        }

    entry = timers[interview_id]
    if is_paused:
        if entry["segment_start"] is not None:
            entry["accumulated_sec"] += max(0, int(now_ts - entry["segment_start"]))
            entry["segment_start"] = None
        return int(entry["accumulated_sec"])

    if entry["segment_start"] is None:
        entry["segment_start"] = now_ts
    return int(entry["accumulated_sec"] + max(0, int(now_ts - entry["segment_start"])))


def _elapsed_label(
    started_at_str: str,
    duration_minutes: int,
    interview_id: str = "",
    is_paused: bool = False,
) -> str:
    if interview_id:
        elapsed_sec = _sync_timer_state(interview_id, started_at_str, is_paused)
    else:
        try:
            started = datetime.fromisoformat(started_at_str.replace("Z", "+00:00"))
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            raw_diff = max(0, int((datetime.now(timezone.utc) - started).total_seconds()))
            elapsed_sec = raw_diff if raw_diff <= 600 else 0
        except Exception:
            elapsed_sec = 0
    return f"{_format_hms(elapsed_sec)} / {_format_hms(max(1, int(duration_minutes)) * 60)}"


def _submit_evaluated_answer(
    token: str,
    session: dict,
    question_id: str,
    answer_text: str,
    input_mode: str,
    speaking_duration_seconds: float | None = None,
) -> None:
    """Submit answer to backend, update session state, and advance to next question."""
    interview_id = session["id"]
    answered_q = int(session.get("questions_answered", 0))
    turn = api_client.submit_answer(
        token=token,
        interview_id=interview_id,
        question_id=question_id,
        answer_text=answer_text,
        input_mode=input_mode,
        speaking_duration_seconds=speaking_duration_seconds,
    )
    st.session_state["last_evaluation"] = turn.get("evaluation")
    st.session_state["last_transcript"] = answer_text
    session["questions_answered"] = turn.get("questions_answered", answered_q + 1)
    session["status"] = turn.get("status", "in_progress")

    if turn.get("next_question"):
        nq = turn["next_question"]
        existing_ids = {q.get("id") for q in session.get("questions", [])}
        if nq.get("id") not in existing_ids:
            session["questions"].append(nq)
    if turn.get("closing_statement"):
        session["closing_statement"] = turn["closing_statement"]
        st.session_state["closing_audio_base64"] = turn.get("closing_audio_base64")
        st.session_state["closing_audio_mime_type"] = turn.get("closing_audio_mime_type")

    # Atomically clear all temporary recording/error/retry states belonging to the completed question
    for prefix in (
        "failed_audio_",
        "last_audio_error_",
        "transcribed_attempt_",
        "expand_manual_",
        "voice_error_nonce_",
        "voice_retry_nonce_",
    ):
        st.session_state.pop(f"{prefix}{question_id}", None)

    st.session_state["active_interview"] = session


def render_live_interview_page(token: str) -> None:
    render_page_header(
        "Live AI Voice Interview Room",
        "Automated hands-free AI voice interview with real-time silence detection and adaptive follow-ups.",
        badge="Voice Room",
    )

    session = st.session_state.get("active_interview")
    if not session:
        try:
            all_sessions = api_client.list_interviews(token)
            in_prog = next((s for s in all_sessions if s.get("status") == "in_progress"), None)
            if in_prog:
                session = api_client.get_interview(token, in_prog["id"])
                st.session_state["active_interview"] = session
        except ApiClientError as exc:
            st.error(f"Could not check existing sessions: {exc}")

    if not session:
        render_empty_state(
            "No Active Interview Session",
            "Go to 'Interview Setup' to configure your role, upload a resume, and start an automated AI voice interview.",
        )
        if st.button("Go to Interview Setup", type="primary"):
            st.session_state["nav_page"] = "Interview Setup"
            st.rerun()
        return

    interview_id = session["id"]
    status = session.get("status", "in_progress")
    total_q = int(session.get("total_questions", 6))
    answered_q = int(session.get("questions_answered", 0))
    questions = session.get("questions", [])
    current_q = questions[-1] if questions else None
    current_q_num = int(current_q.get("question_number", len(questions))) if current_q else min(answered_q + 1, total_q)
    progress_val = min(1.0, answered_q / max(total_q, 1))
    is_paused = st.session_state.get("interview_paused", False)

    # Top Controls: Progress + Timer + Pause/Resume + End
    h1, h2, h3, h4 = st.columns([3, 1.8, 1.3, 1.3])
    with h1:
        st.progress(progress_val, text=f"Question {min(current_q_num, total_q)} of {total_q} ({answered_q} answered)")
    with h2:
        st.metric(
            "Elapsed / Duration",
            _elapsed_label(
                str(session.get("started_at", "")),
                session.get("duration_minutes", 20),
                interview_id=interview_id,
                is_paused=is_paused or status != "in_progress",
            ),
        )
    with h3:
        if status == "in_progress":
            pause_label = "Resume Interview" if is_paused else "Pause Interview"
            if st.button(pause_label, use_container_width=True):
                new_paused = not is_paused
                _sync_timer_state(interview_id, str(session.get("started_at", "")), new_paused)
                st.session_state["interview_paused"] = new_paused
                st.rerun()
    with h4:
        if status == "in_progress":
            if st.button("End Interview", type="secondary", use_container_width=True):
                st.session_state["confirm_end_interview"] = True

    if status == "in_progress":
        end_choice = render_confirmation_dialog(
            "confirm_end_interview",
            "End this interview early?",
            "Your answered questions will be evaluated and your final report will be generated.",
            confirm_label="Yes, End & Generate Report",
            cancel_label="Continue Interview",
        )
        if end_choice is True:
            with st.spinner("Finalizing interview and generating report..."):
                try:
                    end_res = api_client.end_interview(token, interview_id)
                    session["status"] = "completed"
                    session["closing_statement"] = end_res.get("closing_statement")
                    st.session_state["active_interview"] = session
                    st.session_state["selected_report_interview_id"] = interview_id
                    st.toast("Interview completed!", icon="🏁")
                    st.rerun()
                except ApiClientError as exc:
                    st.error(f"Could not end interview: {exc}")

    # Completed State
    if status == "completed":
        render_interviewer_avatar(
            persona=session.get("interviewer_persona", "AI Technical Interviewer"),
            voice_gender=session.get("voice_gender", "Female"),
            state="idle",
        )
        st.success("This interview session is complete!")
        if session.get("closing_statement"):
            st.markdown(
                f'<div class="question-box"><b>Interviewer Closing:</b><br>{html.escape(session["closing_statement"])}</div>',
                unsafe_allow_html=True,
            )
        if st.session_state.get("closing_audio_base64"):
            render_tts_audio_player(
                st.session_state["closing_audio_base64"],
                st.session_state.get("closing_audio_mime_type"),
                autoplay=True,
            )
        try:
            final_rep = api_client.get_report(token, interview_id)
        except ApiClientError:
            final_rep = None

        if final_rep:
            st.markdown("### Final Interview Summary")
            rc1, rc2, rc3, rc4 = st.columns(4)
            with rc1:
                render_kpi_card("Overall", f"{final_rep.get('overall_score', 0):.1f}/100", "Session score")
            with rc2:
                render_kpi_card("Technical", f"{final_rep.get('technical_knowledge_score', 0):.1f}/100", "Knowledge")
            with rc3:
                render_kpi_card("Communication", f"{final_rep.get('communication_score', 0):.1f}/100", "Clarity")
            with rc4:
                render_kpi_card("Problem Solving", f"{final_rep.get('problem_solving_score', 0):.1f}/100", "Reasoning")
            if final_rep.get("strengths"):
                st.markdown("**Key Strengths**")
                render_pills(final_rep["strengths"])
            if final_rep.get("recommended_topics"):
                st.markdown("**Recommended Next Practice Topics**")
                render_pills(final_rep["recommended_topics"])
        c_rep, c_new = st.columns(2)
        with c_rep:
            if st.button("View Full AI Performance Report", type="primary", use_container_width=True):
                st.session_state["selected_report_interview_id"] = interview_id
                st.session_state["nav_page"] = "Performance Reports"
                st.rerun()
        with c_new:
            if st.button("Start New Interview", use_container_width=True):
                st.session_state.pop("active_interview", None)
                st.session_state.pop("interview_paused", None)
                st.session_state["nav_page"] = "Interview Setup"
                st.rerun()
        return

    questions = session.get("questions", [])
    current_q = questions[-1] if questions else None
    if not current_q:
        st.error("No active question found in session.")
        return

    # Voice & Silence Detection Settings
    with st.expander("Voice & Silence Detection Settings", expanded=False):
        # Load defaults from voice_prefs stored in session state
        _vp = dict(st.session_state.get("voice_prefs", {}))
        _default_sil_sec = float(_vp.get("silence_duration_sec", 4.5))
        _default_sil_thresh = float(_vp.get("silence_threshold", 0.018))
        _default_max_rec = int(_vp.get("max_record_seconds", 120))
        _default_speed = float(_vp.get("speaking_speed", session.get("speaking_speed", 1.0)))
        sc1, sc2, sc3, sc4 = st.columns(4)
        with sc1:
            auto_mode = st.checkbox("Automatic Voice Flow", value=True, help="Auto-play question -> 5s countdown -> auto-record -> auto-stop on silence.")
        with sc2:
            silence_sec = st.slider("Silence Auto-Stop (s)", min_value=3.0, max_value=8.0, value=_default_sil_sec, step=0.5)
        with sc3:
            silence_thresh = st.slider("Mic Silence Threshold", min_value=0.008, max_value=0.045, value=_default_sil_thresh, step=0.002, format="%.3f")
        with sc4:
            max_rec_sec = st.slider("Max Answer Duration (s)", min_value=30, max_value=300, value=_default_max_rec, step=15)

        vc1, vc2, vc3, vc4 = st.columns(4)
        with vc1:
            _default_vol = int(round(float(_vp.get("playback_volume", 1.0)) * 100))
            volume_pct = st.slider("Playback Volume (%)", min_value=0, max_value=100, value=max(0, min(100, _default_vol)), step=5)
        with vc2:
            live_speed = st.slider("Speaking Speed", min_value=0.5, max_value=2.0, value=max(0.5, min(2.0, _default_speed)), step=0.1, format="%.1fx")
        with vc3:
            _g_opts = ["Female", "Male"]
            _curr_g = session.get("voice_gender", _vp.get("preferred_voice", "Female"))
            live_gender = st.selectbox("Interviewer Voice", _g_opts, index=_g_opts.index(_curr_g) if _curr_g in _g_opts else 0)
        with vc4:
            _speak_fb_toggle = st.checkbox("Speak Feedback Aloud", value=bool(_vp.get("speak_feedback", False)))
        review_transcript = st.checkbox(
            "Review Transcript Before Submit",
            value=bool(_vp.get("review_transcript_before_submit", False)),
            help="When enabled, pauses after speech-to-text so you can review or edit your transcript before submitting.",
        )

        if st.button("Save Voice & Audio Prefs", key="live_save_audio_prefs"):
            _vp["silence_duration_sec"] = silence_sec
            _vp["silence_threshold"] = silence_thresh
            _vp["max_record_seconds"] = max_rec_sec
            _vp["speaking_speed"] = live_speed
            _vp["preferred_voice"] = live_gender
            _vp["speak_feedback"] = _speak_fb_toggle
            _vp["review_transcript_before_submit"] = review_transcript
            try:
                api_client.update_profile(token, {"preferences": _vp})
                st.session_state["voice_prefs"] = _vp
                session["voice_gender"] = live_gender
                session["speaking_speed"] = live_speed
                st.toast("Voice & audio preferences saved!", icon="✅")
            except ApiClientError as exc:
                st.warning(f"Could not save preferences: {exc}")

    qid = current_q["id"]
    if "processed_attempts" not in st.session_state:
        st.session_state["processed_attempts"] = set()
    if "seen_widget_attempts" not in st.session_state:
        st.session_state["seen_widget_attempts"] = set()

    # Resolve voice prefs (from live controls, session voice_prefs, or session stored values)
    voice_prefs = st.session_state.get("voice_prefs", {})
    _speaking_speed = float(live_speed)
    _pitch = int(voice_prefs.get("pitch", session.get("pitch", 0)))
    _personality = str(session.get("interviewer_personality", voice_prefs.get("interviewer_personality", "Professional")))
    # Determine lang_code & voice name hint from session voice_id or language
    _lang_code = "en-US"
    _voice_id = voice_prefs.get("voice_id") or session.get("voice_id")
    _voice_name_hint = "Aria" if live_gender == "Female" else "Guy"
    if _voice_id:
        parts = _voice_id.split("-")
        if len(parts) >= 2:
            _lang_code = f"{parts[0]}-{parts[1]}"
        if len(parts) >= 3:
            _voice_name_hint = parts[2].replace("Neural", "")
    elif session.get("language") == "Hindi":
        _lang_code = "hi-IN"
        _voice_name_hint = "Swara" if live_gender == "Female" else "Madhur"
    elif session.get("language") == "Hinglish":
        _lang_code = "en-IN"
        _voice_name_hint = "Neerja" if live_gender == "Female" else "Prabhat"

    _err_nonce_key = f"voice_error_nonce_{qid}"
    _retry_nonce_key = f"voice_retry_nonce_{qid}"

    # Surface any prior failure stage & recovery buttons ABOVE the widget so they are immediately visible
    last_err = st.session_state.get(f"last_audio_error_{qid}")
    if last_err:
        st.error(
            f"Failed at stage **{last_err['stage']}** [id: `{last_err['cid']}`]: {last_err['message']}"
        )

    failed_audio = st.session_state.get(f"failed_audio_{qid}")
    if failed_audio:
        retry_label = (
            "🔁 Retry Evaluation (Transcript Saved)"
            if st.session_state.get(f"transcribed_attempt_{qid}") == failed_audio["attempt_id"]
            else "🔁 Retry Audio Processing"
        )
        rc1, rc2, rc3 = st.columns(3)
        with rc1:
            retry_clicked = st.button(retry_label, key=f"retry_audio_{qid}", use_container_width=True)
        with rc2:
            if st.button("🎙️ Retry Recording", key=f"retry_rec_{qid}", use_container_width=True):
                st.session_state.pop(f"failed_audio_{qid}", None)
                st.session_state.pop(f"last_audio_error_{qid}", None)
                st.session_state[_retry_nonce_key] = int(st.session_state.get(_retry_nonce_key, 0)) + 1
                st.rerun()
        with rc3:
            if st.button("⏭️ Skip to Countdown", key=f"skip_cd_{qid}", use_container_width=True):
                st.session_state.pop(f"failed_audio_{qid}", None)
                st.session_state.pop(f"last_audio_error_{qid}", None)
                st.session_state[_retry_nonce_key] = int(st.session_state.get(_retry_nonce_key, 0)) + 1
                st.rerun()
    else:
        retry_clicked = False

    # Automated Bi-Directional Voice Interview Widget
    try:
        widget_val = render_voice_interview_widget(
            question_id=qid,
            question_number=int(current_q.get("question_number", 1)),
            total_questions=total_q,
            question_text=current_q["question_text"],
            interviewer_transition=current_q.get("interviewer_transition", ""),
            question_category=current_q.get("question_category", "Technical"),
            difficulty_tag=current_q.get("difficulty_tag", "Medium"),
            is_follow_up=bool(current_q.get("is_follow_up", False)),
            persona=session.get("interviewer_persona", "AI Technical Interviewer"),
            voice_gender=live_gender,
            language=session.get("language", "English"),
            audio_base64=current_q.get("audio_base64"),
            audio_mime_type=current_q.get("audio_mime_type"),
            silence_duration_ms=int(silence_sec * 1000),
            silence_threshold=float(silence_thresh),
            max_record_seconds=int(max_rec_sec),
            prep_seconds=5,
            is_paused=is_paused,
            auto_mode=auto_mode,
            theme=st.session_state.get("ui_theme", "dark"),
            speaking_speed=_speaking_speed,
            pitch=_pitch,
            lang_code=_lang_code,
            voice_name_hint=_voice_name_hint,
            avatar_data_uri=get_avatar_data_uri(live_gender),
            playback_volume=volume_pct / 100.0,
            personality=_personality,
            error_reset_nonce=int(st.session_state.get(_err_nonce_key, 0)),
            retry_recording_nonce=int(st.session_state.get(_retry_nonce_key, 0)),
            key=f"voice_widget_{interview_id}",
        )
    except Exception as exc:
        widget_val = None
        st.session_state[f"expand_manual_{qid}"] = True
        st.warning(f"Voice widget could not load ({type(exc).__name__}). Use Manual Text Answer below.")
        st.markdown(f'<div class="question-box"><b>Question {current_q_num}:</b> {html.escape(current_q["question_text"])}</div>', unsafe_allow_html=True)

    def _process_audio_submission(audio_b64: str, file_ext: str, duration_sec: float | None, attempt_id: str) -> None:
        if attempt_id in st.session_state["processed_attempts"]:
            return
        cid = uuid.uuid4().hex[:8]
        current_stage = "Uploading Answer"
        api_client._correlation_id = cid
        with st.status(f"Processing your spoken answer [id: {cid}]...", expanded=True) as st_status:
            try:
                existing_draft = (st.session_state.get(f"answer_draft_{qid}") or "").strip()
                if existing_draft and st.session_state.get(f"transcribed_attempt_{qid}") == attempt_id:
                    transcript = existing_draft
                    st.write("1/5 Uploading Answer — skipped (using captured audio).")
                    st.write("2/5 Transcribing — reusing saved transcript.")
                else:
                    st.write("1/5 Uploading Answer...")
                    audio_bytes = base64.b64decode(audio_b64)
                    if len(audio_bytes) < 100:
                        raise ApiClientError(
                            "Recorded audio was empty. Please speak clearly or use Manual Text Answer.",
                            status_code=400,
                        )
                    current_stage = "Transcribing"
                    st.write("2/5 Transcribing speech...")
                    t_stt = time.perf_counter()
                    transcript = api_client.transcribe_audio(
                        token=token,
                        filename=f"answer_{qid}.{file_ext}",
                        audio_bytes=audio_bytes,
                        language=session.get("language", "English"),
                    )
                    stt_sec = time.perf_counter() - t_stt
                    if not transcript or not transcript.strip():
                        raise ApiClientError("Transcription returned empty text.", status_code=422)
                    st.session_state[f"answer_draft_{qid}"] = transcript.strip()
                    st.session_state[f"transcribed_attempt_{qid}"] = attempt_id
                    st.write(f"Transcribed in {stt_sec:.1f}s.")

                st.write(f"**Transcript:** {transcript}")
                if review_transcript:
                    st.session_state["processed_attempts"].add(attempt_id)
                    st.session_state[f"expand_manual_{qid}"] = True
                    st.session_state[f"voice_review_ready_{qid}"] = True
                    st_status.update(label="Transcript ready for review below.", state="complete")
                    st.rerun()
                current_stage = "Evaluating & Saving"
                st.write("3/5 Evaluating Answer with Gemini AI...")
                st.write("4/5 Saving Results to MongoDB...")
                t_eval = time.perf_counter()
                _submit_evaluated_answer(
                    token=token,
                    session=session,
                    question_id=qid,
                    answer_text=transcript.strip(),
                    input_mode="voice",
                    speaking_duration_seconds=duration_sec,
                )
                eval_sec = time.perf_counter() - t_eval
                st.write(f"Evaluated & saved in {eval_sec:.1f}s.")
                st.session_state["processed_attempts"].add(attempt_id)
                st.session_state.pop(f"failed_audio_{qid}", None)
                st.session_state.pop(f"last_audio_error_{qid}", None)
                st.session_state.pop(f"transcribed_attempt_{qid}", None)
                st.session_state.pop(f"expand_manual_{qid}", None)
                st.write("5/5 Loading Next Question...")
                st_status.update(label="Answer evaluated! Moving to next question...", state="complete")
                st.rerun()
            except Exception as exc:
                st.session_state[_err_nonce_key] = int(st.session_state.get(_err_nonce_key, 0)) + 1
                st.session_state[f"expand_manual_{qid}"] = True
                st.session_state[f"last_audio_error_{qid}"] = {
                    "stage": current_stage,
                    "message": str(exc),
                    "cid": cid,
                }
                st.session_state[f"failed_audio_{qid}"] = {
                    "audio_base64": audio_b64,
                    "file_ext": file_ext,
                    "duration_seconds": duration_sec,
                    "attempt_id": attempt_id,
                    "error": str(exc),
                }
                st_status.update(label=f"Failed at stage: {current_stage}", state="error")
                st.rerun()
            finally:
                api_client._correlation_id = None

    # Handle automatic audio submission from browser component (guarded by seen_widget_attempts)
    if isinstance(widget_val, dict) and widget_val.get("action") == "submit_audio":
        attempt_id = widget_val.get("attempt_id")
        target_qid = widget_val.get("question_id")
        if (
            attempt_id
            and target_qid == qid
            and attempt_id not in st.session_state["seen_widget_attempts"]
            and attempt_id not in st.session_state["processed_attempts"]
        ):
            st.session_state["seen_widget_attempts"].add(attempt_id)
            audio_b64 = widget_val.get("audio_base64", "")
            file_ext = widget_val.get("file_ext", "wav")
            duration_sec = widget_val.get("duration_seconds")
            if audio_b64:
                _process_audio_submission(audio_b64, file_ext, duration_sec, attempt_id)

    if retry_clicked and failed_audio:
        st.session_state.pop(f"last_audio_error_{qid}", None)
        _process_audio_submission(
            failed_audio["audio_base64"],
            failed_audio["file_ext"],
            failed_audio.get("duration_seconds"),
            failed_audio["attempt_id"],
        )

    # Instant Evaluation Feedback from Previous Turn
    last_eval = st.session_state.get("last_evaluation")
    if last_eval and session.get("instant_feedback", True):
        # Speak feedback aloud via TTS when enabled (with text fallback if TTS unavailable)
        if _speak_fb_toggle and st.session_state.get("last_spoken_eval_qid") != qid:
            st.session_state["last_spoken_eval_qid"] = qid
            fb_parts = [f"Your previous answer scored {last_eval.get('score', 0):.1f} out of 10."]
            if last_eval.get("strengths"):
                fb_parts.append("Strength: " + str(last_eval["strengths"][0]))
            if last_eval.get("weaknesses"):
                fb_parts.append("To improve: " + str(last_eval["weaknesses"][0]))
            try:
                fb_audio = api_client.test_voice(
                    token=token,
                    text=" ".join(fb_parts),
                    voice_id=_voice_id or "en-US-AriaNeural",
                    speaking_speed=_speaking_speed,
                    pitch=_pitch,
                    language=session.get("language", "English"),
                    voice_gender=live_gender,
                    accent=_voice_name_hint or "American English",
                )
                if fb_audio.get("audio_base64"):
                    render_tts_audio_player(fb_audio["audio_base64"], fb_audio.get("audio_mime_type"), autoplay=True)
            except ApiClientError:
                pass  # Fall back cleanly to text feedback

        with st.expander(f"Previous Answer Evaluation — Score: {last_eval.get('score', 0):.1f}/10", expanded=_speak_fb_toggle):
            if st.session_state.get("last_transcript"):
                st.caption(f"**Your Recorded Transcript:** {st.session_state['last_transcript']}")
            c_e1, c_e2, c_e3 = st.columns(3)
            c_e1.metric("Technical", f"{last_eval.get('technical_correctness', 0):.1f}/10")
            c_e2.metric("Communication", f"{last_eval.get('communication_skills', 0):.1f}/10")
            c_e3.metric("Clarity & Grammar", f"{last_eval.get('grammar_and_clarity', 0):.1f}/10")
            st.write(f"**Confidence Pattern:** {last_eval.get('confidence_indicator', 'N/A')}")
            if last_eval.get("strengths"):
                st.write("**Strengths:** " + "; ".join(last_eval["strengths"]))
            if last_eval.get("weaknesses"):
                st.write("**Weaknesses:** " + "; ".join(last_eval["weaknesses"]))
            if last_eval.get("missing_points"):
                st.write("**Missing Concepts:** " + "; ".join(last_eval["missing_points"]))
            if last_eval.get("suggested_improved_answer"):
                st.info(f"**Suggested Improved Answer:** {last_eval['suggested_improved_answer']}")

    # Manual Text Fallback (if mic denied / transcription failed / user prefers typing)
    with st.expander("Manual Text Answer / Fallback", expanded=bool(st.session_state.get(f"expand_manual_{qid}", False))):
        if st.session_state.pop(f"voice_review_ready_{qid}", False):
            st.info("Transcript captured! Review or edit your answer below, then click **Submit Text Answer**.")
        draft_key = f"answer_draft_{qid}"
        manual_text = st.text_area(
            "Type or edit your answer",
            key=draft_key,
            height=130,
            placeholder="Use this fallback if your microphone is unavailable or transcription needs editing...",
        )
        sub_c1, sub_c2 = st.columns([3, 1])
        with sub_c1:
            submit_txt_btn = st.button("Submit Text Answer", type="primary", use_container_width=True, key=f"manual_submit_{qid}")
        with sub_c2:
            if st.button("Clear Draft", use_container_width=True, key=f"manual_clear_{qid}"):
                st.session_state[draft_key] = ""
                st.rerun()

        if submit_txt_btn:
            if not manual_text or not manual_text.strip():
                st.warning("Please enter an answer before submitting.")
            else:
                cid = uuid.uuid4().hex[:8]
                api_client._correlation_id = cid
                with st.spinner(f"Evaluating your answer and generating next question [id: {cid}]..."):
                    try:
                        _submit_evaluated_answer(
                            token=token,
                            session=session,
                            question_id=qid,
                            answer_text=manual_text.strip(),
                            input_mode="text",
                        )
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(f"Submission failed [id: {cid}]: {exc}")
                    finally:
                        api_client._correlation_id = None

    # Previous Q&A History
    if len(questions) > 1:
        with st.expander("Previous Questions in This Session", expanded=False):
            for prev_q in questions[:-1]:
                st.markdown(f"**Q{prev_q['question_number']}:** {prev_q['question_text']}")


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_page

    run_standalone_page(render_live_interview_page, "Live Interview")
