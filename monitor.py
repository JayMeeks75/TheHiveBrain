"""Host measurements, sampled by one background task."""
import ctypes
from ctypes import wintypes
import os
import shutil
import subprocess
import time

from retrieval import api


class MemoryStatus(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
        (name, ctypes.c_ulonglong) for name in
        ("total", "available", "page_total", "page_free", "virtual_total", "virtual_free", "extended")
    ]


def memory():
    if os.name != "nt":
        return None
    state = MemoryStatus()
    state.length = ctypes.sizeof(state)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
        return None
    return {"total_bytes": state.total, "available_bytes": state.available,
            "percent": round(100 * (state.total - state.available) / state.total, 1)}


class Monitor:
    def __init__(self, library):
        self.library = library
        self.cpu_previous = None
        self.latest = {}
        self.heartbeats = {}

    def cpu(self):
        if os.name != "nt":
            return None
        idle, kernel, user = (wintypes.FILETIME() for _ in range(3))
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return None
        off, system, active = [entry.dwHighDateTime << 32 | entry.dwLowDateTime for entry in (idle, kernel, user)]
        previous, self.cpu_previous = self.cpu_previous, (off, system + active)
        if previous is None or system + active == previous[1]:
            return None
        return round(100 * (1 - (off - previous[0]) / (system + active - previous[1])), 1)

    def sample(self):
        disk = shutil.disk_usage(self.library.root)
        backup = self.library.backup_root / "backup-1.sqlite3"
        gpu = None
        nvidia = shutil.which("nvidia-smi")
        if nvidia:
            try:
                result = subprocess.run(
                    [nvidia, "--query-gpu=name,utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=3, check=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                gpu = []
                for line in result.stdout.splitlines():
                    name, usage, used, total = (value.strip() for value in line.rsplit(",", 3))
                    gpu.append({"name": name, "percent": int(usage) if usage.isdecimal() else None,
                                "vram_used_mib": int(used) if used.isdecimal() else None,
                                "vram_total_mib": int(total) if total.isdecimal() else None})
            except (OSError, subprocess.SubprocessError, ValueError):
                pass
        try:
            tags = api("tags")
            ollama = {"available": True, "models": [entry["name"] for entry in tags["models"]]}
        except (OSError, ValueError, TypeError, KeyError):
            ollama = {"available": False, "models": []}
        self.latest = {"sampled_at": time.time(), "cpu_percent": self.cpu(), "ram": memory(), "gpu": gpu,
                       "disk": {"total_bytes": disk.total, "used_bytes": disk.used, "free_bytes": disk.free},
                       "ollama": ollama, "backup": {"path": str(backup), "error": self.library.backup_error,
                       "last_snapshot": backup.stat().st_mtime if backup.exists() else None}}
