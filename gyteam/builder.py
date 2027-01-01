"""Scoring and team selection."""
from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from .guildyapper import MetaModel, SpecMeta, load_roles, norm_class
from .paths import config_dir
from .roster import Player
from .signups import CANT, SIGNED

AUTO, AWAY, FORCE, MUST = "Auto", "Away", "Force available", "Must play"
OVERRIDES = [AUTO, AWAY, FORCE, MUST]


ROLE_ORDER = ["support", "frontline", "caster", "ranged", "diver"]
# share of the team per role (support is replaced by the "1 Shai per N" rule when that is on).
DEFAULT_COMPOSITION = {"support": 0.10, "frontline": 0.28, "caster": 0.20, "ranged": 0.12, "diver": 0.30}


# "rat" divers for the Flex party; override with a "_flex" list in the config-dir roles.json
DEFAULT_FLEX = ["Kunoichi", "Ninja", "Hashashin", "Scholar", "Maegu", "Lahn", "Corsair", "Sorceress"]


def load_flex_classes() -> set[str]:
    src = config_dir() / "roles.json"
    try:
        flex = json.loads(src.read_text(encoding="utf-8")).get("_flex") or DEFAULT_FLEX
    except (OSError, ValueError, AttributeError):
        flex = DEFAULT_FLEX
    return {norm_class(c) for c in flex}


# Black Spirit's Rage (BSR) targets: the team feeds its rage to these so their 200% BSR engage hits.
# (class, spec or "" for any spec, priority 0..1). Override with a "_bsr" list in the config roles.json:
#   "_bsr": [["Berserker", "Succession", 1.0], ["Valkyrie", "Awakening", 0.95]]
DEFAULT_BSR = [
    ("Berserker", "Succession", 1.00),   # the classic rage funnel: grab/engage + huge BSR
    ("Valkyrie", "Awakening", 0.95),     # Blitz Stab BSR ball engage
    ("Corsair", "Succession", 0.90),     # pre-engage, wants rage fed
    ("Seraph", "", 0.85),                # funnel class built around BSR
    ("Berserker", "Awakening", 0.80),
    ("Drakania", "Awakening", 0.70),
    ("Guardian", "Awakening", 0.65),
    ("Sorceress", "Succession", 0.60),
]


def load_bsr() -> list[tuple[str, str, float]]:
    src = config_dir() / "roles.json"
    try:
        raw = json.loads(src.read_text(encoding="utf-8")).get("_bsr") or DEFAULT_BSR
        return [(norm_class(c), (s or "").lower(), float(w)) for c, s, w in raw]
    except (OSError, ValueError, AttributeError, TypeError):
        return [(norm_class(c), s.lower(), w) for c, s, w in DEFAULT_BSR]


def bsr_priority(p: Player, table: list | None = None) -> float:
    cls, spec = norm_class(p.cls), (p.spec or "").lower()
    best = 0.0
    for c, s, w in table if table is not None else load_bsr():
        if c == cls and (not s or s == spec):
            best = max(best, w)
    return best


# Never used to fill Defense (the platoon needs them): Valkyrie (both specs) and every rage (BSR) class above.
# Override with "_defense_never" in the config roles.json; it replaces this list and the BSR classes, e.g.
#   "_defense_never": [["Valkyrie", ""], ["Berserker", ""], ["Guardian", "Awakening"]]
DEFAULT_DEFENSE_NEVER = [("Valkyrie", "")]


def load_defense_never() -> list[tuple[str, str]]:
    try:
        raw = json.loads((config_dir() / "roles.json").read_text(encoding="utf-8")).get("_defense_never")
    except (OSError, ValueError, AttributeError):
        raw = None
    if raw is None:
        return [(norm_class(c), s.lower()) for c, s in DEFAULT_DEFENSE_NEVER] + [(c, s) for c, s, _ in load_bsr()]
    try:
        return [(norm_class(c), (sp or "").lower()) for c, sp in raw]
    except (TypeError, ValueError):
        return [(norm_class(c), s.lower()) for c, s in DEFAULT_DEFENSE_NEVER]


