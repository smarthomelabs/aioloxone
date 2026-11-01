# Shading controls: Jalousie, Window, Gate, WindowMonitor

Source of truth: Loxone *Structure File* v17 (line numbers below) [D], the
PyLoxone fork at `d266d8e` [X], and its `docs/review/LIVE-MINISERVER-CHECKS.md`
observations [X→O where marked resolved]. Evidence tags per skill
`loxone-protocol`; open points are `LIVE-CHECKS.md` entries LC-A.10-1 to
LC-A.10-3. Module: `aioloxone.controls.shading`.

The library speaks **open percent** (0 % = closed, 100 % = fully open)
everywhere in its API; the Loxone wire numbers that count the other way are
converted in exactly one function per direction, named below.

## States

| Control | State | Decoding | Evidence |
|---|---|---|---|
| Jalousie | `position` | `jalousie_open_percent` inverts the wire percent [D SF 3684-3832: the state counts *closed* percent]; unreadable → `None` | [D] |
| Jalousie | `flapValue` | slat percent via `Jalousie.slat_percent` (same inversion) | [D] |
| Jalousie | `mode`/`number` (auto states) | `jalousie_auto_mode` → `JalousieAutoMode` (`off`/`auto`; the one-shot `shade` has no reported state, so it is never returned) | [D, X fork `select.py:41-54`] |
| Jalousie | auto-run state | `Jalousie.auto_state_uuid` — the automatic-run marker (`autoActive` where present, fork fallback name otherwise [O]) | [X] |
| Window | `active`, `position` | `window_position` (open/closed plus optional percent) | [D SF 6149-6200] |
| Gate | `active`, `position` | gate base is *not* inverted (LC-A.10-1 covers the assumption) | [D SF 2830-2873, I] |
| WindowMonitor | `windowStates`, `numOpen` … | `parse_window_states` → per-window codes; `WindowMonitor.contacts` → `WindowContact(position, unlocked)` with `has_lock_info`/`window_unlocked` for the 8/16 lock-carrying codes | [D SF 6201-6246, X fork F#24 → LC-A.10-3] |

`details.animation` maps to the neutral `CoverKind` (`SHADE`, `AWNING`,
`PERGOLA`, `SHUTTER`, `DOOR`, …) via `cover_kind(animation, gate=…)` — the
Jalousie table [D SF 3695-3701] and the Gate table [D SF 2834-2839] differ,
and unknown values stay `None` so a consumer never guesses a device class.

## Commands (plain action strings until B.5 wraps them)

| Helper | Command | Evidence |
|---|---|---|
| `Jalousie.position_command(open_percent)` / `jalousie_position_command` | `manualPosition/{100 − open}` | [D SF 3776-3780, inversion documented] |
| `lamelle_command` / `Jalousie.lamelle_command` | `manualLamelle/{value ± jitter}` — default jitter 0.005 (fork PC-19 bound ≤ 0.009, clamped here) | [D SF 3781-3785, I → LC-A.10-1] |
| `Jalousie.stop_command` | `stop` | [D SF 3770-3772] |
| `jalousie_auto_command(mode)` | `autoOn` / `autoOff` | [D SF 3786-3790] |
| `window_open_command` / `Window.open_command` | `open/on` | [D SF 6186] |
| `window_stop_command` / `Window.stop_command` | `stop` — documented since 11.3, but some chain drives *reopen* on stop (fork F#501/#502): LC-A.10-2 | [D SF 6198-6199, X] |
| `Gate.stop_command` / `gate_stop_command` | `stop`, not `FullStop` | [X fork F#34 → LC-A.10-1] |
| `Gate.position_command` / `gate_position_command` | `manualPosition/{0-100}` without inversion | [D absence: SF 2855-2873 lists no Gate position command — `moveToPosition` is Window's (SF 6192); string from fork `cover.py:88-101`, I → LC-A.10-1] |
| `Gate` open/close/slightly | `fullopen`, `fullclose`, `slightlyOpen`, `open/on|off`, `close/on|off` | [D SF 2850-2867] |

Confirm every write by reading the state back — `Code 200` proves nothing
(AGENTS.md rule 7).

## Central controls

`CentralJalousie`, `CentralGate`, `CentralWindow` (and `CentralAlarm` in
`.security`) are **model-only**: their `members` come from
`details.controls` via `central_members` [D SF 1736-1784]. They issue no
commands of their own — the integration drives the members (B.8).
