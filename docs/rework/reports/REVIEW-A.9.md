# REVIEW-A.9 — wp/A.9-controls-lighting-inputs

- Branch tip reviewed: `e948960` (six commits `a9aa4d6`..`e948960`, base `b919145`).
- Review worktree: `.wt/review-A.9` (detached at the tip; the branch itself is
  checked out in `.wt/A.9` and was not touched).
- Decision: **approve — MERGED** as `9aa7eb6` (`git merge --no-ff
  wp/A.9-controls-lighting-inputs` in `.wt/main`, main was at `da59e10` with
  an empty status).
- Reviewed against the package `docs/rework/prompts/WP-A.9-controls-lighting-inputs.md`,
  skill `review` + `reference/checklist.md`, and `AGENTS.md` — not against the report.

## Findings

Ranked per skill `review` output format. None blocks the merge; the merge
carries them forward as open follow-ups for the runner or a later docs pass.

1. [SUGGESTION] docs/controls/lighting.md:21 — the table says `master_control`
   has a "`.AI0` fallback"; `lighting.py:834-837` matches only
   `"masterValue" in sub.uuid` (Dimmer/EIBDimmer) — no `AI0` spelling exists
   anywhere in `src/` or the tests. Fix: drop "(`.AI0` fallback)" from the
   row, or implement the fallback and test it.
2. [SUGGESTION] docs/controls/lighting.md:31 — says `lcv2_mood_is_off`
   recognises "id 0 **or name \"off\"/\"uit\"**"; the helper
   (`lighting.py:210-215`) is id-based only (`OFF_MOOD_IDS = {0, 778}`),
   which matches the package's semantics table — the doc overstates the
   code. Fix: remove the name claim (or add name matching behind LC-A.9-1).
3. [SUGGESTION] docs/controls/lighting.md:33 — says `lcv2_circuit_level`
   maps a `Switch` circuit to "0/100"; the code returns 0/1
   (`lighting.py:483-484`) and `test_lighting.py:278` pins 1.0. Fix: write
   0/1 in the doc.
4. [SUGGESTION] src/aioloxone/controls/inputs.py:326 —
   `_ALL_OFF_DEFAULT_LABEL` is defined but never referenced: the [D]-beats-
   fork decision (all-off option only for a non-empty `allOff`) removed its
   last use. Fix: delete it, the decision is already documented in
   `radio_options` and §4 of the report.
5. [SUGGESTION] src/aioloxone/controls/lighting.py:518,550 — the
   request/known/current brightness chain uses `or`, so an explicit
   `request_brightness_pct=0.0` silently falls through to the last known
   level or 100. This is a faithful port (the fork's
   `kwargs.get(...) or 255` swallows 0 identically, verified in fork
   `colorpickers.py:79`) and turn-on-at-0 % is degenerate, so it is not a
   defect against "port behaviour" — but B.7 should know 0 % never survives
   a plan. Consider `x if x is not None else …` in the LC-A.9-2 round.
6. [NIT] docs/rework/reports/WP-A.9.md §6 — claims `controls/lighting.py`
   and `controls/inputs.py` at 100 % coverage; measured 97.70 % for
   lighting.py (8 missed: degenerate `_map_range` 334, malformed-tuple arms
   411/417/421→423, `_decode_json_state` 937-938, LightsceneRGB dict
   `sceneList` details 1095-1097) and inputs.py at 100 %. Gate (>95 %)
   passes either way. Also "260 of them new" — the four new files collect
   266 tests.
7. [NIT] tests/controls/test_inputs.py:163 — comment cites `LC-A-9-5`
   (hyphens); the entry id is `LC-A.9-5`.

Overall assessment: approve.

## Checklist verdicts (items that decided)

