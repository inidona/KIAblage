# KI-Ablage 0.7.10 – Installation und Probe

Voraussetzung: NAS mit Intel- oder AMD-Prozessor (64 Bit), DSM 7, Synology Drive Server, aktivierter Benutzer-Home-Dienst. Auf Modellen mit ARM-Prozessor lässt sich das Paket nicht installieren.

## Installieren oder aktualisieren
**Über die Paketquelle:** Paketzentrum → „Einstellungen“ → „Paketquellen“ → „Hinzufügen“, Name `KI-Ablage`, Adresse `https://inidona.github.io/KIAblage/index.json`. Danach steht KI-Ablage unter „Community“, neue Versionen erscheinen als Update. DSM warnt vor einem Paket von Dritten, weil es nicht von Synology signiert ist. Weiter bei Schritt 2.

**Von Hand:**
1. Paketzentrum → „Manuelle Installation“ → `KIAblage-0.7.10-0041.spk`. Eine ältere Version wird aktualisiert, Einstellungen und Gelerntes bleiben erhalten.
2. DSM im Browser neu laden und „KI-Ablage“ im Hauptmenü öffnen. Eine eigene Anmeldung gibt es nicht mehr.
3. Als Administrator unter „Berechtigungen“ die Benutzer anhaken, die die App benutzen dürfen, und speichern. Administratoren dürfen immer. Wer eine DSM-Gruppe oder Domänenbenutzer hat, trägt sie dort unter „Domänenbenutzer oder DSM-Gruppe“ ein.

## Einrichten (jeder Benutzer für sich)
1. **DSM-Konto:** eigenes DSM-Passwort speichern, damit die App im Hintergrund arbeiten kann. Danach verschwindet das Eingabefeld. Nach einer Passwortänderung in DSM hier „Passwort ändern“ wählen.
2. **Einstellungen** und **Root-Ordner:** eigenen API-Key und Ordner eintragen, noch ohne „App einschalten“, dann unten „Übernehmen“.
3. **Selbsttest:** „Selbsttest starten“. Alle Zeilen außer der Sofortmeldung müssen „In Ordnung“ sein. Sonst Protokoll und fehlgeschlagene Zeile weitergeben.
4. App einschalten und Dokumente direkt in den Root-Ordner legen, für die Probe nur Kopien.

## Sofortmeldung statt regelmäßiger Prüfung
Der Paketbenutzer `KIAblage` braucht Leserecht auf den Ordner. Der Selbsttest nennt den ersten Ordner, an dem es fehlt.
- **Teamordner:** Systemsteuerung → Freigegebener Ordner → Bearbeiten → Berechtigungen → „Interner Systembenutzer“ → `KIAblage` auf „Nur Lesen“.
- **Meine Ablage:** `KIAblage` unter Freigegebener Ordner → `homes` ebenso auf „Nur Lesen“ setzen. Die Ordner darunter erben das Recht normalerweise. Damit kann die App alle Benutzerordner lesen.

**So schnell geht es:** Meist ist ein Dokument etwa eine Minute nach dem Ablegen einsortiert. Drive muss die Datei selbst erst bemerken, das kann länger dauern. Fotos warten 90 Sekunden auf weitere Seiten, gerade geänderte Office-Dateien 10 Minuten. Der Selbsttest misst, ob die Meldung ankommt. Im Protokoll steht je Dokument, nach wie vielen Sekunden Drive es kannte und wann es fertig war.

Danach „Jetzt prüfen“ klicken. Ohne das Recht gilt der Abstand aus den Einstellungen. Dann muss die App jedes Mal alle Unterordner durchsehen. Mit dem Recht liest sie nur Ordner neu, in denen sich etwas geändert hat, und einmal am Tag zur Sicherheit alle. Gerade beim Fotoordner lohnt sich das.