# Classes that stay on the bench unless an officer picks them (Must play, or placed in Defense).
# Override with "_bench" in the config roles.json, e.g. "_bench": [["Dark Knight", "Awakening"], ["Agent", ""]];
# an empty list turns the rule off.
DEFAULT_BENCH_CLASSES = [("DarkKnight", "Awakening"), ("Agent", "")]


def load_bench_classes() -> list[tuple[str, str]]:
    try:
        raw = json.loads((config_dir() / "roles.json").read_text(encoding="utf-8")).get("_bench")
    except (OSError, ValueError, AttributeError):
        raw = None
    try:
        return [(norm_class(c), (sp or "").lower()) for c, sp in (DEFAULT_BENCH_CLASSES if raw is None else raw)]
    except (TypeError, ValueError):
        return [(norm_class(c), sp.lower()) for c, sp in DEFAULT_BENCH_CLASSES]


def key_class(p, never: list[tuple[str, str]]) -> bool:
    cls, spec = norm_class(p.cls), (p.spec or "").lower()
    return any(c == cls and (not sp or sp == spec) for c, sp in never)


def load_composition() -> dict[str, float]:
    """Role shares; override with a "_composition" block in the config-dir roles.json."""
    comp = dict(DEFAULT_COMPOSITION)
    src = config_dir() / "roles.json"
    try:
        comp.update({k: float(v) for k, v in
                     json.loads(src.read_text(encoding="utf-8")).get("_composition", {}).items()})
    except (OSError, ValueError, AttributeError):
        pass
    return comp


def role_targets(st: "Settings") -> dict[str, int]:
    """Slots per role for a team of st.size (largest-remainder rounding)."""
    comp = load_composition()
    targets: dict[str, int] = {}
    size = st.size
    if st.shai_per > 0:
        targets["support"] = math.ceil(size / st.shai_per)
        comp.pop("support", None)
        size -= targets["support"]
    tot = sum(comp.values()) or 1
    raw = {r: size * v / tot for r, v in comp.items()}
    base = {r: int(v) for r, v in raw.items()}
    for r in sorted(raw, key=lambda r: raw[r] - base[r], reverse=True)[:size - sum(base.values())]:
        base[r] += 1
    targets.update(base)
    return targets


@dataclass
class Settings:
    tier: int = 1
    size: int = 30
    war_date: date = field(default_factory=date.today)
    meta_weight: float = 0.4        # 0 = only player stats, 1 = only class meta (60/40: performance first)
    shai_per: int = 10              # one Shai per N players (0 = no rule)
    max_same_class: int = 4
    flex_size: int = 5              # Flex party size (best "rat" divers)
    def_size: int = 5               # Defense party size: picked defenders + weakest fillers
    bsr_size: int = 2               # how many BSR (rage feed) targets to name
    parties: dict = field(default_factory=dict)     # family name -> party from the signup post
    overrides: dict = field(default_factory=dict)   # family name -> override
    signups: dict = field(default_factory=dict)     # family name -> signups.STATUSES; non-empty =
                                                    # only signed-up players are considered
    comp_weight: float = 0.6        # 0 = ignore role balance, 1 = strict role targets
    locked: list | None = None      # team locked in for this war date (family names): used as is
    defense: dict = field(default_factory=dict)     # family name -> "in" / "out": Defense set by hand


