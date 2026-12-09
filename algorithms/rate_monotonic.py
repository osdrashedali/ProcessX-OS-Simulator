"""Rate Monotonic Scheduling: fixed priorities, shorter period = higher priority."""
from __future__ import annotations

from math import ceil
from typing import List

from algorithms.scheduling_common import simulate
from algorithms.realtime_common import generate_jobs, taskset_utilization, relative_deadline
from core.process_model import Process, validate_unique

NAME = "Rate Monotonic"
DESCRIPTION = ("Static-priority: the task with the shortest period always has the highest priority. "
               "Simple and predictable but not optimal - may miss deadlines even when utilization < 100%.")

EDF_VS_RMS = (
    "EDF vs RMS\n"
    "- Priority: EDF is dynamic (nearest absolute deadline wins, can change per job); RMS is static (shortest period, fixed).\n"
    "- Schedulability: EDF can use 100% of the CPU (U <= 1). RMS only guarantees U <= n(2^(1/n) - 1), about 69% for many tasks; "
    "above that bound it needs exact response-time analysis.\n"
    "- Overload: under EDF a miss can cascade across tasks; under RMS low-priority (long-period) tasks fail first.\n"
    "- Cost: RMS is easier to implement and analyse; EDF needs deadline tracking and more context switches."
)


def liu_layland_bound(n: int) -> float:
    return n * (2 ** (1.0 / n) - 1) if n else 1.0


def response_times(tasks: List[Process]) -> dict:
    """Exact worst-case response time analysis (synchronous release)."""
    order = sorted(tasks, key=lambda t: t.period)        # stable: ties keep input order
    out = {}
    for i, t in enumerate(order):
        r = t.burst
        deadline = relative_deadline(t)
        while True:
            nxt = t.burst + sum(ceil(r / h.period) * h.burst for h in order[:i])
            if nxt == r or nxt > deadline:
                r = nxt
                break
            r = nxt
        out[t.pid] = {"response": r, "deadline": deadline, "ok": r <= deadline}
    return out


def schedulability(tasks: List[Process]) -> dict:
    u = taskset_utilization(tasks)
    bound = liu_layland_bound(len(tasks))
    rta = response_times(tasks)
    return {"utilization": u, "bound": bound, "passes_bound": u <= bound,
            "schedulable": all(v["ok"] for v in rta.values()), "response_times": rta,
            "priority_order": [t.pid for t in sorted(tasks, key=lambda t: t.period)]}


def schedule(tasks: List[Process], horizon: int | None = None):
    validate_unique(tasks, realtime=True)
    jobs = generate_jobs(tasks, horizon)
    result = simulate(jobs, "rms")
    result.analysis = schedulability(tasks)
    return result
