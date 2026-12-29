## Purpose
Die App beantwortet Fragen nach den eigenen Ausgaben aus Kontoauszügen: nach Kategorien, von der App gerechnet und von groß nach klein sortiert.

## ADDED Requirements

### Requirement: Ausgaben nach Kategorien
Die App muss bei einer Frage nach den eigenen Ausgaben jede Buchung der Kontoauszüge im gefragten Zeitraum genau einer Kategorie aus einer festen Liste zuordnen. Sie muss die Kategorien nach Betrag absteigend zeigen, mit Anteil an den Ausgaben. Beträge, Anteile und Reihenfolge muss die App berechnen, nicht Haiku. Zeitraum und benutzte Auszüge stehen dabei.

#### Scenario: Frage nach allen Ausgaben
- **WHEN** der Benutzer fragt „Wofür gebe ich mein Geld aus?“ und Auszüge vorhanden sind
- **THEN** steht die größte Kategorie oben, und die Summe aller Kategorien ergibt die Gesamtausgaben

#### Scenario: Buchungen einer Kategorie
- **WHEN** der Benutzer auf eine Kategorie klickt
- **THEN** sieht er ihre Buchungen mit Datum, Empfänger und Betrag, die größte zuerst, mit Link zum Auszug

#### Scenario: Frage nach einem Zeitraum
- **WHEN** der Benutzer nach den Ausgaben im November 2026 fragt
- **THEN** zählen nur Buchungen mit Buchungsdatum im November 2026

#### Scenario: Andere Frage
- **WHEN** der Benutzer fragt „Was hat die Haustür gekostet?“
- **THEN** wird kein Kontoauszug ausgewertet, und die Antwort kommt wie bisher aus den Dokumenten

#### Scenario: Keine Auszüge
- **WHEN** es für den Zeitraum keinen lesbaren Kontoauszug gibt
- **THEN** sagt die App das und nennt keine Ausgaben

### Requirement: Nachfragen zu einer Kategorie
Die App muss Fragen nach einer einzelnen Kategorie beantworten und deren Buchungen nach Empfänger zusammengefasst zeigen, den größten Betrag zuerst. Nennt die Frage keinen Zeitraum, gilt der der zuletzt gezeigten Auswertung. Schon ausgewertete Auszüge dürfen dafür nicht erneut an Haiku gehen.

#### Scenario: Was steckt in Sonstiges
- **WHEN** der Benutzer nach einer Auswertung fragt „Was ist Sonstiges genau?“
- **THEN** sieht er die Empfänger in „Sonstiges“ mit Anzahl und Summe für denselben Zeitraum, aufklappbar bis zur einzelnen Buchung
- **AND** kein Auszug geht erneut an Haiku

#### Scenario: Kategorie ohne vorherige Auswertung
- **WHEN** der Benutzer als Erstes fragt „Wofür gebe ich beim Auto Geld aus?“
- **THEN** wertet die App die Auszüge aus und zeigt nur die Kategorie „Auto“

### Requirement: Auszüge vollständig lesen
Die App muss einen Kontoauszug vollständig auswerten, bis zu 60 Seiten. Fehlen Seiten oder lässt sich ein Auszug nicht lesen, muss sie ihn nennen. Fehlen im Zeitraum Monate, muss sie auch diese nennen.

#### Scenario: Langer Auszug
- **WHEN** ein Auszug mehr Buchungen enthält, als in eine Anfrage passen
- **THEN** sind trotzdem alle Buchungen in der Auswertung

#### Scenario: Monat fehlt
- **WHEN** für ein Jahr der Auszug vom März fehlt
- **THEN** steht bei der Auswertung, dass der März fehlt

### Requirement: Mit dem Kontostand vergleichen
Die App muss je Auszug prüfen, ob Anfangssaldo plus alle Buchungen den Endsaldo ergibt. Abweichungen und fehlende Salden muss sie anzeigen.

