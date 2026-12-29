"""Nachbau von DSM/Drive und Haiku fuer Tests. Bildet nur ab, was aus der inoffiziellen API-Beschreibung bekannt ist."""
import os, re
import email, http.server, json, threading, time, urllib.parse, base64, io
from pypdf import PdfReader


class World:
    def __init__(self):
        self.items = {"1": dict(name="mydrive", dir=True, parent=None)}
        self.labels, self.on, self.n = {}, {}, 1
        self.sids, self.calls, self.haiku, self.fail = set(), [], [], {}
        self.down, self.bad = {}, set()  # Drive angehalten / einzelne Dateien nicht lesbar
        self.fail_at = {}  # der wievielte Aufruf scheitert
        self.admin, self.credit = True, True
        self.new_id_on_version = False
        self.official = os.environ.get("KI_TEST_API") != "intern"
        self.versions, self.osids = {"v3"}, set()
        self.again, self.refuse, self.ignore, self.v3 = {}, set(), set(), []  # derselbe Fehler auch intern / offiziell abgelehnt / Aufrufe

    def nid(self):
        self.n += 1
        return str(self.n)

    def path(self, i):
        it = self.items[i]
        return "/" + it["name"] if it["parent"] is None else self.path(it["parent"]) + "/" + it["name"]

    def find(self, p):
        if p.startswith("id:"):
            return p[3:]
        return next((i for i in self.items if self.path(i) == p), None)

    def kids(self, i):
        return [k for k, v in self.items.items() if v["parent"] == i]

    def unique(self, parent, name):
        used = {self.items[k]["name"] for k in self.kids(parent)}
        stem, dot, ext = name.rpartition(".")
        n, out = 1, name
        while out in used:
            out = "%s (%d)%s%s" % (stem or name, n, dot, ext if stem else "")
            n += 1
        return out

    def add(self, path, data=None, age=1000):
        par, name = path.rsplit("/", 1)
        if not self.find(par):
            self.add(par)
        i = self.nid()
        self.items[i] = dict(name=name, dir=data is None, parent=self.find(par), data=data, mtime=int(time.time() - age))
        return i

    def tree(self):
        return {self.path(i): sorted(self.on.get(i, ())) for i, v in self.items.items() if not v["dir"]}


class Err(Exception):
    pass


def drive_api(w, p, fname, up, v3=False):
    """Scheitert ein offizieller Aufruf, scheitert auch der interne danach: Der Fehler liegt dann an Drive."""
    if v3:
        try:
            return _drive_api(w, p, fname, up)
        except Err as e:
            w.again[p["method"]] = e.args[0]
            raise
    if p.get("method") in w.again:
        raise Err(w.again.pop(p["method"]))
    return _drive_api(w, p, fname, up)


V3 = {("GET", "labels"): ("Labels", "list"), ("POST", "labels"): ("Labels", "create"), ("GET", "team-folder"): ("TeamFolders", "list"),
      ("POST", "files/list"): ("Files", "list"), ("POST", "files"): ("Files", "create"), ("PUT", "files"): ("Files", "update"),
      ("PUT", "files/upload"): ("Files", "upload"), ("POST", "files/move"): ("Files", "move"),
      ("POST", "files/label"): ("Files", "label"), ("POST", "files/download"): ("Files", "download")}


