---
title: digital-declutter-site tests, context
type: index
maturity: draft
created: 2026-12-16
purpose: One line per test file
product: digital-declutter-site
exposure: E1
loss: L3
label: public
---
# digital-declutter-site tests, context

Parent: `CONTEXT.md` at the repo root. Run with `python3 -m unittest discover -s tests` (standard library only).
`session land` runs the same command as a pre-land entry. No test writes to the real Witness: each run of the lint's
command line gets empty temp folders for `WITNESS_ROOT` and `WORKSPACES_ROOT`.

| Path | What it holds |
|---|---|
| `test_site_lint.py` | The lint run on the real site and on copies with one thing broken: the robots meta tag removed, commented out, weakened or moved; `robots.txt` opened or deleted; each banned glyph typed or written as a character reference. Also the exit status, the one Witness event per run, and proof that a missing or broken Witness changes nothing |
| `test_no_hardcoded_home.py` | No tracked script or config names a `/Users/<account>/` path; the kit's portability check runs it before every push |
