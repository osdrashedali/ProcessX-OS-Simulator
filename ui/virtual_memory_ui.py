"""Virtual Memory page: page replacement visualisation and demand-paging address translation."""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QLineEdit, QListWidget, QSpinBox, QTabWidget, QTableWidget,
                               QTableWidgetItem, QWidget)
from PySide6.QtCore import Qt

from algorithms import page_replacement as pr
from core.process_model import ValidationError
from core.virtual_memory_manager import VirtualMemory
from ui import styles
from ui.components.widgets import (BasePage, Card, StatTile, button, fill_table, hbox, label, make_plot, make_table,
                                   show_error, vbox)

DEFAULT_REFS = "7 0 1 2 0 3 0 4 2 3 0 3 2 1 2 0 1 7 0 1"


class VirtualMemoryPage(BasePage):
    title = "Virtual Memory"

    def __init__(self, state):
        super().__init__(state)
        self.result = None
        self._shown = 0
        self.vm = None
        self.timer = QTimer(self)
        self.timer.setInterval(350)
        self.timer.timeout.connect(self._reveal_next)
        self.heading("Virtual Memory", "Page replacement (FIFO, LRU, Optimal) and demand-paging address translation.")
        tabs = QTabWidget()
        tabs.addTab(self._build_replacement(), "Page replacement")
        tabs.addTab(self._build_paging(), "Paging & address translation")
        self.root.addWidget(tabs)
        self.root.setStretch(self.root.count() - 1, 1)

    # ------------------------------------------------------------------ replacement
    def _build_replacement(self) -> QWidget:
        w = QWidget()
        w.setObjectName("page")
        lay = vbox(spacing=14, margins=(14, 14, 14, 14))
        w.setLayout(lay)
        self.refs = QLineEdit(DEFAULT_REFS)
        self.refs.setPlaceholderText("Page reference string, e.g. 7 0 1 2 0 3")
        self.frames = QSpinBox()
        self.frames.setRange(1, 16)
        self.frames.setValue(3)
        self.frames.setPrefix("Frames: ")
        self.page_size = QSpinBox()
        self.page_size.setRange(1, 65536)
        self.page_size.setValue(4)
        self.page_size.setSuffix(" KB page")
        self.algo = QComboBox()
        self.algo.addItems(pr.ALGORITHMS)
        lay.addLayout(hbox(self.refs, self.frames, self.page_size, self.algo))
        self.refs.setMinimumWidth(320)
        lay.addLayout(hbox(button("Run (animated)", "primary", "play", self._run_animated),
                           button("Run instantly", on_click=self._run_instant),
                           button("Compare FIFO / LRU / Optimal", on_click=self._compare), None))
        self.tiles = {k: StatTile(c) for k, c in (("ref", "Current reference"), ("faults", "Page faults"),
                                                   ("hits", "Page hits"), ("ratio", "Hit ratio"),
                                                   ("mem", "Physical memory"))}
        lay.addLayout(hbox(*self.tiles.values(), spacing=12))
        self.grid = QTableWidget(0, 0)
        self.grid.setEditTriggers(QTableWidget.NoEditTriggers)
        self.grid.setSelectionMode(QTableWidget.NoSelection)
        self.grid.setShowGrid(False)
        self.grid.setMinimumHeight(250)
        self.grid.horizontalHeader().setDefaultSectionSize(46)
        c1 = Card("Frame contents over time", "Green = hit, red = fault. The last row shows the evicted page.")
        c1.add(self.grid)
        lay.addWidget(c1)
        self.history = QListWidget()
        self.history.setMinimumHeight(140)
        self.cmp_table = make_table(["Algorithm", "Faults", "Hits", "Hit ratio", "Fault ratio"])
        self.cmp_table.setMinimumHeight(140)
        self.plot = make_plot("Page faults", height=170)
        h = Card("Replacement history")
        h.add(self.history)
        cc = Card("Algorithm comparison", "Same reference string and frame count")
        cc.add(self.cmp_table)
        cc.add(self.plot)
        lay.addLayout(hbox(h, cc, spacing=14))
        return w

    def _parse(self):
        try:
            return pr.parse_reference_string(self.refs.text())
        except ValidationError as e:
            show_error(self, str(e))
            return None

    def _simulate(self):
        refs = self._parse()
        if refs is None:
            return None
        try:
            return pr.simulate(self.algo.currentText(), refs, self.frames.value())
        except ValidationError as e:
            show_error(self, str(e))
            return None

    def _run_instant(self) -> None:
        self.timer.stop()
        res = self._simulate()
        if res:
            self.result, self._shown = res, len(res.steps)
            self._build_grid()
            self._render(self._shown)
            self._finish()

    def _run_animated(self) -> None:
        res = self._simulate()
        if res:
            self.timer.stop()
            self.result, self._shown = res, 0
            self._build_grid()
            self._render(0)
            self.timer.start()

    def _reveal_next(self) -> None:
        if not self.result or self._shown >= len(self.result.steps):
            self.timer.stop()
            return self._finish()
        self._shown += 1
        self._render(self._shown)
        if self._shown >= len(self.result.steps):
            self.timer.stop()
            self._finish()

    def _build_grid(self) -> None:
        steps, nf = self.result.steps, self.frames.value()
        self.grid.clear()
        self.grid.setRowCount(nf + 2)
        self.grid.setColumnCount(len(steps))
        self.grid.setHorizontalHeaderLabels([str(s.page) for s in steps])
        self.grid.setVerticalHeaderLabels([f"Frame {i}" for i in range(nf)] + ["Result", "Evicted"])
        for r in range(nf + 2):
            self.grid.setRowHeight(r, 34)

    def _render(self, upto: int) -> None:
        t = styles.tokens()
        steps, nf = self.result.steps, self.frames.value()
        for c in range(len(steps)):
            for r in range(nf + 2):
                self.grid.setItem(r, c, QTableWidgetItem(""))
        for c, s in enumerate(steps[:upto]):
            tint = QColor(t["success"] if s.hit else t["danger"])
            tint.setAlpha(60)
            for r in range(nf):
                it = QTableWidgetItem("" if s.frames[r] is None else str(s.frames[r]))
                it.setTextAlignment(Qt.AlignCenter)
                if s.frames[r] == s.page:
                    it.setBackground(tint)
                self.grid.setItem(r, c, it)
            res = QTableWidgetItem("HIT" if s.hit else "FAULT")
            res.setForeground(QColor(t["success"] if s.hit else t["danger"]))
            res.setTextAlignment(Qt.AlignCenter)
            self.grid.setItem(nf, c, res)
            ev = QTableWidgetItem("-" if s.replaced is None else str(s.replaced))
            ev.setTextAlignment(Qt.AlignCenter)
            self.grid.setItem(nf + 1, c, ev)
        faults = steps[upto - 1].faults if upto else 0
        hits = upto - faults
        self.tiles["ref"].set(steps[upto - 1].page if upto else "-", f"{upto} of {len(steps)}")
        self.tiles["faults"].set(faults)
        self.tiles["hits"].set(hits)
        self.tiles["ratio"].set(f"{hits / upto * 100:.1f}%" if upto else "-")
        self.tiles["mem"].set(f"{nf * self.page_size.value()} KB", f"{nf} frames x {self.page_size.value()} KB")
        self.history.clear()
        for h in [f"Ref {s.index + 1}: page {s.page} evicted page {s.replaced}" for s in steps[:upto] if s.replaced is not None]:
            self.history.addItem(h)
        if upto:
            self.grid.scrollToItem(self.grid.item(0, upto - 1))

    def _finish(self) -> None:
        res = self.result
        self.state.vm_stats[res.algorithm] = {"faults": res.faults, "hits": res.hits, "hit_ratio": res.hit_ratio}
        self.state.mem.virtual = {"algorithm": res.algorithm, "frames": self.frames.value(),
                                  "page_size_kb": self.page_size.value(),
                                  "physical_kb": self.frames.value() * self.page_size.value(),
                                  "faults": res.faults, "hit_ratio": res.hit_ratio}
        self.state.record_history("Virtual Memory", res.algorithm,
                                  {"refs": self.refs.text(), "frames": self.frames.value()},
                                  {"faults": res.faults, "hits": res.hits, "hit_ratio": round(res.hit_ratio, 4)})
        self.state.memory_changed.emit()
        self.state.simulation_changed.emit()

    def _compare(self) -> None:
        refs = self._parse()
        if refs is None:
            return
        try:
            res = pr.compare_all(refs, self.frames.value())
        except ValidationError as e:
            return show_error(self, str(e))
        fill_table(self.cmp_table, [[a, r.faults, r.hits, f"{r.hit_ratio * 100:.1f}%", f"{r.fault_ratio * 100:.1f}%"]
                                    for a, r in res.items()])
        import pyqtgraph as pg
        self.plot.clear()
        names = list(res)
        self.plot.addItem(pg.BarGraphItem(x=list(range(len(names))), height=[res[n].faults for n in names], width=0.55,
                                          brushes=[styles.tokens()["accent"], styles.tokens()["accent2"], styles.tokens()["success"]]))
        self.plot.getAxis("bottom").setTicks([list(enumerate(names))])
        for a, r in res.items():
            self.state.vm_stats[a] = {"faults": r.faults, "hits": r.hits, "hit_ratio": r.hit_ratio}
        self.state.simulation_changed.emit()
        self.state.record_history("Virtual Memory", "FIFO/LRU/Optimal comparison",
                                  {"refs": self.refs.text(), "frames": self.frames.value()},
                                  {a: r.faults for a, r in res.items()})

    # ------------------------------------------------------------------ paging
    def _build_paging(self) -> QWidget:
        w = QWidget()
        w.setObjectName("page")
        lay = vbox(spacing=14, margins=(14, 14, 14, 14))
        w.setLayout(lay)
        self.p_page = QSpinBox(); self.p_page.setRange(1, 65536); self.p_page.setValue(100); self.p_page.setSuffix(" B per page")
        self.p_pages = QSpinBox(); self.p_pages.setRange(1, 256); self.p_pages.setValue(8); self.p_pages.setPrefix("Pages: ")
        self.p_frames = QSpinBox(); self.p_frames.setRange(1, 64); self.p_frames.setValue(3); self.p_frames.setPrefix("Frames: ")
        self.p_policy = QComboBox(); self.p_policy.addItems(["FIFO", "LRU"])
        lay.addLayout(hbox(self.p_page, self.p_pages, self.p_frames, self.p_policy,
                           button("Create / reset", "primary", on_click=self._paging_reset), None))
        self.addr = QSpinBox(); self.addr.setRange(0, 10_000_000); self.addr.setPrefix("Logical address: ")
        self.addr.setMinimumWidth(220)
        lay.addLayout(hbox(self.addr, button("Access address", "primary", on_click=self._access), None))
        self.p_result = label("Create a paging system, then access logical addresses.", wrap=True)
        rc = Card("Translation")
        rc.add(self.p_result)
        lay.addWidget(rc)
        self.pt_table = make_table(["Page", "Frame", "Valid"])
        self.pt_table.setMinimumHeight(230)
        self.fr_table = make_table(["Frame", "Holds page", "Base physical address"])
        self.fr_table.setMinimumHeight(230)
        a, b = Card("Page table"), Card("Frame allocation")
        a.add(self.pt_table); b.add(self.fr_table)
        lay.addLayout(hbox(a, b, spacing=14))
        self.p_stats = label("", role="muted")
        lay.addWidget(self.p_stats)
        self._paging_reset()
        return w

    def _paging_reset(self) -> None:
        try:
            self.vm = VirtualMemory(self.p_page.value(), self.p_frames.value(), self.p_pages.value(), self.p_policy.currentText())
        except ValidationError as e:
            return show_error(self, str(e))
        self.addr.setMaximum(self.vm.logical_size - 1)
        self.p_result.setText(f"Logical address space: 0 - {self.vm.logical_size - 1} "
                              f"({self.vm.num_pages} pages x {self.vm.page_size} B). Physical memory: "
                              f"{self.vm.num_frames} frames.")
        self._paging_view()

    def _access(self) -> None:
        try:
            t = self.vm.access(self.addr.value())
        except ValidationError as e:
            return show_error(self, str(e))
        verdict = (f"<b style='color:{styles.tokens()['danger']}'>PAGE FAULT</b> - page {t.page} loaded into frame {t.frame}"
                   + (f", evicting page {t.victim_page}" if t.victim_page is not None else "")
                   if t.fault else f"<b style='color:{styles.tokens()['success']}'>PAGE HIT</b> - page {t.page} already in frame {t.frame}")
        self.p_result.setText(f"Logical {t.logical} = page {t.page}, offset {t.offset}<br>"
                              f"Physical = frame {t.frame} x {self.vm.page_size} + {t.offset} = <b>{t.physical}</b><br>{verdict}")
        self._paging_view()

    def _paging_view(self) -> None:
        vm = self.vm
        fill_table(self.pt_table, [[p, "-" if f is None else f, "yes" if f is not None else "no"] for p, f in vm.page_table.items()])
        fill_table(self.fr_table, [[i, "free" if p is None else p, i * vm.page_size] for i, p in enumerate(vm.frames)])
        ratio = (vm.accesses - vm.faults) / vm.accesses * 100 if vm.accesses else 0
        self.p_stats.setText(f"Accesses {vm.accesses}   Faults {vm.faults}   Hit ratio {ratio:.1f}%")
