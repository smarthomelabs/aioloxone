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
- **Result:** ported, settled awaiting long-run observation — A.3 ships
  `FrameDecoder` (`src/aioloxone/protocol/framing.py`) with exactly this
  discipline (header→body, estimated headers replaceable, bodies never
  guessed; a body overrun raises `LoxoneProtocolError`). The transport
  (A.6) must feed it every received frame verbatim. The hours-long
  subscribed-session observation above still has to run once A.6 lands.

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

### LC-A.3-1. Which info-bit do firmware 17 gateways set for "estimated"? — owned by A.3 (A.6 feeds it)

- **Helper:** `ESTIMATED_FLAG_BIT` / `header_is_estimated()` in
  `src/aioloxone/protocol/framing.py`.
- **The doubt:** [D/I] the published document states “1st Bit: Estimated”
  for the header info byte (*Communicating with the Miniserver* v16.0
  p. 20) and `aioloxone` follows it (`info & 0x01`). The old fork tested
  bit 7 instead (`legacy/.../message.py:125`, `ord(...) >> 7 == 1`).
  Estimated headers are sent by gateway setups, and no captures of one
  exist here; the v17 PDF could not be fetched during WP-A.3 (the Loxone
  CDN answered 403 for every v17 URL, both plain and via a proxy — also
  plausible fallout of the October 2026 cyberattack on loxone.com), so
  neither the exact v17 wording nor a live observation backs the bit yet.
