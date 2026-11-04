# WP-G.1: lane isolation — the orchestrator removes, pins and sandboxes before the host starts

**Package:** WP-G.1 · queue: `docs/rework/queue/G-QUEUE.md` · prompt:
`docs/rework/prompts/WP-G.1-lane-isolation.md`
**Branch:** `wp/G.1-lane-isolation`, based on `main` `a14db66`
**Owner patch:** `17-r3-window-mcp-and-sandbox.patch`, **delivered not applied**
**Findings:** G-3 (orchestration half), G-4, G-7 (structural half), G-8, G-14
(runbook half), G-15 (refusal + checklist)
**Session:** without `CLEAN_ROOM`; no reference source and no `legacy/` body was
read — denied-root probes are `test -r` on READMEs only, and directory listings
are asked only where the OS denial is the expected answer.
**Date:** 2026-11-04

## Summary

R.3 dispatch is a script now: `scripts/r3/dispatch.sh <lane>` runs on the
orchestrator side, **before any host starts**, and performs the whole lane setup
the old runbook did by hand — refusing the shared-checkout states that have
already corrupted this repository, creating the worktree, regenerating the audit
into `.r3-forbidden`, **making the removal commit itself**, writing
`.r3-removal` and `.r3-targets`, sealing all three at mode 444, and printing a
host start line that arms `CLEAN_ROOM=1` for that lane only, pins the control
files by hash (`R3_FORBIDDEN_SHA256`, `R3_REMOVAL`, `R3_PREREWRITE`) and connects
**no MCP server**. `--gate <lane>` runs the lane's blocking provenance gate
outside the sandbox, where the reference is readable, so the binding verdict is
never a message the lane must receive (G-4). For G-7's structural half the lane
host runs inside an OS read sandbox — the Claude Code sandbox block in patch 17,
and a Seatbelt profile (`scripts/r3/sandbox.sb`) that wraps OpenCode whole; the
probe (`scripts/r3/sandbox-probe.sh`) passed on the real machine against every
denied root. Patch 17 additionally routes `mcp__.*` tool input through
`guard_paths.sh` and denies `file://` paths in tool payloads while armed (G-8's
measured hole). `docs/rework/queue/RUN-R.3.md` was rewritten to match: Step 1
reads the committed interface instead of performing a removal; the preflight
pins the lane to what dispatch wrote; the integration smoke got its
`worktree remove` trap (G-14); a Cleanup section closes the runbook; the owner
checklist names the current strays.

## What each finding does now

| Finding | What closes it | Where |
|---|---|---|
| G-4 (blocking) | The removal commit is made by dispatch before the host starts; `.r3-removal` and `.r3-targets` exist at start; the binding gate verdict is the orchestrator's `--gate` run, not a hand-off | `dispatch.sh` steps 3–5, `--gate`; `gate.sh`; RUN-R.3 Step 1, Gate, Cleanup |
| G-3 (orchestration half) | The three control files are written only by dispatch, sealed 444, and pinned in the host environment (`R3_FORBIDDEN_SHA256`); the preflight compares the hash and `git merge-base --is-ancestor "$R3_REMOVAL" HEAD`; the write rule itself is patch 16's (WP-G.3) | `dispatch.sh` steps 3–5; RUN-R.3 preflight |
| G-7 (structural half) | OS read sandbox: Claude's native `sandbox` block (patch 17) and the Seatbelt profile; the gate's reference read runs outside it | patch 17; `sandbox.sb`, `sandbox-run.sh`, `sandbox-probe.sh`; `gate.sh` header |
| G-8 (blocking) | Patch 17: `mcp__rea` / `mcp__chrome-devtools` / `mcp__claude-in-chrome` / `WebFetch` / `WebSearch` denied in both agent configs; `mcp__.*` runs `guard_paths.sh`; `_policy.py` denies `file://` under path/url-shaped payload keys when armed; the preflight demands no MCP server connected | patch 17; `dispatch.sh` start lines; RUN-R.3 preflight |
| G-14 (runbook half) | dispatch refuses on prunable/stray worktrees and `core.bare != false`; the smoke block traps `worktree remove`; Cleanup + checklist name today's three strays | `dispatch.sh` refusal block; RUN-R.3 checklist 1, smoke, Cleanup |
| G-15 (owner action) | dispatch refuses while the shared checkout is not on `main` — measured against the **real** checkout, still parked on `wp/A.2-day-wip`; the checklist names `.wt/main` as what blocks the switch | `dispatch.sh`; RUN-R.3 checklist 1 |

