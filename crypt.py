// Author: William Selby
#!/usr/bin/env python3
"""
TEA Family GUI Encryption Utility

Features:
- Algorithms: TEA, XTEA, XXTEA
- Text mode: plaintext <-> hex ciphertext
- File mode: encrypt/decrypt files (binary)
- Key normalization (16 bytes) with preview
- Random key generator
- Uppercase hex option for text ciphertext
- Clipboard helpers, swap, clear
- Overwrite confirmation for files
- Status bar + log panel
"""

import sys
import struct
import os
from datetime import datetime

from PyQt5.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QLabel,
    QLineEdit,
    QTextEdit,
    QPlainTextEdit,
    QPushButton,
    QGridLayout,
    QVBoxLayout,
    QHBoxLayout,
    QMessageBox,
    QGroupBox,
    QAction,
    QFileDialog,
    QTabWidget,
    QCheckBox,
    QComboBox,
)
from PyQt5.QtCore import Qt


# --- TEA family constants and helpers ---

DELTA = 0x9E3779B9
MASK = 0xFFFFFFFF


def normalize_key(key_str: str) -> bytes:
    """
    Turn an arbitrary key string into 16 bytes (128 bits):
    - UTF-8 encode
    - pad with zeros or truncate to exactly 16 bytes
    """
    key_bytes = key_str.encode("utf-8")
    if len(key_bytes) < 16:
        key_bytes = key_bytes.ljust(16, b"\0")
    else:
        key_bytes = key_bytes[:16]
    return key_bytes


# --- TEA block cipher (64-bit block) ---


def tea_encrypt_block(block: bytes, key: bytes) -> bytes:
    """Encrypt a single 64-bit block with TEA."""
    v0, v1 = struct.unpack(">2I", block)
    k0, k1, k2, k3 = struct.unpack(">4I", key)
    sum_val = 0

    for _ in range(32):
        sum_val = (sum_val + DELTA) & MASK
        v0 = (v0 + (((v1 << 4) + k0) ^ (v1 + sum_val) ^ ((v1 >> 5) + k1))) & MASK
        v1 = (v1 + (((v0 << 4) + k2) ^ (v0 + sum_val) ^ ((v0 >> 5) + k3))) & MASK

    return struct.pack(">2I", v0, v1)


def tea_decrypt_block(block: bytes, key: bytes) -> bytes:
    """Decrypt a single 64-bit block with TEA."""
    v0, v1 = struct.unpack(">2I", block)
    k0, k1, k2, k3 = struct.unpack(">4I", key)
    sum_val = (DELTA * 32) & MASK

    for _ in range(32):
        v1 = (v1 - (((v0 << 4) + k2) ^ (v0 + sum_val) ^ ((v0 >> 5) + k3))) & MASK
        v0 = (v0 - (((v1 << 4) + k0) ^ (v1 + sum_val) ^ ((v1 >> 5) + k1))) & MASK
        sum_val = (sum_val - DELTA) & MASK

    return struct.pack(">2I", v0, v1)


# --- XTEA block cipher (64-bit block) ---


def xtea_encrypt_block(block: bytes, key: bytes) -> bytes:
    """Encrypt a single 64-bit block with XTEA."""
    v0, v1 = struct.unpack(">2I", block)
    k = struct.unpack(">4I", key)
    sum_val = 0

    for _ in range(32):
        v0 = (v0 + (((v1 << 4 ^ v1 >> 5) + v1) ^ (sum_val + k[sum_val & 3]))) & MASK
        sum_val = (sum_val + DELTA) & MASK
        v1 = (v1 + (((v0 << 4 ^ v0 >> 5) + v0) ^ (sum_val + k[(sum_val >> 11) & 3]))) & MASK

    return struct.pack(">2I", v0, v1)


