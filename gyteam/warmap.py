"""War map: where our kills and deaths happened, drawn on the node map.

Live: follows the Ikusa log while the war runs; each kill/death shows for a few minutes (5 by default),
fading, then disappears so the map stays readable. After the war: the whole war with a time slider.
Positions are world x, z from the Ikusa log (Event.pos). Logs from older Ikusa versions have none.

The background is the game's world map (its radar images, (c) Pearl Abyss) as 256 px tiles from
exi66/bdo-map-tiles, downloaded when first shown and kept in the cache folder; never shipped with the app.
"""
from __future__ import annotations

import html as _h
import io
import json
import math
import os
import queue
import re
import statistics
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QPushButton, QSlider,
                             QSpinBox, QSplitter, QTabWidget, QToolTip, QVBoxLayout, QWidget)

from . import __version__, guildcheck, ikusa
from . import license as lic
from .gui import item, make_table
from .paths import cache_dir

KILL, DEATH = "#4fd08a", "#ff5c6a"
OUR_FORT, ENEMY_FORT = "#2f8fd6", "#c3263b"
HOT_S = 15                      # live: marks newer than this get a ring

# World map tiles, zoom 1-7 (7 = the radar's own 1 px = 100 world units). See exi66/bdo-map-tiles build.py.
TILE_URL = "https://exi66.github.io/bdo-map-tiles/{z}/{x}_{y}.webp"
ORIGIN = (17152, 18048)          # zoom-7 pixel of world (0, 0); pixel y grows south
WORLD_PX = (32000, 30720)        # zoom-7 pixels that have tiles; the rest is open sea
SEA = QColor(30, 54, 56)
SEA_TILE = "sea"
MAP_CREDIT = "Map © Pearl Abyss · tiles: exi66/bdo-map-tiles"


def tile_px(x: float, z: float, zoom: int) -> tuple[float, float]:
    k = 2 ** (zoom - 7)
    return (ORIGIN[0] + x / 100) * k, (ORIGIN[1] - z / 100) * k


