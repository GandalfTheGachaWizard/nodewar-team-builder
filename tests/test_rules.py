"""Class rule: Awakening Dark Knight and Agent (both specs) stay on the bench unless picked by hand.

    python3 tests/test_rules.py
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()           # default roles, never the real config
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]
from gyteam import builder as B  # noqa: E402
from gyteam import guildyapper as gy  # noqa: E402
from gyteam.paths import config_dir  # noqa: E402
from gyteam.roster import load_csv  # noqa: E402

meta = gy.MetaModel(None, 1)


def roster():
    players = load_csv(ROOT / "demo" / "demo-roster.csv")
    by = {p.name: p for p in players}
    # the best players of the demo get the ruled classes, so without the rule they'd be starters
    for name, cls, spec in (("Eiraward", "Agent", "Succession"), ("Yarawake", "Agent", "Awakening"),
                            ("Quillveil", "Dark Knight", "Awakening"), ("Xanfall", "DarkKnight", "Succession")):
        by[name].cls, by[name].spec = cls, spec
    return players


RULED = {"Eiraward", "Yarawake", "Quillveil"}
names = lambda ss: {s.p.name for s in ss}                          # noqa: E731

# without the rule (empty list in roles.json) they make the team
(config_dir() / "roles.json").write_text('{"_bench": []}', encoding="utf-8")
assert RULED <= names(B.build(roster(), meta, B.Settings(size=30)).team)
(config_dir() / "roles.json").unlink()

res = B.build(roster(), meta, B.Settings(size=30))
assert not RULED & names(res.team), RULED & names(res.team)
assert RULED <= names(res.bench), "they stay available on the bench"
assert all(s.rule_bench for s in res.bench if s.p.name in RULED)
assert "Xanfall" in names(res.team)                                  # Succession Dark Knight is fine

# picked by hand: Must play, or placed in Defense (signup post or by hand)
res = B.build(roster(), meta, B.Settings(size=30, overrides={"Eiraward": B.MUST}, parties={"Yarawake": "Defense"},
                                         defense={"Quillveil": "in"}))
assert RULED <= names(res.team), RULED - names(res.team)

# never an automatic replacement or suggestion
res = B.build(roster(), meta, B.Settings(size=30))
starter = next(iter(names(res.team) - {"Xanfall"}))
away = B.build(roster(), meta, B.Settings(size=30, overrides={starter: B.AWAY}))
assert not RULED & names(away.team)
assert not any(sub.s.p.name in RULED for subs in away.sub_plan.values() for sub in subs)
short = B.build(roster(), meta, B.Settings(size=40))
assert not RULED & {i.s.p.name for i in B.recommend_invites(short, B.Settings(size=40))}

# the list can be changed in roles.json
(config_dir() / "roles.json").write_text('{"_bench": [["Corsair", "Succession"]]}', encoding="utf-8")
res = B.build(roster(), meta, B.Settings(size=30))
assert RULED <= names(res.team)
assert not any(s.p.class_spec == "Corsair (Succession)" and not s.locked for s in res.team)    # Defense-placed stay

print("rules ok")
