"""Node-war signups: read a signup-bot screenshot (OCR) or pasted text and match names to the roster.

Understands the usual Discord signup-bot embed layout:
    Undecided (23)              -> comma separated names      -> "undecided"
    Can't (18)                  -> comma separated names      -> "cant"
    Waiting / Tentative / Late  -> comma separated names      -> "tentative"
    Available (31)              -> applied, on the wait list  -> "signed" (manual-signup bot; "Kael (2)"
                                   = wait-list streak, ignored)
    Defense · 3/5 · GS 749      -> party header, then lines like
    Cot Ashmark… 582 [Shai]  -> "<guild tag> <name> <gs> [class]" -> "signed"
OCR needs the `tesseract` binary (Arch: tesseract + tesseract-data-eng); Pillow is used for
pre-processing when present.
"""
from __future__ import annotations

import difflib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

SIGNED, TENTATIVE, UNDECIDED, CANT = "signed", "tentative", "undecided", "cant"
STATUSES = [SIGNED, TENTATIVE, UNDECIDED, CANT]
LABELS = {SIGNED: "Signed up", TENTATIVE: "Tentative", UNDECIDED: "Undecided", CANT: "Can't",
          None: "—"}

_SECTION = [
    (re.compile(r"^\W*(undecided|no\s*response|not\s*signed)\b", re.I), UNDECIDED),
    (re.compile(r"^\W*(can['’`´]?t|cant|cannot|declined?|absent|no)\b\W*\(", re.I), CANT),
    # "Waiting" / "Available" = signed up, not yet placed in a party (wait list; manual signups)
    (re.compile(r"^\W*(waiting|wait\s*list|waitlist|reserve|bench|available|applied|applicants?)\b", re.I),
     SIGNED),
    (re.compile(r"^\W*(tentative|maybe|late)\b", re.I), TENTATIVE),
    (re.compile(r"^\W*(accepted|signed|attending|yes)\b\W*\(", re.I), SIGNED),
]
# "Main · 22/20 · GS 874", "Flex - 4/5 - GS 860"
_PARTY = re.compile(r"^\W*[\w ]{2,20}?\s*[-·.•:|]\s*\d+\s*/\s*\d+", re.I)
# "Cot Ashmark 888 [Maehwa]" / "Ashmark 888 [ Maehwa]"; OCR may turn [ into ( or €
_MEMBER = re.compile(r"^\W*(?:(\S{1,6})\s+)?(\S{2,})\s+(\d{3,4})\b")
# the post's header (Time:, Roster: 0 / 25, Signups: …) and the colour legend at the bottom: not names
_SKIP = re.compile(r"^\W*(time|type|status|roster|signups?|avg\s*gs|date)\s*:|waitlist\s*streak|\bLead\b.*\bBSR\b",
                   re.I)
_STREAK = re.compile(r"\s*\(\s*\d+\s*\)\s*$")     # "Kaelveil (2)": wait-list streak after the name
_TRUNC = re.compile(r"(\.\.+|…)$")


def find_tesseract() -> str | None:
    """Bundled copy (portable Windows exe), then PATH, then the usual Windows install folders."""
    cands = []
    if getattr(sys, "frozen", False):
        cands.append(Path(getattr(sys, "_MEIPASS", "")) / "tesseract" / "tesseract.exe")
    found = shutil.which("tesseract")
    if found:
        cands.append(Path(found))
    if sys.platform.startswith("win"):
        for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            if os.environ.get(env):
                cands.append(Path(os.environ[env]) / "Tesseract-OCR" / "tesseract.exe")
                cands.append(Path(os.environ[env]) / "Programs" / "Tesseract-OCR" / "tesseract.exe")
    return next((str(c) for c in cands if c.is_file()), None)


def tesseract_ok() -> bool:
    return find_tesseract() is not None


