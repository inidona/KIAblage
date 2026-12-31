## 1. Prüfen

- [x] 1.1 Vorlagen für Fehler und Wünsche mit Warnung vor privaten Daten, Label für fehlende Angaben
- [x] 1.2 Skript, das aus der Antwort von Claude Label und Kommentar macht: nur erlaubte Labels, keine Erwähnungen mit `@`, begrenzte Länge, keine Zugangsdaten. Test mit gültiger, leerer und unerwarteter Antwort
- [x] 1.3 Workflow mit Leserecht für Claude, ohne Shell, Web, `.git` und Dateien außerhalb des Repos, und eigenem Job zum Veröffentlichen, Obergrenze je Tag, nur in diesem Repo, keine Bots. Test der Bedingungen und der Obergrenze im Skript

## 2. Beheben

- [x] 2.1 Skript, das die Änderung prüft und gesperrte Dateien (Liste in `design.md`) ablehnt, auch umbenannte und verlinkte, dazu Zugangsdaten. Test je Fall
- [x] 2.2 Workflow auf `@claude` des Besitzers: Änderung schreiben, ohne Zugangsdaten bauen und testen, Branch `issue/<nr>-<lauf>` und Entwurf mit fester Beschreibung anlegen, Paket am Lauf bereitstellen. Ändert sich das Paket, müssen Version und Baunummer in `build.sh` höher sein als auf `main`, sonst steht das im Pull Request. Gesperrte Dateien kann Claude schon beim Schreiben nicht ändern. Abbruch bei geändertem Issue, laufendem Zuruf oder vorhandenem Entwurf. Test der Bedingungen im Skript
- [x] 2.3 `build.yml` baut `issue/`-Branches auf einer Maschine von GitHub, `claude-code-review.yml` behandelt die Beschreibung solcher Pull Requests als ungeprüft und lässt genau `github-actions` als Auslöser zu

## 3. Auf GitHub

- [ ] 3.1 Nur dort und erst nach dem Merge prüfbar, danach wird archiviert: Issue eines zweiten Kontos ohne Schreibrecht, `@claude` von diesem Konto und vom Besitzer, Issue mit untergeschobener Anweisung, nachträglich geändertes Issue, Review läuft nach der Freigabe durch, zweiter Zuruf nach geschlossenem Entwurf, Build nach „Ready“. Der Besitzer schaltet vorher das Anlegen von Pull Requests durch Actions ein

## 4. Doku

- [x] 4.1 Ablauf, Entscheidungen und Risiken in `openspec/specs/entwicklung`, `README.md` („Fehler melden“) und `CLAUDE.md` anpassen, dort auch die Ausnahme, dass ein Entwurf aus einem Issue trotz fehlgeschlagener Tests entstehen darf, dass seine Testversion am Lauf hängt, in welcher Sprache Claude in Issues antwortet und dass gesperrte Dateien nie aus einem Issue heraus geändert werden
