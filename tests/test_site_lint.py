"""Tests for tools/site_lint.py, the land gate of this static site.

Run: python3 -m unittest discover -s tests

Each test names the failure it guards. The lint is run on the real site and on copies of it with one thing broken,
so a lint that stopped catching a regression fails here before it lets one through. Every run of the lint's command
line happens with WITNESS_ROOT and WORKSPACES_ROOT pointed at empty temp folders: no test writes to the real Witness.
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LINT = REPO / "tools" / "site_lint.py"

sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("site_lint", LINT)
site_lint = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(site_lint)

# Built from code points so this file carries no banned glyph itself.
EM_DASH, EN_DASH, ARROW, ELLIPSIS = chr(0x2014), chr(0x2013), chr(0x2192), chr(0x2026)
META = '<meta name="robots" content="noindex, nofollow">'

# A stand-in for Witness's emit.py that records each call as one JSON line, so a test can read what was reported.
RECORDING_EMIT = '''
import json, os
def emit(product, event, **kwargs):
    with open(os.path.join(os.path.dirname(__file__), "calls.jsonl"), "a") as f:
        f.write(json.dumps({"product": product, "event": event, **kwargs}) + "\\n")
    return True
'''


class SiteCopy(unittest.TestCase):
    """Gives each test a private copy of the real site files to break."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.site = Path(self._tmp.name) / "site"
        self.site.mkdir()
        for path in list(REPO.glob("*.html")) + list(REPO.glob("*.md")) + [REPO / "robots.txt"]:
            shutil.copy(path, self.site / path.name)

    def problems(self):
        return site_lint.lint(self.site)[0]

    def rewrite(self, name, old, new):
        path = self.site / name
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text, f"the fixture edit needs {old!r} in {name}")
        path.write_text(text.replace(old, new), encoding="utf-8")


class RealSite(unittest.TestCase):
    def test_the_site_as_committed_passes(self):
        # Guards: a land of a site that is already indexable or carries a banned glyph.
        problems, counts = site_lint.lint(REPO)
        self.assertEqual(problems, [])
        self.assertGreaterEqual(counts["pages"], 1)
        self.assertGreaterEqual(counts["files"], 3)  # index.html, README.md, AGENTS.md at the least


class NoindexGuard(SiteCopy):
    def test_removed_meta_tag_is_caught(self):
        # Guards: an edit to <head> that drops the tag, so the not-public page gets indexed.
        self.rewrite("index.html", META, "")
        self.assertTrue(any("no <meta name=\"robots\">" in p for p in self.problems()))

    def test_commented_out_meta_tag_is_caught(self):
        # Guards: a tag switched off "for a moment" inside a comment, which a text search would still find.
        self.rewrite("index.html", META, f"<!-- {META} -->")
        self.assertTrue(any(p.startswith("index.html: no <meta") for p in self.problems()))

    def test_weakened_meta_tag_is_caught(self):
        # Guards: the tag kept but its content loosened; each of these lets a crawler index or follow.
        for content in ("index, follow", "noindex", "nofollow", ""):
            with self.subTest(content=content):
                self.setUp()
                self.rewrite("index.html", META, f'<meta name="robots" content="{content}">')
                self.assertTrue(any("it must say noindex, nofollow" in p for p in self.problems()))

    def test_second_weaker_meta_tag_is_caught(self):
        # Guards: a pasted template header that adds a second robots tag saying index, beside the good one.
        self.rewrite("index.html", META, META + '\n<meta name="robots" content="index, follow">')
        self.assertEqual(sum("it must say noindex, nofollow" in p for p in self.problems()), 1)

    def test_meta_tag_only_in_body_is_caught(self):
        # Guards: the tag moved out of <head> by a layout edit, where crawlers are not required to read it.
        self.rewrite("index.html", META, "")
        self.rewrite("index.html", "</body>", META + "</body>")
        self.assertTrue(any(p.startswith("index.html: no <meta") for p in self.problems()))

    def test_equivalent_spellings_pass(self):
        # Guards: a false block on a tag that does protect the page (case, order, self-closing, "none").
        for tag in ('<META NAME="Robots" CONTENT="NOFOLLOW,NOINDEX">', '<meta name="robots" content="none" />',
                    '<meta content="noindex, nofollow, noarchive" name="robots"/>'):
            with self.subTest(tag=tag):
                self.setUp()
                self.rewrite("index.html", META, tag)
                self.assertEqual(self.problems(), [])

    def test_new_page_without_the_tag_is_caught(self):
        # Guards: a second page added to the site without the tag index.html carries.
        (self.site / "about.html").write_text("<html><head><title>About</title></head><body></body></html>")
        self.assertTrue(any(p.startswith("about.html: no <meta") for p in self.problems()))

    def test_missing_index_page_is_caught(self):
        # Guards: a rename or delete of index.html passing the gate because there was nothing left to check.
        (self.site / "index.html").unlink()
        self.assertIn("index.html: missing; the site has no page", self.problems())


