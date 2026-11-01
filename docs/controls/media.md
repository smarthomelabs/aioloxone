# Audio zone controls (`aioloxone.controls.media`)

Built by work package A.12. Source of truth: Loxone *Structure File* v17
for `AudioZoneV2` [D] and the fork's live run [X, LIVE-CHECKS #5-#7, #14].
Open questions: `LC-A.12-4`.

## What is not here

The fork's `on`/`off`/`mute`/`unmute`/`source` commands and
`active`/`mute`/`source`/`sourceList`/`favouriteList`/`metadata` states are
fiction [D; R4 §1 item 6]: real Miniservers send and accept neither, and
track metadata lives in the separate Audioserver API (A.14), not on the
Miniserver. None is ported; a negative test pins each name away.

## Commands

Builders return the Loxone action *word* (`str`) for
`aioloxone.contract.Command(uuid, action)`; `AudioZoneV2` methods wrap them
with the control's `uuid_action` [policy, R4 §3.4].

| Method | Action word | Evidence |
|---|---|---|
| `play()` / `pause()` | `play` (turns the client on if needed), `pause` | [D]; the document spells `Pause`, words are case-insensitive [O], the contract fixes lower case |
| `previous()` / `next_track()` | `prev`, `next` | [D] |
| `set_volume(v)` | `volume/{v}` | [D]; check `accepts_absolute_volume(zone.volume_modes)` first |
| `step_volume(up=True)` | `volUp` / `volDown` | [D]; today both words are unconditional — `volume_step_command` carries the mode mask as its flip point [I, LC-A.12-4] |
| `speak(text, volume=None)` | `tts/{text}[/{volume}]` | [D]; the text is percent-encoded as one path segment (UTF-8, `/` included) [I, LC-A.12-4] |
| `play_favourite(id)` | `playZoneFav/{id}` | [D] |
| `bluetooth(enabled=…)` | `bluetooth/1|0` | [D since V15.0]; errors when the parameter is driven by logic — read the `bluetooth` state first [D] |
| `presence(enabled=…)` | `presence/on|off` | [D] |
| `reset_bluetooth_pairings()` | `resetbluetoothpairings` | [D since V15.0] |

## State decoding

- `PlayState.from_value` — `-1` unknown, `0` stopped, `1` paused, `2`
  playing; anything else (including `True`) is `UNKNOWN`, never a crash
  [D, policy].
- `ZoneAvailability` — the `serverState`/`clientState` pair: `-5`
  rebooting, `-4` updating (client only), `-2` not reachable, `-1` unknown,
  `0` offline, `1` initializing, `2` online [D].
  `AudioZoneV2.availability()` decodes missing/garbage values to the
  offline-most state. `available` demands both online — whether the app
  already accepts playback with one online is [I], LC-A.12-4.
- `details.volumeModes` is read as a bitmask over the documented modes
  (`VOLUME_MODE_AUDIO`, `VOLUME_MODE_EXTERNAL_ABSOLUTE`,
  `VOLUME_MODE_EXTERNAL_PULSES`) [D wording, I bit reading — LC-A.12-4];
  a pulse-only zone must be driven with the step words
  (`accepts_absolute_volume` says so).
- `details.presence` (V15.3): allowed only with the DisP-input bit *and*
  the App-Setting bit set [D since V15.3, I bit order — LC-A.12-4].
