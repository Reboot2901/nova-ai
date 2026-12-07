"""Specialised domain engines for Phase 6: NOVA Guard, Scholar, Life, Research & Dev."""

from __future__ import annotations

import os
import re
import sqlite3
import threading
import uuid
from pathlib import Path

from app.services.storage import DEFAULT_OWNER_ID, utc_now_iso

# --- NOVA Guard (Defensive SOC & GRC) ---

LOG_RULES: tuple[dict, ...] = (
    {
        "pattern": re.compile(
            r"(?i)(?:4625|failed\s+password|authentication\s+failure|invalid\s+user)"
        ),
        "title": "Failed Authentication / Potential Brute-Force Activity",
        "severity": "high",
        "mitre_id": "T1110",
        "mitre_name": "Brute Force",
        "remediation": (
            "Verify source IP reputation, enforce account lockout/MFA, and review surrounding "
            "successful logins (Event ID 4624)."
        ),
    },
    {
        "pattern": re.compile(
            r"(?i)(?:4672|sudo:\s+.*root|privilege\s+escalat|special\s+privileges)"
        ),
        "title": "Privileged Session / Administrative Escalation Observed",
        "severity": "medium",
        "mitre_id": "T1078",
        "mitre_name": "Valid Accounts",
        "remediation": (
            "Confirm administrative elevation matches an approved change ticket and enforce "
            "just-in-time least privilege."
        ),
    },
    {
        "pattern": re.compile(
            r"(?i)(?:powershell(?:\.exe)?\s+.*-enc|encodedcommand|cmd\.exe\s+/c|bash\s+-i)"
        ),
        "title": "Suspicious Encoded or Interactive Command Execution",
        "severity": "critical",
        "mitre_id": "T1059",
        "mitre_name": "Command and Scripting Interpreter",
        "remediation": (
            "Isolate the host if unauthorised, inspect parent process lineage, and decode the "
            "command in a safe offline sandbox."
        ),
    },
    {
        "pattern": re.compile(r"(?i)(?:firewall\s+(?:deny|block|drop)|port\s+scan|syn\s+flood)"),
        "title": "Firewall Block / Potential Network Reconnaissance",
        "severity": "medium",
        "mitre_id": "T1046",
        "mitre_name": "Network Service Discovery",
        "remediation": (
            "Check whether the source IP is an authorised scanner; block persistent external "
            "scanners at perimeter firewall."
        ),
    },
)

IP_REGEX = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

GRC_CONTROLS: dict[str, list[dict]] = {
    "ISO 27001": [
        {
            "control_id": "A.5.15",
            "title": "Access Control & Least Privilege",
            "keywords": ("access control", "least privilege", "rbac", "allowlist", "mfa"),
            "evidence": "Access review logs, MFA enrollment report, RBAC policy.",
        },
        {
            "control_id": "A.8.15",
            "title": "Logging & Monitoring",
            "keywords": ("audit log", "logging", "siem", "monitoring", "alert"),
            "evidence": "Centralised immutable audit log retention configuration.",
        },
        {
            "control_id": "A.8.24",
            "title": "Use of Cryptography & Secret Management",
            "keywords": ("encrypt", "tls", "https", "secret", "key rotation", "kms"),
            "evidence": "TLS configuration, key rotation register, secret scanning reports.",
        },
        {
            "control_id": "A.5.24",
            "title": "Information Security Incident Management",
            "keywords": ("incident", "response", "triage", "containment", "playbook"),
            "evidence": "Incident response plan and tabletop exercise records.",
        },
    ],
    "SOC 2": [
        {
            "control_id": "CC6.1",
            "title": "Logical Access Security",
            "keywords": ("authentication", "mfa", "token", "access control", "rbac"),
            "evidence": "IdP policy screenshots and backend token verification tests.",
        },
        {
            "control_id": "CC7.2",
            "title": "Anomaly & Security Event Monitoring",
            "keywords": ("monitoring", "anomaly", "log", "alert", "soc"),
            "evidence": "Alerting rules and SOC triage ticket samples.",
        },
        {
            "control_id": "CC8.1",
            "title": "Change Management",
            "keywords": ("change management", "code review", "ci", "testing", "approval"),
            "evidence": "Pull request reviews, CI test logs, deployment approvals.",
        },
    ],
    "CREST": [
        {
            "control_id": "CREST-SOC-1",
            "title": "Structured Alert Triage & Threat Mapping",
            "keywords": ("triage", "mitre", "ioc", "escalation", "playbook"),
            "evidence": "MITRE ATT&CK mapped triage procedures and escalation SLA metrics.",
        },
        {
            "control_id": "CREST-IR-2",
            "title": "Containment & Evidence Preservation",
            "keywords": ("containment", "evidence", "forensic", "audit", "chain of custody"),
            "evidence": "Forensic preservation checklist and incident audit logs.",
        },
    ],
}


