"""Vector line icons painted with QPainter (crisp at any DPI, recoloured per theme)."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _stroke(p: QPainter, color: str, w: float = 1.8) -> None:
    pen = QPen(QColor(color), w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)


def _line(p, *pts):
    path = QPainterPath(QPointF(*pts[0]))
    for pt in pts[1:]:
        path.lineTo(QPointF(*pt))
    p.drawPath(path)


def _draw(name: str, p: QPainter, color: str) -> None:
    r = p.drawRoundedRect
    if name == "dashboard":
        for x, y, w, h in ((3, 3, 7, 9), (14, 3, 7, 5), (3, 16, 7, 5), (14, 12, 7, 9)):
            r(QRectF(x, y, w, h), 2, 2)
    elif name == "cpu":
        r(QRectF(6, 6, 12, 12), 2.5, 2.5)
        r(QRectF(9.5, 9.5, 5, 5), 1, 1)
        for v in (9, 15):
            _line(p, (v, 3), (v, 6)); _line(p, (v, 18), (v, 21))
            _line(p, (3, v), (6, v)); _line(p, (18, v), (21, v))
    elif name == "process":
        for y in (6, 12, 18):
            p.drawEllipse(QPointF(5, y), 1, 1)
            _line(p, (9, y), (20, y))
    elif name == "memory":
        r(QRectF(3, 7, 18, 10), 2, 2)
        for x in (7, 11, 15):
            _line(p, (x, 10), (x, 14))
        _line(p, (6, 17), (6, 20)); _line(p, (12, 17), (12, 20)); _line(p, (18, 17), (18, 20))
    elif name == "swap":
        _line(p, (4, 8), (19, 8)); _line(p, (15, 4), (19, 8), (15, 12))
        _line(p, (20, 16), (5, 16)); _line(p, (9, 12), (5, 16), (9, 20))
    elif name == "deadlock":
        p.drawEllipse(QPointF(6, 7), 3, 3); p.drawEllipse(QPointF(18, 7), 3, 3)
        r(QRectF(9, 15, 6, 5), 1.5, 1.5)
        _line(p, (8.5, 9.5), (11, 15)); _line(p, (15.5, 9.5), (13, 15)); _line(p, (9, 7), (15, 7))
    elif name == "folder":
        _line(p, (3, 7), (3, 19), (21, 19), (21, 9), (11, 9), (9, 6), (4, 6), (3, 7))
    elif name == "shield":
        _line(p, (12, 3), (20, 6), (20, 12), (12, 21), (4, 12), (4, 6), (12, 3))
        _line(p, (8.5, 12), (11, 14.5), (15.5, 9.5))
    elif name == "monitor":
        r(QRectF(3, 4, 18, 12), 2, 2); _line(p, (8, 20), (16, 20)); _line(p, (12, 16), (12, 20))
        _line(p, (6, 12), (9, 9), (12, 11), (17, 7))
    elif name == "chart":
        _line(p, (4, 20), (20, 20)); r(QRectF(6, 12, 3, 8), 1, 1); r(QRectF(11, 6, 3, 14), 1, 1); r(QRectF(16, 9, 3, 11), 1, 1)
    elif name == "gear":
        p.drawEllipse(QPointF(12, 12), 3.2, 3.2); p.drawEllipse(QPointF(12, 12), 7.5, 7.5)
        for a in ((12, 2), (12, 22), (2, 12), (22, 12)):
            _line(p, (12 + (a[0] - 12) * 0.78, 12 + (a[1] - 12) * 0.78), a)
    elif name == "info":
        p.drawEllipse(QPointF(12, 12), 9, 9); _line(p, (12, 11), (12, 17)); _line(p, (12, 7.5), (12, 7.6))
    elif name == "search":
        p.drawEllipse(QPointF(10.5, 10.5), 6, 6); _line(p, (15, 15), (20, 20))
    elif name == "bell":
        _line(p, (6, 16), (6, 11), (8, 6), (16, 6), (18, 11), (18, 16), (20, 18), (4, 18), (6, 16))
        _line(p, (10, 21), (14, 21))
    elif name == "sun":
        p.drawEllipse(QPointF(12, 12), 4, 4)
        for dx, dy in ((0, -1), (0, 1), (1, 0), (-1, 0), (.7, .7), (-.7, -.7), (.7, -.7), (-.7, .7)):
            _line(p, (12 + dx * 7, 12 + dy * 7), (12 + dx * 9.5, 12 + dy * 9.5))
    elif name == "moon":
        moon = QPainterPath(); moon.addEllipse(QPointF(12, 12), 8, 8)
        cut = QPainterPath(); cut.addEllipse(QPointF(16.5, 8.5), 7, 7)
        p.drawPath(moon.subtracted(cut))
    elif name == "play":
        _line(p, (8, 5), (19, 12), (8, 19), (8, 5))
    elif name == "pause":
        _line(p, (8, 5), (8, 19)); _line(p, (16, 5), (16, 19))
    elif name == "step":
        _line(p, (6, 5), (15, 12), (6, 19), (6, 5)); _line(p, (19, 5), (19, 19))
    elif name == "reset":
        path = QPainterPath(); path.arcTo(QRectF(5, 5, 14, 14), 90, 270); p.drawPath(path)
        _line(p, (12, 2), (12, 7), (8, 5))
    elif name == "plus":
        _line(p, (12, 5), (12, 19)); _line(p, (5, 12), (19, 12))
    elif name == "trash":
        _line(p, (4, 7), (20, 7)); _line(p, (6, 7), (7, 20), (17, 20), (18, 7)); _line(p, (9, 7), (9, 4), (15, 4), (15, 7))
    elif name == "edit":
        _line(p, (4, 20), (5, 15), (16, 4), (20, 8), (9, 19), (4, 20))
    elif name == "download":
        _line(p, (12, 4), (12, 15)); _line(p, (7, 11), (12, 16), (17, 11)); _line(p, (5, 20), (19, 20))
    elif name == "pulse":
        r(QRectF(3, 4, 18, 16), 2.5, 2.5)
        _line(p, (6, 13), (9, 13), (11, 8), (13.5, 16), (15, 13), (18, 13))
    elif name == "chevron":
        _line(p, (9, 6), (15, 12), (9, 18))
    else:
        p.drawEllipse(QPointF(12, 12), 8, 8)


def make_icon(name: str, color: str, size: int = 20) -> QIcon:
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size * scale / 24.0, size * scale / 24.0)
    _stroke(p, color)
    _draw(name, p, color)
    p.end()
    pm.setDevicePixelRatio(1)
    return QIcon(pm)
