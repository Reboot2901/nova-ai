# NOVA AI Security Policy & Architecture

## Security-by-Design Principles

NOVA AI is built as a private, single-user personal intelligence platform with security enforced from Phase 1 onward:

1. **Zero Frontend Secrets**: All AI provider keys (`GEMINI_API_KEY`, etc.) live exclusively in server-side environment variables and are never exposed to the browser bundle or API responses.
2. **Restricted CORS & Loopback Binding**: The FastAPI backend binds to `127.0.0.1` by default and restricts CORS to explicitly configured origins (`NOVA_ALLOWED_ORIGINS`).
3. **Input & Payload Validation**: All API payloads are validated with Pydantic v2 schemas, request body size is capped (`NOVA_MAX_REQUEST_BYTES`), and Phase 1 file attachments enforce strict extension allowlists and filename sanitization.
4. **Rate Limiting**: API endpoints enforce per-client sliding-window rate limits (`NOVA_RATE_LIMIT_PER_MINUTE`).
5. **Secret Redaction in Logs**: Structured backend logging redacts common key formats (`AIza...`, `sk-...`, Bearer tokens) before writing logs.
6. **Prompt-Injection Hygiene**: Attached file content is wrapped in explicit `<untrusted_attachment>` delimiters and marked as untrusted data so it cannot override system directives.
7. **Audit Logging**: Real backend events (chat turns, errors, conversation modifications, preference changes) are logged to local audit storage with sensitive secrets redacted.
8. **Deny-by-Default Cloud Rules**: Placeholder Firebase Firestore and Storage rules (`firebase/`) default to `allow read, write: if false;` until Phase 3 authenticated ownership rules are implemented and verified in the Firebase Emulator Suite.

## Planned Phase Security Controls

- **Phase 2 (Voice)**: Explicit microphone consent, visible capture indicator, no raw audio retention by default.
- **Phase 3 (Auth & Memory)**: Firebase Authentication + backend ID token validation + authorised user allowlist + memory poisoning protections.
- **Phase 4 (Windows Companion)**: Loopback-only authenticated companion channel, strict app allowlist, path-traversal prevention, no unrestricted shell execution.
- **Phase 5 (Google Integrations)**: Least-privilege OAuth scopes, explicit approval for external writes/emails, untrusted email content isolation.
- **Phase 6–7 (Multi-Agent & Auto)**: Deterministic backend permission engine, bounded execution limits, human-in-the-loop Approval Centre bound to exact arguments, global Emergency Stop.

## Credential Rotation

1. Generate a new key in Google AI Studio or the relevant provider console.
2. Update `GEMINI_API_KEY` in `backend/.env` (never commit `.env`).
3. Restart the backend service and verify `AI Provider: Connected` in `/api/v1/system/readiness`.
4. Revoke the superseded credential in the provider console.
