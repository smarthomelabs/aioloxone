# REVIEW-A.8 — WP-A.8 structure model: MERGED

Branch `wp/A.8-structure-model` (`9faabf7`, `688cea5`, `4a1d4e4`, `853336a`,
base `main` at `0503fb6`) reviewed in the throwaway worktree
`.wt/review-A.8` (detached at `853336a`) against
`docs/rework/prompts/WP-A.8-structure-model.md`, `AGENTS.md` and the
`review` skill checklist. Merged `--no-ff` into `main` as **`695cb56`**.
Nothing on the branch was rewritten; the runner's four commits are
untouched.

## What was re-run (all in the review worktree on the branch tip)

| Check | Result |
|---|---|
| `uv sync --locked --all-extras` | pass, lock untouched |
| `uv run pytest` | **291 passed**, total coverage 99 %, exit 0 (matches the report: was 167 on `main`, +124) |
| `uv run ruff check .` / `ruff format --check .` | pass (46 files) |
| `uv run mypy` (strict) | pass, 46 source files |
| `uv run python scripts/check_coverage.py` | OK — all 28 modules above 95 % |
| `uv run prek run --all-files` | 15 hooks passed (gitleaks, mypy, protected files, agent-file sync, fast pytest) |
| `git log main..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'` | empty |
| Non-vacuity proof 4 (`diff` ignoring room): dropped the `room` line from `_identity` in `structure/diff.py` | `FAILED tests/structure/test_diff.py::test_changed_name_room_category_state_and_details` (1 failed, 6 passed) — reproduces the report exactly; restored before merge |
| Secret scan of `tests/fixtures/structure/*.json` (script: IPs, MACs, all `name`/`msName`/`projectName`/URL/`lastuser` values, `lastcode`/`lasttag`/`events` values) | no real-house data: serials are `TEST-SERIAL-000N`, the MAC `40:2B:0C:11:22:33` is a placeholder host part, room/control names are invented, NFC credential values are synthetic uuids |
| `diff <(git -C ~/github/PyLoxone show d266d8e:tests/fixtures/LoxAPP3.json) tests/fixtures/structure/fork-synthetic.json` | byte-identical — the copy claim holds |

Known A.1 artifact: `scripts/__pycache__/*.pyc` was rewritten by the first
run in the fresh worktree and by the merge; restored with
`git checkout -- scripts/__pycache__`, not committed, not counted as a
WP-A.8 defect.

## The five flagged items

1. **`controls/__init__.py` + 11 area stubs — in scope.** The package
   deliverables (prompt lines 133–141) explicitly name
   `src/aioloxone/controls/__init__.py` with `CONTROL_TYPES` built from the
   eleven area modules and say "create each of those modules as a stub
   with `TYPES ... = ()` and a module docstring naming the WP that fills
   it", plus the duplicate-name test (`test_registry.py`). Sanctioned by
   both the prompt and README §2.
2. **Additives and the contract.** `Structure.index`
   (`structure/model.py:320`) is the only member beyond the deliverable
   list (needed so `structure.index` is reachable from the parsed object;
   the default factory keeps the dataclass constructible); `to_jsonable()`
   is required by the A.2 placeholder docstring (`contract.py:102–103`).
   The flagged extended `firmware_version(raw, major_version=None)`
   signature **does not exist** on this branch or in `main` (branch over
   the whole repo finds no `major_version`); the delivered firmware names
   are the WP's port list verbatim. `src/aioloxone/contract.py` is
   unchanged (`git diff main...HEAD` empty for it) and the only
   `docs/contract.md` change is the one pointer line to `docs/structure.md`
   (line 25) — exactly the expected bookkeeping.
