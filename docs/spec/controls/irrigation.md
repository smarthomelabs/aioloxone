# Irrigation control — behaviour spec

Family: `Irrigation` (the garden timer block), with its `Tracker`
sub-control. Shared rules: [README](README.md). Anchor: v17 §Irrigation
3626-3683 (p. 86-87); `Tracker` is specified in
[access-security](access-security.md) §Tracker and is not restated here.

Written first, before any implementation, because the integration's
valve platform was about to invent this family's rules in its own
repository (integration review E-71): the library owns the behaviour, the
consumer maps it onto a platform.

## Registered name and shape

Registered type name `Irrigation` [D §Irrigation 3626-3628, the covered
config item is "Irrigation"]. The section documents **no** `details`
fields (the heading at 3635 is empty) — so nothing is modelled from
`details`, and an undocumented key there stays raw [D absence + S]. The
document lists one sub-control kind, `Tracker` [D §Irrigation 3682-3683];
how many trackers a real project wires is not documented, so the model
exposes the sub-controls it is given and invents no per-zone tracker
[S]. `isSecured` handling, escaping, number formatting, argument
classes and value reading are the shared rules ([README](README.md)),
not repeated here.

## States

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| running zone | `currentZone` | `irrigation_active_zone(raw)` → `None` (no information) \| `IRRIGATION_IDLE_ZONE` (not running) \| a zero-based zone index \| `IRRIGATION_ALL_ZONES` (every zone open at once) | [D §Irrigation 3643-3649] |
| running? | derived from `currentZone` | `irrigation_is_running(raw)` — the device's own definition: running when `currentZone` is not −1; a **missing** `currentZone` is unknown, not "stopped" | [D §Irrigation 3666 + S] |
| zone list | `zones` | `irrigation_zone_records(raw)` — JSON array of `{id, name, duration, setByLogic}` → tuple of `IrrigationZone` records with fields `id` (int, zero-based), `name` (project text — redaction material), `duration` (seconds), `set_by_logic` (the wire `setByLogic`, kept as delivered: a bool stays a bool, a number stays a number, absent is `None`), in array order; text that is not an array of objects → no information | [D §Irrigation 3650-3656 + S] |
| rain blocked | `rainActive` | `digital_value_is_on` (the shared decoder of [inputs](inputs.md) — no irrigation-specific rule) | [D §Irrigation 3637 names the state; the value table is the shared one] |
| expected rain | `expectedPrecipitation` | `analog_value` — the document gives **no unit and no description**, so the number travels with no unit and no invented meaning | [D §Irrigation 3638 + absence + S] |
| rain limit | `maxExpectedPrecipitation` | `analog_value`; meaning: above this value an *automatic rule or logic* trigger does not start the irrigation — a manual `startForce` ignores it, plain `start` does not | [D §Irrigation 3639-3642, 3660-3663] |
| rain last 24 h | `rainTime` | `analog_value`, **seconds** of rain in the last 24 hours | [D §Irrigation 3657-3658] |

No state of this family carries a generic −1 marker: `analog_value` has
no sentinel and a −1 on `expectedPrecipitation` or `rainTime` is the
value that arrived (scope and open half: [inputs](inputs.md) §Digital
on/off — the shared decoder; **LC-F.10-4**) [D absence + S].

`currentZone` values [D §Irrigation 3643-3649]: `−1` off, `0` zone 1,
`1` zone 2, … , `8` "All active". `irrigation_active_zone` returns
*no information* for anything outside `−1 … 8` (a `9` on this state is a
device fact we cannot name, so it is reported as unknown, never mapped
onto "all") [S]. The constants `IRRIGATION_IDLE_ZONE = -1`,
`IRRIGATION_ALL_ZONES = 8` and `IRRIGATION_MAX_ZONES = 8` (the number of
zone slots the state can name) are the only place these numbers appear.

## Commands

| Command | Action segment | Source |
|---|---|---|
| start when the rain allows it | `start` | [D §Irrigation 3662-3663] |
| start ignoring rain and past rain | `startForce` | [D §Irrigation 3660-3661] |
| stop the running irrigation | `stop` | [D §Irrigation 3664-3665] |
| open one zone until stopped | `select/{segment}` — `command_select(zone)` | [D §Irrigation 3671-3675, base [I] — **LC-F.12-1**] |
| open every zone | `select/9` — `command_select_all()` | [D §Irrigation 3675] |
| close every zone | `select/0` — `command_select_off()` | [D §Irrigation 3674] |
| set one zone's duration | `setDuration/{id}={seconds}` | [D §Irrigation 3667-3668] |
| set several durations | `setDurations/{id}={s}/{id}={s}/…` | [D §Irrigation 3669-3670] |

There is no documented pause, no per-zone start time, no "run zone for N
seconds and stop" word, and no delete/learn word for zones; a builder for
one would be fiction (WP-R §5.6 keeps such inventions out) [D absence].

### The `select` base — one open question, one flip point

`currentZone` counts zones from **0** and reserves **8** for "all"
[D 3643-3649]; `select` documents **0** as "Deactivate all" and **9** as
"Activate all" [D 3671-3675]. The two statements cannot both be
zero-based with the same id space — `select/0` would then be
unaddressable as zone 1 — so the section is internally inconsistent about
the id base, exactly where a consumer sends its watering command.

* Adopted reading [I]: `select` runs **one ahead** of the `currentZone`
  numbering — zone index *z* (0-based, as `zones` and `setDuration` use
  it) travels as `select/{z + 1}`, `select/9` opens every zone and
  `select/0` closes every zone. It is the only reading that gives all
  eight zones an address *and* keeps both documented specials usable
  [I — **LC-F.12-1**].
