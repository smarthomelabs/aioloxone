# Round H (2026-11-04): from "guards that filter" to "a clean room by construction" (aioloxone)

The owner patches 05–08, 15, 16, 18, 10 and the integration's 19 are applied on `main`
(`ec3e6f1`; the integration mirrors them byte-identically in `44e1899`, guard parity
11/11). A red team then attacked the applied guards inside real lanes built by
`scripts/r3/dispatch.sh` (`docs/rework/reports/REVIEW-2026-11-04-lib-redteam.md`,
findings A-1 … A-18, verdict **NOT SAFE** for R.3): other lanes' derived bodies stay on
disk in a lane, the shared object store holds the history, one `mv` disables every Claude
hook, and a lane can rewrite the inputs of the orchestrator's gate.

Round H therefore changes the design: each lane becomes a **separate repository that never
contained derived code** (H.2), the gate runs **outside** the lane (H.3), dispatch and the
runbook are made reliable (H.4), and the remaining bypasses are closed as defence in depth
(H.5). Plus the owner's CG-G10 ruling is applied to the contract (H.1).

**R.3 does not start until H.1 … H.4 and H.5's A-5 part are merged and the owner has
applied the patches they produce (20, 21, 22; 17 at R.3 open).**

| Wave | WP | Title | Kind | Depends on | Before R.3? |
|---|---|---|---|---|---|
| 1 | H.1 | Apply the owner's CG-G10 ruling to `docs/contract.md`, the schema and the interface snapshot | gate (docs) | – | **yes** |
| 1 | H.2 | Clean room by construction: lane repositories with no derived code, import back as patches (A-1 … A-4, A-17) | orchestrator tooling + owner patch 20 | – | **yes** |
| 1 | H.4 | Dispatch that cannot skip the removal; a runbook the guard accepts (A-8, A-13 … A-15, A-18) | tooling + docs + owner patch 21 | coordinate with H.2 on `dispatch.sh` (H.2 first) | **yes** |
| 1 | H.5 | Remaining guard bypasses as defence in depth, mirrored for the integration (A-5, A-9 … A-12, A-16) | owner patch 22 (+ 22i) | on top of 21 if merged first | **A-5 yes**, rest recommended |
| 2 | H.3 | The blocking gate runs outside the lane, on inputs the lane cannot touch (A-6, A-7) | orchestrator tooling | H.2 | **yes** |

File overlaps to sequence: `scripts/r3/dispatch.sh` (H.2, then H.4), `scripts/guard/**`
(H.4's 21, then H.5's 22), `docs/rework/queue/RUN-R.3.md` (H.2 §Lane setup/§Cleanup, H.3
§Gate, H.4 lane lines — different sections; merge in wave order and rebase).

## Patch delivery convention (owner ruling 2026-11-04, supersedes the run-prompt wording below)

New owner patches are delivered as **committed files under `docs/provenance/proposed-patches/`**
on the package's branch — not under `docs/provenance/owner-patches/`, which stays owner-only
and takes no agent additions. `ALLOW_PROTECTED_EDIT` is never used by agents. Each package's
report names its patch, its sha256, the base it was generated against, and its apply order;
`docs/provenance/proposed-patches/README.md` carries the table, maintained by the orchestrator
on `main`. When the owner applies a patch, the owner moves it into `owner-patches/` in the
same commit. Full ruling quoted in that README.

## Owner steps

1. Apply the owner patches as they land, test-first as before: 20 (H.2 sandbox), 21 (H.4
   false positives), 22 and the integration's 22i (H.5), 23 (H.1 interface snapshot,
   renumbered by the owner from the runner's 19, which collides with the applied
   `19-guard-push-global-options`), then 17 at R.3 open — moving each file from
   `docs/provenance/proposed-patches/` into `owner-patches/` in the apply commit.
2. Replace the `@OWNER` placeholders in `.github/CODEOWNERS` (both repositories carry
   `@alxzndr` in the integration's manifest already).
3. Switch `~/github/aioloxone` to `main` (`dispatch.sh` refuses while it sits on a WIP
   branch) and delete the stale `~/github/wt/aioloxone{,-main}` links.
4. After round H: one more red-team pass against a built lane repository, then R.3.

## Run prompt (paste into a fresh agent; replace `<ID>`, e.g. `H.2`)

```
You are running work package WP-<ID> of the Loxone Miniserver rework in ~/github/aioloxone. Read AGENTS.md,
then docs/rework/queue/H-QUEUE.md (your wave, dependencies and kind), then the package prompt
docs/rework/prompts/WP-<ID>-*.md, and do exactly what it says; its out-of-scope list is binding. If its
"Depends on" items are not merged, report BLOCKED and stop. Work in your own worktree
(git worktree add .wt/<ID> -b <the package's branch> main), never in the shared checkout, and never under
a path that contains the old project's name. Do not set CLEAN_ROOM. Changes to protected files are delivered
only as patches committed under docs/provenance/proposed-patches/ (see the Patch delivery convention above);
never apply them, never add or edit anything under docs/provenance/owner-patches/, and never use
ALLOW_PROTECTED_EDIT. Scrub GIT_* from the environment
before creating any scratch git repository. Never contact a real Miniserver or Home Assistant, never use
mcp__loxone__* tools, no secrets. Commits carry no AI attribution trailers and no Signed-off-by from you;
never push, tag or open PRs; never work around a guard. Run the package's verification, write
docs/rework/reports/WP-<ID>.md (commit it and print it), and leave the branch for review with
docs/rework/queue/REVIEW-template.md.
```
