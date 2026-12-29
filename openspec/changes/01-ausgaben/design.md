# Entscheidungen

| Entscheidung | Grund | Verworfen |
|---|---|---|
| Haiku ordnet zu, die App rechnet | Sprachmodelle verrechnen sich bei vielen Beträgen | Haiku nennt Summen |
| Ob es um Ausgaben geht und für welchen Zeitraum, entscheidet Haiku im ersten Schritt, der ohnehin läuft | Kostet keinen zusätzlichen Aufruf und versteht freie Fragen | Feste Stichwörter, eigener Knopf |
| Auszüge sucht die App selbst: Dokumentart Kontoauszug, bei anderen „Kontoauszug“, „Umsätze“ oder „Kreditkarte“ in Name oder Anfang des Textes, ergänzt um Haikus Auswahl. Ohne die Dokumentart bestätigt Haiku zuerst anhand der ersten Seite, dass es ein Auszug ist | Haiku wählt höchstens 30 Dokumente und kann Monate übersehen | Nur Haikus Auswahl |
| Der Text kommt frisch aus der Datei, nicht aus dem Suchindex | Der Index hält je Dokument höchstens 36.000 Zeichen | Grenze des Index erhöhen, das macht die Suche langsamer |
| Ausgesucht wird bis einen Monat vor und drei Monate nach dem Zeitraum. Bei Undatierten zählen die Datumsangaben im Text, gelesen auf der NAS. Gezählt wird nach Buchungsdatum | Ein Auszug vom 3. Dezember enthält Buchungen vom November, ein Quartalsauszug vom 31. Dezember welche vom Oktober | Nur das Datum des Auszugs |
| Buchungen hängen an einer Prüfsumme des ausgelesenen Textes (bei Scans ohne Text der PDF-Datei), nicht an der Datei-ID, dazu eine eigene Regelnummer | Der Stempel des Suchindex ändert sich auch beim Umbenennen und mit jeder Suchversion, das würde neu kosten. Beim Wechsel in einen anderen Root-Ordner gibt Drive manchmal eine neue ID. | Stempel des Suchindex |
| Buchungen liegen in `suche.db`, die Löschwege des Index werden um sie erweitert | An denselben Stellen muss gelöscht werden, und die Datei ist nicht in der Sicherung auf Drive | `ki-ablage.db`, deren Sicherung in Drive liegt |
| Auswertung läuft im Dienst, die Seite fragt den Stand ab | Zwölf Auszüge können mehrere Minuten dauern. `index.cgi` wartet höchstens 10 Minuten, ob DSM früher abbricht, ist nicht geprüft. | Alles in einer Anfrage |
| Die Seite schickt den Zeitraum der gezeigten Auswertung bei einer Nachfrage mit | So bleibt „Was ist Sonstiges genau?“ verständlich, ohne einen Gesprächsverlauf zu speichern | Chat mit Verlauf |
| IBANs vor dem Senden kürzen, eigene Konten markiert die App selbst | Haiku braucht für die Kategorie nur Empfänger, Zweck und Betrag | Vollständige IBANs senden |
| Kennzeichen des Kontos ist ein HMAC mit dem vorhandenen `secret.key` und dem Benutzernamen | Eine einfache Prüfsumme ließe sich mit Bankleitzahl und Endziffern in Sekunden zurückrechnen. Der Schlüssel liegt im Home-Verzeichnis des Pakets, also nicht neben `suche.db`, und wird beim Deinstallieren gelöscht | Prüfsumme ohne Schlüssel, eigener Schlüssel |
| Auch das Gegenkonto einer Buchung wird als Kennzeichen gespeichert | Nur so erkennt die App Umbuchungen, wenn der Auszug des anderen Kontos erst später dazukommt | Eigene Konten nur beim Auslesen markieren |
| Haiku nennt das Konto nur über eine Nummer, die beim Kürzen vergeben wird | Die App kennt die volle IBAN, Haiku nicht | Kontonummer am Ort im Text erraten |
| Eigener Schalter, anfangs aus | Kontobewegungen sind heikler als einzelne Belege, und sie werden gespeichert | An die Suche koppeln |
| Feste Kategorien | Ergebnisse bleiben vergleichbar, auch zwischen Auszügen, die zu verschiedenen Zeiten gelesen wurden | Haiku erfindet Kategorien |

## Nach einem Update

Der neue Schalter ist aus. `suche.db` bekommt zwei zusätzliche Tabellen, der vorhandene Index bleibt. Nur Dokumente, die bisher wegen vermuteter Zugangsdaten nicht im Index stehen, liest die Suche einmal neu, weil IBANs nicht mehr als Fund zählen. Ausgewertet wird erst nach dem Einschalten bei der ersten passenden Frage.

## Last auf der NAS

Je Auszug ein Download und das Auslesen des Textes, immer einer nach dem anderen. Kein Modell auf der NAS.

## Risiken

- Haiku kann eine Buchung falsch zuordnen. Der Vergleich mit dem Kontostand findet fehlende und falsche Beträge, keine falschen Kategorien.
- Eigene Konten erkennt die App an der IBAN. Fehlt sie oder ist sie unlesbar, entscheidet Haiku nach Empfänger und Zweck. Bei Konten auf andere Namen kann das danebengehen.
- Liegt `secret.key` ersatzweise in `var` (Home-Verzeichnis nicht beschreibbar oder alte Installation), schützt das Kennzeichen eine Kopie des ganzen Verzeichnisses nicht.
- Geht der Schlüssel verloren, passen alte und neue Kennzeichen nicht zusammen. Die App verwirft dann die Buchungen und liest die Auszüge bei der nächsten Frage neu, das kostet noch einmal.
- Stehen mehrere Konten in einem PDF, ordnet die App alles dem ersten zu. Der Vergleich mit dem Kontostand schlägt dann an.
- Ist `suche.db` beschädigt, legt die App sie neu an. Die Auszüge müssen dann neu bezahlt werden.
- Die Skripte zum Deinstallieren löschen `suche.db` bisher nicht selbst. Mit Buchungen wiegt das schwerer, darum kommt das Löschen dazu.
- Eine Liste von IBANs untereinander hält `guard.py` heute für Wiederherstellungscodes. Das muss vorher behoben sein, sonst fehlen Auszüge.
- Liegen zwei Auszüge am Grenztag aneinander, unterscheidet die App gleiche Beträge am Empfänger. Schreibt Haiku ihn beide Male ganz anders, zählt die Buchung doppelt.
- Alte Kontonummern mit Bankleitzahl kürzt die App erst beim Speichern, nicht vor dem Senden an Haiku. Dafür gibt es keine sichere Prüfung.
- Wird ein schon einsortierter Scan durch eine andere Datei mit gleicher ID ersetzt, hält die App ihn weiter für bekannt und sendet ihn. Das gilt heute schon für Fragen.
- Außerhalb der Auswertung geht der Text gewählter Dokumente ungekürzt an Haiku, sonst ließe sich „Wie lautet meine IBAN?“ nicht beantworten.
- Bei einem Auszug als Scan ohne Textebene hängt alles davon ab, wie gut Haiku das Bild liest.
