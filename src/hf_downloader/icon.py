"""Runtime vector icon renderer (zero external asset file dependency at runtime)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap


def create_app_icon() -> QIcon:
    """Create a crisp multi-size vector QIcon representing HF Hub Downloader."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        pad = size * 0.06
        rect = QRectF(pad, pad, size - 2 * pad, size - 2 * pad)
        radius = size * 0.22

        # Warm gold-amber gradient background
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor("#fbbf24"))
        grad.setColorAt(1.0, QColor("#ea580c"))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawRoundedRect(rect, radius, radius)

        # Dark inner badge circle/plate at bottom-right or bold download arrow
        pen_width = max(1.6, size * 0.09)
        arrow_pen = QPen(QColor("#111827"), pen_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(arrow_pen)

        cx = size * 0.5
        top_y = size * 0.24
        mid_y = size * 0.60
        wing_dx = size * 0.20
        wing_y = size * 0.44

        # Vertical shaft
        painter.drawLine(QPointF(cx, top_y), QPointF(cx, mid_y))
        # Arrowhead wings
        path = QPainterPath()
        path.moveTo(cx - wing_dx, wing_y)
        path.lineTo(cx, mid_y)
        path.lineTo(cx + wing_dx, wing_y)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        # Tray bar at bottom
        tray_y = size * 0.75
        tray_dx = size * 0.25
        painter.drawLine(QPointF(cx - tray_dx, tray_y), QPointF(cx + tray_dx, tray_y))

        painter.end()
        icon.addPixmap(pixmap)

    return icon
