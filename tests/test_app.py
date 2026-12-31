import datetime, functools, io, json, os, re, shutil, sys, tempfile, time, unittest
sys.path.insert(0, os.path.dirname(__file__))
import fake
from ki_ablage import engine, haiku, doctext, hub, spending, watch, web
from ki_ablage.drive import DriveError
from ki_ablage.engine import Engine, tax_labels
from ki_ablage.store import Config, Store
from ki_ablage.haiku import HaikuPause
from pathlib import Path
from pypdf import PdfReader, PdfWriter

R = "/mydrive/KI-Test"


def doc(**k): return json.dumps(k).encode()


def scan(n=1):
    w = PdfWriter()
    for _ in range(n): w.add_blank_page(595, 842)
    b = io.BytesIO(); w.write(b); return b.getvalue()


class T(unittest.TestCase):
    def setUp(self):
        self.w = fake.World(); self.port = fake.start(self.w); self.dir = tempfile.mkdtemp()
        haiku.BASE = "http://127.0.0.1:%d" % self.port
        engine.PHOTO_WAIT = 0; self.w.add(R); self.new()
        self.cfg.update(api_key="sk-gut", user="u", password="geheim", active=True,
                        roots=[dict(path=R, new_folders=True, layout="frei")])

    def new(self):
        self.cfg = Config(self.dir + "/config.json"); self.st = Store(self.dir + "/x.db"); self.e = Engine(self.cfg, self.st, self.dir, lambda: self.port)

    def tearDown(self): shutil.rmtree(self.dir)

    def paths(self): return {k[len(R) + 1:]: v for k, v in self.w.tree().items() if k.startswith(R + "/")}

    def test_sort_tax_and_same_sweep_folder(self):
        self.w.add(R + "/a.txt", doc(sender="PVS", provider="Dr. Müller", sender_is_intermediary=True, subject="Zahnbehandlung", tax_category="Gesundheit", tags=["Arzt"]))
        self.w.add(R + "/b.txt", doc(sender="PVS", provider="Dr. Haut", sender_is_intermediary=True, subject="Hautarzt", date="2026-01-03", tax_category="Gesundheit"))
        self.w.add(R + "/c.txt", doc(provider="Dr. Zahn2", subject="Zahnreinigung"))
        self.e.sweep(); p = self.paths()
        self.assertEqual(p["Gesundheit/Zahnarzt/Dr. Müller Rechnung 2026-05-04.txt"], ["Arzt", "Gesundheit", "Steuer 2026"])
        self.assertIn("Steuerjahr prüfen", p["Gesundheit/Hautarzt/Dr. Haut Rechnung 2026-01-03.txt"])
        self.assertIn("Gesundheit/Zahnarzt/Dr. Zahn2 Rechnung 2026-05-04.txt", p)
        self.assertEqual(sum(v["name"] == "Gesundheit" for v in self.w.items.values()), 1)
        n = len(self.w.haiku); self.e.sweep(); self.assertEqual(n, len(self.w.haiku)); self.assertEqual(p, self.paths())

    def test_inbox_correction_learning(self):
        i = self.w.add(R + "/x.txt", doc(sender="PVS", provider="unklar GmbH", sender_is_intermediary=True, subject="Labor"))
        self.w.add(R + "/archiv.zip", b"x"); self.e.sweep()
        self.assertEqual(self.paths(), {"_Inbox/x.txt": ["Prüfen"], "_Inbox/archiv.zip": ["Prüfen"]})
        self.w.add(R + "/Labor"); self.w.items[i]["parent"] = self.w.find(R + "/Labor"); self.e.sweep()
        self.assertEqual(self.paths()["Labor/x.txt"], [])
        self.w.add(R + "/y.txt", doc(sender="PVS", provider="unklar GmbH", sender_is_intermediary=True, subject="Labor"))
        n = len(self.w.haiku); self.e.sweep()
        self.assertEqual(len(self.w.haiku), n + 1)  # nur Auslesen, Ordner kam aus der Regel
        self.assertIn("Labor/unklar GmbH Rechnung 2026-05-04.txt", self.paths())
        self.w.add(R + "/z.txt", doc(sender="PVS", provider="Dr. Haut", sender_is_intermediary=True, subject="Hautarzt")); self.e.sweep()
        self.assertIn("Gesundheit/Hautarzt/Dr. Haut Rechnung 2026-05-04.txt", self.paths())

    def read(self):
        """Suche: alles Vorgemerkte einlesen."""
        n = 0
        while self.e.unread: self.e.read_one(); n += 1
        return n

    def hits(self, q): return [h["name"] for h in self.e.find(q)]

    def test_search(self):
        T = lambda s: s.encode()
        old = self.w.add(R + "/Haus/Waermebau 2025.txt", T("Austausch der Gastherme gegen eine Wärmepumpe, Montage und Inbetriebnahme"))
        self.w.add(R + "/Auto/Nordstern Kfz.txt", T("Beitrag für den Pkw, Vollkasko, Schadenfreiheitsklasse SF 12"))
        self.w.add(R + "/Privat/Tagebuch.txt", T("Geheimes über die Wärmepumpe")); self.w.add(R + "/Haus/Bild.jpg", b"x")
        self.w.add(R + "/Haus/Zugang.txt", T("Wärmepumpe Portal\nPasswort: Xk9!mmQ2-tollz"))
        self.w.add(R + "/neu.txt", doc(provider="Dr. Zahn", subject="Zahnbehandlung"))
        self.e.sweep(); n = len(self.w.haiku); self.e.sweep(); self.assertIn("Dr. Zahn", self.e.unread[0]["name"]); self.assertEqual(self.read(), 4)  # Einsortiertes vor altem Bestand
        self.assertEqual(self.hits("Wärmepumpe"), ["Waermebau 2025.txt"]); self.assertEqual(self.hits("Autoversicherung")[0], "Nordstern Kfz.txt")
        self.assertIn("Dr. Zahn", self.hits("Zahnarzt")[0]); self.assertEqual(self.e.find("  "), []); self.assertEqual(self.hits("Rezept für Apfelkuchen"), [])
        self.assertIn("Gastherme", self.e.find("Gastherme")[0]["text"]); self.assertEqual(len(self.w.haiku), n)  # nichts davon ging an Haiku
        raw = b"".join(p.read_bytes() for p in Path(self.dir).glob("suche.db*"))
        self.assertNotIn(b"mmQ2", raw); self.assertNotIn("Geheimes".encode(), raw)
        self.e.sweep(); self.assertEqual(self.read(), 0)  # nichts doppelt
        # Umbenennen, neuer Inhalt, Verschieben
        self.w.items[old].update(name="Heizung.txt", data=T("Jetzt steht hier etwas über Dachziegel"), mtime=int(time.time()) - 500); self.e.rescan(); self.e.sweep(); self.e.sweep(); self.read()
        self.assertEqual(self.hits("Dachziegel")[0], "Heizung.txt"); self.assertNotIn("Gastherme", str(self.e.index.q("SELECT text FROM parts")))
        # Nachtraeglich ausgenommen: sofort unsichtbar, nach der naechsten Pruefung vergessen
        self.cfg.update(exclude=["Privat", "Haus"]); self.assertNotIn("Heizung.txt", self.hits("Dachziegel")); self.e.sweep(); self.assertNotIn("Dachziegel", str(self.e.index.q("SELECT text FROM parts")))
        self.cfg.update(roots=[]); self.assertEqual(self.hits("Vollkasko"), []); self.e.forget_roots(); self.assertEqual(self.e.index.count(), 0)

    def test_answer(self):
        self.w.add(R + "/A/Angebot Haustür.txt", ("Angebot Haustür\n" + "Position Beschlag und Montage\n" * 400 + "Gesamtbetrag 4.711,00 Euro").encode())
        self.w.add(R + "/Privat/Haustür.txt", "Haustür Geheimcode im Blumentopf".encode()); self.w.add(R + "/A/Zugang.txt", b"Haust\xc3\xbcr Portal\nPasswort: Xk9!mmQ2-tollz")
        self.e.sweep(); self.read(); n = len(self.w.haiku)
        r = self.e.answer("Was hat die Haustür gekostet?"); self.assertEqual((r["answer"]["text"], [s["name"] for s in r["answer"]["sources"]]), ("Laut Dokument 1.", ["Angebot Haustür.txt"]))
        sent = json.dumps(self.w.haiku[-1], ensure_ascii=False); self.assertEqual(len(self.w.haiku), n + 2); self.assertGreater(self.st.cost(), 0)
        for t in ("4.711,00", "[…]", "Was hat die Haustür gekostet?"): self.assertIn(t, sent)
        for t in ("Blumentopf", "mmQ2", "Privat", "Zugang.txt"): self.assertNotIn(t, json.dumps(self.w.haiku[n:], ensure_ascii=False))
        self.assertLess(len(sent), 12000)
        self.w.pick = "gibtsnicht"; self.assertIsNone(self.e.answer("Rezept für Apfelkuchen")["answer"]); self.assertEqual(len(self.w.haiku), n + 3)  # nur die Auswahl
        self.cfg.update(budget=0.0)
        with self.assertRaises(HaikuPause): self.e.answer("Haustür")
        self.cfg.update(budget=5.0, api_key="")
        with self.assertRaises(HaikuPause): self.e.answer("Haustür")
        self.assertEqual(len(self.w.haiku), n + 3)

    def test_answer_sum(self):
        for y, name in ((2023, "Dr. Alt"), (2024, "Dr. Zahn"), (2024, "Labor Muster")): self.w.add(R + "/%d/Ärzte/%s.txt" % (y, name), ("Behandlung nach GOZ, Betrag 10,10 Euro, " + name).encode())
        self.w.add(R + "/2024/Haus/Dach.txt", b"Dachziegel"); self.w.add(R + "/2024/Alt.pdf", scan()); self.e.sweep(); self.read()
        self.assertEqual({h["name"] for h in self.e.find("Ärzte 2024")[:2]}, {"Dr. Zahn.txt", "Labor Muster.txt"})  # Ordner zaehlt mit
        self.w.pick = r"2024/Ärzte|Alt\.pdf"; self.w.answer = dict(sources=[1, 2], amounts=[dict(document=1, label="Zahn", date="2024-01-12", euro=0.1), dict(document=2, label="Labor", date="", euro=0.2), dict(document=77, label="x", date="", euro=9)])
        a = self.e.answer("wie hoch waren meine Gesungheitskosten 2024"); self.assertEqual((a["answer"]["total"], len(a["answer"]["amounts"]), a["answer"]["read"], len(a["hits"])), (0.3, 2, 3, 3))
        self.assertFalse([c for c in self.w.haiku[-1]["messages"][0]["content"] if c["type"] == "document"])  # Scan aus dem Bestand kennt Haiku nicht
        i = self.w.find(R + "/2024/Alt.pdf"); self.st.put(i, data=dict(facts=dict(provider="X"))); self.e.answer("Kosten 2024")
        self.assertEqual(len([c for c in self.w.haiku[-1]["messages"][0]["content"] if c["type"] == "document"]), 1)

    def test_search_garbage(self):
        L = doctext.legible
        for t in ("/x23/x253/x22/x23/x26/x104/x10/x7\u220b/x16", "0x360x3440x330x340x34\u03940x21A0x210x34", "/uni0041/uni0042/uni0043/g12", "%&/ $$ 81 92 xkcd zrtg bvcx"): self.assertFalse(L(t), t)
        for t in ("", "Rechnung Nr. 4711 vom 03.04.2025 Betrag 1.234,50 EUR", "03.04. Lastschrift 12,50 1.234,50\n04.04. Gutschrift 99,00 1.333,50\n05.04. Überweisung 1,00", "Invoice total due"): self.assertTrue(L(t), t)
        w = PdfWriter(); w.add_blank_page(595, 842); b = io.BytesIO(); w.write(b)
        self.w.add(R + "/A/salat.pdf", doctext.add_text_layer(b.getvalue(), {0: "/x23/x253/x22/x23/x26/x104/x10" * 20})); self.e.sweep(); self.read()
        self.assertNotIn("x253", str(self.e.index.q("SELECT text FROM parts"))); self.assertEqual(self.hits("salat"), ["salat.pdf"])

    def test_search_failures(self):
        from ki_ablage import search
        self.w.add(R + "/A/eins.txt", b"Dachziegel"); self.w.add(R + "/A/kaputt.pdf", b"kein PDF"); self.e.sweep(); self.assertEqual(len(self.e.unread), 2)
        self.cfg.update(active=False); self.assertEqual(self.e.read_one(), 0); self.cfg.update(active=True)
        keep, search.vector = search.vector, lambda *a: 1 / 0
        try: self.assertEqual(self.e.read_one(), 0)
        finally: search.vector = keep
        self.assertIn("nicht", self.e.deaf_search); self.assertEqual(self.e.unread, [])
        self.e.sweep(); self.assertEqual(self.read(), 2); self.assertEqual(self.e.deaf_search, ""); self.assertEqual(self.hits("kaputt")[0], "kaputt.pdf")
        self.e.index.db.close()
        for p in Path(self.dir).glob("suche.db*"): p.unlink()
        Path(self.dir, "suche.db").write_bytes(b"Muell" * 500); self.new(); self.assertEqual(self.e.index.count(), 0)
        self.cfg.update(search=False); self.e.sweep(); self.assertEqual(self.e.unread, [])

    def test_subfolder_untouched_baseline_exclude(self):
        self.w.add(R + "/Alt/alt.txt", doc(provider="Alt")); self.w.add(R + "/Privat/p.txt", doc(provider="P")); self.e.sweep()
        self.assertEqual(len(self.w.haiku), 0)
        self.w.add(R + "/Alt/neu.txt", doc(provider="Neu", tags=["Auto"])); self.w.add(R + "/Alt/film.mp4", b"x"); self.e.sweep()
        self.assertEqual(self.paths(), {"Alt/alt.txt": [], "Privat/p.txt": [], "Alt/neu.txt": [], "Alt/film.mp4": []})
        self.assertEqual(len(self.w.haiku), 0); self.read(); self.assertEqual(self.e.index.count(), 2)  # die Suche kennt sie trotzdem, ausser Privat

    def test_subfolder_switched_off_while_waiting(self):
        """Lokal geprueft, aber noch nicht bezahlt: Nach dem Ausschalten geht auch das nicht mehr an Haiku."""
        on = lambda v: self.cfg.update(roots=[dict(path=R, new_folders=True, recursive=v)])
        on(True); self.e.sweep(); self.cfg.update(budget=0.0); i = self.w.add(R + "/Haus/x.jpg", self.picture("beleg"))
        with self.assertRaises(HaikuPause): self.e.sweep()
        self.assertTrue(self.st.get(i)["data"].get("group")); on(False); self.cfg.update(budget=5.0); self.e.sweep(); self.assertEqual((self.st.get(i)["status"], len(self.w.haiku)), ("Bestand", 0))
        self.st.put(i, status="Foto", note="Die Fotoerkennung ist ausgeschaltet", data={"from": {"parent": R + "/Haus", "name": "x.jpg"}}); self.e.recheck_photos(); self.e.sweep(); self.assertEqual((self.st.get(i)["status"], len(self.w.haiku)), ("Bestand", 0))
        # Neu einsortieren ist ausdruecklich gewuenscht, auch wenn nach neuen Regeln neu ausgelesen wird
        t = self.w.add(R + "/Haus/t.txt", doc(provider="Muster", subject="Strom")); self.st.put(t, root=R, parent=R + "/Haus", name="t.txt", status="Rückgängig", data={"from": {"parent": R + "/Haus", "name": "t.txt"}, "facts": {"x": 1}, "rules": 0})
        self.e.redo(t); self.e.sweep(); self.assertEqual((self.st.get(t)["status"], len(self.w.haiku)), ("Gelabelt", 1)); self.assertIn("Haus/t.txt", self.paths())

    def test_subfolder_untouched_photos_and_leftovers(self):
        """Nachtraeglich in einen Unterordner Kopiertes bleibt unberuehrt, auch was fruehere Versionen dort schon angefasst haben."""
        self.cfg.update(roots=[dict(path=R, new_folders=True)]); self.e.sweep(); a = self.w.add(R + "/Haus/x.jpg", self.picture("beleg")); b = self.w.add(R + "/Haus/y.jpg", self.picture("foto")); c = self.w.add(R + "/Haus/c.txt", doc(provider="Muster", subject="Strom")); g = self.w.add(R + "/Haus/g.txt", doc(provider="Muster", subject="Gas"))
        self.st.put(b, root=R, parent=R + "/Haus", name="y.jpg", status="Foto", note="Laut Haiku kein Dokument, bleibt liegen", data={"from": {"parent": R + "/Haus", "name": "y.jpg"}})
        self.st.put(c, root=R, parent=R + "/Haus", name="c.txt", status="Offen", data={}); self.st.put(g, root=R, parent=R + "/Haus", name="g.txt", status="Gelabelt", data=dict(copy=None))
        self.e.sweep(); self.e.sweep(); self.assertEqual(self.paths(), {"Haus/x.jpg": [], "Haus/y.jpg": [], "Haus/c.txt": [], "Haus/g.txt": []}); self.assertEqual(len(self.w.haiku), 0)
        self.assertEqual([self.st.get(i)["status"] for i in (a, b, c, g)], ["Bestand"] * 3 + ["Gelabelt"])
        self.w.items[b]["parent"] = self.w.add(R + "/Garten"); self.e.sweep(); self.w.items[b]["parent"] = self.w.find(R + "/Haus"); self.e.sweep()  # auch nach dem Verschieben
        on = lambda v: self.cfg.update(roots=[dict(path=R, new_folders=True, recursive=v)]); on(True); self.e.adopt(R); self.assertEqual((self.st.get(b)["status"], self.st.get(b)["note"][:10]), ("Foto", "Laut Haiku")); self.e.sweep()
        self.assertEqual(self.st.get(b)["status"], "Foto"); self.assertIn("Haus/y.jpg", self.paths())  # schon bezahltes Urteil gilt weiter
        on(False); self.e.sweep(); self.assertEqual(self.st.get(b)["status"], "Bestand")
        self.w.add(R + "/Haus/neu.txt", doc(provider="Neu")); self.w.add(R + "/_Inbox/selbst.txt", doc(provider="Selbst")); self.e.rescan(tell=True); self.e.sweep()
        text = [r["text"] for r in self.st.q("SELECT text FROM log ORDER BY rowid DESC LIMIT 9") if r["text"].startswith("Geprüft")][0]; self.assertIn("1 neu,", text); self.assertIn("in Unterordnern (bleiben unberührt)", text); self.assertNotIn("ältere", text)
        self.w.items[c]["parent"] = self.w.find(R); self.e.sweep(); self.e.sweep(); self.assertTrue([x for x in self.paths() if x.startswith("2026/")])  # nach oben gelegt: normal einsortieren
        self.w.items[a]["parent"] = self.w.find(R); self.e.sweep(); self.e.sweep(); self.assertNotIn("x.jpg", self.paths()); self.assertNotIn("Haus/x.jpg", self.paths())

    def test_scan_text_layer_backup_undo(self):
        for flip in (False, True):
            self.w.new_id_on_version = flip
            src = scan(8); self.w.add(R + "/s%d.pdf" % flip, src); self.e.sweep()
            t = self.w.tree(); hit = [k for k in t if "/Haus/Strom/" in k][-1]
            data = self.w.items[self.w.find(hit)]["data"]
            self.assertIn("Größe Straße (Zählerstand)", PdfReader(io.BytesIO(data)).pages[7].extract_text())
            self.assertIn("Steuer 2026", t[hit]); self.assertIn("Steuerjahr prüfen", t[hit])
            back = [k for k in t if "/_Backup/2" in k and "s%d" % flip in k]
            self.assertEqual(self.w.items[self.w.find(back[0])]["data"], src)
            n = len(self.w.haiku); self.e.sweep(); self.assertEqual(n, len(self.w.haiku))
        self.e.undo(self.w.find(hit)); self.assertEqual(self.w.tree()[R + "/s1.pdf"], [])
        self.e.sweep(); self.assertIn(R + "/s1.pdf", self.w.tree()); self.assertEqual(n, len(self.w.haiku))

    def test_failures_resume_without_paying_twice(self):
        self.w.add(R + "/a.txt", doc(provider="Dr", subject="Zahn"))
        self.w.credit = False
        with self.assertRaises(HaikuPause): self.e.sweep()
        self.assertEqual(self.paths(), {"a.txt": []})
        self.w.credit = True; self.w.fail = {"move": 1}; self.assertTrue(self.e.sweep())
        n = len(self.w.haiku); self.st.q("UPDATE files SET retry=0"); self.new(); self.e.sweep()
        self.assertEqual(n, len(self.w.haiku)); self.assertIn("Gesundheit/Zahnarzt/Dr Rechnung 2026-05-04.txt", self.paths())

    def test_budget_and_fresh_file_waits(self):
        self.w.add(R + "/neu.txt", doc(provider="x"), age=5); self.assertGreater(self.e.sweep(), time.time()); self.assertFalse(self.w.haiku)
        self.w.add(R + "/a.txt", doc(provider="x")); self.st.add_cost(99)
        with self.assertRaises(HaikuPause): self.e.sweep()
        self.assertFalse(self.w.haiku)

    def test_session_expiry_and_wrong_password(self):
        self.e.sweep(); self.w.sids.clear(); self.e.sweep()
        self.cfg.update(password="falsch")
        with self.assertRaises(DriveError) as c: self.e.sweep()
        self.assertEqual(c.exception.code, 400)

    def test_year_folder_and_existing_only(self):
        self.cfg.update(roots=[dict(path=R, new_folders=False)])
        self.w.add(R + "/Haus/Strom/2025/alt.txt", doc()); self.w.add(R + "/a.txt", doc(provider="SW", subject="Strom"))
        self.w.add(R + "/b.txt", doc(provider="Dr", subject="Zahn")); self.e.sweep()
        self.assertIn("Haus/Strom/2026/SW Rechnung 2026-05-04.txt", self.paths()); self.assertIn("_Inbox/b.txt", self.paths())

    def test_db_backup_restore_selftest(self):
        self.w.add(R + "/a.txt", doc(provider="Dr", subject="Zahn")); self.e.sweep(); self.e.backup_db()
        n = self.st.q("SELECT COUNT(*) c FROM examples")[0]["c"]; self.st.q("DELETE FROM examples"); self.e.restore_db()
        self.assertEqual(n, self.st.q("SELECT COUNT(*) c FROM examples")[0]["c"])
        steps = self.e.selftest(R); self.assertTrue(all(s["ok"] or s.get("optional") for s in steps), steps); self.assertEqual(len(steps), 14)

    def test_reminder_of_a_group_practice(self):
        """Mahnung einer Verrechnungsstelle: Ablage wie die Arztrechnung, auch wenn Haiku zoegert."""
        m = lambda **k: doc(sender="Verrechnungsstelle Muster", sender_is_intermediary=True, provider="Gemeinschaftspraxis Musterstadt",
                            doctor="Gemeinschaftspraxis Musterstadt", subject="unklar Behandlung", doc_type="Mahnung", title="Mahnung", **k)
        self.cfg.update(roots=[dict(path=R, new_folders=False, layout="jahr")]); i = self.w.add(R + "/a.txt", m()); self.e.sweep()
        self.assertIn("_Inbox/a.txt", self.paths())
        self.cfg.update(roots=[dict(path=R, new_folders=True)]); self.e.redo(i); self.e.sweep(); t = "2026/Rechnungen/Ärzte/Gemeinschaftspraxis Musterstadt/"
        self.assertIn(t + "Gemeinschaftspraxis Musterstadt Mahnung 2026-05-04.txt", self.paths()); self.assertEqual(self.st.get(i)["note"], "Ordner der Arztpraxis")
        self.cfg.update(roots=[dict(path=R, new_folders=False, layout="jahr")]); self.w.add(R + "/b.txt", m(date="2026-06-01")); self.e.sweep()
        self.assertIn(t + "Gemeinschaftspraxis Musterstadt Mahnung 2026-06-01.txt", self.paths())  # Ordner gibt es schon
        self.cfg.update(roots=[dict(path=R, new_folders=True)]); self.w.add(R + "/d.txt", doc(provider="Praxis Zwei", doctor="Praxis Zwei", subject="zweifelhaft", title="Brief")); self.e.sweep()
        self.assertIn("_Inbox/d.txt", self.paths())  # Haiku schwankt zwischen zwei Praxen: Mensch fragen
        self.w.add(R + "/c.txt", doc(provider="Firma Muster", subject="unklar", title="Brief")); self.e.sweep(); self.assertIn("_Inbox/c.txt", self.paths())

    def test_reminder_without_service_uses_the_trade(self):
        """Haiku selbst laesst sich hier nicht pruefen, aber die Anweisung muss in beiden Anfragen ankommen."""
        self.w.add(R + "/a.txt", doc(provider="Wassertechnik Muster", subject="Strom", doc_type="Mahnung")); self.e.sweep()
        a, b = [json.dumps(x, ensure_ascii=False) for x in self.w.haiku[-2:]]
        self.assertIn("Branche des Anbieters", a); self.assertIn("Name und Branche des Anbieters", b); self.assertIn("waehle 'mittel'", b)

    def test_health_copies(self):
        root = lambda h: self.cfg.update(roots=[dict(path=R, new_folders=True, layout="thema", health=h)]); H = "2026/Krankenkasse/"
        add = lambda n, **k: self.w.add(R + "/%s.txt" % n, doc(**dict(dict(provider="Praxis Muster", doctor="Praxis Muster", subject="unklar", title=n, date="2026-03-04"), **k)))
        root(False); a = add("Alt"); self.e.sweep(); self.assertFalse([x for x in self.paths() if "Krankenkasse" in x])
        root(True); n = len(self.w.haiku); self.e.sweep(); self.assertEqual(len(self.w.haiku), n); self.assertIn(H + "Praxis Muster Alt 2026-03-04.txt", self.paths())  # Bestehendes kommt ohne Haiku nach
        add("Rezept", doc_type="Rezept", health_claim=True); add("Mahnung", doc_type="Mahnung", health_claim=True); add("Befund", doc_type="Befund", health_claim=False)
        add("Handwerk", provider="Handwerk", doctor="", subject="Strom", tax_category="Handwerker", health_claim=False); add("Januar", date="2027-01-05", health_claim=True); self.e.sweep(); p = self.paths()
        self.assertEqual({x for x in p if "/Krankenkasse/" in x}, {H + "Praxis Muster Alt 2026-03-04.txt", H + "Praxis Muster Rezept 2026-03-04.txt", "2027/Krankenkasse/Praxis Muster Januar 2027-01-05.txt"})
        self.assertIn("2026/Ärzte/Praxis Muster/Rezepte/Praxis Muster Rezept 2026-03-04.txt", p); self.assertIn("2026/Steuer/Handwerk Handwerk 2026-03-04.txt", p)
        c = self.st.get(a)["data"]["copy"]["id"]; self.w.items[c]["parent"] = self.w.add(R + "/" + H + "Eingereicht"); n = len(self.w.haiku); self.e.sweep(); self.e.sweep()  # eingereicht: bleibt, keine neue Kopie
        self.assertIn(H + "Eingereicht/Praxis Muster Alt 2026-03-04.txt", self.paths()); self.assertNotIn(H + "Praxis Muster Alt 2026-03-04.txt", self.paths()); self.assertEqual(len(self.w.haiku), n)
        g = [f["id"] for f in self.st.q("SELECT id,name FROM files WHERE status='Einsortiert'") if "Januar" in f["name"]][0]; del self.w.items[self.st.get(g)["data"]["copy"]["id"]]  # geloescht: kommt nicht wieder
        self.e.sweep(); self.e.rescan(); self.e.sweep(); self.assertFalse([x for x in self.paths() if x.startswith("2027/Krankenkasse/") and "." in x])
        self.assertNotIn("Krankenkasse", json.dumps([e["folder"] for e in self.st.examples(R)])); self.assertEqual(engine.arrange(dict(layout="thema"), 2026, "Briefe", "Krankenkasse"), "2026/Krankenversicherung/Briefe")
        b = [f["id"] for f in self.st.q("SELECT id,name FROM files WHERE status='Einsortiert'") if "Rezept" in f["name"]][0]; self.e.undo(b); self.assertIn("_Backup/Alte Kopien Krankenkasse/Praxis Muster Rezept 2026-03-04.txt", self.paths())

    def test_same_provider_decides_when_in_doubt(self):
        self.cfg.update(roots=[dict(path=R, new_folders=True, layout="thema")]); add = lambda n, s="unklar", **k: self.w.add(R + "/%s.txt" % n, doc(provider="Muster Leben AG", subject=s, doc_type="Brief", title=n, date="2027-02-03", **k))
        self.w.add(R + "/2026/Versicherung/Briefe/Muster Leben AG Stand 2026-05-04.txt", b"{}"); self.w.add(R + "/2026/Steuer/Muster Leben AG Beitrag.txt", b"{}"); self.w.add(R + "/2026/Haus/Briefe"); self.e.sweep()
        i = add("a"); self.e.sweep(); self.assertIn("2027/Versicherung/Briefe/Muster Leben AG a 2027-02-03.txt", self.paths()); self.assertIn("dieses Anbieters", self.st.get(i)["note"])
        self.w.add(R + "/2026/Haus/Briefe/Muster Leben AG x.txt", b"{}"); add("b"); self.e.sweep(); self.assertIn("_Inbox/b.txt", self.paths())  # zwei Themen: fragen

    def test_recovery_codes_stay_local(self):
        from ki_ablage import guard; t = guard.in_text
        code = lambda n, k: "\n".join(("%x" % (7 ** (40 + i)))[3:3 + k] for i in range(n))  # erfundene Codes
        self.assertIn("Wiederherstellungscodes", t(code(10, 16))); self.assertIn("Wiederherstellungscodes", t("Ihre Wiederherstellungscodes\nab12c-de34f gh56i-jk78l mn90o-pq12r"))
        self.assertIn("Wiederherstellungscodes", t("Backup codes\n1234 5678\n2345 6789\n3456 7890"))
        for x in ("Wiederherstellungscodes Muster.txt", "Muster eG Wiederherstellungscodes Zwei-Faktor.pdf", "recovery-codes.txt", "github_recovery_codes.txt", "Backup Codes.pdf"): self.assertTrue(guard.in_name(x), x)
        for x in ("Datensicherung Rechnung.pdf", "Backup NAS Angebot.pdf", "Ersatzteile.pdf", "Notfallkontakt.pdf"): self.assertIsNone(guard.in_name(x), x)
        for x in ("Rechnung 12345678 vom 2026-05-04\nKunde 87654321\nIBAN DE00 1234 5678 9012 3456 00", "Bitte notieren Sie den Wiederherstellungscode bei der Einrichtung.", "\n".join("2026-05-%02d" % n for n in range(1, 9)), "\n".join("100200%02d" % n for n in range(9))): self.assertIsNone(t(x), x)
        n = len(self.w.haiku); self.w.add(R + "/codes.txt", code(10, 16).encode()); self.w.add(R + "/Wiederherstellungscodes X.txt", b"x"); self.e.sweep(); self.assertEqual(len(self.w.haiku), n); self.assertEqual({x for x in self.paths() if "." in x}, {"_Inbox/codes.txt", "_Inbox/Wiederherstellungscodes X.txt"})

    def test_missing_folder_is_no_doubt(self):
        self.cfg.update(roots=[dict(path=R, new_folders=True, layout="thema")]); add = lambda n, s: self.w.add(R + "/%s.txt" % n, doc(provider="Muster " + n, subject=s, doc_type="Brief", title="Stand"))
        add("a", "zaghaft"); add("b", "zaghaft exotisch"); self.e.sweep(); p = self.paths()
        self.assertIn("2026/Versicherung/Briefe/Muster a Stand 2026-05-04.txt", p); self.assertIn("_Inbox/b.txt", p)
        self.assertEqual(len([l for l in self.st.q("SELECT * FROM log") if "Zur Wahl standen" in l["text"] and l["text"].endswith(": Versicherung")]), 1)
        self.cfg.update(roots=[dict(path=R, new_folders=False, layout="thema")]); add("c", "zaghaft"); self.e.sweep(); self.assertIn("2026/Versicherung/Briefe/Muster c Stand 2026-05-04.txt", self.paths())  # vorhanden, nur uebersehen
        self.w.items[self.w.find(R + "/2026/Versicherung")]["name"] = "Reise"; add("d", "zaghaft"); self.e.rescan(); self.e.sweep(); self.assertIn("_Inbox/d.txt", self.paths())

    def test_theme_before_type(self):
        from ki_ablage.engine import split_layout
        for p, want in (("2026/Rechnungen/Haus/Garten", ("Rechnungen", "Haus/Garten")), ("2026/Haus/Garten/Rechnungen", ("Rechnungen", "Haus/Garten")), ("2026/Haus", (None, "Haus")), ("2026/Rechnungen", ("Rechnungen", ""))):
            self.assertEqual(split_layout(p), want)
        root = lambda l: self.cfg.update(roots=[dict(path=R, new_folders=True, layout=l)])
        root("jahr"); a = self.w.add(R + "/a.txt", doc(provider="Muster", subject="Strom", tax_category="Handwerker"))
        self.w.add(R + "/p.txt", doc(provider="Praxis Muster", doctor="Praxis Muster", subject="unklar", doc_type="Mahnung", title="Mahnung"))
        h = self.w.add(R + "/h.txt", doc(provider="Hand", subject="Strom", title="Hand")); self.e.sweep()
        self.w.items[h]["parent"] = self.w.add(R + "/2026/Verträge/Auto"); self.e.sweep(); self.assertEqual(self.st.get(h)["status"], "Von dir abgelegt")
        s = self.w.add(R + "/2026/Bescheide/Steuer/Einkommen/s.txt", b"x"); self.st.put(s, root=R, parent=R + "/2026/Bescheide/Steuer/Einkommen", name="s.txt", status="Einsortiert", data={"copy": None})
        root("thema"); n = len(self.w.haiku); self.e.redo_all(); self.e.sweep(); self.e.sweep(); self.assertEqual(len(self.w.haiku), n)  # Umzug ohne Haiku
        self.assertEqual(set(self.paths()), {"2026/Haus/Strom/Rechnungen/Muster Rechnung 2026-05-04.txt", "2026/Steuer/Muster Rechnung 2026-05-04.txt",
            "2026/Ärzte/Praxis Muster/Rechnungen/Praxis Muster Mahnung 2026-05-04.txt", "2026/Auto/Verträge/Hand Hand 2026-05-04.txt", "2026/Finanzamt/Einkommen/Bescheide/s.txt"})
        self.assertEqual((self.st.get(a)["status"], self.st.get(h)["status"]), ("Einsortiert", "Von dir abgelegt"))
        self.w.add(R + "/b.txt", doc(provider="Hand", subject="Strom", title="Zwei", date="2027-01-09")); self.e.sweep()  # gelerntes Thema und Art gelten weiter
        self.assertIn("2027/Auto/Verträge/Hand Zwei 2027-01-09.txt", self.paths())
        self.w.items.pop(s); self.st.q("DELETE FROM files WHERE id=?", s); self.e.redo_all(); self.e.sweep(); self.assertGreater(len(self.w.haiku), n); self.assertIn("2026/Haus/Strom/Rechnungen/Muster Rechnung 2026-05-04.txt", self.paths())
        self.e.undo(a); self.assertIn("a.txt", self.paths())

    def test_year_layout(self):
        i = self.w.add(R + "/v.txt", doc(provider="Gartenbedarf Muster", subject="Futterhaus", title="Futterhaus Modell A")); self.e.sweep()
        old = "Haus/Garten/Gartenbedarf Muster Futterhaus Modell A 2026-05-04.txt"; self.assertIn(old, self.paths())
        self.cfg.update(roots=[dict(path=R, new_folders=True)])  # wie in 0.2 gespeichert, ohne layout
        self.w.add(R + "/m.txt", doc(provider="Praxis Dr. Müller", subject="Zahnarzt", doctor="Dr. Müller Zahnarzt", title="Zahnarzt", date="2025-02-01"))
        o = self.w.add(R + "/o.txt", doc(provider="Praxis Ohne", subject="Zahnarzt", date="")); n = len(self.w.haiku)
        self.e.redo_all(); self.e.sweep(); p = self.paths()
        self.assertEqual(len(self.w.haiku), n + 1 + 4)
        self.assertIn("2026/Rechnungen/" + old, p); self.assertIn("2025/Rechnungen/Ärzte/Dr. Müller Zahnarzt/Praxis Dr. Müller Zahnarzt 2025-02-01.txt", p)
        self.assertIn("%d/Rechnungen/Ärzte/Praxis Ohne/Praxis Ohne Rechnung.txt" % time.localtime().tm_year, p)
        self.assertIn("Dateidatum", self.st.get(o)["note"])
        self.w.add(R + "/m2.txt", doc(provider="Praxis Dr. Müller", subject="Zahnarzt", doctor="dr. müller zahnarzt", title="Krone", date="2026-02-01")); self.e.sweep()
        self.assertIn("2026/Rechnungen/Ärzte/Dr. Müller Zahnarzt/Praxis Dr. Müller Krone 2026-02-01.txt", self.paths())
        self.w.add(R + "/2026/Verträge/Haus/Deko"); self.w.items[i]["parent"] = self.w.find(R + "/2026/Verträge/Haus/Deko"); self.e.sweep()
        self.w.add(R + "/w.txt", doc(provider="Gartenbedarf Muster", subject="Futterhaus", title="Zwei", date="2027-01-09")); n = len(self.w.haiku); self.e.sweep()
        self.assertEqual(len(self.w.haiku), n + 1); self.assertIn("2027/Verträge/Haus/Deko/Gartenbedarf Muster Zwei 2027-01-09.txt", self.paths())

    def test_lost_extension(self):
        from pypdf import PdfWriter
        import io
        b = io.BytesIO(); w = PdfWriter(); w.add_blank_page(200, 200); w.write(b)
        self.cfg.update(text_layer=False, roots=[dict(path=R, new_folders=True)])
        self.w.break_move = "ziel"; self.w.add(R + "/r.txt", doc(provider="Werkstatt", subject="Futterhaus", title="A", date="2025-03-01")); self.e.sweep()
        self.assertIn("2025/Rechnungen/Haus/Garten/Werkstatt A 2025-03-01.txt", self.paths())
        self.w.break_move = "bleibt"; i = self.w.add(R + "/s.txt", doc(provider="Handwerk", subject="Futterhaus", title="B", date="2025-03-02"))
        old = self.e.drive()._wait; self.e.drive()._wait = lambda p, f, n=None, timeout=20: old(p, f, n, min(timeout, 0.1))
        self.e.sweep(); self.assertIn("Handwerk B 2025-03-02.txt", self.paths())
        self.w.break_move = None; self.st.put(i, retry=0); self.e.sweep()
        self.assertIn("2025/Rechnungen/Haus/Garten/Handwerk B 2025-03-02.txt", self.paths())
        j = self.w.add(R + "/2025 (9)", b.getvalue()); self.e.sweep()
        self.assertEqual(self.st.get(j)["data"].get("ext"), ".pdf"); self.assertTrue(self.st.get(j)["data"].get("facts") or self.st.get(j)["data"].get("problem"))

    def test_names_starting_with_digits(self):
        from ki_ablage.drive import as_text
        i = self.w.add(R + "/Rechnung_R_1001 - Muster.pdf.txt", doc(provider="Muster Handwerk", subject="Futterhaus", title="Wand", date="2025-09-30"))
        self.w.add(R + "/7 Tage.txt", doc(provider="1&1", subject="Futterhaus", title="DSL", date=""))
        self.e.sweep(); p = self.paths()
        self.assertTrue(any(x.endswith("/Muster Handwerk Wand 2025-09-30.txt") for x in p), p); self.assertTrue(any(x.endswith("/1&1 DSL.txt") for x in p), p)
        self.e.undo(i); self.assertIn("Rechnung_R_1001 - Muster.pdf.txt", self.paths())
        d = self.e.drive(); d.create_label("2026", "rot"); self.assertIn("2026", d.labels())
        self.assertEqual([as_text(x) for x in ("Ärzte", "2026", "true", '1"x')], ["Ärzte", '"2026"', '"true"', '"1\\"x"'])

    def test_failed_rename_restores_name(self):
        self.w.official = False  # als Zahl gelesene Namen gibt es nur bei den internen Aufrufen
        from ki_ablage import drive
        i = self.w.add(R + "/Alt.txt", doc()); d = self.e.drive(); real, wait = drive.as_text, d._wait
        d._wait = lambda p, f, n=None, timeout=20: wait(p, f, n, min(timeout, 0.1)); drive.as_text = lambda s: s
        try:
            with self.assertRaisesRegex(drive.DriveError, "machte daraus: 2025, alter Name wiederhergestellt"): d.rename(R, i, "2025-01-01 Neu.txt")
        finally: drive.as_text = real
        self.assertIn("Alt.txt", self.paths())

    def test_back_to_root_sorts_again(self):
        i = self.w.add(R + "/j.txt", doc(provider="Arbeitgeber", subject="unklar", title="Jahressteuer")); self.e.sweep()
        self.assertIn("_Inbox/j.txt", self.paths(), self.paths()); n = len(self.w.haiku)
        self.w.items[i]["parent"] = self.w.find(R); self.e.sweep()
        self.assertIn("_Inbox/j.txt", self.paths()); self.assertEqual(len(self.w.haiku), n + 1)  # nur Ordnerwahl
        self.e.sweep(); self.assertEqual(len(self.w.haiku), n + 1)  # keine Schleife
        self.w.items[i]["parent"] = self.w.find(R); self.st.put(i, parent=R, status="Von dir abgelegt")  # Altbestand aus 0.3.x
        self.st.put(i, data=dict(self.st.get(i)["data"], facts=dict(self.st.get(i)["data"]["facts"], subject="Futterhaus"))); self.e.sweep()
        p = self.paths(); k = "Haus/Garten/Arbeitgeber Jahressteuer 2026-05-04.txt"; self.assertIn(k, p); self.assertNotIn("Prüfen", p[k])
        self.e.undo(i); self.e.sweep(); self.assertIn("j.txt", self.paths())  # Rueckgaengig bleibt liegen

    def test_tax_copy(self):
        self.cfg.update(roots=[dict(path=R, new_folders=True)])
        T1 = dict(provider="Handwerk", subject="Futterhaus", tax_category="Handwerker")
        a = self.w.add(R + "/a.txt", doc(title="A", date="2025-09-01", **T1)); self.w.add(R + "/b.txt", doc(title="B", date="2025-03-01", **dict(T1, tax_year="2024")))
        self.w.add(R + "/c.txt", doc(title="C", provider="X", subject="Futterhaus", tax_category="keine")); self.e.sweep(); p = self.paths()
        o, k = "2025/Rechnungen/Haus/Garten/Handwerk A 2025-09-01.txt", "2025/Steuer/Handwerk A 2025-09-01.txt"
        self.assertIn(o, p); self.assertEqual(p[k], ["Handwerker", "Steuer 2025"]); self.assertIn("2024/Steuer/Handwerk B 2025-03-01.txt", p); self.assertEqual(len(p), 5)
        n = len(self.w.haiku); self.e.sweep(); self.assertEqual((len(self.w.haiku), self.paths()), (n, p))  # Kopien kosten nichts
        self.e.redo_all(); self.e.sweep(); self.assertEqual(set(self.paths()), set(p))
        self.assertNotIn("Steuer", [e["folder"] for e in self.st.examples(R)])
        # Vor dem Update einsortiert: Kopie kommt ohne Haiku nach. Danach Abbruch zwischen Hochladen und Vermerken.
        cid = self.st.get(a)["data"]["copy"]["id"]; del self.w.items[cid]; self.st.q("DELETE FROM files WHERE id=?", cid)
        self.st.put(a, data={x: y for x, y in self.st.get(a)["data"].items() if x != "copy"}); n = len(self.w.haiku); self.e.sweep()
        self.assertIn(k, self.paths()); c = self.st.get(a)["data"]["copy"]; self.st.q("DELETE FROM files WHERE id=?", c["id"])
        self.st.put(a, data=dict(self.st.get(a)["data"], copy=dict(parent=c["parent"], name=c["name"]))); self.e.sweep()
        self.assertEqual((len(self.w.haiku), set(self.paths())), (n, set(p))); self.assertEqual(self.st.get(c["id"])["status"], "Steuerkopie")
        self.e.undo(a); p = self.paths(); self.assertNotIn(k, p); self.assertIn("a.txt", p); self.assertIn("_Backup/Alte Steuerkopien/Handwerk A 2025-09-01.txt", p)
        self.e.redo(a); self.e.sweep(); c = self.st.get(a)["data"]["copy"]["id"]
        self.w.items[c]["parent"] = self.w.add(R + "/Mappe"); self.e.sweep(); self.e.redo(a); self.e.sweep()  # verschobene Kopie gehoert dem Nutzer
        self.assertIn("Mappe/Handwerk A 2025-09-01.txt", self.paths()); self.assertNotIn(k, self.paths()); self.assertEqual(len(self.st.q("SELECT 1 FROM log WHERE level='fehler'")), 0)

    def test_tax_copy_from_inbox_and_failure(self):
        self.cfg.update(roots=[dict(path=R, new_folders=True)])
        i = self.w.add(R + "/u.txt", doc(provider="Amt", subject="unklar", title="U", tax_category="Handwerker", date="2025-05-05")); self.e.sweep()
        self.assertEqual(set(self.paths()), {"_Inbox/u.txt"}); self.w.items[i]["parent"] = self.w.add(R + "/2025/Bescheide/Haus"); self.w.fail["upload"] = 1
        self.e.sweep(); self.assertEqual(self.st.get(i)["status"], "Von dir abgelegt"); self.assertEqual(len(self.paths()), 1)
        self.e.copy_retry.clear(); self.e.sweep(); self.assertEqual(set(self.paths()), {"2025/Bescheide/Haus/u.txt", "2025/Steuer/u.txt"})

    @staticmethod
    @functools.lru_cache(None)
    def picture(kind, fmt="JPEG"):
        from PIL import Image, ImageDraw, ImageFilter
        import io, random
        r = random.Random(3)
        if kind == "foto":  # Landschaft: Himmel, Huegel, Sonne
            im = Image.new("RGB", (900, 1200)); d = ImageDraw.Draw(im)
            for y in range(1200): d.line([0, y, 900, y], fill=(60 + y // 12, 120 + y // 14, 230 - y // 9) if y < 650 else (40 + y // 30, 110 - y // 40, 40))
            d.ellipse([600, 90, 760, 250], fill=(255, 220, 90))
            for _ in range(500): x, y, z = r.randint(0, 900), r.randint(620, 1200), r.randint(8, 40); d.ellipse([x, y, x + z, y + z], fill=(r.randint(20, 90), r.randint(80, 160), r.randint(10, 60)))
            im = im.filter(ImageFilter.GaussianBlur(2))
        else:
            im = Image.new("RGB", (900, 1200), (96, 66, 44)); d = ImageDraw.Draw(im); d.rectangle([70, 60, 830, 1140], fill=(236, 233, 226))
            for y in range(120, 1050, 24):
                x = 130
                while x < r.randint(500, 760): z = r.randint(20, 90); [d.line([q, y + r.randint(0, 5), q + r.randint(0, 5), y + 13], fill=(35, 35, 40), width=2) for q in range(x, x + z, 7)]; x += z + 12
        out = io.BytesIO(); im.save(out, fmt); return out.getvalue()

    def test_photos(self):
        from ki_ablage import photo
        self.assertEqual(photo.ERROR, ""); self.cfg.update(roots=[dict(path=R, new_folders=True)])
        self.w.add(R + "/IMG_1.HEIC", self.picture("beleg", "HEIF")); a = self.w.add(R + "/IMG_2.jpg", self.picture("foto")); self.w.add(R + "/kaputt.jpg", b"kein Bild")
        self.e.sweep(); p = self.paths(); pdf = "2026/Rechnungen/Haus/Strom/Stadtwerke Stromrechnung 2026-12-20.pdf"
        self.assertEqual(set(p), {"IMG_2.jpg", "kaputt.jpg", pdf, "2026/Steuer/Stadtwerke Stromrechnung 2026-12-20.pdf", "_Backup/%s/IMG_1.HEIC" % time.strftime("%Y-%m")})
        self.assertEqual(p["IMG_2.jpg"], []); self.assertEqual(self.st.get(a)["status"], "Foto"); self.assertEqual(len(self.w.haiku), 3)  # Auslesen, Texterkennung, Ordner
        from pypdf import PdfReader
        import io
        self.assertIn("Zählerstand", PdfReader(io.BytesIO(self.w.items[self.w.find(R + "/" + pdf)]["data"])).pages[0].extract_text())
        self.e.sweep(); self.assertEqual((len(self.w.haiku), self.paths()), (3, p))  # nichts doppelt
        self.e.force_document(a); self.e.sweep(); self.assertNotIn("IMG_2.jpg", self.paths()); self.assertEqual(len([x for x in self.paths() if x.startswith("2026/Rechnungen")]), 2)
        self.cfg.update(photos=False); n = len(self.w.haiku); self.w.add(R + "/IMG_3.jpg", self.picture("beleg")); self.e.sweep()
        self.assertIn("IMG_3.jpg", self.paths()); self.assertEqual(len(self.w.haiku), n)

    def test_photos_without_library(self):
        from ki_ablage import photo
        self.cfg.update(roots=[dict(path=R, new_folders=True)]); old = photo.Image, photo.ERROR
        self.addCleanup(lambda: (setattr(photo, "Image", old[0]), setattr(photo, "ERROR", old[1])))
        photo.Image, photo.ERROR = None, "Bibliothek fehlt"
        i = self.w.add(R + "/IMG_1.jpg", self.picture("beleg")); self.w.add(R + "/a.txt", json.dumps(dict(provider="Muster", subject="Strom", title="Rechnung")).encode()); self.e.sweep()
        self.assertEqual((self.st.get(i)["status"], self.st.get(i)["note"]), ("Foto", "Bibliothek fehlt")); self.assertIn("IMG_1.jpg", self.paths()); self.assertNotIn("a.txt", self.paths())

    def test_photo_rejected_by_haiku(self):
        import fake
        self.cfg.update(roots=[dict(path=R, new_folders=True)]); i = self.w.add(R + "/IMG_1.jpg", self.picture("beleg")); old = fake.haiku_api
        self.addCleanup(setattr, fake, "haiku_api", old)
        fake.haiku_api = lambda w, b: dict(old(w, b), is_document=False)
        self.e.sweep(); self.e.sweep(); self.assertEqual(self.st.get(i)["status"], "Foto"); self.assertEqual((set(self.paths()), len(self.w.haiku)), ({"IMG_1.jpg"}, 1))

    def test_unsure_photo_goes_to_haiku(self):
        from ki_ablage import photo
        self.cfg.update(roots=[dict(path=R, new_folders=True)]); self.addCleanup(setattr, photo, "judge", photo.judge)
        photo.judge = lambda im: 0.1; a = self.w.add(R + "/IMG_1.jpg", self.picture("beleg")); b = self.w.add(R + "/IMG_2.jpg", self.picture("foto")); self.e.sweep()
        self.assertEqual(len(self.w.haiku), 0)
        self.st.put(a, note="Vielleicht ein Dokument, nicht sicher genug, bleibt liegen (lokal geprüft, 61 % Dokument)")  # so stand es in 0.5.0
        photo.judge = lambda im: 0.61; self.e.recheck_photos(); self.e.sweep(); p = self.paths()
        self.assertNotIn("IMG_1.jpg", p); self.assertIn("IMG_2.jpg", p); self.assertEqual(self.st.get(b)["status"], "Foto")
        self.assertTrue([x for x in p if x.startswith("2026/Rechnungen/")])

    def test_late_files_are_found(self):
        """Drive kennt eine Datei erst nach der Sofortmeldung. Lange Arbeit an Dokumenten darf den Pruefabstand nicht strecken."""
        from ki_ablage import engine
        t = [1000000.0]; seen = []

        class Clock:
            def __getattr__(self, n): return getattr(time, n)
            def time(self): return t[0]

        class Wake:
            def set(self): pass
            def clear(self): pass
            def wait(self, s):
                t[0] += s
                if t[0] > 1000000 + 7200: raise SystemExit
        for ok in (True, False):
            t[0] = 1000000.0; seen.clear(); e = self.e
            e.watch_folders = lambda: setattr(e, "watch_ok", ok)
            e.backup_db = lambda: None; e.wake = Wake()

            def sweep():
                seen.append(t[0] - 1000000)
                if len(seen) == 1: t[0] += 120  # Haiku arbeitet zwei Minuten
            e.sweep = sweep; self.addCleanup(setattr, engine, "time", time); engine.time = Clock(); e.next_at = 0
            e.poke()
            with self.assertRaises(SystemExit): e.run()
            engine.time = time
            late = [x for x in seen if x > 180]
            self.assertTrue(late and late[0] < 600, (ok, seen))
            if ok: self.assertLess(len(seen), 6)  # und danach ist Ruhe

    def pages(self, n=3):
        return [self.w.add(R + "/IMG_%d.jpg" % i, self.picture("beleg") + b"\0" * i) for i in range(n)]

    def test_photos_of_one_document(self):
        from pypdf import PdfReader
        import io
        self.cfg.update(roots=[dict(path=R, new_folders=True)]); self.w.groups = [[1, 0], [2]]; ids = self.pages(); self.w.add(R + "/IMG_9.jpg", self.picture("foto"))
        self.e.sweep(); self.e.sweep(); p = self.paths(); docs = sorted(x for x in p if x.startswith("2026/Rechnungen/"))
        n = [len(PdfReader(io.BytesIO(self.w.items[self.w.find(R + "/" + x)]["data"])).pages) for x in docs]
        self.assertEqual(sorted(n), [1, 2]); self.assertEqual(len([x for x in p if x.startswith("_Backup/")]), 3); self.assertIn("IMG_9.jpg", p)
        self.assertEqual([len([c for c in b["messages"][0]["content"] if c["type"] == "image"]) for b in self.w.haiku if "is_document" in b["output_config"]["format"]["schema"]["properties"]], [2, 1])
        self.assertEqual([self.st.get(i) for i in ids], [None] * 3); k = len(self.w.haiku); self.e.sweep(); self.assertEqual((len(self.w.haiku), self.paths()), (k, p))
        self.cfg.update(merge=False); self.w.groups = [[0, 1, 2]]; self.pages(); self.e.sweep(); self.assertEqual(len([x for x in self.paths() if x.startswith("2026/Rechnungen/")]), 5)

    def test_crop(self):
        from ki_ablage import photo
        from PIL import Image
        im = photo.load(self.picture("beleg")); out = photo.crop(im)  # Blatt von 70,60 bis 830,1140 auf braunem Tisch
        self.assertLess(abs(out.width - 760), 40); self.assertLess(abs(out.height - 1080), 40)
        edge = [out.getpixel((x, y))[2] for x in (12, out.width - 12) for y in range(20, out.height - 20, 50)]; self.assertGreater(sorted(edge)[len(edge) // 10], 180)
        for same in (photo.load(self.picture("foto")), Image.new("RGB", (900, 1200), "white")): self.assertEqual(photo.crop(same).size, same.size)

    def test_photo_pages_interrupted_anywhere(self):
        for call in ("move", "upload", "download", "create"):
            for n in range(1, 5):
                self.setUp(); self.cfg.update(roots=[dict(path=R, new_folders=True)]); self.w.groups = [[0, 1, 2]]; self.pages(); self.w.fail_at = {call: n}
                for _ in range(6): self.e.sweep(); self.st.q("UPDATE files SET retry=0"); self.new()
                p = self.paths(); self.assertEqual(len([x for x in p if x.startswith("2026/Rechnungen/")]), 1, (call, n, p)); self.assertEqual(len([x for x in p if x.startswith("_Backup/")]), 3, (call, n, p)); self.assertFalse([x for x in p if "/" not in x], (call, n, p))

    def test_photos_wait_for_the_rest(self):
        self.cfg.update(roots=[dict(path=R, new_folders=True)]); engine.PHOTO_WAIT = 90; self.pages(1); due = self.e.sweep()
        self.assertTrue(80 < due - time.time() <= 90); self.assertEqual(len(self.w.haiku), 0)

    def test_secrets_are_encrypted(self):
        p, k = self.dir + "/c/config.json", self.dir + "/k/secret.key"; os.makedirs(self.dir + "/c"); os.makedirs(self.dir + "/k"); raw = lambda: Path(p).read_text(encoding="utf-8")
        os.environ["KI_ABLAGE_KEY"] = k; self.addCleanup(os.environ.pop, "KI_ABLAGE_KEY", None); val = dict(password="geheim-ä€" * 9, api_key="sk-abc", device_id="did-1")
        with open(p, "w", encoding="utf-8") as f: json.dump(dict(val, user="chef", budget=7), f)
        c = Config(p); self.assertEqual({x: c[x] for x in val}, val); self.assertFalse([v for v in val.values() if v in raw()]); self.assertIn("chef", raw())
        self.assertEqual((os.stat(k).st_mode & 0o777, os.stat(p).st_mode & 0o777), (0o600, 0o600)); c.update(budget=8); self.assertEqual({x: Config(p)[x] for x in val}, val)
        c.update(password="v1:sieht so aus"); self.assertEqual(Config(p)["password"], "v1:sieht so aus")
        os.rename(k, k + "2"); c = Config(p); self.assertEqual((c["password"], c["api_key"], c["budget"]), ("", "", 8)); c.update(budget=9); self.assertFalse(os.path.exists(k))
        os.rename(k + "2", k); c = Config(p); self.assertEqual((c["api_key"], c["budget"]), ("sk-abc", 9)); c.update(password=""); self.assertEqual((Config(p)["password"], Config(p)["api_key"]), ("", "sk-abc"))
        d = json.loads(raw()); d["password"] = d["api_key"]; Path(p).write_text(json.dumps(d), encoding="utf-8"); self.assertEqual(Config(p)["password"], "")

    def test_drive_outage(self):
        from ki_ablage import drive
        old = drive.RETRY; drive.RETRY = (0, 0); self.addCleanup(setattr, drive, "RETRY", old)
        i = self.w.add(R + "/a.txt", doc(provider="Muster", subject="Strom")); self.w.add(R + "/b.txt", doc(provider="Beispiel", subject="Strom"))
        self.w.down = {"download": 2}; self.e.sweep(); self.assertEqual(len(self.paths()), 2); self.assertFalse([x for x in self.paths() if "/" not in x])  # kurzer Ausfall faellt nicht auf
        c = self.w.add(R + "/c.txt", doc(provider="Dritte", subject="Strom")); self.w.down = {"download": 99}
        for _ in range(7):
            with self.assertRaises(DriveError) as x: self.e.sweep()
            self.assertTrue(x.exception.down)
        self.assertEqual((self.st.get(c)["status"], self.st.get(c)["tries"]), ("Offen", 0)); self.w.down = {}; self.e.sweep(); self.assertEqual(self.st.get(c)["status"], "Einsortiert")

    def test_single_bad_file_does_not_stop_the_rest(self):
        a = self.w.add(R + "/a.txt", doc(provider="Muster", subject="Strom")); b = self.w.add(R + "/b.txt", doc(provider="Beispiel", subject="Strom")); self.w.bad = {a}
        for _ in range(6): self.e.sweep(); self.st.q("UPDATE files SET retry=0")
        self.assertEqual((self.st.get(a)["status"], self.st.get(b)["status"]), ("Fehler", "Einsortiert"))
        self.w.bad = set(); self.e.sweep(); self.assertEqual(self.st.get(a)["status"], "Fehler")
        self.st.q("UPDATE files SET updated=? WHERE id=?", time.time() - 90000, a); self.e.sweep(); self.assertEqual(self.st.get(a)["status"], "Einsortiert")

    def test_other_target(self):
        F, i = "/mydrive/Fotos", dict(provider="Muster", subject="Strom", title="Rechnung"); self.w.add(F + "/2025/alt.jpg", self.picture("beleg"))
        self.cfg.update(roots=[dict(path=R, new_folders=True), dict(path=F, target=R)]); self.w.groups = [[0, 1]]; self.e.sweep()
        for n in "ab": self.w.add(F + "/Handy/%s.jpg" % n, self.picture("beleg"))
        self.w.add(F + "/urlaub.jpg", self.picture("foto")); self.w.add(F + "/film.mp4", b"x"); self.w.add(F + "/r.txt", json.dumps(i).encode()); self.w.add(F + "/notiz.txt", json.dumps(dict(i, is_document=False)).encode())
        self.e.sweep(); self.e.sweep(); p, q = self.paths(), {k[len(F) + 1:]: 1 for k in self.w.tree() if k.startswith(F + "/")}
        m = time.strftime("_Backup/%Y-%m/"); self.assertEqual({x for x in q if "." in x}, {"2025/alt.jpg", "urlaub.jpg", "film.mp4", "notiz.txt"}); self.assertFalse([k for k in self.w.tree() if k.startswith(F + "/_Backup")])
        self.assertEqual({x for x in p if x.startswith("_Backup/")}, {m + "a.jpg", m + "b.jpg", m + "r.txt"})  # sonst zeigt Synology Photos sie weiter
        self.assertEqual(sorted(x for x in p if x.startswith("2026/Rechnungen/")), ["2026/Rechnungen/Haus/Strom/Muster Rechnung 2026-05-04.txt", "2026/Rechnungen/Haus/Strom/Stadtwerke Stromrechnung 2026-12-20.pdf"])
        n = len(self.w.haiku); self.e.sweep(); self.assertEqual((n, p), (len(self.w.haiku), self.paths()))

    def test_photo_backup_moves_to_target(self):
        F, m = "/mydrive/Fotos", time.strftime("_Backup/%Y-%m/"); self.w.add(F + "/_Backup/2026-11/alt.jpg", b"alt"); self.w.add(R)
        self.cfg.update(roots=[dict(path=R, new_folders=True), dict(path=F, target=R)]); log = lambda t: [l for l in self.st.q("SELECT * FROM log") if t in l["text"]]
        self.e.sweep(); self.e.sweep(); self.assertIn("_Backup/Aus Fotos/2026-11/alt.jpg", self.paths()); self.assertEqual(len(log("damit Synology Photos")), 1)
        inside = lambda: {k[len(F) + 1:] for k in self.w.tree() if k.startswith(F + "/")}; self.assertEqual(inside(), set())
        self.assertFalse([s for s in self.e.selftest(F) if not s["ok"] and not s.get("optional")]); self.assertEqual(inside(), set())  # auch der Selbsttest legt dort nichts an
        d, mv = self.e.drive(), self.e.drive().move
        def no(fid, dest):
            if dest.startswith(R + "/_Backup"): raise DriveError("nicht erlaubt")
            return mv(fid, dest)
        d.move = no; self.w.add(F + "/a.jpg", self.picture("beleg")); self.e.sweep(); self.e.sweep()  # Drive lehnt den Wechsel ab: Original bleibt erhalten
        self.assertIn(m + "a.jpg", inside()); self.assertEqual(len(log("ließ sich nicht nach")), 1); self.assertEqual(len([x for x in self.paths() if x.startswith("2026/Rechnungen/")]), 1)

    def test_no_backup_inside_backup(self):
        F = "/mydrive/Fotos"; two = [dict(path=R, new_folders=True), dict(path=F, target=R)]; self.w.add(R + "/_Backup/_Backup/2026-11/alt.jpg", b"alt"); self.w.add(F)
        nested = lambda: [k for k in self.w.tree() if "_Backup/_Backup" in k]; self.cfg.update(roots=two); self.e.sweep()
        self.assertFalse(nested()); self.assertIn("_Backup/Aus Fotos/2026-11/alt.jpg", self.paths())  # bestehender Fall
        d, mv, rn = self.e.drive(), self.e.drive().move, self.e.drive().rename
        def late(fid, dest):  # kommt an, Drive meldet es aber nicht rechtzeitig
            mv(fid, dest); raise DriveError("kam nicht an")
        d.move = late; self.w.add(F + "/_Backup/2026-12/neu.jpg", b"neu"); self.e.cleared.clear(); self.e.sweep(); d.move = mv
        self.assertFalse(nested()); self.assertEqual(len([x for x in self.paths() if x.endswith("2026-12/neu.jpg") and x.startswith("_Backup/Aus Fotos")]), 1)
        def no(*a): raise DriveError("geht gerade nicht")
        d.rename = no; self.w.add(F + "/_Backup/2026-10/drei.jpg", b"drei"); self.e.cleared.clear(); self.e.sweep(); self.assertTrue(nested()); d.rename = rn
        self.e.nested.clear(); self.e.sweep(); self.assertFalse(nested()); self.assertEqual(len([x for x in self.paths() if x.startswith("_Backup/") and x.endswith(".jpg")]), 3)  # nichts verloren

    def test_subfolders_switch(self):
        i = dict(provider="Muster", subject="Strom", title="Rechnung"); put = lambda p, **k: self.w.add(p, json.dumps(dict(i, **k)).encode())
        self.w.add(R + "/Eigenes/alt.txt", b"{}"); self.cfg.update(roots=[dict(path=R, new_folders=True, recursive=True)]); self.e.sweep()
        a = put(R + "/Eigenes/a.txt"); self.w.add(R + "/Eigenes/f.jpg", self.picture("foto")); self.w.add(R + "/Eigenes/x.zip", b"x"); self.w.add(R + "/Eigenes/b.jpg", self.picture("beleg")); put(R + "/2026/Steuer/s.txt"); put(R + "/_Inbox/i.txt")
        self.e.sweep(); self.e.sweep(); p = self.paths()
        self.assertEqual({x for x in p if x.startswith("Eigenes/")}, {"Eigenes/alt.txt", "Eigenes/f.jpg", "Eigenes/x.zip"}); self.assertIn("2026/Rechnungen/Haus/Strom/Muster Rechnung 2026-05-04.txt", p); self.assertIn("2026/Steuer/s.txt", p); self.assertIn("_Inbox/i.txt", p)
        self.assertEqual(len([x for x in p if x.startswith("2026/Rechnungen/")]), 2); self.assertFalse([x for x in p if "/" not in x]); n = len(self.w.haiku); self.e.sweep(); self.assertEqual((n, p), (len(self.w.haiku), self.paths()))
        self.e.undo(a); self.e.sweep(); self.assertIn("Eigenes/a.txt", self.paths())

    def test_older_files_and_report(self):
        d = lambda s, **k: doc(provider="Muster", subject=s, **k); F = "/mydrive/Fotos"; log = lambda: "\n".join(r["text"] for r in self.st.q("SELECT text FROM log ORDER BY rowid"))
        self.w.add(F); self.w.add(R + "/U/alt.txt", d("Strom")); self.w.add(R + "/Geheim/g.txt", d("Gas")); self.w.add(F + "/2025/b.jpg", self.picture("beleg")); self.w.add(F + "/2025/f.jpg", self.picture("foto"))
        on = lambda v, **k: self.cfg.update(roots=[dict(path=R, new_folders=True, recursive=v, exclude=["geheim"]), dict(path=F, target=R, recursive=True)])
        on(False); self.e.tell = True; self.e.sweep(); self.assertIn("1 in Unterordnern (bleiben unberührt), 1 ausgenommen. Der Ordner wurde gerade erst hinzugefügt", log())
        u = self.w.add(R + "/U/aus.txt", d("Wasser")); self.e.sweep(); self.assertEqual(self.st.get(u)["status"], "Bestand"); self.assertEqual((self.e.older(R), len(self.w.haiku)), ([], 0))
        on(True); n = len(self.w.haiku); self.e.rescan(tell=True); self.e.sweep(); self.assertEqual(n, len(self.w.haiku)); self.assertIn("2 ältere in Unterordnern", log()); self.assertEqual((len(self.e.older(R)), len(self.e.older(F))), (2, 2))
        self.assertEqual((self.e.adopt(R), self.e.adopt(F)), (2, 2)); self.e.sweep(); self.e.sweep(); p = self.paths()
        self.assertEqual({x for x in p if x.startswith(("U/", "Geheim/"))}, {"Geheim/g.txt"}); self.assertEqual(len([x for x in p if x.startswith("2026/Rechnungen/")]), 3); self.assertIn(F + "/2025/f.jpg", self.w.tree())
        self.assertFalse(any("Geheim" in json.dumps(h) or "g.txt" in json.dumps(h) for h in self.w.haiku)); self.assertEqual((self.e.older(R), self.e.adopt(R)), ([], 0))
        self.w.add(R + "/Kopie/tief/k.txt", d("Auto")); self.e.rescan(tell=True); self.e.sweep(); self.assertIn("1 neu", log()); self.assertNotIn("Kopie/tief/k.txt", self.paths())

    def test_exclude_rules(self):
        x = engine.excluded; p = "/mydrive/Haus/Geheim/a.pdf"
        for r in ("geheim", "Haus/Geheim", "/Haus/Geheim/", "Meine Ablage/Haus", "/mydrive/haus", "mydrive/Haus"): self.assertTrue(x(p, [r]), r)
        for r in ("Geh", "Garten/Geheim", "/mydrive/Geheim", "", " / "): self.assertFalse(x(p, [r]), r)
        self.cfg.update(exclude=[], roots=[dict(path="/mydrive/Haus", exclude=["Haus", "Geheim"]), dict(path=R)]); h = self.e.hidden
        self.assertEqual([h("/mydrive/Haus", "/mydrive/Haus/x"), h("/mydrive/Haus", p), h("/mydrive/Haus", "/mydrive/Haus/b/Haus/c"), h(R, R + "/Geheim/x")], [False, True, True, False])

    def test_subfolder_lift_interrupted(self):
        for call in ("move", "update", "create", "label"):
            for n in range(1, 4):
                self.setUp(); self.w.add(R + "/E/alt.txt", b"{}"); self.cfg.update(roots=[dict(path=R, new_folders=True, recursive=True)]); self.e.sweep()
                self.w.add(R + "/E/a.txt", doc(provider="Muster", subject="Strom")); self.w.fail_at = {call: n}
                for _ in range(5): self.e.sweep(); self.st.q("UPDATE files SET retry=0"); self.new()
                p = self.paths(); self.assertEqual(len([x for x in p if x.startswith("2026/Rechnungen/")]), 1, (call, n, p)); self.assertFalse([x for x in p if "/" not in x], (call, n, p))

    def test_photo_folder_without_subfolders(self):
        F = "/mydrive/Fotos"; d = doc(provider="Muster", subject="Strom"); self.w.add(F); self.cfg.update(roots=[dict(path=R, new_folders=True), dict(path=F, target=R, recursive=False)]); self.e.sweep()
        s = self.w.add(F + "/sub/a.txt", d); self.w.add(F + "/b.txt", d); self.e.sweep(); self.e.sweep(); n = lambda: len([x for x in self.paths() if x.startswith("2026/Rechnungen/")]); self.assertEqual(n(), 1); self.assertEqual(self.st.get(s)["status"], "Bestand")
        self.w.items[s]["parent"] = self.w.find(F); self.e.sweep(); self.e.sweep(); self.assertEqual(n(), 2)

    def test_context_reaches_folder_choice(self):
        self.cfg.update(roots=[dict(path=R, new_folders=True)]); why = "Der Arbeitgeber bittet um Einwilligung zu einem Notfallkontakt"
        self.w.add(R + "/a.txt", doc(provider="Muster IT", subject="Notfallkontakt", title="Einwilligung", context=why)); self.e.sweep()
        ask, pick = [h["messages"][0]["content"][-1]["text"] for h in self.w.haiku[-2:]]; self.assertIn("context", self.w.haiku[-2]["output_config"]["format"]["schema"]["required"])
        self.assertIn(why, pick); self.assertIn("Behörden = nur Schreiben von oder an staatliche Stellen", pick)

    def test_moved_out_leaves_list(self):
        old = engine.GONE; self.addCleanup(setattr, engine, "GONE", old); self.w.add("/mydrive/Woanders"); self.w.add(R + "/Haus"); names = ("innen", "raus", "weg", "bleibt")
        ids = {n: self.w.add(R + "/%s.txt" % n, doc(provider="unklar " + n, subject="Labor")) for n in names}; self.e.sweep(); st = lambda n: (self.st.get(ids[n]) or {}).get("status")
        self.assertEqual([st(n) for n in names], ["Inbox"] * 4); self.assertFalse(self.e.look()); self.e.looked = 0
        self.w.items[ids["innen"]]["parent"] = self.w.find(R + "/Haus"); self.w.items[ids["raus"]]["parent"] = self.w.find("/mydrive/Woanders"); del self.w.items[ids["weg"]]
        self.assertTrue(self.e.look()); self.assertEqual(self.st.get(ids["raus"])["note"], engine.MOVED); self.assertNotEqual(self.st.get(ids["bleibt"])["note"], engine.MOVED); self.assertFalse(self.e.look()); self.e.looked = 0; self.assertFalse(self.e.look())
        self.assertTrue(self.e.sweep()); self.assertEqual([st(n) for n in names], ["Von dir abgelegt", "Inbox", "Inbox", "Inbox"]); self.assertEqual(self.st.get(ids["innen"])["note"], "")
        engine.GONE = 0; n = len(self.w.haiku); self.e.sweep(); self.assertEqual([st(n) for n in names], ["Von dir abgelegt", None, None, "Inbox"]); self.assertEqual(n, len(self.w.haiku))
        for i in range(30): self.st.put("x%d" % i, root=R, parent=R + "/Haus", name="x", status="Bestand")  # Drive liefert zu wenig
        self.e.sweep(); self.e.sweep(); self.assertEqual(len(self.st.q("SELECT 1 FROM files WHERE status='Bestand'")), 30)

    def test_official_and_internal_api(self):
        d = self.e.drive; ops = {"files", "files/list", "files/upload", "files/download", "files/move", "files/label", "labels"}; line = lambda s: [x for x in s if x["title"].startswith("Zugriff")][0]
        def ok():
            s = self.e.selftest(R); self.assertEqual([x for x in s if not x["ok"] and not x.get("optional")], []); return line(s)
        self.w.official = True; self.assertEqual(ok(), dict(title="Zugriff auf Drive: offizielle Synology-API v3", ok=True, optional=True, info="")); self.assertEqual({p for _, p in self.w.v3}, ops); d().team_folders()
        for op in sorted(ops - {"labels"}):  # einzeln abgelehnt: intern weiter, und nur einmal angefragt
            self.w.refuse = {op}; self.w.v3 = []; d().recheck(); self.assertIn("intern nur", ok()["title"]); self.assertIn(sum(p == op for _, p in self.w.v3), (1, 2), op)
        self.w.refuse = set(); self.w.official = False; self.w.v3 = []; r = ok(); self.assertEqual((self.w.v3, d().interface()), ([], "interne Aufrufe"))
        for x in ("v3, Anmeldung: DSM antwortet mit HTTP-Fehler 404", "v1, Anmeldung", "Port 5001", "Port 443"): self.assertIn(x, r["info"])
        self.assertNotIn("geheim", json.dumps(r)); n = getattr(self.w, "logins", 0)
        self.w.official = True; d().list(R); self.assertEqual((self.w.v3, self.w.logins), ([], n)); d()._checked = 0; d().list(R); self.assertTrue(self.w.v3)  # erst am naechsten Tag wieder
        for v in ("v2", "v1"): self.w.versions = {v}; d()._leave_official(); self.assertEqual(ok()["title"], "Zugriff auf Drive: offizielle Synology-API " + v)
        n = self.w.logins; self.w.osids = {"weg"}; d().list(R); self.assertEqual(self.w.logins, n + 1); self.assertFalse(d().avoid)  # Sitzung abgelaufen
        self.w.osids.clear(); i = self.w.add(R + "/m.txt", b"x"); self.w.add(R + "/Ziel"); d().move(i, R + "/Ziel"); self.assertEqual((self.w.path(i), self.w.logins, d().avoid), (R + "/Ziel/m.txt", n + 2, set()))
        d().upload(R, "2025-01-02 ä \"x\".txt", b"--a\r\n\r\nb\r\n", "autorename"); i = self.w.find(R + '/2025-01-02 ä "x".txt'); self.assertEqual(d().download(i, "x.txt"), b"--a\r\n\r\nb\r\n")
        d().rename(R, i, "2026"); self.assertEqual(self.w.items[i]["name"], "2026"); self.w.fail = {"move": 1}; self.assertRaises(DriveError, d().move, i, R + "/_Backup"); self.assertFalse(d().avoid)

    def test_official_api_does_nothing(self):
        self.w.official = True; i = self.w.add(R + "/a.txt", b"x"); d = self.e.drive(); d.list(R); d._wait = functools.partial(d._wait, timeout=0)
        self.w.ignore = {"files/move", "files"}
        self.w.add(R + "/Z"); self.assertRaises(DriveError, d.move, i, R + "/Z"); self.assertEqual(d.avoid, {"Verschieben"})
        d.move(i, R + "/Z"); self.assertEqual(self.w.path(i), R + "/Z/a.txt")
        self.assertRaises(DriveError, d.rename, R + "/Z", i, "b.txt"); d.rename(R + "/Z", i, "b.txt"); self.assertEqual(self.w.path(i), R + "/Z/b.txt")
        old = d._http; d._http = lambda v, e, **k: b"PK\x03\x04zip" if "download" in e and k.get("cookie") else old(v, e, **k)
        self.assertEqual(d.download(i, "b.txt"), b"x")  # Archiv statt Datei
        d.avoid.clear(); self.assertEqual(d.download(i, "b.docx"), b"PK\x03\x04zip")

    def test_guard_patterns(self):
        from ki_ablage import guard; g = guard.in_text
        for t in ("-----BEGIN RSA " + "PRIVATE KEY-----", "key sk-" + "ant-abc123def456ghi789jkl", "AK" + "IA" + "ABCDEFGH12345678", "Token: gh" + "p_" + "a1B2" * 9, "Passwort: Sommer2024!", "Ihr WLAN-Passwort: abcdEFGH", "WLAN-Schlüssel: 12345678901234567890",
                  "Kennwort:\nxY7#kk", "Passwort\nxY7#kk\n", "password=hunter2", "Passwort: sommerwind\nMit Gruß", "PIN: 4711", "PUK1: 12345678", "SIM-PIN = 0815", "API-Key: 9f8e7d6c5b", "-".join(["123456"] * 8), "Passwo\u0308rter: a1b2c3" if False else "Passwort:\xa0a1b2c3"): self.assertTrue(g(t), t)
        for t in ("Ihr Passwort erhalten Sie mit getrennter Post.", "Passwort: siehe separates Schreiben", "Passwort vergessen? Kundennummer: 123456", "Passwort: ********", "Bitte ändern Sie Ihr Passwort: Das geht online.", "Rechnung 2026-05-04, IBAN DE00 1234 5678 9012 3456 00, 120,50 EUR", "PIN: wird separat verschickt", "Die Spinne: 4711", "Kundennummer: 0815", "Schlüsselübergabe: 2 Schlüssel am 04.05.2026",
                  "Hausschlüssel: 3 Stück", "PIN: 12.05.2026", "Passwort: https://beispiel.test/neu", "Token Ring: 1234"): self.assertIsNone(g(t), t)
        self.assertTrue(g("Dienst\nBenutzer\nPasswort\nanna", "xlsx")); self.assertTrue(g("Dienst;Login;Passwort\nx;y;z", "csv")); self.assertIsNone(g("Datum;Betrag\n1;2", "csv"))
        self.assertTrue(guard.in_name("Passwo\u0308rter.xlsx")); self.assertTrue(guard.in_name("Meine Zugangsdaten.pdf")); self.assertIsNone(guard.in_name("Reisepass.pdf")); self.assertIsNone(guard.in_name("Rechnung Schlüsseldienst.pdf"))

    def test_access_codes(self):  # alles erfunden
        from ki_ablage import guard; g = guard.in_text
        for x in ("Muster Mail Geheimschlüssel Zwei-Faktor 2025.pdf", "Musterkasse Aktivierungsschlüssel Postbox.pdf", "Muster Aktivierungscode.pdf", "Portal Einladungscode Umstellung.pdf", "Freischaltcode.txt", "activation-code.txt"): self.assertTrue(guard.in_name(x), x)
        for x in ("Schlüsseldienst Rechnung.pdf", "Einladung Elternabend.pdf", "Aktivierung Tarif.pdf", "Produktinformation.pdf", "Freischaltung Anschluss.pdf", "Lizenzvertrag.pdf"): self.assertIsNone(guard.in_name(x), x)
        for x in ("Ihr Aktivierungsschlüssel für die Postbox lautet\nQ7RT-9XKD-22LM", "Am Ende muss folgender Einladungscode eingegeben werden\n\nzK4mQx81", "Freischaltcode: 83920174", "Geheimschlüssel für die Zwei-Faktor-Authentifizierung\na b Cd-efgH -ijk", "Einladungscode für die Umstellung kQzRtLmWx"): self.assertIn("vermutlich", g(x) or "", x)
        for x in ("Den Aktivierungscode erhalten Sie mit getrennter Post. Kundennummer K1234567", "Ihr Einladungscode kommt per E-Mail an info2@beispiel1.test bis 04.05.2026", "Bitte Aktivierungscode in MeinMuster eingeben, siehe www.muster24.test/hilfe", "Produktschlüssel siehe Rückseite"): self.assertIsNone(g(x), x)
        for x in ("zeig mal den API Key", "Wie lautet mein WLAN-Passwort?", "aktivierungscode postbox", "meine PIN"): self.assertTrue(guard.asks(x), x)
        for x in ("Was hat der Schlüsseldienst gekostet?", "Was kostet der Passwortmanager?", "Rechnung Pinsel", "was hat das auto dieses jahr gekostet"): self.assertFalse(guard.asks(x), x)
        self.w.add(R + "/A/Muster Aktivierungscode.txt", b"Postbox Willkommen"); i = self.w.add(R + "/A/Brief.txt", "Postbox: Ihr Aktivierungsschlüssel lautet Q7RT-9XKD-22LM".encode()); self.w.add(R + "/A/Postbox Info.txt", b"Postbox Hinweise"); self.e.sweep(); self.read()
        self.assertEqual({h["name"] for h in self.e.find("Postbox")}, {"Postbox Info.txt"}); n = len(self.w.haiku)
        a = self.e.answer("zeig mal den Aktivierungscode"); self.assertEqual((a["hits"], a["answer"]["read"], len(self.w.haiku)), ([], 0, n))
        self.e.index.q("UPDATE docs SET stamp='2|' || substr(stamp,3)"); self.assertEqual((self.e.find("Postbox"), self.e.index.count()), ([], 0))  # alter Stand zaehlt nicht
        self.e.sweep(); self.read(); self.assertEqual(len(self.e.find("Postbox")), 1)

    def test_guard_keeps_from_haiku(self):
        pw = "Geheim" + "Wort99"; mk = lambda **k: self.w.add(R + "/" + k.pop("n"), json.dumps(dict(provider="Muster", subject="Strom", **k), indent=1).encode())
        a = mk(n="a.txt", title="Login", note="Passwort: " + pw); b = mk(n="Zugangsdaten.txt", title="Zugang"); mk(n="c.txt", title="Rechnung"); self.w.add(R + "/U"); 
        w = PdfWriter(); w.add_blank_page(595, 842); buf = io.BytesIO(); w.write(buf); self.w.add(R + "/d.pdf", engine.doctext.add_text_layer(buf.getvalue(), {0: "Willkommen beim Musterdienst\nPasswort: " + pw}))
        self.e.sweep(); p = self.paths(); self.assertEqual({x for x in p if x.startswith("_Inbox/")}, {"_Inbox/a.txt", "_Inbox/Zugangsdaten.txt", "_Inbox/d.pdf"}, p)
        sent = json.dumps(self.w.haiku); self.assertNotIn(pw, sent); self.assertNotIn("Zugang", sent); self.assertEqual(len(self.w.haiku), 2); logs = json.dumps([dict(r) for r in self.st.q("SELECT * FROM log")] + [dict(r) for r in self.st.q("SELECT * FROM files")]); self.assertNotIn(pw, logs)
        self.assertTrue(self.st.get(a)["note"].startswith("Enthält vermutlich ein Passwort")); self.e.redo(a); self.e.sweep(); self.assertNotIn(pw, json.dumps(self.w.haiku)); self.assertEqual(self.st.get(a)["status"], "Inbox")
        self.e.allow(a); self.e.sweep(); self.assertIn(pw, json.dumps(self.w.haiku)); self.assertEqual(self.st.get(a)["status"], "Einsortiert"); self.assertRaises(engine.DriveError, self.e.allow, a)
        self.cfg.update(guard=False); self.e.redo(b); self.e.sweep(); self.assertEqual(self.st.get(b)["status"], "Einsortiert")

    def test_tax_needs_reason_and_new_rules_reread(self):
        self.cfg.update(roots=[dict(path=R, new_folders=True)]); d = dict(provider="Kasse", subject="Strom", title="Bescheinigung", tax_category="Versicherung")
        i = self.w.add(R + "/a.txt", json.dumps(d).encode()); self.w.add(R + "/b.txt", json.dumps(dict(d, title="Dach", tax_category="Handwerker", tax_reason="Lohnanteil")).encode()); self.e.sweep()
        steuer = lambda: sorted(x for x in self.paths() if "/Steuer/" in x); self.assertEqual(len(steuer()), 2)
        self.w.items[i]["data"] = json.dumps(dict(d, tax_reason="")).encode(); data = self.st.get(i)["data"]; data["rules"] = 1; self.st.put(i, data=data)
        self.e.redo(i); self.e.sweep(); self.assertEqual(steuer(), ["2026/Steuer/Kasse Dach 2026-05-04.txt"]); self.assertFalse([l for l in self.paths()[[x for x in self.paths() if x.startswith("2026/R") and "Beschein" in x][0]] if "Steuer" in l])

    def test_photo_interrupted(self):
        self.cfg.update(roots=[dict(path=R, new_folders=True)])
        i = self.w.add(R + "/IMG_1.jpg", self.picture("beleg")); self.w.fail = {"move": 1}; self.e.sweep(); self.assertEqual(self.st.get(i)["status"], "Offen")
        self.st.put(i, retry=0); self.e.sweep(); self.e.sweep(); p = self.paths()
        self.assertEqual(sorted(x.split("/")[0] + x[-4:] for x in p), ["2026.pdf", "2026.pdf", "_Backup.jpg"], p); self.assertEqual(len(self.w.haiku), 3)

    def test_month_only_date(self):
        """„im November 2026“: Jahr und Monat zaehlen, ein Tag wird nicht erfunden."""
        for s, want in (("2025-11", "2025-11-01"), ("2025-11-00", "2025-11-01"), ("2025-11-07", "2025-11-07"), ("2025-13", "None"), ("2025", "None"), ("", "None"), (None, "None")): self.assertEqual(str(engine.valid_date(s)), want)
        self.cfg.update(roots=[dict(path=R, new_folders=True)]); self.w.add(R + "/m.txt", doc(provider="Muster Versicherung", subject="Futterhaus", title="Beitrag", date="2025-11", tax_category="Versicherung")); self.e.sweep()
        p = self.paths(); self.assertTrue(any(x.startswith("2025/") and x.endswith("/Muster Versicherung Beitrag 2025-11.txt") for x in p), p); self.assertTrue(any("Steuer 2025" in l for l in p.values()), p)
        from ki_ablage.spending import Spending
        for s in ("2025-11", "2025-11-00"): self.assertEqual([str(d) for d in Spending.dated(dict(name="scan.pdf"), dict(date=s), None)], ["2025-11-15"] * 2)  # Kontoauszug: nicht undatiert
        self.assertIsNone(Spending.dated(dict(name="scan.pdf"), dict(date="2025-13"), None))

    def test_long_title_keeps_date(self):
        self.w.add(R + "/l.txt", doc(provider="Firma", subject="Futterhaus", title="Sehr langer Titel " * 12, date="2025-09-30")); self.e.sweep()
        self.assertTrue(any(x.endswith(" 2025-09-30.txt") and len(x.split("/")[-1]) < 120 for x in self.paths()), self.paths())

    def test_tax(self):
        f = dict(tax_category="Spende", date="2027-01-05", tax_year="2026")
        self.assertEqual(tax_labels(f), ["Steuer 2026", "Spende"])

    def test_locate(self):
        os.makedirs(self.dir + "/volume1/homes/u/Drive/A"); f = lambda p: watch.locate(p, "u", self.dir)
        self.assertEqual(f("/mydrive/A"), (self.dir + "/volume1/homes/u/Drive/A", None))
        self.assertEqual(f("/mydrive/B"), (None, self.dir + "/volume1/homes/u/Drive/B")); self.assertEqual(f("/team-folders/X/y"), (None, "/volume1/X"))

    def test_locate_my_drive_is_home(self):
        for p in ("Drive/Ablage", "Fotos", "Dokumente"): os.makedirs(self.dir + "/volume1/homes/u/" + p)
        f = lambda p, mine: watch.locate(p, "u", self.dir, mine); h = self.dir + "/volume1/homes/u"
        self.assertEqual(f("/mydrive/Drive", ["Drive", "Fotos", "Dokumente"]), (h + "/Drive", None)); self.assertEqual(f("/mydrive/Drive/Ablage", ["Drive", "Fotos"]), (h + "/Drive/Ablage", None))
        self.assertEqual(f("/mydrive/Ablage", ["Ablage"]), (h + "/Drive/Ablage", None)); self.assertEqual(f("/mydrive/Weg", ["Fotos"]), (None, h + "/Weg"))
        os.makedirs(h + "/Drive/Drive"); self.assertEqual(f("/mydrive/Drive", ["Drive", "Ablage"]), (h + "/Drive/Drive", None))

    def test_watching_recovers_when_right_is_granted(self):
        import functools as ft
        os.makedirs(self.dir + "/volume1/homes/u/KI/sub"); old = watch.locate; watch.locate = ft.partial(old, base=self.dir); self.addCleanup(setattr, watch, "locate", old)
        self.cfg.update(user="u", roots=[dict(path="/mydrive/KI")]); self.w.add("/mydrive/KI"); self.w.add("/mydrive/Bilder"); os.makedirs(self.dir + "/volume1/homes/u/Drive")
        walk = os.walk
        def denied(p, onerror=None):
            if onerror: onerror(PermissionError(13, "x", p + "/sub"))
            return iter([(p, [], [])])
        e = self.e; watch.os.walk = denied; self.addCleanup(setattr, os, "walk", walk); e.watch_folders(); e.tree.reset(); e.watch_folders(); self.assertFalse(e.watch_ok)
        logs = [l["text"] for l in self.st.q("SELECT * FROM log")]; self.assertEqual(len([l for l in logs if "KI/sub" in l]), 1, logs)
        os.walk = walk; e.watch_folders(); self.assertFalse(e.watch_ok); e.rescan(); e.watch_folders(); self.assertTrue(e.watch_ok); e._watcher.stop()

    def test_watcher(self):
        hits = []; w = watch.Watcher([self.dir], hits.append); w.start(); time.sleep(.2)
        os.mkdir(self.dir + "/neu"); time.sleep(.3); n = len(hits); open(self.dir + "/neu/a", "w").close(); time.sleep(.3)
        self.assertTrue(w.ok); self.assertGreater(len(hits), n); self.assertEqual(hits[-1], self.dir + "/neu")
        n = len(hits); os.makedirs(self.dir + "/neu/@eaDir/a.jpg"); time.sleep(.3); open(self.dir + "/neu/@eaDir/a.jpg/SYNOPHOTO_THUMB_M.jpg", "w").close(); time.sleep(.3); self.assertEqual(len(hits), n)  # Vorschaubilder
        os.rename(self.dir + "/neu", self.dir + "/alt"); time.sleep(.3); open(self.dir + "/alt/b", "w").close(); time.sleep(.3); self.assertEqual(hits[-1], self.dir + "/alt"); w.stop()

    def test_new_file_is_found_soon(self):
        """Echter Kernel, Drive kennt die Datei erst spaeter: kurze Abstaende, Messung im Protokoll."""
        e, v = self.e, self.dir + "/v"; os.makedirs(v + "/_Backup"); self.cfg.update(roots=[dict(path=R, new_folders=True)]); e.sweep()
        def until(f):
            for _ in range(50):
                if f(): return True
                time.sleep(.1)
        w = watch.Watcher([v], e.changed_on_disk, e.file_on_disk); e._watch_key, e._watcher = ((R, v),), w; w.start(); self.addCleanup(w.stop); e.watch_ok = True
        with open(v + "/neu.txt", "w") as f: f.write("x")
        open(v + "/_Backup/b.txt", "w").close(); open(v + "/rest.tmp", "w").close()
        self.assertTrue(until(lambda: e.heard)); time.sleep(.3); self.assertEqual([k[1] for k in e.heard], ["neu.txt"]); self.assertLessEqual(e.due_at() - time.time(), 5)
        e.sweep(); self.assertEqual(e.waiting_for_drive(), 1); self.assertLessEqual(e.next_look(None) - time.time(), 11)  # in Drive noch unbekannt
        self.w.add(R + "/neu.txt", doc(provider="Muster", subject="Strom")); self.w.items[self.w.find(R + "/neu.txt")]["mtime"] = int(time.time())
        due = e.sweep(); self.assertTrue(10 < due - time.time() <= 20, due and due - time.time()); self.assertEqual(e.waiting_for_drive(), 0); self.assertGreater(e.next_look(None) - time.time(), 80000)
        self.w.items[self.w.find(R + "/neu.txt")]["mtime"] = 1000; e.sweep(); self.assertEqual(len([l for l in self.st.q("SELECT * FROM log") if "neu.txt war" in l["text"] and "Sofortmeldung" in l["text"]]), 1); self.assertFalse(e.heard)
        e.dirty_since = time.time() - 60; e.dirty_at = time.time(); self.assertLess(e.due_at(), time.time())  # Dauerbetrieb verschiebt nicht endlos
        # Selbsttest misst wirklich: einmal kommt die Meldung an, einmal nicht
        line = lambda: [s for s in e.selftest(R) if s["title"].startswith("Sofortmeldung")][0]
        d, up = e.drive(), e.drive().upload; e.on_disk = lambda root: (v, None)
        def real(folder, name, *a, **k):
            open(v + folder[len(R):] + "/" + name, "w").close(); return up(folder, name, *a, **k)
        d.upload = real; r = line(); self.assertTrue(r["ok"]); self.assertIn("Sekunden gemeldet", r["info"])
        time.sleep(.5); d.upload = up; old, engine.PROBE = engine.PROBE, 1; self.addCleanup(setattr, engine, "PROBE", old); r = line()
        self.assertFalse(r["ok"]); self.assertIn("nicht gemeldet", r["info"]); self.assertFalse(e.watch_ok); self.assertLess(e.next_look(None) - time.time(), 400)
        e.changed_on_disk(v); self.assertFalse(e.deaf)

    def test_only_changed_folders_are_listed(self):
        from ki_ablage import tree
        F, d = "/mydrive/Fotos", dict(provider="Muster", subject="Strom", title="Rechnung"); self.w.add(F)
        for n in range(40): self.w.add(F + "/2025/%02d/f%d.jpg" % (n, n), self.picture("foto"))
        self.cfg.update(roots=[dict(path=R, new_folders=True), dict(path=F, target=R)]); e = self.e
        t = [time.time()]; real = tree.time.time; clock = type("C", (), {"time": staticmethod(lambda: t[0])}); self.addCleanup(setattr, tree, "time", tree.time); tree.time = clock
        listed = []; old = e.drive().list; e.drive().list = lambda p: listed.append(p) or old(p)
        def sweep(): listed.clear(); e.watch_ok = True; e.sweep(); return list(listed)
        self.assertGreater(len(sweep()), 40); self.assertEqual(sweep(), [])
        e._watch_key = ((R, "/v/D"), (F, "/v/F")); self.w.add(F + "/2025/07/neu.txt", json.dumps(d).encode()); t[0] += 5; e.changed_on_disk("/v/F/2025/07")
        got = sweep(); self.assertIn(F + "/2025/07", got); self.assertFalse([p for p in got if p.startswith(F + "/2025/") and p != F + "/2025/07"])
        p = self.paths(); self.assertEqual(len([x for x in p if x.startswith("2026/Rechnungen/")]), 1); n = len(self.w.haiku); t[0] += 60; sweep(); sweep(); self.assertEqual((self.paths(), len(self.w.haiku)), (p, n))
        t[0] += 60; e.changed_on_disk("/v/F/2025/09"); sweep(); self.w.add(F + "/2025/09/spaet.txt", json.dumps(dict(d, title="Spaet")).encode()); t[0] += 600; sweep()  # Drive kennt die Datei erst spaeter
        self.assertEqual(len([x for x in self.paths() if x.startswith("2026/Rechnungen/")]), 2)
        t[0] += 7300; sweep(); self.assertEqual(sweep(), []); e.changed_on_disk(None); t[0] += 1; self.assertGreater(len(sweep()), 40)
        t[0] += 7300; sweep(); self.assertEqual(sweep(), []); e.rescan(); self.assertGreater(len(sweep()), 40)
        e.watch_ok = False; listed.clear(); e.sweep(); self.assertGreater(len(listed), 40)

    def test_drive_down_retries_after_two_minutes(self):
        e = self.e; e.watch_folders = lambda: None; waits = []
        def sweep(): raise DriveError("weg", down=True)
        class Stop:
            def set(self): pass
            def clear(self): pass
            def wait(self, s):
                waits.append(s)
                if len(waits) > 1: raise SystemExit
        e.sweep, e.wake = sweep, Stop()
        with self.assertRaises(SystemExit): e.run()
        self.assertTrue(110 < waits[1] <= 120, waits)


def iban(n, bank="37040044"):
    """Erfundene IBAN mit gueltiger Pruefziffer."""
    b = bank + "%010d" % n
    return "DE%02d%s" % (98 - int(b + "131400") % 97, b)


def bank_pdf(*pages, **kw):
    """Kontoauszug mit Text. Eine leere Seite bleibt ohne Text."""
    return doctext.add_text_layer(scan(len(pages)), {i: p for i, p in enumerate(pages) if p})


class SpendingTest(unittest.TestCase):
    setUp, new, tearDown, read = T.setUp, T.new, T.tearDown, T.read
    A, B = iban(11111111), iban(22222222)

    def on(self): self.cfg.update(spending=True)

    def month(self, m, rows, own=None, opening=1000.0, closing=None, **k):
        """Auszug eines Monats. rows: (Tag, Name, Betrag, Kategorie[, Gegenkonto])."""
        end = opening + sum(r[2] for r in rows) if closing is None else closing
        head = dict(dict(Bank="Musterbank", Von=m + "-01", Bis=m + "-28", Alt="%.2f" % opening, Neu="%.2f" % end), **k)
        own = own or self.A
        lines = ["Kontoauszug", "Konto: " + " ".join(own[i:i + 4] for i in range(0, len(own), 4))] + ["%s: %s" % x for x in head.items()]
        return bank_pdf("\n".join(lines + ["%s-%02d;%s;Zweck;%.2f;%s;%s" % (m, r[0], r[1], r[2], r[3], r[4] if len(r) > 4 else "-") for r in rows]))

    def put(self, name, data): i = self.w.add(R + "/Bank/" + name, data); self.scan(); self.st.put(i, data={}); return i  # wie alter Bestand, den Haiku nie gelesen hat

    def scan(self): self.e.rescan(); self.e.sweep(); self.read()

    def ask(self, q="Wofür gebe ich mein Geld aus?", last=None):
        r = self.e.answer(q, last)
        if r.get("spending"): return r["spending"]
        j = self.e.spending.jobs[r["job"]]; j["thread"].join(20); self.assertIsNone(j["error"]); return j["result"]

    def sent(self): return [b for b in self.w.haiku if "bookings" in b["output_config"]["format"]["schema"]["properties"]]

    def cats(self, r): return [(x["name"], x["euro"]) for x in r["rows"]]

    def test_categories(self):
        self.put("Kontoauszug 2026-11.pdf", self.month("2026-11", [(3, "Markthalle", -60.1, "Lebensmittel"), (4, "Vermieter", -800, "Wohnen"), (5, "Markthalle", -39.9, "Lebensmittel"), (6, "Laden", -100, "Einkauf"),
            (9, "Laden", 30, "Einkauf"), (10, "Firma", 2000, "Eingang"), (11, "Depot", -100, "Sparen"), (12, "Kiosk", -0.1, "Sonstiges"), (13, "Kiosk", -0.2, "Sonstiges")]))
        r = self.e.answer("Wofür gebe ich mein Geld aus?"); self.assertTrue(r["hint"]); self.assertNotIn("job", r); self.assertEqual(self.sent(), []); lead = "nimm Kontoauszuege"; self.assertNotIn(lead, str(self.w.haiku))  # Schalter aus
        self.on(); r = self.ask(); self.assertEqual(self.cats(r), [("Wohnen", 800), ("Lebensmittel", 100), ("Einkauf", 70), ("Sonstiges", 0.3)])
        self.assertEqual((r["total"], r["saving"]["euro"], r["notes"][:1], [s["ok"] for s in r["sources"]]), (970.3, 100, [r["notes"][0]], [True])); self.assertIn("Es fehlen Auszüge für", r["notes"][0])
        self.assertEqual([i["payee"] for i in r["rows"][1]["items"]], ["Markthalle", "Markthalle"]); self.assertEqual(r["rows"][1]["items"][0]["euro"], 60.1); self.assertEqual(r["rows"][0]["share"], 82.4)
        text = json.dumps(self.w.haiku, ensure_ascii=False); self.assertIn("[Konto 1, endet auf %s]" % self.A[-4:], text); self.assertNotIn(self.A[4:12], text.replace(" ", ""))
        raw = b"".join(p.read_bytes() for p in Path(self.dir).glob("suche.db*")); st = json.dumps(self.e.index.q("SELECT data FROM statements")); self.assertNotIn(self.A, st); self.assertIn(b"Vermieter", raw)
        self.assertIn(lead, str(self.w.haiku))
        # Nachfrage: ohne Haiku, auch ohne Budget, mit dem Zeitraum der letzten Auswertung
        n = len(self.w.haiku); self.cfg.update(budget=0.0); s = self.ask("Was ist Sonstiges genau?", last=r); self.assertEqual(len(self.w.haiku), n)
        self.assertEqual([(p["payee"], p["count"], p["euro"], len(p["items"])) for p in s["rows"][0]["payees"]], [("Kiosk", 2, 0.3, 2)]); self.assertEqual((s["start"], len(s["rows"])), (r["start"], 1))
        self.cfg.update(budget=5.0); self.w.pick = "nichts"
        for q in ("Was hat die Haustür gekostet?", "Wie hoch waren meine Gesundheitskosten 2024?", "Was war Sonstiges im Oktober?"): self.assertNotIn("spending", self.e.answer(q, r)); self.assertNotIn("job", self.e.answer(q, r))
        self.assertNotIn("Vermieter", str(self.st.q("SELECT text FROM log")) + "".join(l["text"] for l in self.st.q("SELECT text FROM log")))

    def test_period_and_gaps(self):
        for m in ("2026-08", "2026-09", "2026-11"): self.put("Kontoauszug %s.pdf" % m, self.month(m, [(3, "Markthalle " + m, -10, "Lebensmittel")]))
        self.put("Kontoauszug 2023-01.pdf", self.month("2023-01", [(3, "Alt", -10, "Auto")])); self.on()
        self.w.period = dict(start="2026-11-01", end="2026-11-30"); r = self.ask(); self.assertEqual(r["total"], 10); self.assertEqual(r["notes"], []); self.assertEqual(len(self.sent()), 1)
        self.w.period = dict(start="2026-08-01", end="2026-11-30"); r = self.ask(); self.assertEqual(r["total"], 30); self.assertEqual(len(r["notes"]), 1); self.assertIn("Oktober 2026.", r["notes"][0])
        self.w.period = {}; r = self.ask(); self.assertEqual((r["total"], r["start"], r["end"]), (30, "2025-11-29", "2026-11-28")); self.assertEqual(len(self.sent()), 3)  # 2023 bleibt ungelesen
        self.w.period = dict(start="2020-01-01", end="2020-12-31"); r = self.ask(); self.assertEqual((r["rows"], r["sources"]), ([], []))
        self.w.period = dict(start="2026-08-01", end="2026-11-30", category="Auto"); self.assertEqual(self.ask("Wofür gebe ich beim Auto Geld aus?")["rows"], [])

    def test_undated_are_dated_locally(self):
        self.put("Kontoauszug alt.pdf", self.month("2019-03", [(3, "Alt", -10, "Auto")])); self.put("Kontoauszug neu.pdf", self.month("2026-11", [(3, "Neu", -10, "Auto")])); self.on()
        self.w.period = dict(start="2026-11-01", end="2026-11-30"); self.assertEqual(self.ask()["total"], 10); self.assertEqual(len(self.sent()), 1)

    def test_paid_once(self):
        i = self.put("Kontoauszug 2026-11.pdf", self.month("2026-11", [(3, "Markthalle", -10, "Lebensmittel")])); self.on(); self.ask(); self.assertEqual(len(self.sent()), 1)
        self.ask(); self.w.items[i]["name"] = "Auszug.pdf"; self.scan(); self.assertEqual(self.ask()["total"], 10); self.assertEqual(self.ask()["sources"][0]["name"], "Auszug.pdf")
        it = self.w.items.pop(i); j = self.w.nid(); self.w.items[j] = dict(it, name="Kontoauszug neu 2026-11.pdf")  # neue ID
        keep, engine.GONE = engine.GONE, 0
        try: self.scan(); self.scan()
        finally: engine.GONE = keep
        self.new(); self.scan(); self.assertEqual(self.ask()["total"], 10); self.assertEqual(len(self.sent()), 1); self.assertEqual(list(self.e.index.links()), [j])
        # Datei weg: Buchungen weg
        self.w.items.pop(j); engine.GONE = 0
        try: self.scan(); self.scan()
        finally: engine.GONE = keep
        self.assertEqual(self.e.index.q("SELECT * FROM statements"), []); self.assertEqual(self.e.index.links(), {})

    def test_long_statement_resumes(self):
        rows = [(1 + n % 28, "Laden %d" % n, -1, "Einkauf") for n in range(700)]
        self.put("Kontoauszug 2026-11.pdf", self.month("2026-11", rows)); self.on(); self.w.haiku_down = {"Laden 300;": 529}
        r = self.ask(); n = len(self.sent()); self.assertGreater(n, 0); self.assertEqual(r["problems"][0]["name"], "Kontoauszug 2026-11.pdf"); self.assertIn("nicht vollständig", " ".join(r["notes"]))
        self.new(); r = self.ask(); self.assertEqual((r["total"], r["problems"], [s["ok"] for s in r["sources"]]), (700, [], [True])); self.assertGreater(len(self.sent()), n)
        firsts = [b["messages"][0]["content"][0]["text"] for b in self.sent()]; self.assertEqual(len(firsts), len(set(firsts)))  # kein Teil doppelt

    def test_unusable_answer_and_balance(self):
        self.put("Kontoauszug 2026-11.pdf", self.month("2026-11", [(3, "Markthalle", -10, "Lebensmittel")], closing=940.0)); self.on()
        r = self.ask(); self.assertIn("50,00 €", " ".join(r["notes"])); self.assertFalse(r["sources"][0]["ok"])
        keep, fake.statement = fake.statement, lambda w, c: "kein Objekt"
        self.put("Kontoauszug 2026-10.pdf", self.month("2026-10", [(3, "Markthalle", -10, "Lebensmittel")]))
        ask, haiku.Haiku._ask = haiku.Haiku._ask, lambda s, *a: (ask(s, *a), exec("raise X('unbrauchbar', True)", dict(X=haiku.HaikuBad)))[0] if a[1] is haiku.STATEMENT else ask(s, *a)
        try: r = self.ask()
        finally: haiku.Haiku._ask, fake.statement = ask, keep
        self.assertIn("„Kontoauszug 2026-10.pdf“ ist nicht vollständig gelesen.", r["notes"]); n = len(self.sent()); self.ask(); self.assertEqual(len(self.sent()), n)

    def test_budget_in_between(self):
        for m in ("2026-09", "2026-10", "2026-11"): self.put("Kontoauszug %s.pdf" % m, self.month(m, [(3, "Markthalle", -10, "Lebensmittel")]))
        self.on(); add, n = self.st.add_cost, []
        self.st.add_cost = lambda usd: (n.append(1), add(9 if len(n) == 2 else usd))
        r = self.ask(); self.assertEqual(r["total"], 10); self.assertEqual([p["name"][-11:-4] for p in r["problems"]], ["2026-10", "2026-09"]); self.assertIn("Monatsbudget", r["problems"][0]["why"])

    def test_two_questions(self):
        self.put("Kontoauszug 2026-11.pdf", self.month("2026-11", [(3, "Markthalle", -10, "Lebensmittel")])); self.on()
        jobs = [self.e.answer("Meine Ausgaben")["job"] for _ in range(2)]
        for j in jobs: self.e.spending.jobs[j]["thread"].join(20); self.assertEqual(self.e.spending.jobs[j]["result"]["total"], 10)
        self.assertEqual(len(self.sent()), 1)

    def test_nothing_twice(self):
        same = [(3, "Bäcker", -5, "Lebensmittel"), (3, "Bäcker", -5, "Lebensmittel")]
        self.put("Kontoauszug 2026-11.pdf", self.month("2026-11", same)); self.put("Kontoauszug Quartal 2026-12.pdf", self.month("2026-11", same + [(9, "Bäcker", -5, "Lebensmittel")], Von="2026-10-01", Bis="2026-12-28"))
        self.on(); self.assertEqual(self.ask()["total"], 15)
        twin = iban(11111111, "50010517"); self.assertEqual(twin[-4:], self.A[-4:])
        self.put("Kontoauszug zwei 2026-11.pdf", self.month("2026-11", same, own=twin)); self.assertEqual(self.ask()["total"], 25)

    def test_own_accounts(self):
        S = iban(33333333)
        self.put("Kontoauszug A 2026-11.pdf", self.month("2026-11", [(3, "Max", -200, "Sonstiges", self.B), (4, "Max", -70, "Sonstiges", S), (5, "Fremd", -1, "Sonstiges", iban(44444444))]))
        self.on(); self.assertEqual(self.ask()["total"], 271)
        self.put("Kontoauszug B 2026-11.pdf", self.month("2026-11", [(3, "Max", 200, "Eingang", self.A), (5, "Kino", -9, "Freizeit")], own=self.B))
        self.put("Kontoauszug S 2026-11.pdf", self.month("2026-11", [(4, "Max", 70, "Sparen", self.A)], own=S, Art="Sparkonto"))
        r = self.ask(); self.assertEqual((r["total"], r["saving"]["euro"]), (10, 70)); self.assertEqual(len(self.sent()), 3)
        self.assertEqual((r["moved"]["euro"], r["moved"]["share"], [i["payee"] for i in r["moved"]["items"]]), (200, None, ["Max"])); self.assertNotIn("Umbuchungen über", " ".join(r["notes"]))

    def test_transfers_are_shown(self):  # ohne IBAN im Auszug
        self.put("Kontoauszug A 2026-11.pdf", self.month("2026-11", [(3, "Max", -600, "Umbuchung"), (4, "Max", -70, "Umbuchung"), (5, "Kino", -9, "Freizeit")])); self.on(); r = self.ask()
        self.assertEqual((r["total"], r["moved"]["euro"], len(r["moved"]["items"])), (9, 670, 2)); self.assertIn("Umbuchungen über 670,00 €", " ".join(r["notes"])); self.assertIsNone(self.ask("Was ist Freizeit genau?", last=r)["moved"])
        self.put("Kontoauszug B 2026-11.pdf", self.month("2026-11", [(4, "Max", 600, "Umbuchung")], own=self.B)); r = self.ask(); self.assertEqual(r["moved"]["euro"], 670); self.assertIn("Umbuchungen über 70,00 €", " ".join(r["notes"]))

    def test_transfers_without_statement(self):
        D, s = datetime.date, spending
        def st(mark, *rows, a="2026-11-01", b="2026-11-30", name=""):
            return dict(s.blank(1, "k"), kind="Girokonto", mark=mark, start=a, end=b, done=1, ref=dict(id=name or mark, name=name or mark), items=[dict(d=d, who=who, what="", c=c * 100, cat=cat, to=to) for d, who, c, cat, to in rows])
        def left(*x): return [n.split(" €")[0].split()[-1] for n in s.evaluate(list(x), D(2026, 11, 1), D(2026, 11, 30))["notes"] if n.startswith("Umbuchungen")]
        out = lambda day, who="Max", to="": ("2026-11-%02d" % day, who, -600, "Umbuchung", to)
        got = lambda day, who="Max", cat="Umbuchung": ("2026-11-%02d" % day, who, 600, cat, "")
        self.assertEqual(left(st("a", out(3), out(5, "Tom")), st("b", got(3))), ["600,00"])  # ein Eingang deckt nur einen Abgang
        self.assertEqual(left(st("a", out(3)), st("b", got(5, "Mieter", "Eingang"))), ["600,00"])
        self.assertEqual(left(st("a", out(3)), st("b", got(5, "Max", "Eingang"))), [])
        self.assertEqual(left(st("", out(3), name="x"), st("", got(3), name="y")), [])
        self.assertEqual(left(st("a", out(3, to="a"))), ["600,00"])
        self.assertEqual(left(st("a", out(3, to="b")), st("b", ("2026-01-05", "Kino", -9, "Freizeit", ""), a="2026-01-01", b="2026-01-31")), ["600,00"])
        self.assertEqual(left(st("a", out(3, to="b")), st("b", ("2026-11-05", "Kino", -9, "Freizeit", ""))), [])

    def test_long_numbers_are_shortened(self):
        for text, want in (("DE12-3456-7890-1234-5678-90", "DE…7890"), ("DE12.3456.7890.1234", "DE…1234"), ("DE12  3456\xa07890 1234", "DE…1234"), ("4111-1111-1111-1112", "…1112"),
                           ("Kto 1234567890 03.11.2026", "Kto …7890 03.11.2026"), ("Miete 2026-11-03", "Miete 2026-11-03"), ("VISA Debit 03.11.26 14:32", "VISA Debit 03.11.26 14:32"), ("1234567890 03.11.26", "…7890 03.11.26"), ("12.11.26.7890.1234", "…1234"), ("45.29.04.21", "…0421"), ("1234567.01.02.26", "…0226"), ("2060-21-21-47-65-84-4", "…5844"), ("03.11.26-04.11.26", "03.11.26-04.11.26"), ("Rg. 11918 - 262548", "Rg. 11918 - 262548")):
            st = spending.blank(1, "k")
            spending.take(st, dict(kind="Girokonto", account=0, account_text="", bank="", start="", end="", opening="", closing="", bookings=[dict(date="2026-10-01", payee=text, purpose="", euro=-1, category="Sonstiges", account=0)]), [], b"k" * 32, "u")
            self.assertEqual(st["items"][0]["who"], want)

    def test_credit_card(self):
        self.put("Kontoauszug 2026-12.pdf", self.month("2026-12", [(3, "Kartenbank", -80, "Kreditkarte"), (4, "Markthalle", -10, "Lebensmittel")])); self.on()
        r = self.ask(); self.assertEqual(self.cats(r), [("Sonstiges", 80), ("Lebensmittel", 10)]); self.assertIn("80,00 €", r["notes"][0])
        self.put("Kreditkarte 2026-11.pdf", self.month("2026-11", [(3, "Kino", -30, "Freizeit"), (4, "Hotel", -50, "Urlaub"), (5, "Ausgleich", 40, "Umbuchung")], opening=-40, Art="Kreditkarte", own="4111111111111111"))
        r = self.ask(); self.assertEqual(self.cats(r), [("Urlaub", 50), ("Freizeit", 30), ("Lebensmittel", 10)]); self.assertNotIn("4111", str(self.w.haiku)); self.assertFalse([n for n in r["notes"] if "Abrechnung" in n or "Umbuchungen" in n])
        self.assertEqual((r["moved"]["euro"], [i["payee"] for i in r["moved"]["items"]]), (80, ["Kartenbank"]))
        # fehlt sie, zaehlt die naechste Abbuchung wieder
        self.put("Kontoauszug 2027-01.pdf", self.month("2027-01", [(20, "Kartenbank", -33, "Kreditkarte")])); self.w.period = dict(start="2026-11-01", end="2027-01-31"); self.assertEqual(self.ask()["total"], 123)

    def test_unsure_documents(self):
        self.put("Kreditkarte Vertrag 2026-11.pdf", bank_pdf("Vertrag über eine Karte. " * 8, "Geheime zweite Seite " * 8)); self.put("Umsätze 2026-11.pdf", bank_pdf("Kontoauszug " * 10, "2026-11-03;Markthalle;x;-10;Lebensmittel;-\n" + "Fußzeile der Bank " * 6)); self.on()
        r = self.ask(); self.assertEqual(r["total"], 10); self.assertNotIn("zweite Seite", json.dumps(self.w.haiku, ensure_ascii=False)); n = len(self.w.haiku); self.ask(); self.assertEqual(len(self.w.haiku), n + 1)
        self.assertIn("Kontonummer ist nicht erkennbar", " ".join(r["notes"]))

    def test_scans(self):
        i = self.put("Kontoauszug 2026-11.pdf", scan(20)); self.on(); r = self.ask(); self.assertEqual(self.sent(), []); self.assertIn("Scan", r["problems"][0]["why"])
        self.st.put(i, data=dict(facts=dict(doc_type="Kontoauszug", date="2026-11-28"))); b = lambda n: dict(date="2026-11-0%d" % n, payee="Markthalle", purpose="", euro=-1.0, category="Lebensmittel", account=0)
        self.w.scanned = [dict(account_text=self.A, opening="10,00", bookings=[b(1)]), dict(bookings=[b(2)]), dict(bookings=[b(3)])]
        r = self.ask(); self.assertEqual((r["total"], r["problems"]), (3, [])); self.assertEqual(len(self.sent()), 3); self.assertIn("5 Seiten ließen sich nicht lesen", " ".join(r["notes"]))
        st = self.e.spending.stored()[0]; self.assertEqual((st["last4"], len(st["mark"])), (self.A[-4:], 32))

    def test_kept_from_haiku(self):
        text = self.month("2026-11", [(3, "Markthalle", -10, "Lebensmittel")]); bad = bank_pdf("Kontoauszug\nPasswort: Xk9!mmQ2-tollz\n" + "Von: 2026-11-01\nBis: 2026-11-28\n2026-11-03;Kino;x;-7;Freizeit;-\n" + "Fußzeile der Bank " * 6)
        i = self.put("Kontoauszug 2026-11.pdf", text); b = self.put("Kontoauszug geheim 2026-11.pdf", bad); self.w.add(R + "/Privat/Kontoauszug 2026-11.pdf", text); self.scan(); self.on()
        r = self.ask(); self.assertEqual((r["total"], [h["id"] for h in r["held"]], len(self.sent())), (10, [b], 1)); self.assertNotIn("mmQ2", str(self.w.haiku) + str(r))
        self.e.allow(b); self.scan(); self.assertEqual(self.ask()["total"], 17)
        # nach dem Einlesen geaendert: geprueft wird, was wirklich hinausgeht
        c = self.put("Kontoauszug 2026-10.pdf", self.month("2026-10", [(3, "Markthalle", -10, "Lebensmittel")])); self.w.items[c]["data"] = bad.replace(b"Kino", b"Bino"); n = len(self.sent())
        r = self.ask(); self.assertEqual((len(self.sent()), [h["id"] for h in r["held"]]), (n, [c])); self.e.allow(c); self.scan(); self.assertEqual(self.ask()["total"], 24); n = len(self.sent())
        # Ordner ausgenommen: sofort raus, nach der Pruefung geloescht
        self.cfg.update(exclude=["Bank"]); r = self.e.spending.result(None, None, None); self.assertEqual(r["rows"], []); self.scan(); self.assertEqual(self.e.index.q("SELECT * FROM statements"), []); self.assertEqual(len(self.sent()), n)

    def test_full_numbers_never_leave(self):
        from ki_ablage import spending as s
        spaced = " ".join(self.A[i:i + 4] for i in range(0, len(self.A), 4))
        for n in (self.A, spaced, self.A[:2] + " " + self.A[2:], spaced.replace(" ", "-"), spaced.replace(" ", "   "), "378282246310005", "3782 822463 10005", "4111\xa01111\xa01111\xa01111", "4111.1111.1111.1111", "4111 1111\n1111 1111"):
            out, full = s.mask("Konto %s Ende" % n); self.assertEqual((len(full), out), (1, "Konto [Konto 1, endet auf %s] Ende" % re.sub(r"\W", "", n)[-4:]), n)
        self.put("Kontoauszug 2026-11.pdf", self.month("2026-11", [(3, "Markthalle", -10, "Lebensmittel")])); self.on(); self.e.answer("Meine Ausgaben laut Kontoauszug"); self.ask("Kontoauszug Ausgaben")
        self.assertTrue(self.w.haiku); self.assertNotIn(self.A, re.sub(r"\s", "", json.dumps(self.w.haiku, ensure_ascii=False)))
        # Scan: was Haiku abliest, wird gekuerzt gespeichert
        i = self.put("Kontoauszug 2026-10.pdf", scan(1)); self.st.put(i, data=dict(facts=dict(doc_type="Kontoauszug", date="2026-10-28")))
        self.w.scanned = [dict(account_text=self.A, bookings=[dict(date="am " + self.A, payee="An " + spaced, purpose=self.B, euro=-1.0, category="Sonstiges", account=0)])]
        self.ask(); st = json.dumps(self.e.index.q("SELECT data FROM statements")); self.assertIn("An [Konto 1", st)
        for n in (self.A, spaced, self.B): self.assertNotIn(n, st)
        st = s.blank(1, "k"); s.take(st, dict(kind="Girokonto", account=0, account_text="", bank="", start="", end="", opening="", closing="", bookings=[dict(date="2026-10-01", payee="Kto 1234567890 BLZ 370 400 44", purpose="DE12 3456 7890 1234 5678 90 am 03.11.2026", euro=-1, category="Sonstiges", account=0)]), [], b"k" * 32, "u")
        self.assertEqual((st["items"][0]["who"], st["items"][0]["what"]), ("Kto …7890 BLZ …0044", "DE…7890 am 03.11.2026"))

    def test_scan_with_password_text(self):
        i = self.put("Kontoauszug 2026-11.pdf", scan(1)); self.st.put(i, data=dict(facts=dict(doc_type="Kontoauszug", date="2026-11-28"))); self.on(); self.w.items[i]["data"] = bank_pdf("Passwort: Xk9!mmQ2-tollz")  # nach dem Einlesen ausgetauscht
        self.w.scanned = [dict(bookings=[])]; r = self.ask(); self.assertEqual(([h["id"] for h in r["held"]], self.sent()), ([i], []))

    def test_deleted_from_disk(self):
        self.put("Kontoauszug 2026-11.pdf", self.month("2026-11", [(3, "Zirkuskasse", -10, "Freizeit")])); self.on(); self.ask()
        raw = lambda: b"".join(p.read_bytes() for p in Path(self.dir).glob("suche.db*")); self.assertIn(b"Zirkuskasse", raw())
        self.cfg.update(exclude=["Bank"]); self.scan(); self.assertNotIn(b"Zirkuskasse", raw())

    def test_only_one_root(self):
        O = "/mydrive/Zweites"; self.put("Kontoauszug 2026-11.pdf", self.month("2026-11", [(3, "Markthalle", -10, "Lebensmittel")])); self.w.add(O + "/Bank/Alt.txt", b"Markthalle")
        self.cfg.update(roots=self.cfg["roots"] + [dict(self.cfg["roots"][0], path=O)]); self.scan(); self.on()
        self.assertEqual({h["name"] for h in self.e.find("Markthalle")}, {"Kontoauszug 2026-11.pdf", "Alt.txt"}); self.assertEqual([h["name"] for h in self.e.find("Markthalle", O)], ["Alt.txt"])
        n = len(self.w.haiku); j = self.e.answer("Meine Ausgaben", None, O)["job"]; job = self.e.spending.jobs[j]; job["thread"].join(20); self.assertEqual((job["error"], job["result"]["sources"], self.sent()), (None, [], []))
        self.assertNotIn("Kontoauszug 2026-11", json.dumps(self.w.haiku[n:], ensure_ascii=False)); r = self.ask(); self.assertEqual(r["total"], 10); self.assertNotIn("spending", self.e.answer("Was ist Lebensmittel genau?", r, O)); self.assertIn("spending", self.e.answer("Was ist Lebensmittel genau?", r)); self.assertNotIn("spending", self.e.answer("Was ist Lebensmittel genau?", r, R))

    def test_review_cases(self):
        from ki_ablage import spending as s
        for q in ("Was ist Sonstiges genau?", "Und Auto?", "Sonstiges", "Was steckt in Lebensmittel?"): self.assertTrue(s.follow_up(q), q)
        for q in ("Zeig mir den Kaufvertrag vom Haus", "Wo ist der Schlüssel vom Auto?", "Was ist mit der Rechnung vom Auto?", "Wo ist der Kaufvertrag vom Haus?", "Welche Versicherungen habe ich?", "Wann muss das Auto zum TÜV?"): self.assertIsNone(s.follow_up(q), q)
        # fremdes Dokument mit neuerem Datum verschiebt das Jahr nicht
        self.put("Kontoauszug 2024-11.pdf", self.month("2024-11", [(3, "Markthalle", -10, "Lebensmittel")])); self.put("Kreditkarte Vertrag 2026-11.pdf", bank_pdf("Vertrag über eine Karte. " * 8, "Seite zwei " * 12)); self.on()
        self.assertEqual(self.ask()["total"], 10); self.assertEqual(self.ask()["end"], "2024-11-28")
        # Grenztag: andere Empfaenger sind andere Buchungen, Kartenzahlung ohne passende Abrechnung wird genannt
        self.put("Umsätze a 2026-11.pdf", self.month("2026-11", [(15, "Bäcker", -5, "Lebensmittel")], Bis="2026-11-15")); self.put("Umsätze b 2026-11.pdf", self.month("2026-11", [(15, "Kiosk", -5, "Sonstiges")], Von="2026-11-15"))
        self.w.period = dict(start="2026-11-01", end="2026-11-30"); self.assertEqual(self.ask()["total"], 10)
        self.put("Kreditkarte 2026-10.pdf", self.month("2026-10", [(3, "Kino", -30, "Freizeit")], Art="Kreditkarte", own="4111111111111111")); self.put("Kontoauszug 2026-12.pdf", self.month("2026-12", [(3, "Kartenbank", -500, "Kreditkarte")]))
        self.w.period = dict(start="2026-10-01", end="2026-12-31"); r = self.ask(); self.assertEqual(r["total"], 540); self.assertIn("500,00 €", " ".join(r["notes"]))

    def test_card_payments(self):
        card = "4111111111111111"
        self.put("Kreditkarte 2026-10.pdf", self.month("2026-10", [(3, "Hotel", -500, "Urlaub")], opening=0, Art="Kreditkarte", own=card))
        self.put("Kontoauszug 2026-11.pdf", self.month("2026-11", [(3, "Kartenbank", -100, "Kreditkarte"), (9, "Kartenbank", -200, "Kreditkarte")])); self.on(); self.w.period = dict(start="2026-10-01", end="2026-11-30")
        r = self.ask(); self.assertEqual(self.cats(r), [("Urlaub", 500)]); self.assertEqual(len([n for n in r["notes"] if "passt im Betrag nicht" in n]), 2)

    def test_card_vague(self):
        from ki_ablage import spending as s
        st = lambda kind, mark, end, items, closing: dict(s.blank(1, "k"), kind=kind, mark=mark, start=end[:8] + "01", end=end, items=items, opening=0, closing=closing, done=1, ref=dict(id=mark, name=mark))
        i = lambda d, who, c, cat: dict(d=d, who=who, what="", c=c, cat=cat, to="")
        giro = st("Girokonto", "g", "2026-11-30", [i("2026-11-03", "Kartenbank", -50000, "Kreditkarte")], -50000); D = [__import__("datetime").date(2026, m, 1) for m in (10, 12)]
        r = lambda closing: s.evaluate([giro, st("Kreditkarte", "k", "2026-10-31", [i("2026-10-03", "Hotel", -45000, "Urlaub")], closing)], *D)
        self.assertEqual(r(None)["total"], 450); self.assertIn("passt im Betrag nicht", " ".join(r(None)["notes"])); self.assertEqual(r(-45000)["total"], 950)
        # dieselbe Abrechnung zweimal: Sie deckt trotzdem nur eine Zahlung
        two = st("Girokonto", "g", "2026-12-31", [i("2026-11-03", "Kartenbank", -50000, "Kreditkarte"), i("2026-12-01", "Kartenbank", -50000, "Kreditkarte")], -100000)
        bill = lambda n: dict(st("Kreditkarte", "k", "2026-10-31", [i("2026-10-03", "Hotel", -50000, "Urlaub")], -50000), ref=dict(id=n, name=n))
        self.assertEqual([s.evaluate([two] + [bill(n) for n in l], *D)["total"] for l in ("a", "ab")], [1000, 1000])
        # drei Auszuege am selben Grenztag
        x = lambda n, a, b, who: dict(st("Girokonto", "g", b, [i("2026-11-15", who, -500, "Einkauf")], None), start=a, ref=dict(id=n, name=n))
        self.assertEqual(s.evaluate([x("a", "2026-11-01", "2026-11-15", "Kiosk"), x("b", "2026-11-15", "2026-11-28", "Markt"), x("c", "2026-11-15", "2026-11-30", "Markt")], *D)["total"], 10)

    def test_future_date_in_text(self):
        for m in ("2026-08", "2026-10"): self.put("Kontoauszug %s.pdf" % m, self.month(m, [(3, "Laden", -10, "Einkauf")]))
        self.put("Kontoauszug neu.pdf", self.month("2026-11", [(3, "Laden", -10, "Einkauf")]).replace(b"Bis: 2026-11-28", b"Bis: 2026-11-28, Auftrag bis 31.12.2027")); self.on(); r = self.ask(); self.assertEqual(len(r["sources"]), 3); self.assertEqual(r["total"], 30)

    def test_excluded_while_open(self):
        i = self.put("Kontoauszug 2026-11.pdf", self.month("2026-11", [(3, "Laden", -10, "Einkauf")])); self.on(); self.ask()
        self.st.put(i, status="Offen"); self.e.plan_reading(R, []); self.assertEqual(len(self.e.index.links()), 1); self.cfg.update(exclude=["Bank"]); self.e.spending.settle(); self.assertEqual((self.e.index.links(), self.e.index.q("SELECT 1 FROM statements")), ({}, []))

    def test_stays_paid_while_open(self):
        i = self.put("Kontoauszug 2026-11.pdf", self.month("2026-11", [(3, "Markthalle", -10, "Lebensmittel")])); self.on(); self.ask()
        self.st.put(i, status="Offen"); self.e.plan_reading(R, []); self.assertEqual(len(self.e.index.q("SELECT 1 FROM statements")), 1)
        self.st.put(i, status="Einsortiert"); self.scan(); self.assertEqual(self.ask()["total"], 10); self.assertEqual(len(self.sent()), 1)

    def test_stops_when_switched_off(self):
        for m in ("2026-10", "2026-11"): self.put("Kontoauszug %s.pdf" % m, self.month(m, [(3, "Markthalle", -10, "Lebensmittel")]))
        self.on(); keep = fake.statement
        def off(w, c): self.cfg.update(spending=False); self.e.spending.clear(); return keep(w, c)
        fake.statement = off
        try: j = self.e.answer("Meine Ausgaben")["job"]; job = self.e.spending.jobs[j]; job["thread"].join(20)
        finally: fake.statement = keep
        self.assertIn("beendet", job["error"]); self.assertEqual(len(self.sent()), 1); self.assertEqual(self.e.index.q("SELECT * FROM statements"), []); self.assertGreater(self.e.index.count(), 0)

    def test_marks_and_lost_key(self):
        from ki_ablage import spending as s
        self.assertEqual(len({s.mark(k, u, self.A) for k in (b"a" * 32, b"b" * 32) for u in ("x", "y")}), 4)
        self.put("Kontoauszug 2026-11.pdf", self.month("2026-11", [(3, "Markthalle", -10, "Lebensmittel")])); self.on(); self.ask(); Path(self.cfg.key_file).unlink()
        self.assertEqual(self.e.spending.stored(), []); self.assertEqual(self.ask()["total"], 10); self.assertEqual(len(self.sent()), 2)

    def test_old_index_and_files(self):
        self.put("Alt.txt", b"Dachziegel"); self.e.index.put("weg", R, "3|1|x", "", ""); db = self.e.index.db
        db.execute("DROP TABLE links"); db.execute("DROP TABLE statements"); db.execute("PRAGMA user_version=0"); self.new(); self.assertEqual([n for n, in self.e.index.q("SELECT COUNT(*) FROM docs")], [1]); self.assertEqual(self.e.index.links(), {})
        self.assertEqual(self.e.find("Dachziegel")[0]["name"], "Alt.txt")

    def test_iban_is_no_code(self):
        from ki_ablage import guard, spending as s
        for x in ("Ihr Zugangscode %s K7QX92PL", "Zugangscode zum Konto %s: K7QX92PL", "Freischaltcode für Ihr Konto\nIBAN %s\nK7QX92PL"): self.assertTrue(guard.in_text(x % self.A), x)
        many = [iban(n * 7919) for n in range(1, 8)]; self.assertIsNone(guard.in_text("\n".join(many))); self.assertIsNone(guard.in_text("Notfallcodes und Konten\n" + "\n".join(" ".join(m[i:i + 4] for i in range(0, 22, 4)) for m in many)))
        broken = [m[:-1] + str((int(m[-1]) + 1) % 10) for m in many]; self.assertIn("Wiederherstellungscodes", guard.in_text("\n".join(broken)))
        self.assertIn("Passwort", guard.in_text("Passwort: Xk9!mmQ2-tollz\n" + many[0]))
        t, n = s.mask("IBAN: %s\nvon %s an %s, Karte 4111-1111-1111-1111, Ref 4111111111111112" % (many[0][:10] + "\n" + many[0][10:], many[1].lower(), many[0]))
        self.assertEqual(n, many[:2] + ["4111111111111111"]); self.assertEqual(t.count("[Konto 1,"), 2); self.assertIn("Ref 4111111111111112", t)

    def test_small_helpers(self):
        from ki_ablage import spending as s
        for t, c in (("1.234,56", 123456), ("-1234.56", -123456), ("1.234,56-", -123456), ("12", 1200), ("1.234", 123400), ("+3,5 EUR", 350), ("", None), ("Saldo", None), ("−7,00", -700)): self.assertEqual(s.cents(t), c, t)
        for q, c in (("Was ist Sonstiges genau?", "Sonstiges"), ("was steckt in Strom", "Strom, Heizung und Wasser"), ("Gesundheitskosten", None), ("Auto und Urlaub", None), ("Auto 2024", None), ("Auto letztes Jahr", None)): self.assertEqual(s.follow_up(q), c, q)
        page = "\n".join("%02d.11. Laden %d %s" % (1 + n % 28, n, "x" * 60) for n in range(400)); p = s.parts([page, "", "Ende"]); self.assertGreater(len(p), 2); self.assertEqual("".join(p).replace("\n", ""), (page + "Ende").replace("\n", "")); self.assertTrue(all(len(x) <= s.PART_CHARS + 1 for x in p))
        d = __import__("datetime").date; self.assertEqual(s.fit(d(2027, 12, 30), d(2026, 12, 1), d(2027, 1, 3)), d(2026, 12, 30))


class HubTest(unittest.TestCase):
    def setUp(self):
        self.w = fake.World(); self.port = fake.start(self.w); self.dir = tempfile.mkdtemp(); haiku.BASE = "http://127.0.0.1:%d" % self.port
        self.w.add("/mydrive/A"); self.admins = {"chef"}; hub.is_admin = web.is_admin = lambda u: u in self.admins

    def tearDown(self): shutil.rmtree(self.dir)

    def call(self, user, cmd, **b): return web.answer(self.app, dict(user=user, cmd=cmd, body=b))

    def cfg(self, *roots, active=True, **k):
        return dict(roots=[dict(path=r) for r in roots], exclude=[], budget=5, rename=True, text_layer=True, db_backup=True, active=active, **k)

    def test_users_are_separate(self):
        self.app = web.App(hub.Hub(self.dir, start=False)); self.app.hub.glob.update(dsm_port=self.port)
        self.assertTrue(self.call("anna", "state")["denied"]); self.assertIn("error", self.call("anna", "access", everyone=True, users=[]))
        self.assertEqual(self.call("chef", "access", everyone=False, users=["Anna"]), {})
        self.assertIsNone(self.call("anna", "state")["admin"]); self.assertIn("error", self.call("anna", "access", everyone=True, users=[]))
        self.assertIn("error", self.call("anna", "save", **self.cfg("/mydrive/A", api_key="sk-gut")))
        self.assertIn("error", self.call("anna", "password", password="falsch"))
        for u in ("anna", "chef"): self.assertEqual(self.call(u, "password", password="geheim"), {})
        self.assertEqual(self.call("anna", "save", **self.cfg("/mydrive/A", "/team-folders/T/x", api_key="sk-gut")), {})
        self.assertIn("anderer Benutzer", self.call("chef", "save", **self.cfg("/team-folders/T", api_key="sk-gut"))["error"])
        self.assertIn("API-Key", self.call("chef", "save", **self.cfg("/mydrive/A"))["error"])
        self.app.hub.area("anna").store.log("geheim von Anna")
        st = self.call("chef", "state"); self.assertEqual((st["log"], st["config"]["roots"], st["config"]["has_key"]), ([], [], False))
        self.assertNotIn("sk-gut", json.dumps(self.call("anna", "state")))
        again = hub.Hub(self.dir, start=False); self.assertEqual(len(again.areas), 2)
        self.call("chef", "access", everyone=False, users=[])
        a = self.app.hub.area("anna").cfg; self.assertEqual((a["password"], a["active"]), ("", False)); self.assertTrue(self.call("anna", "state")["denied"])

    def test_dsm_group(self):
        import grp, types
        G = lambda n, i: types.SimpleNamespace(gr_name=n, gr_gid=i, gr_mem=[]); groups = [G("users", 100), G("KI Ablage", 65540), G("Meine KI Ablage", 65541)]; member = {"anna": "100 65540", "bert": "100 65541", "carl": "100 165540"}
        def nam(n):
            for g in groups:
                if g.gr_name == n: return g
            raise KeyError(n)
        run = lambda c, **k: types.SimpleNamespace(stdout=member.get(c[-1], "").encode())
        for o, n, v in ((grp, "getgrnam", nam), (grp, "getgrall", lambda: groups), (hub, "subprocess", types.SimpleNamespace(run=run, SubprocessError=OSError))): self.addCleanup(setattr, o, n, getattr(o, n)); setattr(o, n, v)
        self.app = web.App(hub.Hub(self.dir, start=False)); h = self.app.hub; h.glob.update(dsm_port=self.port)
        self.assertEqual(self.call("chef", "people")["groups"], ["KI Ablage", "Meine KI Ablage"])
        self.assertIn("gibt es in DSM nicht", self.call("chef", "access", everyone=False, users=[], group="Fehlt")["error"]); self.assertEqual(h.glob["group"], "")
        self.assertFalse(h.allowed("anna")); self.assertEqual(self.call("chef", "access", everyone=False, users=["dora"], group=" ki ablage "), {})
        self.assertEqual([h.allowed(u) for u in ("anna", "bert", "carl", "dora", "eva", "chef")], [True, False, False, True, False, True])
        self.assertEqual(self.call("anna", "password", password="geheim"), {}); e = h.area("anna"); self.assertTrue(e.allowed())
        member["anna"] = "100"; self.assertFalse(e.allowed()); self.assertTrue(self.call("anna", "state")["denied"]); member["anna"] = "100 65540"; self.assertTrue(e.allowed()); self.assertEqual(e.cfg["password"], "geheim")
        del groups[1]; self.assertFalse(h.allowed("anna")); self.assertTrue(h.allowed("chef"))

    def test_removed_root_leaves_list(self):
        self.app = web.App(hub.Hub(self.dir, start=False)); self.app.hub.glob.update(dsm_port=self.port); self.w.add("/mydrive/B"); e = self.app.hub.area("chef")
        for p in ("A", "B"): self.w.add("/mydrive/%s/%s.txt" % (p, p), doc(provider="Muster " + p, subject="Strom"))
        self.call("chef", "password", password="geheim"); self.assertEqual(self.call("chef", "save", **self.cfg("/mydrive/A", "/mydrive/B", api_key="sk-gut")), {}); e.sweep()
        self.assertEqual(self.call("chef", "state")["total"], 2); before = self.w.tree(); e.store.learn("x", "/mydrive/B", "Haus", "user", {})
        with e.lock:  # die App arbeitet gerade
            self.assertEqual(self.call("chef", "save", **self.cfg("/mydrive/A")), {}); s = self.call("chef", "state")
            self.assertEqual((s["total"], len(s["recent"]), sum(s["counts"].values()), len(self.call("chef", "state", q="A.txt")["files"])), (1, 1, 1, 1))
        for _ in range(100):
            if not e.store.q("SELECT 1 FROM files WHERE root='/mydrive/B'"): break
            time.sleep(0.02)
        self.assertEqual((len(e.store.q("SELECT 1 FROM files")), len(e.store.q("SELECT 1 FROM roots")), len(e.store.examples("/mydrive/B"))), (1, 1, 1)); self.assertEqual(before, self.w.tree())
        self.call("chef", "save", **self.cfg("/mydrive/A", "/mydrive/B")); e.sweep(); self.assertEqual(self.call("chef", "state")["total"], 1); self.assertEqual(before, self.w.tree())
        self.assertEqual(self.call("chef", "save", **self.cfg(active=False)), {}); self.assertEqual(self.call("chef", "state")["total"], 0)

    def test_search_switch(self):
        self.app = web.App(hub.Hub(self.dir, start=False)); self.app.hub.glob.update(dsm_port=self.port, users=["Zoe"]); self.call("chef", "password", password="geheim")
        c = dict(self.cfg("/mydrive/A", api_key="sk-gut")); self.assertEqual(self.call("chef", "save", **c), {}); e = self.app.hub.area("chef"); e.index.put("1", "/mydrive/A", Engine.stamp(dict(mtime=1, name="Dach.txt")), "Dach", "Dachziegel")
        e.store.put("1", root="/mydrive/A", parent="/mydrive/A", name="Dach.txt", status="Einsortiert"); self.assertEqual(self.call("chef", "search", q="Dachziegel")["hits"][0]["name"], "Dach.txt")
        self.assertEqual(self.call("chef", "state")["search"]["read"], 1); self.assertEqual(self.call("Zoe", "search", q="Dachziegel").get("hits", []), [])
        self.call("chef", "save", **dict(c, search=False)); self.assertEqual(e.index.count(), 0); self.assertIn("ausgeschaltet", self.call("chef", "search", q="Dach")["error"])

    def test_spending_switch(self):
        self.app = web.App(hub.Hub(self.dir, start=False)); self.app.hub.glob.update(dsm_port=self.port, users=["Zoe"]); self.call("chef", "password", password="geheim")
        c = self.cfg("/mydrive/A", api_key="sk-gut"); self.call("chef", "save", **c); state = lambda: self.call("chef", "state")["config"]["spending"]; e = self.app.hub.area("chef"); self.assertFalse(state())
        self.call("chef", "save", **dict(c, spending=True, search=False)); self.assertFalse(state()); self.call("chef", "save", **dict(c, spending=True)); self.assertTrue(state()); self.assertFalse(self.app.hub.area("Zoe").spending.on())
        full = lambda: (e.index.link("1", "/mydrive/A", "s", "p"), e.index.save_statement("p", {})); count = lambda: len(e.index.q("SELECT 1 FROM links UNION ALL SELECT 1 FROM statements"))
        full(); self.assertEqual(count(), 2); self.call("chef", "save", **c); self.assertEqual(count(), 0)
        # Speichern ohne Buchungen schreibt die Datei der Suche nicht neu
        seen = []; vac = lambda: [x for x in seen if "VACUUM" in x]; e.index.db.set_trace_callback(seen.append); self.assertNotIn("error", self.call("chef", "save", **c)); self.assertEqual(vac(), [])
        full(); self.assertNotIn("error", self.call("chef", "save", **c)); e.index.db.set_trace_callback(None); self.assertTrue(vac())
        full(); e.cfg.update(roots=[]); e.forget_roots(); self.assertEqual(count(), 0); full(); self.admins.clear(); self.app.hub.set_access(False, []); self.assertEqual(count(), 0)
        self.admins.add("chef"); self.assertIn("beendet", self.call("chef", "spending", job=9)["error"])

    def test_spending_of_others(self):
        self.app = web.App(hub.Hub(self.dir, start=False)); self.app.hub.glob.update(dsm_port=self.port, users=["Zoe"]); e = self.app.hub.area("chef")
        for u in ("chef", "Zoe"): self.app.hub.area(u).cfg.update(search=True, spending=True)
        e.cfg.update(roots=[dict(path="/mydrive/A")]); e.spending.jobs[1] = dict(id=1, total=1, done=1, waiting=False, result=dict(total=5), error=None)
        r = self.call("Zoe", "spending", job=1); self.assertIn("unterbrochen", r["error"]); self.assertNotIn("result", r)
        self.assertIn("Diesen Root-Ordner gibt es nicht mehr", self.call("Zoe", "search", q="Haus", root="/mydrive/A")["error"]); self.assertEqual(self.call("chef", "spending", job=1)["result"], dict(total=5))

    def test_people(self):
        import grp, pwd, types
        P = lambda n, i: types.SimpleNamespace(pw_name=n, pw_uid=i)
        for o, n, v in ((pwd, "getpwall", lambda: [P("root", 0), P("guest", 1025), P("Zoe", 1027), P("chef", 1026), P("KIAblage", 297536)]), (grp, "getgrnam", lambda n: types.SimpleNamespace(gr_mem=["chef"]))): self.addCleanup(setattr, o, n, getattr(o, n)); setattr(o, n, v)
        self.app = web.App(hub.Hub(self.dir, start=False)); self.assertEqual(self.call("chef", "people")["people"], [dict(name="chef", admin=True), dict(name="Zoe", admin=False)])
        self.call("chef", "access", everyone=False, users=["Zoe"]); self.assertIn("Administratoren", self.call("Zoe", "people")["error"])

    def test_lists_filter_and_limit(self):
        self.app = web.App(hub.Hub(self.dir, start=False)); st = self.app.hub.area("chef").store; self.app.hub.area("chef").cfg.update(roots=[dict(path="/r")])
        for i in range(250): st.put(str(i), root="/r", parent="/r/Haus", name="Rechnung_%d 100%%.pdf" % i, status="Inbox" if i % 5 == 0 else "Einsortiert"); st.log("Eintrag %d" % i, "fehler" if i % 5 == 0 else "info")
        st.put("k", root="/r", parent="/r", name="Rechnung Kopie", status="Steuerkopie")
        r = self.call("chef", "state"); self.assertEqual((len(r["files"]), r["total"], len(r["recent"]), len(r["log"]), r["log_total"]), (200, 250, 8, 200, 250))
        r = self.call("chef", "state", q="rechnung_24", status="Inbox", limit=3, log_q="Eintrag 24", level="fehler"); self.assertEqual((r["total"], r["log_total"], len(r["recent"])), (2, 2, 8))  # 240, 245
        self.assertEqual(self.call("chef", "state", q="0%.p")["total"], 250); self.assertEqual(self.call("chef", "state", q="R%1")["total"], 0); self.assertEqual(self.call("chef", "state", q="x' OR 1=1 --")["total"], 0)

    def test_migration(self):
        Config(self.dir + "/config.json").update(user="Chef", password="p", api_key="k", active=True, roots=[dict(path="/mydrive/A")], dsm_port=5)
        Store(self.dir + "/ki-ablage.db").log("alt")
        h = hub.Hub(self.dir, start=False); e = h.area("chef")
        self.assertEqual((e.cfg["api_key"], h.glob["dsm_port"], e.store.q("SELECT text FROM log")[0]["text"]), ("k", 5, "alt"))
        self.assertFalse(os.path.exists(self.dir + "/config.json"))


class SourceTest(unittest.TestCase):
    def test_counts(self):
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools")); import datetime, paketquelle as p
        rel = lambda day, *files: dict(published_at=day + "T10:00:00Z", assets=[dict(name=n, download_count=c) for n, c in files])
        self.assertEqual(p.counts([rel("2026-12-20", ("a.spk", 5), ("ANLEITUNG.md", 70)), rel("2026-01-01", ("b.spk", 3)), rel("2026-12-21")],
                                  datetime.datetime(2026, 12, 29)), dict(download_count=8, recent_download_count=5))


if __name__ == "__main__": unittest.main()
