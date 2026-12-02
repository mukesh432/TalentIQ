import html
import json
from typing import Any, Dict, List
import streamlit as st
import streamlit.components.v1 as components

from frontend.api_client import ApiClientError, api_client
from frontend.components.cards import render_page_header

_SPEED_PRESETS = [0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0]
_SUPPORTED_LANGUAGES = ["English", "Hindi", "Hinglish"]
_INTERVIEW_TYPES = ["Mixed", "HR", "Technical", "Behavioral", "Project-Based", "Coding"]
_JOB_ROLES = [
    "Full Stack Developer",
    "Python Developer",
    "AI/ML Engineer",
    "Data Scientist",
    "Java Developer",
    "Backend Developer",
    "Frontend Developer",
]
_EXPERIENCE_LEVELS = ["Fresher", "Intermediate", "Experienced"]
_DIFFICULTIES = ["Easy", "Medium", "Hard"]
_DURATIONS = [10, 20, 30, 45, 60]
_SUBJECTS = [
    "General / Full Stack",
    "Data Structures & Algorithms",
    "System Design",
    "Databases & SQL",
    "Python & Backend",
    "AI / ML",
    "Frontend & UI",
]
_CODING_LANGUAGES = ["python", "javascript", "java", "cpp"]
_PERSONALITIES = ["Professional", "Friendly", "Strict/Formal", "Supportive", "Technical Interviewer"]


def _load_profile(token: str) -> Dict[str, Any]:
    try:
        return api_client.get_profile(token)
    except ApiClientError:
        return {}


def _save_prefs(token: str, prefs: Dict[str, Any]) -> None:
    updated = api_client.update_profile(token, {"preferences": prefs})
    saved_prefs = updated.get("preferences", prefs)
    st.session_state["voice_prefs"] = saved_prefs
    if saved_prefs.get("theme") in ("dark", "light"):
        st.session_state["ui_theme"] = saved_prefs["theme"]


def _nearest_speed(val: float) -> float:
    return min(_SPEED_PRESETS, key=lambda x: abs(x - val))


