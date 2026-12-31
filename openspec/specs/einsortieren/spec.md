# Einsortieren

## Purpose
Die App liest Dokumente aus einem Root-Ordner in Synology Drive, benennt sie um, setzt Labels und verschiebt sie. Diese Spec sagt, wo eine Datei am Ende liegt und was passiert, wenn der Benutzer eingreift. Fotos: Spec `fotos`. Kopien für Steuer und Krankenkasse: Spec `kopien`.

## Requirements

### Requirement: Neue Dokumente einsortieren
Die App muss ein lesbares Dokument, das direkt im Root-Ordner liegt, auslesen, umbenennen, labeln und in den passenden Ordner verschieben. Der Dateiname besteht aus Anbieter, Titel und Datum am Ende.

#### Scenario: Eindeutige Rechnung
- **WHEN** eine lesbare Rechnung direkt im Root-Ordner liegt und der Ordner eindeutig ist
- **THEN** liegt sie danach unter dem neuen Namen im Ordner aus Jahr, Thema und Dokumentart
- **AND** sie trägt Labels in Drive

#### Scenario: Unterordner nicht mit einsortieren
- **WHEN** eine lesbare neue Datei in einem Unterordner liegt und „Auch neue Dateien in Unterordnern einsortieren“ aus ist
- **THEN** bleibt sie unberührt: Die App liest sie beim Einsortieren nicht aus, schickt sie nicht an Haiku und vergibt weder Labels noch Kopien
- **AND** die Suche liest PDFs, Office- und Textdateien trotzdem ein, Bilder nicht

### Requirement: Ordnerstruktur je Root-Ordner
Die App muss je Root-Ordner drei Strukturen anbieten: „Jahr / Thema / Dokumentart“ (Vorgabe), „Jahr / Dokumentart / Thema“ und „Meine vorhandenen Ordner“. Es zählt das Jahr des Datums im Dokument, sonst bei Fotos das der Aufnahme, sonst das des Dateidatums. Bei den vorhandenen Ordnern entfällt die Dokumentart, ein Jahresordner kommt nur dazu, wo es schon welche gibt. Kopien für Steuer und Krankenkasse gibt es dort nicht.

#### Scenario: Vorgabe
- **WHEN** eine Rechnung zum Thema Haus vom März 2026 einsortiert wird
- **THEN** liegt sie in `2026/Haus/Rechnungen`

#### Scenario: Themen Steuer und Krankenkasse bei der Vorgabe
- **WHEN** ein Dokument bei „Jahr / Thema / Dokumentart“ zum Thema Steuer oder Krankenkasse gehört
- **THEN** heißt der Themenordner „Finanzamt“ oder „Krankenversicherung“, weil in `JJJJ/Steuer` und `JJJJ/Krankenkasse` die Kopien liegen

#### Scenario: Struktur umstellen
- **WHEN** der Benutzer zwischen den beiden Strukturen mit Jahr wechselt und „Alle neu einsortieren“ wählt
- **THEN** zieht alles um, was in einem Ordner mit Jahr und Dokumentart liegt, auch von Hand Verschobenes, ohne Haiku und ohne Kosten

#### Scenario: Alle neu einsortieren ohne Umzug
- **WHEN** der Benutzer „Alle neu einsortieren“ wählt und nichts in eine andere Struktur umziehen muss
- **THEN** entscheidet Haiku für alles neu, was die App einsortiert hat, und von Hand Verschobenes bleibt liegen

#### Scenario: Nur Monat und Jahr im Dokument
- **WHEN** ein Schreiben als Datum nur „im November 2026“ nennt und an anderer Stelle „gültig ab 01.01.2027“
- **THEN** liegt es unter 2026, und der Dateiname endet auf `2026-11`

#### Scenario: Kfz-Versicherung
- **WHEN** Haiku eine Kfz-Versicherung zuordnet und der Benutzer für diesen Anbieter nichts anderes vorgegeben hat
- **THEN** gehört sie zum Thema Auto
- **AND** gibt es keinen Ordner dafür und sind neue nicht erlaubt, darf sie zu den Versicherungen

### Requirement: Ärzte getrennt ablegen
Die App muss bei den Strukturen mit Jahr jedem Arzt einen eigenen Ordner geben und einer Gemeinschaftspraxis einen gemeinsamen, z. B. `2026/Ärzte/Dr. Muster Zahnarzt/Rechnungen`. Schreiben einer Verrechnungsstelle gehören zur Praxis, nicht zur Verrechnungsstelle.

#### Scenario: Mahnung einer Verrechnungsstelle
- **WHEN** eine Verrechnungsstelle im Auftrag einer Praxis mahnt
- **THEN** liegt die Mahnung im Ordner der Praxis