@dataclass
class Scored:
    p: Player
    meta: SpecMeta | None
    role: str
    perf: float
    rel: float                         # attendance, shown only (not scored)
    gear: float
    player_score: float
    value: float
    unavailable: str | None = None     # automatic reason (tags/day)
    override: str = AUTO
    signup: str | None = None          # signups.STATUSES or None (not in the signup list)
    party: str = "Main"                # signup-post party, else the roster CSV party
    locked: bool = False               # Defense party: always kept in the team
    rule_bench: bool = False           # class on the bench list (load_bench_classes): only picked by hand

    @property
    def pickable(self) -> bool:
        """May the builder put this player in by itself (the bench-class rule gives way to officers' picks)."""
        return not self.rule_bench or self.override == MUST or self.locked

    @property
    def available(self) -> bool:
        if self.override == AWAY:
            return False
        if self.override in (FORCE, MUST):
            return True
        return self.unavailable is None


@dataclass
class Sub:
    s: Scored
    score: float
    reason: str


@dataclass
class Result:
    scored: list[Scored]
    baseline: list[Scored]              # best team ignoring manual "Away"
    team: list[Scored]                  # baseline with swaps applied
    bench: list[Scored]                 # available, not in team
    out: list[Scored]                   # unavailable
    swaps: list[tuple[Scored, Scored | None, str]]
    sub_plan: dict[str, list[Sub]]      # starter name -> ranked replacements
    warnings: list[str]
    targets: dict[str, int] = field(default_factory=dict)   # role -> slots wanted


def _clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def score_players(players: list[Player], meta: MetaModel, st: Settings) -> list[Scored]:
    roles = load_roles()

    # class-adjusted ratios, then normalised by the guild median so war length / tier mix cancels out
    stats = ("kd", "dmg", "ccs", "ally_heal")
    base_key = {"kd": "kd", "dmg": "damage", "ccs": "ccs", "ally_heal": "allyHeal"}
    ratios: dict[str, dict[str, float]] = {s: {} for s in stats}
    metas = {}
    for p in players:
        m = meta.lookup(p.cls, p.spec) if meta.ok else None
        metas[p.name] = m
        if p.wars <= 0:
            continue
        for s in stats:
            v = getattr(p, s)
            b = (m.per_war.get(base_key[s]) if m else None)
            if v is None:
                continue
            ratios[s][p.name] = v / b if b else v
    med = {s: (statistics.median(r.values()) or 1) if r else 1 for s, r in ratios.items()}

    bench_classes = load_bench_classes()
    out = []
    for p in players:
        m = metas[p.name]
        role = roles.get(norm_class(p.cls)) or ("support" if m and m.role == "support" else "diver")
        if p.wars > 0:
            f = {s: _clamp(ratios[s].get(p.name, med[s]) / med[s] / 2) if med[s] else 0.5 for s in stats}
            # pure combat stats, damage first (attendance, gearscore, tags and prio are ignored)
            w = ({"kd": .10, "dmg": .25, "ccs": .20, "ally_heal": .45} if role == "support"
                 else {"kd": .15, "dmg": .60, "ccs": .25, "ally_heal": 0.0})
            raw = sum(f[s] * w[s] for s in stats)
            conf = min(1.0, p.wars / 8)          # few wars = stats pulled toward average
            perf = conf * raw + (1 - conf) * 0.45
        else:
            perf = 0.4                           # no war data yet
        rel = p.attendance / 100
        gear = _clamp((p.gearscore - 820) / 80)
        ps = _clamp(perf)
        ms = m.score if m else 0.3
        value = (1 - st.meta_weight) * ps + st.meta_weight * ms
        sc = Scored(p=p, meta=m, role=role, perf=perf, rel=rel, gear=gear, player_score=ps,
                    value=value, unavailable=p.unavailable_reason(st.war_date),
                    override=st.overrides.get(p.name, AUTO), signup=st.signups.get(p.name))
        if sc.signup == SIGNED:   # signing up for this war beats stale "Away"/NW-day tags
            sc.unavailable = None
        elif sc.signup == CANT:
            sc.unavailable = "Can't (signup)"
        elif st.signups:          # signups provided: only signed-up players can play
            sc.unavailable = "Undecided (signup)" if sc.signup else "Not signed up"
        sc.party = st.parties.get(p.name) or p.party or "Main"
        by_hand = st.defense.get(p.name)
        if by_hand == "in":
            sc.party = "Defense"
        elif by_hand == "out" and sc.party.lower().startswith("def"):
            sc.party = "Main"
        sc.locked = sc.party.lower().startswith("def") and sc.available
        sc.rule_bench = key_class(p, bench_classes)
        out.append(sc)
    return out


