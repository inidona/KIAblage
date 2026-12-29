# Suche und Fragen

## Purpose
Der Benutzer findet Dokumente nach Wörtern und nach Sinn und kann Fragen zu ihrem Inhalt stellen.

## Requirements

### Requirement: Suchen nur auf der NAS
Die App muss beim Einlesen und bei „Suchen“ alles auf der NAS berechnen. Dabei darf nichts an Haiku oder einen anderen Anbieter gehen.

#### Scenario: Suche nach Sinn
- **WHEN** der Benutzer nach „Autoversicherung“ sucht
- **THEN** findet er auch die Kfz-Police, samt passender Textstelle, ohne Kosten

#### Scenario: Nichts Passendes
- **WHEN** ein Dokument kein gemeinsames Wort hat und seine Ähnlichkeit unter 0,83 liegt
- **THEN** erscheint es nicht in den Treffern

### Requirement: Was durchsuchbar ist
Die App muss alle Dokumente der Root-Ordner einlesen, auch ältere. Bei PDFs zählen die ersten 60 Seiten. Von Scans ohne Textebene kennt sie nur den Namen und die Angaben von Haiku. Ausgenommene Ordner, `_Backup`, die Kopien, normale Fotos und Dokumente mit vermuteten Zugangsdaten, die der Benutzer nicht freigegeben hat, dürfen nicht im Index stehen.

#### Scenario: Ordner nachträglich ausgenommen
- **WHEN** der Benutzer einen Ordner ausnimmt
- **THEN** zeigt schon die nächste Suche seine Dokumente nicht mehr

#### Scenario: Dokument geändert
- **WHEN** sich Name oder Änderungszeit eines Dokuments ändert
- **THEN** liest die App es neu ein

### Requirement: Einlesen ohne zu stören
Die App muss nach jeder Prüfung ein Dokument nach dem anderen einlesen, mit ebenso langen Pausen dazwischen, höchstens 5 Sekunden.

#### Scenario: Erstes Einlesen
- **WHEN** viele Dokumente noch nicht eingelesen sind
- **THEN** zeigt die Seite den Stand, und schon Eingelesenes ist auffindbar

### Requirement: Suche ausschalten
Die App muss den eingelesenen Text löschen, wenn der Benutzer die Suche ausschaltet.

#### Scenario: Ausschalten
- **WHEN** der Benutzer die Suche unter „Einstellungen“ ausschaltet
- **THEN** ist der eingelesene Text gelöscht

### Requirement: Fragen beantworten
Die App darf nur auf „Frage beantworten“ hin Haiku benutzen. Zuerst bekommt Haiku die Frage und die Liste der sichtbaren Dokumente (Ordner, Name, bei Treffern die Textstelle, höchstens 1.500) und wählt bis zu 30 aus. Danach liest es deren Text, von langen Dokumenten nur Anfang, Fundstelle und Ende. Bei bis zu fünf Scans ohne Text liest es die ersten fünf Seiten der PDF, sofern Haiku sie schon vom Einsortieren kennt. Die Antwort nennt ihre Quellen und zählt zum Monatsbudget.

#### Scenario: Einfache Frage
- **WHEN** der Benutzer fragt „Was hat die Haustür gekostet?“
- **THEN** bekommt er eine kurze Antwort mit Quelle

#### Scenario: Frage nach Zugangsdaten
- **WHEN** der Benutzer nach einem Passwort, einer PIN, einem API-Key oder einem Zugangscode fragt (feste Begriffe in `guard.py`)
- **THEN** antwortet die App selbst, und nichts geht an Haiku

### Requirement: Summen rechnet die App
Haiku muss Beträge einzeln liefern, die Summe muss die App bilden.

#### Scenario: Kosten eines Jahres
- **WHEN** der Benutzer fragt „Wie hoch waren meine Gesundheitskosten 2024?“
- **THEN** stehen alle Beträge einzeln da und darunter die von der App berechnete Summe

## Technik

- `search.onnx` macht aus jedem Textabschnitt (900 Zeichen, höchstens 40 je Dokument) 384 Zahlen. Es ist multilingual-e5-small (MIT), von 118 auf 41 MB gekürzt: Behalten sind nur Wortstücke in lateinischer Schrift und solche aus einem deutschen Korpus (`tools/suchmodell.py`).
- Text und Zahlen liegen je Benutzer in `suche.db`, nicht in der Sicherung, weil sich alles neu einlesen lässt. Die Buchungen aus Kontoauszügen liegen ebenfalls dort (Spec `ausgaben`). Sie neu zu lesen kostet noch einmal, dafür liegen sie nicht in Drive.
- Gesucht wird nach Wörtern (auch als Wortteil) und nach Sinn, beide Ranglisten werden zusammengeführt.
- Ob ein Treffer sichtbar ist, entscheidet bei jeder Suche der aktuelle Stand der Datei.
- Der erste Schritt über die Dokumentliste ist nötig, weil ein Wort wie „Gesundheitskosten“ in keiner Rechnung steht.

## Entscheidungen

| Entscheidung | Grund |
|---|---|
| Eigenes kleines Modell, ohne Vektordatenbank | Anthropic bietet keine Embeddings an, und ein zweiter Anbieter bekäme alle Texte. Bei einigen Tausend Dokumenten vergleicht numpy alle Abschnitte schnell genug. |

## Gemessen

Mit 551 Fragen an 474 Absätze der deutschen Wikipedia (GermanQuAD), nicht an echten Dokumenten:

| Verfahren | Richtiger Absatz auf Platz 1 | unter den ersten 10 |
|---|---|---|
| Nur Sinn, volles Modell | 84,6 % | 96,4 % |
| Nur Sinn, gekürztes Modell | 84,4 % | 96,4 % |
| Wörter und Sinn, wie eingebaut | 92,2 % | 99,5 % |

Mit der Grenze von 0,83 bleiben 92 % der richtigen Treffer, und 76 % der Fragen ohne passenden Text bleiben ohne Ergebnis.

## Risiken

- Den Link `/d/f/<Datei-ID>` zum Öffnen eines Treffers beschreibt Synology nicht. Ein Update von Drive kann ihn ändern.
- Haiku kann bei einer Frage etwas übersehen.
