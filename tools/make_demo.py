#!/usr/bin/env python3
"""Generate the fictional demo data in demo/ (used for the README screenshots).

Every name, stat and log line is invented; nothing comes from a real guild.
Usage: python tools/make_demo.py
"""
import csv
import json
import random
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "demo"
rnd = random.Random(20261212)

CLASSES = [  # class (spec), damage scale, heal scale
    ("Shai (Ascension)", .25, 3.0), ("Shai (Ascension)", .25, 3.0), ("Shai (Ascension)", .25, 3.0),
    ("Guardian (Awakening)", .8, .6), ("Guardian (Succession)", .8, .6), ("Berserker (Awakening)", .9, .6),
    ("Striker (Awakening)", .95, .7), ("Valkyrie (Awakening)", .8, .8), ("Lahn (Awakening)", .9, .5),
    ("Witch (Awakening)", 1.2, .5), ("Witch (Succession)", 1.2, .5), ("Wizard (Awakening)", 1.25, .6),
    ("Sage (Awakening)", 1.15, .5), ("Ranger (Awakening)", 1.1, .4), ("Archer (Ascension)", 1.1, .4),
    ("Kunoichi (Awakening)", 1.0, .5), ("Hashashin (Awakening)", 1.05, .5), ("Scholar (Ascension)", 1.0, .5),
    ("Maegu (Awakening)", 1.0, .5), ("Sorceress (Awakening)", 1.05, .5), ("Corsair (Succession)", .95, .5),
    ("Musa (Awakening)", .95, .5), ("Maehwa (Succession)", .95, .5), ("Nova (Succession)", 1.0, .5),
    ("Woosa (Awakening)", 1.05, .5), ("Dosa (Awakening)", .9, .6), ("DarkKnight (Awakening)", 1.0, .5),
    ("Mystic (Awakening)", .9, .6), ("Tamer (Awakening)", .9, .5), ("Seraph (Ascension)", .9, .7),
]
A = ["Ash", "Bram", "Cael", "Dorn", "Eira", "Fen", "Gale", "Hollow", "Ivo", "Jory", "Kael", "Lyra", "Mire",
     "Nyx", "Oren", "Pike", "Quill", "Rook", "Sable", "Thorn", "Umber", "Vale", "Wren", "Xan", "Yara", "Zed"]
B = ["blade", "fall", "wind", "mark", "song", "fang", "crest", "ward", "light", "veil", "storm", "root",
     "shade", "spire", "wake", "hart", "moor", "flint"]


def names(n):
    out = set()
    while len(out) < n:
        out.add(rnd.choice(A) + rnd.choice(B) + (rnd.choice(["", "", "", str(rnd.randint(1, 99))])))
    return sorted(out)


def roster():
    ppl = names(48)
    cols = ["Family Name", "Class", "Tags (habits over the last 13 weeks)", "Officer Note", "NW Availability",
            "Wars", "Att. %", "K/D", "Kills", "Deaths", "Avg DMG (per war)", "Avg DMG Taken (per war)",
            "Avg CCs (per war)", "Avg Healing (per war)", "Avg Ally Heal (per war)", "Avg Traps (per war)",
            "Guild", "Garmoth", "VODs", "Last VOD", "Party Index", "Personal Prio", "Total Prio",
            "Gearscore", "Last Gear Update", "Total Updates", "Treasures", "Party"]
    rows, classes = [], []
    for i, n in enumerate(ppl):
        cls, dm, hl = CLASSES[i % len(CLASSES)] if i < len(CLASSES) else rnd.choice(CLASSES[3:])
        skill = rnd.lognormvariate(0, .35)
        wars = rnd.randint(4, 80)
        kd = round(max(.2, rnd.gauss(.85, .3) * skill ** .5 * (0.4 if "Shai" in cls else 1)), 2)
        deaths = rnd.randint(3, 9) * wars // 2
        party = "Defense" if i in (3, 11, 20) else ""
        rows.append([n, cls, rnd.choice(["Reliable", "", "", "New"]), "", "", wars, rnd.randint(40, 100), kd,
                     int(deaths * kd), deaths, round(320000 * dm * skill, 2), round(150000 * rnd.uniform(.7, 1.3), 2),
                     round(180 * skill * rnd.uniform(.7, 1.3), 2), round(60000 * hl * skill, 2),
                     round(15000 * (14 if "Shai" in cls else 1) * skill, 2), round(rnd.uniform(0, 4), 2),
                     "Cotton", "", 0, "", rnd.randint(0, 5), 0, 1, rnd.randint(790, 900),
                     "2026-12-01T12:00:00.000Z", rnd.randint(1, 30), "", party])
        classes.append(cls)
    with open(OUT / "demo-roster.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, quoting=csv.QUOTE_NONNUMERIC)
        w.writerow(cols)
        w.writerows(rows)
    return ppl, classes


def signups(ppl, classes):
    short = {c: c.split()[0][:6] for c in classes}
    defense = [ppl[3], ppl[11], ppl[20]]
    take = [p for p in ppl if p not in defense]
    rnd.shuffle(take)
    main, cant, und = take[:26], take[26:35], take[35:]
    cls = dict(zip(ppl, classes))
    line = lambda p: f"Cot {p} {rnd.randint(800, 900)} [{short[cls[p]]}]"
    txt = [f"Undecided ({len(und)})", ", ".join(und), "", f"Can't ({len(cant)})", ", ".join(cant), "",
           "Waiting (0)", "", f"Defense - {len(defense)}/5 - GS 850"] + [line(p) for p in defense] + \
          ["", f"Main - {len(main)}/25 - GS 862"] + [line(p) for p in main]
    (OUT / "demo-signups.txt").write_text("\n".join(txt) + "\n", encoding="utf-8")


def ikusa(ppl):
    enemies = {"Ironveil": names(14), "Duskward": names(10), "Saltmarsh": names(8)}
    logs = []
    t0 = 21 * 3600
    players = ppl[:26]
    skill = {p: rnd.uniform(.4, 1.6) for p in players}
    for i in range(520):
        t = t0 + int(i / 520 * 2880) + rnd.randint(0, 5)
        p = rnd.choices(players, weights=[skill[x] for x in players])[0]
        g = rnd.choices(list(enemies), weights=[5, 3, 2])[0]
        e = rnd.choice(enemies[g])
        kill = rnd.random() < .45 * skill[p] / (1 + .45 * skill[p]) * 1.6
        logs.append({"identifier": "000000000000", "time": f"{t // 3600:02}:{t % 3600 // 60:02}:{t % 60:02}",
                     "isKill": kill, "names": [p + "Char", g, e + "Char", p, e]})
    d = {"format": "ikusa-raw-session", "version": 7, "my_region": "demo", "war_mode": "nodewar",
         "saved_at": "2026-12-11T20:48:00.000Z", "logs": logs,
         "viewer_state": {"player_one_index": 3, "player_two_index": 4, "guild_index": 1, "kill_index": 0},
         "structure_events": [{"time": "21:00:40", "event": "installed", "family_name": p} for p in players[:6]],
         "session_origin": {"alliance_label": "Cotton"}}
    (OUT / "demo_2026-12-11.ikusa.json").write_text(json.dumps(d, indent=1), encoding="utf-8")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    ppl, classes = roster()
    signups(ppl, classes)
    ikusa(ppl)
    print("demo data written to", OUT)
