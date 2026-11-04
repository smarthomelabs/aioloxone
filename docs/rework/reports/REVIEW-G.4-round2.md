# REVIEW-G.4 round 2 — the three delta commits, re-measured

Second pass on `wp/G.4-gate-hardening`, delta `708959e` (script) +
`0d0d5fc` (tests) + `605f796` (report §7) on top of the round-1 tip
`615fbcd`. Round 1 (`bd2547a`, `REVIEW-G.4.md`) said NOT MERGED with P1–P6
and S1–S5. Everything below was reproduced in a real checkout
(`.wt/review-G.4b`, branch `review/G.4-findings-b`) or in scratch clones
under `$TMPDIR`; the shared checkout and `.wt/main` were not touched, the
lane's `.wt/G.4` working tree was not run against (I ran the lane's
`g4-evidence.sh` with `R` pointed at my own worktree instead). Nothing
merged, nothing pushed, no Miniserver contacted, no reference repository
fetched from the network.

**Note during review:** `main` moved under the branch — it is `1821d4f`
(now includes the G.11/G.13/G.14 merges), not the `dce0cd0` of the round-2
brief. I verified the merge surface and the merged-state tests against
*both* bases.

**Verdict: MERGE-CANDIDATE.** P1–P6 are fixed exactly as ruled (every row
re-reproduced, none taken on trust), the `tests/provenance` anomaly the G.2
reviewer flagged is materialisation junk — the merge is safe — and only
three small residuals (§4) remain, none of them merge-blocking.

## 1. Row by row

### P1 — fixed

`run_gate.sh:250-255` computes `head_sha` first and reads the pin with
`gate_git show "${head_sha}:docs/provenance/prerewrite-rev"` — the exact
round-1 fix. Re-ran the round-1 probe: worktree copy of the pin file
overwritten with `HEAD`, nothing staged,
`--blocking --prerewrite HEAD` → **exit 2**, message
`docs/provenance/prerewrite-rev at HEAD: 7de6aed`. With the file intact,
the same command is still exit 2; `test_g11_a_pin_file_rewritten_in_the_worktree_is_not_trusted`
asserts the refusal quotes the HEAD pin, not the worktree string.

