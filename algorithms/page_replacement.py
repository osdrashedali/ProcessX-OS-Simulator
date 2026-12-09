"""FIFO, LRU and Optimal page replacement with a full step-by-step trace."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from core.process_model import ValidationError

ALGORITHMS = ("FIFO", "LRU", "Optimal")


@dataclass
class Step:
    index: int
    page: int
    frames: List[Optional[int]]     # frame contents AFTER the reference
    hit: bool
    replaced: Optional[int]         # page evicted (None if a free frame was used / hit)
    faults: int                     # cumulative


@dataclass
class ReplacementResult:
    algorithm: str
    steps: List[Step]
    faults: int
    hits: int

    @property
    def hit_ratio(self) -> float:
        n = len(self.steps)
        return self.hits / n if n else 0.0

    @property
    def fault_ratio(self) -> float:
        return 1.0 - self.hit_ratio if self.steps else 0.0

    @property
    def history(self) -> List[str]:
        return [f"Ref {s.index + 1}: page {s.page} replaced page {s.replaced}"
                for s in self.steps if s.replaced is not None]


def parse_reference_string(text: str) -> List[int]:
    parts = text.replace(",", " ").split()
    if not parts:
        raise ValidationError("Enter a page reference string, e.g. 7 0 1 2 0 3.")
    try:
        refs = [int(p) for p in parts]
    except ValueError:
        raise ValidationError("Reference string may contain only whole numbers.")
    if any(r < 0 for r in refs):
        raise ValidationError("Page numbers cannot be negative.")
    return refs


def simulate(algorithm: str, refs: List[int], num_frames: int) -> ReplacementResult:
    if algorithm not in ALGORITHMS:
        raise ValidationError(f"Unknown algorithm '{algorithm}'.")
    if num_frames <= 0:
        raise ValidationError("Number of frames must be at least 1.")
    if not refs:
        raise ValidationError("Reference string is empty.")

    frames: List[Optional[int]] = [None] * num_frames
    load_time: Dict[int, int] = {}       # FIFO: when the page was loaded
    last_use: Dict[int, int] = {}        # LRU: last reference index
    steps: List[Step] = []
    faults = 0

    for i, page in enumerate(refs):
        last_use[page] = i
        if page in frames:
            steps.append(Step(i, page, frames[:], True, None, faults))
            continue
        faults += 1
        replaced = None
        if None in frames:
            slot = frames.index(None)
        else:
            if algorithm == "FIFO":
                victim = min(frames, key=lambda p: load_time[p])
            elif algorithm == "LRU":
                victim = min(frames, key=lambda p: last_use[p])
            else:                                   # Optimal: farthest next use
                def next_use(p):
                    for j in range(i + 1, len(refs)):
                        if refs[j] == p:
                            return j
                    return float("inf")
                victim = max(frames, key=lambda p: (next_use(p), -frames.index(p)))
            slot = frames.index(victim)
            replaced = victim
        frames[slot] = page
        load_time[page] = i
        steps.append(Step(i, page, frames[:], False, replaced, faults))
    return ReplacementResult(algorithm, steps, faults, len(refs) - faults)


def compare_all(refs: List[int], num_frames: int) -> Dict[str, ReplacementResult]:
    return {a: simulate(a, refs, num_frames) for a in ALGORITHMS}
