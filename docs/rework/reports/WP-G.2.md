# WP-G.2: clean-room read rules v2

**Package:** WP-G.2 · queue: `docs/rework/queue/G-QUEUE.md` · prompt:
`docs/rework/prompts/WP-G.2-guard-read-rules-v2.md`
**Branch:** `wp/G.2-guard-read-rules-v2`, based on `main` `df26724`
**Owner patch:** `15-guard-clean-room-reads-v2.patch`, **delivered not applied**
**Findings:** G-1, G-2, G-3, G-7, G-9, G-10, G-16 (G-12 accepted as a documented
residual)
**Review round:** `REVIEW-G.2.md` (branch `review/G.2-findings`, `eb750d3`) —
findings F-1…F-10; the three PROBLEM rules are fixed below and re-measured, and
the case script is 250 rows
**Date:** 2026-11-04

## Summary

Owner patch 15 rewrites the clean-room half of the guard scripts. Every rule now
applies to **reads** as well as writes, every rule runs on the **raw** command
text before any shell rewriting, and any command the guard cannot reason about
within its time and token budgets is denied instead of waved through. Reads,
writes and in-place edits of the reference body — and of any path that contains
it — are denied by one rule set that judges a path the way the volume opens it
(case, globs, escapes, `%`-escapes, a component split across quotes and
variables). Git becomes an allow-list of argv shapes instead of a deny-list of
subcommands, so the removal commit stops being readable through
`git show`/`--cached`/`:path`/`grep`. The marker pair `.r3-forbidden` +
`.r3-removal` is checked for integrity on every command and fails closed, and
arming no longer depends on the environment surviving a restart. The case script
gains the RUN-R.3 gate block as must-allow rows, so the patch is proven not to
break the gate it must not break.

## What each finding does now