def _http_get(url: str) -> bytes | None:
    """Tile bytes, None when the server has no such tile (open sea)."""
    req = urllib.request.Request(url, headers={"User-Agent": f"NodeWarTeamBuilder/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


class Tiles(QObject):
    """Map tiles: memory -> disk cache -> download (background threads). get() never blocks on the network."""
    ready = pyqtSignal()
    MEM = 192                    # tiles kept decoded (~50 MB)

    def __init__(self, folder: Path, fetch=_http_get, threads: int = 4):
        super().__init__()
        self.folder, self.fetch, self.threads = Path(folder), fetch, threads
        self.mem: OrderedDict = OrderedDict()
        self.sea: set = set()
        self.pending: set = set()
        self.retry_at = 0.0
        self.offline = False
        self.q: queue.LifoQueue = queue.LifoQueue()     # newest request first: what's on screen now
        for _ in range(threads):
            threading.Thread(target=self._worker, daemon=True).start()

    def path(self, z, x, y) -> Path:
        return self.folder / str(z) / f"{x}_{y}.webp"

    def cached(self, z, x, y):
        """Only what's already decoded (for a blurry stand-in while a sharper tile loads)."""
        return self.mem.get((z, x, y))

    def get(self, z: int, x: int, y: int):
        """QPixmap, SEA_TILE, or None while it loads (`ready` fires when it's there)."""
        k = 2 ** (z - 7)
        if not (0 <= x * 256 < WORLD_PX[0] * k and 0 <= y * 256 < WORLD_PX[1] * k):
            return SEA_TILE
        key = (z, x, y)
        if key in self.mem:
            self.mem.move_to_end(key)
            return self.mem[key]
        if key in self.sea:
            return SEA_TILE
        p = self.path(*key)
        if p.exists():
            try:
                pm = _decode(p.read_bytes())
            except OSError:
                pm = None
            if pm is not None:
                self.mem[key] = pm
                while len(self.mem) > self.MEM:
                    self.mem.popitem(last=False)
                return pm
            try:
                p.unlink()                  # damaged file: fetch it again
            except OSError:
                pass
        if key not in self.pending and time.monotonic() >= self.retry_at:
            self.pending.add(key)
            self.q.put(key) if self.threads else self._load(key)
        return None

    def _worker(self):
        while True:
            self._load(self.q.get())

    def _load(self, key):
        z, x, y = key
        try:
            data = self.fetch(TILE_URL.format(z=z, x=x, y=y))
            if data is None:
                self.sea.add(key)
            else:
                p = self.path(*key)
                p.parent.mkdir(parents=True, exist_ok=True)
                tmp = p.with_name(f"{p.name}.{threading.get_ident()}.part")
                tmp.write_bytes(data)
                os.replace(tmp, p)
            self.offline = False
        except Exception:                   # offline / server trouble: try again in 30 s
            self.offline = True
            self.retry_at = time.monotonic() + 30
        finally:
            self.pending.discard(key)
            self.ready.emit()


def _decode(data: bytes) -> QPixmap | None:
    img = QImage.fromData(data)
    if img.isNull():                        # Qt without its WebP plugin: Pillow reads it
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(data)).convert("RGBA")
            img = QImage(im.tobytes(), im.width, im.height, 4 * im.width, QImage.Format.Format_RGBA8888).copy()
        except Exception:
            return None
    return None if img.isNull() else QPixmap.fromImage(img)


_TILES: Tiles | None = None


def shared_tiles() -> Tiles:
    global _TILES
    if _TILES is None:
        _TILES = Tiles(cache_dir() / "maptiles")
    return _TILES


# --------------------------------------------------------------------------- logic
class LiveClock:
    """'Now' in the log's own clock (seconds since midnight), so the PC's time zone doesn't matter.

    It jumps to the newest event when one arrives and runs on wall time in between. `lag` = seconds since
    the file was last written, so an old log's events are already old. Never runs backwards.
    """

    def __init__(self):
        self.t: float | None = None
        self.mono = 0.0

    def reset(self):
        self.t = None

    def update(self, last_t: int | None, mono: float, lag: float = 0.0):
        if last_t is None or (self.t is not None and last_t <= self.t):
            return
        base = mono - max(0.0, lag)
        cur = self.now(base)
        self.t, self.mono = (max(last_t, cur) if cur is not None else last_t), base

    def now(self, mono: float) -> float | None:
        return None if self.t is None else self.t + (mono - self.mono)


def recent(events: list[ikusa.Event], now: float, window: float) -> list[tuple[ikusa.Event, float]]:
    """Events of the last `window` seconds with their age, newest first."""
    out = [(e, max(0.0, now - e.t)) for e in events if e.t >= now - window]
    return sorted(out, key=lambda ea: ea[1])


def fade(age: float, window: float) -> float:
    """Opacity: 1 when new, 0.25 just before it disappears."""
    return 1.0 - 0.75 * min(1.0, max(0.0, age / window if window else 1.0))


def replay_events(events: list[ikusa.Event], t: float, trail: float | None = None, family: str = "",
                  kills: bool = True, deaths: bool = True) -> list[ikusa.Event]:
    lo = t - trail if trail else -math.inf
    fam = family.casefold()
    return [e for e in events if lo <= e.t <= t and (kills if e.kill else deaths)
            and (not fam or e.family.casefold() == fam)]


def read_log(path: Path) -> ikusa.War | None:
    """None while Ikusa is still writing it (or it's gone): keep showing the last good read."""
    try:
        return ikusa.load(path)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def describe(e: ikusa.Event) -> str:
    g = f" ({e.guild})" if e.guild and e.guild != "?" else ""
    return f"{e.clock}  {e.family} killed {e.enemy}{g}" if e.kill else f"{e.clock}  {e.family} died to {e.enemy}{g}"


# --------------------------------------------------------------------------- map widget
def _fort_icon(p: QPainter, q: QPointF, fill: str = "#c3263b", k: float = 1.0):
    """A fort badge with a white tower, like the game's fort icon."""
    p.setPen(QPen(QColor("#12080a"), 1.2))
    p.setBrush(QColor(fill))
    p.drawRoundedRect(QRectF(q.x() - 7 * k, q.y() - 8 * k, 14 * k, 16 * k), 3 * k, 3 * k)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#fff4ee"))
    p.drawRect(QRectF(q.x() - 3.5 * k, q.y() - 1.5 * k, 7 * k, 6 * k))
    for dx in (-3.5, -0.75, 2):
        p.drawRect(QRectF(q.x() + dx * k, q.y() - 4 * k, 1.5 * k, 2.5 * k))


class MapView(QWidget):
    """Node map (world x east, z north) with kill/death marks. Wheel = zoom, drag = move,
    double-click = fit, click a mark = pick it."""
    picked = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumSize(320, 240)
        self.nodes: dict[str, tuple[float, float]] = {}
        self.sites: dict[str, tuple[float, float]] = {}
        self.marks: list[tuple[ikusa.Event, float, bool]] = []      # event, opacity, ring
        self.labels = True
        self.empty = ""
        self.cx, self.cz, self.s = 0.0, 0.0, 0.0003
        self.user_moved = False
        self._fit_pts: list[tuple[float, float]] = []
        self._press = None
        self.tiles: Tiles | None = None
        self.map_opacity = 0.5               # the game map is dimmed so the marks stand out
        self.forts: list[tuple[FortInfo, tuple | None]] = []     # fort, its holder at the shown time

    def set_tiles(self, tiles: Tiles | None):
        self.tiles = tiles
        if tiles is not None:
            tiles.ready.connect(self.update)

    # view
    def set_places(self, sites, nodes):
        self.sites, self.nodes = dict(sites), dict(nodes)
        self.update()

    def set_forts(self, forts: list[FortInfo], t: float):
        """The forts, coloured by who holds each at time t."""
        new = [(f, f.holder(t)) for f in forts]
        if new != self.forts:
            self.forts = new
            self.update()

    def set_marks(self, marks, empty: str = ""):
        self.marks, self.empty = [m for m in marks if m[0].pos], empty
        self.update()

    def fit(self, pts=None, force=False):
        """Frame these points (else the war's fort sites, else the world). Kept until the user moves the map."""
        if pts is not None:
            self._fit_pts = list(pts)
        if self.user_moved and not force:
            return
        self.user_moved = False
        pts = self._fit_pts or [f.pos for f, _ in self.forts] or list(self.sites.values()) or \
            list(self.nodes.values())
        if not pts:
            return
        xs, zs = [p[0] for p in pts], [p[1] for p in pts]
        span_x, span_z = max(max(xs) - min(xs), 25000), max(max(zs) - min(zs), 25000)
        self.cx, self.cz = (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2
        self.s = 0.8 * min(max(self.width(), 1) / span_x, max(self.height(), 1) / span_z)
        self.update()

    def to_screen(self, x, z) -> QPointF:
        return QPointF(self.width() / 2 + (x - self.cx) * self.s, self.height() / 2 - (z - self.cz) * self.s)

    def _near(self, pos: QPointF, r=12.0) -> list[ikusa.Event]:
        hits = []
        for e, a, _ in self.marks:
            p = self.to_screen(*e.pos)
            d = math.hypot(p.x() - pos.x(), p.y() - pos.y())
            if d <= r:
                hits.append((d, -e.t, e))
        return [e for _, _, e in sorted(hits, key=lambda h: (h[0], h[1]))]

    def _place_tip(self, pos: QPointF, r=14.0) -> str:
        """Tooltip for the fort under the mouse: holder and capture history."""
        best = None
        for f, h in self.forts:
            q = self.to_screen(*f.pos)
            d = math.hypot(q.x() - pos.x(), q.y() - pos.y())
            if d <= r and (best is None or d < best[0]):
                best = (d, f, h)
        if not best:
            return ""
        _, f, h = best
        clock = lambda t: ikusa.Event(int(t), True, "", "", "").clock          # noqa: E731
        lines = [f"{f.name} fort ({f.territory})"]
        if h:
            lines.append(f"held by {holder_name(h)}" + (" (us)" if h[3] else "")
                         + f" since {clock(h[0])}, taken by {h[2]}")
        else:
            lines.append("nobody has taken it yet" if f.captures else "no captures in the log")
        lines.append({"measured": "position: measured", "this log": "position: where the capturing players were",
                      "approx.": "position: APPROXIMATE (its node; not measured yet)"}[f.where])
        if f.captures:
            lines.append("")
            lines += [f"{clock(t)}  {g or '?'}  ({who})" for t, g, who, _ in f.captures[-8:]]
        return "\n".join(lines)

    # painting
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#0f0b0d"))
        shown = self.tiles is not None and self.map_opacity > 0 and self._map(p, w, h)
        if not shown:
            self._grid(p, w, h)
        small = QFont(self.font())
        small.setPointSizeF(8)
        bold = QFont(small)
        bold.setBold(True)
        vis = QRectF(-60, -20, w + 120, h + 40)
        # names of the tier's other Node War nodes (no other places: the map has its own landmarks)
        other = [(n, self.to_screen(*self.sites[n])) for n in node_labels(self.sites, [f for f, _ in self.forts])]
        other = [(n, q) for n, q in other if vis.contains(q)]
        for _, q in other:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#9a9088"))
            p.drawEllipse(q, 2.6, 2.6)
        # the forts, where they stand: blue = held by us, red = held by an enemy, grey = nobody / unknown
        forts = [(f, hold, self.to_screen(*f.pos)) for f, hold in self.forts]
        forts = [(f, hold, q) for f, hold, q in forts if vis.contains(q)]
        for f, hold, q in forts:
            p.setOpacity(0.6 if f.where == "approx." else 1.0)
            _fort_icon(p, q, OUR_FORT if hold and hold[3] else ENEMY_FORT if hold else "#7c828c", 1.15)
        p.setOpacity(1.0)
        # kills and deaths, oldest first so the newest sit on top
        p.setFont(small)
        named = []
        for e, a, ring in sorted(self.marks, key=lambda m: m[0].t):
            q = self.to_screen(*e.pos)
            if not vis.contains(q):
                continue
            p.setOpacity(a)
            col = QColor(KILL if e.kill else DEATH)
            if ring:
                p.setPen(QPen(col, 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(q, 12, 12)
            if e.kill:
                p.setPen(QPen(QColor("#0f0b0d"), 1))
                p.setBrush(col)
                p.drawEllipse(q, 5, 5)
            else:
                for pen in (QPen(QColor("#0f0b0d"), 5.5), QPen(col, 2.6)):
                    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                    p.setPen(pen)
                    p.drawLine(q + QPointF(-5, -5), q + QPointF(5, 5))
                    p.drawLine(q + QPointF(-5, 5), q + QPointF(5, -5))
            if self.labels and (ring or a >= 0.9):
                named.append((e, q, col))
        p.setOpacity(1.0)
        # names of the fresh (or picked) marks, newest first, skipping any that would overlap
        fm = p.fontMetrics()
        taken: list[QRectF] = []
        for e, q, col in sorted(named, key=lambda n: -n[0].t):
            r = QRectF(fm.boundingRect(e.family)).translated(q + QPointF(8, -6))
            if any(r.intersects(t) for t in taken):
                continue
            taken.append(r)
            p.setPen(QColor(18, 14, 16, 200))
            p.drawText(q + QPointF(9, -5), e.family)
            p.setPen(col.lighter(130))
            p.drawText(q + QPointF(8, -6), e.family)
        p.setFont(bold)
        fm = p.fontMetrics()
        # name above the fort, holder below it; zoomed out, a label that would cover another is left out
        p.setFont(bold)
        fm = p.fontMetrics()
        taken = [QRectF(q.x() - 8, q.y() - 9, 16, 18) for _, _, q in forts]      # never over a fort icon

        def label(txt, at, col):
            r = QRectF(fm.boundingRect(txt)).translated(at).adjusted(-2, -1, 2, 1)
            if any(r.intersects(t) for t in taken):
                return
            taken.append(r)
            p.setPen(QColor(12, 9, 10, 230))
            p.drawText(at + QPointF(1, 1), txt)
            p.setPen(QColor(col))
            p.drawText(at, txt)

        for f, hold, q in forts:
            name = f.name + (" (approx.)" if f.where == "approx." else "")
            label(name, q + QPointF(-fm.horizontalAdvance(name) / 2, -14), "#f1ece4")
        for f, hold, q in forts:
            if hold:
                who = holder_name(hold) + (" (us)" if hold[3] else "")
                label(who, q + QPointF(-fm.horizontalAdvance(who) / 2, 24), "#8fd3ff" if hold[3] else "#ff9b8f")
        p.setFont(small)
        fm = p.fontMetrics()
        for name, q in other:                   # node names last: never over a fort or its holder
            label(name, q + QPointF(5, 4), "#cfc6bd" if shown else "#9a8d91")
        self._legend(p, small)
        if shown:
            credit = MAP_CREDIT + ("  ·  map offline, retrying" if self.tiles.offline else "")
            p.setFont(small)
            p.setPen(QColor(200, 185, 190, 150))
            p.drawText(QRectF(0, h - 18, w - 8, 16), Qt.AlignmentFlag.AlignRight, credit)
        if self.empty:
            p.setFont(bold)
            p.setPen(QColor("#a8979b"))
            p.drawText(self.rect().adjusted(20, 20, -20, -20), Qt.AlignmentFlag.AlignCenter
                       | Qt.TextFlag.TextWordWrap, self.empty)
        p.end()

    def _map(self, p: QPainter, w, h) -> bool:
        """The game map, dimmed. A tile still loading shows its blurrier parent meanwhile."""
        zf = 7 + math.log2(max(self.s * 100 * self.devicePixelRatioF(), 1e-9))
        z = min(7, max(1, math.ceil(zf - 0.3)))
        k = 2 ** (z - 7)
        tx0 = math.floor(tile_px(self.cx - w / 2 / self.s, 0, z)[0] / 256)
        tx1 = math.floor(tile_px(self.cx + w / 2 / self.s, 0, z)[0] / 256)
        ty0 = math.floor(tile_px(0, self.cz + h / 2 / self.s, z)[1] / 256)
        ty1 = math.floor(tile_px(0, self.cz - h / 2 / self.s, z)[1] / 256)
        if (tx1 - tx0 + 1) * (ty1 - ty0 + 1) > 400:
            return False

        def ex(tx):                          # screen x of a tile column's left edge (whole px: no seams)
            return round(w / 2 + ((tx * 256 / k - ORIGIN[0]) * 100 - self.cx) * self.s)

        def ey(ty):
            return round(h / 2 - ((ORIGIN[1] - ty * 256 / k) * 100 - self.cz) * self.s)

        p.save()
        p.setOpacity(self.map_opacity)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        cx, cy = (tx0 + tx1) / 2, (ty0 + ty1) / 2
        cells = sorted(((tx, ty) for tx in range(tx0, tx1 + 1) for ty in range(ty0, ty1 + 1)),
                       key=lambda c: -((c[0] - cx) ** 2 + (c[1] - cy) ** 2))    # centre asked for last = first
        for tx, ty in cells:
            r = QRectF(QPointF(ex(tx), ey(ty)), QPointF(ex(tx + 1), ey(ty + 1)))
            t = self.tiles.get(z, tx, ty)
            if t is SEA_TILE:
                p.fillRect(r, SEA)
            elif t is not None:
                p.drawPixmap(r, t, QRectF(0, 0, t.width(), t.height()))
            else:
                for d in range(1, z):
                    pt = self.tiles.cached(z - d, tx >> d, ty >> d)
                    if pt is not None:
                        sub = pt.width() / (1 << d)
                        m = (1 << d) - 1
                        p.drawPixmap(r, pt, QRectF((tx & m) * sub, (ty & m) * sub, sub, sub))
                        break
        p.restore()
        return True

    def _grid(self, p: QPainter, w, h):
        step = 10 ** math.ceil(math.log10(70 / self.s)) if self.s > 0 else 100000
        p.setPen(QPen(QColor("#1c1518"), 1))
        x0 = self.cx - w / 2 / self.s
        z0 = self.cz - h / 2 / self.s
        x = math.floor(x0 / step) * step
        while x < x0 + w / self.s:
            q = self.to_screen(x, 0)
            p.drawLine(QPointF(q.x(), 0), QPointF(q.x(), h))
            x += step
        z = math.floor(z0 / step) * step
        while z < z0 + h / self.s:
            q = self.to_screen(0, z)
            p.drawLine(QPointF(0, q.y()), QPointF(w, q.y()))
            z += step

    def _legend(self, p: QPainter, font):
        p.setFont(font)
        r = QRectF(8, 8, 340, 24)
        p.setPen(QPen(QColor("#3a2329"), 1))
        p.setBrush(QColor(18, 14, 16, 220))
        p.drawRoundedRect(r, 6, 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(KILL))
        p.drawEllipse(QPointF(20, 20), 4.5, 4.5)
        p.setPen(QColor("#d6c4c8"))
        p.drawText(QPointF(29, 24), "our kill")
        pen = QPen(QColor(DEATH), 2.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(81, 16), QPointF(89, 24))
        p.drawLine(QPointF(81, 24), QPointF(89, 16))
        p.setPen(QColor("#d6c4c8"))
        p.drawText(QPointF(96, 24), "our death")
        _fort_icon(p, QPointF(166, 20), OUR_FORT, 0.75)
        p.setPen(QColor("#d6c4c8"))
        p.drawText(QPointF(176, 24), "held by us")
        _fort_icon(p, QPointF(248, 20), ENEMY_FORT, 0.75)
        p.setPen(QColor("#d6c4c8"))
        p.drawText(QPointF(258, 24), "held by enemy")

    # mouse
    def wheelEvent(self, e):
        f = 1.2 ** (e.angleDelta().y() / 120)
        pos = e.position()
        wx = self.cx + (pos.x() - self.width() / 2) / self.s
        wz = self.cz - (pos.y() - self.height() / 2) / self.s
        self.s = min(max(self.s * f, 0.00005), 0.2)
        self.cx = wx - (pos.x() - self.width() / 2) / self.s
        self.cz = wz + (pos.y() - self.height() / 2) / self.s
        self.user_moved = True
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = (e.position(), self.cx, self.cz, False)

    def mouseMoveEvent(self, e):
        if self._press:
            start, cx, cz, moved = self._press
            d = e.position() - start
            if moved or abs(d.x()) + abs(d.y()) > 4:
                self.cx, self.cz = cx - d.x() / self.s, cz + d.y() / self.s
                self._press = (start, cx, cz, True)
                self.user_moved = True
                self.update()
            return
        hits = self._near(e.position())
        tip = self._place_tip(e.position()) if not hits else ""
        if hits:
            more = f"\n+{len(hits) - 6} more" if len(hits) > 6 else ""
            QToolTip.showText(e.globalPosition().toPoint(), "\n".join(describe(h) for h in hits[:6]) + more, self)
        elif tip:
            QToolTip.showText(e.globalPosition().toPoint(), tip, self)
        else:
            QToolTip.hideText()

    def mouseReleaseEvent(self, e):
        if self._press and not self._press[3]:
            hits = self._near(e.position())
            if hits:
                self.picked.emit(hits[0])
        self._press = None

    def mouseDoubleClickEvent(self, _):
        self.fit(force=True)

    def resizeEvent(self, _):
        self.fit()


def _events_table():
    t = make_table(["Time", "", "Player", "Enemy", "Enemy guild"])
    for i, wd in enumerate([70, 60, 130, 130]):
        t.setColumnWidth(i, wd)
    return t


def _fill_row(t, r, e: ikusa.Event):
    t.setItem(r, 0, item(e.clock))
    t.setItem(r, 1, item("Kill" if e.kill else "Death", color=KILL if e.kill else DEATH, bold=True))
    t.setItem(r, 2, item(e.family, tip=describe(e) + ("" if e.pos else "\n(no location in the log)")))
    t.setItem(r, 3, item(e.enemy))
    t.setItem(r, 4, item(e.guild))


DEFAULT_GROUP = "Balenos/Serendia"      # T1
_GROUPS: dict | None = None


def _fort_tier() -> str | None:
    """The tier picked in the Fort timers tab (None = auto, or fort timers unavailable)."""
    try:
        from .forttimer.scanner import tier_group
        return tier_group()
    except Exception:
        return None


def _groups() -> dict:
    global _GROUPS
    if _GROUPS is None:
        try:
            _GROUPS = json.loads((Path(ikusa.__file__).with_name("forttimer") / "data" / "forts.json")
                                 .read_text(encoding="utf-8"))["groups"]
        except (OSError, ValueError, KeyError):
            _GROUPS = {}
    return _GROUPS


def tier_territories(war, tier=_fort_tier) -> set[str]:
    """The territories of the war's tier: Node wars are fought per tier, so Balenos AND Serendia for T1.
    From the log's region, else from where the fighting was, else the Fort timers tier, else T1."""
    nodes = ikusa._places("")[1]
    terrs = ikusa._NODES[1] if ikusa._NODES else {}
    groups = _groups()

    def group_of(name: str) -> str | None:
        n = name.strip().casefold()
        for g, ts in groups.items():
            if n == g.casefold() or n in (t.casefold() for t in ts):
                return g
        return next((t for t in terrs if t.casefold() == n), None)     # a territory outside any group

    g = group_of(war.region) if war is not None and war.region else None
    pts = [e.pos for e in war.events if e.pos] if war is not None and g is None else []
    if pts:
        x, z = statistics.median(p[0] for p in pts), statistics.median(p[1] for p in pts)
        near = [((nodes[s][0] - x) ** 2 + (nodes[s][1] - z) ** 2, t)
                for t, ss in terrs.items() for s in ss if s in nodes]
        g = group_of(min(near)[1]) if near else None
    g = g or tier() or DEFAULT_GROUP
    return set(groups.get(g, [g]))


def war_sites(war, tier=_fort_tier):
    """(node-war sites of the tier at their node positions, every node)."""
    nodes = ikusa._places("")[1]
    terrs = ikusa._NODES[1] if ikusa._NODES else {}
    names = tier_territories(war, tier)
    return {s: nodes[s] for t, ss in terrs.items() if t in names for s in ss if s in nodes}, nodes


def _places(war):
    return war_sites(war)


# --------------------------------------------------------------------------- forts
# Where the occupation-mode forts stand (world x, z). Not on their node: the Western Guard Camp fort is by
# the Ancient Stone Chamber node, Cron Castle's by Cron Castle Site. Measured on the world map by Fort timers
# scans (Dec 2026) and checked against where Ikusa logged the capturing players; the median of every reading.
FORT_POS = {
    "Balenos": {"Altar of Agris": (-64550, 78860), "Bartali Farm": (-7860, 37510), "Cron Castle": (26300, 120770),
                "Forest of Plunder": (43860, 57950), "Western Guard Camp": (-33700, 16550),
                "Wolf Hills": (-95920, 97780)},
    "Serendia": {"Bloody Monastery": (-29440, -168340)},
}


def fort_key(name: str) -> str:
    """'Wolf Hill' (Ikusa) == 'Wolf Hills' (node name)."""
    return re.sub(r"[^a-z]", "", name.casefold()).rstrip("s")


@dataclass
class FortInfo:
    name: str
    territory: str
    pos: tuple[float, float]
    where: str                                   # "measured" | "this log" | "approx."
    captures: list = field(default_factory=list)  # (t, guild or None, who, ours), oldest first

    def holder(self, t: float):
        """The last capture at or before t: (t, guild, who, ours), or None while nobody took it."""
        last = None
        for c in self.captures:
            if c[0] > t:
                break
            last = c
        return last


def capture_list(war) -> list[tuple[int, str, str, str | None, str, bool]]:
    """Ikusa's fort captures as (t, territory, fort, guild, who, ours). The guild comes from the capture's
    alliance, its guild id (alliance roster), the kill feed (enemy family -> guild), or a family the log
    says is in the same guild as one already known. Our families (the kill feed's own side) are ours."""
    caps = list(getattr(war, "captures", None) or [])
    ours_label = war.alliance or "Our alliance"
    fam = {e.enemy.casefold(): e.guild for e in war.events if e.enemy and e.guild and e.guild != "?"}
    fam.update({f.casefold(): ours_label for f in war.players})
    gid = dict(getattr(war, "guild_ids", None) or {})

    def members(c):
        return [f for f in [c.get("family_name"), c.get("representative"), *(c.get("same_guild_as") or [])] if f]

    for _ in range(4):                           # spread names through same-guild links until nothing changes
        grew = False
        for c in caps:
            fs = members(c)
            g_id = (c.get("ids") or {}).get("guild_id")
            g = c.get("alliance") or gid.get(g_id) or next((fam[f.casefold()] for f in fs if f.casefold() in fam),
                                                           None)
            if not g:
                continue
            if g_id and g_id not in gid:
                gid[g_id], grew = g, True
            for f in fs:
                if f.casefold() not in fam:
                    fam[f.casefold()], grew = g, True
        if not grew:
            break
    start = war.events[0].t if war.events else None
    out = []
    for c in caps:
        t = ikusa._secs(c.get("time", ""))
        if t is None or not c.get("fort_name"):
            continue
        if start is not None and t < start - 6 * 3600:
            t += 86400                           # after midnight
        fs = members(c)
        who = c.get("representative") or c.get("family_name") or (f"{fs[0]}'s guild" if fs else "?")
        g = c.get("alliance") or gid.get((c.get("ids") or {}).get("guild_id")) or \
            next((fam[f.casefold()] for f in fs if f.casefold() in fam), None)
        out.append((t, str(c.get("region_id") or ""), c["fort_name"], g, who, g == ours_label))
    return sorted(out, key=lambda c: c[0])


def _log_pos(war, fort: str, caps) -> tuple[float, float] | None:
    """Where the capturing players were (kills / deaths within a minute of their capture)."""
    pts = []
    for t, _, name, _, who, _ in caps:
        if name != fort:
            continue
        for e in war.events:
            if e.pos and abs(e.t - t) <= 60 and who.casefold() in (e.family.casefold(), e.enemy.casefold()):
                pts.append(e.pos)
    if not pts:
        return None
    return statistics.median(p[0] for p in pts), statistics.median(p[1] for p in pts)


def war_forts(war, tier=_fort_tier) -> list[FortInfo]:
    """The tier's forts with their position and (from the log) who took them when."""
    terrs = tier_territories(war, tier)
    in_tier = {t.casefold(): t for t in terrs}
    table = {fort_key(n): (terr, n, pos) for terr, fs in FORT_POS.items() if terr in terrs for n, pos in fs.items()}
    nodes = ikusa._places("")[1]
    node_at = {fort_key(n): p for n, p in nodes.items()}
    caps = capture_list(war) if war is not None else []
    names: dict[str, tuple[str, str]] = {k: (terr, n) for k, (terr, n, _) in table.items()}
    for region, fort in [(c[1], c[2]) for c in caps] + list(getattr(war, "war_forts", None) or []):
        if region.casefold() in in_tier and fort_key(fort) not in names:
            names[fort_key(fort)] = (in_tier[region.casefold()], fort)
    out = []
    for k, (terr, name) in names.items():
        if k in table:
            pos, where = table[k][2], "measured"
        elif war is not None and (lp := _log_pos(war, next((c[2] for c in caps if fort_key(c[2]) == k), name),
                                                 caps)):
            pos, where = lp, "this log"
        elif k in node_at:
            pos, where = node_at[k], "approx."
        else:
            continue
        mine = [(t, g, who, ours) for t, _, f, g, who, ours in caps if fort_key(f) == k]
        out.append(FortInfo(name, terr, (float(pos[0]), float(pos[1])), where, mine))
    return sorted(out, key=lambda f: f.name)


def node_labels(sites: dict, forts) -> list[str]:
    """Node War nodes to name on the map: the tier's sites, minus those a fort marker already names."""
    shown = {fort_key(f.name) for f in forts}
    return sorted(n for n in sites if fort_key(n) not in shown)


def holder_name(h) -> str:
    """'Ironveil', or 'Tidewalker's guild' when the log never names the capturer's guild."""
    return h[1] or (h[2] if h[2].endswith("'s guild") else f"{h[2]}'s guild")


def enemy_held(forts, t: float) -> list[FortInfo]:
    """Forts an enemy holds at time t (held, not their base: Ikusa doesn't log where guilds put their flag)."""
    return [f for f in forts if (h := f.holder(t)) and not h[3]]


def holders_html(forts, t: float, when: str = "now") -> str:
    """One line: who holds which fort at time t (held by enemies red, by us blue)."""
    held = [(f, f.holder(t)) for f in forts]
    held = [(f, h) for f, h in held if h]
    if not held:
        return "" if not any(f.captures for f in forts) else f"<br><span style='color:#a8979b'>No fort taken {when}</span>"
    parts = [f"<span style='color:{'#8fd3ff' if h[3] else '#ff9b8f'}'>{_h.escape(f.name)}: "
             f"{_h.escape(holder_name(h))}</span>" for f, h in sorted(held, key=lambda fh: (fh[1][3], fh[0].name))]
    n = sum(1 for _, h in held if not h[3])
    return f"<br><b>Fort holders {when} ({n} by enemies):</b> " + " · ".join(parts)


# --------------------------------------------------------------------------- live
class LivePage(QWidget):
    review = pyqtSignal(object)          # path of the live log, to open it in the after-war view

    def __init__(self, main=None):
        super().__init__()
        self.main = main
        cfg = main.cfg if main is not None else {}
        self.path: Path | None = None
        self.war: ikusa.War | None = None
        self.sig = None
        self.half_written = False
        self.clock = LiveClock()
        self.approved: set = set()
        self.blocked: set = set()
        self._feed_key = None
        self._busy = False

        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.follow = QCheckBox("Follow newest log")
        self.follow.setChecked(bool(cfg.get("map_follow", True)))
        self.follow.setToolTip("Switch to the newest *.ikusa.json in Downloads / Documents/ikusa\n"
                               "(or in the folder of the file you chose) as soon as Ikusa starts one.")
        self.follow.toggled.connect(self._settings_changed)
        top.addWidget(self.follow)
        b = QPushButton("Choose live log…")
        b.setToolTip("The file Ikusa is writing during the war")
        b.clicked.connect(self.choose)
        top.addWidget(b)
        top.addWidget(QLabel("Show each for"))
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 30)
        self.minutes.setSuffix(" min")
        self.minutes.setValue(int(cfg.get("map_minutes", 5)))
        self.minutes.setToolTip("Kills and deaths fade and disappear after this long, so the map stays readable")
        self.minutes.valueChanged.connect(self._settings_changed)
        top.addWidget(self.minutes)
        self.names = QCheckBox("Names")
        self.names.setChecked(True)
        self.names.toggled.connect(self.redraw)
        top.addWidget(self.names)
        b = QPushButton("Fit")
        b.setToolTip("Frame the fight again (or double-click the map)")
        b.clicked.connect(lambda: self.map.fit(force=True))
        top.addWidget(b)
        top.addStretch(1)
        self.review_btn = QPushButton("Review whole war ▸")
        self.review_btn.setObjectName("accent")
        self.review_btn.setToolTip("Open this log in After the war: every kill and death with a time slider")
        self.review_btn.clicked.connect(lambda: self.path and self.review.emit(self.path))
        top.addWidget(self.review_btn)
        v.addLayout(top)
        self.status = QLabel()
        self.status.setObjectName("muted")
        v.addWidget(self.status)

        sp = QSplitter()
        self.map = MapView()
        self.map.set_places(*_places(None))        # the tier's nodes while no log is loaded
        self.fort_info: list[FortInfo] = war_forts(None)
        sp.addWidget(self.map)
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        self.counts = QLabel()
        self.counts.setTextFormat(Qt.TextFormat.RichText)
        self.counts.setWordWrap(True)
        rv.addWidget(self.counts)
        self.feed = _events_table()
        rv.addWidget(self.feed, 1)
        sp.addWidget(right)
        sp.setSizes([900, 460])
        v.addWidget(sp, 1)

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.tick)

    def _settings_changed(self):
        if self.main is not None:
            self.main.cfg["map_follow"] = self.follow.isChecked()
            self.main.cfg["map_minutes"] = self.minutes.value()
        self.tick()

    # runs only while the page is on screen; on return it catches up from the file
    def showEvent(self, e):
        super().showEvent(e)
        self.tick()
        self.timer.start()

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def choose(self):
        start = str(self.path.parent if self.path else (ikusa.log_dirs()[0]))
        path, _ = QFileDialog.getOpenFileName(self, "Ikusa log being written", start,
                                              "Ikusa logs (*.ikusa.json *.json);;All files (*)")
        if path:
            self.follow.setChecked(False)
            self.open(Path(path))

    def open(self, path: Path):
        self._switch(Path(path))
        self.tick()

    def tick(self):
        if self._busy:
            return
        self._busy = True
        try:
            self.poll()
            self.redraw()
        finally:
            self._busy = False

    def poll(self):
        if self.follow.isChecked():
            newest = ikusa.latest_log(self.path.parent if self.path else None)
            if newest and newest != self.path and newest not in self.blocked:
                self._switch(newest)
        if not self.path:
            return
        try:
            st = self.path.stat()
        except OSError:
            return
        sig = (st.st_mtime_ns, st.st_size)
        if sig == self.sig:
            return
        self.sig = sig
        war = read_log(self.path)
        self.half_written = war is None
        if war is None:
            return
        if not self._allowed(war):
            self.blocked.add(self.path)
            self.path, self.war = None, None
            self.clock.reset()
            return
        self.map.set_places(*_places(war))
        self.war = war
        self.fort_info = war_forts(war)
        self.clock.update(war.events[-1].t if war.events else None, time.monotonic(),
                          lag=time.time() - st.st_mtime)
        self.map.fit([e.pos for e in war.events if e.pos])

    def _switch(self, path: Path):
        self.path, self.war, self.sig, self.half_written = path, None, None, False
        self.clock.reset()
        self.map.user_moved = False
        self._feed_key = None

    def _allowed(self, war) -> bool:
        """Same guild rules as the War log tab (asks once per log, not on every update)."""
        names = [p.name for p in self.main.players] if self.main is not None else []
        cur = lic.current()
        g = guildcheck.ikusa_foreign(war, names, home=cur.guild) if cur else guildcheck.ikusa_foreign(war, names)
        if not g or (str(war.path), g) in self.approved:
            return True
        if self.main is None or not self.main._guild_allowed("Ikusa live log", guildcheck.ikusa_foreign,
                                                              war, names):
            return False
        self.approved.add((str(war.path), g))
        return True

    def redraw(self):
        war = self.war
        win = self.minutes.value() * 60
        now = self.clock.now(time.monotonic())
        evs = recent(war.events, now, win) if war and now is not None else []
        marks = [(e, fade(a, win), a < HOT_S) for e, a in evs if e.pos]
        mins = self.minutes.value()
        if not self.path:
            empty = "Waiting for an Ikusa log…\nStart the Ikusa logger, or use Choose live log…"
        elif war is None:
            empty = "Reading the log…"
        elif war.events and not any(e.pos for e in war.events):
            empty = "This log has no positions (older Ikusa version).\nThe feed on the right still updates."
        elif not marks:
            empty = f"No kills or deaths in the last {mins} min"
        else:
            empty = ""
        self.map.labels = self.names.isChecked()
        self.map.set_marks(marks, empty)
        self.map.set_forts(self.fort_info if war else war_forts(None), now if now is not None else math.inf)

        k = sum(1 for e, _ in evs if e.kill)
        d = len(evs) - k
        txt = (f"<b>Last {mins} min:</b> <span style='color:{KILL}'>{k} kills</span> · "
               f"<span style='color:{DEATH}'>{d} deaths</span>")
        if war:
            txt += f"<br><span style='color:#a8979b'>Whole war: {war.kills} kills · {war.deaths} deaths"
            nopos = sum(1 for e, _ in evs if not e.pos)
            if nopos:
                txt += f" · {nopos} recent without a location"
            txt += "</span>" + holders_html(self.fort_info, now if now is not None else math.inf)
        self.counts.setText(txt)
        key = tuple((e.t, e.kill, e.family, e.enemy) for e, _ in evs)
        if key != self._feed_key:
            self._feed_key = key
            self.feed.setRowCount(len(evs))
            for r, (e, _) in enumerate(evs):
                _fill_row(self.feed, r, e)

        if self.path:
            try:
                ago = max(0, int(time.time() - self.path.stat().st_mtime))
                when = f"{ago} s ago" if ago < 120 else f"{ago // 60} min ago" if ago < 7200 else \
                    f"{ago // 3600} h ago"
            except OSError:
                when = "file missing"
            s = f"{self.path.name}  ·  {len(war.events) if war else 0} kill-feed lines  ·  written {when}"
            if self.half_written:
                s += "  ·  waiting for Ikusa to finish writing"
        else:
            s = "No Ikusa log found in Downloads or Documents/ikusa"
        self.status.setText(s)
        self.review_btn.setEnabled(bool(self.path))


# --------------------------------------------------------------------------- after the war
SHOW = [("Everything so far", None), ("Last 1 min", 60), ("Last 5 min", 300), ("Last 15 min", 900),
        ("Whole war (ignore slider)", -1)]
SPEEDS = [1, 5, 10, 30, 60]


class ReviewPage(QWidget):
    def __init__(self, main=None):
        super().__init__()
        self.main = main
        self.war: ikusa.War | None = None
        self.events: list[ikusa.Event] = []          # filtered by player / kind, whole war
        self.selected: ikusa.Event | None = None
        self.fort_info: list[FortInfo] = war_forts(None)
        self._play_t = 0.0

        v = QVBoxLayout(self)
        top = QHBoxLayout()
        b = QPushButton("Open log…")
        b.setToolTip("Any Ikusa log (it also opens in the War log tab)")
        b.clicked.connect(self.choose)
        top.addWidget(b)
        self.player = QComboBox()
        self.player.setMinimumWidth(170)
        self.player.currentIndexChanged.connect(self.apply_filters)
        top.addWidget(self.player)
        self.kills = QCheckBox("Kills")
        self.deaths = QCheckBox("Deaths")
        for c in (self.kills, self.deaths):
            c.setChecked(True)
            c.toggled.connect(self.apply_filters)
            top.addWidget(c)
        self.show_sel = QComboBox()
        for name, _ in SHOW:
            self.show_sel.addItem(name)
        self.show_sel.setToolTip("Which marks the map shows for the slider time")
        self.show_sel.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.show_sel)
        self.names = QCheckBox("Names")
        self.names.setChecked(True)
        self.names.toggled.connect(self.refresh)
        top.addWidget(self.names)
        b = QPushButton("Fit")
        b.clicked.connect(lambda: self.map.fit(force=True))
        top.addWidget(b)
        top.addStretch(1)
        v.addLayout(top)
        self.source = QLabel("No Ikusa log loaded.")
        self.source.setObjectName("muted")
        v.addWidget(self.source)
        self.holders = QLabel()
        self.holders.setTextFormat(Qt.TextFormat.RichText)
        self.holders.setWordWrap(True)
        v.addWidget(self.holders)

        sp = QSplitter()
        self.map = MapView()
        self.map.picked.connect(self.pick)
        sp.addWidget(self.map)
        self.table = _events_table()
        self.table.cellClicked.connect(lambda r, _c: self.pick(self.events[r]) if r < len(self.events) else None)
        sp.addWidget(self.table)
        sp.setSizes([900, 460])
        v.addWidget(sp, 1)

        bottom = QHBoxLayout()
        self.play = QPushButton("▶ Play")
        self.play.setCheckable(True)
        self.play.setFixedWidth(90)
        self.play.toggled.connect(self._play_toggled)
        bottom.addWidget(self.play)
        self.speed = QComboBox()
        for s in SPEEDS:
            self.speed.addItem(f"{s}×", s)
        self.speed.setCurrentIndex(2)
        self.speed.setToolTip("Replay speed")
        bottom.addWidget(self.speed)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.valueChanged.connect(self._slid)
        bottom.addWidget(self.slider, 1)
        self.when = QLabel()
        self.when.setTextFormat(Qt.TextFormat.RichText)
        self.when.setMinimumWidth(260)
        bottom.addWidget(self.when)
        v.addLayout(bottom)
        self.player_timer = QTimer(self)
        self.player_timer.setInterval(100)
        self.player_timer.timeout.connect(self._step)
        self.refresh()

    def choose(self):
        start = str(self.war.path.parent if self.war else ikusa.log_dirs()[0])
        path, _ = QFileDialog.getOpenFileName(self, "Open Ikusa node war log", start,
                                              "Ikusa logs (*.ikusa.json *.json);;All files (*)")
        if path:
            self.open(Path(path))

    def open(self, path: Path):
        """Through the War log tab when there is one (guild check, History), else read it directly."""
        if self.main is not None:
            self.main.open_ikusa(str(path), switch=False)
            self.sync()
        else:
            self.set_war(read_log(Path(path)))

    def sync(self):
        war = getattr(self.main, "war", None) if self.main is not None else self.war
        if war is not self.war:
            self.set_war(war)

    def set_war(self, war: ikusa.War | None):
        self.play.setChecked(False)
        self.war, self.selected = war, None
        self.player.blockSignals(True)
        self.player.clear()
        self.player.addItem("All players", "")
        if war:
            for fam in sorted(war.players, key=str.casefold):
                pw = war.players[fam]
                self.player.addItem(f"{fam}  ({pw.kills}/{pw.deaths})", fam)
        self.player.blockSignals(False)
        evs = war.events if war else []
        self.slider.blockSignals(True)
        self.slider.setRange(evs[0].t if evs else 0, evs[-1].t if evs else 0)
        self.slider.setValue(self.slider.maximum())
        self.slider.blockSignals(False)
        if war:
            n = sum(1 for e in evs if e.pos)
            self.source.setText(f"{war.path.name}  ·  {war.day:%a %d %b %Y}  ·  {war.start}–{war.end}  ·  "
                                f"{war.kills} kills / {war.deaths} deaths  ·  {n} of {len(evs)} with a location")
        else:
            self.source.setText("No Ikusa log loaded: Open log… or load one in the War log tab.")
        self.map.set_places(*_places(war))
        self.fort_info = war_forts(war)
        self.map.user_moved = False
        self.map.fit([e.pos for e in evs if e.pos] + [f.pos for f in self.fort_info])     # fights + every fort
        self.apply_filters()

    def apply_filters(self):
        war = self.war
        fam = self.player.currentData() or ""
        self.events = replay_events(war.events, math.inf, None, fam, self.kills.isChecked(),
                                    self.deaths.isChecked()) if war else []
        self.table.setRowCount(len(self.events))
        for r, e in enumerate(self.events):
            _fill_row(self.table, r, e)
        self.refresh()

    def pick(self, e: ikusa.Event):
        self.selected = e
        self.play.setChecked(False)
        if self.show_sel.currentIndex() == len(SHOW) - 1:
            self.refresh()
        else:
            self.slider.setValue(e.t)
            self.refresh()

    def _slid(self, _):
        self._play_t = float(self.slider.value())
        self.refresh()

    def _play_toggled(self, on):
        self.play.setText("⏸ Pause" if on else "▶ Play")
        if on:
            if self.slider.value() >= self.slider.maximum():
                self.slider.setValue(self.slider.minimum())
            if self.show_sel.currentIndex() == len(SHOW) - 1:
                self.show_sel.setCurrentIndex(0)
            self._play_t = float(self.slider.value())
            self.player_timer.start()
        else:
            self.player_timer.stop()

    def _step(self):
        self._play_t += self.speed.currentData() * self.player_timer.interval() / 1000
        t = self._play_t
        self.slider.blockSignals(True)
        self.slider.setValue(int(t))
        self.slider.blockSignals(False)
        self.refresh()
        self._play_t = t
        if t >= self.slider.maximum():
            self.play.setChecked(False)

    def refresh(self):
        war = self.war
        t = self.slider.value()
        _, trail = SHOW[max(0, self.show_sel.currentIndex())]
        whole = trail == -1
        fam = self.player.currentData() or ""
        evs = [] if not war else replay_events(war.events, math.inf if whole else t, None if whole else trail, fam,
                                               self.kills.isChecked(), self.deaths.isChecked())
        marks = []
        for e in evs:
            age = t - e.t
            if whole:
                a = 0.85
            elif trail:
                a = fade(age, trail)
            else:                                    # everything so far: the last minute stands out
                a = 1.0 if age <= 60 else 0.45
            ring = e is self.selected or (not whole and age <= 10)
            marks.append((e, a, ring))
        if not war:
            empty = "No Ikusa log loaded"
        elif war.events and not any(e.pos for e in war.events):
            empty = "This log has no positions (older Ikusa version).\nThe list on the right still works."
        elif not any(m[0].pos for m in marks):
            empty = "Nothing yet at this time: move the slider or press Play"
        else:
            empty = ""
        self.map.labels = self.names.isChecked()
        self.map.set_marks(marks, empty)
        at = math.inf if whole else t
        self.map.set_forts(self.fort_info, at)
        self.holders.setText(holders_html(self.fort_info, at, "at the end" if whole else "at this time"))

        sofar = replay_events(war.events, t, None, fam) if war else []
        k = sum(1 for e in sofar if e.kill)
        clock = ikusa.Event(t, True, "", "", "").clock if war else "--:--:--"
        self.when.setText(f"<b>{clock}</b>  ·  <span style='color:{KILL}'>{k} kills</span> · "
                          f"<span style='color:{DEATH}'>{len(sofar) - k} deaths</span> so far")
        # keep the list on the latest event at the slider time
        row = self.events.index(self.selected) if self.selected in self.events and \
            (whole or self.selected.t <= t) else None
        if row is None and not whole:
            row = max((i for i, e in enumerate(self.events) if e.t <= t), default=None)
        if row is not None and self.table.currentRow() != row:
            self.table.blockSignals(True)
            self.table.selectRow(row)
            self.table.scrollToItem(self.table.item(row, 0))
            self.table.blockSignals(False)


# --------------------------------------------------------------------------- the tab
class WarMapTab(QWidget):
    def __init__(self, main=None, logo=None):
        super().__init__()
        self.main = main
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        if logo is not None:
            top.addWidget(logo)
        lab = QLabel("War map")
        lab.setStyleSheet("font-size:12pt;font-weight:700")
        top.addWidget(lab)
        hint = QLabel("Where our kills and deaths happened, from the Ikusa log. Wheel = zoom, drag = move, "
                      "double-click = fit, hover a mark for who and when.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        top.addWidget(hint, 1)
        top.addWidget(QLabel("Map"))
        self.dim = QComboBox()
        for pct in (0, 30, 50, 70, 100):
            self.dim.addItem("Off" if pct == 0 else f"{pct} %", pct)
        self.dim.setToolTip("Brightness of the game map under the marks (downloaded once, then kept)")
        pct = int(main.cfg.get("map_opacity", 50)) if main is not None else 50
        self.dim.setCurrentIndex(max(0, self.dim.findData(pct)))
        self.dim.currentIndexChanged.connect(self._dim)
        top.addWidget(self.dim)
        v.addLayout(top)
        self.tabs = QTabWidget()
        self.live = LivePage(main)
        self.after = ReviewPage(main)
        for m in (self.live.map, self.after.map):
            m.set_tiles(shared_tiles())
        self._dim()
        self.tabs.addTab(self.live, "● Live")
        self.tabs.addTab(self.after, "After the war")
        self.tabs.currentChanged.connect(lambda _: self.after.sync())
        self.live.review.connect(self.review)
        v.addWidget(self.tabs, 1)

    def _dim(self):
        pct = self.dim.currentData()
        if self.main is not None:
            self.main.cfg["map_opacity"] = pct
        for m in (self.live.map, self.after.map):
            m.map_opacity = pct / 100
            m.update()

    def review(self, path: Path):
        self.after.open(path)
        self.tabs.setCurrentWidget(self.after)

    def showEvent(self, e):
        super().showEvent(e)
        self.after.sync()
