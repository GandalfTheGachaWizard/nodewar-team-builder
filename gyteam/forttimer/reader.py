"""Read a BDO world-map screenshot during Node War.

Finds, in one frame:
  * fort labels  "[Guild]'s [Balenos/Serendia Node Fort]"  (orange text),
  * the timer drawn above each label ("7 m 25 s") or a "?" (no end time shown),
  * node-name labels, used as landmarks to fit screen <-> world coordinates so
    every fort is matched to the Node War fort site it stands on,
  * the "Node War Status" widget (ongoing / exit fort counts per territory).

Pure: takes a numpy BGR image, returns a ScanResult. No Qt, no capture.
"""
from __future__ import annotations

import difflib
import itertools
import json
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from . import paths
from .ocr import Line, merge_lines, run_tesseract

DATA = Path(__file__).resolve().parent / "data"

TIMER_RE = re.compile(r"^(?:(\d{1,2})m)?(\d{1,2})s$")
GROUPS = ["Balenos/Serendia", "Calpheon/Ulukita", "Valencia/Edania"]
# Gear-score tiers since the 19 Nov 2026 update (T2 and Unlimited swapped; they rotate, so check the patch
# notes when it changes again). "auto" = read from the fort labels.
TIERS = {"auto": None, "T1": "Balenos/Serendia", "T2": "Valencia/Edania", "Unlimited": "Calpheon/Ulukita"}
SITE_NEAR = 40000           # world units: a fort this close to a site is on it
SITE_FAR = 120000           # ... up to this far when that site is clearly the nearest (big maps like Edania)


# ------------------------------------------------------------------ data
def _key(s: str) -> str:
    return re.sub(r"[^a-z]", "", s.lower())


def load_nodes() -> dict[str, tuple[float, float]]:
    raw = json.loads((DATA / "nodes.json").read_text(encoding="utf-8"))["nodes"]
    cnt = Counter(n["name"] for n in raw)
    return {n["name"]: (n["x"], n["z"]) for n in raw if cnt[n["name"]] == 1}


def load_forts() -> dict:
    user = paths.config_dir() / "forts.json"
    src = user if user.exists() else DATA / "forts.json"
    return json.loads(src.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ results
@dataclass
class Transform:
    """screen = k * (x - i*z) + t as complex numbers (x east, z north): k = zoom and map rotation."""
    k: complex
    t: complex
    inliers: list = field(default_factory=list)

    def to_screen(self, x, z):
        p = self.k * complex(x, -z) + self.t
        return p.real, p.imag

    def to_world(self, sx, sy):
        w = (complex(sx, sy) - self.t) / self.k
        return w.real, -w.imag


@dataclass
class Fort:
    x: int                      # label centre, screen px
    y: int
    w: int
    h: int
    label: str                  # raw OCR of the label
    guild: str = ""
    group: str = ""             # territory group from the label
    timer_s: int | None = None  # remaining seconds read above the label
    unknown: bool = False       # "?" fort (no end time shown)
    site: str = ""              # matched fort site (node name)
    territory: str = ""
    near: str = ""              # nearest node of any kind (fallback name)


@dataclass
class ScanResult:
    width: int
    height: int
    forts: list = field(default_factory=list)
    landmarks: list = field(default_factory=list)   # (name, sx, sy)
    transform: Transform | None = None
    status: dict = field(default_factory=dict)      # territory -> (ongoing, exit)
    on_screen_sites: list = field(default_factory=list)  # (territory, site, sx, sy)
    notes: list = field(default_factory=list)


# ------------------------------------------------------------------ helpers
def _ocr_bin(gray: np.ndarray, th: int, scale: float, psm: int, whitelist=None):
    g = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC) \
        if scale != 1 else gray
    b = np.where(g > th, 0, 255).astype(np.uint8)
    b = cv2.copyMakeBorder(b, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=255)
    words = run_tesseract(Image.fromarray(b), psm=psm, whitelist=whitelist)
    for w in words:   # back to source pixels
        w.x = int((w.x - 24) / scale)
        w.y = int((w.y - 24) / scale)
        w.w = int(w.w / scale)
        w.h = int(w.h / scale)
    return words


