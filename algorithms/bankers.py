"""Banker's algorithm: safety check with a step trace, and resource-request handling."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from core.process_model import ValidationError

Matrix = List[List[int]]


@dataclass
class SafetyStep:
    process: int
    need: List[int]
    work_before: List[int]
    work_after: List[int]
    note: str


@dataclass
class SafetyResult:
    safe: bool
    sequence: List[int]
    steps: List[SafetyStep]
    need: Matrix
    stuck: List[int] = field(default_factory=list)   # processes that could never finish


def validate_state(available: List[int], allocation: Matrix, maximum: Matrix) -> None:
    m = len(available)
    if m == 0 or not allocation or len(allocation) != len(maximum):
        raise ValidationError("Allocation and Maximum must have one row per process.")
    for name, mat in (("Allocation", allocation), ("Maximum", maximum)):
        if any(len(r) != m for r in mat):
            raise ValidationError(f"Every {name} row needs {m} resource columns.")
        if any(v < 0 for r in mat for v in r):
            raise ValidationError(f"{name} cannot contain negative values.")
    if any(v < 0 for v in available):
        raise ValidationError("Available cannot contain negative values.")
    for i, (a, mx) in enumerate(zip(allocation, maximum)):
        if any(x > y for x, y in zip(a, mx)):
            raise ValidationError(f"Process P{i}: Allocation exceeds Maximum claim.")


def need_matrix(allocation: Matrix, maximum: Matrix) -> Matrix:
    return [[mx - a for a, mx in zip(ar, mr)] for ar, mr in zip(allocation, maximum)]


def is_safe(available: List[int], allocation: Matrix, maximum: Matrix) -> SafetyResult:
    validate_state(available, allocation, maximum)
    n = len(allocation)
    need = need_matrix(allocation, maximum)
    work = list(available)
    finished = [False] * n
    sequence: List[int] = []
    steps: List[SafetyStep] = []
    i = 0                       # circular scan continues from the last position
    idle_scans = 0
    while len(sequence) < n and idle_scans < n:
        if not finished[i] and all(nd <= w for nd, w in zip(need[i], work)):
            before = list(work)
            work = [w + a for w, a in zip(work, allocation[i])]
            finished[i] = True
            sequence.append(i)
            steps.append(SafetyStep(i, need[i][:], before, list(work),
                                    f"P{i} need {need[i]} <= work {before}: runs, releases {allocation[i]}"))
            idle_scans = 0
        else:
            idle_scans += 1
        i = (i + 1) % n
    stuck = [k for k in range(n) if not finished[k]]
    return SafetyResult(not stuck, sequence if not stuck else sequence, steps, need, stuck)


@dataclass
class RequestResult:
    granted: bool
    reason: str
    safety: Optional[SafetyResult] = None


def request_resources(process: int, request: List[int], available: List[int],
                      allocation: Matrix, maximum: Matrix) -> RequestResult:
    """Resource-request algorithm.  Never mutates its inputs."""
    validate_state(available, allocation, maximum)
    if not 0 <= process < len(allocation):
        raise ValidationError("Unknown process index.")
    if len(request) != len(available) or any(r < 0 for r in request):
        raise ValidationError("Request must have one non-negative value per resource.")
    need = need_matrix(allocation, maximum)
    if any(r > nd for r, nd in zip(request, need[process])):
        return RequestResult(False, f"P{process} exceeded its maximum claim.")
    if any(r > a for r, a in zip(request, available)):
        return RequestResult(False, f"Resources not available; P{process} must wait.")
    new_avail = [a - r for a, r in zip(available, request)]
    new_alloc = [row[:] for row in allocation]
    new_alloc[process] = [a + r for a, r in zip(new_alloc[process], request)]
    safety = is_safe(new_avail, new_alloc, maximum)
    if safety.safe:
        return RequestResult(True, "Request granted: the resulting state is safe.", safety)
    return RequestResult(False, "Request denied: granting it would leave the system in an UNSAFE state.", safety)
