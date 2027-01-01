"""Ikusa node-war logs (`*.ikusa.json`, format "ikusa-raw-session"): parse the kill feed and
judge players, roles and composition.

Each log line: names = [our character, enemy guild, enemy character, our family, enemy family],
isKill = True when our player got the kill, False when they died. Ikusa records no damage or class,
so class/role come from the roster and the class benchmarks from GuildYapper.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import statistics
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time as dtime
from pathlib import Path

from .builder import Result, Scored, Settings, bsr_priority, load_bsr, recommend_classes, role_targets
from .guildyapper import MetaModel
from .paths import config_dir, downloads_dir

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
    kills_vs: dict = field(default_factory=dict)      # enemy guild -> kills

    @property
    def kd(self) -> float:
        return self.kills / self.deaths if self.deaths else float(self.kills)


@dataclass
class Event:
    """One kill-feed line. t = seconds since midnight (continues past 24:00 for wars over midnight)."""
    t: int
    kill: bool                  # True = our player got the kill, False = our player died
    family: str                 # our player
    guild: str                  # enemy guild
    enemy: str                  # enemy family
    pos: tuple[float, float] | None = None            # world x, z (same axes as the node map)

    @property
    def clock(self) -> str:
        t = self.t % 86400
        return f"{t // 3600:02d}:{t // 60 % 60:02d}:{t % 60:02d}"


@dataclass
class War:
    path: Path
    day: date
    alliance: str
    start: str
    end: str
    players: dict[str, PlayerWar]                     # family (as logged) -> stats
    guilds: dict[str, list[int]]                      # enemy guild -> [our kills, our deaths]
    events: list[Event] = field(default_factory=list)
    region: str = ""                                  # e.g. "balenos"
    mode: str = ""                                    # "nodewar" / "construction"
    captures: list = field(default_factory=list)      # raw nodewar_fort_captures (newer Ikusa versions)
    stats: dict = field(default_factory=dict)         # family (casefold) -> CsvStats from Ikusa's result CSV
    stats_path: Path | None = None
    guild_ids: dict = field(default_factory=dict)     # guild id -> guild name (alliance_roster, newer Ikusa)
    war_forts: list = field(default_factory=list)     # [(region, fort name)] this war's forts (fort_hp nodes)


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



@dataclass
class CsvStats:
    """One row of Ikusa's '<dd.mm.yyyy>_nodewar_result.csv' export (this war's real numbers)."""
    name: str
    cls: str
    spec: str
    kills: int
    deaths: int
    damage: int
    cc: int
    support: int                 # healing / buffs given to allies (Shai)
    alive_s: int                 # seconds in the war minus seconds dead
    dead_s: int = 0

    @property
    def is_shai(self) -> bool:
        return self.cls.strip().casefold() == "shai"


_DATE_PATTERNS = (re.compile(r"(?<!\d)(\d{4})[-._](\d{2})[-._](\d{2})(?!\d)"),     # yyyy-mm-dd
                  re.compile(r"(?<!\d)(\d{2})[-._](\d{2})[-._](\d{4})(?!\d)"))     # dd-mm-yyyy / dd.mm.yyyy


def file_date(name: str) -> date | None:
    for i, rx in enumerate(_DATE_PATTERNS):
        m = rx.search(name)
        if m:
            a, b, c = (int(x) for x in m.groups())
            try:
                return date(a, b, c) if i == 0 else date(c, b, a)
            except ValueError:
                continue
    return None


def find_stats_csv(json_path: Path, day: date) -> Path | None:
    """The Ikusa result CSV next to the log with the same date (names differ, dates match)."""
    try:
        cands = [p for p in json_path.parent.glob("*.csv") if file_date(p.name) == day]
    except OSError:
        return None
    if not cands:
        return None
    # the archive keeps it as <log name>.result.csv; else prefer *nodewar*result*, newest first
    same = json_path.with_name(json_path.name.replace(".ikusa.json", ".result.csv"))
    if same in cands:
        return same
    if json_path.parent.name == "wars" and json_path.parent.parent == config_dir():
        return None                          # archive: only the CSV saved with this log
    return max(cands, key=lambda p: ("result" in p.name.lower(), "nodewar" in p.name.lower(), p.stat().st_mtime))


def load_stats_csv(path: Path) -> dict[str, CsvStats]:
    def i(v):
        try:
            return int(float(v or 0))
        except ValueError:
            return 0
    out = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            name = (r.get("name") or "").strip()
            if not name:
                continue
            out[name.casefold()] = CsvStats(name, r.get("class", ""), r.get("spec", ""), i(r.get("kills")),
                                            i(r.get("deaths")), i(r.get("damage_dealt")), i(r.get("cc")),
                                            i(r.get("support")),
                                            max(0, i(r.get("participation_sec")) - i(r.get("time_dead_sec"))),
                                            i(r.get("time_dead_sec")))
    return out


def log_dirs() -> list[Path]:
    """Where Ikusa exports usually land: Downloads and Documents/ikusa."""
    home = Path.home()
    return [downloads_dir(), home / "Documents" / "ikusa", home / "Documents" / "Ikusa"]


def latest_log(folder: Path | None = None) -> Path | None:
    files = []
    for d in ([folder] if folder else log_dirs()):
        try:
            files += list(d.glob("*.ikusa.json"))
        except OSError:
            continue
    return max(files, key=lambda p: p.stat().st_mtime) if files else None


def load(path: str | Path) -> War:
    path = Path(path)
    d = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(d, dict) or "logs" not in d:
        raise ValueError("not an Ikusa session file (no 'logs')")
    vs = d.get("viewer_state") or {}
    i_fam, i_guild = vs.get("player_one_index", 3), vs.get("guild_index", 1)
    i_enemy = vs.get("player_two_index", 4)
    players: dict[str, PlayerWar] = {}
    guilds: dict[str, list[int]] = {}
    times = []
    events: list[Event] = []
    prev = None
    day_off = 0
    for log in d["logs"]:
        names = log.get("names") or []
        if len(names) <= max(i_fam, i_guild):
            continue
        fam, guild, t = names[i_fam], names[i_guild] or "?", log.get("time", "")
        sec = _secs(t)
        if sec is not None:
            if prev is not None and sec + day_off < prev - 6 * 3600:      # crossed midnight
                day_off += 86400
            prev = sec + day_off
            p = log.get("position") or {}
            pos = (float(p["x"]), float(p["y"])) if "x" in p and "y" in p else None
            events.append(Event(prev, bool(log.get("isKill")), fam, guild,
                                names[i_enemy] if len(names) > i_enemy else "", pos))
        pw = players.setdefault(fam, PlayerWar(fam))
        g = guilds.setdefault(guild, [0, 0])
        if log.get("isKill"):
            pw.kills += 1
            g[0] += 1
            pw.kills_vs[guild] = pw.kills_vs.get(guild, 0) + 1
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
    events.sort(key=lambda e: e.t)
    war = War(path, day, alliance, min(times) if times else "", max(times) if times else "",
              players, guilds, events, str(d.get("my_region") or ""), str(d.get("war_mode") or ""),
              list(d.get("nodewar_fort_captures") or []))
    war.guild_ids = {r[2]: r[3] for r in ((d.get("alliance_roster") or {}).get("names") or [])
                     if isinstance(r, list) and len(r) >= 4}
    war.war_forts = [(n[1], n[3]) for n in ((d.get("fort_hp") or {}).get("nodes") or [])
                     if isinstance(n, list) and len(n) >= 4]
    sp = find_stats_csv(path, day)
    if sp:
        try:
            war.stats, war.stats_path = load_stats_csv(sp), sp
        except (OSError, ValueError, csv.Error):
            pass
    return war


def _part_s(c) -> int:
    return c.alive_s + c.dead_s


def _secs(t: str) -> int | None:
    m = re.fullmatch(r"(\d{1,2}):(\d{2}):(\d{2})", t or "")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) if m else None


# --------------------------------------------------------------------------- analysis

@dataclass
class PlayerVerdict:
    pw: PlayerWar
    s: Scored | None             # roster entry (class, role, GuildYapper stats)
    score: float                 # 1.0 = as expected for their class in this war
    verdict: str
    why: str
    war_idx: float = 1.0         # this war only (class + difficulty adjusted), used for trends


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


def analyse(war: War, scored: list[Scored], meta: MetaModel, st: Settings, recruit: bool = True) -> Analysis:
    """Judge each player against the GuildYapper average for their own class/spec.

    With Ikusa's result CSV (damage / CC / support this war) the war part uses those real numbers:
      attackers  45 % damage + 35 % K/D + 20 % CC     Shai/support  60 % support + 25 % K/D + 15 % CC
    each as a ratio to the class average per war (scaled down for players who were in only part of the war),
    and score = 85 % this war + 15 % GuildYapper stats. Without the CSV it works as below.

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

    # Ikusa result CSV: this war's real damage / CC / support, compared with the class average per war
    full_s = max((c.alive_s for c in war.stats.values()), default=0) if war.stats else 0
    full_s = max(full_s, max((_part_s(c) for c in war.stats.values()), default=0))

    def role_median(key: str, support: bool) -> float:
        xs = [getattr(c, key) for c in war.stats.values() if c.is_shai == support and getattr(c, key) > 0]
        return statistics.median(xs) if xs else 0.0

    verdicts = []
    for pw in war.players.values():
        s = by_name.get(pw.family.lower())
        cs = war.stats.get(pw.family.casefold())
        cm = (meta.lookup(cs.cls, cs.spec) if cs and meta.ok else None) or (s.meta if s else None)
        ckd = cm.per_war["kd"] if cm and cm.per_war.get("kd") else _class_kd(s, med_kd)
        own_kd = (pw.kills + 1) / (pw.deaths + 1)
        war_idx = min(2.5, own_kd / ckd / difficulty)
        fights = pw.kills + pw.deaths
        conf = min(1.0, fights / 15)                     # few fights -> pulled toward average
        war_idx = 1 + conf * (war_idx - 1)
        cls = f"{cs.cls} ({cs.spec})" if cs else s.p.class_spec if s else "unknown class"
        why = [f"war K/D {pw.kd:.2f} ({pw.kills}/{pw.deaths}) vs {cls} avg {ckd:.2f}"]
        if cs:
            support = cs.is_shai or bool(cm and cm.role == "support")
            frac = min(1.0, max(0.3, _part_s(cs) / full_s)) if full_s else 1.0   # joined late / left early

            def idx(val, key, attr):
                ref = (cm.per_war.get(key) if cm else None) or role_median(attr, support)
                return (min(2.5, val / (ref * frac)), ref) if ref else (1.0, 0)

            d_i, d_ref = idx(cs.damage, "damage", "damage")
            c_i, c_ref = idx(cs.cc, "ccs", "cc")
            h_i, h_ref = idx(cs.support, "allyHeal", "support")
            if support:
                combined = 0.60 * h_i + 0.25 * war_idx + 0.15 * c_i
                parts = [f"support {_short(cs.support)} = {h_i * 100:.0f}% of class avg {_short(h_ref)}",
                         f"CC {cs.cc} = {c_i * 100:.0f}%", f"K/D part {war_idx * 100:.0f}%"]
            else:
                combined = 0.45 * d_i + 0.35 * war_idx + 0.20 * c_i
                parts = [f"damage {_short(cs.damage)} = {d_i * 100:.0f}% of class avg {_short(d_ref)}",
                         f"CC {cs.cc} = {c_i * 100:.0f}% of {c_ref:.0f}", f"K/D part {war_idx * 100:.0f}%"]
                # heals/buffs above their class average count too (Guardian, Wizard, Witch... playing support)
                with_heal = 0.35 * d_i + 0.30 * war_idx + 0.15 * c_i + 0.20 * h_i
                if h_ref and with_heal > combined:
                    combined = with_heal
                    parts.append(f"support {_short(cs.support)} = {h_i * 100:.0f}% of class avg counted (20 %)")
            if frac < 0.95:
                parts.append(f"in the war {frac * 100:.0f}% of the time (expected scaled)")
            why = [f"this war (Ikusa stats): " + ", ".join(parts)] + why[:1]
            war_idx = combined
            if s and s.p.wars > 0:
                stats_idx = min(2.0, s.perf / 0.5)
                score = 0.85 * war_idx + 0.15 * stats_idx
                why.append(f"GuildYapper stats {s.perf * 100:.0f}/100 (15 %)")
            else:
                score = war_idx
        elif s and s.p.wars > 0:
            stats_idx = min(2.0, s.perf / 0.5)
            score = W_WAR * war_idx + W_STATS * stats_idx
            why.append(f"GuildYapper stats {s.perf * 100:.0f}/100 vs class (50 = class avg)")
        else:
            score = war_idx
            why.append("no GuildYapper stats, war only")
        if conf < 1:
            why.append(f"{fights} fights, low confidence")
        verdict = ABOVE if score >= 1.2 else BELOW if score <= 0.8 else AVERAGE
        verdicts.append(PlayerVerdict(pw, s, score, verdict, "; ".join(why), war_idx))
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
    recruit = recommend_classes(fake, tst, meta) if meta.ok and recruit else []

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


