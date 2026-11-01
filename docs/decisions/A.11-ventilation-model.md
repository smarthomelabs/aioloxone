# ADR A.11: the Ventilation model is v17's timer override, not the fork's fan presets

- Status: accepted — recorded by WP-A.11 on 2026-11-01. The fork's speed
  model is a confirmed negative on hardware, so this is not a style choice:
  keeping it would ship a control surface that does nothing.
- Affects: `src/aioloxone/controls/climate.py` (`Ventilation`),
  the fan/water-heater entity work in the integration (B.10),
  `LIVE-CHECKS.md` LC-A.11-6.

## Context

The PyLoxone fork modelled a Room Ventilation Controller as a fan with
presets: `VENTELATION_INT_TO_STR` mapped the numbers `1 Low`, `2 Medium`,
`3 High`, `4 Auto`, `5 Away` to names and `ventilation_set_mode_command`
sent `setMode/{n}` [X fork `fan.py:28`, `:59`]. Speed was assumed to be a
persistent setting, so a percentage slider sent `setMode` and stayed.

The live check said otherwise. On the maintainer's block (2026-09-13),
`setMode/1` changed **no state at all**, while
`setTimer/3600/50/2/-1` set `speed` to 50, `ventReason` to 7 (manual),
moved `activeTimerProfile` from `-2` to `-1` and wrote an end timestamp
into `overwriteUntil` [O, fork `LIVE-MINISERVER-CHECKS.md` F#2/F#3,
*CONFIRMED NEGATIVE 2026-09-13*]. The `Low/Medium/High/Auto/Away` table is
not in any structure file: the presets in a real project are whatever the
planner configured.

*Structure File* v17 (Ventilation, ~5902-6160) describes the block the app
implements [D]:

- `details.modes` is an array of `{name, id}` — **project-defined** airflow
  modes ("Heat exchanger", "Exhaust", …); the observed ids on the owner's
  block are `0 Exhaust air, 1 Supply air, 2 Heat Exchanger Activated,
  3 Heat exchanger deactivated`, and the v17 example uses different ids for
  similar names, so the numbers mean nothing across projects [D, O].
- `details.timerProfiles` is the preset list: `{name, useCase, interval,
  speed: {value, enabled}, modes: [mode ids], defaultMode}` [D].
- The only documented speed writer is
  `setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}` — a **timed**
  override, `-1` being the manual profile the app owns — and `setTimer/0`
  "stops any currently running timer, returns to automatic mode" [D].
- Read side: `speed` (percent), `ventReason` (0-10), `activeTimerProfile`
  (`-1` manual, `-2` no timer, `-3` someone else is changing settings),
  `overwriteUntil` [D].

## Decision

1. `Ventilation` has **no** `command_set_mode` and **no**
   `command_set_speed`: `setMode` does nothing on hardware, and there is no
   persistent speed to set. The class exposes `command_timer`,
   `command_preset`, `command_automatic`, the four `set{Presence,Absence}{Min,Max}`
   trimmers and `ackFilterChange` — the documented command set [D].
2. Presets are `Ventilation.presets` — the block's own `timerProfiles`, with
   `index` being the `timerProfileIdx` argument. A UI adds one synthetic
   "Automatic" entry that sends `setTimer/0`; the library does not invent it
   (it would be a preset the Miniserver does not know) [D].
3. `Ventilation.modes` and `ventilation_mode_name` are the only way to name
   an airflow mode. `VentilationMode` exists as a label set for the observed
   family and is read-side sugar only — no command may take one of its
   members because it is an enum member [O, LC-A.11-6].
4. A percentage control in the integration is *a timed override with a
   configurable duration* (B.10's choice of duration), not a setting that
   stays. `command_preset` sends the profile's own speed even when
   `speed.enabled` is false, because `setTimer` has no
   "leave the speed alone" sentinel (AcControl's `setoverride` does,
   Ventilation's does not) — whether the block ignores it is part of
   LC-A.11-6 [D, I].
5. `ventilation_speed` returns `None` for a value it cannot read rather
   than 0: an unknown speed must not be shown as "off" [X fork PC-30].

## Consequences

- The fork's `Low/Medium/High/Auto/Away` names are gone; nothing in this
  library produces them, and the integration must not reconstruct them.
- A user who sets 50 % sees it revert when the timer ends. That is the
  device's behaviour, so it must be visible in the UI (B.10) rather than
  papered over by the library.
- `setTimer` is a write on a device at the owner's house, so the model is
  [D] plus one observed confirmation and stays behind LC-A.11-6 (read-only
  watch first, then one 300 s timer and `setTimer/0`, reading the states
  back).
- If a future firmware really does accept `setMode`, adding
  `command_set_mode` is additive and does not disturb this model.
