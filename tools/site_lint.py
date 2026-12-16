#!/usr/bin/env python3
"""site_lint - the land gate for this static site.

    python3 tools/site_lint.py [--root DIR]      exit 0 when the site holds its guarantees, 1 when it does not

It guards three failures, each of which has no other catch in this repo:

1. A page loses its `noindex, nofollow` robots meta tag. The README says the site is not public; a wording or
   diagram edit that drops the tag gets a pressure-test page indexed.
2. `robots.txt` stops disallowing `/` for every crawler (the second half of the same guarantee).
3. A banned glyph (em dash, en dash, arrow, ellipsis character) comes back into text the house wrote, typed
   directly or as an HTML character reference. They were removed from the page once by hand.

What it reads: every `*.html` and `*.md` file at the repo root, and `robots.txt`. In `AGENTS.md` the block between
the session-kit markers is managed by the kit installer, not by this repo, so it is left out of the glyph scan.

Standard library only, no network, under a second. Wired as a `pre_land` entry in `.agents/repository-policy.json`,
so `session land` refuses a change that breaks one of the three.

Witness: one `site.lint` event per run (counts and durations only), fail-open. When Witness is not on the machine,
or its emitter is broken, the lint's output and exit status are exactly what they would have been.
"""
from __future__ import annotations

import argparse
import html
import importlib.util
import os
import re
import sys
import time
import uuid
from html.parser import HTMLParser
from pathlib import Path

PRODUCT = "digital-declutter-site"
EVENT = "site.lint"

# The four banned glyph kinds, by code point so this file never carries one.
BANNED = {0x2014: "em dash", 0x2013: "en dash", 0x2026: "ellipsis character"}
ARROWS = range(0x2190, 0x2200)  # the Unicode Arrows block

KIT_BLOCK = re.compile(r"<!-- session-kit:begin.*?<!-- session-kit:end -->", re.S)


class _RobotsMeta(HTMLParser):
    """Collects every <meta name="robots"> tag and whether it sits inside <head>. A tag inside an HTML comment is
    never seen, which is the point: a commented-out tag protects nothing."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_head = False
        self.found: list[tuple[bool, str]] = []

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            self.in_head = True
        elif tag == "meta":
            a = {k.lower(): (v or "") for k, v in attrs}
            if a.get("name", "").strip().lower() == "robots":
                self.found.append((self.in_head, a.get("content", "")))

    handle_startendtag = handle_starttag

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False


def _blocks_indexing(content: str) -> bool:
    tokens = {t.strip().lower() for t in content.split(",")}
    return "none" in tokens or {"noindex", "nofollow"} <= tokens


def robots_meta_problems(name: str, text: str) -> list[str]:
    """A page must carry a robots meta tag in <head> that says noindex and nofollow, and no robots meta tag
    anywhere on the page may say less (a second, weaker tag would be the one some crawlers obey)."""
    parser = _RobotsMeta()
    parser.feed(text)
    parser.close()
    if not any(in_head for in_head, _ in parser.found):
        return [f"{name}: no <meta name=\"robots\"> tag in <head>; the page is not marked noindex, nofollow"]
    return [f"{name}: robots meta tag says {content!r}; it must say noindex, nofollow"
            for _, content in parser.found if not _blocks_indexing(content)]


def robots_txt_problems(text: str) -> list[str]:
    """robots.txt must have a `User-agent: *` group whose rules include `Disallow: /` and no Allow rule."""
    groups: list[tuple[list[str], list[tuple[str, str]]]] = []
    agents: list[str] = []
    rules: list[tuple[str, str]] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if rules:  # a User-agent line after rules starts a new group
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(value)
        elif key in ("disallow", "allow"):
            rules.append((key, value))
    if agents:
        groups.append((agents, rules))
    star = [r for a, r in groups if "*" in a]
    if not star:
        return ["robots.txt: no `User-agent: *` group; crawlers are not told to stay out"]
    problems = []
    merged = [rule for r in star for rule in r]
    if ("disallow", "/") not in merged:
        problems.append("robots.txt: the `User-agent: *` group has no `Disallow: /`")
    for key, value in merged:
        if key == "allow" and value:
            problems.append(f"robots.txt: the `User-agent: *` group allows {value!r}; nothing may be allowed")
    return problems


def glyph_problems(name: str, text: str) -> list[str]:
    """Names each line that carries a banned glyph, typed directly or as a character reference (named, decimal or
    hex): a browser and a markdown renderer both turn the reference back into the glyph."""
    problems = []
    for n, line in enumerate(text.splitlines(), 1):
        seen = []
        for ch in html.unescape(line):
            cp = ord(ch)
            kind = BANNED.get(cp) or ("arrow glyph" if cp in ARROWS else None)
            if kind and (cp, kind) not in seen:
                seen.append((cp, kind))
        for cp, kind in seen:
            problems.append(f"{name}:{n}: {kind} (U+{cp:04X})")
    return problems


def _house_text(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if path.name == "AGENTS.md":
        # Keep the line count, so a finding below the block still names the right line.
        text = KIT_BLOCK.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    return text


def lint(root: Path) -> tuple[list[str], dict]:
    """Returns the problems found under root and the counts of what was checked."""
    problems: list[str] = []
    pages = sorted(root.glob("*.html"))
    prose = sorted(root.glob("*.md"))
    if not (root / "index.html").is_file():
        problems.append("index.html: missing; the site has no page")
    for page in pages:
        problems += robots_meta_problems(page.name, page.read_text(encoding="utf-8"))
    robots = root / "robots.txt"
    if robots.is_file():
        problems += robots_txt_problems(robots.read_text(encoding="utf-8"))
    else:
        problems.append("robots.txt: missing; crawlers are not told to stay out")
    for path in pages + prose:
        problems += glyph_problems(path.name, _house_text(path))
    return problems, {"pages": len(pages), "files": len(pages) + len(prose), "problems": len(problems)}


def _witness_emit(outcome: str, duration_ms: float, **counts) -> bool:
    """Reports the run to Witness (WS-DDR-150). Fail-open: any failure here returns False and changes nothing."""
    try:
        base = os.environ.get("WITNESS_ROOT")
        if base:
            witness = Path(base)
        else:
            workspaces = os.environ.get("WORKSPACES_ROOT")
            witness = (Path(workspaces) if workspaces else Path.home() / "Workspaces") / "Core/products/witness"
        source = witness / "src" / "emit.py"
        if not source.is_file():
            return False
        spec = importlib.util.spec_from_file_location("site_lint_witness_emit", source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return bool(module.emit(PRODUCT, EVENT, outcome=outcome, duration_ms=duration_ms, target=PRODUCT,
                                run_id=uuid.uuid4().hex, **counts))
    except Exception:  # noqa: BLE001 - reporting must never change the gate's verdict
        return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Lint this static site: noindex, robots.txt, banned glyphs.")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent),
                    help="the site folder to check (default: this repo)")
    args = ap.parse_args(argv)
    start = time.monotonic()
    try:
        problems, counts = lint(Path(args.root))
    except (OSError, UnicodeDecodeError) as exc:
        print(f"site lint could not read the site: {type(exc).__name__}: {exc}")
        _witness_emit("error", (time.monotonic() - start) * 1000)
        return 1
    if problems:
        print(f"site lint FAILED: {len(problems)} problem(s)")
        for line in problems:
            print(f"  {line}")
    else:
        print(f"site lint ok: {counts['pages']} page(s) marked noindex and nofollow, robots.txt disallows /, "
              f"{counts['files']} file(s) free of banned glyphs")
    _witness_emit("blocked" if problems else "ok", (time.monotonic() - start) * 1000, **counts)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
