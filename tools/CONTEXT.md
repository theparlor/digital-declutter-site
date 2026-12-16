---
title: digital-declutter-site tools, context
type: index
maturity: draft
created: 2026-12-16
purpose: One line per tool
product: digital-declutter-site
exposure: E1
loss: L3
label: public
---
# digital-declutter-site tools, context

Parent: `CONTEXT.md` at the repo root.

| Path | What it holds |
|---|---|
| `site_lint.py` | The land gate. Fails when a page loses its `noindex, nofollow` robots meta tag, when `robots.txt` stops disallowing `/`, or when a banned glyph (em dash, en dash, arrow, ellipsis character, typed or as a character reference) appears in a root `*.html` or `*.md` file. Standard library only, no network. Reports one `site.lint` event per run to Witness, fail-open. Tests: `tests/test_site_lint.py` |
