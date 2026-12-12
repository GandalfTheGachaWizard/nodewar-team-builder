"""GuildYapper public API client, on-disk cache and class-meta scoring.

Endpoints are the ones guildyapper.com's own front end calls:
  /public/class-performance/<REGION>/overview?range=30d&caps=1   (Tier 1 capped wars)
  /public/class-performance/<REGION>/overview?range=30d&caps=2   (Tier 2 capped wars)
  /public/class-tierlist?tierlist=Capped&region=<REGION>
  /public/class-tierlist/tiers?tierlist=Capped&region=<REGION>
"""
from __future__ import annotations

import json
import math
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .paths import cache_dir, config_dir, icon_dir

API = "https://prodapi.guildyapper.com/public"
SITE = "https://guildyapper.com"
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
REGIONS = ["EU", "NA", "GLOBAL"]
RANGES = ["14d", "30d", "90d", "180d", "all"]
TIERS = (1, 2)
MAX_AGE_S = 12 * 3600

# class-tierlist "tier" index -> score (0 = S+)
TIER_SCORE = {0: 1.0, 1: 0.85, 2: 0.68, 3: 0.5, 4: 0.3, 5: 0.12}

# Meta blend: popularity vs rating (rating = tier list + measured capped-war performance)
W_POP, W_RATING = 0.40, 0.60
W_LIST, W_PERF = 0.5, 0.5                       # rating = 50% tier list + 50% performance
PERF_W = {"damage": 0.60, "ccs": 0.25, "kd": 0.15}   # same priorities as the player score
# rating -> label index (S+, S, A, B, C, D): midpoints between TIER_SCORE values
RATING_CUTS = [0.925, 0.765, 0.59, 0.40, 0.21]


def _get(path: str, params: dict | None = None, timeout: int = 25):
    url = f"{API}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _api_region(region: str) -> str:
    return "GL" if region.upper() == "GLOBAL" else region.upper()


def cache_file(region: str, rng: str) -> Path:
    return cache_dir() / f"meta_{region.upper()}_{rng}.json"


def fetch_all(region: str = "EU", rng: str = "30d", progress=None) -> dict:
    """Fetch fresh data for both tiers. Raises on failure (caller keeps the old cache)."""
    def say(msg):
        if progress:
            progress(msg)

    reg = _api_region(region)
    out = {"fetched": datetime.now(timezone.utc).isoformat(), "region": region.upper(),
           "range": rng, "tiers": {}}
    for tier in TIERS:
        say(f"Tier {tier} class performance…")
        data = _get(f"/class-performance/{reg}/overview", {"range": rng, "caps": tier})
        out["tiers"][str(tier)] = data
    tl_region = "EU" if reg == "GL" else reg
    say("Capped class tierlist…")
    try:
        out["tierlist"] = _get("/class-tierlist", {"tierlist": "Capped", "region": tl_region})
        out["tierlist_tiers"] = _get("/class-tierlist/tiers", {"tierlist": "Capped", "region": tl_region})
    except Exception:
        # NA/other regions may not have their own list; fall back to EU's.
        out["tierlist"] = _get("/class-tierlist", {"tierlist": "Capped", "region": "EU"})
        out["tierlist_tiers"] = _get("/class-tierlist/tiers", {"tierlist": "Capped", "region": "EU"})
    if not any(t.get("classes") for t in out["tiers"].values()):
        raise RuntimeError(f"GuildYapper returned no class data for {region}")
    return out


def update(region: str = "EU", rng: str = "30d", progress=None) -> dict:
    data = fetch_all(region, rng, progress)
    path = cache_file(region, rng)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)
    try:
        fetch_icons(data, progress)
    except Exception:
        pass
    return data


def load_cached(region: str = "EU", rng: str = "30d") -> dict | None:
    path = cache_file(region, rng)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def cache_age_s(data: dict | None) -> float:
    if not data:
        return math.inf
    try:
        return time.time() - datetime.fromisoformat(data["fetched"]).timestamp()
    except Exception:
        return math.inf


def class_ids(data: dict) -> dict[int, str]:
    ids = {}
    for t in data.get("tiers", {}).values():
        for c in t.get("classes", []):
            ids[c["classId"]] = c["className"]
    return ids


def icon_path(class_id: int) -> Path:
    return icon_dir() / f"{class_id}.webp"


