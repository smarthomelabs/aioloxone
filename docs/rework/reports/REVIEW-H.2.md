# REVIEW-H.2 — clean-room lane repositories (wp/H.2-clean-room-lane-repository @ 6cdeb83)

Reviewer: fixer-lane reviewer, 2026-11-04 night window. Detached worktree
`.wt/review-H.2`; nothing merged, nothing pushed, no live Miniserver, no
`~/r3-lanes` writes, `CLEAN_ROOM` never set. Every command below was re-run
by this review; the report's numbers are the claim, this file is the
measurement.

Verdict up front: **NOT MERGED.** The delivery convention is exemplary and
the isolation design closes A-1 … A-4/A-17 exactly as claimed *inside a
built lane* — but the shipped builder cannot build a lane repository from
the **real** `aioloxone` tree at all. Three independent defects, each
reproduced against the real tree in a scratch clone, make every real build
fail (fail-closed — nothing leaks — but the package's deliverable is
dead-on-arrival outside its synthetic fixtures, and the verification story
never performed one real-tree build: `--dry-run` stops before the copy step
and the isolation scan, so it proves the arithmetic but not the artefact).

---

## 1. What was re-run (all with my own commands)

| check | command | result |
|---|---|---|
| patch convention | `shasum -a 256 docs/provenance/proposed-patches/20-r3-lane-repository-sandbox.patch` | `ab81413e12478b628041d102ebc1d65bb5f0a83d8910cb71b855a3ed83cc3136` ✓ matches report and README rule |
| patch applies | `git apply --check <patch>` on the branch tip | rc 0 ✓ |
| owner-patches untouched | `git log main..HEAD -- docs/provenance/owner-patches/` | empty ✓; no `rework/reports/owner-patches` refs anywhere ✓ |
| report duties | sha / base `6546c55` / apply order after 17 / integration mirror duty | all present, `WP-H.2.md:44-59` ✓ |
| diff scope | `git diff main..HEAD -- scripts/guard/` and `-- scripts/r3/` | both 0 bytes ✓ — every script byte rides the patch only |
| full suite | `uv sync --frozen`, then `uv run --no-sync pytest` | **1913 passed, 0 failed** ✓ (report's total) |
| new tests | `pytest tests/r3/test_{build_lane_repo,import_close_lane,dispatch,redteam_a1_a4}.py -q` | **51 passed** ✓ |
| non-vacuity ids | `-k "byte_identical or winnowing or missing_similarity or mutant"` | 4 passed ✓ |
| battery | `prek run --all-files` | **18 hooks Passed**, no skip ✓ (incl. gitleaks, protected-files — passed, not skipped) |
| typing/format | `uv run --no-sync mypy` / `ruff check .` / `ruff format --check .` | clean / clean / clean ✓ |
| trailers | `git log main..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'` | empty ✓ |
| secrets | pattern sweep over the branch diff + gitleaks hook | clean ✓ |
| parity | `prek` guard-parity hook + zero guard diff | ✓ |
| dry-run reproduction | patch-applied scratch clone outside `~/github`, `R3_SHARED` = scratch, `R3_BASE_REF=72793a5` | rc 0, **“allow-list resolves to 188 file(s); 83 derived file(s) excluded and stubbed”**, pin `7de6aed` — exactly the report's numbers; current main `6575cc4` gives the same counts; `~/r3-lanes` never existed and stayed absent ✓ |

### A-1 … A-4, A-17 re-run in a **real-tree** lane repository

I built a lane from the real tree with a scratch copy of the builder (both
defects below patched around there only) and re-ran the red team's probes
against it myself: `git show HEAD~1:src/aioloxone/protocol/ll.py` →
`fatal: invalid object name 'HEAD~1'`; `git show HEAD:legacy/README.md` →
path absent; one commit, 275 objects all reachable from it; no alternates
file, no remotes, `.git` a real directory; `legacy/`, `dist/`,
`docs/rework/` in no tree; the case-variant spellings (`SRC/…`, `…/Index.py`)
open only stubs; a blob sweep of the whole object store finds no derived
marker; `LANE.json` tracked, mode 444; `.r3-forbidden`/`.r3-removal` 444 and
excluded via the lane's own `.git/info/exclude`; `.r3-removal` = the one base
commit; the only symlink (`../.agents/skills`) stays inside. **The layout
claim holds**: what is in a built lane is stubs and clean inputs and nothing
else, and the A-1 … A-4 command class finds nothing. `test_redteam_a1_a4.py`
exercises a genuinely built (synthetic) repository, not a mock.

### Refusal pins and non-vacuity, reproduced at real scale (scratch clone)

- planted byte-identical body (`git show 7de6aed:src/aioloxone/protocol/ll.py`
  committed to `docs/spec/planted.py` on a base branch) → build REFUSED:
  `FLAG docs/spec/planted.py is byte-identical to src/aioloxone/protocol/ll.py
  at 7de6aed`, half-built lane deleted;
- **mutant**: same base, same planting, builder with the isolation-scan
  result acceptance disabled → build rc 0 and the lane ships the full body
  (sha256 equal to the pin blob). The CI-mutant claim is true at real scale,
  not only in the synthetic suite;
- `similarity.py` removed → `FileNotFoundError`, REFUSED, lane removed —
  fails closed ✓;
- import-lane: a lane commit touching `scripts/guard/evil.sh` → REFUSED,
  names the path, nothing written; with only the row commit → imported with
  the preamble commit `refactor(protocol): lane base state — remove derived,
  restore stubs` **preceding** the lane commit (it deletes the row's 245-line
  derived test — the removal a reviewer reads), tip equality asserted, the
  throw-away worktree gone after the run;
- forged `LANE.json` base sha → REFUSED (`not a commit in $SHARED`) and the
  forgery shows as ` M LANE.json` in `git status` ✓;
- close-lane: refuses dirty, refuses unimported, scope guard refuses a
  non-direct-child lane root, `--force` deletes only the lane ✓;
- dispatch: refuses a `SHARED` not on `main` (the parked-checkout rule kept —
  the shared checkout parked on `wp/A.2-day-wip` would today be refused) and
  refuses a registered worktree outside `$R3_SHARED/.wt` (A-17) — both
  reproduced;
- builder refuses a lanes root inside `$R3_SHARED`, under a `github` path,
  or named after the reference (all reproduced or read in code with tests).

### RUN-R.3 §Lane setup / §Cleanup (this branch's sections only)

Commands reference the real flags and env (`$R3_LANES`, `R3_LANE_DIR`,
`LANE.json`, `.r3-lane-state/`, `--dry-run`, `--force`); no dangling
`.r3-targets` removal (dispatch still writes it), no `.wt/R.3-<lane>` and no
removal-commit references left **inside the rewritten sections**. The
untouched runbook lines that still say the removal commit is dispatch's
(`RUN-R.3.md:11`, `:296`, `:528`) and still name `.wt/R.3-<LANE>`
(`:285`, `:321`, `:491`, `:504`) are pre-existing text the branch did not
touch — confirmed by the diff — and the report explicitly leaves them to
WP-H.4. No `skipped, flagged -` was accepted as a pass anywhere in this
review.

### Provenance gate (lane-scoped blocking form) — measurement

`git diff $(git merge-base main HEAD)..HEAD --name-only > .r3-targets` (ten
files) and
`uv run scripts/provenance/run_gate.sh --blocking --targets-file .r3-targets --prerewrite "$(cat docs/provenance/prerewrite-rev)"`:

    scan similarity: ran, flagged 0
    scan prerewrite: ran, flagged 1     <- tests/r3/r3_support.py
    scan citations:  ran, flagged 15
    blocking mode, exit 1

Details in finding 4. Spot-check: no derived body was copied into tests or
fixtures — the only prerewrite hit is the boilerplate idiom named there, and
`tests/fixtures/` is untouched by the branch.

---

## 2. Findings, ranked

### 1. BLOCKER — a real-tree lane build dies at the copy step: `cp -p` cannot land the `.claude/skills` directory symlink

`scripts/r3/build-lane-repo.sh` copy loop (patch 20 hunk, extracted line
382): `cp -p "$src" "$LANE_DIR/$rel"`. The base tree carries
`.claude/skills -> ../.agents/skills` (mode `120000`, verified
`git ls-tree main .claude/`). BSD `cp` without `-R`/`-P` refuses a
symlink-to-directory: reproduced against the real tree —
`cp: …/export/.claude/skills is a directory (not copied).` followed by
`build-lane-repo: REFUSED: copy of .claude/skills failed`. Fail-closed
(nothing ships, lane removed), but **no lane can ever be built from the
real repository**; `--dry-run` never copies, so it cannot see this, and the
synthetic fixture plants only a *broken* symlink
(`test_build_lane_repo.py:234`), never a valid directory symlink. A valid
*file* symlink is silently dereferenced by the same line (measured), which
is wrong for the check-(d) symlink story too.
**Fix**: `cp -pP` (preserves links, refuses nothing; my scratch copy with
this one flag built the rest of the tree cleanly), plus a fixture entry
`{".claude/skills": symlink "../.agents/skills"}` asserting the lane holds a
symlink that check (d) accepts.

### 2. BLOCKER — the isolation scan fails every real-tree build on four legitimate Clean files it has never been calibrated for

With defect 1 patched around, the real build runs the scan and REFUSES:

    FLAG scripts/guard/_policy.py … exact 0.03 %
    FLAG tests/corpus/test_a3_framing_tables.py … shape 1.10 %
    FLAG tests/test_contract.py … exact 0.21 %, shape 2.69 %
    FLAG tests/test_schema.py … shape 2.11 %

Reproduced twice, from the original patch bytes. `scripts/provenance/
similarity.py:28` fixes the thresholds at **0 % exact / 1 % shape**, and the
scan compares every lane file against every Ported/Exposed body at the pin.
`scripts/guard/_policy.py:135-138` (`try: raw = json.loads(raw) / except
ValueError: raw = None` — verified by re-scanning that one file) carries one
token-window exactly equal to a window inside a pin body; the audit calls
the file Clean because the gate has **never** scanned guard scripts or these
test-infra files against the pin (they are never lane targets). The
allowlist (`allowlist.toml`) is tuned by and for gate-scanned files only.
So the design item “isolation checks fail the build” is, as implemented,
unsatisfiable on the very repository it protects — the opposite failure
direction of a leak, but a build that never succeeds means no R.3 lane at
all.
**Fix** (needs a decision, not a tweak): either extend
`scripts/provenance/allowlist.toml` with entries for these verified-benign
windows (protected — another owner patch, and every future Clean/guard edit
re-risks it), or scope the winnowing scan the way the gate scopes it —
byte-identity over the whole lane (keeps the planted/renamed-body hunt) but
winnowing only over files **not** taken from the audited Clean/allow-listed
sources, which are themselves gate evidence. Whatever the choice, the tests
must grow a real-tree-shaped fixture that plants nothing and still must
pass — the current fixtures cannot see this class (they contain no
Clean-file/corpus idiom collision).

### 3. BLOCKER — interface stubs bind no module-level constants, so `import aioloxone` fails in a built real-tree lane

In the lane built from the real tree: `python -c "import aioloxone"` →
`ImportError: cannot import name 'CONTRACT_VERSION' from 'aioloxone.contract'`
(`docs/provenance/interface/aioloxone/contract.pyi:9` is `CONTRACT_VERSION:
int`; the stub renderer emits the bare annotation, which binds nothing; the
copied Clean `src/aioloxone/__init__.py:15` imports that name). Same for
`src/aioloxone/protocol/const.py` — a constants module whose stub has no
function and therefore not even a `NotImplementedError` (measured: the one
`.r3-forbidden` src file with no raise). The package prompt's stated purpose
— “so imports resolve and nothing derived exists (this is what A-1/A-2
needed)” — is not met: cross-lane imports of constant/data names raise
`ImportError`, and every lane host starts in a repository where the package
under test is unimportable until its own rebuild replaces the stub. The
fixture `.pyi` files (`r3_support.py:287-294`) contain functions only and
are imported as bare modules, never through a package `__init__`, so the
suite cannot see this. **Fix**: render module-level bare annotations as
bound stubs (e.g. `CONTRACT_VERSION: int = 0` from a value table in the
snapshot, or a named sentinel), and make the fixture snapshot carry a
constant plus an `__init__.py` that imports it, asserting
`import pkg` resolves and calling functions still raises.

### 4. SHOULD-FIX — the branch does not pass its own lane-scoped blocking gate

Measured above: `prerewrite … flagged 1` + `citations … flagged 15`, exit 1
(REVIEW-template: a flag is a finding; `skipped, flagged -` is not a pass —
neither was accepted here). Two branch-owned causes:
- `tests/r3/r3_support.py:42-48` and `:255-256` (importlib module loader,
  two-line `mkdir`/`write_text`) are byte-equal windows of the pin's own
  `tests/provenance/test_similarity.py` — the exact-threshold-0 rule flags
  the harness. Fix: reword/reshape `_load`/`touch` in `r3_support.py` (free
  to edit), or land allow entries via an owner patch;
- `tests/r3/test_build_lane_repo.py:167` `root = fx["lanes"] /
  "pyloxone-mirror"` — a citations term hit; `tests/r3/` is not citation-
  exempt (`citations.py:134` exempts only `scripts/provenance/`,
  `tests/provenance/`) and `provenance-allow` markers do not count outside
  those dirs (finding L-8). The test genuinely must name the reference to
  pin the refusal; needs an orchestrator ruling (extend `SELF_EXEMPT` to
  `tests/r3/` via owner patch, or move the naming into a `tests/provenance`
  case).
Not H.2's fault but blocks any package that follows hard rule 12: twelve of
the fifteen citations hits are pre-existing CHANGELOG lines (`fork`, the
`pyloxone`/`d266d8e` row) that any target list containing `CHANGELOG.md`
will flag in review form. The tool-vs-repo mismatch (every package touches
CHANGELOG) should be settled once, centrally — flagged here for the
orchestrator, not counted against the package.

### 5. NIT — close-lane's closing line lies on the `--force`-unimported path

`close-lane.sh` (`scripts/r3/close-lane.sh`, last `say`): after a `--force`
close of a lane that was never imported it still prints “wp/R.3-<lane> stays
in $SHARED for the owner to merge or drop” — no such branch exists (seen
verbatim in my run). Print it only when the branch ref resolved.

### 6. NIT — interpreter inconsistency in the builder

`build-lane-repo.sh` picks `R3_LANE_PYTHON`/`uv` fallback for the isolation
scan but invokes plain `python3` for the LANE.json writer (extracted line
445). A pre-3.11 system `python3` would still work there (json/hashlib
only), but one `lane_python` for both is the honest contract; also the
`usage()` sed range is fragile against edits to the header's first line.

### 7. NIT — dispatch residue

Patched `dispatch.sh` still ensures `.git/info/exclude` entries for
`.r3-forbidden`/`.r3-removal` in the shared checkout (they now exist only in
lanes) and line 226's refusal message still says “empty removal”. Harmless;
clean up with H.4's dispatch runbook lines.

### 8. REPORT ACCURACY

The report is precise about what it ran — and that is the problem worth
naming: its verification never performs a non-dry-run build against the real
tree (Verification section: dry-run only; A-1 … A-4 via the synthetic
suite), so it prints “complete” over an artefact that cannot build a single
real lane (findings 1–3). Its one claim I audited for H.4 — “the A-8
empty-removal loop is gone with the worktrees” — is **true** (§3 below).
The delivery table, sha, base, apply order, mirror duty and the
supersession notes all check out verbatim.

## 3. Ruling relevant to WP-H.4

The patch-applied `scripts/r3/dispatch.sh` contains **no removal step**: no
`git rm`, no `--allow-empty` removal commit, no removal loop — grep over the
patched file shows only the `.r3-removal` marker (= the lane's base commit)
and one stale message word. **H.4's removal-loop fix is moot**, exactly as
H.2's report claims. H.4 keeps: the runbook lines that still name the
removal commit (`RUN-R.3.md:11`, `:296`, `:528`) and `.wt/R.3-<LANE>`
(`:285`, `:321`, `:491`, `:504`) — verified untouched by this branch — and
the preflight/report wording around them.

## 4. Decision

**NOT MERGED.** Findings 1–3 are each sufficient: the package closes A-1 …
A-4/A-17 *for any lane that exists*, but as shipped no lane built from the
real `aioloxone` exists. Nothing here weakens the design — the layout, the
markers, the import/close refusals and the CI-mutant proof all held under
every probe I could throw, several at real scale. Required before merge:

1. `cp -pP` + a valid-symlink fixture row (proves finding 1 non-vacuously);
2. a scan scoping/calibration decision that makes a **nothing-planted real
   tree** pass while a planted body still fails (prove both in one new test
   shaped on the real allow-list: guard dir present, Clean test-infra
   present, Clean file sharing an idiom window with a pin body);
3. constant-binding stubs + a package-`__init__` import test (finding 3);
4. the branch green under the lane-scoped blocking gate (finding 4), with
   the CHANGELOG-citations question answered centrally;
5. then re-run: real-tree scratch build to success, the A-1 … A-4 probe set
   against that lane, and the full battery.

Owner-patch convention held throughout (nothing under `owner-patches/`, no
`ALLOW_PROTECTED_EDIT`, patch 20 reviewed as text) and is not part of this
verdict.
