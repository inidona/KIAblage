"""Testversion: Kann DSM regeln, wer die KI-Ablage benutzen darf? Liest nur, aendert nichts.

Synology dokumentiert das nicht. Der Bericht enthaelt keine Benutzernamen, nur technische Angaben zu DSM.
"""
import collections
import glob
import json
import os
import re

from .drive import Drive, DriveError

APPS = ("KIAblage.AppInstance", "KIAblage.PrivTest")
WORD = re.compile(r"priv|grant|allusers", re.I)
CONFIGS = ("/usr/syno/synoman/webman/modules/*/config", "/usr/syno/synoman/webman/3rdparty/*/config",
           "/var/packages/*/target/ui/config", "/var/packages/*/target/app/config")


def _version():
    with open("/etc.defaults/VERSION", encoding="utf-8", errors="replace") as f:
        found = dict(re.findall(r'^(\w+)="(.*)"', f.read(), re.M))
    return "%s-%s" % (found.get("productversion"), found.get("buildnumber"))


def _configs(patterns):
    """Welche Schluessel benutzt Synology selbst in den Beschreibungen seiner Anwendungen?"""
    keys, names, read = collections.Counter(), {}, 0
    for path in sorted({os.path.realpath(p) for pat in patterns for p in glob.glob(pat)}):
        try:
            with open(path, encoding="utf-8") as f:
                conf = json.load(f)
            read += 1
            for group in conf.values():
                for name, app in group.items():
                    for k, v in app.items() if isinstance(app, dict) else ():
                        if WORD.search(k) and name.startswith("SYNO."):
                            line = "%s = %s" % (k, json.dumps(v)[:80])
                            keys[line] += 1
                            names.setdefault(line, name)
        except (OSError, ValueError, AttributeError):
            continue
    return ["%d Dateien gelesen" % read] + ["%s (%dx, z. B. %s)" % (k, n, names[k]) for k, n in keys.most_common(25)]


def _tools():
    out = []
    for d in ("/usr/syno/bin", "/usr/syno/sbin"):
        out += [d + "/" + n for n in sorted(os.listdir(d)) if "priv" in n.lower()]
    return out or ["keine"]


def _apis(drive):
    d = drive._call("GET", {"api": "SYNO.API.Info", "version": "1", "method": "query", "query": "all"}, "query.cgi")
    return ["%s v%s-%s" % (k, v.get("minVersion"), v.get("maxVersion")) for k, v in sorted(d.items()) if WORD.search(k)] or ["keine"]


def _hide(v, depth=0):
    """Aufbau zeigen, aber keine Namen: Fremde Texte werden zu Auslassungspunkten."""
    if isinstance(v, dict):
        return {k if re.match(r"^[a-z_]{1,30}$|^(SYNO|KIAblage)\.", k) else "…": _hide(x, depth + 1) for k, x in list(v.items())[:15]} if depth < 5 else "…"
    if isinstance(v, list):
        return [_hide(x, depth + 1) for x in v[:3]] + (["… %d insgesamt" % len(v)] if len(v) > 3 else [])
    if isinstance(v, str):
        ok = re.match(r"^(SYNO|KIAblage)\.[\w.]+$|^(user|group|local|domain|all|everyone|admin|allow|deny|true|false|0\.0\.0\.0|)$", v)
        return v if ok else "…"
    return v


def _where(v, path=""):
    """Alle Stellen, an denen einer unserer Eintraege vorkommt."""
    out = []
    for k, x in v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ():
        here = "%s/%s" % (path, k)
        if k in APPS or isinstance(x, str) and x in APPS:
            out.append("%s = %s" % (here, json.dumps(_hide(x), ensure_ascii=False)[:300]))
        elif isinstance(x, (dict, list)):
            out += _where(x, here)
    return out


def _initdata(drive):
    return drive._call("GET", {"api": "SYNO.Core.Desktop.Initdata", "version": "1", "method": "get"}, "entry.cgi")


def _show_session(d):
    p = d.get("AppPrivilege") or {}
    known = {k: v for k, v in sorted(p.items()) if k.startswith("SYNO.")}
    out = ["AppPrivilege: %d Einträge, Werte %s" % (len(p), dict(collections.Counter(json.dumps(_hide(v)) for v in p.values()))),
           "z. B. " + ", ".join("%s=%s" % (k, json.dumps(_hide(v))) for k, v in list(known.items())[:6])]
    return out + (_where(d)[:12] or ["KIAblage kommt in keinem Bereich vor"])