def _team_score(team: list[Scored], st: Settings, targets: dict[str, int]) -> float:
    """Team value with role balance.

    Each role is filled best-first: players up to the role's target count fully, every extra one
    of the same role is worth progressively less, and every empty target slot costs a penalty.
    So 10 great frontliners + 0 ranged scores below a balanced team of slightly weaker players.
    Duplicate class+spec also has diminishing returns.
    """
    cw = st.comp_weight
    spec_seen: dict[str, int] = {}
    by_role: dict[str, list[Scored]] = {}
    for s in sorted(team, key=lambda s: -s.value):
        by_role.setdefault(s.role, []).append(s)
    total = 0.0
    for role, members in by_role.items():
        tgt = targets.get(role, 0)
        for i, s in enumerate(members):
            k = spec_seen.get(s.p.class_spec, 0)
            spec_seen[s.p.class_spec] = k + 1
            v = s.value * 0.9 ** k
            over = i + 1 - tgt
            if over > 0:
                v *= 1 - cw * (1 - 0.6 ** over)
            total += v
    for role, tgt in targets.items():
        missing = max(0, min(tgt, len(team)) - len(by_role.get(role, [])))
        total -= cw * 0.35 * missing
    return total


def _class_ok(team: list[Scored], s: Scored, st: Settings) -> bool:
    return sum(1 for t in team if t.p.cls == s.p.cls) < st.max_same_class


def _improve(team: list[Scored], left: list[Scored], st: Settings, targets: dict[str, int],
             need_sup: int) -> None:
    """Best single swap starter<->bench, repeated while it raises the team score."""
    for _ in range(60):
        cur = _team_score(team, st, targets)
        best = None
        n_sup = sum(1 for x in team if x.role == "support")
        for i, t in enumerate(team):
            if t.override == MUST or t.locked:
                continue
            rest = team[:i] + team[i + 1:]
            for c in left:
                if not _class_ok(rest, c, st):
                    continue
                if t.role == "support" and c.role != "support" and n_sup <= need_sup:
                    continue
                sc = _team_score(rest + [c], st, targets)
                if sc > cur + 1e-9 and (best is None or sc > best[0]):
                    best = (sc, i, c)
        if not best:
            return
        _, i, c = best
        left.remove(c)
        left.append(team[i])
        team[i] = c


def _select(pool: list[Scored], st: Settings, warnings: list[str],
            targets: dict[str, int]) -> list[Scored]:
    team: list[Scored] = []
    left = sorted(pool, key=lambda s: -s.value)

    def take(s):
        team.append(s)
        left.remove(s)

    for s in [s for s in left if s.override == MUST or s.locked]:   # Defense party is never dropped
        if len(team) < st.size:
            take(s)

    need_sup = 0
    if st.shai_per > 0:
        need_sup = targets.get("support", 0)
        need = need_sup - sum(1 for s in team if s.role == "support")
        sup = [s for s in left if s.role == "support"]
        if need > len(sup):
            have = len(sup) + sum(1 for s in team if s.role == "support")
            warnings.append(f"Only {have} support (Shai) available; composition wants {need_sup}.")
            need_sup = have
        for s in sup[:max(0, need)]:
            take(s)

    # greedy: add whoever raises the balanced team score most (class cap is soft: only broken
    # when nobody else is left)
    while len(team) < st.size and left:
        cur = _team_score(team, st, targets)
        best, best_k = None, None
        for s in left:
            k = (_class_ok(team, s, st), _team_score(team + [s], st, targets) - cur)
            if best_k is None or k > best_k:
                best, best_k = s, k
        take(best)
    _improve(team, left, st, targets, need_sup)
    if len(team) < st.size:
        why = "signed up" if st.signups else "available"
        warnings.append(f"Only {len(team)} players {why} for a {st.size}-man team.")
    counts = {r: sum(1 for s in team if s.role == r) for r in targets}
    short = [f"{r} {counts[r]}/{t}" for r, t in targets.items() if counts[r] < t * 0.6]
    if short:
        warnings.append("Composition short on " + ", ".join(short) + ".")
    return team


