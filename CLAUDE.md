# KIAblage

Natives Synology-Paket (DSM 7, `noarch`, ohne Docker), das Dokumente in Synology Drive mit Claude Haiku ausliest, umbenennt, labelt und einsortiert. Zielgerät ist eine DS923+.

## Arbeitsweise
- Antworten, Oberfläche, Protokolltexte und Commits auf Deutsch.
- Direkt auf `main` arbeiten ist erlaubt. Vor jedem Push müssen die Tests durchlaufen.
- Jede neue Version braucht eine höhere Nummer in `build.sh` (`0.4.1-0011` → `0.4.2-0012`), auch in `ANLEITUNG.md`. Ein Push auf `main` mit neuer Nummer erzeugt automatisch ein GitHub-Release.
- Keine echten Dokumentnamen, Firmen, Personen oder Zugangsdaten ins Repo. In Tests nur Erfundenes.
- Klar sagen, was nur im Nachbau und was auf einer echten NAS geprüft ist.

## Bauen und testen
```bash
pip download --no-deps --only-binary=:all: --require-hashes -r requirements.txt -d wheels
./build.sh "$PWD/wheels"
./tests/check_package.sh dist/*.spk
```
`tests/fake.py` bildet Drive und Haiku nach. Verhält sich die echte NAS anders, zuerst den Nachbau anpassen, bis ein Test scheitert, dann den Code ändern.

## Aufbau
- `src/ki_ablage/engine.py`: Ablauf pro Dokument, Ordnerwahl, Lernen, Rückgängig, Steuerkopien
- `drive.py`: inoffizielle Web-API von Drive · `haiku.py`: Anfragen an Haiku · `doctext.py`: PDF, Office, Textebene
- `store.py`: Einstellungen und SQLite · `watch.py`: inotify · `hub.py`: ein getrennter Bereich pro Benutzer
- `web.py`: Befehle der Oberfläche über den Unix-Socket `var/app.sock` · `ui.html`: die Seite
- `spk/ui/index.cgi`: Brücke zwischen DSM und Socket · `spk/ui/kiablage.js` und `config`: DSM-Fenster

## Regeln, die leicht kaputtgehen
- Python 3.8 und nur Standardbibliothek plus `pypdf` und `typing_extensions`, denn mehr gibt es auf DSM nicht.
- DSM liest Parameter als JSON: `2025-09-30 X.pdf` wird sonst zur Zahl 2025. Namen immer durch `as_text()` schicken.
- Jede Änderung in Drive durch erneutes Auflisten prüfen. Scheitert das Umbenennen, den alten Namen wiederherstellen.
- Nie löschen: Originale und alte Kopien kommen nach `_Backup`.
- Nach jedem bezahlten oder ändernden Schritt speichern, damit nach einem Abbruch nichts doppelt läuft.
- `index.cgi` antwortet immer mit HTTP 200, weil DSM Fehlerantworten durch eigene Seiten ersetzt. Den Benutzer bestimmt nur `authenticate.cgi`, nie der Browser.
- Das SynoToken holt der Browser über `/webman/login.cgi`, der Paketbenutzer darf diese Datei nicht ausführen.
- Labels gehören zum Drive-Konto. Darum meldet sich der Dienst mit dem einmal gespeicherten DSM-Passwort des Benutzers an.
- Ausgenommene Ordner dürfen nie an Haiku gehen.
- Gelernt wird nach Anbieter, Thema, Person und Kundennummer, nie nur nach Absender. Eine Abrechnungsstelle rechnet für viele Ärzte ab.

## Entscheidungen
- Ablage: `Jahr/Dokumentart/Thema`, Ärzte je ein eigener Ordner. Dateiname: Anbieter, Titel, Datum am Ende.
- Steuerkopie nach `JJJJ/Steuer`, JJJJ ist das Steuerjahr.
- Zurück in den Root-Ordner heißt neu einsortieren, außer nach „Rückgängig“. In einen anderen Ordner heißt lernen.
- Für später: Fotos aus Synology Photos, Fragen an die Dokumente im Chat mit Vektorsuche.
