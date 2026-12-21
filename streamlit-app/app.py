"""NOVA AI V2.0 — Futuristic Streamlit Intelligence Command Centre.

Connects to the local NOVA FastAPI V2.0 backend (http://127.0.0.1:8000) and
Windows Desktop Companion (http://127.0.0.1:8765), supporting local Ollama
(gemma3:4b, llama3, mistral) and cloud Gemini, real-time streaming chat,
native microphone voice commands, Edge Neural TTS auto-speak, live present data
(clock, telemetry, weather, news), tasks, memory, RAG docs, and approvals.
"""

from __future__ import annotations

import hashlib
import os
from typing import Any

import httpx
import streamlit as st
from nova_client import DEFAULT_API_BASE, NovaClientError, NovaStreamlitClient
from standalone_engine import StandaloneCloudClient

st.set_page_config(
    page_title="NOVA AI — Neural Optimised Virtual Assistant",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)

NOVA_CSS = """
<style>
  .stApp {
    background: radial-gradient(circle at 18% 12%, rgba(0, 217, 255, 0.08), transparent 42%),
                radial-gradient(circle at 85% 20%, rgba(56, 189, 248, 0.07), transparent 38%),
                #070B14;
    color: #E6F1FF;
  }
  section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #091020 0%, #070B14 100%);
    border-right: 1px solid rgba(0, 217, 255, 0.16);
  }
  .nova-card {
    background: rgba(13, 21, 37, 0.86);
    border: 1px solid rgba(0, 217, 255, 0.22);
    border-radius: 16px;
    padding: 1rem 1.2rem;
    box-shadow: 0 8px 28px rgba(0, 0, 0, 0.35);
    margin-bottom: 0.9rem;
  }
  .nova-badge {
    display: inline-block;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 0.76rem;
    font-weight: 600;
    border: 1px solid rgba(0, 217, 255, 0.38);
    background: rgba(0, 217, 255, 0.12);
    color: #67E8F9;
    margin-right: 6px;
    margin-bottom: 4px;
  }
  .nova-badge-ok {
    border-color: rgba(34, 197, 94, 0.45);
    background: rgba(34, 197, 94, 0.14);
    color: #86EFAC;
  }
  .nova-badge-warn {
    border-color: rgba(245, 158, 11, 0.45);
    background: rgba(245, 158, 11, 0.14);
    color: #FDE68A;
  }
  .nova-badge-err {
    border-color: rgba(239, 68, 68, 0.5);
    background: rgba(239, 68, 68, 0.16);
    color: #FCA5A5;
  }
  .nova-core-title {
    font-size: 1.55rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    color: #E6F1FF;
    margin: 0;
  }
  .nova-core-sub {
    font-size: 0.82rem;
    color: #94A3B8;
    margin: 2px 0 0 0;
  }
  .nova-pilot-banner {
    background: linear-gradient(90deg, rgba(0, 217, 255, 0.14), rgba(34, 197, 94, 0.14));
    border: 1px solid rgba(34, 197, 94, 0.45);
    border-radius: 14px;
    padding: 0.7rem 1.05rem;
    margin-bottom: 0.9rem;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
  }
  .nova-pilot-hero {
    background: radial-gradient(circle at 12% 20%, rgba(0, 217, 255, 0.16), transparent 52%),
                linear-gradient(135deg, rgba(13, 21, 37, 0.94), rgba(10, 28, 46, 0.92));
    border: 1px solid rgba(0, 217, 255, 0.36);
    border-radius: 18px;
    padding: 1.15rem 1.35rem;
    margin-bottom: 1rem;
    box-shadow: 0 12px 32px rgba(0, 217, 255, 0.10);
  }
  div[data-testid="stMetric"] {
    background: rgba(13, 21, 37, 0.85);
    border: 1px solid rgba(0, 217, 255, 0.18);
    border-radius: 14px;
    padding: 0.75rem 0.9rem;
  }
</style>
"""
st.markdown(NOVA_CSS, unsafe_allow_html=True)

NOVA_CORE_SVG = """
<svg width="44" height="44" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
  <circle cx="32" cy="32" r="28" stroke="#00D9FF" stroke-opacity="0.35" stroke-width="1.5" stroke-dasharray="6 4"/>
  <circle cx="32" cy="32" r="20" stroke="#38BDF8" stroke-opacity="0.6" stroke-width="1.5"/>
  <path d="M32 8L36.8 27.2L56 32L36.8 36.8L32 56L27.2 36.8L8 32L27.2 27.2L32 8Z" fill="#00D9FF"/>
  <circle cx="32" cy="32" r="4" fill="#E6F1FF"/>
</svg>
"""


def _read_secret(name: str) -> str | None:
    try:
        val = st.secrets.get(name)
        if val is not None and str(val).strip():
            return str(val).strip()
    except Exception:
        pass
    env_val = os.environ.get(name)
    return env_val.strip() if env_val and env_val.strip() else None


def _probe_local_backend(api_base: str) -> bool:
    try:
        with httpx.Client(timeout=0.9, trust_env=False) as client:
            resp = client.get(f"{api_base.rstrip('/')}/api/v1/health")
            return resp.status_code == 200
    except Exception:
        return False


def get_client() -> NovaStreamlitClient | StandaloneCloudClient:
    api_base = _read_secret("NOVA_API_BASE_URL") or st.session_state.get(
        "api_base", DEFAULT_API_BASE
    )
    if st.session_state.get("runtime_mode") is None:
        st.session_state["runtime_mode"] = (
            "local_backend" if _probe_local_backend(api_base) else "cloud_standalone"
        )
    if st.session_state["runtime_mode"] == "local_backend":
        return NovaStreamlitClient(api_base)
    return StandaloneCloudClient(st.session_state, api_key=_read_secret("GEMINI_API_KEY"))


def check_optional_access_gate() -> bool:
    """Protect a public Streamlit Cloud URL when NOVA_ACCESS_CODE is set in Secrets."""
    required_code = _read_secret("NOVA_ACCESS_CODE")
    if not required_code or st.session_state.get("nova_access_unlocked"):
        return True
    st.markdown("## NOVA AI — Private Access Gate")
    st.caption("Enter your configured NOVA access passcode to unlock this cloud deployment.")
    with st.form("nova_gate_form"):
        entered = st.text_input("Access Passcode", type="password")
        if st.form_submit_button("Unlock NOVA", type="primary"):
            if entered.strip() == required_code:
                st.session_state["nova_access_unlocked"] = True
                st.rerun()
            else:
                st.error("Invalid access passcode.")
    return False


