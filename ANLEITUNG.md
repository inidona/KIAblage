# KI-Ablage 0.6.0 – Installation und Probe

Voraussetzung: DSM 7, Synology Drive Server, aktivierter Benutzer-Home-Dienst.

## Installieren oder aktualisieren
1. Paketzentrum → „Manuelle Installation“ → `KIAblage-0.6.0-0014.spk`. Eine ältere Version wird aktualisiert, Einstellungen und Gelerntes bleiben erhalten.
2. DSM im Browser neu laden und „KI-Ablage“ im Hauptmenü öffnen. Eine eigene Anmeldung gibt es nicht mehr.
3. Als Administrator ganz unten festlegen, wer die App außer den Administratoren benutzen darf.

## Einrichten (jeder Benutzer für sich)
1. **DSM-Konto:** eigenes DSM-Passwort speichern, damit die App im Hintergrund arbeiten kann. Danach verschwindet das Eingabefeld. Nach einer Passwortänderung in DSM hier „Passwort ändern“ wählen.
2. **Einstellungen** und **Root-Ordner:** eigenen API-Key und Ordner eintragen, noch ohne „App einschalten“, dann unten „Übernehmen“.
3. **Selbsttest:** „Selbsttest starten“. Alle Zeilen außer der Sofortmeldung müssen „In Ordnung“ sein. Sonst Protokoll und fehlgeschlagene Zeile weitergeben.
4. App einschalten und Dokumente direkt in den Root-Ordner legen, für die Probe nur Kopien.

## Sofortmeldung statt regelmäßiger Prüfung
Der Paketbenutzer `KIAblage` braucht Leserecht auf den Ordner. Der Selbsttest nennt den ersten Ordner, an dem es fehlt.
- **Teamordner:** Systemsteuerung → Freigegebener Ordner → Bearbeiten → Berechtigungen → „Interner Systembenutzer“ → `KIAblage` auf „Nur Lesen“.
- **Meine Ablage:** Das Recht ist auf `homes`, den Benutzerordner und `Drive` nötig. Ob DSM das zulässt, ist noch nicht erprobt.

Danach „Jetzt prüfen“ klicken. Ohne das Recht gilt der Abstand aus den Einstellungen.

## Ordnerstruktur
Pro Root-Ordner wählbar:
- **Jahr / Dokumentart / Thema**, z. B. `2026/Rechnungen/Haus/Garten`. Gelernt wird das Thema, Jahr und Dokumentart setzt die App. Jeder Arzt bekommt einen eigenen Ordner, z. B. `2026/Rechnungen/Ärzte/Dr. Müller Zahnarzt`. Steht kein Datum im Dokument, zählt das Dateidatum.
- **Meine vorhandenen Ordner**: Die App benutzt nur deine Struktur.

Nach einem Wechsel legt „Alle neu einsortieren“ die Dokumente neu ab. Leere alte Ordner bleiben stehen.

Dateinamen bestehen aus Anbieter, Titel und Datum, z. B. `Muster Handwerk Regalmontage 2025-09-01.pdf`.

Legst du eine Datei zurück direkt in den Root-Ordner, sortiert die App sie neu ein. Nur nach „Rückgängig“ bleibt sie dort liegen.

## Fotos
Liegt ein Bild direkt im Root-Ordner, prüft die App auf der NAS, ob es ein Dokument zeigt (JPG, PNG, WEBP, HEIC vom iPhone).
- **Dokument:** geht an Haiku, wird zur durchsuchbaren PDF und einsortiert. Das Foto liegt in `_Backup`.
- **Nicht eindeutig:** geht ebenfalls an Haiku. Sagt Haiku „kein Dokument“, bleibt das Foto unverändert liegen.
- **Normales Foto:** bleibt liegen und verlässt die NAS nicht. Soll es doch einsortiert werden: unter „Dokumente“ auswählen und „Ist ein Dokument“ klicken. Das geht auch mit mehreren auf einmal.

Ein Foto wird eine PDF. Mehrere Seiten werden nicht zusammengefügt.

## Steuerordner
Bei der Struktur „Jahr / Dokumentart / Thema“ kommt von jedem steuerlich relevanten Dokument eine Kopie nach `JJJJ/Steuer`, sortiert nach Steuerjahr. Das Original bleibt am normalen Platz. Kopien passen sich nicht an, wenn du das Original später bearbeitest. Nicht mehr passende Kopien liegen in `_Backup/Alte Steuerkopien`.

## Gut zu wissen
- Ein eigener DSM-Port wird meist erkannt. Sonst als `"dsm_port": 1234` in `/var/packages/KIAblage/var/global.json` eintragen und das Paket neu starten.
- DSM-Passwort und API-Key jedes Benutzers liegen unverschlüsselt auf der NAS. Lesen können sie nur die App und root. Beim Deinstallieren werden sie gelöscht.
- Einen Teamordner kann nur ein Benutzer verwalten, und nur er sieht dort die Labels.
- Bei langen PDFs liest Haiku zum Einordnen die ersten 15 Seiten, bei Textdateien die ersten 60.000 Zeichen. Durchsuchbar werden bis zu 60 Scan-Seiten.
- Verarbeitete Dokumente bleiben dauerhaft in der Liste, das Protokoll behält die letzten 2.000 Einträge. Beides lässt sich durchsuchen und filtern.
- „Rückgängig“ stellt Ort, Name und Labels wieder her. Die Fassung ohne Textebene liegt in `_Backup`.

## Entwickeln
Siehe [README.md](README.md).
