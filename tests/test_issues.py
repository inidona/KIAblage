"""Tests für .github/scripts/issues.py, ohne GitHub und ohne Claude. Aufruf: python3 tests/test_issues.py"""
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
spec = importlib.util.spec_from_file_location("issues", os.path.join(ROOT, ".github/scripts/issues.py"))
I = importlib.util.module_from_spec(spec)
spec.loader.exec_module(I)
TOKEN = "sk-" + "ant-oat01-" + "Abc123Def456Ghi789Jkl012"  # erfunden


def user(name):
    return {"login": name, "type": "User"}


class T(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        self.addCleanup(setattr, I, "gh", I.gh)
        old = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(old)))
        self.remote = os.path.join(self.dir.name, "remote.git")
        self.work = os.path.join(self.dir.name, "work")
        self.git("init", "-q", "--bare", self.remote, cwd=self.dir.name)
        self.git("init", "-q", "-b", "main", self.work, cwd=self.dir.name)
        os.chdir(self.work)
        self.write("build.sh", "VERSION=0.7.1-0010\n")
        self.write("src/a.py", "a = 1\n")
        self.write("CLAUDE.md", "Regeln\n")
        self.write(".github/workflows/x.yml", "x\n")
        self.git("remote", "add", "origin", self.remote)
        self.git("add", "-A")
        self.git("commit", "-qm", "Anfang")
        self.issue = {"number": 7, "title": "Titel", "body": "Text", "state": "open", "user": user("fremd")}
        self.call = {"id": 50, "body": "@claude bitte", "user": user("inidona"), "author_association": "OWNER",
                     "created_at": "2030-01-02T03:04:05Z"}
        self.now, self.comments, self.pulls, self.runs, self.sent = dict(self.issue), [], [], [], []
        self.fail_pull = False
        os.environ.update(GITHUB_REPOSITORY="inidona/KIAblage", GITHUB_RUN_ID="100", TOKEN=TOKEN,
                          GITHUB_OUTPUT=os.path.join(self.dir.name, "out"),
                          GITHUB_EVENT_PATH=os.path.join(self.dir.name, "event"))
        os.environ.pop("ANTWORT", None)
        I.gh = self.gh

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org"] + list(args), check=True,
                              cwd=cwd, stdout=subprocess.PIPE, universal_newlines=True).stdout

    def write(self, path, text):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def gh(self, path, method="GET", data=None, accept=""):
        path = path.replace("repos/inidona/KIAblage", "")
        if method == "POST":
            if path == "/pulls" and self.fail_pull:
                raise RuntimeError("not permitted")
            self.sent.append((path, data))
            return {"number": 99}
        if "/runs?" in path:
            state = re.search(r"status=(\w+)", path)
            return {"workflow_runs": [r for r in self.runs if not state or r["status"] == state.group(1)]}
        if path.startswith("/issues/7/comments"):
            return self.comments
        if path.startswith("/pulls?"):
            return self.pulls
        if path == "/issues/7":
            return dict(self.now, body_html="<p>%s</p>" % self.now["body"]) if "full" in accept else self.now
        if path.startswith("/issues?"):
            return [dict(self.issue), {"number": 3, "state": "open", "title": "Anderes"}]
        raise AssertionError(path)

    def run_step(self, step, *args, **env):
        with open(os.environ["GITHUB_EVENT_PATH"], "w") as f:
            json.dump({"issue": self.issue, "comment": self.call}, f)
        open(os.environ["GITHUB_OUTPUT"], "w").close()
        os.environ.update(env)
        with contextlib.redirect_stdout(io.StringIO()):
            step(*args)
        with open(os.environ["GITHUB_OUTPUT"]) as f:
            return dict(line.rstrip("\n").split("=", 1) for line in f)

    # --- Text ---

    def test_clean(self):
        c = I.clean
        for bad in ("@jemand", "<img src=x>", "<!-- versteckt -->", "&#64;jemand", "[x](//evil.example)", "www.evil.example",
                    "[x]: //evil.example"):
            self.assertNotIn(bad, c("Text " + bad, 1000))
        self.assertNotIn("evil", c("[x](https://evil.example/a) HTTP://evil.example", 1000))
        own = "https://github.com/inidona/KIAblage/issues/3"
        self.assertEqual(c("siehe [hier](%s) und #3" % own, 1000), "siehe [hier](%s) und #3" % own)
        for bad in ("https://github.com/inidona/KIAblage-x/a", "https://github.com/inidona/KIAblage/../../evil/x",
                    "https://github.com/inidona/KIAblage/%2e%2e/%2E%2e/evil"):
            self.assertEqual(c(bad, 1000), "(Link entfernt)")
        self.assertEqual(c("a\u202eb\u200bc\x07", 1000), "abc")
        self.assertLess(len(c("x" * 9000, 100)), 130)
        for bad in ("fixes #3", "closes GH-3", "fixes " + own):
            self.assertFalse(re.search(r"(?i)#3|gh-3|issues/3", c(bad, 1000, True)))

    def test_leaks(self):
        raw = TOKEN.encode()
        forms = [TOKEN, TOKEN[4:24], TOKEN[::-1], raw.hex(), I.base64.b64encode(raw).decode(), " ".join(TOKEN),
                 I.base64.b64encode(b"ab" + raw).decode(), ".".join(TOKEN), TOKEN.swapcase(), TOKEN[10:22]]
        for f in forms:
            self.assertTrue(I.leaks("Text " + f + " Ende", TOKEN), f)
        self.assertFalse(I.leaks("Ein normaler Text über sk-ant und Schlüssel", TOKEN))

    def test_called(self):
        for yes in ("@claude", "@Claude bitte", "bitte @claude, danke", "> Zitat\n\n@claude"):
            self.assertTrue(I.called(yes), yes)
        for no in ("", None, "> @claude", "`@claude`", "```\n@claude\n```", "@claude-bot", "a@claude.example", "claude"):
            self.assertFalse(I.called(no), no)

    # --- Prüfen ---

    def test_triage_start(self):
        self.assertEqual(self.run_step(I.triage_start), {"weiter": "true"})
        with open(".issue/issue.md") as f:
            self.assertIn("Text", f.read())
        with open(".issue/andere.md") as f:
            self.assertEqual(f.read(), "#3 (Issue, open): Anderes\n")

    def test_triage_limit(self):
        done = [{"id": i, "conclusion": "success", "status": "completed"} for i in range(I.LIMIT - 1)]
        self.runs = done + [{"id": 60, "conclusion": "skipped", "status": "completed"},
                            {"id": 101, "conclusion": None, "status": "in_progress"}]
        self.assertEqual(self.run_step(I.triage_start), {"weiter": "true"})  # Übersprungene und spätere zählen nicht
        self.runs.append({"id": 70, "conclusion": None, "status": "in_progress"})
        self.assertEqual(self.run_step(I.triage_start), {"weiter": "false"})
        self.assertEqual(self.sent, [])

    def test_triage_post(self):
        self.run_step(I.triage_post, ANTWORT=json.dumps({"art": "fehler", "kommentar": "Liegt an @x"}))
        label, (path, data) = self.sent
        self.assertEqual(path, "/issues/7/comments")
        self.assertNotIn("@x", data["body"])
        self.assertEqual(label, ("/issues/7/labels", {"labels": ["bug"]}))
        self.comments, self.sent = [{"id": 1, "user": user(I.BOT), "body": data["body"]}], []
        self.run_step(I.triage_post)
        self.assertEqual(self.sent, [])  # nur einmal

    def test_triage_collect(self):
        data = {"art": "fehler", "kommentar": "Zeile 1\nZeile 2 ü"}
        out = self.run_step(I.triage_collect, self.log(json.dumps(data)))
        self.assertEqual(json.loads(out["antwort"]), data)

    def test_visible(self):
        html = """<p dir="auto">Fehler bei <code class="x">a &lt; b</code></p>
<p>Vor<!-- GEHEIM --> nach <img src="x" alt="a > GEHEIM" title="GEHEIM"> <a href="https://x.example" title="GEHEIM">Link</a></p>
<ul>
<li>eins</li>
<li>zwei</li>
</ul>
<div class="highlight" data-snippet-clipboard-copy-content="GEHEIM"><pre lang="GEHEIM"><code>[12:03]: Zeile
    eingerückt &lt;!-- sichtbar
</code></pre></div>
<table><tr><th>A</th><th>B</th></tr></table><p>G\u200but</p>"""
        text = I.visible(html)
        self.assertNotIn("GEHEIM", text)
        for part in ("Fehler bei a < b\n", "Vor nach (Bild) Link", "- eins\n", "```\n[12:03]: Zeile\n    eingerückt <!-- sichtbar\n```",
                     "| A| B", "Gut"):
            self.assertIn(part, text)
        self.assertEqual(I.visible(None), "")

    def test_triage_bad_answer(self):
        for bad in ({"art": "wontfix", "kommentar": "x"}, {"art": "fehler", "kommentar": ""}, [],
                    {"art": "fehler", "kommentar": "Zugang: " + TOKEN}):
            with self.assertRaises((SystemExit, I.Blocked)):
                self.run_step(I.triage_post, ANTWORT=json.dumps(bad))
        with self.assertRaises(I.Blocked):
            self.run_step(I.triage_post, ANTWORT="")
        self.assertEqual(self.sent, [])

    # --- Freigabe ---

    def test_fix_start(self):
        self.assertEqual(self.run_step(I.fix_start), {"weiter": "true"})
        self.assertEqual(self.sent, [])

    def test_fix_start_not_owner(self):
        for change in ({"user": user("fremd")}, {"author_association": "CONTRIBUTOR"}, {"body": "> @claude"}):
            old = dict(self.call)
            self.call.update(change)
            self.assertEqual(self.run_step(I.fix_start), {"weiter": "false"}, change)
            self.call = old
        for change in ({"state": "closed"}, {"pull_request": {}}):
            old = dict(self.issue)
            self.issue.update(change)
            self.assertEqual(self.run_step(I.fix_start), {"weiter": "false"}, change)
            self.issue = old
        self.assertEqual(self.sent, [])

    def test_fix_start_edited(self):
        self.now["body"] = "Etwas anderes"
        self.assertEqual(self.run_step(I.fix_start), {"weiter": "false"})
        self.assertIn("geändert", self.sent[0][1]["body"])

    def test_fix_start_busy(self):
        self.runs = [{"id": 90, "status": "in_progress", "display_title": "Issue #7"}]
        self.assertEqual(self.run_step(I.fix_start), {"weiter": "false"})
        self.assertEqual(self.sent, [])
        self.runs = [{"id": 90, "status": "in_progress", "display_title": "Issue #77"},
                     {"id": 110, "status": "queued", "display_title": "Issue #7"}]
        self.assertEqual(self.run_step(I.fix_start), {"weiter": "true"})

    def test_fix_start_open_pull(self):
        def pull(ref, body, repo="inidona/KIAblage"):
            return {"number": 12, "body": body, "head": {"ref": ref, "repo": {"full_name": repo}}}
        for p in (pull("issue/7-1", None), pull("x", "Behebt es.\nFixes #3, #7")):
            self.pulls = [p]
            self.assertEqual(self.run_step(I.fix_start), {"weiter": "false"})
            self.assertIn("#12", self.sent.pop()[1]["body"])
        for p in (pull("issue/77-1", "Fixes #77"), pull("x", "siehe #7"), pull("issue/7-1", "Fixes #7", "fremd/KIAblage")):
            self.pulls = [p]
            self.assertEqual(self.run_step(I.fix_start), {"weiter": "true"})

    def test_fix_text(self):
        self.comments = [{"id": 10, "user": user("fremd"), "body": "Fremder Text"},
                         {"id": 20, "user": user("inidona"), "body": "Hinweis vom Besitzer"},
                         {"id": 60, "user": user("inidona"), "body": "Später"}]
        self.run_step(I.fix_text)
        with open(".issue/issue.md") as f:
            self.assertNotIn("Hinweis vom Besitzer", f.read())
        with open(".issue/besitzer.md") as f:
            text = f.read()
        self.assertIn("Hinweis vom Besitzer", text)
        self.assertIn("@claude bitte", text)
        self.assertNotIn("Fremder Text", text)
        self.assertNotIn("Später", text)

    # --- Änderung veröffentlichen ---

    def fix(self, art="aenderung", tested="success", text="Ursache\ninidona: ok, fixes #3", **env):
        """Sammelt die Änderung im Arbeitsverzeichnis ein und veröffentlicht sie aus einem frischen Stand."""
        patch = os.path.join(self.dir.name, "p")
        data = json.dumps({"art": art, "titel": "Neu @x #3 fixes GH-3 [skip ci]", "beschreibung": text})
        out = self.run_step(I.fix_collect, self.log(data), patch)
        self.git("reset", "-q", "--hard")
        env = dict(dict(AENDERN="success", ANTWORT=out["antwort"], LEER=out["leer"], SHA256=out["sha256"], GETESTET=tested), **env)
        self.run_step(I.fix_post, patch, **env)
        return self.git("ls-remote", "origin", "refs/heads/issue/*").strip()

    def log(self, answer):
        path = os.path.join(self.dir.name, "log.json")
        with open(path, "w") as f:
            json.dump([{"type": "system"}, {"type": "result", "structured_output": json.loads(answer)}], f)
        return path

    def refused(self, *words):
        path, data = self.sent.pop()
        self.assertEqual((path, self.sent), ("/issues/7/comments", []))
        for w in words:
            self.assertIn(w, data["body"])

    def test_publish(self):
        self.write("src/a.py", "a = 2\n")
        self.write("tests/neu.py", "neu\n")
        self.write("build.sh", "VERSION=0.7.2-0011\n")
        self.assertIn("refs/heads/issue/7-100", self.fix())
        (path, pull), (_, note) = self.sent
        self.assertEqual((path, pull["draft"], pull["base"], pull["head"]), ("/pulls", True, "main", "issue/7-100"))
        self.assertTrue(pull["body"].startswith("Fixes #7\n"))
        self.assertIn("2030-01-02", pull["body"])
        self.assertIn("\n> inidona: ok", pull["body"])
        for text in (pull["body"], pull["title"], self.git("log", "-1", "--format=%B")):
            self.assertFalse(re.search(r"#3|@x|\[skip|(?i:GH-3)", text), text)
        self.assertIn("#99", note["body"])
        self.assertEqual(self.git("show", "--name-only", "--format=").split(), ["build.sh", "src/a.py", "tests/neu.py"])

    def test_publish_failed_tests_and_version(self):
        self.write("src/a.py", "a = 2\n")
        self.fix(tested="failure")
        body = self.sent[0][1]["body"]
        self.assertTrue(body.startswith("⚠️ **Bauen oder Testen ist fehlgeschlagen"))
        self.assertIn("nicht höher", body)

    def test_version_needs_both_numbers(self):
        for new, missing in (("0.7.2-0010", True), ("0.7.1-0011", True), ("0.7.2-0011", False), ("0.10.0-0011", False)):
            self.write("build.sh", "VERSION=%s\n" % new)
            self.git("add", "-A")
            self.assertEqual(I.version_missing(["src/a.py"]), missing, new)
        self.assertFalse(I.version_missing(["README.md"]))

    def test_locked(self):
        for path in ("CLAUDE.md", "src/claude.md", ".github/workflows/x.yml", ".github/scripts/neu.py", ".claude/settings.json",
                     "src/.claude/a", ".gitattributes", "src/.mcp.json", "openspec/config.yaml", "docs/AGENTS.md"):
            self.write(path, "neu\n")
            self.assertEqual(self.fix(), "", path)
            self.refused("selbst")
            self.git("clean", "-qfdx")

    def test_locked_rename_and_delete(self):
        os.rename("CLAUDE.md", "regeln.md")
        self.assertEqual(self.fix(), "")
        self.refused("CLAUDE.md")

    def test_locked_path_is_cleaned(self):
        self.write("a\n@jemand ![x](//evil.example)/CLAUDE.md", "x\n")
        self.assertEqual(self.fix(), "")
        body = self.sent[0][1]["body"]
        self.assertFalse(re.search(r"@jemand|\n@|\]\(//", body), body)

    def test_symlink_and_binary(self):
        os.symlink("CLAUDE.md", "link")
        self.assertEqual(self.fix(), "")
        self.refused("Link")
        os.remove(os.path.join(self.dir.name, "p"))
        self.git("clean", "-qfdx")
        with open("bild.png", "wb") as f:
            f.write(b"\0\1\2" * 50)
        with self.assertRaises(SystemExit):
            self.fix()
        self.assertFalse(os.path.exists(os.path.join(self.dir.name, "p")))  # kein Patch, also kein Artefakt
        with self.assertRaises(I.Blocked):  # die zweite Prüfung vor dem Veröffentlichen
            I.check_index()

    def test_secret_in_change(self):
        self.write("src/a.py", 'key = "%s"\n' % ("ghp_" + "a1B2" * 8))
        with self.assertRaises(SystemExit):
            self.fix()
        self.git("add", "-A")
        with self.assertRaises(I.Blocked):  # die zweite Prüfung vor dem Veröffentlichen
            I.check_index()
        self.write("src/a.py", 'key = "%s"\n' % TOKEN[::-1])
        with self.assertRaises(SystemExit):
            self.fix()

    def test_secret_in_description(self):
        self.write("src/a.py", "a = 2\n")
        for secret in ("ghp_" + "a1B2" * 8, TOKEN[::-1]):
            with self.assertRaises(SystemExit):
                self.fix(text="Text " * 1000 + secret)
            with self.assertRaises(SystemExit):
                self.run_step(I.triage_collect, self.log(json.dumps({"art": "fehler", "kommentar": secret})))
            self.assertEqual(os.path.getsize(os.environ["GITHUB_OUTPUT"]), 0)  # nichts weitergegeben

    def test_too_many_files(self):
        for i in range(I.MAX_FILES + 1):
            self.write("neu/%d.txt" % i, "x\n")
        self.assertEqual(self.fix(), "")
        self.refused("zu viel")

    def test_plan_only(self):
        self.write("openspec/changes/09-neu/proposal.md", "Vorschlag\n")
        self.assertTrue(self.fix(art="vorhaben"))
        self.sent.clear()
        self.write("openspec/changes/09-neu/tasks.md", "x\n")
        self.write("src/a.py", "a = 2\n")
        os.environ["GITHUB_RUN_ID"] = "101"
        self.assertNotIn("7-101", self.fix(art="vorhaben"))
        self.refused("Vorhaben")

    def test_nothing_published(self):
        self.assertEqual(self.fix(art="nichts"), "")
        self.refused("keine Änderung", "Ursache")
        self.write("src/a.py", "a = 2\n")
        self.assertEqual(self.fix(art="nichts"), "")
        self.refused("keine Änderung")
        self.write("src/a.py", "a = 2\n")
        self.assertEqual(self.fix(AENDERN="failure"), "")
        self.refused("nicht fertig")
        self.write("src/a.py", "a = 2\n")
        self.assertEqual(self.fix(SHA256="0"), "")
        self.refused("unterwegs")
        self.write("src/a.py", "a = 2\n")
        self.now["title"] = "Neu"
        self.assertEqual(self.fix(AENDERN="failure"), "")
        self.refused("geändert", "erneut `@claude`")

    def test_pull_not_permitted(self):
        self.fail_pull = True
        self.write("src/a.py", "a = 2\n")
        with self.assertRaises(SystemExit):
            self.fix()
        self.refused("Allow GitHub Actions", "issue/7-100", "Re-run")
        self.fail_pull = False
        self.git("reset", "-q", "--hard", "HEAD^")
        self.git("config", "user.name", "anderer Zeitpunkt")
        self.write("src/a.py", "a = 3\n")
        self.assertIn("issue/7-100", self.fix())  # derselbe Lauf noch einmal
        self.assertEqual(self.sent[0][0], "/pulls")

    def test_workflow_locks_match(self):
        """Die Sperren für Claude und die Prüfung danach nennen dieselben Dateien."""
        with open(os.path.join(ROOT, ".github/workflows/issue-beheben.yml"), encoding="utf-8") as f:
            text = f.read()
        found = {re.sub(r"^\*\*/|^\./|/\*\*$", "", re.sub(r"/\*\*$", "", p)).lower()
                 for p in re.findall(r"[,\"]Edit\(([^)]*)\)", text.split("--disallowedTools")[1])}
        self.assertEqual(found - {".issue"}, I.LOCKED_DIRS | I.LOCKED_NAMES | I.LOCKED_FILES)


if __name__ == "__main__":
    unittest.main()