class RobotsTxtGuard(SiteCopy):
    def test_opened_robots_txt_is_caught(self):
        # Guards: robots.txt edited so crawlers are let in; each text below allows some or all of the site.
        for text in ("User-agent: *\nDisallow:\n", "User-agent: *\nAllow: /\n", "User-agent: Googlebot\nDisallow: /\n",
                     "User-agent: *\nDisallow: /\nAllow: /index.html\n", "# User-agent: *\n# Disallow: /\n",
                     "User-agent: *\nDisallow: /private/\n", ""):
            with self.subTest(text=text):
                (self.site / "robots.txt").write_text(text)
                self.assertTrue(any(p.startswith("robots.txt:") for p in self.problems()))

    def test_missing_robots_txt_is_caught(self):
        # Guards: robots.txt deleted, which every crawler reads as "everything is allowed".
        (self.site / "robots.txt").unlink()
        self.assertIn("robots.txt: missing; crawlers are not told to stay out", self.problems())

    def test_closed_robots_txt_with_other_groups_passes(self):
        # Guards: a false block when a group for one named crawler is added beside the closed group for all.
        (self.site / "robots.txt").write_text(
            "user-agent: GPTBot\nDisallow: /\n\nUser-Agent: *   # everyone\nDISALLOW: /\n")
        self.assertEqual(self.problems(), [])


class GlyphGuard(SiteCopy):
    def test_each_banned_glyph_is_caught_in_the_page_and_the_readme(self):
        # Guards: a banned glyph typed back into house text after it was removed by hand.
        for name in ("index.html", "README.md"):
            for glyph, kind in ((EM_DASH, "em dash"), (EN_DASH, "en dash"), (ARROW, "arrow glyph"),
                                (ELLIPSIS, "ellipsis character")):
                with self.subTest(name=name, kind=kind):
                    self.setUp()
                    with open(self.site / name, "a", encoding="utf-8") as f:
                        f.write(f"\nlast line {glyph} here\n")
                    last = len((self.site / name).read_text(encoding="utf-8").splitlines())
                    self.assertEqual(self.problems(), [f"{name}:{last}: {kind} (U+{ord(glyph):04X})"])

    def test_character_references_are_caught(self):
        # Guards: the glyph coming back as an HTML reference, which shows the same glyph and a byte search misses.
        for ref in ("&mdash;", "&ndash;", "&rarr;", "&hellip;", "&#8212;", "&#x2014;", "&#8594;", "&larr;"):
            with self.subTest(ref=ref):
                self.setUp()
                self.rewrite("index.html", "</body>", f"<p>a {ref} b</p></body>")
                self.assertEqual(len(self.problems()), 1)

    def test_kit_block_is_skipped_and_the_rest_of_agents_md_is_not(self):
        # Guards: both halves. The kit installer owns its block, so a glyph there must not block this repo's lands;
        # a glyph this repo adds outside the block must still be caught, on its true line.
        self.rewrite("AGENTS.md", "<!-- session-kit:end -->", f"kit text {EM_DASH}\n<!-- session-kit:end -->")
        self.assertEqual(self.problems(), [])
        with open(self.site / "AGENTS.md", "a", encoding="utf-8") as f:
            f.write(f"\nour own note {ARROW}\n")
        last = len((self.site / "AGENTS.md").read_text(encoding="utf-8").splitlines())
        self.assertEqual(self.problems(), [f"AGENTS.md:{last}: arrow glyph (U+2192)"])


