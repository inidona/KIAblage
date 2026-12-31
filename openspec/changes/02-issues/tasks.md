## 1. Prüfen

- [ ] 1.1 Vorlagen für Fehler und Wünsche mit Warnung vor privaten Daten, Label für fehlende Angaben
- [ ] 1.2 Skript, das aus der Antwort von Claude Label und Kommentar macht: nur erlaubte Labels, keine Erwähnungen mit `@`, begrenzte Länge. Test mit gültiger, leerer und unerwarteter Antwort
- [ ] 1.3 Workflow mit Leserecht für Claude und eigenem Job zum Veröffentlichen, Obergrenze je Tag, nur in diesem Repo, keine Bots. Test der Bedingungen und der Obergrenze im Skript

## 2. Beheben

- [ ] 2.1 Skript, das die Änderung prüft und Dateien in `.github`, `.claude` und `CLAUDE.md` ablehnt, auch umbenannte und verlinkte. Test je Fall
- [ ] 2.2 Workflow auf `@claude` des Besitzers: Änderung schreiben, ohne Zugangsdaten bauen und testen, Branch und Entwurf anlegen. Ein Lauf je Issue
- [ ] 2.3 `claude-code-review.yml` lässt sich für einen Pull Request von Hand starten, mit denselben Bedingungen wie bisher

## 3. Auf GitHub

- [ ] 3.1 Nur dort prüfbar: Issue eines zweiten Kontos ohne Schreibrecht, `@claude` von diesem Konto und vom Besitzer, Issue mit untergeschobener Anweisung, Review am neuen Entwurf. Der Besitzer schaltet vorher das Anlegen von Pull Requests durch Actions ein

## 4. Doku

- [ ] 4.1 Ablauf, Entscheidungen und Risiken in `openspec/specs/entwicklung`, `README.md` („Fehler melden“) und `CLAUDE.md` anpassen