# --------------------------------------------------------------------------- war result
@dataclass
class WarResult:
    outcome: str                # "won" | "lost" | "" (log has no fort results: older Ikusa / no data)
    text: str
    held: int = 0               # times our players took a fort temporarily


def war_result(war: War, home: str = "") -> WarResult:
    """From Ikusa's fort results (newer versions log who won each fort and who took temp forts)."""
    names = {n.casefold() for n in (war.alliance, home) if n}
    region = war.region.casefold()
    ours = {p.casefold() for p in war.players}
    held = sum(1 for c in war.captures if c.get("packet_kind") == "conquest_node"
               and (c.get("family_name") or "").casefold() in ours
               and (not region or (c.get("region_id") or "").casefold() == region))
    done = [c for c in war.captures if c.get("packet_kind") == "nodewar_concluded"
            and (not region or (c.get("region_id") or "").casefold() == region)]
    won = [c for c in done if (c.get("alliance") or "").casefold() in names]
    if won:
        return WarResult("won", "Won " + ", ".join(c.get("fort_name", "?") for c in won), held)
    if done or held:
        extra = f" (took a fort {held}× during the war)" if held else ""
        return WarResult("lost", "Lost" + extra, held)
    return WarResult("", "", 0)


# --------------------------------------------------------------------------- ball wipes
@dataclass
class Wipe:
    start: int
    end: int
    deaths: list[Event]          # in order; may start with a lead-in death a few seconds before the ball
    kills: int                   # kills we got in the same window (the trade)
    lead: Event | None           # someone who died alone just before the rest
    lead_gap: int                # seconds between the first death and the rest of the wipe
    killers: list[tuple[str, str, int]]   # (enemy family, guild, our deaths)
    guilds: list[tuple[str, int]]
    where: str
    bsr: list[tuple[str, str]]   # (family, status at the wipe)

    @property
    def clock(self) -> str:
        return self.deaths[0].clock

    @property
    def size(self) -> int:
        return len(self.deaths)


