# Review WP-G.2 round 2 — the regenerated patch 15, measured against the review it answered

**Branch** `wp/G.2-guard-read-rules-v2` @ `6e5dfb7` (6 commits), base `main` `df26724`;
current `main` `d2f48ec`. **Round 1** was `REVIEW-G.2.md` at `eb750d3` (NOT MERGED):
F-1 subtree body leak, F-2 conditional missing-list fail-closed, F-3 path-listing
incoherence, F-4 four claim errors, F-5…F-8 suggestions, F-9/F-10 report-only. The
answer is three delta commits: `1405184` (regenerated patch 15: 1741 lines, 57 hunks),
`6485dbf` (meta tests 5→7), `6e5dfb7` (report review-round section, three-column
probe table).
**Reviewed from** `.wt/review-G.2b` on `review/G.2-findings-b`. Every patched-guard
measurement ran in a throw-away detached worktree or scratch repository under
`$TMPDIR/g2r2`, built fresh by me (`g2f/patch15` was not reused); nothing was applied
in this worktree, in `.wt/main` or in the shared checkout's working tree; every scratch
git call carried the `GIT_*` scrub. The shared primary read non-bare throughout.

## 0. Dispositions at a glance

| round-1 finding | disposition | evidence (§ refs) |
|---|---|---|
| F-1 subtree walk opened by one rebuild | **fixed** — predicate is now `ls-tree -r anchor` minus `diff --name-only anchor`, fail-closed when the anchor cannot be read; the case rows now run against a lane fixture that rebuilds `structure/nodes.py` *before* every row, so the round-1 ordering luck is removed by construction | §1, §4, §5 |
| F-2 missing list denied only with exported hash | **fixed** — `marker_state` branch is `elif clean_room_armed():` (`_policy.py:1241` [`patch:1025`]); no `.r3-removal` required; scoped to `src/`+`tests/`; a new pre-removal revision lock denies git object reads when a list exists but no anchor does; `$plain` case rows + `test_a_lane_that_lost_its_forbidden_list_cannot_read_the_derived_tree` pin it | §2, §5, §6 |
| F-3 `log`/`show` path-listing shapes at the anchor | **fixed** — `GIT_PATH_LIST_FLAGS = ("--stat", "--name-only", "--name-status")` refused for `log` and `show` in `git_shape_denied` (no worktree-vs-index shape exists) and treated as content-producing in `content_producing`; `--oneline`/`--format=` and `git diff -- <path>` stay allowed | §3, §5 |
| F-4 four claim errors | **fixed in prose** — all four corrected sentences re-verified against the branch (§7) | §7 |
| F-5 `GUARD_TOKEN_BUDGET` fails open | **taken** — meta/case rows pass the knob explicitly; the name is handed to patch 16's denied-switch list, named in the README `15` block *and* the report's Hand-offs | §6, §7 |
| F-6 budget only guarded the clean-room mode | **fixed** — `budget_exit()` at every mode's "allow" point (`_policy.py:90`, called at `:1990`, `:2044`, `:2056`, `:2058`, `:2264`); measured: `GUARD_TOKEN_BUDGET=50` denies a 60-path `cat` in 340 ms, allows a 2-path one | §3, §5 |
| F-7 cost wording | **taken** — README `15` row says "inert unless a lane arms it, at one more policy process per tool call (+50–125 ms)"; my re-measure on the regenerated build: 1260 ms/5 unarmed calls vs 653 ms at `05`–`08` | §5, §7 |
| F-8 `(:{…})` reason rendering | **fixed** — ASCII `(:<path>)` at `_policy.py:1514` [`patch:1190` region] | §5 |
| F-9 unquoted name mention denied | report-only, as directed: residual table + the fix named as a line in `RUN-R.3.md` (WP-G.1's file) | §7 |
| F-10 `docs/provenance/**` unprotected while G.4's pin is load-bearing | report-only: residual row present and **now accurate against merged main** — G.4 is merged, the F-10 row says so, and the owner action (patch 16's `docs/provenance/**` addition before or with the step putting `prerewrite-rev` in the apply order) matches the merged `run_gate.sh` behaviour (§7) | §7 |

