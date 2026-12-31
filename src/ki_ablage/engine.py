"""Ablauf: neue Dateien finden, auslesen, entscheiden, einsortieren, aus Korrekturen lernen."""
import collections
import datetime
import json
import os
import re
import threading
import time
import unicodedata

from . import doctext, guard, photo, search, watch
from .drive import Drive, DriveError, find_dsm, is_dir, item_id, item_mtime
from .spending import PAGES as READ_PAGES, Spending, mask  # so viele Seiten je PDF liest auch die Suche, sonst passt die Pruefsumme nicht
from .haiku import RULES_VERSION, THEMES, THEMES_FREE, Haiku, HaikuBad, HaikuPause
from .tree import Tree

INBOX, BACKUP = "_Inbox", "_Backup"
CHECK, TAXCHECK = "Prüfen", "Steuerjahr prüfen"
OFFICE = {"docx", "xlsx", "pptx"}
TEXT = {"txt", "md", "csv"}
READABLE = {"pdf"} | OFFICE | TEXT | photo.IMAGES
PHOTO = "Foto"
DBFILE = "KI-Ablage-Sicherung.db"
JUNK = re.compile(r"^(~\$|\.|desktop\.ini$|thumbs\.db$)|\.(tmp|part|crdownload|lnk|url|download)$", re.I)
YEAR = re.compile(r"^(19|20)\d\d$")
CLASSIFY_PAGES, OCR_PAGES, OCR_CHUNK, MAX_LABELS = 15, 60, 6, 60
FAST, NIGHTLY = 60, 86400
PHOTO_WAIT, BURST, PAGES = 90, 300, 12  # auf weitere Fotos warten, groesster Abstand und Seitenzahl eines Dokuments
COLLECT, COLLECT_MAX = 5, 30  # nach einer Meldung kurz sammeln, bei Dauerbetrieb hoechstens so lange
CLOSED = 20  # Ruhezeit einer Datei, deren Ende der Kernel gemeldet hat; sonst FAST
PROBE = 10  # so lange wartet der Selbsttest auf die Meldung
POLL, POLL_FOR = 10, 300  # gemeldete Datei fehlt noch in Drive: so oft und so lange nachsehen
SEARCHABLE = ("Einsortiert", "Gelabelt", "Von dir abgelegt", "Inbox", "Bestand", "Rückgängig")
ANSWER_DOCS, ANSWER_SCANS, ANSWER_LIST = 30, 5, 1500  # gelesene Dokumente je Antwort, davon ganze Scans, Laenge der Liste zur Auswahl
AGAIN = (60, 180, 600, 3600)  # Drive kennt neue Dateien oft erst nach der Sofortmeldung: noch einmal nachsehen


def norm(s):
    return re.sub(r"[\W_]+", "", (s or "").casefold())


def clean_name(s, limit=110):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", s or "")
    return re.sub(r"\s+", " ", s).strip(" .")[:limit].strip(" .")


def month_only(s):
    """'2026-11' oder '2026-11-00': Im Dokument stehen nur Monat und Jahr."""
    return bool(re.match(r"\d{4}-\d\d(-00)?$", s or ""))


def valid_date(s):
    """Nennt das Dokument nur den Monat, zaehlt dessen erster Tag."""
    try:
        d = datetime.date.fromisoformat(s[:7] + "-01" if month_only(s) else s or "")
    except ValueError:
        return None
    return d if 1950 <= d.year <= datetime.date.today().year + 1 else None


def split_year(folder):
    """'Haus/Strom/2026' -> ('Haus/Strom', True)"""
    parts = folder.split("/")
    if YEAR.match(parts[-1]):
        return "/".join(parts[:-1]), True
    return folder, False


COPY = "Steuerkopie"  # auch die Kopien fuer die Krankenkasse
HEALTH = "Krankenkasse"
MOVED = "Liegt nicht mehr in _Inbox, der neue Ort wird gesucht"
GONE = 90  # so lange muss eine Datei fehlen: Wer waehrend des Lesens verschiebt, soll nicht als geloescht gelten
TYPE_FOLDER = {"Rechnung": "Rechnungen", "Mahnung": "Rechnungen", "Quittung": "Rechnungen", "Vertrag": "Verträge",
               "Police": "Verträge", "Bescheid": "Bescheide", "Kontoauszug": "Kontoauszüge",
               "Gehaltsabrechnung": "Gehaltsabrechnungen", "Bescheinigung": "Bescheinigungen", "Befund": "Befunde", "Rezept": "Rezepte",
               "Brief": "Briefe", "Angebot": "Angebote", "Anleitung": "Anleitungen", "Sonstiges": "Sonstiges"}
TYPE_NAMES = {v.casefold(): v for v in TYPE_FOLDER.values()}


def layout(conf):
    """'jahr' = Jahr/Dokumentart/Thema, 'thema' = Jahr/Thema/Dokumentart, 'frei' = vorhandene Ordner"""
    return conf.get("layout", "jahr" if conf.get("new_folders") else "frei")


def by_year(conf):
    return layout(conf) in ("jahr", "thema")


def arrange(conf, year, kind, theme):
    """Setzt den Ordner aus seinen Teilen zusammen."""
    if layout(conf) != "thema":
        return "%s/%s/%s" % (year, kind, theme)
    parts = theme.split("/")
    if parts[0].casefold() == "steuer":  # JJJJ/Steuer gehoert den Steuerkopien
        parts[0] = "Finanzamt"
    elif parts[0].casefold() == HEALTH.casefold():
        parts[0] = "Krankenversicherung"
    return "/".join([str(year)] + parts + [kind])


def split_layout(rel):
    """'2026/Rechnungen/Haus/Garten' und '2026/Haus/Garten/Rechnungen' -> ('Rechnungen', 'Haus/Garten')"""
    parts, kind = [p for p in rel.split("/") if p], None
    if parts and YEAR.match(parts[0]):
        parts = parts[1:]
    if parts and parts[0].casefold() in TYPE_NAMES:
        kind = TYPE_NAMES[parts[0].casefold()]
        parts = parts[1:]
    elif len(parts) > 1 and parts[-1].casefold() in TYPE_NAMES:
        kind = TYPE_NAMES[parts[-1].casefold()]
        parts = parts[:-1]
    return kind, split_year("/".join(parts))[0] if parts else ""


def topic(conf, rel):
    """Der Teil des Ordners, der gelernt wird: ohne Jahr und, bei Jahresstruktur, ohne Dokumentart."""
    return split_layout(rel)[1] if by_year(conf) else split_year(rel)[0]


def excluded(path, rules):
    """Regeln: ein Ordnername, ein Teilpfad (Haus/Geheim) oder ein ganzer Pfad, auch so, wie ihn die Oberflaeche zeigt."""
    parts = [p.casefold() for p in path.split("/") if p]
    for r in rules:
        want = [p.strip() for p in r.casefold().split("/") if p.strip()]
        if want and want[0] == "meine ablage":
            want[0] = "mydrive"
        if not want:
            continue
        if want[0] in ("mydrive", "team-folders"):
            if parts[:len(want)] == want:
                return True
        elif any(parts[i:i + len(want)] == want for i in range(len(parts) - len(want) + 1)):
            return True
    return False


def tax_labels(facts):
    """Labels fuer die Steuer. Privat zaehlt meist das Zahlungsjahr, das oft nicht im Dokument steht."""
    cat = facts.get("tax_category", "keine")
    if cat == "keine":
        return []
    day, year = valid_date(facts.get("date")), facts.get("tax_year") or ""
    out = [] if cat == "Sonstiges" else [cat]
    if YEAR.match(year):
        return ["Steuer " + year] + out
    if not day:
        return [TAXCHECK] + out
    return ["Steuer %d" % day.year] + out + ([TAXCHECK] if day.month in (1, 12) else [])


def tax_folder(facts, mtime):
    """Ordner der Steuerkopie, z. B. '2026/Steuer', oder None. Das Jahr ist dasselbe wie im Label."""
    if (facts or {}).get("tax_category", "keine") == "keine":
        return None
    day, year = valid_date(facts.get("date")), facts.get("tax_year") or ""
    if not YEAR.match(year):
        year = str(day.year if day else time.localtime(mtime or time.time()).tm_year)
    return year + "/Steuer"


def health_claim(facts):
    """Bei der Krankenversicherung einzureichen? Aelteres ohne diese Angabe: Rechnungen mit erkanntem Arzt."""
    facts = facts or {}
    kind = facts.get("doc_type")
    return kind != "Mahnung" and bool(facts.get("health_claim", kind in ("Rechnung", "Quittung") and facts.get("doctor")))


def copy_folder(conf, facts, mtime):
    """Wohin zusaetzlich eine Kopie gehoert: JJJJ/Krankenkasse (nach Rechnungsdatum), JJJJ/Steuer oder None."""
    if conf.get("health") and health_claim(facts):
        day = valid_date(facts.get("date"))
        return "%d/%s" % (day.year if day else time.localtime(mtime or time.time()).tm_year, HEALTH)
    return tax_folder(facts, mtime)


def in_tax_folder(conf, rel):
    """Liegt der Ordner in JJJJ/Steuer oder JJJJ/Krankenkasse? Dort sortiert und lernt die App nichts."""
    parts = rel.split("/")
    return by_year(conf) and len(parts) > 1 and bool(YEAR.match(parts[0])) and parts[1].casefold() in ("steuer", HEALTH.casefold())


def by_rule(facts, examples):
    """Sichere Zuordnung aus Faellen, die der Nutzer selbst abgelegt hat."""
    mine = [e for e in examples if e["source"] == "user"]
    ref = norm(facts.get("reference"))
    if len(ref) >= 5 and not facts.get("sender_is_intermediary"):
        hit = {e["folder"] for e in mine if norm(e["facts"].get("reference")) == ref
               and not e["facts"].get("sender_is_intermediary")}
        if len(hit) == 1:
            return hit.pop(), "gleiche Vertrags- oder Kundennummer"
    if norm(facts.get("provider")) and norm(facts.get("subject")):
        def key(f):
            return norm(f.get("provider")), norm(f.get("subject")), norm(f.get("person"))
        hit = {e["folder"] for e in mine if key(e["facts"]) == key(facts)}
        if len(hit) == 1:
            return hit.pop(), "gleicher Anbieter, gleiches Thema und gleiche Person"
    return None, None


def similar(facts, examples, limit=12):
    def score(e):
        f, s = e["facts"], 2 if e["source"] == "user" else 0
        for k, w in (("provider", 5), ("subject", 4), ("reference", 4), ("sender", 2), ("person", 1), ("doc_type", 1)):
            if norm(f.get(k)) and norm(f.get(k)) == norm(facts.get(k)):
                s += w
        return s
    return sorted(examples, key=score, reverse=True)[:limit]


def is_image(f):
    return f["name"].rsplit(".", 1)[-1].lower() in photo.IMAGES


