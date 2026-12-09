"""Earliest Deadline First for periodic real-time tasks."""
from __future__ import annotations

from typing import List

from algorithms.scheduling_common import simulate
from algorithms.realtime_common import generate_jobs, taskset_utilization, relative_deadline
from core.process_model import Process, validate_unique

NAME = "EDF"
DESCRIPTION = ("Dynamic-priority: the job with the nearest ABSOLUTE deadline always runs. "
               "Optimal on one CPU - schedules any task set whose utilization is <= 100% (deadline = period).")


def feasibility(tasks: List[Process]) -> dict:
    u = taskset_utilization(tasks)
    implicit = all(relative_deadline(t) == t.period for t in tasks)
    density = sum(t.burst / min(relative_deadline(t), t.period) for t in tasks)
    if implicit:
        ok, rule = u <= 1.0 + 1e-12, "U <= 1 (necessary and sufficient when deadline = period)"
    else:
        ok, rule = density <= 1.0 + 1e-12, "density <= 1 (sufficient test; deadlines shorter than periods)"
    return {"utilization": u, "density": density, "feasible": ok, "test": rule}


def schedule(tasks: List[Process], horizon: int | None = None):
    validate_unique(tasks, realtime=True)
    jobs = generate_jobs(tasks, horizon)
    result = simulate(jobs, "edf")
    result.analysis = feasibility(tasks)
    return result
