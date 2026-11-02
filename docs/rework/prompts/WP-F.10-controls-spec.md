# WP-F.10: Controls spec fixes — escaping ownership, range policy, secured path, family errors

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/F.10-controls-spec` off `main` |
| Depends on | nothing to start. S-52's transport half lands in WP-F.8; use the same sentence |
| Runs in parallel with | WP-F.6, WP-F.7, WP-F.8, WP-F.9, WP-F.11, and R.3 wave 1 |
| Size | M–L (≈ 2 days; split S-66…S-76 into a second session if needed) |
| Blocking | **Must merge before the R.3 wave-2 lanes `controls-lighting`, `controls-climate`, `controls-shading` and `controls-energy` start.** S-52 and S-58 are blocking; the rest are major or minor |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-F.10 -b wp/F.10-controls-spec main
cd ~/github/wt/aioloxone-F.10
```

Read first:
- `AGENTS.md`.
- `docs/rework/prompts/WP-R-clean-room-rewrite.md` §3, §4, §5.1, §7.3.
- `docs/rework/queue/RUN-R.2a.md`, paragraph **"Your role"** (binding: you are the spec team).
- `docs/spec/controls/*.md` and the four `controls-*.json` vector files.
- `docs/spec/protocol.md` §4.2; `docs/spec/auth.md` §6; `docs/spec/transport.md` §5.
- `LIVE-CHECKS.md` (LC-A.9-*, LC-A.10-*, LC-A.11-*, LC-A.12-*, LC-R.2c-*).
- *Structure File* v17 (`~/Library/Caches/pyloxone/StructureFile-v17.txt`, with the .pdf for
  page numbers).

**Files this package may edit:** `docs/spec/controls/*.md`, `docs/spec/vectors/controls-*.json`,
appended `LIVE-CHECKS.md` entries (including the *Settled* restatements of S-57), and your
report.

## Goal

The four controls lanes must get one rule for escaping and one rule for ranges, a stated path
for secured controls, and family specs that match the Structure File, with vectors for every
crisp rule.

## Findings

### Cross-cutting (README and several families)

- **S-52 — blocking-for-R.3 — nobody owns escaping of action segments.**
  - `controls/README.md:34-37` says escaping "belong[s] to the transport layer, not here".
  - `inputs.md:117-121` (TextInput escapes `%`, `/`, `?`, `#`) and `audio.md:94` (tts
    percent-encodes everything outside the unreserved set) escape inside the builders.
  - `transport.md:260-261` defers back: "escaping per the controls spec".
  - Vectors `ctl-au-001` (`tts/a%20b%26c`) and `ctl-au-002` expect output that is already
    escaped. The result is double escaping or none at all.
  - The two family escapers also disagree on spaces and non-ASCII characters.
- **S-53 — major — "raise" and "clamp" both apply to out-of-range arguments.**
  - `README.md:46-50` says out-of-range arguments raise.
  - `README.md:88-92` says builders clamp.
  - The vectors split the same way: Jalousie `ctl-sh-003` (150 → 0) and Window `ctl-sh-010`
    clamp; Ventilation `ctl-cl-027` raises `argument_out_of_range`.
- **S-54 — major (security) — no rule sends an `isSecured` control through `ios`.**
  - SF v17 Controls / Mandatory fields (.txt ≈ 497): `isSecured` = "whether or not the
    visualisation password has to be entered for this control".
  - `access-security.md:56-60` and `intercom.md:80-82` defer to "the transport layer", and the
    README has no rule.
  - `ctl-se-008` pins only `is_secured: false`.
  - The contract's `Command` has no visualisation-password input. That is an owner question;
    name it.
- **S-55 — minor — three vectors use the RFC uuid shape.** `ctl-ic-005` (json:396),
  `ctl-en-006` (json:37) and `ctl-sy-013` (json:206) use 8-4-4-4-12. The Loxone form is
  8-4-4-16 (v16 p. 23, `protocol.md` §4.2).
- **S-56 — minor — ids that implementers cannot resolve.** `PC-18` (lighting-inputs.json:137),
  `PC-30` (`ventilation.md:24, 64`), `PS-27` (`README.md:115`, `access-security.md:138`) and
  `F#31` (`inputs.md:120`) are earlier review ids. None of them is defined in `LIVE-CHECKS.md`.
- **S-57 — major — two cited observations are not recorded where implementers can read them.**
  - "[O live run 2026-09-10]" and "[O verified 2026-09-13]" appear 11 times, including the
    Alarm arm mapping (`access-security.md:26-41`) and the Ventilation "confirmed negative"
    (`ventilation.md:5-18`).
  - `LIVE-CHECKS.md` §Settled reads "None yet".
