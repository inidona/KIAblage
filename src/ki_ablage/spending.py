"""Ausgaben aus Kontoauszuegen: Haiku ordnet jede Buchung einer Kategorie zu, gerechnet wird hier, in Cent.

Oben steht das Rechnen ohne Drive und Haiku, unten die Auswertung im Hintergrund (Spending). Buchungen liegen in
suche.db an einer Pruefsumme des Inhalts, damit Umbenennen und Verschieben nichts kostet.
"""
import calendar
import datetime
import hashlib
import re
import threading
import unicodedata

from . import doctext, guard, vault
from .drive import DriveError
from .haiku import EXPENSES, Haiku, HaikuBad, HaikuPause

RULES = 1  # erhoehen, wenn sich die Regeln zum Auslesen der Buchungen aendern: dann wird jeder Auszug neu bezahlt
PART_CHARS, PDF_PART, PAGES, SCAN_PAGES = 10000, 5, 60, 15  # SCAN_PAGES: so viele kennt Haiku vom Einsortieren
NAMED = re.compile(r"konto-?\s?ausz[uü]g|ums[aä]tze|kreditkarte", re.I)
MONTHS = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
FOLLOW = set("""und was wer wie viel hoch ist sind war waren steckt stecken steht fällt fallen gehört gehören zählt zählen heißt bedeutet verbirgt sich in im zu zur zum unter hinter dahinter
    dahinten bei beim mit von vom für auf aus der die das dem den genau genauer denn da alles drin zeig zeige mir mal bitte noch nochmal eigentlich buchungen empfänger details kategorie ausgaben ausgegeben
    wofür woraus besteht einzeln einzelnen einzelne liste posten schlüssel schlüssele schlüssle geld gebe ich""".split())
PERIOD = re.compile(r"\d|(?<![a-zäöüß])(?:%s|jahr|monat|woche|quartal|sommer|winter|weihnacht|heute|gestern|bisher|seit)" % "|".join(m.lower() for m in MONTHS))
CARD = re.compile(r"(?<!\d)(?:[3-6]\d{3}(?:[\s.-]{0,2}\d{4}){3}|3[47]\d\d[\s.-]{0,2}\d{6}[\s.-]{0,2}\d{5})(?!\d)")
DAY = re.compile(r"(?<!\d)(\d{1,2})\.(\d{1,2})\.((?:19|20)\d\d)(?!\d)|(?<!\d)((?:19|20)\d\d)-(\d\d)-(\d\d)(?!\d)")
DATE = re.compile(r"(?<!\d)(?<!\d\.)%s\.%s\.(?:(?:19|20)\d\d|\d\d)(?!\.?\d)|(?<!\d)(?<!\d-)(?:19|20)\d\d-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])(?!-?\d)"
                  % (r"(?:0?[1-9]|[12]\d|3[01])", r"(?:0?[1-9]|1[0-2])"))  # nur einzeln stehend, nicht als Teil einer gegliederten Nummer
LONG = re.compile(DATE.pattern + r"|\d(?:(?![\s.-]{1,2}(?:%s))[\s.-]{0,2}\d){7,}" % DATE.pattern)  # lange Nummern, ein Datum bleibt lesbar
NONE = ("anderes", "unklar")  # kein Auszug / Haikus Antwort auf diese Frage war unbrauchbar
OFF = "Die Auswertung wurde beendet, weil sich Einstellungen geändert haben."


# -- Kontonummern ----------------------------------------------------------
def luhn(digits):
    odd, even = digits[-1::-2], digits[-2::-2]
    return (sum(map(int, odd)) + sum(sum(divmod(2 * int(d), 10)) for d in even)) % 10 == 0


def mask(text):
    """Kuerzt Kontonummern auf vier Stellen. Gibt Text und volle Nummern zurueck, Konto 1 ist die erste in der Liste."""
    found = [(a, b, n) for a, b, n in guard.ibans(text)]
    for m in CARD.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        if luhn(digits) and not any(a < m.end() and m.start() < b for a, b, _ in found):
            found.append((m.start(), m.end(), digits))
    numbers, out, at = [], [], 0
    for a, b, n in sorted(found):
        if n not in numbers:
            numbers.append(n)
        out += [text[at:a], "[Konto %d, endet auf %s]" % (numbers.index(n) + 1, n[-4:])]
        at = b
    return "".join(out) + text[at:], numbers


def printed(number):
    """Kontonummer, wie Haiku sie abliest: eine IBAN ohne Leerzeichen, sonst nur Ziffern und Buchstaben."""
    whole = guard.ibans(number)
    return whole[0][2] if whole else re.sub(r"[^0-9A-Z]", "", number.upper())