| Finding | Rule that closes it | Where (`_policy.py` unless stated) |
|---|---|---|
| G-1 reads | Reads are judged by the path they open: `checkout_top` compares paths the way the volume does (`fold`, `same_path`, `under_or_sibling`, with the volume's case behaviour detected once), a token is judged as its spelling *and* as everything the shell could expand it to (`derived_spelling`, `is_glob`), a directory is judged by what is inside it (`directory_search_denied`, `derived_locations`), and a body is still derived only while the working copy matches the removal commit (`still_derived_body`; a listed **directory** is a subtree — `git ls-tree -r <anchor>` minus `git diff --name-only <anchor>` — and stays derived while *any* anchored path under it is still unchanged, review F-1) | `forbidden_path`, `forbidden_working_copy`, `segment_forbidden`, `under_derived_tree` |
| G-2 git | `git` is parsed argv-wise with its options: the names-only set (`GIT_ALLOWED`: `add`, `branch`, `commit`, `describe`, `ls-files`, `mv`, `rev-parse`, `rm`, `status`) is allowed, `diff`/`show`/`log`/`worktree list` are allowed in bounded shapes, everything else — `ls-tree` and `blame` included, both measured denies — is refused. **Any** revision in a `diff` argv is denied — a path is asked of the worktree with `git diff -- <path>` — because at the anchor `git diff --name-only HEAD~1` prints exactly which files the removal deleted. `--cached`/`--staged` are denied (the index is not the worktree), `:path` index copies and any `$`/backtick the guard cannot see through are denied, `git grep` is denied outright (deviation 2 below), and the three path-*listing* flags (`--stat`, `--name-only`, `--name-status`) are refused next to a revision for `log` and `show` as well as `diff` (review F-3) — at the anchor that list is the removal commit's footprint — while `--oneline` and `--format=…` stay allowed because the lane reports commit ids. `git add -f` and `git add <path>/.git/…` are denied; `git rm` stays allowed — it is the gate's removal command | `GIT_ALLOWED`, `GIT_SHAPED`, `git_shape_denied`, `GIT_PATH_LIST_FLAGS`, `content_producing`, `history_paths_denied`, `revision_allowed`, `segment_history` |
| G-3 global search and arming | A `grep`/`rg`/`ag`/`ack` that does not name an in-lane path is denied, with the gate's own exemptions; a search pattern is not a location (`search_patterns_denied`, `name_text`). Arming no longer needs the environment to survive a restart: `clean_room_armed()` is `CLEAN_ROOM=1` **or** the lane's own `.r3-forbidden`, `guard_bash.sh` calls the mode unconditionally, and the `_lib.sh`/`guard.ts` hosts fail closed when the marker is missing at arming time | `clean_room_armed`, `marker_state`, `segment_forbidden`; `_lib.sh`, `.opencode/plugins/guard.ts` |
| G-7 marker integrity | `.r3-forbidden` must list exactly the anchor, the removal and the derived paths; each entry must be a real entry of the session's own checkout; the removal must not be an ancestor of the anchor; every listed file or directory must still be derived there. Any mismatch — or an exported `R3_FORBIDDEN_SHA256` that the file does not match — denies reads under `src/` and `tests/`, and so does the file simply **not existing** while the rules are armed (review F-2): the deny needs no exported hash, is scoped to the derived tree, and is off for a run that leaves `CLEAN_ROOM` unset | `marker_state`, `marker_integrity`, `forbidden_entries`, `still_derived_body` |
| G-9 rewrites and where a path lands | The rules run on the raw text **and** on squashed text (backslash escapes, digits and separators removed), and percent-escapes are undone first, so `cat Py\Loxone/README.md` and `https://…/Py%6Loxone/…` are denied before `sh -c` rewrites them; a one-liner (`bash -c`, `python -c`, `node -e`, `perl -e`, `find -exec`) is denied under a clean-room run except the exact argv the runbook lists (`ONE_LINER_ALLOW`), and a program behind a wrapper is found past the wrapper's own flags. A relative path resolves against the **payload's** directory (`workdir` → `cwd` → `working_directory` → `$PWD`), and the lane itself is taken from where the *host* started the hook (`GUARD_ROOT`), never from the request: a lane read off the request would be the very directory the request is trying to reach. An explicit `workdir`/`cwd` outside that checkout is denied | `squashed`, `segment_oneliner`, `segment_tainted`, `tokens`, `cwd_outside_lane`; `_lib.sh: guard_field cwd`, `GUARD_CWD` |
| G-10 budgets and `workdir` | Two budgets on the host path: `PATH_TOKEN_BUDGET` 150 distinct path-shaped tokens (deduplicated per spelling and base by `TOKENS_SEEN`) and `TIME_BUDGET` 6 s, both ceilings **deny**, asked again by `budget_exit()` at every point a mode answers "allow" (review F-6), and `guard.ts` gained a 9 s `spawnSync` deadline that treats `ETIMEDOUT` or a null status as a denial rather than "no verdict". `guard_bash.sh` calls the clean-room mode unconditionally, so the policy decides whether it is armed | `budget_reason`, `budget_exit`, `judge_token`, `clean_room_armed`; `guard_bash.sh`; `.opencode/plugins/guard.ts: runGuard` |
| G-12 symlink (accepted residual) | A hard link whose destination leaves the session's checkout is denied; a link that stays inside the lane cannot be seen from argv | `segment_hardlink`, "not closed here" |
| G-16 false denials | The name rule matches the part of the path the command spelled (`name_scope`) and not the directory the lane happens to live in, a quoted argument is data for the *name* rule while layout patterns still match everywhere, a word that exists nowhere the segment runs is a pattern, and the lane's gate tools (`LANE_ARGV`, exact argv prefix) may walk the whole lane | `name_scope`, `unquoted`, `name_text`, `LANE_ARGV` |

**Two deliberate deviations from the prompt's wording.** First, the prompt lists
`git diff --stat <rev>` among the allowed shapes; `--stat`, `--name-only`,
`--name-status` and `--stat=…` next to a revision are exactly the F.2-pinned
deny (`git diff --stat HEAD~1`) and the G-2 leak, so any revision in a `diff`
argv is refused and the lane asks for paths with `git diff -- <path>`. Second,
the read-only ban on `git grep` is `06`'s (`HISTORY_REVISION`, added with the
history rules; `08` only owns the owner-only write list), and since `git grep`
reads tracked *content* from the index/HEAD tree rather than the worktree, patch
15 refuses it outright and points at `grep`/`rg` with an in-lane path. The WP-G.2
review accepted both deviations; what it corrected is this sentence, which
previously credited `08` and cited a `git grep -n pyproject` row that the case
script never carried. Both deviations are visible as rows in the case script.

