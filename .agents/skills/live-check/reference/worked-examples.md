# Worked examples (live-check outcomes, written generically)

## 1. Alarm arm-home / arm-away was inverted — RESOLVED

**Belief before the check.** The write path sent `delayedon/0` for arm-home and
`delayedon/1` for arm-away; a later change swapped them because Loxone's parameter looked like
a *disable-movement* flag. The read path mapped "armed and movement disabled" to ARMED_HOME.
The two paths could not both be right. Tests had been rewritten to match the swap, and the
whole suite (707 tests) stayed green.

**Check.** Owner armed a real, unwired Alarm block with each argument and read the raw states
off the websocket:

```
on/1  ->  armed=1, disabledMove=0   (movement left on)
on/0  ->  armed=1, disabledMove=1   (movement suppressed)
```

**Outcome.** `/0` suppresses movement, `/1` leaves it on: the opposite of the swap. ARMED_HOME
= `delayedon/0`, ARMED_AWAY = `delayedon/1`; the read mapping was right. The helper
`alarm_arm_value` was reverted in one line, and a regression test pins the observed values.
Side observation recorded in the same entry: `delayedon` starts an exit-delay countdown of
about ten minutes before `armed` flips; `on` arms at once.

**Lessons.**
- A green suite proves consistency between code and tests, not correctness against hardware.
- Swapping a value "because the parameter name suggests it" is an [I] change and needs an
  entry before it ships.
- Read raw states, not the HA entity state, when settling a protocol question.

## 2. Ventilation presets and speed — CONFIRMED NEGATIVE

**Belief before the check.** The fan entity selected presets with `setMode/{id}`, read the
current preset from the `mode` state with a hard-coded label map, and set the speed with a
one-hour `setTimer` override.

**Check.** Owner drove a real, unwired Ventilation block from the Loxone app and sent the
candidate commands while every state was read off the websocket.

**Outcome.**
- `setMode/1` changed nothing: `mode` and `activeMode` stayed. `details.modes` (exhaust air,
  supply air, heat exchanger on/off) are not user presets.
- `mode` is a static configuration value; `activeMode` is an override enum (0 automatic,
  6 manual), not the airflow mode. The label map was wrong.
- `setTimer/3600/50/2/-1` set `speed` = 50 and started an override (`activeTimerProfile`
  changed, `overwriteUntil` = Unix end time, `ventReason` = 7). Manual speed on this block is
  always a self-reverting timed override.
- The real user presets are `details.timerProfiles`.
- The app slider the owner moved was bound to `absenceMin` (a parameter), which is why an app
  value did not appear as `speed`. Driving the app is not the same as sending a command.

**Consequence.** No fix was guessed. The entity was marked for redesign, and the next step was
documentation, not another guess: v17 later documented
`setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}` and `setTimer/0` [D], which the
redesign uses.

**Lessons.**
- A negative result is a result: record it and stop guessing command names.
- Check which state an app control is bound to before treating the app as ground truth.

## 3. LightsceneRGB colour write — INCONCLUSIVE

Four candidate colour commands produced no state change, but both blocks had an empty
`sceneList` and `activeScene: -1` (unconfigured). An unconfigured block ignores every command,
so the check could not answer the question. The entry stays open with the setup that would
settle it: a block with configured scenes, changed from the app while its states are watched.