def init_state() -> None:
    defaults: dict[str, Any] = {
        "api_base": DEFAULT_API_BASE,
        "nav_page": "Command Centre",
        "active_conv_id": None,
        "pending_prompt": None,
        "last_audio_bytes": None,
        "last_audio_seq": 0,
        "last_actions": [],
        "last_mic_hash": None,
        "auto_speak": True,
        "autonomous_mode": True,
        "autopilot_active": False,
        "autopilot_history": [],
        "pending_autopilot_goal": None,
        "last_pilot_mic_hash": None,
        "weather_city": "Bengaluru",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def maybe_speak(client: NovaStreamlitClient, text: str, prefs: dict[str, Any]) -> None:
    """Synthesize Edge Neural TTS audio for autoplay when Auto-Speak is enabled."""
    if not st.session_state.get("auto_speak", True):
        return
    if not prefs.get("voice_enabled", True) or prefs.get("voice_muted", False):
        return
    clean = (text or "").strip()
    if not clean:
        return
    try:
        audio_bytes = client.speak_text(
            clean,
            voice_id=prefs.get("voice_id"),
            language=prefs.get("voice_language"),
            rate=prefs.get("voice_speed"),
        )
        st.session_state["last_audio_bytes"] = audio_bytes
        st.session_state["last_audio_seq"] = st.session_state.get("last_audio_seq", 0) + 1
    except NovaClientError:
        pass


def render_action_pills(actions: list[dict[str, Any]]) -> None:
    if not actions:
        return
    html_parts: list[str] = []
    for act in actions:
        status = act.get("status", "info")
        cls = "nova-badge"
        if status == "success":
            cls += " nova-badge-ok"
        elif status == "queued_approval":
            cls += " nova-badge-warn"
        elif status in ("blocked", "offline", "error"):
            cls += " nova-badge-err"
        label = str(act.get("label") or act.get("tool") or "Action")
        html_parts.append(f'<span class="{cls}">✦ {label}</span>')
    st.markdown("".join(html_parts), unsafe_allow_html=True)


def render_sidebar(
    client: NovaStreamlitClient,
    readiness: dict[str, Any] | None,
    prefs: dict[str, Any] | None,
    models_data: dict[str, Any] | None,
    emergency: dict[str, Any] | None,
) -> str:
    with st.sidebar:
        st.html(
            f"""
            <div style="display:flex;align-items:center;gap:12px;padding:4px 0 12px 0;">
              {NOVA_CORE_SVG}
              <div>
                <p class="nova-core-title">NOVA <span style="color:#00D9FF;">AI</span></p>
                <p class="nova-core-sub">V2.0 · Streamlit Edition</p>
              </div>
            </div>
            """
        )

        if readiness:
            status_label = readiness.get("ai_status_label", "Ready")
            cls = "nova-badge-ok" if readiness.get("ai_configured") else "nova-badge-warn"
            st.markdown(
                f'<span class="nova-badge {cls}">● {status_label}</span>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<span class="nova-badge nova-badge-err">● Backend Offline</span>',
                unsafe_allow_html=True,
            )

        pages = [
            "Command Centre",
            "Auto-Pilot",
            "AI Chat & Voice",
            "Tasks & My Day",
            "Memory & Docs RAG",
            "System Monitor",
            "Automation & Approvals",
            "Settings & Diagnostics",
        ]

        # Prominent Auto-Pilot Mode Toggle
        pilot_now = bool(st.session_state.get("autopilot_active", False))
        if pilot_now:
            st.markdown(
                '<span class="nova-badge nova-badge-ok">✦ AUTO-PILOT ACTIVE</span>',
                unsafe_allow_html=True,
            )
        pilot_toggled = st.toggle(
            "✦ Auto-Pilot Mode",
            value=pilot_now,
            help="Enables multi-step autonomous mission planning, Auto-Speak TTS, and authorised tool execution.",
        )
        if pilot_toggled != pilot_now:
            st.session_state["autopilot_active"] = pilot_toggled
            if pilot_toggled:
                st.session_state["auto_speak"] = True
                st.session_state["autonomous_mode"] = True
                st.session_state["nav_page"] = "Auto-Pilot"
                if prefs:
                    maybe_speak(
                        client,
                        "NOVA Auto-Pilot mode activated. Tell me your mission or pick a preset.",
                        prefs,
                    )
                st.toast("NOVA Auto-Pilot Mode Activated")
            else:
                st.toast("NOVA Auto-Pilot Mode Disengaged")
            st.rerun()

        current_idx = (
            pages.index(st.session_state["nav_page"])
            if st.session_state["nav_page"] in pages
            else 0
        )
        chosen = st.radio("Workspace", pages, index=current_idx, label_visibility="collapsed")
        st.session_state["nav_page"] = chosen

        st.divider()

        # Quick Provider & Model Switcher
        is_cloud = bool(getattr(client, "is_cloud_standalone", False))
        if prefs and models_data:
            models = models_data.get("models") or []
            cur_provider = "gemini" if is_cloud else prefs.get("ai_provider", "gemini")
            provider_opts = ["gemini"] if is_cloud else ["ollama", "gemini"]
            prov_label = st.selectbox(
                "AI Provider",
                options=provider_opts,
                index=provider_opts.index(cur_provider) if cur_provider in provider_opts else 0,
                format_func=lambda p: (
                    "Ollama (Local On-Device)"
                    if p == "ollama"
                    else (
                        "Google Gemini (Cloud Standalone)" if is_cloud else "Google Gemini (Cloud)"
                    )
                ),
            )
            matching = [m for m in models if m.get("provider") == prov_label] or models
            model_ids = [m["id"] for m in matching]
            cur_model = prefs.get("preferred_model")
            default_idx = model_ids.index(cur_model) if cur_model in model_ids else 0
            selected_model = st.selectbox("Active Model", options=model_ids, index=default_idx)

            if prov_label != cur_provider or selected_model != cur_model:
                updated = {
                    **prefs,
                    "ai_provider": prov_label,
                    "ai_routing_mode": "local" if prov_label == "ollama" else "auto",
                    "preferred_model": selected_model,
                }
                try:
                    client.save_preferences(updated)
                    st.toast(f"Switched NOVA to {selected_model} ({prov_label.title()})")
                    st.rerun()
                except NovaClientError as err:
                    st.error(err.message)

        if is_cloud:
            st.caption("☁ Running in Standalone Cloud Mode (no local backend needed).")
            if st.button("Retry Local Backend", use_container_width=True):
                st.session_state["runtime_mode"] = None
                st.rerun()

        st.session_state["auto_speak"] = st.toggle(
            "Auto-Speak Replies (Edge TTS)",
            value=st.session_state["auto_speak"],
        )
        st.session_state["autonomous_mode"] = st.toggle(
            "Autonomous Tool Execution",
            value=st.session_state["autonomous_mode"],
        )

        st.divider()
        is_stopped = bool(emergency and emergency.get("active"))
        if is_stopped:
            st.error("EMERGENCY STOP ACTIVE")
            if st.button("Resume Operations", use_container_width=True, type="primary"):
                client.resume_emergency_stop()
                st.rerun()
        else:
            if st.button("Emergency Stop", use_container_width=True):
                client.trigger_emergency_stop("Sidebar Emergency Stop")
                st.rerun()

        return chosen


def page_command_centre(
    client: NovaStreamlitClient,
    readiness: dict[str, Any],
    prefs: dict[str, Any],
) -> None:
    st.markdown(f"## Welcome, {prefs.get('preferred_name', 'Operator')} — NOVA Command Centre")
    st.caption(
        f"Provider: **{readiness.get('ai_provider')}** · "
        f"Model: `{prefs.get('preferred_model')}` · "
        f"Status: **{readiness.get('ai_status_label')}**"
    )

    col_city, col_ref, col_pilot, col_routine = st.columns([2, 1.1, 1.3, 1.4])
    with col_city:
        city = st.text_input(
            "Live Weather City",
            value=st.session_state.get("weather_city", "Bengaluru"),
            label_visibility="collapsed",
            placeholder="City for live weather (e.g. Bengaluru)...",
        )
        st.session_state["weather_city"] = city
    with col_ref:
        refresh_clicked = st.button("Refresh Live Data", use_container_width=True)
    with col_pilot:
        pilot_btn_label = (
            "✦ Open Auto-Pilot"
            if st.session_state.get("autopilot_active")
            else "✦ Launch Auto-Pilot"
        )
        if st.button(pilot_btn_label, use_container_width=True, type="primary"):
            st.session_state["autopilot_active"] = True
            st.session_state["auto_speak"] = True
            st.session_state["autonomous_mode"] = True
            st.session_state["nav_page"] = "Auto-Pilot"
            maybe_speak(
                client,
                "NOVA Auto-Pilot mode activated. Tell me your mission or pick a preset.",
                prefs,
            )
            st.rerun()
    with col_routine:
        if st.button("Activate Daily Routines", use_container_width=True):
            try:
                res = client.activate_routines()
                st.success(res.get("message", "Autonomous routines active."))
                maybe_speak(client, res.get("message", ""), prefs)
            except NovaClientError as err:
                st.error(err.message)

    if refresh_clicked:
        st.rerun()

    # Quick Autonomous Command Bar
    with st.form("quick_cmd_form", clear_on_submit=True):
        c1, c2 = st.columns([5, 1])
        with c1:
            quick_cmd = st.text_input(
                "Ask NOVA or issue an autonomous command",
                label_visibility="collapsed",
                placeholder="Ask anything or say: 'Open Calculator', 'Check my CPU', 'Remind me to study tomorrow', 'Give me today's news'...",
            )
        with c2:
            send_quick = st.form_submit_button("Run NOVA", use_container_width=True, type="primary")
        if send_quick and quick_cmd.strip():
            st.session_state["pending_prompt"] = quick_cmd.strip()
            st.session_state["nav_page"] = "AI Chat & Voice"
            st.rerun()

    # One-click Autonomous Quick Pills
    q_cols = st.columns(5)
    quick_presets = [
        ("Live Present Data", "Give me the present data"),
        ("Morning Briefing", "Start my morning briefing"),
        ("PC Health Check", "Check my CPU, RAM, and battery health"),
        ("Open Calculator", "Open Calculator"),
        ("Today's News", "Give me today's latest news"),
    ]
    for col, (label, prompt) in zip(q_cols, quick_presets, strict=True):
        with col:
            if st.button(label, use_container_width=True):
                st.session_state["pending_prompt"] = prompt
                st.session_state["nav_page"] = "AI Chat & Voice"
                st.rerun()

    # Live Present Data Metrics
    try:
        present = client.get_present_data(include_news=True, city=city or None)
    except NovaClientError as err:
        st.warning(f"Could not load live present data: {err.message}")
        present = {}

    snap = present.get("snapshot") or {}
    clock = snap.get("clock") or {}
    tel = snap.get("telemetry") or {}
    wx = present.get("weather")
    headlines = present.get("headlines") or []

    if clock:
        st.html(
            f"""
            <div class="nova-card">
              <div style="font-size:0.78rem;color:#67E8F9;text-transform:uppercase;letter-spacing:0.08em;">
                Live Local Clock &amp; Workspace Pulse
              </div>
              <div style="font-size:1.25rem;font-weight:700;margin-top:4px;">
                {clock.get("human_summary", "")}
              </div>
            </div>
            """
        )

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric(
        "CPU Usage", f"{tel['cpu_percent']}%" if tel.get("cpu_percent") is not None else "Offline"
    )
    m2.metric(
        "RAM Usage",
        f"{tel['memory_percent']}%" if tel.get("memory_percent") is not None else "Offline",
    )
    m3.metric(
        "Battery",
        f"{tel['battery_percent']}%" if tel.get("battery_percent") is not None else "N/A",
        "Plugged in"
        if tel.get("power_plugged")
        else ("On battery" if tel.get("battery_percent") is not None else None),
    )
    m4.metric(
        "Pending Tasks",
        snap.get("pending_tasks_count", 0),
        f"{snap.get('overdue_tasks_count', 0)} overdue",
    )
    m5.metric(
        "Pending Approvals",
        snap.get("pending_approvals_count", 0),
        f"{snap.get('active_workflows_count', 0)} active workflows",
    )

    left, right = st.columns([1.2, 1])
    with left:
        st.subheader("Live System Readiness")
        for chk in readiness.get("checks", []):
            status = chk.get("status", "info")
            badge_cls = (
                "nova-badge-ok"
                if status in ("online", "connected", "active", "ready", "ai_operational")
                else "nova-badge-warn"
                if status in ("local_dev", "ai_configured", "unconfigured", "service_degraded")
                else "nova-badge-err"
            )
            st.html(
                f"""
                <div class="nova-card" style="padding:0.65rem 0.9rem;margin-bottom:0.5rem;">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                    <div>
                      <strong>{chk.get("label")}</strong>
                      <div style="font-size:0.78rem;color:#94A3B8;">{chk.get("detail")}</div>
                    </div>
                    <span class="nova-badge {badge_cls}">{chk.get("display_status")}</span>
                  </div>
                </div>
                """
            )

    with right:
        if wx:
            st.subheader(f"Live Weather — {wx.get('location')}")
            st.html(
                f"""
                <div class="nova-card">
                  <div style="font-size:1.5rem;font-weight:700;color:#67E8F9;">
                    {wx.get("temperature_c")}°C · {wx.get("condition")}
                  </div>
                  <div style="font-size:0.84rem;color:#94A3B8;margin-top:4px;">
                    Feels like {wx.get("feels_like_c")}°C · Humidity {wx.get("humidity_percent")}% · Wind {wx.get("wind_kmh")} km/h
                  </div>
                </div>
                """
            )

        st.subheader("Today's Live Headlines")
        if headlines:
            for item in headlines[:5]:
                title = item.get("title", "")
                pub = item.get("published_at", "")
                st.markdown(
                    f"- **{title}**  \n  <span style='color:#94A3B8;font-size:0.76rem;'>{pub}</span>",
                    unsafe_allow_html=True,
                )
        else:
            st.info("Live headlines unavailable while offline.")

    if st.session_state.get("last_audio_bytes"):
        st.audio(st.session_state["last_audio_bytes"], format="audio/mpeg", autoplay=True)
        st.session_state["last_audio_bytes"] = None


def page_autopilot(
    client: NovaStreamlitClient | StandaloneCloudClient,
    readiness: dict[str, Any],
    prefs: dict[str, Any],
    emergency: dict[str, Any] | None,
) -> None:
    is_stopped = bool(emergency and emergency.get("active"))
    pilot_active = bool(st.session_state.get("autopilot_active", False))
    state_badge = (
        '<span class="nova-badge nova-badge-err">● EMERGENCY STOPPED</span>'
        if is_stopped
        else (
            '<span class="nova-badge nova-badge-ok">✦ AUTO-PILOT ENGAGED</span>'
            if pilot_active
            else '<span class="nova-badge nova-badge-warn">● STANDBY</span>'
        )
    )
    ai_engine = (
        f"{readiness.get('ai_provider', 'AI')} · {prefs.get('preferred_model', 'auto')}"
        if readiness.get("ai_configured")
        else "Autonomous Tools Mode (Add GEMINI_API_KEY in Secrets for AI Synthesis)"
    )

    st.html(
        f"""
        <div class="nova-pilot-hero">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
            <div>
              <div style="font-size:0.78rem;color:#67E8F9;text-transform:uppercase;letter-spacing:0.1em;font-weight:700;">
                NOVA Autonomous Multi-Step Cockpit
              </div>
              <div style="font-size:1.45rem;font-weight:700;color:#E6F1FF;margin-top:2px;">
                NOVA Auto-Pilot Mode
              </div>
              <div style="font-size:0.86rem;color:#94A3B8;margin-top:4px;">
                Give NOVA a high-level mission by voice or text. NOVA plans steps, gathers live clock/weather/news,
                creates tasks, queues sensitive emails in the Approval Centre, synthesises an executive plan, and speaks it aloud.
              </div>
            </div>
            <div>{state_badge}</div>
          </div>
          <div style="margin-top:10px;display:flex;flex-wrap:wrap;gap:8px;">
            <span class="nova-badge">Engine: {ai_engine}</span>
            <span class="nova-badge">Auto-Speak: {"ON" if st.session_state.get("auto_speak") else "OFF"}</span>
            <span class="nova-badge">Safety: Emergency Stop &amp; Approval Centre Enforced</span>
          </div>
        </div>
        """
    )

    # Top controls row
    ctl1, ctl2, ctl3 = st.columns([1.4, 1.4, 2.2])
    with ctl1:
        if pilot_active:
            if st.button("Disengage Auto-Pilot", use_container_width=True):
                st.session_state["autopilot_active"] = False
                st.rerun()
        else:
            if st.button("✦ Engage Auto-Pilot Mode", type="primary", use_container_width=True):
                st.session_state["autopilot_active"] = True
                st.session_state["auto_speak"] = True
                st.session_state["autonomous_mode"] = True
                maybe_speak(
                    client,
                    "NOVA Auto-Pilot mode engaged. Ready for your mission.",
                    prefs,
                )
                st.rerun()
    with ctl2:
        city = st.text_input(
            "Mission Weather City",
            value=st.session_state.get("weather_city", "Bengaluru"),
            label_visibility="collapsed",
            placeholder="City (e.g. Bengaluru)...",
        )
        st.session_state["weather_city"] = city
    with ctl3:
        st.caption(
            "Sensitive external actions (such as sending emails) are never executed silently — "
            "Auto-Pilot queues them in **Automation & Approvals** for your one-click confirmation."
        )

    if is_stopped:
        st.error(
            "Global Emergency Stop is currently active. Click **Resume Operations** in the sidebar "
            "before launching an Auto-Pilot mission."
        )

    # Voice + Text Mission Input
    v_col, f_col = st.columns([1.6, 3.4])
    voice_goal: str | None = None
    with v_col:
        pilot_clip = st.audio_input("Speak an Auto-Pilot Mission")
        if pilot_clip is not None:
            raw_audio = pilot_clip.getvalue()
            clip_hash = hashlib.sha256(raw_audio).hexdigest()
            if clip_hash != st.session_state.get("last_pilot_mic_hash"):
                st.session_state["last_pilot_mic_hash"] = clip_hash
                with st.spinner("Transcribing spoken Auto-Pilot mission..."):
                    try:
                        tr = client.transcribe_audio(
                            raw_audio,
                            filename=pilot_clip.name or "pilot.wav",
                            mime=pilot_clip.type or "audio/wav",
                            language=prefs.get("voice_language", "en-US"),
                        )
                        if tr.get("text", "").strip():
                            voice_goal = tr["text"].strip()
                            st.info(f"Mission heard: **{voice_goal}**")
                        else:
                            st.warning("No speech detected. Please try again.")
                    except NovaClientError as err:
                        st.error(f"Voice transcription failed: {err.message}")

    typed_goal: str | None = None
    with f_col:
        with st.form("autopilot_mission_form", clear_on_submit=True):
            goal_in = st.text_input(
                "Mission Goal",
                placeholder="e.g. Run my daily briefing, remind me to review ISO 27001 tomorrow, and draft an email to team@example.com",
            )
            launch_clicked = st.form_submit_button(
                "✦ Launch Auto-Pilot Mission",
                type="primary",
                use_container_width=True,
                disabled=is_stopped,
            )
            if launch_clicked and goal_in.strip():
                typed_goal = goal_in.strip()

    # One-Click Auto-Pilot Mission Presets
    st.subheader("One-Click Auto-Pilot Missions")
    presets = [
        (
            "Daily Pilot Routine",
            "Run my full daily pilot routine with live weather, top headlines, and pending tasks",
        ),
        (
            "Live Intel Briefing",
            "Give me today's live intelligence briefing with weather and latest AI headlines",
        ),
        (
            "Task & Study Plan",
            "Review my tasks, remind me to review ISO 27001 controls tomorrow, and create an executive study plan",
        ),
        (
            "Brief & Draft Email",
            "Check my daily briefing and draft an email to team@example.com with today's status",
        ),
    ]
    p_cols = st.columns(4)
    for col, (label, preset_goal) in zip(p_cols, presets, strict=True):
        with col:
            if st.button(label, use_container_width=True, disabled=is_stopped):
                st.session_state["autopilot_active"] = True
                st.session_state["pending_autopilot_goal"] = preset_goal
                st.rerun()

    # Execute mission if triggered via voice, form, or preset
    mission_goal = voice_goal or typed_goal or st.session_state.pop("pending_autopilot_goal", None)
    if mission_goal:
        st.session_state["autopilot_active"] = True
        st.markdown(f"### Executing Mission: *{mission_goal}*")
        final_result: dict[str, Any] | None = None
        blocked_msg: str | None = None

        with st.status("NOVA Auto-Pilot Executing Mission...", expanded=True) as status_box:
            try:
                for ev in client.run_autopilot_mission(
                    mission_goal, city=st.session_state.get("weather_city", "Bengaluru")
                ):
                    kind = ev.get("kind")
                    if kind == "blocked":
                        blocked_msg = str(ev.get("message") or "Mission blocked.")
                        st.error(blocked_msg)
                        status_box.update(label="Auto-Pilot Blocked", state="error")
                        break
                    elif kind == "plan":
                        planned = ev.get("steps") or []
                        st.markdown(
                            "**Mission Plan:** "
                            + " → ".join(f"`{i}. {s}`" for i, s in enumerate(planned, 1))
                        )
                    elif kind == "step_done":
                        st_code = ev.get("status", "info")
                        icon = (
                            "✓"
                            if st_code == "success"
                            else ("⏳" if st_code == "queued_approval" else "ℹ")
                        )
                        st.markdown(
                            f"{icon} **Step {ev.get('index')}/{ev.get('total')} — "
                            f"{ev.get('title')}**: {ev.get('detail')}"
                        )
                    elif kind == "complete":
                        final_result = ev
                        status_box.update(
                            label="NOVA Auto-Pilot Mission Complete", state="complete"
                        )
            except NovaClientError as err:
                blocked_msg = err.message
                st.error(err.message)
                status_box.update(label="Auto-Pilot Failed", state="error")

        if final_result and not blocked_msg:
            actions = final_result.get("actions") or []
            render_action_pills(actions)
            summary_md = str(final_result.get("summary_markdown") or "")
            spoken_summary = str(final_result.get("spoken_summary") or "")
            if summary_md:
                st.markdown(summary_md)
            history = list(st.session_state.get("autopilot_history") or [])
            history.insert(
                0,
                {
                    "goal": mission_goal,
                    "summary_markdown": summary_md,
                    "spoken_summary": spoken_summary,
                    "actions": actions,
                },
            )
            st.session_state["autopilot_history"] = history[:8]
            maybe_speak(client, spoken_summary or summary_md[:600], prefs)

    # Play any queued auto-spoken briefing audio immediately
    if st.session_state.get("last_audio_bytes"):
        st.audio(st.session_state["last_audio_bytes"], format="audio/mpeg", autoplay=True)
        st.session_state["last_audio_bytes"] = None

    # Recent Mission History
    history_items = st.session_state.get("autopilot_history") or []
    if history_items:
        st.divider()
        st.subheader(f"Recent Auto-Pilot Mission Log ({len(history_items)})")
        for idx, item in enumerate(history_items):
            with st.expander(f"✦ {item['goal']}", expanded=(idx == 0 and not mission_goal)):
                render_action_pills(item.get("actions") or [])
                st.markdown(item.get("summary_markdown") or "")
                hc1, hc2 = st.columns(2)
                with hc1:
                    if st.button(
                        "Speak Summary",
                        key=f"pilot_speak_{idx}",
                        use_container_width=True,
                    ):
                        maybe_speak(client, item.get("spoken_summary") or "", prefs)
                        if st.session_state.get("last_audio_bytes"):
                            st.audio(
                                st.session_state["last_audio_bytes"],
                                format="audio/mpeg",
                                autoplay=True,
                            )
                            st.session_state["last_audio_bytes"] = None
                with hc2:
                    if st.button(
                        "Re-run Mission",
                        key=f"pilot_rerun_{idx}",
                        use_container_width=True,
                        disabled=is_stopped,
                    ):
                        st.session_state["pending_autopilot_goal"] = item["goal"]
                        st.rerun()


def page_chat_and_voice(
    client: NovaStreamlitClient,
    prefs: dict[str, Any],
) -> None:
    st.markdown("## NOVA AI Chat & Voice Assistant")

    # Top bar: Conversation picker + New Conversation + Native Mic Recorder
    convs = client.list_conversations()
    c_sel, c_new, c_del = st.columns([3, 1, 1])
    conv_options: list[tuple[str | None, str]] = [(None, "+ New Conversation")] + [
        (c["id"], f"{c['title']} ({c['message_count']} msgs)") for c in convs
    ]
    option_ids = [cid for cid, _ in conv_options]
    cur_id = st.session_state.get("active_conv_id")
    cur_idx = option_ids.index(cur_id) if cur_id in option_ids else 0

    with c_sel:
        chosen_idx = st.selectbox(
            "Conversation",
            options=range(len(conv_options)),
            index=cur_idx,
            format_func=lambda i: conv_options[i][1],
            label_visibility="collapsed",
        )
        st.session_state["active_conv_id"] = conv_options[chosen_idx][0]
    with c_new:
        if st.button("New Chat", use_container_width=True):
            st.session_state["active_conv_id"] = None
            st.session_state["last_actions"] = []
            st.rerun()
    with c_del:
        if st.session_state["active_conv_id"] and st.button(
            "Delete Chat", use_container_width=True
        ):
            client.delete_conversation(st.session_state["active_conv_id"])
            st.session_state["active_conv_id"] = None
            st.rerun()

    # Native Streamlit Microphone Voice Input
    mic_col, hint_col = st.columns([2, 3])
    with mic_col:
        audio_clip = st.audio_input("Speak a command to NOVA (Voice Input)")
    with hint_col:
        st.caption(
            f"Active model: `{prefs.get('preferred_model')}` ({prefs.get('ai_provider', 'gemini').title()}) · "
            f"Auto-Speak: **{'ON' if st.session_state['auto_speak'] else 'OFF'}** · "
            f"Autonomous Actions: **{'ON' if st.session_state['autonomous_mode'] else 'OFF'}**"
        )
        if st.session_state.get("last_actions"):
            render_action_pills(st.session_state["last_actions"])

    # Handle newly recorded microphone audio clip once
    voice_prompt: str | None = None
    if audio_clip is not None:
        raw_audio = audio_clip.getvalue()
        clip_hash = hashlib.sha256(raw_audio).hexdigest()
        if clip_hash != st.session_state.get("last_mic_hash"):
            st.session_state["last_mic_hash"] = clip_hash
            with st.spinner("Transcribing spoken audio (zero disk retention)..."):
                try:
                    tr = client.transcribe_audio(
                        raw_audio,
                        filename=audio_clip.name or "voice.wav",
                        mime=audio_clip.type or "audio/wav",
                        language=prefs.get("voice_language", "en-US"),
                    )
                    if tr.get("text", "").strip():
                        voice_prompt = tr["text"].strip()
                        st.info(f"Heard: **{voice_prompt}**")
                    else:
                        st.warning("No intelligible speech detected. Please try again.")
                except NovaClientError as err:
                    st.error(f"Voice transcription failed: {err.message}")

    # Render existing conversation messages
    messages: list[dict[str, Any]] = []
    if st.session_state["active_conv_id"]:
        try:
            detail = client.get_conversation(st.session_state["active_conv_id"])
            messages = detail.get("messages") or []
        except NovaClientError:
            st.session_state["active_conv_id"] = None

    if not messages:
        st.html(
            """
            <div class="nova-card">
              <strong>NOVA Core Ready</strong><br/>
              <span style="color:#94A3B8;font-size:0.86rem;">
                Type a message below or record with your microphone. NOVA streams responses live,
                executes authorised tools automatically, pulls today's live web/weather/clock data,
                and speaks replies aloud via Edge Neural TTS.
              </span>
            </div>
            """
        )

    for idx, msg in enumerate(messages):
        role = msg.get("role", "assistant")
        with st.chat_message("user" if role == "user" else "assistant"):
            st.markdown(msg.get("content", ""))
            if role == "assistant":
                meta_bits = []
                if msg.get("model"):
                    meta_bits.append(f"`{msg['model']}`")
                if msg.get("latency_ms"):
                    meta_bits.append(f"{msg['latency_ms']} ms")
                if meta_bits:
                    st.caption(" · ".join(meta_bits))
                if st.button("Speak", key=f"speak_msg_{msg.get('id', idx)}"):
                    maybe_speak(client, msg.get("content", ""), prefs)
                    if st.session_state.get("last_audio_bytes"):
                        st.audio(
                            st.session_state["last_audio_bytes"],
                            format="audio/mpeg",
                            autoplay=True,
                        )
                        st.session_state["last_audio_bytes"] = None

    # Play any queued auto-spoken audio from previous rerun
    if st.session_state.get("last_audio_bytes"):
        st.audio(st.session_state["last_audio_bytes"], format="audio/mpeg", autoplay=True)
        st.session_state["last_audio_bytes"] = None

    typed_prompt = st.chat_input("Message NOVA Core or issue an autonomous command...")
    prompt_to_run = voice_prompt or st.session_state.pop("pending_prompt", None) or typed_prompt

    if prompt_to_run:
        with st.chat_message("user"):
            st.markdown(prompt_to_run)

        with st.chat_message("assistant"):
            action_box = st.empty()
            status_box = st.empty()
            reply_box = st.empty()
            accumulated = ""
            spoken_reply: str | None = None
            executed_actions: list[dict[str, Any]] = []
            model_used = prefs.get("preferred_model", "")
            had_error = False

            try:
                for ev_name, data in client.stream_chat(
                    message=prompt_to_run,
                    conversation_id=st.session_state.get("active_conv_id"),
                    model=prefs.get("preferred_model"),
                    routing_mode=prefs.get("ai_routing_mode"),
                    autonomous_actions=st.session_state["autonomous_mode"],
                ):
                    if (
                        ev_name == "meta"
                        and data.get("conversation_id")
                        and data["conversation_id"] != "temporary"
                    ):
                        st.session_state["active_conv_id"] = data["conversation_id"]
                    elif ev_name == "action":
                        executed_actions = data.get("actions") or []
                        st.session_state["last_actions"] = executed_actions
                        with action_box.container():
                            render_action_pills(executed_actions)
                    elif ev_name == "status":
                        status_box.info(
                            f"Routing update: {data.get('state')} "
                            f"{data.get('to_model') or data.get('model') or ''} "
                            f"({data.get('reason', '')})"
                        )
                    elif ev_name == "delta":
                        status_box.empty()
                        accumulated += str(data.get("text") or "")
                        if data.get("model"):
                            model_used = str(data["model"])
                        reply_box.markdown(accumulated + "▌")
                    elif ev_name == "done":
                        status_box.empty()
                        if data.get("conversation_id") and data["conversation_id"] != "temporary":
                            st.session_state["active_conv_id"] = data["conversation_id"]
                        if data.get("model_used"):
                            model_used = str(data["model_used"])
                        spoken_reply = data.get("spoken_reply")
                        final_content = (data.get("assistant_message") or {}).get(
                            "content"
                        ) or accumulated
                        reply_box.markdown(final_content)
                        st.caption(f"Model: `{model_used}`")
                        maybe_speak(client, spoken_reply or final_content, prefs)
                    elif ev_name == "error":
                        had_error = True
                        status_box.empty()
                        st.error(
                            f"{data.get('code', 'ERROR')}: {data.get('message', 'Stream failed')}"
                        )
            except NovaClientError as err:
                had_error = True
                st.error(err.message)

            if not had_error:
                st.rerun()


def page_tasks_and_my_day(client: NovaStreamlitClient, prefs: dict[str, Any]) -> None:
    st.markdown("## Tasks, Reminders & My Day")

    with st.form("add_task_form", clear_on_submit=True):
        c1, c2 = st.columns([5, 1])
        with c1:
            nl_task = st.text_input(
                "Add task in natural language",
                label_visibility="collapsed",
                placeholder="e.g. Review ISO 27001 controls tomorrow high priority #security",
            )
        with c2:
            submitted = st.form_submit_button("Add Task", use_container_width=True, type="primary")
        if submitted and nl_task.strip():
            res = client.parse_create_task(nl_task.strip())
            task = res.get("task") or res
            st.success(f"Added task: {task.get('title', nl_task)}")
            maybe_speak(client, f"Task added: {task.get('title', nl_task)}.", prefs)
            st.rerun()

    tasks_res = client.list_tasks()
    tasks = tasks_res.get("items") or []
    reminders_res = client.list_reminders()
    reminders = reminders_res.get("items") or []

    t_col, r_col = st.columns([1.4, 1])
    with t_col:
        st.subheader(f"Tasks ({len(tasks)})")
        if not tasks:
            st.info("No tasks yet. Add one above or tell NOVA in Chat/Voice.")
        for task in tasks:
            c1, c2, c3 = st.columns([0.6, 4.4, 1])
            with c1:
                done = st.checkbox(
                    "Done",
                    value=bool(task.get("completed")),
                    key=f"task_chk_{task['id']}",
                    label_visibility="collapsed",
                )
                if done != bool(task.get("completed")):
                    client.update_task(task["id"], {"completed": done})
                    st.rerun()
            with c2:
                title = f"~~{task['title']}~~" if task.get("completed") else f"**{task['title']}**"
                prio = task.get("priority", "medium").upper()
                due = f" · Due: `{task['due_at'][:10]}`" if task.get("due_at") else ""
                st.markdown(
                    f"{title}  \n<span style='color:#94A3B8;font-size:0.78rem;'>{prio} · #{task.get('category', 'general')}{due}</span>",
                    unsafe_allow_html=True,
                )
            with c3:
                if st.button("Delete", key=f"del_task_{task['id']}"):
                    client.delete_task(task["id"])
                    st.rerun()

    with r_col:
        st.subheader(f"Reminders ({len(reminders)})")
        if not reminders:
            st.info("No upcoming reminders.")
        for rem in reminders:
            rc1, rc2 = st.columns([4, 1])
            with rc1:
                st.markdown(
                    f"**{rem['title']}**  \n<span style='color:#94A3B8;font-size:0.78rem;'>{rem['remind_at']} ({rem['timezone']})</span>",
                    unsafe_allow_html=True,
                )
            with rc2:
                if st.button("✕", key=f"del_rem_{rem['id']}"):
                    client.delete_reminder(rem["id"])
                    st.rerun()


def page_memory_and_docs(client: NovaStreamlitClient) -> None:
    st.markdown("## NOVA Memory & Documents (RAG)")
    tab_mem, tab_docs = st.tabs(["Long-Term Semantic Memory", "Documents & RAG Search"])

    with tab_mem:
        c_q, c_add = st.columns([1.2, 1.3])
        with c_q:
            q = st.text_input(
                "Search memories semantically", placeholder="Search saved memories..."
            )
        with c_add:
            with st.form("add_mem_form", clear_on_submit=True):
                mc1, mc2, mc3 = st.columns([3, 1.4, 1])
                with mc1:
                    new_mem = st.text_input(
                        "New memory",
                        label_visibility="collapsed",
                        placeholder="Add a fact or preference...",
                    )
                with mc2:
                    cat = st.selectbox(
                        "Category",
                        [
                            "preference",
                            "personal_fact",
                            "project",
                            "learning_goal",
                            "routine",
                            "decision",
                        ],
                        label_visibility="collapsed",
                    )
                with mc3:
                    add_btn = st.form_submit_button(
                        "Save", use_container_width=True, type="primary"
                    )
                if add_btn and new_mem.strip():
                    try:
                        client.create_memory(new_mem.strip(), category=cat)
                        st.success("Memory saved.")
                        st.rerun()
                    except NovaClientError as err:
                        st.error(err.message)

        mems = client.list_memories(q).get("items") or []
        if not mems:
            st.info("No memories match your query yet.")
        for m in mems:
            mc1, mc2 = st.columns([5, 1])
            with mc1:
                st.markdown(
                    f"<div class='nova-card' style='padding:0.65rem 0.9rem;'>"
                    f"<span class='nova-badge'>{m['category']}</span> "
                    f"<span>{m['content']}</span></div>",
                    unsafe_allow_html=True,
                )
            with mc2:
                if st.button("Delete", key=f"del_mem_{m['id']}"):
                    client.delete_memory(m["id"])
                    st.rerun()

    with tab_docs:
        up_file = st.file_uploader(
            "Upload document for local RAG indexing (PDF, DOCX, XLSX, CSV, TXT, MD)",
            type=["pdf", "docx", "xlsx", "csv", "txt", "md"],
        )
        consent = st.checkbox(
            "Allow indexed passages from this file to be sent to external cloud AI", value=False
        )
        if up_file is not None and st.button("Index Document", type="primary"):
            try:
                res = client.upload_document(
                    up_file.name,
                    up_file.getvalue(),
                    up_file.type or "application/octet-stream",
                    consent,
                )
                st.success(f"Indexed `{res['filename']}` ({res['chunk_count']} chunks).")
                st.rerun()
            except NovaClientError as err:
                st.error(err.message)

        doc_q = st.text_input(
            "Query your indexed documents", placeholder="Ask a question about uploaded files..."
        )
        if doc_q.strip():
            res = client.query_documents(doc_q.strip())
            matches = res.get("matches") or []
            if matches:
                for ch in matches:
                    st.markdown(
                        f"<div class='nova-card'><strong>{ch['filename']}</strong> ({ch.get('section_ref', '')})<br/>"
                        f"<span style='color:#94A3B8;font-size:0.86rem;'>{ch['content']}</span></div>",
                        unsafe_allow_html=True,
                    )
            else:
                st.info("No matching document passages found.")

        docs = client.list_documents().get("items") or []
        if docs:
            st.subheader(f"Indexed Documents ({len(docs)})")
            for d in docs:
                dc1, dc2 = st.columns([5, 1])
                with dc1:
                    st.markdown(
                        f"**{d['filename']}** · `{d['chunk_count']} chunks` · `{d['size_bytes']} bytes`"
                    )
                with dc2:
                    if st.button("Delete", key=f"del_doc_{d['id']}"):
                        client.delete_document(d["id"])
                        st.rerun()


def page_system_monitor(client: NovaStreamlitClient, prefs: dict[str, Any]) -> None:
    st.markdown("## Windows System Monitor & App Launcher")
    if st.button("Refresh Hardware Telemetry"):
        st.rerun()

    status = client.get_system_status()
    if not status.get("connected") or not status.get("telemetry"):
        st.warning("Windows Desktop Companion is offline on http://127.0.0.1:8765.")
        return

    tel = status["telemetry"]
    cpu = tel.get("cpu") or {}
    mem = tel.get("memory") or {}
    disks = tel.get("disks") or []
    bat = tel.get("battery") or {}
    os_info = tel.get("os") or {}

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "CPU", f"{cpu.get('percent', 0)}%", f"{os_info.get('cpu_cores_logical', '?')} logical cores"
    )
    c2.metric(
        "RAM", f"{mem.get('percent', 0)}%", f"{mem.get('used_gb', 0)} / {mem.get('total_gb', 0)} GB"
    )
    c3.metric(
        "Primary Disk",
        f"{disks[0]['percent']}%" if disks else "N/A",
        f"{disks[0]['free_gb']} GB free" if disks else None,
    )
    c4.metric(
        "Battery",
        f"{bat.get('percent')}%" if bat.get("percent") is not None else "Desktop / N/A",
        "Plugged in"
        if bat.get("power_plugged")
        else ("On battery" if bat.get("percent") is not None else None),
    )

    st.subheader("Allowlisted Windows App Launcher")
    apps = status.get("allowlisted_apps") or []
    if apps:
        cols = st.columns(min(4, len(apps)))
        for idx, app_item in enumerate(apps):
            with cols[idx % len(cols)]:
                if st.button(
                    f"Open {app_item['label']}",
                    key=f"launch_{app_item['id']}",
                    use_container_width=True,
                ):
                    try:
                        res = client.launch_app(app_item["id"])
                        st.success(f"Launched {res.get('label', app_item['label'])}.")
                        maybe_speak(
                            client, f"Launching {res.get('label', app_item['label'])}.", prefs
                        )
                    except NovaClientError as err:
                        st.error(err.message)

    col_p, col_d = st.columns([1.3, 1])
    with col_p:
        st.subheader("Top Running Processes")
        procs = tel.get("top_processes") or []
        if procs:
            st.dataframe(procs, use_container_width=True, hide_index=True)
    with col_d:
        st.subheader("Safe Diagnostics")
        if st.button("Run Hardware Diagnostics", type="primary"):
            diag = client.run_system_diagnostics()
            for f in diag.get("findings") or []:
                st.info(
                    f"**[{f['severity'].upper()}] {f['category']}**: {f['summary']} — {f['recommendation']}"
                )


