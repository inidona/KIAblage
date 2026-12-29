# Datenschutz

## Purpose
Die App liest private Unterlagen. Diese Spec legt fest, was die NAS nie verlässt und wie Zugangsdaten geschützt sind. Fotos: Spec `fotos`. Suche: Spec `suche`.

## Requirements

### Requirement: Ausgenommene Ordner
Die App darf Dateien in ausgenommenen Ordnern nicht lesen, nicht an Haiku schicken und nicht in den Suchindex aufnehmen.

#### Scenario: Frage bei ausgenommenem Ordner
- **WHEN** der Benutzer eine Frage stellt und ein Ordner ausgenommen ist
- **THEN** stehen dessen Dokumente nicht in der Liste, die Haiku bekommt

### Requirement: Zugangsdaten zurückhalten
Die App muss PDFs mit Text, Office- und Textdateien vor dem Senden mit festen Mustern auf Passwörter, PINs, API-Keys, private Schlüssel und Wiederherstellungs-, Aktivierungs- und Einladungscodes prüfen. Gültige IBANs zählen nicht als Code. Ein Treffer darf nicht an Haiku gehen. Der Benutzer kann ein Dokument freigeben oder die Prüfung ausschalten.

#### Scenario: Dokument mit Passwort
- **WHEN** ein Textdokument mit einem Passwort direkt im Root-Ordner liegt
- **THEN** geht es nicht an Haiku und liegt mit Hinweis in `_Inbox`

#### Scenario: Dokument mit Passwort im Unterordner oder Fotoordner
- **WHEN** ein solches Dokument in einem Unterordner liegt, der nicht einsortiert wird, oder der Root-Ordner ein anderes Ziel hat
- **THEN** bleibt es liegen, und unter „Dokumente“ steht der Hinweis

#### Scenario: Fehlalarm
- **WHEN** der Benutzer „Trotzdem an Haiku senden“ wählt
- **THEN** wird das Dokument normal ausgelesen

### Requirement: Funde nicht protokollieren
Die App darf gefundene Zugangsdaten weder ins Protokoll noch in eine Meldung schreiben.

#### Scenario: Eintrag im Protokoll
- **WHEN** ein Dokument wegen eines Passworts zurückgehalten wird
- **THEN** nennt das Protokoll den Grund, aber nicht den Fund

### Requirement: Eigene Zugangsdaten verschlüsseln
Die App muss DSM-Passwort, API-Key und Gerätekennung verschlüsselt speichern und den Schlüssel in einem anderen Verzeichnis ablegen. Beim Deinstallieren löscht sie Zugangsdaten und Schlüssel.

#### Scenario: Einstellungsdatei kopiert
- **WHEN** jemand nur `config.json` kopiert
- **THEN** kann er Passwort und API-Key daraus nicht lesen

## Entscheidungen

| Entscheidung | Grund |
|---|---|
| Fotos lokal prüfen | Private Bilder sollen die NAS nicht verlassen |
| Feste Muster in `guard.py` statt eines Modells | Läuft auf der NAS ohne weiteres Modell |
| Schlüssel in `secret.key` im Home-Verzeichnis des Pakets, ersatzweise in `var` | Schützt eine einzeln kopierte Einstellungsdatei, nicht vor Root. Bildet auch das Kennzeichen der Konten für die Ausgaben. Einen dokumentierten Passwortspeicher für fremde Pakete haben wir bei DSM nicht gefunden. |

## Risiken

- Was die App gelernt hat, bevor ein Ordner ausgenommen wurde (Ordnername und ausgelesene Angaben), kann bei der Ordnerwahl für ähnliche Dokumente weiter an Haiku gehen.
- Feste Muster finden nicht alles. Den Text von Fotos und Scans liest erst Haiku, dort greift die Prüfung nicht.
- Wer Root-Zugriff auf die NAS hat, kommt an die Zugangsdaten, weil die App ohne den Benutzer arbeiten muss.
- `suche.db` enthält den Text der Dokumente und auf Wunsch die Buchungen aus Kontoauszügen (Spec `ausgaben`) unverschlüsselt im geschützten Verzeichnis des Pakets. Beim Deinstallieren wird sie gelöscht. Die Datenbank `ki-ablage.db` löschen die Skripte nicht selbst. Ob DSM das übernimmt, ist nicht geprüft.
