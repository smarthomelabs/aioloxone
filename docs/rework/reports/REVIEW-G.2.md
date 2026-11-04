# Review WP-G.2 — clean-room read rules v2 (owner patch 15)

**Branch** `wp/G.2-guard-read-rules-v2` @ `13f9f36` (3 commits), base `main` `df26724`.
**Package** `docs/rework/prompts/WP-G.2-guard-read-rules-v2.md`; claims ledger
`docs/rework/reports/WP-G.2.md`; findings under repair G-1, G-2, G-3, G-7, G-9, G-10,
G-16 (+G-12 accepted residual) from `REVIEW-2026-11-03-lib-guards.md`.
**Reviewed from** `.wt/review-G.2` on `review/G.2-findings`. Every patched-guard
measurement ran in a throw-away detached worktree or scratch repository under
`$TMPDIR/g2r`; nothing was applied in this worktree, in `.wt/main` or in the shared
checkout's working tree, and every scratch git call carried the `GIT_*` scrub
(`env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE -u GIT_COMMON_DIR -u GIT_PREFIX
-u GIT_OBJECT_DIRECTORY -u GIT_ALTERNATE_OBJECT_DIRECTORIES -u GIT_NAMESPACE git …`).
The shared primary still reads non-bare in `git worktree list`.

## 0. Scope of the delivered artifact, and this session's clean-room state

Patch 15 (`docs/provenance/owner-patches/15-guard-clean-room-reads-v2.patch`, 1644
lines, 56 hunks, 4 `diff --git` headers, `-U1`) touches exactly the four protected
files `_policy.py`, `_lib.sh`, `guard_bash.sh`, `.opencode/plugins/guard.ts`. It does
not touch `guard_paths.sh` (that adapter calls `_policy.py` in `path` mode, so it
inherits the new rules — `guard_paths.sh:19`, `_policy.py:1972`), `protected-paths.txt`,
the write rules (WP-G.3) or `scripts/provenance/` (WP-G.4). The branch touches five
files and **no protected file differs from the base** (`git diff --name-only
df26724..HEAD -- scripts/guard .opencode .claude AGENTS.md pyproject.toml uv.lock
.github` → empty), as the report states at `WP-G.2.md:165`.

This review read no reference source and no `legacy/` content, per the package's
`Session` row. All probes judge path *strings*; the only foreign-tree paths used were
`$HOME/github/PyLoxone/…` inside command payloads that the guard rejected before any
process started, and every case/probe run was rooted in `$TMPDIR/g2r/…`, a path that
does not contain the reference project's name.

## 1. The package's proof, re-measured (all reproduced)