- Secrets: fixture `tests/fixtures/controls/A.9.json` fully synthetic
  (`TEST-SERIAL-A9`, "WP A9 Test Miniserver", `a9…` uuids, "Synthetic Room
  A9"); no real names/serials/IPs in the diff; gitleaks Passed.
- Trailers: `git log main..HEAD --format=%B | grep -iE
  'co-authored-by|assisted-by|signed-off-by'` — empty.
- Fiction removal confirmed: no `changeTo/99`, no `"unknown"` string circuit
  (Switch `active` decodes to `None` until first value, PS-02).
- Evidence: every [I] rule sits behind a named helper whose docstring names
  its `LC-A.9-<n>` entry, and the dependent tests carry
  `unverified (LC-A.9-n)` docstrings (spot-checked `digital_value_is_on` —
  O/I per the package table, no LC required; `infer_digital_kind` →
  LC-A.9-6; `text_input_command` → LC-A.9-5, `%` escaped first, tests pin
  `a/b%c → a%2Fb%25c` and `SET(Ap;Fav;4)` raw). All seven entries
  LC-A.9-1 … LC-A.9-7 exist in `LIVE-CHECKS.md` with doubt/read-only
  observe/test/pass/fail/result legs. The one [R] (`EIBDimmer` in
  `CIRCUIT_LEVEL_STATES`) sits inside `lcv2_circuit_level`, covered by
  LC-A.9-1.
- Package deliverables: every listed helper, class, `TYPES` tuple, doc
  table and fixture shape present; the fork fictions (`changeTo/99`,
  `"unknown"`) removed. Deviations (lazy registry patch,
  unregistered `LightControllerSwitch`, `text_input_command` living in
  `inputs.py` because A.4's `protocol/commands.py` is not on this base —
  confirmed by grepping all `aioloxone.*` imports in the diff: only
  `structure` and `controls`, **no A.3 protocol dependency**) are all
  declared in report §4 and match the code.
- Scope: the `structure/parse.py` + `tests/structure/test_registry.py`
  lazy-import patch is out-of-area but pre-declared and mirrored by A.10;
  it is minimal (lookup moved into `_control_type`), commented, and
  behaviour-preserving. Accepted.
- Async/IO/HA: `controls/` stays pure (no asyncio/aiohttp/files/HA import);
  no `pyproject.toml`/`uv.lock` change (no new dependency).
- Recorded fixtures: `tests/fixtures/recorded/**` untouched (protected-files
  hook Passed).

## Runner-flagged items — resolutions

1. **Recovery story: verified.** `git status` empty on the branch;
   `src/aioloxone/transport/websocket.py` appears in **no commit on any
   branch** (`git log --all -- <path>` empty — the `websocket` hits are old
   fork-era `websocket_protocol.py` commits on other refs);
   `git log --all -- src/aioloxone/transport/` shows only the A.1 skeleton
   commit and transport files are identical on main and the branch;
   `tests/protocol/*` exists on main (added by A.3's `f5c6e22`) and is
   simply *behind* the branch base — `git diff --diff-filter=D main...HEAD`
   is empty, the branch deletes nothing. The three-dot diff contains only
   A.9's 14 files. Nothing was lost.
2. **Seven LC entries + [I] behind helpers: verified** (see Evidence above;
   three helpers spot-checked as assigned).
3. **Fixture synthetic: verified** (see Secrets above; LCV2 circuit counts
   mirror the house, names do not).
4. **Post-merge full verification: performed on `main`** — see below.

## Re-runs (on the branch, tip `e948960`)

- `uv sync --locked --all-extras` → ok.
- `uv run pytest -q` → **557 passed** (matches report).
- `uv run ruff check .` / `ruff format --check .` → clean.
- `uv run mypy` → Success, 50 source files.
- `uv run python scripts/check_coverage.py` → all 28 modules above the
  gate.
- `uv run prek run --all-files` → every hook Passed (gitleaks, protected
  files, agent-file sync, fast pytest included). Known A.1 artifact hit:
  tracked `scripts/__pycache__/*.pyc` rewritten — restored with
  `git checkout --`, not committed, not counted.
- **Non-vacuity proof re-run** (the `changeTo/99` leg): reintroduced
  `return "changeTo/99"` in `lcv2_plain_turn_on_command`, ran
  `tests/controls/test_lighting.py::test_lcv2_plain_turn_on_command` and
  `tests/controls/test_lighting_classes.py::test_lcv2_command_turn_on_delegates`
  → **4 failed** (moods4/moods5/moods6 params + delegate), exactly the
  tests the report names; helper restored, tree clean.

## Merge

- Pre-merge: `.wt/main` status empty, main at `da59e10`;
  `git log main -- src/aioloxone/structure/parse.py` showed **no lazy fix on
  main** (A.10 not merged yet), so the pre-agreed rule reserved ours as the
  version to keep.
- **Conflicts: none.** Git auto-merged all 14 files including the
  append-only `CHANGELOG.md` and `LIVE-CHECKS.md`; both sides verified
  intact afterwards (A.2/A.3/A.8 LC entries and the new LC-A.9-1…7 all
  present; A.3 and A.9 CHANGELOG entries both under `## Unreleased`).
- Merge commit: **`9aa7eb6`** on `main`.

## Post-merge verification (on `main` at `9aa7eb6`, i.e. A.3 + A.9 combined)

- `uv sync --locked --all-extras` → ok.
- `uv run pytest -q` → **704 passed**.
- `uv run python scripts/check_coverage.py` → OK, all 34 modules above 95 %.
- `uv run ruff check .` + `ruff format --check .` → clean (63 files).
- `uv run mypy` → Success, no issues in 63 source files.
- `uv run prek run --all-files` → every hook Passed; pycache artifact again
  restored, not committed; tree clean.

## Decision

MERGED — `9aa7eb6`. Findings 1-7 are follow-ups (docs accuracy, one dead
constant, one report-precision nit); none is a correctness, evidence,
secret or process violation.
