"""In-game overlay with the fort countdowns (Cotton themed; neutral blue look when a key is active).

Two ways to run it:
  in-process   Windows / X11: a frameless always-on-top tool window owned by the Fort timers tab.
  subprocess   Linux Wayland with LayerShellQt: `gyteam --fort-overlay` puts it on the wlr overlay
               layer (layer-shell must be set up before QApplication exists, so it needs its own process).
               The tab drives it over stdin: hide / show / reload / quit; its Scan button asks the tab
               over the local command socket.
"""
from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QSocketNotifier, Qt, QTimer
from PyQt6.QtGui import QFont, QPixmap
from PyQt6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QMenu, QProgressBar, QPushButton, QSizePolicy,
                             QVBoxLayout, QWidget)

from . import board as B
from . import ipc, layershell
from . import settings as S

APP_DIR = Path(__file__).resolve().parent.parent

COLORS = {"timer": "#f2eded", "ended": "#7d6a6f", "?": "#f0b54a", "unread": "#f0b54a",
          "unseen": "#7d6a6f", "empty": "#5a4a4f"}
STATE_TEXT = {"ended": "ended", "?": "<b>?</b>", "unread": "not read", "empty": "no fort", "unseen": "not scanned"}
LEGEND = ("Time left, counting down from the value read on the map (✎ = set by hand)\n"
          "? = the game hides this fort's end time\n"
          "not read = fort found but its timer was covered; Scan again")

# Cotton palette; the licensed look swaps these through _PLAIN (same mapping as the main window)
_STYLE = """
QWidget#panel {{ background: rgba(18,14,16,{a}); border: 1px solid #8a0020; border-radius: 8px; }}
QWidget#bar {{ background: rgba({bar},{a2}); border-top-left-radius: 7px; border-top-right-radius: 7px;
              border-bottom: 1px solid #8a0020; }}
QLabel {{ color: #f2eded; background: transparent; }}
QLabel#title {{ color: #ff4d6d; font-weight: 800; letter-spacing: 1px; }}
QLabel#sign {{ color: #c21a3f; font-style: italic; }}
QLabel#sub {{ color: #b5a5a9; }}
QPushButton {{ background: #2a1a1f; color: #f2eded; border: 1px solid #8a0020;
              border-radius: 4px; padding: 2px 8px; }}
QPushButton:hover {{ background: #5c0016; }}
QPushButton:disabled {{ color: #7d6a6f; }}
QPushButton#scan {{ background: #8a0020; border-color: #c21a3f; font-weight: 700; }}
QPushButton#scan:hover {{ background: #b0122f; }}
QMenu {{ background: #191315; color: #f2eded; border: 1px solid #8a0020; }}
QMenu::item:selected {{ background: #5c0016; }}
QToolTip {{ background: #191315; color: #f2eded; border: 1px solid #8a0020; }}
QLabel#hold {{ background: #f0b54a; color: #1a1208; font-weight: 800; border-radius: 4px; padding: 4px 8px; }}
QLabel#go {{ background: #2f9e5a; color: #ffffff; font-weight: 800; border-radius: 4px; padding: 4px 8px; }}
QLabel#fail {{ background: #a3263b; color: #ffffff; font-weight: 800; border-radius: 4px; padding: 4px 8px; }}
QProgressBar {{ background: #2a1a1f; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: #2f9e5a; border-radius: 3px; }}
"""
_PLAIN = {"#8a0020": "#2f6fd0", "#ff4d6d": "#7fb0ff", "#c21a3f": "#5a9bff", "#2a1a1f": "#26303d",
          "#5c0016": "#1f4a8f", "#b0122f": "#4b8bf0", "#191315": "#1a1e25", "#b5a5a9": "#a9b0bd",
          "#f2eded": "#e8ebf0", "#7d6a6f": "#6b7280", "#5a4a4f": "#4b5260"}


def is_cotton() -> bool:
    """Cotton branding unless a valid license key is active (same rule as the main window)."""
    try:
        from .. import license as lic
        return lic.current() is None
    except Exception:
        return True


def _plain(s: str) -> str:
    return re.sub(r"#[0-9a-fA-F]{6}", lambda m: _PLAIN.get(m.group(0).lower(), m.group(0)), s)


def style(alpha: float, cotton: bool = True) -> str:
    a = int(max(0.2, min(1.0, alpha)) * 255)
    s = _STYLE.format(a=a, a2=min(255, a + 20), bar="92,0,22" if cotton else "31,74,143")
    return s if cotton else _plain(s)


