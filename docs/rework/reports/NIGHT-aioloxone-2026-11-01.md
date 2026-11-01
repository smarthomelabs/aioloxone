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

Current wave: 3 in flight (A.9, A.10 runs; A.3 review). A.4, A.11, A.12
need A.3 merged. Next owner gate: after A.5 (fake Miniserver).