def mark(key, user, number):
    return vault.tag(key, "konto", user.casefold(), number)[:32] if number else ""


# -- Datum und Betrag ------------------------------------------------------
def day(text):
    try:
        d = datetime.date.fromisoformat(text or "")
    except ValueError:
        return None
    return d if 1990 <= d.year <= datetime.date.today().year + 1 else None


def days(text):
    out = []
    for m in DAY.finditer(text):
        g = m.groups()
        d = day("%s-%02d-%02d" % ((g[2], int(g[1]), int(g[0])) if g[2] else (g[3], int(g[4]), int(g[5]))))
        if d:
            out.append(d)
    return out


def months_on(d, n):
    m = d.year * 12 + d.month - 1 + n
    y, m = m // 12, m % 12 + 1
    return datetime.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def cents(text):
    """„1.234,56“, „-1234.56“ oder „1.234,56-“ in Cent. None, wenn dort kein Betrag steht."""
    t = re.sub(r"[^\d,.+-]", "", (text or "").replace("−", "-"))
    minus = "-" in t
    t = t.strip("+-.,")
    m = re.match(r"([\d.,]*?)(?:[.,](\d{1,2}))?$", t)
    if not t or not m or not re.search(r"\d", t):
        return None
    c = int(re.sub(r"\D", "", m.group(1)) or 0) * 100 + int((m.group(2) or "0").ljust(2, "0"))
    return -c if minus else c


def fit(d, start, end):
    """Auf dem Auszug steht oft nur Tag und Monat. Ein falsch geratenes Jahr rueckt das hier gerade."""
    near = lambda x: start - datetime.timedelta(40) <= x <= end + datetime.timedelta(40)
    if start and end and not near(d):
        return next((x for x in (months_on(d, 12), months_on(d, -12)) if near(x)), d)
    return d


# -- Auszug zerlegen und zusammensetzen ------------------------------------
def parts(pages):
    """Teile fuer je eine Anfrage, moeglichst ganze Seiten. Muss gleich bleiben, sonst passt ein angefangener Auszug nicht mehr."""
    out, now = [], ""
    for p in pages:
        while p.strip():
            if len(now) + len(p) <= PART_CHARS:
                now, p = now + p + "\n", ""
            elif now:
                out.append(now)
                now = ""
            else:  # eine sehr lange Seite: vor einer Zeile trennen, die mit einem Datum beginnt
                cut = [m.start() for m in re.finditer(r"\n(?=\s*\d{1,2}\.\d{1,2}\.)", p[:PART_CHARS])] or [p[:PART_CHARS].rfind("\n")]
                cut = cut[-1] if cut[-1] > 0 else PART_CHARS
                out.append(p[:cut])
                p = p[cut:]
    return out + ([now] if now.strip() else [])


def take(st, r, numbers, key, user):
    """Uebernimmt die Antwort zu einem Teil."""
    real = lambda n: numbers[n - 1] if 1 <= n <= len(numbers) else ""
    st["kind"] = st["kind"] or r["kind"]
    if not st["mark"]:
        number = real(r["account"]) or printed(r["account_text"])
        st["mark"], st["last4"] = mark(key, user, number), re.sub(r"\D", "", number)[-4:]
    short = lambda t, n: LONG.sub(lambda m: m.group() if DATE.fullmatch(m.group()) else "…" + re.sub(r"\D", "", m.group())[-4:], mask(t.strip())[0])[:n]  # volle Nummern nicht speichern, auch falsch abgelesene nicht; nur ein Datum bleibt stehen
    st["bank"] = st["bank"] or short(r["bank"], 60)
    st["start"] = st["start"] or (r["start"] if day(r["start"]) else "")
    st["end"] = r["end"] if day(r["end"]) else st["end"]
    if st["opening"] is None:
        st["opening"] = cents(r["opening"])
    c = cents(r["closing"])
    st["closing"] = st["closing"] if c is None else c
    for b in r["bookings"]:
        c = int(round(b["euro"] * 100))
        if c:
            st["items"].append(dict(d=b["date"] if day(b["date"]) else "", who=short(b["payee"], 80) or "Unbekannt", what=short(b["purpose"], 120), c=c,
                                    cat=b["category"], to=mark(key, user, real(b["account"]))))


def blank(total, key_id):
    return dict(rules=RULES, key=key_id, kind="", bank="", mark="", last4="", start="", end="", opening=None, closing=None,
                total=total, done=0, bad=0, missing=0, items=[])


def complete(st):
    return bool(st and (st["kind"] in NONE or st["total"] and st["done"] >= st["total"]))


