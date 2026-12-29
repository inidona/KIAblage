# Entwicklung

## Purpose
Wie aus einer Idee eine veröffentlichte Version wird. Die Regeln für die tägliche Arbeit stehen in `CLAUDE.md`.

## Requirements

### Requirement: Größere Vorhaben beginnen mit einer Spec
Neue Funktionen, neue Tabellen oder Schnittstellen und alles, was Datenschutz oder Kosten berührt, müssen als Vorhaben in `openspec/changes` beginnen. Code entsteht erst, wenn der Benutzer es freigegeben hat. Fehlerbehebungen, Texte, Aussehen und Umbauten ohne anderes Verhalten gehen ohne Vorhaben.

#### Scenario: Neue Funktion
- **WHEN** eine neue Funktion gewünscht ist
- **THEN** gibt es zuerst einen Vorschlag mit offenen Fragen und noch keinen Code

### Requirement: Specs zeigen den heutigen Stand
`openspec/specs` muss beschreiben, wie die App heute arbeitet. Ein Vorhaben ändert die Specs beim Archivieren. Ändert eine Fehlerbehebung ohne Vorhaben beschriebenes Verhalten, wird die Spec im selben Pull Request angepasst.

#### Scenario: Vorhaben umgesetzt
- **WHEN** alle Schritte eines Vorhabens erledigt sind
- **THEN** wird es vor „Ready for review“ archiviert, und seine Anforderungen stehen in `openspec/specs`

### Requirement: Erst Review, dann Build
Im Entwurf muss Claude die Änderung nach Schwerpunkten prüfen (`claude-code-review.yml`, Aufträge in `.github/claude-review`), und zwar nur die Schwerpunkte mit betroffenen Dateien. Nach einem weiteren Push zählt nur das Geänderte. Ab „Ready for review“ baut und testet `build.yml` das Paket.

#### Scenario: Push auf einen Entwurf
- **WHEN** ein Entwurf einen neuen Stand bekommt
- **THEN** laufen die betroffenen Reviews, aber kein Build

### Requirement: Release durch neue Nummer
Ein Merge auf `main` mit neuer Nummer in `build.sh` muss ein Release erzeugen und die Paketquelle erneuern. Die Nummer muss höher sein als die letzte, sonst erkennt DSM kein Update.

#### Scenario: Nur Doku geändert
- **WHEN** ein Pull Request die Nummer nicht ändert
- **THEN** entsteht beim Merge kein neues Release

## Ablauf eines Vorhabens

Alles geschieht auf einem Branch und in einem Pull Request. Dafür dient [OpenSpec](https://github.com/Fission-AI/OpenSpec), eingestellt in `openspec/config.yaml`. Der Befehl läuft ohne Installation: `npx @fission-ai/openspec@2 …`

1. **Vorschlagen:** `openspec/changes/<nr>-<name>` mit `proposal.md` (warum und was), `specs/<spec>/spec.md` (geänderte Anforderungen), `tasks.md` (Schritte) und bei Bedarf `design.md` (Entscheidungen). Prüfen mit `openspec validate <nr>-<name>`.
2. **Freigeben:** Der Benutzer liest und korrigiert.
3. **Umsetzen:** Die Beispiele werden Tests. Weicht die Umsetzung ab, zuerst das Vorhaben anpassen.
4. **Archivieren:** `openspec archive <nr>-<name> --yes` übernimmt die Anforderungen in `openspec/specs`. Diagramme, Entscheidungen und Risiken dort von Hand nachziehen, bei geänderter Bedienung auch `README.md`.

Die Nummer ist zweistellig, beginnt bei `01` und ist immer um eins höher als die höchste je vergebene, das Archiv eingeschlossen. Specs dürfen vorher entstehen, Code erst, wenn das vorige Vorhaben gemergt ist. Eine andere Reihenfolge legt der Benutzer fest.
