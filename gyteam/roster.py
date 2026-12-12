"""GuildYapper roster CSV loading and per-war availability."""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from .paths import downloads_dir

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

# Tag -> score adjustment (GuildYapper "habits over the last 13 weeks")
TAG_ADJUST = [
    (re.compile(r"^reliable$", re.I), +0.08),
    (re.compile(r"^old gear$", re.I), -0.05),
    (re.compile(r"^gone quiet$", re.I), -0.15),
    (re.compile(r"^often no answer$", re.I), -0.08),
    (re.compile(r"^never answers$", re.I), -0.15),
    (re.compile(r"^never signed up$", re.I), -0.15),
    (re.compile(r"^rarely signs up$", re.I), -0.10),
    (re.compile(r"^mostly declines$", re.I), -0.10),
    (re.compile(r"^dropped off$", re.I), -0.12),
]
NO_SHOW = re.compile(r"(\d+)\s+no-?shows?", re.I)
AWAY = re.compile(r"away until\s+(\d{1,2})\s+([A-Za-z]{3})[a-z]*(?:\s+(\d{4}))?", re.I)
SKIPS = re.compile(r"skips\s+(.+)", re.I)


def _f(v, default=None):
    try:
        return float(str(v).replace(",", "").strip()) if str(v).strip() != "" else default
    except ValueError:
        return default


def _i(v, default=0):
    x = _f(v)
    return int(x) if x is not None else default


@dataclass
class Player:
    name: str
    cls: str
    spec: str                     # Awakening / Succession / Ascension
    tags: list[str]
    note: str
    availability: list[str]       # NW days; empty = unknown (treated as available)
    wars: int
    attendance: float             # 0..100
    kd: float | None
    kills: int
    deaths: int
    dmg: float | None
    dmg_taken: float | None
    ccs: float | None
    healing: float | None
    ally_heal: float | None
    guild: str
    garmoth: str
    prio: int
    gearscore: int
    party: str
    raw: dict = field(default_factory=dict)

    @property
    def class_spec(self) -> str:
        return f"{self.cls} ({self.spec})"

    def tag_adjust(self) -> float:
        adj = 0.0
        for t in self.tags:
            for rx, a in TAG_ADJUST:
                if rx.match(t):
                    adj += a
            m = NO_SHOW.search(t)
            if m:
                adj -= 0.04 * int(m.group(1))
        return adj

    def away_until(self, ref: date) -> date | None:
        for t in self.tags:
            m = AWAY.search(t)
            if not m:
                continue
            day, mon = int(m.group(1)), MONTHS.get(m.group(2).lower()[:3])
            if not mon:
                continue
            year = int(m.group(3)) if m.group(3) else ref.year
            try:
                d = date(year, mon, day)
            except ValueError:
                continue
            if not m.group(3) and d < ref - timedelta(days=180):
                d = date(year + 1, mon, day)
            return d
        return None

    def unavailable_reason(self, war: date) -> str | None:
        until = self.away_until(war)
        if until and war <= until:
            return f"Away until {until:%d %b}"
        wd = DAYS[war.weekday()]
        for t in self.tags:
            m = SKIPS.search(t)
            if m and wd.lower() in m.group(1).lower():
                return f"Skips {wd}"
        if self.availability and wd not in self.availability:
            return f"Not available {wd}"
        return None


def split_class(text: str) -> tuple[str, str]:
    m = re.match(r"\s*(.+?)\s*\((\w+)\)\s*$", text or "")
    if m:
        return m.group(1).strip(), m.group(2).strip().capitalize()
    return (text or "Unknown").strip(), "Awakening"


def _col(row: dict, *names, default=""):
    for n in names:            # exact header first ("Party" must not hit "Party Index")
        for k, v in row.items():
            if k and k.strip().lower() == n.lower():
                return v if v is not None else default
    for n in names:
        for k, v in row.items():
            if k and k.strip().lower().startswith(n.lower()):
                return v if v is not None else default
    return default


def load_csv(path: str | Path) -> list[Player]:
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    rows = list(csv.DictReader(text.splitlines()))
    players = []
    for r in rows:
        name = _col(r, "Family Name").strip()
        if not name:
            continue
        cls, spec = split_class(_col(r, "Class"))
        tags = [t.strip() for t in _col(r, "Tags").split(";") if t.strip()]
        avail = [d.strip()[:3].capitalize() for d in _col(r, "NW Availability").split(",") if d.strip()]
        players.append(Player(
            name=name, cls=cls, spec=spec, tags=tags, note=_col(r, "Officer Note").strip(),
            availability=avail, wars=_i(_col(r, "Wars")), attendance=_f(_col(r, "Att"), 0.0),
            kd=_f(_col(r, "K/D")), kills=_i(_col(r, "Kills")), deaths=_i(_col(r, "Deaths")),
            dmg=_f(_col(r, "Avg DMG (")), dmg_taken=_f(_col(r, "Avg DMG Taken")),
            ccs=_f(_col(r, "Avg CCs")), healing=_f(_col(r, "Avg Healing")),
            ally_heal=_f(_col(r, "Avg Ally Heal")), guild=_col(r, "Guild").strip(),
            garmoth=_col(r, "Garmoth").strip(), prio=_i(_col(r, "Total Prio")),
            gearscore=_i(_col(r, "Gearscore")), party=_col(r, "Party").strip() or "Main", raw=r))
    return players


def export_date(path: str | Path) -> date:
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", Path(path).name)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass
    return date.fromtimestamp(Path(path).stat().st_mtime)


def latest_roster_csv(folder: Path | None = None) -> Path | None:
    folder = folder or downloads_dir()
    try:
        files = list(folder.glob("guild-yapper-roster*.csv"))
    except OSError:
        return None
    return max(files, key=lambda p: p.stat().st_mtime) if files else None
