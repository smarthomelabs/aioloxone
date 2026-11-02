# Run WP-A.15: CLI, recorder with anonymiser, LoxLIVE discovery

Repo `aioloxone` · wave 6 · depends on A.7, A.8 · size M · owner marks: HW (owner records the house corpus)

Paste everything below the line into a fresh coding agent.

---

You are implementing one work package of a planned rewrite: the Home Assistant
integration **Loxone Miniserver** (`~/github/ha-loxone-miniserver`) and its
protocol library **aioloxone** (`~/github/aioloxone`). The library repository has a
remote (`origin`) and is published on PyPI; the integration repository may not.
Nothing is pushed, tagged or published without the owner's explicit
instruction. Leave your branch ready and report it instead of pushing. You never contact the owner's live Miniserver or
Home Assistant, and never use any `mcp__loxone__*` tool.

**Your package:** WP-A.15, CLI, recorder with anonymiser, LoxLIVE discovery.
**Repository:** `~/github/aioloxone`.
**Prerequisites:** A.7, A.8 must already be merged on `main`. Before starting, confirm their deliverables exist on `main` (each package lists them under Deliverables). If any is missing, do not start: write `BLOCKED: <missing>` as your whole report.

**Work in your own worktree, never in the shared checkout** (other agents may be
working there on other branches):

```bash
cd ~/github/aioloxone
git worktree add ~/github/wt/aioloxone-A.15 -b wp/A.15-cli-recorder-discovery main
cd ~/github/wt/aioloxone-A.15
```

**Read first, in this order:**
1. `AGENTS.md` in the worktree root. Its hard rules override this prompt.
   Rule 11: commit messages carry no AI attribution trailers of any kind
   (no `Co-Authored-By`, no `Assisted-by`) and no `Signed-off-by` added by you.
2. The skills under `.agents/skills/`: aioloxone-lib, loxone-protocol, live-check, release, review, untrusted-input. Read at least
   the ones your package names.
3. `docs/rework/prompts/README.md`: conventions (§4), verification (§4.6),
   report format (§4.8), decisions (§5).
4. Your package: `docs/rework/prompts/WP-A.15-cli-recorder-discovery.md`.
5. Owner-dependent items for this package: real hardware: prepare everything, then stop at the hardware step and report what the owner must run.

**How to work:**
- **Clean room (WP-R §3, in force since R.1):** implement from `docs/spec/`,
  `docs/contract.md` and `schema/`, `docs/protocol/` and `docs/controls/`, the
  in-repo `docs/rework/research/` copies, the Loxone PDFs and `LIVE-CHECKS.md`.
  Never open, grep, `git show` or `git log -p` the reference checkout
  (`~/github/PyLoxone`, `~/github/wt/*PyLoxone*`), `legacy/`, or an installed
  `pyloxone*` package. Your package prompt's specification sources list
  carries every rule you need. A missing spec is `BLOCKED`, not a reason to
  read code. The guard
  deny rules and `scripts/provenance/run_gate.sh` make it a failed run.

- Do exactly what the package says; its out-of-scope list is binding. Defects or
  questions outside your scope go in your report, not in your diff.
- Evidence tags on every protocol statement: [D] documented, [O] observed,
  [R] reverse-engineered, [X] other implementation, [I] inferred. Inferred
  behaviour goes behind a named helper plus a `LIVE-CHECKS.md` entry with the
  id scheme the README gives (`LC-A.15-<n>`).
- Tests: in the integration, the real `hass` fixture and real
  `hass.services.async_call(..., blocking=True)`; in the library, the fake
  Miniserver and recorded frames. Prove every new test non-vacuous by
  reintroducing the defect once and recording the failing run.
- Secrets (tokens, hashes, visualisation passwords, NFC codes, real serials,
  addresses, house names) never appear in code, fixtures, logs or your report.
  The owner's real structure file is never copied into a repository.
- **CG-3 (owner ruling 2026-11-01, binding for this package):** the
  `aioloxone record` recorder *always* produces a redacted payload —
  personal fields (`serial_nr`, `project_name`, `location`, user names)
  are stripped through the one redaction hook on every written file, no
  flag disables it, and you ship a test that fails when a personal
  field leaks (see the package prompt's CG-3 items; bypassing the hook
  must fail that test).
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
scripts/provenance/run_gate.sh
```

**Report** (write it to `docs/rework/reports/WP-A.15.md` in your worktree, commit
it, and also print it): what changed and why, the commits, the non-vacuity
evidence per test, live-check entries added, assumed decisions and placeholders,
out-of-scope findings, the exact commands run with results, and notes for the
packages that depend on this one. Do not merge to `main`; leave the branch
`wp/A.15-cli-recorder-discovery` for review.
