# WP-A.10 report — Controls: shading, access, security, intercom

Branch `wp/A.10-controls-shading-security` (in-repo worktree `.wt/A.10`), cut
from `main` at `5ac6160` (after the A.8 merge `695cb56`). Not merged; nothing
pushed. Live Miniserver never contacted; no MCP tools used; synthetic
fixtures only.

## 1. What changed and why

### Commits (`git log --oneline main..`)

```
d8f5e69 docs(controls): shading, security and intercom notes; LC-A.10 live checks
82e3245 test(controls): intercom bells, secured details and the type registry
586b250 test(controls): shading commands, blinds-state inverse and central members
e288669 test(controls): security arm states, NFC time units, redaction proofs
7ecb41a feat(controls): typed shading, security and intercom controls
```

This report ships as the sixth commit on the branch (its hash is the branch
tip, `git log -1 --format=%H`).

### Files (one line each)

- `src/aioloxone/controls/shading.py` — Jalousie/Window/Gate/WindowMonitor +
  the four Central* model-only classes, open-percent inversion both ways,
  `cover_kind` (Jalousie and Gate animation tables), command builders.
- `src/aioloxone/controls/security.py` — Alarm (`delayedon/0|1` [O
  2026-09-13], `off`/`quit`/`dismv/{0|1}`), SmokeAlarm causes,
  PresenceDetector (fiction removed), NfcCodeTouch + history events,
  Tracker, `unix_timestamp`/`nfc_timestamp`, `CREDENTIAL_STATES` (+`lastid`),
  `CentralAlarm`.
- `src/aioloxone/controls/intercom.py` — Intercom/IntercomV2, bell
  decoding, `lastBellEvents` splitter, `IntercomOutput` (pulse),
  `SecuredDetails` (credentials hidden in `repr`), placeholder resolver.
- `src/aioloxone/controls/_shared.py` — `raw_number`/`raw_bool`/`bits_of`
  leaf (see §5 deviation 1).
