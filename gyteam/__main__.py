"""Entry point: GUI by default, `--cli` for a headless team printout."""
import argparse
import sys
from datetime import date


def _cli_check(source: str, check, *args):
    """Licensed: other guilds are blocked. Cotton mode: other guilds need the phrase."""
    from . import license as lic
    cur = lic.current()
    if cur:
        if (g := check(*args, home=cur.guild)):
            sys.exit(f"Blocked: this key is registered to {cur.guild}; this {source} is from {g}.")
        return
    if (g := check(*args)):
        _cli_gate(source, g)


def _cli_gate(source: str, guild: str):
    from .guildcheck import HOME, PHRASE
    from .license import KOFI_URL, PRICE
    print(f"(Pay {PRICE} at {KOFI_URL} for a key that removes this.)", file=sys.stderr)
    print(f"This {source} is from {guild}, not {HOME}. Type exactly: {PHRASE}", file=sys.stderr)
    while True:
        try:
            if input("> ").strip() == PHRASE:
                return
        except EOFError:
            sys.exit("Locked: not Cotton data.")


def cli(args):
    from . import guildyapper as gy
    from .builder import Settings, build, discord_text
    from .roster import load_csv, latest_roster_csv

    path = args.csv or latest_roster_csv()
    if not path:
        sys.exit("No roster CSV given and none found in Downloads.")
    data = gy.load_cached(args.region, args.range)
    if args.update or gy.cache_age_s(data) > gy.MAX_AGE_S:
        try:
            data = gy.update(args.region, args.range, progress=lambda m: print("·", m, file=sys.stderr))
        except Exception as e:
            print(f"update failed ({e}); using cache", file=sys.stderr)
    meta = gy.MetaModel(data, args.tier)
    st = Settings(tier=args.tier, size=args.size or (30 if args.tier == 1 else 50),
                  war_date=date.fromisoformat(args.date) if args.date else date.today())
    st.comp_weight = args.comp
    for n in args.away or []:
        st.overrides[n] = "Away"
    players = load_csv(path)
    from .guildcheck import csv_foreign, signups_foreign
    _cli_check("roster CSV", csv_foreign, players)
    if args.signups:
        from . import signups as su
        src = args.signups
        text = open(src, encoding="utf-8").read() if src.lower().endswith(".txt") else su.ocr_image(src)
        parsed = su.parse(text, [p.name for p in players])
        _cli_check("signup list", signups_foreign, parsed)
        st.signups, st.parties = parsed.status, parsed.party
        print(f"signups: {sum(v == su.SIGNED for v in parsed.status.values())} signed, "
              f"{sum(v == su.CANT for v in parsed.status.values())} can't; unmatched: "
              + (", ".join(n for n, _ in parsed.unmatched) or "none"), file=sys.stderr)
    res = build(players, meta, st)
    for w in res.warnings:
        print("!", w)
    print(discord_text(res, st))
    if st.signups and len(res.team) < st.size:
        from .builder import recommend_invites
        print(f"\nRecommended invites ({st.size - len(res.team)} open, availability ignored):")
        for i, rc in enumerate(recommend_invites(res, st), 1):
            print(f"  {'' if rc.pick else 'alt '}{i:2}. {rc.s.p.name:18} {rc.s.p.class_spec:24} "
                  f"+{rc.gain*100:.0f}  {rc.why}")
    if args.subs:
        print("\nSubstitution plan:")
        for name, subs in res.sub_plan.items():
            print(f"  {name:18} -> " + "; ".join(f"{x.s.p.name} ({x.reason})" for x in subs))


def selftest(args):
    """Write a JSON report (used by the Windows build to check the frozen exe works)."""
    import json
    rep = {}
    try:
        from . import license as lic, signups as su
        from .roster import load_csv
        from .builder import Settings, build
        from . import guildyapper as gy
        rep["integrity"] = lic.integrity_problems()
        rep["tesseract"] = su.find_tesseract()
        if args.signups:
            rep["ocr_chars"] = len(su.ocr_image(args.signups))
        if args.csv:
            players = load_csv(args.csv)
            res = build(players, gy.MetaModel(gy.load_cached("EU", "30d"), 1), Settings(tier=1, size=30))
            rep["team"] = len(res.team)
        from PyQt6.QtWidgets import QApplication
        rep["qt"] = QApplication is not None
        rep["ok"] = not rep["integrity"]
    except Exception as e:      # report, don't crash
        rep["ok"], rep["error"] = False, f"{type(e).__name__}: {e}"
    with open(args.selftest, "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1)


def main():
    ap = argparse.ArgumentParser(prog="gyteam", description="GuildYapper node war team builder")
    ap.add_argument("csv", nargs="?", help="GuildYapper roster CSV export")
    ap.add_argument("--cli", action="store_true", help="print the team instead of opening the GUI")
    ap.add_argument("--tier", type=int, choices=(1, 2), default=1)
    ap.add_argument("--size", type=int)
    ap.add_argument("--date", help="war date YYYY-MM-DD (default today)")
    ap.add_argument("--region", default="EU", choices=["EU", "NA", "GLOBAL"])
    ap.add_argument("--range", default="30d", choices=["14d", "30d", "90d", "180d", "all"])
    ap.add_argument("--away", nargs="*", help="family names that are away")
    ap.add_argument("--subs", action="store_true", help="also print the substitution plan")
    ap.add_argument("--signups", help="signup screenshot (OCR) or .txt; only signed-up players are used")
    ap.add_argument("--comp", type=float, default=0.6, help="role-balance strength 0..1 (default 0.6)")
    ap.add_argument("--update", action="store_true", help="force a GuildYapper data refresh")
    ap.add_argument("--selftest", metavar="OUT.json", help=argparse.SUPPRESS)   # build check for the exe
    args = ap.parse_args()
    if args.selftest:
        return selftest(args)
    from .license import integrity_problems
    if args.cli and (problems := integrity_problems()):
        sys.exit("This copy was modified and won't run: " + "; ".join(problems[:8]))
    if args.cli:
        cli(args)
    else:
        from .gui import run
        run(args.csv)


if __name__ == "__main__":
    main()
