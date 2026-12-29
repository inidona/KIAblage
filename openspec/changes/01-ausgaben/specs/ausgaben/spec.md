## Purpose
Die App beantwortet Fragen nach den eigenen Ausgaben aus Kontoauszügen: nach Kategorien, von der App gerechnet und von groß nach klein sortiert.

## ADDED Requirements

### Requirement: Auswertung einschalten
Die App darf Kontoauszüge nur auswerten, wenn der Benutzer „Ausgaben aus Kontoauszügen auswerten“ unter „Einstellungen“ eingeschaltet hat. Der Schalter gilt je Benutzer, ist anfangs aus und geht nur mit eingeschalteter Suche. Beim Ausschalten muss die App die gespeicherten Buchungen löschen.

#### Scenario: Schalter aus
- **WHEN** der Schalter aus ist und der Benutzer fragt „Wofür gebe ich mein Geld aus?“
- **THEN** kommt die Antwort wie bisher, mit einem Hinweis auf den Schalter, und die App lenkt Haiku nicht gezielt auf Kontoauszüge

#### Scenario: Schalter eingeschaltet
- **WHEN** der Benutzer den Schalter einschaltet, aber keine Frage stellt
- **THEN** geht nichts an Haiku

#### Scenario: Ausschalten
- **WHEN** der Benutzer den Schalter ausschaltet, auch während einer Auswertung
- **THEN** endet die Auswertung, und danach sind keine Buchungen gespeichert

### Requirement: Ausgaben nach Kategorien
Die App muss bei einer Frage nach den eigenen Ausgaben jede Buchung der Kontoauszüge und Kreditkartenabrechnungen (nur PDF) im gefragten Zeitraum genau einer Kategorie zuordnen: Wohnen, Haus und Garten, „Strom, Heizung und Wasser“, Lebensmittel, Einkauf, Auto, Bahn und Bus, Versicherungen, Gesundheit, Kinder und Schule, Telefon und Internet, Freizeit, Urlaub, Steuern und Gebühren, Kredite, Bargeld, Sonstiges. Nennt die Frage keinen Zeitraum, gelten die letzten 12 Monate, für die es Auszüge gibt. Sie muss die Kategorien nach Betrag absteigend zeigen, mit Anteil an den Ausgaben. Beträge, Anteile und Reihenfolge muss die App berechnen, nicht Haiku. Zeitraum und benutzte Auszüge stehen dabei.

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

#### Scenario: Kosten zu einem Thema
- **WHEN** der Benutzer fragt „Wie hoch waren meine Gesundheitskosten 2024?“, auch direkt nach einer Auswertung
- **THEN** kommt die Antwort wie bisher aus den einzelnen Belegen, nicht aus Kontoauszügen, denn nur Fragen nach dem Ausgeben („Wofür gebe ich Geld aus“, „meine Ausgaben“) führen zur Auswertung

#### Scenario: Keine Auszüge
- **WHEN** es für den Zeitraum keinen lesbaren Kontoauszug gibt
- **THEN** sagt die App das und nennt keine Ausgaben

#### Scenario: Noch nicht alles eingelesen
- **WHEN** die Suche noch nicht alle Dokumente eingelesen hat
- **THEN** steht bei der Auswertung, dass Auszüge fehlen können

### Requirement: Nachfragen zu einer Kategorie
Die App muss Fragen nach einer einzelnen Kategorie beantworten und deren Buchungen nach Empfänger zusammengefasst zeigen, den größten Betrag zuerst. Nennt die Frage keinen Zeitraum, gilt der der zuletzt gezeigten Auswertung. Nach einer Auswertung muss die App eine Nachfrage selbst erkennen, wenn sie den Namen genau einer Kategorie oder einen seiner Teile, z. B. „Strom“, als ganzes Wort enthält, keinen Zeitraum nennt und wie eine Nachfrage klingt („Was ist …“, „Und …“, nur der Name) und derselbe Root-Ordner gewählt ist. Fragen wie „Wo ist der Kaufvertrag vom Haus?“ sind keine. Ist der Zeitraum schon ausgewertet, muss sie ohne Haiku antworten, auch bei erreichtem Monatsbudget. Sonst gilt sie als neue Frage.

