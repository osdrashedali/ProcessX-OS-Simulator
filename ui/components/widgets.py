"""Reusable building blocks that make every page look and behave the same."""
from __future__ import annotations

from typing import Callable, Iterable, List, Optional, Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QBoxLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QPushButton, QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ui import styles
from ui.components.icons import make_icon

# ---- layout helpers ---------------------------------------------------------


def vbox(*widgets, spacing: int = 12, margins=(0, 0, 0, 0)) -> QVBoxLayout:
    lay = QVBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for w in widgets:
        lay.addWidget(w) if isinstance(w, QWidget) else lay.addLayout(w)
    return lay


def hbox(*widgets, spacing: int = 10, margins=(0, 0, 0, 0)) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for w in widgets:
        if w is None:
            lay.addStretch(1)
        elif isinstance(w, QWidget):
            lay.addWidget(w)
        else:
            lay.addLayout(w)
    return lay


def label(text: str = "", role: str = "", object_name: str = "", wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if role:
        lb.setProperty("role", role)
    if object_name:
        lb.setObjectName(object_name)
    lb.setWordWrap(wrap)
    return lb


def button(text: str, variant: str = "", icon: str = "", on_click: Optional[Callable] = None) -> QPushButton:
    b = QPushButton(text)
    if variant:
        b.setProperty("variant", variant)
    if icon:
        color = "#FFFFFF" if variant == "primary" else styles.tokens()["danger" if variant == "danger" else "text"]
        b.setIcon(make_icon(icon, color, 16))
        b.setProperty("iconName", icon)
    b.setCursor(Qt.PointingHandCursor)
    if on_click:
        b.clicked.connect(lambda _=False: on_click())
    return b


def badge(text: str, state: str = "") -> QLabel:
    lb = QLabel(text)
    lb.setProperty("role", "badge")
    if state:
        lb.setProperty("state", state)
    return lb


def set_badge(lb: QLabel, text: str, state: str = "") -> None:
    lb.setText(text)
    lb.setProperty("state", state)
    lb.style().unpolish(lb)
    lb.style().polish(lb)


def info_banner(text: str) -> QFrame:
    f = QFrame()
    f.setObjectName("banner")
    lay = QHBoxLayout(f)
    lay.setContentsMargins(12, 8, 12, 8)
    lb = QLabel(text)
    lb.setWordWrap(True)
    lb.setProperty("role", "muted")
    lay.addWidget(lb)
    return f


def divider() -> QFrame:
    f = QFrame()
    f.setObjectName("divider")
    return f


def show_error(parent, message: str, title: str = "Cannot continue") -> None:
    QMessageBox.warning(parent, title, message)


def confirm(parent, message: str, title: str = "Please confirm") -> bool:
    return QMessageBox.question(parent, title, message) == QMessageBox.Yes


# ---- cards -------------------------------------------------------------------
class Card(QFrame):
    def __init__(self, title: str = "", subtitle: str = "", margins=(16, 14, 16, 16)):
        super().__init__()
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(10)
        self.header = None
        if title:
            self.header = QHBoxLayout()
            col = QVBoxLayout()
            col.setSpacing(1)
            col.addWidget(label(title, object_name="sectionTitle"))
            if subtitle:
                col.addWidget(label(subtitle, role="muted"))
            self.header.addLayout(col)
            self.header.addStretch(1)
            self.body.addLayout(self.header)

    def add(self, w) -> None:
        self.body.addWidget(w) if isinstance(w, QWidget) else self.body.addLayout(w)

    def add_header_widget(self, w: QWidget) -> None:
        if self.header is not None:
            self.header.addWidget(w)


class StatTile(QFrame):
    """Small metric card: caption, big value, optional sub-caption."""

    def __init__(self, caption: str, value: str = "-", sub: str = ""):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(2)
        self.caption = label(caption, object_name="statLabel")
        self.value = label(value, object_name="statValue")
        self.sub = label(sub, role="muted")
        lay.addWidget(self.caption)
        lay.addWidget(self.value)
        lay.addWidget(self.sub)

    def set(self, value, sub: Optional[str] = None) -> None:
        self.value.setText(str(value))
        if sub is not None:
            self.sub.setText(sub)


class MetricCard(QFrame):
    """Dashboard summary card: coloured icon badge, caption, large number and a small sub-caption."""

    def __init__(self, caption: str, icon: str, color_key: str = "accent", value: str = "0", sub: str = ""):
        super().__init__()
        self.setObjectName("metricCard")
        self.icon_name, self.color_key = icon, color_key
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(12)
        self.icon = QLabel()
        self.icon.setFixedSize(40, 40)
        self.icon.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.icon, 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.caption = label(caption, object_name="statLabel")
        self.value = label(value, object_name="metricValue")
        self.sub = label(sub, role="muted")
        for w in (self.caption, self.value, self.sub):
            col.addWidget(w)
        lay.addLayout(col, 1)
        self.setMinimumWidth(170)
        self.restyle()

    def restyle(self) -> None:
        t = styles.tokens()
        c = QColor(t[self.color_key])
        tint = QColor(c)
        tint.setAlpha(38)
        self.icon.setStyleSheet(f"background: rgba({tint.red()},{tint.green()},{tint.blue()},{tint.alpha()}); "
                                "border-radius: 12px;")
        self.icon.setPixmap(make_icon(self.icon_name, t[self.color_key], 22).pixmap(22, 22))

    def set(self, value, sub: Optional[str] = None) -> None:
        self.value.setText(str(value))
        if sub is not None:
            self.sub.setText(sub)


class FlowGrid(QWidget):
    """Grid that re-flows its children to the available width (6 across on wide windows, 3 / 2 / 1 when narrow)."""

    def __init__(self, widgets: Sequence[QWidget], min_item_width: int = 190, spacing: int = 12):
        super().__init__()
        self._items = list(widgets)
        self._min = min_item_width
        self._cols = 0
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(spacing)
        self._place(len(self._items))

    def _place(self, cols: int) -> None:
        cols = max(1, min(cols, len(self._items)))
        if cols == self._cols:
            return
        self._cols = cols
        for w in self._items:
            self._grid.removeWidget(w)
        for i, w in enumerate(self._items):
            self._grid.addWidget(w, i // cols, i % cols)
        for c in range(len(self._items)):
            self._grid.setColumnStretch(c, 1 if c < cols else 0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place(max(1, (self.width() + 12) // (self._min + 12)))


class ResponsiveRow(QWidget):
    """Lays children side by side on wide windows and stacks them vertically when narrow."""

    def __init__(self, widgets: Sequence[QWidget], breakpoint: int = 1000, spacing: int = 14):
        super().__init__()
        self._bp = breakpoint
        self._lay = QBoxLayout(QBoxLayout.LeftToRight, self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(spacing)
        for w in widgets:
            self._lay.addWidget(w, 1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        want = QBoxLayout.LeftToRight if self.width() >= self._bp else QBoxLayout.TopToBottom
        if self._lay.direction() != want:
            self._lay.setDirection(want)


class EmptyState(QWidget):
    def __init__(self, title: str, text: str, icon: str = "info", action: Optional[QPushButton] = None):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(6)
        ic = QLabel()
        ic.setPixmap(make_icon(icon, styles.tokens()["faint"], 40).pixmap(40, 40))
        ic.setAlignment(Qt.AlignCenter)
        t = label(title, object_name="sectionTitle")
        t.setAlignment(Qt.AlignCenter)
        d = label(text, role="muted", wrap=True)
        d.setAlignment(Qt.AlignCenter)
        d.setMaximumWidth(380)
        for w in (ic, t, d):
            lay.addWidget(w, 0, Qt.AlignCenter)
        if action:
            lay.addSpacing(6)
            lay.addWidget(action, 0, Qt.AlignCenter)


class ChipRow(QWidget):
    """Horizontal row of coloured pills (ready queue, completed list...)."""

    def __init__(self, empty_text: str = "empty"):
        super().__init__()
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(6)
        self._empty = empty_text
        self.set_items([])

    def set_items(self, items: Sequence[str], suffixes: Optional[dict] = None) -> None:
        while self._lay.count():
            w = self._lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        if not items:
            self._lay.addWidget(label(self._empty, role="muted"))
        for it in items:
            text = it + (f" ({suffixes[it]})" if suffixes and it in suffixes else "")
            c = QLabel(text)
            col = styles.pid_color(it)
            c.setStyleSheet(f"background: {col}; color: white; border-radius: 10px; padding: 3px 11px; font-weight: 600;")
            c.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
            self._lay.addWidget(c)
        self._lay.addStretch(1)


# ---- tables ------------------------------------------------------------------
def make_table(headers: Sequence[str], stretch_last: bool = False, selectable: bool = True) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(list(headers))
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection if selectable else QAbstractItemView.NoSelection)
    t.setFocusPolicy(Qt.NoFocus if not selectable else Qt.StrongFocus)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    if stretch_last:
        t.horizontalHeader().setStretchLastSection(True)
    t.verticalHeader().setDefaultSectionSize(34)
    return t


def fill_table(t: QTableWidget, rows: Iterable[Sequence], colors: Optional[dict] = None,
               numeric_cols: Iterable[int] = ()) -> None:
    """colors: {(row, col): '#hex'} foreground overrides."""
    rows = list(rows)
    t.setSortingEnabled(False)
    t.setRowCount(len(rows))
    nums = set(numeric_cols)
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            it = QTableWidgetItem()
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                it.setData(Qt.DisplayRole, v)
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            else:
                it.setText("" if v is None else str(v))
                if c in nums:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if colors and (r, c) in colors:
                it.setForeground(QColor(colors[(r, c)]))
            t.setItem(r, c, it)


def page_scroll(content: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.NoFrame)
    sa.setWidget(content)
    return sa


class BasePage(QWidget):
    """Every page: scrollable body with the standard 24px content margin."""
    title = ""
    crumbs: List[str] = []

    def __init__(self, state):
        super().__init__()
        self.state = state
        self.setObjectName("page")
        self.content = QWidget()
        self.content.setObjectName("page")
        self.root = QVBoxLayout(self.content)
        self.root.setContentsMargins(24, 20, 24, 24)
        self.root.setSpacing(16)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(page_scroll(self.content))

    def heading(self, title: str, subtitle: str) -> None:
        self.root.addLayout(vbox(label(title, object_name="title"), label(subtitle, role="muted"), spacing=2))

    def refresh(self) -> None:           # called when the page becomes visible
        pass


# ---- charts (PyQtGraph) -------------------------------------------------------
_plots: List = []


def make_plot(y_label: str = "", x_label: str = "", height: int = 200):
    import pyqtgraph as pg
    pw = pg.PlotWidget()
    pw.setMinimumHeight(height)
    pw.showGrid(x=False, y=True, alpha=0.25)
    pw.setMenuEnabled(False)
    if y_label:
        pw.setLabel("left", y_label)
    if x_label:
        pw.setLabel("bottom", x_label)
    style_plot(pw)
    _plots.append(pw)
    return pw


def style_plot(pw) -> None:
    t = styles.tokens()
    pw.setBackground(t["surface"])
    for ax in ("left", "bottom"):
        a = pw.getAxis(ax)
        a.setPen(t["border"])
        a.setTextPen(t["muted"])


def restyle_plots() -> None:
    for pw in list(_plots):
        try:
            style_plot(pw)
        except RuntimeError:             # widget already deleted
            _plots.remove(pw)