* `irrigation_select_segment(zone)` is the **single** place the shift
  exists; the constants `IRRIGATION_SELECT_OFF = 0` and
  `IRRIGATION_SELECT_ALL = 9` the only place the specials appear. If the
  live check says the base is 0-based, that one helper changes and the
  vectors move — no consumer, and no other module, learns the base [I].
* `setDuration`/`setDurations` use the **`zones` id space** (0-based):
  the document defines `id` as "index/id of zone (starting at zero)" and
  names the same `{zone ID}` argument on both commands [D 3650-3656,
  3667-3670]. This is the same base `select` is suspected *not* to use,
  so LC-F.12-1 settles the duration commands too: if `select` turns out
  to be 0-based, the duration base stays as documented and the two
  commands genuinely differ — record that here, in the entry, not in a
  second helper [I].
* The integration's earlier draft carried the same question under its own
  check id; **LC-F.12-1 is the one id** for it, in this repository,
  because the rule lives in this file (cross-repo note in WP-F.12's
  report) [P].

### Argument classes ([README](README.md) §Arguments out of range)

* **Zone ids are enumerations.** `command_select`, `command_select_all`,
  `command_select_off`, `command_set_duration` and
  `command_set_durations` **refuse** with `argument_out_of_range`
  before anything reaches the wire when the zone id is not an integer in
  `0 … IRRIGATION_MAX_ZONES - 1`, and additionally when the `zones`
  state has arrived and names no such id [S — an unknown id is
  indistinguishable from success without a read-back].
* When `zones` has **not** arrived yet (the state is runtime text and may
  lag a reconnect), only the documented-domain check applies: the
  builder sends the id it was given rather than refusing a control into
  uselessness, and the consumer's write stays `verified=None` like any
  unverified one [S].
* **Durations are not a continuous scale** the library may bend: the unit
  is whole seconds with no documented fraction, so `command_set_duration`
  emits the integer as a plain decimal (`setDuration/0=600`), an explicit
  `0` travels as `0` (README rule 1 — it is a value, not absence), and a
  negative or a non-integral value **refuses** rather than rounding a
  watering time [S]. An argument of the wrong *type* (a string where
  seconds belong) is a programming error and propagates — the builders
  validate values, never coerce types [P — contract §"Errors":
  "Programming errors propagate"].
* `command_set_durations` joins `{id: seconds}` **sorted by zone id** so
  one call always produces one byte-identical segment [S]; an empty
  mapping returns *no command*, never the bare word `setDurations/`
  (README §Command construction) [S].
* `start`, `startForce` and `stop` take no argument and are never
  "optimistically" composed: a consumer that wants to know whether the
  irrigation started reads `currentZone` back (contract read-back rule)
  [O, README].

## Improvements (WP-R §5)

* **§5.1 truthiness sweep — irrigation:** `currentZone` `-1` (a real
  "off", not absence) vs a missing state (unknown); `duration` `0`
  (travels as `0`); `rainActive` `"0"` (off) vs no value; `setByLogic`
  `false` (a fact) vs absent (unknown); `expectedPrecipitation` `0.0`
  (a reading: nothing expected) vs unreadable (None); `rainTime` `-1.0`
  is the value that arrived, not a marker (LC-F.10-4).
* **§5.3 pins:** the `currentZone` value table, the `select` base
  constants and the zone-id/domain checks are capability tables —
  generate or pin them by test so this file and code cannot drift. The
  fiction check "`select/0` does not open zone 1" stays regression-tested
  under whatever base LC-F.12-1 settles.
* **§5.4 vectors:** `docs/spec/vectors/controls-irrigation.json`
  (`ctl-ir-*`) covers the `currentZone` matrix, the running rule, the
  `zones` parse (incl. `setByLogic` and malformed text), the `select`
  shift and its refusals, the duration segments and the no-command rules.
* **Frozen public names** (N6 discipline — these are the names the
  consumer imports; nothing here is shipped yet, so this file is the
  first statement of them): class `Irrigation` and the record
  `IrrigationZone`; constants
  `IRRIGATION_IDLE_ZONE`, `IRRIGATION_ALL_ZONES`, `IRRIGATION_MAX_ZONES`,
  `IRRIGATION_SELECT_OFF`, `IRRIGATION_SELECT_ALL`; decoders
  `irrigation_active_zone`, `irrigation_is_running`,
  `irrigation_zone_records`; builders `command_start`,
  `command_start_force`, `command_stop`, `command_select`,
  `command_select_all`, `command_select_off`, `command_set_duration`,
  `command_set_durations`; the one flip helper `irrigation_select_segment`.
* **Open flips:** **LC-F.12-1** (the `select` id base, and with it
  whether the duration commands share the zone base), **LC-F.10-4** (a
  named analog no-value marker — none is documented for this family).
* **Who implements this family.** No wave-2 lane of
  `docs/rework/queue/RUN-R.3.md` owns `src/aioloxone/controls/irrigation.py`:
  the module is new, so it has no Ported/Exposed row in
  `docs/provenance/AUDIT.md` and the lane table's one-row-per-path rule
  never reaches it. The owner assigns it to a wave-2 controls row, which
  then owns `src/aioloxone/controls/irrigation.py` and its new test file
  (the two existing rows whose families are closest are
  `controls-shading` and `controls-energy`; neither is a claim, the
  assignment is the owner's) — **this spec does not pick**, and the
  report files the missing lane row as an owner/queue item. What is
  *not* optional: the one registration
  line in `src/aioloxone/controls/__init__.py` belongs to the
  `controls-lighting` lane (its row owns that file), so the assigning run
  must either take that lane's approval or land the registration with the
  lane that owns the registry [P — RUN-R.3 "a lane that needs a file
  outside its row reports BLOCKED, it does not take it"].
