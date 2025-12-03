// Author: William Selby
#!/usr/bin/env python3
"""
editor.py

Multi-tab Qt text editor with line numbers, Python syntax highlighting,
find/replace, etc.

Used as a sub-window inside the WSL desktop, but can also be run standalone:

    python3 editor.py somefile.py
"""

import sys
from pathlib import Path

from PyQt5.QtCore import Qt, QRect, QSize, QSettings, QRegExp
from PyQt5.QtGui import (
    QColor,
    QPainter,
    QTextFormat,
    QFont,
    QTextCursor,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextOption,
    QPalette,
    QTextDocument,
)
from PyQt5.QtWidgets import (
    QApplication,
    QMainWindow,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
    QTabWidget,
    QAction,
    QFileDialog,
    QMessageBox,
    QInputDialog,
    QToolBar,
    QStatusBar,
    QLabel,
    QDialog,
    QDialogButtonBox,
    QLineEdit,
    QCheckBox,
    QHBoxLayout,
    QVBoxLayout,
    QMenu,
)

from theme import apply_theme  # use the shared dark theme


# ---------------------------------------------------------------------------
# Line number gutter
# ---------------------------------------------------------------------------


class LineNumberArea(QWidget):
    def __init__(self, editor: "CodeEditor"):
        super().__init__(editor)
        self.codeEditor = editor

    def sizeHint(self):
        return QSize(self.codeEditor.lineNumberAreaWidth(), 0)

    def paintEvent(self, event):
        self.codeEditor.lineNumberAreaPaintEvent(event)


