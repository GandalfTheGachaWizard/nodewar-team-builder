"""PyQt6 GUI."""
from __future__ import annotations

import json
import locale
import re
import sys
from datetime import date, datetime
from pathlib import Path

from PyQt6.QtCore import QDate, QLocale, QObject, QPoint, QRect, QSize, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import (QAction, QBrush, QColor, QDesktopServices, QIcon, QImage, QKeySequence, QPainter,
                         QPixmap, QShortcut)
from PyQt6.QtWidgets import (
    QDialog, QAbstractItemView, QAbstractScrollArea, QApplication, QButtonGroup, QCheckBox, QComboBox, QDateEdit, QFileDialog,
    QFrame, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLayout, QLineEdit, QMainWindow, QMenu,
    QMessageBox, QProgressBar, QPushButton, QScrollArea, QSlider, QSpinBox, QSplitter, QStyledItemDelegate,
    QTableWidget, QTableWidgetItem, QTabWidget, QTextEdit, QVBoxLayout, QWidget, QWidgetItem)

from . import __version__
from . import guildyapper as gy
from . import guildcheck
from . import license as lic
from . import ikusa
from . import signups as su
from . import teams
from .builder import (AUTO, AWAY, FORCE, MUST, OVERRIDES, Result, Scored, Settings, build, discord_text,
                      recommend_classes, recommend_invites, party_plan, split_parties, bsr_targets)
from .paths import cache_dir, config_dir
from .roster import Player, export_date, latest_roster_csv, load_csv

ROLE_COLORS = {"support": "#e0b84a", "frontline": "#d0634f", "caster": "#9a7cf0",
               "ranged": "#4fb3d0", "diver": "#5fcf86"}
TIER_COLORS = {"S+": "#ff5c7a", "S": "#ff9a4d", "A": "#f2d24b", "B": "#77d17a", "C": "#62b6e8",
               "D": "#9b9bb0"}
SETTINGS_FILE = config_dir() / "settings.json"
DEFAULT_SIZE = {1: 30, 2: 50}

QSS = """
* { font-size: 10pt; }
QMainWindow, QWidget { background: #120e10; color: #f2eded; }
QTabWidget::pane { border: 1px solid #3a2329; border-radius: 6px; top: -1px; }
QTabBar::tab { background: #1c1517; padding: 8px 18px; border: 1px solid #3a2329; border-bottom: none;
               border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; color: #b5a5a9; }
QTabBar::tab:selected { background: #2a1a1f; color: #fff; }
QTableWidget { background: #191315; alternate-background-color: #1f171a; gridline-color: #3a2329;
               border: 1px solid #3a2329; border-radius: 6px; selection-background-color: #5c1a2b; }
QHeaderView::section { background: #241a1d; color: #d6c4c8; padding: 5px; border: none;
                       border-right: 1px solid #3a2329; font-weight: 600; }
QPushButton { background: #2b1d21; border: 1px solid #4a2a32; border-radius: 6px; padding: 6px 12px; }
QPushButton:hover { background: #3a2229; }
QPushButton:checked { background: #8a0020; border-color: #c21a3f; color: white; font-weight: 700; }
QPushButton#accent { background: #8a0020; border-color: #b0122f; color: white; font-weight: 600; }
QPushButton#accent:hover { background: #a3102e; }
QComboBox, QSpinBox, QDateEdit, QLineEdit { background: #1d1517; border: 1px solid #4a2a32;
               border-radius: 5px; padding: 4px 6px; }
QLabel#muted { color: #a8979b; }
QLabel#chip { background: #1f171a; border: 1px solid #3a2329; border-radius: 11px; padding: 3px 11px;
              color: #d6c4c8; }
QLabel#chipGood { background: #15281d; border: 1px solid #2f7a4c; border-radius: 11px; padding: 3px 11px;
                  color: #7fe0a0; font-weight: 700; }
QLabel#chipBad { background: #2e1418; border: 1px solid #8a2a3a; border-radius: 11px; padding: 3px 11px;
                 color: #ff8a8a; font-weight: 700; }
QLabel#section { font-size: 11pt; font-weight: 700; }
QFrame#card QLabel, QFrame#card QCheckBox { background: transparent; }
QTextEdit#preview { font-family: "DejaVu Sans Mono", "Consolas", monospace; font-size: 9.5pt; padding: 6px; }
QLabel#title { font-size: 15pt; font-weight: 700; }
QFrame#card { background: #1c1517; border: 1px solid #3a2329; border-radius: 8px; }
QTextEdit { background: #191315; border: 1px solid #3a2329; border-radius: 6px; }
QProgressBar { background: #241a1d; border: none; border-radius: 4px; height: 8px; text-align: center; }
QSlider::groove:horizontal { height: 6px; background: #3a2329; border-radius: 3px; }
QSlider::handle:horizontal { width: 14px; margin: -5px 0; background: #b0122f; border-radius: 7px; }
QSlider::sub-page:horizontal { background: #8a0020; border-radius: 3px; }
QTabBar::tab:selected { border-top: 2px solid #c21a3f; }
QTabBar::tab:hover { color: #fff; }
QPushButton#accent { border-width: 1px; }
QPushButton:pressed { background: #5c1a2b; }
QHeaderView::section:horizontal { border-bottom: 2px solid #8a0020; }
QScrollBar:vertical { background: #191315; width: 11px; margin: 0; }
QScrollBar:horizontal { background: #191315; height: 11px; margin: 0; }
QScrollBar::handle { background: #4a2a32; border-radius: 5px; min-height: 24px; min-width: 24px; }
QScrollBar::handle:hover { background: #8a0020; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QToolTip { background: #1c1517; color: #f2eded; border: 1px solid #8a0020; padding: 4px; }
QCheckBox::indicator:checked { background: #8a0020; border: 1px solid #c21a3f; border-radius: 3px; }
QCheckBox::indicator:unchecked { background: #1d1517; border: 1px solid #4a2a32; border-radius: 3px; }
QSplitter::handle { background: #2a1a1f; }
QMenu { background: #1c1517; border: 1px solid #4a2a32; }
QMenu::item:selected { background: #5c1a2b; }
QComboBox QAbstractItemView { background: #1c1517; selection-background-color: #5c1a2b; }
QPushButton#key { background: #f2eded; color: #8a0020; border: 2px solid #c21a3f; font-weight: 900;
                  letter-spacing: 2px; padding: 6px 16px; }
QPushButton#key:hover { background: #ffffff; }
QLabel#brand { color: #c21a3f; font-size: 15pt; font-weight: 800; letter-spacing: 1px; }
QStatusBar { background: #191315; border-top: 1px solid #3a2329; }
QLabel#sign { color: #f2eded; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #5c0016,
              stop:0.5 #8a0020, stop:1 #5c0016); border: 1px solid #c21a3f; border-radius: 6px;
              padding: 4px 14px; font-weight: 800; font-style: italic; letter-spacing: 1px; }
"""

# licensed (unbranded) theme: same layout, steel-blue palette
_PLAIN = {"#120e10": "#14171d", "#191315": "#1a1e25", "#1f171a": "#1f242c", "#1c1517": "#1c2028",
          "#1d1517": "#1e232b", "#241a1d": "#232934", "#2a1a1f": "#26303d", "#3a2329": "#2c3340",
          "#2b1d21": "#29303c", "#3a2229": "#333c4b", "#4a2a32": "#3d4759", "#5c1a2b": "#2d4a78",
          "#a8979b": "#8d95a5", "#b5a5a9": "#a9b0bd", "#d6c4c8": "#c2c8d4", "#f2eded": "#e8ebf0",
          "#8a0020": "#2f6fd0", "#b0122f": "#4b8bf0", "#a3102e": "#3f7fe4", "#c21a3f": "#5a9bff",
          "#5c0016": "#1f4a8f"}
QSS_PLAIN = re.sub(r"#[0-9a-fA-F]{6}", lambda m: _PLAIN.get(m.group(0).lower(), m.group(0)), QSS)

BRAND = {"cotton": True}            # False once a valid license key is active
_logo_cache: dict = {}
_logo_labels: list = []             # (QLabel, size, opacity) to swap when the branding changes


def branded() -> bool:
    return BRAND["cotton"]


def cotton_logo(size: int, opacity: float = 1.0) -> QPixmap:
    """The app logo at `size` px (Cotton's, or the neutral one when licensed); cached."""
    fname = "cotton.png" if branded() else "nwtb.png"
    key = (fname, size, opacity)
    if key not in _logo_cache:
        src = QPixmap(str(Path(__file__).with_name(fname)))
        if src.isNull():
            _logo_cache[key] = QPixmap()
        else:
            pm = src.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
            if opacity < 1:
                out = QPixmap(pm.size())
                out.fill(Qt.GlobalColor.transparent)
                p = QPainter(out)
                p.setOpacity(opacity)
                p.drawPixmap(0, 0, pm)
                p.end()
                pm = out
            _logo_cache[key] = pm
    return _logo_cache[key]


class FlowLayout(QLayout):
    """Left-to-right layout that wraps onto more lines when the window is narrow (toolbars), so their
    width never sets the window's minimum width."""

    def __init__(self, parent=None, hspacing: int = 10, vspacing: int = 6):
        super().__init__(parent)
        self._items: list = []
        self._h, self._v = hspacing, vspacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def insertWidget(self, i: int, w: QWidget):
        """Same as QBoxLayout.insertWidget (add-ons insert buttons into toolbars)."""
        self.addChildWidget(w)
        self._items.insert(max(0, min(i, len(self._items))), QWidgetItem(w))
        self.invalidate()

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        return s + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _do(self, rect, test: bool) -> int:
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line_h = r.x(), r.y(), 0
        for it in self._items:
            w = it.widget()
            if w is not None and w.isHidden():
                continue
            hint = it.sizeHint()
            nx = x + hint.width() + self._h
            if nx - self._h > r.right() + 1 and line_h > 0:
                x, y = r.x(), y + line_h + self._v
                nx, line_h = x + hint.width() + self._h, 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x, line_h = nx, max(line_h, hint.height())
        return y + line_h - rect.y() + m.bottom()


def flow_group(*widgets) -> QWidget:
    """Widgets that must stay on one line together inside a FlowLayout (a label and its control)."""
    box = QWidget()
    h = QHBoxLayout(box)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(6)
    for w in widgets:
        h.addWidget(w)
    return box


def flow_from(row: QHBoxLayout, groups: list[list[QWidget]] | None = None, keep=()) -> QWidget:
    """Turn a built QHBoxLayout toolbar into a wrapping one. Without `groups`, a label starts a new group
    with the controls after it (so a label never ends up on another line than its control); widgets in
    `keep` stay in the current group."""
    ws = []
    while row.count():
        it = row.takeAt(0)
        if it.widget() is not None:
            ws.append(it.widget())
    if groups is None:
        groups = []
        for w in ws:
            starts = isinstance(w, QLabel) and w not in keep and groups and \
                not all(isinstance(x, QLabel) for x in groups[-1])
            if not groups or starts:
                groups.append([w])
            else:
                groups[-1].append(w)
    box = QWidget()
    fl = FlowLayout(box)
    for g in groups:
        fl.addWidget(g[0] if len(g) == 1 else flow_group(*g))
    return box


def logo_label(size: int, opacity: float = 1.0) -> QLabel:
    lab = QLabel()
    lab.setPixmap(cotton_logo(size, opacity))
    lab.setStyleSheet("background: transparent;")
    _logo_labels.append((lab, size, opacity))
    return lab


def refresh_logos():
    alive = []
    for lab, size, op in _logo_labels:
        try:
            lab.setPixmap(cotton_logo(size, op))
            alive.append((lab, size, op))
        except RuntimeError:            # widget already deleted
            pass
    _logo_labels[:] = alive


def kofi_html(color: str = "#5a9bff") -> str:
    return (f"Pay <b>{lic.PRICE}</b> at <a style='color:{color}' href='{lic.KOFI_URL}'>"
            f"{lic.KOFI_URL.split('//')[1]}</a> for a key: it removes the THANK YOU COTTON! captcha and "
            f"the Cotton branding for your guild.")


# --------------------------------------------------------------------------- helpers

class ScoreDelegate(QStyledItemDelegate):
    """Draws a 0..1 float (UserRole) as a small bar with the number."""

    def paint(self, painter: QPainter, option, index):
        v = index.data(Qt.ItemDataRole.UserRole)
        if not isinstance(v, float):
            return super().paint(painter, option, index)
        self.initStyleOption(option, index)
        option.widget.style().drawPrimitive(option.widget.style().PrimitiveElement.PE_PanelItemViewItem,
                                            option, painter, option.widget)
        r = option.rect.adjusted(6, 7, -38, -7)
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#2e2125"))
        painter.drawRoundedRect(r, 3, 3)
        hue = int(max(0.0, min(1.0, v)) * 120)
        painter.setBrush(QColor.fromHsv(hue, 170, 210))
        rr = r.adjusted(0, 0, -int(r.width() * (1 - max(0.0, min(1.0, v)))), 0)
        painter.drawRoundedRect(rr, 3, 3)
        painter.setPen(QColor("#efe6e8"))
        painter.drawText(option.rect.adjusted(0, 0, -4, 0),
                         Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{v * 100:.0f}")
        painter.restore()


class NumItem(QTableWidgetItem):
    """Sorts by UserRole+1 numeric key."""

    def __init__(self, text: str, key: float):
        super().__init__(text)
        self.setData(Qt.ItemDataRole.UserRole + 1, key)

    def __lt__(self, other):
        a, b = self.data(Qt.ItemDataRole.UserRole + 1), other.data(Qt.ItemDataRole.UserRole + 1)
        if a is None or b is None:
            return super().__lt__(other)
        return a < b


_icon_cache: dict[int, QIcon] = {}


def class_icon(meta) -> QIcon:
    if not meta:
        return QIcon()
    if meta.class_id not in _icon_cache:
        p = gy.icon_path(meta.class_id)
        _icon_cache[meta.class_id] = QIcon(str(p)) if p.exists() else QIcon()
    return _icon_cache[meta.class_id]


SIGNUP_GLYPH = {su.SIGNED: ("✔", "#5fdc8a"), su.TENTATIVE: ("~", "#e0b84a"),
                su.UNDECIDED: ("?", "#a8979b"), su.CANT: ("✖", "#ff6b6b")}
_signup_icons: dict = {}


def signup_icon(status: str | None) -> QIcon:
    """Green check = signed up, red cross = can't, grey ? = undecided, nothing = not listed."""
    if status not in SIGNUP_GLYPH:
        return QIcon()
    if status not in _signup_icons:
        glyph, col = SIGNUP_GLYPH[status]
        pm = QPixmap(18, 18)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        f = p.font()
        f.setPixelSize(15)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(col))
        p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, glyph)
        p.end()
        _signup_icons[status] = QIcon(pm)
    return _signup_icons[status]


