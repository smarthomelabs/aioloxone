# REVIEW-G.4 — gate hardening (WP-G.4, finding G-11)

Branch `wp/G.4-gate-hardening`, tip `615fbcd`, three commits off `main`
(`df26724`). Reviewed in a real checkout of the branch
(`.wt/review-G.4`, branch `review/G.4-findings`), not a detached copy; the
shared checkout and `.wt/main` were not touched. Nothing merged, nothing
pushed, no Miniserver contacted, no reference repository fetched.

Package: `docs/rework/prompts/WP-G.4-gate-hardening.md`.
Report under review: `docs/rework/reports/WP-G.4.md`.
G-11 as written: `docs/rework/reports/REVIEW-2026-11-03-lib-guards.md`,
status in `docs/rework/queue/G-QUEUE.md`.

**Verdict: NOT MERGED.** Two of the new checks are bypassable or refuse the
documented caller, and the branch breaks the reviewer's own gate command. The
work is good work — the reproduction in the report is honest and every row of
it holds — but the pin can still be steered from inside the worktree, so G-11
row B reopens the moment R.3 merges.

## 1. What I measured myself

All commands in the branch checkout. `uv run --no-sync` throughout (owner patch
09 is not applied, so a bare `uv run` re-locks); `UV_FROZEN=1` for the hooks;
`uv.lock` never dirty.

| check | command | result |
|---|---|---|
| package tests | `uv run --no-sync pytest tests/provenance -q --no-cov` | 143 passed |
| full suite | `uv run --no-sync pytest` | 1842 passed (report claims 1842; base `main` is 1828, +14 = the 14 new `test_g11_*`/pin functions) |
| every hook | `UV_FROZEN=1 uv run --no-sync prek run --all-files` | all hooks Passed, `provenance gate (report-only…)` included |
| trailers | `git log df26724..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'` | empty |
| tree | `git status --short` | empty |
| pin is real | `git rev-parse --verify 7de6aed^{commit}`, `merge-base --is-ancestor`, `git diff 7de6aed HEAD -- src` | resolves, ancestor of HEAD, and `src` is byte-identical between the pin and HEAD — so a prerewrite scan on the pin judges today's `src` |
| merge surface | `git merge-tree --write-tree` against `main`, `wp/G.2-…v2`, `wp/G.10-…`, `wp/G.11`, `wp/G.13`, `wp/G.14` | clean in every case; G.4's five files are disjoint from G.10's four |
| diff audit | `git diff df26724..HEAD` | 5 files: `scripts/provenance/run_gate.sh`, `tests/provenance/test_run_gate.py`, `docs/provenance/prerewrite-rev`, `CHANGELOG.md`, `docs/rework/reports/WP-G.4.md`. No `scripts/guard/`, no RUN-R.3, no `AGENTS.md`, no CI. Two assertion lines changed, both with a stated contract change (`test_environment_switch_selects_blocking` now pins the rev; `test_prerewrite_with_an_unreadable_rev_fails_the_blocking_run` now expects 2); no test deleted, one renamed, 14 added |

### G-11's seven evidence rows, re-run

I built my own corpus (one-file git repo, like the test fixture, in
`$TMPDIR`), ran `main`'s `run_gate.sh` from a throw-away worktree of `df26724`
at the same relative path, then the branch's, and compared. Old = `main`,
new = this branch.

| G-11 row | old | new | report §2 claim |
|---|---|---|---|
| control (flagged lane, with the pin) | exit 1, `ran, flagged 1` | exit 1, `ran, flagged 1` | matches |
| A `--blocking`, no `--prerewrite` | exit 0 | exit 2, `blocking mode requires --prerewrite REV` | matches |
| B `--blocking --prerewrite HEAD` | exit 0, `ran, flagged 0` | exit 2, `neither the committed pin … nor the dispatch rev` | matches |
| C `--report-only` after `--blocking`, dirty targets | exit 0 (and `flagged 1`) | exit 2, `--blocking is sticky` | matches |
| D skipped refs under `PROVENANCE_ALLOW_MISSING_REFS=1` | exit 0, `ran, flagged 0` | exit 0, opt-out banner + `ran (1 of 2 refs)` + `skipped ref …` | matches |
| E unresolvable `AILOXONE_REFERENCE_CURRENT`, blocking | exit 0, note + continue | exit 1, names `reference-current` | matches |
| F target in HEAD, absent from the pin | judged as any file | exit 2, `not a pre-R.3 path and not new work` | matches |
| G exported `GIT_DIR` to another repo | exit 1, `cannot read …@7de6aed:src` | exit 0, reads the scanned repository | matches |

I also confirmed the scrub list at `run_gate.sh:99-103` equals
`tests/provenance/git_env.py:GIT_REPO_ENV` (nine names, same order), and that a
bogus exported `GIT_DIR` produces byte-identical output to the scrubbed run.
`conftest.py` drops only seven of the nine — pre-existing asymmetry, not this
branch's, worth a note to G.2.

