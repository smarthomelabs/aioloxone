# REVIEW-R.2c — controls behaviour specs and vectors: NOT MERGED

Branch `wp/R.2c-controls-spec`, tip `c9a5755` (one commit, base `abf0853`),
reviewed from a detached worktree at that tip. `main` at review time:
`d5a468e` (R.2a merged at `6678ba6`; R.2b not yet merged). Decision:
**NOT MERGED** — two PROBLEM findings, both one-line text fixes inside this
lane's own files; everything else is green. This review is stacked on the
tip as `review/R.2c-findings`; it does not touch `wp/R.2c-controls-spec`.

## Findings

1. `[PROBLEM]` `docs/spec/controls/README.md` §Vectors (135-153) — the
   `current` field is under-documented for R.3/Go consumers. 10 cases in
   three vector files carry it
   (`controls-shading-security-intercom.json` ×7,
   `controls-lighting-inputs.json` ×2 — `ctl-lt-013`, `ctl-lt-014`,
   `controls-energy-audio-weather-system.json` ×1 — `ctl-au-002`, the
   `current` at :65; `ctl-lt-014` also uses `current` as an *input* key in
   `given`, which makes the undocumented extension key even easier to
   misread). The
   shared-shape contract (README §Vectors, "share one shape") lists only
   `id`/`source`/`given`/`expect`|`error`; only
   `controls-shading-security-intercom.json:4` documents `current` in its
   `note`, and `controls-energy-audio-weather-system.json:4` does not
   mention it although its own case carries it. WP-R §5.4 shares these
   vectors with the Go client, so the shared README — not a per-file note —
   must define the field. **Fix:** add to README §Vectors: “A case may
   additionally carry `current` — prose only, recording where today's merged
   builder differs from `expect` (a known defect or an open LC question).
   It is never an expectation; runners ignore unknown keys and never compare
   `current`.” Mirror that sentence into the
   `controls-energy-audio-weather-system.json` note.
2. `[PROBLEM]` `docs/spec/vectors/controls-energy-audio-weather-system.json:184`
   — the `parse_sys_info` fixture embeds `IP="10.0.0.2"`. RUN-R.2c forbids
   IPs in vector samples (AGENTS.md rule 2), and a private-range address in
   a committed fixture cannot be shown synthetic; the house standard already
   drops IPs from redacted material (`LIVE-CHECKS.md:441` “no token, no
   IP”). **Fix:** `IP="192.0.2.1"` (TEST-NET-1) or `IP="{ip}"` — the parser
   rule under test is value-agnostic.
3. `[NIT]` `docs/spec/vectors/controls-lighting-inputs.json:192` (`ctl-lt-014`)
   — the `current` note says the or-chain “collapses the explicit 0 to
   100 %”; under this case's own `given` (a current `HsvColor` with value
   30) the merged builder actually falls through to the **last-known 30 %**
   (`level = 0 or None → None`, then `current.value`), and 100 % only when
   no level was ever reported. The defect class, the pin and `expect` are
   correct; fix the note wording (“falls through to last-known, else 100 %”).
4. `[NIT]` `docs/spec/controls/audio.md:112` — truthiness sweep says
   presence “mask 1 or 2 is denied, only 3 is allowed”; the documented rule
   (v17 §AudioZoneV2 1595-1601, mirrored correctly in the normative
   section at 97-103) allows any mask with bits 0 **and** 1 set, so 7 is
   allowed too. **Fix:** “only both-bit masks (3, or 7 when the used-on-block
   bit is set) are allowed.”
5. `[NIT]` `docs/spec/controls/README.md` — no `## Improvements` section,
   while the run file's deliverable 3 says each spec file ends with one.
   The substance (N7, truthiness rules, format pins) is in §Value reading /
   §Numbers / §Spec decisions; either add a two-line §Improvements pointing
   there or record the conventions doc as exempt.
