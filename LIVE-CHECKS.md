# Live checks

A test can only prove the code does what we *believe* the Miniserver wants.
The entries below are the places where that belief is an assumption, ported
from the PyLoxone fork's `docs/review/LIVE-MINISERVER-CHECKS.md` (commit
`d266d8e`). Ported entries keep their fork number (`F#<n>`); new entries are
`LC-<WP>-<n>` (see `docs/rework/prompts/README.md` §4.5). Ids are never
reused.

Agents draft entries and never run them. The owner (or a volunteer with the
named hardware) runs a check and reports the raw, redacted result; it is
recorded under the entry and the entry moves to **Settled**. Rules: skill
`live-check`.

Before working through the list, enable debug logging in whatever process
drives the check:

```python
import logging
logging.getLogger("aioloxone").setLevel(logging.DEBUG)
```

The read-only way to watch one control's pushed states (labelled from the
structure file, credentials redacted, never sends a command) will be:

```bash
uv run aioloxone watch --uuid <control-uuid>   # arrives with work package A.15
```

## Open

### F#8. Username percent-encoding: UTF-8 vs latin-1 (API-12) — owned by A.4

- **Helper:** `percent_encode_credential` in `legacy/pyloxone_api/connection.py`;
  port target `src/aioloxone/protocol/` (A.4).
- **The doubt:** [I] usernames are percent-encoded UTF-8 first. The
  Miniserver may expect latin-1 percent-encoding. Related upstream #506,
  where the HTTP side had the same class of bug.
- **Observe first (read-only):** log in and watch the auth exchange in the
  debug log; no write needed.
- **Test (owner runs it):** authenticate with a username containing a
  non-ASCII character (e.g. an `ø`) or a `/`, `+` or space.
- **Pass:** authentication succeeds.
- **Fail:** authentication is rejected — flip the encoding in that one
  helper.
- **Why it matters:** users with non-ASCII visualisation usernames cannot set
  up at all, or are told "wrong password" forever.
- **Result:** open

### F#9. Strict header-to-body frame sequencing (API-18) — owned by A.3

- **Helper:** the framing reader (fork: `_do_start_listening` in
  `legacy/pyloxone_api/connection.py`); port target `src/aioloxone/protocol/`
  (A.3) + transport (A.6).
- **The doubt:** [I] framing does not guess from message length: it reads a
  header frame, then reads body frames until `payload_length`. This assumes
  the Miniserver always sends a header frame followed by body frames,
  including for `TEXT_STATES`.
- **Observe first (read-only):** run a subscribed session for a few hours
  across a busy period; watch the debug log for framing errors or unhandled
  messages.
- **Pass:** no framing errors appear and states keep updating.
- **Fail:** interleaved or missing headers show up — the reader must be
  relaxed (or the length field trusted) in one place.
- **Why it matters:** a wrong assumption desynchronises the stream: every
  later frame is misparsed and states go stale or wrong.
- **Result:** open

### F#10. Library-level ping disabled (API-06) — owned by A.7

- **Helper:** the websocket options of the transport (fork:
  `websocket_options` in `legacy/pyloxone_api/connection.py`,
  `ping_interval=None`); port target `src/aioloxone/transport/` (A.6/A.7,
  aiohttp `heartbeat=None`, `autoping=True`).
- **The doubt:** [I] the client relies solely on Loxone's own 30 s keepalive
  as the liveness signal. If the server or an intermediary drops idle
  sockets, connections may die quietly.
- **Observe first (read-only):** leave a connected session overnight,
  ideally through a period of no activity.
- **Pass:** no unexplained reconnects.
- **Fail:** quiet drops — set an explicit ping/heartbeat interval above
  30 s rather than re-enabling a 20 s default.
- **Why it matters:** silent death means stale entities until the watchdog
  notices; the watchdog policy itself is what this check pins.
- **Result:** open

### F#11. Cloud DNS redirect keeps the scheme (API-11) — owned by A.6

- **Helper:** the bootstrap URL resolution in `src/aioloxone/transport/`
  (A.6); fork behaviour inside `legacy/pyloxone_api/`.
