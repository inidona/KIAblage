"""Zugriff auf Synology Drive ueber die Web-API der NAS.

Es nutzt die offizielle Synology Office Suite API (/api/SynologyDrive/default/v3 bis v1), wo Drive sie anbietet, sonst die
internen Aufrufe SYNO.SynologyDrive.*, die Synology nicht oeffentlich dokumentiert. Der uebrige Code kennt nur die
internen Aufrufe, official() uebersetzt sie. Nach Aenderungen prueft dieses Modul nach, ob sie angekommen sind.
"""
import json
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

LABEL_COLORS = {"rot": "#FA8282", "gruen": "#94BF13", "blau": "#499DF2", "grau": "#A0A5AA"}
SESSION_CODES = {105, 106, 107, 119}
MISSING_API = {102}  # so antwortet DSM, solange das Paket Drive angehalten ist
OFFICIAL = "/api/SynologyDrive/default/%s/"
VERSIONS = ("v3", "v2", "v1")  # je nach Version von Drive
OFFICIAL_SESSION = {105, 106, 107, 119, 401, 1002}
RETRY = (2, 5)  # Sekunden vor dem zweiten und dritten Versuch, nur bei lesenden Aufrufen
LOGIN_ERRORS = {
    400: "Benutzername oder Passwort ist falsch.",
    401: "Das Konto ist deaktiviert.",
    402: "Dem Konto fehlt die Berechtigung.",
    403: "Für dieses Konto wird der 6-stellige Code der Zwei-Faktor-Anmeldung benötigt.",
    404: "Der 6-stellige Code ist falsch oder abgelaufen.",
    406: "Für dieses Konto muss erst die Zwei-Faktor-Anmeldung eingerichtet werden.",
    407: "DSM hat die Anmeldung vorübergehend gesperrt (automatische Blockierung).",
    408: "Das Passwort ist abgelaufen.",
    409: "Das Passwort ist abgelaufen.",
    410: "Das Passwort muss geändert werden.",
}


class DriveError(Exception):
    """login: Anmeldung abgelehnt. down: Drive oder DSM antwortet gerade nicht. Sonst liegt es am einzelnen Aufruf."""

    def __init__(self, message, code=None, login=False, down=False, refused=False):
        super().__init__(message)
        self.code, self.login, self.down = code, login, down
        self.refused = refused  # sicher nicht ausgefuehrt, ein anderer Weg darf es also versuchen


def _local_ssl():
    # Nur fuer Verbindungen der NAS mit sich selbst: Das DSM-Zertifikat passt nie zu 127.0.0.1.
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_opener = urllib.request.build_opener(
    urllib.request.ProxyHandler({}), _NoRedirect, urllib.request.HTTPSHandler(context=_local_ssl())
)


def find_dsm(extra=None):
    """Sucht die DSM-Adresse, ausschliesslich auf dieser NAS."""
    cand = [("http", 5000), ("https", 5001)]
    try:
        with open("/etc/synoinfo.conf", encoding="utf-8", errors="replace") as f:
            for line in f:
                m = re.match(r'^(\w*port\w*dsm\w*|\w*dsm\w*port\w*)="?(\d{2,5})"?', line)
                if m:
                    cand += [("http", int(m.group(2))), ("https", int(m.group(2)))]
    except OSError:
        pass
    if extra:
        cand = [("http", int(extra)), ("https", int(extra))] + cand
    for scheme, port in cand:
        base = "%s://127.0.0.1:%d" % (scheme, port)
        try:
            url = base + "/webapi/query.cgi?api=SYNO.API.Info&version=1&method=query&query=SYNO.API.Auth"
            with _opener.open(url, timeout=5) as r:
                if json.loads(r.read().decode()).get("success"):
                    return base
        except (OSError, ValueError):
            continue
    raise DriveError("DSM antwortet auf dieser NAS nicht. Nutzt du einen eigenen DSM-Port? "
                     "Dann trage ihn als \"dsm_port\" in die Datei global.json ein.", down=True)


def is_dir(item):
    return any(str(item.get(k) or "").lower() in ("dir", "folder", "directory") for k in ("type", "content_type"))


def item_id(item):
    v = item.get("file_id") or item.get("id")
    if v is None:
        raise DriveError("Drive liefert keine Datei-ID. Felder: " + ", ".join(sorted(item)))
    return str(v)


def item_mtime(item):
    try:
        return int(item.get("modified_time") or item.get("mtime") or item.get("change_time") or 0)
    except (TypeError, ValueError):
        return 0