_NODES = None


def _places(region: str):
    """Fort sites of the war's territory (preferred names) + every node, from the Fort timers data."""
    global _NODES
    if _NODES is None:
        data = Path(__file__).with_name("forttimer") / "data"
        try:
            nodes = {n["name"]: (n["x"], n["z"]) for n in
                     json.loads((data / "nodes.json").read_text(encoding="utf-8"))["nodes"]}
            forts = json.loads((data / "forts.json").read_text(encoding="utf-8"))["territories"]
        except (OSError, ValueError, KeyError):
            nodes, forts = {}, {}
        _NODES = (nodes, forts)
    nodes, forts = _NODES
    sites = {s: nodes[s] for t, ss in forts.items() if t.casefold() == region.casefold() for s in ss if s in nodes}
    return sites, nodes


def place_name(war: War, evs: list[Event]) -> str:
    pts = [e.pos for e in evs if e.pos]
    if not pts:
        return ""
    x = statistics.median(p[0] for p in pts)
    z = statistics.median(p[1] for p in pts)
    sites, nodes = _places(war.region)

    def near(d):
        return min(d.items(), key=lambda kv: (kv[1][0] - x) ** 2 + (kv[1][1] - z) ** 2) if d else None

    s = near(sites)
    if s and ((s[1][0] - x) ** 2 + (s[1][1] - z) ** 2) ** 0.5 < 30000:
        return s[0]
    n = near(nodes)
    return f"near {n[0]}" if n else ""