6. `[INFO]` cross-lane notation (for the R.6 reconciler, as with R.2a's
   `[P]`): this lane defines **`[S]`** = specification decision in its tag
   table (`README.md:26`, §Spec decisions). Verdict on merits: legend
   present, `[S]` is nowhere used for a hardware fact (grep across all 13
   files: no `[S]` line claims a firmware/observation fact), and every
   sampled `[I]` sits behind a named helper with an `LC-` id or an explicit
   `[S]` (audio.md:67/76 → LC-A.12-4; lighting.md:109 → LC-A.9-2;
   climate.md:71 → LC-A.11-1; intercom.md:67, daytimer.md:60 → named LC).
   `[S]` usage is sound; the `[S]` vs `[P]` split must be folded to one tag
   in R.6.
7. `[INFO]` dangling cross-lane pointer: merged `docs/spec/protocol.md:391`
   (R.2a) points at the “seconds since 2009 Miniserver-local” base for
   “v1-era statistics and AlarmClock `nextEntryTime`” saying the helper and
   live check “belong to the controls spec” — but `AlarmClock` is not
   modelled in the merged library and statistics are outside R.2c's family
   list, so this lane's specs do not and cannot carry it. No contradiction
   introduced by either lane; the reconciler must attach that [I] to the
   extras spec or its own LC.
8. `[INFO]` the Meter type-word conflict (report §Dispositions) —
   reproduced: v17 §Meter 4379 documents the fourth `details.type` value as
   `legacy (old meter objects)`; the shipped member carries the word
   (`MeterType.LEGACY`, `src/aioloxone/controls/energy.py:130`; also
   `LegacyRoomMode` in `climate.py:279`). A scratch line containing the word
   (outside `docs/spec`, since deleted) is **not** flagged by
   `citations.py` — `legacy` is not in its `TERMS` — it is flagged by the
   RUN-R.2c forbidden-word grep, which is this package's gate. The conflict
   is therefore real at the package-gate level and the owner question is
   stated crisply (narrow exemption for the documented term vs a rename at
   the contract gate); `energy.md:22-28` works under either answer. Worth
   one clarifying sentence in the report or the owner memo: it is the
   run-file word list, not the R.1 citation lint, that needs the exemption.
   No lint was weakened by this review.

## Merge-conflict note for the re-run

`LIVE-CHECKS.md`: `main` now carries `LC-R.2a-1..3` appended immediately
before `## Settled` (`main:1311-1394`); this branch appends `LC-R.2c-1/2`
at the same anchor, so a `git merge wp/R.2c-controls-spec` in `.wt/main`
conflicts there. Expected resolution: keep both sides (R.2a entries first,
then R.2c, both above `## Settled`); no content collision. R.2b's
`LC-R.2b-*` entries, when they land, append at the same anchor again.

## Verified green (re-runs by this review)

- **Package surface:** `git diff abf0853..c9a5755` touches exactly
  `docs/spec/controls/**` (13 files), `docs/spec/vectors/controls*.json`
  (4 files), `LIVE-CHECKS.md` (append-only, `## Settled` untouched),
  `docs/rework/reports/WP-R.2c.md`. Zero `.py`. Forbidden-word grep over the
  lane's files empty (exit 1); `citations.py docs/spec` prints nothing.
- **Language neutrality / N6:** every pinned snake_case name checked
  exists in the shipped code (21 spot-checked incl. `command_timer`,
  `command_automatic` — verified at `controls/climate.py:2084,2103`, N6 as
  decided; `plan_turn_on`, `packed_custom_temperature`,
  `unpack_custom_temperature`, `meter_registers`, `override_reason`,
  `parse_override_entries`, `active_state_from_raw`,
  `schedule_preset_commands`, `ac_action`, `ac_climate_mode`,
  `digital_value_is_on`, `timed_switch_is_on`, `nfc_access_events`,
  `alarm_*`, `jalousie_auto_command`, `smoke_causes`). No old-project
  identifiers found.
