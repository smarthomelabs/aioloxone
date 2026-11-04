# WP-H.0 — main test unblock: guard meta tests read the applied-patch world

Branch `wp/H.0-main-test-unblock` off `main` (66d6276). Scope: `tests/meta/test_guard_budget.py`
and `tests/r3/test_guard_patch17.py` only. No `scripts/**`, `docs/provenance/**` or other
protected file was touched.

## The failure

Seven deterministic failures (4 + 3). Both modules rebuilt "HEAD plus the owner patches"
by forward-applying patches 05–08/15(/17) onto a `git archive HEAD` tree — but `ec3e6f1`
applied 05–08, 15, 16, 18, 10 (and `a3771f9` applied 09) onto main, so the replay met its
own output (`already exists / does not apply`). REVIEW-G.3 pre-flagged this: the fix site
is the meta tests.

## The applied world, and what each test now measures

The world on main is mixed: the chain 05–08 + 15 is applied (plus 16, 18, 10); patch 17 and
11–14 are still delivered, not applied. Both modules now detect the world through
`_chain_applied()` — patch 15's `PATH_TOKEN_BUDGET` marker in the committed
`scripts/guard/_policy.py`; since 15 only applies on top of 05–08, its presence means the
whole chain landed — following the pattern `ec3e6f1` set for its two sibling tests.

`tests/meta/test_guard_budget.py`:

- `test_a_lane_that_lost_its_forbidden_list_cannot_read_the_derived_tree` — the G-3/F-2
  rule (missing `.r3-forbidden` closes `src/` and `tests/`, README and `git status` stay
  allowed) is now asked of the committed guard, patch 16 included: a strict superset of the
  post-05-08+15 window it was hunted in, so the rule must survive the dispatcher landing.
- `test_a_workdir_outside_the_lane_is_a_denial` — the G-9 per-call `workdir` judgement,
  same applied tree.
- `test_a_command_wider_than_the_budget_is_denied_not_answered_late` — the G-10 budget
  (50 paths allowed, 400 denied with "guard budget exceeded … times out") on the applied
  guard; `GUARD_TOKEN_BUDGET` is still passed explicitly, and patch 16 denies the *name*
  inside command text, not the orchestrator's own environment, so the knob still turns.
- `test_the_guard_patches_apply_in_the_numbered_order` — still hunts the order claim
  ("15 needs all of 05–08"), which requires an un-patched tree: base `PRE_APPLY_BASE =
  "ec3e6f1^"`, the last commit before the chain landed. 05→08 replay there cleanly, 15
  applies only after them and refuses the bare tree (its context is the chain's output).
  While a checkout predates the application the old base (HEAD) is used, so the test is
  world-agnostic.

The three behaviour tests keep the original rebuild (`HEAD` + chain) on un-applied
checkouts, so nothing was weakened for a tree that lacks the patches.

`tests/r3/test_guard_patch17.py` (patch 17 is the held one, so before/after is HEAD / HEAD+17;
`git apply --check` confirms 17 lands cleanly on the applied HEAD):

- `test_the_file_url_hole_is_open_before_17_and_closed_after` — the G-8 `file://` hole is
  open on committed HEAD (17 unapplied) and closed by 17; inert without `CLEAN_ROOM`; an
  MCP path read stays allowed. The before-world is now the committed guard + patches
  16/18/10, so the hole is proven open *despite* the later patches.
- `test_settings_after_17_route_mcp_and_sandbox_the_window` — unchanged target (the tree
  after 17), now built as HEAD+17 instead of a five-patch replay.
- `test_patch_17_is_part_of_the_numbered_order` — reverse-apply check still proves 17 is
  byte-what it claims; the chain-free half uses `PRE_APPLY_BASE`, because HEAD is no
  longer chain-free (17 applies to HEAD cleanly — demonstrated in scratch).

## Non-vacuity (defect reintroduced once per test, scratch clone of the fixed tip)

Scratch: `git clone` of `wp/H.0-main-test-unblock` @ 598ced4 into a scrubbed scratch dir;
one defect committed per run; the *real* (fixed) test run against it; transcripts in
`$SCRATCH/H0-nonvac/runs/T*.txt`. The guard trees are `git archive HEAD`, so each defect
was committed in the scratch repo. After each run: `reset --hard 598ced4` + `clean -fd`.

| # | Test | Defect reintroduced | Result |
|---|---|---|---|
| T1 | lost-forbidden-list | `_policy.py`: missing-list `elif clean_room_armed():` → `elif False:` | FAILED — "a derived-tree read with no list must be denied … assert 0 == 2" |
| T2 | workdir-outside | `_policy.py`: `under_or_sibling(cwd, lane)` → `True` (rule inert) | FAILED (1 failed in 1.57 s) |
| T3 | budget-denies-wide | `_policy.py`: `TOKENS_JUDGED > PATH_TOKEN_BUDGET or …` → `… spent …` only | FAILED (1 failed in 1.74 s) |
| T4 | numbered order (meta) | test base `PRE_APPLY_BASE` → `"HEAD"` (replay meets its own output) | FAILED — `error: scripts/guard/_policy.py: already exists` |
| T5 | file:// hole | patch 17: matcher `startswith("file://")` → `startswith("loxone://")` | FAILED — "patch 17 must deny the file:// URL … assert 0 == 2" |
| T6 | settings/sandbox | patch 17: sandbox `"enabled": true` → `false` | FAILED (sandbox assert) |
| T7 | stacking order (r3) | test base `PRE_APPLY_BASE` → `"HEAD"` (17 applies to applied HEAD) | FAILED — "17 must NOT apply on a chain-free tree … assert 0 != 0" |

T5 was first attempted with a trailing comment inside the patch hunk, which produced a
`SyntaxError` in the delivered `_policy.py` (wrong failure reason); it was redone
comment-free so the deny assertion itself fails. Controls: all 7 pass on the un-defected
scratch tip; `ec3e6f1^` proven as base (05→08 apply, 15 --check fails bare / passes after
05–08, 17 --check fails bare); the three behaviour rules spot-checked by hand against the
HEAD tree before the edit.

## Validation

- `uv run --no-sync pytest` — **1873 passed**, 0 failed (79 s).
- `uv run --no-sync prek run --all-files` — every hook Passed (8 skipped for no files).
- `uv run --no-sync mypy` — Success, 127 source files (strict).
- `uv.lock` untouched; worktree clean.