class Engine:
    def __init__(self, cfg, store, var, port=lambda: None, allowed=lambda: True):
        self.port, self.allowed = port, allowed
        self.cfg, self.store, self.var = cfg, store, var
        self.lock = threading.RLock()  # schuetzt alle Aenderungen in Drive
        self.wake = threading.Event()
        self.dirty_at = self.dirty_since = 0.0
        self.heard, self.heard_lock = {}, threading.Lock()  # (Ordner, Name) -> [erste Meldung, letzte Meldung, in Drive gesehen]
        self.probe, self.deaf = None, False  # Messung im Selbsttest; Meldungen kommen nachweislich nicht an
        self.state, self.pause_until, self.watch_ok = "Noch nicht eingerichtet", 0.0, False
        self._drive = self._watcher = None
        self._watch_key, self.tree = None, Tree()
        self._mine, self.watch_text = None, ""
        self.copy_retry = {}
        self.walk_time, self.state_error = 0.0, None
        self.again = []
        self.first_seen, self.arrival, self.sorted_images = {}, {}, {}
        self.gone, self.plain_photos = set(), 0
        self.nested = {}  # Root-Ordner -> wann wieder nach _Backup/_Backup sehen
        self.cleared = set()  # Fotoordner, deren altes Backup schon umgezogen ist
        self.tell, self.skipped = False, 0
        self.missing, self.looked = {}, 0.0
        self.index, self.unread, self.deaf_search = search.Index(os.path.join(var, "suche.db")), [], ""
        self.spending = Spending(self)
        self.epoch = 0  # zaehlt Eingriffe aus der Oberflaeche, die eine laufende Dateiliste veralten lassen

    # -- Verbindungen ------------------------------------------------------
    def drive(self):
        key = (self.cfg["user"], self.cfg["password"])
        if not all(key):
            raise DriveError("Dein DSM-Passwort ist noch nicht hinterlegt.")
        if not self._drive or (self._drive.user, self._drive.password) != key:
            self._drive = Drive(find_dsm(self.port()), *key, device_id=self.cfg["device_id"] or None)
            self._drive.on_change = self.own_change
        return self._drive

    def own_change(self, p):
        """Eigene Aenderungen sofort vormerken, nicht erst auf die Meldung des Kernels warten."""
        if p.get("to_parent_folder"):
            self.tree.touch(p["to_parent_folder"])
        for x in [p.get("path") or ""] + list(p.get("files") or []):
            if x.startswith("id:"):
                self.tree.touch_file(x[3:])
            elif x:
                self.tree.touch(x.rsplit("/", 1)[0])

    def changed_on_disk(self, folder):
        if folder is None:
            self.tree.lost()
        else:
            self.deaf = False
        for path in self.drive_paths(folder):
            self.tree.touch(path)
            if self.probe and self.probe[2] is None and self.key(path, "") == self.probe[0]:
                self.probe[2] = time.time()
        self.poke()

    def drive_paths(self, folder):
        return [path + folder[len(local):] for path, local in self._watch_key or ()
                if folder and local and (folder + "/").startswith(local + "/")]

    @staticmethod
    def key(folder, name):
        return unicodedata.normalize("NFC", folder).casefold(), unicodedata.normalize("NFC", name)

    def file_on_disk(self, folder, name):
        """Der Kernel meldet eine fertige Datei. Drive kennt sie oft erst spaeter."""
        now = time.time()
        for path in self.drive_paths(folder):
            root = next(p for p, local in self._watch_key if local and (folder + "/").startswith(local + "/"))
            if JUNK.search(name) or BACKUP in path.split("/") or self.hidden(root, path + "/" + name):
                continue
            with self.heard_lock:
                if len(self.heard) > 5000:  # riesiger Kopiervorgang: die Messung ist dann verzichtbar
                    self.heard.clear()
                h = self.heard.setdefault(self.key(path, name), [now, now, None])
                h[1] = now

    def note_seen(self, path, items):
        if self.heard:
            with self.heard_lock:
                for i in items:
                    h = self.heard.get(self.key(path, i["name"]))
                    if h and h[2] is None:
                        h[2] = time.time()

    def waiting_for_drive(self):
        """Gemeldete Dateien, die Drive noch nicht kennt. Raeumt nebenbei Altes weg."""
        now = time.time()
        with self.heard_lock:
            self.heard = {k: h for k, h in self.heard.items() if now - h[1] < 7200}
            return sum(h[2] is None and now - h[1] < POLL_FOR for h in self.heard.values())

    def due_at(self):
        """Wann nach einer Meldung nachgesehen wird. Staendig neue Meldungen duerfen das nicht endlos verschieben."""
        return max(min(self.dirty_at + COLLECT, (self.dirty_since or self.dirty_at) + COLLECT_MAX), self.pause_until)

    def next_look(self, soon):
        # Viele Ordner: seltener pruefen, um die NAS zu schonen. Die Arbeit an Dokumenten zaehlt nicht mit.
        now = time.time()
        gap = NIGHTLY if self.watch_ok else max(60 * self.cfg["interval"], 20 * self.walk_time)
        self.again = [t for t in self.again if t > now]
        if self.waiting_for_drive():
            gap = min(gap, max(POLL, 5 * self.walk_time))
        return min([now + gap, soon or 9e18] + self.again)

    def haiku(self):
        return Haiku(self.cfg["api_key"], self.store.add_cost)

    def poke(self):
        self.dirty_at = time.time()
        self.dirty_since = self.dirty_since or self.dirty_at
        self.wake.set()

    def rescan(self, tell=False):
        self.pause_until = 0
        self.tell = self.tell or tell  # wer selbst prueft, will im Protokoll sehen, was dabei herauskam
        self.tree.complete_at = 0  # auf Wunsch alles neu lesen
        self.dirty_at = 1.0
        self.wake.set()

    # -- Schleife ----------------------------------------------------------
    def run(self):
        next_at = 0.0
        # Nach einem Neustart oder Update bekommt Gescheitertes eine neue Chance. Bezahltes bleibt gespeichert.
        self.store.q("UPDATE files SET status='Offen', tries=0, retry=0 WHERE status IN ('Fehler','Offen')")
        self.recheck_photos()
        if self.cfg["roots"]:  # auch Ordner, die vor 0.6.13 entfernt wurden
            self.forget_roots()
        while True:
            took = self.read_one()  # die Suche liest nur, solange nichts einzusortieren ist, und laesst der NAS ebenso lange Pausen
            self.wake.wait(min(max(took, 0.05), 5) if self.unread and took else max(1.0, min(next_at - time.time(), 3600)))
            self.wake.clear()
            now = time.time()
            if self.dirty_at:
                due = self.due_at()
                if now < due:
                    next_at = due
                    continue
            elif now < next_at:
                continue
            if self.dirty_at:
                self.again = [now + s for s in AGAIN]
            self.dirty_at = self.dirty_since = 0
            if not self.allowed():
                self.state, next_at = "Für dieses Konto ist die KI-Ablage nicht freigegeben.", now + 600
                continue
            if not self.cfg["active"] or not self.cfg["roots"]:
                self.state = "Pausiert" if self.cfg["roots"] else "Noch nicht eingerichtet"
                if self.tell:
                    self.tell = False
                    self.store.log("Nicht geprüft: " + ("Die App ist unter Einstellungen ausgeschaltet." if self.cfg["roots"] else "Es gibt noch keinen Root-Ordner."), "warnung")
                next_at = now + 3600
                continue
            try:
                self.watch_folders()
                self.state, self.walk_time = "Arbeitet", 0.0
                soon = self.sweep()
                self.backup_db()
                if self.state_error:
                    self.store.log("Drive ist wieder erreichbar, es geht weiter")
                    self.state_error = None
                next_at = self.next_look(soon)
                self.state = "Bereit, nächste Prüfung um " + time.strftime("%H:%M", time.localtime(next_at))
            except HaikuPause as e:
                self.state = str(e)
                self.store.log(str(e), "warnung")
                next_at = self.pause_until = time.time() + e.wait
            except DriveError as e:
                if self.state_error != str(e):  # denselben Ausfall nur einmal melden
                    self.store.log(str(e) + (" Neuer Versuch alle 2 Minuten." if e.down else ""), "warnung" if e.down else "fehler")
                self.state = self.state_error = str(e)
                # Falsche Zugangsdaten nicht staendig wiederholen, sonst sperrt DSM das Konto.
                next_at = self.pause_until = time.time() + (6 * 3600 if e.login else 120 if e.down else 600)
            except Exception as e:
                self.state = "Interner Fehler: %r" % e
                self.store.log(self.state, "fehler")
                next_at = self.pause_until = time.time() + 600

    def on_disk(self, root):
        mine = ()
        if root.startswith("/mydrive"):
            if self._mine is None:
                self._mine = [i.get("name") or "" for i in self.drive().list("/mydrive")]
            mine = self._mine
        return watch.locate(root, self.cfg["user"], mine=mine)

    def watch_folders(self):
        # Der Ort gehoert zum Schluessel: Kommt ein Leserecht dazu, startet die Ueberwachung neu.
        asked = not self.tree.complete_at  # Neustart oder "Jetzt pruefen"
        if asked:
            self._mine = None
        found = {r["path"]: self.on_disk(r["path"]) for r in self.cfg["roots"]}
        key = tuple((path, local) for path, (local, _) in found.items())
        w = self._watcher
        if key == self._watch_key and w and w.is_alive() and (w.ok or not asked and time.time() - w.began < 3600):
            self.watch_ok = w.ok and not self.deaf
            return
        if w:
            w.stop()
        self._watch_key, self.tree.complete_at = key, 0
        self._watcher = w = watch.Watcher([local for _, local in key], self.changed_on_disk, self.file_on_disk)
        w.start()
        self.watch_ok = w.ok and not self.deaf
        why = next(("Leserecht fehlt auf %s" % blocked for _, blocked in found.values() if blocked), w.why)
        text = "Sofortmeldung aktiv" if w.ok else "Keine Sofortmeldung möglich (%s), prüfe die Root-Ordner alle %d Minuten" % (
            why or "das System unterstützt sie nicht", self.cfg["interval"])
        if text != self.watch_text:
            self.store.log(text)
            self.watch_text = text

    # -- Durchlauf ---------------------------------------------------------
    def hidden(self, root, path):
        """Ausgenommen fuer alle Ordner oder nur in diesem Root-Ordner. Dessen eigene Regeln gelten erst unterhalb."""
        own = next((r.get("exclude") or [] for r in self.cfg["roots"] if r["path"] == root), [])
        return excluded(path, self.cfg["exclude"]) or excluded(path, [r for r in own if self.absolute(r)]) \
            or excluded(path[len(root):], [r for r in own if not self.absolute(r)])

    @staticmethod
    def absolute(rule):
        return rule.strip(" /").casefold().split("/")[0].strip() in ("mydrive", "team-folders", "meine ablage")

    def walk(self, root):
        files, dirs, todo, began = [], [], [(root, 0)], time.time()
        self.skipped = 0
        while todo:
            path, depth = todo.pop()
            items = self.tree.list(self.drive(), path, self.watch_ok)
            self.note_seen(path, items)
            for i in items:
                name = i["name"]
                full = path + "/" + name
                if self.hidden(root, full):
                    self.skipped += 1
                    continue
                if i["dir"]:
                    if name != BACKUP and depth < 10:
                        dirs.append(full)
                        todo.append((full, depth + 1))
                elif not JUNK.search(name):
                    files.append(dict(id=i["id"], name=name, parent=path, mtime=i["mtime"]))
        self.walk_time += time.time() - began
        return files, dirs

    def sweep(self):
        """Prueft alle Root-Ordner. Gibt zurueck, wann der naechste Blick noetig ist."""
        soon, tell, self.tell = None, self.tell, False
        self.gone = set()
        if time.time() - self.tree.complete_at > NIGHTLY - 60:  # einmal am Tag zur Sicherheit alles
            self.tree.reset()
        # Endgueltig Gescheitertes bekommt einmal am Tag eine neue Chance.
        self.store.q("UPDATE files SET status='Offen', tries=4, retry=0 WHERE status='Fehler' AND updated<?", time.time() - NIGHTLY)
        # Zuerst die Ordner, die nur Dokumente an einen anderen Root-Ordner abgeben.
        for conf in sorted(self.cfg["roots"], key=lambda r: not self.target(r)):
            if conf not in self.cfg["roots"]:  # inzwischen entfernt oder geaendert
                soon = time.time() + 1
                continue
            root, source, began = conf["path"], self.target(conf), time.time()
            if excluded(root, self.cfg["exclude"]):
                self.store.log("Root-Ordner ist zugleich ausgenommen: " + root, "warnung")
                continue
            if source:
                self.clear_photo_backup(conf, source)
            else:
                self.unnest(root)
            with self.lock:
                epoch = self.epoch
                files, dirs = self.walk(root)
                known = bool(self.store.q("SELECT 1 FROM roots WHERE path=?", root))
                for f in files:
                    if not known and f["parent"] != root and not self.store.get(f["id"]):
                        self.store.put(f["id"], root=root, parent=f["parent"], name=f["name"], status="Bestand")
                if not known:
                    self.store.q("INSERT INTO roots VALUES(?,?)", root, time.time())
                there = {f["id"] for f in files}
                for r in self.store.q("SELECT id FROM files WHERE root=? AND status='Offen'", root):
                    if r["id"] not in there:
                        self.store.q("DELETE FROM files WHERE id=?", r["id"])
                again = self.prune(root, there)
                if again:
                    soon = min(soon or again, again)
                self.note_arrivals(root, files)
                if tell:
                    self.report(conf, files, dirs, not known)
            # Erledigtes in Fotoordnern ohne Einzelabfrage ueberspringen: Dort liegen oft Zehntausende Bilder.
            done = {(r["id"], r["parent"], r["name"]) for r in self.store.q(
                "SELECT id,parent,name FROM files WHERE root=? AND status!='Offen'", root)} if source else ()
            for f in files:
                if source and (f["id"], f["parent"], f["name"]) in done:
                    continue
                if source and time.time() - began > 300:  # grosser Fotoordner: zwischendurch Dokumente einsortieren
                    soon = time.time() + 1
                    break
                with self.lock:
                    if not self.cfg["active"] or not self.allowed():
                        return None
                    if self.epoch != epoch:
                        return 1.0  # Liste ist veraltet, gleich neu beginnen
                    due = self.handle(conf, f, files, dirs)
                if due:
                    soon = min(soon or due, due)
            self.plan_reading(root, files)
            if self.plain_photos:
                self.store.log("%d normale Fotos in %s geprüft, sie bleiben liegen" % (self.plain_photos, root))
                self.plain_photos = 0
        if not self.unread and self.cfg["search"] and not self.deaf_search:
            self.spending.settle()
        return soon

    def prune(self, root, there):
        """Aus dem Root-Ordner Verschobenes oder Geloeschtes aus der Liste nehmen. Gibt zurueck, wann erneut nachzusehen ist."""
        now, rows = time.time(), self.store.q("SELECT id,parent,name,status FROM files WHERE root=? AND status NOT IN ('Offen',?)", root, COPY)
        self.store.q("UPDATE files SET note='' WHERE root=? AND note=? AND id IN (SELECT id FROM files WHERE status!='Inbox')", root, MOVED)
        lost = [r for r in rows if r["id"] not in there and not self.hidden(root, r["parent"])]
        old = self.missing.get(root, {})
        self.missing[root] = seen = {r["id"]: old.get(r["id"], now) for r in lost}
        # Fehlt auf einmal sehr viel, liefert vielleicht nur Drive eine unvollstaendige Liste.
        wait = NIGHTLY if len(lost) > 20 and len(lost) * 2 > len(rows) else GONE
        gone = [r for r in lost if now - seen[r["id"]] >= wait]
        for r in gone:
            self.store.q("DELETE FROM files WHERE id=?", r["id"])
            del seen[r["id"]]
            if len(gone) <= 10 and r["status"] not in ("Bestand", PHOTO):
                self.store.log("%s liegt nicht mehr in %s und ist aus der Liste genommen" % (r["name"], root))
        if len(gone) > 10:
            self.store.log("%d Dateien liegen nicht mehr in %s und sind aus der Liste genommen" % (len(gone), root))
        return now + GONE + 1 if seen and wait == GONE else None

    # -- Suche -------------------------------------------------------------
    def searchable(self, rec):
        """Was die Suche kennen darf: nichts Ausgenommenes, keine Kopien, keine Fotos, nichts mit Passwoertern."""
        ext = rec["name"].rsplit(".", 1)[-1].lower()
        return (rec["status"] in SEARCHABLE and ext in READABLE and not (rec["note"] or "").startswith(guard.MARK)
                and not guard.in_name(rec["name"]) and not self.hidden(rec["root"], rec["parent"] + "/" + rec["name"]))

    @staticmethod
    def stamp(f):
        return "%d|%s|%s" % (search.VERSION, f["mtime"], f["name"])

    def plan_reading(self, root, files):
        """Merkt vor, was die Suche neu einlesen muss, und vergisst, was sie nicht mehr kennen darf."""
        self.unread = [f for f in self.unread if f["root"] != root]
        if not self.cfg["search"] or not search.ready():
            return
        rows = {r["id"]: r for r in self.store.q("SELECT id,root,parent,name,status,note,data LIKE '%\"facts\"%' facts FROM files WHERE root=?", root)}
        rows = {i: r for i, r in rows.items() if self.searchable(r) and (r["facts"] or r["name"].rsplit(".", 1)[-1].lower() not in photo.IMAGES)}
        old = self.index.stamps(root)
        gone = [i for i in old if i not in rows]
        self.index.drop(gone, purge=[i for i in gone if self.off_limits(i)])
        self.unread += [dict(f, root=root) for f in files if f["id"] in rows and old.get(f["id"]) != self.stamp(f)
                        and (rows[f["id"]]["parent"], rows[f["id"]]["name"]) == (f["parent"], f["name"])]
        # Einsortiertes und Neues zuerst, alter Bestand danach
        self.unread.sort(key=lambda f: ((self.store.get(f["id"]) or {}).get("status") == "Bestand", -f["mtime"]))

    def off_limits(self, fid):
        """Ausgenommen oder zurueckgehalten. Verschwundenes und gerade in Arbeit Befindliches taucht vielleicht wieder auf."""
        rec = self.store.get(fid)
        return bool(rec and (self.hidden(rec["root"], rec["parent"] + "/" + rec["name"]) or (rec["note"] or "").startswith(guard.MARK) or guard.in_name(rec["name"])))

    def read_one(self):
        """Liest ein Dokument fuer die Suche ein. Gibt die Dauer zurueck, 0 wenn nichts zu tun ist."""
        if not self.unread:
            return 0
        began = time.time()
        if not (self.cfg["search"] and self.cfg["active"] and self.allowed()) or began < self.pause_until:
            return 0
        try:
            search.vector("bereit", "query")
            self.deaf_search = ""
        except Exception as e:  # Bibliothek oder Modell laeuft hier nicht: gar nicht erst Dateien holen
            self.unread, why = [], "Die Suche läuft auf dieser NAS nicht: %s" % e
            if why != self.deaf_search:
                self.store.log(why, "warnung")
            self.deaf_search = why
            return 0
        try:
            f = self.unread.pop(0)
        except IndexError:  # gerade in der Oberflaeche ausgeschaltet
            return 0
        rec, complete = self.store.get(f["id"]), True
        try:
            if rec and rec["root"] == f["root"] and self.searchable(rec) and any(r["path"] == f["root"] for r in self.cfg["roots"]):
                facts = rec["data"].get("facts") or {}
                head = [f["name"].rsplit(".", 1)[0]] + [facts.get(k) for k in ("provider", "doctor", "person", "subject", "doc_type")] + list(facts.get("tags") or [])
                text, digest = self.plain_text(f, rec["data"].get("allow"))
                if text is None:  # Passwoerter oder Schluessel: nicht einmal den Inhalt im Index aufheben
                    head, text = [], ""
                self.index.put(f["id"], f["root"], self.stamp(f), ", ".join(dict.fromkeys(str(h) for h in head if h)), text)
                self.index.relink(f["id"], f["root"], self.stamp(f), digest)
        except DriveError as e:
            if e.down or e.login:
                self.unread, complete = [], False  # die naechste Pruefung merkt alles wieder vor
        except Exception as e:
            self.store.log("%s: für die Suche nicht lesbar (%s)" % (f["name"], e), "warnung")
        if not self.cfg["search"]:  # waehrenddessen ausgeschaltet
            self.index.clear()
        if not self.unread:
            search.release()
            if complete:
                self.spending.settle()
        return max(time.time() - began, 0.001)

    def plain_text(self, f, allow=False):
        """Text einer Datei, ohne Haiku, und bei PDFs die Pruefsumme fuer die Buchungen. Leer, wenn sie keinen hat. None, wenn sie vermutlich Passwoerter enthaelt."""
        digest = ""
        ext = f["name"].rsplit(".", 1)[-1].lower()
        if ext in photo.IMAGES:
            return "", digest
        content = self.drive().download(f["id"], f["name"])
        try:
            if ext == "pdf":
                pages = doctext.page_texts(doctext.open_pdf(content), READ_PAGES)
                digest = doctext.digest(pages, content)
                text = "\n".join(t for t in pages if doctext.legible(t))
            else:
                text = doctext.office_text(ext, content) if ext in OFFICE else content.decode("utf-8", "replace")
        except Exception:  # kaputt oder mit Passwort geschuetzt: dann zaehlt nur der Name
            return "", digest
        return None if not allow and guard.in_text(text, ext) else text, digest

    def visible(self, root=None):
        """Was die Suche gerade zeigen darf, auf Wunsch nur aus einem Root-Ordner."""
        roots = {r["path"] for r in self.cfg["roots"] if not root or r["path"] == root}
        rows = self.store.q("SELECT id,root,parent,name,status,note FROM files WHERE status IN (%s)" % ",".join("?" * len(SEARCHABLE)), *SEARCHABLE)
        read = self.index.known()
        return {r["id"]: r for r in rows if r["id"] in read and r["root"] in roots and self.searchable(r)}

    def matches(self, question, known=None):
        known = self.visible() if known is None else known
        where = {i: r["parent"][len(r["root"]):] + "/" + r["name"] for i, r in known.items()}
        return [(known[i], text, words) for i, text, words in self.index.find(question, known.__contains__, where)]

    @staticmethod
    def shown(hits):
        return [dict(id=r["id"], name=r["name"], parent=r["parent"], text=search.excerpt(text, words), words=words) for r, text, words in hits]

    def find(self, question, root=None):
        return self.shown(self.matches(question, self.visible(root)))

    def answer(self, question, last=None, root=None):
        """Sucht auf der NAS und laesst Haiku erst passende Dokumente waehlen, dann daraus antworten."""
        if guard.asks(question):
            return dict(hits=[], answer=dict(text="Passwörter, PINs und Zugangscodes sucht die App nicht heraus, und deine Frage ging nicht an Haiku. Dokumente, in denen sie "
                        "so etwas erkennt, fehlen auch in der Suche. Du findest sie unter „Dokumente“ über den Namen.", found=False, read=0, sources=[], amounts=[], total=0))
        again = self.spending.again(question, last, root)
        if again:
            return dict(hits=[], answer=None, spending=again)
        if not self.cfg["api_key"]:
            raise HaikuPause("Zum Beantworten fehlt noch der API-Key.")
        if self.store.cost() >= self.cfg["budget"]:
            raise HaikuPause("Das Monatsbudget von %.2f $ ist erreicht." % self.cfg["budget"], 3600)
        known = self.visible(root)
        hits = self.matches(question, known)
        parts = {r["id"]: (r, text, words) for r, text, words in hits}
        listed = self.listing(question, known, [r["id"] for r, _, _ in hits])
        if not listed:
            return dict(hits=[], answer=None)
        lines = ["%s/%s%s" % (known[i]["parent"], known[i]["name"], " (Textstelle: %s)" % search.excerpt(mask(parts[i][1])[0], parts[i][2]) if i in parts else "")
                 for i in listed]
        pick = self.haiku().pick(question, lines, ANSWER_DOCS, self.spending.on())
        chosen = [listed[n] for n in pick["picks"]]
        if pick["spending"] and self.spending.on():
            return dict(hits=[], answer=None, job=self.spending.start(pick, set(chosen), root))
        chosen = chosen or [r["id"] for r, _, _ in hits[:8]]
        if not chosen:
            return dict(hits=[], answer=None, hint=pick["spending"])
        docs, scans = [], 0
        for i in chosen:
            r = known[i]
            text, pdf = self.index.passages(i, parts[i][1] if i in parts else ""), None
            if not text.strip() and scans < ANSWER_SCANS:
                pdf = self.unread_scan(r)
                scans += bool(pdf)
            docs.append((r["name"], r["parent"], text, pdf))
        text, found, sources, amounts = self.haiku().answer(question, docs)
        ref = lambda n: dict(id=chosen[n], name=known[chosen[n]]["name"])
        shown = self.shown([parts.get(i) or (known[i], self.index.passages(i, ""), []) for i in chosen])
        return dict(hits=shown, hint=pick["spending"], answer=dict(text=text, found=found, read=len(chosen), sources=[ref(n) for n in sources],
                    amounts=[dict(ref(a["document"]), label=a["label"], date=a["date"], euro=round(a["euro"], 2)) for a in amounts],
                    total=round(sum(round(a["euro"] * 100) for a in amounts) / 100, 2)))

    def listing(self, question, known, hits):
        """Reihenfolge der Dokumentliste fuer Haiku. Bei sehr vielen zaehlen Treffer und genannte Jahre zuerst."""
        years = re.findall(r"\b(?:19|20)\d\d\b", question)
        first = {i: n for n, i in enumerate(hits)}
        order = sorted(known, key=lambda i: (first.get(i, len(first)), not any(y in known[i]["parent"] + known[i]["name"] for y in years),
                                             known[i]["parent"], known[i]["name"]))
        return order[:ANSWER_LIST]

    def unread_scan(self, r):
        """Scan ohne Text: Haiku bekommt die PDF selbst, aber nur, wenn es sie beim Einsortieren schon gelesen hat."""
        if not r["name"].lower().endswith(".pdf") or not (self.store.get(r["id"]) or {"data": {}})["data"].get("facts"):
            return None
        try:
            content = self.drive().download(r["id"], r["name"])
            pdf = doctext.open_pdf(content)
            return doctext.subset(pdf, 0, 5) if len(pdf.pages) > 5 else content
        except Exception as e:
            self.store.log("%s: für die Antwort nicht lesbar (%s)" % (r["name"], e), "warnung")
            return None

    def look(self):
        """Schneller Blick in die _Inbox, solange jemand die Liste ansieht. Wahr, wenn dort etwas fehlt."""
        if not self.cfg["active"] or time.time() - self.looked < 20:
            return False
        self.looked, changed = time.time(), False
        for conf in self.cfg["roots"]:
            box = conf["path"] + "/" + INBOX
            rows = self.store.q("SELECT id FROM files WHERE root=? AND parent=? AND status='Inbox' AND note!=?", conf["path"], box, MOVED)
            if not rows:
                continue
            try:
                there = {item_id(i) for i in self.drive().list(box)}
            except DriveError:  # der naechste Durchlauf meldet das
                continue
            for r in rows:
                if r["id"] not in there:
                    self.store.q("UPDATE files SET note=? WHERE id=? AND status='Inbox'", MOVED, r["id"])
                    self.tree.touch(box)
                    changed = True
        if changed:
            self.dirty_at = 1.0  # sofort, nicht erst nach dem Sammeln
            self.wake.set()
        return changed

    def target(self, conf):
        """Root-Ordner, in den die Dokumente aus diesem Ordner wandern, oder None fuer den gleichen Ordner."""
        for r in self.cfg["roots"]:
            if r["path"] == conf.get("target") and r["path"] != conf["path"] and not r.get("target"):
                return r["path"]
        return None

    def deep(self, conf, parent):
        """Werden neue Dateien in diesem Unterordner einsortiert wie die direkt im Root-Ordner?"""
        rel = parent[len(conf["path"]) + 1:]
        if not rel or not conf.get("recursive", bool(self.target(conf))):
            return False
        return bool(self.target(conf)) or rel != INBOX and not in_tax_folder(conf, rel)

    def report(self, conf, files, dirs, first):
        """Eine Zeile je Root-Ordner: was gefunden wurde und warum etwas liegen bleibt."""
        root, n = conf["path"], collections.Counter()
        have = {r["id"]: r["status"] for r in self.store.q("SELECT id,status FROM files WHERE root=?", root)}
        for f in files:
            s = have.get(f["id"], "neu")
            low = f["parent"] != root
            aside = low and not self.deep(conf, f["parent"]) and (self.target(conf) or f["parent"] != root + "/" + INBOX)
            n["neu" if s == "Offen" or s == "neu" and not aside else "in Unterordnern (bleiben unberührt)" if aside and s in ("neu", "Bestand", "Gelabelt")
              else "ältere in Unterordnern (bleiben liegen)" if low and s in ("Bestand", "Gelabelt") else "normale Fotos" if s == PHOTO
              else "fehlgeschlagen" if s == "Fehler" else "schon erledigt"] += 1
        text = "Geprüft: %s mit %d Unterordnern und %d Dateien. " % (root, len(dirs), len(files))
        text += ", ".join("%d %s" % (c, k) for k, c in sorted(n.items(), key=lambda x: x[0] != "neu")) or "Nichts gefunden"
        text += (", %d ausgenommen" % self.skipped if self.skipped else "") + "."
        if first:
            text += " Der Ordner wurde gerade erst hinzugefügt." + (" Was jetzt schon in Unterordnern liegt, gilt als älter." if conf.get("recursive", bool(self.target(conf))) else "")
        self.store.log(text)

    def older(self, root):
        """Dateien in Unterordnern, die schon vor dem Einschalten da waren und darum liegen bleiben."""
        conf = next((r for r in self.cfg["roots"] if r["path"] == root), None)
        if not conf:
            return []
        ok = {}
        rows = self.store.q("SELECT id,parent,name,status FROM files WHERE root=? AND parent!=? AND status IN ('Bestand','Gelabelt')", root, root)
        for p in {r["parent"] for r in rows}:
            ok[p] = p.startswith(root + "/") and self.deep(conf, p) and not self.hidden(root, p)
        return [r for r in rows if ok[r["parent"]] and not self.hidden(root, r["parent"] + "/" + r["name"])]

    def adopt(self, root):
        """Auf Wunsch auch Aelteres einsortieren. Schon bezahltes Auslesen gilt weiter."""
        with self.lock:
            rows = self.older(root)
            for r in rows:
                if r["status"] == "Bestand" and (self.store.get(r["id"])["note"] or "").startswith("Laut Haiku"):
                    self.store.put(r["id"], status=PHOTO)  # Haiku hat schon entschieden, nicht noch einmal bezahlen
                elif r["status"] == "Bestand":
                    self.store.q("DELETE FROM files WHERE id=?", r["id"])
                else:
                    self.store.put(r["id"], status="Offen", data=self.fresh(self.store.get(r["id"])["data"]), tries=0, retry=0,
                                   note="Wird einsortiert")
            self.epoch += 1
        self.store.log("%d ältere Dateien aus Unterordnern von %s werden jetzt geprüft" % (len(rows), root))
        self.rescan()
        return len(rows)

    def note_arrivals(self, root, files):
        """Merkt sich, wann neue Bilder zuerst da waren. Zusammengehoerige Seiten kommen selten auf einen Schlag an."""
        known = {r["id"] for r in self.store.q("SELECT id FROM files WHERE root=?", root)}
        new = [f for f in files if is_image(f) and f["id"] not in known]
        old, now = self.first_seen.get(root, {}), time.time()
        self.first_seen[root] = {f["id"]: old.get(f["id"], now) for f in new}
        self.sorted_images = {}
        self.arrival = {}
        for f in new:
            self.arrival[f["parent"]] = max(self.arrival.get(f["parent"], 0), self.first_seen[root][f["id"]])

    def handle(self, conf, f, files, dirs):
        root, rec, source = conf["path"], self.store.get(f["id"]), self.target(conf)
        if f["id"] in self.gone:  # Folgeseite eines Fotos, liegt schon im Backup
            return None
        if source and rec and rec["status"] == "Bestand" and f["parent"] == root != rec["parent"]:
            self.store.q("DELETE FROM files WHERE id=?", f["id"])  # aus dem Unterordner nach oben gelegt: gilt als neu
            rec = None
        if source and rec and rec["status"] != "Offen":
            if (rec["parent"], rec["name"]) != (f["parent"], f["name"]):
                self.store.put(f["id"], parent=f["parent"], name=f["name"])
            return None
        # Unterordner ohne den Schalter: nicht pruefen, nicht labeln, nichts an Haiku. Schon Bezahltes und ausdruecklich Gewuenschtes laeuft weiter.
        aside = f["parent"] != root and (source or f["parent"] != root + "/" + INBOX) and not self.deep(conf, f["parent"])
        if aside and rec and (rec["status"] == PHOTO or rec["status"] == "Offen" and not any(rec["data"].get(k) for k in ("facts", "force", "allow", "again", "lift"))):
            self.store.put(f["id"], root=root, parent=f["parent"], name=f["name"], status="Bestand", data={}, tries=0, retry=0,
                           note=rec["note"] if rec["status"] == PHOTO and rec["note"].startswith("Laut Haiku") else "")  # schon bezahlt, siehe adopt()
            return None
        if rec and rec["status"] == COPY and f["parent"] != root:  # Kopien werden nie ausgelesen oder einsortiert
            if (rec["parent"], rec["name"]) != (f["parent"], f["name"]):
                self.store.put(f["id"], parent=f["parent"], name=f["name"])
            return None
        if rec:
            if f["parent"] == root and rec["status"] != "Offen" and (
                    rec["parent"] != root or rec["status"] == "Von dir abgelegt"):
                rec = self.back_to_root(root, rec, f)
            elif rec["parent"] != f["parent"] and rec["status"] != "Offen":
                self.moved_by_user(conf, rec, f)
                rec = self.store.get(f["id"])
            elif rec["name"] != f["name"] and rec["status"] != "Offen":
                self.store.put(f["id"], name=f["name"])
            if rec["status"] in ("Einsortiert", "Gelabelt", "Von dir abgelegt") and self.copy_retry.get(f["id"], 0) < time.time():
                data = self.store.get(f["id"])["data"]
                late = conf.get("health") and data.get("copy") == {} and by_year(conf) and health_claim(data.get("facts"))  # Schalter kam spaeter
                if "copy" not in data or "id" not in (data["copy"] or {"id": 0}) or late and not in_tax_folder(conf, f["parent"][len(root) + 1:]):
                    self.tax_copy(conf, f, data, files)
            if rec["status"] != "Offen":
                return None
            if rec["retry"] > time.time():
                return rec["retry"]
        elif in_tax_folder(conf, f["parent"][len(root) + 1:]) and self.pending_copy(root, f):
            return None
        elif f["parent"] == root and self.pending_pdf(root, f):
            return None
        elif f["parent"] == root + "/" + INBOX and not source:
            self.store.put(f["id"], root=root, parent=f["parent"], name=f["name"], status="Inbox",
                           note="Von dir hineingelegt")
            return None
        elif aside:
            self.store.put(f["id"], root=root, parent=f["parent"], name=f["name"], status="Bestand")
            return None
        else:
            ext = f["name"].rsplit(".", 1)[-1].lower()
            h = self.heard.get(self.key(f["parent"], f["name"]))
            quiet = f["mtime"] + (600 if ext in OFFICE else CLOSED if h else FAST)
            if f["mtime"] <= time.time() < quiet:
                return quiet
            wait = self.arrival.get(f["parent"], 0) + PHOTO_WAIT
            if is_image(f) and time.time() < wait:
                return wait
            rec = dict(data={}, tries=0)
            self.store.put(f["id"], root=root, parent=f["parent"], name=f["name"], status="Offen", data={})
        self.state, came = "Arbeitet an " + f["name"], (f["parent"], f["name"])  # f aendert sich beim Einsortieren
        try:
            self.process(conf, f, rec["data"], files, dirs)
        except DriveError as e:
            if e.login or e.down:  # liegt nicht an dieser Datei
                raise
            tries = rec["tries"] + 1
            self.store.log("%s: %s" % (f["name"], e), "fehler")
            if tries >= 5:
                self.store.put(f["id"], status="Fehler", note=str(e), tries=tries)
                return None
            retry = time.time() + 300 * tries
            self.store.put(f["id"], tries=tries, retry=retry, note=str(e))
            return retry
        rec = self.store.get(f["id"])
        h = self.heard.pop(self.key(*came), None)
        if h and rec and rec["status"] not in ("Offen", PHOTO):
            self.store.log("%s war %d Sekunden nach der Sofortmeldung fertig, Drive kannte die Datei nach %d Sekunden"
                           % (came[1], time.time() - h[0], (h[2] or time.time()) - h[0]))
        return rec["retry"] if rec and rec["status"] == "Offen" and rec["retry"] > time.time() else None

    def back_to_root(self, root, rec, f):
        """Zurueck im Root-Ordner heisst: bitte neu einsortieren. Bereits Ausgelesenes wird weiterverwendet."""
        have = self.drive().labels()
        self.drive().set_labels(f["id"], [have[l] for l in rec["data"].get("labels", []) if l in have], "delete")
        data = self.fresh(rec["data"])
        data["from"] = {"parent": root, "name": f["name"]}
        self.store.forget(f["id"])
        self.store.put(f["id"], root=root, parent=root, name=f["name"], status="Offen", data=data, tries=0, retry=0,
                       note="Wird neu einsortiert")
        self.store.log("%s liegt wieder im Root-Ordner und wird neu einsortiert" % f["name"])
        return self.store.get(f["id"])

    def moved_by_user(self, conf, rec, f):
        root, facts = conf["path"], rec["data"].get("facts")
        rel = f["parent"][len(root) + 1:]
        status = rec["status"]
        if rel == INBOX:
            status = "Inbox"
        elif status not in ("Bestand", "Fehler"):
            status = "Von dir abgelegt"
        if facts and rel and rel != INBOX and not in_tax_folder(conf, rel):
            kind = split_layout(rel)[0] if by_year(conf) else None
            if topic(conf, rel):
                self.store.learn(f["id"], root, topic(conf, rel), "user", dict(facts, type_folder=kind))
            self.store.log("Gelernt: %s gehört nach %s" % (f["name"], rel))
            label = self.drive().labels().get(CHECK)
            if label and CHECK in rec["data"].get("labels", []):
                self.drive().set_labels(f["id"], [label], "delete")
        self.store.put(f["id"], root=root, parent=f["parent"], name=f["name"], status=status,
                       note=rec["note"] if status == "Bestand" and (rec["note"] or "").startswith("Laut Haiku") else "")

    # -- Ein Dokument ------------------------------------------------------
    def process(self, conf, f, data, files, dirs):
        """data wird nach jedem bezahlten oder aendernden Schritt gespeichert, damit nichts doppelt laeuft."""
        root, fid = conf["path"], f["id"]
        loose = data.setdefault("from", {"parent": f["parent"], "name": f["name"]})["parent"] == root or bool(data.get("lift"))

        def save(**kw):
            self.store.put(fid, data=data, **kw)
        content, source = None, self.target(conf)
        deep = self.deep(conf, f["parent"])
        moves = source or f["parent"] == root or deep
        ext = f["name"].rsplit(".", 1)[-1].lower() if "." in f["name"] else ""
        if not ext and not data.get("ext") and "facts" not in data and "problem" not in data:
            content = self.drive().download(fid, f["name"])
            if content[:1024].lstrip().startswith(b"%PDF-"):  # PDF, dem nur die Endung fehlt
                data["ext"] = ".pdf"
        ext = ext or data.get("ext", "")[1:]
        check = self.cfg["guard"] and not data.get("allow") and ext not in photo.IMAGES and "facts" not in data
        if check and guard.in_name(f["name"]) and "problem" not in data:
            data["problem"] = guard.in_name(f["name"]) + self.kept(f)
        if ext in photo.IMAGES and "facts" not in data and "problem" not in data:
            if moves:
                images = self.photo_pages(conf, f, data, files, save)
            else:
                content = content or self.drive().download(fid, f["name"])
                image, why = self.look_at_photo(f, content, data)
                images = [image] if image else self.leave_photo(conf, f, data, why)
            if not images:
                return
        if ext not in READABLE and "problem" not in data:  # gar nicht erst herunterladen
            data["problem"] = "Dieses Dateiformat kann die App nicht lesen."
        if "facts" not in data and "problem" not in data:
            if self.store.cost() >= self.cfg["budget"]:
                raise HaikuPause("Das Monatsbudget von %.2f $ ist erreicht." % self.cfg["budget"], 3600)
            if ext not in photo.IMAGES:
                content = content or self.drive().download(fid, f["name"])
            try:
                if ext in photo.IMAGES:
                    block, data["scan"] = [Haiku.block("jpg", photo.to_jpeg(i)) for i in images], False
                else:
                    block, data["scan"] = self.prepare(f["name"] + data.get("ext", ""), content, check)
                own = {CHECK, TAXCHECK}
                tags = [l for l in self.drive().labels() if l not in own and not l.startswith("Steuer ")]
                data["facts"], data["rules"] = self.haiku().extract(block, f["name"], tags[:MAX_LABELS]), RULES_VERSION
                if not data["facts"].get("tax_reason", "?").strip():  # ohne Begruendung kein Steuerbeleg
                    data["facts"]["tax_category"] = "keine"
                if not data["facts"]["is_document"] and ext in photo.IMAGES and not data.get("force"):
                    data.pop("facts")
                    for page in data.pop("group", [])[1:]:
                        self.store.put(page, status=PHOTO, note="Laut Haiku kein Dokument, bleibt liegen", data={})
                    save(status=PHOTO, note="Laut Haiku kein Dokument, bleibt liegen", tries=0)
                    self.store.log("%s: laut Haiku kein Dokument, bleibt liegen" % f["name"])
                    return
                if not data["facts"]["is_document"] and not data.get("force"):
                    data["problem"] = "Das sieht nicht nach einem Dokument aus."
            except HaikuBad as e:
                data["problem"] = str(e)
                if data["problem"].startswith(guard.MARK):
                    data["problem"] += self.kept(f)
            save()
        facts = data.get("facts")
        if source and "problem" in data:  # nur klare Dokumente wandern weiter
            save(status="Übersprungen", note=data["problem"], tries=0)
            return
        if facts and "problem" not in data and (source or ext in photo.IMAGES and moves):
            if not self.bring_over(root, source or root, f, data, save, files) or source:
                return  # im Ziel geht es als eigenes Dokument weiter
            fid, content, loose, deep = f["id"], None, True, False
        if deep and facts and "problem" not in data:  # aus dem Unterordner holen, dann weiter wie im Root-Ordner
            data["lift"] = loose = True
            save()
            f["name"] = self.safe_move(f["parent"], fid, f["name"], root)
            f["parent"] = root
            save(parent=root, name=f["name"])
        if data.get("scan") and self.cfg["text_layer"] and "problem" not in data and "ocr" not in data:
            content = content or self.drive().download(fid, f["name"])
            new_id = self.text_layer(root, f, content, data)
            if new_id != fid:  # Drive hat statt einer Version eine neue Datei angelegt
                self.store.q("DELETE FROM files WHERE id=? OR id=?", fid, new_id)
                fid = new_id
                f["id"] = new_id
            save(root=root, parent=f["parent"], name=f["name"], status="Offen")

        if "plan" not in data:
            data["plan"] = self.plan(conf, f, data, files, dirs, loose)
            save()
        plan = data["plan"]
        self.apply_labels(fid, data, plan["labels"], save)
        parent = f["parent"]
        if plan["name"] and f["name"] != plan["name"] and parent == root:
            name = self.free_name(root, plan["name"])
            self.drive().rename(root, fid, name)
            f["name"] = name
            save(name=name)
            self.store.log("Schritt Umbenennen: %s → %s" % (data["from"]["name"], name), "debug")
        if plan["folder"] is not None and parent == root:
            dest = self.drive().ensure_folder(root, plan["folder"])
            f["name"], parent = self.safe_move(root, fid, f["name"], dest), dest
            for n in range(len(root.split("/")), len(dest.split("/"))):  # naechste Dokumente sehen neue Ordner
                level = "/".join(dest.split("/")[:n + 1])
                if level not in dirs:
                    dirs.append(level)
        elif loose and parent.casefold() != (root + "/" + (plan["folder"] or "")).casefold():
            loose = False  # der Nutzer war schneller
        f["parent"] = parent
        rel = parent[len(root) + 1:]
        status = "Inbox" if rel == INBOX else "Einsortiert" if loose else \
            "Übersprungen" if "problem" in data else "Gelabelt"
        if facts and "problem" not in data and rel != INBOX and topic(conf, rel) and not in_tax_folder(conf, rel):
            self.store.learn(fid, root, topic(conf, rel), "app" if loose else "user", facts)
        save(parent=parent, name=f["name"], status=status, note=plan["reason"], tries=0)
        self.store.log("%s → %s (%s)" % (data["from"]["name"], (rel or "/") + "/" + f["name"], plan["reason"]))
        if status in ("Einsortiert", "Gelabelt"):
            self.tax_copy(conf, f, data, files)

    # -- Fotos -------------------------------------------------------------
    def look_at_photo(self, f, content, data):
        """Entscheidet auf der NAS, ob ein Bild ein Dokument zeigt. Gibt (Bild, None) oder (None, Grund) zurueck."""
        if not self.cfg["photos"] and not data.get("force"):
            return None, "Fotoerkennung ist ausgeschaltet"
        if not photo.Image:
            return None, photo.ERROR
        try:
            image = photo.load(content)
            score = 1.0 if data.get("force") else photo.judge(image)
        except Exception as e:  # Pillow wirft bei kaputten Bildern sehr verschiedene Fehler
            self.store.log("%s: %s" % (f["name"], e), "debug")
            return None, photo.ERROR or "Das Bild lässt sich nicht lesen, vielleicht ist es beschädigt."
        if score >= photo.DOCUMENT:
            return image, None
        return None, "Normales Foto, bleibt liegen (lokal geprüft, %d %% Dokument)" % round(score * 100)

    def recheck_photos(self):
        """Neue Chance fuer Bilder, die nicht als normales Foto erkannt, sondern aus anderem Grund zurueckgestellt sind."""
        self.store.q("UPDATE files SET status='Offen', tries=0, retry=0 WHERE status=? AND note NOT LIKE 'Normales Foto%' "
                     "AND note NOT LIKE 'Laut Haiku%'", PHOTO)

    def leave_photo(self, conf, f, data, why):
        """Kein Dokument: Das Bild bleibt, wo es ist."""
        data = {k: v for k, v in data.items() if k != "group"}
        self.store.put(f["id"], root=conf["path"], parent=f["parent"], name=f["name"], status=PHOTO, note=why, data=data, tries=0)
        if self.target(conf) and why.startswith("Normales Foto"):  # ein Fotoordner wuerde das Protokoll fluten
            self.plain_photos += 1
        else:
            self.store.log("%s: %s" % (f["name"], why))
        return []

    def photo_pages(self, conf, f, data, files, save):
        """Alle Bilder des Dokuments, zu dem f gehoert, in Lesereihenfolge. Leer, wenn f gerade nicht dran ist."""
        fid, here = f["id"], {x["id"]: x for x in files if x["parent"] == f["parent"]}
        if "group" not in data and not self.find_pages(conf, f, data, files):
            return []
        lead = data["group"][0]
        if lead != fid:
            first = self.store.get(lead)
            if first and first["status"] == "Offen" and lead in here:
                return []  # die erste Seite nimmt diese hier mit
            data["group"] = [fid]
        data["group"] = [i for i in data["group"] if i in here]
        save()
        return [photo.load(self.drive().download(i, here[i]["name"])) for i in data["group"]]

    def find_pages(self, conf, f, data, files):
        """Sucht kurz nacheinander aufgenommene Dokumentfotos und laesst Haiku entscheiden, was zusammengehoert."""
        root, parent = conf["path"], f["parent"]
        if parent not in self.sorted_images:
            self.sorted_images[parent] = sorted((x for x in files if x["parent"] == parent and is_image(x)),
                                                key=lambda x: (x["mtime"], x["name"]))
        row = self.sorted_images[parent]
        at = first = last = next(i for i, x in enumerate(row) if x["id"] == f["id"])
        if self.cfg["merge"]:
            while last + 1 < len(row) and last - at < PAGES - 1 and row[last + 1]["mtime"] - row[last]["mtime"] <= BURST:
                last += 1
            while first and at - first < PAGES - 1 and row[first]["mtime"] - row[first - 1]["mtime"] <= BURST:
                first -= 1
        found = []
        for x in row[first:last + 1]:
            rec = self.store.get(x["id"])
            info = data if x is f or x["id"] == f["id"] else rec["data"] if rec else {}
            if x["id"] in self.gone or rec and (rec["status"] != "Offen" or {"facts", "problem", "group"} & set(rec["data"])):
                continue
            try:
                if "taken" not in info:
                    content = self.drive().download(x["id"], x["name"])
                    image, why = self.look_at_photo(x, content, info)
                    if not image:
                        self.leave_photo(conf, x, info, why)
                        if x["id"] == f["id"]:
                            return False
                        continue
                    info["taken"] = photo.taken(content) or x["mtime"]
                    info.setdefault("from", {"parent": parent, "name": x["name"]})
                    self.store.put(x["id"], root=root, parent=parent, name=x["name"], status="Offen", data=info)
            except DriveError as e:
                if x["id"] == f["id"] or e.login or e.down:
                    raise
                # Ohne diese Seite waere das Dokument unvollstaendig: gemeinsam spaeter noch einmal.
                tries = (rec["tries"] if rec else 0) + 1
                self.store.log("%s: %s" % (x["name"], e), "fehler")
                self.store.put(x["id"], root=root, parent=parent, name=x["name"], data=info, note=str(e), tries=tries,
                               retry=time.time() + 300 * tries, status="Fehler" if tries >= 5 else "Offen")
                if tries >= 5:
                    continue
                self.store.put(f["id"], data=data, retry=time.time() + 300 * tries)
                return False
            found.append((info["taken"], x["name"], x["id"], info))
        found.sort(key=lambda x: x[:3])
        burst = []
        for x in found:
            if burst and (x[0] - burst[-1][0] > BURST or len(burst) == PAGES):
                if any(y[2] == f["id"] for y in burst):
                    break
                burst = []
            burst.append(x)
        groups = [[n] for n in range(len(burst))]
        if len(burst) > 1:
            if self.store.cost() >= self.cfg["budget"]:
                raise HaikuPause("Das Monatsbudget von %.2f $ ist erreicht." % self.cfg["budget"], 3600)
            try:
                groups = self.haiku().group([(name, taken, photo.to_jpeg(photo.load(self.drive().download(i, name)), 1100))
                                             for taken, name, i, _ in burst])
            except HaikuBad as e:
                self.store.log("Zusammengehörige Fotos nicht erkannt: %s" % e, "warnung")
        for g in groups:
            for n in g:
                burst[n][3]["group"] = [burst[k][2] for k in g]
                self.store.put(burst[n][2], data=burst[n][3])
            if len(g) > 1:
                self.store.log("%s: ein Dokument mit %d Seiten" % (", ".join(burst[n][1] for n in g), len(g)))
        return True

    def pending_pdf(self, root, f):
        """Gerade hierher gebracht, aber wegen einer Unterbrechung noch nicht vermerkt?"""
        for r in self.store.q("SELECT data FROM files WHERE data LIKE '%\"pdf\"%'"):
            data = json.loads(r["data"])
            if (data.get("pdf"), data.get("pdf_root")) == (f["name"], root):
                return True
        return False

    def bring_over(self, root, target, f, data, save, files):
        """Legt das Dokument in den Ziel-Root-Ordner, Fotos als PDF, und das Original ins Backup.

        f und data stehen danach fuer das neue Dokument.
        """
        d, old, here = self.drive(), f["id"], {x["id"]: x for x in files if x["parent"] == f["parent"]}
        pages = [here[i] for i in data.get("group", []) if i in here and i != old]
        done = self.store.q("SELECT id FROM files WHERE data LIKE ?", '%"photo_id": ' + json.dumps(old) + "%")
        if not done:
            item = d.find(target, data["pdf"]) if data.get("pdf") else None
            if not item:
                stem, ext = os.path.splitext(f["name"])
                content = d.download(old, f["name"])
                if is_image(f):
                    sheets = [photo.load(content)] + [photo.load(d.download(x["id"], x["name"])) for x in pages]
                    content, ext = photo.to_pdf([photo.crop(i) for i in sheets] if self.cfg["crop"] else sheets), ".pdf"
                name = self.free_name(target, stem + (ext or data.get("ext", "")))
                data.update(pdf=name, pdf_root=target)
                save()
                d.upload(target, name, content, "autorename")
                item = d.find(target, name)
                if not item or d.download(item_id(item), name) != content:
                    raise DriveError("Das Dokument ist im Ziel nicht richtig angekommen, das Original bleibt liegen.")
            name = item["name"]
            new = dict(facts=data["facts"], rules=data.get("rules", 1), force=data.get("force", False), scan=is_image(f) or data.get("scan", False), photo=f["name"], photo_id=old,
                       taken=data.get("taken") or f["mtime"])
            new["from"] = {"parent": target, "name": name}
            self.store.put(item_id(item), root=target, parent=target, name=name, status="Offen", data=new, tries=0, retry=0)
        box = d.ensure_folder(target, BACKUP + "/" + time.strftime("%Y-%m"))  # nicht in den Fotoordner: Synology Photos zeigt sonst alles weiter
        for x in pages + [f]:  # die erste Seite zuletzt: Sie weiss nach einem Abbruch, was noch fehlt
            self.stow(x, box, root)
            self.store.q("DELETE FROM files WHERE id=?", x["id"])
            self.gone.add(x["id"])
        if done:  # nach einer Unterbrechung: das Dokument ist laengst eigenstaendig
            return False
        self.store.log("%s: %s%s, Original liegt im Backup" % (
            f["name"], "Dokument erkannt und in eine PDF umgewandelt" if is_image(f) else "Dokument erkannt",
            ", kommt nach " + target if target != root else ""))
        f.update(id=item_id(item), name=name, mtime=item_mtime(item), parent=target)
        data.clear()
        data.update(new)
        return True

    def stow(self, x, box, root):
        """Legt ein Original ins Backup des Ziels. Laesst Drive das nicht zu, bleibt es im Backup des eigenen Root-Ordners."""
        d = self.drive()
        try:
            d.move(x["id"], box)
        except DriveError as e:
            if e.login or e.down or box.startswith(root + "/"):
                raise
            if not d._wait(x["parent"], x["id"], timeout=0):  # ist weg, beim Wechsel zwischen Ablagen mit neuer Nummer
                if d.find(box, x["name"]):
                    return
                raise
            d.move(x["id"], d.ensure_folder(root, BACKUP + "/" + time.strftime("%Y-%m")))
            self.store.log("%s ließ sich nicht nach %s verschieben (%s), das Original liegt im Backup von %s" % (x["name"], box, e, root), "warnung")

    def clear_photo_backup(self, conf, target):
        """Frueher lagen die Originale im Fotoordner und damit weiter in Synology Photos. Der ganze Ordner zieht einmal um."""
        root, d = conf["path"], self.drive()
        if (root, target) in self.cleared:
            return
        with self.lock:
            old = d.find(root, BACKUP)
            self.cleared.add((root, target))
            if not old or not is_dir(old):
                return
            fid = str(old.get("file_id") or old.get("id") or "")
            try:
                box = d.ensure_folder(target, BACKUP)
                try:
                    d.move(fid, box)
                except DriveError as e:  # zu spaet gemeldet oder mit neuer Nummer angekommen?
                    if e.login or e.down or d.find(root, BACKUP) or not d.find(box, BACKUP):
                        raise
                name = self.free_name(box, "Aus " + root.split("/")[-1])
                self.nested.pop(target, None)  # scheitert das Umbenennen, holt unnest() es nach
                d.rename(box, item_id(d.find(box, BACKUP) or old), name)
            except DriveError as e:
                if e.login or e.down:
                    self.cleared.discard((root, target))
                    raise
                self.store.log("Das Backup in %s ließ sich nicht nach %s verschieben: %s" % (root, target, e), "warnung")
                return
            self.store.log("Backup aus %s nach %s/%s verschoben, damit Synology Photos die Originale nicht mehr zeigt" % (root, box, name))
            stamp = os.path.join(self.var, "last_backup")
            if os.path.exists(stamp):  # die Datenbanksicherung lag vielleicht mit darin: gleich eine neue anlegen
                os.remove(stamp)

    def unnest(self, root):
        """Ein umgezogenes Backup, dessen Umbenennen gescheitert ist, heisst noch _Backup/_Backup."""
        if time.time() < self.nested.get(root, 0):
            return
        d = self.drive()
        with self.lock:
            self.nested[root] = time.time() + 3600
            try:
                box = d.find(root, BACKUP) and root + "/" + BACKUP
                inner = box and d.find(box, BACKUP)
                if not inner or not is_dir(inner):
                    return
                names = {r["path"].split("/")[-1] for r in self.cfg["roots"] if self.target(r) == root}
                name = self.free_name(box, "Aus " + (names.pop() if len(names) == 1 else "Fotos"))
                d.rename(box, item_id(inner), name)
                self.store.log("%s/%s heißt jetzt %s" % (box, BACKUP, name))
            except DriveError as e:
                if e.login or e.down:
                    self.nested.pop(root, None)
                    raise
                self.store.log("Das doppelte %s in %s ließ sich nicht umbenennen, nächster Versuch in einer Stunde: %s" % (BACKUP, root, e), "warnung")

    def force_document(self, fid):
        """Der Nutzer sagt: Das Foto ist doch ein Dokument."""
        with self.lock:
            rec = self.store.get(fid)
            if not rec or rec["status"] != PHOTO:
                raise DriveError("Das ist kein zurückgestelltes Foto.")
            self.store.put(fid, status="Offen", data=dict(rec["data"], force=True), tries=0, retry=0,
                           note="Wird als Dokument einsortiert")
            self.epoch += 1

    # -- Steuerkopie -------------------------------------------------------
    def pending_copy(self, root, f):
        """Gerade hochgeladen, aber wegen einer Unterbrechung noch nicht vermerkt?"""
        for r in self.store.q("SELECT data FROM files WHERE root=? AND data LIKE '%\"copy\"%'", root):
            c = json.loads(r["data"]).get("copy") or {}
            if c and "id" not in c and (c["parent"], c["name"]) == (f["parent"], f["name"]):
                return True
        return False

    def tax_copy(self, conf, f, data, files):
        """Legt von steuerlich relevanten Dokumenten eine Kopie in JJJJ/Steuer. Fehler halten das Einsortieren nicht auf."""
        try:
            self.sync_copy(conf, f, data, {x["id"] for x in files})
            self.copy_retry.pop(f["id"], None)
        except DriveError as e:
            self.copy_retry[f["id"]] = time.time() + 1800
            self.store.log("Kopie von %s: %s" % (f["name"], e), "warnung")

    def sync_copy(self, conf, f, data, present):
        root, d = conf["path"], self.drive()
        sub = copy_folder(conf, data.get("facts"), data.get("taken") or f["mtime"]) if by_year(conf) and "problem" not in data else None
        if sub and (in_tax_folder(conf, f["parent"][len(root) + 1:]) or self.hidden(root, root + "/" + sub)):
            sub = None
        old = data.get("copy") or {}
        if old.get("id"):
            if self.copy_untouched(old):
                if sub and old["parent"].casefold() == (root + "/" + sub).casefold() and old["src"] == f["name"]:
                    return
                self.shelve_copy(root, old)
            elif old["id"] in present:  # vom Nutzer geaendert oder verschoben: gehoert jetzt ihm
                return
            old = {}
        if sub:
            content, dest = d.download(f["id"], f["name"]), d.ensure_folder(root, sub)
            item = d.find(old["parent"], old["name"]) if old and old["parent"] == dest else None
            if item and d.download(item_id(item), old["name"]) != content:
                item = None
            if not item:
                name = self.free_name(dest, f["name"])
                data["copy"] = {"parent": dest, "name": name}
                self.store.put(f["id"], data=data)
                d.upload(dest, name, content, "autorename")
                item = d.find(dest, name)
                if not item:
                    raise DriveError("Die Kopie ist nach dem Speichern nicht zu finden.")
            cid, name = item_id(item), item["name"]
            self.store.put(cid, root=root, parent=dest, name=name, status=COPY, data={}, note="Kopie von " + f["name"])
            data["copy"] = dict(id=cid, parent=dest, name=name, src=f["name"], mtime=item_mtime(item))
            self.store.put(f["id"], data=data)
            self.apply_labels(cid, {}, tax_labels(data["facts"]), lambda **kw: None)
            self.store.log("%s: %s/%s" % ("Kopie für die Krankenkasse" if sub.endswith(HEALTH) else "Steuerkopie", sub, name))
        elif data.get("facts") or old:
            data["copy"] = {}
            self.store.put(f["id"], data=data)

    def copy_untouched(self, c):
        try:
            i = self.drive()._wait(c["parent"], c["id"], timeout=0)
        except DriveError:  # Ordner geloescht
            return False
        return bool(i) and i.get("name") == c["name"] and item_mtime(i) == c["mtime"]

    def shelve_copy(self, root, c):
        """Nicht mehr passende Kopien werden nicht geloescht, sondern ins Backup gelegt."""
        self.drive().move(c["id"], self.drive().ensure_folder(root, BACKUP + ("/Alte Kopien Krankenkasse" if c["parent"].endswith("/" + HEALTH) else "/Alte Steuerkopien")))
        self.store.q("DELETE FROM files WHERE id=?", c["id"])

    def kept(self, f):
        self.store.log("%s: enthält vermutlich Passwörter oder Schlüssel und geht nicht an Haiku" % f["name"], "warnung")
        return ". Nicht an Haiku gesendet"

    def allow(self, fid):
        """Der Nutzer sagt: darf trotzdem an Haiku."""
        with self.lock:
            rec = self.store.get(fid)
            if rec and not (rec["note"] or "").startswith(guard.MARK) and self.index.stamp(fid):  # erst beim Einlesen oder beim Auswerten aufgefallen
                self.store.put(fid, data=dict(rec["data"], allow=True))
                self.index.drop([fid])  # die naechste Pruefung liest es ein
                return
            if not rec or not (rec["note"] or "").startswith(guard.MARK):
                raise DriveError("Dieses Dokument wurde nicht zurückgehalten.")
            if rec["status"] in ("Inbox", "Gelabelt"):
                self.redo(fid)
                rec = self.store.get(fid)
            self.store.put(fid, status="Offen", data=dict(self.fresh(rec["data"]), allow=True), tries=0, retry=0,
                           note="Von dir für Haiku freigegeben")
            self.epoch += 1

    def prepare(self, name, content, check=False):
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if not content:
            raise HaikuBad("Die Datei ist leer.")
        if ext in TEXT or ext in OFFICE:
            try:
                text = doctext.office_text(ext, content) if ext in OFFICE else content.decode("utf-8", "replace")
            except Exception as e:
                raise HaikuBad("Die Datei lässt sich nicht lesen: %s" % e)
            if not text.strip():
                raise HaikuBad("Die Datei enthält keinen Text.")
            if check and guard.in_text(text, ext):
                raise HaikuBad(guard.in_text(text, ext))
            return Haiku.block(ext, text=text[:60000]), False
        if ext != "pdf":
            raise HaikuBad("Dieses Dateiformat kann die App nicht lesen.")
        try:
            pdf = doctext.open_pdf(content)
            texts = doctext.page_texts(pdf)
            found = check and guard.in_text("\n".join(texts))
            scan = any(len(re.sub(r"\s", "", t)) < 25 for t in texts) and not doctext.is_signed(content)
            if found:
                raise HaikuBad(found)
            if len(pdf.pages) > CLASSIFY_PAGES:
                return Haiku.block("pdf", doctext.subset(pdf, 0, CLASSIFY_PAGES)), scan
        except HaikuBad:
            raise
        except Exception as e:
            raise HaikuBad("Das PDF lässt sich nicht öffnen: %s" % e)
        return Haiku.block("pdf", content), scan

    def text_layer(self, root, f, content, data):
        """Macht einen Scan durchsuchbar. Das Original liegt vorher im Backup."""
        try:
            pdf = doctext.open_pdf(content)
            pages = doctext.blank_pages(pdf)
            if len(pages) > OCR_PAGES:
                self.store.log("%s: nur die ersten %d Scan-Seiten werden durchsuchbar" % (f["name"], OCR_PAGES),
                               "warnung")
                pages = pages[:OCR_PAGES]
            texts = {}
            for n in range(0, len(pages), OCR_CHUNK):
                part = pages[n:n + OCR_CHUNK]
                if self.store.cost() >= self.cfg["budget"]:
                    raise HaikuPause("Das Monatsbudget von %.2f $ ist erreicht." % self.cfg["budget"], 3600)
                w = doctext.PdfWriter()
                for p in part:
                    w.add_page(pdf.pages[p])
                buf = doctext.io.BytesIO()
                w.write(buf)
                for k, t in self.haiku().ocr(buf.getvalue(), len(part)).items():
                    texts[part[k - 1]] = t
            if not any(t.strip() for t in texts.values()):
                data["ocr"] = "kein Text"
                return f["id"]
            new = doctext.add_text_layer(content, texts)
        except (DriveError, HaikuPause):
            raise
        except Exception as e:
            data["ocr"] = "fehlgeschlagen"
            self.store.log("%s: nicht durchsuchbar gemacht (%s)" % (f["name"], e), "warnung")
            return f["id"]
        now = self.drive().find(f["parent"], f["name"])
        if not now or item_id(now) != f["id"] or item_mtime(now) != f["mtime"]:
            raise DriveError("Die Datei wurde gerade geändert, neuer Versuch folgt.")
        if data.get("photo"):  # Original ist das Foto, und das liegt schon im Backup
            self.drive().upload(f["parent"], f["name"], new, "version")
            item, data["ocr"] = self.drive().find(f["parent"], f["name"]), "ja"
            if not item:
                raise DriveError("Die durchsuchbare PDF ist nach dem Speichern nicht zu finden.")
            return item_id(item)
        dest = self.drive().ensure_folder(root, BACKUP + "/" + time.strftime("%Y-%m"))
        stem, ext = os.path.splitext(f["name"])
        name = "%s (%s)%s" % (stem[:100], re.sub(r"\W", "", f["id"])[-8:], ext)
        if not self.drive().find(dest, name):
            self.drive().upload(dest, name, content, "autorename")
        saved = self.drive().find(dest, name)
        if not saved or self.drive().download(item_id(saved), name) != content:
            raise DriveError("Das Backup ließ sich nicht prüfen, Original bleibt unverändert.")
        self.drive().upload(f["parent"], f["name"], new, "version")
        item = self.drive().find(f["parent"], f["name"])
        if not item:
            raise DriveError("Die durchsuchbare PDF ist nach dem Speichern nicht zu finden.")
        data["ocr"], data["backup"] = "ja", dest + "/" + name
        return item_id(item)

    def plan(self, conf, f, data, files, dirs, loose):
        root, facts = conf["path"], data.get("facts") or {}
        if "problem" in data:
            return dict(folder=INBOX if loose else None, name=None, labels=[CHECK] if loose else [],
                        reason=data["problem"])
        tags = [clean_name(t, 30) for t in facts["tags"][:3]]
        tags = [t for t in tags if t and not t.casefold().startswith("steuer") and t not in (CHECK, TAXCHECK)]
        labels = list(dict.fromkeys(tax_labels(facts) + tags))
        if not loose:
            return dict(folder=None, name=None, labels=labels, reason="Liegt in einem Ordner, den du gewählt hast")
        examples = self.store.examples(root)
        rels = [d[len(root) + 1:] for d in dirs if d.split("/")[-1] != INBOX
                and not in_tax_folder(conf, d[len(root) + 1:])]
        yearly = by_year(conf)
        if yearly:
            rels = sorted({t for t in (topic(conf, r) for r in rels) if t})
        existing = {r.casefold(): r for r in rels}
        folder, reason = by_rule(facts, examples)
        if not folder or folder.casefold() not in existing:
            choice = [r for r in rels if not split_year(r)[1]][:400]
            samples = {}
            for x in files:
                if x["parent"] != root and not in_tax_folder(conf, x["parent"][len(root) + 1:]):
                    samples.setdefault(topic(conf, x["parent"][len(root) + 1:]), []).append(x["name"][:60])
            listing = [dict(path=r, samples=samples.get(r, [])[:3]) for r in choice]
            try:
                d = self.haiku().decide({k: v for k, v in facts.items() if k not in ("tags", "is_document")},
                                        f["name"], listing, similar(facts, examples), conf.get("new_folders"), yearly)
            except HaikuBad as e:
                return dict(folder=INBOX, name=None, labels=labels + [CHECK], reason=str(e))
            n, reason, folder = d["folder_number"], clean_name(d["reason"], 200), None
            # Zoegert Haiku nur, weil der Ordner fehlt, steht das Thema trotzdem fest.
            theme = d["new_folder"].split("/")[0].strip().casefold()
            clear = not n and theme in {t.casefold() for t in (THEMES if yearly else THEMES_FREE)}
            if d["confidence"] != "niedrig" or clear:
                if 1 <= n <= len(choice):
                    folder = choice[n - 1]
                elif conf.get("new_folders") or d["new_folder"].strip(" /").casefold() in existing:  # vorhanden, von Haiku uebersehen
                    parts = [clean_name(p, 40) for p in d["new_folder"].split("/")]
                    parts = [p for p in parts if p and p not in (INBOX, BACKUP) and not YEAR.match(p)][:2]
                    folder = "/".join(parts) or None
                    if folder and yearly:
                        folder = split_layout(folder)[1] or None
                    if folder and self.hidden(root, root + "/" + folder):
                        folder = None
            hit = choice[n - 1] if 1 <= n <= len(choice) else None
            own = self.doctor_folder(conf, facts, existing) if yearly and not (hit and folder) else None
            if own and hit not in (None, own) and "ärzte" in hit.casefold().split("/")[:-1]:
                own = None  # Haiku schwankt zwischen zwei Aerzten: das prueft ein Mensch
            if own and (not folder or "ärzte" in folder.casefold().split("/")):  # die Praxis steht fest, also kein Zweifel
                if not folder:
                    reason = "Ordner der Arztpraxis"
                folder = own
            if not folder:
                same = self.same_provider(conf, facts, examples, files)
                if same and (same.casefold() in existing or conf.get("new_folders")):
                    folder, reason = same, "Dort liegen schon Dokumente dieses Anbieters"
            if not folder and not n and not conf.get("new_folders"):
                reason = (reason or "Kein Ordner passt") + " · „Fehlende Themenordner anlegen“ ist aus"
            if not folder:
                self.store.log("%s kommt in die _Inbox. Zur Wahl standen in %s: %s" % (f["name"], root, ", ".join(choice[:60]) or "noch keine Ordner"))
                return dict(folder=INBOX, name=None, labels=labels + [CHECK], reason=reason or "Kein Ordner passt")
        if yearly and folder.split("/")[-1].casefold() == "ärzte":  # jeder Arzt hat seinen eigenen Ordner
            doctor = clean_name(facts.get("doctor") or facts.get("provider"), 40)
            if doctor and (conf.get("new_folders") or (folder + "/" + doctor).casefold() in existing) \
                    and not self.hidden(root, root + "/" + folder + "/" + doctor):
                folder += "/" + doctor
        folder = existing.get(folder.casefold(), folder)
        day = valid_date(facts.get("date"))
        if yearly:
            kind = TYPE_FOLDER.get(facts["doc_type"], "Sonstiges")
            for e in examples:  # hat der Nutzer solche Dokumente unter eine andere Dokumentart gelegt?
                o = e["facts"]
                if e["source"] == "user" and o.get("type_folder") and o.get("doc_type") == facts["doc_type"] \
                        and norm(o.get("provider")) == norm(facts.get("provider")):
                    kind = o["type_folder"]
                    break
            year = day.year if day else time.localtime(data.get("taken") or f["mtime"] or time.time()).tm_year
            if not day:
                reason += " · Kein Datum im Dokument gefunden, Jahr stammt vom Dateidatum"
            folder = arrange(conf, year, kind, folder)
        elif day and any(split_year(r) == (folder, True) for r in rels):  # Jahresordner nur, wo es schon welche gibt
            folder += "/%d" % day.year
        name = None
        if self.cfg["rename"]:
            stem = clean_name(" ".join(x for x in (facts["provider"] or facts["sender"], facts["title"]) if x), 99)
            if day:  # am Ende, damit Dokumente eines Anbieters beieinander stehen
                stem = (stem + " " + day.isoformat()[:7 if month_only(facts.get("date")) else 10]).strip()
            if stem:
                name = stem + (data.get("ext") or os.path.splitext(f["name"])[1].lower())
        return dict(folder=folder, name=name, labels=labels, reason=reason)

    def same_provider(self, conf, facts, examples, files):
        """Thema, unter dem alle bisherigen Dokumente dieses Anbieters liegen. None, wenn es keins oder mehrere gibt."""
        who, root = norm(facts.get("provider")), conf["path"]
        if len(who) < 5:
            return None
        found = {e["folder"] for e in examples if norm(e["facts"].get("provider")) == who}
        for x in files:  # auch ohne Gelerntes: Die App stellt den Anbieter an den Anfang des Dateinamens
            rel = x["parent"][len(root) + 1:]
            if rel and rel != INBOX and not in_tax_folder(conf, rel) and norm(x["name"]).startswith(who):
                found.add(topic(conf, rel))
        found.discard("")
        return found.pop() if len(found) == 1 else None

    def doctor_folder(self, conf, facts, existing):
        """Ordner des Arztes oder der Praxis: der vorhandene, sonst ein neuer, wenn neue Ordner erlaubt sind."""
        doctor = clean_name(facts.get("doctor"), 40)
        if not doctor:
            return None
        paths = [r.split("/") for r in existing.values()]
        tops = {"/".join(p[:k + 1]) for p in paths for k, x in enumerate(p) if x.casefold() == "ärzte"}
        for top in sorted(tops) or ["Ärzte"]:
            folder = existing.get((top + "/" + doctor).casefold())
            if folder:
                return folder
        folder = (sorted(tops) or ["Ärzte"])[0] + "/" + doctor
        return folder if conf.get("new_folders") and not self.hidden(conf["path"], conf["path"] + "/" + folder) else None

    def safe_move(self, root, fid, name, dest):
        """Verschiebt und prueft den Namen. Verliert die Datei dabei ihre Endung, bekommt sie den Namen zurueck."""
        d, ext = self.drive(), os.path.splitext(name)[1].lower()

        def repair(folder, now):
            if not ext or os.path.splitext(now)[1].lower() == ext:
                return now
            want = self.free_name(folder, name)
            self.store.log("Drive hat %s beim Verschieben in „%s“ umbenannt (Ordner %s, Ziel %s). Name wird "
                           "wiederhergestellt." % (name, now, folder, dest), "warnung")
            d.rename(folder, fid, want)
            return want
        try:
            now = d.move(fid, dest).get("name") or name
        except DriveError:
            left = d._wait(root, fid, timeout=0)
            self.store.log("Schritt Verschieben fehlgeschlagen: %s, Ziel %s, liegt jetzt %s" % (
                name, dest, "im Root-Ordner als „%s“" % left.get("name") if left else "nicht mehr im Root-Ordner"),
                "warnung")
            if left:
                repair(root, left.get("name") or "")
            raise
        self.store.log("Schritt Verschieben: %s → %s/%s" % (name, dest, now), "debug")
        return repair(dest, now)

    def free_name(self, root, name):
        used = {(i.get("name") or "").casefold() for i in self.drive().list(root)}
        stem, ext = os.path.splitext(name)
        n, out = 2, name
        while out.casefold() in used:
            out, n = "%s (%d)%s" % (stem, n, ext), n + 1
        return out

    def apply_labels(self, fid, data, names, save):
        if "labels" in data:
            return
        have = self.drive().labels()
        low = {k.casefold(): k for k in have}
        done, ids = [], []
        for n in names:
            real = low.get(n.casefold())
            fixed = n in (CHECK, TAXCHECK) or n.startswith("Steuer ") or n in tax_labels(data.get("facts") or {})
            if not real:
                if not fixed and len(have) >= MAX_LABELS:
                    continue
                color = "rot" if n in (CHECK, TAXCHECK) else "gruen" if fixed else "blau"
                have[n] = self.drive().create_label(n, color)
                low[n.casefold()] = real = n
            done.append(real)
            ids.append(have[real])
        self.drive().set_labels(fid, ids)
        data["labels"] = done
        save()

    # -- Sicherung der Datenbank -------------------------------------------
    def backup_db(self):
        """Einmal am Tag, nur in den eigenen Drive-Bereich: In Teamordnern koennten andere mitlesen."""
        own = [r["path"] for r in self.cfg["roots"] if r["path"].split("/")[1] == "mydrive" and not self.target(r)]
        stamp, today = os.path.join(self.var, "last_backup"), time.strftime("%Y-%m-%d")
        try:
            with open(stamp) as f:
                if f.read() == today:
                    return
        except OSError:
            pass
        if not own or not self.cfg["db_backup"]:
            return
        with self.lock:
            box = self.drive().ensure_folder(own[0], BACKUP)
            self.drive().upload(box, DBFILE, self.store.dump(), "version")
        with open(stamp, "w") as f:
            f.write(today)
        self.store.log("Datenbank gesichert in " + box)

    def restore_db(self):
        with self.lock:
            for r in self.cfg["roots"]:
                if not self.drive().find(r["path"], BACKUP):
                    continue
                hit = self.drive().find(r["path"] + "/" + BACKUP, DBFILE)
                if hit:
                    self.store.load(self.drive().download(item_id(hit), DBFILE))
                    self.store.log("Datenbank aus der Sicherung eingelesen")
                    return
            raise DriveError("In den Root-Ordnern liegt keine Sicherung.")

    # -- Aktionen aus der Oberflaeche --------------------------------------
    @staticmethod
    def fresh(data):
        """Was beim neuen Einsortieren weitergilt. Nach geaenderten Regeln wird auch neu ausgelesen."""
        drop = {"plan", "labels", "problem"} | ({"facts"} if data.get("rules", 1) < RULES_VERSION else set())
        return {k: v for k, v in data.items() if k not in drop}

    def redo(self, fid):
        """Legt ein Dokument zurueck und entscheidet neu. Bezahltes Auslesen gilt weiter, solange die Regeln gleich sind."""
        with self.lock:
            if (self.store.get(fid) or {}).get("status") != "Rückgängig":
                self.undo(fid, keep_copy=True)  # passt die Steuerkopie danach noch, bleibt sie liegen
            rec = self.store.get(fid)
            data = self.fresh(rec["data"])
            data["from"], data["again"] = {"parent": rec["parent"], "name": rec["name"]}, True
            self.store.put(fid, status="Offen", data=data, tries=0, retry=0, note="Wird neu einsortiert")
            self.epoch += 1

    def forget_roots(self):
        """Eintraege entfernter Root-Ordner vergessen. Dateien in Drive und Gelerntes bleiben."""
        with self.lock:
            keep = [r["path"] for r in self.cfg["roots"]]
            where = " WHERE root NOT IN (%s)" % ",".join("?" * len(keep))
            n = self.store.q("SELECT COUNT(*) n FROM files" + where + " AND status!='Bestand'", *keep)[0]["n"]
            self.store.q("DELETE FROM files" + where, *keep)
            self.store.q("DELETE FROM roots" + where.replace("root", "path"), *keep)
            self.index.keep_roots(keep)
            self.epoch += 1
        if n:
            self.store.log("%d Einträge entfernter Root-Ordner aus der Liste genommen, die Dateien bleiben in Drive" % n)

    def redo_all(self):
        """Alles, was die App selbst einsortiert hat. Von Hand Abgelegtes bleibt liegen.

        Liegt etwas noch in der anderen Reihenfolge der Ordner, zieht es nur um. Dafuer braucht es kein Haiku."""
        n = self.rearrange()
        if n:
            self.store.log("%d Dokumente in die neue Ordnerstruktur verschoben, ohne Haiku" % n)
            self.rescan()
            return
        for r in self.store.q("SELECT id,name,root FROM files WHERE status IN ('Einsortiert','Inbox')"):
            rec = self.store.get(r["id"])
            if rec and rec["data"].get("from", {}).get("parent") == r["root"]:
                try:
                    self.redo(r["id"])
                    n += 1
                except DriveError as e:
                    self.store.log("%s: %s" % (r["name"], e), "warnung")
        self.store.log("%d Dokumente werden neu einsortiert" % n)
        self.rescan()

    def rearrange(self):
        n = 0
        for conf in self.cfg["roots"]:
            root = conf["path"]
            if not by_year(conf) or self.target(conf):
                continue
            for r in self.store.q("SELECT id FROM files WHERE root=? AND status IN ('Einsortiert','Von dir abgelegt')", root):
                with self.lock:
                    rec = self.store.get(r["id"])
                    rel = rec["parent"][len(root) + 1:] if rec else ""
                    kind, theme = split_layout(rel)
                    if not kind or not theme or not YEAR.match(rel.split("/")[0]) or in_tax_folder(conf, rel):
                        continue
                    want = arrange(conf, rel.split("/")[0], kind, theme)
                    if want.casefold() == rel.casefold() or self.hidden(root, root + "/" + want):
                        continue
                    self.epoch += 1
                    try:
                        if not self.drive()._wait(rec["parent"], r["id"], timeout=0):  # inzwischen woanders
                            continue
                        dest = self.drive().ensure_folder(root, want)
                        name = self.safe_move(rec["parent"], r["id"], rec["name"], dest)
                        self.store.put(r["id"], parent=dest, name=name)
                        n += 1
                    except DriveError as e:
                        self.store.log("%s: %s" % (rec["name"], e), "warnung")
                        if e.login or e.down:
                            return n
        return n

    def undo(self, fid, keep_copy=False):
        with self.lock:
            self.epoch += 1
            rec = self.store.get(fid)
            if not rec or rec["status"] not in ("Einsortiert", "Inbox", "Gelabelt") or "from" not in rec["data"]:
                raise DriveError("Das lässt sich nicht rückgängig machen.")
            orig, d = rec["data"]["from"], self.drive()
            if not d._wait(rec["parent"], fid, timeout=0):
                raise DriveError("Die Datei liegt nicht mehr dort, wo die App sie abgelegt hat.")
            have = d.labels()
            d.set_labels(fid, [have[l] for l in rec["data"].get("labels", []) if l in have], "delete")
            name = rec["name"]
            if rec["parent"] != orig["parent"]:
                name = d.move(fid, orig["parent"]).get("name") or name
            if name != orig["name"]:
                want = self.free_name(orig["parent"], orig["name"])
                d.rename(orig["parent"], fid, want)
                name = want
            self.store.forget(fid)
            old = rec["data"].get("copy") or {}
            if old and not keep_copy:
                if old.get("id") and self.copy_untouched(old):
                    self.shelve_copy(rec["root"], old)
                self.store.put(fid, data={k: v for k, v in rec["data"].items() if k != "copy"})
            self.store.put(fid, parent=orig["parent"], name=name, status="Rückgängig", note="")
            self.store.log("Rückgängig gemacht: " + name)

    def selftest(self, root):
        """Spielt alle Drive-Aufrufe mit einer eigenen Testdatei durch, ohne Haiku."""
        steps, d = [], self.drive()
        base = self.target(next(r for r in self.cfg["roots"] if r["path"] == root)) or root  # im Fotoordner kein Backup anlegen
        name, box = "KI-Selbsttest.txt", base + "/" + BACKUP

        def step(title, fn):
            try:
                r = fn()
                steps.append(dict(title=title, ok=True, info=""))
                return r
            except Exception as e:
                steps.append(dict(title=title, ok=False, info=str(e)))
                raise

        def check(cond, msg):
            if not cond:
                raise DriveError(msg)
        with self.lock:
            d.recheck()
            self.probe = [self.key(box, ""), time.time(), None]
            try:
                step("Ordner lesen", lambda: d.list(root))
                step("Ordner anlegen", lambda: d.ensure_folder(base, BACKUP + "/Selbsttest"))
                self.probe = [self.key(box, ""), time.time(), None]
                step("Datei hochladen", lambda: d.upload(box, name, b"Test 1", "autorename"))
                item = step("Datei finden", lambda: d.find(box, name) or check(False, "Datei nicht gefunden"))
                fid = item_id(item)
                step("Datei herunterladen", lambda: check(d.download(fid, name) == b"Test 1", "Inhalt weicht ab"))
                step("Neue Version speichern", lambda: (
                    d.upload(box, name, b"Test 2", "version"),
                    check(d.download(item_id(d.find(box, name)), name) == b"Test 2", "Inhalt weicht ab")))
                fid = item_id(d.find(box, name))
                label = step("Label anlegen", lambda: d.labels().get(CHECK) or d.create_label(CHECK, "rot"))
                has = lambda: [str(l.get("label_id")) for l in d.find(box, name)["labels"]] if "labels" in d.find(box, name) else None
                step("Label setzen", lambda: (d.set_labels(fid, [label]), check(has() in (None, [label]), "Das Label fehlt an der Datei")))
                step("Label entfernen", lambda: (d.set_labels(fid, [label], "delete"), check(not has(), "Das Label ist noch an der Datei")))
                new = "KI-Selbsttest %s.txt" % time.strftime("%Y-%m-%d %H%M%S")
                step("Umbenennen", lambda: d.rename(box, fid, new))
                step("Verschieben", lambda: d.move(fid, box + "/Selbsttest"))
            except Exception:
                pass
        steps.append(dict(title="Zugriff auf Drive: " + d.interface(), ok=True, optional=True, info=d.why and "Offizielle Synology-API nicht nutzbar. " + d.why))
        self._mine = None
        loc, blocked = self.on_disk(root)
        blocked = blocked or watch.unreadable(loc)
        w, limit, info = self._watcher, "", ""
        if not blocked and w and not w.ok:
            limit = w.why
        elif not blocked and w and w.is_alive() and all(s["ok"] for s in steps):  # echte Messung mit der Testdatei
            end = time.time() + PROBE
            while self.probe[2] is None and time.time() < end:
                time.sleep(0.1)
            if self.probe[2] is None:
                self.deaf, self.watch_ok = True, False
                limit = "Die Testdatei wurde nicht gemeldet. Die App prüft die Root-Ordner im eingestellten Abstand."
                self.wake.set()
            else:
                info = "Testdatei nach %s Sekunden gemeldet" % ("%.1f" % max(0, self.probe[2] - self.probe[1])).replace(".", ",")
        elif not blocked:
            info = "Nur das Leserecht geprüft. Gemessen wird, wenn die App eingeschaltet ist."
        self.probe = None
        problem = photo.check()
        steps.append(dict(title="Fotoerkennung", ok=not problem, optional=True, info=problem))
        steps.append(dict(title="Sofortmeldung bei neuen Dateien", ok=not blocked and not limit, optional=True,
                          info=(limit or info) if not blocked else "Dem Paketbenutzer KIAblage fehlt das Leserecht auf %s. Die App prüft die Root-Ordner im eingestellten Abstand." % blocked))
        return steps
