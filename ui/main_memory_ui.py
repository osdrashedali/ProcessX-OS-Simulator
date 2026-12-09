"""Main Memory page: fixed/variable partitioning with First/Best/Worst Fit."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QLineEdit, QSpinBox

from algorithms.memory_allocation import STRATEGIES, STRATEGY_LABELS, MemoryAllocator
from core.process_model import ValidationError
from ui import styles
from ui.components.charts import MemoryMapWidget
from ui.components.widgets import (BasePage, Card, StatTile, button, fill_table, hbox, info_banner, label,
                                   make_table, show_error, vbox)


class MainMemoryPage(BasePage):
    title = "Main Memory"

    def __init__(self, state):
        super().__init__(state)
        self.mode = "variable"
        self.heading("Main Memory", "Contiguous allocation with fixed and variable partitions. All values are simulated KB.")

        # --- configuration card
        self.mode_box = QComboBox()
        self.mode_box.addItem("Variable partitioning", "variable")
        self.mode_box.addItem("Fixed partitioning", "fixed")
        self.total = QSpinBox()
        self.total.setRange(64, 1_000_000)
        self.total.setSingleStep(64)
        self.total.setSuffix(" KB")
        self.total.setValue(state.mem.total_kb)
        self.partitions = QLineEdit("100, 500, 200, 300, 600")
        self.partitions.setPlaceholderText("Partition sizes, e.g. 100, 500, 200")
        self.strategy = QComboBox()
        for s in STRATEGIES:
            self.strategy.addItem(STRATEGY_LABELS[s], s)
        cfg = Card("Configuration")
        cfg.setMaximumWidth(330)
        for cap, w in (("Partitioning", self.mode_box), ("Total memory (variable mode)", self.total),
                       ("Partitions (fixed mode)", self.partitions), ("Allocation algorithm", self.strategy)):
            cfg.add(label(cap, role="muted"))
            cfg.add(w)
        cfg.add(button("Apply & reset memory", "primary", on_click=self._apply))
        cfg.body.addStretch(1)

        # --- request card
        self.proc = QComboBox()
        self.proc.setEditable(True)
        self.size = QSpinBox()
        self.size.setRange(1, 1_000_000)
        self.size.setValue(100)
        self.size.setSuffix(" KB")
        self.release = QComboBox()
        req = Card("Allocate / deallocate")
        req.add(label("Process (pick one or type a new ID)", role="muted"))
        req.add(self.proc)
        req.add(label("Memory request", role="muted"))
        req.add(self.size)
        req.add(hbox(button("Allocate", "primary", on_click=self._allocate),
                     button("Allocate all pending", on_click=self._allocate_all)))
        req.add(label("Release a process", role="muted"))
        req.add(self.release)
        req.add(hbox(button("Deallocate", "danger", on_click=self._deallocate),
                     button("Compact memory", on_click=self._compact)))
        req.body.addStretch(1)
        self.root.addLayout(hbox(cfg, req, spacing=16))
        self.root.itemAt(self.root.count() - 1).layout().setStretch(1, 1)

        # --- stats + map
        self.tiles = {k: StatTile(c) for k, c in (("util", "Utilization"), ("internal", "Internal fragmentation"),
                                                   ("external", "External fragmentation"), ("free", "Free memory"),
                                                   ("largest", "Largest free block"))}
        self.root.addLayout(hbox(*self.tiles.values(), spacing=12))
        self.map = MemoryMapWidget()
        self.failed = label("", role="muted")
        m = Card("Memory map", "Hatched area = internal fragmentation. Hover a block for details.")
        m.add(self.map)
        m.add(self.failed)
        self.root.addWidget(m)

        # --- tables
        self.blocks_table = make_table(["Start", "Size (KB)", "Process", "Requested (KB)", "Internal frag. (KB)", "State"])
        self.blocks_table.setMinimumHeight(220)
        tb = Card("Blocks")
        tb.add(self.blocks_table)
        self.compare_table = make_table(["Strategy", "Placed", "Failed", "Utilization %", "Internal frag.", "External frag."])
        self.compare_table.setMinimumHeight(150)
        cp = Card("Strategy comparison", "Replays the current process list on a fresh memory with each strategy")
        cp.add(self.compare_table)
        cp.add(hbox(None, button("Compare First / Best / Worst Fit", on_click=self._compare)))
        self.root.addLayout(hbox(tb, cp, spacing=16))
        state.memory_changed.connect(self.update_view)
        state.processes_changed.connect(self._fill_choices)
        self.proc.currentIndexChanged.connect(self._on_choice)
        self._fill_choices()
        self.update_view()

    @property
    def alloc(self) -> MemoryAllocator:
        return self.state.mem.allocator

    def _apply(self) -> None:
        mode, strat = self.mode_box.currentData(), self.strategy.currentData()
        try:
            if mode == "fixed":
                sizes = [int(x) for x in self.partitions.text().replace(",", " ").split()]
                self.state.mem.allocator = MemoryAllocator(mode="fixed", partitions=sizes, strategy=strat)
                self.state.mem.total_kb = sum(sizes)
            else:
                self.state.mem.total_kb = self.total.value()
                self.state.mem.allocator = MemoryAllocator(self.total.value(), "variable", strategy=strat)
        except (ValueError, ValidationError) as e:
            return show_error(self, f"Invalid configuration: {e}")
        self.state.memory_changed.emit()

    def _fill_choices(self) -> None:
        held = self.alloc.usage_by_process()
        cur = self.proc.currentText()
        self.proc.clear()
        for p in self.state.processes:
            if p.pid not in held:
                self.proc.addItem(p.pid, p)
        self.proc.setEditText(cur if cur else (self.proc.itemText(0) if self.proc.count() else ""))
        self._on_choice()
        self.release.clear()
        self.release.addItems(sorted(held))

    def _on_choice(self) -> None:
        p = self.proc.currentData()
        if p is not None and p.memory > 0:
            self.size.setValue(p.memory)

    def _allocate(self) -> None:
        pid = self.proc.currentText().strip()
        try:
            if not pid:
                raise ValidationError("Enter or choose a process ID.")
            block = self.alloc.allocate(pid, self.size.value())
        except ValidationError as e:
            return show_error(self, str(e))
        if block is None:
            self.state.notify(f"{pid}: no block can hold {self.size.value()} KB")
            show_error(self, f"No free block can hold {self.size.value()} KB for {pid}.\n"
                             "In variable mode, try compaction if external fragmentation is high.", "Allocation failed")
        self.state.memory_changed.emit()
        self._fill_choices()

    def _allocate_all(self) -> None:
        held = self.alloc.usage_by_process()
        todo = [p for p in self.state.processes if p.pid not in held and p.memory > 0]
        if not todo:
            return show_error(self, "No pending processes with a memory requirement.")
        for p in todo:
            self.alloc.allocate(p.pid, p.memory)
        self.state.memory_changed.emit()
        self._fill_choices()

    def _deallocate(self) -> None:
        pid = self.release.currentText()
        if pid and self.alloc.deallocate(pid):
            self.state.memory_changed.emit()
            self._fill_choices()

    def _compact(self) -> None:
        try:
            self.alloc.compact()
        except ValidationError as e:
            return show_error(self, str(e))
        self.state.memory_changed.emit()

    def _compare(self) -> None:
        reqs = [(p.pid, p.memory) for p in self.state.processes if p.memory > 0]
        if not reqs:
            return show_error(self, "Give your processes a memory requirement first.")
        mode = self.mode_box.currentData()
        rows, out = [], []
        for s in STRATEGIES:
            try:
                m = (MemoryAllocator(mode="fixed", partitions=[int(x) for x in self.partitions.text().replace(",", " ").split()], strategy=s)
                     if mode == "fixed" else MemoryAllocator(self.total.value(), "variable", strategy=s))
            except (ValueError, ValidationError) as e:
                return show_error(self, str(e))
            placed = 0
            for pid, size in reqs:
                placed += m.allocate(pid, size) is not None
            st = m.stats()
            rows.append([STRATEGY_LABELS[s], placed, len(reqs) - placed, round(st["utilization"], 1),
                         st["internal_fragmentation"], st["external_fragmentation"]])
            out.append({"strategy": s, "placed": placed, "failed": len(reqs) - placed, "utilization": st["utilization"],
                        "internal": st["internal_fragmentation"], "external": st["external_fragmentation"]})
        fill_table(self.compare_table, rows)
        self.state.alloc_results = out
        self.state.simulation_changed.emit()
        self.state.record_history("Main Memory", f"{mode} partitioning", {"requests": reqs}, {"results": out})

    def update_view(self) -> None:
        a = self.alloc
        s = a.stats()
        self.map.set_blocks(a.blocks, a.total)
        self.tiles["util"].set(f"{s['utilization']:.1f}%", f"{s['allocated']} / {s['total']} KB")
        self.tiles["internal"].set(f"{s['internal_fragmentation']} KB")
        self.tiles["external"].set(f"{s['external_fragmentation']} KB", "free but not contiguous")
        self.tiles["free"].set(f"{s['free']} KB", f"{s['free_blocks']} block(s)")
        self.tiles["largest"].set(f"{s['largest_free']} KB")
        self.failed.setText(("Could not place: " + ", ".join(s["failed"])) if s["failed"] else "")
        t = styles.tokens()
        rows = [[b.start, b.size, b.pid or "-", b.requested or "-", b.internal_fragmentation if not b.free else "-",
                 "Free" if b.free else "Allocated"] for b in a.blocks]
        fill_table(self.blocks_table, rows,
                   colors={(i, 5): (t["success"] if b.free else t["accent"]) for i, b in enumerate(a.blocks)})
