"""Verwaltet einen getrennten Bereich (Einstellungen, Datenbank, Arbeiter) pro DSM-Benutzer."""
import grp
import hashlib
import os
import pwd
import subprocess
import threading

from .engine import Engine
from .store import GLOBAL, Config, Store


def is_admin(user):
    """Mitglied der DSM-Gruppe administrators, auch bei Domaenenkonten."""
    try:
        out = subprocess.run(["id", "-Gn", "--", user], capture_output=True, timeout=10).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return False
    return "administrators" in out.split()


def group_id(name):
    """Nummer einer DSM-Gruppe. Gross- und Kleinschreibung ist DSM egal."""
    try:
        return grp.getgrnam(name).gr_gid
    except (KeyError, ValueError):
        return next((g.gr_gid for g in grp.getgrall() if g.gr_name.casefold() == name.casefold()), None)


def in_group(user, name):
    """Verglichen werden Nummern, weil Gruppennamen Leerzeichen enthalten duerfen. Im Zweifel nein."""
    gid = group_id(name) if name else None
    if gid is None:
        return False
    try:
        out = subprocess.run(["id", "-G", "--", user], capture_output=True, timeout=10).stdout.decode("ascii", "replace")
    except (OSError, subprocess.SubprocessError):
        return False
    return str(gid) in out.split()


def group_names():
    """Vorschlaege fuer die Oberflaeche: selbst angelegte Gruppen, keine des Systems."""
    return sorted((g.gr_name for g in grp.getgrall() if 65536 <= g.gr_gid < 2 ** 31), key=str.casefold)[:200]


def people():
    """Lokale DSM-Benutzer zum Anhaken. Paketbenutzer haben hoehere Nummern, 1025 ist der Gast."""
    try:
        admins = set(grp.getgrnam("administrators").gr_mem)
    except KeyError:
        admins = set()
    found = {p.pw_name for p in pwd.getpwall() if 1024 <= p.pw_uid < 65536 and p.pw_uid != 1025}
    return [dict(name=n, admin=n in admins) for n in sorted(found, key=str.casefold)[:500]]


class Hub:
    def __init__(self, var, start=True):
        self.var, self.start, self.lock, self.areas = var, start, threading.RLock(), {}
        os.makedirs(os.path.join(var, "users"), mode=0o700, exist_ok=True)
        self.migrate()
        self.glob = Config(os.path.join(var, "global.json"), GLOBAL)
        for d in sorted(os.listdir(os.path.join(var, "users"))):
            path = os.path.join(var, "users", d, "config.json")
            if os.path.exists(path):
                user = Config(path)["user"]
                if user:
                    self.area(user)

    def folder(self, user):
        return os.path.join(self.var, "users", hashlib.sha256(user.casefold().encode()).hexdigest()[:24])

    def migrate(self):
        """Uebernimmt die Daten der Version 0.1.0, die nur ein Konto kannte."""
        old = os.path.join(self.var, "config.json")
        if not os.path.exists(old):
            return
        cfg = Config(old)
        port = cfg.data.pop("dsm_port", None)
        if port:
            Config(os.path.join(self.var, "global.json"), GLOBAL).update(dsm_port=port)
        if cfg["user"]:
            dest = self.folder(cfg["user"])
            if not os.path.exists(os.path.join(dest, "config.json")):
                os.makedirs(dest, mode=0o700, exist_ok=True)
                for f in ("ki-ablage.db", "ki-ablage.db-wal", "ki-ablage.db-shm", "last_backup"):
                    if os.path.exists(os.path.join(self.var, f)):
                        os.replace(os.path.join(self.var, f), os.path.join(dest, f))
                Config(os.path.join(dest, "config.json")).update(**cfg.data)
        os.remove(old)
        for f in ("web.crt", "web.key"):
            if os.path.exists(os.path.join(self.var, f)):
                os.remove(os.path.join(self.var, f))

    def allowed(self, user):
        return (self.glob["everyone"] or user.casefold() in [u.casefold() for u in self.glob["users"]]
                or is_admin(user) or in_group(user, self.glob["group"]))

    def area(self, user):
        with self.lock:
            key = self.folder(user)
            if key not in self.areas:
                os.makedirs(key, mode=0o700, exist_ok=True)
                cfg = Config(os.path.join(key, "config.json"))
                if not cfg["user"]:
                    cfg.update(user=user)
                e = Engine(cfg, Store(os.path.join(key, "ki-ablage.db")), key, lambda: self.glob["dsm_port"],
                           lambda: self.allowed(user))
                self.areas[key] = e
                if self.start:
                    threading.Thread(target=e.run, daemon=True).start()
            return self.areas[key]

    def claimed(self, me, path):
        """Teamordner darf nur ein Benutzer verwalten, sonst wird doppelt sortiert und bezahlt."""
        if not path.startswith("/team-folders/"):
            return False
        a = path.casefold() + "/"
        for e in list(self.areas.values()):
            if e is not me:
                for r in e.cfg["roots"]:
                    b = r["path"].casefold() + "/"
                    if a.startswith(b) or b.startswith(a):
                        return True
        return False

    def set_access(self, everyone, users, group=""):
        with self.lock:
            self.glob.update(everyone=everyone, users=users, group=group)
            for e in self.areas.values():
                if not self.allowed(e.cfg["user"]):  # Zugangsdaten nicht laenger aufbewahren
                    e.cfg.update(password="", device_id="", active=False)
                    e.unread = []
                    e.index.clear()
                    e.spending.clear()
                e.rescan()
