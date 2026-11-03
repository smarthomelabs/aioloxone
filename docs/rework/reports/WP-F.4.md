# WP-F.4 — Agent instructions that are safe to read in the clean room

| | |
|---|---|
| Branch | `wp/F.4-agent-instructions-hygiene` (base `main` = `cdcfdce`) |
| Depends on | nothing — satisfied |
| Findings addressed | L-13 (skills citations), L-18 (tracked bytecode), L-19 (Copilot preamble vs rule 11), L-20 (AGENTS.md map / coverage line / no clean-room pointer → owner patch 10) |
| Protected files | `AGENTS.md` untouched on this branch; delivered as `docs/provenance/owner-patches/10-agents-md-map-and-clean-room.patch` |

## Citation lint: before / after

- Before: `uv run python scripts/provenance/citations.py .agents/skills` →
  **29 hits in 13 files** (exit 1).
- After: **0 hits in 0 files** (exit 0). **No `provenance-allow` marker is
  used anywhere in skill text** — per the F.1 cross-lane note the marker is
  not relied on; every legitimate mention was rephrased instead. This closes
  the F.1↔F.4 dependency: F.4's result stays 0 under F.1's marker tightening.

## The 29 hits and their disposition

Every line was restated as behaviour with an evidence tag plus a
`docs/spec/…` section, an `LIVE-CHECKS.md` id, or both. Skill *rules* did not
change meaning; only sourcing and wording did.

| # | Hit (before) | Disposition |
|---|---|---|
| 1 | `api-contract.md:45` "old-fork bug: a sync callback was awaited…" | rewritten: `inspect.iscoroutinefunction` rule kept, sourced to `docs/contract.md` §Callback rule [P]; the failure mode is stated, not attributed |
| 2 | `api-contract.md:70` `max_msg_size=<library constant ≥ old fork limit>` | rewritten: one named constant, **default 5 MiB per `docs/spec/transport.md` §6.5** — the spec *has* the bound, so no invented number and no gap |
| 3 | `errors-and-logging.md:17` "old-fork lesson: retrying everything hid bugs" | rewritten: the explicit retryable set of `docs/spec/transport.md` §7.2 [P]; the lesson kept as a plain design statement |
| 4 | `live-check/SKILL.md:14` "The old fork shipped an inverted alarm…" | rewritten: inversion stated impersonally ("once shipped"), settled rule cited to `docs/spec/controls/access-security.md` §Alarm [O 2026-09-13] + worked-examples |
| 5 | `worked-examples.md:1` title "(from the old fork, written generically)" | title now "(settled live checks, written generically)"; bodies were already generic |
| 6 | `loxone-protocol/SKILL.md:48` "Six controls in the old fork were fiction both ways" | rewritten: the six families' fiction list is sourced to `reference/controls.md` and `docs/spec/controls/audio.md` §Fiction / `access-security.md` §PresenceDetector |
| 7 | `controls.md:17` temp-unit "[D] + old-fork decision" | rewritten: whole-token rule [D], substring test rejected [X], cited to `docs/spec/structure.md` §5.3 and `docs/spec/controls/climate.md` |
| 8 | `controls.md:22` heading "Fiction both ways (old fork, do not port)" | heading now "Fiction both ways (do not re-derive)" |
| 9 | `controls.md:24` "The old fork read states…" | rewritten impersonally ("These were shipped reading…"), each row keeps its own [D]/[R] proof |
| 10 | `controls.md:82` heading "Known command-shape decisions from the old fork" | heading now **"Command shapes with open questions"** (package text); `LC-A.11-1` and `docs/spec/controls/climate.md` §IRCv2 cited; "old code sent `UpOn`" → "field reports send `UpOn`" |
| 11–12 | `framing-and-codes.md:13–14` "strict header → body sequencing (old fork, API-18) and warn on truncated records [O, old fork]" | rewritten to `docs/spec/protocol.md` §3 and §5.6 [D]/[O]; the internal finding id "API-18" dropped — the open hardware question is `F#9` in `LIVE-CHECKS.md` |
| 13 | `framing-and-codes.md:57` 4003 "[O, old fork]" | policy now tagged [D + P] → `docs/spec/auth.md` §8.1, `docs/spec/transport.md` §7 |
| 14 | `framing-and-codes.md:60` 4006 "[O, old fork]" | same as above |
| 15 | `framing-and-codes.md:93` "(the old fork's `loxone_timestamp`)" — **reference-code identifier as the model for timestamp conversion** | rewritten per the package: "exactly one named, tested conversion helper per base", cited to `docs/spec/protocol.md` §9.2 and `docs/spec/vectors/timebase.json`; the identifier is gone |
| 16 | `transport-and-auth.md:26` "spurious 1011 drops in the old fork [O]" | rewritten: late-pong ping kills reported externally, read as history — policy `docs/spec/transport.md` §6.2, open question **F#10** |
| 17 | `transport-and-auth.md:27` "`max_msg_size` at least the old fork's limit" | rewritten: one named constant, 5 MiB default per §6.5; the 4 MiB observation stays [I], openHAB stays [X] |
| 18 | `transport-and-auth.md:34` LoxLIVE "O (old fork) / R" | tags kept as O (older captures) / R; open question **F#20** named; reply parsing named as one helper `parse_discovery_response` (name from the F#20 entry) — see spec gap 1 |
| 19 | `transport-and-auth.md:66` "[O, old fork, fixed upstream #486/#457/#514]" | rewritten: keepalive 30 s / dead 90 s per `docs/spec/transport.md` §6.2–6.4; issue numbers dropped (the spec cites them neutrally where they belong) |
| 20 | `transport-and-auth.md:91` "old fork incident: … dead for 10.5 h" | rewritten: bounded escalation to reauth, unbounded wait kept as an [O] observation ("one installation"), policy cite `transport.md` §7 |
| 21 | `transport-and-auth.md:98` salt rotation "old fork rotated after 100 uses or 1 h" | rewritten to `docs/spec/auth.md` §5.2: at least hourly + bounded tunable command count, never on a closed socket, reconnect resets [D + P] |
| 22 | `transport-and-auth.md:113` queue "O (old fork design)" | rewritten: `SECURED_COMMAND_TIMEOUT` 30 s, `docs/spec/transport.md` §5.2–5.3 + D v16 p. 14 |
| 23 | `transport-and-auth.md:115` credentials "old fork required latin-1…" | rewritten: UTF-8-first [I] with the open question **F#8** and the two switch-point helpers from `docs/spec/auth.md` §3.5; cross-linked to verification-debt row 12 |
| 24 | `verification-debt.md:10` "old fork sent a temperature in the `{until}` slot" | rewritten: "implementations in the field", tag D vs O, cited `LC-A.11-1` |
| 25 | `release/SKILL.md:41` `custom_components/loxone_miniserver/manifest.json` | **kept as the integration's own path, rephrased** to "the integration package's `manifest.json`" (release still needs the file, not the reference path) |
| 26 | `review/SKILL.md:68` `custom_components/…` term hit | rephrased: "the integration package, cover entity (line 87)" — the example keeps the file-and-line output format |
| 27 | `review/SKILL.md:68` `cover.py:` file-citation hit | same line as #26; `cover.py` no longer appears |
| 28 | `review/reference/checklist.md:69` `custom_components/…` | rephrased: "No protocol code in the integration package (`ha-loxone-miniserver`)" |
| 29 | `untrusted-input/SKILL.md:22` "other Loxone integrations, forks, …" | rephrased: "projects derived from them" — the category's meaning is unchanged |