def _render_voice_preview_player(
    text: str,
    audio_b64: str | None,
    mime_type: str | None,
    speed: float,
    volume: float,
    pitch: int,
    lang_code: str,
    voice_name_hint: str,
    voice_gender: str = "Female",
    theme: str = "dark",
    tts_engine_used: str = "edge_tts",
    backend_error: str | None = None,
) -> None:
    """Theme-aware Voice Preview Player with accurate states, contrast, and Play/Pause/Resume/Stop."""
    safe_b64 = audio_b64 or ""
    safe_mime = html.escape(mime_type or "audio/mpeg")
    safe_text = json.dumps(text)
    safe_lang = json.dumps(lang_code)
    safe_hint = json.dumps(voice_name_hint.split("(")[0].strip())
    safe_gender = json.dumps(voice_gender)
    safe_engine = json.dumps(tts_engine_used or "browser_tts")
    vol_clamped = max(0.0, min(1.0, float(volume)))
    speed_clamped = max(0.5, min(2.0, float(speed)))
    pitch_val = max(0.0, min(2.0, 1.0 + float(pitch) / 20.0))

    is_light = theme == "light"
    bg_card = "#FFFFFF" if is_light else "#181826"
    border_col = "#CBD5E1" if is_light else "#2E2E42"
    text_pri = "#0F172A" if is_light else "#F8FAFC"
    text_mut = "#475569" if is_light else "#CBD5E1"
    btn_bg = "#F1F5F9" if is_light else "#242438"
    btn_border = "#94A3B8" if is_light else "#475569"
    btn_hover = "#E2E8F0" if is_light else "#31314A"
    dis_bg = "#F8FAFC" if is_light else "#141420"
    dis_text = "#94A3B8" if is_light else "#64748B"

    if backend_error:
        st.warning(f"Backend TTS note: {backend_error}. Using browser speech fallback where supported.")

    html_code = f"""
    <style>
      .vp-card {{
        font-family: Inter, system-ui, -apple-system, sans-serif;
        padding: 14px 16px;
        border-radius: 12px;
        border: 1px solid {border_col};
        background: {bg_card};
        color: {text_pri};
      }}
      .vp-header {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
        flex-wrap: wrap;
        margin-bottom: 10px;
      }}
      .vp-title {{
        font-weight: 700;
        font-size: 0.92rem;
        color: {text_pri};
      }}
      .vp-meta {{
        font-size: 0.78rem;
        color: {text_mut};
        margin-top: 2px;
      }}
      .vp-status {{
        font-size: 0.78rem;
        font-weight: 600;
        padding: 4px 10px;
        border-radius: 999px;
        background: rgba(124, 58, 237, 0.16);
        color: {'#5B21B6' if is_light else '#DDD6FE'};
        border: 1px solid rgba(124, 58, 237, 0.35);
      }}
      .vp-controls {{
        display: flex;
        gap: 8px;
        flex-wrap: wrap;
      }}
      .vp-btn {{
        padding: 7px 14px;
        border-radius: 8px;
        font-size: 0.82rem;
        font-weight: 600;
        cursor: pointer;
        border: 1px solid {btn_border};
        background: {btn_bg};
        color: {text_pri};
        transition: background-color 0.15s ease, opacity 0.15s ease;
      }}
      .vp-btn:hover:not(:disabled) {{
        background: {btn_hover};
      }}
      .vp-btn-primary {{
        background: #6D28D9;
        border-color: #7C3AED;
        color: #FFFFFF;
      }}
      .vp-btn-primary:hover:not(:disabled) {{
        background: #5B21B6;
      }}
      .vp-btn-danger {{
        background: {'#FEF2F2' if is_light else 'rgba(239, 68, 68, 0.14)'};
        border-color: {'#DC2626' if is_light else '#EF4444'};
        color: {'#B91C1C' if is_light else '#FCA5A5'};
      }}
      .vp-btn:disabled {{
        background: {dis_bg};
        color: {dis_text};
        border-color: {border_col};
        cursor: not-allowed;
        opacity: 0.75;
      }}
    </style>
    <div class="vp-card">
      <div class="vp-header">
        <div>
          <div class="vp-title">Voice Preview Player — {html.escape(voice_name_hint)} ({html.escape(voice_gender)})</div>
          <div class="vp-meta">Speed: {speed_clamped:.2f}x • Volume: {int(round(vol_clamped * 100))}% • Engine: {html.escape(tts_engine_used or 'browser_tts')}</div>
        </div>
        <span id="vpStatus" class="vp-status">Ready</span>
      </div>
      <div class="vp-controls">
        <button id="vpPlay" class="vp-btn vp-btn-primary">▶ Play / Repeat</button>
        <button id="vpPause" class="vp-btn" disabled>⏸ Pause</button>
        <button id="vpResume" class="vp-btn" disabled>⏯ Resume</button>
        <button id="vpStop" class="vp-btn vp-btn-danger" disabled>⏹ Stop</button>
      </div>
    </div>
    <script>
      (function() {{
        const b64 = "{safe_b64}";
        const mime = "{safe_mime}";
        const text = {safe_text};
        const lang = {safe_lang};
        const hint = {safe_hint}.toLowerCase();
        const wantGender = {safe_gender};
        const engineUsed = {safe_engine};
        const vol = {vol_clamped:.2f};
        const rate = {speed_clamped:.2f};
        const pitch = {pitch_val:.2f};
        const statusEl = document.getElementById("vpStatus");
        const btnPlay = document.getElementById("vpPlay");
        const btnPause = document.getElementById("vpPause");
        const btnResume = document.getElementById("vpResume");
        const btnStop = document.getElementById("vpStop");
        let audioEl = null;
        let activeUtter = null;
        let hasPlayed = false;

        const FEMALE_HINTS = ["aria","jenny","sonia","libby","neerja","natasha","swara","zira","samantha","victoria","karen","moira","tessa","hazel","susan","heera","kalpana","female","woman","girl","google us english"];
        const MALE_HINTS = ["guy","andrew","ryan","prabhat","william","madhur","david","mark","daniel","george","alex","fred","ravi","hemant","male","man"];

        function isFemale(n) {{ return FEMALE_HINTS.some(k => n.includes(k)); }}
        function isMale(n) {{ return MALE_HINTS.some(k => n.includes(k)); }}
        function matchesGender(name) {{
          const n = (name || "").toLowerCase();
          return wantGender === "Female" ? (isFemale(n) && !isMale(n)) : (isMale(n) && !isFemale(n));
        }}
        function oppositeGender(name) {{
          const n = (name || "").toLowerCase();
          return wantGender === "Female" ? (isMale(n) && !isFemale(n)) : (isFemale(n) && !isMale(n));
        }}
        function pickVoice(voices) {{
          if (!voices || !voices.length) return null;
          const base = (lang || "en-US").split("-")[0].toLowerCase();
          if (hint) {{
            const hMatch = voices.find(v => v.name.toLowerCase().includes(hint) && !oppositeGender(v.name));
            if (hMatch) return hMatch;
          }}
          return voices.find(v => v.lang === lang && matchesGender(v.name))
              || voices.find(v => (v.lang || "").toLowerCase().startsWith(base) && matchesGender(v.name))
              || voices.find(v => v.lang === lang && !oppositeGender(v.name))
              || voices.find(v => (v.lang || "").toLowerCase().startsWith(base) && !oppositeGender(v.name))
              || voices[0];
        }}

        function setUiState(label, playing, paused) {{
          statusEl.textContent = label;
          btnPause.disabled = !playing;
          btnResume.disabled = !paused;
          btnStop.disabled = !(playing || paused);
        }}

        function stopAll(resetLabel) {{
          if (audioEl) {{
            try {{ audioEl.onended = null; audioEl.onerror = null; audioEl.pause(); audioEl.currentTime = 0; }} catch(e) {{}}
            audioEl = null;
          }}
          if (window.speechSynthesis) {{
            try {{ window.speechSynthesis.cancel(); }} catch(e) {{}}
          }}
          activeUtter = null;
          if (resetLabel) setUiState(resetLabel, false, false);
        }}

        function playPreview() {{
          stopAll("Generating");
          hasPlayed = false;
          if (b64 && b64.length > 20) {{
            audioEl = new Audio("data:" + mime + ";base64," + b64);
            audioEl.volume = vol;
            audioEl.playbackRate = rate;
            audioEl.onplay = () => {{
              hasPlayed = true;
              setUiState("Playing (" + rate + "x, " + Math.round(vol*100) + "% vol)", true, false);
            }};
            audioEl.onpause = () => {{
              if (audioEl && audioEl.currentTime > 0 && !audioEl.ended) {{
                setUiState("Paused", false, true);
              }}
            }};
            audioEl.onended = () => {{
              if (hasPlayed) setUiState("Completed", false, false);
              else setUiState("Error: Audio ended before playback", false, false);
            }};
            audioEl.onerror = () => setUiState("Error: Could not decode audio", false, false);
            audioEl.play().catch(() => {{
              setUiState("Ready — click ▶ Play / Repeat", false, false);
            }});
          }} else if (window.speechSynthesis && engineUsed !== "mock") {{
            const speakNow = () => {{
              const utter = new SpeechSynthesisUtterance(text);
              activeUtter = utter;
              utter.lang = lang;
              utter.rate = rate;
              utter.pitch = pitch;
              utter.volume = vol;
              const picked = pickVoice(window.speechSynthesis.getVoices());
              if (picked) utter.voice = picked;
              utter.onstart = () => {{
                hasPlayed = true;
                setUiState("Playing (" + wantGender + ", " + rate + "x)", true, false);
              }};
              utter.onpause = () => setUiState("Paused", false, true);
              utter.onresume = () => setUiState("Playing (" + wantGender + ", " + rate + "x)", true, false);
              utter.onend = () => {{
                if (hasPlayed) setUiState("Completed", false, false);
                else setUiState("Error: Browser speech did not start", false, false);
              }};
              utter.onerror = (ev) => {{
                if (ev && ev.error === "interrupted") return;
                setUiState("Error: Browser speech blocked or unavailable", false, false);
              }};
              window.speechSynthesis.speak(utter);
            }};
            setTimeout(() => {{
              const voices = window.speechSynthesis.getVoices();
              if (voices.length === 0) {{
                window.speechSynthesis.onvoiceschanged = () => {{ window.speechSynthesis.onvoiceschanged = null; speakNow(); }};
                setTimeout(speakNow, 150);
              }} else {{
                speakNow();
              }}
            }}, 50);
          }} else {{
            setUiState("Error: Voice synthesis unavailable in current mode", false, false);
          }}
        }}

        btnPlay.onclick = playPreview;
        btnPause.onclick = () => {{
          if (audioEl && !audioEl.paused) {{ audioEl.pause(); setUiState("Paused", false, true); }}
          else if (window.speechSynthesis && window.speechSynthesis.speaking) {{ window.speechSynthesis.pause(); setUiState("Paused", false, true); }}
        }};
        btnResume.onclick = () => {{
          if (audioEl && audioEl.paused && audioEl.currentTime > 0) {{
            audioEl.play().then(() => setUiState("Playing (" + rate + "x)", true, false)).catch(() => setUiState("Error: Resume blocked", false, true));
          }} else if (window.speechSynthesis && window.speechSynthesis.paused) {{
            window.speechSynthesis.resume();
            setUiState("Playing (" + wantGender + ", " + rate + "x)", true, false);
          }}
        }};
        btnStop.onclick = () => stopAll("Ready");

        playPreview();
      }})();
    </script>
    """
    components.html(html_code, height=130)


