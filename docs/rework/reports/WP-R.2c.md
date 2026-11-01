# WP-R.2c — controls behaviour specs and vectors (spec team)

Work package: R.2c (spec team, `docs/rework/queue/RUN-R.2c.md`).
Branch `wp/R.2c-controls-spec`, cut from `main` at `abf0853`
(`docs(rework): R.1 merged at 5909b56; R.2 spec team dispatched`).
Spec team only: prose and JSON, no code, no CHANGELOG entry (the
contract gate, not this branch, ships behaviour).

## What was produced

13 specification files under `docs/spec/controls/`:

`README.md` (shared conventions: command construction, number format,
truthiness rules 1-4, ranges/clamping, timestamp bases, credential
fields, vector shape) and one file per family: `lighting.md`,
`inputs.md`, `shading.md`, `access-security.md`, `intercom.md`,
`climate.md`, `ventilation.md`, `daytimer.md`, `energy.md`, `audio.md`,
`weather.md`, `system.md`.

Four vector files under `docs/spec/vectors/`, 124 cases total, one
shape (`vectors_version: 1`):

| File | Cases | Families |
|---|---|---|
| `controls-lighting-inputs.json` | 25 | lighting (20), inputs (5) |
| `controls-shading-security-intercom.json` | 32 | shading (14), access-security (12), intercom (6) |
| `controls-climate.json` | 28 | climate (22), ventilation (4 — ids `ctl-cl-025..028` share the file), plus packed-temperature shared cases |
| `controls-energy-audio-weather-system.json` | 39 | energy (8), audio (9), weather (4), system (13), daytimer (5) |

Two `LC-` entries appended to `LIVE-CHECKS.md` (Open): **LC-R.2c-1**
(`dismv/{n}` argument polarity — document and merged library
contradict) and **LC-R.2c-2** (numeric argument form and the
`hsv(...)`/`temp(...)` separator on the io command path). No other file
in `LIVE-CHECKS.md` was touched; the section `## Settled` still says
"None yet".

## Rule counts by evidence tag (tag mentions per file)

| File | [D] | [O] | [R] | [X] | [I] | [S] |
|---|---|---|---|---|---|---|
| README.md | 11 | 6 | 1 | 1 | 3 | 10 |
| lighting.md | 51 | 6 | 2 | 1 | 8 | 1 |
| inputs.md | 35 | 5 | 1 | 2 | 3 | 4 |
| shading.md | 40 | 2 | 1 | 0 | 4 | 5 |
| access-security.md | 45 | 7 | 1 | 3 | 2 | 11 |
| intercom.md | 22 | 0 | 1 | 1 | 3 | 8 |
| climate.md | 56 | 4 | 4 | 3 | 7 | 4 |
| ventilation.md | 18 | 4 | 1 | 1 | 0 | 2 |
| daytimer.md | 24 | 0 | 1 | 0 | 3 | 2 |
| energy.md | 42 | 4 | 1 | 0 | 3 | 6 |
| audio.md | 34 | 2 | 1 | 0 | 6 | 3 |
| weather.md | 14 | 4 | 1 | 0 | 2 | 3 |
| system.md | 11 | 10 | 1 | 7 | 3 | 11 |

