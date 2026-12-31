# Issues prüfen und auf Zuruf beheben

## Why

Seit das Repo öffentlich ist, kann jeder Fehler und Wünsche als Issue melden. Bisher muss der Besitzer jedes selbst lesen, einordnen und an Claude weitergeben. Ganz automatisch darf das nicht laufen: Der Text stammt von Fremden, könnte Claude etwas unterschieben und verbraucht das Nutzungslimit des Abos.

## What Changes

- **Prüfen, automatisch:** Bei neuen Issues liest Claude den Text und den Code, ohne etwas ändern zu können. Danach stehen am Issue ein Label und eine kurze Einschätzung: Ist der Fehler im Code nachvollziehbar, wo liegt er vermutlich, was fehlt noch?
- **Beheben, nur auf Zuruf:** Schreibt der Besitzer `@claude` unter ein Issue, entsteht ein Pull Request als Entwurf. Er schließt das Issue erst beim Merge. Bei einem größeren Wunsch enthält er zuerst nur ein Vorhaben mit Spec, keinen Code. Das fertige Paket zum Testen hängt am Lauf.
- Danach gilt der gewohnte Ablauf: Review, Test auf der NAS, „Ready“, Merge durch den Besitzer. Das Review startet er mit einem Klick auf „Approve workflows to run“.
- Vorlagen für Fehler und Wünsche fragen Version, DSM und Schritte ab und warnen davor, private Daten zu posten.

**Gehört nicht dazu:** automatisches Beheben ohne Zuruf, automatisches Schließen, Mergen oder Veröffentlichen, `@claude` in Pull Requests und Antworten auf Kommentare von Fremden.

## Datenschutz und Kosten

- **An Haiku aus der App:** unverändert. Die App selbst ändert sich nicht.
- **An Claude auf GitHub:** Titel und Text des Issues, beim Beheben auch die Kommentare des Besitzers, dazu das Repo. Beides ist ohnehin öffentlich. Bilder und Links aus Issues öffnet Claude nicht.
- **Kosten:** Beides läuft über das Claude-Abo, mit demselben Zugang wie die Reviews. Das Prüfen nutzt ein kleineres Modell und hat eine Obergrenze je Tag. Das Beheben ist deutlich teurer, startet aber nur auf Zuruf.

## Impact

- Spec: `entwicklung`
- `README.md`: neuer kurzer Abschnitt „Fehler melden“
- `CLAUDE.md`: Ausnahmen für Entwürfe aus Issues bei Tests, Testversion und Sprache der Kommentare
- `.github/workflows`: zwei neue Workflows, `build.yml` baut diese Pull Requests auf Maschinen von GitHub, `claude-code-review.yml` behandelt ihre Beschreibung als ungeprüft
- Einstellung, die der Besitzer auf GitHub setzen muss: „Allow GitHub Actions to create and approve pull requests“

## Offene Fragen

1. **Obergrenze:** Wie viele Issues am Tag prüft Claude höchstens? Vorschlag: 10. Die Spec nennt nur „eine feste Zahl“. Weitere bleiben ungeprüft liegen, `@claude` geht trotzdem.
2. **Eigene Issues:** Prüft Claude auch die des Besitzers? Vorschlag: nein, die sind schon durchdacht. Das spart Kontingent. So steht es vorläufig in der Spec.
3. **Sprache:** Antwortet Claude auf Deutsch oder in der Sprache des Issues? Vorschlag: in der Sprache des Issues, Code und Pull Requests bleiben deutsch. So steht es vorläufig in der Spec.
