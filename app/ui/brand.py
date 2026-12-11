"""Microphone and text caret mark shared by the Windows icon and tray states."""
from functools import lru_cache

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap


def render(size, state="brand", variant=0):
    image = QPixmap(size, size)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64, size / 64)
    brand = state == "brand"
    ink = QColor("#ffffff" if brand else "#149985" if state == "listening" else "#8393a6")
    p.setPen(Qt.NoPen)
    if brand:
        gradient = QLinearGradient(4, 4, 60, 60)
        gradient.setColorAt(0, QColor("#125581"))
        gradient.setColorAt(1, QColor("#083843" if not variant else "#413267"))
        p.setBrush(gradient)
        p.drawRoundedRect(QRectF(1, 1, 62, 62), 15, 15)
    p.setBrush(ink if brand or state == "listening" else Qt.NoBrush)
    p.setPen(QPen(ink, 3.5))
    p.drawRoundedRect(QRectF(22, 10, 20, 33), 10, 10)
    if brand or state == "listening":
        p.setPen(QPen(QColor("#174e65") if brand else QColor("#ffffff"), 3))
        p.drawLine(32, 18, 32, 32)
        p.drawLine(29, 18, 35, 18)
        p.drawLine(29, 32, 35, 32)
    accent = QColor("#68edcb" if not variant else "#cbc1ff") if brand else ink
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(accent, 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    arc = QPainterPath()
    arc.moveTo(15, 31)
    arc.cubicTo(15, 55, 49, 55, 49, 31)
    p.drawPath(arc)
    p.drawLine(32, 50, 32, 55)
    p.drawLine(25, 55, 39, 55)
    if state in ("listening", "transcribing", "error"):
        color = {"listening": "#2ed991", "transcribing": "#ffbb40", "error": "#f66064"}[state]
        p.setPen(QPen(QColor("#203040"), 2))
        p.setBrush(QColor(color))
        if state == "transcribing":
            p.drawRoundedRect(QRectF(43, 4, 16, 10), 3, 3)
        else:
            p.drawEllipse(QRectF(44, 3, 15, 15))
            if state == "error":
                p.drawLine(51, 6, 51, 11)
                p.drawPoint(51, 14)
    p.end()
    return image


@lru_cache(maxsize=8)
def tray_icon(state):
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 64):
        icon.addPixmap(render(size, state))
    return icon
