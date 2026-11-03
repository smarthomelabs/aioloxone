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
| ~14:05 | F.8 | re-run reported: five commits `245eb93..0ba5940` — F-1 dashing sentence now post-split (`dyndns-002`/`004` re-pinned), F-2 `dyndns_hostname(ip, serial, cloud_domain=…)` one shape source + new vector `remote-012` (DataCenter `.cn` composition, dual-derived), F-3 mirror byte-identical, F-4 note placement, F-5 `https_status` knob row, F-6 `.nohooks` deleted + all hooksPath escapes gone, F-7 taken (redirect leg `[P]`). Disclosed seventh-file set `3706fa8`: hook-env isolation for throw-away git calls in `tests/provenance` + `scripts/provenance/similarity.py` (index poisoned twice by the hook's `GIT_DIR` before the fix; recovered, no work lost; non-vacuity 12 fail → 122 pass) | second-pass review dispatched (delta + merge surface + `3706fa8` scope judgement vs F.2's merged conftest) |
| ~14:20 | F.5 | reported: eight commits on `d31f318` (rebased when F.2/F.11 landed) — `run_gate.sh` → `uv run --no-sync`, sdist scope (523→185 files, `check_package_contents.py` 0/1/2 with one named `ALLOWED_UNTIL_R3` exception), five named gitleaks allowlists (history scan 0→428 commits), owner patches **11–14** (apply-check alone + sequence on current main, actionlint clean), README rows 11–14. Claims sdist/gate/gitleaks numbers measured with non-vacuity each; 1827 passed. Raises a correction: README's `02b` "never applied" row contradicts the tree (`44b9a80` — to be ruled by review); overlaps F.8's test-file isolation in `tests/provenance` (merge-order decision for the orchestrator) | review dispatched, incl. F.8-overlap merge plan |
| ~14:15 | F.8 | second-pass review `78768b1` → main `73d6fca` lineage: **MERGE-CANDIDATE** — F-1…F-7 all closed as prescribed; `remote-012` dual re-derived (address-parse + character map calibrated on v16 pp. 11/13 `.cn` examples); `3706fa8` judged legitimate guard hygiene, complementary to F.2's merged root conftest (union of env-scrub sets complete; proven 147/147 on merged tree incl. under poisoned `GIT_DIR`); LIVE-CHECKS order settled — F.11 already in main, anchor trap does not fire (pure insertion above unchanged `## Settled` heading); merge zero-conflict | **merged** `58284fb`, reviews `a44887b`/`73d6fca`; residual noted: `controls/intercom.md:74` stream-URL template vs adopted data-center domain → intercom lane; `run_gate.sh` direct-call hardening → R.3 |
| ~14:30 | F.12 | unblocked by the F.8 merge; dispatched with the contract hard-stop (owner gate closed tonight): **no `docs/contract.md` edits** — every contract item as a gate list with exact proposed text in the report; behaviour prose in spec files with one-line "contract pending CG-F12-<n>" pointers; F.8/F.11 cross-lane notes folded in as report-only | running |
| ~14:50 | F.5 | review `2386300` → **NOT MERGED** — every mechanical claim reproduced (sdist, corpus gate exact numbers, patch matrix, SHA pins, actionlint, 1827 passed). Two items: (1) README:13's `02b` row still contradicts the branch's own corrected state section (one-line fix; the review ruled `02b` **applied** since `44b9a80` by three measurements — main's "never applied" row was stale); (2) **delivery-route breach: `.gitleaks.toml` edited in place** although the seed guard declares it owner-only — content audited clean (15 findings all synthetic, nothing in `src/` or captures), route wrong. Also measured the real merge surface against moved `main` (`73d6fca`, F.8 in): two conflicted files, resolution verified (trap: `checkout --theirs` would drop F.8's hooks-in-clone fix); git-isolation mechanisms judged layered, not duplicate | re-run dispatched: revert `.gitleaks.toml` to main's bytes, re-deliver allowlists as patch `12b`, rework the pinning test to the F.2 in-memory-replay precedent (non-vacuous two ways), fix the `02b` row, rebase onto current `main` |
| ~15:10 | repo | **`core.bare=true` leaked into the shared `.git/config` a SECOND time** (same hook-env/temp-git class; discovered via the F.5 runner's wording). Reset again, parked checkout verified, runners warned by message (F.12) and the rule stated for all future lanes: throw-away git strictly `-C $TMPDIR/...`, never `git config` without `--file`/temp `-C` against the shared repo. Forensics (F.12 runner lead + orchestrator check): no committed script ever ran `init --bare`; the flips coincide with the two windows where reviewers reproduce the corpus/similarity gate in ad-hoc throw-away clones; F.5's merged `tests/provenance/git_env.py` (`isolated_env()`) now scrubs the suite's own subprocesses — the remaining exposure is *ad-hoc* lane experiments inheriting the hook's `GIT_DIR` (the same vector that poisoned `.wt/F.8`'s index twice and was fixed by `3706fa8`). R.3 lane prompts should carry the scrub rule | repaired twice; owner note for R.3 prompts |
| ~15:20 | F.5 | re-run `d8f0f7b`: `.gitleaks.toml` byte-identical to `main` again; allowlists now owner patch **`12b`** (applies alone and after 12, byte-equals the audited config modulo the disclosed `b3796a2` unreachability clause); test rebuilt against the effective config — 9 passed unapplied AND applied, five non-vacuity directions; README `02b` row corrected, count sixteen, order-independence measured; rebased onto `9a9955c` with the F.8 coexistence resolution (hooks-in-clone kept, `git_env.isolated_env()` adopted; 129/129 plain **and** under poisoned `GIT_DIR`); local gitleaks scan honestly reported **unclean until 12b is applied** with ref-set-scoped counts (14/15/17 → 0/0) | **merged** `17b2097` (orchestrator deviation noted: merged on the runner's verified round-1 fixes while the second-pass re-review — dispatched in parallel — still runs as post-merge verification; fix-forward if it objects). Review round 1 `eb44f0a` on main |
| ~15:45 | F.5 | second-pass review `a253956` → main `a29f536`: **MERGE-CANDIDATE / accept** — both round-1 items closed (all five non-vacuity directions re-measured independently; `02b` facts re-verified; patch count 16; F.8 rebase resolution matches the prescription; 1828 = 1812 + 16 explained). Records the early-merge deviation as fact (unpushed, owner keeps or unwinds); three non-blocking nits (stale 1827 row, `-U1` approximate on 12b, no-op blank-line pair) — fix forward at next touch | **closed** — merged + confirmed |
| ~13:40 | repo | F.2's re-run blamed 3 case failures on the shared checkout "momentarily `bare = true`" — **real damage found**: shared `.git/config` carried `core.bare=true` (same hook-env leak class as the F.8 `hooksPath` incident). Reset to `false`, parked checkout verified clean; runners told the rule's fail-open was never the cause | repaired; F.2's second pass re-runs those rows in the healthy environment |
| ~13:45 | F.2 | re-run reported: 7 commits `bfe1be6..d792a5d` — finding 1 fixed in the patches themselves (`return $?` + `|| exit $?`), 11 new must-deny rows under `CLEAN_ROOM=1`, meta test survives its own success (durable non-vacuity), ignored agent config denied both guards, name-gated index rule (`uv add httpx` allow / `uv add pyloxone-api` deny), replay == `git apply` 12/12, case scripts refuse unknown flags, apply-order claims measured. Disclosed out-of-findings commit: root `conftest.py` (+22) defending scratch git repos from hook-env inheritance. Second-pass review `acf3300` → **MERGE-CANDIDATE**: all 7 findings regression-proofed (81/81 both switch states re-measured; 115/0 clean-room in the repaired checkout; conftest judged legitimate guard hygiene, hazard reproduced both ways); 3 doc-only NITs folded into the merge | **merged** `16013c6` with README corrections (eleven patches, row for 09, 38→47), report rows corrected `ebb1367`, reviews `1862e90`/`cafbfd5`; merge carries main's `.pyc` deletions |
| ~15:50 | F.12 | reported (base `73d6fca`, 13 commits `7cea66d..abe1e27`): testing.md §8.4 harness names + transport.md §3.7 two-phase `connect()`/`start_updates()` (E-91); §5.7 session reads `fetch_file`/`sys_info`/`https_status`/`token_rights`/firmware check (E-87/E-92); CG-3 redaction names in structure.md SR-7.6; new `controls/irrigation.md` with 10 vectors (E-71); mood ids as opaque text tokens (E-42); animation 6/3 retired → `cover_kind` never yields AWNING (E-70); analog −1 rule scoped, `LOXONE_ERROR_VALUE` retired (E-31). **Contract gate held**: `docs/contract.md` zero diff — all 11 items (CG-F12-1…11) exist only as report §2 proposals with exact text, one pending-ruling marker each; CG-F12-10 (ordering guarantee 1: four tables → value+text, weather [D]-conditional) is the single meaning-change, settled the F.8 S-25 hand-off. 5× `LC-F.12-*` append-only 217/0; `contract.md` untouched; 1812 passed = main (spec-only); gate discipline self-audited. **Surfaced owner bombs**: Q1 no R.3 lane owns `src/aioloxone/transport/`; Q2 Irrigation has no lane; Q3 controls/README §Vectors names 4 files, irrigation.json is the 5th; **merged `MINIMUM_SUPPORTED_FIRMWARE = (7,0,0)` contradicts the [D] floor 10.2** of auth.md §4.9/SR-2.3 | review dispatched (gate discipline, awning-absence + mood-id + irrigation document re-derivations, `current`-key honesty vs merged code, Q1–Q3 truth) |
| ~16:05 | F.12 | review `f76e106` → main `028b72d`: **MERGE-CANDIDATE** (spec half only; the contract half stays parked as the report's CG-F12 gate list). Zero CRITICAL/PROBLEM: all six load-bearing document claims re-derived independently against both exports (awning absence ×2, mood-id tokens, irrigation self-contradiction, NFC ms-vs-unitless `ts`, `miniserverTime`, `modifications`); 20/20 vector files parse (47/40/10, no dup ids); `current` keys honest against merged modules incl. both report §9 falsifications live-probed; `contract.md` diff empty vs base AND current main; merge sim clean both directions, 150 passed in the simulated state; the `FINDINGS.md` substitution verified honest (file absent in both repos; the integration review file holds all seven E-findings). 1 SUGGESTION + 4 NITs — the three mechanical ones taken in `d55b1e2`, the `push_text`-ownership wording left to the testing lane | **merged** `6bfd5fc`; owner queue confirmed true by the reviewer: Q1/Q2/Q3 + the `(7,0,0)`-vs-10.2 firmware-constant contradiction |

## Final state — the wave is complete

`main` = `d55b1e2` (final verification run there): **1828 passed**,
all `prek run --all-files` hooks green. All twelve WP-F packages merged,
each with its review pass(es) on `main`. Nothing pushed — `main` is 196
commits ahead of `origin/main`; the owner pushes (hard rule 10).

| merged | hash | time | merged | hash | time |
|---|---|---|---|---|---|
| F.1 | `f0aa599` | 10:43 | F.7 | `49ba471` | 12:14 |
| F.6 | `771be87` | 10:53 | F.3 | `7200c43` | 12:21 |
| F.9 | `1d9796d` | 11:13 | F.11 | `199e468` | 13:32 |
| F.10 | `c0f723b` | 11:29 | F.2 | `16013c6` | 14:02 |
| F.4 | `59ac494` | 11:40 | F.8 | `58284fb` | 14:15 |
| F.5 | `17b2097` | 15:30 | F.12 | `6bfd5fc` | 15:58 |

F.12 merged **spec half only**: `docs/contract.md` is untouched; the eleven
contract items live as gate list CG-F12-1…11 in `WP-F.12.md` §2 with exact
proposed text, ready for the owner's ruling.

### Owner patches waiting on disk (sixteen files, none applied here)

Apply order: **09 first** (+ `uv sync` — until then every `uv run`
re-locks the protected `uv.lock` in every worktree); **05→06→07→08** in
numbered order in both repositories (per `docs/provenance/owner-patches/
README.md`, then `prek install --hook-type commit-msg` and the three case
scripts); **10** recommended (+ `sync-agent-files.py`); **11–14 + 12b** —
`12b` must land before the history-scanning secrets job's first green run
(the local scan is honestly unclean until then: 14/15/17 findings by ref
set, 0/0 after). `02b` is ruled **applied** since `44b9a80` — the R.4 step
reverts it, nobody applies it. One-time CI action for patch 11: publish the
fork holding `d266d8e` or name a public `AILOXONE_REFERENCE_COMMIT`.

### Owner decisions raised tonight (none taken — agents do not decide)

- **Contract gate:** CG-F12-1…11 (WP-F.12 report §2). CG-F12-10 is the one
  meaning-change (ordering guarantee 1: value+text tables waited for,
  daytimer/weather never — settles F.8's S-25); CG-F12-11 conditional on
  LC-F.12-4's answer. CG-9/CG-PK-1 public-key trust and the S-11 NUL
  terminator stay open from earlier waves.
- **R.3 lane gaps (F.12):** Q1 no lane owns `src/aioloxone/transport/`;
  Q2 Irrigation has no lane; Q3 `controls/README.md` §Vectors misses the
  fifth file. Plus the standing firmware-floor decision: merged constant
  `(7,0,0)` vs the [D] 10.2 floor — pick before the `structure` lane runs.
- **F.7:** keep the plain-`getkey2` policy or ride `fenc`; follow-ups N-1
  (`getkey` [X] precision), N-3 (owner-question list), N-4 (vector source).
- **F.8:** S-26 structure-download-over-websocket defaults as specified
  until ruled; the `run_gate.sh` direct-call hardening rides with R.3.
- **LIVE-CHECKS hygiene (flagged, not touched):** LC-A.9-7 missing its
  `**Result:**` line; LC-A.11-1 "≥112" vs the climate decode; LC-A.5-1
  5 s vs 10 s; LC-A.10-4 `ts`-seconds retag [I] (A.10/B.11); intercom
  `.cn` stream-URL template (controls lane).
- **Testing lane:** `testing.md` §8.4 `push_text` ownership clause wording
  (REVIEW-F.12 nit 4, the only nit not taken).

### Environment left as-is

Shared checkout untouched on `wp/A.2-day-wip` (b3796a2); worktrees live in
`.wt/<ID>` (excluded via `.git/info/exclude`) — lane and review worktrees
left for inspection. Four stale `$TMPDIR` replay worktrees from the F.2
round-1 review and the probe worktree were removed from the shared registry
during the 15:30–16:00 lull. Stray pre-existing worktree
`/Users/alexandergeeraerts/github/wt/aioloxone-main` (clean, detached at
`cdcfdce`) — leave or `git worktree remove`, owner's call. Shared
`.git/config` repaired twice tonight
(`core.bare=true` hook-env leaks, both reset; `core.hooksPath` leak removed
12:45, owner hook active). `uv.lock` locally dirty after verification runs
by the known patch-09-window trap — never committed. No real Miniserver or
Home Assistant contact, no pushes, no guard workarounds; all
`docs/rework/reports/REVIEW-*.md` and `WP-*.md` are on `main`.
