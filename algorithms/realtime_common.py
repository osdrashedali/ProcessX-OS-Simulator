"""Helpers for periodic task sets (EDF / RMS)."""
from __future__ import annotations

from math import gcd
from typing import List, Optional

from algorithms.scheduling_common import Job
from core.process_model import Process, ValidationError

MAX_HORIZON = 5000


def relative_deadline(t: Process) -> int:
    return t.deadline if t.deadline else t.period


def lcm(a: int, b: int) -> int:
    return a * b // gcd(a, b)


def hyperperiod(tasks: List[Process]) -> int:
    h = 1
    for t in tasks:
        h = lcm(h, t.period)
    return h


def taskset_utilization(tasks: List[Process]) -> float:
    return sum(t.burst / t.period for t in tasks)


def generate_jobs(tasks: List[Process], horizon: Optional[int] = None) -> List[Job]:
    """Release every job of every task before ``horizon`` (default: one hyperperiod
    after the latest phase).  Job ids look like ``T1#0``, ``T1#1`` ..."""
    if horizon is None:
        horizon = hyperperiod(tasks) + max((t.arrival for t in tasks), default=0)
    if horizon > MAX_HORIZON:
        raise ValidationError(f"Hyperperiod {horizon} is too large to simulate (max {MAX_HORIZON}). "
                              "Choose periods with a smaller least common multiple.")
    jobs: List[Job] = []
    seq = 0
    for t in tasks:
        k, release = 0, t.arrival
        while release < horizon:
            jobs.append(Job(pid=f"{t.pid}#{k}", name=t.name, arrival=release, burst=t.burst,
                            priority=t.priority, period=t.period,
                            deadline=release + relative_deadline(t), group=t.pid, seq=seq))
            seq += 1
            k += 1
            release += t.period
    return jobs