def fetch_icons(data: dict, progress=None):
    for cid in class_ids(data):
        p = icon_path(cid)
        if p.exists() and p.stat().st_size > 0:
            continue
        if progress:
            progress(f"Class icon {cid}…")
        req = urllib.request.Request(f"{SITE}/images/classes/{cid}.webp", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=15) as r:
            p.write_bytes(r.read())


# --------------------------------------------------------------------------- meta model

def norm_class(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


def load_roles() -> dict[str, str]:
    """norm_class(name) -> role, from roles.json (config-dir copy wins)."""
    src = config_dir() / "roles.json"
    if not src.exists():
        src = Path(__file__).with_name("roles.json")
    data = json.loads(src.read_text(encoding="utf-8"))
    return {norm_class(c): role for role, classes in data.items() if not role.startswith("_")
            for c in classes}


@dataclass
class SpecMeta:
    class_id: int
    class_name: str
    spec: str                 # api spec: awakening / succession
    role: str                 # api role: combat / support
    picks: int
    pick_rate: float          # share of all player-wars in this tier
    kd: float | None
    low_sample: bool
    tier_idx: int | None      # performance-adjusted rating index (0 = S+)
    tier_label: str           # performance-adjusted rating label
    tier_note: str
    pop_n: float = 0.0
    kd_n: float = 0.0
    tier_n: float = 0.0       # tier-list score
    perf_n: float = 0.0       # measured performance percentile among combat specs (0..1)
    rating: float = 0.0       # W_LIST * tier_n + W_PERF * perf_n
    list_idx: int | None = None
    list_label: str = "–"     # GuildYapper tier list as published
    score: float = 0.0
    per_war: dict = field(default_factory=dict)   # class/spec average damage, ccs, allyHeal…


class MetaModel:
    """Class+spec meta scores for one tier, built from cached GuildYapper data."""

    def __init__(self, data: dict | None, tier: int):
        self.tier = tier
        self.data = data
        self.specs: dict[tuple[str, str], SpecMeta] = {}
        self.coverage: dict = {}
        self.total_picks = 0
        if data:
            self._build(data, tier)

    @property
    def ok(self) -> bool:
        return bool(self.specs)

    def _build(self, data: dict, tier: int):
        perf = data.get("tiers", {}).get(str(tier)) or {}
        self.coverage = perf.get("coverage", {})
        classes = perf.get("classes", [])
        self.total_picks = sum(c.get("picks", 0) for c in classes) or 1
        labels = {t["tier"]: t.get("label", str(t["tier"])) for t in data.get("tierlist_tiers", [])}
        tl = {(e["classId"], e["spec"]): e for e in data.get("tierlist", [])}

        for c in classes:
            cid, cname = c["classId"], c["className"]
            class_kd = c.get("combat", {}).get("kd")
            specs = c.get("specs") or []
            if not specs:
                specs = [{"spec": "succession", "picks": c.get("picks", 0), "kd": class_kd,
                          "lowSample": c.get("lowSample", True), "perWar": c.get("perWar", {})}]
            for s in specs:
                spec = s["spec"]
                picks = s.get("picks", 0)
                low = bool(s.get("lowSample")) or picks < 15
                kd = s.get("kd") if not low else class_kd
                per_war = s.get("perWar") if not low and s.get("perWar") else c.get("perWar", {})
                per_war = dict(per_war or {})
                per_war["kd"] = s.get("kd") if not low else class_kd
                entry = tl.get((cid, spec))
                tidx = entry["tier"] if entry else None
                self.specs[(norm_class(cname), spec)] = SpecMeta(
                    class_id=cid, class_name=cname, spec=spec, role=c.get("role", "combat"),
                    picks=picks, pick_rate=picks / self.total_picks, kd=kd, low_sample=low,
                    tier_idx=tidx, tier_label=labels.get(tidx, "–") if tidx is not None else "–",
                    tier_note=(entry or {}).get("note", ""), per_war=per_war)

        # tierlist entries for class/specs nobody played this window
        names = class_ids(data)
        for (cid, spec), e in tl.items():
            cname = names.get(cid)
            if not cname or (norm_class(cname), spec) in self.specs:
                continue
            self.specs[(norm_class(cname), spec)] = SpecMeta(
                class_id=cid, class_name=cname, spec=spec, role="combat", picks=0, pick_rate=0.0,
                kd=None, low_sample=True, tier_idx=e["tier"], tier_label=labels.get(e["tier"], "?"),
                tier_note=e.get("note", ""))

        if not self.specs:
            return
        max_rate = max(m.pick_rate for m in self.specs.values()) or 1
        kds = sorted(m.kd for m in self.specs.values() if m.kd and not m.low_sample and m.role != "support")
        kd_ref = kds[int(len(kds) * 0.9)] if kds else 2.0

        # measured performance: per-war damage / CC / K/D, ranked as a percentile against specs
        # of the same broad role (a Valkyrie is compared with frontliners, not with Rangers)
        roles = load_roles()
        combat = [m for m in self.specs.values() if m.role != "support" and m.per_war.get("damage")]
        groups: dict[str, list[SpecMeta]] = {}
        for m in combat:
            groups.setdefault(roles.get(norm_class(m.class_name), "diver"), []).append(m)
        small = [m for g in groups.values() if len(g) < 4 for m in g]   # too few to rank alone
        groups = {k: g for k, g in groups.items() if len(g) >= 4}
        if small:
            groups["_mixed"] = small
        raw: dict[int, float] = {}
        for group in groups.values():
            for k in PERF_W:
                vals = sorted(m.per_war.get(k) or 0 for m in group if not m.low_sample) or \
                    sorted(m.per_war.get(k) or 0 for m in group)
                ref = vals[int(len(vals) * 0.9)] or 1
                for m in group:
                    raw[id(m)] = raw.get(id(m), 0.0) + PERF_W[k] * min((m.per_war.get(k) or 0) / ref, 1.0)
            order = sorted(raw[id(m)] for m in group)
            for m in group:
                pct = (order.index(raw[id(m)]) + 0.5) / len(order)
                conf = min(1.0, m.picks / 15)      # low sample -> pulled toward the middle
                m.perf_n = conf * pct + (1 - conf) * 0.5

        for m in self.specs.values():
            m.list_idx, m.list_label = m.tier_idx, m.tier_label
            m.pop_n = math.sqrt(m.pick_rate / max_rate)
            m.tier_n = TIER_SCORE.get(m.tier_idx, 0.4) if m.tier_idx is not None else 0.4
            m.kd_n = min((m.kd or 0) / kd_ref, 1.0) if kd_ref else 0
            has_perf = id(m) in raw
            if m.role == "support" or not has_perf:     # nothing to compare a lone support class with
                m.rating = m.tier_n
            elif m.list_idx is None:
                m.rating = m.perf_n
            else:
                m.rating = W_LIST * m.tier_n + W_PERF * m.perf_n
            idx = next((i for i, c in enumerate(RATING_CUTS) if m.rating >= c), len(RATING_CUTS))
            m.tier_idx, m.tier_label = idx, labels.get(idx, str(idx))
            pw = m.per_war
            perf_txt = (f"capped-war performance {m.perf_n*100:.0f}/100 vs other "
                        f"{roles.get(norm_class(m.class_name), 'combat')} specs (dmg {pw.get('damage') or 0:,.0f}, "
                        f"CC {pw.get('ccs') or 0:.0f}, K/D {pw.get('kd') or 0:.2f} per war"
                        + (", low sample" if m.low_sample else "") + ")") if has_perf else \
                "no performance comparison (support / no data)"
            m.tier_note = (f"Rating {m.tier_label} ({m.rating*100:.0f}) = tier list {m.list_label} "
                           f"+ {perf_txt}" + (f"\nTier list note: {m.tier_note}" if m.tier_note else ""))
            if m.role == "support":
                m.score = 0.55 * m.pop_n + 0.45 * m.rating
            else:
                m.score = W_POP * m.pop_n + W_RATING * m.rating

    def lookup(self, class_name: str, spec_label: str) -> SpecMeta | None:
        """spec_label is the roster's 'Awakening' / 'Succession' / 'Ascension'."""
        key = norm_class(class_name)
        spec = spec_label.lower()
        if spec in ("awakening", "succession"):
            m = self.specs.get((key, spec))
            if m:
                return m
        # Ascension classes are filed under one api spec; pick the most played one.
        cands = [m for (k, _), m in self.specs.items() if k == key]
        return max(cands, key=lambda m: (m.picks, m.score)) if cands else None

    def ranked(self) -> list[SpecMeta]:
        return sorted(self.specs.values(), key=lambda m: -m.score)
