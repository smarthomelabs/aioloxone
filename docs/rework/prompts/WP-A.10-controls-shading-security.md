# WP-A.10: Controls: shading, access, security, intercom

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.10-controls-shading-security` off `main` |
| Depends on | WP-A.8 (merged) |
| Runs in parallel with | WP-A.9, A.11, A.12, A.3–A.7; must not run with a WP that edits `controls/shading.py`, `controls/security.py` or `controls/intercom.py` |
| Size | M (≈ 2 days) |
| Owner | none. Later live checks on the house: Gate, Jalousie, Alarm (unsecured), NfcCodeTouch, Tracker. Intercom, SmokeAlarm, Window, WindowMonitor, PresenceDetector need a volunteer |

You work in a git worktree of `aioloxone`:

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.10 -b wp/A.10-controls-shading-security main
cd ~/github/wt/aioloxone-A.10
```

Read first: `AGENTS.md`, `src/aioloxone/protocol/AGENTS.md`,
`.agents/skills/loxone-protocol/SKILL.md`, `.agents/skills/aioloxone-lib/SKILL.md`,
`.agents/skills/live-check/SKILL.md`; research
`docs/rework/research/04-loxone-protocol-and-features.md`
§2.6 (secured details), §2.13 (intercom, NFC, time bases), §3.2, §3.5;
`01-current-state-audit.md` §3.2; `docs/rework/prompts/README.md` §4.

## Goal

Typed control classes for shading, openings, access, security and
intercom, carrying the fork's verified semantics (alarm direction, jalousie
inversion, NFC timestamps, credential states) and dropping its fiction:

1. `Jalousie`, `Gate`, `Window`, `WindowMonitor`, `CentralJalousie`,
   `CentralGate`, `CentralWindow` (model only) in `controls/shading.py`.
2. `Alarm`, `SmokeAlarm`, `PresenceDetector`, `NfcCodeTouch`, `Tracker`,
   `CentralAlarm` (model only) in `controls/security.py`.
3. `Intercom`, `IntercomV2` in `controls/intercom.py`, including the shape of
   the `securedDetails` reply (`videoInfo`, `audioInfo`) and a builder for the
   encrypted `jdev/sps/io/{uuid}/securedDetails` request (sent by A.6's
   encrypted path; this WP only builds and parses).
4. Credential-bearing states (`lastcode`, `lasttag`, secured-details
   passwords) are marked in the model so redaction (A.8
   `redacted_state_uuids`), the CLI and the integration can drop them.

## Inputs

### Specification sources (clean room — WP-R §3)

R.1 rewrites this section: an **implementation run reads specifications, not
the reference project**. Read, in order:

- `docs/spec/<this package>.md` and `docs/spec/vectors/*.json` — behaviour,
  states, wire effects and language-neutral test vectors, written by the R.2
  spec team. If the spec for this package does not exist yet, report
  `BLOCKED: docs/spec/<this package>.md missing (R.2)` and stop: the fallback
  this prompt used to offer — reading the reference implementation — is exactly
  what WP-R removes.
- `docs/contract.md`, `schema/`, `src/aioloxone/contract.py` — the A.2 session
  contract.
- `docs/protocol/` and `docs/controls/` — in-repo protocol and control notes.
- `docs/rework/research/` — the in-repo research copies (R.2 strips their
  reference file:line citations so they can be allow-listed whole).
- Loxone documents in `~/Library/Caches/pyloxone/` (cite file and page, as the
  corpus does), `LIVE-CHECKS.md` results (a result is a fact), and
  `loxone/lxcommunicator` as a behaviour reference — read, cite `[X]`, never
  transcribe.

The map below names files in the reference project. It is for the **R.2 spec
team**, who may read everything and turn it into prose in `docs/spec/`. An
implementation run must not open, grep, `git show` or `git log -p` it, nor
anything else under the reference checkout, `legacy/` or an installed
`pyloxone*` package: the guard deny rules and `scripts/provenance/run_gate.sh`
make that a failed run, not a judgement call.

make that a failed run, not a judgement call.

