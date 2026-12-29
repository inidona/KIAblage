# Entscheidungen

| Entscheidung | Grund | Verworfen |
|---|---|---|
| Haiku ordnet zu, die App rechnet | Sprachmodelle verrechnen sich bei vielen Beträgen | Haiku nennt Summen |
| Ob es um Ausgaben geht und für welchen Zeitraum, entscheidet Haiku im ersten Schritt, der ohnehin läuft | Kostet keinen zusätzlichen Aufruf und versteht freie Fragen | Feste Stichwörter, eigener Knopf |
| Auszüge sucht die App selbst: Dokumentart Kontoauszug, bei anderen „Kontoauszug“, „Umsätze“ oder „Kreditkarte“ in Name oder Anfang des Textes, ergänzt um Haikus Auswahl. Ohne die Dokumentart bestätigt Haiku zuerst anhand der ersten Seite, dass es ein Auszug ist | Haiku wählt höchstens 30 Dokumente und kann Monate übersehen | Nur Haikus Auswahl |
| Der Text kommt frisch aus der Datei, nicht aus dem Suchindex | Der Index hält je Dokument höchstens 36.000 Zeichen | Grenze des Index erhöhen, das macht die Suche langsamer |
| Ausgesucht wird mit einem Monat Abstand vor und nach dem Zeitraum, Undatiertes kommt mit, gezählt wird nach Buchungsdatum | Ein Auszug vom 3. Dezember enthält Buchungen vom November | Nur das Datum des Auszugs |
| Buchungen hängen an einer Prüfsumme des ausgelesenen Textes (bei Scans ohne Text der PDF-Datei), nicht an der Datei-ID, dazu eine eigene Regelnummer | Der Stempel des Suchindex ändert sich auch beim Umbenennen und mit jeder Suchversion, das würde neu kosten. Beim Wechsel in einen anderen Root-Ordner gibt Drive manchmal eine neue ID. | Stempel des Suchindex |
| Buchungen liegen in `suche.db`, die Löschwege des Index werden um sie erweitert | An denselben Stellen muss gelöscht werden, und die Datei ist nicht in der Sicherung auf Drive | `ki-ablage.db`, deren Sicherung in Drive liegt |
| Auswertung läuft im Dienst, die Seite fragt den Stand ab | Zwölf Auszüge können mehrere Minuten dauern. `index.cgi` wartet höchstens 10 Minuten, ob DSM früher abbricht, ist nicht geprüft. | Alles in einer Anfrage |
| Die Seite schickt den Zeitraum der gezeigten Auswertung bei einer Nachfrage mit | So bleibt „Was ist Sonstiges genau?“ verständlich, ohne einen Gesprächsverlauf zu speichern | Chat mit Verlauf |
| IBANs vor dem Senden kürzen, eigene Konten markiert die App selbst | Haiku braucht für die Kategorie nur Empfänger, Zweck und Betrag | Vollständige IBANs senden |
| Kennzeichen des Kontos ist ein HMAC, der Schlüssel liegt außerhalb von `suche.db` | Eine einfache Prüfsumme ließe sich mit Bankleitzahl und Endziffern in Sekunden zurückrechnen | Prüfsumme ohne Schlüssel |
| Feste Kategorien | Ergebnisse bleiben vergleichbar, auch zwischen Auszügen, die zu verschiedenen Zeiten gelesen wurden | Haiku erfindet Kategorien |

## Nach einem Update

Einstellungen bleiben gleich. `suche.db` bekommt eine zusätzliche Tabelle, der vorhandene Index bleibt. Ausgewertet wird erst bei der ersten passenden Frage.

## Last auf der NAS

Je Auszug ein Download und das Auslesen des Textes, immer einer nach dem anderen. Kein Modell auf der NAS.

## Risiken

- Haiku kann eine Buchung falsch zuordnen. Der Vergleich mit dem Kontostand findet fehlende und falsche Beträge, keine falschen Kategorien.
- Eigene Konten erkennt die App an der IBAN. Fehlt sie oder ist sie unlesbar, entscheidet Haiku nach Empfänger und Zweck. Bei Konten auf andere Namen kann das danebengehen.
- Ist `suche.db` beschädigt, legt die App sie neu an. Die Auszüge müssen dann neu bezahlt werden.
- Die Skripte zum Deinstallieren löschen `suche.db` bisher nicht selbst. Mit Buchungen wiegt das schwerer, darum kommt das Löschen dazu.
- Eine Liste von IBANs untereinander hält `guard.py` heute für Wiederherstellungscodes. Das muss vorher behoben sein, sonst fehlen Auszüge.
- Bei einem Auszug als Scan ohne Textebene hängt alles davon ab, wie gut Haiku das Bild liest.
