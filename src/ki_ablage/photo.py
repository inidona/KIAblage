"""Fotos lokal pruefen: Dokument oder normales Foto? Kein Bild verlaesst dafuer die NAS.

Das Netz in photo.onnx ist ein MobileNetV2, dessen letzte Schicht auf diese eine Frage trainiert ist.
"""
import io
import os

IMAGES = {"jpg", "jpeg", "png", "webp", "gif", "heic", "heif"}
DOCUMENT = 0.3  # bewusst niedrig: im Zweifel entscheidet Haiku, die grosse Masse der Fotos liegt weit darunter
SIDE = 288
ERROR = ""
_session = None
try:
    import numpy
    import onnxruntime
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 120000000
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except Exception as e:  # fehlende oder unpassende Bibliothek
        ERROR = "HEIC-Fotos sind hier nicht lesbar: %s" % e
except Exception as e:
    Image, ERROR = None, "Die Fotoerkennung läuft auf dieser NAS nicht: %s" % e


def load(data):
    """Aufrecht gedrehtes RGB-Bild, hoechstens etwa 2400 Punkte lang."""
    im = Image.open(io.BytesIO(data))
    if im.format == "JPEG":
        im.draft("RGB", (2400, 2400))
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
    im = im.convert("RGB")
    im.thumbnail((2400, 2400), Image.LANCZOS)
    return im


def judge(im):
    """Wahrscheinlichkeit zwischen 0 und 1, dass das Bild ein Dokument zeigt. Rechnet nur auf der NAS."""
    global _session
    if _session is None:
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 1  # die NAS soll nebenher benutzbar bleiben
        _session = onnxruntime.InferenceSession(os.path.join(os.path.dirname(__file__), "photo.onnx"), options,
                                                providers=["CPUExecutionProvider"])
    pixels = numpy.asarray(im.resize((SIDE, SIDE), Image.BILINEAR), numpy.float32) / 255
    pixels = (pixels - numpy.float32([0.485, 0.456, 0.406])) / numpy.float32([0.229, 0.224, 0.225])
    return float(_session.run(None, {"input": pixels.transpose(2, 0, 1)[None]})[0][0][0])


def check():
    """Leerer Text, wenn alles laeuft, sonst der Grund."""
    if Image:
        try:
            judge(Image.new("RGB", (300, 400), "white"))
        except Exception as e:
            return "Die Fotoerkennung läuft auf dieser NAS nicht: %s" % e
    return ERROR


def to_jpeg(im):
    out = io.BytesIO()
    im.save(out, "JPEG", quality=85)
    return out.getvalue()


def to_pdf(im):
    """Eine Seite, laengste Kante so lang wie A4. Aufnahmeort und andere Metadaten des Fotos sind nicht enthalten."""
    out = io.BytesIO()
    im.save(out, "PDF", resolution=max(im.size) / 11.69, quality=85)
    return out.getvalue()