class CommandLine(SiteCopy):
    """The gate as `session land` runs it: a process whose exit status decides the land."""

    def run_lint(self, witness_root=None):
        empty = Path(self._tmp.name) / "empty"
        empty.mkdir(exist_ok=True)
        env = dict(os.environ, WITNESS_ROOT=str(witness_root or empty), WORKSPACES_ROOT=str(empty))
        env.pop("WITNESS_INBOX", None)
        return subprocess.run([sys.executable, "-B", str(LINT), "--root", str(self.site)], env=env,
                              capture_output=True, text=True, timeout=60)

    def witness(self, emit_source):
        root = Path(self._tmp.name) / "witness"
        (root / "src").mkdir(parents=True, exist_ok=True)
        (root / "src" / "emit.py").write_text(emit_source)
        return root

    def calls(self, root):
        path = root / "src" / "calls.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def test_exit_status_follows_the_verdict(self):
        # Guards: a gate that prints the problem and still exits 0, which `session land` reads as a pass.
        good = self.run_lint()
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
        self.assertIn("site lint ok", good.stdout)
        self.rewrite("index.html", META, "")
        bad = self.run_lint()
        self.assertEqual(bad.returncode, 1)
        self.assertIn("site lint FAILED: 1 problem(s)", bad.stdout)

    def test_unreadable_site_fails_closed(self):
        # Guards: a page that is not valid UTF-8 crashing the gate with a traceback or, worse, passing unread.
        (self.site / "index.html").write_bytes(b"\xff\xfe broken")
        result = self.run_lint()
        self.assertEqual(result.returncode, 1)
        self.assertIn("site lint could not read the site", result.stdout)

    def test_each_run_reports_one_event_with_the_minimum_fields(self):
        # Guards: the Witness call going dead (wrong name, missing field), so the gate runs unseen.
        root = self.witness(RECORDING_EMIT)
        self.assertEqual(self.run_lint(root).returncode, 0)
        self.rewrite("robots.txt", "Disallow: /", "Disallow:")
        self.assertEqual(self.run_lint(root).returncode, 1)
        ok, blocked = self.calls(root)
        for call in (ok, blocked):
            self.assertEqual(call["product"], "digital-declutter-site")
            self.assertRegex(call["event"], r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$")  # the name Witness accepts
            self.assertEqual(call["event"], "site.lint")
            self.assertEqual(call["target"], "digital-declutter-site")
            self.assertIsInstance(call["duration_ms"], float)
            self.assertRegex(call["run_id"], r"^[0-9a-f]{32}$")
            # Pointers only: beyond the named fields, every value is a count.
            extras = {k: v for k, v in call.items()
                      if k not in ("product", "event", "outcome", "duration_ms", "target", "run_id")}
            self.assertEqual(sorted(extras), ["files", "pages", "problems"])
            self.assertTrue(all(isinstance(v, int) for v in extras.values()))
        self.assertEqual((ok["outcome"], ok["problems"]), ("ok", 0))
        self.assertEqual((blocked["outcome"], blocked["problems"]), ("blocked", 1))
        self.assertNotEqual(ok["run_id"], blocked["run_id"])

    def test_a_missing_or_broken_witness_changes_nothing(self):
        # Guards: reporting that is not fail-open, where a Witness fault flips the gate's verdict or its output.
        broken = {
            "no Witness on the machine": None,
            "emit.py that fails to load": "raise RuntimeError('loader broke')\n",
            "emit() that raises": "def emit(*a, **k):\n    raise OSError('inbox not writable')\n",
            "emit.py with no emit()": "x = 1\n",
        }
        for site_is_good in (True, False):
            if not site_is_good:
                self.rewrite("index.html", META, "")
            baseline = self.run_lint(self.witness(RECORDING_EMIT))
            self.assertEqual(baseline.returncode, 0 if site_is_good else 1)
            for label, source in broken.items():
                with self.subTest(label=label, site_is_good=site_is_good):
                    result = self.run_lint(self.witness(source) if source else None)
                    self.assertEqual(result.returncode, baseline.returncode)
                    self.assertEqual(result.stdout, baseline.stdout)
                    self.assertNotIn("Traceback", result.stderr)


class Wiring(unittest.TestCase):
    def test_the_lint_is_a_pre_land_entry(self):
        # Guards: the gate existing but no longer wired, so `session land` stops running it and nobody notices.
        policy = json.loads((REPO / ".agents" / "repository-policy.json").read_text())
        runs = [entry["run"] for entry in policy.get("pre_land", [])]
        self.assertTrue(any(run[-1] == "tools/site_lint.py" for run in runs), runs)
        self.assertTrue(any("unittest" in run for run in runs), runs)

    def test_this_file_and_the_lint_carry_no_banned_glyph(self):
        # Guards: the checker itself reintroducing what it bans.
        banned = "[" + EN_DASH + EM_DASH + ELLIPSIS + chr(0x2190) + "-" + chr(0x21FF) + "]"
        for path in (LINT, Path(__file__)):
            self.assertIsNone(re.search(banned, path.read_text(encoding="utf-8")), path)


if __name__ == "__main__":
    unittest.main()
