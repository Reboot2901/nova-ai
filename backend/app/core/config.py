"""Core application configuration for NOVA AI backend."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class ModelInfo:
    """Metadata for a supported Gemini model."""

    def __init__(
        self,
        model_id: str,
        label: str,
        tier: str,
        description: str,
        input_limit: int,
        output_limit: int,
        recommended: bool = False,
    ) -> None:
        self.id = model_id
        self.label = label
        self.tier = tier
        self.description = description
        self.input_limit = input_limit
        self.output_limit = output_limit
        self.recommended = recommended

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "provider": "gemini",
            "tier": self.tier,
            "description": self.description,
            "input_token_limit": self.input_limit,
            "output_token_limit": self.output_limit,
            "recommended": self.recommended,
        }


SUPPORTED_GEMINI_MODELS: tuple[ModelInfo, ...] = (
    ModelInfo(
        model_id="gemini-3.8-flash",
        label="Gemini 3.8 Flash",
        tier="Balanced",
        description="Latest Gemini 3.8 Flash model for reasoning, coding, and daily chat.",
        input_limit=1_048_576,
        output_limit=65_536,
        recommended=True,
    ),
    ModelInfo(
        model_id="gemini-3.6-flash",
        label="Gemini 3.6 Flash",
        tier="Balanced",
        description="Responsive general-purpose Gemini 3.6 Flash model.",
        input_limit=1_048_576,
        output_limit=65_536,
    ),
    ModelInfo(
        model_id="gemini-3.5-flash-lite",
        label="Gemini 3.5 Flash-Lite",
        tier="Fast",
        description="Low-latency, high-availability Flash-Lite model for rapid everyday queries.",
        input_limit=1_048_576,
        output_limit=65_536,
    ),
    ModelInfo(
        model_id="gemini-2.5-flash",
        label="Gemini 2.5 Flash",
        tier="Reliable",
        description="Stable, fast Gemini 2.5 Flash model for reliable fallback & daily chat.",
        input_limit=1_048_576,
        output_limit=65_536,
    ),
    ModelInfo(
        model_id="gemini-3.1-flash-lite",
        label="Gemini 3.1 Flash-Lite",
        tier="Fast",
        description="Lightweight Gemini 3.1 Flash-Lite fallback model.",
        input_limit=1_048_576,
        output_limit=65_536,
    ),
    ModelInfo(
        model_id="gemini-4-hydrogen",
        label="Gemini 4 Hydrogen",
        tier="Advanced",
        description="Next-generation Gemini 4 Hydrogen model for deeper reasoning.",
        input_limit=1_048_576,
        output_limit=65_536,
    ),
    ModelInfo(
        model_id="gemini-4-neon",
        label="Gemini 4 Neon",
        tier="Advanced",
        description="High-precision Gemini 4 Neon model (subject to account quota tier).",
        input_limit=1_048_576,
        output_limit=65_536,
    ),
    ModelInfo(
        model_id="gemini-4-carbon",
        label="Gemini 4 Carbon",
        tier="Flagship",
        description="Flagship Gemini 4 Carbon model (subject to account quota tier).",
        input_limit=1_048_576,
        output_limit=32_768,
    ),
)

ALLOWED_MODEL_IDS: set[str] = {m.id for m in SUPPORTED_GEMINI_MODELS}


class Settings(BaseSettings):
    """Typed environment settings for NOVA AI."""

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    nova_env: Literal["development", "test", "production"] = Field(
        default="development", alias="NOVA_ENV"
    )
    nova_app_name: str = Field(default="NOVA AI", alias="NOVA_APP_NAME")
    nova_version: str = Field(default="1.0.0", alias="NOVA_VERSION")
    nova_host: str = Field(default="127.0.0.1", alias="NOVA_HOST")
    nova_port: int = Field(default=8000, alias="NOVA_PORT")
    nova_log_level: str = Field(default="INFO", alias="NOVA_LOG_LEVEL")

    nova_allowed_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="NOVA_ALLOWED_ORIGINS",
    )
    nova_rate_limit_per_minute: int = Field(default=60, alias="NOVA_RATE_LIMIT_PER_MINUTE")
    nova_max_request_bytes: int = Field(default=10_485_760, alias="NOVA_MAX_REQUEST_BYTES")

    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    nova_default_model: str = Field(default="gemini-3.8-flash", alias="NOVA_DEFAULT_MODEL")
    nova_embedding_model: str = Field(
        default="gemini-embedding-001", alias="NOVA_EMBEDDING_MODEL"
    )
    nova_max_output_tokens: int = Field(default=4096, alias="NOVA_MAX_OUTPUT_TOKENS")
    nova_request_timeout_seconds: int = Field(default=60, alias="NOVA_REQUEST_TIMEOUT_SECONDS")

    nova_sqlite_path: str = Field(
        default=str(BACKEND_DIR / "data" / "nova_local.db"),
        alias="NOVA_SQLITE_PATH",
    )

    firebase_project_id: str | None = Field(default=None, alias="FIREBASE_PROJECT_ID")
    google_application_credentials: str | None = Field(
        default=None, alias="GOOGLE_APPLICATION_CREDENTIALS"
    )
    firebase_auth_emulator_host: str | None = Field(
        default=None, alias="FIREBASE_AUTH_EMULATOR_HOST"
    )
    firestore_emulator_host: str | None = Field(default=None, alias="FIRESTORE_EMULATOR_HOST")
    nova_auth_required: bool = Field(default=False, alias="NOVA_AUTH_REQUIRED")
    nova_allowed_user_emails: str = Field(default="", alias="NOVA_ALLOWED_USER_EMAILS")
    nova_companion_url: str | None = Field(
        default="http://127.0.0.1:8765", alias="NOVA_COMPANION_URL"
    )
    nova_companion_token: str | None = Field(default=None, alias="NOVA_COMPANION_TOKEN")
    ollama_base_url: str = Field(
        default="http://127.0.0.1:11434", alias="OLLAMA_BASE_URL"
    )
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")

    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.nova_allowed_origins.split(",") if o.strip()]

    @property
    def allowed_user_emails_set(self) -> set[str]:
        return {
            e.strip().lower() for e in self.nova_allowed_user_emails.split(",") if e.strip()
        }

    @property
    def firebase_configured(self) -> bool:
        return bool(
            self.firebase_project_id
            and (
                self.google_application_credentials
                or self.firebase_auth_emulator_host
                or self.firestore_emulator_host
            )
        )

    @property
    def effective_gemini_api_key(self) -> str | None:
        if self.gemini_api_key and self.gemini_api_key.strip():
            return self.gemini_api_key.strip()
        return None

    @property
    def gemini_key_source(self) -> str | None:
        if self.gemini_api_key and self.gemini_api_key.strip():
            return "GEMINI_API_KEY"
        return None

    @property
    def resolved_sqlite_path(self) -> Path:
        raw = Path(self.nova_sqlite_path)
        if raw.is_absolute():
            return raw
        return (BACKEND_DIR / raw).resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
