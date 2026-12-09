"""Shared application state.  Every page reads its numbers from here, so the dashboard,
analytics and memory monitor always reflect what the user actually simulated."""
from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import QObject, Signal

from core.file_system_engine import FileSystemEngine
from core.memory_manager import MemoryManager
from core.process_model import Process, SAMPLE_PROCESSES, SAMPLE_REALTIME_TASKS, ValidationError
from core.security_manager import SecurityManager
from core.task_manager_engine import TaskManagerEngine
from database.db_manager import DatabaseManager


class AppState(QObject):
    processes_changed = Signal()
    simulation_changed = Signal()
    memory_changed = Signal()
    deadlock_changed = Signal()
    history_changed = Signal()
    theme_changed = Signal()
    notification = Signal(str)
    navigate = Signal(str)
    sim_owner_changed = Signal(str)

    def __init__(self, db: Optional[DatabaseManager] = None):
        super().__init__()
        self.db = db or DatabaseManager()
        self._seed_samples()
        self.processes: List[Process] = self.db.load_processes()
        self.tasks: List[Process] = [Process.from_dict(p.to_dict()) for p in SAMPLE_REALTIME_TASKS]
        self.mem = MemoryManager(int(self.db.get_setting("default_memory_kb") or 1024))
        self.fs = FileSystemEngine(64)
        self.security = SecurityManager()
        self._load_security()
        # Task Manager simulation works on the SAME Process objects (single source of truth)
        self.task_engine = TaskManagerEngine(lambda: self.processes, self.mem)
        self.sim_owner: Optional[str] = None  # which live simulation currently drives process states
        self.last_schedule = None            # ScheduleResult of the most recent run
        self.live_progress = None            # (tick, total) while the live simulator runs
        self.deadlock_status = "Not analysed"
        self.deadlock_ok: Optional[bool] = None
        self.cpu_samples: List[float] = []   # CPU utilisation (%) of every simulation run
        self.vm_stats: Dict[str, dict] = {}  # last page-replacement comparison
        self.notifications: List[str] = []
        self.live_result = None              # schedule handed to the live simulator
        self.comparison: Dict[str, dict] = {}  # algorithm -> summary (CPU scheduling comparison)
        self.alloc_results: List[dict] = []  # memory-allocation strategy comparison
        self.fs_runs: List[dict] = []        # file-allocation statistics

    def _seed_samples(self) -> None:
        if self.db.samples():
            return
        self.db.save_sample("Textbook CPU workload", "processes", [p.to_dict() for p in SAMPLE_PROCESSES])
        self.db.save_sample("Real-time task set", "tasks", [p.to_dict() for p in SAMPLE_REALTIME_TASKS])
        self.db.save_sample("Silberschatz Banker's example", "banker", {
            "available": [3, 3, 2], "allocation": [[0, 1, 0], [2, 0, 0], [3, 0, 2], [2, 1, 1], [0, 0, 2]],
            "maximum": [[7, 5, 3], [3, 2, 2], [9, 0, 2], [2, 2, 2], [4, 3, 3]]})
        self.db.save_sample("Classic page reference string", "pages", {"refs": "7 0 1 2 0 3 0 4 2 3 0 3 2 1 2 0 1 7 0 1", "frames": 3})

    # ---- processes ----------------------------------------------------------
    def next_pid(self) -> str:
        used = {p.pid for p in self.processes}
        n = 1
        while f"P{n}" in used:
            n += 1
        return f"P{n}"

    def add_process(self, p: Process) -> None:
        p.validate()
        if any(q.pid == p.pid for q in self.processes):
            raise ValidationError(f"Process ID {p.pid} already exists.")
        self.processes.append(p)
        self.db.save_process(p)
        self.processes_changed.emit()

    def update_process(self, old_pid: str, p: Process) -> None:
        p.validate()
        if p.pid != old_pid and any(q.pid == p.pid for q in self.processes):
            raise ValidationError(f"Process ID {p.pid} already exists.")
        i = next(i for i, q in enumerate(self.processes) if q.pid == old_pid)
        self.processes[i] = p
        if self.mem.allocator.deallocate(old_pid):      # an edited process re-requests its memory
            self.memory_changed.emit()
        self.db.replace_processes(self.processes)
        self.processes_changed.emit()

    def delete_process(self, pid: str) -> None:
        self.processes = [p for p in self.processes if p.pid != pid]
        self.mem.allocator.deallocate(pid)
        self.db.delete_process(pid)
        self.processes_changed.emit()
        self.memory_changed.emit()

    def clear_processes(self) -> None:
        self.processes = []
        self.task_engine.reset(free_memory=False)
        self.db.replace_processes([])
        self.mem.reset()
        self.processes_changed.emit()
        self.memory_changed.emit()

    def load_samples(self) -> None:
        self.processes = [Process.from_dict(p.to_dict()) for p in SAMPLE_PROCESSES]
        self.task_engine.reset()                         # new workload -> simulation clock restarts
        self.db.replace_processes(self.processes)
        self.processes_changed.emit()
        self.memory_changed.emit()

    def set_statuses(self, statuses: Dict[str, str], persist: bool = False) -> None:
        for p in self.processes:
            if p.pid in statuses:
                p.status = statuses[p.pid]
        if persist:
            self.db.replace_processes(self.processes)
        self.processes_changed.emit()

    def reset_statuses(self) -> None:
        self.set_statuses({p.pid: "New" for p in self.processes}, persist=True)

    # ---- simulations --------------------------------------------------------
    def record_schedule(self, result, config: dict) -> None:
        self.last_schedule = result
        self.cpu_samples.append(round(result.summary["cpu_utilization"], 2))
        self.db.add_history("CPU Scheduling", result.label, config,
                            {k: (round(v, 3) if isinstance(v, float) else v) for k, v in result.summary.items()})
        self.simulation_changed.emit()
        self.history_changed.emit()

    def record_history(self, module: str, algorithm: str, config, summary) -> None:
        self.db.add_history(module, algorithm, config, summary)
        self.history_changed.emit()

    def set_deadlock(self, status: str, ok: Optional[bool]) -> None:
        self.deadlock_status, self.deadlock_ok = status, ok
        self.deadlock_changed.emit()

    def claim_simulation(self, owner: str) -> None:
        """Only one live simulation ('live' or 'taskmanager') may drive process states at a time."""
        if self.sim_owner != owner:
            self.sim_owner = owner
            self.sim_owner_changed.emit(owner)

    def notify(self, text: str) -> None:
        self.notifications.insert(0, text)
        del self.notifications[30:]
        self.notification.emit(text)

    # ---- security persistence ----------------------------------------------
    def _load_security(self) -> None:
        sec = self.security
        stored = self.db.users()
        if not stored:
            for name, pw, role in (("admin", "admin123", "admin"), ("alice", "alice123", "editor"),
                                   ("bob", "bob12345", "viewer")):
                sec.add_user(name, pw, role)
                self.db.save_user(name, sec.users[name]["hash"], role)
            for res, owner in (("report.docx", "alice"), ("payroll.csv", "admin"), ("backup.exe", "admin")):
                sec.add_resource(res, owner)
            for res, user, perms in (("report.docx", "alice", {"read", "write"}), ("report.docx", "bob", {"read"}),
                                     ("payroll.csv", "admin", {"read", "write"}), ("backup.exe", "admin", {"read", "write", "execute"}),
                                     ("backup.exe", "alice", {"read", "execute"})):
                sec.set_permissions(res, user, perms)
                self.db.save_permission(res, user, perms)
        else:
            for u in stored:
                sec.load_user(u["username"], u["pw_hash"], u["role"])
            for row in self.db.permissions():
                sec.add_resource(row["resource"], sec.owners.get(row["resource"], "admin"))
                sec.set_permissions(row["resource"], row["username"], set(filter(None, row["perms"].split(","))))
