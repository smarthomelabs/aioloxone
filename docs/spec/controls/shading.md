# Shading controls — behaviour spec

Families: `Jalousie`, `Window`, `Gate`, `WindowMonitor`, and the
model-only centrals `CentralJalousie`, `CentralGate`, `CentralWindow`.
Shared rules: [README](README.md). Anchors: v17 §Jalousie 3684-3832,
§Gate 2830-2873, §Window 6149-6199, §WindowMonitor 6201-6248,
§Central Objects 1736-1784.

## The one inversion

The library API speaks **open percent** everywhere (0 % = closed,
100 % = fully open); Loxone counts the other way for the Jalousie scale.
Each direction has exactly one named conversion, and nothing else in the
library inverts:

* `jalousie_open_percent(raw)` — the streamed `position` is a 0-1 number
  where **0.0 is the upper (fully open) position and 1.0 the lower
  (fully closed) one** [D §Jalousie 3712-3716 + O]; open percent =
  `100 × (1 − clamp01(position))`; unreadable → None (no information);
  out-of-scale clamps [D scale + S]. Field confirmation of the direction:
  live-verified table (`loxone-protocol` skill: Loxone 1.0 = closed →
  consumer 0) [O].
* `jalousie_position_command(open_percent)` — the wire command
  `manualPosition/{target}` counts **0 = fully open, 100 = fully closed**
  [D §Jalousie 3789-3793], so the segment is `100 − clamp(open_percent)`
  [D inversion documented on the command itself].

The same scale applies to the slats: `shadePosition` is 0 = horizontal,
1 = vertical [D §Jalousie 3717-3720], and `manualLamelle/{target}` counts
0 = horizontal, 100 = vertical [D §Jalousie 3794-3797]; the API's
*open-tilt* percent (100 = horizontal) is inverted once, in the lamelle
builder [D + S].

`Window` and `Gate` need no inversion: Window's `position` is
0 = fully closed, 1 = fully opened and `moveToPosition/{0-100}` counts
0 = closed, 100 = open [D §Window 6151-6155, 6189-6192]; Gate's
`position` is 1 = open, 0 = closed [D §Gate 2842-2843].

## Jalousie

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| position | `position` | `jalousie_open_percent` | [D §Jalousie 3712-3716] |
| slats | `shadePosition` | same inversion (slat open-tilt percent) | [D §Jalousie 3717-3720] |
| motion | `up`, `down` | flags: up moving → opening, down → closing, neither → stopped | [D §Jalousie 3708-3711 + S] |
| targets | `targetPosition`, `targetPositionLamelle` (11.3+) | 0-1 numbers on the Loxone scale | [D §Jalousie 3752-3760] |
| automation | `autoAllowed`, `autoActive`, `safetyActive`, `locked` | digital values; automatic controls only; the sun-automation *state* is **`autoActive`**, decoded through the auto-mode view — the one-shot `shade` *action* has no distinct reported state and is never returned as one [D §Jalousie 3728-3735 + S] | [D §Jalousie 3728-3737] |
| `mode` state | `mode` | **not decoded** — the document lists it as "ConfigMode, not documented"; an earlier model read it as an off/auto sun-automation flag, that reading is fiction and must not return (the automation state is `autoActive`, row above) [D §Jalousie 3740-3741 absence + S] | [D] |
| auto-run marker | `states.autoActive` | `autoActive` is the **only** auto marker with a document line [D §Jalousie 3732-3733]; `autoState` and `autoInfoText` appear in field deliveries but in **no** structure-file version [O — LC-A.10-1 notes them], so this spec no longer orders them behind `autoActive` — the resolution order is dropped, and the shipped helper's fallback stays a single pending branch under LC-A.10-1; a control with neither marker yields `None` | [D §Jalousie 3732-3733 + O LC-A.10-1 + S] |
| end-position adjustment | `adjustingEndPos` | bitmask; the whole `setAdjustingEndPos` / `endPosAdjustment` dance is expert-mode and out of modelled scope | [D §Jalousie 3761-3765, 3804-3832; scope: WP-R §5.6] |
| device state | `deviceState` (11.3+) | 0 no device, 1 offline, 2 online | [D §Jalousie 3748-3750] |
| info text | `infoText` (9.0+) | project text — redaction material | [D §Jalousie 3743-3746] |

Commands (action segments):