- **S-9 (controls part) — minor — an external-tracker issue number.** `intercom.md:36` cites
  an external-tracker issue number ("field incident #…"), which points implementers at a source
  they must not read.

### Lane controls-lighting

- **S-58 — blocking-for-R.3 — the prose and the vectors disagree on an empty `activeMoods`.**
  - `lighting.md:194-195` says "`activeMoods` `[]` … empty = all moods off, not unknown".
  - `ctl-lt-007` (lighting-inputs.json:96) expects `active_moods: []` → `is_on: null`.
  - `lighting.md:37-41` never states the priority between moods, circuits and master.
  - The source text of `ctl-lt-006` says "on … brightness 0", while the vector expects
    `is_on: false`.
- **S-59 — major — the Dimmer percent↔position rescale exists only in the vectors.**
  `ctl-lt-009…012` encode 0 % → 0 and otherwise `min + p·(max−min)/100`, with a reading at or
  below min giving 0 %. `lighting.md:81-91` gives only an anecdote: no formula, no rounding,
  no `position` scale.
- **S-60 — major — crisp rules lack vectors, and one claim of coverage is false.**
  - No vector covers:
    - the kelvin clamp into `TWMin`/`TWMax`, including "a 2200–3000 K block never receives
      4000" (`lighting.md:142-145`);
    - the 4000 K default;
    - the turn-on order 777 → first non-off mood → `plus` (`:45-51`);
    - the `presence` both-bits rule (`:23`);
    - `sequenceColorIdx` −1 vs 0 (`:107`);
    - the TWMin fallback order (`:109`);
    - TimedSwitch −1 (`inputs.md:45`).
  - `inputs.md:156-158` claims Radio and TextInput vectors exist, but the file has only
    `ctl-in-001…005`.
- **S-61 — major — the −1.0 analog "error sentinel" destroys real readings.**
  - `inputs.md:26-28` and `ctl-in-004/005` (json:361, 382) decode −1.0 to None.
  - `ctl-in-005` cites [D §InfoOnlyAnalog], but SF v17 .txt 2933-2948 defines only `format` and
    `value`. A real −1.0 °C becomes "no reading".
- **S-62 — minor — `setBrightness/0` is tagged [D] as "the off command".** `lighting.md:122`
  and `ctl-lt-017` say so, but SF v17 says only "updates the sequencers brightness".
- **S-63 — minor — the requested colour's `v` is silently replaced.** `ctl-lt-013` (json:175)
  turns `hsv(10,20,30)` with no brightness into `hsv(10, 20, 100)`. The prose (`:137-140`) does
  not say so.
- **S-64 — minor — `ctl-lt-008` uses an unlisted circuit type and the wrong citation.**
  `ctl-lt-008` (json:111) uses `circuit_type: "DimmValue"`, which is not a listed circuit type,
  and cites the `masterValue` detail lines.
- **S-65 — minor — the colour separator default differs from the documented grammar without
  saying why.** `lighting.md:120-121` uses `", "`. SF v17 .txt 2257-2258 uses
  `hsv({hue},{saturation},{value})`. LC-R.2c-2 exists, but the README says "the document wins".

### Lane controls-shading (shading, access-security, intercom)

- **S-66 — major — Jalousie `mode` is decoded as the sun-automation marker.**
  - `shading.md:48` does so, but SF v17 Jalousie States says "mode — ConfigMode, not
    documented". The automation state is `autoActive`.
  - The rule is [O] with no LC id (CG-6).
- **S-67 — major — missing security vectors, and a wrong default for `output`.**
  - No vector covers:
    - the NFC history allow/deny set, including "unknown type counts as denied"
      (`access-security.md:122-133`);
    - `output` −1;
    - WindowMonitor bit decoding (`shading.md:124-130`);
    - the Alarm mode decode.
  - `ctl-se-010` defaults a missing `output` to 0, which SF v17 NFC history defines as "first
    factor of two factor authentication".
- **S-68 — minor — `ctl-ic-006` cites a non-id and contradicts the prose.** `ctl-ic-006`
  (json:407) cites "LC-A.10", which is not an id (it should be LC-A.10-6). Its "any other
  readable value ringing" contradicts `intercom.md:14` ("≥ 0.5").

### Lane controls-climate (climate, ventilation, daytimer)

- **S-69 — major — the `activeMode` split at 112 contradicts the documented flag and rests on
  false arithmetic.**
  - `climate.md:40-46` says 112 "is the smallest uint32 whose 0x10 bit is set with temperature
    0". That is false: 16, 48 and 80 also have the bit at 0 °C (112 = 0x70).
  - SF v17 IRC Daytimer v2 (.txt ≈ 2398): "If the 5th bit is set, the value contains a custom
    temperature".
  - So 48 decodes as unknown. `ctl-cl-008`'s source text repeats the error.