#### Scenario: Was steckt in Sonstiges
- **WHEN** der Benutzer nach einer Auswertung fragt „Was ist Sonstiges genau?“
- **THEN** sieht er die Empfänger in „Sonstiges“ mit Anzahl und Summe für denselben Zeitraum, aufklappbar bis zur einzelnen Buchung
- **AND** nichts geht an Haiku

#### Scenario: Kategorie ohne vorherige Auswertung
- **WHEN** der Benutzer als Erstes fragt „Wofür gebe ich beim Auto Geld aus?“
- **THEN** wertet die App die Auszüge aus und zeigt nur die Kategorie „Auto“

### Requirement: Auszüge vollständig lesen
Die App muss einen Kontoauszug vollständig auswerten, bis zu 60 Seiten. Fehlen Seiten, lässt sich ein Auszug nicht lesen oder hält die App ihn zurück, muss sie ihn mit Grund nennen. Fehlen im Zeitraum Monate, muss sie diese je Konto nennen.

#### Scenario: Langer Auszug
- **WHEN** ein Auszug mehr Buchungen enthält, als in eine Anfrage passen
- **THEN** sind trotzdem alle Buchungen in der Auswertung

#### Scenario: Monat fehlt
- **WHEN** für eines von zwei Konten der Auszug vom März fehlt
- **THEN** steht bei der Auswertung, bei welchem Konto der März fehlt

#### Scenario: Seite ohne lesbaren Text
- **WHEN** sich eine Seite eines Auszugs nicht lesen lässt und der Kontostand nicht aufgeht
- **THEN** nennt die Auswertung den Auszug als unvollständig

### Requirement: Mit dem Kontostand vergleichen
Die App muss je Auszug prüfen, ob Anfangssaldo plus alle Buchungen den Endsaldo ergibt. Abweichungen und fehlende Salden muss sie anzeigen.

#### Scenario: Buchung übersehen
- **WHEN** Haiku eine Buchung über 50 € nicht liefert
- **THEN** steht beim Auszug, dass der Kontostand um 50 € nicht aufgeht

### Requirement: Nichts doppelt zählen
Die App darf jede Ausgabe nur einmal zählen. Rechnungen zählen nicht mit. Überschneiden sich Auszüge desselben Kontos, zählt eine Buchung nur einmal. Berühren sie sich nur an einem Tag, zählen dort Buchungen mit anderem Empfänger zusätzlich. Zwei gleiche Buchungen im selben Auszug sind zwei Ausgaben. Es zählt also, wie oft eine Buchung in einem Auszug höchstens vorkommt. Konten muss die App an der ganzen Kontonummer unterscheiden, speichern darf sie davon nur die letzten vier Stellen und ein Kennzeichen, aus dem sich die Nummer ohne den geheimen Schlüssel des Pakets nicht zurückrechnen lässt. Für Gegenkonten speichert sie nur das Kennzeichen. Auszüge ohne erkennbare Kontonummer kann sie nicht abgleichen und muss sie nennen.

#### Scenario: Rechnung und Abbuchung
- **WHEN** es eine Werkstattrechnung und die passende Abbuchung im Auszug gibt
- **THEN** zählt nur die Abbuchung

#### Scenario: Zwei Auszüge überschneiden sich
- **WHEN** ein Monatsauszug und ein Quartalsauszug desselben Kontos dieselbe Buchung enthalten
- **THEN** zählt sie einmal

#### Scenario: Zwei gleiche Buchungen in zwei Auszügen
- **WHEN** Monats- und Quartalsauszug desselben Kontos beide zweimal dieselbe Buchung enthalten
- **THEN** zählt sie zweimal

#### Scenario: Zwei Konten mit gleichen Endziffern
- **WHEN** zwei Konten dieselben letzten vier Stellen haben und eine gleiche Buchung enthalten
- **THEN** zählen beide Buchungen