- **Observe first (read-only):** a Gen 2 cluster or Air project uplink is
  required (the maintainer's Gen 1 is not a gateway). Capture the raw
  binary websocket messages while a bulk status push runs (opening the
  Lox App config view triggers one); look at the info byte of headers
  whose declared length is visibly wrong for the body that follows.
- **Test (owner runs it):** record `info` of the first header of a large
  push (a structure download works): `info & 0x01` set on a header that
  is then replaced by an exact header confirms bit 0; `info & 0x80`
  instead confirms the fork. Redacted log excerpt only (no token, no IP).
- **Pass:** bit 0 observed, or the v17 document text quoted verbatim.
- **Fail:** bit 7 observed — flip `ESTIMATED_FLAG_BIT` (one constant) and
  note it here.
- **Why it matters:** a missed estimated header makes the decoder wait for
  the wrong body length; every later frame misparses until reconnect.
- **Result:** open

### LC-A.3-2. Does firmware 17 send identifier 4 (daytimer table) in the v16 layout? — owned by A.3

- **Helper:** `decode_daytimer_table()` in `src/aioloxone/protocol/tables.py`.
- **The doubt:** [D→O] the layout is documented (uuid, float64 default,
  int32 count, count × 24-byte timers; v16.0 p. 22) and the corpus entry
  `tests/corpus/tables-daytimer` is synthetic — no real capture of
  identifier 4 exists, and the old fork never implemented the table
  (`legacy/.../message.py:262` returned `{}`), so nothing has ever
  observed it on firmware 17 either. R4 §2.7 flags the daytimer push as
  the least-exercised table.
- **Observe first (read-only):** a project with at least one Day Timer
  control; run `aioloxone watch` (or a debug-logged subscribed session)
  across a schedule change and capture the identifier-4 payload hex.
- **Test (owner runs it):** decode the captured payload with
  `decode_daytimer_table`; the timer minutes must match what the Lox App
  shows for that control, and the record must consume exactly
  `24 + 24 × count` bytes.
- **Pass:** uuids, default value and timer minutes decode plausibly and
  the record consumes the whole frame.
- **Fail:** fields shift — a new leading word or a wider timer record;
  adjust `_DAYTIMER_ENTRY` in the one struct and note the firmware here.
- **Why it matters:** a silently misdecoded table shows wrong schedules in
  the integration, and the misparse would end the table at the first bad
  record instead of raising.
- **Result:** open

### LC-A.3-3. Which epoch does the weather forecast entry's timestamp use? — owned by A.3

- **Helper:** `weather_entry_time()` in `src/aioloxone/protocol/tables.py`
  (named inference helper; the decoder keeps the raw `timestamp_raw`).
- **The doubt:** [I] the weather table's `lastUpdate` is documented as
  seconds since 2009-01-01 UTC (v16.0 p. 22, `EPOCH_2009_UTC`), but the
  per-forecast-entry `int32 timestamp` has no stated epoch. A 2009-based
  epoch reaches 2040-09-09 before overflowing (`EPOCH_2009_UTC + 1e9 s`);
  a Unix-based epoch overflows in 2038. Which one the server writes is
  unobserved — the corpus entry `tests/corpus/tables-weather` pins the
  layout, not the epoch.
- **Observe first (read-only):** a project with the Loxone weather
  service; capture one identifier-7 payload and note wall time.
- **Test (owner runs it):** `weather_entry_time(entry.timestamp_raw)` must
  land within a few hours of wall time for the first forecast entry
  (hourly forecast grid).
- **Pass:** decoded times straddle now — the 2009 base is right.
- **Fail:** decoded times land ~39 years off (Unix base, `base=
  datetime(1970, 1, 1, tzinfo=UTC)`) or the field means something else;
  change the helper's documented base in one place.
- **Why it matters:** the transport (A.6/A.14) exposes forecast times to
  the integration; the wrong epoch shows forecasts dated 1981 or 2065.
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

### LC-A.12-1. Does `details.storageMax` really mean 100 % on a storage Meter? — volunteer wanted

- **Helper:** `storage_percent()` / `Meter.storage_level_percent()` in
  `src/aioloxone/controls/energy.py`.
- **The doubt:** [D] the structure-file document lists `storageMax` as the
  value that equals a full storage; no Miniserver with a storage Meter has
  been observed with this code. Whether Loxone itself renders the percent
  the same way (and whether over-full values appear) is unverified.
- **Observe first (read-only):** a project with a `Meter` whose
  `details.type` is `storage`; subscribe to its `storage` state.
- **Test (volunteer runs it):** compare
  `storage_percent(raw, meter.storage_max)` against the percentage the
  Loxone app shows for the same raw value.
- **Pass:** same percentage (within rounding); over-full values above 100 %
  may appear and stay unclamped.
- **Fail:** app divides by something else (e.g. usable capacity) → adjust
  the one helper.
- **Why it matters:** every battery sensor in the integration (B.11) shows
  this number.
- **Result:** open

### LC-A.12-2. "Bit n" in PowerUnit and LoadManager masks — is bit n `1 << n` or `1 << (n-1)`? — volunteer wanted

- **Helper:** `device_info_flags()`, `fuse_outputs()` and
  `load_manager_mask()` in `src/aioloxone/controls/energy.py` (all read "Bit
  n" as `1 << n`; LoadManager indices come out 0-based).
- **The doubt:** [D, I] the structure-file document numbers the
  `deviceInfo`, `fuse` and `lockedLoads`/`statusLoads` bits as "Bit n" but
  never states the base. One decode site per mask is the flip point.
- **Observe first (read-only):** a PowerUnit or LoadManager project; note a
  real event (a fuse that visibly fell, a load that is locked) and capture
  the raw mask.
- **Test (volunteer runs it):** the set decoded by the helper must contain
  exactly the known output/load number.
- **Pass:** `1 << n` reproduces reality.
- **Fail:** everything is off by one → subtract the bit index in the three
  helpers (the only decode sites).
- **Why it matters:** wrong bit base names the wrong output in a repair
  issue (B.29).
- **Result:** open

### LC-A.12-3. Does the wire type name read `Wallbox2` or `Wallbox`? — any Wallbox Gen. 2 project

- **Helper:** the `Wallbox` alias next to `Wallbox2` in
  `src/aioloxone/controls/energy.py` (both names are registered).
- **The doubt:** [D vs X, I] the structure-file document names the type
  `Wallbox2`; the fork's live captures show `"Wallbox"` in structure files.
  Which one firmware ≥ 17 writes is unobserved.
- **Observe first (read-only):** any `LoxAPP3.json` with a wallbox — read
  the `type` field of the wallbox control.
- **Test (volunteer runs it):** report the spelling (and firmware version).
- **Pass:** one spelling observed → the alias stays harmless; keep both.
- **Fail:** nothing fails; a third spelling needs another alias line.
- **Why it matters:** an unregistered type name degrades the wallbox to a
  plain `Control` and the energy sensors (B.11) disappear.
- **Result:** open

### LC-A.12-4. AudioZoneV2: volumeModes bit reading, TTS encoding, presence bits — HW with a zone wanted

- **Helper:** `accepts_absolute_volume()`, `volume_step_command()`,
  `tts_command()` and `AudioZoneV2.presence_allowed` / `.availability()` in
  `src/aioloxone/controls/media.py`.
- **The doubt:** [D, I] the document lists `volumeModes` as a *bitmask* but
  names the modes as values 0/1/2; the reading here is mode m ↔ bit m. The
  TTS path-segment encoding (percent-encoded UTF-8, `/` included) is the
  library's choice; the document only shows `tts/{text}/{volume}`. The
  `presence` detail bits (0 = DisP input, 1 = App setting) and the
  availability question (does playback need server *and* client online?) are
  read literally from the wording.
- **Observe first (read-only):** a zone configured with "External up/down
  pulses": does the app still send `volume/{v}`?
- **Test (owner runs it, one zone):** send `tts/Hello%20World/50` and a
  text containing a literal `/` percent-encoded; the spoken text decides.
  Flip the pulse-only zone's volume by command and watch which word the app
  uses.
- **Pass:** encoded TTS is spoken, pulse-only zones follow the
  `volUp`/`volDown` advice, both presence bits required matches the app's
  door-intercom permission display.
- **Fail:** change the one named helper (encoding policy, mask reading or
  the `available` conjunction) — each is a single site.
- **Why it matters:** these helpers gate every media write (B.12) and the
  intercom doorbell speech (B.21).
- **Result:** open

### LC-A.12-5. Weather forecast entry epoch — consumer side of LC-A.3-3 — owner, read-only

- **Helper:** `ForecastEntry.time` in `src/aioloxone/controls/weather.py`,
  which is a thin call of A.3's `weather_entry_time()`.
- **The doubt:** identical to LC-A.3-3 (2009-UTC vs Unix per-entry
  timestamp); this entry exists so the A.12 surface references the open
  question by name. Do not settle it twice — results go to LC-A.3-3.
- **Test (owner runs it):** see LC-A.3-3.
- **Pass/Fail:** see LC-A.3-3; the flip point for A.12 consumers stays the
  named helper.
- **Why it matters:** forecast charts (B.23) label their x-axis from this.
- **Result:** open (tracked in LC-A.3-3)

### LC-A.12-6. Are the known `/jdev/sys/info` child names complete for current firmware? — owner, read-only

- **Helper:** `KNOWN_SYS_INFO_CHILDREN` and `SysInfo.unknown_children` in
  `src/aioloxone/controls/system.py`.
- **The doubt:** [O] the set is the union of element names seen in one
  firmware-17 capture; the endpoint is undocumented and names may vary by
  model and firmware. Unknown names are kept, so nothing breaks — but the
  split known/unknown is only as good as the capture list.
- **Observe first (read-only):** `GET /jdev/sys/info` on the house
  Miniserver (and, if available, a Gen 1 device).
- **Test (owner runs it):** list the element tag names (no values — they
  carry IPs and names); any name outside the set is new evidence.
- **Pass:** capture names ⊆ known set.
- **Fail:** add the new names to the frozenset (purely additive).
- **Why it matters:** the diagnostics sensor surface (B.29) labels these
  children.
- **Result:** open

### LC-A.12-7. Sunrise seconds vs sunset minutes in `sun_times()` — owner, read-only

- **Helper:** `sun_times()` in `src/aioloxone/controls/system.py` (applies
  the document's literal reading: sunrise seconds, sunset minutes, both
  since midnight; one constant per unit is the flip point).
- **The doubt:** [D, inconsistent] the same document list gives two
  different units; which one the *value stream* carries is unresolved — the
  uuid side of the same question is LC-A.8-2.
- **Observe first (read-only):** subscribe to the `sunrise` and `sunset`
  global-state uuids; compare the raw pair with the app's displayed times.
- **Test (owner runs it):** report the two raw values and the two app
  times, same day.
- **Pass:** the literal reading reproduces the app's times → `sun_times()`
  is right as-is.
- **Fail:** flip the matching `*_seconds_per_unit` constant (or both) in
  `sun_times()` — no other call site changes.
- **Why it matters:** the integration's sun-time sensors (B.11) show
  wall-clock times from these values.
- **Result:** open

### LC-A.12-8. Weather condition ids 4-7: device texts vs the knowledge base — owner, read-only

- **Helper:** `WeatherCondition` in `src/aioloxone/controls/weather.py`
  (names follow the device's English `weatherTypeTexts`).
- **The doubt:** [O vs D-public] the maintainer's firmware-17 device
  publishes English texts for ids 1-29; Loxone's public *Weather Server*
  knowledge base words ids 4-7 differently ("heavy cloud cover" /
  "cloudy" / "fog" / "overcast" are shifted between the two sources). The
  enum keeps the device wording; ids 8 and 9 ("not in use") confirm the id
  range on both sides.
- **Observe first (read-only):** one weather-enabled project: dump the
  `weatherServer.weatherTypeTexts` object (it is project-language text —
  redact anything project-specific, the ids are what matter).
- **Test (owner runs it):** compare id → text pairs against the enum
  member names.
- **Pass:** id → category matches.
- **Fail:** shift the affected member names (the numeric ids, the wire
  values, stay).
- **Why it matters:** icons and condition strings (B.23) map from these
  names.
- **Result:** open

### LC-A.12-9. Message Center `getEntries/2`: the `/2` suffix, the severity classes, the timestamps base — owner, read-only

- **Helper:** `MESSAGE_CENTER_GET_ENTRIES_COMMAND` (= `getEntries/2`),
  `Severity.from_entry_value()` and
  `message_center_entry_timestamp()` in `src/aioloxone/controls/system.py`.
- **The doubt:** [X, I] all three are ported from the fork
  (`sensor.py:226`, `sensor.py:384-459`), whose own expected values were
  hand-derived — the meaning of the `/2` suffix (a version counter?), the
  raw severity class set (the fork buckets `>3` critical, `>2` error, `>0`
  warning, else informational, class 0 = informational) and whether
  `timestamps` are Unix epoch seconds are all unverified on hardware.
- **Observe first (read-only):** send `getEntries/2` at a Message Center
  control's `uuidAction` on a firmware ≥ 10 device that has at least one
  active message; also try plain `getEntries`.
- **Test (owner runs it):** report whether both commands answer the same
  entries object, and for one known message its severity number, its
  `timestamps` and when the message appeared in the app (redact titles).
- **Pass:** `1700000000`-magnitude timestamps decode to the visible
  appearance time and the severity numbers fall inside the fork's buckets.
- **Fail:** drop or change the suffix (one constant), re-bucket
  `from_entry_value`, or pass the true epoch to
  `message_center_entry_timestamp`.
- **Why it matters:** the repair-issue mirror (B.29) keys and orders
  issues by exactly these fields.
- **Result:** open

### F#15. Config-flow connection test and reauth (WP-3.4) — moves to the integration

Listed here only because it was ported from the same fork document. It is a
Home Assistant question (wrong password rejected in the form, reauth prompt
after a password change, duplicate-entry abort) and will live in
`ha-loxone-miniserver/LIVE-CHECKS.md` (created by WP-B.1, fed by B.4).

### LC-A.9-1. LightControllerV2 master semantics: on-state, plain turn-on, masterValue — volunteer wanted

- **Helper:** `lcv2_is_on`, `lcv2_plain_turn_on_command`,
  `LightControllerV2.master_control` / `.typed_details` in
  `src/aioloxone/controls/lighting.py`.
- **The doubt:** three coupled guesses. (a) [I] the controller is "on"
  when `activeMoods` holds any non-off mood id (fork `lightcontroller.py`
  F#29); the off-mood id set (`0`, plus name-based "off"/"uit") is fork
  lore, not documentation. (b) [I] a plain turn-on sends the *all-on*
  mood 777 when present, else the first non-off mood, else `plus` — the
  fork's `changeTo/99` was fiction. (c) [D] says `details.masterValue`
  "will always be present", but the fork saw it **missing on 13 of 20**
  controllers [O, fork WP-7.1b] — the document and the field disagree.
- **Observe first (read-only):** with the CLI (`aioloxone watch --uuid
  <lcv2-uuid>`), toggle a LightControllerV2 on and off from a visualisa-
  tion button and record how `activeMoods` changes (redact names/uuids),
  plus the raw `details` keys of two controllers.
- **Test (owner runs it):** send `lcv2_plain_turn_on_command(moods)` via
  the CLI write path on a volunteer controller and watch the circuit.
- **Pass:** on/off tracks non-zero non-off `activeMoods`; the computed
  plain-turn-on command lights the controller; `masterValue` presence
  matches one of the two spellings consistently.
- **Fail:** any leg differs — each has exactly one named helper to fix
  (mood-off table, plain-turn-on rule, or the master lookup order).
- **Why it matters:** every B.6 light entity's on-state and its power
  button ride on these three rules; a wrong on-state is user-visible
  instantly.
- **Result:** open

### LC-A.9-2. Colour-picker turn-on planning and kelvin range keys — volunteer wanted

- **Helper:** `plan_turn_on`, `plan_temp_turn_on`, `color_temp_range` in
  `src/aioloxone/controls/lighting.py`.
- **The doubt:** [I] turn-on keeps the current colour's coordinate system,
  falls back to `setBrightness` for a brightness-only request, and treats
  "never reported" as 100 % (fork ported 255/255) [O fork PC-03,
  F#13+30]. [D/I] the kelvin range lives in `TWMin`/`TWMax` (v17,
  "since 15.0") with `minKelvin`/`maxKelvin` as the v16 spelling — which
  key a given firmware actually writes is unconfirmed, and clamping uses
  whatever we derive.
- **Observe first (read-only):** fetch `data/LoxAPP3.json` from a Gen-2
  running ≥ 15.0 and report which kelvin key names appear on a
  TunableWhite picker (values redactable).
- **Test (owner runs it):** from a colour picker at a known warm state,
  send a brightness-only turn-on computed by `plan_turn_on` and read
  `color` back.
- **Pass:** the picker turns on at the requested brightness keeping its
  temperature; kelvin requests inside the reported range take effect.
- **Fail:** coordinate-system or default-brightness surprise — fix the
  one planning helper; a wrong kelvin key — extend the fallback pair.
- **Why it matters:** B.7 light entities compute their turn-on command
  here; a bad plan turns a lamp the wrong colour or not at all.
- **Result:** open

### LC-A.9-3. LightsceneRGB scene command: number or name? — inconclusive, needs a re-run

- **Helper:** `lightscene_scene_command` (documented `{sceneNumber}`) vs
  `lightscene_scene_command_by_name` (fork `scene/{name}` [X]).
- **The doubt:** [D LightsceneRGB Commands] says the scene number; the
  fork sent `scene/<name>` and its tests assert that; the 2026-09-10 live
  run (F#22) did not settle which spelling a 14.x server accepts for a
  LightsceneRGB block.
- **Observe first (read-only):** export a project containing a
  LightsceneRGB and report its `details.sceneList` shape (list or dict,
  names redacted).
- **Test (owner runs it):** on a volunteer block send one scene by number
  through `command_scene`, then read `activeScene` back (hard rule 7).
- **Pass:** `activeScene` moves to the sent number.
- **Fail:** `"0"` reply with no state change — flip the default to
  `lightscene_scene_command_by_name` and update B.7 to prefer it.
- **Why it matters:** scene selection is the block's whole purpose; the
  wrong spelling is a silent no-op (`Code 200` either way).
- **Result:** open

### LC-A.9-4. UpDownLeftRight-digital: press spelling and wire type name — volunteer wanted

- **Helper:** `updown_pulse_command` (documented `PulseUp`/`PulseDown`),
  `updown_hold_command` (`UpOn`/`UpOff`/`DownOn`/`DownOff`) in
  `src/aioloxone/controls/inputs.py`; registered name `UpDownDigital` /
  `UpDownAnalog`.
- **The doubt:** [D] documents both pulse and hold commands but not
  which one a UI press should send (the fork pressed with the hold pair,
  F#18, and saw no press echo, PS-26 [O]). The wire type names
  `UpDownDigital`/`UpDownAnalog` are the fork's; v17 spells the block
  "UpDownLeftRight digital/analog" [D] — an alias question, not a
  semantic one.
- **Observe first (read-only):** watch a session with an
  UpDownLeftRight-digital bound to a blind: report whether any state
  arrives on press (redacted).
- **Test (owner runs it):** send `PulseUp` and `UpOn` to a volunteer
  block and compare the resulting motion.
- **Pass:** one spelling starts motion, the counterpart stops it (or the
  documented pulse semantics hold verbatim).
- **Fail:** B.15 picks the other helper — both are already exported.
- **Why it matters:** it decides the button entity's press handler; a
  wrong pick makes blinds run away.
- **Result:** open

### LC-A.9-5. TextInput payload: minimal percent-encoding — volunteer wanted

- **Helper:** `text_input_command` in `src/aioloxone/controls/inputs.py`.
- **The doubt:** [I] only `%`, `/`, `?`, `#` are escaped (`%` first);
  everything else — including non-ASCII and `SET(Ap;Fav;4)` — goes out
  raw, per the fork (F#31) and the README live recipe. Full
  `urllib.parse.quote()` (which the old library also used in places)
  would encode the umlauts; which set the server accepts inside the LL
  text command is unconfirmed [D says only `{text}`].
- **Observe first (read-only):** none needed.
- **Test (owner runs it):** send `SET(Ap;Fav;4)` and `Küche 21°C` to a
  volunteer TextInput block and read the `text` state back.
- **Pass:** the state shows the exact string sent.
- **Fail:** mojibake or truncation — switch to full percent-encoding in
  this one helper.
- **Why it matters:** the intercom dial helper (B.x) sends exactly this
  shape of string.
- **Result:** open

### LC-A.9-6. InfoOnlyDigital inference table — volunteer wanted

- **Helper:** `infer_digital_kind` and `_DIGITAL_TEXT_PHRASES` /
  `_DIGITAL_CATEGORY_KEYWORDS` in `src/aioloxone/controls/inputs.py`.
- **The doubt:** [I] on/off texts ("Open"/"Closed" → opening, "Door",
  "Window", …) and category keywords map to the neutral `DigitalKind`
  (fork `binary_sensor.py`, F#16). Both sides are user data in any
  language; the English table is a best guess and everything unknown
  already degrades to `None`.
- **Observe first (read-only):** on the maintainer's project, list
  `InfoOnlyDigital` controls with their `details.text.on/off` (redact
  custom texts) and report which kinds the helper would pick.
- **Test:** none needed beyond the table review — no device-class
  behaviour is wired yet (B.13 consumes this later).
- **Pass:** the picked kinds match what the Config user means.
- **Fail:** add the language/phrase to the one table; nothing else moves.
- **Why it matters:** wrong device classes mislabel alarms as doors in
  Home Assistant.
- **Result:** open

### LC-A.9-7. TextState `iconAndColor` payload shape — volunteer wanted

- **Helper:** `text_state_icon_and_color` in
  `src/aioloxone/controls/inputs.py`.
- **The doubt:** [D TextState States] documents an `iconAndColor` state
  "since 13.1" but not its JSON; the fork (F#25, `sensor.py:1449`) parses
  `{"icon": ..., "color": ...}` and that shape was seen live once — one
  sighting is not a contract [O/I].
- **Observe first (read-only):** watch a TextState that carries an icon
  and report the raw `iconAndColor` value once (names redacted; the hex
  colour is fine to keep).
- **Pass:** a JSON object with string `icon` and `color`.
- **Fail:** another shape (e.g. nested or url-encoded) — adjust this one
  parser; it already degrades to an empty mapping.
- **Why it matters:** B.13 may surface the icon; today a wrong guess
  costs nothing, but the shape should be settled before then.
- **Result:** open

## Settled

None yet — the fork's 2026-09-10 live run settled no `F#` entry from the
list above (it covered other areas and items 1–4 could not be tested on that
installation). When a result comes in, replace **Result:** with the dated
outcome block (skill `live-check`, `reference/entry-template.md`) and move
the entry here.