def official_api(w, version, verb, path, query, headers, raw):
    """Offizielle API nach Synologys Beschreibung. None: gibt es hier nicht."""
    hit = V3.get((verb, path))
    if not w.official or version not in w.versions:
        return None
    if (verb, path) == ("POST", "login"):
        b = json.loads(raw.decode())
        if b["passwd"] != "geheim" or b["format"] != "sid": raise Err(400)
        w.osids.add("o%d" % (len(w.osids) + 1)); w.logins = getattr(w, "logins", 0) + 1
        return {"sid": "o%d" % len(w.osids), "did": "d"}
    if (verb, path) == ("POST", "logout"):
        return {}
    if not hit:
        return None
    if (headers["Cookie"] or "")[3:] not in w.osids:  # die Sitzung von SYNO.API.Auth gilt hier nicht
        raise Err(1002)
    w.v3.append((verb, path)); ct = headers["Content-Type"] or ""
    if path in w.refuse:
        raise Err(120)
    if path in w.ignore:
        return {}
    p, up, body = dict(query), None, {}
    if path == "files/upload":
        for part in raw.split(b"--" + ct.split("boundary=")[1].encode())[1:-1]:
            head, value = part[2:].split(b"\r\n\r\n", 1); name = re.search(rb'name="(\w+)"', head).group(1).decode()
            if name == "file": up = value[:-2]
            else: p[name] = value[:-2].decode()
        assert up is not None and p["type"] == "file"
    elif verb != "GET":
        assert ct == "application/json"; body = json.loads(raw.decode())
    if "labels" in body:
        ids = {n: i for i, n in w.labels.items()}; body["labels"] = [dict(label_id=ids[l["name"]], action=l["action"]) for l in body["labels"]]
    p.update({k: v if k in ("to_parent_folder", "conflict_action", "color") else json.dumps(v) for k, v in body.items()})
    p.update(api="SYNO.SynologyDrive." + hit[0], method=hit[1], _sid=next(iter(w.sids)))
    if path == "files/list": p = dict(dict(offset="0", limit="100000"), **p)
    r = drive_api(w, p, path, up, v3=True)
    return {"async_task_id": "task-1"} if path == "files/move" else r


def _drive_api(w, p, fname, up):
    api, m = p["api"], p["method"]
    w.calls.append((api, m))
    if api == "SYNO.API.Info":
        return {"SYNO.API.Auth": {}}
    if api == "SYNO.API.Auth":
        if m == "logout":
            return {}
        if p["passwd"] != "geheim":
            raise Err(400)
        s = "s%d" % len(w.calls)
        w.sids.add(s)
        return {"sid": s}
    if p.get("_sid") not in w.sids:
        raise Err(119)
    if w.down.get(m, 0) > 0:
        w.down[m] -= 1
        raise Err(102)
    if m == "download" and json.loads(p["files"])[0][3:] in w.bad:
        raise Err(408)
    if m in w.fail_at:
        w.fail_at[m] -= 1
        if w.fail_at[m] == 0:
            raise Err(1099)
    if w.fail.get(m, 0) > 0:
        w.fail[m] -= 1
        raise Err(1000)
    J = lambda k: json.loads(p[k])
    if api == "SYNO.FileStation.Info":
        return {"is_manager": w.admin}
    if api == "SYNO.SynologyDrive.TeamFolders":
        return {"items": [], "total": 0}
    if api == "SYNO.SynologyDrive.Labels":
        if m == "create":
            i = "L%d" % (len(w.labels) + 1)
            w.labels[i] = dsm_text(p["name"])
            return {"label_id": i}
        return {"items": [dict(name=n, label_id=i) for i, n in w.labels.items()]}
    if m == "list":
        i = w.find(p["path"])
        if not i:
            raise Err(1003)
        all_ = [dict(file_id=k, name=w.items[k]["name"], type="dir" if w.items[k]["dir"] else "file",
                     modified_time=w.items[k].get("mtime", 0), **(dict(labels=[dict(label_id=l, name=n) for l, n in w.labels.items() if n in w.on.get(k, ())]) if w.official else {}))
                for k in w.kids(i)]
        return {"items": all_[int(p["offset"]):][:int(p["limit"])], "total": len(all_)}
    if m == "create":
        par, name = p["path"].rsplit("/", 1)
        par = w.find(par)
        w.items[w.nid()] = dict(name=w.unique(par, name), dir=True, parent=par, mtime=0)
        return {}
    if m == "upload":
        par, name = p["path"].rsplit("/", 1)
        old = w.find(p["path"])
        if old and p["conflict_action"] == "version":
            if w.new_id_on_version:
                new = w.nid(); w.items[new] = w.items.pop(old); old = new
            w.items[old].update(data=up, mtime=int(time.time()))
            return {"file_id": old}
        par = w.find(par)
        i = w.nid()
        w.items[i] = dict(name=w.unique(par, name), dir=False, parent=par, data=up, mtime=int(time.time()))
        return {"file_id": i}
    if m == "download":
        return w.items[J("files")[0][3:]]["data"]
    if m == "update":
        i = p["path"][3:]
        w.items[i]["name"] = w.unique(w.items[i]["parent"], dsm_text(p["name"]))
        return {}
    if m == "move":
        i, d = J("files")[0][3:], w.find(p["to_parent_folder"])
        w.items[i]["name"] = w.unique(d, w.items[i]["name"])
        if getattr(w, "break_move", None):  # Fehlerbild von der NAS: Endung weg, Datei heisst wie der Jahresordner
            w.items[i]["name"] = "2025 (1)"
            if w.break_move == "bleibt":
                return {}
        w.items[i]["parent"] = d
        return {}
    if m == "label":
        i = J("files")[0][3:]
        for l in J("labels"):
            n = w.labels[l["label_id"]]
            (w.on.setdefault(i, set()).add if l["action"] == "add" else w.on.setdefault(i, set()).discard)(n)
        return {}
    raise Err(103)


