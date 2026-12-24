"""The pieces of Onion Pocket's page in Onion Board (addon.Pocket.card): the box a pairing
code sits in, with a little phone of pads while it's off, and the row that puts the two
ways to connect side by side, or one above the other in a narrow window."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QBoxLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

NARROW = 600    # the row's width under which the two ways stack
_PLAIN = {"accent": "#7859f7", "border_hi": "#4d4d56", "bg": "#0f0f11"}
# the pads after the accent one: the same in every theme (a light theme's own green and
# amber are dark ones, for text)
PADS = ("#ff4d8d", "#13ce66", "#ffb020")


def colour(host, token: str) -> QColor:
    """The board's theme colour (host.colour), or Dark's on one that can't say."""
    ask = getattr(host, "colour", None)
    c = QColor(ask(token)) if callable(ask) else QColor()
    return c if c.isValid() else QColor(_PLAIN[token])


class CodeBox(QLabel):
    """A pairing code on its white rounded box; with no pixmap, a phone with its pads."""

    def __init__(self, host, px: int, away: bool = False):
        super().__init__()
        self.host, self.away = host, away
        self.setFixedSize(px, px)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(box, 12, 12)
        pm: QPixmap = self.pixmap()
        if not pm.isNull():
            p.fillPath(path, QColor("#ffffff"))
            p.setClipPath(path)
            p.drawPixmap(0, 0, pm)
            p.setClipping(False)
            p.setPen(QPen(QColor(0, 0, 0, 28), 1))
            p.drawPath(path)
            return
        tint = colour(self.host, "accent")
        tint.setAlpha(26)
        p.fillPath(path, tint)
        self._phone(p, box)

    def _phone(self, p: QPainter, box: QRectF):
        w, h = 78.0, 138.0
        body = QRectF(box.center().x() - w / 2, box.center().y() - h / 2, w, h)
        line = colour(self.host, "border_hi")
        # the waves it plays over: close by at home, further out away from home
        wave = colour(self.host, "accent")
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(3 if self.away else 2):
            wave.setAlpha(150 - i * 45)
            p.setPen(QPen(wave, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            r = 52.0 + i * 13
            arc = QRectF(box.center().x() - r, box.center().y() - r, 2 * r, 2 * r)
            p.drawArc(arc, -28 * 16, 56 * 16)
            p.drawArc(arc, 152 * 16, 56 * 16)
        p.setPen(QPen(line, 2))
        p.setBrush(colour(self.host, "bg"))
        p.drawRoundedRect(body, 13, 13)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(line)
        p.drawRoundedRect(QRectF(body.center().x() - 9, body.top() + 7, 18, 3), 1.5, 1.5)
        main = colour(self.host, "accent")
        pink, green, amber = (QColor(c) for c in PADS)
        pads = (main, pink, green, amber, pink, main, amber, green)
        side, gap = 25.0, 6.0
        x0, y0 = body.center().x() - side - gap / 2, body.top() + 17
        high = (h - 17 - 9 - 3 * gap) / 4
        for i, pad in enumerate(pads):
            p.setBrush(pad)
            p.drawRoundedRect(QRectF(x0 + (i % 2) * (side + gap), y0 + (i // 2) * (high + gap),
                                     side, high), 6, 6)


class Ways(QWidget):
    """The ways to connect next to each other with "or" between them; stacked when
    there's no room for both."""

    def __init__(self, first: QWidget, second: QWidget | None):
        super().__init__()
        self.row = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(8)
        self.row.addWidget(first, 1)
        if second is not None:
            word = QLabel("or")
            word.setObjectName("section")
            word.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.row.addWidget(word, 0, Qt.AlignmentFlag.AlignCenter)
            self.row.addWidget(second, 1)

    def minimumSizeHint(self) -> QSize:   # so a narrow window can get here and stack it
        return QSize(min(260, super().minimumSizeHint().width()),
                     super().minimumSizeHint().height())

    def resizeEvent(self, ev):
        self.row.setDirection(QBoxLayout.Direction.TopToBottom if ev.size().width() < NARROW
                              else QBoxLayout.Direction.LeftToRight)
        super().resizeEvent(ev)


def step(number: int, text: str) -> QHBoxLayout:
    """One numbered line of the set-up."""
    line = QHBoxLayout()
    line.setSpacing(8)
    n = QLabel(f"{number}.")
    n.setFixedWidth(16)
    line.addWidget(n, 0, Qt.AlignmentFlag.AlignTop)
    words = QLabel(text)
    words.setWordWrap(True)
    line.addWidget(words, 1)
    return line


def way(host, card: QWidget, col: QVBoxLayout, switch: QWidget, code: CodeBox,
        state: QLabel, copy: QWidget, steps: QWidget | None = None):
    """Lay out one way to connect: its switch, its code (or the steps to get there), how
    it's doing, and the link."""
    col.addWidget(switch)
    col.addSpacing(4)
    col.addWidget(code, 0, Qt.AlignmentFlag.AlignHCenter)
    if steps is not None:
        col.addWidget(steps)
    col.addSpacing(4)
    state.setWordWrap(True)
    col.addWidget(state)
    buttons = host.button_row()
    buttons.addWidget(copy)
    col.addLayout(buttons)
    col.addStretch(1)
