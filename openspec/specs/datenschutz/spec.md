# Datenschutz

## Purpose
Die App liest private Unterlagen. Diese Spec legt fest, was die NAS nie verlässt und wie Zugangsdaten geschützt sind. Fotos: Spec `fotos`. Suche: Spec `suche`.

## Requirements

### Requirement: Ausgenommene Ordner
Die App darf aus ausgenommenen Ordnern nichts an Haiku schicken und nichts in den Suchindex aufnehmen, auch keine Namen in einer Liste.

#### Scenario: Frage bei ausgenommenem Ordner
- **WHEN** der Benutzer eine Frage stellt und ein Ordner ausgenommen ist
- **THEN** stehen dessen Dokumente nicht in der Liste, die Haiku bekommt

### Requirement: Zugangsdaten zurückhalten
Die App muss PDFs mit Text, Office- und Textdateien vor dem Senden mit festen Mustern auf Passwörter, PINs, API-Keys, private Schlüssel und Wiederherstellungs-, Aktivierungs- und Einladungscodes prüfen. Ein Treffer darf nicht an Haiku gehen. Der Benutzer kann ein Dokument freigeben oder die Prüfung ausschalten.

#### Scenario: Dokument mit Passwort
- **WHEN** ein Textdokument ein Passwort enthält
- **THEN** geht es nicht an Haiku und liegt mit Hinweis in `_Inbox`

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
| Schlüssel in `secret.key` im Home-Verzeichnis des Pakets | Schützt eine einzeln kopierte Einstellungsdatei, nicht vor Root. Einen dokumentierten Passwortspeicher für fremde Pakete haben wir bei DSM nicht gefunden. |

## Risiken

- Feste Muster finden nicht alles. Den Text von Fotos und Scans liest erst Haiku, dort greift die Prüfung nicht.
- Wer Root-Zugriff auf die NAS hat, kommt an die Zugangsdaten, weil die App ohne den Benutzer arbeiten muss.
- `suche.db` enthält den Text der Dokumente unverschlüsselt im geschützten Verzeichnis des Pakets. Die Skripte zum Deinstallieren löschen sie und die Datenbank nicht selbst. Ob DSM das übernimmt, ist nicht geprüft.