def as_text(s):
    """DSM liest Parameter als JSON: Aus '2025-09-30 Rechnung.pdf' wuerde die Zahl 2025. Als JSON-Text bleibt es Text.

    Namen, die mit einem Buchstaben beginnen, gehen wie bisher unveraendert durch.
    """
    return s if s[:1].isalpha() and s not in ("true", "false", "null") else json.dumps(s, ensure_ascii=False)


def multipart(form, name, content):
    """Ein Formular mit Feldern und danach der Datei."""
    b = uuid.uuid4().hex
    safe = name.replace("\\", "_").replace('"', "_").replace("\r", "_").replace("\n", "_")
    head = "".join('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, k, v) for k, v in form.items())
    head += ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\n'
             "Content-Type: application/octet-stream\r\n\r\n" % (b, safe))
    return head.encode() + content + ("\r\n--%s--\r\n" % b).encode(), "multipart/form-data; boundary=" + b


def _zipped(endpoint):
    return endpoint.lower().rsplit(".", 1)[-1] in ("zip", "docx", "xlsx", "pptx")


def official(p, label_name):
    """Uebersetzt einen internen Aufruf: (Name, Verb, Adresse, Query, JSON-Inhalt, Formularfelder) oder None."""
    api, m = p.get("api"), p.get("method")
    q = lambda *keys: {k: p[k] for k in keys if k in p}
    if api == "SYNO.SynologyDrive.TeamFolders" and m == "list":
        return "Team-Ordner", "GET", "team-folder", dict(q("offset", "limit", "sort_direction"), sort_by="name"), None, None
    if api == "SYNO.SynologyDrive.Labels" and m == "list":
        return "Labels lesen", "GET", "labels", {}, None, None
    if api == "SYNO.SynologyDrive.Labels" and m == "create":
        return "Labels anlegen", "POST", "labels", {}, q("name", "color"), None
    if api != "SYNO.SynologyDrive.Files":
        return None
    if m == "list":
        return "Ordner lesen", "POST", "files/list", q("path", "offset", "limit", "sort_by", "sort_direction"), {}, None
    if m == "download":
        return "Herunterladen", "POST", "files/download", {}, q("files"), None
    if m == "upload":
        return "Hochladen", "PUT", "files/upload", {}, None, q("path", "type", "conflict_action")
    if m == "create":
        return "Ordner anlegen", "POST", "files", q("path", "type", "conflict_action"), {}, None
    if m == "update":
        return "Umbenennen", "PUT", "files", q("path"), q("name"), None
    if m == "move":
        return "Verschieben", "POST", "files/move", {}, q("files", "to_parent_folder", "conflict_action"), None
    if m == "label":
        labels = [dict(name=label_name(l["label_id"]), action=l["action"]) for l in p["labels"]]
        return "Labels setzen", "POST", "files/label", {}, dict(q("files"), labels=labels), None
    return None


