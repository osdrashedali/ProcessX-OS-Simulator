"""Dialogs shared by several pages."""
from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QSpinBox, QVBoxLayout)

from core.process_model import Process, ValidationError
from ui.components.widgets import show_error


class ProcessDialog(QDialog):
    """Create / edit a process (or periodic real-time task when realtime=True)."""

    def __init__(self, parent, process: Optional[Process] = None, default_pid: str = "P1",
                 realtime: bool = False, show_priority: bool = True, lock_pid: bool = False,
                 require_name: bool = False, default_arrival: int = 0, default_memory: int = 0,
                 title: Optional[str] = None):
        super().__init__(parent)
        self.setWindowTitle(title or (("Edit " if process else "New ") + ("task" if realtime else "process")))
        self.require_name = require_name
        self.setMinimumWidth(360)
        self.realtime = realtime
        self.result_process: Optional[Process] = None
        self.pid = QLineEdit(process.pid if process else default_pid)
        self.name = QLineEdit(process.name if process else "")
        self.name.setPlaceholderText("Process name" if require_name else "Optional display name")
        if lock_pid:
            self.pid.setReadOnly(True)
            self.pid.setToolTip("Generated automatically")
        self.arrival = self._spin(process.arrival if process else default_arrival, 0, 100000)
        self.burst = self._spin(process.burst if process else 1, 1, 100000)
        self.priority = self._spin(process.priority if process else 1, 0, 1000)
        self.memory = self._spin(process.memory if process else default_memory, 0, 1_000_000)
        self.period = self._spin((process.period or 0) if process else 0, 0, 100000)
        self.deadline = self._spin((process.deadline or 0) if process else 0, 0, 100000)
        self.period.setSpecialValueText("-")
        self.deadline.setSpecialValueText("= period")
        form = QFormLayout()
        form.setVerticalSpacing(10)
        form.addRow("Process ID", self.pid)
        form.addRow("Name", self.name)
        if realtime:
            form.addRow("Execution time (C)", self.burst)
            form.addRow("Period (T)", self.period)
            form.addRow("Relative deadline (D)", self.deadline)
            form.addRow("First release (phase)", self.arrival)
            form.addRow("Priority (info)", self.priority) if show_priority else None
        else:
            form.addRow("Arrival time", self.arrival)
            form.addRow("Burst time", self.burst)
            if show_priority:
                form.addRow("Priority (lower = higher)", self.priority)
        form.addRow("Memory (KB)", self.memory)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(buttons)

    @staticmethod
    def _spin(value: int, lo: int, hi: int) -> QSpinBox:
        s = QSpinBox()
        s.setRange(lo, hi)
        s.setValue(value)
        return s

    def _accept(self) -> None:
        try:
            if self.require_name and not self.name.text().strip():
                raise ValidationError("Enter a process name.")
            p = Process(self.pid.text().strip(), self.name.text().strip(), self.arrival.value(), self.burst.value(),
                        self.priority.value(), self.deadline.value() or None if self.realtime else None,
                        self.period.value() or None if self.realtime else None, self.memory.value())
            p.validate(self.realtime)
        except ValidationError as e:
            show_error(self, str(e))
            return
        self.result_process = p
        self.accept()
