# `legacy/` — porting reference, not shipped code

`legacy/pyloxone_api/` is the protocol core of the PyLoxone fork as it stood
at release 1.1.1, imported **with its git history** (92 commits; the working
tree here equals fork commit `d266d8e`). The import and its purpose:

- Apache-2.0 attribution for derived code runs through this history, not
  through copied file headers (research `docs/rework/research/06-naming-
  governance-migration.md` §4, `08-domain-switch-workplan.md` §5).
- The rework work packages A.3–A.16 reimplement this code layer by layer in
  `src/aioloxone/`, porting behaviour file by file while blame survives.

Rules for this folder:

- **Not packaged** (excluded from the hatch build), **not linted** (ruff),
  **not type-checked** (mypy), **not measured** (coverage), **not formatted
  or fixed** by the prek hooks.
- Nobody edits it during the rework; read it, `git log` it, `git blame` it.
- WP-A.16 deletes the folder once the port is finished and accepted.

Source: `/Users/alexandergeeraerts/github/PyLoxone`, path
`custom_components/loxone/pyloxone_api/` renamed to `legacy/pyloxone_api/`
with `git filter-repo`. The original fork stays untouched.