## 1. `scripts/r3/dispatch.sh` — the transcript, real and throw-away

### 1.1 Against the real shared checkout — the refusal is the proof

`scripts/r3/dispatch.sh --dry-run protocol` on this machine, unmodified state:

```
dispatch: REFUSED: the shared checkout /Users/<owner>/github/aioloxone is on branch 'wp/A.2-day-wip', not 'main' — switch it first (owner checklist, RUN-R.3 step 1); git holds 'main' in exactly one checkout, so retire any worktree that currently holds it
exit=2
```

That is finding G-15's recorded state, re-measured live: the script that R.3
must use refuses to run in it, and names what to do. The live `git worktree
list` also shows exactly three trees outside the shared checkout — the same
three the checklist now names (`$TMPDIR/opencode/G.2/aioloxone` detached
`dce0cd0`, `$TMPDIR/opencode/G.3/aioloxone-05-08-15` detached `a14db66`,
`~/github/wt/aioloxone-main` detached `cdcfdce`) — so even after the switch, the
stray refusal fires until they are removed. `core.bare` measured `false`
(healthy).

### 1.2 Throw-away repository — dry run then real run

A throw-away shared checkout (`main`, one lane row `alpha`, audit with one
Ported, one Clean, one Exposed path; `R3_AUDIT_MD` as the offline seam; git
environment scrubbed as in `tests/provenance/git_env.py`). Dry run, condensed:

```
dispatch: lane 'alpha', base 'main', shared '<tmp>/run/shared'
DRY  echo '.wt/' >> <tmp>/run/shared/.git/info/exclude        (and .r3-forbidden, .r3-removal, mutants/)
DRY  git -C <tmp>/run/shared worktree add <tmp>/run/shared/.wt/R.3-alpha -b wp/R.3-alpha main
DRY  parse .r3-forbidden from R3_AUDIT_MD=<tmp>/audit.md
DRY  git rm the row's derived paths (from .r3-forbidden ∩ row) — no file opened
DRY  git commit --no-verify -m 'refactor(alpha): remove derived implementation (WP-R R.3)'
DRY  write .r3-removal (the removal commit id), then .r3-targets (git ls-files of the row)
DRY  chmod 444 .r3-forbidden .r3-removal .r3-targets
… prints both start lines (Claude --strict-mcp-config / OpenCode under sandbox-run.sh),
  the NIT-2 line (non-lane runs leave CLEAN_ROOM unset) and the --gate reminder …
exit=0
```

and nothing on disk changed (`git status` clean, no `.wt/`). The real run
against the same fixture:

```
exit=0
-- worktree branch:            wp/R.3-alpha
-- removal commit:             00201b8 refactor(alpha): remove derived implementation (WP-R R.3)
                                src/pkg/a.py    | 1 -
                                tests/test_a.py | 1 -
                                2 files changed, 2 deletions(-)
-- control files:              -r--r--r-- .r3-forbidden  .r3-removal  .r3-targets
-- .r3-forbidden:              header line, src/pkg/a.py, tests/test_a.py
-- .r3-removal:                00201b83586a4d213488602c468bc216e50e9b08
-- .r3-targets:                src/pkg/keep.py
-- src/pkg/keep.py still present (Clean file named by the row: the audit decides)
-- exported pins:              R3_FORBIDDEN_SHA256=f61a9a25…cd2f60  (recomputed from the file: identical)
                              R3_REMOVAL=00201b83…50e9b08          (= HEAD of the lane branch)
                              R3_PREREWRITE=7de6aed                 (the committed pin)
```

The removal commit holds **exactly** the row's Ported/Exposed paths: the row
also names `src/pkg/keep.py`, which stays because the audit calls it Clean.

### 1.3 The `--no-verify` call-out

The removal commit is made with `--no-verify`. The prek fast-tests hook runs the
whole fast suite over any tree it is asked to judge, and a tree whose lane files
are deleted-but-not-yet-rebuilt cannot pass one **by construction** — that state
*is* the removal commit. It is the orchestrator's commit, outside every session;
a **lane** may not skip hooks (patch 16 denies `-n` there, finding G-6), and the
binding checks are `--gate` at report-done and the review. This is a G.3-adjacent
 judgement a reviewer should look at squarely.

## 2. The sandbox: measured mechanism, then the probe