No hit was "kept with a marker": 25–28 are the legitimate integration-path
mentions, kept as *behaviour* but rephrased so the lint sees nothing (the
marker would have broken when F.1 restricts it).

## Copilot preamble (L-19)

`scripts/sync-agent-files.py` preamble line changed from "Flag `Signed-off-by:`
trailers added by an agent and **missing** `Assisted-by:`/`Co-Authored-By:`
disclosure" to "Flag any `Co-Authored-By:` or `Assisted-by:` trailer and any
`Signed-off-by:` added by an agent." — matching AGENTS.md hard rule 11.
`.github/copilot-instructions.md` regenerated; `sync-agent-files.py --check`
clean; a meta test pins the new wording.

## Bytecode (L-18)

`scripts/__pycache__/sync-agent-files.cpython-314.pyc` and
`tests/meta/__pycache__/test_agent_files.cpython-314-pytest-9.0.3.pyc`
untracked via `git rm --cached` (a stage, not a guard edit); `__pycache__/` was
already gitignored. New meta test asserts
`git ls-files '*.pyc' '*/__pycache__/*'` is empty.

## AGENTS.md — owner patch 10 (L-20)

`docs/provenance/owner-patches/10-agents-md-map-and-clean-room.patch`
(`-U1`, house header style). It:

- replaces the repository map: drops the non-existent `statistics.py`,
  `audioserver/`, `redaction.py`, `tests/{…,transport}/`, `tests/conformance/`
  and `tests/fixtures/recorded/` (no `recorded/` directory exists yet); adds
  `docs/spec/`, `docs/provenance/`, `scripts/provenance/`,
  `scripts/check_coverage.py`, `tests/corpus/`, `tests/provenance/`,
  `tests/testing/`; notes `LC-<n>, F-<n>` ids;
