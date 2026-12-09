"""CPU Scheduling page: pick an algorithm, edit the inputs, run, inspect, compare and export."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFileDialog, QSpinBox, QTabWidget, QTextEdit

from algorithms import edf, fcfs, priority, rate_monotonic, round_robin, sjf, srtf
from algorithms.scheduling_common import ALGORITHM_LABELS
from core.process_model import SAMPLE_REALTIME_TASKS, Process, ValidationError
from reports import report_generator
from ui import styles
from ui.components.charts import GanttWidget
from ui.components.dialogs import ProcessDialog
from ui.components.widgets import (BasePage, Card, StatTile, button, confirm, fill_table, hbox, info_banner,
                                   label, make_table, show_error, vbox)

ALGOS = [("fcfs", "FIFO / FCFS"), ("sjf", "SJF (Non-Preemptive)"), ("srtf", "SRTF (Preemptive)"),
         ("rr", "Round Robin"), ("priority_np", "Priority (Non-Preemptive)"), ("priority_p", "Priority (Preemptive)"),
         ("edf", "EDF - Earliest Deadline First"), ("rms", "RMS - Rate Monotonic")]
DESCRIPTIONS = {"fcfs": fcfs.DESCRIPTION, "sjf": sjf.DESCRIPTION, "srtf": srtf.DESCRIPTION,
                "rr": round_robin.DESCRIPTION, "priority_np": priority.DESCRIPTION, "priority_p": priority.DESCRIPTION,
                "edf": edf.DESCRIPTION, "rms": rate_monotonic.DESCRIPTION}
CLASSIC = ["fcfs", "sjf", "srtf", "rr", "priority_np", "priority_p"]


def run_algorithm(key: str, procs, tasks, quantum: int):
    if key == "fcfs": return fcfs.schedule(procs)
    if key == "sjf": return sjf.schedule(procs)
    if key == "srtf": return srtf.schedule(procs)
    if key == "rr": return round_robin.schedule(procs, quantum)
    if key == "priority_np": return priority.schedule(procs, False)
    if key == "priority_p": return priority.schedule(procs, True)
    if key == "edf": return edf.schedule(tasks)
    if key == "rms": return rate_monotonic.schedule(tasks)
    raise ValidationError("Unknown algorithm.")


class SchedulingPage(BasePage):
    title = "CPU Scheduling"

    def __init__(self, state):
        super().__init__(state)
        self.result = None
        self.heading("CPU Scheduling", "Run nine classic and real-time scheduling policies on the same workload.")

        # --- algorithm card
        self.algo = QComboBox()
        for k, name in ALGOS:
            self.algo.addItem(name, k)
        self.quantum = QSpinBox()
        self.quantum.setRange(1, 1000)
        self.quantum.setValue(int(state.db.get_setting("quantum") or 2))
        self.quantum_label = label("Time quantum", role="muted")
        self.desc = label("", role="muted", wrap=True)
        algo_card = Card("Algorithm")
        algo_card.setMaximumWidth(330)
        algo_card.setMinimumWidth(290)
        for w in (self.algo, self.desc, self.quantum_label, self.quantum):
            algo_card.add(w)
        self.run_btn = button("Run simulation", "primary", "play", self._run)
        algo_card.add(self.run_btn)
        algo_card.add(button("Compare all algorithms", on_click=self._compare))
        algo_card.body.addStretch(1)

        # --- input card
        self.input_title = label("Processes", object_name="sectionTitle")
        self.input_table = make_table(["PID", "Name", "Arrival", "Burst", "Priority", "Memory"])
        self.input_table.doubleClicked.connect(lambda *_: self._edit())
        inp = Card()
        inp.add(hbox(self.input_title, None, button("Add", icon="plus", on_click=self._add),
                     button("Edit", icon="edit", on_click=self._edit),
                     button("Delete", "danger", "trash", self._delete),
                     button("Samples", on_click=self._samples)))
        inp.add(self.input_table)
        self.input_table.setMinimumHeight(180)
        self.root.addLayout(hbox(algo_card, inp, spacing=16))

        # --- metric tiles
        self.tiles = {k: StatTile(c) for k, c in (
            ("avg_waiting", "Avg waiting"), ("avg_turnaround", "Avg turnaround"), ("avg_response", "Avg response"),
            ("cpu_utilization", "CPU utilization"), ("throughput", "Throughput"),
            ("context_switches", "Context switches"), ("deadline_misses", "Deadline misses"))}
        self.root.addLayout(hbox(*self.tiles.values(), spacing=12))

        # --- gantt
        self.gantt = GanttWidget()
        self.block_info = label("Click a block in the chart to inspect it.", role="muted")
        self.gantt.blockClicked.connect(self._block)
        g = Card("Gantt chart", "Exact execution timeline produced by the algorithm")
        g.add(self.gantt)
        g.add(self.block_info)
        self.root.addWidget(g)

        # --- result tabs
        self.results = make_table(["Process", "Arrival", "Burst", "Start", "Completion", "Turnaround", "Waiting",
                                   "Response", "Deadline", "Missed"])
        self.compare_table = make_table(["Algorithm", "Avg waiting", "Avg turnaround", "Avg response",
                                         "CPU util %", "Context switches"])
        self.analysis = QTextEdit()
        self.analysis.setReadOnly(True)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.results, "Per-process results")
        self.tabs.addTab(self.compare_table, "Algorithm comparison")
        self.tabs.addTab(self.analysis, "Analysis")
        self.tabs.setMinimumHeight(260)
        self.root.addWidget(self.tabs)

        # --- actions
        self.root.addLayout(hbox(None, button("Open in live simulator", icon="play", on_click=self._live),
                                 button("Export CSV", icon="download", on_click=self._csv),
                                 button("Export PDF", icon="download", on_click=self._pdf)))
        self.algo.currentIndexChanged.connect(self._algo_changed)
        state.processes_changed.connect(self._fill_inputs)
        self._algo_changed()

    # ---- helpers ----------------------------------------------------------------
    @property
    def key(self) -> str:
        return self.algo.currentData()

    @property
    def realtime(self) -> bool:
        return self.key in ("edf", "rms")

    def _algo_changed(self) -> None:
        self.desc.setText(DESCRIPTIONS[self.key])
        rr = self.key == "rr"
        self.quantum.setVisible(rr)
        self.quantum_label.setVisible(rr)
        self._fill_inputs()

    def _fill_inputs(self) -> None:
        rt = self.realtime
        heads = (["Task", "Name", "Phase", "Exec (C)", "Period (T)", "Deadline (D)", "Memory"] if rt else
                 ["PID", "Name", "Arrival", "Burst", "Priority", "Memory"])
        self.input_table.setColumnCount(len(heads))
        self.input_table.setHorizontalHeaderLabels(heads)
        self.input_title.setText("Periodic tasks" if rt else "Processes")
        items = self.state.tasks if rt else self.state.processes
        rows = [[p.pid, p.name, p.arrival, p.burst, p.period, p.deadline or p.period, p.memory] if rt else
                [p.pid, p.name, p.arrival, p.burst, p.priority, p.memory] for p in items]
        fill_table(self.input_table, rows)

    def _items(self):
        return self.state.tasks if self.realtime else self.state.processes

    def _selected(self):
        r = self.input_table.currentRow()
        if r < 0 or not self.input_table.selectedItems():
            return None
        return next((p for p in self._items() if p.pid == self.input_table.item(r, 0).text()), None)

    # ---- input editing ----------------------------------------------------------
    def _add(self) -> None:
        rt = self.realtime
        pid_prefix = "T" if rt else "P"
        used = {p.pid for p in self._items()}
        n = 1
        while f"{pid_prefix}{n}" in used:
            n += 1
        dlg = ProcessDialog(self, default_pid=f"{pid_prefix}{n}", realtime=rt,
                            show_priority=self.key.startswith("priority"))
        if not (dlg.exec() and dlg.result_process):
            return
        try:
            if rt:
                if dlg.result_process.pid in used:
                    raise ValidationError(f"Task {dlg.result_process.pid} already exists.")
                self.state.tasks.append(dlg.result_process)
                self._fill_inputs()
            else:
                self.state.add_process(dlg.result_process)
        except ValidationError as e:
            show_error(self, str(e))

    def _edit(self) -> None:
        p = self._selected()
        if not p:
            return show_error(self, "Select a row first.")
        dlg = ProcessDialog(self, p, realtime=self.realtime, show_priority=self.key.startswith("priority"))
        if not (dlg.exec() and dlg.result_process):
            return
        try:
            if self.realtime:
                i = self.state.tasks.index(p)
                if dlg.result_process.pid != p.pid and any(t.pid == dlg.result_process.pid for t in self.state.tasks):
                    raise ValidationError("That task ID already exists.")
                self.state.tasks[i] = dlg.result_process
                self._fill_inputs()
            else:
                self.state.update_process(p.pid, dlg.result_process)
        except ValidationError as e:
            show_error(self, str(e))

    def _delete(self) -> None:
        p = self._selected()
        if not p:
            return show_error(self, "Select a row first.")
        if self.realtime:
            self.state.tasks.remove(p)
            self._fill_inputs()
        elif confirm(self, f"Delete process {p.pid}?"):
            self.state.delete_process(p.pid)

    def _samples(self) -> None:
        if self.realtime:
            self.state.tasks = [Process.from_dict(t.to_dict()) for t in SAMPLE_REALTIME_TASKS]
            self._fill_inputs()
        else:
            self.state.load_samples()

    # ---- running ----------------------------------------------------------------
    def _run(self) -> None:
        try:
            res = run_algorithm(self.key, self.state.processes, self.state.tasks, self.quantum.value())
        except ValidationError as e:
            return show_error(self, str(e))
        self.result = res
        self.state.db.set_setting("quantum", self.quantum.value())
        self.state.record_schedule(res, {"algorithm": self.key, "quantum": self.quantum.value() if self.key == "rr" else None,
                                         "input": [p.to_dict() for p in self._items()]})
        self.state.live_result = res
        self._show(res)
        self.state.notify(f"{res.label}: avg waiting {res.summary['avg_waiting']:.2f}")

    def _show(self, res) -> None:
        s = res.summary
        self.tiles["avg_waiting"].set(f"{s['avg_waiting']:.2f}")
        self.tiles["avg_turnaround"].set(f"{s['avg_turnaround']:.2f}")
        self.tiles["avg_response"].set(f"{s['avg_response']:.2f}")
        self.tiles["cpu_utilization"].set(f"{s['cpu_utilization']:.1f}%", f"idle {s['idle_time']} units")
        self.tiles["throughput"].set(f"{s['throughput']:.3f}", "jobs per time unit")
        self.tiles["context_switches"].set(s["context_switches"])
        self.tiles["deadline_misses"].set(s["deadline_misses"])
        self.gantt.set_data(res.segments, s["total_time"])
        self.block_info.setText("Click a block in the chart to inspect it.")
        t = styles.tokens()
        rows = [[m.pid, m.arrival, m.burst, m.first_start, m.completion, m.turnaround, m.waiting, m.response,
                 m.deadline if m.deadline is not None else "-", "YES" if m.missed else "no"] for m in res.metrics]
        fill_table(self.results, rows, colors={(i, 9): t["danger"] for i, m in enumerate(res.metrics) if m.missed})
        self.analysis.setHtml(self._analysis_html(res))
        self.tabs.setCurrentIndex(2 if res.analysis and self.realtime else 0)

    def _analysis_html(self, res) -> str:
        if not res.analysis:
            return ("<p>No real-time analysis for this algorithm. Select <b>EDF</b> or <b>RMS</b> to see "
                    "utilization, feasibility and schedulability tests.</p>")
        a = res.analysis
        html = f"<h3>{res.label} analysis</h3><p>Utilization U = <b>{a['utilization'] * 100:.1f}%</b></p>"
        if "bound" in a:
            ok = "passes" if a["passes_bound"] else "does not pass"
            html += (f"<p>Liu-Layland bound for {len(a['priority_order'])} tasks: {a['bound'] * 100:.1f}% - the set {ok} "
                     f"this sufficient test.</p><p>Priority order (shortest period first): {', '.join(a['priority_order'])}</p>"
                     f"<p>Exact response-time analysis: <b>{'schedulable' if a['schedulable'] else 'NOT schedulable'}</b></p><ul>")
            for pid, v in a["response_times"].items():
                html += f"<li>{pid}: worst-case response {v['response']} vs deadline {v['deadline']} - {'ok' if v['ok'] else 'MISS'}</li>"
            html += "</ul>"
        else:
            html += (f"<p>Density = {a['density'] * 100:.1f}%. Test used: {a['test']}.</p>"
                     f"<p>Feasible under EDF: <b>{'yes' if a['feasible'] else 'NO'}</b></p>")
        html += f"<p>Deadline misses observed in the simulation: <b>{res.summary['deadline_misses']}</b></p><hr>"
        return html + "<pre>" + rate_monotonic.EDF_VS_RMS.replace("<", "&lt;") + "</pre>"

    def _block(self, info: dict) -> None:
        who = "CPU idle" if info["idle"] else f"Process {info['pid']}"
        self.block_info.setText(f"{who}: start {info['start']}, end {info['end']}, duration {info['duration']}")

    def _compare(self) -> None:
        if not self.state.processes:
            return show_error(self, "Add or load processes first.")
        rows, summary = [], {}
        try:
            for k in CLASSIC:
                r = run_algorithm(k, self.state.processes, self.state.tasks, self.quantum.value())
                s = r.summary
                label_ = r.label + (f" (q={self.quantum.value()})" if k == "rr" else "")
                rows.append([label_, round(s["avg_waiting"], 2), round(s["avg_turnaround"], 2),
                             round(s["avg_response"], 2), round(s["cpu_utilization"], 1), s["context_switches"]])
                summary[label_] = {x: s[x] for x in ("avg_waiting", "avg_turnaround", "avg_response",
                                                     "cpu_utilization", "context_switches")}
        except ValidationError as e:
            return show_error(self, str(e))
        best = min(range(len(rows)), key=lambda i: rows[i][1])
        fill_table(self.compare_table, rows, colors={(best, c): styles.tokens()["success"] for c in range(6)})
        self.state.comparison = summary
        self.state.simulation_changed.emit()
        self.tabs.setCurrentIndex(1)
        self.state.notify(f"Best average waiting time: {rows[best][0]}")

    def _live(self) -> None:
        if not self.result:
            return show_error(self, "Run a simulation first.")
        self.state.live_result = self.result
        self.state.navigate.emit("Live Execution")

    def _csv(self) -> None:
        if not self.result:
            return show_error(self, "Run a simulation first.")
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV", "schedule.csv", "CSV files (*.csv)")
        if path:
            report_generator.export_metrics_csv(self.result, path)
            self.state.notify(f"Exported {path}")

    def _pdf(self) -> None:
        if not self.result:
            return show_error(self, "Run a simulation first.")
        path, _ = QFileDialog.getSaveFileName(self, "Export PDF", "schedule-report.pdf", "PDF files (*.pdf)")
        if not path:
            return
        try:
            report_generator.export_pdf(self.result, path)
            self.state.notify(f"Exported {path}")
        except ImportError:
            show_error(self, "PDF export needs the 'reportlab' package:  pip install reportlab")