#### Scenario: Kreditkarte
- **WHEN** die Abrechnung der Kreditkarte und deren Abbuchung vom Girokonto vorliegen
- **THEN** zählen die einzelnen Umsätze der Karte, die Sammelabbuchung nicht

#### Scenario: Abrechnung der Kreditkarte fehlt
- **WHEN** nur die Sammelabbuchung vom Girokonto vorliegt
- **THEN** zählt sie unter „Sonstiges“, mit dem Hinweis, dass die Abrechnung fehlt

#### Scenario: Zahlung und Abrechnung stimmen nicht überein
- **WHEN** Abbuchungen kleiner sind als die Abrechnung der Karte, z. B. mehrere Teilzahlungen, oder die Abrechnung unvollständig gelesen ist
- **THEN** zählen die Umsätze der Karte, und die Auswertung nennt die Abweichung

### Requirement: Umbuchungen, Sparen und Eingänge
Die App darf Umbuchungen auf eigene Konten und Eingänge nicht als Ausgabe zählen. Abgehende Umbuchungen und Zahlungen an die eigene Kreditkarte, deren Umsätze schon zählen, muss sie in einer eigenen Zeile außerhalb der Gesamtausgaben zeigen, damit kein Betrag ohne Erklärung fehlt. Tagesgeld, Sparplan, Depot und andere Geldanlagen stehen in einer eigenen Zeile außerhalb der Gesamtausgaben. Eine Erstattung muss die Kategorie mindern, zu der sie gehört.

#### Scenario: Umbuchung auf ein anderes Girokonto
- **WHEN** Geld auf ein anderes eigenes Girokonto geht
- **THEN** steht es in der Zeile „Umbuchungen“ und nicht in den Gesamtausgaben

#### Scenario: Umbuchung auf ein Konto ohne Auszüge
- **WHEN** zu einer Umbuchung kein Auszug des anderen Kontos passt
- **THEN** sagt die Auswertung, dass Ausgaben von dort fehlen

#### Scenario: Sparplan
- **WHEN** 100 € in einen Sparplan gehen
- **THEN** stehen sie in der Zeile „Sparen“ und nicht in den Gesamtausgaben

#### Scenario: Ware zurückgeschickt
- **WHEN** ein Händler 30 € von einem Einkauf über 100 € erstattet
- **THEN** stehen beim Einkauf 70 €

### Requirement: Jeden Auszug nur einmal bezahlen
Die App muss nach jeder bezahlten Antwort speichern und darf einen Auszug erst erneut an Haiku schicken, wenn sich sein Inhalt oder die Regeln zum Auslesen der Buchungen geändert haben. Das gilt auch, wenn die bezahlte Antwort unbrauchbar war. Fehler, die nichts gekostet haben, versucht sie bei der nächsten Frage erneut. Vor jedem Aufruf muss sie das Monatsbudget prüfen. Solange sie auswertet, zeigt die Seite, wie viele der möglichen Auszüge geprüft sind.

#### Scenario: Zweite Frage
- **WHEN** der Benutzer nach denselben Monaten noch einmal fragt
- **THEN** geht kein Auszug erneut an Haiku

#### Scenario: Auszug umbenannt oder verschoben
- **WHEN** ein ausgewerteter Auszug einen neuen Namen oder Ordner bekommt, auch wenn Drive ihm dabei eine neue ID gibt
- **THEN** geht er nicht erneut an Haiku

#### Scenario: Drive oder Haiku kurz weg
- **WHEN** ein Auszug wegen einer Störung nicht ausgewertet werden konnte
- **THEN** nennt ihn die Auswertung, und bei der nächsten Frage versucht die App ihn erneut

#### Scenario: Zwei Fragen gleichzeitig
- **WHEN** während einer Auswertung eine zweite Frage dieselben Auszüge braucht
- **THEN** geht kein Auszug doppelt an Haiku

