"""Catch-net: no hardcoded account home path in code or config.

Guards: a script or config in this repo that names /Users/<account>/ and so resolves to nothing on a machine whose
account is named differently. Use Path.home() or the WORKSPACES_ROOT env in Python, "$HOME/..." in bash, and
"~/..." in prose, comments and doc strings.

Scope: every tracked file except prose and record formats (.md .jsonl .log .txt .html). The kit's
portability-check runs this file before every push; `python3 -m unittest discover -s tests` runs it too.
"""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERN = re.compile(r"/Users/[A-Za-z0-9_.-]+/")
SKIP_SUFFIXES = {".md", ".jsonl", ".log", ".txt", ".html"}


def _tracked_files():
    try:
        out = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z"],
            check=True, capture_output=True,
        ).stdout.decode()
        return [ROOT / p for p in out.split("\0") if p]
    except (OSError, subprocess.CalledProcessError):
        skip = {".git", ".venv", "node_modules", "__pycache__"}
        return [p for p in ROOT.rglob("*") if not skip & set(p.relative_to(ROOT).parts)]


def hardcoded_home_hits(paths):
    hits = []
    for path in sorted(paths):
        if path.suffix in SKIP_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(errors="replace")
        except OSError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if PATTERN.search(line):
                hits.append(f"{path.name}:{n}: {line.strip()[:120]}")
    return hits


class NoHardcodedHome(unittest.TestCase):
    def test_no_hardcoded_home_path(self):
        files = _tracked_files()
        self.assertTrue(any(p.suffix == ".py" for p in files), "found no code to scan: the check would prove nothing")
        hits = hardcoded_home_hits(files)
        self.assertEqual(hits, [], "hardcoded account home path(s):\n" + "\n".join(hits))

    def test_the_scan_catches_a_planted_path(self):
        # Guards: this net going slack (a pattern or suffix edit) and passing a file it should refuse.
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            planted = Path(tmp) / "job.sh"
            planted.write_text("#!/bin/bash\ncd " + "/Users/" + "someone/Workspaces\n")
            self.assertEqual(len(hardcoded_home_hits([planted])), 1)


if __name__ == "__main__":
    unittest.main()
