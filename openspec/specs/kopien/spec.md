# Kopien für Steuer und Krankenkasse

## Purpose
Von Belegen, die man gesammelt einreicht, legt die App Kopien an einen gemeinsamen Ort. Das Original bleibt an seinem normalen Platz.

## Requirements

### Requirement: Steuerkopie
Die App muss von jedem steuerlich relevanten Dokument eine Kopie nach `JJJJ/Steuer` legen, wenn die Struktur ein Jahr enthält. Ausgenommen sind Dokumente in `_Inbox`. JJJJ ist das im Dokument genannte Steuerjahr, sonst das Jahr des Dokumentdatums (beides passt zum Label `Steuer JJJJ`), sonst das des Dateidatums mit dem Label „Steuerjahr prüfen“. Haiku muss begründen, wofür der Beleg in der Steuererklärung gebraucht wird.

#### Scenario: Handwerkerrechnung
- **WHEN** eine Handwerkerrechnung einsortiert wird
- **THEN** liegt zusätzlich eine Kopie in `JJJJ/Steuer`

#### Scenario: Arztrechnung
- **WHEN** eine Arztrechnung oder eine Bescheinigung der Krankenkasse für den Arbeitgeber einsortiert wird
- **THEN** entsteht keine Steuerkopie

### Requirement: Kopie für die Krankenkasse
Die App muss je Root-Ordner mit Jahresstruktur und ohne anderes Ziel den Schalter „Arztrechnungen und Rezepte für die Krankenkasse sammeln“ (`health`) anbieten. Ist er an, kommen Kopien von Arztrechnungen, Rezepten und Apothekenbelegen nach `JJJJ/Krankenkasse`. JJJJ ist das Jahr des Rechnungsdatums, sonst das des Dateidatums. Mahnungen, Befunde und Kostenvoranschläge zählen nicht.

#### Scenario: Rezept mit eingeschaltetem Schalter
- **WHEN** der Schalter an ist und ein Rezept einsortiert wird
- **THEN** liegt eine Kopie in `JJJJ/Krankenkasse`

#### Scenario: Schalter nachträglich eingeschaltet
- **WHEN** der Benutzer den Schalter später einschaltet
- **THEN** kommen Kopien schon einsortierter Arztrechnungen ohne Haiku nach

### Requirement: Höchstens eine Kopie
Die App darf von einem Dokument höchstens eine Kopie anlegen. Die Krankenkasse geht vor.

#### Scenario: Beides trifft zu
- **WHEN** ein Dokument für beide Ordner infrage kommt
- **THEN** liegt die Kopie nur in `JJJJ/Krankenkasse`

### Requirement: Gelöschte und verschobene Kopien
Die App darf eine vom Benutzer gelöschte oder in einen Unterordner verschobene Kopie nicht von selbst neu anlegen.

#### Scenario: Schon eingereicht
- **WHEN** der Benutzer eine Kopie nach `JJJJ/Krankenkasse/Eingereicht` verschiebt oder löscht
- **THEN** entsteht sie nicht von selbst wieder
- **AND** nach „Neu einsortieren“ kommt nur eine gelöschte Kopie neu, eine verschobene nicht

### Requirement: Unpassende Kopien aufheben
Die App muss Kopien, die nicht mehr passen, nach `_Backup/Alte Steuerkopien` oder `_Backup/Alte Kopien Krankenkasse` verschieben, statt sie zu löschen. Kopien, die der Benutzer geändert oder verschoben hat, fasst sie nicht an.

#### Scenario: Rückgängig mit Steuerkopie
- **WHEN** der Benutzer bei einem Dokument mit Steuerkopie „Rückgängig“ wählt
- **THEN** liegt die Kopie in `_Backup/Alte Steuerkopien`

## Risiken

- Was steuerlich zählt, schätzt Haiku. Eine Kontrolle vor der Steuererklärung bleibt nötig.
- Kopien ändern sich nicht mit, wenn das Original später bearbeitet wird.
