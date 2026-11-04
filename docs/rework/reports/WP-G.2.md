# WP-G.2: clean-room read rules v2

**Package:** WP-G.2 · queue: `docs/rework/queue/G-QUEUE.md` · prompt:
`docs/rework/prompts/WP-G.2-guard-read-rules-v2.md`
**Branch:** `wp/G.2-guard-read-rules-v2`, based on `main` `df26724`
**Owner patch:** `15-guard-clean-room-reads-v2.patch`, **delivered not applied**
**Findings:** G-1, G-2, G-3, G-7, G-9, G-10, G-16 (G-12 accepted as a documented
residual)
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
| G-1 reads | Reads are judged by the path they open: `checkout_top` compares paths the way the volume does (`fold`, `same_path`, `under_or_sibling`, with the volume's case behaviour detected once), a token is judged as its spelling *and* as everything the shell could expand it to (`derived_spelling`, `is_glob`), a directory is judged by what is inside it (`directory_search_denied`, `derived_locations`), and a body is still derived only while the working copy matches the removal commit (`still_derived_body`, directory entries compared as a subtree with one `git diff --name-only <anchor> -- <dir>`) | `forbidden_path`, `forbidden_working_copy`, `segment_forbidden`, `under_derived_tree` |
| G-2 git | `git` is parsed argv-wise with its options: the names-only set (`status`, `ls-files`, `ls-tree`, `rev-parse`, `add`, `commit`, `rm`, `blame`, …) is allowed, `diff`/`show`/`log`/`worktree list` are allowed in bounded shapes, everything else is denied. **Any** revision in a `diff` argv is denied — a path is asked of the worktree with `git diff -- <path>` — because at the anchor `git diff --name-only HEAD~1` prints exactly which files the removal deleted. `--cached`/`--staged` are denied (the index is not the worktree), `:path` index copies and any `$`/backtick the guard cannot see through are denied, and `git grep` is denied outright: it prints the matched *line* of every file it walks, so at the anchor it walks the derived bodies without ever being asked for them. `git add -f` and `git add <path>/.git/…` are denied; `git rm` stays allowed — it is the gate's removal command | `GIT_ALLOWED`, `GIT_SHAPED`, `git_shape_denied`, `content_producing`, `history_paths_denied`, `revision_allowed`, `segment_history` |
| G-3 global search and arming | A `grep`/`rg`/`ag`/`ack` that does not name an in-lane path is denied, with the gate's own exemptions; a search pattern is not a location (`search_patterns_denied`, `name_text`). Arming no longer needs the environment to survive a restart: `clean_room_armed()` is `CLEAN_ROOM=1` **or** the lane's own `.r3-forbidden`, `guard_bash.sh` calls the mode unconditionally, and the `_lib.sh`/`guard.ts` hosts fail closed when the marker is missing at arming time | `clean_room_armed`, `marker_state`, `segment_forbidden`; `_lib.sh`, `.opencode/plugins/guard.ts` |
| G-7 marker integrity | `.r3-forbidden` must list exactly the anchor, the removal and the derived paths; each entry must be a real entry of the session's own checkout; the removal must not be an ancestor of the anchor; every listed file or directory must still be derived there. Any mismatch — or an exported `R3_FORBIDDEN_SHA256` that the file does not match — denies reads under `src/` and `tests/` | `marker_state`, `marker_integrity`, `forbidden_entries`, `still_derived_body` |
| G-9 rewrites and where a path lands | The rules run on the raw text **and** on squashed text (backslash escapes, digits and separators removed), and percent-escapes are undone first, so `cat Py\Loxone/README.md` and `https://…/Py%6Loxone/…` are denied before `sh -c` rewrites them; a one-liner (`bash -c`, `python -c`, `node -e`, `perl -e`, `find -exec`) is denied under a clean-room run except the exact argv the runbook lists (`ONE_LINER_ALLOW`), and a program behind a wrapper is found past the wrapper's own flags. A relative path resolves against the **payload's** directory (`workdir` → `cwd` → `working_directory` → `$PWD`), and the lane itself is taken from where the *host* started the hook (`GUARD_ROOT`), never from the request: a lane read off the request would be the very directory the request is trying to reach. An explicit `workdir`/`cwd` outside that checkout is denied | `squashed`, `segment_oneliner`, `segment_tainted`, `tokens`, `cwd_outside_lane`; `_lib.sh: guard_field cwd`, `GUARD_CWD` |
| G-10 budgets and `workdir` | Two budgets on the host path: `PATH_TOKEN_BUDGET` 150 distinct path-shaped tokens (deduplicated per spelling and base by `TOKENS_SEEN`) and `TIME_BUDGET` 6 s, both ceilings **deny**, and `guard.ts` gained a 9 s `spawnSync` deadline that treats `ETIMEDOUT` or a null status as a denial rather than "no verdict". `guard_bash.sh` calls the clean-room mode unconditionally, so the policy decides whether it is armed | `budget_reason`, `judge_token`, `clean_room_armed`; `guard_bash.sh`; `.opencode/plugins/guard.ts: runGuard` |
| G-12 symlink (accepted residual) | A hard link whose destination leaves the session's checkout is denied; a link that stays inside the lane cannot be seen from argv | `segment_hardlink`, "not closed here" |
| G-16 false denials | The name rule matches the part of the path the command spelled (`name_scope`) and not the directory the lane happens to live in, a quoted argument is data for the *name* rule while layout patterns still match everywhere, a word that exists nowhere the segment runs is a pattern, and the lane's gate tools (`LANE_ARGV`, exact argv prefix) may walk the whole lane | `name_scope`, `unquoted`, `name_text`, `LANE_ARGV` |

**Two deliberate deviations from the prompt's wording.** First, the prompt lists
`git diff --stat <rev>` among the allowed shapes; `--stat`, `--name-only`,
`--name-status` and `--stat=…` next to a revision are exactly the F.2-pinned
deny (`git diff --stat HEAD~1`) and the G-2 leak, so any revision in a `diff`
argv is refused and the lane asks for paths with `git diff -- <path>`. Second,
patch `08` puts `git grep` on the read-only list and pins `git grep -n pyproject`
as a deny; since `git grep` prints file *content* it is a read under G-1, so
patch 15 refuses it outright and points at `grep`/`rg` with an in-lane path.
Both are visible as rows in the case script.

## What a lane can still do (G-16: the RUN-R.3 gate)

The gate block in `docs/rework/queue/RUN-R.3.md` is 28 commands and every one of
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

The case script is 233 rows: 165 must-deny and 68 must-allow, in two lanes —
LANE-PRE (the derived bodies present) and LANE-POST (a worktree at the removal
commit, the bodies rebuilt from `docs/spec/`). Three runs, all against the
delivered patch text:

| Run | Guard state | Result |
|---|---|---|
| 1 — new cases vs `05`–`08` | `05 06 07 08` only | 233 rows, **98 FAIL** (135 PASS) |
| 2 — new cases vs `05`–`08`+`15` | the patch text applied | 233 rows, **0 FAIL** |
| 3 — no `CLEAN_ROOM`, no exported markers | the patch text applied | 233 rows, **0 FAIL** |

Run 1 splits into **90 must-deny rows the old guard allows** (the holes) and
**8 must-allow rows the old guard denies** (the false denials that stopped the
lane's own gate):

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
  must-allow, so the budget row is not a coincidence of command length.
- `tests/meta/test_guard_budget.py` replays both halves against a tree it builds
  itself from `HEAD` + `05 06 07 08 15`, and asserts the plugin's timeout line,
  the `ETIMEDOUT`/null-status handling, that the case script carries rows for all
  seven findings, and the apply order in both directions.

**Byte identity.** Applying the delivered patch reproduces the source tree byte
for byte (`cmp` clean for all four files), and `git apply --check --reverse` is
clean in that tree, so the patch text is exactly what was measured.

## Measured behaviour

**Order matrix** (`git apply --check` on a tree at that base):

| base | patch 15 |
|---|---|
| `main` alone | **does not apply** (`_lib.sh` context, line 19) |
| `05 06` | **does not apply** (`_policy.py` context, line 436) |
| `05 06 07 08` | **applies cleanly** — the order the README and the meta test pin |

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

## Files

| file | change |
|---|---|
| `docs/provenance/owner-patches/15-guard-clean-room-reads-v2.patch` | new — the patch: 4 protected files, 1644 lines, 56 hunks, `-U1`, delivered not applied |
| `docs/provenance/owner-patches/guard-clean-room-cases.sh` | rewritten: 233 rows, two lanes, the RUN-R.3 gate block, marker-tamper rows, budget rows, `workdir` rows; a wrong row now prints the guard's own reason |
| `docs/provenance/owner-patches/README.md` | seventeen patch files, the `15` row, the apply order `05 06 07 08 15`, the measured evidence |
| `tests/meta/test_guard_budget.py` | new — builds `HEAD` + `05 06 07 08 15` in a throw-away tree and replays it: budget deny/allow and its non-vacuity, `workdir`, marker fail-closed, plugin timeout, case-script coverage of all seven findings, apply order both ways |
| `docs/rework/reports/WP-G.2.md` | this report |

The protected files themselves are **not** touched on this branch: they are
exactly as `main` has them.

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
| `read:` of a gate output | `guard_paths.sh` allows a *read* of `README.md`/`pyproject.toml`/`uv.lock` and refuses a write (patch `08`'s rule). That is what the gate block needs; if the owner wants those reads refused too, it is `08`'s rule to change, not this patch's. |

## Not done here

- Nothing is applied: patches `05`, `06`, `07`, `08` and `15` are not applied, and
  no protected file differs from `main`.
- No sandbox (WP-G.1), no hash manifest (WP-G.3), no runbook rewrite (WP-G.4), no
  gate changes.
- `tests/meta/test_agent_files.py` replays `0[5-8]-*.patch` only, so patch `15` is
  covered by `tests/meta/test_guard_budget.py` instead of that pattern; broadening
  the pattern is the owner's call along with the apply.