Where a section below cites a reference file, line or test, that citation
is provenance for R.2 to restate as behaviour in `docs/spec/`: implement
the rule, never the citation.
#### Reference implementation map (spec team only)

- `custom_components/loxone/cover.py`: `_state_uuid` (`:54`),
  `_lamelle_command` (`:65`), `gate_stop_command` (`:75`),
  `gate_set_position_command` (`:88`), `gate_device_class` (`:111`),
  `jalousie_device_class` (`:122`), `LoxoneGate` (`:211`), `LoxoneWindow`
  (`:336`, unconditional `stop`), `LoxoneJalousie` (`:456`, position
  inversion: Loxone 1.0 = closed).
- `custom_components/loxone/helpers.py:251-266` `jalousie_auto_state_uuid`,
  `jalousie_auto_text_uuid`; `select.py:28-54` `jalousie_auto_command`,
  `jalousie_auto_option_from_state`.
- `custom_components/loxone/window_monitor.py:56-160` bit constants,
  `parse_window_states` (`:90`), `window_position` (`:124`),
  `window_unlocked` (`:138`), `has_lock_info` (`:157`); `:196-262`
  `WindowContact`, `WindowMonitorControl`, `window_monitor_controls`,
  `window_contacts` (contacts as sub-units with their own uuid).
- `custom_components/loxone/alarm_control_panel.py:27-107`
  `alarm_arm_value`, `alarm_night_arm_value`, `alarm_vacation_arm_value`,
  `_as_int_seconds`, `alarm_arm_delay_attributes`, `alarm_code_format`
  (the last becomes a neutral `requires_code(is_secured)`; the HA
  `CodeFormat` stays in B.20).
- `custom_components/loxone/sensor.py:649-800` `nfc_code_date` (`:652`,
  milliseconds), `nfc_auth_event_payload` (`:688`), `LoxoneNfcCodeTouchSensor`
  (`:713`) access-event baseline after reconnect; `:1537-1612`
  `tracker_entries`; `:194-212` PresenceDetector illuminance/noise
  (**fiction, remove**).
- `custom_components/loxone/pyloxone_api/redaction.py:40-92` (credential
  state names of NfcCodeTouch).
- `custom_components/loxone/intercom.py:41-125` `INTERCOM_TYPES`,
  `intercom_device_info`, `intercom_state_uuid`, `intercom_output_kwargs`
  (outputs = sub-controls of type Pushbutton), `intercom_output_uuids`.
- `custom_components/loxone/event.py:45` `_ringing`; `switch.py:275`
  `LoxoneIntercomMuteSwitch`.
- Fork tests to mine: `tests/test_cover.py`, `tests/test_cover_flags.py`,
  `tests/test_cov_climate_cover.py` (cover parts),
  `tests/test_jalousie_auto_states.py`, `tests/test_window_monitor.py`,
  `tests/test_fan_alarm_media.py` (alarm parts),
  `tests/test_wp75_alarm_code_format.py`, `tests/test_presence_sensors.py`,
  `tests/test_wp610_nfc_lightscene.py` (NFC parts),
  `tests/test_111_nfc_credential_leak.py`, `tests/test_intercom.py`.

### Research and specification

- Structure File v17 (`~/Library/Caches/pyloxone/StructureFile-v17.txt`):
  Alarm (~1044), Central Objects (~1736), Gate (~2830), Intercom (~3439),
  IntercomV2 (~3531), Jalousie (~3684), NFC Code Touch (~3833),
  PresenceDetector (~4887), SmokeAlarm (~5216), Tracker (~5811), Window
  (~6149), WindowMonitor (~6201).
- Fork `docs/review/LIVE-MINISERVER-CHECKS.md`: RESOLVED 2026-09-13 (alarm
  direction), #17 (Tracker, intercom), #21 (NFC), #23 (presence), #24
  (WindowMonitor), #33 (secured alarm), #34 (Gate stop).
- R4 §2.13 time-base table (NFC `historyDate`/`codeDate` in Unix ms,
  `armedAt`/`nextLevelAt` Unix s).

### Code from earlier WPs

