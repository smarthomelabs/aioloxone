# Ventilation control — behaviour spec

Family: `Ventilation`. Shared rules: [README](README.md). Anchor: v17
§Ventilation 5902-6148. The timer-override model below is a **confirmed
negative on hardware for the alternative**, not a style choice
[O **LC-F.10-2** settled: `setMode/{id}` changed no state on the
maintainer's block, 2026-09-13].

## The model, in one paragraph

`speed` is read as a percentage; the only documented speed writer is the
**timed override** `setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}`
— a percentage set by it reverts when the interval ends, because the
block has no persistent speed setting to write. `setTimer/0` stops the
timer and returns to automatic [D §Ventilation 6098-6110]. Presets are
the block's own `details.timerProfiles`, not a fixed Low/Medium/High/
Auto/Away table — such names appear in no structure file and the
alternative writer `setMode/{id}` changes **no state at all** on the
maintainer's block [O **LC-F.10-2** settled, *confirmed negative*; D command list].

## States

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| speed | `speed` | percentage 0-100; an unreadable value → `None` ("unknown"), **never 0** — an unknown speed must not display as off | [D §Ventilation 6069-6070 + S] |
| airflow mode | `mode` | an id into `details.modes` `[{name, id}]` — project-defined text; the value passes raw, and no command may take a library enum member where an id is required | [D §Ventilation 6071-6072, 5925-5936] |
| reason | `ventReason` | enum 0 basic, 1 increased, 2-3 reserved, 4 stop (St input), 5 window (Iw), 6 turbo (Tb), 7 manual (timer), 8 exhaust (Ex), 9 fall-asleep (Sl), 10 frost protection (10.2+); unknown → keep the raw code | [D §Ventilation 5992-6016] |
| timer profile | `activeTimerProfile` | **−1 manual timer** (the app's own, not delivered by the Miniserver), **−2 no timer**, **−3 someone else is changing settings**, else the index into `details.timerProfiles` | [D §Ventilation 6024-6031] |
| override end | `overwriteUntil` | Unix seconds; **0 = no timer active** | [D §Ventilation 6037-6040] |
| stopped by | `stoppedBy` | name of the logic on the St input when active — personal text | [D §Ventilation 6032-6035] |
| control info | `controlInfo` | JSON `{level 0 ok/1 error/2 warning/3 info, title?, desc, link?, action?{name,cmd}}`; the action's `cmd` is a command word for this control | [D §Ventilation 6041-6068] |
| temperature support | `temperatureSupport` | −1 cooling, 0 none, 1 heating | [D §Ventilation 6017-6021] |
| limits and inputs | `presenceMin/Max`, `absenceMin/Max`, `humidityIndoor`, `humidityMax`, `airQualityIndoor`, `airQualityMax`, `presence`, `frostTemp`, `temperatureIndoor/Outdoor/Target` | numbers; `presence` digital | [D §Ventilation 6073-6097] |

Details: `hasPresence`, `hasAbsenceMin/Max`, `hasPresenceMin/Max`,
`hasHumidityMax`, `hasIndorHumidity` — accept the documented misspelling
**and** a corrected spelling if one appears; `hasAirQuality` and
`hasHeatExchanger` — undocumented but delivered [O owner's Gen 1, fw
17.3, 2026-11-26: both `false` on a block without those sensors, while
`airQualityIndoor` reads 0]; read like the documented flags: only an
explicit `false` hides the matching reading (`airQualityIndoor`,
`airQualityMax`), an absent key keeps it. `hasHeatExchanger` is carried
for consumers; the observed `heatExchanger` state is not in the States
table and no reading is gated on it yet; `type` (0 generic, 1 leaf);
`modes`; `timerProfiles`
`[{name, useCase?, interval, speed{value, enabled}, modes[ids], defaultMode}]`
[D §Ventilation 5906-5990].

## Commands

| Builder | Action segment | Notes | Source |
|---|---|---|---|
| `command_timer(interval, speed, mode_id, profile_idx)` | `setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}` | interval seconds; speed 0-100; modeId from `details.modes`; profile index, **−1 = the manual timer the app owns**; the library default uses −1 [D §Ventilation 6098-6105 + O **LC-F.10-2** used −1] | [D + O] |
| `command_preset(preset, mode_id=None)` | `setTimer` with the profile's own `interval`, `speed.value` and `defaultMode` (or the caller's mode id from the profile's `modes`) | a profile whose `speed.enabled` is false still receives its own speed — `setTimer` has no "leave the speed alone" sentinel; whether the block ignores it is inside **LC-A.11-6**. A profile `interval` that is not whole seconds (a fraction, ±inf, NaN, a boolean, text or absent) decodes to `interval_seconds = None` and the builder refuses (`argument_out_of_range`) instead of sending 0, the stop form [README §Value reading rule 3 + P — review P.11b item 3] | [D + I] |
| `command_automatic()` | `setTimer/0` | stop the timer, back to automatic | [D §Ventilation 6106-6107] |
| `command_absence_min/max`, `command_presence_min/max` | `setAbsenceMin/{v}`, `setAbsenceMax/{v}`, `setPresenceMin/{v}`, `setPresenceMax/{v}` | intensity percentages | [D §Ventilation 6111-6122] |
| `command_ack_filter_change()` | `ackFilterChange` | | [D §Ventilation 6123-6124] |

**Range classes (README §Arguments out of range):** speed and the
interval are **continuous scales** — speed clamps to 0–100, interval to
≥ 0, before formatting (`ctl-cl-027`); the `modeId` and the profile
index are **enumerations** — a `modeId` outside `details.modes` or a
profile index outside `details.timerProfiles` (−1 excepted: the manual
timer) refuses with `argument_out_of_range` [D §Ventilation 6098-6105 +
S].

There is **no** `command_set_mode` and no `command_set_speed`: `setMode`
is a confirmed negative on hardware and there is no persistent speed to
set [O **LC-F.10-2**]; if a future firmware accepts `setMode`, adding the
builder is additive and changes nothing else [S].

A UI percentage slider is therefore *a timed override with a
consumer-chosen duration*, and the revert must be visible to the user —
that is the device's documented behaviour, not a library limitation [D + S].

## Improvements (WP-R §5)

* **§5.1 truthiness sweep — ventilation:** `speed` 0 is a real "off"
  reading while an unknown speed is `None` — never collapse the two
  `ventReason` 0 (basic ventilation) is falsy but a fact;
  `activeTimerProfile` −1/−2/−3 are meaningful negatives, and 0 is a
  legitimate profile index — the "no timer" reading must test −2, not
  falsiness; `overwriteUntil` 0 = no timer (a documented sentinel);
  `temperatureSupport` −1/0 are facts; a `timerProfiles` entry with
  `speed.enabled` false is data the UI must respect, not an error [S].
* **§5.3 pins:** the `ventReason` and profile-index tables, and the
  negative-result note ("`setMode` changes no state — do not re-add a
  writer before LC-A.11-6 says otherwise") belong in a test the docs
  cannot drift from [O LC-F.10-2].
* **Frozen public names:** `Ventilation`, `command_timer`,
  `command_automatic`, `command_preset` — owner decision N6: consumers
  use these shipped names, not `set_timer()`/`automatic()`
  (`docs/rework/prompts/WP-R-clean-room-rewrite.md` §7.1).
* **Open flip:** LC-A.11-6 (profile-index behaviour, speed on a
  non-changeable profile, what `modeId` selects per project).
