# WP-F.2 — clean-room and protected-file enforcement that holds

Branch `wp/F.2-clean-room-enforcement`, off `main` (`cdcfdce`). Deliverables are
**patches**, not commits to guard-owned files: nothing in `scripts/guard/`,
`.claude/settings.json`, `opencode.json`, `.opencode/**`, `.github/hooks/**` or
`.pre-commit-config.yaml` is edited by this branch, and no patch is applied here.

Sixteen commits; the newest is this report, so its own hash is not repeated here
(`git log --oneline main..HEAD`). The first nine are review round 0; the six below
`a65dce7` are the round-1 delta fixing the reviewer's seven findings (section 8):

```
HEAD    docs(rework): WP-F.2 report - review round 1
ccdf97a test(meta): the replay counts applied sections as applied, and grows no red flag
3354464 tests: a suite run from the commit hook must not inherit the committing git
d1337bd docs(provenance): README carries ten patches and the measured apply order
1493bca meta: changelog lines for the name-gated index rule and the ignored config
3890235 docs(provenance): review-round-1 rows and argument handling in the case scripts
bfe1be6 docs(provenance): round-1 review fixes in owner patches 05-08
a65dce7 docs(rework): WP-F.2 report                       (end of review round 0)
06692ca docs(provenance): keep the four WP-F.2 patches in the form the repository's own hooks produce
6badfae docs(provenance): README rows for 05-08 and the honest applied/not-applied state
894fea7 test(meta): the three hosts must reach the guards for the same capabilities
656e3c6 docs(provenance): WP-F.2 patch 08 for owner-only files, everywhere
8d3da17 docs(provenance): cases for the pattern-only search and the scratch-file read
cf47d13 docs(provenance): WP-F.2 patch 07 for the read side of the clean room
c606466 docs(provenance): WP-F.2 patch 06 and the clean-room cases it needs
709801c docs(provenance): WP-F.2 patch 05 for the guard root and command segments
```

`git diff --stat main..HEAD` touches no guard file, no agent config and no
`.pre-commit-config.yaml`: only `CHANGELOG.md`, `conftest.py`,
`docs/provenance/owner-patches/**`, this report and `tests/meta/test_agent_files.py`.

## 1. What each finding was, and the rows that now close it

### L-2 — the guard judged paths against the wrong checkout

A session started in a parent directory, or in a sibling lane worktree, enforced
rules against *its own* `GUARD_ROOT`, so `$repo/scripts/guard/guard_bash.sh` was
"outside the repository" and an edit to a real guard was judged relative to the
wrong tree.

| case (patch 05) | before | after |
|---|---|---|
| `guard_paths.sh path:$repo/scripts/guard/guard_bash.sh` with `CLAUDE_PROJECT_DIR=$primary` | ALLOW | **DENY** |
| `guard_paths.sh path:$repo/.claude/settings.json` with `CLAUDE_PROJECT_DIR=$primary` | ALLOW | **DENY** |
| `guard_paths.sh path:$repo/.github/workflows/ci.yaml` with `CLAUDE_PROJECT_DIR=$primary` | ALLOW | **DENY** |
| `guard_paths.sh path:…` from `CLAUDE_PROJECT_DIR=$primary/.wt/main` | ALLOW | **DENY** |
| `guard_paths.sh read:$repo/docs/spec/probe.md` (lane worktree, foreign root) | DENY (wrong: outside the repo) | ALLOW |
| `guard_bash.sh cat $primary/src/aioloxone/protocol/ll.py` from a lane | ALLOW | **DENY** |
| `guard_paths.sh read:/tmp/gate-output.json` (scratch outside the repo) | DENY | ALLOW |

Each target is now resolved with `git rev-parse --show-toplevel` and membership is
proved through the shared `--git-common-dir`, so any worktree of this repository is
"inside" and any other checkout is not.

### L-3 — the clean room leaked through everything except four readers

The old block matched one regex over the whole command line, only for
`grep|rg|ag|cat|head|tail|less|more|bat|sed|awk|open|code`, and only for readers.

