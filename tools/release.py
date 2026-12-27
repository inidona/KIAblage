"""Legt auf GitHub ein Release zur Versionsnummer des Pakets an. Aufruf: release.py <Paket.spk> [weitere Dateien]"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request


def call(method, url, data=None, ctype="application/json"):
    req = urllib.request.Request(url, data, method=method, headers={
        "Authorization": "Bearer " + os.environ["GH_TOKEN"], "Accept": "application/vnd.github+json",
        "Content-Type": ctype})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())


base = "https://api.github.com/repos/%s/releases" % os.environ["GITHUB_REPOSITORY"]
version = re.search(r"KIAblage-(.+)\.spk$", sys.argv[1]).group(1)
try:
    print("Gibt es schon:", call("GET", base + "/tags/v" + version)["html_url"])
    sys.exit(0)
except urllib.error.HTTPError as e:
    if e.code != 404:
        raise
# Erst als Entwurf, damit nie ein Release ohne Paket sichtbar ist.
rel = call("POST", base, json.dumps(dict(tag_name="v" + version, target_commitish=os.environ["GITHUB_SHA"], draft=True,
                                         name="KI-Ablage " + version, generate_release_notes=True)).encode())
for path in sys.argv[1:]:
    with open(path, "rb") as f:
        call("POST", rel["upload_url"].split("{")[0] + "?name=" + urllib.parse.quote(os.path.basename(path)), f.read(),
             "application/octet-stream")
print(call("PATCH", rel["url"], b'{"draft": false}')["html_url"])
