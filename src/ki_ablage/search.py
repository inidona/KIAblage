"""Suche in den eigenen Dokumenten nach Woertern und nach Sinn. Alles rechnet und liegt auf der NAS.

search.onnx macht aus einem Textabschnitt 384 Zahlen. Aehnlicher Sinn ergibt aehnliche Zahlen, auch ohne gemeinsame Woerter.
Es ist multilingual-e5-small (MIT-Lizenz), gekuerzt mit tools/suchmodell.py. Eine Vektordatenbank braucht es bei einigen
Tausend Dokumenten nicht: SQLite haelt die Zahlen, numpy vergleicht sie alle.
"""
import json
import math
import os
import re
import sqlite3
import threading
import unicodedata

from . import photo

HERE = os.path.dirname(__file__)
VERSION = 3  # erhoehen, wenn vorhandene Eintraege neu gelesen werden muessen
PART, PARTS, TOKENS = 900, 40, 254  # Zeichen je Abschnitt, Abschnitte je Dokument, Grenze des Modells
LIKE = 0.83  # Aehnlichkeit, ab der ein Dokument ohne gemeinsames Wort als passend gilt. Gemessen: 92 % der richtigen liegen darueber
FOUND, NEAR = 20, 0.04  # Treffer je Suche; so weit darf ein Treffer ohne gemeinsames Wort hinter dem besten liegen
WHOLE = 7  # bis zu so vielen Abschnitten bekommt Haiku ein Dokument ganz
STOP = set("aber als am an auf aus bei bin bis das dass dem den der des die dies diese dieser doch ein eine einem einen einer eines er es "
           "für habe haben hat ich ihr im in ist ja kann man mein meine meinem meinen meiner mich mir mit nach nicht noch nur ob oder "
           "sich sie sind so um und uns unser unsere vom von vor wann war was welche welcher welches wenn wer wie wir wird wo wurde "
           "zu zum zur alle gibt steht viel wieviel kostet gekostet bezahlt hoch waren hatte hatten wurden insgesamt".split())
_lock, _model, _timer = threading.Lock(), {}, None


class Pieces:
    """Zerlegt Text in die Wortstuecke des Modells: die wahrscheinlichste Zerlegung jedes Wortes."""

    def __init__(self, vocab):
        self.known = {p: (i, score) for i, (p, score) in enumerate(vocab) if i > 3 and p != "<mask>"}
        self.longest = max(map(len, self.known))
        self.unknown = min(score for _, score in self.known.values()) - 10
        self.words = {}

    def word(self, w):
        n = len(w)
        best, back = [0.0] + [-1e18] * n, [None] * (n + 1)
        for i in range(n):
            single = False
            for j in range(i + 1, min(n, i + self.longest) + 1):
                hit = self.known.get(w[i:j])
                if hit:
                    single |= j == i + 1
                    if best[i] + hit[1] > best[j]:
                        best[j], back[j] = best[i] + hit[1], (i, hit[0])
            if not single and best[i] + self.unknown > best[i + 1]:
                best[i + 1], back[i + 1] = best[i] + self.unknown, (i, 3)
        out, j = [], n
        while j:
            j, piece = back[j]
            if not (piece == 3 and out and out[-1] == 3):
                out.append(piece)
        return out[::-1]

    def __call__(self, text):
        out = []
        for w in clean(text).split():
            w = "▁" + w[:200]
            if w not in self.words:
                if len(self.words) > 50000:
                    self.words.clear()
                self.words[w] = self.word(w)
            out += self.words[w]
        return out


def clean(text):
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"[\x00-\x08\x0e-\x1f\x7f\xad\u200b-\u200f\ufeff]", "", text)


def ready():
    return photo.Image is not None  # dort werden numpy und onnxruntime geladen


def vector(text, kind):
    """kind: 'passage' fuer Dokumente, 'query' fuer Fragen. So wurde das Modell trainiert."""
    np = photo.numpy
    with _lock:
        if "cut" not in _model:
            with open(os.path.join(HERE, "search.json"), encoding="utf-8") as f:
                _model["cut"] = Pieces(json.load(f))
        ids = [0] + _model["cut"]("%s: %s" % (kind, text))[:TOKENS] + [2]
    ids = np.array([ids], np.int64)
    out = photo.model("search.onnx").run(None, {"input_ids": ids, "attention_mask": np.ones_like(ids),
                                                "token_type_ids": np.zeros_like(ids)})[0][0].mean(0)
    return out / np.linalg.norm(out)