- **S-70 — major — the IRCv2 `capabilities` bit numbering is ambiguous, with no LC id and no
  vector.** `climate.md:62` writes "bit1 … bit6" for SF v17's "1 Bit … 6 Bit"
  (.txt 3035-3041, 3191-3196). Whether "1 Bit" means mask 1 or mask 2 is the same ambiguity
  LC-A.12-2 tracks.
- **S-71 — major (clean room) — `ventilation.md` cites a decision record that is off the
  allow-list.** `ventilation.md:4` cites `docs/decisions/A.11-ventilation-model.md`. That file
  is not on the R.3 allow-list and contains old-project references.
- **S-72 — minor — [D] overclaims on the daytimer vectors.** `ctl-dt-002` tags
  "from inclusive / to exclusive" [D]; the document does not say it. `ctl-dt-003` tags the
  midnight wrap [D] (energy…json:218, 224), while `daytimer.md:44-46` itself says [I]
  LC-A.11-9.
- **S-73 — minor — "send nothing" is encoded as `action: ""`.** `ctl-cl-016` (climate.json:97)
  does this, and an empty action is itself sendable.
- **S-74 — minor — the Economy offset floor is tagged [D].** `climate.md:94` tags the 0.5 floor
  [D]. The 0.5 step in the Structure File belongs to other commands.

### Lane controls-energy (energy, audio, weather, system)

- **S-75 — major — PVProductionForecast state names and reply shape contradict SF v17.**
  - `energy.md:156-162` uses `period`, `periodValue`, `dayAfter` and "a JSON array of 24 hourly
    entries per day".
  - SF v17 .txt 4801-4846 uses `inputperiod` (h), `period` (kWh), `today`, `tomorrow`, `after`,
    `ready`, `timestamp`, `cycleFrom`, `cycleUntil` and `errorInfo`.
  - `getForecasts` returns an **object** `{"today":[{t,v}…],"tomorrow":[…],"after":[…]}`.
  - `periodValue` and `dayAfter` appear in neither Structure File version.
- **S-76 — minor — three "§5.3 pins" have no vector.** PowerUnit flags and fuses
  (`energy.md:89-92`), the EnergyFlowMonitor signs (`:127-130`) and the EnergyManager
  `activeUntil` 0 rule (`:177-181`).

## Deliverables

1. **S-52.**
   - `README.md` §Command construction: builders return the **final, escaped** action segment,
     and the transport inserts it verbatim and never re-escapes.
   - Keep the two family escapers (TextInput, tts). Say explicitly that they differ and why,
     each with its own LC.
   - Use exactly this sentence so WP-F.8 can mirror it in `transport.md` §5.1: "The transport
     inserts the controls builder's action segment verbatim and never re-escapes it; credential
     path segments follow auth §3.5."
2. **S-53.** One README rule, recommended:
   - continuous scales (percent, position, temperature) **clamp**;
   - enumerations (mode ids, views, table ids) **refuse** with `argument_out_of_range`.

   Tag each family command with its class, align `ctl-cl-027` or justify the exception, and
   delete the contradicting sentence.
3. **S-54.**
   - README rule: a command to a control whose `isSecured` is true is sent **only** through the
     secured path (`auth.md` §6). The builder output is the same; the route differs.
   - Add an `is_secured: true` vector (`requires_code: true`).
   - Name the contract question (where the visualisation password enters a `Command`) as an
     owner item in your report.
4. **S-55.** Use 8-4-4-16 uuids in the three vectors.
5. **S-56.** Restate each fact inline with its real source, or cite an existing LC id. Remove
   the earlier review ids.
6. **S-57.** For each "[O live run …]" claim, either append a **Settled** `LIVE-CHECKS.md` entry
   restating the result (date, what was read back, outcome; no house data, no device names, no
   uuids), or retag the rule [I] with an `LC-F.10-<n>`. You may read the predecessor's
   live-check record as the spec team, but restate it; never quote code.
7. **S-58.** Write the lighting on/off decision order in `lighting.md` §LightControllerV2 as
   numbered steps (moods, then circuits, then master, then unknown). Make `:195` and `ctl-lt-007`
   agree; pick one meaning for `[]` and justify it. Correct `ctl-lt-006`'s source text.
8. **S-59.** State both Dimmer formulas, the 0-is-off rule, the at-or-below-min rule, the
   rounding (to what precision, and which rounding mode), and the `position` scale. Cite
   `ctl-lt-009…012`.
9. **S-60.** Add vectors for every rule listed under S-60, or correct `inputs.md:156-158` to
   match the vectors that exist. Prefer adding the vectors.
