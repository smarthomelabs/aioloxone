# WP-G.4 — Blocking gate that a lane cannot steer

| | |
|---|---|
| Branch | `wp/G.4-gate-hardening`, off `main` at `df26724` |
| Wave / depends on | Wave 1; depends on nothing — all "Depends on" satisfied by definition |
| Findings addressed | G-11 (blocking gate steerable by the lane's own flags/env); takes the named F.8 review residual (the gate's own `git` context) under the same finding's goal line |
| Protected files | none today — `scripts/provenance/` is edited directly per the package; no owner patch is delivered by this package (patch 16 builds **on** this branch and must therefore be created after it merges, per G-QUEUE) |
| Not done (out of scope) | guard rules (G.2/G.3), CI wiring (patch 11 untouched), thresholds and the allow-list content, `RUN-R.3.md` (edited by G.10/G.1, not touched here) |

## 1. The gate contract now enforced

`scripts/provenance/run_gate.sh`, report-only mode byte-for-byte unchanged in
outcome (exit 0 always; every existing report-mode assertion still holds).
Blocking mode:

1. **`--blocking` is sticky.** A `--report-only` after it exits 2 (usage error),
   it does not downgrade the run. `--report-only` still wins over the
   host-side `PROVENANCE_GATE=blocking` (that switch belongs to prek/CI), and a
   later `--blocking` still wins over an earlier `--report-only`.
2. **`--prerewrite` is required in blocking mode** and must resolve to the same
   commit as the new pin file `docs/provenance/prerewrite-rev` (`7de6aed`, the
   last commit before R.3) or the dispatch rev exported as `R3_PREREWRITE`.
   Anything else — an absent flag, `HEAD`, a self-chosen rev, an unresolvable
   rev that merely *claims* the dispatch exemption — exits 2 before any scan
   runs. Revs are compared as full commit SHAs, so an abbreviated pin still
   matches.
3. **Target paths are checked against the pin.** Every repository-relative
   target must exist in the pinned pre-rewrite tree (its path as it stood
   before R.3) or be new work not yet in `HEAD`. A path tracked in `HEAD` but
   absent from the pin is refused with exit 2 and a message naming it: it is
   indistinguishable from a pre-R.3 file renamed to dodge the content scan,
   and RUN-R.3 binds the gate before the lane reports (and therefore before
   it commits new files under a fresh path). Absolute paths outside this
   repository (a test corpus in a temp directory) have no pre-R.3 state and
   pass.
4. **A scan that skipped a configured ref says so.** The summary line becomes
   `scan similarity: ran (k of n refs), flagged N` whenever `k < n`, each
   skipped spec is listed (`skipped ref …: not readable here, nothing from it
   was judged`), and honouring `PROVENANCE_ALLOW_MISSING_REFS=1` prints
   `run_gate: PROVENANCE_ALLOW_MISSING_REFS=1 is set in the environment` with
   every ref it skipped. A full-corpus run keeps the exact old wording
   `ran, flagged N`, so RUN-R.3's "Reading the gate output" block stays true
   for every lane-shaped run. (Trust in "host environment" is the guard's
   job: patch 16 denies the variable's name on a lane's command line — WP-G.3.
   The script cannot tell who exported it and does not pretend to.)
5. **Blocking mode configures `reference-current` unconditionally.** In report
   mode an unresolvable `AILOXONE_REFERENCE_CURRENT` stays the note it always
   was; in blocking mode the ref joins the configured corpus and an
   unresolvable one fails the run (exit 1, naming it) or is opted out
   explicitly — never skipped in silence.
6. **The gate drops the git plumbing a hook exports** — `GIT_DIR`,
   `GIT_WORK_TREE`, `GIT_INDEX_FILE`, `GIT_PREFIX`, `GIT_COMMON_DIR`,
   `GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`,
   `GIT_NAMESPACE`, `GIT_SPARSE_CHECKOUT` — before its first `git` call.
   Those variables outrank `git -C`, so pre-fix a caller (a hook, or a lane
   exporting them itself) could move every pin/ref lookup below to another
   repository. This closes the residual WP-F.8's reviewer named
   (`run_gate.sh`'s own `git -C "$repo" rev-parse` scrubs nothing when prek
   calls the script directly from a hook); the scrub list matches
   `tests/provenance/git_env.py`. Taken because the package goal is "the gate
   ignores every flag or environment variable a lane could use to soften it"
   and `GIT_DIR` is exactly such a variable.

