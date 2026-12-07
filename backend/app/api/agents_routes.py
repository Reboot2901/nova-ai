"""Phase 6 Multi-Agent, NOVA Docs RAG, Guard, Research, Scholar & Life API routes."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field

from app.agents.orchestrator import AgentOrchestrator
from app.agents.specialists import (
    SCHOLAR_TRACKS,
    ScholarLifeStore,
    analyze_security_logs,
    get_research_provider_status,
    review_grc_policy,
)
from app.security.auth import AuthenticatedUser, get_current_user
from app.services.docs_rag import DocsRAGStore
from app.services.storage import NovaStorage

router = APIRouter(prefix="/api/v1", tags=["NOVA Multi-Agent Intelligence (Phase 6)"])


def get_orchestrator(request: Request) -> AgentOrchestrator:
    return request.app.state.orchestrator


def get_docs(request: Request) -> DocsRAGStore:
    return request.app.state.docs


def get_scholar_life(request: Request) -> ScholarLifeStore:
    return request.app.state.scholar_life


def get_storage(request: Request) -> NovaStorage:
    return request.app.state.storage


class AgentRunPayload(BaseModel):
    prompt: str = Field(min_length=3, max_length=4000)
    document_id: str | None = Field(default=None, max_length=64)
    max_steps: int = Field(default=6, ge=1, le=8)


class AgentTogglePayload(BaseModel):
    enabled: bool


class DocQueryPayload(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    document_id: str | None = Field(default=None, max_length=64)


class LogAnalysisPayload(BaseModel):
    logs: str = Field(min_length=4, max_length=60_000)


class GrcReviewPayload(BaseModel):
    policy_text: str = Field(min_length=10, max_length=40_000)
    framework: str = Field(default="ISO 27001", max_length=40)


class ResearchQueryPayload(BaseModel):
    topic: str = Field(min_length=3, max_length=500)


class FlashcardCreatePayload(BaseModel):
    track_id: str = Field(min_length=2, max_length=40)
    front: str = Field(min_length=2, max_length=300)
    back: str = Field(min_length=2, max_length=1000)


class HabitCreatePayload(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    category: str = Field(default="wellness", max_length=40)
    frequency: str = Field(default="daily", max_length=30)


# --- Multi-Agent Orchestrator ---


@router.post("/agents/run")
async def run_multi_agent_workflow(
    payload: AgentRunPayload,
    request: Request,
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    auto_engine = getattr(request.app.state, "auto_engine", None)
    if auto_engine and auto_engine.is_emergency_stopped:
        raise HTTPException(
            status_code=423,
            detail={
                "code": "EMERGENCY_STOP_ACTIVE",
                "message": (
                    "Global Emergency Stop is active. Resume manually before running agents."
                ),
            },
        )
    result = orchestrator.run_workflow(
        prompt=payload.prompt,
        owner_id=user.uid,
        document_id=payload.document_id,
        max_steps=payload.max_steps,
    )
    storage.log_activity(
        action="agents.workflow_run",
        detail=f"Executed LangGraph workflow across {', '.join(result['assigned_agents'])}",
        status="success",
        agent_id="nova_core",
        actor=user.email or user.uid,
        owner_id=user.uid,
        metadata={"workflow_id": result["id"], "steps": result["steps_taken"]},
    )
    return result


@router.get("/agents/runs")
async def list_agent_runs(
    limit: int = Query(default=25, ge=1, le=100),
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    runs = orchestrator.list_runs(owner_id=user.uid, limit=limit)
    return {"total": len(runs), "items": runs}


@router.post("/agents/runs/{run_id}/cancel")
async def cancel_agent_run(
    run_id: str,
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    orchestrator.cancel_run(run_id, user.uid)
    return {"cancelled": True, "run_id": run_id}


@router.patch("/agents/{agent_id}")
async def toggle_agent(
    agent_id: str,
    payload: AgentTogglePayload,
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    state = orchestrator.set_agent_enabled(agent_id, payload.enabled)
    storage.log_activity(
        action="agents.toggled",
        detail=f"Agent '{agent_id}' set to {'enabled' if state else 'disabled'}",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return {"agent_id": agent_id, "enabled": state}


# --- NOVA Docs (Secure RAG) ---


@router.post("/documents/upload", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    external_ai_consented: bool = Form(default=False),
    docs: DocsRAGStore = Depends(get_docs),
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    doc = await docs.ingest_upload(
        upload=file,
        owner_id=user.uid,
        external_ai_consented=external_ai_consented,
    )
    storage.log_activity(
        action="docs.uploaded",
        detail=(
            f"Indexed '{doc['filename']}' ({doc['chunk_count']} chunks, "
            f"injection_flagged={doc['injection_flagged']})"
        ),
        status="info" if doc["injection_flagged"] else "success",
        agent_id="nova_docs",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return doc


@router.get("/documents")
async def list_documents(
    docs: DocsRAGStore = Depends(get_docs),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    items = docs.list_documents(owner_id=user.uid)
    return {"total": len(items), "items": items}


@router.delete("/documents/{doc_id}")
async def delete_document(
    doc_id: str,
    docs: DocsRAGStore = Depends(get_docs),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    if not docs.delete_document(doc_id, user.uid):
        raise HTTPException(
            status_code=404, detail={"code": "DOCUMENT_NOT_FOUND", "message": "Document not found."}
        )
    return {"deleted": True, "document_id": doc_id}


@router.post("/documents/query")
async def query_documents(
    payload: DocQueryPayload,
    docs: DocsRAGStore = Depends(get_docs),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    chunks = docs.retrieve_chunks(
        query=payload.question,
        owner_id=user.uid,
        document_id=payload.document_id,
        top_k=5,
    )
    return {
        "question": payload.question,
        "match_count": len(chunks),
        "citations": chunks,
        "note": (
            "Matches retrieved directly from indexed sections with page/section references. "
            "Prompt-injection isolation keeps document text strictly as untrusted evidence."
        ),
    }


# --- NOVA Guard ---


@router.post("/guard/analyze-logs")
async def guard_analyze_logs(
    payload: LogAnalysisPayload,
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    res = analyze_security_logs(payload.logs)
    storage.log_activity(
        action="guard.logs_analyzed",
        detail=f"Analyzed {res['lines_analyzed']} log lines ({res['finding_count']} findings)",
        agent_id="nova_guard",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return res


@router.post("/guard/grc-review")
async def guard_grc_review(
    payload: GrcReviewPayload,
    storage: NovaStorage = Depends(get_storage),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    res = review_grc_policy(payload.policy_text, framework=payload.framework)
    storage.log_activity(
        action="guard.grc_reviewed",
        detail=f"Reviewed policy against {res['framework']} ({res['gap_count']} gaps)",
        agent_id="nova_guard",
        actor=user.email or user.uid,
        owner_id=user.uid,
    )
    return res


# --- NOVA Research ---


@router.get("/research/status")
async def research_status(_user: AuthenticatedUser = Depends(get_current_user)) -> dict:
    return get_research_provider_status()


@router.post("/research/query")
async def research_query(
    payload: ResearchQueryPayload,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    status = get_research_provider_status()
    return {
        "topic": payload.topic,
        "provider_status": status,
        "retrieved_sources": [],
        "evidence_separation": {
            "retrieved_evidence": (
                "No live web sources retrieved because no external search key is configured."
            ),
            "analysis_guidance": (
                f"To run live multi-source web comparison on '{payload.topic}', configure "
                "TAVILY_API_KEY or BRAVE_SEARCH_API_KEY, or ask NOVA Core in AI Chat for "
                "non-web conceptual analysis (zero fabricated citations)."
            ),
        },
    }


# --- NOVA Scholar ---


@router.get("/scholar/tracks")
async def scholar_tracks(
    store: ScholarLifeStore = Depends(get_scholar_life),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    cards = store.list_flashcards(owner_id=user.uid)
    return {"tracks": list(SCHOLAR_TRACKS), "flashcards": cards}


@router.post("/scholar/flashcards", status_code=201)
async def create_flashcard(
    payload: FlashcardCreatePayload,
    store: ScholarLifeStore = Depends(get_scholar_life),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return store.create_flashcard(user.uid, payload.track_id, payload.front, payload.back)


@router.patch("/scholar/flashcards/{card_id}")
async def review_flashcard(
    card_id: str,
    remembered: bool = Query(...),
    store: ScholarLifeStore = Depends(get_scholar_life),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    updated = store.review_flashcard(card_id, user.uid, remembered)
    if not updated:
        raise HTTPException(
            status_code=404, detail={"code": "CARD_NOT_FOUND", "message": "Flashcard not found."}
        )
    return updated


# --- NOVA Life ---


@router.get("/life/habits")
async def list_habits(
    store: ScholarLifeStore = Depends(get_scholar_life),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return {
        "items": store.list_habits(owner_id=user.uid),
        "disclaimer": (
            "NOVA Life supports personal routines and habit organisation only. It does not "
            "provide medical advice or clinical diagnoses."
        ),
    }


@router.post("/life/habits", status_code=201)
async def create_habit(
    payload: HabitCreatePayload,
    store: ScholarLifeStore = Depends(get_scholar_life),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return store.create_habit(user.uid, payload.name, payload.category, payload.frequency)


@router.post("/life/habits/{habit_id}/check-in")
async def checkin_habit(
    habit_id: str,
    store: ScholarLifeStore = Depends(get_scholar_life),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    today = datetime.now(UTC).date().isoformat()
    updated = store.check_in_habit(habit_id, user.uid, today)
    if not updated:
        raise HTTPException(
            status_code=404, detail={"code": "HABIT_NOT_FOUND", "message": "Habit not found."}
        )
    return updated


@router.delete("/life/habits/{habit_id}")
async def delete_habit(
    habit_id: str,
    store: ScholarLifeStore = Depends(get_scholar_life),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    if not store.delete_habit(habit_id, user.uid):
        raise HTTPException(
            status_code=404, detail={"code": "HABIT_NOT_FOUND", "message": "Habit not found."}
        )
    return {"deleted": True, "habit_id": habit_id}
