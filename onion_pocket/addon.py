"""Onion Pocket: your pads on your phone, over the home Wi-Fi. An Onion Board
add-on of kind "remote": it talks to the board only through the host it's created
with (host.py describes it; Onion Board's soundboard/ui/settings/remotehost.py is the real
one), and lives entirely in its card on Settings → Remote.

Off unless *Let phones on this Wi-Fi use it* is ticked. Then a control API server
(host.server: local-network peers only, wrong keys locked out) listens on this PC's
address on the home network and serves the phone page (page.py) at /. The phone
pairs by scanning a QR code (qr.py) of the link in lan.py.

Its settings (host.settings): `enabled`, `port`, and `token`, its own key, never the
Stream Deck one. The key is compared with secrets.compare_digest by the server and
never logged; *Forget phones* makes a new one. With a board that checks signed
requests the phone never sends the key, only a one-time signature made with it
(page.py). Plain HTTP: on a home network TLS
would mean a certificate warning on every phone. Someone on the same Wi-Fi who can
read that traffic could take the key and play or stop your sounds, so the card says
to use it at home, not on public Wi-Fi. The phone gets ACTIONS only. Besides the pads
and the queue that's the live speed, pitch and effects, who's listening, the radio, the
Voice tab (the voice changer, Say, the mic on / off and Hear what they hear), the Apps
tab's Send switches, voice combos, hotkeys on / off and saving the instant replay as a
sound (newer Onion Boards: the ones the board doesn't have are left out, and the page
hides their buttons). Never anything that reads or sends files.
"""
from __future__ import annotations

import logging
import sys
import threading

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QHBoxLayout, QLabel, QPushButton,
                               QSpinBox, QVBoxLayout, QWidget)

from . import lan, page, qr
from .cardparts import CodeBox, Ways, step, way

log = logging.getLogger(__name__)

DEFAULT_PORT = 7475
ACTIONS = ("status", "sounds", "categories", "play", "stop", "pause", "random", "last",
           "category", "volume", "live",
           # Onion Board 1.7.2 and newer
           "speed", "pitch", "effects", "reset", "mode",
           "stations", "radio", "radio_random", "radio_star", "radio_live", "radio_hear",
           "radio_volume",
           # Onion Board 1.9.24 and newer: the queue, the Voice tab, the mic, the replay
           "queue", "voice", "voices", "say", "mic", "hear", "replay",
           # Onion Board 2.5.0 and newer: the Apps tab, voice combos, hotkeys, the mic gate
           "apps", "app", "setups", "setup", "hotkeys", "mic_gate", "seek",
           # Onion Board newer than 2.15.0: the sounds only, not the radio and the voices
           "stop_sounds")
QR_PX = 208   # the pairing code's size on screen
AWAY_RETRY_MS = 15_000   # Tailscale often connects after Onion Board starts
TAILSCALE = "https://tailscale.com/download"


def offered(host) -> tuple[str, ...]:
    """ACTIONS this board has: an older one lacks the newer ones, and asking it for an
    action it doesn't know would stop the add-on loading at all."""
    have = set(getattr(host, "actions", ()) or ())
    return tuple(a for a in ACTIONS if a in have)


def signed(host) -> bool:
    """Whether the board checks signed requests (Onion Board 1.9.4 and newer), so the
    phone page never has to send the key itself."""
    return getattr(host, "signed_requests", False) is True


def create(host):
    return Pocket(host)


