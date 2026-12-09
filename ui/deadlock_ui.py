"""Deadlock Management page: Banker's algorithm, detection, resource allocation graph."""
from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView, QLineEdit, QSpinBox, QTableWidget, QTableWidgetItem

from algorithms import bankers
from algorithms.deadlock_detection import (NECESSARY_CONDITIONS, PREVENTION, build_rag, check_conditions,
                                           detect_deadlock, find_cycle)
from core.process_model import ValidationError
from ui import styles
from ui.components.charts import RAGWidget
from ui.components.widgets import (BasePage, Card, button, badge, fill_table, hbox, info_banner, label, make_table,
                                   set_badge, show_error, vbox)

TEXTBOOK = {
    "available": [3, 3, 2],
    "allocation": [[0, 1, 0], [2, 0, 0], [3, 0, 2], [2, 1, 1], [0, 0, 2]],
    "maximum": [[7, 5, 3], [3, 2, 2], [9, 0, 2], [2, 2, 2], [4, 3, 3]],
    "request": [[0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0]],
}
CYCLE_EXAMPLE = {
    "available": [0, 0],
    "allocation": [[1, 0], [0, 1]],
    "maximum": [[1, 1], [1, 1]],
    "request": [[0, 1], [1, 0]],
}


def matrix_table(rows: int, cols: int, row_prefix: str = "P", col_names=None) -> QTableWidget:
    t = QTableWidget(rows, cols)
    t.setHorizontalHeaderLabels(col_names or [f"R{j}" for j in range(cols)])
    t.setVerticalHeaderLabels([f"{row_prefix}{i}" for i in range(rows)] if row_prefix else [""] * rows)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.verticalHeader().setDefaultSectionSize(30)
    t.setMaximumHeight(34 * rows + 40 if rows else 80)
    t.setMinimumHeight(min(34 * rows + 36, 230))
    for r in range(rows):
        for c in range(cols):
            it = QTableWidgetItem("0")
            it.setTextAlignment(Qt.AlignCenter)
            t.setItem(r, c, it)
    return t


def read_matrix(t: QTableWidget, name: str) -> List[List[int]]:
    out = []
    for r in range(t.rowCount()):
        row = []
        for c in range(t.columnCount()):
            it = t.item(r, c)
            try:
                v = int(it.text().strip()) if it else 0
            except ValueError:
                raise ValidationError(f"{name}: row {r}, column {c} is not a whole number.")
            if v < 0:
                raise ValidationError(f"{name}: negative values are not allowed.")
            row.append(v)
        out.append(row)
    return out


def write_matrix(t: QTableWidget, data) -> None:
    for r, row in enumerate(data):
        for c, v in enumerate(row):
            t.item(r, c).setText(str(v))


