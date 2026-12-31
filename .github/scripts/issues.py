#!/usr/bin/env python3
"""Prüft und behebt Issues zusammen mit Claude (issue-pruefen.yml, issue-beheben.yml).

Claude liest Text von Fremden und bekommt deshalb nie ein Token, das etwas ändern darf. Alles, was Claude liefert, gilt
hier als fremde Eingabe: Dieses Skript entscheidet, was davon veröffentlicht wird. Tests: tests/test_issues.py
"""
import base64
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata
from urllib.parse import quote

LIMIT = 10  # so viele Issues prüft Claude höchstens an einem Tag (UTC)
LABELS = {"fehler": "bug", "wunsch": "enhancement", "frage": "question", "doppelt": "duplicate",
          "angaben_fehlen": "needs info"}
BOT = "github-actions[bot]"
MARK = "<!-- issue-pruefen -->"
MAX_FILES, MAX_PATCH = 60, 500_000
Z = "\u200b"  # unsichtbares Leerzeichen: Text sieht gleich aus, wirkt aber nicht mehr als Erwähnung, HTML oder Verweis

# Damit kann ein Issue weder Workflows noch Regeln für Claude noch Einstellungen von Git und Werkzeugen ändern.
# Dieselbe Liste steht als --disallowedTools in issue-beheben.yml.
LOCKED_DIRS = {".github", ".claude", ".husky", ".git"}
LOCKED_NAMES = {"claude.md", "claude.local.md", "agents.md", ".mcp.json", ".claude.json", ".gitmodules",
                ".gitattributes", ".gitignore", ".ripgreprc"}
LOCKED_FILES = {"openspec/config.yaml"}

SECRETS = re.compile(r"sk-[A-Za-z0-9_-]{16,}|gh[opsur]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|A(?:KI|SI)A[0-9A-Z]{16}"
                     r"|xox[abprs]-[\w-]{10,}|AIza[\w-]{30,}|eyJ[\w-]{10,}\.eyJ[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY")


class Blocked(Exception):
    """Wird nicht veröffentlicht. Der Text steht als Kommentar im Issue."""


# --- GitHub ---

def gh(path, method="GET", data=None):
    cmd = ["gh", "api", "-X", method, path] + (["--input", "-"] if data is not None else [])
    r = subprocess.run(cmd, input=None if data is None else json.dumps(data), stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, universal_newlines=True)
    if r.returncode:
        raise RuntimeError("%s %s: %s" % (method, path, (r.stdout + r.stderr).strip()[:500]))
    return json.loads(r.stdout) if r.stdout.strip() else None


def pages(path, key=None):
    for page in range(1, 11):
        data = gh("%s%sper_page=100&page=%d" % (path, "&" if "?" in path else "?", page))
        items = data[key] if key else data
        yield from items
        if len(items) < 100:
            return


def repo():
    return "repos/" + os.environ["GITHUB_REPOSITORY"]


def owner():
    return os.environ["GITHUB_REPOSITORY"].split("/")[0].lower()