def page_automation_and_approvals(client: NovaStreamlitClient, prefs: dict[str, Any]) -> None:
    st.markdown("## Automation Studio & Human Approval Centre")

    tab_app, tab_wf = st.tabs(["Approval Centre", "Autonomous Workflows"])

    with tab_app:
        approvals = client.list_approvals()
        items = approvals.get("items") or []
        st.caption(f"Pending approvals: **{approvals.get('pending_count', 0)}**")
        if not items:
            st.info(
                "No approval requests yet. Sensitive external actions (emails, deletions) appear here."
            )
        for ap in items:
            st.html(
                f"""
                <div class="nova-card">
                  <span class="nova-badge {"nova-badge-warn" if ap["status"] == "pending" else "nova-badge-ok"}">
                    {ap["status"].upper()}
                  </span>
                  <strong>{ap["action"]}</strong> → <code>{ap["target"]}</code>
                  <div style="font-size:0.82rem;color:#94A3B8;margin-top:4px;">{ap["expected_impact"]}</div>
                </div>
                """
            )
            if ap["status"] == "pending":
                ac1, ac2 = st.columns(2)
                with ac1:
                    if st.button(
                        "Approve",
                        key=f"approve_{ap['id']}",
                        type="primary",
                        use_container_width=True,
                    ):
                        client.decide_approval(ap["id"], "approved", ap["args_hash"])
                        st.rerun()
                with ac2:
                    if st.button("Reject", key=f"reject_{ap['id']}", use_container_width=True):
                        client.decide_approval(ap["id"], "rejected", ap["args_hash"])
                        st.rerun()

    with tab_wf:
        with st.form("nl_workflow_form", clear_on_submit=True):
            wc1, wc2 = st.columns([4, 1])
            with wc1:
                desc = st.text_input(
                    "Describe an automation in plain English",
                    label_visibility="collapsed",
                    placeholder="Every weekday at 8am prepare my morning briefing and list priority tasks",
                )
            with wc2:
                create_wf = st.form_submit_button(
                    "Create Workflow", use_container_width=True, type="primary"
                )
            if create_wf and desc.strip():
                try:
                    created = client.create_workflow_nl(
                        desc.strip(), timezone=prefs.get("timezone", "UTC")
                    )
                    st.success(f"Created workflow: {created['name']}")
                    st.rerun()
                except NovaClientError as err:
                    st.error(err.message)

        wfs = client.list_workflows().get("items") or []
        if not wfs:
            st.info(
                "No workflows configured yet. Click 'Activate Daily Routines' on Command Centre or create one above."
            )
        for wf in wfs:
            wc1, wc2 = st.columns([4.5, 1])
            with wc1:
                st.markdown(
                    f"**{wf['name']}** (`{wf['trigger_type']}` · `{wf['schedule_value'] or 'manual'}` · status `{wf['status']}`)  \n"
                    f"<span style='color:#94A3B8;font-size:0.8rem;'>{wf['description']}</span>",
                    unsafe_allow_html=True,
                )
            with wc2:
                if st.button("Run Now", key=f"run_wf_{wf['id']}", use_container_width=True):
                    try:
                        run_res = client.run_workflow(wf["id"])
                        st.success(f"Run status: {run_res.get('status')}")
                    except NovaClientError as err:
                        st.error(err.message)


