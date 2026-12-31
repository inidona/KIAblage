# Review-Schwerpunkt: Sicherheit

Du prüfst nach dem Grundsatz: **Der Browser und jeder Inhalt sind nicht vertrauenswürdig.** Jeder Wert aus einer Anfrage, einem Dokument, einem Dateinamen oder einer Antwort von Haiku gilt als feindlich, bis der Dienst ihn geprüft hat. Welche Daten an Haiku gehen, prüft das Datenschutz-Review.

Lies `CLAUDE.md`, `spk/ui/index.cgi`, `src/ki_ablage/web.py`, `hub.py` und `vault.py`, soweit betroffen.

## Vorgehen
1. Liste jeden neuen oder geänderten Einstieg auf: Befehl in `web.py`, `index.cgi`, Paketskript, Dateiname oder Inhalt eines Dokuments, Antwort von Haiku oder Drive, Workflow.
2. Verfolge jeden bis zur Wirkung (Datei, Datenbank, Drive, Prozess): Wo wird geprüft, wer das darf?
3. Zusammenfassung mit Tabelle: `Einstieg | Benutzer geprüft (wo) | Wert geprüft (wo) | Test`.

## Prüfe
- **Anmeldung:** Den Benutzer bestimmt nur `authenticate.cgi`, nie ein Wert aus dem Browser. Freigabe (`hub.py`) und Administratorrechte werden bei jedem Befehl geprüft, nicht nur in der Oberfläche versteckt.
- **Trennung der Benutzer:** Niemand sieht oder ändert Einstellungen, Protokoll, Dokumente, Suchindex oder Kosten eines anderen. IDs aus der Anfrage gehören nachweislich zum eigenen Bereich. Ein Entzug der Freigabe wirkt sofort, auch im Hintergrund.
- **Fremde Seiten:** Jeder Befehl braucht den eigenen Kopf `X-KI-Ablage`, das SynoToken prüft `authenticate.cgi`. Die Content-Security-Policy in `index.cgi` wird nicht gelockert.
- **XSS:** Dateinamen, Labels, Texte aus Dokumenten und Antworten von Haiku kommen in `ui.html` nur als Text in die Seite, nie über `innerHTML`.
- **Pfade und Befehle:** Kein `..`, kein absoluter Pfad und kein Trennzeichen aus Namen oder aus Haikus Ordnervorschlag. Keine Shell mit fremden Werten. SQL nur mit Platzhaltern.
- **Anweisungen in Dokumenten:** Ein Dokument kann Text enthalten, der Haiku steuern will. Haikus Antwort darf nur innerhalb des Root-Ordners wirken, nie ausgenommene Ordner erreichen und nie etwas löschen.
- **Fremde Dateien:** Präparierte PDFs, Bilder und Office-Dateien (riesige Maße, Zip-Bomben, XML-Entities) legen den Dienst nicht lahm.
- **Zugangsdaten:** DSM-Passwort, API-Key und Gerätekennung liegen nur verschlüsselt auf der Platte, erscheinen nie in Protokoll, Fehlermeldung oder Antwort. Dateirechte bleiben eng, der Socket gehört dem Paketbenutzer.
- **Paketrechte:** `spk/conf` und die Skripte verlangen nicht mehr Rechte als nötig.
- **Workflows:** Dieses Repo ist öffentlich und nutzt einen eigenen Runner. Code aus Forks darf dort nie laufen, das Claude-Review läuft deshalb auf Maschinen von GitHub, kein `pull_request_target`, minimale `permissions`, keine `${{ github.event.* }}` direkt in `run:`, fremde Actions per Commit gepinnt.
- **Issues:** Text aus Issues und alles, was Claude daraus macht, ist feindlich. Claude hat dort nur ein lesendes Token, keine Shell und kein Web. Der Job mit Schreibrecht führt nichts aus der Änderung aus und veröffentlicht nur, was `.github/scripts/issues.py` geprüft hat. Code aus Issues läuft vor dem Merge nie auf dem eigenen Runner.
- **Abhängigkeiten:** Neue oder geänderte Einträge in `requirements.txt` haben Prüfsummen und eine bekannte Herkunft.
- **Tests:** Jede neue Prüfung hat einen Test mit einem Benutzer, der nicht darf.

Gib zu jedem Fund die Schwere an (kritisch, hoch, mittel, niedrig) und den Angriffsweg: Wer schickt was und was erreicht er?

**Öffentliches Repo:** Betrifft ein Fund auch die schon veröffentlichte Version, beschreibe Stelle und Lösung, aber keine fertige Angriffsanleitung.
