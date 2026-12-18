"""Modern dark theme stylesheet and dark QPalette for the PySide6 desktop application."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


def apply_dark_palette(app: QApplication) -> None:
    """Configure a high-contrast dark QPalette so all native Qt popups, context menus,
    shortcut labels, disabled menu items, and dialogs render legibly under Fusion."""
    palette = QPalette()

    bg_window = QColor("#0f1117")
    bg_base = QColor("#171b26")
    bg_alt = QColor("#1c2130")
    bg_menu_btn = QColor("#1e2434")
    fg_primary = QColor("#f3f4f6")
    fg_bright = QColor("#ffffff")
    fg_disabled = QColor("#7c8599")
    fg_placeholder = QColor("#8b95a9")
    accent_blue = QColor("#2563eb")

    palette.setColor(QPalette.ColorRole.Window, bg_window)
    palette.setColor(QPalette.ColorRole.WindowText, fg_primary)
    palette.setColor(QPalette.ColorRole.Base, bg_base)
    palette.setColor(QPalette.ColorRole.AlternateBase, bg_alt)
    palette.setColor(QPalette.ColorRole.ToolTipBase, bg_menu_btn)
    palette.setColor(QPalette.ColorRole.ToolTipText, fg_bright)
    palette.setColor(QPalette.ColorRole.Text, fg_primary)
    palette.setColor(QPalette.ColorRole.PlaceholderText, fg_placeholder)
    palette.setColor(QPalette.ColorRole.Button, bg_menu_btn)
    palette.setColor(QPalette.ColorRole.ButtonText, fg_primary)
    palette.setColor(QPalette.ColorRole.BrightText, fg_bright)
    palette.setColor(QPalette.ColorRole.Link, QColor("#60a5fa"))
    palette.setColor(QPalette.ColorRole.Highlight, accent_blue)
    palette.setColor(QPalette.ColorRole.HighlightedText, fg_bright)
    palette.setColor(QPalette.ColorRole.Light, QColor("#2d354a"))
    palette.setColor(QPalette.ColorRole.Mid, QColor("#252b3d"))
    palette.setColor(QPalette.ColorRole.Dark, QColor("#0b0d12"))

    # Explicit readable contrast for disabled items (e.g., Cut/Copy when nothing is selected)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, fg_disabled)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, fg_disabled)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, fg_disabled)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, fg_disabled)

    app.setPalette(palette)


DARK_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #0f1117;
    color: #e5e7eb;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #e5e7eb;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QFrame#HeaderBar {
    background-color: #161922;
    border-bottom: 1px solid #262b38;
}

QFrame#CardPanel {
    background-color: #161922;
    border: 1px solid #262b38;
    border-radius: 8px;
}

QFrame#SubtleCard {
    background-color: #1b1f2b;
    border: 1px solid #2a3040;
    border-radius: 6px;
}

QLabel#AppTitle {
    font-size: 16px;
    font-weight: 700;
    color: #f9fafb;
}

QLabel#AppSubtitle {
    font-size: 11px;
    color: #9ca3af;
}

QLabel#SectionTitle {
    font-size: 13px;
    font-weight: 700;
    color: #f3f4f6;
}

QLabel#RepoTitle {
    font-size: 15px;
    font-weight: 700;
    color: #fbbf24;
}

QLabel#MutedLabel {
    color: #9ca3af;
    font-size: 12px;
}

QLabel#WarningBadge {
    background-color: #451a03;
    color: #fcd34d;
    border: 1px solid #92400e;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#TypeBadge {
    background-color: #1e3a8a;
    color: #93c5fd;
    border: 1px solid #2563eb;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}

QLabel#DiskOkLabel {
    color: #9ca3af;
    font-size: 12px;
}

QLabel#DiskWarnLabel {
    color: #f87171;
    font-size: 12px;
    font-weight: 600;
}

QLineEdit, QComboBox, QPlainTextEdit {
    background-color: #1f2432;
    border: 1px solid #32394e;
    border-radius: 6px;
    padding: 6px 10px;
    color: #f3f4f6;
    selection-background-color: #3b82f6;
}

QLineEdit:focus, QComboBox:focus {
    border: 1px solid #f59e0b;
    background-color: #23293a;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #1b1f2b;
    border: 1px solid #32394e;
    color: #f3f4f6;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
    outline: 0;
}

QPushButton {
    background-color: #252b3b;
    border: 1px solid #363e54;
    border-radius: 6px;
    padding: 6px 12px;
    color: #e5e7eb;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #2f374c;
    border-color: #4b5563;
}

QPushButton:pressed {
    background-color: #1d2230;
}

QPushButton:disabled {
    background-color: #191d28;
    border-color: #242938;
    color: #6b7280;
}

QPushButton[variant="primary"] {
    background-color: #f59e0b;
    border: 1px solid #d97706;
    color: #111827;
    font-weight: 700;
}

QPushButton[variant="primary"]:hover {
    background-color: #fbbf24;
    border-color: #f59e0b;
}

QPushButton[variant="primary"]:pressed {
    background-color: #d97706;
}

QPushButton[variant="primary"]:disabled {
    background-color: #373021;
    border-color: #4b3f26;
    color: #78716c;
}

QPushButton[variant="accent"] {
    background-color: #2563eb;
    border: 1px solid #1d4ed8;
    color: #ffffff;
    font-weight: 700;
}

QPushButton[variant="accent"]:hover {
    background-color: #3b82f6;
}

QPushButton[variant="accent"]:disabled {
    background-color: #1e293b;
    border-color: #334155;
    color: #64748b;
}

QPushButton[variant="danger"] {
    background-color: #3f1d24;
    border: 1px solid #7f1d1d;
    color: #fca5a5;
}

QPushButton[variant="danger"]:hover {
    background-color: #7f1d1d;
    color: #ffffff;
}

QPushButton[variant="row_btn"] {
    background-color: #252b3b;
    border: 1px solid #363e54;
    border-radius: 4px;
    padding: 0px 8px;
    margin: 0px;
    font-size: 11px;
    font-weight: 600;
}

QPushButton[variant="row_btn"]:hover {
    background-color: #333c52;
    border-color: #60a5fa;
}

QPushButton[variant="row_btn"]:disabled {
    background-color: #191d28;
    border-color: #262c3d;
    color: #6b7280;
    padding: 0px 8px;
}

QPushButton[variant="row_danger"] {
    background-color: #3f1d24;
    border: 1px solid #7f1d1d;
    border-radius: 4px;
    padding: 0px 4px;
    margin: 0px;
    font-size: 11px;
    color: #fca5a5;
}

QPushButton[variant="row_danger"]:hover {
    background-color: #7f1d1d;
    color: #ffffff;
}

QPushButton[variant="row_danger"]:disabled {
    background-color: #1f171c;
    border-color: #3b232a;
    color: #6b7280;
    padding: 0px 4px;
}

QPushButton[variant="chip"] {
    background-color: #1f2432;
    border: 1px solid #32394e;
    border-radius: 11px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
    color: #cbd5e1;
}

QPushButton[variant="chip"]:hover {
    background-color: #2d3548;
    border-color: #f59e0b;
    color: #ffffff;
}

QPushButton[variant="chip"]:checked {
    background-color: #451a03;
    border-color: #f59e0b;
    color: #fbbf24;
}

QPushButton[variant="seg"] {
    background-color: #1b1f2b;
    border: 1px solid #32394e;
    padding: 6px 14px;
    font-weight: 600;
    color: #9ca3af;
}

QPushButton[variant="seg"]:checked {
    background-color: #283147;
    border-color: #f59e0b;
    color: #fbbf24;
    font-weight: 700;
}

QPushButton[variant="token_ok"] {
    background-color: #064e3b;
    border: 1px solid #059669;
    color: #a7f3d0;
    font-weight: 600;
}

QPushButton[variant="token_ok"]:hover {
    background-color: #047857;
}

QPushButton[variant="update_ready"] {
    background-color: #1e3a8a;
    border: 1px solid #3b82f6;
    color: #dbeafe;
    font-weight: 700;
}

QPushButton[variant="update_ready"]:hover {
    background-color: #2563eb;
    color: #ffffff;
}

QTreeWidget {
    background-color: #131620;
    alternate-background-color: #171b26;
    border: 1px solid #262b38;
    border-radius: 6px;
    outline: 0;
    padding: 2px;
}

QTreeWidget::item {
    padding: 4px 4px;
    border-radius: 4px;
}

QTreeWidget#QueueTree::item {
    padding: 0px 4px;
    border-radius: 4px;
}

QTreeWidget::item:hover {
    background-color: #1f2536;
}

QTreeWidget::item:selected {
    background-color: #1e3a5f;
    color: #ffffff;
}

QHeaderView::section {
    background-color: #1b1f2b;
    color: #9ca3af;
    font-weight: 700;
    font-size: 11px;
    text-transform: uppercase;
    padding: 6px 8px;
    border: none;
    border-bottom: 1px solid #2a3040;
    border-right: 1px solid #222736;
}

QCheckBox {
    spacing: 6px;
    color: #d1d5db;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #4b5563;
    background-color: #1f2432;
}

QCheckBox::indicator:checked {
    background-color: #f59e0b;
    border-color: #f59e0b;
}

QProgressBar {
    background-color: #1f2432;
    border: 1px solid #2e364a;
    border-radius: 5px;
    text-align: center;
    color: #f9fafb;
    font-size: 11px;
    font-weight: 600;
    min-height: 18px;
    max-height: 18px;
}

QProgressBar::chunk {
    background-color: #2563eb;
    border-radius: 4px;
}

QProgressBar[state="completed"]::chunk {
    background-color: #10b981;
}

QProgressBar[state="paused"]::chunk {
    background-color: #d97706;
}

QProgressBar[state="failed"]::chunk {
    background-color: #ef4444;
}

QSplitter::handle {
    background-color: #1f2432;
}

QSplitter::handle:horizontal {
    width: 4px;
}

QSplitter::handle:vertical {
    height: 4px;
}

QSplitter::handle:hover {
    background-color: #f59e0b;
}

QScrollBar:vertical {
    background: #131620;
    width: 10px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #2e364a;
    min-height: 24px;
    border-radius: 5px;
}

QScrollBar::handle:vertical:hover {
    background: #475569;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    background: #131620;
    height: 10px;
    margin: 0px;
}

QScrollBar::handle:horizontal {
    background: #2e364a;
    min-width: 24px;
    border-radius: 5px;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

QStatusBar {
    background-color: #161922;
    color: #9ca3af;
    border-top: 1px solid #262b38;
    font-size: 12px;
}

QMenu {
    background-color: #1c2130;
    color: #f9fafb;
    border: 1px solid #3b445c;
    border-radius: 6px;
    padding: 5px;
}

QMenu::item {
    background-color: transparent;
    color: #f9fafb;
    padding: 6px 26px 6px 12px;
    border-radius: 4px;
    margin: 1px 0px;
}

QMenu::item:selected {
    background-color: #2563eb;
    color: #ffffff;
}

QMenu::item:disabled {
    color: #7c8599;
    background-color: transparent;
}

QMenu::separator {
    height: 1px;
    background-color: #31384d;
    margin: 4px 6px;
}

QToolTip {
    background-color: #1c2130;
    color: #f9fafb;
    border: 1px solid #3b445c;
    border-radius: 4px;
    padding: 5px 8px;
}

QMessageBox {
    background-color: #161922;
    color: #f3f4f6;
}
"""
