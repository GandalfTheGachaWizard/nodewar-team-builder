#!/usr/bin/env python3
"""Render the README screenshots from the fictional demo data (offscreen, no real guild data).
Usage: QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=$(mktemp -d) python tools/screenshots.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)

from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QApplication

app = QApplication(sys.argv)
app.setStyle("Fusion")
from gyteam import gui, ikusa, license as lic  # noqa: E402

# never pick up real files from ~/Downloads, never hit the network
ikusa.latest_log = lambda *a: None
gui.latest_roster_csv = lambda *a: None
gui.Main.update_data = lambda self: None

DEMO = ROOT / "demo"
w = gui.Main(str(DEMO / "demo-roster.csv"))
w.resize(1680, 940)
w.show()
w.date.setDate(QDate(2026, 12, 13))
w.import_signup_text((DEMO / "demo-signups.txt").read_text(encoding="utf-8"))
w.open_ikusa(str(DEMO / "demo_2026-12-11.ikusa.json"), switch=False)
app.processEvents()


def shot(name, widget=None):
    app.processEvents()
    (widget or w).grab().save(str(OUT / f"{name}.png"))
    print("saved", name)


for i, name in [(0, "team"), (1, "signups"), (3, "parties"), (4, "roster"), (5, "class-meta"), (6, "war-log")]:
    w.tabs.setCurrentIndex(i)
    shot(name)
w.tabs.setCurrentIndex(0)
if w.rec_btn.isVisible():
    w.show_recommendations()
    shot("recommend", w._rec_dlg)
    w._rec_dlg.close()
g = gui.CottonGate(w, "roster CSV", "Ironveil")
g.show()
shot("captcha", g)
g.done(1)
k = gui.KeyDialog(w)
k.show()
shot("key", k)
k.close()
# licensed look (simulated license, nothing is activated)
lic._cached[:] = [lic.License("NWTB-DEMO0-DEMO0-DEMO0-DEMO0", "Cotton")]
w.apply_branding()
w.tabs.setCurrentIndex(0)
shot("licensed")
lic._cached.clear()
w.close()
