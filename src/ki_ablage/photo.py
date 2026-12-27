"""Fotos lokal pruefen: Dokument oder normales Foto? Kein Bild verlaesst dafuer die NAS.

photo.onnx ist ein MobileNetV2, dessen letzte Schicht auf diese eine Frage trainiert ist. sheet.onnx findet das Blatt
im Bild und ist mit kuenstlich erzeugten Dokumentfotos trainiert.
"""
import io
import os
import time

from pypdf import PdfWriter

IMAGES = {"jpg", "jpeg", "png", "webp", "gif", "heic", "heif"}
DOCUMENT = 0.3  # bewusst niedrig: im Zweifel entscheidet Haiku, die grosse Masse der Fotos liegt weit darunter
SIDE, SHEET, SMALL = 288, 192, 360
SAME, DOUBT = 0.95, 0.05  # Grenzen fuer die Gegenprobe
FILL, SURE = 0.90, 0.93  # wie gut die Flaeche ein Viereck fuellt und wie sicher sich das Netz sein muss
ERROR = ""
_sessions = {}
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


def model(name):
    if name not in _sessions:
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 1  # die NAS soll nebenher benutzbar bleiben
        _sessions[name] = onnxruntime.InferenceSession(os.path.join(os.path.dirname(__file__), name), options,
                                                       providers=["CPUExecutionProvider"])
    return _sessions[name]


def judge(im):
    """Wahrscheinlichkeit zwischen 0 und 1, dass das Bild ein Dokument zeigt. Rechnet nur auf der NAS."""
    pixels = numpy.asarray(im.resize((SIDE, SIDE), Image.BILINEAR), numpy.float32) / 255
    pixels = (pixels - numpy.float32([0.485, 0.456, 0.406])) / numpy.float32([0.229, 0.224, 0.225])
    return float(model("photo.onnx").run(None, {"input": pixels.transpose(2, 0, 1)[None]})[0][0][0])


def check():
    """Leerer Text, wenn alles laeuft, sonst der Grund."""
    if Image:
        try:
            judge(Image.new("RGB", (300, 400), "white"))
            find_sheet(Image.new("RGB", (300, 400), "white"))
        except Exception as e:
            return "Die Fotoerkennung läuft auf dieser NAS nicht: %s" % e
    return ERROR


# -- Zuschneiden -----------------------------------------------------------
def crop(im):
    """Schneidet das Blatt aus und zieht es gerade. Ohne sicheren Rand kommt das Bild unveraendert zurueck."""
    quad = find_sheet(im)
    if quad is None:
        return im
    side = [float(numpy.hypot(*(quad[i] - quad[(i + 1) % 4]))) for i in range(4)]
    w, h = max(side[0], side[2]), max(side[1], side[3])
    if abs(max(w, h) / min(w, h) / 2 ** 0.5 - 1) < 0.1:  # fast A4: Verzerrung durch schraege Aufnahme ausgleichen
        w, h = (w, w * 2 ** 0.5) if h > w else (h * 2 ** 0.5, h)
    w, h = int(round(w)), int(round(h))
    rows, right = [], []
    for (u, v), (x, y) in zip(((0, 0), (w, 0), (w, h), (0, h)), quad):
        rows += [[u, v, 1, 0, 0, 0, -x * u, -x * v], [0, 0, 0, u, v, 1, -y * u, -y * v]]
        right += [x, y]
    return im.transform((w, h), Image.PERSPECTIVE, numpy.linalg.solve(numpy.array(rows, float), numpy.array(right, float)),
                        Image.BICUBIC, fillcolor=(255, 255, 255))


def sheet_map(pixels):
    return model("sheet.onnx").run(None, {"input": (pixels.transpose(2, 0, 1)[None] - 0.5) * 4})[0][0, 0]


def find_sheet(im):
    """Die vier Ecken des Blatts, oben links beginnend im Uhrzeigersinn, oder None.

    sheet.onnx gibt fuer jeden Bildpunkt an, wie wahrscheinlich er zum Blatt gehoert.
    """
    pixels = numpy.asarray(im.resize((SHEET, SHEET), Image.BOX), numpy.float32) / 255
    chance, flipped = sheet_map(pixels), sheet_map(pixels[:, ::-1])[:, ::-1]
    inside, again = chance > 0.5, flipped > 0.5
    # Harte Schatten koennen ein Blatt scheinbar teilen. Dann widerspricht sich das Netz oder zoegert daneben.
    if (inside & again).sum() < SAME * (inside | again).sum() or ((chance > 0.05) & ~inside).sum() > DOUBT * inside.sum():
        return None
    scale = SMALL / max(im.size)
    size = max(1, round(im.width * scale)), max(1, round(im.height * scale))
    chance = numpy.asarray(Image.fromarray(chance).resize(size, Image.BILINEAR))
    region = centre_region(chance > 0.5)
    if region is None or region.mean() > 0.96:
        return None
    quad, fill = four_sides(region)
    if quad is None or fill < FILL or chance[region].mean() < SURE:
        return None
    return (quad + 0.5) / scale


