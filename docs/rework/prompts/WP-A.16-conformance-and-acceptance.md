# WP-A.16: Conformance suite, soak tests, phase-1 acceptance

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.16-conformance-and-acceptance` off `main` |
| Depends on | WP-A.7, A.9, A.10, A.11, A.12, A.15 (merged); the owner's house recording from A.15 if available |
| Runs in parallel with | B WPs; must not run with any other A WP (it edits `src/aioloxone/__init__.py`, deletes `legacy/` and touches coverage config) |
| Size | M (≈ 2 days) |
| Owner | **hardware, after merge:** the phase-1 exit run on the house (read-only, checklist below). Phase 1 ends when that run and the conformance suite are green (proposal §6) |

You work in a git worktree of `aioloxone`:

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.16 -b wp/A.16-conformance-and-acceptance main
cd ~/github/wt/aioloxone-A.16
```

Read first: `AGENTS.md`, `tests/AGENTS.md`, `.agents/skills/aioloxone-lib/SKILL.md`,
`.agents/skills/loxone-protocol/SKILL.md`, `.agents/skills/live-check/SKILL.md`,
`.agents/skills/release/SKILL.md`; `docs/contract.md` (A.2); research
`/Users/alexandergeeraerts/github/PyLoxone/docs/rework/00-rework-proposal.md`
§4 (conformance and soak), §6 (phase 1 exit);
`research/03c-rebuttal-and-verdict.md` §4 H1 step 3 (language-neutral
corpus shared with loxstudio); `research/07-platinum-gap-audit.md` §5.1
(per-module coverage); `docs/rework/prompts/README.md` §4.

## Goal

1. **Conformance suite** `aioloxone.testing.conformance`: a corpus-driven
   runner that any implementation of the A.2 contract can execute, with
   these groups: framing (all header identifiers, estimated header,
   out-of-service), binary tables (value, text, daytimer, weather), LL
   envelope dialects, keepalive and read watchdog, token lifecycle
   (getkey2 → getjwt, refresh at `min(0.9·remaining, 1 day)`, checktoken at
   start, 401/477 → password login, kill only on removal), reconnect and the
   close-code policy table (4003–4008, 901, 420, 503, 1011), secured
   commands (FIFO, 30 s expiry, Code 500), command read-back
   (`verify=True`). Every case is data in `tests/corpus/` plus a small
   scenario file; the Python run is `uv run pytest tests/conformance`.
2. **Soak tests** (marker `soak`, excluded from the default run, run in a
   scheduled CI job): 200 reconnect cycles against the FakeMiniserver with
   loop-time acceleration, 50 token refreshes, a 4008 storm, a half-open
   socket every 20 cycles; assert no task leak (`asyncio.all_tasks()`), no
   file-descriptor growth, steady memory (tracemalloc delta under a bound),
   no duplicate connection events, every state re-synced after reconnect
   (values unknown until confirmed).
3. **Coverage bar:** every module > 95 % (scripts/check_coverage.py from
   A.1), `protocol/` and `transport/` included; add tests where short.
4. **Clean-up:** delete `legacy/pyloxone_api/` (imported by A.1 for blame;
   history keeps it), its exclusions in ruff/mypy/coverage config, and
   review the public exports in `src/aioloxone/__init__.py` against
   `docs/contract.md` (`__all__` complete, nothing private exported).
5. **Phase-1 exit checklist** for the owner (`docs/acceptance/phase-1.md`)
   and a read-only script `scripts/acceptance.py` that the owner runs
   against the house.
6. **Conformance export for loxstudio** (Go): `docs/conformance.md`
   describing how another language consumes `tests/corpus/` and the scenario
   files; no changes in the loxstudio repository.

## Inputs

### Specification sources (clean room — WP-R §3)

R.1 rewrites this section: an **implementation run reads specifications, not
the reference project**. Read, in order:

- `docs/spec/<this package>.md` and `docs/spec/vectors/*.json` — behaviour,
  states, wire effects and language-neutral test vectors, written by the R.2
  spec team. If the spec for this package does not exist yet, report
  `BLOCKED: docs/spec/<this package>.md missing (R.2)` and stop: the fallback
  this prompt used to offer — reading the reference implementation — is exactly
  what WP-R removes.
- `docs/contract.md`, `schema/`, `src/aioloxone/contract.py` — the A.2 session
  contract.
