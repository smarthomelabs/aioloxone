# Live checks

A test can only prove the code does what we *believe* the Miniserver wants.
The entries below are the places where that belief is an assumption. The
`F#<n>` entries were carried over from an earlier review list and keep their
numbers, so a result recorded long ago stays traceable to the question it
answers; that list's own text is not in this repository, so each entry here
states its doubt and its recorded result in full. New entries are
`LC-<WP>-<n>` (see `docs/rework/prompts/README.md` §4.5). Ids are never
reused. Every entry names the design helper and the specification section
that owns the rule (`docs/spec/…`, or the work package that owns the surface
when no spec section exists yet). An entry never quotes code, never gives a
`file:line` position and never describes what an earlier implementation did
— the firmware behaviour and its evidence tag are the content (WP-R §3: a
recorded result is a fact; the code that once guessed it is not evidence).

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
structure file, credentials redacted, never sends a command) is (`--format text` for readable lines):

```bash
uv run aioloxone raw --host <miniserver> --username <user> --uuid <control-uuid>   # WP-A.15
```

## Open

### LC-SECFIX-L1-1. How does `apiKey` spell the serial? (owner, read-only, non-blocking)

- **Helper:** `_normalise_serial` in `src/aioloxone/transport/cloud.py` (§2.6).
- **Tests that depend on it:** `tests/transport/test_http.py::test_serial_comparison_preserves_the_probe_spelling`
  and transport vectors `tls-target-006` through `009`.
- **The doubt:** [O] `cfg/api` and `msInfo.serialNr` differ in colon usage.
  [I] The separate `jdev/cfg/apiKey` field `snr` may also differ in case or colons.
- **Observe first (read-only):** During a normal connection, inspect the
  probe locally. Record only whether it uses colons and upper or lower case.
- **Test (owner runs it):** 1. Compare the probe with the trusted device
  serial locally. 2. Remove colons and lowercase ASCII letters in each.
  Report only the format, match outcome, generation and firmware.
- **Pass:** The two nonempty values agree after these steps.
- **Fail:** A different spelling remains. Review the separator rule in
  the helper against the observed format before accepting it.
- **Why it matters:** A spelling difference can prevent a direct TLS connection.
- **Result:** open

### LC-L.1-1. Does `/jdev/sys/info` answer the HTTP token form, and does anything refuse an unauthenticated GET? — owner, read-only (one Gen 2, one Gen 1 wanted)

- **Helper:** `sys_info_url` — the one place `transport/reads.py` assembles
  the diagnostics read's URL, so carrier and auth form are a local flip
  (WP-L.1 review finding 2).
- **Owner decision recorded (2026-11-20):** `sys_info()` rides the file
  family's HTTP token form — a plain `jdev/sys/getkey`, then
  `jdev/sys/info?autht=…&user=…` — **pending this check**. The fake serves
  it behind its authentication gate and accepts exactly that form.
- **Tests that depend on it:** `test_kit_sys_info_rides_the_token_form`,
  `test_sys_info_answers_the_token_form_and_refuses_a_wrong_hmac`,
  `test_sys_info_over_http_is_behind_the_gate`; B.29's diagnostics poll
  consumes the result shape.
- **The doubt:** [I] — the transport §5.7 `sys_info()` row names no carrier
  and no auth form; testing §2 limits the HTTP token form to the file
  family, and transport §3.4 rules basic auth out as a client path.
  Whether a real device answers `jdev/sys/info` with the token form (or
  expects the answer over the authenticated socket, where the fake already
  replies with the raw XML but this library's reply router correlates only
  LL envelopes) is unobserved on every generation.
- **Observe first (read-only):** once `sys_info()` ships, call it once with
  debug logging on (redacted); record only the numeric status and whether
  the answer parsed — never the URL, never the text.
- **Test (owner runs it, read-only):** one plain-HTTP `GET /jdev/sys/info`
  (a) with no authentication at all and (b) with the `?autht=…&user=…`
  token form under a fresh `jdev/sys/getkey`. Record only the status codes.
- **Pass:** (a) answers 401 or 403 and (b) answers the XML text.
- **Fail:** (b) is refused too — then the flip is `sys_info_url` alone
  (or the socket carrier, which first needs a §3.5 reply-router ruling
  for its non-LL answer).
- **Why it matters:** B.29 polls the diagnostics read on a schedule; a
  wrong carrier turns every poll into a `LoxoneInvalidCredentialsError`
  on a healthy entry.
- **Result:** **fail branch on the observed device** (coordinator, 2026-11-25,
  one Gen 1 on firmware 17.3.11.10; the Gen 2 half of the check is not run, and
  part (a) — the unauthenticated GET — was not exercised). The token form
  (`?autht=…&user=…`, the app token, permission 4, `tokenRights` 1668) does
  **not** answer the XML: `/jdev/sys/info` returns HTTP 200 with the 66-byte
  body `{"LL": { "control": "dev/sys/info", "value": "", "Code": "403"}}`. The
  same command over the authenticated websocket answers
  `LLResponse(control='dev/sys/info', code=403, value='')` in both plain and
  `fenc` form. The same user over HTTP basic auth gets HTTP 200,
  `Content-Type: application/json`, and an XML body with a UTF-8 BOM
  (2218 bytes) that `controls.system.parse_sys_info` parses (27 children).
  So on this device the refusal rides the token's rights, not the carrier: the
  route and the user are fine under basic auth while the token form answers
  `Code 403`. WP-L.3 turned the silent case into an error: `sys_info()` and
  `fetch_file()` now raise `LoxoneCommandRejected` (carries `403`, the control
  echo) on an HTTP 200 carrying an LL refusal instead of handing the envelope
  to the caller as body text. Whether a Gen 2 answers the token form stays
  open.

### F#8. Username percent-encoding: UTF-8 vs latin-1 — owned by A.4

- **Helper:** `percent_encode_credential` and the password-hash input
  encoding — the two credential-escaping switch-points named in
  `docs/spec/auth.md` §3.5 (each is the single place to flip the
  encoding).
- **The doubt:** [I] usernames are percent-encoded UTF-8 first. The
  Miniserver may expect latin-1 percent-encoding. The same class of bug
  has been reported for an earlier client's plain-HTTP path [X]; that is
  the reason to ask, not evidence about this one.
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

### F#9. Strict header-to-body frame sequencing — owned by A.3

- **Helper:** the framing decoder's header-then-body rule
  (`docs/spec/protocol.md` §3; the estimated-header replacement is
  §2.4–2.5), fed by the transport's frame pump
  (`docs/spec/transport.md` §4.1).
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

### F#10. Library-level ping disabled — owned by A.7

- **Helper:** the websocket option pair that disables the library's own
  ping, beside the Loxone keepalive cadence — `docs/spec/transport.md`
  §6.2 (policy) and §6.3 (watchdog); the flip is one option, not a
  redesign.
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
- **Status (A.7, 2026-11-10):** carried over unchanged — the library ping stays
  disabled (`heartbeat=None`), and a watchdog ending is now an ordinary
  retryable pass end of the supervisor (policy row
  `close 1000/1001/1006/1011, network, watchdog`). The re-observation on the
  aiohttp channel is **LC-A.6-2**.
- **Result:** open

### F#11. Cloud DNS redirect keeps the scheme — owned by A.6

- **Helper:** `apply_redirect_target` — the single place the session adopts
  the final URL's scheme/host/port after redirects
  (`docs/spec/transport.md` §2.5; address parsing §2.1).
- **The doubt:** [I] when using `https://dns.loxonecloud.com/<serial>`, the
  redirect must keep the original scheme. The failure this entry guards is
  dialling `wss://` against a plain-HTTP endpoint after the redirect; which
  scheme each redirect form really hands back has never been recorded here
  (Loxone's own client dials the cloud entry point over plain HTTP and
  switches to `wss` only when the probe reports TLS [X]).
- **Test (owner runs it):** only if you use the Loxone DNS service:
  configure it, confirm setup completes and the websocket connects.
- **Pass:** connects with the scheme preserved.
- **Fail:** a scheme mismatch on the redirect — fix the URL resolution in
  one helper.
- **Why it matters:** remote-connect users cannot set up at all.
- **Result:** open
- **Dated note (2026-11-09, WP-A.6 — ported):** the helper now exists:
  `aioloxone.transport.cloud.apply_redirect_target` adopts the probe's final
  URL verbatim and `aioloxone.transport.rules.plan_dial` lets the adopted
  scheme decide the websocket's scheme, with the TLS hostname rebuild a
  separate later step (`tls_dial_target`). Pinned by `redirect-001`/`-002`
  of `docs/spec/vectors/transport.json` and end to end by
  `tests/transport/test_session_edges.py::test_a_probe_redirect_is_adopted`
  (a plain-HTTP redirect, fake only). The check itself is unchanged and open.

### F#12. `killtoken` form for JWT tokens — owned by A.4

- **Helper:** the kill command builder — the one call site of
  `jdev/sys/killtoken/{tokenHash}/{user}` with `tokenHash = HMAC(key, token)`
  (`docs/spec/auth.md` §4.8; the hash is mandatory per [D v16 p. 32], and
  §4.8's never-kill rule is the policy this command must never escape). The
  transport call site on entry removal arrives with A.7.
- **The doubt:** [I] a token is killed on entry removal using the documented
  HMAC form. Whether it also cancels SHA256 JSON-web tokens (JWT) is
  unconfirmed — an earlier client is recorded as sending the raw token here
  instead [X], and the Miniserver answers `Code 200` either way, which proves
  nothing.
- **Test (owner runs it):** remove the integration (or run the kill against
  a dedicated test token the owner created), then open the Miniserver's
  token list in Loxone Config.
- **Pass:** the token is gone from the list.
- **Fail:** the token survives — A.4 must add the JWT-aware kill form.
- **Why it matters:** abandoned tokens accumulate on the Miniserver and each
  one is a credential that keeps working.
- **Result:** open

### F#20. LoxLIVE broadcast discovery — owned by A.15

- **Helper:** the discovery-reply parser of the CLI's probe — the single
  place a UDP 7070 reply line is turned into address and port (work package
  A.15 owns the discovery surface; no `docs/spec/` section covers discovery,
  so the reply format below is [X] until a capture lands here).
- **The doubts:** [X] (1) whether a *current* Miniserver's UDP 7070 reply
  still matches the long-known format `^LoxLIVE:<version> <ip>:<port> (Mac …)`,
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
- **Fail/adjust:** reply format differs → fix the reply parser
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

- **Dated note (2026-11-03, WP-G.11):** 477 stays **another client's
  vocabulary**: no Loxone document names it - only lxcommunicator's code
  handles it, which is exactly what this entry doubts. auth.md 4.7 keeps
  the member marked unverified and routes it to the same dead-token
  branch as the used-up 401 (rows `token-check.477`,
  `refreshing.477` + their vectors), and this entry stays the single
  place to extend or retire that set.

### LC-A.4-1. Refresh schedule and permission 4 on the house — owned by A.4

- **Helper:** the refresh point (`min(0.9 × remaining, 1 day)`, evaluated on
  an injected clock) and the fixed requested permission — `docs/spec/auth.md`
  §4.6 (refresh policy) and §4.2 (permission 4, owner decision D7): the two
  constants that decide when the machine asks `refreshjwt` and with what
  permission.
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
  validity) or permission 4 silently degrades to hours → retune the refresh
  point and the requested permission (`docs/spec/auth.md` §4.6 and §4.2 —
  the two named knobs; nothing else changes). If instead the Miniserver
  rejects *our* zero-padded commands (401 when a command is sent, not at
  auth), the padding assumption is wrong: the reply-side padding shape is
  [X]-implied only (`docs/spec/auth.md` §7.3 "zeros out, tolerant back"),
  never observed by this library; the switch points are exactly the
  client cipher's zero padding (§7.1–7.3, [D p. 26 + X]) and the one
  reply-padding function (§7.3, [R]).
- **Why it matters:** the whole D7 promise (weeks-long token, one
  re-auth per install) rests on these two values; a wrong cadence means
  either reconnect storms or tokens that expire under load.
- **Result:** open

### LC-A.4-2. First connect after an HA restart: token reuse without the password — owned by A.4

- **Helper:** the token-auth branch of the auth state machine — the
  startup pass over a stored token (`docs/spec/auth.md` §1 sequence,
  §4.4 re-use, §4.7 invalid-token policy, §4.10 state list) [D p. 29/31,
  R4 §5 M11 — check, do not blind-refresh].
- **The doubt:** [I] we assume a restarted integration reuses the
  persisted token through the stored-token command (`authwithtoken`)
  instead of logging in with the password again. No observation record
  here holds a startup connection log for a client of this shape, so the
  whole sequence — including which key request precedes each token
  command — is unobserved.
- **Observe first (read-only):** with debug logging on, restart Home
  Assistant (or reload the entry) once with a valid stored token.
- **Test (owner runs it):** read the redacted command log of the first
  connection: expected order `keyexchange`, `getkey`, `authwithtoken`
  (`docs/spec/auth.md` §4.4 and §4.4a: `checktoken` is **not** on this
  path — sent before authentication the Miniserver answers it `400` — and
  every token command rides its own fresh key request); *no* `getkey2`,
  no `getjwt` and no password hash on this path. Record how many `getkey`
  requests precede the `authwithtoken`, never their values.
- **Pass:** that exact order, session reaches authenticated, no
  `TokenChanged` (token unchanged). A `400` or any code other than
  `401`/`477` on `authwithtoken` counts as a **pass of the token rule**
  only if the token is still in the store afterwards: S-15 keeps the token
  on every code except `401`/`477` and fails the pass as retryable
  instead.
- **Fail:** `authwithtoken` is answered unexpectedly (error codes other
  than 401/477, or a hang) → the one branch that decides what happens to a
  rejected token — drop it, never kill it, exactly one password login
  (`docs/spec/auth.md` §4.7) — is the single place to adjust; if
  `authwithtoken` needs the plain, unencrypted form on some firmware, that
  is a per-command encryption flag in the token pass (§1.1, §7.2), not a
  rework.
- **Why it matters:** every HA restart hits this path; if it silently
  falls back to password login, permissions pile up and users with
  password-less token-only configs (post-10.2 setups) cannot connect.
- **Result:** open

### LC-A.5-1. The auth corners the fake has to invent — owned by A.5

- **Helpers:** the fake-server knobs `auth_deadline`, `token_ttl` /
  `max_token_ttl`, `enforce_salt_registration`, `require_visu_challenge` and
  the synthetic token builder — `docs/spec/testing.md` §3 (the knobs that
  deviate from firmware on purpose) and §2 (the rules the fake honours);
  each doubt below is one knob, never a hidden guess.
- **The doubts:** the fake must answer in the corners the documents leave
  open, and each one is a config knob rather than a hidden guess. (1) [I] how
  many seconds an unauthenticated socket gets before the `420` and the close
  (R4 §2.1 gives the code, not the number); (2) [I] the lifetime firmware
  hands out when a `getjwt` asks for none, and whether it clamps a requested
  one; (3) [I] whether firmware reads a JWT's claims at all — the fake's
  token is a synthetic three-part string; (4) [I] whether firmware keeps a
  salt counter, i.e. refuses an `enc` command whose salt it never announced;
  (5) [I] what a visualisation-password command answers when no
  `getvisusalt` challenge is outstanding (the fake: `500` over `ios`, `401`
  for `checkuservisupwd`); (6) [I] whether a plain `jdev/sps/io` write to a
  control the structure marks `isSecured` is refused (the fake accepts it, so
  no test may rely on a refusal).
- **Observe first (read-only):** open a socket with debug logging on and
  never authenticate: note the seconds until the close and the close code.
  Then log in once and note the expiry the device reports for the token it
  just issued — the duration, never the token.
- **Test (owner runs it):** one unauthenticated socket left idle; one login
  with a requested lifetime longer than a day; one `enc` command carrying a
  salt the device never announced (an old capture note already shows the
  exchange, so this may be a read of a capture rather than a write to the
  house).
- **Pass:** the numbers land near the fake's defaults (5 s deadline, 24 h
  issued lifetime, a clamp at 7 days, no salt counter, `500`/`401` for a
  challenge-less visualisation command) — the entry settles and the knobs
  keep their defaults.
- **Fail:** set the observed value in the matching knob
  (`auth_deadline=`, `token_ttl=`, `max_token_ttl=`,
  `enforce_salt_registration=True`, `require_visu_challenge=True`) and record
  the number here; a refusal for (6) is a change in the fake's `io` handler,
  and A.6 must then treat a plain write to a secured control as a failure
  rather than a success.
- **Why it matters:** every one of these decides whether the library's
  reconnect, refresh and secured-command tests are testing firmware or
  testing the fake.
- **Result:** open
- **Dated note (2026-11-04, WP-G.12):** items 5 and 6 are now specified
  on the kit side, so an owner run of this check reads a stated
  expectation instead of a hidden default. Item 5: `docs/spec/testing.md`
  §2 states the challenge-less answers — `Code 500` over `ios/…`,
  `Code 401` for `checkuservisupwd` — and §3's `require_visu_challenge`
  row says plainly that the knob relaxes **only** the fake's own challenge
  bookkeeping, never those answers. Item 6: §2 states that a plain
  `jdev/sps/io` write to a control marked `isSecured` is accepted by the
  fake and changes nothing, so no kit test may rely on the refusal, and
  the refusal a test does assert is the client's own
  (`docs/spec/transport.md` §5.1 raises before sending, §5.3's
  `secured_command` is the only secured write). No new knob was added for
  either item and the Fail branch is unchanged: a refusal observed for
  item 6 still means the fake's `io` handler changes and the plain write
  becomes a failure. The four doubts of items 1–4 keep their existing
  knobs; nothing in this note settles a hardware question.

### LC-A.5-2. Which tables follow `enablebinstatusupdate`, in what order — owned by A.5

- **Helper:** the fake's initial-table choice — which tables follow the
  subscribe command and in what order (`docs/spec/testing.md` §3, the
  `initial_tables` knob; the frame form is `docs/spec/protocol.md` §5, the
  acknowledgement `docs/spec/transport.md` §3.5).
- **The doubt:** [D v16.0 p. 22] lists the status tables; it does not say
  which of them a given Miniserver sends after the subscribe command, in what
  order, whether one it has nothing for is announced empty, or whether the
  `Code 200` acknowledgement is on the wire before the first table frame. All
  four are [I], and A.6 will build its "initial state applied" transition on
  them.
- **Observe first (read-only):** A.15's `record` against the house, or an
  old debug capture that covers the first second after subscribing.
- **Test (owner runs it):** list the header identifiers in arrival order
  after `enablebinstatusupdate`, with the ack's position relative to the
  first header frame, per generation (Gen 1, Gen 2, Go).
- **Pass:** value then text, ack first, no empty table announced — the
  fake's default needs no change and this entry settles.
- **Fail:** pass the observed tuple to `initial_tables=` (any order, any
  subset of value/text/daytimer/weather) so the fake reproduces the device
  under test; if the ack arrives after the tables, say so here — that is an
  expectation A.6 must implement, not something the fake should hide.
- **Why it matters:** a client that counts the wrong number of tables either
  waits forever for a table that never comes or reports a stale state as
  confirmed.
- **Result:** open
- **Dated note (2026-11-04, WP-G.12):** the four doubts of this entry now
  have one knob each in `docs/spec/testing.md` §3, so a Fail observation
  maps to exactly one flip and no test author has to guess which knob
  carries which half: `initial_tables` (which tables and in what order),
  `announce_empty_tables` (whether a table with nothing in it is announced
  at all — the announcement is the exact zero-length header alone), and
  `ack_after_tables` (whether the `Code 200` precedes the first table
  frame or follows it). The transport-side consequence is one predicate:
  `initial_tables_complete(acked, arrived, now, window)` of
  `docs/spec/transport.md` §3.5 takes the acknowledgement as an explicit
  input, and `docs/spec/vectors/transport.json` (`initial-*`) pins it —
  `initial-005` is the no-ack case, `initial-006` the window-expired-with-nothing-arrived case.
  The scenario `kit-empty-table-window` and `kit-ack-after-tables`
  (`docs/spec/testing.md` §9.3) drive the two new knobs end to end. If the
  capture shows value-then-text with the ack first and no empty
  announcement, this entry settles and all three knobs keep their defaults.

### LC-A.6-1. Remote Connect on firmware 17: does `getip` answer the documented shape, and does the session connect? — volunteer wanted (a Gen 2 reachable through Remote Connect), owned by A.6

