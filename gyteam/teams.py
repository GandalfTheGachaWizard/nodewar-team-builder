"""Locked-in teams (the composition saved for a war date) and when each player was last in the team.

"Last in the team" counts node wars, not days: every war date counts once, with the locked team of that
date if there is one, else the families in that war's Ikusa log (the War log History archive).
"""
from __future__ import annotations

import base64
import json
import re
import time
import zlib
from datetime import date
from pathlib import Path

from .paths import config_dir

FILE = "teams.json"


def _path() -> Path:
    return config_dir() / FILE


def load_locks() -> dict[str, dict]:
    """war date (yyyy-mm-dd) -> {"team": [family names], "at": unix time locked}."""
    try:
        d = json.loads(_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(locks: dict):
    p = _path()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(locks, indent=1, sort_keys=True), encoding="utf-8")
    tmp.replace(p)


def lock(day: date, names: list[str], parties: dict | None = None):
    """parties: family name -> party (Defense / Flex) kept with the team, so the plan stays the same."""
    locks = load_locks()
    locks[day.isoformat()] = {"team": list(names), "at": time.time(), "parties": dict(parties or {})}
    _save(locks)


def unlock(day: date):
    locks = load_locks()
    if locks.pop(day.isoformat(), None) is not None:
        _save(locks)


def locked_names(day: date) -> list[str] | None:
    e = load_locks().get(day.isoformat())
    return list(e["team"]) if e and isinstance(e.get("team"), list) else None


def locked_parties(day: date) -> dict:
    e = load_locks().get(day.isoformat()) or {}
    return dict(e.get("parties") or {})


def locked_at(day: date) -> float | None:
    e = load_locks().get(day.isoformat())
    return e.get("at") if e else None


# --------------------------------------------------------------------------- team codes
# One line an officer pastes in Discord; another officer's app turns it back into the same locked team.
CODE_PREFIX = "NWTB1:"
_CODE = re.compile(r"NWTB(\d+):([A-Za-z0-9_-]*)")


def encode_code(day: date, tier: int, size: int, flex: int, defense: int, guild: str, names: list[str],
                parties: dict) -> str:
    data = {"d": day.isoformat(), "t": tier, "n": size, "f": flex, "df": defense, "g": guild or "",
            "team": list(names), "p": {k: v for k, v in parties.items() if k in names}}
    raw = zlib.compress(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode(), 9)
    return CODE_PREFIX + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_code(text: str) -> dict:
    """The team in a code (found anywhere in the text). ValueError with a readable reason otherwise."""
    m = _CODE.search(text or "")
    if not m or not m.group(2):
        raise ValueError("No team code found. It starts with NWTB1: (copy it with “Share code”).")
    if m.group(1) != "1":
        raise ValueError("This team code was made by a newer version of the app: update first.")
    b = m.group(2)
    try:
        d = json.loads(zlib.decompress(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4))).decode())
        out = {"day": date.fromisoformat(d["d"]), "tier": int(d["t"]), "size": int(d["n"]),
               "flex": int(d["f"]), "defense": int(d["df"]), "guild": str(d.get("g") or ""),
               "names": [str(n) for n in d["team"]], "parties": {str(k): str(v) for k, v in d["p"].items()}}
    except (ValueError, KeyError, TypeError, AttributeError, zlib.error) as e:
        raise ValueError("The team code is incomplete or damaged: copy the whole code again.") from e
    if out["tier"] not in (1, 2) or not out["names"]:
        raise ValueError("The team code is incomplete or damaged: copy the whole code again.")
    return out


_IKUSA: dict[Path, tuple[float, tuple[date, set[str]] | None]] = {}
_DAY = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


def ikusa_teams(folder: Path) -> list[tuple[date, set[str]]]:
    """(war date, our families in the kill feed) for every archived Ikusa log. Cached per file."""
    out = []
    for p in sorted(folder.glob("*.ikusa.json")):
        try:
            mt = p.stat().st_mtime
        except OSError:
            continue
        hit = _IKUSA.get(p)
        if not hit or hit[0] != mt:
            hit = (mt, _read_ikusa(p))
            _IKUSA[p] = hit
        if hit[1]:
            out.append(hit[1])
    return out


def _read_ikusa(p: Path) -> tuple[date, set[str]] | None:
    m = _DAY.search(p.name)
    if not m:
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        i = (d.get("viewer_state") or {}).get("player_one_index", 3)
        fams = {log["names"][i] for log in d.get("logs") or [] if len(log.get("names") or []) > i}
        return date(int(m[1]), int(m[2]), int(m[3])), {f for f in fams if f}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def history(locks: dict, ikusa: list[tuple[date, set[str]]]) -> list[tuple[date, set[str]]]:
    """One entry per war date, newest first: the locked team, else who was in the Ikusa log.
    Names are casefolded."""
    by_day: dict[date, set[str]] = {}
    for day, fams in ikusa:
        by_day.setdefault(day, set()).update(f.casefold() for f in fams)
    for k, e in locks.items():
        try:
            by_day[date.fromisoformat(k)] = {n.casefold() for n in e.get("team", [])}
        except (ValueError, AttributeError):
            continue
    return sorted(by_day.items(), key=lambda kv: kv[0], reverse=True)


def wars_ago(name: str, hist: list[tuple[date, set[str]]], before: date) -> int | None:
    """1 = in the team at the last node war before `before`, 2 = the one before, ...; None = never."""
    n = name.casefold()
    k = 0
    for day, fams in hist:
        if day >= before:
            continue
        k += 1
        if n in fams:
            return k
    return None


def label(k: int | None, any_history: bool) -> str:
    if k is None:
        return "never" if any_history else "–"
    return "last NW" if k == 1 else f"{k} NWs ago"
