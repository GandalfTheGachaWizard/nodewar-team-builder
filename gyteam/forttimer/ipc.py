"""Local command socket shared by the app window and a standalone overlay.

One process owns the socket. Commands (one line): ping, scan, clear, raise, quit.
`ping` answers "pong app" or "pong overlay" so a new process knows who owns it.
"""
from __future__ import annotations

import socket

from . import paths


def socket_path() -> str:
    return str(paths.state_dir() / "nwtimer.sock")


def ask(cmd: str, timeout: float = 2.0) -> str | None:
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect(socket_path())
        s.sendall(cmd.encode() + b"\n")
        data = s.recv(64)
        s.close()
        return data.decode(errors="ignore").strip()
    except (OSError, AttributeError):
        return None


def owner() -> str | None:
    """'app', 'overlay' or None."""
    r = ask("ping", 1.0)
    if r and r.startswith("pong"):
        return r.split()[-1]
    return None


def make_server(parent, role: str, handler):
    """Qt local server answering ping and passing other commands to handler(cmd)->str."""
    from PyQt6.QtNetwork import QLocalServer

    srv = QLocalServer(parent)
    QLocalServer.removeServer(socket_path())
    if not srv.listen(socket_path()):
        return None

    def on_conn():
        c = srv.nextPendingConnection()
        if c is None:
            return
        c.waitForReadyRead(500)
        cmd = bytes(c.readAll()).decode(errors="ignore").strip()
        reply = f"pong {role}" if cmd == "ping" else (handler(cmd) or "?")
        c.write(reply.encode() + b"\n")
        c.flush()
        c.waitForBytesWritten(500)
        c.disconnectFromServer()

    srv.newConnection.connect(on_conn)
    return srv
