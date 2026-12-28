"""Sofortmeldungen des Linux-Kernels (inotify) fuer die Root-Ordner."""
import ctypes
import errno
import glob
import os
import select
import struct
import threading
import time
import unicodedata

MASK = 0x8 | 0x80 | 0x40 | 0x100 | 0x400  # CLOSE_WRITE, MOVED_TO, MOVED_FROM, CREATE, DELETE_SELF
ISDIR, OVERFLOW = 0x40000000, 0x4000


def _names(names):
    return {unicodedata.normalize("NFC", n) for n in names}


def locate(drive_path, user, base="", mine=()):
    """Uebersetzt einen Drive-Pfad in den Ort auf der Festplatte.

    "Meine Ablage" ist je nach NAS der Ordner Drive im Benutzerordner oder der Benutzerordner selbst. mine sind die
    Namen, die Drive dort zeigt: Es gilt der Ordner, der besser dazu passt.
    Gibt (Pfad, None) zurueck oder (None, erster Ordner ohne Leserecht).
    """
    parts = drive_path.strip("/").split("/")
    if parts[0] != "mydrive":
        return _walk_down(parts[1:], base)
    best = None
    for home in (["homes", user, "Drive"], ["homes", user]):
        path, _ = _walk_down(home, base)
        try:
            hits = len(_names(mine) & _names(os.listdir(path))) if path else 0
        except OSError:
            hits = 0
        if best is None or hits > best[0]:
            best = hits, home
    return _walk_down(best[1] + parts[1:], base)


def _walk_down(rest, base):
    hits = glob.glob(base + "/volume*/" + glob.escape(rest[0]))
    if not hits:
        return None, "/volume1/" + rest[0]
    path = hits[0]
    for n in range(len(rest)):
        if n:
            path = os.path.join(path, rest[n])
        if not os.path.isdir(path) or not os.access(path, os.R_OK | os.X_OK):
            return None, path
    return path, None


def unreadable(path):
    """Erster Unterordner ohne Leserecht, sonst None."""
    bad = []
    for base, sub, _ in os.walk(path, onerror=lambda e: bad.append(e.filename)):
        if bad:
            break
        sub[:] = [d for d in sub if not d.startswith(("@", "#", "."))]
    return bad[0] if bad else None


class Watcher(threading.Thread):
    """Ruft on_change(Ordner) bei jeder Aenderung auf, on_change(None), wenn Meldungen verloren gingen. ok ist False, wenn etwas nicht ueberwacht werden kann."""

    def __init__(self, folders, on_change, on_file=None):
        super().__init__(daemon=True)
        self.on_change, self.ok, self._stop_flag = on_change, True, False
        self.on_file = on_file or (lambda folder, name: None)  # Datei fertig geschrieben oder hineingeschoben
        self.why, self.began = "", time.time()
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.fd = self.libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        self.dirs = {}
        if self.fd < 0:
            self.ok = False
        for f in folders:
            if f:
                self._add(f)
            else:
                self.ok = False

    def _add(self, path, new=False):
        def failed(e):
            self.ok = False
            self.why = self.why or "Leserecht fehlt auf %s" % e.filename
        for base, sub, _ in os.walk(path, onerror=failed):
            sub[:] = [d for d in sub if not d.startswith(("@", "#", "."))]
            wd = self.libc.inotify_add_watch(self.fd, os.fsencode(base), MASK)
            if wd < 0:  # meist: Grenze max_user_watches erreicht
                self.ok = False
                self.why = self.why or ("zu viele Ordner, die Grenze des Systems ist erreicht"
                                        if ctypes.get_errno() == errno.ENOSPC else "Ordner nicht überwachbar: %s" % base)
                return
            self.dirs[wd] = base
            if new:  # vor der Ueberwachung koennen schon Dateien angekommen sein
                self.on_change(base)

    def run(self):
        while not self._stop_flag and self.fd >= 0:
            if not select.select([self.fd], [], [], 2)[0]:
                continue
            try:
                buf = os.read(self.fd, 65536)
            except OSError:
                continue
            pos = 0
            while pos < len(buf):
                wd, mask, _, ln = struct.unpack_from("iIII", buf, pos)
                name = buf[pos + 16:pos + 16 + ln].rstrip(b"\0")
                pos += 16 + ln
                if mask & OVERFLOW:
                    self.on_change(None)
                    continue
                if name.startswith((b"@", b"#", b".")):  # Vorschaubilder (@eaDir), Papierkorb, Zwischendateien
                    continue
                if mask & ISDIR and mask & (0x100 | 0x80) and wd in self.dirs:
                    self._add(os.path.join(self.dirs[wd], os.fsdecode(name)), new=True)
                if wd in self.dirs:
                    if mask & (0x8 | 0x80) and not mask & ISDIR:
                        self.on_file(self.dirs[wd], os.fsdecode(name))
                    self.on_change(self.dirs[wd])
        if self.fd >= 0:
            os.close(self.fd)

    def stop(self):
        self._stop_flag = True
