"""Tesseract wrapper: word boxes -> merged text lines (uses the app's Tesseract, bundled in the exe)."""
from __future__ import annotations

import io
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from ..signups import find_tesseract


@dataclass
class Word:
    text: str
    x: int
    y: int
    w: int
    h: int
    conf: float

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2


@dataclass
class Line:
    words: list = field(default_factory=list)

    @property
    def text(self):
        return " ".join(w.text for w in self.words)

    @property
    def x(self):
        return min(w.x for w in self.words)

    @property
    def y(self):
        return min(w.y for w in self.words)

    @property
    def x2(self):
        return max(w.x + w.w for w in self.words)

    @property
    def y2(self):
        return max(w.y + w.h for w in self.words)

    @property
    def w(self):
        return self.x2 - self.x

    @property
    def h(self):
        # median word height is robust against glyphs like brackets
        hs = sorted(w.h for w in self.words)
        return hs[len(hs) // 2]

    @property
    def cx(self):
        return (self.x + self.x2) / 2

    @property
    def cy(self):
        return sum(w.cy for w in self.words) / len(self.words)


_exe: list = []


def _tesseract() -> tuple[str, dict, int]:
    if not _exe:
        exe = find_tesseract()
        if not exe:
            raise RuntimeError("Tesseract OCR is not installed (the Windows exe includes it; "
                               "Arch: sudo pacman -S tesseract tesseract-data-eng)")
        env = dict(os.environ)
        bundled = Path(exe).parent / "tessdata"
        if bundled.is_dir():
            env["TESSDATA_PREFIX"] = str(bundled)
        _exe[:] = [(exe, env, 0x08000000 if sys.platform.startswith("win") else 0)]   # CREATE_NO_WINDOW
    return _exe[0]


def run_tesseract(img: Image.Image, psm: int = 11, whitelist: str | None = None,
                  timeout: float = 30) -> list[Word]:
    exe, env, flags = _tesseract()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    cmd = [exe, "stdin", "stdout", "--psm", str(psm), "-l", "eng"]
    if whitelist:
        cmd += ["-c", f"tessedit_char_whitelist={whitelist}"]
    cmd.append("tsv")
    out = subprocess.run(cmd, input=buf.getvalue(), capture_output=True, timeout=timeout, check=False,
                         env=env, creationflags=flags).stdout.decode("utf-8", "replace")
    words = []
    for row in out.splitlines()[1:]:
        p = row.split("\t")
        if len(p) < 12 or not p[11].strip():
            continue
        try:
            conf = float(p[10])
        except ValueError:
            continue
        if conf < 0:
            continue
        words.append(Word(p[11].strip(), int(p[6]), int(p[7]), int(p[8]), int(p[9]), conf))
    return words


def merge_lines(words: list[Word], gap: float = 1.2) -> list[Line]:
    """Join words whose vertical centres match and that are horizontally adjacent
    (on either side) into lines."""
    lines: list[Line] = []
    for w in sorted(words, key=lambda w: w.x):
        best = None
        for ln in lines:
            h = max(ln.h, w.h)
            if abs(ln.cy - w.cy) > 0.45 * h:
                continue
            if w.x - ln.x2 > gap * h or ln.x - (w.x + w.w) > gap * h:
                continue
            best = ln
            break
        if best is None:
            lines.append(Line([w]))
        else:
            best.words.append(w)
            best.words.sort(key=lambda q: q.x)
    return lines