- **The doubt:** [I] when using `https://dns.loxonecloud.com/<serial>`, the
  redirect must keep the original scheme. The old bug was `wss://` being
  used against a plain-HTTP endpoint.
- **Test (owner runs it):** only if you use the Loxone DNS service:
  configure it, confirm setup completes and the websocket connects.
- **Pass:** connects with the scheme preserved.
- **Fail:** a scheme mismatch on the redirect — fix the URL resolution in
  one helper.
- **Why it matters:** remote-connect users cannot set up at all.
- **Result:** open

### F#12. `killtoken` form for JWT tokens (API-17) — owned by A.4

- **Helper:** token kill in the auth/token state machine (fork usage in
  `legacy/pyloxone_api/connection.py`); port target
  `src/aioloxone/protocol/` + transport (A.4, A.7).
- **The doubt:** [I] a token is killed on entry removal using the legacy
  32-char form. Whether it also cancels SHA256 JSON-web tokens (JWT) is
  unconfirmed — the Miniserver answers `Code 200` either way, which proves
  nothing.
- **Test (owner runs it):** remove the integration (or run the kill against
  a dedicated test token the owner created), then open the Miniserver's
  token list in Loxone Config.
- **Pass:** the token is gone from the list.
- **Fail:** the token survives — A.4 must add the JWT-aware kill form.
- **Why it matters:** abandoned tokens accumulate on the Miniserver and each
  one is a credential that keeps working.
- **Result:** open

### F#20. LoxLIVE broadcast discovery (WP-6.9, CORE-19) — owned by A.15

- **Helper:** `parse_discovery_response` in
  `legacy/pyloxone_api/discover.py` (the wire regex, unchanged from the
  vendored original); port target `src/aioloxone/cli/` discovery (A.15).
- **The doubts:** [X] (1) whether a *current* Miniserver's UDP 7070 reply
  still matches the vendored format `^LoxLIVE:<version> <ip>:<port> (Mac …)`,
  including the space after the port; (2) whether the broadcast reaches the
  Miniserver from typical Docker bridge / macvlan / VLAN deployments; (3)
  whether the port in the reply header is always the actual HTTP service
  port.
- **Observe first (read-only):** capture the 7070/7071 exchange passively
  from the client host.
- **Test (owner runs it):** on the same LAN, run the discovery probe with
  one Miniserver, then with two Miniservers (or a Wi-Fi isolation profile).
- **Pass:** a real address and port are reported; on a broadcast-free LAN
  the probe comes back empty within ~2 s and remains best-effort.
- **Fail/adjust:** reply format differs → fix `parse_discovery_response`
  (one place); UDP blocked → deployment property, probe stays silent;
  header port turns out to be the discovery port → stop taking the port
  from the reply.
- **Why it matters:** discovery prefills the setup form; a wrong prefill or
  a noisy probe is the first impression of the project.
- **Result:** open

### LC-A.2-1. Does a firmware 17 Miniserver ever send 477 "invalid token"? — owned by A.4

- **Helper:** `LoxoneTokenError` in `src/aioloxone/errors.py`; the decision
  to treat 477 like 401 lands in the token state machine (port target
  `src/aioloxone/protocol/`, A.4).
- **The doubt:** [X] lxcommunicator handles code 477 as "invalid token"
  and reauthenticates with the password. Whether a fw 17 Miniserver ever
  actually sends 477 is unobserved; if it does not, that branch is dead
  and token expiry announces itself differently (401? `Code 403`? a close
  code?).
- **Observe first (read-only):** enable debug logging on a tokenised
  session and let the token age out (permission 2 tokens last hours);
  watch the log across the failed use of the stale token. No command is
  sent that the library would not send anyway.
- **Test (owner runs it):** let a stored-token session run until the token
  has expired, then reconnect; record the numeric reply or close code the
  Miniserver returns for the stale token (redacted log excerpt).
- **Pass:** 477 appears, or the session refreshes cleanly before expiry
  and the stale-token path never fires.
- **Fail:** a different code appears — A.4 maps *that* code to
  `LoxoneTokenError` in the one place the token state machine branches.
