"""Locked-in teams and "last time in the team", counted in node wars (not days).

    python3 tests/test_teams.py
"""
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()           # never touch the real settings
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]
from gyteam import teams as T  # noqa: E402
from gyteam import guildyapper as gy  # noqa: E402
from gyteam.builder import AWAY, MUST, Settings, build  # noqa: E402
from gyteam.roster import load_csv  # noqa: E402

D = [date(2026, 12, d) for d in (9, 11, 13, 16, 18)]

# lock / unlock per war date, kept on disk
assert T.load_locks() == {}
T.lock(D[1], ["Ashmark", "Caelflint"])
T.lock(D[3], ["Caelflint", "Dornwake"])
assert T.locked_names(D[1]) == ["Ashmark", "Caelflint"] and T.locked_names(D[0]) is None
assert set(T.load_locks()) == {"2026-12-11", "2026-12-16"}
T.unlock(D[3])
assert T.locked_names(D[3]) is None
T.lock(D[3], ["Caelflint", "Dornwake"])

# history: one entry per war date; a locked team wins over the Ikusa log of the same day
ik = [(D[0], {"Ashmark", "Eiraward"}), (D[1], {"Nobody"}), (D[2], {"Eiraward"})]
h = T.history(T.load_locks(), ik)
assert [d for d, _ in h] == [D[3], D[2], D[1], D[0]]                       # newest first
assert h[2][1] == {"ashmark", "caelflint"}                                  # the lock, not the log

# counted in node wars before the war being planned (Dec 18): 1 = the last one
assert T.wars_ago("Dornwake", h, D[4]) == 1
assert T.wars_ago("eiraward", h, D[4]) == 2                                  # any letter case
assert T.wars_ago("Ashmark", h, D[4]) == 3
assert T.wars_ago("Zed", h, D[4]) is None
assert T.wars_ago("Dornwake", h, D[3]) is None                             # today's own lock doesn't count
assert T.wars_ago("Eiraward", h, D[3]) == 1
assert [T.label(k, bool(h)) for k in (1, 3, None)] == ["last NW", "3 NWs ago", "never"]
assert T.label(None, False) == "–"

# Ikusa archive: our families from the kill feed, day from the file name, cached
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "2026-12-09_210144_87d644a5d5.ikusa.json"
    p.write_text(json.dumps({"format": "ikusa-raw-session", "viewer_state": {"player_one_index": 3}, "logs": [
        {"time": "21:00:00", "isKill": True, "names": ["a", "G", "b", "Ashmark", "X"]},
        {"time": "21:00:05", "isKill": False, "names": ["a", "G", "b", "Eiraward", "Y"]}]}))
    (Path(d) / "broken_2026-12-10.ikusa.json").write_text("{")
    assert T.ikusa_teams(Path(d)) == [(D[0], {"Ashmark", "Eiraward"})]

# a locked team stays exactly as locked, whatever else changes
players = load_csv(ROOT / "demo" / "demo-roster.csv")
meta = gy.MetaModel(None, 1)
free = build(players, meta, Settings(size=10, war_date=D[4]))
names = [s.p.name for s in free.team]
pick = names[:9] + [next(s.p.name for s in free.bench)]                     # one bench player swapped in
locked = build(players, meta, Settings(size=10, war_date=D[4], locked=pick,
                                       overrides={names[0]: AWAY, free.bench[-1].p.name: MUST}))
assert sorted(s.p.name for s in locked.team) == sorted(pick), [s.p.name for s in locked.team]
assert not locked.swaps and not set(pick) & {s.p.name for s in locked.bench + locked.out}
assert {s.p.name for s in locked.team + locked.bench + locked.out} == {p.name for p in players}
gone = build(players, meta, Settings(size=10, war_date=D[4], locked=pick + ["Ghost"]))
assert any("Ghost" in w for w in gone.warnings)

print("teams ok")
