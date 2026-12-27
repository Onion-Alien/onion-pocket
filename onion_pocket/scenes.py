"""The pictures on Onion Pocket's page while a way to connect is off, drawn in code (the
repo ships no image files): your PC and your phone with the same pads, one of them just
tapped. On the Wi-Fi they stand side by side; on mobile data the tap goes through
Tailscale, shown by its own mark in its own colours, only to say which app is meant."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

SIZE = (300.0, 208.0)    # what a scene is drawn in; paint() scales it to fit
# the devices look the same in every theme, like photos of them would
_CASE, _EDGE, _SCREEN, _BAR = "#2a2c37", "#7b7f92", "#15161d", "#3a3d4b"
_PADS = ("#ff4d8d", "#13ce66", "#ffb020", "#38b6ff")
_TAPPED = 2              # the pad that's lit on the phone and on the PC


def paint(p: QPainter, box: QRectF, accent: QColor, mark: QColor, away: bool):
    """Draw a scene in the middle of `box`, no bigger than SIZE. `mark` is the accent as
    it reads on the card: the signal, the notes and the dots."""
    p.save()
    k = min(1.0, box.width() / SIZE[0], box.height() / SIZE[1])
    p.translate(box.center())
    p.scale(k, k)
    p.translate(-SIZE[0] / 2, -SIZE[1] / 2)
    (_mobile if away else _wifi)(p, accent, mark)
    p.restore()


def _wifi(p: QPainter, accent: QColor, mark: QColor):
    _glow(p, QPointF(150, 104), 130, accent)
    _shadow(p, QRectF(48, 176, 206, 14))
    _pc(p, QRectF(36, 40, 172, 108), accent, 4, 3)
    _notes(p, QPointF(20, 56), mark)
    _signal(p, QPointF(229, 54), mark)
    _phone(p, QRectF(198, 66, 62, 118), accent, 6)


def _mobile(p: QPainter, accent: QColor, mark: QColor):
    _glow(p, QPointF(150, 100), 130, accent)
    _shadow(p, QRectF(24, 178, 74, 11))
    _shadow(p, QRectF(186, 166, 90, 10))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(mark)
    for x in (97.5, 102.5, 107.5, 162.5, 167.5, 172.5):   # phone, Tailscale, PC
        p.drawEllipse(QPointF(x, 104), 1.6, 1.6)
    _bars(p, QPointF(61, 48), mark)
    _phone(p, QRectF(30, 62, 62, 118), accent, 0)
    _pc(p, QRectF(178, 64, 108, 78), accent, 3, 2)
    _tailscale(p, QRectF(113, 82, 44, 44))


# ---------------------------------------------------------------------- the devices
def _pc(p: QPainter, r: QRectF, accent: QColor, cols: int, rows: int):
    """A monitor with Onion Board on it: its side menu and its pads."""
    foot = r.width() * 0.17
    mid = r.center().x()
    p.setPen(QPen(QColor(_EDGE), 1.2))
    p.setBrush(QColor(_CASE))
    p.drawRect(QRectF(mid - foot / 2, r.bottom() - 2, foot, 20))
    p.drawRoundedRect(QRectF(mid - foot * 1.3, r.bottom() + 17, foot * 2.6, 6), 3, 3)
    p.drawRoundedRect(r, 8, 8)
    screen = r.adjusted(5, 5, -5, -5)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(_SCREEN))
    p.drawRoundedRect(screen, 4, 4)
    menu = 18.0
    p.setBrush(QColor(_BAR))
    for i in range(rows + 1):
        if i == 0:
            p.setBrush(_on_dark(accent))
        p.drawRoundedRect(QRectF(screen.left() + 6, screen.top() + 8 + i * 13, 9, 5), 2.5, 2.5)
        p.setBrush(QColor(_BAR))
    top = QRectF(screen.left() + menu + 4, screen.top() + 7, screen.width() - menu - 11, 8)
    p.drawRoundedRect(top, 4, 4)
    _pads(p, QRectF(top.left(), top.bottom() + 6, top.width(),
                    screen.bottom() - top.bottom() - 13), cols, rows, accent, 5)


def _phone(p: QPainter, r: QRectF, accent: QColor, tilt: float):
    """A phone with the same pads, one just tapped."""
    p.save()
    p.translate(r.center())
    p.rotate(tilt)
    r = QRectF(-r.width() / 2, -r.height() / 2, r.width(), r.height())
    p.setPen(QPen(QColor(_EDGE), 1.4))
    p.setBrush(QColor(_CASE))
    p.drawRoundedRect(r, 12, 12)
    screen = r.adjusted(4, 4, -4, -4)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(_SCREEN))
    p.drawRoundedRect(screen, 9, 9)
    p.setBrush(QColor(_BAR))
    p.drawRoundedRect(QRectF(-8, screen.top() + 4, 16, 4), 2, 2)
    p.drawRoundedRect(QRectF(-10, screen.bottom() - 5, 20, 2.4), 1.2, 1.2)
    area = QRectF(screen.left() + 5, screen.top() + 14, screen.width() - 10,
                  screen.height() - 14 - 11)
    tapped = _pads(p, area, 2, 4, accent, 5)
    # the fingertip's ripple on the pad
    p.setBrush(QColor(255, 255, 255, 235))
    p.drawEllipse(tapped.center(), 3.6, 3.6)
    p.setBrush(Qt.BrushStyle.NoBrush)
    for radius, alpha in ((7.0, 220), (10.0, 120)):
        p.setPen(QPen(QColor(255, 255, 255, alpha), 1.6))
        p.drawEllipse(tapped.center(), radius, radius)
    p.restore()


def _pads(p: QPainter, area: QRectF, cols: int, rows: int, accent: QColor,
          gap: float) -> QRectF:
    """A grid of pads; the tapped one is ringed. Where that one is."""
    w = (area.width() - (cols - 1) * gap) / cols
    h = (area.height() - (rows - 1) * gap) / rows
    colours = (_on_dark(accent), *(QColor(c) for c in _PADS))
    tapped = QRectF()
    for i in range(cols * rows):
        pad = QRectF(area.left() + (i % cols) * (w + gap), area.top() + (i // cols) * (h + gap),
                     w, h)
        c = colours[i % len(colours)]
        shade = QLinearGradient(pad.topLeft(), pad.bottomLeft())
        shade.setColorAt(0, c.lighter(112))
        shade.setColorAt(1, c.darker(112))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(shade)
        p.drawRoundedRect(pad, 4, 4)
        if i == _TAPPED:
            tapped = pad
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#ffffff"), 1.8))
    p.drawRoundedRect(tapped.adjusted(-1, -1, 1, 1), 5, 5)
    p.setPen(Qt.PenStyle.NoPen)
    return tapped


# ------------------------------------------------------------------- the small marks
def _signal(p: QPainter, foot: QPointF, accent: QColor):
    """The Wi-Fi sign, standing on `foot`."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(accent)
    p.drawEllipse(foot - QPointF(0, 3), 3.2, 3.2)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(accent, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for r in (11.0, 19.0, 27.0):
        p.drawArc(QRectF(foot.x() - r, foot.y() - 3 - r, 2 * r, 2 * r), 47 * 16, 86 * 16)


def _bars(p: QPainter, foot: QPointF, accent: QColor):
    """A phone's mobile signal, standing on `foot`."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(accent)
    for i in range(4):
        high = 8.0 + i * 6
        p.drawRoundedRect(QRectF(foot.x() - 16.5 + i * 9, foot.y() - high, 6, high), 2, 2)


def _notes(p: QPainter, at: QPointF, accent: QColor):
    """Two notes: the sound comes out of the PC."""
    for dx, dy, k in ((0, 0, 1.0), (-4, 44, 0.75)):
        p.save()
        p.translate(at.x() + dx, at.y() + dy)
        p.scale(k, k)
        p.rotate(-8)
        p.setPen(QPen(accent, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        flag = QPainterPath(QPointF(4, 6))
        flag.lineTo(4, -14)
        flag.quadTo(6, -7, 11, -5)
        p.drawPath(flag)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(accent)
        p.drawEllipse(QPointF(0, 7), 5, 3.9)
        p.restore()


def _tailscale(p: QPainter, r: QRectF):
    """Tailscale's mark as they draw it (nine dots, a T of them solid), on a white tile.
    Don't recolour it."""
    p.setPen(Qt.PenStyle.NoPen)
    for grow, alpha in ((3, 14), (1.5, 26)):
        p.setBrush(QColor(0, 0, 0, alpha))
        p.drawRoundedRect(r.adjusted(-grow, 2 - grow, grow, 2 + grow), 12 + grow, 12 + grow)
    p.setBrush(QColor("#ffffff"))
    p.drawRoundedRect(r, 12, 12)
    step = r.width() * 0.25
    for row in range(3):
        for col in range(3):
            c = QColor("#141414")
            c.setAlphaF(1.0 if row == 1 or (row, col) == (2, 1) else 0.2)
            p.setBrush(c)
            p.drawEllipse(r.center() + QPointF((col - 1) * step, (row - 1) * step),
                          step / 3, step / 3)


def _glow(p: QPainter, at: QPointF, radius: float, accent: QColor):
    g = QRadialGradient(at, radius)
    near, far = QColor(accent), QColor(accent)
    near.setAlpha(46)
    far.setAlpha(0)
    g.setColorAt(0, near)
    g.setColorAt(1, far)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawEllipse(at, radius, radius)


def _shadow(p: QPainter, r: QRectF):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 45))
    p.drawEllipse(r)


def _on_dark(c: QColor) -> QColor:
    """The theme's accent, light enough to see on a device's dark screen."""
    hue, sat, light, _a = c.getHslF()
    return c if light >= 0.45 else QColor.fromHslF(max(hue, 0.0), sat, 0.55)
