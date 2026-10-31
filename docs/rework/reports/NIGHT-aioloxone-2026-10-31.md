# Night log: aioloxone — 2026-10-31/11-01

Orchestrator: night agent, library queue (A.1–A.16) only; B packages belong
to the integration orchestrator. Shared checkout left on `wp/A.2-day-wip`
(clean).

## Environment adaptation (recorded for the owner)

`opencode.json` sets `permission.external_directory: deny`, so no agent in
this repository can `cd` to `~/github/wt/…`. Worktrees therefore live inside
the checkout under `.wt/` (ignored via `.git/info/exclude`, not `.gitignore`,
so no tracked file changes): run `.wt/<WP>`, review `.wt/review-<WP>`, the
orchestrator's main worktree is `.wt/main`. `main` is checked out there, so
the shared checkout is never on `main`; the reviewer merges inside `.wt/main`
(as the REVIEW template's fallback branch prescribes) instead of via a new
`wt/<repo>-main` worktree, which git would refuse.

## State at start (2026-10-31 ~23:10)

- `main` = `efbddbf` (A.1 merged, queue prompts added). Wave 1.
- Runnable here: **A.2** only. A.3/A.8 need A.2 merged *and* the owner's
  contract review — the hard gate after wave 1.
- A daytime session had left unverified partial A.2 work in the shared
  checkout: committed as `b3796a2`, branch renamed to `wp/A.2-day-wip`
  (reference only, not for merge), freeing `wp/A.2-session-contract`.

## Log

| Time | Pkg | Action | Result |
|---|---|---|---|
| 23:15 | A.2 | day-WIP snapshot `b3796a2` preserved on `wp/A.2-day-wip`; checkout clean | ok |
| 23:20 | A.2 | RUN-A.2 dispatched: fixer agent, worktree `.wt/A.2`, branch `wp/A.2-session-contract` from `main`; env notes + day-WIP pointer appended to the pasted prompt | running |
| ~00:20 | A.2 | RUN-A.2 reported: 4 commits `259e8fe..0e49e18`, all gates green (167 tests, coverage ≥95 %, prek clean), 3 non-vacuity proofs, LC-A.2-1; report on branch at `docs/rework/reports/WP-A.2.md`. Orchestrator spot-check: branch present, no AI/DCO trailers, report committed | done, ready for review |
| ~00:25 | A.2 | run worktree `.wt/A.2` removed (clean); REVIEW-A.2 dispatched to a fixer agent in `.wt/review-A.2`, merge fallback = existing `.wt/main` | running |
| ~01:10 | A.2 | REVIEW-A.2: **MERGED** — merge commit `607714c` on `main`, review file `d5151a8`. Reviewer re-ran all gates (167 tests, coverage 100 %, prek 16/16), reproduced non-vacuity proofs 1 and 2, trailer/secret scan clean, evidence tags verified. 6 non-blocking findings recorded (A.3 to add a decode test over `sample-minimal`; enum-pinning test; pyc/AGENTS.md pre-existing chores) | merged |

## End of night state

Wave 1 (library side) complete: A.1 + A.2 merged on `main` (tip `d5151a8`).
Everything else in the library queue — wave 2 (A.3, A.8) onward — sits behind
the **owner contract-review gate** (README §3 / QUEUE "after wave 1: contract
reviewed by the owner"), a hard stop for unattended runs. Nothing was pushed;
shared checkout left clean on `wp/A.2-day-wip` (reference branch, deletable).

Open items handed to the owner (from `docs/rework/reports/WP-A.2.md` §7 and
REVIEW-A.2): contract questions 1–3 (`secured_details` ownership, D7 token
permission, no `send_raw` in v1), D19 (loxstudio fixtures → corpus
conversion), and the two A.1-seed chores (untrack `__pycache__`, agent-file
map sync). A.3 must add a decoder test over `tests/corpus/sample-minimal`
(REVIEW-A.2 finding 1).

Current wave: 1 done. Queue stands at the **owner contract-review gate**.
