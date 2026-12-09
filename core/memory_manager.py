"""Application-wide simulated-memory accounting shared by every module.

Everything here is SIMULATED memory (KB).  It is never read from, or compared to, the
real Windows RAM figures shown by the optional host monitor."""
from __future__ import annotations

from typing import Dict, Optional

from algorithms.memory_allocation import MemoryAllocator


class MemoryManager:
    def __init__(self, total_kb: int = 1024, strategy: str = "first_fit"):
        self.total_kb = total_kb
        self.allocator = MemoryAllocator(total_kb, "variable", strategy=strategy)
        self.virtual: Optional[dict] = None     # last virtual-memory run summary

    def reset(self, total_kb: Optional[int] = None, strategy: Optional[str] = None) -> None:
        self.total_kb = total_kb or self.total_kb
        self.allocator = MemoryAllocator(self.total_kb, "variable",
                                         strategy=strategy or self.allocator.strategy)

    def usage_by_process(self) -> Dict[str, int]:
        return self.allocator.usage_by_process()

    def snapshot(self) -> dict:
        s = self.allocator.stats()
        s["strategy"] = self.allocator.strategy
        s["by_process"] = self.usage_by_process()
        s["virtual"] = self.virtual
        return s


def host_memory_info() -> Optional[dict]:
    """REAL host RAM in MB (Windows via ctypes).  Returns None where unavailable."""
    try:
        import ctypes

        class MEMSTAT(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MEMSTAT()
        m.dwLength = ctypes.sizeof(MEMSTAT)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):    # type: ignore[attr-defined]
            return None
        return {"total_mb": m.ullTotalPhys // 2**20, "available_mb": m.ullAvailPhys // 2**20,
                "load_percent": m.dwMemoryLoad}
    except Exception:
        return None
