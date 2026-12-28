# KIAblage

Natives Synology-Paket (DSM 7, ohne Docker), das Dokumente in Synology Drive mit Claude Haiku ausliest, umbenennt, mit Drive-Labels versieht und in Ordner einsortiert.

- **Ablage** nach Jahr, Thema und Dokumentart, z. B. `2026/Haus/Garten/Rechnungen`, oder in die vorhandenen Ordner
- **Krankenkasse:** auf Wunsch Kopien von Arztrechnungen und Rezepten in `JJJJ/Krankenkasse`
- **Steuerkopien** in `JJJJ/Steuer` und Labels wie `Steuer 2026`
- **Lernt** aus Dateien, die du aus `_Inbox` oder einem falschen Ordner verschiebst
- **Fotos** von Dokumenten erkennt die App lokal auf der NAS und legt sie als PDF ab, normale Fotos bleiben liegen
- **Scans** werden durchsuchbar, das Original liegt in `_Backup`
- **Mehrere Benutzer** im DSM-Fenster, jeder mit eigenem API-Key und Budget

Installation und Einrichtung: [ANLEITUNG.md](ANLEITUNG.md). Aufbau und Ablauf mit Diagrammen: [docs/arc42.md](docs/arc42.md). Paketquelle für das Paketzentrum: `https://inidona.github.io/KIAblage/index.json`. Das fertige Paket (`.spk`) steht unter „Releases“, Zwischenstände unter „Actions“ beim jeweiligen Lauf.

> Die App nutzt die offizielle API von Synology Drive (Office Suite API). Fehlt sie, etwa bei älteren Versionen, nutzt sie interne Aufrufe von Drive, die ein Update stören kann. Erst mit Kopien testen.

## Bauen und testen

```bash
pip download --no-deps --only-binary=:all: --require-hashes --python-version 3.8 --platform manylinux2014_x86_64 -r requirements.txt -d wheels
./build.sh "$PWD/wheels"
```

Die Tests brauchen keine NAS und keinen API-Key, `tests/fake.py` bildet Drive und Haiku nach. DSM bringt Python 3.8 mit.

```bash
./tests/check_package.sh dist/*.spk
```

GitHub Actions testet und baut bei jedem Push auf `main` und bei Pull-Requests aus diesem Repo, nicht bei solchen aus Forks. Für ein neues Release die Versionsnummer in `build.sh` erhöhen und auf `main` übernehmen.

## Lizenz

Der Code in diesem Repo steht unter der [MIT-Lizenz](LICENSE).

Das fertige Paket (`.spk`) enthält zusätzlich fremde Bibliotheken unter ihren eigenen Lizenzen: numpy, onnxruntime, Pillow, pypdf, typing_extensions und pillow-heif. Die mitgelieferten Binärteile von pillow-heif stehen insgesamt unter GPLv2, weil sie x265 enthalten. Lizenztexte und Quellen liegen im Paket in den Ordnern `*.dist-info`, soweit die Bibliotheken sie mitliefern.