def centre_region(mask):
    """Zusammenhaengende helle Flaeche, die in der Bildmitte liegt."""
    h, w = mask.shape
    seed = numpy.zeros_like(mask)
    seed[int(h * .4):int(h * .6) + 1, int(w * .4):int(w * .6) + 1] = True
    seed &= mask
    if seed.sum() < 0.02 * h * w:
        return None
    count = 0
    while seed.sum() != count:
        count = seed.sum()
        for axis in (0, 1):  # jede beruehrte Strecke einer Zeile oder Spalte auf einmal fuellen
            m, s = (mask, seed) if axis else (mask.T, seed.T)
            start = m & ~numpy.hstack([numpy.zeros((m.shape[0], 1), bool), m[:, :-1]])
            run = numpy.cumsum(start.ravel()).reshape(m.shape) * m
            hit = numpy.zeros(int(run.max()) + 1, bool)
            hit[run[s]] = True
            hit[0] = False
            seed = hit[run] if axis else hit[run].T
    return seed if 0.12 < seed.mean() < 0.985 else None


def four_sides(region):
    """Kleinstes passendes Viereck um die Flaeche und wie gut sie es ausfuellt."""
    points = []
    for y in numpy.flatnonzero(region.any(1)):
        x = numpy.flatnonzero(region[y])
        points += [(float(x[0]), float(y)), (float(x[-1]), float(y))]
    points = sorted(set(points))

    def turn(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    hull = []
    for part in (points, points[::-1]):
        line = []
        for q in part:
            while len(line) > 1 and turn(line[-2], line[-1], q) <= 0:
                line.pop()
            line.append(q)
        hull += line[:-1]
    while len(hull) > 4:  # die Kante weglassen, deren Nachbarn sich mit dem kleinsten Zuwachs treffen
        best = None
        for i in range(len(hull)):
            a, b, c, d = (hull[(i + k) % len(hull)] for k in range(4))
            r, s = (b[0] - a[0], b[1] - a[1]), (c[0] - d[0], c[1] - d[1])
            det = r[0] * s[1] - r[1] * s[0]
            if abs(det) < 1e-9:
                continue
            t = ((d[0] - a[0]) * s[1] - (d[1] - a[1]) * s[0]) / det
            u = ((d[0] - a[0]) * r[1] - (d[1] - a[1]) * r[0]) / det
            if t < 1 or u < 1:
                continue
            x = (a[0] + t * r[0], a[1] + t * r[1])
            grow = abs(turn(b, c, x))
            if best is None or grow < best[0]:
                best = grow, i, x
        if best is None:
            return None, 0
        _, i, x = best
        j, k = (i + 1) % len(hull), (i + 2) % len(hull)
        hull[j] = x
        del hull[k]
    if len(hull) < 4:
        return None, 0
    quad = numpy.array(hull)
    quad = numpy.roll(quad, -int(numpy.argmin(quad.sum(1))), 0)
    nxt = numpy.roll(quad, -1, 0)
    area = abs(float((quad[:, 0] * nxt[:, 1] - nxt[:, 0] * quad[:, 1]).sum())) / 2
    for i in range(4):  # ein Blatt hat annaehernd rechte Winkel
        a, b = quad[i - 1] - quad[i], quad[(i + 1) % 4] - quad[i]
        if abs(float(a @ b)) > 0.42 * numpy.hypot(*a) * numpy.hypot(*b):
            return None, 0
    return quad, float(region.sum()) / max(area, 1)


def taken(data):
    """Aufnahmezeit aus dem Foto oder None."""
    try:
        text = Image.open(io.BytesIO(data)).getexif().get_ifd(0x8769).get(36867)
        return time.mktime(time.strptime(str(text).strip("\0 "), "%Y:%m:%d %H:%M:%S"))
    except Exception:  # viele Bilder haben keine oder kaputte Angaben
        return None


def to_jpeg(im, size=None):
    if size and max(im.size) > size:
        im = im.copy()
        im.thumbnail((size, size), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=85)
    return out.getvalue()


def to_pdf(images):
    """Pro Bild eine Seite, laengste Kante so lang wie A4. Aufnahmeort und andere Metadaten sind nicht enthalten."""
    writer, out = PdfWriter(), io.BytesIO()
    for im in images:
        page = io.BytesIO()
        im.save(page, "PDF", resolution=max(im.size) / 11.69, quality=85)
        page.seek(0)
        writer.append(page)
    writer.write(out)
    return out.getvalue()