- **Helper:** `resolve_remote` and its pure readers `remote_connect_getip_target`,
  `remote_connect_redirect_target` and `clouddns_target`, then
  `tls_dial_target` (`docs/spec/transport.md` §2.6).
- **The doubt:** [D R4 §2.3] Remote Connect answers
  `connect.loxonecloud.com/{snr}/getip?snr={snr}` with a JSON object whose `url`
  is the device and `connect.loxonecloud.com/{snr}` with a 307 to the same
  place; neither answer has been recorded here, nor whether the target is a
  bare IP (rebuilt as the dyndns hostname) or already a hostname. The owner's
  Gen 1 cannot be reached this way.
- **Observe first (read-only):** with a volunteer's serial, fetch both URLs
  once and record the status, the JSON keys and the shape of the target (IP or
  hostname, port) — redacted: no serial, no address.
- **Test (volunteer runs it, after the owner's go):** build a
  `MiniserverClient(session, "", user=…, password=…, remote_serial=<serial>)`,
  `await connect()` and `await start_updates()`, then `close()`.
- **Pass:** the session reaches `CONNECTED` through the `getip` step.
- **Fail:** record which step answered and what it carried; the change is in
  the one reader of that step.
- **Why it matters:** a remote-only installation cannot be set up at all.
- **Result:** open

### LC-A.6-2. Re-observe F#10 on aiohttp: does the keepalive alone keep a quiet socket alive for 24 h? — owner, read-only (the house), owned by A.6

- **Helper:** `WebsocketChannel` — `heartbeat=None` (no library ping), the
  30 s keepalive loop and the 90 s watchdog (`docs/spec/transport.md` §6.2,
  §6.3; `aioloxone.transport.tuning`).
- **The doubt:** [I] F#10 was observed on the earlier websocket stack; the
  aiohttp channel is new code. Whether an intermediary or the Miniserver drops
  a socket whose only traffic is Loxone's keepalive is unverified on it.
- **Test (owner runs it, read-only):** run A.15's `aioloxone raw` (or any
  `connect()` + `start_updates()` script that sends no command) against the
  house for 24 h with DEBUG logging; count pass endings by close code
  (`wait_ended()`), especially 1011, and watchdog endings.
- **Pass:** no unexplained ending; every keepalive answered.
- **Fail:** record the close codes and the time between them; the flip is one
  websocket option (an explicit heartbeat above 30 s), never a shorter
  keepalive.
- **Why it matters:** a quiet house is the normal case; silent drops mean
  stale entities until the watchdog fires.
- **Result:** open

### LC-A.6-3. Which port does a no-choice TLS upgrade dial? — owner or volunteer, read-only (a Gen 2 with `httpsStatus` 1), owned by A.6

- **Helper:** `tls_port_for_upgrade` (`aioloxone.transport.rules`), called by
  `plan_dial` (`docs/spec/transport.md` §2.3).
- **The doubt:** [I] when the address carries no scheme, `ssl=None`, and the
  plain-HTTP probe reports `httpsStatus` 1, the device's HTTPS port is not in
  the probe. The helper dials 443 whatever port answered the probe; a
  port-forwarded installation may serve TLS elsewhere.
- **Observe first (read-only):** on a Gen 2 reached on a non-default plain
  port, note the probe's `httpsStatus` and the port its HTTPS answers on.
- **Pass:** HTTPS answers on 443 (or the installation is only reached on 80).
- **Fail:** record the observed pair; the helper is the one place to change.
- **Why it matters:** a wrong port turns "TLS available" into a failed setup.
- **Result:** open

### LC-A.7-1. Does a user change close the socket with 4004/4005, and does the stored token reconnect cleanly? — owner, read-only on the HA side (Loxone Config needed), owned by A.7

- **Helper:** `CLOSE_POLICY[4004]` / `CLOSE_POLICY[4005]` — the row
  `PROMPT_RECONNECT` of `aioloxone.transport.policy` (`docs/spec/transport.md`
  §7.4): reconnect from attempt 0 (`reset_backoff`), stored-token path, no
  extra event.
- **The doubt:** [I] the meanings are documented [D v16 p. 35], but no close
  4004/4005 has ever been recorded here, nor whether the stored token still
  authenticates afterwards. The action is a client decision (auth §8.1 note).
- **Test (owner runs it):** with A.15's `aioloxone raw` (or any
  `run()` script that sends no command) connected with DEBUG logging, change
  the password of a **different** Loxone user in Loxone Config and save to the
  Miniserver; then change something on the connected user itself (not its
  password).
- **Pass:** each change closes the socket with 4004 (resp. 4005); the log
  shows one `close 4004/4005` line and a reconnect within about a second
  through `authwithtoken`, no `getjwt`, one `RECONNECTING` and one `CONNECTED`.
- **Fail:** record the close code (or none), the delay and whether the token
  was refused; the change is the one row.
- **Why it matters:** a household editing users in Config should never see the
  integration ask for credentials, nor wait minutes.
- **Result:** open

### LC-A.7-2. What does a firmware update look like on the wire? — owner, read-only (next firmware update of the house), owned by A.7

- **Helper:** `CLOSE_POLICY[4007]` — the row `FIRMWARE_UPDATE` (60 s floor,
  `ConnectionChanged(RECONNECTING, reason="firmware-update")`).
- **The doubt:** [I] whether the Miniserver sends close 4007 before it goes
  down, how long it is gone, whether it answers 503 / out-of-service or 401s
  while it boots (LC-R.2d-2), and whether the structure changes.
- **Test (owner runs it):** keep `aioloxone raw` connected with DEBUG logging
  through the next firmware update started from Loxone Config. Record only:
  the close code, the time from close to the first accepted pass, the codes of
  the refused passes, whether `StructureChanged` fired. No payloads.
- **Pass:** a 4007 close, quiet retries at ≥ 60 s, one reconnect after the
  update, no `AUTH_REQUIRED`.
- **Fail:** record the observed sequence; the floor and the row are the two
  places to change.
- **Why it matters:** firmware updates are the one planned outage every house
  has; the integration must ride them out without a repair.
- **Result:** open

### LC-A.7-3. Slots full: close 4008 or LL 901, and when does a slot free up? — volunteer or a bench with many clients (not the house), owned by A.7

- **Helper:** `CLOSE_POLICY[4008]` / `LL_POLICY[901]` — the row
  `SLOTS_EXHAUSTED` (back off, `SlotsExhausted` once per outage).
- **The doubt:** [D/I] the codes are documented [D v16 p. 34–35, R4 §2.1], but
  which one a full Miniserver actually sends to a new websocket, at which step,
  and whether the back-off ever gets a slot back are not observed.
- **Test (volunteer runs it):** on a bench Miniserver, open websocket clients
  until a new one is refused; then start the library's client with DEBUG
  logging; close one of the others after a few minutes.
- **Pass:** the refusal is 4008 or 901 at a step the policy reads; one
  `SlotsExhausted`; the client connects within one back-off step after a slot
  frees.
- **Fail:** record the step and the code; the classification in
  `policy.classify` is the one place to change.
- **Why it matters:** a house with many apps open must not see the integration
  give up, nor flood the Miniserver.
- **Result:** open

### LC-A.7-5. Does a Loxone Config deploy reach a live session within a minute? — owner, read-only on the HA side (Loxone Config needed), owned by A.7

- **Helper:** the `modifications` watch of `MiniserverClient`
  (`_signals_modification` → `_recheck_structure`, `docs/spec/transport.md`
  §7.7) and the per-pass version-token comparison; companion of
  **LC-F.12-4** (whether a deploy pushes anything at all).
- **The doubt:** [D] `globalStates.modifications` is documented for
  "structural changes made via API (not via Loxone Config)" [D v17 p. 11]; a
  Config deploy may push nothing on the live socket and be noticed only at the
  next pass — which, on a healthy socket, can be days away.
- **Test (owner runs it):** with `aioloxone raw` connected and DEBUG
  logging, deploy a trivial change (rename one test control) from Loxone
  Config. Record: whether the `modifications` state moved, whether the deploy
  closed the socket (and with which code), and the time until
  `StructureChanged`.
- **Pass:** `StructureChanged` within one minute, by either path.
- **Fail:** record what arrived; a bounded detection delay is the opt-in
  interval of CG-G10-11, the owner's call — the library polls nothing on its
  own.
- **Why it matters:** a renamed or added control must reach Home Assistant
  without a reload.
- **Result:** open

### F#21. NfcCodeTouch `codeDate` format and auth-event trigger — owned by A.10/B.11

- **Helpers:** the credential-state rule set and its value redaction
  (`docs/spec/structure.md` §7, SR-7.1/SR-7.2 — one list, shared with the
  structure layer so the two cannot drift); the timestamp converter and the
  auth-event trigger of the `NfcCodeTouch` control
  (`docs/spec/controls/access-security.md` §NfcCodeTouch — one named
  converter taking the unit as an argument), and the integration's event
  entity (B.16).
- **The doubts:** (1) [D] the *Structure File* v17 documents the reader's
  `codeDate` state as a **Unix-millisecond** timestamp, `0` meaning "nothing
  yet" (§NFC Code Touch 3855-3861; `historyDate` the same, while a history
  entry's `ts` is a plain unix timestamp — seconds by contrast, [I]) — as
  recorded in `docs/spec/controls/access-security.md` §NfcCodeTouch;
  (1b) [I] whether firmware really writes that form is unobserved: the raw
  value has never been captured unredacted here, and the converter still
  accepts an ISO-8601 text stamp as a fallback; (2) [I] "an authentication
  happened" inferred from a *change* of `codeDate` cannot distinguish the
  initial state push after (re)connecting; (3) [I] the `events` text may
  echo the typed code (that is why it is in the credential rule) — never
  observed unredacted.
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
- **Fail:** a different date form → fix the one timestamp converter of the
  control (A.10); if `lastid`/`events` is the reliable marker, change the
  trigger there; if a credential value leaks anywhere, fix the
  credential-state rule set or its applier, not the callers.
- **Confirmed meanwhile:** `lastcode`/`lasttag` are treated as
  credentials and are not published as state, attribute or event payload
  (the credential half of this entry, carried over as its settled half);
  this repo enforces the rule in `tests/structure/test_index.py`.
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
- **Note (2026-11-04, WP-G.14):** Superseded helper pointers: the lock parse and the writability rule are owned by `docs/spec/structure.md` §6 (Locks and restrictions), pinned by `docs/spec/vectors/structure-locks.json`; the refusal before sending is named by `docs/spec/transport.md` §5.7 (a locked control raises its error before anything is sent). This note supersedes the Ported-module paths; the doubt and the test stand.

### LC-A.15-1. Does `aioloxone discover` find the house Miniserver on the LAN? — owner, read-only, owned by A.15

- **Helper:** `aioloxone.discovery.parse_discovery_response` — the single
  place a LoxLIVE reply line is turned into address, port and MAC; the probe
  is `aioloxone.discovery.discover(timeout)` (re-run of **F#20**).
- **The doubts:** [X] (1) whether firmware 17 still answers the UDP 7070
  probe with a line starting `LoxLIVE:` that names `<ip>:<port>` and
  `(Mac …)`; (2) whether the port in the reply is the HTTP service port;
  (3) whether the broadcast reaches the Miniserver from the owner's usual
  client host (VLAN, Docker, Wi-Fi isolation).
- **Observe first (read-only):** on the house LAN, from the host that will
  run Home Assistant, run `uv run python -m aioloxone discover --format json`.
  Nothing but one zero byte to UDP 255.255.255.255:7070 is sent.
- **Test (owner runs it):** compare the reported address and port with the
  Miniserver's known address; run it once more from a host on another VLAN
  (or a Docker bridge container) and note the outcome.
- **Pass:** the house Miniserver's address and HTTP port are reported (MAC
  optional) within ~2 s; across a VLAN or bridge the probe reports nothing
  and exits 3 ("nothing answered"; 2 is a usage error), without an error.
- **Fail/adjust:** a reply that does not parse → record its *shape* (not its
  values) here and fix `parse_discovery_response`; a port that is the
  discovery port → stop taking the port from the reply.
- **Why it matters:** the integration's setup form (WP-B.4) prefills from
  this probe; a wrong prefill is the first impression of the project.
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
- **Note (2026-11-04, WP-G.13):** the entry's scope widened with
  `docs/spec/structure.md` SR-6.4's side split. Two things this survey
  should now also settle when a marked project is found: (a) whether a
  control marked read-only for *external* connections carries **only**
  bit 5 or bits 1 and 5 together — the spec's per-side reading (bit 1
  gates local, bit 5 gates external, never "either of 1/5") is [I] until
  seen; and (b) what firmware itself does on the wrong side — a local
  command to an external-read-only control is *allowed* by the spec's
  library-side check, and whether the device nonetheless refuses is
  unobserved. Library behaviour on a side the caller cannot name
  (`is_writable(..., external=None)`, SR-6.4) is prescriptive and needs
  no observation: it refuses when either read-only bit is set.