`aioloxone.structure` (A.8: `Control`, sub-controls, `LockState`,
restrictions, `redacted_state_uuids`), `aioloxone.controls` registry and
area stubs, `aioloxone.protocol.timebase` (A.4), `aioloxone.protocol.commands`
(A.4: `io`, secured command builder).

## Deliverables

- `src/aioloxone/controls/shading.py`: classes above; helpers
  `jalousie_open_percent(position)` (inversion), `lamelle_command`,
  `gate_stop_command`, `gate_position_command`, `cover_kind(animation)`
  (neutral enum: blind, shutter, curtain, awning, garage, gate),
  `jalousie_auto_command`, `jalousie_auto_mode(raw)`,
  `parse_window_states`, `window_position`, `window_unlocked`,
  `has_lock_info`; `WindowMonitor.contacts` as typed `WindowContact`
  records.
- `src/aioloxone/controls/security.py`: classes above; helpers
  `alarm_arm_command(mode: ArmMode)` with `ArmMode.HOME` → `delayedon/0`,
  `AWAY` → `delayedon/1`, `alarm_mode_from_states(armed, disabled_move)`,
  `alarm_delay(armed_at, next_level_at)`, `requires_code(is_secured)`,
  `smoke_causes(bits) -> frozenset[SmokeCause]`, `nfc_timestamp(ms)`,
  `NfcAccessEvent` (user, output, type, ts; **no** code or tag),
  `nfc_access_events(history_json)`, `tracker_entries(raw)`,
  `CREDENTIAL_STATES` per type.
- `src/aioloxone/controls/intercom.py`: classes above; `bell_active(raw)`,
  `parse_last_bell_events(raw)` (`YYYYMMDDHHMMSS|…`), `SecuredDetails`
  dataclass with `__repr__` that hides `user`/`pass`, `parse_secured_details`,
  `secured_details_request(uuid)`, `answers(raw)` for IntercomV2,
  `IntercomOutput` records for the Pushbutton sub-controls.
