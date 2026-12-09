"""Deadlock detection: multi-instance matrix algorithm and Resource Allocation Graph
(cycle detection), plus the four necessary conditions."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from algorithms.bankers import Matrix
from core.process_model import ValidationError

NECESSARY_CONDITIONS = {
    "Mutual Exclusion": "At least one resource is held in a non-shareable mode.",
    "Hold and Wait": "A process holds some resources while waiting for others.",
    "No Preemption": "Resources cannot be forcibly taken from a process.",
    "Circular Wait": "A cycle of processes exists, each waiting for a resource held by the next.",
}
PREVENTION = {
    "Mutual Exclusion": "Make resources shareable where possible (e.g. read-only files).",
    "Hold and Wait": "Request all resources at once, or release everything before requesting more.",
    "No Preemption": "Allow the OS to preempt resources from a waiting process.",
    "Circular Wait": "Impose a global ordering on resource types; request in increasing order.",
}


@dataclass
class DetectionResult:
    deadlocked: List[int]
    finish_order: List[int]

    @property
    def has_deadlock(self) -> bool:
        return bool(self.deadlocked)


def detect_deadlock(available: List[int], allocation: Matrix, request: Matrix) -> DetectionResult:
    n, m = len(allocation), len(available)
    if n == 0 or len(request) != n or any(len(r) != m for r in allocation + request):
        raise ValidationError("Allocation and Request must be n x m matrices matching Available.")
    work = list(available)
    # a process holding nothing cannot be part of a deadlock
    finish = [not any(row) for row in allocation]
    order: List[int] = []
    progressed = True
    while progressed:
        progressed = False
        for i in range(n):
            if not finish[i] and all(r <= w for r, w in zip(request[i], work)):
                work = [w + a for w, a in zip(work, allocation[i])]
                finish[i] = True
                order.append(i)
                progressed = True
    return DetectionResult([i for i in range(n) if not finish[i]], order)


def build_rag(allocation: Matrix, request: Matrix):
    """Edges of a Resource Allocation Graph.  Returns (assign_edges, request_edges) as
    ('R{j}', 'P{i}') / ('P{i}', 'R{j}') pairs (one edge per resource type with a non-zero entry)."""
    assign, req = [], []
    for i, (a_row, r_row) in enumerate(zip(allocation, request)):
        for j, v in enumerate(a_row):
            if v:
                assign.append((f"R{j}", f"P{i}", v))
        for j, v in enumerate(r_row):
            if v:
                req.append((f"P{i}", f"R{j}", v))
    return assign, req


def find_cycle(allocation: Matrix, request: Matrix) -> List[str]:
    """Return one cycle (list of node names) in the RAG, or []. For single-instance
    resources a cycle means deadlock; for multi-instance it is only a necessary condition."""
    assign, req = build_rag(allocation, request)
    graph: Dict[str, List[str]] = {}
    for a, b, _ in assign + req:
        graph.setdefault(a, []).append(b)
        graph.setdefault(b, [])
    color = {v: 0 for v in graph}
    stack: List[str] = []

    def dfs(v):
        color[v] = 1
        stack.append(v)
        for w in graph[v]:
            if color[w] == 0:
                c = dfs(w)
                if c:
                    return c
            elif color[w] == 1:
                return stack[stack.index(w):] + [w]
        stack.pop()
        color[v] = 2
        return []

    for v in list(graph):
        if color[v] == 0:
            c = dfs(v)
            if c:
                return c
    return []


def check_conditions(allocation: Matrix, request: Matrix, deadlocked: List[int]) -> Dict[str, bool]:
    """Evaluate the four conditions for the given state (mutual exclusion and
    no-preemption are assumed by the resource model)."""
    hold_wait = any(any(a) and any(r) for a, r in zip(allocation, request))
    return {"Mutual Exclusion": True, "Hold and Wait": hold_wait, "No Preemption": True,
            "Circular Wait": bool(find_cycle(allocation, request))}
