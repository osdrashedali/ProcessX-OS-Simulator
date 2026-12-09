"""Contiguous main-memory allocation: fixed and variable partitioning with
First Fit, Best Fit and Worst Fit.  Pure logic - no UI, no database."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from core.process_model import ValidationError

STRATEGIES = ("first_fit", "best_fit", "worst_fit")
STRATEGY_LABELS = {"first_fit": "First Fit", "best_fit": "Best Fit", "worst_fit": "Worst Fit"}


@dataclass
class Block:
    start: int
    size: int
    pid: Optional[str] = None
    requested: int = 0          # bytes the process asked for (<= size)

    @property
    def free(self) -> bool:
        return self.pid is None

    @property
    def end(self) -> int:
        return self.start + self.size

    @property
    def internal_fragmentation(self) -> int:
        return self.size - self.requested if not self.free else 0


def choose_block(blocks: List[Block], size: int, strategy: str) -> Optional[Block]:
    fits = [b for b in blocks if b.free and b.size >= size]
    if not fits:
        return None
    if strategy == "first_fit":
        return fits[0]
    if strategy == "best_fit":
        return min(fits, key=lambda b: (b.size, b.start))
    if strategy == "worst_fit":
        return max(fits, key=lambda b: (b.size, -b.start))
    raise ValidationError(f"Unknown strategy '{strategy}'.")


class MemoryAllocator:
    """mode='fixed'    -> partitions never split/merge; leftover space inside a partition is
                         INTERNAL fragmentation.
       mode='variable' -> free holes are split on allocation and merged on release; only
                         EXTERNAL fragmentation can occur.

    External fragmentation = total free memory - largest free block, i.e. free space that
    cannot serve a request as big as all the free memory together."""

    def __init__(self, total: int = 1024, mode: str = "variable",
                 partitions: Optional[List[int]] = None, strategy: str = "first_fit"):
        if mode not in ("fixed", "variable"):
            raise ValidationError("Mode must be 'fixed' or 'variable'.")
        if strategy not in STRATEGIES:
            raise ValidationError(f"Unknown strategy '{strategy}'.")
        self.mode, self.strategy = mode, strategy
        self.failed: List[str] = []
        if mode == "fixed":
            if not partitions or any(p <= 0 for p in partitions):
                raise ValidationError("Provide positive partition sizes.")
            self.total = sum(partitions)
            self.blocks, pos = [], 0
            for p in partitions:
                self.blocks.append(Block(pos, p))
                pos += p
        else:
            if total <= 0:
                raise ValidationError("Total memory must be positive.")
            self.total = total
            self.blocks = [Block(0, total)]

    # ---- operations -------------------------------------------------------
    def allocate(self, pid: str, size: int) -> Optional[Block]:
        if size <= 0:
            raise ValidationError("Memory request must be greater than zero.")
        if any(b.pid == pid for b in self.blocks):
            raise ValidationError(f"{pid} already holds memory.")
        block = choose_block(self.blocks, size, self.strategy)
        if block is None:
            if pid not in self.failed:          # retries must not add duplicates
                self.failed.append(pid)
            return None
        if pid in self.failed:
            self.failed.remove(pid)
        if self.mode == "variable" and block.size > size:
            rest = Block(block.start + size, block.size - size)
            self.blocks.insert(self.blocks.index(block) + 1, rest)
            block.size = size
        block.pid, block.requested = pid, size
        return block

    def forget_failed(self, pid: str) -> None:
        if pid in self.failed:
            self.failed.remove(pid)

    def deallocate(self, pid: str) -> bool:
        block = next((b for b in self.blocks if b.pid == pid), None)
        if block is None:
            return False
        block.pid, block.requested = None, 0
        if self.mode == "variable":
            self._merge_holes()
        return True

    def _merge_holes(self) -> None:
        merged: List[Block] = []
        for b in self.blocks:
            if merged and merged[-1].free and b.free:
                merged[-1].size += b.size
            else:
                merged.append(b)
        self.blocks = merged

    def compact(self) -> None:
        """Slide all allocations to the start, leaving one hole (variable mode only)."""
        if self.mode != "variable":
            raise ValidationError("Compaction applies to variable partitioning only.")
        used = [b for b in self.blocks if not b.free]
        pos = 0
        for b in used:
            b.start = pos
            pos += b.size
        self.blocks = used + ([Block(pos, self.total - pos)] if pos < self.total else [])

    # ---- statistics ---------------------------------------------------------
    def stats(self) -> dict:
        used = sum(b.size for b in self.blocks if not b.free)
        free_blocks = [b.size for b in self.blocks if b.free]
        total_free = sum(free_blocks)
        largest = max(free_blocks, default=0)
        return {
            "total": self.total,
            "allocated": used,
            "requested": sum(b.requested for b in self.blocks if not b.free),
            "free": total_free,
            "largest_free": largest,
            "utilization": used / self.total * 100 if self.total else 0.0,
            "internal_fragmentation": sum(b.internal_fragmentation for b in self.blocks),
            "external_fragmentation": total_free - largest,
            "free_blocks": len(free_blocks),
            "failed": list(self.failed),
        }

    def usage_by_process(self) -> dict:
        return {b.pid: b.requested for b in self.blocks if not b.free}
