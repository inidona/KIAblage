# Betrieb

## Purpose
Wie die App neue Dateien bemerkt, mit Fehlern und Abbrüchen umgeht und Kosten begrenzt.

## Requirements

### Requirement: Neue Dateien bemerken
Die App muss mit Leserecht auf den Ordner sofort auf neue Dateien reagieren, sonst im eingestellten Abstand. Kennt Drive eine gemeldete Datei noch nicht, sieht sie höchstens 5 Minuten lang alle 10 Sekunden nach, danach bis zu einer Stunde in größeren Abständen.

#### Scenario: Drive kennt die Datei verspätet
- **WHEN** der Kernel eine neue Datei meldet, die Drive erst zwei Minuten später kennt
- **THEN** wird sie bearbeitet, ohne dass der Benutzer etwas tut

#### Scenario: Ohne Leserecht
- **WHEN** dem Paketbenutzer das Leserecht fehlt
- **THEN** gilt der eingestellte Abstand, und der Selbsttest nennt im ersten Root-Ordner die Stelle, an der das Recht fehlt

### Requirement: Große Ordner schonen
Die App muss nach einer Meldung nur den geänderten Ordner bei Drive abfragen. Vollständig liest sie nach dem Start, einmal am Tag, auf „Jetzt prüfen“, nach „Übernehmen“ oder „Neu einsortieren“ und wenn Meldungen verloren gingen. Ohne Leserecht gibt es keine Meldungen, dann liest sie jedes Mal alles. Vorschaubilder in `@eaDir` lösen nichts aus.

#### Scenario: Ein neues Foto in einem großen Fotoordner
- **WHEN** in einem von vielen Unterordnern ein Foto dazukommt
- **THEN** fragt die App nur diesen Unterordner ab, eine Stunde lang bei jeder Prüfung erneut

### Requirement: Jetzt prüfen
„Jetzt prüfen“ muss je Root-Ordner ins Protokoll schreiben, wie viele Dateien gefunden wurden, wie viele neu sind und warum der Rest liegen bleibt.

#### Scenario: Nichts Neues
- **WHEN** der Benutzer „Jetzt prüfen“ klickt und nichts zu tun ist
- **THEN** steht im Protokoll, warum die Dateien liegen bleiben

### Requirement: Abbruch und Neustart
Die App muss nach jedem bezahlten oder ändernden Schritt speichern. Nach einem Abbruch darf sie keinen gespeicherten Schritt noch einmal bezahlen und keine Datei doppelt anlegen. Ausnahme: Die Texterkennung eines Scans beginnt nach einem Abbruch von vorn.

#### Scenario: Stromausfall mitten im Verschieben
- **WHEN** die NAS während des Verschiebens ausfällt
- **THEN** geht es beim nächsten Start am letzten Schritt weiter

### Requirement: Änderungen in Drive prüfen
Die App muss den Ordner nach jedem Anlegen, Umbenennen und Verschieben neu auflisten und das Ergebnis prüfen. Namen wie `2025-09-30 X.pdf` müssen bei den internen Aufrufen durch `as_text()`, weil DSM sie sonst als Zahl liest.

#### Scenario: Drive macht aus dem Namen etwas anderes
- **WHEN** ein Dateiname nach dem Umbenennen nicht stimmt
- **THEN** stellt die App den alten Namen wieder her und schreibt es ins Protokoll

### Requirement: Drive nicht erreichbar
Die App muss Lesen sofort bis zu dreimal versuchen, danach alle 2 Minuten. Keine Datei darf deshalb als fehlerhaft gelten.

#### Scenario: Update von Drive
- **WHEN** Drive wegen eines Updates kurz weg ist
- **THEN** arbeitet die App danach von selbst weiter

### Requirement: Einzelne Fehler
Scheitert Drive an einer einzelnen Datei, muss die App es fünfmal mit wachsendem Abstand versuchen, danach einmal täglich. Die anderen laufen weiter. Beschädigte Dateien kommen sofort nach `_Inbox`.

#### Scenario: Drive lehnt eine Datei ab
- **WHEN** Drive die Änderung an einer Datei fünfmal ablehnt
- **THEN** steht sie als Fehler unter „Dokumente“, alle anderen werden einsortiert

### Requirement: Monatsbudget
Die App muss bei erreichtem Monatsbudget eines Benutzers für ihn pausieren. Eine ausgelesene Datei darf sie nur erneut auslesen, wenn der Benutzer „Neu einsortieren“ wählt und sich die Regeln der App seitdem geändert haben.

#### Scenario: Budget erreicht
- **WHEN** das Monatsbudget erreicht ist
- **THEN** bleiben neue Dateien im Root-Ordner liegen

### Requirement: Offizielle Drive-API mit Ersatz
Die App muss die offizielle Synology Office Suite API nutzen (`/api/SynologyDrive/default/v3`, ersatzweise `v2` und `v1`). Bietet Drive sie nicht an oder lehnt sie einen Aufruf ab, nimmt sie die internen Aufrufe `SYNO.SynologyDrive.*`.

#### Scenario: Ältere Version von Drive
- **WHEN** Drive die offizielle API nicht anbietet
- **THEN** arbeitet die App mit den internen Aufrufen, und der Selbsttest nennt die benutzte Schnittstelle

## Hintergrund

- Listen, die sich nicht geändert haben, merkt sich die App im Arbeitsspeicher (`tree.py`).
- Der Selbsttest misst die Sofortmeldung mit einer echten Datei. Kommt keine an, gilt der eingestellte Abstand.
- Die offizielle API hat einen eigenen Login-Aufruf mit demselben DSM-Konto, die Sitzung geht als Cookie mit.

## Risiken

- Die offizielle Drive-API ist nach Synologys Beschreibung eingebaut. Die internen Aufrufe kann ein DSM-Update ändern.
- Vor der Ordnerwahl und vor dem zweiten Schritt einer Frage prüft die App das Budget nicht noch einmal. Es kann um diesen Aufruf überschritten werden.
- Ein unerwarteter Fehler außerhalb von Drive hält den ganzen Durchlauf 10 Minuten an, nicht nur die eine Datei.
