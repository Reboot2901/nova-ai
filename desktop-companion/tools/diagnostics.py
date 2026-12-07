"""Safe, narrowly-defined system diagnostics (zero arbitrary shell commands)."""

from __future__ import annotations

import socket

from monitoring.telemetry import collect_system_telemetry


def _check_internet_connectivity() -> dict:
    try:
        sock = socket.create_connection(("1.1.1.1", 443), timeout=2.0)
        sock.close()
        return {"online": True, "probe": "TCP 1.1.1.1:443", "detail": "Internet reachable"}
    except OSError:
        return {
            "online": False,
            "probe": "TCP 1.1.1.1:443",
            "detail": "Unable to reach 1.1.1.1:443",
        }


def run_safe_diagnostics() -> dict:
    """Analyze real CPU, RAM, Disk, and network measurements and emit safe recommendations."""
    telemetry = collect_system_telemetry()
    connectivity = _check_internet_connectivity()
    findings: list[dict] = []

    cpu = telemetry["cpu"]["percent"]
    if cpu >= 85.0:
        findings.append(
            {
                "severity": "warning",
                "category": "CPU",
                "summary": f"High CPU utilisation detected ({cpu}%).",
                "recommendation": "Review top processes and close unnecessary background apps.",
            }
        )

    mem = telemetry["memory"]["percent"]
    if mem >= 85.0:
        findings.append(
            {
                "severity": "warning",
                "category": "Memory",
                "summary": f"High RAM utilisation detected ({mem}%).",
                "recommendation": (
                    f"Only {telemetry['memory']['available_gb']} GB RAM available; "
                    "close memory-heavy browser tabs or IDEs."
                ),
            }
        )

    for disk in telemetry["disks"]:
        if disk["percent"] >= 90.0:
            findings.append(
                {
                    "severity": "critical",
                    "category": "Storage",
                    "summary": (
                        f"Low disk space on {disk['mountpoint']} ({disk['free_gb']} GB free)."
                    ),
                    "recommendation": "Clear temporary files or archive large downloads.",
                }
            )

    if not connectivity["online"]:
        findings.append(
            {
                "severity": "warning",
                "category": "Network",
                "summary": "Basic external network connectivity probe failed.",
                "recommendation": "Check Wi-Fi/Ethernet adapter, router, or VPN settings.",
            }
        )

    if not findings:
        findings.append(
            {
                "severity": "ok",
                "category": "Health",
                "summary": (
                    "CPU, RAM, storage, and basic network connectivity are healthy."
                ),
                "recommendation": "No immediate remediation required.",
            }
        )

    return {
        "captured_at": telemetry["captured_at"],
        "connectivity": connectivity,
        "findings": findings,
        "top_memory_processes": telemetry["top_processes"][:5],
    }