def rank_subs(starter: Scored, bench: list[Scored], n: int = 3) -> list[Sub]:
    subs = []
    for b in bench:
        bonus, why = 0.0, []
        if b.p.class_spec == starter.p.class_spec:
            bonus += 0.07
            why.append("same class & spec")
        elif b.p.cls == starter.p.cls:
            bonus += 0.05
            why.append("same class")
        if b.role == starter.role:
            bonus += 0.05
        if starter.role == "support" and b.role != "support":
            bonus -= 0.3
        if b.role == starter.role and not any(w.startswith("same class") for w in why):
            why.append(f"same role ({b.role})")
        if not why:
            why.append("best available")
        if b.signup == SIGNED:
            why.append("signed up")
        subs.append(Sub(b, b.value + bonus, ", ".join(why)))
    subs.sort(key=lambda x: -x.score)
    return subs[:n]


def build(players: list[Player], meta: MetaModel, st: Settings) -> Result:
    warnings: list[str] = []
    if not meta.ok:
        warnings.append("No GuildYapper class data yet: press 'Update GuildYapper data'.")
    scored = score_players(players, meta, st)

    def auto_ok(s):   # availability ignoring the manual "Away" flag
        return s.override in (FORCE, MUST) or s.unavailable is None

    targets = role_targets(st)
    baseline = _select([s for s in scored if auto_ok(s) and s.pickable], st, warnings, targets)
    base_names = {s.p.name for s in baseline}
    avail_bench = sorted([s for s in scored if s.available and s.p.name not in base_names],
                         key=lambda s: -s.value)

    team = [s for s in baseline if s.available]
    swaps = []
    used = set()
    for s in sorted([s for s in baseline if not s.available], key=lambda s: -s.value):
        cands = [b for b in avail_bench if b.p.name not in used and b.pickable]
        ranked = rank_subs(s, cands, len(cands))
        # pick the sub that keeps the whole team best (role balance included), class cap if possible
        best = sorted(ranked, key=lambda x: (_class_ok(team, x.s, st),
                                             _team_score(team + [x.s], st, targets)), reverse=True)
        if best:
            used.add(best[0].s.p.name)
            team.append(best[0].s)
            swaps.append((s, best[0].s, best[0].reason))
        else:
            swaps.append((s, None, "no one left on the bench"))

    if st.locked is not None:               # locked in: exactly that team, whatever changed since
        by_name = {s.p.name: s for s in scored}
        team = [by_name[n] for n in dict.fromkeys(st.locked) if n in by_name]
        baseline, swaps = list(team), []
        gone = [n for n in st.locked if n not in by_name]
        if gone:
            warnings.append("Locked team: " + ", ".join(gone) + " no longer in the roster.")
        in_team = {s.p.name for s in team}
        avail_bench = sorted([s for s in scored if s.available and s.p.name not in in_team], key=lambda s: -s.value)

    team_names = {s.p.name for s in team}
    bench = [s for s in avail_bench if s.p.name not in team_names]
    # backups: signed-up bench first; if that runs short (fewer signups than slots), suggest people who
    # haven't answered yet (undecided first). Never "can't" or manually Away players.
    reserve = [s for s in scored if s.p.name not in team_names and s.override != AWAY and s.pickable
               and s.unavailable in ("Undecided (signup)", "Not signed up")]
    sub_plan = {}
    for s in team:
        subs = rank_subs(s, [b for b in bench if b.pickable])
        if len(subs) < 3 and reserve:
            extra = rank_subs(s, reserve, len(reserve))
            extra.sort(key=lambda x: (x.s.unavailable != "Undecided (signup)", -x.score))
            subs += [Sub(x.s, x.score, x.reason + " · ⚠ " + ("undecided" if x.s.unavailable.startswith("Undecided")
                                                              else "not signed up"))
                     for x in extra[:3 - len(subs)]]
        sub_plan[s.p.name] = subs
    out = sorted([s for s in scored if not s.available and s.p.name not in team_names], key=lambda s: -s.value)
    team.sort(key=lambda s: (["support", "frontline", "caster", "ranged", "diver"].index(s.role)
                             if s.role in ("support", "frontline", "caster", "ranged", "diver") else 9,
                             -s.value))
    return Result(scored, baseline, team, bench, out, swaps, sub_plan, warnings, targets)


