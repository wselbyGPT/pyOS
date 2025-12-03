// Author: William Selby
#!/usr/bin/env python3
"""
desktop.py

Mini "desktop environment" for WSL Ubuntu using PyQt5.

Requires:
    theme.py      -> apply_theme(app)
    explorer.py   -> FileExplorer
    browser.py    -> MiniBrowser
    editor.py     -> MainWindow (multi-tab code editor)
    crypt.py      -> CryptoWindow (TEA/XTEA/XXTEA utility)

Run:
    python3 desktop.py
"""

import sys
import shutil
import subprocess

from PyQt5.QtCore import Qt, QTimer, QDateTime
from PyQt5.QtGui import QPainter, QLinearGradient, QColor, QFont
from PyQt5.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QFrame,
    QMdiArea,
    QMenu,
    QAction,
    QSizePolicy,
    QMessageBox,
    QTabWidget,
)

from theme import apply_theme
from explorer import FileExplorer
from browser import MiniBrowser
from editor import MainWindow as TextEditorWindow
from crypt import CryptoWindow


# ---------------------------------------------------------------------------
# Desktop background widget
# ---------------------------------------------------------------------------


class DesktopBackground(QWidget):
    """Paints a gradient wallpaper behind everything."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAutoFillBackground(False)

    def paintEvent(self, event):
        painter = QPainter(self)
        rect = self.rect()

        # Smooth dark gradient
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor("#020617"))  # near black
        grad.setColorAt(0.3, QColor("#111827"))  # dark indigo
        grad.setColorAt(0.7, QColor("#1f2937"))  # slate
        grad.setColorAt(1.0, QColor("#4b5563"))  # gray

        painter.fillRect(rect, grad)


# ---------------------------------------------------------------------------
# Main desktop window
# ---------------------------------------------------------------------------


class DesktopMainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("WSL Mini Desktop")
        self.setMinimumSize(1024, 640)

        # Central background
        bg = DesktopBackground()
        self.setCentralWidget(bg)

        root_layout = QVBoxLayout(bg)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Center area: launcher + MDI
        center_layout = QHBoxLayout()
        center_layout.setContentsMargins(12, 12, 12, 0)
        center_layout.setSpacing(12)

        self.launcher_frame = self._build_launcher()
        self.desktop_frame = self._build_desktop_frame()

        center_layout.addWidget(self.launcher_frame)
        center_layout.addWidget(self.desktop_frame, 1)

        # Taskbar
        self.taskbar_frame = self._build_taskbar()

        root_layout.addLayout(center_layout, 1)
        root_layout.addWidget(self.taskbar_frame)

        # Clock update
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start(1000)
        self.update_clock()

    # ------------------------------------------------------------------
    # UI building blocks
    # ------------------------------------------------------------------

    def _build_launcher(self) -> QWidget:
        frame = QFrame()
        frame.setObjectName("launcherFrame")
        frame.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        frame.setStyleSheet(
            """
            #launcherFrame {
                background-color: rgba(15, 23, 42, 210);
                border-radius: 18px;
            }
            QToolButton {
                color: #e5e7eb;
                background-color: transparent;
                border: none;
                padding: 8px 12px;
                text-align: left;
                font-size: 11pt;
            }
            QToolButton:hover {
                background-color: rgba(55, 65, 81, 230);
                border-radius: 12px;
            }
            QLabel {
                color: #9ca3af;
            }
            """
        )

        layout = QVBoxLayout(frame)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(4)

        # Title
        title = QLabel("WSL Desktop")
        title_font = QFont()
        title_font.setPointSize(11)
        title_font.setBold(True)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        layout.addSpacing(6)

        def add_button(text: str, icon: str, slot):
            btn = QToolButton()
            btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            btn.setText(f"{icon}  {text}")
            btn.clicked.connect(slot)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setMinimumWidth(140)
            layout.addWidget(btn)

        add_button("Terminal", "💻", self.launch_terminal)
        add_button("Files", "📁", self.launch_files)
        add_button("Browser", "🌐", self.launch_browser)
        add_button("Editor", "📝", self.launch_editor)
        add_button("Crypto", "🔐", self.launch_crypto)

        layout.addStretch(1)

        user_label = QLabel("WSL • Ubuntu")
        user_label.setAlignment(Qt.AlignCenter)
        small_font = QFont()
        small_font.setPointSize(9)
        user_label.setFont(small_font)
        layout.addWidget(user_label)

        return frame

    def _build_desktop_frame(self) -> QWidget:
        frame = QFrame()
        frame.setObjectName("desktopInnerFrame")
        frame.setStyleSheet(
            """
            #desktopInnerFrame {
                background-color: rgba(15, 23, 42, 170);
                border-radius: 18px;
                border: 1px solid rgba(148, 163, 184, 80);
            }
            QMdiArea {
                background: transparent;
            }
            QMdiSubWindow {
                background-color: #020617;
                border-radius: 10px;
            }
            QMdiSubWindow::title {
                background-color: #0f172a;
                color: #e5e7eb;
            }
            """
        )

        layout = QVBoxLayout(frame)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        # Optional label strip
        header = QLabel("Home")
        header_font = QFont()
        header_font.setPointSize(10)
        header_font.setBold(True)
        header.setFont(header_font)
        header.setStyleSheet("color: #e5e7eb;")
        layout.addWidget(header)

        # MDI area
        self.mdi = QMdiArea()
        self.mdi.setViewMode(QMdiArea.TabbedView)
        self.mdi.setTabsClosable(True)
        self.mdi.setTabsMovable(True)
        self.mdi.setTabShape(QTabWidget.Rounded)
        # setTabBarAutoHide is not available on your Qt version, so we skip it

        layout.addWidget(self.mdi, 1)

        return frame

    def _build_taskbar(self) -> QWidget:
        frame = QFrame()
        frame.setObjectName("taskbarFrame")
        frame.setFixedHeight(40)
        frame.setStyleSheet(
            """
            #taskbarFrame {
                background-color: rgba(15, 23, 42, 240);
                border-top: 1px solid rgba(148, 163, 184, 80);
            }
            QToolButton {
                color: #e5e7eb;
                background-color: transparent;
                border: none;
                padding: 4px 8px;
                font-size: 10pt;
            }
            QToolButton:hover {
                background-color: rgba(55, 65, 81, 230);
                border-radius: 10px;
            }
            QLabel {
                color: #d1d5db;
            }
            """
        )

        layout = QHBoxLayout(frame)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(8)

        # Home button with machine state menu
        self.home_button = QToolButton()
        self.home_button.setText("⌂")
        self.home_button.setToolTip("Home / Machine")
        self.home_button.setCursor(Qt.PointingHandCursor)

        self.home_menu = QMenu(self)
        act_lock = QAction("Lock Screen (placeholder)", self)
        act_lock.triggered.connect(self.lock_screen)

        act_restart = QAction("Restart Desktop", self)
        act_restart.triggered.connect(self.restart_desktop)

        act_quit = QAction("Quit", self)
        act_quit.triggered.connect(QApplication.instance().quit)

        self.home_menu.addAction(act_lock)
        self.home_menu.addSeparator()
        self.home_menu.addAction(act_restart)
        self.home_menu.addAction(act_quit)

        self.home_button.setMenu(self.home_menu)
        self.home_button.setPopupMode(QToolButton.InstantPopup)

        layout.addWidget(self.home_button)

        # Center title / status
        self.center_label = QLabel("Ready")
        center_font = QFont()
        center_font.setPointSize(9)
        self.center_label.setFont(center_font)
        layout.addWidget(self.center_label)
        layout.addStretch(1)

        # Clock on right
        self.clock_label = QLabel("")
        clock_font = QFont()
        clock_font.setPointSize(9)
        self.clock_label.setFont(clock_font)
        self.clock_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(self.clock_label)

        return frame

    # ------------------------------------------------------------------
    # Machine state helpers
    # ------------------------------------------------------------------

    def lock_screen(self):
        # Placeholder - you could later add a simple lock overlay widget.
        QMessageBox.information(
            self,
            "Lock Screen",
            "Lock screen is not implemented yet.",
        )

    def restart_desktop(self):
        """Restart this Python process."""
        QApplication.instance().quit()
        # If you want a true restart, you can wrap this in a shell script and relaunch.

    def update_clock(self):
        now = QDateTime.currentDateTime()
        self.clock_label.setText(now.toString("ddd MMM dd  hh:mm:ss"))

    # ------------------------------------------------------------------
    # Launchers for sub-apps
    # ------------------------------------------------------------------

    def launch_terminal(self):
        """Open an external terminal in WSL/X11 if available."""
        candidates = [
            ("wt.exe", ["wt.exe", "wsl"]),           # Windows Terminal
            ("x-terminal-emulator", ["x-terminal-emulator"]),
            ("gnome-terminal", ["gnome-terminal"]),
            ("konsole", ["konsole"]),
            ("xterm", ["xterm"]),
        ]
        for name, cmd in candidates:
            if shutil.which(name):
                try:
                    subprocess.Popen(cmd)
                    self.center_label.setText("Opened terminal")
                    return
                except Exception:
                    continue

        QMessageBox.information(
            self,
            "Terminal",
            "No graphical terminal emulator found (x-terminal-emulator / gnome-terminal / xterm / wt.exe).",
        )

    def _focus_existing_window(self, widget_type):
        """If an MDI subwindow of the given widget_type exists, focus it and return True."""
        for sub in self.mdi.subWindowList():
            if isinstance(sub.widget(), widget_type):
                self.mdi.setActiveSubWindow(sub)
                sub.showNormal()
                sub.raise_()
                return True
        return False

    def launch_files(self, start_path=None):
        if self._focus_existing_window(FileExplorer):
            self.center_label.setText("Files")
            return

        explorer = FileExplorer(start_path=start_path, parent=self)
        sub = self.mdi.addSubWindow(explorer)
        sub.setWindowTitle("Files")
        sub.resize(1100, 700)
        explorer.show()
        sub.show()
        self.center_label.setText("Files")

    def launch_browser(self, url: str | None = None):
        if self._focus_existing_window(MiniBrowser):
            self.center_label.setText("Browser")
            return

        start_url = url or "https://duckduckgo.com"
        browser = MiniBrowser(start_url)
        browser.setParent(self.mdi)
        sub = self.mdi.addSubWindow(browser)
        sub.setWindowTitle("Browser")
        sub.resize(1100, 750)
        browser.show()
        sub.show()
        self.center_label.setText("Browser")

    def launch_editor(self, paths=None):
        if self._focus_existing_window(TextEditorWindow):
            self.center_label.setText("Editor")
            return

        editor = TextEditorWindow(initial_paths=paths or [], parent=self)
        sub = self.mdi.addSubWindow(editor)
        sub.setWindowTitle("Editor")
        sub.resize(1100, 750)
        editor.show()
        sub.show()
        self.center_label.setText("Editor")

    def launch_crypto(self):
        if self._focus_existing_window(CryptoWindow):
            self.center_label.setText("Crypto")
            return

        crypto = CryptoWindow()
        crypto.setParent(self.mdi)
        sub = self.mdi.addSubWindow(crypto)
        sub.setWindowTitle("Crypto")
        sub.resize(1000, 700)
        crypto.show()
        sub.show()
        self.center_label.setText("Crypto")


# ---------------------------------------------------------------------------
# main()
# ---------------------------------------------------------------------------


def main():
    app = QApplication(sys.argv)
    apply_theme(app)  # shared dark theme for the whole desktop

    win = DesktopMainWindow()

    # Autosize to available screen geometry
    screen = app.primaryScreen()
    if screen is not None:
        rect = screen.availableGeometry()
        win.setGeometry(rect)

    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
