"""Screenshot of the Black Desert window. Read-only: no input, no memory, no game files.

* Windows: finds the game window (title "Black Desert…") and grabs its client area with Pillow
  (needs Borderless/Windowed mode; exclusive fullscreen gives a black frame).
* Linux / Hyprland: `hyprctl clients` + `grim`; external commands are allow-listed in _run.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

IS_WIN = sys.platform.startswith("win")
ALLOWED = {
    ("hyprctl", "clients"), ("hyprctl", "monitors"), ("grim", None), ("notify-send", None),
}
GAME_CLASSES = ("steam_app_582660", "blackdesert64.exe", "blackdesert")
BROWSERS = ("firefox", "chrom", "brave", "vivaldi", "opera", "edge", "librewolf", "zen", "discord")
APP_CLASS = "guildyapper-team-builder"


class CaptureError(RuntimeError):
    pass


def _norm(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum() or ch == "_")


def is_game_title(title: str) -> bool:
    t = (title or "").strip().lower()
    return t.startswith("black desert") and "launcher" not in t and not any(b in t for b in BROWSERS)


# ----------------------------------------------------------------------------------- Windows

def _win_find_game():
    """-> (hwnd, title, (x, y, w, h) of the client area in screen pixels) or None."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
            return True
        n = u.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(hwnd, buf, n + 1)
        if is_game_title(buf.value):
            found.append((hwnd, buf.value))
        return True

    u.EnumWindows(cb, 0)
    for hwnd, title in found:
        rc = wintypes.RECT()
        if not u.GetClientRect(hwnd, ctypes.byref(rc)):
            continue
        pt = wintypes.POINT(0, 0)
        u.ClientToScreen(hwnd, ctypes.byref(pt))
        w, h = rc.right - rc.left, rc.bottom - rc.top
        if w > 200 and h > 200:
            return hwnd, title, (pt.x, pt.y, w, h)
    return None


def _win_capture():
    from PIL import ImageGrab
    win = _win_find_game()
    if win is None:
        raise CaptureError("Black Desert window not found (is the game running and not minimised?)")
    _, title, (x, y, w, h) = win
    t0 = time.time()
    shot = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    t1 = time.time()
    img = cv2.cvtColor(np.asarray(shot.convert("RGB")), cv2.COLOR_RGB2BGR)
    if float(img.mean()) < 3:
        raise CaptureError("The screenshot was black: set the game to Borderless (or Windowed) mode "
                           "in Options → Graphics → Screen mode")
    return img, f"{title} {w}x{h}", (t0 + t1) / 2


# ----------------------------------------------------------------------------------- Hyprland

