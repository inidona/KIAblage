# Review-Schwerpunkt: Oberfläche und Bedienung

Du prüfst `src/ki_ablage/ui.html` und das DSM-Fenster (`spk/ui`). Die Benutzer haben eine NAS zu Hause, sind aber keine Entwickler. Die App soll sich selbst erklären und so aussehen, als gehöre sie zu DSM. Prüfe auch die Texte, die aus `engine.py`, `web.py`, `drive.py` und `haiku.py` in der Oberfläche landen (Status, Hinweise, Protokoll, Fehler).

## Vorgehen
Spiele jeden betroffenen Ablauf im Code Schritt für Schritt durch: Was sieht der Benutzer, was klickt er, was passiert danach, wie kommt er zurück? Tabelle in der Zusammenfassung: `Ablauf | breit | schmal | laden, leer, Fehler, lange Texte | Tastatur | Befund`.

## Prüfe
- **Einfachheit:** Für jede Aktion ein Weg. Lieber ein guter Startwert als eine weitere Einstellung. Bei jedem Schalter ist ohne Anleitung klar, was er bewirkt.
- **Durchschaubar:** Bleibt ein Dokument liegen oder landet es in der `_Inbox`, steht der Grund in verständlichen Worten dabei. Der Benutzer sieht, ob die App arbeitet, wartet oder ein Problem hat.
- **Sprache:** Deutsch, kurz, Du-Form. Kein Fachjargon (Token, Index, Embedding, API nur beim API-Key), keine Statuscodes. Fehlermeldungen sagen, was zu tun ist. Einzahl und Mehrzahl stimmen, Datum und Beträge im deutschen Format.
- **Gleiche Begriffe überall:** Knopf, Hinweis, Protokoll, Fehlermeldung und `README.md` nennen dieselbe Sache gleich. Ein neuer Begriff für etwas Bestehendes ist ein Befund, nenne beide Fundstellen.
- **Zustände:** erster Start ohne Passwort oder API-Key, nichts gefunden, Laden, Fehler mit Ausweg, sehr viele Einträge, sehr lange Namen und Pfade, Administrator und normaler Benutzer, App ausgeschaltet, Drive nicht erreichbar.
- **Rückmeldung:** Jede Aktion zeigt sichtbar, dass sie läuft und fertig ist. Doppelklick löst nichts doppelt aus. Folgenreiche Aktionen („Alle neu einsortieren“, Root-Ordner entfernen) sagen vorher, was passiert. Eingaben gehen nicht durch automatisches Neuladen verloren.
- **Fenster:** Das DSM-Fenster lässt sich schmal und breit ziehen. Nichts abgeschnitten, kein waagrechtes Scrollen der ganzen Seite, Tabellen bleiben lesbar.
- **Barrierefreiheit:** echte Knöpfe und Links, Beschriftung an jedem Feld, sichtbarer Fokus, Bedienung per Tastatur, `aria-live` bei Statusmeldungen, Information nie nur über Farbe.
- **Aussehen:** vorhandene Klassen und CSS-Variablen statt neuer fester Werte.

Melde nur konkrete Stellen mit dem Ablauf, in dem jemand darüber stolpert, und schlage eine Lösung vor. Keine Geschmacksfragen.
