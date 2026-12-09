"""Derives every scheduling metric from the execution timeline.

Metrics are computed *from the segments* so the Gantt chart and the numbers can
never disagree.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class Segment:
    """A contiguous slice of CPU time.  pid is None for CPU idle time."""
    pid: Optional[str]
    start: int
    end: int
    group: Optional[str] = None   # task id for periodic jobs (colouring)

    @property
    def duration(self) -> int:
        return self.end - self.start

    @property
    def is_idle(self) -> bool:
        return self.pid is None


@dataclass
class JobMetrics:
    pid: str
    name: str
    arrival: int
    burst: int
    first_start: int
    completion: int
    turnaround: int
    waiting: int
    response: int
    deadline: Optional[int] = None        # absolute deadline
    missed: bool = False
    group: Optional[str] = None


def merge_segments(segments: List[Segment]) -> List[Segment]:
    merged: List[Segment] = []
    for s in segments:
        if merged and merged[-1].pid == s.pid and merged[-1].end == s.start:
            merged[-1].end = s.end
        else:
            merged.append(Segment(s.pid, s.start, s.end, s.group))
    return merged


def count_context_switches(segments: List[Segment]) -> int:
    """Times the CPU is handed to a different process than the one that ran last.
    The very first dispatch is not a switch; idle gaps are ignored."""
    last = None
    switches = 0
    for s in segments:
        if s.is_idle:
            continue
        if last is not None and s.pid != last:
            switches += 1
        last = s.pid
    return switches


def compute_metrics(jobs, segments: List[Segment]) -> List[JobMetrics]:
    first: Dict[str, int] = {}
    done: Dict[str, int] = {}
    for s in segments:
        if s.is_idle:
            continue
        first.setdefault(s.pid, s.start)
        done[s.pid] = s.end
    out = []
    for j in jobs:
        completion = done[j.pid]
        tat = completion - j.arrival
        out.append(JobMetrics(
            pid=j.pid, name=j.name, arrival=j.arrival, burst=j.burst,
            first_start=first[j.pid], completion=completion, turnaround=tat,
            waiting=tat - j.burst, response=first[j.pid] - j.arrival,
            deadline=j.deadline,
            missed=(j.deadline is not None and completion > j.deadline),
            group=j.group))
    return out


def summarize(metrics: List[JobMetrics], segments: List[Segment]) -> dict:
    n = len(metrics)
    end = max((s.end for s in segments), default=0)
    busy = sum(s.duration for s in segments if not s.is_idle)
    return {
        "jobs": n,
        "total_time": end,
        "busy_time": busy,
        "idle_time": end - busy,
        "avg_waiting": sum(m.waiting for m in metrics) / n if n else 0.0,
        "avg_turnaround": sum(m.turnaround for m in metrics) / n if n else 0.0,
        "avg_response": sum(m.response for m in metrics) / n if n else 0.0,
        "cpu_utilization": (busy / end * 100.0) if end else 0.0,
        "throughput": (n / end) if end else 0.0,
        "context_switches": count_context_switches(segments),
        "deadline_misses": sum(1 for m in metrics if m.missed),
    }
