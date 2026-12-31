# Entscheidungen

| Entscheidung | Grund | Verworfen |
|---|---|---|
| Beheben nur, wenn der Besitzer `@claude` schreibt | Ein Label oder eine Einschätzung von Claude lässt sich durch den Text eines Fremden beeinflussen, ein Kommentar des Besitzers nicht | Claude weist sich berechtigte Issues selbst zu |
| Claude läuft in einem Job mit reinem Leserecht. Label, Kommentar, Branch und Pull Request macht ein zweiter Job ohne Claude und ohne Zugang zum Abo | Selbst wenn ein Text Claude etwas unterschiebt, hat Claude kein Token, mit dem sich im Repo etwas ändern lässt | Schreibrechte für Claude, wie in den Beispielen der Action |
| Claude bekommt keine Shell, auch nicht beim Beheben | Der Zugang zum Abo liegt in der Umgebung dieses Jobs. Mit Shell ließe er sich nach außen schicken | Claude führt Tests selbst aus |
| Bauen und Testen übernimmt ein dritter Job ohne Zugangsdaten. Schlägt er fehl, steht das im Pull Request | Der Code kann von einem fremden Text beeinflusst sein und läuft darum nur dort, wo nichts zu holen ist | Ungetestete Pull Requests |
| Änderungen an `.github`, `.claude` und `CLAUDE.md` verwirft der zweite Job | Damit kann ein Issue weder die Workflows noch die Regeln für Claude ändern | Nur im Prompt verbieten |
| Fremde dürfen das Prüfen auslösen (`allowed_non_write_users`), mit dem Token des Jobs | Die Action lehnt sonst Issues von Leuten ohne Schreibrecht ab. Die Doku nennt die Option riskant und nur für sehr enge Rechte gedacht, darum das reine Leserecht | Nur Issues von Mitwirkenden prüfen |
| Der Workflow startet das Review des neuen Pull Requests selbst | Was mit dem Token eines Workflows angelegt wird, löst keine weiteren Workflows aus. Ein Start von Hand (`workflow_dispatch`) ist davon ausgenommen | Eigenes Zugangstoken, das länger gilt und mehr darf |
| Alles auf Wegwerf-Maschinen von GitHub | Dort liegt nichts Privates | Eigener Runner |

## Ablauf

```mermaid
flowchart TD
    A["Neues Issue"] --> B{"Vom Besitzer oder<br/>Obergrenze erreicht?"}
    B -->|ja| W["bleibt ungeprüft"]
    B -->|nein| C["Claude liest Issue und Code<br/>nur Leserecht, keine Shell"]
    C --> D["Job ohne Claude:<br/>Label und Einschätzung"]
    D --> E{"Besitzer schreibt @claude?"}
    W --> E
    E -->|nein| F["Issue bleibt offen"]
    E -->|ja| G["Claude schreibt die Änderung<br/>nur Leserecht, keine Shell"]
    G --> H["Job ohne Zugangsdaten:<br/>bauen und testen"]
    H --> I["Job ohne Claude:<br/>Branch, Entwurf, Review starten"]
```

## Nach einem Update

Die App ändert sich nicht, es gibt keine neue Version und keine Last auf der NAS.

## Risiken

- Ein geschickter Text kann Claude zu einer falschen Einschätzung oder zu schlechtem Code bringen. Darum entscheidet immer der Besitzer, und jeder Pull Request geht durch Review und Test.
- Ohne Shell sieht Claude das Ergebnis der Tests nicht. Schlagen sie fehl, braucht es einen neuen Zuruf oder Nacharbeit im Chat.
- Wer viele Issues schreibt, kann die Obergrenze für andere aufbrauchen. Der Besitzer kann die übrigen mit `@claude` trotzdem bearbeiten lassen.
- Schreibt jemand private Daten in ein Issue, sind sie sofort öffentlich. Claude wiederholt sie nicht und weist darauf hin, löschen muss sie der Verfasser oder der Besitzer.
- Reviews, Prüfen und Beheben teilen sich das Nutzungslimit des Abos. Ist es aufgebraucht, bleibt der Lauf mit Fehler stehen.