class CodeEditor(QPlainTextEdit):
    """QPlainTextEdit with line numbers, current-line highlight, auto-indent,
    and block indent/unindent."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self._show_line_numbers = True
        self.indent_width = 4

        self.lineNumberArea = LineNumberArea(self)

        self.blockCountChanged.connect(self.updateLineNumberAreaWidth)
        self.updateRequest.connect(self.updateLineNumberArea)
        self.cursorPositionChanged.connect(self.highlightCurrentLine)

        # Tabs as spaces
        fm = self.fontMetrics()
        self.setTabStopDistance(fm.horizontalAdvance(" ") * self.indent_width)

        self.updateLineNumberAreaWidth(0)
        self.highlightCurrentLine()

        # Default: no word wrap (like most code editors)
        self.setWordWrapMode(QTextOption.NoWrap)

    # ---- Line numbers -----------------------------------------------------

    def lineNumberAreaWidth(self) -> int:
        if not self._show_line_numbers:
            return 0
        digits = len(str(max(1, self.blockCount())))
        fm = self.fontMetrics()
        space = 3 + fm.horizontalAdvance("9") * digits
        return space

    def updateLineNumberAreaWidth(self, _):
        width = self.lineNumberAreaWidth()
        self.setViewportMargins(width, 0, 0, 0)

    def updateLineNumberArea(self, rect, dy):
        if dy:
            self.lineNumberArea.scroll(0, dy)
        else:
            self.lineNumberArea.update(
                0, rect.y(), self.lineNumberArea.width(), rect.height()
            )

        if rect.contains(self.viewport().rect()):
            self.updateLineNumberAreaWidth(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.lineNumberArea.setGeometry(
            QRect(cr.left(), cr.top(), self.lineNumberAreaWidth(), cr.height())
        )

    def lineNumberAreaPaintEvent(self, event):
        if not self._show_line_numbers:
            return

        painter = QPainter(self.lineNumberArea)
        painter.fillRect(event.rect(), self.palette().window())

        block = self.firstVisibleBlock()
        blockNumber = block.blockNumber()
        top = int(
            self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        )
        bottom = top + int(self.blockBoundingRect(block).height())

        fm = self.fontMetrics()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                number = str(blockNumber + 1)
                painter.setPen(self.palette().text().color())
                painter.drawText(
                    0,
                    top,
                    self.lineNumberArea.width() - 4,
                    fm.height(),
                    Qt.AlignRight | Qt.AlignVCenter,
                    number,
                )

            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            blockNumber += 1

    def set_line_numbers_visible(self, visible: bool):
        self._show_line_numbers = bool(visible)
        self.lineNumberArea.setVisible(self._show_line_numbers)
        self.updateLineNumberAreaWidth(0)
        self.lineNumberArea.update()

    # ---- Current line highlight ------------------------------------------

    def highlightCurrentLine(self):
        extraSelections = []

        if not self.isReadOnly():
            selection = QTextEdit.ExtraSelection()
            lineColor = self.palette().alternateBase()
            selection.format.setBackground(lineColor)
            selection.format.setProperty(
                QTextFormat.FullWidthSelection, True
            )
            cursor = self.textCursor()
            cursor.clearSelection()
            selection.cursor = cursor
            extraSelections.append(selection)

        self.setExtraSelections(extraSelections)

    # ---- Word wrap --------------------------------------------------------

    def set_word_wrap(self, enabled: bool):
        if enabled:
            self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        else:
            self.setWordWrapMode(QTextOption.NoWrap)

    # ---- Auto-indent and block indent ------------------------------------

    def keyPressEvent(self, event):
        key = event.key()

        if key in (Qt.Key_Return, Qt.Key_Enter):
            # Auto-indent based on previous line
            cursor = self.textCursor()
            cursor.beginEditBlock()

            block = cursor.block()
            text = block.text()
            indent = []
            for ch in text:
                if ch in (" ", "\t"):
                    indent.append(ch)
                else:
                    break
            indent_str = "".join(indent)

            cursor.insertText("\n" + indent_str)
            cursor.endEditBlock()
            self.setTextCursor(cursor)
            return

        if key == Qt.Key_Tab:
            cursor = self.textCursor()
            if cursor.hasSelection():
                self.indentSelection()
            else:
                self.insertPlainText(" " * self.indent_width)
            return

        if key == Qt.Key_Backtab:  # Shift+Tab
            self.unindentSelection()
            return

        super().keyPressEvent(event)

    def indentSelection(self):
        cursor = self.textCursor()
        if not cursor.hasSelection():
            return

        start = cursor.selectionStart()
        end = cursor.selectionEnd()

        doc = self.document()
        block = doc.findBlock(start)

        cursor.beginEditBlock()
        while block.isValid() and block.position() <= end:
            tc = QTextCursor(block)
            tc.setPosition(block.position())
            tc.insertText(" " * self.indent_width)
            block = block.next()
        cursor.endEditBlock()

    def unindentSelection(self):
        cursor = self.textCursor()
        if not cursor.hasSelection():
            return

        start = cursor.selectionStart()
        end = cursor.selectionEnd()

        doc = self.document()
        block = doc.findBlock(start)

        cursor.beginEditBlock()
        while block.isValid() and block.position() <= end:
            text = block.text()
            remove = 0
            for ch in text[: self.indent_width]:
                if ch == " ":
                    remove += 1
                elif ch == "\t":
                    remove += 1
                else:
                    break
            if remove > 0:
                tc = QTextCursor(block)
                tc.setPosition(block.position())
                tc.setPosition(block.position() + remove, QTextCursor.KeepAnchor)
                tc.removeSelectedText()
            block = block.next()
        cursor.endEditBlock()


# ---------------------------------------------------------------------------
# Simple Python syntax highlighter
# ---------------------------------------------------------------------------


class PythonHighlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)

        self.rules = []

        def make_format(color: str, bold: bool = False, italic: bool = False):
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            if bold:
                fmt.setFontWeight(QFont.Bold)
            if italic:
                fmt.setFontItalic(True)
            return fmt

        # Keywords
        keyword_format = make_format("#569CD6", bold=True)
        keywords = [
            "False",
            "None",
            "True",
            "and",
            "as",
            "assert",
            "async",
            "await",
            "break",
            "class",
            "continue",
            "def",
            "del",
            "elif",
            "else",
            "except",
            "finally",
            "for",
            "from",
            "global",
            "if",
            "import",
            "in",
            "is",
            "lambda",
            "nonlocal",
            "not",
            "or",
            "pass",
            "raise",
            "return",
            "try",
            "while",
            "with",
            "yield",
        ]
        for kw in keywords:
            pattern = QRegExp(r"\b" + kw + r"\b")
            self.rules.append((pattern, keyword_format))

        # Builtins
        builtin_format = make_format("#4EC9B0")
        builtins = [
            "print",
            "len",
            "range",
            "enumerate",
            "int",
            "str",
            "float",
            "dict",
            "list",
            "set",
            "tuple",
            "open",
            "type",
            "isinstance",
            "super",
        ]
        for b in builtins:
            pattern = QRegExp(r"\b" + b + r"\b")
            self.rules.append((pattern, builtin_format))

        # Numbers
        number_format = make_format("#B5CEA8")
        self.rules.append((QRegExp(r"\b[0-9]+(\.[0-9]*)?\b"), number_format))

        # Strings (single-line)
        string_format = make_format("#CE9178")
        self.rules.append(
            (QRegExp(r"'[^'\\]*(\\.[^'\\]*)*'"), string_format)
        )
        self.rules.append(
            (QRegExp(r'"[^"\\]*(\\.[^"\\]*)*"'), string_format)
        )

        # Comments
        comment_format = make_format("#6A9955", italic=True)
        self.rules.append((QRegExp(r"#[^\n]*"), comment_format))

    def highlightBlock(self, text: str):
        for pattern, fmt in self.rules:
            index = pattern.indexIn(text, 0)
            while index >= 0:
                length = pattern.matchedLength()
                if length <= 0:
                    break
                self.setFormat(index, length, fmt)
                index = pattern.indexIn(text, index + length)


# ---------------------------------------------------------------------------
# Find / Replace dialog
# ---------------------------------------------------------------------------


class FindReplaceDialog(QDialog):
    def __init__(self, main_window: "MainWindow"):
        super().__init__(main_window)
        self.main_window = main_window

        self.setWindowTitle("Find / Replace")
        self.setModal(False)

        self.find_edit = QLineEdit()
        self.replace_edit = QLineEdit()

        self.case_cb = QCheckBox("Case sensitive")
        self.word_cb = QCheckBox("Whole words")

        # Layout
        form_layout = QVBoxLayout()

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Find:"))
        row1.addWidget(self.find_edit)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Replace:"))
        row2.addWidget(self.replace_edit)

        row3 = QHBoxLayout()
        row3.addWidget(self.case_cb)
        row3.addWidget(self.word_cb)
        row3.addStretch()

        # Button box
        button_box = QDialogButtonBox()
        self.btn_find_next = button_box.addButton(
            "Find Next", QDialogButtonBox.ActionRole
        )
        self.btn_find_prev = button_box.addButton(
            "Find Previous", QDialogButtonBox.ActionRole
        )
        self.btn_replace = button_box.addButton(
            "Replace", QDialogButtonBox.ActionRole
        )
        self.btn_replace_all = button_box.addButton(
            "Replace All", QDialogButtonBox.ActionRole
        )
        self.btn_close = button_box.addButton(
            QDialogButtonBox.Close
        )

        form_layout.addLayout(row1)
        form_layout.addLayout(row2)
        form_layout.addLayout(row3)
        form_layout.addWidget(button_box)

        self.setLayout(form_layout)

        # Connections
        self.btn_find_next.clicked.connect(self._on_find_next)
        self.btn_find_prev.clicked.connect(self._on_find_prev)
        self.btn_replace.clicked.connect(self._on_replace)
        self.btn_replace_all.clicked.connect(self._on_replace_all)
        self.btn_close.clicked.connect(self.close)

    def _options(self):
        text = self.find_edit.text()
        replace = self.replace_edit.text()
        case = self.case_cb.isChecked()
        whole = self.word_cb.isChecked()
        return text, replace, case, whole

    def _on_find_next(self):
        text, _rep, case, whole = self._options()
        self.main_window.find_next(text, case, whole)

    def _on_find_prev(self):
        text, _rep, case, whole = self._options()
        self.main_window.find_previous(text, case, whole)

    def _on_replace(self):
        text, rep, case, whole = self._options()
        self.main_window.replace_one(text, rep, case, whole)

    def _on_replace_all(self):
        text, rep, case, whole = self._options()
        self.main_window.replace_all(text, rep, case, whole)


# ---------------------------------------------------------------------------
# Main editor window
# ---------------------------------------------------------------------------


class MainWindow(QMainWindow):
    def __init__(self, initial_paths=None, parent=None):
        super().__init__(parent)

        self.setWindowTitle("Qt Text Editor")
        self.resize(1000, 700)
        self.setAcceptDrops(True)

        self.settings = QSettings("wselby", "MegaQtEditor")
        self.untitled_counter = 0
        self.recent_files = self.settings.value("recentFiles", [], type=list)

        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.on_current_tab_changed)
        self.setCentralWidget(self.tabs)

        self._create_actions()
        self._create_menus()
        self._create_toolbar()
        self._create_status_bar()
        self._update_recent_files_menu()

        self.find_dialog = None

        # Open files from CLI or create an empty one
        initial_paths = initial_paths or []
        if initial_paths:
            for p in initial_paths:
                self.open_path(p)
        if self.tabs.count() == 0:
            self.new_file()

    # ---- Actions / Menus / Toolbar ---------------------------------------

    def _create_actions(self):
        # File
        self.new_action = QAction("&New", self)
        self.new_action.setShortcut("Ctrl+N")
        self.new_action.triggered.connect(self.new_file)

        self.open_action = QAction("&Open...", self)
        self.open_action.setShortcut("Ctrl+O")
        self.open_action.triggered.connect(self.open_file_dialog)

        self.save_action = QAction("&Save", self)
        self.save_action.setShortcut("Ctrl+S")
        self.save_action.triggered.connect(self.save_current_file)

        self.save_as_action = QAction("Save &As...", self)
        self.save_as_action.triggered.connect(self.save_current_file_as)

        self.save_all_action = QAction("Save A&ll", self)
        self.save_all_action.triggered.connect(self.save_all_files)

        self.close_tab_action = QAction("&Close Tab", self)
        self.close_tab_action.setShortcut("Ctrl+W")
        self.close_tab_action.triggered.connect(self.close_current_tab)

        self.exit_action = QAction("E&xit", self)
        self.exit_action.setShortcut("Ctrl+Q")
        self.exit_action.triggered.connect(self.close)

        # Edit
        self.undo_action = QAction("&Undo", self)
        self.undo_action.setShortcut("Ctrl+Z")
        self.undo_action.triggered.connect(self._edit_undo)

        self.redo_action = QAction("&Redo", self)
        self.redo_action.setShortcut("Ctrl+Y")
        self.redo_action.triggered.connect(self._edit_redo)

        self.cut_action = QAction("Cu&t", self)
        self.cut_action.setShortcut("Ctrl+X")
        self.cut_action.triggered.connect(self._edit_cut)

        self.copy_action = QAction("&Copy", self)
        self.copy_action.setShortcut("Ctrl+C")
        self.copy_action.triggered.connect(self._edit_copy)

        self.paste_action = QAction("&Paste", self)
        self.paste_action.setShortcut("Ctrl+V")
        self.paste_action.triggered.connect(self._edit_paste)

        self.select_all_action = QAction("Select &All", self)
        self.select_all_action.setShortcut("Ctrl+A")
        self.select_all_action.triggered.connect(self._edit_select_all)

        self.find_action = QAction("&Find / Replace", self)
        self.find_action.setShortcut("Ctrl+F")
        self.find_action.triggered.connect(self.show_find_dialog)

        self.replace_action = QAction("&Replace", self)
        self.replace_action.setShortcut("Ctrl+H")
        self.replace_action.triggered.connect(self.show_find_dialog)

        self.goto_line_action = QAction("&Go To Line...", self)
        self.goto_line_action.setShortcut("Ctrl+L")
        self.goto_line_action.triggered.connect(self.goto_line)

        self.indent_action = QAction("Indent Selection", self)
        self.indent_action.setShortcut("Tab")
        self.indent_action.triggered.connect(self._indent_selection)

        self.unindent_action = QAction("Unindent Selection", self)
        self.unindent_action.setShortcut("Shift+Tab")
        self.unindent_action.triggered.connect(self._unindent_selection)

        # View
        self.line_numbers_action = QAction("Show Line Numbers", self)
        self.line_numbers_action.setCheckable(True)
        self.line_numbers_action.setChecked(True)
        self.line_numbers_action.toggled.connect(self._update_line_numbers_visibility)

        self.wrap_action = QAction("Word Wrap", self)
        self.wrap_action.setCheckable(True)
        self.wrap_action.setChecked(False)
        self.wrap_action.toggled.connect(self._update_wrap_mode)

        self.dark_theme_action = QAction("Dark Theme", self)
        self.dark_theme_action.setCheckable(True)
        self.dark_theme_action.setChecked(False)
        self.dark_theme_action.toggled.connect(self.apply_dark_theme)

        # Help
        self.about_action = QAction("&About", self)
        self.about_action.triggered.connect(self.show_about)

    def _create_menus(self):
        # File menu
        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction(self.new_action)
        file_menu.addAction(self.open_action)

        self.recent_menu = QMenu("Open Recent", self)
        file_menu.addMenu(self.recent_menu)

        file_menu.addSeparator()
        file_menu.addAction(self.save_action)
        file_menu.addAction(self.save_as_action)
        file_menu.addAction(self.save_all_action)
        file_menu.addSeparator()
        file_menu.addAction(self.close_tab_action)
        file_menu.addSeparator()
        file_menu.addAction(self.exit_action)

        # Edit menu
        edit_menu = self.menuBar().addMenu("&Edit")
        edit_menu.addAction(self.undo_action)
        edit_menu.addAction(self.redo_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.cut_action)
        edit_menu.addAction(self.copy_action)
        edit_menu.addAction(self.paste_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.select_all_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.find_action)
        edit_menu.addAction(self.replace_action)
        edit_menu.addAction(self.goto_line_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.indent_action)
        edit_menu.addAction(self.unindent_action)

        # View menu
        view_menu = self.menuBar().addMenu("&View")
        view_menu.addAction(self.line_numbers_action)
        view_menu.addAction(self.wrap_action)
        view_menu.addAction(self.dark_theme_action)

        # Help menu
        help_menu = self.menuBar().addMenu("&Help")
        help_menu.addAction(self.about_action)

    def _create_toolbar(self):
        toolbar = QToolBar("Main")
        self.addToolBar(toolbar)
        toolbar.setMovable(False)
        toolbar.addAction(self.new_action)
        toolbar.addAction(self.open_action)
        toolbar.addAction(self.save_action)
        toolbar.addSeparator()
        toolbar.addAction(self.undo_action)
        toolbar.addAction(self.redo_action)
        toolbar.addSeparator()
        toolbar.addAction(self.find_action)

    def _create_status_bar(self):
        status = QStatusBar()
        self.setStatusBar(status)

        self.pos_label = QLabel("Ln 1, Col 1")
        status.addPermanentWidget(self.pos_label)

    # ---- Helpers: editors / tabs -----------------------------------------

    def current_editor(self) -> CodeEditor | None:
        widget = self.tabs.currentWidget()
        if isinstance(widget, CodeEditor):
            return widget
        return None

    def _iter_editors(self):
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, CodeEditor):
                yield w

    def _file_display_name(self, editor: CodeEditor) -> str:
        path = getattr(editor, "file_path", None)
        if isinstance(path, Path):
            return path.name
        name = getattr(editor, "untitled_name", None)
        if not name:
            self.untitled_counter += 1
            name = f"Untitled-{self.untitled_counter}"
            editor.untitled_name = name
        return name

    def _update_tab_title(self, editor: CodeEditor):
        index = self.tabs.indexOf(editor)
        if index == -1:
            return
        name = self._file_display_name(editor)
        if editor.document().isModified():
            name = "*" + name
        self.tabs.setTabText(index, name)
        if editor is self.current_editor():
            self._update_window_title()

    def _update_window_title(self):
        editor = self.current_editor()
        if editor is None:
            self.setWindowTitle("Qt Text Editor")
            return
        name = self._file_display_name(editor)
        mark = "*" if editor.document().isModified() else ""
        self.setWindowTitle(f"{mark}{name} - Qt Text Editor")

    def _create_editor(self, path: Path | None = None, text: str = "") -> CodeEditor:
        editor = CodeEditor(self)
        editor.file_path = path if isinstance(path, Path) else None
        editor.setPlainText(text)

        suffix = path.suffix.lower() if isinstance(path, Path) else ""
        if suffix == ".py":
            editor.syntax = PythonHighlighter(editor.document())
        else:
            editor.syntax = None

        editor.set_word_wrap(self.wrap_action.isChecked())
        editor.set_line_numbers_visible(self.line_numbers_action.isChecked())

        editor.cursorPositionChanged.connect(self.update_status_bar)
        editor.document().modificationChanged.connect(
            lambda _m, ed=editor: self._update_tab_title(ed)
        )
        return editor

    def new_file(self):
        editor = self._create_editor(None, "")
        idx = self.tabs.addTab(editor, self._file_display_name(editor))
        self.tabs.setCurrentIndex(idx)
        self._update_tab_title(editor)
        self.update_status_bar()

    def open_path(self, path_str):
        try:
            path = Path(path_str).expanduser().resolve()
        except Exception:
            return

        for ed in self._iter_editors():
            if getattr(ed, "file_path", None) == path:
                self.tabs.setCurrentWidget(ed)
                return

        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not open file:\n{e}")
            return

        editor = self._create_editor(path, text)
        idx = self.tabs.addTab(editor, self._file_display_name(editor))
        self.tabs.setCurrentIndex(idx)
        editor.document().setModified(False)
        self._update_tab_title(editor)
        self._add_to_recent_files(str(path))
        self.update_status_bar()

    def open_file_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open File", "", "All Files (*)"
        )
        if path:
            self.open_path(path)

    def save_editor(self, editor: CodeEditor) -> bool:
        path = getattr(editor, "file_path", None)
        if path is None:
            return self.save_editor_as(editor)

        try:
            path.write_text(editor.toPlainText(), encoding="utf-8")
            editor.document().setModified(False)
            self._add_to_recent_files(str(path))
            self._update_tab_title(editor)
            return True
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not save file:\n{e}")
            return False

    def save_editor_as(self, editor: CodeEditor) -> bool:
        initial = str(getattr(editor, "file_path", "") or "")
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Save File As", initial, "All Files (*)"
        )
        if not path_str:
            return False
        path = Path(path_str)
        try:
            path.write_text(editor.toPlainText(), encoding="utf-8")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not save file:\n{e}")
            return False

        editor.file_path = path
        if path.suffix.lower() == ".py" and not isinstance(
            getattr(editor, "syntax", None), PythonHighlighter
        ):
            editor.syntax = PythonHighlighter(editor.document())

        editor.document().setModified(False)
        self._add_to_recent_files(str(path))
        self._update_tab_title(editor)
        return True

    def save_current_file(self):
        editor = self.current_editor()
        if editor:
            self.save_editor(editor)

    def save_current_file_as(self):
        editor = self.current_editor()
        if editor:
            self.save_editor_as(editor)

    def save_all_files(self):
        for editor in self._iter_editors():
            self.save_editor(editor)

    def close_tab(self, index: int):
        widget = self.tabs.widget(index)
        if isinstance(widget, CodeEditor):
            if not self._maybe_save(widget):
                return
        self.tabs.removeTab(index)
        widget.deleteLater()
        if self.tabs.count() == 0:
            self.new_file()

    def close_current_tab(self):
        idx = self.tabs.currentIndex()
        if idx >= 0:
            self.close_tab(idx)

    def _maybe_save(self, editor: CodeEditor) -> bool:
        if not editor.document().isModified():
            return True

        name = self._file_display_name(editor)
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Warning)
        msg.setWindowTitle("Unsaved Changes")
        msg.setText(f"Save changes to {name}?")
        msg.setStandardButtons(
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel
        )
        msg.setDefaultButton(QMessageBox.Save)
        ret = msg.exec_()
        if ret == QMessageBox.Save:
            return self.save_editor(editor)
        if ret == QMessageBox.Cancel:
            return False
        return True

    # ---- Recent files ----------------------------------------------------

    def _add_to_recent_files(self, path: str, max_items: int = 10):
        if path in self.recent_files:
            self.recent_files.remove(path)
        self.recent_files.insert(0, path)
        self.recent_files = self.recent_files[:max_items]
        self._update_recent_files_menu()

    def _update_recent_files_menu(self):
        self.recent_menu.clear()
        if not self.recent_files:
            act = self.recent_menu.addAction("(No Recent Files)")
            act.setEnabled(False)
            return

        for path in self.recent_files:
            act = self.recent_menu.addAction(path)
            act.setData(path)
            act.triggered.connect(self._open_recent_file)

    def _open_recent_file(self):
        act = self.sender()
        if not isinstance(act, QAction):
            return
        path = act.data()
        if path:
            self.open_path(path)

    # ---- Edit operations -------------------------------------------------

    def _edit_undo(self):
        editor = self.current_editor()
        if editor:
            editor.undo()

    def _edit_redo(self):
        editor = self.current_editor()
        if editor:
            editor.redo()

    def _edit_cut(self):
        editor = self.current_editor()
        if editor:
            editor.cut()

    def _edit_copy(self):
        editor = self.current_editor()
        if editor:
            editor.copy()

    def _edit_paste(self):
        editor = self.current_editor()
        if editor:
            editor.paste()

    def _edit_select_all(self):
        editor = self.current_editor()
        if editor:
            editor.selectAll()

    def _indent_selection(self):
        editor = self.current_editor()
        if editor:
            editor.indentSelection()

    def _unindent_selection(self):
        editor = self.current_editor()
        if editor:
            editor.unindentSelection()

    # ---- Find / replace / goto ------------------------------------------

    def show_find_dialog(self):
        if self.find_dialog is None:
            self.find_dialog = FindReplaceDialog(self)
        self.find_dialog.show()
        self.find_dialog.raise_()
        self.find_dialog.activateWindow()

    def _build_find_flags(self, case: bool, whole: bool, backward: bool = False):
        flags = QTextDocument.FindFlags()
        if case:
            flags |= QTextDocument.FindCaseSensitively
        if whole:
            flags |= QTextDocument.FindWholeWords
        if backward:
            flags |= QTextDocument.FindBackward
        return flags

    def find_next(self, text: str, case: bool, whole: bool):
        if not text:
            return
        editor = self.current_editor()
        if not editor:
            return

        flags = self._build_find_flags(case, whole, backward=False)
        found = editor.find(text, flags)
        if not found:
            cursor = editor.textCursor()
            cursor.movePosition(QTextCursor.Start)
            editor.setTextCursor(cursor)
            editor.find(text, flags)

    def find_previous(self, text: str, case: bool, whole: bool):
        if not text:
            return
        editor = self.current_editor()
        if not editor:
            return

        flags = self._build_find_flags(case, whole, backward=True)
        found = editor.find(text, flags)
        if not found:
            cursor = editor.textCursor()
            cursor.movePosition(QTextCursor.End)
            editor.setTextCursor(cursor)
            editor.find(text, flags)

    def replace_one(self, text: str, replacement: str, case: bool, whole: bool):
        editor = self.current_editor()
        if not editor or not text:
            return

        cursor = editor.textCursor()
        selected = cursor.selectedText()
        if selected:
            cmp_selected = selected
            cmp_text = text
            if not case:
                cmp_selected = selected.lower()
                cmp_text = text.lower()
            if cmp_selected == cmp_text:
                cursor.insertText(replacement)
                editor.setTextCursor(cursor)

        self.find_next(text, case, whole)

    def replace_all(self, text: str, replacement: str, case: bool, whole: bool):
        editor = self.current_editor()
        if not editor or not text:
            return

        doc = editor.document()
        cursor = QTextCursor(doc)
        cursor.beginEditBlock()

        editor.setTextCursor(cursor)
        flags = self._build_find_flags(case, whole, backward=False)

        count = 0
        while editor.find(text, flags):
            cur = editor.textCursor()
            cur.insertText(replacement)
            count += 1

        cursor.endEditBlock()
        self.statusBar().showMessage(f"Replaced {count} occurrence(s)", 4000)

    def goto_line(self):
        editor = self.current_editor()
        if not editor:
            return
        max_line = editor.blockCount()
        line, ok = QInputDialog.getInt(
            self,
            "Go To Line",
            f"Line number (1 - {max_line}):",
            1,
            1,
            max_line,
        )
        if not ok:
            return

        cursor = editor.textCursor()
        cursor.movePosition(QTextCursor.Start)
        for _ in range(line - 1):
            if not cursor.movePosition(QTextCursor.Down):
                break
        editor.setTextCursor(cursor)
        self.update_status_bar()

    # ---- View options ----------------------------------------------------

    def _update_line_numbers_visibility(self, checked: bool):
        for editor in self._iter_editors():
            editor.set_line_numbers_visible(checked)

    def _update_wrap_mode(self, checked: bool):
        for editor in self._iter_editors():
            editor.set_word_wrap(checked)

    def apply_dark_theme(self, enabled: bool):
        app = QApplication.instance()
        if not app:
            return

        if enabled:
            palette = QPalette()
            palette.setColor(QPalette.Window, QColor("#1e1e1e"))
            palette.setColor(QPalette.WindowText, QColor("#dddddd"))
            palette.setColor(QPalette.Base, QColor("#1e1e1e"))
            palette.setColor(QPalette.AlternateBase, QColor("#252526"))
            palette.setColor(QPalette.Text, QColor("#dddddd"))
            palette.setColor(QPalette.Button, QColor("#333333"))
            palette.setColor(QPalette.ButtonText, QColor("#dddddd"))
            palette.setColor(QPalette.Highlight, QColor("#264F78"))
            palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
            app.setPalette(palette)
        else:
            app.setPalette(app.style().standardPalette())

        for editor in self._iter_editors():
            editor.highlightCurrentLine()

    # ---- Status bar / tab change ----------------------------------------

    def update_status_bar(self):
        editor = self.current_editor()
        if not editor:
            self.pos_label.setText("")
            return
        cursor = editor.textCursor()
        line = cursor.blockNumber() + 1
        col = cursor.positionInBlock() + 1
        self.pos_label.setText(f"Ln {line}, Col {col}")

    def on_current_tab_changed(self, _index: int):
        self.update_status_bar()
        self._update_window_title()

    # ---- Drag and drop ---------------------------------------------------

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            if url.isLocalFile():
                self.open_path(url.toLocalFile())
        event.acceptProposedAction()

    # ---- Help ------------------------------------------------------------

    def show_about(self):
        QMessageBox.information(
            self,
            "About",
            "Qt Text Editor\n\n"
            "Multi-tab editor with line numbers, Python syntax highlighting,\n"
            "find/replace, word wrap, dark theme, and more.\n\n"
            "Written in Python + PyQt5.",
        )

    # ---- Close / settings persistence ------------------------------------

    def closeEvent(self, event):
        for editor in list(self._iter_editors()):
            if not self._maybe_save(editor):
                event.ignore()
                return

        self.settings.setValue("recentFiles", self.recent_files)
        event.accept()


# ---------------------------------------------------------------------------
# main() for standalone usage
# ---------------------------------------------------------------------------


def main():
    app = QApplication(sys.argv)
    apply_theme(app)  # use the same global dark theme

    paths = [Path(p) for p in sys.argv[1:]]
    window = MainWindow(paths)
    window.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
