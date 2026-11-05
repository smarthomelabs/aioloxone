# REVIEW-H.4 round 2 — `wp/H.4-dispatch-and-runbook` @ `cdb1c4a`

## Verdict: **MERGE-CANDIDATE**

All nine round-1 findings are closed (F1 verified mechanically *and*
end-to-end, not by reading), the re-rolled artefacts hash to what the report
claims, the chain applies clean with every PARITY line true against the
final bytes, and every gate reproduced on the final bytes. One nano-wording
note (§Notes), non-blocking.

Method note: unlike round 1 (static-only), everything round 1 marked NOT RUN
was run here in a detached worktree at `cdb1c4a` plus scratch clones outside
`~/github` with `GIT_*` scrubbed. Nothing was merged, pushed or published; no
Miniserver was contacted; no `CLEAN_ROOM` armed in the reviewing session
(only in child guard processes, as the tests do).

## Gate numbers (my runs, final bytes)

| gate | claim | my run |
|---|---|---|
| `uv run --no-sync pytest` | 1967 passed | **1967 passed** (164 s) |
| `uv run prek run --all-files` | green | **all hooks Passed** (incl. gitleaks, guard-parity, protected files, agent-file sync, fast tests) |
| `uv run mypy` | strict clean | **clean, 134 source files** |
| `tests/r3` alone | 111 | **111 passed** (101 s) |
| `tests/r3/test_guard_patch21_false_positives.py` | — | **11 passed** |
| `tests/r3/test_dispatch_lane_verify.py` | — | **14 passed** (0 skipped: `/bin/bash` here is 3.2.57, so the 20-run proof really ran) |

## Chain-apply + PARITY (check 3)

Fresh clone of `cdb1c4a` outside `~/github`, `GIT_*` scrubbed:

- `17 → 20 → 21 → 24`: `git apply --check` **CLEAN** and `git apply` **OK** at
  every step; final `git status` shows exactly the expected touched set.
- `git apply --reverse --check` on the full stack: **17, 21, 24 reverse
  cleanly** (20 does not — 21/24 rewrite its context; expected, the forward
  order is the shipped flow). 17 reversing cleanly over the whole stack is a
  mechanical proof that the final `_policy.py` carries patch 17's hunks —
  including the G-8 insertion — **byte-identical**.
- **All 11 PARITY.sha256 lines re-hash MATCH against the final tree**, incl.
  `_policy.py` `e78d8371…` and `guard_paths.sh` `12898c71…`.
- Patch file shas on disk: `21` = `c0c7641f4da5dcf120ec830327e6339db53d5aa1512e811b22b03e9e0b9867ce`,
  `24` = `89dc1c83eb6e3fcc402826639fa871d1dd6ce0bfd9d2becd7bf096321d539cd9`
  — identical to the report table (WP-H.4.md:98-99) and to the claimed
  `c0c7641f…`/`89dc1c83…`. Patch 24 touches exactly `scripts/r3/dispatch.sh`;
  patch 21 exactly the five files its report row names.

## G-8 end-to-end + non-vacuity (check 2, F1)

- **Mechanism.** `grep` over the re-rolled patch 21: **zero** mentions of
  `file_url_denied` or `file://` — not as `+`, `-` *or* context. Patch 17
  inserts the armed check at the **top** of `mode_path` (between
  `args = _args(_payload())` and the `raw = …` line); patch 21's two
  `mode_path` hunks (`@@ -2523,12` and `@@ -2546,6`) target the
  patterns/walk block mid-function and the region after `budget_exit`, so the
  G-8 region is never in a hunk and survives from the 17+20 base. The final
  chain tree has the function at `_policy.py:2585` and the armed call at
  `:2605-2608`.
- **End-to-end on the FULLY patched tree (17+20+21+24)**, guard invoked with
  `cwd` in a real lane repo (the `GUARD_ROOT`-fallback shape the tests use):
  armed (`CLEAN_ROOM=1`) `mcp__chrome-devtools__navigate_page` with
  `file:///…` under `url`, `href` and `uri` → **exit 2**, message names the
  URL and "every file:// URL is denied"; **unarmed** → exit 0; honest armed
  `Read README.md` in the lane → exit 0.
- **Non-vacuity.** Stripping the four-line armed url-check block from the
  chain-applied `_policy.py` (the round-1 defect) → armed `file://`
  **exit 0** (hole reopens); restoring the byte-identical file → exit 2
  again. (The round-1 patch bytes `4b3df018…` are gone from the branch, so
  the block-strip is the faithful simulation, as instructed.)
- `tests/r3/test_guard_patch21_false_positives.py` run in full: 11 passed,
  incl. the parametrised G-8 deny trio on the 17+20+21 tree (valid because
  patch 24 touches only `dispatch.sh`, verified above) and the
  every-PARITY-line test.

## Case-script corroboration (report claims I reproduced)

