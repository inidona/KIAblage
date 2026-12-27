#!/usr/bin/env python3
"""Bruecke zwischen dem DSM-Webserver und der App. Laeuft bei jedem Aufruf kurz.

Antwortet immer mit Status 200, weil DSM Fehlerantworten durch eigene Seiten ersetzt.
"""
import json
import os
import re
import socket
import subprocess
import sys

AUTH = "/usr/syno/synoman/webman/modules/authenticate.cgi"
VAR = "/var/packages/KIAblage/var"
PAGE = "/var/packages/KIAblage/target/lib/ki_ablage/ui.html"


def reply(body, ctype="application/json; charset=utf-8"):
    if not isinstance(body, bytes):
        body = json.dumps(body, ensure_ascii=False).encode()
    head = ("Content-Type: %s\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n"
            "X-Frame-Options: SAMEORIGIN\r\nContent-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; "
            "script-src 'unsafe-inline'; connect-src 'self'; img-src data:; frame-ancestors 'self'; base-uri 'none'; "
            "form-action 'none'\r\n\r\n" % ctype)
    sys.stdout.buffer.write(head.encode() + body)
    sys.stdout.flush()
    sys.exit(0)


def user():
    """DSM selbst sagt, wer angemeldet ist. Leere Ausgabe heisst: niemand."""
    token = os.environ.get("HTTP_X_SYNO_TOKEN") or ""
    if not re.match(r"^[\w.\-]{0,200}$", token):
        return None
    try:
        env = {k: v for k, v in os.environ.items() if k.startswith(("HTTP_", "REMOTE_", "SERVER_", "GATEWAY_"))}
        env.update(REQUEST_METHOD="GET", QUERY_STRING="SynoToken=" + token, PATH="/usr/syno/bin:/usr/bin:/bin")
        r = subprocess.run([AUTH], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError) as e:
        reply({"error": "Die DSM-Anmeldung lässt sich nicht prüfen: %s" % e, "login": True})
    lines = [l.strip() for l in r.stdout.decode("utf-8", "replace").splitlines() if l.strip()]
    if r.returncode or len(lines) != 1 or ":" in lines[0] or lines[0].startswith("-"):
        return None
    return lines[0]


def main():
    env = os.environ
    if env.get("REQUEST_METHOD") != "POST":
        with open(PAGE, "rb") as f:
            reply(f.read(), "text/html; charset=utf-8")
    if env.get("HTTP_X_KI_ABLAGE") != "1":  # fremde Webseiten koennen diesen Header nicht mitschicken
        reply({"error": "Anfrage abgelehnt"})
    try:
        size = int(env.get("CONTENT_LENGTH") or 0)
        msg = json.loads(sys.stdin.buffer.read(size).decode()) if 0 < size <= 200000 else None
        cmd, body = msg["cmd"], msg.get("body")
    except (ValueError, TypeError, KeyError, AttributeError):
        reply({"error": "Unlesbare Anfrage"})
    name = user()
    if not name:
        reply({"error": "Bitte melde dich in DSM an und öffne die KI-Ablage erneut.", "login": True})
    try:
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(600)
        s.connect(os.path.join(VAR, "app.sock"))
        s.sendall(json.dumps({"user": name, "cmd": cmd, "body": body}).encode() + b"\n")
        out = b""
        while True:
            part = s.recv(65536)
            if not part:
                break
            out += part
        json.loads(out.decode())
    except PermissionError:
        reply({"error": "DSM führt die Seite als Benutzer-ID %d aus, die keinen Zugriff auf die App hat." % os.geteuid()})
    except (OSError, ValueError) as e:
        reply({"error": "Die App läuft nicht oder antwortet nicht (%s). Bitte im Paketzentrum starten." % e})
    reply(out)


main()
