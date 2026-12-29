"""Baut die Paketquelle fuer das Synology-Paketzentrum (index.json, Symbole, kleine Hinweisseite).

Aufruf: paketquelle.py <Zielordner> [Paket.spk | --zahlen]
Ohne Paket nimmt es das neueste Release. --zahlen erneuert nur die Downloadzahlen der veroeffentlichten Quelle und laedt
das Paket nicht, sonst zaehlte jeder Lauf selbst als Download. Pruefsumme und Groesse muessen zu genau der Datei gehoeren, die DSM laedt:
Ein zweiter Build derselben Version waere eine andere Datei.
"""
import hashlib
import datetime
import html
import io
import json
import os
import re
import sys
import tarfile
import urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY", "inidona/KIAblage")
OWNER, NAME = REPO.split("/")
PAGES, GITHUB = "https://%s.github.io/%s/" % (OWNER.lower(), NAME), "https://github.com/" + REPO


def get(url, api=False):
    head = {"User-Agent": "paketquelle"}
    if api and os.environ.get("GH_TOKEN"):
        head["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=300) as r:
        return r.read()


def releases():
    out = []
    while len(out) % 100 == 0:
        page = json.loads(get("https://api.github.com/repos/%s/releases?per_page=100&page=%d" % (REPO, len(out) // 100 + 1), api=True))
        if not page:
            break
        out += page
    return [r for r in out if not r["draft"]]


def counts(rels, now=None):
    """Downloads aller .spk. GitHub nennt nur Gesamtzahlen, "recent" sind deshalb die der Releases aus den letzten 90 Tagen."""
    since = ((now or datetime.datetime.utcnow()) - datetime.timedelta(days=90)).isoformat()
    n = [(sum(a["download_count"] for a in r["assets"] if a["name"].endswith(".spk")), r["published_at"] >= since) for r in rels]
    return dict(download_count=sum(c for c, _ in n), recent_download_count=sum(c for c, new in n if new))


def spk_link(rel):
    return next(a["browser_download_url"] for a in rel["assets"] if a["name"].endswith(".spk"))


def refresh():
    """Veroeffentlichte Dateien mit neuen Zahlen. None, wenn dort noch eine andere Version steht."""
    files = {n: get(PAGES + n) for n in ("index.json", "index.html", "icon_72.png", "icon_256.png")}
    index = json.loads(files["index.json"])
    if index["packages"][0]["link"] != spk_link(json.loads(get("https://api.github.com/repos/%s/releases/latest" % REPO, api=True))):
        return None
    index["packages"][0].update(counts(releases()))
    files["index.json"] = json.dumps(index, ensure_ascii=False, indent=2).encode()
    return files


def write(out, files):
    os.makedirs(out, exist_ok=True)
    for name, data in files.items():
        with open(os.path.join(out, name), "wb") as f:
            f.write(data)
    entry = json.loads(files["index.json"])["packages"][0]
    print("Paketquelle:", entry["version"], entry["link"], entry["download_count"], "Downloads")


def build(spk, link):
    """Eintrag fuer index.json und die Symbole aus dem Paket."""
    with tarfile.open(fileobj=io.BytesIO(spk)) as t:
        info = dict(re.findall(r'^(\w+)="(.*)"$', t.extractfile("INFO").read().decode(), re.M))
        icons = {"icon_72.png": t.extractfile("PACKAGE_ICON.PNG").read(), "icon_256.png": t.extractfile("PACKAGE_ICON_256.PNG").read()}
    return dict(package=info["package"], version=info["version"], dname=info["displayname"], desc=info["description"],
                link=link, size=len(spk), md5=hashlib.md5(spk).hexdigest(), sha256=hashlib.sha256(spk).hexdigest(),
                thumbnail=[PAGES + "icon_72.png", PAGES + "icon_256.png"], thumbnail_retina=[PAGES + "icon_256.png"], snapshot=[],
                qinst=True, qstart=True, qupgrade=True, start=True, thirdparty=True, beta=False, price=0,
                maintainer=OWNER, maintainer_url=GITHUB, distributor=OWNER, distributor_url=GITHUB, support_url=GITHUB + "/issues",
                changelog='<a href="%s/releases">Änderungen auf GitHub</a>' % GITHUB, os_min_ver=info["os_min_ver"], firmware=info["os_min_ver"]), icons


PAGE = """<!DOCTYPE html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>KI-Ablage: Paketquelle</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:40em;margin:3em auto;padding:0 1em}code{background:#8882;padding:.2em .4em;overflow-wrap:anywhere}</style>
<h1>KI-Ablage</h1><p>%s</p>
<p>Diese Adresse im Paketzentrum unter „Einstellungen“ → „Paketquellen“ hinzufügen:</p><p><code>%sindex.json</code></p>
<p>Danach steht KI-Ablage unter „Community“. Aktuelle Version: %s. Nur für NAS mit Intel- oder AMD-Prozessor und DSM 7.</p>
<p><a href="%s">Anleitung und Quelltext auf GitHub</a></p></html>
"""


def main(out, path=None):
    if path == "--zahlen":
        files = refresh()
        if files:
            return write(out, files)
        path = None
    if path:
        name = os.path.basename(path)
        with open(path, "rb") as f:
            spk = f.read()
        link = "%s/releases/download/v%s/%s" % (GITHUB, re.search(r"-(.+)\.spk$", name).group(1), name)
    else:
        rel = json.loads(get("https://api.github.com/repos/%s/releases/latest" % REPO, api=True))
        link = spk_link(rel)
        spk = get(link)
    entry, files = build(spk, link)
    entry.update(counts(releases()))
    files["index.json"] = json.dumps(dict(packages=[entry]), ensure_ascii=False, indent=2).encode()
    files["index.html"] = (PAGE % (html.escape(entry["desc"]), PAGES, html.escape(entry["version"]), GITHUB)).encode()
    write(out, files)


if __name__ == "__main__":
    main(*sys.argv[1:])
