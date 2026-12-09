"""Interactive disk scheduling visualizer."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QLineEdit, QSpinBox

from algorithms.disk_scheduling import ALGORITHMS, compare, schedule
from ui.components.widgets import BasePage, Card, StatTile, button, fill_table, hbox, label, make_table, show_error, make_plot


class DiskSchedulingPage(BasePage):
    title = "Disk Scheduling"

    def __init__(self, state):
        super().__init__(state)
        self.heading("Disk Scheduling", "Compare disk-head scheduling policies and visualize track movement. All values are simulated.")
        self.requests = QLineEdit("98, 183, 37, 122, 14, 124, 65, 67")
        self.requests.setPlaceholderText("Track requests, comma separated")
        self.head = QSpinBox(); self.head.setRange(0, 999999); self.head.setValue(53); self.head.setPrefix("Initial head: ")
        self.disk = QSpinBox(); self.disk.setRange(1, 1000000); self.disk.setValue(200); self.disk.setPrefix("Disk tracks: ")
        self.direction = QComboBox(); self.direction.addItem("Move right first", "right"); self.direction.addItem("Move left first", "left")
        self.algorithm = QComboBox()
        self.algorithm.addItems(ALGORITHMS)
        cfg = Card("Simulation input", "Track numbers must be within 0 to disk size − 1.")
        cfg.add(label("Request queue", role="muted")); cfg.add(self.requests)
        cfg.add(hbox(self.head, self.disk, self.direction))
        cfg.add(hbox(label("Algorithm", role="muted"), self.algorithm,
                     button("Run algorithm", "primary", on_click=self._run),
                     button("Compare all", on_click=self._compare)))
        self.root.addWidget(cfg)

        self.tiles = {k: StatTile(c) for k, c in (("total", "Total head movement"), ("avg", "Average movement / request"), ("count", "Requests served"), ("policy", "Selected algorithm"))}
        self.root.addLayout(hbox(*self.tiles.values()))
        self.plot = make_plot("Track", "Service sequence", height=270)
        graph = Card("Disk head movement", "The line shows the head position after each movement; boundary and circular jumps are included.")
        graph.add(self.plot); self.root.addWidget(graph)
        self.steps = make_table(["Step", "From track", "To track", "Head movement"])
        self.steps.setMinimumHeight(220)
        self.result = Card("Service order and movement details")
        self.result.add(self.steps); self.root.addWidget(self.result)
        self.comparison = make_table(["Algorithm", "Service order", "Total movement", "Average / request"])
        self.comparison.setMinimumHeight(220)
        cp = Card("Algorithm comparison", "Lower total head movement generally means less seek travel for this request sequence.")
        cp.add(self.comparison); self.root.addWidget(cp)
        self._last = None
        self._run()

    def _inputs(self):
        raw = self.requests.text().replace(",", " ").split()
        if not raw:
            raise ValueError("Enter at least one disk request.")
        try:
            req = [int(x) for x in raw]
        except ValueError:
            raise ValueError("Requests must be whole-number track positions separated by commas.")
        if self.head.value() >= self.disk.value():
            raise ValueError("Initial head must be smaller than disk size.")
        return req

    def _run(self):
        try:
            data = schedule(self._inputs(), self.head.value(), self.disk.value(), self.direction.currentData(), self.algorithm.currentText())
        except ValueError as e:
            return show_error(self, str(e), "Invalid disk scheduling input")
        self._last = data
        self.tiles["total"].set(f"{data['total_movement']} tracks")
        self.tiles["avg"].set(f"{data['average_movement']:.2f} tracks")
        self.tiles["count"].set(str(len(data["requests"])))
        self.tiles["policy"].set(data["algorithm"])
        self.plot.clear()
        self.plot.plot(list(range(len(data["path"]))), data["path"], symbol="o", symbolSize=8, pen=2)
        self.plot.getAxis("bottom").setTicks([[(i, str(i)) for i in range(len(data["path"]))]])
        rows = [[i + 1, data["path"][i], data["path"][i+1], data["movements"][i]] for i in range(len(data["movements"]))]
        fill_table(self.steps, rows)
        fill_table(self.comparison, [[data["algorithm"], " → ".join(map(str, data["order"])), data["total_movement"], f"{data['average_movement']:.2f}"]])
        self.state.record_history("Disk Scheduling", data["algorithm"], {"requests": data["requests"], "head": data["head"], "disk_size": self.disk.value(), "direction": self.direction.currentData()}, {"order": data["order"], "total_movement": data["total_movement"]})

    def _compare(self):
        try:
            results = compare(self._inputs(), self.head.value(), self.disk.value(), self.direction.currentData())
        except ValueError as e:
            return show_error(self, str(e), "Invalid disk scheduling input")
        fill_table(self.comparison, [[r["algorithm"], " → ".join(map(str, r["order"])), r["total_movement"], f"{r['average_movement']:.2f}"] for r in results])
        self.algorithm.setCurrentText(min(results, key=lambda x: x["total_movement"])["algorithm"])
