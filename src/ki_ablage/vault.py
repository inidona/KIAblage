"""Verschluesselt Zugangsdaten fuer die Ablage auf der Platte, nur mit der Standardbibliothek.

HMAC-SHA256 im Zaehlermodus als Schluesselstrom, danach HMAC-SHA256 ueber Name, Zufallswert und Geheimtext.
Der Schluessel liegt getrennt von den Einstellungen. Das schuetzt eine einzelne kopierte Einstellungsdatei,
nicht vor Root: Die App muss ohne Benutzer entschluesseln koennen.
"""
import base64
import hashlib
import hmac
import os
import threading

PREFIX = "v1:"
_lock = threading.Lock()


def _mac(key, *parts):
    return hmac.new(key, b"".join(len(p).to_bytes(4, "big") + p for p in parts), hashlib.sha256).digest()


def _stream(key, nonce, data):
    out = b"".join(_mac(key, b"strom", nonce, i.to_bytes(4, "big")) for i in range(len(data) // 32 + 1))
    return bytes(a ^ b for a, b in zip(data, out))


def tag(key, *parts):
    """Kennzeichen, das ohne den Schluessel nicht zurueckzurechnen ist."""
    return _mac(_mac(key, b"kennzeichen"), *(p.encode() for p in parts)).hex()


def load_key(path, create=False):
    with _lock:
        try:
            with open(path, "rb") as f:
                key = f.read()
            if len(key) == 32:
                return key
        except FileNotFoundError:
            pass
        if not create:
            return None
        key, tmp = os.urandom(32), path + ".tmp"
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            f.write(key)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        return key


def seal(key, name, text):
    nonce = os.urandom(16)
    secret = _stream(_mac(key, b"lesen"), nonce, text.encode("utf-8"))
    tag = _mac(_mac(key, b"pruefen"), name.encode(), nonce, secret)
    return PREFIX + base64.b64encode(nonce + tag + secret).decode()


def unseal(key, name, value):
    """Der Klartext, oder None bei falschem Schluessel oder veraenderten Daten."""
    try:
        raw = base64.b64decode(value[len(PREFIX):], validate=True)
    except ValueError:
        return None
    nonce, tag, secret = raw[:16], raw[16:48], raw[48:]
    if not key or not hmac.compare_digest(tag, _mac(_mac(key, b"pruefen"), name.encode(), nonce, secret)):
        return None
    return _stream(_mac(key, b"lesen"), nonce, secret).decode("utf-8")