@dataclass
class Invite:
    s: Scored
    gain: float          # how much the team score rises if they join
    why: str
    pick: bool           # True = fills one of the open slots, False = alternate


def _greedy_add(team: list[Scored], pool: list[Scored], st: Settings, targets: dict[str, int],
                n: int, open_slots: int, allow_repeat: bool = False) -> list[Invite]:
    """Add the best of `pool` to `team` one at a time (balanced team score, Shai slots first)."""
    team = list(team)
    pool = list(pool)
    out: list[Invite] = []
    for k in range(n):
        if not pool:
            break
        cur = _team_score(team, st, targets)
        need_sup = st.shai_per > 0 and \
            sum(1 for t in team if t.role == "support") < targets.get("support", 0)
        best, best_k = None, None
        for c in pool:
            # the "1 Shai per N" rule is hard: open Shai slots are filled first
            key = (_class_ok(team, c, st), need_sup and c.role == "support",
                   _team_score(team + [c], st, targets) - cur)
            if best_k is None or key > best_k:
                best, best_k = c, key
        have = sum(1 for t in team if t.role == best.role)
        tgt = targets.get(best.role, 0)
        why = [f"fills {best.role} ({have}/{tgt})" if have < tgt else f"extra {best.role}"]
        if best.p.dmg:
            why.append(f"{best.p.dmg:,.0f} dmg/war")
        if not any(t.p.class_spec == best.p.class_spec for t in team):
            why.append("new class/spec")
        out.append(Invite(best, best_k[2], ", ".join(why), k < open_slots))
        team.append(best)
        if not allow_repeat:
            pool.remove(best)
    return out


def recommend_invites(res: Result, st: Settings, extra: int = 5) -> list[Invite]:
    """Who to invite to fill the open slots, from ALL roster members (availability ignored).

    The first `size - len(team)` are the recommended invites; `extra` alternates follow.
    """
    names = {s.p.name for s in res.team}
    open_slots = max(0, st.size - len(res.team))
    return _greedy_add(res.team, [s for s in res.scored if s.p.name not in names and s.pickable], st,
                       res.targets or role_targets(st), open_slots + extra, open_slots)


