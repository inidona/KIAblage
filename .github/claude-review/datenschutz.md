# Review-Schwerpunkt: Datenschutz

Die App liest private Unterlagen: Arztrechnungen, Verträge, Kontoauszüge, Bescheide. Du prüfst, **was die NAS verlässt, was gespeichert wird und was das Repo verrät**. Der Maßstab ist der Abschnitt „Datenschutz und Sicherheit“ in `README.md`: Was dort versprochen ist, muss der Code halten.

## Vorgehen
Verfolge jeden Weg zu Haiku (`haiku.py` und alle Aufrufer) und liste in der Zusammenfassung auf: `Aufruf | was genau wird gesendet | welche Prüfung davor`. Auch indirekt: Ordnerliste, Beispiele aus Gelerntem, Dateinamen und Labels verraten ebenfalls etwas.

## Prüfe
- **Ausgenommene Ordner** gehen nie an Haiku, auch nicht als Name in einer Ordner- oder Dokumentliste, und stehen nicht im Suchindex.
- **Zugangsdaten:** `guard.py` prüft jeden lesbaren Text, bevor er gesendet wird, außer der Benutzer hat das Dokument freigegeben oder die Prüfung ausgeschaltet. Fotos und Scans ohne Text kann es nicht prüfen, das steht so in `README.md`. Suche nach Wegen daran vorbei: anderer Dateityp, Name statt Inhalt, älteres Dokument, Antwort auf eine Frage, erneuter Versuch. Fehlen übliche deutsche oder englische Begriffe für Passwörter und Codes?
- **Fotos:** Klar normale Fotos verlassen die NAS nie, außer der Benutzer wählt „Ist ein Dokument“. `photo.py` entscheidet lokal, nur erkannte Dokumente und Zweifelsfälle gehen an Haiku.
- **Suche:** „Suchen“ bleibt vollständig auf der NAS. Nur „Frage beantworten“ sendet etwas, und die Oberfläche sagt vorher, was.
- **Nur das Nötige:** Schickt die Änderung mehr Text, Seiten oder Namen als für den Zweck nötig?
- **Protokoll und Fehlermeldungen:** Keine Inhalte aus Dokumenten, keine gefundenen Passwörter, keine Zugangsdaten.
- **Löschen:** Suche ausschalten, Root-Ordner entfernen, Freigabe entziehen und Deinstallieren entfernen, was `README.md` verspricht, auch aus Index und Zwischendateien. Gelerntes bleibt absichtlich erhalten. Bleibt durch die Änderung mehr liegen als vorher?
- **Andere Empfänger:** Keine neue Verbindung nach außen (Statistik, Schriften, Update-Abfrage) ohne Eintrag in `README.md`.
- **README aktuell:** Sendet, speichert oder verschont die Änderung etwas anders als beschrieben? Nenne den Satz, der angepasst werden muss.
- **Dieses Repo ist öffentlich:** Keine echten Namen, Firmen, Adressen, Dokumentnamen, Kundennummern oder Schlüssel in Code, Tests, Bildern und Doku. Bilder ansehen. Findest du etwas, nenne nur die Stelle und wiederhole den Inhalt nicht im Kommentar.

Melde nur konkrete Lücken mit Datei und Zeile. Keine Rechtsberatung.