#### Scenario: Budget reicht nicht für alle
- **WHEN** das Monatsbudget nach fünf von zwölf Auszügen erreicht ist
- **THEN** zeigt die App die Auswertung der fünf und nennt die fehlenden

#### Scenario: Neustart während der Auswertung
- **WHEN** die App mitten in einem langen Auszug neu startet und der Benutzer die Frage wiederholt
- **THEN** geht es beim ersten fehlenden Teil weiter

### Requirement: Schutz der Kontodaten
Die App darf nur sichtbare Dokumente des angemeldeten Benutzers auswerten und nichts aus ausgenommenen Ordnern. Den ganzen Text darf sie nur von Dokumenten senden, die als Kontoauszug oder Kreditkartenabrechnung feststehen. Von Scans ohne lesbaren Text dürfen nur Seiten hinausgehen, die Haiku schon vom Einsortieren kennt. Allen lesbaren Text des Dokuments muss sie unmittelbar vorher auf Zugangsdaten prüfen, auch wenn Seiten als Bild hinausgehen. Was nur im Bild steht, kann sie nicht prüfen. Volle Kontonummern darf sie auch dann nicht speichern, wenn Haiku sie aus einem Scan abliest. Vor jedem Senden und Speichern muss sie Freigabe, Suche, Root-Ordner und Ausnahmen neu prüfen. Gespeicherte Buchungen dürfen nicht in der Sicherung stehen. Sie werden gelöscht, wenn kein Dokument mit diesem Inhalt mehr in einem überwachten, nicht ausgenommenen Ordner liegt, ein Administrator die Freigabe unter „Berechtigungen“ entzieht, der Benutzer die Auswertung oder die Suche ausschaltet oder der Schlüssel des Pakets verloren geht. Beim Deinstallieren muss die App sie löschen. Buchungen dürfen nicht im Protokoll stehen.

#### Scenario: Ordner nachträglich ausgenommen
- **WHEN** der Benutzer den Ordner mit den Auszügen ausnimmt und dann fragt
- **THEN** zählen dessen gespeicherte Buchungen sofort nicht mehr, nichts daraus geht an Haiku, und bei der nächsten Prüfung sind sie gelöscht

#### Scenario: Scan, den Haiku noch nicht kennt
- **WHEN** ein Auszug keinen lesbaren Text hat und Haiku ihn noch nie gelesen hat
- **THEN** geht er nicht an Haiku, und die Auswertung nennt ihn

#### Scenario: Kontonummern
- **WHEN** ein Auszug mit lesbarem Text IBANs oder vollständige Kartennummern enthält
- **THEN** bekommt Haiku davon nur die letzten vier Stellen

#### Scenario: Langer Scan, den Haiku teilweise kennt
- **WHEN** Haiku von einem Scan mit 20 Seiten beim Einsortieren 15 gelesen hat
- **THEN** gehen höchstens diese 15 hinaus, und die Auswertung nennt den Auszug als unvollständig

#### Scenario: Kein Auszug, nur ähnlicher Name
- **WHEN** ein älteres Dokument „Kreditkarte“ im Namen trägt, aber ein Vertrag ist
- **THEN** geht höchstens seine erste Seite an Haiku, und es zählt nicht zu den Ausgaben

#### Scenario: Auszug mit erkannten Zugangsdaten
- **WHEN** die App in einem Auszug Zugangsdaten vermutet und der Benutzer ihn nicht freigegeben hat
- **THEN** geht er nicht an Haiku, die Auswertung nennt ihn ohne den Fund, und er lässt sich mit „Trotzdem an Haiku senden“ freigeben

#### Scenario: Zweiter Benutzer
- **WHEN** ein anderer Benutzer nach Ausgaben fragt
- **THEN** sieht er keine Buchungen des ersten

#### Scenario: Suche ausgeschaltet
- **WHEN** der Benutzer die Suche ausschaltet, auch während einer Auswertung
- **THEN** endet die Auswertung, und danach sind keine Buchungen gespeichert
