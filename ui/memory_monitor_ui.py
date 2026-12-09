"""Memory Monitor page: simulated memory accounting, clearly separated from real host RAM."""
from __future__ import annotations

from PySide6.QtWidgets import QProgressBar

from core.memory_manager import host_memory_info
from ui import styles
from ui.components.widgets import (BasePage, Card, StatTile, button, fill_table, hbox, info_banner, label, make_plot,
                                   make_table, vbox)


class MemoryMonitorPage(BasePage):
    title = "Memory Monitor"

    def __init__(self, state):
        super().__init__(state)
        self.history = []
        self.heading("Memory Monitor", "Live accounting of the simulated memory used by every module.")
        self.root.addWidget(info_banner("All figures below are SIMULATED memory in KB, taken from the Main Memory and Virtual "
                                        "Memory simulations. They are not measurements of your computer's RAM."))
        self.tiles = {k: StatTile(c) for k, c in (("total", "Total main memory"), ("used", "Used"), ("free", "Available"),
                                                   ("util", "Utilization"), ("virt", "Virtual memory"))}
        self.root.addLayout(hbox(*self.tiles.values(), spacing=12))
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.plot = make_plot("Utilization %", "Observation", 220)
        self.plot.setYRange(0, 100)
        self.curve = self.plot.plot([], [], pen=styles.tokens()["accent"])
        c = Card("Utilization over time", "One point per allocation change")
        c.add(self.bar)
        c.add(self.plot)
        self.by_proc = make_table(["Process", "Allocated (KB)", "Share of used"])
        self.by_proc.setMinimumHeight(220)
        pc = Card("Process-wise memory consumption")
        pc.add(self.by_proc)
        self.root.addLayout(hbox(c, pc, spacing=16))
        self.virt_label = label("No page-replacement run yet.", wrap=True)
        vc = Card("Virtual memory status")
        vc.add(self.virt_label)
        self.host_label = label("", wrap=True)
        hc = Card("Host RAM (real, Windows only)", "Shown for contrast - never mixed with simulated values.")
        hc.add(self.host_label)
        hc.add(button("Refresh host RAM", on_click=self._host))
        self.root.addLayout(hbox(vc, hc, spacing=16))
        state.memory_changed.connect(self.refresh)
        self._host()
        self.refresh()

    def _host(self) -> None:
        info = host_memory_info()
        self.host_label.setText("Not available on this platform." if not info else
                                f"Total {info['total_mb']:,} MB, available {info['available_mb']:,} MB, load {info['load_percent']}%")

    def refresh(self) -> None:
        s = self.state.mem.snapshot()
        self.tiles["total"].set(f"{s['total']} KB")
        self.tiles["used"].set(f"{s['allocated']} KB")
        self.tiles["free"].set(f"{s['free']} KB")
        self.tiles["util"].set(f"{s['utilization']:.1f}%")
        v = s["virtual"]
        self.tiles["virt"].set(f"{v['physical_kb']} KB" if v else "-", f"{v['faults']} faults" if v else "no run yet")
        self.bar.setValue(int(s["utilization"] * 10))
        if not self.history or self.history[-1] != s["utilization"]:
            self.history.append(s["utilization"])
        self.history = self.history[-60:]
        self.curve.setData(list(range(len(self.history))), self.history)
        used = s["allocated"] or 1
        fill_table(self.by_proc, [[pid, kb, f"{kb / used * 100:.1f}%"] for pid, kb in sorted(s["by_process"].items())])
        if v:
            self.virt_label.setText(f"Last run: <b>{v['algorithm']}</b>, {v['frames']} frames x {v['page_size_kb']} KB = "
                                    f"{v['physical_kb']} KB physical, {v['faults']} page faults, hit ratio {v['hit_ratio'] * 100:.1f}%.")