- **Result:** open (needs a volunteer project with marked blocks; the
  owner's house has none)
- **Note (2026-11-04, WP-G.14):** Superseded helper pointer: the restrictions bit map and the writability decision are owned by `docs/spec/structure.md` §6 (Locks and restrictions) and pinned by `docs/spec/vectors/structure-locks.json`; `is_writable` there takes the external/internal side input. This note supersedes the Ported-module paths; the question stands.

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
- **Note (2026-11-04, WP-G.14):** Superseded helper pointer: the consumer of the *streamed* pair is `docs/spec/controls/system.md` §Sun times — two named unit constants are the flip points, pinned by vectors `ctl-sy-001` and `ctl-sy-003` of `docs/spec/vectors/controls-energy-audio-weather-system.json`. This note supersedes the Ported-module path; the uuid side of the question and this entry's test stand.

### LC-A.3-1. Which info-bit do firmware 17 gateways set for "estimated"? — owned by A.3 (A.6 feeds it)

- **Helper:** the estimated-flag helper and its single bit constant —
  `header_is_estimated(info)` (`docs/spec/protocol.md` §2.4; replacement of
  an estimated header by an exact one is §2.5).
- **The doubt:** [D/I] the published document states “1st Bit: Estimated”
  for the header info byte (*Communicating with the Miniserver* v16.0
  p. 20) and this library follows it (`info & 0x01`); an earlier client is
  recorded as testing **bit 7** for the same flag [X]. Estimated headers are
  sent by gateway setups, and no captures of one
  exist here; the v17 PDF could not be fetched during an earlier spec pass
  (the Loxone CDN answered 403 for every v17 URL, both plain and via a
  proxy — also plausible fallout of the October 2026 cyberattack on
  loxone.com), so neither the exact v17 wording nor a live observation
  backs the bit yet.
- **Observe first (read-only):** a Gen 2 cluster or Air project uplink is
  required (the maintainer's Gen 1 is not a gateway). Capture the raw
  binary websocket messages while a bulk status push runs (opening the
  Lox App config view triggers one); look at the info byte of headers
  whose declared length is visibly wrong for the body that follows.
- **Test (owner runs it):** record `info` of the first header of a large
  push (a structure download works): `info & 0x01` set on a header that
  is then replaced by an exact header confirms bit 0; `info & 0x80`
  instead confirms bit 7, the earlier client's reading [X]. Redacted log
  excerpt only (no token, no IP).
- **Pass:** bit 0 observed, or the v17 document text quoted verbatim.
- **Fail:** bit 7 observed — flip the estimated-flag constant in
  `header_is_estimated` (one constant) and note it here.
- **Why it matters:** a missed estimated header makes the decoder wait for
  the wrong body length; every later frame misparses until reconnect.
- **Result:** open

### LC-A.3-2. Does firmware 17 send identifier 4 (daytimer table) in the v16 layout? — owned by A.3

- **Helper:** the daytimer-table decoder (`docs/spec/protocol.md` §5.3; the
  record layout is pinned by `docs/spec/vectors/tables.json`).
- **The doubt:** [D→O] the layout is documented (uuid, float64 default,
  int32 count, count × 24-byte timers; v16.0 p. 22) and the corpus entry
  `tests/corpus/tables-daytimer` is synthetic — no real capture of
  identifier 4 exists and nothing in this repository has ever decoded the
  table, so nothing has observed it on firmware 17 either. R4 §2.7 flags
  the daytimer push as the least-exercised table.
- **Observe first (read-only):** a project with at least one Day Timer
  control; run `aioloxone raw` (or a debug-logged subscribed session)
  across a schedule change and capture the identifier-4 payload hex.
- **Test (owner runs it):** decode the captured payload with the daytimer
  decoder; the timer minutes must match what the Lox App
  shows for that control, and the record must consume exactly
  `24 + 24 × count` bytes.
- **Pass:** uuids, default value and timer minutes decode plausibly and
  the record consumes the whole frame.
- **Fail:** fields shift — a new leading word or a wider timer record;
  adjust the daytimer record layout in its one struct and note the firmware
  here.
- **Why it matters:** a silently misdecoded table shows wrong schedules in
  the integration, and the misparse would end the table at the first bad
  record instead of raising.
- **Result:** open

- **Dated note (2026-11-03, WP-G.11):** the daytimer vectors now pin the
  v16 read this entry doubts - a 28-byte record header (uuid 16 +
  float64 default + int32 count) followed by 24-byte entries, with
  count 0 a LEGAL empty table (`vectors/tables.json`
  `daytimer-zero-count`, assembled with `struct.pack('<d',0.5) +
  struct.pack('<i',0)` after the raw 16 uuid bytes and re-read twice).
  If firmware 17 sends another layout, those vectors and the decoder
  move together - this entry decides.

- **Dated note 2 (2026-11-03, WP-G.11, T-62):** the record-size formula
  in the test above, `24 + 24 x count`, understates the header: v16 p.
  22 gives uuid 16 + float64 default 8 + int32 count 4 = **28** bytes
  before the 24-byte entries, so a record consumes `28 + 24 x count`.
  `vectors/tables.json` already uses the corrected sizes.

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
- **Note (2026-11-04, WP-G.14):** Superseded helper pointer: the protocol-side flip point and the raw field ownership are named in `docs/spec/protocol.md` §5 (weather table); the consumer side is `ForecastEntry.time` in `docs/spec/controls/weather.md` §Timestamps (LC-A.12-5). This note supersedes the Ported-module path in the Helper line; the question, the test and the Pass/Fail pair stand.

- **Dated note (2026-11-03, WP-G.11):** the timebase vectors now pin the
  per-entry raw pass-through (`weather-entry-time-*`) and the 2009-base
  ceilings - signed int32 tops out at 2077-01-19T03:14:07Z (2^31 - 1
  s; earlier prose in this family conflated 10^9 with 2^30 and said
  "about 2076" - corrected in protocol.md 9.1, T-61), `lastUpdate`'s
  uint32 at 2145-02-07T06:28:15Z. `weather_entry_time()` stays the one
  belief switch-point this entry settles.

### LC-A.10-1. Gate stop, gate positions and the lamelle jitter delta — owned by A.10 (blocks B.8 on hardware)

- **Helpers:** the gate stop builder, the gate position builder and the
  slat (lamelle) delta builder — `docs/spec/controls/shading.md` §Gate and
  §Jalousie; each is the single flip point for its command string.
- **The doubts:** (1) [X, F#34] a Gate answers `stop`, not the
  `FullStop`-of-the-Jalousie-table spelling — one reporter's gate, reported
  as another client's behaviour, never confirmed here; (2) [I]
  `manualPosition/{0-100}` on a Gate counts like the Jalousie *without* the
  open-percent inversion — the Gate section [D SF 2855-2873] documents **no**
  position command (absence; the command string is known only from that
  earlier client's behaviour [X]; `moveToPosition` is the *Window* command
  [D SF 6192]);
  (3) [I, prior field note] `manualLamelle` deltas are clamped to
  0.005 — an earlier client refused to send a delta above 0.009 after a slat
  ran away; the safe bound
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

- **Helper:** the Window stop builder — `docs/spec/controls/shading.md`
  §Window.
- **The doubts:** [X, two earlier user reports] some drives *reopen* when
  sent `stop` mid-travel (stop answered with the opposite travel on one
  reporter's chain-driven window); an earlier client therefore removed the
  Window stop for those drives. This library returns `stop` unconditionally:
  the command itself is
  documented [D SF 6198-6199, "Stop movement", since Miniserver 11.3];
  what stays [I] is that it halts, rather than reverses, every drive.
- **Observe first (read-only):** none beyond normal push traffic.
- **Test (owner runs it):** start a window opening and send `stop`
  mid-travel; read `active`/`position` back; repeat on the drive type those
  reports named (a chain drive).
- **Pass:** the slat/chain halts and stays put.
- **Fail:** travel continues or reverses → hide stop behind a per-drive
  flag in `window_stop_command` (one place) and note the drive type here.
- **Why it matters:** B.8 offers stop on every cover entity; a stop that
  reopens the window is worse than no stop.
- **Result:** open

### LC-A.10-3. WindowMonitor `windowStates` value table — owned by A.10

- **Helpers:** the `windowStates` decoder and the contact list it indexes —
  `docs/spec/controls/shading.md` §WindowMonitor (bit table, the
  position-over-lock precedence, the counters).
- **The doubt:** [D + I] the code table itself is documented — one integer per
  contact in `windows` order, `0`/none unknown-or-offline, `1` closed, `2`
  tilted, `4` open, `8` locked, `16` unlocked [D SF 6227-6240]; what stays a
  reading is the bare `8`/`16` case (a lock bit with no position bit read as a
  *closed* lockable door: one reporter's observation, F#24) and whether any
  field device answers a wider or shifted table at all — never observed here.
- **Observe first (read-only):** with a WindowMonitor installed, open,
  tilt and lock one monitored window and watch the pushed
  `windowStates` string.
- **Test (owner runs it):** record the raw string in each physical
  position and compare against the decoded contacts.
- **Pass:** every observed code decodes to the physical position (and
  unknown codes stay `None`, never a guess).
- **Fail:** shifted or wider code table → replace the bit table and its two
  position/lock reads in that one decoder (§WindowMonitor: any other code
  table observed in the field replaces this one); report the observed
  set here.
- **Why it matters:** wrong decoding reports an open window as closed —
  a safety-relevant sensor reading.
- **Result:** open

### LC-A.10-4. NfcCodeTouch history/event payloads — owned by A.10/B.11 (cross-check rides on F#21)

- **Helpers:** the timestamp converter (unit as argument), the history-list
  parser and the parsed access record — `docs/spec/controls/access-security.md`
  §NfcCodeTouch (`nfc_timestamp`, `nfc_access_events`).
- **The doubts:** [D SF 3855-3861, 3897-3945] the timestamps are Unix
  milliseconds (`codeDate`/`historyDate`) and Unix seconds (`events.ts`)
  — mixed bases in one control; [I] the *raw wire format* (epoch number vs
  ISO text) has never been captured unredacted — the earliest notes for it
  come from another client's field use [X], not from an observation here;
  [I] the `events`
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
- **Note (2026-11-04, WP-G.14):** Terminology and evidence correction (finding T-58): the seconds reading belongs to the *history* entry object — the `history` command's JSON array — and the field is `ts`, **not** `events.ts`: `events` is the credential state of F#21 and not the history record's carrier. *Structure File* v17 §NFC 3902-3903 describes `ts` only as "unix timestamp in utc" — **no unit is stated**. The seconds reading is therefore [I] under this entry (owned by `docs/spec/controls/access-security.md` §NfcCodeTouch, one converter with a unit argument); the millisecond readings for `codeDate`/`historyDate` stay [D 3855-3861]. This note retags and renames; the text above stands.

### LC-A.10-5. Tracker `entries` separator and delivery — owned by A.10

- **Helpers:** the Tracker entry splitter and the parsed entry list —
  `docs/spec/controls/access-security.md` §Tracker (`tracker_entries`).
- **The doubts:** [D SF 5811-5820] entries are pipe-separated with
  `\x14` for newlines inside one entry; [X, F#17 field report] some firmware
  delivers a JSON *array* string instead — seen in another client's field
  traffic, never here; both forms are accepted. [I] whether the separator is
  user-definable in Config (one project was reported using `;`).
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

- **Helpers:** the secured-details reply parser (its flat-`streamUrl`
  guess), the stream-url resolver, the v2 stream-address builder, the bell
  predicate and the missed-ring stamp list — `docs/spec/controls/intercom.md`
  §Secured details and §States (`parse_secured_details`,
  `resolve_stream_url`, `stream_url_from_address`, `bell_active`,
  `parse_last_bell_events`).
- **The doubts:** (1) [I] the wire envelope of the
  `jdev/sps/io/{uuid}/securedDetails` reply has never been captured here
  — the parser's one guess is "top-level `streamUrl` means the payload
  *is* the video info"; (2) [X homebridge-loxone-proxy, verification
  debt 6] the v2 stream path `http://{address}/mjpg/video.mjpg` is not
  in the structure file; (3) [D SF 3510-3513 → I] `lastBellEvents`
  stamps carry no timezone — local wall time is assumed, the library
  deliberately keeps the raw strings, and "oldest first" rests on the
  document's ascending example alone; (4) [I] the bell threshold 0.5 (the
  one threshold constant, `docs/spec/controls/intercom.md` §States) — the
  reading comes from another client's field behaviour [X]; values other
  than 0/1 have never been observed.
- **Helpers (continued):** the `answers` decoder —
  `IntercomV2.answers(value)` with `IntercomV2.answers_state_uuid`
  (`docs/spec/controls/intercom.md` §States).
- **Observe first (read-only):** on a project with an Intercom Gen 2,
  subscribe to the `answers` state and report the **shape** of what the
  text table delivers (JSON array, JSON object, plain text, an object with
  an `answers` key — never the content, rule 2) alongside the `address`
  state, and fetch the built stream URL once (owner judgment — it leaves
  the LAN only if Remote Connect is in play).
- **Test (owner runs it):** ring the door once; report whether
  `bell_active` fired on exactly the push, `resolve_stream_url` produced
  a working image URL (placeholder replaced or plain URL as-is) and
  whether the raw `securedDetails` reply needed the flat-payload guess
  (report its *shape*, never its values — rule 2) and whether
  `parse_last_bell_events` lists the stamps in the raw string's order
  once more than one missed ring exists (newest first, or unsorted?).
- **Pass:** one ring → one rising edge; the resolved URL serves a frame;
  the documented `{videoInfo, audioInfo}` envelope parses without the
  guess; with several rings the raw string is oldest first; the `answers`
  state decodes from `IntercomV2.answers(state)` — the `StateValue` the
  subscriber receives, or its `.value` — into one text per answer the app
  lists.
- **Fail:** a different envelope → tighten `parse_secured_details` in
  one place and delete the guess; a different stream path → fix the v2
  stream suffix inside `stream_url_from_address` (one constant); stamps in
  UTC → say so here and convert in the
  caller that needs an instant; newest first → fix the docstring of
  `parse_last_bell_events` (it preserves input order, so no code
  change); an `answers` payload shape the decoder does not read → add that
  shape to `_answer_entries` and nowhere else.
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
- **Note (2026-11-04, WP-G.14):** Superseded helper pointer: the flip point is `storage_percent` named in `docs/spec/controls/energy.md` §Meter, pinned by `ctl-en-001…003` of `docs/spec/vectors/controls-energy-audio-weather-system.json`. This note supersedes the Ported-module path; the question stands.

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
- **Note (2026-11-04, WP-G.14):** Superseded helper pointer and current default: the decode sites are named in `docs/spec/controls/energy.md` §PowerUnit and §LoadManager and the IRCv2 masks in `docs/spec/controls/climate.md` §IRoomControllerV2 (capabilities row); vectors `ctl-en-005/010` and `ctl-cl-032`. The library default for every 1-based "Bit n"/"N Bit" list with no bit 0 is now `1 << (n − 1)`, following the document's own convention — its worked example counts the custom-temperature flag as the "5th bit" and prints it 0x10 (*Structure File* v17 §IRC Daytimer v2 L2398-2411); `docs/spec/controls/README.md` §Bit bases states the rule. This note supersedes the Ported-module paths; `1 << n` remains the flip reading this entry decides. FURTHER ASK (2026-11-04, WP-G.14): the IRCv2 `capabilities` / `details.possibleCapabilities` masks use the same "N Bit" list form (*Structure File* v17 §IRCv2 3030-3036 and 3196-3201: 1 Bit = Active Heat, 2 Bit = Active Cooling, 3 Bit = Shading, 4 Bit = ventilation). One read-only report from an IRCv2 project settles all four masks at once: the raw `capabilities` value plus which capabilities the app shows (a raw value of 1 with "Active Heat possible" displayed confirms the 1-based default; a raw 2 with the same display confirms `1 << n`). Names and uuids redacted.
- **Note (2026-11-04, WP-G.14, anchor fix to the note above):** the two
  IRCv2 blocks cited there are at *Structure File* v17 **L3029-3036**
  (`possibleCapabilities` with its bit list) and **L3193-3200**
  (`capabilities` with its bit list) — re-derived against the file; the
  earlier pair in the note above was off by one at both ends.

### LC-A.12-3. Does the wire type name read `Wallbox2` or `Wallbox`? — any Wallbox Gen. 2 project

- **Helper:** the `Wallbox` alias registered beside the documented
  `Wallbox2` — `docs/spec/controls/energy.md` §Wallbox2 / WallboxManager
  (both names stay until one is observed dead).
- **The doubt:** [D vs O, I] the structure-file document names the type
  `Wallbox2` [D]; structure files seen in earlier field traffic carry the
  short spelling `"Wallbox"` [O — files observed elsewhere, never captured
  here].
  Which one firmware ≥ 17 writes is unobserved.
- **Observe first (read-only):** any `LoxAPP3.json` with a wallbox — read
  the `type` field of the wallbox control.
- **Test (volunteer runs it):** report the spelling (and firmware version).
- **Pass:** one spelling observed → the alias stays harmless; keep both.
- **Fail:** nothing fails; a third spelling needs another alias line.
- **Why it matters:** an unregistered type name degrades the wallbox to a
  plain `Control` and the energy sensors (B.11) disappear.
- **Result:** open
- **Note (2026-11-04, WP-G.14):** Superseded helper pointer: the alias rule (both names registered until one is observed dead) is stated in `docs/spec/controls/energy.md` §Wallbox2 / WallboxManager. This note supersedes the Ported-module reference; the question stands.

### LC-P.7-1. How large is the largest structure file a real Miniserver serves? — owner or volunteer, read-only (any project)

- **Helper:** `tuning.MAX_MESSAGE_SIZE` — the one frame-size bound
  (`docs/spec/transport.md` §6.5), sized from the structure file because
  the file rides the same socket as one text frame (§3.4); the ending it
  produces is `LoxoneProtocolError(reason="oversize-message")`.
- **The doubt:** [P + I] the bound is 64 MiB by a client decision (aiohttp
  accepts a message strictly smaller than it: at most 67,108,863 bytes,
  [O] on loopback, P.7b), and no
  structure-file byte count has ever been recorded in this repository —
  the largest is **unknown**. A file above the bound is a session that can
  never connect (review M4), so the margin between the largest real file
  and the bound is the fact this entry establishes.
- **Observe first (read-only):** any ordinary `connect()` with the
  `aioloxone.transport.session` logger at DEBUG writes one line per
  download, `structure file downloaded: <n> bytes` (the UTF-8 size of the
  text message, which is what the bound counts); record the number only —
  never the file, its project name or a control name.
- **Test (owner or volunteer runs it):** report the byte count of
  `LoxAPP3.json` for each project that is handy (one per generation
  wanted), including the largest project available; alongside it, the
  count of controls the structure reports.
- **Pass:** every file observed is below 16 MiB (a quarter of the bound) —
  record the largest here and mark §6.5's sizing evidence observed.
- **Fail:** a file at or above the bound → raise `MAX_MESSAGE_SIZE` (one
  constant) above the observed largest with a stated margin, and record the
  number here; a file between 16 and 64 MiB is a note, not a failure.
- **Why it matters:** a 5 MiB bound silently made every large project
  unconnectable (closed by review M4 by sizing, not by an observation);
  this entry keeps the size a measurement rather than a hope.
- **Result:** open (no file size recorded in this repository yet)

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
- **Note (2026-11-04, WP-G.14):** Superseded helper pointers: the flip points are named in `docs/spec/controls/audio.md` — §Volume modes (mask reading and the pulse rule), §Commands (`tts_command` encoding), §Presence permission and §Connection combination (`available`). This note supersedes the Ported-module paths; the four questions stand.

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
- **Note (2026-11-04, WP-G.14):** Superseded helper pointer: the consumer property is `ForecastEntry.time` named in `docs/spec/controls/weather.md` §Timestamps; the protocol-side helper lives in `docs/spec/protocol.md` §5 (weather table). This note supersedes both Ported-module paths; results still go to LC-A.3-3 only.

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
- **Note (2026-11-04, WP-G.14):** Superseded helper pointer: the known child names are now listed in `docs/spec/controls/system.md` §`/jdev/sys/info` (the known set and the keep-unknown rule), pinned by `ctl-sy-009`. This note supersedes the Ported-module paths; the completeness question stands.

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
- **Note (2026-11-04, WP-G.14):** Superseded helper pointer: the flip points are the two named unit constants of `docs/spec/controls/system.md` §Sun times; vectors `ctl-sy-001` and `ctl-sy-003`. This note supersedes the Ported-module paths; the question stands (uuid side: LC-A.8-2).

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
- **Note (2026-11-04, WP-G.14):** Superseded helper pointer and the promised table: `docs/spec/controls/weather.md` §Condition decoding now carries the full id → (member, English text) table for ids 0-7 and 10-29 with the 8/9 gap; vectors `ctl-we-001` and `ctl-we-002`. This note supersedes the Ported-module path and replaces it with that section. The wording-conflict question (ids 4-7) stands — a device `weatherTypeTexts` dump still settles it.

### LC-A.12-9. Message Center `getEntries/2`: the `/2` suffix, the severity classes, the timestamps base — owner, read-only

- **Helper:** the entries-fetch command literal (`getEntries/2`), the
  severity bucketing and the entry timestamp read —
  `docs/spec/controls/system.md` §Message Center.
- **The doubt:** [X, I] all three rest on another client's working literals
  and its hand-derived expected values, never on a capture here: the
  meaning of the `/2` suffix (a version counter?), the
  raw severity class set (the shipped buckets are `>3` critical, `>2` error,
  `>0` warning, else informational, class 0 = informational) and whether
  `timestamps` are Unix epoch seconds are all unverified on hardware.
- **Observe first (read-only):** send `getEntries/2` at a Message Center
  control's `uuidAction` on a firmware ≥ 10 device that has at least one
  active message; also try plain `getEntries`.
- **Test (owner runs it):** report whether both commands answer the same
  entries object, and for one known message its severity number, its
  `timestamps` and when the message appeared in the app (redact titles).
- **Pass:** `1700000000`-magnitude timestamps decode to the visible
  appearance time and the severity numbers fall inside the shipped buckets.
- **Fail:** drop or change the suffix (one constant), re-bucket
  `from_entry_value`, or pass the true epoch to
  `message_center_entry_timestamp`.
- **Why it matters:** the repair-issue mirror (B.29) keys and orders
  issues by exactly these fields.
- **Result:** open

### F#15. Config-flow connection test and reauth — moves to the integration

Listed here only because it came over with the same carried-over review list
(its `F#` number is kept for traceability). It is a
Home Assistant question (wrong password rejected in the form, reauth prompt
after a password change, duplicate-entry abort) and will live in
`ha-loxone-miniserver/LIVE-CHECKS.md` (created by WP-B.1, fed by B.4).

- **Result:** open (integration repository — the entry is a pointer only; nothing here blocks on it.)

### LC-A.9-1. LightControllerV2 master semantics: on-state, plain turn-on, masterValue — volunteer wanted

- **Helpers:** the on-state decision order, the plain-turn-on rule and the
  master-control lookup — `docs/spec/controls/lighting.md` §On-state (order
  pinned by `ctl-lt-004…007`/`ctl-lt-021`, turn-on by `ctl-lt-022…024`) and
  §States and details; the off/all-on mood ids live in one table.
- **The doubt:** three coupled guesses. (a) [I] the controller is "on"
  when `activeMoods` holds a mood id outside the off set: mood `0` is
  documented as "always off" [D §LCV2 Commands 4155], while the extra id
  `778` appears in real project mood lists and in no document [I], and the
  name-based readings ("off"/"uit") are an earlier client's rule [X], not
  documentation. (b) [I] a plain turn-on
  plays the *all-on*
  mood 777 when present, else the first non-off mood, else `plus` — the
  mood id 99 an earlier client sent is documented nowhere, so it is
  fiction here [X]. (c) [D] says `details.masterValue`
  "will always be present", but a field survey saw it **missing on 13 of 20**
  controllers [O — survey, not a capture in this repo] — the document and
  the field disagree.
- **Observe first (read-only):** with the CLI (`aioloxone raw --uuid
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

- **Helpers:** the turn-on planner, the temperature turn-on planner and the
  kelvin-range read — `docs/spec/controls/lighting.md` §Turn-on planning
  (vectors `ctl-lt-013…015`).
- **The doubt:** [I] turn-on keeps the current colour's coordinate system,
  falls back to `setBrightness` for a brightness-only request, and treats
  "never reported" as 100 % (the shipped fallback is 100 %, from field
  traffic) [O prior field survey, F#13+F#30]. [D/I] the kelvin range lives
  in `TWMin`/`TWMax` (v17,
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

- **Helpers:** the by-number scene builder (documented) and the by-name
  fallback builder — `docs/spec/controls/lighting.md` §LightsceneRGB; the
  second builder exists so a confirmed negative is a one-line switch in the
  consumer.
- **The doubt:** [D LightsceneRGB Commands] says the scene number; the
  by-name spelling `scene/{name}` circulates in other clients, whose tests
  assert it [X]; the 2026-09-10 live
  run (F#22) did not settle which spelling a 14.x server accepts for a
  LightsceneRGB block.
- **Observe first (read-only):** export a project containing a
  LightsceneRGB and report its `details.sceneList` shape (list or dict,
  names redacted).
- **Test (owner runs it):** on a volunteer block send one scene by number
  through `command_scene`, then read `activeScene` back (hard rule 7).
- **Pass:** `activeScene` moves to the sent number.
- **Fail:** `"0"` reply with no state change — flip the default to
  the by-name builder and update B.7 to prefer it.
- **Why it matters:** scene selection is the block's whole purpose; the
  wrong spelling is a silent no-op (`Code 200` either way).
- **Result:** open

### LC-A.9-4. UpDownLeftRight-digital: press spelling and wire type name — volunteer wanted

- **Helpers:** the pulse builders (`PulseUp`/`PulseDown`) and the hold
  builders (`UpOn`/`UpOff`/`DownOn`/`DownOff`) for the rocker input, plus the
  registered wire names — `docs/spec/controls/inputs.md`
  §UpDownDigital / UpDownAnalog.
- **The doubt:** [D] documents both pulse and hold commands but not
  which one a UI press should send (an earlier client pressed with the hold
  pair, F#18, and observed no press echo [O]). The wire type names
  `UpDownDigital`/`UpDownAnalog` are the shorter spellings seen on the wire;
  v17 spells the block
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

- **Helper:** the TextInput command builder — the single escaping flip point
  named in `docs/spec/controls/inputs.md` §TextInput (vector `ctl-in-008`).
- **The doubt:** [I] only `%`, `/`, `?`, `#` are escaped (`%` first);
  everything else — including non-ASCII and `SET(Ap;Fav;4)` — goes out
  raw, the reading carried over from F#31 and the live recipe in the
  rework README. Full
  URI encoding (which some other paths of an earlier client did)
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

- **Helper:** `infer_digital_kind` and its two tables (on/off text phrases,
  category keywords) — `docs/spec/controls/inputs.md` §Digital on/off — the
  shared decode and §InfoOnlyAnalog / InfoOnlyDigital / InfoOnlyText /
  TextState.
- **The doubt:** [I] on/off texts ("Open"/"Closed" → opening, "Door",
  "Window", …) and category keywords map to the neutral `DigitalKind`,
  following the table an earlier client keyed device classes on (F#16,
  restated as behaviour [X]). Both sides are user data in any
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

- **Helper:** `text_state_icon_and_color` —
  `docs/spec/controls/inputs.md` §InfoOnlyAnalog / InfoOnlyDigital /
  InfoOnlyText / TextState.
- **The doubt:** [D TextState States] documents an `iconAndColor` state
  "since 13.1" and the object shape `{"icon", "color"}`, but not its
  contents; that shape was field-confirmed
  once — one sighting is not a contract [O/I, F#25].
- **Observe first (read-only):** watch a TextState that carries an icon
  and report the raw `iconAndColor` value once (names redacted; the hex
  colour is fine to keep).
- **Pass:** a JSON object with string `icon` and `color`.
- **Fail:** another shape (e.g. nested or url-encoded) — adjust this one
  parser; it already degrades to an empty mapping.
- **Why it matters:** B.13 may surface the icon; today a wrong guess
  costs nothing, but the shape should be settled before then.
- **Result:** open

### LC-A.9-8. Can an `EIBDimmer` be a LightControllerV2 circuit, and is its level `position`? — volunteer wanted (an EIB-wired light controller)

- **Helper:** the circuit level-state table `CIRCUIT_LEVEL_STATES` (its
  `EIBDimmer` row) — `docs/spec/controls/lighting.md` §States and details,
  Sub-controls paragraph (vector `ctl-lt-043`). The row is the single flip
  point: `circuit_controls` and `lcv2_circuit_level` both read it.
- **The doubt:** [I] the v17 document lists only `Dimmer`, `ColorPickerV2`
  and `Switch` as LightControllerV2 circuit types [D §LCV2 Subcontrols
  4218-4235]; `EIBDimmer` appears in no structure-file document, only in the
  Config binary's type inventory [R control-classes.md]. The library
  treats an `EIBDimmer` sub-control as a circuit whose level is its
  `position` state, because §Dimmer makes it exactly a Dimmer under another
  name. Nobody has yet seen an EIB circuit inside a light controller.
- **Observe first (read-only):** in a `LoxAPP3.json` with KNX/EIB lighting,
  report whether a `LightControllerV2` lists an `EIBDimmer` in
  `subControls`, and which state keys it carries (uuids, names and rooms
  are project text — do not record them).
- **Test (owner runs it, read-only):** subscribe to that circuit's states
  and dim it from the Lox App; note the `position` values streamed, and
  `min`/`max` if present.
- **Pass:** the sub-control's type is `EIBDimmer`, it carries `position`,
  and `position` moves with the light — the row stands.
- **Fail:** an EIB circuit arrives under another type string, or carries
  its level under another state → change the one table row (and
  `ctl-lt-043`).
- **Why it matters:** without the row, a controller lit only through an EIB
  circuit, with no mood and no master, reads unknown.
- **Result:** open

### LC-A.9-9. Can a `TextInput` be cleared by sending the empty action segment? — volunteer wanted

- **Helper:** `aioloxone.controls.inputs.text_input_command` — the empty text
  is the empty action segment, so the clear rides
  `jdev/sps/io/{uuid}/` (trailing slash, nothing after it); `Command`
  accepts the empty action because README §Command construction calls
  `""` a sendable segment. `docs/spec/controls/inputs.md` §TextInput.
- **The doubt:** [I] v17 documents the command as "`{text}` — the new value
  is the whole action segment" and never spells out the empty value; the
  spec calls an empty text a legitimate value on the *state* side, but no
  capture shows whether firmware clears the input on the trailing-slash
  route or ignores it (a `Code 200` with `"0"` is the same reply either
  way).
- **Observe first (read-only):** set a virtual input text in the Lox App
  and subscribe to its state; report the streamed value shape (redact
  content — length and type only).
- **Test (owner runs it):** through the library, `command_set_text("clear
  me")`, read the state back, then send the empty action
  (`Command(uuid=..., action="")`) and read the state back again.
- **Pass:** the `text` state returns the **confirmed empty string** after
  the empty send. An absent state, or a push the library cannot decode, is
  **inconclusive** — the clear's firmware acceptance stays open and the
  result line says so.
- **Fail:** the state keeps the old text after the empty send → the clear
  needs a different wire form; record the working form here and change the
  one builder.
- **Why it matters:** the integration's text entity offers "clear". The
  library builds and sends the segment and the fake Miniserver echoes it
  back (`tests/transport/test_session.py::test_a_typed_empty_action_clears_the_text_state`);
  whether real firmware clears the input on that route is what this check
  answers, so it stays **open** until the owner reports it.
- **Result:** open

### LC-A.11-1. IRCv2 `override/…`: which argument order, and where a mode id stops being one

- **Helper:** the override command builder and the `activeMode` read —
  `docs/spec/controls/climate.md` §Commands (`override_command`) and
  §`activeMode` decoding (IRCv2); the "no end time" filler value is one
  constant (`OVERRIDE_UNTIL_OPEN`).
- **Tests that depend on it:** `tests/controls/test_climate.py::test_override_command_argument_order`,
  `::test_override_command_never_puts_a_temperature_in_the_until_slot`,
  `::test_active_state_at_and_above_112_is_a_custom_temperature` (unverified, LC-A.11-1).
- **The doubt:** two things. [D] documents
  `override/{modeId}/[{until}]/[{temp}]`; an earlier client is recorded as
  sending
  `override/{temp*2560+112}/{temp}` instead — a temperature in the `{until}`
  slot, interpolated as a float [X]. We build the
  documented form; when a caller passes a temperature with no end time we
  fill `{until}` with `-1` [I], because the document names no "no end" value
  for this command (the sibling `startmodetimer` does use `-1` for "always
  on" [D]). Second: whether firmware 17 packs `states.activeMode` at all is
  unobserved — the spec decodes the flag bit (`raw & 0x10` → custom
  temperature, `docs/spec/controls/climate.md` §`activeMode` decoding) and
  deletes the older size threshold; which values the app really shows for a
  manual target is the open half [D 2398 + I].
- **Volunteer:** anyone with an `IRoomControllerV2`; the maintainer's house
  has none.
- **Observe first (read-only):** `aioloxone raw --uuid <irc-uuid>` while you
  set a manual temperature and a preset from the Lox App; note
  `activeMode`, `overrideReason` and the request in the debug log.
- **Test (owner runs it):** from a manual target of 21.5 °C, send
  `override/3/-1/21.5` and read `tempTarget` back; then send
  `override/3/500000600/21.5` and read `overwriteUntil`/`overrideEntries`.
- **Pass:** the first leaves the manual target at 21.5 with an override that
  does not expire on its own; the second reports an override ending at that
  seconds-since-2009 value. `activeMode` shows the packed value (≥ 112) while
  a manual target is active.
- **Fail:** the target moves to something else (the second segment is read as
  a temperature, so `OVERRIDE_UNTIL_OPEN` becomes `""` and we build
  `override/{modeId}//{temp}`), or a small value ≥ 5 that the app shows as a
  temperature decodes as "unknown" here — then move
  the one split constant of the `activeMode` read to the observed
  value and write the observed numbers here: the spec's current reading is a
  flag bit (§`activeMode` decoding), so a size threshold seen on hardware
  replaces that reading rather than tuning it.
- **Why it matters:** the override is how a user sets a temperature now; a
  wrong argument order silently heats to the wrong number, and `Code 200`
  looks like success either way.
- **Result:** open
- **Note (2026-11-04, WP-G.14):** (a) Superseded test pointers: the argument order and the "never a temperature in the `{until}` slot" rule are pinned by `ctl-cl-011`/`ctl-cl-012`, the `activeMode` decode by `ctl-cl-008` and `ctl-cl-029…031` of `docs/spec/vectors/controls-climate.json`; the owning sections are `docs/spec/controls/climate.md` §Commands and §`activeMode` decoding (filler constant `OVERRIDE_UNTIL_OPEN`). This supersedes the Ported test-function paths. (b) The test restated under the flag decode (the "≥ 112" wording in Pass above predates it and is superseded, not deleted): send `override/3/-1/21.5`, read `tempTarget` back at 21.5; while a manual target is active `states.activeMode` carries a value with the document's "5th bit" set (mask 0x10, *Structure File* v17 §IRC Daytimer v2 L2398-2411), the target in the next 16 bits. The size threshold "112" is gone: 16, 48 and 80 are 0 °C custom values the old split read as unknown.

### LC-A.11-2. AcControl and IRCv2: the mode numbers `setMode`/`setFan`/`setAirDir` expect

- **Helpers:** the AcControl action/climate-mode tables and the command
  builders for mode, fan and airflow, with the IRCv2 pass-throughs of the
  same commands — `docs/spec/controls/climate.md` §AcControl and §Commands;
  the mode numbering lives in exactly two tables.
- **Tests that depend on it:** `tests/controls/test_climate.py::test_ac_action_and_mode_numbering_is_one_place`,
  `::test_ac_control_command_builders` (unverified, LC-A.11-2).
- **The doubt:** [D] documents `states.mode` as "Active mode (1-5)" and never
  names the five; the reading 1 auto, 2 heat, 3 cool, 4 dry, 5 fan is
  another client's [X], the only mapping available, and is what B.9 shows as
  "heating"/"cooling" (B.9 must not present those names as Loxone's). The argument domain of `setFan`/`setAirDir` (and the
  IRCv2 pass-through of the same commands to the linked unit, since 16.2) is
  also unread: we pass an id from the control's own list rather than a number
  from a table, which cannot be wrong for one project but is untested.
  Command casing is settled — the 2026-09-10 run confirmed the websocket
  command path is case-insensitive [O, F#27] — so it is not asked here.
- **Volunteer:** anyone with an `AcControl` (and ideally an IRCv2 with a
  linked AC unit).
- **Observe first (read-only):** watch `status`, `mode`, `fan` and `ventMode`
  while switching modes and fan speeds in the Lox App; write down which number
  belongs to which app label.
- **Test (owner runs it):** with the unit on, send `setMode/2`, then `setMode/3`,
  `setMode/4`, `setMode/5`, reading `mode` back each time; then one `setFan/{id}`
  and one `setAirDir/{id}` from the control's own list, reading `fan` and
  `ventMode`.
- **Pass:** `mode` echoes the number sent and the unit does what the app's
  label for that number says (2 heats, 3 cools, 4 dries, 5 fans); the fan and
  airflow states move to the requested id.
- **Fail:** a different number heats or cools — fix the two mapping tables
  `AC_MODE_TO_ACTION`/`AC_MODE_TO_CLIMATE` in one place, and the labels B.9
  shows follow them.
- **Why it matters:** a wrong table tells the user the AC is cooling while it
  is heating, and a preset that maps to the wrong number is a comfort bug on
  a device that costs real money.
- **Result:** open
- **Note (2026-11-04, WP-G.14):** Superseded test pointers: the v1/IRCv2 command forms are pinned by `ctl-cl-022…024` of `docs/spec/vectors/controls-climate.json`; the owning sections are `docs/spec/controls/climate.md` §AcControl (the two mode tables) and §Commands. This note supersedes the Ported test-function paths; the question stands.

### LC-A.11-3. IRCv2 override reasons: is our slug wording the one to ship?

- **Helper:** the override-reason read and its code table —
  `docs/spec/controls/climate.md` §IRoomControllerV2 (the *override reason*
  row: codes 0-20, anything else `"unknown"`); the slug text is the only
  part this library invents.
- **Tests that depend on it:** `tests/controls/test_climate.py::test_override_reason_codes`
  (unverified, LC-A.11-3).
- **The doubt:** the codes 0-20 are documented in v17 (`overrideEntries.reason`)
  [D], so a firmware that adds 21 gets `"unknown"` rather than a made-up slug.
  What is ours is the *slug text* (`"window_open"`, `"load_shedding"`, …),
  which B.9 turns into a translation key [I]. Codes 9-20 reached this
  project first through an upstream contribution another client mirrored
  [X]; the v17 document carries the same table [D §IRCv2 3090-3111], which
  is why the codes are no longer a question.
- **Observe first (read-only):** watch `overrideReason` while opening a window,
  being detected as present, and letting a central block take over; the numbers
  should be 2, 1 and 8 for those three.
- **Test (owner runs it):** no write. Compare the observed numbers with the
  table and say whether the slug wording reads well in the integration's
  sensor name.
- **Pass:** the numbers match the table and the slugs are acceptable as
  translation keys.
- **Fail:** a number means something else in this firmware (then re-tag that
  row and note the firmware here), or the wording needs a rename — a
  user-visible change, so it must happen before the first release.
- **Why it matters:** this slug is the only user-facing part of the override
  table; a wrong one misreads *why* the heating is not doing what the user
  asked.
- **Result:** open
- **Note (2026-11-04, WP-G.14):** Superseded test pointer: the override-reason code table is the §IRoomControllerV2 override-reason row of `docs/spec/controls/climate.md`; `override_reason(slug wording)` owns the invented English slugs (no vector — wording review only). This note supersedes the Ported test-function path; the review stands.

### LC-A.11-4. `IRoomController` (v1): the argument syntax of its commands

- **Helpers:** the five v1 command builders (mode, service, start timer,
  stop timer, set temperature) — `docs/spec/controls/climate.md`
  §IRoomController (v1), whose "slash forms are [I — **LC-A.11-4**]" note
  points back here.
- **Tests that depend on it:** `tests/controls/test_climate.py::test_legacy_command_builders`,
  `::test_legacy_command_for_mode` (unverified, LC-A.11-4).
- **The doubt:** [D] names the commands (`mode`, `service`, `starttimer`,
  `stoptimer`, `settemp`) and the value tables, but not the argument syntax;
  `mode/{n}`, `service/{n}`, `starttimer/{id}/{secs}` and `settemp/{id}/{temp}`
  are [I]. `settemp/0/` … `settemp/7/` exist literally in Loxone Config's
  command table [R], which is the strongest backing available without
  hardware. An earlier client's fixture table for this type was invented,
  and its live check (F#4) ended *INCONCLUSIVE*: no v1 controller in that
  house [O].
- **Volunteer:** anyone still running an `IRoomController` (v1).
- **Observe first (read-only):** watch `mode`, `serviceMode`, `currHeatTempIx`
  and `tempTarget` while changing mode and a temperature from the Lox App.
- **Test (owner runs it):** `mode/3` (read `mode` back = 3), `service/1` (read
  `serviceMode` = 1), `service/0`, then `settemp/1/21.5` and read the matching
  temperature state back, then `starttimer/1/300` and read `override`, then
  `stoptimer` and read `override` again.
- **Pass:** each state moves to the value the command names.
- **Fail:** the reply is `Code 200` with `"0"` and no state changes (an
  unknown command looks exactly like that [O]) — then the segment separator or
  the order is wrong; fix it in these five builders only.
- **Why it matters:** this is the only way a v1 controller can be operated at
  all, and a silent no-op is indistinguishable from success without the
  read-back.
- **Result:** open
- **Note (2026-11-04, WP-G.14):** Superseded test pointers: the five [I] slash forms are pinned by `ctl-cl-022…024` of `docs/spec/vectors/controls-climate.json`; owning section `docs/spec/controls/climate.md` §IRoomController (v1). This note supersedes the Ported test-function paths.

### LC-A.11-5. "Back to the schedule" while an override is running for a non-timer reason

- **Helpers:** the "back to the schedule" preset builder and its two command
  choices — `docs/spec/controls/climate.md` §IRoomControllerV2
  (`schedule_preset_commands`; the *"Back to the schedule" preset* paragraph
  names this entry as the open question).
- **Tests that depend on it:** `tests/controls/test_climate.py::test_schedule_preset_stops_the_timer_while_an_override_runs`,
  `::test_schedule_preset_is_also_the_way_out_of_a_non_timer_override_reason`
  (unverified, LC-A.11-5).
- **The doubt:** [D] says `stopOverride` "stops a currently running override
  timer" and `setOperatingMode/0` is "Automatic, heating and cooling allowed".
  We send the first when `overrideReason` is non-zero and the second otherwise
  [X — another client's shipped branch, restated as behaviour], but
  `overrideReason` also counts reasons that
  are not timers (1 presence, 2 window open, 17 load shedding), so what
  `stopOverride` does for those is unknown [I], and the second branch also
  lifts a heat-only or cool-only restriction (1/2) — a deliberate trade-off
  until hardware answers. F#32 asked this and stayed open.
- **Volunteer:** anyone with an `IRoomControllerV2`.
- **Observe first (read-only):** watch `overrideReason`, `operatingMode` and
  `activeMode` while presence (or a window contact) forces a mode, then press
  the app's "schedule"/"auto" control.
- **Test (owner runs it):** with `operatingMode` 1 (automatic, heating only)
  send `setOperatingMode/0` and read `operatingMode` back; then, while
  `overrideReason` is 1 or 2, send `stopOverride` and read `overrideReason` and
  `overrideEntries`.
- **Pass:** the first gives `operatingMode` 0. The second leaves a non-timer
  override untouched (reason unchanged) or clears it, and never changes
  `operatingMode`.
- **Fail:** `stopOverride` clears a presence-driven override until the next
  presence pulse (annoying but harmless — note it), or it changes the
  operating mode, in which case the branch must also require
  `overrideEntries[].isTimer` [I → note the rule here].
- **Why it matters:** this is the preset a user presses to get the schedule
  back; if it does nothing while a window is open the user thinks the
  integration is broken.
- **Result:** open
- **Note (2026-11-04, WP-G.14):** Superseded test pointers: the branch rule is the "Back to the schedule" paragraph of `docs/spec/controls/climate.md` §The set-temperature plan (`schedule_preset_commands`). This note supersedes the Ported test-function paths; the question stands.

### LC-A.11-6. Ventilation: does `setTimer` really set the speed, and what does `modeId` select? — owned by A.11, owner's house, write

- **Helpers:** the ventilation timer builder, the preset builder (the block's
  own `details.timerProfiles`, not a Low/Medium/High table) and the
  back-to-automatic builder — `docs/spec/controls/ventilation.md` §Commands
  (`command_timer`, `command_preset`, `command_automatic`) and §The model.
- **Tests that depend on it:** `tests/controls/test_ventilation.py::test_timer_command_shape`,
  `::test_preset_command_uses_the_profiles_own_numbers`,
  `::test_the_observed_negative_has_no_command_of_its_own` (unverified, LC-A.11-6).
- **The doubt:** [D] documents `setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}`
  and `setTimer/0` = "stops any currently running timer, returns to automatic
  mode", and the 2026-09-13 run already confirmed the negative half (`setMode`
  does nothing; a timer set `speed` 50 with `ventReason` 7) [O 2026-09-13,
  restated as **LC-F.10-2**; the earlier field runs F#2/F#3 asked it,
  *CONFIRMED NEGATIVE 2026-09-13*]. Not yet shown: that a *profile* index (not
  `-1`) behaves the same, what happens when a profile says its speed is not
  changeable (`speed.enabled` false) and we still send a speed [I], and which
  `modeId` means what in this project (`details.modes` ids are project text,
  so `VentilationMode`'s labels are display sugar only) [D, I].
- **Run in the owner's house, after B.10** (it writes to the ventilation).
- **Observe first (read-only):** `aioloxone raw --uuid <ventilation-uuid>` on
  `speed`, `activeTimerProfile`, `ventReason` and `overwriteUntil` while using
  the Lox App's ventilation presets; note which `activeTimerProfile` index
  belongs to which preset name from `details.timerProfiles`.
- **Test (owner runs it):** 1) send
  `setTimer/300/50/{modeId}/{profileIdx}` for the profile the app calls
  "Comfort" — read back `speed` = 50, `ventReason` = 7,
  `activeTimerProfile` = -1 and a future `overwriteUntil`; 2) after the 300 s
  pass, read the four states again; 3) send
  `setTimer/300/{profileSpeed}/{modeId}/{profileIdx}` for a profile whose
  `speed.enabled` is false and note whether the speed moves; 4) send
  `setTimer/0` and read `activeTimerProfile` = -2 with `overwriteUntil` 0;
  5) for each id in `details.modes`, send one timer with that `modeId` and
  write down the app's label for what the block then does.
- **Pass:** every step moves exactly the states above, the speed reverts on its
  own when the interval ends, `setTimer/0` returns to automatic, and the ids
  from `details.modes` map to the labels in that project's `details.modes` text.
- **Fail:** a speed is ignored for a non-changeable profile (then send the
  profile's own value, which is what we already do, or omit the segment and
  note the separator rule here), or a profile index behaves differently from
  `-1` (then `command_preset` needs the observed shape).
- **Why it matters:** this is the only write path the block has. A preset that
  does not take effect means the integration cannot control ventilation at all,
  and a speed that never reverts changes how the house breathes.
- **Result:** open
- **Note (2026-11-04, WP-G.14):** Superseded test pointers: the builders and their shapes are owned by `docs/spec/controls/ventilation.md` §Commands (`command_timer`, `command_preset`, `command_automatic`) and pinned by `ctl-cl-025/026/027` of `docs/spec/vectors/controls-climate.json`. This note supersedes the Ported test-function paths.

### LC-A.11-7. IRCv2 Eco+ limits: `setecoplusmintemperature` / `setecoplusmaxtemperature`

- **Helpers:** the two Eco+ limit builders (building-protection window of the
  set-temperature plan) — `docs/spec/controls/climate.md` §Commands (the
  `setecoplus…` row, marked "not in the v17 command list") and §The
  set-temperature plan.
- **Tests that depend on it:** `tests/controls/test_climate.py::test_plan_building_protection_uses_the_eco_plus_commands`
  (unverified, LC-A.11-7).
- **The doubt:** [R] these two command strings are in Loxone Config 17.2.8.28's
  command table, but the v17 IRCv2 command list does not mention them (it
  documents `frostProtectTemperature`/`heatProtectTemperature` as *states*
  only) [D], so the spelling, the argument form and whether they take an
  absolute temperature are all unread [I]. Nothing on the shipped writing
  surface exercised this path — only the comfort and absent temperatures have
  builders.
- **Volunteer:** anyone with an IRCv2 whose Building-protection (Eco+) limits
  are editable.
- **Observe first (read-only):** watch `frostProtectTemperature` and
  `heatProtectTemperature` while changing the Eco+ min/max in the Lox App.
- **Test (owner runs it):** send `setecoplusmintemperature/9.5`, read
  `frostProtectTemperature`; send `setecoplusmaxtemperature/29`, read
  `heatProtectTemperature`.
- **Pass:** both states hold the sent numbers.
- **Fail:** the states do not move (unknown command) — then this plan branch
  has no writer: drop the two builders to [I]-only, keep the states read-only
  and say so in `docs/controls/climate.md` and B.18's entity list.
- **Why it matters:** a silently missing writer means the Eco+ limits in the
  integration look editable and never change.
- **Result:** open
- **Note (2026-11-04, WP-G.14):** Superseded test pointer: the Eco+ rows are `docs/spec/controls/climate.md` §Commands (the `setecoplus…` row) and §The set-temperature plan (the Building-protection row). This note supersedes the Ported test-function path; the question — whether any writer exists — stands.

### LC-A.11-8. Daytimer: which mode id is which weekday, and what type strings do the sub-controls carry?

- **Helper:** the weekday→mode-id mapping and its one base constant —
  `docs/spec/controls/daytimer.md` §Mode ids and window bounds
  (`daytimer_mode_for_date`); the registered type strings of the daytimer
  sub-controls are the second half of this entry.
- **Tests that depend on it:** `tests/controls/test_daytimer.py::test_weekday_mode_ids_run_from_three_to_nine`,
  `::test_entries_for_a_day_are_the_weekday_plus_what_the_caller_declares`,
  `::test_daytimer_types_registered_and_used_by_the_parser` (unverified, LC-A.11-8).
- **The doubt:** [I] the weekday half of the mode ids is 3 (Monday) … 9
  (Sunday): the `modeslist` section says the priority list ends with "all
  weekdays from 3-9" and its example names ids 0 and 1 as project-defined
  special days [D hint], but the document never says "3 is Monday". Second
  question in the same file: only the strings `Daytimer` (Config object
  registry) and `IRCV2Daytimer` (seen on sub-controls in field deliveries,
  not in a capture here) have been
  seen [D, O]; `IRCDaytimer` and `PoolDaytimer` rest on research note R4 §3.3
  [I], so two registered type names may be wrong and would then never match a
  parsed control.
- **Observe first (read-only, answers both):** in any project with a Schedule
  block, take the `modeList` **state value** (the proprietary text) and the
  `type` strings of the daytimer sub-controls of an `IRoomController`, an
  `IRoomControllerV2` and a Pool block, and report the strings and the
  `mode=` numbers — names redacted.
- **Test (owner runs it):** create a one-entry schedule that the app shows on
  Tuesday only, decode the identifier-4 table (LC-A.3-2 covers the capture) and
  compare the entry's `mode` with `daytimer_mode_for_date(<that Tuesday>)`.
- **Pass:** a Tuesday entry carries mode 4, a Sunday entry 9, and the special
  days use the ids the `modeList` text names; the sub-control type strings are
  exactly `IRCDaytimer` / `IRCV2Daytimer` / `PoolDaytimer`.
- **Fail:** the weekday base is not 3 (change the one weekday-base constant of
  the mapping), or a type string differs (change that one registered type
  name; an unmatched string means the control parses as a plain `Control`
  and loses its helpers silently).
- **Why it matters:** every schedule view ("what will the heating do
  tonight?") and every calendar entity is built from this mapping; an
  off-by-one shows tomorrow's schedule today.
- **Result:** open
- **Note (2026-11-04, WP-G.14):** Superseded test pointers: the weekday mapping is owned by `docs/spec/controls/daytimer.md` §Mode ids and window bounds (`daytimer_mode_for_date`, one weekday-base constant) and pinned by `ctl-dt-001` of `docs/spec/vectors/controls-energy-audio-weather-system.json`; the registered type strings are the §Entry values per family table there. This note supersedes the Ported test-function paths.

### LC-A.11-9. Daytimer: does an entry whose `to` precedes its `from` wrap past midnight?

- **Helper:** `entry_covers_minute` in `src/aioloxone/controls/daytimer.py`.
- **Tests that depend on it:** `tests/controls/test_daytimer.py::test_entry_windows_including_the_midnight_wrap`,
  `::test_active_entry_and_value_follow_the_clock_the_caller_passes`
  (unverified, LC-A.11-9).
- **The doubt:** [I] a window with `to_minutes` before `from_minutes` is read
  as wrapping past midnight, because that is the only way to express
  22:00-06:00, and equal bounds cover nothing. The document only says "from
  and to are to be given as minutes since midnight" [D] and never describes
  the inverted case; Loxone might store a night window as two entries instead.
- **Observe first (read-only):** in the Lox App create one night window
  (22:00-06:00) on a Schedule block, then read that control's identifier-4
  table and note whether it is one entry with `to` < `from` or two entries.
- **Test (owner runs it):** no write. Decode the table and check the entry's
  `from_minutes`/`to_minutes` against what the app displays.
- **Pass:** one entry, `from` 1320 and `to` 360, and `entry_covers_minute`
  says on at 23:00 and at 02:00, off at 12:00.
- **Fail:** the app stored two entries (or a `to` of 1440 plus a second day) —
  then dropping the wrap branch is enough, and `entries_for` needs no change;
  note the observed pair here.
- **Why it matters:** a night setback read as an empty window means the
  integration shows "no schedule" for the whole night — the one time the user
  cares.
- **Result:** open
- **Note (2026-11-04, WP-G.14):** Superseded helper and test pointers: the wrap rule is `docs/spec/controls/daytimer.md` §Window bounds ("Midnight wrap", helper `entry_covers_minute`) and the vectors are `ctl-dt-002` and `ctl-dt-003`. This note supersedes the Ported module and test-function paths; the question stands.

### LC-R.2a-1. Does an encrypted command's reply carry the `salt/<hex>/` envelope in its control field? — owned by R.2a

- **Helper:** `command_word_of_control` in the protocol layer (named in
  `docs/spec/auth.md` §7.4; the single strip point), and the reply-value
  shape noted in the same section.
- **The doubt:** [I] replies to `enc`/`fenc` commands have been seen (in
  old capture notes, never by this library's own observation) with
  `LL.control` carrying `salt/<hex>/<command>` instead of the bare
  `dev/...` echo, and `fenc` reply values as plain base64 rather than
  percent-encoded. Routing must not *depend* on either shape; the
  stripper exists so it never has to.
- **Observe first (read-only):** with debug logging on (redacted),
  perform any ordinary authenticated session for a few minutes; one
  encrypted command's LL reply in the log (control field only, salt
  value redacted to length) is enough evidence.
- **Test (owner runs it):** no write beyond what the library sends
  anyway. Record, redacted: does the control field start with
  `salt/<hex>/`, and is the `fenc` value plain base64?
- **Pass:** the observed shape matches one of the two accepted shapes;
  the entry settles and the helper stays as specified.
- **Fail:** a third envelope shape appears (e.g. a different prefix or a
  doubled salt) — extend `command_word_of_control` in that one function
  and note the shape here.
- **Why it matters:** reply routing keys the whole auth state machine;
  a shape it cannot strip means commands time out on replies that
  actually arrived.
- **Result:** **Fail — a third shape, fixed** (2026-11-11, owner's Miniserver
  Gen 1, firmware 17.3.11.10, read-only `aioloxone info`). The reply to
  `getkey2` under `fenc` was a 364-byte text that is not JSON: base64 of 17
  AES blocks, the **whole** LL reply encrypted with the session key, not only
  its value. The session now decrypts such a text when an `fenc` command waits
  and routes the plaintext reply (`Session._whole_fenc_reply`); the value-only
  shape stays accepted. The fake serves it with `fenc_whole_reply=True`.
  Still open: the control field of the decrypted reply (bare or `salt/<hex>/`)
  was not logged; routing works either way.

### LC-R.2a-2. The pre-JWT `refreshtoken` path form on pre-10.2 firmware — volunteer wanted, owned by R.2a

- **Helper:** the pre-JWT refresh builder, removed with the 10.2 firmware
  floor (`docs/spec/auth.md` §4.9; see the Withdrawn note below).
- **The doubt:** [I] the trailing slash of
  `jdev/sys/refreshtoken/{tokenHash}/{user}/` (without which the hash
  would glue onto the command word) rests on an earlier client's behaviour
  note only; the v16 document names the pre-JWT refresh command but not this
  detail, and no device below firmware 10.2 has ever been contacted here.
  The house Miniserver (fw 17.2.8.28) cannot answer this — firmware
  ≥ 10.2 takes `refreshjwt` instead.
- **Observe first (read-only):** needs a volunteer with a pre-10.2
  Miniserver; read-only is not possible for a form question — this entry
  is a *capture* request, not a house test.
- **Test (volunteer runs it, with the owner's go):** one pre-JWT refresh
  against a dedicated test user on that device; record the command form
  that receives a non-404 `LL` answer.
- **Pass:** the slashed form is accepted — the entry settles with the
  capture id.
- **Fail:** the unslashed form is the accepted one — flip the one
  builder and note it here. If nobody ever runs this: keep the builder,
  keep the marker, the behaviour stays unreachable on modern firmware.
- **Why it matters:** a Gen 1 still on old firmware would otherwise
  refresh with a malformed command forever — and `Code 200` proves
  nothing, so it would look like success.
- **Result:** open

- **Withdrawn (2026-11-03, with the 10.2 firmware floor):** the path this
  entry asks about is **removed**, so the question can no longer be
  answered by our code: the supported firmware floor is 10.2
  (`docs/spec/auth.md` §4.9), the pre-JWT `refreshtoken` builder and its
  vector are gone, and Loxone's own client's pre-JWT refresh form carries
  no trailing slash either. The entry and its id stay here — the
  firmware-floor decision removed this path, it did not re-decide the entry
  above — because ids are never reused; nobody needs a pre-10.2 volunteer
  for us any more.

### LC-R.2a-3. Is the plain (unencrypted) `keyexchange` command accepted on firmware 17? — owned by R.2a

- **Helper:** the key-exchange command builder and the start sequence
  (`docs/spec/auth.md` §2.4; the spec follows the documented plain form).
- **The doubt:** [D/I] *Communicating with the Miniserver* v16 p. 9
  step 7 sends `jdev/sys/keyexchange/{b64}` as a plain command and Loxone's
  own web client sends it with request encryption disabled; but at least
  one earlier client encrypted the key-exchange line itself under a
  fixed AES key that appears in no Loxone document, and neither this
  library nor the observation record has a fw-17 capture of the very
  first command on the socket.
- **Observe first (read-only):** with debug logging on (redacted), the
  first outbound line of any normal connect is the evidence: is it
  `jdev/sys/keyexchange/...` in the clear, and does it receive
  `Code 200`?
- **Test (owner runs it):** no extra command, no write: one ordinary
  reconnect with logging; note the first command's form and its reply
  code (no key material in the log excerpt).
- **Pass:** plain `keyexchange` answered `Code 200` on fw 17 Gen 1 — the
  documented form is confirmed and this entry settles.
- **Fail:** the plain form is refused (400/401) — the start sequence
  switches to the encrypted key-exchange line in the one builder/helper
  named in the spec, and the fixed-key question reopens with it.
- **Why it matters:** every single connection starts with this command;
  a wrong assumption here is a total-failure mode, not an edge case.
- **Result:** open

### LC-R.2c-1. Alarm `dismv/{n}`: which argument re-enables the motion detector? — owner, write needed (Alarm)

- **Helper:** the Alarm motion builders — the `motion_on` / `motion_off`
  actions of `alarm_command()` and `Alarm.motion_command()` in
  `src/aioloxone/controls/security.py`. They are the single flip point.
- **The doubt:** [D vs implementation, I] *Structure File* v17 §Alarm
  1124-1128 documents `dismv/{number}` with "0 = disable movement, 1 =
  enable movement" — read as the value naming the *movement* effect,
  enabling detection means `dismv/1`. The shipped builder reads the
  argument as a *disable-motion* flag and therefore sends `dismv/0` for
  "enable". The two readings are exact opposites and the document's bullet
  is the only [D] anchor; nothing in `LIVE-CHECKS.md` (including the
  2026-09-13 arm/mode run) covers `dismv`. A wrong flip either disarms
  motion detection while the alarm is armed or leaves it live while the
  user believes it off. The R.2c spec follows the document
  (`docs/spec/controls/access-security.md`); the vector pair
  `ctl-se-005`/`ctl-se-006` pins the contradiction.
- **Observe first (read-only):** a project whose Alarm has
  `presenceConnected` true; note the detector's behaviour indicator in the
  Lox App while the alarm is armed.
- **Test (owner runs it):** with the alarm armed (drill mode or an
  inert test zone if the project has one — never leave the house
  un-protected longer than the test needs): send the builder's enable
  word, wait for the state to settle, trip or cover the detector and note
  whether motion is registered; then send the disable word and repeat.
  There is no documented `dismv` *state* — the observation is the
  detector's effect in the app, not the `Code 200` reply.
- **Note (2026-11-04, WP-G.14):** (a) Superseded helper pointer: the single flip point is the `motion_on`/`motion_off` pair frozen as `alarm_command` / `Alarm.motion_command` in `docs/spec/controls/access-security.md` §Alarm; vectors `ctl-se-005`/`ctl-se-006` pin the documented reading. (b) The "shipped builder" sentence describes the pre-rewrite library; the spec follows the document (`dismv/1` enables) and the rewrite builds the document's reading until this run answers. This note supersedes the Ported-module path; the test stands unchanged.
- **Pass:** the document's reading holds — `dismv/1` makes motion count,
  `dismv/0` suppresses it — the builder flips inside the one helper and
  the spec stands as written.
- **Fail:** the app shows the opposite (current builder behaviour is
  right) — keep the builder, fix the spec line and this entry's
  [D]-interpretation, and record the observed pair here with the date.
- **Result:** open

### LC-R.2c-2. Decimal form and `hsv(...)`/`temp(...)` separators on the io command path — owner, write needed (ColorPickerV2, Jalousie)

- **Helper:** the shortest-decimal number formatter
  (`format_temperature` in `src/aioloxone/controls/climate.py` and the
  colour/percent argument formatting in the controls package) plus the
  two colour command builders — together the flip points named by
  `docs/spec/controls/README.md` §Numbers.
- **The doubt:** [D partial + I] every documented command example uses
  plain dot decimals (`default/8`, `moveToPosition/100`,
  `temp(100,4483)`), the *Structure File* grammar shows
  `hsv({hue},{saturation},{value})` without spaces, and field traffic
  shows `hsv(10, 20, 30)` with `", "`. Unverified on hardware: whether
  the separator inside the parentheses matters, whether a dot decimal is
  accepted regardless of the project's locale, and whether a trailing
  `.0` (`manualPosition/70.0`) is always treated as `70`. The specs
  require the shortest dot form and emit the documented **unspaced**
  colour separator — `hsv(210,50,80)` — because that is the *Structure
  File* grammar and the document's own state example (`temp(100,4483)`)
  [D §ColorPickerV2 2261-2264, 2203]; the spaced `", "` form seen in older
  field traffic is tolerated **on read** but is unverified as *required*,
  and the separator is one constant
  (`docs/spec/controls/lighting.md` §ColorPickerV2, the `hsv`/`temp` command
  rows; `ctl-lt-013` pins the unspaced form on a planned turn-on).
- **Observe first (read-only):** if a capture of the Lox App's own
  commands for these actions exists (recorded frames), that is the
  strongest evidence — check it before writing anything.
- **Test (owner runs it):** on one ColorPickerV2 send
  `hsv(210, 50, 80)` and `hsv(210,50,80)`, then `temp(50, 4000)`; on a
  Jalousie send `manualPosition/70` and `manualPosition/70.0`. Read the
  `color` / position state back after every send — a `Code 200` with
  `"0"` is also what an unknown command answers, so only the read-back
  decides.
- **Note (2026-11-04, WP-G.14):** (a) Superseded helper pointer: the flip points are the shared shortest-decimal number rule of `docs/spec/controls/README.md` §Numbers on the wire, the temperature formatter named in `docs/spec/controls/climate.md` (frozen name `format_temperature`), and the colour-command rows of `docs/spec/controls/lighting.md` §ColorPickerV2 (`ctl-lt-013` pins the unspaced form). (b) The spaced form now has a documented witness: *Structure File* v17 §LightsceneRGB L4263 prints the *state* example `hsv(0, 100, 100)` with `", "`, while §Lightsequence L2208 and §ColorPickerV2 print the unspaced grammar — read tolerance is documented behaviour on both spellings, the emitted separator stays one constant. This note supersedes the Ported-module paths; the test stands.
- **Pass:** every form above lands identically → the spec's shortest-form
  rule stays a cosmetic choice; record the accepted forms here.
- **Fail:** a form is refused or misread (e.g. a comma-locale project
  wanting comma decimals) → flip the number helper and the colour
  separator constant once each, and record which form the firmware wants.
- **Result:** open

### LC-R.2b-1. Firmware version shapes, the 7.0 floor claim (superseded — see the 2026-11-04 note), and the firmware-11-15-reports-8 claim — volunteer with firmware 11–15 wanted

- **Helpers:** the three firmware helpers of the rebuilt structure layer
  (normalise-to-string, numeric-parts, at-or-above-floor — named per
  `docs/spec/structure.md` SR-2.1 to SR-2.4); the version source is the
  reachability reply of `jdev/cfg/apiKey` [D].
- **The doubt:** [I] three stacked claims. (1) Which generations deliver a
  firmware version as a dotted string and which as a list of parts (the
  structure file itself carries no firmware field on current firmware
  [D absence, v16+v17 `msInfo`], so the list-vs-string duality rests on no
  allowed source). (2) The supported floor `(7, 0, 0)` — when the JSON
  websocket protocol (tokens, structure download) actually became
  available is not documented in the allowed inputs. (3) The circulated
  claim that devices on firmware 11 through 15 report a version whose
  first part is `8` has no source at all; the spec deliberately makes
  generation classification come from `msInfo.miniserverType` alone
  [D v17 p. 10] so the claim is non-load-bearing.
- **Observe first (read-only):** on each device you have, `GET`
  `/jdev/cfg/apiKey` and record only the shape of `version` (part count,
  string vs list, first part) — no hostnames, no serials.
- **Test (owner or volunteer runs it):** on a Gen 2 device or any device
  with firmware 11–15, record `version` from `cfg/apiKey` plus
  `msInfo.miniserverType` from the structure file (redact everything
  else). On a 6.x or 7.0.x device, additionally try one library connect
  (read-only commands only) to see whether the protocol floor is where the
  spec puts it.
- **Pass:** each generation's version shape is named; the floor is
  confirmed at 7.0 (or the first version that serves the protocol is
  named); the 11–15 claim is either observed or declared false.
- **Fail:** none expected to "fail" — this is a survey. Any result changes
  one named helper (the floor constant or the part parser), not callers;
  if a generation sends a new shape, extend the parser in that one place.
- **Why it matters:** the floor drives an "unsupported firmware" repair
  issue; a wrong claim hardened into the API would mislead users of old
  devices forever.
- **Note (2026-11-04, WP-G.13):** the floor framing of item (2) is
  superseded on the spec side. `docs/spec/structure.md` SR-2.3 now pins
  `MINIMUM_SUPPORTED_FIRMWARE = (10, 2, 0)` — the floor is this library's
  decision sitting where its only specified token path (JWT acquisition,
  `auth.md` §4.9) begins [D Communicating v16 p. 4, 29], not a claim about
  the first firmware that served the websocket protocol; the merged
  `(7, 0, 0)` constant is a flagged carry-over awaiting the structure
  lane's flip. Survey items (1) (string-vs-list shapes per generation) and
  (3) (the 11–15-reports-8 claim) stand unchanged, and SR-2.1/SR-2.4 keep
  their [I, LC-R.2b-1] tags on exactly those two halves. The optional
  "try one library connect on a 6.x/7.0.x device" step below is no longer
  a floor test — it is corroborating curiosity about what old devices
  speak, and it stays because it is read-only.
- **Result:** open (needs volunteers; the owner's house is Gen 1, fw 17)

- **Dated note (2026-11-03, WP-G.11):** the **7.0-floor framing of this
  entry is withdrawn** - the supported floor is 10.2 and auth.md 4.9 is
  now tagged [P on D v16 p. 4, 29]: the floor is the library's decision
  built on documented JWT facts, no library path below 10.2 exists
  (T-22). The version-shapes half of the entry (reply shapes, the
  firmware-11-15-reports-8 claim) stays open and keeps this id.

### LC-R.2b-2. Structure-file key spellings in the wild — read-only survey, any project per generation

- **Helper:** the spelling-tolerance read in the rebuilt parser
  (`docs/spec/structure.md` SR-1.9).
- **The doubt:** [I] which spellings real files actually send. Documented:
  the area-unit key is mis-spelled `squareMeasureligh` in the *Structure
  File* document (v16 and v17) while the 2026-10-18 device capture sends
  `squareMeasure`; the reload marker is documented and observed lowercase.
  Unobserved: whether any file ever sends the all-initial-capital
  `LastModified` variant the parser tolerates defensively.
- **Observe first (read-only):** for one project per firmware generation
  you can reach, list which of {`lastModified`, `LastModified`,
  `squareMeasure`, `squareMeasureligh`} occur as top-level or `msInfo`
  keys. Key names only — no values, no names, no serial.
- **Test (owner runs it):** feed the same file through the rebuilt parser
  and confirm the marker and area unit are found.
- **Pass:** every spelling survey turns up is resolved by the tolerance
  rule, in this order: file-real spelling first, documented spelling
  second.
- **Fail:** a spelling the parser misses — add it to the one tolerance
  helper and its table test; if the survey never shows the capital
  variant, drop that branch and this entry's open doubt.
- **Why it matters:** a missed marker means the document is re-downloaded
  or never refreshed; a missed area unit shows wrong room sizes.
- **Result:** open

### LC-R.2b-3. Unit-suffix census — which unit texts do real format strings carry? — read-only, one volunteer project wanted

- **Helpers:** the format parser of the rebuilt structure layer
  (`docs/spec/structure.md` SR-5.1 to SR-5.5) and the unit-category table
  (section 5.4), whose [I] rows are illuminance/irradiance (`lx`, `W/m²`),
  coordinate degrees, the energy `MWh` spelling, and the single-letter
  time suffixes.
- **The doubt:** [I] the category table pins each unit text to a document
  citation, a Config-binary literal, or a captured format; the four rows
  above have none of those. Loxone has no unit enum — the unit lives in
  user-editable format strings [R] — so the truth is a census, and the
  census also proves the pinned rows are complete enough.
- **Observe first (read-only):** from one project's `data/LoxAPP3.json`,
  extract every format-bearing string (`actualFormat`, `totalFormat`,
  `totalFormatNeg`, `storageFormat`, `format` inside `statistic.outputs`
  and `statisticV2`, the `weatherServer.format` values), and report the
  *distinct format strings with their unit suffixes* — no names, no
  uuids, no values.
- **Test (owner runs it):** run the parser over the census; every unit
  text must classify (unit extracted, kind set) and every census unit
  either already sits in the table or gets a new row with the census as
  its source.
- **Pass:** census is a subset of the table plus named additions; the four
  [I] rows are confirmed, corrected or emptied.
- **Fail:** a unit text the parser mangles (e.g. strips part of it, or a
  multi-conversion format) — fix the one format parser and its vector.
- **Why it matters:** display units and numeric-vs-text classification are
  derived from these strings on every consumer; a mis-parse silently
  labels a number as text or drops a unit.
- **Result:** open

### LC-R.2b-4. Cover locks (manual / automatic / all) — is there any structure-file or command reach for them? — volunteer with cover locks configured

- **Helpers:** none in the structure layer by design
  (`docs/spec/structure.md` SR-6.5): the rebuild models only the
  documented `locked` (QI) state and the `jLockable` flag, and explicitly
  never uses the `isAutomatic` operating-unit flag as a lock.
- **The doubt:** [I] a cover lock is commonly configured in three
  categories (manual operation, automatic operation, all), but no
  structure-file section, command path, capture, or Config note in the
  allowed inputs delivers those categories over this API. The doubt is
  whether they arrive at all — as extra states, as commands, or only
  inside Loxone's own UI.
- **Observe first (read-only):** on a volunteer project with cover locks
  configured (any block locking the manual and/or automatic operation),
  list the *state names and detail keys* one affected Jalousie delivers,
  and watch its state pushes while the owner engages and releases each
  lock from the app. Key names and value shapes only, redacted.
- **Test (owner runs it):** with a lock engaged, drive the cover from the
  app (owner action) and watch which streamed states flip; optionally
  attempt one library command and read the position state back (AGENTS
  rule 7).
- **Pass:** either "not reachable over this API" (the model stays as
  specified) or a named set of states/commands — which then enters R.2c's
  shading spec with this entry as its evidence, never as structure data.
- **Fail:** nothing to fail; an observation that `isAutomatic` ever gates
  writability on its own would contradict [D v17 p. 87] and must be
  recorded loudly here.
- **Why it matters:** the difference between "the API cannot see the
  lock" (say so honestly) and "we silently fight the user's lock" (the
  silent no-op trap).
- **Result:** open (volunteer wanted)

### LC-R.2b-5. Does any control's `states` entry ever carry a JSON list of uuids? — read-only survey

- **Helper:** the tolerant state-map read (`docs/spec/structure.md`
  SR-1.2): list values never enter the typed state-name map; their uuid
  strings still count for the belongs-to-this-server index.
- **The doubt:** [I] that Loxone ever writes a list into a control's
  `states` map. The document only says `states` is a "list of state uuids
  for the control" (a name-to-uuid map) [D v17 p. 15]; every state value
  seen in captures and corpus shapes is a string. The claim that some
  blocks carry lists rests on the pre-rewrite code alone.
- **Observe first (read-only):** on any project, walk every control's
  `states` object and report which types (not names) carry a JSON array
  instead of a string, with the array's element type.
- **Test (owner runs it):** feed that file through the parser; confirm the
  list-valued entries are absent from the typed map yet their uuid
  strings appear in the belongs-to index.
- **Pass:** either no lists anywhere (drop the tolerance branch and this
  entry) or a named set of types (then those types join the R.2c per-type
  spec with this evidence).
- **Fail:** a list the parser crashes on — fix the one read.
- **Why it matters:** the belongs-to index is a security boundary (foreign
  uuids must be refused); a missed nesting leaks an "unknown uuid"
  rejection for a legitimate state.
- **Result:** open

### LC-R.2b-6. How deep does the uuid and credential walk have to go? — read-only survey over one full project

- **Helpers:** the index walk and the credential-state walk
  (`docs/spec/structure.md` SR-4.2, SR-7.1): both descend every section
  and every nesting level rather than hard-coding section names.
- **The doubt:** [I] that uuid-bearing and credential-bearing blocks can
  only be found by a whole-document walk. Observed nesting: controls
  (with `subControls`), message-center blocks; autopilot-style nesting is
  shaped but never decoded [O capture shapes]. Whether *any other* section
  (media server, custom payloads) can hold a `uuidAction` or an
  `NfcCodeTouch`-shaped block is not settled.
- **Observe first (read-only):** over one full project file, report
  (count and section path only — no uuids) where objects carrying
  `uuidAction` or a `states` map occur outside the controls and
  message-center sections.
- **Test (owner runs it):** build the index from that file; confirm every
  uuid the survey found is in the belongs-to set, and that a nested
  credential-shaped block (if any exists) lands in the credential set.
- **Pass:** the whole-document walk finds everything (rule stands).
- **Fail:** nothing found outside the two sections — the walk may stay
  whole-document (cheap insurance) or narrow to named sections; record
  the choice here so R.3 does not re-litigate it.
- **Why it matters:** a uuid missed by the index looks like a foreign
  device; a credential block missed by the walk publishes its values.
- **Result:** open

### LC-R.2b-7. `userRights`: which shape per generation, and what do the bits mean? — read-only survey

- **Helper:** the current-user rights read (`docs/spec/structure.md`
  SR-3.1): an integer is preserved whole, a list is filtered to its
  strings, anything else becomes empty; the model never decodes bits.
- **The doubt:** [D v17 p. 10] documents the current user's rights as a
  list of permission strings; the read-only capture of 2026-10-18
  delivers `userRights` as an **integer bitmap** (all bits set) instead,
  and no document mentions the difference. Which shape each generation
  delivers — and, if the bitmap is the going form, which bit names
  which permission — is unsettled.
- **Observe first (read-only):** on any Gen 1 and any Gen 2 device,
  download the structure file and report only the **JSON type** of
  `msInfo.currentUser.userRights` (list or integer); for the integer
  form, report the value's popcount, not the value.
- **Test (owner runs it):** run both forms through the typed view;
  confirm the integer survives unchanged and a list keeps only its
  string members.
- **Pass:** shapes named per generation (a documented [X]-style
  correction to p. 10 joins this entry); if a permission-bit table
  surfaces, the model MAY decode it in a later package — until then
  the raw value stands.
- **Fail:** a third shape (object, mixed list) — widen the read and
  record it here.
- **Why it matters:** the file-real-first rule (SR-1.9) must not
  silently drop the real value, and a wrongly decoded bitmap would
  advertise permissions the user does not have.
- **Result:** open

### LC-R.2d-1. Do encrypted commands need the NUL terminator on their plaintext? — owned by R.2d

- **Helper:** `encrypted_command` — the single encrypted-command builder
  of the auth layer (named in `docs/spec/transport.md` §5.6; the wire
  form itself is `docs/spec/auth.md` §7.2). One `+ b"\0"` or its absence
  is the whole flip.
- **The doubt:** [I] the plaintext `salt/{salt}/{command}` is terminated
  with a single NUL byte before AES. Every documented example of the
  form omits the terminator; the only proven record of firmware
  accepting it comes from the earlier client's years of field operation,
  restated here as behaviour (WP-R §3) — no capture in this repository
  shows which form the Miniserver requires, tolerates or ignores.
- **Observe first (read-only):** any ordinary authenticated session
  already sends the terminated form (the token login rides the
  encrypted path). A decrypt failure surfaces as `401` on an encrypted
  request — if today's sessions log in, the terminated form is at least
  accepted.
- **Test (owner runs it):** the plaintext must be **block-aligned** or the
  test proves nothing: with zero padding, a plaintext and that plaintext
  plus one NUL encrypt to the *same* bytes unless the length is a multiple
  of 16 (pinned in `docs/spec/vectors/crypto.json`,
  `aes-256-cbc-unaligned-nul-same-as-stripped`). So: (1) have
  the builder print `len(plaintext)` for the encrypted login command and
  record the **length only** — never the plaintext, never a hash; (2)
  choose the message-salt byte count (the salt generator's length is the
  knob: 2–8 random bytes → 4–16 hex characters) so that length is an exact
  multiple of 16, and note the byte count you used; if no value in that
  range lands on a multiple of 16 with the user name you must test, run
  the same comparison on another encrypted command whose plaintext you can
  lengthen; (3) with the alignment fixed, run one login with the
  terminator stripped and one with it restored — `nul_terminated` on the
  single encrypted-command builder (`docs/spec/auth.md` §7.2, default:
  stripped), a one-line local change, never committed; a fresh session per
  attempt. (4) Record per attempt only `Code 200` / `401` / transport
  error, plus the aligned length — no payloads.
- **Pass:** both forms log in → the terminator is decoration; drop it
  from the builder and settle this entry as "not required". Only the
  terminated form logs in → keep it and settle this entry as [O] for
  the generation tested.
- **Fail:** only the *stripped* form logs in (third outcome) — drop the
  terminator and record the surprise here; ambiguous results across
  generations — record the split per firmware version and the builder
  gains a version gate in that one function.
- **Why it matters:** if firmware rejects the form we send, every
  encrypted command — token acquisition, token auth, secured commands,
  the explicit kill — fails on that device, and nothing below the auth
  layer explains why.
- **Result:** open

- **Dated note (2026-11-03, WP-G.11, owner q.2 / T-59):** the owner
  re-confirmed **`nul_terminated=False`**, and this entry's "Observe
  first" framing gets one correction: the *cost* of the default no
  longer hangs on this check alone. auth.md 7.2's owner note makes the
  dependency explicit - a firmware that rejected an aligned plaintext
  would answer `401` on a token command, the machine retries ONCE with
  a fresh key and the token is KEPT (auth.md 4.4a, 4.7), so the default
  can cost a round trip but never a token or a password re-entry. What
  remains genuinely open here is only which padding shapes firmware 17
  accepts and sends.

- **Dated note 2 (2026-11-03, WP-G.11, T-59):** the entry text above
  that speaks of a plaintext "terminated with a single NUL" as what
  ordinary sessions send is **stale**: it describes an earlier project's
  wire, and the normative default of this spec is the opposite -
  `nul_terminated=False` with the plaintext exactly `salt/{salt}/{cmd}`
  (auth.md 7.2). What this entry observes is whether firmware 17
  *requires* the byte this default does not send, nothing more.

### LC-R.2d-2. How long does a booting Miniserver actually answer 401? — owned by R.2d (bench device wanted)

- **Helper:** `should_escalate_auth_failure(consecutive, first_failure,
  now)` — the pure predicate of `docs/spec/transport.md` §7.5, vector
  pinned by `docs/spec/vectors/transport.json` (`escalate-*`). The two
  constants (5 consecutive, 300 s) live in the tuning module.
- **The doubt:** [I] escalation to `AUTH_REQUIRED` happens only after
  ≥ 5 consecutive credential rejections spanning ≥ 300 s. The
  conjunction follows the shape of the 2026-09-02 incident (a
  reboot-time 401 treated as dead credentials left an installation
  unavailable ≈ 10.5 h), but no measurement in this repository says how
  long a rebooting Miniserver really rejects *valid* credentials, nor
  whether it ever does at all on current firmware.
- **Observe first (read-only):** none needed before the test — the test
  itself is the observation. Do not volunteer the house device without
  the household's consent; a bench device is the wanted hardware.
- **Test (owner/volunteer runs it):** with the library pointed at a
  bench Miniserver that is about to reboot (restart from Loxone Config
  or a power cycle), let it attempt logins per its normal pass policy;
  record, minute by minute: rejected-login count and the moment the
  first login succeeds. No payloads, no credentials.
- **Pass:** first success arrives within 300 s and within 5 consecutive
  rejections → the window as specified never escalates a healthy
  reboot; settle with the observed numbers.
- **Fail:** rejections validly outlast either bound → raise the two
  constants in the tuning module (both are single values) and record
  how long they actually last; conversely, if no 401 phase is ever
  observed, note that here and the window stays as the cheap defence it
  is.
- **Why it matters:** escalation is terminal — it raises the reauth
  flow for a human. Too eager wakes the user on every firmware update;
  too lazy hides genuinely wrong credentials for minutes longer than
  the consumer can explain.
- **Implemented (A.7, 2026-11-10):** the supervisor counts password-login
  rejections (`LoxoneInvalidCredentialsError`) per outage and escalates
  through the policy row `LL 401 (password, escalated)` only when the
  predicate holds; the quiet row logs at DEBUG. The count restarts on any other
  ending and on a pass that reached `CONNECTED`. Since the owner ruling of
  2026-11-11 the **first pass under `run()` gets the same window** (the session
  stays `CONNECTING` while it retries); only a bare `connect()` outside `run()`
  raises its own 401 at once. If the test can, also restart the client during
  the reboot so the 401s land on a first pass, and record that it stays quiet.
- **Record in addition:** the log lines `Miniserver pass ended (LL 401 …)` with
  their timestamps give the rejection count and span directly.
- **Result:** open

### LC-F.6-1. Does `authwithtoken` answer with a bare JSON string or an LL envelope? — owned by F.6 (auth lane consumes it)

- **Helper:** `ll_value_shape` — the reply-shape classifier named in
  `docs/spec/protocol.md` §6.4 (one sans-I/O function that names the
  shape of an LL text reply: `LL` envelope with string value, `LL`
  envelope with object value, bare JSON document, bare JSON string, HTML
  error page). The bare-JSON-string branch of the `authwithtoken` reply
  is the [I] rule this entry carries.
- **The doubt:** [I] an earlier spec claimed `authwithtoken` answers
  with a bare JSON *string* (the raw token, not an envelope), tagged as
  observed. It is not observed anywhere in this repository: the fw-17
  LL-algebra record does not list that shape, the RE notes and the
  read-only live captures do not contain an `authwithtoken` reply at
  all, and the only corpus entry that shows it (`ll-dialects`) is
  hand-built `"source": "synthetic"`. Loxone's own web client reads the
  `authwithtoken` reply as an `LL` **envelope whose object value**
  carries `tokenRights` (`modules/WebSocket.js` `_authWithToken`, which
  returns the object's `validUntil` alongside it; that field is then
  consumed in the token store, `modules/TokenHandler.js`) — read as
  behaviour only, not transcribed — so the [X]/documented expectation
  is an envelope with an object value, not a bare string.
- **Observe first (read-only):** none — this is a single reply shape and
  the test itself is the observation. Do not open a token-login session
  against the house device just to see a reply; run the one deliberate
  read-only capture below.
- **Test (owner runs it):** on any firmware generation with token auth
  enabled, capture the single `authwithtoken` reply frame and record
  **only** two things about it (never the token, never a JWT, never a
  credential): (a) is the reply an `LL` **envelope** or a **bare JSON
  value**? (b) is its `value` a JSON **string** or a JSON **object**? A
  one-line classification, `[O] envelope/object` or `[O] bare-string`, is
  the whole result. Redact the frame; no payload bytes enter the repo.
- **Pass:** classification recorded → set **Result:** to it and align
  `protocol.md` §6.4: if `envelope/object`, the [X] shape is confirmed
  and the bare-string branch stays only as a tolerated *classifier*
  output; if `bare-string`, promote §6.4's bare-string claim to [O] for
  the generation tested.
- **Fail:** reply never arrives (token auth disabled on that unit) →
  leave this entry open, try a generation where a token exists; do not
  fall back to the synthetic corpus shape as evidence.
- **Why it matters:** the auth state machine consumes this reply to
  finish a token login. Building it to the wrong shape (parsing a bare
  string when firmware sends an envelope, or vice-versa) breaks token
  auth on real hardware, and the failure looks like a dead token rather
  than a shape mismatch.
- **Result:** open

- **Dated note (2026-11-03, WP-G.11):** the shared vocabulary for reply
  shapes is now the seven-name dialect matrix of protocol.md 6.5a: this
  check's two candidate outcomes are **`upper_code_object`** (the
  document/[X]-backed success shape) and **`bare_json_string`** (the [I]
  variant) - `vectors/ll.json` (`bare-json-string-token-reply`) and
  `vectors/auth-machine.json` (`am-token-check.200-auth-envelope`,
  `am-token-check.200-auth-bare-string`) use exactly these names, and
  the observation written back here should use them too.

### LC-F.7-1. How long is a one-time key usable for a token command? — owned by F.7 (auth lane consumes it)

- **Helper:** `TOKEN_KEY_MAX_AGE` — the single constant behind the
  `*-stale-key` transitions of `docs/spec/auth.md` §4.10 and the retry rule
  of §4.4a. One value, one place.
- **The doubt:** [I] when a token command's hash was made with a key the
  Miniserver has already forgotten, the reply is `401` — the same code a
  dead token gets. The spec reads a `401` as "key expired, retry once with
  a fresh key" when the key is older than a bounded window, and as "token
  dead" inside it. The window's value, 4.5 s, is another client's shipped
  number (5 s minus a ping allowance, `modules/WebSocket.js`
  `HASH_VALID_TIME`), not a documented firmware timeout, and no capture
  here shows how long firmware really accepts a key.
- **Observe first (read-only):** run a token session for a day with debug
  logging on (redacted): one `refreshjwt` that answers `401` and is then
  answered by a successful retry after a fresh `getkey` is the whole
  signal. Record the seconds between the key request and the `401`; never
  the key, never the token.
- **Test (owner runs it, one dedicated test user):** three deliberate
  refreshes on an aged key — fetch the key, wait 10 s, 30 s, then 120 s,
  and send the refresh in the aged form once per wait. Record per attempt
  only the numeric reply code and whether the follow-up retry with a fresh
  key succeeded. No payload, no credential, and the token is never
  written to: the refresh command carries a hash of it.
- **Pass:** aged attempts fail and the fresh-key retry succeeds → read the
  boundary off the three waits, set `TOKEN_KEY_MAX_AGE` clearly below it
  and settle this entry with the observed number.
- **Fail:** a `401` also arrives on a key fetched seconds before the
  command → the window is not the explanation; keep exactly one retry per
  command, keep never marking the token dead from a first `401`, and
  record that here so the auth lane re-opens §4.4a's reading.
- **Why it matters:** this is the difference between "refresh hours after
  login works" and "every long-running install drops a valid token and
  demands the password again" — the exact defect the review found (S-14).
- **Result:** open

- **Dated note (2026-11-03, WP-G.11, T-28):** the [X] this entry was
  built on is **dead code**: lxcommunicator's `_handleUnauthorized`
  (with `HASH_VALID_TIME` = 5 s - 500 ms) is a static handler with **no
  caller**, and its live token path marks the token invalid on ANY 401
  (both re-read for behaviour). The age gate is therefore retired along
  with `TOKEN_KEY_MAX_AGE`, and auth.md 4.4a states a pure [P] policy:
  the FIRST 401 to a token command - whatever the key's age - retries
  once with a fresh key; the SECOND 401 drops the token. This entry
  becomes the observation anchor for that policy: Pass = the retried
  command with the fresh key is accepted (the policy pays); Fail =
  firmware 17 answers 401 twice as a rule - then the retry is latency
  only and flips back to drop-on-first-401. A measured key lifetime, if
  one ever shows up, is the only thing that could justify re-introducing
  a documented age gate.

### LC-F.7-2. Does an encrypted command's reply echo the inner command or only `enc`? — owned by F.7 (transport consumes it)

- **Helper:** `command_word_of_control` (`docs/spec/auth.md` §7.4) plus the
  FIFO fallback and request-side classification of §7.4a and §7.5. Both
  shapes already work; this entry decides which one is the rule.
- **The doubt:** [I] the reply's `control` field is the routing key for the
  whole auth machine, and for an encrypted command two shapes are possible:
  the **inner** echo (`salt/<hex>/<command>`, the question of LC-R.2a-1) or
  the **outer** echo (`dev/sys/enc/{cipher}`), which names no inner command
  at all. Only the inner shape has ever been noted here, in old capture
  notes; the outer one is unrecorded by this library. If firmware sends the
  outer echo, an encrypted `authwithtoken` reply can only be recognised
  from what the client sent — and if a client guessed wrong, either the
  auth machine times out or a secret reply reaches a subscriber.
- **Observe first (read-only):** one ordinary authenticated session with
  debug logging (redacted), one encrypted command in it. Record **only**
  which of the three shapes the `control` field carried — inner with salt
  envelope, inner bare, or outer `enc` — and whether the value was plain
  base64. Nothing else, no payload bytes.
- **Test (owner runs it):** no write beyond what the library sends anyway;
  the one-line shape classification of that single reply is the result.
- **Pass:** inner echo → the FIFO fallback stays a tolerated branch; outer
  echo → it becomes the rule, the transport must classify from the
  outstanding request (as §7.5 already requires), and the correlation key
  must never contain the cipher text.
- **Fail:** a third shape (a doubled envelope, a hash segment, a route the
  extractor cannot walk) → extend `command_word_of_control` in that one
  function and record the shape here.
- **Why it matters:** reply routing decides both whether token
  authentication completes and whether auth replies stay away from
  subscribers; a shape the extractor cannot walk fails as a dead token or
  as a secret leak, never as a clear error.
- **Result:** open

### LC-F.7-3. Does one key serve one token command, and what shape is `getkey`'s reply? — owned by F.7 (auth lane consumes it)

- **Helper:** the single key-request builder (`jdev/sys/getkey`) and the
  `TOKEN_KEY` state of `docs/spec/auth.md` §4.4a / §4.10 — the rule that
  every token-hash command is preceded by its own key request.
- **The doubt:** [D + I] the document says each token command hashes the
  token "with the result of a getkey-Request", and Loxone's own client does
  ask again before every token command — but whether firmware *requires* a
  fresh key per command, or merely tolerates a reused one, is unobserved
  here, and so is the reply's shape (a bare key string or an object). Both
  change what the machine must persist: a reused key would make the
  per-command request a policy choice rather than a requirement, and a bare
  string reply means `hashAlg` has to come from the token record (§3.1a).
- **Observe first (read-only):** with debug logging on, one ordinary day of
  a token session: count `getkey` requests and token commands in the
  redacted log — **counts only**, never values — and note whether each
  `getkey` reply was a bare string or an object.
- **Test (owner runs it, one dedicated test user):** `checktoken` writes
  nothing, so it is the probe. With one key fetched, send `checktoken`
  twice in a row; then fetch a fresh key and send it a third time. Record
  the three reply codes. No token, no key, no user name in the record.
- **Pass:** the second send on the same key also succeeds → one key is
  reusable, and §4.4a's per-command request stays as the cheap,
  timing-proof policy it is claimed to be (keep it, note the observation
  here). A fresh key always succeeds in every ordering.
- **Fail:** the second send answers `401` → one key is strictly one-time,
  the §4.4a rule is a hard firmware requirement, and the only allowed
  retry is the stale-key retry of §4.4a with its window from LC-F.7-1.
- **Why it matters:** it decides whether a refresh hours after a login can
  work at all. Get it wrong and the library throws away valid tokens on
  reconnect — the failure the review recorded as S-14, where a valid token
  becomes a "dead" one.
- **Result:** open

### LC-F.9-1. `nfcLearnResult`: streamed shape of the NFC learn result — owner, read-only (NFC reader wanted), owned by F.9

- **Helper:** the `nfcLearnResult` row of the credential-state rule and its
  element-wise redaction (`docs/spec/structure.md` SR-7.1/SR-7.2, vectors
  `SI-22`/`SI-23`).
- **The doubt:** [I] the *Structure File* document lists `nfcLearnResult`
  as a state of NFC Code Touch holding "json array with nfc objects" whose
  `id` is "Tag Id, always given" [D v17 p.91], but no capture in this
  repository has observed how the value reaches the client: JSON *text* on
  the text-state table (the rule's assumption) or an already-parsed
  structure; whether the array can be empty; and whether the documented
  error sentinels (`…E8`, `…EE`, `…EF`, all-zeros) appear as entries after a
  failed learn — the redaction rule deliberately keeps those constants
  unredacted.
- **Observe first (read-only):** connect to a project with an NFC Code
  Touch, subscribe to the control's states, and record only the *shape* of
  the `nfcLearnResult` value (text vs. structured, entry count, which
  member keys occur). Never write `id`, `name` or `userUuid` values
  anywhere — they are the credentials this rule exists to hide (AGENTS
  rule 2).
- **Test (owner runs it):** if willing, start a learn cycle on the reader
  and record whether the state updates and whether a sentinel entry
  appears on an authentication failure; confirm the rebuilt redaction
  marked every `id` and every personal `name` in the debug log.
- **Pass:** the value parses as a JSON array of objects (text or parsed),
  element-wise redaction leaves only uuids, a `0` name and the documented
  sentinels → settle this entry with the observed shape.
- **Fail:** another delivery form → extend the one redaction helper and the
  SR-7.1 row in that single place; a value that never parses proves the
  whole-value fail-safe right, keep it.
- **Why it matters:** the tag `id` is an NFC credential; AGENTS rule 2
  forbids logging it, and the rule that hides it must match the value form
  the stream actually carries, or it silently passes credentials through.
- **Result:** open

### LC-F.10-4. Analog states: does any named state carry a no-value marker? — volunteer wanted (any analog sensor)

- **Helper:** `analog_value` — the one place a *named* analog state could
  consult a no-value marker; the generic decode has none by design
  (`docs/spec/controls/inputs.md` §InfoOnlyAnalog).
- **Tests that depend on it:** `docs/spec/vectors/controls-lighting-inputs.json`
  `ctl-in-004`/`ctl-in-005` pin the absence of a generic sentinel — −1.0 and
  0.0 are readings, only a missing or non-numeric value is no reading.
- **The doubt:** [I] — the deleted rule read a generic −1.0 on any analog
  state as "no reading". The *Structure File* §InfoOnlyAnalog defines only
  `format` and `value`, no sentinel [D absence], and −1.0 °C is a real frost
  value the rule would delete. Whether some *named* state (a channel not yet
  connected, a sensor-specific slot) instead reports a marker value has never
  been observed.
- **Observe first (read-only):** with one analog channel still unwired or its
  sensor unplugged, `aioloxone raw --uuid <uuid>` on that state: note
  whether the value is absent, 0, −1, or another constant, and compare with
  the same state once the channel reads a real value.
- **Test (owner runs it):** read-only as above; no command is sent. Record
  the value the disconnected channel reports, if any.
- **Pass:** a disconnected/unavailable channel reports the marker (or nothing)
  distinctly from any plausible real reading → `analog_value` gains the
  per-state marker and this entry settles with the observed value.
- **Fail:** the channel reports a value indistinguishable from a real one
  (typically 0) → no marker exists for that state; the generic decode stays
  exactly as specced and the entry settles negative.
- **Why it matters:** a marker treated as data shows a phantom −1 °C or 0 °C
  sensor for ever; real data treated as a marker silently hides a frost
  reading the user relies on.
- **Result:** open

### LC-F.10-5. Daytimer windows: which minute edges are covered — [from, to)? — owner, read-only (any daytimer schedule)

- **Helper:** `entry_covers_minute` — the single comparison where endpoint
  inclusivity lives (`docs/spec/controls/daytimer.md` §Mode ids and window
  bounds).
- **Tests that depend on it:** `docs/spec/vectors/controls-energy-audio-weather-system.json`
  `ctl-dt-002` pins the half-open reading, `ctl-dt-003` the midnight-wrap
  companion.
- **The doubt:** [I] — the document gives `from`/`to` as minutes since
  midnight and never states which endpoints are covered. The half-open
  reading `from` inclusive / `to` exclusive is the one that makes consecutive
  schedule entries tile without overlap or gap; the closed reading gives the
  boundary minute to both neighbours. (The minutes *domain*, the `24:00`
  rendering and out-of-domain reporting are protocol.md §9.4 — settled
  there, not this question.)
- **Observe first (read-only):** read one app-created daytimer entry (e.g. a
  window the app shows as 08:00–09:00) from the identifier-4 table — its
  availability is LC-A.3-2 — and note the stored `from`/`to`.
- **Test (owner runs it):** read the block's active entry at the boundary
  minutes: at `from` exactly, one minute before `to`, and at `to` exactly
  (`aioloxone raw --uuid <daytimer-uuid>`; no command is sent).
- **Pass:** the entry is active at `from`, inactive at `to` — half-open, as
  specced; settle here with the observed minutes.
- **Fail:** still active at `to` → endpoints are inclusive; flip the second
  comparison in `entry_covers_minute` from `<` to `<=` and move the vector.
- **Why it matters:** the boundary minute is the only visible difference: a
  schedule that holds one extra minute at every transition, or two entries
  both claiming one minute.
- **Result:** open

### LC-F.8-1. Is the structure file really downloaded over the authenticated websocket, and is an unauthenticated request refused? — owned by F.8 (testing lane consumes it)

- **Helpers:** the structure phase of the bootstrap pass
  (`docs/spec/transport.md` §3.4: send `jdev/sps/LoxAPPversion3`, then
  `data/LoxAPP3.json` on the authenticated socket; the framer's
  identifier-1 → text-file branch of `docs/spec/protocol.md` §2.2/§3.2)
  and the fake's authentication gate (`docs/spec/testing.md` §2, §3).
  One path, two observations.
- **The doubt:** [I] the documented sequence puts both requests on the
  websocket — "sending `data/LoxAPP3.json` to the Miniserver … the
  Miniserver will respond with a Message-Header … accordingly" and
  "sending `jdev/sps/LoxAPPversion3`" [D v16 p. 24–25] — and the
  pre-auth `400` refusal for any non-auth command is documented too
  [D v16 p. 9]. What has **never been observed by this library** is
  either half on real firmware: whether firmware 17 answers those two
  websocket requests (and whether `LoxAPPversion3` is reachable before
  `enablebinstatusupdate` on every generation), and whether an
  unauthenticated structure request really fails rather than quietly
  serving the file. An older HTTP download path with `?autht=` exists on
  paper [D v16 p. 31] but is unobserved here and not the chosen path —
  the owner's default is the websocket (WP-F.8 S-26). The fake now
  refuses an unauthenticated structure request by default, so a kit test
  can never again pass a download the hardware would refuse; this entry
  is what proves the fake right.
- **Observe first (read-only):** one ordinary authenticated session
  with debug logging on (redacted): the two requests go out after the
  auth completes and before `enablebinstatusupdate`; record only the
  header identifier of the file answer (expect 1), whether the body
  arrived as one text frame, and the byte count of the file — never its
  contents, never the project name.
- **Test (owner runs it, read-only):** with any client (the CLI's
  read-only watch once A.15 ships, or a two-line script), open the
  socket and send `data/LoxAPP3.json` **before** authenticating: record
  only the numeric reply code (expect `400`, or `420` + close past the
  deadline). Then authenticate, send `jdev/sps/LoxAPPversion3` and the
  file request, and record the code, the file's header identifier and
  its frame type. No write, no credential in the log line, and nothing
  from the file body leaves the machine.
- **Pass:** refusal before authentication, identifier-1 header + text
  frame after it, on at least one generation → set **Result:**, mark
  `transport.md` §3.4's two [I] halves observed for that generation, and
  the fake's gate and shape need no change.
- **Fail:** an unauthenticated download **succeeds** → the device serves
  the file without auth; keep the fake strict (a client must not depend
  on the hole), record the generation, and the transport may treat the
  pre-auth request as tolerated-but-unused rather than refused. A
  websocket file request that is refused while authenticated → flip the
  structure phase to the documented HTTP path with `?autht=` and a fresh
  key (transport §3.4's alternative (b)) and record the observed codes
  here; that is an owner decision, not a silent fallback.
- **Why it matters:** the testing lane builds the fake's authentication
  gate from this rule; if the gate does not mirror the device, every
  kit-passing structure download is a hardware failure waiting for the
  first real installation, and the reverse (a device that serves the
  file to anyone) is a privacy fact the owner must know.
- **Result:** open

- **Dated note (2026-11-03, WP-G.11, T-24):** the Fail branch of this
  entry is widened: a file request is answered **over text** when the
  body arrives as text under identifier 0 **or** identifier 1 - the
  id-1 file reading is [I] now (the v16 wording reads as the header TYPE
  separating the two, and the [X] client accepts both), and protocol.md
  3.5 rules that while a file request is outstanding a text body under
  id 0 or 1 completes it. Fail therefore also fires if the structure
  download completes under either text spelling; the framing vectors
  `stream-header-1-text-file` and `stream-estimated-id-1-text-file-mismatch`
  pin the two header-flag shapes to look for.
- **Dated note (2026-11-04, WP-G.12):** the kit side of this entry is
  pinned, so an owner run measures one thing rather than three. (1) The
  identifier half has exactly one flip: `file_identifier` (0 or 1) in
  `docs/spec/testing.md` §3, mirroring the file-answer rule of
  `docs/spec/protocol.md` §3.5 — while a file request is outstanding a
  text body under identifier 0 **or** 1 completes it, so no generation can
  strand the download on the identifier alone. Pins:
  `docs/spec/vectors/framing.json` (`stream-header-1-text-file`,
  `stream-header-0-text-reply`),
  `docs/spec/vectors/messages.json` (`msg-text-file-produces-none`) and
  the scenario `kit-file-identifier-0` (`docs/spec/testing.md` §9.3).
  Record the observed identifier here anyway — that is the observation
  this entry exists for. (2) The gate half is stated in
  `docs/spec/testing.md` §2 and §3: the fake refuses an unauthenticated
  structure request, and it serves `data/LoxAPP3.json` **only** on the
  authenticated websocket — the HTTP `?autht=` form is limited to the file
  family of `docs/spec/transport.md` §5.7 (`fetch_file`), whose "does
  every generation serve these routes with that form" question belongs to
  **LC-F.12-5**, not here. (3) The Fail branch is unchanged and now has a
  named construction to fall back on: if the websocket file request is
  refused while authenticated, the flip is the `file_fetch_url` helper of
  §5.7 (plain `jdev/sys/getkey` then `?autht={tokenHash}&user={user}`,
  HMAC under the persisted `TokenData.hashAlg`, never `enc`), still an
  owner decision and never a silent fallback.

### LC-F.12-4. Does a Loxone Config deploy push anything on a live socket? — owner, read-only (any project, Config needed)

- **Helper:** `structure_change_push_seen` — the one flag in the
  live-watch decision of `docs/spec/transport.md` §7.7 (which signal is
  allowed to trigger the cache-gated re-check while the session is up).
- **Tests that depend on it:** none in `docs/spec/vectors/` — this is a
  device behaviour, not a rule with an expected value; what depends on it
  is §7.7's rule that a Config deploy is noticed at the next pass, and
  the integration's dynamic add/remove package (`stale-devices`).
- **The doubt:** [I] — the *Structure File* publishes `modifications`
  for "structural changes made via API (not via Loxone Config)" [D v17
  p. 11], which reads as: an app/API change pushes a text event on that
  uuid and a Config deploy pushes nothing. If so, a consumer that only
  listens sees a deployed program at the next reconnect pass, not within
  seconds, and the only way to bound that delay is an opt-in marker poll
  (contract question CG-F12-11). Whether a Config deploy is genuinely
  silent on an open, authenticated socket — on `modifications`, on
  another state, or in a close/reopen — has never been observed here.
- **Observe first (read-only):** one ordinary authenticated session with
  the read-only watch open on the `modifications` uuid (its uuid comes
  from `globalStates`, no credential leaves the log line): note what the
  socket carries in the minute after a "save to Miniserver" that changes
  nothing, so a baseline exists for "no event".
- **Test (owner runs it, write on the *device configuration*, never on
  an actuator):** with the same session open, add one virtual input in
  Loxone Config, save to the Miniserver, and record only the *shape* of
  what arrives (no event / a text push on the `modifications` uuid / a
  value change on some other uuid / a socket close and reopen) and the
  seconds until `jdev/sps/LoxAPPversion3` answers a different token.
- **Pass:** something arrives within a few seconds and identifies the
  change → set **Result:** with the observed signal, mark §7.7's live
  rule observed for that generation, and CG-F12-11 stays unneeded.
- **Fail:** the socket is silent and the new marker only appears at the
  next pass → settle negative here; §7.7 keeps the next-pass wording, and
  the owner decides CG-F12-11 (an opt-in `structure_check_interval`,
  default off) if the integration needs a bounded delay.
- **Why it matters:** the integration's promise "a new control appears
  without a reload" is only true within the delay this check measures,
  and a silent socket plus a library that invents a poll would break the
  project's no-polling rule for a guess.
- **Result:** open

### LC-F.12-5. Do device file routes answer an authenticated HTTP GET with the token form? — owner, read-only (one Gen 2, one Gen 1 wanted)

- **Helper:** `file_fetch_url` — the one place `docs/spec/transport.md`
  §5.7 builds an authenticated URL for `fetch_file`, so the auth form is
  a local flip and the token never reaches a log line.
- **Tests that depend on it:** no vector (a route's reachability is not
  a computable rule); the kit's route table grows the answered route when
  this settles, and the integration's camera/image package consumes the
  result shape.
- **The doubt:** [I] — the documented HTTP token form is
  `?autht={hash}&user={user}` with the plaintext token accepted since
  11.2 [D, research 04 §2.5; `docs/spec/transport.md` §3.4], and every
  route this repository has authenticated is a `/jdev/…` or `/data/…`
  one. Bell pictures (`camimage/{uuid}/{timestamp}`) and an intercom
  still are neither: whether they accept that auth, demand the web
  interface's session, or answer anonymously on the LAN is unobserved —
  and an answer that "only a cookie works" would put a browser session
  in a library that must not own one.
- **Observe first (read-only):** with debug logging on (redacted), fetch
  one still image through the client once this ships and record only the
  numeric status and the `Content-Type`; never the URL, never the image.
- **Test (owner runs it, read-only):** against a device with an intercom,
  `GET` one `camimage/…` path (a) with the token query form and (b) with
  no auth, from the LAN address and from the `{ip-with-dashes}…` TLS
  hostname form; record status codes and content types only. RFC 5737
  documentation addresses in anything written down; no serial, no
  project name.
- **Pass:** the token form answers `200` with an image content type on at
  least one generation → set **Result:**, `file_fetch_url` keeps that
  form, and §5.7's `[I]` becomes observed for those generations.
- **Fail:** `401`/`403`/`404` with the token form where the browser
  succeeds → record which auth the route wants; if it is a web-interface
  session, `fetch_file` refuses that route with the unsupported error and
  the consumer fetches the still itself on its own session (owner
  decision, recorded here — the library never owns a cookie jar).
- **Why it matters:** the doorbell "last visitor" image is the
  most-requested missing feature of the integration; a fetch operation
  that only looks right in a spec is a camera that never shows a
  picture, and one that quietly starts a browser session breaks the
  injected-session rule of `AGENTS.md`.
- **Result:** open

### LC-F.12-1. Irrigation `select/{zone}`: which id base opens zone 1? — volunteer with an Irrigation block wanted (write on the valve, owner's go)

- **Helper:** `irrigation_select_segment(zone)` — the single place the id
  base exists (`docs/spec/controls/irrigation.md` §The `select` base); the
  constants `IRRIGATION_SELECT_OFF`/`IRRIGATION_SELECT_ALL` hold the two
  specials.
- **Tests that depend on it:** `docs/spec/vectors/controls-irrigation.json`
  `ctl-ir-006` (the shift and the specials), `ctl-ir-007`/`ctl-ir-008`
  (which ids refuse) and `ctl-ir-009` (the duration commands, whose base
  this check also settles).
- **The doubt:** [I] — one section contradicts itself. `currentZone`
  counts zones from **0** ("0 - Zone 1", "8 - All active") while the very
  next block documents `select/{zone ID}` with **0 - Deactivate all** and
  **9 - Activate all** [D v17 p. 86-87 §Irrigation 3643-3649 vs
  3671-3675]. Both cannot be the same zero-based id space: on a 0-based
  reading `select/0` can never open the first zone. The spec adopts the
  one reading that addresses all eight zones and keeps both specials
  usable (`select/{zone+1}`); the alternative is 0-based with an
  unaddressable zone 1. This entry is the **one** id for the question:
  the integration's package prompt for the same doubt names the id
  `LC-B.24-1` in its evidence table (no entry for it exists in either
  repository's `LIVE-CHECKS.md` yet), so this entry takes the question
  over: the rule lives in the library
  (`docs/spec/controls/irrigation.md`) — one question, one id, the
  integration review's E-44/E-72 complaint about this very pair.
- **Observe first (read-only):** with the read-only watch on the block's
  `currentZone` and `zones` states, note the zone list the project
  reports (`id` values and names — names are project text, do not record
  them) and confirm `currentZone` is `-1` while nothing runs.
- **Test (owner runs it — this opens a valve, so a real go and a
  watering season or a disconnected valve):** from the *unconfigured*
  state, send `select/1`, wait, and record only the numeric
  `currentZone`; stop; then send `select/2` and record again. Nothing
  else: no `setDuration`, no `startForce`.
- **Pass:** `select/1` makes `currentZone` read `0` and `select/2` makes
  it read `1` → the one-ahead reading is right, `ctl-ir-006` stands
  unchanged, and the duration commands keep the documented 0-based `id`.
- **Fail:** `select/1` reads `currentZone` `1` (the same number back) →
  the base is 0-based; flip the one line in `irrigation_select_segment`,
  move `ctl-ir-006`, and record here whether `setDuration` then shares the
  base or genuinely differs from `select` (the spec keeps both spellings
  possible only until this is written down).
- **Why it matters:** a wrong base waters the wrong zone in the right
  garden, or opens "all" when the user asked for the vegetable bed; and
  every consumer would otherwise guess its own base, which is how two
  repositories ended up with two ids for this one question.
- **Result:** open

### LC-F.12-2. Does any project report Jalousie `animation` 6, and behind what drive? — volunteer project wanted, read-only (structure file only)

- **Helper:** the Jalousie table behind `cover_kind(animation)` — the
  single place a Jalousie animation becomes a device class
  (`docs/spec/controls/shading.md` §The animation values the document does
  not name).
- **Tests that depend on it:** `docs/spec/vectors/controls-shading-security-intercom.json`
  `ctl-sh-016` (the documented six plus the unknowns), `ctl-sh-017` (6) and
  `ctl-sh-018` (3).
- **The doubt:** [I] over [X] — both *Structure File* exports enumerate six
  Jalousie animations, `0 = Blinds` … `5 = Curtain Right` with
  `3 = Not supported`, and stop [D v17 §Jalousie 3694-3701, D v16
  §Jalousie 3649-3656]; neither export carries a `6` and neither carries
  the word "awning" anywhere [D absence]. One other client nevertheless
  maps 6 to an awning and 3 to a shutter [X], and that mapping reached our
  merged table. Whether any firmware writes `6` into `details.animation`,
  and what physical drive sits behind it when it does, has never been
  observed here — and the integration review (E-70) could not produce a
  page reference for its "6 = awning" either.
- **Observe first (read-only):** nothing on the wire. From a volunteer
  project's *redacted* `LoxAPP3.json` (no names, no uuids, no serial, no
  project/room/user text — the redaction rule of
  `docs/spec/structure.md` SR-7.6 applies before anything is pasted here),
  list the **distinct** `details.animation` values of every block that
  carries the key at all — §Jalousie and §Gate document it, §Window does
  not [D §Jalousie 3694, §Gate 2834] — with a count per value.
- **Test:** none — this is a configuration-shape question, and sending an
  invented `animation` value would mean editing a project, which this check
  must not do.
- **Pass:** a capture, or a document page cited by version and section,
  shows a `6` on a block whose drive the owner can name → add that row to
  `cover_kind`'s Jalousie table with the capture id, choose the
  `CoverKind`, move `ctl-sh-017` from `current` to a documented expectation
  and settle this entry.
- **Fail:** the surveyed projects carry no `6` (and 3 only where the
  document calls it "Not supported") → settle negative here, keep "no
  class, never a guess", and the `CoverKind.AWNING` member stays without a
  producer until the owner removes it.
- **Why it matters:** a device class is what the user is offered — offer
  "blind" with a slat control for a drive that has no slats and the entity
  invites a command the hardware ignores, while the document itself
  restricts slats to `animation 0` [D v17 §Jalousie 3717-3719]. One table
  in the library, one question, one id.
- **Result:** open

### LC-F.12-3. Does a firmware 17 LightControllerV2 stream mood ids as `ID…` tokens or as bare numbers? — volunteer wanted, read-only

- **Helper:** `lcv2_mood_id` (`docs/spec/controls/lighting.md` §Mood ids
  are text tokens) — the one normaliser, which accepts both shapes, so no
  rule in that file waits on this answer.
- **Tests that depend on it:** `docs/spec/vectors/controls-lighting-inputs.json`
  `ctl-lt-032…038`. They pass whichever shape the device uses; what this
  entry settles is which shape the *capture* evidence shows, so the vectors
  stop being the only proof that the token form exists.
- **The doubt:** [I] — the document spells mood ids as tokens (`id` … "e.g.
  **ID1, ID2,..**"; `favoriteMoods [ID1,ID12,ID4,ID5]`) [D v17 §LCV2
  4104-4106, 4125-4129], yet the same section writes "The moodID **0** is
  always 'off'" [D §LCV2 4161] and "moodIds **< 8** are linked to the
  appropriate T5 Input" [D §LCV2 4198-4201], and
  `setmoodid/{currentID}/{newID}` renumbers them [D §LCV2 4208-4210]. No
  capture in `tests/fixtures/recorded/` carries a `moodList`, so what a
  17.x controller streams in `activeMoods` — quoted `ID…` tokens, bare
  numbers, or a mix — is unobserved here.
- **Observe first (read-only):** one ordinary authenticated session with
  the read-only watch on a `LightControllerV2`; for one controller record
  only (a) whether the `activeMoods` and `moodList` ids arrive quoted as
  `ID…`-style tokens or as bare numbers, (b) the number of moods, and (c)
  whether the two order lists use the same spelling. Mood names, uuids and
  room names are project text — do not record them.
- **Pass:** tokens in the field → keep the rule, add a redacted capture so
  `ctl-lt-032`/`ctl-lt-036` carry device evidence, and note the capture id
  here. Bare numbers → keep the rule unchanged (it accepts both) and record
  that the document's token spelling is config-app vocabulary.
- **Fail:** a **mixed** list (tokens and numbers in one `activeMoods`) or a
  third shape (an object per id) → reopen the drop-the-whole-read rule of
  §Mood ids are text tokens in a spec commit; a per-element skip would
  silently drop a mood the user can see.
- **Why it matters:** if the ids are tokens, the merged int-only decode
  reads *no* mood of the project — every mood disappears from
  `parse_mood_list`, the plain turn-on falls to `plus`, and an unreadable
  id in `activeMoods` currently answers "on" (the integration review's
  E-42). The rule here is cheap; the user-visible defect it prevents is
  not.
- **Result:** open
- **Note (2026-11-04, WP-G.14):** FURTHER ASK (same single read-only run, WP-G.14): for the same controller also record how the **off** and **all-on** moods are spelled in `moodList`/`activeMoods` — numeric text (`"0"`, `"777"`, `"778"`) or `ID`-prefixed tokens (`"ID0"`, …). Only bare numeric `0` is documented as the off id (§LCV2 "The moodID 0 is always 'off'"); 777/778 and any token spellings are not. The off/all-on tables are now token-aware and hold both the numeric and the `ID`-prefixed spelling of each id — this run is the evidence that decides which entries are real (`docs/spec/controls/lighting.md` §Mood ids are text tokens, §On-state).

### LC-G.14-1. Does a Dimmer position at or below the circuit minimum read as 0 %? — owner, read-only (a Dimmer circuit with min > 0 wanted)

- **Helper:** `position_to_percent` — `docs/spec/controls/lighting.md`
  §Percent ↔ position rescale (the at-or-below-min branch is the single
  flip point; vector `ctl-lt-026`).
- **The doubt:** [S]/[I] the rule "a streamed position at or below the
  circuit's configured `min` decodes as 0 %" (a scale value, not an
  on/off verdict: on-state is `position > 0`) rests on the reading
  that `min` is the smallest position a circuit reports *while on* — the
  2026-09-10 run restated as LC-F.10-3 covered the midpoint rescale and
  the 1-2 % non-rounding, **not** an at-or-below-min reading, so the
  claim is retagged here; it previously cited that run as its anchor.
- **Observe first (read-only):** subscribe to a Dimmer circuit whose
  `min` > 0; watch `position` as the circuit dims to its darkest
  working level and then switches off.
- **Test (owner runs it):** report the streamed `position` at the
  darkest working level and after off (raw values; circuit name
  redacted).
- **Pass:** the working minimum is above `min`, and off arrives as 0 —
  `ctl-lt-026` keeps its expectation with the [S] tag standing.
- **Fail:** a value at or just above `min` arrives while the consumer
  shows the light on → replace the at-or-below-min branch with the
  observed threshold in the one function and move `ctl-lt-026` to that
  number.
- **Result:** open

### LC-G.14-2. Which free-form `details.type` strings do real Meters carry? — owner, read-only (one pre-13.01 Meter wanted)

- **Helper:** the Meter type classification named in
  `docs/spec/controls/energy.md` §Meter (unknown `details.type` string
  classifies as an old meter; the classification table is the flip
  point).
- **The doubt:** [I] the document names three typed values plus one
  literal that labels *old meter objects*; free-form strings on meters
  older than 13.01 are asserted from field traffic never captured in
  this repository. The classification rule itself is [S]; the census of
  real strings is what is missing.
- **Observe first (read-only):** one `LoxAPP3.json` containing at least
  one Meter block: report the `details.type` string of each meter
  (names, uuids and rooms are project text — do not record them).
- **Test (owner runs it):** list the observed spellings.
- **Pass:** every spelling is one of the documented values or classifies
  as an old meter — the table stands and gains the observed spellings as
  examples.
- **Fail:** a spelling that should classify differently (a *new* type
  masquerading as free text) → add it to the one classification table
  and note the meaning here.
- **Result:** open

### LC-G.11-1. Are token `validUntil` seconds since 2009 **UTC** or since 2009 **local**? — owned by G.11 (auth lane consumes it)

- **Helper:** `loxone_time_from_2009_epoch` / `EPOCH_2009_UTC` in
  `src/aioloxone/protocol/timebase.py` — the single switch-point; the
  refresh schedule and every expiry surface read through it.
- **The doubt:** v16 p. 30 writes `validUntil` as "seconds since
  1.1.2009" **without** naming a timezone, while the weather section
  (p. 22) explicitly says "Seconds since 2009, UTC". protocol.md §9
  separates the two table rows and marks the token field's UTC reading
  **[I]** (WP-G.11 T-60). A local-seconds reading would shift every
  computed expiry by the timezone/DST offset.
- **Observe first (read-only):** nothing beyond ordinary traffic — the
  number arrives in the `getjwt` reply the library already parses.
- **Test (owner runs it):** acquire a fresh permission-4 token shortly
  after a DST boundary or late in the local day; record `validUntil`
  only (the integer — never the token), convert with the UTC reading,
  and compare the resulting instant against wall-clock UTC plus the
  documented weeks-long lifetime.
- **Pass:** the UTC reading lands within minutes of wall-clock UTC +
  the permission-4 lifetime.
- **Fail:** the value is offset by a whole-hour timezone step (or jumps
  by an hour across a DST boundary) — the token base is
  Miniserver-local; flip the named helper and the `from-2009-*` /
  `to-2009-*` vector families follow the helper, not the other way.
- **Why it matters:** every refresh point, and every "token expires
  on" surface, is computed from this reading; an hour of error refreshes
  either early (harmless) or *after* expiry (a reauth that looks exactly
  like a dead token, and after T-28 hides behind one retry).
- **Result:** open

### LC-R.3-1. Which NFC Code Touch state carries the authentication trigger, and what does it hold? — owner, read-only (an NFC Code Touch wanted)

- **Helper:** `NFC_AUTH_TRIGGER_STATE` in the access/security family — the
  single state key behind `NfcCodeTouch.auth_trigger_state_uuid`
  (`docs/spec/controls/access-security.md` §NfcCodeTouch, state table).
- **Tests that depend on it:** `tests/controls/test_security.py::test_nfc_state_uuids`
  (the accessor and the "not wired yields `None`" half) and the module's
  credential-state sharing test; the state name is asserted as a constant in
  one place, so the check has exactly one line to flip.
- **The doubt:** [I] — the interface the rebuild must satisfy names an
  authentication-trigger state on an `NfcCodeTouch`, and
  `docs/spec/controls/access-security.md` §NfcCodeTouch lists `historyDate`,
  `codeDate`, `deviceState`, `nfcLearnResult` and `keyPadAuthType` but **no**
  per-trigger authentication state [D absence, v17 §NFC Code Touch
  3833-3891 and v16 §NFC Code Touch]. The spelling `authTrigger` follows the
  camel-case rule the family applies to every other state key
  (`docs/spec/controls/README.md` §Command construction); neither its name,
  nor whether the value is a boolean, a trigger index or a text label, has
  been observed here. The sibling `lastuser` state is *not* in doubt — it is
  a live-verified runtime state of the `loxone-protocol` skill [O] — so this
  entry covers the trigger key alone.
- **Observe first (read-only):** `uv run aioloxone raw --uuid <nfc-uuid>`
  (A.15) against one NFC Code Touch, then authenticate once with a valid
  code and once with a wrong one. Record only the **state key names** and
  their value shapes (redact every code, tag, user name and uuid). The
  question is which key changes on a successful authentication and what it
  then holds; `keyPadAuthType` and `historyDate` are expected to move as
  well and are not the answer.
- **Test:** none can settle it — the state exists only on a control that
  wires it, and a structure file without the key says nothing about its
  spelling.
- **Pass:** a state whose name the owner can read off the wire names the
  authentication trigger → rename `NFC_AUTH_TRIGGER_STATE` to that spelling,
  add the `[D]`/`[O]` citation and the value-shape decoding the run shows,
  and settle this entry.
- **Fail:** no such state appears on any watched NFC Code Touch → keep the
  accessor returning `None` for every real project, state the negative here,
  and the owner removes the member from the interface (it stays absent from
  the spec until then).
- **Why it matters:** consumers read the trigger to show *how* a door was
  opened; a wrong key name is invisible (it reads `None`, which is also what
  an unwired control reads), so no test can catch it and only the hardware
  can. One constant, one question, one id.
- **Result:** open

## Settled

The 2026-09-10 live run settled no `F#` entry from the list above
(it covered other areas and items 1–4 could not be tested on that
installation), and no entry above has closed since. The three entries below
are WP-F.10 restatements: already-settled predecessor-run facts recorded so
the controls spec can cite its settled runs by id. Sources: the
live-verified rows of `docs/rework/research/01-current-state-audit.md`'s
semantics table and verification summary, and the open entries those runs
settled halfway — the ventilation run's readings sit in **LC-A.11-6**
above, the alarm run's read-back in the [O 2026-09-13] record of
`docs/spec/controls/access-security.md`. The runs' raw logs are not in
this repository. When a fresh result comes in, replace **Result:** with the
dated outcome block (skill `live-check`, `reference/entry-template.md`) and
move the entry here.

### LC-F.10-1. Alarm arm mapping: `delayedon/0|1` and the mode read back — settled by the 2026-09-13 run (restated by F.10)

- **Helper:** the alarm arm builders and the mode read from states
  (`docs/spec/controls/access-security.md`; vectors `ctl-se-001/002/016`).
- **The doubt (before the run):** which `delayedon` argument arms with the
  motion detector off (home) versus on (away), and whether the armed mode can
  be read from `armed` and `disabledMove` at all; the earlier test suite had
  encoded a wrong guess.
- **Result (2026-09-13, generation and firmware not recorded, run by the
  owner):** the alarm block was armed with each argument and its states read
  back: `delayedon/0` left it armed with movement disabled (armed home),
  `delayedon/1` armed with movement enabled (armed away), and disarm cleared
  `armed`; the mode read from `armed` + `disabledMove` reproduced the arming
  performed. Confirmed — the read-back, the disarm behaviour and the
  opposite earlier guess are the [O 2026-09-13] record carried by
  `docs/spec/controls/access-security.md` §Alarm, restated here so the run
  has an id. The separate `dismv/{n}` **argument polarity** stays
  open — LC-R.2c-1.

### LC-F.10-2. Ventilation: `setMode` is inert; speed travels `setTimer` — settled negative by the 2026-09-13 run (restated by F.10)

- **Helper:** the ventilation command builders (`docs/spec/controls/ventilation.md`;
  vectors `ctl-cl-025/027`). The *manual timer, profile index −1* the result
  below reports is borne by the same 2026-09-13 record as **LC-A.11-6** —
  that entry writes the profile-index rule down and keeps every half beyond
  −1 open; `docs/spec/controls/ventilation.md` §Commands cites this entry for
  the −1 default.
- **The doubt (before the run):** whether `setMode` changes anything on
  modern firmware (the *Structure File* lists it) or the block only obeys the
  self-reverting `setTimer` override.
- **Result (2026-09-13, generation and firmware not recorded, run by the
  owner):** `setMode` produced no state change on the block — **confirmed
  negative**; a `setTimer` with speed 50 moved `speed` to 50 with
  `ventReason` 7, using the manual timer (profile index −1). Speed is
  therefore written only through `setTimer` and no speed-carrying `setMode`
  builder exists. The remaining halves — profile-index behaviour beyond
  −1, what each `modeId` means in a project — stay open under
  LC-A.11-6.

### LC-F.10-3. Dimmer min/max rescale both ways; small brightness stays non-zero — settled by the 2026-09-10 run (restated by F.10)

- **Helper:** `percent_to_position` / `position_to_percent`
  (`docs/spec/controls/lighting.md`; vectors `ctl-lt-009…012/026`).
- **The doubt (before the run):** whether the rescale really spans the
  circuit's configured min/max in both directions, and whether a small
  non-zero brightness rounds down to 0 (off).
- **Result (2026-09-10, generation and firmware not recorded, run by the
  owner):** on a 50–100 circuit the midpoint of the full consumer scale
  arrived as position 75 and read back as 50 % — the linear rescale over
  `[min, max]` holds in both directions; a 1–2 % request does not round
  to off. Confirmed; the spec's zero-is-never-rescaled and at-or-below-min
  is-off rules ride on that anchor.
