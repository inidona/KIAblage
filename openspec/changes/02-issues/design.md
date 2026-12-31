# Entscheidungen

| Entscheidung | Grund | Verworfen |
|---|---|---|
| Beheben nur, wenn der Besitzer `@claude` schreibt | Ein Label oder eine Einschätzung von Claude lässt sich durch den Text eines Fremden beeinflussen, ein Kommentar des Besitzers nicht | Claude weist sich berechtigte Issues selbst zu |
| Claude läuft in einem Job mit reinem Leserecht. Label, Kommentar, Branch und Pull Request macht ein zweiter Job ohne Claude und ohne Zugang zum Abo | Selbst wenn ein Text Claude etwas unterschiebt, hat Claude kein Token, mit dem sich im Repo etwas ändern lässt | Schreibrechte für Claude, wie in den Beispielen der Action |
| Claude bekommt keine Shell und kein Web, liest nur im Repo und ohne `.git`. Beim Beheben darf Claude im Repo schreiben, aber nicht in gesperrte Dateien | Der Zugang zum Abo liegt in der Umgebung dieses Jobs. Er darf weder über einen Befehl noch über eine gelesene Systemdatei hinausgelangen. Eine geänderte Git-Einstellung könnte schon in diesem Job etwas starten | Claude führt Tests selbst aus |
| Kommentar, Beschreibung und Änderung werden nach Zugangsdaten durchsucht, bevor sie den Job von Claude verlassen, und vor dem Veröffentlichen noch einmal | Auch Protokolle und Artefakte sind öffentlich. Nur eine zweite Hürde, Umkodiertes findet er nicht | Allein auf die Rechte verlassen |
| Bauen und Testen übernimmt ein dritter Job ohne Zugangsdaten. Schlägt er fehl, steht das im Pull Request | Der Code kann von einem fremden Text beeinflusst sein | Ungetestete Pull Requests |
| Branches heißen `issue/<nr>-<lauf>`, damit ein neuer Anlauf keinen alten überschreibt, und `build.yml` baut sie auch ab „Ready“ auf einer Maschine von GitHub | `build.yml` läuft sonst auf dem eigenen Runner und führt dort `build.sh` und die Tests aus dem Pull Request aus | Eigener Runner wie bei den übrigen Pull Requests |
| Gesperrt sind Workflows, Regeln für Claude und Einstellungen von Git und Werkzeugen: `.git`, `.github`, `.claude`, `.husky`, `CLAUDE.md` und `AGENTS.md` in jedem Ordner, `CLAUDE.local.md`, `.mcp.json`, `.claude.json`, `.gitmodules`, `.gitattributes`, `.gitignore`, `.ripgreprc`, `openspec/config.yaml`. Der zweite Job prüft das noch einmal | Damit kann ein Issue weder die Workflows noch die Regeln für Claude ändern | Nur im Prompt verbieten |
| Die Beschreibung des Pull Requests besteht aus festem Text, Claudes Anteil steht darin gekennzeichnet als ungeprüft. Das Review wertet ihn nicht als Antwort des Besitzers | Das Review meldet nicht, was als bewusst nicht umgesetzt beantwortet ist. Sonst könnte ein fremder Text Befunde unterdrücken | Beschreibung ganz von Claude |
| Claude bekommt vom Issue nur den Text, den GitHub anzeigt, ohne Alternativtexte und HTML-Kommentare, Kommentare des Besitzers in einer eigenen Datei | Der Besitzer soll nichts freigeben, das er nicht sehen konnte, und ein Fremder soll sich nicht als er ausgeben | Alles in einer Datei |
| Wurde das Issue nach dem Zuruf bearbeitet, bricht der Lauf ab | Freigegeben ist nur der Text, den der Besitzer gelesen hat | Immer den neuesten Text nehmen |
| Fremde dürfen das Prüfen auslösen (`allowed_non_write_users`), mit dem Token des Jobs | Die Action lehnt sonst Issues von Leuten ohne Schreibrecht ab. Die Doku nennt die Option riskant und nur für sehr enge Rechte gedacht, darum das reine Leserecht | Nur Issues von Mitwirkenden prüfen |
| Das Review startet der Besitzer mit „Approve workflows to run“ | Legt ein Workflow mit seinem eigenen Token einen Pull Request an, warten dessen Läufe laut GitHub auf diese Freigabe. Das ist zugleich ein Blick auf die Änderung | Start durch den Workflow, dafür bräuchte er das Recht, auch `build.yml` zu starten. Eigenes Zugangstoken, das länger gilt und mehr darf |
| Das Review lässt genau `github-actions` als Auslöser zu (`allowed_bots`) | Den Entwurf legt ein Workflow an. Die Action bricht sonst voraussichtlich ab, auch nach der Freigabe | Alle Bots zulassen |
| Beide neuen Workflows laufen auf Wegwerf-Maschinen von GitHub | Dort liegt nichts Privates | Eigener Runner |
| Claude erhöht die Nummer in `build.sh` nur, wenn sich das Paket ändert | Das Paket am Lauf lässt sich dann auf der NAS als Update installieren | Nummer erst beim Merge |

