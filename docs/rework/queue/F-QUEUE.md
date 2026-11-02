# Review findings 2026-11-02: work packages WP-F.1 … WP-F.12 (aioloxone)

Four independent Opus reviews of both repositories on 2026-11-02 (library at `44b9a80`) produced these
packages. Findings with evidence: `docs/rework/reports/REVIEW-2026-11-02-lib-infra.md` (L-1…L-20) and
`REVIEW-2026-11-02-lib-spec.md` (S-1…S-77). Package prompts: `docs/rework/prompts/WP-F.<n>-*.md`.

**R.3 does not start until every package marked "before R.3" is merged and the owner steps below are
done.** None of these packages runs with `CLEAN_ROOM=1`: F.1–F.5 are gate/tooling work, F.6–F.12 are
spec-team work (WP-R §3 spec-team row: prose and JSON vectors only, no code).

| Wave | WP | Title | Kind | Depends on | Before R.3? |
|---|---|---|---|---|---|
| 1 | F.1 | Provenance gate a clean rebuild can pass and a re-derived one cannot (L-1, L-5–L-8, L-10) | gate tooling | – | **yes** |
| 1 | F.2 | Clean-room enforcement that holds (L-2, L-3, L-14) — owner patches | owner patches | – | **yes** (owner applies) |
| 1 | F.4 | Agent instructions safe for the clean room (L-13, L-18–L-20) | docs + patch | – | recommended |
| 1 | F.6 | Protocol spec: text-message headers, empty bodies, edge records (S-1…S-9) | spec team | – | **yes** (lane `protocol`) |
| 1 | F.7 | Auth spec: vectors, encryption form, key freshness, routing (S-10…S-22) | spec team | – | **yes** (lane `auth`) |
| 1 | F.9 | Structure spec (S-33…S-51) | spec team | – (floor from F.7, default 10.2) | **yes** (lane `structure`) |
| 1 | F.10 | Controls spec (S-52…S-76) | spec team | – | **yes** (wave-2 controls lanes) |
| 2 | F.3 | R.3 runbook and queue that waits for it (L-4, L-9, L-11, L-12) | process docs | merges after F.1 | **yes** |
| 2 | F.8 | Transport and test-kit spec (S-23…S-32) | spec team | F.6, F.7 | **yes** (lane `testing`, A.6/A.7) |
| 2 | F.11 | LIVE-CHECKS.md without old-project references (S-77) | spec team | after F.6–F.10 (they append entries) | **yes** |
| 3 | F.12 | Library spec and contract gaps the integration needs (integration review E-31, E-42, E-70, E-71, E-87, E-91, E-92) | spec team + contract gate | after F.8 (shares `testing.md`, `transport.md`) | yes for lanes `testing`/`contract`; blocks integration B.3 |
| 3 | F.5 | CI that scans, release that ships only the library (L-7 CI side, L-15–L-17) | owner patches | F.1 | no — before R.4 and any release |

Parallel runs inside a wave are file-disjoint as each package's header states. Two shared files need care:
`LIVE-CHECKS.md` (F.6–F.10 append, F.11 rewrites last) and `docs/spec/transport.md` (F.7 owns §5.6, F.8
the rest, F.12 after both).

## Owner steps before R.3

1. Apply the owner patches F.2 produces (guards, `.claude/settings.json`, `opencode.json`, OpenCode plugin,
   prek), F.3's `uv.lock` patch (hypothesis, pytest-benchmark, mutmut) and F.4's AGENTS.md patch.
   The guard scripts must stay byte-identical in both repositories: the integration's WP-F.5 guard patch is
   regenerated from this repository's F.2 result.
2. Switch the shared checkout `~/github/aioloxone` to `main` (it sits on `wp/A.2-day-wip`, 170 commits
   behind) or never start an agent session in it (L-2).
3. Decide (defaults given in the packages): NUL terminator on encrypted commands (default: none); public-key
   trust model (default: accept and document); firmware floor (default 10.2); structure download over the
   websocket or authenticated HTTP (default: websocket). Contract-gate questions: S-25 (initial tables and the
   weather table), S-54 (visualisation password on `Command`), S-41 (`defaultRating`), F.12's names (CG-3
   redaction, harness, bootstrap split).

## Run prompt (paste into a fresh agent; replace `<ID>`, e.g. `F.6`)

```
You are running work package WP-<ID> of the Loxone Miniserver rework in ~/github/aioloxone. Read AGENTS.md,
then docs/rework/queue/F-QUEUE.md (your wave, dependencies and kind), then the package prompt
docs/rework/prompts/WP-<ID>-*.md, and do exactly what it says; its out-of-scope list is binding. If its
"Depends on" items are not merged on main, report BLOCKED and stop. Work in your own worktree
(git worktree add .wt/<ID> -b <the package's branch> main), never in the shared checkout. Spec-team packages
write only prose and JSON vectors under docs/spec/ (+ appended LIVE-CHECKS.md entries and the report), no
code. Changes to protected files are delivered only as patches under docs/provenance/owner-patches/.
Never contact a real Miniserver or Home Assistant, never use mcp__loxone__* tools, no secrets. Commits carry
no AI attribution trailers and no Signed-off-by from you; never push, tag or open PRs; never work around a
guard. Run the package's verification, write docs/rework/reports/WP-<ID>.md (commit it and print it), and
leave the branch for review with docs/rework/queue/REVIEW-template.md.
```
