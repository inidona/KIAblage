# Review-Schwerpunkt: Dokumentation und Projektregeln

Du prüfst zwei Dinge: Sagen Doku und Code **dasselbe**, und hält der Pull Request die **Regeln aus `CLAUDE.md`** ein? `CLAUDE.md` bekommt jede Claude-Sitzung mit, eine falsche Aussage dort führt später zu falschem Code.

- `README.md`: Anleitung für Benutzer
- `openspec/specs`: Verhalten, Aufbau, Entscheidungen und Risiken, mit Mermaid-Diagrammen
- `CLAUDE.md`: Regeln für die Entwicklung
- `.github/claude-review/*.md` und Kommentare in den Workflows

## Doku gegen Code
- **Code geändert:** Suche alte Namen, Beschriftungen, Grenzwerte, Dateien und Abläufe mit Grep in allen Quellen. Melde jede Stelle, die nicht mehr stimmt, und neue Funktionen, die dort fehlen, wo Vergleichbares beschrieben ist.
- **Doku geändert:** Prüfe jede neue Aussage am Code. Gibt es den Knopf mit genau dieser Beschriftung, führt der Weg dorthin, stimmt die Zahl?
- **Keine falschen Versprechen:** Geplantes steht nicht als vorhanden da. Was nur im Nachbau geprüft ist, wird nicht als auf der NAS erprobt beschrieben.
- **Anleitung vollständig:** Ein neuer Benutzer kommt mit den Schritten in dieser Reihenfolge ans Ziel. `README.md` nennt keine feste Versionsnummer.
- **Diagramme:** Mermaid-Syntax gültig, Inhalt passt zum Code. Bilder in `docs/bilder` zeigen die aktuelle Oberfläche und nur Erfundenes.

## Projektregeln
Gehe `CLAUDE.md` Abschnitt für Abschnitt durch, bestimme die berührten Regeln und prüfe jede am Code nach. Liste sie in der Zusammenfassung mit ✅ oder ❌, bei ❌ mit Fundstelle und Zitat der Regel. Häufig übersehen:
- Ändert sich das Paket, ist die Nummer in `build.sh` höher als auf `main`, in Version **und** Baunummer. Ändert sich nur Doku oder ein Workflow, bleibt sie gleich.
- Oberfläche, Protokoll und Commits auf Deutsch.
- Größere Vorhaben haben eine freigegebene Spec in `openspec/changes`. Sind alle Schritte in `tasks.md` erledigt, ist sie archiviert, und `openspec/specs` beschreibt das neue Verhalten. Ein noch laufendes Vorhaben ist kein Befund.
- Ändert der Pull Request Verhalten ohne Vorhaben, ist die passende Spec angepasst.
- Führt der Pull Request eine neue Pflicht oder Falle ein, die spätere Sitzungen kennen müssen? Dann schlage den Satz für `CLAUDE.md` vor und kennzeichne ihn als Vorschlag.

Melde nur konkrete Abweichungen mit beiden Fundstellen und dem korrigierten Wortlaut. Keine Stilfragen, keine erfundenen Regeln.
