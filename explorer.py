// Author: William Selby
#!/usr/bin/env python3
"""
explorer.py

PyQt5 FileExplorer window used as a sub-window inside the desktop.
Can also be run standalone:

    python3 explorer.py
"""

import os
import sys
import shutil
import subprocess
import mimetypes
from datetime import datetime

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QMainWindow,
    QFileSystemModel,
    QTreeView,
    QSplitter,
    QToolBar,
    QAction,
    QStatusBar,
    QMessageBox,
    QInputDialog,
    QPlainTextEdit,
    QMenu,
    QTabWidget,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QLabel,
    QWidget,
    QVBoxLayout,
)

from theme import apply_theme


class FileExplorer(QMainWindow):
    def __init__(self, start_path=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("WSL File Explorer")
        self.resize(1200, 700)

        # Track current file and type
        self.current_file_path = None
        self.current_is_text = False

        if not start_path:
            start_path = os.path.expanduser("~")
        self.start_path = os.path.abspath(start_path)

        # Clipboard state for copy/cut/paste
        self.clipboard_path = None
        self.clipboard_mode = None  # "copy" or "cut"

        # Shared filesystem model - root at '/'
        self.model = QFileSystemModel()
        self.model.setReadOnly(False)
        self.model.setRootPath("/")

        # ----- Left side: favorites + directory tree -----
        self.favorites_list = QListWidget()
        self.favorites_list.setMaximumHeight(200)
        self.favorites_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.favorites_list.customContextMenuRequested.connect(
            self.on_favorites_context_menu
        )
        self.favorites_list.itemClicked.connect(self.on_favorite_clicked)
        self._init_default_favorites()

        self.dir_view = QTreeView()
        self.dir_view.setModel(self.model)
        self.dir_view.setRootIndex(self.model.index("/"))
        self.dir_view.setHeaderHidden(False)
        self.dir_view.setSelectionMode(QTreeView.SingleSelection)
        self.dir_view.setDragDropMode(QTreeView.NoDragDrop)
        self.dir_view.setAlternatingRowColors(True)

        # Only show "Name" column in directory tree
        for col in range(1, self.model.columnCount()):
            self.dir_view.hideColumn(col)

        left_splitter = QSplitter(Qt.Vertical)
        left_splitter.addWidget(self.favorites_list)
        left_splitter.addWidget(self.dir_view)
        left_splitter.setStretchFactor(0, 0)
        left_splitter.setStretchFactor(1, 1)

        # ----- Right side: file view + tabs (preview/editor/hex/image) -----
        self.file_view = QTreeView()
        self.file_view.setModel(self.model)
        start_index = self.model.index(self.start_path)
        if start_index.isValid():
            self.file_view.setRootIndex(start_index)
            self.dir_view.setCurrentIndex(start_index)
        self.file_view.setSortingEnabled(True)
        self.file_view.sortByColumn(0, Qt.AscendingOrder)
        self.file_view.setSelectionMode(QTreeView.SingleSelection)
        self.file_view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.file_view.setAlternatingRowColors(True)

        # Text preview (read-only)
        self.preview_text = QPlainTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setPlaceholderText("Preview: select a file or folder...")

        # Editor (editable)
        self.editor_text = QPlainTextEdit()
        self.editor_text.setPlaceholderText("Editor: open a text file to edit...")
        self.editor_text.setTabStopDistance(
            4 * self.editor_text.fontMetrics().width(" ")
        )

        # Hex viewer
        self.hex_text = QPlainTextEdit()
        self.hex_text.setReadOnly(True)
        self.hex_text.setPlaceholderText("Hex view: select a file...")

        # Image viewer
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setText("Image preview: select an image file...")
        self.image_label.setMinimumHeight(150)

        self.image_scroll = QScrollArea()
        self.image_scroll.setWidgetResizable(True)
        self.image_scroll.setWidget(self.image_label)

        self.tabs = QTabWidget()
        self.tabs.addTab(self.preview_text, "Preview")
        self.tabs.addTab(self.editor_text, "Editor")
        self.tabs.addTab(self.hex_text, "Hex")
        self.tabs.addTab(self.image_scroll, "Image")

        right_splitter = QSplitter(Qt.Vertical)
        right_splitter.addWidget(self.file_view)
        right_splitter.addWidget(self.tabs)
        right_splitter.setStretchFactor(0, 3)
        right_splitter.setStretchFactor(1, 2)

        # ----- Main splitter -----
        main_splitter = QSplitter()
        main_splitter.addWidget(left_splitter)
        main_splitter.addWidget(right_splitter)
        main_splitter.setStretchFactor(0, 1)
        main_splitter.setStretchFactor(1, 3)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(main_splitter)
        self.setCentralWidget(central)

        # Connect signals
        self.dir_view.selectionModel().currentChanged.connect(
            self.on_dir_selection_changed
        )
        self.file_view.doubleClicked.connect(self.on_file_double_clicked)
        self.file_view.selectionModel().currentChanged.connect(
            self.on_file_selection_changed
        )
        self.file_view.customContextMenuRequested.connect(
            self.on_file_context_menu
        )

        self._create_actions()
        self._create_toolbar()
        self._create_statusbar()
        self.update_status(self.start_path)

    # ---------- Favorites ----------

    def _init_default_favorites(self):
        home = os.path.expanduser("~")
        self._add_favorite_item("Home", home)
        # Common WSL paths if they exist
        for label, path in [
            ("Root", "/"),
            ("C:", "/mnt/c"),
            ("D:", "/mnt/d"),
        ]:
            if os.path.isdir(path):
                self._add_favorite_item(label, path)

    def _add_favorite_item(self, label, path):
        item = QListWidgetItem(f"{label} — {path}")
        item.setData(Qt.UserRole, path)
        self.favorites_list.addItem(item)

    def add_favorite_current_dir(self):
        path = self.current_dir_path()
        label_default = os.path.basename(path) or path
        label, ok = QInputDialog.getText(
            self, "Add Favorite", "Favorite name:", text=label_default
        )
        if not ok or not label.strip():
            return
        self._add_favorite_item(label.strip(), path)

    def remove_selected_favorite(self):
        row = self.favorites_list.currentRow()
        if row >= 0:
            self.favorites_list.takeItem(row)

    def on_favorite_clicked(self, item):
        path = item.data(Qt.UserRole)
        if not path or not os.path.isdir(path):
            QMessageBox.warning(self, "Favorite", f"Path does not exist:\n{path}")
            return
        idx = self.model.index(path)
        if idx.isValid():
            self.dir_view.setCurrentIndex(idx)
            self.dir_view.scrollTo(idx)
            self.file_view.setRootIndex(idx)
            self.update_status(path)
            self.update_preview(None)

    def on_favorites_context_menu(self, pos):
        menu = QMenu(self)
        act_add = QAction("Add current directory", self)
        act_add.triggered.connect(self.add_favorite_current_dir)
        menu.addAction(act_add)

        if self.favorites_list.itemAt(pos) is not None:
            act_remove = QAction("Remove selected", self)
            act_remove.triggered.connect(self.remove_selected_favorite)
            menu.addAction(act_remove)

        global_pos = self.favorites_list.viewport().mapToGlobal(pos)
        menu.exec_(global_pos)

    # ---------- Actions & UI ----------

    def _create_actions(self):
        # Navigation
        self.act_home = QAction("Home", self)
        self.act_home.triggered.connect(self.go_home)
        self.act_home.setShortcut(QKeySequence("Ctrl+H"))

        self.act_up = QAction("Up", self)
        self.act_up.triggered.connect(self.go_up)
        self.act_up.setShortcut(QKeySequence("Alt+Up"))

        self.act_refresh = QAction("Refresh", self)
        self.act_refresh.triggered.connect(self.refresh)
        self.act_refresh.setShortcut(QKeySequence("F5"))

        # File operations
        self.act_new_folder = QAction("New Folder", self)
        self.act_new_folder.triggered.connect(self.new_folder)
        self.act_new_folder.setShortcut(QKeySequence("Ctrl+Shift+N"))

        self.act_delete = QAction("Delete", self)
        self.act_delete.triggered.connect(self.delete_selected)
        self.act_delete.setShortcut(QKeySequence.Delete)

        self.act_rename = QAction("Rename", self)
        self.act_rename.triggered.connect(self.rename_selected)
        self.act_rename.setShortcut(QKeySequence(Qt.Key_F2))

        self.act_copy = QAction("Copy", self)
        self.act_copy.triggered.connect(self.copy_selected)
        self.act_copy.setShortcut(QKeySequence.Copy)

        self.act_cut = QAction("Cut", self)
        self.act_cut.triggered.connect(lambda: self.copy_selected(mode="cut"))
        self.act_cut.setShortcut(QKeySequence.Cut)

        self.act_paste = QAction("Paste", self)
        self.act_paste.triggered.connect(self.paste_clipboard)
        self.act_paste.setShortcut(QKeySequence.Paste)

        self.act_open = QAction("Open", self)
        self.act_open.triggered.connect(self.open_selected)

        # Editor actions
        self.act_open_editor = QAction("Open in Editor", self)
        self.act_open_editor.triggered.connect(self.open_in_editor)
        self.act_open_editor.setShortcut(QKeySequence("Ctrl+E"))

        self.act_save = QAction("Save", self)
        self.act_save.triggered.connect(self.save_current_file)
        self.act_save.setShortcut(QKeySequence.Save)

        # Favorites actions
        self.act_add_favorite = QAction("Add Favorite", self)
        self.act_add_favorite.triggered.connect(self.add_favorite_current_dir)

        self.act_remove_favorite = QAction("Remove Favorite", self)
        self.act_remove_favorite.triggered.connect(self.remove_selected_favorite)

        # Add actions to main window so shortcuts work
        for act in [
            self.act_home,
            self.act_up,
            self.act_refresh,
            self.act_new_folder,
            self.act_delete,
            self.act_rename,
            self.act_copy,
            self.act_cut,
            self.act_paste,
            self.act_open_editor,
            self.act_save,
        ]:
            self.addAction(act)

    def _create_toolbar(self):
        toolbar = QToolBar("Main")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        toolbar.addAction(self.act_home)
        toolbar.addAction(self.act_up)
        toolbar.addAction(self.act_refresh)
        toolbar.addSeparator()
        toolbar.addAction(self.act_new_folder)
        toolbar.addAction(self.act_rename)
        toolbar.addAction(self.act_delete)
        toolbar.addSeparator()
        toolbar.addAction(self.act_copy)
        toolbar.addAction(self.act_cut)
        toolbar.addAction(self.act_paste)
        toolbar.addSeparator()
        toolbar.addAction(self.act_open_editor)
        toolbar.addAction(self.act_save)
        toolbar.addSeparator()
        toolbar.addAction(self.act_add_favorite)
        toolbar.addAction(self.act_remove_favorite)

    def _create_statusbar(self):
        self.status = QStatusBar()
        self.setStatusBar(self.status)

    def update_status(self, path: str):
        self.status.showMessage(path)

    def current_dir_path(self) -> str:
        idx = self.file_view.rootIndex()
        if not idx.isValid():
            return self.start_path
        return self.model.filePath(idx)

    # ---------- Navigation actions ----------

    def go_home(self):
        home = os.path.expanduser("~")
        idx = self.model.index(home)
        if idx.isValid():
            self.dir_view.setCurrentIndex(idx)
            self.dir_view.scrollTo(idx)
            self.file_view.setRootIndex(idx)
            self.update_status(home)
            self.update_preview(None)

    def go_up(self):
        current = self.current_dir_path()
        parent = os.path.dirname(current)
        if not parent or parent == current:
            return
        idx = self.model.index(parent)
        if idx.isValid():
            self.dir_view.setCurrentIndex(idx)
            self.dir_view.scrollTo(idx)
            self.file_view.setRootIndex(idx)
            self.update_status(parent)
            self.update_preview(None)

    def refresh(self):
        current = self.current_dir_path()
        idx = self.model.index(current)
        if idx.isValid():
            self.file_view.setRootIndex(idx)
            self.update_status(current)
        self.update_preview_from_current_selection()

    # ---------- File operations ----------

    def new_folder(self):
        base = self.current_dir_path()
        name, ok = QInputDialog.getText(self, "New Folder", "Folder name:")
        if not ok or not name.strip():
            return

        name = name.strip()
        path = os.path.join(base, name)

        try:
            os.makedirs(path, exist_ok=False)
        except FileExistsError:
            QMessageBox.warning(self, "Error", f"'{path}' already exists.")
        except PermissionError:
            QMessageBox.critical(self, "Error", f"Permission denied creating:\n{path}")
        except OSError as e:
            QMessageBox.critical(self, "Error", f"Could not create folder:\n{e}")
        else:
            idx = self.model.index(path)
            if idx.isValid():
                self.dir_view.setCurrentIndex(idx)
                self.dir_view.scrollTo(idx)
                self.file_view.setRootIndex(idx)
                self.update_status(path)
                self.update_preview(None)

    def delete_selected(self):
        idx = self.file_view.currentIndex()
        if not idx.isValid():
            QMessageBox.information(self, "Delete", "No item selected.")
            return

        path = self.model.filePath(idx)
        if not path:
            return

        if os.path.isdir(path):
            msg = f"Delete folder and ALL its contents?\n\n{path}"
        else:
            msg = f"Delete file?\n\n{path}"

        reply = QMessageBox.question(
            self,
            "Confirm delete",
            msg,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        try:
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
        except PermissionError:
            QMessageBox.critical(self, "Error", f"Permission denied deleting:\n{path}")
        except OSError as e:
            QMessageBox.critical(self, "Error", f"Could not delete:\n{e}")
        else:
            parent = os.path.dirname(path)
            idx_parent = self.model.index(parent)
            if idx_parent.isValid():
                self.file_view.setRootIndex(idx_parent)
                self.dir_view.setCurrentIndex(idx_parent)
                self.update_status(parent)
            self.update_preview(None)

    def rename_selected(self):
        idx = self.file_view.currentIndex()
        if not idx.isValid():
            QMessageBox.information(self, "Rename", "No item selected.")
            return

        path = self.model.filePath(idx)
        if not path:
            return

        base_dir = os.path.dirname(path)
        old_name = os.path.basename(path)

        new_name, ok = QInputDialog.getText(
            self, "Rename", "New name:", text=old_name
        )
        if not ok or not new_name.strip():
            return

        new_name = new_name.strip()
        new_path = os.path.join(base_dir, new_name)

        if new_path == path:
            return

        if os.path.exists(new_path):
            QMessageBox.warning(self, "Error", f"Target already exists:\n{new_path}")
            return

        try:
            os.rename(path, new_path)
        except PermissionError:
            QMessageBox.critical(self, "Error", f"Permission denied renaming:\n{path}")
        except OSError as e:
            QMessageBox.critical(self, "Error", f"Could not rename:\n{e}")
        else:
            idx_new = self.model.index(new_path)
            if idx_new.isValid():
                self.file_view.setCurrentIndex(idx_new)
                self.dir_view.setCurrentIndex(
                    self.model.index(base_dir)
                )
                self.update_status(new_path)
            self.update_preview_from_current_selection()

    def copy_selected(self, mode="copy"):
        idx = self.file_view.currentIndex()
        if not idx.isValid():
            QMessageBox.information(self, "Copy/Cut", "No item selected.")
            return

        path = self.model.filePath(idx)
        if not path:
            return

        self.clipboard_path = path
        self.clipboard_mode = mode
        self.update_status(f"{mode.title()} ready: {path}")

    def paste_clipboard(self):
        if not self.clipboard_path or not self.clipboard_mode:
            QMessageBox.information(self, "Paste", "Clipboard is empty.")
            return

        src = self.clipboard_path
        mode = self.clipboard_mode

        if not os.path.exists(src):
            QMessageBox.warning(
                self, "Paste", "Source no longer exists on disk."
            )
            self.clipboard_path = None
            self.clipboard_mode = None
            return

        dest_dir = self.current_dir_path()
        if not os.path.isdir(dest_dir):
            QMessageBox.warning(
                self, "Paste", f"Destination is not a directory:\n{dest_dir}"
            )
            return

        base_name = os.path.basename(src)
        dest_path = os.path.join(dest_dir, base_name)

        if os.path.exists(dest_path):
            reply = QMessageBox.question(
                self,
                "Overwrite?",
                f"Destination exists:\n{dest_path}\n\nOverwrite?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return

        try:
            if mode == "cut":
                shutil.move(src, dest_path)
            else:
                if os.path.isdir(src):
                    if os.path.exists(dest_path):
                        shutil.rmtree(dest_path)
                    shutil.copytree(src, dest_path)
                else:
                    shutil.copy2(src, dest_path)
        except PermissionError:
            QMessageBox.critical(
                self, "Error", f"Permission denied during paste:\n{dest_path}"
            )
            return
        except OSError as e:
            QMessageBox.critical(self, "Error", f"Could not paste:\n{e}")
            return

        if mode == "cut":
            self.clipboard_path = None
            self.clipboard_mode = None

        idx_new = self.model.index(dest_path)
        if idx_new.isValid():
            self.file_view.setCurrentIndex(idx_new)
            self.update_status(dest_path)
        self.update_preview_from_current_selection()

    def open_selected(self):
        idx = self.file_view.currentIndex()
        if not idx.isValid():
            return
        self.on_file_double_clicked(idx)

    # ---------- Editor / Save ----------

    def open_in_editor(self):
        if self.current_file_path and self.current_is_text:
            self.tabs.setCurrentWidget(self.editor_text)
        else:
            QMessageBox.information(
                self,
                "Editor",
                "Current selection is not a text file.",
            )

    def save_current_file(self):
        if not self.current_file_path or not self.current_is_text:
            QMessageBox.information(
                self,
                "Save",
                "No text file selected to save.",
            )
            return
        try:
            with open(self.current_file_path, "w", encoding="utf-8", errors="replace") as f:
                f.write(self.editor_text.toPlainText())
        except Exception as e:
            QMessageBox.critical(self, "Save error", f"Could not save file:\n{e}")
        else:
            self.update_status(f"Saved: {self.current_file_path}")
            idx = self.file_view.currentIndex()
            if idx.isValid():
                self.update_preview(idx)

    # ---------- Signal handlers ----------

    def on_dir_selection_changed(self, current, previous):
        path = self.model.filePath(current)
        if os.path.isdir(path):
            idx = self.model.index(path)
            self.file_view.setRootIndex(idx)
            self.update_status(path)
            self.update_preview(None)

    def on_file_double_clicked(self, index):
        path = self.model.filePath(index)
        if not path:
            return

        if os.path.isdir(path):
            self.file_view.setRootIndex(index)
            self.dir_view.setCurrentIndex(index)
            self.update_status(path)
            self.update_preview(None)
            return

        if not os.path.exists(path):
            return

        opener = None
        for candidate in ("wslview", "xdg-open"):
            if shutil.which(candidate):
                opener = candidate
                break

        if opener is None:
            QMessageBox.information(
                self,
                "Open file",
                f"Could not find 'wslview' or 'xdg-open' to open:\n{path}",
            )
            return

        try:
            subprocess.Popen([opener, path])
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to open file:\n{e}")

    def on_file_selection_changed(self, current, previous):
        self.update_preview(current)

    def on_file_context_menu(self, pos):
        index = self.file_view.indexAt(pos)
        menu = QMenu(self)

        if index.isValid():
            menu.addAction(self.act_open)
            menu.addAction(self.act_open_editor)
            menu.addSeparator()
            menu.addAction(self.act_new_folder)
            menu.addAction(self.act_rename)
            menu.addAction(self.act_delete)
            menu.addSeparator()
            menu.addAction(self.act_copy)
            menu.addAction(self.act_cut)
            menu.addAction(self.act_paste)
        else:
            menu.addAction(self.act_new_folder)
            menu.addAction(self.act_paste)

        global_pos = self.file_view.viewport().mapToGlobal(pos)
        menu.exec_(global_pos)

    # ---------- Preview / Hex / Image ----------

    def update_preview_from_current_selection(self):
        idx = self.file_view.currentIndex()
        if idx.isValid():
            self.update_preview(idx)
        else:
            self.update_preview(None)

    def update_preview(self, current_index):
        self.current_file_path = None
        self.current_is_text = False

        if current_index is None or not current_index.isValid():
            self.preview_text.setPlainText("Preview: (no selection)")
            self.editor_text.setPlainText("")
            self.hex_text.setPlainText("")
            self.image_label.setText("Image preview: select an image file...")
            self.image_label.setPixmap(QPixmap())
            return

        path = self.model.filePath(current_index)
        if not path:
            self.preview_text.setPlainText("Preview: (no selection)")
            self.editor_text.setPlainText("")
            self.hex_text.setPlainText("")
            self.image_label.setText("Image preview: select an image file...")
            self.image_label.setPixmap(QPixmap())
            return

        if os.path.isdir(path):
            try:
                entries = os.listdir(path)
                count = len(entries)
            except Exception:
                count = "unknown"
            self.preview_text.setPlainText(
                f"[Directory]\n{path}\n\nItems: {count}"
            )
            self.editor_text.setPlainText("")
            self.hex_text.setPlainText("")
            self.image_label.setText("Image preview: select an image file...")
            self.image_label.setPixmap(QPixmap())
            return

        self.current_file_path = path

        try:
            size = os.path.getsize(path)
            mtime = datetime.fromtimestamp(os.path.getmtime(path))
        except OSError:
            size = None
            mtime = None

        mime, _ = mimetypes.guess_type(path)
        header_lines = [
            f"Path: {path}",
            f"Size: {size} bytes" if size is not None else "Size: unknown",
            f"Type: {mime or 'unknown'}",
            f"Modified: {mtime}" if mtime is not None else "Modified: unknown",
            "",
        ]

        is_text = False
        if mime and mime.startswith("text/"):
            is_text = True
        else:
            try:
                with open(path, "rb") as f:
                    chunk = f.read(4096)
                if b"\x00" not in chunk:
                    is_text = True
            except Exception:
                is_text = False

        self.current_is_text = is_text

        if is_text:
            header_lines.append("Text preview (first 64 KB):")
            header_lines.append("-" * 40)
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    preview_content = f.read(64 * 1024)
            except Exception as e:
                header_lines.append(f"[Error reading file: {e}]")
                preview_content = ""
            self.preview_text.setPlainText(
                "\n".join(header_lines)
                + ("\n" + preview_content if preview_content else "")
            )

            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    full_content = f.read()
            except Exception as e:
                self.editor_text.setPlainText(
                    f"[Error loading file into editor: {e}]"
                )
            else:
                self.editor_text.setPlainText(full_content)
        else:
            header_lines.append("(Binary file – no text preview available.)")
            self.preview_text.setPlainText("\n".join(header_lines))
            self.editor_text.setPlainText("")

        try:
            with open(path, "rb") as f:
                hex_data = f.read(4096)
        except Exception as e:
            self.hex_text.setPlainText(f"[Error reading for hex view: {e}]")
        else:
            self.hex_text.setPlainText(self._format_hex_dump(hex_data))

        if mime and mime.startswith("image/"):
            pix = QPixmap(path)
            if pix.isNull():
                self.image_label.setText("Could not load image.")
                self.image_label.setPixmap(QPixmap())
            else:
                self.image_label.setPixmap(pix)
        else:
            self.image_label.setText("Image preview: select an image file...")
            self.image_label.setPixmap(QPixmap())

    def _format_hex_dump(self, data: bytes, bytes_per_line: int = 16) -> str:
        lines = []
        for offset in range(0, len(data), bytes_per_line):
            chunk = data[offset : offset + bytes_per_line]
            hex_part = " ".join(f"{b:02X}" for b in chunk)
            ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            lines.append(
                f"{offset:08X}  {hex_part:<{bytes_per_line*3}}  {ascii_part}"
            )
        if not lines:
            return "[Empty file]"
        return "\n".join(lines)


def main():
    from PyQt5.QtWidgets import QApplication

    app = QApplication(sys.argv)
    apply_theme(app)
    explorer = FileExplorer()
    explorer.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
