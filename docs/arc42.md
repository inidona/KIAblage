# KI-Ablage: Architektur nach arc42

Kurzfassung für alle, die nur wissen wollen, wo ihre Dateien landen: [Abschnitt 6.1](#61-wo-eine-datei-am-ende-liegt).

## 1. Einführung und Ziele

Die KI-Ablage sortiert Dokumente in Synology Drive ohne Handarbeit. Man legt eine Datei in einen konfigurierten Root-Ordner. Die App liest sie mit Claude Haiku aus, benennt sie um, setzt Labels und verschiebt sie.

| Ziel | Bedeutet |
|---|---|
| Nichts geht verloren | Die App löscht keine Dokumente. Originale und alte Kopien liegen in `_Backup`. |
| Wenig Handarbeit | Nur unsichere Fälle landen in `_Inbox`. Aus Korrekturen lernt die App. |
| Datenschutz | Ausgenommene Ordner, für alle oder pro Root-Ordner, und normale Fotos gehen nie an Haiku. |
| Kosten im Griff | Budget pro Benutzer und Monat. Nichts wird doppelt ausgelesen. |

## 2. Randbedingungen

- DSM 7 auf x86-64, Zielgerät DS923+. Das Paket trägt `arch="x86_64"`, weil Fotoerkennung und PDF-Umwandlung Binärteile für Intel und AMD mitbringen; andere Modelle lehnt DSM ab. Installation über das Paketzentrum, kein Docker.
- Python 3.8 aus DSM, dazu nur mitgelieferte Bibliotheken: `pypdf`, `typing_extensions`, `pillow`, `pillow-heif`, `numpy`, `onnxruntime`.
- Der Dienst läuft als eingeschränkter Paketbenutzer ohne Root-Rechte.
- Die App nutzt die offizielle Synology Office Suite API (`/api/SynologyDrive/default/v3`, ersatzweise `v2` und `v1`). Sie hat einen eigenen Login-Aufruf mit demselben DSM-Konto, die Sitzung geht als Cookie mit. Bietet Drive sie nicht an oder lehnt sie einen Aufruf ab, nimmt sie dafür die internen Aufrufe `SYNO.SynologyDrive.*`.

## 3. Kontext

```mermaid
flowchart LR
    U([Benutzer]) -->|legt Dateien ab, korrigiert| D[(Synology Drive)]
    U -->|Einstellungen im DSM-Fenster| K[KI-Ablage]
    K <-->|auflisten, umbenennen, verschieben, labeln| D
    K -->|nur Dokumente| H[Claude Haiku]
    H -->|Angaben, Text, Ordnerwahl| K
    DSM[DSM-Anmeldung] -->|wer ist angemeldet?| K
```

## 4. Lösungsstrategie

- **Drive statt Dateisystem:** Alle Änderungen laufen über Drive, damit Labels und Synchronisation stimmen. Danach listet die App den Ordner neu auf und prüft das Ergebnis.
- **Zentrale Datenbank:** Der Stand jeder Datei steht in SQLite, nicht in Statusdateien. Schlüssel ist die Datei-ID von Drive, darum übersteht sie Umbenennen und Verschieben.
- **Erst lokal, dann Haiku:** Bekannte Fälle entscheidet die App nach Kundennummer oder früherer Ablage. Fotos prüft sie lokal.
- **Schritt für Schritt speichern:** Nach jedem bezahlten oder ändernden Schritt wird der Stand gesichert.

## 5. Bausteine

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
    ENG --> DRIVE[drive.py: Drive-API]
    ENG --> HAIKU[haiku.py: Anfragen]
```

## 6. Laufzeitsicht

### 6.1 Wo eine Datei am Ende liegt

Gilt für die Strukturen mit Jahr. Die Beispiele zeigen „Jahr / Dokumentart / Thema“, bei „Jahr / Thema / Dokumentart“ steht die Dokumentart am Ende, z. B. `2026/Haus/Garten/Rechnungen`. Beim Umstellen verschiebt die App nur (`rearrange`), gelernt ist ohnehin allein das Thema. `Root` ist der konfigurierte Ordner. Hat er ein anderes Ziel, gilt zusätzlich [Abschnitt 6.5](#65-eigener-ordner-für-fotos).

```mermaid
flowchart TD
    A[Neue Datei] --> X{Ausgenommener Ordner?}
    X -->|ja| X1["bleibt liegen, wird nie gelesen"]
    X -->|nein| B{Wo liegt sie?}
    B -->|"im Unterordner, „Unterordner einsortieren“ aus"| L["bleibt dort, bekommt nur Labels"]
    B -->|"direkt im Root"| C{Welche Art?}
    C -->|"Format nicht lesbar, z. B. ZIP"| I["Root/_Inbox<br/>Label Prüfen"]
    C -->|Bild| F{"Lokal geprüft:<br/>Dokument?"}
    F -->|nein| F1["bleibt im Root liegen"]
    F -->|"ja oder vielleicht"| E
    C -->|"PDF, Office, Text"| E[Haiku liest die Angaben aus]
    E --> E1{"Ist es ein Dokument?"}
    E1 -->|"nein, Bild"| F1
    E1 -->|"nein, sonst"| I
    E1 -->|ja| S{"Scan oder Foto?"}
    S -->|ja| B1["Original: Root/_Backup/JJJJ-MM"]
    S -->|ja| O{"Passender Ordner gefunden?"}
    S -->|nein| O
    O -->|"nein oder unsicher"| I
    O -->|ja| Z["Root/2026/Rechnungen/Haus/Garten<br/>Anbieter Titel Datum.pdf"]
    Z --> T{"Steuerlich relevant?"}
    L --> T
    T -->|ja| K["zusätzlich Kopie in Root/2026/Steuer"]
    T -->|nein| N["keine Kopie"]

    classDef ziel fill:#dcfce7,stroke:#15803d,color:#14532d
    classDef pruefen fill:#fef3c7,stroke:#b45309,color:#78350f
    classDef sicher fill:#dbeafe,stroke:#1d4ed8,color:#1e3a8a
    class Z,K,L ziel
    class I,F1,X1 pruefen
    class B1 sicher
```

| Ort | Was dort liegt |
|---|---|
| `Root/` | Neues, das noch bearbeitet wird, normale Fotos und alles nach „Rückgängig“ |
| `Root/JJJJ/Dokumentart/Thema/` | Fertig einsortierte Dokumente. Ärzte haben je einen eigenen Ordner, z. B. `2026/Rechnungen/Ärzte/Dr. Muster Zahnarzt`. Bei Gemeinschaftspraxen zählt die Praxis, auch bei Mahnungen über Verrechnungsstellen. |
| `Root/JJJJ/Steuer/` | Kopien steuerlich relevanter Dokumente. JJJJ ist das Steuerjahr. |
| `Root/_Inbox/` | Nicht lesbar oder nicht sicher zuzuordnen |
| `Root/_Backup/JJJJ-MM/` | Unveränderte Originale von Scans und umgewandelten Fotos |
| `Root/JJJJ/Krankenkasse/` | Nur mit eingeschaltetem Schalter: Kopien von Arztrechnungen, Rezepten und Apothekenbelegen zum Einreichen, nach Rechnungsdatum. Ein Dokument bekommt höchstens eine Kopie, die Krankenkasse geht vor. |
| `Root/_Backup/Alte Kopien Krankenkasse/` | Kopien, die nicht mehr passen |
| `Root/_Backup/Alte Steuerkopien/` | Kopien, die nicht mehr passen |
| `Root/_Backup/KI-Ablage-Sicherung.db` | Tägliche Sicherung der Datenbank, nur bei „Meine Ablage“ |

Bei der Struktur „meine vorhandenen Ordner“ entfallen Jahr und Dokumentart, und es gibt keine Steuerkopien.

### 6.2 Was passiert, wenn der Benutzer eingreift

```mermaid
flowchart TD
    P["Datei einsortiert oder in _Inbox"] --> Q{Was macht der Benutzer?}
    Q -->|"zieht sie in einen Themenordner"| R["bleibt dort<br/>App lernt daraus"]
    R --> R1["Steuerkopie entsteht, falls nötig"]
    Q -->|"zieht sie zurück in den Root"| S["wird neu einsortiert"]
    Q -->|"klickt Rückgängig"| T["zurück in den Root, alter Name<br/>bleibt dort liegen"]
    T --> T1["Steuerkopie: _Backup/Alte Steuerkopien"]
    Q -->|"klickt Neu einsortieren"| S
    F["Zurückgestelltes Foto im Root"] -->|"klickt Ist ein Dokument"| G["wird PDF und einsortiert"]
```

Nach „Rückgängig“ bei einem umgewandelten Foto liegt die PDF im Root. Das Foto bleibt in `_Backup/JJJJ-MM`.

### 6.3 Ein abfotografiertes Dokument

```mermaid
sequenceDiagram
    participant D as Drive
    participant A as KI-Ablage
    participant P as Fotoprüfung (lokal)
    participant H as Haiku
    A->>D: Foto herunterladen
    A->>P: Dokument oder Foto?
    alt normales Foto
        P-->>A: bleibt liegen
    else Dokument oder vielleicht
        P-->>A: Haiku soll es ansehen
        A->>H: verkleinertes Bild ohne Metadaten
        H-->>A: Anbieter, Datum, Art, Steuer
        opt Haiku sagt: kein Dokument
            A->>A: Foto bleibt liegen, Ende
        end
        A->>A: Ränder abschneiden, gerade ziehen
        A->>D: PDF anlegen und prüfen
        A->>D: Foto nach _Backup verschieben
        A->>H: Text der Seite abschreiben
        H-->>A: Text
        A->>D: durchsuchbare PDF speichern
        opt keine sichere Regel aus früherer Ablage
            A->>H: Ordner wählen
            H-->>A: Thema
        end
        A->>D: labeln, umbenennen, verschieben
        opt steuerlich relevant
            A->>D: Kopie nach JJJJ/Steuer
        end
    end
```

Mehrere Fotos, zwischen denen höchstens 5 Minuten liegen, zeigt die App Haiku gemeinsam und fragt, welche zum selben Dokument gehören. Zusammengehörige Seiten werden eine PDF mit bis zu 12 Seiten, im Zweifel bleiben sie getrennt. Damit keine Seite fehlt, wartet die App 90 Sekunden nach dem letzten neuen Bild.

### 6.4 Status einer Datei

```mermaid
stateDiagram-v2
    [*] --> Offen: neu im Root oder Unterordner
    [*] --> Bestand: lag beim Einrichten schon im Unterordner
    Offen --> Einsortiert
    Offen --> Gelabelt: lag im Unterordner
    Offen --> Übersprungen: Unterordner, nicht lesbar
    Offen --> Inbox: unsicher
    Offen --> Foto: kein Dokument
    Offen --> Fehler: nach 5 Versuchen
    Fehler --> Offen: täglich oder nach Neustart
    Foto --> Offen: Ist ein Dokument
    Inbox --> VonDirAbgelegt: in Themenordner gezogen
    Einsortiert --> VonDirAbgelegt: in Themenordner gezogen
    Einsortiert --> Rückgängig
    Inbox --> Rückgängig
    Gelabelt --> Rückgängig
    Rückgängig --> Offen: Neu einsortieren
    Einsortiert --> Offen: zurück in den Root
    Inbox --> Offen: zurück in den Root
    VonDirAbgelegt: Von dir abgelegt
```

### 6.5 Eigener Ordner für Fotos

Ein Root-Ordner kann einen anderen Root-Ordner als Ziel haben. Dann ist er nur Eingang, und es wandern nur klare Dokumente weiter.

```mermaid
flowchart LR
    subgraph Q["Fotos (Ziel: Dokumente)"]
        A[Neue Datei] --> B{"Dokument?"}
        B -->|nein| C["bleibt liegen"]
    end
    B -->|"ja, Fotos als PDF"| E
    B -->|ja| D
    subgraph Z["Dokumente"]
        D["Original: Dokumente/_Backup/JJJJ-MM"]
        E["liegt kurz direkt im Ordner"] --> F["2026/Rechnungen/Haus/Garten"]
        E --> G["_Inbox, wenn der Ordner unklar ist"]
        F --> H["Kopie in 2026/Steuer, falls relevant"]
    end
```

Die Originale liegen im `_Backup` des Ziels, weil Synology Photos sonst jedes abfotografierte Dokument weiter zeigt. Ein älteres `_Backup` im Fotoordner zieht einmalig nach `_Backup/Aus …` um. Bleibt dabei der alte Name stehen (`_Backup/_Backup`), benennt die App ihn später um. Lehnt Drive das Verschieben ab, bleibt das Original im `_Backup` des Fotoordners, und es steht im Protokoll.

Ob das auch für neue Dateien in Unterordnern gilt, regelt pro Root-Ordner der Schalter „Auch neue Dateien in Unterordnern einsortieren“ (`recursive`). Wählt man ein anderes Ziel, geht er von selbst an, beim gleichen Ordner ist er aus. Ist er dort an, holt die App ein lesbares Dokument zuerst in den Root-Ordner und sortiert es dann normal ein. `_Inbox` und `JJJJ/Steuer` sind ausgenommen. Was beim Hinzufügen schon in Unterordnern lag, bleibt liegen, bis der Benutzer „Ältere Dateien einsortieren“ wählt (`adopt`). „Rückgängig“ legt das Dokument in den Zielordner, nicht zurück zu den Fotos.

## 7. Verteilung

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

**Vom Pull Request zum Release:** Im Entwurf prüft Claude die Änderung nach Schwerpunkten (`claude-code-review.yml`, Aufträge in `.github/claude-review`). Es laufen nur die Schwerpunkte, deren Dateien betroffen sind, und nach einem weiteren Push nur für das Geänderte. Ab „Ready for review“ baut und testet `build.yml` das Paket. Ein Merge auf `main` mit neuer Nummer erzeugt das Release und erneuert die Paketquelle.

## 8. Übergreifende Konzepte

- **Anmeldung:** Wer die Seite öffnet, bestimmt allein DSM. Für die Arbeit im Hintergrund speichert jeder Benutzer einmal sein DSM-Passwort. Passwort, API-Key und Gerätekennung liegen verschlüsselt in `config.json`, der Schlüssel getrennt davon im Home-Verzeichnis des Pakets (`secret.key`). Das schützt eine einzeln kopierte Einstellungsdatei, nicht vor Root. Einen dokumentierten Passwortspeicher für fremde Pakete haben wir bei DSM nicht gefunden.
- **Zugriff:** Administratoren immer, dazu angehakte Benutzer und auf Wunsch die Mitglieder einer vorhandenen DSM-Gruppe. Eine Gruppe anlegen kann das Paket nicht, die Doku von Synology sieht das nicht vor. Die Gruppen liest `hub.py` lokal mit `id`, vor jedem Befehl der Oberfläche und vor jedem Dokument. Die Anwendungsberechtigungen von DSM scheiden aus: Auf DSM 7.4.1 durften nur Administratoren die Regeln lesen (`SYNO.Core.AppPriv.Rule`, sonst Fehler 105), und ein gesperrter Eintrag blieb in der Sitzung eines Administrators sichtbar.
- **Mehrere Benutzer:** Jeder hat eigene Datenbank, eigenen API-Key und eigenes Budget. Einen Teamordner verwaltet nur ein Benutzer.
- **Lernen:** Verglichen werden Anbieter, Thema, Person und Kundennummer, nie nur der Absender. Eine Abrechnungsstelle rechnet für viele Ärzte ab.
- **Erkennen neuer Dateien:** Mit Leserecht auf den Ordner sofort, sonst im eingestellten Abstand. Weil Drive neue Dateien oft verzögert kennt, sieht die App alle 10 Sekunden nach, solange eine gemeldete Datei dort fehlt (höchstens 5 Minuten), danach noch bis zu einer Stunde lang in größeren Abständen. Der Selbsttest misst die Meldung mit einer echten Datei. Kommt keine an, gilt der eingestellte Abstand.
- **Abbruch und Neustart:** Jeder Schritt lässt sich wiederholen, ohne doppelt zu zahlen oder Dateien doppelt anzulegen.

- **Foto oder Dokument:** `photo.onnx` ist ein MobileNetV2 (Apache-2.0), dessen letzte Schicht neu trainiert ist: mit Alltagsfotos (COCO, Imagenette), Kassenbelegen (CORD), Scans (SROIE) und selbst erzeugten Briefen und Rechnungen auf Fotohintergründen. Ab 30 % geht ein Bild an Haiku.

- **Zuschneiden:** `sheet.onnx` ist ein kleines, selbst trainiertes Netz (0,7 MB), das die Fläche des Blatts im Foto findet. Daraus entstehen vier Ecken, und die App zieht das Blatt gerade. Zur Gegenprobe rechnet das Netz auch das gespiegelte Bild. Widerspricht es sich oder passt die Fläche nicht zu einem Viereck, bleibt das Bild unverändert. Haiku liest immer das unbeschnittene Bild. Gemessen an 1.000 frisch erzeugten Bildern: 742 beschnitten, bei einem ging mehr als 2 % der Blattfläche verloren (10 %). Von 200 echten Kassenbons wurden 44 beschnitten, die übrigen blieben unverändert, oft weil sie zerknittert sind oder das Bild schon füllen. Trainiert ist es nur mit künstlich erzeugten Dokumentfotos.

- **Große Ordner:** Meldet der Kernel eine Änderung, fragt die App nur diesen Ordner bei Drive ab, eine Stunde lang bei jeder Prüfung erneut, weil Drive neue Dateien oft verspätet kennt. Alle anderen Listen merkt sie sich im Arbeitsspeicher (`tree.py`). Vollständig liest sie nach dem Start, einmal am Tag, auf „Jetzt prüfen“ und wenn Meldungen verloren gingen. Vorschaubilder in `@eaDir` lösen nichts aus. Ohne Leserecht gibt es keine Meldungen, dann liest sie jedes Mal alles.

- **Suche:** `search.onnx` macht aus jedem Textabschnitt (900 Zeichen, höchstens 40 je Dokument) 384 Zahlen. Es ist multilingual-e5-small (MIT), von 118 auf 41 MB gekürzt: Behalten sind nur Wortstücke in lateinischer Schrift und solche aus einem deutschen Korpus (`tools/suchmodell.py`). Text und Zahlen liegen je Benutzer in `suche.db`, nicht in der Sicherung, weil sich alles neu einlesen lässt. Gesucht wird nach Wörtern (auch als Wortteil) und nach Sinn, beide Ranglisten werden zusammengeführt. Ein Dokument ohne gemeinsames Wort zählt nur ab einer Ähnlichkeit von 0,83. Gemessen bleiben damit 92 % der richtigen Treffer, und 76 % der Fragen ohne passenden Text bleiben ohne Ergebnis. Eingelesen wird nach jeder Prüfung, ein Dokument nach dem anderen mit ebenso langen Pausen. Neu gelesen wird, was Namen oder Änderungszeit wechselt. Ob ein Treffer sichtbar ist, entscheidet bei jeder Suche der aktuelle Stand der Datei, darum wirkt eine neue Ausnahme sofort. Haiku ist daran nicht beteiligt.
- **Fragen beantworten:** Nur auf Knopfdruck, in zwei Schritten. Zuerst bekommt Haiku die Frage und die Liste der sichtbaren Dokumente (Ordner, Name, bei Treffern die Textstelle, höchstens 1.500) und wählt bis zu 30 aus. Nur so finden sich alle Belege zu „Gesundheitskosten 2024“, denn das Wort steht in keiner Rechnung. Dann liest es deren Text, von langen Dokumenten nur Anfang, Fundstelle und Ende, und bei bis zu fünf Scans ohne Text die PDF, sofern Haiku sie schon vom Einsortieren kennt. Beträge kommen einzeln zurück, die Summe rechnet die App.

### Vorhaben mit OpenSpec

Größere Vorhaben werden erst beschrieben und freigegeben, dann gebaut. Dafür dient [OpenSpec](https://github.com/Fission-AI/OpenSpec), eingestellt in `openspec/config.yaml`. Der Befehl läuft ohne Installation: `npx @fission-ai/openspec@2 …`

| Mit Vorhaben | Ohne |
|---|---|
| neue Funktion | Fehlerbehebung |
| neue Tabelle oder Schnittstelle | Texte, Aussehen, kleine Anpassung |
| alles, was Datenschutz oder Kosten berührt | Umbau ohne anderes Verhalten |

Alles geschieht auf einem Branch und in einem Pull Request:

1. **Vorschlagen:** `openspec/changes/<nr>-<name>` mit `proposal.md` (warum und was), `specs/` (Verhalten mit prüfbaren Beispielen), `tasks.md` (Schritte) und bei Bedarf `design.md` (Entscheidungen). Offene Entscheidungen stehen als Fragen im Vorschlag. Prüfen mit `openspec validate <nr>-<name>`.
2. **Freigeben:** Der Benutzer liest und korrigiert. Vorher entsteht kein Code.
3. **Umsetzen:** Die Beispiele werden Tests. Weicht die Umsetzung ab, zuerst das Vorhaben anpassen.
4. **Nachdokumentieren:** dieses Dokument und bei geänderter Bedienung `README.md`.
5. **Archivieren:** als letzter Schritt im Entwurf, vor „Ready for review“: `openspec archive <nr>-<name> --skip-specs --yes`.

Die Nummer ist zweistellig, beginnt bei `01` und ist immer um eins höher als die höchste je vergebene, das Archiv eingeschlossen. Umgesetzt wird in dieser Reihenfolge: Specs dürfen vorher entstehen, Code erst, wenn das vorige Vorhaben gemergt ist. Eine andere Reihenfolge legt der Benutzer fest. `openspec/specs` bleibt leer: Wie die App heute arbeitet, steht nur hier.

## 9. Entscheidungen

| Entscheidung | Grund |
|---|---|
| Passwort einmal speichern | Labels gehören zum Drive-Konto, und eine DSM-Sitzung läuft ab |
| Texterkennung durch Haiku | Bessere Ergebnisse als lokale Werkzeuge auf der NAS |
| Fotos lokal prüfen | Private Bilder sollen die NAS nicht verlassen |
| Bei unsicheren Fotos entscheidet Haiku | Kein Dokument soll liegen bleiben. Die große Masse der Fotos bleibt trotzdem auf der NAS. |
| Suche mit eigenem kleinen Modell, ohne Vektordatenbank | Anthropic bietet keine Embeddings an, und ein zweiter Anbieter bekäme alle Texte. Bei einigen Tausend Dokumenten vergleicht numpy alle Abschnitte schnell genug. |
| Datum am Ende des Namens | Dokumente eines Anbieters stehen beieinander |
| Passwörter und Schlüssel erkennt `guard.py` mit festen Mustern | Läuft ohne Modell auf der NAS. Nur bei PDFs mit Text, Office- und Textdateien, denn den Text von Fotos und Scans liest erst Haiku. Der Fund selbst steht nie im Protokoll. |
| Haiku beschreibt beim Auslesen den Zusammenhang | Für die Ordnerwahl sieht Haiku nur die ausgelesenen Angaben. Ohne den Satz ging z. B. verloren, dass ein Schreiben vom Arbeitgeber kommt, und es landete unter Behörden. Was die üblichen Themen bedeuten, steht darum auch in der Anfrage. |
| Steuerkopie nur mit Begründung | Haiku muss nennen, wofür der Beleg in der Steuererklärung gebraucht wird. Handwerkerrechnungen zählen, Arztrechnungen und Bescheinigungen der Krankenkasse für den Arbeitgeber nicht. |
| Steuerordner nach Steuerjahr | Passt zum Label `Steuer JJJJ` |

## 10. Qualität

| Situation | Erwartung |
|---|---|
| Stromausfall mitten im Verschieben | Beim nächsten Start geht es am letzten Schritt weiter |
| Drive ändert einen Dateinamen | Die App bemerkt es, stellt den Namen wieder her und schreibt es ins Protokoll |
| Drive ist kurz weg, z. B. bei einem Update | Lesen wird sofort bis zu dreimal versucht, danach alle 2 Minuten. Keine Datei gilt deshalb als fehlerhaft. |
| Eine einzelne Datei scheitert | Fünf Versuche mit wachsendem Abstand, danach einmal täglich. Die anderen laufen weiter. |
| Budget erreicht | Die App pausiert, neue Dateien bleiben im Root |
| Haiku ist unsicher | `_Inbox` statt falscher Ordner |

Fotoprüfung, gemessen an Bildern, die nicht im Training waren:

| Bilder | Gehen an Haiku |
|---|---|
| 2.928 Alltagsfotos | 3 |
| 150 große, scharfe Fotos | 4 |
| 100 abfotografierte Kassenbelege | 100 |
| 313 gescannte Belege | 313 |
| 400 künstlich erzeugte Dokumentfotos | 400 |

Suche, gemessen mit 551 Fragen an 474 Absätze der deutschen Wikipedia (GermanQuAD), nicht an echten Dokumenten:

| Verfahren | Richtiger Absatz auf Platz 1 | unter den ersten 10 |
|---|---|---|
| Nur Sinn, volles Modell | 84,6 % | 96,4 % |
| Nur Sinn, gekürztes Modell | 84,4 % | 96,4 % |
| Wörter und Sinn, wie eingebaut | 92,2 % | 99,5 % |

Die Tests laufen gegen einen Nachbau von Drive und Haiku, siehe `tests/`.

## 11. Risiken

- Die offizielle Drive-API ist nach Synologys Beschreibung eingebaut. Der Selbsttest nennt, welche Schnittstelle benutzt wird. Die internen Aufrufe als Ersatz kann ein DSM-Update ändern.
- Was steuerlich zählt, schätzt Haiku. Eine Kontrolle vor der Steuererklärung bleibt nötig.
- Steuerkopien ändern sich nicht mit, wenn das Original später bearbeitet wird.
- Die Fotoprüfung kann sich irren. Fälschlich erkannte Fotos gehen an Haiku, bleiben danach aber liegen.
- Fotos werden nur zusammengefasst, wenn sie kurz nacheinander entstanden sind. Eine später fotografierte Seite wird eine eigene PDF.
- Den Link `/d/f/<Datei-ID>` zum Öffnen eines Treffers beschreibt Synology nicht. Ein Update von Drive kann ihn ändern.

## 12. Begriffe

| Begriff | Bedeutung |
|---|---|
| Root-Ordner | Ein in der App eingetragener Ordner, den sie überwacht |
| Bestand | Dateien, die beim Einrichten schon in Unterordnern lagen. Die App lässt sie unangetastet. |
| Thema | Der gelernte Teil des Ordners, z. B. `Haus/Garten` |
| Textebene | Unsichtbarer Text in einer PDF, macht Scans durchsuchbar |