def xtea_decrypt_block(block: bytes, key: bytes) -> bytes:
    """Decrypt a single 64-bit block with XTEA."""
    v0, v1 = struct.unpack(">2I", block)
    k = struct.unpack(">4I", key)
    sum_val = (DELTA * 32) & MASK

    for _ in range(32):
        v1 = (v1 - (((v0 << 4 ^ v0 >> 5) + v0) ^ (sum_val + k[(sum_val >> 11) & 3]))) & MASK
        sum_val = (sum_val - DELTA) & MASK
        v0 = (v0 - (((v1 << 4 ^ v1 >> 5) + v1) ^ (sum_val + k[sum_val & 3]))) & MASK

    return struct.pack(">2I", v0, v1)


# --- XXTEA / Corrected Block TEA (variable-length block) ---


def _bytes_to_uint32_list(data: bytes):
    """Convert bytes to list of big-endian uint32, padding with zeros."""
    if len(data) % 4 != 0:
        pad_len = 4 - (len(data) % 4)
        data += b"\0" * pad_len
    n = len(data) // 4
    return list(struct.unpack(">%dI" % n, data)), n


def _uint32_list_to_bytes(v):
    """Convert list of uint32 to bytes (big-endian)."""
    return struct.pack(">%dI" % len(v), *v)


def xxtea_encrypt_bytes(data: bytes, key: bytes) -> bytes:
    """Encrypt arbitrary-length bytes with XXTEA."""
    if not data:
        return data

    v, n = _bytes_to_uint32_list(data)
    k = list(struct.unpack(">4I", key))

    z = v[-1]
    y = v[0]
    q = 6 + 52 // n
    sum_val = 0

    for _ in range(q):
        sum_val = (sum_val + DELTA) & MASK
        e = (sum_val >> 2) & 3
        for p in range(n - 1):
            y = v[p + 1]
            mx = (
                (((z >> 5) ^ (y << 2)) + ((y >> 3) ^ (z << 4)))
                ^ ((sum_val ^ y) + (k[(p & 3) ^ e] ^ z))
            )
            v[p] = (v[p] + mx) & MASK
            z = v[p]
        y = v[0]
        mx = (
            (((z >> 5) ^ (y << 2)) + ((y >> 3) ^ (z << 4)))
            ^ ((sum_val ^ y) + (k[((n - 1) & 3) ^ e] ^ z))
        )
        v[n - 1] = (v[n - 1] + mx) & MASK
        z = v[n - 1]

    return _uint32_list_to_bytes(v)


def xxtea_decrypt_bytes(data: bytes, key: bytes) -> bytes:
    """Decrypt bytes with XXTEA."""
    if not data:
        return data
    if len(data) % 4 != 0:
        raise ValueError("XXTEA ciphertext length must be a multiple of 4 bytes.")

    n = len(data) // 4
    v = list(struct.unpack(">%dI" % n, data))
    k = list(struct.unpack(">4I", key))

    z = v[-1]
    y = v[0]
    q = 6 + 52 // n
    sum_val = (q * DELTA) & MASK

    while sum_val != 0:
        e = (sum_val >> 2) & 3
        for p in range(n - 1, 0, -1):
            z = v[p - 1]
            mx = (
                (((z >> 5) ^ (y << 2)) + ((y >> 3) ^ (z << 4)))
                ^ ((sum_val ^ y) + (k[(p & 3) ^ e] ^ z))
            )
            v[p] = (v[p] - mx) & MASK
            y = v[p]
        z = v[-1]
        mx = (
            (((z >> 5) ^ (y << 2)) + ((y >> 3) ^ (z << 4)))
            ^ ((sum_val ^ y) + (k[e] ^ z))
        )
        v[0] = (v[0] - mx) & MASK
        y = v[0]
        sum_val = (sum_val - DELTA) & MASK

    return _uint32_list_to_bytes(v)


# --- message / bytes helpers shared by all algorithms ---


def _pack_payload(payload: bytes) -> bytes:
    """Layout: [4-byte big-endian length][payload bytes]."""
    length = len(payload)
    return struct.pack(">I", length) + payload


