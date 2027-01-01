"""Defense fillers: only the weakest classes, never the key ones (rage / BSR classes, Valkyrie, Shai).

    python3 tests/test_parties.py
"""
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()           # default roles, never the real config
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]
from gyteam import builder as B  # noqa: E402
from gyteam.paths import config_dir  # noqa: E402


def player(name, cls, spec, stats, cls_score, tier, role="frontline", party="Main"):
    p = NS(name=name, cls=cls, spec=spec, class_spec=f"{cls} ({spec})")
    return NS(p=p, role=role, party=party, player_score=stats, value=(stats + cls_score) / 2,
              meta=NS(score=cls_score, tier_label=tier))


# the team from the war that went wrong: weak players on key classes, decent players on weak classes
team = [
    player("Brannoc", "Berserker", "Succession", 0.32, 0.62, "A"),      # top rage class, weak stats
    player("Velmira", "Valkyrie", "Succession", 0.56, 0.32, "C"),        # Valkyrie: key frontline
    player("Orlith", "Wizard", "Succession", 0.54, 0.30, "C", "caster"),
    player("Tessaly", "Wizard", "Awakening", 0.44, 0.47, "B", "caster"),
    player("Morvain", "Maehwa", "Succession", 0.62, 0.34, "C", "diver"),
    player("Quenby", "DarkKnight", "Awakening", 0.64, 0.41, "B", "caster"),
    player("Harlen", "Agent", "Succession", 0.54, 0.50, "B", "diver"),
    player("Lirael", "Shai", "Ascension", 0.10, 0.20, "D", "support"),   # never: the platoon needs Shai
    player("Corvel", "Witch", "Awakening", 0.90, 0.80, "S", "caster"),
]
st = B.Settings(def_size=5, flex_size=0)
plan = B.party_plan(NS(team=team), st)
got = [s.p.name for s in plan.defense]
assert "Brannoc" not in got and "Velmira" not in got and "Lirael" not in got, got
# weakest classes first (class score), own stats only break ties
assert got == ["Orlith", "Morvain", "Quenby", "Tessaly", "Harlen"], got
assert all(s.p.name in plan.def_filled for s in plan.defense)
assert "class [C]" in plan.why["Orlith"]

# picked by the signup post stays in Defense, even on a key class
picked = [player("Brannoc", "Berserker", "Succession", 0.32, 0.62, "A", party="Defense")] + team[1:]
plan = B.party_plan(NS(team=picked), st)
assert "Brannoc" in [s.p.name for s in plan.defense] and "Brannoc" not in plan.def_filled

# only key classes left: they fill the last slots, marked as the last resort
few = [team[0], team[1], team[2]]
plan = B.party_plan(NS(team=few), B.Settings(def_size=3, flex_size=0))
assert [s.p.name for s in plan.defense] == ["Orlith", "Velmira", "Brannoc"], [s.p.name for s in plan.defense]
assert "last resort" in plan.why["Brannoc"]

# by hand: "in" always in Defense (even a key class), "out" never (not picked, not a filler)
plan = B.party_plan(NS(team=team), B.Settings(def_size=5, flex_size=0, defense={"Brannoc": "in", "Orlith": "out"}))
got = [s.p.name for s in plan.defense]
assert got[0] == "Brannoc" and "Orlith" not in got and len(got) == 5, got
assert "by hand" in plan.why["Brannoc"] and "Brannoc" not in plan.def_filled
out_picked = [player("Brannoc", "Berserker", "Succession", 0.32, 0.62, "A", party="Defense")] + team[1:]
plan = B.party_plan(NS(team=out_picked), B.Settings(def_size=5, flex_size=0, defense={"Brannoc": "out"}))
assert "Brannoc" not in [s.p.name for s in plan.defense]                 # beats the signup post

# the builder: "in" makes the player's party Defense (so the team keeps them), "out" clears a signup Defense
from gyteam import guildyapper as gy  # noqa: E402
from gyteam.roster import load_csv  # noqa: E402

players = load_csv(Path(__file__).resolve().parent.parent / "demo" / "demo-roster.csv")
meta = gy.MetaModel(None, 1)
free = B.build(players, meta, B.Settings(size=10))
bench = free.bench[0].p.name
got = B.build(players, meta, B.Settings(size=10, defense={bench: "in"}))
member = next(s for s in got.team if s.p.name == bench)                      # pulled into the team
assert member.party == "Defense" and bench in [s.p.name for s in B.party_plan(got, B.Settings(size=10)).defense]
signed = B.build(players, meta, B.Settings(size=10, parties={bench: "Defense"}, defense={bench: "out"}))
assert all(s.party != "Defense" for s in signed.scored if s.p.name == bench)

# the key-class list can be changed in roles.json
(config_dir() / "roles.json").write_text('{"_defense_never": [["Wizard", ""]]}', encoding="utf-8")
plan = B.party_plan(NS(team=team), st)
assert not {"Orlith", "Tessaly"} & {s.p.name for s in plan.defense}, [s.p.name for s in plan.defense]
assert "Velmira" in [s.p.name for s in plan.defense]          # Valkyrie no longer protected by that list

print("parties ok")
