# KIAblage

Natives Synology-Paket (DSM 7, `x86_64`, ohne Docker), das Dokumente in Synology Drive mit Claude Haiku ausliest, umbenennt, labelt und einsortiert. Zielgerät ist eine DS923+.

## Arbeitsweise
- Antworten, Oberfläche, Protokolltexte und Commits auf Deutsch.
- Immer über Pull Requests entwickeln, nie direkt auf `main` pushen: eigener Branch, Pull Request als Entwurf. Gemergt wird erst, wenn der Benutzer es sagt. Vor jedem Push müssen die Tests durchlaufen.
- Erst Review, dann Build: Das Claude-Review auf GitHub läuft nur im Entwurf, der Build erst ab „Ready for review“. Funde gesammelt beheben und einmal pushen. Auf „Ready“ erst, wenn Review und lokale Tests erledigt sind, danach den grünen Build abwarten.
- Vor jedem Push lokal gegenlesen lassen, außer bei einem reinen Merge von `main`: je Schwerpunkt aus `.github/claude-review/*.md` ein eigener Subagent, nur lesend, mit `git diff origin/main...HEAD`, vorher `git fetch origin main`. Welche Schwerpunkte betroffen sind, sagt `.github/scripts/claude-review-areas.sh origin/main HEAD`. Vor dem ersten Push und nach größerem Umbau alle betroffenen, nach einer kleinen Korrektur nur die passenden. Funde beheben, dann einmal pushen.
- Größere Vorhaben: erst Spec, dann Code. Neue Funktionen, neue Tabellen oder Schnittstellen und alles, was Datenschutz oder Kosten berührt, beginnen als OpenSpec-Vorhaben in `openspec/changes/<nr>-<name>`. Kein Code, bevor der Benutzer es freigegeben hat. Fehlerbehebungen, Texte und Kleines gehen ohne. Ablauf und Nummern: `openspec/specs/entwicklung/spec.md`.
- `openspec/specs` beschreibt, wie die App heute arbeitet, und ist die einzige Entwickler-Doku. Ändert sich Verhalten oder Aufbau, die passende Spec im selben Pull Request anpassen: bei einem Vorhaben durch das Archivieren, sonst direkt. Prüfen mit `npx @fission-ai/openspec@2 validate --specs`.
- Issues: Neue von anderen prüft Claude automatisch (`issue-pruefen.yml`), behoben wird nur, wenn der Besitzer `@claude` darunter schreibt (`issue-beheben.yml`). Für diese Läufe gilt anders als sonst: Einschätzungen in der Sprache des Issues, ein Entwurf darf trotz fehlgeschlagener Tests entstehen, die Testversion hängt am Lauf. Gesperrte Dateien (`LOCKED_…` in `.github/scripts/issues.py`) ändert nie ein Lauf aus einem Issue. Claude bekommt dort nie ein Token mit Schreibrecht und keine Shell.
- Testversionen (`.spk`) direkt im Chat bereitstellen, nicht über Release oder Paketquelle. Jede bekommt eine höhere Nummer als die vorige, sonst erkennt DSM sie nicht als Update.
- Jede neue Version braucht eine höhere Nummer in `build.sh` (`0.7.17-0047` → `0.7.18-0048`). Ein Merge auf `main` mit neuer Nummer erzeugt automatisch ein GitHub-Release und erneuert danach die Paketquelle auf GitHub Pages (`tools/paketquelle.py`). Jede neue Version geht damit an alle, die die Quelle eingetragen haben.
- Keine echten Dokumentnamen, Firmen, Personen oder Zugangsdaten ins Repo. In Tests nur Erfundenes.
- Die Anleitung für Benutzer steht in `README.md`, ohne Versionsnummer. Ändert sich die Bedienung, dort mitpflegen, Bilder in `docs/bilder` nur mit erfundenen Daten.
- Klar sagen, was nur im Nachbau und was auf einer echten NAS geprüft ist.

## Bauen und testen
```bash
pip download --no-deps --only-binary=:all: --require-hashes --python-version 3.8 --platform manylinux2014_x86_64 -r requirements.txt -d wheels
./build.sh "$PWD/wheels"
./tests/check_package.sh dist/*.spk
python3 tests/test_issues.py
```
`tests/fake.py` bildet Drive und Haiku nach. Verhält sich die echte NAS anders, zuerst den Nachbau anpassen, bis ein Test scheitert, dann den Code ändern.

## Aufbau
Ausführlich mit Diagrammen: `openspec/specs`, Einstieg `architektur/spec.md`.

- `src/ki_ablage/engine.py`: Ablauf pro Dokument, Ordnerwahl, Lernen, Rückgängig, Steuerkopien
- `drive.py`: Drive über die offizielle API (`/api/SynologyDrive/default/v3` bis `v1`, eigener Login), ersatzweise interne Aufrufe; `official()` übersetzt, die Tests laufen mit beiden · `haiku.py`: Anfragen an Haiku · `doctext.py`: PDF, Office, Textebene · `photo.py`: Foto oder Dokument · `search.py`: Suche nach Wörtern und Sinn, eigene Datei `suche.db` · `spending.py`: Ausgaben aus Kontoauszügen, Buchungen ebenfalls in `suche.db`
- `store.py`: Einstellungen und SQLite · `vault.py`: verschlüsselte Zugangsdaten · `watch.py`: inotify · `tree.py`: gemerkte Dateilisten · `hub.py`: ein getrennter Bereich pro Benutzer
- `web.py`: Befehle der Oberfläche über den Unix-Socket `var/app.sock` · `ui.html`: die Seite
- `spk/ui/index.cgi`: Brücke zwischen DSM und Socket · `spk/ui/kiablage.js` und `config`: DSM-Fenster
- `.github/claude-review/*.md`: Prüfaufträge je Schwerpunkt · `.github/scripts/claude-review-areas.sh`: welche Dateien zu welchem Schwerpunkt gehören, ein neuer Schwerpunkt braucht beides · `.github/scripts/issues.py`: was aus Issues und aus Claudes Antworten dazu veröffentlicht wird