def analyze_security_logs(raw_logs: str) -> dict:
    """Defensive SOC triage analyzer mapping log lines to MITRE ATT&CK techniques."""
    lines = [ln.strip() for ln in raw_logs.splitlines() if ln.strip()]
    findings: list[dict] = []
    iocs: set[str] = set()

    for line_no, line in enumerate(lines[:500], start=1):
        for ip in IP_REGEX.findall(line):
            if not ip.startswith(("127.", "0.")):
                iocs.add(ip)
        for rule in LOG_RULES:
            if rule["pattern"].search(line):
                findings.append(
                    {
                        "line": line_no,
                        "severity": rule["severity"],
                        "title": rule["title"],
                        "mitre_id": rule["mitre_id"],
                        "mitre_name": rule["mitre_name"],
                        "excerpt": line[:180],
                        "remediation": rule["remediation"],
                    }
                )

    return {
        "lines_analyzed": len(lines),
        "finding_count": len(findings),
        "findings": findings[:50],
        "extracted_ip_indicators": sorted(iocs)[:30],
        "scope_notice": (
            "Defensive triage analysis only. Validate findings with full endpoint/network context "
            "before taking containment actions."
        ),
    }


def review_grc_policy(policy_text: str, framework: str = "ISO 27001") -> dict:
    """Map user-provided policy text against framework controls and flag potential gaps."""
    fw = framework if framework in GRC_CONTROLS else "ISO 27001"
    lowered = policy_text.lower()
    controls = GRC_CONTROLS[fw]
    mappings: list[dict] = []
    risk_register: list[dict] = []

    for ctrl in controls:
        matched = [kw for kw in ctrl["keywords"] if kw in lowered]
        status = "addressed" if len(matched) >= 2 else ("partial" if len(matched) == 1 else "gap")
        mappings.append(
            {
                "control_id": ctrl["control_id"],
                "title": ctrl["title"],
                "status": status,
                "matched_keywords": matched,
                "evidence_required": ctrl["evidence"],
            }
        )
        if status != "addressed":
            risk_register.append(
                {
                    "risk_id": f"RSK-{ctrl['control_id']}",
                    "control": f"{ctrl['control_id']} — {ctrl['title']}",
                    "likelihood": "Medium",
                    "impact": "High" if status == "gap" else "Medium",
                    "recommended_action": f"Document and verify evidence: {ctrl['evidence']}",
                }
            )

    return {
        "framework": fw,
        "controls_reviewed": len(controls),
        "addressed_count": sum(1 for m in mappings if m["status"] == "addressed"),
        "gap_count": sum(1 for m in mappings if m["status"] == "gap"),
        "mappings": mappings,
        "risk_register": risk_register,
        "disclaimer": (
            "Automated preliminary gap review only. Does not constitute formal certification or "
            "definitive compliance without independent audit evidence."
        ),
    }


# --- NOVA Scholar & NOVA Life Persistence ---

SCHOLAR_TRACKS: tuple[dict, ...] = (
    {
        "id": "ceh",
        "name": "Certified Ethical Hacker (CEH)",
        "modules": [
            "Reconnaissance",
            "Scanning & Enumeration",
            "Vulnerability Analysis",
            "Web App Defense",
            "Incident Handling",
        ],
    },
    {
        "id": "security_plus",
        "name": "CompTIA Security+",
        "modules": [
            "Threats & Mitigations",
            "Security Architecture",
            "Identity & Access Management",
            "SOC Operations",
            "GRC & Risk",
        ],
    },
    {
        "id": "grc",
        "name": "Governance, Risk & Compliance (GRC)",
        "modules": [
            "ISO 27001",
            "SOC 2 Trust Principles",
            "Risk Registers",
            "Control Mapping",
            "Audit Evidence",
        ],
    },
    {
        "id": "python",
        "name": "Python Engineering",
        "modules": [
            "Core Syntax & Types",
            "AsyncIO & FastAPI",
            "Testing with Pytest",
            "Security Hygiene",
            "Packaging",
        ],
    },
    {
        "id": "ai",
        "name": "Artificial Intelligence & Agents",
        "modules": [
            "LLM Prompting",
            "Embeddings & RAG",
            "Tool Calling",
            "LangGraph Orchestration",
            "AI Security",
        ],
    },
    {
        "id": "cyber_fundamentals",
        "name": "Cybersecurity Fundamentals",
        "modules": [
            "CIA Triad",
            "Networking & TCP/IP",
            "Linux & Windows Hardening",
            "Cryptography Basics",
            "Defensive Monitoring",
        ],
    },
)