So §2 and §3 of the report are accurate, including the part where the report
corrects the package: no `--help`↔runbook test existed before, and
`test_the_help_lane_command_block_is_the_runbooks_gate_block`
(`tests/provenance/test_run_gate.py:679-689`) now does compare them; the three
commands in the `--help` lane block are byte-identical to
`docs/rework/queue/RUN-R.3.md:332-334`.

## 2. Findings, ranked

### P1 — the pin is read from the worktree, so `--prerewrite HEAD` is still reachable (row B reopened)

`scripts/provenance/run_gate.sh:197-209` reads the pin as a *file*:

```sh
if [ -r docs/provenance/prerewrite-rev ]; then
    pinned="$(tr -d '[:space:]' <docs/provenance/prerewrite-rev)"
fi
```

The script has already `cd`'d to the repository root (`run_gate.sh:95`), so
this is the working-tree copy — the file the process being judged can write —
not the committed pin. Measured in this checkout, with nothing staged:

```
$ git status --short docs/provenance/prerewrite-rev
 M docs/provenance/prerewrite-rev                    # contents: "HEAD"
$ uv run --no-sync scripts/provenance/run_gate.sh --blocking --prerewrite HEAD …
exit 1                                                # accepted: no "neither the committed pin" refusal
```

with the file intact the same command is `exit 2`, and
`test_g11_prerewrite_head_is_refused` passes. `R3_PREREWRITE` does not help
here: it is an environment variable the same process sets, which the report
already concedes (§6.4).

No test can see this: `PIN_FILE` (`tests/provenance/test_run_gate.py:38`) and
`_pin()` read the same working-tree file, and
`test_the_pinned_pre_rewrite_rev_resolves` (`:664-676`) only asks that the
string resolves.

Why it matters *now* rather than in principle: `docs/provenance/` is not on
any protected list. `docs/provenance/owner-patches/08-protected-files-everywhere.patch`
lists `scripts/provenance/**` but not `docs/provenance/**`, and there is no
`scripts/guard/protected-paths.txt` at `df26724`. Owner patch 16 (G.3) is what
puts `scripts/provenance/` on the owner-only list, and it is still pending —
so for the whole pre-R.3 window any lane process can rewrite the pin. Today
the damage is limited because HEAD still contains the pre-R.3 sources, so the
prerewrite scan flags a copied body anyway. After R.3 merges, `HEAD` *is* the
post-rewrite tree: `--prerewrite HEAD` compares the lane's code against
itself, flags nothing, and exits 0 — G-11 row B, verbatim, with a green-looking
summary line.

Fix, one line, in the block that already has `head_sha`:

```sh
pinned="$(gate_git show "${head_sha}:docs/provenance/prerewrite-rev" 2>/dev/null | tr -d '[:space:]')"
```

and move `head_sha="$(rev_sha HEAD)"` above it (`run_gate.sh:218`). Add a test
that writes a different value into the worktree copy and asserts the refusal
still quotes the committed pin. Independent of the fix, tell G.3 (patch 16)
that `docs/provenance/prerewrite-rev` belongs on the owner-only list next to
`scripts/provenance/**` — defence in depth, and the pin file is new in this
branch, so this branch is the right place to say so.

### P2 — the new path rule refuses legitimate new work, including the files the reviewer is told to list

`run_gate.sh:217-232`: in blocking mode, a target that is absent from the
pre-rewrite tree but present in HEAD is refused with exit 2. In this repository
today, **126 tracked files were added between the pin and `main`** — the whole
`docs/provenance/interface/**` tree, `docs/provenance/prerewrite-rev` itself,
and every `docs/rework/prompts/WP-*.md` since. Measured in this checkout:

```
$ git ls-files -- docs/provenance/interface/README.md > t && run_gate.sh --blocking --prerewrite 7de6aed --targets-file t
run_gate: blocking mode: the pre-rewrite tree 7de6aed009d3… does not contain docs/provenance/interface/README.md,
but HEAD does: not a pre-R.3 path and not new work. Run the gate before committing it, or judge the file under its pre-R.3 path.
exit 2
```

The same refusal for `src/aioloxone/redaction.py` (a legitimate new file on
`wp/G.10-…`), and for the whole 42-file `docs/provenance/interface` list.
`git diff --name-status 7de6aed main -- src tests` shows no renames — every
post-pin path under `src`/`tests` is genuinely new work, and the rule calls
them all dodges.

This is not the theoretical case the report flags as consequence 2
(`WP-G.4.md` §6.2, "gate-before-commit is now load-bearing"). It is the
documented reviewer command: `docs/rework/queue/REVIEW-template.md:47` builds
the target list with `git ls-files`, which lists a file as soon as it is
committed, and a review runs *after* the lane commits. The same collision
lands on G.3: its prewrite hook stages `docs/provenance/interface/**` for
whatever the lane touches, and those are exactly the paths the pin does not
know.

