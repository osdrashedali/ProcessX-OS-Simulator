"""Tick-based CPU scheduling engine shared by every scheduling algorithm.

All times are integers.  The engine advances one time unit per tick, which makes
the execution trace (used by the live simulator) and the Gantt segments
(used for metrics) the *same* data, so they cannot drift apart.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import gcd
from typing import Dict, List, Optional

from core.performance_calculator import (Segment, JobMetrics, compute_metrics,
                                         merge_segments, summarize)
from core.process_model import Process, ValidationError, validate_unique

PREEMPTIVE = {"srtf", "priority_p", "edf", "rms"}
ALGORITHM_LABELS = {
    "fcfs": "FCFS", "sjf": "SJF (Non-Preemptive)", "srtf": "SRTF (Preemptive SJF)",
    "rr": "Round Robin", "priority_np": "Priority (Non-Preemptive)",
    "priority_p": "Priority (Preemptive)", "edf": "EDF", "rms": "Rate Monotonic",
}
MAX_TICKS = 200_000


@dataclass
class Job:
    pid: str
    name: str
    arrival: int
    burst: int
    priority: int = 0
    period: Optional[int] = None
    deadline: Optional[int] = None      # ABSOLUTE deadline
    group: Optional[str] = None
    seq: int = 0


@dataclass
class TickState:
    """Snapshot of the system at the *start* of time unit ``time``."""
    time: int
    running: Optional[str]
    ready: List[str]
    remaining: Dict[str, int]
    waiting: List[str]          # jobs that have not arrived yet
    completed: List[str]
    events: List[str]


@dataclass
class ScheduleResult:
    algorithm: str
    label: str
    segments: List[Segment]
    metrics: List[JobMetrics]
    summary: dict
    trace: List[TickState]
    quantum: Optional[int] = None
    analysis: dict = field(default_factory=dict)


def jobs_from_processes(processes: List[Process]) -> List[Job]:
    validate_unique(processes)
    return [Job(p.pid, p.name, p.arrival, p.burst, p.priority, seq=i)
            for i, p in enumerate(processes)]


def _primary(algo: str, job: Job, remaining: Dict[str, int]):
    if algo == "sjf":
        return job.burst
    if algo == "srtf":
        return remaining[job.pid]
    if algo in ("priority_np", "priority_p"):
        return job.priority
    if algo == "edf":
        return job.deadline
    if algo == "rms":
        return job.period
    return 0                                # fcfs / rr: arrival order only


def simulate(jobs: List[Job], algo: str, quantum: Optional[int] = None) -> ScheduleResult:
    if algo not in ALGORITHM_LABELS:
        raise ValidationError(f"Unknown algorithm '{algo}'.")
    if algo == "rr" and (quantum is None or quantum <= 0):
        raise ValidationError("Round Robin needs a time quantum greater than zero.")
    if not jobs:
        raise ValidationError("Add at least one process first.")

    n = len(jobs)
    pending = sorted(jobs, key=lambda j: (j.arrival, j.seq))
    remaining = {j.pid: j.burst for j in jobs}
    by_pid = {j.pid: j for j in jobs}
    idx = 0
    ready: List[Job] = []
    current: Optional[Job] = None
    slice_used = 0
    completed: List[str] = []
    raw: List[Segment] = []
    trace: List[TickState] = []
    t = 0
    carry: List[str] = []      # completion notes shown on the next snapshot

    def key(j: Job):
        return (_primary(algo, j, remaining), 0 if j is current else 1, j.arrival, j.seq)

    while len(completed) < n:
        if t > MAX_TICKS:
            raise ValidationError("Simulation too long (over 200,000 time units).")
        events: List[str] = carry[:]
        carry.clear()
        while idx < n and pending[idx].arrival <= t:
            ready.append(pending[idx])
            events.append(f"{pending[idx].pid} arrived")
            idx += 1

        if algo == "rr" and current is not None and slice_used >= quantum:
            events.append(f"{current.pid} quantum expired")
            ready.append(current)
            current = None

        if algo in PREEMPTIVE:
            cands = ready + ([current] if current else [])
            if cands:
                best = min(cands, key=key)
                if best is not current:
                    if current is not None:
                        ready.append(current)
                        events.append(f"{current.pid} preempted by {best.pid}")
                    ready.remove(best)
                    current = best
                    slice_used = 0
                    events.append(f"{best.pid} dispatched")
        elif current is None and ready:
            pick = ready[0] if algo in ("fcfs", "rr") else min(ready, key=key)
            ready.remove(pick)
            current, slice_used = pick, 0
            events.append(f"{pick.pid} dispatched")

        if algo in ("fcfs", "rr"):
            shown = [j.pid for j in ready]
        else:
            shown = [j.pid for j in sorted(ready, key=key)]
        trace.append(TickState(t, current.pid if current else None, shown,
                               dict(remaining), [j.pid for j in pending[idx:]],
                               list(completed), events))

        if current is None:
            raw.append(Segment(None, t, t + 1))
        else:
            raw.append(Segment(current.pid, t, t + 1, current.group))
            remaining[current.pid] -= 1
            slice_used += 1
            if remaining[current.pid] == 0:
                completed.append(current.pid)
                carry.append(f"{current.pid} completed")
                current = None
                slice_used = 0
        t += 1

    # final snapshot
    trace.append(TickState(t, None, [], dict(remaining), [], list(completed),
                           carry[:]))
    segments = merge_segments(raw)
    metrics = compute_metrics(sorted(jobs, key=lambda j: j.seq), segments)
    return ScheduleResult(algo, ALGORITHM_LABELS[algo], segments, metrics,
                          summarize(metrics, segments), trace,
                          quantum if algo == "rr" else None)
