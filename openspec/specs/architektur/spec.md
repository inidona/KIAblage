# Architektur

## Purpose
Woraus die App besteht, wo sie läuft und welche Grenzen die Technik setzt. Das Verhalten steht in den anderen Specs, die Bedienung in `README.md`.

| Ziel | Bedeutet |
|---|---|
| Nichts geht verloren | Die App löscht keine Dokumente. Originale und alte Kopien liegen in `_Backup`. |
| Wenig Handarbeit | Nur unsichere Fälle landen in `_Inbox`. Aus Korrekturen lernt die App. |
| Datenschutz | Ausgenommene Ordner und normale Fotos liest Haiku nie. |
| Kosten im Griff | Budget pro Benutzer und Monat |

## Requirements

### Requirement: Natives Paket
Die App muss als Paket für DSM 7 auf x86-64 laufen, ohne Docker und ohne Root-Rechte, als eingeschränkter Paketbenutzer. Zielgerät ist die DS923+. Fotoerkennung und PDF-Umwandlung bringen Binärteile für Intel und AMD mit.

#### Scenario: NAS mit ARM-Prozessor
- **WHEN** jemand das Paket auf einer NAS mit ARM-Prozessor installieren will
- **THEN** lehnt DSM es ab, weil das Paket `arch="x86_64"` trägt

### Requirement: Python 3.8 und mitgelieferte Bibliotheken
Die App muss mit Python 3.8 aus DSM laufen und darf nur die Standardbibliothek und die Pakete aus `requirements.txt` benutzen: `pypdf`, `typing_extensions`, `pillow`, `pillow-heif`, `numpy`, `onnxruntime`. Binärteile gibt es nur als `manylinux2014` für cp38.

#### Scenario: Binärteil lädt nicht
- **WHEN** sich eine Bibliothek mit Binärteil auf einer NAS nicht laden lässt
- **THEN** läuft die App ohne die Funktion weiter, die sie braucht

### Requirement: Alle Änderungen über Drive
Die App muss Dateien über Drive ändern, nicht direkt im Dateisystem, damit Labels und Synchronisation stimmen.

#### Scenario: Dokument verschoben
- **WHEN** die App ein Dokument verschiebt
- **THEN** ist es auf Mac, Windows und Handy ebenfalls verschoben und behält seine Labels

### Requirement: Stand in einer Datenbank
Die App muss den Stand jeder Datei in SQLite unter der Datei-ID von Drive speichern, nicht in Statusdateien.

#### Scenario: Datei umbenannt
- **WHEN** der Benutzer eine einsortierte Datei innerhalb des Root-Ordners umbenennt oder verschiebt
- **THEN** erkennt die App sie wieder und liest sie nicht erneut aus

### Requirement: Antworten an DSM
`index.cgi` muss immer mit HTTP 200 antworten, weil DSM Fehlerantworten durch eigene Seiten ersetzt.

#### Scenario: Dienst läuft nicht
- **WHEN** der Dienst hinter `index.cgi` nicht erreichbar ist
- **THEN** kommt eine Antwort mit HTTP 200, die den Fehler nennt

## Kontext

```mermaid
flowchart LR
    U([Benutzer]) -->|legt Dateien ab, korrigiert| D[(Synology Drive)]
    U -->|Einstellungen im DSM-Fenster| K[KI-Ablage]
    K <-->|auflisten, umbenennen, verschieben, labeln| D
    K -->|"Dokumente, unklare Fotos, Fragen"| H[Claude Haiku]
    H -->|Angaben, Text, Ordnerwahl| K
    DSM[DSM-Anmeldung] -->|wer ist angemeldet?| K
```

## Bausteine

```mermaid
flowchart TB
    subgraph DSM[DSM im Browser]
        JS[kiablage.js: Fenster] --> UI[ui.html: Seite]
    end
    UI --> CGI[index.cgi: prüft die DSM-Anmeldung]
    CGI -->|Unix-Socket| WEB[web.py: Befehle]
    WEB --> HUB[hub.py: ein Bereich je Benutzer]
    HUB --> ENG[engine.py: Ablauf]
    ENG --> STORE[(store.py: Einstellungen, SQLite)]
    ENG --> WATCH[watch.py: Sofortmeldung]
    ENG --> PHOTO[photo.py: Foto oder Dokument]
    ENG --> DOC[doctext.py: PDF, Office, Textebene]
    ENG --> SEARCH[search.py: Suche]
    ENG --> SPEND[spending.py: Ausgaben]
    SPEND --> SEARCH
    ENG --> DRIVE[drive.py: Drive-API]
    ENG --> HAIKU[haiku.py: Anfragen]
```

## Verteilung

```mermaid
flowchart LR
    subgraph NAS[Synology NAS]
        W[DSM-Webserver] --> C[index.cgi]
        C --> S[Dienst KIAblage]
        S --> DB[("var/users/…<br/>Einstellungen, SQLite")]
        S <--> DR[Synology Drive Server]
    end
    B[Browser] --> W
    S -->|HTTPS| AN[Anthropic API]
    M[Mac, Windows, Handy] <-->|Synchronisation| DR
    G[GitHub Actions] -->|Release .spk| B
    G -->|index.json| Q[Paketquelle auf GitHub Pages]
    Q -->|Updates im Paketzentrum| B
```

## Entscheidungen

| Entscheidung | Grund |
|---|---|
| Erst lokal, dann Haiku | Bekannte Fälle entscheidet die App nach Kundennummer oder früherer Ablage, das spart Kosten |
| Texterkennung durch Haiku | Bessere Ergebnisse als lokale Werkzeuge auf der NAS |
| Bei unsicheren Fotos entscheidet Haiku | Kein Dokument soll liegen bleiben. Die große Masse der Fotos bleibt trotzdem auf der NAS. |
| Datum am Ende des Namens | Dokumente eines Anbieters stehen beieinander |
| Haiku beschreibt beim Auslesen den Zusammenhang | Für die Ordnerwahl sieht Haiku nicht das Dokument, sondern die ausgelesenen Angaben, den Dateinamen, die Ordnerliste und ähnliche frühere Fälle. Ohne den Satz ging z. B. verloren, dass ein Schreiben vom Arbeitgeber kommt, und es landete unter Behörden. Was die üblichen Themen bedeuten, steht darum auch in der Anfrage. |

## Begriffe

| Begriff | Bedeutung |
|---|---|
| Root-Ordner | Ein in der App eingetragener Ordner, den sie überwacht |
| Bestand | Dateien in Unterordnern, die die App nicht anfasst: ältere, bei ausgeschaltetem Schalter auch neue, und selbst Abgelegtes in den Ordnern für Kopien |
| Thema | Der gelernte Teil des Ordners, z. B. `Haus/Garten` |
| Textebene | Unsichtbarer Text in einer PDF, macht Scans durchsuchbar |