def _session(drive):
    """Sagt die Sitzung des Benutzers, welche Anwendungen er benutzen darf?"""
    return _show_session(_initdata(drive))


def _fresh(drive):
    """Dasselbe mit einer neuen Anmeldung wie im Browser. DSM koennte Rechte beim Anmelden festhalten."""
    d = Drive(drive.base, drive.user, drive.password, drive.device_id)
    form = {"api": "SYNO.API.Auth", "version": "6", "method": "login", "account": d.user, "passwd": d.password, "format": "sid"}
    if d.device_id:
        form.update(device_id=d.device_id, device_name="KI-Ablage")
    d.sid = d._http("POST", "entry.cgi", form=form, timeout=30)["sid"]
    try:
        return _show_session(_initdata(d))
    finally:
        d._http("POST", "entry.cgi", query={"_sid": d.sid}, form={"api": "SYNO.API.Auth", "version": "6", "method": "logout"}, timeout=10)


def _listed(drive):
    """Unser Eintrag in der Liste der Systemsteuerung. Darf nur ein Administrator abfragen."""
    d = drive._call("GET", {"api": "SYNO.Core.AppPriv.App", "version": "2", "method": "list"}, "entry.cgi")
    out = []
    for item in d.get("applications") or []:
        if _where([item]) or _where(item):
            out.append(json.dumps(_hide(item), ensure_ascii=False)[:600])
    return out or ["fehlt"]


def _rules(drive):
    """Kann die App die Regeln abfragen? Nur lesende Aufrufe, Benutzernamen werden ausgeblendet."""
    out = []
    for api, version, method, extra in (
            ("SYNO.Core.AppPriv", "1", "list", {}), ("SYNO.Core.AppPriv", "2", "list", {}), ("SYNO.Core.AppPriv", "1", "get", {}),
            ("SYNO.Core.AppPriv", "2", "get", {}), ("SYNO.Core.AppPriv.App", "2", "get", {"app_id": APPS[1]}),
            ("SYNO.Core.AppPriv.Rule", "1", "list", {"app_id": APPS[1]}),
            ("SYNO.Core.AppPriv.Rule", "1", "list", {"entity_type": "user", "entity_name": drive.user})):
        try:
            d = drive._call("GET", dict({"api": api, "version": version, "method": method}, **extra), "entry.cgi")
            mine = _where(d)
            text = " | ".join(mine[:4]) if mine else json.dumps(_hide(d), ensure_ascii=False)[:400]
            if mine and isinstance(d.get("rules"), list):  # der Inhalt zeigt, wie DSM "verweigert" speichert
                text = json.dumps([dict(_hide(r), wer="du" if str(r.get("entity_name", "")).casefold() == drive.user.casefold() else "jemand anderes")
                                   for r in d["rules"][:5] if isinstance(r, dict)], ensure_ascii=False)[:1500]
        except DriveError as e:
            text = "Fehler %s" % e.code
        out.append("%s v%s %s %s: %s" % (api, version, method, "/".join(k for k in extra), text))
    return out


def report(drive, configs=CONFIGS, admin=None):
    out = ["== Konto", "Administrator: " + {True: "ja", False: "nein"}.get(admin, "unbekannt")]
    for title, fn in (("DSM-Version", lambda: [_version()]), ("Schlüssel in Synologys Anwendungen", lambda: _configs(configs)),
                      ("Programme", _tools), ("Schnittstellen", lambda: _apis(drive)),
                      ("Rechte in deiner Sitzung", lambda: _session(drive)),
                      ("Rechte nach neuer Anmeldung", lambda: _fresh(drive)), ("Regeln", lambda: _rules(drive)),
                      ("Liste der Systemsteuerung", lambda: _listed(drive))):
        try:
            lines = fn()
        except Exception as e:  # jeder Teil ist ein Versuch, die anderen sollen trotzdem laufen
            lines = ["nicht möglich: %s" % e]
        out += ["== " + title] + lines
    return "\n".join(out)
