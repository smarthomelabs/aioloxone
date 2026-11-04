# Proposed owner patches — delivery area (owner ruling 2026-11-04)

The owner ruled (verbatim):

> Option 4: do not use ALLOW_PROTECTED_EDIT. Deliver every new owner patch (23, 20,
> 21, 22/22i) as a committed file under docs/provenance/proposed-patches/ (not
> owner-only) on the package's branch, reviewed and merged normally. Do not add or
> edit anything under docs/provenance/owner-patches/. Each package's README/report
> names the patch, its sha256, the base it was generated against, and the apply
> order. When the owner applies a patch, the owner moves it into owner-patches/ in
> the same commit. Note this convention in H-QUEUE.md and the owner-patches README
> is not yours to edit — put the note in proposed-patches/README.md.

Rules that follow from the ruling:

- A package that changes protected files (`scripts/guard/**`, `.claude/**`,
  `opencode.json`, `.opencode/**`, `.pre-commit-config.yaml`, `scripts/provenance/**`,
  `scripts/r3/**`, `docs/provenance/interface/**`, …) delivers the change as a patch
  file **committed under this directory** on its own branch; the branch is reviewed
  and merged normally. The patch is never applied by an agent.
- Nothing is ever added to or edited under `docs/provenance/owner-patches/`; that
  directory stays owner-only. **When the owner applies a patch, the owner moves the
  file into `owner-patches/` in the same commit** (and adds its README row there).
- `ALLOW_PROTECTED_EDIT` is not used by agents — the switch is a human act
  (`scripts/guard/protected-paths.txt` header).
- Every patch is named in its package's report (`docs/rework/reports/WP-<ID>.md`)
  with its sha256, the base commit it was generated against (where
  `git apply --check` passes), and its place in the apply order.
- The table below is maintained by the orchestrator on `main` as patches merge;
  package branches do not edit this README.

## Landed proposed patches

| # | patch | package | sha256 | base | apply order |
|---|---|---|---|---|---|
| _(rows are added on `main` as each package merges)_ | | | | | |