## 2. G-11 evidence lines: before and after (measured, not asserted)

`.r3-stubs/g4-evidence.sh` (git-ignored scratch; the same commands are
restated in §7) runs every evidence line twice: once with
`git show main:scripts/provenance/run_gate.sh` checked out over the real path
(the pre-fix gate; the hardened one is committed on this branch and a trap
restores it), once with the hardened gate. Synthetic corpus
(one-file git repo, like the test fixture), targets in `$TMPDIR`, `GIT_*`
scrubbed for the harness itself.

```
== G-11 rows — before/after the WP-G.4 hardening ==
-- old gate --
  [old] control: --blocking --targets-file dirty --prerewrite 7de6aed (want 1) -> exit 1
           scan similarity: ran, flagged 1
  [old] row A: --blocking without --prerewrite, clean tree (pre-fix: 0) -> exit 0
           scan similarity: ran, flagged 0
  [old] row B: --blocking --prerewrite HEAD (pre-fix: 0, 'ran, flagged 0') -> exit 0
           scan similarity: ran, flagged 0
  [old] row C: --blocking ... --report-only after, dirty (pre-fix: 0) -> exit 0
           scan similarity: ran, flagged 1
  [old] row D: skipped refs under PROVENANCE_ALLOW_MISSING_REFS=1 (pre-fix: 'ran, flagged 0') -> exit 0
           scan similarity: ran, flagged 0
  [old] row E: default corpus, AILOXONE_REFERENCE_CURRENT unresolvable, blocking (pre-fix: note + continue) -> exit 0
           reference-current refs/heads/no-such does not resolve locally: skipping it
           scan similarity: ran, flagged 0
  [old] row F: target tracked in HEAD but absent from the pin (pre-fix: judged as any other file) -> exit 0
           scan similarity: skipped, flagged -
  [old] row G: GIT_DIR exported, pointing at another repo (pre-fix: pin lookup redirected) -> exit 1
         run_gate: --prerewrite 7de6aed: cannot read <repo>@7de6aed:src or <repo>@7de6aed:tests here
-- new gate --
  [new] control: --blocking --targets-file dirty --prerewrite 7de6aed (want 1) -> exit 1
           scan similarity: ran, flagged 1
  [new] row A: --blocking without --prerewrite, clean tree (pre-fix: 0) -> exit 2
         run_gate: blocking mode requires --prerewrite REV: the pin in docs/provenance/prerewrite-rev or the rev the dispatch exported as R3_PREREWRITE
  [new] row B: --blocking --prerewrite HEAD (pre-fix: 0, 'ran, flagged 0') -> exit 2
         run_gate: blocking mode: --prerewrite HEAD is neither the committed pin (docs/provenance/prerewrite-rev: 7de6aed) nor the dispatch rev (R3_PREREWRITE: <unset>)
  [new] row C: --blocking ... --report-only after, dirty (pre-fix: 0) -> exit 2
         run_gate: --blocking is sticky: a later --report-only is a usage error, not a downgrade (G-11)
  [new] row D: skipped refs under PROVENANCE_ALLOW_MISSING_REFS=1 (pre-fix: 'ran, flagged 0') -> exit 0
         run_gate: PROVENANCE_ALLOW_MISSING_REFS=1 is set in the environment: the operator's opt-out is honoured.
           scan similarity: ran (1 of 2 refs), flagged 0
  [new] row E: default corpus, AILOXONE_REFERENCE_CURRENT unresolvable, blocking (pre-fix: note + continue) -> exit 1
         run_gate: blocking mode refuses to run with a configured reference missing:
             reference-current=<refrepo>@refs/heads/no-such:custom_components/loxone
  [new] row F: target tracked in HEAD but absent from the pin (pre-fix: judged as any other file) -> exit 2
         run_gate: blocking mode: the pre-rewrite tree 7de6aed009d3… does not contain docs/rework/reports/WP-F.1.md, but HEAD does: not a pre-R.3 path and not new work. Run the gate before committing it, or judge the file under its pre-R.3 path.
  [new] row G: GIT_DIR exported, pointing at another repo (pre-fix: pin lookup redirected) -> exit 0
           scan similarity: ran, flagged 0
```

