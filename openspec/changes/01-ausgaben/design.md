# Entscheidungen

| Entscheidung | Grund | Verworfen |
|---|---|---|
| Haiku ordnet zu, die App rechnet | Sprachmodelle verrechnen sich bei vielen Beträgen | Haiku nennt Summen |
| Ob es um Ausgaben geht und für welchen Zeitraum, entscheidet Haiku im ersten Schritt, der ohnehin läuft | Kostet keinen zusätzlichen Aufruf und versteht freie Fragen | Feste Stichwörter, eigener Knopf |
| Auszüge sucht die App selbst: Dokumentart Kontoauszug, bei älteren Dateien Name oder Ordner, ergänzt um Haikus Auswahl | Haiku wählt höchstens 30 Dokumente und kann Monate übersehen | Nur Haikus Auswahl |
| Der Text kommt frisch aus der Datei, nicht aus dem Suchindex | Der Index hält je Dokument höchstens 36.000 Zeichen | Grenze des Index erhöhen, das macht die Suche langsamer |
| Buchungen liegen in `suche.db` | Dort gelten schon die passenden Regeln fürs Löschen, und die Datei ist nicht in der Sicherung auf Drive | `ki-ablage.db`, deren Sicherung in Drive liegt |
| Auswertung läuft im Dienst, die Seite fragt den Stand ab | Zwölf Auszüge dauern länger, als eine Anfrage an DSM offen bleiben darf | Alles in einer Anfrage |
| Die Seite schickt den Zeitraum der gezeigten Auswertung bei einer Nachfrage mit | So bleibt „Was ist Sonstiges genau?“ verständlich, ohne einen Gesprächsverlauf zu speichern | Chat mit Verlauf |
| Feste Kategorien | Ergebnisse bleiben vergleichbar, auch zwischen Auszügen, die zu verschiedenen Zeiten gelesen wurden | Haiku erfindet Kategorien |

## Nach einem Update

Einstellungen bleiben gleich. `suche.db` bekommt eine zusätzliche Tabelle, der vorhandene Index bleibt. Ausgewertet wird erst bei der ersten passenden Frage.

## Last auf der NAS

Je Auszug ein Download und das Auslesen des Textes, immer einer nach dem anderen. Kein Modell auf der NAS.

## Risiken

- Haiku kann eine Buchung falsch zuordnen. Der Vergleich mit dem Kontostand findet fehlende und falsche Beträge, keine falschen Kategorien.
- Umbuchungen erkennt Haiku an Empfänger und Zweck. Bei Konten auf andere Namen kann das danebengehen.
- Bei einem Auszug als Scan ohne Textebene hängt alles davon ab, wie gut Haiku das Bild liest.
