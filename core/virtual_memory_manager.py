"""Demand paging: logical-to-physical address translation with page-fault handling."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from core.process_model import ValidationError


@dataclass
class Translation:
    logical: int
    page: int
    offset: int
    frame: int
    physical: int
    fault: bool
    victim_page: Optional[int]


class VirtualMemory:
    """Single-process demand-paged memory using FIFO or LRU replacement."""

    def __init__(self, page_size: int, num_frames: int, num_pages: int, policy: str = "FIFO"):
        if page_size <= 0 or num_frames <= 0 or num_pages <= 0:
            raise ValidationError("Page size, frames and pages must all be positive.")
        if policy not in ("FIFO", "LRU"):
            raise ValidationError("Interactive paging supports FIFO or LRU.")
        self.page_size, self.num_frames, self.num_pages, self.policy = page_size, num_frames, num_pages, policy
        self.page_table: Dict[int, Optional[int]] = {p: None for p in range(num_pages)}  # page -> frame
        self.frames: List[Optional[int]] = [None] * num_frames
        self._clock = 0
        self._stamp: Dict[int, int] = {}
        self.faults = self.accesses = 0

    @property
    def logical_size(self) -> int:
        return self.page_size * self.num_pages

    def access(self, logical: int) -> Translation:
        if not 0 <= logical < self.logical_size:
            raise ValidationError(f"Logical address {logical} is outside 0..{self.logical_size - 1}.")
        page, offset = divmod(logical, self.page_size)
        self._clock += 1
        self.accesses += 1
        fault, victim = False, None
        frame = self.page_table[page]
        if frame is None:
            fault = True
            self.faults += 1
            if None in self.frames:
                frame = self.frames.index(None)
            else:
                victim = min((p for p in self.frames), key=lambda p: self._stamp[p])
                frame = self.page_table[victim]
                self.page_table[victim] = None
            self.frames[frame] = page
            self.page_table[page] = frame
            self._stamp[page] = self._clock          # load time (FIFO)
        elif self.policy == "LRU":
            self._stamp[page] = self._clock          # refresh on use
        return Translation(logical, page, offset, frame, frame * self.page_size + offset, fault, victim)