def qr_pixmap(text: str, px: int = QR_PX) -> QPixmap:
    """`text` as a QR code, black on white with the quiet zone the spec asks for,
    whatever the theme: phone cameras want that contrast."""
    m = qr.encode(text)
    n = len(m) + 8                                  # four light modules each side
    scale = max(1, px // n)
    pm = QPixmap(px, px)
    pm.fill(QColor("#ffffff"))
    p = QPainter(pm)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#000000"))
    off = (px - scale * n) // 2 + 4 * scale
    for y, row in enumerate(m):
        for x, dark in enumerate(row):
            if dark:
                p.drawRect(off + x * scale, off + y * scale, scale, scale)
    p.end()
    return pm


class _Relay(QObject):
    """Runs a function handed over from another thread on the UI thread."""
    call = Signal(object)
    changed = Signal()   # a server started or stopped with a card maybe open

    def __init__(self):
        super().__init__()
        self.call.connect(self._run)

    @Slot(object)
    def _run(self, fn):
        fn()


class Pocket:
    def __init__(self, host):
        self.host = host
        actions = offered(host)
        self.server = host.server(actions, page.page(
            signed(host), getattr(host, "app_version", ""), getattr(host, "api_version", 0),
            actions), "Onion Pocket")
        # off the Wi-Fi, over the user's own Tailscale: a second server on that network's
        # address, on an Onion Board that has one (host.away_address)
        self.away_server = host.server(actions, page.page(
            signed(host), getattr(host, "app_version", ""), getattr(host, "api_version", 0),
            actions), "Onion Pocket over Tailscale", away=True) if self.away_offered else None
        self._away_timer = QTimer()
        self._away_timer.setInterval(AWAY_RETRY_MS)
        self._away_timer.timeout.connect(self._retry_away)
        self._relay = _Relay()
        self.asking: threading.Thread | None = None   # waiting on Windows' admin prompt
        err = self.apply()
        if err:
            host.warn(f"Onion Pocket is off: {err}.")
        self.apply_away()

    # ------------------------------------------------------------------ settings
    @property
    def enabled(self) -> bool:
        return self.host.settings.get("enabled") is True

    @property
    def away_offered(self) -> bool:
        """Whether this Onion Board can let phones in over Tailscale."""
        return callable(getattr(self.host, "away_address", None))

    @property
    def away(self) -> bool:
        return self.away_offered and self.host.settings.get("away") is True

    @property
    def port(self) -> int:
        p = self.host.settings.get("port", DEFAULT_PORT)
        return p if isinstance(p, int) and not isinstance(p, bool) and 0 <= p <= 65535 \
            else DEFAULT_PORT

    @property
    def token(self) -> str:
        t = self.host.settings.get("token")
        return t if isinstance(t, str) else ""

    def _set(self, **values):
        self.host.settings.update(values)
        self.host.save()

    # ------------------------------------------------------------------ the server
    def apply(self, address: str | None = None) -> str:
        """Start or stop the server to match the settings. Returns an error ("" if
        fine). `address` is for the tests; otherwise this PC's on the network."""
        srv = self.server
        if not self.enabled:
            srv.stop()
            return ""
        if not self.token:
            self._set(token=self.host.new_token())
        address = address or lan.lan_address()
        if address is None:
            srv.stop()
            srv.error = "this PC isn't on a network: connect it to your Wi-Fi or router"
            return srv.error
        if (srv.running and srv.host == address and srv.port == self.port
                and srv.token == self.token):
            return ""
        srv.start(self.port, self.token, address)
        return srv.error

    def link(self) -> str:
        return lan.link(self.server.host, self.server.port, self.token)

    def apply_away(self) -> str:
        """Start or stop the Tailscale server to match the settings. The Wi-Fi one is left
        alone: either can be on without the other. While it's on it's looked at again now
        and then, as Tailscale can connect, or change address, later."""
        srv = self.away_server
        if srv is None:
            return ""
        if not self.away:
            self._away_timer.stop()
            srv.stop()
            srv.error = ""
            return ""
        self._away_timer.start()
        if not self.token:
            self._set(token=self.host.new_token())
        address = self.host.away_address()
        if (srv.running and srv.host == address and srv.port == self.port
                and srv.token == self.token):
            return ""
        srv.start(self.port, self.token, address)
        return srv.error

    def _retry_away(self):
        srv = self.away_server
        was = srv.running, srv.host
        self.apply_away()
        if (srv.running, srv.host) != was:
            self._relay.changed.emit()

    def away_link(self) -> str:
        return lan.link(self.away_server.host, self.away_server.port, self.token)

    def stop(self):
        self._away_timer.stop()
        self.server.stop()
        if self.away_server is not None:
            self.away_server.stop()

    # ------------------------------------------------------------------ the card
    def card(self, parent=None):
        """Onion Pocket's page: the two ways to connect a phone (over the Wi-Fi, or
        off it, over Tailscale), each with its own switch and QR code, then
        forgetting phones and, folded away, the firewall rule and the port."""
        h = self.host
        # Windows Firewall is the only one it knows: anywhere else there's no rule to
        # add, so no prompt, no button and no hint about Windows' settings. Asked of
        # sys.platform, not the host, whose allow_firewall answers False off Windows
        # (which would read as "the prompt was turned down").
        windows = sys.platform == "win32"
        card = QWidget(parent)
        page_v = QVBoxLayout(card)
        page_v.setContentsMargins(0, 0, 0, 0)
        page_v.setSpacing(12)
        title = QLabel("Your pads, on your phone")
        title.setObjectName("bigtitle")
        title.setWordWrap(True)
        intro = QLabel("Scan a code, tap a pad on the phone, and it plays here. iPhone or "
                       "Android, in the phone's browser.")
        intro.setObjectName("hint")
        intro.setWordWrap(True)
        head = QVBoxLayout()
        head.setSpacing(4)
        head.addWidget(title)
        head.addWidget(intro)
        page_v.addLayout(head)

        def copy_button() -> QPushButton:
            b = QPushButton("Copy the link")
            h.icon(b, "copy")
            b.setToolTip("The same link as the code, with the key in it: send it only to "
                         "your own phone")
            return b

        # on the same Wi-Fi
        home, hv = h.card("On your Wi-Fi", "Phone and PC on the same Wi-Fi. Nothing to install.")
        on = QCheckBox("Let phones on this Wi-Fi use it")
        on.setChecked(self.enabled)
        code = CodeBox(h, QR_PX)
        code.setAccessibleName("QR code to pair a phone")
        state = QLabel()
        state.setTextInteractionFlags(Qt.TextSelectableByMouse)
        copy = copy_button()
        way(h, home, hv, on, code, state, copy)

        # off the Wi-Fi, over Tailscale
        far = far_state = None
        if self.away_offered:
            far, fv = h.card("On mobile data (needs Tailscale)",
                             "For a phone off your Wi-Fi. Uses Tailscale, a separate "
                             "free app.")
            far_on = QCheckBox("Let my phone in with Tailscale")
            far_on.setChecked(self.away)
            far_code = CodeBox(h, QR_PX, away=True)
            far_code.setAccessibleName("QR code to pair a phone on mobile data, with Tailscale")
            steps = QWidget()
            sv = QVBoxLayout(steps)
            sv.setContentsMargins(0, 4, 0, 0)
            sv.setSpacing(8)
            for i, words in enumerate((
                    "Get Tailscale on this PC and on your phone.",
                    "Sign in to both with the same account.",
                    "Come back here: the code shows up by itself."), 1):
                sv.addLayout(step(i, words))
            get = QPushButton("Get Tailscale")
            get.setObjectName("primary")
            get.setToolTip("Opens tailscale.com in your browser")
            sv.addSpacing(4)
            get_row = h.button_row()
            get_row.addWidget(get)
            sv.addLayout(get_row)
            note = QLabel("Free for personal use. Made by Tailscale, not by us.")
            note.setObjectName("hint")
            note.setWordWrap(True)
            sv.addWidget(note)
            far_state = QLabel()
            far_state.setTextInteractionFlags(Qt.TextSelectableByMouse)
            far_copy = copy_button()
            way(h, far, fv, far_on, far_code, far_state, far_copy, steps)
        page_v.addWidget(Ways(home, far))

        # the rest: forgetting phones, and what's only needed when it won't connect
        more, mv = h.card("Your phones", "Anyone who gets a code or its link can do what your "
                          "phone can, like playing sounds or switching your mic on or off "
                          "(never hearing it). Keep them to yourself, and keep the Wi-Fi switch "
                          "off on public Wi-Fi.")
        btns = h.button_row()
        forget = QPushButton("Forget phones")
        forget.setToolTip("Make a new key: every paired phone has to scan the new code")
        btns.addWidget(forget)
        fold = QPushButton("Connection help")
        btns.addWidget(fold)
        mv.addLayout(btns)
        help_box = QWidget(more)
        side = QVBoxLayout(help_box)
        side.setContentsMargins(0, 4, 0, 0)
        side.setSpacing(8)
        hint = QLabel("Phone can't connect? Click <b>Let it through Windows Firewall</b>, "
                      "and in Windows Settings → Network &amp; internet → Wi-Fi, set this "
                      "network to <b>Private</b>." if windows else
                      "Phone can't connect? Check it's on the same Wi-Fi as this "
                      "computer, and that this computer's firewall lets in the port.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        side.addWidget(hint)
        # the card's from the start: a parentless button shown here flashed up on the
        # desktop as a little window of its own
        fw = QPushButton("Let it through Windows Firewall…", help_box)
        fw.setToolTip("Windows asks for permission once. The rule only lets in phones on "
                      "this network, only on a network Windows calls Private, and stops "
                      "Windows' own pop-up about this app")
        fw_row = h.button_row()
        fw_row.addWidget(fw)
        side.addLayout(fw_row)
        fw.setVisible(windows)
        prow = QHBoxLayout()
        prow.setSpacing(8)
        prow.addWidget(QLabel("Port"))
        port = QSpinBox()
        port.setRange(1024, 65535)
        port.setValue(self.port)
        port.setAccessibleName("Onion Pocket port")
        h.no_wheel(port)
        prow.addWidget(port)
        prow.addStretch(1)
        side.addLayout(prow)
        mv.addWidget(help_box)
        help_box.hide()

        def show_help(b: bool):
            help_box.setVisible(b)
            fold.setText("Hide the help" if b else "Connection help")
        fold.clicked.connect(lambda: show_help(help_box.isHidden()))
        page_v.addWidget(more)

        def say(label: QLabel, text: str, tone: str = ""):
            label.setText(text)
            if label.property("tone") != tone:
                label.setProperty("tone", tone)
                label.style().unpolish(label)
                label.style().polish(label)

        def refresh(err: str = ""):
            either = self.enabled or self.away
            forget.setEnabled(either)
            port.setEnabled(either)
            fw.setEnabled(self.enabled)
            live = self.enabled and not err and self.server.running
            code.setPixmap(qr_pixmap(self.link()) if live else QPixmap())
            copy.setVisible(live)
            if not self.enabled:
                say(state, "Off. Tick the box to get your code.")
            elif self.asking is not None:   # opened again while it's up
                say(state, "Windows will ask once so phones can reach Onion Board: "
                    "answer its prompt.")
            elif not live:
                say(state, f"Couldn't start: {err or self.server.error}", "warn")
            else:
                rule = lan.rule_state(self.port) if windows else "ok"
                if rule in ("missing", "stale", "blocked"):
                    show_help(True)   # what's needed to fix it, without looking
                text, tone = "On. Scan the code with your phone's camera.", "ok"
                if rule == "blocked":
                    tone = "warn"
                    text += (" Windows Firewall is blocking this app (its prompt was "
                             "cancelled once): in Windows Security → Firewall & "
                             "network protection → Allow an app through firewall, tick "
                             "Private next to it.")
                say(state, text, tone)
            if far is not None:
                refresh_away()

        def refresh_away():
            srv = self.away_server
            live = self.away and srv.running
            missing = self.away and not live and not h.away_address()
            far_code.setPixmap(qr_pixmap(self.away_link()) if live else QPixmap())
            far_code.setVisible(not missing)
            steps.setVisible(missing)
            far_copy.setVisible(live)
            if live:
                say(far_state, "On. Scan the code with Tailscale on.",
                    "ok")
            elif missing:
                say(far_state, "Waiting for Tailscale on this PC.", "warn")
            elif self.away:
                say(far_state, f"Couldn't start: {srv.error}", "warn")
            else:
                say(far_state, "Off. Tick the box to set it up with Tailscale.")

        def on_changed():
            try:
                refresh()
            except RuntimeError:   # the card is gone
                self._relay.changed.disconnect(on_changed)

        def settle():
            """Start or stop the server to match the settings, and show it (Settings
            may have been closed meanwhile: the server still follows)."""
            err = self.apply()
            self.apply_away()
            try:
                refresh(err)
            except RuntimeError:   # the card is gone
                pass

        def ask_firewall():
            """The rule, after one line saying why Windows is about to ask, then
            settle(). Windows' prompt is waited for on a thread: on the UI thread the
            whole of Onion Board froze ("Not responding") until it was answered, and a
            prompt left behind another window looked like a hang."""
            if not windows:
                settle()
                return
            if self.asking is not None:      # its prompt is already up
                return
            for label, used in ((state, self.enabled), (far_state, self.away)):
                if label is not None and used:
                    say(label, "Windows will ask once so phones can reach Onion Board: "
                        "answer its prompt.")

            def answered(ok: bool):
                self.asking = None
                try:
                    h.flash(fw, "✓ Allowed" if ok else "Not changed")
                except RuntimeError:   # the card is gone
                    pass
                settle()

            def run():
                ok = False
                try:
                    ok = lan.allow_firewall(self.port, host=h)
                except Exception:  # noqa: BLE001 - never leave the card waiting
                    log.warning("asking for the firewall rule failed", exc_info=True)
                finally:
                    self._relay.call.emit(lambda: answered(ok))
            self.asking = threading.Thread(target=run, daemon=True,
                                           name="onion-pocket-firewall")
            self.asking.start()

        def set_on(b: bool):
            self._set(enabled=b)
            # before the server listens on the network: with our rule in place first,
            # Windows has nothing to pop up about. It starts once the prompt's answered.
            if b and windows and (self.asking is not None or
                                  lan.rule_state(self.port) in ("missing", "stale")):
                ask_firewall()
                return
            refresh(self.apply())

        def set_port():
            if port.value() != self.port:
                self._set(port=port.value())
                self.apply_away()
                if windows and self.enabled and lan.rule_state(self.port) == "stale":
                    ask_firewall()   # the rule was for the old port: move it
                    return
                refresh(self.apply())

        def new_key():
            self._set(token=h.new_token())
            self.apply_away()   # its phones are forgotten too
            refresh(self.apply())
            h.flash(forget, "✓ Forgotten")

        def copy_link():
            QApplication.clipboard().setText(self.link())
            h.flash(copy, "✓ Copied")

        def set_away(b: bool):
            self._set(away=b)
            # Tailscale lets its own network in, but with no rule naming this app Windows
            # pops up its own question, and Cancel there would block this too
            if b and windows and (self.asking is not None or
                                  lan.rule_state(self.port) in ("missing", "stale")):
                ask_firewall()
                return
            self.apply_away()
            refresh()

        def copy_away():
            QApplication.clipboard().setText(self.away_link())
            h.flash(far_copy, "✓ Copied")

        def firewall():
            ask_firewall()

        on.toggled.connect(set_on)
        port.editingFinished.connect(set_port)
        forget.clicked.connect(new_key)
        copy.clicked.connect(copy_link)
        fw.clicked.connect(firewall)
        if far is not None:
            far_on.toggled.connect(set_away)
            far_copy.clicked.connect(copy_away)
            get.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(TAILSCALE)))
            card.pocket_away = far_on   # for the tests
        self._relay.changed.connect(on_changed)
        refresh()
        card.pocket_on = on   # for the tests
        return card
