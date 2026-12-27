"""Merkt sich die Dateilisten der Ordner, damit nach einer Meldung nur geaenderte Ordner neu gelesen werden."""
import threading
import time
import unicodedata

from .drive import is_dir, item_id, item_mtime

SETTLE = 3600  # Drive kennt neue Dateien oft erst nach der Meldung: so lange gilt ein geaenderter Ordner als unklar


def _key(path):
    return unicodedata.normalize("NFC", path).casefold()


class Tree:
    def __init__(self):
        self.lock = threading.Lock()
        self.seen = {}  # Ordner -> (Zeitpunkt der Abfrage, Eintraege)
        self.changed = {}  # Ordner -> Zeitpunkt der letzten Aenderung
        self.complete_at = 0.0  # letzte vollstaendige Pruefung
        self.lost_at = 0.0  # Meldungen gingen verloren

    def touch(self, path):
        with self.lock:
            self.changed[_key(path)] = time.time()

    def touch_file(self, fid):
        """Die App aendert selbst eine Datei, von der nur die ID bekannt ist."""
        with self.lock:
            now = time.time()
            for path, (_, items) in self.seen.items():
                if any(i["id"] == fid for i in items):
                    self.changed[path] = now

    def lost(self):
        self.lost_at = time.time()

    def reset(self):
        with self.lock:
            self.seen.clear()
            self.complete_at = time.time()

    def list(self, drive, path, trust):
        """Eintraege eines Ordners. trust: Aenderungen wuerden gemeldet, Bekanntes darf also gelten."""
        k = _key(path)
        with self.lock:
            hit = self.seen.get(k)
            if trust and hit and hit[0] > max(self.changed.get(k, 0), self.lost_at) + SETTLE * bool(
                    k in self.changed or self.lost_at):
                return hit[1]
        at = time.time()
        items = []
        for i in drive.list(path):
            folder = is_dir(i)
            items.append(dict(name=i.get("name") or "", dir=folder, id=str(i.get("file_id") or i.get("id") or "") if folder else item_id(i),
                              mtime=item_mtime(i)))
        with self.lock:
            self.seen[k] = at, items
        return items