## Ordnerstruktur
Pro Root-Ordner wählbar:
- **Jahr / Thema / Dokumentart** (Vorgabe für neue Ordner), z. B. `2026/Haus/Rechnungen` oder `2026/Ärzte/Dr. Müller Zahnarzt/Rechnungen`. Sonst wie die nächste Struktur. Das Thema „Steuer“ heißt hier „Finanzamt“, weil in `2026/Steuer` die Steuerkopien liegen.
- **Jahr / Dokumentart / Thema**, z. B. `2026/Rechnungen/Haus/Garten`. Gelernt wird das Thema, Jahr und Dokumentart setzt die App. Jeder Arzt bekommt einen eigenen Ordner, z. B. `2026/Rechnungen/Ärzte/Dr. Müller Zahnarzt`, eine Gemeinschaftspraxis einen gemeinsamen. Mahnungen und Post von Verrechnungsstellen kommen in den Ordner der Praxis. Steht kein Datum im Dokument, zählt das Dateidatum.
- **Meine vorhandenen Ordner**: Die App benutzt nur deine Struktur.

**Struktur umstellen:** Unter „Root-Ordner“ auswählen, „Übernehmen“, dann unter „Dokumente“ auf „Alle neu einsortieren“. Alles Einsortierte zieht um, auch von dir Verschobenes, ohne Haiku und ohne Kosten. Leere alte Ordner bleiben stehen, die App löscht nichts.

Dateinamen bestehen aus Anbieter, Titel und Datum, z. B. `Muster Handwerk Regalmontage 2025-09-01.pdf`.

Legst du eine Datei zurück direkt in den Root-Ordner, sortiert die App sie neu ein. Nur nach „Rückgängig“ bleibt sie dort liegen.

## Fotos
Liegt ein Bild direkt im Root-Ordner, prüft die App auf der NAS, ob es ein Dokument zeigt (JPG, PNG, WEBP, HEIC vom iPhone).
- **Dokument:** geht an Haiku, wird zur durchsuchbaren PDF und einsortiert. Das Foto liegt in `_Backup`.
- **Nicht eindeutig:** geht ebenfalls an Haiku. Sagt Haiku „kein Dokument“, bleibt das Foto unverändert liegen.
- **Normales Foto:** bleibt liegen und verlässt die NAS nicht. Soll es doch einsortiert werden: unter „Dokumente“ auswählen und „Ist ein Dokument“ klicken. Das geht auch mit mehreren auf einmal.

Fotografierst du mehrere Seiten kurz nacheinander, verbindet die App sie zu einer PDF. Im Zweifel bleiben sie getrennt. Neue Fotos kommen erst nach 90 Sekunden dran, damit alle Seiten da sind.

Ränder um das Blatt schneidet die App weg und zieht es gerade. Erkennt sie das Blatt nicht sicher, bleibt das Bild, wie es ist.

**Unterordner:** Pro Root-Ordner legst du mit „Auch neue Dateien in Unterordnern einsortieren“ fest, ob auch neue Dateien in Unterordnern einsortiert werden. Beim Fotoordner ist das sinnvoll, weil das Handy oft Unterordner anlegt. Bei Dokumenten lässt du es besser aus, dann bleibt liegen, was du selbst in einen Unterordner legst, und bekommt nur Labels. Was schon in Unterordnern lag, bleibt zunächst liegen.

**Ältere Dateien:** Was schon in Unterordnern lag, bevor du den Ordner hinzugefügt oder die Checkbox eingeschaltet hast, bleibt zunächst liegen. „Ältere Dateien einsortieren“ beim jeweiligen Root-Ordner nimmt auch diese dran. Vorher zeigt die App, wie viele es sind.

**Ausnahmen:** Pro Root-Ordner kannst du Unterordner ausnehmen, dazu gibt es Ausnahmen für alle Ordner. Aus beiden geht nichts an Haiku.

**Passwörter und API-Keys:** Vor dem Senden sucht die App auf der NAS nach Passwörtern, PINs, API-Keys, Wiederherstellungscodes und privaten Schlüsseln. Treffer gehen nicht an Haiku, sondern mit Hinweis nach `_Inbox`. Bei einem Fehlalarm das Dokument markieren und „Trotzdem an Haiku senden“ wählen. Geprüft werden PDFs mit Text, Office- und Textdateien, nicht Fotos und Scans. Feste Muster finden nicht alles: Wirklich Geheimes gehört in einen ausgenommenen Ordner. Abschaltbar unter „Einstellungen“.

**Es passiert nichts?** „Jetzt prüfen“ klicken und ins Protokoll schauen. Dort steht pro Root-Ordner, wie viele Dateien gefunden wurden, wie viele neu sind und warum der Rest liegen bleibt.

