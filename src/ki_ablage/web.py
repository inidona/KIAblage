"""Befehle der Einstellungsseite. Erreichbar nur ueber einen Unix-Socket, den ui/index.cgi benutzt.

Wer angemeldet ist, prueft index.cgi mit authenticate.cgi von DSM. Der Socket gehoert dem Paketbenutzer
und ist fuer andere gesperrt, deshalb darf dieses Modul dem uebergebenen Namen vertrauen.
"""
import json
import os
import socketserver
import threading

from . import search
from .drive import Drive, DriveError, find_dsm, is_dir
from .engine import layout
from .haiku import Haiku, HaikuBad, HaikuPause
from .spending import OFF
from .hub import group_id, group_names, is_admin, people


def like(text, *columns):
    """Suchbedingung fuer SQL. Platzhalterzeichen im Suchtext zaehlen als normale Zeichen."""
    text = str(text or "").strip()
    if not text:
        return "", []
    for c in "\\%_":
        text = text.replace(c, "\\" + c)
    return " AND (" + " OR ".join(c + " LIKE ? ESCAPE '\\'" for c in columns) + ")", ["%" + text + "%"] * len(columns)


def count(b, key, default):
    return max(1, min(int(b.get(key) or default), 5000))


class App:
    def __init__(self, hub):
        self.hub = hub

    def state(self, e, user, b):
        c, s, g = e.cfg, e.store, self.hub.glob
        paths = [r["path"] for r in c["roots"]]  # Entferntes verschwindet sofort, auch wenn noch gearbeitet wird
        known = ",".join("?" * len(paths))
        cols, shown = "SELECT id,parent,name,status,note,updated", " FROM files WHERE status NOT IN ('Bestand','Steuerkopie') AND root IN (%s)" % known
        where, args = like(b.get("q"), "name", "parent", "note")
        args = paths + list(args)
        if b.get("status"):
            where, args = where + " AND status=?", args + [str(b["status"])]
        elif not b.get("all"):  # ein Fotoordner wuerde die Liste mit normalen Fotos fuellen
            where += " AND status NOT IN ('Foto','Übersprungen')"
        files = [dict(r) for r in s.q(cols + shown + where + " ORDER BY updated DESC LIMIT ?", *args, count(b, "limit", 200))]
        total = s.q("SELECT COUNT(*) n" + shown + where, *args)[0]["n"]
        recent = [dict(r) for r in s.q(cols + shown + " AND status NOT IN ('Foto','Übersprungen') ORDER BY updated DESC LIMIT 8", *paths)]
        lwhere, largs = like(b.get("log_q"), "text")
        if b.get("level"):
            lwhere, largs = lwhere + " AND level=?", largs + [str(b["level"])]
        logs = [dict(r) for r in s.q("SELECT * FROM log WHERE 1" + lwhere + " ORDER BY rowid DESC LIMIT ?", *largs, count(b, "log_limit", 200))]
        log_total = s.q("SELECT COUNT(*) n FROM log WHERE 1" + lwhere, *largs)[0]["n"]
        counts = {r["status"]: r["n"] for r in s.q("SELECT status, COUNT(*) n FROM files WHERE root IN (%s) GROUP BY status" % known, *paths)}
        admin = is_admin(user)
        return dict(config=dict(roots=[dict(r, layout=layout(r)) for r in c["roots"]], exclude=c["exclude"], budget=c["budget"], rename=c["rename"],
                                text_layer=c["text_layer"], db_backup=c["db_backup"], active=c["active"], interval=c["interval"], photos=c["photos"], crop=c["crop"], merge=c["merge"], guard=c["guard"], search=c["search"], spending=c["spending"],
                                has_password=bool(c["password"]), has_key=bool(c["api_key"])),
                    user=user, admin=dict(everyone=g["everyone"], users=g["users"], group=g["group"]) if admin else None,
                    state=e.state, watch=e.watch_ok, cost=s.cost(), files=files, total=total, recent=recent, counts=counts,
                    log=logs, log_total=log_total,
                    search=dict(read=e.index.count(), open=len(e.unread), why=e.deaf_search or ("" if search.ready() else "Die Suche läuft auf dieser NAS nicht, weil Bibliotheken fehlen.")))

    def search(self, e, user, b):
        if not e.cfg["search"]:
            raise ValueError("Die Suche ist unter Einstellungen ausgeschaltet.")
        if not search.ready():
            raise ValueError("Die Suche läuft auf dieser NAS nicht, weil Bibliotheken fehlen.")
        q, root = str(b.get("q") or "").strip()[:300], str(b.get("root") or "") or None
        if root and root not in [r["path"] for r in e.cfg["roots"]]:
            raise ValueError("Diesen Root-Ordner gibt es nicht mehr.")
        try:
            return e.answer(q, b.get("last") if isinstance(b.get("last"), dict) else None, root) if b.get("answer") else dict(hits=e.find(q, root))
        finally:
            search.release_later()

    def spending(self, e, user, b):
        """Stand einer laufenden Auswertung oder ihr Ergebnis."""
        job = e.spending.jobs.get(b["job"])
        if not job and not e.spending.on():
            raise ValueError(OFF)
        if not job:
            raise ValueError("Die Auswertung wurde unterbrochen. Stell die Frage noch einmal, fertige Auszüge kosten nichts mehr.")
        if job["error"]:
            raise ValueError(job["error"])
        if job["result"]:
            e.spending.jobs.pop(b["job"], None)  # nicht laenger im Speicher halten als noetig
        return dict(total=job["total"], done=job["done"], waiting=job["waiting"], result=job["result"])

    def people(self, e, user, b):
        if not is_admin(user):
            raise ValueError("Das dürfen nur Administratoren.")
        return dict(people=people(), groups=group_names())

    def access(self, e, user, b):
        if not is_admin(user):
            raise ValueError("Das dürfen nur Administratoren.")
        group = str(b.get("group") or "").strip()
        if group and group_id(group) is None:
            raise ValueError("Die Gruppe „%s“ gibt es in DSM nicht. Es wurde nichts geändert." % group)
        self.hub.set_access(bool(b["everyone"]), [str(u).strip() for u in b["users"] if str(u).strip()], group)
        return {}

    def password(self, e, user, b):
        """Prueft das DSM-Passwort und speichert es fuer die Arbeit im Hintergrund."""
        d = Drive(find_dsm(self.hub.glob["dsm_port"]), user, str(b["password"]), otp=b.get("otp") or None)
        d.login()
        try:
            d.labels()
        finally:
            d.logout()
        e.cfg.update(user=user, password=str(b["password"]), device_id=d.device_id or "")
        e.rescan()
        return {}

    def forget(self, e, user, b):
        e.cfg.update(password="", device_id="", active=False)
        e._drive = None
        e.rescan()
        return {}

    def save(self, e, user, b):
        roots = []
        for r in b["roots"]:
            p = "/" + str(r["path"]).strip().strip("/")
            parts = p.split("/")[1:]
            if ".." in parts or not (parts[0] == "mydrive" or parts[0] == "team-folders" and len(parts) > 1):
                raise ValueError("Ungültiger Ordner: " + p)
            roots.append(dict(path=p, new_folders=bool(r.get("new_folders")), health=bool(r.get("health")),
                              layout=r["layout"] if r.get("layout") in ("frei", "thema") else "jahr", target=str(r.get("target") or ""),
                              recursive=bool(r.get("recursive", bool(r.get("target")))),
                              exclude=[str(x).strip() for x in r.get("exclude") or [] if str(x).strip()]))
        for a in roots:
            for o in roots:
                if a is not o and (o["path"] + "/").startswith(a["path"] + "/"):
                    raise ValueError("Root-Ordner dürfen nicht ineinander liegen: %s und %s" % (a["path"], o["path"]))
        for a in roots:
            if a["target"] and not any(o is not a and o["path"] == a["target"] and not o["target"] for o in roots):
                raise ValueError("Das Ziel von %s muss ein anderer Root-Ordner sein, der selbst kein anderes Ziel hat." % a["path"])
        budget = float(b["budget"])
        if not 0 < budget <= 1000:
            raise ValueError("Das Monatsbudget muss zwischen 0 und 1000 $ liegen.")
        interval = int(b.get("interval", 5))
        if interval not in (5, 15, 60, 360, 1440):
            raise ValueError("Ungültiger Prüfabstand.")
        new = dict(interval=interval, photos=bool(b.get("photos", True)), crop=bool(b.get("crop", True)), merge=bool(b.get("merge", True)), guard=bool(b.get("guard", True)), search=bool(b.get("search", True)), spending=bool(b.get("spending") and b.get("search", True)), roots=roots, exclude=[str(x).strip() for x in b["exclude"] if str(x).strip()], budget=budget,
                   rename=bool(b["rename"]), text_layer=bool(b["text_layer"]), db_backup=bool(b["db_backup"]),
                   active=bool(b["active"]))
        if b.get("api_key"):
            new["api_key"] = str(b["api_key"]).strip()
            Haiku(new["api_key"]).check()
        if new["active"] and not (new.get("api_key") or e.cfg["api_key"]):
            raise ValueError("Zum Einschalten fehlt noch der API-Key.")
        if new["active"] and not e.cfg["password"]:
            raise ValueError("Zum Einschalten muss zuerst dein DSM-Passwort hinterlegt sein.")
        with self.hub.lock:
            for r in roots:
                if self.hub.claimed(e, r["path"]):
                    raise ValueError("Diesen Teamordner verwaltet schon ein anderer Benutzer: " + r["path"])
            if (new["roots"], new["exclude"]) != (e.cfg["roots"], e.cfg["exclude"]):
                e.spending.jobs.clear()  # fertige Ergebnisse koennten Ausgenommenes enthalten
            again = new["photos"] and not e.cfg["photos"]
            e.cfg.update(**new)
        if not new["search"]:
            e.unread = []
            e.index.clear()
        if not new["spending"]:
            e.spending.clear()
        if again:
            e.recheck_photos()
        threading.Thread(target=e.forget_roots, daemon=True).start()  # wartet, bis das laufende Dokument fertig ist
        e.rescan()
        return {}

    def testkey(self, e, user, b):
        Haiku(str(b.get("api_key") or "").strip() or e.cfg["api_key"]).check()
        return {}

    def browse(self, e, user, b):
        path, d = str(b.get("path") or ""), e.drive()
        if not path:
            return dict(folders=["/mydrive"] + ["/team-folders/" + n for n in d.team_folders()])
        return dict(folders=[path + "/" + i["name"] for i in d.list(path) if is_dir(i)])

    def undo(self, e, user, b):
        e.undo(str(b["id"]))
        return {}

    def redo(self, e, user, b):
        e.redo(str(b["id"]))
        e.rescan()
        return {}

    def isdoc(self, e, user, b):
        e.force_document(str(b["id"]))
        e.rescan()
        return {}

    def allow(self, e, user, b):
        e.allow(str(b["id"]))
        e.rescan()
        return {}

    def redoall(self, e, user, b):
        threading.Thread(target=e.redo_all, daemon=True).start()
        return {}

    def selftest(self, e, user, b):
        if b["root"] not in [r["path"] for r in e.cfg["roots"]]:
            raise ValueError("Bitte den Root-Ordner zuerst speichern.")
        return dict(steps=e.selftest(b["root"]))

    def scan(self, e, user, b):
        e.rescan(tell=True)
        return dict(older=sum(len(e.older(r["path"])) for r in e.cfg["roots"]))

    def look(self, e, user, b):
        return dict(changed=e.look())

    def adopt(self, e, user, b):
        """Mit "count" nur zaehlen, damit die Seite vorher fragen kann."""
        root = str(b["root"])
        if root not in [r["path"] for r in e.cfg["roots"]]:
            raise ValueError("Bitte den Root-Ordner zuerst speichern.")
        return dict(count=len(e.older(root)) if b.get("count") else e.adopt(root))

    def restore(self, e, user, b):
        e.restore_db()
        e.rescan()
        return {}


