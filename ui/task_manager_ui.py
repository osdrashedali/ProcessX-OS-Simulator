"""Task Manager Simulation - a Windows 11-style Task Manager for ProcessX's simulated processes.

Every value shown here is SIMULATED.  The page drives ``state.task_engine`` (an online scheduler working on
ProcessX's shared Process objects) from a QTimer, so it always agrees with the Process Manager, Dashboard,
Main Memory and Memory Monitor pages.  No real Windows process is ever read, suspended or ended."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QGridLayout, QLineEdit, QListWidget, QMenu, QProgressBar, QSlider,
                               QSpinBox, QTabWidget, QWidget)

from core.process_model import Process, ValidationError
from core.task_manager_engine import POLICIES
from ui import styles
from ui.components.charts import BarChart, LiveLineChart, RingGauge
from ui.components.dialogs import ProcessDialog
from ui.components.widgets import (BasePage, Card, ChipRow, EmptyState, FlowGrid, MetricCard, ResponsiveRow, StatTile,
                                   badge, button, confirm, fill_table, hbox, info_banner, label, make_table,
                                   set_badge, show_error, vbox)

COLUMNS = ["Process Name", "PID", "Status", "CPU (%)", "Memory (KB)", "Priority", "Arrival", "Burst"]
STATUS_FILTER = ["All statuses", "Running", "Ready", "Waiting", "Suspended", "New", "Completed", "Terminated"]
VISIBLE_HISTORY = 60


def _grid(tiles, columns: int = 2) -> QGridLayout:
    g = QGridLayout()
    g.setSpacing(10)
    for i, t in enumerate(tiles):
        g.addWidget(t, i // columns, i % columns)
    return g


class TaskManagerPage(BasePage):
    title = "Task Manager Simulation"

    def __init__(self, state):
        super().__init__(state)
        self.engine = state.task_engine
        self._running = False
        self._stale = False          # Live Execution changed process states since we last ran
        self._busy = False           # True while this page itself is broadcasting state changes
        self._res_pids = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.heading("Task Manager Simulation",
                     "Monitor, schedule, suspend and end simulated tasks while CPU and memory usage update live.")

        self._build_controls()
        self._build_summary()
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_processes_tab(), "Processes")
        self.tabs.addTab(self._build_performance_tab(), "Performance")
        self.tabs.addTab(self._build_resources_tab(), "Resources")
        self.tabs.currentChanged.connect(lambda _=0: self._refresh_visible())
        self.tabs.setMinimumHeight(560)
        self.root.addWidget(self.tabs)
        self.root.addWidget(info_banner(
            "Educational simulation: CPU % is the share of the last 10 time units a task held the simulated CPU, and "
            "memory is the simulated KB allocated by the Main Memory manager. These are not measurements of your PC, "
            "and no real Windows process is ever monitored, suspended or ended."))

        state.processes_changed.connect(self._on_external_change)
        state.memory_changed.connect(self._on_external_change)
        state.sim_owner_changed.connect(self._owner_changed)
        state.theme_changed.connect(self._restyle)
        self._speed_changed()
        self._restyle()
        self._refresh_all()

    # ================================================================== controls
    def _build_controls(self) -> None:
        self.start_btn = button("Start Simulation", "primary", "play", self._start)
        self.pause_btn = button("Pause Simulation", icon="pause", on_click=self._pause)
        self.reset_btn = button("Reset Simulation", icon="reset", on_click=self._reset)
        self.policy = QComboBox()
        for key, name in POLICIES.items():
            self.policy.addItem(name, key)
        self.policy.setCurrentIndex(list(POLICIES).index(self.engine.algo))
        self.quantum = QSpinBox()
        self.quantum.setRange(1, 100)
        self.quantum.setValue(self.engine.quantum)
        self.quantum.setPrefix("quantum ")
        self.quantum.setVisible(self.engine.algo == "rr")
        self.policy.currentIndexChanged.connect(self._policy_changed)
        self.quantum.valueChanged.connect(self._policy_changed)
        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(1, 20)
        self.speed.setValue(int(self.state.db.get_setting("tm_speed") or 4))
        self.speed.setFixedWidth(130)
        self.speed.valueChanged.connect(self._speed_changed)
        self.speed_label = label("", role="muted")
        self.sim_badge = badge("Stopped")
        self.time_badge = badge("t = 0")
        sim_badge = badge("SIMULATED VALUES", "warn")
        card = Card()
        card.add(hbox(self.start_btn, self.pause_btn, self.reset_btn, None, label("Scheduler", role="muted"),
                      self.policy, self.quantum, label("Speed", role="muted"), self.speed, self.speed_label))
        card.add(hbox(self.sim_badge, self.time_badge, sim_badge, None))
        self.root.addWidget(card)

    def _build_summary(self) -> None:
        """Six dashboard cards that stay visible above the tabs and refresh on every tick."""
        self.c_total = MetricCard("Total Processes", "process", "accent", "0", "in the shared model")
        self.c_running = MetricCard("Running", "play", "success", "0", "holding the CPU")
        self.c_cpu = MetricCard("CPU (Sim.)", "cpu", "accent2", "0%", "last 10 time units")
        self.c_mem = MetricCard("Memory (Sim.)", "memory", "warning", "0%", "of simulated RAM")
        self.c_switch = MetricCard("Context Switches", "swap", "accent", "0", "since t = 0")
        self.c_time = MetricCard("Simulation Time", "pulse", "success", "0", "time units")
        self.cards = [self.c_total, self.c_running, self.c_cpu, self.c_mem, self.c_switch, self.c_time]
        self.root.addWidget(FlowGrid(self.cards, 160))

    def _speed_changed(self) -> None:
        v = self.speed.value()
        self.timer.setInterval(max(30, int(1000 / v)))
        self.speed_label.setText(f"{v} ticks/s")
        self.state.db.set_setting("tm_speed", v)

    def _policy_changed(self) -> None:
        key = self.policy.currentData() or self.engine.algo
        self.quantum.setVisible(key == "rr")
        try:
            self.engine.set_policy(key, self.quantum.value())
        except ValidationError as e:
            return show_error(self, str(e))
        self.state.notify(f"Task Manager scheduler: {POLICIES[key]}")

    def _start(self) -> None:
        if not self.state.processes:
            return show_error(self, "There are no processes yet. Start a new task or load the sample processes first.")
        if self._stale:
            self.engine.reset()
            self._stale = False
            self.state.processes_changed.emit()
            self.state.notify("Task Manager restarted: Live Execution had changed the process states")
        self.state.claim_simulation("taskmanager")
        self._running = True
        self.timer.start()
        self._set_run_badge()

    def _pause(self) -> None:
        self.timer.stop()
        self._running = False
        self._set_run_badge()

    def _reset(self) -> None:
        self._pause()
        self.engine.reset()
        self.event_log.clear()
        self._broadcast(True, True)
        self.state.notify("Task Manager simulation reset")
        self._refresh_all()

    def _owner_changed(self, owner: str) -> None:
        if owner == "live":              # Live Execution now drives the shared process states
            self._pause()
            self._stale = True

    def _set_run_badge(self) -> None:
        set_badge(self.sim_badge, "Running" if self._running else "Paused" if self.engine.time else "Stopped",
                  "ok" if self._running else "warn" if self.engine.time else "")
        self.start_btn.setEnabled(not self._running)
        self.pause_btn.setEnabled(self._running)

    # ================================================================== tick
    def _tick(self) -> None:
        info = self.engine.step()
        self._broadcast(info.changed, info.memory_changed)
        for ev in info.events:
            self.event_log.insertItem(0, f"t={info.time - 1}: {ev}")
            if "completed" in ev:
                self.state.notify(f"Task Manager: {ev}")
        while self.event_log.count() > 60:
            self.event_log.takeItem(self.event_log.count() - 1)
        self._refresh_visible()

    def _broadcast(self, processes: bool, memory: bool) -> None:
        """Tell the rest of ProcessX that shared state changed (without refreshing ourselves twice)."""
        self._busy = True
        try:
            if processes:
                self.state.processes_changed.emit()
            if memory:
                self.state.memory_changed.emit()
        finally:
            self._busy = False

    def _on_external_change(self) -> None:
        if not self._busy:
            self._refresh_all()

    # ================================================================== processes tab
    def _build_processes_tab(self) -> QWidget:
        w = QWidget()
        w.setObjectName("page")
        lay = vbox(spacing=12, margins=(14, 14, 14, 14))
        w.setLayout(lay)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by name or PID")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(220)
        self.filter = QComboBox()
        self.filter.addItems(STATUS_FILTER)
        self.new_btn = button("Start New Task", "primary", "plus", self._new_task)
        self.suspend_btn = button("Suspend", icon="pause", on_click=self._suspend)
        self.resume_btn = button("Resume", icon="play", on_click=self._resume)
        self.end_btn = button("End Task", "danger", "trash", self._end)
        lay.addLayout(hbox(self.search, self.filter, None, self.new_btn, self.suspend_btn, self.resume_btn,
                           self.end_btn, button("Refresh", icon="reset", on_click=self._refresh_all)))
        self.table = make_table(COLUMNS)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for c in (3, 4, 5, 6, 7):                      # numeric columns: header aligned with the right-aligned values
            self.table.horizontalHeaderItem(c).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.table.sortByColumn(3, Qt.DescendingOrder)
        self.empty = EmptyState("No tasks to monitor", "Start a new task, or load the sample processes to see the "
                                "Task Manager in action.", "process",
                                button("Load sample processes", "primary", on_click=self.state.load_samples))
        self.count = label("", role="muted")
        lay.addWidget(self.table)
        lay.addWidget(self.empty)
        lay.addWidget(self.count)
        self.search.textChanged.connect(self._refresh_table)
        self.filter.currentIndexChanged.connect(self._refresh_table)
        return w

    def _visible_processes(self):
        text, status = self.search.text().strip().lower(), self.filter.currentText()
        out = []
        for p in self.state.processes:
            if text and text not in p.name.lower() and text not in p.pid.lower():
                continue
            if status != "All statuses" and p.status != status:
                continue
            out.append(p)
        return out

    def _refresh_table(self) -> None:
        t = styles.tokens()
        selected = self._selected_pid()
        rows_p = self._visible_processes()
        colors = {"Running": t["success"], "Ready": t["accent"], "Waiting": t["warning"], "Suspended": t["warning"],
                  "New": t["muted"], "Completed": t["faint"], "Terminated": t["danger"]}
        rows, fg = [], {}
        for i, p in enumerate(rows_p):
            rows.append([p.name, p.pid, f"● {p.status}", round(self.engine.cpu_usage(p.pid), 1),
                         self.engine.memory_usage(p.pid), p.priority, p.arrival, p.burst])
            fg[(i, 2)] = colors.get(p.status, t["text"])
            if p.status in ("Completed", "Terminated"):
                for c in (0, 1, 3, 4, 5, 6, 7):
                    fg[(i, c)] = t["faint"]
        self.table.blockSignals(True)
        fill_table(self.table, rows, colors=fg, numeric_cols=(3, 4, 5, 6, 7))
        tint = QColor(t["success"])
        tint.setAlpha(90)
        for i, p in enumerate(rows_p):                       # highlight the process that owns the CPU
            if p.status == "Running":
                for c in range(len(COLUMNS)):
                    it = self.table.item(i, c)
                    if it is not None:
                        it.setBackground(tint)
                        f = it.font()
                        f.setBold(True)
                        it.setFont(f)
        self.table.setSortingEnabled(True)
        if selected:
            for r in range(self.table.rowCount()):
                it = self.table.item(r, 1)
                if it is not None and it.text() == selected:
                    self.table.selectRow(r)
                    break
        self.table.blockSignals(False)
        total = len(self.state.processes)
        self.table.setVisible(total > 0)
        self.empty.setVisible(total == 0)
        c = self.engine.counts()
        self.count.setText(f"{total} processes  ·  showing {len(rows_p)}  ·  {c['Running']} running  ·  "
                           f"{c['Ready']} ready  ·  {c['Waiting']} waiting  ·  {c['Suspended']} suspended  ·  "
                           f"{c['Completed'] + c['Terminated']} finished")
        self._update_buttons()

    def _selected_pid(self):
        r = self.table.currentRow()
        if r < 0 or not self.table.selectedItems():
            return None
        it = self.table.item(r, 1)
        return it.text() if it is not None else None

    def _selected_process(self):
        pid = self._selected_pid()
        return next((p for p in self.state.processes if p.pid == pid), None) if pid else None

    def _update_buttons(self) -> None:
        p = self._selected_process()
        status = p.status if p else None
        self.suspend_btn.setEnabled(status in ("Ready", "Running", "Waiting"))
        self.resume_btn.setEnabled(status == "Suspended")
        self.end_btn.setEnabled(status is not None and status not in ("Completed", "Terminated"))

    def _context_menu(self, pos) -> None:
        p = self._selected_process()
        if not p:
            return
        menu = QMenu(self)
        a1 = menu.addAction("Suspend")
        a2 = menu.addAction("Resume")
        a3 = menu.addAction("End task")
        a1.setEnabled(self.suspend_btn.isEnabled())
        a2.setEnabled(self.resume_btn.isEnabled())
        a3.setEnabled(self.end_btn.isEnabled())
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is a1:
            self._suspend()
        elif chosen is a2:
            self._resume()
        elif chosen is a3:
            self._end()

    # ---- process control -------------------------------------------------------------
    def _new_task(self) -> None:
        dlg = ProcessDialog(self, default_pid=self.state.next_pid(), lock_pid=True, require_name=True,
                            default_arrival=self.engine.time, default_memory=64, title="Start New Task")
        if dlg.exec() and dlg.result_process:
            self._create_task(dlg.result_process)

    def _create_task(self, proc: Process) -> None:
        try:
            self.state.add_process(proc)            # shared process model (also persisted to the database)
        except ValidationError as e:
            return show_error(self, str(e))
        info = self.engine.admit()
        self._broadcast(True, info.memory_changed)
        where = "now" if proc.arrival <= self.engine.time else f"at t={proc.arrival}"
        self.state.notify(f"Task {proc.name} ({proc.pid}) started - arrives {where}")
        self.event_log.insertItem(0, f"t={self.engine.time}: {proc.pid} ({proc.name}) created")
        self._refresh_all()

    def _run_op(self, op: str, pid: str) -> None:
        try:
            msg = getattr(self.engine, op)(pid)
        except ValidationError as e:
            return show_error(self, str(e), "Cannot do that")
        self.event_log.insertItem(0, f"t={self.engine.time}: {msg}")
        self.state.notify(msg)
        self._broadcast(True, op == "terminate" or op == "resume")
        self._refresh_all()

    def _need_selection(self):
        p = self._selected_process()
        if not p:
            show_error(self, "Select a task in the table first.", "No task selected")
        return p

    def _suspend(self) -> None:
        p = self._need_selection()
        if p:
            self._run_op("suspend", p.pid)

    def _resume(self) -> None:
        p = self._need_selection()
        if p:
            self._run_op("resume", p.pid)

    def _end(self) -> None:
        p = self._need_selection()
        if p and confirm(self, f"End task {p.name} ({p.pid})?\n\nThis only ends the simulated task inside ProcessX "
                               "and releases its simulated memory.", "End task"):
            self._run_op("terminate", p.pid)

    # ================================================================== performance tab
    def _build_performance_tab(self) -> QWidget:
        w = QWidget()
        w.setObjectName("page")
        lay = vbox(spacing=14, margins=(14, 14, 14, 14))
        w.setLayout(lay)
        # ---- CPU
        self.cpu_gauge = RingGauge("simulated", "accent", 150)
        self.p_cpu = StatTile("Total CPU usage", "0%", "simulated")
        self.p_running = StatTile("Running process", "idle")
        self.p_switch = StatTile("Context switches", "0")
        self.p_time = StatTile("Simulation time", "0", "time units")
        self.cpu_chart = LiveLineChart("accent", "%", 100.0, VISIBLE_HISTORY,
                                       "No simulation data yet.\nPress Start Simulation to see CPU usage.")
        self.cpu_plot = self.cpu_chart                      # backwards-compatible alias
        self.ready_chips = ChipRow("ready queue empty")
        self.wait_chips = ChipRow("nothing waiting for memory")
        self.susp_chips = ChipRow("no suspended tasks")
        cpu = Card("CPU performance", "Simulated utilization (share of the last 10 time units the CPU was busy)")
        top = hbox(self.cpu_gauge, FlowGrid([self.p_cpu, self.p_running, self.p_switch, self.p_time], 150), spacing=14)
        cpu.add(top)
        cpu.add(self.cpu_chart)
        for cap, chips in (("Ready queue (front first)", self.ready_chips),
                           ("Waiting queue (blocked on memory)", self.wait_chips), ("Suspended", self.susp_chips)):
            cpu.add(label(cap, role="muted"))
            cpu.add(chips)

        # ---- Memory
        self.mem_gauge = RingGauge("simulated", "accent2", 150)
        self.m_total = StatTile("Total memory", "-")
        self.m_used = StatTile("Used memory", "-")
        self.m_free = StatTile("Available memory", "-")
        self.m_pct = StatTile("Memory usage", "0%")
        self.mem_bar = QProgressBar()
        self.mem_bar.setRange(0, 1000)
        self.mem_chart = LiveLineChart("accent2", "%", 100.0, VISIBLE_HISTORY,
                                       "No simulation data yet.\nPress Start Simulation to see memory usage.")
        self.mem_plot = self.mem_chart
        mem = Card("Memory performance", "Simulated KB allocated by the Main Memory manager")
        mem.add(hbox(self.mem_gauge, FlowGrid([self.m_total, self.m_used, self.m_free, self.m_pct], 150), spacing=14))
        mem.add(label("Memory utilization", role="muted"))
        mem.add(self.mem_bar)
        mem.add(self.mem_chart)
        mem.body.addStretch(1)
        lay.addWidget(ResponsiveRow([cpu, mem], 1050))

        self.event_log = QListWidget()
        self.event_log.setMinimumHeight(130)
        ev = Card("Event log", "Dispatches, preemptions, completions and your actions")
        ev.add(self.event_log)
        lay.addWidget(ev)
        return w

    def _restyle(self) -> None:
        for c in self.cards:
            c.restyle()
        self._refresh_all()

    def _refresh_performance(self) -> None:
        e = self.engine
        has_data = e.time > 0 or bool(self.state.processes and e.memory_stats()["used"] > 0)
        series = e.series()
        details = [f"{int(h[3])} KB of {int(h[4])} KB used" for h in series]
        self.cpu_chart.set_series([(h[0], h[1]) for h in series], has_data=has_data)
        self.mem_chart.set_series([(h[0], h[2]) for h in series], details, has_data=has_data)
        self.p_cpu.set(f"{e.total_cpu():.0f}%", "simulated")
        self.cpu_gauge.set_value(e.total_cpu())
        run = e.running_pid
        name = next((p.name for p in self.state.processes if p.pid == run), "") if run else ""
        self.p_running.set(run or "idle", name)
        self.p_switch.set(e.context_switches)
        self.p_time.set(e.time)
        m = e.memory_stats()
        self.m_total.set(f"{m['total']} KB")
        self.m_used.set(f"{m['used']} KB")
        self.m_free.set(f"{m['free']} KB")
        self.m_pct.set(f"{m['percent']:.1f}%")
        self.mem_gauge.set_value(m["percent"])
        self.mem_bar.setValue(int(m["percent"] * 10))
        self.ready_chips.set_items(e.queue("Ready"))
        self.wait_chips.set_items(e.queue("Waiting"))
        self.susp_chips.set_items(e.queue("Suspended"))

    def _refresh_summary(self) -> None:
        e = self.engine
        c, m = e.counts(), e.memory_stats()
        self.c_total.set(c["Total"], f"{c['Completed'] + c['Terminated']} finished")
        self.c_running.set(c["Running"], f"{c['Ready']} ready")
        self.c_cpu.set(f"{e.total_cpu():.0f}%")
        self.c_mem.set(f"{m['percent']:.0f}%", f"{m['used']} / {m['total']} KB")
        self.c_switch.set(e.context_switches)
        self.c_time.set(e.time)

    # ================================================================== resources tab
    def _build_resources_tab(self) -> QWidget:
        w = QWidget()
        w.setObjectName("page")
        lay = vbox(spacing=14, margins=(14, 14, 14, 14))
        w.setLayout(lay)
        self.r_total = StatTile("Total processes", "0")
        self.r_running = StatTile("Running", "0")
        self.r_susp = StatTile("Suspended", "0")
        self.r_done = StatTile("Completed", "0", "")
        self.r_ready = StatTile("Ready / waiting", "0")
        lay.addWidget(FlowGrid([self.r_total, self.r_running, self.r_susp, self.r_done, self.r_ready], 150))
        self.res_table = make_table(["Process", "CPU", "CPU %", "Memory", "Memory (KB)"], selectable=False)
        self.res_table.setMinimumHeight(240)
        rc = Card("Resource usage per process", "Bars show CPU share (last 10 time units) and share of total simulated memory")
        rc.add(self.res_table)
        lay.addWidget(rc)
        self.cpu_bars = BarChart("%", 100.0, "No processes to chart yet.")
        self.mem_bars = BarChart(" KB", None, "No processes to chart yet.")
        c1, c2 = Card("CPU usage per process"), Card("Memory usage per process")
        c1.add(self.cpu_bars)
        c2.add(self.mem_bars)
        lay.addWidget(ResponsiveRow([c1, c2], 900))
        return w

    def _refresh_resources(self) -> None:
        e = self.engine
        c = e.counts()
        self.r_total.set(c["Total"])
        self.r_running.set(c["Running"])
        self.r_susp.set(c["Suspended"])
        self.r_done.set(c["Completed"], f"{c['Terminated']} terminated")
        self.r_ready.set(f"{c['Ready']} / {c['Waiting']}")
        procs = self.state.processes
        pids = tuple(p.pid for p in procs)
        total_mem = max(e.memory_stats()["total"], 1)
        if pids != self._res_pids:                           # (re)build progress-bar rows only when the list changes
            self._res_pids = pids
            self.res_table.setRowCount(len(procs))
            self._bars = []
            for r, p in enumerate(procs):
                cb, mb = QProgressBar(), QProgressBar()
                cb.setRange(0, 1000)
                mb.setRange(0, 1000)
                self.res_table.setCellWidget(r, 1, cb)
                self.res_table.setCellWidget(r, 3, mb)
                self._bars.append((cb, mb))
        for r, p in enumerate(procs):
            cpu, mem = e.cpu_usage(p.pid), e.memory_usage(p.pid)
            cb, mb = self._bars[r]
            cb.setValue(int(cpu * 10))
            mb.setValue(int(mem / total_mem * 1000))
            self.res_table.setItem(r, 0, self._item(f"{p.name} ({p.pid})"))
            self.res_table.setItem(r, 2, self._item(f"{cpu:.1f}"))
            self.res_table.setItem(r, 4, self._item(str(mem)))
        names = [p.pid for p in procs]
        colors = [styles.pid_color(n) for n in names]
        self.cpu_bars.set_bars([(n, e.cpu_usage(n), styles.pid_color(n)) for n in names])
        self.mem_bars.set_bars([(n, float(e.memory_usage(n)), styles.pid_color(n)) for n in names])

    @staticmethod
    def _item(text: str):
        from PySide6.QtWidgets import QTableWidgetItem
        it = QTableWidgetItem(text)
        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        return it

    # ================================================================== refresh plumbing
    def _refresh_visible(self) -> None:
        set_badge(self.time_badge, f"t = {self.engine.time}", "")
        self._set_run_badge()
        self._refresh_summary()
        i = self.tabs.currentIndex()
        if i == 0:
            self._refresh_table()
        elif i == 1:
            self._refresh_performance()
        elif i == 2:
            self._refresh_resources()

    def _refresh_all(self) -> None:
        self.engine.touch()                 # graphs reflect start / suspend / resume / end immediately, even when paused
        self._refresh_summary()
        self._refresh_table()
        self._refresh_performance()
        self._refresh_resources()
        set_badge(self.time_badge, f"t = {self.engine.time}", "")
        self._set_run_badge()

    def refresh(self) -> None:
        self._refresh_all()
