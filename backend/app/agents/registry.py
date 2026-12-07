"""Registry of all 12 NOVA specialised agents and their phase status."""

from app.models.schemas import AgentDefinition

NOVA_AGENTS: tuple[AgentDefinition, ...] = (
    AgentDefinition(
        id="nova_core",
        name="NOVA Core",
        role="Central Intelligence & Orchestration",
        description=(
            "Primary conversational intelligence, intent analysis, preference-aware "
            "response generation, and future multi-agent coordination."
        ),
        status="active",
        phase=1,
        permission_tier="core",
        allowed_tools=["gemini_generate", "conversation_store", "attachment_preview"],
        max_steps=4,
        timeout_seconds=60,
    ),
    AgentDefinition(
        id="nova_personal",
        name="NOVA Personal",
        role="Daily Planning & Personal Assistance",
        description=(
            "Manages My Day briefings, routines, tasks, reminders, and personal priorities."
        ),
        status="planned",
        phase=5,
        permission_tier="standard",
        allowed_tools=["tasks_crud", "reminders_crud", "briefing_builder"],
        max_steps=6,
        timeout_seconds=45,
    ),
    AgentDefinition(
        id="nova_guard",
        name="NOVA Guard",
        role="Cybersecurity, SOC Analysis & GRC",
        description=(
            "Defensive security log triage, MITRE ATT&CK mapping, compliance gap reviews, "
            "risk registers, and audit checklists."
        ),
        status="planned",
        phase=6,
        permission_tier="read_only",
        allowed_tools=["log_parser", "mitre_lookup", "policy_mapper"],
        max_steps=8,
        timeout_seconds=90,
    ),
    AgentDefinition(
        id="nova_vision",
        name="NOVA Vision",
        role="Consent-Gated Visual Intelligence",
        description="User-selected screenshot, image, OCR, and optional webcam analysis.",
        status="planned",
        phase=8,
        permission_tier="sensitive",
        allowed_tools=["image_analyze", "ocr_extract"],
        max_steps=4,
        timeout_seconds=60,
    ),
    AgentDefinition(
        id="nova_research",
        name="NOVA Research",
        role="Evidence-Based Internet Research",
        description=(
            "Configured web research, multi-source synthesis, source quality evaluation, "
            "and citation tracking."
        ),
        status="planned",
        phase=6,
        permission_tier="read_only",
        allowed_tools=["web_search", "source_fetch", "citation_formatter"],
        max_steps=10,
        timeout_seconds=120,
    ),
    AgentDefinition(
        id="nova_system",
        name="NOVA System",
        role="Computer Monitoring & Authorised Control",
        description=(
            "Interfaces with the loopback Windows desktop companion for real telemetry, "
            "allowlisted app launching, and sandboxed file queries."
        ),
        status="planned",
        phase=4,
        permission_tier="sensitive",
        allowed_tools=["telemetry_read", "allowlisted_app_launch", "sandboxed_file_search"],
        max_steps=5,
        timeout_seconds=30,
    ),
    AgentDefinition(
        id="nova_scholar",
        name="NOVA Scholar",
        role="Learning, Certifications & Study Coach",
        description=(
            "Structured learning paths (CEH, Security+, GRC, Python, AI), quizzes, "
            "flashcards, and spaced repetition."
        ),
        status="planned",
        phase=6,
        permission_tier="standard",
        allowed_tools=["study_plan", "quiz_generator", "flashcard_store"],
        max_steps=6,
        timeout_seconds=60,
    ),
    AgentDefinition(
        id="nova_office",
        name="NOVA Office",
        role="Email, Calendar & Workplace Productivity",
        description=(
            "Authorised Google Calendar, Gmail, and Google Drive summaries and approval-gated "
            "drafts and scheduling."
        ),
        status="planned",
        phase=5,
        permission_tier="sensitive",
        allowed_tools=["calendar_read", "gmail_read", "gmail_draft", "drive_search"],
        max_steps=6,
        timeout_seconds=60,
    ),
    AgentDefinition(
        id="nova_life",
        name="NOVA Life",
        role="Lifestyle, Workouts, Meals & Habits",
        description=(
            "Tracks habits, routines, meal plans, workout schedules, and reflections "
            "without offering medical diagnoses."
        ),
        status="planned",
        phase=6,
        permission_tier="standard",
        allowed_tools=["habit_tracker", "routine_planner"],
        max_steps=5,
        timeout_seconds=45,
    ),
    AgentDefinition(
        id="nova_dev",
        name="NOVA Dev",
        role="Coding, Debugging & Software Architecture",
        description=(
            "Code explanation, reviews, error-log diagnostics, test generation, and "
            "architecture guidance without auto-executing untrusted code."
        ),
        status="planned",
        phase=6,
        permission_tier="standard",
        allowed_tools=["code_review", "log_diagnose", "test_scaffold"],
        max_steps=8,
        timeout_seconds=90,
    ),
    AgentDefinition(
        id="nova_docs",
        name="NOVA Docs",
        role="Document Intelligence & Secure RAG",
        description=(
            "Extracts text, tables, and grounded citations from PDF, DOCX, XLSX, CSV, "
            "and TXT files via chunking and vector retrieval."
        ),
        status="planned",
        phase=6,
        permission_tier="read_only",
        allowed_tools=["document_extract", "semantic_chunk", "vector_retrieve"],
        max_steps=6,
        timeout_seconds=90,
    ),
    AgentDefinition(
        id="nova_auto",
        name="NOVA Auto",
        role="Scheduled Tasks & Autonomous Workflows",
        description=(
            "Persistent job scheduling, proactive briefings, conditional workflows, "
            "approval checkpoints, and emergency stop enforcement."
        ),
        status="planned",
        phase=7,
        permission_tier="sensitive",
        allowed_tools=["workflow_schedule", "approval_request", "notification_dispatch"],
        max_steps=10,
        timeout_seconds=120,
    ),
)
