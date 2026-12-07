# Audio control — behaviour spec

Family: `AudioZoneV2` (Music Server Zone Gen. 2). Shared rules:
[README](README.md). Anchor: v17 §Music Server Zone Gen. 2 1528-1675.
The first-generation zone type is out of scope: the library models the
documented Gen. 2 surface only, and the Audioserver's own API is a
separate listener, not a control family [D].

## Fiction this family must not re-add

The following commands and states appear in **no** structure file section
[D absence, §Music Server Zone Gen. 2 full command list 1649-1675] and
the library must not model them [S — the §5.3 negative pins; this
repository claims no hardware re-run of each word: an external project's
check list is not a citable source here, and a future challenge opens an
`LC-G.14-*` entry instead]:

* commands `on`, `off`, `mute`, `mute/1`, `source`, `source/{n}`;
* states `active`, `mute`, `source`, `sourceList`, `favouriteList`,
  `metadata`.

Consequences that bind consumers: power is *read* (`power` state) and
*changed as a side effect* — `play` turns the client on if needed [D
1662-1663] — there is no power write; "stop" is `pause`; the selected
source cannot be listed or set from the Miniserver; track metadata never
arrives on the Miniserver push stream at all (it belongs to the
Audioserver API) [D + O]. A client that "worked" against one of these
words was talking to nothing: an unknown command still answers `Code 200`
with `"0"` [O, contract].

## States

| Role | Wire key | Decoding | Source |
|---|---|---|---|
| server connection | `serverState` | −5 server rebooting, −2 not reachable, −1 unknown, 0 offline, 1 initializing, 2 online; values outside the table are kept raw and read as "not online" | [D 1602-1609] |
| client connection | `clientState` | −5 rebooting, −4 updating, −2 not reachable, 0 offline, 1 initializing, 2 online | [D 1615-1621] |
| play state | `playState` | −1 unknown, 0 stopped, 1 paused, 2 playing; anything unrecognised (including a boolean payload [S, README rule 2]) decodes as *unknown*, never as a crash and never as *stopped* | [D 1610-1614] |
| power | `power` | whether the client power is active — read-only | [D 1622-1623] |
| volume step | `volumeStep` | size of one `volUp`/`volDown` step — the number button-control UIs must show | [D 1624-1625] |
| volumes | `volume`, `defaultVolume`, `alarmVolume`, `bellVolume`, `buzzerVolume`, `ttsVolume`, `maxVolume` (V16.1+) | numbers; a 0 volume is a real value (§README rule 1) | [D 1626-1639] |
| presence simulation window | `presenceFrom`, `presenceTo` | start/end times of the simulation | [D 1640-1643] |
| reset input | `isLocked` | status of the Reset input | [D 1644-1645] |
| bluetooth parameter | `bluetooth` (V15.0+) | on/off info — **check it before writing**: the `bluetooth/{n}` command errors when the parameter is controlled by logic [D 1646-1648, 1665-1669] |

Details: `server` (Music Server uuid), `playerid` (zone id within that
server — id 0 is legitimate), `clientType` (0 physically connected, 1
UPNP), `validOutputs` (false = no audio output wired, the zone cannot
make sound), `groupObjects`/`groupName`/`playerGroup` (group membership,
V15.0+), `speakerConfig` [D 1530-1593]. `volumeModes` and `presence` are
below.

## Connection combination

`available` means **both** `serverState == 2` and `clientState == 2`
[D tables; whether the app accepts playback with only one of them online
is undocumented — [I], **LC-A.12-4**, one property is the flip point]. A
missing or non-numeric pushed value decodes connection-state-wise as
*unknown*: `−1` for the server, the offline-most `−2` for the client —
never a crash on a stream gap [S, policy]. `serverState == −5` /
`clientState == −5` are *rebooting*, `clientState == −4` is *updating*:
distinct waiting states a UI may show, distinct from offline [D].

## Volume modes [D 1561-1568, since 12.2]

`details.volumeModes` is a "bitmask of all used Volumemodes" whose
documented members are the *values* 0 Audioserver, 1 External Absolute
Value, 2 External up/down pulses; the reading that pins this spec is
**one bit per mode** (bit 0 = mode 0, bit 1 = mode 1, bit 2 = mode 2)
[I, **LC-A.12-4** — the document lists values under a bitmask without
spelling out the mapping; a named constant per mode is the flip point].

The rule attached to mode 2 is normative [D 1563-1567]: for a zone whose
used volume mode is External up/down pulses, *"volup/voldown commands are
to be sent instead of absolute values or volume step changes"*. So: a
zone with bit 2 set **and** bit 1 clear must be driven with `volUp` /
`volDown` only — sending `volume/{v}` to it is the fault that motivated
the sentence; a mask without bit 2 (including 0) accepts `volume/{v}`
[I, **LC-A.12-4** — same entry as the mask reading above]. The step
words themselves are documented
unconditionally, so the choice *which word to send* does not depend on
the mask today; the mask decides *whether the absolute word may be sent
at all* [D 1650-1652].

## Commands