#### Scenario: Buchung übersehen
- **WHEN** Haiku eine Buchung über 50 € nicht liefert
- **THEN** steht beim Auszug, dass 50 € fehlen

### Requirement: Nichts doppelt zählen
Die App darf jede Ausgabe nur einmal zählen. Rechnungen zählen nicht mit. Überschneiden sich Auszüge desselben Kontos, zählt eine Buchung nur einmal. Zwei gleiche Buchungen im selben Auszug sind zwei Ausgaben.

#### Scenario: Rechnung und Abbuchung
- **WHEN** es eine Werkstattrechnung und die passende Abbuchung im Auszug gibt
- **THEN** zählt nur die Abbuchung

#### Scenario: Zwei Auszüge überschneiden sich
- **WHEN** ein Monatsauszug und ein Quartalsauszug desselben Kontos dieselbe Buchung enthalten
- **THEN** zählt sie einmal

#### Scenario: Kreditkarte
- **WHEN** die Abrechnung der Kreditkarte und deren Abbuchung vom Girokonto vorliegen
- **THEN** zählen die einzelnen Umsätze der Karte, die Sammelabbuchung nicht

### Requirement: Umbuchungen, Sparen und Eingänge
Die App darf Umbuchungen auf eigene Konten und Eingänge nicht als Ausgabe zählen. Sparen und Geldanlage stehen in einer eigenen Zeile außerhalb der Gesamtausgaben. Eine Erstattung muss die Kategorie mindern, zu der sie gehört.

#### Scenario: Umbuchung aufs Tagesgeld
- **WHEN** Geld auf ein eigenes Konto geht
- **THEN** zählt es nicht zu den Ausgaben

#### Scenario: Ware zurückgeschickt
- **WHEN** ein Händler 30 € von einem Einkauf über 100 € erstattet
- **THEN** stehen beim Einkauf 70 €

### Requirement: Jeden Auszug nur einmal bezahlen
Die App muss die Buchungen eines Auszugs speichern, sobald er fertig ausgewertet ist, und darf ihn erst nach einer Änderung der Datei oder der Regeln erneut an Haiku schicken. Vor jedem Auszug muss sie das Monatsbudget prüfen. Solange sie auswertet, zeigt die Seite, wie viele Auszüge fertig sind.

#### Scenario: Zweite Frage
- **WHEN** der Benutzer nach denselben Monaten noch einmal fragt
- **THEN** geht kein Auszug erneut an Haiku

#### Scenario: Budget reicht nicht für alle
- **WHEN** das Monatsbudget nach fünf von zwölf Auszügen erreicht ist
- **THEN** zeigt die App die Auswertung der fünf und nennt die fehlenden

#### Scenario: Neustart während der Auswertung
- **WHEN** die App nach drei fertigen Auszügen neu startet und der Benutzer die Frage wiederholt
- **THEN** werden diese drei nicht noch einmal bezahlt

### Requirement: Schutz der Kontodaten
Die App darf nur sichtbare Dokumente des angemeldeten Benutzers auswerten, nichts aus ausgenommenen Ordnern und keine Auszüge mit erkannten Zugangsdaten. Gespeicherte Buchungen gelten wie der Text im Suchindex: Sie sind nicht in der Sicherung, und sie verschwinden mit dem Dokument, seinem Root-Ordner, der Freigabe des Benutzers und beim Ausschalten der Suche. Buchungen dürfen nicht im Protokoll stehen.

#### Scenario: Ordner nachträglich ausgenommen
- **WHEN** der Benutzer den Ordner mit den Auszügen ausnimmt und dann fragt
- **THEN** zählen dessen gespeicherte Buchungen nicht mehr, und nichts daraus geht an Haiku

#### Scenario: Zweiter Benutzer
- **WHEN** ein anderer Benutzer nach Ausgaben fragt
- **THEN** sieht er keine Buchungen des ersten

#### Scenario: Suche ausgeschaltet
- **WHEN** der Benutzer die Suche ausschaltet
- **THEN** sind auch die gespeicherten Buchungen gelöscht