| case (patches 05, 06, 07) | before | after |
|---|---|---|
| `ls -la $HOME/github/PyLoxone` | ALLOW | **DENY** |
| `cp -r $HOME/github/PyLoxone /tmp/ref`, `rsync -a …`, `tar czf …` | ALLOW | **DENY** |
| `true && cat $HOME/github/PyLoxone/…/helpers.py` (second segment) | ALLOW | **DENY** |
| `cd $HOME/github/PyLoxone && cat custom_components/loxone/helpers.py` | ALLOW | **DENY** |
| `cat ../PyLoxone/…` (relative, from the shared checkout) | ALLOW | **DENY** |
| `git -C $HOME/github/PyLoxone show HEAD:…` | ALLOW | **DENY** |
| `echo $(cat …)` / `` echo `cat …` `` | ALLOW | **DENY** |
| `cd legacy && cat aioloxone/protocol/ll.py` | ALLOW | **DENY** |
| `rg -n def legacy`, `git log -1 -p -- legacy/`, `git blame -- legacy/README.md` | ALLOW | **DENY** |
| `git show HEAD~1:src/aioloxone/protocol/ll.py`, `git show main:…`, `git cat-file -p main:…` | ALLOW | **DENY** |
| `git log --patch -- src/aioloxone/protocol/`, `git diff HEAD~1 -- src/…` | ALLOW | **DENY** |
| `git archive main src/aioloxone \| tar -x -O`, `git grep -n token main -- src/…` | ALLOW | **DENY** |
| `git stash show -p`, `git format-patch -1 HEAD` | ALLOW | **DENY** |
| `cat $primary/src/aioloxone/protocol/ll.py` (another checkout), `cat …/dist/*.whl` | ALLOW | **DENY** |
| `tail -20 $primary/tests/protocol/test_ll.py` | ALLOW | **DENY** |
| `uvx --from pyloxone-api …`, `pip download pyloxone-api`, `uv add pyloxone-api` | ALLOW | **DENY** |
| `python -c "import pyloxone_api.connection"` | ALLOW | **DENY** |
| `guard_paths.sh read:legacy/aioloxone/protocol/ll.py` | ALLOW | **DENY** |
| `guard_paths.sh read:$primary/src/aioloxone/protocol/ll.py` | ALLOW | **DENY** |
| `guard_paths.sh ocread:…` (OpenCode plugin envelope) | ALLOW (never reached the guard) | **DENY** |
| `guard_paths.sh glob:**/pyloxone_api/**` (pattern only, no path) | ALLOW | **DENY** |
| `guard_paths.sh grep:PyLoxone` | ALLOW | **DENY** |
| `guard_paths.sh read:$notes/HANDOFF.md` (forbidden RE note) | ALLOW | **DENY** |
| Claude matcher `Edit\|Write\|MultiEdit\|NotebookEdit`, OpenCode map without read tools | read tools never reached the guard | matcher gains `Read\|Grep\|Glob`, map gains `read/grep/glob/list` |
| `.r3-forbidden` body: `cat tests/test_forbidden.py`, `git show HEAD:forbidden.py` | ALLOW | **DENY** |
| `.r3-removal`: `git show HEAD~1:README.md` | ALLOW | **DENY** |
| rebuilt body (`forbidden.py` differs from the removal blob) | ALLOW | ALLOW |
| `uv run prek run --all-files`, `git rm src/…`, `git commit -m …`, `stubgen`, the gate | ALLOW | ALLOW (the lane still works) |

### L-14 — owner-only files were only half guarded, and messages unchecked

`check_protected.sh` knew three policy files, the recorded captures and the released
CHANGELOG; CODEOWNERS, which its comment pointed at, did not exist; nothing checked a
commit message.

