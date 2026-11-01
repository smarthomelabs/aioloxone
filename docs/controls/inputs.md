# Input and sensor controls (WP-A.9)

Typed classes for switching, input and info-only blocks in
`aioloxone.controls.inputs`. Same conventions as
[lighting.md](lighting.md): evidence tags per row, `[I]` behind a named
helper with an `LC-A.9-…` entry in
[`LIVE-CHECKS.md`](../../LIVE-CHECKS.md), command builders return the
command part only.

Shared decoding rule: `digital_value_is_on(value)` — `bool` as-is,
numbers > 0 are on [O], `"on"`/`"off"` strings as they say, numeric
strings by the number rule (`"0"` is off — the shared upstream bug read
`"0"` as on [X]), everything else *no information* (`None`: keep the
previous state; unknown before the first value [O fork PS-02]).
Analog streams: `analog_value` maps the sentinel `LOXONE_ERROR_VALUE`
(−1.0) and `None` to `None` [O fork PS-09].

## Switch

| Member | Meaning | Evidence |
|---|---|---|
| `typed_states` | `active`, `locked_on` | [D Switch] |
| `typed_details` | empty — v17 documents no details | [D] |
| `decode` | `active`/`lockedOn` via `digital_value_is_on` | [D/O] |
| `command_on()` / `command_off()` | `on` / `off` | [D] |

`Switch` also serves as the LightControllerV2 circuit type (the wire
type string is `Switch`) [D LightControllerV2 Subcontrols].

## TimedSwitch

| Member | Meaning | Evidence |
|---|---|---|
| `typed_states` | `active`, `locked_on`, `deactivation_delay`, `deactivation_delay_total` | [D TimedSwitch] |
| `typed_details` / `is_stairway_light` | `isStairwayLs`: True stairwell, False comfort, `None` not published | [D] |
| `decode` | `deactivationDelay*` → seconds | [D] |
| `command_on()` / `command_off()` / `command_pulse()` | `on` / `off` / `pulse` | [D] |

`timed_switch_is_on(deactivation_delay)`: 0 → off, −1 → permanently on,
anything else counts down (active) [D TimedSwitch States]. Because a
comfort switch shares the commands, consumers must not assume "start
countdown" [D].

## Pushbutton

| Member | Meaning | Evidence |
|---|---|---|
| `typed_states` | `active` (press echo) | [D Pushbutton] |
| `typed_details` / `kind` / `is_scene` | `details.type` 511 → `SCENE`, 71 → `VIRTUAL_INPUT`, missing/other → `PUSH_BUTTON` | [D] |
| `decode` | `active` via `digital_value_is_on` | [D/O] |
| `command_pulse()` / `command_on()` / `command_off()` | `pulse` / `on` / `off` | [D] |

B.7 routes `SCENE` to the scene path, the rest to the button entity.

## UpDownDigital / UpDownAnalog

`UpDownDigital` (rocker input): commands only — **no documented state
streams**, `decode` always `None` [D]; press echo was never observed
[O fork PS-26]. `command_pulse(direction)` → `PulseUp`/`PulseDown` [D];
`command_hold(direction, active=True)` → `UpOn`/`UpOff`/`DownOn`/
`DownOff` [D]. Which spelling a press wants, and the wire type name
itself (v17 says "UpDownLeftRight digital") — LC-A.9-4 (F#18).

`UpDownAnalog` (virtual rocker input, new in this package — the old fork
missed it [R4 §3.7]): states `value`/`error` [D], details
`format`/`min`/`max`/`step` [D], `command_set_value(v)` → `{value:g}`
"between min and max" [D].

## Slider / ValueSelector

`Slider`: states `value`/`error`, details `format`/`min`/`max`/`step`
[D]; `command_set_value(v)` → `{value:g}` [D]. Missing min/max stay
`None` (the fork treated them as fatal [O fork `number.py:93`]).

`ValueSelector` ("Push-button +/-"): the range arrives as **states**
`min`/`max`/`step`/`value`, details carry only `increaseOnly`/`format`
[D; [O fork #522]]; `command_set_value(v)` → `{value:g}` [D]. A
non-numeric feed decodes to `None` (the fork kept its last value — the
consumer decides) [O fork `number.py:150`].

## Radio

| Member | Meaning | Evidence |
|---|---|---|
| `typed_states` | `active_output` (0 = none selected) | [D Radio] |
| `typed_details` / `options` | `allOff`, `outputs` (int keys, gaps allowed); options sorted by id, duplicate labels get ` (2)` suffixes [O fork `select.py:60`] | [D/O] |
| `decode` | `activeOutput` → int | [D] |
| `command_select(id)` / `command_reset()` / `command_next()` / `command_prev()` | `{id}` / `reset` / `next` / `prev` (`next`/`prev` since 13.3.1.10) | [D] |

The all-off option (0) appears **only when `allOff` is a non-empty
label** [D "Empty string if selecting neither one … is not an option"] —
the fork also offered it with a fallback label; the document wins.

## TextInput

`typed_states.text`; `typed_details.max_length`/`retain` (seen on real
blocks, not in the v17 section [O]). `command_set_text(text)` builds the
payload via `text_input_command`: only `%`, `/`, `?`, `#` are escaped
(`%` first); non-ASCII and `SET(Ap;Fav;4)` stay raw [I, F#31,
LC-A.9-5]. Lives here, not in `protocol/commands` (A.4), because that
module does not exist on this branch yet.

## InfoOnlyAnalog / InfoOnlyDigital / InfoOnlyText / TextState

| Type | `decode` | Typed extras | Evidence |
|---|---|---|---|
| `InfoOnlyAnalog` | `value` via `analog_value` | `details.format` parsed with A.8's `parse_format` (unit/precision, no fork-local regex) | [D/O] |
| `InfoOnlyDigital` | `active` via `digital_value_is_on` | `on_text`/`off_text`; `infer_kind(category)` → neutral `DigitalKind` | [D/O]; inference table [I, F#16, LC-A.9-6] |
| `InfoOnlyText` | `text` → `str` | `details.format` | [D] |
| `TextState` | `textAndIcon` → `str`; `iconAndColor` → `{"icon": …, "color": …}` via `text_state_icon_and_color` (empty mapping when absent/malformed) | — | [D since 13.1]; payload shape [O/I, F#25, LC-A.9-7] |

`MAX_TEXT_STATE_LENGTH` (255) is the fork's display cap [X], exported
for B.13; `text_input_command` itself does not truncate.

## Tests

`tests/controls/test_inputs.py` (decoding matrices, command literals,
structure mapping via `tests/fixtures/controls/A.9.json`). Non-vacuity:
see `docs/rework/reports/WP-A.9.md`.