3. **Jsonable duality — verified, honestly recorded.** Reproduced with a
   script on the fork fixture: the lean `Structure.to_jsonable()` excludes
   raw content at every level (raw-only markers `"compound"`, `"msInfo"`
   absent) and drops `index`; `contract.to_jsonable` walks the dataclass
   branch first (`contract.py:566` before the hook at `:575`), so the
   snapshot payload keeps `raw` (markers present). Both behaviours are
   pinned by `tests/structure/test_contract_fit.py`. Report §5 ("drops
   `raw`/`index`") and §6 state the duality accurately and pass it to
   A.16/B.29; the contract was frozen for A.8, so keeping it is correct.
   Note below (finding 3) that "lean" ≠ "secret-filtered".
4. **`docs/structure.md` — a new file, not a move.** `git log --follow`
   shows one commit (`4a1d4e4`) and `-M` rename detection finds no rename
   in any of the four commits: the branch adds `docs/structure.md` net-new
   (the "move" in the dispatch note matches nothing in the history; the
   net effect is what the deliverables asked for). Nothing is orphaned:
   the only references (`docs/contract.md:25`,
   `src/aioloxone/structure/model.py:11`) point at the delivered file, and
   the AGENTS.md repository map still holds (`structure/` package
   delivered where the map says it lives; AGENTS.md itself untouched).
5. **Fixtures with non-v17 type names — clean.** Fork fixture is
   byte-identical to the fork's synthetic file; the fiction list in report
   §4 (`EIBDimmer`, `IRCV2Daytimer`, `IRoomControllerV2`, `UpDownDigital`,
   `msInfo.firmware/mac/isOAuth`, `compound`, `isHidden`, …) warns A.9–A.12
   off treating them as [D]. The UNKNOWN path is tested: unknown types
   stay plain `Control` (`test_parse.py:140`), are logged at most once per
   process (`test_parse.py:229`), and `""` types stay unvisualised.

## Findings (none blocking)

1. [NIT] `src/aioloxone/structure/model.py:170` — the `SunTimes` docstring
   says "pass the raw value to :meth:`raw_seconds`", but no `raw_seconds`
   exists anywhere (grep over `src/`, `tests/`, `docs/`). Concrete fix:
   reword to "pass the raw value to the conversion helper that LC-A.8-2
   names once the base is settled". Fix alongside the LC-A.8-2 result or
   the A.11 daytimer work; not worth a re-run on its own.
2. [NIT] `tests/structure/test_parse.py:235` —
   `assert len(mystery_lines) <= 1` pins the once-per-process dedup (it
   fails if the dedup guard is dropped) but passes with zero lines,
   because the session-scoped `edge_structure` fixture may have logged
   `MysteryBlock` earlier in the same pytest process. It does not pin
   that the DEBUG log happens at all. Concrete fix (A.9+ or test hygiene):
   parse a fresh unique unknown type twice in the test and assert exactly
   one record.
3. [SUGGESTION] `src/aioloxone/structure/model.py:323` +
   `src/aioloxone/contract.py:566` — the lean `to_jsonable()` is lean
   (raw/index dropped) but not secret-filtered: typed `ms_info.serial_nr`,
   `project_name`, `location`, `current_user.name` serialise in both
   paths (verified: `TEST-SERIAL-0001` appears in both payloads). The
   report's own words are accurate ("drops `raw`/`index`") and the open
   question is recorded for A.16 (§5, §6); A.15/A.16 should give the
   consumer one redaction hook rather than relying on callers knowing
   which `MsInfo` fields are personal. No A.8 change possible here
   (contract frozen; `redaction.py` is A.15 territory).
4. [INFO] the dispatch note's "extended `firmware_version(raw,
   major_version=None)` signature" matches nothing in the branch (see
   flagged item 2) — assumed to be a transcription artifact of the runner
   note; nothing to fix.

## Package compliance

Every deliverable of the prompt's file list exists and matches
(model/parse/locks/units/index/diff/firmware, registry skeleton, tests,
fixtures, `docs/structure.md`, CHANGELOG `## Unreleased`, LIVE-CHECKS
F#21/F#28 ported + LC-A.8-1/LC-A.8-2). Out of scope: no files outside
`structure/`, `controls/`, `tests/structure/`,
`tests/fixtures/structure/` and the named docs; `tests/fixtures/recorded/`
untouched; `pyproject.toml`/`uv.lock` unchanged; no new dependency; no
`homeassistant` import; `structure/` is sans-I/O (logging only, which the
package itself mandates for unknown types). All nine semantics-table rows
carry their tags, and every [I] row names a helper plus an open entry
(F#21, F#28, LC-A.8-1, LC-A.8-2). Commit bodies cite fork lines and
R4 §2.9, record the fixture check and the four non-vacuity proofs; no AI
attribution trailers, no `Signed-off-by`. The two-dot-diff "deletions" in
`docs/rework/reports/NIGHT-aioloxone-2026-11-01.md` are an artifact of
`main` advancing (`de0b533`) after the branch point — the branch never
touched that file (`main...HEAD` diff is empty for it).

## Decision

**MERGED.** `--no-ff` merge commit on `main`: **`695cb56`** (parents
`de0b533` + `853336a`). Findings 1–4 ride along as follow-up notes for
A.9–A.12/A.15/A.16; none required a branch change. Post-merge full
`uv run pytest` on `main`: 291 passed (run before committing this file).
