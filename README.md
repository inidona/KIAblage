<div align="center">

<img src="spk/ui/images/icon_256.png" width="110" alt="KI-Ablage">

# KI-Ablage

**Räumt deine Dokumente in Synology Drive von selbst auf.**<br>
Liest sie mit Claude Haiku, benennt sie um, vergibt Labels und legt sie in den passenden Ordner.

[![Version](https://img.shields.io/github/v/release/inidona/KIAblage?label=Version&color=0b61c4)](https://github.com/inidona/KIAblage/releases/latest)
[![Build](https://img.shields.io/github/actions/workflow/status/inidona/KIAblage/build.yml?branch=main&label=Build)](https://github.com/inidona/KIAblage/actions/workflows/build.yml)
![DSM 7](https://img.shields.io/badge/DSM-7-0b61c4)
![Intel und AMD](https://img.shields.io/badge/NAS-Intel%20%7C%20AMD-555)
![Ohne Docker](https://img.shields.io/badge/Docker-nicht%20n%C3%B6tig-93c01f)
[![MIT-Lizenz](https://img.shields.io/badge/Lizenz-MIT-93c01f)](LICENSE)

[🚀 Installieren](#-installieren) · [⚙️ Einrichten](#️-einrichten) · [🗂️ Ordner](#️-ordnerstruktur) · [📷 Fotos](#-fotos) · [🔒 Datenschutz](#-datenschutz-und-sicherheit) · [❓ Hilfe](#-hilfe)

</div>

<img src="docs/bilder/dokumente.png" alt="Liste der einsortierten Dokumente mit Status, Ordner und Hinweis">

<p align="center"><sub>Alle Namen und Dokumente auf den Bildern sind erfunden.</sub></p>

## ✨ Das macht die App

| Funktion | Was du davon hast |
|---|---|
| 🗂️ **Einsortieren** | Nach Jahr, Thema und Dokumentart, z. B. `2026/Haus/Rechnungen`, oder in deine vorhandenen Ordner |
| 🏷️ **Benennen und labeln** | `Scan_0815.pdf` wird zu `Muster Handwerk Regalmontage 2025-09-01.pdf`, dazu Labels in Drive |
| 📷 **Fotos erkennen** | Abfotografierte Dokumente werden zur PDF, normale Fotos bleiben unberührt auf der NAS |
| 🔎 **Durchsuchbar machen** | Scans bekommen eine Textebene, das Original liegt in `_Backup` |
| 🧭 **Nach Sinn suchen** | „Autoversicherung“ findet auch die Kfz-Police, berechnet nur auf der NAS |
| 💬 **Fragen stellen** | „Was hat die Haustür gekostet?“ beantwortet Haiku aus deinen Dokumenten, mit Quelle |
| 🧾 **Steuer** | Kopien aller steuerlich wichtigen Belege in `2026/Steuer` |
| 🩺 **Krankenkasse** | Auf Wunsch Kopien von Arztrechnungen und Rezepten in `2026/Krankenkasse` |
| 🎓 **Lernen** | Verschiebst du ein Dokument, merkt sich die App das fürs nächste Mal |
| 👥 **Mehrere Benutzer** | Jeder mit eigenem API-Key, eigenen Ordnern und eigenem Monatsbudget |

```mermaid
flowchart LR
    A["📥 Datei landet<br/>in Drive"] --> B{"📷 Normales<br/>Foto?"}
    B -->|ja| C["Bleibt liegen,<br/>verlässt die NAS nicht"]
    B -->|nein| D{"🔒 Passwort oder<br/>Schlüssel gefunden?"}
    D -->|ja| I["📮 _Inbox<br/>mit Hinweis"]
    D -->|nein| E["🤖 Haiku liest<br/>das Dokument"]
    E --> F{"Eindeutig?"}
    F -->|ja| G["🗂️ Umbenannt, gelabelt,<br/>einsortiert"]
    F -->|nein| I
    classDef blau fill:#0b61c4,color:#fff,stroke:#0b61c4
    classDef gruen fill:#93c01f,color:#111,stroke:#93c01f
    classDef gelb fill:#f5c542,color:#111,stroke:#f5c542
    class A,E blau
    class C,G gruen
    class I gelb
```

> [!IMPORTANT]
> **Es wird nie etwas gelöscht.** Originale und alte Kopien liegen in `_Backup`, und „Rückgängig“ stellt Ort, Name und Labels wieder her. Probiere die App trotzdem zuerst mit Kopien aus.

## 🚀 Installieren

**Du brauchst:** eine NAS mit Intel- oder AMD-Prozessor (64 Bit), DSM 7, Synology Drive Server, den aktivierten Benutzer-Home-Dienst und einen API-Key von Anthropic. Auf Modellen mit ARM-Prozessor lässt sich das Paket nicht installieren.

### Über die Paketquelle (empfohlen)

1. Paketzentrum → „Einstellungen“ → „Paketquellen“ → „Hinzufügen“
2. Name `KI-Ablage`, als Adresse:
   ```text
   https://inidona.github.io/KIAblage/index.json
   ```
3. KI-Ablage steht jetzt unter „Community“. Neue Versionen erscheinen dort als Update.

### Von Hand

Die `.spk`-Datei aus dem [neuesten Release](https://github.com/inidona/KIAblage/releases/latest) laden und im Paketzentrum über „Manuelle Installation“ auswählen.

> [!NOTE]
> DSM warnt bei jeder Installation vor einem Paket von Dritten, weil es nicht von Synology signiert ist. Bei einem Update bleiben Einstellungen und Gelerntes erhalten.

### Danach

1. DSM im Browser neu laden und „KI-Ablage“ im Hauptmenü öffnen. Es gilt deine DSM-Anmeldung.
2. Als Administrator unter „Berechtigungen“ die Benutzer anhaken, die die App benutzen dürfen, und speichern. Administratoren dürfen immer. Eine DSM-Gruppe oder Domänenbenutzer trägst du dort unter „Domänenbenutzer oder DSM-Gruppe“ ein.

## ⚙️ Einrichten

Jeder Benutzer einmal für sich:

| Schritt | Seite | Was zu tun ist |
|:---:|---|---|
| 1️⃣ | **DSM-Konto** | Eigenes DSM-Passwort speichern, damit die App im Hintergrund arbeiten kann. Nach einer Passwortänderung in DSM hier „Passwort ändern“ wählen. |
| 2️⃣ | **Einstellungen** und **Root-Ordner** | API-Key und Ordner eintragen, noch ohne „App einschalten“, dann „Übernehmen“. |
| 3️⃣ | **Selbsttest** | „Selbsttest starten“. Alle Zeilen außer der Sofortmeldung müssen „In Ordnung“ sein. |
| 4️⃣ | **Einstellungen** | App einschalten und Dokumente direkt in den Root-Ordner legen, für die Probe nur Kopien. |

<img src="docs/bilder/root-ordner.png" alt="Einstellungen eines Root-Ordners mit Ordnerstruktur und Haken">

### ⚡ Sofort reagieren statt regelmäßig prüfen

Gib dem Paketbenutzer `KIAblage` **Leserecht** auf die Ordner. Dann merkt die App sofort, wenn etwas Neues kommt, und liest nur geänderte Ordner neu. Gerade beim Fotoordner lohnt sich das. Der Selbsttest nennt den ersten Ordner, an dem das Recht fehlt.

- **Teamordner:** Systemsteuerung → Freigegebener Ordner → Bearbeiten → Berechtigungen → „Interner Systembenutzer“ → `KIAblage` auf „Nur Lesen“
- **Meine Ablage:** ebenso beim freigegebenen Ordner `homes`. Die Ordner darunter erben das Recht normalerweise. Die App kann damit alle Benutzerordner lesen.

Danach „Jetzt prüfen“ klicken. Ohne das Recht gilt der Abstand aus den Einstellungen, und die App sieht jedes Mal alle Unterordner durch.

<details>
<summary><b>⏱️ Wie schnell geht es?</b></summary>
<br>

Meist ist ein Dokument etwa eine Minute nach dem Ablegen einsortiert. Drive muss die Datei selbst erst bemerken, das kann länger dauern. Fotos warten 90 Sekunden auf weitere Seiten, gerade geänderte Office-Dateien 10 Minuten. Im Protokoll steht je Dokument, nach wie vielen Sekunden Drive es kannte und wann es fertig war.

</details>

## 🗂️ Ordnerstruktur

Pro Root-Ordner wählbar:

| Struktur | Beispiel |
|---|---|
| **Jahr / Thema / Dokumentart** (Vorgabe) | `2026/Haus/Rechnungen`<br>`2026/Ärzte/Dr. Müller Zahnarzt/Rechnungen` |
| **Jahr / Dokumentart / Thema** | `2026/Rechnungen/Haus/Garten`<br>`2026/Rechnungen/Ärzte/Dr. Müller Zahnarzt` |
| **Meine vorhandenen Ordner** | Die App benutzt nur deine Struktur |

- **Ärzte:** Jeder Arzt bekommt einen eigenen Ordner, eine Gemeinschaftspraxis einen gemeinsamen. Mahnungen und Post von Verrechnungsstellen kommen in den Ordner der Praxis.
- **Jahr:** Es zählt das Datum im Dokument, sonst das Dateidatum. Nennt das Dokument nur einen Monat, z. B. „im November 2026“, endet der Dateiname auf `2026-11`.
- **Auto:** Eine Kfz-Versicherung kommt zu „Auto“, nicht zu „Versicherung“. Nur wenn es keinen Ordner fürs Auto gibt und die App keinen anlegen darf, kommt sie zu den Versicherungen. Legst du sie selbst woanders ab, merkt sich die App das.
- **Finanzamt statt Steuer:** Bei der ersten Struktur heißt das Thema „Steuer“ „Finanzamt“, weil in `2026/Steuer` die Steuerkopien liegen.
- **Neu einsortieren:** Legst du eine Datei zurück direkt in den Root-Ordner, sortiert die App sie neu ein. Nur nach „Rückgängig“ bleibt sie dort liegen.

> [!TIP]
> **Struktur umstellen:** Unter „Root-Ordner“ auswählen, „Übernehmen“, dann unter „Dokumente“ auf „Alle neu einsortieren“. Zwischen den beiden Strukturen mit Jahr zieht alles Einsortierte um, auch von dir Verschobenes, ohne Haiku und ohne Kosten. Leere alte Ordner bleiben stehen.

### 🧾 Steuer

Bei beiden Strukturen mit Jahr kommt von jedem steuerlich wichtigen Dokument eine Kopie nach `JJJJ/Steuer`, sortiert nach Steuerjahr. Das Original bleibt am normalen Platz. Es zählen z. B. Handwerkerrechnungen, Spenden und Lohnsteuerbescheinigungen, nicht aber Arztrechnungen.

> [!WARNING]
> Was steuerlich zählt, schätzt Haiku. Sieh den Ordner vor der Steuererklärung durch.

<details>
<summary><b>Mehr zu den Steuerkopien</b></summary>
<br>

- „Neu einsortieren“ korrigiert falsch markierte Dokumente nur, wenn sich die Regeln der App seitdem geändert haben. Dann liest sie das Dokument neu aus, das kostet etwas.
- Kopien ändern sich nicht mit, wenn du das Original später bearbeitest.
- Nicht mehr passende Kopien liegen in `_Backup/Alte Steuerkopien`.

</details>

### 🩺 Krankenkasse

Für alle, die Rechnungen selbst einreichen: Unter „Root-Ordner“ den Haken **„Arztrechnungen und Rezepte für die Krankenkasse sammeln“** setzen. Von jeder Arztrechnung, jedem Rezept und jedem Apothekenbeleg kommt dann eine Kopie nach `JJJJ/Krankenkasse`, sortiert nach Rechnungsdatum. Mahnungen, Befunde und Kostenvoranschläge zählen nicht.

**Schon eingereicht?** Verschiebe die Kopie in einen Unterordner, z. B. `2026/Krankenkasse/Eingereicht`, oder lösche sie. Sie kommt nicht wieder.

<details>
<summary><b>Mehr zu den Kopien für die Krankenkasse</b></summary>
<br>

- Schon einsortierte Arztrechnungen kommen ohne Haiku nach. Ältere Rezepte erkennt erst „Neu einsortieren“.
- Hast du eine Kopie gelöscht, legt nur „Neu einsortieren“ sie neu an.
- Nicht mehr passende Kopien liegen in `_Backup/Alte Kopien Krankenkasse`.

</details>

## 📷 Fotos

Bei Bildern (JPG, PNG, WEBP, HEIC vom iPhone) prüft die App **auf der NAS**, ob sie ein Dokument zeigen:

| Bild | Was passiert |
|---|---|
| 📄 **Dokument** | Geht an Haiku, wird zur durchsuchbaren PDF und einsortiert. Das Foto liegt in `_Backup`. |
| 🤔 **Nicht eindeutig** | Geht ebenfalls an Haiku. Sagt Haiku „kein Dokument“, bleibt das Foto unverändert liegen. |
| 🏖️ **Normales Foto** | Bleibt liegen und verlässt die NAS nicht. |

- **Mehrere Seiten:** Kurz nacheinander fotografiert, verbindet die App sie zu einer PDF. Im Zweifel bleiben sie getrennt.
- **Zuschneiden:** Ränder um das Blatt fallen weg, und es wird gerade gezogen. Erkennt die App das Blatt nicht sicher, bleibt das Bild, wie es ist.
- **Falsch erkannt?** Unter „Dokumente“ auswählen und „Ist ein Dokument“ klicken, auch mit mehreren auf einmal.

> [!TIP]
> **Handyfotos direkt nutzen:** Trage den Fotoordner und den Dokumentenordner als Root-Ordner ein und wähle beim Fotoordner unter „Dokumente einsortieren“ den Dokumentenordner. Dann wandern nur Dokumente hinüber.

<details>
<summary><b>Mehr zum eigenen Fotoordner</b></summary>
<br>

- Das Originalfoto liegt danach in `_Backup` im Dokumentenordner, damit Synology Photos es nicht mehr zeigt. Ein älteres `_Backup` im Fotoordner zieht von selbst nach `_Backup/Aus …` um.
- Ein gemeinsamer Ordner ist nur auswählbar, wenn er in der Drive-Adminkonsole als Teamordner aktiviert ist.

</details>

## 🧭 Suche

Unter „Suche“ gibst du ein, was du suchst, z. B. `neue Heizung` oder `Handyvertrag`. Die App vergleicht Wörter und Sinn und zeigt die passende Textstelle. Ein Klick auf den Namen öffnet das Dokument in Drive. Hast du mehrere Root-Ordner, grenzt du daneben auf einen davon ein, das gilt auch für Fragen.

**Fragen beantworten:** Mit „Frage beantworten“ statt „Suchen“ bekommst du auf `Was hat die Haustür gekostet?` eine kurze Antwort mit Quelle. Auch Summen gehen, z. B. `Wie hoch waren meine Gesundheitskosten 2024?`. Dann stehen alle Beträge einzeln da, und die App rechnet sie selbst zusammen.

Dafür bekommt Haiku zuerst die Liste deiner Dokumente mit Ordner und Name, bei Treffern samt Textstelle, und wählt aus. Danach liest es den Text von höchstens 30 Dokumenten. Das können auch ältere sein, die sonst nie an Haiku gehen. Es zählt zum Monatsbudget. Die Antwort kann nur berücksichtigen, was in den Root-Ordnern liegt, und Haiku kann etwas übersehen. Prüfe Wichtiges im Dokument.

**Ausgaben nach Kategorien:** Auf `Wofür gebe ich mein Geld aus?` oder `Meine Ausgaben im November 2026` wertet die App deine Kontoauszüge aus. Dafür schaltest du unter „Einstellungen“ einmal „Ausgaben aus Kontoauszügen auswerten“ ein, anfangs ist es aus. Du siehst die Kategorien von groß nach klein, ein Klick zeigt die Buchungen.

<img src="docs/bilder/ausgaben.png" alt="Ausgaben eines Jahres nach Kategorien, mit Anteil, Betrag und den benutzten Kontoauszügen">

Danach kannst du nachfragen, z. B. `Was ist Sonstiges genau?`, das kostet nichts:

<img src="docs/bilder/nachfrage.png" alt="Nachfrage zu Sonstiges: Empfänger mit Anzahl und Summe, aufgeklappt bis zur einzelnen Buchung">

- **Was zählt:** Kontoauszüge und Kreditkartenabrechnungen als PDF, ohne Angabe die letzten 12 Monate, für die es Auszüge gibt. Umbuchungen auf eigene Konten, Zahlungen an die eigene Kreditkarte mit Abrechnung und Sparen zählen nicht als Ausgabe, sie stehen in eigenen Zeilen unter der Summe.
- **Kontrolle:** Die App vergleicht mit dem Kontostand und nennt fehlende Monate und unlesbare Auszüge. Ob eine Buchung in der richtigen Kategorie steht, kann sie nicht prüfen.
- **Was hinausgeht:** Haiku liest die Auszüge vollständig, mit Empfängern und Verwendungszwecken. IBANs und Kartennummern kürzt die App dabei auf vier Stellen, außer bei Scans ohne Text. Alte Kontonummern mit Bankleitzahl bleiben voll, ebenso alles bei anderen Fragen, sonst ginge `Wie lautet meine IBAN?` nicht.
- **Was bleibt:** Die Buchungen liegen unverschlüsselt im geschützten Verzeichnis des Pakets, damit jeder Auszug nur einmal kostet. Schaltest du die Auswertung oder die Suche aus, werden sie gelöscht.

**Gut zu wissen:**

- **Was gefunden wird:** alle Dokumente der Root-Ordner, auch ältere. Bei PDFs zählen die ersten 60 Seiten, bei sehr langen Texten nur der Anfang. Von Scans ohne Textebene und PDFs, deren Text sich nicht auslesen lässt, kennt die Suche nur den Namen und die Angaben von Haiku.
- **Was nicht:** ausgenommene Ordner, `_Backup`, die Kopien für Steuer und Krankenkasse, Fotos und der Inhalt von Dokumenten, in denen vermutlich Passwörter stehen.
- **Erstes Einlesen:** läuft nebenbei und kann bei vielen Dokumenten Stunden dauern. Den Stand zeigt die Seite. Suchen kannst du sofort, gefunden wird aber nur, was schon eingelesen ist.
- **Datenschutz:** Beim Einlesen und bei „Suchen“ bleibt alles auf der NAS und kostet nichts. Nur „Frage beantworten“ nutzt Haiku. Der eingelesene Text liegt unverschlüsselt im geschützten Verzeichnis des Pakets. Schaltest du die Suche unter „Einstellungen“ aus, wird er gelöscht.
- **Grenzen:** Bei einzelnen, seltenen Wörtern kann Unpassendes oben stehen, mehrere Wörter helfen.

## 📁 Unterordner und ältere Dateien

- **Neue Dateien in Unterordnern:** „Auch neue Dateien in Unterordnern einsortieren“ legst du pro Root-Ordner fest. Beim Fotoordner ist das sinnvoll, weil das Handy oft Unterordner anlegt. Bei Dokumenten lässt du es besser aus. Dann bleibt unberührt, was du selbst in einen Unterordner legst: Die App prüft es nicht, vergibt keine Labels und macht keine Kopie für Steuer oder Krankenkasse. Die Suche findet PDFs, Office- und Textdateien trotzdem, Scans ohne Textebene nur über den Namen und Bilder gar nicht. Bei den Strukturen mit Jahr gilt dasselbe auch bei eingeschaltetem Schalter für Dateien, die du selbst in `2026/Steuer` oder `2026/Krankenkasse` legst, außer der Root-Ordner hat ein anderes Ziel.
- **Ältere Dateien:** Was schon vorher in Unterordnern lag, bleibt zunächst liegen. „Ältere Dateien einsortieren“ nimmt auch diese dran und zeigt vorher, wie viele es sind.
- **Ausnahmen:** Unterordner lassen sich pro Root-Ordner oder für alle Ordner ausnehmen. Daraus geht nichts an Haiku.
- **Root-Ordner entfernen:** Seine Einträge verschwinden aus „Dokumente“, die Dateien bleiben in Drive. Fügst du ihn später wieder hinzu, gilt der Inhalt seiner Unterordner als älter.

## 🔒 Datenschutz und Sicherheit

> [!CAUTION]
> Dokumente gehen zum Auslesen an die Schnittstelle von Anthropic, also in die Cloud. Wirklich Geheimes gehört in einen **ausgenommenen Ordner**.

- **Passwortschutz:** Vor dem Senden sucht die App auf der NAS nach Passwörtern, PINs, API-Keys, Wiederherstellungs-, Aktivierungs- und Einladungscodes und privaten Schlüsseln. Das sind feste Muster, sie finden nicht alles. Fragen nach Passwörtern oder Codes gehen gar nicht erst an Haiku. Treffer gehen nicht an Haiku, sondern mit Hinweis nach `_Inbox`. Bei einem Fehlalarm das Dokument markieren und „Trotzdem an Haiku senden“ wählen. Abschaltbar unter „Einstellungen“.
- **Seine Grenzen:** Geprüft werden PDFs mit Text, Office- und Textdateien, **nicht Fotos und Scans**. Feste Muster finden nicht alles.
- **Zugangsdaten:** DSM-Passwort und API-Key liegen verschlüsselt auf der NAS, der Schlüssel in einem anderen Verzeichnis. Eine kopierte Einstellungsdatei allein verrät also nichts. Wer Root-Zugriff auf die NAS hat, kommt aber an beides, weil die App ohne dich arbeiten muss. Beim Deinstallieren wird beides gelöscht, ebenso der eingelesene Text der Suche und die Buchungen.
- **Kontoauszüge:** Alle vollständig liest Haiku nur, wenn du die Auswertung einschaltest und nach deinen Ausgaben fragst. Bei anderen Fragen kann es wie jedes Dokument auch einen Auszug auswählen, siehe [Suche](#-suche). In einem Teamordner können das auch Auszüge anderer sein.
- **Ältere Sicherungen:** Sicherungen oder Snapshots aus der Zeit früher Versionen können Passwort und Key noch im Klartext enthalten.

## ❓ Hilfe

<details>
<summary><b>Es passiert nichts</b></summary>
<br>

„Jetzt prüfen“ klicken und ins Protokoll schauen. Dort steht pro Root-Ordner, wie viele Dateien gefunden wurden, wie viele neu sind und warum der Rest liegen bleibt.

</details>

<details>
<summary><b>Ein Dokument liegt in der <code>_Inbox</code></b></summary>
<br>

Der Grund steht unter „Dokumente“ beim Hinweis. Verschiebe es in den richtigen Ordner, daraus lernt die App. Ist die Seite offen, aktualisiert sich die Liste etwa alle 20 bis 30 Sekunden. Was du ganz aus dem Root-Ordner nimmst oder löschst, verschwindet nach etwa zwei Minuten aus „Dokumente“.

</details>

<details>
<summary><b>Der Selbsttest meldet einen Fehler</b></summary>
<br>

[Melde den Fehler](#-fehler-melden) mit der fehlgeschlagenen Zeile und dem passenden Teil des Protokolls. Entferne vorher Namen und andere private Angaben.

</details>

<details>
<summary><b>DSM läuft auf einem eigenen Port</b></summary>
<br>

Er wird meist erkannt. Sonst als `"dsm_port": 1234` in `/var/packages/KIAblage/var/global.json` eintragen und das Paket neu starten.

</details>

<details>
<summary><b>Grenzen der App</b></summary>
<br>

- Einen Teamordner kann nur ein Benutzer verwalten, und nur er sieht dort die Labels.
- Bei langen PDFs liest Haiku zum Einordnen die ersten 15 Seiten, bei Textdateien die ersten 60.000 Zeichen. Durchsuchbar werden bis zu 60 Scan-Seiten.
- Verarbeitete Dokumente bleiben dauerhaft in der Liste, das Protokoll behält die letzten 2.000 Einträge. Beides lässt sich durchsuchen und filtern.
- Die App nutzt die offizielle API von Synology Drive (Office Suite API). Fehlt sie, etwa bei älteren Versionen, nutzt sie interne Aufrufe von Drive, die ein Update stören kann.

</details>

## 🐞 Fehler melden

Eröffne ein [Issue](https://github.com/inidona/KIAblage/issues/new/choose), auf Deutsch oder Englisch. **Alles dort ist öffentlich:** Entferne vorher Namen, Firmen, Kontonummern und andere private Angaben, auch auf Bildern und im Protokoll.

Claude liest neue Issues und schreibt eine erste Einschätzung dazu. Sie kann falsch sein und verspricht nichts. An viel besuchten Tagen bleibt sie aus. Ob und wann etwas geändert wird, entscheidet der Besitzer des Projekts.

## 🛠️ Entwickeln

Wie die App arbeitet, steht mit Diagrammen und Beispielen in [openspec/specs](openspec/specs). Einstieg: [Architektur](openspec/specs/architektur/spec.md) und [Einsortieren](openspec/specs/einsortieren/spec.md)

```bash
pip download --no-deps --only-binary=:all: --require-hashes --python-version 3.8 --platform manylinux2014_x86_64 -r requirements.txt -d wheels
./build.sh "$PWD/wheels"
./tests/check_package.sh dist/*.spk
python3 tests/test_issues.py
```

Die Tests brauchen keine NAS und keinen API-Key, `tests/fake.py` bildet Drive und Haiku nach. DSM bringt Python 3.8 mit.

GitHub Actions testet und baut bei jedem Push auf `main` und bei Pull-Requests aus diesem Repo, sobald sie „Ready for review“ sind. Im Entwurf prüft stattdessen Claude den Code nach den Aufträgen in `.github/claude-review`. Für Pull-Requests aus Forks läuft beides nicht. Schreibt der Besitzer `@claude` unter ein Issue, legt Claude dazu einen Entwurf an (`issue-beheben.yml`). Eine höhere Versionsnummer in `build.sh` ergibt auf `main` ein neues Release und erneuert die Paketquelle. Die Downloadzahlen für das Paketzentrum kommen von GitHub und werden dort einmal am Tag erneuert (`downloadzahlen.yml`). Die App selbst meldet nichts. Zwischenstände liegen unter „Actions“ beim jeweiligen Lauf.

## 📜 Lizenz

Der Code in diesem Repo steht unter der [MIT-Lizenz](LICENSE).

Das fertige Paket (`.spk`) enthält zusätzlich fremde Bibliotheken unter ihren eigenen Lizenzen: numpy, onnxruntime, Pillow, pypdf, typing_extensions und pillow-heif. Die mitgelieferten Binärteile von pillow-heif stehen insgesamt unter GPLv2, weil sie x265 enthalten. Lizenztexte und Quellen liegen im Paket in den Ordnern `*.dist-info`, soweit die Bibliotheken sie mitliefern. Das Modell für die Suche ist eine gekürzte Fassung von [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) (MIT-Lizenz, Microsoft), erzeugt mit `tools/suchmodell.py`.