def color(c: str, cotton: bool = True) -> str:
    return c if cotton else _PLAIN.get(c, c)


def time_color(rem: float) -> str:
    if rem < 60:
        return "#ff5c5c"
    if rem < 180:
        return "#ffb347"
    return COLORS["timer"]


def board_html(rows, cotton=True) -> str:
    html = ["<table cellspacing=0 cellpadding=1>"]
    for r in rows:
        col = color(COLORS[r.state], cotton)
        if r.state == "timer":
            col = color(time_color(r.remaining), cotton)
            right = f"<b>{B.fmt_remaining(r.remaining)}</b>" + (" ✎" if r.manual else "")
        else:
            right = STATE_TEXT[r.state]
        html.append(
            f"<tr><td><font color='{col}'>{_esc(r.site)}</font>&nbsp;&nbsp;</td>"
            f"<td align=right><font color='{col}'>{right}</font></td></tr>")
    html.append("</table>")
    return "".join(html)


def _logo(size: int, cotton: bool) -> QPixmap:
    pm = QPixmap(str(APP_DIR / ("cotton.png" if cotton else "nwtb.png")))
    if pm.isNull():
        return pm
    return pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


class Overlay(QWidget):
    """host = the Fort timers tab (in-process) or None (subprocess, talks over stdin + socket)."""

    def __init__(self, host=None):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Fort timers overlay")
        self.host = host
        self.s = S.load()
        self.cotton = is_cotton()
        self.board = B.load_board()
        self._mtime = self._board_mtime()
        self.msg = ""
        self.lw = None
        self._drag = None
        self._hidden_for_capture = False

        self.panel = QWidget(self)
        self.panel.setObjectName("panel")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.panel)
        lay = QVBoxLayout(self.panel)
        lay.setContentsMargins(0, 0, 0, 8)
        lay.setSpacing(3)

        bar = QWidget()
        bar.setObjectName("bar")
        bar.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        top = QHBoxLayout(bar)
        top.setContentsMargins(8, 4, 6, 4)
        self.logo = QLabel()
        top.addWidget(self.logo)
        self.title = QLabel()
        self.title.setObjectName("title")
        self.title.setToolTip("Drag to move · right-click for options")
        top.addWidget(self.title, 1)
        self.scan_btn = QPushButton("Scan")
        self.scan_btn.setObjectName("scan")
        self.scan_btn.setToolTip("Open the world map (M) on the Node War area first.\n"
                                 "Reads every fort timer on screen once; then counts down.")
        self.scan_btn.clicked.connect(self.scan)
        top.addWidget(self.scan_btn)
        x = QPushButton("✕")
        x.setToolTip("Close the overlay (turn it back on in the Fort timers tab)")
        x.clicked.connect(self.close_overlay)
        top.addWidget(x)
        lay.addWidget(bar)

        body = QVBoxLayout()
        body.setContentsMargins(10, 0, 10, 0)
        body.setSpacing(3)
        self.phase = QLabel()              # scan banner: HOLD STILL / you can move / result
        self.phase.setWordWrap(True)
        self.phase.setMaximumWidth(420)
        self.phase.setVisible(False)
        body.addWidget(self.phase)
        self.pbar = QProgressBar()
        self.pbar.setTextVisible(False)
        self.pbar.setVisible(False)
        body.addWidget(self.pbar)
        self.table = QLabel()
        self.table.setTextFormat(Qt.TextFormat.RichText)
        self.table.setToolTip(LEGEND)
        body.addWidget(self.table)
        self.status = QLabel()
        self.status.setObjectName("sub")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setMaximumWidth(420)
        body.addWidget(self.status)
        self.sign = QLabel("✝ made by the lord and savior COTTON ✝")
        self.sign.setObjectName("sign")
        self.sign.setAlignment(Qt.AlignmentFlag.AlignRight)
        body.addWidget(self.sign)
        lay.addLayout(body)
        self.apply_settings()

        self.tick = QTimer(self)
        self.tick.timeout.connect(self.refresh)
        self.tick.start(500)

        if host is None:                      # subprocess: commands on stdin
            self._stdin_buf = b""
            self._stdin = QSocketNotifier(sys.stdin.fileno(), QSocketNotifier.Type.Read, self)
            self._stdin.activated.connect(self._on_stdin)
        self.refresh()

    # ---------------------------------------------------------- look / placement
    def apply_settings(self):
        self.cotton = is_cotton()
        self.setStyleSheet(style(float(self.s.get("opacity", 0.9)), self.cotton))
        f = QFont()
        f.setPointSize(int(self.s.get("font_pt", 10)))
        self.setFont(f)
        self.logo.setPixmap(_logo(int(self.s.get("font_pt", 10)) * 2 + 4, self.cotton))
        self.title.setText("COTTON · FORT TIMERS" if self.cotton else "Fort timers")
        self.sign.setVisible(self.cotton)
        if self.lw:
            layershell.place(self.lw, self.s["corner"], self.s["margin_x"], self.s["margin_y"])
        elif self.isVisible():
            self.place()

    def place(self):
        from .capture import game_monitor
        want = self.s.get("monitor") or game_monitor()
        screen = next((sc for sc in QApplication.screens() if sc.name() == want), None)
        self.winId()
        if screen is not None and self.windowHandle() is not None:
            self.windowHandle().setScreen(screen)
        if self.lw is None and self.host is None:
            self.lw = layershell.attach(self, self.s["corner"], self.s["margin_x"], self.s["margin_y"])
        if self.lw is None:
            geo = (screen or QApplication.primaryScreen()).geometry()
            self.adjustSize()
            left = self.s["corner"].endswith("left")
            top = self.s["corner"].startswith("top")
            self.move(geo.x() + self.s["margin_x"] if left else geo.right() - self.s["margin_x"] - self.width(),
                      geo.y() + self.s["margin_y"] if top else geo.bottom() - self.s["margin_y"] - self.height())

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag = (e.globalPosition().toPoint(), self.s["margin_x"], self.s["margin_y"])

    def mouseMoveEvent(self, e):
        if not self._drag:
            return
        p0, mx, my = self._drag
        d = e.globalPosition().toPoint() - p0
        sx = 1 if self.s["corner"].endswith("left") else -1
        sy = 1 if self.s["corner"].startswith("top") else -1
        self.s["margin_x"] = max(0, mx + sx * d.x())
        self.s["margin_y"] = max(0, my + sy * d.y())
        if self.lw:
            layershell.place(self.lw, self.s["corner"], self.s["margin_x"], self.s["margin_y"])
        else:
            self.move(self.pos() + d)
            self._drag = (e.globalPosition().toPoint(), self.s["margin_x"], self.s["margin_y"])

    def mouseReleaseEvent(self, e):
        if self._drag:
            self._drag = None
            S.update(margin_x=self.s["margin_x"], margin_y=self.s["margin_y"])

    def contextMenuEvent(self, e):
        m = QMenu(self)
        for c in ("top-left", "top-right", "bottom-left", "bottom-right"):
            a = m.addAction(f"Anchor {c}")
            a.setCheckable(True)
            a.setChecked(self.s["corner"] == c)
            a.triggered.connect(lambda _=False, c=c: self._set(corner=c))
        m.addSeparator()
        for pt in (9, 10, 12, 14):
            a = m.addAction(f"Text size {pt}")
            a.setCheckable(True)
            a.setChecked(int(self.s.get("font_pt", 10)) == pt)
            a.triggered.connect(lambda _=False, pt=pt: self._set(font_pt=pt))
        m.exec(e.globalPos())

    def _set(self, **kw):
        self.s = S.update(**kw)
        self.apply_settings()
        self.refresh()
        if self.host is not None:
            self.host.load_controls()

    # ---------------------------------------------------------- display
    @staticmethod
    def _board_mtime():
        try:
            return B.state_path().stat().st_mtime
        except OSError:
            return 0

    def refresh(self):
        mt = self._board_mtime()
        if mt != self._mtime:
            self._mtime = mt
            self.board = B.load_board()
        rows = B.rows(self.board, time.time())
        self.table.setText(board_html(rows, self.cotton) if rows else
                           f"<font color='{color('#b5a5a9', self.cotton)}'>Open the map (M) and press Scan</font>")
        self.status.setText(self.msg)            # only errors (scan failed, app not reachable)
        self.status.setVisible(bool(self.msg))
        self._fit()
        QTimer.singleShot(0, self._fit)        # again once Qt has re-measured the new text

    def _fit(self):
        """Shrink/grow to the content (adjustSize alone never shrinks a top-level window)."""
        self.panel.layout().activate()
        self.layout().activate()
        hint = self.sizeHint()
        if hint != self.size():
            if self.s["corner"].startswith("bottom") and self.lw is None and self.isVisible():
                self.move(self.x(), self.y() + self.height() - hint.height())
            self.resize(hint)

    def set_message(self, msg: str):
        """Errors only; normal scan results aren't shown in the overlay."""
        if msg and not re.search(r"fail|error|not found|not reachable|black", msg, re.I):
            msg = ""
        self.msg = msg
        self.refresh()
        if msg:
            QTimer.singleShot(10000, lambda: self.set_message("") if self.msg == msg else None)

    # ---------------------------------------------------------- scan banner
    def set_phase(self, kind: str, text: str = "", frac: float | None = None):
        """kind: hold (amber, don't move) | go (green, you can move; frac = read progress) | done | fail | ''."""
        self._phase_gen = getattr(self, "_phase_gen", 0) + 1
        if not kind:
            self.phase.setVisible(False)
            self.pbar.setVisible(False)
            self._fit()
            return
        name = {"hold": "hold", "go": "go", "done": "go", "fail": "fail"}[kind]
        self.phase.setObjectName(name)
        self.phase.style().unpolish(self.phase)
        self.phase.style().polish(self.phase)
        self.phase.setText(text or {"hold": "✋ HOLD STILL · capturing the map",
                                    "go": "✓ YOU CAN MOVE · reading forts…"}.get(kind, ""))
        self.phase.setVisible(True)
        if kind == "hold":
            self.pbar.setRange(0, 0)             # busy
            self.pbar.setVisible(True)
        elif kind == "go":
            self.pbar.setRange(0, 100)
            self.pbar.setValue(int(100 * (frac or 0)))
            self.pbar.setVisible(True)
        else:
            self.pbar.setVisible(False)
            gen = self._phase_gen
            QTimer.singleShot(4000 if kind == "done" else 8000,
                              lambda: self.set_phase("") if self._phase_gen == gen else None)
        self._fit()

    # ---------------------------------------------------------- control
    def hide_for_capture(self):
        if self.isVisible():
            self._hidden_for_capture = True
            self.hide()

    def show_after_capture(self):
        if self._hidden_for_capture:
            self._hidden_for_capture = False
            self.show()

    def scan(self):
        if self.host is not None:
            self.host.scan_game()
        else:
            ok = ipc.ask("scan")
            self.set_message("" if ok == "ok" else "app not reachable")

    def close_overlay(self):
        if self.host is not None:
            self.host.set_overlay(False)
        else:
            QApplication.quit()

    def _on_stdin(self):
        try:
            data = os.read(sys.stdin.fileno(), 4096)
        except OSError:
            data = b""
        if not data:                       # the app went away: close too
            self._stdin.setEnabled(False)
            QApplication.quit()
            return
        self._stdin_buf += data
        while b"\n" in self._stdin_buf:
            line, self._stdin_buf = self._stdin_buf.split(b"\n", 1)
            self.command(line.decode(errors="ignore").strip())

    def command(self, cmd: str) -> str:
        if cmd == "hide":
            self.hide_for_capture()
        elif cmd == "show":
            self.show_after_capture()
        elif cmd == "reload":
            self.s = S.load()
            self.apply_settings()
            self.refresh()
        elif cmd.startswith("msg "):
            self.set_message(cmd[4:])
        elif cmd.startswith("phase"):             # phase <kind> [<frac>] [| text]
            head, _, text = cmd.partition("|")
            parts = head.split()
            kind = parts[1] if len(parts) > 1 else ""
            frac = float(parts[2]) if len(parts) > 2 else None
            self.set_phase(kind, text.strip(), frac)
        elif cmd == "quit":
            QTimer.singleShot(0, QApplication.quit)
        else:
            return "?"
        return "ok"


def _esc(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def wants_subprocess() -> bool:
    """Wayland + LayerShellQt available: the overlay needs its own process."""
    return (sys.platform.startswith("linux") and bool(os.environ.get("WAYLAND_DISPLAY"))
            and not os.environ.get("NWTIMER_NO_LAYERSHELL") and layershell._load() is not None)


def main() -> int:
    """`gyteam --fort-overlay`: the layer-shell overlay process started by the Fort timers tab."""
    layershell.enable_layer_shell()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("gyteam-fort-overlay")
    app.setDesktopFileName("gyteam-fort-overlay")
    app.setQuitOnLastWindowClosed(False)
    w = Overlay(None)
    w.place()
    w.show()
    return app.exec()
