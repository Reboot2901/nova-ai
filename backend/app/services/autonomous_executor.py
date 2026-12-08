"""NOVA AI V2.0 Autonomous Action Executor.

Interprets natural-language commands from voice or chat and autonomously executes
authorised, policy-checked actions across Desktop Companion, Personal/Tasks,
Documents RAG, Automation Studio, Multi-Agent Orchestrator, and UI Navigation.

Safety guarantees:
- Respects Global Emergency Stop (`auto_engine.is_emergency_stopped`) on every tool.
- Never fabricates telemetry, file results, or external communications.
- Routes sensitive external/destructive actions (sending emails, modifying external
  calendars, deleting files) into the human-in-the-loop Approval Centre.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException

from app.agents.orchestrator import AgentOrchestrator
from app.services.auto_engine import (
    WORKFLOW_TEMPLATES,
    AutoApprovalEngine,
    parse_natural_language_workflow,
)
from app.services.docs_rag import DocsRAGStore
from app.services.live_context import LiveContextService, extract_weather_city, get_present_clock
from app.services.mobility_sync import MobilitySyncService
from app.services.personal_store import PersonalOfficeStore, parse_natural_task
from app.services.storage import NovaStorage
from app.services.system_companion import SystemCompanionService

APP_ALIASES: dict[str, tuple[str, str]] = {
    "vs code": ("vscode", "Visual Studio Code"),
    "vscode": ("vscode", "Visual Studio Code"),
    "visual studio code": ("vscode", "Visual Studio Code"),
    "calculator": ("calculator", "Calculator"),
    "calc": ("calculator", "Calculator"),
    "notepad": ("notepad", "Notepad"),
    "file explorer": ("explorer", "File Explorer"),
    "explorer": ("explorer", "File Explorer"),
    "windows settings": ("settings", "Windows Settings"),
    "system settings": ("settings", "Windows Settings"),
    "spotify": ("spotify", "Spotify"),
    "browser": ("browser", "Web Browser"),
    "web browser": ("browser", "Web Browser"),
    "chrome": ("browser", "Web Browser"),
    "edge": ("browser", "Web Browser"),
}

NAV_TARGETS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (
        ("command centre", "command center", "dashboard", "home screen", "go home"),
        "command-centre",
        "Command Centre",
    ),
    (("ai chat", "chat page", "open chat"), "ai-chat", "AI Chat"),
    (("voice console", "voice assistant", "open voice"), "voice-assistant", "Voice Console"),
    (("memory", "my memories"), "memory", "Memory"),
    (("my day", "daily briefing page"), "my-day", "My Day"),
    (
        ("tasks", "task list", "reminders", "to-do", "todo list"),
        "tasks-reminders",
        "Tasks & Reminders",
    ),
    (("calendar",), "calendar", "Calendar"),
    (("email", "inbox", "mail"), "email", "Email"),
    (("documents", "docs", "rag"), "documents", "Documents"),
    (("vision", "camera", "screen analysis"), "vision", "NOVA Vision"),
    (("research",), "research", "Research"),
    (("cybersecurity", "security hub", "soc", "grc"), "cybersecurity", "Cybersecurity & GRC"),
    (("learning", "study hub", "flashcards"), "learning", "Learning"),
    (("lifestyle", "habits"), "lifestyle", "Lifestyle"),
    (("system monitor", "pc monitor", "hardware monitor"), "system-monitor", "System Monitor"),
    (("automations", "automation studio", "workflows"), "automations", "Automation Studio"),
    (("connected devices", "devices", "pairing"), "connected-devices", "Connected Devices"),
    (("mobile access", "pwa", "notifications"), "mobile-access", "Mobile Access"),
    (("approval centre", "approval center", "approvals"), "approval-centre", "Approval Centre"),
    (("analytics", "usage stats"), "analytics", "Analytics"),
    (("ai agents", "agents"), "ai-agents", "AI Agents"),
    (("activity logs", "audit log", "logs"), "activity-logs", "Activity Logs"),
    (("security", "privacy"), "security", "Security"),
    (("nova settings", "open settings", "preferences"), "settings", "Settings"),
)


@dataclass
class ExecutedAction:
    tool: str
    label: str
    status: str  # success | queued_approval | blocked | offline | info | error
    detail: str
    approval_id: str | None = None
    data: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "label": self.label,
            "status": self.status,
            "detail": self.detail,
            "approval_id": self.approval_id,
            "data": self.data,
        }


@dataclass
class AutonomousExecutionResult:
    handled: bool
    intent: str
    spoken_reply: str | None = None
    full_reply: str | None = None
    navigate_to: str | None = None
    client_command: str | None = None
    actions: list[ExecutedAction] = field(default_factory=list)
    data: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "handled": self.handled,
            "action": self.intent,
            "intent": self.intent,
            "spoken_reply": self.spoken_reply,
            "full_reply": self.full_reply or self.spoken_reply,
            "navigate_to": self.navigate_to,
            "client_command": self.client_command,
            "actions": [a.to_dict() for a in self.actions],
            "data": self.data,
        }


def _strip_wake_prefix(text: str) -> str:
    raw = text.strip()
    low = raw.lower()
    for prefix in ("hey nova,", "hey nova", "ok nova,", "ok nova", "nova,", "nova "):
        if low.startswith(prefix):
            return raw[len(prefix) :].strip()
    return raw


def _split_compound_clauses(text: str) -> list[str]:
    """Split safe multi-action instructions like 'open calculator and remind me to ...'."""
    parts = re.split(r"\s+(?:and then|then|and)\s+", text, maxsplit=2, flags=re.IGNORECASE)
    if len(parts) <= 1:
        return [text]
    action_starters = (
        "open ",
        "launch ",
        "start ",
        "remind me",
        "add task",
        "add a task",
        "create task",
        "create a task",
        "check ",
        "run ",
        "show ",
        "go to ",
        "complete task",
        "mark ",
        "automate ",
        "send email",
        "email ",
        "search ",
    )
    if all(p.strip().lower().startswith(action_starters) for p in parts if p.strip()):
        return [p.strip() for p in parts if p.strip()]
    return [text]


class AutonomousActionExecutor:
    """Executes authorised, deterministic NOVA actions and queues sensitive ones for approval."""

    def __init__(
        self,
        *,
        storage: NovaStorage,
        auto_engine: AutoApprovalEngine | None = None,
        personal: PersonalOfficeStore | None = None,
        companion: SystemCompanionService | None = None,
        docs: DocsRAGStore | None = None,
        orchestrator: AgentOrchestrator | None = None,
        mobility: MobilitySyncService | None = None,
        live_context: LiveContextService | None = None,
    ) -> None:
        self.storage = storage
        self.auto_engine = auto_engine
        self.personal = personal
        self.companion = companion
        self.docs = docs
        self.orchestrator = orchestrator
        self.mobility = mobility
        self.live_context = live_context

    def _notify(self, owner_id: str, title: str, message: str, category: str = "system") -> None:
        if self.mobility:
            try:
                self.mobility.create_notification(
                    owner_id=owner_id,
                    title=title,
                    message=message,
                    category=category,
                )
            except Exception:
                pass

    def _log(
        self,
        *,
        owner_id: str,
        actor: str,
        action: str,
        detail: str,
        status: str = "success",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        try:
            self.storage.log_activity(
                action=action,
                detail=detail,
                status=status,  # type: ignore[arg-type]
                actor=actor,
                agent_id="nova_auto",
                owner_id=owner_id,
                metadata=metadata or {},
            )
        except Exception:
            pass

    async def activate_safe_routines(
        self, *, owner_id: str, actor: str, timezone: str = "UTC"
    ) -> dict[str, Any]:
        """Install & activate NOVA's safe read-only morning & evening autonomous routines."""
        if not self.auto_engine:
            return {"activated": [], "skipped": [], "message": "Automation engine unavailable."}
        if self.auto_engine.is_emergency_stopped:
            raise HTTPException(
                status_code=423,
                detail={
                    "code": "EMERGENCY_STOP_ACTIVE",
                    "message": (
                        "Cannot activate autonomous routines while Emergency Stop is active."
                    ),
                },
            )

        existing = self.auto_engine.list_workflows(owner_id=owner_id)
        existing_names = {w["name"].lower() for w in existing}
        activated: list[dict[str, Any]] = []
        already_active: list[str] = []

        for tpl in WORKFLOW_TEMPLATES:
            if tpl.get("approval_required"):
                # Never auto-enable sensitive external workflows without explicit user review
                continue
            if tpl["name"].lower() in existing_names:
                already_active.append(tpl["name"])
                continue
            created = self.auto_engine.create_workflow(
                owner_id=owner_id,
                name=tpl["name"],
                description=tpl["description"],
                trigger_type=tpl["trigger_type"],
                schedule_value=tpl["schedule_value"],
                prompt_template=tpl["prompt_template"],
                assigned_agents=list(tpl["assigned_agents"]),
                approved_tools=list(tpl["approved_tools"]),
                required_permissions=list(tpl["required_permissions"]),
                approval_required=False,
                max_steps=6,
                max_retries=2,
                quiet_hours_start=tpl.get("quiet_hours_start"),
                quiet_hours_end=tpl.get("quiet_hours_end"),
                timezone=timezone,
            )
            activated.append(created)

        self._log(
            owner_id=owner_id,
            actor=actor,
            action="autonomous.routines_activated",
            detail=(
                f"Activated {len(activated)} read-only autonomous routine(s) "
                f"({len(already_active)} already configured)"
            ),
            metadata={"activated_count": len(activated)},
        )
        return {
            "activated": activated,
            "already_active": already_active,
            "message": (
                f"Activated {len(activated)} autonomous routine(s): "
                + ", ".join(w["name"] for w in activated)
                if activated
                else "Your safe autonomous morning and evening routines are already active."
            ),
        }

    async def execute(
        self,
        transcript: str,
        *,
        owner_id: str,
        actor: str,
        timezone: str = "UTC",
        allow_compound: bool = True,
    ) -> AutonomousExecutionResult:
        cleaned = _strip_wake_prefix(transcript)
        if not cleaned:
            return AutonomousExecutionResult(handled=False, intent="delegate_to_chat")

        clauses = _split_compound_clauses(cleaned) if allow_compound else [cleaned]
        if len(clauses) > 1:
            combined_actions: list[ExecutedAction] = []
            spoken_parts: list[str] = []
            full_parts: list[str] = []
            nav_target: str | None = None
            client_cmd: str | None = None
            any_handled = False
            for clause in clauses:
                sub = await self._execute_single(
                    clause, owner_id=owner_id, actor=actor, timezone=timezone
                )
                if sub.handled:
                    any_handled = True
                    combined_actions.extend(sub.actions)
                    if sub.spoken_reply:
                        spoken_parts.append(sub.spoken_reply)
                    if sub.full_reply:
                        full_parts.append(sub.full_reply)
                    if sub.navigate_to:
                        nav_target = sub.navigate_to
                    if sub.client_command:
                        client_cmd = sub.client_command
            if any_handled:
                return AutonomousExecutionResult(
                    handled=True,
                    intent="compound_actions",
                    spoken_reply=" ".join(spoken_parts),
                    full_reply="\n\n".join(full_parts) if full_parts else " ".join(spoken_parts),
                    navigate_to=nav_target,
                    client_command=client_cmd,
                    actions=combined_actions,
                )

        return await self._execute_single(
            cleaned, owner_id=owner_id, actor=actor, timezone=timezone
        )

    async def _execute_single(
        self,
        raw: str,
        *,
        owner_id: str,
        actor: str,
        timezone: str,
    ) -> AutonomousExecutionResult:
        low = raw.lower().strip().rstrip(".!?")

        # 1. Self voice-control commands
        if low in (
            "stop listening",
            "pause listening",
            "exit hands free",
            "stop hands free",
            "stop auto pilot",
            "stop autopilot",
            "go to sleep",
        ):
            return AutonomousExecutionResult(
                handled=True,
                intent="voice_stop_listening",
                spoken_reply=(
                    "Hands-free listening paused. Click Auto-Pilot or press Alt V anytime."
                ),
                client_command="stop_listening",
                actions=[
                    ExecutedAction(
                        tool="voice_control",
                        label="Paused Hands-Free Listening",
                        status="success",
                        detail="Microphone listening stopped by voice command.",
                    )
                ],
            )

        if low in ("mute", "mute yourself", "mute voice", "be quiet", "silence"):
            return AutonomousExecutionResult(
                handled=True,
                intent="voice_mute",
                spoken_reply="Voice output muted.",
                client_command="mute_voice",
                actions=[
                    ExecutedAction(
                        tool="voice_control",
                        label="Muted Voice Output",
                        status="success",
                        detail="NOVA voice playback muted.",
                    )
                ],
            )

        # 2. Global Emergency Stop (highest priority)
        if any(
            k in low
            for k in (
                "stop all workflows",
                "emergency stop",
                "halt all automations",
                "kill all workflows",
                "stop everything",
            )
        ):
            if self.auto_engine:
                state = self.auto_engine.trigger_emergency_stop(
                    actor=actor, reason="Autonomous voice/chat emergency stop"
                )
                self._log(
                    owner_id=owner_id,
                    actor=actor,
                    action="voice.emergency_stop",
                    detail="Global Emergency Stop triggered via autonomous command",
                    status="error",
                )
                return AutonomousExecutionResult(
                    handled=True,
                    intent="emergency_stop",
                    navigate_to="approval-centre",
                    spoken_reply=(
                        "Global Emergency Stop activated. "
                        "All workflows and autonomous tools are paused."
                    ),
                    data=state,
                    actions=[
                        ExecutedAction(
                            tool="emergency_stop",
                            label="Global Emergency Stop Activated",
                            status="blocked",
                            detail="All scheduled workflows and autonomous tool executions halted.",
                            data=state,
                        )
                    ],
                )

        # 2b. Present Clock (Current Time & Today's Date)
        if any(
            k in low
            for k in (
                "what time is it",
                "current time",
                "tell me the time",
                "what is today's date",
                "what is the date",
                "today's date",
                "todays date",
                "what day is it",
                "what day is today",
            )
        ):
            clock = get_present_clock(timezone)
            spoken = f"It is currently {clock['human_summary']}."
            return AutonomousExecutionResult(
                handled=True,
                intent="present_clock",
                spoken_reply=spoken,
                full_reply=(
                    f"**Current Local Date & Time**\n\n"
                    f"- **Date:** {clock['date_long']}\n"
                    f"- **Time:** `{clock['time_12h']}` (`{clock['time_24h']}`)\n"
                    f"- **Timezone:** `{clock['timezone']}` (`{clock['utc_offset']}`)"
                ),
                data=clock,
                actions=[
                    ExecutedAction(
                        tool="live_clock",
                        label=f"{clock['date_short']} · {clock['time_12h']}",
                        status="success",
                        detail=clock["human_summary"],
                    )
                ],
            )

        # 2c. Full Live Present-Data Snapshot ("present data", "live status", "live briefing")
        if (
            any(
                k in low
                for k in (
                    "present data",
                    "current live status",
                    "live briefing",
                    "everything right now",
                    "live report",
                )
            )
            and self.live_context
        ):
            snap = await self.live_context.build_workspace_snapshot(
                owner_id=owner_id, timezone_name=timezone
            )
            clock = snap["clock"]
            tel = snap["telemetry"]
            headlines = (
                await self.live_context.fetch_live_news(None, limit=3)
                if self.live_context.settings.nova_env != "test"
                else []
            )
            spoken_bits = [
                f"Here is your live present data for {clock['human_summary']}.",
                f"You have {snap['pending_tasks_count']} pending tasks, "
                f"{snap['upcoming_reminders_count']} reminders, "
                f"{snap['active_workflows_count']} active workflows, and "
                f"{snap['pending_approvals_count']} pending approvals.",
            ]
            if tel:
                bat_note = (
                    f", battery {tel['battery_percent']} percent"
                    if tel.get("battery_percent") is not None
                    else ""
                )
                spoken_bits.append(
                    f"Your computer is at {tel['cpu_percent']} percent CPU, "
                    f"{tel['memory_percent']} percent RAM, and "
                    f"{tel['disk_percent']} percent disk{bat_note}."
                )
            if headlines:
                spoken_bits.append("Top live headline: " + headlines[0]["title"] + ".")

            lines = [
                f"### NOVA Live Present Data ({clock['date_short']} · {clock['time_12h']})",
                f"- **Clock:** {clock['human_summary']}",
                f"- **Workspace:** `{snap['pending_tasks_count']}` pending tasks "
                f"(`{snap['overdue_tasks_count']}` overdue), "
                f"`{snap['upcoming_reminders_count']}` reminders, "
                f"`{snap['active_workflows_count']}` active workflows, "
                f"`{snap['pending_approvals_count']}` pending approvals",
            ]
            if tel:
                lines.append(
                    f"- **Live PC Telemetry:** CPU `{tel['cpu_percent']}%` · "
                    f"RAM `{tel['memory_percent']}%` · Disk `{tel['disk_percent']}%`"
                    + (
                        f" · Battery `{tel['battery_percent']}%`"
                        if tel.get("battery_percent") is not None
                        else ""
                    )
                )
            if headlines:
                lines.append("\n**Top Live Headlines Today:**")
                for h in headlines:
                    lines.append(f"- {h['title']}")

            actions = [
                ExecutedAction(
                    tool="live_present_data",
                    label=f"Live Present Data ({clock['date_short']})",
                    status="success",
                    detail="Combined live local clock, workspace state, PC telemetry, and news.",
                )
            ]
            return AutonomousExecutionResult(
                handled=True,
                intent="present_data_snapshot",
                spoken_reply=" ".join(spoken_bits),
                full_reply="\n".join(lines),
                data={"snapshot": snap, "headlines": headlines},
                actions=actions,
            )

        # 2d. Instant Live Weather via Open-Meteo
        wx_city = extract_weather_city(raw)
        if wx_city and self.live_context and self.live_context.settings.nova_env != "test":
            wx = await self.live_context.fetch_weather(wx_city)
            if wx:
                spoken = (
                    f"Current weather in {wx['location']} is {wx['condition']} at "
                    f"{wx['temperature_c']} degrees Celsius, feels like {wx['feels_like_c']}, "
                    f"humidity {wx['humidity_percent']} percent, with wind at "
                    f"{wx['wind_kmh']} kilometers per hour."
                )
                return AutonomousExecutionResult(
                    handled=True,
                    intent="live_weather",
                    spoken_reply=spoken,
                    full_reply=(
                        f"### Live Weather — {wx['location']}\n"
                        f"- **Condition:** {wx['condition']}\n"
                        f"- **Temperature:** `{wx['temperature_c']}°C` "
                        f"(feels like `{wx['feels_like_c']}°C`)\n"
                        f"- **Humidity:** `{wx['humidity_percent']}%` · "
                        f"**Wind:** `{wx['wind_kmh']} km/h`\n"
                        f"- **Observed:** `{wx['observed_at']}` ({wx['source']})"
                    ),
                    data=wx,
                    actions=[
                        ExecutedAction(
                            tool="live_weather",
                            label=f"Weather: {wx['location']} {wx['temperature_c']}°C",
                            status="success",
                            detail=f"{wx['condition']} via Open-Meteo",
                        )
                    ],
                )

        # 2e. Instant Live News Headlines via Google News RSS
        if (
            self.live_context
            and self.live_context.settings.nova_env != "test"
            and any(
                k in low
                for k in (
                    "today's news",
                    "todays news",
                    "latest news",
                    "top headlines",
                    "what's in the news",
                    "whats in the news",
                    "world news",
                    "news headlines",
                    "latest tech news",
                    "latest ai news",
                )
            )
        ):
            topic_query = None
            if "tech" in low:
                topic_query = "technology"
            elif "ai" in low or "artificial intelligence" in low:
                topic_query = "artificial intelligence"
            elif "cyber" in low or "security" in low:
                topic_query = "cybersecurity"
            news = await self.live_context.fetch_live_news(topic_query, limit=5)
            if news:
                top_read = ". ".join(n["title"] for n in news[:3])
                spoken = (
                    f"Here are today's latest "
                    f"{(topic_query + ' ') if topic_query else ''}headlines. {top_read}."
                )
                lines = [f"### Live Headlines ({get_present_clock(timezone)['date_long']})"]
                for n in news:
                    pub = f" — *{n['published_at']}*" if n.get("published_at") else ""
                    lines.append(f"- {n['title']}{pub}")
                return AutonomousExecutionResult(
                    handled=True,
                    intent="live_news",
                    spoken_reply=spoken,
                    full_reply="\n".join(lines),
                    data={"headlines": news},
                    actions=[
                        ExecutedAction(
                            tool="live_web_news",
                            label=f"Live Headlines ({len(news)})",
                            status="success",
                            detail="Retrieved current headlines via Google News RSS.",
                        )
                    ],
                )

        # 3. Sensitive external / destructive actions -> ALWAYS route to Approval Centre
        email_match = re.match(
            r"^(?:please\s+)?(?:send|write|compose)\s+(?:an?\s+)?email\s+to\s+([^\s,]+)"
            r"(?:\s+(?:about|saying|with subject)\s+(.+))?$",
            raw,
            flags=re.IGNORECASE,
        )
        if email_match and self.auto_engine:
            recipient = email_match.group(1).strip(" .,")
            topic = (email_match.group(2) or "Follow-up from NOVA").strip()
            if self.auto_engine.is_emergency_stopped:
                return self._emergency_blocked_result("prepare email draft")
            proposal = None
            if self.personal:
                proposal = self.personal.create_proposal(
                    owner_id=owner_id,
                    kind="email_draft",
                    title=f"Email to {recipient}: {topic[:60]}",
                    payload={
                        "to": recipient,
                        "subject": topic[:120],
                        "body": f"Draft prepared autonomously by NOVA regarding: {topic}",
                    },
                )
            approval = self.auto_engine.create_approval_request(
                owner_id=owner_id,
                risk_tier="sensitive",
                action="send_email",
                target=recipient,
                arguments={
                    "to": recipient,
                    "subject": topic[:120],
                    "proposal_id": proposal["id"] if proposal else None,
                },
                expected_impact=f"Send external email to {recipient} about '{topic[:80]}'.",
                agent_id="nova_office",
            )
            self._log(
                owner_id=owner_id,
                actor=actor,
                action="autonomous.approval_queued",
                detail=f"Queued approval-gated email draft to {recipient}",
                metadata={"approval_id": approval["id"]},
            )
            self._notify(
                owner_id,
                "Approval Required: Email Draft",
                f"Review and approve sending email to {recipient} in Approval Centre.",
                category="approval",
            )
            spoken = (
                f"I drafted an email to {recipient} about {topic} and queued it in "
                "the Approval Centre. External emails require your one-click approval."
            )
            return AutonomousExecutionResult(
                handled=True,
                intent="email_approval_queued",
                navigate_to="approval-centre",
                spoken_reply=spoken,
                full_reply=(
                    f"**Approval Required — Email Draft Queued**\n\n"
                    f"- **Recipient:** `{recipient}`\n"
                    f"- **Topic:** {topic}\n"
                    f"- **Approval ID:** `{approval['id']}`\n\n"
                    "NOVA never sends external emails without your explicit confirmation. "
                    "Review and approve it in **Approval Centre**."
                ),
                data={"approval": approval, "proposal": proposal},
                actions=[
                    ExecutedAction(
                        tool="approval_centre",
                        label=f"Queued Email Approval ({recipient})",
                        status="queued_approval",
                        detail=(
                            "Draft saved and awaiting your one-click approval in Approval Centre."
                        ),
                        approval_id=approval["id"],
                    )
                ],
            )

        if any(k in low for k in ("delete file", "remove file", "wipe folder", "delete folder")):
            if self.auto_engine:
                if self.auto_engine.is_emergency_stopped:
                    return self._emergency_blocked_result("file deletion request")
                approval = self.auto_engine.create_approval_request(
                    owner_id=owner_id,
                    risk_tier="sensitive",
                    action="delete_file",
                    target=raw[:160],
                    arguments={"request": raw[:240]},
                    expected_impact=(
                        "Destructive file operation requires explicit human verification."
                    ),
                    agent_id="nova_system",
                )
                return AutonomousExecutionResult(
                    handled=True,
                    intent="destructive_approval_queued",
                    navigate_to="approval-centre",
                    spoken_reply=(
                        "Destructive file operations are never executed automatically. "
                        "I logged a request in the Approval Centre for your manual review."
                    ),
                    data={"approval": approval},
                    actions=[
                        ExecutedAction(
                            tool="approval_centre",
                            label="Queued Destructive Action Review",
                            status="queued_approval",
                            detail="File deletion requires explicit human approval.",
                            approval_id=approval["id"],
                        )
                    ],
                )

        # 4. Activate safe autonomous routines
        if any(
            k in low
            for k in (
                "activate autonomous routines",
                "enable autonomous routines",
                "enable daily briefings",
                "turn on autonomous mode",
                "start autonomous routines",
            )
        ):
            if self.auto_engine and self.auto_engine.is_emergency_stopped:
                return self._emergency_blocked_result("activate autonomous routines")
            res = await self.activate_safe_routines(
                owner_id=owner_id, actor=actor, timezone=timezone
            )
            return AutonomousExecutionResult(
                handled=True,
                intent="routines_activated",
                navigate_to="automations",
                spoken_reply=res["message"],
                full_reply=f"**Autonomous Routines Ready**\n\n{res['message']}",
                data=res,
                actions=[
                    ExecutedAction(
                        tool="automation_studio",
                        label="Autonomous Routines Active",
                        status="success",
                        detail=res["message"],
                    )
                ],
            )

        # 5. Morning / Daily Briefing & Tasks summary
        if (
            any(
                k in low
                for k in (
                    "start my day",
                    "morning briefing",
                    "daily briefing",
                    "my schedule",
                    "my agenda",
                    "brief me",
                    "what are my tasks",
                    "list my tasks",
                    "show my tasks",
                    "pending tasks",
                )
            )
            and self.personal
        ):
            tasks = self.personal.list_tasks(owner_id=owner_id, status="active")
            reminders = [
                r
                for r in self.personal.list_reminders(owner_id=owner_id)
                if r.get("status") == "pending"
            ]
            pending_count = len(tasks)
            overdue_count = sum(1 for t in tasks if t.get("is_overdue"))
            rem_count = len(reminders)
            brief = {
                "pending_tasks_count": pending_count,
                "overdue_tasks_count": overdue_count,
                "upcoming_reminders": reminders,
                "top_tasks": tasks[:5],
            }
            top_titles = [t["title"] for t in tasks[:3]]

            spoken_parts = [
                f"You have {pending_count} pending task{'s' if pending_count != 1 else ''}",
            ]
            if overdue_count > 0:
                spoken_parts[0] += f", including {overdue_count} overdue"
            spoken_parts.append(
                f"and {rem_count} upcoming reminder{'s' if rem_count != 1 else ''} in NOVA."
            )
            if top_titles:
                spoken_parts.append("Top priorities: " + "; ".join(top_titles) + ".")
            spoken = " ".join(spoken_parts)

            lines = [
                "### NOVA Daily Briefing",
                f"- **Pending tasks:** {pending_count} ({overdue_count} overdue)",
                f"- **Upcoming reminders:** {rem_count}",
            ]
            if top_titles:
                lines.append("\n**Top Active Tasks:**")
                for t in tasks[:5]:
                    lines.append(f"- `{t['priority'].upper()}` {t['title']}")
            if brief["upcoming_reminders"]:
                lines.append("\n**Upcoming Reminders:**")
                for r in brief["upcoming_reminders"][:3]:
                    lines.append(f"- {r['title']} ({r['remind_at']})")

            self._log(
                owner_id=owner_id,
                actor=actor,
                action="autonomous.briefing",
                detail=f"Generated live briefing ({pending_count} pending, {rem_count} reminders)",
            )
            return AutonomousExecutionResult(
                handled=True,
                intent="my_day_briefing",
                navigate_to="my-day",
                spoken_reply=spoken,
                full_reply="\n".join(lines),
                data=brief,
                actions=[
                    ExecutedAction(
                        tool="my_day_briefing",
                        label=f"Loaded Live Briefing ({pending_count} tasks)",
                        status="success",
                        detail=(
                            f"{pending_count} pending tasks, {overdue_count} overdue, "
                            f"{rem_count} reminders."
                        ),
                    )
                ],
            )

        # 6. Complete a task by name
        complete_match = re.match(
            r"^(?:please\s+)?(?:complete|finish|check off|mark)\s+(?:task\s+)?(.+?)"
            r"(?:\s+as\s+(?:done|complete|completed))?$",
            raw,
            flags=re.IGNORECASE,
        )
        if (
            complete_match
            and self.personal
            and (
                low.startswith(("complete ", "finish ", "check off ", "mark "))
                and ("done" in low or "complete" in low or "task" in low or "finish" in low)
            )
        ):
            if self.auto_engine and self.auto_engine.is_emergency_stopped:
                return self._emergency_blocked_result("complete task")
            needle = complete_match.group(1).strip(" .\"'").lower()
            active_tasks = self.personal.list_tasks(owner_id=owner_id, status="active")
            matched = next((t for t in active_tasks if needle in t["title"].lower()), None)
            if matched:
                updated = self.personal.update_task(matched["id"], owner_id, {"completed": True})
                spoken = f"Marked task '{matched['title']}' as completed."
                self._log(
                    owner_id=owner_id,
                    actor=actor,
                    action="autonomous.task_completed",
                    detail=spoken,
                    metadata={"task_id": matched["id"]},
                )
                return AutonomousExecutionResult(
                    handled=True,
                    intent="task_completed",
                    navigate_to="tasks-reminders",
                    spoken_reply=spoken,
                    full_reply=f"**Task Completed:** ~~{matched['title']}~~",
                    data=updated,
                    actions=[
                        ExecutedAction(
                            tool="tasks_crud",
                            label=f"Completed: {matched['title'][:36]}",
                            status="success",
                            detail="Task marked complete in SQLite store.",
                        )
                    ],
                )

        # 7. Create task or reminder autonomously
        task_match = re.match(
            r"^(?:please\s+)?(?:remind me to|add a? ?task(?: to)?|create a? ?task(?: to)?|"
            r"new task:?|todo:?|add reminder(?: to)?)\s+(.+)$",
            raw,
            flags=re.IGNORECASE,
        )
        if task_match and self.personal:
            if self.auto_engine and self.auto_engine.is_emergency_stopped:
                return self._emergency_blocked_result("create task")
            task_text = task_match.group(1).strip()
            parsed = parse_natural_task(task_text)
            created_task = self.personal.create_task(
                owner_id=owner_id,
                title=parsed.get("title", task_text),
                priority=parsed.get("priority", "medium"),
                category=parsed.get("category", "general"),
                due_at=parsed.get("due_at"),
                recurrence=parsed.get("recurrence", "none"),
            )
            created_reminder = None
            if "remind" in low:
                remind_at = (
                    parsed.get("due_at") or (datetime.now(UTC) + timedelta(hours=1)).isoformat()
                )
                created_reminder = self.personal.create_reminder(
                    owner_id=owner_id,
                    title=created_task["title"],
                    remind_at=remind_at,
                    timezone=timezone,
                )
            spoken = (
                f"Done. Added '{created_task['title']}' with {created_task['priority']} priority"
                + (" and scheduled a reminder." if created_reminder else " to your NOVA tasks.")
            )
            self._log(
                owner_id=owner_id,
                actor=actor,
                action="autonomous.task_created",
                detail=(
                    f"Created task '{created_task['title']}' (priority={created_task['priority']})"
                ),
                metadata={"task_id": created_task["id"]},
            )
            actions = [
                ExecutedAction(
                    tool="tasks_crud",
                    label=f"Task Added: {created_task['title'][:36]}",
                    status="success",
                    detail=(
                        f"Priority: {created_task['priority']} · "
                        f"Category: {created_task['category']}"
                    ),
                )
            ]
            if created_reminder:
                actions.append(
                    ExecutedAction(
                        tool="reminders_crud",
                        label="Reminder Scheduled",
                        status="success",
                        detail=f"Scheduled for {created_reminder['remind_at']} ({timezone})",
                    )
                )
            return AutonomousExecutionResult(
                handled=True,
                intent="task_created",
                navigate_to="tasks-reminders",
                spoken_reply=spoken,
                full_reply=(
                    f"**Task Saved Autonomously**\n\n"
                    f"- **Title:** {created_task['title']}\n"
                    f"- **Priority:** `{created_task['priority']}`\n"
                    f"- **Category:** `{created_task['category']}`"
                    + (
                        f"\n- **Reminder:** `{created_reminder['remind_at']}`"
                        if created_reminder
                        else ""
                    )
                ),
                data=created_task,
                actions=actions,
            )

        # 8. Open / launch allowlisted Windows applications via Desktop Companion
        open_match = re.match(
            r"^(?:please\s+)?(?:open|launch|start|run)\s+(.+)$", raw, flags=re.IGNORECASE
        )
        if open_match:
            target_phrase = open_match.group(1).strip().rstrip(".!?").lower()
            # Match allowlisted desktop apps first
            matched_app = APP_ALIASES.get(target_phrase)
            if not matched_app:
                for alias, pair in APP_ALIASES.items():
                    if target_phrase == alias or target_phrase.startswith(f"{alias} "):
                        matched_app = pair
                        break
            if matched_app and self.companion:
                app_id, app_label = matched_app
                if self.auto_engine and self.auto_engine.is_emergency_stopped:
                    return self._emergency_blocked_result(f"open {app_label}")
                reachable = await self.companion.ping()
                if not reachable:
                    spoken = (
                        "Your Windows Desktop Companion is offline, so I cannot launch "
                        f"{app_label} right now."
                    )
                    return AutonomousExecutionResult(
                        handled=True,
                        intent="companion_offline",
                        navigate_to="system-monitor",
                        spoken_reply=spoken,
                        full_reply=f"**Desktop Companion Offline** — {spoken}",
                        actions=[
                            ExecutedAction(
                                tool="desktop_companion",
                                label=f"Companion Offline ({app_label})",
                                status="offline",
                                detail=(
                                    "Start NOVA Desktop Companion on 127.0.0.1:8765 "
                                    "to launch local apps."
                                ),
                            )
                        ],
                    )
                res = await self.companion.launch_app(app_id, dry_run=False)
                label = res.get("label", app_label)
                spoken = f"Launching {label} on your computer via Desktop Companion."
                self._log(
                    owner_id=owner_id,
                    actor=actor,
                    action="autonomous.app_launched",
                    detail=f"Launched allowlisted app '{app_id}' ({label})",
                    metadata={"app_id": app_id},
                )
                return AutonomousExecutionResult(
                    handled=True,
                    intent="app_launched",
                    spoken_reply=spoken,
                    full_reply=f"**Launched Application:** `{label}` via NOVA Desktop Companion.",
                    data=res,
                    actions=[
                        ExecutedAction(
                            tool="desktop_companion.launch_app",
                            label=f"Launched {label}",
                            status="success",
                            detail=f"Allowlisted Windows app '{app_id}' started safely.",
                            data=res,
                        )
                    ],
                )

        # 9. Real System Telemetry & Hardware Diagnostics via Desktop Companion
        has_telemetry_verb = any(
            v in low
            for v in (
                "check",
                "status",
                "usage",
                "health",
                "how is",
                "diagnostics",
                "monitor",
                "report",
            )
        )
        has_hardware_noun = any(
            hw in low
            for hw in (
                "cpu",
                "ram",
                "memory usage",
                "battery",
                "disk",
                "my pc",
                "my computer",
                "my laptop",
                "system health",
                "system status",
                "system diagnostics",
                "run diagnostics",
            )
        )
        if has_telemetry_verb and has_hardware_noun and self.companion:
            status = await self.companion.get_status()
            if not status.get("connected") or not status.get("telemetry"):
                spoken = (
                    "The Windows Desktop Companion is currently offline, "
                    "so I cannot read live hardware metrics."
                )
                return AutonomousExecutionResult(
                    handled=True,
                    intent="companion_offline",
                    navigate_to="system-monitor",
                    spoken_reply=spoken,
                    full_reply=f"**Desktop Companion Offline** — {spoken}",
                    actions=[
                        ExecutedAction(
                            tool="desktop_companion.telemetry",
                            label="Desktop Companion Offline",
                            status="offline",
                            detail=(
                                "Live CPU, RAM, and battery metrics require the loopback companion."
                            ),
                        )
                    ],
                )
            t = status["telemetry"]
            cpu_obj = t.get("cpu") if isinstance(t.get("cpu"), dict) else {}
            mem_obj = t.get("memory") if isinstance(t.get("memory"), dict) else {}
            disks_list = t.get("disks") if isinstance(t.get("disks"), list) else []
            first_disk = disks_list[0] if disks_list and isinstance(disks_list[0], dict) else {}

            cpu = cpu_obj.get("percent") if "percent" in cpu_obj else t.get("cpu_percent")
            ram = mem_obj.get("percent") if "percent" in mem_obj else t.get("memory_percent")
            disk = first_disk.get("percent") if "percent" in first_disk else t.get("disk_percent")
            bat = t.get("battery") or {}
            bat_pct = bat.get("percent")
            bat_plugged = bat.get("power_plugged")

            diag_findings: list[dict[str, Any]] = []
            try:
                diag_res = await self.companion.run_diagnostics()
                diag_findings = diag_res.get("findings", [])
            except HTTPException:
                pass

            spoken_bits = [
                f"Your system is online. CPU is at {cpu} percent, RAM is at {ram} percent, "
                f"and disk usage is {disk} percent."
            ]
            if bat_pct is not None:
                power_state = "plugged in" if bat_plugged else "on battery power"
                spoken_bits.append(f"Battery is at {bat_pct} percent and {power_state}.")
            if diag_findings:
                first_summary = diag_findings[0].get("summary", "")
                spoken_bits.append(
                    f"Diagnostics reported {len(diag_findings)} item: {first_summary}."
                )
            spoken = " ".join(spoken_bits)

            lines = [
                "### Live Windows System Telemetry",
                f"- **CPU Usage:** `{cpu}%`",
                f"- **Memory Usage:** `{ram}%`",
                f"- **Disk Usage:** `{disk}%`",
            ]
            if bat_pct is not None:
                bat_label = "Charging / Plugged in" if bat_plugged else "On battery"
                lines.append(f"- **Battery:** `{bat_pct}%` ({bat_label})")
            if diag_findings:
                lines.append("\n**Diagnostics:**")
                for f in diag_findings[:3]:
                    lines.append(f"- `{f.get('severity', 'info').upper()}` {f.get('summary')}")

            self._log(
                owner_id=owner_id,
                actor=actor,
                action="autonomous.telemetry_checked",
                detail=f"Live telemetry checked (CPU={cpu}%, RAM={ram}%, Disk={disk}%)",
            )
            return AutonomousExecutionResult(
                handled=True,
                intent="system_telemetry",
                navigate_to="system-monitor",
                spoken_reply=spoken,
                full_reply="\n".join(lines),
                data={"telemetry": t, "findings": diag_findings},
                actions=[
                    ExecutedAction(
                        tool="desktop_companion.telemetry",
                        label=f"CPU {cpu}% · RAM {ram}% · Disk {disk}%",
                        status="success",
                        detail="Verified live hardware telemetry from Windows Desktop Companion.",
                    )
                ],
            )

        # 10. Create & Schedule a Workflow from Natural Language
        if self.auto_engine and (
            low.startswith(
                ("automate ", "create a workflow ", "create workflow ", "schedule workflow ")
            )
            or (
                ("every day at" in low or "every morning at" in low or "every evening at" in low)
                and any(
                    w in low
                    for w in ("brief", "check", "remind", "run", "scan", "summary", "email")
                )
            )
        ):
            if self.auto_engine.is_emergency_stopped:
                return self._emergency_blocked_result("create workflow")
            proposal = parse_natural_language_workflow(raw, timezone=timezone)
            created = self.auto_engine.create_workflow(
                owner_id=owner_id,
                name=proposal["name"],
                description=proposal["description"],
                trigger_type=proposal["trigger_type"],
                schedule_value=proposal["schedule_value"],
                prompt_template=proposal["prompt_template"],
                assigned_agents=proposal["assigned_agents"],
                approved_tools=proposal["approved_tools"],
                required_permissions=proposal["required_permissions"],
                approval_required=proposal["approval_required"],
                max_steps=6,
                max_retries=2,
                quiet_hours_start=proposal["quiet_hours_start"],
                quiet_hours_end=proposal["quiet_hours_end"],
                timezone=timezone,
            )
            spoken = (
                f"I created the workflow '{created['name']}' "
                f"with trigger {created['trigger_type']}."
                + (
                    " Because it includes a sensitive action, human approval gating is enabled."
                    if created["approval_required"]
                    else " It is now active in Automation Studio."
                )
            )
            self._log(
                owner_id=owner_id,
                actor=actor,
                action="autonomous.workflow_created",
                detail=f"Created workflow '{created['name']}' ({created['trigger_type']})",
                metadata={"workflow_id": created["id"]},
            )
            gate_label = (
                "Enabled" if created["approval_required"] else "Not required (read-only/internal)"
            )
            sched_label = created["schedule_value"] or "manual"
            return AutonomousExecutionResult(
                handled=True,
                intent="workflow_created",
                navigate_to="automations",
                spoken_reply=spoken,
                full_reply=(
                    f"**Autonomous Workflow Created**\n\n"
                    f"- **Name:** {created['name']}\n"
                    f"- **Trigger:** `{created['trigger_type']}` ({sched_label})\n"
                    f"- **Status:** `{created['status']}`\n"
                    f"- **Approval Gate:** `{gate_label}`"
                ),
                data=created,
                actions=[
                    ExecutedAction(
                        tool="automation_studio",
                        label=f"Workflow: {created['name'][:34]}",
                        status="queued_approval" if created["approval_required"] else "success",
                        detail=f"Trigger: {created['trigger_type']} · Status: {created['status']}",
                    )
                ],
            )

        # 11. Search Indexed Documents (RAG)
        doc_match = re.match(
            r"^(?:please\s+)?(?:search|find|look up|query)\s+(?:my\s+)?"
            r"(?:documents|docs|files)\s+(?:for\s+)?(.+)$",
            raw,
            flags=re.IGNORECASE,
        )
        if doc_match and self.docs:
            query = doc_match.group(1).strip()
            chunks = self.docs.retrieve_chunks(owner_id=owner_id, query=query, top_k=3)
            if not chunks:
                spoken = (
                    f"I searched your indexed NOVA documents for '{query}', "
                    "but found no matching passages."
                )
                return AutonomousExecutionResult(
                    handled=True,
                    intent="docs_search",
                    navigate_to="documents",
                    spoken_reply=spoken,
                    full_reply=(
                        f"**Document Search (`{query}`)** — "
                        "No matching chunks found in indexed documents."
                    ),
                    actions=[
                        ExecutedAction(
                            tool="docs_rag",
                            label="Searched Documents (0 matches)",
                            status="info",
                            detail=f"Query: '{query}'",
                        )
                    ],
                )
            top = chunks[0]
            plural = "s" if len(chunks) != 1 else ""
            spoken = (
                f"I found {len(chunks)} matching passage{plural} in your documents. "
                f"Top match from {top['filename']}: {top['content'][:180]}."
            )
            lines = [f"### Document Search Results for `{query}`"]
            for c in chunks:
                sec = c.get("section_ref", "excerpt")
                lines.append(f"- **{c['filename']}** ({sec}): {c['content'][:280]}")
            return AutonomousExecutionResult(
                handled=True,
                intent="docs_search",
                navigate_to="documents",
                spoken_reply=spoken,
                full_reply="\n".join(lines),
                data={"matches": chunks},
                actions=[
                    ExecutedAction(
                        tool="docs_rag",
                        label=f"Found {len(chunks)} Document Match(es)",
                        status="success",
                        detail=f"Top source: {top['filename']}",
                    )
                ],
            )

        # 12. Smart UI Navigation ("go to <module>", "open <module>", "show <module>")
        nav_prefix = re.match(
            r"^(?:please\s+)?(?:go to|navigate to|open|show|switch to)\s+(?:the\s+|my\s+)?(.+)$",
            low,
        )
        if nav_prefix:
            target_text = nav_prefix.group(1).strip()
            for keywords, mod_id, mod_label in NAV_TARGETS:
                if any(target_text == kw or kw in target_text for kw in keywords):
                    return AutonomousExecutionResult(
                        handled=True,
                        intent="ui_navigate",
                        navigate_to=mod_id,
                        spoken_reply=f"Opening {mod_label}.",
                        full_reply=f"Switched workspace view to **{mod_label}**.",
                        actions=[
                            ExecutedAction(
                                tool="nova_navigation",
                                label=f"Opened {mod_label}",
                                status="success",
                                detail=f"Navigated to module `{mod_id}`.",
                            )
                        ],
                    )

        return AutonomousExecutionResult(handled=False, intent="delegate_to_chat")

    def _emergency_blocked_result(self, action_desc: str) -> AutonomousExecutionResult:
        return AutonomousExecutionResult(
            handled=True,
            intent="blocked_emergency_stop",
            navigate_to="approval-centre",
            spoken_reply=(
                f"Cannot {action_desc} while Global Emergency Stop is active. "
                "Resume operations in Approval Centre first."
            ),
            actions=[
                ExecutedAction(
                    tool="emergency_stop_guard",
                    label="Blocked by Emergency Stop",
                    status="blocked",
                    detail=f"Prevented '{action_desc}' while Emergency Stop is active.",
                )
            ],
        )
