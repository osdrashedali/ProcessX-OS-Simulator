"""Settings and About pages."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QButtonGroup, QFileDialog, QRadioButton, QSlider, QSpinBox

from core.security_manager import DISCLAIMER
from database.db_manager import app_data_dir
from reports import report_generator
from ui import styles
from ui.components.widgets import (BasePage, Card, button, confirm, hbox, info_banner, label, show_error, vbox)

VERSION = "1.0.0"


class SettingsPage(BasePage):
    title = "Settings"

    def __init__(self, state):
        super().__init__(state)
        self.heading("Settings", "Preferences are saved locally in the ProcessX database.")
        self.dark = QRadioButton("Dark mode")
        self.light = QRadioButton("Light mode")
        grp = QButtonGroup(self)
        grp.addButton(self.dark)
        grp.addButton(self.light)
        (self.dark if styles.theme_name() == "dark" else self.light).setChecked(True)
        self.dark.toggled.connect(lambda on: on and self._theme("dark"))
        self.light.toggled.connect(lambda on: on and self._theme("light"))
        tc = Card("Appearance", "Theme changes apply instantly to every page.")
        tc.add(hbox(self.dark, self.light, None))

        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(1, 20)
        self.speed.setValue(int(state.db.get_setting("speed") or 5))
        self.speed_val = label(f"{self.speed.value()}x", role="muted")
        self.speed.valueChanged.connect(self._speed)
        self.mem = QSpinBox()
        self.mem.setRange(64, 1_000_000)
        self.mem.setSingleStep(64)
        self.mem.setSuffix(" KB")
        self.mem.setValue(int(state.db.get_setting("default_memory_kb") or 1024))
        self.mem.valueChanged.connect(lambda v: state.db.set_setting("default_memory_kb", v))
        sc = Card("Simulation defaults")
        sc.add(label("Live simulation speed", role="muted"))
        sc.add(hbox(self.speed, self.speed_val))
        sc.add(label("Default main-memory size (used after 'Reset all data' and on next start)", role="muted"))
        sc.add(self.mem)
        self.root.addLayout(hbox(tc, sc, spacing=16))

        self.path_label = label(f"Data folder: {app_data_dir()}", role="muted", wrap=True)
        dc = Card("Data management")
        dc.add(self.path_label)
        dc.add(hbox(button("Export processes (CSV)", icon="download", on_click=self._export),
                    button("Clear simulation history", on_click=self._clear_history),
                    button("Reset all data", "danger", on_click=self._reset), None))
        self.root.addWidget(dc)
        self.root.addStretch(1)

    def _theme(self, name: str) -> None:
        self.state.db.set_setting("theme", name)
        styles.set_theme(name)
        self.state.theme_changed.emit()

    def _speed(self, v: int) -> None:
        self.speed_val.setText(f"{v}x")
        self.state.db.set_setting("speed", v)

    def _export(self) -> None:
        if not self.state.processes:
            return show_error(self, "There are no processes to export.")
        path, _ = QFileDialog.getSaveFileName(self, "Export processes", "processes.csv", "CSV (*.csv)")
        if path:
            report_generator.export_rows_csv(["PID", "Name", "Arrival", "Burst", "Priority", "Memory"],
                                             [[p.pid, p.name, p.arrival, p.burst, p.priority, p.memory] for p in self.state.processes], path)

    def _clear_history(self) -> None:
        if confirm(self, "Delete the whole simulation history?"):
            self.state.db.clear_history()
            self.state.history_changed.emit()

    def _reset(self) -> None:
        if not confirm(self, "This deletes processes, history, settings and demo users, then restores defaults. Continue?"):
            return
        s = self.state
        s.db.reset_all()
        s.processes, s.last_schedule, s.live_result = [], None, None
        s.comparison, s.alloc_results, s.vm_stats, s.cpu_samples, s.notifications = {}, {}, {}, [], []
        s.alloc_results = []
        s.mem.reset(1024)
        s.task_engine.reset(free_memory=False)
        s.fs.__init__(64, 1)
        s.security.users.clear(); s.security.acl.clear(); s.security.owners.clear()
        s._load_security()
        s.set_deadlock("Not analysed", None)
        styles.set_theme("dark")
        self.dark.setChecked(True)
        for sig in (s.processes_changed, s.simulation_changed, s.memory_changed, s.history_changed, s.theme_changed):
            sig.emit()
        s.notify("All data reset")


class AboutPage(BasePage):
    title = "About"

    def __init__(self, state):
        super().__init__(state)
        self.heading("About ProcessX", "Visualize. Execute. Understand.")
        c = Card("ProcessX - Interactive Operating System Simulator")
        c.add(label(f"Version {VERSION}. A university Operating Systems project that turns core OS concepts into "
                    "interactive simulations: CPU scheduling (FCFS, SJF, SRTF, Round Robin, Priority, EDF, RMS), "
                    "main and virtual memory, deadlocks, file allocation, and protection.", wrap=True))
        c.add(label("Built with Python 3, PySide6 (Qt), PyQtGraph, SQLite and ReportLab.", role="muted"))
        self.root.addWidget(c)
        self.root.addWidget(info_banner(DISCLAIMER))
        n = Card("Simulation conventions")
        for line in ("Time is measured in whole abstract time units; the CPU is idle when nothing is ready.",
                     "Smaller priority numbers mean higher priority; ties are broken by arrival order.",
                     "Context switch = the CPU being handed to a different process than the one that ran last (the first dispatch does not count).",
                     "CPU utilization = busy time / total time from t=0 to the last completion.",
                     "Memory figures are simulated KB and are never real Windows measurements."):
            n.add(label("• " + line, wrap=True))
        self.root.addWidget(n)
        self.root.addStretch(1)
