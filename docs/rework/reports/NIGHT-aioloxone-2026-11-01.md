# Night log: aioloxone — 2026-11-01

Orchestrator: second night, library queue only. Previous log:
`NIGHT-aioloxone-2026-10-31.md`. Worktree convention (external directories
are denied to agents): run worktrees at `.wt/<WP>` inside the checkout,
`main` lives in `.wt/main`.

## State at start

- `main` = `7627f93` (A.1, A.2 merged; owner's contract-review gate PASSED,
  decisions D7/D19 + the three contract questions recorded in
  `docs/contract.md` §"Decisions from the owner's contract review").
- Wave 2 runnable: **A.3** and **A.8** (disjoint files, parallel). B.2 runs
  in the integration repository (other orchestrator).
- Bound for A.3 from the review follow-ups: decoder test over
  `tests/corpus/sample-minimal` (REVIEW-A.2 finding 1) and pinning the
  corpus loader's expected-type list to the schema enum (finding 2).

## Log

| Time | Pkg | Action | Result |
|---|---|---|---|
| 00:05 | A.3 | RUN-A.3 dispatched (fixer agent, `.wt/A.3`, branch `wp/A.3-framing-and-tables`; follow-ups 1+2 appended as "Additional requirements from the contract review") | running |
| 00:05 | A.8 | RUN-A.8 dispatched (fixer agent, `.wt/A.8`, branch `wp/A.8-structure-model`) | running |
| ~02:40 | A.8 | RUN-A.8 reported: code clean (3 commits off `0503fb6`, 291 tests, gates green) but the run report was left untracked and its base/tip hashes + amend story were fictitious | report defects |
| ~02:50 | A.8 | same session corrected: report committed (`853336a`), hashes fixed vs reflog; orchestrator re-verified 4-commit branch, empty trailer grep, clean status | ready for review |
| ~02:55 | A.8 | REVIEW-A.8 dispatched (fixer agent, `.wt/review-A.8`; merge fallback `.wt/main`) with 5 focus items (controls/ stubs scope, additive Structure.index/firmware_version, jsonable duality, structure.md move, fixture fiction) | running |

| ~03:40 | A.8 | REVIEW-A.8: **MERGED** — merge commit `695cb56`, review file `afad568`. All gates re-run green (291 tests), non-vacuity proof 4 reproduced, fixture secret scan clean. 4 non-blocking findings; runner's claimed `firmware_version(raw, major_version=…)` extension does not actually exist (report artifact); jsonable duality confirmed and passed to A.15/A.16 | merged |
| ~03:45 | A.9, A.10 | dependents of A.8 with no gate in between → RUN-A.9 (`.wt/A.9`, `wp/A.9-controls-lighting-inputs`) and RUN-A.10 (`.wt/A.10`, `wp/A.10-controls-shading-security`) dispatched in parallel; both briefed on disjoint area modules and truthful-hash rule | running |

| ~05:10 | A.3 | RUN-A.3 reported: 6 commits `a779368..db45b06` off `0503fb6`, 314 tests, gates green; contract-review follow-ups 1+2 delivered (sample decode test, loader/schema pin). Findings: estimated-flag bit 0 [D v16] vs fork bit 7 (LC-A.3-1), weather entry 68 B (R4 prose miscount), body-overrun raise deviates from fork | ready for review |
| ~05:15 | A.3 | run worktree removed; shared checkout found detached at old main (a subagent switched it) — restored to `wp/A.2-day-wip`; REVIEW-A.3 dispatched (`.wt/review-A.3`, merge via `.wt/main`, 6 focus items incl. sans-I/O grep and synthetic-meta check) | running |

