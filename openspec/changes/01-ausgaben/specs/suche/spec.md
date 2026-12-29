## MODIFIED Requirements

### Requirement: Fragen beantworten
Die App darf nur auf „Frage beantworten“ hin Haiku benutzen. Zuerst bekommt Haiku die Frage und die Liste der sichtbaren Dokumente (Ordner, Name, bei Treffern die Textstelle, höchstens 1.500) und wählt bis zu 30 aus. Danach liest es deren Text, von langen Dokumenten nur Anfang, Fundstelle und Ende. Bei bis zu fünf Scans ohne Text liest es die ersten fünf Seiten der PDF, sofern Haiku sie schon vom Einsortieren kennt. Die Antwort nennt ihre Quellen und zählt zum Monatsbudget. Für Fragen nach den eigenen Ausgaben gilt statt des zweiten Schritts die Spec `ausgaben`, wenn der Benutzer die Auswertung eingeschaltet hat. Nachfragen zu einer Kategorie brauchen auch den ersten nicht.

#### Scenario: Einfache Frage
- **WHEN** der Benutzer fragt „Was hat die Haustür gekostet?“
- **THEN** bekommt er eine kurze Antwort mit Quelle

#### Scenario: Frage nach Zugangsdaten
- **WHEN** der Benutzer nach einem Passwort, einer PIN, einem API-Key oder einem Zugangscode fragt (feste Begriffe in `guard.py`)
- **THEN** antwortet die App selbst, und nichts geht an Haiku

#### Scenario: Frage nach den eigenen Ausgaben
- **WHEN** die Auswertung eingeschaltet ist und der Benutzer fragt „Wofür gebe ich mein Geld aus?“
- **THEN** wertet die App Kontoauszüge aus und zeigt die Ausgaben nach Kategorien
