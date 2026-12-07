# Access & security controls — behaviour spec

Families: `Alarm`, `SmokeAlarm`, `PresenceDetector`, `NfcCodeTouch`,
`Tracker`, and the model-only `CentralAlarm`. Shared rules:
[README](README.md). Anchors: v17 §Alarm 1044-1128, §SmokeAlarm
5216-5291, §PresenceDetector 4887-4925, §NFC Code Touch 3833-4036,
§Tracker 5811-5822, §Central Objects 1736-1784.

Every write here moves something security-relevant; `Code 200` proves
nothing [O], so every command spec names the state to read back.

## Alarm

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| armed | `armed` | digital value | [D §Alarm 1053-1054] |
| movement disabled | `disabledMove` | digital value | [D §Alarm 1095-1096] |
| arm instant | `armedAt` | **Unix seconds**; 0 = initial value / never armed | [D §Alarm 1088-1090] |
| next level at | `nextLevelAt` | Unix seconds when the next alarm level fires; 0 initial | [D §Alarm 1072-1074] |
| level | `level` / `nextLevel` | 1 Silent, 2 Acoustic, 3 Optical, 4 Internal, 5 External, 6 Remote | [D §Alarm 1055-1062, 1078-1085] |
| started | `startTime` | timestamp when the alarm started | [D §Alarm 1097-1098] |

Arm direction — the argument of `on/{n}` and `delayedon/{n}` is the
**movement** flag, `0` = (delayed) arm *without* movement, `1` = *with*
movement [D §Alarm 1102-1113], which settles the mode mapping on the
maintainer's alarm [O — the owner's 2026-09-13 read-back run (`armed` +
`disabledMove` after each write), recorded under **LC-F.10-1**; a larger
suite had previously encoded the opposite guess]:

| Desired mode | Command | Source |
|---|---|---|
| armed home | `delayedon/0` | [O 2026-09-13 run + D argument table] |
| armed away | `delayedon/1` | [O 2026-09-13 run + D] |
| disarm | `off` | [D §Alarm 1120-1121] |
| acknowledge | `quit` | [D §Alarm 1122-1123] |

Mode is **read, never assumed**: `disarmed` when `armed` is off;
`armed_home` when armed and movement is disabled; `armed_away` when armed
and movement is enabled [O 2026-09-13 run]. `delayedon` runs the exit-delay
countdown before `armed` flips; `on` arms immediately; `off` disarms from
either [O 2026-09-13 run; D §Alarm 1100-1113].

Movement enable — the document reads `dismv/{n}`: **`0` = disable
movement, `1` = enable movement** [D §Alarm 1124-1128]. One named helper
maps "motion detection enabled" to the argument; its polarity is the open
question **LC-R.2c-1** — the document pairs `1` with "enable movement"
while a library mapping built from the (settled) `delayedon` observation
wired the flag the other way round. Read back `disabledMove` after any
write; the flip is one line [I].

Remaining documented commands `on`, `on/{0,1}`, `delayedon`, `delayedon/0|1`
all exist [D §Alarm 1100-1113]; the modelled surface uses the four rows
above [S]. The remaining Alarm details: `presenceConnected` (a DisMv
presence input is wired); `alert` is unused [D §Alarm 1047-1051].

**Secured alarms.** `isSecured` on the control marks that the
visualisation password is required [D §Controls mandatory fields
497-498]; `requires_code` reads that flag [D]. The refusing party is
named: the transport's plain `command()` **refuses before sending** —
`LoxoneUnsupportedError(reason="secured-control")` — so a secured
control has no plain route at all; the secured write is
`secured_command(cmd, code)` and it is the only path that carries the
password hash (`jdev/sps/ios/{secHash}/{uuid}/{action}`) [interim gate
item **CG-G10-4** + D v16 p. 14; README §Secured controls, `auth.md`
§6]. Builders never see the code: their output is the identical final
segment on both paths [S]. Vectors `ctl-se-008` (unsecured) and
`ctl-se-013` (the refusal itself).
Night/vacation alarm modes are consumer concepts, not protocol [S].

## SmokeAlarm

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| cause | `alarmCause` | bitmask: 0x01 smoke, 0x02 water, 0x04 temperature, 0x08 arc fault (arc fault since Miniserver 9.3); unreadable → no cause claimed, never a guess | [D §SmokeAlarm 5261-5266, 5228-5233] |
| level | `level` | 1 = pre-alarm, 2 = main alarm | [D §SmokeAlarm 5249-5252] |
| acoustic | `acousticAlarm` | 0/1, only 1 with a Qh device wired and main alarm active | [D §SmokeAlarm 5255-5258] |
| test | `testAlarm` | 0/1 | [D §SmokeAlarm 5259-5260] |
| service mode | `timeServiceMode` | seconds remaining; 99999 = infinite | [D §SmokeAlarm 5269-5277] |
| signals off | `areAlarmSignalsOff` (10.3+) | digital | [D §SmokeAlarm 5278-5280] |
| capable of | `details.availableAlarms` | same bitmask as `alarmCause` | [D §SmokeAlarm 5226-5233] |
| has acoustic | `details.hasAcousticAlarm` | bool | [D §SmokeAlarm 5220-5227] |