class ScholarLifeStore:
    """Owner-scoped SQLite store for NOVA Scholar flashcards and NOVA Life habits."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS flashcards (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    track_id TEXT NOT NULL,
                    front TEXT NOT NULL,
                    back TEXT NOT NULL,
                    mastery_level INTEGER NOT NULL DEFAULT 0,
                    review_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS habits (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'wellness',
                    frequency TEXT NOT NULL DEFAULT 'daily',
                    streak INTEGER NOT NULL DEFAULT 0,
                    last_completed_date TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )

    def list_flashcards(
        self, owner_id: str = DEFAULT_OWNER_ID, track_id: str | None = None
    ) -> list[dict]:
        with self._lock, self._connect() as conn:
            if track_id:
                rows = conn.execute(
                    """
                    SELECT * FROM flashcards
                    WHERE owner_id = ? AND track_id = ?
                    ORDER BY mastery_level ASC, created_at DESC;
                    """,
                    (owner_id, track_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM flashcards
                    WHERE owner_id = ?
                    ORDER BY mastery_level ASC, created_at DESC;
                    """,
                    (owner_id,),
                ).fetchall()
        return [dict(r) for r in rows]

    def create_flashcard(self, owner_id: str, track_id: str, front: str, back: str) -> dict:
        fid = uuid.uuid4().hex
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO flashcards (
                    id, owner_id, track_id, front, back, mastery_level, review_count, created_at
                ) VALUES (?, ?, ?, ?, ?, 0, 0, ?);
                """,
                (fid, owner_id, track_id, front[:300], back[:1000], now),
            )
            row = conn.execute("SELECT * FROM flashcards WHERE id = ?;", (fid,)).fetchone()
            assert row is not None
            return dict(row)

    def review_flashcard(self, card_id: str, owner_id: str, remembered: bool) -> dict | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM flashcards WHERE id = ? AND owner_id = ?;",
                (card_id, owner_id),
            ).fetchone()
            if not row:
                return None
            current = int(row["mastery_level"])
            level = min(5, current + 1) if remembered else max(0, current - 1)
            reviews = int(row["review_count"]) + 1
            conn.execute(
                "UPDATE flashcards SET mastery_level = ?, review_count = ? WHERE id = ?;",
                (level, reviews, card_id),
            )
            updated = conn.execute("SELECT * FROM flashcards WHERE id = ?;", (card_id,)).fetchone()
            return dict(updated) if updated else None

    def list_habits(self, owner_id: str = DEFAULT_OWNER_ID) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM habits WHERE owner_id = ? ORDER BY streak DESC, created_at DESC;",
                (owner_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def create_habit(self, owner_id: str, name: str, category: str, frequency: str) -> dict:
        hid = uuid.uuid4().hex
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO habits (
                    id, owner_id, name, category, frequency, streak, last_completed_date, created_at
                ) VALUES (?, ?, ?, ?, ?, 0, NULL, ?);
                """,
                (hid, owner_id, name[:120], category[:40], frequency[:30], now),
            )
            row = conn.execute("SELECT * FROM habits WHERE id = ?;", (hid,)).fetchone()
            assert row is not None
            return dict(row)

    def check_in_habit(self, habit_id: str, owner_id: str, date_iso: str) -> dict | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM habits WHERE id = ? AND owner_id = ?;",
                (habit_id, owner_id),
            ).fetchone()
            if not row:
                return None
            if row["last_completed_date"] == date_iso:
                return dict(row)
            streak = int(row["streak"]) + 1
            conn.execute(
                "UPDATE habits SET streak = ?, last_completed_date = ? WHERE id = ?;",
                (streak, date_iso, habit_id),
            )
            updated = conn.execute("SELECT * FROM habits WHERE id = ?;", (habit_id,)).fetchone()
            return dict(updated) if updated else None

    def delete_habit(self, habit_id: str, owner_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM habits WHERE id = ? AND owner_id = ?;",
                (habit_id, owner_id),
            )
            return cur.rowcount > 0


def get_research_provider_status() -> dict:
    tavily = bool(os.environ.get("TAVILY_API_KEY", "").strip())
    brave = bool(os.environ.get("BRAVE_SEARCH_API_KEY", "").strip())
    return {
        "external_search_configured": tavily or brave,
        "provider": "Tavily" if tavily else ("Brave Search" if brave else "Unconfigured"),
        "note": (
            "Configured web search provider active."
            if (tavily or brave)
            else (
                "No external web search API key configured "
                "(TAVILY_API_KEY / BRAVE_SEARCH_API_KEY). "
                "NOVA Research provides structured analysis clearly labelled as AI reasoning "
                "without fabricating live web citations."
            )
        ),
    }
