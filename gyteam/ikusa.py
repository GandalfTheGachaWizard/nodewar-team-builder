"""Ikusa node-war logs (`*.ikusa.json`, format "ikusa-raw-session"): parse the kill feed and
judge players, roles and composition.

Each log line: names = [our character, enemy guild, enemy character, our family, enemy family],
isKill = True when our player got the kill, False when they died. Ikusa records no damage or class,
so class/role come from the roster and the class benchmarks from GuildYapper.
"""
from __future__ import annotations

import json
import re
import statistics
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from pathlib import Path

from .builder import Result, Scored, Settings, recommend_classes, role_targets
from .guildyapper import MetaModel
from .paths import downloads_dir

ABOVE, AVERAGE, BELOW = "Above average", "Average", "Underperformed"


@dataclass
class PlayerWar:
    family: str
    kills: int = 0
    deaths: int = 0
    first: str = ""
    last: str = ""
    structures: int = 0
    killed_by: dict = field(default_factory=dict)     # enemy guild -> deaths

    @property
    def kd(self) -> float:
        return self.kills / self.deaths if self.deaths else float(self.kills)


@dataclass
class War:
    path: Path
    day: date
    alliance: str
    start: str
    end: str
    players: dict[str, PlayerWar]                     # family (as logged) -> stats
    guilds: dict[str, list[int]]                      # enemy guild -> [our kills, our deaths]

    @property
    def kills(self) -> int:
        return sum(p.kills for p in self.players.values())

    @property
    def deaths(self) -> int:
        return sum(p.deaths for p in self.players.values())

    @property
    def minutes(self) -> float:
        try:
            a, b = (datetime.strptime(t, "%H:%M:%S") for t in (self.start, self.end))
            return max(1.0, (b - a).total_seconds() / 60 % 1440)
        except ValueError:
            return 0.0


def latest_log(folder: Path | None = None) -> Path | None:
    folder = folder or downloads_dir()
    try:
        files = list(folder.glob("*.ikusa.json"))
    except OSError:
        return None
    return max(files, key=lambda p: p.stat().st_mtime) if files else None


def load(path: str | Path) -> War:
    path = Path(path)
    d = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(d, dict) or "logs" not in d:
        raise ValueError("not an Ikusa session file (no 'logs')")
    vs = d.get("viewer_state") or {}
    i_fam, i_guild = vs.get("player_one_index", 3), vs.get("guild_index", 1)
    players: dict[str, PlayerWar] = {}
    guilds: dict[str, list[int]] = {}
    times = []
    for log in d["logs"]:
        names = log.get("names") or []
        if len(names) <= max(i_fam, i_guild):
            continue
        fam, guild, t = names[i_fam], names[i_guild] or "?", log.get("time", "")
        pw = players.setdefault(fam, PlayerWar(fam))
        g = guilds.setdefault(guild, [0, 0])
        if log.get("isKill"):
            pw.kills += 1
            g[0] += 1
        else:
            pw.deaths += 1
            g[1] += 1
            pw.killed_by[guild] = pw.killed_by.get(guild, 0) + 1
        pw.first = pw.first or t
        pw.last = t or pw.last
        if t:
            times.append(t)
    for ev in d.get("structure_events") or []:
        fam = ev.get("family_name")
        if fam and ev.get("event") == "installed":
            players.setdefault(fam, PlayerWar(fam)).structures += 1
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", path.name) or re.search(r"(\d{4})-(\d{2})-(\d{2})",
                                                                     d.get("saved_at", ""))
    day = date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else \
        date.fromtimestamp(path.stat().st_mtime)
    alliance = (d.get("session_origin") or {}).get("alliance_label", "")
    return War(path, day, alliance, min(times) if times else "", max(times) if times else "",
               players, guilds)


# --------------------------------------------------------------------------- analysis

@dataclass
class PlayerVerdict:
    pw: PlayerWar
    s: Scored | None             # roster entry (class, role, GuildYapper stats)
    score: float                 # 1.0 = as expected for their class in this war
    verdict: str
    why: str


@dataclass
class RoleStat:
    role: str
    present: int
    target: int
    kills: int
    deaths: int

    @property
    def kd(self) -> float:
        return self.kills / self.deaths if self.deaths else float(self.kills)


@dataclass
class Analysis:
    war: War
    players: list[PlayerVerdict]
    roles: list[RoleStat]
    classes: list[tuple[str, int, int, int]]          # class_spec, players, kills, deaths
    recruit: list                                      # builder.Invite (class stand-ins)
    notes: list[str]


W_WAR, W_STATS = 0.6, 0.4      # this war vs class average  /  GuildYapper stats vs class average


def _class_kd(s: Scored | None, fallback: float) -> float:
    if s and s.meta and s.meta.per_war.get("kd"):
        return s.meta.per_war["kd"]
    return fallback


