"""Testversion: Kann DSM regeln, wer die KI-Ablage benutzen darf? Liest nur, aendert nichts.

Synology dokumentiert das nicht. Der Bericht enthaelt keine Benutzernamen, nur technische Angaben zu DSM.
"""
import collections
import glob
import json
import os
import re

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


def _session(drive):
    """Sagt die Sitzung des Benutzers, welche Anwendungen er benutzen darf?"""
    d = drive._call("GET", {"api": "SYNO.Core.Desktop.Initdata", "version": "1", "method": "get"}, "entry.cgi")
    out = ["Bereiche: " + ", ".join(sorted(d))]
    for k, v in sorted(d.items()):
        if WORD.search(k) and isinstance(v, dict):
            out.append("%s: %d Einträge" % (k, len(v)))
            out += ["%s: %s = %s" % (k, a, json.dumps(v[a]) if a in v else "fehlt") for a in APPS]
    return out


def _listed(drive):
    """Stehen unsere Eintraege in der Liste der Systemsteuerung? Darf nur ein Administrator abfragen."""
    d = drive._call("GET", {"api": "SYNO.Core.AppPriv.App", "version": "2", "method": "list"}, "entry.cgi")
    text = json.dumps(d)
    return ["Felder: " + ", ".join(sorted(d))] + ["%s: %s" % (a, "steht in der Liste" if a in text else "fehlt") for a in APPS]


def report(drive, configs=CONFIGS):
    out = []
    for title, fn in (("DSM-Version", lambda: [_version()]), ("Schlüssel in Synologys Anwendungen", lambda: _configs(configs)),
                      ("Programme", _tools), ("Schnittstellen", lambda: _apis(drive)),
                      ("Rechte in deiner Sitzung", lambda: _session(drive)),
                      ("Liste der Systemsteuerung", lambda: _listed(drive))):
        try:
            lines = fn()
        except Exception as e:  # jeder Teil ist ein Versuch, die anderen sollen trotzdem laufen
            lines = ["nicht möglich: %s" % e]
        out += ["== " + title] + lines
    return "\n".join(out)
