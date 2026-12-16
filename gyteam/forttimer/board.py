"""Board state: forts found by scans, their end times, persisted to disk.

OCR runs once per scan; afterwards the overlay counts down from the stored end
time. A new scan merges into the board (a fort re-read replaces its old value).
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

from . import paths
from .reader import ScanResult, load_forts

STATE_FILE = "board.json"


def state_path():
    return paths.state_dir() / STATE_FILE


def empty_board() -> dict:
    return {"version": 1, "scans": 0, "scanned_at": None, "status": {}, "forts": {},
            "empty_sites": [], "notes": []}


def load_board() -> dict:
    try:
        b = json.loads(state_path().read_text(encoding="utf-8"))
        if b.get("version") == 1:
            return b
    except (OSError, ValueError):
        pass
    return empty_board()


def save_board(b: dict):
    p = state_path()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(b, indent=1), encoding="utf-8")
    tmp.replace(p)


def merge_scan(board: dict, res: ScanResult, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    board["scans"] = board.get("scans", 0) + 1
    board["scanned_at"] = now
    board["notes"] = list(res.notes)
    if res.status:
        board["status"] = {k: list(v) for k, v in res.status.items()}
    forts = board.setdefault("forts", {})
    found_sites = set()
    for f in res.forts:
        end = now + f.timer_s if f.timer_s is not None else None
        key = f.site or (f"near {f.near}" if f.near else f"fort {f.x},{f.y}")
        if end is not None and not f.site:
            # place not read this time (zoomed out, no node names): a placed fort with the same end time
            # is this fort
            same = next((k for k, v in forts.items() if v.get("site") and v.get("end")
                         and abs(v["end"] - end) <= 4 and v.get("seen") != now), None)
            if same:
                key = same
                f.site, f.territory = forts[same]["site"], forts[same].get("territory", "")
        if end is not None:
            # the same fort read before without its place (map panned/zoomed): same end time = same fort
            for k, v in list(forts.items()):
                if k != key and not v.get("site") and v.get("end") and abs(v["end"] - end) <= 4 \
                        and v.get("seen") != now:
                    old_v = forts.pop(k)
                    if not f.site and key.startswith("fort ") and k.startswith("near "):
                        key = k                       # keep the better name
                    forts.setdefault(key, old_v)
        found_sites.add(f.site)
        old = forts.get(key, {})
        entry = {
            "site": f.site or old.get("site", ""),
            "territory": f.territory or old.get("territory", ""),
            "near": f.near,
            "guild": f.guild or old.get("guild", ""),
            "group": f.group or old.get("group", ""),
            "seen": now,
            "unknown": bool(f.unknown),
            "end": None,
            "manual": False,
        }
        if f.timer_s is not None:
            entry["end"] = now + f.timer_s
            entry["unknown"] = False
        elif not f.unknown and old.get("end"):
            entry["end"] = old["end"]          # timer unreadable this time: keep last one
            entry["manual"] = bool(old.get("manual"))
        elif not f.unknown and old.get("unknown"):
            entry["unknown"] = True            # "?" hidden this time: keep it
        entry["read"] = "timer" if f.timer_s is not None else ("?" if f.unknown else "unread")
        forts[key] = entry
    # fort sites that were on screen but had no fort label: no fort there
    empty = set(board.get("empty_sites", []))
    for terr, site, _, _ in res.on_screen_sites:
        if site not in found_sites:
            empty.add(site)
    empty -= {v.get("site") for v in forts.values()}
    board["empty_sites"] = sorted(empty)
    return board


@dataclass
class Row:
    site: str
    territory: str
    guild: str
    state: str          # "timer" | "?" | "ended" | "unread" | "unseen" | "empty"
    remaining: float | None
    key: str = ""       # board["forts"] key ("" for sites with no fort entry)
    manual: bool = False
    read_at: float | None = None


def set_timer(board: dict, site: str, seconds: float | None, territory: str = "",
              unknown: bool = False, now: float | None = None) -> dict:
    """Manual edit from the GUI: set a fort's remaining time (or mark it '?')."""
    now = time.time() if now is None else now
    forts = board.setdefault("forts", {})
    key = site if site in forts else next((k for k, v in forts.items() if v.get("site") == site), site)
    e = forts.get(key) or {"site": site, "territory": territory, "near": "", "guild": "",
                           "group": "", "seen": now}
    e["end"] = now + seconds if seconds is not None else None
    e["unknown"] = bool(unknown)
    e["manual"] = True
    e["read"] = "manual"
    forts[key] = e
    if site in board.get("empty_sites", []):
        board["empty_sites"].remove(site)
    return board


def remove(board: dict, key: str) -> dict:
    board.get("forts", {}).pop(key, None)
    return board


def fmt_remaining(sec: float | None) -> str:
    if sec is None:
        return ""
    sec = max(0, int(round(sec)))
    return f"{sec // 60}:{sec % 60:02d}"


def active_territories(board: dict) -> list[str]:
    terrs = []
    for v in board.get("forts", {}).values():
        if v.get("territory") and v["territory"] not in terrs:
            terrs.append(v["territory"])
    return terrs


def rows(board: dict, now: float | None = None, sites: bool = False) -> list[Row]:
    """Forts on the board, soonest first. sites=True adds the tier's other fort sites
    ("no fort" / "not scanned")."""
    now = time.time() if now is None else now
    out = []
    for key, v in board.get("forts", {}).items():
        name = v.get("site") or ("Fort (place not read)" if key.startswith("fort ") else key)
        extra = dict(key=key, manual=bool(v.get("manual")), read_at=v.get("seen"))
        if v.get("end"):
            rem = v["end"] - now
            out.append(Row(name, v.get("territory", ""), v.get("guild", ""),
                           "timer" if rem > 0 else "ended", rem, **extra))
        else:
            out.append(Row(name, v.get("territory", ""), v.get("guild", ""),
                           "?" if v.get("unknown") else "unread", None, **extra))
    if not sites:
        order = {"timer": 0, "ended": 1, "?": 2, "unread": 3}
        out.sort(key=lambda r: (order[r.state], r.remaining if r.remaining is not None else 0, r.site))
        return out
    # the other fort sites of the territories in play
    fdata = load_forts()
    seen = {r.site for r in out}
    empty = set(board.get("empty_sites", []))
    for terr in active_territories(board):
        for s in fdata["territories"].get(terr, []):
            if s not in seen:
                out.append(Row(s, terr, "", "empty" if s in empty else "unseen", None))
    order = {"timer": 0, "ended": 1, "?": 2, "unread": 3, "unseen": 4, "empty": 5}
    out.sort(key=lambda r: (order[r.state], r.remaining if r.remaining is not None else 0, r.site))
    return out


def summary(board: dict, now: float | None = None) -> list[str]:
    """One line per territory in play: ongoing count vs forts with a timer."""
    rs = rows(board, now, sites=True)
    status = board.get("status", {})
    lines = []
    terrs = active_territories(board)
    if not terrs:
        ong = [f"{t} {v[0]}" for t, v in status.items() if v and v[0]]
        return ["Ongoing: " + " · ".join(ong)] if ong else []
    for t in terrs:
        timed = sum(1 for r in rs if r.territory == t and r.state == "timer")
        q = sum(1 for r in rs if r.territory == t and r.state in ("?", "unread"))
        ong = status.get(t, [None, None])[0]
        if ong is not None:
            missing = max(0, ong - timed)
            lines.append(f"{t}: {ong} ongoing · {timed} timed · {missing} without timer")
        else:
            lines.append(f"{t}: {timed} timed · {q} without timer")
    return lines