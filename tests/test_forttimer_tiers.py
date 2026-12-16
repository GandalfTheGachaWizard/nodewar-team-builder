"""Fort timers on every tier: synthetic world-map frames for T1, T2 (Valencia, Edania) and Unlimited.

Each frame is drawn like the game's map: white node-name labels over their node icons (used as landmarks),
orange "[Guild]'s [Group Node Fort]" labels over three fort sites with a white "12 m 30 s" / "?" above.
The reader has to find the forts, read the timers and match every fort to the right site of that tier.

    python3 tests/test_forttimer_tiers.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gyteam.forttimer import reader as R  # noqa: E402

W, H = 2560, 1440
FONT = next((f for f in ("/usr/share/fonts/TTF/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                         "C:/Windows/Fonts/arial.ttf") if Path(f).exists()), None)
# colours measured on real war screenshots (3440x1440): label text a saturated orange, the timer pure
# white, node names beige (never white: the timer locator relies on that)
ORANGE, WHITE, BEIGE = (255, 172, 20), (255, 251, 236), (237, 206, 171)


def font(px):
    return ImageFont.truetype(FONT, px) if FONT else ImageFont.load_default()


def text(d, xy, s, f, fill, anchor="mm"):
    x, y = xy
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1)):
        d.text((x + dx, y + dy), s, font=f, fill=(0, 0, 0), anchor=anchor)
    d.text((x, y), s, font=f, fill=fill, anchor=anchor)


def frame(territory: str, forts: dict[str, int | None], at: dict | None = None, landmarks: int = 14):
    """forts = {site: seconds or None for '?'}; at = {site: node the fort icon is drawn on instead}
    (forts that sit away from their node); landmarks = how many node names to draw.
    Returns a BGR frame of that territory's map."""
    at = at or {}
    nodes = R.load_nodes()
    fd = R.load_forts()
    group = next(g for g, ts in fd["groups"].items() if territory in ts)
    sites = fd["territories"][territory]
    xs = [nodes[s][0] for s in sites]
    zs = [nodes[s][1] for s in sites]
    span = max(max(xs) - min(xs), (max(zs) - min(zs)) * W / H, 1)
    a = 0.80 * W / span                                   # px per world unit, same on both axes
    cx, cz = (max(xs) + min(xs)) / 2, (max(zs) + min(zs)) / 2

    def scr(x, z):
        return W / 2 + a * (x - cx), H / 2 - a * (z - cz)

    rng = np.random.default_rng(len(territory))
    img = Image.fromarray((rng.normal(38, 6, (H, W, 3)).clip(0, 255)).astype(np.uint8))
    d = ImageDraw.Draw(img)
    f_node, f_fort, f_tim = font(17), font(17), font(18)
    lh = 17
    placed = []

    def free(x, y, r=150):
        return 40 < x < W - 40 and 80 < y < H - 40 and all(math.hypot(x - px, y - py) > r for px, py in placed)

    # fort labels + timers first (they must not be covered)
    for s, sec in forts.items():
        x, y = scr(*nodes[at.get(s, s)])
        d.ellipse((x - 6, y - 6, x + 6, y + 6), fill=(190, 150, 80))
        ly = y - 2 * lh                                   # label ~2 label heights above the fort icon
        text(d, (x, ly), f"[Cotton]'s [{group} Node Fort]", f_fort, ORANGE)
        text(d, (x, ly - 1.6 * lh), "?" if sec is None else f"{sec // 60} m {sec % 60} s", f_tim, WHITE)
        placed.append((x, y))
    # node-name landmarks (the other fort sites + ordinary nodes), well spaced
    cand = sorted(nodes.items(), key=lambda kv: (kv[0] not in sites, math.hypot(*np.subtract(kv[1], (cx, cz)))))
    n = 0
    for name, (x0, z0) in cand:
        if name in forts or name in at.values():
            continue
        x, y = scr(x0, z0)
        if not free(x, y):
            continue
        d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(200, 200, 200))
        text(d, (x, y - 1.7 * lh), name, f_node, BEIGE)
        placed.append((x, y))
        n += 1
        if n >= landmarks:
            break
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR), group


CASES = [
    ("Balenos", {"Wolf Hills": 750, "Cron Castle": 245, "Altar of Agris": None}),
    ("Calpheon", {"Trina Fort": 750, "Quint Hill": 1210, "Hexe Sanctuary": None}),
    ("Ulukita", {"Tungrad Ruins": 750, "Atessahra": 95, "City of the Dead": None}),
    ("Valencia", {"Valencia Castle": 600, "Ancado Coast": 1501, "Altas Farmland": None}),
    ("Valencia", {"Kmach Canyon": 610, "Roud Sulfur Mine": 1320, "Ivory Wasteland": None}),   # occupation sites
    ("Edania", {"Neftak Outpost": 1200, "Great Red Spot": 755, "Escar Mountains": None},
     {"Great Red Spot": "Litovan Mountains"}),       # a fort drawn 65k units from its node (seen in game)
]


def run(save: Path | None = None) -> bool:
    ok = True
    for terr, forts, *rest in CASES:
        img, group = frame(terr, forts, *rest)
        if save:
            cv2.imwrite(str(save / f"synthetic_{terr.lower()}.png"), img)
        for chosen in (None, group):                        # tier Auto, then picked by hand
            res = R.read_frame(img, chosen)
            got = {f.site: (None if f.unknown else f.timer_s) for f in res.forts}
            bad = {s: (v, got.get(s, "missing")) for s, v in forts.items() if got.get(s, "missing") != v}
            wrong_terr = [f.site for f in res.forts if f.territory != terr]
            good = not bad and not wrong_terr and len(res.forts) == len(forts)
            ok &= good
            print(f"{'ok  ' if good else 'FAIL'} {terr:<9} tier={'auto' if chosen is None else chosen:<17} "
                  f"forts={len(res.forts)} landmarks={len(res.landmarks)} "
                  f"map={'fitted' if res.transform else 'fallback'}" + (f" bad={bad} other={wrong_terr}"
                                                                        if not good else ""))
    # one readable node name: the zoom of the scan before is reused
    terr, forts = "Edania", {"Neftak Outpost": 900, "Great White Spot": 300}
    img, group = frame(terr, forts, landmarks=1)
    res = R.read_frame(img, group)
    got = {f.site: f.timer_s for f in res.forts}
    good = got == forts
    ok &= good
    print(f"{'ok  ' if good else 'FAIL'} {terr:<9} one landmark + remembered zoom: forts={got} "
          f"landmarks={len(res.landmarks)} map={'fitted' if res.transform else 'fallback'}")
    return ok


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    sys.exit(0 if run(out) else 1)