def release():
    """Speicher freigeben, wenn nichts mehr einzulesen ist. Die naechste Suche laedt das Modell neu."""
    with _lock:
        _model.clear()
    photo._sessions.pop("search.onnx", None)


def release_later(seconds=600):
    """Nach der letzten Suche bleibt das Modell noch kurz geladen."""
    global _timer
    if _timer:
        _timer.cancel()
    _timer = threading.Timer(seconds, release)
    _timer.daemon = True
    _timer.start()


def split(text):
    """Abschnitte an Zeilen- oder Wortgrenzen."""
    text, out = re.sub(r"[ \t]+", " ", re.sub(r"\s*\n\s*", "\n", clean(text))).strip(), []
    while text and len(out) < PARTS:
        cut = len(text)
        if cut > PART:
            cut = max(text.rfind("\n", PART // 2, PART), 0) or max(text.rfind(" ", PART // 2, PART), 0) or PART
        out.append(text[:cut].strip())
        text = text[cut:].strip()
    return out


def terms(text):
    words = re.findall(r"\w+", clean(text).casefold())
    return list(dict.fromkeys(w for w in words if len(w) > 1 and w not in STOP))[:12]


class Index:
    """Eigene Datei neben dem Gedaechtnis: Sie laesst sich jederzeit neu aufbauen und gehoert nicht in die Sicherung."""

    def __init__(self, path):
        self.lock = threading.RLock()
        try:
            self.open(path)
        except sqlite3.DatabaseError:  # beschaedigt: neu anfangen, alles darin laesst sich wieder einlesen
            for end in ("", "-wal", "-shm"):
                if os.path.exists(path + end):
                    os.remove(path + end)
            self.open(path)

    def open(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        os.chmod(path, 0o600)
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY, root TEXT, stamp TEXT);
            CREATE TABLE IF NOT EXISTS parts(doc TEXT, text TEXT, low TEXT, vec BLOB);
            CREATE INDEX IF NOT EXISTS parts_doc ON parts(doc);
            CREATE TABLE IF NOT EXISTS links(doc TEXT PRIMARY KEY, root TEXT, stamp TEXT, sum TEXT, first TEXT, last TEXT);
            CREATE TABLE IF NOT EXISTS statements(sum TEXT PRIMARY KEY, data TEXT);""")
        if self.db.execute("PRAGMA user_version").fetchone()[0] < 1:  # seit 0.7.18 zaehlen IBANs nicht mehr als Zugangscodes: Zurueckgehaltenes neu pruefen
            self.db.execute("DELETE FROM docs WHERE id NOT IN (SELECT doc FROM parts)")
            self.db.execute("PRAGMA user_version=1")

    def q(self, sql, *args):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def stamps(self, root):
        return dict(self.q("SELECT id,stamp FROM docs WHERE root=?", root))

    def put(self, doc, root, stamp, head, text):
        """head steht vor jedem Abschnitt, damit auch Seite 3 noch weiss, wovon das Dokument handelt."""
        np, rows = photo.numpy, []
        for part in split(text) or ([""] if head else []):
            v = vector((head + "\n" + part).strip(), "passage")
            rows.append((doc, part, (head + "\n" + part).casefold(), np.float16(v).tobytes()))
        with self.lock:
            self.db.execute("BEGIN")
            self.db.execute("DELETE FROM parts WHERE doc=?", (doc,))
            self.db.executemany("INSERT INTO parts VALUES(?,?,?,?)", rows)
            self.db.execute("INSERT OR REPLACE INTO docs VALUES(?,?,?)", (doc, root, stamp))
            self.db.execute("COMMIT")

    def drop(self, docs, purge=()):
        """Vergisst Dokumente. Ihre Buchungen nur bei denen in purge sofort: Andere tauchen vielleicht gleich wieder auf, dann raeumt settle auf."""
        with self.lock:
            sums = [s for d in purge for s, in self.db.execute("SELECT sum FROM links WHERE doc=?", (d,)).fetchall()]
            for d in purge:
                self.db.execute("DELETE FROM links WHERE doc=?", (d,))
            for d in docs:
                self.db.execute("DELETE FROM parts WHERE doc=?", (d,))
                self.db.execute("DELETE FROM docs WHERE id=?", (d,))
            for s in sums:
                self.db.execute("DELETE FROM statements WHERE sum=? AND sum NOT IN (SELECT sum FROM links)", (s,))
            if purge:  # sonst steht es noch in suche.db-wal
                self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def keep_roots(self, roots):
        known = {r for r, in self.q("SELECT root FROM docs UNION SELECT root FROM links")} - set(roots)
        for r in known:
            gone = set(self.stamps(r)) | {d for d, in self.q("SELECT doc FROM links WHERE root=?", r)}
            self.drop(gone, purge=gone)

    def clear(self):
        with self.lock:
            n = sum(self.db.execute("DELETE FROM " + x).rowcount for x in ("parts", "docs"))
            self.forget_statements(n)

    # -- Buchungen aus Kontoauszuegen (spending.py) --------------------------
    def forget_statements(self, more=0):
        with self.lock:
            if not more + sum(self.db.execute("DELETE FROM " + x).rowcount for x in ("links", "statements")):
                return  # VACUUM schreibt die ganze Datei neu und haelt solange alles auf
            self.db.execute("VACUUM")
            self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def settle(self, alive, valid):
        """Alles ist eingelesen: Buchungen ohne Datei und solche, die nicht mehr gelten, werden nicht mehr gebraucht. alive(Dokument), valid(Auszug)"""
        with self.lock:
            links = {d for d, in self.q("SELECT doc FROM links")}
            old = [s for s, d in self.q("SELECT sum,data FROM statements") if not valid(json.loads(d))]
            for d in [d for d in links if not alive(d)]:
                self.db.execute("DELETE FROM links WHERE doc=?", (d,))
            for s in old:
                self.db.execute("DELETE FROM statements WHERE sum=?", (s,))
            if self.db.execute("DELETE FROM statements WHERE sum NOT IN (SELECT sum FROM links)").rowcount or old:
                self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def links(self):
        return {d: dict(stamp=t, sum=s, first=a, last=b) for d, t, s, a, b in self.q("SELECT doc,stamp,sum,first,last FROM links")}

    def linked(self, doc):
        """Pruefsumme des Auszugs, wenn sie zum heutigen Inhalt der Datei gehoert."""
        found = self.q("SELECT sum FROM links WHERE doc=? AND stamp=?", doc, self.stamp(doc))
        return found[0][0] if found else None

    def link(self, doc, root, stamp, digest, first="", last=""):
        self.q("INSERT OR REPLACE INTO links VALUES(?,?,?,?,?,?)", doc, root, stamp, digest, first, last)

    def relink(self, doc, root, stamp, digest):
        """Beim Einlesen: Gehoert dieser Inhalt zu einem schon bezahlten Auszug, zeigt er wieder auf dessen Buchungen."""
        with self.lock:
            old = self.q("SELECT first,last FROM links WHERE sum=? OR doc=? ORDER BY sum=? DESC", digest, doc, digest)
            if self.q("SELECT 1 FROM statements WHERE sum=?", digest):
                self.link(doc, root, stamp, digest, *(old[0] if old else ("", "")))
            else:  # gleicher Inhalt: Vielleicht wartet gerade eine Auswertung auf Haiku
                self.q("DELETE FROM links WHERE doc=? AND sum!=?", doc, digest)
                self.q("UPDATE links SET root=?,stamp=? WHERE doc=?", root, stamp, doc)

    def statement(self, digest):
        found = self.q("SELECT data FROM statements WHERE sum=?", digest)
        return json.loads(found[0][0]) if found else None

    def save_statement(self, digest, data):
        self.q("INSERT OR REPLACE INTO statements VALUES(?,?)", digest, json.dumps(data, ensure_ascii=False))

    def stamped(self):
        """Alles, was mit den heutigen Regeln eingelesen ist, auch Zurueckgehaltenes."""
        return dict(self.q("SELECT id,stamp FROM docs WHERE stamp LIKE ?", "%d|%%" % VERSION))

    def stamp(self, doc):
        found = self.q("SELECT stamp FROM docs WHERE id=? AND stamp LIKE ?", doc, "%d|%%" % VERSION)
        return found[0][0] if found else None

    def heads(self):
        """Anfang jedes Dokuments."""
        return dict(self.q("SELECT doc,text FROM parts WHERE rowid IN (SELECT MIN(rowid) FROM parts GROUP BY doc)"))

    def count(self):
        return self.q("SELECT COUNT(*) FROM docs WHERE stamp LIKE ?", "%d|%%" % VERSION)[0][0]

    def known(self):
        """Dokumente, von denen es etwas zu finden gibt. Zurueckgehaltene mit Passwoertern haben keinen Abschnitt.
        Eintraege einer aelteren Version zaehlen erst wieder, wenn sie mit den heutigen Regeln geprueft sind."""
        return {d for d, in self.q("SELECT DISTINCT doc FROM parts JOIN docs ON docs.id=doc WHERE stamp LIKE ?", "%d|%%" % VERSION)}

    def find(self, question, allowed, where=None):
        """Beste Dokumente zuerst: [(Nummer, Textstelle, gefundene Woerter)]. allowed(Nummer) entscheidet, was sichtbar ist.
        where: {Nummer: Ordner und Name}, damit auch „2024“ oder „Ärzte“ aus dem Ordner zaehlen."""
        words = terms(question)
        rows = self.q("SELECT rowid,doc,vec FROM parts")
        seen = {d: allowed(d) for d in {r[1] for r in rows}}
        rows = [r for r in rows if seen[r[1]]]
        if not rows or not question.strip():
            return []
        np, where = photo.numpy, {d: clean(t).casefold() for d, t in (where or {}).items()}
        hits, weight = {}, {}
        for w in words:
            found = {r for r, in self.q("SELECT rowid FROM parts WHERE instr(low,?)", w)}
            weight[w] = math.log(1 + len(rows) / (1 + len(found)))
            for r in found:
                hits.setdefault(r, []).append(w)
        near = np.frombuffer(b"".join(r[2] for r in rows), np.float16).reshape(len(rows), -1).astype(np.float32) @ vector(question[:1000], "query")
        by_word, by_sense = {}, {}
        for (rid, doc, _), s in zip(rows, near):
            path = where.get(doc, "")
            points = sum(weight[w] for w in words if w in hits.get(rid, ()) or w in path)
            if points > by_word.get(doc, (0,))[0]:
                by_word[doc] = (points, rid)
            if s > by_sense.get(doc, (-1,))[0]:
                by_sense[doc] = (float(s), rid)
        score = {}
        for ranking in (by_word, by_sense):  # Raenge statt Punkte, weil beide Skalen nicht vergleichbar sind
            last, place = None, 0
            for n, (doc, (points, _)) in enumerate(sorted(ranking.items(), key=lambda x: -x[1][0])):
                if points != last:
                    last, place = points, n
                score[doc] = score.get(doc, 0) + 1 / (20 + place)
        best = max(s for s, _ in by_sense.values())
        docs = [d for d in sorted(score, key=lambda d: -score[d]) if d in by_word or by_sense[d][0] > max(LIKE, best - NEAR)][:FOUND]
        out = []
        for d in docs:
            rid = (by_word.get(d) or by_sense[d])[1]
            out.append((d, self.q("SELECT text FROM parts WHERE rowid=?", rid)[0][0], hits.get(rid, [])))
        return out

    def passages(self, doc, hit):
        """Text eines Dokuments fuer Haiku. Lange Dokumente: Anfang, Umgebung des Treffers und Ende, dort steht oft die Summe."""
        parts = [t for t, in self.q("SELECT text FROM parts WHERE doc=? ORDER BY rowid", doc)]
        if len(parts) <= WHOLE:
            return "\n".join(parts)
        at = parts.index(hit) if hit in parts else 0
        keep = sorted({0, at - 1, at, at + 1, at + 2, len(parts) - 2, len(parts) - 1} & set(range(len(parts))))
        return "\n".join(("" if n == 0 or n - 1 in keep else "[…]\n") + parts[n] for n in keep)


def excerpt(text, words, size=220):
    """Kurze Textstelle um das erste gefundene Wort."""
    text = " ".join(text.split())
    low = text.casefold()
    at = min([low.find(w) for w in words if w in low] or [0])
    start = max(0, at - size // 3)
    if start:
        start = text.find(" ", start) + 1
    out = text[start:start + size]
    return ("… " if start else "") + out + (" …" if start + size < len(text) else "")
