# Security controls: Alarm, SmokeAlarm, PresenceDetector, NFC, Tracker

Source of truth: Loxone *Structure File* v17 (line numbers below) [D], the
PyLoxone fork at `d266d8e` [X] including its live-check log (items marked
*resolved* are [O] with the resolution date), and read-only observations on
the maintainer's Miniserver fw 17.2.8.28 [O]. Open points ride on
`LIVE-CHECKS.md` entries LC-A.10-4/LC-A.10-5 and F#21. Module:
`aioloxone.controls.security`.

Commands are plain action strings; B.5 wraps them in typed commands.
Confirm writes by reading state back (AGENTS.md rule 7).

## Alarm (SF 1044-1128)

| Helper | Wire | Evidence |
|---|---|---|
| `alarm_arm_command(HOME)` / `Alarm.arm("home")` | `delayedon/0` | [O verified 2026-09-13 on the maintainer's Alarm — the old suite had 0/1 swapped] |
| `alarm_arm_command(AWAY)` | `delayedon/1` | [O 2026-09-13] |
| `alarm_disarm_command` / `Alarm.disarm` | `off` | [D SF 1095] |
| `alarm_ack_command` / `Alarm.acknowledge` | `quit` | [D SF 1096] |
| `Alarm.motion_command(enabled=…)` | `dismv/0` / `dismv/1` | [D SF 1097-1098] |
| `alarm_command(action, mode)` | the single dispatcher over the five actions | [D] |

Mode is **read**, never assumed: `alarm_mode_from_states(armed,
disabled_move)` → `disarmed` / `armed_home` / `armed_away` from the two
streamed states [O 2026-09-13]. `alarm_delay(armed_at, next_level_at)`
turns `armedAt`/`nextLevelAt` into the remaining delay.
`requires_code(is_secured=…)` (also `Alarm.requires_code`) answers whether
the Config marks the block secured [D `isSecured`]; night/vacation mapping
is the integration's call (B.20), not the library's.

## SmokeAlarm (SF 5216-5290)

`smoke_causes(alarmCause)` decodes the cause bitmask (smoke 1, water 2,
temperature 4, arc fault 8 — the last needs Miniserver 9.3 [D]); unreadable
values claim no cause. Commands: `mute`, `confirm`, `servicemode/{s}`,
`drill` [D SF 5268-5290]. `has_acoustic_alarm` reads
`details.hasAcousticAlarm` [D].

## PresenceDetector (SF 4887-4924)

Typed: `active` and `overrunTime` only, plus `overrunTimeCommand`/
`presenceCommand`/`deactivateCommand` (`time/{s}`, `presence/{s}`,
`deactivate/{s}` [D SF 4914-4921]). **Dropped fiction:** the fork published
`illuminance` and `noise` sensors on this block — no such states exist
(fiction F#23, `docs/rework/reports/WP-A.8.md`); the raw fixture data stays
reachable through `Control.raw`, untyped. Tests grep `dir()` to keep the
fiction from creeping back.

## NfcCodeTouch (SF 3833-3985) and time bases

Loxone mixes bases inside one control: `codeDate`/`historyDate` are **Unix
milliseconds** [D SF 3855-3861]; the access-history `ts` fields are **Unix
seconds** [D SF 3897-3945]. Both decode through one helper:
`unix_timestamp(value, unit=…)`; `nfc_timestamp` is the ms entry point and
still accepts the fork's ISO-string fallback (raw-format question: F#21 /
LC-A.10-4).

`nfc_access_events` parses the `history` reply JSON: user-less entries are
denials, `allowed` follows the `type` code (`NfcHistoryType`, unknown codes
count as denied) — but `NfcAccessEvent` carries **no credential text**:
the `description` may echo a typed code (PS-27), so the record drops it and
its `repr` is safe to log. Commands: `output/{1-6}` (a `Code 423` reply
means "not permitted now" [D SF 3889-3891]), `history`, `codes`,
`nfc/startlearn`, `nfc/stoplearn` [D SF 3885-3895, ~3984-3985].

`CREDENTIAL_STATES` extends A.8's redaction rule set with `lastid` (the
raw tag id [X fork]); the rule set and the index stay one list — a test
pins the equality. `lastcode`/`lasttag`/`events` values never leave the
library unredacted (F#21's settled half).

## Tracker (SF 5811-5820)

`tracker_entries` splits the `entries` state: pipe-separated with `\x14`
for newlines inside one entry [D SF 5818-5820]; the fork also observed a
JSON-array delivery [X F#17], so both parse. Separator question: LC-A.10-5.

## CentralAlarm

Model-only like the shading centrals: `members` from `details.controls`
[D SF 1736-1784]; commands go to the members (B.20).
