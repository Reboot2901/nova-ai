"""Genuine Windows/OS hardware telemetry using psutil (zero fabricated metrics)."""

from __future__ import annotations

import platform
import shutil
import subprocess
import time
from datetime import UTC, datetime

import psutil


def _probe_nvidia_gpu() -> dict | None:
    """Query nvidia-smi if available; returns None honestly when unavailable."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.check_output(
            [
                exe,
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            timeout=2.5,
            text=True,
        ).strip()
        if not out:
            return None
        first = [part.strip() for part in out.splitlines()[0].split(",")]
        if len(first) < 5:
            return None
        return {
            "name": first[0],
            "utilization_percent": float(first[1]),
            "memory_used_mb": float(first[2]),
            "memory_total_mb": float(first[3]),
            "temperature_c": float(first[4]),
        }
    except Exception:
        return None


def _probe_cpu_temperature() -> float | None:
    """Return real CPU temperature if OS exposes sensors, otherwise None."""
    fn = getattr(psutil, "sensors_temperatures", None)
    if not callable(fn):
        return None
    try:
        temps = fn() or {}
        for entries in temps.values():
            if entries and getattr(entries[0], "current", None) is not None:
                return round(float(entries[0].current), 1)
    except Exception:
        pass
    return None


def collect_system_telemetry() -> dict:
    """Collect live CPU, RAM, Disk, Battery, Network, Uptime, Processes, OS, and optional GPU."""
    cpu_percent = round(float(psutil.cpu_percent(interval=0.15)), 1)
    cpu_per_core = [round(float(c), 1) for c in psutil.cpu_percent(interval=None, percpu=True)]
    vm = psutil.virtual_memory()
    net = psutil.net_io_counters()
    boot_ts = psutil.boot_time()
    uptime_seconds = max(0, int(time.time() - boot_ts))

    disks: list[dict] = []
    for part in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(part.mountpoint)
            disks.append(
                {
                    "device": part.device,
                    "mountpoint": part.mountpoint,
                    "fstype": part.fstype,
                    "total_gb": round(usage.total / (1024**3), 2),
                    "used_gb": round(usage.used / (1024**3), 2),
                    "free_gb": round(usage.free / (1024**3), 2),
                    "percent": round(float(usage.percent), 1),
                }
            )
        except (PermissionError, OSError):
            continue

    battery_info = None
    try:
        batt = psutil.sensors_battery()
        if batt is not None:
            battery_info = {
                "percent": round(float(batt.percent), 1),
                "power_plugged": bool(batt.power_plugged),
                "secs_left": None if batt.secsleft in (-1, -2) else int(batt.secsleft),
            }
    except Exception:
        battery_info = None

    processes: list[dict] = []
    for proc in psutil.process_iter(attrs=["pid", "name", "memory_percent", "status"]):
        try:
            info = proc.info
            mem_pct = round(float(info.get("memory_percent") or 0.0), 2)
            processes.append(
                {
                    "pid": int(info["pid"]),
                    "name": str(info.get("name") or "unknown"),
                    "memory_percent": mem_pct,
                    "status": str(info.get("status") or "unknown"),
                }
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    processes.sort(key=lambda p: p["memory_percent"], reverse=True)

    return {
        "captured_at": datetime.now(UTC).isoformat(),
        "os": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "hostname": platform.node(),
            "cpu_cores_logical": psutil.cpu_count(logical=True),
            "cpu_cores_physical": psutil.cpu_count(logical=False),
        },
        "uptime_seconds": uptime_seconds,
        "cpu": {
            "percent": cpu_percent,
            "per_core": cpu_per_core,
            "temperature_c": _probe_cpu_temperature(),
        },
        "memory": {
            "total_gb": round(vm.total / (1024**3), 2),
            "used_gb": round(vm.used / (1024**3), 2),
            "available_gb": round(vm.available / (1024**3), 2),
            "percent": round(float(vm.percent), 1),
        },
        "disks": disks,
        "battery": battery_info,
        "network": {
            "bytes_sent_mb": round(net.bytes_sent / (1024**2), 2),
            "bytes_recv_mb": round(net.bytes_recv / (1024**2), 2),
            "packets_sent": int(net.packets_sent),
            "packets_recv": int(net.packets_recv),
        },
        "gpu": _probe_nvidia_gpu(),
        "top_processes": processes[:12],
    }