- `docs/protocol/` and `docs/controls/` — in-repo protocol and control notes.
- `docs/rework/research/` — the in-repo research copies (R.2 strips their
  reference file:line citations so they can be allow-listed whole).
- Loxone documents in `~/Library/Caches/pyloxone/` (cite file and page, as the
  corpus does), `LIVE-CHECKS.md` results (a result is a fact), and
  `loxone/lxcommunicator` as a behaviour reference — read, cite `[X]`, never
  transcribe.

The map below names files in the reference project. It is for the **R.2 spec
team**, who may read everything and turn it into prose in `docs/spec/`. An
implementation run must not open, grep, `git show` or `git log -p` it, nor
anything else under the reference checkout, `legacy/` or an installed
`pyloxone*` package: the guard deny rules and `scripts/provenance/run_gate.sh`
make that a failed run, not a judgement call.

make that a failed run, not a judgement call.

Where a section below cites a reference file, line or test, that citation
is provenance for R.2 to restate as behaviour in `docs/spec/`: implement
the rule, never the citation.
#### Reference implementation map (spec team only)

- Scenario ideas, not code: `tests/test_reconnect.py`,
  `tests/test_connection_lifecycle.py`, `tests/test_connection_unit.py`,
  `tests/test_cov_connection_token.py`, `tests/test_setup_retry.py`,
  `tests/test_tls_configuration.py`, `tests/test_message_parsing.py`.
- `docs/incidents/2026-09-02-401-during-miniserver-reboot.md` (scenario:
  transient 401s during a reboot must not escalate before the bounded
  window).
- Fork `docs/review/LIVE-MINISERVER-CHECKS.md` "Confirmed against live
  hardware (2026-09-10)" for the read-only acceptance steps that were
  already run once.

### Research and specification

- R4 §2.4 bootstrap order, §2.5 auth, §2.7 framing, §2.8 codes, §5 M6, M9,
  M11.
- `~/github/loxstudio/fixtures/` and `~/github/loxstudio/core/` (read-only)
  to state in `docs/conformance.md` what the Go side would need.

### Code from earlier WPs

All of `aioloxone`: `protocol/` (A.3, A.4), `testing/` (A.5, A.13, A.14),
`transport/` (A.6, A.7), `structure/` (A.8), `controls/` (A.9–A.12),
`cli/` and `anonymise.py` (A.15), the corpus format (A.2).

## Deliverables

- `src/aioloxone/testing/conformance.py`: scenario loader and runner
  (`run_scenario(session_factory, scenario) -> ScenarioResult`), scenario
  schema `schema/scenario-v1.json`.
- `tests/conformance/` with one test module per group, driven by
  `tests/corpus/**` and `tests/scenarios/*.json`; at least one scenario per
  close-code row and per auth path.
- `tests/soak/test_soak.py` (`@pytest.mark.soak`), `pyproject` marker
  config, a scheduled workflow job `soak` in `.github/workflows/ci.yml`
  (weekly + manual) — the only workflow edit allowed.
- `scripts/acceptance.py` (read-only: connect, load structure, print counts
  per control type, listen for N minutes, report events per type, keepalive
  round trips, one token refresh if due (or force a short-lived token only
  if the library supports it without writes), reconnect behaviour when the
  owner toggles the network; writes a redacted JSON summary).
- `docs/acceptance/phase-1.md`: the owner's checklist and a results table.
- `docs/conformance.md`.
- Deleted: `legacy/`, its config exclusions.
- If the owner's anonymised house recording is merged (from A.15), add it to
  the conformance corpus with expected-event counts; if not, leave a
  `TODO(owner)` entry in `docs/acceptance/phase-1.md`, not in code.

## Semantics and evidence

| Rule | Tag | Source | Where pinned | Live check |
|---|---|---|---|---|
| Header identifiers 0–7, estimated-size bit | D | Communicating v17, R4 §2.7 | conformance/framing | – |
| Close codes 4003–4008; 477, 901, 420, 503 handling | D / X (477) / I (policy) | R4 §2.8, A.7 table | conformance/close_codes | `LC-A.16-1` (owner observes a reconnect after a Miniserver reboot, read-only) |
| Code 200 proves nothing; read-back decides | O | R4 §2.8 | conformance/readback | – |
| Refresh at `min(0.9·remaining, 1 day)`; never kill after a failed refresh | X (lxcommunicator) | R4 §6.1 | conformance/token | `LC-A.16-2` (refresh observed during the acceptance run) |
| Transient 401 during reboot: bounded escalation | O (incident 2026-09-02) | fork incident doc | conformance/auth | – |