def recommend_classes(res: Result, st: Settings, meta: MetaModel, extra: int = 5) -> list[Invite]:
    """Best class/spec to add for the current composition, ignoring who exists.

    Every class/spec is a hypothetical average player (player stats 0.5) blended with that spec's
    class-meta score, then added greedily like real invites. A class can be suggested more than
    once (up to the Max/class cap). Each Invite.s.meta is the SpecMeta; Invite.s.p is a stand-in.
    """
    if not meta.ok:
        return []
    roles = load_roles()
    bench_classes = load_bench_classes()
    pool = []
    for m in meta.specs.values():
        if m.role != "support" and not m.per_war.get("damage") and m.tier_idx is None:
            continue
        if key_class(SimpleNamespace(cls=m.class_name, spec=m.spec), bench_classes):      # never recruit for a benched class
            continue
        role = roles.get(norm_class(m.class_name)) or ("support" if m.role == "support" else "diver")
        p = Player(name=f"{m.class_name} ({m.spec.capitalize()})", cls=m.class_name,
                   spec=m.spec.capitalize(), tags=[], note="", availability=[], wars=0,
                   attendance=0.0, kd=m.per_war.get("kd"), kills=0, deaths=0,
                   dmg=m.per_war.get("damage"), dmg_taken=None, ccs=m.per_war.get("ccs"),
                   healing=None, ally_heal=m.per_war.get("allyHeal"), guild="", garmoth="", prio=0,
                   gearscore=0, party="")
        value = (1 - st.meta_weight) * 0.5 + st.meta_weight * m.score
        pool.append(Scored(p=p, meta=m, role=role, perf=0.5, rel=0.0, gear=0.0, player_score=0.5,
                           value=value))
    open_slots = max(1, st.size - len(res.team))
    targets = res.targets or role_targets(st)
    picks = _greedy_add(res.team, pool, st, targets, open_slots, open_slots, allow_repeat=True)
    # alternates: other classes ranked by what they'd add to the current team on their own
    chosen = {r.s.p.name for r in picks}
    alts = [a for a in (_greedy_add(res.team, [c], st, targets, 1, 0)[0]
                        for c in pool if c.p.name not in chosen)]
    alts.sort(key=lambda a: -a.gain)
    return picks + alts[:extra]


def usefulness(s: Scored) -> float:
    """How much a player adds to the attacking platoon: own stats + how good the class is (0..1)."""
    return 0.5 * s.player_score + 0.5 * (s.meta.score if s.meta else 0.5)


@dataclass
class PartyPlan:
    main: list[Scored]
    flex: list[Scored]
    defense: list[Scored]
    why: dict[str, str]                 # name -> reason shown in the GUI
    def_filled: set[str]                # Defense members added automatically (not picked)
    flex_short: int = 0                 # Flex slots with no rat-class player left

    def as_dict(self) -> dict[str, list[Scored]]:
        return {"Main": self.main, "Flex": self.flex, "Defense": self.defense}


def party_plan(res: Result, st: Settings) -> PartyPlan:
    """Main / Flex / Defense for the picked team.

    Defense: everyone placed in Defense (signup post party, else the roster CSV Party column) is
    always in it, and so is anyone put in by hand (st.defense "in"; "out" keeps a player out of it
    altogether). If that is fewer than `st.def_size`, the rest is filled from the team with the
    weakest classes (class meta score; own stats only break ties). Shai/support and the key classes
    (Valkyrie, rage/BSR classes: load_defense_never) are never fillers, unless nobody else is left.
    Flex: the best `st.flex_size` rat divers (Kunoichi, Hashashin, Scholar…) from who is left, by
    value. Everyone else is Main.
    """
    why: dict[str, str] = {}
    hand = st.defense
    defense = [s for s in res.team if hand.get(s.p.name) == "in" or
               (s.party.lower().startswith("def") and hand.get(s.p.name) != "out")]
    for s in defense:
        why[s.p.name] = "put in Defense by hand" if hand.get(s.p.name) == "in" else "picked for Defense"
    need = max(0, st.def_size - len(defense))
    never = load_defense_never()
    cands = [s for s in res.team if s not in defense and s.role != "support" and hand.get(s.p.name) != "out"]

    def weakest(s):                          # the class decides; own stats only break ties
        return (s.meta.score if s.meta else 0.5, s.player_score)

    free = sorted([s for s in cands if not key_class(s.p, never)], key=weakest)
    keys = sorted([s for s in cands if key_class(s.p, never)], key=weakest)
    fill = (free + keys)[:need]
    for s in fill:
        tier = s.meta.tier_label if s.meta else "?"
        why[s.p.name] = (f"last resort: no weaker class left (class [{tier}])" if s in keys else
                         f"filler: weak class [{tier}] (stats {s.player_score * 100:.0f})")
    defense += fill

    rest = [s for s in res.team if s not in defense]
    flex_cls = load_flex_classes()
    flex = sorted([s for s in rest if norm_class(s.p.cls) in flex_cls], key=lambda s: -s.value)
    flex = flex[:max(0, st.flex_size)]
    for s in flex:
        why[s.p.name] = f"rat class · value {s.value * 100:.0f}"
    main = [s for s in rest if s not in flex]
    return PartyPlan(main, flex, defense, why, {s.p.name for s in fill},
                     max(0, st.flex_size - len(flex)))


