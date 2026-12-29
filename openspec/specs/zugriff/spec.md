# Zugriff und Benutzer

## Purpose
Wer die App benutzen darf, wie sie sich anmeldet und wie die Benutzer voneinander getrennt sind.

## Requirements

### Requirement: Anmeldung über DSM
Die App darf den Benutzer nur über `authenticate.cgi` von DSM bestimmen, nie über einen Wert aus dem Browser. Eine eigene Anmeldung gibt es nicht.

#### Scenario: Nicht angemeldet
- **WHEN** jemand die Seite ohne gültige DSM-Sitzung aufruft
- **THEN** führt die App keinen Befehl aus

### Requirement: Freigabe durch Administratoren
Die App muss Administratoren immer zulassen, dazu die unter „Berechtigungen“ angehakten Benutzer, auf Wunsch alle DSM-Benutzer oder die Mitglieder einer vorhandenen DSM-Gruppe. Sie prüft das vor jedem Befehl der Oberfläche und vor jedem Dokument.

#### Scenario: Freigabe entzogen
- **WHEN** ein Administrator einem Benutzer unter „Berechtigungen“ die Freigabe entzieht
- **THEN** bearbeitet die App für ihn kein weiteres Dokument
- **AND** sein DSM-Passwort, die Gerätekennung und sein Suchindex werden gelöscht

### Requirement: Getrennte Bereiche
Die App muss jedem Benutzer eigene Einstellungen, Datenbank, Suchindex, API-Key und Monatsbudget geben. Niemand darf den Bereich eines anderen sehen oder ändern.

#### Scenario: Zwei Benutzer
- **WHEN** zwei Benutzer die App verwenden
- **THEN** sieht jeder nur seine Dokumente, sein Protokoll und seine Kosten

### Requirement: Arbeit im Hintergrund
Die App muss sich mit dem einmal gespeicherten DSM-Passwort des Benutzers bei Drive anmelden.

#### Scenario: Passwort in DSM geändert
- **WHEN** der Benutzer sein DSM-Passwort ändert
- **THEN** arbeitet die App erst weiter, wenn er es unter „DSM-Konto“ erneuert hat

## Entscheidungen

| Entscheidung | Grund |
|---|---|
| Passwort einmal speichern | Labels gehören zum Drive-Konto, und eine DSM-Sitzung läuft ab |
| Keine eigene DSM-Gruppe | Eine Gruppe anlegen kann das Paket nicht, die Doku von Synology sieht das nicht vor. Vorhandene Gruppen liest `hub.py` lokal mit `id`. |
| Nicht über die Anwendungsberechtigungen von DSM | Auf DSM 7.4.1 durften nur Administratoren die Regeln lesen (`SYNO.Core.AppPriv.Rule`, sonst Fehler 105), und ein gesperrter Eintrag blieb in der Sitzung eines Administrators sichtbar. |

## Risiken

- Nimmt man jemanden nur in DSM aus der freigegebenen Gruppe, arbeitet die App für ihn nicht weiter. Passwort, Gerätekennung und Suchindex bleiben dann aber gespeichert.
- Der API-Key bleibt nach dem Entziehen der Freigabe gespeichert.