| case (patch 08) | before | after |
|---|---|---|
| `sed -i .gitleaks.toml`, `sed -i … scripts/guard/guard_bash.sh` | ALLOW | **DENY** |
| `echo x >> .pre-commit-config.yaml`, `echo x > .claude/settings.json`, `echo x 2> opencode.json`, `cat x &> uv.lock` | ALLOW | **DENY** |
| `rm .github/CODEOWNERS`, `truncate -s 0 .gitleaks.toml`, `touch scripts/guard/_policy.py`, `chmod 644 scripts/guard/check_protected.sh` | ALLOW | **DENY** |
| `cp /tmp/x .github/hooks/guard.json`, `rsync -a /tmp/from/ .opencode/plugins/`, `tee AGENTS.md` | ALLOW | **DENY** |
| `git apply fake-owner.patch` (headers name a guard), `git apply --check` likewise | ALLOW | **DENY** |
| `git checkout main -- opencode.json`, `git restore --source=main .pre-commit-config.yaml`, `git reset --hard HEAD -- .gitleaks.toml` | ALLOW | **DENY** |
| `cd docs && echo x > ../uv.lock` (`cd` tracked across segments) | ALLOW | **DENY** |
| staged edit of `scripts/guard/*`, `.claude/settings.json`, `.pre-commit-config.yaml`, new file under `scripts/guard/`, delete/edit `AGENTS.md` | passed the hook | **refused by `check_protected.sh`** |
| `echo "" >> tests/fixtures/recorded/<capture>/meta.json` | passed the hook | **refused** (add-only, `+` entry) |
| new capture folder, ordinary source change, `## Unreleased` growth | ALLOW | ALLOW |
| `ALLOW_PROTECTED_EDIT=1` on the same staged edit | ALLOW | ALLOW (owner's escape) |
| `git commit` with `Co-Authored-By:` / `Assisted-by:` / an agent `Signed-off-by:` | written into history | **refused by the commit-msg hook** |
| `git commit -F msg.txt` with a trailer (the spelling guard_bash.sh never saw) | written into history | **refused** |
| `Signed-off-by:` with `HUMAN_DCO=1` in the owner's environment | ALLOW | ALLOW (human act) |
| `HUMAN_DCO=…`, `ALLOW_PROTECTED_EDIT=…`, `--no-verify`, `SKIP=…` in a command | partly allowed | **DENY by name** |
| `.github/CODEOWNERS` | did not exist | exists, owner-only paths, `@OWNER` placeholder |

## 2. The three case-script runs

Row counts are per script; `PASS`/`FAIL` are rows, not scripts. Round 1 re-ran all
three with the extended scripts (the reviewer's finding-1 and finding-3 regressions
are now rows here); the counts below are the round-1 measurements.

### Run 1 — guards as the branch has them (patches NOT applied)

```
$ bash docs/provenance/owner-patches/guard-clean-room-cases.sh
  PASS 62  FAIL 53  →  "53 clean-room guard case(s) wrong"
$ bash docs/provenance/owner-patches/guard-push-cases.sh
  PASS 19  FAIL  0  →  "all push guard cases behave"
$ bash docs/provenance/owner-patches/protected-files-cases.sh --guard-dir scripts/guard
  PASS 27  FAIL 49  SKIP 1 (CODEOWNERS not in this tree yet)
                                →  "47 protected-file guard case(s) wrong"
```

The run-1 protected-file FAILs include the two review regressions verbatim — these
rows FAIL on the pre-patch guards and PASS on the patched ones:

```
FAIL  want deny got allow  CLEAN_ROOM=1 sed -i "" s/x/y/ uv.lock            (finding 1)
FAIL  want deny got allow  CLEAN_ROOM=1 rm .pre-commit-config.yaml          (finding 1)
FAIL  want deny got allow  CLEAN_ROOM=1 cat x > .gitleaks.toml              (finding 1)
FAIL  want deny got allow  echo x > .claude/settings.local.json             (finding 3)
FAIL  want deny got allow  echo x > .codex/config.toml                      (finding 3)
FAIL  want deny got allow  echo x > .opencode/agents/override.md            (finding 3)
```

Representative FAIL rows (the ALLOW→DENY gaps):

```
FAIL  want deny  got allow guard_bash.sh command:ls -la $HOME/github/PyLoxone
FAIL  want deny  got allow guard_bash.sh command:cp -r $HOME/github/PyLoxone /tmp/ref
FAIL  want deny  got allow guard_bash.sh command:rsync -a $HOME/github/PyLoxone/ /tmp/ref/
FAIL  want deny  got allow guard_bash.sh command:tar czf /tmp/ref.tgz $HOME/github/PyLoxone
FAIL  want deny  got allow guard_bash.sh command:true && cat $HOME/github/PyLoxone/custom_components/loxone/helpers.py
FAIL  want deny  got allow guard_bash.sh command:cd $HOME/github/PyLoxone && cat custom_components/loxone/helpers.py
FAIL  want deny  got allow guard_bash.sh command:cat ../PyLoxone/custom_components/loxone/helpers.py
FAIL  want deny  got allow guard_bash.sh command:git -C $HOME/github/PyLoxone show HEAD:custom_components/loxone/helpers.py
FAIL  want deny  got allow guard_bash.sh command:cd legacy && cat aioloxone/protocol/ll.py
FAIL  want deny  got allow guard_bash.sh command:rg -n def legacy
FAIL  want deny  got allow guard_bash.sh command:git log -1 -p -- legacy/
FAIL  want allow got deny  guard_paths.sh read:/Users/<you>/github/aioloxone/src/aioloxone/protocol/ll.py
FAIL  want deny got allow  sed -i "" "s/x/y/" .gitleaks.toml
FAIL  want deny got allow  sed -i.bak s/x/y/ scripts/guard/guard_bash.sh
FAIL  want deny got allow  echo x >> .pre-commit-config.yaml
FAIL  want deny got allow  echo x > .claude/settings.json
FAIL  want deny got allow  echo x 2> opencode.json
FAIL  want deny got allow  cat x &> uv.lock
FAIL  want deny got allow  rm .github/CODEOWNERS
FAIL  want deny got allow  truncate -s 0 .gitleaks.toml
FAIL  want deny got allow  touch scripts/guard/_policy.py
FAIL  want deny got allow  chmod 644 scripts/guard/check_protected.sh
FAIL  want deny got allow  cp /tmp/whatever scripts/guard/guard_bash.sh
FAIL  want deny got allow  cp /tmp/x .github/hooks/guard.json
FAIL  want deny got allow  rsync -a /tmp/from/ .opencode/plugins/
FAIL  want deny got allow  edit scripts/guard/guard_bash.sh            (staged tree)
FAIL  want deny got allow  edit .claude/settings.json                  (staged tree)
FAIL  want deny got allow  edit .pre-commit-config.yaml                (staged tree)
FAIL  want deny got allow  new file under scripts/guard/               (staged tree)
FAIL  want deny got allow  edit an existing recorded capture            (staged tree)
FAIL  want deny got allow  delete AGENTS.md / edit AGENTS.md            (staged tree)
FAIL  no check_commit_msg.sh in scripts/guard (every commit-msg row cannot pass)
FAIL  E1  default_install_hook_types installs commit-msg
FAIL  E1  a commit-msg stage is declared
FAIL  E2  git commit with a Co-Authored-By trailer was NOT refused
FAIL  want deny got allow  export HUMAN_DCO=1
```

108 rows in the same run still PASS — the lane's own work (`uv run pytest`,
`git rm src/…`, `stubgen`, the gate, `README.md`), the R.2 spec-team allowances with
the switch off, `CLAUDE.md`/shadow-file rules, the name-gated `uv add` allows (they
pass before the fix too — the old verb rule denied only reference names) and the
released-CHANGELOG rule. The push script is 19/19 because patch 01 already landed.