def page_settings_and_diagnostics(
    client: NovaStreamlitClient,
    prefs: dict[str, Any],
    models_data: dict[str, Any],
) -> None:
    st.markdown("## AI Settings, Diagnostics & Audit Logs")

    col_test, col_diag = st.columns([1, 2])
    with col_test:
        if st.button("Test AI Connection (Live Probe)", type="primary", use_container_width=True):
            with st.spinner(f"Testing live generation on {prefs.get('preferred_model')}..."):
                res = client.test_ai_connection(model=prefs.get("preferred_model"))
                if res.get("ok"):
                    st.success(res.get("message"))
                else:
                    st.error(res.get("message"))

    diag = client.get_diagnostics()
    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Configured Provider", diag.get("configured_provider", "Unknown"))
    d2.metric("Selected Model", diag.get("selected_model", "Unknown"))
    d3.metric(
        "Last Latency",
        f"{diag['response_latency_ms']} ms" if diag.get("response_latency_ms") else "—",
    )
    d4.metric("Est. Last Cost", f"${diag.get('estimated_last_cost_usd', 0.0):.6f}")

    st.subheader("Preferences")
    voice_cfg = client.get_voice_config()
    voices = voice_cfg.get("voices") or []
    voice_ids = [v["id"] for v in voices] or ["en-US-AriaNeural"]
    models = models_data.get("models") or []
    model_ids = [m["id"] for m in models] or [prefs.get("preferred_model", "gemma3:4b")]

    with st.form("settings_form"):
        s1, s2 = st.columns(2)
        with s1:
            name = st.text_input("Preferred Name", value=prefs.get("preferred_name", "Operator"))
            tz = st.text_input("Timezone", value=prefs.get("timezone", "Asia/Kolkata"))
            tone = st.selectbox(
                "Tone",
                ["balanced", "formal", "casual"],
                index=["balanced", "formal", "casual"].index(prefs.get("tone", "balanced")),
            )
            length = st.selectbox(
                "Response Length",
                ["concise", "balanced", "detailed"],
                index=["concise", "balanced", "detailed"].index(
                    prefs.get("response_length", "concise")
                ),
            )
        with s2:
            provider = st.selectbox(
                "Active AI Provider",
                ["ollama", "gemini"],
                index=0 if prefs.get("ai_provider") == "ollama" else 1,
            )
            cur_m = prefs.get("preferred_model", model_ids[0])
            model_sel = st.selectbox(
                "Preferred Model",
                model_ids,
                index=model_ids.index(cur_m) if cur_m in model_ids else 0,
            )
            cur_v = prefs.get("voice_id", voice_ids[0])
            voice_sel = st.selectbox(
                "Neural Voice (Edge TTS)",
                voice_ids,
                index=voice_ids.index(cur_v) if cur_v in voice_ids else 0,
            )
            speed = st.slider("Speaking Speed", 0.6, 1.8, float(prefs.get("voice_speed", 1.0)), 0.1)

        if st.form_submit_button("Save Preferences", type="primary"):
            updated = {
                **prefs,
                "preferred_name": name.strip() or "Operator",
                "timezone": tz.strip() or "UTC",
                "tone": tone,
                "response_length": length,
                "ai_provider": provider,
                "ai_routing_mode": "local" if provider == "ollama" else "auto",
                "preferred_model": model_sel,
                "voice_id": voice_sel,
                "voice_speed": speed,
            }
            client.save_preferences(updated)
            st.success("Preferences saved.")
            st.rerun()

    st.subheader("Recent Audit Activity")
    act = client.get_activity(25).get("items") or []
    if act:
        st.dataframe(
            [
                {
                    "Time": a["timestamp"][:19].replace("T", " "),
                    "Action": a["action"],
                    "Status": a["status"],
                    "Detail": a["detail"],
                }
                for a in act
            ],
            use_container_width=True,
            hide_index=True,
        )