Sources used: *Structure File* v17 (v16 where older), the
`LIVE-CHECKS.md` observation record (F#, dated runs, LC-A.* entries),
the Config-binary reverse-engineering notes (`control-classes.md` and
companions, never the forbidden ones), and other clients as a behaviour
reference only. No spec rule cites library code as its source; code was
read to align builders and to compute vector values.

## Dispositions (rules that did not carry over, and conflicts)

**Dropped as old-implementation-only, restated positively or left out:**

1. Radio duplicate-label `" (2)"` suffix — presentation policy, not
   protocol; it is the consumer's naming choice [S].
2. `autoState` fallback for the Jalousie auto marker — the spec requires
   the documented marker and maps a missing one to *unknown*, not to a
   guessed state.
3. NFC "user-less entry implies denial" heuristic — replaced by the
   documented type-code rule (history types 0-6 and 10 allow, 7-9 and
   11-13 deny, unknown types deny rather than guess) [D §NFC 3909-3929].
4. ColorPickerV2 `activeScene` — declared fiction: the key belongs to
   Lightscene sections, the picker documents no such state
   [D absence].

**Word conflict needing an owner decision (gate rule, not a protocol
question):** the fourth documented Meter `details.type` value (v17
line ~4379, the "old meter objects" class) is spelled with a word the
provenance gate forbids under `docs/spec/` and that the shipped member
name also carries. The spec describes that class by document reference
and role only. Either the gate grants a narrow exemption for the
documented term or the contract gate renames the member; the specs keep
working either way because they cite the line, not the word.

**Merged *docs* drift found (specs follow the document; the merged
docs files should be corrected in a docs PR — the merged *code* is
right in all three):**

- `docs/controls/security.md` says the smoke-alarm drill word is
  `drill`; v17 §SmokeAlarm 5288-5290 documents `startDrill` and the
  code ships `startDrill` (vector `ctl-se-007`).
- `docs/controls/shading.md` says the Jalousie automation words are
  `autoOn`/`autoOff`; v17 §Jalousie 3785-3790 documents `auto`/`NoAuto`
  (vectors `ctl-sh-005/006`).
- `docs/controls/inputs.md` lists `active`/`lockedOn` states for
  TimedSwitch; v17 documents only the two delay states (vector
  `ctl-in-003`).

**Merged *code* pins found while computing vectors (each is a vector
case with a `current` field; none is a spec change):**

- **N7 violation, truthiness class:** `plan_turn_on`/`plan_temp_turn_on`
  choose the brightness with an `or`-chain, so an explicitly requested
  0 % collapses to the last-known/100 % brightness
  (`ctl-lt-014`). This is exactly the defect class owner decision N7
  forbids; the vector fails on the merged builder by design.
- **`dismv` polarity:** merged sends `dismv/0` for "enable motion",
  v17 §Alarm 1124-1128 reads the value as the movement effect, so [D]
  says `dismv/1` (`ctl-se-005/006`, **LC-R.2c-1**).
- **Trailing `.0` family** (README §Numbers requires the shortest form;
  every member is the same LC-R.2c-2 question): `manualPosition/70.0`
  (Jalousie), `moveToPosition/100.0` (Window), Gate position, tts
  volume segment, plan-turn-on fallback `hsv(..., 100.0)`
  (`ctl-sh-001/002/003/007/010`, `ctl-lt-013`, `ctl-au-002`).
- Upgrades already reflected in prose: WindowMonitor code table, IRCv2
  override-reason table 0-20, presence both-bits rules,
  `storageMax` = 100 %, pulse-mode `volUp`/`volDown` mandate — all now
  cited [D] rather than [X]/[I].

## Vector computation (non-vacuity)

Every expected value was computed from the cited source during this
package, not guessed: packing/unpacking, format, rescale, clamps, decoders,
parsers and command strings were evaluated with throwaway stdlib-only
scripts against the clean inputs and the document's own worked example
(`22.5 °C heating → 57 648` is the document's number, and
`(225 << 8) | 0x30` reproduces it; 57 712 = `| 0x70`, 16 764 496 = the
int16 wrap of −50 with the cooling flag, 112 = flag byte alone,
51 216 = `200 << 8 | 0x10`). 23400 s → 06:30 and 1110 min → 18:30 follow
the documented mixed units; 1 735 689 600 s and 1 735 689 600 000 ms both
land at `2025-01-01T00:00:00+00:00` (Unix bases). The `current` fields
name the five places where the merged builder disagrees with the spec —
each vector therefore fails on at least one known implementation, so
none is vacuous; the truthiness pin (`ctl-lt-014`) and the polarity pin
(`ctl-se-005/006`) fail by construction.

## §5.1 truthiness sweep — where it binds

Covered per family in each spec's *Improvements*, concretely: `"0"`/0 as
a value everywhere (brightness, playState stopped, ventReason basic,
severity informational, sun midnight, storage percent 0); the error
sentinels `-1` (analog) and `-1337` (wallbox price) as *no
information*; boolean-vs-number separation (colour decoders, PlayState,
weather ids); missing-optional vs streamed-empty (LCV2 master keys,
weatherServer absence, notification plain text); clamp edges (position,
lamelle, gate, ventilation speed, comfort tolerance); negated-sentinel
fields (`activeTimerProfile` −1/−2/−3, presence both-bits, `dismv`
itself).

## §5.3 pins the vectors enforce

Fiction negatives (audio `on/off/mute/source`, Jalousie `autoOn`,
Gate `moveToPosition` as a *documented* word), polarity pairs
(dismv, arm directions, `manualPosition` inversion vs Window's plain
count), packing round-trips, decode matrices (digital, bell, playState,
severity, weather ids with the 8/9 gap, NFC types), timestamp bases
(ms vs s vs 2009 vs mixed sun units), parser policies (skip-don't-abort,
BOM, 1 MiB cap, token-swap repr), and the format rules above.

## Commands run

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q
uv run python scripts/check_coverage.py
uv run prek run --all-files
uv run python scripts/provenance/citations.py docs/spec
grep -rniE 'pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b' docs/spec/controls docs/spec/vectors/controls*.json
python3 -m json.tool docs/spec/vectors/controls-lighting-inputs.json >/dev/null  # each file, likewise
```

Results: recorded in the branch's final hand-off message; the docs/spec
gates (`citations.py` silent, forbidden-word grep empty, all four JSON
files parse and satisfy one-case-one-of-`expect`/`error`, unique ids)
were green at commit time.

## What R.3 needs from this package first

1. The two new live checks: LC-R.2c-1 flips one builder pair;
   LC-R.2c-2 flips one number-format helper and the colour separator.
   Everything else in the trailing-.0 family follows LC-R.2c-2's answer.
2. The `plan_turn_on` 0 %-brightness fix (N7) — R.3 takes `ctl-lt-014`
   as the regression target.
3. The owner's decision on the Meter type-word gate exemption (or a
   rename at the contract gate).
4. The merged-docs corrections list (`drill`, `autoOn/autoOff`,
   TimedSwitch states) — small docs PR, independent of code.
5. Vector runner: the four files plus README §Vectors fully specify the
   conformance harness; case ids are stable, ids are never reused.

## Re-run after REVIEW-R.2c (NOT MERGED findings fixed on top)

Branch fast-forwarded to `8264723` (the review file); fixes added as new
commits — nothing rewritten. Per finding:

1. **`current` documented (PROBLEM).** README §Vectors now defines the
   top-level `current` key verbatim per the review (prose only, never an
   expectation, runners ignore unknown keys and never compare it), and
   states that no `given` key is ever named `current`: to remove the
   collision the reviewer flagged, the three turn-on cases' last-known-
   colour input (`ctl-lt-013/014/016`) is renamed `given.current` →
   `given.last_color` (the reviewer left the rename to this lane; the
   lighting note records it). `controls-energy-audio-weather-system.json`
   and `controls-lighting-inputs.json` notes now mirror the shading note.
2. **IP removed (PROBLEM).** The `parse_sys_info` fixture (`ctl-sy-009`)
   now carries `IP="192.0.2.1"` (TEST-NET-1); the parser rule tested is
   value-agnostic. Full sweep `grep -rnE
   '[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}' docs/spec/controls
   docs/spec/vectors/controls*.json`: every remaining match is a version
   number (`13.3.1.10`, `12.2.9.14`, `17.2.8.28`, `12.4.2.24`,
   `11.3.1.26`, and the fixture's own `Version="17.0.7.14"`), no IP-shaped
   value remains apart from the reserved example address. Clean.
3. **`ctl-lt-014` note (NIT).** Now reads: the or-chain drops the explicit
   0 % in favour of the last-known brightness (30 % here; 100 % only when
   no level was ever reported).
4. **audio presence mask (NIT).** Sweep line now: masks 1 or 2 denied,
   only both-bit masks — 3, or 7 with the used-on-block bit — allowed.
5. **README §Improvements (NIT).** Added as a short conventions-pointer
   section (§5.1 rules 1-4, §5.3 per-family pins, §5.4 stable ids, §N6
   frozen names per family).

**Finding 7 (INFO), stated for the reconciler:** no controls spec carries
the "seconds since 2009 Miniserver-local" base that merged
`docs/spec/protocol.md:391` delegates to "the controls spec" — AlarmClock
is not modelled in the library and statistics are outside this lane's
family list, so that pointer must be re-aimed (extras spec or its own
`LC-`). `docs/spec/protocol.md` was not touched.

**Verification re-run.** `citations.py docs/spec` prints nothing;
forbidden-word grep over the deliverables empty (exit 1); all four vector
files parse (`python3 -m json.tool`), 124 cases, ids unique, exactly one
of `expect`/`error`, no `given` key named `current`, 10 extension
`current` cases unchanged in count; full battery green —
`ruff check`/`format --check`, `mypy` strict, `pytest -q`,
`check_coverage.py`, `prek run --all-files` (results below).
One incident during the re-run: the energy vector file was found truncated
to 0 bytes by an external actor between two verification runs; restored
from git, the two edits re-applied, re-verified. The committed content is
complete.
