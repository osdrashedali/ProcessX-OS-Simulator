"""ProcessX design system: colour tokens, typography, spacing and the global QSS."""
from __future__ import annotations

import re
from typing import Dict

FONT_FAMILY = "Segoe UI"
SPACING = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24}
RADIUS = 8

THEMES: Dict[str, Dict[str, str]] = {
    "dark": {
        "bg": "#0D1220", "surface": "#141B2D", "surface2": "#1A2338", "surface3": "#222D46",
        "border": "#27324B", "text": "#E7ECF5", "muted": "#8793AC", "faint": "#5B6784",
        "accent": "#4F8EF7", "accent_hover": "#6BA0FA", "accent_text": "#FFFFFF", "accent2": "#22B8CF",
        "success": "#38B27F", "warning": "#E8A33D", "danger": "#E5617A",
        "sidebar": "#0A0F1B", "select": "#1F3358", "grid": "#202A41",
    },
    "light": {
        "bg": "#F3F5F9", "surface": "#FFFFFF", "surface2": "#F6F8FC", "surface3": "#E9EDF5",
        "border": "#DCE2EE", "text": "#18202F", "muted": "#5F6B82", "faint": "#98A2B8",
        "accent": "#2F6FE4", "accent_hover": "#1F5FD2", "accent_text": "#FFFFFF", "accent2": "#0E9DB5",
        "success": "#1F9D68", "warning": "#C98616", "danger": "#D33F5E",
        "sidebar": "#FFFFFF", "select": "#E1ECFF", "grid": "#E5E9F2",
    },
}
PROCESS_COLORS = ["#4F8EF7", "#22B8CF", "#8B7CF6", "#38B27F", "#E8A33D", "#E5617A", "#5FA8D3", "#B76FD6",
                  "#7DBE5B", "#E0805A"]

_current = "dark"


def theme_name() -> str:
    return _current


def set_theme(name: str) -> None:
    global _current
    _current = name if name in THEMES else "dark"


def tokens() -> Dict[str, str]:
    return THEMES[_current]


def pid_color(pid: str) -> str:
    """Stable colour per process / periodic task (jobs 'T1#3' share the colour of 'T1')."""
    group = pid.split("#")[0]
    digits = re.findall(r"\d+", group)
    idx = int(digits[0]) - 1 if digits else sum(ord(c) for c in group)
    return PROCESS_COLORS[idx % len(PROCESS_COLORS)]


