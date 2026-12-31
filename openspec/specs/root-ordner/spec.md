# Root-Ordner

## Purpose
Ein Root-Ordner ist ein in der App eingetragener Ordner, den sie überwacht. Diese Spec regelt Unterordner, ältere Dateien, Ausnahmen und Ordner mit einem anderen Ziel, etwa einen Fotoordner.

## Requirements

### Requirement: Neue Dateien in Unterordnern
Die App muss je Root-Ordner den Schalter „Auch neue Dateien in Unterordnern einsortieren“ (`recursive`) anbieten. Beim gleichen Ordner als Ziel ist er aus. Wählt der Benutzer ein anderes Ziel, geht er von selbst an. `_Inbox` und die Ordner für Kopien sind beim gleichen Ordner ausgenommen, `_Backup` liest die App nie.

#### Scenario: Schalter an, gleiches Ziel
- **WHEN** ein lesbares neues Dokument in einem Unterordner landet
- **THEN** holt die App es in den Root-Ordner und sortiert es normal ein

#### Scenario: Schalter aus
- **WHEN** der Benutzer nach dem Einrichten etwas in einen Unterordner legt oder kopiert
- **THEN** bleibt es unberührt und steht nicht unter „Dokumente“
- **AND** es gilt als älter, falls der Schalter später angeht
- **AND** ein Bild, das Haiku schon als „kein Dokument“ beurteilt hat, geht auch dann nicht noch einmal an Haiku

#### Scenario: Schalter geht aus, während etwas wartet
- **WHEN** eine Datei im Unterordner noch nicht ausgelesen ist und der Benutzer den Schalter ausschaltet
- **THEN** bleibt sie unberührt und geht nicht mehr an Haiku
- **AND** schon Ausgelesenes und ausdrücklich Gewünschtes („Neu einsortieren“, „Ist ein Dokument“) läuft zu Ende

### Requirement: Ältere Dateien in Ruhe lassen
Die App muss liegen lassen, was beim Hinzufügen schon in Unterordnern lag („Bestand“), bis der Benutzer „Ältere Dateien einsortieren“ wählt (`adopt`). Der Knopf erscheint, wenn der Schalter für Unterordner an ist, und erfasst auch Dateien, die dort bisher nur Labels bekamen.

#### Scenario: Ältere Dateien einsortieren
- **WHEN** der Benutzer „Ältere Dateien einsortieren“ wählt
- **THEN** zeigt die App vorher, wie viele es sind, und sortiert sie danach ein

### Requirement: Unterordner ausnehmen
Die App muss Unterordner je Root-Ordner oder für alle Root-Ordner ausnehmen können. Dateien darin bleiben unberührt, siehe Spec `datenschutz`.

#### Scenario: Datei im ausgenommenen Ordner
- **WHEN** eine neue Datei in einem ausgenommenen Ordner landet
- **THEN** bleibt sie liegen und wird nie gelesen

### Requirement: Anderes Ziel
Die App muss einen anderen Root-Ordner als Ziel zulassen. Dann ist der Ordner nur Eingang: Klare Dokumente wandern in das Ziel, alles andere bleibt unangetastet. Das Ziel darf selbst kein anderes Ziel haben, und Root-Ordner dürfen nicht ineinander liegen. Die Originale liegen im `_Backup` des Ziels, weil Synology Photos sonst jedes abfotografierte Dokument weiter zeigt.

#### Scenario: Foto eines Briefs im Fotoordner
- **WHEN** im Fotoordner ein abfotografierter Brief landet
- **THEN** liegt die PDF einsortiert im Zielordner und das Foto in dessen `_Backup/JJJJ-MM`

#### Scenario: Urlaubsfoto im Fotoordner
- **WHEN** im Fotoordner ein normales Foto landet
- **THEN** bleibt es dort unverändert liegen

#### Scenario: Rückgängig bei anderem Ziel
- **WHEN** der Benutzer bei einem hinübergewanderten Dokument „Rückgängig“ wählt
- **THEN** liegt es im Zielordner, nicht wieder bei den Fotos

#### Scenario: Drive lehnt das Verschieben des Originals ab
- **WHEN** Drive das Original nicht in das `_Backup` des Ziels verschiebt
- **THEN** bleibt es im `_Backup` des Fotoordners, und das steht im Protokoll

### Requirement: Älteres Backup umziehen
Die App muss ein vorhandenes `_Backup` im Fotoordner nach `_Backup/Aus …` im Ziel verschieben. Blieb dabei der alte Name stehen (`_Backup/_Backup`), benennt sie ihn später um.

#### Scenario: Fotoordner mit altem Backup
- **WHEN** ein Fotoordner mit eigenem `_Backup` ein anderes Ziel bekommt
- **THEN** liegt dessen Inhalt danach im Ziel unter `_Backup/Aus …`

### Requirement: Root-Ordner entfernen
Die App muss beim Entfernen eines Root-Ordners seine Einträge und seinen Teil des Suchindex löschen. Die Dateien bleiben in Drive, Gelerntes bleibt erhalten.

#### Scenario: Entfernen und wieder hinzufügen
- **WHEN** der Benutzer einen Root-Ordner entfernt und später wieder hinzufügt
- **THEN** gilt der Inhalt seiner Unterordner als älter

### Requirement: Teamordner
Die App muss einen Teamordner samt den Ordnern darüber und darunter genau einem Benutzer zuordnen. Ein gemeinsamer Ordner ist nur auswählbar, wenn er in der Drive-Adminkonsole als Teamordner aktiviert ist.

#### Scenario: Zweiter Benutzer
- **WHEN** ein zweiter Benutzer denselben Teamordner einträgt
- **THEN** lehnt die App das ab

## Eigener Ordner für Fotos

```mermaid
flowchart LR
    subgraph Q["Fotos (Ziel: Dokumente)"]
        A[Neue Datei] --> B{"Dokument?"}
        B -->|nein| C["bleibt liegen"]
    end
    B -->|"ja, Fotos als PDF"| E
    B -->|ja| D
    subgraph Z["Dokumente"]
        D["Original: Dokumente/_Backup/JJJJ-MM"]
        E["liegt kurz direkt im Ordner"] --> F["2026/Rechnungen/Haus/Garten"]
        E --> G["_Inbox, wenn der Ordner unklar ist"]
        F --> H["Kopie in 2026/Steuer, falls relevant"]
    end
```
