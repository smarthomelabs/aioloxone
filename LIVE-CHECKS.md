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
