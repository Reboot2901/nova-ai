# NOVA AI — System Architecture (`v1.0.0`)

## High-Level Topology

```mermaid
flowchart TB
    User["User (Windows 11 Desktop / Mobile PWA)"] --> FE["React 19 + TypeScript + Vite Frontend\n127.0.0.1:5173 (PWA + Service Worker)"]
    FE -->|"REST + SSE + Multipart (/api/v1)"| API["FastAPI Backend\n127.0.0.1:8000"]

    subgraph SecurityLayer ["Defense-in-Depth Security Layer"]
        MW["Pure-ASGI Middleware\nCORS · Security Headers · 10 MB Cap · Sliding-Window Rate Limit"]
        AUTH["Firebase Admin Auth + Email Allowlist\n(or Transparent Local Dev Fallback)"]
        ESTOP["Global Emergency Stop\n(HTTP 423 Enforcement)"]
    end

    API --> MW --> AUTH --> ESTOP

    subgraph Intelligence ["NOVA Core & 12 Active Specialised Agents"]
        ORCH["LangGraph StateGraph Orchestrator\nclassify -> plan -> policy -> execute -> synthesize"]
        GEM["Google Gemini API (google-genai SDK)\ngemini-3.6-flash / 3.8-flash / 4-neon / 4-carbon\n+ gemini-embedding-001"]
        OLLAMA["Optional Local AI (Ollama)\n127.0.0.1:11434 (On-Device)"]
        RAG["NOVA Docs Secure RAG\nPDF / DOCX / XLSX / CSV / TXT / MD"]
        MEM["NOVA Memory Engine\nShort-Term · Long-Term · Semantic Vectors"]
        VOICE["NOVA Voice Engine\nEdge TTS + Multimodal STT + Zero Disk Retention"]
        AUTO["NOVA Auto Scheduler & Approval Centre\nSHA-256 Arg Binding · Quiet Hours · Replay Guard"]
    end

    ESTOP --> ORCH
    ORCH --> GEM
    ORCH --> OLLAMA
    ORCH --> RAG
    ORCH --> MEM
    ESTOP --> VOICE
    ESTOP --> AUTO

    subgraph Storage ["Persistence & Windows Companion"]
        DB["Owner-Scoped SQLite WAL\nbackend/data/nova_local.db\n(+ Firebase Firestore/Storage Rules)"]
        COMP["Windows Desktop Companion\n127.0.0.1:8765 (Loopback + Shared Token)\npsutil Telemetry · Allowlisted Apps · File Sandbox"]
    end

    API --> DB
    API -->|"X-NOVA-Companion-Token"| COMP
```

## Core Design Principles

1. **Zero Fabricated State**: Readiness probes, hardware telemetry (`psutil`), Ollama status, Google OAuth status, external web search status, and Analytics counts reflect genuine runtime state.
2. **Untrusted Content Isolation**: Uploaded attachments (`<untrusted_attachment>`), indexed RAG excerpts, and email previews (`<untrusted_email>`) are isolated from system instructions and screened for prompt injection.
3. **Human-in-the-Loop Governance**: Sensitive workflows pause in the Approval Centre with canonical SHA-256 argument hashes, expiry timestamps, single-use replay prevention, and zero agent self-approval.
4. **Loopback-Only System Companion**: Hardware monitoring and allowlisted Windows application launching live in a separate process (`desktop-companion/`) with no unrestricted shell endpoints.
