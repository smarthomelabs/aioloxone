# WP-F.3: An R.3 runbook agents can follow, and a queue that waits for it

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/F.3-r3-runbook-and-queue` off `main` |
| Depends on | nothing to start; **merges after WP-F.1** (it copies F.1's command block, fixed below) |
| Runs in parallel with | WP-F.1, WP-F.2, WP-F.4 (file-disjoint: this package owns `docs/rework/queue/*`, `docs/rework/prompts/README.md`, WP-R except §8, `pyproject.toml` dev group) |
| Size | M (≈ 1 day) |
| Merge before R.3 | **yes** |
| Protected files | `uv.lock` (owner-only): deliver `docs/provenance/owner-patches/09-uv-lock-r3-dev-deps.patch`; do not run `uv lock` into the committed file |

```
R=~/github/aioloxone
git -C $R worktree add $R/.wt/F.3 -b wp/F.3-r3-runbook-and-queue main
cd $R/.wt/F.3          # start your agent host here
```

Read first: `AGENTS.md`; WP-R (whole); `docs/rework/queue/RUN-R.3.md`, `QUEUE.md`,
`REVIEW-template.md`, `RUN-A.6.md`, `RUN-A.7.md`, `RUN-A.13.md`…`RUN-A.16.md`;
`docs/rework/prompts/README.md` §2, §4; `docs/provenance/AUDIT.md`; `docs/provenance/contract-gate.md`;
`docs/spec/structure.md`, `docs/spec/testing.md` (for the fixture lane's sources).

## Goal

The owner can start R.3 from `RUN-R.3.md` alone and every lane, reviewer and later A-run
follows instructions that are executable, consistent with WP-R, and leave no derived file
without an owner.

## Findings

- **L-4 (blocking).** Unowned Ported/Exposed files: `tests/controls/fixtures.py` (Exposed;
  imported by `test_energy`, `test_intercom`, `test_media`, `test_security`, `test_shading`,
  `test_structure_mapping`, `test_system`, `test_weather` — two parallel wave-2 lanes);
  `tests/controls/test_structure_mapping.py` (Exposed); the Ported structure fixture in
  `tests/fixtures/structure/` (AUDIT.md "Notes and limits" — its file name is itself a
  citation-lint path hit; used by `tests/structure/{conftest,test_diff,test_parse}.py` and
  four `tests/controls/` files). The `testing` lane "moves" `tests/testing/harness.py`
  (Exposed) instead of rebuilding it.
- **L-9 (blocking).** RUN-R.3 Step 3 requires `hypothesis`, `pytest-benchmark`, `mutmut`;
  none is in `pyproject.toml` or `uv.lock` (`grep -ciE '^name = "(hypothesis|pytest-benchmark|mutmut)"' uv.lock` → 0);
  `uv.lock` is owner-only; four parallel lanes would each change it.
- **L-2 (doc side).** RUN-R.3 never says where the agent host starts. The shared checkout
  (`~/github/aioloxone`) is on `wp/A.2-day-wip` with guards that lack the clean-room block;
  a host in `.wt/main` cannot edit the lane worktree. Only a host started **inside the lane
  worktree** with `CLEAN_ROOM=1` gets the right guards.
- **L-5 (doc side).** RUN-R.3 "Gate — all must hold" lists `run_gate.sh` (report-only, always
  exit 0); RUN-A.6/A.7/A.13–A.16 claim `run_gate.sh` "make[s] it a failed run".
- **L-10 (doc side).** No step checks the rebuilt interface or the integration against the lane;
  the integration resolves the library editable from the shared checkout (stale branch).
- **L-11.** `QUEUE.md:38` (A.6 depends on A.5) and `RUN-A.6.md:3,20` let A.6 start now; WP-R
  §7.3 opens A.6 only after R.3 lanes `protocol`, `auth`, `testing` are merged. QUEUE has no
  WP-R gate. Same for A.7, A.13–A.16. prompts README `:44` says "A.6 also depends on R.2".
- **L-12.** prompts README `:264-265` tells agents to cite the reference file and line in commit
  bodies; `:321` points [O] at the reference repository's docs; `:364-368` runs integration tests
  from a virtualenv inside the reference checkout and with the shared checkout's `src`; `:342-351`
  has no provenance step; `:192` says only A.7/A.16 edit `__init__.py` exports (RUN-R.3 gives
  them to lane `contract`). WP-R `:133-134` wants R.3 on a branch without `legacy/`; RUN-R.3
  branches off `main` (has `legacy/`). QUEUE `:4` and REVIEW-template `:17` use
  `~/github/wt/<repo>-<WP>`; RUN-R.3 uses `.wt/`. REVIEW-template `:37-38` fallback
  `git worktree add ~/github/wt/<REPO>-main main` fails while `main` is checked out at
  `.wt/main`; it has no provenance step and no R.3 checks.

## Deliverables

1. **`RUN-R.3.md`**
   - New **wave 0** lane `fixtures` (merges before wave 1): re-author the structure fixture from
     `docs/spec/structure.md` under a neutral name (e.g. `tests/fixtures/structure/synthetic-house.json`),
     rebuild `tests/controls/fixtures.py` and `tests/controls/test_structure_mapping.py`, repoint
     every user (the old fixture is deleted unread with `git rm`). If you judge the spec
     insufficient to author it, the lane row says so and the gap is a BLOCKED item, not a guess.
   - `testing` lane: "harness **rebuilt** in `aioloxone.testing` from `testing.md` (N2)".
   - **Host start** section above the lane prompt: the orchestrator creates the lane worktree,
     writes `.r3-forbidden` (the lane's Ported/Exposed paths from AUDIT.md, format of WP-F.2) and
     `.r3-targets`, then starts a fresh agent host **inside that worktree** with
     `CLEAN_ROOM=1` in the host environment. The lane's first action is a preflight that stops
     with `BLOCKED: guard` unless: `echo $CLEAN_ROOM` is `1`; `git rev-parse --show-toplevel`
     equals the host's project dir; `grep -c CLEAN_ROOM scripts/guard/guard_bash.sh` ≥ 1;
     `bash docs/provenance/owner-patches/guard-clean-room-cases.sh` passes.
   - `legacy/`: resolve the contradiction with WP-R §3 in the runbook — either the lane's
     first commit removes `legacy/` on the lane branch (`git rm -r -q legacy` unread; the
     reviewer drops that commit before merge), or WP-R §3's sentence is amended to "the guards
     deny `legacy/`" — pick one, say which, and make WP-R and RUN-R.3 agree.
   - **Gate block** replaced by WP-F.1's lane command (copy exactly):
     ```
     uv run scripts/provenance/run_gate.sh --blocking --targets-file .r3-targets --prerewrite 7de6aed
     uv run python scripts/provenance/interface_check.py $(grep '^src/' .r3-targets)
     ```
     plus the existing ruff/mypy/pytest/coverage/prek/citations lines; threshold text adjusted
     ("after the interface mask").
   - **Integration smoke** (read-only, no HA live instance): in the integration repository, a
     throwaway worktree with `scripts/link-aioloxone.sh <lane worktree>` (or
     `uv run --with-editable <lane worktree>`), `uv run pytest -q -x`; failures listed in the
     report, not fixed.
   - Lanes never change dependencies; they report a missing tool as BLOCKED.
2. **Dev dependencies:** `pyproject.toml` `[dependency-groups] dev` gains `hypothesis`,
   `pytest-benchmark`, `mutmut` (floors, reason comment); mutmut configuration if it needs any
   (`[tool.mutmut]`); `docs/provenance/owner-patches/09-uv-lock-r3-dev-deps.patch` = the
   `uv.lock` diff produced in a scratch copy (`cp uv.lock "$TMPDIR"; uv lock` in a temporary
   clone), `git apply --check` clean. Note in the README table that 09 must be applied with
   this branch's merge.
3. **Queue gating:** `QUEUE.md` gains an "R.3 (owner-held, see RUN-R.3)" gate line and the
   A.6/A.7/A.13–A.16 rows depend on "R.3 lanes protocol, auth, testing, contract merged";
   `RUN-A.6.md`, `RUN-A.7.md`, `RUN-A.13.md`…`RUN-A.16.md` headers and **Prerequisites**
   paragraphs say the same and name the files the check looks for (the lane reports on `main`:
   `docs/rework/reports/WP-R.3-<lane>.md` + `REVIEW-R.3-<lane>.md`); their verification block
   uses the blocking lane-scoped gate form instead of the bare `run_gate.sh`, and the false
   "make it a failed run" sentence is corrected.
4. **prompts README:** §4.2 commit bodies cite spec sections, LC ids, finding ids and research
   sections — never another project's file and line; §4.4 [O] points to `LIVE-CHECKS.md` and the
   allowed RE notes only; §4.6 library list gains the provenance gate line, integration list runs
   against the lane/`main` worktree via the link script (no virtualenv inside another project,
   no shared-checkout `src`); §2 `__init__.py` row names lane `contract` for R.3; §44 line
   updated to "A.6 depends on R.3 lanes …". One worktree convention for all docs:
   `~/github/aioloxone/.wt/<name>` (update QUEUE `:4`, REVIEW-template, RUN-A.* setup blocks).
5. **REVIEW-template:** merge in the existing `main` worktree (`~/github/<REPO>/.wt/main`,
   `git -C … merge --no-ff`), never `git worktree add … main`; the review worktree is created
   only after the runner's worktree is removed (or use `--detach <branch>`); add the provenance
   gate (lane-scoped, blocking) and, for R.3, the checks RUN-R.3 lists (removal commit precedes
   new code, `.r3-forbidden` paths absent from visible tool calls, every vector loaded,
   interface check green).
6. **Owner checklist** at the top of RUN-R.3: switch the shared checkout to `main` or stop using
   it as anyone's project dir; apply owner patches 05–09 (WP-F.2, this package); re-run the case
   scripts; only then dispatch wave 0.

## Tests

Docs-only except `pyproject.toml`. Proofs instead:
- a script-free check in the report: `grep -rn '~/github/wt/' docs/rework/queue docs/rework/prompts/README.md`
  → none; `grep -n 'depends on A.5' docs/rework/queue/RUN-A.6.md` → none;
- every AUDIT.md Ported/Exposed path under `src/`/`tests/` is listed in exactly one lane
  (a ten-line Python check you run and paste; optionally commit it as
  `tests/provenance/test_r3_lanes.py` parsing the RUN-R.3 table and AUDIT.md — then prove it
  non-vacuous by removing one row);
- `uv sync` in a scratch clone with patch 09 applied imports `hypothesis`, `pytest_benchmark`,
  `mutmut`.

## Out of scope

`scripts/provenance/` (WP-F.1), guards and agent config (WP-F.2), skills and AGENTS.md (WP-F.4),
CI (WP-F.5), WP-R §8 (WP-F.1), any `src/` file, rewriting lane scopes beyond the four files
named in L-4.

## Rules

- Do not read reference sources, `legacy/`, or the bodies of Ported/Exposed files (you only
  move paths between table rows).
- No live Miniserver or Home Assistant; no `mcp__loxone__*` tool.
- Never push, tag or publish. No AI attribution trailers, no `Signed-off-by` added by you.
- `uv.lock` only as an owner patch; `-U1` context, `git apply --check` clean on `main`.

## Verification

```
uv run ruff check . && uv run ruff format --check .
uv run pytest
uv run prek run --all-files
git apply --check docs/provenance/owner-patches/09-uv-lock-r3-dev-deps.patch
uv run python scripts/provenance/citations.py docs/spec   # unchanged: this package does not touch specs
```

## Report

`docs/rework/reports/WP-F.3.md`: per finding the edited lines (file:line before → after); the
new lane table; the `legacy/` decision; the host-start preflight text; the lane-coverage check
output; the owner checklist.