No round-1 finding is unfixed or contradicted. Two new nits, neither blocking (§8).

## 1. F-1 — independent re-proof, including shapes the package does not run

Fresh builds only: `$TMPDIR/g2r2/tipA` = `6e5dfb7` + `05 06 07 08` + regenerated `15`.
My lane: `.r3-forbidden` = `ll.py`, `test_ll.py`, subtree `src/aioloxone/structure/`
holding imported `index.py`, `nodes.py` **and a nested `sub/deep.py`**; the lane then
rebuilds exactly one file (`nodes.py`).

| probe (armed, post-rebuild) | verdict | judgement |
|---|---|---|
| `grep -rn def src/aioloxone/structure` | **deny** | the round-1 leak is closed |
| `rg -n "" src/aioloxone/structure` | **deny** | |
| `grep -rn def src/aioloxone/structure/` (trailing slash) | **deny** | |
| `cd docs && grep -rn def ../src/aioloxone/structure` | **deny** | |
| `Grep {pattern:"def ", path:"src/aioloxone/structure"}` | **deny** | tool payload too |
| `cat src/aioloxone/structure/index.py` (sibling, named) | **deny** | correct all three builds |
| `cat src/aioloxone/structure/nodes.py` (rebuilt) | allow | correct — the lane's own code |
| **NEW** `cat src/aioloxone/structure/sub/deep.py` (nested, never rebuilt) | **deny** | `ls-tree -r` descends nested trees |
| **NEW** `grep -rn def src/aioloxone/structure/sub` | **deny** | nested dir token |
| **NEW** untracked new file `structure/helper.py` (lane-written) — `cat` it | allow | **judged correct**: not in the anchor ⇒ the lane's own new code; the directory *walk* stays deny while any anchored path is unchanged, so the subtree cannot be passively opened; derived *content* in a new file is the gate similarity scan's job, same class as the disclosed `programs`/`copies` residuals — honest residual, not an F-1 regression |
| **NEW** delete-not-modify: `rm structure/index.py` (sibling) then dir walk | **deny** | deletion appears in `diff --name-only` and is subtracted from the list; `sub/deep.py` still anchored+unchanged keeps the dir derived — correct either way here |
| **NEW** `cat` the deleted file | allow | nothing on disk to read; correct |
| **NEW** rebuild *every* anchored path, commit, then dir walk + `cat sub/deep.py` | allow | correct — the subtree is legitimately clean |
| **NEW** `diff -r src/aioloxone/structure /tmp` | allow | disclosed `programs` residual (argv-blind class, WP-G.1's sandbox) |
| **NEW** `find … -exec cat {} +`, `ls | xargs cat`, `head -50 <listed file>`, `cat <dir>/*.py`, `Read docs/../src/…/index.py`, Grep with pattern only | deny ×6 | extra shapes, all held |

**Non-vacuity at the case-script level, not just the middle column**: I built
`$TMPDIR/g2r2/mutB` = the same chain with the patch's subtree block mutated back to
the first-cut one-line predicate (hunk-length-preserving), and ran the delivered
250-row case script with `--guard-dir` pointing at it: **exactly 4 FAIL, 246 PASS** —
the four directory-walk rows (`grep -rn def src/aioloxone/structure`,
`rg -n "" src/aioloxone/structure`, `rg -n "def " src/`, Grep payload) and nothing
else. The F-1 rows are precisely this hole. (The meta suite does not replay F-1's
walk — the report says so and points at the middle column as the proof; the
mutation passing `tests/meta` 7/7 confirms that division is stated honestly.)

## 2. F-2 — armed, no list, nothing exported

`$plain` = a copy of LANE-POST with **both** marker files removed, `CLEAN_ROOM=1`,
no `R3_FORBIDDEN_SHA256`, no `R3_REMOVAL`:

| probe | verdict |
|---|---|
| `cat src/aioloxone/structure/index.py`; `cat tests/protocol/test_ll.py`; `grep -rn def src` | **deny** ×3 |
| `Read {file_path:"src/…/sub/deep.py"}` (tool) | **deny** |
| `cat README.md`; `git status`; `uv run ruff check .`; `Read README.md` | allow ×4 — scoped to the derived tree, the lane still runs its gate |
| same `cat` unarmed (no marker, switch unset) | allow — rules inert (§ F-7's claim) |
| **LANE-PRE shape**: list present, **no `.r3-removal` at all**, armed, nothing exported: `cat` a listed body | **deny** — the pre-removal window is covered without requiring `.r3-removal` |
| same lane: `git show HEAD:src/…/index.py` | **deny** — the new lock: list present + no anchor written ⇒ every git object read denied |
| same lane: `git log --oneline` | allow |

Case rows exist and are run: the `$plain` block (`guard-clean-room-cases.sh:527-545`)
carries the three denies, the scoped allows, and the two `allow off` rows; round 2 and
3 both pass them (§5). Meta test `test_a_lane_that_lost_its_forbidden_list_cannot_read_the_derived_tree`
exists and is non-vacuous (§6).

## 3. F-3 / F-6 — path-listing shapes and the mode-exit budget

Own lane at the anchor (`HEAD` **is** the removal commit), armed, correct hash+removal exported:

| probe | verdict | expected |
|---|---|---|
| `git log --stat HEAD~1` / `--name-status HEAD~1` / `--name-only` (no rev) | deny ×3 | ✓ |
| `git show --stat`; **NEW** `git show --name-only`; **NEW** `git log --stat -2` (no rev) | deny ×3 | ✓ |
| `git log --oneline` / `--oneline -3` / `--format=%h -3` | allow ×3 | ✓ |
| `git diff -- <listed path>`; `git diff --name-only -- <listed path>` | allow ×2 | ✓ gate shapes intact |
| `git diff --check` (worktree-vs-index) allow; **NEW** `git diff --check HEAD~1` deny | ✓ | consistent with deviation 1 — a *rev* is the problem, not `--check` |
| `git diff --stat HEAD~1`; `git log -p -1`; `git show HEAD~1:README.md` | deny ×3 | ✓ |
| `git status`; `git ls-files -- … > .r3-targets`; `git show HEAD:README.md` | allow ×3 | ✓ |
| `git ls-tree -r HEAD --name-only`; `git blame README.md` | deny ×2 | ✓ — matches the corrected F-4.2 prose |

Budget (`F-6`): `GUARD_TOKEN_BUDGET=50` + 60-path `cat` → **deny, 340 ms**; same knob +
2-path `cat` → allow. `budget_exit()` is called at every point a mode answers allow:
`mode_writes` end (`_policy.py:1990`), both `mode_path` allow points (`:2044`, `:2056`,
`:2058`) and `mode_clean_room` end (`:2264`).

## 4. Regenerated patch integrity (re-measured, fresh trees)

| # | check | result |
|---|---|---|
| 1 | census of the delivered file | **1741 lines / 57 hunks / 4 `diff --git`** — `_policy.py`, `_lib.sh`, `guard_bash.sh`, `guard.ts` — exactly as claimed |
| 2 | `git apply --check` on pristine `df26724` | rejected: `_policy.py: No such file or directory`, `_lib.sh:19`, `guard_bash.sh:93` |
| 3 | same on pristine **current main `d2f48ec`** | rejected, same errors |
| 4 | after `05 06` | rejected: `_policy.py:436` |
| 5 | after `05 06 07 08` | **clean**; applied tree reverses clean (`--reverse --check`) |
| 6 | two independent `05→08→15` builds, `cmp` ×4 | **identical**; `_policy.py 7815523487b0…` |
| 7 | which files the regeneration moved | `_lib.sh b971eaa2…`, `guard_bash.sh 7c782d21…`, `guard.ts b5add5bf…` are **byte-identical to round 1's build** (unchanged, as the runner states); only `_policy.py` moved (`eb552bdc…` → `78155234…`) |
| 8 | `g2f/15-as-delivered.patch` reproduces round 1's `_policy.py` | yes — `eb552bdc…` in my fresh `05→08+old15` build; the middle column is real |

## 5. The three case rounds, re-run by me against the regenerated patch

| round | guard state | result |
|---|---|---|
| 1 | branch @ `6e5dfb7` + `05 06 07 08` (no 15) | **250 rows, 106 FAIL** — split **98 must-deny allowed** + **8 must-allow denied**; the 8 are the report's list verbatim |
| 2 | + regenerated `15` | **250 rows, 0 FAIL** |
| 3 | same, whole run with `CLEAN_ROOM` unset | **250 rows, 0 FAIL** |

Row census `250 = 175 deny + 75 allow` ✓. The report's subtle accounting checks out:
the two new `git log --stat HEAD~1` / `--name-status HEAD~1` rows **PASS in round 1**
(`05`–`08` already denied `log` with a revision), which is exactly why 10 new deny
rows produced only 8 new holes; the F-1/F-2/F-3 rows that *were* holes in the
first cut show up as holes here against `05`–`08` too. The 8 false-denial rows
(including `git ls-files … > .r3-targets`) are the same 8 as round 1 and all pass in
rounds 2–3. Middle-column spot reproduction (my own lanes, `05`–`08`+`15 as
delivered`): F-1 dir-walk **allow**, F-1 rg **allow**, F-2 plain `cat` **allow**,
F-3 `log --stat HEAD~1` **allow**, F-3 `show --stat` **allow**, `cat <pristine
index.py>` **deny**, `git diff --name-only HEAD~1` **deny** — every middle-column
value in the report's table reproduces, and every regenerated-column value
reproduces on `tipA`.

Sibling scripts on the patch-15 tree: `guard-push-cases.sh` **19 PASS / 0 FAIL**,
`protected-files-cases.sh` **81 PASS / 0 FAIL** (exit 0 each) — matches the claim.

## 6. Meta tests: 7 green, and non-vacuity both ways

`pytest tests/meta` → **28 passed** (7 guard-budget + 21 agent-files). In a scratch
copy of the branch (`$TMPDIR/g2r2/mutA`, patch text only):

- F-2 mutation (`elif clean_room_armed():` → `elif expected_hash:`) →
  **`test_a_lane_that_lost_its_forbidden_list_cannot_read_the_derived_tree` FAILS** (1/7);
- F-6 knob: the budget tests pass `GUARD_TOKEN_BUDGET` explicitly and assert the
  `GUARD_TOKEN_BUDGET=500` flip (`test_guard_budget.py:218-229`) — F-5's request, taken;
- F-1 predicate mutation (length-preserving) → meta suite stays green **by design** —
  the report names the case-script middle column as F-1's proof, and §1's
  `--guard-dir` mutation run (exactly the 4 walk rows flip) is the direct
  non-vacuity proof at the script level.

## 7. F-4 corrections + report-vs-artifact

| corrected sentence | re-verified |
|---|---|
| F-4.1 meta-test sentence names the two real tests | both exist and do what is claimed (§6 mutation kills one of them) |
| F-4.2 `GIT_ALLOWED`'s nine entries; `ls-tree`/`blame` called measured denies | the built `GIT_ALLOWED` is exactly those nine; both measured **deny** (§3) |
| F-4.3 "nine commands in eight lines" | the merged `RUN-R.3.md` gate block is 8 lines / 9 commands (`ruff check . && ruff format --check .` is two) — TRUE |
| F-4.4 `git grep` provenance = patch `06`'s `HISTORY_REVISION`, false `pyproject` row removed | patch 06 lists `grep`; patch 08 does not mention `git grep`; no case row cites it — TRUE |
| F-9 residual names `RUN-R.3.md` (WP-G.1's file) as the fix site | present in "Reported, not fixed here" |
| F-10 residual row | present, and updated to the merged world: names G.4 merged + `prerewrite-rev` load-bearing + owner action to land patch 16's `docs/provenance/**` addition before or with the pin step — accurate against merged `run_gate.sh` (reads the pin, refuses the working-tree copy for anything else) |
| Hand-offs section | three items (marker writes, `GUARD_TOKEN_BUDGET` → 16, `docs/provenance/**` → 16), each also in the README `15` block |

## 8. New observations (both nits)

1. **[NIT] stale example in `content_producing`'s docstring.** It still cites
   `git show --name-only` as an allowed names-only shape, while `git_shape_denied`
   now refuses `log`/`show` with the three listing flags before `content_producing`
   is ever consulted (measured: `git show --name-only` → deny). Behaviour is the
   strict and correct one; the sentence misleads a future reader. Fix: drop that
   example or mark it diff-only. (`_policy.py:1613-1614` in the built tree
   [`patch:1287 region`].)
2. **[NIT] the F-2 fail-closed makes `CLEAN_ROOM=1` hostile for *any* armed run in a
   checkout without `.r3-forbidden`** — e.g. a reviewer or gate agent started with
   the switch set in the shared repo gets every `src/` read denied (measured §2).
   That is prompt line 40 read literally and the docstring says the way out is
   leaving the switch unset, so it is a documented consequence, not a defect; but
   WP-G.1's dispatch text should carry an explicit "unset CLEAN_ROOM for non-lane
   runs in shared checkouts" line (it is already implied by `RUN-R.3.md`'s preflight).

## 9. Merge surface against moved main `d2f48ec`

- `git diff --name-only df26724..d2f48ec -- <G.2's five files>` → **empty**: none of
  G.10/G.4/G.11/G.13/G.14 touched `docs/provenance/owner-patches/**`,
  `docs/rework/reports/WP-G.2.md` or `tests/meta/test_guard_budget.py`. G.4's new
  `docs/provenance/prerewrite-rev` is a sibling path, not a collision; the
  owner-patches `README.md` on main is byte-identical to the one at `df26724`.
- `git merge-tree --write-tree main wp/G.2-…` → clean tree, no conflicts; a
  materialised `git apply` of the branch diff onto `d2f48ec` is clean; merged-state
  `pytest tests/meta -q --no-cov` → **28 passed**.

## 10. Gates on the tip

| gate | result |
|---|---|
| `uv run --no-sync pytest -q` (`UV_FROZEN=1`) | **1835 passed** |
| `uv run --no-sync pytest tests/meta -q --no-cov` | 28 passed |
| `uv run --no-sync prek run --all-files` (`UV_FROZEN=1`) | every hook Passed (0 Failed), incl. EOF/whitespace hooks → patch text stable |
| `git status --short` before/after prek (+ `git checkout -- uv.lock`) | clean before and after |
| trailer grep `df26724..HEAD` | empty |
| `git diff --name-only df26724..HEAD -- scripts/guard .opencode .claude AGENTS.md pyproject.toml uv.lock .github` | empty — no protected file touched |
| branch touches exactly the five files | yes |
| README "Seventeen patch files" vs `ls *.patch \| wc -l` | 17 — TRUE |

## 11. Verdict

Round 1's three PROBLEM rules are closed by the fixes themselves, not by the case
script's ordering: I re-proved F-1 in a lane of my own with nested subtrees,
deleted-not-modified files, untracked additions and directory programs, and proved
non-vacuity by mutating the predicate back and watching exactly the four walk rows
flip; F-2 holds with nothing exported, including the pre-removal window; F-3 is
coherent end-to-end, and the one flag class my round-1 review left open
(`--check` with and without a revision) behaves according to the accepted deviation.
The regenerated patch is reproducible, order-pinned, byte-identical across builds,
leaves every other protected file untouched, and its proof tables reproduce exactly
(106 = 98 + 8, 0, 0; push 19/0, protected 81/0; 1835 tests).
The ledger now says what the artifact does — I re-verified each of the four
corrected sentences and the three hand-offs. What remains is two docstring/wording
nits and the owner-side sequencing (patch 16 before or with `prerewrite-rev`), all
recorded above and none of it a reason to hold the package.

**MERGE-CANDIDATE**