Commands `mute` (siren), `confirm` (acknowledge), `servicemode/{n}`
(0 off, 1 infinite → `timeServiceMode` 99999, >1 = seconds) [D
§SmokeAlarm 5282-5289], and the test alarm — the documented word is
**`startDrill`** (10.3+) [D §SmokeAlarm 5290-5291]. **Range class:**
`servicemode/{n}` is a **time span** and one of the two named
exceptions — a negative or unparseable duration **refuses**
(`argument_out_of_range`) instead of clamping, because a silent clamp
would arm or disarm a siren's service mode the caller never asked for
[P — README §Arguments out of range names the exception].

## PresenceDetector

States `active` (presence), `activeSince` (timestamp **seconds since
2009**), `locked`, `infoText` (why locked — project text), `time` (current
overrun time) [D §PresenceDetector 4896-4912]. Commands `time/{s}` (set
overrun), `presence/{s}` (force presence for a duration), `deactivate/{s}`
(suppress presence for a duration) [D §PresenceDetector 4914-4922].
**Range class:** the three durations are whole seconds with a documented
floor of 0, so a negative value clamps to 0 and a fraction refuses
(README §Arguments out of range, the duration rule) — a fractional
`presence/30.5` was never documented and is not sent.
Details: `maxEntries`, `parameterConnections` (bit 0: the `time` parameter
is logic-locked — a locked parameter should not be offered for writing)
[D §PresenceDetector 4888-4895].

**There are no illuminance or noise states on this block** — the states
above are the complete documented list [D absence, §PresenceDetector
4896-4912]; an earlier integration published those sensors anyway (a
community report repeats it, unconfirmed [X]); the raw delivery stays
reachable untyped through the structure model's raw view [S].

## NfcCodeTouch