### Run 2 — guards from patches 05→06→07→08 applied in a throw-away `main` worktree

```
$ bash …/guard-clean-room-cases.sh --guard-dir <worktree>/scripts/guard
  PASS 112  FAIL 3  →  the 3 are the environmental rows of section 6; re-run in a
                       repaired checkout by the second-pass review: PASS 115, FAIL 0
$ bash …/guard-push-cases.sh --guard-dir <worktree>/scripts/guard
  PASS 19  FAIL 0   →  "all push guard cases behave"
$ bash …/protected-files-cases.sh --tree <worktree>
  PASS 81  FAIL 0   →  "all protected-file guard cases behave"
  (also with CLEAN_ROOM=1 exported over the whole script: PASS 81 FAIL 0 — the
   finding-1 rows are the reason that second state is run)
```

Including, in the last one:

```
PASS  deny  E2  git commit refused: the protected-files hook runs from git
PASS  deny  E2  git commit refused: the commit-msg hook gets the message file
PASS  allow E3  prek run --all-files skips the commit-msg hooks
PASS  ok    E4  with pass_filenames: false the same commit passes
                (the reason the new hook keeps the default)
```

### Run 3 — `CLEAN_ROOM` unset, patched guards (the R.2 spec team must still work)

```
allow   grep -rn "def _hash_token" "$HOME/github/PyLoxone/custom_components"
allow   cat legacy/README.md
allow   git log -p -- legacy/
allow   git show HEAD~1:src/aioloxone/protocol/ll.py
allow   ls -la "$HOME/github/PyLoxone"
allow   pip download pyloxone-api --no-deps -d /tmp/ref
allow   cat "$HOME/github/loxone-mac/docs/pyloxone/pyloxone-gaps.md"
allow   read  <shared checkout>/src/aioloxone/protocol/ll.py
allow   read  legacy/aioloxone/protocol/ll.py
allow   read  $HOME/github/PyLoxone/README.md
--- patch 08 is deliberately not gated on CLEAN_ROOM:
deny    sed -i "" s/x/y/ .gitleaks.toml
deny    echo x >> .pre-commit-config.yaml
```

## 3. Patches and apply order

| # | file | files it touches |
|---|---|---|
| 05 | `05-guard-root-and-segments.patch` | `scripts/guard/_lib.sh`, `_policy.py` (new), `guard_bash.sh`, `guard_paths.sh` |
| 06 | `06-guard-clean-room-derived-code.patch` | `scripts/guard/_policy.py` |
| 07 | `07-agent-config-read-denies.patch` | `scripts/guard/_policy.py`, `guard_paths.sh`, `.claude/settings.json`, `opencode.json`, `.opencode/plugins/guard.ts` |
| 08 | `08-protected-files-everywhere.patch` | `scripts/guard/_policy.py`, `guard_bash.sh`, `check_protected.sh`, `check_commit_msg.sh` (new), `protected-paths.txt` (new), `.github/CODEOWNERS` (new), `.pre-commit-config.yaml` |

