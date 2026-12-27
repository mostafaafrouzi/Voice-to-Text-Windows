"""App mark and the tray status tiles."""
from functools import lru_cache

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap


# Tile colour and glyph per tray state. The glyph changes as well, so colour is never the only cue.
TILES = {
    "idle": "#5d6b7e",
    "listening": "#12a150",
    "transcribing": "#d98200",
    "error": "#d93a3f",
}


def render(size, state="brand"):
    image = QPixmap(size, size)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64, size / 64)
    if state == "brand":
        _draw_brand(p)
    else:
        _draw_status(p, state if state in TILES else "idle")
    p.end()
    return image


def _draw_status(p, state):
    """Solid tile on a 4-unit grid, so edges stay sharp at the 16 px tray size."""
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(TILES[state]))
    p.drawRoundedRect(QRectF(0, 0, 64, 64), 14, 14)
    p.setBrush(QColor("#ffffff"))
    if state == "listening":  # Sound wave: speech is being captured.
        bars = [(12, 20, 8, 24), (28, 8, 8, 48), (44, 16, 8, 32)]
    elif state == "transcribing":  # Ellipsis: finishing the text.
        for x in (8, 26, 44):
            p.drawEllipse(QRectF(x, 26, 12, 12))
        return
    elif state == "error":
        bars = [(28, 12, 8, 24), (28, 44, 8, 8)]
    else:  # Quiet voice beside a text cursor: ready to turn speech into text.
        bars = [(8, 24, 4, 16), (16, 16, 4, 32), (40, 12, 4, 40), (32, 8, 20, 4), (32, 52, 20, 4)]
    for bar in bars:
        p.drawRoundedRect(QRectF(*bar), 2, 2)


def _draw_brand(p):
    gradient = QLinearGradient(4, 4, 60, 60)
    gradient.setColorAt(0, QColor("#125581"))
    gradient.setColorAt(1, QColor("#083843"))
    p.setPen(Qt.NoPen)
    p.setBrush(gradient)
    p.drawRoundedRect(QRectF(1, 1, 62, 62), 15, 15)
    ink = QColor("#ffffff")
    p.setBrush(ink)
    p.setPen(QPen(ink, 3.5))
    p.drawRoundedRect(QRectF(22, 10, 20, 33), 10, 10)
    p.setPen(QPen(QColor("#174e65"), 3))
    p.drawLine(32, 18, 32, 32)
    p.drawLine(29, 18, 35, 18)
    p.drawLine(29, 32, 35, 32)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#68edcb"), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    arc = QPainterPath()
    arc.moveTo(15, 31)
    arc.cubicTo(15, 55, 49, 55, 49, 31)
    p.drawPath(arc)
    p.drawLine(32, 50, 32, 55)
    p.drawLine(25, 55, 39, 55)


@lru_cache(maxsize=8)
def tray_icon(state):
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 64):
        icon.addPixmap(render(size, state))
    return icon