Time bases inside one control [D §NFC Code Touch 3855-3865]:
`codeDate` and `historyDate` are **Unix milliseconds** (0 = nothing yet)
[D §NFC Code Touch 3855-3865]; history entry `ts` is a unix timestamp in
UTC [D §NFC 3902-3903] read as **seconds** — the document never states
the unit, so the seconds reading is [I] and **LC-A.10-4** owns it
(`nfc_timestamp`'s unit argument is the flip). A second shape — an
ISO-8601 text stamp — is accepted as a fallback because the raw format
has never been captured unredacted [I — **LC-A.10-4** / F#21: date half
open].

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| history marker | `historyDate` | Unix ms; > 0 means "reload the history" | [D §NFC 3855-3858] |
| code marker | `codeDate` | Unix ms; change means codes changed | [D §NFC 3859-3861] |
| device state | `deviceState` (10.2+) | bitmap bit0 offline, bit1 dummy, bit2 nfc unavailable | [D §NFC 3862-3870] |
| learn result | `nfcLearnResult` (10.2+) | JSON array of `{name, id, userUuid, deviceUuid}`; error ids are the documented all-zero forms | [D §NFC 3871-3882] |
| auth type | `keyPadAuthType` | state (V15.0+): 0 2FA, 1 code-or-nfc, 2 nfc, 3 code, 4 OCPP; the *details* copy is deprecated since 15.0 | [D §NFC 3883-3891, 3843-3851] |
| outputs | `details.accessOutputs` | q1-q6 names; unused outputs are absent | [D §NFC 3837-3840] |

Commands: `output/{1-6}` — pulse one output; the number is an
**enumeration** (`1`…`6`, the documented command range — anything else
refuses with `argument_out_of_range`) [D §NFC 3895-3896, 3933-3938 +
S]; a `Code 423` reply means the user is not permitted at the moment
[D §NFC 3937-3938]; `history`, `codes`
(JSON list commands) [D §NFC 3939-3990]; `nfc/startlearn` /
`nfc/stoplearn` (423 device cannot, 500 other errors; 10.2+) [D §NFC
4029-4036]. The `code/*` management commands exist [D §NFC 3991-4028] and
are out of modelled scope (credential writes) [S].

History decoding (`nfc_access_events`): entries are JSON objects `{ts,
output, type, user?, description?, extMedium?, extAuthority?}`;
`type` decides allowed vs denied — 0-6 and 10 are allowed forms (code,
nfc, via app, allowed external), 7-9 and 11-13 are denials (denied code,
denied nfc, denied app, denied external, keycode disabled, nfc disabled),
`output` −1 marks denied access, and the read side accepts the wide
documented range — `1`-`9999` when preselection is enabled, `0` reserved
for the first 2FA factor [D §NFC 3905-3908]; **an unknown type code counts as denied**
(never assume permission) [D §NFC history entry structure 3905-3931 + S]. **A missing `output`
decodes to `null`, never to `0`** — the document reserves `output` 0 for
"first factor of two factor authentication", so defaulting an absent
field to 0 would fabricate a real 2FA factor that the entry never
carried [D §NFC 3908 + README §Value reading rule 1; `ctl-se-010`]
[S]. An entry without a
`user` is not automatically a denial — the type code alone decides
[S; user-less allowed forms (2, 5, ambiguous codes) are documented
[D §NFC 3932-3933]]. A user-less entry produced under the older reading
"no user ⇒ denial" mislabels ambiguous-code hits; this spec corrects it
[S].

**Credentials.** NFC `lastcode`, `lasttag`, `events`, `nfcLearnResult`
and the raw tag id `lastid` — the five-name list shared verbatim with
README §Credential-bearing fields and structure.md SR-7.1. `lastid` is
**[X]**: its shape comes from another client's field use and was never
observed here; F#21's **confirmed** half covers
`lastcode`/`lasttag`, not `lastid`, and says nothing about
`nfcLearnResult` [X; F#21]. Delivery is the interim **CG-G10-5** rule:
element-wise redaction with the `[redacted]` marker, never raw (README
§Credential-bearing fields binds until the owner rules). The parsed
access record keeps **no** text fields at all — a `description` may echo
a typed code, so the parsed record carries none as a defensive policy
[S] — and its repr is safe to log [S]. The credential-state rule set is
one list shared with the structure layer; a test pins that the two lists
cannot drift [S, §5.3].

## Tracker

State `entries`: one text value; entries are separated by `|`, and the
control character `\x14` marks a newline inside one entry (multi-line
names) [D §Tracker 5817-5822]. Parser rules: the pipe/`\x14` form is the
documented one; a JSON-array payload is accepted too (a real delivery was
seen in that shape, seen by others, not here) [X; I — **LC-A.10-5**:
which shapes firmware 17 streams, and whether the separator is
project-configurable]; unusable payload → *no information* (keep the last
known list), an empty payload → the empty list [S]. Details `maxEntries`
caps what the Miniserver returns [D §Tracker 5814-5815].

## CentralAlarm

Model-only [D §Central Objects 1736-1784]. Documented central alarm
command words `on`, `off`, `quit`, `delayedon` exist for
`selectedcontrols/...` dispatch [D §Central Objects 1764-1765] but the
library models members only — writes go to the member Alarms [S].

## Improvements (WP-R §5)

* **§5.1 truthiness sweep — security:** `armedAt`/`nextLevelAt` **0** is
  the documented "initial/none" value — a falsy timestamp is a fact, not
  missing data, and must not fall through to a clock; `historyDate` 0 =
  "no history yet" (a real value), so `if history_date:` is wrong;
  `disabledMove` 0 means movement is *enabled* — the mode rule must test
  both streamed states explicitly (`alarm_mode_from_states` is the single
  decider); `alarmCause` 0 claims no cause; `timeServiceMode` 99999 is a
  sentinel, not a duration to format; a Tracker `entries` value of `""`
  is the empty list while an unreadable payload is *no information*;
  NFC `type` 0 (allowed, code) is falsy but allowed — the deny set is an
  explicit enumeration [S].
* **Arm polarity stays observation-gated:** the four-row command table
  above is only trusted because the owner's 2026-09-13 run read it back; a rewrite that
  "reads sensibly" without the read-back is exactly the 707-green-tests
  failure mode [O].
* **§5.3 pins:** the cause bitmask, level tables, NFC type-code allow/deny
  set, and the credential-state list are capability tables — single
  source + test; the NFC credential rule already pairs with the structure
  layer's rule list and stays one list.
* **Frozen public names:** `Alarm`, `SmokeAlarm`, `PresenceDetector`,
  `NfcCodeTouch`, `Tracker`, `CentralAlarm`, `AlarmArmMode`, `AlarmMode`,
  `NfcHistoryType`, helpers `alarm_arm_command`, `alarm_disarm_command`,
  `alarm_ack_command`, `alarm_command`, `alarm_mode_from_states`,
  `alarm_delay`, `smoke_causes`, `nfc_timestamp`, `unix_timestamp`,
  `nfc_access_events`, `tracker_entries`, `CREDENTIAL_STATES`.
* **Open flips:** **LC-R.2c-1** (`dismv` polarity — new), LC-A.10-3
  (shared with shading), LC-A.10-4 / F#21 (NFC stamp formats),
  LC-A.10-5 (Tracker payload shapes), F#28 / LC-A.8-1 (lock and
  restriction bits, owned by the structure layer).