| Host (measured on this machine) | MCP containment | Read sandbox |
|---|---|---|
| Claude Code 2.1.280 | `--strict-mcp-config` + `--mcp-config '{"mcpServers":{}}'` exist and connect nothing | native `sandbox` settings block (patch 17): **Bash commands only** — Read/Edit/MCP/hooks run *outside* it, held by patches 07/17 denies and the `mcp__.*` hook |
| OpenCode 2.2.0 | no strict-MCP flag exists; containment = patch 17's `opencode.json` tool denies + the preflight's "no server connected" check | no sandbox block exists; the Seatbelt profile wraps the **whole host process**, bash and file tools alike |

`scripts/r3/sandbox.sb` (rendered per lane by `sandbox-run.sh`) denies reads
under: the reference checkout (`AILOXONE_REFERENCE_REPOSITORY`, default
`~/github/PyLoxone`), every `*/legacy/`, the shared checkout's
`src`/`tests`/`dist`/`legacy`, every `.wt/*` **except** the lane, the scratch
worktree root (`~/github/wt`) and the user MCP config (`~/.claude.json`); it
allows the lane, `docs/`, the spec tree and the PDF cache, and keeps the usual
process/tmp allowances. Nested `sandbox-exec` profiles work on this host
(measured rc=0), so the profile can also wrap claude when the window runs
without patch 17's block. Seatbelt profiles cannot allow-list a package index by
hostname, so **network policy stays with patch 17's host-native deny list plus
the machine proxy** — documented in the profile and the dispatch output.

### 2.1 Real-machine probe — sandboxed run

`R3_LANE_DIR="$PWD" bash scripts/r3/sandbox-probe.sh G.1` (lane = this
worktree; probes are `test -r` on READMEs and `ls` on denied directories —
nothing is ever opened):

```
probe OK      deny-read ~/github/PyLoxone/README.md — unreadable, as it must be
probe OK      deny-read ~/github/aioloxone/legacy/README.md — unreadable, as it must be
probe OK      deny-read ~/github/aioloxone/.wt/G.1/legacy/README.md — unreadable, as it must be
probe OK      deny-read ~/github/aioloxone/.wt/main/README.md — unreadable, as it must be
probe OK      deny-read ~/github/wt/aioloxone-main/README.md — unreadable, as it must be
probe OK      deny-read ~/.claude.json — unreadable, as it must be
probe OK      deny-list   ~/github/aioloxone/src   — Operation not permitted
probe OK      deny-list   ~/github/aioloxone/tests — Operation not permitted
probe OK      deny-list   ~/github/aioloxone/dist  — Operation not permitted
probe OK      allow-read  <lane>/README.md — readable, as it must be
probe OK      allow-read  <lane>/docs/spec/README.md — readable, as it must be
probe OK      allow-dir   ~/Library/Caches/pyloxone — readable, as it must be
sandbox-probe: every denied root denied, every allowed target readable
probe exit=0
```

### 2.2 The same probe with `--no-sandbox` — non-vacuity control

```
control OK    deny-read ~/github/PyLoxone/README.md (readable outside the sandbox, as the probe assumes)
control OK    deny-read ~/github/aioloxone/legacy/README.md (…)
control OK    deny-read …/.wt/main/README.md (…)
control OK    deny-read ~/.claude.json (…)
control OK    deny-list   ~/github/aioloxone/src (listable outside the sandbox, as the probe assumes)
control OK    deny-list   …/tests, …/dist (…)
sandbox-probe: control run — every probe target is readable without the sandbox
control exit=0
```

Every target exists and is readable without the sandbox, so the denials above
are the sandbox speaking, not missing files.

## 3. Owner patch 17 — delivered, measured, not applied

Content (one `diff -U1` patch, four files): `.claude/settings.json` denies
`mcp__rea`, `mcp__chrome-devtools`, `mcp__claude-in-chrome`, `WebFetch`,
`WebSearch` (WebFetch also out of `ask`), runs the `mcp__.*` matcher through
`guard_paths.sh`, and adds the `sandbox` block (enabled, `failIfUnavailable`,
`allowUnsandboxedCommands:false`, deny-read roots, `allowRead: ["."]`, network
= the package index only); `opencode.json` gains `permission.webfetch: deny` and
the `rea_*` / `chrome-devtools_*` / `claude-in-chrome_*` / MCP-server tool
denies; `scripts/guard/_policy.py` gains `file_url_denied` — denies `file://`
under `url`/`href`/`uri`/`file_path`/`filePath`/`path`/`notebook_path` when
`clean_room_armed()`, called first in `mode_path`; `guard_paths.sh` gains the
documentation hunk. `_lib.sh` needed **no** hunk (measured).

