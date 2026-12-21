"""Loopback HTTP & SSE client connecting NOVA Streamlit UI to NOVA FastAPI V2.0 backend."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from typing import Any

import httpx

DEFAULT_API_BASE = os.environ.get("NOVA_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


class NovaClientError(Exception):
    """Structured error raised when NOVA FastAPI backend returns an error or is offline."""

    def __init__(self, message: str, code: str = "API_ERROR", status: int = 500) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


class NovaStreamlitClient:
    """Thin synchronous client for Streamlit reruns against NOVA FastAPI `/api/v1`."""

    def __init__(self, base_url: str = DEFAULT_API_BASE) -> None:
        self.base_url = base_url.rstrip("/")

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        timeout: float = 30.0,
    ) -> Any:
        url = f"{self.base_url}{path}"
        try:
            with httpx.Client(timeout=timeout, trust_env=False) as client:
                resp = client.request(
                    method,
                    url,
                    json=json_body,
                    params=params,
                    files=files,
                    data=data,
                    headers={"Accept": "application/json"},
                )
        except httpx.HTTPError as exc:
            raise NovaClientError(
                f"Cannot reach NOVA backend at {self.base_url}. Ensure FastAPI is running.",
                code="BACKEND_OFFLINE",
                status=0,
            ) from exc

        if resp.status_code >= 400:
            code = f"HTTP_{resp.status_code}"
            msg = f"Request failed ({resp.status_code})"
            try:
                body = resp.json()
                err = body.get("error") or body.get("detail") or {}
                if isinstance(err, dict):
                    code = str(err.get("code") or code)
                    msg = str(err.get("message") or msg)
                elif isinstance(err, str):
                    msg = err
            except Exception:
                pass
            raise NovaClientError(msg, code=code, status=resp.status_code)

        return resp.json()

    # --- Core & Readiness ---

    def get_health(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/health", timeout=5.0)

    def get_readiness(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/system/readiness", timeout=8.0)

    def get_present_data(
        self, *, include_news: bool = True, city: str | None = None
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"include_news": str(include_news).lower()}
        if city and city.strip():
            params["city"] = city.strip()
        return self._request("GET", "/api/v1/system/present-data", params=params, timeout=22.0)

    def get_models(self, *, refresh: bool = False) -> dict[str, Any]:
        return self._request(
            "GET",
            "/api/v1/models",
            params={"refresh": "true"} if refresh else None,
            timeout=12.0,
        )

    def get_preferences(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/preferences", timeout=8.0)

    def save_preferences(self, prefs: dict[str, Any]) -> dict[str, Any]:
        return self._request("PUT", "/api/v1/preferences", json_body=prefs, timeout=10.0)

    def get_diagnostics(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/ai/diagnostics", timeout=10.0)

    def test_ai_connection(
        self, *, model: str | None = None, allow_fallback: bool = False
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/ai/test-connection",
            json_body={"model": model, "allow_fallback": allow_fallback},
            timeout=95.0,
        )

    def get_voice_config(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/voice/config", timeout=8.0)

    # --- Conversations & Streaming Chat ---

    def list_conversations(self, query: str | None = None) -> list[dict[str, Any]]:
        params = {"q": query.strip()} if query and query.strip() else None
        return self._request("GET", "/api/v1/conversations", params=params, timeout=8.0)

    def get_conversation(self, conv_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/conversations/{conv_id}", timeout=8.0)

    def delete_conversation(self, conv_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/api/v1/conversations/{conv_id}", timeout=8.0)

    def stream_chat(
        self,
        *,
        message: str,
        conversation_id: str | None = None,
        model: str | None = None,
        routing_mode: str | None = None,
        temporary: bool = False,
        autonomous_actions: bool = True,
    ) -> Iterator[tuple[str, dict[str, Any]]]:
        """Yield `(event_name, parsed_payload)` tuples from `/api/v1/chat/stream` SSE."""
        payload = {
            "conversation_id": conversation_id,
            "message": message,
            "model": model,
            "routing_mode": routing_mode,
            "temporary": temporary,
            "autonomous_actions": autonomous_actions,
        }
        try:
            with (
                httpx.Client(timeout=180.0, trust_env=False) as client,
                client.stream(
                    "POST",
                    f"{self.base_url}/api/v1/chat/stream",
                    json=payload,
                    headers={"Accept": "text/event-stream"},
                ) as resp,
            ):
                if resp.status_code >= 400:
                    raise NovaClientError(
                        f"Streaming request failed ({resp.status_code})",
                        code=f"HTTP_{resp.status_code}",
                        status=resp.status_code,
                    )
                event_name = "message"
                data_lines: list[str] = []
                for line in resp.iter_lines():
                    if line == "":
                        if data_lines:
                            raw = "\n".join(data_lines)
                            try:
                                parsed = json.loads(raw)
                            except json.JSONDecodeError:
                                parsed = {"raw": raw}
                            yield event_name, parsed
                        event_name = "message"
                        data_lines = []
                    elif line.startswith("event:"):
                        event_name = line[6:].strip()
                    elif line.startswith("data:"):
                        data_lines.append(line[5:].strip())
        except httpx.HTTPError as exc:
            raise NovaClientError(
                f"Streaming connection failed ({type(exc).__name__}).",
                code="STREAM_INTERRUPTED",
                status=0,
            ) from exc

    # --- Autonomous Actions & Voice ---

    def execute_autonomous(self, command: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/autonomous/execute",
            json_body={"command": command, "allow_compound": True},
            timeout=25.0,
        )

    def activate_routines(self) -> dict[str, Any]:
        return self._request("POST", "/api/v1/autonomous/activate-routines", timeout=10.0)

    def speak_text(
        self,
        text: str,
        *,
        voice_id: str | None = None,
        language: str | None = None,
        rate: float | None = None,
    ) -> bytes:
        try:
            with httpx.Client(timeout=25.0, trust_env=False) as client:
                resp = client.post(
                    f"{self.base_url}/api/v1/voice/speak",
                    json={
                        "text": text[:3000],
                        "voice_id": voice_id,
                        "language": language,
                        "rate": rate,
                    },
                )
        except httpx.HTTPError as exc:
            raise NovaClientError("Voice TTS endpoint unreachable.", code="TTS_OFFLINE") from exc
        if resp.status_code >= 400:
            raise NovaClientError(f"TTS synthesis failed ({resp.status_code})", code="TTS_ERROR")
        return resp.content

    def transcribe_audio(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "voice.wav",
        mime: str = "audio/wav",
        language: str = "en-US",
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/voice/transcribe",
            files={"audio": (filename, audio_bytes, mime)},
            data={"language": language},
            timeout=35.0,
        )

    # --- Tasks & Reminders ---

    def list_tasks(self, status: str | None = None) -> dict[str, Any]:
        params = {"status": status} if status else None
        return self._request("GET", "/api/v1/tasks", params=params, timeout=8.0)

    def parse_create_task(self, text: str) -> dict[str, Any]:
        return self._request("POST", "/api/v1/tasks/parse", json_body={"text": text}, timeout=8.0)

    def update_task(self, task_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/api/v1/tasks/{task_id}", json_body=patch, timeout=8.0)

    def delete_task(self, task_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/api/v1/tasks/{task_id}", timeout=8.0)

    def list_reminders(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/reminders", timeout=8.0)

    def delete_reminder(self, reminder_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/api/v1/reminders/{reminder_id}", timeout=8.0)

    # --- Memory & Documents RAG ---

    def list_memories(self, query: str | None = None) -> dict[str, Any]:
        params = {"q": query.strip()} if query and query.strip() else None
        return self._request("GET", "/api/v1/memory", params=params, timeout=10.0)

    def create_memory(self, content: str, category: str = "personal_fact") -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/memory",
            json_body={"content": content, "category": category, "source": "streamlit_dashboard"},
            timeout=15.0,
        )

    def delete_memory(self, memory_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/api/v1/memory/{memory_id}", timeout=8.0)

    def list_documents(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/documents", timeout=8.0)

    def upload_document(
        self, filename: str, raw_bytes: bytes, mime: str, external_ai_consented: bool = False
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/documents/upload",
            files={"file": (filename, raw_bytes, mime or "application/octet-stream")},
            data={"external_ai_consented": str(external_ai_consented).lower()},
            timeout=25.0,
        )

    def query_documents(self, question: str) -> dict[str, Any]:
        return self._request(
            "POST", "/api/v1/documents/query", json_body={"question": question}, timeout=12.0
        )

    def delete_document(self, doc_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/api/v1/documents/{doc_id}", timeout=8.0)

    # --- Desktop Companion / System Monitor ---

    def get_system_status(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/system/status", timeout=8.0)

    def launch_app(self, app_id: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/system/apps/launch",
            json_body={"app_id": app_id, "dry_run": False},
            timeout=10.0,
        )

    def run_system_diagnostics(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/system/diagnostics", timeout=10.0)

    # --- Automation, Approvals & Emergency Stop ---

    def list_workflows(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/workflows", timeout=8.0)

    def create_workflow_nl(self, description: str, timezone: str = "UTC") -> dict[str, Any]:
        proposal = self._request(
            "POST",
            "/api/v1/workflows/from-nl",
            json_body={"description": description, "timezone": timezone},
            timeout=10.0,
        )
        return self._request(
            "POST",
            "/api/v1/workflows",
            json_body={
                "name": proposal["name"],
                "description": proposal["description"],
                "trigger_type": proposal["trigger_type"],
                "schedule_value": proposal["schedule_value"],
                "prompt_template": proposal["prompt_template"],
                "assigned_agents": proposal["assigned_agents"],
                "approved_tools": proposal["approved_tools"],
                "required_permissions": proposal["required_permissions"],
                "approval_required": proposal["approval_required"],
                "quiet_hours_start": proposal["quiet_hours_start"],
                "quiet_hours_end": proposal["quiet_hours_end"],
                "timezone": timezone,
            },
            timeout=10.0,
        )

    def run_workflow(self, workflow_id: str) -> dict[str, Any]:
        return self._request("POST", f"/api/v1/workflows/{workflow_id}/run", timeout=20.0)

    def list_approvals(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/approvals", timeout=8.0)

    def decide_approval(
        self, approval_id: str, decision: str, expected_args_hash: str
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/approvals/decision",
            json_body={
                "approval_id": approval_id,
                "decision": decision,
                "expected_args_hash": expected_args_hash,
            },
            timeout=12.0,
        )

    def get_emergency_stop(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/emergency-stop", timeout=5.0)

    def trigger_emergency_stop(self, reason: str = "Streamlit Emergency Stop") -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/emergency-stop",
            json_body={"action": "activate", "reason": reason},
            timeout=8.0,
        )

    def resume_emergency_stop(self) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/emergency-stop",
            json_body={"action": "resume", "reason": "Manually resumed in Streamlit"},
            timeout=8.0,
        )

    def get_activity(self, limit: int = 40) -> dict[str, Any]:
        return self._request("GET", "/api/v1/activity", params={"limit": limit}, timeout=8.0)

    def run_autopilot_mission(
        self, goal: str, *, city: str = "Bengaluru"
    ) -> Iterator[dict[str, Any]]:
        """Run a multi-step Auto-Pilot mission against the local FastAPI backend."""
        stop_state = self.get_emergency_stop()
        if stop_state.get("active"):
            yield {
                "kind": "blocked",
                "message": "Global Emergency Stop is active. Resume operations before starting Auto-Pilot.",
            }
            return

        cleaned = goal.strip()
        low = cleaned.lower()
        steps: list[tuple[str, str]] = [
            ("present", f"Gather live present data, telemetry & weather ({city})"),
        ]
        if any(
            k in low
            for k in ("open ", "launch ", "remind me", "add task", "send email", "stop all")
        ):
            steps.append(("autonomous", "Execute authorised autonomous tool command"))
        steps.append(("ai_synthesis", "Synthesise executive Auto-Pilot plan via active AI model"))

        total = len(steps)
        yield {"kind": "plan", "goal": cleaned, "steps": [t for _, t in steps]}

        context_lines: list[str] = []
        actions_done: list[dict[str, Any]] = []
        spoken_parts: list[str] = []

        for idx, (step_key, title) in enumerate(steps, 1):
            yield {"kind": "step_start", "index": idx, "total": total, "title": title}
            if step_key == "present":
                present = self.get_present_data(include_news=True, city=city or None)
                snap = present.get("snapshot") or {}
                clock = snap.get("clock") or {}
                tel = snap.get("telemetry") or {}
                wx = present.get("weather")
                news = present.get("headlines") or []
                context_lines.append(f"**Clock:** {clock.get('human_summary', '')}")
                context_lines.append(
                    f"**Tasks:** {snap.get('pending_tasks_count', 0)} pending · "
                    f"**Approvals:** {snap.get('pending_approvals_count', 0)}"
                )
                if tel and tel.get("cpu_percent") is not None:
                    context_lines.append(
                        f"**Live PC:** CPU {tel['cpu_percent']}% · RAM {tel['memory_percent']}% · "
                        f"Battery {tel.get('battery_percent', 'N/A')}%"
                    )
                if wx:
                    context_lines.append(
                        f"**Weather ({wx['location']}):** {wx['temperature_c']}°C, {wx['condition']}"
                    )
                if news:
                    context_lines.append(
                        "**Top Headlines:**\n" + "\n".join(f"- {n['title']}" for n in news[:3])
                    )
                actions_done.append(
                    {
                        "tool": "present_data",
                        "label": f"Live Data ({clock.get('date_short', 'now')})",
                        "status": "success",
                    }
                )
                yield {
                    "kind": "step_done",
                    "index": idx,
                    "total": total,
                    "title": title,
                    "status": "success",
                    "detail": f"{clock.get('human_summary', 'Synced')} · {len(news)} headlines",
                }
            elif step_key == "autonomous":
                res = self.execute_autonomous(cleaned)
                if res.get("handled"):
                    actions_done.extend(res.get("actions") or [])
                    if res.get("spoken_reply"):
                        spoken_parts.append(res["spoken_reply"])
                        context_lines.append(f"**Action Result:** {res['spoken_reply']}")
                    yield {
                        "kind": "step_done",
                        "index": idx,
                        "total": total,
                        "title": title,
                        "status": "success",
                        "detail": res.get("spoken_reply") or "Executed.",
                    }
                else:
                    yield {
                        "kind": "step_done",
                        "index": idx,
                        "total": total,
                        "title": title,
                        "status": "info",
                        "detail": "Delegated to AI synthesis.",
                    }
            elif step_key == "ai_synthesis":
                prefs = self.get_preferences()
                ai_prompt = (
                    f"Auto-Pilot Mission Goal: {cleaned}\n\n"
                    f"Live Context:\n" + "\n".join(context_lines) + "\n\n"
                    "Provide a concise executive Auto-Pilot summary and top 3 recommended next steps."
                )
                chunks: list[str] = []
                used_model = prefs.get("preferred_model", "")
                for ev_name, ev_data in self.stream_chat(
                    message=ai_prompt,
                    model=prefs.get("preferred_model"),
                    routing_mode=prefs.get("ai_routing_mode"),
                    temporary=True,
                    autonomous_actions=False,
                ):
                    if ev_name == "delta":
                        chunks.append(str(ev_data.get("text") or ""))
                    elif ev_name == "done" and ev_data.get("model_used"):
                        used_model = str(ev_data["model_used"])
                summary = "".join(chunks).strip()
                if summary:
                    context_lines.append("\n### NOVA Executive Plan\n" + summary)
                    spoken_parts = [summary[:700]]
                    actions_done.append(
                        {
                            "tool": "ai_synthesis",
                            "label": f"Plan via {used_model}",
                            "status": "success",
                        }
                    )
                    yield {
                        "kind": "step_done",
                        "index": idx,
                        "total": total,
                        "title": title,
                        "status": "success",
                        "detail": f"Synthesised via {used_model}",
                    }
                else:
                    yield {
                        "kind": "step_done",
                        "index": idx,
                        "total": total,
                        "title": title,
                        "status": "info",
                        "detail": "AI synthesis skipped.",
                    }

        yield {
            "kind": "complete",
            "summary_markdown": "\n\n".join(context_lines),
            "spoken_summary": " ".join(spoken_parts) or "Auto-Pilot mission completed.",
            "actions": actions_done,
        }