| Command | Meaning | Source |
|---|---|---|
| `up` / `UpOff`, `down` / `DownOff` | direction until a stop-word, `UpOff` stops up-motion, `DownOff` stops down-motion | [D §Jalousie 3761-3779] |
| `FullUp` / `FullDown` | full travel | [D §Jalousie 3779-3783] |
| `stop` | immediate stop, stays put | [D §Jalousie 3800-3802] |
| `shade` | one-shot shading position | [D §Jalousie 3783-3785] |
| `auto` / `NoAuto` | enable / disable the sun automation | [D §Jalousie 3785-3790] |
| `manualPosition/{0-100}` | target position, 0 open … 100 closed | [D §Jalousie 3789-3793] |
| `manualLamelle/{0-100}` | slat target, 0 horizontal … 100 vertical | [D §Jalousie 3794-3797] |
| `manualPosBlind/{p}/{l}` | both at once | [D §Jalousie 3798-3799] |

`manualLamelle` carries a **jitter**: a command whose value equals the
current slat position is reported to be ignored, so the builder adds a
sub-percent delta (default **0.005**, accepted range 0 … 0.009, wire
formatted with three decimals, e.g. `manualLamelle/70.005`); pass `0`
for the bare command [I — **LC-A.10-1**: the ignore-equal behaviour and
the safe delta bound are unconfirmed on hardware; the constant is one
line].

Device-class mapping `cover_kind(animation, gate=…)`: the Jalousie
`details.animation` table (0 Blinds, 1 Shutters, 2 Curtain both sides,
3 Not supported, 4 Curtain left, 5 Curtain right) and the Gate table
(0 Garage Door, 1/2 single gate left/right, 3 both sides, 4/5 folding
left/right) differ [D §Jalousie 3694-3701; D §Gate 2834-2840]; unknown
values decode to *no class*, never a guess [S].

### The animation values the document does not name — 6 above all

The Jalousie table has six entries and stops: `0 = Blinds`,
`1 = Shutters`, `2 = Curtain both sides`, `3 = Not supported`,
`4 = Curtain Left`, `5 = Curtain Right` [D §Jalousie 3694-3701]. *Structure
File* v16 lists the same six, word for word [D v16 §Jalousie 3649-3656].
**Neither export contains a `6`, and neither export contains the word
"awning" at all** — not for a Jalousie, not for any other cover type
[D absence: whole-document search of both text exports]. The integration
review asked for a page reference for "animation 6 = awning" (the request
is recorded in `docs/rework/reports/WP-F.12.md`); there is none, so this
spec takes the other branch of that choice and states the status
positively:

* **6 is unsupported by this library.** `cover_kind(6)` → `None`, exactly
  like every other value the table does not name (7, `"1x"`, 2.5, a
  boolean, a missing key) [S — the rule above]. The Jalousie branch is the
  only place slats exist, and the document restricts them to one entry:
  `shadePosition` is "important only for animation 0 = blinds" [D
  §Jalousie 3717-3719], which is as close as the document comes to
  discussing a seventh animation.
* The merged library's `6 → awning` is *another client's* mapping [X], and
  that client also reads **3** as a shutter where the document prints "Not
  supported" [X]. A device class copied from a foreign table is a guess,
  and a guess here decides what entity a user is offered for a drive
  nobody has identified: **both** entries are retired, and 3 is no class
  either (the document's own word for it is "Not supported") [D §Jalousie
  3699 + S].
* `CoverKind.AWNING` consequently has **no producer** in this family — the
  Gate table yields garage, gate and door classes only [D §Gate
  2834-2840]. Removing the enum member is the shading lane's public-API
  call with the owner, not a spec decision; what is decided here is that
  no animation value may be invented to reach it [S].
* The **control is not lost.** A Jalousie reporting animation 6 keeps its
  type, its states and its documented commands (this file §Jalousie); what
  it does not get is a device class, so a consumer renders it with whatever
  generic shape it already uses for `cover_kind(...) is None` and reports
  *unknown*. That answers the review's "keep the old device class" request
  (recorded in `docs/rework/reports/WP-F.12.md`) from the spec side: the
  pre-rewrite integration kept the class; this spec yields no class. That
  sentence lives in the integration's repository; nothing here implements
  its removal [P].