def dsm_text(v):
    """Wie auf der echten NAS: '2025-09-30 A.pdf' kommt als Zahl 2025 an, JSON-Text dagegen unveraendert."""
    try:
        return str(json.loads(v))
    except ValueError:
        m = re.match(r"-?\d+", v)
        return m.group() if m else v


FACT = dict(is_document=True, sender="", provider="", sender_is_intermediary=False, subject="", person="",
            doctor="", doc_type="Rechnung", date="2026-05-04", reference="", title="Rechnung", tags=[], tax_category="keine",
            tax_year="")


def statement(w, c):
    """Auszuege im Test: „Schluessel: Wert“ und je Buchung „Datum;Name;Zweck;Betrag;Kategorie;[Konto n, ...]“. Scans liefern w.scanned."""
    r = dict(kind="Girokonto", bank="", account=0, account_text="", start="", end="", opening="", closing="", bookings=[])
    if c[0]["type"] != "text":
        return dict(r, **w.scanned.pop(0))
    names = dict(Bank="bank", Von="start", Bis="end", Alt="opening", Neu="closing", Art="kind", Nummer="account_text")
    for l in c[0]["text"].split("\n"):
        k, _, v = l.partition(": ")
        f = l.split(";")
        n = re.search(r"\[Konto (\d+), endet auf", l)
        if k in names: r[names[k]] = v.strip()
        if k == "Konto" and n: r["account"] = int(n.group(1))
        if len(f) == 6: r["bookings"].append(dict(date=f[0], payee=f[1], purpose=f[2], euro=float(f[3]), category=f[4], account=int(n.group(1)) if n else 0))
    return r