def analyse(war: War, scored: list[Scored], meta: MetaModel, st: Settings) -> Analysis:
    """Judge each player against the GuildYapper average for their own class/spec.

    war index  = (war K/D / class-average K/D) / war difficulty, where difficulty = team K/D this war
                 / the K/D the classes that showed up normally get (so a lost war doesn't make
                 everyone 'bad'). Shai have a very low class K/D, so this mostly measures deaths.
    stats index = the player's GuildYapper stats vs their class (damage 60 % · CC 25 % · K/D 15 %).
    score = 60 % war + 40 % stats; 1.0 = exactly class average. Few fights -> pulled toward 1.
    """
    by_name = {s.p.name.lower(): s for s in scored}
    kds = [m.per_war["kd"] for m in meta.specs.values()
           if m.role != "support" and not m.low_sample and m.per_war.get("kd")]
    med_kd = statistics.median(kds) if kds else 1.0
    team_kd = (war.kills + 1) / (war.deaths + 1)
    present = [by_name.get(pw.family.lower()) for pw in war.players.values()]
    expected = statistics.mean(_class_kd(s, med_kd) for s in present) if present else med_kd
    difficulty = max(0.2, team_kd / expected) if expected else 1.0

    verdicts = []
    for pw in war.players.values():
        s = by_name.get(pw.family.lower())
        ckd = _class_kd(s, med_kd)
        own_kd = (pw.kills + 1) / (pw.deaths + 1)
        war_idx = min(2.5, own_kd / ckd / difficulty)
        fights = pw.kills + pw.deaths
        conf = min(1.0, fights / 15)                     # few fights -> pulled toward average
        war_idx = 1 + conf * (war_idx - 1)
        cls = s.p.class_spec if s else "unknown class"
        why = [f"war K/D {pw.kd:.2f} ({pw.kills}/{pw.deaths}) vs {cls} avg {ckd:.2f}"]
        if s and s.p.wars > 0:
            stats_idx = min(2.0, s.perf / 0.5)
            score = W_WAR * war_idx + W_STATS * stats_idx
            why.append(f"GuildYapper stats {s.perf * 100:.0f}/100 vs class (50 = class avg)")
        else:
            score = war_idx
            why.append("no GuildYapper stats, war only")
        if conf < 1:
            why.append(f"{fights} fights, low confidence")
        verdict = ABOVE if score >= 1.2 else BELOW if score <= 0.8 else AVERAGE
        verdicts.append(PlayerVerdict(pw, s, score, verdict, "; ".join(why)))
    verdicts.sort(key=lambda v: -v.score)

    # roles / classes
    present = [v.s for v in verdicts if v.s]
    tst = replace(st, size=max(st.size, len(present)))
    targets = role_targets(tst)
    roles = []
    for role, tgt in targets.items():
        vs = [v for v in verdicts if v.s and v.s.role == role]
        roles.append(RoleStat(role, len(vs), tgt, sum(v.pw.kills for v in vs), sum(v.pw.deaths for v in vs)))
    cls: dict[str, list[int]] = {}
    for v in verdicts:
        key = v.s.p.class_spec if v.s else "Unknown (not in roster)"
        c = cls.setdefault(key, [0, 0, 0])
        c[0] += 1
        c[1] += v.pw.kills
        c[2] += v.pw.deaths
    classes = sorted(((k, *c) for k, c in cls.items()), key=lambda x: -(x[2] + 1) / (x[3] + 1))

    # recruit: best classes for the composition that actually showed up
    fake = Result(scored=present, baseline=present, team=present, bench=[], out=[], swaps=[],
                  sub_plan={}, warnings=[], targets=targets)
    recruit = recommend_classes(fake, tst, meta) if meta.ok else []

    notes = []
    for r in roles:
        if r.target and r.present < r.target * 0.6:
            notes.append(f"Short on {r.role}: {r.present} of {r.target} wanted for {tst.size} players.")
        elif r.target and r.present > r.target * 1.5:
            notes.append(f"Too many {r.role}: {r.present} vs {r.target} wanted.")
    combat_roles = [r for r in roles if r.role != "support" and r.present]
    if combat_roles:
        worst = min(combat_roles, key=lambda r: r.kd)
        best = max(combat_roles, key=lambda r: r.kd)
        if worst is not best:
            notes.append(f"Best role this war: {best.role} (K/D {best.kd:.2f}); worst: {worst.role} "
                         f"(K/D {worst.kd:.2f}, {worst.deaths} deaths).")
    if war.guilds:
        g, (k, d) = max(war.guilds.items(), key=lambda kv: kv[1][1])
        notes.append(f"Most deaths to {g}: {d} (we killed {k} of theirs).")
    unknown = [v.pw.family for v in verdicts if not v.s]
    if unknown:
        notes.append("Not in the roster CSV (no class): " + ", ".join(unknown))
    notes.insert(0, f"War difficulty ×{difficulty:.2f}: team K/D {war.kills / max(1, war.deaths):.2f} vs "
                    f"{expected:.2f} these classes normally get; war K/Ds are adjusted by it.")
    return Analysis(war, verdicts, roles, classes, recruit, notes)
