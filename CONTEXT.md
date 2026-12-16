---
title: digital-declutter-site, context
type: index
maturity: draft
created: 2026-12-16
purpose: What kind of thing this repo is, and one line per file and folder
product: digital-declutter-site
exposure: E1
loss: L3
label: public
product_class: document-shaped
baseline_compliance:
  tdd: partial                      # a lint of the page and its tests stand in for a suite; there is no product code to test
  observability: partial            # the one program here, the lint, reports each run to Witness; the static page has no entry point
  distributed_tracing: waivered     # nothing here calls another product at run time
  operational_dashboards: waivered  # a static page has no running state to show
  rationale: One static page and the lint that guards it; the page itself runs nothing, so only the lint is tested and observed.
---
# digital-declutter-site, context

This repo is one static page: `index.html` is the whole product surface. It is a pressure-test draft and must stay
out of search engines, which two things hold: the `noindex, nofollow` robots meta tag in the page and the
`Disallow: /` in `robots.txt`. `tools/site_lint.py` refuses a land that breaks either.

The source of truth for what the page says is the product itself, `Core/products/digital-declutter/` in the
Workspaces tree (its rules, skills and reference library). Change the product there first; this page describes it
and never leads it.

| Path | What it holds |
|---|---|
| `index.html` | The page: styles, copy and both inline SVG diagrams in one file, no build step |
| `robots.txt` | Tells every crawler to stay out (`Disallow: /`) |
| `.nojekyll` | Empty marker so GitHub Pages serves the files as they are |
| `README.md` | What the site is, its status, and how to check it |
| `CONTEXT.md` | This index, and the repo's class and compliance profile in the frontmatter |
| `AGENTS.md` | Instructions for agents; the session-kit block is written by the kit installer |
| `.gitignore` | Session worktrees, session-end event shards and Python bytecode |
| `tools/` | `site_lint.py`, the land gate (see `tools/CONTEXT.md`) |
| `tests/` | Tests of the lint and the no-hardcoded-home check (see `tests/CONTEXT.md`) |
| `.agents/` | The session kit: `bin/session`, hooks, `SESSIONS.md`, `repository-policy.json` (where the lint is wired as a pre-land entry), task records and handoffs. Installed and upgraded by the kit, never edited by hand except the policy file |
| `.intent/retirements/` | The retirement ledger: every branch or worktree deliberately discarded, with the tag that still holds it |

Before a land: `python3 tools/site_lint.py` and `python3 -m unittest discover -s tests`. `session land` runs both.