- **Why it matters:** the reauth flow branches on this signal; the wrong
  one means either a reauth loop or a dead token that is never replaced.
- **Result:** open

### F#21. NfcCodeTouch `codeDate` format and auth-event trigger (WP-6.10, PS-27) — owned by A.10/B.11

- **Helpers:** `credential_state_uuids` / `redact_value` in
  `src/aioloxone/structure/index.py` (the credential part, ported here by
  A.8); the `nfc_code_date` parse and the auth-event trigger live in the
  `NfcCodeTouch` control (port target `src/aioloxone/controls/security.py`,
  A.10) and the integration's event entity (B.16).
- **The doubts:** (1) [I] nothing documents the wire format of the
  reader's `codeDate` state — the fork assumed a Loxone-epoch millisecond
  counter or a UTC `YYYY-MM-DD HH:MM:SS`/ISO string; (2) [I] "an
  authentication happened" inferred from a *change* of `codeDate` cannot
  distinguish the initial state push after (re)connecting; (3) [I] the
  `events` text may echo the typed code (that is why it is in the
  credential rule) — never observed unredacted.
- **Observe first (read-only):** with debug logging on, authenticate at
  the reader and watch the raw `codeDate`/`events` stream (values
  redacted unless the owner opts in locally), once right after connecting
  and once on a fresh tap.
- **Test (owner runs it):** tap a tag; record the `codeDate` raw value
  shape (epoch-ms / Unix / ISO), whether `events` echoed the code, and
  that one auth signal arrives per authentication.
- **Pass:** the parse yields the authentication instant and exactly one
  event per auth; `lastcode`/`lasttag`/`events` values never appear in a
  log line, event payload or diagnostic.
- **Fail:** a different date form → fix the one `nfc_code_date` helper
  (A.10); if `lastid`/`events` is the reliable marker, change the trigger
  there; if a credential value leaks anywhere, fix `CREDENTIAL_STATE_RULES`
  or the applier, not the callers.
- **Confirmed meanwhile:** `lastcode`/`lasttag` are treated as
  credentials and are not published as state, attribute or event payload
  (PS-27 rule, fork `tests/test_wp610_nfc_lightscene.py`); this repo
  enforces the rule in `tests/structure/test_index.py`.
- **Result:** open (partly confirmed — the credential half holds, the
  date format does not)

### F#28. Control locks (`jLocked`) — owned by A.8

- **Helper:** `parse_lock` / `is_writable` in
  `src/aioloxone/structure/locks.py`; the refusal built on them raises
  `LoxoneLockedError` before sending (`errors.py`, verification debt 13).
- **The doubt:** [D] the structure file (v16) describes `jLocked` as a
  text state with JSON `{"locked": 0|1|2, "reason": ...}` (empty = not
  locked) and says locked controls cannot be controlled via API; **no
  locked control has ever been observed live** [D, never observed], and
  the check is applied library-side, not proven wire-side [I].
- **Observe first (read-only):** in the Loxone app lock a switch (long
  press > lock, with a reason) and watch that control's `jLocked` state
  on a subscribed session — confirm the JSON shape and the reason text.
- **Test (owner runs it):** with the control locked, send the command
  through the library *without* the library-side refusal (debug flag or
  one-line experiment) and read the state back; then unlock in the app
  and repeat.
- **Pass:** the locked control ignores/rejects the command and the state
  read-back stays put; after unlocking the same command works;
  `jLocked` arrives as the documented JSON.
- **Fail:** if the Miniserver executes commands on a locked control
  anyway, keep the library-side refusal (it is the product promise) and
  say so here; if `jLocked` carries a different shape, fix `parse_lock`
  (one place) and its table test.
- **Why it matters:** a silent no-op (or a surprising write through a
  lock) is exactly the `Code 200` trap (AGENTS.md rule 7).
- **Result:** open

### LC-A.8-1. Do the `restrictions` read-only bits appear as documented for the integration user? — volunteer wanted

- **Helper:** `Restrictions` in `src/aioloxone/structure/locks.py`;
  consumers decide via `is_writable`.