* **LC-F.12-2** is the open question: does any real project report
  `animation` 6 (or 3) on a Jalousie, and what device sits behind it? A
  capture or a document page that names 6 promotes it into the table — one
  table row plus vectors — and until then it decodes to no class [I —
  `cover_kind`'s Jalousie table is the single flip point].
* Vectors: `ctl-sh-016` (the six documented values plus the unknowns) and
  `ctl-sh-017`/`ctl-sh-018` (the two retired guesses, each with the merged value in
  `current`).

## Window

States `position` (0 closed … 1 open), `direction` (−1 closing, 0 idle,
1 opening), `targetPosition` (11.3+), `lockedReason` (project text),
`type` (15.3+, 0-5 tilt/slide variants) [D §Window 6151-6180].
Commands: `fullopen`, `fullclose`, `moveToPosition/{0-100}`
(0 = closed, 100 = open), `slightlyOpen`, jog pairs `open/on` / `open/off`
and `close/on` / `close/off` [D §Window 6182-6196], and `stop` — "Stop
movement", documented since 11.3 [D §Window 6197-6199]. `stop` is sent
unconditionally by this library; one field report says some chain drives
*reopen* on stop — whether every drive halts rather than reverses is
unverified [I — **LC-A.10-2**].

## Gate

States `position` (1 = open, 0 = closed), `active` (−1 closing, 0 idle,
1 opening), `preventOpen`, `preventClose` [D §Gate 2842-2852]. Commands:
`open`, `close`, `stop` — **`stop`, not any invented full-stop word** —
`forceOpen` / `forceClose` (V12.1+: stop a moving gate then travel),
`PartiallyOpen` (14.2+), `getState` (16.2+) [D §Gate 2854-2873].

The Gate section documents **no** position command (`moveToPosition` is
Window's) [D absence, §Gate 2854-2873 vs §Window 6189-6192]. The
library nevertheless offers `manualPosition/{0-100}` on a Gate, **without**
the Jalousie inversion (100 = open), because that is the shape reported
working in field traffic [I — **LC-A.10-1**: which word and which base a
Gate accepts is unresolved; `gate_position_command` and
`gate_stop_command` are the flip points]. The streamed side is
documented: 1 = open [D §Gate 2842].

## WindowMonitor

Details `windows`: array of `{name, room, installPlace, uuid}`; the array
index is the position of that contact's value in `windowStates`
[D §WindowMonitor 6211-6226]. State `windowStates`: one integer per
contact, comma-separated, a **bitmask**: `0`/none = unknown or sensor
offline, `1` closed, `2` tilted, `4` open, `8` locked, `16` unlocked
[D §WindowMonitor 6227-6240]; counters `numOpen`, `numClosed`,
`numTilted`, `numOffline`, `numLocked`, `numUnlocked`, where a
two-state contact counts into the "worst" counter [D §WindowMonitor
6241-6248].

Decoding rules: position = the open/tilted bits win over the lock bits
(4 → open, 2 → tilted, else closed) [D bit table]; lock info is present
only when bit 8 or 16 is set; a bare 8 or 16 (locked/unlocked without a
position bit) reads as a *closed* lockable door — one reporter's
observation, unconfirmed [I — **LC-A.10-3**: any other code table
observed in the field replaces this one, in a single decoder]; an
unreadable code decodes to unknown, never a guessed position [S].

## Central shading objects

`CentralJalousie`, `CentralGate`, `CentralWindow` are model-only:
members come from `details.controls` (`{uuid, id}` refs, junk entries
skipped) [D §Central Objects 1744-1747]; the documented central command
words exist [D §Central Objects 1764-1782] but dispatching through a
central is out of modelled scope — consumers drive the members (WP-R §5.6
+ the integration's cover design) [S].

## Improvements (WP-R §5)

* **§5.1 truthiness sweep — shading:** `position` 0.0 on a Jalousie is
  fully *open*, on a Window/Gate it is fully *closed* — a falsy position
  is never "no position" and its meaning is per type; `active` −1 (Gate
  closing) is meaningful and must not survive a truthiness test; `0 %`
  open on the command side is a real request — `manualPosition/100`
  (closed) is built, never skipped; `shadePosition` 0 (horizontal) is a
  value; `numOpen` 0 is a fact, absent counters are unknown; `direction`
  0 = idle, missing = unknown [S].
* **Explicit zero:** a cover command for 0 % open is sent (closed is a
  command, not the absence of one) — the same rule family as N7 [S].
* **§5.3 pins:** the animation→class tables (both variants, and 6 → *no
  class*), the
  WindowMonitor bit table, and the single inversion functions are
  capability tables — generate or pin; this file quotes the document line
  ranges so a doc test can check both directions.
* **Frozen public names:** `Jalousie`, `Window`, `Gate`, `WindowMonitor`,
  `CoverKind`, `MotionDirection`, `JalousieAutoMode`, helpers
  `jalousie_open_percent`, `jalousie_position_command`,
  `jalousie_auto_command`, `lamelle_command`, `gate_position_command`,
  `gate_stop_command`, `window_position`, `parse_window_states`,
  `cover_kind`.
* **Open flips:** LC-A.10-1 (Gate stop word, Gate position base, lamelle
  jitter), LC-A.10-2 (Window stop mid-travel), LC-A.10-3 (contact code
  table), LC-F.12-2 (does any project report Jalousie animation 6 or 3,
  and behind what device).
