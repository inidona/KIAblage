# Fotos

## Purpose
Die App erkennt auf der NAS, ob ein Bild ein Dokument zeigt, und macht aus abfotografierten Dokumenten durchsuchbare PDFs. Normale Fotos bleiben unberührt.

## Requirements

### Requirement: Lokale Fotoprüfung
Die App muss jedes Bild (JPG, PNG, WEBP, GIF, HEIC) zuerst auf der NAS prüfen. Klar normale Fotos dürfen nicht an Haiku gehen. Ab 30 % Wahrscheinlichkeit für ein Dokument entscheidet Haiku. Wählt der Benutzer „Ist ein Dokument“, gilt das, auch gegen das Urteil von Haiku.

#### Scenario: Normales Foto
- **WHEN** die Prüfung ein normales Foto erkennt
- **THEN** bleibt es liegen und verlässt die NAS nicht

#### Scenario: Nicht eindeutig
- **WHEN** das Bild ein Dokument sein könnte und Haiku „kein Dokument“ sagt
- **THEN** bleibt das Foto unverändert liegen

#### Scenario: Falsch zurückgestellt
- **WHEN** der Benutzer bei einem zurückgestellten Foto „Ist ein Dokument“ wählt
- **THEN** wird es zur PDF und einsortiert

#### Scenario: Fotoerkennung fehlt
- **WHEN** sich die Bibliotheken für die Fotoprüfung nicht laden lassen
- **THEN** läuft die App für alle anderen Dokumente weiter

### Requirement: Foto wird zur PDF
Die App muss ein abfotografiertes Dokument, das sie einsortiert, in eine durchsuchbare PDF umwandeln und das Foto nach `_Backup` verschieben. Haiku bekommt ein verkleinertes Bild ohne Metadaten. Bilder in Unterordnern, die nicht einsortiert werden, bleiben Bilder und bekommen nur Labels.

#### Scenario: Abfotografierter Brief
- **WHEN** ein abfotografierter Brief erkannt wird
- **THEN** liegt eine durchsuchbare PDF im passenden Ordner und das Foto in `_Backup/JJJJ-MM`

### Requirement: Mehrere Seiten
Die App muss Fotos im selben Ordner, zwischen denen höchstens 5 Minuten liegen, Haiku gemeinsam zeigen und zusammengehörige Seiten zu einer PDF mit höchstens 12 Seiten verbinden. Im Zweifel bleiben sie getrennt. Damit keine Seite fehlt, wartet sie 90 Sekunden nach dem letzten neuen Bild.

#### Scenario: Zweiseitiger Brief
- **WHEN** zwei Seiten kurz nacheinander fotografiert werden und zusammengehören
- **THEN** entsteht eine PDF mit zwei Seiten

### Requirement: Zuschneiden
Die App muss Ränder um das Blatt abschneiden und es gerade ziehen, wenn sie das Blatt sicher erkennt. Sonst bleibt das Bild, wie es ist. Die Angaben liest Haiku aus dem unbeschnittenen Bild. Den Text für die Textebene schreibt es aus der fertigen PDF ab.

#### Scenario: Blatt nicht sicher erkannt
- **WHEN** das gespiegelte Bild ein anderes Ergebnis liefert oder die Fläche nicht zu einem Viereck passt
- **THEN** bleibt das Bild unbeschnitten

### Requirement: Abschaltbar
Die App muss Fotoerkennung, Zuschneiden, Verbinden von Seiten und die Textebene einzeln abschaltbar machen (`photos`, `crop`, `merge`, `text_layer`).

#### Scenario: Zuschneiden aus
- **WHEN** „Zuschneiden“ aus ist
- **THEN** kommt das ganze Foto in die PDF

## Ablauf

```mermaid
sequenceDiagram
    participant D as Drive
    participant A as KI-Ablage
    participant P as Fotoprüfung (lokal)
    participant H as Haiku
    A->>D: Foto herunterladen
    A->>P: Dokument oder Foto?
    alt normales Foto
        P-->>A: bleibt liegen
    else Dokument oder vielleicht
        P-->>A: Haiku soll es ansehen
        A->>H: verkleinertes Bild ohne Metadaten
        H-->>A: Anbieter, Datum, Art, Steuer
        opt Haiku sagt: kein Dokument
            A->>A: Foto bleibt liegen, Ende
        end
        A->>A: Ränder abschneiden, gerade ziehen
        A->>D: PDF anlegen und prüfen
        A->>D: Foto nach _Backup verschieben
        A->>H: Text der Seite abschreiben
        H-->>A: Text
        A->>D: durchsuchbare PDF speichern
        opt keine sichere Regel aus früherer Ablage
            A->>H: Ordner wählen
            H-->>A: Thema
        end
        A->>D: labeln, umbenennen, verschieben
        opt steuerlich relevant
            A->>D: Kopie nach JJJJ/Steuer
        end
    end
```

## Modelle

- `photo.onnx` ist ein MobileNetV2 (Apache-2.0), dessen letzte Schicht neu trainiert ist: mit Alltagsfotos (COCO, Imagenette), Kassenbelegen (CORD), Scans (SROIE) und selbst erzeugten Briefen und Rechnungen auf Fotohintergründen.
- `sheet.onnx` ist ein kleines, selbst trainiertes Netz (0,7 MB), das die Fläche des Blatts im Foto findet. Daraus entstehen vier Ecken. Trainiert ist es nur mit künstlich erzeugten Dokumentfotos.

## Gemessen

Fotoprüfung an Bildern, die nicht im Training waren:

| Bilder | Gehen an Haiku |
|---|---|
| 2.928 Alltagsfotos | 3 |
| 150 große, scharfe Fotos | 4 |
| 100 abfotografierte Kassenbelege | 100 |
| 313 gescannte Belege | 313 |
| 400 künstlich erzeugte Dokumentfotos | 400 |

Zuschneiden an 1.000 frisch erzeugten Bildern: 742 beschnitten, bei einem ging mehr als 2 % der Blattfläche verloren (10 %). Von 200 echten Kassenbons wurden 44 beschnitten, die übrigen blieben unverändert, oft weil sie zerknittert sind oder das Bild schon füllen.

## Risiken

- Die Fotoprüfung kann sich irren. Fälschlich erkannte Fotos gehen an Haiku, bleiben danach aber liegen.
- Eine später fotografierte Seite wird eine eigene PDF.