- **The doubt:** [D] the structure file defines bits 0/4 (referenced
  only) and 1/5 (read-only), split internal/external; the maintainer's
  project has `restrictions: 0` on every control, so the *bits in the
  wild* have never been seen. Whether a control marked read-only for the
  visualisation user shows bit 1 or bit 5 (or only in a user-specific
  structure delivery) is unconfirmed.
- **Observe first (read-only):** on a volunteer project that marks at
  least one block "read only" (or "referenced only") for the user the
  integration logs in as, fetch `data/LoxAPP3.json` and report the raw
  `restrictions` integer of that block (redact names/uuids).
- **Test (owner runs it):** same project through the library:
  `parse_structure(...)` → report `Restrictions.bits` and the derived
  flags for that control.
- **Pass:** the bit matches the Config setting (read-only → bit 1
  internal or bit 5 external) and `is_writable` returns False.
- **Fail:** a different bit carries it — fix the bit map in `Restrictions`
  (one place) and its table test.
- **Why it matters:** the read-only flag is the difference between an
  entity the user can drive and a silent no-op.
- **Result:** open (needs a volunteer project with marked blocks; the
  owner's house has none)

### LC-A.8-2. Sunrise in seconds, sunset in minutes — which is it on the wire? — owned by A.8

- **Helper:** `GlobalStates.sun_times()` in `src/aioloxone/structure/model.py`
  — it hands out the state uuids only; no unit conversion exists yet.
- **The doubt:** [D, inconsistent] the structure-file document says
  `sunrise` is *seconds* since midnight and `sunset` *minutes* since
  midnight — in the same list. One of the two is almost certainly wrong
  (R4 §2.9 flags it; verification debt "sunset units").
- **Observe first (read-only):** subscribe to both state uuids on the
  house Miniserver and compare the two raw values against the sunrise and
  sunset times the Loxone app shows, same day.
- **Test (owner runs it):** read both values once (they update around
  midnight/occasionally) and report the pair plus the app's two times.
- **Pass:** one clear base per state (e.g. both seconds, or exactly as
  documented: sunrise seconds / sunset minutes) — the result becomes the
  docstring of `sun_times()` and a named conversion helper.
- **Fail:** a third base (Unix seconds, Loxone epoch) → convert in that
  one helper.
- **Why it matters:** anyone showing "sunset in 40 minutes" with the
  wrong base is off by a factor of 60.
- **Result:** open

### LC-A.10-1. Gate stop, gate positions and the lamelle jitter delta — owned by A.10 (blocks B.8 on hardware)

- **Helpers:** `gate_stop_command`, `gate_position_command` and
  `lamelle_command` in `src/aioloxone/controls/shading.py`.
- **The doubts:** (1) [X fork F#34, `cover.py:75-101`] a Gate answers
  `stop`, not `FullStop`/`stop`-of-the-Jalousie-table — one reporter's
  gate, never confirmed here; (2) [I] `manualPosition/{0-100}` on a Gate
  counts like the Jalousie *without* the open-percent inversion — the
  Gate section [D SF 2855-2873] documents **no** position command
  (absence; the string comes from the fork [`cover.py:88-101`, X];
  `moveToPosition` is the *Window* command [D SF 6192]);
  (3) [I, fork PC-19] `manualLamelle` deltas are clamped to 0.005 — the
  fork bound the delta at ≤ 0.009 after a slat ran away; the safe bound
  for this library's default 0.005 is unverified on hardware.
- **Observe first (read-only):** drive the gate in the app and watch its
  streamed `position` while it opens and closes (which end is 0?).
- **Test (owner runs it):** through the library send `stop` while the
  gate moves, then `manualPosition/30` (not 50 — a half-open value cannot
  tell the two bases apart), and read `position` back (rule 7 — the
  `Code 200` proves nothing); on a Jalousie with slats send
  `manualLamelle/<current+0.005>` and watch the slats actually move.
- **Pass:** `stop` halts the gate, `manualPosition/30` lands near 30 in
  the streamed base (the Jalousie base would read near 70), and the 0.005
  delta visibly tilts the slats.
- **Fail:** a different stop word or an inverted gate base → fix it in
  `gate_stop_command`/`gate_position_command` (one place each) and their
  table tests; a delta too small to move → raise the clamp constant in
  `lamelle_command`.
- **Why it matters:** B.8 (cover entities) drives these commands on real
  hardware; a wrong stop word leaves a gate moving until its limit switch.
- **Result:** open

### LC-A.10-2. Does a Window need stop, and does stop work mid-move? — owned by A.10

- **Helper:** `window_stop_command` in `src/aioloxone/controls/shading.py`.
- **The doubts:** [X fork F#501/#502] the fork removed the Window stop
  for some drives because the command made chain drives *reopen*
  (stop was answered with the opposite travel on one reporter's window);
  this library returns `stop` unconditionally: the command itself is
  documented [D SF 6198-6199, "Stop movement", since Miniserver 11.3];
  what stays [I] is that it halts, rather than reverses, every drive.
- **Observe first (read-only):** none beyond normal push traffic.
- **Test (owner runs it):** start a window opening and send `stop`
  mid-travel; read `active`/`position` back; repeat on a drive that the
  fork thread named (chain drive).
- **Pass:** the slat/chain halts and stays put.
- **Fail:** travel continues or reverses → hide stop behind a per-drive
  flag in `window_stop_command` (one place) and note the drive type here.
- **Why it matters:** B.8 offers stop on every cover entity; a stop that
  reopens the window is worse than no stop.
- **Result:** open

### LC-A.10-3. WindowMonitor `windowStates` value table — owned by A.10

- **Helpers:** `parse_window_states`, `window_position`,
  `window_unlocked`, `has_lock_info` and `WindowMonitor.contacts` in
  `src/aioloxone/controls/shading.py`.
- **The doubt:** [X fork F#24] the numeric per-contact codes (closed,
  open, tilted, plus lock variants at 8/16) are one reporter's decoded
  table; the structure file [D SF 6201-6246] only says the state mirrors
  the `windows` details list with one value per window.
- **Observe first (read-only):** with a WindowMonitor installed, open,
  tilt and lock one monitored window and watch the pushed
  `windowStates` string.
- **Test (owner runs it):** record the raw string in each physical
  position and compare against `WindowMonitor.contacts`.
- **Pass:** every observed code decodes to the physical position (and
  unknown codes stay `None`, never a guess).
- **Fail:** shifted or wider code table → extend the `BIT_*` table and
  `window_position`/`window_unlocked` in one place; report the observed
  set here.
- **Why it matters:** wrong decoding reports an open window as closed —
  a safety-relevant sensor reading.
- **Result:** open

### LC-A.10-4. NfcCodeTouch history/event payloads — owned by A.10/B.11 (cross-check rides on F#21)

- **Helpers:** `nfc_timestamp`, `unix_timestamp`, `nfc_access_events` and
  `NfcCodeTouch.access_events` in `src/aioloxone/controls/security.py`.
- **The doubts:** [D SF 3855-3861, 3897-3945] the timestamps are Unix
  milliseconds (`codeDate`/`historyDate`) and Unix seconds (`events.ts`)
  — mixed bases in one control; [X fork F#21] the *raw wire format*
  (epoch vs ISO string) was never captured unredacted; [I] the `events`
  JSON-array shape on the wire, and whether exactly one entry arrives
  per authentication.
- **Observe first (read-only):** see F#21 — same reader, same tap; this
  entry additionally records the raw `events` string shape once.
- **Test (owner runs it):** one tap on a known tag and one wrong code;
  report (redacted): `codeDate` raw value, `events` raw string shape,
  whether `nfc_access_events` parsed every entry and
  `NfcAccessEvent.allowed` matched reality.
- **Pass:** both time bases decode to the tap instants; the events array
  parses fully; allowed/denied matches what happened at the door.
- **Fail:** a third format or a different unit → fix `nfc_timestamp` or
  the unit argument in `nfc_access_events` (one place each); never move
  conversion into callers.
- **Why it matters:** F#21's credential half is settled; this closes the
  date half and the history-list shape for B.11's sensor and B.16's
  events.
- **Result:** open (cross-referenced from F#21)

### LC-A.10-5. Tracker `entries` separator and delivery — owned by A.10

- **Helpers:** `tracker_entries` and `Tracker.entries` in
  `src/aioloxone/controls/security.py`.
- **The doubts:** [D SF 5811-5820] entries are pipe-separated with
  `\x14` for newlines inside one entry; [X fork F#17] some firmware
  delivers a JSON *array* string instead — observed by the fork, not
  here; both forms are accepted. [I] whether the separator is
  user-definable in Config (the fork saw a project using `;`).
- **Observe first (read-only):** watch the pushed `entries` value of a
  Tracker with at least one entry.
- **Test (owner runs it):** add an entry via the app and report the raw
  pushed string (redact the entry texts — they are user text).
- **Pass:** `tracker_entries` splits it into exactly one record per
  entry, newlines intact.
- **Fail:** another separator → add it to the split tuple in
  `tracker_entries` (one place).
- **Why it matters:** B.20 shows these entries; a wrong split merges two
  devices into one row.
- **Result:** open

### LC-A.10-6. Intercom secured-details reply, v2 stream path, bell edge — owned by A.10 (volunteer with an intercom wanted)

- **Helpers:** `parse_secured_details` (its flat-`streamUrl` guess),
  `SecuredDetails.resolve_stream_url`,
  `IntercomV2.stream_url_from_address`, `bell_active` and
  `parse_last_bell_events` in `src/aioloxone/controls/intercom.py`.
- **The doubts:** (1) [I] the wire envelope of the
  `jdev/sps/io/{uuid}/securedDetails` reply has never been captured here
  — the parser's one guess is "top-level `streamUrl` means the payload
  *is* the video info"; (2) [X homebridge-loxone-proxy, verification
  debt 6] the v2 stream path `http://{address}/mjpg/video.mjpg` is not
  in the structure file; (3) [D SF 3510-3513 → I] `lastBellEvents`
  stamps carry no timezone — local wall time is assumed, the library
  deliberately keeps the raw strings, and "oldest first" rests on the
  document's ascending example alone; (4) [X fork `event.py:45`] the
  bell threshold 0.5 — values other than 0/1 have never been observed.
- **Observe first (read-only):** on a project with an Intercom Gen 2,
  read the `address` state and fetch the built stream URL once (owner
  judgment — it leaves the LAN only if Remote Connect is in play).
- **Test (owner runs it):** ring the door once; report whether
  `bell_active` fired on exactly the push, `resolve_stream_url` produced
  a working image URL (placeholder replaced or plain URL as-is) and
  whether the raw `securedDetails` reply needed the flat-payload guess
  (report its *shape*, never its values — rule 2) and whether
  `parse_last_bell_events` lists the stamps in the raw string's order
  once more than one missed ring exists (newest first, or unsorted?).
- **Pass:** one ring → one rising edge; the resolved URL serves a frame;
  the documented `{videoInfo, audioInfo}` envelope parses without the
  guess; with several rings the raw string is oldest first.
- **Fail:** a different envelope → tighten `parse_secured_details` in
  one place and delete the guess; a different stream path → fix
  `V2_STREAM_SUFFIX`; stamps in UTC → say so here and convert in the
  caller that needs an instant; newest first → fix the docstring of
  `parse_last_bell_events` (it preserves input order, so no code
  change).
- **Why it matters:** B.22's camera and B.16's doorbell event both rest
  on these four points, and a leaked credential in the reply would be
  caught here before it reaches an event bus.
- **Result:** open (needs a volunteer project with an intercom)

### F#15. Config-flow connection test and reauth (WP-3.4) — moves to the integration

Listed here only because it was ported from the same fork document. It is a
Home Assistant question (wrong password rejected in the form, reauth prompt
after a password change, duplicate-entry abort) and will live in
`ha-loxone-miniserver/LIVE-CHECKS.md` (created by WP-B.1, fed by B.4).

## Settled

None yet — the fork's 2026-09-10 live run settled no `F#` entry from the
list above (it covered other areas and items 1–4 could not be tested on that
installation). When a result comes in, replace **Result:** with the dated
outcome block (skill `live-check`, `reference/entry-template.md`) and move
the entry here.