COMMANDS = {"state", "access", "people", "password", "forget", "save", "testkey", "browse", "undo", "redo", "isdoc", "allow",
            "redoall", "selftest", "scan", "adopt", "look", "restore", "search", "spending"}


def answer(app, msg):
    user, cmd = msg["user"], msg["cmd"]
    if not app.hub.allowed(user):
        return dict(error="Für dein Konto ist die KI-Ablage nicht freigegeben. Bitte einen Administrator darum.",
                    denied=True)
    if cmd not in COMMANDS:
        return dict(error="Unbekannter Befehl")
    try:
        return getattr(app, cmd)(app.hub.area(user), user, msg.get("body") or {})
    except (DriveError, HaikuPause, HaikuBad, ValueError) as e:
        return dict(error=str(e))
    except (KeyError, TypeError, AttributeError) as e:
        return dict(error="Unvollständige Anfrage: %r" % e)


def serve(app, path):
    class H(socketserver.StreamRequestHandler):
        timeout = 60

        def handle(self):
            res = answer(app, json.loads(self.rfile.readline(300000).decode()))
            self.wfile.write(json.dumps(res, ensure_ascii=False).encode())

    class S(socketserver.ThreadingUnixStreamServer):
        daemon_threads = True

    if os.path.exists(path):
        os.remove(path)
    srv = S(path, H)
    os.chmod(path, 0o600)
    return srv