def war_bsr(war: War, scored: list[Scored], n: int = 2) -> list[str]:
    """The rage targets that played this war: rage classes by priority, best player first."""
    table = load_bsr()
    by_name = {s.p.name.casefold(): s for s in scored}
    cands = []
    for fam in war.players:
        s = by_name.get(fam.casefold())
        if s:
            pri = bsr_priority(s.p, table)
            if pri > 0:
                cands.append((pri * (0.5 + 0.5 * s.player_score), fam))
    cands.sort(reverse=True)
    return [f for _, f in cands[:max(0, n)]]


RESPAWN_S = 30          # longest Node War revival cooldown


def find_wipes(war: War, scored: list[Scored] | None = None, min_deaths: int = 5, window: int = 10,
               bsr_n: int = 2) -> list[Wipe]:
    """Moments when many of our players died within a few seconds (ball wipes).

    A wipe = at least `min_deaths` of our deaths with no gap longer than 4 s and spanning at most `window`
    seconds. A lone death up to 10 s before it is kept as the lead-in (often the overextend that started it).
    """
    deaths = [e for e in war.events if not e.kill]
    clusters, cur = [], []
    for e in deaths:
        if cur and (e.t - cur[-1].t > 4 or e.t - cur[0].t > window):
            clusters.append(cur)
            cur = []
        cur.append(e)
    if cur:
        clusters.append(cur)
    bsr = war_bsr(war, scored or [], bsr_n)
    out, used = [], set()
    for c in clusters:
        if len({e.family for e in c}) < min_deaths:
            continue
        start, end = c[0].t, c[-1].t
        before = [e for e in deaths if start - 10 <= e.t < start and id(e) not in used]
        lead, gap = None, 0
        if before:
            lead = before[-1]
            gap = start - lead.t
            c = [lead] + c
        elif len(c) > 1 and c[1].t - c[0].t >= 2:
            lead, gap = c[0], c[1].t - c[0].t
        used.update(id(e) for e in c)
        k = Counter((e.enemy, e.guild) for e in c)
        g = Counter(e.guild for e in c)
        kills = sum(1 for e in war.events if e.kill and c[0].t - 2 <= e.t <= end + 2)
        status = []
        for fam in bsr:
            died = next((i for i, e in enumerate(c) if e.family == fam), None)
            if died is not None:
                status.append((fam, f"died in it (#{died + 1}, {c[died].t - c[0].t:+d} s)"))
                continue
            dead_before = [e for e in deaths if e.family == fam and c[0].t - RESPAWN_S <= e.t < c[0].t]
            if dead_before:
                status.append((fam, f"already dead (died {c[0].t - dead_before[-1].t} s before)"))
            else:
                status.append((fam, "alive"))
        out.append(Wipe(start, end, c, kills, lead, gap,
                        [(e, gu, n) for (e, gu), n in k.most_common(5)], g.most_common(3),
                        place_name(war, c), status))
    return out


