"""The pieces of Onion Pocket's page in Onion Board (addon.Pocket.card): the box a pairing
code sits in, with a picture of how it connects while it's off (scenes.py), and the row that
puts the two ways to connect side by side, or one above the other in a narrow window."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QBoxLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import scenes

NARROW = 600    # the row's width under which the two ways stack
_PLAIN = {"accent": "#7859f7"}


def colour(host, token: str, instead: QColor | None = None) -> QColor:
    """The board's theme colour (host.colour), or on one that can't say `instead`, or Dark's."""
    ask = getattr(host, "colour", None)
    c = QColor(ask(token)) if callable(ask) else QColor()
    return c if c.isValid() else QColor(instead or _PLAIN[token])


class CodeBox(QLabel):
    """A pairing code on its white rounded box; with no pixmap, a picture of the PC and
    the phone, as wide as the card."""

    def __init__(self, host, px: int, away: bool = False):
        super().__init__()
        self.host, self.away = host, away
        self.px = px
        self.setFixedHeight(px)
        self.setMinimumWidth(px)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pm: QPixmap = self.pixmap()
        code = not pm.isNull()
        left = (self.width() - self.px) // 2
        box = QRectF(left, 0, self.px, self.px) if code else QRectF(self.rect())
        box.adjust(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(box, 12, 12)
        if code:
            p.fillPath(path, QColor("#ffffff"))
            p.setClipPath(path)
            p.drawPixmap(left, 0, pm)
            p.setClipping(False)
            p.setPen(QPen(QColor(0, 0, 0, 28), 1))
            p.drawPath(path)
            return
        tint = colour(self.host, "accent")
        tint.setAlpha(26)
        p.fillPath(path, tint)
        p.setClipPath(path)
        accent = colour(self.host, "accent")
        scenes.paint(p, box, accent, colour(self.host, "accent_text", accent), self.away)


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
    col.addWidget(code)
    if steps is not None:
        col.addWidget(steps)
    col.addSpacing(4)
    state.setWordWrap(True)
    col.addWidget(state)
    buttons = host.button_row()
    buttons.addWidget(copy)
    col.addLayout(buttons)
    col.addStretch(1)
