// Author: William Selby
#!/usr/bin/env python3
"""
browser.py

MiniBrowser JS window with JS console, used as a sub-window inside the
desktop. Can also be run standalone:

    python3 browser.py https://duckduckgo.com
"""

import sys

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QMainWindow,
    QToolBar,
    QAction,
    QLineEdit,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QSplitter,
)
from PyQt5.QtWebEngineWidgets import (
    QWebEngineView,
    QWebEnginePage,
    QWebEngineSettings,
)

from theme import apply_theme


class BrowserPage(QWebEnginePage):
    """Custom page to capture JavaScript console messages."""

    def __init__(self, console_callback, parent=None):
        super().__init__(parent)
        self.console_callback = console_callback

    def javaScriptConsoleMessage(self, level, message, line_number, source_id):
        level_map = {
            QWebEnginePage.InfoMessageLevel: "INFO",
            QWebEnginePage.WarningMessageLevel: "WARN",
            QWebEnginePage.ErrorMessageLevel: "ERROR",
        }
        level_name = level_map.get(level, "UNKNOWN")
        if self.console_callback:
            self.console_callback(level_name, message, line_number, source_id)
        super().javaScriptConsoleMessage(level, message, line_number, source_id)


class MiniBrowser(QMainWindow):
    def __init__(self, initial_url: str = "https://duckduckgo.com", parent=None):
        super().__init__(parent)

        self.home_url = "https://example.org"
        self.js_enabled = True

        self.setWindowTitle("MiniBrowser JS")
        self.resize(1100, 750)

        # --- Web view with custom page (for JS console) ---
        self.view = QWebEngineView()
        self.page = BrowserPage(self.handle_js_console_message, self)
        self.view.setPage(self.page)

        self.view.settings().setAttribute(
            QWebEngineSettings.JavascriptEnabled, True
        )

        # --- Central layout: splitter (page + JS console) ---
        central = QWidget()
        self.setCentralWidget(central)

        vbox = QVBoxLayout(central)
        vbox.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Vertical)
        vbox.addWidget(splitter)

        splitter.addWidget(self.view)

        # Bottom: JS console + JS input
        console_container = QWidget()
        console_layout = QVBoxLayout(console_container)
        console_layout.setContentsMargins(4, 2, 4, 2)

        # JS input row
        js_row = QHBoxLayout()
        js_label = QLabel("JS:")
        self.js_input = QLineEdit()
        self.js_input.setPlaceholderText("Type JavaScript here and press Enter or Run")
        js_run_btn = QPushButton("Run")
        js_run_btn.clicked.connect(self.run_js_from_input)
        self.js_input.returnPressed.connect(self.run_js_from_input)

        js_row.addWidget(js_label)
        js_row.addWidget(self.js_input)
        js_row.addWidget(js_run_btn)

        console_layout.addLayout(js_row)

        # Console text area
        self.console = QTextEdit()
        self.console.setReadOnly(True)
        self.console.setLineWrapMode(QTextEdit.NoWrap)
        self.console.setPlaceholderText("JavaScript console (console.log and eval results)…")
        self.console.setFontFamily("DejaVu Sans Mono")
        self.console.setFontPointSize(9)

        console_layout.addWidget(self.console)

        splitter.addWidget(console_container)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)

        # --- Toolbar with navigation + URL bar + JS toggle ---
        toolbar = QToolBar("Navigation")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        back_action = QAction("◀", self)
        back_action.setStatusTip("Back")
        back_action.triggered.connect(self.view.back)
        toolbar.addAction(back_action)

        forward_action = QAction("▶", self)
        forward_action.setStatusTip("Forward")
        forward_action.triggered.connect(self.view.forward)
        toolbar.addAction(forward_action)

        reload_action = QAction("⟳", self)
        reload_action.setStatusTip("Reload")
        reload_action.triggered.connect(self.view.reload)
        toolbar.addAction(reload_action)

        home_action = QAction("⌂", self)
        home_action.setStatusTip("Home (example.org)")
        home_action.triggered.connect(self.go_home)
        toolbar.addAction(home_action)

        toolbar.addSeparator()

        self.js_toggle_action = QAction("JS: ON", self)
        self.js_toggle_action.setStatusTip("Toggle JavaScript on/off")
        self.js_toggle_action.setCheckable(True)
        self.js_toggle_action.setChecked(True)
        self.js_toggle_action.triggered.connect(self.toggle_js)
        toolbar.addAction(self.js_toggle_action)

        toolbar.addSeparator()

        # URL bar
        self.url_bar = QLineEdit()
        self.url_bar.setPlaceholderText("Enter URL and press Enter…")
        self.url_bar.returnPressed.connect(self.navigate_from_bar)
        toolbar.addWidget(self.url_bar)

        # Update URL bar and window title on navigation
        self.view.urlChanged.connect(self.update_url_bar)
        self.view.loadFinished.connect(self.update_window_title)

        # Keybinding: Ctrl+L to focus URL bar, Ctrl+J to focus JS input
        self.url_bar.setFocusPolicy(Qt.StrongFocus)
        self.js_input.setFocusPolicy(Qt.StrongFocus)

        shortcut_focus_url = QAction(self)
        shortcut_focus_url.setShortcut(QKeySequence("Ctrl+L"))
        shortcut_focus_url.triggered.connect(self.focus_url_bar)
        self.addAction(shortcut_focus_url)

        shortcut_focus_js = QAction(self)
        shortcut_focus_js.setShortcut(QKeySequence("Ctrl+J"))
        shortcut_focus_js.triggered.connect(self.focus_js_input)
        self.addAction(shortcut_focus_js)

        # Initial message in console
        self.console_append("INFO", "JS console ready. Use console.log() or run code below.", None, None)

        # Load initial URL
        self.load_url(initial_url or self.home_url)

    # --- Helpers ---

    def normalize_url(self, url: str) -> str:
        url = url.strip()
        if not url:
            return self.home_url
        if not (url.startswith("http://") or url.startswith("https://")):
            url = "https://" + url
        return url

    def load_url(self, url: str) -> None:
        normalized = self.normalize_url(url)
        self.view.setUrl(QUrl(normalized))

    # --- JS console handling ---

    def console_append(self, level: str, message: str, line: int, source: str):
        parts = [f"[{level}]"]
        if source:
            parts.append(source)
        if line is not None and line >= 0:
            parts.append(f":{line}")
        prefix = " ".join(parts) if parts else "[JS]"
        text = f"{prefix}  {message}"
        self.console.append(text)
        self.console.ensureCursorVisible()

    def handle_js_console_message(self, level: str, message: str, line: int, source: str):
        self.console_append(level, message, line, source)

    def run_js_from_input(self):
        code = self.js_input.text().strip()
        if not code:
            return

        self.console_append("EVAL", code, None, "input")
        self.page.runJavaScript(code, self.handle_js_eval_result)

    def handle_js_eval_result(self, result):
        self.console_append("RESULT", repr(result), None, "eval")

    # --- Actions / slots ---

    def navigate_from_bar(self) -> None:
        text = self.url_bar.text()
        self.load_url(text)

    def update_url_bar(self, qurl: QUrl) -> None:
        self.url_bar.setText(qurl.toString())

    def update_window_title(self, ok: bool) -> None:
        if ok:
            self.setWindowTitle(f"MiniBrowser JS - {self.view.title()}")
        else:
            self.setWindowTitle("MiniBrowser JS - (load error)")

    def go_home(self) -> None:
        self.load_url(self.home_url)

    def toggle_js(self, checked: bool) -> None:
        self.js_enabled = checked
        self.view.settings().setAttribute(
            QWebEngineSettings.JavascriptEnabled, self.js_enabled
        )
        self.js_toggle_action.setText("JS: ON" if self.js_enabled else "JS: OFF")
        self.console_append(
            "INFO",
            f"JavaScript {'enabled' if self.js_enabled else 'disabled'}; reload the page to apply.",
            None,
            None,
        )

    def focus_url_bar(self):
        self.url_bar.setFocus()
        self.url_bar.selectAll()

    def focus_js_input(self):
        self.js_input.setFocus()
        self.js_input.selectAll()


def main():
    from PyQt5.QtWidgets import QApplication

    start_url = sys.argv[1] if len(sys.argv) > 1 else "https://duckduckgo.com"

    app = QApplication(sys.argv)
    apply_theme(app)
    browser = MiniBrowser(start_url)
    browser.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