The rule is also aimed at the wrong evidence. A rename-dodge is a *content*
question, and this repository already answers it: `git diff -M` reports
`R100 old new` for a verbatim rename (checked against a lane-style branch),
and the prerewrite scan flags the body. Use that:

```sh
if git diff -M --name-status "${passed_sha} HEAD" -- "$rel" | grep -q '^R'; then  # …refuse (exit 2)
else continue;                                                                     # added since the pin: new work
```

— or, if the orchestrator prefers to keep the blunt rule, it must at least
stop applying to paths outside `src/` and `tests/`, and `REVIEW-template.md`
and `RUN-R.3.md` must both say in one sentence that a post-commit re-run is
illegal. Silently refusing the reviewer's command is the worst of the three.

### P3 — the branch makes the reviewer's gate command fail twice

`docs/rework/queue/REVIEW-template.md:48`:

```bash
uv run scripts/provenance/run_gate.sh --blocking --targets-file .r3-targets
```

No `--prerewrite`, so from this branch onward that line is G-11 row A: `exit 2`
before any scan runs (measured; it is the intended new behaviour). Combined
with P2, the reviewer cannot run the gate at all as documented. Either this
branch carries the two-line fix to `REVIEW-template.md:47-48` — add
`--prerewrite "$(cat docs/provenance/prerewrite-rev)"` — or the orchestrator
must schedule it before the next review, because every review from here on
starts with a red command. `RUN-R.3.md:338` already advertises that the
runbook and the reviewer template carry the same block, so they should not
drift on the flag that just became mandatory.

### P4 — the path rule is textual: the same file is refused under one spelling and judged under another

Measured in this checkout on one committed, post-pin file:

| `--targets-file` line | exit | rule refused? |
|---|---|---|
| `docs/rework/prompts/WP-G.4-gate-hardening.md` | 2 | yes |
| `docs/rework/prompts/../prompts/WP-G.4-gate-hardening.md` | **0** | no |
| `docs/rework/./prompts/WP-G.4-gate-hardening.md` | **0** | no |
| `/abs/path/to/repo/docs/rework/prompts/WP-G.4-gate-hardening.md` | 2 | yes |

The two `.`/`..` spellings skip the check entirely and, because a prose target
is skipped by the similarity scan by design, the run ends `exit 0`. A lane that
wants to dodge the check does not need to dodge the scan, only the string
comparison at `run_gate.sh:219-231`. Fix in the same loop: after stripping the
`$REPO/` prefix, reject any target with a `.` or `..` path segment (exit 2,
same voice as the neighbouring messages) — or resolve once with
`realpath -m`/`readlink -f` and re-check the prefix. P2's `git diff -M` fix
removes most of the value of this check; if it stays, close the spelling hole.

### P5 — the new partial-corpus summary prints a wrong fraction in report mode

`run_gate.sh:281-288`: when the default `reference-current` does not resolve in
report mode, the ref is *not* appended to `REFS` but `refs_skipped` is still
incremented, so at `run_gate.sh:383` the note is computed as
`refs_configured - refs_skipped` **of** `refs_configured`, where
`refs_configured` never counted that ref. Measured, report mode, one readable
`reference`, an unresolvable `reference-current`, `legacy/` present:

```
reference-current refs/heads/no-such-branch does not resolve locally: skipping it
  scan similarity: ran (1 of 2 refs), flagged 0
  skipped ref reference-current=…: not readable here, nothing from it was judged
```

Two configured refs, both judged, printed as one of two. It fails safe (it can
understate, never overstate) but it contradicts the header's own promise at
`run_gate.sh:58` — "a skipped ref never passes as a scanned one" — and it makes
a fully judged run look half-blind, which is precisely the state RUN-R.3 tells
a lane to report as `BLOCKED: gate reference`. It also contradicts
`CHANGELOG.md:302` and `WP-G.4.md` §1/§6.3: *"Report-only mode — what prek and
CI run — is unchanged."* Report mode gained this summary form, the
`skipped ref …` lines and the opt-out banner (the banner is blocking-only,
`run_gate.sh:368-376`, but the summary lines are not). Either say
"report-only mode still never blocks" or fix the sentence.

Fix: count the ref where it is noted

```sh
note "reference-current ${reference_current} does not resolve locally: skipping it"
skipped_refs+=(…); refs_configured=$((refs_configured + 1)); refs_skipped=$((refs_skipped + 1))
```

and extend the report-mode twin
(`tests/provenance/test_run_gate.py:566-579`, which currently asserts only the
note) to assert the summary fraction.

### P6 — CI cannot run the new tests: the `test` job checks out at depth 1