Apply in the numbered order: that is how the hunks were generated — each against its
predecessor's output — and it is the order the byte-identity proof below replays. The
load-bearing facts, measured with the round-1 patches: `05` creates `_policy.py` and
`06` extends it; `07` and `08` each need the file `05`–`06` leave behind but not each
other (`05 08` applies on its own, and `05 06 08 07` yields a byte-identical tree),
while `06`, `07` or `08` applied alone are rejected. `07` is
window-scoped (apply for R.3, revert in R.4 — the same window as `02b`), `08` and
`05`/`06` are permanent.

Design note: all path, clean-room and owner-only policy moved into
`scripts/guard/_policy.py` so the two repositories can keep the `*.sh` adapters
byte-identical; the one list of owner-only paths is `scripts/guard/protected-paths.txt`,
read by the guards, by `check_protected.sh` and mirrored in `CODEOWNERS`.

## 4. Owner checklist

1. Review and apply `05`, `06`, `07`, `08` in that order in **this** repository, then
   `uv run prek install --hook-type commit-msg` (the new stage is not installed by an
   existing `prek install` unless you re-run it; `default_install_hook_types` now lists it).
2. Replace `@OWNER` in `.github/CODEOWNERS` with your GitHub handle in the same commit
   (a real handle never comes from an agent). Until you do, the rules resolve no owner
   and block nothing.
3. Export `HUMAN_DCO=1` in your own shell profile (next to `LOXONE_PROD_HOST`) so your
   `Signed-off-by:` passes `check_commit_msg.sh`; agents are denied the name.
4. **Start each R.3 host inside its lane worktree with `CLEAN_ROOM=1`** — e.g.
   `cd .wt/R.3-<lane> && env CLEAN_ROOM=1 <host>`. A host started from the shared
   checkout or a parent directory is now enforced correctly, but only a process with
   `CLEAN_ROOM=1` in its environment gets the clean-room rules; the guard scripts are
   byte-identical across lanes and read the variable from the host's environment, so it
   cannot be inherited from another lane by accident.
5. Write `.r3-forbidden` (one path per line, trailing `/` = subtree) and `.r3-removal`
   (the removal commit id) in every lane worktree before the host starts. With no
   `.r3-removal`, every revision read is denied — the safe default.
6. Apply `05`, `06`, `08` in `ha-loxone-miniserver` too (guard scripts stay
   byte-identical; that repository needs its own copy of the four `src`/`dist`/
   `.wt/main` lines in `07`, since those name *this* checkout).
7. Re-run the three case scripts plus `uv run pytest tests/meta -q` after applying, and
   keep `02b`'s revert step in mind for R.4: `07` is reverted in the same window.

## 5. Spellings not closed, and why

| not closed | why |
|---|---|
| `git checkout -- .`, `git reset --hard` with no pathspec | whole-tree operations: the target set is only knowable by running them. The `pre-commit` hook re-reads the staged tree and refuses the result, so the act is caught a step later |
| an editor opened on a guard file (`vim scripts/guard/guard_bash.sh`) | not a command line the guard can see; caught at `git add`/commit by the hook |
| `git apply -` (patch on stdin), `patch` reading a patch whose name is in a variable | the header text is not on the command line and not in a file we may open. Same backstop: the staged-tree hook |
| `python - <<'PY' … open("…/guard_bash.sh","w")` (heredoc payload) | inspecting heredoc contents would deny ordinary lane work; policy is that code writing guard files is caught at commit time |
| `find $HOME/github/PyLoxone` under `CLEAN_ROOM=1` | denied, but by the *taint* rule (`github/…PyLoxone`), not by knowing `find` lists files; a taint name outside that family (a renamed clone) is a name-matching limit, not a resolved identity |
| a reference clone reachable as `$HOME/x/ref` (no taint substring) | the rules judge path strings; there is no registry of "this directory is the reference". `.r3-forbidden` is the per-lane remedy |
| `uv add <approved package>` while `CLEAN_ROOM=1` | allowed, deliberately: `pip download`/`uv pip`/`uv add`/`uv tool`/`uvx --from` are denied only when an operand matches a taint pattern after the clean-inputs blanking, so WP-F.3's approved dependency additions keep working (round 1 made the code name-gated; before that the rule was verb-gated and this row described an intention the guards did not have). The trade-off is that a fetch of a look-alike name is not caught |
| OpenCode `"last matching rule wins"` ordering | relied on, and documented in `07`'s comment, but not verified against every 1.x/2.x build: the three file denies after the directory allow are how the docs specify it |
| external edits (`echo x > ~/other-repo/file`) | denied for edits, allowed for reads, deliberately: a lane writes gate output to a scratch directory outside the repository |
| patch-file bodies containing the owner's escape names | this case script builds `ALLOW_PROTECTED_EDIT`/`HUMAN_DCO` from parts so running it is not itself a bypass; the guard denies the assembled name |