def haiku_api(w, b):
    """Dokumente tragen ihre Antwort als JSON im Text; Scans liefern feste Antworten."""
    w.haiku.append(b)
    props = b["output_config"]["format"]["schema"]["properties"]
    c = b["messages"][0]["content"]
    if "documents" in props:
        n = sum(x["type"] == "image" for x in c)
        return {"documents": [dict(photos=[i + 1 for i in g]) for g in (getattr(w, "groups", None) or [[i] for i in range(n)])]}
    if "is_statement" in props:
        return dict(is_statement="Kontoauszug" in c[0]["text"])
    if "bookings" in props:
        return statement(w, c)
    if "picks" in props:
        q = c[1]["text"].split("Frage: ")[1].split("\n")[0]
        return dict(dict(spending=bool(re.search("Geld aus|Ausgaben", q)), start="", end="", category="alle"), **getattr(w, "period", {}), picks=[int(l.split(".")[0]) for l in c[0]["text"].split("\n") if re.match(r"\d+\. ", l) and re.search(getattr(w, "pick", "Haustür"), l)] + [999])
    if "answer" in props:
        return dict(dict(found=True, answer="Laut Dokument 1.", sources=[1, 1, 99], amounts=[]), **getattr(w, "answer", {}))
    if "pages" in props:
        n = len(PdfReader(io.BytesIO(base64.b64decode(c[0]["source"]["data"]))).pages)
        return {"pages": [dict(page=i + 1, text="Größe Straße (Zählerstand) %d\nzweite Zeile" % (i + 1)) for i in range(n)]}
    if "is_document" in props:
        if c[0]["type"] == "text":
            t = c[0]["text"].split("\n", 1)[1].rsplit("\n", 1)[0]
            return dict(FACT, **json.loads(t))
        return dict(FACT, provider="Stadtwerke", subject="Strom", title="Stromrechnung", tags=["Strom"], date="2026-12-20",
                    tax_category="Handwerker")
    t = c[0]["text"]
    facts = t.split("Angaben: ")[1].split("\n")[0]
    if "zweifelhaft" in facts:  # schwankt, nennt den letzten Ordner
        n = [x for x in t.split("Ordner:\n")[1].split("\n\n")[0].split("\n") if ". " in x][-1].split(".")[0]
        return dict(folder_number=int(n), new_folder="", confidence="niedrig", reason="Welche Praxis?")
    if "zaghaft" in facts:  # kennt das Thema, zoegert aber, weil der Ordner fehlt
        return dict(folder_number=0, new_folder="Raumfahrt" if "exotisch" in facts else "Versicherung", confidence="niedrig", reason="Ordner fehlt")
    if "unklar" in facts:
        return dict(folder_number=1, new_folder="", confidence="niedrig", reason="Nicht eindeutig")
    want = "Haus/Garten" if "Futterhaus" in facts else "Ärzte" if "Praxis" in facts else "Gesundheit/Hautarzt" if "Hautarzt" in facts else "Gesundheit/Zahnarzt" if "Zahn" in facts else "Haus/Strom"
    for line in t.split("Ordner:\n")[1].split("\n\n")[0].split("\n"):
        if ". " in line and line.split(". ", 1)[1].split("  (")[0] == want:
            return dict(folder_number=int(line.split(".")[0]), new_folder="", confidence="hoch", reason="passt")
    return dict(folder_number=0, new_folder=want, confidence="hoch", reason="neu")


def start(w):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def out(self, code, body, t="application/json"):
            self.send_response(code); self.send_header("Content-Type", t)
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

        def go(self):
            u = urllib.parse.urlsplit(self.path)
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if u.path.startswith("/v1/"):
                if self.headers["x-api-key"] != "sk-gut":
                    return self.out(401, b'{"error":{"message":"invalid x-api-key"}}')
                if not raw:
                    return self.out(200, b"{}")
                if not w.credit:
                    return self.out(400, b'{"error":{"message":"Your credit balance is too low"}}')
                for t, code in list(getattr(w, "haiku_down", {}).items()):  # Text in der Anfrage -> Fehler von Haiku
                    if t in raw.decode(): w.haiku_down.pop(t); return self.out(code, b'{"error":{"message":"gerade nicht"}}')
                r = haiku_api(w, json.loads(raw))
                return self.out(200, json.dumps(dict(stop_reason="end_turn", usage=dict(input_tokens=1000, output_tokens=100),
                    content=[dict(type="thinking", thinking="", signature="x"), dict(type="text", text=json.dumps(r))])).encode())
            p = dict(urllib.parse.parse_qsl(u.query))
            if u.path.startswith("/api/SynologyDrive/default/v"):
                try:
                    r = official_api(w, u.path[27:29], self.command, u.path[30:], p, self.headers, raw)
                except Err as e:
                    return self.out(401 if e.args[0] == 1002 else 200, json.dumps(dict(success=False, error=dict(code=e.args[0]))).encode())
                if r is None: return self.out(404, b"<html>Not found</html>", "text/html")
                return self.out(200, r, "application/octet-stream") if isinstance(r, bytes) else self.out(200, json.dumps(dict(success=True, data=r)).encode())
            up, ct = None, self.headers.get("Content-Type") or ""
            if ct.startswith("multipart"):
                b = ct.split("boundary=")[1].encode()
                up = raw.split(b"--" + b)[1].split(b"\r\n\r\n", 1)[1][:-2]
            elif raw:
                p.update(urllib.parse.parse_qsl(raw.decode()))
            try:
                r = drive_api(w, p, u.path, up)
            except Err as e:
                return self.out(200, json.dumps(dict(success=False, error=dict(code=e.args[0]))).encode())
            if isinstance(r, bytes):
                return self.out(200, r, "application/octet-stream")
            self.out(200, json.dumps(dict(success=True, data=r)).encode())
        do_GET = do_POST = do_PUT = go
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_port