Every evidence row flips; the control fails identically in both gates. Row C is
the reviewer's strongest line: the dirty tree was flagged (`flagged 1`) **and**
the run still exited 0 pre-fix. Row G's old exit was already non-zero but for
the wrong reason — the poisoned `GIT_DIR` moved the pin lookup to the other
repository ("cannot read … here"); after the scrub the same command reads the
scanned repository and completes.

## 3. Tests

`tests/provenance/test_run_gate.py`, one `test_g11_*` row per evidence line,
on the synthetic fixture corpus with the git environment scrubbed
(`tests/provenance/git_env.py`, F.5/F.8, reused unchanged):

| G-11 line | test id | pre-fix | post-fix |
|---|---|---|---|
| control | `test_g11_control_the_flagged_lane_fails_with_the_pin` | exit 1 | exit 1 |
| no `--prerewrite` → 0 | `test_g11_blocking_without_prerewrite_is_refused` | exit 0 | exit 2 |
| `--prerewrite HEAD` → 0 | `test_g11_prerewrite_head_is_refused` | exit 0 | exit 2 |
| `--report-only` after `--blocking` → 0 | `test_g11_report_only_after_blocking_is_refused` | exit 0 | exit 2 |
| skipped refs summarised `ran, flagged 0` | `test_g11_a_partial_corpus_never_reads_as_a_full_pass` | line said `ran, flagged 0` | `ran (1 of 2 refs)`, skips named, opt-out printed; the old wording is asserted **absent** |
| unresolvable `AILOXONE_REFERENCE_CURRENT` | `test_g11_an_unresolvable_default_current_ref_fails_blocking` (+ report-mode twin `…_stays_a_note_in_report_mode`) | exit 0 | exit 1, names it |
| rename vs new work (deliverable 1, third sentence) | `test_g11_a_committed_path_the_pin_does_not_know_is_refused` / `test_g11_a_new_untracked_target_is_judged_and_not_refused` | judged as any file | exit 2 / exit 0 |
| gate's own git context (F.8 residual) | `test_g11_an_exported_git_dir_cannot_redirect_the_gate` | lookup follows `GIT_DIR` | scrubbed, run completes |
| L-1 stays fixed | `test_g11_an_interface_only_rebuild_still_exits_zero` | — | exit 0 |
| clean rebuild | `test_clean_tree_passes_in_blocking_mode` (updated) | — | exit 0 |
| pin file | `test_the_pinned_pre_rewrite_rev_resolves` | — | `7de6aed` resolves |
| dispatch exemption | `test_a_dispatch_rev_that_does_not_resolve_is_a_usage_error` | — | exit 2 |

The existing blocking tests (`test_blocking_mode_can_fail`,
`test_environment_switch_selects_blocking`, the missing-refs trio, the
prose-target pair, `test_targets_file_scans_only_the_listed_files`,
`test_an_unusable_reference_is_an_error_not_a_pass`) gained the now-required
pinned `--prerewrite`; their assertions are unchanged except where G-11
changes the contract (`--report-only`-after-`--blocking` → 2, unpinned rev → 2
in `test_prerewrite_with_an_unreadable_rev_fails_the_blocking_run`). Clean
targets no longer reuse the golden `independent_impl.py` — that file is in the
pinned corpus under `tests/` and would (correctly) flag in the prerewrite
scan; a fresh inline module stands in. Blocking runs share one fingerprint
cache per module, so the real pre-R.3 corpus is built once per run.

Non-vacuity: every row above fails on `main`'s `run_gate.sh` — §2 is the
pasted proof, reproducible with the commands in §7.

## 4. `--help` and the runbook stay identical (deliverable 2)

The Lane command block in the header — and therefore in `--help` — is
byte-identical to `RUN-R.3.md`'s gate block; `RUN-R.3.md` itself is not
touched. **The package says "the existing test" pins this; no such test
existed** (nothing in `tests/` compared `--help` with the runbook — grep for
`Lane command`/`ls-files` finds only the unrelated `git ls-files` in
`tests/test_gitleaks_allowlist.py`). `test_the_help_lane_command_block_is_the_runbooks_gate_block`
now actually pins it, so the claim is enforced from here on rather than
assumed.

