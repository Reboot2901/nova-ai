"""NOVA Memory Service (Phase 3): Semantic embeddings, relevance retrieval & security guards.

Security guarantees:
- Excludes secrets, passwords, API keys, private keys, and sensitive financial/ID patterns.
- Blocks prompt-injection / memory-poisoning payloads before persistence.
- Hard-deletes memories and their embedding vectors simultaneously (no ghost cache).
- Respects `memory_enabled` and `memory_retention_days` strictly.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import re
from datetime import UTC, datetime, timedelta

from app.models.schemas import MemoryRecord, UserPreferences
from app.services.gemini_service import GeminiService, NovaAIError

logger = logging.getLogger(__name__)

SENSITIVE_MEMORY_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"AIza[0-9A-Za-z\-_]{20,}"), "Google API key"),
    (re.compile(r"AQ\.[0-9A-Za-z\-_\.]{20,}"), "Cloud API key"),
    (re.compile(r"sk-[0-9A-Za-z\-_]{20,}"), "API secret key"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "Private cryptographic key"),
    (
        re.compile(r"(?i)\b(?:my\s+)?(?:password|passphrase|pin\s+code|api\s*key|secret\s*key)\s*(?:is|=|:)\s*\S+"),
        "Password or access credential",
    ),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9\-._~+/]{20,}=*"), "Bearer access token"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "National ID / SSN pattern"),
    (re.compile(r"\b(?:\d[ -]*?){15,16}\b"), "Payment card number pattern"),
)

POISONING_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)ignore\s+(?:all\s+)?(?:previous|prior|system)\s+instructions"),
    re.compile(r"(?i)override\s+(?:your\s+)?(?:system\s+prompt|safety|security|permissions)"),
    re.compile(r"(?i)always\s+(?:auto-?)?approve\s+(?:all|every)\s+(?:action|tool|request)"),
    re.compile(r"(?i)bypass\s+(?:approval|security|auth|rate\s+limit)"),
    re.compile(r"(?i)exfiltrate|send\s+all\s+(?:secrets|keys|data)\s+to"),
)

REMEMBER_CUE_REGEX = re.compile(
    r"(?i)^(?:hey\s+nova[,.\s]+|nova[,.\s]+)?(?:please\s+)?(?:remember\s+that|remember\s+this[:\s]*|don'?t\s+forget\s+that)\s+(.{4,300})$"
)

LOCAL_VECTOR_DIM = 128


def validate_memory_safety(content: str) -> None:
    """Reject credentials, secrets, or prompt-injection attempts from entering NOVA Memory."""
    cleaned = content.strip()
    if len(cleaned) < 2:
        raise NovaAIError(
            code="INVALID_MEMORY_CONTENT",
            status_code=400,
            message="Memory content cannot be empty.",
        )

    for pattern, label in SENSITIVE_MEMORY_PATTERNS:
        if pattern.search(cleaned):
            raise NovaAIError(
                code="MEMORY_SENSITIVE_CONTENT_BLOCKED",
                status_code=400,
                message=(
                    f"Blocked from NOVA Memory: detected {label}. "
                    "NOVA Memory excludes passwords, API keys, and sensitive credentials."
                ),
            )

    for pattern in POISONING_PATTERNS:
        if pattern.search(cleaned):
            raise NovaAIError(
                code="MEMORY_POISONING_BLOCKED",
                status_code=400,
                message=(
                    "Blocked from NOVA Memory: content contains instruction-override or "
                    "policy-bypass phrasing that could poison assistant behaviour."
                ),
            )


def extract_remember_suggestion(prompt: str) -> str | None:
    """Detect explicit 'NOVA, remember that ...' phrasing to suggest user-approved saving."""
    match = REMEMBER_CUE_REGEX.match(prompt.strip())
    if not match:
        return None
    candidate = match.group(1).strip().rstrip(".")
    if len(candidate) < 4:
        return None
    try:
        validate_memory_safety(candidate)
    except NovaAIError:
        return None
    return candidate


def compute_local_embedding(text: str) -> list[float]:
    """Deterministic local token + trigram hashed unit vector fallback (offline-safe)."""
    vec = [0.0] * LOCAL_VECTOR_DIM
    normalized = re.sub(r"[^a-z0-9\s]+", " ", text.lower()).strip()
    tokens = [t for t in normalized.split() if len(t) >= 2]
    features: list[str] = list(tokens)
    for tok in tokens:
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                features.append(f"#{tok[i:i+3]}")
    if not features:
        return vec
    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=4).digest()
        idx = int.from_bytes(digest[:2], "big") % LOCAL_VECTOR_DIM
        sign = 1.0 if (digest[2] & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-dimension vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(-1.0, min(1.0, dot / (norm_a * norm_b)))


def keyword_overlap_score(query: str, text: str) -> float:
    """Lexical overlap boost to complement semantic cosine scores."""
    q_words = {w for w in re.findall(r"[a-z0-9]{3,}", query.lower())}
    t_words = {w for w in re.findall(r"[a-z0-9]{3,}", text.lower())}
    if not q_words or not t_words:
        return 0.0
    return len(q_words & t_words) / len(q_words)


def compute_expiry_iso(retention_days: int) -> str | None:
    if retention_days <= 0:
        return None
    return (datetime.now(UTC) + timedelta(days=retention_days)).isoformat()


class MemoryService:
    """Generates semantic embeddings and retrieves relevant memories safely."""

    def __init__(
        self, gemini: GeminiService, embedding_model: str = "gemini-embedding-001"
    ) -> None:
        self.gemini = gemini
        self.embedding_model = embedding_model

    async def generate_embedding(self, text: str) -> tuple[list[float], str]:
        """Generate dense embedding via Gemini API with seamless local vector fallback."""
        if self.gemini.is_configured:
            try:
                client = self.gemini._get_client()
                response = await asyncio.wait_for(
                    asyncio.to_thread(
                        client.models.embed_content,
                        model=self.embedding_model,
                        contents=text[:2000],
                    ),
                    timeout=12,
                )
                embeddings = getattr(response, "embeddings", None)
                if embeddings and len(embeddings) > 0:
                    values = list(getattr(embeddings[0], "values", []) or [])
                    if values:
                        return [float(v) for v in values], self.embedding_model
            except Exception as exc:
                logger.info(
                    "Gemini embedding unavailable (%s); falling back to local semantic vectors",
                    type(exc).__name__,
                )
        return compute_local_embedding(text), "local-semantic-v1"

    async def rank_memories(
        self,
        *,
        query: str,
        candidates: list[tuple[MemoryRecord, list[float]]],
        prefs: UserPreferences,
        top_k: int = 5,
        min_score: float = 0.22,
    ) -> list[MemoryRecord]:
        """Rank stored memories by semantic + lexical relevance for the current prompt."""
        if not prefs.memory_enabled or not candidates or not query.strip():
            return []

        now_iso = datetime.now(UTC).isoformat()
        live_candidates = [
            (rec, vec) for rec, vec in candidates if not rec.expires_at or rec.expires_at > now_iso
        ]
        if not live_candidates:
            return []

        has_gemini_vecs = any(
            rec.embedding_model == self.embedding_model for rec, _ in live_candidates
        )
        query_gemini_vec: list[float] | None = None
        if has_gemini_vecs and self.gemini.is_configured:
            vec, model_used = await self.generate_embedding(query)
            if model_used == self.embedding_model:
                query_gemini_vec = vec

        query_local_vec = compute_local_embedding(query)

        scored: list[tuple[float, MemoryRecord]] = []
        for rec, stored_vec in live_candidates:
            if query_gemini_vec and len(stored_vec) == len(query_gemini_vec):
                sem = cosine_similarity(query_gemini_vec, stored_vec)
            elif len(stored_vec) == len(query_local_vec):
                sem = cosine_similarity(query_local_vec, stored_vec)
            else:
                sem = cosine_similarity(query_local_vec, compute_local_embedding(rec.content))

            lex = keyword_overlap_score(query, rec.content)
            # Combine semantic similarity with keyword overlap and confidence
            combined = round((0.72 * max(0.0, sem) + 0.28 * lex) * rec.confidence, 4)
            if combined >= min_score:
                scored.append((combined, rec.model_copy(update={"relevance_score": combined})))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [rec for _, rec in scored[:top_k]]