def span(st):
    """Zeitraum eines Auszugs, ersatzweise von der ersten bis zur letzten Buchung."""
    booked = [d for d in (day(i["d"]) for i in st["items"]) if d]
    first, last = st.get("seen") or ("", "")  # Datumsangaben im Text, falls Haikus Antwort unbrauchbar war
    return day(st["start"]) or min(booked, default=day(first)), day(st["end"]) or max(booked, default=day(last))


# -- Rechnen ---------------------------------------------------------------
def named(question):
    """Die eine Kategorie, nach der gefragt wird, oder None."""
    words = set(re.findall(r"\w+", unicodedata.normalize("NFC", question).casefold()))
    hits = [c for c in EXPENSES + ["Sparen"] if words & (set(re.findall(r"\w+", c.casefold())) - {"und"})]
    return hits[0] if len(hits) == 1 else None


def follow_up(question):
    """Nachfrage zur gezeigten Auswertung: genau eine Kategorie, sonst nur Fuellwoerter. „Wo ist der Kaufvertrag vom Haus?“ ist keine."""
    q, category = unicodedata.normalize("NFC", question).casefold(), named(question)
    if not category or PERIOD.search(q):
        return None
    return category if set(re.findall(r"\w+", q)) <= FOLLOW | set(re.findall(r"\w+", category.casefold())) else None


def label(st):
    kind = {"Kreditkarte": "Kreditkarte", "Sparkonto": "Sparkonto"}.get(st["kind"], "Konto")
    return " ".join(x for x in (kind, "…" + st["last4"] if st["last4"] else "", "(%s)" % st["bank"] if st["bank"] else "") if x)