### Requirement: Fehlende Themenordner
Die App muss je Root-Ordner den Schalter „Fehlende Themenordner anlegen“ (`new_folders`) anbieten. Er ist bei neuen Root-Ordnern aus. Dann legt die App keine Themen- und Arztordner an.

#### Scenario: Passender Ordner fehlt, Schalter aus
- **WHEN** kein vorhandener Themenordner passt und der Schalter aus ist
- **THEN** kommt das Dokument nach `_Inbox`, und der Hinweis nennt den Schalter

### Requirement: Unklares in die Inbox
Die App muss ein Dokument nach `_Inbox` legen und den Grund nennen, wenn sie es nicht lesen kann (Format, leer, beschädigt, über 22 MB), wenn es kein Dokument ist, wenn Haiku ablehnt, wenn es vermutlich Zugangsdaten enthält oder wenn kein Ordner feststeht.

#### Scenario: Haiku ist unsicher
- **WHEN** Haiku keinen Ordner sicher nennt und auch Thema, Arztpraxis und frühere Dokumente des Anbieters keinen ergeben
- **THEN** liegt das Dokument in `_Inbox`, und der Grund steht unter „Dokumente“ beim Hinweis

#### Scenario: ZIP-Datei
- **WHEN** eine nicht lesbare Datei direkt im Root-Ordner liegt
- **THEN** kommt sie nach `_Inbox` mit dem Label „Prüfen“

### Requirement: Nichts löschen
Die App darf kein Dokument des Benutzers löschen. Bevor sie den Inhalt ändert, legt sie das Original nach `_Backup/JJJJ-MM`.

#### Scenario: Durchsuchbarer Scan
- **WHEN** ein Scan eine Textebene bekommt
- **THEN** liegt das unveränderte Original in `_Backup/JJJJ-MM`

### Requirement: Aus Korrekturen lernen
Die App muss lernen, wenn der Benutzer ein Dokument in einen anderen Ordner zieht. Verglichen werden Anbieter, Thema, Person und Kundennummer, nie nur der Absender. Gelernt werden das Thema, z. B. `Haus/Garten`, und bei den Strukturen mit Jahr die Dokumentart je Anbieter.

#### Scenario: In einen Themenordner gezogen
- **WHEN** der Benutzer ein Dokument in einen Themenordner zieht
- **THEN** bleibt es dort, und das nächste passende Dokument kommt zum selben Thema, unter seinem eigenen Jahr

#### Scenario: Gleiche Verrechnungsstelle, anderer Arzt
- **WHEN** dieselbe Verrechnungsstelle für einen anderen Arzt schreibt
- **THEN** übernimmt die App den gelernten Ordner nicht

### Requirement: Neu einsortieren und Rückgängig
Die App muss ein in den Root-Ordner zurückgelegtes Dokument neu einsortieren. „Rückgängig“ muss Ort, Name und Labels wiederherstellen, und die Datei bleibt danach liegen. Eine ergänzte Textebene bleibt erhalten.

#### Scenario: Zurück in den Root-Ordner
- **WHEN** der Benutzer ein einsortiertes Dokument in den Root-Ordner zieht
- **THEN** wird es neu einsortiert

#### Scenario: Rückgängig
- **WHEN** der Benutzer „Rückgängig“ wählt
- **THEN** liegt die Datei mit altem Namen wieder dort, wo die App sie gefunden hat, meist im Root-Ordner
- **AND** sie wird nicht erneut einsortiert, bis er „Neu einsortieren“ wählt

#### Scenario: Rückgängig bei einem umgewandelten Foto
- **WHEN** der Benutzer bei einem umgewandelten Foto „Rückgängig“ wählt
- **THEN** liegt die PDF im Root-Ordner, das Foto bleibt in `_Backup/JJJJ-MM`

## Wo eine Datei am Ende liegt

Das Diagramm zeigt „Jahr / Dokumentart / Thema“. Bei der Vorgabe steht die Dokumentart am Ende, z. B. `2026/Haus/Garten/Rechnungen`. Hat der Root-Ordner ein anderes Ziel, gilt zusätzlich die Spec `root-ordner`.

