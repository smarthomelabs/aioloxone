# Second review 2026-11-03: work packages WP-G.1 … G.5, G.10 … G.14 (aioloxone)

Two independent Opus reviews of library `main` at `2ad4fd0`, after the WP-F round:
- **guards and owner patches** — patches applied in a throwaway worktree, then attacked with `CLEAN_ROOM=1`
  (findings G-1…G-17, `docs/rework/reports/REVIEW-2026-11-03-lib-guards.md`);
- **specifications** — every S-finding and F.12 item re-verified, 720 vectors recomputed
  (findings T-1…T-82, `REVIEW-2026-11-03-lib-spec.md`).

Package prompts: `docs/rework/prompts/WP-G.<n>-*.md`.

**R.3 does not start until every "before R.3" package is merged and the owner has applied the patches
they produce.** The owner patches `05`–`14` from the F round are **not** to be applied yet in their current
form: G-1…G-16 show that after `05`–`08` a `CLEAN_ROOM=1` lane can still read the code it deletes
(`rg`/`cat` on `src/`, `git show` of the removal commit, `git diff --cached`), globs and case-folded paths
reach the reference, and one Edit can switch the guard off. `09` (uv.lock) is safe and may be applied now.

| Wave | WP | Title | Kind | Depends on | Before R.3? |
|---|---|---|---|---|---|
| 1 | G.2 | Clean-room read rules that hold — owner patch 15 (G-1, G-2, G-3, G-7, G-9, G-10, G-16) | owner patch | – | **yes** |
| 1 | G.4 | Provenance gate hardening — `--blocking` without `--prerewrite` no longer passes (G-11) | tooling | – | recommended; must merge before patch 16 |
| 1 | G.10 | Contract gate and lanes: corrected CG list, a `transport` lane, auth-machine/irrigation/README ownership, interface snapshot vs spec (T-4, T-8…T-14, T-21) | spec team + gate list | – | **yes** |
| 1 | G.11 | Protocol and auth spec (incl. the wrong `framing.json` case, getkey2→fenc, public-key policy) | spec team | – (cites CG-G10 ids) | **yes** |
| 1 | G.13 | Structure spec, identity and the 10.2 firmware floor | spec team | – | **yes** |
| 1 | G.14 | Controls spec and live checks | spec team | – | **yes** |
| 2 | G.3 | Protected writes, hook bypasses and git config — owner patch 16 (G-5, G-6, G-12, G-14; the `core.bare` cause) | owner patch | G.2, G.4 | **yes** |
| 2 | G.1 | Lane isolation: dispatch script, sandbox profile, owner patch 17 (G-3, G-4, G-8, G-14, G-15) | runbook + owner patch | G.2 (patch order 15 → 17) | **yes** |
| 2 | G.12 | Transport and test-kit spec (incl. `remote-002`) | spec team | after G.11 (mirrors its rules) | **yes** |
| 3 | G.5 | Cross-repo guard parity: integration mirrors 07i/08i/05/06/15/16, shared gates comment (patch 18), `parity.sh` | owner patches | G.2, G.3 | no for library lanes; yes before any integration clean-room run |

File overlaps to sequence: `docs/rework/queue/RUN-R.3.md` is edited by G.1 and G.10 — run G.10 first, G.1
rebases. `docs/spec/transport.md` by G.11 (its sections) and G.12 (the rest). Owner patches build on each
other in the order `05` → `08`, `15`, `16`, `17`, `18`, then the integration's library-ready `19`
(push/tag global options, integration WP-G.4).

The older pre-spec documents `docs/protocol/`, `docs/controls/`, `docs/structure.md` still carry fixed bugs
(e.g. `docs/protocol/framing.md:139` "Text messages carry no header") and old-project citations (T-5):
G.10 takes them off the implementers' allow-list.

## Owner steps

1. Apply `09` now (uv.lock; every `uv run` currently rewrites it). Hold `05`–`08`, `10`–`14` until the G
   patches exist, then apply in the documented order. Switch `~/github/aioloxone` to `main`.
2. Rule the contract gate: G.10 rewrites the CG-F12 list (CG-F12-4 type wrong, CG-F12-8 misses
   `nfcLearnResult`, -1/-2/-7/-10 contradict today's contract text). Do not accept CG-F12 as first proposed.
3. Decisions with recommended resolutions in `REVIEW-2026-11-03-lib-spec.md` "Owner questions": firmware
   floor 10.2 pinned by a vector; NUL terminator off plus retry-once on the first 401; public key accepted per
   pass, a stale key is a connection problem; `getkey2`/`getvisusalt` over `fenc`; keep `default_rating`;
   S-54 secured writes only through `secured_command`; CG-F12-11 on hold.

## Run prompt (paste into a fresh agent; replace `<ID>`, e.g. `G.2`)

```
You are running work package WP-<ID> of the Loxone Miniserver rework in ~/github/aioloxone. Read AGENTS.md,
then docs/rework/queue/G-QUEUE.md (your wave, dependencies and kind), then the package prompt
docs/rework/prompts/WP-<ID>-*.md, and do exactly what it says; its out-of-scope list is binding. If its
"Depends on" items are not merged, report BLOCKED and stop. Work in your own worktree
(git worktree add .wt/<ID> -b <the package's branch> main), never in the shared checkout. Spec-team packages
write only prose and JSON vectors under docs/spec/ (+ appended LIVE-CHECKS.md entries and the report), no
code. Changes to protected files are delivered only as patches under docs/provenance/owner-patches/; never
apply them. When you create scratch git repositories, scrub GIT_* from the environment first (env -u GIT_DIR
-u GIT_WORK_TREE -u GIT_INDEX_FILE ...) — a leaked GIT_DIR turned the shared repository bare twice. Never
contact a real Miniserver or Home Assistant, never use mcp__loxone__* tools, no secrets. Commits carry no AI
attribution trailers and no Signed-off-by from you; never push, tag or open PRs; never work around a guard.
Run the package's verification, write docs/rework/reports/WP-<ID>.md (commit it and print it), and leave
the branch for review with docs/rework/queue/REVIEW-template.md.
```
