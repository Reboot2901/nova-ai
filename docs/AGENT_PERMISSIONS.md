# NOVA AI — Agent Permissions Matrix (`v1.0.0`)

All **12 specialised NOVA agents** are active in `v1.0.0` and bound to least-privilege tool allowlists, bounded step caps, timeouts, and Global Emergency Stop enforcement.

| Agent ID | Name | Role | Permission Tier | Allowed Tools | Max Steps | Timeout |
| --- | --- | --- | --- | --- | --- | --- |
| `nova_core` | NOVA Core | Central Intelligence & Orchestration | `core` | `gemini_generate`, `conversation_store`, `attachment_preview` | 4 | 60s |
| `nova_personal` | NOVA Personal | Daily Planning & Personal Assistance | `standard` | `tasks_crud`, `reminders_crud`, `briefing_builder` | 6 | 45s |
| `nova_guard` | NOVA Guard | Cybersecurity, SOC Analysis & GRC | `read_only` | `log_parser`, `mitre_lookup`, `policy_mapper` | 8 | 90s |
| `nova_vision` | NOVA Vision | Consent-Gated Visual Intelligence | `sensitive` | `image_analyze`, `ocr_extract` | 4 | 60s |
| `nova_research` | NOVA Research | Evidence-Based Internet Research | `read_only` | `web_search`, `source_fetch`, `citation_formatter` | 10 | 120s |
| `nova_system` | NOVA System | Computer Monitoring & Authorised Control | `sensitive` | `telemetry_read`, `allowlisted_app_launch`, `sandboxed_file_search` | 5 | 30s |
| `nova_scholar` | NOVA Scholar | Learning, Certifications & Study Coach | `standard` | `study_plan`, `quiz_generator`, `flashcard_store` | 6 | 60s |
| `nova_office` | NOVA Office | Email, Calendar & Workplace Productivity | `sensitive` | `calendar_read`, `gmail_read`, `gmail_draft`, `drive_search` | 6 | 60s |
| `nova_life` | NOVA Life | Lifestyle, Workouts, Meals & Habits | `standard` | `habit_tracker`, `routine_planner` | 5 | 45s |
| `nova_dev` | NOVA Dev | Coding, Debugging & Software Architecture | `standard` | `code_review`, `log_diagnose`, `test_scaffold` | 8 | 90s |
| `nova_docs` | NOVA Docs | Document Intelligence & Secure RAG | `read_only` | `document_extract`, `semantic_chunk`, `vector_retrieve` | 6 | 90s |
| `nova_auto` | NOVA Auto | Scheduled Tasks & Autonomous Workflows | `sensitive` | `workflow_schedule`, `approval_request`, `notification_dispatch` | 10 | 120s |

## Non-Negotiable Governance Rules

- **No Agent Self-Approval**: Requests with `actor_type == "agent"` or `nova_*` actors are rejected with `403 AGENT_SELF_APPROVAL_BLOCKED`.
- **Exact-Argument Approval Binding**: Sensitive actions hash `{action, target, arguments}` with SHA-256 (`args_hash`); modified payloads fail with `409 APPROVAL_ARGUMENT_MISMATCH`.
- **Single-Use & Expiring Decisions**: Replayed approvals fail with `409 APPROVAL_REPLAY_BLOCKED`; expired approvals fail with `410 APPROVAL_EXPIRED`.
- **Global Emergency Stop**: Activating Emergency Stop immediately cancels running workflows, pauses active schedules, and rejects new multi-agent, workflow, vision, and app-launch calls with `423 EMERGENCY_STOP_ACTIVE` until manually resumed.
