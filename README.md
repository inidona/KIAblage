# KIAblage

Natives Synology-Paket (DSM 7, ohne Docker), das Dokumente in Synology Drive mit Claude Haiku ausliest, umbenennt, mit Drive-Labels versieht und in Ordner einsortiert.

- **Ablage** nach Jahr, Dokumentart und Thema, z. B. `2026/Rechnungen/Haus/Garten`, oder in die vorhandenen Ordner
- **Steuerkopien** in `JJJJ/Steuer` und Labels wie `Steuer 2026`
- **Lernt** aus Dateien, die du aus `_Inbox` oder einem falschen Ordner verschiebst
- **Scans** werden durchsuchbar, das Original liegt in `_Backup`
- **Mehrere Benutzer** im DSM-Fenster, jeder mit eigenem API-Key und Budget

Installation und Einrichtung: [ANLEITUNG.md](ANLEITUNG.md). Das fertige Paket (`.spk`) steht unter „Releases“, Zwischenstände unter „Actions“ beim jeweiligen Lauf.

> Die App nutzt die inoffizielle Web-API von Synology Drive. Ein DSM-Update kann sie stören. Erst mit Kopien testen.

## Bauen und testen

```bash
pip download --no-deps --only-binary=:all: --require-hashes -r requirements.txt -d wheels
./build.sh "$PWD/wheels"
```

Die Tests brauchen keine NAS und keinen API-Key, `tests/fake.py` bildet Drive und Haiku nach. DSM bringt Python 3.8 mit.

```bash
./tests/check_package.sh dist/*.spk
```

GitHub Actions testet und baut bei jedem Pull-Request und bei jedem Push auf `main`. Für ein neues Release die Versionsnummer in `build.sh` erhöhen und auf `main` übernehmen.
