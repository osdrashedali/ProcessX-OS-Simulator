"""Analytics & Reports: comparisons, history, and PDF / CSV export."""
from __future__ import annotations

from collections import Counter

from PySide6.QtWidgets import QFileDialog, QTabWidget, QWidget

from reports import report_generator
from ui import styles
from ui.components.widgets import (BasePage, Card, button, confirm, fill_table, hbox, label, make_plot, make_table,
                                   show_error, vbox)


def _tab(*widgets) -> QWidget:
    w = QWidget()
    w.setObjectName("page")
    w.setLayout(vbox(*widgets, spacing=14, margins=(14, 14, 14, 14)))
    return w


class AnalyticsPage(BasePage):
    title = "Analytics & Reports"

    def __init__(self, state):
        super().__init__(state)
        self.heading("Analytics & Reports", "Compare algorithms using the results of your own simulations.")
        self.tabs = QTabWidget()
        self.root.addWidget(self.tabs)
        self.root.setStretch(self.root.count() - 1, 1)

        self.cpu_t = make_table(["Algorithm", "Avg waiting", "Avg turnaround", "Avg response", "CPU util %", "Context switches"])
        self.cpu_plot = make_plot("Avg waiting time", "", 220)
        self.tabs.addTab(_tab(Card("CPU scheduling comparison", "Run 'Compare all algorithms' on the CPU Scheduling page"), self.cpu_t, self.cpu_plot), "CPU scheduling")
        self.mem_t = make_table(["Strategy", "Placed", "Failed", "Utilization %", "Internal frag.", "External frag."])
        self.tabs.addTab(_tab(label("Memory allocation strategies (from the Main Memory comparison)", role="muted"), self.mem_t), "Memory")
        self.pf_t = make_table(["Algorithm", "Faults", "Hits", "Hit ratio"])
        self.pf_plot = make_plot("Page faults", "", 220)
        self.tabs.addTab(_tab(self.pf_t, self.pf_plot), "Page faults")
        self.dl_t = make_table(["When", "Analysis", "Result"])
        self.tabs.addTab(_tab(self.dl_t), "Deadlock")
        self.fa_t = make_table(["Method", "Files", "Total blocks used", "Total size (KB)"])
        self.tabs.addTab(_tab(label("Based on the files currently on the simulated disk", role="muted"), self.fa_t), "File allocation")
        self.hist_t = make_table(["When", "Module", "Algorithm", "Summary"])
        self.tabs.addTab(_tab(self.hist_t), "Simulation history")

        self.root.addLayout(hbox(None, button("Export last schedule as PDF", icon="download", on_click=self._pdf),
                                 button("Export last schedule as CSV", icon="download", on_click=self._csv),
                                 button("Export history CSV", icon="download", on_click=self._hist_csv),
                                 button("Clear history", "danger", on_click=self._clear)))
        for sig in (state.simulation_changed, state.history_changed):
            sig.connect(self.refresh)
        self.refresh()

    def refresh(self, *_) -> None:
        s = self.state
        rows = [[k, round(v["avg_waiting"], 2), round(v["avg_turnaround"], 2), round(v["avg_response"], 2),
                 round(v["cpu_utilization"], 1), v["context_switches"]] for k, v in s.comparison.items()]
        fill_table(self.cpu_t, rows)
        import pyqtgraph as pg
        self.cpu_plot.clear()
        if rows:
            self.cpu_plot.addItem(pg.BarGraphItem(x=list(range(len(rows))), height=[r[1] for r in rows], width=0.6,
                                                  brush=styles.tokens()["accent"]))
            self.cpu_plot.getAxis("bottom").setTicks([[(i, r[0].split(" (")[0][:10]) for i, r in enumerate(rows)]])
        names = {"first_fit": "First Fit", "best_fit": "Best Fit", "worst_fit": "Worst Fit"}
        fill_table(self.mem_t, [[names[r["strategy"]], r["placed"], r["failed"], round(r["utilization"], 1), r["internal"], r["external"]]
                                for r in s.alloc_results])
        vm = s.vm_stats
        fill_table(self.pf_t, [[a, v["faults"], v["hits"], f"{v['hit_ratio'] * 100:.1f}%"] for a, v in vm.items()])
        self.pf_plot.clear()
        if vm:
            self.pf_plot.addItem(pg.BarGraphItem(x=list(range(len(vm))), height=[v["faults"] for v in vm.values()], width=0.6,
                                                 brush=styles.tokens()["accent2"]))
            self.pf_plot.getAxis("bottom").setTicks([list(enumerate(vm))])
        dl = s.db.history(50, "Deadlock")
        fill_table(self.dl_t, [[h["created"], h["algorithm"], ("safe" if h["summary"].get("safe") else "unsafe") if "safe" in h["summary"]
                                else ("deadlock: " + ", ".join(f"P{i}" for i in h["summary"].get("deadlocked", [])) if h["summary"].get("deadlocked") else "no deadlock")]
                               for h in dl])
        files = s.fs.all_files()
        by = Counter()
        blocks, size = Counter(), Counter()
        for _, n in files:
            by[n.method] += 1
            blocks[n.method] += len(n.blocks) + (1 if n.index_block is not None else 0)
            size[n.method] += n.size_kb
        fill_table(self.fa_t, [[m.capitalize(), by[m], blocks[m], size[m]] for m in ("contiguous", "linked", "indexed")])
        hist = s.db.history(200)
        fill_table(self.hist_t, [[h["created"], h["module"], h["algorithm"],
                                  ", ".join(f"{k}={v}" for k, v in list(h["summary"].items())[:4])] for h in hist])

    # ---- exports -----------------------------------------------------------------------
    def _pdf(self) -> None:
        if not self.state.last_schedule:
            return show_error(self, "Run a CPU scheduling simulation first.")
        path, _ = QFileDialog.getSaveFileName(self, "Export PDF", "processx-report.pdf", "PDF (*.pdf)")
        if path:
            try:
                report_generator.export_pdf(self.state.last_schedule, path)
                self.state.notify(f"Exported {path}")
            except ImportError:
                show_error(self, "PDF export needs 'reportlab':  pip install reportlab")

    def _csv(self) -> None:
        if not self.state.last_schedule:
            return show_error(self, "Run a CPU scheduling simulation first.")
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV", "processx-schedule.csv", "CSV (*.csv)")
        if path:
            report_generator.export_metrics_csv(self.state.last_schedule, path)
            self.state.notify(f"Exported {path}")

    def _hist_csv(self) -> None:
        hist = self.state.db.history(10000)
        if not hist:
            return show_error(self, "No simulation history yet.")
        path, _ = QFileDialog.getSaveFileName(self, "Export history", "processx-history.csv", "CSV (*.csv)")
        if path:
            report_generator.export_rows_csv(["When", "Module", "Algorithm", "Config", "Summary"],
                                             [[h["created"], h["module"], h["algorithm"], h["config"], h["summary"]] for h in hist], path)

    def _clear(self) -> None:
        if confirm(self, "Delete the whole simulation history?"):
            self.state.db.clear_history()
            self.state.history_changed.emit()