class DeadlockPage(BasePage):
    title = "Deadlock Management"

    def __init__(self, state):
        super().__init__(state)
        self.safety = None
        self._step = 0
        self.heading("Deadlock Management", "Banker's algorithm, deadlock detection and an interactive resource allocation graph.")

        self.n = QSpinBox(); self.n.setRange(1, 8); self.n.setValue(5); self.n.setPrefix("Processes: ")
        self.m = QSpinBox(); self.m.setRange(1, 6); self.m.setValue(3); self.m.setPrefix("Resources: ")
        self.root.addLayout(hbox(self.n, self.m, button("Build tables", on_click=self._build),
                                 button("Textbook example (safe)", on_click=lambda: self._load(TEXTBOOK)),
                                 button("Deadlock example", on_click=lambda: self._load(CYCLE_EXAMPLE)), None))

        self.holder = Card("System state", "Edit the values directly. Available = free instances of each resource.")
        self.root.addWidget(self.holder)
        self.avail_t = self.alloc_t = self.max_t = self.req_t = None
        self.matrix_row = hbox(spacing=14)
        self.holder.add(self.matrix_row)

        self.status = badge("Not analysed")
        self.seq_label = label("", wrap=True)
        actions = Card()
        actions.add(hbox(button("Run Banker's safety check", "primary", on_click=self._run_bankers),
                         button("Step", on_click=self._step_once), button("Show all steps", on_click=self._show_all),
                         button("Detect deadlock", on_click=self._detect), None, self.status))
        actions.add(self.seq_label)
        self.root.addWidget(actions)

        self.need_t = make_table(["Process", "Need"])
        self.steps_t = make_table(["Step", "Process", "Need", "Work before", "Work after"])
        self.steps_t.setMinimumHeight(200)
        self.work_label = label("Work vector: -", object_name="sectionTitle")
        ns = Card("Need matrix  (Max - Allocation)")
        ns.add(self.need_t)
        self.need_t.setMinimumHeight(200)
        st = Card("Safety algorithm steps")
        st.add(self.work_label)
        st.add(self.steps_t)
        self.root.addLayout(hbox(ns, st, spacing=14))

        # request check
        self.req_proc = QSpinBox(); self.req_proc.setPrefix("Process P")
        self.req_vec = QLineEdit("1 0 2")
        self.req_vec.setPlaceholderText("Request vector, e.g. 1 0 2")
        self.req_result = label("", wrap=True)
        rq = Card("Resource request (Banker's resource-request algorithm)")
        rq.add(hbox(self.req_proc, self.req_vec, button("Check request", on_click=self._check_request), None))
        rq.add(self.req_result)
        self.root.addWidget(rq)

        # RAG
        self.rag = RAGWidget()
        g = Card("Resource allocation graph", "Drag nodes to rearrange. Dashed edges are requests; red marks a deadlock cycle.")
        g.add(self.rag)
        self.root.addWidget(g)

        # conditions + prevention
        self.cond_labels = {}
        cc = Card("Four necessary conditions", "A deadlock needs all four to hold at once.")
        for name, text in NECESSARY_CONDITIONS.items():
            row_badge = badge("-")
            self.cond_labels[name] = row_badge
            cc.add(hbox(row_badge, label(f"<b>{name}</b> - {text}", wrap=True), spacing=10))
        pv = Card("Prevention concepts", "Break any one condition to make deadlock impossible.")
        for name, text in PREVENTION.items():
            pv.add(label(f"<b>{name}</b>: {text}", wrap=True))
        pv.add(label("<b>Avoidance</b>: the Banker's algorithm grants a request only if the resulting state stays safe.", wrap=True))
        self.root.addLayout(hbox(cc, pv, spacing=14))
        self._build()
        self._load(TEXTBOOK)

    @staticmethod
    def _clear_layout(layout) -> None:
        """Remove and delete every widget in a layout, including widgets inside nested layouts.

        The matrix row holds nested column layouts (title + table). Deleting only top-level
        widgets left the old tables alive and visible, drawn over the new ones.
        """
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
                continue
            child = item.layout()
            if child is not None:
                DeadlockPage._clear_layout(child)
                child.deleteLater()

    # ---- tables ---------------------------------------------------------------------
    def _build(self) -> None:
        n, m = self.n.value(), self.m.value()
        self._clear_layout(self.matrix_row)
        self.avail_t = matrix_table(1, m, "", None)
        self.avail_t.setMaximumHeight(76)
        self.alloc_t = matrix_table(n, m)
        self.max_t = matrix_table(n, m)
        self.req_t = matrix_table(n, m)
        for title, t in (("Available", self.avail_t), ("Allocation", self.alloc_t), ("Maximum", self.max_t),
                         ("Request (pending)", self.req_t)):
            col = vbox(label(title, object_name="sectionTitle"), t, spacing=6)
            self.matrix_row.addLayout(col)
        self.req_proc.setRange(0, n - 1)
        self.safety = None
        self.rag.set_state([], [], [])

    def _load(self, data: dict) -> None:
        n, m = len(data["allocation"]), len(data["available"])
        self.n.setValue(n)
        self.m.setValue(m)
        self._build()
        write_matrix(self.avail_t, [data["available"]])
        write_matrix(self.alloc_t, data["allocation"])
        write_matrix(self.max_t, data["maximum"])
        write_matrix(self.req_t, data["request"])
        self.req_vec.setText(" ".join(["1", "0", "2"][:m]) if m == 3 else " ".join(["0"] * m))
        self._draw_rag()

    def _state(self):
        return (read_matrix(self.avail_t, "Available")[0], read_matrix(self.alloc_t, "Allocation"),
                read_matrix(self.max_t, "Maximum"), read_matrix(self.req_t, "Request"))

    def _draw_rag(self, dead=(), cycle=()) -> None:
        try:
            avail, alloc, _, req = self._state()
        except ValidationError:
            return
        self.rag.set_state(alloc, req, avail, dead, cycle)

    # ---- banker's ---------------------------------------------------------------------
    def _run_bankers(self) -> None:
        try:
            avail, alloc, mx, _ = self._state()
            self.safety = bankers.is_safe(avail, alloc, mx)
        except ValidationError as e:
            return show_error(self, str(e))
        self._step = 0
        fill_table(self.need_t, [[f"P{i}", str(row)] for i, row in enumerate(self.safety.need)])
        self._show_steps(len(self.safety.steps))
        r = self.safety
        if r.safe:
            seq = " -> ".join(f"P{i}" for i in r.sequence)
            set_badge(self.status, "SAFE STATE", "ok")
            self.seq_label.setText(f"Safe sequence: <b>{seq}</b>")
            self.state.set_deadlock("Safe state", True)
        else:
            set_badge(self.status, "UNSAFE STATE", "bad")
            self.seq_label.setText("No safe sequence exists. Stuck processes: " + ", ".join(f"P{i}" for i in r.stuck))
            self.state.set_deadlock("Unsafe state", False)
        self.state.record_history("Deadlock", "Banker's algorithm", {"available": avail, "allocation": alloc, "maximum": mx},
                                  {"safe": r.safe, "sequence": r.sequence})
        self._draw_rag()

    def _show_steps(self, upto: int) -> None:
        steps = self.safety.steps[:upto]
        fill_table(self.steps_t, [[i + 1, f"P{s.process}", str(s.need), str(s.work_before), str(s.work_after)]
                                  for i, s in enumerate(steps)])
        self.work_label.setText("Work vector: " + (str(steps[-1].work_after) if steps else str(self._state()[0])))

    def _step_once(self) -> None:
        if not self.safety:
            return self._run_bankers()
        self._step = min(self._step + 1, len(self.safety.steps))
        self._show_steps(self._step)

    def _show_all(self) -> None:
        if not self.safety:
            return self._run_bankers()
        self._step = len(self.safety.steps)
        self._show_steps(self._step)

    def _check_request(self) -> None:
        try:
            avail, alloc, mx, _ = self._state()
            req = [int(x) for x in self.req_vec.text().replace(",", " ").split()]
            res = bankers.request_resources(self.req_proc.value(), req, avail, alloc, mx)
        except (ValueError, ValidationError) as e:
            return show_error(self, str(e))
        colour = styles.tokens()["success" if res.granted else "danger"]
        extra = ""
        if res.safety and res.safety.safe:
            extra = "<br>Safe sequence afterwards: " + " -> ".join(f"P{i}" for i in res.safety.sequence)
        self.req_result.setText(f"<b style='color:{colour}'>{'GRANTED' if res.granted else 'DENIED'}</b> - {res.reason}{extra}")

    # ---- detection ---------------------------------------------------------------------
    def _detect(self) -> None:
        try:
            avail, alloc, _, req = self._state()
            det = detect_deadlock(avail, alloc, req)
        except ValidationError as e:
            return show_error(self, str(e))
        cycle = find_cycle(alloc, req)
        conds = check_conditions(alloc, req, det.deadlocked)
        for name, b in self.cond_labels.items():
            set_badge(b, "holds" if conds[name] else "absent", "bad" if conds[name] and det.has_deadlock else ("warn" if conds[name] else "ok"))
        if det.has_deadlock:
            names = ", ".join(f"P{i}" for i in det.deadlocked)
            set_badge(self.status, "DEADLOCK", "bad")
            self.seq_label.setText(f"Deadlocked processes: <b>{names}</b>. Cycle: {' -> '.join(cycle) if cycle else 'multi-instance wait'}")
            self.state.set_deadlock(f"Deadlock ({names})", False)
        else:
            set_badge(self.status, "NO DEADLOCK", "ok")
            order = " -> ".join(f"P{i}" for i in det.finish_order) or "(no process holds resources)"
            self.seq_label.setText(f"No deadlock. Processes can finish in order: <b>{order}</b>")
            self.state.set_deadlock("No deadlock", True)
        self.state.record_history("Deadlock", "Detection", {"available": avail, "allocation": alloc, "request": req},
                                  {"deadlocked": det.deadlocked})
        self._draw_rag(det.deadlocked, cycle)