Names are the shipped ones — the module-level builders, the three
constants and the `AudioZoneV2` methods of the interface snapshot
(`docs/provenance/interface/aioloxone/controls/media.pyi`); there is no
other name set [S].

| Builder / constant | Action segment | Notes | Source |
|---|---|---|---|
| `PLAY` (constant) | `play` | also turns the client on if needed | [D 1662-1663] |
| `PAUSE` (constant) | `pause` | the document spells `Pause`; command words are case-insensitive on the wire [O, skill case rule], the shipped word is lower-case | [D 1664] |
| `previous_command()` | `prev` | the zone method is `previous()` | [D 1658-1659] |
| `next_command()` | `next` | the zone method is `next_track()` | [D 1660-1661] |
| `volume_command(value)` | `volume/{v}` | only when the volume-mode rule above permits it | [D 1652] |
| `volume_step_command(*, up, volume_modes)` | `volUp` / `volDown` | the fallback every zone accepts; consults the volume-mode rule inside | [D 1650-1651] |
| `tts_command(text, volume=None)` | `tts/{text}[/{volume}]` | the text is a URL path segment: percent-encode every character outside the RFC 3986 unreserved set (UTF-8, space → `%20`) so a `/` inside the text cannot split the path. The builder's output is the **final** escaped segment (README §Command construction); this escaper differs deliberately from the TextInput one, each with its own reading and live check ([inputs.md] §TextInput, **LC-A.9-5** vs here, **LC-A.12-4**) — [I], **LC-A.12-4**, the encoding helper is the flip point | [D 1653-1656 + I] |
| `favourite_command(favourite_id)` | `playZoneFav/{id}` | zone favourite, the list itself is project data not a state | [D 1657] |
| `bluetooth_command(*, enabled)` | `bluetooth/1` / `bluetooth/0` | V15.0+; errors when the parameter is set by logic — check `bluetooth` first | [D 1665-1669] |
| `RESET_BLUETOOTH_PAIRINGS` (constant) | `resetbluetoothpairings` | V15.0+; wipes pairings — UI confirmation is the consumer's job [S] | [D 1670-1672] |
| `presence_command(*, enabled)` | `presence/on` / `presence/off` | enable/disable the presence feature on this zone | [D 1673-1674] |

**Range classes (README §Arguments out of range):** `volume/{v}` takes a
**continuous scale** — clamp to the block's 0–100 domain before
formatting; the volume-step, bluetooth and presence words carry no
numeric argument. `playZoneFav/{id}` takes a **positive whole id**: which
ids exist is project data with no state to validate against, so the
library checks the shape only and refuses zero, a fraction, a boolean,
`nan`, an infinity and a non-number with `argument_out_of_range` — the
wire never carries `playZoneFav/nan`, `playZoneFav/0.5` or
`playZoneFav/True` [D 1657 names the command and leaves the starting
id unspecified; the floor of 1 is this library's policy, P — finding
P.11b-3].

## Presence permission [D 1595-1601, since V15.3]

`details.presence` is a bitmask: *"Presence on the control is allowed
when both bits are active"* — bit 0 (DisP input) **and** bit 1 (App
setting). Both set → allowed; one bit → **not** allowed; the documented
bit order read as bits is [I], **LC-A.12-4**. A consumer must not offer
`presence/on` when the permission says no.

## Improvements (WP-R §5)

* **§5.1 truthiness sweep — audio:** `playState` 0 is *stopped*, a fact,
  not "no state"; `volume` 0 is a real mute-level value; `bluetooth` 0
  and `power` 0 are facts; `playerid` 0 and favourite id 0 are
  legitimate ids; a `volumeModes` mask of 0 means "no bit observed", not
  "pulses" — absolute volume stays allowed [I, same open mask-reading
  question as **LC-A.12-4**]; `presence` masks 1 or 2 are
  *denied*, only both-bit masks — 3, or 7 when the used-on-block bit is set
  too — are allowed [D]; `clientState`/`serverState` negatives
  are meaningful states, not errors; `validOutputs` false is a wiring
  fact, not an unknown [D + S].
* **§5.3 pins:** the fiction list (no `on`/`off`/`mute`/`source`/
  `metadata` — negative pins that no command table may reintroduce), the
  two connection-state tables, the PlayState table, the
  pulse-mode-mandates-steps rule, the both-bits presence rule and the
  percent-encoding example belong in tests the docs cannot drift from
  [D + O].
* **Frozen public names** (N6): `AudioZoneV2`, `PlayState`,
  `ZoneAvailability`, `accepts_absolute_volume`, `volume_command`,
  `volume_step_command`, `tts_command`, `favourite_command`,
  `bluetooth_command`, `presence_command`, `previous_command`,
  `next_command`, `PLAY`, `PAUSE`, `RESET_BLUETOOTH_PAIRINGS`.
* **Open flip:** LC-A.12-4 carries four one-line questions for this
  family — volume-mode bit mapping, absolute-volume acceptance with a
  mixed/empty mask, tts encoding accepted by firmware, presence bit
  order, and whether one connection state alone is "available".