class Drive:
    def __init__(self, base, user, password, device_id=None, otp=None):
        self.base, self.user, self.password = base, user, password
        self.device_id, self.otp = device_id, otp
        self.sid = None
        self.on_change = lambda params: None  # vor jeder Aenderung an Dateien
        self._lock = threading.RLock()
        self.official = None  # None: noch nicht geprueft
        self.avoid = set()  # Aufrufe, die in dieser Sitzung nur intern klappen
        self._names, self._checked = {}, 0.0
        self._api = None  # (Adresse, eigene Sitzung) der offiziellen API
        self.why = ""  # warum es sie hier nicht gibt

    # -- Transport ---------------------------------------------------------
    def _http(self, verb, endpoint, query=None, form=None, body=None, ctype=None, timeout=120, raw=False, cookie=None, base=None):
        def enc(d):
            return "&".join("%s=%s" % (k, urllib.parse.quote(v if isinstance(v, str) else json.dumps(v), safe=""))
                            for k, v in d.items())
        url = (base or self.base) + (endpoint if endpoint[0] == "/" else "/webapi/" + endpoint)
        if query:
            url += "?" + enc(query)
        data = body
        if form is not None:
            data, ctype = enc(form).encode(), "application/x-www-form-urlencoded"
        req = urllib.request.Request(url, data=data, method=verb)
        if ctype:
            req.add_header("Content-Type", ctype)
        if cookie is not None:
            req.add_header("Cookie", cookie)
            req.add_header("Accept", "application/octet-stream" if raw else "application/json")
        try:
            with _opener.open(req, timeout=timeout) as r:
                content, rtype = r.read(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            code = e.code
            if cookie is not None:  # die offizielle API nennt den Grund auch bei HTTP-Fehlern als JSON
                try:
                    code = json.loads(e.read().decode("utf-8"))["error"]["code"]
                except (OSError, ValueError, KeyError, TypeError):
                    pass
            raise DriveError("DSM antwortet mit HTTP-Fehler %d." % e.code, code, down=e.code >= 500,
                             refused=e.code < 500)
        except (OSError, socket.timeout) as e:
            raise DriveError("DSM ist nicht erreichbar: %s" % e, down=True)
        if raw and "json" not in rtype:
            return content
        try:
            res = json.loads(content.decode("utf-8"))
        except ValueError:
            if raw:
                return content
            raise DriveError("Unerwartete Antwort von DSM (%s)." % (rtype or "ohne Typ"))
        if raw and not (isinstance(res, dict) and res.get("success") is False):
            return content
        if not res.get("success"):
            err = res.get("error") or {}
            raise DriveError("DSM-Fehler %s: %s" % (err.get("code"), json.dumps(err, ensure_ascii=False)[:300]),
                             err.get("code"), down=err.get("code") in MISSING_API, refused=True)
        return res.get("data") or {}

    def login(self):
        form = {"api": "SYNO.API.Auth", "version": "6", "method": "login", "account": self.user,
                "passwd": self.password, "session": "SynologyDrive", "format": "sid"}
        if self.otp:
            form.update(otp_code=self.otp, enable_device_token="yes", device_name="KI-Ablage")
        elif self.device_id:
            form.update(device_id=self.device_id, device_name="KI-Ablage")
        try:
            data = self._http("POST", "entry.cgi", form=form, timeout=30)
        except DriveError as e:
            if e.code in LOGIN_ERRORS:
                raise DriveError(LOGIN_ERRORS[e.code], e.code, login=True)
            raise
        self.sid = data.get("sid")
        self.device_id = data.get("did") or data.get("device_id") or self.device_id
        self.otp = None
        if not self.sid:
            raise DriveError("DSM hat keine Sitzung geliefert.")

    def logout(self):
        if self.sid:
            try:
                self._http("POST", "entry.cgi", query={"_sid": self.sid}, timeout=10,
                           form={"api": "SYNO.API.Auth", "version": "6", "method": "logout",
                                 "session": "SynologyDrive"})
            except DriveError:
                pass
            self.sid = None
        self._leave_official()

    def call(self, verb, params, endpoint="entry.cgi", **kw):
        """Lesende Aufrufe wiederholt die App bei einem kurzen Ausfall selbst.

        Aenderungen nie blind: Sie koennten angekommen sein. Das klaert der naechste Durchlauf anhand des Stands.
        """
        if verb != "GET" and params.get("api") == "SYNO.SynologyDrive.Files" and params.get("method") != "label":
            self.on_change(params)
        for wait in (RETRY if verb == "GET" else ()) + (None,):
            try:
                return self._call(verb, params, endpoint, **kw)
            except DriveError as e:
                if not e.down or wait is None:
                    raise
            time.sleep(wait)

    def _call(self, verb, params, endpoint, **kw):
        with self._lock:
            for attempt in (0, 1):
                if not self.sid:
                    self.login()
                try:
                    return self._send(verb, params, endpoint, **kw)
                except DriveError as e:
                    if attempt or e.code not in SESSION_CODES:
                        raise
                    self.sid = None

    def _send(self, verb, params, endpoint, **kw):
        new = official(params, self._label_name) if self._has_official(params) else None
        if not new or new[0] in self.avoid:
            return self._internal(verb, params, endpoint, **kw)
        try:
            r = self._official(new, **kw)
            if new[0] != "Herunterladen" or r[:4] != b"PK\x03\x04" or _zipped(endpoint):
                return r
        except DriveError as e:
            if verb != "GET" and not e.refused:  # vielleicht doch ausgefuehrt: jetzt nichts wiederholen
                self.avoid.add(new[0])
                raise
        r = self._internal(verb, params, endpoint, **kw)
        self.avoid.add(new[0])  # erst jetzt: Scheitert auch der interne Aufruf, lag es nicht an der Schnittstelle
        return r

    def _internal(self, verb, params, endpoint, fields=None, **kw):
        if "name" in params:
            params = dict(params, name=as_text(params["name"]))
        if fields is not None:
            kw["body"], kw["ctype"] = multipart({}, *fields)
        if verb == "POST" and "body" not in kw:
            return self._http(verb, endpoint, query={"_sid": self.sid}, form=params, **kw)
        return self._http(verb, endpoint, query=dict(params, _sid=self.sid), **kw)

    def _official(self, new, fields=None, **kw):
        _, verb, path, query, content, form = new
        if form is not None:
            kw["body"], kw["ctype"] = multipart(form, *fields)
        elif content is not None:
            kw["body"], kw["ctype"] = json.dumps(content).encode(), "application/json"
        for again in (False, True):
            base, prefix, sid = self._api
            try:
                return self._http(verb, prefix + path, query=query, cookie="id=" + sid, base=base, **kw)
            except DriveError as e:  # abgelaufene Sitzung: der Aufruf wurde nicht ausgefuehrt
                if again or e.down or e.code not in OFFICIAL_SESSION:
                    raise
                self._api = (base, prefix, self._official_login(base, prefix))

    def _has_official(self, params):
        """Sucht die offizielle API einmal, bei Nein taeglich erneut: Drive kann inzwischen aktualisiert sein."""
        if not params.get("api", "").startswith("SYNO.SynologyDrive."):
            return False
        if self.official is None or not self.official and time.time() - self._checked > 86400:
            self._checked = time.time()
            self._api = self._find_official()
            self.official = bool(self._api)
            self.avoid.clear()
        return self.official

    def _find_official(self):
        why = []
        for base in [self.base] + ["https://127.0.0.1:%d" % p for p in (5001, 443) if not self.base.endswith(":%d" % p)]:
            for v in VERSIONS:
                prefix, sid, step = OFFICIAL % v, None, "Anmeldung"
                try:
                    sid = self._official_login(base, prefix)
                    step = "Labels lesen"
                    if isinstance(self._http("GET", prefix + "labels", cookie="id=" + sid, base=base, timeout=15).get("items"), list):
                        self.why = ""
                        return base, prefix, sid
                    reason = "unerwartete Antwort"
                except (DriveError, AttributeError) as e:
                    reason = str(e)
                    if sid is None and getattr(e, "down", False):  # hier antwortet niemand
                        why.append("Port %s: %s" % (base.rsplit(":", 1)[1], reason))
                        break
                if sid:
                    self._official_logout(base, prefix, sid)
                why.append("Port %s, %s, %s: %s" % (base.rsplit(":", 1)[1], v, step, reason))
        self.why = " · ".join(why)
        return None

    def _official_login(self, base, prefix):
        body = {"format": "sid", "account": self.user, "passwd": self.password}
        if self.device_id:
            body.update(device_id=self.device_id, device_name="KI-Ablage")
        d = self._http("POST", prefix + "login", body=json.dumps(body).encode(), ctype="application/json", cookie="",
                       base=base, timeout=15)
        if not isinstance(d, dict) or not d.get("sid"):
            raise DriveError("keine Sitzung erhalten", refused=True)
        return str(d["sid"])

    def _official_logout(self, base, prefix, sid):
        try:
            self._http("POST", prefix + "logout", body=json.dumps({"_sid": sid}).encode(), ctype="application/json",
                       cookie="id=" + sid, base=base, timeout=10)
        except DriveError:
            pass

    def _leave_official(self):
        if self._api:
            self._official_logout(*self._api)
        self._api, self.official = None, None

    def _label_name(self, label_id):
        if label_id not in self._names:
            self.labels()
        return self._names[label_id]

    def distrust(self, name):
        """Die offizielle API meldete Erfolg, die Aenderung kam aber nicht an: naechstes Mal intern."""
        if self.official:
            self.avoid.add(name)

    def recheck(self):
        """Im Selbsttest neu suchen, wenn es bisher nicht oder nur teilweise klappt."""
        if not self.official or self.avoid:
            self._leave_official()

    def interface(self):
        if not self.official:
            return "interne Aufrufe"
        return "offizielle Synology-API " + self._api[1].split("/")[-2] + (", intern nur: " + ", ".join(sorted(self.avoid)) if self.avoid else "")

    def is_admin(self):
        d = self.call("GET", {"api": "SYNO.FileStation.Info", "version": "2", "method": "get"})
        return d.get("is_manager") is True

    # -- Dateien -----------------------------------------------------------
    @staticmethod
    def _files(method, **kw):
        return dict({"api": "SYNO.SynologyDrive.Files", "version": "2", "method": method}, **kw)

    def list(self, path):
        out, seen, offset = [], set(), 0
        while True:
            d = self.call("GET", self._files("list", path=path, offset=offset, limit=1000,
                                             sort_by="name", sort_direction="asc"))
            items = d.get("items")
            if items is None:
                raise DriveError("Drive liefert keine Dateiliste. Felder: " + ", ".join(sorted(d)))
            new = [i for i in items if item_id(i) not in seen]
            seen.update(item_id(i) for i in new)
            out += new
            offset += len(items)
            if not new or len(items) < 1000:
                return out

    def find(self, parent, name):
        for i in self.list(parent):
            if i.get("name") == name:
                return i
        return None

    def _wait(self, parent, fid, name=None, timeout=20):
        end = time.time() + timeout
        while True:
            for i in self.list(parent):
                if item_id(i) == fid and (name is None or i.get("name") == name):
                    return i
            if time.time() > end:
                return None
            time.sleep(0.5)

    def team_folders(self):
        d = self.call("GET", {"api": "SYNO.SynologyDrive.TeamFolders", "version": "1", "method": "list",
                              "sort_direction": "asc", "sort_by": "owner", "offset": 0, "limit": 1000})
        return [i["name"] for i in d.get("items") or [] if i.get("name")]

    def download(self, fid, name):
        return self.call("GET", self._files("download", files=["id:" + fid], force_download=True,
                                            json_error=True, _dc=str(int(time.time() * 1000))),
                         endpoint="entry.cgi/" + urllib.parse.quote(name, safe=""), timeout=600, raw=True)

    def upload(self, parent, name, content, conflict):
        """conflict: 'version' (neue Version derselben Datei) oder 'autorename'."""
        return self.call("POST", self._files("upload", path=parent + "/" + name, type="file",
                                             conflict_action=conflict),
                         fields=(name, content), timeout=600)

    def ensure_folder(self, root, rel):
        """Legt fehlende Ebenen unter root an. Gibt den vollen Pfad zurueck."""
        path = root
        for part in [p for p in rel.split("/") if p]:
            hit = next((i for i in self.list(path) if is_dir(i) and i.get("name", "").casefold() == part.casefold()),
                       None)
            if hit:
                path += "/" + hit["name"]
                continue
            self.call("PUT", self._files("create", path=path + "/" + part, type="folder",
                                         conflict_action="autorename"))
            for _ in range(20):
                if self.find(path, part):
                    break
                time.sleep(0.5)
            else:
                self.distrust("Ordner anlegen")
                raise DriveError("Ordner ließ sich nicht anlegen: %s/%s" % (path, part))
            path += "/" + part
        return path

    def rename(self, parent, fid, name):
        """Scheitert das Umbenennen, bekommt die Datei ihren alten Namen zurueck."""
        before = self._wait(parent, fid, timeout=0)
        self.call("POST", self._files("update", path="id:" + fid, name=name))
        if self._wait(parent, fid, name):
            return
        self.distrust("Umbenennen")
        now, old = self._wait(parent, fid, timeout=0), (before or {}).get("name")
        got = now.get("name") if now else "nicht mehr auffindbar"
        if now and old and got != old:
            self.call("POST", self._files("update", path="id:" + fid, name=old))
            got += ", alter Name " + ("wiederhergestellt" if self._wait(parent, fid, old) else "NICHT wiederhergestellt")
        raise DriveError("Umbenennen kam in Drive nicht an: %s (Drive machte daraus: %s)" % (name, got))

    def move(self, fid, dest):
        self.call("POST", self._files("move", files=["id:" + fid], to_parent_folder=dest,
                                      conflict_action="autorename"))
        item = self._wait(dest, fid)
        if not item:
            self.distrust("Verschieben")
            raise DriveError("Verschieben kam in Drive nicht an: " + dest)
        return item

    # -- Labels ------------------------------------------------------------
    def labels(self):
        d = self.call("GET", {"api": "SYNO.SynologyDrive.Labels", "version": "1", "method": "list"})
        found = {i["name"]: str(i["label_id"]) for i in d.get("items") or []}
        self._names = {i: n for n, i in found.items()}
        return found

    def create_label(self, name, color):
        d = self.call("PUT", {"api": "SYNO.SynologyDrive.Labels", "version": "1", "method": "create",
                              "name": name, "color": LABEL_COLORS[color]})
        self._names[str(d["label_id"])] = name
        return str(d["label_id"])

    def set_labels(self, fid, label_ids, action="add"):
        if label_ids:
            self.call("POST", self._files("label", files=["id:" + fid],
                                          labels=[{"action": action, "label_id": i} for i in label_ids]))