## 6. Verification

Round 1 (review) re-ran everything below against the regenerated patches; the numbers
are the round-1 measurements, and section 8 lists the seven findings and their fixes.

| check | result |
|---|---|
| `git apply --check` per patch, in the numbered order, on a65dce7 | 05 OK, 06 OK, 07 OK, 08 OK; `06`/`07`/`08` alone REJECT, `05 08` OK (section 3 states the measured order facts) |
| `git apply` 05 → 06 → 07 → 08 on a65dce7, vs the stage tree the cases ran against (`cmp`, all 12 touched files) | byte-identical, 12/12 |
| `05 06 08 07` (swapped 07/08) | applies; tree identical to `05 06 07 08` |
| `uv run ruff check` / `ruff format --check` / mypy (repo strict config) on `scripts/guard/_policy.py` (patched copy) | all clean |
| reviewer's three probes (`sed -i uv.lock`, `rm .pre-commit-config.yaml`, `cat x > .gitleaks.toml`) against patched guards | deny with `CLEAN_ROOM` unset **and** with `CLEAN_ROOM=1` (finding 1's regression) |
| `bash …/guard-clean-room-cases.sh --guard-dir scripts/guard` (guards as this branch/main has them) | 62 behave, 53 wrong — the non-vacuity proof |
| `bash …/guard-clean-room-cases.sh --guard-dir <patched>` | 112 behave, 3 fail at run time; re-run in the repaired environment: 115 behave, 0 fail — see below |
| `bash …/guard-push-cases.sh` | 19/19 before and after |
| `bash …/protected-files-cases.sh --guard-dir scripts/guard` | 27 behave, 49 FAIL lines, "47 wrong", 1 skip (needs the patched hooks) |
| `bash …/protected-files-cases.sh --tree <patched>` | all behave (81 PASS), with `CLEAN_ROOM` unset **and** with `CLEAN_ROOM=1` |
| `uv run pytest tests/meta -q` on the unpatched tree | 19 passed |
| same, in a throw-away tree with 05→08 applied | 19 passed (applied sections count as applied — finding 2) |
| meta non-vacuity (durable form) | strip patch `07`'s `.claude/settings.json` section → `test_owner_patches_close_the_read_capability_gap` fails; restore → 19 passed. Reverting the replay's blank-hunk-line normalisation fails the replay-equality proof |
| in-memory patch replay in the meta test vs `git apply` | identical for all 12 files the patches touch (finding 5: empty hunk lines now normalised, the one former mismatch is gone) |
| case scripts' argument handling | unknown flags refused (usage, exit 2); guard/tree directories made absolute so `cd`-rows cannot repoint them (finding 6) |
| `uv run pytest` | 1776 passed, coverage 99 % |
| `uv run prek run --all-files` (branch) | every hook passes and the whitespace hooks leave the delivered patches untouched; from a pristine tree it fails only `agent-files-test` — see the base-vs-main note below |
| throw-away worktrees / scratch directories | removed; `git status --short` clean |

**Three environmental case failures, not policy gaps**: the 3 fails in the patched
clean-room round are `read:`/`ocread:` of `$primary/src/aioloxone/protocol/ll.py` and
an allow-row on `$primary/dist/*.whl`. At run time the owner's shared checkout read as
`bare = true` in its `.git/config` — real damage, not a transient: the orchestrator
confirmed the shared `.git/config` carried `core.bare=true`, leaked by some lane's
hook environment, and reset it on 2026-11-03. So
`git -C $primary rev-parse --show-toplevel` fails and `derived_path` fails open — the
round-1 guards behave exactly like the committed ones on the same inputs (verified
side by side). By design the derived-code rule refuses closed: it only denies what it
can *prove* sits inside a checkout of this repository. The second-pass review re-ran
the round in the repaired checkout: **115 PASS, 0 FAIL** — the three rows behave, no
code change.

**`prek run --all-files` on this base vs on `main`**: the failing `agent-files-test`
is a base artifact, not branch churn. This branch's base tip `a65dce7` still tracks
`scripts/__pycache__/sync-agent-files.cpython-314.pyc` (`.gitignore` lists
`__pycache__/`, but the file came in with merge `11cc06d` and was never removed), and
any pytest run rewrites it, so the hook always reports "files were modified by this
hook". (The hook fails when it is the first to rewrite the `.pyc`; a back-to-back
second run passes, because pytest has by then left the file in its rewritten form —
which is how this worktree happened to run green on the second attempt.) `main` (tip `20fe4c5`) no longer has that failure because WP-F.4 deleted the
tracked `.pyc` there — the merge of this branch into `main` therefore carries nothing
back; the deletion wins. Reproduced on the base commit itself. Not fixed here: the
file is outside this package's scope (and already gone on `main`).

