"""War map logic: live clock, the fading window, replay filters and half-written live files.

    python3 tests/test_warmap.py
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gyteam import warmap as M  # noqa: E402
from gyteam.ikusa import Event  # noqa: E402


def ev(t, kill=True, fam="Ash", enemy="Bram", guild="Duskward", pos=(0.0, 0.0)):
    return Event(t, kill, fam, guild, enemy, pos)


# live clock: follows the newest event, then runs on wall time; never runs backwards
c = M.LiveClock()
assert c.now(5.0) is None
c.update(100, mono=1000.0)
assert c.now(1000.0) == 100 and c.now(1010.0) == 110
c.update(105, mono=1010.0)                      # late batch: no jump back
assert c.now(1010.0) == 110
c.update(130, mono=1012.0)                      # newer event: jump ahead
assert c.now(1012.0) == 130
c.update(None, mono=1013.0)
assert c.now(1013.0) == 131

# a log last written an hour ago: its events are already an hour old
c = M.LiveClock()
c.update(100, mono=1000.0, lag=3600)
assert c.now(1000.0) == 3700
assert M.recent([ev(100)], c.now(1000.0), 300) == []
c.reset()
assert c.now(1000.0) is None

# only the last `window` seconds show, newest first
evs = [ev(0), ev(100), ev(390, kill=False), ev(400)]
r = M.recent(evs, 400, 300)
assert [(e.t, a) for e, a in r] == [(400, 0), (390, 10), (100, 300)], r

# fade: full when new, faint at the end, never brighter with age
assert M.fade(0, 300) == 1.0 and abs(M.fade(300, 300) - 0.25) < 1e-9
assert all(M.fade(a, 300) >= M.fade(a + 30, 300) for a in range(0, 270, 30))

# replay: up to the slider time, optional trail, player / kill / death filters
evs = [ev(10, fam="Ash"), ev(20, kill=False, fam="ash"), ev(30, fam="Cael"), ev(40, kill=False, fam="Cael")]
assert [e.t for e in M.replay_events(evs, 30)] == [10, 20, 30]
assert [e.t for e in M.replay_events(evs, 40, trail=15)] == [30, 40]
assert [e.t for e in M.replay_events(evs, 40, family="ASH")] == [10, 20]
assert [e.t for e in M.replay_events(evs, 40, kills=False)] == [20, 40]
assert [e.t for e in M.replay_events(evs, 40, deaths=False)] == [10, 30]

# a live file caught mid-write reads as None (keep the last good one); a whole file loads
log = {"format": "ikusa-raw-session", "version": 7, "my_region": "balenos", "logs": [
    {"time": "21:00:03", "isKill": True, "names": ["AC", "Dusk", "BC", "Ash", "Bram"],
     "position": {"x": -59282, "y": 70192}},
    {"time": "21:00:09", "isKill": False, "names": ["AC", "Dusk", "BC", "Ash", "Bram"]}]}
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "live_2027-01-01.ikusa.json"
    text = json.dumps(log)
    p.write_text(text[: len(text) // 2])
    assert M.read_log(p) is None
    p.write_text(text)
    war = M.read_log(p)
    assert war is not None and len(war.events) == 2
    assert war.events[0].pos == (-59282.0, 70192.0) and war.events[1].pos is None
    assert M.read_log(Path(d) / "missing.ikusa.json") is None

# fort sites: the whole tier (Balenos AND Serendia), also when the log names only one or none
from types import SimpleNamespace  # noqa: E402


def war_at(region, pos=None):
    return SimpleNamespace(region=region, events=[ev(1, pos=pos)])


t1 = M.war_sites(war_at("balenos"))[0]
assert "Wolf Hills" in t1 and "Castle Ruins" in t1 and "Trina Fort" not in t1, sorted(t1)
assert set(M.war_sites(war_at("Serendia"))[0]) == set(t1)
t2 = M.war_sites(war_at("edania"))[0]
assert "Wolf Hills" not in t2 and len(t2) == 16
near_serendia = t1["Castle Ruins"]
assert set(M.war_sites(war_at("demo", pos=(near_serendia[0] + 3000, near_serendia[1])))[0]) == set(t1)
assert set(M.war_sites(war_at(""), tier=lambda: None)[0]) == set(t1)        # nothing known: T1
assert set(M.war_sites(war_at(""), tier=lambda: "Valencia/Edania")[0]) == set(t2)
assert set(M.war_sites(None, tier=lambda: None)[0]) == set(t1)

# forts: where they stand (measured), who holds them when (Ikusa captures)
def hms(t):
    h, m, s = map(int, t.split(":"))
    return h * 3600 + m * 60 + s


t1f = {f.name: f for f in M.war_forts(None, tier=lambda: None)}
assert {"Cron Castle", "Western Guard Camp", "Wolf Hills", "Bloody Monastery"} <= set(t1f), sorted(t1f)
assert all(f.where == "measured" for f in t1f.values()) and t1f["Cron Castle"].pos == M.FORT_POS["Balenos"]["Cron Castle"]
assert M.fort_key("Wolf Hill") == M.fort_key("Wolf Hills")

caps = [
    {"time": "21:03:04", "family_name": "Corvane", "region_id": "balenos", "fort_name": "Cron Castle"},
    {"time": "21:12:04", "family_name": "Dunmore", "region_id": "balenos", "fort_name": "Cron Castle"},
    {"time": "21:00:43", "same_guild_as": ["Pellin"], "ids": {"guild_id": "g1"}, "region_id": "balenos",
     "fort_name": "Wolf Hill"},
    {"time": "21:07:00", "family_name": "Harrowby", "region_id": "balenos", "fort_name": "Western Guard Camp"},
    {"time": "21:50:40", "same_guild_as": ["Harrowby", "Ashwyn"], "region_id": "balenos",
     "fort_name": "Western Guard Camp"},
    {"time": "21:05:00", "family_name": "Nobody", "region_id": "balenos", "fort_name": "Forest of Plunder"},
    {"time": "21:32:48", "alliance": "Thornwick", "representative": "Brenlow", "region_id": "serendia",
     "fort_name": "Alejandro Farm"},
    {"time": "21:41:09", "alliance": "Greyhollow", "representative": "Mossclaw", "region_id": "serendia",
     "fort_name": "Glish Swamp"},
    {"time": "21:40:25", "alliance": "HOHO", "representative": "Fenmire", "region_id": "valencia",
     "fort_name": "Altas Farmland"},
]
evs = [ev(hms("21:11:50"), kill=False, fam="Corvane", enemy="Dunmore", guild="Emberfall", pos=(26000, 120000)),
       ev(hms("21:30:00"), fam="Corvane", enemy="Ashwyn", guild="Duskward"),
       ev(hms("21:32:20"), fam="Corvane", enemy="Brenlow", guild="Thornwick", pos=(5000.0, -5000.0))]
war = SimpleNamespace(region="balenos", alliance="Cotton", players={"Corvane": None}, events=evs, captures=caps,
                      guild_ids={"g1": "Saltmarsh"}, war_forts=[("balenos", "Bartali Farm")])
wf = {f.name: f for f in M.war_forts(war)}
assert "Altas Farmland" not in wf and {"Bartali Farm", "Bloody Monastery"} <= set(wf)      # tier only
cron = wf["Cron Castle"]
assert cron.holder(hms("21:00:00")) is None
assert cron.holder(hms("21:05:00"))[1:] == ("Cotton", "Corvane", True)
assert cron.holder(hms("21:20:00"))[1:] == ("Emberfall", "Dunmore", False)
assert wf["Wolf Hills"].holder(hms("21:01:00"))[1] == "Saltmarsh"
assert [c[1] for c in wf["Western Guard Camp"].captures] == ["Duskward", "Duskward"]      # chained
assert wf["Forest of Plunder"].holder(hms("21:06:00"))[1:3] == (None, "Nobody")
assert wf["Western Guard Camp"].pos == M.FORT_POS["Balenos"]["Western Guard Camp"]
alej = wf["Alejandro Farm"]
assert alej.where == "this log" and alej.pos == (5000.0, -5000.0) and alej.holder(1e9)[1] == "Thornwick"
glish = wf["Glish Swamp"]
assert glish.where == "approx." and glish.pos == t1["Glish Swamp"]
assert [f.name for f in M.enemy_held(wf.values(), hms("21:45:00"))] == \
    ["Alejandro Farm", "Cron Castle", "Forest of Plunder", "Glish Swamp", "Western Guard Camp", "Wolf Hills"]

# map tiles: game x, z -> zoom-7 pixel (1 px = 100 units, world 0,0 at 17152,18048, y grows south)
assert M.tile_px(0, 0, 7) == (17152, 18048) and M.tile_px(0, 0, 8) == (34304, 36096)
assert M.tile_px(12800, -12800, 7) == (17280, 18176)

from PyQt6.QtCore import QBuffer, QIODevice  # noqa: E402
from PyQt6.QtGui import QColor, QImage  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
img = QImage(256, 256, QImage.Format.Format_RGB32)
img.fill(QColor("#336699"))
buf = QBuffer()
buf.open(QIODevice.OpenModeFlag.WriteOnly)
img.save(buf, "PNG")
PNG = bytes(buf.data())
calls = []


def fetch(url):
    calls.append(url)
    if "/7/1_1." in url:
        return None                  # 404: open sea
    if "/7/2_2." in url:
        raise OSError("offline")
    return PNG


with tempfile.TemporaryDirectory() as d:
    t = M.Tiles(Path(d), fetch=fetch, threads=0)          # threads=0: fetch inline (test)
    assert t.get(7, 0, 0) is None                           # not there yet: fetched, drawn next paint
    assert t.get(7, 0, 0).width() == 256 and (Path(d) / "7" / "0_0.webp").exists()
    assert t.get(7, 1, 1) is None and t.get(7, 1, 1) is M.SEA_TILE
    assert t.get(7, 2, 2) is None and t.get(7, 2, 2) is None and t.offline
    n = len(calls)
    t2 = M.Tiles(Path(d), fetch=fetch, threads=0)          # a new run reads the disk, no download
    assert t2.get(7, 0, 0).width() == 256 and len(calls) == n
    assert t.get(7, 99999, 0) is M.SEA_TILE                # outside the world: sea, never fetched
    assert len(calls) == n

# place names: only Node War nodes, and not twice where a fort already shows the name
labels = M.node_labels(t1, list(wf.values()))
assert "Castle Ruins" in labels and "Orc Camp" in labels
assert "Lynch Ranch" not in labels and "Cron Castle" not in labels and "Wolf Hills" not in labels
assert all(n in t1 for n in labels)

# holding a fort is not a base (bases = where a guild put its flag; Ikusa doesn't log enemy flags)
txt = M.holders_html(wf.values(), hms("21:45:00"))
assert "Fort holders now" in txt and "6 by enemies" in txt and "base" not in txt.casefold(), txt

print("warmap ok")
