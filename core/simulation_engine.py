"""Qt-free playback controller for the live execution simulator.

The scheduling algorithm has already produced the full trace; this class steps through
it, so what the user watches IS the algorithm's real timeline.  The UI drives ``step()``
from a QTimer, which keeps the GUI responsive."""
from __future__ import annotations

from typing import Optional

from algorithms.scheduling_common import ScheduleResult, TickState


class SimulationEngine:
    def __init__(self, result: ScheduleResult):
        self.result = result
        self.position = 0                      # index into result.trace
        self.running = False

    @property
    def total_ticks(self) -> int:
        return len(self.result.trace) - 1      # last entry is the final snapshot

    @property
    def finished(self) -> bool:
        return self.position >= self.total_ticks

    @property
    def state(self) -> TickState:
        return self.result.trace[min(self.position, len(self.result.trace) - 1)]

    def start(self) -> None:
        if self.finished:
            self.reset()
        self.running = True

    def pause(self) -> None:
        self.running = False

    resume = start

    def reset(self) -> None:
        self.position, self.running = 0, False

    def step(self) -> Optional[TickState]:
        """Advance one time unit.  Returns the new state, or None if already finished."""
        if self.finished:
            self.running = False
            return None
        self.position += 1
        if self.finished:
            self.running = False
        return self.state

    def visible_segments(self):
        """Gantt segments clipped to the time reached so far (for live drawing)."""
        t = self.position
        out = []
        for s in self.result.segments:
            if s.start >= t:
                break
            out.append((s, min(s.end, t)))
        return out

    def context_switches_so_far(self) -> int:
        last, n = None, 0
        for s, _ in self.visible_segments():
            if s.is_idle:
                continue
            if last is not None and s.pid != last:
                n += 1
            last = s.pid
        return n