# --------------------------------------------------------------------------- history across wars
def archive_dir() -> Path:
    d = config_dir() / "wars"
    d.mkdir(parents=True, exist_ok=True)
    return d


def archive(war: War) -> Path | None:
    """Keep a copy of every log that was opened (deduplicated by content) for the History view."""
    try:
        raw = war.path.read_bytes()
    except OSError:
        return None
    h = hashlib.sha1(raw).hexdigest()[:10]
    d = archive_dir()
    if war.path.parent.resolve() == d.resolve():
        return war.path
    old = next(d.glob(f"*_{h}.ikusa.json"), None)
    dst = d / f"{war.day:%Y-%m-%d}_{(war.start or '0').replace(':', '')}_{h}.ikusa.json"
    if not old:
        shutil.copyfile(war.path, dst)
    else:
        dst = old
    if war.stats_path:                       # keep the result CSV with it (stats for the history later)
        csv_dst = dst.with_name(dst.name.replace(".ikusa.json", ".result.csv"))
        if not csv_dst.exists():
            shutil.copyfile(war.stats_path, csv_dst)
    return dst


def archived(limit: int | None = None) -> list[War]:
    wars = []
    for p in archive_dir().glob("*.ikusa.json"):
        try:
            wars.append(load(p))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    wars.sort(key=lambda w: (w.day, w.start))
    return wars[-limit:] if limit else wars