def render_settings_page(token: str) -> None:
    render_page_header(
        "Platform Settings",
        "Configure interview defaults, AI interviewer voice, appearance, notifications, security, and account data.",
        badge="Preferences",
        badge_variant="neutral",
    )

    profile = _load_profile(token)
    prefs: Dict[str, Any] = dict(profile.get("preferences") or st.session_state.get("voice_prefs") or {})

    tabs = st.tabs([
        "🎯 Interview Defaults",
        "🎙️ AI Voice & Speech",
        "🎨 Appearance",
        "🔔 Notifications",
        "🔒 Security & Session",
        "📦 Account & Data",
    ])

    # ── TAB 1: Interview Preferences ───────────────────────────────────────
    with tabs[0]:
        st.markdown("### Default Interview Preferences")
        st.caption("These defaults automatically populate Interview Setup. You can still override them per session.")

        ip1, ip2, ip3 = st.columns(3)
        with ip1:
            curr_type = prefs.get("preferred_interview_type", "Mixed")
            pref_type = st.selectbox(
                "Default Interview Type",
                _INTERVIEW_TYPES,
                index=_INTERVIEW_TYPES.index(curr_type) if curr_type in _INTERVIEW_TYPES else 0,
            )
            curr_role = prefs.get("default_job_role", profile.get("target_role", "Full Stack Developer"))
            pref_role = st.selectbox(
                "Default Job Role",
                _JOB_ROLES,
                index=_JOB_ROLES.index(curr_role) if curr_role in _JOB_ROLES else 0,
            )
        with ip2:
            curr_exp = prefs.get("default_experience_level", profile.get("experience_level", "Fresher"))
            pref_exp = st.selectbox(
                "Default Experience Level",
                _EXPERIENCE_LEVELS,
                index=_EXPERIENCE_LEVELS.index(curr_exp) if curr_exp in _EXPERIENCE_LEVELS else 0,
            )
            curr_diff = prefs.get("preferred_difficulty", "Medium")
            pref_diff = st.selectbox(
                "Default Difficulty",
                _DIFFICULTIES,
                index=_DIFFICULTIES.index(curr_diff) if curr_diff in _DIFFICULTIES else 1,
            )
        with ip3:
            curr_dur = int(prefs.get("default_duration_minutes", 20))
            pref_dur = st.selectbox(
                "Default Duration (Minutes)",
                _DURATIONS,
                index=_DURATIONS.index(curr_dur) if curr_dur in _DURATIONS else 1,
            )
            pref_q_count = st.slider(
                "Default Number of Questions",
                min_value=2,
                max_value=15,
                value=int(prefs.get("default_question_count", 6)),
            )

        ip4, ip5 = st.columns(2)
        with ip4:
            curr_lang = prefs.get("preferred_language", "English")
            pref_lang = st.selectbox(
                "Preferred Interview Language",
                _SUPPORTED_LANGUAGES,
                index=_SUPPORTED_LANGUAGES.index(curr_lang) if curr_lang in _SUPPORTED_LANGUAGES else 0,
                help="Languages supported by TalentIQ Gemini question generation and TTS.",
            )
            curr_code_lang = prefs.get("preferred_coding_language", "python")
            pref_code_lang = st.selectbox(
                "Preferred Programming Language",
                _CODING_LANGUAGES,
                index=_CODING_LANGUAGES.index(curr_code_lang) if curr_code_lang in _CODING_LANGUAGES else 0,
            )
        with ip5:
            existing_subjects = [s for s in prefs.get("preferred_technical_subjects", []) if s in _SUBJECTS]
            pref_subjects = st.multiselect(
                "Preferred Technical Subjects",
                _SUBJECTS,
                default=existing_subjects,
            )

        if st.button("💾 Save Interview Preferences", type="primary", key="save_interview_prefs_btn"):
            try:
                prefs.update({
                    "preferred_interview_type": pref_type,
                    "default_job_role": pref_role,
                    "default_experience_level": pref_exp,
                    "preferred_difficulty": pref_diff,
                    "default_duration_minutes": pref_dur,
                    "default_question_count": pref_q_count,
                    "preferred_language": pref_lang,
                    "preferred_coding_language": pref_code_lang,
                    "preferred_technical_subjects": pref_subjects,
                })
                _save_prefs(token, prefs)
                st.toast("Interview preferences saved!", icon="🎯")
            except ApiClientError as exc:
                st.error(f"Failed to save interview preferences: {exc}")

    # ── TAB 2: AI Voice & Speech ───────────────────────────────────────────
    with tabs[1]:
        st.markdown("### AI Interviewer Voice & Speech Controls")

        catalog: Dict[str, Any] = st.session_state.get("_voice_catalog_cache") or {}
        if not catalog:
            try:
                catalog = api_client.get_voice_catalog(token)
                st.session_state["_voice_catalog_cache"] = catalog
            except ApiClientError:
                st.warning("Could not load live voice catalog from backend.")

        voices: List[Dict[str, Any]] = catalog.get("voices", [])
        engine = catalog.get("engine", "edge_tts")
        supports_pitch = bool(catalog.get("supports_pitch", False))

        if engine != "edge_tts":
            st.info(
                f"Active TTS engine: `{engine}`. Granular Edge-TTS pitch requires `TTS_PROVIDER=edge_tts`. "
                "Fallback synthesis and browser SpeechSynthesis remain available."
            )

        vc1, vc2, vc3 = st.columns(3)
        with vc1:
            gender_choice = st.radio(
                "Interviewer Presentation",
                ["Female", "Male"],
                index=0 if prefs.get("preferred_voice", "Female") == "Female" else 1,
                horizontal=True,
            )
        with vc2:
            voice_lang_curr = prefs.get("preferred_language", "English")
            voice_lang = st.selectbox(
                "Voice Language",
                _SUPPORTED_LANGUAGES,
                index=_SUPPORTED_LANGUAGES.index(voice_lang_curr) if voice_lang_curr in _SUPPORTED_LANGUAGES else 0,
                key="voice_tab_lang",
            )
        with vc3:
            curr_pers = prefs.get("interviewer_personality", "Professional")
            personality = st.selectbox(
                "Interviewer Personality",
                _PERSONALITIES,
                index=_PERSONALITIES.index(curr_pers) if curr_pers in _PERSONALITIES else 0,
            )

        # Filter real catalog voices by gender and language compatibility
        gender_voices = [v for v in voices if v.get("gender") == gender_choice]
        if voice_lang == "Hindi":
            lang_voices = [v for v in gender_voices if v.get("language") == "Hindi"]
        elif voice_lang == "Hinglish":
            lang_voices = [v for v in gender_voices if v.get("accent") in ("Indian English", "Hindi")]
        else:
            lang_voices = [v for v in gender_voices if v.get("language") == "English"]
        display_voices = lang_voices or gender_voices or voices

        accents = sorted({v["accent"] for v in display_voices}) if display_voices else ["American English"]
        curr_accent = prefs.get("accent", accents[0])
        accent_choice = st.selectbox(
            "Accent / Region",
            accents,
            index=accents.index(curr_accent) if curr_accent in accents else 0,
        )

        accent_voices = [v for v in display_voices if v.get("accent") == accent_choice] or display_voices
        voice_options = {
            f"{v['name']} — {v['accent']} ({v['language']})": v["voice_id"]
            for v in accent_voices
        }
        if not voice_options:
            voice_options = {"Aria (US) — American English (English)": "en-US-AriaNeural"}

        curr_voice_id = prefs.get("voice_id", "en-US-AriaNeural")
        curr_label = next(
            (lbl for lbl, vid in voice_options.items() if vid == curr_voice_id),
            list(voice_options.keys())[0],
        )
        voice_label = st.selectbox(
            "Real Voice Selection (from active TTS catalog)",
            list(voice_options.keys()),
            index=list(voice_options.keys()).index(curr_label),
        )
        selected_voice_id = voice_options[voice_label]
        selected_meta = next((v for v in voices if v.get("voice_id") == selected_voice_id), {})
        selected_lang_code = selected_meta.get("lang_code", "en-US")
        selected_voice_name = selected_meta.get("name", "Aria")

        sp1, sp2, sp3 = st.columns(3)
        with sp1:
            curr_speed = _nearest_speed(float(prefs.get("speaking_speed", 1.0)))
            speaking_speed = st.select_slider(
                "Speaking Speed",
                options=_SPEED_PRESETS,
                value=curr_speed,
                format_func=lambda x: f"{x:.2f}x" if x in (0.75, 1.25, 1.75) else f"{x:.1f}x",
            )
        with sp2:
            volume_pct = st.slider(
                "Speaking Volume (%)",
                min_value=0,
                max_value=100,
                step=5,
                value=int(round(float(prefs.get("playback_volume", 1.0)) * 100)),
                help="Applied to browser audio playback and SpeechSynthesis where supported.",
            )
        with sp3:
            if supports_pitch:
                pitch = st.slider(
                    "Pitch (Hz deviation)",
                    min_value=-10,
                    max_value=10,
                    step=1,
                    value=int(prefs.get("pitch", 0)),
                )
            else:
                pitch = 0
                st.caption("Pitch adjustment disabled (requires `TTS_PROVIDER=edge_tts`).")

        st.markdown("#### Speech Behavior & Microphone Detection")
        sb1, sb2, sb3 = st.columns(3)
        with sb1:
            auto_play = st.checkbox("Auto-play question audio", value=bool(prefs.get("auto_play_tts", True)))
            speak_feedback = st.checkbox("Speak evaluation feedback aloud", value=bool(prefs.get("speak_feedback", False)))
        with sb2:
            instant_feedback = st.checkbox("Show instant feedback after answer", value=bool(prefs.get("instant_feedback", True)))
            silence_duration = st.slider(
                "Auto-stop silence (sec)",
                min_value=3.0,
                max_value=8.0,
                step=0.5,
                value=float(prefs.get("silence_duration_sec", 4.5)),
            )
        with sb3:
            silence_threshold = st.slider(
                "Silence threshold",
                min_value=0.005,
                max_value=0.05,
                step=0.005,
                value=float(prefs.get("silence_threshold", 0.018)),
                format="%.3f",
            )
            max_record_seconds = st.slider(
                "Max answer duration (sec)",
                min_value=30,
                max_value=300,
                step=10,
                value=int(prefs.get("max_record_seconds", 120)),
            )

        # Voice Preview
        st.markdown("---")
        st.markdown("#### 🔊 Test Voice Preview")
        default_sample = (
            "नमस्ते! मैं आपका एआई इंटरव्यूअर हूँ। आज हम आपका तकनीकी साक्षात्कार शुरू करेंगे।"
            if voice_lang == "Hindi"
            else "Hello! I am your TalentIQ AI interviewer. Let us begin your technical interview."
        )
        preview_text = st.text_input("Preview sentence", value=default_sample, key="voice_preview_text")
        if st.button("🔊 Test Voice", key="test_voice_btn"):
            with st.spinner("Synthesizing voice preview..."):
                try:
                    result = api_client.test_voice(
                        token=token,
                        voice_id=selected_voice_id,
                        speaking_speed=speaking_speed,
                        pitch=pitch,
                        language=voice_lang,
                        voice_gender=gender_choice,
                        accent=accent_choice,
                        text=preview_text,
                    )
                    st.session_state["voice_preview_payload"] = {
                        "text": preview_text,
                        "audio_base64": result.get("audio_base64"),
                        "audio_mime_type": result.get("audio_mime_type"),
                        "tts_engine_used": result.get("tts_engine_used", "browser_tts"),
                        "error": result.get("error"),
                        "speed": speaking_speed,
                        "volume": volume_pct / 100.0,
                        "pitch": pitch,
                        "lang_code": selected_lang_code,
                        "voice_name": selected_voice_name,
                        "voice_gender": gender_choice,
                    }
                except ApiClientError as exc:
                    st.error(f"Voice preview failed: {exc}")

        if st.session_state.get("voice_preview_payload"):
            vp = st.session_state["voice_preview_payload"]
            _render_voice_preview_player(
                text=vp["text"],
                audio_b64=vp["audio_base64"],
                mime_type=vp["audio_mime_type"],
                speed=vp["speed"],
                volume=vp["volume"],
                pitch=vp["pitch"],
                lang_code=vp["lang_code"],
                voice_name_hint=vp["voice_name"],
                voice_gender=vp.get("voice_gender", "Female"),
                theme=st.session_state.get("ui_theme", "dark"),
                tts_engine_used=vp.get("tts_engine_used", "browser_tts"),
                backend_error=vp.get("error"),
            )

        st.markdown("---")
        if st.button("💾 Save Voice & Audio Settings", type="primary", key="save_voice_btn"):
            try:
                prefs.update({
                    "voice_id": selected_voice_id,
                    "preferred_voice": gender_choice,
                    "preferred_language": voice_lang,
                    "accent": accent_choice,
                    "speaking_speed": speaking_speed,
                    "playback_volume": round(volume_pct / 100.0, 2),
                    "pitch": pitch,
                    "interviewer_personality": personality,
                    "auto_play_tts": auto_play,
                    "speak_feedback": speak_feedback,
                    "instant_feedback": instant_feedback,
                    "silence_duration_sec": silence_duration,
                    "silence_threshold": silence_threshold,
                    "max_record_seconds": max_record_seconds,
                })
                _save_prefs(token, prefs)
                st.toast("Voice & audio settings saved!", icon="🎙️")
                st.rerun()
            except ApiClientError as exc:
                st.error(f"Failed to save voice settings: {exc}")

    # ── TAB 3: Appearance ──────────────────────────────────────────────────
    with tabs[2]:
        st.markdown("### Theme & Appearance")
        current_theme = prefs.get("theme", st.session_state.get("ui_theme", "dark"))
        col1, col2 = st.columns([2, 3])
        with col1:
            theme_choice = st.radio(
                "Select UI Theme",
                ["dark", "light"],
                index=0 if current_theme == "dark" else 1,
                format_func=lambda x: "🌙 Dark Mode" if x == "dark" else "☀️ Light Mode",
                horizontal=True,
            )
        with col2:
            st.markdown(
                f"""
                <div style="
                    padding:1rem 1.4rem;
                    border-radius:12px;
                    background:{'#11111B' if theme_choice == 'dark' else '#FFFFFF'};
                    border:1px solid {'#272738' if theme_choice == 'dark' else '#E4E4E7'};
                    color:{'#F8FAFC' if theme_choice == 'dark' else '#18181B'};
                    font-size:0.95rem;
                ">
                    <strong>{'🌙 Dark Mode Preview' if theme_choice == 'dark' else '☀️ Light Mode Preview'}</strong><br/>
                    Synchronized across Dashboard, Interview Room, Coding Lab, Resume Studio, Practice Arena, and PDF Studio.
                </div>
                """,
                unsafe_allow_html=True,
            )
        if st.button("Apply & Save Theme", type="primary", key="apply_theme_btn"):
            try:
                prefs["theme"] = theme_choice
                _save_prefs(token, prefs)
                st.toast(f"Theme switched to {'Dark' if theme_choice == 'dark' else 'Light'} Mode!", icon="🎨")
                st.rerun()
            except ApiClientError as exc:
                st.error(f"Failed to save theme: {exc}")

    # ── TAB 4: Notifications ───────────────────────────────────────────────
    with tabs[3]:
        st.markdown("### Notification Preferences")
        st.info(
            "Notification preferences are stored persistently in your TalentIQ profile. "
            "Browser push notifications are not configured in this deployment; email reminders require SMTP to be enabled on the backend."
        )
        n_int = st.checkbox("Interview reminders", value=bool(prefs.get("notify_interview_reminders", False)))
        n_prac = st.checkbox("Practice reminders", value=bool(prefs.get("notify_practice_reminders", False)))
        n_prog = st.checkbox("Weekly progress summaries", value=bool(prefs.get("notify_progress_summaries", False)))
        n_prod = st.checkbox("Product notifications & release notes", value=bool(prefs.get("notify_product_updates", False)))

        if st.button("💾 Save Notification Preferences", type="primary", key="save_notif_btn"):
            try:
                prefs.update({
                    "notify_interview_reminders": n_int,
                    "notify_practice_reminders": n_prac,
                    "notify_progress_summaries": n_prog,
                    "notify_product_updates": n_prod,
                })
                _save_prefs(token, prefs)
                st.toast("Notification preferences saved!", icon="🔔")
            except ApiClientError as exc:
                st.error(f"Failed to save notification preferences: {exc}")

    # ── TAB 5: Security & Session ──────────────────────────────────────────
    with tabs[4]:
        st.markdown("### Security & Session Management")
        sec1, sec2 = st.columns([1.4, 1])
        with sec1:
            st.markdown("#### Change Password")
            with st.form("change_pw_form"):
                curr_pw = st.text_input("Current Password", type="password")
                new_pw = st.text_input("New Password (min 8 chars, letters + numbers)", type="password")
                conf_pw = st.text_input("Confirm New Password", type="password")
                pw_btn = st.form_submit_button("Update Password", type="primary")

            if pw_btn:
                if len(new_pw) < 8 or new_pw != conf_pw:
                    st.error("New passwords must match and be at least 8 characters.")
                elif not any(c.isalpha() for c in new_pw) or not any(c.isdigit() for c in new_pw):
                    st.error("New password must contain at least one letter and one digit.")
                else:
                    try:
                        api_client.change_password(token, curr_pw, new_pw)
                        st.success("Password updated successfully.")
                    except ApiClientError as exc:
                        st.error(f"Password update failed: {exc}")

        with sec2:
            st.markdown("#### Active Session")
            try:
                sess_info = api_client.get_session_info(token)
                st.markdown(f"**Auth Method:** {sess_info.get('auth_method', 'Bearer JWT')}")
                st.markdown(f"**Account Email:** {sess_info.get('email', profile.get('email', ''))}")
                st.markdown(f"**Issued At (UTC):** `{str(sess_info.get('issued_at', 'N/A'))[:19]}`")
                st.markdown(f"**Expires At (UTC):** `{str(sess_info.get('expires_at', 'N/A'))[:19]}`")
                st.markdown(f"**Session TTL:** {sess_info.get('session_ttl_minutes', 120)} minutes")
            except ApiClientError:
                st.caption("Session metadata unavailable.")

            if st.button("Sign Out Now", key="settings_logout_btn", use_container_width=True):
                try:
                    api_client.logout(token)
                except ApiClientError:
                    pass
                for key in list(st.session_state.keys()):
                    del st.session_state[key]
                st.rerun()

    # ── TAB 6: Account & Data Management ───────────────────────────────────
    with tabs[5]:
        st.markdown("### Account Information & Data Export")
        ac1, ac2, ac3 = st.columns(3)
        with ac1:
            st.markdown(f"**Account ID**\n\n`{profile.get('id', 'N/A')}`")
        with ac2:
            st.markdown(f"**Created At**\n\n`{str(profile.get('created_at', 'N/A'))[:19]}`")
        with ac3:
            st.markdown(f"**Last Updated**\n\n`{str(profile.get('updated_at', 'N/A'))[:19]}`")

        st.markdown("#### Export Your Data")
        st.caption("Download a JSON archive of your TalentIQ profile and activity records (resumes, interviews, coding submissions, practice arena, notes, and reports).")
        if st.button("Prepare My Data Export", key="prepare_export_btn"):
            with st.spinner("Exporting your TalentIQ records..."):
                try:
                    export_payload = api_client.export_my_data(token)
                    st.session_state["account_export_json"] = json.dumps(export_payload, indent=2, default=str)
                    st.toast("Data export ready for download!", icon="📦")
                except ApiClientError as exc:
                    st.error(f"Export failed: {exc}")

        if st.session_state.get("account_export_json"):
            st.download_button(
                "⬇️ Download TalentIQ Data (JSON)",
                data=st.session_state["account_export_json"],
                file_name="talentiq_my_data.json",
                mime="application/json",
                key="download_export_btn",
            )

        st.markdown("---")
        st.markdown("### ⚠️ Danger Zone — Delete Account")
        st.caption("This action permanently deletes your account and all associated TalentIQ records. It cannot be undone.")
        confirm_del = st.checkbox(
            "I understand that deleting my account permanently removes all resumes, interviews, coding submissions, arena attempts, notes, and reports.",
            key="confirm_delete_chk",
        )
        confirm_phrase = st.text_input(
            "Type DELETE to confirm permanent account deletion",
            key="confirm_delete_phrase",
        )
        can_delete = confirm_del and confirm_phrase.strip() == "DELETE"
        if st.button("🗑️ Delete My Account Permanently", type="secondary", disabled=not can_delete, key="delete_acct_btn"):
            try:
                api_client.delete_account(token, confirm=True)
                for key in list(st.session_state.keys()):
                    del st.session_state[key]
                st.toast("Account deleted permanently.", icon="🗑️")
                st.rerun()
            except ApiClientError as exc:
                st.error(f"Account deletion failed: {exc}")


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_page

    run_standalone_page(render_settings_page, "Settings")
