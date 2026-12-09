# WP L.5q report — contract: name the binding a consumer patches

Branch `wp/L.5q-contract-build-session` from `main` (`cb1fc4a`), head `a9a794d`.
One file changed: `docs/contract.md` (+9 −5). Text only; no code, no CHANGELOG.

## What was wrong

`docs/contract.md` §Test doubles told consumers that "What a consumer replaces
is that call — `_build_session` in the integration's entry". A review
(`I.7-final-review.md` item 4) measured that patching the defining module does
nothing when the calling module imported the factory by name
(`from .entry import _build_session` binds the name in the importing module;
that is the binding the setup code calls).

## What changed

Lines 537–545 now read:

> What a consumer replaces is that call — `_build_session` in the integration's
> entry — and not the class, and the patch goes on the binding the calling
> module looks up: if the setup module does `from .entry import _build_session`,
> it calls its own binding, so the patch targets that module —
> `mock.patch("pkg.setup._build_session", ...)` — and patching the defining
> module instead changes nothing for that caller.

The rest of the paragraph is kept verbatim, including the statement that the
fake takes no credentials and "is a `MiniserverSession`, never a
`MiniserverClient`, so the field that holds it is annotated
`MiniserverSession`", and the pointer to `docs/spec/testing.md` §12. The
example module path is generic (`pkg.setup`). Grep over `docs/contract.md`
shows `_build_session` appears nowhere else, so there is no second site with
the same wrong guidance.

## CHANGELOG

No entry. The brief allows one only if the CHANGELOG already records doc
corrections that way; the last comparable run (WP-L.6, "contract wording match
the code", merge `df2bc7d`) touched docs without a CHANGELOG line, and the
recent review-round entries (L.5k, L.5m) are all behaviour fixes. Per the
brief: none.

## Gates (all run in this session, all passed)

| Gate | Result |
|---|---|
| `uv run --frozen pytest -q -p no:cacheprovider tests/meta tests/test_contract.py` | `141 passed in 20.37s` |
| `uv run --frozen ruff check` | `All checks passed!` |
| `uv run --frozen prek run --all-files` | all hooks Passed (end-of-file, trim, ruff check/format, gitleaks, mypy --strict, protected files, guard parity, agent files, provenance gate, fast pytest) |

`git status --short` after the commit: clean.

Skipped: none of the named gates.

## Rules

No reads of `~/github/PyLoxone`, `~/github/loxone-mac` or `legacy/`; no
network; no `git stash`/`--no-verify`/`SKIP=`; commit has no trailers; the
docs text contains no owner-local paths (the example path is `pkg.setup`).