@dataclass
class Trend:
    family: str
    s: Scored | None
    points: list                 # per war (oldest first): war index or None when absent
    days: list
    kd: list                     # per war K/D or None
    avg: float                   # mean war index over attended wars
    slope: float                 # change in war index per war (least squares)
    label: str                   # Improving / Dropping off / Steady / New
    strong: tuple[int, int]      # kills, deaths vs guilds that beat us that war
    weak: tuple[int, int]        # kills, deaths vs guilds we beat
    note: str

    @property
    def attended(self) -> int:
        return sum(p is not None for p in self.points)


def _slope(ys: list[float]) -> float:
    if len(ys) < 2:
        return 0.0
    xs = list(range(len(ys)))
    mx, my = statistics.mean(xs), statistics.mean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0


def _kd(k, d) -> float:
    return k / d if d else float(k)


def trends(wars: list[War], scored: list[Scored], meta: MetaModel, st: Settings) -> list[Trend]:
    """Per player over the given wars: class-adjusted war index each war, its trend, and how they do
    against guilds that beat us (strong) vs guilds we beat (weak) in that war."""
    rows: dict[str, dict] = {}
    for i, w in enumerate(wars):
        a = analyse(w, scored, meta, st, recruit=False)
        strong = {g for g, (k, d) in w.guilds.items() if d >= max(5, 0.05 * w.deaths) and d > k}
        weak = {g for g, (k, d) in w.guilds.items() if k >= max(5, 0.05 * w.kills) and k >= 1.5 * d}
        for v in a.players:
            key = v.pw.family.casefold()
            r = rows.setdefault(key, {"family": v.pw.family, "s": v.s, "pts": [None] * len(wars),
                                      "kd": [None] * len(wars), "st": [0, 0], "wk": [0, 0]})
            r["s"] = r["s"] or v.s
            r["pts"][i] = v.war_idx
            r["kd"][i] = v.pw.kd
            for g in strong:
                r["st"][0] += v.pw.kills_vs.get(g, 0)
                r["st"][1] += v.pw.killed_by.get(g, 0)
            for g in weak:
                r["wk"][0] += v.pw.kills_vs.get(g, 0)
                r["wk"][1] += v.pw.killed_by.get(g, 0)
    out = []
    n = len(wars)
    for r in rows.values():
        ys = [p for p in r["pts"] if p is not None]
        sl = _slope(ys)
        if len(ys) < 3:
            label = "New" if len(ys) < 2 else ("Improving" if sl > 0.15 else "Dropping off" if sl < -0.15
                                               else "Steady")
        else:
            label = "Improving" if sl > 0.05 else "Dropping off" if sl < -0.05 else "Steady"
        notes = []
        sk, sd = r["st"]
        wk, wd = r["wk"]
        if sk + sd >= 8 and wk + wd >= 8 and _kd(wk, wd) >= 1.5 * max(0.1, _kd(sk, sd)) and _kd(sk, sd) < 0.8:
            notes.append("does well only against weaker guilds")
        elif sk + sd >= 8 and _kd(sk, sd) >= 1.0:
            notes.append("holds up against strong guilds")
        missed = n - len(ys)
        if n >= 4 and missed >= n / 2:
            notes.append(f"missed {missed} of {n} wars")
        last = [p for p in r["pts"][-2:] if p is not None]
        if n >= 4 and len(ys) >= 3 and r["pts"][-1] is None and r["pts"][-2] is None:
            notes.append("absent the last 2 wars")
        elif last and len(ys) >= 3 and statistics.mean(last) < statistics.mean(ys) - 0.25:
            notes.append("last wars well below their own average")
        out.append(Trend(r["family"], r["s"], r["pts"], [w.day for w in wars], r["kd"],
                         statistics.mean(ys) if ys else 0.0, sl, label, (sk, sd), (wk, wd), "; ".join(notes)))
    out.sort(key=lambda t: (-t.attended, -t.avg))
    return out