- Tests `tests/controls/test_shading.py`, `test_security.py`,
  `test_intercom.py`, plus a structure test over the A.8 fixture and an
  overlay `tests/fixtures/controls/A.10.json` (one IntercomV2 with outputs,
  one secured Alarm, one SmokeAlarm, one WindowMonitor; synthetic).

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Alarm `delayedon/0` = home (motion off), `/1` = away; read `armed && disabledMove` → home | **O** (verified 2026-09-13; the old test suite encoded the wrong guess) | fork LIVE RESOLVED | `alarm_arm_command`, `alarm_mode_from_states` | – |
| Jalousie position 1.0 = closed, 0 = up | O | fork `cover.py` | `jalousie_open_percent` | – |
| Gate position 1 = open; `active` −1/0/1 | D | SF Gate | `Gate` decoders | – |
| Gate `stop` stops a moving gate | I | fork #34 | `gate_stop_command` | F#34 → `LC-A.10-1` |
| Gate `PartiallyOpen` (14.2), `getState` (16.2) | D | SF Gate | builders | – |
| Window `stop` unconditional | I (fork decision) | fork `cover.py` | `Window.stop()` | `LC-A.10-2` |
| WindowMonitor bitmask 1 closed, 2 tilted, 4 open, 8 locked, 16 unlocked | D/I (decoding #24 open) | SF, fork `window_monitor.py:58-62` | `parse_window_states` | F#24 → `LC-A.10-3` |
| NFC `historyDate`/`codeDate` are Unix milliseconds | D | SF NFC, R4 §2.13 | `nfc_timestamp` | F#21 → `LC-A.10-4` |
| NFC `lastcode`/`lasttag` are credentials, never exposed | O + security rule | fork 1.1.1 fix | `CREDENTIAL_STATES` | – |
| PresenceDetector has no illuminance/noise states | D (absent in v17) | R4 M1, fork #23 | (removed) | – |
| PresenceDetector `time/`, `presence/`, `deactivate/` | D (v17) | SF PresenceDetector | builders | – |
| SmokeAlarm `alarmCause` bits smoke/water/temp/arc | D | SF SmokeAlarm | `smoke_causes` | – |
| Tracker `entries` `|`-separated, `\x14` newlines | I | fork #17 | `tracker_entries` | F#17 → `LC-A.10-5` |
| Intercom v1 `securedDetails` needs the encrypted request; holds stream URL and credentials | D | R4 §2.6 | `secured_details_request`, `SecuredDetails` | `LC-A.10-6` (volunteer) |
| Intercom bell active from `bell` state | I | fork `event.py:45` | `bell_active` | `LC-A.10-6` |

Fiction removed: PresenceDetector illuminance/noise sub-states (fork
`sensor.py:194-212`). Write which fork test cases you dropped and why.

## Tests

- Parametrised literals for every helper: arm/disarm commands and the read
  path (all four `armed`/`disabledMove` combinations), jalousie inversion,
  lamelle jitter bounds from the fork, window bit decoding (single bits,
  combinations, offline, malformed CSV), NFC ms → aware UTC datetime (0,
  negative, string, None), tracker entries with `\x14`, smoke causes.
- Secured details: `repr()` and `str()` never contain the password or user;
  a test greps the formatted output.
- `CREDENTIAL_STATES` for NfcCodeTouch are included in A.8's
  `redacted_state_uuids` for a structure containing one.
- Structure test: every type maps to its class; IntercomV2 outputs and
  WindowMonitor contacts appear as typed records.
- **Non-vacuity proof:** swap `/0` and `/1` in `alarm_arm_command`, drop the
  jalousie inversion, treat NFC dates as seconds, re-add an `illuminance`
  state to PresenceDetector, remove `lastcode` from `CREDENTIAL_STATES`; see
  the new tests fail; record in commit bodies; restore.

## Documentation

- `CHANGELOG.md` `## Unreleased` (prose; cite the 2026-09-13 alarm
  resolution and the removed presence fiction).
- `LIVE-CHECKS.md`: `LC-A.10-1` … `LC-A.10-6`, each linking its fork
  number.
- `docs/controls/shading.md`, `security.md`, `intercom.md`.

## Out of scope

HA entities (B.8, B.13, B.15–B.17, B.20, B.22), camera streaming (B.22),
NFC code management commands (`code/*`, `nfc/startlearn`), admin
`lockcontrol`, Audioserver, alarm acknowledge UX design (B.15/B.16 use the
builders), sending anything to hardware.

## Rules
- **Clean room (WP-R §3).** Implement from `docs/spec/`, `docs/contract.md` and
  `schema/`, `docs/protocol/` and `docs/controls/`, the in-repo
  `docs/rework/research/` copies, the Loxone PDFs with page numbers and
  `LIVE-CHECKS.md`. Do not open, grep, `git show` or `git log -p` the reference
  checkout (`~/github/PyLoxone`, `~/github/wt/*PyLoxone*`), `legacy/`, or an
  installed `pyloxone*` package: the reference map above is R.2 input. A missing
  spec is a `BLOCKED` report, not a licence to read code.
- **Improve, don't re-port (WP-R §5).** Read §5 before you design: §5.1 lists
  inherited defects you must not reproduce, §5.2 keeps API changes additive and
  gated, §5.3 single source of truth, §5.4 tests that prove more, §5.5 design
  and performance, §5.6 what "better" does not mean. Name in your report which
  §5 item each deliberate improvement answers.

- Do not push, tag, publish, open PRs or post on GitHub. Never contact the
  live Miniserver or Home Assistant; never call `mcp__loxone__*`.
- Secrets never in `repr`, logs or fixtures. Synthetic fixtures only; never
  copy from the owner's structure file or captures.
- No HA imports, no I/O in `controls/`; ruff py313; `mypy --strict`.
- Conventional commits (`feat(controls): …`), bodies citing fork paths and
  finding ids; no AI attribution trailers
  (`AGENTS.md` rule 11).
  No `Signed-off-by`.

## Verification

```
uv sync --locked --all-extras
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
uv run prek run --all-files
```

## Report

README §4.8, plus: the fork tests you dropped as fiction; each [D] fact
confirmed with its Structure File line; the live checks that block B.8 and
B.20 (none should block; say if one does).