## Regeln, die leicht kaputtgehen
- Python 3.8, Standardbibliothek und die Pakete aus `requirements.txt`. Mit Binärteil nur als `manylinux2014` für cp38, neuere laufen nicht auf jedem DSM 7. Fehlt so ein Teil, muss die App ohne Fotoerkennung weiterlaufen.
- Fotos prüft nur `photo.py` lokal. Klar normale Fotos gehen nie an Haiku und bleiben liegen. Im Zweifel (ab 30 %) entscheidet Haiku.
- DSM liest Parameter als JSON: `2025-09-30 X.pdf` wird sonst zur Zahl 2025. Namen immer durch `as_text()` schicken.
- Jede Änderung in Drive durch erneutes Auflisten prüfen. Scheitert das Umbenennen, den alten Namen wiederherstellen.
- Nie löschen: Originale und alte Kopien kommen nach `_Backup`, bei Fotoordnern mit anderem Ziel in das `_Backup` des Ziels.
- Nach jedem bezahlten oder ändernden Schritt speichern, damit nach einem Abbruch nichts doppelt läuft.
- `index.cgi` antwortet immer mit HTTP 200, weil DSM Fehlerantworten durch eigene Seiten ersetzt. Den Benutzer bestimmt nur `authenticate.cgi`, nie der Browser.
- Das SynoToken holt der Browser über `/webman/login.cgi`, der Paketbenutzer darf diese Datei nicht ausführen.
- Labels gehören zum Drive-Konto. Darum meldet sich der Dienst mit dem einmal gespeicherten DSM-Passwort des Benutzers an.
- Ausgenommene Ordner dürfen nie an Haiku gehen. Text mit Passwörtern oder Schlüsseln hält `guard.py` zurück, außer der Benutzer gibt ihn frei. Funde nie protokollieren.
- Gelernt wird nach Anbieter, Thema, Person und Kundennummer, nie nur nach Absender. Eine Abrechnungsstelle rechnet für viele Ärzte ab.

## Entscheidungen
- Ablage: `Jahr/Thema/Dokumentart` (Vorgabe) oder `Jahr/Dokumentart/Thema`, Ärzte je ein eigener Ordner. Dateiname: Anbieter, Titel, Datum am Ende.
- Auf Wunsch je Root-Ordner (`health`): Kopie von Arztrechnungen und Rezepten nach `JJJJ/Krankenkasse`, gleiche Technik wie die Steuerkopie.
- Steuerkopie nach `JJJJ/Steuer`, JJJJ ist das Steuerjahr. Handwerkerrechnungen zählen, Arztrechnungen nicht. Wer die Regeln zum Auslesen ändert, erhöht `RULES_VERSION`.
- Ein Root-Ordner kann sein Ziel in einem anderen Root-Ordner haben (gemeinsamer Fotoordner). Dann wandern nur klare Dokumente, alles andere bleibt unangetastet.
- `recursive` pro Root-Ordner: neue Dateien in Unterordnern mit einsortieren. Vorgabe: an bei anderem Ziel, sonst aus. Aus heißt: Unterordner bleiben unberührt, kein Prüfen, keine Labels, nur die Suche liest PDFs, Office- und Textdateien. Selbst Abgelegtes in `JJJJ/Steuer` und `JJJJ/Krankenkasse` bleibt bei Jahresstruktur ohne anderes Ziel auch mit Schalter unberührt. „Bestand“ bleibt liegen, bis der Benutzer „Ältere Dateien einsortieren“ wählt. „Jetzt prüfen“ schreibt immer ins Protokoll, was warum liegen bleibt.
- Zurück in den Root-Ordner heißt neu einsortieren, außer nach „Rückgängig“. In einen anderen Ordner heißt lernen.
- Zugriff: Benutzer in der App anhaken, wahlweise eine vorhandene DSM-Gruppe. Nicht über die Anwendungsberechtigungen: Deren Regeln dürfen nur Administratoren lesen.
- Suche rechnet nur lokal, ohne Haiku und ohne zweiten Anbieter. Nur „Frage beantworten“ schickt die Dokumentliste und den Text der passenden an Haiku. Summen rechnet die App, nicht Haiku. Ausgenommene Ordner und Inhalte mit Passwörtern kommen nicht in den Index. Modell neu erzeugen: `tools/suchmodell.py`.
- Ausgaben aus Kontoauszügen: eigener Schalter, anfangs aus. Haiku ordnet zu, die App rechnet in Cent. Jeder Auszug wird nur einmal bezahlt, gespeichert je Prüfsumme des Inhalts. Wer die Regeln oder die Aufteilung in `spending.py` ändert, erhöht dort `RULES`, dann kostet jeder Auszug neu. Kontonummern nie voll speichern, nur vier Stellen und ein Kennzeichen mit `secret.key`.
- Für später: Ordner aus Synology Photos.