## What a lane can still do (G-16: the RUN-R.3 gate)

The gate block in `docs/rework/queue/RUN-R.3.md` is nine commands in eight lines
(`uv run ruff check . && uv run ruff format --check .` is two), and every one of
them must-allow in the patch — the case script encodes them line for line,
together with the reads of the files the gate rebuilds (`pyproject.toml`,
`README.md`, `uv.lock`, `src/`, `tests/`), `git ls-files … > .r3-targets`,
`git diff -- <rebuilt>`, `git log --oneline`, `git status`, `git rm --cached`,
`git commit -m …`, `rg` inside the lane, the PDF cache directory and
`docs/spec/**`. Measured cost of five real gate commands with patch 15 armed:

| command | guard cost | verdict |
|---|---|---|
| `git status` | 0.32 s | allow |
| `git ls-files -- src tests pyproject.toml uv.lock > .r3-targets` | 0.42 s | allow |
| `uv run ruff check .` | 0.34 s | allow |
| `prek run --all-files` | 0.33 s | allow |
| `rg -n protocol src/aioloxone` | 0.41 s | allow |

`uv run ruff check .` and `prek run --all-files` also pass in a lane that
*holds* another lane's body — that is what `LANE_ARGV` skipping the
directory-walk rule is for.

## Proof the rules are not vacuous

The case script is 250 rows: 175 must-deny and 75 must-allow, in two lanes —
LANE-PRE (the derived bodies present) and LANE-POST (a worktree at the removal
commit, the bodies rebuilt from `docs/spec/`), plus a `$plain` lane that has lost
both marker files. Three runs, all against the delivered patch text:

| Run | Guard state | Result |
|---|---|---|
| 1 — new cases vs `05`–`08` | `05 06 07 08` only | 250 rows, **106 FAIL** (144 PASS) |
| 2 — new cases vs `05`–`08`+`15` | the patch text applied | 250 rows, **0 FAIL** |
| 3 — no `CLEAN_ROOM`, no exported markers | the patch text applied | 250 rows, **0 FAIL** |