def bsr_targets(res: Result, st: Settings, plan: PartyPlan | None = None) -> list[tuple[Scored, str]]:
    """Who the team feeds Black Spirit's Rage to: attackers (not Defense) on rage classes, best first.

    Rank = class priority (DEFAULT_BSR / "_bsr") x (0.5 + 0.5 x own combat stats), so a strong Succession
    Berserker beats a weak one, and a weak Berserker still beats a class that isn't a rage target.
    """
    if st.bsr_size <= 0:
        return []
    plan = plan or party_plan(res, st)
    table = load_bsr()
    cands = []
    for s in plan.main + plan.flex:
        pri = bsr_priority(s.p, table)
        if pri > 0:
            cands.append((pri * (0.5 + 0.5 * s.player_score), pri, s))
    cands.sort(key=lambda t: -t[0])
    return [(s, f"rage class {pri * 100:.0f} · stats {s.player_score * 100:.0f}")
            for _, pri, s in cands[:st.bsr_size]]


def split_parties(res: Result, st: Settings) -> dict[str, list[Scored]]:
    return party_plan(res, st).as_dict()


def discord_text(res: Result, st: Settings, guild: str = "") -> str:
    plan = party_plan(res, st)
    parties = plan.as_dict()
    lines = [f"**Node War T{st.tier} — {st.war_date:%a %d %b %Y}** ({len(res.team)}/{st.size})"]
    order = {r: i for i, r in enumerate(ROLE_ORDER)}

    lines.append(f"\n__**Main platoon ({len(parties['Main'])})**__")
    by_role: dict[str, list[Scored]] = {}
    for s in sorted(parties["Main"], key=lambda s: (order.get(s.role, 9), -s.value)):
        by_role.setdefault(s.role, []).append(s)
    for role, members in by_role.items():
        lines.append(f"**{role.capitalize()} ({len(members)}):** "
                     + ", ".join(f"{s.p.name} ({s.p.cls})" for s in members))

    for name in ("Flex", "Defense"):
        members = parties[name]
        lines.append(f"\n__**{name} ({len(members)})**__")
        if not members:
            lines.append("—")
        for s in members:
            lines.append(f"• {s.p.name} — {s.p.class_spec}"
                         + (" *(filler)*" if s.p.name in plan.def_filled else ""))

    bsr = bsr_targets(res, st, plan)
    if bsr:
        lines.append("\n__**🔥 BSR targets (feed your rage to)**__")
        for i, (s, _) in enumerate(bsr, 1):
            lines.append(f"{i}. {s.p.name} — {s.p.class_spec}")

    if res.swaps:
        lines.append("\n__**Swaps**__")
        for o, n, why in res.swaps:
            lines.append(f"• {o.p.name} ➜ {n.p.name if n else '—'} ({why})")

    missing = st.size - len(res.team)
    if missing > 0:
        invites = [i for i in recommend_invites(res, st) if i.pick]
        lines.append(f"\n__**To invite ({missing} open)**__")
        for i in invites:
            lines.append(f"• {i.s.p.name} — {i.s.p.class_spec} · {i.why.split(', ')[0]}")
    if res.bench:
        lines.append("\n__**Bench**__: " + ", ".join(s.p.name for s in res.bench[:10]))
    return "\n".join(lines)
