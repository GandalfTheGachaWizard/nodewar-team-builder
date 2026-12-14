"""Fort timers tab: scan the world map once, then count every fort down (in the tab and/or the overlay).

Adapted from the standalone BDO Node War Timer app. The tab owns the local command socket, so a hotkey
bound to `gyteam fort-scan` (or the overlay's Scan button) makes the running app scan.
"""
from __future__ import annotations

import os
import re
import sys
import threading
import time
from pathlib import Path

from PyQt6.QtCore import QObject, QProcess, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QBrush, QColor, QFont
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QGridLayout,
                             QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QMenu, QMessageBox,
                             QPushButton, QSlider, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout,
                             QWidget)

from . import board as B
from . import ipc, scanner
from . import settings as S
from .overlay import COLORS, LEGEND, Overlay, color, is_cotton, time_color, wants_subprocess

APP_DIR = Path(__file__).resolve().parent.parent          # .../gyteam
STATE_TEXT = {"timer": "", "ended": "ended", "?": "? no timer", "unread": "timer not read",
              "empty": "no fort", "unseen": "not scanned"}
COLS = ["Node", "Time left"]


def parse_duration(text: str) -> int | None:
    """'7:25', '7m25s', '7m', '445' -> seconds."""
    t = text.strip().lower().replace(" ", "")
    if not t:
        return None
    m = re.fullmatch(r"(\d{1,2}):(\d{1,2})", t)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    m = re.fullmatch(r"(?:(\d{1,2})m)?(?:(\d{1,2})s)?", t)
    if m and (m.group(1) or m.group(2)):
        return int(m.group(1) or 0) * 60 + int(m.group(2) or 0)
    if t.isdigit():
        return int(t)
    return None


def overlay_command() -> tuple[str, list[str]]:
    if getattr(sys, "frozen", False):
        return sys.executable, ["--fort-overlay"]
    return sys.executable, ["-m", "gyteam", "--fort-overlay"]


class _Bridge(QObject):
    captured = pyqtSignal()
    done = pyqtSignal(object, str)