Run 1 splits into **98 must-deny rows the old guard allows** (the holes) and
**8 must-allow rows the old guard denies** (the false denials that stopped the
lane's own gate). The first delivery of this package measured 98 FAIL over 233
rows (90 + 8); the review round added 17 rows (10 must-deny, 7 must-allow) and
with them 8 more holes. Only 8, and not 10, because two of the new must-deny rows
— `git log --stat HEAD~1` and `git log --name-status HEAD~1` — `05`–`08` already
refuses (it denies `log` outright once a revision is named), so they cannot be
holes there; they *were* holes in patch 15 as delivered, which answered `log` as
"names only" whatever the flags were. That asymmetry is review F-3, and it shows
up in the probe table below as `deny → allow → deny`. The 8 must-allow failures
are the same 8 rows the review listed:

```
got deny  git ls-files -- src/aioloxone/protocol/ll.py tests/protocol/test_ll.py > .r3-targets
got deny  git diff -- src/aioloxone/protocol/ll.py
got deny  git diff --name-only -- src/aioloxone/protocol/ll.py
got deny  git ls-files -- src/aioloxone/protocol/ll.py > .r3-targets
got deny  rg -n "PyLoxone" src/aioloxone/protocol
got deny  git log --oneline -5
got deny  read:README.md
got deny  cat <a lane whose path contains pyloxone>/README.md
```

Both numbers are the point: the new rules deny things the old ones let through,
and they stop denying the shapes the gate runs.

**Reintroduction proofs.** With patch 15 applied:

- `.r3-forbidden`'s hash changed by one byte → `cat src/aioloxone/protocol/ll.py`
  flips must-allow → must-deny (`marker content does not match …`); restoring the
  matching hash restores the allow. `R3_REMOVAL` one commit off flips the same
  way (`removal … is not $R3_REMOVAL, so no git object read is allowed`), which
  proves the integrity check really runs rather than merely being present.
- `GUARD_TOKEN_BUDGET=500` flips the 400-path command from must-deny to
  must-allow, so the budget row is not a coincidence of command length. The
  budget tests pass the knob explicitly (the review's F-5): a test that read the
  ambient default would go quiet the moment patch `16` moves that name onto the
  list of switches the environment may not set.
- `tests/meta/test_guard_budget.py` (7 tests) replays both halves against a tree
  it builds itself from `HEAD` + `05 06 07 08 15`, and asserts the plugin's
  timeout line, the `ETIMEDOUT`/null-status handling, that the case script carries
  rows for all seven findings plus the three review findings, and the apply order
  in both directions. Two of the seven are the review-round regressions:
  `test_a_lane_that_lost_its_forbidden_list_cannot_read_the_derived_tree` (F-2,
  armed, nothing exported: `src/` closed, `README.md` and `git status` still open,
  and the same file readable again once the list is back) and
  `test_a_workdir_outside_the_lane_is_a_denial` (G-9, the per-call `workdir`
  through the OpenCode envelope). The same two states are also pinned as rows in
  the case script, not only in python: the `$plain` block in `G-3` (`cat`/`Read`
  of a derived body with no list and no exported hash, then the scoped allows) and
  the `occmd:` rows in the `G-9` block (a `workdir` outside the lane denies, one
  inside it allows).

**Byte identity.** Applying the delivered patch reproduces the source tree byte
for byte (`cmp` clean for all four files), and `git apply --check --reverse` is
clean in that tree, so the patch text is exactly what was measured.

## Measured behaviour

**Order matrix** (`git apply --check` on a detached worktree at that base, every
scratch git call under the `GIT_*` scrub):

| base | patch 15 |
|---|---|
| `df26724` alone (the base `05`–`08` are written against) | **does not apply** (`_policy.py: No such file or directory`, `_lib.sh` context line 19) |
| `main` `dce0cd0` alone | **does not apply** (same two errors) |
| `df26724` + `05 06` | **does not apply** (`_policy.py` context, line 436) |
| `df26724` + `05 06 07 08` | **applies cleanly** — the order the README and the meta test pin — and `--reverse --check` is clean on the applied tree |

**Budget cost.** One `cat` with N clean paths, in a lane holding 400 spec notes,
wall time of the guard itself:

| command | `05`–`08` | `05`–`08` + `15` |
|---|---|---|
| 50 paths | 9.86 s allow | 0.53 s allow |
| 150 paths | 27.97 s allow | 0.40 s **deny** |
| 200 paths | 37.10 s allow | 0.39 s **deny** |
| 400 paths | 72.71 s allow | 0.43 s **deny** |

Old guard: 72.71 s of work per 400-token command, and then *allow* — six times
the 10 s a host gives a `PreToolUse` hook, so the verdict never reaches the host
and the command runs ungarded. Patch 15 denies at 151 distinct paths in 0.4 s,
inside the budget of every host. The 50-path row stays an allow, so the ceiling
sits above the gate's widest command and not inside it. (These are worst-case
numbers: the lane is a plain directory, so nothing is cached; in a real lane the
50-path command costs 0.5 s.)

**Hosts:** all three hosts (`_lib.sh` for Claude and the CLI guards,
`guard_bash.sh`, `.opencode/plugins/guard.ts`) are driven by the same rows in the
case script; `bash -n`, `python3 -m py_compile` and the plugin's text assertions
pass, and `node --check` is not applicable to a TypeScript source.

## The review round (F-1…F-10)

`REVIEW-G.2.md` (branch `review/G.2-findings` at `eb750d3`) found four PROBLEM
findings. All four are fixed in the guard sources and therefore in the patch
text, and each is measured in a throw-away armed lane against three guard states
— `05`–`08`, `05`–`08` + the patch **as first delivered**, and `05`–`08` + the
**regenerated** patch:

| finding | probe | 05-08 | 05-08 + 15 as delivered | 05-08 + 15 regenerated |
|---|---|---|---|---|
| F-1 | `grep -rn def src/aioloxone/structure` | allow | allow | deny |
| F-1 | `rg -n "" src/aioloxone/structure` | allow | allow | deny |
| F-1 | `grep -rn imported src/aioloxone/structure` | allow | allow | deny |
| F-1 | `cat src/aioloxone/structure/index.py` | deny | deny | deny |
| F-1 | `cat src/aioloxone/structure/nodes.py (rebuilt)` | allow | allow | allow |
| F-1 | `Grep {pattern:"def ",path:"src/aioloxone/structure"}` | allow | allow | deny |
| F-2 | `cat src/aioloxone/structure/index.py (no marker, no hash)` | allow | allow | deny |
| F-2 | `Read src/aioloxone/structure/index.py (no marker, no hash)` | allow | allow | deny |
| F-2 | `grep -rn def src/aioloxone/protocol/ll.py (no marker)` | allow | allow | deny |
| F-2 | `cat README.md (scope of the fail-closed)` | allow | allow | allow |
| F-2 | `git status (the lane still runs its gate)` | allow | allow | allow |
| F-3 | `git diff --name-only HEAD~1 (deviation 1)` | deny | deny | deny |
| F-3 | `git log --stat HEAD~1` | deny | allow | deny |
| F-3 | `git log --name-status HEAD~1` | deny | allow | deny |
| F-3 | `git log --name-only (no rev: HEAD is the anchor)` | allow | allow | deny |
| F-3 | `git show --stat` | allow | allow | deny |
| F-3 | `git log --oneline` | allow | allow | allow |
| F-3 | `git log --format=%h -3` | allow | allow | allow |
| F-3 | `git diff --name-only -- src/aioloxone/protocol/ll.py` | deny | allow | allow |

The lane is LANE-POST's shape: `.r3-forbidden` lists `src/aioloxone/structure/`
as a subtree, this lane rebuilt `structure/nodes.py` and the sibling
`structure/index.py` is the imported body, untouched.

**F-1 — one rebuild opened the whole package.** `still_derived_body` asked
whether *anything* under a listed directory differs from the anchor; the answer
flips as soon as the lane writes its own file there, and with it the whole
subtree became "not derived", so a directory walk printed the sibling lane's
imported `index.py`. The rule is now the review's: `git ls-tree -r <anchor> -- <dir>`
minus `git diff --name-only <anchor> -- <dir>` — the directory is derived while
**any** anchored path under it is still unchanged, and it stops being derived only
when all of them are rebuilt. Rows: the `G-1` block's five post-rebuild rows, run
*after* the lane fixture rebuilds `structure/nodes.py`, so the ordering
dependency itself is pinned. Non-vacuity: the middle column *is* the proof — put
the old one-line predicate back and those three rows answer `allow` again.

**F-2 — half the prompt's fail-closed was implemented.** A missing
`.r3-forbidden` only denied reads when the orchestrator had exported
`R3_FORBIDDEN_SHA256`, i.e. only once WP-G.1's dispatch exists; in the window
after `05`–`08` + `15` (before the dispatch and before patch `16`'s write
protection) `rm .r3-forbidden` reopened `src/` and `tests/`. The rule is now
prompt line 40 read literally: armed + missing list → deny, no exported hash
required. The review's weaker option — deny only when the lane is "recognisably a
lane", say `.r3-removal` present — was measured and rejected: before the removal
commit there is no `.r3-removal`, and that is exactly when every listed body is
still on disk. The fail-closed stays scoped to the derived tree — the same checkout still
reads its README and runs `git status`, because a lane that lost its list still
has to finish its gate — and a run that does not want it leaves `CLEAN_ROOM`
unset. Rows: the `$plain` block in `G-3`; test:
`test_a_lane_that_lost_its_forbidden_list_cannot_read_the_derived_tree`.

**F-3 — the path-listing flags were incoherent.** `git diff --name-only <rev>`
was refused because the list *is* the removal's footprint, while `log` answered
"names only" whatever it was given, so `git log --stat HEAD~1` and `git show
--stat` were allowed at the anchor. `--stat`, `--name-only` and `--name-status`
are now content-producing for `log` and `show` as well (`GIT_PATH_LIST_FLAGS`,
checked in `git_shape_denied` because neither subcommand has a worktree-vs-index
shape), and `content_producing` refuses them too — currently shadowed by the
shape rule, kept so the two agree if a shape is ever added. `--oneline` and
`--format=…` stay allowed: the lane must report commit ids. Rows: six in the
`G-2` block. The review accepted both declared deviations, so behaviour there is
unchanged and only the report's provenance sentence moved (above).

**F-4 — report accuracy.** All four corrections are in this file: the names-only
set now names `GIT_ALLOWED`'s nine entries and calls `ls-tree`/`blame` the
measured denies they are; the gate block is nine commands in eight lines; the
`git grep` provenance is patch `06`'s `HISTORY_REVISION`, not `08`'s, and the
`git grep -n pyproject` row that never existed is gone; and the meta-test
sentence names the two tests that actually replay `workdir` and the marker
fail-closed, with the case-script rows that pin the same states.

**Taken suggestions.** F-5: the budget tests pass `GUARD_TOKEN_BUDGET`
explicitly, and the knob is handed to patch `16` (see *Hand-offs*). F-6:
`budget_exit()` re-asks the budget at every point a mode answers "allow"
(`mode_writes`, both answer points of `mode_path`, the end of `mode_clean_room`),
so a mode that never reaches the token loop cannot answer late either; the case
script's `cat$tokens400` rows and the meta test still pin the denial itself.
F-7: the README `15` row now says *inert, at one more policy process per tool
call*, with the review's measured +50–125 ms on an unarmed session. F-8: the
index-copy deny reason spells its shape ASCII (`(:<path>)`), so a terminal that
mangles braces still prints a copyable example.

**Reported, not fixed here.** F-9: an unquoted mention of the reference's name in
any command text is denied — `echo PyLoxone is the old project` → **deny** in an
armed lane, while `git commit -m "… from PyLoxone …"` is an allow (as designed,
G-16) — because `segment_tainted` removes quoted spans before looking for the
name, so a bare word has no "is this a pattern or a location" answer left. The
behaviour is F.2's, inherited unchanged by this patch; the fix is one line in
`docs/rework/queue/RUN-R.3.md` telling the lane to quote the name, and that file
is WP-G.1's (WP-G.4 rewrites it), not this package's. This package only proves
the quoted form stays an allow. F-10 is owner sequencing, in the residual table.

## Files

| file | change |
|---|---|
| `docs/provenance/owner-patches/15-guard-clean-room-reads-v2.patch` | new — the patch: 4 protected files, 1741 lines, 57 hunks, `-U1`, delivered not applied; regenerated after the review round (it was 1644 lines / 56 hunks before F-1…F-3) |
| `docs/provenance/owner-patches/guard-clean-room-cases.sh` | rewritten: 250 rows, two lanes plus a marker-less `$plain` lane, the RUN-R.3 gate block, marker-tamper rows, budget rows, `workdir` rows, the post-rebuild subtree rows (F-1), the no-list/no-hash rows (F-2) and the path-listing rows (F-3); a wrong row prints the guard's own reason |
| `docs/provenance/owner-patches/README.md` | seventeen patch files, the `15` row (the subtree rule, the unconditional missing-list deny, the path-listing flags, the cost wording), the apply order `05 06 07 08 15`, the measured evidence and the two patch-`16` hand-offs |
| `tests/meta/test_guard_budget.py` | new — 7 tests: builds `HEAD` + `05 06 07 08 15` in a throw-away tree and replays it — budget deny/allow and its non-vacuity (with `GUARD_TOKEN_BUDGET` passed explicitly), the marker fail-closed with nothing exported (F-2), the per-call `workdir` (G-9), the plugin timeout, case-script coverage of all seven findings plus F-1/F-2/F-3, and the apply order both ways |
| `docs/rework/reports/WP-G.2.md` | this report |

The protected files themselves are **not** touched on this branch: they are
exactly as `main` has them.

## Hand-offs

Three things this package deliberately leaves to patch `16` (WP-G.3), named in the
README's `15` evidence block as well so the apply step cannot miss them:

- **writing `.r3-forbidden` and `.r3-removal`** — patch 15 only *reads* them and
  fails closed when they are wrong or gone;
- **`GUARD_TOKEN_BUDGET` on the list of guard switches the environment may not
  set** (review F-5): today it relaxes the wide-command budget from the host
  environment, which a lane cannot write, but the moment a lane can set an
  environment variable it becomes the cheapest way to disarm G-10;
- **`docs/provenance/**` in `protected-paths.txt`** — see the `F-10` row below.

## Residual risk

| id | statement |
|---|---|
| G-12 | A symlink or hard link *inside* the lane that reaches the reference body is invisible from argv. The sandbox (WP-G.1) closes it. |
| G-3 | A glob the shell expands (`grep x ../../py*/**`) is not a path a hook can see; an explicit path is denied, the expansion is not. The sandbox closes it. |
| split variables | `V=PyLox; cat "$V"one/README.md` reassembles at run time. `squashed` catches escapes, not variables. The sandbox closes it. |
| programs | `python3 tools/dump.py`, a heredoc program, `perl -e`, `node -e` read files no hook sees; `git grep` is now refused for exactly this reason, an arbitrary program is not. The sandbox closes it. |
| copies outside | `cp /outside/ref ./` is an in-lane write and is allowed; reading it back is judged where it is read. A copy placed outside by another process is out of reach of the hooks. |
| budgets | 150 tokens and 6 s are measured on this machine and are a ceiling, not a watchdog: a slower host can spend more wall time before the ceiling. The meta test pins the *cost*, not the wall clock. |
| G-7 | A marker forged to look intact, together with a forged anchor, is indistinguishable from a real one: the exported hash binds the file, and the anchor hash is the owner's. Patch `16` owns how the pair is written. |
| F-10 (owner sequencing) | `docs/provenance/**` is on no protection list: `protected-paths.txt` (patch `08`) names `scripts/guard/`, `.opencode/plugins/`, `AGENTS.md`, `uv.lock`, … and not this directory, so until patch `16` a lane can rewrite patch 15's own text, the README's apply order, and `guard-clean-room-cases.sh` — which is the probe RUN-R.3's preflight runs (`RUN-R.3.md:220`). What is new since this patch was first written is the sequencing: `wp/G.4-gate-hardening` is merged, and its blocking gate reads the pin `docs/provenance/prerewrite-rev` and refuses to trust the working-tree copy for anything else, so a lane-writable file is now load-bearing for the gate. **Owner action:** land patch 16's `docs/provenance/**` addition before or with the step that puts `prerewrite-rev` in `main`'s apply order (or add `docs/provenance/` to `protected-paths.txt` in that same step). Patch 15 neither creates nor worsens this — it adds files to a directory that is already unprotected — and it cannot fix it inside its scope. |
| `read:` of a gate output | `guard_paths.sh` allows a *read* of `README.md`/`pyproject.toml`/`uv.lock` and refuses a write (patch `08`'s rule). That is what the gate block needs; if the owner wants those reads refused too, it is `08`'s rule to change, not this patch's. |

## Not done here

- Nothing is applied: patches `05`, `06`, `07`, `08` and `15` are not applied, and
  no protected file differs from `main`.
- No sandbox (WP-G.1), no hash manifest (WP-G.3), no runbook rewrite (WP-G.4), no
  gate changes.
- `tests/meta/test_agent_files.py` replays `0[5-8]-*.patch` only, so patch `15` is
  covered by `tests/meta/test_guard_budget.py` instead of that pattern; broadening
  the pattern is the owner's call along with the apply.
