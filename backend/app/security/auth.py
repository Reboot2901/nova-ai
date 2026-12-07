"""Server-side authentication & Firebase Admin ID token verification (Phase 3)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request

from app.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AuthenticatedUser:
    uid: str
    email: str | None
    display_name: str
    auth_mode: str  # "firebase" | "local_dev"
    mfa_enrolled: bool = False


class AuthService:
    """Validates Firebase ID tokens and enforces the authorised account allowlist."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._firebase_app = None
        self._firebase_ready = False
        self._init_error: str | None = None
        self._try_init_firebase()

    def _try_init_firebase(self) -> None:
        if not self.settings.firebase_configured:
            return
        try:
            import firebase_admin
            from firebase_admin import credentials

            if firebase_admin._apps:
                self._firebase_app = firebase_admin.get_app()
            elif self.settings.google_application_credentials:
                cred = credentials.Certificate(self.settings.google_application_credentials)
                self._firebase_app = firebase_admin.initialize_app(
                    cred, {"projectId": self.settings.firebase_project_id}
                )
            else:
                # Works with Firebase Auth Emulator or Application Default Credentials
                self._firebase_app = firebase_admin.initialize_app(
                    options={"projectId": self.settings.firebase_project_id}
                )
            self._firebase_ready = True
            logger.info(
                "Firebase Admin initialised for project %s",
                self.settings.firebase_project_id,
            )
        except Exception as exc:
            self._init_error = f"{type(exc).__name__}: {exc}"
            self._firebase_ready = False
            logger.warning("Firebase Admin unavailable: %s", self._init_error)

    @property
    def is_firebase_enforced(self) -> bool:
        return bool(self.settings.nova_auth_required or self._firebase_ready)

    @property
    def is_firebase_ready(self) -> bool:
        return self._firebase_ready

    @property
    def init_error(self) -> str | None:
        return self._init_error

    def verify_bearer_token(self, token: str) -> dict:
        """Verify Firebase ID token server-side via Firebase Admin SDK."""
        if not self._firebase_ready:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "AUTH_PROVIDER_UNAVAILABLE",
                    "message": (
                        "Firebase Authentication is required but Firebase Admin SDK is not "
                        "initialised. Check FIREBASE_PROJECT_ID and credentials."
                    ),
                },
            )
        try:
            from firebase_admin import auth as fb_auth

            return fb_auth.verify_id_token(token, app=self._firebase_app, check_revoked=False)
        except Exception as exc:
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "INVALID_AUTH_TOKEN",
                    "message": "Invalid or expired Firebase ID token. Please sign in again.",
                },
            ) from exc

    def authenticate_request(self, request: Request) -> AuthenticatedUser:
        """Resolve the authenticated user or reject unauthorised requests."""
        auth_header = request.headers.get("authorization") or ""
        token: str | None = None
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()

        if not self.is_firebase_enforced:
            # Local single-user loopback dev mode (Firebase unconfigured)
            return AuthenticatedUser(
                uid="local_operator",
                email="local@nova.dev",
                display_name="Local Operator",
                auth_mode="local_dev",
            )

        if not token:
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "UNAUTHENTICATED",
                    "message": "Authentication required. Provide a valid Firebase Bearer token.",
                },
            )

        claims = self.verify_bearer_token(token)
        uid = str(claims.get("uid") or claims.get("sub") or "").strip()
        email = (claims.get("email") or "").strip().lower() or None
        name = str(claims.get("name") or email or "NOVA User")

        if not uid:
            raise HTTPException(
                status_code=401,
                detail={"code": "INVALID_AUTH_TOKEN", "message": "Token missing subject UID."},
            )

        allowlist = self.settings.allowed_user_emails_set
        if allowlist and (not email or email not in allowlist):
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "FORBIDDEN_ACCOUNT",
                    "message": (
                        "This account is not on NOVA's authorised single-user allowlist "
                        "(NOVA_ALLOWED_USER_EMAILS)."
                    ),
                },
            )

        firebase_claim = claims.get("firebase") or {}
        mfa_enrolled = bool(firebase_claim.get("sign_in_second_factor"))
        return AuthenticatedUser(
            uid=uid,
            email=email,
            display_name=name,
            auth_mode="firebase",
            mfa_enrolled=mfa_enrolled,
        )


def get_auth_service(request: Request) -> AuthService:
    return request.app.state.auth


def get_current_user(
    request: Request,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthenticatedUser:
    return auth_service.authenticate_request(request)
