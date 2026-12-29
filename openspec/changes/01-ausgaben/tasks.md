## 1. Buchungen auslesen

- [ ] 1.1 Die App liest die Kontonummer vor dem Kürzen selbst, nur bei Scans liefert sie Haiku. Haiku liefert je Auszug Zeitraum, Salden und Buchungen mit Kategorie, bei langen Auszügen in Teilen, dazu passende Antworten im Nachbau (`tests/fake.py`). Test: alle Buchungen eines langen Auszugs sind da, unlesbare Seiten werden genannt
- [ ] 1.2 Buchungen in `suche.db` speichern und mit Dokument, Root-Ordner, Ausnahme, Freigabe und Suche löschen, auch während einer Auswertung und beim Deinstallieren. Test je Fall, auch Update einer vorhandenen Datei
- [ ] 1.3 Kontokennzeichen mit Schlüssel bilden. Test: ohne den Schlüssel ergibt dieselbe IBAN ein anderes Kennzeichen
- [ ] 1.4 Budget vor jedem Aufruf prüfen, nichts doppelt bezahlen nach Neustart, Umbenennen, Fehlschlag, neuer Datei-ID und bei zwei Fragen zugleich, kostenlose Fehler erneut versuchen. Test mit gezählten Aufrufen
- [ ] 1.5 Gültige IBANs (Land, Länge, Prüfziffer) lösen in `guard.py` keinen Fund aus, Listen mit Wiederherstellungscodes weiterhin. IBANs vor dem Senden kürzen, ältere zurückgehaltene Auszüge lassen sich freigeben. Test

## 2. Rechnen

- [ ] 2.1 Kategorien, Anteile und Reihenfolge in Cent rechnen, Erstattungen, Sparen und Umbuchungen berücksichtigen. Test
- [ ] 2.2 Mit dem Kontostand vergleichen, fehlende Monate nennen. Test
- [ ] 2.3 Überschneidungen und Kreditkarten nur einmal zählen, gleiche Endziffern unterscheiden, fehlende Abrechnung melden. Test

## 3. Frage und Anzeige

- [ ] 3.1 Der erste Schritt erkennt Fragen nach Ausgaben und den Zeitraum. Test: andere Fragen laufen wie bisher, auch „Gesundheitskosten 2024“
- [ ] 3.2 Passende Auszüge finden, ausgenommene Ordner, Auszüge mit Zugangsdaten und unbekannte Scans auslassen und nennen. Unsichere erst an der ersten Seite erkennen. Den gesendeten Text unmittelbar vorher prüfen. Test, auch mit nachträglich geänderter Datei
- [ ] 3.3 Nachfragen zu einer Kategorie aus den gespeicherten Buchungen beantworten, mit Zeitraum der letzten Auswertung. Test: kein Aufruf an Haiku
- [ ] 3.4 Fortschritt und Tabelle mit aufklappbaren Kategorien auf der Seite „Suche“. Test der Befehle, Bild im Browser

## 4. Auf der NAS

- [ ] 4.1 Testversion im Chat. Nur dort prüfbar: echte Auszüge der Bank, Zuordnung durch Haiku, Dauer und Kosten

## 5. Doku

- [ ] 5.1 Diagramm, Entscheidungen und Risiken in die Specs, auch in `datenschutz` und die Begründung zur Sicherung in `suche`, `README.md` („Suche“, „Datenschutz und Sicherheit“) und die Hinweistexte auf der Seite „Suche“ und beim Schalter der Suche anpassen
