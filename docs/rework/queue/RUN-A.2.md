# Run WP-A.2: Session contract and conformance-corpus format

Repo `aioloxone` · wave 1 · depends on A.1 · size M · owner marks: review of the contract

Paste everything below the line into a fresh coding agent.

---

You are implementing one work package of a planned rewrite: the Home Assistant
integration **Loxone Miniserver** (`~/github/ha-loxone-miniserver`) and its
protocol library **aioloxone** (`~/github/aioloxone`). The library repository has a
remote (`origin`) and is published on PyPI; the integration repository may not.
Nothing is pushed, tagged or published without the owner's explicit
instruction. Leave your branch ready and report it instead of pushing. You never contact the owner's live Miniserver or
Home Assistant, and never use any `mcp__loxone__*` tool.

**Your package:** WP-A.2, Session contract and conformance-corpus format.
**Repository:** `~/github/aioloxone`.
**Prerequisites:** A.1 must already be merged on `main`. Before starting, confirm their deliverables exist on `main` (each package lists them under Deliverables). If any is missing, do not start: write `BLOCKED: <missing>` as your whole report.

**Work in your own worktree, never in the shared checkout** (other agents may be
working there on other branches):

```bash
cd ~/github/aioloxone
git worktree add ~/github/wt/aioloxone-A.2 -b wp/A.2-session-contract main
cd ~/github/wt/aioloxone-A.2
```

**Read first, in this order:**
1. `AGENTS.md` in the worktree root. Its hard rules override this prompt.
   Rule 11: commit messages carry no AI attribution trailers of any kind
   (no `Co-Authored-By`, no `Assisted-by`) and no `Signed-off-by` added by you.
2. The skills under `.agents/skills/`: aioloxone-lib, loxone-protocol, live-check, release, review, untrusted-input. Read at least
   the ones your package names.
3. `docs/rework/prompts/README.md`: conventions (§4), verification (§4.6),
   report format (§4.8), decisions (§5).
4. Your package: `docs/rework/prompts/WP-A.2-session-contract.md`.
5. Owner-dependent items for this package: the owner reviews the output before dependents start; say so at the end of your report.

**How to work:**
- Do exactly what the package says; its out-of-scope list is binding. Defects or
  questions outside your scope go in your report, not in your diff.
- Evidence tags on every protocol statement: [D] documented, [O] observed,
  [R] reverse-engineered, [X] other implementation, [I] inferred. Inferred
  behaviour goes behind a named helper plus a `LIVE-CHECKS.md` entry with the
  id scheme the README gives (`LC-A.2-<n>`).
- Tests: in the integration, the real `hass` fixture and real
  `hass.services.async_call(..., blocking=True)`; in the library, the fake
  Miniserver and recorded frames. Prove every new test non-vacuous by
  reintroducing the defect once and recording the failing run.
- Secrets (tokens, hashes, visualisation passwords, NFC codes, real serials,
  addresses, house names) never appear in code, fixtures, logs or your report.
  The owner's real structure file is never copied into a repository.
- Small conventional commits; `CHANGELOG.md` under `## Unreleased` in the
  file's prose voice.

**Before reporting, run the full verification; everything must be green, or
you report the blocker instead of skipping it:**

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run python scripts/check_coverage.py
uv run prek run --all-files
```

**Report** (write it to `docs/rework/reports/WP-A.2.md` in your worktree, commit
it, and also print it): what changed and why, the commits, the non-vacuity
evidence per test, live-check entries added, assumed decisions and placeholders,
out-of-scope findings, the exact commands run with results, and notes for the
packages that depend on this one. Do not merge to `main`; leave the branch
`wp/A.2-session-contract` for review.