class FortTab(QWidget):
    def __init__(self, main=None, logo=None):
        super().__init__()
        self.main = main
        self.s = S.load()
        self.board = B.load_board()
        self._mtime = self._board_mtime()
        self._sig = None
        self.busy = False
        self.msg = ""
        self.proc: QProcess | None = None
        self.ov: Overlay | None = None
        self._stopping_overlay = False

        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        if logo is not None:
            top.addWidget(logo)
        lab = QLabel("Fort timers")
        lab.setStyleSheet("font-size:12pt;font-weight:700")
        top.addWidget(lab)
        self.scan_btn = QPushButton("⌖ Scan game")
        self.scan_btn.setObjectName("accent")
        self.scan_btn.setToolTip("In game: open the world map (M) on the Node War area, zoom in until\n"
                                 "the fort labels show, then click. Reads every timer on screen once.\n"
                                 "Hotkey: bind the command  gyteam fort-scan  to a key.")
        self.scan_btn.clicked.connect(self.scan_game)
        top.addWidget(self.scan_btn)
        b = QPushButton("Scan screenshot…")
        b.setToolTip("Read a saved screenshot instead of the live game.\n"
                     "Recent files count from when the file was saved.")
        b.clicked.connect(self.scan_file)
        top.addWidget(b)
        top.addStretch(1)
        b = QPushButton("Clear")
        b.setToolTip("Forget all forts (start of a new war)")
        b.clicked.connect(lambda: self.clear(confirm=True))
        top.addWidget(b)
        lay.addLayout(top)

        self.summary = QLabel()
        self.summary.setStyleSheet("font-weight:600;font-size:11pt")
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._row_menu)
        self.table.doubleClicked.connect(lambda idx: self._edit_timer(idx.row()))
        self.table.setToolTip(LEGEND + "\n\nRight-click a row to set or fix its timer by hand.")
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        big = QFont()
        big.setPointSize(12)
        self.table.setFont(big)
        self.table.setMaximumWidth(560)
        self.table.setMinimumWidth(380)
        self.table.horizontalHeader().setMinimumSectionSize(110)
        lay.addWidget(self.table, 1, Qt.AlignmentFlag.AlignLeft)
        self.hidden_note = QLabel("Timers are hidden in this tab (overlay only). "
                                  "Tick “Show timers in this tab” to list them here.")
        self.hidden_note.setObjectName("muted")
        self.hidden_note.setWordWrap(True)
        lay.addWidget(self.hidden_note)

        box = QGroupBox("Display")
        g = QGridLayout(box)
        self.cb_overlay = QCheckBox("Show in-game overlay")
        self.cb_overlay.setToolTip("A small always-on-top list over the game (Borderless/Windowed mode).\n"
                                   "It is hidden for the split second of each screenshot.")
        self.cb_overlay.toggled.connect(self.set_overlay)
        self.cb_inapp = QCheckBox("Show timers in this tab")
        self.cb_inapp.toggled.connect(self._toggle_inapp)
        self.corner = QComboBox()
        self.corner.addItems(["top-left", "top-right", "bottom-left", "bottom-right"])
        self.corner.currentTextChanged.connect(lambda v: self._overlay_opt(corner=v))
        self.font_pt = QSpinBox()
        self.font_pt.setRange(8, 20)
        self.font_pt.valueChanged.connect(lambda v: self._overlay_opt(font_pt=v))
        self.opacity = QSlider(Qt.Orientation.Horizontal)
        self.opacity.setRange(20, 100)
        self.opacity.setToolTip("Overlay background opacity")
        self.opacity.valueChanged.connect(lambda v: self._overlay_opt(opacity=v / 100))
        self.cb_hide_empty = QCheckBox("Overlay: only forts")
        self.cb_hide_empty.setToolTip("Hide 'no fort' and 'not scanned' rows in the overlay")
        self.cb_hide_empty.toggled.connect(lambda v: self._overlay_opt(overlay_hide_empty=v))
        hint = QLabel("Drag the overlay by its title bar to move it; right-click it for corner and text size. "
                      "The game must be in Borderless or Windowed mode for the overlay and live scans.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        self.corner.setMaximumWidth(170)
        self.font_pt.setMaximumWidth(80)
        self.opacity.setMaximumWidth(220)
        g.setColumnStretch(4, 1)
        for w, r, c, rs, cs in [(self.cb_overlay, 0, 0, 1, 2), (self.cb_inapp, 0, 2, 1, 2),
                                (QLabel("Overlay corner"), 1, 0, 1, 1), (self.corner, 1, 1, 1, 1),
                                (QLabel("Text size"), 1, 2, 1, 1), (self.font_pt, 1, 3, 1, 1),
                                (QLabel("Overlay background"), 2, 0, 1, 1), (self.opacity, 2, 1, 1, 1),
                                (self.cb_hide_empty, 2, 2, 1, 2), (hint, 3, 0, 1, 4)]:
            g.addWidget(w, r, c, rs, cs)
        lay.addWidget(box)

        self.status = QLabel()
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        lay.addWidget(self.status)

        self.load_controls()
        self.bridge = _Bridge()
        self.bridge.captured.connect(self._after_capture)
        self.bridge.done.connect(self._scan_done)
        self.server = ipc.make_server(self, "app", self._on_command)
        self.tick = QTimer(self)
        self.tick.timeout.connect(self.refresh)
        self.tick.start(500)
        self.refresh()
        if self.s.get("show_overlay"):
            QTimer.singleShot(0, self._start_overlay)

    # ---------------------------------------------------------- options
    def load_controls(self):
        self.s = S.load()
        ws = (self.cb_overlay, self.cb_inapp, self.corner, self.font_pt, self.opacity, self.cb_hide_empty)
        for w in ws:
            w.blockSignals(True)
        self.cb_overlay.setChecked(bool(self.s.get("show_overlay")))
        self.cb_inapp.setChecked(bool(self.s.get("show_in_app")))
        self.corner.setCurrentText(self.s.get("corner", "top-left"))
        self.font_pt.setValue(int(self.s.get("font_pt", 10)))
        self.opacity.setValue(int(float(self.s.get("opacity", 0.9)) * 100))
        self.cb_hide_empty.setChecked(bool(self.s.get("overlay_hide_empty")))
        for w in ws:
            w.blockSignals(False)
        self._apply_inapp()

    def set_overlay(self, on: bool):
        self.s = S.update(show_overlay=on)
        if self.cb_overlay.isChecked() != on:
            self.cb_overlay.blockSignals(True)
            self.cb_overlay.setChecked(on)
            self.cb_overlay.blockSignals(False)
        if on:
            self._start_overlay()
        else:
            self._stop_overlay()

    def _toggle_inapp(self, on: bool):
        self.s = S.update(show_in_app=on)
        self._apply_inapp()

    def _apply_inapp(self):
        on = bool(self.s.get("show_in_app"))
        self.table.setVisible(on)
        self.hidden_note.setVisible(not on)

    def _overlay_opt(self, **kw):
        self.s = S.update(**kw)
        self._send("reload")

    def rebrand(self):
        """License key added/removed: re-theme the overlay."""
        self._send("reload")

    # ---------------------------------------------------------- overlay
    def _start_overlay(self):
        if wants_subprocess():
            if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
                return
            self.proc = QProcess(self)
            self.proc.setWorkingDirectory(str(APP_DIR.parent))
            self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedChannels)
            self.proc.finished.connect(self._overlay_finished)
            self._stopping_overlay = False
            exe, args = overlay_command()
            self.proc.start(exe, args)
            return
        if self.ov is None:
            self.ov = Overlay(host=self)
        self.ov.place()
        self.ov.show()

    def _stop_overlay(self):
        if self.ov is not None:
            self.ov.hide()
            self.ov.deleteLater()
            self.ov = None
        if not self.proc:
            return
        self._stopping_overlay = True
        if self.proc.state() != QProcess.ProcessState.NotRunning:
            self._send("quit")
            self.proc.closeWriteChannel()
            if not self.proc.waitForFinished(1500):
                self.proc.kill()
                self.proc.waitForFinished(500)
        self.proc = None

    def _overlay_finished(self, *_):
        if not self._stopping_overlay:          # closed from its own ✕ (or crashed)
            self.proc = None
            self.set_overlay(False)

    def _send(self, cmd: str):
        if self.ov is not None:
            self.ov.command(cmd)
        elif self.proc and self.proc.state() == QProcess.ProcessState.Running:
            self.proc.write(cmd.encode() + b"\n")

    def shutdown(self):
        self._stop_overlay()

    # ---------------------------------------------------------- commands (socket / hotkey)
    def _on_command(self, cmd: str) -> str:
        if cmd == "scan":
            self.scan_game()
        elif cmd == "clear":
            self.clear(confirm=False)
        elif cmd == "raise":
            w = self.window()
            w.show()
            w.raise_()
            w.activateWindow()
        else:
            return "?"
        return "ok"

    # ---------------------------------------------------------- scanning
    def scan_game(self):
        if self.busy:
            return
        self._busy(True, "scanning…")
        overlay_on = self.ov is not None or self.proc is not None
        self._send("hide")             # keep the overlay out of the screenshot
        QTimer.singleShot(250 if overlay_on else 0,
                          lambda: threading.Thread(target=self._worker, daemon=True).start())

    def _worker(self):
        from .capture import capture_game, window_overlaps_game
        from .reader import read_frame
        try:
            img, desc, t_cap = capture_game()
            self.bridge.captured.emit()
            t1 = time.time()
            res = read_frame(img)
            out = scanner.Outcome(res, t_cap, time.time() - t1, desc)
            try:
                if window_overlaps_game():
                    out.notes.append("warning: the app window covers part of the game and was in the "
                                     "screenshot; move it to another monitor")
            except Exception:
                pass
            b = scanner.apply(out)
            self.bridge.done.emit(b, out.text())
        except Exception as e:  # noqa: BLE001
            self.bridge.captured.emit()
            self.bridge.done.emit(None, f"scan failed: {e}")

    def scan_file(self):
        if self.busy:
            return
        start = str(Path.home() / "Pictures")
        path, _ = QFileDialog.getOpenFileName(self, "Screenshot of the world map", start,
                                              "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        self._busy(True, f"reading {os.path.basename(path)}…")

        def work():
            try:
                out = scanner.scan_image(path)
                self.bridge.done.emit(scanner.apply(out), out.text())
            except Exception as e:  # noqa: BLE001
                self.bridge.done.emit(None, f"scan failed: {e}")
        threading.Thread(target=work, daemon=True).start()

    def _after_capture(self):
        self._send("show")

    def _scan_done(self, b, msg):
        if b is not None:
            self.board = b
            self._mtime = self._board_mtime()
            self._sig = None
            self._send("msg " + msg.split("\n")[0])
            msg = "\n".join(msg.split("\n")[1:])      # counts are in the "Last scan" line
        else:
            self._send("msg " + msg)
        self._busy(False, msg)
        if self.main is not None and b is not None:
            self.main.status.showMessage("Fort timers: " + ("; ".join(B.summary(b)) or "no forts found"), 8000)

    def _busy(self, on: bool, msg: str):
        self.busy = on
        self.scan_btn.setEnabled(not on)
        self.msg = msg
        self.refresh()

    def clear(self, confirm: bool = True):
        if confirm and self.board.get("forts") and QMessageBox.question(
                self, "Clear", "Forget all forts and timers?") != QMessageBox.StandardButton.Yes:
            return
        self._save_board(B.empty_board())
        self.msg = "cleared"
        self.refresh()

    # ---------------------------------------------------------- manual edits
    def _row(self, r: int):
        it = self.table.item(r, 0)
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def _row_menu(self, pos):
        r = self.table.rowAt(pos.y())
        info = self._row(r)
        if not info:
            return
        m = QMenu(self)
        a = QAction("Set timer…", m)
        a.triggered.connect(lambda: self._edit_timer(r))
        m.addAction(a)
        a = QAction("Mark as ? (no timer)", m)
        a.triggered.connect(lambda: self._mark_unknown(r))
        m.addAction(a)
        if info["key"]:
            a = QAction("Remove fort", m)
            a.triggered.connect(lambda: self._remove(r))
            m.addAction(a)
        m.exec(self.table.viewport().mapToGlobal(pos))

    def _edit_timer(self, r: int):
        info = self._row(r)
        if not info:
            return
        text, ok = QInputDialog.getText(self, "Set timer", f"Time left at {info['site']}\n"
                                        "(e.g. 7:25, 7m25s or 445):")
        if not ok:
            return
        sec = parse_duration(text)
        if sec is None or sec > 3600:
            QMessageBox.warning(self, "Set timer", f"Couldn't read “{text}” as a time.")
            return
        self._save_board(B.set_timer(B.load_board(), info["site"], sec, info["territory"]))

    def _mark_unknown(self, r: int):
        info = self._row(r)
        if info:
            self._save_board(B.set_timer(B.load_board(), info["site"], None, info["territory"], unknown=True))

    def _remove(self, r: int):
        info = self._row(r)
        if info and info["key"]:
            self._save_board(B.remove(B.load_board(), info["key"]))

    def _save_board(self, b):
        B.save_board(b)
        self.board = b
        self._mtime = self._board_mtime()
        self._sig = None
        self.refresh()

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
            self._sig = None
        now = time.time()
        rows = B.rows(self.board, now)
        summ = B.summary(self.board, now)
        self.summary.setText("\n".join(summ) if summ else
                             "No forts yet. Open the world map (M) on the Node War area and click Scan game.")
        if self.s.get("show_in_app") and self.isVisible():
            self._fill(rows, now)
        st = []
        if self.msg:
            st.append(self.msg)
        ls = self.board.get("last_scan")
        if ls and not self.busy:
            ago = int(now - ls["captured_at"])
            lst = (f"Last scan {time.strftime('%H:%M:%S', time.localtime(ls['captured_at']))} "
                   f"({ago // 60}m {ago % 60:02d}s ago) · {ls['forts']} fort(s), {ls['timers']} timer(s) read · "
                   f"OCR took {ls['ocr_s']:.1f} s, already subtracted")
            if not ls["forts"]:
                lst += "\nNo fort labels found: open the world map (M) on the war area and zoom in."
            st.append(lst)
        self.status.setText("\n".join(dict.fromkeys(st)))

    def _fill(self, rows, now):
        cotton = is_cotton()
        sig = tuple((r.key, r.site, r.state, r.manual) for r in rows)
        if sig != self._sig:
            self._sig = sig
            self.table.setRowCount(len(rows))
            for i, r in enumerate(rows):
                for c, v in enumerate([r.site, ""]):
                    it = QTableWidgetItem(v)
                    if c == 1:
                        it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    self.table.setItem(i, c, it)
                self.table.item(i, 0).setData(Qt.ItemDataRole.UserRole,
                                              {"key": r.key, "site": r.site, "territory": r.territory})
        for i, r in enumerate(rows):
            col = color(time_color(r.remaining) if r.state == "timer" else COLORS[r.state], cotton)
            t = B.fmt_remaining(r.remaining) if r.state == "timer" else STATE_TEXT[r.state]
            if r.manual and r.state == "timer":
                t += " ✎"
            it = self.table.item(i, 1)
            it.setText(t)
            f = it.font()
            f.setBold(r.state == "timer")
            it.setFont(f)
            if r.read_at and r.state not in ("unseen", "empty"):
                ago = int(now - r.read_at)
                read = ("set by hand " if r.manual else "") + f"{ago // 60}m {ago % 60:02d}s ago"
            else:
                read = ""
            tip = f"{r.site} ({r.territory})" + (f"\nread {read}" if read else "")
            for c in range(len(COLS)):
                self.table.item(i, c).setForeground(QBrush(QColor(col)))
                self.table.item(i, c).setToolTip(tip)