```mermaid
flowchart TD
    A[Neue Datei] --> X{Ausgenommener Ordner?}
    X -->|ja| X1["bleibt liegen, wird nie gelesen"]
    X -->|nein| B{Wo liegt sie?}
    B -->|"im Unterordner, „Unterordner einsortieren“ aus"| L["bleibt dort unberührt"]
    B -->|"direkt im Root"| C{Welche Art?}
    C -->|"Format nicht lesbar, z. B. ZIP"| I["Root/_Inbox<br/>Label Prüfen"]
    C -->|Bild| F{"Lokal geprüft:<br/>Dokument?"}
    F -->|nein| F1["bleibt im Root liegen"]
    F -->|"ja oder vielleicht"| E
    C -->|"PDF, Office, Text"| E[Haiku liest die Angaben aus]
    E --> E1{"Ist es ein Dokument?"}
    E1 -->|"nein, Bild"| F1
    E1 -->|"nein, sonst"| I
    E1 -->|ja| S{"Scan oder Foto?"}
    S -->|ja| B1["Original: Root/_Backup/JJJJ-MM"]
    S -->|ja| O{"Passender Ordner gefunden?"}
    S -->|nein| O
    O -->|"nein oder unsicher"| I
    O -->|ja| Z["Root/2026/Rechnungen/Haus/Garten<br/>Anbieter Titel Datum.pdf"]
    Z --> T{"Steuerlich relevant?"}
    T -->|ja| K["zusätzlich Kopie in Root/2026/Steuer"]
    T -->|nein| N["keine Kopie"]

    classDef ziel fill:#dcfce7,stroke:#15803d,color:#14532d
    classDef pruefen fill:#fef3c7,stroke:#b45309,color:#78350f
    classDef sicher fill:#dbeafe,stroke:#1d4ed8,color:#1e3a8a
    class Z,K,L ziel
    class I,F1,X1 pruefen
    class B1 sicher
```

| Ort | Was dort liegt |
|---|---|
| `Root/` | Neues, das noch bearbeitet wird, normale Fotos und fast alles nach „Rückgängig“ |
| `Root/JJJJ/…` | Fertig einsortierte Dokumente |
| `Root/JJJJ/Steuer/` und `Root/JJJJ/Krankenkasse/` | Kopien, siehe Spec `kopien` |
| `Root/_Inbox/` | Nicht lesbar, zurückgehalten oder nicht sicher zuzuordnen |
| `Root/_Backup/JJJJ-MM/` | Unveränderte Originale von Scans und umgewandelten Fotos, bei einem anderen Ziel die Originale aller hinübergewanderten Dokumente |
| `Root/_Backup/Alte Steuerkopien/`, `Root/_Backup/Alte Kopien Krankenkasse/` | Kopien, die nicht mehr passen |
| `Root/_Backup/KI-Ablage-Sicherung.db` | Tägliche Sicherung der Datenbank, nur bei „Meine Ablage“ |

## Wenn der Benutzer eingreift

```mermaid
flowchart TD
    P["Datei einsortiert oder in _Inbox"] --> Q{Was macht der Benutzer?}
    Q -->|"zieht sie in einen Themenordner"| R["bleibt dort<br/>App lernt daraus"]
    R --> R1["Kopie entsteht, falls nötig"]
    Q -->|"zieht sie zurück in den Root"| S["wird neu einsortiert"]
    Q -->|"klickt Rückgängig"| T["zurück an den alten Ort, alter Name<br/>bleibt dort liegen"]
    T --> T1["Steuerkopie: _Backup/Alte Steuerkopien"]
    Q -->|"klickt Neu einsortieren"| S
    F["Zurückgestelltes Foto im Root"] -->|"klickt Ist ein Dokument"| G["wird PDF und einsortiert"]
```

## Status einer Datei

```mermaid
stateDiagram-v2
    [*] --> Offen: neu im Root oder, mit Schalter, im Unterordner
    [*] --> Bestand: im Unterordner, älter oder Schalter aus oder Ordner für Kopien
    [*] --> Inbox: vom Benutzer hineingelegt
    Bestand --> Offen: Ältere Dateien einsortieren
    Gelabelt --> Offen: Ältere Dateien einsortieren
    Offen --> Einsortiert
    Offen --> Gelabelt: im Unterordner neu einsortiert oder als Dokument markiert
    Offen --> Bestand: Schalter ausgeschaltet, noch nichts ausgelesen
    Foto --> Bestand: liegt im Unterordner, Schalter aus
    Offen --> Übersprungen: Unterordner, nicht lesbar
    Offen --> Inbox: unsicher
    Offen --> Foto: kein Dokument
    Offen --> Fehler: nach 5 Versuchen
    Fehler --> Offen: täglich oder nach Neustart
    Foto --> Offen: Ist ein Dokument
    Inbox --> VonDirAbgelegt: in Themenordner gezogen
    Einsortiert --> VonDirAbgelegt: in Themenordner gezogen
    Gelabelt --> VonDirAbgelegt: in Themenordner gezogen
    VonDirAbgelegt --> Offen: zurück in den Root
    Einsortiert --> Rückgängig
    Inbox --> Rückgängig
    Gelabelt --> Rückgängig
    Rückgängig --> Offen: Neu einsortieren
    Einsortiert --> Offen: zurück in den Root
    Inbox --> Offen: zurück in den Root
    VonDirAbgelegt: Von dir abgelegt
```
