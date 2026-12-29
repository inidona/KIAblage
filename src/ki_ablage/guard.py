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
ACCESS = (r"(?:geheim|aktivierungs|freischalt(?:ungs)?|einladungs|registrierungs|zugangs|zugriffs|einmal|anmelde|verifizierungs|bestätigungs|lizenz|produkt)[- ]?"
          r"(?:schlüssel|codes?|keys?|pins?)|(?:activation|invitation|invite|registration|verification|licen[sc]e|product)[-_ ](?:codes?|keys?)")
WORDS = (r"(?:[a-zäöüß0-9]+[- ]?)?(?:passw(?:ort|örter|oerter|ord|ords|d)|kennw(?:ort|örter)|pwd|passphrase|zugangscode|(?:netzwerk|wlan|wpa2?|wi-?fi|sicherheits)[- ]?"
         r"(?:schlüssel|key)|api[-_ ]?(?:key|schlüssel|token|secret)|(?:client|access|secret)[-_ ]?(?:secret|key|token)|" + ACCESS + ")")
PINS = r"(?:[a-zäöü]+[- ])?(?:pin|puk)[12]?(?:-?code)?"
LABELED = re.compile(r"(?<![\w-])(?:%s)[ \t]*[:=][ \t]*\n?[ \t]*(\S+)([^\n]*)" % WORDS, re.I)
PIN = re.compile(r"(?<![\w-])(?:%s)[ \t]*[:=][ \t]*\n?[ \t]*\d{4,10}(?![\d.,/-]*\d)" % PINS, re.I)
ALONE = re.compile(r"^[ \t]*(?:%s)[ \t]*\n[ \t]*(\S+)[ \t]*$" % WORDS, re.I | re.M)
CELL = re.compile(r"^\s*[\"']?(?:%s)[\"']?\s*$" % WORDS, re.I)
RECOVERY = (r"(?:wiederherstellungs|rettungs|ersatz|notfall|backup|recovery|sicherungs)[-_ ]?(?:codes?|schlüssel|keys?)(?![a-zäöüß])"
            r"|(?:2fa|zwei-?faktor|two-?factor)[-_ ]?(?:codes?|backup)")
RECOVERY_TEXT = re.compile(r"(?<![a-zäöüß])(?:%s)" % RECOVERY, re.I)
CODE = re.compile(r"(?<![\w-])(?=[a-z0-9-]*\d)(?:[a-z0-9]{8,64}|[a-z0-9]{4,8}(?:-[a-z0-9]{4,8}){1,7})(?![\w-])|(?<![\d ])\d{4} \d{4}(?![ \d])", re.I)
NEAR = re.compile(r"(?<![a-zäöüß])(?:%s)(?![a-zäöüß])(.{0,200})" % ACCESS, re.I | re.S)
NUMBERED = re.compile(r"(?:nummer|nr\.?|iban|bic|telefon|tel\.?|fax|hrb)[ \t]*:?[ \t]*$", re.I)
TWO_FACTOR = re.compile(r"zwei-?(?:faktor|stufen)|two-?factor|\b2fa\b", re.I)
ASKED = re.compile(r"(?<![\w-])(?:%s|%s|%s)(?![a-zäöüß])" % (WORDS, PINS, RECOVERY), re.I)
# Laenge je Land, damit auch direkt angehaengter Text nicht stoert
IBAN = dict(DE=22, AT=20, CH=21, LI=21, NL=18, BE=16, LU=20, FR=27, MC=27, IT=27, SM=27, ES=24, PT=25, GB=22, IE=22, DK=18, SE=24, NO=15, FI=18, PL=28,
            CZ=24, SK=24, HU=28, SI=19, HR=21, RO=24, BG=22, GR=27, EE=20, LV=21, LT=20, MT=31, CY=28, TR=26)
NAME = re.compile(ACCESS + "|" + RECOVERY + r"|passw(ort|örter|oerter|ord)|kennw(ort|örter)|zugangsdaten|api[-_ ]?keys?\b|private[-_ ]?key", re.I)


def ibans(text):
    """Gueltige IBANs, auch mit Leerzeichen, Bindestrichen oder ueber einen Zeilenwechsel: [(Anfang, Ende, ohne Leerzeichen)]."""
    out, at = [], 0
    for m in re.finditer(r"(?=([A-Za-z]{2})[\s-]{0,3}\d[\s-]{0,3}\d)", text):
        n = IBAN.get(m.group(1).upper())
        if not n or m.start() < at:
            continue
        hit = re.compile(r"(?:[A-Za-z0-9][\s-]{0,3}){%d}[A-Za-z0-9]" % (n - 1)).match(text, m.start())
        code = re.sub(r"[\s-]", "", hit.group()).upper() if hit else ""
        if code and int("".join(str(int(c, 36)) for c in code[4:] + code[:4])) % 97 == 1:
            out.append((m.start(), hit.end(), code))
            at = hit.end()
    return out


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


def _code_near(text):
    """Steht kurz hinter „Aktivierungscode“ und Aehnlichem etwas Zufaelliges, auch ohne Doppelpunkt?"""
    for m in NEAR.finditer(text):
        for t in re.finditer(r"(?<![\w@./-])[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*(?![\w@/-]|\.\w)", m.group(1)):
            v = t.group()
            mixed = re.search(r"\d", v) and re.search(r"[A-Za-z]", v) or len(re.findall(r"[a-z][A-Z]", v)) >= 2
            if 6 <= len(v) <= 64 and mixed and not NUMBERED.search(m.group(1)[:t.start()]):
                return True
    return False


def asks(question):
    """Fragt jemand nach einem Passwort oder Code? Dafuer wird Haiku gar nicht erst gefragt."""
    return bool(ASKED.search(unicodedata.normalize("NFC", question)))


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
    plain, at = "", 0  # Kontonummern sehen aus wie Codes, geheim sind sie nicht
    for a, b, _ in ibans(text):
        plain, at = plain + text[at:a] + "Konto", b  # nicht „IBAN“: Was darauf folgt, gaelte sonst als Kontonummer
    plain += text[at:]
    if _code_near(plain) or re.search(r"geheimschlüssel", text, re.I) and TWO_FACTOR.search(text):
        return MARK + "einen Zugangscode"
    if PIN.search(text):
        return MARK + "eine PIN oder PUK"
    codes = [c for c in CODE.findall(plain) if not re.match(r"\d{4}-\d\d-\d\d$", c)]
    if len(set(codes)) >= 3 and RECOVERY_TEXT.search(plain) or _code_list(plain):
        return MARK + "Wiederherstellungscodes"
    lines = text.split("\n")
    cells = lines if ext == "xlsx" else re.split(r"[;,\t]", next((l for l in lines if l.strip()), "")) if ext == "csv" else ()
    if any(CELL.match(c) for c in cells):  # Tabelle mit einer Spalte fuer Passwoerter
        return MARK + "eine Passwortliste"
    return None
