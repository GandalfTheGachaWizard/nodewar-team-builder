"""One scan = capture (or load) a frame, OCR it, merge into the board.

Timing: a fort's end time is anchored to the moment the frame was captured
(the midpoint of the grim call, ~20 ms), NOT to when OCR finished, so the
seconds spent on OCR are already accounted for. The game itself only shows
whole seconds, so every read carries up to 1 s of rounding.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from . import board as B
from .reader import ScanResult, read_file, read_frame

OLD_FILE_S = 2 * 3600


@dataclass
class Outcome:
    result: ScanResult
    captured_at: float          # when the frame was taken (epoch s)
    ocr_s: float                # how long reading took (already compensated)
    source: str
    notes: list = field(default_factory=list)

    @property
    def timers(self):
        return sum(1 for f in self.result.forts if f.timer_s is not None)

    def text(self) -> str:
        n = len(self.result.forts)
        if not n:
            msg = "no fort labels found: open the world map (M) on the war area and zoom in"
        else:
            msg = f"{n} fort(s), {self.timers} timer(s) read"
        lag = time.time() - self.captured_at
        msg += f" · OCR {self.ocr_s:.1f} s (compensated, timers count from capture)"
        if lag > 60:
            msg += f" · frame is {int(lag // 60)} min old"
        return "\n".join([msg] + self.notes + list(self.result.notes))


def tier_group() -> str | None:
    from . import settings as S
    from .reader import TIERS
    return TIERS.get(S.load().get("tier", "auto"))


KEEP_SCANS = 20


def keep_scan(img, res: ScanResult, t_cap: float):
    """Save the frame + what was read (scans/ in the fort timer config folder, last KEEP_SCANS kept),
    so a bad read can be checked and the reader tuned afterwards. Never leaves this computer."""
    from . import paths
    from . import settings as S
    if not S.load().get("keep_scans", True):
        return
    try:
        import json

        import cv2
        d = paths.state_dir() / "scans"
        d.mkdir(exist_ok=True)
        stem = time.strftime("%Y-%m-%d_%H%M%S", time.localtime(t_cap))
        cv2.imwrite(str(d / f"{stem}.png"), img)
        info = {"forts": [dict(site=f.site, territory=f.territory, near=f.near, group=f.group, timer_s=f.timer_s,
                               unknown=f.unknown, x=f.x, y=f.y, label=f.label) for f in res.forts],
                "landmarks": res.landmarks, "fitted": bool(res.transform), "status": res.status,
                "notes": res.notes}
        (d / f"{stem}.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
        for old in sorted(d.glob("*.png"))[:-KEEP_SCANS]:
            old.unlink(missing_ok=True)
            old.with_suffix(".json").unlink(missing_ok=True)
    except Exception:       # troubleshooting aid only: never break a scan
        pass


def scan_game() -> Outcome:
    from .capture import capture_still
    img, desc, t_cap, settled = capture_still()
    t1 = time.time()
    res = read_frame(img, tier_group())
    out = Outcome(res, t_cap, time.time() - t1, desc)
    if not settled:
        out.notes.append("the map kept moving during the capture; scan again holding still")
    keep_scan(img, res, t_cap)
    return out


def scan_image(path: str, now: float | None = None) -> Outcome:
    """Screenshot file: count from the file's modification time when it is recent
    (a screenshot saved by the game/screenshot tool), else from now."""
    now = time.time() if now is None else now
    notes = []
    try:
        mt = os.path.getmtime(path)
    except OSError:
        mt = now
    if 0 <= now - mt <= OLD_FILE_S:
        cap = mt
    else:
        cap = now
        notes.append("old file: its timers are counted from now, not from when it was taken")
    t1 = time.time()
    res = read_file(path, tier_group())
    return Outcome(res, cap, time.time() - t1, os.path.basename(path), notes)


def apply(out: Outcome) -> dict:
    b = B.merge_scan(B.load_board(), out.result, out.captured_at)
    b["last_scan"] = {"captured_at": out.captured_at, "ocr_s": round(out.ocr_s, 2),
                      "source": out.source, "forts": len(out.result.forts),
                      "timers": out.timers}
    B.save_board(b)
    return b
