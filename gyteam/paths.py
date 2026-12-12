"""Per-user data locations that work on Linux, Windows and macOS (stdlib only)."""
import os
import sys
from pathlib import Path

APP = "guildyapper-team-builder"


def _base(kind: str) -> Path:
    home = Path.home()
    if sys.platform.startswith("win"):
        root = os.environ.get("LOCALAPPDATA" if kind == "cache" else "APPDATA")
        return Path(root) if root else home / "AppData" / ("Local" if kind == "cache" else "Roaming")
    if sys.platform == "darwin":
        return home / "Library" / ("Caches" if kind == "cache" else "Application Support")
    env = {"cache": "XDG_CACHE_HOME", "config": "XDG_CONFIG_HOME", "data": "XDG_DATA_HOME"}[kind]
    default = {"cache": ".cache", "config": ".config", "data": ".local/share"}[kind]
    return Path(os.environ.get(env) or home / default)


def cache_dir() -> Path:
    p = _base("cache") / APP
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_dir() -> Path:
    p = _base("config") / APP
    p.mkdir(parents=True, exist_ok=True)
    return p


def icon_dir() -> Path:
    p = cache_dir() / "icons"
    p.mkdir(parents=True, exist_ok=True)
    return p


def downloads_dir() -> Path:
    if not sys.platform.startswith("win"):
        # honour XDG user-dirs on Linux
        cfg = _base("config") / "user-dirs.dirs"
        try:
            for line in cfg.read_text().splitlines():
                if line.startswith("XDG_DOWNLOAD_DIR="):
                    val = line.split("=", 1)[1].strip().strip('"').replace("$HOME", str(Path.home()))
                    return Path(val)
        except OSError:
            pass
    return Path.home() / "Downloads"