Absent-from-HEAD case (the brief's second half): new script overlaid on a
`df26724` checkout (before the pin commit) → **exit 2**, not a crash, with
`docs/provenance/prerewrite-rev at HEAD: <absent from HEAD>`.

One gap found — see §4 N1 (unborn HEAD degrades the read to the index).

### P2 — fixed as ruled (narrowed rule + git rename detection)

The blunt tracked-path rule is gone; the message string `not a pre-R.3
path` exists nowhere in the script or the tests. The rule is now
`src/`/`tests/` only and fires only when
`git -c diff.renames=true diff -M --find-renames --name-status <pin> -- src tests`
(vs the working state) names the target as a rename destination whose
origin is not among the declared targets. Measured in a scratch clone with
a committed `git mv src/aioloxone/contract.py → src/aioloxone/_dodge.py`:

| target | exit | verdict |
|---|---|---|
| `src/aioloxone/_dodge.py` (rename dodge) | **2** | refused, names origin |
| `./src/aioloxone/_dodge.py`, `src/aioloxone/../aioloxone/_dodge.py` | **2** | same refusal — spellings cannot dodge |
| dodge **with origin declared** too | 1 | judged; the copied body flags in the prerewrite scan (`ran, flagged 1`) |
| committed-new `src/` file | 0 | `ran, flagged 0` |
| untracked new `src/` file | 0 | `ran, flagged 0` |
| committed-new `tests/` file | 0 | judged |
| `docs/provenance/interface/README.md` | 0 | judged (docs are not judged content) |

Origin-vs-target comparison cannot be gamed by spelling: targets are
normalised (§P4) before both the rule and the declared-origin loop, so a
declared origin in any spelling matches git's plain path, and a declared
origin *is* honestly declared (the scan then sees its body).

### P3 — fixed

The exit-2 refusal now prints a copy-pasteable line. Extracted it verbatim
and ran it with only `<targets>` substituted, from the clean branch
worktree: **exit 1, and it is not a refusal** — the pin was accepted and
the three scans ran (the run lands exit 1 only because my chosen target
`src/aioloxone/redaction.py` does not exist on this base; with an existing
target the same command runs all three scans, `prerewrite: ran, flagged 1`).
A reviewer following `REVIEW-template.md` self-heals from the error text.

### P4 — fixed (with one residual, §4 N3)

Same file, five spellings (`plain`, `./x`, `src//x`, `src/../src/x`,
`src/aioloxone/../aioloxone/x`, repo-absolute) → all exit 0 and all print
the same normalised target; the round-1 table's split verdict is gone.
Interior `..` collapse works; an escaping `..` (`../outside.py`) → **exit
2**, `run_gate: target ../outside.py resolves above the repository`.
Absolute paths outside the repository keep their spelling and skip the
path rule, matching the pre-existing temp-corpus stance. Symlink spelling
of a renamed destination lexically escapes the rename rule (the rule
matches paths, and normalisation is lexical) — but the prerewrite content
scan still reads through the symlink and **flags the derived body**
(`prerewrite: ran, flagged 1`, exit 1), so it is not a silent pass; judged
acceptable residual (N3).

### P5 — fixed

Report mode, default corpus, unresolvable `AILOXONE_REFERENCE_CURRENT`,
`legacy/` present (branch worktree):
`scan similarity: ran (2 of 3 refs), flagged 0` — was `(1 of 2)` at rd1.
Full corpus: `scan similarity: ran, flagged 0`, zero fraction lines, and
**byte-identical** to the same command run with `main`'s script in a
scratch clone of `dce0cd0`. The real nightly path — the prek hook
`provenance-gate` (bare invocation, report mode) — was run once:
`Passed`, output shape unchanged. The report-mode twin now asserts the
fraction (`test_run_gate.py`: `ran (2 of 3 refs)`).

### P6 — fixed, and the anomaly resolved

True depth-1 clone (`file://`, pin provably absent) of the tip:
**125 passed, 25 skipped, 0 failed**, every skip line
`pin 7de6aed not present in this clone`; the meta-test
`test_a_shallow_clone_skips_the_pin_bound_tests` performs that clone
itself. The same shallow recipe on the **pre-delta** `615fbcd` reproduces
round 1's exact number — **17 failed, 126 passed** — so the delta is
non-vacuous against the very defect it claims to close.

## 2. The `tests/provenance` anomaly (G.2 reviewer's 26 failures) — verdict: materialisation junk, merge is safe

Reproduced my own way, every one of these a full `uv sync` then `--no-sync`:

| materialisation | tests/provenance |
|---|---|
| plain `main` `dce0cd0`, fresh full clone | 129 passed |
| plain `main` `1821d4f` (current), fresh clone | 129 passed |
| plain `main` `dce0cd0`, depth-1 clone | 129 passed |
| G.4 tip, real worktree (this checkout) | 150 passed |
| G.4 tip, fresh full clone | 150 passed |
| **merged `dce0cd0` + G.4 tip, real merge commit** | **150 passed** |
| **merged `1821d4f` + G.4 tip, real merge commit** | **150 passed** |
| depth-1 tip (delta) | 125 passed, 25 skipped, 0 failed |
| depth-1 `615fbcd` (pre-delta) | 17 failed, 126 passed |
| `git archive` tip (no `.git`) | 4 failed, 121 passed, 25 skipped |
| `git archive` `615fbcd` (no `.git`) | 19 failed, 124 passed |
| `git archive` merged (no `.git`) | 4 failed, 121 passed, 25 skipped |

There is **no environment dependence in any real materialisation** — no
fingerprint-cache effect (tests use tmp cache dirs), no `run_gate.sh`
resolution problem (the script resolves its repo from `BASH_SOURCE`, the
tests from `__file__`'s parent twice up, correct in clones and worktrees
alike; the `branch_clone` fixture clones `REPO_ROOT` and works from a
worktree — this review's own worktree is the proof). The only genuine
environment dependence the branch ever had was the missing pin object in
shallow clones (pre-delta 17 failures — reproduced exactly), and the delta
converts it to named skips.

The G.2 numbers cannot be produced by any real tree: their own baseline —
*plain `main` in their scratch worktree: 10 failures* — is green in all
four of my `main` materialisations. Their recipe was "scratch worktree at
`dce0cd0` with G.2's and G.4's **diffs applied**"; `git apply` of a
branch diff onto a moved base is not a merge, and their scratch is
provably a registered worktree at `dce0cd0` with no `.venv` of its own.
Whatever produced 10/11/26, it broke their baseline before G.4 entered it.
**The merge decision is unaffected: every real merged state is 150 green,
on both `dce0cd0` and the current `1821d4f`.**

Method note (mine, not theirs): running `.r3-stubs/g4-evidence.sh`
concurrently with `prek run --all-files` makes the `old`/`rd1` passes
overwrite the worktree's `run_gate.sh` while the hook's pytest reads it —
one bogus fast-pytest failure I caused and re-ran clean. The lane's stub
should be run serially with any hook run in the same worktree.

## 3. Evidence rows, hygiene and hand-offs

`.r3-stubs/g4-evidence.sh` (re-pointed at this worktree) run myself across
the three gates — control 1/1/1; A 0→2→2; B 0→2→2 (new cites the HEAD pin);
C 0→2→2; D 0/0/0 with opt-out banner + `ran (1 of 2 refs)`; E 0→1→1;
F1 rename 1→2→2; **F2 committed-new-src 0→2(false refusal)→0(judged)**;
**F3 docs path 0→2→0**; G GIT_DIR 1→0→0 scrubbed; **P1 worktree-pin 1(judged)→2**.

- **S1 taken**: whole fenced runbook block compared, last three lines
  byte-identical, in place. **S2 taken**: `--help` rev asserted equal to
  `git show HEAD:docs/provenance/prerewrite-rev`. **S4 taken**:
  `test_g11_blocking_fails_when_the_pinned_tree_holds_no_source_to_compare`
  — dispatch rev, orphan tree without `src`/`tests`, exit 1, failure names
  the missing corpus (`contains no Python files`, `scan prerewrite: ran,
  error`). Meaningful, not a mock.
- **Assertion scan `615fbcd..HEAD -- tests/`**: every removed assertion
  lives in a function replaced with an equal-or-stronger one; the two
  false-refusal tests are gone with the false contract they pinned;
  module functions 33→40, module tests 143→150, suite 1842→1849. Nothing
  else removed or weakened.
- **Hand-offs recorded in report §7** — all four present: patch 16 must
  list `docs/provenance/prerewrite-rev` owner-only ("not this file's to
  fix"); owner follow-up for the CI `test` job `fetch-depth: 0` before R.4;
  S5 patch-11 `--prerewrite` follow-up; P3's two-line `REVIEW-template.md`
  update stated as the orchestrator's item at merge. (I edit no templates.)
- **Scope**: `df26724..605f796` touches exactly five files; zero edits
  under `scripts/guard/`, `.github/`, `docs/rework/queue/`,
  `.pre-commit-config.yaml`, `.gitignore`. Report-only path: unchanged in
  behaviour for every well-formed invocation; its only delta additions are
  the P5 increment and the documented usage-error normalisation (N4).
- Trailer grep `df26724..605f796`: empty. `git status --short`: clean
  (`uv.lock` restored after `uv sync`).

## 4. New findings

- **N1 [S]** — `gate_git show "${head_sha}:…"` with an **empty**
  `head_sha` (unborn HEAD, e.g. `git checkout --orphan`) degrades to
  `git show :path`, i.e. reads the **index**, which the judged process
  owns. Demonstrated: unborn HEAD + `git add` of a forged pin makes the
  pin check pass (the run then died at the missing `history=…@HEAD`
  reference — exit 1, not a judged scan — so today it is not a usable
  bypass; and the deeper "lane commits its own pin" class is explicitly
  patch 16's job). One line closes it: refuse when `head_sha` is empty
  (blocking mode needs a committed pin anyway). Suggested for the G.3
  rebake commit or a follow-up; not merge-blocking.
- **N2 [NIT]** — the refusal says "rename **or copy**" and the commit
  message claims `R/C`, but the awk filter is `$1 ~ /^R/` and
  `git diff -M` never emits `C` lines without `--find-copies`. Copies are
  therefore not caught by the rule — harmless (a copy is not a *rename*
  dodge; the content scan flags copies, measured via the origin-declared
  row) — but the wording overclaims. One word in two messages, or add
  `--find-copies`, either way.
- **N3 [S residual]** — symlink spellings of a target (`link/x`) escape
  the lexical path rule; covered by the content scan (P4 above), noted so
  `docs/rework` knows the rule's exact edge. No action needed.
- **N4 [info]** — the escaping-`..` exit 2 applies in report mode too
  (a usage error, documented in the header and `--help`, not a
  finding-block; the bare prek hook never hits it). The P5 sentence
  "report-only never blocks" reads cleanly with that distinction.

None changes the round-1 ruling; N1 is the only one I'd like fixed before
R.4, and patch 16 plus the existing missing-ref guard already bound it.

## 5. Verification table

| check | command | result |
|---|---|---|
| package tests | `uv run --no-sync pytest tests/provenance -q --no-cov` | **150 passed** (claim confirmed) |
| full suite | `uv run --no-sync pytest` | **1849 passed** (claim confirmed) |
| every hook | `UV_FROZEN=1 uv run --no-sync prek run --all-files` | all Passed (after re-run serial to my evidence script — §2 note) |
| nightly hook path | `prek run provenance-gate --all-files` | Passed, output shape as `main` |
| P1 probe | dirty worktree pin → `--prerewrite HEAD` | exit 2, cites HEAD pin |
| P1 absent | new script on `df26724` | exit 2, `<absent from HEAD>` |
| P2 matrix | clone, committed rename + new work | table §1 P2 |
| P3 | extracted working command, run verbatim | proceeds (not 2) |
| P4 | five spellings + escape + symlink | one verdict; escape exit 2; symlink judged+flagged |
| P5 | default corpus w/ and w/o resolvable current | `ran (2 of 3 refs)` / byte-identical `ran, flagged 0` vs `main` |
| P6 | `file://` depth-1 clone, delta | 125 passed, 25 skipped, 0 failed |
| P6 non-vacuity | depth-1 at `615fbcd` | 17 failed (round-1 number reproduced) |
| anomaly | 12 materialisations incl. two real merges | all real trees green; verdict §2 |
| merge surface | `merge-tree` vs `main` (both bases), G.2, G.10, G.11, G.13, G.14 | clean × 6; G.2 owns `docs/provenance/owner-patches/**`, disjoint from `docs/provenance/prerewrite-rev` (confirmed not the same path) |
| merged-state tests | real merges on `dce0cd0` and `1821d4f` | 150 passed both |
| scope / trailers / tree | file list, grep, status | 5 files; empty; clean |

MERGE-CANDIDATE