- `src/aioloxone/structure/parse.py` — registry import moved into
  `_control_type` (lazy): `import aioloxone.controls` raised ImportError
  through the module-level import; A.8's stubs were `TYPE_CHECKING`-only so
  A.8 never hit it. See §5 deviation 2 (collides with A.9's identical fix).
- `tests/structure/test_registry.py` — adapted to the lazy lookup only.
- `tests/fixtures/controls/A.10.json` — overlay: IntercomV2 (details-form
  `answers`, `deviceUuid`, `serialNo` placeholder, two Pushbutton subs),
  secured Alarm, SmokeAlarm with `availableAlarms`, WindowMonitor incl. a
  uuid-less contact.
- `tests/controls/fixtures.py` — loader (`a10_structure`, `fork_structure`,
  `control_of`); deliberately not a `conftest.py` (mypy module-name clash
  with `tests/structure/conftest.py`).
- `tests/controls/test_shading.py` (94 tests), `test_security.py` (65),
  `test_intercom.py` (48), `test_structure_mapping.py` (17) — 224 in
  `tests/controls`, 515 in the full suite.
- `docs/controls/{shading,security,intercom}.md`, `LIVE-CHECKS.md`
  (LC-A.10-1..6), `CHANGELOG.md` (`## Unreleased`).

## 2. Verification (all from the worktree root)

| Command | Result |
|---|---|
| `uv run ruff check .` / `uv run ruff format --check .` | passed / 52 files formatted |
| `uv run mypy` (strict) | no issues in 52 files |
| `uv run pytest` | **515 passed**, coverage gate green |
| `uv run python scripts/check_coverage.py` | OK, all 29 modules > 95 % (shading 100, security 99.4, intercom 100, _shared 100) |
| `uv run prek run --all-files` | all 16 hooks passed (clean second attempt was not needed this time) |

## 3. Non-vacuity evidence (each defect reintroduced once, recorded, restored)

| Reintroduced defect | Failing tests |
|---|---|
| Jalousie inversion removed (`manualPosition/{open}`) | `test_jalousie_position_command_counts_down` (all params) |
| slat inversion removed in `lamelle_command` | `test_jalousie_position_command_counts_down`, lamelle tests |
| `open/on`↔`open/off` swapped (jog) | `test_window_decoders_and_commands` |
| Alarm `delayedon/0`↔`/1` swapped | `test_alarm_arm_command_direction` (all params), `test_alarm_no_argument_commands` |
| NFC ms read as seconds | `test_nfc_timestamp_is_unix_milliseconds`, `test_nfc_timestamp_year_is_2023_not_a_millennium_off` |
| `illuminance` property re-added to PresenceDetector | `test_presence_detector_has_no_illuminance_or_noise`, `test_presence_detector_fixture_keeps_fiction_states_untyped` |
| `lastcode` dropped from `CREDENTIAL_STATES` | `test_credential_states_match_the_structure_rule`, `test_fork_nfc_credential_state_uuids_are_placeholders` |
| intercom outputs matched on `loxone_type` instead of the wire `type` | all four `test_*outputs*` tests (the bug: unregistered Pushbutton reports `loxone_type ""`) |

`Non-vacuous: reverting any row above fails the named tests.`

## 4. Evidence

### Structure File v17 lines cited per [D] fact (local text export)

| Fact | SF v17 lines |
|---|---|
| Jalousie states/commands incl. `manualPosition`/`manualLamelle` and the closed-percent base | 3684-3832 |
| Jalousie animation → kind table | 3695-3701 |
| Gate states/commands, `moveToPosition`, `PartiallyOpen`, animation table | 2830-2873 |
| Window states/commands (`fullopen`, jog, `moveToPosition`, targetPosition) | 6149-6200 |
| WindowMonitor `windowStates` mirrors `windows` details, one value per window | 6201-6246 |
| Alarm commands `delayedon[/0|1]`, `off`, `quit`, `dismv/{0|1}`; states `armed`, `armedAt`, `nextLevelAt`, `disabledMove`, `level` | 1044-1128 |
| Alarm `delayedon/0` = home, `/1` = away; `armed && !disabledMove` reading | **O verified 2026-09-13** (fork LIVE RESOLVED; the old 707-test suite had encoded the inverse) |
| SmokeAlarm `alarmCause` bits 1/2/4/8 (arc fault needs 9.3), `mute`/`confirm`/`servicemode`/`drill` | 5216-5290 |
| PresenceDetector states and `time/`, `presence/`, `deactivate/` commands | 4887-4924 |
| NfcCodeTouch ms states; `output/{1-6}` (+`Code 423`), `history`, `codes`, `nfc/startlearn`, `nfc/stoplearn`; history JSON with `ts` in seconds | 3833-3985 |
| Tracker entries pipe + `\x14` | 5811-5820 |
| Intercom `bell`, `lastBellEvents` (`YYYYMMDDHHMMSS|…`), `lastBellTimestamp`, `answer`, Pushbutton subs, `pulse` since 8.0, secured-details shape + `cloudDNS`/`remoteConnect` placeholders | 3439-3530 |
| IntercomV2 states (`bell`, `address`, `answers`, `muted`, `deviceState`), `answer`, `playTts`, `mute/{0|1}`, video settings, Pushbutton subs | 3531-3631 |
| Central* `details.controls` member list | 1736-1784 |

### Tags kept honest

`[I]` items are all behind a named helper + `LC-A.10-<n>`: lamelle jitter
bound, gate stop word, gate position base, window stop behaviour,
WindowMonitor code table, NFC raw wire formats (rides on F#21), Tracker
separator, secured-details envelope guess, v2 stream path, bell-edge
threshold, `lastBellEvents` timezone. `[X]` attributions name fork
`d266d8e` files/lines or homebridge-loxone-proxy. No `[O]` claim in this WP
beyond A.8's already-recorded observations and the 2026-09-13 alarm
resolution.

### Fixture hygiene

`tests/fixtures/controls/A.10.json` is synthetic (uuids
`63746c3a-0a10-9c7d-ffff-…`), `serialNo` is zeroes, no real names/hosts.
The fork fixture's NFC credential state uuids are placeholders and a test
asserts none of them is digit-shaped (`…_placeholders`).

## 5. Deviations, assumed decisions, placeholders

1. **`_shared.py` leaf module.** README §2 names three area modules for
   A.10; `raw_number`/`raw_bool` are needed by all three and a cross-area
   import (shading ← security) would create an order dependency inside the
   package. A private leaf avoids that. Trivially foldable into any area
   module at review if the owner prefers.
2. **`structure/parse.py` lazy registry import** (+ `test_registry.py`
   adaptation). Without it, *any* `import aioloxone.controls` raised
   ImportError (A.10 area modules import `structure.model` at runtime while
   `parse.py` imported `CONTROL_TYPES` at module level). A.9 carries the
   same fix independently → expect a trivial merge conflict; keep either
   side.
3. **Commands are plain action strings.** `protocol.commands` (A.4) is not
   merged; B.5 wraps these in `Command(uuid, action)` with read-back
   targets. No `Command` import was invented here.
4. **Central* classes are model-only** (`members` from `details.controls`,
   no own commands), `CentralAlarm` delegates member parsing to
   `shading.central_members` via lazy import.
5. **`requires_code(*, is_secured=…)` only.** The fork's code-format
   optionality tests (`test_wp75_alarm_code_format.py`, HA code-slot
   options) moved to B.20; the library keeps the structure fact, not the
   HA form logic.
6. **`SecuredDetails.credential(channel)`** is the single accessor for the
   four credential strings; `repr`/`str` are grepped by a test. A.6/B.22
   own sending the encrypted request (contract decision honoured — no
   second `secured_details` API).

## 6. Dropped fork tests (deliberate)

- `tests/test_presence_sensors.py` — illuminance/noise sub-sensor kwargs,
  units and setup cases: those states do not exist on PresenceDetector
  (fiction F#23, list in `WP-A.8.md`). Replaced by `dir()`-grep tests that
  keep the fiction out.
- `tests/test_wp75_alarm_code_format.py` — the HA-option cases (code slot
  lengths, PIN pad options) → B.20; the library-side half survives as
  `requires_code`.
- NFC/auth fork cases were re-expressed against the new helpers rather than
  ported verbatim (the fork asserted Loxone-epoch dates; SF says Unix ms —
  see the ms/second proof in §3).

## 7. Notes for dependent packages

- **B.8 (covers):** nothing blocks it in code. **LC-A.10-1 is the check B.8
  must run on hardware** before shipping gate stop/position (and the
  0.005 lamelle jitter); LC-A.10-2 (window stop) can gate only the stop
  button. `CoverKind` + `cover_kind()` decide device class; unknown
  animations return `None` — show an unknown-cover entity, do not guess.
- **B.20 (alarm):** `alarm_mode_from_states` + `alarm_arm_command` are
  [O]-grounded; night/vacation mapping and code prompts are B.20's.
  Nothing blocks B.20.
- **B.11/B.16 (sensors/events):** NFC time bases are one-helper calls
  (`nfc_timestamp`, `unix_timestamp(unit=…)`); `NfcAccessEvent` is
  log-safe; the auth trigger state uuid is `auth_trigger_state_uuid` —
  edge detection after reconnect is the integration's (F#21/LC-A.10-4).
- **B.22 (camera/doorbell):** outputs work today (wire-type matching);
  after A.9 merges, `Pushbutton` sub-controls also become typed
  `Control`s — `IntercomOutput` stays the record B.22 consumes. The
  secured-details chain (device uuid → `jdev/sps/ios/{uuid}/alarm` →
  session uuid → request) is B.22's to walk; A.6 sends, this WP builds.
- **A.9:** intercom outputs deliberately match `sub.type == "Pushbutton"`;
  when A.9 registers the class, `test_pushbutton_outputs_parse_as_generic_until_a9`
  is the test to update (it asserts the generic-class absence).
- No live check blocks B.8 or B.20 from merging; LC-A.10-1..6 gate the
  *hardware-shipping* of the affected buttons, not the entity code.

## 8. Re-run after REVIEW-A.10

The review (`docs/rework/reports/REVIEW-A.10.md`, branch at `7bf6efc`) said
NOT MERGED. The fixes ride on top of the existing commits as three new
commits; no history was rewritten, nothing was merged or pushed.

```
(this commit) docs(rework): WP-A.10 re-run report after REVIEW-A.10
5c84f72 controls(security): narrow the credential-states redaction claim
5de65e6 controls(intercom): tag the last-bell-event order as inferred
12c3045 docs(controls): correct gate, Window stop and helper-name claims
```

### Findings and where each was fixed

| Finding | Fix |
|---|---|
| 1 `[PROBLEM]` "the fork's live-verified gate stop" | `CHANGELOG.md` bullet now reads "a gate stop built on the documented `stop` word — whether firmware honours it is gated by LC-A.10-1"; only the 2026-09-13 alarm direction is still claimed as live-verified ([O]) |
| 2 `[PROBLEM]` gate position command named wrong with a non-existent [D] citation | `LIVE-CHECKS.md` LC-A.10-1 (doubt 2, owner test, Pass) and `docs/controls/shading.md` commands table: the tested string is now the one `gate_position_command` actually sends, `manualPosition/{0-100}`, tagged [D absence] (SF v17 2855-2873 lists **no** Gate position command; `moveToPosition` is the *Window* command, SF 6192) + fork `cover.py:88-101` [X] → LC-A.10-1. The owner test moved from `/50` to `/30` because a half-open value cannot tell the gate base from the inverted Jalousie base |
| 3 wrong LC pointer for the gate base | `docs/controls/shading.md` states table: gate row points at LC-A.10-1, not LC-A.10-2 |
| 4 phantom helpers in LC-A.10-3 | `LIVE-CHECKS.md`: Helpers names `window_position`, `window_unlocked`, `has_lock_info`; Fail names the `BIT_*` table — the Fail action is now carried out as written |
| 5 phantom `nfc_events` in LC-A.10-4 | `LIVE-CHECKS.md`: `nfc_access_events` / `NfcCodeTouch.access_events` |
| 6 Window `stop` claimed "[D absence]" | `LIVE-CHECKS.md` LC-A.10-2 and `docs/controls/shading.md`: [D SF 6198-6199] documents `stop` (since Miniserver 11.3); only the mid-travel behaviour on chain drives stays [I]. Related nit: "oldest first" is now [I] in the `parse_last_bell_events` docstring and `docs/controls/intercom.md` (the format itself is [D SF 3510-3513]); LC-A.10-6 records the order doubt with a test/Pass/Fail step — the parser preserves input order, so a newest-first finding changes the docstring only |
| 7 `lastid` docstring overpromise | `security.py` `CREDENTIAL_STATES` comment narrowed: the index rule is a pinned *subset*, `lastid` is enforced for consumers of this mapping only, follow-up = fold `lastid` into A.8's `structure/index.py` (file untouched this round) |

All [D] re-verifications were re-checked against the local SF v17 text
export: Gate section 2855-2873 (open/close/stop/forceOpen/forceClose/
PartiallyOpen — no position command), Window `moveToPosition` 6192,
Window `stop` 6198-6199, `lastBellEvents` block 3510-3515.

### Notes from finding 8 (report-only, no diff)

- `dataclasses.asdict(SecuredDetails(...))` — and the `_plain` engine of
  `to_jsonable`, which skips only `raw`/`index` — would serialise
  `_video_user`/`_video_pass`/`_audio_user`/`_audio_pass` (the A.8 review
  finding 3 leak class). `SecuredDetails` never enters the frozen
  structure model and A.10's classes add no model-embedded dataclass
  fields, so nothing leaks today. **For A.6/B.22: never feed a
  `SecuredDetails` to a generic serialiser** — use
  `SecuredDetails.credential(channel)` — or harden it there.
- Pre-existing: a pre-8.1 structure whose `details.videoInfo` still
  carries `user`/`pass` would serialise them via `to_jsonable`. SF
  documents these empty since 8.1 [D]; no action in A.10.

### Non-vacuity this round

The three commits change docs, comments and one docstring — no behaviour
change, so the sweep was re-run only where a shipped doc now names a
guarded string: swapping `manualPosition` back to `moveToPosition` in
`gate_position_command` fails
`test_gate_position_command_no_inversion_unverified_lc_a10_1` (all six
params); restored. Per finding 9, the new commit bodies carry the
failing-test names; the old commits keep the §3 table above for the PR
text.

### Re-verification (worktree root, with these commits)

| Command | Result |
|---|---|
| `uv run ruff check .` / `uv run ruff format --check .` | passed / 52 files formatted |
| `uv run mypy` (strict) | no issues in 52 files |
| `uv run pytest` | **515 passed**, coverage gate green |
| `uv run python scripts/check_coverage.py` | OK, all 29 modules > 95 % |
| `uv run prek run --all-files` | all 16 hooks passed, no pyc churn |

### Superseded line from §4

The "Gate states/commands, `moveToPosition`, …" evidence row listed
`moveToPosition` among Gate commands — superseded by finding 2: SF v17
lists no Gate position command and the library sends `manualPosition`
[I → LC-A.10-1].

### For the reviewer

LC-A.10-6's Pass line now also settles the `lastBellEvents` order in the
same volunteer run, so the new [I] does not open a second hardware pass.
Merge-conflict rules from the review stand (A.9 lazy-registry: main
already carries the fix).
