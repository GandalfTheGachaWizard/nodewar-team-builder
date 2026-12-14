"""Fort timers on other screen sizes / aspect ratios (16:9, 16:10, 21:9, 32:9, 4K, 4:3), with the UI text
scaled like the game does. Synthetic frames from test_forttimer_tiers.

    python3 tests/test_forttimer_sizes.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_forttimer_tiers as T  # noqa: E402
from gyteam.forttimer import reader as R  # noqa: E402

orig_font = T.font
SIZES = [("16:9 1080p", 1920, 1080, 0.75), ("16:10", 1920, 1200, 0.8), ("16:9 1440p", 2560, 1440, 1.0),
         ("21:9 1080p", 2560, 1080, 0.75), ("21:9 1440p", 3440, 1440, 1.0), ("32:9", 5120, 1440, 1.0),
         ("16:9 4K", 3840, 2160, 1.5), ("4:3", 1600, 1200, 0.8)]
CASES = [("Balenos", {"Wolf Hills": 750, "Cron Castle": 245, "Altar of Agris": None}),
         ("Edania", {"Neftak Outpost": 1200, "Great Red Spot": 755, "Escar Mountains": None})]
allok = True
for name, w, h, k in SIZES:
    T.W, T.H = w, h
    T.font = lambda px, k=k: orig_font(max(9, round(px * k)))
    res_line = []
    for terr, forts in CASES:
        img, group = T.frame(terr, forts)
        res = R.read_frame(img, None)
        got = {f.site: (None if f.unknown else f.timer_s) for f in res.forts}
        ok = got == forts
        allok &= ok
        res_line.append(f"{terr} {'ok' if ok else 'FAIL ' + str(got)}")
    print(f"{name:<11} {w}x{h} text x{k}: " + " | ".join(res_line), flush=True)
print("ALL OK" if allok else "SOME FAILED")
sys.exit(0 if allok else 1)