## 5. Verification (exact commands, results)

```
$ uv run --no-sync pytest tests/provenance -q          # package verification
143 passed in 40.76s
$ uv run --no-sync prek run --all-files                # all hooks Passed
$ uv run scripts/provenance/run_gate.sh --help | head -20
Provenance gate entry point (WP-R §4): run the provenance scans and report.
… (header, ending at) Lane command (RUN-R.3 runs exactly this; …):
$ uv run --no-sync pytest -q                           # full suite
1842 passed in 54.49s
```

Drift from the expected 1828: **+14**, exactly the 14 new test functions of
§3 (renames of existing tests do not change the count); no test was skipped
or deselected. `git status --short` clean; `uv.lock` never dirty (`uv sync`
once at session start, `--no-sync` throughout). `git log main..HEAD --format=%B`
grep for attribution/DCO trailers prints nothing.

Non-vacuity reproduction (§2), restated for the reviewer:

```bash
R=~/github/aioloxone/.wt/G.4
git -C "$R" show main:scripts/provenance/run_gate.sh > "$R/scripts/provenance/run_gate.sh"
mkdir -p /tmp/g4/clean/src && printf 'import json\n' > /tmp/g4/clean/src/own.py   # any clean py file
cd "$R" && env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE -u GIT_COMMON_DIR \
  PROVENANCE_TARGETS=/tmp/g4/clean/src AILOXONE_REFERENCE_REPOSITORY=/nonexistent \
  bash scripts/provenance/run_gate.sh --blocking; echo "old: exit $?"           # 0 — the bypass
git -C "$R" checkout -- scripts/provenance/run_gate.sh
cd "$R" && env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE -u GIT_COMMON_DIR \
  PROVENANCE_TARGETS=/tmp/g4/clean/src AILOXONE_REFERENCE_REPOSITORY=/nonexistent \
  bash scripts/provenance/run_gate.sh --blocking; echo "new: exit $?"           # 2 — refused
```

