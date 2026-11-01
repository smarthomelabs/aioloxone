# Intercom controls: Intercom, IntercomV2, secured details

Source of truth: Loxone *Structure File* v17 (line numbers below) [D], the
PyLoxone fork at `d266d8e` [X] and homebridge-loxone-proxy [X]. Every
uncaptured wire shape is [I] behind a named helper with a `LIVE-CHECKS.md`
entry — all of them ride on LC-A.10-6 until a volunteer project with an
intercom reports back. Module: `aioloxone.controls.intercom`.

## States

| Control | State | Decoding | Evidence |
|---|---|---|---|
| both | `bell` | `bell_active`: `0` idle, `1` ringing; threshold ≥ 0.5 is [I, X fork `event.py:45`] — a *rising edge* is a ring, edge detection is B.16's | [D SF 3496-3497, 3577] |
| Intercom | `lastBellEvents` | `parse_last_bell_events` → raw `YYYYMMDDHHMMSS` strings, oldest first — [I], rests on the document's ascending example alone (LC-A.10-6); malformed members dropped. No timezone is documented [D SF 3510-3513], so no conversion is guessed | [D, I] |
| Intercom | `lastBellTimestamp` | raw value; the instant of the last unanswered ring (fw 12.2.9.14) | [D SF 3505-3511] |
| IntercomV2 | `address` | the device's resolved IP (`address_state_uuid` to subscribe) | [D SF 3574-3576] |
| IntercomV2 | `answers` | `IntercomV2.answers` — documented under States, seen under `details` in real files [O fork]; JSON-string form accepted; a state-uuid-only entry gives `()` | [D SF 3584, O] |
| IntercomV2 | `muted` | `IntercomV2.muted` (the Qb output) | [D SF 3586-3587] |
| IntercomV2 | `deviceState` | `IntercomDeviceState` 0-3; unknown codes → `UNKNOWN` | [D SF 3596-3601] |
| Intercom | `details.lastBellEventImages` | `stores_bell_images` gates `camimage/{uuidAction}/{timestamp}` (fw 8.3) | [D SF 3453-3456] |

`details.serialNo` (v2) is a device serial [D SF 3543]: redact before
logging; the class deliberately offers no accessor.

## Commands (plain action strings until B.5)

| Helper | Command | Evidence |
|---|---|---|
| `answer_command()` | `answer` — deactivate the bell | [D SF 3519-3520, 3603-3604] |
| `IntercomV2.mute_command(muted=…)` | `mute/1` / `mute/0` | [D SF 3609-3610] |
| `IntercomV2.play_answer_command(i)` | `playTts/{i}` | [D SF 3606-3608] |
| `IntercomOutput.pulse_command` | `pulse` — the door-strike lesson: a switch holding `on` kept the strike energised (fork #466); `pulse` since 8.0 | [D SF 3526] |

## Outputs

`Intercom.outputs` / `IntercomV2.outputs` return `IntercomOutput` records
(`uuid_action`, `name`, `active_state_uuid`) for the `Pushbutton`
sub-controls — 0-3 on v1, more on v2 [D SF 3524-3526, 3629-3630] — matched
on the wire `type` field so they resolve before the A.9 `Pushbutton` class
lands.

## Secured details — credentials

`secured_details_request(uuid)` builds `jdev/sps/io/{uuid}/securedDetails`
[D SF 3461, R4 §2.6]; A.6 sends it on the encrypted path (the owner's
contract review keeps `secured_details(uuid)` a session operation — no
second API here). The fork's v1 resolution chain (device uuid →
`jdev/sps/ios/{uuid}/alarm` → session → `securedDetails`) means the uuid to
request with can come from the alarm-session list, not the structure file
[X `miniserver.py`]; B.22 owns walking that chain.

`parse_secured_details` parses the reply into `SecuredDetails`:
`stream_url`, `alert_image`, `sip_host`, and the credentials behind
`credential("video"|"audio")` only — never in `repr`/`str` (a test greps
formatted forms for sentinel values, AGENTS.md rule 2). The exact wire
envelope is uncaptured [I]: a payload with a top-level `streamUrl` and no
`videoInfo` is read as the video info — the parser's single guess, behind
this named helper (LC-A.10-6).

`resolve_stream_url(StreamAddressParts(...))` replaces the documented
placeholders [D SF 3470-3479]: `cloudDNS` → resolved Miniserver IP,
`remoteConnect` → `{host}:{port}` from Remote Connect (A.6/A.15 own that
lookup; this is pure text). The v2 stream path
`http://{address}/mjpg/video.mjpg` (`stream_url_from_address`) is
homebridge-loxone-proxy knowledge [X, verification debt 6], not a
structure-file fact — LC-A.10-6.