class DropArea(QLabel):
    """Shows the pasted signup screenshot; accepts dropped images, image files and text."""
    image_dropped = pyqtSignal(QImage)
    text_dropped = pyqtSignal(str)

    def __init__(self):
        super().__init__("Paste a signup screenshot here\n\nCtrl+V · drag & drop · Open image…")
        self.setAcceptDrops(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(260, 200)
        self.setStyleSheet("QLabel{border:2px dashed #4a2a32;border-radius:8px;color:#a8979b;}")

    def show_image(self, img: QImage):
        self.setPixmap(QPixmap.fromImage(img).scaled(
            self.width() - 8, max(200, self.height() - 8), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))

    def dragEnterEvent(self, e):
        if e.mimeData().hasImage() or e.mimeData().hasUrls() or e.mimeData().hasText():
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        if md.hasImage():
            self.image_dropped.emit(QImage(md.imageData()))
        elif md.hasUrls() and md.urls()[0].isLocalFile():
            img = QImage(md.urls()[0].toLocalFile())
            if not img.isNull():
                self.image_dropped.emit(img)
        elif md.hasText():
            self.text_dropped.emit(md.text())
        e.acceptProposedAction()


def make_table(headers: list[str]) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(30)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    t.horizontalHeader().setStretchLastSection(True)
    t.setIconSize(QSize(22, 22))
    t.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
    return t


def item(text, tip: str | None = None, color: str | None = None, bold=False, icon: QIcon | None = None):
    it = QTableWidgetItem(str(text))
    if tip:
        it.setToolTip(tip)
    if color:
        it.setForeground(QBrush(QColor(color)))
    if bold:
        f = it.font()
        f.setBold(True)
        it.setFont(f)
    if icon:
        it.setIcon(icon)
    return it


class _FitRows(QObject):
    """Rows as tall as the table allows for all of them to show (18-24 px); below 18 px it scrolls."""

    def __init__(self, table: QTableWidget):
        super().__init__(table)
        self.t = table
        table.viewport().installEventFilter(self)
        table.model().rowsInserted.connect(lambda *_: self.apply())
        table.model().rowsRemoved.connect(lambda *_: self.apply())

    def eventFilter(self, obj, e):
        if e.type() == e.Type.Resize:
            self.apply()
        return False

    def apply(self):
        n = self.t.rowCount()
        h = self.t.viewport().height()
        self.t.verticalHeader().setDefaultSectionSize(max(18, min(24, h // n)) if n and h > 0 else 24)


def compact_rows(t: QTableWidget):
    t.setIconSize(QSize(16, 16))
    t.verticalHeader().setMinimumSectionSize(16)
    t._fit = _FitRows(t)


def pick_item(sign: str, locked: bool, tip: str) -> QTableWidgetItem:
    """The clickable − / + cell of the Team tab (greyed out while the team is locked in)."""
    it = QTableWidgetItem(sign)
    it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    f = it.font()
    f.setBold(True)
    f.setPointSizeF(f.pointSizeF() * 1.3 if f.pointSizeF() > 0 else 13)
    it.setFont(f)
    it.setForeground(QBrush(QColor("#5a4a4f" if locked else "#ff7a8a" if sign == "−" else "#5fdc8a")))
    it.setToolTip("Locked in: unlock the team to change it" if locked else tip)
    return it


def score_item(v: float) -> QTableWidgetItem:
    it = NumItem("", v)
    it.setData(Qt.ItemDataRole.UserRole, float(v))
    return it


def num(text, key, color=None):
    it = NumItem(text, key)
    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    if color:
        it.setForeground(QBrush(QColor(color)))
    return it


def tier_item(meta) -> QTableWidgetItem:
    lab = meta.tier_label if meta else "–"
    it = NumItem(lab, meta.tier_idx if meta and meta.tier_idx is not None else 9)
    it.setForeground(QBrush(QColor(TIER_COLORS.get(lab, "#888"))))
    it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    f = it.font()
    f.setBold(True)
    it.setFont(f)
    if meta and meta.tier_note:
        it.setToolTip(meta.tier_note)
    return it


_SHORTCODES = {"bar_chart": "📊", "star": "⭐", "skull": "💀", "crossed_swords": "⚔️", "red_circle": "🔴",
               "green_circle": "🟢", "cyclone": "🌀", "date": "📅", "trophy": "🏆", "shield": "🛡️"}


def discord_html(md: str) -> str:
    """Rough Discord rendering of the report for the preview: markdown, :emoji: and <t:…> timestamps
    (shown in this computer's timezone, as Discord shows them to you)."""
    import html as _h

    def ts(m):
        dt = datetime.fromtimestamp(int(m.group(1)))
        st = m.group(2) or "f"
        if st == "R":
            d = (dt - datetime.now()).total_seconds()
            days, hrs, mins = int(abs(d) // 86400), int(abs(d) % 86400 // 3600), int(abs(d) % 3600 // 60)
            n, unit = (days, "day") if days else (hrs, "hour") if hrs else (max(1, mins), "minute")
            span = f"{n} {unit}{'s' if n != 1 else ''}"
            txt = f"in {span}" if d > 0 else f"{span} ago"
        elif st == "T":
            txt = dt.strftime("%H:%M:%S")
        elif st == "t":
            txt = dt.strftime("%H:%M")
        elif st == "F":
            txt = dt.strftime("%A, %d %B %Y %H:%M")
        else:
            txt = dt.strftime("%d %B %Y %H:%M")
        return f"<span style='background:#3f4147;border-radius:3px'>&nbsp;{txt}&nbsp;</span>"

    out = []
    for line in md.split("\n"):
        t = _h.escape(line, quote=False)
        t = re.sub(r"&lt;t:(\d+)(?::([tTdDfFR]))?&gt;", ts, t)
        t = re.sub(r":([a-z_]+):", lambda m: _SHORTCODES.get(m.group(1), m.group(0)), t)
        t = re.sub(r"`([^`]+)`", r"<span style='background:#2b2d31;font-family:monospace'>&nbsp;\1&nbsp;</span>", t)
        t = re.sub(r"\*\*\*(.+?)\*\*\*", r"<b><i>\1</i></b>", t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        t = re.sub(r"__(.+?)__", r"<u>\1</u>", t)
        t = re.sub(r"\*(.+?)\*", r"<i>\1</i>", t)
        out.append(t or "&nbsp;")
    return ("<div style='line-height:140%'>" + "<br>".join(out) + "</div>")


def spark_label(points: list, tip: str = "") -> QLabel:
    """Bar per war (oldest -> newest): height = war score (100 = class average, dashed line),
    green >= 120, red <= 80; a dot = didn't play."""
    n = max(1, len(points))
    bw, gap, h = 14, 4, 26
    pm = QPixmap(n * (bw + gap) + 4, h)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    mid = h - 2 - int((h - 4) * 0.5)
    pen = p.pen()
    pen.setColor(QColor("#6b5a5f"))
    pen.setStyle(Qt.PenStyle.DashLine)
    p.setPen(pen)
    p.drawLine(0, mid, pm.width(), mid)
    p.setPen(Qt.PenStyle.NoPen)
    for i, v in enumerate(points):
        x = 2 + i * (bw + gap)
        if v is None:
            p.setBrush(QColor("#5a4a4f"))
            p.drawEllipse(x + bw // 2 - 2, h - 6, 4, 4)
            continue
        bh = max(3, int((h - 4) * min(2.0, v) / 2.0))
        p.setBrush(QColor("#7fe0a0" if v >= 1.2 else "#ff8a8a" if v <= 0.8 else "#d6c4c8"))
        p.drawRoundedRect(x, h - 2 - bh, bw, bh, 2, 2)
    p.end()
    lab = QLabel()
    lab.setPixmap(pm)
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lab.setToolTip(tip)
    lab.setStyleSheet("background: transparent;")
    return lab


def player_tip(s: Scored) -> str:
    p = s.p
    lines = [f"<b>{p.name}</b> — {p.class_spec} ({s.role})",
             f"Value {s.value*100:.0f} = player {s.player_score*100:.0f} ⊕ class meta "
             f"{(s.meta.score if s.meta else 0)*100:.0f}",
             f"Combat stats {s.perf*100:.0f} (damage 60% · CC 25% · K/D 15%; Shai: ally heal first)",
             f"Avg DMG/war {p.dmg:,.0f} · CC/war {p.ccs:.0f}" if p.dmg is not None and p.ccs is not None
             else "No war stats yet",
             f"Wars {p.wars} · Att {p.attendance:.0f}% · K/D {p.kd if p.kd is not None else '–'} · GS {p.gearscore}"]
    if p.tags:
        lines.append("Tags: " + "; ".join(p.tags))
    if p.availability:
        lines.append("NW days: " + ", ".join(p.availability))
    if p.note:
        lines.append("Officer note: " + p.note)
    if s.signup:
        lines.append("Signup: " + su.LABELS.get(s.signup, s.signup))
    if s.unavailable:
        lines.append(f"<span style='color:#ff7b7b'>Unavailable: {s.unavailable}</span>")
    return "<br>".join(lines)


class Updater(QObject):
    progress = pyqtSignal(str)
    done = pyqtSignal(object, str)

    def __init__(self, region, rng):
        super().__init__()
        self.region, self.rng = region, rng

    def run(self):
        try:
            data = gy.update(self.region, self.rng, progress=self.progress.emit)
            self.done.emit(data, "")
        except Exception as e:  # network / API errors keep the old cache
            self.done.emit(None, str(e))


class TableCombo(QComboBox):
    """Combo box inside a table: the mouse wheel scrolls the table, never changes the value."""

    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, e):
        p = self.parentWidget()
        while p is not None and not isinstance(p, QAbstractScrollArea):
            p = p.parentWidget()
        if p is not None:
            QApplication.sendEvent(p.verticalScrollBar(), e)
        e.accept()


class NoPasteEdit(QLineEdit):
    """It has to be typed, not pasted."""

    def __init__(self):
        super().__init__()
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setAcceptDrops(False)

    def keyPressEvent(self, e):
        if e.matches(QKeySequence.StandardKey.Paste) or (
                e.key() == Qt.Key.Key_Insert and e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            return
        super().keyPressEvent(e)

    def mouseReleaseEvent(self, e):    # no X11/Wayland middle-click paste either
        if e.button() == Qt.MouseButton.MiddleButton:
            return
        super().mouseReleaseEvent(e)


class CottonGate(QDialog):
    """Locks the whole app until the user types THANK YOU COTTON! exactly."""

    def __init__(self, parent, source: str, guild: str):
        super().__init__(parent)
        self.setWindowTitle("Not Cotton data")
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        h = QHBoxLayout(self)
        h.addWidget(logo_label(220))
        v = QVBoxLayout()
        t = QLabel("Hold on!")
        t.setObjectName("title")
        v.addWidget(t)
        msg = QLabel(f"This {source} is from <b>{guild}</b>, not <b>{guildcheck.HOME}</b>.<br><br>"
                     f"To use it, type exactly:<br><span style='font-size:16pt;font-weight:800;"
                     f"color:#e0505f'>{guildcheck.PHRASE}</span>")
        msg.setTextFormat(Qt.TextFormat.RichText)
        msg.setWordWrap(True)
        v.addWidget(msg)
        pay = QLabel(kofi_html("#ff8a9a"))
        pay.setObjectName("muted")
        pay.setWordWrap(True)
        pay.setOpenExternalLinks(True)
        v.addWidget(pay)
        self.edit = NoPasteEdit()
        self.edit.setPlaceholderText("type it, no pasting")
        self.edit.textChanged.connect(self._check)
        self.edit.returnPressed.connect(self._try)
        v.addWidget(self.edit)
        self.hint = QLabel(" ")
        self.hint.setObjectName("muted")
        v.addWidget(self.hint)
        self.ok = QPushButton("Unlock")
        self.ok.setObjectName("accent")
        self.ok.setEnabled(False)
        self.ok.clicked.connect(self._try)
        v.addWidget(self.ok)
        v.addStretch(1)
        h.addLayout(v, 1)
        self.resize(660, 320)

    def _check(self, text):
        good = text.strip() == guildcheck.PHRASE
        self.ok.setEnabled(good)
        self.hint.setText("✔" if good else ("Exact spelling and capitals, with the !" if text else " "))

    def _try(self):
        if self.edit.text().strip() == guildcheck.PHRASE:
            self.accept()

    def reject(self):          # Esc / window close: stay locked
        self.hint.setText("Nope. Type it.")

    def closeEvent(self, e):
        if self.result() != QDialog.DialogCode.Accepted:
            e.ignore()
            self.hint.setText("Nope. Type it.")
        else:
            super().closeEvent(e)


class KeyDialog(QDialog):
    """Enter / show / release the license key."""

    def __init__(self, win: "Main"):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("License key")
        h = QHBoxLayout(self)
        h.addWidget(logo_label(150), 0, Qt.AlignmentFlag.AlignTop)
        v = QVBoxLayout()
        h.addLayout(v, 1)
        cur = lic.current()
        if cur:
            t = QLabel("Licensed ✔")
            t.setObjectName("title")
            v.addWidget(t)
            info = QLabel(f"Key <b>{cur.short_key}</b> is registered to guild <b>{cur.guild}</b>."
                          f"<br>No Cotton branding, no captcha. Data from any other guild is blocked. "
                          f"Other PCs of {cur.guild} can use the same key. To move the key to another "
                          f"guild, message us on <a href='{lic.KOFI_URL}'>Ko-fi</a>.")
            info.setOpenExternalLinks(True)
            info.setWordWrap(True)
            v.addWidget(info)
            b = QPushButton("Remove key from this PC (back to Cotton mode)")
            b.setToolTip("The key stays registered to your guild; you can enter it again later")
            b.clicked.connect(self._release)
            v.addWidget(b)
        else:
            t = QLabel("Remove the Cotton branding")
            t.setObjectName("title")
            v.addWidget(t)
            pay = QLabel(kofi_html() + "<br><br>One key works for <b>one guild</b> (any number of its members' "
                         "PCs): the first activation registers it to the guild of the roster CSV loaded now"
                         + (f" (<b>{guildcheck.csv_guild(win.players)}</b>)" if win.players and
                            guildcheck.csv_guild(win.players) else "") + ". Activation needs internet once.")
            pay.setWordWrap(True)
            pay.setOpenExternalLinks(True)
            v.addWidget(pay)
            self.edit = QLineEdit()
            self.edit.setPlaceholderText("NWTB-XXXXX-XXXXX-XXXXX-XXXXX")
            self.edit.returnPressed.connect(self._activate)
            v.addWidget(self.edit)
            self.msg = QLabel(" ")
            self.msg.setWordWrap(True)
            v.addWidget(self.msg)
            row = QHBoxLayout()
            b = QPushButton("Open Ko-fi")
            b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(lic.KOFI_URL)))
            row.addWidget(b)
            row.addStretch(1)
            b = QPushButton("Activate")
            b.setObjectName("accent")
            b.clicked.connect(self._activate)
            row.addWidget(b)
            v.addLayout(row)
        v.addStretch(1)
        self.resize(640, 300)

    def _activate(self):
        guild = guildcheck.csv_guild(self.win.players) if self.win.players else None
        self.msg.setText("Activating…")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        QApplication.processEvents()
        try:
            cur = lic.activate(self.edit.text(), guild or "")
        except ValueError as e:
            QApplication.restoreOverrideCursor()
            self.msg.setText(f"<span style='color:#ff8a8a'>{e}</span>")
            return
        QApplication.restoreOverrideCursor()
        self.win.apply_branding()
        QMessageBox.information(self, "Activated", f"Key registered to <b>{cur.guild}</b>. Enjoy!")
        self.accept()

    def _release(self):
        if QMessageBox.question(self, "Remove key", "Remove the key from this PC? The app goes back to "
                                "Cotton branding and the captcha. The key stays registered to your guild "
                                "and can be entered again.") == QMessageBox.StandardButton.Yes:
            lic.release()
            self.win.apply_branding()
            self.accept()


class RecommendDialog(QDialog):
    """Read-only: left = who to invite, right = best class/spec for the composition."""

    def __init__(self, parent, recs, classes, open_slots: int):
        super().__init__(parent)
        self.setWindowTitle("Recommended invites")
        self.resize(1200, 620)
        self.recs = recs
        v = QVBoxLayout(self)
        head = QLabel(f"<b>{open_slots} open slot(s).</b> Nothing is changed: ask them, then paste the new "
                      "signup screenshot. Hover a row for details.")
        head.setWordWrap(True)
        hh = QHBoxLayout()
        hh.addWidget(logo_label(40))
        hh.addWidget(head, 1)
        v.addLayout(hh)
        sp = QSplitter()

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lab = QLabel("Players to invite")
        lab.setStyleSheet("font-size:12pt;font-weight:700")
        lv.addWidget(lab)
        sub = QLabel("Whole roster, availability and signups ignored")
        sub.setObjectName("muted")
        lv.addWidget(sub)
        t = make_table(["#", "Player", "Class", "Rating"])
        hh = t.horizontalHeader()
        hh.setStretchLastSection(False)
        for i, mode in enumerate([QHeaderView.ResizeMode.ResizeToContents, QHeaderView.ResizeMode.Stretch,
                                  QHeaderView.ResizeMode.Stretch, QHeaderView.ResizeMode.ResizeToContents]):
            hh.setSectionResizeMode(i, mode)
        t.setRowCount(len(recs))
        for r, rc in enumerate(recs):
            s, p = rc.s, rc.s.p
            dim = None if rc.pick else "#a8979b"
            avail = p.unavailable_reason(parent.settings().war_date)
            tip = (player_tip(s) + f"<br><br><b>Why:</b> {rc.why} (team +{rc.gain*100:.0f})"
                   f"<br>Signup: {su.LABELS[s.signup] if s.signup else 'not listed'}"
                   + (f"<br>Availability: {avail}" if avail else ""))
            t.setItem(r, 0, num(str(r + 1) if rc.pick else "alt", r))
            t.setItem(r, 1, item(p.name, tip, bold=rc.pick, color=dim, icon=signup_icon(s.signup)))
            t.setItem(r, 2, item(p.class_spec, tip, icon=class_icon(s.meta), color=dim))
            t.setItem(r, 3, tier_item(s.meta))
        lv.addWidget(t, 1)
        bh = QHBoxLayout()
        b = QPushButton("Copy names to invite")
        b.setObjectName("accent")
        b.clicked.connect(self.copy)
        bh.addWidget(b)
        for label, tip, fn in getattr(parent, "recommend_hooks", []):     # add-on buttons
            b = QPushButton(label)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, fn=fn: fn(self.recs))
            bh.addWidget(b)
        lv.addLayout(bh)
        sp.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        lab = QLabel("Best classes for this composition")
        lab.setStyleSheet("font-size:12pt;font-weight:700")
        rv.addWidget(lab)
        sub = QLabel("Ignoring who exists: class rating + role gaps + duplicate specs. "
                     "Numbered = one per open slot, alt = other good options")
        sub.setObjectName("muted")
        rv.addWidget(sub)
        c = make_table(["#", "Class", "Role", "Rating", "Team +", "Why"])
        for i, wd in enumerate([40, 210, 80, 56, 60]):
            c.setColumnWidth(i, wd)
        c.setRowCount(len(classes))
        for r, rc in enumerate(classes):
            m = rc.s.meta
            dim = None if rc.pick else "#a8979b"
            pw = m.per_war
            tip = (f"<b>{rc.s.p.name}</b><br>{m.tier_note.replace(chr(10), '<br>')}<br>"
                   f"Avg per war: dmg {pw.get('damage') or 0:,.0f} · CC {pw.get('ccs') or 0:.0f} · "
                   f"K/D {pw.get('kd') or 0:.2f} · picks {m.picks}")
            c.setItem(r, 0, num(str(r + 1) if rc.pick else "alt", r))
            c.setItem(r, 1, item(rc.s.p.name, tip, bold=rc.pick, color=dim, icon=class_icon(m)))
            c.setItem(r, 2, item(rc.s.role, color=ROLE_COLORS.get(rc.s.role)))
            c.setItem(r, 3, tier_item(m))
            c.setItem(r, 4, num(f"{rc.gain*100:+.0f}", rc.gain, "#7fe0a0" if rc.gain > 0 else "#ff8a8a"))
            c.setItem(r, 5, item(rc.why.split(", ")[0], rc.why))
        if not classes:
            c.setRowCount(1)
            c.setItem(0, 1, item("No GuildYapper class data: press Update", color="#ffb35c"))
        rv.addWidget(c, 1)
        sp.addWidget(right)
        sp.setSizes([480, 720])
        v.addWidget(sp, 1)
        h = QHBoxLayout()
        h.addStretch(1)
        b = QPushButton("Close")
        b.clicked.connect(self.close)
        h.addWidget(b)
        v.addLayout(h)

    def copy(self):
        picks = [rc for rc in self.recs if rc.pick]
        alts = [rc for rc in self.recs if not rc.pick]
        txt = "Need more for node war, can you join? " + ", ".join(
            f"{rc.s.p.name} ({rc.s.p.cls})" for rc in picks)
        if alts:
            txt += "\nBackups: " + ", ".join(rc.s.p.name for rc in alts)
        QApplication.clipboard().setText(txt)
        self.parent().status.showMessage("Invite list copied to clipboard", 4000)


# --------------------------------------------------------------------------- main window

def english_dates():
    """Dates/times in English whatever the system language (Qt switches Python to the system locale)."""
    try:
        locale.setlocale(locale.LC_TIME, "C")
    except locale.Error:
        pass
    QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedKingdom))


class Main(QMainWindow):
    def __init__(self, csv_path: str | None = None):
        english_dates()
        super().__init__()
        self.setWindowTitle("Cotton · Node War Team Builder")
        self.resize(1440, 880)
        scr = QApplication.primaryScreen()
        if scr is not None:                  # never open bigger than the screen (laptops, 150 % scaling)
            av = scr.availableGeometry()
            self.resize(min(1440, av.width() - 40), min(880, av.height() - 60))
        self.cfg = self._load_cfg()
        self.players: list[Player] = []
        self.csv_path: Path | None = None
        self.data: dict | None = None
        self.res: Result | None = None
        self._thread = None
        self._building = False

        root = QWidget()
        lay = QVBoxLayout(root)
        lay.setContentsMargins(12, 10, 12, 8)
        lay.addWidget(self._header())
        lay.addWidget(self._controls())
        self.warn = QLabel()
        self.warn.setStyleSheet("color:#ffb35c;")
        self.warn.setWordWrap(True)
        lay.addWidget(self.warn)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._team_tab(), "Team")
        self.tabs.addTab(self._signups_tab(), "Signups")
        self.tabs.addTab(self._subs_tab(), "Substitutions")
        self.tabs.addTab(self._parties_tab(), "Flex && Defense")
        self.tabs.addTab(self._roster_tab(), "Roster")
        self.tabs.addTab(self._meta_tab(), "Class meta")
        self.tabs.addTab(self._ikusa_tab(), "War log (Ikusa)")
        from .warmap import WarMapTab
        self.map_tab = WarMapTab(self, logo_label(30))
        self.tabs.addTab(self.map_tab, "War map")
        self.fort_tab = None
        try:
            from .forttimer.tab import FortTab
            self.fort_tab = FortTab(self, logo_label(30))
            self.tabs.addTab(self.fort_tab, "Fort timers")
        except ImportError as e:        # numpy / OpenCV missing when running from source
            note = QLabel(f"Fort timers need numpy and OpenCV: pip install numpy opencv-python-headless\n({e})")
            note.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabs.addTab(note, "Fort timers")
        lay.addWidget(self.tabs, 1)
        self.setCentralWidget(root)
        self.status = self.statusBar()
        self.prog = QProgressBar()
        self.prog.setRange(0, 0)
        self.prog.setMaximumWidth(140)
        self.prog.hide()
        self.status.addPermanentWidget(self.prog)
        self.status.addPermanentWidget(logo_label(18))
        self.brand_status = QLabel("Cotton ")
        self.brand_status.setStyleSheet("color:#c21a3f;font-weight:700;background:transparent;")
        self.status.addPermanentWidget(self.brand_status)
        sc = QShortcut(QKeySequence.StandardKey.Paste, self)
        sc.activated.connect(self.paste_signups)
        self.apply_branding()
        self.recommend_hooks: list = []
        self._load_extensions()

        self._load_meta_cache()
        path = csv_path or self.cfg.get("csv")
        if not path or not Path(path).exists():
            latest = latest_roster_csv()
            path = str(latest) if latest else None
        if path:
            self.open_csv(path)
        else:
            self.rebuild()
        if gy.cache_age_s(self.data) > gy.MAX_AGE_S:
            QTimer.singleShot(300, self.update_data)
        if self._startup_ikusa:
            QTimer.singleShot(0, lambda: self.open_ikusa(self._startup_ikusa, switch=False))

    def _load_extensions(self):
        """Optional private add-ons bundled into some builds; the public app ships none."""
        import importlib
        try:
            mod = importlib.import_module("nwtb_private")
        except ImportError:
            return
        try:
            mod.install(self)
        except Exception as e:      # an add-on must never stop the app
            self.status.showMessage(f"Add-on failed to load: {e}", 10000)

    # ---------------------------------------------------------------- config
    def _load_cfg(self) -> dict:
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_cfg(self):
        c = self.cfg
        c.update(tier=self.tier(), region=self.region.currentText(), range=self.range.currentText(),
                 meta_weight=self.weight.value(), shai_per=self.shai.value(),
                 max_same=self.maxsame.value(), flex_size=self.flex.value(),
                 def_size=self.defn.value(), bsr_size=self.bsrn.value(), comp_weight=self.comp.value(),
                 csv=str(self.csv_path) if self.csv_path else c.get("csv"))
        c.setdefault("size", {})[str(self.tier())] = self.size.value()
        try:
            SETTINGS_FILE.write_text(json.dumps(c, indent=1), encoding="utf-8")
        except OSError:
            pass

    # ---------------------------------------------------------------- layout
    def _header(self):
        h = QHBoxLayout()
        h.addWidget(logo_label(46))
        self.brand_lbl = QLabel("COTTON")
        self.brand_lbl.setObjectName("brand")
        h.addWidget(self.brand_lbl)
        t = QLabel("Node War Team Builder")
        t.setObjectName("title")
        h.addWidget(t)
        self.sign_lbl = QLabel("✝ made by the lord and savior COTTON ✝")
        self.sign_lbl.setObjectName("sign")
        self.sign_lbl.setToolTip("Praise be.")
        h.addSpacing(10)
        h.addWidget(self.sign_lbl)
        self.file_lbl = QLabel("No roster loaded")
        self.file_lbl.setObjectName("muted")
        self.file_lbl.setMaximumWidth(560)       # long file names are cut, full text in the tooltip
        h.addWidget(self.file_lbl, 1)
        b = QPushButton("Open roster CSV…")
        b.clicked.connect(self.pick_csv)
        h.addWidget(b)
        b = QPushButton("Latest from Downloads")
        b.setToolTip("Load the newest guild-yapper-roster-*.csv from your Downloads folder")
        b.clicked.connect(self.load_latest)
        h.addWidget(b)
        self.upd_btn = QPushButton("⟳ Update GuildYapper data")
        self.upd_btn.setObjectName("accent")
        self.upd_btn.clicked.connect(self.update_data)
        h.addWidget(self.upd_btn)
        self.kofi_lbl = QLabel(f"<a style='color:#ff8a9a' href='{lic.KOFI_URL}'>Remove branding: {lic.PRICE}</a>")
        self.kofi_lbl.setOpenExternalLinks(True)
        self.kofi_lbl.setToolTip(kofi_html())
        h.addSpacing(6)
        h.addWidget(self.kofi_lbl)
        self.key_btn = QPushButton("KEY")
        self.key_btn.setObjectName("key")
        self.key_btn.setToolTip(kofi_html())
        self.key_btn.clicked.connect(lambda: KeyDialog(self).exec())
        h.addWidget(self.key_btn)
        ws = [h.itemAt(i).widget() for i in range(h.count()) if h.itemAt(i).widget()]
        # logo+name · sign · file · buttons · Ko-fi+KEY; wraps onto a second line in a narrow window
        return flow_from(h, [ws[0:3], [ws[3]], [ws[4]], [ws[5]], [ws[6]], [ws[7]], ws[8:10]])

    def _controls(self):
        g = QHBoxLayout()
        g.setSpacing(10)
        self.tier_group = QButtonGroup(self)
        for t in (1, 2):
            b = QPushButton(f"Tier {t}")
            b.setCheckable(True)
            b.setMinimumWidth(80)
            self.tier_group.addButton(b, t)
            g.addWidget(b)
        tier = int(self.cfg.get("tier", 1))
        self.tier_group.button(tier).setChecked(True)
        self.tier_group.idClicked.connect(self._tier_changed)

        g.addWidget(QLabel("Team size"))
        self.size = QSpinBox()
        self.size.setRange(5, 100)
        self.size.setValue(int(self.cfg.get("size", {}).get(str(tier), DEFAULT_SIZE[tier])))
        self.size.setToolTip("Tier 1 nodes cap at 25/30, Tier 2 at 40/50 depending on the day")
        g.addWidget(self.size)

        g.addWidget(QLabel("War date"))
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("ddd dd MMM yyyy")
        self.date.setToolTip("Used for 'Away until …', 'Skips <day>' tags and NW availability days")
        g.addWidget(self.date)

        g.addWidget(QLabel("Region"))
        self.region = QComboBox()
        self.region.addItems(gy.REGIONS)
        self.region.setCurrentText(self.cfg.get("region", "EU"))
        g.addWidget(self.region)
        g.addWidget(QLabel("Stats window"))
        self.range = QComboBox()
        self.range.addItems(gy.RANGES)
        self.range.setCurrentText(self.cfg.get("range", "30d"))
        g.addWidget(self.range)

        g.addWidget(QLabel("Player stats"))
        self.weight = QSlider(Qt.Orientation.Horizontal)
        self.weight.setRange(0, 100)
        if self.cfg.get("meta_weight") == 50 and not self.cfg.get("perf_first"):
            self.cfg["meta_weight"] = 40          # 1.8.3: performance counts more than class (the old default was 50)
        self.cfg["perf_first"] = True
        self.weight.setValue(int(self.cfg.get("meta_weight", 40)))
        self.weight.setFixedWidth(120)
        self.weight.setToolTip("Balance between the player's own combat stats (damage first; attendance "
                               "and gearscore are ignored) and "
                               "how strong/popular their class+spec is in this tier")
        g.addWidget(self.weight)
        self.weight_lbl = QLabel()
        g.addWidget(self.weight_lbl)
        meta_lbl = QLabel("Class meta")
        g.addWidget(meta_lbl)

        g.addWidget(QLabel("  1 Shai per"))
        self.shai = QSpinBox()
        self.shai.setRange(0, 30)
        self.shai.setValue(int(self.cfg.get("shai_per", 10)))
        self.shai.setToolTip("Reserve one support (Shai) slot per N players; 0 disables the rule")
        g.addWidget(self.shai)
        g.addWidget(QLabel("Max/class"))
        self.maxsame = QSpinBox()
        self.maxsame.setRange(1, 30)
        self.maxsame.setValue(int(self.cfg.get("max_same", 4)))
        g.addWidget(self.maxsame)
        g.addWidget(QLabel("Flex"))
        self.flex = QSpinBox()
        self.flex.setRange(0, 20)
        self.flex.setValue(int(self.cfg.get("flex_size", 5)))
        self.flex.setToolTip("Flex party size: filled with the best rat divers (Kunoichi, Hashashin, "
                             "Scholar…). Edit the list with a \"_flex\" block in the config roles.json.")
        g.addWidget(self.flex)
        g.addWidget(QLabel("Def"))
        self.defn = QSpinBox()
        self.defn.setRange(0, 10)
        self.defn.setValue(int(self.cfg.get("def_size", 5)))
        self.defn.setToolTip("Defense party size. Players picked for Defense are always in it; if fewer are "
                             "picked, the weakest attackers (worst stats + weakest class, never Shai) fill it.")
        g.addWidget(self.defn)
        g.addWidget(QLabel("BSR"))
        self.bsrn = QSpinBox()
        self.bsrn.setRange(0, 6)
        self.bsrn.setValue(int(self.cfg.get("bsr_size", 2)))
        self.bsrn.setToolTip("Black Spirit's Rage targets: how many players the team feeds rage to (best rage "
                             "classes like Succession Berserker / Awakening Valkyrie, strongest player first). "
                             "Edit the class list with a \"_bsr\" block in the config roles.json.")
        g.addWidget(self.bsrn)
        g.addWidget(QLabel("Comp balance"))
        self.comp = QSlider(Qt.Orientation.Horizontal)
        self.comp.setRange(0, 100)
        self.comp.setValue(int(self.cfg.get("comp_weight", 60)))
        self.comp.setFixedWidth(90)
        self.comp.setToolTip("How hard the builder enforces the role mix (Shai / frontline / caster / "
                             "ranged / diver targets). 0 = pure best players, 100 = strict balance.\n"
                             "Targets can be changed with a \"_composition\" block in the config roles.json.")
        g.addWidget(self.comp)
        g.addStretch(1)

        # the war date is today on every start, and follows the calendar while the app stays open
        # (unless it was changed by hand)
        self._auto_date = QDate.currentDate()
        self._date_timer = QTimer(self)
        self._date_timer.timeout.connect(self._follow_today)
        self._date_timer.start(60_000)
        for w, sig in ((self.size, "valueChanged"), (self.date, "dateChanged"), (self.weight, "valueChanged"),
                       (self.shai, "valueChanged"), (self.maxsame, "valueChanged"),
                       (self.comp, "valueChanged"), (self.flex, "valueChanged"),
                       (self.defn, "valueChanged"), (self.bsrn, "valueChanged")):
            getattr(w, sig).connect(self.rebuild)
        self.region.currentTextChanged.connect(self._source_changed)
        self.range.currentTextChanged.connect(self._source_changed)

        box = QWidget()
        outer = QVBoxLayout(box)
        outer.setContentsMargins(0, 0, 0, 0)
        # wraps onto more lines in a narrow window instead of fixing the window's minimum width
        outer.addWidget(flow_from(g, keep=(self.weight_lbl, meta_lbl)))
        self.data_lbl = QLabel()
        self.data_lbl.setObjectName("muted")
        self.data_lbl.setWordWrap(True)
        outer.addWidget(self.data_lbl)
        return box

    def _team_tab(self):
        w = QWidget()
        h = QHBoxLayout(w)
        sp = QSplitter()
        # − takes a player out, "Last NW" = node wars since they were last in the team
        # (player score, class meta, heal and GS are in the player tooltip)
        self.team_tbl = make_table(["", "#", "Player", "Last NW", "Class", "Role", "Value", "DMG", "CC", "K/D",
                                    "Notes"])
        self.team_tbl.setItemDelegateForColumn(6, ScoreDelegate(self))
        self.team_tbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.team_tbl.customContextMenuRequested.connect(lambda pos: self._ctx(self.team_tbl, pos))
        self.team_tbl.cellClicked.connect(self._team_cell)
        for i, wd in enumerate([24, 28, 130, 84, 165, 66, 92, 64, 44, 42]):
            self.team_tbl.setColumnWidth(i, wd)
        compact_rows(self.team_tbl)
        sp.addWidget(self.team_tbl)

        # second column: everyone not in the team, + puts them in
        pool = QWidget()
        pv = QVBoxLayout(pool)
        pv.setContentsMargins(0, 0, 0, 0)
        self.pool_head = QLabel("Not in the team")
        self.pool_head.setStyleSheet("font-weight:700")
        pv.addWidget(self.pool_head)
        self.pool_tbl = make_table(["", "Player", "Last NW", "Class", "Value", "Why not in"])
        self.pool_tbl.setItemDelegateForColumn(4, ScoreDelegate(self))
        self.pool_tbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.pool_tbl.customContextMenuRequested.connect(lambda pos: self._ctx(self.pool_tbl, pos))
        self.pool_tbl.cellClicked.connect(self._pool_cell)
        for i, wd in enumerate([24, 120, 84, 168, 92]):
            self.pool_tbl.setColumnWidth(i, wd)
        compact_rows(self.pool_tbl)
        pv.addWidget(self.pool_tbl, 1)
        sp.addWidget(pool)

        side = QFrame()
        side.setObjectName("card")
        sv = QVBoxLayout(side)
        self.team_head = QLabel()
        self.team_head.setObjectName("title")
        sv.addWidget(self.team_head)
        hint = QLabel("− out · + in · right-click for more")
        hint.setObjectName("muted")
        sv.addWidget(hint)
        row = QHBoxLayout()
        self.lock_btn = QPushButton("🔒 Lock in")
        self.lock_btn.setToolTip("Save this team for the war date: it stays exactly like this (even if data or "
                                 "signups change) until you unlock it, and counts for “Last NW”")
        self.lock_btn.clicked.connect(self.toggle_lock)
        row.addWidget(self.lock_btn)
        b = QPushButton("⚡ Auto-fill")
        b.setObjectName("accent")
        b.setToolTip("Best balanced team from the signed-up players only, Away marks cleared")
        b.clicked.connect(self.autofill)
        row.addWidget(b)
        sv.addLayout(row)
        self.rec_btn = QPushButton("➕ Recommend invites")
        self.rec_btn.setToolTip("Fewer signed up than the team size: show who from the whole roster would "
                                "best fill the open slots (ignores availability, changes nothing)")
        self.rec_btn.clicked.connect(self.show_recommendations)
        self.rec_btn.hide()
        sv.addWidget(self.rec_btn)
        row = QHBoxLayout()
        b = QPushButton("💬 Discord")
        b.setToolTip("Copy the team for Discord: main platoon (by role) / Flex (best rat divers) / Defense (only "
                     "players placed in Defense) / swaps / players to invite if short / bench")
        b.setObjectName("accent")
        b.clicked.connect(self.copy_discord)
        row.addWidget(b)
        b = QPushButton("📤 Share code")
        b.setToolTip("Copy a team code for the other officers: pasted into their app (📥 Import or Ctrl+V) it\n"
                     "becomes this exact team, locked in for this war date, with the same Defense / Flex.\n"
                     "Tip: 🔒 Lock in first so your own team can't change afterwards either.")
        b.clicked.connect(self.copy_team_code)
        row.addWidget(b)
        b = QPushButton("📥 Import")
        b.setToolTip("Import a team code from another officer (from the clipboard, or paste it)")
        b.clicked.connect(lambda: self.import_team_code())
        row.addWidget(b)
        sv.addLayout(row)
        self.comp_lbl = QLabel()
        self.comp_lbl.setTextFormat(Qt.TextFormat.RichText)
        sv.addWidget(self.comp_lbl)
        lab = QLabel("Classes")
        lab.setStyleSheet("font-weight:600")
        sv.addWidget(lab)
        self.cls_lbl = QLabel()
        self.cls_lbl.setWordWrap(True)
        self.cls_lbl.setTextFormat(Qt.TextFormat.RichText)
        sv.addWidget(self.cls_lbl)
        lab = QLabel("🔥 BSR targets (feed rage to)")
        lab.setStyleSheet("font-weight:600")
        sv.addWidget(lab)
        self.bsr_lbl = QLabel()
        self.bsr_lbl.setWordWrap(True)
        self.bsr_lbl.setTextFormat(Qt.TextFormat.RichText)
        sv.addWidget(self.bsr_lbl)
        self.bench_lbl = QLabel()            # the bench is the "Not in the team" list now (kept for add-ons)
        sv.addStretch(1)
        side.setMinimumWidth(280)
        sv.setSpacing(5)
        # the card grows with the team (class list, bench): scroll it instead of forcing the window height
        side_scroll = QScrollArea()
        side_scroll.setWidget(side)
        side_scroll.setWidgetResizable(True)
        side_scroll.setFrameShape(QFrame.Shape.NoFrame)
        side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        side_scroll.setMinimumWidth(320)
        sp.addWidget(side_scroll)
        sp.setStretchFactor(0, 3)
        sp.setStretchFactor(1, 2)
        sp.setStretchFactor(2, 1)
        sp.setSizes([980, 620, 330])          # scaled to the window; columns fit without scrolling sideways
        h.addWidget(sp)
        return w

    def _signups_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        bar = QWidget()
        top = FlowLayout(bar)          # wraps in a narrow window
        lab = QLabel("Node war signups")
        lab.setStyleSheet("font-size:12pt;font-weight:700")
        top.addWidget(flow_group(logo_label(30), lab))
        self.signup_info = QLabel()
        self.signup_info.setObjectName("muted")
        self.signup_info.setWordWrap(True)
        self.signup_info.setMaximumWidth(420)
        top.addWidget(self.signup_info)
        for text, fn in (("Paste screenshot  (Ctrl+V)", self.paste_signups),
                         ("Open image…", self.open_signup_image), ("Clear signups", self.clear_signups)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            top.addWidget(b)
        b = QPushButton("⚡ Auto-fill perfect team")
        b.setObjectName("accent")
        b.clicked.connect(self.autofill)
        top.addWidget(b)
        v.addWidget(bar)
        self.signup_bar = top          # add-ons insert their buttons here

        sp = QSplitter()
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        self.drop = DropArea()
        self.drop.image_dropped.connect(self.import_signup_image)
        self.drop.text_dropped.connect(self.import_signup_text)
        lv.addWidget(self.drop, 3)
        lab = QLabel("Read text (fix OCR mistakes here, or paste the signup list as text):")
        lab.setObjectName("muted")
        lab.setWordWrap(True)
        lv.addWidget(lab)
        self.ocr_text = QTextEdit()
        self.ocr_text.setAcceptRichText(False)
        self.ocr_text.setPlainText(self.cfg.get("signups", {}).get("text", ""))
        lv.addWidget(self.ocr_text, 2)
        b = QPushButton("Re-read names from text")
        b.clicked.connect(lambda: self.import_signup_text(self.ocr_text.toPlainText()))
        lv.addWidget(b)
        self.unmatched_lbl = QLabel()
        self.unmatched_lbl.setWordWrap(True)
        self.unmatched_lbl.setStyleSheet("color:#ffb35c;")
        lv.addWidget(self.unmatched_lbl)
        sp.addWidget(left)

        self.signup_tbl = make_table(["Player", "Class", "Signup", "In team", "Value", "Availability"])
        self.signup_tbl.setItemDelegateForColumn(4, ScoreDelegate(self))
        for i, wd in enumerate([160, 190, 130, 60, 100]):
            self.signup_tbl.setColumnWidth(i, wd)
        self.signup_tbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.signup_tbl.customContextMenuRequested.connect(lambda pos: self._ctx(self.signup_tbl, pos))
        sp.addWidget(self.signup_tbl)
        sp.setStretchFactor(0, 2)
        sp.setStretchFactor(1, 3)
        v.addWidget(sp, 1)
        return w

    def _parties_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        top = QHBoxLayout()
        top.addWidget(logo_label(30))
        lab = QLabel("Recommended Flex and Defense parties")
        lab.setStyleSheet("font-size:12pt;font-weight:700")
        top.addWidget(lab)
        self.parties_info = QLabel()
        self.parties_info.setObjectName("muted")
        top.addWidget(self.parties_info, 1)
        v.addLayout(top)
        b = QPushButton("Reset Defense picks")
        b.setToolTip("Forget every player put in / kept out of Defense by hand (back to automatic)")
        b.clicked.connect(self.reset_defense)
        top.addWidget(b)
        hint = QLabel("🛡 Defense: players placed in Defense (signup post, or + here) are always in it; empty slots "
                      "(up to Def in the top bar) go to the weakest classes, never Shai, Valkyrie or the rage (BSR) "
                      "classes. − takes a player out of Defense (the next weakest class fills in), + puts one in. "
                      "⚡ Flex: the best rat divers by value; size = Flex in the top bar.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        v.addWidget(hint)
        sp = QSplitter()
        heads = ["", "Player", "Class", "Role", "Value", "Tier", "Why"]      # own stats: in the player tooltip
        for attr, title in (("main_tbl", "Main platoon"), ("flex_tbl", "⚡ Flex"), ("def_tbl", "🛡 Defense")):
            box = QFrame()
            box.setObjectName("card")
            bv = QVBoxLayout(box)
            lb = QLabel(title)
            lb.setStyleSheet("font-size:11pt;font-weight:700")
            bv.addWidget(lb)
            setattr(self, attr + "_head", lb)
            t = make_table(heads)
            t.setItemDelegateForColumn(4, ScoreDelegate(self))
            t.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            t.customContextMenuRequested.connect(lambda pos, t=t: self._ctx(t, pos))
            t.cellClicked.connect(lambda r, c, t=t: self._party_cell(t, r, c))
            for i, wd in enumerate([24, 118, 150, 66, 80, 38]):
                t.setColumnWidth(i, wd)
            compact_rows(t)
            bv.addWidget(t)
            setattr(self, attr, t)
            sp.addWidget(box)
        v.addWidget(sp, 1)
        self.main_lbl = QLabel()
        self.main_lbl.setWordWrap(True)
        self.main_lbl.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(self.main_lbl)
        return w

    def _render_parties(self, st: Settings):
        for t in (self.main_tbl, self.flex_tbl, self.def_tbl):
            t.setSortingEnabled(False)
            t.setRowCount(0)
        if not self.res:
            self.parties_info.setText("")
            self.main_lbl.setText("")
            return
        plan = party_plan(self.res, st)
        order = {r: i for i, r in enumerate(["support", "frontline", "caster", "ranged", "diver"])}
        main = sorted(plan.main, key=lambda s: (order.get(s.role, 9), -s.value))
        for t, members in ((self.main_tbl, main), (self.flex_tbl, plan.flex), (self.def_tbl, plan.defense)):
            t.setRowCount(len(members))
            out = t is self.def_tbl
            for r, s in enumerate(members):
                filler = s.p.name in plan.def_filled
                kept_out = st.defense.get(s.p.name) == "out"
                t.setItem(r, 0, pick_item("−" if out else "+", False,
                                          f"Take {s.p.name} out of Defense (the next weakest class fills in)" if out
                                          else f"Put {s.p.name} in Defense"))
                t.setItem(r, 1, item(s.p.name, player_tip(s), bold=True, icon=signup_icon(s.signup)))
                t.setItem(r, 2, item(s.p.class_spec, icon=class_icon(s.meta)))
                t.setItem(r, 3, item(s.role, color=ROLE_COLORS.get(s.role)))
                t.setItem(r, 4, score_item(s.value))
                t.setItem(r, 5, tier_item(s.meta))
                why = plan.why.get(s.p.name, "") if t is not self.main_tbl else ""
                if kept_out:
                    why = ("kept out of Defense by hand · " + why).rstrip(" ·")
                t.setItem(r, 6, item(why, color="#ffb35c" if filler else "#7fe0a0" if out else
                                     "#a8979b" if kept_out else None))
        picked = len(plan.defense) - len(plan.def_filled)
        self.main_tbl_head.setText(f"Main platoon ({len(plan.main)})")
        self.flex_tbl_head.setText(f"⚡ Flex ({len(plan.flex)}/{st.flex_size})"
                                   + (f"  — {plan.flex_short} short: no more rat classes in the team"
                                      if plan.flex_short else ""))
        self.def_tbl_head.setText(f"🛡 Defense ({len(plan.defense)}/{st.def_size}) — {picked} picked, "
                                  f"{len(plan.def_filled)} filled in")
        self.parties_info.setText(f"Main {len(plan.main)} · Flex {len(plan.flex)} · Defense {len(plan.defense)}"
                                  f" · team {len(self.res.team)}/{st.size}")
        bsr = bsr_targets(self.res, st, plan)
        self.main_lbl.setText("<b>🔥 BSR targets:</b> " + ", ".join(f"{i}. {s.p.name} ({s.p.class_spec})"
                                                                   for i, (s, _) in enumerate(bsr, 1)) if bsr else "")
        for t in (self.main_tbl, self.flex_tbl, self.def_tbl):
            t.setSortingEnabled(True)

    def _party_cell(self, t: QTableWidget, r: int, c: int):
        if c == 0 and t.item(r, 1):
            self.set_defense(t.item(r, 1).text(), "out" if t is self.def_tbl else "in")

    def set_defense(self, name: str, value: str | None):
        """Defense by hand: "in" always in it, "out" never, None = automatic."""
        d = self.cfg.setdefault("defense", {})
        if value is None:
            d.pop(name, None)
        else:
            d[name] = value
        self.status.showMessage({"in": f"{name} put in Defense.", "out": f"{name} taken out of Defense.",
                                 None: f"{name}: Defense automatic again."}[value], 6000)
        QTimer.singleShot(0, self.rebuild)

    def reset_defense(self):
        self.cfg.pop("defense", None)
        self.status.showMessage("Defense back to automatic.", 6000)
        self.rebuild()

    def _subs_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        top = QHBoxLayout()
        lab = QLabel("Swaps for this war")
        lab.setStyleSheet("font-size:12pt;font-weight:700")
        top.addWidget(lab)
        top.addStretch(1)
        b = QPushButton("Clear all Away marks")
        b.clicked.connect(self.clear_away)
        top.addWidget(b)
        v.addLayout(top)
        self.swap_hint = QLabel()
        self.swap_hint.setObjectName("muted")
        self.swap_hint.setWordWrap(True)
        v.addWidget(self.swap_hint)
        self.swap_tbl = make_table(["Out (away)", "Class", "", "In (substitute)", "Class", "Why", "Value Δ"])
        self.swap_tbl.setMaximumHeight(240)
        for i, wd in enumerate([160, 190, 30, 160, 190, 220]):
            self.swap_tbl.setColumnWidth(i, wd)
        v.addWidget(self.swap_tbl)
        lab = QLabel("Substitution plan — if a starter drops, swap in:")
        lab.setStyleSheet("font-size:12pt;font-weight:700")
        v.addWidget(lab)
        self.plan_tbl = make_table(["Starter", "Class", "1st choice", "2nd choice", "3rd choice"])
        self.plan_tbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.plan_tbl.customContextMenuRequested.connect(lambda pos: self._ctx(self.plan_tbl, pos))
        for i, wd in enumerate([150, 190, 300, 300]):
            self.plan_tbl.setColumnWidth(i, wd)
        v.addWidget(self.plan_tbl, 1)
        return w

    def _roster_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        h = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter by name, class, tag…")
        self.filter.textChanged.connect(self._apply_filter)
        h.addWidget(self.filter, 1)
        self.roster_info = QLabel()
        self.roster_info.setObjectName("muted")
        h.addWidget(self.roster_info)
        v.addLayout(h)
        self.roster_tbl = make_table(["Status", "Player", "Class", "Role", "In team", "Availability",
                                      "Value", "Player", "Class meta", "Tier", "Avg DMG", "CC/war",
                                      "Avg Heal", "Ally Heal", "K/D", "Wars", "Att %", "GS", "Party", "Tags"])
        for c in (6, 7, 8):
            self.roster_tbl.setItemDelegateForColumn(c, ScoreDelegate(self))
        for i, wd in enumerate([130, 140, 180, 75, 60, 150, 95, 95, 95, 40, 82, 58, 78, 78, 46, 48, 52,
                                44, 64]):
            self.roster_tbl.setColumnWidth(i, wd)
        self.roster_tbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.roster_tbl.customContextMenuRequested.connect(lambda pos: self._ctx(self.roster_tbl, pos))
        v.addWidget(self.roster_tbl, 1)
        return w

    def _meta_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.meta_info = QLabel()
        self.meta_info.setObjectName("muted")
        self.meta_info.setWordWrap(True)
        v.addWidget(self.meta_info)
        self.meta_tbl = make_table(["Class", "Spec", "Rating", "Tier list", "Picks", "Pick rate", "K/D",
                                    "Popularity", "Performance", "Meta score", "In roster",
                                    "Avg dmg/war", "Avg CC/war"])
        for c in (7, 8, 9):
            self.meta_tbl.setItemDelegateForColumn(c, ScoreDelegate(self))
        for i, wd in enumerate([150, 95, 70, 60, 75, 55, 100, 100, 100, 100, 70, 100]):
            self.meta_tbl.setColumnWidth(i, wd)
        v.addWidget(self.meta_tbl, 1)
        return w

    def _ikusa_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        top = QHBoxLayout()
        top.addWidget(logo_label(30))
        lab = QLabel("Node war review")
        lab.setStyleSheet("font-size:12pt;font-weight:700")
        top.addWidget(lab)
        top.addStretch(1)
        b = QPushButton("Open Ikusa log…")
        b.clicked.connect(self.pick_ikusa)
        top.addWidget(b)
        b = QPushButton("Latest log")
        b.setToolTip("Load the newest *.ikusa.json from Downloads or Documents/ikusa\n"
                     "(the result CSV with the same date is loaded with it)")
        b.clicked.connect(lambda: self.open_ikusa(ikusa.latest_log()))
        top.addWidget(b)
        b = QPushButton("📋 Copy post-war report")
        b.setObjectName("accent")
        b.setToolTip("Short Discord summary: result, guild K/D, top 3 by K/D, K/D per enemy guild,\n"
                     "ball wipes and the next war's open slots. Paste it into your war channel.\n"
                     "See and tweak it in the Post-war report tab.")
        b.clicked.connect(self.copy_war_report)
        top.addWidget(b)
        v.addLayout(top)
        # second line: the war's chips (date, length, K/D, result…), wrapping in a narrow window
        chips = QWidget()
        self.ik_chips = FlowLayout(chips, 6, 4)
        self.ik_info = QLabel("No Ikusa log loaded.")
        self.ik_info.setObjectName("muted")
        row = QHBoxLayout()
        row.addWidget(chips, 1)
        row.addWidget(self.ik_info)
        v.addLayout(row)

        self.ik_tabs = QTabWidget()
        v.addWidget(self.ik_tabs, 1)
        sp = QSplitter()
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        self.ik_hint = hint = QLabel()
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        lv.addWidget(hint)
        self.ik_tbl = make_table(["Player", "Class", "Role", "Kills", "Deaths", "War K/D", "Damage", "CC",
                                  "Support", "Class K/D", "GY stats", "Score", "Verdict", "Details"])
        for i, wd in enumerate([140, 190, 75, 50, 55, 62, 70, 50, 70, 70, 64, 56, 135]):
            self.ik_tbl.setColumnWidth(i, wd)
        lv.addWidget(self.ik_tbl, 1)
        sp.addWidget(left)

        right = QTabWidget()
        comp = QWidget()
        cv = QVBoxLayout(comp)
        self.ik_notes = QLabel()
        self.ik_notes.setWordWrap(True)
        self.ik_notes.setTextFormat(Qt.TextFormat.RichText)
        cv.addWidget(self.ik_notes)
        self.ik_roles = make_table(["Role", "Present", "Wanted", "Kills", "Deaths", "K/D"])
        self.ik_roles.setMaximumHeight(185)
        cv.addWidget(self.ik_roles)
        lab = QLabel("Recruit these classes")
        lab.setStyleSheet("font-weight:700")
        cv.addWidget(lab)
        self.ik_recruit = make_table(["#", "Class", "Role", "Rating", "Why"])
        for i, wd in enumerate([36, 190, 75, 50]):
            self.ik_recruit.setColumnWidth(i, wd)
        cv.addWidget(self.ik_recruit, 1)
        right.addTab(comp, "Composition")
        self.ik_classes = make_table(["Class", "Players", "Kills", "Deaths", "K/D"])
        self.ik_classes.setColumnWidth(0, 200)
        right.addTab(self.ik_classes, "Classes this war")
        self.ik_guilds = make_table(["Enemy guild", "Our kills", "Our deaths", "K/D"])
        self.ik_guilds.setColumnWidth(0, 160)
        right.addTab(self.ik_guilds, "Enemies")
        sp.addWidget(right)
        sp.setSizes([900, 600])
        self.ik_tabs.addTab(sp, "This war")
        self.ik_tabs.addTab(self._wipes_page(), "Ball wipes")
        self.ik_tabs.addTab(self._history_page(), "History")
        self.ik_tabs.addTab(self._report_page(), "Post-war report")
        self.ik_tabs.currentChanged.connect(lambda _: self._render_history())
        self.ik_page = w
        self.war = None
        # start on the newest war log (today's once it is exported), not the one opened last time
        p = self.cfg.get("ikusa")
        cands = [c for c in (ikusa.latest_log(), Path(p) if p else None) if c and c.exists()]
        self._startup_ikusa = max(cands, key=lambda c: (ikusa.file_date(c.name) or date.min, c.stat().st_mtime)) \
            if cands else None
        return w

    # ---------------------------------------------------------------- ball wipes / history / report
    def _set_chips(self, chips):
        while self.ik_chips.count():
            it = self.ik_chips.takeAt(0)
            if it.widget():
                it.widget().hide()               # deleteLater only runs on the next event-loop pass
                it.widget().deleteLater()
        for c in chips:
            if c:
                lab = QLabel(c[0], self.ik_page if hasattr(self, "ik_page") else None)
                lab.setObjectName(c[1])
                self.ik_chips.addWidget(lab)
                lab.show()

    def _report_page(self):
        w = QWidget()
        h = QHBoxLayout(w)
        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(330)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(14, 14, 14, 14)
        cv.setSpacing(8)
        lab = QLabel("Post-war report")
        lab.setObjectName("section")
        cv.addWidget(lab)
        cv.addWidget(QLabel("Result"))
        self.ik_result = QComboBox()
        self.ik_result.setToolTip("Auto reads the fort results from the Ikusa log (newer Ikusa versions);\n"
                                  "pick one by hand if it can't tell.")
        for txt in ("Auto", "Won", "Lost", "Liberated (no winner)", "Leave out"):
            self.ik_result.addItem(txt)
        self.ik_result.currentIndexChanged.connect(lambda _: self._render_report())
        cv.addWidget(self.ik_result)
        self.shai_top = QCheckBox("Shai can be a top performer")
        self.shai_top.setChecked(bool(self.cfg.get("shai_top", True)))
        self.shai_top.setToolTip("Only for an exceptional war: support (heals/buffs given) per minute alive at or\n"
                                 "above the bar, and no more deaths than the guild's median. She then takes\n"
                                 "the 3rd spot. Needs the Ikusa result CSV.")
        cv.addWidget(self.shai_top)
        row = QHBoxLayout()
        row.addSpacing(22)
        self.shai_bar = QSpinBox()
        self.shai_bar.setRange(10, 500)
        self.shai_bar.setSingleStep(5)
        self.shai_bar.setValue(int(self.cfg.get("shai_bar_k", ikusa.SHAI_BAR_K)))
        self.shai_bar.setPrefix("≥ ")
        self.shai_bar.setSuffix("k support / min alive")
        row.addWidget(self.shai_bar, 1)
        cv.addLayout(row)
        self.shai_info = QLabel()
        self.shai_info.setObjectName("muted")
        self.shai_info.setWordWrap(True)
        cv.addWidget(self.shai_info)
        for wdg in (self.shai_top, self.shai_bar):
            (wdg.toggled if wdg is self.shai_top else wdg.valueChanged).connect(lambda _: self._render_report())
        b = QPushButton("📋 Copy to clipboard")
        b.setObjectName("accent")
        b.clicked.connect(self.copy_war_report)
        cv.addWidget(b)
        self.csv_info = QLabel()
        self.csv_info.setWordWrap(True)
        cv.addWidget(self.csv_info)
        note = QLabel("Top performers: class ignored, 10+ kills/deaths. With Ikusa's result CSV: K/D 40 % + "
                      "damage 40 % + CC 20 %; without it: K/D only. The CSV is loaded automatically when it "
                      "sits next to the log with the same date (e.g. 13.12.2026_nodewar_result.csv).\n\n"
                      "Times are Discord timestamps: everyone sees their own timezone. The war is taken to "
                      "start at 20:00 your time.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        cv.addWidget(note)
        cv.addStretch(1)
        h.addWidget(card)
        right = QVBoxLayout()
        bar = QHBoxLayout()
        lab = QLabel("Preview: how it looks in Discord")
        lab.setObjectName("muted")
        bar.addWidget(lab, 1)
        self.report_raw = QCheckBox("Show the raw text")
        self.report_raw.setToolTip("Exactly what gets copied (Discord markdown)")
        self.report_raw.toggled.connect(lambda _: self._show_report(self._report_txt))
        bar.addWidget(self.report_raw)
        right.addLayout(bar)
        self.report_view = QTextEdit()
        self.report_view.setObjectName("preview")
        self.report_view.setReadOnly(True)
        right.addWidget(self.report_view, 1)
        self._report_txt = ""
        h.addLayout(right, 1)
        return w

    def _report(self) -> str:
        if not self.war:
            return ""
        st = self.settings()
        meta = gy.MetaModel(self.data, st.tier)
        a = ikusa.analyse(self.war, self.res.scored if self.res else [], meta, st, recruit=False)
        pick = self.ik_result.currentIndex()
        result = {0: self._auto_result().text, 1: "Won", 2: "Lost", 3: "Liberated (no winner)", 4: ""}[pick]
        cur = lic.current()
        self.cfg["shai_top"], self.cfg["shai_bar_k"] = self.shai_top.isChecked(), self.shai_bar.value()
        self.shai_bar.setEnabled(self.shai_top.isChecked())
        shais = sorted(((ikusa.shai_rate(s), s) for s in self.war.stats.values() if s.is_shai),
                       key=lambda t: -t[0])
        self.shai_info.setText("Shai this war: " + ", ".join(f"{s.name} {r / 1000:.0f}k/min" for r, s in shais)
                               if shais else "")
        sp = self.war.stats_path
        self.csv_info.setText(f"<span style='color:#7fe0a0'>✔ Ikusa stats: {sp.name}</span>" if sp else
                              "<span style='color:#ffd27f'>⚠ No Ikusa result CSV with this date next to the "
                              "log: ranking by K/D only</span>")
        return ikusa.report_text(a, result, self._next_war_line(), self.wipes,
                                 cur.guild if cur else guildcheck.HOME,
                                 self.shai_bar.value() if self.shai_top.isChecked() else None)

    def _render_report(self):
        if hasattr(self, "report_view"):
            self._show_report(self._report())

    def _show_report(self, txt: str):
        self._report_txt = txt
        if not txt:
            self.report_view.setPlainText("Open an Ikusa log to build the report.")
        elif self.report_raw.isChecked():
            self.report_view.setStyleSheet("")
            self.report_view.setPlainText(txt)
        else:
            self.report_view.setStyleSheet("QTextEdit { background: #313338; color: #dbdee1; "
                                           "font-family: 'gg sans', 'Noto Sans', 'Segoe UI', sans-serif; "
                                           "font-size: 10.5pt; padding: 12px; border-radius: 8px; }")
            self.report_view.setHtml(discord_html(txt))

    def _wipes_page(self):
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        row.addWidget(QLabel("A wipe ="))
        self.wipe_n = QSpinBox()
        self.wipe_n.setRange(3, 30)
        self.wipe_n.setValue(int(self.cfg.get("wipe_n", 6)))
        self.wipe_n.setSuffix(" or more of us dead")
        row.addWidget(self.wipe_n)
        row.addWidget(QLabel("within"))
        self.wipe_s = QSpinBox()
        self.wipe_s.setRange(3, 30)
        self.wipe_s.setValue(int(self.cfg.get("wipe_s", 10)))
        self.wipe_s.setSuffix(" s")
        row.addWidget(self.wipe_s)
        for sb in (self.wipe_n, self.wipe_s):
            sb.valueChanged.connect(lambda _: self._render_wipes())
        self.wipe_info = QLabel()
        self.wipe_info.setObjectName("muted")
        row.addWidget(self.wipe_info, 1)
        v.addLayout(row)
        self.wipe_tbl = make_table(["Time", "Down", "Over", "We killed", "Where", "Died first", "Top killers",
                                    "Hurt by", "BSR targets"])
        for i, wd in enumerate([70, 50, 50, 70, 140, 330, 300, 210]):
            self.wipe_tbl.setColumnWidth(i, wd)
        self.wipe_tbl.itemSelectionChanged.connect(self._wipe_detail)
        v.addWidget(self.wipe_tbl, 3)
        card = QFrame()
        card.setObjectName("card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(12, 10, 12, 10)
        self.wipe_text = QLabel("Select a wipe to see the death order.")
        self.wipe_text.setTextFormat(Qt.TextFormat.RichText)
        self.wipe_text.setWordWrap(True)
        self.wipe_text.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        sc.setWidget(self.wipe_text)
        cl.addWidget(sc)
        card.setMaximumHeight(260)
        v.addWidget(card, 1)
        self.wipes = []
        return w

    def _render_wipes(self):
        t = self.wipe_tbl
        t.setSortingEnabled(False)
        t.setRowCount(0)
        self.cfg["wipe_n"], self.cfg["wipe_s"] = self.wipe_n.value(), self.wipe_s.value()
        war = self.war
        if not war:
            self.wipes = []
            self.wipe_info.setText("No Ikusa log loaded.")
            return
        scored = self.res.scored if self.res else []
        by = {s.p.name.casefold(): s for s in scored}
        self.wipes = ikusa.find_wipes(war, scored, self.wipe_n.value(), self.wipe_s.value(),
                                      max(1, self.bsrn.value()))
        lost = sum(w.size for w in self.wipes)
        self.wipe_info.setText(
            f"  {len(self.wipes)} wipes · {lost} of our {war.deaths} deaths "
            f"({lost / max(1, war.deaths) * 100:.0f} %) happened in them" if self.wipes else
            "  No wipes with these settings.")

        def who(fam):
            s = by.get(fam.casefold())
            return f"{fam} ({s.p.class_spec})" if s else fam

        t.setRowCount(len(self.wipes))
        for r, wp in enumerate(self.wipes):
            span = max(1, wp.end - wp.deaths[0].t)
            t.setItem(r, 0, item(wp.clock, bold=True))
            t.setItem(r, 1, num(str(wp.size), wp.size, "#ff8a8a" if wp.size >= 10 else None))
            t.setItem(r, 2, num(f"{span} s", span))
            t.setItem(r, 3, num(str(wp.kills), wp.kills, "#7fe0a0" if wp.kills >= wp.size else None))
            t.setItem(r, 4, item(wp.where or "–"))
            first = wp.deaths[0]
            ftxt = who(first.family)
            tip = f"{first.clock} {first.family} killed by {first.enemy} [{first.guild}]"
            col = None
            if wp.lead and wp.lead_gap >= 3:
                ftxt += f" · {wp.lead_gap} s early"
                tip += (f"\nDied {wp.lead_gap} s before the rest of the ball: overextended, "
                        "engaged alone, or got caught out of position.")
                col = "#ffd27f"
            t.setItem(r, 5, item(ftxt, tip, color=col))
            kt = ", ".join(f"{e} ×{n}" for e, g, n in wp.killers[:3])
            t.setItem(r, 6, item(kt, "\n".join(f"{e} [{g}]: {n}" for e, g, n in wp.killers)))
            t.setItem(r, 7, item(", ".join(f"{g} ({n})" for g, n in wp.guilds[:2])))
            bt = []
            for fam, stt in wp.bsr:
                icon = "✖" if stt.startswith("died") else "☠" if stt.startswith("already") else "✔"
                bt.append(f"{icon} {fam}")
            bad = any(not stt.startswith("alive") for _, stt in wp.bsr)
            t.setItem(r, 8, item("  ".join(bt) or "–", "\n".join(f"{f}: {s}" for f, s in wp.bsr) or
                                 "No rage-class players in this war", color="#ff8a8a" if bad else "#7fe0a0"))
        t.setSortingEnabled(True)
        if self.wipes:
            t.selectRow(0)

    def _wipe_detail(self):
        rows = self.wipe_tbl.selectionModel().selectedRows()
        if not rows or not self.wipes:
            return
        clock = self.wipe_tbl.item(rows[0].row(), 0).text()
        wp = next((w for w in self.wipes if w.clock == clock), None)
        if not wp:
            return
        by = {s.p.name.casefold(): s for s in (self.res.scored if self.res else [])}
        t0 = wp.deaths[0].t
        head = (f"<span style='font-size:11pt'><b>Wipe at {wp.clock}</b></span>"
                + (f" &nbsp;·&nbsp; {wp.where}" if wp.where else "")
                + f" &nbsp;·&nbsp; <span style='color:#ff8a8a'><b>{wp.size} down</b></span>"
                + f" &nbsp;·&nbsp; we killed {wp.kills}")
        rows = []
        for i, e in enumerate(wp.deaths, 1):
            s = by.get(e.family.casefold())
            cls = s.p.class_spec if s else ""
            rows.append(f"<tr><td align=right style='color:#a8979b'>{i}.&nbsp;</td>"
                        f"<td align=right><b>+{e.t - t0}s</b>&nbsp;&nbsp;</td>"
                        f"<td><b>{e.family}</b>&nbsp;</td><td style='color:#a8979b'>{cls}&nbsp;&nbsp;&nbsp;</td>"
                        f"<td>← {e.enemy}&nbsp;</td><td style='color:#a8979b'>[{e.guild}]</td></tr>")
        bsr = ""
        if wp.bsr:
            bsr = "<br><b>BSR targets</b>: " + " &nbsp;·&nbsp; ".join(
                f"<span style='color:{'#7fe0a0' if st.startswith('alive') else '#ff8a8a'}'>{f}: {st}</span>"
                for f, st in wp.bsr)
        self.wipe_text.setText(head + "<table cellspacing=0 cellpadding=1 style='margin-top:6px'>"
                               + "".join(rows) + "</table>" + bsr)

    def _history_page(self):
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        row.addWidget(QLabel("Last"))
        self.hist_n = QSpinBox()
        self.hist_n.setRange(2, 20)
        self.hist_n.setValue(int(self.cfg.get("history_n", 8)))
        self.hist_n.setSuffix(" wars")
        self.hist_n.valueChanged.connect(lambda _: self._render_history(force=True))
        row.addWidget(self.hist_n)
        b = QPushButton("Import Ikusa logs…")
        b.setToolTip("Add older *.ikusa.json files to the history (every log you open is saved automatically)")
        b.clicked.connect(self.import_wars)
        row.addWidget(b)
        b = QPushButton("Open folder")
        b.setToolTip("The saved war logs; delete a file there to drop a war from the history")
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(ikusa.archive_dir()))))
        row.addWidget(b)
        self.hist_info = QLabel()
        self.hist_info.setObjectName("muted")
        self.hist_info.setWordWrap(True)
        row.addWidget(self.hist_info, 1)
        v.addLayout(row)
        hint = QLabel("War score 100 = their class average that war (adjusted for how hard the war was). "
                      "Trend bars run oldest → newest, · = didn't play. Strong guilds = guilds that won the "
                      "exchange against us that war; weak = guilds we beat clearly.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        v.addWidget(hint)
        self.hist_tbl = make_table(["Player", "Class", "Wars", "Trend", "Avg", "Last", "Change",
                                    "K/D vs strong", "K/D vs weak", "Note"])
        for i, wd in enumerate([150, 200, 55, 150, 55, 55, 120, 105, 95]):
            self.hist_tbl.setColumnWidth(i, wd)
        v.addWidget(self.hist_tbl, 1)
        self._hist_key = None
        return w

    def _render_history(self, force: bool = False):
        if not hasattr(self, "hist_tbl") or self.ik_tabs.currentIndex() != 2:
            return
        n = self.hist_n.value()
        self.cfg["history_n"] = n
        files = sorted(p.name for p in ikusa.archive_dir().glob("*.ikusa.json"))
        key = (tuple(files), n, id(self.res), self.tier())
        if key == self._hist_key and not force:
            return
        self._hist_key = key
        t = self.hist_tbl
        t.setSortingEnabled(False)
        t.setRowCount(0)
        wars = ikusa.archived(n)
        if not wars:
            self.hist_info.setText("  No wars saved yet: open an Ikusa log (it's saved here automatically) "
                                   "or Import Ikusa logs….")
            return
        meta = gy.MetaModel(self.data, self.tier())
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            trs = ikusa.trends(wars, self.res.scored if self.res else [], meta, self.settings())
        finally:
            QApplication.restoreOverrideCursor()
        self.hist_info.setText(f"  {len(wars)} wars: " + ", ".join(f"{w.day:%d %b}" for w in wars)
                               + f"  ·  {len(files)} saved in total")
        lab_col = {"Improving": "#7fe0a0", "Dropping off": "#ff8a8a", "Steady": "#f2eded", "New": "#a8979b"}
        t.setRowCount(len(trs))
        for r, tr in enumerate(trs):
            s = tr.s
            t.setItem(r, 0, item(tr.family, player_tip(s) if s else "Not in the roster CSV", bold=True))
            t.setItem(r, 1, item(s.p.class_spec if s else "?", icon=class_icon(s.meta) if s and s.meta else None))
            t.setItem(r, 2, num(f"{tr.attended}/{len(wars)}", tr.attended))
            tip = "\n".join(f"{d:%a %d %b}: " + (f"score {p * 100:.0f} · K/D {k:.2f}" if p is not None else "—")
                            for d, p, k in zip(tr.days, tr.points, tr.kd))
            t.setItem(r, 3, num("", tr.slope))
            t.item(r, 3).setToolTip(tip)
            t.setCellWidget(r, 3, spark_label(tr.points, tip))
            t.setItem(r, 4, num(f"{tr.avg * 100:.0f}", tr.avg))
            last = next((p for p in reversed(tr.points) if p is not None), None)
            t.setItem(r, 5, num(f"{last * 100:.0f}" if last is not None else "–", last or 0))
            arrow = {"Improving": "↑ ", "Dropping off": "↓ ", "Steady": "→ "}.get(tr.label, "")
            t.setItem(r, 6, item(arrow + tr.label, f"{tr.slope * 100:+.0f} score per war",
                                 color=lab_col[tr.label], bold=tr.label in ("Improving", "Dropping off")))
            for c, (k, d) in ((7, tr.strong), (8, tr.weak)):
                kd = k / d if d else float(k)
                t.setItem(r, c, num(f"{kd:.2f}" if k + d else "–", kd if k + d else -1,
                                    None if k + d < 8 else "#7fe0a0" if kd >= 1 else "#ff8a8a"))
                t.item(r, c).setToolTip(f"{k} kills / {d} deaths")
            t.setItem(r, 9, item(tr.note, tr.note, color="#ffd27f" if tr.note else None))
        t.setSortingEnabled(True)

    def import_wars(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Import Ikusa node war logs", str(Path.home() / "Downloads"),
                                                "Ikusa logs (*.ikusa.json *.json);;All files (*)")
        added, bad = 0, []
        for p in paths:
            try:
                war = ikusa.load(p)
            except Exception as e:  # noqa: BLE001
                bad.append(f"{Path(p).name}: {e}")
                continue
            if not self._guild_allowed("Ikusa war log", guildcheck.ikusa_foreign, war,
                                       [pl.name for pl in self.players]):
                continue
            if ikusa.archive(war):
                added += 1
        if bad:
            QMessageBox.warning(self, "Some logs were skipped", "\n".join(bad))
        if paths:
            self.status.showMessage(f"{added} war log(s) in the history", 6000)
            self.ik_tabs.setCurrentIndex(2)
            self._render_history(force=True)

    def _auto_result(self) -> ikusa.WarResult:
        cur = lic.current()
        return ikusa.war_result(self.war, cur.guild if cur else guildcheck.HOME) if self.war else \
            ikusa.WarResult("", "")

    def _follow_today(self):
        today = QDate.currentDate()
        if today != self._auto_date:
            if self.date.date() == self._auto_date:
                self.date.setDate(today)
            self._auto_date = today

    def _next_war_line(self) -> str:
        st = self.settings()
        status = self.cfg.get("signups", {}).get("status", {})
        ts = ikusa.war_start_epoch(st.war_date)
        head = f"Next war {ikusa.discord_time(ts, 'F')} ({ikusa.discord_time(ts, 'R')}) · T{st.tier}"
        if not status:
            return f"{head}: {st.size} slots, sign up!"
        signed = sum(1 for v in status.values() if v == su.SIGNED)
        open_ = max(0, st.size - signed)
        return (f"{head}: {open_} open slots ({signed}/{st.size} signed up)" if open_ else
                f"{head}: full ({signed}/{st.size} signed up), sign up for the bench!")

    def copy_war_report(self):
        if not self.war:
            QMessageBox.information(self, "No war log", "Open an Ikusa log first.")
            return
        txt = self._report()
        QApplication.clipboard().setText(txt)
        self._show_report(txt)
        self.status.showMessage("Post-war report copied: paste it into Discord", 8000)
        if self.ik_result.currentIndex() == 0 and not self._auto_result().text:
            self.status.showMessage("Report copied without a result: the log has no fort results, "
                                    "pick Won/Lost to include it", 10000)

    def apply_branding(self):
        """Cotton branding + theme, or the neutral look when a valid key is active."""
        cur = lic.current()
        BRAND["cotton"] = cur is None
        app = QApplication.instance()
        app.setStyleSheet(QSS if branded() else QSS_PLAIN)
        app.setWindowIcon(QIcon(str(Path(__file__).with_name("icon.png" if branded() else "nwtb.png"))))
        refresh_logos()
        for w in (self.brand_lbl, self.sign_lbl, self.brand_status, self.kofi_lbl):
            w.setVisible(branded())
        self.key_btn.setText("KEY" if branded() else f"🔑 {cur.guild}")
        self.key_btn.setToolTip(kofi_html() if branded() else f"Licensed to {cur.guild}")
        self.setWindowTitle(("Cotton · " if branded() else "") + f"Node War Team Builder {__version__}")
        if getattr(self, "fort_tab", None) is not None:
            self.fort_tab.rebrand()

    def _cotton_gate(self, source: str, guild: str) -> bool:
        """Lock the app until THANK YOU COTTON! is typed (data from another guild)."""
        self.show()
        return CottonGate(self, source, guild).exec() == QDialog.DialogCode.Accepted

    def _guild_allowed(self, source: str, check, *args) -> bool:
        """Cotton mode: other guilds need the captcha. Licensed: other guilds are blocked."""
        cur = lic.current()
        if cur:
            g = check(*args, home=cur.guild)
            if g:
                self.show()
                QMessageBox.critical(self, "Blocked: different guild",
                                     f"This key is registered to <b>{cur.guild}</b>.<br>This {source} is "
                                     f"from <b>{g}</b>, so it can't be used with this key.")
                return False
            return True
        g = check(*args)
        return not g or self._cotton_gate(source, g)

    def pick_ikusa(self):
        start = str(self.war.path.parent if self.war else Path.home() / "Downloads")
        path, _ = QFileDialog.getOpenFileName(self, "Open Ikusa node war log", start,
                                              "Ikusa logs (*.ikusa.json *.json);;All files (*)")
        if path:
            self.open_ikusa(path)

    def open_ikusa(self, path, switch: bool = True):
        if not path:
            if switch:
                QMessageBox.information(self, "No Ikusa log", "No *.ikusa.json in your Downloads folder.")
            return
        try:
            war = ikusa.load(path)
        except Exception as e:
            if switch:
                QMessageBox.critical(self, "Could not read Ikusa log", f"{path}\n\n{e}")
            return
        if not self._guild_allowed("Ikusa war log", guildcheck.ikusa_foreign, war,
                                   [p.name for p in self.players]):
            return
        self.war = war
        self.cfg["ikusa"] = str(path)
        try:
            ikusa.archive(war)            # every opened war goes into the History
        except OSError:
            pass
        if switch:
            self.tabs.setCurrentWidget(self.ik_page)
        self.rebuild()

    def _render_ikusa(self, meta: gy.MetaModel):
        for t in (self.ik_tbl, self.ik_roles, self.ik_recruit, self.ik_classes, self.ik_guilds):
            t.setSortingEnabled(False)
            t.setRowCount(0)
        war = self.war
        if not war:
            self.ik_info.setText("No Ikusa log loaded: Open Ikusa log… (*.ikusa.json)")
            self.ik_notes.setText("")
            self._set_chips([])
            self._render_report()
            self._render_wipes()
            self._render_history()
            return
        auto = self._auto_result()
        self.ik_result.setItemText(0, f"Auto: {auto.text}" if auto.text else "Auto: unknown (log has no fort results)")
        st = self.settings()
        scored = self.res.scored if self.res else []
        a = ikusa.analyse(war, scored, meta, st)
        kd = war.kills / max(1, war.deaths)
        self._set_chips([
            (f"{ikusa.en_date(war.day)} {war.day.year}", "chip"),
            (war.region.replace("_", " ").title(), "chip") if war.region and war.region != "demo" else None,
            (f"{war.minutes:.0f} min", "chip"),
            (f"{len(war.players)} players", "chip"),
            (f"{war.kills} / {war.deaths} · K/D {kd:.2f}", "chipGood" if kd >= 1 else "chipBad"),
            ("+ stats CSV", "chip") if war.stats else None,
            (auto.text.split(" (")[0], "chipGood" if auto.outcome == "won" else "chipBad") if auto.text else None,
        ])
        self.ik_info.setText(f"  judged with Tier {st.tier} class data")
        self.ik_info.setToolTip(f"{war.path}\n{war.start}–{war.end} (Ikusa clock) · {war.alliance or '?'}")
        self.ik_hint.setText(
            "Score 100 = their class average. Judged on this war's Ikusa stats vs the GuildYapper class/spec "
            "average per war: attackers 45 % damage + 35 % K/D (adjusted for how hard the war was) + 20 % CC "
            "(heals/buffs count 20 % when that helps); "
            "Shai 60 % support + 25 % K/D + 15 % CC; then 85 % this war + 15 % GuildYapper stats. "
            "≥120 above average, ≤80 underperformed." if war.stats else
            "Score 100 = exactly their class average: 60 % this war's K/D vs the GuildYapper class/spec average "
            "(adjusted for how hard the war was) + 40 % their GuildYapper stats vs class (damage first). "
            "≥120 above average, ≤80 underperformed. Put Ikusa's result CSV next to the log to judge on this "
            "war's damage, CC and support.")

        vcol = {ikusa.ABOVE: "#7fe0a0", ikusa.AVERAGE: "#f2eded", ikusa.BELOW: "#ff8a8a"}
        t = self.ik_tbl
        t.setRowCount(len(a.players))
        for r, v in enumerate(a.players):
            s, pw = v.s, v.pw
            t.setItem(r, 0, item(pw.family, player_tip(s) if s else "Not in the roster CSV", bold=True))
            csr = war.stats.get(pw.family.casefold())
            t.setItem(r, 1, item(s.p.class_spec if s else f"{csr.cls} ({csr.spec})" if csr else "?",
                                 icon=class_icon(s.meta) if s else None))
            t.setItem(r, 2, item(s.role if s else "", color=ROLE_COLORS.get(s.role) if s else None))
            t.setItem(r, 3, num(str(pw.kills), pw.kills))
            t.setItem(r, 4, num(str(pw.deaths), pw.deaths))
            t.setItem(r, 5, num(f"{pw.kd:.2f}", pw.kd))
            cs = war.stats.get(pw.family.casefold())
            for c, val in ((6, cs.damage if cs else None), (7, cs.cc if cs else None),
                           (8, cs.support if cs else None)):
                t.setItem(r, c, num(ikusa._short(val) if val is not None else "–", val if val is not None else -1))
            ckd = s.meta.per_war.get("kd") if s and s.meta else None
            t.setItem(r, 9, num(f"{ckd:.2f}" if ckd else "–", ckd or 0))
            gs = s.perf * 100 if s and s.p.wars > 0 else None
            t.setItem(r, 10, num(f"{gs:.0f}" if gs is not None else "–", gs or 0))
            t.setItem(r, 11, num(f"{v.score * 100:.0f}", v.score, vcol[v.verdict]))
            t.setItem(r, 12, item(v.verdict, v.why, color=vcol[v.verdict], bold=v.verdict != ikusa.AVERAGE))
            t.setItem(r, 13, item(v.why, v.why))
        t.setSortingEnabled(True)

        n_above = sum(v.verdict == ikusa.ABOVE for v in a.players)
        n_below = sum(v.verdict == ikusa.BELOW for v in a.players)
        self.ik_notes.setText(
            f"<b><span style='color:#7fe0a0'>{n_above} above average</span> · "
            f"<span style='color:#ff8a8a'>{n_below} underperformed</span></b><br>"
            + "<br>".join("• " + n for n in a.notes))

        t = self.ik_roles
        t.setRowCount(len(a.roles))
        for r, rs in enumerate(a.roles):
            t.setItem(r, 0, item(rs.role.capitalize(), color=ROLE_COLORS.get(rs.role), bold=True))
            short = rs.target and rs.present < rs.target * 0.6
            over = rs.target and rs.present > rs.target * 1.5
            t.setItem(r, 1, num(str(rs.present), rs.present, "#ff8a8a" if short else "#ffd27f" if over else None))
            t.setItem(r, 2, num(str(rs.target), rs.target))
            t.setItem(r, 3, num(str(rs.kills), rs.kills))
            t.setItem(r, 4, num(str(rs.deaths), rs.deaths))
            t.setItem(r, 5, num(f"{rs.kd:.2f}" if rs.present else "–", rs.kd))

        t = self.ik_recruit
        t.setRowCount(len(a.recruit))
        for r, rc in enumerate(a.recruit):
            m = rc.s.meta
            dim = None if rc.pick else "#a8979b"
            t.setItem(r, 0, num(str(r + 1) if rc.pick else "alt", r))
            t.setItem(r, 1, item(rc.s.p.name, m.tier_note, bold=rc.pick, color=dim, icon=class_icon(m)))
            t.setItem(r, 2, item(rc.s.role, color=ROLE_COLORS.get(rc.s.role)))
            t.setItem(r, 3, tier_item(m))
            t.setItem(r, 4, item(rc.why.split(", ")[0], rc.why))

        t = self.ik_classes
        t.setRowCount(len(a.classes))
        for r, (cs, n, k, d) in enumerate(a.classes):
            t.setItem(r, 0, item(cs))
            t.setItem(r, 1, num(str(n), n))
            t.setItem(r, 2, num(str(k), k))
            t.setItem(r, 3, num(str(d), d))
            t.setItem(r, 4, num(f"{k / d if d else k:.2f}", k / d if d else k))
        t.setSortingEnabled(True)

        t = self.ik_guilds
        gl = sorted(war.guilds.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))
        t.setRowCount(len(gl))
        for r, (g, (k, d)) in enumerate(gl):
            t.setItem(r, 0, item(g, bold=True))
            t.setItem(r, 1, num(str(k), k))
            t.setItem(r, 2, num(str(d), d))
            t.setItem(r, 3, num(f"{k / d if d else k:.2f}", k / d if d else k,
                                "#7fe0a0" if k >= d else "#ff8a8a"))
        t.setSortingEnabled(True)
        self._render_wipes()
        self._render_history()
        self._render_report()

    # ---------------------------------------------------------------- data
    def tier(self) -> int:
        return self.tier_group.checkedId()

    def _tier_changed(self, t):
        self.size.blockSignals(True)
        self.size.setValue(int(self.cfg.get("size", {}).get(str(t), DEFAULT_SIZE[t])))
        self.size.blockSignals(False)
        self.rebuild()

    def _source_changed(self):
        self._load_meta_cache()
        self.rebuild()
        if gy.cache_age_s(self.data) > gy.MAX_AGE_S:
            self.update_data()

    def _load_meta_cache(self):
        self.data = gy.load_cached(self.region.currentText(), self.range.currentText())
        _icon_cache.clear()

    def pick_csv(self):
        start = str(self.csv_path.parent if self.csv_path else Path.home() / "Downloads")
        path, _ = QFileDialog.getOpenFileName(self, "Open GuildYapper roster export", start,
                                              "CSV files (*.csv);;All files (*)")
        if path:
            self.open_csv(path)

    def load_latest(self):
        p = latest_roster_csv()
        if not p:
            QMessageBox.information(self, "No roster found",
                                    "No guild-yapper-roster-*.csv in your Downloads folder.\n"
                                    "Export it from guildyapper.com → Roster → Export CSV.")
            return
        self.open_csv(str(p))

    def open_csv(self, path: str):
        try:
            players = load_csv(path)
        except Exception as e:
            QMessageBox.critical(self, "Could not read roster", f"{path}\n\n{e}")
            return
        if not self._guild_allowed("roster CSV", guildcheck.csv_foreign, players):
            return
        self.players = players
        self.csv_path = Path(path)
        try:
            exp = export_date(path).strftime("%d %b %Y")
        except Exception:
            exp = "?"
        self.file_lbl.setText(f"  {self.csv_path.name}  ·  {len(self.players)} members  ·  exported {exp}")
        self.file_lbl.setToolTip(str(self.csv_path))
        self.rebuild()

    def update_data(self):
        if self._thread:
            return
        self.upd_btn.setEnabled(False)
        self.prog.show()
        self._thread = QThread(self)
        self._worker = Updater(self.region.currentText(), self.range.currentText())
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(lambda m: self.status.showMessage("GuildYapper: " + m))
        self._worker.done.connect(self._update_done)
        self._thread.start()

    def _update_done(self, data, err):
        self._thread.quit()
        self._thread.wait()
        self._thread = None
        self.prog.hide()
        self.upd_btn.setEnabled(True)
        if err:
            self.status.showMessage(f"Update failed: {err} — using cached data", 10000)
            if not self.data:
                QMessageBox.warning(self, "GuildYapper update failed", err)
        else:
            self.data = data
            _icon_cache.clear()
            self.status.showMessage("GuildYapper data updated", 6000)
        self.rebuild()

    # ---------------------------------------------------------------- build + render
    def settings(self) -> Settings:
        qd = self.date.date()
        day = date(qd.year(), qd.month(), qd.day())
        parties = dict(self.cfg.get("signups", {}).get("party", {}))
        parties.update(teams.locked_parties(day))          # a locked / shared team keeps its Defense & Flex
        return Settings(tier=self.tier(), size=self.size.value(),
                        war_date=day,
                        meta_weight=self.weight.value() / 100, shai_per=self.shai.value(),
                        max_same_class=self.maxsame.value(), flex_size=self.flex.value(),
                        def_size=self.defn.value(), bsr_size=self.bsrn.value(),
                        parties=parties,
                        overrides=dict(self.cfg.get("overrides", {})),
                        signups=dict(self.cfg.get("signups", {}).get("status", {})),
                        comp_weight=self.comp.value() / 100,
                        locked=teams.locked_names(day),
                        defense=dict(self.cfg.get("defense", {})))

    def rebuild(self, *_):
        if self._building:
            return
        self._building = True
        try:
            w = self.weight.value()
            self.weight_lbl.setText(f"{100 - w}/{w}")
            st = self.settings()
            meta = gy.MetaModel(self.data, st.tier)
            self._data_label(meta)
            self.res = build(self.players, meta, st) if self.players else None
            self.warn.setText("  ".join("⚠ " + x for x in (self.res.warnings if self.res else
                                                            ["Open a GuildYapper roster CSV to start."])))
            self.warn.setVisible(bool(self.warn.text()))
            self._render_team(st)
            self._render_subs()
            self._render_parties(st)
            self._render_roster()
            self._render_signups()
            self._render_meta(meta)
            self._render_ikusa(meta)
            self._save_cfg()
        finally:
            self._building = False

    def _data_label(self, meta: gy.MetaModel):
        if not self.data:
            self.data_lbl.setText("No GuildYapper class data cached yet.")
            return
        age = gy.cache_age_s(self.data)
        ago = f"{age/60:.0f} min" if age < 3600 else f"{age/3600:.1f} h" if age < 172800 else f"{age/86400:.0f} days"
        cov = meta.coverage or {}
        self.data_lbl.setText(
            f"GuildYapper {self.data.get('region')} · last {self.data.get('range')} · updated {ago} ago · "
            f"Tier {meta.tier}: {cov.get('wars', 0)} wars, {cov.get('playerWars', 0)} player-wars, "
            f"{cov.get('players', 0)} players")

    def _render_team(self, st: Settings):
        t = self.team_tbl
        t.setSortingEnabled(False)
        t.setRowCount(0)
        res = self.res
        locked = st.locked is not None
        hist = teams.history(teams.load_locks(), teams.ikusa_teams(ikusa.archive_dir()))

        def last_nw(name):
            k = teams.wars_ago(name, hist, st.war_date)
            col = "#a8979b" if k is None else "#7fe0a0" if k == 1 else "#f2eded" if k <= 3 else "#ffb35c"
            return num(teams.label(k, bool(hist)), k if k is not None else 999, col)

        self._render_pool(st, locked, last_nw)
        at = teams.locked_at(st.war_date) if locked else None
        self.lock_btn.setText("🔓 Unlock" if locked else "🔒 Lock in")
        self.lock_btn.setToolTip(
            f"Locked in for {st.war_date:%a %d %b}" + (f" at {datetime.fromtimestamp(at):%d %b %H:%M}" if at else "")
            + ". Unlock to change the team." if locked else
            f"Save this team for {st.war_date:%a %d %b}: it stays exactly like this (even if data or signups "
            "change) until you unlock it, and counts for “Last NW”")
        self.lock_btn.setEnabled(bool(res) or locked)
        if not res:
            self.comp_lbl.setText("")
            self.rec_btn.hide()
            self.team_head.setText("—")
            self.cls_lbl.setText("")
            self.bsr_lbl.setText("")
            self.bench_lbl.setText("")
            return
        swapped_in = {n.p.name: o.p.name for o, n, _ in res.swaps if n}
        plan = party_plan(res, st)
        flex_names = {x.p.name for x in plan.flex}
        def_names = {x.p.name for x in plan.defense}
        bsr = bsr_targets(res, st, plan)
        bsr_rank = {s.p.name: i for i, (s, _) in enumerate(bsr, 1)}
        t.setRowCount(len(res.team))
        for r, s in enumerate(res.team):
            p = s.p
            t.setItem(r, 0, pick_item("−", locked, f"Take {p.name} out of the team (marks them Away; the best "
                                      "bench player fills the slot)"))
            t.setItem(r, 1, num(str(r + 1), r))
            nm = item(p.name, player_tip(s), bold=True, icon=signup_icon(s.signup))
            t.setItem(r, 2, nm)
            t.setItem(r, 3, last_nw(p.name))
            t.setItem(r, 4, item(p.class_spec, icon=class_icon(s.meta)))
            t.setItem(r, 5, item(s.role, color=ROLE_COLORS.get(s.role)))
            t.setItem(r, 6, score_item(s.value))
            t.setItem(r, 7, num(f"{p.dmg / 1000:,.0f}k" if p.dmg is not None else "–", p.dmg or 0))
            t.setItem(r, 8, num(f"{p.ccs:.0f}" if p.ccs is not None else "–", p.ccs or 0))
            t.setItem(r, 9, num(f"{p.kd:.2f}" if p.kd is not None else "–", p.kd or 0))
            notes = []
            if p.name in bsr_rank:
                notes.append(f"🔥 BSR #{bsr_rank[p.name]}")
            if p.name in swapped_in:
                notes.append(f"⇄ in for {swapped_in[p.name]}")
            if st.defense.get(p.name) == "in":
                notes.append("🛡 Defense (by hand)")
            elif s.locked:
                notes.append("🛡 Defense (locked)")
            elif p.name in def_names:
                notes.append("🛡 Defense (filler)")
            elif p.name in flex_names:
                notes.append("⚡ Flex")
            if s.override == MUST:
                notes.append("must play")
            notes += [x for x in p.tags if x.lower() in ("reliable", "new", "old gear")]
            t.setItem(r, 10, item(" · ".join(notes), color="#7fd3ff" if p.name in swapped_in else None))
            if p.name in swapped_in:
                for c in range(t.columnCount()):
                    if t.item(r, c):
                        t.item(r, c).setBackground(QBrush(QColor("#33202a")))
        t.setSortingEnabled(True)
        t.sortByColumn(t.horizontalHeader().sortIndicatorSection(), t.horizontalHeader().sortIndicatorOrder())

        self.team_head.setText(f"Tier {st.tier} · {len(res.team)}/{st.size} · {st.war_date:%a %d %b}"
                               + (" · 🔒" if locked else ""))
        missing = st.size - len(res.team)
        self.rec_btn.setVisible(missing > 0 and bool(st.signups))
        self.rec_btn.setText(f"➕ Recommend invites ({missing} open)")
        roles = {}
        for s in res.team:
            roles[s.role] = roles.get(s.role, 0) + 1
        rows = []
        for role in ["support", "frontline", "caster", "ranged", "diver"]:
            n = roles.get(role, 0)
            tgt = res.targets.get(role)
            w = int(160 * n / max(1, len(res.team)))
            ncol = "#ff8a8a" if tgt and n < tgt * 0.6 else "#ffd27f" if tgt and n > tgt * 1.5 else "#f2eded"
            rows.append(f"<tr><td style='color:{ROLE_COLORS[role]};font-weight:700;padding-right:8px'>"
                        f"{role.capitalize()}</td><td><table cellspacing=0 cellpadding=0><tr>"
                        f"<td width={max(w, 1)} height=10 bgcolor='{ROLE_COLORS[role]}'></td>"
                        f"<td width={160 - w} bgcolor='#2e2125'></td></tr></table></td>"
                        f"<td style='padding-left:8px'><font color='{ncol}'><b>{n}</b></font>"
                        + (f" <span style='color:#a8979b'>/ {tgt}</span>" if tgt is not None else "")
                        + "</td></tr>")
        avg = sum(s.value for s in res.team) / max(1, len(res.team))
        dm = [s.p.dmg for s in res.team if s.p.dmg is not None]
        cc = [s.p.ccs for s in res.team if s.p.ccs is not None]
        ah = [s.p.ally_heal for s in res.team if s.p.ally_heal is not None]
        nodata = len(res.team) - len(dm)
        self.comp_lbl.setText(
            f"<table cellspacing=3>{''.join(rows)}</table>"
            f"<table cellspacing=2>"
            f"<tr><td>Avg DMG / player</td><td align=right><b>{(sum(dm) / len(dm) if dm else 0):,.0f}</b></td></tr>"
            f"<tr><td>Team DMG / war</td><td align=right><b>{sum(dm):,.0f}</b></td></tr>"
            f"<tr><td>Team CC / war</td><td align=right><b>{sum(cc):,.0f}</b></td></tr>"
            f"<tr><td>Team ally heal / war</td><td align=right><b>{sum(ah):,.0f}</b></td></tr>"
            f"<tr><td>Average value</td><td align=right><b>{avg*100:.0f}</b></td></tr></table>"
            + (f"<span style='color:#a8979b'>{nodata} player(s) without war stats not counted</span>"
               if nodata else ""))

        counts: dict[str, list] = {}
        for s in res.team:
            counts.setdefault(s.p.class_spec, [0, s.meta])[0] += 1
        parts = []
        for cs, (n, m) in sorted(counts.items(), key=lambda kv: (-kv[1][0], kv[0])):
            lab = m.tier_label if m else "–"
            short = cs.replace("(Awakening)", "Awk").replace("(Succession)", "Succ").replace("(Ascension)", "Asc")
            parts.append(f"{n}× {short}" + (f" <span style='color:{TIER_COLORS.get(lab, '#888')}'>[{lab}]</span>"
                                           if lab != "–" else ""))
        self.cls_lbl.setText(" · ".join(parts))
        self.bsr_lbl.setText("<br>".join(
            f"{i}. <b>{s.p.name}</b> <span style='color:#a8979b'>{s.p.class_spec} · {why}</span>"
            for i, (s, why) in enumerate(bsr, 1))
            or "<span style='color:#a8979b'>no rage-target class in the team</span>" if st.bsr_size else
            "<span style='color:#a8979b'>off (BSR = 0)</span>")

    def _render_pool(self, st: Settings, locked: bool, last_nw):
        """Everyone not in the team: the bench first, then who can't play and why."""
        t = self.pool_tbl
        t.setSortingEnabled(False)
        t.setRowCount(0)
        res = self.res
        if not res:
            self.pool_head.setText("Not in the team")
            return
        rows = [(s, "Bench" + (" · class rule (pick by hand)" if s.rule_bench else "")
                 + (" · signed up" if s.signup == su.SIGNED else "")) for s in res.bench] + \
               [(s, "Away (manual)" if s.override == AWAY else (s.unavailable or "Unavailable")) for s in res.out]
        self.pool_head.setText(f"Not in the team ({len(rows)})" + (" · 🔒 unlock to change" if locked else ""))
        t.setRowCount(len(rows))
        for r, (s, why) in enumerate(rows):
            t.setItem(r, 0, pick_item("+", locked, f"Put {s.p.name} in the team (Must play; the weakest "
                                      "player who isn't Must play / Defense leaves)"))
            t.setItem(r, 1, item(s.p.name, player_tip(s), bold=True, icon=signup_icon(s.signup)))
            t.setItem(r, 2, last_nw(s.p.name))
            t.setItem(r, 3, item(s.p.class_spec, icon=class_icon(s.meta)))
            t.setItem(r, 4, score_item(s.value))
            t.setItem(r, 5, item(why, color=None if why.startswith("Bench") else "#ffb35c"))
        t.setSortingEnabled(True)

    def _team_cell(self, r: int, c: int):
        if c == 0 and self.team_tbl.item(r, 2):
            self.team_remove(self.team_tbl.item(r, 2).text())

    def _pool_cell(self, r: int, c: int):
        if c == 0 and self.pool_tbl.item(r, 1):
            self.team_add(self.pool_tbl.item(r, 1).text())

    def _is_locked(self) -> bool:
        if self.settings().locked is None:
            return False
        self.status.showMessage("The team is locked in for this date: 🔓 Unlock it first.", 6000)
        return True

    def team_remove(self, name: str):
        if not self._is_locked():
            self.set_override(name, AWAY)
            self.status.showMessage(f"{name} taken out of the team (Away). + in “Not in the team” puts them "
                                    "back.", 8000)

    def team_add(self, name: str):
        if not self._is_locked():
            self.set_override(name, MUST)
            self.status.showMessage(f"{name} put in the team (Must play).", 8000)

    def toggle_lock(self):
        day = self.settings().war_date
        if teams.locked_names(day) is not None:
            teams.unlock(day)
            self.status.showMessage(f"Team for {day:%a %d %b} unlocked.", 6000)
        elif self.res and self.res.team:
            teams.lock(day, [s.p.name for s in self.res.team], {s.p.name: s.party for s in self.res.team})
            self.status.showMessage(f"Team locked in for {day:%a %d %b} ({len(self.res.team)} players).", 8000)
        self.rebuild()

    def copy_team_code(self):
        res, st = self.res, self.settings()
        if not res or not res.team:
            self.status.showMessage("No team to share yet.", 6000)
            return
        defense = {s.p.name for s in party_plan(res, st).defense}          # picked, by hand and fillers
        parties = {s.p.name: s.party for s in res.team if s.party and s.party != "Main"
                   and not s.party.lower().startswith("def")}
        parties.update({n: "Defense" for n in defense})
        code = teams.encode_code(st.war_date, st.tier, st.size, st.flex_size, st.def_size,
                                 guildcheck.csv_guild(self.players) or "", [s.p.name for s in res.team], parties)
        QApplication.clipboard().setText(f"🛡 Team for {st.war_date:%a %d %b} ({len(res.team)} players), paste "
                                         f"into Node War Team Builder: {code}")
        self.status.showMessage(f"Team code copied ({len(res.team)} players, {st.war_date:%a %d %b}). Paste it "
                                "in Discord; officers import it with 📥 Import or Ctrl+V.", 10000)

    def import_team_code(self, text: str | None = None) -> bool:
        """Turn a shared team code into the same team here, locked in for its war date."""
        if text is None:
            text = QApplication.clipboard().text()
            try:
                teams.decode_code(text)
            except ValueError:
                text, ok = QInputDialog.getMultiLineText(self, "Import team code",
                                                         "Paste the team code (the whole Discord message is fine):")
                if not ok or not text.strip():
                    return False
        try:
            c = teams.decode_code(text)
        except ValueError as e:
            QMessageBox.warning(self, "Team code", str(e))
            return False
        if not self.players:
            QMessageBox.information(self, "No roster", "Load the roster CSV first.")
            return False
        if not self._guild_allowed("team code", guildcheck.code_foreign, c["guild"]):
            return False
        known = {p.name for p in self.players}
        missing = [n for n in c["names"] if n not in known]
        day = c["day"]
        old = teams.locked_names(day)
        if old is not None and old != c["names"]:
            ask = QMessageBox.question(self, "Replace locked team?",
                                       f"A different team is already locked in for {day:%a %d %b}.\n"
                                       "Replace it with the imported one?")
            if ask != QMessageBox.StandardButton.Yes:
                return False
        teams.lock(day, c["names"], {n: c["parties"].get(n, "Main") for n in c["names"]})
        for w, v in ((self.size, c["size"]), (self.flex, c["flex"]), (self.defn, c["defense"])):
            w.blockSignals(True)
            w.setValue(v)
            w.blockSignals(False)
        self.tier_group.button(c["tier"]).setChecked(True)
        self.date.blockSignals(True)
        self.date.setDate(QDate(day.year, day.month, day.day))
        self.date.blockSignals(False)
        self.rebuild()
        self.tabs.setCurrentIndex(0)
        msg = f"Imported the team for {day:%a %d %b}: {len(c['names']) - len(missing)} players, locked in."
        if missing:
            msg += f" Not in your roster: {', '.join(missing[:6])}" + ("…" if len(missing) > 6 else "") + \
                   " (load the latest roster CSV)."
        self.status.showMessage(msg, 15000)
        return True

    def _render_subs(self):
        res = self.res
        t = self.swap_tbl
        t.setRowCount(0)
        p = self.plan_tbl
        p.setRowCount(0)
        if not res:
            return
        aways = [s for s in res.baseline if s.override == AWAY]
        self.swap_hint.setText(
            "Nobody from the best team is marked Away. Right-click a player in Team / Roster / the plan "
            "below → “Mark Away” and the best replacement is picked automatically." if not aways else
            f"{len(res.swaps)} starter(s) marked Away — replacements below are already in the Team tab.")
        if not res.bench and any(res.sub_plan.values()):
            self.swap_hint.setText(self.swap_hint.text() + "  Everyone who signed up is already in the team, "
                                   "so backups in orange haven't signed up yet: ping them if a starter drops.")
        t.setRowCount(len(res.swaps))
        for r, (o, n, why) in enumerate(res.swaps):
            t.setItem(r, 0, item(o.p.name, player_tip(o), color="#ff8a8a", bold=True))
            t.setItem(r, 1, item(o.p.class_spec, icon=class_icon(o.meta)))
            t.setItem(r, 2, item("➜"))
            if n:
                t.setItem(r, 3, item(n.p.name, player_tip(n), color="#7fe0a0", bold=True))
                t.setItem(r, 4, item(n.p.class_spec, icon=class_icon(n.meta)))
                t.setItem(r, 6, num(f"{(n.value - o.value)*100:+.0f}", n.value - o.value))
            else:
                t.setItem(r, 3, item("— nobody available —", color="#ffb35c"))
            t.setItem(r, 5, item(why))
        p.setRowCount(len(res.team))
        for r, s in enumerate(res.team):
            p.setItem(r, 0, item(s.p.name, player_tip(s), bold=True))
            p.setItem(r, 1, item(s.p.class_spec, icon=class_icon(s.meta)))
            for i, sub in enumerate(res.sub_plan.get(s.p.name, [])):
                it = item(f"{sub.s.p.name} — {sub.s.p.class_spec}  ({sub.reason})", player_tip(sub.s),
                          icon=class_icon(sub.s.meta))
                it.setToolTip(f"{sub.s.p.name} — {sub.s.p.class_spec} ({sub.reason})<br>" + player_tip(sub.s))
                if "⚠" in sub.reason:          # not signed up yet: ping them
                    it.setForeground(QBrush(QColor("#ffb35c")))
                elif "same class" in sub.reason:
                    it.setForeground(QBrush(QColor("#7fe0a0")))
                p.setItem(r, 2 + i, it)
        p.resizeColumnsToContents()

    def _render_roster(self):
        t = self.roster_tbl
        t.setSortingEnabled(False)
        t.setRowCount(0)
        res = self.res
        if not res:
            return
        team = {s.p.name for s in res.team}
        rows = sorted(res.scored, key=lambda s: (s.p.name not in team, not s.available, -s.value))
        t.setRowCount(len(rows))
        for r, s in enumerate(rows):
            p = s.p
            combo = TableCombo()
            combo.addItems(OVERRIDES)
            combo.setCurrentText(s.override)
            combo.currentTextChanged.connect(lambda v, n=p.name: self.set_override(n, v))
            t.setCellWidget(r, 0, combo)
            sort_key = NumItem("", OVERRIDES.index(s.override))
            t.setItem(r, 0, sort_key)
            t.setItem(r, 1, item(p.name, player_tip(s), bold=p.name in team, icon=signup_icon(s.signup)))
            t.setItem(r, 2, item(p.class_spec, icon=class_icon(s.meta)))
            t.setItem(r, 3, item(s.role, color=ROLE_COLORS.get(s.role)))
            t.setItem(r, 4, item("✔" if p.name in team else "", color="#7fe0a0"))
            if s.override == AWAY:
                av, col = "Away (manual)", "#ff8a8a"
            elif s.unavailable and s.override in (FORCE, MUST):
                av, col = f"forced ({s.unavailable})", "#ffd27f"
            elif s.unavailable:
                av, col = s.unavailable, "#ff8a8a"
            else:
                av, col = "available", "#7fe0a0"
            t.setItem(r, 5, item(av, color=col))
            t.setItem(r, 6, score_item(s.value))
            t.setItem(r, 7, score_item(s.player_score))
            t.setItem(r, 8, score_item(s.meta.score if s.meta else 0.0))
            t.setItem(r, 9, tier_item(s.meta))
            t.setItem(r, 10, num(f"{p.dmg:,.0f}" if p.dmg is not None else "–", p.dmg or 0))
            t.setItem(r, 11, num(f"{p.ccs:.0f}" if p.ccs is not None else "–", p.ccs or 0))
            t.setItem(r, 12, num(f"{p.healing:,.0f}" if p.healing is not None else "–", p.healing or 0))
            t.setItem(r, 13, num(f"{p.ally_heal:,.0f}" if p.ally_heal is not None else "–",
                                 p.ally_heal or 0))
            t.setItem(r, 14, num(f"{p.kd:.2f}" if p.kd is not None else "–", p.kd or 0))
            t.setItem(r, 15, num(str(p.wars), p.wars))
            t.setItem(r, 16, num(f"{p.attendance:.0f}", p.attendance))
            t.setItem(r, 17, num(str(p.gearscore), p.gearscore))
            t.setItem(r, 18, item(p.party))
            t.setItem(r, 19, item("; ".join(p.tags), "; ".join(p.tags)))
        t.setSortingEnabled(True)
        n_av = sum(1 for s in res.scored if s.available)
        self.roster_info.setText(f"{len(res.scored)} members · {n_av} available · {len(res.team)} in team")
        self._apply_filter()

    def _render_signups(self):
        t = self.signup_tbl
        t.setSortingEnabled(False)
        t.setRowCount(0)
        sg = self.cfg.get("signups", {})
        status = sg.get("status", {})
        counts = {k: sum(1 for v in status.values() if v == k) for k in su.STATUSES}
        if status:
            self.signup_info.setText(
                f"  ✔ {counts[su.SIGNED]} signed · ~ {counts[su.TENTATIVE]} tentative · "
                f"? {counts[su.UNDECIDED]} undecided · ✖ {counts[su.CANT]} can't"
                + (f"  ·  read {sg['imported']}" if sg.get("imported") else ""))
        else:
            self.signup_info.setText("  No signups yet: paste a screenshot of the signup post.")
        um = sg.get("unmatched", [])
        self.unmatched_lbl.setText(
            ("Not on the roster / not recognised: " + ", ".join(f"{n} ({su.LABELS.get(s, s)})" for n, s in um)
             + "  (right-click a player to set their signup by hand)") if um else "")
        res = self.res
        if not res:
            return
        team = {s.p.name for s in res.team}
        order = {su.SIGNED: 0, su.TENTATIVE: 1, None: 2, su.UNDECIDED: 3, su.CANT: 4}
        rows = sorted(res.scored, key=lambda s: (order.get(s.signup, 2), s.p.name not in team, -s.value))
        t.setRowCount(len(rows))
        for r, s in enumerate(rows):
            t.setItem(r, 0, item(s.p.name, player_tip(s), bold=s.p.name in team, icon=signup_icon(s.signup)))
            t.setItem(r, 1, item(s.p.class_spec, icon=class_icon(s.meta)))
            combo = TableCombo()
            combo.addItems([su.LABELS[None]] + [su.LABELS[k] for k in su.STATUSES])
            combo.setCurrentText(su.LABELS.get(s.signup, su.LABELS[None]))
            combo.currentIndexChanged.connect(
                lambda i, n=s.p.name: self.set_signup(n, None if i == 0 else su.STATUSES[i - 1]))
            t.setCellWidget(r, 2, combo)
            t.setItem(r, 2, NumItem("", order.get(s.signup, 2)))
            t.setItem(r, 3, item("✔" if s.p.name in team else "", color="#7fe0a0"))
            t.setItem(r, 4, score_item(s.value))
            av = "Away (manual)" if s.override == AWAY else \
                s.unavailable or "available"
            t.setItem(r, 5, item(av, color="#7fe0a0" if av == "available" else "#ff8a8a"))
        t.setSortingEnabled(True)

    def _apply_filter(self):
        q = self.filter.text().lower().strip()
        t = self.roster_tbl
        for r in range(t.rowCount()):
            text = " ".join(t.item(r, c).text().lower() for c in (1, 2, 3, 5, 18, 19) if t.item(r, c))
            t.setRowHidden(r, bool(q) and q not in text)

    def _render_meta(self, meta: gy.MetaModel):
        t = self.meta_tbl
        t.setSortingEnabled(False)
        t.setRowCount(0)
        if not meta.ok:
            self.meta_info.setText("No GuildYapper data yet — press “Update GuildYapper data”.")
            return
        cov = meta.coverage
        self.meta_info.setText(
            f"Tier {meta.tier} capped node wars, {self.data.get('region')}, last {self.data.get('range')}: "
            f"{cov.get('wars')} wars, {cov.get('playerWars')} player-wars ({cov.get('firstWar')} → "
            f"{cov.get('lastWar')}). Rating = 50% GuildYapper capped tier list + 50% measured performance "
            f"(per-war damage 60% · CC 25% · K/D 15%, ranked against specs of the same role, so tanks aren't judged against Rangers). Meta score = "
            f"40% popularity + 60% rating (Shai: tier list only). Hover a rating for the breakdown.")
        in_roster: dict[tuple, int] = {}
        if self.res:
            for s in self.res.scored:
                if s.meta:
                    k = (s.meta.class_id, s.meta.spec)
                    in_roster[k] = in_roster.get(k, 0) + 1
        rows = meta.ranked()
        t.setRowCount(len(rows))
        for r, m in enumerate(rows):
            t.setItem(r, 0, item(m.class_name, icon=class_icon(m), bold=True))
            t.setItem(r, 1, item(m.spec.capitalize() + (" ⚠" if m.low_sample else ""),
                                 "low sample size" if m.low_sample else None))
            t.setItem(r, 2, tier_item(m))
            li = NumItem(m.list_label, m.list_idx if m.list_idx is not None else 9)
            li.setForeground(QBrush(QColor(TIER_COLORS.get(m.list_label, "#888"))))
            li.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            t.setItem(r, 3, li)
            t.setItem(r, 4, num(str(m.picks), m.picks))
            t.setItem(r, 5, num(f"{m.pick_rate*100:.1f}%", m.pick_rate))
            t.setItem(r, 6, num(f"{m.kd:.2f}" if m.kd else "–", m.kd or 0))
            t.setItem(r, 7, score_item(m.pop_n))
            t.setItem(r, 8, score_item(m.perf_n))
            t.setItem(r, 9, score_item(m.score))
            n = in_roster.get((m.class_id, m.spec), 0)
            t.setItem(r, 10, num(str(n) if n else "", n, "#7fe0a0"))
            dmg = m.per_war.get("damage")
            t.setItem(r, 11, num(f"{dmg:,.0f}" if dmg else "–", dmg or 0))
            cc = m.per_war.get("ccs")
            t.setItem(r, 12, num(f"{cc:.0f}" if cc else "–", cc or 0))
        t.setSortingEnabled(True)

    # ---------------------------------------------------------------- actions
    def set_override(self, name: str, value: str):
        ov = self.cfg.setdefault("overrides", {})
        if value == AUTO:
            ov.pop(name, None)
        else:
            ov[name] = value
        QTimer.singleShot(0, self.rebuild)   # don't destroy the combo inside its own signal

    # ---------------------------------------------------------------- signups
    def paste_signups(self):
        md = QApplication.clipboard().mimeData()
        if md.hasText() and teams.CODE_PREFIX in md.text():
            self.import_team_code(md.text())
            return
        if md.hasImage():
            self.import_signup_image(QImage(QApplication.clipboard().image()))
        elif md.hasUrls() and md.urls() and md.urls()[0].isLocalFile() and \
                not QImage(md.urls()[0].toLocalFile()).isNull():
            self.import_signup_image(QImage(md.urls()[0].toLocalFile()))
        elif md.hasText() and md.text().strip():
            self.import_signup_text(md.text())
        else:
            self.status.showMessage("Clipboard has no image or text. Copy the signup screenshot first.", 6000)

    def open_signup_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open signup screenshot", str(Path.home() / "Pictures"),
                                              "Images (*.png *.jpg *.jpeg *.webp *.bmp);;All files (*)")
        if path:
            self.import_signup_image(QImage(path))

    def import_signup_image(self, img: QImage):
        if img.isNull():
            return
        self.tabs.setCurrentIndex(1)
        self.drop.show_image(img)
        if not su.tesseract_ok():
            QMessageBox.warning(self, "OCR not available",
                                "Reading screenshots needs Tesseract OCR.\nArch: sudo pacman -S tesseract "
                                "tesseract-data-eng\nWindows: install UB-Mannheim Tesseract and add it to PATH."
                                "\n\nYou can still paste the signup list as text.")
            return
        path = cache_dir() / "signups.png"
        img.save(str(path))
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            text = su.ocr_image(path)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Could not read screenshot", str(e))
            return
        QApplication.restoreOverrideCursor()
        self.import_signup_text(text)

    def import_signup_text(self, text: str):
        if not self.players:
            QMessageBox.information(self, "No roster", "Load the roster CSV first.")
            return
        self.ocr_text.setPlainText(text)
        parsed = su.parse(text, [p.name for p in self.players])
        if not self._guild_allowed("signup list", guildcheck.signups_foreign, parsed):
            return
        if not parsed.status:
            self.status.showMessage("No roster names found in that text.", 8000)
            return
        self.cfg["signups"] = {"status": parsed.status, "party": parsed.party,
                               "unmatched": parsed.unmatched, "text": text,
                               "imported": datetime.now().strftime("%a %d %b %H:%M")}
        self.tabs.setCurrentIndex(1)
        self.rebuild()
        n = sum(1 for v in parsed.status.values() if v == su.SIGNED)
        self.status.showMessage(f"Read {len(parsed.status)} players from the signups, {n} signed up.", 8000)

    def set_signup(self, name: str, status: str | None):
        st = self.cfg.setdefault("signups", {}).setdefault("status", {})
        if status is None:
            st.pop(name, None)
        else:
            st[name] = status
        QTimer.singleShot(0, self.rebuild)

    def clear_signups(self):
        self.cfg.pop("signups", None)
        self.ocr_text.clear()
        self.drop.setPixmap(QPixmap())
        self.drop.setText("Paste a signup screenshot here\n\nCtrl+V · drag & drop · Open image…")
        self.rebuild()

    def autofill(self):
        """Best balanced team from the signed-up players (everyone available if no signups)."""
        if not self.res or self._is_locked():
            return
        has = bool(self.cfg.get("signups", {}).get("status"))
        ov = self.cfg.setdefault("overrides", {})
        for k in [k for k, v in ov.items() if v == AWAY]:
            ov.pop(k)
        self.rebuild()
        self.tabs.setCurrentIndex(0)
        res = self.res
        msg = f"Auto-filled {len(res.team)}/{self.size.value()}"
        if has:
            msg += " from signed-up players"
        else:
            msg += " (no signups pasted yet, so from everyone available)"
        self.status.showMessage(msg + f" · bench {len(res.bench)}", 10000)

    def clear_away(self):
        ov = self.cfg.setdefault("overrides", {})
        for k in [k for k, v in ov.items() if v == AWAY]:
            ov.pop(k)
        self.rebuild()

    def _ctx(self, table: QTableWidget, pos):
        idx = table.indexAt(pos)
        if not idx.isValid():
            return
        col = 2 if table is self.team_tbl else 0 if table in (self.plan_tbl, self.signup_tbl) else 1
        name_item = table.item(idx.row(), col)
        if not name_item:
            return
        name = name_item.text()
        menu = QMenu(self)
        cur = self.cfg.get("overrides", {}).get(name, AUTO)
        for label in OVERRIDES:
            a = QAction(("✓ " if label == cur else "   ") + (f"Mark {label}" if label == AWAY else label), self)
            a.triggered.connect(lambda _=False, v=label: self.set_override(name, v))
            menu.addAction(a)
        menu.addSeparator()
        cur_su = self.cfg.get("signups", {}).get("status", {}).get(name)
        sub = menu.addMenu("Signup")
        for k in [None] + su.STATUSES:
            a = QAction(("✓ " if k == cur_su else "   ") + su.LABELS[k], self)
            a.triggered.connect(lambda _=False, v=k: self.set_signup(name, v))
            sub.addAction(a)
        cur_def = self.cfg.get("defense", {}).get(name)
        sub = menu.addMenu("🛡 Defense")
        for k, label in ((None, "Automatic"), ("in", "Put in Defense"), ("out", "Keep out of Defense")):
            a = QAction(("✓ " if k == cur_def else "   ") + label, self)
            a.triggered.connect(lambda _=False, v=k: self.set_defense(name, v))
            sub.addAction(a)
        if self.res and table not in (self.roster_tbl, self.signup_tbl):
            subs = self.res.sub_plan.get(name, [])
            if subs:
                menu.addSeparator()
                hdr = menu.addAction("Best subs:")
                hdr.setEnabled(False)
                for sub in subs:
                    menu.addAction(f"  {sub.s.p.name} — {sub.s.p.class_spec} ({sub.reason})").setEnabled(False)
        menu.exec(table.viewport().mapToGlobal(pos))

    def show_recommendations(self):
        if not self.res:
            return
        st = self.settings()
        recs = recommend_invites(self.res, st)
        classes = recommend_classes(self.res, st, gy.MetaModel(self.data, st.tier))
        dlg = RecommendDialog(self, recs, classes, st.size - len(self.res.team))
        dlg.show()
        self._rec_dlg = dlg          # keep a reference; the dialog is non-modal

    def copy_discord(self):
        if not self.res:
            return
        QApplication.clipboard().setText(discord_text(self.res, self.settings()))
        self.status.showMessage("Team copied to clipboard", 4000)

    def closeEvent(self, e):
        self._save_cfg()
        if getattr(self, "fort_tab", None) is not None:
            self.fort_tab.shutdown()
        if self._thread:
            self._thread.quit()
            self._thread.wait(3000)
        super().closeEvent(e)


def run(csv_path: str | None = None):
    app = QApplication(sys.argv)
    app.setApplicationName("GuildYapper Team Builder")
    app.setDesktopFileName("guildyapper-team-builder")
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("icon.png"))))
    problems = lic.integrity_problems()
    if problems:
        box = QMessageBox(QMessageBox.Icon.Critical, "Modified copy",
                          "This copy of Node War Team Builder was modified and won't start.<br><br>"
                          + "<br>".join(problems[:8]) + "<br><br>Reinstall the original files.")
        box.setIconPixmap(cotton_logo(120))
        box.exec()
        sys.exit(1)
    w = Main(csv_path)
    w.show()
    sys.exit(app.exec())
