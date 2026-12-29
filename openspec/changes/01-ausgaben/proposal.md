# Ausgaben aus Kontoauszügen

## Why

Auf „Wofür gebe ich mein Geld aus?“ kommt heute nur eine allgemeine Antwort. Von langen Kontoauszügen bekommt Haiku nur Anfang, Fundstelle und Ende, die meisten Buchungen sieht es nie. Außerdem kennt die App keine Kategorien, nur eine einzige Summe.

## What Changes

- Neuer Schalter „Ausgaben aus Kontoauszügen auswerten“ je Benutzer, anfangs aus. Aus heißt: Fragen laufen wie bisher, mit Hinweis auf den Schalter.
- Bei Fragen nach den eigenen Ausgaben liest Haiku die Kontoauszüge des gefragten Zeitraums vollständig und ordnet jede Buchung einer Kategorie zu.
- Die App rechnet selbst und zeigt die Kategorien von groß nach klein, mit Betrag und Anteil. Ein Klick auf eine Kategorie zeigt die Buchungen mit Link zum Auszug.
- Nachfragen wie „Was ist Sonstiges genau?“ beantwortet die App aus den gespeicherten Buchungen, nach Empfänger zusammengefasst und ohne Haiku.
- Die App vergleicht ihr Ergebnis mit Anfangs- und Endsaldo und nennt Abweichungen.
- Es zählen nur Kontoauszüge und Kreditkartenabrechnungen als PDF, keine Rechnungen. Sonst wäre dieselbe Ausgabe doppelt drin.
- Umbuchungen auf eigene Konten zählen nicht. Sparen steht in einer eigenen Zeile.

Fragen nach den Kosten eines Themas, z. B. „Gesundheitskosten 2024“, beantwortet die App weiter aus den Belegen.

**Gehört nicht dazu:** Verbindung zur Bank, CSV-Import, Diagramme, Budgets je Kategorie, eigene Kategorien und das Ändern einzelner Zuordnungen.

## Datenschutz und Kosten

- **An Haiku:** der ganze Text der passenden Kontoauszüge mit Empfängern und Verwendungszwecken, auch von älteren, die Haiku noch nie gelesen hat. IBANs und vollständige Kartennummern kürzt die App vorher auf die letzten vier Stellen, Kontostände gehen mit. Bei Scans, die Haiku schon kennt, geht das Kürzen und die Suche nach Zugangsdaten nicht. Nur bei eingeschaltetem Schalter und auf „Frage beantworten“ hin. Bei einem Teamordner können das auch Auszüge anderer Personen sein.
- **Nicht an Haiku:** Seiten ohne lesbaren Text, die Haiku noch nicht kennt, denn darin kann die App nicht nach Zugangsdaten suchen. Die Auswertung nennt sie. Ist nicht sicher, ob ein älteres Dokument ein Auszug ist, geht zuerst nur die erste Seite hinaus.
- **Gespeichert:** je Auszug Zeitraum, Salden und die letzten vier Stellen und ein mit geheimem Schlüssel gebildetes Kennzeichen der Kontonummer, dazu die Buchungen mit Datum, Empfänger, kurzem Zweck, Betrag und Kategorie, unverschlüsselt im geschützten Verzeichnis des Pakets wie der eingelesene Text der Suche. Nicht in der Sicherung.
- **Kosten:** geschätzt meist unter einem Cent je Auszug, nur beim ersten Mal. Jede neue Frage kostet wie bisher zusätzlich die Auswahl der Dokumente. Alles zählt zum Monatsbudget.

## Impact

- Specs: neu `ausgaben`, geändert `suche`, dazu das Risiko zu `suche.db` in `datenschutz`
- `README.md`: Abschnitte „Suche“ und „Datenschutz und Sicherheit“

## Entschieden

1. **Zeitraum ohne Angabe:** die letzten 12 Monate, für die es Auszüge gibt. Der Zeitraum steht in der Antwort.
2. **Kategorien:** feste Liste, siehe Spec `ausgaben`. Dazu getrennt Sparen.
3. **Speichern:** Die Buchungen bleiben auf der NAS gespeichert, damit jeder Auszug nur einmal kostet.
4. **Schalter:** „Ausgaben aus Kontoauszügen auswerten“ unter „Einstellungen“, anfangs aus. Ausschalten löscht die Buchungen.
