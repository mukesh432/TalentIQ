import html
import json
from typing import Any, Dict, List, Optional
import streamlit as st
import streamlit.components.v1 as components
from frontend.api_client import ApiClientError, api_client
from frontend.components.avatar import render_interviewer_avatar
from frontend.components.cards import (
    render_empty_state,
    render_error_message,
    render_page_header,
    render_pills,
    render_progress_indicator,
)


def _render_setup_voice_preview(vp: Dict[str, Any]) -> None:
    """Render a Blob-URL HTML5 audio player (with SpeechSynthesis fallback) for Interview Setup voice previews."""
    audio_b64 = vp.get("audio_base64") or ""
    engine = vp.get("tts_engine_used") or "browser_tts"
    mime = vp.get("audio_mime_type") or "audio/mpeg"
    speed = max(0.5, min(2.0, float(vp.get("speaking_speed", 1.0))))
    gender = vp.get("voice_gender", "Female")
    voice_id = vp.get("voice_id", "en-US-AriaNeural")
    voice_label = vp.get("voice_label", voice_id)
    text = vp.get("text", "Hello! I am your TalentIQ AI interviewer.")
    err_msg = vp.get("error")

    if not audio_b64 and engine == "mock":
        st.info("Voice preview is unavailable while MOCK_AI=true. Set MOCK_AI=false to synthesize real voice audio.")
        return
    if not audio_b64 and engine == "none":
        st.warning(f"Voice preview failed: {err_msg or 'No audio generated.'}")
        return

    ui_theme = st.session_state.get("ui_theme", "dark")
    is_light = ui_theme == "light"
    bg = "#F8FAFC" if is_light else "#121728"
    border = "#CBD5E1" if is_light else "#2D3654"
    fg = "#0F172A" if is_light else "#F8FAFC"
    muted = "#475569" if is_light else "#94A3B8"
    btn_bg = "#E2E8F0" if is_light else "#1E293B"
    btn_fg = "#0F172A" if is_light else "#F8FAFC"

    lang_code = "en-US"
    parts = str(voice_id).split("-")
    if len(parts) >= 2:
        lang_code = f"{parts[0]}-{parts[1]}"
    voice_hint = parts[2].replace("Neural", "") if len(parts) >= 3 else ""

    html_block = f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8" />
      <style>
        body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: transparent; color: {fg}; }}
        .box {{ background: {bg}; border: 1px solid {border}; border-radius: 10px; padding: 10px 12px; }}
        .top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 6px; }}
        .title {{ font-size: 0.86rem; font-weight: 700; color: {fg}; }}
        .meta {{ font-size: 0.76rem; color: {muted}; }}
        .row {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 6px; }}
        button {{
          background: {btn_bg}; color: {btn_fg}; border: 1px solid {border}; border-radius: 6px;
          padding: 4px 10px; font-size: 0.78rem; font-weight: 600; cursor: pointer;
        }}
        button:disabled {{ opacity: 0.45; cursor: not-allowed; }}
        .err {{ color: #EF4444; font-size: 0.78rem; margin-top: 6px; display: none; }}
        audio {{ width: 100%; height: 34px; margin-top: 4px; }}
      </style>
    </head>
    <body>
      <div class="box">
        <div class="top">
          <div class="title">Voice Preview — {html.escape(str(voice_label))}</div>
          <div class="meta" id="statusTxt">Loading audio...</div>
        </div>
        <div class="meta">Engine: {html.escape(str(engine))} • Speed: {speed:.1f}x • <span id="durTxt">0:00 / 0:00</span></div>
        <audio id="audioEl" controls preload="metadata" style="display:none;"></audio>
        <div class="row">
          <button id="btnPlay">▶ Play</button>
          <button id="btnPause" disabled>⏸ Pause</button>
          <button id="btnReplay">↻ Replay</button>
        </div>
        <div class="err" id="errBox"></div>
      </div>
      <script>
        (function () {{
          const b64 = {json.dumps(audio_b64)};
          const mime = {json.dumps(mime)};
          const engine = {json.dumps(engine)};
          const speed = {speed};
          const text = {json.dumps(text)};
          const lang = {json.dumps(lang_code)};
          const wantGender = {json.dumps(gender)};
          const hint = {json.dumps(voice_hint.lower())};

          const audioEl = document.getElementById("audioEl");
          const statusTxt = document.getElementById("statusTxt");
          const durTxt = document.getElementById("durTxt");
          const errBox = document.getElementById("errBox");
          const btnPlay = document.getElementById("btnPlay");
          const btnPause = document.getElementById("btnPause");
          const btnReplay = document.getElementById("btnReplay");

          let activeBlobUrl = null;

          function fmt(sec) {{
            if (!isFinite(sec) || sec < 0) return "0:00";
            const s = Math.floor(sec);
            return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
          }}
          function showErr(msg) {{
            errBox.textContent = msg;
            errBox.style.display = "block";
            statusTxt.textContent = "Playback Error";
          }}
          function revokeBlob() {{
            if (activeBlobUrl) {{
              try {{ URL.revokeObjectURL(activeBlobUrl); }} catch (e) {{}}
              activeBlobUrl = null;
            }}
          }}
          window.addEventListener("beforeunload", revokeBlob);

          if (b64 && b64.length > 20) {{
            try {{
              const bin = atob(b64);
              const bytes = new Uint8Array(bin.length);
              for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
              const blob = new Blob([bytes], {{ type: mime }});
              revokeBlob();
              activeBlobUrl = URL.createObjectURL(blob);
              audioEl.style.display = "block";
              audioEl.src = activeBlobUrl;
              audioEl.playbackRate = speed;
              audioEl.load();

              audioEl.addEventListener("loadedmetadata", () => {{
                durTxt.textContent = fmt(audioEl.currentTime) + " / " + fmt(audioEl.duration);
                statusTxt.textContent = "Ready";
              }});
              audioEl.addEventListener("timeupdate", () => {{
                durTxt.textContent = fmt(audioEl.currentTime) + " / " + fmt(audioEl.duration);
              }});
              audioEl.addEventListener("play", () => {{
                btnPause.disabled = false;
                statusTxt.textContent = "Playing (" + speed.toFixed(1) + "x)";
              }});
              audioEl.addEventListener("pause", () => {{
                btnPause.disabled = true;
                if (!audioEl.ended) statusTxt.textContent = "Paused";
              }});
              audioEl.addEventListener("ended", () => {{
                btnPause.disabled = true;
                statusTxt.textContent = "Completed";
              }});
              audioEl.addEventListener("error", () => showErr("Failed to load or decode preview audio."));

              btnPlay.onclick = () => audioEl.play().catch((e) => showErr("Playback blocked: " + (e && e.message ? e.message : "click Play")));
              btnPause.onclick = () => audioEl.pause();
              btnReplay.onclick = () => {{
                audioEl.currentTime = 0;
                audioEl.play().catch((e) => showErr("Replay blocked: " + (e && e.message ? e.message : "click Play")));
              }};
              audioEl.play().catch(() => {{ statusTxt.textContent = "Ready — click Play"; }});
            }} catch (e) {{
              showErr("Could not initialize audio preview: " + e.message);
            }}
          }} else if (window.speechSynthesis) {{
            durTxt.textContent = "Browser SpeechSynthesis";
            statusTxt.textContent = "Ready (Browser TTS)";
            const FEMALE_HINTS = ["aria","jenny","sonia","libby","neerja","natasha","swara","zira","samantha","female"];
            const MALE_HINTS = ["guy","andrew","ryan","prabhat","william","madhur","david","mark","daniel","george","male"];
            function pickVoice(vs) {{
              if (!vs || !vs.length) return null;
              if (hint) {{
                const h = vs.find(v => v.name.toLowerCase().includes(hint));
                if (h) return h;
              }}
              const wantList = wantGender === "Male" ? MALE_HINTS : FEMALE_HINTS;
              return vs.find(v => v.lang === lang && wantList.some(k => v.name.toLowerCase().includes(k)))
                  || vs.find(v => wantList.some(k => v.name.toLowerCase().includes(k)))
                  || vs.find(v => v.lang === lang)
                  || vs[0];
            }}
            function speak() {{
              try {{
                window.speechSynthesis.cancel();
                const u = new SpeechSynthesisUtterance(text);
                u.lang = lang;
                u.rate = speed;
                const v = pickVoice(window.speechSynthesis.getVoices());
                if (v) u.voice = v;
                u.onstart = () => {{ btnPause.disabled = false; statusTxt.textContent = "Playing (" + wantGender + ")"; }};
                u.onpause = () => {{ statusTxt.textContent = "Paused"; }};
                u.onend = () => {{ btnPause.disabled = true; statusTxt.textContent = "Completed"; }};
                u.onerror = (ev) => {{ if (!ev || ev.error !== "interrupted") showErr("Browser speech playback failed."); }};
                window.speechSynthesis.speak(u);
              }} catch (e) {{ showErr("Browser speech unavailable."); }}
            }}
            btnPlay.onclick = () => {{
              if (window.speechSynthesis.paused) window.speechSynthesis.resume();
              else speak();
            }};
            btnPause.onclick = () => window.speechSynthesis.pause();
            btnReplay.onclick = speak;
            setTimeout(speak, 120);
          }} else {{
            showErr("Audio synthesis and browser speech are unavailable.");
          }}
        }})();
      </script>
    </body>
    </html>
    """
    components.html(html_block, height=136)


_INTERVIEW_TYPES: Dict[str, Dict[str, str]] = {
    "Full Mock Interview": {
        "api_type": "Mixed",
        "desc": "Balanced end-to-end simulation combining technical depth, behavioral scenarios, and HR fit.",
    },
    "HR Interview": {
        "api_type": "HR",
        "desc": "Focuses on career goals, communication clarity, culture fit, strengths, and situational judgment.",
    },
    "Technical Interview": {
        "api_type": "Technical",
        "desc": "Evaluates core CS fundamentals, architecture, system design, and domain-specific problem solving.",
    },
    "Behavioral Interview": {
        "api_type": "Behavioral",
        "desc": "STAR-method questions probing leadership, conflict resolution, ownership, and teamwork.",
    },
    "Project-Based Interview": {
        "api_type": "Project-Based",
        "desc": "Deep dive into your real-world projects, design trade-offs, bottlenecks, and implementation choices.",
    },
    "Resume-Based Interview": {
        "api_type": "Project-Based",
        "desc": "Tailored questioning anchored directly to your uploaded resume skills, projects, and experience.",
    },
    "Coding Interview": {
        "api_type": "Coding",
        "desc": "Hands-on algorithmic problem solving inside TalentIQ's isolated Coding Interview Sandbox.",
    },
}

_API_TO_DISPLAY = {
    "Mixed": "Full Mock Interview",
    "HR": "HR Interview",
    "Technical": "Technical Interview",
    "Behavioral": "Behavioral Interview",
    "Project-Based": "Project-Based Interview",
    "Coding": "Coding Interview",
}

_PERSONALITIES = ["Professional", "Friendly", "Strict/Formal", "Calm", "Energetic"]


def _split_csv(text: str) -> List[str]:
    return [item.strip() for item in text.split(",") if item.strip()]


def render_interview_setup_page(token: str) -> None:
    render_page_header(
        "Resume Upload & Interview Setup",
        "Upload your PDF/DOCX resume for personalized AI questioning and configure your interview session.",
        badge="6-Step Setup",
    )

    prefs = dict(st.session_state.get("voice_prefs", {}))

    # ── 1. Interview Type Selection ────────────────────────────────────────
    st.markdown("### 1. Interview Type Selection")
    type_names = list(_INTERVIEW_TYPES.keys())
    preset_api = st.session_state.pop("preset_interview_type", None)
    default_api = preset_api or prefs.get("preferred_interview_type", "Mixed")
    default_display = _API_TO_DISPLAY.get(default_api, "Full Mock Interview")
    default_idx = type_names.index(default_display) if default_display in type_names else 0

    selected_type_label = st.selectbox(
        "Choose Interview Format",
        type_names,
        index=default_idx,
        help="All formats are backed by TalentIQ's adaptive AI engine or Coding Sandbox.",
    )
    type_meta = _INTERVIEW_TYPES[selected_type_label]
    api_interview_type = type_meta["api_type"]
    st.caption(type_meta["desc"])

    # ── 2. Job & Candidate Details ─────────────────────────────────────────
    st.markdown("### 2. Job & Candidate Details")
    j1, j2, j3 = st.columns(3)
    role_options = [
        "Full Stack Developer",
        "Python Developer",
        "AI/ML Engineer",
        "Data Scientist",
        "Java Developer",
        "Backend Developer",
        "Frontend Developer",
        "Custom Role...",
    ]
    with j1:
        pref_role = prefs.get("default_job_role", "Full Stack Developer")
        if pref_role in role_options:
            role_idx = role_options.index(pref_role)
            custom_role_default = "Software Engineer"
        else:
            role_idx = role_options.index("Custom Role...")
            custom_role_default = pref_role or "Software Engineer"
        role_choice = st.selectbox("Target Job Role", role_options, index=role_idx)
        if role_choice == "Custom Role...":
            job_role = st.text_input("Enter Custom Job Role", value=custom_role_default)
        else:
            job_role = role_choice
        company_name = st.text_input("Target Company (Optional)", placeholder="e.g., Google, Stripe, Linear")
    with j2:
        exp_levels = ["Fresher", "Intermediate", "Experienced"]
        pref_exp = prefs.get("default_experience_level", "Fresher")
        exp_idx = exp_levels.index(pref_exp) if pref_exp in exp_levels else 0
        experience_level = st.selectbox("Experience Level", exp_levels, index=exp_idx)
        years_exp = st.number_input("Years of Experience", min_value=0, max_value=40, value=0 if experience_level == "Fresher" else 2)
    with j3:
        education_level = st.selectbox(
            "Education Level (Optional)",
            ["Not Specified", "B.Tech / B.E.", "M.Tech / M.S.", "B.Sc / BCA", "MCA / MBA", "Other"],
        )
        interview_domain = st.selectbox(
            "Interview Domain",
            ["Software Engineering", "AI / Machine Learning", "Data & Analytics", "Cloud & DevOps", "Web & Mobile", "General Tech"],
        )

    # ── 3. Configuration & Technical Topics ────────────────────────────────
    st.markdown("### 3. Interview Configuration & Technical Topics")
    c1, c2, c3, c4 = st.columns(4)
    diff_opts = ["Easy", "Medium", "Hard"]
    pref_diff = prefs.get("preferred_difficulty", "Medium")
    diff_idx = diff_opts.index(pref_diff) if pref_diff in diff_opts else 1

    dur_opts = [10, 20, 30, 45, 60]
    pref_dur = int(prefs.get("default_duration_minutes", 20))
    dur_idx = dur_opts.index(pref_dur) if pref_dur in dur_opts else 1

    lang_opts = ["English", "Hindi", "Hinglish"]
    pref_lang = prefs.get("preferred_language", "English")
    lang_idx = lang_opts.index(pref_lang) if pref_lang in lang_opts else 0

    with c1:
        difficulty = st.selectbox("Difficulty", diff_opts, index=diff_idx)
    with c2:
        duration_minutes = st.selectbox("Duration (Minutes)", dur_opts, index=dur_idx)
    with c3:
        pref_q_cnt = max(2, min(15, int(prefs.get("default_question_count", 6))))
        total_questions = st.slider("Number of Questions", min_value=2, max_value=15, value=pref_q_cnt)
    with c4:
        language = st.selectbox("Question Language", lang_opts, index=lang_idx)

    t1, t2, t3 = st.columns(3)
    with t1:
        subj_opts = ["General / Full Stack", "Data Structures & Algorithms", "System Design", "Databases & SQL", "Python & Backend", "AI / ML", "Frontend & UI"]
        pref_subjs = prefs.get("preferred_technical_subjects", [])
        first_subj = pref_subjs[0] if pref_subjs and pref_subjs[0] in subj_opts else "General / Full Stack"
        technical_subject = st.selectbox(
            "Technical Subject",
            subj_opts,
            index=subj_opts.index(first_subj),
        )
    with t2:
        relevant_skills_str = st.text_input("Relevant Skills (comma-separated)", placeholder="Python, FastAPI, MongoDB, React")
    with t3:
        tech_stack_str = st.text_input("Technology Stack (comma-separated)", placeholder="Docker, AWS, Redis, TypeScript")

    topics = st.multiselect(
        "Focus Topics (Optional)",
        ["Algorithms", "System Design", "API Design", "Databases", "OOP & Design Patterns", "Concurrency", "Cloud & Security", "Behavioral STAR"],
    )

    coding_language: Optional[str] = None
    if api_interview_type in ("Coding", "Technical", "Mixed"):
        code_opts = ["python", "javascript", "java", "cpp"]
        pref_code = prefs.get("preferred_coding_language", "python")
        code_idx = code_opts.index(pref_code) if pref_code in code_opts else 0
        coding_language = st.selectbox("Preferred Coding Language", code_opts, index=code_idx)

    instant_feedback = st.checkbox(
        "Show AI evaluation feedback after each answer",
        value=bool(prefs.get("instant_feedback", True)),
    )

    # ── 4. Resume Integration ──────────────────────────────────────────────
    st.markdown("### 4. Resume Selection & Preview")
    with st.expander("Upload & Analyze Resume (PDF / DOCX)", expanded=False):
        uploaded_file = st.file_uploader("Upload Resume (Max 5 MB)", type=["pdf", "docx"])
        if uploaded_file is not None:
            if st.button("Analyze Resume with Gemini AI", type="primary"):
                mime = (
                    "application/pdf"
                    if uploaded_file.name.lower().endswith(".pdf")
                    else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                )
                with st.spinner("Extracting text and analyzing resume with AI..."):
                    try:
                        res = api_client.upload_resume(token, uploaded_file.name, uploaded_file.getvalue(), mime)
                        st.session_state["selected_resume_id"] = res["id"]
                        st.toast("Resume analyzed and saved!", icon="📄")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(f"Resume upload failed: {exc}")

    try:
        resumes = api_client.list_resumes(token)
    except ApiClientError as exc:
        st.error(f"Could not load resumes: {exc}")
        resumes = []

    selected_resume_id: Optional[str] = None
    selected_resume_label = "None (General Role Questions)"
    if resumes:
        resume_options: Dict[str, Optional[str]] = {
            f"{r['filename']} ({str(r.get('uploaded_at', ''))[:16].replace('T', ' ')})": r["id"]
            for r in resumes
        }
        resume_options["No Resume (General Role Questions)"] = None
        keys_list = list(resume_options.keys())
        pre_rid = st.session_state.get("selected_resume_id")
        pre_idx = next((i for i, k in enumerate(keys_list) if resume_options[k] == pre_rid), 0)
        choice = st.selectbox("Select Resume for Interview Context", keys_list, index=pre_idx)
        selected_resume_id = resume_options[choice]
        selected_resume_label = choice

        if selected_resume_id:
            chosen_doc = next((r for r in resumes if r["id"] == selected_resume_id), None)
            if chosen_doc:
                analysis = chosen_doc.get("analysis", {})
                col_a, col_b = st.columns(2)
                with col_a:
                    st.markdown("**Detected Technical Skills**")
                    render_pills(analysis.get("technical_skills", []))
                    st.markdown("**Strong Areas**")
                    render_pills(analysis.get("strong_skills", []))
                with col_b:
                    st.markdown("**Missing Concepts to Practice**")
                    render_pills(analysis.get("missing_technical_concepts", []))
                    st.markdown("**Likely Resume Questions**")
                    for q in analysis.get("likely_interview_questions", [])[:3]:
                        st.caption(f"• {q}")
    else:
        render_empty_state(
            "No Uploaded Resumes Yet",
            "Upload a PDF or DOCX resume above to personalize questions to your background.",
            use_illustration=False,
        )

    # ── 5. AI Interviewer Personalization & Saved Preferences ──────────────
    st.markdown("### 5. AI Interviewer Personalization")
    cached_cat = st.session_state.get("_voice_catalog_cache")
    if isinstance(cached_cat, dict) and cached_cat.get("voices"):
        voice_catalog = cached_cat["voices"]
    else:
        voice_catalog = []
        try:
            cat_res = api_client.get_voice_catalog(token)
            st.session_state["_voice_catalog_cache"] = cat_res
            voice_catalog = cat_res.get("voices", [])
        except ApiClientError:
            voice_catalog = []

    p1, p2 = st.columns([1.2, 1.8])
    with p1:
        gender_opts = ["Female", "Male"]
        pref_gender = prefs.get("preferred_voice", "Female")
        gender_idx = gender_opts.index(pref_gender) if pref_gender in gender_opts else 0
        voice_gender = st.selectbox("Interviewer Gender", gender_opts, index=gender_idx)

        pers_pref = prefs.get("interviewer_personality", "Professional")
        pers_idx = _PERSONALITIES.index(pers_pref) if pers_pref in _PERSONALITIES else 0
        personality = st.selectbox("Interviewer Personality", _PERSONALITIES, index=pers_idx)

        speaking_speed = st.slider(
            "Speaking Speed",
            min_value=0.5,
            max_value=2.0,
            value=float(prefs.get("speaking_speed", 1.0)),
            step=0.1,
            format="%.1fx",
        )

    with p2:
        # Filter voices by selected gender & language when catalog is available
        matching_voices = [
            v for v in voice_catalog
            if v.get("gender") == voice_gender and (language == "Hinglish" or v.get("language") == language)
        ] or [v for v in voice_catalog if v.get("gender") == voice_gender] or voice_catalog

        if matching_voices:
            voice_map = {f"{v['name']} — {v['accent']}": v for v in matching_voices}
            v_labels = list(voice_map.keys())
            saved_vid = prefs.get("voice_id")
            v_idx = next((i for i, lbl in enumerate(v_labels) if voice_map[lbl]["voice_id"] == saved_vid), 0)
            chosen_voice_lbl = st.selectbox("AI Voice Profile", v_labels, index=v_idx)
            chosen_voice = voice_map[chosen_voice_lbl]
            voice_id = chosen_voice["voice_id"]
            accent = chosen_voice["accent"]
        else:
            voice_id = prefs.get("voice_id", "en-US-AriaNeural" if voice_gender == "Female" else "en-US-GuyNeural")
            accent = prefs.get("accent", "American English")
            chosen_voice_lbl = f"{voice_gender} Default ({voice_id})"

        render_interviewer_avatar(
            persona=f"{personality} {selected_type_label} Interviewer",
            voice_gender=voice_gender,
            state="idle",
        )

        pv1, pv2 = st.columns(2)
        with pv1:
            if st.button("🔊 Preview Voice", use_container_width=True, key="setup_preview_voice"):
                with st.spinner("Generating voice preview..."):
                    try:
                        prev = api_client.test_voice(
                            token=token,
                            text=f"Hello! I am your TalentIQ {personality.lower()} interviewer for {job_role}.",
                            voice_id=voice_id,
                            speaking_speed=speaking_speed,
                            pitch=int(prefs.get("pitch", 0)),
                            language=language,
                            voice_gender=voice_gender,
                            accent=accent,
                        )
                        st.session_state["setup_voice_preview"] = {
                            "text": f"Hello! I am your TalentIQ {personality.lower()} interviewer for {job_role}.",
                            "audio_base64": prev.get("audio_base64"),
                            "audio_mime_type": prev.get("audio_mime_type") or "audio/mpeg",
                            "tts_engine_used": prev.get("tts_engine_used", "browser_tts"),
                            "error": prev.get("error"),
                            "voice_id": voice_id,
                            "voice_label": chosen_voice_lbl,
                            "voice_gender": voice_gender,
                            "language": language,
                            "speaking_speed": speaking_speed,
                        }
                    except ApiClientError as exc:
                        st.session_state.pop("setup_voice_preview", None)
                        st.error(f"Voice preview failed: {exc}")
        with pv2:
            if st.button("💾 Save as Default Preferences", use_container_width=True, key="setup_save_prefs"):
                updated_prefs = {
                    **prefs,
                    "preferred_interview_type": api_interview_type,
                    "preferred_difficulty": difficulty,
                    "preferred_language": language,
                    "preferred_voice": voice_gender,
                    "voice_id": voice_id,
                    "accent": accent,
                    "speaking_speed": speaking_speed,
                    "interviewer_personality": personality,
                    "default_duration_minutes": duration_minutes,
                    "instant_feedback": instant_feedback,
                }
                try:
                    api_client.update_profile(token, {"preferences": updated_prefs})
                    st.session_state["voice_prefs"] = updated_prefs
                    st.toast("Preferences saved to your TalentIQ profile!", icon="✅")
                except ApiClientError as exc:
                    st.error(f"Could not save preferences: {exc}")

        vp = st.session_state.get("setup_voice_preview")
        if vp:
            _render_setup_voice_preview(vp)

    # ── 6. Configuration Summary & Confirmation ────────────────────────────
    st.markdown("### 6. Configuration Summary & Launch")
    validation_errors: List[str] = []
    if not job_role or len(job_role.strip()) < 2:
        validation_errors.append("Target Job Role must be at least 2 characters.")
    if selected_type_label == "Resume-Based Interview" and not selected_resume_id:
        validation_errors.append("Resume-Based Interview requires selecting or uploading a resume in Section 4.")

    readiness_steps = 6 - (1 if validation_errors else 0)
    render_progress_indicator(
        "Setup Readiness",
        readiness_steps,
        6,
        helper="All required sections configured — review your summary below before starting."
        if not validation_errors
        else "Resolve the validation notice below before launching.",
    )

    st.markdown(
        f"""
        <div class="tiq-card">
            <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 0.75rem;">
                <div><span style="color:var(--text-muted); font-size:0.78rem;">Interview Type</span><br><strong>{html.escape(selected_type_label)}</strong></div>
                <div><span style="color:var(--text-muted); font-size:0.78rem;">Job Role</span><br><strong>{html.escape(job_role.strip() or '—')}</strong></div>
                <div><span style="color:var(--text-muted); font-size:0.78rem;">Experience</span><br><strong>{html.escape(experience_level)} ({int(years_exp)} yrs)</strong></div>
                <div><span style="color:var(--text-muted); font-size:0.78rem;">Difficulty</span><br><strong>{html.escape(difficulty)}</strong></div>
                <div><span style="color:var(--text-muted); font-size:0.78rem;">Duration</span><br><strong>{int(duration_minutes)} minutes</strong></div>
                <div><span style="color:var(--text-muted); font-size:0.78rem;">Question Count</span><br><strong>{int(total_questions)} questions</strong></div>
                <div><span style="color:var(--text-muted); font-size:0.78rem;">Language</span><br><strong>{html.escape(language)}</strong></div>
                <div><span style="color:var(--text-muted); font-size:0.78rem;">Interviewer</span><br><strong>{html.escape(voice_gender)}</strong></div>
                <div><span style="color:var(--text-muted); font-size:0.78rem;">Voice</span><br><strong>{html.escape(chosen_voice_lbl)}</strong></div>
                <div><span style="color:var(--text-muted); font-size:0.78rem;">Speed</span><br><strong>{speaking_speed:.1f}x</strong></div>
                <div><span style="color:var(--text-muted); font-size:0.78rem;">Personality</span><br><strong>{html.escape(personality)}</strong></div>
                <div><span style="color:var(--text-muted); font-size:0.78rem;">Selected Resume</span><br><strong>{html.escape(selected_resume_label[:36])}</strong></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    for err in validation_errors:
        render_error_message(err, title="Configuration Check")

    confirmed = st.checkbox("I have reviewed my configuration and am ready to begin", value=True)
    start_btn = st.button(
        "Confirm & Start Interview",
        type="primary",
        use_container_width=True,
        disabled=bool(validation_errors) or not confirmed,
    )

    if start_btn:
        if api_interview_type == "Coding":
            st.session_state["nav_page"] = "Coding Interview"
            st.toast("Redirecting to dedicated Coding Interview Sandbox...", icon="💻")
            st.rerun()

        config = {
            "interview_type": api_interview_type,
            "job_role": job_role.strip(),
            "experience_level": experience_level,
            "difficulty": difficulty,
            "duration_minutes": int(duration_minutes),
            "total_questions": int(total_questions),
            "language": language,
            "voice_gender": voice_gender,
            "voice_id": voice_id,
            "accent": accent,
            "speaking_speed": float(speaking_speed),
            "pitch": int(prefs.get("pitch", 0)),
            "resume_id": selected_resume_id,
            "instant_feedback": instant_feedback,
            "company_name": company_name.strip() or None,
            "years_of_experience": int(years_exp),
            "education_level": None if education_level == "Not Specified" else education_level,
            "relevant_skills": _split_csv(relevant_skills_str),
            "tech_stack": _split_csv(tech_stack_str),
            "interview_domain": interview_domain,
            "topics": topics,
            "technical_subject": technical_subject,
            "coding_language": coding_language,
            "interviewer_personality": personality,
        }
        with st.spinner("Preparing your AI interviewer and opening question..."):
            try:
                session = api_client.start_interview(token, config)
                st.session_state["active_interview"] = session
                st.session_state["last_evaluation"] = None
                st.session_state["nav_page"] = "Live Interview"
                st.toast("Interview started!", icon="🎙️")
                st.rerun()
            except ApiClientError as exc:
                render_error_message(str(exc), title="Could not start interview")


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_page

    run_standalone_page(render_interview_setup_page, "Interview Setup")
