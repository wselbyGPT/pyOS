// Author: William Selby

#!/usr/bin/env python3
"""
theme.py

Shared dark theme + font for the WSL mini-desktop and all sub-apps.
"""

from PyQt5.QtGui import QFont


def build_global_stylesheet() -> str:
    """
    Single dark theme for everything: menus, taskbar, subwindows,
    explorer, browser, text inputs, etc.
    """
    return """
    QMainWindow {
        background-color: #020617;
    }
    QMdiArea {
        background: transparent;
    }
    QToolBar {
        background-color: #020617;
        border: none;
        spacing: 6px;
        padding: 4px;
    }
    QToolBar QToolButton {
        background: transparent;
        color: #e5e7eb;
        padding: 4px 8px;
        border-radius: 6px;
    }
    QToolBar QToolButton:hover {
        background-color: #1e293b;
    }
    QLabel {
        color: #e5e7eb;
    }
    QPushButton {
        background-color: #0f172a;
        color: #e5e7eb;
        border-radius: 12px;
        padding: 8px 12px;
        border: 1px solid #1f2937;
        font-weight: 500;
    }
    QPushButton:hover {
        background-color: #1f2937;
    }
    QPushButton:pressed {
        background-color: #020617;
    }
    QMenu {
        background-color: #020617;
        border: 1px solid #1f2937;
        color: #e5e7eb;
    }
    QMenu::item {
        padding: 6px 18px;
    }
    QMenu::item:selected {
        background-color: #1d4ed8;
        color: #e5e7eb;
    }
    QDockWidget {
        background-color: #020617;
        border-right: 1px solid #111827;
    }
    QStatusBar {
        background-color: #020617;
        color: #9ca3af;
    }
    QTreeView {
        background-color: #020617;
        alternate-background-color: #030712;
        color: #e5e7eb;
        selection-background-color: #1d4ed8;
        selection-color: #e5e7eb;
        border: none;
    }
    QHeaderView::section {
        background-color: #020617;
        color: #9ca3af;
        border: none;
        padding: 4px 6px;
    }
    QPlainTextEdit, QTextEdit {
        background-color: #020617;
        color: #e5e7eb;
        border: 1px solid #1f2937;
        border-radius: 8px;
    }
    QLineEdit {
        background-color: #020617;
        color: #e5e7eb;
        border-radius: 8px;
        border: 1px solid #1f2937;
        padding: 4px 6px;
    }
    QTabWidget::pane {
        border: 1px solid #1f2937;
        border-radius: 8px;
        background-color: #020617;
    }
    QTabBar::tab {
        background-color: #020617;
        color: #9ca3af;
        padding: 6px 10px;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        border: 1px solid #1f2937;
        border-bottom: none;
        margin-right: 2px;
    }
    QTabBar::tab:selected {
        background-color: #1f2937;
        color: #e5e7eb;
    }
    QMdiSubWindow {
        background-color: #020617;
        border-radius: 10px;
        border: 1px solid #1f2937;
    }
    QMdiSubWindow::title {
        background-color: #020617;
        color: #e5e7eb;
        padding-left: 8px;
    }
    QScrollArea {
        border: 1px solid #1f2937;
        border-radius: 8px;
        background-color: #020617;
    }
    QListWidget {
        background-color: #020617;
        color: #e5e7eb;
        border: 1px solid #1f2937;
        border-radius: 8px;
    }
    QSplitter::handle {
        background-color: #111827;
    }
    """


def apply_theme(app) -> None:
    """
    Apply the global style/theme to a QApplication.
    """
    app.setStyle("Fusion")
    app.setFont(QFont("DejaVu Sans", 10))
    app.setStyleSheet(build_global_stylesheet())
