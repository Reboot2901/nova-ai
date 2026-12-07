"""Automated Phase 2 backend tests for NOVA Voice."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.models.schemas import TranscribeResponse, UserPreferences
from app.services.gemini_service import GeminiService, NovaAIError
from app.services.storage import NovaStorage
from app.services.voice_service import (
    VoiceService,
    clean_text_for_speech,
    format_edge_rate,
    resolve_voice_for_language,
)
from tests.test_api import FakeGeminiService


class FakeVoiceService(VoiceService):
    """Offline-deterministic VoiceService stub for unit tests."""

    async def synthesize_speech(
        self,
        *,
        text: str,
        prefs: UserPreferences,
        voice_id: str | None = None,
        language: str | None = None,
        rate: float | None = None,
    ) -> tuple[bytes, str]:
        if not prefs.voice_enabled:
            raise NovaAIError(code="VOICE_DISABLED", status_code=403, message="Voice disabled.")
        if not prefs.voice_cloud_processing_enabled:
            raise NovaAIError(
                code="CLOUD_VOICE_DISABLED", status_code=403, message="Cloud voice disabled."
            )
        selected = resolve_voice_for_language(
            voice_id or prefs.voice_id, language or prefs.voice_language
        )
        return b"ID3FAKE_MP3_STREAM_BYTES", selected

    async def transcribe_audio(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str,
        language: str | None,
        prefs: UserPreferences,
        gemini: GeminiService,
    ) -> TranscribeResponse:
        if not prefs.voice_enabled:
            raise NovaAIError(code="VOICE_DISABLED", status_code=403, message="Voice disabled.")
        if not prefs.voice_cloud_processing_enabled:
            raise NovaAIError(
                code="CLOUD_VOICE_DISABLED", status_code=403, message="Cloud voice disabled."
            )
        if not mime_type.startswith("audio/"):
            raise NovaAIError(
                code="UNSUPPORTED_AUDIO_TYPE", status_code=400, message="Unsupported audio."
            )
        return TranscribeResponse(
            text="Hey NOVA, check my readiness status.",
            language=language or prefs.voice_language,
            provider="gemini-audio (test)",
            processing_location="external",
            duration_ms=115,
            raw_audio_retained=False,
        )


def make_voice_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        _env_file=None,
        NOVA_ENV="test",
        NOVA_SQLITE_PATH=str(tmp_path / "voice_test.db"),
        GEMINI_API_KEY="test-key",
    )
    storage = NovaStorage(tmp_path / "voice_test.db")
    gemini = FakeGeminiService(settings, configured=True)
    voice = FakeVoiceService()
    app = create_app(settings=settings, storage=storage, gemini=gemini, voice=voice)
    return TestClient(app)


def test_voice_helpers_clean_markdown_and_resolve_languages() -> None:
    raw = "## Hello **Operator**\n```python\nprint('x')\n```\nCheck [docs](https://example.com)."
    cleaned = clean_text_for_speech(raw)
    assert "```" not in cleaned
    assert "Code block omitted" in cleaned
    assert "Hello Operator" in cleaned
    assert "https://example.com" not in cleaned

    assert format_edge_rate(1.0) == "+0%"
    assert format_edge_rate(1.25) == "+25%"
    assert format_edge_rate(0.8) == "-20%"

    assert resolve_voice_for_language(None, "ta-IN") == "ta-IN-PallaviNeural"
    assert resolve_voice_for_language(None, "ml-IN") == "ml-IN-SobhanaNeural"
    assert resolve_voice_for_language(None, "te-IN") == "te-IN-ShrutiNeural"
    assert resolve_voice_for_language(None, "hi-IN") == "hi-IN-SwaraNeural"
    assert resolve_voice_for_language("invalid-voice-injection", "en-US") == "en-US-AriaNeural"


def test_voice_config_and_readiness_reflect_preferences(tmp_path: Path) -> None:
    with make_voice_client(tmp_path) as client:
        cfg = client.get("/api/v1/voice/config").json()
        assert cfg["voice_enabled"] is True
        assert cfg["edge_tts_available"] is True
        lang_codes = {item["code"] for item in cfg["languages"]}
        assert {"en-US", "ta-IN", "ml-IN", "te-IN", "hi-IN"}.issubset(lang_codes)

        readiness = client.get("/api/v1/system/readiness").json()
        voice_check = next(c for c in readiness["checks"] if c["key"] == "voice_engine")
        assert voice_check["status"] == "ready"


def test_voice_speak_and_transcribe_and_privacy_gates(tmp_path: Path) -> None:
    with make_voice_client(tmp_path) as client:
        speak = client.post(
            "/api/v1/voice/speak",
            json={"text": "Good morning, Operator.", "language": "ta-IN", "rate": 1.1},
        )
        assert speak.status_code == 200
        assert speak.headers["content-type"] == "audio/mpeg"
        assert speak.headers["x-raw-audio-retained"] == "false"
        assert speak.content.startswith(b"ID3")

        transcribe = client.post(
            "/api/v1/voice/transcribe",
            files={"audio": ("clip.webm", b"OggS_fake_audio", "audio/webm")},
            data={"language": "en-US"},
        )
        assert transcribe.status_code == 200
        body = transcribe.json()
        assert body["text"] == "Hey NOVA, check my readiness status."
        assert body["raw_audio_retained"] is False

        bad_audio = client.post(
            "/api/v1/voice/transcribe",
            files={"audio": ("bad.txt", b"not audio", "text/plain")},
        )
        assert bad_audio.status_code == 400

        # Disable cloud speech processing -> backend must block external STT & TTS
        prefs = client.get("/api/v1/preferences").json()
        prefs["voice_cloud_processing_enabled"] = False
        client.put("/api/v1/preferences", json=prefs)

        blocked_tts = client.post("/api/v1/voice/speak", json={"text": "Test"})
        assert blocked_tts.status_code == 403
        assert blocked_tts.json()["error"]["code"] == "CLOUD_VOICE_DISABLED"

        blocked_stt = client.post(
            "/api/v1/voice/transcribe",
            files={"audio": ("clip.webm", b"audio", "audio/webm")},
        )
        assert blocked_stt.status_code == 403

        # Disable voice completely -> readiness shows Disabled
        prefs["voice_enabled"] = False
        client.put("/api/v1/preferences", json=prefs)
        readiness = client.get("/api/v1/system/readiness").json()
        voice_check = next(c for c in readiness["checks"] if c["key"] == "voice_engine")
        assert voice_check["status"] == "offline"
        assert voice_check["display_status"] == "Disabled"


def test_transcript_message_deletion(tmp_path: Path) -> None:
    with make_voice_client(tmp_path) as client:
        chat = client.post("/api/v1/chat", json={"message": "Voice transcript test"}).json()
        conv_id = chat["conversation_id"]
        msg_id = chat["user_message"]["id"]

        del_res = client.delete(f"/api/v1/conversations/{conv_id}/messages/{msg_id}")
        assert del_res.status_code == 200
        assert del_res.json()["deleted"] is True

        detail = client.get(f"/api/v1/conversations/{conv_id}").json()
        assert all(m["id"] != msg_id for m in detail["messages"])