- coverage line: names `scripts/check_coverage.py` as the enforcer (`uv run
  pytest` only measures) and keeps the WP-R R.3 100 % lane target, which F.3's
  queue still assumes — the owner keeps or drops it when applying;
- adds the Deeper-docs row: implementation runs follow the clean-room rules in
  WP-R §3 — read `docs/spec/`, never the reference or derived code; the
  provenance gate (`scripts/provenance/run_gate.sh`) is part of done.

**Apply instruction (nobody applies it in this run):**

```
git apply docs/provenance/owner-patches/10-agents-md-map-and-clean-room.patch
uv run python scripts/sync-agent-files.py --check
```

`.github/copilot-instructions.md` is generated, and the patch carries the
regenerated hunk for it. If the patch is applied only *after* this branch
merges, run `uv run python scripts/sync-agent-files.py` once without `--check`
first so the new review preamble lands, then `--check` (this is in the patch
header). AGENTS.md lands at 9169 bytes — under the meta test's 10 KiB limit.
Verified `git apply --check` clean twice: once on throw-away detached worktrees
of `main` (`git worktree add --detach $(mktemp -d) main`, both removed after),
and once on this branch (`git apply --check
docs/provenance/owner-patches/10-agents-md-map-and-clean-room.patch` → clean).

## Spec gaps found (no numbers invented)

1. **LoxLIVE discovery has no `docs/spec/` section.** The skill row is
   observation/reverse-engineering only; the open question `F#20` in
   `LIVE-CHECKS.md` is the evidence anchor and names the single helper
   `parse_discovery_response`. Tagged O (older captures) / R, not promoted.
   Owner of the fix: the A.15 discovery run / F#20.
2. **`max_msg_size` is *not* a gap** — checked first: `docs/spec/transport.md`
   §6.5 specifies one named constant, default 5 MiB. The skill cites it.
3. **Sync-vs-async callback dispatch has no `docs/spec/` section.** It lives in
   `docs/contract.md` §Callback rule, which is the correct clean-room source
   (implementers are allowed to read the contract); the skill cites that.
   Side observation, out of scope here: `docs/contract.md`'s own prose still
   contains one "old-fork bug" phrase (lint-exempt prose; the contract lanes —
   A.2/F.12 — own it).
4. **Salt rotation "100 uses"**: `docs/spec/auth.md` §5.2 keeps the count only
   as an example behind a tunable constant; the skill now says "bounded
   (tunable) command count" and cites §5.2 rather than the number.
5. **10.5 h dead-entry incident**: an [O] observation with no `LC-` id of its
   own; kept as an observation with the policy cite `transport.md` §7 rather
   than dressed up as a checked fact.

## Non-vacuity proofs (run and reverted)

- `Non-vacuous: git add -f scripts/__pycache__/sync-agent-files.cpython-314.pyc
  fails tests/meta/test_repo_hygiene.py::test_no_compiled_bytecode_is_tracked`
  (observed `1 failed`; the file was then `git rm --cached` again and the test
  passed).
- `Non-vacuous: restoring the old Copilot preamble line and regenerating fails
  tests/meta/test_repo_hygiene.py::test_copilot_preamble_never_requires_attribution_trailers`
  (observed `1 failed`; generator restored, regenerated, test passed).

## Verification (all re-run after the final commit)

| Check | Result |
|---|---|
| `uv run python scripts/provenance/citations.py .agents/skills` | 0 hits, exit 0 |
| `uv run python scripts/sync-agent-files.py --check` | clean |
| `uv run pytest tests/meta -q --no-cov -p no:cacheprovider` | 19 passed |
| `uv run prek run --all-files` | all hooks passed |
| `uv run pytest` | 1776 passed; coverage 99 % total |
| `uv run python scripts/check_coverage.py coverage.json` | all 43 modules above 95 % |
| `git apply --check …/10-agents-md-map-and-clean-room.patch` (this branch) | clean |
| `git apply --check` on detached `main` worktree | clean (worktree removed) |
| `git ls-files '*.pyc'` | empty |

## Notes for the reviewer

- Branch left for review per `docs/rework/queue/REVIEW-template.md`; nothing
  merged, pushed or tagged; no PRs, no trailers, no marker use.
- `tests/provenance/` and the citation lint itself are untouched (WP-F.1's).
- `docs/contract.md`'s prose mention (gap 3) and any `LIVE-CHECKS.md` rewording
  are deliberately **not** touched here — they belong to the contract lanes and
  the F-lane that owns `LIVE-CHECKS.md`.