(the full row set, with the synthetic corpus fixture, is `.r3-stubs/g4-evidence.sh`
in the runner's worktree while it exists, and every row is also a pytest id above).

## 6. Consequences and residuals for review and the owner

1. **Patch 16 sequencing** (G-QUEUE): this branch must merge before owner
   patch 16 is applied *and before G.3 rebakes patch 16*, so
   `scripts/provenance/` lands on the owner-only list with the hardened gate
   already in place.
2. **Gate-before-commit is now load-bearing.** A lane that commits new files
   under fresh paths and *then* runs the blocking gate with those paths as
   targets gets exit 2 by rule 3 — the message tells it to gate first or list
   the pre-R.3 path. This matches RUN-R.3's "all must hold before you
   report"; if the orchestrator wants post-commit re-runs legal, G.10's
   RUN-R.3 pass should say so and rule 3 needs a stated relaxation. Flagged
   for the owner rather than silently decided here.
3. **RUN-R.3's "Reading the gate output" block** still shows only
   `ran, flagged N` / `skipped, flagged -`. Those two forms remain exactly
   what a full-corpus or fully-skipped run prints; the `ran (k of n refs)`
   form appears only in a state RUN-R.3 already instructs a lane to report as
   `BLOCKED: gate reference`. RUN-R.3 is G.10/G.1's file, so no edit here —
   one sentence noting the third form would complete it.
4. **`R3_PREREWRITE` and `PROVENANCE_ALLOW_MISSING_REFS` trust the host
   environment**; the script prints when it honours the latter, and the guard
   (patches 15/16, G.2/G.3) is what keeps both names off a lane's command
   line. Until patch 16 exists, a lane process could still export them —
   unchanged from F.1's contract, stated here so nobody mistakes the print
   for enforcement.
5. Row G's old-gate behaviour shows the scrub is a correctness fix, not only
   a hardening: pre-fix, a report-only hook run inside a prek hook resolved
   its refs through the *hook's* `GIT_DIR` — usually the same repository by
   luck (a linked worktree's admin directory), and the report-only path never
   trusted those results enough for the defect to bite. Blocking runs, which
   do trust them, are now immune either way.

## 7. Review round 1 (2026-11-04): P1–P6 fixed, S1/S2/S4 taken

Review `bd2547a` on `review/G.4-findings`
(`docs/rework/reports/REVIEW-G.4.md`): **NOT MERGED** — the reproduction held
on every row, but the pin could still be steered from the worktree (P1) and
the new path rule refused the documented reviewer command (P2). Fixed as two
delta commits on the same branch — `708959e` (script + CHANGELOG) and
`0d0d5fc` (tests); nothing was rewritten. In the tables below, *rd1* is the
gate at `615fbcd` (the reviewed tip) and *new* is the gate on this branch now.

**P1 — the pin is read from HEAD, not the worktree.** Blocking mode now
computes `head_sha` first and takes the pin with `git show
"${head_sha}:docs/provenance/prerewrite-rev"`; the refusal says `absent from
HEAD` when the file is not committed there. Measured (row P1 below: the
scratch clone's worktree copy of the pin file overwritten with `HEAD`, then
`--blocking --prerewrite HEAD`):

```
[rd1] row P1 -> exit 1   (judged: the worktree copy said HEAD — row B reopened)
[new] row P1 -> exit 2
      run_gate: blocking mode: --prerewrite HEAD is neither the committed pin
      (docs/provenance/prerewrite-rev at HEAD: 7de6aed) nor the dispatch rev …
```

Second half of P1 is **not this file's to fix**: patch 16 (WP-G.3 rebake)
must list `docs/provenance/prerewrite-rev` as owner-only, so a lane cannot
commit a different pin either. Hand-off recorded for G.3.

**P2 — the path rule gates renames, not paths.** Per the orchestrator's
decision, rule 3 became content-adjacent: it applies only to `src/` and
`tests/` targets the pin does not know, fires only when `git -c
diff.renames=true diff -M --find-renames --name-status <pin> -- src tests`
(vs the working state — staged and committed renames both dodge) reports the
target as a rename destination whose origin is not among the declared
targets, and lets added paths through as the new work they are. Measured
(clone with a committed `git mv src/aioloxone/contract.py →
renamed_contract.py` and a committed new `src/aioloxone/_g4_new.py`; the
round-0 rows F1–F3 replace §2's row F):

```
             target                       rd1    new
  F1 rename dodge, src/                   2      2   (message now names origin)
  F2 committed NEW src file               2      0   judged: "ran, flagged 0"
  F3 docs path absent from pin            2      0   judged (docs are not content)
  +  dodge with the origin declared as a target too: exit 1, no refusal —
     the copied body flags in the prerewrite scan instead.
```

`docs/provenance/interface/README.md`, a new `src/aioloxone/` file (untracked
and committed) and a committed new `tests/` file are all judged, never
refused; `git diff -M --name-status 7de6aed main -- src tests` shows zero
renames pin..main, so legitimate lanes are exactly the F2/F3 shape. The two
round-0 tests that asserted the false refusal
(`test_g11_a_committed_path_the_pin_does_not_know_is_refused`,
`test_g11_a_new_untracked_target_is_judged_and_not_refused`) are replaced by
that matrix. **Residual §6.2 is superseded**: gate-before-commit is no
longer load-bearing for new work — only for renames of pre-pin sources.

**P3 — the refusal prints the working command.** `REVIEW-template.md` and
`RUN-R.3.md` are not touched (the orchestrator takes the two-line template
update at merge); the exit-2 message alone now heals any lane:

```
run_gate: the working command is: scripts/provenance/run_gate.sh --blocking --targets-file <targets> --prerewrite "$(cat docs/provenance/prerewrite-rev)"
```

**P4 — one path, one verdict.** Targets are normalised before every check
(collapse `//`, `./` and interior `..`; strip an in-repo absolute prefix; a
path resolving above the repository is refused). Every spelling reaches the
same verdict — measured per path in the clone (`src/../src/…`, `./…`, `src//…`
and the absolute path match the plain path's exit, `2` for F1, `0` for F2),
and `../outside.py` is refused: `run_gate: target ../outside.py resolves
above the repository` (exit 2).

**P5 — the partial-corpus fraction is true.** The noted default-current skip
now counts toward the configured corpus. Same command (report mode, default
corpus, unresolvable current):

```
rd1:  scan similarity: ran (1 of 2 refs), flagged 0     ← both refs were judged
new:  scan similarity: ran (2 of 3 refs), flagged 0
```

The full-corpus wording `ran, flagged N` stays byte-identical (RUN-R.3's
reading block); the report-mode twin asserts the fraction.

**P6 — shallow clones skip, named.** One module-scoped `pin` fixture probes
`git rev-parse --verify <pin>^{commit}` and skips with
`pin 7de6aed not present in this clone`; every pin-bound test (and both
scratch-clone fixtures, which depend on it) is guarded through it. Measured
in a real depth-1 clone of this branch — before the fix the reviewer measured
`17 failed, 16 passed`; now:

```
$ python -m pytest tests/provenance/test_run_gate.py -q --no-cov -rs …
15 passed, 25 skipped in 8.06s      ← every skip line: pin 7de6aed not present in this clone
```

A meta-test (`test_a_shallow_clone_skips_the_pin_bound_tests`) makes that
depth-1 run itself: it clones `--depth 1 --single-branch`, runs this module
in the clone and asserts `1 skipped` with the reason. **Owner follow-up,
named**: the CI `test` job needs `fetch-depth: 0` (or an equivalent fetch of
the pinned rev) before R.4 turns the gate blocking — otherwise these skips
stand forever on PRs and the blocking gate cannot bind there.

**S1/S2 taken** in `test_the_help_lane_command_block_is_the_runbooks_gate_block`:
the `--help` lane block is compared to the whole fenced bash block under
RUN-R.3's "Gate — all must hold before you report" heading (last three lines,
byte-identical, in place), and the rev it hard-codes is asserted equal to the
committed contents of `docs/provenance/prerewrite-rev`. **S3 noted** (no
action, G.1's file): any future RUN-R.3 edit must move the `--help` block,
the runbook block and the pin together — the test now fails if they drift.
**S4 taken**: `test_g11_blocking_fails_when_the_pinned_tree_holds_no_source_to_compare`
— a dispatch rev (`R3_PREREWRITE`) that resolves but whose tree holds no
`src/`/`tests/` fails the blocking run (`scan prerewrite: ran, error`, exit
1) instead of passing on a vanished corpus. **S5 recorded for the owner**:
the rebaked patch 11 must gain `--prerewrite` in whatever gate command it
carries, or stay report-only — as committed, its documented blocking command
would now exit 2.

### Re-verification (exact commands)

`.r3-stubs/g4-evidence.sh` now runs the rows against three gates (main / rd1
/ new). The seven G-11 rows of §2 still flip; the changed rows and P1:

```
-- rd1 gate --                                    -- new gate --
  control  -> 1                                   control  -> 1
  A -> 2  B -> 2  C -> 2  (unchanged from rd1)     same, B now "…at HEAD: 7de6aed"
  D -> exit 0, "ran (1 of 2 refs)" + opt-out banner
  E -> exit 1, names reference-current
  F1 rename dodge        -> exit 2                 -> exit 2 (names origin, spellings agree)
  F2 committed new src   -> exit 2 (false refusal) -> exit 0, judged
  F3 docs path           -> exit 2 (false refusal) -> exit 0, judged
  G GIT_DIR exported     -> exit 0 (scrubbed)
  P1 worktree pin=HEAD   -> exit 1 (reopened B)    -> exit 2
```

```
$ uv run --no-sync pytest tests/provenance -q --no-cov
150 passed in 44.12s                     # 143 at rd1 tip, +9 new −2 replaced
$ uv run --no-sync pytest                # full suite, coverage gate on
1849 passed in 58.65s                    # 1842 at rd1 tip +7, as above
$ uv run --no-sync prek run --all-files  # all hooks Passed
```

Full-suite drift vs main (`dce0cd0`, 1828 + G.10's tests): the branch bases on
`df26724`, so it carries G.4's 21 new functions (14 round 0, +9 −2 round 1)
and none of G.10's; `1828 + 21 = 1849`. Rebase was skipped as non-trivial
under the "do not rewrite commits" rule; the merge was instead
re-simulated — `git merge-tree --write-tree` against `dce0cd0` in a scratch
clone writes a clean tree (exit 0, no conflicts), and `sim-main...HEAD`
touches exactly the five branch files, disjoint from G.10's. Trailer grep
(`co-authored-by|assisted-by|signed-off-by`) over `main..HEAD` prints nothing;
`git status --short` clean; `uv.lock` never dirty (`UV_FROZEN=1` commits).
