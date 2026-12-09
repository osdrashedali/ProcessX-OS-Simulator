"""Live Execution page: watch a schedule unfold tick by tick (QTimer driven, never blocks the GUI)."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QComboBox, QFrame, QListWidget, QProgressBar, QSlider, QSpinBox

from core.process_model import ValidationError
from core.simulation_engine import SimulationEngine
from ui import styles
from ui.components.charts import GanttWidget
from ui.components.widgets import (BasePage, Card, ChipRow, StatTile, button, fill_table, hbox, label, make_table,
                                   show_error, vbox)
from ui.scheduling_ui import ALGOS, run_algorithm


class ExecutionPage(BasePage):
    title = "Live Execution"

    def __init__(self, state):
        super().__init__(state)
        self.engine = None
        self._loaded = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.heading("Live Execution", "Step through the scheduler's real timeline and watch every state change.")

        # source selection
        self.algo = QComboBox()
        for k, n in ALGOS:
            self.algo.addItem(n, k)
        self.quantum = QSpinBox()
        self.quantum.setRange(1, 1000)
        self.quantum.setValue(2)
        self.quantum.setPrefix("q = ")
        src = Card()
        src.add(hbox(label("Algorithm", role="muted"), self.algo, self.quantum,
                     button("Prepare simulation", on_click=self._prepare), None))

        # controls
        self.start_btn = button("Start", "primary", "play", self._start)
        self.pause_btn = button("Pause", icon="pause", on_click=self._pause)
        self.step_btn = button("Step", icon="step", on_click=self._step)
        self.reset_btn = button("Reset", icon="reset", on_click=self._reset)
        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(1, 20)
        self.speed.setValue(int(state.db.get_setting("speed") or 5))
        self.speed.setFixedWidth(160)
        self.speed_label = label("", role="muted")
        self.speed.valueChanged.connect(self._speed_changed)
        ctl = Card()
        ctl.add(hbox(self.start_btn, self.pause_btn, self.step_btn, self.reset_btn, None,
                     label("Speed", role="muted"), self.speed, self.speed_label))
        self.root.addWidget(src)
        self.root.addWidget(ctl)

        # live tiles
        self.t_time = StatTile("Simulation time", "0", "of 0")
        self.t_cpu = StatTile("Running process", "idle", "")
        self.t_switch = StatTile("Context switches", "0")
        self.t_done = StatTile("Completed", "0", "of 0")
        self.root.addLayout(hbox(self.t_time, self.t_cpu, self.t_switch, self.t_done, spacing=12))

        # gantt
        self.gantt = GanttWidget()
        g = Card("Live Gantt chart", "The cyan cursor marks the current time")
        g.add(self.gantt)
        self.root.addWidget(g)

        # queues + remaining table + log
        self.cpu_box = QFrame()
        self.cpu_box.setFixedHeight(54)
        self.cpu_label = label("CPU idle")
        self.cpu_progress = QProgressBar()
        self.cpu_progress.setTextVisible(False)
        cb = vbox(self.cpu_label, self.cpu_progress, spacing=4, margins=(12, 8, 12, 8))
        self.cpu_box.setLayout(cb)
        self.ready_chips = ChipRow("ready queue empty")
        self.waiting_chips = ChipRow("none - all processes have arrived")
        self.done_chips = ChipRow("none yet")
        q = Card("Queues")
        for title, w in (("Running on CPU", self.cpu_box), ("Ready queue (front first)", self.ready_chips),
                         ("Waiting - not yet arrived", self.waiting_chips), ("Completed", self.done_chips)):
            q.add(label(title, role="muted"))
            q.add(w)
        q.body.addStretch(1)
        self.remaining = make_table(["Process", "State", "Remaining", "Burst"])
        self.remaining.setMinimumHeight(190)
        r = Card("Remaining burst time")
        r.add(self.remaining)
        self.log = QListWidget()
        self.log.setMinimumHeight(190)
        lg = Card("Process state changes")
        lg.add(self.log)
        self.root.addLayout(hbox(q, vbox(r, lg, spacing=16), spacing=16))
        self._speed_changed()
        self._update_ui()
        state.sim_owner_changed.connect(self._owner_changed)

    def _owner_changed(self, owner: str) -> None:
        if owner != "live" and self.engine and self.engine.running:
            self._pause()                      # the Task Manager simulation took over the process states

    # ---- loading ------------------------------------------------------------------
    def refresh(self) -> None:
        if self.state.live_result is not None and self.state.live_result is not self._loaded:
            self._load(self.state.live_result)

    def _prepare(self) -> None:
        try:
            res = run_algorithm(self.algo.currentData(), self.state.processes, self.state.tasks, self.quantum.value())
        except ValidationError as e:
            return show_error(self, str(e))
        self.state.live_result = res
        self._load(res)

    def _load(self, res) -> None:
        self.timer.stop()
        self._loaded = res
        self.engine = SimulationEngine(res)
        self.log.clear()
        self.heading_note = res.label
        i = self.algo.findData(res.algorithm)
        if i >= 0:
            self.algo.setCurrentIndex(i)
        self._set_statuses(reset=True)
        self._update_ui()

    # ---- controls -----------------------------------------------------------------
    def _need_engine(self) -> bool:
        if self.engine is None:
            show_error(self, "Prepare a simulation first (or run one on the CPU Scheduling page).")
            return False
        return True

    def _start(self) -> None:
        if not self._need_engine():
            return
        self.state.claim_simulation("live")
        if self.engine.finished:
            self._reset()
        self.engine.start()
        self.timer.start()
        self._update_ui()

    def _pause(self) -> None:
        if self.engine:
            self.engine.pause()
        self.timer.stop()
        self._update_ui()

    def _step(self) -> None:
        if self._need_engine():
            self.state.claim_simulation("live")
            self.timer.stop()
            self.engine.pause()
            self._advance()

    def _reset(self) -> None:
        self.timer.stop()
        if self.engine:
            self.engine.reset()
            self.log.clear()
            self._set_statuses(reset=True)
        self._update_ui()

    def _speed_changed(self) -> None:
        v = self.speed.value()
        self.timer.setInterval(max(30, int(1100 / v)))
        self.speed_label.setText(f"{v}x")
        self.state.db.set_setting("speed", v)

    def _tick(self) -> None:
        self._advance()

    def _advance(self) -> None:
        st = self.engine.step()
        if st is None:
            self.timer.stop()
        else:
            for ev in self.engine.result.trace[self.engine.position - 1].events:
                self.log.insertItem(0, f"t={self.engine.position - 1}: {ev}")
            if self.engine.finished:
                self.timer.stop()
                for ev in st.events:
                    self.log.insertItem(0, f"t={st.time}: {ev}")
                self.state.notify(f"Live simulation finished at t={st.time}")
        self._set_statuses()
        self._update_ui()

    # ---- state mirroring ------------------------------------------------------------
    def _set_statuses(self, reset: bool = False) -> None:
        if not self.engine:
            return
        st = self.engine.state
        mapping = {}
        for p in self.state.processes:
            if reset:
                mapping[p.pid] = "New"
            elif p.pid in st.completed:
                mapping[p.pid] = "Completed"
            elif st.running == p.pid:
                mapping[p.pid] = "Running"
            elif p.pid in st.ready:
                mapping[p.pid] = "Ready"
            else:
                mapping[p.pid] = "New"
            if p.pid in st.remaining:
                p.remaining = st.remaining[p.pid]
        self.state.set_statuses(mapping, persist=self.engine.finished or reset)

    def _update_ui(self) -> None:
        e = self.engine
        running = bool(e and e.running)
        self.start_btn.setEnabled(e is not None and not running)
        self.pause_btn.setEnabled(running)
        self.step_btn.setEnabled(e is not None and not e.finished)
        if e is None:
            self.gantt.clear()
            return
        st, total = e.state, e.total_ticks
        done = len(st.completed)
        n = len(e.result.metrics)
        self.t_time.set(e.position, f"of {total}")
        self.t_cpu.set(st.running or ("idle" if not e.finished else "finished"), e.result.label)
        self.t_switch.set(e.context_switches_so_far())
        self.t_done.set(done, f"of {n}")
        self.gantt.set_data(e.result.segments, total, visible=e.position)
        rem = {k: v for k, v in st.remaining.items() if v}
        self.ready_chips.set_items(st.ready, {k: f"{st.remaining[k]} left" for k in st.ready})
        self.waiting_chips.set_items(st.waiting)
        self.done_chips.set_items(st.completed)
        t = styles.tokens()
        if st.running:
            col = styles.pid_color(st.running)
            burst = next(m.burst for m in e.result.metrics if m.pid == st.running)
            self.cpu_box.setStyleSheet(f"QFrame {{ background: {col}; border-radius: 8px; }} QLabel {{ color: white; font-weight: 600; }}")
            self.cpu_label.setText(f"{st.running}  -  {st.remaining[st.running]} of {burst} units remaining")
            self.cpu_progress.setRange(0, burst)
            self.cpu_progress.setValue(burst - st.remaining[st.running])
        else:
            self.cpu_box.setStyleSheet(f"QFrame {{ background: {t['surface2']}; border-radius: 8px; border: 1px dashed {t['border']}; }}")
            self.cpu_label.setText("CPU idle" if not e.finished else "All processes finished")
            self.cpu_progress.setValue(0)
        rows, colors = [], {}
        for i, m in enumerate(e.result.metrics):
            state_ = ("Completed" if m.pid in st.completed else "Running" if st.running == m.pid else
                      "Ready" if m.pid in st.ready else "Not arrived" if m.pid in st.waiting else "Ready")
            rows.append([m.pid, state_, st.remaining[m.pid], m.burst])
            colors[(i, 0)] = styles.pid_color(m.pid)
        fill_table(self.remaining, rows, colors=colors)