def _env():
    env = dict(os.environ)
    if not env.get("HYPRLAND_INSTANCE_SIGNATURE"):
        rt = Path(env.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "hypr"
        if rt.is_dir():
            dirs = sorted(rt.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
            if dirs:
                env["HYPRLAND_INSTANCE_SIGNATURE"] = dirs[0].name
    if not env.get("WAYLAND_DISPLAY"):
        rt = Path(env.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
        socks = sorted(p.name for p in rt.glob("wayland-*") if not p.name.endswith(".lock"))
        if socks:
            env["WAYLAND_DISPLAY"] = socks[0]
    return env


def _run(cmd: list[str], timeout=15) -> bytes:
    exe = os.path.basename(cmd[0])
    sub = cmd[1] if exe == "hyprctl" and len(cmd) > 1 else None
    if (exe, sub) not in ALLOWED:
        raise PermissionError(f"command not allowed: {cmd[:2]}")
    path = shutil.which(cmd[0])
    if not path:
        raise CaptureError(f"{cmd[0]} not found (live capture on Linux needs Hyprland + grim; "
                           "use Scan screenshot… instead)")
    r = subprocess.run([path] + cmd[1:], capture_output=True, timeout=timeout, env=_env())
    if r.returncode != 0:
        raise CaptureError(f"{exe} failed: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def is_game_window(c: dict) -> bool:
    cls = _norm(c.get("class", "")) + " " + _norm(c.get("initialClass", ""))
    title = (c.get("title") or "").strip().lower()
    if any(b in cls for b in BROWSERS) or "launcher" in title:
        return False
    if any(g in cls for g in GAME_CLASSES):
        return True
    # Proton windows: generic class, game name in the title
    return cls.strip().startswith(("steam_proton", "steam_app")) and title.startswith("black desert")


def find_game_window():
    clients = json.loads(_run(["hyprctl", "clients", "-j"]))
    cands = [c for c in clients
             if c.get("mapped", True) and not c.get("hidden") and is_game_window(c)]
    if not cands:
        return None
    cands.sort(key=lambda c: c.get("focusHistoryID", 99))
    return cands[0]


def grim_region(x: int, y: int, w: int, h: int) -> np.ndarray:
    png = _run(["grim", "-g", f"{x},{y} {w}x{h}", "-t", "png", "-l", "0", "-"], timeout=20)
    img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise CaptureError("grim returned no image")
    return img


# ----------------------------------------------------------------------------------- API

def capture_game() -> tuple[np.ndarray, str, float]:
    """-> (BGR image of the game window, description, capture time = midpoint of the grab)."""
    if IS_WIN:
        return _win_capture()
    win = find_game_window()
    if win is None:
        raise CaptureError("Black Desert window not found (is the game running?)")
    (x, y), (w, h) = win["at"], win["size"]
    t0 = time.time()
    img = grim_region(x, y, w, h)
    t1 = time.time()
    return img, f"{win.get('title', '?')} {w}x{h}", (t0 + t1) / 2


STILL_FRACTION = 0.004     # share of pixels that may change between two grabs and still count as "map still"


def moved(a: np.ndarray, b: np.ndarray) -> float:
    """Share of pixels that changed between two frames (downscaled grey, small changes ignored)."""
    if a.shape != b.shape:
        return 1.0
    w = 480
    h = max(1, int(a.shape[0] * w / a.shape[1]))
    ga = cv2.resize(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), (w, h), interpolation=cv2.INTER_AREA)
    gb = cv2.resize(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY), (w, h), interpolation=cv2.INTER_AREA)
    return float((cv2.absdiff(ga, gb) > 24).mean())


def capture_still(on_moving=None, max_s: float = 4.0, gap: float = 0.12):
    """Grab until two frames in a row match, so a map that is still panning, zooming or fading its
    labels in is never read. -> (image, description, capture time, settled). on_moving() is called
    each time the map was still moving."""
    img, desc, t = capture_game()
    t0 = time.time()
    while True:
        time.sleep(gap)
        img2, desc, t2 = capture_game()
        if moved(img, img2) <= STILL_FRACTION:
            return img2, desc, t2, True
        if on_moving:
            on_moving()
        img, t = img2, t2
        if time.time() - t0 > max_s:
            return img2, desc, t2, False


def window_overlaps_game(app_class: str = APP_CLASS) -> bool:
    """True when our app window is visible on top of a non-fullscreen game window (Hyprland only)."""
    if IS_WIN:
        return False
    clients = json.loads(_run(["hyprctl", "clients", "-j"]))
    game = next((c for c in clients if is_game_window(c)), None)
    me = next((c for c in clients if _norm(c.get("class", "")) == _norm(app_class)), None)
    if not game or not me or game.get("fullscreen"):
        return False
    if game.get("workspace", {}).get("id") != me.get("workspace", {}).get("id"):
        return False
    (gx, gy), (gw, gh) = game["at"], game["size"]
    (mx, my), (mw, mh) = me["at"], me["size"]
    return mx < gx + gw and gx < mx + mw and my < gy + gh and gy < my + mh


def game_monitor() -> str:
    if IS_WIN:
        return ""
    try:
        w = find_game_window()
        if not w:
            return ""
        mons = json.loads(_run(["hyprctl", "monitors", "-j"]))
        return next((m["name"] for m in mons if m["id"] == w.get("monitor")), "")
    except Exception:
        return ""


def notify(title: str, body: str = ""):
    if IS_WIN:
        return
    try:
        _run(["notify-send", "-a", "Fort timers", title, body], timeout=5)
    except Exception:
        pass