- Patched case driver on the chain clone (clean-clone conditions, `GIT_*`
  scrubbed): **341 PASS, 0 wrong, exit 0** — matches the report's
  "341 ok, 0 wrong". Its self-provisioning trap left nothing behind: no
  `.wt/main` directory, no registered worktree.
- `bash -n` clean on the patched `dispatch.sh` and the patched case driver
  under GNU bash 3.2.57.

## Per-finding closure

| # | ruling | where | my proof |
|---|---|---|---|
| **F1** (critical) | **CLOSED** | `21-r3-false-positives.patch` (region gone from the patch; zero mentions) | chain-apply + 17-reverse-clean + E2E deny×3 exit 2 / unarmed 0 / honest Read 0 + strip-reopen exit 0 (above) |
| **F2** | **CLOSED** | `24-…patch:46` names `tests/r3/test_dispatch_lane_verify.py::test_the_allow_list_in_both_scripts_stays_identical` | test exists at `test_dispatch_lane_verify.py:355`, passes |
| **F3** | **CLOSED** | `24-…patch:190`: `if name not in tracked_names:` (no `.exists()`) | `test_refuses_a_manifest_file_that_vanished_entirely` passes; **kill-test**: re-adding `and (lane_root / name).exists()` to the shipped patch bytes fails exactly that test (old untrack mutant still passes, as round 1 predicted) |
| **F4** | **CLOSED** | `test_guard_patch21_false_positives.py:371-377` hashes every PARITY line | test passes; independent recompute: all 11 lines match the chain-applied tree |
| **F5** | **CLOSED** | `RUN-R.3.md:101-104` vs patch 21 provisioning hunk (`21-…patch:53-79`) | wording now says: inside the clone it runs, `$primary/.wt/main`, local `main` from `origin/main`, **exit 2** without either, trap-removed — all four verified in the hunk and empirically (clean clone run passed, trap left nothing) |
| **F6** | **CLOSED** | report §What-changed 2 (`WP-H.4.md:34-37`) | r3-lane-commands block holds exactly **nine** commands; module collects **17** (9 parametrised + 8) |
| **F7** | **CLOSED** | `24-…patch`: no `git()` helper; verifier argv `lane, lane_dir, base_sha, audit_md` + `row_paths`, all read; `rm -f "$verify_script"` at `24-…patch:238` | grep + 14-test module exercises the dispatcher |
| **F8** | **CLOSED** | `test_dispatch_lane_verify.py:385-391` asserts major version == 3 | ran on `/bin/bash` 3.2.57 (test not skipped) |
| **F9** | **CLOSED** | `21-…patch:73` single `PROVISIONED_BRANCH=0`; `:55` fully-quoted `"${PROVISIONED_WT[@]+"${PROVISIONED_WT[@]}"}"` | grep + `bash -n` + the 341-row driver run |

## Regression scope + hygiene (checks 5-6)

- `git diff 145bc58..cdb1c4a --name-only` = **exactly** patches 21+24,
  `RUN-R.3.md`, `WP-H.4.md`, the two test modules — nothing else.
  `proposed-patches/README.md` and `owner-patches/**`: zero changes in the
  fix range.
- CHANGELOG `## Unreleased` coherent: names patches 21/24 without sha claims
  (so the re-roll cannot stale it); its "all eleven `scripts/guard/` files"
  matches the 11 PARITY lines; report and CHANGELOG agree.
- Trailers: `git log main..HEAD` — no `Co-Authored-By`/`Assisted-by`/
  `Signed-off-by`/generated-with hits. Gitleaks (via prek) passed.
- Every number the report/closure table claims and I could measure reproduced
  (1967, 111, 14, 11, nine commands, 341/0, both shas, `e78d8371…`,
  `12898c71…`, the F2/F3/F4/F7/F8/F9 line references).

## Notes (non-blocking, no action required)

1. `RUN-R.3.md:102` names the provisioned path with the doc's shorthand
   `$R3_SHARED/.wt/main` while patch 21's switches are `--primary` /
   `R3_CASE_PRIMARY`. In the owner's checkout the two denote the same
   directory and the same sentence says "inside the clone they run in", so
   this is prose shorthand, not an error — wording nano only.
2. Closure-table F1 says `file_url_denied` is "untouched context"; more
   precisely it is *outside every hunk* (zero mentions in the patch, even as
   context). The substance — byte-identical survival of patch 17's rule —
   is verified (17 reverses cleanly off the final stack).

## Status

MERGE-CANDIDATE on `cdb1c4a`: gates 1967 / prek all-Passed / mypy clean;
chain 17→20→21→24 clean with 11/11 PARITY matches; G-8 denied end-to-end
(armed exit 2 on `url`/`href`/`uri`, unarmed 0, honest Read 0) with a
proven-non-vacuous strip test; F1-F9 all CLOSED.
