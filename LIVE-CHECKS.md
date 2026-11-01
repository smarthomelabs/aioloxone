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

- **Helper:** `percent_encode_credential` + `user_password_hash` in
  `src/aioloxone/protocol/` (ported by A.4, 2026-11-01 — still open;
  both helpers are the single places to flip the encoding). Legacy
  reference: `legacy/pyloxone_api/connection.py:218`.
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

- **Helper:** `commands.killtoken` + `AuthMachine.request_kill` in
  `src/aioloxone/protocol/auth.py` (ported by A.4, 2026-11-01 — still
  open; we send the documented HMAC form, the fork sent the raw token at
  `legacy/pyloxone_api/connection.py:951`). The transport call site on
  entry removal arrives with A.7.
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

### LC-A.4-1. Refresh schedule and permission 4 on the house — owned by A.4

- **Helper:** `refresh_delay` and `TOKEN_PERMISSION` in
  `src/aioloxone/protocol/` (decides when the machine asks
  `refreshjwt`; requests permission 4 per decision D7).
- **The doubt:** [X] the rule `min(0.9 · remaining, 1 day)` is
  lxcommunicator's shipped behaviour and permission 4 is the owner's
  decision, but neither has been observed from *our* command shapes on
  firmware 17: do permission-4 tokens really live for weeks, and does
  the daily refresh cadence hold up under reconnects?
- **Observe first (read-only):** run a token-authenticated session with
  debug logging (redacted) for two days; the log shows `refreshjwt`
  sends only — no new passwords, no re-auth.
- **Test (owner runs it):** note the wall-clock gap between successive
  `refreshjwt` commands and between `checktoken` and the first
  `authwithtoken` after a restart; compare with the token's expiry the
  reply reports (dates only, no JWT text in the log).
- **Pass:** refreshes recur at ≈ `min(0.9 · remaining, 1 day)`, token
  lifetimes are weeks, and every refresh ends in `TokenChanged` without
  a password login.
- **Fail/adjust:** refreshes fire much earlier (server shortens the
  validity) or permission 4 silently degrades to hours → retune
  `refresh_delay`/`TOKEN_PERMISSION`, the two named knobs; nothing else
  changes. If instead the Miniserver rejects *our* zero-padded
  commands (401 when a command is sent, not at auth), the padding
  assumption is wrong — fw 17's reply padding is observed only through
  the fork's PKCS#7 `Padding.unpad` (`connection.py:763`) [X], never by
  this library; the switch points are exactly `SessionKey.aes_encrypt`
  (outgoing zero padding [D p. 26 + X]) and `strip_reply_padding`
  (reply acceptance [R]).
- **Why it matters:** the whole D7 promise (weeks-long token, one
  re-auth per install) rests on these two values; a wrong cadence means
  either reconnect storms or tokens that expire under load.
- **Result:** open

### LC-A.4-2. First connect after an HA restart: `checktoken` then `authwithtoken` — owned by A.4

- **Helper:** `AuthMachine.start` → `_handle_getkey2` →
  `_handle_checktoken` in `src/aioloxone/protocol/auth.py` [D p. 29/31,
  R4 §5 M11 — check, do not blind-refresh].
- **The doubt:** [I] we assume a restarted integration reuses the
  persisted token via `checktoken` + `authwithtoken` instead of logging
  in with the password again. The fork never sent `checktoken` at all
  (it blind-refreshed), so this exact sequence is unobserved from a
  client of our shape.
- **Observe first (read-only):** with debug logging on, restart Home
  Assistant (or reload the entry) once with a valid stored token.
- **Test (owner runs it):** read the redacted command log of the first
  connection: expected order `keyexchange`, `getkey2`, `checktoken`,
  `authwithtoken`; *no* `getjwt` and no password hash on this path.
- **Pass:** that exact order, session reaches authenticated, no
  `TokenChanged` (token unchanged).
- **Fail:** `checktoken` is answered unexpectedly (error codes other
  than 401/477, or a hang) → the fallback in `_handle_checktoken`
  (drop token, one password login) is the single branch to adjust; if
  `authwithtoken` needs the plain, unencrypted form on some firmware,
  that is a flag in `AuthMachine`, not a rework.
- **Why it matters:** every HA restart hits this path; if it silently
  falls back to password login, permissions pile up and users with
  password-less token-only configs (post-10.2 setups) cannot connect.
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
