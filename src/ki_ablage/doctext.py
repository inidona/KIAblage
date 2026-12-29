"""PDF- und Office-Dateien: Text lesen und unsichtbare Textebene in Scans schreiben."""
import hashlib
import io
import re
import zipfile
from xml.etree import ElementTree

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject

MAX_XML = 50 * 1024 * 1024
FONT = "/KiAblageF"


def office_text(ext, data):
    want = {"docx": r"word/(document|header\d*|footer\d*)\.xml$", "xlsx": r"xl/sharedStrings\.xml$",
            "pptx": r"ppt/slides/slide\d+\.xml$"}[ext]
    out = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [i for i in z.infolist() if re.match(want, i.filename)]
        if sum(i.file_size for i in names) > MAX_XML:
            raise ValueError("Datei ist entpackt zu groß")
        for i in names:
            raw = z.read(i)
            if b"<!DOCTYPE" in raw[:2000] or b"<!ENTITY" in raw:
                raise ValueError("Unzulässiges XML in der Datei")
            for el in ElementTree.fromstring(raw).iter():
                tag = el.tag.rsplit("}", 1)[-1]
                if tag == "t" and el.text:
                    out.append(el.text)
                elif tag in ("p", "si", "br"):
                    out.append("\n")
    return re.sub(r"\n{2,}", "\n", "".join(out)).strip()


def open_pdf(data):
    r = PdfReader(io.BytesIO(data))
    if r.is_encrypted:
        raise ValueError("Das PDF ist mit einem Passwort geschützt.")
    len(r.pages)
    return r


def is_signed(data):
    return b"/ByteRange" in data or b"/SigFlags" in data


def subset(reader, first, count):
    w = PdfWriter()
    for i in range(first, min(first + count, len(reader.pages))):
        w.add_page(reader.pages[i])
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def blank_pages(reader):
    """Seiten ohne nennenswerten Text, also vermutlich Scans."""
    return [i for i, t in enumerate(page_texts(reader)) if len(re.sub(r"\s", "", t)) < 25]


def page_texts(reader, limit=None):
    out = []
    for p in reader.pages[:limit]:
        try:
            out.append(p.extract_text() or "")
        except Exception:  # pypdf wirft bei kaputten Seiten sehr verschiedene Fehler
            out.append("")
    return out


def enough(texts):
    """Falsch bei Scans, auch wenn ein Stempel oder eine Seitenzahl als Text darin steht."""
    return len(re.sub(r"\s", "", "".join(texts))) >= 100


def digest(texts, content):
    """Pruefsumme des Textes, damit Umbenennen und neue Metadaten nicht zaehlen. Bei Scans ohne Text die der Datei."""
    return hashlib.sha256("\f".join(texts).encode("utf-8", "replace") if enough(texts) else content).hexdigest()


def has_image(page):
    try:
        found = page["/Resources"].get_object().get("/XObject")
        return any(x.get_object().get("/Subtype") == "/Image" for x in (found.get_object() if found else {}).values())
    except Exception:  # wie oben: im Zweifel nichts behaupten
        return False


def legible(text):
    """Falsch bei Zeichensalat wie /x23/x25: Manchen PDFs fehlt die Zuordnung der Zeichen zu Buchstaben."""
    words = [w for w in re.findall(r"(?<![/\w])[^\W\d_]{3,}", text) if 0.15 < len(re.findall(r"[aeiouyäöüáéèà]", w.lower())) / len(w) < 0.8]
    return sum(map(len, words)) >= 0.15 * len(re.sub(r"\s", "", text))


def _stream(data):
    s = DecodedStreamObject()
    s.set_data(data)
    return s


def add_text_layer(data, texts):
    """texts: {Seitenindex: Text}. Sichtbar aendert sich nichts (Textmodus 3 = unsichtbar)."""
    w = PdfWriter(clone_from=io.BytesIO(data))
    font = w._add_object(DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"), NameObject("/Encoding"): NameObject("/WinAnsiEncoding")}))
    for i, text in texts.items():
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if not lines:
            continue
        page = w.pages[i]
        box = page.mediabox
        left, top, height = float(box.left), float(box.top), float(box.height)
        step = height * 0.94 / len(lines)
        size = max(1.0, min(10.0, step * 0.85))
        ops = [b"Q q BT 3 Tr", ("%s %.2f Tf" % (FONT, size)).encode()]
        for n, line in enumerate(lines):
            raw = line.encode("cp1252", "replace").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
            y = top - height * 0.03 - step * (n + 0.8)
            ops.append(("1 0 0 1 %.2f %.2f Tm (" % (left + 20, y)).encode() + raw + b") Tj")
        ops.append(b"ET Q")
        res = page.get("/Resources")
        res = DictionaryObject(res.get_object()) if res is not None else DictionaryObject()
        fonts = res.get("/Font")
        fonts = DictionaryObject(fonts.get_object()) if fonts is not None else DictionaryObject()
        fonts[NameObject(FONT)] = font
        res[NameObject("/Font")] = fonts
        page[NameObject("/Resources")] = res
        old = page.get("/Contents")
        parts = ArrayObject()
        if old is not None:
            obj = old.get_object()
            if isinstance(obj, ArrayObject):
                parts.extend(obj)
            else:
                parts.append(page.raw_get("/Contents"))
        page[NameObject("/Contents")] = ArrayObject(
            [w._add_object(_stream(b"q\n"))] + list(parts) + [w._add_object(_stream(b"\n" + b"\n".join(ops) + b"\n"))])
    buf = io.BytesIO()
    w.write(buf)
    out = buf.getvalue()
    if len(PdfReader(io.BytesIO(out)).pages) != len(w.pages):
        raise ValueError("Prüfung der neuen PDF fehlgeschlagen")
    return out
