"""License keys, guild binding and file seal.

* A key (bought at KOFI_URL) turns off the Cotton branding, theme and the THANK YOU COTTON! captcha.
  Only salted PBKDF2 hashes of the 30 keys are stored here, so keys can't be read or made from this file.
* An activated key is bound to one guild (the guild of the roster loaded when it was activated); data
  from any other guild is then blocked. The first activation on an install asks the activation server
  once; the server registers the key to that guild worldwide and returns
  a receipt signed with its Ed25519 key. Afterwards everything is checked offline: the receipt, this
  install's id and an HMAC with the key + machine id, so editing or copying license.json invalidates it.
* seal.json holds SHA-256 hashes of every app file, signed with an Ed25519 key that is NOT shipped.
  If any file (code, logos, roles.json) is edited, the app refuses to start.
Stdlib only (Ed25519 verification is the RFC 8032 reference algorithm).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path

from .paths import config_dir

KOFI_URL = "https://ko-fi.com/brando_da"
PRICE = "$10"
_HERE = Path(__file__).resolve().parent
_LICENSE = "license.json"
_RECEIPTS = "receipts.json"          # signed server receipts per key (so re-entering a key needs no ping)
_INSTALL = "install.json"
ACTIVATION_URL = os.environ.get("NWTB_ACTIVATION_URL", "https://cottonbdo.duckdns.org/nwtb")
_SERVER_PUBKEY = bytes.fromhex("31fa347036d5eb5cfee54a2952fb86a0dd53da0c672bdf3c746683fc3a895f95")
_PUBKEY = bytes.fromhex("39247cd86abb3b7056d09313bf1fbbb0d80670d40a56f6b5a7dda34f4a3a0cdb")
_SALT = b"nwtb-key-v1"
_KEY_HASHES = frozenset({
    "d372ad159c049c1f41bebbd96bfbe5ab2a26a48c7f48bf3a2e709bcc58fc52bb",
    "812c698e7291b78eb5140431a62cd015ce230065a8805ac56d0be2e644e126dc",
    "158798f00dc08bba2993d3938a404df8dba3a7ad30c3114c39d12b0d7fb81c9a",
    "533c6b8d18ed9bb298dd745d333835fcd50183ede00bd93e22bcf5c02fd8a3be",
    "e846ce3de64ca9a58c041c9605f5d50af1c5ad498f1cdce5a940de3761caca2c",
    "61318b6771e5931281e2b4a77bab6ea4a02db8027ce4de61633fa9909003cf30",
    "e5573db314836dfa80819d62e50422820286deac033ca4f0fa52660213348cb6",
    "3e3e5cc0738e74576ed83a280ce03e14baa9d617f51b804895099b82e8184c86",
    "d6a1aa4880ff97e30ed5e248f8c2d826e12e01c01d9be5035802447843bdc439",
    "bac19f96412a13af1da813548f57e79b8ef34fb1063eb14719a2ed3d394d3bbb",
    "66c6097c57bed711976c53b72d1f563442bf13e6531a9d061b0a43f3efb8ab2d",
    "af3bf436e62bded9f5d8b489adf58c81689b7a9ed5e1d8209df9da4b23f8605d",
    "fdf9bd5691d2630c69bff5859a4065b8905a62cdf832fbc156c1566e3d004aa6",
    "dd5a404b9d2dae9d9fa291ee507fa4d63977b7f464eabdedde895b4af88bc08b",
    "6883168b40491ca4fe95ecf75130b9210d470de320ebe7548dfe3e94831578c2",
    "b7cf13a3794b84f8a88ead1cf9b7eface2eb20c0bb489ca3644346c38a4de290",
    "d0eb2a35f27aa88cb7c7e6568a2186f844a2118baa188c80fd8d4c0e46fed4aa",
    "b6c4b7534d13032c36001e3a6e6d04d12a33de70a620b1d1135575e0623351a6",
    "a9dd7676a6944a4bb27c5205c8cb4e3bdc73684d9860b671cfc5712df3459333",
    "926c4ae76248a34de004d5be445b0212dca5b9a6a9c47e3c969d75e3b6ae1062",
    "2ee3c2217d4b73f9ed35fa23f028019141ce80f2b961c92d0e80e27961c9ec03",
    "6fc33d1d131db565388c9351ca84a9ea94faa8b3addb9bd9a146b9de681efe95",
    "74c81fcc62b07036b70b5b7002037bb4294a0cf8e753afbd64cb0abddca3f4e8",
    "475fc223fa1377ccd5f96d140a26eeae7f27eda13ebeb97d8a034a34e1239623",
    "fd982affdcc479229bb3168967bc90d117719c0d91421f9fef07ec2d38edef5b",
    "9abaf97c64a51e61f107a9fd32103f618733cc21dc09955ec1f819e139105789",
    "411aa0e6bdcae7a56c56f7ef1668c9bbfd2c6969689a45f4c6e4f475ec01fb1a",
    "ae22ebddca85b85728e62439b2dd88818cf409fde1d55f7a60cf9d31fed20fa4",
    "37474f3bedcd5e62029b23ac88a67ac0a55083e4113a21e88c50868322561c37",
    "5c1e1e9fbb8d1aa914d4e96015968059567e838fda7ebbd52ce9cf64a577ed4c",
})


# ------------------------------------------------------------------ Ed25519 verify (RFC 8032)
_p = 2 ** 255 - 19
_q = 2 ** 252 + 27742317777372353535851937790883648493
_d = -121665 * pow(121666, _p - 2, _p) % _p
_I = pow(2, (_p - 1) // 4, _p)


def _add(P, Q):
    A, B = (P[1] - P[0]) * (Q[1] - Q[0]) % _p, (P[1] + P[0]) * (Q[1] + Q[0]) % _p
    C, D = 2 * P[3] * Q[3] * _d % _p, 2 * P[2] * Q[2] % _p
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F, G * H, F * G, E * H)


def _mul(s, P):
    Q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            Q = _add(Q, P)
        P = _add(P, P)
        s >>= 1
    return Q


def _eq(P, Q):
    return (P[0] * Q[2] - Q[0] * P[2]) % _p == 0 and (P[1] * Q[2] - Q[1] * P[2]) % _p == 0


def _x(y, sign):
    if y >= _p:
        return None
    x2 = (y * y - 1) * pow(_d * y * y + 1, _p - 2, _p)
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (_p + 3) // 8, _p)
    if (x * x - x2) % _p:
        x = x * _I % _p
    if (x * x - x2) % _p:
        return None
    if (x & 1) != sign:
        x = _p - x
    return x


def _point(b: bytes):
    y = int.from_bytes(b, "little")
    sign, y = y >> 255, y & ((1 << 255) - 1)
    x = _x(y, sign)
    return None if x is None else (x, y, 1, x * y % _p)


_gy = 4 * pow(5, _p - 2, _p) % _p
_gx = _x(_gy, 0)
_G = (_gx, _gy, 1, _gx * _gy % _p)


def ed25519_verify(pub: bytes, msg: bytes, sig: bytes) -> bool:
    if len(pub) != 32 or len(sig) != 64:
        return False
    A, R = _point(pub), _point(sig[:32])
    s = int.from_bytes(sig[32:], "little")
    if not A or not R or s >= _q:
        return False
    h = int.from_bytes(hashlib.sha512(sig[:32] + pub + msg).digest(), "little") % _q
    return _eq(_mul(s, _G), _add(R, _mul(h, A)))


# ------------------------------------------------------------------ file seal
SEALED_SUFFIXES = {".py", ".png", ".svg", ".json"}
_TEXT = {".py", ".svg", ".json"}


def sealed_files(root: Path = _HERE) -> list[Path]:
    """Every app file, sub-packages included (forttimer/…)."""
    return sorted(p for p in root.rglob("*")
                  if p.is_file() and p.suffix in SEALED_SUFFIXES and p.name != "seal.json"
                  and "__pycache__" not in p.parts)


def seal_name(p: Path, root: Path = _HERE) -> str:
    return p.relative_to(root).as_posix()


def file_hash(p: Path) -> str:
    data = p.read_bytes()
    if p.suffix in _TEXT:                     # survive Windows line-ending conversion
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def seal_message(files: dict) -> bytes:
    return json.dumps(files, sort_keys=True, separators=(",", ":")).encode()


def integrity_problems() -> list[str]:
    """Empty when every app file matches the signed seal."""
    try:
        seal = json.loads((_HERE / "seal.json").read_text(encoding="utf-8"))
        files, sig = seal["files"], bytes.fromhex(seal["sig"])
    except (OSError, ValueError, KeyError, TypeError):
        return ["seal.json missing or damaged"]
    if not ed25519_verify(_PUBKEY, seal_message(files), sig):
        return ["seal.json signature invalid"]
    problems = []
    present = {seal_name(p): p for p in sealed_files()}
    for name, h in files.items():
        p = present.pop(name, None)
        if p is None:
            problems.append(f"{name} missing")
        elif file_hash(p) != h:
            problems.append(f"{name} modified")
    problems += [f"{n} added" for n in present]
    return problems


# ------------------------------------------------------------------ keys
def normalize_key(text: str) -> str:
    raw = re.sub(r"[^A-Z0-9]", "", text.upper())
    if raw.startswith("NWTB"):
        raw = raw[4:]
    return "NWTB-" + "-".join(raw[i:i + 5] for i in range(0, len(raw), 5)) if raw else ""


def key_valid(key: str) -> bool:
    k = normalize_key(key)
    return hashlib.pbkdf2_hmac("sha256", k.encode(), _SALT, 120_000).hex() in _KEY_HASHES


def machine_id() -> str:
    for f in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            v = Path(f).read_text().strip()
            if v:
                return v
        except OSError:
            pass
    if sys.platform.startswith("win"):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as k:
                return winreg.QueryValueEx(k, "MachineGuid")[0]
        except OSError:
            pass
    return f"{uuid.getnode():x}"


def install_id() -> str:
    f = config_dir() / _INSTALL
    try:
        v = json.loads(f.read_text(encoding="utf-8"))["install"]
        if re.fullmatch(r"[0-9a-f]{32}", v):
            return v
    except (OSError, ValueError, KeyError, TypeError):
        pass
    v = secrets.token_hex(16)
    f.write_text(json.dumps({"install": v}), encoding="utf-8")
    return v


def key_id(key: str) -> str:
    """What the server sees instead of the key (the server never gets the plain key)."""
    return hashlib.sha256(("nwtb-activation-v1|" + normalize_key(key)).encode()).hexdigest()


def norm_guild(g: str) -> str:
    return re.sub(r"\s+", " ", g.strip()).lower()


def _receipt_ok(key: str, guild: str, r: dict) -> bool:
    try:
        msg = "|".join(["nwtb-receipt-v1", key_id(key), norm_guild(guild), r["install"], r["nonce"]]).encode()
        return r["install"] == install_id() and ed25519_verify(_SERVER_PUBKEY, msg, bytes.fromhex(r["sig"]))
    except (KeyError, TypeError, ValueError):
        return False


def _load(name: str) -> dict:
    try:
        d = json.loads((config_dir() / name).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _ping_server(key: str, guild: str) -> tuple[str, dict]:
    """The one network call: register this install with the activation server."""
    from . import __version__
    nonce = secrets.token_hex(16)
    body = json.dumps({"kid": key_id(key), "guild": guild, "install": install_id(), "nonce": nonce,
                       "app": __version__}).encode()
    req = urllib.request.Request(ACTIVATION_URL.rstrip("/") + "/v1/activate", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": f"nwtb/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            d = json.loads(r.read(8192))
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read(8192))
        except ValueError:
            raise ValueError(f"Activation server error ({e.code}). Try again later.") from None
    except (urllib.error.URLError, OSError, ValueError):
        raise ValueError("Couldn't reach the activation server. Check your internet connection and "
                         "try again (only the first activation needs internet).") from None
    if not d.get("ok"):
        raise ValueError(d.get("error") or "Activation refused.")
    guild = str(d.get("guild", guild))
    r = {"install": d.get("install"), "nonce": d.get("nonce"), "sig": d.get("sig")}
    if r["nonce"] != nonce or not _receipt_ok(key, guild, r):
        raise ValueError("The activation server's answer could not be verified.")
    return guild, r


def _sig(key: str, guild: str) -> str:
    secret = hashlib.sha256((normalize_key(key) + "|" + machine_id()).encode()).digest()
    return hmac.new(secret, ("nwtb|" + guild.strip().lower()).encode(), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class License:
    key: str
    guild: str

    @property
    def short_key(self) -> str:
        return self.key[:10] + "…" + self.key[-5:]


_cached: list = []


def current() -> License | None:
    """The verified license on this machine, or None (Cotton mode)."""
    if _cached:
        return _cached[0]
    lic = None
    try:
        d = json.loads((config_dir() / _LICENSE).read_text(encoding="utf-8"))
        key, guild = normalize_key(d["key"]), str(d["guild"]).strip()
        if (guild and hmac.compare_digest(_sig(key, guild), d["sig"])
                and _receipt_ok(key, guild, d["receipt"]) and key_valid(key)):
            lic = License(key, guild)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    _cached[:] = [lic]
    return lic


def activate(key: str, guild: str) -> License:
    key = normalize_key(key)
    if not guild or not guild.strip():
        raise ValueError("Load your guild's roster CSV first: the key is bound to that guild.")
    if not key_valid(key):
        raise ValueError("That key is not valid.")
    if integrity_problems():
        raise ValueError("This copy of the app was modified; reinstall it first.")
    guild = guild.strip()
    receipts = _load(_RECEIPTS)
    old = receipts.get(key_id(key))
    if old and norm_guild(old.get("guild", "")) == norm_guild(guild) and _receipt_ok(key, old["guild"], old):
        guild, receipt = old["guild"], old            # already activated on this install: no ping
    else:
        guild, receipt = _ping_server(key, guild)     # first use on this install
        receipts[key_id(key)] = {**receipt, "guild": guild}
        (config_dir() / _RECEIPTS).write_text(json.dumps(receipts, indent=1), encoding="utf-8")
    (config_dir() / _LICENSE).write_text(
        json.dumps({"key": key, "guild": guild, "sig": _sig(key, guild), "receipt": receipt}, indent=1),
        encoding="utf-8")
    _cached[:] = [License(key, guild)]
    return _cached[0]


def release():
    try:
        (config_dir() / _LICENSE).unlink()
    except OSError:
        pass
    _cached[:] = [None]
