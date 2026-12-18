"""Dark and Light themes (QPalette + QSS + semantic status colors) for Hugging Face GUI Downloader."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


def normalize_theme_mode(mode: str | None) -> str:
    return "light" if (mode or "").strip().lower() == "light" else "dark"


def get_semantic_colors(mode: str | None) -> dict[str, str]:
    """Return high-contrast status colors tailored to the active theme."""
    if normalize_theme_mode(mode) == "light":
        return {
            "info": "#1d4ed8",
            "success": "#047857",
            "warning": "#b45309",
            "error": "#dc2626",
            "muted": "#64748b",
            "queued": "#334155",
        }
    return {
        "info": "#60a5fa",
        "success": "#34d399",
        "warning": "#fbbf24",
        "error": "#f87171",
        "muted": "#9ca3af",
        "queued": "#cbd5e1",
    }


def apply_dark_palette(app: QApplication) -> None:
    """Configure a high-contrast dark QPalette for native Qt popups, menus, and dialogs."""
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

    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, fg_disabled)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, fg_disabled)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, fg_disabled)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, fg_disabled)

    app.setPalette(palette)


def apply_light_palette(app: QApplication) -> None:
    """Configure a crisp, high-contrast light QPalette for native Qt popups, menus, and dialogs."""
    palette = QPalette()

    bg_window = QColor("#f3f4f8")
    bg_base = QColor("#ffffff")
    bg_alt = QColor("#f8fafc")
    bg_menu_btn = QColor("#ffffff")
    fg_primary = QColor("#111827")
    fg_bright = QColor("#ffffff")
    fg_disabled = QColor("#94a3b8")
    fg_placeholder = QColor("#64748b")
    accent_blue = QColor("#2563eb")

    palette.setColor(QPalette.ColorRole.Window, bg_window)
    palette.setColor(QPalette.ColorRole.WindowText, fg_primary)
    palette.setColor(QPalette.ColorRole.Base, bg_base)
    palette.setColor(QPalette.ColorRole.AlternateBase, bg_alt)
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#1e293b"))
    palette.setColor(QPalette.ColorRole.ToolTipText, fg_bright)
    palette.setColor(QPalette.ColorRole.Text, fg_primary)
    palette.setColor(QPalette.ColorRole.PlaceholderText, fg_placeholder)
    palette.setColor(QPalette.ColorRole.Button, bg_menu_btn)
    palette.setColor(QPalette.ColorRole.ButtonText, fg_primary)
    palette.setColor(QPalette.ColorRole.BrightText, fg_bright)
    palette.setColor(QPalette.ColorRole.Link, QColor("#1d4ed8"))
    palette.setColor(QPalette.ColorRole.Highlight, accent_blue)
    palette.setColor(QPalette.ColorRole.HighlightedText, fg_bright)
    palette.setColor(QPalette.ColorRole.Light, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Mid, QColor("#cbd5e1"))
    palette.setColor(QPalette.ColorRole.Dark, QColor("#94a3b8"))

    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, fg_disabled)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, fg_disabled)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, fg_disabled)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, fg_bright)

    app.setPalette(palette)


def apply_theme(app: QApplication, mode: str | None) -> str:
    """Apply either the 'dark' or 'light' QPalette and QSS stylesheet to the QApplication."""
    normalized = normalize_theme_mode(mode)
    if normalized == "light":
        apply_light_palette(app)
        app.setStyleSheet(LIGHT_STYLESHEET)
    else:
        apply_dark_palette(app)
        app.setStyleSheet(DARK_STYLESHEET)
    return normalized


DARK_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #0f1117;
    color: #e5e7eb;
    font-family: "Segoe UI", -apple-system, "BlinkMacSystemFont", "SF Pro Text", "Inter", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #e5e7eb;
    font-family: "Segoe UI", -apple-system, "BlinkMacSystemFont", "SF Pro Text", "Inter", sans-serif;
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

QLabel#SelectionSummary {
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

QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {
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


LIGHT_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #f3f4f8;
    color: #111827;
    font-family: "Segoe UI", -apple-system, "BlinkMacSystemFont", "SF Pro Text", "Inter", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #111827;
    font-family: "Segoe UI", -apple-system, "BlinkMacSystemFont", "SF Pro Text", "Inter", sans-serif;
    font-size: 13px;
}

QFrame#HeaderBar {
    background-color: #ffffff;
    border-bottom: 1px solid #dce1eb;
}

QFrame#CardPanel {
    background-color: #ffffff;
    border: 1px solid #dce1eb;
    border-radius: 8px;
}

QFrame#SubtleCard {
    background-color: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
}

QLabel#AppTitle {
    font-size: 16px;
    font-weight: 700;
    color: #0f172a;
}

QLabel#AppSubtitle {
    font-size: 11px;
    color: #64748b;
}

QLabel#SectionTitle {
    font-size: 13px;
    font-weight: 700;
    color: #0f172a;
}

QLabel#SelectionSummary {
    font-weight: 700;
    color: #0f172a;
}

QLabel#RepoTitle {
    font-size: 15px;
    font-weight: 700;
    color: #b45309;
}

QLabel#MutedLabel {
    color: #64748b;
    font-size: 12px;
}

QLabel#WarningBadge {
    background-color: #fef3c7;
    color: #92400e;
    border: 1px solid #f59e0b;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}

QLabel#TypeBadge {
    background-color: #dbeafe;
    color: #1e40af;
    border: 1px solid #93c5fd;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}

QLabel#DiskOkLabel {
    color: #475569;
    font-size: 12px;
}

QLabel#DiskWarnLabel {
    color: #dc2626;
    font-size: 12px;
    font-weight: 600;
}

QLineEdit, QComboBox, QPlainTextEdit {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 6px 10px;
    color: #0f172a;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
}

QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {
    border: 1px solid #d97706;
    background-color: #ffffff;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    color: #0f172a;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
    outline: 0;
}

QPushButton {
    background-color: #f8fafc;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 6px 12px;
    color: #1e293b;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #eef2f6;
    border-color: #94a3b8;
}

QPushButton:pressed {
    background-color: #e2e8f0;
}

QPushButton:disabled {
    background-color: #f1f5f9;
    border-color: #e2e8f0;
    color: #94a3b8;
}

QPushButton[variant="primary"] {
    background-color: #f59e0b;
    border: 1px solid #d97706;
    color: #111827;
    font-weight: 700;
}

QPushButton[variant="primary"]:hover {
    background-color: #fbbf24;
    border-color: #d97706;
}

QPushButton[variant="primary"]:pressed {
    background-color: #d97706;
}

QPushButton[variant="primary"]:disabled {
    background-color: #fef3c7;
    border-color: #fde68a;
    color: #a8a29e;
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
    background-color: #dbeafe;
    border-color: #bfdbfe;
    color: #93c5fd;
}

QPushButton[variant="danger"] {
    background-color: #fef2f2;
    border: 1px solid #fecaca;
    color: #dc2626;
}

QPushButton[variant="danger"]:hover {
    background-color: #dc2626;
    border-color: #b91c1c;
    color: #ffffff;
}

QPushButton[variant="row_btn"] {
    background-color: #f8fafc;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
    padding: 0px 8px;
    margin: 0px;
    font-size: 11px;
    font-weight: 600;
    color: #1e293b;
}

QPushButton[variant="row_btn"]:hover {
    background-color: #e2e8f0;
    border-color: #3b82f6;
}

QPushButton[variant="row_btn"]:disabled {
    background-color: #f1f5f9;
    border-color: #e2e8f0;
    color: #94a3b8;
    padding: 0px 8px;
}

QPushButton[variant="row_danger"] {
    background-color: #fef2f2;
    border: 1px solid #fecaca;
    border-radius: 4px;
    padding: 0px 4px;
    margin: 0px;
    font-size: 11px;
    color: #dc2626;
}

QPushButton[variant="row_danger"]:hover {
    background-color: #dc2626;
    border-color: #b91c1c;
    color: #ffffff;
}

QPushButton[variant="row_danger"]:disabled {
    background-color: #f8fafc;
    border-color: #e2e8f0;
    color: #94a3b8;
    padding: 0px 4px;
}

QPushButton[variant="chip"] {
    background-color: #f1f5f9;
    border: 1px solid #cbd5e1;
    border-radius: 11px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
    color: #334155;
}

QPushButton[variant="chip"]:hover {
    background-color: #fef3c7;
    border-color: #f59e0b;
    color: #92400e;
}

QPushButton[variant="chip"]:checked {
    background-color: #fef3c7;
    border-color: #d97706;
    color: #92400e;
    font-weight: 700;
}

QPushButton[variant="seg"] {
    background-color: #f1f5f9;
    border: 1px solid #cbd5e1;
    padding: 6px 14px;
    font-weight: 600;
    color: #475569;
}

QPushButton[variant="seg"]:checked {
    background-color: #fef3c7;
    border-color: #d97706;
    color: #92400e;
    font-weight: 700;
}

QPushButton[variant="token_ok"] {
    background-color: #ecfdf5;
    border: 1px solid #10b981;
    color: #065f46;
    font-weight: 600;
}

QPushButton[variant="token_ok"]:hover {
    background-color: #d1fae5;
}

QPushButton[variant="update_ready"] {
    background-color: #dbeafe;
    border: 1px solid #3b82f6;
    color: #1e40af;
    font-weight: 700;
}

QPushButton[variant="update_ready"]:hover {
    background-color: #2563eb;
    color: #ffffff;
}

QTreeWidget {
    background-color: #ffffff;
    alternate-background-color: #f8fafc;
    border: 1px solid #dce1eb;
    border-radius: 6px;
    outline: 0;
    padding: 2px;
    color: #0f172a;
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
    background-color: #eff6ff;
}

QTreeWidget::item:selected {
    background-color: #dbeafe;
    color: #0f172a;
}

QHeaderView::section {
    background-color: #f1f5f9;
    color: #475569;
    font-weight: 700;
    font-size: 11px;
    text-transform: uppercase;
    padding: 6px 8px;
    border: none;
    border-bottom: 1px solid #dce1eb;
    border-right: 1px solid #e2e8f0;
}

QCheckBox {
    spacing: 6px;
    color: #1e293b;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #94a3b8;
    background-color: #ffffff;
}

QCheckBox::indicator:checked {
    background-color: #f59e0b;
    border-color: #d97706;
}

QProgressBar {
    background-color: #e2e8f0;
    border: 1px solid #cbd5e1;
    border-radius: 5px;
    text-align: center;
    color: #0f172a;
    font-size: 11px;
    font-weight: 700;
    min-height: 18px;
    max-height: 18px;
}

QProgressBar::chunk {
    background-color: #93c5fd;
    border-radius: 4px;
}

QProgressBar[state="completed"]::chunk {
    background-color: #6ee7b7;
}

QProgressBar[state="paused"]::chunk {
    background-color: #fcd34d;
}

QProgressBar[state="failed"]::chunk {
    background-color: #fca5a5;
}

QSplitter::handle {
    background-color: #e2e8f0;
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
    background: #f8fafc;
    width: 10px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #cbd5e1;
    min-height: 24px;
    border-radius: 5px;
}

QScrollBar::handle:vertical:hover {
    background: #94a3b8;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    background: #f8fafc;
    height: 10px;
    margin: 0px;
}

QScrollBar::handle:horizontal {
    background: #cbd5e1;
    min-width: 24px;
    border-radius: 5px;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

QStatusBar {
    background-color: #ffffff;
    color: #475569;
    border-top: 1px solid #dce1eb;
    font-size: 12px;
}

QMenu {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 5px;
}

QMenu::item {
    background-color: transparent;
    color: #0f172a;
    padding: 6px 26px 6px 12px;
    border-radius: 4px;
    margin: 1px 0px;
}

QMenu::item:selected {
    background-color: #2563eb;
    color: #ffffff;
}

QMenu::item:disabled {
    color: #94a3b8;
    background-color: transparent;
}

QMenu::separator {
    height: 1px;
    background-color: #e2e8f0;
    margin: 4px 6px;
}

QToolTip {
    background-color: #1e293b;
    color: #f9fafb;
    border: 1px solid #334155;
    border-radius: 4px;
    padding: 5px 8px;
}

QMessageBox {
    background-color: #ffffff;
    color: #0f172a;
}
"""