def run_url():
    return "%s/%s/actions/runs/%s" % (os.environ.get("GITHUB_SERVER_URL", "https://github.com"),
                                      os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"])


def event():
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
        return json.load(f)


def output(name, value):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write("%s=%s\n" % (name, value))


def comment(nr, text):
    gh("%s/issues/%d/comments" % (repo(), nr), "POST", {"body": text})


def git(*args):
    return subprocess.run(["git", "-c", "core.quotePath=false"] + list(args), stdout=subprocess.PIPE, check=True).stdout


# --- Text von Claude ---

def clean(text, limit, strict=False):
    """Text von Claude für GitHub entschärfen. Er kann von einem Fremden beeinflusst sein.

    strict: für Pull Requests, dort würde „fixes #1“ beim Merge andere Issues schließen."""
    text = "".join(c for c in str(text).replace("\r\n", "\n")
                   if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cf", "Zl", "Zp"))
    if len(text) > limit:
        text = text[:limit] + " … (gekürzt)"
    own = re.escape("https://github.com/" + os.environ["GITHUB_REPOSITORY"]) + r"(?=[/#?\s)]|$)"

    def link(m):
        url = m.group()
        fine = not strict and re.match(own, url) and not re.search(r"(?i)\.\.|%2e|\\\\", url)
        return url if fine else "(Link entfernt)"
    text = re.sub(r"(?i)[a-z][a-z0-9+.-]*://[^\s)>\]]*", link, text)
    text = re.sub(r"(?i)\bwww\.", "www" + Z + ".", text)
    text = re.sub(r"\](?=[(:\[])(?!\(%s)" % own, "]" + Z, text)
    text = re.sub(r"<(?=[A-Za-z/!?])", "<" + Z, text)
    text = re.sub(r"&(?=#?\w+;)", "&" + Z, text)
    text = re.sub(r"@(?=\w)", "@" + Z, text)
    if strict:
        text = re.sub(r"(?i)#(?=\d)", "#" + Z, text)
        text = re.sub(r"(?i)\bgh-(?=\d)", "GH" + Z + "-", text)
    return text.strip()


def quoted(text):
    return "\n".join("> " + line for line in text.split("\n"))


def no_secrets(*texts):
    if any(SECRETS.search(t) for t in texts):
        raise Blocked("Das Ergebnis enthält etwas, das wie Zugangsdaten aussieht. Darum ist nichts davon veröffentlicht.")


def leaks(text, token):
    """Steckt der Zugang zum Claude-Abo im Text, auch in Stücken, rückwärts oder einfach umkodiert?"""
    text = re.sub(r"\s", "", text)
    raw = token.encode()
    forms = [token, token[::-1], raw.hex()]
    forms += [base64.b64encode(raw[i:]).decode().rstrip("=") for i in range(3)]
    return any(form[i:i + 16] in text for form in forms for i in range(max(1, len(form) - 15)))


def answer():
    try:
        data = json.loads(os.environ.get("ANTWORT") or "")
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise Blocked("Claude hat keine brauchbare Antwort geliefert.")
    return data


# --- Prüfen ---

def runs_today(workflow, me):
    """Läufe von heute vor diesem. Übersprungene zählen nicht, so kommt jeder Lauf zum selben Ergebnis."""
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    path = "%s/actions/workflows/%s/runs?created=%s" % (repo(), workflow, quote(">=" + today))
    return [r for r in pages(path, "workflow_runs")
            if r["id"] < me and r["conclusion"] not in ("skipped", "cancelled")]


def answered(nr):
    return any(c["user"]["login"] == BOT and MARK in (c["body"] or "")
               for c in pages("%s/issues/%d/comments" % (repo(), nr)))


def write_issue(issue, comments=()):
    os.makedirs(".issue", exist_ok=True)
    with open(".issue/issue.md", "w", encoding="utf-8") as f:
        f.write("# %s\n\n%s\n" % (issue["title"], issue["body"] or "(kein Text)"))
        for c in comments:
            f.write("\n--- Kommentar des Besitzers\n%s\n" % c["body"])


def triage_start():
    issue = event()["issue"]
    if len(runs_today("issue-pruefen.yml", int(os.environ["GITHUB_RUN_ID"]))) >= LIMIT:
        print("::notice::Obergrenze von %d Issues am Tag erreicht, dieses bleibt ungeprüft." % LIMIT)
        return output("weiter", "false")
    if answered(issue["number"]):
        print("::notice::Dieses Issue ist schon geprüft.")
        return output("weiter", "false")
    write_issue(issue)
    with open(".issue/andere.md", "w", encoding="utf-8") as f:
        for other in gh(repo() + "/issues?state=all&per_page=100"):
            if other["number"] != issue["number"]:
                kind = "Pull Request" if "pull_request" in other else "Issue"
                f.write("#%d (%s, %s): %s\n" % (other["number"], kind, other["state"], other["title"]))
    output("weiter", "true")


def triage_post():
    nr, data = event()["issue"]["number"], answer()
    label, text = LABELS.get(data.get("art")), clean(data.get("kommentar") or "", 4000)
    if not label or not text:
        raise SystemExit("Antwort ohne gültige Art oder ohne Kommentar, nichts veröffentlicht")
    try:
        no_secrets(text)
    except Blocked as e:
        raise SystemExit(str(e))
    if answered(nr):
        return print("Schon geprüft, nichts zu tun")
    comment(nr, "%s\n🤖 *Automatische Einschätzung von Claude, sie kann falsch sein. · Automated assessment by Claude, "
                "it may be wrong.*\n\n%s" % (MARK, text))
    gh("%s/issues/%d/labels" % (repo(), nr), "POST", {"labels": [label]})


# --- Beheben ---

def called(text):
    """Steht „@claude“ außerhalb von Zitaten und Code?"""
    text = re.sub(r"(?s)```.*?(```|$)|`[^`\n]*`", "", text or "")
    return any(re.search(r"(?<![\w/@.-])@claude(?![\w-])", line)
               for line in text.splitlines() if not line.lstrip().startswith(">"))


def open_pull(nr):
    fixes = re.compile(r"(?i)\b(?:fix(?:e[sd])?|close[sd]?|resolve[sd]?):?\s[^\n]*#%d\b" % nr)
    for p in pages(repo() + "/pulls?state=open"):
        same = (p["head"]["repo"] or {}).get("full_name") == os.environ["GITHUB_REPOSITORY"]
        if same and (p["head"]["ref"].startswith("issue/%d-" % nr) or fixes.search(p["body"] or "")):
            return p["number"]
    return None


def changed_since(issue):
    now = gh("%s/issues/%d" % (repo(), issue["number"]))
    return (now["title"], now["body"] or "") != (issue["title"], issue["body"] or "")


CHANGED = ("Das Issue wurde nach deinem Zuruf geändert. Lies es noch einmal und schreibe dann erneut `@claude`.")


def fix_start():
    e = event()
    issue, c, me = e["issue"], e["comment"], int(os.environ["GITHUB_RUN_ID"])
    nr = issue["number"]

    def stop(why, public=False):
        print("::notice::" + why)
        if public:
            comment(nr, why)
        output("weiter", "false")
    if c["user"]["login"].lower() != owner() or c["author_association"] != "OWNER" or "pull_request" in issue:
        return stop("Nur der Besitzer kann ein Issue freigeben.")
    if not called(c["body"]) or issue["state"] != "open":
        return stop("Kein Zuruf in einem offenen Issue.")
    busy = [r for state in ("in_progress", "queued")
            for r in pages("%s/actions/workflows/issue-beheben.yml/runs?status=%s" % (repo(), state), "workflow_runs")
            if r["id"] < me and r["display_title"] == "Issue #%d" % nr]
    if busy:
        return stop("Dieses Issue wird schon bearbeitet, der zweite Zuruf verfällt.")
    pull = open_pull(nr)
    if pull:
        return stop("Dazu gibt es schon #%d. Soll Claude neu anfangen, schließe ihn und schreibe noch einmal `@claude`."
                    % pull, True)
    if changed_since(issue):
        return stop(CHANGED, True)
    output("weiter", "true")


def fix_text():
    """Issue so bereitlegen, wie es beim Zuruf aussah, dazu nur Kommentare des Besitzers bis dahin."""
    e = event()
    issue, until = e["issue"], e["comment"]
    if changed_since(issue):
        raise SystemExit("Das Issue wurde nach dem Zuruf geändert")
    write_issue(issue, [c for c in pages("%s/issues/%d/comments" % (repo(), issue["number"]))
                        if c["user"]["login"].lower() == owner() and c["id"] < until["id"]] + [until])


def fix_collect(target):
    """Änderung von Claude einsammeln, läuft noch im Job mit dem Zugang zum Abo."""
    git("add", "-A")
    patch = git("diff", "--cached", "--binary", "--no-renames", "--no-ext-diff", "--no-textconv")
    if len(patch) > MAX_PATCH:
        raise SystemExit("Die Änderung ist zu groß")
    if leaks(patch.decode("utf-8", "replace") + (os.environ.get("ANTWORT") or ""), os.environ["TOKEN"]):
        raise SystemExit("Das Ergebnis enthält Zugangsdaten und wird verworfen")
    with open(target, "wb") as f:
        f.write(patch)
    output("leer", "false" if patch else "true")
    output("sha256", hashlib.sha256(patch).hexdigest())


def locked(path):
    parts = path.lower().split("/")
    return bool(LOCKED_DIRS & set(parts)) or parts[-1] in LOCKED_NAMES or path.lower() in LOCKED_FILES


def check_index():
    """Vorgemerkte Änderung prüfen, gibt die Dateien zurück."""
    files = []
    raw = git("diff", "--cached", "--raw", "--no-renames", "-z").decode("utf-8", "replace").split("\0")
    for info, path in zip(raw[::2], raw[1::2]):
        files.append(path)
        if locked(path):
            raise Blocked("Die Änderung betrifft `%s`. Workflows, Regeln für Claude und Einstellungen von Git und "
                          "Werkzeugen ändert nur der Besitzer selbst." % path.replace("`", ""))
        if info.split()[1] not in ("100644", "100755", "000000"):
            raise Blocked("Die Änderung enthält einen Link oder ein Untermodul, das ist nicht erlaubt.")
    if len(files) > MAX_FILES:
        raise Blocked("Die Änderung betrifft mehr als %d Dateien, das ist zu viel auf einmal." % MAX_FILES)
    if re.search(rb"(?m)^-\t-\t", git("diff", "--cached", "--numstat", "--no-renames")):
        raise Blocked("Die Änderung enthält Binärdateien, die lassen sich nicht prüfen.")
    added = [line[1:] for line in git("diff", "--cached", "--no-renames", "--no-ext-diff").decode("utf-8", "replace")
             .split("\n") if line.startswith("+")]
    no_secrets("\n".join(added), "\n".join(files))
    return files


def version(ref):
    m = re.search(rb"\bVERSION=(\d+)\.(\d+)\.(\d+)-(\d+)\b", git("show", ref + ":build.sh"))
    return (tuple(int(n) for n in m.groups()[:3]), int(m.group(4))) if m else ((0,), 0)


def version_missing(files):
    """Ändert sich das Paket, müssen Version und Baunummer höher sein, sonst erkennt DSM kein Update."""
    if not any(f.startswith(("src/", "spk/")) or f in ("build.sh", "requirements.txt", "tools/noexecstack.py")
               for f in files):
        return False
    old, new = version("HEAD"), version("")
    return not (new[0] > old[0] and new[1] > old[1])


def pull_body(nr, data, files, tested, when):
    notes = []
    if not tested:
        notes.append("⚠️ **Bauen oder Testen ist fehlgeschlagen**, siehe [Lauf](%s)." % run_url())
    if version_missing(files):
        notes.append("⚠️ **Die Nummer in `build.sh` ist nicht höher als auf `main`.** Ohne neue Nummer erkennt DSM kein "
                     "Update.")
    return "\n\n".join(notes + [
        "Fixes #%d" % nr,
        "Von Claude geschrieben, auf Zuruf des Besitzers. Grundlage ist der Text des Issues vom %s." % when,
        ("Bauen und Testen hat geklappt. " if tested else "")
        + "Das Paket zum Ausprobieren hängt, wenn es gebaut wurde, ein bis zwei Tage am [Lauf](%s)." % run_url(),
        "**Vor „Ready for review“ und Merge:** Änderung lesen, besonders `build.sh`, `tests`, `tools`, `spk` und "
        "`requirements.txt`. Nach dem Merge laufen sie auf dem eigenen Runner. Das Review startet mit „Approve workflows "
        "to run“.",
        "### Beschreibung von Claude, ungeprüft",
        quoted(clean(data.get("beschreibung") or "(keine)", 6000, True))])


def fix_post(patch):
    e = event()
    issue, nr = e["issue"], e["issue"]["number"]
    try:
        if os.environ.get("AENDERN") != "success":
            raise Blocked("Claude ist nicht fertig geworden, zum Beispiel weil das Nutzungslimit erreicht ist oder das "
                          "Issue inzwischen geändert wurde.")
        data = answer()
        text = clean(data.get("beschreibung") or "", 4000, True)
        title = re.sub(r"[^\w .,:()„“/–-]", "", clean(data.get("titel") or "", 90, True).replace("\n", " ")).strip()
        no_secrets(text, title)
        if os.environ.get("LEER") != "false":
            raise Blocked("Claude hat nichts geändert.\n\n" + quoted(text or "(keine Begründung)"))
        with open(patch, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != os.environ["SHA256"]:
                raise Blocked("Die Änderung wurde unterwegs verändert und ist verworfen.")
        git("apply", "--cached", "--whitespace=nowarn", patch)
        files = check_index()
        if data.get("art") == "vorhaben" and not all(f.startswith("openspec/changes/") for f in files):
            raise Blocked("Das ist ein größeres Vorhaben, die Änderung enthält aber mehr als den Vorschlag dazu.")
        if changed_since(issue):
            raise Blocked(CHANGED)
        pull = open_pull(nr)
        if pull:
            raise Blocked("Inzwischen gibt es schon #%d." % pull)
    except Blocked as why:
        comment(nr, "Es ist kein Pull Request entstanden. %s\n\n[Lauf](%s)" % (why, run_url()))
        return
    title = title or "Vorschlag"
    branch = "issue/%d-%s" % (nr, os.environ["GITHUB_RUN_ID"])
    body = pull_body(nr, data, files, os.environ.get("GETESTET") == "success", e["comment"]["created_at"])
    git("-c", "user.name=" + BOT, "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
        "commit", "-q", "-m", "%s\n\nZu Issue #%d" % (title, nr))
    git("push", "-q", "origin", "HEAD:refs/heads/" + branch)
    try:
        pull = gh(repo() + "/pulls", "POST", {"title": "Issue %d: %s" % (nr, title), "head": branch, "base": "main",
                                              "body": body, "draft": True})
    except RuntimeError as err:
        print("::error::" + str(err).replace("\n", " "))
        comment(nr, "Die Änderung liegt auf dem Branch `%s`, der Pull Request ließ sich aber nicht anlegen. Ist unter "
                    "Settings > Actions > General „Allow GitHub Actions to create and approve pull requests“ an?\n\n"
                    "[Lauf](%s)" % (branch, run_url()))
        raise SystemExit(1)
    comment(nr, "Entwurf: #%d. Das Review startet dort mit „Approve workflows to run“." % pull["number"])


if __name__ == "__main__":
    {"triage-start": triage_start, "triage-post": triage_post, "fix-start": fix_start, "fix-text": fix_text,
     "fix-collect": fix_collect, "fix-post": fix_post}[sys.argv[1]](*sys.argv[2:])
