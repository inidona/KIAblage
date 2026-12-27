"""Einstellungen (config.json) und Gedaechtnis (SQLite) der App."""
import json
import os
import sqlite3
import tempfile
import threading
import time

DEFAULTS = {"api_key": "", "user": "", "password": "", "device_id": "", "roots": [],
            "exclude": ["Privat"], "budget": 5.0, "rename": True, "text_layer": True, "active": False,
            "db_backup": True, "interval": 5, "photos": True}

TABLES = {"files": "id,root,parent,name,status,note,data,tries,retry,updated",
          "examples": "file_id,root,folder,source,facts,updated", "roots": "path,since", "cost": "month,usd"}


GLOBAL = {"dsm_port": None, "everyone": False, "users": []}


class Config:
    def __init__(self, path, defaults=DEFAULTS):
        self.path = path
        self.lock = threading.Lock()
        self.data = dict(defaults)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.data.update(json.load(f))

    def __getitem__(self, k):
        return self.data[k]

    def update(self, **kw):
        with self.lock:
            new = dict(self.data, **kw)
            tmp = self.path + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(new, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
            self.data = new


class Store:
    def __init__(self, path):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        os.chmod(path, 0o600)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY, root TEXT, parent TEXT, name TEXT, status TEXT,
                note TEXT DEFAULT '', data TEXT DEFAULT '{}', tries INTEGER DEFAULT 0, retry REAL DEFAULT 0,
                updated REAL);
            CREATE INDEX IF NOT EXISTS files_updated ON files(updated);
            CREATE TABLE IF NOT EXISTS examples(file_id TEXT PRIMARY KEY, root TEXT, folder TEXT, source TEXT,
                facts TEXT, updated REAL);
            CREATE TABLE IF NOT EXISTS roots(path TEXT PRIMARY KEY, since REAL);
            CREATE TABLE IF NOT EXISTS cost(month TEXT PRIMARY KEY, usd REAL);
            CREATE TABLE IF NOT EXISTS log(ts REAL, level TEXT, text TEXT);""")

    def q(self, sql, *args):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def get(self, fid):
        r = self.q("SELECT * FROM files WHERE id=?", fid)
        if not r:
            return None
        d = dict(r[0])
        d["data"] = json.loads(d["data"])
        return d

    def put(self, fid, **kw):
        if "data" in kw:
            kw["data"] = json.dumps(kw["data"], ensure_ascii=False)
        kw["updated"] = time.time()
        with self.lock:
            self.db.execute("INSERT OR IGNORE INTO files(id) VALUES(?)", (fid,))
            self.db.execute("UPDATE files SET %s WHERE id=?" % ",".join(k + "=?" for k in kw), (*kw.values(), fid))

    def dump(self):
        with self.lock, tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.db")
            out = sqlite3.connect(path)
            self.db.backup(out)
            out.execute("PRAGMA journal_mode=DELETE")
            out.close()
            with open(path, "rb") as f:
                return f.read()

    def load(self, content):
        """Uebernimmt nur bekannte Tabellen und Spalten aus einer Sicherung."""
        with self.lock, tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.db")
            with open(path, "wb") as f:
                f.write(content)
            src = sqlite3.connect(path)
            try:
                rows = {t: src.execute("SELECT %s FROM %s" % (c, t)).fetchall() for t, c in TABLES.items()}
            except sqlite3.Error as e:
                raise ValueError("Die Sicherung ist nicht lesbar: %s" % e)
            finally:
                src.close()
            self.db.execute("BEGIN")
            for t, c in TABLES.items():
                self.db.execute("DELETE FROM " + t)
                self.db.executemany("INSERT INTO %s(%s) VALUES(%s)" % (t, c, ",".join("?" * len(c.split(",")))),
                                    rows[t])
            self.db.execute("COMMIT")

    def log(self, text, level="info"):
        self.q("INSERT INTO log VALUES(?,?,?)", time.time(), level, text)
        self.q("DELETE FROM log WHERE rowid <= (SELECT MAX(rowid) FROM log) - 2000")

    def add_cost(self, usd):
        m = time.strftime("%Y-%m")
        with self.lock:
            self.q("INSERT OR IGNORE INTO cost VALUES(?,0)", m)
            self.q("UPDATE cost SET usd=usd+? WHERE month=?", usd, m)

    def cost(self):
        r = self.q("SELECT usd FROM cost WHERE month=?", time.strftime("%Y-%m"))
        return r[0]["usd"] if r else 0.0

    def learn(self, fid, root, folder, source, facts):
        self.q("INSERT OR REPLACE INTO examples VALUES(?,?,?,?,?,?)", fid, root, folder, source,
               json.dumps(facts, ensure_ascii=False), time.time())

    def forget(self, fid):
        self.q("DELETE FROM examples WHERE file_id=?", fid)

    def examples(self, root):
        return [dict(folder=r["folder"], source=r["source"], facts=json.loads(r["facts"]), updated=r["updated"])
                for r in self.q("SELECT * FROM examples WHERE root=? ORDER BY updated DESC", root)]
