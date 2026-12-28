"""Sucht lokal nach Passwoertern und Schluesseln, bevor ein Dokument an Haiku geht. Nur feste Muster, kein Modell."""
import re
import unicodedata

MARK = "Enthält vermutlich "  # daran erkennt die Oberflaeche solche Dokumente
TOKENS = (
    ("einen privaten Schlüssel", r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY|PuTTY-User-Key-File"),
    ("einen API-Key", r"\bsk-[A-Za-z0-9_-]{20,}|\b[sr]k_(?:live|test)_[A-Za-z0-9]{16,}|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}"
                      r"|\bgithub_pat_\w{30,}|\bglpat-[\w-]{20,}|\bxox[abprs]-[\w-]{10,}|\bAIza[\w-]{35}|\bhf_[A-Za-z0-9]{30,}"
                      r"|\bSG\.[\w-]{16,}\.[\w-]{16,}|\beyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}"),
    ("einen Wiederherstellungsschlüssel", r"\b(?:\d{6}-){7}\d{6}\b"),
)
WORDS = (r"(?:[a-zäöüß0-9]+[- ]?)?(?:passw(?:ort|örter|oerter|ord|ords|d)|kennw(?:ort|örter)|pwd|passphrase|zugangscode|(?:netzwerk|wlan|wpa2?|wi-?fi|sicherheits)[- ]?"
         r"(?:schlüssel|key)|api[-_ ]?(?:key|schlüssel|token|secret)|(?:client|access|secret)[-_ ]?(?:secret|key|token))")
PINS = r"(?:[a-zäöü]+[- ])?(?:pin|puk)[12]?(?:-?code)?"
LABELED = re.compile(r"(?<![\w-])(?:%s)[ \t]*[:=][ \t]*\n?[ \t]*(\S+)([^\n]*)" % WORDS, re.I)
PIN = re.compile(r"(?<![\w-])(?:%s)[ \t]*[:=][ \t]*\n?[ \t]*\d{4,10}(?![\d.,/-]*\d)" % PINS, re.I)
ALONE = re.compile(r"^[ \t]*(?:%s)[ \t]*\n[ \t]*(\S+)[ \t]*$" % WORDS, re.I | re.M)
CELL = re.compile(r"^\s*[\"']?(?:%s)[\"']?\s*$" % WORDS, re.I)
RECOVERY = (r"(?:wiederherstellungs|rettungs|ersatz|notfall|backup|recovery|sicherungs)[-_ ]?(?:codes?|schlüssel|keys?)(?![a-zäöüß])"
            r"|(?:2fa|zwei-?faktor|two-?factor)[-_ ]?(?:codes?|backup)")
RECOVERY_TEXT = re.compile(r"(?<![a-zäöüß])(?:%s)" % RECOVERY, re.I)
CODE = re.compile(r"(?<![\w-])(?=[a-z0-9-]*\d)(?:[a-z0-9]{8,64}|[a-z0-9]{4,8}(?:-[a-z0-9]{4,8}){1,7})(?![\w-])|(?<![\d ])\d{4} \d{4}(?![ \d])", re.I)
NAME = re.compile(RECOVERY + r"|passw(ort|örter|oerter|ord)|kennw(ort|örter)|zugangsdaten|api[-_ ]?keys?\b|private[-_ ]?key", re.I)


def _secret(value):
    """Sieht der Wert wie ein Geheimnis aus und nicht wie ein gewoehnliches Wort oder ein Verweis?"""
    v = value.strip("\"'“”„.,;()")
    if len(v) < 4 or len(set(v)) < 3 or re.match(r"(https?://|www\.)", v, re.I):
        return False
    return bool(re.search(r"\d", v) or re.search(r"[^\w\s/-]", v) or re.search(r"[a-zäöü][A-ZÄÖÜ]", v))


def _code_list(text):
    """Mindestens fuenf Zeilen, die jeweils nur aus einem gleich langen Zufallscode bestehen, auch ohne Ueberschrift."""
    rows = [l.strip() for l in text.split("\n")]
    rows = {l for l in rows if CODE.fullmatch(l) and len(l) >= 10 and re.search(r"[a-z]", l, re.I)}
    sizes = [len(l) for l in rows]
    return any(sizes.count(n) >= 5 for n in set(sizes))


def in_name(name):
    if NAME.search(unicodedata.normalize("NFC", name)):
        return MARK + "Zugangsdaten, dem Dateinamen nach"
    return None


def in_text(text, ext=""):
    """Grund als Text oder None. Der Fund selbst wird nie genannt, weil der Grund im Protokoll steht."""
    text = unicodedata.normalize("NFC", text).replace("\xa0", " ").replace("\r", "\n")
    for what, pattern in TOKENS:
        if re.search(pattern, text):
            return MARK + what
    for m in LABELED.finditer(text):
        only = not m.group(2).strip() and re.match(r"^[\w!?$%&#+*-]{4,}$", m.group(1)) and m.group(1)[0].islower()
        if _secret(m.group(1)) or only and m.group(1).casefold() not in ("siehe", "vergessen", "ändern", "erforderlich", "optional", "keine", "keines", "leer", "nein", "vergessen?"):
            return MARK + "ein Passwort oder einen Schlüssel"
    if any(_secret(m.group(1)) for m in ALONE.finditer(text)):
        return MARK + "ein Passwort oder einen Schlüssel"
    if PIN.search(text):
        return MARK + "eine PIN oder PUK"
    codes = [c for c in CODE.findall(text) if not re.match(r"\d{4}-\d\d-\d\d$", c)]
    if len(set(codes)) >= 3 and RECOVERY_TEXT.search(text) or _code_list(text):
        return MARK + "Wiederherstellungscodes"
    lines = text.split("\n")
    cells = lines if ext == "xlsx" else re.split(r"[;,\t]", next((l for l in lines if l.strip()), "")) if ext == "csv" else ()
    if any(CELL.match(c) for c in cells):  # Tabelle mit einer Spalte fuer Passwoerter
        return MARK + "eine Passwortliste"
    return None