SPARK = "▁▂▃▄▅▆▇█"


def sparkline(points: list) -> str:
    """War index per war as blocks (1.0 = class average sits in the middle); · = absent."""
    out = []
    for p in points:
        if p is None:
            out.append("·")
        else:
            out.append(SPARK[max(0, min(7, int(round(p / 2.0 * 7))))])
    return "".join(out)


# --------------------------------------------------------------------------- dates / Discord timestamps
NW_START_HOUR = 20       # Node War starts 20:00 (EU) in the user's own timezone, every war day
_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def en_date(d: date) -> str:
    """'Wed 09 Dec', English whatever the system language is."""
    return f"{_DAYS[d.weekday()]} {d.day:02d} {_MONTHS[d.month - 1]}"


def war_start_epoch(day: date, hour: int = NW_START_HOUR) -> int:
    """Unix time of the war start: `hour`:00 on `day` in this computer's timezone."""
    return int(datetime.combine(day, dtime(hour)).astimezone().timestamp())


def event_epoch(war: War, t: int) -> int | None:
    """Unix time of a kill-feed second. The Ikusa clock can be in another timezone than ours, so it is
    anchored on the war start: the hour the log starts in = 20:00 here."""
    if not war.events:
        return None
    log_start = war.events[0].t // 3600 * 3600
    return war_start_epoch(war.day) + (t - log_start)


def discord_time(epoch: int | None, style: str = "T", fallback: str = "") -> str:
    """<t:…:T> renders in each reader's own timezone and language in Discord."""
    return f"<t:{epoch}:{style}>" if epoch is not None else (f"`{fallback}`" if fallback else "")


# --------------------------------------------------------------------------- post-war report
W_TOP = {"kd": 0.4, "dmg": 0.4, "cc": 0.2}
SHAI_BAR_K = 50          # default: Shai support per minute alive (thousands) that counts as exceptional


def _is_shai(v: PlayerVerdict, war: War) -> bool:
    st = war.stats.get(v.pw.family.casefold())
    if st:
        return st.is_shai
    return bool(v.s and v.s.p.cls.strip().casefold() == "shai")


def shai_rate(st: CsvStats) -> float:
    """Support (heals/buffs given) per minute alive."""
    return st.support / max(60, st.alive_s) * 60


def top_performers(a: Analysis, n: int = 3, shai_bar_k: float | None = None) -> list[PlayerVerdict]:
    """This war's best, class ignored. With Ikusa's result CSV: K/D 40 % + damage 40 % + CC 20 %, each
    ranked among this war's fighters. Without it: highest K/D. Players with fewer than 10 kills+deaths
    are skipped. Shai are not ranked by combat; with `shai_bar_k` set, a Shai gets a top spot only for an
    exceptional war: support >= shai_bar_k thousand per minute alive and no more deaths than the
    guild's median."""
    war = a.war
    fighters = [v for v in a.players if not _is_shai(v, war)]
    pool = [v for v in fighters if v.pw.kills + v.pw.deaths >= 10] or fighters
    if not pool:
        return []
    if war.stats:
        def stat(v, k):
            st = war.stats.get(v.pw.family.casefold())
            if k == "kd":
                return v.pw.kills / max(1, v.pw.deaths)
            return (st.damage if k == "dmg" else st.cc) if st else None

        vals = {k: {id(v): stat(v, k) for v in pool} for k in W_TOP}

        def pct(k, v):
            x = vals[k][id(v)]
            xs = [y for y in vals[k].values() if y is not None]
            return 0.0 if x is None or len(xs) < 2 else sum(y < x for y in xs) / (len(xs) - 1)

        ranked = sorted(pool, key=lambda v: (-sum(w * pct(k, v) for k, w in W_TOP.items()), -v.pw.kills))
    else:
        ranked = sorted(pool, key=lambda v: (-v.pw.kills / max(1, v.pw.deaths), -v.pw.kills))
    top = ranked[:n]
    if shai_bar_k and war.stats:
        med = statistics.median(v.pw.deaths for v in a.players) if a.players else 0
        best = None
        for v in a.players:
            st = war.stats.get(v.pw.family.casefold())
            if st and st.is_shai and shai_rate(st) >= shai_bar_k * 1000 and v.pw.deaths <= med:
                if best is None or shai_rate(st) > best[0]:
                    best = (shai_rate(st), v)
        if best:
            top = ranked[:n - 1] + [best[1]]    # an exceptional Shai takes the last top spot
    return top