def ocr_image(path: str | Path) -> str:
    """OCR an image; dark (Discord) screenshots are inverted and upscaled first."""
    exe = find_tesseract()
    if not exe:
        raise RuntimeError("Tesseract OCR is not installed (Windows: use the portable exe, it includes it; "
                           "Arch: sudo pacman -S tesseract tesseract-data-eng). Pasting the list as text works.")
    src = Path(path)
    with tempfile.TemporaryDirectory() as td:
        prep = Path(td) / "prep.png"
        try:
            from PIL import Image, ImageOps, ImageStat
            im = Image.open(src).convert("L")
            if ImageStat.Stat(im).mean[0] < 128:
                im = ImageOps.invert(im)
            scale = 3 if im.width < 1200 else 2
            im = im.resize((im.width * scale, im.height * scale), Image.LANCZOS)
            im.save(prep)
        except ImportError:
            prep = src
        env = dict(os.environ)
        bundled = Path(exe).parent / "tessdata"
        if bundled.is_dir():
            env["TESSDATA_PREFIX"] = str(bundled)
        flags = 0x08000000 if sys.platform.startswith("win") else 0    # CREATE_NO_WINDOW
        r = subprocess.run([exe, str(prep), "-", "--psm", "6"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60, env=env, creationflags=flags)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "tesseract failed")
    return r.stdout


def _norm(s: str) -> str:
    s = s.lower().strip()
    s = s.translate(str.maketrans({"0": "o", "®": "o", "©": "o", "1": "i", "l": "i", "|": "i",
                                   "!": "i", "$": "s", "§": "s"}))
    return re.sub(r"[^a-z0-9_]", "", s)


@dataclass
class Parsed:
    status: dict[str, str] = field(default_factory=dict)     # roster name -> status
    party: dict[str, str] = field(default_factory=dict)      # roster name -> party header (Defense…)
    unmatched: list[tuple[str, str]] = field(default_factory=list)   # (raw token, status)
    tags: list[str] = field(default_factory=list)            # guild tags before party names ("Cot")


class Matcher:
    def __init__(self, roster: list[str]):
        self.roster = roster
        self.by_norm = {}
        for n in roster:
            self.by_norm.setdefault(_norm(n), n)

    def match(self, token: str) -> str | None:
        token = token.strip().strip(",;:*_~`'\"()[]")
        if len(token) < 2:
            return None
        trunc = bool(_TRUNC.search(token))
        t = _norm(_TRUNC.sub("", token))
        if not t:
            return None
        if not trunc and t in self.by_norm:
            return self.by_norm[t]
        if trunc or len(t) >= 5:
            pre = [n for k, n in self.by_norm.items() if k.startswith(t)]
            if len(pre) == 1 and (trunc or t in self.by_norm or len(t) >= 6):
                return pre[0]
        if t in self.by_norm:
            return self.by_norm[t]
        best = difflib.get_close_matches(t, list(self.by_norm), n=2, cutoff=0.75)
        if best:
            return self.by_norm[best[0]]
        return None


def parse(text: str, roster: list[str]) -> Parsed:
    m = Matcher(roster)
    out = Parsed()
    section: str | None = None
    party: str | None = None

    def put(token: str, status: str):
        token = _STREAK.sub("", token.strip())
        name = m.match(token)
        if name and status == SIGNED and party:
            out.party[name] = party
        if not name:
            if re.search(r"[A-Za-z]{2}", token):
                out.unmatched.append((token.strip(), status))
            return
        # a real signup beats an "undecided" listing from another line
        cur = out.status.get(name)
        if cur is None or STATUSES.index(status) < STATUSES.index(cur):
            out.status[name] = status

    for raw in text.splitlines():
        line = raw.strip()
        if not line or _SKIP.search(line):
            continue
        hit = next((st for rx, st in _SECTION if rx.search(line)), None)
        if hit:
            section, party = hit, None
            rest = re.sub(r"^.*?\(\s*\d+\s*\)\s*:?", "", line, count=1) if "(" in line else ""
            for tok in rest.split(","):
                if tok.strip():
                    put(tok, section)
            continue
        if _PARTY.search(line) and "," not in line:
            section = SIGNED
            party = re.split(r"\s*[-·.•:|]\s*\d", line.strip(" *_#>"), maxsplit=1)[0].strip().capitalize()
            continue
        mm = _MEMBER.match(line)
        if mm and section in (SIGNED, None) and "," not in line:
            name = mm.group(2)
            if mm.group(1):
                out.tags.append(mm.group(1))
            put(name, SIGNED)
            continue
        if section in (UNDECIDED, CANT, TENTATIVE) or "," in line:
            # comma lists are names only; a wait-list section stays SIGNED
            for tok in line.split(","):
                if tok.strip():
                    put(tok, section or UNDECIDED)
        elif section == SIGNED:
            # plain name list under a party header
            tok = line.split()[0]
            put(tok, SIGNED)
    return out
