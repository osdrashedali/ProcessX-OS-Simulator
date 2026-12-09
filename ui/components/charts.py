"""Custom-painted visualisations: Gantt chart, memory map, disk map, resource allocation graph."""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Set, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from ui import styles


def _qc(hex_color: str, alpha: int = 255) -> QColor:
    c = QColor(hex_color)
    c.setAlpha(alpha)
    return c


def _hatched(color: str) -> QBrush:
    b = QBrush(_qc(color, 120), Qt.BDiagPattern)
    return b


class GanttWidget(QWidget):
    """Time-proportional Gantt chart.  Hover for details, click a block to inspect it."""
    blockClicked = Signal(dict)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(116)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(True)
        self._segs: List[Tuple[object, int]] = []   # (segment, visible_end)
        self._total = 0
        self._cursor: Optional[int] = None
        self._rects: List[Tuple[QRectF, dict]] = []
        self._selected: Optional[int] = None
        self._hover: Optional[int] = None

    def set_data(self, segments, total: Optional[int] = None, visible: Optional[int] = None) -> None:
        self._total = total if total is not None else max((s.end for s in segments), default=0)
        self._segs = []
        for s in segments:
            if visible is not None and s.start >= visible:
                break
            self._segs.append((s, min(s.end, visible) if visible is not None else s.end))
        self._cursor = visible
        self._selected = None
        self.update()

    def clear(self) -> None:
        self.set_data([], 0)

    # ---- painting -------------------------------------------------------------
    def paintEvent(self, _):
        t = styles.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, left, right, top, h = self.width(), 14, 14, 30, 44
        self._rects = []
        if self._total <= 0 or not self._segs:
            p.setPen(_qc(t["muted"]))
            p.drawText(self.rect(), Qt.AlignCenter, "Run a simulation to see the execution timeline")
            return
        scale = (w - left - right) / self._total
        font = QFont(styles.FONT_FAMILY, 9)
        font.setBold(True)
        p.setFont(font)
        last_pid = None
        for i, (s, end) in enumerate(self._segs):
            x = left + s.start * scale
            width = max((end - s.start) * scale, 1.0)
            rect = QRectF(x, top, width - 1.5, h)
            if s.is_idle:
                p.setPen(QPen(_qc(t["border"]), 1, Qt.DashLine))
                p.setBrush(_hatched(t["faint"]))
            else:
                col = QColor(styles.pid_color(s.pid))
                if i == self._hover or i == self._selected:
                    col = col.lighter(118)
                p.setPen(QPen(_qc(t["bg"]), 1))
                p.setBrush(col)
            p.drawRoundedRect(rect, 5, 5)
            text = "idle" if s.is_idle else s.pid
            if rect.width() > p.fontMetrics().horizontalAdvance(text) + 8:
                p.setPen(_qc(t["muted"] if s.is_idle else "#FFFFFF"))
                p.drawText(rect, Qt.AlignCenter, text)
            if not s.is_idle:
                if last_pid is not None and last_pid != s.pid:       # context-switch marker
                    p.setPen(Qt.NoPen)
                    p.setBrush(_qc(t["warning"]))
                    p.drawEllipse(QPointF(x, top - 8), 3, 3)
                last_pid = s.pid
            self._rects.append((rect, {
                "index": i, "pid": s.pid or "idle", "start": s.start, "end": end, "duration": end - s.start,
                "idle": s.is_idle}))
        # time axis
        p.setFont(QFont(styles.FONT_FAMILY, 8))
        p.setPen(_qc(t["muted"]))
        step = max(1, math.ceil(40 / max(scale, 0.01)))
        for tick in list(range(0, self._total + 1, step)) + ([self._total] if self._total % step else []):
            x = left + tick * scale
            p.drawLine(QPointF(x, top + h + 2), QPointF(x, top + h + 6))
            p.drawText(QRectF(x - 20, top + h + 7, 40, 14), Qt.AlignCenter, str(tick))
        if self._cursor is not None and self._cursor <= self._total:
            x = left + self._cursor * scale
            p.setPen(QPen(_qc(t["accent2"]), 2))
            p.drawLine(QPointF(x, top - 12), QPointF(x, top + h + 4))
        p.setPen(_qc(t["warning"]))
        p.setBrush(_qc(t["warning"]))
        p.drawEllipse(QPointF(left + 4, 9), 3, 3)
        p.setPen(_qc(t["muted"]))
        p.setFont(QFont(styles.FONT_FAMILY, 8))
        p.drawText(QPointF(left + 12, 12), "context switch")

    # ---- interaction ------------------------------------------------------------
    def _hit(self, pos) -> Optional[dict]:
        for rect, info in self._rects:
            if rect.contains(pos):
                return info
        return None

    def mouseMoveEvent(self, e):
        info = self._hit(e.position())
        self._hover = info["index"] if info else None
        if info:
            body = "CPU idle" if info["idle"] else f"Process {info['pid']}"
            QToolTip.showText(e.globalPosition().toPoint(),
                              f"{body}\nStart {info['start']}  End {info['end']}  Duration {info['duration']}", self)
        else:
            QToolTip.hideText()
        self.setCursor(Qt.PointingHandCursor if info else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self._hover = None
        self.update()

    def mousePressEvent(self, e):
        info = self._hit(e.position())
        if info:
            self._selected = info["index"]
            self.blockClicked.emit(info)
            self.update()


class MemoryMapWidget(QWidget):
    """Horizontal memory map of contiguous blocks (allocated / free / internal fragment)."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(True)
        self._blocks: Sequence = []
        self._total = 0
        self._rects: List[Tuple[QRectF, object]] = []

    def set_blocks(self, blocks, total: int) -> None:
        self._blocks, self._total = list(blocks), total
        self.update()

    def paintEvent(self, _):
        t = styles.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._rects = []
        left, top, h = 10, 24, 56
        avail = self.width() - 2 * left
        if not self._blocks or self._total <= 0:
            p.setPen(_qc(t["muted"]))
            p.drawText(self.rect(), Qt.AlignCenter, "No memory configured")
            return
        p.setFont(QFont(styles.FONT_FAMILY, 9))
        for b in self._blocks:
            x = left + b.start / self._total * avail
            w = max(b.size / self._total * avail, 2)
            rect = QRectF(x, top, w - 2, h)
            if b.free:
                p.setPen(QPen(_qc(t["border"]), 1, Qt.DashLine))
                p.setBrush(_qc(t["surface2"]))
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(styles.pid_color(b.pid)))
            p.drawRoundedRect(rect, 5, 5)
            if not b.free and b.size > b.requested:         # internal fragmentation strip
                frag_w = (b.size - b.requested) / self._total * avail
                fr = QRectF(rect.right() - frag_w, top, frag_w, h)
                p.setBrush(QBrush(_qc("#000000", 110), Qt.BDiagPattern))
                p.setPen(Qt.NoPen)
                p.drawRoundedRect(fr, 4, 4)
            text = f"{'Free' if b.free else b.pid}\n{b.size} KB"
            if rect.width() > 46:
                p.setPen(_qc(t["muted"] if b.free else "#FFFFFF"))
                p.drawText(rect, Qt.AlignCenter, text)
            p.setPen(_qc(t["faint"]))
            p.setFont(QFont(styles.FONT_FAMILY, 8))
            if rect.width() > 30:
                p.drawText(QPointF(x, top - 6), str(b.start))
            p.setFont(QFont(styles.FONT_FAMILY, 9))
            self._rects.append((rect, b))
        p.setPen(_qc(t["faint"]))
        p.setFont(QFont(styles.FONT_FAMILY, 8))
        p.drawText(QPointF(self.width() - left - 40, top + h + 16), f"{self._total} KB")

    def mouseMoveEvent(self, e):
        for rect, b in self._rects:
            if rect.contains(e.position()):
                if b.free:
                    msg = f"Free block\nStart {b.start}  Size {b.size} KB"
                else:
                    msg = (f"{b.pid}\nStart {b.start}  Size {b.size} KB\nRequested {b.requested} KB\n"
                           f"Internal fragmentation {b.size - b.requested} KB")
                QToolTip.showText(e.globalPosition().toPoint(), msg, self)
                return
        QToolTip.hideText()


class DiskMapWidget(QWidget):
    """Grid of disk blocks coloured by owning file."""

    def __init__(self, columns: int = 16):
        super().__init__()
        self.columns = columns
        self.setMouseTracking(True)
        self._disk: List[Optional[str]] = []
        self._index_blocks: Set[int] = set()
        self._highlight: Optional[str] = None
        self._cell = 30

    def set_disk(self, disk: List[Optional[str]], index_blocks: Set[int] = frozenset(),
                 highlight: Optional[str] = None) -> None:
        self._disk, self._index_blocks, self._highlight = list(disk), set(index_blocks), highlight
        rows = math.ceil(len(disk) / self.columns) or 1
        self.setMinimumHeight(rows * 34 + 8)
        self.update()

    @staticmethod
    def _color(path: str) -> str:
        return styles.PROCESS_COLORS[sum(ord(c) * (i + 1) for i, c in enumerate(path)) % len(styles.PROCESS_COLORS)]

    def paintEvent(self, _):
        t = styles.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cols = self.columns
        cell = min(36, max(20, (self.width() - 4) // cols))
        self._cell = cell
        p.setFont(QFont(styles.FONT_FAMILY, 7))
        for i, owner in enumerate(self._disk):
            r, c = divmod(i, cols)
            rect = QRectF(2 + c * cell, 2 + r * cell, cell - 3, cell - 3)
            if owner is None:
                p.setPen(QPen(_qc(t["border"])))
                p.setBrush(_qc(t["surface2"]))
            else:
                col = QColor(self._color(owner))
                if self._highlight and owner != self._highlight:
                    col.setAlpha(70)
                p.setPen(Qt.NoPen)
                p.setBrush(col)
            p.drawRoundedRect(rect, 4, 4)
            if i in self._index_blocks:
                p.setPen(QPen(_qc("#FFFFFF"), 1.4))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(rect.adjusted(3, 3, -3, -3), 2, 2)
            p.setPen(_qc(t["faint"] if owner is None else "#FFFFFF"))
            p.drawText(rect, Qt.AlignCenter, str(i))

    def mouseMoveEvent(self, e):
        c, r = int((e.position().x() - 2) // self._cell), int((e.position().y() - 2) // self._cell)
        i = r * self.columns + c
        if 0 <= c < self.columns and 0 <= i < len(self._disk):
            owner = self._disk[i]
            kind = " (index block)" if i in self._index_blocks else ""
            QToolTip.showText(e.globalPosition().toPoint(),
                              f"Block {i}: {'free' if owner is None else owner}{kind}", self)


class RAGWidget(QWidget):
    """Interactive Resource Allocation Graph.  Drag nodes to rearrange them."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(340)
        self.setMouseTracking(True)
        self._n = self._m = 0
        self._alloc: List[List[int]] = []
        self._req: List[List[int]] = []
        self._instances: List[int] = []
        self._dead: Set[int] = set()
        self._cycle: Set[Tuple[str, str]] = set()
        self._pos: Dict[str, QPointF] = {}
        self._drag: Optional[str] = None
        self._shape = (0, 0)

    def set_state(self, allocation, request, available, deadlocked=(), cycle=()) -> None:
        self._n, self._m = len(allocation), len(available)
        self._alloc, self._req = allocation, request
        self._instances = [available[j] + sum(allocation[i][j] for i in range(self._n)) for j in range(self._m)]
        self._dead = set(deadlocked)
        self._cycle = {(a, b) for a, b in zip(cycle, cycle[1:])}
        if self._shape != (self._n, self._m):
            self._pos = {}
            self._shape = (self._n, self._m)
        self._layout()
        self.update()

    def _layout(self) -> None:
        w, h = max(self.width(), 400), max(self.height(), 300)
        for i in range(self._n):
            self._pos.setdefault(f"P{i}", QPointF(w * (i + 1) / (self._n + 1), h * 0.22))
        for j in range(self._m):
            self._pos.setdefault(f"R{j}", QPointF(w * (j + 1) / (self._m + 1), h * 0.74))

    def resizeEvent(self, _):
        self._pos = {}
        self._layout()

    def _edge(self, p: QPainter, a: str, b: str, color: str, dashed: bool, label: str, ra: float, rb: float):
        pa, pb = self._pos[a], self._pos[b]
        d = QPointF(pb.x() - pa.x(), pb.y() - pa.y())
        L = math.hypot(d.x(), d.y()) or 1
        u = QPointF(d.x() / L, d.y() / L)
        # slight curve so opposite edges (P->R and R->P) do not overlap
        nx, ny = -u.y() * 14, u.x() * 14
        start = QPointF(pa.x() + u.x() * ra, pa.y() + u.y() * ra)
        end = QPointF(pb.x() - u.x() * rb, pb.y() - u.y() * rb)
        ctrl = QPointF((start.x() + end.x()) / 2 + nx, (start.y() + end.y()) / 2 + ny)
        pen = QPen(_qc(color), 2, Qt.DashLine if dashed else Qt.SolidLine)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        path = QPainterPath(start)
        path.quadTo(ctrl, end)
        p.drawPath(path)
        ang = math.atan2(end.y() - ctrl.y(), end.x() - ctrl.x())
        tip = end
        arrow = QPolygonF([tip, QPointF(tip.x() - 10 * math.cos(ang - 0.4), tip.y() - 10 * math.sin(ang - 0.4)),
                           QPointF(tip.x() - 10 * math.cos(ang + 0.4), tip.y() - 10 * math.sin(ang + 0.4))])
        p.setBrush(_qc(color))
        p.setPen(Qt.NoPen)
        p.drawPolygon(arrow)
        if label:
            p.setPen(_qc(color))
            p.setFont(QFont(styles.FONT_FAMILY, 8, QFont.Bold))
            p.drawText(QPointF(ctrl.x() + 4, ctrl.y() - 3), label)

    def paintEvent(self, _):
        t = styles.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self._n or not self._m:
            p.setPen(_qc(t["muted"]))
            p.drawText(self.rect(), Qt.AlignCenter, "Apply a system state to draw the graph")
            return
        self._layout()
        rp, rr = 22, 24
        for i in range(self._n):
            for j in range(self._m):
                if self._alloc[i][j]:
                    hot = (f"R{j}", f"P{i}") in self._cycle
                    self._edge(p, f"R{j}", f"P{i}", t["danger"] if hot else t["accent2"], False,
                               str(self._alloc[i][j]), rr, rp)
                if self._req[i][j]:
                    hot = (f"P{i}", f"R{j}") in self._cycle
                    self._edge(p, f"P{i}", f"R{j}", t["danger"] if hot else t["warning"], True,
                               str(self._req[i][j]), rp, rr)
        for i in range(self._n):
            c = self._pos[f"P{i}"]
            dead = i in self._dead
            p.setPen(QPen(_qc(t["danger"] if dead else t["accent"]), 2))
            p.setBrush(_qc(t["danger"], 60) if dead else _qc(t["surface3"]))
            p.drawEllipse(c, rp, rp)
            p.setPen(_qc(t["text"]))
            p.setFont(QFont(styles.FONT_FAMILY, 10, QFont.Bold))
            p.drawText(QRectF(c.x() - rp, c.y() - rp, 2 * rp, 2 * rp), Qt.AlignCenter, f"P{i}")
        for j in range(self._m):
            c = self._pos[f"R{j}"]
            rect = QRectF(c.x() - rr, c.y() - 20, 2 * rr, 40)
            p.setPen(QPen(_qc(t["accent2"]), 2))
            p.setBrush(_qc(t["surface3"]))
            p.drawRoundedRect(rect, 6, 6)
            p.setPen(_qc(t["text"]))
            p.setFont(QFont(styles.FONT_FAMILY, 9, QFont.Bold))
            p.drawText(QRectF(rect.x(), rect.y() + 2, rect.width(), 18), Qt.AlignCenter, f"R{j}")
            n = min(self._instances[j], 8)
            p.setPen(Qt.NoPen)
            p.setBrush(_qc(t["accent2"]))
            for k in range(n):
                p.drawEllipse(QPointF(rect.x() + 8 + k * (rect.width() - 16) / max(n - 1, 1) if n > 1 else rect.center().x(),
                                      rect.y() + 29), 2.5, 2.5)
        # legend
        p.setFont(QFont(styles.FONT_FAMILY, 8))
        x = 12
        for text, col, dashed in (("allocation R→P", t["accent2"], False), ("request P→R", t["warning"], True),
                                  ("deadlock cycle", t["danger"], False)):
            p.setPen(QPen(_qc(col), 2, Qt.DashLine if dashed else Qt.SolidLine))
            p.drawLine(QPointF(x, self.height() - 14), QPointF(x + 22, self.height() - 14))
            p.setPen(_qc(t["muted"]))
            p.drawText(QPointF(x + 28, self.height() - 10), text)
            x += 140

    def mousePressEvent(self, e):
        for name, c in self._pos.items():
            if math.hypot(e.position().x() - c.x(), e.position().y() - c.y()) < 26:
                self._drag = name
                return

    def mouseMoveEvent(self, e):
        if self._drag:
            self._pos[self._drag] = QPointF(max(20, min(self.width() - 20, e.position().x())),
                                            max(20, min(self.height() - 20, e.position().y())))
            self.update()

    def mouseReleaseEvent(self, _):
        self._drag = None


# ======================================================================================================
# Task Manager widgets.  Plain QPainter (no pyqtgraph) so they always paint, in every theme and window size.
# ======================================================================================================
class LiveLineChart(QWidget):
    """Real-time line chart with area fill, grid, axis labels and an empty-state message.

    ``set_series(points, t_now)`` takes ``[(time, value), ...]`` ordered by time.  The x axis always starts at 0
    (never negative) and scrolls once more than ``window`` time units exist; older points stay in the data.
    """

    def __init__(self, color_key: str = "accent", unit: str = "%", y_max: float = 100.0, window: int = 60,
                 empty_text: str = "No simulation data yet.\nPress Start Simulation to begin."):
        super().__init__()
        self.color_key, self.unit, self.y_max, self.window = color_key, unit, y_max, window
        self.empty_text = empty_text
        self._pts: List[Tuple[float, float]] = []
        self._extra: List[str] = []          # optional tooltip detail per point
        self._plot = QRectF()
        self.setMinimumHeight(220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self._hover: Optional[int] = None

    # ---- data ---------------------------------------------------------------------------------------
    def set_series(self, points: Sequence[Tuple[float, float]], details: Optional[Sequence[str]] = None,
                   has_data: bool = True) -> None:
        self._pts = [(max(0.0, float(t)), max(0.0, float(v))) for t, v in points] if has_data else []
        self._extra = list(details) if details else []
        self._hover = None
        self.update()

    def clear(self) -> None:
        self.set_series([], has_data=False)

    def _x_range(self) -> Tuple[float, float]:
        tmax = self._pts[-1][0] if self._pts else 0.0
        if not self.window:                                   # window = 0 -> always fit the whole run, from 0
            return 0.0, max(tmax, 10.0)
        lo = max(0.0, tmax - self.window)
        return lo, max(float(self.window), tmax) if lo == 0 else tmax

    def _map(self, t: float, v: float, lo: float, hi: float) -> QPointF:
        r = self._plot
        x = r.left() + (t - lo) / max(hi - lo, 1e-9) * r.width()
        y = r.bottom() - min(v, self.y_max) / self.y_max * r.height()
        return QPointF(x, y)

    # ---- painting -----------------------------------------------------------------------------------
    def paintEvent(self, _):
        t = styles.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), _qc(t["surface"]))
        font = QFont(styles.FONT_FAMILY, 8)
        p.setFont(font)
        left, right, top, bottom = 46, 16, 14, 40
        self._plot = QRectF(left, top, max(self.width() - left - right, 10), max(self.height() - top - bottom, 10))
        r = self._plot
        # horizontal grid + % labels
        for frac in (0, 0.25, 0.5, 0.75, 1.0):
            y = r.bottom() - frac * r.height()
            p.setPen(QPen(_qc(t["grid"] if frac else t["border"]), 1))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(_qc(t["muted"]))
            lab = f"{self.y_max * frac:.0f}{self.unit}"
            p.drawText(QRectF(0, y - 8, left - 6, 16), Qt.AlignRight | Qt.AlignVCenter, lab)
        lo, hi = self._x_range()
        # vertical grid + time labels (time units, starting at 0)
        span = max(hi - lo, 1.0)
        step = 5 if span <= 30 else 10 if span <= 70 else 20
        first = int(lo // step) * step
        x_tick = first
        while x_tick <= hi + 1e-9:
            if x_tick >= lo:
                x = r.left() + (x_tick - lo) / span * r.width()
                p.setPen(QPen(_qc(t["grid"], 150), 1, Qt.DotLine))
                p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
                p.setPen(_qc(t["muted"]))
                p.drawText(QRectF(x - 20, r.bottom() + 5, 40, 16), Qt.AlignCenter, str(int(x_tick)))
            x_tick += step
        p.setPen(_qc(t["faint"]))
        p.drawText(QRectF(r.left(), r.bottom() + 22, r.width(), 14), Qt.AlignRight | Qt.AlignVCenter, "time (simulation units)")

        if not self._pts:
            p.setPen(_qc(t["muted"]))
            msg_font = QFont(styles.FONT_FAMILY, 10)
            p.setFont(msg_font)
            p.drawText(r, Qt.AlignCenter, self.empty_text)
            return

        col = QColor(t[self.color_key])
        visible = [pt for pt in self._pts if pt[0] >= lo - 1e-9]
        if len(visible) < len(self._pts) and len(self._pts) > len(visible):   # keep one point before the window edge
            visible = [self._pts[len(self._pts) - len(visible) - 1]] + visible
        pts = [self._map(tt, v, lo, hi) for tt, v in visible]
        p.save()
        p.setClipRect(r.adjusted(0, -2, 1, 2))
        path = QPainterPath(pts[0])
        for a, b in zip(pts, pts[1:]):                       # smooth curve, flat tangents keep it inside 0..100
            mx = (a.x() + b.x()) / 2
            path.cubicTo(QPointF(mx, a.y()), QPointF(mx, b.y()), b)
        fill = QPainterPath(path)
        fill.lineTo(QPointF(pts[-1].x(), r.bottom()))
        fill.lineTo(QPointF(pts[0].x(), r.bottom()))
        fill.closeSubpath()
        grad = QLinearGradient(0, r.top(), 0, r.bottom())
        grad.setColorAt(0, _qc(t[self.color_key], 110))
        grad.setColorAt(1, _qc(t[self.color_key], 8))
        p.fillPath(fill, QBrush(grad))
        p.setPen(QPen(col, 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.restore()
        # latest value marker + label
        last = pts[-1]
        p.setPen(QPen(_qc(t["surface"]), 2))
        p.setBrush(col)
        p.drawEllipse(last, 4.5, 4.5)
        value = visible[-1][1]
        p.setPen(col)
        bold = QFont(styles.FONT_FAMILY, 9)
        bold.setBold(True)
        p.setFont(bold)
        tag = QRectF(min(last.x() - 44, r.right() - 46), max(r.top(), last.y() - 26), 46, 18)
        p.drawText(tag, Qt.AlignRight | Qt.AlignVCenter, f"{value:.0f}{self.unit}")
        if self._hover is not None and 0 <= self._hover < len(visible):
            hp = pts[self._hover]
            p.setPen(QPen(_qc(t["muted"]), 1, Qt.DashLine))
            p.drawLine(QPointF(hp.x(), r.top()), QPointF(hp.x(), r.bottom()))
            p.setBrush(col)
            p.drawEllipse(hp, 4, 4)

    # ---- hover tooltip ------------------------------------------------------------------------------
    def mouseMoveEvent(self, e):
        if not self._pts or self._plot.width() <= 0:
            return
        lo, hi = self._x_range()
        tt = lo + (e.position().x() - self._plot.left()) / self._plot.width() * (hi - lo)
        best = min(range(len(self._pts)), key=lambda i: abs(self._pts[i][0] - tt))
        t_, v_ = self._pts[best]
        extra = f"\n{self._extra[best]}" if best < len(self._extra) and self._extra[best] else ""
        QToolTip.showText(e.globalPosition().toPoint(), f"t = {t_:.0f}\n{v_:.1f}{self.unit}{extra}", self)

    def leaveEvent(self, _):
        self._hover = None
        self.update()


class RingGauge(QWidget):
    """Large circular indicator (CPU / memory utilisation) with the percentage in the middle."""

    def __init__(self, caption: str = "", color_key: str = "accent", size: int = 150):
        super().__init__()
        self.caption, self.color_key = caption, color_key
        self.value = 0.0
        self.setMinimumSize(size, size)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)

    def set_value(self, v: float) -> None:
        self.value = max(0.0, min(100.0, float(v)))
        self.update()

    def paintEvent(self, _):
        t = styles.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height()) - 16
        rect = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        pen = QPen(_qc(t["surface3"]), max(9, side / 11), Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, 0, 360 * 16)
        pen.setColor(QColor(t[self.color_key]))
        p.setPen(pen)
        p.drawArc(rect, 90 * 16, int(-self.value / 100 * 360 * 16))
        f = QFont(styles.FONT_FAMILY, max(14, int(side / 6)))
        f.setBold(True)
        p.setFont(f)
        p.setPen(_qc(t["text"]))
        p.drawText(rect.adjusted(0, -side * 0.10, 0, -side * 0.10), Qt.AlignCenter, f"{self.value:.0f}%")
        p.setFont(QFont(styles.FONT_FAMILY, 8))
        p.setPen(_qc(t["muted"]))
        p.drawText(rect.adjusted(side * 0.12, side * 0.60, -side * 0.12, 0), Qt.AlignHCenter | Qt.AlignTop, self.caption)


class BarChart(QWidget):
    """Compact vertical bar chart (one bar per process) with value labels."""

    def __init__(self, unit: str = "%", y_max: Optional[float] = 100.0,
                 empty_text: str = "No processes to chart yet."):
        super().__init__()
        self.unit, self.y_max, self.empty_text = unit, y_max, empty_text
        self._bars: List[Tuple[str, float, str]] = []
        self.setMinimumHeight(200)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_bars(self, bars: Sequence[Tuple[str, float, str]]) -> None:
        self._bars = list(bars)
        self.update()

    def paintEvent(self, _):
        t = styles.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), _qc(t["surface"]))
        p.setFont(QFont(styles.FONT_FAMILY, 8))
        if not self._bars:
            p.setPen(_qc(t["muted"]))
            p.drawText(self.rect(), Qt.AlignCenter, self.empty_text)
            return
        left, right, top, bottom = 46, 12, 18, 26
        area = QRectF(left, top, max(self.width() - left - right, 10), max(self.height() - top - bottom, 10))
        ymax = self.y_max or max(max(v for _, v, _ in self._bars), 1.0) * 1.15
        for frac in (0, 0.5, 1.0):
            y = area.bottom() - frac * area.height()
            p.setPen(QPen(_qc(t["grid"] if frac else t["border"]), 1))
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            p.setPen(_qc(t["muted"]))
            p.drawText(QRectF(0, y - 8, left - 6, 16), Qt.AlignRight | Qt.AlignVCenter, f"{ymax * frac:.0f}{self.unit}")
        slot = area.width() / len(self._bars)
        bw = min(slot * 0.6, 44)
        for i, (name, v, color) in enumerate(self._bars):
            h = min(v, ymax) / ymax * area.height()
            x = area.left() + i * slot + (slot - bw) / 2
            rect = QRectF(x, area.bottom() - h, bw, max(h, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(_qc(color))
            p.drawRoundedRect(rect, 4, 4)
            p.setPen(_qc(t["muted"]))
            p.drawText(QRectF(area.left() + i * slot, area.bottom() + 4, slot, 16), Qt.AlignCenter, name)
            if v > 0:
                p.setPen(_qc(t["text"]))
                p.drawText(QRectF(x - 14, rect.top() - 16, bw + 28, 14), Qt.AlignCenter, f"{v:.0f}")