def _unpack_payload(data: bytes) -> bytes:
    """Inverse of _pack_payload, ignoring zero padding."""
    if len(data) < 4:
        raise ValueError("Decrypted data too short to contain length header.")
    length = struct.unpack(">I", data[:4])[0]
    return data[4 : 4 + length]


def encrypt_bytes(payload: bytes, key_str: str, algorithm: str) -> bytes:
    """
    Encrypt arbitrary binary data with TEA, XTEA, or XXTEA.

    Layout inside ciphertext:
    [4-byte big-endian length][raw payload bytes]
    """
    key = normalize_key(key_str)
    packed = _pack_payload(payload)

    if algorithm in ("TEA", "XTEA"):
        data = packed
        if len(data) % 8 != 0:
            pad_len = 8 - (len(data) % 8)
            data += b"\0" * pad_len

        blocks = []
        for i in range(0, len(data), 8):
            block = data[i : i + 8]
            if algorithm == "TEA":
                blocks.append(tea_encrypt_block(block, key))
            else:
                blocks.append(xtea_encrypt_block(block, key))
        ciphertext = b"".join(blocks)

    elif algorithm == "XXTEA":
        ciphertext = xxtea_encrypt_bytes(packed, key)
    else:
        raise ValueError(f"Unknown algorithm: {algorithm}")

    return ciphertext


def decrypt_bytes_to_payload(cipher_bytes: bytes, key_str: str, algorithm: str) -> bytes:
    """Inverse of encrypt_bytes, returning the original payload bytes."""
    key = normalize_key(key_str)

    if algorithm in ("TEA", "XTEA"):
        if len(cipher_bytes) % 8 != 0:
            raise ValueError(
                "TEA/XTEA ciphertext length must be a multiple of 8 bytes."
            )

        blocks = []
        for i in range(0, len(cipher_bytes), 8):
            block = cipher_bytes[i : i + 8]
            if algorithm == "TEA":
                blocks.append(tea_decrypt_block(block, key))
            else:
                blocks.append(xtea_decrypt_block(block, key))

        combined = b"".join(blocks)
        return _unpack_payload(combined)

    elif algorithm == "XXTEA":
        if len(cipher_bytes) % 4 != 0:
            raise ValueError(
                "XXTEA ciphertext length must be a multiple of 4 bytes."
            )
        combined = xxtea_decrypt_bytes(cipher_bytes, key)
        return _unpack_payload(combined)

    else:
        raise ValueError(f"Unknown algorithm: {algorithm}")


# --- high-level helpers for text / hex ---


def encrypt_message_to_hex(plaintext: str, key_str: str, algorithm: str) -> str:
    payload = plaintext.encode("utf-8")
    cipher_bytes = encrypt_bytes(payload, key_str, algorithm)
    return cipher_bytes.hex()


def decrypt_message_from_hex(cipher_hex: str, key_str: str, algorithm: str) -> str:
    cipher_hex = cipher_hex.strip()
    try:
        cipher_bytes = bytes.fromhex(cipher_hex)
    except ValueError:
        raise ValueError("Ciphertext is not valid hex.")
    payload = decrypt_bytes_to_payload(cipher_bytes, key_str, algorithm)
    return payload.decode("utf-8", errors="replace")


# --- GUI ---


