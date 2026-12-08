# NOVA AI V2.0 — Mobility, Device Pairing & Remote Access Guide

## 1. Installable Progressive Web App (PWA)

NOVA AI includes a web app manifest (`frontend/public/manifest.webmanifest`), static shell service worker (`frontend/public/sw.js` — excluding `/api/` routes), and a touch-optimised mobile bottom navigation bar (`Home`, `Chat`, `Voice`, `Auto`, `Devices`, `Tasks`, `Settings`).

- **Android (Chrome / Edge)**: Open your authenticated HTTPS NOVA URL -> Menu -> **Install App / Add to Home Screen**.
- **iOS / iPadOS (Safari)**: Open NOVA URL -> **Share** -> **Add to Home Screen**. Note: iOS Safari requires explicit touch gestures for microphone capture and restricts continuous background wake-word execution.
- **Windows 11 (Edge / Chrome)**: Click the install icon in the address bar.

## 2. Secure Short-Lived Device Pairing

1. Open **Connected Devices** in NOVA (`http://127.0.0.1:5173`).
2. Enter a device name and platform, then click **Generate Short-Lived Pairing Code (5 min)** (`POST /api/v1/devices/pair`).
3. The pairing payload contains **only** `{app, pairing_code, expires_at}` — **zero permanent API keys or session tokens** are ever placed in QR codes.
4. Redeem the single-use code on the target device (`POST /api/v1/devices/verify`). Expired codes fail with `410 PAIRING_CODE_EXPIRED` and reused codes fail with `409 PAIRING_CODE_ALREADY_USED`.
5. If a device is lost or compromised, click **Revoke Access** (`POST /api/v1/devices/revoke`). Subsequent sync or remote actions from that device are immediately rejected (`403 DEVICE_REVOKED`).

## 3. Remote Access Architecture (Zero Public Companion Exposure)

- **Never** expose `desktop-companion` (`127.0.0.1:8765`) directly to the public internet.
- For remote mobile access away from home, use an authenticated private VPN (e.g. WireGuard / Tailscale) or an authenticated private cloud backend with Firebase Authentication + `NOVA_ALLOWED_USER_EMAILS`.
- If your Windows 11 desktop is powered off or the companion is offline, NOVA clearly reports **Desktop Companion: Offline** and disables desktop-dependent commands rather than fabricating results.

## 4. Cross-Device Synchronisation & Offline Safety

- `POST /api/v1/sync/push` enforces unique `idempotency_key` duplicate prevention and detects timestamp conflicts (`conflict` array) instead of silently overwriting newer edits.
- Queued sensitive external actions (`email.send`, `calendar.modify`, `file.delete`, `system.launch`, `workflow.sensitive_execute`) are **never** auto-replayed after offline reconnection — they are marked `skipped_sensitive_requires_revalidation` and require fresh human sign-off in the Approval Centre.
