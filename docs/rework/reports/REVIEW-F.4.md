# REVIEW-F.4 — Agent instructions safe for the clean room

| | |
|---|---|
| Branch reviewed | `wp/F.4-agent-instructions-hygiene` (`cdcfdce..e73ac09`, 6 commits) |
| Reviewed against | `docs/rework/prompts/WP-F.4-agent-instructions-hygiene.md`, findings L-13/L-18/L-19/L-20 |
| Review worktree | `.wt/review-F.4`, branch `review/F.4-findings` (this file) |
| Decision | **NOT MERGED** — one PROBLEM in owner patch 10's text; everything else green |

## Findings, ranked

1. **[PROBLEM] `docs/provenance/owner-patches/10-agents-md-map-and-clean-room.patch:56-57`
   (and its duplicate hunk at `:93-94`) — the patch replaces one wrong coverage claim
   with a new one and leaves a third standing.**
   The added line says `scripts/check_coverage.py` is run by "**prek** and CI". Prek
   does not run it: `.pre-commit-config.yaml:74-76` runs only
   `pytest -m "not slow" --no-cov`; `check_coverage.py` runs in CI alone
   (`.github/workflows/ci.yaml:88`). And the patch leaves `AGENTS.md:60`
   (`uv run pytest  # full suite with the per-module coverage gate`) — the same
   L-20-class claim, now contradicting the patched done-line ("`uv run pytest` only
   measures"). *Fix:* change the added line to "`scripts/check_coverage.py` enforces it
   (CI runs it; `uv run pytest` only measures)." and add a third `-U1` hunk per file
   rewriting the Commands comment at `AGENTS.md:60` to e.g.
   `uv run pytest   # full suite (coverage measured; the 95 % gate is scripts/check_coverage.py)`.
   Re-verify `git apply --check` on a detached `main` worktree and re-measure the
   byte size (headroom is large: 9169 → limit 10 240). This is text-only; a patch
   re-roll and one apply-check re-run is the whole fix.

2. **[SUGGESTION] `​.agents/skills/loxone-protocol/SKILL.md:13-19` + `:22-23` — the
   package introduces a sixth tag, `[P]`, that the skill's own table does not define.**
   `[P]` is used in `transport-and-auth.md:28,103,118`, `api-contract.md:46` and
   `errors-and-logging.md:18`; it is defined only in `docs/spec/protocol.md`
   (§Evidence tags). Rule 1 says "tag … with one of the **five** tags", so the skill
   now contradicts itself. The tags' *meanings* on those lines are faithful to the
   spec (4003/4006 fatal policy is [D]+[P] in `auth.md` §8.1, etc.), so this is
   sourcing notation, not a rule change — but fix the notation locally: add a table
   row "**[P]** | policy of this library (a decision, not a hardware claim) |
   `docs/contract.md`, owner decisions, `docs/spec/*` §Evidence tags" and extend
   rule 1 to "one of the tags below". Optionally mirror it in AGENTS rule 8 via
   owner patch 10.

3. **[SUGGESTION] `.agents/skills/loxone-protocol/reference/controls.md:90` — dangling
   section pointer: `docs/spec/controls/climate.md` §IRCv2.**
   `climate.md` has no §IRCv2 section; the override-shape content this cites lives
   under "## IRoomControllerV2" → "### Commands" (`climate.md:67-91`, where
   LC-A.11-1 is cited), while the only heading containing "IRCv2"
   ("## `activeMode` decoding (IRCv2)", `climate.md:38`) is about a different thing —
   a reader who follows "§IRCv2" lands wrong. *Fix:* cite
   `docs/spec/controls/climate.md` §IRoomControllerV2 → Commands.

4. **[SUGGESTION] `.agents/skills/loxone-protocol/reference/framing-and-codes.md:13-14`
   — `[O]` mis-tag and the un-named F#9.**
   The truncation rule is tagged `[O]`, but `docs/spec/protocol.md` §5.6 tags it [P]
   and explicitly declines any claim that firmware truncates ("Whether firmware ever
   truncates … is not claimed"); per the skill's own table, [O] now asserts an
   in-repo hardware observation that does not exist. The strict-sequencing half is
   likewise policy [P] with the open hardware question **F#9**
   (`LIVE-CHECKS.md:52`, `docs/spec/protocol.md:187`) — which the report's disposition
   #11-12 says was named, but the line never names it. *Fix:* "…rather than raising
   [D + P] — `docs/spec/protocol.md` §3 and §5.6; the open hardware question is
   **F#9** in `LIVE-CHECKS.md`." (This also makes the report's claim true.)

5. **[SUGGESTION] `.agents/skills/loxone-protocol/reference/transport-and-auth.md:94-96`
   — the 10.5 h dead-entry incident kept as `[O]` is external history, not an in-repo
   capture.**
   The package kept it (as instructed) and the report discloses it has no `LC-` id
   (gap 5); but the very analogous 1011 report twelve lines above is deliberately
   tagged "[P … read as history, not as captures … **F#10**]". One convention should
   win. *Fix:* "an unbounded wait left one installation's entry dead for 10.5 h
   [I — external incident history; policy `docs/spec/transport.md` §7]" or open the
   LC entry; keep the narrative either way.

6. **[NIT] `transport-and-auth.md:118`** — cites "§5.2–5.3" but `SECURED_COMMAND_TIMEOUT`
   and the queue rules are entirely in `docs/spec/transport.md` §5.3 (§5.2 is
   read-back confirmation). Cite §5.3.

7. **[NIT] `aioloxone-lib/reference/api-contract.md:46`** — "awaiting one floods the log
   **and does not run it**" is attributed to `docs/contract.md` §Callback rule, which
   says only that it "flooded the log". Drop the second clause or stop citing the
   contract for it.

8. **[NIT] `live-check/reference/worked-examples.md:1`** — the new title "settled live
   checks" overstates: example 3 (`:61`) is "INCONCLUSIVE". "Live-check outcomes
   (written generically)" fits all three.

Accepted by design (no action): the `LC-12`/`LC-29` strings in
`release/reference/changelog-voice.md:4,19` are illustrative id *format* examples, not
pointers (file untouched by the package); the report's note that `docs/contract.md:47`
still says "old-fork bug" is correctly deferred to the contract lanes (A.2/F.12).

## Highest-risk checks — verdicts

1. **Rules unchanged, only sourcing.** I read the whole skill diff line by line and
   judged each of the 29 dispositions in the report's table against the pre-diff text.
   Every restatement preserves the operative rule: callback dispatch, retry set, alarm
   inversion lesson, fiction list ("do not port" → "do not re-derive" — same binding),
   temp-unit whole-token rule, 4003/4006 fatal policy (improved to [D+P], matching
   `auth.md` §8.1), salt rotation (now "at least hourly + bounded tunable count" —
   faithful to `auth.md` §5.2, which itself keeps 100 only as the tunable example),
   the two latin-1/UTF-8 switch-point helpers (names come from `auth.md` §3.5 — a
   clean-room-allowed source, not the reference code), the six fiction families, the
   integration-path rephrasings (behaviour preserved). **`max_msg_size` 5 MiB is not
   invented**: `docs/spec/transport.md:339-340` §6.5 specifies "default 5 MiB, one
   named constant". `loxone_timestamp` is gone from all skills (grep clean), replaced
   by the §9.2 one-helper-per-base rule + `vectors/timebase.json` (which really pins
   the epoch `0` and a negative value). Deviations found are notation-level: findings
   2-4 above.
2. **No dangling pointers.** A throwaway checker (in `$TMPDIR`, not the repo) extracted
   every `docs/spec/…§x`, `docs/contract.md§…`, `LC-…`, `F#…` and "verification-debt
   row N" citation from `.agents/skills/**` and verified file + heading/item/row.
   Results: 14 spec refs (all resolve on **this branch alone**, incl. ranges' inner
   items 5.3/6.3/6.4), `contract.md §Callback rule` ✓, LC-A.11-1 ✓, F#8/F#9/F#10/F#20 ✓
   (`LIVE-CHECKS.md:32,52,76,129`), verification-debt rows 7 and 12 ✓. One miss:
   finding 3. **Cross-lane risks: none** — no skill citation depends on text that
   exists only on `wp/F.6/F.7/F.9/F.10`; `docs/spec/`, `docs/contract.md` and
   `LIVE-CHECKS.md` are on `main`. Residual (non-blocking): owner patch 10's
   `copilot-instructions.md` hunk targets main's blob `6a1dd7c`; after this branch
   merges the file's preamble line differs, but the hunk's context is the map region
   so it still applies, and the patch header already orders generator-then-check;
   the owner applies the F.1/F.3/F.4 patch stack in queue order (F-QUEUE:33).
3. **Owner patch 10.** `git apply --check` clean on a detached `main` worktree
   (created, used, removed); applied there → `AGENTS.md` = **9169 bytes** < the
   10 240-byte limit, which `tests/meta/test_agent_files.py:36,139` really enforces.
   Every path the patch's map lists exists on `main` (checked all 21: `contract.py`,
   `errors.py`, `testing/`, `cli/`, `docs/spec/`, `docs/provenance/`,
   `scripts/provenance/run_gate.sh`, `check_coverage.py`, `tests/{corpus,provenance,
   testing,protocol,structure,controls,meta,fixtures}/`, WP-R prompt, `.claude/skills`)
   and the dropped ones (`statistics.py`, `redaction.py`) are genuinely absent. It
   fixes all four L-20 elements. Text defects: finding 1. **AGENTS.md is unchanged on
   the branch and the patch is not applied** (diff of `AGENTS.md` against base is
   empty; `copilot-instructions.md` carries only the regenerated preamble line).
4. **Bytecode + generator scope.** Per-commit `--stat`: `eab2105` = the two `.pyc`
   deletions + 28 new test lines only; `e8abe49`'s `sync-agent-files.py` diff is the
   single preamble line; `edf9cad` = 13 skill files; no other generated churn.
   Both non-vacuity proofs reproduced **by me**: `git add -f` a real `.pyc` →
   `test_no_compiled_bytecode_is_tracked` failed; removed → passed. Restored the old
   preamble line → regenerated → `test_copilot_preamble_never_requires_attribution_trailers`
   failed; generator restored + regenerated → 19/19 meta tests pass, tree clean.
5. **Disclosed history rewrite.** `git log cdcfdce..HEAD --format=%B | grep -iE
   'co-authored-by|assisted-by|signed-off-by'` prints nothing ✓. The rewritten
   message (`eab2105`) honestly describes its content (untrack two `.pyc`, add the
   guard test, non-vacuity line) — nothing about the rewrite is concealed in it, and
   the rewrite was disclosed in the handoff. **Judgement: correct call.** A commit
   body that quotes the literal `Assisted-by:`/`Co-Authored-By:` form breaks this
   repository's own mandatory gate (the review template greps every `%B` for exactly
   that) and confuses DCO tooling, which parses trailer-like lines regardless of
   prose context. `e8abe49` shows the right pattern: state the old wording without
   the literal trailer colon. Rewriting one's own unpushed commit is not prohibited
   for the runner (the prohibition "never rewrite the agent's commits" binds the
   reviewer).