def main() -> None:
    init_state()
    if not check_optional_access_gate():
        return
    client = get_client()

    readiness: dict[str, Any] | None = None
    prefs: dict[str, Any] | None = None
    models_data: dict[str, Any] | None = None
    emergency: dict[str, Any] | None = None

    try:
        readiness = client.get_readiness()
        prefs = client.get_preferences()
        models_data = client.get_models()
        emergency = client.get_emergency_stop()
    except NovaClientError:
        # Seamless automatic fallback to Standalone Cloud Mode if local backend goes away
        st.session_state["runtime_mode"] = "cloud_standalone"
        client = StandaloneCloudClient(st.session_state, api_key=_read_secret("GEMINI_API_KEY"))
        readiness = client.get_readiness()
        prefs = client.get_preferences()
        models_data = client.get_models()
        emergency = client.get_emergency_stop()

    page = render_sidebar(client, readiness, prefs, models_data, emergency)

    if getattr(client, "is_cloud_standalone", False) and not readiness.get("ai_configured"):
        st.warning(
            "**Cloud Standalone Mode — API Key Needed**: Open Streamlit Cloud **Settings → Secrets** "
            'and add `GEMINI_API_KEY = "your-key"` to enable live Gemini chat. '
            "Clock, weather, live news, tasks, RAG documents, and Edge TTS already work!"
        )

    if st.session_state.get("autopilot_active") and page != "Auto-Pilot":
        st.html(
            """
            <div class="nova-pilot-banner">
              <div>
                <strong style="color:#86EFAC;">✦ NOVA Auto-Pilot Mode Engaged</strong>
                <span style="color:#94A3B8;font-size:0.84rem;margin-left:8px;">
                  Auto-Speak &amp; Autonomous Tool Execution are active. Open Auto-Pilot in the sidebar for multi-step missions.
                </span>
              </div>
              <span class="nova-badge nova-badge-ok">PILOT LIVE</span>
            </div>
            """
        )

    if page == "Command Centre":
        page_command_centre(client, readiness, prefs)
    elif page == "Auto-Pilot":
        page_autopilot(client, readiness, prefs, emergency)
    elif page == "AI Chat & Voice":
        page_chat_and_voice(client, prefs)
    elif page == "Tasks & My Day":
        page_tasks_and_my_day(client, prefs)
    elif page == "Memory & Docs RAG":
        page_memory_and_docs(client)
    elif page == "System Monitor":
        page_system_monitor(client, prefs)
    elif page == "Automation & Approvals":
        page_automation_and_approvals(client, prefs)
    elif page == "Settings & Diagnostics":
        page_settings_and_diagnostics(client, prefs, models_data)


if __name__ == "__main__":
    main()
