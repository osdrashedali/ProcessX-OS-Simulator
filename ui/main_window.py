"""Main window: sidebar navigation, top bar (title, breadcrumb, search, notifications, theme) and page stack."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCompleter, QFrame, QGraphicsOpacityEffect, QHBoxLayout,
                               QLabel, QLineEdit, QMainWindow, QMenu, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from ui import styles
from ui.analytics_ui import AnalyticsPage
from ui.app_state import AppState
from ui.components.icons import make_icon
from ui.components.widgets import label, restyle_plots
from ui.dashboard import DashboardPage
from ui.deadlock_ui import DeadlockPage
from ui.disk_scheduling_ui import DiskSchedulingPage
from ui.execution_ui import ExecutionPage
from ui.file_system_ui import FileSystemPage
from ui.main_memory_ui import MainMemoryPage
from ui.memory_monitor_ui import MemoryMonitorPage
from ui.process_manager import ProcessManagerPage
from ui.scheduling_ui import SchedulingPage
from ui.security_ui import SecurityPage
from ui.settings_ui import AboutPage, SettingsPage
from ui.task_manager_ui import TaskManagerPage
from ui.virtual_memory_ui import VirtualMemoryPage

NAV = [  # (label, icon, section, page class)
    ("Dashboard", "dashboard", "Overview", DashboardPage),
    ("CPU Scheduling", "cpu", "Processes", SchedulingPage),
    ("Live Execution", "play", "Processes", ExecutionPage),
    ("Process Manager", "process", "Processes", ProcessManagerPage),
    ("Task Manager Simulation", "pulse", "Processes", TaskManagerPage),
    ("Main Memory", "memory", "Memory", MainMemoryPage),
    ("Virtual Memory", "swap", "Memory", VirtualMemoryPage),
    ("Memory Monitor", "monitor", "Memory", MemoryMonitorPage),
    ("Deadlock Management", "deadlock", "System", DeadlockPage),
    ("File System", "folder", "System", FileSystemPage),
    ("Disk Scheduling", "disk", "System", DiskSchedulingPage),
    ("Protection & Security", "shield", "System", SecurityPage),
    ("Analytics & Reports", "chart", "Insights", AnalyticsPage),
    ("Settings", "gear", "App", SettingsPage),
    ("About", "info", "App", AboutPage),
]


class Logo(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(64)

    def paintEvent(self, _):
        t = styles.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(16, 16, 32, 32, 9, 9)
        p.fillPath(path, QColor(t["accent"]))
        p.setPen(QColor("#FFFFFF"))
        p.setFont(QFont(styles.FONT_FAMILY, 15, QFont.Bold))
        p.drawText(16, 16, 32, 32, Qt.AlignCenter, "X")
        p.setPen(QColor(t["text"]))
        p.setFont(QFont(styles.FONT_FAMILY, 13, QFont.Bold))
        p.drawText(58, 16, 150, 18, Qt.AlignVCenter, "ProcessX")
        p.setPen(QColor(t["muted"]))
        p.setFont(QFont(styles.FONT_FAMILY, 8))
        p.drawText(58, 34, 160, 14, Qt.AlignVCenter, "Visualize. Execute. Understand.")


class MainWindow(QMainWindow):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.setWindowTitle("ProcessX - Interactive Operating System Simulator")
        self.resize(1360, 860)
        self.setMinimumSize(1080, 700)
        self.nav_buttons = {}
        self.pages = {}
        self._anim = None

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- sidebar
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(232)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(10, 0, 10, 12)
        sl.setSpacing(2)
        sl.addWidget(Logo())
        group = QButtonGroup(self)
        group.setExclusive(True)
        last_section = None
        for name, icon, section, _cls in NAV:
            if section != last_section and section not in ("Overview",):
                cap = label(section.upper(), role="muted")
                cap.setStyleSheet("font-size: 10px; font-weight: 600; padding: 12px 6px 4px 6px;")
                sl.addWidget(cap)
            last_section = section
            b = QPushButton("  " + name)
            b.setObjectName("navButton")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setProperty("icon_name", icon)
            b.clicked.connect(lambda _=False, n=name: self.navigate(n))
            group.addButton(b)
            sl.addWidget(b)
            self.nav_buttons[name] = b
        sl.addStretch(1)
        ver = label("v1.0 - educational simulator", role="muted")
        ver.setStyleSheet("font-size: 10px; padding-left: 8px;")
        sl.addWidget(ver)
        root.addWidget(side)

        # --- right side
        right = QVBoxLayout()
        right.setSpacing(0)
        right.addWidget(self._build_topbar())
        self.stack = QStackedWidget()
        for name, _i, _s, cls in NAV:
            page = cls(state)
            self.pages[name] = page
            self.stack.addWidget(page)
        right.addWidget(self.stack, 1)
        holder = QWidget()
        holder.setLayout(right)
        root.addWidget(holder, 1)

        state.navigate.connect(self.navigate)
        state.theme_changed.connect(self.apply_theme)
        state.notification.connect(self._badge_notifications)
        self.apply_theme()
        self.navigate("Dashboard")

    # ---- top bar ----------------------------------------------------------------------
    def _build_topbar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("topbar")
        bar.setFixedHeight(60)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(24, 0, 20, 0)
        lay.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.crumb = label("", role="muted")
        self.page_title = label("", object_name="sectionTitle")
        self.page_title.setStyleSheet("font-size: 15px; font-weight: 600;")
        col.addStretch(1)
        col.addWidget(self.crumb)
        col.addWidget(self.page_title)
        col.addStretch(1)
        lay.addLayout(col)
        lay.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search pages and processes")
        self.search.setFixedWidth(260)
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self._global_search)
        self._completer_model()
        lay.addWidget(self.search)
        self.bell = QPushButton()
        self.bell.setObjectName("iconButton")
        self.bell.setToolTip("Notifications")
        self.bell.clicked.connect(self._show_notifications)
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("iconButton")
        self.theme_btn.setToolTip("Toggle dark / light theme")
        self.theme_btn.clicked.connect(self._toggle_theme)
        for b in (self.bell, self.theme_btn):
            b.setCursor(Qt.PointingHandCursor)
            lay.addWidget(b)
        self.profile = label("Student  ·  OS Project")
        self.profile.setStyleSheet("padding-left: 6px;")
        lay.addWidget(self.profile)
        return bar

    def _completer_model(self) -> None:
        words = [n for n, *_ in NAV] + [p.pid for p in self.state.processes]
        comp = QCompleter(words, self)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        self.search.setCompleter(comp)

    # ---- navigation -------------------------------------------------------------------
    def navigate(self, name: str) -> None:
        if name not in self.pages:
            return
        self.nav_buttons[name].setChecked(True)
        page = self.pages[name]
        section = next(s for n, _i, s, _c in NAV if n == name)
        self.crumb.setText(f"ProcessX  ›  {section}  ›  {name}")
        self.page_title.setText(name)
        self.stack.setCurrentWidget(page)
        page.refresh()
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(180)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(lambda p=page: p.setGraphicsEffect(None))
        anim.start()
        self._anim = anim

    def _global_search(self) -> None:
        text = self.search.text().strip().lower()
        if not text:
            return
        for name, *_ in NAV:
            if text in name.lower():
                return self.navigate(name)
        match = next((p for p in self.state.processes if text in p.pid.lower() or text in p.name.lower()), None)
        if match:
            pm = self.pages["Process Manager"]
            pm.search.setText(match.pid)
            return self.navigate("Process Manager")
        self.state.notify(f"No page or process matches '{text}'")
        self._show_notifications()

    # ---- notifications / theme -----------------------------------------------------------
    def _badge_notifications(self, _text: str) -> None:
        self._completer_model()
        n = len(self.state.notifications)
        self.bell.setToolTip(f"{n} recent notification(s)")

    def _show_notifications(self) -> None:
        menu = QMenu(self)
        items = self.state.notifications[:10]
        if not items:
            menu.addAction("No notifications").setEnabled(False)
        for text in items:
            menu.addAction(text).setEnabled(False)
        menu.exec(self.bell.mapToGlobal(self.bell.rect().bottomLeft()))

    def _toggle_theme(self) -> None:
        new = "light" if styles.theme_name() == "dark" else "dark"
        self.state.db.set_setting("theme", new)
        styles.set_theme(new)
        self.state.theme_changed.emit()

    def apply_theme(self) -> None:
        t = styles.tokens()
        QApplication.instance().setStyleSheet(styles.build_qss())
        for name, icon, *_ in NAV:
            self.nav_buttons[name].setIcon(make_icon(icon, t["muted"] if not self.nav_buttons[name].isChecked() else t["text"], 18))
        for b in self.nav_buttons.values():
            try:
                b.toggled.disconnect()
            except (RuntimeError, TypeError):
                pass
            b.toggled.connect(self._recolor_nav)
        self.bell.setIcon(make_icon("bell", t["muted"], 20))
        self.theme_btn.setIcon(make_icon("sun" if styles.theme_name() == "dark" else "moon", t["muted"], 20))
        for b in self.findChildren(QPushButton):
            icon = b.property("iconName")
            if icon:
                b.setIcon(make_icon(icon, "#FFFFFF" if b.property("variant") == "primary" else t["text"], 16))
        restyle_plots()
        for w in self.findChildren(QWidget):
            w.update()

    def _recolor_nav(self, *_) -> None:
        t = styles.tokens()
        for name, icon, *_rest in NAV:
            b = self.nav_buttons[name]
            b.setIcon(make_icon(icon, t["text"] if b.isChecked() else t["muted"], 18))