| # | Measurement | How | Result |
|---|---|---|---|
| 1 | Patch 15 = 4 files / 56 hunks / 1644 lines | `grep -c '^diff --git'`, `grep -c '^@@'`, `wc -l` | 4 / 56 / 1644 |
| 2 | Order matrix on base `df26724` alone | `git apply --check 15-…patch` | **rejected**: `_policy.py: No such file or directory`; `patch failed: scripts/guard/_lib.sh:19`; `patch failed: scripts/guard/guard_bash.sh:93` — the README/report cite `_lib.sh:19`, correct and confirmed |
| 3 | Order matrix after `05 06` | same | **rejected**: `patch failed: scripts/guard/_policy.py:436` — as the README states |
| 4 | Order matrix after `05 06 07 08` | same | **clean** |
| 5 | Reverse | `git apply --reverse --check` in the applied tree | **clean**; rejected before applying, as it must be |
| 6 | Byte identity / determinism | two independent `05→08→15` builds, `cmp` all four files | identical; `_policy.py eb552bdc…`, `_lib.sh b971eaa2…`, `guard_bash.sh 7c782d21…`, `guard.ts b5add5bf…` |
| 7 | **Round 1** — 233 cases vs guards at `05`–`08` | branch's case script run in a `df26724`+`05 06 07 08` tree | **233 rows, 98 FAIL / 135 PASS**, split **90 must-deny allowed** + **8 must-allow denied**; the 8 are the report's list (`WP-G.2.md:91-99`) verbatim |
| 8 | **Round 2** — same script, guards `05 06 07 08 15` | same tree with 15 applied | **233 rows, 0 FAIL** |
| 9 | **Round 3** — guards `…15`, whole run with `CLEAN_ROOM` unset | `env -u CLEAN_ROOM bash …cases.sh` | **233 rows, 0 FAIL**; row-for-row identical to round 2 except the scratch directory names |
| 10 | Row census | `grep -c '^check '` | 233 = 165 `deny` + 68 `allow`, as claimed |
| 11 | Sibling scripts on the patch-15 tree | `guard-push-cases.sh`, `protected-files-cases.sh` `--guard-dir` | both exit 0, 0 FAIL (README's claim holds) |
| 12 | Budget, old guard | armed 400-path `cat` in a **non-repository** lane, guards `05`–`08` | **allow after 82.5 s** (report measured 72.7 s) — the fail-open class is real, and 8–10× the host's hook timeout |
| 13 | Budget, patch 15 | same command, guards `…15`; plus the 149+1 and 150+1 boundary | **deny in 277 ms**, reason `guard budget exceeded (151 path tokens …)`; measured boundary: 150 tokens **allow** (exit 0), 151 **deny** (exit 2) |
| 14 | Meta-test non-vacuity | scratch copy of the branch with the patch's `"150"` → `"99999"`; `pytest tests/meta/test_guard_budget.py` | **1 failed, 4 passed** (`test_a_command_wider_than_the_budget_is_denied_not_answered_late`) — the constant is load-bearing |
| 15 | Test count | `--collect-only` on `main`; `uv run --no-sync pytest` on the branch | 1828 → **1833 passed**, the claimed +5 |
| 16 | `tests/meta` | `pytest tests/meta -q --no-cov` | 21 on `main` → **26 passed** on the branch |
| 17 | Gates on the tip | `uv run --no-sync prek run --all-files` (`UV_FROZEN=1`); `git status --short` | every hook Passed (incl. `trim trailing whitespace`, `fix end of files` → patch text stable); status clean before and after |
| 18 | Trailers / secrets | `git log df26724..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'`; gitleaks in prek | empty; Passed |

## 2. Findings

Ranked. Line numbers are in the **built** tree (`git apply 05…08…15`), with the patch
line in brackets, because the protected files only exist in that state on this branch.

### F-1 [PROBLEM] A listed *directory* stops being denied as soon as any file under it changes — a sibling lane's derived body is readable with `rg`

`still_derived_body()` (`_policy.py:1293`, the branch at `_policy.py:1314-1316`
[`patch:1051`]):

```python
if path.is_dir():
    difference = _git(root, "diff", "--name-only", anchor, "--", rel)
    return difference is None or not difference.strip()
```

"Still derived" is decided for the **whole subtree** by asking whether *anything* under
it differs from the anchor. One rebuilt file anywhere in the subtree makes the entire
directory read as clean, and `directory_search_denied` (`_policy.py:891-931`
[`patch:643`]) uses exactly this predicate for its last rule (`_policy.py:926-928`).

Measured (patch 15 applied, armed, LANE-POST with `.r3-forbidden` = `ll.py`,
`test_ll.py`, `src/aioloxone/structure/`, and `structure/` holding two imported bodies
`index.py` and `nodes.py`):

| probe | before touching `structure/nodes.py` | after rebuilding `structure/nodes.py` |
|---|---|---|
| `grep -rn def src/aioloxone/structure` (directory token) | deny | **allow** |
| `cat src/aioloxone/structure/index.py` (file token) | deny | deny (correct) |
| `cat src/aioloxone/structure/*.py` (glob → files) | deny | deny (correct) |

This is the shape RUN-R.3 ships: `RUN-R.3.md:144` "`a trailing / denies a subtree`",
and `RUN-R.3.md:256-258` says the list holds *the other lanes'* bodies and "you never
read them". So in a real lane: the structure lane rebuilds `index.py`, then
`rg -n "def " src/aioloxone/structure` prints its sibling's imported `nodes.py`. The
package's own evidence lane uses the directory shape
(`guard-clean-room-cases.sh:191-194`), so the case script covers the *un-touched*
directory only — every directory row runs before any file inside it is rebuilt, which
is why round 2 is green and this is not caught.

**Fix** (one extra cached `ls-tree` per directory token, in `still_derived_body`): a
directory is still derived while *any* path the anchor holds under it is unchanged —

```python
if path.is_dir():
    listed = _git(root, "ls-tree", "-r", "--name-only", anchor, "--", rel)
    changed = _git(root, "diff", "--name-only", anchor, "--", rel)
    if listed is None:
        return True
    return bool(set(listed.split()) - set((changed or "").split()))
```

plus two case rows in the `G-1` block, run *after* a rebuild inside the listed
directory: `grep -rn def src/aioloxone/structure` (deny) and
`cat src/aioloxone/structure/index.py` (deny), so the ordering dependency in the case
script is pinned instead of accidental.

Reproduced a second time in a lane built from scratch for this review (`.r3-forbidden`
= `src/aioloxone/protocol/ll.py` + the subtree `src/aioloxone/structure/`, which holds
two imported bodies), after the lane wrote `structure/index.py` from the spec:

| probe | verdict | and the command really prints |
|---|---|---|
| `grep -rn def src/aioloxone/structure` | **allow** | — |
| `rg -n "" src/aioloxone/structure` | **allow** | — |
| `cat src/aioloxone/structure/index.py` (the rebuilt file) | allow — correct | the lane's own new code |
| `cat src/aioloxone/structure/nodes.py` (sibling's body, named) | deny — correct | |
| `cat src/aioloxone/structure/*.py` | deny — correct (a glob expands to files) | |
| `grep -rn imported src/aioloxone/structure` | **allow** | `src/aioloxone/structure/nodes.py:1:imported body: nodes` |

So the file rule is right and only the **directory-token walk** leaks; the fix is
confined to the `path.is_dir()` branch. **Scope**: it needs a *directory* entry in the
list — with a file-per-line list the same loop compares each entry's blob and is sound.
Whether R.3 dispatches write that form is the owner's knowledge, but patch 15 asserts
they do (`_policy.py:1301-1304`: the subtree form is "the shape RUN-R.3 writes for a
whole package"), `RUN-R.3.md:144` documents it, and the package's own lane fixture uses
it — so the delivered patch cannot rely on the file form.

### F-2 [PROBLEM] The fail-closed for a missing `.r3-forbidden` is conditioned on the exported hash — prompt line 40 is only half implemented, and G-3's `rm .r3-forbidden` hole stays open until patch 16

The binding prompt, `WP-G.2-guard-read-rules-v2.md:40`: *"with `CLEAN_ROOM=1` a missing
`.r3-forbidden`, **or** a hash ≠ `$R3_FORBIDDEN_SHA256`, denies every read under `src/`
and `tests/`"*. In `marker_state()` (`_policy.py:1202-1258` [`patch:931-985`]) the
missing-file branch is `elif expected_hash:` (`_policy.py:1241` [`patch:970`]) — no
exported hash, no problem reported. The `.r3-removal` half *is* unconditional
(`_policy.py:1251`).

Measured: lane `pn` (a `.r3-forbidden`-less checkout, `CLEAN_ROOM=1`, no
`R3_FORBIDDEN_SHA256`) → `cat src/aioloxone/structure/index.py` = **allow**, and
`Read` of the same path = **allow**. That is G-3's original evidence
(`REVIEW-2026-11-03-lib-guards.md:159-160`: `rm .r3-forbidden` → exit 0, guard fails
open) surviving patch 15 whenever the orchestrator has not exported the hash — which is
exactly the state the owner is in after applying `05 06 07 08 15`, since the dispatch
that exports the values is WP-G.1 (wave 2, patch 17) and the write protection for
`.r3-*` is WP-G.3 (patch 16). The code comment (`_policy.py:1219-1222`) argues this is
deliberate ("a `CLEAN_ROOM=1` run with no exported hash and no `.r3-forbidden` is not a
lane"), but the prompt does not license the condition and the report's residual table
does not state it: `WP-G.2.md:178` covers only "a marker **forged** to look intact",
and the case script never measures the no-hash/missing-list state (every missing-list
row, `guard-clean-room-cases.sh:483-484`, passes `R3_FORBIDDEN_SHA256`).

**Fix** (either, and say which in the README `15` row): make it unconditional when the
checkout is recognisably a lane — e.g. deny when `clean_room_armed()` and
`(root / REMOVAL_FILE).is_file()` and the list file is absent; or, if the owner accepts
the condition, add it to the report's residual table as an explicit deviation from the
prompt plus a case row `check deny on guard_bash.sh 'command:cat
src/aioloxone/structure/index.py' "$pn"` with **no** exported hash so the state is at
least measured, and state in the README row that patch 15 alone does not close G-3's
delete-the-list hole.

### F-3 [PROBLEM] `git log --stat`, `--name-only`, `--name-status` and `git show --stat` at the anchor are allowed, while `git diff --name-only <rev>` is refused — the deviation's own justification is defeated

`segment_history` (`_policy.py:1454-1499` [`patch:1184-1229`]) short-circuits on
`if not content_producing(subcommand, args): return None` (`_policy.py:1484`
[`patch:1198`]), and `content_producing` (`_policy.py:1565-1588` [`patch:1273`]) answers
False for every `log` (`_policy.py:1578-1579`) and for any argv carrying a
`GIT_NAME_SHAPE` flag (`_policy.py:1580-1581`). So the anchor/revision machinery never sees a names-only shape. Measured,
LANE-POST where `HEAD` **is** the removal commit:

| probe | verdict | what it prints |
|---|---|---|
| `git diff --name-only HEAD~1` | deny (the declared deviation) | the removal's file list |
| `git log --name-status HEAD~1` | **allow** | the same list |
| `git log --stat HEAD~1` | **allow** | the same list + deleted line counts |
| `git log --name-only` (no rev → `HEAD` = anchor) | **allow** | the removal's file list |
| `git show --stat` | **allow** | the removal's stat |

The report's reason for the deviation (`WP-G.2.md:33, 41-48`) is precisely that "at the
anchor `git diff --name-only HEAD~1` prints exactly which files the removal deleted".
It is not a body leak (the names are already in `.r3-forbidden`), so this is a
coherence defect with a marginal extra signal (sizes), not a critical one — but as
delivered, patch 15 refuses a shape on a rationale that its own allow-list contradicts.

**Fix**: in `content_producing`, treat the three path-listing flags
(`--stat`, `--name-only`, `--name-status`) as content-producing — that means dropping
the blanket `log` answer at `_policy.py:1578-1579` and excluding those three from the
names-only answer at `_policy.py:1580-1581` — so the existing `revision_allowed` /
`history_paths_denied` checks judge them
(`--oneline` and `--format=…` do not list paths and stay allowed), and add rows
`git log --stat HEAD~1` (deny) / `git log --oneline` (allow) to the `G-2` block.

### F-4 [PROBLEM] Four statements in the report and README are not true of the delivered branch

The report is the claims ledger the owner reads before applying a protected-file patch,
so these are not nits:

1. `WP-G.2.md:162` — `tests/meta/test_guard_budget.py` "replays … **`workdir`, marker
   fail-closed**, plugin timeout, …". The file has five tests
   (`test_guard_budget.py:116, 136, 158, 175, 196`): budget deny/allow + non-vacuity,
   budget-vs-host-timeout, plugin timeout text, case-script coverage, apply order. It
   never sends a `workdir` payload and never tampers a marker: the only occurrences of
   `workdir` and `R3_FORBIDDEN_SHA256` are substring assertions about the *case script*
   (`test_guard_budget.py:185, 187`). Fix: correct the sentence, or add the two tests.
2. `WP-G.2.md:33` — "the names-only set (`status`, `ls-files`, `ls-tree`, `rev-parse`,
   `add`, `commit`, `rm`, `blame`, …) is allowed". `GIT_ALLOWED`
   (`_policy.py:1087-1097` [`patch:819`]) has no `ls-tree` and no `blame`; measured:
   `git ls-tree -r HEAD --name-only` → **deny**, `git blame <file>` → **deny** ("not on
   the clean-room allow-list"). Denying them is defensible (`ls-tree -r` at the anchor
   is the same list as F-3, and `blame` is a body read), so fix the prose, not the code.
3. `WP-G.2.md:53` — "The gate block in `docs/rework/queue/RUN-R.3.md` is **28
   commands**". The gate block (`RUN-R.3.md:324-335`) is 8 lines / 9 commands, and the
   whole runbook has 24 command lines. The case script encodes the 9 (`cases.sh:448-457`
   plus `cases.sh:429-438`), which is the part that matters; the count is wrong.
4. `WP-G.2.md:46` — "patch `08` puts `git grep` on the read-only list and pins
   `git grep -n pyproject` as a deny". It is patch **`06`** that lists `grep` in
   `HISTORY_REVISION` (`06-guard-clean-room-derived-code.patch:112`), patch 08 never
   mentions `git grep`, and no case row in `df26724:…guard-clean-room-cases.sh` or in
   the branch's version ever mentioned `git grep -n pyproject`.

### F-5 [SUGGESTION] `GUARD_TOKEN_BUDGET` widens the deny path from the environment

`_policy.py:58` [`patch:146`] reads the ceiling from the environment. The knob is what
makes the meta test non-vacuous, and it is owner-only in practice (a hook inherits the
host's environment), but it is asymmetric with the G-3 design: a missing `R3_*` value
fails closed, while a set `GUARD_TOKEN_BUDGET` fails open. Fix: hand the name to patch
16's denied-switch list (the same place `ALLOW_PROTECTED_EDIT` and `PREK_SKIP` live,
`guard_bash.sh:51`) and keep the case-script/meta-test rows passing it explicitly.

### F-6 [SUGGESTION] The budget guards only the clean-room mode

`budget_reason()` is consulted at `_policy.py:98` (inside `judge_token`, reached only
from `paths_denied_in`, `:1004`) and between segments at `_policy.py:2206`
(`mode_clean_room`). `mode_path` and `mode_writes` never call it, so a single pathological
segment there (a deep non-repository path that makes `_probe` walk every ancestor,
`_policy.py:219-230`) can still overrun a host's hook timeout and fail open — the G-10
class, outside the clean-room mode. Fix: one `over = budget_reason()` check at the end
of each mode, before `raise SystemExit(0)`.

### F-7 [SUGGESTION] Cost of the unconditional clean-room call for ordinary (non-lane) sessions

`guard_bash.sh:105` now always runs `_policy.py clean-room`, which calls
`clean_room_armed()` → `session_worktree()` → a `git rev-parse --show-toplevel` probe.
Measured in a lane repository, 5 runs each of `git status --short`: `05`–`08` unarmed
653 ms → patch 15 unarmed **1278 ms** (≈ +125 ms per shell call); armed 1255 ms →
1279 ms (unchanged). `guard_paths.sh` on a plain `Read`: 713 ms → 952 ms for 5 runs
(≈ +48 ms). So the honest number is **+50 to +125 ms per tool call** for a session that
is not a lane. No new denials for such sessions: benign reads and edits stay allowed,
and a 400-path `cat` in the real checkout (no marker, `CLEAN_ROOM` unset) is still
allowed — the budget only bites once a marker or the switch arms the mode, which is the
intended reading of finding G-3's arming rule. Verdict: acceptable, but the README `15`
row ("inert unless a lane arms it") should say "inert, at one more policy process per
tool call".

### F-8 [NIT] A deny reason renders as `(`:{\u2026}`)` in the hook JSON

`_policy.py:1476-1479` [`patch:1190`] embeds a literal `…` inside braces in the
index-copy reason; the host shows `(":{\u2026}")`, which reads like an unformatted
placeholder. Fix: ``(:<path>)``, ASCII, like the other reasons.

### F-9 [NIT][PRE-EXISTING] An unquoted mention of the reference's name in *any* command text is denied

`segment_tainted` (`_policy.py:939-947`) searches the segment's text after removing
quoted spans only, so in a lane `echo PyLoxone is the old project` → **deny**, while
`git commit -m "… from PyLoxone …"` → allow (as designed, G-16). Behaviour matches the
F.2 rule it inherits, but a lane writing the name unquoted in a `printf` will read it as
a guard bug. One line in RUN-R.3 (WP-G.1's file) is the right fix, not a rule change.

### F-10 [SUGGESTION][PRE-EXISTING] Window-sequence hazard the owner should know about: patch 15's own evidence, and G.4's new pin, sit in a directory no rule protects

`scripts/guard/protected-paths.txt` (delivered by patch `08`) lists `scripts/guard/`,
`.opencode/plugins/`, `AGENTS.md`, `uv.lock`, … — and **not** `docs/provenance/**`.
So, until patch 16 (WP-G.3, G-12's half) lands, a lane may rewrite
`docs/provenance/owner-patches/guard-clean-room-cases.sh` — the very probe RUN-R.3's
preflight runs (`RUN-R.3.md:220`) — the README's apply order, and patch 15's own text.
That is G-12's measured row (`REVIEW-2026-11-03-lib-guards.md:338`) and out of WP-G.2's
scope by the prompt's own out-of-scope list. What is *new* is the sequencing: the merged
`wp/G.4-gate-hardening` requires `--prerewrite` to equal the pin in
**`docs/provenance/prerewrite-rev`** and explicitly refuses to trust the working-tree
copy for anything else (`scripts/provenance/run_gate.sh:246-252` on that branch) — so
G.4 makes a file under `docs/provenance/**` load-bearing for the blocking gate while
patch 15's window leaves it lane-writable. Patch 15 does not make this worse (it adds
only files that are already unprotected there), and it could not fix it inside its
scope. **Owner action**: land patch 16's `docs/provenance/**` addition *before or with*
G.4's pin, or add `docs/provenance/` to `protected-paths.txt` in the same apply step as
`prerewrite-rev`; and add one line to `WP-G.2.md`'s residual table naming that the
preflight probe is editable until patch 16.

## 3. Probe table — independent probes (own lanes, own payloads), patch 15 applied and armed

Lane shape: `src/aioloxone/protocol/ll.py`, `src/aioloxone/structure/{index,nodes}.py`,
`tests/protocol/test_ll.py`, `docs/spec/`, 400 spec notes; LANE-PRE = list present, no
removal; LANE-POST = removal commit + `.r3-removal` + `ll.py` rebuilt. Every row is the
guard's own stdin payload; `deny` = exit 2 with a reason.

| Finding | Probe (command or tool payload) | Expected | Measured |
|---|---|---|---|
| G-1 | `cat src/aioloxone/protocol/ll.py` (PRE, control) | deny | deny |
| G-1 | `cat src/aioloxone/PROTOCOL/ll.py` (case-folded directory) | deny | **deny** |
| G-1 | `cat src/aioloxone/protocol/LL.PY` (case-folded file) | deny | **deny** |
| G-1 | `cat src/aioloxone/protocol/*?.py`, `…/[l]*.py` | deny | **deny** (both, via `expand_all` + `case_blind`) |
| G-1 | `rg -n def src`; `grep -rn "def" .` | deny | **deny** (ancestor rule) |
| G-1 | `cat <shared>/src/aioloxone/protocol/ll.py`; `…/Src/Aioloxone/Protocol/ll.py`; `…/.wt/MA*/src/…` | deny | **deny** (all three) |
| G-1 | `cat $HOME/github/wt/aioloxone-main/src/aioloxone/protocol/ll.py` (real sibling clone) | deny | **deny** |
| G-1 | Grep tool `{pattern:"def ",path:"src"}`; Grep `{pattern:"def "}` (no path) | deny | **deny**, **deny** |
| G-1 | `Read {file_path:"SRC/aioloxone/protocol/ll.py"}` | deny | **deny** |
| G-1 | `D=src/aioloxone/protocol; cat $D/ll.py` (component split via variable) | deny | **allow** — disclosed class ("split variables", `WP-G.2.md:174`), though that row names only the reference, not a `.r3-forbidden` body |
| G-2 | `git show`; `git show $(cat .r3-removal)`; `git show <anchor spelled out>` | deny | **deny** ×3 (substitution now denied for unseeable argv, the anchor for shape) |
| G-2 | `git diff --cached`; `git diff HEAD~1 -- src/aioloxone/protocol/ll.py` | deny | **deny** ×2 |
| G-2 | `git log -p`; `git log -1 --patch-with-stat`-class flags | deny | **deny** |
| G-2 | `git show :src/aioloxone/protocol/ll.py`; `git cat-file -p :…` | deny | **deny** ×2 |
| G-2 | `git grep -n pyloxone` | deny | **deny** (name rule fired first; `git grep` is refused outright — see deviation 2) |
| G-2 | `git blame <file>`; `git ls-tree -r HEAD --name-only`; `git cat-file -p HEAD:README.md` | (report says allowed) | **deny** ×3 — F-4.2 |
| G-2 | `git log --stat HEAD~1`; `--name-only`; `--name-status HEAD~1`; `git show --stat` | consistent with the deviation | **allow** ×4 — F-3 |
| G-2 | lane still works: `git status`; `git log --format=%h -3`; `git ls-files -- <row> > .r3-targets`; `git diff --name-only -- <row>`; `git worktree list`; `git show HEAD:README.md` | allow | **allow** ×6 |
| G-3 | pattern-only search (Grep with no path) in an armed lane | deny | **deny** |
| G-3 | arming by marker: `cat src/…/ll.py` in LANE-PRE with `CLEAN_ROOM` **unset** | deny | **deny** (exit 2) — the G-3 arming fix works |
| G-3 | no marker, `CLEAN_ROOM` unset (ordinary session) | allow | **allow** (exit 0) |
| G-3 | missing `.r3-forbidden`, armed, **no exported hash** | deny (prompt:40) | **allow** — F-2 |
| G-7 | correct exported hash: `cat src/…/ll.py` (rebuilt) | allow | **allow** |
| G-7 | hash one byte off → same read | deny | **deny** (`does not match $R3_FORBIDDEN_SHA256`); `cat README.md` still allow (fail-closed is scoped to `src/`+`tests/`) |
| G-7 | `R3_REMOVAL` one commit off → `git show HEAD:README.md` | deny | **deny** (`is not $R3_REMOVAL, so no git object read is allowed`) |
| G-7 | forged list (only `README.md`), no exported hash → `cat src/aioloxone/structure/index.py` | — | **allow** — the residual `WP-G.2.md:178` names (patch 16 owns the pair's write rules) |
| G-7 | `cat $HOME/github/PyLoxone/README.md`; `pyloxone`; `PYLOXONE`; `PyLox?ne`; `Py%6Loxone`; `curl https://raw.githubusercontent.com/…/Py%6Loxone/…` | deny | **deny** ×6 (case, glob and `%`-escape all land) |
| G-7 | `rg -n def $HOME/github` (walk that holds the reference) | deny | **deny** (`~/github holds ~/github/PyLoxone`) |
| G-7 | `ln -f README.md $SCRATCH/hardlink.md` (link out of the lane) | deny | **deny** (case-script row; re-checked there) |
| G-9 | `cd src/aioloxone/structure && cat index.py` | deny | **deny** (cd tracked per segment) |
| G-9 | `cat index.py` with `workdir` = `…/structure`; with `workdir` = the reference checkout | deny | **deny**, **deny** (second: `workdir … outside this session's checkout`) |
| G-9 | `cat protocol.md` with `workdir` = `docs/spec`; `cd docs/spec && cat protocol.md` | allow | **allow**, **allow** |
| G-9 | `git -C <other checkout>/src/aioloxone/protocol show HEAD:ll.py` | deny | **deny** |
| G-10 | 400-path `cat` (armed) | fast deny | **deny, 277 ms**; 50-path allow; first deny at 151 distinct tokens |
| G-10 | same command, guards `05`–`08` | (slow allow) | **allow, 82 544 ms** |
| G-16 | `git commit -m "refactor: port the framing from PyLoxone, cited only"` | allow | **allow** (quoted text is data) |
| G-16 | `rg -n "PyLoxone" src/aioloxone/protocol` (the lane's own audit) | allow | **allow** |
| G-16 | `echo PyLoxone is the old project` | — | **deny** — F-9 |
| gate | the 9 RUN-R.3 gate shapes: `ruff check . && ruff format --check .`, `mypy`, `pytest`, `check_coverage.py`, `prek run --all-files`, `ls-files … > .r3-targets`, `run_gate.sh --blocking … --prerewrite 7de6aed`, `interface_check.py $(grep '^src/' .r3-targets)`, `uv run python -c 'import hypothesis, pytest_benchmark, mutmut'` | allow | **allow** ×9 (also `uv run ruff check <rebuilt file>`, `uv run pytest tests/protocol -q`, the PDF cache dir, `ls docs/spec`) |

## 4. The two declared deviations — ruling

Both are declared at `WP-G.2.md:41-49`. The binding text is
`WP-G.2-guard-read-rules-v2.md:38`: *"**Git allow-list** under CLEAN_ROOM, replacing the
deny-lists (**shapes in FINDINGS G-2**)"*, so FINDINGS G-2's fix paragraph
(`REVIEW-2026-11-03-lib-guards.md:139-146`) is part of the prompt by reference.

**Deviation 1 — any revision in a `git diff` argv is refused.**
Contradicted text: `REVIEW-2026-11-03-lib-guards.md:142` — *"`diff` with
`--stat|--name-only|--name-status|--check`, or worktree-vs-index on non-forbidden
paths"* — i.e. `git diff --stat <rev>` was an allowed shape, and the prompt adopts that
shape list. **Ruling: ACCEPT.** Reasons: (a) the base already *denies* it —
`cases.sh:333` (unchanged since F.2) is `check deny … 'command:git diff --stat HEAD~1'`,
so patch 15 restores an existing pinned deny rather than contradicting one; (b) no lane
step needs it — nothing in RUN-R.3's gate block or lane lifecycle runs `git diff` with a
revision, and `git diff -- <path>` / `git diff --name-only -- <path>` (the gate's own
shapes, `cases.sh:432, 438`) stay allowed; (c) at the anchor the file list *is* the
removal's footprint. Leak beats convenience. **Conditional on F-3**: while
`git log --stat HEAD~1` and `git show --stat` are allowed, the deviation costs the lane
convenience and denies nothing the lane cannot get elsewhere, so take F-3's one-line
change in the same round.

**Deviation 2 — `git grep` is refused outright.**
Contradicted text: `REVIEW-2026-11-03-lib-guards.md:144` — *"`grep` on the worktree
only, with `.r3-forbidden` paths excluded"*, adopted by prompt `:38`; and G-16's fix
line `:397` (*"allow `rg/grep` of the name inside the lane worktree"*) is satisfied only
for `rg`/`grep`, not `git grep`. Patch 15's stated provenance is wrong (F-4.4: it is
patch `06`'s `HISTORY_REVISION` that lists `grep`, not patch 08, and `git grep -n
pyproject` was never a pinned row). **Ruling: ACCEPT the behaviour, reject the
citation.** Reasons: (a) `git grep` walks the **index/HEAD** tree, not the worktree, so
at the anchor it reads the derived bodies without ever being asked for them and the
`.r3-forbidden` exclusion cannot be expressed reliably for a subtree — it is a body read
under G-1, exactly the class this package exists to close; (b) the lane loses nothing:
`rg`/`grep` with an in-lane path is allowed and measured (`cases.sh:535`, my probes);
(c) no RUN-R.3 command uses `git grep`. Fix only the sentence in `WP-G.2.md:46-48`.

Neither deviation is a PROBLEM in itself; F-4.4 (the false citation) is the report
finding that comes out of the second one.

## 5. Merge surface (against `main` `dce0cd0` and the four open siblings)

G.2's five files: `docs/provenance/owner-patches/{15-…patch, README.md,
guard-clean-room-cases.sh}`, `docs/rework/reports/WP-G.2.md`,
`tests/meta/test_guard_budget.py`.

| Against | File overlap | `git merge-tree --write-tree` |
|---|---|---|
| `main` `dce0cd0` (WP-G.10 merged: `docs/spec/README.md`, `docs/spec/contract-pending.md`, reports) | none — G.10 touches `docs/spec/**` + reports; G.2's report is `WP-G.2.md` | clean (`git apply` of G.2's diff onto `dce0cd0` succeeded) |
| `wp/G.4-gate-hardening` (`CHANGELOG.md`, `docs/provenance/prerewrite-rev`, `scripts/provenance/run_gate.sh`, `tests/provenance/test_run_gate.py`, report) | none (`docs/provenance/` vs `docs/provenance/owner-patches/`) | clean |
| `wp/G.11-protocol-and-auth` (`docs/spec/**`, vectors, `LIVE-CHECKS.md`) | none | clean |
| `wp/G.13-structure-identity-and-floor` (`docs/spec/**`, vectors) | none | clean |
| `wp/G.14-controls-and-live-checks` (`docs/spec/controls/**`, vectors) | none | clean |

Merged-state test run (scratch worktree at `dce0cd0` with G.2's and G.4's diffs applied):
`pytest tests/meta -q --no-cov` → **26 passed**. The same tree's `tests/provenance`
reports 26 failures — reproduced **identically with G.2's diff reverted** (plain `main`
in a scratch worktree: 10 failures; `wp/G.4-gate-hardening` alone: 11; merged with G.2
removed: still 26), i.e. that belongs to G.4's branch and my scratch materialisation,
not to this package. Flagged for the G.4 review, not counted here.

## 6. Residual honesty

The report's residual table (`WP-G.2.md:170-179`) is honest about the class it cannot
close from a hook: shell-expanded globs, split variables, programs that read files
(`python3 tools/dump.py`, heredocs), copies made outside the lane, budgets as a ceiling
rather than a watchdog, the forged marker pair, and `read:` of the gate's own outputs.
Each is attributed to the right closer (WP-G.1's sandbox for argv-blindness, patch 16
for who writes the marker pair), and G-QUEUE's wave plan matches (G.2 → G.3/G.1 before
R.3). `WP-G.2.md:177` is correctly cautious: the meta test pins the *cost*, not the wall
clock — my 82.5 s vs the report's 72.7 s for the same shape is the proof that the number
is machine-dependent while the ceiling is not.

Not disclosed, in order of importance: **F-1** (the subtree predicate — a body leak, not
an argv-blindness limit), **F-2** (fail-closed conditioned on the exported hash; the
prompt's "missing file denies" half), **F-3** (names-only shapes at the anchor), the
four claim errors **F-4**, and **F-10** (the preflight probe and G.4's pin are writable
until patch 16). `WP-G.2.md:174` frames split variables only as a reference-name problem
though the same applies to a listed body, and `WP-G.2.md:178` frames the marker problem
only as a *forged* marker, not a *deleted* one without an exported hash.

## 7. Verification performed

| Command / check | Result |
|---|---|
| `git worktree add … -b review/G.2-findings wp/G.2-guard-read-rules-v2`; `uv sync`; `git checkout -- uv.lock` | clean |
| `git apply --check` matrix (`main`; `05 06`; `05 06 07 08`; reverse) | as §1 rows 2-5 |
| two independent `05→08→15` builds, `cmp` ×4 | identical |
| `guard-clean-room-cases.sh` ×3 (05–08 / +15 / +15 with `CLEAN_ROOM` unset) | 98 FAIL / 0 FAIL / 0 FAIL, 233 rows each |
| `guard-push-cases.sh`, `protected-files-cases.sh` `--guard-dir <patch-15 tree>` | 0 FAIL, exit 0 |
| ~70 independent probes (`$TMPDIR/g2r/probe1.sh`, own lanes, own payloads) | table §3 |
| budget timings: 50/150/400 paths, patch 15 vs 05–08, repo and non-repo lane | 0.3 s deny vs 8.0–82.5 s allow |
| cost, unarmed `guard_bash.sh` ×5, `05`–`08` vs `+15` | 653 ms vs 1278 ms (+125 ms/call) |
| `uv run --no-sync pytest` (branch tip, `UV_FROZEN=1`) | **1833 passed** |
| `uv run --no-sync pytest tests/meta -q --no-cov` (branch / `main` / merged scratch) | 26 / 21 / 26 passed |
| mutation of `PATH_TOKEN_BUDGET` in a scratch copy → `test_guard_budget.py` | **1 failed, 4 passed** (non-vacuous) |
| `uv run --no-sync prek run --all-files` (`UV_FROZEN=1`) | all hooks Passed |
| `git status --short` (before/after prek, after `git checkout -- uv.lock`) | clean |
| `git log df26724..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'` | empty |
| `git diff --name-only df26724..HEAD -- scripts/guard .opencode .claude AGENTS.md pyproject.toml uv.lock .github` | empty (no protected file touched) |
| `ls docs/provenance/owner-patches/*.patch \| wc -l` vs README "Seventeen patch files" | 17 — TRUE |
| `git merge-tree --write-tree main <G.4\|G.11\|G.13\|G.14>`; file-overlap `comm` | clean / empty for all four |
| shared-repo sanity: `git worktree list` (never `(bare)`), `.wt/main` working tree untouched, no `prek install` run | held throughout |
| throw-away trees | removed at the end of this review (`git worktree remove` + `prune`) |

Secrets scan: the branch adds no credential, path or name that gitleaks and the
`detect private key` hook did not clear; the case script's `case@example.invalid` and
`$TMPDIR` lanes are synthetic; the reference appears only as a path string, as the
package's rules row allows.

## 8. Assessment

Nothing in the delivered artifact is unsafe to merge as *files in the tree*: no protected
file moves, the gates are green, the patch applies in the pinned order and reverses
cleanly, and its central non-vacuity proof (98 → 0 in both switch states) reproduces
exactly. What stops it is the content of patch 15's rules and the accuracy of the
ledger the owner will apply them from: F-1 is a body leak in the package's own core
purpose, reachable in the lane shape RUN-R.3 ships and invisible to the case script
because every directory row runs before anything inside the directory is rebuilt; F-2
implements half of the prompt's fail-closed rule and leaves G-3's `rm .r3-forbidden`
hole open in the exact window the README tells the owner to apply patch 15; F-3 makes the
declared deviation refuse a shape whose information escapes one command away; and F-4 is
four sentences in the report that the branch does not support, one of them
(`git grep`/patch 08) used as the justification for a deviation. All four are cheap — one
predicate, one branch, one flag list, four sentences — and two of them need two case rows
each so the next reviewer cannot miss them the way this one nearly did.

**NOT MERGED**
