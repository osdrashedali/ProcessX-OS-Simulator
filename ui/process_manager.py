"""Process Manager page: create, edit, delete, search, sort and filter processes."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QLineEdit

from core.process_model import ValidationError
from ui import styles
from ui.components.dialogs import ProcessDialog
from ui.components.widgets import (BasePage, Card, EmptyState, badge, button, confirm, fill_table, hbox, label,
                                   make_table, show_error, vbox)

STATUS_STATE = {"Running": "ok", "Completed": "ok", "Ready": "warn", "Waiting": "warn", "New": ""}


class ProcessManagerPage(BasePage):
    title = "Process Manager"

    def __init__(self, state):
        super().__init__(state)
        self.heading("Process Manager", "Create and manage the processes used by every simulation module.")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by ID or name")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(240)
        self.filter = QComboBox()
        self.filter.addItems(["All statuses", "New", "Ready", "Running", "Waiting", "Suspended", "Completed", "Terminated"])
        bar = hbox(self.search, self.filter, None,
                   button("Load samples", icon="download", on_click=self._load_samples),
                   button("Clear all", "danger", on_click=self._clear),
                   button("New process", "primary", "plus", self._new))
        self.root.addLayout(bar)

        self.table = make_table(["PID", "Name", "Arrival", "Burst", "Priority", "Memory (KB)", "Status"])
        self.table.doubleClicked.connect(lambda *_: self._edit())
        self.empty = EmptyState("No processes yet", "Create a process or load the sample set to start simulating.",
                                "process", button("Load sample processes", "primary", on_click=self._load_samples))
        table_card = Card()
        table_card.add(self.table)
        table_card.add(self.empty)
        self.count = label("", role="muted")
        table_card.add(self.count)

        self.detail = Card("Details", "Select a process to inspect it")
        self.detail_text = label("", wrap=True)
        self.detail.add(self.detail_text)
        self.detail.add(hbox(button("Edit", icon="edit", on_click=self._edit),
                             button("Delete", "danger", "trash", self._delete), None))
        self.detail.setMaximumWidth(300)
        self.detail.setMinimumWidth(260)
        self.detail.body.addStretch(1)
        self.root.addLayout(hbox(table_card, self.detail, spacing=16))
        self.root.setStretch(self.root.count() - 1, 1)

        self.search.textChanged.connect(self.refresh)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.table.itemSelectionChanged.connect(self._show_detail)
        state.processes_changed.connect(self.refresh)
        self.refresh()

    # ---- data -----------------------------------------------------------------
    def _visible(self):
        text, status = self.search.text().strip().lower(), self.filter.currentText()
        out = []
        for p in self.state.processes:
            if text and text not in p.pid.lower() and text not in p.name.lower():
                continue
            if status != "All statuses" and p.status != status:
                continue
            out.append(p)
        return out

    def refresh(self) -> None:
        t = styles.tokens()
        rows = self._visible()
        palette = {"Running": t["accent2"], "Completed": t["success"], "Ready": t["accent"],
                   "Waiting": t["warning"], "New": t["muted"], "Suspended": t["warning"],
                   "Terminated": t["danger"]}
        fill_table(self.table, [[p.pid, p.name, p.arrival, p.burst, p.priority, p.memory, p.status] for p in rows],
                   colors={(i, 6): palette.get(p.status, t["text"]) for i, p in enumerate(rows)})
        self.table.setSortingEnabled(True)
        none = not self.state.processes
        self.table.setVisible(not none)
        self.empty.setVisible(none)
        self.count.setText(f"{len(rows)} of {len(self.state.processes)} processes")
        self._show_detail()

    def _selected(self):
        r = self.table.currentRow()
        if r < 0 or not self.table.selectedItems():
            return None
        pid = self.table.item(r, 0).text()
        return next((p for p in self.state.processes if p.pid == pid), None)

    def _show_detail(self) -> None:
        p = self._selected()
        if not p:
            self.detail_text.setText("Nothing selected.")
            return
        self.detail_text.setText(
            f"<b>{p.pid}</b> &nbsp;{p.name}<br><br>Status: {p.status}<br>Arrival time: {p.arrival}<br>"
            f"Burst time: {p.burst}<br>Remaining: {p.remaining}<br>Priority: {p.priority}<br>"
            f"Memory: {p.memory} KB")

    # ---- actions ----------------------------------------------------------------
    def _new(self) -> None:
        dlg = ProcessDialog(self, default_pid=self.state.next_pid())
        if dlg.exec() and dlg.result_process:
            try:
                self.state.add_process(dlg.result_process)
            except ValidationError as e:
                show_error(self, str(e))

    def _edit(self) -> None:
        p = self._selected()
        if not p:
            return show_error(self, "Select a process first.")
        dlg = ProcessDialog(self, p)
        if dlg.exec() and dlg.result_process:
            try:
                self.state.update_process(p.pid, dlg.result_process)
            except ValidationError as e:
                show_error(self, str(e))

    def _delete(self) -> None:
        p = self._selected()
        if not p:
            return show_error(self, "Select a process first.")
        if confirm(self, f"Delete process {p.pid}?"):
            self.state.delete_process(p.pid)

    def _load_samples(self) -> None:
        if not self.state.processes or confirm(self, "Replace the current processes with the sample set?"):
            self.state.load_samples()

    def _clear(self) -> None:
        if self.state.processes and confirm(self, "Remove all processes?"):
            self.state.clear_processes()
