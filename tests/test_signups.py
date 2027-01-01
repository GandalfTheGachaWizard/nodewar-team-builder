"""Signup posts: the manual-signup bot (people apply -> "Available" wait list) and the older party layout.

    python3 tests/test_signups.py
"""
import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from gyteam import signups as su  # noqa: E402
from gyteam.roster import load_csv  # noqa: E402

# the manual-signup post (invented names), as copied from Discord or read by OCR
POST = """@Cotton Enjoyer
Time: Friday, 1 January 2027 at
20:00
Type: Nodewar
Status: Open

Roster: 0 / 25
Signups: 0 can · 5 available · 3 can't
· 4 undecided
Avg GS: 0

Undecided (4)
Ashmark, Caelflint,
Dornwake, Eiraward

Can’t (3)
Fenspire, Galehart, Hollowhart

Available (5)
Ivocrest, Kaelveil (2), Lyrafall,
Mireshade (1),
Nyxwake

Defense · 0/5 · GS 0

Flex · 0/5 · GS 0

Main · 0/20 · GS 0

🔵 Lead · 🔴 BSR · 🟡 Shai · 🟢 PA/Heal · 🔷
Succ · 🔶 Awak | (1) = waitlist streak | #41319
"""
roster = [p.name for p in load_csv(ROOT / "demo" / "demo-roster.csv")]
p = su.parse(POST, roster)
by = collections.defaultdict(set)
for n, st in p.status.items():
    by[st].add(n)
assert by[su.SIGNED] == {"Ivocrest", "Kaelveil", "Lyrafall", "Mireshade", "Nyxwake"}, by       # applied = signed up
assert by[su.CANT] == {"Fenspire", "Galehart", "Hollowhart"}, by                              # curly apostrophe too
assert by[su.UNDECIDED] == {"Ashmark", "Caelflint", "Dornwake", "Eiraward"}, by
assert p.unmatched == [], p.unmatched                      # header / legend lines are not names
assert p.party == {}, p.party                              # "Roster: 0 / 25" is not a party

# someone not in the roster is reported, with the status they signed up with
p2 = su.parse(POST.replace("Nyxwake", "Newcomer"), roster)
assert p2.unmatched == [("Newcomer", su.SIGNED)], p2.unmatched

# once officers place people, the party lines still work (with the bot's coloured dots in front)
placed = POST.replace("Main · 0/20 · GS 0", "Main · 2/20 · GS 870\n🔵 Cot Orenveil 852 [Tamer]\nCot Pikemoor 844 [Seraph]")
p3 = su.parse(placed, roster)
assert p3.status["Orenveil"] == su.SIGNED and p3.party == {"Orenveil": "Main", "Pikemoor": "Main"}, p3.party

# the older party layout reads exactly as before
old = su.parse((ROOT / "demo" / "demo-signups.txt").read_text(encoding="utf-8"), roster)
assert dict(collections.Counter(old.status.values())) == {"undecided": 10, "cant": 9, "signed": 29}
assert dict(collections.Counter(old.party.values())) == {"Defense": 3, "Main": 26} and old.unmatched == []

print("signups ok")