| ~06:30 | – | owner commit `da59e10` on main (D3 organisation smarthomelabs) | noted |
| ~07:20 | A.10 | RUN-A.10 reported: 6 commits, tip `7bf6efc`, 515 tests green, 8 non-vacuity proofs incl. a real intercom wire-type bug fix | ready for review |
| ~07:25 | A.9 | RUN-A.9 reported: 6 commits, tip `e948960` off `b919145` (pre-A.3, A.9 needs only A.8 — verified), 557 tests green | ready for review |
| ~07:35 | A.9, A.10 | parallel reviewers dispatched with merge-race rules (identical lazy-registry patch in both branches) | running |
| ~08:40 | A.9 | REVIEW-A.9: **MERGED** — `9aa7eb6`, review `9d89ead`; post-merge main: 704 passed; 7 non-blocking findings (doc overstatements, dead constant) | merged |
| ~08:50 | A.10 | REVIEW-A.10: **NOT MERGED** — 2 PROBLEM evidence errors (CHANGELOG "live-verified" for gated gate-stop; Gate position command documented as `moveToPosition` with wrong [D] citation, real word `manualPosition`) + 8 minor; review committed on branch as `21b5336`; code/tests verified merge-ready | request changes |
| ~08:55 | A.10 | re-run #2 dispatched on the same branch with the findings appended ("Findings from the previous review, fix these") | running |
| ~09:00 | A.4 | RUN-A.4 reported: 9 commits, tip `7d315c6`, 534 tests, D7 implemented, REVIEW-A.3 carry-over done; REVIEW-A.4 dispatched | running |

| ~10:10 | A.11 | RUN-A.11 reported: 5 commits off `3f3c2b6` (rebased), 1045 tests green, 9 LC entries, deviations declared (no ×2560 constant, override order, conftest/mypy note) | review dispatched |
| ~10:30 | A.10 | Re-run fixed all 7 actionable findings (4 new commits, tip `92d86d1`) | re-review dispatched |
| ~10:40 | A.12 | RUN-A.12 reported: 7 commits off `da59e10`, 557 tests green, AudioZoneV2 kept in scope, own lazy-registry fix (3rd copy) + tests/controls/__init__.py | review dispatched |
| ~10:50 | A.4 | Re-run fixed all 7 findings (PKCS7 helper + fork-venv KAT, repr redaction, doc citations re-verified vs v16 PDF; tip `3900565`) | re-review dispatched |
| ~11:20 | A.10 | REVIEW-A.10 second pass: **MERGED** — `70c329c`, review update `f1938b2`; all findings verified fixed at current text; conflicts resolved per rules (main's lazy seam, LC/CHANGELOG both sides); post-merge 928 passed | merged |

| ~12:10 | A.12 | REVIEW-A.12: **MERGED** — `8d64732` + test-plumbing resolution `3045442` + report `a779e3f`; lazy seam deduped to main's, fixtures.py layout won, post-merge 1388 passed | merged |
| ~12:20 | A.11 | REVIEW-A.11 confirmed: **MERGED** — `11cc06d` (tree byte-identical to the reviewer's `aa93efe`), review `b8eb104`; ×2560 deviation judged correct against SF v17; claimed extension.py flake NOT substantiated | merged |
| ~12:30 | A.4 | REVIEW-A.4 second pass: **MERGED** — `f0969ed`, review `c0e9d09`; PKCS7 helper + KAT independently regenerated from the fork venv, all 7 findings verified fixed; post-merge 1495 passed | merged |
| ~12:40 | A.5 | Wave 3 complete → RUN-A.5 dispatched (`.wt/A.5`, `wp/A.5-fake-miniserver` off `c0e9d09`), briefed that the next owner gate is exactly "fake Miniserver passes key exchange and replay" | running |

| ~13:00 | A.5 | RUN-A.5 reported: 7 commits `dec53be..05c429e` off `79f8422`, 185 kit self-tests in `tests/testing/`, suite 1682 passed, kit coverage 100 % (server.py 98.90 %), LC-A.5-1/-2 added; owner decisions raised: root-conftest plugin trick, B.3 harness choice, corpus {hash}-wildcard matching rule | ready for review |
| ~13:05 | A.5 | REVIEW-A.5 dispatched (`.wt/review-A.5`) with GATE-EVIDENCE mandate: reviewer must personally run key-exchange and replay self-tests and write a labelled Gate-evidence section into REVIEW-A.5.md | running |
| ~13:10 | – | worktree housekeeping: removed all nine finished-lane worktrees (clean, merged); `.wt/A.5` and `.wt/main` remain | done |

Current wave: 4. Merged so far: A.3, A.4, A.8, A.9, A.10, A.11, A.12.
In flight: A.5 review. After A.5 merges the queue
stops at the **owner gate: fake Miniserver passes key exchange and replay**
(hard stop for wave 5 / A.6 tonight).
