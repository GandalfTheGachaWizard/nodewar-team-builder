"""wlr-layer-shell placement for the overlay (via LayerShellQt, called with ctypes).

Must be enabled BEFORE QApplication is created (enable_layer_shell) and applied
to the window before it is first shown (attach). Falls back to an ordinary
frameless always-on-top window when the library or a Wayland session is missing.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import sys

ANCHOR_TOP, ANCHOR_BOTTOM, ANCHOR_LEFT, ANCHOR_RIGHT = 1, 2, 4, 8
LAYER_OVERLAY = 3
KEYBOARD_NONE = 0

_lib = None


def _load():
    global _lib
    if _lib is not None:
        return _lib or None
    _lib = False
    if sys.platform != "linux" or not os.environ.get("WAYLAND_DISPLAY"):
        return None
    for name in ("libLayerShellQtInterface.so.6", ctypes.util.find_library("LayerShellQtInterface")):
        if not name:
            continue
        try:
            _lib = ctypes.CDLL(name)
            break
        except OSError:
            continue
    return _lib or None


def enable_layer_shell() -> bool:
    """Call before QApplication(). Returns True if layer-shell will be used."""
    if os.environ.get("NWTIMER_NO_LAYERSHELL"):
        return False
    if not _load():
        return False
    os.environ["QT_WAYLAND_SHELL_INTEGRATION"] = "layer-shell"
    return True


class _Margins(ctypes.Structure):
    _fields_ = [("left", ctypes.c_int), ("top", ctypes.c_int),
                ("right", ctypes.c_int), ("bottom", ctypes.c_int)]


class LayerWindow:
    def __init__(self, qwindow):
        from PyQt6 import sip
        lib = _load()
        get = lib._ZN12LayerShellQt6Window3getEP7QWindow
        get.restype = ctypes.c_void_p
        get.argtypes = [ctypes.c_void_p]
        self.ptr = get(ctypes.c_void_p(sip.unwrapinstance(qwindow)))
        if not self.ptr:
            raise RuntimeError("LayerShellQt::Window::get failed")
        self.lib = lib

    def _call(self, sym, *args):
        f = getattr(self.lib, sym)
        f.restype = None
        f(ctypes.c_void_p(self.ptr), *args)

    def set_layer(self, layer):
        self._call("_ZN12LayerShellQt6Window8setLayerENS0_5LayerE", ctypes.c_int(layer))

    def set_anchors(self, anchors):
        self._call("_ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE", ctypes.c_int(anchors))

    def set_keyboard(self, mode):
        self._call("_ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE",
                   ctypes.c_int(mode))

    def set_exclusive_zone(self, z):
        self._call("_ZN12LayerShellQt6Window16setExclusiveZoneEi", ctypes.c_int(z))

    def set_margins(self, left, top, right, bottom):
        m = _Margins(int(left), int(top), int(right), int(bottom))
        self._call("_ZN12LayerShellQt6Window10setMarginsERK8QMargins", ctypes.byref(m))


def attach(widget, corner: str, mx: int, my: int) -> LayerWindow | None:
    """Turn `widget` into an overlay-layer surface anchored to `corner`."""
    if os.environ.get("QT_WAYLAND_SHELL_INTEGRATION") != "layer-shell":
        return None
    widget.winId()  # create the native window
    lw = LayerWindow(widget.windowHandle())
    lw.set_layer(LAYER_OVERLAY)
    lw.set_keyboard(KEYBOARD_NONE)
    lw.set_exclusive_zone(-1)
    place(lw, corner, mx, my)
    return lw


def place(lw: LayerWindow, corner: str, mx: int, my: int):
    v = ANCHOR_TOP if corner.startswith("top") else ANCHOR_BOTTOM
    h = ANCHOR_LEFT if corner.endswith("left") else ANCHOR_RIGHT
    lw.set_anchors(v | h)
    lw.set_margins(mx if h == ANCHOR_LEFT else 0, my if v == ANCHOR_TOP else 0,
                   mx if h == ANCHOR_RIGHT else 0, my if v == ANCHOR_BOTTOM else 0)
