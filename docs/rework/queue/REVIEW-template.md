# Review and merge a finished work package

Paste into a fresh agent after a RUN-<WP> agent has reported. Replace `<WP>`,
`<REPO>` (aioloxone | ha-loxone-miniserver) and `<slug>`.

---

You are the reviewer for work package WP-<WP> of the Loxone Miniserver rework.
Repository `~/github/<REPO>`. Nothing is pushed, tagged or
published; you never contact the owner's live Miniserver or Home Assistant.

Work in your own worktree of the branch under review, never in the shared
checkout. A branch is checked out in exactly one worktree at a time and the
runner's worktree still holds it, so either the runner's worktree is gone
(`git worktree list` tells you) or you review a detached copy of its tip:

```bash
R=~/github/<REPO>
git -C "$R" worktree list                       # what holds what, before you add anything
git -C "$R" worktree add --detach "$R/.wt/review-<WP>" "wp/<WP>-<slug>"
cd "$R/.wt/review-<WP>"                          # start your host HERE
```

`--detach` is the default because a green review commits nothing to the branch
under review; only a `NOT MERGED` finding does, and Decision says how. Do **not**
`git worktree add … main`: `main` is already checked out in `$R/.wt/main` and git
refuses a second checkout of it. If you are reviewing an R.3 lane, start this
host with `CLEAN_ROOM=1` too: the derived bodies the lane deleted are exactly
what you must not read to certify that nobody read them.

Read: `AGENTS.md`, the `review` skill (`.agents/skills/review/`, including
`reference/checklist.md`), the package `docs/rework/prompts/WP-<WP>-*.md`, and
the agent's report `docs/rework/reports/WP-<WP>.md`.

Review against the package, not against the report: diff the branch against
`main`, check every deliverable and every out-of-scope line, re-run the full
verification yourself (README §4.6), re-run one non-vacuity proof the report
claims, scan for secrets and for AI attribution trailers in every commit
(`git log main..HEAD --format=%B | grep -iE 'co-authored-by|assisted-by|signed-off-by'`
must print nothing), and check evidence tags and `LIVE-CHECKS.md` entries for
every protocol claim.

Then run the provenance gate over the branch yourself, in the blocking form —
the report's numbers are the claim, this is the measurement. WP-H.3 removed the
`.r3-targets` file from the toolchain (finding A-7: it was a gate input a lane
could rewrite), so the target list is passed in the environment, never as a
file in the tree you are reviewing:

```bash
PROVENANCE_TARGETS='<the files this branch touches>' \
uv run --no-sync scripts/provenance/run_gate.sh --blocking \
  --prerewrite "$(cat docs/provenance/prerewrite-rev)"
```

Since WP-G.4, blocking mode requires `--prerewrite` matching the pin in
`docs/provenance/prerewrite-rev` (or the dispatch rev as `R3_PREREWRITE`);
since WP-H.3 a blocking run also refuses a target list exported through
`PROVENANCE_TARGETS` when it comes from a lane's gate — the orchestrator's
`scripts/r3/gate.sh <lane>` is the binding verdict there, and it refuses the
soft variables (`PROVENANCE_REFS`, `PROVENANCE_ALLOW_MISSING_REFS`,
`R3_PREREWRITE` in a lane's environment).

`prek run --all-files` calls the same script report-only (exit 0 by design until
WP-F.5), so it is never the provenance verdict. Read the summary lines: a
`skipped, flagged -` means that scan judged nothing and is not a pass.

Extra checks for an **R.3 lane** (`queue/RUN-R.3.md`), each with a command in
your review file:

- the lane's preflight holds in your worktree: `CLEAN_ROOM=1` was set for its
  host, and `bash docs/provenance/owner-patches/guard-clean-room-cases.sh`
  passes on `main`;
- the `remove derived implementation` commit **precedes** any new code in the
  branch (`git log --oneline main..HEAD` reads: removal, then rebuild);
- every path in the lane's `.r3-forbidden` is absent from the session's visible
  tool calls, and the report states the lane never opened them;
- every vector of the lane's `docs/spec/vectors/*.json` is loaded by a test
  (`grep -rn '<vector file>' tests/` names a test, not a fixture loader alone);
- `uv run --no-sync python scripts/provenance/interface_check.py <the row's src
  paths>` is green, so no public name, signature, dataclass field, base or enum
  member moved without a CG ruling (the paths come from the lane table's row,
  not from a file the lane wrote);
- the orchestrator's binding verdict is re-run, not quoted: `import-lane.sh
  <lane>`, then `scripts/r3/dispatch.sh --gate <lane>`, then
  `scripts/r3/gate.sh <lane>` exits 0 on the imported branch (WP-H.3 — before
  the close, which deletes the lane tree the gate reads `LANE.json` from), and
  its judged set equals the row's derived paths (the ones `.r3-forbidden`
  names) plus every `src/`/`tests/` path the branch changed, with the row
  paths the branch deleted named and left to review;
- the gate numbers in the report are reproduced here, per file, in both scans
  (reference and `prerewrite`).

Decision:
- **All green and the package is done:** merge in the repository's **existing**
  `main` worktree — `git -C ~/github/<REPO>/.wt/main merge --no-ff wp/<WP>-<slug>`
  — after confirming that worktree is clean (`git -C …/.wt/main status --short`
  prints nothing). Only if this repository has no `.wt/main` may you merge in the
  shared checkout, and then only when
  `git -C ~/github/<REPO> branch --show-current` prints `main` and its
  `status --short` is empty. Never create a second `main` worktree and never
  merge into another branch. Write `docs/rework/reports/REVIEW-<WP>.md`
  (findings, what you re-ran, merge commit) and commit it on `main`.
- **Anything red, a scope violation, a secret, a trailer, or an unverified
  protocol claim:** do not merge. Write `docs/rework/reports/REVIEW-<WP>.md` on
  the branch with the findings, ranked, each with file:line and a concrete fix,
  and finish with `NOT MERGED`. That commit belongs on the branch, so review a
  real checkout of it rather than the detached copy: once the runner has
  reported, `git -C "$R" worktree remove .wt/<WP>` (its work is committed) and
  `git -C "$R" worktree add "$R/.wt/review-<WP>" "wp/<WP>-<slug>"`.

Remove your review worktree when you are done
(`git -C ~/github/<REPO> worktree remove .wt/review-<WP>`), so the next reviewer
of that branch can check the branch out for real.

Never rewrite the agent's commits; fix nothing yourself beyond the review file.