def _label_orange(bgr: np.ndarray) -> np.ndarray:
    """The fort-label text colour only: a saturated, bright yellow-orange. Sandy roads on the real map
    are the same hue but far less saturated (S ~150 vs ~240), so a strict mask keeps them out
    (with the loose mask a road touching a label merged with it and the fort was missed)."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, (15, 190, 190), (28, 255, 255))


def find_fort_labels(img: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Boxes (x, y, w, h) of orange fort-label text runs."""
    orange = _label_orange(img)
    # UI text size depends on the game's UI scale, not on the frame size:
    # use generous absolute limits.
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (41, 5))
    joined = cv2.dilate(orange, k)
    n, _, st, _ = cv2.connectedComponentsWithStats(joined)
    out = []
    for i in range(1, n):
        cx, cy, cw, ch, _ = st[i]
        if not (70 < cw < 1400 and 7 < ch < 160):
            continue
        # one blob can hold several text lines (a yellow zone name right under a label merged with it
        # on the real map): split it at empty rows
        rows = orange[cy:cy + ch, cx:cx + cw].any(axis=1)
        runs, start = [], None
        for r, on in enumerate(list(rows) + [False]):
            if on and start is None:
                start = r
            elif not on and start is not None:
                runs.append((start, r))
                start = None
        merged = []
        for a, b in runs:                   # a 1-row gap inside a line (antialiasing) is not a split
            if merged and a - merged[-1][1] <= 1:
                merged[-1] = (merged[-1][0], b)
            else:
                merged.append((a, b))
        for a, b in merged:
            sub = orange[cy + a:cy + b, cx:cx + cw]
            ys, xs = np.nonzero(sub)       # tight box around the orange glyphs
            if not len(xs):
                continue
            x, y = int(cx + xs.min()), int(cy + a + ys.min())
            w, h = int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)
            # "[Guild]'s [Valencia/Edania Node Fort]" is 30+ characters: ~18x wider than tall on real
            # frames. 12x skips the short orange texts (AP, boss and zone names) before any OCR, which
            # was most of a scan's time
            if not (70 < w < 1400 and 7 < h < 60 and w > 12 * h):
                continue
            if cv2.connectedComponents(sub)[0] - 1 < 8:
                continue
            out.append((x, y, w, h))
    return out