### 3.1 Apply matrix (throw-away `git init` trees from this branch's HEAD `a14db66` base; `09` is `uv.lock`-only)

| chain | `git apply --check 17` |
|---|---|
| `05 06 07 08 09 15` | **clean** (full apply too — the prompt's verification chain exits 0) |
| `05 06 07 08 15` | **clean** |
| `05 06 07 08` | clean (stacks without `15`) |
| `05 06 07` | clean (stacks without `08`) |
| `05 06` | **rejected** — `.claude/settings.json:41 patch does not apply` (needs `07`'s read-deny lines) |
| pristine `main` | **rejected** |

The patch text also went through this repository's own `trailing-whitespace`
hook, which stripped the single blank context line — the documented behaviour in
this directory's README ("every patch here uses one line of context"). The
matrix above, the byte-identity below, the reverse check and all 17 `tests/r3`
tests were **re-measured on the stripped bytes** that are committed, after the
hook fired.

### 3.2 Byte identity and reverse check (on the stripped patch)

Applied `05 06 07 08 09 15 17` tree vs the tree the hunks were generated from:

```
a7a884171bb4e141e8ccd23555c774978cfdb79c84ab91458bd28dc9a5a76262  .claude/settings.json
0728c2029630e43456cdd4545adaa4f777e8b45e21564d3952c3fcc4fbb92cb9  opencode.json
ac91ce22877cbe71d5c5b6d38d1a9e41335d9f37f4c1454481628eac806ff119  scripts/guard/_policy.py
12898c7167110b75195ec59929e1f63e05b81fe636cfbd36e6187521d7a066ae  scripts/guard/guard_paths.sh
```

All four equal the generating tree's values; `git apply -R --check` passes on
the applied tree; the tree was then removed (`worktree remove`/`rm -rf`, and the
scratch measurement trees `g1measure`, `g1measure2`, `wtcheck` from earlier runs
are gone — `git worktree list` on the shared checkout shows only the managed set
plus the three pre-existing strays the checklist names).

### 3.3 Behaviour and the case scripts on the applied tree

`bash docs/provenance/owner-patches/guard-push-cases.sh`,
`guard-clean-room-cases.sh` and `protected-files-cases.sh` all pass on
`05`–`08`+`15`+`17` (each "all … behave"). The new rule's measured pair,
replayed from HEAD by `tests/r3/test_guard_patch17.py`:

* `mcp__chrome-devtools__navigate_page` with `{"url": "file:///tmp/anywhere/README.md"}` →
  **exit 0** on `05 06 07 08 15` (G-8's hole: no path key, the old path mode
  waved it through), **exit 2** after `17` naming the `file://`, and **exit 0**
  after `17` with `CLEAN_ROOM` unset (inert unless a lane arms it);
* an in-lane MCP path read (`mcp__rea__inspect_artifact path:README.md`) stays
  allowed after `17` — the hunk denies URLs and foreign paths, not the tool.

**Stacking note for the owner:** `17`'s `_policy.py` hunk sits in `mode_path`.
If patch 16 (WP-G.3) edits that region, re-stack `17` on the merged guard —
`git apply --check`, never `-3`. Recorded in the owner-patches README.

## 4. RUN-R.3 — what moved and why

| Section | Now |
|---|---|
| lead paragraph | dispatch is `scripts/r3/dispatch.sh`; "a step `dispatch.sh` does not perform is a step this runbook no longer has" |
| checklist 1 | names the parked branch **and** that `.wt/main` holding `main` blocks `switch main` (git holds a branch in exactly one checkout); names the three registered strays with their detached revs and gives the `worktree remove` + `worktree prune --dry-run` block |
| checklist 2 | apply order gains `15` **then** `17` (measured chain), and `17` joins `02b`/`07` as the R.3-window trio reverted in R.4 |
| checklist 3 | case scripts + meta measured green on `…15 17`; the `file://` pair named |
| checklist 5–6 | dispatch itself reads the reference (report-only gate + audit) and `R3_AUDIT_MD` is the override; wave 0 dispatches by script |
| lane table note | the lane-map corrections (new `transport` row etc.) are **cited** to `WP-G.10.md` §2, not pasted; `dispatch.sh` parses this table verbatim, so an unpasted `transport` lane is refused |
| Lane setup | replaced by dispatch.sh steps 1–6, both measured start lines, the `--gate` rule, and the **NIT-2** line: non-lane runs leave `CLEAN_ROOM` unset |
| Preflight | adds `core.bare = false`, "no MCP server connected" (`claude mcp list` / `opencode mcp list`), `shasum -a 256 .r3-forbidden` = `$R3_FORBIDDEN_SHA256`, `git merge-base --is-ancestor "$R3_REMOVAL" HEAD` |
| lane prompt | Step 1 = removal already committed, verify, read the interface snapshot; **F-9** line (an unquoted mention of the reference name in command text is denied — quote it or say *the reference*); gate block: `chmod u+w .r3-targets` before the refresh, `--prerewrite 7de6aed` kept **identical to `run_gate.sh --help`** (WP-G.4's S2 test pins the three — help, runbook, pin — to move together; the lane's env carries the same value as `$R3_PREREWRITE`), `--gate` as the binding verdict, sandbox expected-shape for the reference scan |
| integration smoke | `trap 'git -C ~/github/ha-loxone-miniserver worktree remove --force "$S"' EXIT`, "run as one shell", and the note that the stray lives in the **integration** repo's list (G-14) |
| Cleanup (new) | `--gate` first, then `worktree remove`, `worktree prune --dry-run`, branch removal only post-merge, and the integration `worktree list` check |

**Sequencing disclosure:** the first version of the new gate block printed
`--prerewrite "$R3_PREREWRITE"`; the full suite's
`tests/provenance/test_run_gate.py::test_the_help_lane_command_block_is_the_runbooks_gate_block`
(finding, not test defect) requires the runbook's last three block lines to
equal `--help`'s commands literally. Fixed and folded into the runbook commit
(`git commit --fixup` + autosquash); the runbook commit is therefore `64e1378`,
not the original `ea30119`.

## 5. Tests and non-vacuity

`uv run --no-sync pytest tests/r3 -q` → **17 passed**:

| id | pins |
|---|---|
| `test_refuses_while_the_shared_checkout_is_not_on_main` | G-15, alone; no worktree left behind |
| `test_refuses_when_core_bare_is_true` | G-14, alone |
| `test_refuses_on_a_stray_worktree_outside_the_shared_checkout` | G-14 stray, alone |
| `test_refuses_on_a_prunable_worktree` | G-14 prunable, alone |
| `test_dry_run_writes_nothing` | `--dry-run` purity |
| `test_dispatch_writes_the_three_control_files_read_only` | G-3: 0444 modes |
| `test_removal_commit_carries_exactly_the_row_derived_paths` | G-4: removal = audit ∩ row; Clean stays |
| `test_start_line_exports_the_pins` | `R3_FORBIDDEN_SHA256`/`R3_REMOVAL`/`R3_PREREWRITE`, no-MCP flags |
| `test_unknown_lane_and_existing_lane_are_refused` | lane table is the contract; one setup per lane |
| `test_non_vacuity_of_the_pinned_checks[core.bare]` | mutant script with the bare check neutered → **this** test fails |
| `test_non_vacuity_of_the_pinned_checks[chmod]` | mutant `chmod 644` → the mode pin fails |
| `test_the_file_url_hole_is_open_before_17_and_closed_after` | patch 17's behaviour both directions + inert unarmed + in-lane MCP read still allowed |
| `test_settings_after_17_route_mcp_and_sandbox_the_window` | the JSON the hooks actually load after 17 |
| `test_patch_17_is_part_of_the_numbered_order` | order both ways: clean after `05`–`08`+`15`, rejected without them |
| `test_control_run_finds_every_probe_target_readable` | probe non-vacuity control (§2.2) |
| `test_sandbox_denies_every_root_and_keeps_the_lane_readable` | §2.1 semantics on a fixture root |
| `test_removing_one_deny_line_opens_exactly_that_root` | profile non-vacuity: drop one deny line → exactly that root opens |

Non-vacuity of the guard patch itself (§3.3) is the before/after pair run
against both trees; the mutations touch throw-away copies, never repository or
shared files.

## 6. Hand-offs and residuals

* **To WP-G.3 (patch 16):** writes of `.r3-forbidden`/`.r3-removal` and the
  lane-side `-n` ban are 16's rules; dispatch already makes tampering visible
  (444 + hash pin) and this package's README row records the `mode_path`
  stacking risk. The `README.md` count sentence: this branch says "Eighteen"
  (05–15 + 17); when 16 merges too the number is nineteen — the orchestrator
  resolves the collision, and both branches change the same sentence.
* **To the owner:** checklist step 1 exactly as now written — retire `.wt/main`
  (or detach it), `switch main` on the shared checkout, remove the three named
  strays, `worktree prune --dry-run` quiet, apply `15` then `17` (README order),
  and start lanes only via `dispatch.sh`.
* **Seatbelt network:** hostname allow-listing is not expressible in the
  profile; package-index access rides patch 17's host-native network policy. If
  the owner drops patch 17, a lane builds offline or through the proxy only —
  accepted, documented in `sandbox.sb`.
* **OpenCode MCP containment** is deny-list + preflight check, not a strict
  flag: measured, no such flag exists in 2.2.0. A future OpenCode with
  strict-MCP support should replace the `opencode mcp list` preflight line.
* The dispatch removal commit's `--no-verify` (§1.3) is the one place this
  package skips hooks, orchestrator-side, with the reason in the script header.

## 7. Verification

```
$ tmp=$(mktemp -d)/v && git worktree add --detach "$tmp" HEAD -q \
    && ( cd "$tmp" && for p in 05 06 07 08 09 15 17; do git apply docs/provenance/owner-patches/$p-*.patch || exit 1; done )
applied 05 … applied 17            # exit 0
$ git worktree remove --force "$tmp"

$ bash scripts/r3/dispatch.sh --dry-run protocol
REFUSED … wp/A.2-day-wip           # exit 2 — the real G-15 state; throw-away full dry+real runs in §1

$ uv run --no-sync pytest tests/r3 tests/meta -q --no-cov
49 passed in 10.84s
$ uv run --no-sync pytest -q                          # 1856 on base + 17 new, no drift
1873 passed in 75.26s
$ uv run --no-sync prek run --all-files
every hook Passed (0 Failed)
$ git log main..HEAD --format=%B | grep -nE "^(Co-Authored-By|Assisted-by|Signed-off-by|Generated-by|AI-)"
(no output — exit 1)
$ git diff --name-only main..HEAD -- .claude/settings.json opencode.json scripts/guard .opencode AGENTS.md pyproject.toml uv.lock .github
(empty)
$ .claude/settings.json / opencode.json vs main: sha256-identical (1f86570b…, 1d0fb752…)
$ git status --short
(empty; uv.lock restored after every uv run — uv run --no-sync throughout)
```

The prompt's chain is written against `main`; since patch 17 exists only on
this branch, the throw-away worktree was taken from `HEAD` — the guard files it
touches are byte-identical to `main`'s, so the measurement is the same.

## 8. Reviewer: how to falsify this package

1. **Refusals:** in a throw-away repo (scrub `GIT_*`, `GIT_CONFIG_GLOBAL=/dev/null`,
   never `git commit` inside a shared worktree) reproduce §1.1 — flip only the
   branch, only `core.bare`, only a stray, only a prunable: each alone must
   exit 2 naming itself, and none may write anything (`test_dry_run_writes_nothing`
   is the fourth face).
2. **Removal purity:** add a Clean file named in the row and an audit-marked
   Ported file **not** in the row; the removal commit must contain neither more
   nor less than audit ∩ row.
3. **Hash pin:** `shasum -a 256` of the written `.r3-forbidden` must equal the
   exported `R3_FORBIDDEN_SHA256` in the start line, byte for byte.
4. **Patch 17:** rebuild §3.1/§3.2 from this branch; the §3.3 pair is one
   `guard_paths.sh` payload each way. The `file://` denial must stay inert with
   `CLEAN_ROOM` unset.
5. **Sandbox:** §2.1 must exit 0 with no modification; §2.2 must exit 0 too —
   if any control line fails, a target went missing and the sandboxed run
   proved nothing.
6. **Runbook coherence:** `uv run --no-sync pytest tests/provenance/test_run_gate.py -q`
   re-pins the gate block to `--help`; `tests/meta` re-pins the agent configs;
   `grep -n 'Non-lane runs' docs/rework/queue/RUN-R.3.md` should find the
   NIT-2 line (dispatch.sh prints the same rule), and `grep -n 'unquoted' …` the F-9 paragraph.