class CryptoWindow(QMainWindow):
    """
    Main GUI window for the TEA-family utility.

    Designed so it can be used:
    - standalone (crypt.py main()), or
    - embedded as an MDI subwindow in the desktop.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.algorithm = "TEA"
        self.setWindowTitle(self._window_title())
        self._build_ui()

    # --- UI construction ---

    def _window_title(self) -> str:
        return f"TEA Family Utility ({self.algorithm})"

    def _build_ui(self):
        self._build_menus()

        central = QWidget()
        main_layout = QVBoxLayout()
        central.setLayout(main_layout)
        self.setCentralWidget(central)

        # --- Key row ---
        key_label = QLabel("Key:")
        self.key_edit = QLineEdit()
        self.key_edit.setPlaceholderText("Enter key (padded/truncated to 16 bytes)")
        self.key_edit.textChanged.connect(self.update_key_preview)

        self.random_key_button = QPushButton("Random Key")
        self.random_key_button.clicked.connect(self.on_random_key)

        key_row = QHBoxLayout()
        key_row.addWidget(key_label)
        key_row.addWidget(self.key_edit)
        key_row.addWidget(self.random_key_button)

        # --- Normalized key preview ---
        key_preview_label = QLabel("Normalized key (16 bytes, hex):")
        self.key_preview_edit = QLineEdit()
        self.key_preview_edit.setReadOnly(True)

        key_preview_row = QHBoxLayout()
        key_preview_row.addWidget(key_preview_label)
        key_preview_row.addWidget(self.key_preview_edit)

        # --- Algorithm combo + options ---
        algo_label = QLabel("Algorithm:")
        self.algorithm_combo = QComboBox()
        self.algorithm_combo.addItems(["TEA", "XTEA", "XXTEA"])
        self.algorithm_combo.setCurrentText(self.algorithm)
        self.algorithm_combo.currentTextChanged.connect(self.set_algorithm_from_combo)

        self.uppercase_hex_checkbox = QCheckBox("Uppercase hex (text mode)")
        self.uppercase_hex_checkbox.setChecked(True)

        options_row = QHBoxLayout()
        options_row.addWidget(algo_label)
        options_row.addWidget(self.algorithm_combo)
        options_row.addSpacing(20)
        options_row.addWidget(self.uppercase_hex_checkbox)
        options_row.addStretch()

        # --- Tabs: Text / File ---
        self.tabs = QTabWidget()
        self._build_text_tab()
        self._build_file_tab()

        # --- Log panel ---
        log_group = QGroupBox("Log")
        log_layout = QVBoxLayout()
        self.log_edit = QPlainTextEdit()
        self.log_edit.setReadOnly(True)
        log_layout.addWidget(self.log_edit)
        log_group.setLayout(log_layout)

        # Assemble main layout
        main_layout.addLayout(key_row)
        main_layout.addLayout(key_preview_row)
        main_layout.addLayout(options_row)
        main_layout.addWidget(self.tabs)
        main_layout.addWidget(log_group)

        self.statusBar().showMessage("Ready.")
        self.resize(1000, 650)

    def _build_menus(self):
        menubar = self.menuBar()

        # Algorithm menu
        algo_menu = menubar.addMenu("Algorithm")

        self.action_tea = QAction("Tiny Encryption Algorithm (TEA)", self, checkable=True)
        self.action_xtea = QAction("Extended TEA (XTEA)", self, checkable=True)
        self.action_xxtea = QAction("Corrected Block TEA (XXTEA)", self, checkable=True)

        self.action_tea.setChecked(True)

        self.action_tea.triggered.connect(lambda: self.set_algorithm("TEA"))
        self.action_xtea.triggered.connect(lambda: self.set_algorithm("XTEA"))
        self.action_xxtea.triggered.connect(lambda: self.set_algorithm("XXTEA"))

        algo_menu.addAction(self.action_tea)
        algo_menu.addAction(self.action_xtea)
        algo_menu.addAction(self.action_xxtea)

        # Help menu
        help_menu = menubar.addMenu("Help")
        about_action = QAction("About", self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)

    def _build_text_tab(self):
        self.text_tab = QWidget()
        layout = QVBoxLayout()
        self.text_tab.setLayout(layout)

        # Text group (plaintext / ciphertext)
        text_group = QGroupBox("Text Encryption / Decryption")
        text_layout = QGridLayout()

        plain_label = QLabel("Plaintext (UTF-8):")
        self.plain_edit = QTextEdit()
        self.plain_edit.setPlaceholderText("Enter message to encrypt...")

        cipher_label = QLabel("Ciphertext (hex):")
        self.cipher_edit = QTextEdit()
        self.cipher_edit.setPlaceholderText("Encrypted output (hex) will appear here...")

        text_layout.addWidget(plain_label, 0, 0)
        text_layout.addWidget(cipher_label, 0, 1)
        text_layout.addWidget(self.plain_edit, 1, 0)
        text_layout.addWidget(self.cipher_edit, 1, 1)

        text_group.setLayout(text_layout)

        # Buttons row (core)
        core_buttons = QHBoxLayout()
        encrypt_btn = QPushButton("Encrypt →")
        decrypt_btn = QPushButton("← Decrypt")
        swap_btn = QPushButton("Swap")
        clear_btn = QPushButton("Clear")

        encrypt_btn.clicked.connect(self.on_encrypt_text)
        decrypt_btn.clicked.connect(self.on_decrypt_text)
        swap_btn.clicked.connect(self.on_swap_text)
        clear_btn.clicked.connect(self.on_clear_text)

        core_buttons.addStretch()
        core_buttons.addWidget(encrypt_btn)
        core_buttons.addWidget(decrypt_btn)
        core_buttons.addWidget(swap_btn)
        core_buttons.addWidget(clear_btn)

        # Clipboard row
        clip_buttons = QHBoxLayout()
        copy_plain_btn = QPushButton("Copy Plain")
        copy_cipher_btn = QPushButton("Copy Cipher")
        paste_plain_btn = QPushButton("Paste → Plain")
        paste_cipher_btn = QPushButton("Paste → Cipher")

        copy_plain_btn.clicked.connect(self.on_copy_plain)
        copy_cipher_btn.clicked.connect(self.on_copy_cipher)
        paste_plain_btn.clicked.connect(self.on_paste_plain)
        paste_cipher_btn.clicked.connect(self.on_paste_cipher)

        clip_buttons.addStretch()
        clip_buttons.addWidget(copy_plain_btn)
        clip_buttons.addWidget(copy_cipher_btn)
        clip_buttons.addWidget(paste_plain_btn)
        clip_buttons.addWidget(paste_cipher_btn)

        layout.addWidget(text_group)
        layout.addLayout(core_buttons)
        layout.addLayout(clip_buttons)

        self.tabs.addTab(self.text_tab, "Text")

    def _build_file_tab(self):
        self.file_tab = QWidget()
        layout = QVBoxLayout()
        self.file_tab.setLayout(layout)

        # Input file row
        in_label = QLabel("Input file:")
        self.file_input_edit = QLineEdit()
        in_browse_btn = QPushButton("Browse...")
        in_browse_btn.clicked.connect(self.on_browse_input_file)

        in_row = QHBoxLayout()
        in_row.addWidget(in_label)
        in_row.addWidget(self.file_input_edit)
        in_row.addWidget(in_browse_btn)

        # Output file row
        out_label = QLabel("Output file:")
        self.file_output_edit = QLineEdit()
        out_browse_btn = QPushButton("Browse...")
        out_browse_btn.clicked.connect(self.on_browse_output_file)

        out_row = QHBoxLayout()
        out_row.addWidget(out_label)
        out_row.addWidget(self.file_output_edit)
        out_row.addWidget(out_browse_btn)

        # Buttons row
        file_buttons = QHBoxLayout()
        encrypt_file_btn = QPushButton("Encrypt File")
        decrypt_file_btn = QPushButton("Decrypt File")
        clear_file_btn = QPushButton("Clear")

        encrypt_file_btn.clicked.connect(self.on_encrypt_file)
        decrypt_file_btn.clicked.connect(self.on_decrypt_file)
        clear_file_btn.clicked.connect(self.on_clear_file_paths)

        file_buttons.addStretch()
        file_buttons.addWidget(encrypt_file_btn)
        file_buttons.addWidget(decrypt_file_btn)
        file_buttons.addWidget(clear_file_btn)

        # Info label
        self.file_info_label = QLabel("Ready.")
        self.file_info_label.setWordWrap(True)

        layout.addLayout(in_row)
        layout.addLayout(out_row)
        layout.addLayout(file_buttons)
        layout.addWidget(self.file_info_label)

        self.tabs.addTab(self.file_tab, "File")

    # --- Logging and status helpers ---

    def log(self, message: str):
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] {message}"
        self.log_edit.appendPlainText(line)
        self.statusBar().showMessage(message, 5000)

    # --- Algorithm switching ---

    def set_algorithm(self, algo: str):
        if algo not in ("TEA", "XTEA", "XXTEA"):
            return

        self.algorithm = algo

        # update menu checks
        self.action_tea.setChecked(algo == "TEA")
        self.action_xtea.setChecked(algo == "XTEA")
        self.action_xxtea.setChecked(algo == "XXTEA")

        # update combo without feedback loop
        self.algorithm_combo.blockSignals(True)
        self.algorithm_combo.setCurrentText(algo)
        self.algorithm_combo.blockSignals(False)

        self.setWindowTitle(self._window_title())
        self.log(f"Algorithm set to {algo}.")

    def set_algorithm_from_combo(self, text: str):
        self.set_algorithm(text)

    # --- Key handling ---

    def update_key_preview(self):
        text = self.key_edit.text()
        if not text:
            self.key_preview_edit.clear()
            return
        try:
            key_bytes = normalize_key(text)
            self.key_preview_edit.setText(key_bytes.hex())
        except Exception:
            self.key_preview_edit.setText("")

    def on_random_key(self):
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
        rand_bytes = os.urandom(16)
        key_chars = [alphabet[b % len(alphabet)] for b in rand_bytes]
        key = "".join(key_chars)
        self.key_edit.setText(key)
        self.log("Generated random key.")

    # --- Text mode actions ---

    def require_key(self) -> str:
        key = self.key_edit.text()
        if not key:
            QMessageBox.critical(self, "Error", "Please enter a key.")
            return ""
        return key

    def on_encrypt_text(self):
        key = self.require_key()
        if not key:
            return

        plaintext = self.plain_edit.toPlainText()
        if plaintext == "":
            QMessageBox.critical(self, "Error", "Plaintext is empty.")
            return

        try:
            hex_str = encrypt_message_to_hex(plaintext, key, self.algorithm)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Encryption failed:\n{e}")
            self.log(f"Text encryption failed: {e}")
            return

        if self.uppercase_hex_checkbox.isChecked():
            hex_str = hex_str.upper()

        self.cipher_edit.setPlainText(hex_str)
        self.log(
            f"Encrypted text ({len(plaintext)} chars) -> "
            f"{len(hex_str) // 2} bytes using {self.algorithm}."
        )

    def on_decrypt_text(self):
        key = self.require_key()
        if not key:
            return

        cipher_hex = self.cipher_edit.toPlainText().strip()
        if cipher_hex == "":
            QMessageBox.critical(self, "Error", "Ciphertext is empty.")
            return

        try:
            plaintext = decrypt_message_from_hex(cipher_hex, key, self.algorithm)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Decryption failed:\n{e}")
            self.log(f"Text decryption failed: {e}")
            return

        self.plain_edit.setPlainText(plaintext)
        self.log(
            f"Decrypted text from {len(cipher_hex) // 2} bytes using {self.algorithm}."
        )

    def on_swap_text(self):
        plain = self.plain_edit.toPlainText()
        cipher = self.cipher_edit.toPlainText()
        self.plain_edit.setPlainText(cipher)
        self.cipher_edit.setPlainText(plain)
        self.log("Swapped plaintext and ciphertext.")

    def on_clear_text(self):
        self.plain_edit.clear()
        self.cipher_edit.clear()
        self.log("Cleared text fields.")

    def on_copy_plain(self):
        text = self.plain_edit.toPlainText()
        QApplication.clipboard().setText(text)
        self.log("Copied plaintext to clipboard.")

    def on_copy_cipher(self):
        text = self.cipher_edit.toPlainText()
        QApplication.clipboard().setText(text)
        self.log("Copied ciphertext to clipboard.")

    def on_paste_plain(self):
        text = QApplication.clipboard().text()
        self.plain_edit.setPlainText(text)
        self.log("Pasted clipboard into plaintext.")

    def on_paste_cipher(self):
        text = QApplication.clipboard().text()
        self.cipher_edit.setPlainText(text)
        self.log("Pasted clipboard into ciphertext.")

    # --- File mode actions ---

    def on_browse_input_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select input file")
        if path:
            self.file_input_edit.setText(path)
            self.log(f"Selected input file: {path}")

    def on_browse_output_file(self):
        path, _ = QFileDialog.getSaveFileName(self, "Select output file")
        if path:
            self.file_output_edit.setText(path)
            self.log(f"Selected output file: {path}")

    def _confirm_overwrite(self, path: str) -> bool:
        if os.path.exists(path):
            reply = QMessageBox.question(
                self,
                "Overwrite file?",
                f"File already exists:\n{path}\n\nOverwrite?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                self.log("User cancelled overwrite.")
                return False
        return True

    def on_encrypt_file(self):
        key = self.require_key()
        if not key:
            return

        in_path = self.file_input_edit.text().strip()
        out_path = self.file_output_edit.text().strip()

        if not in_path:
            QMessageBox.critical(self, "Error", "Input file path is empty.")
            return
        if not os.path.isfile(in_path):
            QMessageBox.critical(self, "Error", f"Input file does not exist:\n{in_path}")
            return

        if not out_path:
            out_path = in_path + ".enc"
            self.file_output_edit.setText(out_path)

        if not self._confirm_overwrite(out_path):
            return

        try:
            size = os.path.getsize(in_path)
            with open(in_path, "rb") as f:
                data = f.read()
            cipher_bytes = encrypt_bytes(data, key, self.algorithm)
            with open(out_path, "wb") as f:
                f.write(cipher_bytes)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"File encryption failed:\n{e}")
            self.log(f"File encryption failed: {e}")
            return

        self.file_info_label.setText(
            f"Encrypted {size} bytes from:\n{in_path}\n"
            f"to:\n{out_path}\nusing {self.algorithm}."
        )
        self.log(
            f"Encrypted file '{in_path}' ({size} bytes) -> '{out_path}' using {self.algorithm}."
        )

    def on_decrypt_file(self):
        key = self.require_key()
        if not key:
            return

        in_path = self.file_input_edit.text().strip()
        out_path = self.file_output_edit.text().strip()

        if not in_path:
            QMessageBox.critical(self, "Error", "Input file path is empty.")
            return
        if not os.path.isfile(in_path):
            QMessageBox.critical(self, "Error", f"Input file does not exist:\n{in_path}")
            return

        if not out_path:
            out_path = in_path + ".dec"
            self.file_output_edit.setText(out_path)

        if not self._confirm_overwrite(out_path):
            return

        try:
            size = os.path.getsize(in_path)
            with open(in_path, "rb") as f:
                cipher_bytes = f.read()
            data = decrypt_bytes_to_payload(cipher_bytes, key, self.algorithm)
            with open(out_path, "wb") as f:
                f.write(data)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"File decryption failed:\n{e}")
            self.log(f"File decryption failed: {e}")
            return

        self.file_info_label.setText(
            f"Decrypted {size} bytes from:\n{in_path}\n"
            f"to:\n{out_path}\nusing {self.algorithm}."
        )
        self.log(
            f"Decrypted file '{in_path}' ({size} bytes) -> '{out_path}' using {self.algorithm}."
        )

    def on_clear_file_paths(self):
        self.file_input_edit.clear()
        self.file_output_edit.clear()
        self.file_info_label.setText("Ready.")
        self.log("Cleared file paths.")

    # --- Help ---

    def show_about(self):
        QMessageBox.information(
            self,
            "About",
            (
                "TEA Family Utility\n\n"
                "Toy GUI for experimenting with TEA / XTEA / XXTEA.\n"
                "Not intended for real-world security.\n\n"
                "Text mode: plaintext <-> hex ciphertext.\n"
                "File mode: encrypt/decrypt arbitrary files."
            ),
        )


def main():
    app = QApplication(sys.argv)
    win = CryptoWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