def _text_mask(bgr: np.ndarray) -> np.ndarray:
    """255 where a pixel looks like label text: orange or near-white."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    orange = cv2.inRange(hsv, (10, 120, 140), (30, 255, 255))
    white = cv2.inRange(hsv, (0, 0, 175), (180, 70, 255))
    return cv2.bitwise_or(orange, white)


def read_label(img: np.ndarray, box) -> str:
    x, y, w, h = box
    H, W = img.shape[:2]
    pad = int(h * 3)
    x0, x1 = max(0, x - pad), min(W, x + w + pad)
    y0, y1 = max(0, y - 3), min(H, y + h + 3)
    crop = img[y0:y1, x0:x1]
    texts = []
    # 1st: the label colour alone (icons drawn over the guild name, white rings and the map behind
    # are dropped, which is what garbled real reads); then the older masks as fallbacks
    first = " ".join(w.text for w in _ocr_bin(_label_orange(crop), 127, 3, 7))
    if parse_label(first)[2]:
        return first
    texts.append(first)
    for src, th in ((_text_mask(crop), 127), (crop.max(axis=2), 150)):
        texts.append(" ".join(w.text for w in _ocr_bin(src, th, 3, 7)))
    # prefer the read that looks like a fort label
    scored = sorted(texts, key=lambda t: (parse_label(t)[2], bool(parse_label(t)[0])), reverse=True)
    return scored[0]


def parse_label(text: str) -> tuple[str, str, bool]:
    """-> (guild, group, looks_like_fort_label)"""
    low = text.lower()
    flat = re.sub(r"[^a-z0-9]", "", low)
    is_fort = bool(re.search(r"n[o0][dc][ea]f[o0]r?[t1]", flat))
    guild = ""
    m = re.search(r"\[?\s*([^\[\]]{1,24}?)\s*\]?\s*['’`\"]?\s*s\s*['’]?\s*\[", text)
    if m:
        guild = m.group(1).strip(" '’|:~-_")
        # guild names are letters/digits only; anything else is a misread
        if not re.fullmatch(r"[A-Za-z0-9]{2,16}", guild):
            guild = ""
    group = ""
    best = 0.0
    for g in GROUPS:
        for part in g.split("/"):
            r = max((difflib.SequenceMatcher(None, part.lower(), tok).ratio()
                     for tok in re.split(r"[^a-z]+", low) if len(tok) > 3), default=0)
            if r > best:
                best, group = r, g
    if best < 0.7:
        group = ""
    # "[Guild]'s [Balenos/Serendia ..." is a fort label even when "Node Fort]" is garbled (a player
    # name plate drawn over the middle of the label), as long as the territory group and "fort" survive
    is_fort = is_fort or bool(guild and group) or bool(group and re.search(r"f[o0]r[t1]$", flat))
    return guild, group, is_fort


# most reliable settings first, so the usual case ends after 2-3 reads
_VOTE_TRIES = [(sc, t) for t in (150, 170, 120, 190, 210) for sc in (3, 4, 5)]


def _vote_timer(gray: np.ndarray):
    """Re-read a tight timer crop at several scales/thresholds and vote. Stops early once two reads
    agree and none disagree (each read starts tesseract, so this is most of a scan's time); a crop
    that reads differently gets the full set of reads."""
    votes = Counter()
    for sc, t in _VOTE_TRIES:
        txt = "".join(wd.text for wd in _ocr_bin(gray, t, sc, 7, "0123456789ms?"))
        v = _parse_timer(txt)
        if v is not None:
            votes[v] += 1
            if len(votes) == 1 and votes[v] >= 2:
                break
    return votes.most_common(1)[0][0] if votes else None


_TIMER_LOOSE = re.compile(r"^(\d{1,2})m(\d{1,3})s?$")


def _parse_timer(txt: str):
    txt = txt.replace(" ", "")
    if txt == "?":
        return "?"
    m = TIMER_RE.match(txt)
    if not m:
        # small text: the final "s" is often read as 5 or 9 ("12m355", "12m359s") or dropped ("12m35")
        lm = _TIMER_LOOSE.match(txt)
        if not lm:
            return None
        sec = lm.group(2)
        if len(sec) == 3 and sec[-1] in "59":
            sec = sec[:-1]
        if len(sec) > 2:
            return None
        mins, secs = int(lm.group(1)), int(sec)
        return mins * 60 + secs if secs < 60 and mins <= 60 else None
    mins, secs = int(m.group(1) or 0), int(m.group(2))
    if secs >= 60 or mins > 60:
        return None
    return mins * 60 + secs


def _timer_geom(img, box):
    """Locator 1: white pixels in a narrow column centred over the label."""
    x, y, w, h = box
    H, W = img.shape[:2]
    cx = x + w / 2
    y0, y1 = max(0, int(y - 3.2 * h)), max(0, int(y - 0.15 * h))
    x0, x1 = max(0, int(cx - 0.45 * w)), min(W, int(cx + 0.45 * w))
    if y1 - y0 < 4 or x1 - x0 < 4:
        return None, None
    mn = img[y0:y1, x0:x1].min(axis=2)
    ys, xs = np.nonzero(mn > 170)
    keep = np.abs(xs - (x1 - x0) / 2) < 0.3 * w
    xs, ys = xs[keep], ys[keep]
    if len(xs) < 3:
        return None, None
    bx0, bx1, by0, by1 = xs.min(), xs.max(), ys.min(), ys.max()
    tw, th = bx1 - bx0 + 1, by1 - by0 + 1
    v = _vote_timer(mn[max(0, by0 - 6):by1 + 7, max(0, bx0 - 6):bx1 + 7])
    # one narrow glyph only = the "?" marker
    qshape = tw < 1.3 * h and th < 2.0 * h
    return v, qshape


def _timer_glyphs(img, box):
    """Locator 2: glyph-sized white blobs grouped into a row just above the label."""
    x, y, w, h = box
    H, W = img.shape[:2]
    cx = x + w / 2
    y0, y1 = max(0, int(y - 3.4 * h)), max(0, int(y - 0.05 * h))
    x0, x1 = max(0, int(x - 0.4 * w)), min(W, int(x + 1.4 * w))
    if y1 - y0 < 4 or x1 - x0 < 4:
        return []
    reg = img[y0:y1, x0:x1]
    mn = reg.min(axis=2)
    white = cv2.inRange(cv2.cvtColor(reg, cv2.COLOR_BGR2HSV), (0, 0, 165), (180, 90, 255))
    n, _, st, _ = cv2.connectedComponentsWithStats(white)
    glyphs = sorted(tuple(int(v) for v in st[i][:4]) for i in range(1, n)
                    if 0.45 * h <= st[i][3] <= 1.4 * h and st[i][2] <= 1.4 * h and st[i][4] >= 4)
    groups = []
    for g in glyphs:
        for grp in groups:
            lx, ly, lw, lh = grp[-1]
            if abs((g[1] + g[3] / 2) - (ly + lh / 2)) < 0.35 * h and 0 <= g[0] - (lx + lw) < 0.9 * h:
                grp.append(g)
                break
        else:
            groups.append([g])
    out = []
    for grp in groups:
        if len(grp) < 2:
            continue
        gx0 = min(g[0] for g in grp)
        gx1 = max(g[0] + g[2] for g in grp)
        gy0 = min(g[1] for g in grp)
        gy1 = max(g[1] + g[3] for g in grp)
        if not (y - 2.8 * h <= y0 + gy1 <= y + 0.1 * h):
            continue
        if not (x - 0.1 * w <= x0 + (gx0 + gx1) / 2 <= x + 1.1 * w):
            continue
        v = _vote_timer(mn[max(0, gy0 - 6):gy1 + 7, max(0, gx0 - 6):gx1 + 7])
        if isinstance(v, int):
            out.append(v)
    return out


def _timer_lines(img, box):
    """Locator 3: plain OCR lines of the region above the label."""
    x, y, w, h = box
    H, W = img.shape[:2]
    y0, y1 = max(0, int(y - 3.4 * h)), max(0, int(y - 0.05 * h))
    x0, x1 = max(0, int(x - 0.4 * w)), min(W, int(x + 1.4 * w))
    if y1 - y0 < 4 or x1 - x0 < 4:
        return []
    mn = img[y0:y1, x0:x1].min(axis=2)
    out = []
    for th in (170, 200):
        for ln in merge_lines(_ocr_bin(mn, th, 3, 11), 1.0):
            v = _parse_timer(re.sub(r"[^0-9ms?]", "", "".join(wd.text for wd in ln.words)))
            if isinstance(v, int):
                out.append(v)
    return out


TIMER_WHITE = 170      # timer glyphs are white: min channel ~230-255 (less on small, outlined text) ...
TIMER_SPREAD = 45      # ... and neutral (max - min channel small); beige node names have R - B ~ 65


def _white_mask(reg: np.ndarray) -> np.ndarray:
    r = reg.astype(np.int16)
    mn, mx = r.min(axis=2), r.max(axis=2)
    return np.where((mn >= TIMER_WHITE) & (mx - mn <= TIMER_SPREAD), 255, 0).astype(np.uint8)


def _timer_white(img, box):
    """Locator 1 (built from real war frames): the timer is pure white bold text one row above the label,
    centred on it. Node names drawn nearby (even under the timer) are beige, and fail the white test.
    -> (seconds | "?" | None, found_glyph_row)"""
    x, y, w, h = box
    H, W = img.shape[:2]
    cx = x + w / 2
    y0, y1 = max(0, int(y - 2.6 * h)), max(0, int(y - 0.1 * h))
    x0, x1 = max(0, int(cx - 0.42 * w)), min(W, int(cx + 0.42 * w))
    if y1 - y0 < 4 or x1 - x0 < 4:
        return None, False
    reg = img[y0:y1, x0:x1]
    white = _white_mask(reg)
    n, _, st, _ = cv2.connectedComponentsWithStats(white)
    glyphs = [tuple(int(v) for v in st[i][:4]) for i in range(1, n)
              if 0.3 * h <= st[i][3] <= 1.5 * h and st[i][2] <= 1.6 * h and st[i][4] >= 3]
    if not glyphs:
        return None, False
    # rows of glyphs, then runs of neighbouring glyphs in each row. The timer is the run centred over the
    # label (real frames: within ~6 % of its width); white bits of the map (a deer, ring lines) are off
    # centre. Among centred runs the one with most glyphs wins, then the one nearest the label.
    rows = []
    for g in sorted(glyphs, key=lambda g: g[1] + g[3] / 2):
        cy = g[1] + g[3] / 2
        for r in rows:
            if abs(r[0] - cy) < 0.4 * h:
                r[1].append(g)
                break
        else:
            rows.append([cy, [g]])
    mid = cx - x0
    runs = []
    for cy, row in rows:
        row.sort()
        cur = [row[0]]
        for g in row[1:]:
            if g[0] - max(r[0] + r[2] for r in cur) <= 1.3 * h:
                cur.append(g)
            else:
                runs.append((cy, cur))
                cur = [g]
        runs.append((cy, cur))

    def off(run):
        return abs((min(g[0] for g in run) + max(g[0] + g[2] for g in run)) / 2 - mid)

    centred = [r for r in runs if off(r[1]) <= 0.18 * w]
    if not centred:
        return None, False
    cy, run = max(centred, key=lambda r: (len(r[1]), r[0]))
    gx0 = min(g[0] for g in run)
    gx1 = max(g[0] + g[2] for g in run)
    gy0 = min(g[1] for g in run)
    gy1 = max(g[1] + g[3] for g in run)
    if len(run) == 1 and run[0][2] < 0.9 * h:
        return "?", True                     # one narrow glyph: the "?" marker
    # thin strokes can break a glyph ("s" into two small pieces): add the pieces inside the row, then
    # count glyphs as columns of ink
    grown = True
    while grown:                          # repeat: each added piece can reach the next one
        grown = False
        for i in range(1, n):
            px, py, pw, ph, pa = (int(v) for v in st[i])
            if pa >= 2 and py >= gy0 - 2 and py + ph <= gy1 + 2 and px + pw >= gx0 - 1.0 * h \
                    and px <= gx1 + 1.0 * h and (px < gx0 or px + pw > gx1):
                gx0, gx1 = min(gx0, px), max(gx1, px + pw)
                grown = True
    cols = (white[gy0:gy1, gx0:gx1] > 0).any(axis=0)
    n_glyphs = int(np.count_nonzero(np.diff(np.concatenate(([0], cols.astype(np.int8)))) == 1))
    pad = max(4, int(0.3 * h))
    # a node name drawn under the timer (beige: red high, blue low) makes the read unreliable; it once
    # gave "2 s" for 53 m 52 s. Then report it unread (the board keeps the last good time)
    band = reg[max(0, gy0 - 2):gy1 + 2, max(0, gx0 - h):gx1 + h].astype(np.int16)
    beige = int(((band[..., 2] > 190) & (band[..., 2] - band[..., 0] > 45)).sum())
    if beige > 0.5 * int((_white_mask(band) > 0).sum()):
        return None, True
    mn = reg.min(axis=2)[max(0, gy0 - pad):gy1 + pad, max(0, gx0 - pad):gx1 + pad]
    # OCR the grey crop (the pure-white mask alone is too thin to read); high thresholds first, so
    # a beige node name under the timer drops out
    votes = Counter()
    for t, sc in _TIMER_TRIES:
        txt = "".join(wd.text for wd in _ocr_bin(mn, t, sc, 7, "0123456789ms?"))
        v = _parse_timer(txt)
        # the read must fit the glyph row: "7 s" is 2-3 glyphs, "53 m 52 s" is 6 (a node name under
        # the timer once gave "2 s" for 53 m 52 s)
        if isinstance(v, int) and not (n_glyphs <= 4 if v < 60 else n_glyphs >= 4 if v < 600 else n_glyphs >= 5):
            v = None
        if v is not None:
            # a read with one character per glyph column counts double ("5m0s" over 4 glyphs beats
            # tesseract's occasional "5m20s")
            votes[v] += 2 if len(txt.replace(" ", "")) == n_glyphs else 1
            if votes[v] >= 4 and len(votes) == 1:
                break
    # need agreement: two reads at least (one of them glyph-consistent) and a clear winner. A wrong time
    # is worse than "not read" (the board keeps the last good time and the next scan fixes it)
    top = votes.most_common(2)
    if not top or top[0][1] < 3 or (len(top) > 1 and top[0][1] < 2 * top[1][1]):
        return None, True
    return top[0][0], True


_TIMER_TRIES = [(t, sc) for t in (190, 175, 205, 160, 140) for sc in (3, 4)]


def read_timer(img: np.ndarray, box) -> tuple[int | None, bool]:
    """Read the white text drawn just above a fort label ("7 m 25 s" or "?").
    Pure-white glyph row first; the older locators only when it finds no white text at all.
    -> (seconds or None, is_question_mark)"""
    wv, found = _timer_white(img, box)
    if isinstance(wv, int):
        return wv, False
    if wv == "?":
        return None, True
    if found:
        return None, False       # timer text is there but unreadable: "not read" beats a wrong time
    gv, qshape = _timer_geom(img, box)
    if isinstance(gv, int):
        return gv, False
    reads = Counter()
    for v in _timer_glyphs(img, box):
        reads[v] += 1
    for v in _timer_lines(img, box):
        reads[v] += 1
    if reads:
        return reads.most_common(1)[0][0], False
    if gv == "?" or qshape:
        return None, True
    return None, False


def find_landmarks(img: np.ndarray, nodes: dict) -> tuple[list, list[Line]]:
    """Node-name labels on the map. A second OCR pass (other threshold/scale) runs when the first
    finds fewer than 3, since map backgrounds differ a lot by region (Edania is darker and busier)."""
    keys = {_key(n): n for n in nodes}
    mn = img.min(axis=2)

    def one(th, sc):
        lines = merge_lines(_ocr_bin(mn, th, sc, 11))
        out = []
        for ln in lines:
            k = _key(ln.text)
            if len(k) < 5:
                continue
            m = difflib.get_close_matches(k, keys.keys(), 1, 0.8)
            if m:
                # node icon sits ~1.7 label heights under the label text
                out.append((keys[m[0]], ln.cx, ln.cy + 1.7 * max(ln.h, 8)))
        return out, lines

    hits, lines = one(140, 2)
    if len({h[0] for h in hits}) < 3:
        more, lines2 = one(115, 3)       # node names are beige (min channel ~170): small ones need a lower cut
        names = {h[0] for h in hits}
        hits += [h for h in more if h[0] not in names]
        lines = lines + lines2
    # the Node War Status widget lists territory names ("Calpheon", "Valencia"), which read as the
    # Calpheon / Valencia City nodes and broke the map fit on real frames: drop names inside it
    head = next((ln for ln in lines if "warstatus" in _key(ln.text)), None)
    if head is not None:
        hx0, hy0 = head.cx - 1.2 * head.w, head.cy - head.h
        hits = [hh for hh in hits if not (hh[1] >= hx0 and hh[2] >= hy0)]
    return hits, lines


def _w(x, z) -> complex:
    """World point as a complex number in screen orientation for a north-up map (y grows southward)."""
    return complex(x, -z)


def fit_transform(hits, nodes, tol_px: float) -> Transform | None:
    """Similarity fit screen = k * world + t (k complex: zoom AND rotation). The world map turns with
    the camera (real war frames were rotated by ~90 degrees), so a north-up-only fit failed on them."""
    if len(hits) < 2:
        return None
    Wp = np.array([_w(*nodes[n]) for n, _, _ in hits])
    Sp = np.array([complex(sx, sy) for _, sx, sy in hits])
    best = None
    for i, j in itertools.combinations(range(len(hits)), 2):
        dw = Wp[j] - Wp[i]
        if abs(dw) < 3000:
            continue
        k = (Sp[j] - Sp[i]) / dw
        if not 1e-4 < abs(k) < 2:
            continue
        t = Sp[i] - k * Wp[i]
        err = np.abs(k * Wp + t - Sp)
        inl = err < tol_px
        score = (int(inl.sum()), -float(err[inl].sum()))
        if best is None or score > best[0]:
            best = (score, inl)
    if best is None:
        return None
    inl = best[1]
    need = 2 if len(hits) <= 3 else 3
    if inl.sum() < need:
        return None
    A = np.c_[Wp[inl], np.ones(inl.sum(), complex)]
    k, t = np.linalg.lstsq(A, Sp[inl], rcond=None)[0]
    return Transform(complex(k), complex(t), [hits[n][0] for n in range(len(hits)) if inl[n]])


def match_site(wx: float, wz: float, cands: list, far: bool = True) -> tuple[str, str] | None:
    """Nearest fort site -> (territory, site). Close = always; farther (up to SITE_FAR) only when it is
    clearly the nearest (under 60 % of the distance to the next site), because fort icons can sit away
    from the node's own spot and maps like Edania are spread out."""
    if not cands:
        return None
    ds = sorted((((x - wx) ** 2 + (z - wz) ** 2) ** 0.5, k) for k, (x, z) in cands)
    d1, k1 = ds[0]
    d2 = ds[1][0] if len(ds) > 1 else float("inf")
    if d1 < SITE_NEAR or (far and d1 < SITE_FAR and d1 < 0.6 * d2):
        return k1
    return None


_SCALE_FILE = "mapscale.json"
SCALE_FRESH_S = 120


def remember_scale(t: Transform, W: int, H: int):
    """Keep the zoom of the last fitted map (per frame size) for scans that read only one node name."""
    try:
        p = paths.state_dir() / _SCALE_FILE
        d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        d[f"{W}x{H}"] = [t.k.real, t.k.imag, time.time()]
        p.write_text(json.dumps(d), encoding="utf-8")
    except (OSError, ValueError):
        pass


def transform_from_scale(hits, nodes, W: int, H: int, tol_px: float) -> Transform | None:
    """1+ node names and the remembered zoom + rotation: the offset is the median over the names that agree."""
    if not hits:
        return None
    try:
        kr, ki, saved = json.loads((paths.state_dir() / _SCALE_FILE).read_text(encoding="utf-8"))[f"{W}x{H}"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not 0 <= time.time() - saved <= SCALE_FRESH_S:
        return None                      # zoom / rotation change between scans; an old one misplaced forts
    k = complex(kr, ki)
    ts = np.array([complex(sx, sy) - k * _w(*nodes[n]) for n, sx, sy in hits])
    t0 = complex(float(np.median(ts.real)), float(np.median(ts.imag)))
    inl = np.abs(ts - t0) < tol_px
    if not inl.any():
        return None
    return Transform(k, complex(ts[inl].mean()), [hits[n][0] for n in range(len(hits)) if inl[n]])


def read_status(img: np.ndarray, lines: list[Line], territories, aliases: dict | None = None) -> dict:
    """Parse the Node War Status widget -> {territory: (ongoing, exit)}."""
    head = [ln for ln in lines if re.search(r"war\s*status", ln.text.lower())]
    if not head:
        return {}
    hd = head[0]
    H, W = img.shape[:2]
    u = max(hd.h, 8)
    x0, y0 = max(0, int(hd.x - 2 * u)), int(hd.y2)
    x1, y1 = W, min(H, int(hd.y2 + 30 * u))
    crop = img[y0:y1, x0:x1]
    mx = crop.max(axis=2)
    words = _ocr_bin(mx, 120, 2, 11)
    rows = merge_lines(words, gap=1.5)
    ong = next((r for r in rows if "ongoing" in r.text.lower()), None)
    ext = None
    for r in rows:
        for wd in r.words:
            if wd.text.lower().startswith("exit"):
                ext = wd
            if wd.text.lower().startswith("ongoing"):
                ong = wd
    aliases = aliases or {}
    names = list(territories) + [a for a in aliases if a not in territories] + ["[Marine] Balenos"]
    out = {}
    for r in rows:
        t = re.sub(r"^[^A-Za-z\[]+", "", r.text).strip()
        if not t or "war" in t.lower() or "ongoing" in t.lower():
            continue
        m = difflib.get_close_matches(t.lower(), [n.lower() for n in names], 1, 0.75)
        if not m:
            continue
        name = next(n for n in names if n.lower() == m[0])
        name = aliases.get(name, name)
        vals = []
        for col in (ong, ext):
            if col is None:
                vals.append(None)
                continue
            cx = col.cx
            ry = r.cy
            c = mx[max(0, int(ry - 0.9 * u)):int(ry + 0.9 * u),
                   max(0, int(cx - 1.6 * u)):int(cx + 1.6 * u)]
            if c.size == 0 or c.max() < 120:
                vals.append(None)
                continue
            v = Counter()
            for th, sc in itertools.product((130, 100, 160), (3, 4)):
                txt = "".join(wd.text for wd in _ocr_bin(c, th, sc, 7, "0123456789-"))
                if txt.isdigit() and len(txt) <= 2:
                    v[int(txt)] += 1
                    if len(v) == 1 and v[int(txt)] >= 2:
                        break                   # two agreeing reads: enough (this widget was most of a scan)
            vals.append(v.most_common(1)[0][0] if v else None)
        out[name] = tuple(vals)
    return out


# ------------------------------------------------------------------ main
def read_frame(img: np.ndarray, group: str | None = None, progress=None) -> ScanResult:
    """group = the tier's territory group ("Valencia/Edania" for T2); None = work it out from the labels.
    progress(fraction 0..1) is called as the read goes on (for a progress bar)."""
    prog = progress or (lambda _f: None)
    H, W = img.shape[:2]
    res = ScanResult(W, H)
    nodes = load_nodes()
    fdata = load_forts()
    territories = fdata["territories"]

    def _one(box):
        text = read_label(img, box)
        guild, group, is_fort = parse_label(text)
        if not is_fort:
            return None
        x, y, w, h = box
        secs, unk = read_timer(img, box)
        return Fort(int(x + w / 2), int(y + h / 2), w, h, text, guild, group, secs, unk)

    # tesseract runs as subprocesses, so threads run the node-name read, the status widget and every
    # fort's label + timer at the same time
    with ThreadPoolExecutor(max_workers=8) as ex:
        fut_lm = ex.submit(find_landmarks, img, nodes)
        boxes = find_fort_labels(img)
        futs = [ex.submit(_one, b) for b in boxes]
        hits, lines = fut_lm.result()
        fut_status = ex.submit(read_status, img, lines, territories, fdata.get("aliases", {}))
        prog(0.3)
        for i, fu in enumerate(futs, 1):
            f = fu.result()
            if f is not None:
                res.forts.append(f)
            prog(0.3 + 0.65 * i / len(boxes))
        res.status = fut_status.result()
    prog(1.0)

    res.landmarks = [(n, int(x), int(y)) for n, x, y in hits]
    res.transform = fit_transform(hits, nodes, tol_px=40 * H / 1440)
    approx = False
    if res.transform:
        remember_scale(res.transform, W, H)
    else:
        res.transform = transform_from_scale(hits, nodes, W, H, tol_px=40 * H / 1440)
        approx = res.transform is not None       # zoom/rotation guessed from an earlier scan
        if res.transform:
            res.notes.append(f"map position from {len(res.transform.inliers)} node name(s) + the zoom of an "
                             "earlier scan; keep the zoom the same or show more node names if a fort looks wrong")

    # the tier's territory group: chosen, else the one most fort labels name. Forts whose label
    # group was garbled get it too, so a T2 fort is never matched to a T1 site (or the other way).
    if not group:
        seen = Counter(f.group for f in res.forts if f.group)
        group = seen.most_common(1)[0][0] if seen else None
    tier_terrs = set(fdata["groups"].get(group, [])) if group else set()
    if tier_terrs:
        territories = {t: s for t, s in territories.items() if t in tier_terrs}
        for f in res.forts:
            f.group = f.group or group

    # match forts to fort sites
    t = res.transform
    site_pos = {(terr, s): nodes[s] for terr, ss in territories.items() for s in ss if s in nodes}
    if t:
        for (terr, s), (wx, wz) in site_pos.items():
            sx, sy = t.to_screen(wx, wz)
            if 0 <= sx < W and 0 <= sy < H:
                res.on_screen_sites.append((terr, s, int(sx), int(sy)))
        for f in res.forts:
            # the fort icon is drawn ~2 label heights below its label
            wx, wz = t.to_world(f.x, f.y + 2 * f.h)
            allowed = fdata["groups"].get(f.group) if f.group else None
            cands = [(k, v) for k, v in site_pos.items() if not allowed or k[0] in allowed]
            hit = match_site(wx, wz, cands, far=not approx)   # a guessed zoom: only sure matches
            if hit:
                f.site, f.territory = hit[1], hit[0]
            near = min(nodes.items(), key=lambda kv: (kv[1][0] - wx) ** 2 + (kv[1][1] - wz) ** 2)
            f.near = near[0]
    else:
        res.notes.append("map position not recognised (need 2+ readable node names); "
                         "forts matched to the nearest fort-site label instead")
        for f in res.forts:
            best = None
            for name, sx, sy in res.landmarks:
                terr = next((tt for tt, ss in territories.items() if name in ss), None)
                if not terr:
                    continue
                d = (sx - f.x) ** 2 + (sy - f.y) ** 2
                if best is None or d < best[0]:
                    best = (d, name, terr)
            if best and best[0] ** 0.5 < 25 * f.h:
                f.site, f.territory = best[1], best[2]
    return res


def read_file(path, group: str | None = None) -> ScanResult:
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(path)
    return read_frame(img, group)