## Ablauf

```mermaid
flowchart TD
    A["Neues Issue"] --> B{"Vom Besitzer, von einem Bot<br/>oder Obergrenze erreicht?"}
    B -->|ja| W["bleibt ungeprüft"]
    B -->|nein| C["Claude liest Issue und Code<br/>nur Leserecht, keine Shell"]
    C --> D["Job ohne Claude:<br/>Label und Einschätzung"]
    D --> E{"Besitzer schreibt @claude?"}
    W --> E
    E -->|nein| F["Issue bleibt offen"]
    E -->|ja| G["Claude schreibt die Änderung<br/>Token nur lesend, keine Shell"]
    G --> H["Job ohne Zugangsdaten:<br/>bauen und testen"]
    H --> I["Job ohne Claude:<br/>Branch und Entwurf"]
    I --> K["Besitzer gibt das Review frei"]
```

## Nach einem Update

Die App ändert sich nicht, es gibt keine neue Version und keine Last auf der NAS.

## Risiken

- Ein geschickter Text kann Claude zu einer falschen Einschätzung oder zu schlechtem Code bringen. Darum entscheidet immer der Besitzer, und jeder Pull Request geht durch Review und Test.
- Das Testpaket hat auf der NAS Zugriff auf Dokumente und Zugangsdaten, und nach dem Merge baut `build.yml` den Code auf dem eigenen Runner. Vor beidem muss der Besitzer die Änderung gelesen haben, besonders `build.sh`, `tests`, `tools`, `spk` und `requirements.txt`.
- Bearbeitet der Verfasser das Issue kurz vor dem Zuruf, gilt der Zuruf für den neuen Text. Der Pull Request nennt darum den Stand, den Claude gelesen hat.
- Beide Workflows gelten erst, wenn sie auf `main` liegen. Ausprobieren lässt sich das Ganze also erst nach dem Merge.
- Artefakte löscht `cleanup-old-builds.yml` nach einem Tag. Das Paket am Lauf ist also nur ein bis zwei Tage da.
- Zwei Entwürfe zugleich können dieselbe Nummer in `build.sh` haben. Der zweite braucht vor dem Merge eine höhere.
- Dass „Ready for review“ durch den Besitzer den Build ohne weitere Freigabe startet, steht nicht in der GitHub-Doku und muss dort ausprobiert werden.
- Ohne Shell sieht Claude das Ergebnis der Tests nicht. Schlagen sie fehl, braucht es Nacharbeit im Chat, oder der Besitzer schließt den Entwurf und schreibt erneut `@claude`.
- Auch sichtbarer Text kann täuschen, etwa in zugeklappten Abschnitten oder langen Protokollen. Schutz bleibt, dass der Besitzer die Änderung liest.
- Wer viele Issues schreibt, kann die Obergrenze für andere aufbrauchen. Der Besitzer kann die übrigen mit `@claude` trotzdem bearbeiten lassen.
- Schreibt jemand private Daten in ein Issue, sind sie sofort öffentlich. Claude wiederholt sie nicht und weist darauf hin, löschen muss sie der Verfasser oder der Besitzer.
- Reviews, Prüfen und Beheben teilen sich das Nutzungslimit des Abos. Ist es aufgebraucht, bleibt der Lauf mit Fehler stehen.