`.github/workflows/ci.yaml:80` (`test` job) has a bare `actions/checkout@v7`;
`secrets` (`:124-126`) and `provenance` (`:142-144`) pass `fetch-depth: 0`. In
a `--depth 1 --single-branch` clone of this branch — what a PR checkout of a
branch that does not contain `7de6aed` looks like — `7de6aed` does not resolve
and the module goes red:

```
$ git clone --depth 1 --single-branch --branch wp/G.4-gate-hardening …
$ uv run --no-sync pytest tests/provenance/test_run_gate.py -q
17 failed, 16 passed in 9.39s
```

`main`'s version of the same file passes at depth 1 (19 passed) and never
mentions the pin, so this is introduced here: every test that passes
`--prerewrite <pin>` now needs the object to exist. Two options, one of them
cheap: give the `test` job `fetch-depth: 0` (it then matches the other two
jobs), or have the pin-dependent tests skip with a stated reason when
`git rev-parse --verify <pin>^{commit}` fails, which also keeps local
shallow clones (a common CI cache today) honest. Prefer the second and add the
first only if the owner wants the whole suite to see history; note that
`ci.yaml` is not in this branch, so whichever is chosen is a follow-up commit
somewhere, and it must exist before R.4 flips the gate.

## 3. Smaller things

- **S1** `test_the_help_lane_command_block_is_the_runbooks_gate_block`
  (`:679-689`) takes the first three non-blank lines after `Lane command` and
  asserts each is a *substring* of the runbook. It would pass if the runbook
  reordered the three commands or ran them in a different block. Extract the
  runbook's fenced gate block and compare the block, not three substrings.
- **S2** `7de6aed` is hardcoded in three places — `run_gate.sh:23`,
  `RUN-R.3.md:333`, `RUN-R.3.md:343` — plus the pin file. Nothing asserts that
  the literal in the `--help` block equals the pin file's contents, so the
  documented command can drift from the pin the gate enforces. One assertion in
  the existing test closes it. (Retargeting the pin when R.3 lands then becomes
  a one-file change the tests confirm.)
- **S3** `RUN-R.3.md:360` ("Reading the gate output") still documents two
  summary forms; the third (`ran (k of n refs)`) is now printed. The report
  flags this (§6.3) and correctly leaves the file to G.10 — but G.10's edit
  must keep `run_gate.sh`'s header in lockstep or S1's test breaks. Same for
  P3's `--prerewrite`.
- **S4** `run_gate.sh:422-425` (blocking, `--prerewrite` resolves but has no
  `src`/`tests` tree → exit 1) is no longer covered by any test: the
  unreadable-rev case is now refused at `:206` and nothing else reaches it. It
  is still reachable, just untested — one fixture commit without `src` fixes
  the coverage of the branch, not of the line.
- **S5** `docs/provenance/owner-patches/11-ci-provenance-corpus.patch` calls
  `run_gate.sh` with no `--prerewrite`. It is report-only today, so nothing
  breaks now, but when R.4 sets `PROVENANCE_GATE=blocking` (or patch 16 makes
  the prek hook blocking) that job exits 2 for a usage error, and the same
  applies to any nightly that keeps the bare call. Say so in the patch text
  G.3 rebakes.

## 4. Scope and hygiene

Five files, all inside the package's scope; the package's "do not touch" list
holds (`scripts/guard/`, `RUN-R.3.md`, `AGENTS.md`, CI, owner patches). No
secrets: the only new identifier is the short SHA, and no serial, MAC, IP,
hostname or project name enters the diff. `.r3-stubs/` is ignored at
`.gitignore:33`, so the test stubs cannot be committed by accident. The stub
paths mean the rename-dodge tests exercise `.r3-stubs/…` rather than a real
`src/…` path — once P2 is fixed, the twin test belongs on a `src/` path, which
is where lanes actually run.

## 5. For the orchestrator, in order

1. P1 is a one-line fix plus one test; P4 is a few lines in the same loop; P5
   is one increment plus a test assertion. All three are inside
   `scripts/provenance/run_gate.sh` and `tests/provenance/test_run_gate.py`, so
   one follow-up commit on the branch clears them.
2. P2 needs a decision before the fix is written (rename detection vs blunt
   rule restricted to `src`/`tests`), and it decides P3's wording.
3. Patch 16 must be rebaked on this branch and must list
   `docs/provenance/prerewrite-rev` owner-only (P1's second half). Nothing in
   this diff touches `scripts/guard/`, so merging G.4 trips no protected-path
   rule today.
4. G.10 edits `RUN-R.3.md`; it must keep the `--help` block byte-identical
   (S1) and carry the `--prerewrite` flag into the reviewer template (P3).
5. P6 must land before R.4 turns the gate blocking, or CI is red on every
   branch that does not contain `7de6aed`.

NOT MERGED