6. **Scope.** The diff touches exactly: `.agents/skills/**` (13 files),
   `.github/copilot-instructions.md` (1 line), `scripts/sync-agent-files.py` (1 line),
   `CHANGELOG.md`, the two `.pyc` deletions, `tests/meta/test_repo_hygiene.py`,
   the patch, the report. Nothing under `src/`, `scripts/provenance/`, `AGENTS.md`
   or queue/prompt docs. `git status` clean, no `work/` or temp leftovers, no secrets
   or reference-identifiers in new prose (gitleaks passed; openHAB/lxcommunicator
   mentions are pre-existing [X] sources). Commit `34cbff2` mixes a disclosed ruff
   `noqa` placement fix into the CHANGELOG commit — trivial, disclosed, acceptable.

## What I re-ran (all in `.wt/review-F.4`, own worktree)

| Check | Result |
|---|---|
| `uv run python scripts/provenance/citations.py .agents/skills` | **0 hits, exit 0** ✓ |
| same on base `cdcfdce` skills (extracted to `$TMPDIR`) | **29 hits in 13 files, exit 1** ✓ — file/line list matches the report's table |
| `uv run python scripts/sync-agent-files.py --check` | clean ✓ |
| `uv run pytest tests/meta -q --no-cov` | 19 passed ✓ |
| `git ls-files '*.pyc' '*/__pycache__/*'` | empty ✓ |
| non-vacuity 1 (re-add `.pyc` via `git add -f`) | `1 failed` → restore → `1 passed` ✓ |
| non-vacuity 2 (old preamble line + regenerate) | `1 failed` → restore + regenerate → pass ✓ |
| `uv run prek run --all-files` | all hooks passed (incl. gitleaks, protected-files, provenance gate) ✓ |
| `uv run pytest` | **1776 passed**, coverage 99 % ✓ |
| `uv run python scripts/check_coverage.py coverage.json` | all 43 modules > 95 % ✓ |
| `git apply --check` patch 10 on `main` (detached throw-away worktree, then removed) | clean ✓; applied size 9169 B < 10 240 ✓ |
| citation checker (throwaway, `$TMPDIR`) | all resolve except finding 3 |
| trailer grep over `cdcfdce..HEAD` | empty ✓ |
| `git diff cdcfdce..HEAD` vs scope allow-list | exact match ✓ |

## Overall assessment

The clean-room objective is genuinely met — 29→0 without marker tricks, no invented
numbers, every rule preserved, both guards proven non-vacuous, whole suite green.
Finding 1 puts a fresh inaccuracy into the text destined for the protected
`AGENTS.md`, and the template's rule is absolute: anything red → do not merge.
**Fix for merge:** amend owner patch 10 per finding 1 (one sentence + one small hunk
per file, re-`apply --check` on `main`); findings 2-4 are one-line skill edits worth
folding into the same re-roll; findings 5-8 optional. After the re-roll this is a
clean merge candidate.

NOT MERGED
