#!/bin/sh
# Prueft ein gebautes Paket. Aufruf: tests/check_package.sh dist/KIAblage-<Version>.spk
set -e
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir "$T/spk" "$T/app"
tar xf "$1" -C "$T/spk"
tar xzf "$T/spk/package.tgz" -C "$T/app"
cat "$T/spk/INFO"
if "${PYTHON:-python3}" "$(dirname "$0")/../tools/noexecstack.py" "$T/app/lib" | grep .; then echo "Bibliothek mit ausführbarem Stack im Paket"; exit 1; fi
for f in "$T"/spk/scripts/*; do sh -n "$f"; done
test -x "$T/app/ui/index.cgi"
export PYTHONDONTWRITEBYTECODE=1
"${PYTHON:-python3}" - "$T" <<'P'
import json, os, re, sys
t = sys.argv[1]
ui = t + "/app/ui/"
conf = json.load(open(ui + "config"))
apps = {}
for js, entries in conf.items():
    code = open(ui + js).read()
    for name, e in entries.items():
        assert 'Ext.define("%s"' % name in code, "Klasse fehlt: " + name
        apps[name] = e
info = open(t + "/spk/INFO").read()
assert '\narch="x86_64"\n' in info, "Die Binärteile laufen nur auf x86_64"
main = re.search(r'dsmappname="(.+)"', info).group(1)
assert apps[main]["appWindow"] in apps, "Fensterklasse fehlt"
assert all(os.path.exists(ui + "images/icon_%d.png" % n) for n in (16, 24, 32, 48, 64, 72, 256))
print("Oberflaeche in Ordnung:", main)
P
# Paketquelle: Angaben muessen zum Paket passen
"${PYTHON:-python3}" "$(dirname "$0")/../tools/paketquelle.py" "$T/quelle" "$1"
"${PYTHON:-python3}" - "$T/quelle" "$1" <<'P'
import hashlib, json, os, sys
d, spk = sys.argv[1], open(sys.argv[2], "rb").read()
p, = json.load(open(d + "/index.json", encoding="utf-8"))["packages"]
v = os.path.basename(sys.argv[2])[len("KIAblage-"):-len(".spk")]
assert (p["package"], p["version"], p["size"], p["md5"]) == ("KIAblage", v, len(spk), hashlib.md5(spk).hexdigest()), p
assert p["link"].endswith("/v%s/KIAblage-%s.spk" % (v, v)) and all(os.path.getsize(d + "/" + u.split("/")[-1]) for u in p["thumbnail"])
P
# Alles einmal mit der offiziellen und einmal nur mit der internen Drive-API, gleichzeitig
run() { KI_TEST_API=$1 PYTHONPATH="$T/app/lib" "${PYTHON:-python3}" "$(dirname "$0")/test_app.py" "$2" > "$T/$1.$2.log" 2>&1; }
TESTS=$(sed -n 's/^class \(.*\)(unittest.TestCase):.*/\1/p' "$(dirname "$0")/test_app.py")
P=
for m in offiziell intern; do for c in $TESTS; do run $m $c & P="$P $!"; done; done
R=0
for p in $P; do wait $p || R=1; done
for m in offiziell intern; do for c in $TESTS; do echo "== Drive-API: $m, $c"; cat "$T/$m.$c.log"; done; done
exit $R
