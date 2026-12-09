"""Dashboard: every number is computed from live application state."""
from __future__ import annotations

from PySide6.QtWidgets import QWidget

from ui import styles
from ui.components.charts import BarChart, LiveLineChart
from ui.components.widgets import (BasePage, Card, StatTile, badge, button, fill_table, hbox, label, make_table,
                                   set_badge, vbox)

QUICK = [("CPU Scheduling", "Compare scheduling policies"), ("Live Execution", "Watch a schedule run"),
         ("Task Manager Simulation", "Monitor and control simulated tasks"),
         ("Main Memory", "Allocate partitions"), ("Virtual Memory", "Page replacement"),
         ("Deadlock Management", "Banker's algorithm"), ("File System", "Allocation methods")]


class DashboardPage(BasePage):
    title = "Dashboard"

    def __init__(self, state):
        super().__init__(state)
        self.heading("Dashboard", "Visualize. Execute. Understand.")
        names = (("total", "Total processes"), ("running", "Running"), ("waiting", "Waiting"), ("done", "Completed"),
                 ("cpu", "CPU utilization"))
        names2 = (("mem_total", "Total memory"), ("mem_used", "Used memory"), ("mem_free", "Available memory"),
                  ("deadlock", "Deadlock status"))
        self.t = {k: StatTile(c) for k, c in names + names2}
        self.root.addLayout(hbox(*[self.t[k] for k, _ in names], spacing=12))
        self.root.addLayout(hbox(*[self.t[k] for k, _ in names2], spacing=12))

        self.cpu_plot = LiveLineChart("accent", "%", 100.0, 0,
                                      "No scheduling run yet.\nOpen CPU Scheduling and press Run.")
        self.cpu_plot.setMinimumHeight(230)
        cc = Card("CPU utilization", "Cumulative utilization of the most recent scheduling run")
        cc.add(self.cpu_plot)
        self.mem_plot = BarChart(" KB", None, "No memory allocated yet.\nAllocate processes in Main Memory.")
        self.mem_plot.setMinimumHeight(230)
        mc = Card("Memory usage", "Allocated memory per process (simulated)")
        mc.add(self.mem_plot)
        self.root.addLayout(hbox(cc, mc, spacing=16))

        self.activity = make_table(["Recent activity"])
        self.activity.setMinimumHeight(220)
        ac = Card("Recent process activity")
        ac.add(self.activity)
        self.history = make_table(["When", "Module", "Algorithm"])
        self.history.setMinimumHeight(220)
        hc = Card("Recent simulation history")
        hc.add(self.history)
        self.root.addLayout(hbox(ac, hc, spacing=16))

        qc = Card("Quick access")
        grid = hbox(spacing=10)
        for name, hint in QUICK:
            b = button(name, on_click=lambda n=name: self.state.navigate.emit(n))
            b.setToolTip(hint)
            grid.addWidget(b)
        qc.add(grid)
        self.status = label("", role="muted", wrap=True)
        qc.add(self.status)
        self.root.addWidget(qc)
        for sig in (state.processes_changed, state.simulation_changed, state.memory_changed,
                    state.deadlock_changed, state.history_changed, state.notification):
            sig.connect(self.refresh)
        self.refresh()

    def refresh(self, *_) -> None:
        s = self.state
        procs = s.processes
        count = lambda *st: sum(1 for p in procs if p.status in st)
        self.t["total"].set(len(procs))
        self.t["running"].set(count("Running"))
        self.t["waiting"].set(count("New", "Ready", "Waiting"), "ready or not yet arrived")
        self.t["done"].set(count("Completed"))
        last = s.last_schedule
        self.t["cpu"].set(f"{last.summary['cpu_utilization']:.1f}%" if last else "-", last.label if last else "no run yet")
        m = s.mem.snapshot()
        self.t["mem_total"].set(f"{m['total']} KB", "simulated")
        self.t["mem_used"].set(f"{m['allocated']} KB", f"{m['utilization']:.1f}% utilization")
        self.t["mem_free"].set(f"{m['free']} KB")
        self.t["deadlock"].set(s.deadlock_status)
        # cpu curve: cumulative utilization of the last scheduling run (starts at t = 0)
        pts = []
        if last:
            busy = 0
            pts = [(0, 0.0)]
            for seg in last.segments:
                for t in range(seg.start, seg.end):
                    busy += 0 if seg.is_idle else 1
                    pts.append((t + 1, busy / (t + 1) * 100))
        self.cpu_plot.set_series(pts, has_data=bool(pts))
        usage = sorted(m["by_process"].items())
        self.mem_plot.set_bars([(k, float(v), styles.pid_color(k)) for k, v in usage if v > 0])
        fill_table(self.activity, [[n] for n in s.notifications[:8]] or [["No activity yet - run a simulation."]])
        fill_table(self.history, [[h["created"], h["module"], h["algorithm"]] for h in s.db.history(8)])
        tasks = len(s.tasks)
        self.status.setText(f"System status: {len(procs)} process(es) and {tasks} real-time task(s) defined. "
                            f"{len(s.cpu_samples)} CPU simulation(s) run this session. All values are simulated.")