**Aus der `_Inbox` verschieben:** Ist die Seite offen, sieht die App etwa alle 20 bis 30 Sekunden nach und aktualisiert die Liste. Was du ganz aus dem Root-Ordner nimmst oder löschst, verschwindet nach etwa zwei Minuten aus „Dokumente“.

**Root-Ordner entfernen:** Seine Einträge verschwinden aus „Dokumente“, die Dateien bleiben in Drive. Fügst du ihn später wieder hinzu, gilt der Inhalt seiner Unterordner als älter.

**Eigener Fotoordner:** Trage unter „Root-Ordner“ den Fotoordner und den Dokumentenordner ein und wähle beim Fotoordner unter „Dokumente einsortieren“ den Dokumentenordner. Dann wandern nur Dokumente hinüber. Das Originalfoto liegt danach in `_Backup` im Dokumentenordner, damit Synology Photos es nicht mehr zeigt. Ein älteres `_Backup` im Fotoordner zieht von selbst nach `_Backup/Aus …` um. Ein gemeinsamer Ordner ist nur auswählbar, wenn er in der Drive-Adminkonsole als Teamordner aktiviert ist.

## Steuerordner
Bei beiden Strukturen mit Jahr kommt von jedem steuerlich relevanten Dokument eine Kopie nach `JJJJ/Steuer`, sortiert nach Steuerjahr. Das Original bleibt am normalen Platz. Als Steuerbeleg zählen z. B. Handwerkerrechnungen, Spenden und Lohnsteuerbescheinigungen, nicht aber Arztrechnungen. Früher falsch markierte Dokumente korrigiert „Neu einsortieren“ (liest sie neu aus, kostet etwas). Kopien passen sich nicht an, wenn du das Original später bearbeitest. Nicht mehr passende Kopien liegen in `_Backup/Alte Steuerkopien`.

## Krankenkassenordner
Für alle, die Rechnungen selbst einreichen: Unter „Root-Ordner“ den Haken „Arztrechnungen und Rezepte für die Krankenkasse sammeln“ setzen. Dann kommt von jeder Arztrechnung, jedem Rezept und jedem Apothekenbeleg eine Kopie nach `JJJJ/Krankenkasse`, sortiert nach Rechnungsdatum. Das Original bleibt beim Arzt. Schon einsortierte Arztrechnungen kommen ohne Haiku nach. Ältere Rezepte erkennt erst „Neu einsortieren“. Mahnungen, Befunde und Kostenvoranschläge zählen nicht.

**Schon eingereicht?** Verschiebe die Kopie in einen Unterordner, z. B. `2026/Krankenkasse/Eingereicht`, oder lösche sie. Sie kommt nicht wieder. Nur ein „Neu einsortieren“ nach dem Löschen legt sie neu an.

## Gut zu wissen
- Ein eigener DSM-Port wird meist erkannt. Sonst als `"dsm_port": 1234` in `/var/packages/KIAblage/var/global.json` eintragen und das Paket neu starten.
- DSM-Passwort und API-Key jedes Benutzers liegen verschlüsselt auf der NAS, der Schlüssel in einem anderen Verzeichnis. Eine kopierte Einstellungsdatei allein verrät also nichts. Wer Root-Zugriff auf die NAS hat, kommt aber an beides, weil die App ohne dich arbeiten muss. Beim Deinstallieren wird beides gelöscht. Ältere Sicherungen oder Snapshots der NAS können Passwort und Key noch im Klartext enthalten.
- Einen Teamordner kann nur ein Benutzer verwalten, und nur er sieht dort die Labels.
- Bei langen PDFs liest Haiku zum Einordnen die ersten 15 Seiten, bei Textdateien die ersten 60.000 Zeichen. Durchsuchbar werden bis zu 60 Scan-Seiten.
- Verarbeitete Dokumente bleiben dauerhaft in der Liste, das Protokoll behält die letzten 2.000 Einträge. Beides lässt sich durchsuchen und filtern.
- „Rückgängig“ stellt Ort, Name und Labels wieder her. Die Fassung ohne Textebene liegt in `_Backup`.

## Entwickeln
Siehe [README.md](README.md).
