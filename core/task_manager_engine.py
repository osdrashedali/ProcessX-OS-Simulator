"""Task Manager simulation engine (Qt-free).

An *online* tick-based scheduler that works directly on ProcessX's shared ``Process`` objects:
``Process.status`` and ``Process.remaining`` are the single source of truth, so the Task Manager,
Process Manager, Dashboard and Memory pages can never disagree.

Policies reuse the selection rule of the offline CPU-scheduling engine (``scheduling_common._primary``),
so with no user interaction this engine produces exactly the same timeline as ``simulate()``.
Unlike that offline engine it can react to the user at any tick: start, suspend, resume, end tasks.

Everything is SIMULATED.  No real Windows process is ever inspected, suspended or killed."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Deque, Dict, List, Optional

from algorithms.scheduling_common import PREEMPTIVE, _primary
from core.performance_calculator import Segment, merge_segments
from core.process_model import Process, ValidationError

POLICIES = {"fcfs": "FCFS", "sjf": "SJF (non-preemptive)", "srtf": "SRTF (preemptive)", "rr": "Round Robin",
            "priority_np": "Priority (non-preemptive)", "priority_p": "Priority (preemptive)"}
FINAL = ("Completed", "Terminated")
SUSPENDABLE = ("Ready", "Running", "Waiting")
STATES = ("New", "Ready", "Running", "Waiting", "Suspended", "Completed", "Terminated")


@dataclass
class TickInfo:
    time: int
    running: Optional[str]
    events: List[str] = field(default_factory=list)
    changed: bool = False          # some process changed state this tick
    memory_changed: bool = False   # memory was allocated or released


class TaskManagerEngine:
    def __init__(self, get_processes: Callable[[], List[Process]], memory, algo: str = "rr",
                 quantum: int = 2, window: int = 10, history: int = 300):
        self._get = get_processes
        self.memory = memory                      # MemoryManager (its allocator may be replaced by the UI)
        self.window_size, self.history_size = window, history
        self.algo, self.quantum = "rr", 2
        self.set_policy(algo, quantum)
        self.reset(free_memory=False)

    # ------------------------------------------------------------------ helpers
    @property
    def processes(self) -> List[Process]:
        return self._get()

    @property
    def allocator(self):
        return self.memory.allocator

    def find(self, pid: str) -> Process:
        for p in self.processes:
            if p.pid == pid:
                return p
        raise ValidationError(f"Unknown process {pid}.")

    def _index(self, p: Process) -> int:
        for i, q in enumerate(self.processes):
            if q is p:
                return i
        return 10 ** 9

    def _enqueue(self, p: Process) -> None:
        self._seq += 1
        self._queue_seq[p.pid] = self._seq

    def _current(self) -> Optional[Process]:
        """The running process, validated against the shared state (it may have been edited elsewhere)."""
        for p in self.processes:
            if p.pid == self.current and p.status == "Running" and p.remaining > 0:
                return p
        self.current = None
        return None

    def set_policy(self, algo: str, quantum: int = 2) -> None:
        if algo not in POLICIES:
            raise ValidationError(f"Unknown scheduling policy '{algo}'.")
        if quantum <= 0:
            raise ValidationError("Time quantum must be greater than zero.")
        self.algo, self.quantum = algo, quantum
        self.slice_used = 0

    # ------------------------------------------------------------------ memory
    def _allocate(self, p: Process) -> bool:
        if p.memory <= 0 or p.pid in self.allocator.usage_by_process():
            return True
        try:
            return self.allocator.allocate(p.pid, p.memory) is not None
        except ValidationError:
            return False

    def _free(self, p: Process) -> bool:
        self.allocator.forget_failed(p.pid)
        return self.allocator.deallocate(p.pid)

    # ------------------------------------------------------------------ state queries
    def counts(self) -> Dict[str, int]:
        c = {s: 0 for s in STATES}
        for p in self.processes:
            c[p.status] = c.get(p.status, 0) + 1
        c["Total"] = len(self.processes)
        return c

    def queue(self, status: str) -> List[str]:
        ps = [p for p in self.processes if p.status == status]
        if status in ("Ready", "Waiting"):
            ps.sort(key=lambda p: self._queue_seq.get(p.pid, 0))
        return [p.pid for p in ps]

    @property
    def running_pid(self) -> Optional[str]:
        cur = self._current()
        return cur.pid if cur else None

    def cpu_usage(self, pid: str) -> float:
        """Share (%) of the last ``window_size`` time units this process held the CPU (simulated)."""
        n = len(self.window)
        return self.window.count(pid) / n * 100.0 if n else 0.0

    def total_cpu(self) -> float:
        n = len(self.window)
        return sum(1 for x in self.window if x is not None) / n * 100.0 if n else 0.0

    def memory_usage(self, pid: str) -> int:
        return self.allocator.usage_by_process().get(pid, 0)

    def memory_stats(self) -> dict:
        s = self.allocator.stats()
        return {"total": s["total"], "used": s["allocated"], "free": s["free"], "percent": s["utilization"]}

    @property
    def segments(self) -> List[Segment]:
        return merge_segments(self._raw)

    # ------------------------------------------------------------------ user operations
    def suspend(self, pid: str) -> str:
        p = self.find(pid)
        if p.status == "Suspended":
            raise ValidationError(f"{pid} is already suspended.")
        if p.status not in SUSPENDABLE:
            raise ValidationError(f"{pid} is {p.status} and cannot be suspended. Only Ready, Running or "
                                  "Waiting processes can be suspended.")
        if p.status == "Running":
            self.current, self.slice_used = None, 0
        p.status = "Suspended"
        return f"{pid} suspended"

    def resume(self, pid: str) -> str:
        p = self.find(pid)
        if p.status != "Suspended":
            raise ValidationError(f"{pid} is {p.status}; only Suspended processes can be resumed.")
        self._enqueue(p)
        if self._allocate(p):
            p.status = "Ready"
            return f"{pid} resumed -> Ready"
        p.status = "Waiting"
        return f"{pid} resumed but must wait for memory"

    def terminate(self, pid: str) -> str:
        p = self.find(pid)
        if p.status in FINAL:
            raise ValidationError(f"{pid} has already finished ({p.status}).")
        if p.pid == self.current:
            self.current, self.slice_used = None, 0
        p.status = "Terminated"
        self._free(p)
        return f"{pid} terminated, memory released"

    def admit(self) -> TickInfo:
        """Admit arrivals / retry memory waits without advancing time (used right after Start New Task)."""
        info = TickInfo(self.time, self.running_pid)
        self._admit(info)
        return info

    # ------------------------------------------------------------------ simulation
    def reset(self, free_memory: bool = True) -> None:
        for p in self.processes:
            if free_memory:
                self._free(p)
            p.status, p.remaining = "New", p.burst
        self.time = 0
        self.current: Optional[str] = None
        self.slice_used = 0
        self._seq = 0
        self._queue_seq: Dict[str, int] = {}
        self.window: Deque[Optional[str]] = deque(maxlen=self.window_size)
        self.history: List[tuple] = []             # one sample per tick: (time, cpu %, memory %, used KB, total KB)
        self.baseline: tuple = self._sample(0)     # the t = 0 point every graph starts from
        self._raw: List[Segment] = []
        self.context_switches = 0
        self._last_ran: Optional[str] = None

    def _record(self, pid: Optional[str], t: int) -> None:
        """Append one time unit to the timeline, extending the previous segment when possible."""
        if self._raw and self._raw[-1].pid == pid and self._raw[-1].end == t:
            self._raw[-1].end = t + 1
        else:
            self._raw.append(Segment(pid, t, t + 1))

    def _admit(self, info: TickInfo) -> None:
        procs = self.processes
        fresh = sorted((p for p in procs if p.status == "New" and p.arrival <= self.time),
                       key=lambda p: (p.arrival, self._index(p)))
        done = set()
        for p in fresh:
            self._enqueue(p)
            done.add(p.pid)
            if self._allocate(p):
                p.status = "Ready"
                info.events.append(f"{p.pid} arrived")
            else:
                p.status = "Waiting"
                info.events.append(f"{p.pid} waiting for memory")
            info.changed = info.memory_changed = True
        for p in sorted((p for p in procs if p.status == "Waiting" and p.pid not in done),
                        key=lambda p: self._queue_seq.get(p.pid, 0)):
            if self._allocate(p):
                p.status = "Ready"
                info.events.append(f"{p.pid} got memory -> Ready")
                info.changed = info.memory_changed = True

    def step(self) -> TickInfo:
        info = TickInfo(self.time, None)
        self._admit(info)
        cur = self._current()
        procs = self.processes
        remaining = {p.pid: p.remaining for p in procs}

        if self.algo == "rr" and cur is not None and self.slice_used >= self.quantum:
            info.events.append(f"{cur.pid} quantum expired")
            cur.status = "Ready"
            self._enqueue(cur)
            cur, info.changed = None, True

        ready = [p for p in procs if p.status == "Ready"]

        def key(p: Process):
            return (_primary(self.algo, p, remaining), 0 if p is cur else 1, p.arrival, self._index(p))

        if self.algo in PREEMPTIVE:
            cands = ready + ([cur] if cur else [])
            if cands:
                best = min(cands, key=key)
                if best is not cur:
                    if cur is not None:
                        cur.status = "Ready"
                        self._enqueue(cur)
                        info.events.append(f"{cur.pid} preempted by {best.pid}")
                    best.status, self.slice_used, cur = "Running", 0, best
                    info.events.append(f"{best.pid} dispatched")
                    info.changed = True
        elif cur is None and ready:
            if self.algo in ("fcfs", "rr"):
                best = min(ready, key=lambda p: self._queue_seq.get(p.pid, 0))
            else:
                best = min(ready, key=key)
            best.status, self.slice_used, cur = "Running", 0, best
            info.events.append(f"{best.pid} dispatched")
            info.changed = True

        self.current = cur.pid if cur else None
        t = self.time
        if cur is None:
            self.window.append(None)
            self._record(None, t)
        else:
            cur.remaining -= 1
            self.slice_used += 1
            self.window.append(cur.pid)
            self._record(cur.pid, t)
            if self._last_ran is not None and self._last_ran != cur.pid:
                self.context_switches += 1
            self._last_ran = cur.pid
            info.running = cur.pid
            if cur.remaining <= 0:
                cur.remaining, cur.status = 0, "Completed"
                self._free(cur)
                info.events.append(f"{cur.pid} completed")
                self.current, self.slice_used = None, 0
                info.changed = info.memory_changed = True
        self.time += 1
        self.history.append(self._sample(self.time))
        del self.history[:-self.history_size]
        info.time = self.time
        return info

    # ------------------------------------------------------------------ graph data
    def _sample(self, t: int) -> tuple:
        m = self.memory_stats()
        return (t, self.total_cpu(), m["percent"], m["used"], m["total"])

    def touch(self) -> None:
        """Re-read the current simulated state into the newest graph point WITHOUT advancing time.

        Called after a task is started, suspended, resumed or ended (and after memory changes elsewhere), so the
        graphs reflect the change immediately even while the simulation is paused.  History is never cleared."""
        if self.history and self.history[-1][0] == self.time:
            self.history[-1] = self._sample(self.time)
        elif not self.history:
            self.baseline = self._sample(0)

    def series(self) -> List[tuple]:
        """Graph samples ordered by time, always starting at t = 0 (never negative, previous data preserved)."""
        return [self.baseline] + list(self.history) if self.history else [self.baseline]