- **Contradiction pin 2a (`LC-R.2c-1`):** both sides confirmed. v17
  §Alarm 1124-1128: “0 = disable movement, 1 = enable movement”. Merged
  `controls/security.py:176-179,300-302` sends `dismv/0` for
  enable. The 2026-09-13 [O] evidence (skill `loxone-protocol`
  `reference/controls.md:10`) covers `on/{x}`/`delayedon/{x}` only — the LC
  claim “nothing covers `dismv`” holds; the entry is well-formed
  (read-only observe step, exact test, pass/fail, single flip helper named,
  safety language for the armed test). Vectors `ctl-se-005/006` carry the
  `current` fields and fail on the merged builder by construction.
- **Contradiction pin 2b (N7, `ctl-lt-014`):** defect confirmed at
  `controls/lighting.py:518` (`request_brightness_pct or brightness_pct`)
  and `:521` (`level or 100.0`); explicit 0 % never reaches the wire. The
  vector expects the intended `hsv(10, 20, 0)` per owner decision N7. (See
  finding 3 on the note's wording.)
- **Vectors:** all four files parse; 124 cases, ids unique; exactly one of
  `expect`/`error` per case; the only extra key is `current` (finding 1).
  Re-derived independently: `225<<8|0x30 = 57648` (the document's own
  worked example, v17 2386-2415 — verified in the text export),
  `225<<8|0x70 = 57712`, `(-50 & 0xFFFF)<<8|0x50 = 16764496`, `0x70 = 112`,
  `200<<8|0x10 = 51216`; sun 23400 s → 06:30, 1110 min → 18:30 (v17 313-317
  confirms the seconds/minutes inconsistency); 1 735 689 600 s and
  1 735 689 600 000 ms both → `2025-01-01T00:00:00+00:00`.
- **Citation spot-checks (14 rules vs the v17 text export):** WindowMonitor
  bitmask 1/2/4/8/16 + worst-state counters (6227-6248) ✓; IRCv2 override
  reason codes 0-20 (3090-3111) ✓ item by item; presence both-bits rule
  (1595-1601) ✓; `storageMax` “equals 100 % filled storage” (4387) ✓;
  pulse-mode “volup/voldown commands are to be sent instead of absolute
  values” (1566) + command words `volUp`/`volDown` (1651-1652) ✓; shortest
  dot-form examples `default/8` (2355), `temp(100,4483)` (2203) ✓; NFC
  `codeDate`/`historyDate` Unix **ms** (3853-3861) ✓; NFC history type
  allow/deny 0-6,10 vs 7-9,11-13 and optional-user list (3917-3934) ✓ — the
  dropped “no user ⇒ denial” heuristic is genuinely contradicted by types
  2/5; `startDrill` (5289-5290) ✓; Jalousie `auto`/`NoAuto` +
  `manualPosition` 0=open…100=closed (3785-3793) ✓; TimedSwitch documents
  exactly the two delay states + pulse semantics (5782-5810) ✓; Ventilation
  `ventReason` table (5992-6016) and `setTimer/{interval}/{speed}/{modeId}/
  {timerProfileIdx}` (6106) ✓; `TWMin`/`TWMax` since 15.0, defaults
  2700/6500 (2185-2193) ✓; §weatherServer section anchor (388-420) ✓.
- **Merged-docs drift list:** verified 3 of 3, not just 2 —
  `docs/controls/security.md:37` says `drill`, code ships `startDrill`
  (`security.py:348`); `docs/controls/shading.md:37` says `autoOn`/`autoOff`,
  SF says `auto`/`NoAuto`, code ships those (`shading.py:554`);
  `docs/controls/inputs.md:34` lists `active`/`lockedOn` for TimedSwitch,
  SF documents only the two delay states, code has only those
  (`inputs.py:440-444`). Merged code correct in all three, as claimed.
- **Dispositions:** 2 of 4 verified in spec text — the `autoState` fallback
  is replaced by marker-missing → `None` (`shading.md:49`); ColorPickerV2
  `activeScene` declared fiction with the Lightscene attribution
  (`lighting.md:111-114`).
- **`current` annotations:** all verified against the merged builders —
  `manualPosition/{100.0 - x}` float-interpolated (`shading.py:250`),
  `moveToPosition/{clamped}` (`shading.py:693`), `hsv(...)`/`temp(...)`
  spaced + raw float value (`lighting.py:455,463,530`), tts volume segment.
- **Secrets/process:** prek `--all-files` green incl. gitleaks; vector
  fixtures carry only `00000000-…-00N` synthetic uuids (one IP exception =
  finding 2); trailer scan `abf0853..c9a5755` clean; commit subject and
  body style per AGENTS.md.
- **Full README §4.6 battery** (review worktree,
  `PYTHONDONTWRITEBYTECODE=1`, no residual `__pycache__`): `pytest -q`
  **1774 passed**; `ruff check` + `format --check` pass; `mypy` strict
  clean; `check_coverage.py` OK (43 modules > 95 %);
  `prek run --all-files` all hooks Passed.
- **Vector-shape consistency with merged R.2a:** same
  `{vectors_version, layer, note, cases}` shape, new `layer: "controls"`;
  no conflict with `docs/spec/protocol.md` timebase rules (2009-UTC,
  Unix s/ms, sunrise-seconds/sunset-minutes contradiction identical);
  N7 rule appears only in this lane, no overlap with R.2a.

## Assessment

Request changes: findings 1 and 2 (one sentence + one token each, both in
`docs/spec/`); findings 3-5 are free riders on the same touch. On the re-run
the merge in `.wt/main` will hit the known `LIVE-CHECKS.md` anchor conflict —
keep both sides.

NOT MERGED

## Second pass — MERGED

Branch `wp/R.2c-controls-spec`, tip `d4a78f2` (`c9a5755` spec →
`8264723` first review → `d4a78f2` fixes), reviewed delta-only
(`8264723..d4a78f2`) from a detached worktree at the tip; the first pass's
green items were not re-reviewed. `main` at merge time: `4196798`
(R.2a merged at `6678ba6`; R.2b not merged — no race observed; single
attempt, no `index.lock`). Decision: **MERGED**, merge commit `04d4984`.

1. `[PASS]` Finding 1. README §Vectors defines the top-level `current`
   key verbatim per the fix text (prose only, never an expectation,
   runners ignore unknown keys and never compare it) and states no
   `given` key is ever named `current`; the energy file's `note` mirrors
   it and the lighting note records the rename. Mechanical check over
   all four `controls*.json`: zero cases carry `current` inside `given`;
   exactly 10 extension-`current` cases remain — shading-security-intercom 7
   (`ctl-sh-001/002/003/007/010`, `ctl-se-005/006`), lighting-inputs 2
   (`ctl-lt-013/014`), energy-audio-weather-system 1 (`ctl-au-002`),
   climate 0.
2. `[PASS]` Finding 2. `ctl-sy-009` now carries `IP="192.0.2.1"`
   (TEST-NET-1; the BOM and rest of the fixture untouched). Sweep over
   `docs/spec/controls docs/spec/vectors/controls*.json`: the only
   IP-shaped strings apart from that address are version numbers
   (`13.3.1.10`, `12.2.9.14`, `17.2.8.28` ×2, `12.4.2.24`, `11.3.1.26`,
   the fixture's own `Version="17.0.7.14"` ×2), each verified in context.
3. `[PASS]` NITs 3–5. `ctl-lt-014`'s `current` note now reads "drops the
   explicit 0 % in favour of the last-known brightness (30 % here; only
   when no level was ever reported does it reach 100 %)" — matches its
   own `given` (`last_color.value` 30). `given.current` →
   `given.last_color` in `ctl-lt-013/014/016`: the delta diff moves only
   the key name and the two notes; every `expect` is byte-identical.
   `audio.md` sweep line now denies masks 1/2 and allows "both-bit
   masks — 3, or 7 when the used-on-block bit is set", matching the
   normative §presence rule (v17 §AudioZoneV2 1595-1601). README gained
   the short `## Improvements` pointer. Cosmetic only, not a finding:
   the §Vectors paragraph keeps one over-long source line; markdown
   width is not linted and `prek` passes.
4. `[PASS]` Truncation-incident integrity. The committed energy vector
   file parses (`python3 -m json.tool`), 39 cases, ids unique, exactly
   one of `expect`/`error` per case.
   `git diff 8264723..d4a78f2 -- <energy file>` shows exactly two lines:
   the note sentence and the IP swap — no content loss versus the
   first-pass-reviewed state, so the restore-from-git + re-edit was
   faithful. Delta file-set is exactly five: `docs/spec/controls/README.md`,
   `docs/spec/controls/audio.md`, the two vector files,
   `docs/rework/reports/WP-R.2c.md` (the runner's fix record incl. the
   incident disclosure and the finding-7 statement for the reconciler).
   Zero `.py`, nothing outside the lane.
5. `[PASS]` Gates. `citations.py docs/spec` prints nothing (and is not
   vacuous: the 17 lane files are walked-and-scanned, a synthetic
   `PyLoxone helpers.py:392` line hits, a clean line does not);
   forbidden-word grep (`pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b`)
   over the lane's deliverables empty (exit 1); all four vector files
   parse; trailer scan `main..HEAD` empty.
6. `[PASS]` Battery (review worktree, tip `d4a78f2`): `ruff check` +
   `ruff format --check` pass; `mypy` strict clean (112 files);
   `pytest -q` **1774 passed**; `check_coverage.py` OK (43 modules
   > 95 %); `prek run --all-files` every hook Passed. The known tracked
   `scripts/__pycache__` `.pyc` was rewritten by the local run, restored
   via `git checkout --`, never committed, not counted; later runs used
   `PYTHONDONTWRITEBYTECODE=1`.
7. `[MERGE]` Merged `--no-ff` in `.wt/main`: merge commit **`04d4984`**
   (parents `4196798` + `d4a78f2`). The predicted `LIVE-CHECKS.md`
   anchor conflict was the only conflict (`merge-tree` agreed).
   Resolution keep-ALL-sides: `LC-R.2a-1..3` (main) then `LC-R.2c-1/2`
   (branch), both above `## Settled`; the branch contributes exactly its
   68 added lines. One trap recorded for future anchor merges: both
   sides' last entries end with the identical lines
   `- **Result:** open` + blank + `## Settled`, so git folded the shared
   suffix outside the conflict — stripping only the three marker lines
   silently dropped `LC-R.2a-3`'s `- **Result:** open`. Caught by
   reconstructing the expected keep-all file and comparing byte-exact;
   the amended merge commit restores it, and both parents' full line
   sets are provably present. No R.2b entries were in main at merge
   time; whoever merges R.2b hits the same anchor with the same rule.
   Post-merge on `main`: full `uv run pytest -q` **1774 passed**,
   `check_coverage.py` OK, `citations.py docs/spec` clean across the
   now-merged cross-lane surface (25 files walked and scanned,
   R.2a + R.2c, zero hits). Worktree `.wt/review-R.2cb` removed after
   the merge; `.wt/main`, `.wt/R.2c`, `.wt/R.2b`, `.wt/review-R.2b`
   left in place.

**MERGED** at `04d4984`. Findings 6–8 of the first pass remain INFO
items for the R.6 reconciler (`[S]` vs `[P]` fold; the dangling
2009-base pointer in `docs/spec/protocol.md:391`; the `legacy`
type-word owner question — run-file word list, not the citation lint,
needs the answer).