Every scenario file names its evidence tag in its metadata; a test fails
if a scenario has none.

## Phase-1 exit checklist (owner, read-only, after merge)

1. `export LOXONE_PASSWORD=…`; `uv run python scripts/acceptance.py --host
   <miniserver> --username <user> --minutes 15`.
2. Pass: structure loaded, control counts match the Loxone app (LCV2 20,
   Meter 7, …), events arrive for at least lights and meters, keepalive
   round trips every 30 s, no error-level log, summary contains no secret
   (the script self-checks).
3. Reboot test (owner's choice, only with the household's consent):
   restart the Miniserver from Loxone Config; pass: `RECONNECTING` then
   `CONNECTED`, states re-synced, no `AUTH_REQUIRED`.
4. Record results with firmware and date in `LIVE-CHECKS.md` (`LC-A.16-1`,
   `LC-A.16-2`) and `docs/acceptance/phase-1.md`.

## Tests

- The conformance suite itself, green on the Python implementation.
- A meta-test that every close code in the A.7 policy table has a
  scenario and every scenario has an evidence tag.
- Soak tests pass locally once (`uv run pytest -m soak -q`); report the
  run time and the leak numbers.
- `scripts/acceptance.py` runs against the FakeMiniserver in a test
  (`tests/test_acceptance_script.py`), including its secret self-check.
- **Non-vacuity proof:** break the 4004 policy (treat it as fatal), make
  the refresh schedule `remaining` instead of `0.9·remaining`, leak one task
  per reconnect, drop the read-back wait; see the matching conformance or
  soak test fail; record in commit bodies; restore.

## Documentation

- `CHANGELOG.md` `## Unreleased` (prose).
- `LIVE-CHECKS.md`: `LC-A.16-1`, `LC-A.16-2`.
- `docs/conformance.md`, `docs/acceptance/phase-1.md`, README badge or
  section for the conformance suite.

## Out of scope

Releasing to PyPI (C.10), changes in loxstudio or loxone-mcp, new protocol
features, fixing bugs found by the suite beyond a one-line fix (open them in
the report with a failing scenario marked `xfail(strict=True)` and the
reason).

## Rules
- **Clean room (WP-R §3).** Implement from `docs/spec/`, `docs/contract.md` and
  `schema/`, `docs/protocol/` and `docs/controls/`, the in-repo
  `docs/rework/research/` copies, the Loxone PDFs with page numbers and
  `LIVE-CHECKS.md`. Do not open, grep, `git show` or `git log -p` the reference
  checkout (`~/github/PyLoxone`, `~/github/wt/*PyLoxone*`), `legacy/`, or an
  installed `pyloxone*` package: the reference map above is R.2 input. A missing
  spec is a `BLOCKED` report, not a licence to read code.
- **Improve, don't re-port (WP-R §5).** Read §5 before you design: §5.1 lists
  inherited defects you must not reproduce, §5.2 keeps API changes additive and
  gated, §5.3 single source of truth, §5.4 tests that prove more, §5.5 design
  and performance, §5.6 what "better" does not mean. Name in your report which
  §5 item each deliberate improvement answers.

- Do not push, tag, publish, open PRs or post on GitHub. Never contact the
  live Miniserver or Home Assistant; never call `mcp__loxone__*`; never run
  `scripts/acceptance.py` against real hardware (the owner does).
- Never commit the owner's recording yourself unless it is already on
  `main`; never copy from the private structure file.
- Ruff py313; `mypy --strict`; no new dependency.
- Conventional commits (`test(conformance): …`, `chore: remove legacy
  import`); no AI attribution trailers
  (`AGENTS.md` rule 11).
  No `Signed-off-by`.

## Verification

```
uv sync --locked --all-extras
uv run pytest -q
uv run pytest -q -m soak
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
uv run prek run --all-files
uv build && uvx twine check dist/*
```

## Report

README §4.8, plus: the coverage table per module, soak numbers (run time,
task count, fd count, memory delta), any `xfail` scenario with its reason,
and the ready-to-run owner checklist.