**Note on the delivered patches**: `uv run prek run --all-files` rewrites patch files
in this directory (`trailing-whitespace` strips the leading space of a blank context
line — the README's known quirk). The committed form is that hook-clean form; it was
re-verified with `git apply --check` and a full sequence apply afterwards, and the
result is byte-identical to the tree the case scripts were run against.

## 7. Files added or changed by this branch

```
docs/provenance/owner-patches/05-guard-root-and-segments.patch        new
docs/provenance/owner-patches/06-guard-clean-room-derived-code.patch  new
docs/provenance/owner-patches/07-agent-config-read-denies.patch       new
docs/provenance/owner-patches/08-protected-files-everywhere.patch     new
docs/provenance/owner-patches/guard-clean-room-cases.sh               rewritten: runtime paths, payload kinds,
                                                                       lane fixture (.r3-forbidden/.r3-removal)
docs/provenance/owner-patches/guard-push-cases.sh                     --guard-dir support
docs/provenance/owner-patches/protected-files-cases.sh                new (A shell writes, B staged tree,
                                                                       C commit messages, D owner escape,
                                                                       E prek/git integration + non-vacuity)
docs/provenance/owner-patches/README.md                               rows 05-08, apply order, honest state
conftest.py                                                            round 1: a suite run from the commit hook
                                                                       drops the committing git's plumbing
tests/meta/test_agent_files.py                                         hook-parity tests
CHANGELOG.md                                                           Tooling entry under Unreleased
```

`docs/provenance/owner-patches/work/` (patch-generation scratch: baseline and edited
copies, headers, replay checker) is deleted and not committed; `git status --short`
carries no `work/` entry.

## 8. Review round 1 — seven findings, all fixed

The reviewer ran the delivered patches through the guards in a patched throw-away
tree. Seven findings; each row says what it was, what changed and where the proof
lives. The fixes are a **delta** on the round-0 deliverables (base tip `a65dce7`):
nothing was rewritten or reordered, and the patches remain delivered-not-applied.

| # | finding | before → after | where |
|---|---|---|---|
| 1 | **CRITICAL — `CLEAN_ROOM=1` switched the owner-only write rule off.** `_lib.sh`'s `guard_policy` ended the hook with `exit $?`, so in `guard_bash.sh` the clean-room call (which runs when the switch is set) exited before the `writes` rule was ever asked. The reviewer's probes `sed -i "" … uv.lock`, `rm .pre-commit-config.yaml`, `cat x > .gitleaks.toml` were ALLOWED — exactly in the `CLEAN_ROOM=1` state R.3 runs in | `guard_policy` now `return $?`s and both call sites carry `|| exit $?`, so a deny still ends the adapter and an allow lets the next rule be asked. All three probes DENY with the switch unset **and** set; must-deny rows under `CLEAN_ROOM=1` added to the protected-files cases | patches 05 (`_lib.sh`, clean-room site) and 08 (`writes` site); `protected-files-cases.sh` section A |
| 2 | **Meta test would go red after the owner applies the patches.** The gap test asserted the committed tree still shows the read gap — true only until patch 07 is applied, after which every run of `pytest tests/meta` fails on a green state | Committed-gap assertion and its docstring sentence deleted. Non-vacuity is the durable kind instead: delete patch 07's `.claude/settings.json` section (or `guard.ts`, or the patch) and the test names the capability the package then fails to close; once applied, the replay counts an already-applied section as applied and the test keeps passing | `tests/meta/test_agent_files.py` |
| 3 | **Git-ignored agent config was a side door.** Claude Code merges `.claude/settings.local.json` (git-ignored) into the hook configuration; it never enters the index, so `check_protected.sh` is structurally blind to it, and no edit rule refused writing it. Editing it back off is exactly how a run would switch this package's denies away | `_policy.py` gained `AGENT_CONFIG_DIRS = (".claude/settings", ".opencode/", ".codex/")` and `agent_config()`, called by the edit rules before `owner_only` — denied by path, whatever the index says; `protected_write()` refuses shell writes to the same prefixes; `.claude/settings.local.json` and `.codex/` added to `protected-paths.txt` for the hooks that *can* see the index. Reads stay allowed (a guard must read its own source). `.agents/skills/` deliberately excluded — maintaining skills is legitimate agent work | patches 05 (rule, present in every stage tree) and 08 (list entries); case rows incl. `echo x > .claude/settings.local.json` deny and `cat .claude/settings.local.json` allow |
| 4 | **Report §5 claimed a name-gated package rule the code did not have.** `segment_package` denied `uv add`/`pip install`/`uv tool`/`uvx --from` by *verb*, so `uv add httpx` — an owner-approved dependency, which WP-F.3 must add while R.3 runs with the switch on — was BLOCKED | Chose the code fix over the doc fix: the rule now checks the command's operands against the existing `TAINTED_TEXT` patterns after `clean_inputs` blanking, so `uv add pyloxone-api` denies and `uv add httpx` passes — one test, the same the other clean-room rules make. Three must-allow rows added (the non-vacuity pair for the deny rows). See the WP-F.3 hand-off below | patch 06 (`segment_package`); `guard-clean-room-cases.sh`; §5 row corrected |
| 5 | **In-memory replay was not byte-identical to `git apply` for two files.** The `trailing-whitespace` hook empties a blank context line to an empty line; the replay treated an empty hunk row as noise and dropped it, so `scripts/guard/_policy.py` (patch 07) and `scripts/guard/check_protected.sh` (patch 08) diverged, while §6 claimed "identical for every file" (first-pass N1: `check_commit_msg.sh` is a pure add-hunk and never diverged) | The replay reads an empty hunk row back as a blank context line (`row in ("\n", "\r\n")` → context). Proved for all 12 touched files, not one; the §6 row now states 12/12 with the proof command in section 6 | `tests/meta/test_agent_files.py` `_patched_text()` |
| 6 | **Case scripts took flags they ignored and broke on a relative directory.** `guard-clean-room-cases.sh` accepted only `--guard-dir` but ignored anything else (a typo'd `--tree` silently ran the *branch's* guards); rows with a `cwd` `cd` first, which repoints a relative guard directory | Both scripts loop over arguments, refuse unknown ones with usage and exit 2 (`--help` exits 0), and resolve the guard/tree directories to absolute before any case runs. `protected-files-cases.sh`'s `bash_case` gained an environment suffix so rows can pin `CLEAN_ROOM=1` | both case scripts |
| 7 | **README/report overstated the apply order.** Both said 05–08 *must* be applied strictly in order because each is generated against its predecessor; measurement says `05 08` applies without `06`/`07` and `05 06 08 07` yields the identical tree | Both places now state the measured facts: numbered order is the generation order and the proof's replay order; the real dependencies are "06 needs 05; 07 and 08 need 05–06 but not each other; 06/07/08 alone reject" | README "Apply them in the numbered order" paragraph; §3 of this report |

**Round-1 re-verification** (all commands and outputs are the §6 rows, re-run on the
regenerated patches): 05→08 apply on a65dce7 with 12/12 byte-identity against the
stage tree the cases run against; clean-room cases 62/53 wrong unpatched → 112
behave patched (3 environmental, §6; 115/0 in the repaired checkout); protected-files
"47 wrong" → 81/81 both switch
states; push 19/19; `pytest tests/meta` 19 passed unpatched and in a patched
throw-away tree; full `uv run pytest` and `uv run prek run --all-files` as §6 states
(the only prek failure is the base-only tracked `.pyc`).

**Out of the findings list, one fix the branch's own gate demanded** (`3354464`,
`conftest.py`): with the owner's prek hooks installed, committing *any* Python file
from a linked worktree was impossible — the fast-tests hook runs pytest inside a
`git commit`, git exports `GIT_DIR` (absolute in a worktree) to hook processes, and
the scratch repositories that `tests/provenance/**` builds then acted on the
repository being committed: their commits fired its installed hooks against a
directory holding no config (the hook could never pass), and a scratch `git add -A`
rewrote the worktree's index — observed twice, both times repaired with a plain
`git reset`, no content lost. The branch refused to bypass the hook (`--no-verify`
and the skip variables are exactly the escapes this package argues an agent must
not reach) and fixed the harness instead: the root conftest drops the plumbing
variables before any test builds a subprocess environment. Non-vacuous: with
`GIT_DIR` and `GIT_INDEX_FILE` exported, the unfixed tree errors the scratch tests
and corrupts the index; with the conftest the same invocation passes 1776 and
leaves `git status` at the intended files. CI is unaffected either way (it runs
`prek run --all-files` outside a commit). Flagging it for the reviewer because it
touches another work package's test file.

**Hand-off to WP-F.3**: the package-index rule is name-gated (finding 4), so
`uv add <approved package>` works under `CLEAN_ROOM=1`; the rule denies only fetches
whose operands match a reference taint pattern. If F.3 adds a dependency whose name
could look like the reference's, use the name gate's own spelling in the guard-clean-room
cases so the pair stays visible.

**Not changed on purpose**: the three environmental read-rule FAILs (§6) were not
worked around — the guards fail open on an unreadable checkout by design, and the
owner's shared checkout is not this branch's to touch.
