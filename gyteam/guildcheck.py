"""Whose data is this? Cotton mode: anything not Cotton needs "THANK YOU COTTON!".
Licensed mode (home = the key's guild): anything not from that guild is blocked."""
from __future__ import annotations

from collections import Counter

HOME = "Cotton"
PHRASE = "THANK YOU COTTON!"
_ALIASES = {"cotton": {"cotton", "cot"}}


def same(name: str, home: str) -> bool:
    n, h = name.strip().lower(), home.strip().lower()
    return n == h or n in _ALIASES.get(h, set())


def csv_guild(players) -> str | None:
    """Majority guild of a roster CSV (None if the export has no Guild column)."""
    guilds = Counter(p.guild.strip() for p in players if p.guild.strip())
    return guilds.most_common(1)[0][0] if guilds else None


def csv_foreign(players, home: str = HOME) -> str | None:
    g = csv_guild(players)
    if g is None:
        return "an unknown guild (no Guild column)"
    return None if same(g, home) else g


def _roster_share(names, roster_names) -> float | None:
    names = list(names)
    if not names or not roster_names:
        return None
    known = {n.lower() for n in roster_names}
    return sum(1 for n in names if n.lower() in known) / len(names)


def ikusa_foreign(war, roster_names: list[str], home: str = HOME) -> str | None:
    """Ikusa session recorded for another alliance (Cotton mode), or mostly families not in the roster."""
    if same(home, HOME) and war.alliance and not same(war.alliance, home):
        return war.alliance
    share = _roster_share(war.players, roster_names)
    if share is not None and share < 0.5:
        return war.alliance if war.alliance and not same(war.alliance, home) else "an unknown guild"
    return None


def signups_foreign(parsed, home: str = HOME) -> str | None:
    """Signup post with another guild tag (Cotton mode), or whose names mostly aren't in the roster."""
    if same(home, HOME) and parsed.tags:
        top = Counter(t.strip(".:[]()") for t in parsed.tags).most_common(1)[0][0]
        if not same(top, home):
            return top
    matched, missed = len(parsed.status), len(parsed.unmatched)
    if matched + missed >= 5 and matched / (matched + missed) < 0.5:
        return "another guild"
    return None


def code_foreign(guild: str, home: str = HOME) -> str | None:
    """Team code shared from the app of another guild (the guild of the roster it was made with)."""
    if not guild or not guild.strip():
        return "an unknown guild"
    return None if same(guild, home) else guild.strip()
