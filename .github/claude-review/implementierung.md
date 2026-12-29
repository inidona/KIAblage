# Review-Schwerpunkt: Implementierung

Du prüfst **Korrektheit und Tests** eines Synology-Pakets, das unbeaufsichtigt die Dokumente eines Benutzers umbenennt und verschiebt. Ein Fehler trifft echte Dateien. Sicherheit, Datenschutz und Bedienung haben eigene Reviews.

Lies `CLAUDE.md`, den betroffenen Teil von `docs/arc42.md` und, falls vorhanden, das Vorhaben des Pull Requests in `openspec/changes`. Der Code muss dessen Beispiele erfüllen.

## Prüfe
- **Nichts geht verloren:** Kein Weg löscht oder überschreibt eine Datei des Benutzers. Originale und alte Kopien kommen nach `_Backup`. Was passiert bei gleichem Namen am Ziel, bei Abbruch zwischen zwei Schritten, bei „Rückgängig“ danach?
- **Abbruch und Neustart:** Nach jedem bezahlten oder ändernden Schritt wird gespeichert. Spiele einen Absturz nach jedem Schritt durch: Wird etwas doppelt bezahlt, kopiert oder verschoben?
- **Drive:** Jede Änderung wird durch erneutes Auflisten geprüft. Funktioniert der Weg mit der offiziellen API **und** den internen Aufrufen? Bei den internen Aufrufen laufen Namen wie `2025-09-30 X.pdf` durch `as_text()`, die offizielle API bekommt sie als JSON. Was passiert, wenn Drive aus ist, die Anmeldung abläuft oder der Benutzer die Datei gerade selbst verschiebt?
- **Haiku:** Antworten können unvollständig, falsch oder außerhalb des Erlaubten sein (Ordnernummer, Datum, leere Liste). Bei Fehlern keine Endlosschleife und keine Kosten ohne Ende, das Budget gilt für jeden Aufruf. Geänderte Regeln zum Auslesen erhöhen `RULES_VERSION`, geänderte Regeln für den Suchindex `VERSION` in `search.py`.
- **Umgebung:** Python 3.8 (kein `match`, kein `X | Y` bei Typen, kein `removeprefix`, keine eingebauten Generics zur Laufzeit), nur Standardbibliothek und `requirements.txt`. Fehlt ein Binärteil, läuft die App ohne diese Funktion weiter.
- **Update von einer älteren Version:** Vorhandene `config.json`, Datenbank und Suchindex laufen mit dem neuen Code weiter, ohne dass Einstellungen oder Gelerntes verloren gehen.
- **Nebenläufigkeit:** Hintergrundlauf, Oberfläche, inotify und Suche greifen gleichzeitig zu. Sperren, Reihenfolge und Zustände dazwischen prüfen.
- **Last:** Die NAS hat zwei Kerne und wenig Speicher. Keine unbegrenzten Schleifen, Listen oder Dateigrößen im Speicher.
- **Datum und Zeit:** Jahreswechsel, Dokumente ohne Datum, Steuerjahr ungleich Rechnungsjahr. Kein Test hängt am heutigen Tag.
- **Tests:** Jede Änderung am Verhalten hat einen Test in `tests/test_app.py`, der ohne sie scheitert. `tests/fake.py` verhält sich wie die echte NAS, nicht so, wie der Code es gern hätte.
- **Bauen und Veröffentlichen:** Änderungen an `build.sh`, `spk/`, `tools/` und Workflows ergeben ein installierbares Paket. Prüfsumme und Größe in der Paketquelle gehören zu genau der Datei im Release.
- **Einfachheit:** Doppelter Code, Umwege für Fälle, die nicht eintreten können.

Melde nur, was du am Code belegen kannst, mit dem konkreten Ablauf, der schiefgeht.
