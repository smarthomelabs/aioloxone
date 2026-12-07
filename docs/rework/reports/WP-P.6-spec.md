# WP-P.6 spec step: session lifecycle

Role: spec researcher. Branch `wp/P.6-session-lifecycle`, stacked on
`wp/P.1-provenance-zero` (base `dd5a6fc`). Date 2026-12-05. No library
code, test or protected path was touched. No network, no LAN host, no
Miniserver. `legacy/` and the reference projects were not opened.

## Scope

Core plan row P.6 (`P.0/reports/core-plan.md` §5.1). Review findings
L-M1, L-M2, L-M3, L-M6 and L-m6 (`P.0/reports/aioloxone-review.md`). I read
their repros, and every mechanism is re-located on this branch in the
design note §1.

## Delivered

| # | What | Where |
|---|---|---|
| 1 | Design note: the dispatch model (one dispatcher task and a FIFO queue, ordering, back-pressure, CG-1 exceptions, dispatch context, barriers), `close()`/`connect()` cancellation, the shared first pass, state-machine changes, and the public-behaviour table B-1…B-10 with breaking class | `docs/rework/design/P.6-session-lifecycle.md` §2–§6 |
| 2 | Spec delta | `docs/spec/transport.md` §1.3 (task ownership), §3.7 ("one first pass, shared", "delivered before return"), §4.4 rewritten as §4.4–§4.4.7, §6.4 (tuning list gains `DISPATCH_BACKLOG_WARN`), §7.6 (the five `close()` rules), and the Improvements bullet |
| 2 | Contract change through the gate process | `docs/spec/contract-pending.md` new item **CG-P6-1** (conflict, proposed contract text, binding interim rule, compatibility), its status header, and a pointer in `docs/provenance/contract-gate.md`. `docs/contract.md` is **not** edited: no agent pastes contract text (contract-pending §"How to read"). No file touched is protected. |
| 3 | Test plan T-1…T-25, each with scenario, expected outcome and non-vacuity revert | design note §7 |
| 4 | Owner questions Q1–Q4 | design note §8, repeated below |

Evidence: every new rule is [P] (a library policy). No protocol statement
was added or changed, so no `LIVE-CHECKS.md` entry is needed.

## Finding that changed the plan

The brief lists L-m6 as "align one with the other". The owner's **CG-1
ruling** (2026-11-01, `docs/provenance/contract-gate.md`) says: "A callback
may return an awaitable; the transport awaits it." The code
(`inspect.isawaitable`) follows that ruling. The stale text is the contract
sentence ("`inspect.iscoroutinefunction` … never awaits a sync callback").
So the interim rule keeps the code's test and CG-P6-1 corrects the
sentence. The narrower "coroutines only" rule would change an owner ruling,
so it is Q1 and not part of the default.

## Not settled

- Whether the integration (`ha-loxone-miniserver`) has a test that reads
  subscriber output without yielding after a push. I did not open that
  repository. The design note §6 tells the builder and the integration
  owner what to look for.
- P.5 (`wp/P.5-redaction`) is not under this branch, although the core
  plan lists "P.5 merged" as P.6's dependency. Both touch `session.py`.
  The builder should expect a rebase conflict in `_invoke` and around the
  log lines.
- `id(callback)` in the once-only exception log can match a new callback
  that reuses a freed id. This is existing behaviour, out of scope, and not
  fixed here.

## Questions

- **Q1** (L-m6) Keep your CG-1 ruling (await any awaitable a callback
  returns) or narrow it to coroutine objects only? Keeping it costs nothing
  in code; the contract sentence is corrected. Narrowing it means one more
  ruling, and a sync callback that returns a `Task` is then no longer
  awaited. **Recommendation: keep CG-1.**
- **Q2** A cancelled `close()`: cancel the running callback and drop the
  undelivered events (`CLOSED` included), or drain in the background?
  Dropping guarantees that nothing outlives an unload under a timeout.
  Draining lets a stuck callback live on. **Recommendation: drop**
  (written as the interim rule).
- **Q3** Back-pressure: an unbounded queue with one WARNING at 10,000
  items, and no new `SessionStats` field? **Recommendation: yes.** A field
  can come later as an additive MINOR.
- **Q4** Apply CG-P6-1's proposed contract text to `docs/contract.md` as a
  v1 correction in the build PR? No public name moves. **Recommendation:
  yes.**

None of these blocks the builder: the interim rule binds on each one.

## Gates

`uv run --frozen prek run --all-files`, run on the staged tree before the
first commit:

```
check yaml...................................................................................Passed
check json...................................................................................Passed
check toml...................................................................................Passed
check for broken symlinks....................................................................Passed
check for added large files..................................................................Passed
detect private key...........................................................................Passed
fix end of files.............................................................................Passed
trim trailing whitespace.....................................................................Passed
ruff check...................................................................................Passed
ruff format..................................................................................Passed
Detect hardcoded secrets.....................................................................Passed
mypy --strict................................................................................Passed
protected files (owner-only list, licence, policy, released CHANGELOG).......................Passed
guard parity (scripts/guard/* against PARITY.sha256).........................................Passed
agent files in sync with AGENTS.md...........................................................Passed
agent files meta test........................................................................Passed
provenance gate (report-only until WP-R R.3).................................................Passed
pytest (fast subset, no network).............................................................Passed
```

Skipped: `pytest tests/meta tests/corpus`. No vector or corpus file
changed, which is the spec-researcher rule's condition for running it.

The plain `git commit` failed in the hook (`exec: prek: not found`: the
hook runs `prek` from PATH). The commit was made as
`uv run --frozen git commit`, with every hook running and passing,
`commit-trailers` included. No hook was skipped.