def _short(x: float) -> str:
    return f"{x / 1e6:.2f}M" if x >= 1e6 else f"{x / 1e3:.0f}k" if x >= 1e3 else f"{x:.0f}"


def _kd_txt(k: int, d: int) -> str:
    return f"{k / max(1, d):.2f}"


def report_text(a: Analysis, result: str = "", next_war: str = "", wipes: list[Wipe] | None = None,
                guild: str = "", shai_bar_k: float | None = None) -> str:
    """Discord summary (markdown + :shortcodes:): result, K/D, top 3, K/D per enemy guild, wipes, next war.
    Times go in `code` so Discord doesn't turn "21:14:20" into an emoji."""
    w = a.war
    title = f"**{guild or w.alliance or 'Node war'}** · *Node War report* · {en_date(w.day)}"
    if w.region:
        title += f" · **{w.region.replace('_', ' ').title()}**"
    lines = [title, ""]
    if result:
        low = result.lower()
        icon = ":trophy:" if low.startswith("won") else ":shield:" if low.startswith("lib") else "⚔"
        m = re.match(r"(.*?)\s*\((.*)\)\s*$", result)
        main, extra = (m.group(1), m.group(2)) if m else (result, "")
        lines.append(f"{icon} Result: **{main}**" + (f" (*{extra}*)" if extra else ""))
    lines.append(f":bar_chart: Guild K/D:  **{w.kills} / {w.deaths} ({_kd_txt(w.kills, w.deaths)})"
                 + (f" · {len(w.players)} players" if w.players else "") + "**")
    top = top_performers(a, shai_bar_k=shai_bar_k)
    if top:
        lines += ["", ":star: Top performers:", ""]
        for i, v in enumerate(top, 1):
            line = f"{i}. **{v.pw.family}** · *{v.pw.kills}/{v.pw.deaths}* (K/D **{_kd_txt(v.pw.kills, v.pw.deaths)}**)"
            st = w.stats.get(v.pw.family.casefold())
            if st and st.is_shai:
                line = (f"{i}. **{v.pw.family}** (Shai) · *{v.pw.kills}/{v.pw.deaths}* · "
                        f"`{_short(st.support)} support` · `{_short(shai_rate(st))}/min`")
            elif st:
                line += f" · `{_short(st.damage)} dmg` · `{st.cc} CC`"
            lines.append(line)
    if w.guilds:
        lines.append("")
        g, (k, d) = max(w.guilds.items(), key=lambda kv: (kv[1][1] - kv[1][0], kv[1][1]))
        lines.append(f":skull: **Hurt us most**: **{g}** · __{d}__ of our deaths (we killed {k} of theirs)")
        lines.append(":crossed_swords: **K/D per guild**:")
        for g, (k, d) in sorted(w.guilds.items(), key=lambda kv: -(kv[1][0] + kv[1][1])):
            mark = ":green_circle:" if k >= d else ":red_circle:"
            lines.append(f"{mark} **{g}** · *{k}/{d}* (K/D **{_kd_txt(k, d)}**)")
        lines.append("")
    if wipes:
        worst = max(wipes, key=lambda x: x.size)
        at = discord_time(event_epoch(w, worst.deaths[0].t), "T", worst.clock)
        lines.append(f":cyclone: **Ball wipes**: *{len(wipes)}* · worst at {at}, {worst.size} down in "
                     f"{max(1, worst.end - worst.deaths[0].t)} s" + (f" (*{worst.where}*)" if worst.where else ""))
    if next_war:
        lines.append(f":date: ***{next_war}***")
    return "\n".join(lines).rstrip()