10. **S-61.** Drop the [D] tag. Recommended: remove the −1.0 → None rule for generic analog
    values, keeping it only for a named state that documents it, behind an `LC-F.10-<n>`. Update
    `ctl-in-004/005`.
11. **S-62…S-65.**
    - S-62: retag `setBrightness/0` as [I] with LC-A.9-2.
    - S-63: state the requested-`v` rule.
    - S-64: use `Dimmer` and the correct citation in `ctl-lt-008`.
    - S-65: either default to the documented `hsv(h,s,v)` form or state why field traffic
      overrides the document (LC-R.2c-2).
12. **S-66.** Drop the Jalousie `mode` decoding (use `autoActive`), or tag it [I] with a new LC.
13. **S-67.** Add the missing security vectors, and make a missing `output` decode to null, not
    0.
14. **S-68.** Change `ctl-ic-006` to LC-A.10-6, pick one ringing rule, and add a 0.3 case.
15. **S-69.** Decode `activeMode` as custom when `raw & 0x10` is set; otherwise use the mode
    table. Fix the sentence and `ctl-cl-008`'s source text, and add raw = 16, 48 and 80 cases.
    Keep LC-A.11-1 for the remaining doubt.
16. **S-70.** Give the numeric masks, tag them [I] with LC-A.12-2 (or a new LC), and add a
    vector.
17. **S-71.** Delete the pointer to `docs/decisions/…` and keep the facts in the paragraph,
    sourced.
18. **S-72…S-74.** Retag `ctl-dt-002/003`, and state the inclusive/exclusive rule in
    `daytimer.md` (tagged honestly). Make `ctl-cl-016` expect `null` and say so in the prose.
    Retag the Economy floor [P].
19. **S-75.** Rewrite PVProductionForecast from SF v17 .txt 4796-4848 and add a `getForecasts`
    parse vector.
20. **S-76.** Add one vector each for the PowerUnit flags/fuses, the EnergyFlowMonitor signs and
    `activeUntil` 0.
21. **S-9 (controls part).** Remove the issue number from `intercom.md:36` and keep the fact.

## Tests / verification of the fix

- Recompute every numeric vector you add or change (packed temperatures, masks, rescale) with a
  throwaway `python3 -c` and record the command. The reviewer recomputed the existing packed
  temperatures, sun times, weekday, lamelle, volume masks and LoadManager mask; they are correct.
- For S-52 and S-53, list every builder-output vector and the escaping or range class it
  exercises, and show no family left without a class.
- Check every `[D …]` you keep against the SF line you cite. Report a table: rule, tag, SF line.

## Out of scope

- `transport.md` (WP-F.8 mirrors S-52).
- `auth.md` and `docs/contract.md` (the S-54 contract question goes in your report).
- `docs/decisions/` and `docs/controls/` (outside `docs/spec/`; report them).
- Code.

## Rules

- **Spec-team rules:** `RUN-R.2a.md` "Your role" applies in full. In particular:
  - Write only the files listed above.
  - No code files.
  - Every rule carries a non-code source tag; [I] rules carry an LC id (CG-6).
  - No old-project identifiers, file:line citations or review ids.
  - The §5.1 truthiness rule applies: an explicit 0, `"0"` or `""` is a value, not "absent".
- No real house data, device names, uuids, codes or NFC ids in prose, vectors or LIVE-CHECKS
  restatements.
- Never contact a Miniserver or Home Assistant. No `mcp__loxone__*` tools.
- Commits: conventional (`docs(spec): …`). **No AI attribution trailers** (no
  `Co-Authored-By`, no `Assisted-by`) and no `Signed-off-by` added by you. **Never push.**

## Verification commands

```bash
cd ~/github/wt/aioloxone-F.10
uv run python scripts/provenance/citations.py docs/spec
# clean-room gate grep: the second-to-last command of the verification block in docs/rework/queue/RUN-R.2a.md, run on docs/spec, prints nothing
grep -rnE '\bPC-[0-9]+|\bPS-[0-9]+|F#31|docs/decisions|#[0-9]{3}\b' docs/spec/controls docs/spec/vectors/controls-*.json   # empty
grep -rnE '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"' docs/spec/vectors/controls-*.json   # empty (no RFC-shape ids)
for f in docs/spec/vectors/*.json; do python3 -m json.tool "$f" >/dev/null || echo "BAD $f"; done
uv run prek run --all-files
```

## Report

`docs/rework/reports/WP-F.10.md`, committed and printed. It contains:
- each finding id and its disposition, grouped by lane;
- the rule/tag/SF-line table;
- the vectors added, with their recomputation commands;
- the Settled or [I] disposition of every S-57 claim;
- the owner items (S-54 contract question; the files outside `docs/spec/` from S-71).

Do not merge.
