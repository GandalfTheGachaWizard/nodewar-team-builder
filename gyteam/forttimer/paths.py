"""Where the fort timer keeps its settings and board: <team builder config dir>/forttimer.

The first run copies settings/forts.json from the standalone nwtimer app (~/.config/nwtimer) if present.
"""
import shutil
from pathlib import Path

from ..paths import config_dir as _app_config

_migrated = False


def config_dir() -> Path:
    global _migrated
    p = _app_config() / "forttimer"
    p.mkdir(parents=True, exist_ok=True)
    if not _migrated:
        _migrated = True
        old = Path.home() / ".config" / "nwtimer"
        for name in ("settings.json", "forts.json"):
            if (old / name).is_file() and not (p / name).exists():
                try:
                    shutil.copy2(old / name, p / name)
                except OSError:
                    pass
    return p


def state_dir() -> Path:
    return config_dir()
