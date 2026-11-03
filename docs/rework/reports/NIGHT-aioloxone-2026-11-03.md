# Night log: aioloxone — 2026-11-03 (WP-F packages wave)

Orchestrator: fourth night. The WP-F wave from `docs/rework/queue/F-QUEUE.md`:
dispatch each package to a fresh runner, review with
`docs/rework/queue/REVIEW-template.md`, merge if green, re-run once with
findings, park on a second failure. Previous log:
`NIGHT-aioloxone-2026-11-02.md`.

## State at start

- `main` = `41528d3` (R.2d merged; spec suite complete for R.3). Shared
  checkout parked on `wp/A.2-day-wip` — untouched all night.
- Waves per F-QUEUE: 1 = F.1, F.2, F.4, F.6, F.7, F.9, F.10; 2 = F.3, F.8,
  F.11; 3 = F.12, F.5. Packages producing owner patches are done when the
  patch files merge — nobody applies them here.
- No R.3 lanes, no A-packages, no B/C packages. No pushes, tags or PRs.

## Environment notes (verified tonight)

- `external_directory: deny` still refuses writes under `~/github/wt/`:
  worktrees live at `.wt/<ID>` inside the checkout (excluded via
  `.git/info/exclude`; F.3 corrected the "git-ignored" wording). `main` is
  checked out in `.wt/main`, the orchestrator's merge/log worktree — runners
  and reviewers are forbidden to touch its working tree; `git -C` for refs.
- Provider instability all night (HTTP 502 flaps): every runner was told to
  commit one deliverable at a time and never discard uncommitted work. Two
  reviewer sessions dropped mid-run without a final message; both were
  resumed warm and completed.
- `uv.lock` vs `pyproject.toml` are deliberately out of sync until the owner
  applies patch 09 (F.3, merged): every `uv run`/`uv sync` in a worktree
  re-locks the protected `uv.lock`. Hygiene all night: `git checkout --
  uv.lock` before every status check, never commit it; `UV_FROZEN=1` for
  commit hooks once patch 09's absence bites the provenance-gate hook.
- Tracked `__pycache__/*.pyc` churn (L-18): never staged anywhere; F.4's
  merge untracked it for good.
- `LIVE-CHECKS.md` merge trap: appended entries end with the identical
  `- **Result:** open` line, so git factors the shared anchor out of the
  conflict; keep-both recipe applied at the F.9, F.10 and F.7 merges (each
  entry keeps its own Result line; `Result: open` count verified after each
  resolution: 63 → 65 → 68).
- Guard hygiene: `prek install` writes the **shared** `.git/hooks` and broke
  `tests/provenance/test_run_gate.py`'s temp-git commits (F.8 runner
  disclosed, see the F.8 line below); no lane may run `prek install` again
  tonight. The F.8 runner's `core.hooksPath` leak into the shared
  `.git/config` was removed by the orchestrator and the owner's pre-commit
  hook re-installed at 12:45.

## Log

