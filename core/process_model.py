"""Process data model shared by the scheduling engine, UI and database."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


class ValidationError(ValueError):
    """Raised when user supplied process data is invalid."""


@dataclass
class Process:
    pid: str
    name: str = ""
    arrival: int = 0
    burst: int = 1
    priority: int = 0            # smaller number = higher priority
    deadline: Optional[int] = None   # relative deadline (real-time tasks)
    period: Optional[int] = None     # period (real-time tasks)
    memory: int = 0              # KB of simulated memory
    status: str = "New"          # New / Ready / Running / Waiting / Suspended / Completed / Terminated
    remaining: int = field(default=-1)

    def __post_init__(self) -> None:
        if not self.name:
            self.name = self.pid
        if self.remaining < 0:
            self.remaining = self.burst

    def validate(self, realtime: bool = False) -> None:
        if not str(self.pid).strip():
            raise ValidationError("Process ID cannot be empty.")
        for label, value in (("Arrival time", self.arrival), ("Burst time", self.burst),
                             ("Priority", self.priority), ("Memory", self.memory)):
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValidationError(f"{label} of {self.pid} must be an integer.")
        if self.arrival < 0:
            raise ValidationError(f"Arrival time of {self.pid} cannot be negative.")
        if self.burst <= 0:
            raise ValidationError(f"Burst time of {self.pid} must be greater than zero.")
        if self.memory < 0:
            raise ValidationError(f"Memory requirement of {self.pid} cannot be negative.")
        if realtime:
            if self.period is None or self.period <= 0:
                raise ValidationError(f"Task {self.pid} needs a positive period.")
            if self.burst > self.period:
                raise ValidationError(f"Task {self.pid}: execution time exceeds its period.")
            if self.deadline is not None and self.deadline <= 0:
                raise ValidationError(f"Task {self.pid}: relative deadline must be positive.")

    def to_dict(self) -> dict:
        return {"pid": self.pid, "name": self.name, "arrival": self.arrival,
                "burst": self.burst, "priority": self.priority, "deadline": self.deadline,
                "period": self.period, "memory": self.memory, "status": self.status}

    @classmethod
    def from_dict(cls, d: dict) -> "Process":
        return cls(pid=d["pid"], name=d.get("name") or d["pid"], arrival=int(d.get("arrival", 0)),
                   burst=int(d.get("burst", 1)), priority=int(d.get("priority", 0)),
                   deadline=d.get("deadline"), period=d.get("period"),
                   memory=int(d.get("memory", 0)), status=d.get("status", "New"))


def validate_unique(processes: List[Process], realtime: bool = False) -> None:
    if not processes:
        raise ValidationError("Add at least one process first.")
    seen = set()
    for p in processes:
        p.validate(realtime)
        if p.pid in seen:
            raise ValidationError(f"Duplicate process ID: {p.pid}")
        seen.add(p.pid)


SAMPLE_PROCESSES = [
    Process("P1", "Browser", 0, 8, 3, memory=220),
    Process("P2", "Editor", 1, 4, 1, memory=120),
    Process("P3", "Compiler", 2, 9, 4, memory=300),
    Process("P4", "Music", 3, 5, 2, memory=90),
    Process("P5", "Backup", 6, 3, 5, memory=60),
]

SAMPLE_REALTIME_TASKS = [
    Process("T1", "Sensor", 0, 1, 1, deadline=4, period=4, memory=16),
    Process("T2", "Control", 0, 2, 2, deadline=6, period=6, memory=32),
    Process("T3", "Logger", 0, 3, 3, deadline=12, period=12, memory=48),
]