def build_qss() -> str:
    t = tokens()
    return f"""
* {{ font-family: "{FONT_FAMILY}", "Inter", "Segoe UI Variable", sans-serif; font-size: 13px; }}
QMainWindow, QDialog {{ background: {t['bg']}; }}
QWidget {{ color: {t['text']}; }}
QWidget#page, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {t['bg']}; }}
QLabel {{ background: transparent; }}
QLabel#title {{ font-size: 20px; font-weight: 600; }}
QLabel#subtitle, QLabel[role="muted"] {{ color: {t['muted']}; }}
QLabel#sectionTitle {{ font-size: 13px; font-weight: 600; color: {t['text']}; }}
QLabel#statValue {{ font-size: 24px; font-weight: 600; }}
QLabel#metricValue {{ font-size: 26px; font-weight: 700; }}
QFrame#metricCard {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 12px; }}
QFrame#metricCard:hover {{ border-color: {t['accent']}; }}
QPushButton[variant="danger"]:hover {{ background: {t['danger']}; border-color: {t['danger']}; color: #FFFFFF; }}
QPushButton[variant="danger"]:disabled {{ color: {t['faint']}; border-color: {t['border']}; }}
QPushButton:focus {{ border-color: {t['accent']}; }}
QLabel#statLabel {{ color: {t['muted']}; font-size: 12px; }}
QLabel[role="badge"] {{ border-radius: 9px; padding: 2px 9px; font-size: 11px; font-weight: 600;
    background: {t['surface3']}; color: {t['muted']}; }}
QLabel[state="ok"] {{ background: rgba(56,178,127,40); color: {t['success']}; }}
QLabel[state="warn"] {{ background: rgba(232,163,61,40); color: {t['warning']}; }}
QLabel[state="bad"] {{ background: rgba(229,97,122,40); color: {t['danger']}; }}

QFrame#card {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: {RADIUS + 2}px; }}
QFrame#sidebar {{ background: {t['sidebar']}; border-right: 1px solid {t['border']}; }}
QFrame#topbar {{ background: {t['bg']}; border-bottom: 1px solid {t['border']}; }}
QFrame#divider {{ background: {t['border']}; max-height: 1px; min-height: 1px; }}
QFrame#banner {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-left: 3px solid {t['accent2']};
    border-radius: 6px; }}

QPushButton {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 7px;
    padding: 7px 14px; color: {t['text']}; }}
QPushButton:hover {{ background: {t['surface3']}; }}
QPushButton:pressed {{ background: {t['border']}; }}
QPushButton:disabled {{ color: {t['faint']}; background: {t['surface']}; }}
QPushButton[variant="primary"] {{ background: {t['accent']}; border-color: {t['accent']}; color: {t['accent_text']}; font-weight: 600; }}
QPushButton[variant="primary"]:hover {{ background: {t['accent_hover']}; }}
QPushButton[variant="primary"]:disabled {{ background: {t['surface3']}; border-color: {t['border']}; color: {t['faint']}; }}
QPushButton[variant="danger"] {{ color: {t['danger']}; }}
QPushButton[variant="ghost"] {{ background: transparent; border-color: transparent; }}
QPushButton[variant="ghost"]:hover {{ background: {t['surface3']}; }}
QPushButton#navButton {{ background: transparent; border: none; text-align: left; padding: 9px 12px;
    border-radius: 7px; color: {t['muted']}; }}
QPushButton#navButton:hover {{ background: {t['surface2']}; color: {t['text']}; }}
QPushButton#navButton:checked {{ background: {t['select']}; color: {t['text']}; font-weight: 600; }}
QPushButton#iconButton {{ background: transparent; border: none; border-radius: 7px; padding: 6px; }}
QPushButton#iconButton:hover {{ background: {t['surface3']}; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 7px; padding: 6px 9px;
    selection-background-color: {t['accent']}; selection-color: white; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {t['accent']}; }}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ color: {t['faint']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; border: 1px solid {t['border']};
    selection-background-color: {t['select']}; selection-color: {t['text']}; outline: 0; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; }}

QTableWidget, QTableView, QListWidget, QTreeWidget {{ background: {t['surface']}; alternate-background-color: {t['surface2']};
    border: 1px solid {t['border']}; border-radius: 8px; gridline-color: transparent; outline: 0; }}
QTableWidget::item, QTreeWidget::item, QListWidget::item {{ padding: 5px 8px; border: none; }}
QTableWidget::item:selected, QTreeWidget::item:selected, QListWidget::item:selected {{
    background: {t['select']}; color: {t['text']}; }}
QHeaderView::section {{ background: {t['surface']}; color: {t['muted']}; border: none;
    border-bottom: 1px solid {t['border']}; padding: 7px 8px; font-weight: 600; font-size: 12px; }}
QTableCornerButton::section {{ background: {t['surface']}; border: none; }}

QTabWidget::pane {{ border: 1px solid {t['border']}; border-radius: 8px; background: {t['surface']}; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {t['muted']}; padding: 8px 16px; border: none;
    border-bottom: 2px solid transparent; margin-right: 2px; }}
QTabBar::tab:selected {{ color: {t['text']}; border-bottom: 2px solid {t['accent']}; font-weight: 600; }}
QTabBar::tab:hover {{ color: {t['text']}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 4px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: {t['faint']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 4px; min-width: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QSlider::groove:horizontal {{ height: 4px; background: {t['border']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {t['accent']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {t['text']}; width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; }}
QProgressBar {{ background: {t['surface3']}; border: none; border-radius: 4px; max-height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {t['accent']}; border-radius: 4px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {t['border']}; background: {t['surface2']}; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; }}
QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 8px; border: 1px solid {t['border']}; background: {t['surface2']}; }}
QRadioButton::indicator:checked {{ background: {t['accent']}; border: 3px solid {t['surface2']}; outline: 1px solid {t['accent']}; }}
QSplitter::handle {{ background: transparent; }}
QToolTip {{ background: {t['surface3']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 5px 8px; }}
QMenu {{ background: {t['surface']}; border: 1px solid {t['border']}; padding: 4px; border-radius: 8px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: {t['select']}; }}
QGroupBox {{ border: 1px solid {t['border']}; border-radius: 8px; margin-top: 12px; padding-top: 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: {t['muted']}; padding: 0 4px; }}
"""