| Time | Pkg | Action | Result |
|---|---|---|---|
| ~08:30 | wave 1 | F.1, F.2, F.4, F.6, F.7, F.9, F.10 dispatched in parallel (fixer runners, `.wt/<ID>`, branches `wp/F.<n>-*` off `main`); F.2 and F.4 are owner-patch packages (nothing applied); reviewers get `REVIEW-template.md` + package-specific risk lists | running |
| ~10:15 | F.1 | reported + reviewed in-branch (interface mask/snapshot/check, blocking-lane gate, citation-lint self-silencing fix; 1804 tests) | **merged** `f0aa599` (10:43), review `dce4d37` |
| ~10:45 | F.6 | reported + reviewed (protocol §3/§6.4/§9.4 fixes, vectors, LC-F.6-1; LIVE-CHECKS 47/0 pure append) | **merged** `771be87` (10:53), review `c899059` |
| ~10:50 | F.6↔F.10 | dangling-quote conflict found: F.6 §9.4 quoted "bounded by 1440", a sentence F.10 deletes from protocol.md. Ruled: F.6 re-points at the F.10 delegation (`8272b80` 10:52); F.10 forbidden to touch protocol.md. F.6 merged first | resolved pre-merge |
| ~11:10 | F.9 | reported, 2nd-pass review (`c874e2d`) after round-1 tag-homonym ruling: pending-sense tag renamed **`[T]`** (fold of `[P]`/`[policy]`/`[contract]`/`[S]`/`[T]` deferred to R.6; no lane may touch another spec's legend) | **merged** `1d9796d` (11:13), review `526baea`; LIVE-CHECKS add/add keep-both |
| ~11:20 | F.10 | reported; round-1 findings fixed (`f64dc19`); second-pass review verdict initially missing (session dropped) — resumed, verdict landed `b18cacc` → main `2c666d2` (11:23) | **merged** `c0f723b` (11:29), merge-surface recipe per second pass |
| ~11:35 | F.4 | round-1 review `fe9eb94` → main `3da7e09` (one PROBLEM: owner patch 10 text claimed "prek and CI run" the coverage gate — false); delta fixes `ee3146e..587c9c0`; second pass `072970d` → main `20fe4c5` (11:39) **MERGE-CANDIDATE**, zero-conflict merge | **merged** `59ac494` (11:40); tracked `.pyc` untracked by this merge |
| ~12:10 | F.7 | round-1 review `3f06d62` → main `872a9ba` **NOT MERGED** (F-1 §4.6 contradicted §4.7 on the dead-token branch; F-2 mis-described [X] behind the plain-command set — security-relevant). Policy kept (plain `getkey2` stays), evidence fixed: per-command [X] split, `getkey2` plainness renamed a named **[P]** decision + owner question, new vector `am-refreshing.401-retry-already-used` (`86d44d6`, `c72d9ed`). Second pass `4e85ae1` → main `913d167` (12:11) **MERGE-CANDIDATE** after an independent re-clone of the [X] source at `8cba727` confirmed all four per-command claims | **merged** `49ba471` (12:14) with LIVE-CHECKS keep-both (LC-F.7-1..3 between LC-F.6-1 and LC-F.9-1, LC-F.7-3 given its own Result line) + review follow-up N-2 (duplicated diagram clause) taken in the merge commit |
| ~10:50 | F.2 | reported (patches 05–08 + three case scripts + README, guard enforcement delivered only as patches; run-1 53+40 FAIL vs unpatched guards = non-vacuity proof). Review `3edb5b4` on `review/F.2-findings`: **NOT MERGED** — 1 CRITICAL: with `CLEAN_ROOM=1` set (exactly the R.3 state) patch 05's `guard_policy()` ends `exit $?` so patch 08's owner-only writes mode never runs (22/70 protected-file cases wrong; `sed -i uv.lock` allowed); + 3 PROBLEMs (applying 05–08 turns `tests/meta` + two prek hooks red; `.claude/settings.local.json` side door; §5 `uv add` claim false — blanket deny measured) + 3 MINORs | re-run dispatched (warm session), in flight |
| ~11:45 | F.3 | reported (RUN-R.3 rewrite, lane-coverage test, patch 09; runner's F.2 §8 "merge hazard" flag investigated by orchestrator: **false alarm** — F.2 changes no WP-R file). Review `91f8cea` → main `7bdffbe` **NOT MERGED** (the same false hazard in the report; runbook not standalone at its first owner step). Delta `4294f77`+`232781a`; second pass `27fadaf` → main `a85e084` (12:20) **MERGE-CANDIDATE** | **merged** `7200c43` (12:21). Owner action: apply patch 09 + `uv sync` now — until then every `uv run` re-locks `uv.lock` |
| ~12:25 | F.11 | dispatched after F.6–F.10 merged, carrying three deferred cross-lane items (LC-A.4-2 Helper/Fail neutralisation, LC-R.2c-2 separator sync, F.10 attribution nits). Reported: 40 entries + preamble + Settled intro rewritten clean-room, F#21 `codeDate` corrected to [D] milliseconds, grep suite 66→0 / 71→0. Review `95469c8` **NOT MERGED**: main moved mid-review (F.7 merged) and LC-A.4-2's Helper/Fail now contradicted F.7's merged Test — the exact defect class the package removes | re-run merged `main` in, applied findings 1–6 (`a0be0a8`..`1b55182`), second pass `8318e8b` **MERGE-CANDIDATE** → **merged** `199e468` (13:32), reviews `84470b9`/`9fb46d9`; merge note carries auth-lane ack + A.10/B.11 LC-A.10-4 retag action |
| ~12:30 | F.8 | dispatched after F.7 merged (transport + test-kit spec). Reported: transport.md (everything but §5.6), testing.md, 87 transport vectors, LC-F.8-1 pure append; disclosed incident: `prek install` wrote the shared `.git/hooks` (broke the run-gate test), a worktree index clobber recovered by `git reset` (nothing lost, verified), and a `core.hooksPath` escape leaked into the **shared** `.git/config` | orchestrator remediation 12:45: leak removed, owner hook re-installed, `rmdir .nohooks` demanded. Review `789a2a7` **NOT MERGED**: F-1 §2.4 contradicts itself on bracketed input (mis-pins `dyndns-002`), F-2 `DataCenter` + TLS rebuild don't compose (builder lacks the cloud domain; v16 p. 13 `.cn` example), F-3 verbatim-mirror capital, F-4 note placement, F-5 unnamed TLS knob, F-6 `.nohooks` deletion. Substance green: 31/31 vectors re-derived independently, v16 quotes exact | re-run dispatched (warm session), in flight |
| ~12:50 | F.5 | dispatched after F.3 merged (CI + release packaging, owner patches 11–14; README rows for 11–14 go to the report because F.2's lane owns that README tonight) | running |
| ~13:35 | wave 2/3 | F.12 held until F.8 merges (shared write scope: `transport.md`, `testing.md`) | parked |

## Current state (log continues below)

- `main` = `9fb46d9`, clean. Merged tonight: **F.1, F.3, F.4, F.6, F.7, F.9,
  F.10, F.11** (8 of 12). Post-F.11 full-suite verification in flight.
- In flight: **F.2** re-run (round 1), **F.5** first run, **F.8** re-run
  (round 1). Parked: **F.12** (waits for F.8; then F.12 + F.5 reviews).
- Owner patches waiting on disk, none applied: **05–08** (F.2, pending
  re-review), **09** (F.3 — apply now, it un-poisons every `uv run`),
  **10** (F.4), **11–14** (F.5, in flight).
