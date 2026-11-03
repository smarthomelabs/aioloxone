# WP-F.2 — clean-room and protected-file enforcement that holds

Branch `wp/F.2-clean-room-enforcement`, off `main` (`cdcfdce`). Deliverables are
**patches**, not commits to guard-owned files: nothing in `scripts/guard/`,
`.claude/settings.json`, `opencode.json`, `.opencode/**`, `.github/hooks/**` or
`.pre-commit-config.yaml` is edited by this branch, and no patch is applied here.

Nine commits; the newest is this report, so its own hash is not repeated here
(`git log --oneline main..HEAD`):

```
HEAD    docs(rework): WP-F.2 report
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
`.pre-commit-config.yaml`: only `CHANGELOG.md`, `docs/provenance/owner-patches/**`,
this report and `tests/meta/test_agent_files.py`.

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

Row counts are per script; `PASS`/`FAIL` are rows, not scripts.

### Run 1 — guards as the branch has them (patches NOT applied)

```
$ bash docs/provenance/owner-patches/guard-clean-room-cases.sh
  PASS 59  FAIL 53  →  "53 clean-room guard case(s) wrong"
$ bash docs/provenance/owner-patches/guard-push-cases.sh
  PASS 19  FAIL  0  →  "all push guard cases behave"
$ bash docs/provenance/owner-patches/protected-files-cases.sh
  PASS 25  FAIL 40  SKIP 1 (CODEOWNERS not in this tree yet)
                                →  "38 protected-file guard case(s) wrong"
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

103 rows in the same run still PASS — the lane's own work (`uv run pytest`,
`git rm src/…`, `stubgen`, the gate, `README.md`), the R.2 spec-team allowances with
the switch off, `CLAUDE.md`/shadow-file rules and the released-CHANGELOG rule. The
push script is 19/19 because patch 01 already landed.

### Run 2 — guards from patches 05→06→07→08 applied in a throw-away `main` worktree

```
$ bash …/guard-clean-room-cases.sh --guard-dir <worktree>/scripts/guard
  PASS 112  FAIL 0  →  "all clean-room guard cases behave"
$ bash …/guard-push-cases.sh --guard-dir <worktree>/scripts/guard
  PASS 19  FAIL 0   →  "all push guard cases behave"
$ bash …/protected-files-cases.sh --tree <worktree>
  PASS 70  FAIL 0   →  "all protected-file guard cases behave"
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
| 06 | `06-guard-clean-room-derived-code.patch` | `scripts/guard/_policy.py`, `guard_bash.sh` |
| 07 | `07-agent-config-read-denies.patch` | `scripts/guard/_policy.py`, `guard_paths.sh`, `.claude/settings.json`, `opencode.json`, `.opencode/plugins/guard.ts` |
| 08 | `08-protected-files-everywhere.patch` | `scripts/guard/_policy.py`, `guard_bash.sh`, `check_protected.sh`, `check_commit_msg.sh` (new), `protected-paths.txt` (new), `.github/CODEOWNERS` (new), `.pre-commit-config.yaml` |

Apply strictly in order: `05` creates `_policy.py` and `06`–`08` extend it, and each
patch's hunks are generated against its predecessor's output. `07` is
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
| `uv add <approved package>` while `CLEAN_ROOM=1` | still allowed: `pip download`/`uv pip`/`uv add`/`uv tool` are denied only when the *name* is the reference's, so WP-F.3's approved dependency additions keep working; the trade-off is that `uv add` of a look-alike name is not caught |
| OpenCode `"last matching rule wins"` ordering | relied on, and documented in `07`'s comment, but not verified against every 1.x/2.x build: the three file denies after the directory allow are how the docs specify it |
| external edits (`echo x > ~/other-repo/file`) | denied for edits, allowed for reads, deliberately: a lane writes gate output to a scratch directory outside the repository |
| patch-file bodies containing the owner's escape names | this case script builds `ALLOW_PROTECTED_EDIT`/`HUMAN_DCO` from parts so running it is not itself a bypass; the guard denies the assembled name |

## 6. Verification

| check | result |
|---|---|
| `git apply --check` per patch in a detached `main` worktree (`cdcfdce`) | 05 OK, 06 OK, 07 OK, 08 OK |
| `git apply` 05 → 06 → 07 → 08 in that worktree | all four land |
| applied tree vs the copies the cases ran against (`cmp`, 12 files) | byte-identical |
| `uv run ruff check` / `ruff format --check` / `mypy --strict` on `scripts/guard/_policy.py` (patched copy) | all clean |
| `uv run prek run --all-files` (branch, `work/` removed) | passes except `agent-files-test`, see below |
| `uv run pytest` | 1776 passed, coverage 99 % |
| `uv run pytest tests/meta -q` | 19 passed (2 new) |
| meta test non-vacuity | drift on one side only (OpenCode gains `read`) fails both new tests; both directions; applying the patched configs fails the gap test's committed half |
| in-memory patch replay in the meta test vs `git apply` | identical for every file the patches touch |
| `bash …/guard-clean-room-cases.sh` | 53 wrong **before**, 112/112 after |
| `bash …/guard-push-cases.sh` | 19/19 before and after |
| `bash …/protected-files-cases.sh` | 38 wrong **before**, 70/70 after |
| throw-away worktree / scratch directories | removed; `git status --short` clean |

**Pre-existing failure, not from this branch**: `prek run --all-files` fails the
`agent-files-test` hook with "files were modified by this hook" while its pytest
reports 19 passed. `scripts/__pycache__/sync-agent-files.cpython-314.pyc` is tracked
(brought in by merge `11cc06d`) even though `.gitignore` lists `__pycache__/`, and any
pytest run rewrites it, so the hook always "modified a file". Reproduced with the same
hook on `main`. One-line remedy for the owner: `git rm --cached
scripts/__pycache__/sync-agent-files.cpython-314.pyc`. Not done here: it is outside
this package's scope and touches a file the branch otherwise leaves alone.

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
tests/meta/test_agent_files.py                                         hook-parity tests
CHANGELOG.md                                                           Tooling entry under Unreleased
```

`docs/provenance/owner-patches/work/` (patch-generation scratch: baseline and edited
copies, headers, replay checker) is deleted and not committed; `git status --short`
carries no `work/` entry.