def money(c):
    return ("%s%s,%02d €" % ("-" if c < 0 else "", "{:,}".format(abs(c) // 100).replace(",", "."), abs(c) % 100))


def merged(stmts):
    """Buchungen aller Auszuege. In sich ueberschneidenden Auszuegen eines Kontos zaehlt jede so oft, wie sie in einem hoechstens steht."""
    groups = {}
    for n, st in enumerate(stmts):
        start, end = span(st)
        for i in st["items"]:
            d = day(i["d"])
            d = fit(d, start, end) if d else end
            if d:
                groups.setdefault((st["mark"] or "ohne %d" % n, d, i["c"]), {}).setdefault(n, []).append(dict(i, d=d, st=st))
    out, words = [], lambda l: set(re.findall(r"\w+", " ".join(i["who"] for i in l).casefold()))
    for per in groups.values():
        taken, seen = [], []
        for n in sorted(per, key=lambda n: -len(per[n])):
            (a, b), new = span(stmts[n]), per[n]
            if taken:  # Auszuege, die sich nur an einem Tag beruehren: Andere Empfaenger sind dort andere Buchungen
                if any(None in (a, b, c, d) or min(b, d) > max(a, c) for c, d in taken):
                    continue
                new = [i for i in new if not words([i]) & words(seen)]
            taken.append((a, b))
            seen += new
        out += seen
    return out


def settled(items, stmts):
    """Zahlungen an Kreditkarten, zu denen eine Abrechnung vorliegt. Wahr: Der Betrag stimmt genau, falsch: Teilzahlung, oder die Abrechnung ist unvollstaendig."""
    cards = []
    for st in stmts:
        if st["kind"] == "Kreditkarte" and span(st)[1]:
            sums = {abs(st["closing"] or 0), abs(sum(i["c"] for i in st["items"] if i["cat"] not in ("Umbuchung", "Kreditkarte")))}
            vague = st["closing"] is None or st["bad"] or st["missing"] or st["done"] < st["total"]
            twin = next((c for c in cards if st["mark"] and (c["mark"], c["end"]) == (st["mark"], span(st)[1])), None)
            if twin:  # dieselbe Abrechnung liegt zweimal vor
                twin.update(sums=twin["sums"] | sums, left=max(twin["left"], *sums), vague=twin["vague"] and vague)
            else:
                cards.append(dict(mark=st["mark"], end=span(st)[1], sums=sums, left=max(sums), vague=vague))
    marks, out = {c["mark"] for c in cards if c["mark"]}, {}
    open_ = sorted((i for i in items if i["cat"] == "Kreditkarte" and i["st"]["kind"] != "Kreditkarte" and i["c"] < 0), key=lambda i: i["d"])
    for exact, first, last in ((True, -10, 45), (False, 0, 35)):
        for i in open_:
            if id(i) in out:
                continue
            for c in sorted(cards, key=lambda c: abs((i["d"] - c["end"]).days)):
                if i["to"] in marks and i["to"] != c["mark"] or not c["left"] or not first <= (i["d"] - c["end"]).days <= last:
                    continue
                if -i["c"] in c["sums"] if exact else -i["c"] <= c["left"] or c["vague"]:
                    c["left"] = 0 if exact else max(0, c["left"] + i["c"])
                    out[id(i)] = exact
                    break
    return out


def gaps(stmts, start, end):
    """Fehlende Monate je Konto."""
    out, accounts = [], {}
    for st in stmts:
        a, b = span(st)
        if st["mark"] and a and b:
            accounts.setdefault(st["mark"], []).append((a, b, st))
    for found in accounts.values():
        if min(a for a, _, _ in found) > end or max(b for _, b, _ in found) < start:  # Konto gab es da noch nicht oder nicht mehr
            continue
        missing, d = [], start.replace(day=1)
        while d <= end:
            last = d.replace(day=calendar.monthrange(d.year, d.month)[1])
            want = [d + datetime.timedelta(n) for n in range((last - d).days + 1)]
            bare = [x for x in want if start <= x <= end and not any(a <= x <= b for a, b, _ in found)]
            if len(bare) >= 10:
                name = "%s %d" % (MONTHS[d.month - 1], d.year)
                if missing and missing[-1][2] == d:  # schliesst direkt an
                    missing[-1][1:] = [name, last + datetime.timedelta(1)]
                else:
                    missing.append([name, name, last + datetime.timedelta(1)])
            d = last + datetime.timedelta(1)
        if missing:
            out.append("%s: Es fehlen Auszüge für %s." % (label(found[0][2]), ", ".join(a if a == b else a + " bis " + b for a, b, _ in missing)))
    return out


def evaluate(stmts, start, end, category=None, others=()):
    """stmts: vollstaendig oder teilweise gelesene Auszuege mit ref = {id, name}. others: weitere eigene Konten. Betraege am Ende in Euro."""
    notes, own = [], {st["mark"]: st["kind"] for st in list(others) + stmts if st["mark"]}
    items = merged(stmts)
    for i in items:
        if i["to"] in own and i["to"] != i["st"]["mark"]:
            kind = own[i["to"]]
            i["cat"] = "Sparen" if kind == "Sparkonto" else "Kreditkarte" if kind == "Kreditkarte" and i["c"] < 0 else "Umbuchung"
    paid, cats, used, moved = settled(items, stmts), {}, {}, []
    for i in items:
        if not start <= i["d"] <= end:
            continue
        st, cat = i["st"], i["cat"]
        used[id(st)] = st
        if cat == "Umbuchung" and i["c"] < 0 and st["kind"] != "Kreditkarte":
            moved.append(i)
        if cat in ("Umbuchung", "Eingang") or st["kind"] == "Sparkonto" and cat == "Sparen":
            continue
        if cat == "Kreditkarte":
            if st["kind"] == "Kreditkarte" or i["c"] > 0:
                continue
            if id(i) in paid:
                moved.append(i)
                if not paid[id(i)]:
                    notes.append("Die Kreditkartenzahlung über %s vom %s passt im Betrag nicht genau zur Abrechnung. Gezählt sind die Umsätze der Karte." % (money(-i["c"]), i["d"].strftime("%d.%m.%Y")))
                continue
            cat = "Sonstiges"
            notes.append("Zur Kreditkartenzahlung über %s vom %s fehlt die Abrechnung. Sie zählt unter „Sonstiges“." % (money(-i["c"]), i["d"].strftime("%d.%m.%Y")))
        cats.setdefault(cat, []).append(i)
    sums = {c: -sum(i["c"] for i in l) for c, l in cats.items()}
    saved, total = sums.pop("Sparen", 0), sum(sums.values())
    show = lambda i: dict(date=i["d"].isoformat(), payee=i["who"], purpose=i["what"], euro=-i["c"] / 100, id=i["st"]["ref"]["id"], name=i["st"]["ref"]["name"])

    # Kam das Geld auf einem Konto an, dessen Auszuege da sind? Viele Banken drucken die IBAN dazu nicht.
    words, used_in, away = lambda i: set(re.findall(r"\w+", i["who"].casefold())), set(), 0
    for i in sorted((i for i in moved if id(i) not in paid), key=lambda i: i["d"]):
        st = i["st"]
        there = [x for x in items if x["c"] == -i["c"] and id(x) not in used_in and x["st"] is not st and (x["st"]["mark"] != st["mark"] or not st["mark"])
                 and abs((x["d"] - i["d"]).days) <= 5 and (x["cat"] in ("Umbuchung", "Sparen") or st["mark"] and x["to"] == st["mark"] or words(x) & words(i))]
        if there:  # jeder Eingang deckt nur einen Abgang
            used_in.add(id(min(there, key=lambda x: abs((x["d"] - i["d"]).days))))
        elif not (i["to"] and i["to"] != st["mark"] and any(s["mark"] == i["to"] and None not in span(s) and span(s)[0] <= i["d"] <= span(s)[1] for s in stmts)):
            away -= i["c"]
    if away and not category:
        notes.append("Umbuchungen über %s gehen auf Konten, zu denen kein Auszug passt. Was von dort bezahlt wurde, fehlt hier." % money(away))
    if moved:
        cats["Umbuchungen"] = moved

    def entry(c, v):
        l = sorted(cats.get(c, []), key=lambda i: (i["c"], i["d"]))
        e = dict(name=c, euro=v / 100, share=round(100 * v / total, 1) if total > 0 and v >= 0 and c in sums else None)
        if not category:
            return dict(e, items=[show(i) for i in l])
        people = {}
        for i in l:
            people.setdefault(re.sub(r"[\W\d_]+", "", i["who"].casefold()) or i["who"], []).append(i)
        rows = [dict(payee=g[0]["who"], count=len(g), euro=-sum(i["c"] for i in g) / 100, items=[show(i) for i in g]) for g in people.values()]
        return dict(e, payees=sorted(rows, key=lambda r: -r["euro"]))

    rows = [entry(c, v) for c, v in sorted(sums.items(), key=lambda x: -x[1]) if not category or c == category]
    sources = []
    for st in stmts:
        a, b = span(st)
        if id(st) not in used and not (a <= end and b >= start if a and b else st["bad"]):
            continue
        used[id(st)] = st
        diff = None if st["opening"] is None or st["closing"] is None else st["opening"] + sum(i["c"] for i in st["items"]) - st["closing"]
        name = "„%s“" % st["ref"]["name"]
        if st["done"] < st["total"] or st["bad"]:
            notes.append(name + " ist nicht vollständig gelesen.")
        elif st["missing"] and diff != 0:
            notes.append("%s ist unvollständig: %s nicht lesen." % (name, "Eine Seite ließ sich" if st["missing"] == 1 else "%d Seiten ließen sich" % st["missing"]))
        if diff is None:
            notes.append(name + ": Anfangs- oder Endsaldo fehlt, die App kann das Ergebnis nicht mit dem Kontostand vergleichen.")
        elif diff:
            notes.append("%s: Der Kontostand geht nicht auf, Unterschied %s. Dort fehlt eine Buchung oder ein Betrag ist falsch gelesen." % (name, money(abs(diff))))
        if not st["mark"]:
            notes.append(name + ": Die Kontonummer ist nicht erkennbar. Überschneidet er sich mit einem anderen Auszug, zählen Buchungen doppelt.")
        sources.append(dict(st["ref"], ok=diff == 0))
    return dict(start=start.isoformat(), end=end.isoformat(), category=category, total=total / 100, rows=rows,
                saving=entry("Sparen", saved) if cats.get("Sparen") and category in (None, "Sparen") else None,
                moved=entry("Umbuchungen", -sum(i["c"] for i in moved)) if moved and not category else None,
                sources=sources, notes=list(dict.fromkeys(notes + gaps(stmts, start, min(end, datetime.date.today())))))


# -- Auswertung ------------------------------------------------------------
class Stop(Exception):
    """Schalter, Suche oder Freigabe sind weg: sofort aufhoeren."""


class Skip(Exception):
    """Dieser Auszug geht nicht. Der Text ist der Grund, leer heisst: nicht erwaehnen."""


class Spending:
    def __init__(self, engine):
        self.e, self.jobs, self.count = engine, {}, 0
        self.busy = threading.Lock()  # eine Auswertung zur Zeit, die zweite nutzt dann das Gespeicherte

    # Schluessel und Zustand
    def key(self):
        key = vault.load_key(self.e.cfg.key_file, create=True)
        return key, vault.tag(key, "kennung")[:8]

    def on(self):
        return bool(self.e.cfg["spending"] and self.e.cfg["search"] and self.e.allowed())

    def clear(self):
        self.jobs.clear()
        self.e.index.forget_statements()

    def settle(self):
        """Aufraeumen, wenn alles eingelesen ist."""
        index = self.e.index
        if index.q("SELECT 1 FROM links UNION ALL SELECT 1 FROM statements LIMIT 1"):
            key_id = self.key()[1]
            index.settle(lambda d: self.e.store.get(d) and not self.e.off_limits(d), lambda st: self.valid(st, key_id))

    def record(self, fid):
        """Der aktuelle Stand der Datei, wenn sie jetzt noch ausgewertet werden darf."""
        if not self.on():
            raise Stop(OFF)
        rec = self.e.store.get(fid)
        if not rec or not any(r["path"] == rec["root"] for r in self.e.cfg["roots"]) or not self.e.searchable(rec):
            raise Skip("")
        return rec

    # Welche Dokumente
    @staticmethod
    def dated(rec, facts, link):
        """Wann der Auszug ungefaehr liegt: (von, bis) oder None."""
        text = facts.get("date") or ""
        d = day(text) or re.match(r"\d{4}-\d\d(-00)?$", text) and day(text[:7] + "-15")  # nur Monat und Jahr: die Mitte zaehlt
        if d:
            return d, d
        m = re.search(r"(?<!\d)((?:19|20)\d\d)[-_. ]?(0[1-9]|1[0-2])(?:[-_. ]?([0-3]\d))?(?!\d)", rec["name"])
        if m:
            d = day("%s-%s-%s" % (m.group(1), m.group(2), m.group(3) or "15")) or day("%s-%s-15" % m.groups()[:2])
        else:
            d = max(days(rec["name"]), default=None)
        if d:
            return d, d
        return (day(link["first"]), day(link["last"])) if link and link["first"] else None

    def candidates(self, picks, root=None):
        """Moegliche Auszuege, das Neueste zuerst: (Datei, Zeitraum, sicher). Und was die App zurueckhaelt."""
        e, out, held = self.e, [], []
        known, heads, links = e.visible(root), e.index.heads(), e.index.links()
        read = e.index.stamped()
        roots = {r["path"] for r in e.cfg["roots"] if not root or r["path"] == root}
        for r in e.store.q("SELECT id,root,parent,name,status,note,data FROM files WHERE lower(name) LIKE '%.pdf' AND status NOT IN ('Steuerkopie','Foto')"):
            rec = e.store.get(r["id"])
            if not rec or rec["root"] not in roots or e.hidden(rec["root"], rec["parent"] + "/" + rec["name"]):
                continue
            facts = rec["data"].get("facts") or {}
            sure = facts.get("doc_type") == "Kontoauszug"
            likely = sure or bool(NAMED.search(rec["name"]))
            when = self.dated(rec, facts, links.get(rec["id"]))
            if rec["id"] in known:
                if likely or rec["id"] in picks or NAMED.search(heads.get(rec["id"], "")):
                    out.append((rec, when, sure))
            elif likely and ((rec["note"] or "").startswith(guard.MARK) or rec["id"] in read and e.searchable(rec)):
                held.append((rec, when))
        return out, held

    # Ein Auszug
    def current(self, fid):
        """Was zum heutigen Inhalt der Datei schon gespeichert ist: (Pruefsumme, Auszug)."""
        link = self.e.index.linked(fid)
        return link, self.valid(self.e.index.statement(link), self.key()[1]) if link else None

    def load(self, fid):
        """Holt die Datei und merkt sich, wann sie liegt. Ohne Haiku."""
        e, rec, stamp = self.e, self.record(fid), self.e.index.stamp(fid)
        try:
            content = e.drive().download(fid, rec["name"])
        except DriveError as x:
            raise Skip("konnte gerade nicht aus Drive geladen werden (%s)" % x)
        try:
            pdf = doctext.open_pdf(content)
            texts = doctext.page_texts(pdf, PAGES)
        except Exception:  # kaputt oder mit Passwort geschuetzt
            raise Skip("lässt sich nicht öffnen")
        good = [t if doctext.legible(t) else "" for t in texts]
        text = "\n".join(good)
        digest = doctext.digest(texts, content)
        found = days(text)
        with e.index.lock:
            self.record(fid)
            e.index.link(fid, rec["root"], stamp, digest, min(found).isoformat() if found else "", max(found).isoformat() if found else "")
        return rec, content, pdf, texts, good, digest, (min(found), max(found)) if found else None

    def read(self, rec, sure, wanted):
        """Liest einen Auszug, soweit noetig. Skip mit Grund, wenn das nicht geht."""
        e, fid = self.e, rec["id"]
        key, key_id = self.key()
        st = self.current(fid)[1]
        if complete(st):
            return self.usable(st)
        rec, content, pdf, texts, good, digest, when = self.load(fid)
        text = "\n".join(good)
        st = self.valid(e.index.statement(digest), key_id)
        if complete(st):
            return self.usable(st)
        if when and not wanted(*when):
            return
        facts = rec["data"].get("facts")
        if not rec["data"].get("allow") and (guard.in_text("\n".join(texts)) or guard.in_text(text)):  # auch bei Scans mit etwas Text
            raise Skip(guard.MARK.lower().strip())
        if doctext.enough(good):
            hidden, numbers = mask("\f".join(good))
            pages = hidden.split("\f")
            chunks = [lambda t=t: Haiku.block("pdf", text=t) for t in parts(pages)]
            size = lambda t: len(re.sub(r"\s", "", t))
            missing = sum(size(g) < 25 and (size(t) >= 25 or doctext.has_image(p)) for g, t, p in zip(good, texts, pdf.pages)) + max(0, len(pdf.pages) - PAGES)
        else:
            if not facts:
                raise Skip("ist ein Scan ohne lesbaren Text, den Haiku noch nicht kennt")
            if not sure:  # Haiku hat ihn beim Einsortieren gelesen und fuer etwas anderes gehalten
                return
            numbers, pages, n = [], [], min(len(pdf.pages), SCAN_PAGES)
            chunks = [lambda i=i: Haiku.block("pdf", doctext.subset(pdf, i, min(PDF_PART, n - i))) for i in range(0, n, PDF_PART)]
            missing = len(pdf.pages) - n
        if not st:
            st = dict(blank(len(chunks), key_id), missing=missing)
        if not sure and not st["done"] and not st.get("sure") and sum(bool(p.strip()) for p in pages) > 1:
            if not self.ask(fid, digest, st, lambda h: h.is_statement(Haiku.block("pdf", text=next(p for p in pages if p.strip())[:PART_CHARS])), self.confirm):
                return self.usable(st)
        while st["done"] < st["total"] and st["kind"] not in NONE:
            n = st["done"]
            try:
                block = chunks[n]()
            except HaikuBad as x:
                raise Skip(str(x))
            except Exception:  # pypdf wirft bei kaputten Seiten sehr verschiedene Fehler
                raise Skip("lässt sich nicht öffnen")
            self.ask(fid, digest, st, lambda h: h.statement(block, n + 1, st["total"], st), lambda s, r: self.add(s, r, numbers, key))

    @staticmethod
    def valid(st, key_id):
        return st if st and st["rules"] == RULES and st["key"] == key_id else None

    @staticmethod
    def usable(st):
        if st["kind"] == "unklar":
            raise Skip("Haiku konnte nicht erkennen, ob das ein Kontoauszug ist")

    @staticmethod
    def confirm(st, r):
        st["sure"] = r is not None and r["is_statement"]
        if not st["sure"]:
            st["kind"] = "unklar" if r is None else "anderes"
        return st["sure"]

    def add(self, st, r, numbers, key):
        if r is None:
            st["bad"] += 1
        else:
            take(st, r, numbers, key, self.e.cfg["user"])
        st["done"] += 1

    def ask(self, fid, digest, st, call, use):
        """Ein bezahlter Aufruf: vorher alles pruefen, danach sofort speichern, auch wenn die Antwort unbrauchbar war."""
        self.record(fid)
        if not self.e.cfg["api_key"]:
            raise HaikuPause("Zum Auswerten fehlt noch der API-Key.")
        if self.e.store.cost() >= self.e.cfg["budget"]:
            raise HaikuPause("Das Monatsbudget von %s $ ist erreicht. Erhöhe es unter „Einstellungen“ oder frag im nächsten Monat noch einmal." % ("%.2f" % self.e.cfg["budget"]).replace(".", ","), 3600)
        try:
            r = call(self.e.haiku())
        except HaikuBad as x:
            if not x.paid:
                raise Skip("konnte Haiku nicht lesen")
            r = None
        out = use(st, r)
        with self.e.index.lock:
            self.record(fid)
            self.e.index.save_statement(digest, st)
        return out

    # Ergebnis
    def stored(self, root=None):
        """Gespeicherte Auszuege, deren Datei gerade sichtbar ist."""
        e, seen, key_id = self.e, {}, self.key()[1]
        links, known = e.index.links(), e.visible(root)
        for fid, l in links.items():
            if fid in known and l["sum"] not in seen:
                st = self.valid(e.index.statement(l["sum"]), key_id)
                if st and st["done"] and st["kind"] not in NONE:
                    seen[l["sum"]] = dict(st, seen=(l["first"], l["last"]), ref=dict(id=fid, name=known[fid]["name"]))
        return list(seen.values())

    def result(self, start, end, category, problems=(), held=(), root=None):
        stmts = self.stored(root)
        if not (start and end):
            ends = [d for d in (span(st)[1] for st in stmts) if d]
            end = max(ends, default=datetime.date.today())
            start = months_on(end, -12) + datetime.timedelta(1)
        r = evaluate(stmts, start, end, category, self.stored() if root else ())
        r["root"] = root or ""
        r["problems"] = [dict(id=x["id"], name=x["name"], why=why) for x, why in problems]
        r["held"] = [dict(id=x["id"], name=x["name"]) for x in held]
        if self.e.unread:
            n = len(self.e.unread)
            r["notes"].append("%s noch nicht eingelesen, Auszüge können fehlen." % ("Ein Dokument ist" if n == 1 else "%d Dokumente sind" % n))
        return r

    def again(self, question, last, root=None):
        """Nachfrage zur gezeigten Auswertung, ganz ohne Haiku. None, wenn es keine ist."""
        same = last and (last.get("root") or None) == root  # fuer einen anderen Ordner ist vielleicht noch nicht alles gelesen
        category = follow_up(question) if same and self.on() else None
        start, end = (day(str(last.get(k) or "")) for k in ("start", "end")) if category else (None, None)
        if not (start and end):
            return None
        r = self.result(start, end, category, root=root)
        return r if r["sources"] else None

    def start(self, pick, picks, root=None):
        """Startet die Auswertung zu dem, was Haiku aus der Frage herausgelesen hat."""
        start, end = day(pick["start"]), day(pick["end"])
        if start and end and start > end:
            start, end = end, start
        if start and not end:  # „seit Oktober“
            end = max(start, datetime.date.today())
        elif end and not start:
            start = months_on(end, -12) + datetime.timedelta(1)
        return self.begin(start, end, None if pick["category"] == "alle" else pick["category"], picks, root)

    def begin(self, start, end, category, picks, root=None):
        self.count += 1
        job = dict(id=self.count, total=0, done=0, waiting=True, result=None, error=None)
        self.jobs = dict(list(self.jobs.items())[-4:] + [(job["id"], job)])
        job["thread"] = threading.Thread(target=self.work, args=(job, start, end, category, picks, root), daemon=True)
        job["thread"].start()
        return job["id"]

    def work(self, job, start, end, category, picks, root):
        try:
            with self.busy:
                job["waiting"] = False
                job["result"] = self.collect(job, start, end, category, picks, root)
        except Stop as x:
            job["error"] = str(x)
        except Exception as x:
            job["error"] = "Die Auswertung ist gescheitert. Stell die Frage noch einmal, fertige Auszüge kosten nichts mehr. Näheres steht im Protokoll."
            self.e.store.log("Die Auswertung der Kontoauszüge ist gescheitert: %s" % x, "fehler")

    def collect(self, job, start, end, category, picks, root):
        found, held = self.candidates(picks, root)
        problems, pause, dated, sure = [], None, [], {}
        job["total"] = len(found)
        for rec, when, known in found:  # Undatierte hier auf der NAS datieren, bevor etwas Geld kostet
            link, st = self.current(rec["id"])
            if st and st["kind"] == "anderes":
                continue
            if not when and not link:
                try:
                    when = self.load(rec["id"])[-1]
                except Skip as x:
                    if str(x):
                        problems.append((rec, str(x)))
                    continue
            dated.append((rec, when))
            sure[rec["id"]] = known
        far = datetime.date.min
        dated.sort(key=lambda x: x[1][1] if x[1] else far, reverse=True)
        today, newest = datetime.date.today(), None  # aus dem Text zaehlt kein Datum: Dort steht auch „gueltig bis 31.12.2027“
        for rec, w in dated:
            known = self.last(rec["id"]) or (w[1] if w and w[0] == w[1] and sure[rec["id"]] else None)
            newest = max(newest or far, min(known, today)) if known else newest

        def wanted(a, b):
            """Ohne Zeitraum: 13 Monate zurueck vom neuesten Auszug, der sicher einer ist. Bis der feststeht, eines nach dem anderen."""
            if start and end:
                return a <= months_on(end, 3) and b >= months_on(start, -1)
            return not newest or b >= months_on(newest, -13)

        job["total"] = sum(not w or wanted(*w) for _, w in dated)
        for rec, when in dated:
            if when and not wanted(*when):
                continue
            try:
                if pause:
                    self.record(rec["id"])
                    if not self.done(rec["id"]):
                        raise Skip(pause)
                else:
                    self.read(rec, sure[rec["id"]], wanted)
                    known = self.last(rec["id"])
                    newest = max(newest or far, min(known, today)) if known else newest
            except HaikuPause as x:
                pause = str(x)
                problems.append((rec, pause))
            except Skip as x:
                if str(x) == guard.MARK.lower().strip():
                    held.append((rec, None))
                elif str(x):
                    problems.append((rec, str(x)))
            job["done"] += 1
        if not self.on():
            raise Stop(OFF)
        return self.result(start, end, category, problems, [r for r, w in held if not w or wanted(*w)], root)

    def last(self, fid):
        """Letzter Tag eines fertig gelesenen Auszugs."""
        return span(self.current(fid)[1])[1] if self.done(fid) else None

    def done(self, fid):
        """Vollstaendig gelesen und wirklich ein Auszug."""
        st = self.current(fid)[1]
        return complete(st) and st["kind"] not in NONE
