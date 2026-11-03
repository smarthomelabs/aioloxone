# Intercom controls — behaviour spec

Families: `Intercom`, `IntercomV2`, the `IntercomOutput` view, and the
secured-details read. Shared rules: [README](README.md). Anchors: v17
§Intercom 3439-3529, §IntercomV2 3531-3631, §Secured Details 929-947.

All uncaptured wire shapes here ride on **LC-A.10-6** (a volunteer
project with an intercom is needed); nothing else in this file is guesswork.

## States

| Control | Role | Wire key | Decoding | Source |
|---|---|---|---|---|
| both | ringing | `bell` | `0` idle, `1` ringing; the predicate treats a value ≥ 0.5 as ringing (values other than 0/1 have never been observed — flip point is the one threshold constant) [I — LC-A.10-6] | [D §Intercom 3496-3497, §IntercomV2 3577] |
| Intercom | missed rings | `lastBellEvents` | text of `YYYYMMDDHHMMSS` stamps separated by `|`; parse preserves the raw order; malformed members are dropped; an unusable payload yields the empty list. "Oldest first" rests on the document's ascending example alone [I — LC-A.10-6]; no timezone is documented, so **no conversion is guessed** — raw strings stay authoritative [D §Intercom 3510-3513] | [D + I] |
| Intercom | ring instant | `lastBellTimestamp` | raw `YYYYMMDDHHMMSS` stamp of when the (unanswered) ringing started (fw 12.2.9.14+) | [D §Intercom 3505-3511] |
| Intercom | bell images | `details.lastBellEventImages` (8.3+) | true → recorded images are fetchable at `camimage/{uuidAction}/{timestamp}` | [D §Intercom 3453-3456, 3513-3515] |
| IntercomV2 | address | `address` | the device's resolved IP — a personal address: redaction material | [D §IntercomV2 3574-3576] |
| IntercomV2 | answer texts | `answers` | documented as a state; real files have also carried it under `details`, and as a JSON-string or a uuid-only entry — accept all shapes; a uuid-only entry yields no texts | [D §IntercomV2 3584 + O field-shape] |
| IntercomV2 | muted | `muted` | digital (the Qb output) | [D §IntercomV2 3586-3587] |
| IntercomV2 | device state | `deviceState` | 0 unknown, 1 ok, 2 rebooting, 3 initializing; unknown codes → `unknown`, never a guess | [D §IntercomV2 3596-3601] |

`details.serialNo` (IntercomV2) is a device serial — redaction material
[D §IntercomV2 3543]; the class exposes no accessor for it [S].

A *ring* is a rising edge of `bell`; edge detection is the consumer's
job, the library decodes the value [S].

## Outputs

Both intercoms own `Pushbutton` sub-controls — ids 0-3 on v1, 0-N on v2
[D §Intercom 3524-3526, §IntercomV2 3630]. The outputs view returns
`(uuid_action, name, active_state_uuid)` records matched on the wire
`type` field, so they resolve without waiting for any other control
class to load [S]. The door-strike rule: drive an output with **`pulse`**
— a held `on` keeps the strike energised (field-learned, never
re-tested here), and
`pulse` is handled by the outputs since 8.0 [D §Intercom 3526 + O].

## Commands

| Action segment | Meaning | Source |
|---|---|---|
| `answer` | deactivate the bell | [D §Intercom 3519-3520, §IntercomV2 3603-3604] |
| `mute/1` / `mute/0` | mute / unmute the control block (v2) | [D §IntercomV2 3609-3610] |
| `playTts/{idx}` | play answer text number idx (v2) | [D §IntercomV2 3606-3608] |
| `pulse` (on an output's own address) | door strike | [D §Intercom 3526] |

`setAnswers/...`, the video-settings commands and `getnumberbellimages`
exist [D §IntercomV2 3611-3628] and are out of modelled scope [S, WP-R §5.6].

## Secured details — the credential read

`jdev/sps/io/{uuid}/securedDetails` is the documented read for a control
whose `securedDetails` flag is set [D §Secured Details 929-935]; the
transport sends it on the encrypted/authenticated path and the session
operation `secured_details(uuid)` owns it (`docs/contract.md` decision 1)
[S]. The builder here only produces the action word.

Reply shape (v1 intercom): `videoInfo` carries `streamUrl` (possibly with
placeholders), optional `alertImage`, `user`, `pass`; `audioInfo` carries
`host`, optional `user`, `pass` [D §Intercom 3461-3486]. The parser keeps
`stream_url`, `alert_image`, `sip_host` and the credentials behind one
`credential("video" | "audio")` accessor; credentials never appear in
`repr`/`str`, logs or any serialised payload [D §Secured Details + S,
AGENTS rule 2]. The exact wire *envelope* has never been captured here:
the parser's single documented guess is "a payload with a top-level
`streamUrl` and no video-info wrapper *is* the video info" [I —
**LC-A.10-6**: a capture either confirms the wrapper or deletes the
guess].

Stream URL placeholders are replaced textually [D §Intercom 3470-3479]:
`cloudDNS` → the resolved Miniserver IP; `remoteConnect` →
`https://{adoptedip}.{snr}.dyndns.loxonecloud.com:{port}` form — host and
port from the Remote Connect lookup, which the transport owns; https is
mandatory in that form. The v2 direct path `http://{address}/mjpg/video.mjpg`
is another client's knowledge, not a structure-file fact [X — **LC-A.10-6**
asks a volunteer to confirm it]; it lives behind its own named builder so
a confirmed negative deletes one constant.

A secured control's *commands* need the visualisation password on the
wire: `isSecured` routes them through the secured path (auth §6) — the
rule is README §Secured controls, named here once so the intercom reader
sees it: **the builder output is identical, only the route differs** [D
§Controls mandatory fields 497-498].

## Improvements (WP-R §5)

* **§5.1 truthiness sweep — intercom:** `bell` 0 is a real "idle" state —
  a falsy bell must clear the ringing view, not keep it; `muted` 0 is
  "not muted"; an empty `answers` list is "no answer texts", not unknown;
  `deviceState` 0 is *unknown* by documentation — zero here is genuinely
  the unknown code, so decode by table, never by truthiness;
  `lastBellEvents` `""` = nothing missed (empty list), unreadable payload
  = the same empty list by the drop-malformed rule (recorded decision)
  while the *state being absent* is unknown [S].
* **§5.3 pins:** the deviceState table, placeholder names, and the
  credential field list are capability data; the "credentials never in a
  formatted form" check is a sentinel grep over `repr`/`str` outputs, in
  CI, not a comment [S].
* **Frozen public names:** `Intercom`, `IntercomV2`, `IntercomOutput`,
  `IntercomDeviceState`, `SecuredDetails`, helpers `bell_active`,
  `parse_last_bell_events`, `parse_secured_details`,
  `secured_details_request`, `resolve_stream_url`,
  `stream_url_from_address`, `answer_command`.
* **Open flips:** LC-A.10-6 (envelope, v2 stream path, stamp order, bell
  threshold).
