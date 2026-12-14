"""Fort timer settings (settings.json) shared by the Fort timers tab and the overlay process.

Each writer re-reads the file and updates only its own keys, so the overlay
saving its dragged position never clobbers options changed in the app.
"""
from __future__ import annotations

import json

from . import paths

FILE = "settings.json"
DEFAULTS = {
    "show_overlay": False,      # in-game overlay on/off
    "show_in_app": True,        # countdown list in the app window
    "corner": "top-left",
    "margin_x": 330,
    "margin_y": 120,
    "opacity": 0.9,             # overlay background alpha
    "font_pt": 10,
    "monitor": "",              # "" = the game's monitor
    "tier": "auto",             # auto | T1 | T2 | Unlimited (reader.TIERS)
    "keep_scans": True,         # keep the last scan frames (scans/) for troubleshooting
}


def load() -> dict:
    s = dict(DEFAULTS)
    try:
        s.update(json.loads((paths.config_dir() / FILE).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return s


def update(**kw) -> dict:
    s = load()
    s.update(kw)
    p = paths.config_dir() / FILE
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=1), encoding="utf-8")
    tmp.replace(p)
    return s
