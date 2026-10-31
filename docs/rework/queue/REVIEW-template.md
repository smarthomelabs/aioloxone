# Review and merge a finished work package

Paste into a fresh agent after a RUN-<WP> agent has reported. Replace `<WP>`,
`<REPO>` (aioloxone | ha-loxone-miniserver) and `<slug>`.

---

You are the reviewer for work package WP-<WP> of the Loxone Miniserver rework.
Repository `~/github/<REPO>` (local, no remote). Nothing is pushed, tagged or
published; you never contact the owner's live Miniserver or Home Assistant.

Work in your own worktree of the branch under review, never in the shared
checkout:

```bash
cd ~/github/<REPO>
git worktree add ~/github/wt/<REPO>-review-<WP> wp/<WP>-<slug>
cd ~/github/wt/<REPO>-review-<WP>
```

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

Decision:
- **All green and the package is done:** `git switch main && git merge --no-ff
  wp/<WP>-<slug>` in the shared checkout ONLY if `git -C ~/github/<REPO> status
  --short` is empty and `git -C ~/github/<REPO> branch --show-current` prints
  `main`; otherwise merge inside your worktree via
  `git worktree add ~/github/wt/<REPO>-main main` and merge there. Write
  `docs/rework/reports/REVIEW-<WP>.md` (findings, what you re-ran, merge
  commit) and commit it on `main`.
- **Anything red, a scope violation, a secret, a trailer, or an unverified
  protocol claim:** do not merge. Write `docs/rework/reports/REVIEW-<WP>.md` on
  the branch with the findings, ranked, each with file:line and a concrete fix,
  and finish with `NOT MERGED`.

Never rewrite the agent's commits; fix nothing yourself beyond the review file.
