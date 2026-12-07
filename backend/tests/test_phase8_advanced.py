"""Automated Phase 8 tests: NOVA Vision, Local AI (Ollama), Real Analytics & 12/12 Agents."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from tests.test_phase3_memory_auth import make_phase3_client

# Minimal valid 1x1 PNG binary
TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_all_twelve_agents_active_and_version_is_v1(tmp_path: Path) -> None:
    with make_phase3_client(tmp_path) as client:
        health = client.get("/api/v1/health").json()
        assert health["version"] == "1.0.0"

        agents = client.get("/api/v1/agents").json()
        assert agents["total_count"] == 12
        assert agents["active_count"] == 12


def test_vision_consent_gate_mime_check_and_analysis(tmp_path: Path) -> None:
    with make_phase3_client(tmp_path) as client:
        # 1. Missing consent rejected -> 403
        no_consent = client.post(
            "/api/v1/vision/analyze",
            files={"image": ("shot.png", TINY_PNG, "image/png")},
            data={"prompt": "Read text", "mode": "ocr", "consent_confirmed": "false"},
        )
        assert no_consent.status_code == 403
        assert no_consent.json()["error"]["code"] == "VISION_CONSENT_REQUIRED"

        # 2. Disallowed MIME type rejected -> 400
        bad_mime = client.post(
            "/api/v1/vision/analyze",
            files={"image": ("payload.svg", b"<svg></svg>", "image/svg+xml")},
            data={"prompt": "Inspect", "mode": "general", "consent_confirmed": "true"},
        )
        assert bad_mime.status_code == 400
        assert bad_mime.json()["error"]["code"] == "UNSUPPORTED_IMAGE_TYPE"

        # 3. Valid consented PNG with stubbed Gemini client -> 200, zero disk retention
        fake_client = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **_kw: SimpleNamespace(
                    text="OCR Result: NOVA Vision verified screenshot."
                )
            )
        )
        client.app.state.gemini._get_client = lambda: fake_client  # noqa: SLF001

        ok = client.post(
            "/api/v1/vision/analyze",
            files={"image": ("screen.png", TINY_PNG, "image/png")},
            data={
                "prompt": "Transcribe screenshot text",
                "mode": "ocr",
                "consent_confirmed": "true",
            },
        )
        assert ok.status_code == 200
        body = ok.json()
        assert "NOVA Vision verified" in body["analysis"]
        assert body["image_retained_on_disk"] is False


def test_local_ai_ollama_honest_offline_and_analytics_genuine_counts(tmp_path: Path) -> None:
    with make_phase3_client(tmp_path) as client:
        # Point Ollama at an unused local port to test graceful offline detection
        client.app.state.ollama.base_url = "http://127.0.0.1:19999"
        status = client.get("/api/v1/local-ai/status").json()
        assert status["available"] is False
        assert status["status_label"] == "Offline"

        chat_fail = client.post(
            "/api/v1/local-ai/chat",
            json={"prompt": "Hello locally", "model": "llama3.2"},
        )
        assert chat_fail.status_code == 503
        assert chat_fail.json()["error"]["code"] == "OLLAMA_UNAVAILABLE"

        # Seed real task + approval + workflow, then verify real Analytics counts
        client.post("/api/v1/tasks/parse", json={"text": "Review deployment checklist tomorrow"})
        client.post(
            "/api/v1/approvals",
            json={
                "risk_tier": "sensitive",
                "action": "deploy.preview",
                "target": "staging",
                "arguments": {},
                "expected_impact": "Stages preview build",
                "agent_id": "nova_auto",
            },
        )

        analytics = client.get("/api/v1/analytics/summary").json()
        assert analytics["productivity"]["tasks_total"] == 1
        assert analytics["intelligence"]["approvals_pending"] == 1
        assert analytics["ai_usage"]["cost_is_estimate"] is True
        assert analytics["security"]["emergency_stop_active"] is False
