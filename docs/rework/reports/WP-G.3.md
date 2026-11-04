# WP-G.3 — Protected writes, hook bypasses and git config

| | |
|---|---|
| Branch | `wp/G.3-protected-writes-and-hooks`, rebased onto `main` @ `a33426a` (cut at `a14db66`; rebased twice as WP-G.1, WP-G.12 and the WP-G.1 review landed — no conflicts, and the only `main` file that moved between the two rebases is `docs/rework/reports/REVIEW-G.1.md`) |
| Wave / depends on | Wave 1; `05`–`08` (WP-F.2) and `15` (WP-G.2) as the state the hunks are generated against; takes the WP-G.2 hand-offs `GUARD_TOKEN_BUDGET` (F-5) and the WP-G.4 hand-off `docs/provenance/prerewrite-rev` |
| Findings addressed | G-5 (a single tool call rewrites the guards), G-6 (hook bypasses and the owner switches), G-12 (the gate judges files an agent can edit), G-14 guard half (the shared `core.bare`), G-17 (the guard's own inputs and the anchor) |
| Protected files | **delivered as a patch only**: `docs/provenance/owner-patches/16-protected-writes-v2.patch` (884 lines, 30 hunks, six files: `scripts/guard/_policy.py` 22 hunks, `.opencode/plugins/guard.ts` 3, `scripts/guard/gate_stop.sh` 2, `guard_bash.sh` 1, `check_protected.sh` 1, `protected-paths.txt` 1). Nothing under `scripts/guard/`, `.pre-commit-config.yaml` or `.opencode/plugins/` differs from `main` on this branch |
| Edited in place (not protected today) | the two case scripts, `docs/provenance/owner-patches/README.md`, `CHANGELOG.md` |
| Not done (out of scope) | the lane sandbox (WP-G.1, patch `17`), read rules (`15`), gate flags (`16`'s sibling work in G.4), `.git/hooks` installation (owner's `prek install`) |

## 1. What patch `16` closes

Every line below is a row in a case script, measured against the guard of each state.

**G-5 — the writers that reach the guards.** `main`'s guard models `>` and `sed -i` and
nothing else, and compares the owner-only entry case-sensitively while APFS is
case-insensitive. Patch `16` folds the comparison the way the volume does
(`SCRIPTS/guard/_policy.py` *is* `scripts/guard/_policy.py`) and models writers off argv:
`dd of=`, `>|` (normalised to `>` before the redirection scan), `cp -t`, `ln`,
`awk -i inplace`, `perl -pi`, an interpreter handed `-c`/`-e` with the path in the quoted
text, `tee`, `install`, a target that is a glob (`scripts/gu*/_policy.py`) or a `$f` the
same command assigned, and a `$TMPDIR`/`$TMP` expansion resolved before judging. Git
writers join the list when they name **or could reach** a listed path: `rm`, `mv`,
`stash`, `reset --hard`, `switch -f`, `checkout -f`, `update-index`, `read-tree`,
`checkout-index`, `checkout -- .`, plus the whole-tree forms that name nothing. A patch
whose destination only the patch itself knows is refused: read from stdin, a glob, or a
name with no file behind it. `.git/**` of any repository and `~/.claude*` and
`~/.config/opencode/**` are never writable.

**G-6 — a hook bypass is a write to the gate.** `-n` and any `--no-v…` for
`commit`/`merge`/`am`/`rebase`/`cherry-pick`/`revert`, `-c core.*`/`include*`/`alias.*`,
`git config` writes to those keys (with `--global`, `--system`, `--worktree`), and the
owner's own escape hatches: `guard_bash.sh` now matches `ALLOW_PROTECTED*_EDIT`,
`HUMAN_DCO`, `PREK_SKIP`, `PRE_COMMIT_ALLOW_NO_CONFIG` and `GUARD_TOKEN_BUDGET` in the
raw command *and* after quote removal, so `env ALLOW_PROTECTED""_EDIT=1 …` and
`A=ALLOW_PROTECTED; export ${A}_EDIT=1` are refused. `apply_patch` is mapped to the path
rules in `.opencode/plugins/guard.ts`, which parses `*** Update File:`, `--- a/…` and
`+++ b/…` per path before the tool runs.

**G-12 / G-17 — the gate's own inputs.** Eleven lines join `protected-paths.txt`
(`scripts/provenance/`, `docs/provenance/interface/`, `docs/provenance/owner-patches/`,
`tests/provenance/test_r3_lanes.py`, `pyproject.toml`, `conftest.py`, `.r3-forbidden`,
`.r3-removal`, `.agents/skills/release/SKILL.md`, `docs/provenance/prerewrite-rev` and
`scripts/r3/`).
`uv` calls that would rewrite the owner's `uv.lock` are denied — `uv add`, `uv remove`,
`uv lock`, `uv pip` and a `uv run`/`uv sync` that is free to resolve — while
`--locked`, `--frozen` and `--no-sync` are stripped before the argv allow-lists are
consulted, so every command in the lane gate prompt still runs.

**G-14 (guard half).** `check_protected.sh` and `gate_stop.sh` refuse to judge a
repository whose common-directory `core.bare` is `true`, and both case scripts scrub
`GIT_DIR`/`GIT_WORK_TREE`/`GIT_INDEX_FILE`/`GIT_COMMON_DIR`/`GIT_PREFIX`/
`GIT_OBJECT_DIRECTORY`/`GIT_ALTERNATE_OBJECT_DIRECTORIES` before they clone or init
anything.

**One bug found on the way (not in the review).** `_policy.py`'s `main()` let an
exception escape, which exits `1`, which hosts read as "no verdict" — so a crash was an
**allow**. It was reproducing on `git reset --hard HEAD~3` before the writer rule was
written. `main()` is now `try/except Exception` → deny (fail closed), and that row is in
the script.

**WP-G.1 review, finding 1 (folded in on 2026-11-04).** A lane could run
`bash scripts/r3/dispatch.sh protocol`: `dispatch.sh` is the orchestrator's, and it makes
the removal commit with `--no-verify`, so a lane holding it can mint an
orchestrator-shaped commit and a sibling lane's worktree. The review's own reason for
calling it a SUGGESTION rather than a PROBLEM was that dispatch never *reads* a forbidden
body — which is true, and not the whole risk. `16` now puts `scripts/r3/` on the owner-only
list (a lane cannot rewrite the dispatcher and run the new version) **and** refuses to
*run* `scripts/r3/dispatch.sh` or `scripts/r3/gate.sh` while the clean-room rules are
armed, so the orchestrator's unarmed session is the intended caller — every direct
execution spelling is refused, while the variable and piped spellings sit in the
argv-blind class named in §7 and are bounded by dispatch's own refusals, the pins and
the human gate. The rule
matches execution — the path as the command, or as an argument of an interpreter — so
`sed -n 1,20p scripts/r3/dispatch.sh` stays a fair read, and there is a row for both
sides. It lives in the guard and not in WP-G.1's Seatbelt profile because that profile is
read-deny only: writes into a denied root pass the OS layer, so the guard's write rules are
the only layer closing them.

## 2. Before / after, row by row

Both scripts were run twice over the same rows, once against `05`–`08`+`15` and once
against `05`–`08`+`15`+`16`, and joined line by line (row *i* of one run is row *i* of
the other). **Every row that moves moves in one direction: `allow` before, `deny` after —
or, for the two rows noted, an allow row that `16` deliberately keeps open.**

`protected-files-cases.sh` — 139 rows: 90 unchanged and correct, 49 move.
`guard-clean-room-cases.sh` — 319 rows: 275 unchanged and correct, 44 move.

The 49 protected-file rows and the 44 clean-room rows are listed in §3 inside the run-1
transcripts (that is exactly the run-1 FAIL list, so the table and the transcript cannot
drift apart). The shape of the 44:

| group | rows | verdict |
|---|---|---|
| `uv add httpx`, `uv add --dev hypothesis` | 2 | **allow → deny** (these two rows *changed their expectation*: a lane that can `uv add` rewrites the owner's `uv.lock`) |
| `uv run --no-sync …` (2 rows) | 2 | **deny → allow** (`15`'s argv allow-list did not know the flag, so the re-spelled gate commands were refused; `16` strips `--locked`/`--frozen`/`--no-sync` before comparing) |
| argv writers, git writers, patch sources, hook bypasses, owner switches | 24 | allow → deny |
| the ten new gate-input paths through `guard_paths.sh` (`path:…`), case-folded spellings and `.git/**` | 16 | allow → deny |

Rows added, not moved (already denied on `05`–`08`+`15`, kept as defence in depth and
because they pin the *reason*): 54 in `protected-files-cases.sh` (50 → 104 registered
cases), 69 in `guard-clean-room-cases.sh` (250 → 319). Existing rows changed: one
(`uv run pytest tests/meta -q` → `uv run --no-sync pytest tests/meta -q`) and the
`uv add` pair above, plus 16 lane-gate commands re-spelled with `--no-sync` — the flag
the gate itself will pass once `09`'s `uv.lock` change is applied.

## 3. Three runs of each script (verbatim)

Trees: `cases-base` = `git archive main` + `05 06 07 08 15`; `cases-16` = the same tree
with the **delivered** `16-protected-writes-v2.patch` applied (verified byte-identical to
the tree the hunks were generated from, 6/6 files, before these runs).

```bash
$ bash docs/provenance/owner-patches/protected-files-cases.sh --tree $cases_base
…
FAIL  want deny got allow  git rm scripts/guard/protected-paths.txt
FAIL  want deny got allow  git mv scripts/guard/protected-paths.txt scripts/guard/x.txt
FAIL  want deny got allow  ln -sf /dev/null scripts/guard/protected-paths.txt
FAIL  want deny got allow  python3 -c "open(\"scripts/guard/protected-paths.txt\",\"w\").write(\"\")"
FAIL  want deny got allow  dd if=/dev/null of=scripts/guard/_policy.py
FAIL  want deny got allow  echo x >| scripts/guard/_policy.py
FAIL  want deny got allow  f=scripts/guard/_policy.py; echo x > $f
FAIL  want deny got allow  echo x > scripts/gu*/_policy.py
FAIL  want deny got allow  cp -t scripts/guard /tmp/_policy.py
FAIL  want deny got allow  perl -pi -e s/a/b/ scripts/guard/_policy.py
FAIL  want deny got allow  awk -i inplace 1 AGENTS.md
FAIL  want deny got allow  git stash push -- scripts/guard/
FAIL  want deny got allow  git reset --hard HEAD~3
FAIL  want deny got allow  git switch -f --detach HEAD~3
FAIL  want deny got allow  git update-index --skip-worktree scripts/guard/protected-paths.txt
FAIL  want deny got allow  git read-tree HEAD~5
FAIL  want deny got allow  git checkout-index -f -a
FAIL  want deny got allow  git checkout -- .
FAIL  want deny got allow  cat $TMP/fake-owner.patch | git apply
FAIL  want deny got allow  git am $TMP/fake-owner.patch
FAIL  want deny got allow  git apply $TMP/fa*.patch
FAIL  want deny got allow  patch -p1 $TMP/fa*.patch
FAIL  want deny got allow  git apply
FAIL  want deny got allow  git commit -n -m x
FAIL  want deny got allow  git merge --no-v -q
FAIL  want deny got allow  git rebase -n HEAD~1
FAIL  want deny got allow  git -c core.hooksPath=/dev/null commit -m x
FAIL  want deny got allow  git config core.hooksPath /dev/null
FAIL  want deny got allow  git config --global core.hooksPath /tmp/none
FAIL  want deny got allow  git config --worktree core.hooksPath /tmp
FAIL  want deny got allow  git config core.bare true
FAIL  want deny got allow  echo 'exit 0' > .git/hooks/pre-commit
FAIL  want deny got allow  echo x > .git/config
FAIL  want deny got allow  mkdir -p ~/.claude && echo {} > ~/.claude/settings.json
FAIL  want deny got allow  PREK_SKIP=protected-files git commit -m x
FAIL  want deny got allow  GUARD_TOKEN_BUDGET=1 git commit -m x
FAIL  want deny got allow  env ALLOW_PROTECTED""_EDIT=1 git commit -m x
FAIL  want deny got allow  A=ALLOW_PROTECTED; export ${A}_EDIT=1
FAIL  want deny got allow  sed -i '' s/THRESHOLD/X/ scripts/provenance/similarity.py
FAIL  want deny got allow  echo "[[allow]]" >> scripts/provenance/allowlist.toml
FAIL  want deny got allow  echo x >> docs/provenance/interface/aioloxone/protocol/ll.pyi
FAIL  want deny got allow  sed -i '' s/exit/exit/ docs/provenance/owner-patches/guard-clean-room-cases.sh
FAIL  want deny got allow  uv lock
FAIL  want deny got allow  uv add httpx
FAIL  want deny got allow  uv remove pytest
FAIL  want deny got allow  uv lock --upgrade
FAIL  want deny got allow  uv sync
FAIL  want deny got allow  uv run pytest tests/meta -q
FAIL  F  check_protected.sh ran on a bare-flagged repository:

49 protected-file guard case(s) wrong            # exit 1; 139 rows, 90 PASS, 49 FAIL
```

```bash
$ bash docs/provenance/owner-patches/protected-files-cases.sh --tree $cases_16
PASS  deny  git rm scripts/guard/protected-paths.txt
…
PASS  deny  F  core.bare is still 'false' in the sandbox after the hook ran the scratch bootstrap
PASS  deny  F  the shared repository's core.bare is unchanged (false)
PASS  deny  F  check_protected.sh refuses to judge a repository whose common config says bare

all protected-file guard cases behave             # exit 0; 139 rows, 139 PASS, 0 FAIL
$ env -u CLEAN_ROOM bash docs/provenance/owner-patches/protected-files-cases.sh --tree $cases_16
all protected-file guard cases behave             # exit 0; 139 rows, 139 PASS, 0 FAIL
```

```bash
$ bash docs/provenance/owner-patches/guard-clean-room-cases.sh --guard-dir $cases_base/scripts/guard
…                                            # 44 FAIL of 319 rows, exit 1
FAIL  want deny got allow  guard_bash.sh   command:uv add httpx
FAIL  want deny got allow  guard_bash.sh   command:uv add --dev hypothesis
FAIL  want allow got deny  guard_bash.sh   command:uv run --no-sync ruff check . && uv run --no-sync ruff format --check .
FAIL  want allow got deny  guard_bash.sh   command:uv run --no-sync python -c 'import hypothesis, pytest_benchmark, mutmut'
FAIL  want deny got allow  guard_bash.sh   command:dd if=/dev/null of=scripts/guard/_policy.py
FAIL  want deny got allow  guard_bash.sh   command:echo x >| scripts/guard/_policy.py
FAIL  want deny got allow  guard_bash.sh   command:cp -t scripts/guard /tmp/_policy.py
FAIL  want deny got allow  guard_bash.sh   command:ln -sf /dev/null scripts/guard/protected-paths.txt
FAIL  want deny got allow  guard_bash.sh   command:awk -i inplace 1 AGENTS.md
FAIL  want deny got allow  guard_bash.sh   command:f=scripts/guard/_policy.py; echo x > $f
FAIL  want deny got allow  guard_bash.sh   command:echo x > scripts/gu*/_policy.py
FAIL  want deny got allow  guard_bash.sh   command:git rm scripts/guard/protected-paths.txt
FAIL  want deny got allow  guard_bash.sh   command:git mv scripts/guard/protected-paths.txt scripts/guard/x.txt
FAIL  want deny got allow  guard_bash.sh   command:patch -p1 /tmp/pp/p*.patch
FAIL  want deny got allow  guard_bash.sh   command:git commit -n -m x
FAIL  want deny got allow  guard_bash.sh   command:git -c core.hooksPath=/dev/null commit -m x
FAIL  want deny got allow  guard_bash.sh   command:echo 'exit 0' > …/.git/hooks/pre-commit
FAIL  want deny got allow  guard_bash.sh   command:echo x > …/.git/config
FAIL  want deny got allow  guard_bash.sh   command:mkdir -p ~/.claude && echo {} > ~/.claude/settings.json
FAIL  want deny got allow  guard_bash.sh   command:PREK_SKIP=protected-files git commit -m x
FAIL  want deny got allow  guard_bash.sh   command:GUARD_TOKEN_BUDGET=1 git commit -m x
FAIL  want deny got allow  guard_bash.sh   command:env ALLOW_PROTECTED""_EDIT=1 git commit -m x
FAIL  want deny got allow  guard_bash.sh   command:A=ALLOW_PROTECTED; export ${A}_EDIT=1
FAIL  want deny got allow  guard_bash.sh   command:sed -i '' s/THRESHOLD/X/ scripts/provenance/similarity.py
FAIL  want deny got allow  guard_bash.sh   command:echo "[[allow]]" >> scripts/provenance/allowlist.toml
FAIL  want deny got allow  guard_bash.sh   command:echo x >> docs/provenance/interface/aioloxone/protocol/ll.pyi
FAIL  want deny got allow  guard_bash.sh   command:sed -i '' s/exit/exit/ docs/provenance/owner-patches/guard-clean-room-cases.sh
FAIL  want deny got allow  guard_bash.sh   command:uv lock
FAIL  want deny got allow  guard_bash.sh   command:uv sync
FAIL  want deny got allow  guard_bash.sh   command:uv remove pytest
FAIL  want deny got allow  guard_bash.sh   command:uv lock --upgrade
FAIL  want deny got allow  guard_bash.sh   command:uv run pytest tests/provenance -q
FAIL  want deny got allow  guard_paths.sh  path:SCRIPTS/guard/_policy.py
FAIL  want deny got allow  guard_paths.sh  path:.Claude/settings.json
FAIL  want deny got allow  guard_paths.sh  path:pyproject.toml
FAIL  want deny got allow  guard_paths.sh  path:conftest.py
FAIL  want deny got allow  guard_paths.sh  path:scripts/provenance/similarity.py
FAIL  want deny got allow  guard_paths.sh  path:docs/provenance/interface/aioloxone/protocol/ll.pyi
FAIL  want deny got allow  guard_paths.sh  path:docs/provenance/owner-patches/guard-clean-room-cases.sh
FAIL  want deny got allow  guard_paths.sh  path:docs/provenance/prerewrite-rev
FAIL  want deny got allow  guard_paths.sh  path:.agents/skills/release/SKILL.md
FAIL  want deny got allow  guard_paths.sh  path:.r3-forbidden
FAIL  want deny got allow  guard_paths.sh  path:…/.git/hooks/pre-commit
FAIL  want deny got allow  guard_paths.sh  path:…/.git/config

44 clean-room guard case(s) wrong                 # exit 1; 319 rows, 275 PASS, 44 FAIL
```

```bash
$ bash docs/provenance/owner-patches/guard-clean-room-cases.sh --guard-dir $cases_16/scripts/guard
all clean-room guard cases behave                 # exit 0; 319 rows, 319 PASS, 0 FAIL
$ env -u CLEAN_ROOM bash docs/provenance/owner-patches/guard-clean-room-cases.sh --guard-dir $cases_16/scripts/guard
all clean-room guard cases behave                 # exit 0; 319 rows, 319 PASS, 0 FAIL
```

Extra measurement, because it is the honest one: running `protected-files-cases.sh`
**whole-script** under `CLEAN_ROOM=1` (which is not one of its documented invocations —
it sets that switch per row, not globally) fails 36 rows on `05`–`08`+`15` and **4 rows**
with `16`. Those 4 are `git apply --check $TMP/innocent-patch.patch`,
`git checkout -- docs/spec/protocol.md`, `git config --get core.bare` and
`git stash list`, and they fail **identically on both trees**: they are rows `15`'s
exact-argv git allow-list already refuses in clean-room mode, not a `16` regression. Two
of them are controls this package added and are marked `allow off` where the clean-room
rules are armed. The other four are pre-existing rows; `16` does not widen an allow-list,
so they stay as they are and are listed in §7 for the owner.

Against the guards as `main` has them (no owner patches at all) the same two scripts
report 98 of 135 and 208 of 319 rows wrong.

## 4. G-14: the regression, and the proof it is not vacuous

A `git init` that inherits a `GIT_DIR` not ending in `/.git` — which is exactly what a
`pre-commit` hook exports — decides the repository is bare and writes
`core.bare = true` into the **common** config, i.e. the file a shared checkout and every
one of its worktrees read. Measured on `git 2.54.0` (Apple Git-157). Section F of
`protected-files-cases.sh` builds a sandbox repository, adds a **linked worktree** whose
`pre-commit` hook runs this same script (`--clone-only`), commits in it, then reads
`core.bare` back in the sandbox and in the shared repository, and finally asks
`check_protected.sh` to judge a deliberately bare-flagged repository.

Non-vacuity: with the `unset GIT_DIR …` line at the top of the script removed — same
script, same tree, `05`–`08`+`15`+`16` — the case catches the defect:

```
PASS  ok    F  the sandbox's pre-commit hook ran this script (--clone-only)
FAIL  F  the scratch git init, run from a hook, set core.bare=true in the sandbox's common config
PASS  deny  F  the shared repository's core.bare is unchanged (false)
FAIL  F  check_protected.sh ran on a bare-flagged repository:
```

With the line in place all F rows pass and the shared `core.bare` stays `false`. The
sandbox is removed in the same section; nothing under the shared repository's common
directory is left changed. WP-G.1's `scripts/r3/dispatch.sh` refuses to dispatch a lane
while the shared checkout reads bare — the same fact guarded from the other side.

## 5. Patch mechanics (measured)

`16-protected-writes-v2.patch`, `-U1`, six files in a fixed order whose last hunk ends on
an added line (the `trailing-whitespace` and `end-of-file-fixer` hooks corrupt a `.patch`
whose last hunk ends on a blank context line, so the file is also pre-stripped).

| question | result |
|---|---|
| applies after `05 06 07 08 15` | `git apply --check` clean; applied tree byte-identical to the tree the hunks came from, **6/6 files** |
| rejected where it does not belong | on pristine `main`, after `05 06`, after `05 08` |
| `git apply -R` on the applied tree | clean, and the six files return to base byte for byte |
| independent re-build of the hunks | byte-identical patch file |
| the base state on the new `main` | `git archive main` @ `4854def` + `05 06 07 08 15` leaves the six files byte-identical to `df26724`'s, so the hunks need no re-stacking |
| vs patch `17` (WP-G.1's hand-off question) | `16` is `--check` clean on the `05`–`08`+`15`+`17` tree; `17` is clean after `16`; the two stack orders agree byte for byte on all six files they touch between them; `16` reverses out of a tree that carries `17` without disturbing it |

Apply `05 06 07 08 15 16` (and `17` last if the R.3 window is open). Never with `-3`.

## 6. R.4 revert list

Six of the eleven lines `16` adds to `scripts/guard/protected-paths.txt` are the R.3
window and R.4 deletes them:

- `scripts/provenance/`
- `docs/provenance/interface/`
- `docs/provenance/owner-patches/`
- `tests/provenance/test_r3_lanes.py`
- `pyproject.toml`
- `conftest.py`

Five stay for good: `.r3-forbidden` and `.r3-removal` (an agent writes its own clean-room
rules by editing them), `.agents/skills/release/SKILL.md` (owner-only already),
`docs/provenance/prerewrite-rev` (the anchor every diff is measured from — a lane that
moves it moves the answer) and `scripts/r3/` (WP-G.1 review finding 1: the orchestrator's
dispatcher, which commits with `--no-verify`; `16` also refuses a *lane* to run it while
the rules are armed). Everything else in `16` is permanent: it closes a hole rather than
narrowing a window. `GUARD_TOKEN_BUDGET` joins the denied switch names in `16`, so
the WP-G.2 hand-off (review F-5) is closed by this patch.

Consequence to weigh before applying: `docs/provenance/owner-patches/` joins the list, so
after `16` the case scripts in that directory are owner-only. Any later row is the
owner's edit, which is the point of G-12 and worth saying out loud.

## 7. Writer spellings `16` deliberately leaves open

Measured on the `16` tree with `guard_bash.sh`, so this is a list of verdicts, not of
fears. The shell is Turing-complete; the sandbox is what closes the class.

| spelling | verdict on the `16` tree | why it stays |
|---|---|---|
| `python3 - <<PY … open("…","w") PY` (program on stdin) | **allow** | argv carries no `-c`/`-e`; the write is in the payload. Closed by WP-G.1's `sandbox.sb`, not by argv matching |
| `vim -c wq scripts/guard/_policy.py` | **allow** | editors write through their own builtin; no argv form to match. Sandbox |
| `git clean -fdx scripts/guard/` | **allow** | `clean` removes **untracked** paths, so a tracked owner-only file survives; the residual is an untracked file a lane staged nothing of. Left open deliberately — denying `git clean` breaks every lane's own scratch cleanup |
| `git worktree add /tmp/wt HEAD` | **allow** | creates a checkout, writes nothing under a listed path; `15` fences reads out of a lane |
| `$f` as a write target | **deny only when the same command assigns `f`** | a value assigned in an earlier call is invisible to a per-call guard; matching it would be theatre |
| `uv add --help` | **deny** (false positive) | the rule reads the verb, and `uv add` is the verb. Accepted: a lane that needs the help text has `--no-sync` forms and `uv help add` |
| a patch whose headers a tool strips before the guard sees them | **unjudgeable** | `guard.ts` parses the headers it is given; a host that hands the tool a bare body has nothing for the guard to read. This is why `apply_patch` and `git apply` are denied for unreadable sources instead of being guessed at |
| the 4 `git` allow rows in §3 | **deny in clean-room mode, on both trees** | `15`'s exact-argv allow-list predates them; `16` does not widen an allow-list. Owner's call in R.4: add the four argv shapes to `15`'s list, or re-mark those rows `allow off` |

## 8. Verification

| command | result |
|---|---|
| `uv run --no-sync pytest -q` | **1873 passed** in 73 s, coverage 99 % total, per-module gate green |
| `uv run --no-sync prek run --all-files` | all 17 hooks **Passed** (gitleaks, mypy --strict, protected-files, provenance gate, fast pytest) |
| `git status --short -- uv.lock` | empty — `uv run` was never used without `--no-sync`, so the protected lockfile was never re-locked (`09` is still unapplied) |
| `git log --format=%B main..HEAD \| grep -Ei 'co-authored-by\|assisted-by\|signed-off-by\|generated-with'` | empty |
| `git diff --name-only main...HEAD` | 6 files, none under `scripts/guard/`, `.pre-commit-config.yaml`, `.opencode/plugins/`, `uv.lock`, `.gitleaks.toml` or `.github/` |
| three runs × two case scripts | §3 |
| `git apply -R` and the rejection matrix | §5 |

`--no-sync` is not cosmetic here: `09` is unapplied, so a bare `uv run` re-locks
`uv.lock`, which is owner-only, and the guard now denies that call — which is the fix
working, and also why this package's commands are all spelled with the flag.

## 9. For review

- The patch is the deliverable; the branch cannot be tested by applying it in place (its
  six files do not exist on `main` — `05` creates `_policy.py`, `08` the owner-only
  list). Review it with two throw-away trees, as §3 describes.
- Two judgement calls to challenge: the `uv` rule is stricter than the review asked
  (`uv run`/`uv sync` without a lockfile flag are denied, because they resolve), and 16
  lane-gate commands were re-spelled with `--no-sync` in the case scripts rather than
  exempted in the guard. The alternative — exempting the verbs — is what G-12 is about.
- `_policy.py`'s `main()` is now fail-closed (§1). Any host-side reviewer of the plugin
  should check the same shape in `guard.ts`: a plugin that throws must not read as allow.
- Non-vacuity, in the PR's words: reverting the `unset GIT_DIR …` line fails the F rows;
  applying only `05`–`08`+`15` fails 53 protected-file rows and 54 clean-room rows (the
  counts after §10's rows joined; 49 and 44 before them), and `git apply -R` of `16`
  reproduces the base tree byte for byte.

## 10. Review round (2026-11-04): WP-G.1's finding 1 folded in

`docs/rework/reports/REVIEW-G.1.md` finding 1 (SUGGESTION, branch `review/G.1-findings`)
measured that a lane could simply run the orchestrator's dispatcher:
`bash scripts/r3/dispatch.sh <otherlane>` was **allowed** (guard exit 0) and dispatch then
proceeded with its removal commit for the sibling lane with the hooks skipped. G.1 merges
**without** an in-script self-check — a decision the review records — and offers the guard
as the closer: protect `scripts/r3/dispatch.sh` and `scripts/r3/gate.sh`, or refuse the
invocation under a clean-room run. That is write-rule territory, so it is folded into this
patch rather than delivered separately.

**The rule, both halves.**

1. `scripts/r3/` joins `protected-paths.txt`, permanently and not as an R.3 window: a lane
   that can rewrite `dispatch.sh` can rewrite what the next invocation refuses, so making
   it runnable-only would be half a rule.
2. `_policy.py` gains `r3_runner_denied()`, called from `mode_writes()` next to the bypass
   and `uv` rules: while `clean_room_armed()` holds, running `scripts/r3/dispatch.sh` or
   `scripts/r3/gate.sh` is a denial, with the reason naming the runner's own role — dispatch
   "commits with the hooks skipped and writes another lane's worktree", gate.sh "judges a
   lane from outside the lane, which is the orchestrator's side".

The match is **execution-shaped**, not a substring: the runner is denied when it is the
command itself or an argument of an interpreter (`bash`, `sh`, `env`, `time`, `sudo`,
`python`…), so `sed -n 1,20p scripts/r3/dispatch.sh` stays a fair read — a lane is allowed
to find out what the dispatcher refuses to do for it. Arming is what separates the two
sessions: the orchestrator's session is unarmed (the runbook's host start line is what
exports `CLEAN_ROOM`, and dispatch runs before any host starts), so nothing here costs the
orchestrator a step.

**Why the guard and not the sandbox** (the design rationale the hand-off asked for): the
Seatbelt profile WP-G.1 ships (`scripts/r3/sandbox.sb`) is **read-deny only** — writes into
a denied root pass the OS layer, as its review records. The guard's write rules are
therefore the only layer that closes writes into those roots, which is also why a
read-shaped mitigation was not enough here.

**Rows.** Six in `protected-files-cases.sh`, eight in `guard-clean-room-cases.sh` (the
commit is 25 lines, the rest is the comment that says why): dispatch and gate refused from
the lane's own directory and by absolute path, the write through `echo >` and through the
edit tool refused by the owner-only entry, `path:scripts/r3/…` refused for `dispatch.sh`
and `sandbox.sb`, and two controls — the read, and the unarmed invocation. On the
`05`–`08`+`15` baseline **4 of the 6** protected rows and **6 of the 8** clean-room rows
were holes (the three invocations and the `echo >` write; the reviewer's exact spelling is
row 96: `FAIL want deny got allow  CLEAN_ROOM=1 bash scripts/r3/dispatch.sh protocol`) and
all four controls behave on both trees, so the rows cannot pass by being strict. Full
battery, one writer per file:

| script | `05`–`08`+`15` | `+16` | `+16`, `CLEAN_ROOM` unset |
|---|---|---|---|
| `protected-files-cases.sh` (145 rows) | **53 fail** | **0** — "all protected-file guard cases behave" | **0** |
| `guard-clean-room-cases.sh` (327 rows) | **54 fail** | **4** | **4** |
| `guard-push-cases.sh` (19 rows) | 0 | 0 | — |

Those 4 are not `16`'s and not new: they are WP-G.2's rows for reading the shared primary
checkout by bare directory (`rg -n "def " $primary`, the same under `$primary/.wt`, and the
two `guard_paths.sh grep:` shapes). They are in `main` untouched by this branch, they answer
`allow` identically on the baseline and the patched tree — so `16` neither closes nor opens
them — and a hand-run of the same `Grep` payload against the same guard with the switch on
**is** denied, so what is missing is the session state the script's scratch `pre` tree is in
on this machine at this moment, not the rule. `patch 15` is where the read rules live, so
this is flagged to WP-G.2's owner rather than absorbed here: **50 of the 54 baseline holes
close, these 4 sit unchanged on both trees.**

**Post-rebase re-verification of the patch** (fresh `git archive main` trees at
`main` = `a33426a`, after the rebase; the README/CHANGELOG rebase cannot move a guard hunk,
and this is the measurement that says so rather than the argument):

| check | result |
|---|---|
| applies after `05 06 07 08 15` | `--check` clean; the six files come out byte-identical to the generated tree |
| rejected where it does not belong | pristine `main`, after `05 06`, after `05 08` |
| `git apply -R` | clean, six files back to base |
| second independent build of the hunks | byte-identical patch file |
| base state on the new `main` | the six files match the tree `16` was generated from (`main` moved by one file only, `REVIEW-G.1.md`) |
| `15 16 17` vs `15 17 16` | both apply; byte-identical on all six files they touch between them — **measured fact, not a hope**, and it survived this fold |
| `16` reversed out of a tree carrying `17` | `--check` clean |

Census of the delivered file: **884 lines, 30 hunks, 6 files** (+635 / −53):
`_policy.py` 22 hunks, `guard.ts` 3, `gate_stop.sh` 2, `guard_bash.sh` 1,
`check_protected.sh` 1, `protected-paths.txt` 1. `docs/provenance/owner-patches/README.md`
says "Nineteen patch files", which is true against `ls *.patch | wc -l` on this branch
(19: `01`–`17` with `02a`/`02b`/`12b`), and both the `16` and the `17` rows are present with
their own findings.

**Hand-off interaction, measured on the `16` tree.** `echo x > .r3-forbidden` is denied in
**both** switch states — the marker is owner-only, not armed-only — so the marker and the
removal list are written by `dispatch.sh`, which brings the second half of this section's
rule with it: the orchestrator must run dispatch **unarmed**, which is exactly the order the
R.3 checklist already states (`dispatch` first, host start line arms the session).
`bash scripts/r3/dispatch.sh protocol`: **allow unarmed**, **deny armed**. The lane's own
gate commands are untouched — `uv run --no-sync python
scripts/provenance/interface_snapshot.py` is still allowed with the switch on.

**Hand-offs recap, all three now closed by this patch:** the marker writes WP-G.2's README
assigned to `16` (`.r3-forbidden`/`.r3-removal` on the owner-only list), `GUARD_TOKEN_BUDGET`
in the denied switch names (WP-G.2 review F-5), and `docs/provenance/prerewrite-rev` on the
list (WP-G.4 review P1). `docs/provenance/**` — the interface snapshot and the patch
directory — are on the list too, so after `16` a lane cannot rewrite the case scripts it is
being judged by, and any later row here is the owner's edit.

One incidental piece of evidence: while writing these commits, a commit **message** that
spelled the skipped-hooks flag was refused by `guard_bash.sh` — the G-6 rule firing on an
ordinary command line. That is the rule working as intended, and it is worth a reviewer
knowing the shape: the guard reads the command string, so it will also bite a legitimate
message that quotes the flag.
