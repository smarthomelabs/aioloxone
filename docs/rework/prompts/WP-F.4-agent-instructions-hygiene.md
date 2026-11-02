# WP-F.4: Agent instructions that are safe to read in the clean room

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/F.4-agent-instructions-hygiene` off `main` |
| Depends on | nothing |
| Runs in parallel with | WP-F.1, WP-F.2, WP-F.3 (owns `.agents/skills/**`, `scripts/sync-agent-files.py`, `.github/copilot-instructions.md` via the generator, tracked `__pycache__`) |
| Size | S–M (≈ 1 day) |
| Merge before R.3 | **recommended** (R.3 lanes are told to read these skills); not a hard gate if F.1–F.3 are merged and the owner accepts the risk in writing |
| Protected files | `AGENTS.md` (owner-only): deliver `docs/provenance/owner-patches/10-agents-md-map-and-clean-room.patch`; the generated `.github/copilot-instructions.md` is rewritten only by running the generator |

```
R=~/github/aioloxone
git -C $R worktree add $R/.wt/F.4 -b wp/F.4-agent-instructions-hygiene main
cd $R/.wt/F.4          # start your agent host here
```

Read first: `AGENTS.md`; WP-R §3, §5.5; every file under `.agents/skills/`; `docs/spec/`
(index of sections you will cite); `scripts/sync-agent-files.py`; `tests/meta/test_agent_files.py`.

## Goal

R.3 lanes and later A-runs are told to read the skills and AGENTS.md first. After this package
those files state behaviour with spec or live-check references only, carry no identifier or
value that can only be known from the reference implementation, and agree with rule 11.

## Findings

- **L-13.** `uv run python scripts/provenance/citations.py .agents/skills` → 29 hits in 13 files.
  Among them: `loxone-protocol/reference/framing-and-codes.md:93` names a helper **identifier
  from the reference code** as the model for timestamp conversion;
  `aioloxone-lib/reference/api-contract.md:70` requires `max_msg_size` "≥ [reference] limit"
  (only satisfiable by knowing the reference's value); `loxone-protocol/reference/controls.md:22,82`
  sections framed as decisions of the old implementation; further mentions in
  `transport-and-auth.md` (7), `framing-and-codes.md` (5), `controls.md` (4),
  `live-check/SKILL.md`, `live-check/reference/worked-examples.md`, `loxone-protocol/SKILL.md`,
  `verification-debt.md`, `untrusted-input/SKILL.md`, `review/*` (the integration package path —
  legitimate, see below). Skills are not on the WP-R §3 allow-list, yet RUN-R.3 `:63-64` and
  RUN-A.6 `:30` make them required reading.
- **L-19.** `scripts/sync-agent-files.py:54` → `.github/copilot-instructions.md:13`: "Flag …
  missing `Assisted-by:`/`Co-Authored-By:` disclosure" — the opposite of rule 11
  (`copilot-instructions.md:32`).
- **L-18.** Tracked `scripts/__pycache__/sync-agent-files.cpython-314.pyc` and
  `tests/meta/__pycache__/test_agent_files.cpython-314-pytest-9.0.3.pyc`; after
  `uv run pytest tests/provenance tests/meta`, `git status --short` shows
  ` M scripts/__pycache__/sync-agent-files.cpython-314.pyc` (every lane worktree gets dirty).
- **L-20.** `AGENTS.md:40-47` map lists `statistics.py`, `redaction.py`, `tests/conformance/`,
  `tests/transport/` (absent) and omits `docs/spec/`, `scripts/provenance/`, `tests/testing/`,
  `tests/corpus/`, `tests/provenance/`; `:77` says `uv run pytest` enforces per-module coverage
  (only `scripts/check_coverage.py` does, at 95 %; WP-R `:230` says 100 % for R.3); nothing in
  AGENTS.md points to WP-R §3, `docs/spec/` or the provenance gate.

## Deliverables

1. **Skills restated** (`.agents/skills/**`): every L-13 line rewritten as behaviour with its
   evidence tag and a `docs/spec/<file>.md §x` or `LC-…` reference; the helper-identifier
   sentence becomes "one named helper per time base" with the spec section; the `max_msg_size`
   rule cites the transport spec's limit (if `docs/spec/transport.md` has none, write
   "library constant, see `docs/spec/transport.md` §…" and list the gap in the report — do not
   invent a number); section titles drop "old implementation" framing ("Known command-shape
   decisions" → "Command shapes with open questions"). Mentions of the integration's own package
   path `custom_components/loxone_miniserver/` in the review skill are legitimate: mark those
   lines with the lint's agreed marker **only if** WP-F.1 keeps it valid outside its own
   directories; otherwise rephrase to "the integration package".
   Result: `citations.py .agents/skills` → 0 hits (or only the documented integration-path
   exceptions).
2. **Copilot preamble:** "Flag any `Co-Authored-By:` or `Assisted-by:` trailer and any
   `Signed-off-by:` added by an agent." Regenerate with
   `uv run python scripts/sync-agent-files.py`; `--check` clean.
3. **Bytecode:** `git rm --cached` both `.pyc` files; a meta test asserts
   `git ls-files '*.pyc' '*/__pycache__/*'` is empty.
4. **AGENTS.md owner patch** `10-agents-md-map-and-clean-room.patch`: true repository map;
   coverage line names `scripts/check_coverage.py` (and the R.3 100 % target from WP-R if the
   owner keeps it); a hard rule or Deeper-docs row: "Implementation runs follow the clean-room
   rules in WP-R §3: read `docs/spec/`, never the reference or derived code; the provenance gate
   (`scripts/provenance/run_gate.sh`) is part of done." Keep AGENTS.md within the meta test's
   size limit. Include the regenerated `copilot-instructions.md` hunk in the same patch, and
   state "apply, then run `uv run python scripts/sync-agent-files.py --check`".

## Tests

- Meta test for tracked bytecode (non-vacuity: re-add one `.pyc` with `git add -f`, see it fail).
- Meta test that the Copilot preamble contains no instruction to *require* attribution trailers
  (non-vacuity: restore the old line, see it fail).
- Citation lint over `.agents/skills` in the report, before and after.

## Out of scope

Changing skill *rules* (only their sourcing and wording); `docs/spec/` (a missing spec fact is a
reported gap); guards and agent config (WP-F.2); queue/prompt docs (WP-F.3).

## Rules

- Do not open the reference implementation or `legacy/`; restate from `docs/spec/`,
  `LIVE-CHECKS.md` and the skill text itself. If a skill fact has no spec source, keep it as
  `[I]` with a named helper and list it, rather than looking it up.
- No live Miniserver or Home Assistant; no `mcp__loxone__*` tool.
- Never push, tag or publish. No AI attribution trailers, no `Signed-off-by` added by you.
- `AGENTS.md` only as an owner patch (`-U1`, `git apply --check` clean on `main`).

## Verification

```
uv run python scripts/provenance/citations.py .agents/skills
uv run python scripts/sync-agent-files.py --check
uv run pytest tests/meta -q --no-cov -p no:cacheprovider
uv run prek run --all-files && uv run pytest
git apply --check docs/provenance/owner-patches/10-agents-md-map-and-clean-room.patch
git ls-files '*.pyc'      # empty
```

## Report

`docs/rework/reports/WP-F.4.md`: the 29 hits with their disposition (rewritten / kept as
integration path, with reason); spec gaps found; non-vacuity lines; the owner-patch apply
instruction.
