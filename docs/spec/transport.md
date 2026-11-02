# Spec — transport layer: session, bootstrap, liveness, supervisor

Status: R.2 behaviour specification (WP-R §4 R.2d). This file is the
complete behavioural contract of the transport layer: the injected HTTP
session and websocket, URL forms and remote resolution, the bootstrap
order and its timeouts, the receive pump, the command path, liveness and
the watchdog, reconnection and the close-code policy, token persistence,
structure-change detection, and callback delivery. It is the spec the
transport packages (the one-connection client and the supervisor) are
built from; an implementer who has never seen any earlier implementation
must be able to rebuild this layer from this file, the specs it
references, the vectors under [`vectors/`](vectors/) and the clean inputs
of WP-R §3 alone. Never "as before" — the rule is stated.

The layers below the transport are specified elsewhere and are not
restated here: framing and the LL dialects in
[`protocol.md`](protocol.md), authentication, tokens, secured commands,
encryption and close-code *meanings* in [`auth.md`](auth.md), the
structure file in [`structure.md`](structure.md). The consumer-facing
shape — `ConnectionState`, the events, the errors, the ordering
guarantees — is contract v1 (`docs/contract.md`), normative and not
repeatable here.

## Evidence tags

The legend of [`protocol.md`](protocol.md) §"Evidence tags" applies
verbatim — [D] Loxone *Communicating with the Miniserver* v16.0 (cited
`v16 p. N`; the Structure File is cited as `SF`), [O] observed and
recorded in this repository (`LIVE-CHECKS.md`, the fw-17 record, the
corpus), [R] a Config reverse-engineering note, [X] another client's
behaviour (`loxone/lxcommunicator`, read, cited, never transcribed),
[I] inferred — each sits behind one named helper or constant with an
open live-check id, [P] a policy decision of *this* library (the
contract, an owner decision, AGENTS.md, or a deliberate design stance).
Policies are normative for R.3 exactly like protocol facts. The
research report `docs/rework/research/04-loxone-protocol-and-features.md`
is cited as `R4 §n` and carries the tag it prints there. Rules resting
on an unrun hardware check name that check inline (contract-gate item
CG-6); this phase's new checks are `LC-R.2d-<n>`.

`Code 200` proves nothing [O]: no rule below treats a reply as proof of
an actuator state; the transport reports read-back results, never reply
optimism (contract §"State is unknown until confirmed").

---

## 1. Layering and ownership

1.1 The transport owns everything with I/O: sockets, timers, the clock,
persistence hand-off, and logging. The protocol and auth layers are
sans-I/O and never log; **the transport is the place where every
diagnostic value they return is logged**, redacted through the shared
redaction rule set, and where every auth secret stays out of every log
line (owner decision N5; `AGENTS.md`; auth spec §9) [P].

1.2 All HTTP and the websocket ride the **caller's injected
`aiohttp.ClientSession`**. The library never creates a `ClientSession`
and never builds an `SSLContext`; TLS configuration arrives as a value
the caller decided outside the event loop: `ssl=False` (no TLS),
`ssl=None` (the session's default verification), or a caller-built
context [P — `AGENTS.md` rule 5; contract §"Lifecycle" construction
note]. A test asserting that the injected session's connector saw every
request is the non-vacuity pin for this rule [P].

1.3 Everything the transport starts runs inside one task group owned by
the session; `close()` cancels them all and leaves no task or socket
behind [P — contract: `close()` is idempotent and latches].

1.4 The consumer-facing availability vocabulary is exactly
`ConnectionState` (contract §"Lifecycle"): the transport maps every
internal transition to `CLOSED`, `CONNECTING`, `CONNECTED`,
`RECONNECTING` or `AUTH_REQUIRED` and emits `ConnectionChanged(state,
reason, close_code)`, `close_code` set when a websocket close caused the
flip [P — contract v1]. One event per real flip: retries inside one
outage emit no duplicates [P].

## 2. Addresses, schemes and ports

2.1 Accepted user input is `host`, `host:port`, or a full URL. Parsing
is one pure function: a missing scheme means plain HTTP; a scheme other
than http/https is rejected, never silently downgraded; a missing port
becomes the scheme's default (80/443); a hostname that is empty or
contains whitespace is a configuration error [P]. Building the base
address back out omits the default port (`host`, never `host:80`) so
two spellings of one device never exist as two states [P]. Cases:
`vectors/transport.json` (`url-*`).

2.2 The websocket URL is `{ws|wss}://{host}:{port}/ws/rfc6455` with
subprotocol `remotecontrol`; the scheme follows the HTTP scheme of the
session (`http`→`ws`, `https`→`wss`) [D v16 p. 26–27, R4 §2.1].

2.3 **TLS is never inferred from the port.** Port 443 may serve plain
HTTP (a Gen 1 answering `https://` there fails the TLS handshake)
[O R4 §2.1]. The decision function `decide_tls(user_choice,
https_status)` [P]:

* an explicit user choice (connect with TLS / without) wins, always;
* otherwise `httpsStatus` from the API-key probe decides: `1` = TLS
  available → TLS; `2` = certificate expired → stay plain and surface a
  warning [D + O R4 §2.1 — the field and its values];
* with no information, plain HTTP is the default [P].

2.4 TLS hostnames: certificates cover the Loxone dynamic-DNS name
`{ip-with-dashes}.{serial}.dyndns.loxonecloud.com`, which resolves
locally as well; an IP-address connection cannot pass certificate
verification unless a custom certificate covers it [D R4 §2.1]. The
builder `dyndns_hostname(ip, serial)` is the one place the shape is
written [P]; a vector pins it (`dyndns-*`).

2.5 **Cloud redirect keeps the session's view of the device.** When the
API-key probe is served through a Loxone cloud address, the served URL
redirects to the device's own address, and the redirect can change
scheme, host and port together. Rule: after following redirects, the
transport adopts the **final URL's** scheme/host/port as the session
base (path `/jdev/cfg/apiKey` stripped); the websocket is then dialled
in the scheme that matches the adopted HTTPS-ness [O — this is the
ported open question **F#11**: the historical failure was dialling
`wss://` against a plain endpoint after a redirect; the rule here is
the fix, and until F#11 runs the adoption is marked unverified]. The
adoption is one helper (`apply_redirect_target`) [P]. Loxone's own
client applies the same shape: it dials the cloud entry point over
plain HTTP, follows the redirect, and switches to `wss` only when the
probe reports TLS available [X, `modules/WebSocket.js`, `_resolveHost`].

2.6 Remote resolution. When the address is a Loxone cloud address, the
websocket must be dialled at a resolved target **before** connecting —
the websocket follows no redirects [D R4 §2.3]. Resolution order, each
step a pure URL decision plus one HTTP GET through the injected session
[P]:

1. **Remote Connect (firmware ≥ 17):** `connect.loxonecloud.com/{snr}`
   → a 307 whose `Location` is the device URL; the newer
   `connect.loxonecloud.com/{snr}/getip?snr={snr}` answers a JSON
   object whose `url` member is the same target [D R4 §2.3]. Error
   statuses 400/404/500/504 map to the connection error with the code
   in the message [P — contract error table].
2. **CloudDNS (deprecated in 2026; Loxone supports it "at least until
   end of 2026"):** `dns.loxonecloud.com/?getip&snr={snr}&json=true`
   answering `{Code, IP, PortOpen, LastUpdated, IPHTTPS,
   PortOpenHTTPS}`; codes 200/403/405/409/412/418/481/482/483, each
   mapped to a distinct reason word [D R4 §2.3 + P].
   When the probe says TLS is available (`IPHTTPS` present, or
   `httpsStatus` = 1 on the redirect path), the *scheme* chosen is
   `https`/`wss` even though the entry point was plain HTTP [X, same
   `_resolveHost` behaviour as §2.5].
3. A plain address with no cloud component skips resolution entirely
   [P].

The resolution functions are pure URL-in/URL-out; `vectors/transport.json`
pins them (`remote-*`) with synthetic serials only.

2.7 The API-key probe answers `snr`, `version`, `key`, `httpsStatus`,
`local`, `isInTrust` [O R4 §2.4; the RE note's live capture of both
`jdev/cfg/api` and `jdev/cfg/apiKey`]. `local` false means the request
arrived through a cloud relay — §2.5 then applies [O]. The firmware
version is read from this probe, never from `msInfo` (firmware 17 has
no firmware field there) [O R4 §2.4]. The typed probe result is
public: serial, version, https status, local, trust [P — the
integration's config flow consumes it].

## 3. Bootstrap — one connection pass

3.1 The order is fixed [D — the documented connection sequence, R4
§2.4; each step's wire shape is specified in `auth.md` /
`protocol.md`, not here]:

```
HTTP  GET /jdev/cfg/apiKey            reachability + version + httpsStatus
HTTP  GET /jdev/sys/getPublicKey      (or getcertificate) RSA SPKI, auth §2.3
      ── websocket opened on request: keyexchange immediately ──
WS    keyexchange → auth machine (auth §1) → AUTHENTICATED
HTTP  structure: version token vs cached lastModified → download only on change
WS    enablebinstatusupdate           initial tables applied
      → ConnectionChanged(CONNECTED)   only after the tables arrived
```

3.2 The HTTP phase and the websocket phase are separate operations
[P]. A caller (the integration) may complete the HTTP bootstrap, then
set up its platform layer, then ask for the websocket. The rule that
forces the split: the Miniserver closes a socket that has not
authenticated within the first seconds (auth §1.2 [D v16 p. 9]); a
socket opened *before* the caller is ready would sit unauthenticated
past that deadline — the external tracker's "websocket opened too
early" outage is the public report of exactly this failure class
[O-class: externally reported, restated; design response is [P]].
Consequence, normative: **the key exchange runs as the first act on the
socket, immediately at open**, never before it [P + D v16 p. 9 step 7].

3.3 Every bootstrap GET is bounded: per-request timeout, then at most
two retries (three tries total) with an exponential base of 1 s
(1 s, 2 s) — long enough to beat a first-second network hiccup, short
enough that an unreachable device lands in the consumer's
"not ready" retry semantics within seconds [P — client policy; the
budget is one named constant triple (`HTTP_CONNECT_TRIES`,
`HTTP_RETRY_BASE_DELAY`, per-request timeout) so a tuning change is
one commit]. Retries apply to transport-level failures (connection
refused, DNS, timeout) only — never to an answered 4xx [P].

3.4 Structure download is cache-gated: `GET /jdev/sps/LoxAPPversion3`
first; when the token it answers equals the cached structure's
`lastModified`, no download happens [D R4 §2.4 step 5 + contract
§"Lifecycle" — "structure (cached by `lastModified`)"]. The raw bytes
plus the new `last_modified` are handed to the parsing layer; the
transport never parses [P]. The bytes arrive as `data/LoxAPP3.json`
(the plain path; the `/web/` variant needs the optional web interface
and 404s without it [O, RE note `endpoints-and-hosts.md` §3]).

3.5 `enablebinstatusupdate` is a websocket-only command; over HTTP the
route answers HTML 404 and that is not a bug [O R4 §2.4 step 6].
Success of the whole pass is defined by the contract's first ordering
guarantee: the first `CONNECTED` of a session only after the initial
value, text, daytimer and weather tables were applied [P — contract v1,
built on D].

3.6 HTTP replies map to contract errors at the boundary [P — contract
§"Errors"; the code meanings are [D v16 p. 9, 34] and §8.2 of
`auth.md`]: 401 → invalid-credentials error; 403/423 → auth error;
503 → out-of-service; 901 → slots exhausted; an HTML 404 page (unknown
route) → unsupported; transport failures → connection error; timeouts
→ timeout error. `POST` is answered 501 by firmware [O R4 §2.1] and
the library never POSTs [P]. Cases: `vectors/transport.json`
(`http-*`).

## 4. The receive pump and reply routing

4.1 The pump hands the framing decoder **every** websocket message in
arrival order, verbatim; decoded events become contract events, decoder
diagnostics are logged (redacted), decoder errors end the pass with the
protocol error and a reconnect decision per §7 [P — protocol §1.4,
owner decision N5]. A single-byte binary frame is surfaced as a text
reply per the decoder rule (protocol §3.4), not a transport invention
[D→protocol].

4.2 Text LL replies route by the command word inside the reply's
`control` field (auth §7.4 — the prefix-agnostic rule; protocol §6.8 —
both echo spellings occur). A reply whose word matches an outstanding
command resolves it; two outstanding commands of one word resolve in
send order (FIFO) [P]. A reply that addresses nothing outstanding is
delivered as an unsolicited-reply diagnostic and logged once, never
dropped silently, and never ends the session [P — a `Code 200` proves
nothing, and neither does an unsolicited one [O]].

4.3 Auth replies are consumed by the auth machine and **never** reach
subscribers or logs unredacted (protocol §6.9, auth §7.5, contract
ordering guarantee 5) [P — restated here because the transport is the
deliverer].

4.4 Callbacks (`subscribe`, `subscribe_events`, `subscribe_connection`,
`subscribe_structure_changed`) are invoked in the event loop; a callback
may return an awaitable and the transport **awaits it**; a callback that
raises (sync or async) has its exception logged once, redacted, and
delivery continues — the session is never ended and no other subscriber
is starved by one bad callback (owner ruling CG-1, accepted
2026-11-01) [P]. Unsubscribe is a callable, safe to call twice [P —
contract]. Awaiting a slow callback delays later deliveries on the same
dispatch point — documented consequence of CG-1, not a defect [P].

## 5. The command path

5.1 `command(Command(uuid, action, verify))` encodes through the auth
builders (io/ios route, escaping per the controls spec and auth §3.5),
sends it, and awaits the LL reply with a timeout (default per the
tuning module, §6.3 family); a non-success code raises the contract's
rejected error carrying the code [P — contract]. Nothing on this path
is fire-and-forget [P].

5.2 A write is confirmed only by read-back. With `verify` set
(`VerifySpec`: state uuid, predicate, timeout — contract), the result's
`verified` is True when a matching update arrives from the stream within
the timeout, False when a non-matching update arrives or none arrives,
and None when no verification was requested (contract §"State is
unknown until confirmed" [O — the `Code 200` + `"0"` algebra]) [P]. A
mismatch is debug-logged and returned as False; it never raises [P].

5.3 Secured (visualisation-password) commands run through the
secured-command queue whose rules are auth §6.4 — one `getvisusalt`
round-trip per command, exactly one reply releases exactly one entry,
an entry whose age has reached or exceeded `SECURED_COMMAND_TIMEOUT`
(30 s, tunable constant) is dropped with the expired error, a failed salt reply fails only its
own entry [P + D v16 p. 14]. The transport owns the queue's *existence*
(a FIFO with per-entry expiry on release), the auth spec owns the
*rules*; the named historical defect — one reply draining several
entries — must fail a conformance test [P — auth §6.4].

5.4 `secured_details(uuid)` requests `jdev/sps/io/{uuid}/securedDetails`
encrypted (auth §6.6, R4 §2.6 [D]); its result is returned as a mapping
that is never logged, never serialised, never cached beyond the session
(owner contract decision 1) [P].

5.5 Salt rotation (auth §5.2) is a pure decision the transport calls
at exactly one point — just before building an encrypted command — and
never on a socket that is not open [P — auth §5.2 + the ordering note
that deciding before the socket check would burn a rotation the server
never saw].

5.6 The encrypted-command **plaintext** carries a terminator this
repository cannot source outside the earlier client's field history:
the plaintext `salt/{salt}/{command}` is terminated with a single NUL
byte before encryption [I — restated from old-code-only behaviour;
named helper: the single encrypted-command builder of the auth layer
(`encrypted_command`), which is the one place to drop or keep the
terminator; open check **LC-R.2d-1**]. Every documented example omits
it (auth §7.2 [D v16 p. 27]); the earlier client sent it for years and
worked, so shipping it is the conservative default and stripping it is
a one-line flip.

## 6. Liveness

6.1 The Miniserver closes a socket that has sent nothing for more than
5 minutes; the client keeps it open by sending the plain text command
`keepalive`, answered by a binary header, identifier 6, no payload
[D v16 p. 32, p. 20; protocol §8].

6.2 The client sends `keepalive` at least every 60 s; the shipped
cadence default is 30 s. The library's **own** websocket-level ping is
disabled: Loxone's keepalive is the single liveness channel, and a
transport ping with a late pong has publicly been reported to kill
healthy connections of this protocol family with a 1011 and no usable
diagnostics (external defect-tracker reports #457, #486, #514, read as
history, not as captures) [P — policy; the open hardware question is
**F#10** (intermediaries dropping idle sockets); until it runs,
"no library ping" is marked unverified and the flip is one websocket
option].

6.3 Watchdog: when **no frame at all** (text or binary, keepalive
answer included) has arrived for the read-timeout window (default 90
s), the transport closes the socket with a timeout-error reason; the
supervisor then treats it as one of §7's retryable endings [P — the 90
s is a tuning constant, the 5-minute server rule is [D]; protocol §8.3].
A stalled but open socket must therefore be noticed within the window
(a conformance case with the loop clock advanced, never real sleeping)
[P].

6.4 All liveness constants (keepalive cadence, read timeout, open
timeout, per-request timeout, command timeout, verification default)
live in one tuning module that the pump imports; none is written twice
(WP-R §5.3; protocol §8.3) [P].

6.5 The websocket accepts message frames up to a bounded maximum size
(default 5 MiB, one named constant): large enough for the biggest
initial table a large synthetic house is specified to produce
(protocol §10.4's ≥ 5,000-state target), small enough that a runaway
stream cannot exhaust memory. A frame over the bound surfaces as a
connection error and reconnect, never as a silent truncation [P —
client policy; no observation of an oversized frame exists in this
repository, so the constant is a decision, tunable, with §10.4 as its
sizing evidence].

## 7. Reconnection, back-off and the close-code policy

7.1 The supervisor owns reconnection completely: one pass = bootstrap +
listen until the pass ends; every pass repeats the whole documented
sequence (open → key exchange → auth → `enablebinstatusupdate` →
listen) [P — contract §"Lifecycle"; consumers never see a raw socket
error].

7.2 Retryable vs fatal. The retryable set is explicit: network/timeout
errors, protocol framing errors, close codes and codes listed in the
table below, and a server-initiated clean close. Anything outside it —
a programming error surfacing from the dispatch path, the fatal codes
4003 and 4006, a credentials rejection during password login — ends
`run()` and propagates the contract error [P — contract §"Errors":
"the supervisor retries only the documented retryable set"].

7.3 Back-off: the unscheduled delay before attempt *n* (0-based) is
`min(300, 1 · 2ⁿ)` seconds — 1, 2, 4, 8, 16, 32, 64, 128, 256, then
300 forever — a pure function of the attempt count, `reconnect_backoff
_seconds`; the **caller** scales it by a jitter factor in [0.5, 1.0]
drawn from an injected RNG so the schedule itself is testable without
randomness and no test sleeps on the wall clock [P — client policy,
years of field operation of the predecessor behind the shape; the
schedule is vector-pinned (`backoff-*`)]. A successful pass resets the
attempt counter; consecutive failed passes advance it [P].

7.4 The policy table is **one mapping** from every known signal to a
row `{retry, min_delay, reset_backoff, check_token, password_login,
event, log_level}`; one test per row; an unknown signal is not in the
table and therefore falls to "propagate" (7.2) [P]. Close-code meanings
are [D v16 p. 9, 35] and their auth-layer reading is `auth.md` §8.1;
the actions are this library's decisions [P], and none of the
4004/4005/4007/4008 *actions* has been exercised on hardware — they are
client decisions, not hardware claims (auth §8.1 note). Cases:
`vectors/transport.json` (`close-*`).

| Signal | Transport action |
|---|---|
| close **4003** (blocked) | **fatal — never retried**; emit `AuthRequired(reason=user-blocked)`, end `run()` raising the user-blocked error (retrying extends the lockout) [D + P; `AGENTS.md`] |
| close **4006** (user disabled) | **fatal — never retried**; `AuthRequired(user-disabled)`, end `run()` raising the user-disabled error [D + P; `AGENTS.md`] |
| close **4004** / **4005** (a user changed / the connected user changed) | reconnect **now** (no back-off wait), token check first (never a password login unless the check says the token is dead, auth §4.7) [D + P] |
| close **4007** (firmware update) | back off with the schedule, floor 60 s; `ConnectionChanged(RECONNECTING, reason=firmware-update)`; **do not** reauthenticate beyond the normal pass [D + P] |
| close **4008** / LL **901** (no event slot / connection limit) | back off and keep trying; emit `SlotsExhausted` **once per outage** (informational; the consumer raises its repair) [D + P] |
| LL **420** (auth deadline) | retryable pass failure: reconnect with back-off [D + P] |
| LL **503** / out-of-service header (identifier 5) | restart announced: `OutOfService`, back off, **do not** reauthenticate any differently (the pass simply restarts) [D + P — auth §8.3] |
| LL **477** (invalid token) | drop the stored token (never kill it), password login on the next pass (auth §4.7; `477` itself is [X] and its firmware reachability is **LC-A.2-1**) [P] |
| **LL 401 during the bootstrap auth phase with a stored token** | per auth §4.7 the token is dead: drop (never kill), one password login on this pass [P] |
| **LL 401 during bootstrap with password credentials** — the booting-Miniserver case | §7.5 bounded window [P] |
| close 1000 / 1001 / 1006 / 1011, TCP/network errors, watchdog timeout | retryable pass failure: back off, full pass [P] |
| anything else | propagate (programming error) [P] |

7.5 **Transient 401 escalation window.** A Miniserver that is booting
answers 401 for a stretch before it is ready; treating those answers as
dead credentials once killed an installation for half a day (the
2026-09-02 incident, restated as a fact from the earlier project's
operations record per WP-R §3: the entry stayed unavailable ≈ 10.5 h
because a reboot-time 401 escalated immediately) [O — restatement, no
capture in this repository]. Rule: consecutive 401s during password
login are retried quietly; escalation to `AuthRequired` happens only
after **at least 5 consecutive failures spanning at least 300 s** —
the conjunction, as the predecessor's note states it [I — the two
thresholds rest on the incident's shape, not on a measurement; named
pure helper `should_escalate_auth_failure(consecutive, first_failure,
now)`; open check **LC-R.2d-2**]. The predicate is pure and
vector-pinned (`escalate-*`): below either bound the answer is "keep
retrying".

7.6 `close()` during back-off or during a pass ends `run()` promptly —
one tick, not one back-off wait — and the final event is
`ConnectionChanged(CLOSED)`; the latch means a closed session never
reopens (contract §"Lifecycle") [P]. A cancellation arriving while a
callback is awaited must still reach the teardown path (CG-1's
consequence) [P].

7.7 The structure file is re-checked on every reconnect pass: the
version token (§3.4) compared with the cached `lastModified`; on
difference emit `StructureChanged(last_modified)` **before** applying
the new structure's states (contract ordering guarantee 3) [P + D].
While the session is live, the structure's `modifications` global state
(its uuid delivered by the structure layer) is watched: a change pushes
a `StructureChanged`, and the new file is downloaded on the next pass
[D — R4 §2.9 documents the state; observing its push on the house is
the hardware item the supervisor package files with its own check id;
the rule above does not depend on the timing] [P].

## 8. Token persistence

8.1 The transport never stores a token itself. Every issued or refreshed
token leaves the session exactly once, as `TokenChanged(token:
TokenData)`, and persisting it is the caller's act [P — contract
§"Events", owner decision D7]. `TokenData` carries no password field
(auth §9.2).

8.2 `close()` sends no `killtoken`; only an explicit kill call — the
caller's entry-removal path — does (auth §4.8 [P + D7]). A kill is
best-effort: any reply code completes it locally, a transport failure
is logged at most once (auth §4.8).

8.3 A refresh that failed for connection reasons keeps the stored token
(auth §4.6, contract invariants); the supervisor's next pass runs the
token path normally [P].

## 9. Diagnostics, logging and redaction

9.1 Log points of this layer, and only these: bootstrap step failures
(once per pass, DEBUG detail / INFO summary), each adopted redirect or
resolved target (host only, no credentials), decoder diagnostics
returned per protocol §5.6/§3.2/§2.5 (every value, once each per
occurrence), close-code decisions (one INFO line per outage at its
policy level, per-attempt detail at DEBUG), callback exceptions (once
per subscriber per outage at WARNING), unsolicited replies (once),
kill failures (once) [P — WP-R §5.5 hygiene, the review's
"log at most once per outage" rule].

9.2 Every logged command travels through the redaction rule set
(command-for-log); auth replies, salts, tokens, hashes, secured
details, personal structure fields never appear unredacted anywhere
[O — `AGENTS.md` never-rules; auth §9; contract §"Errors" — messages
carry no secret, host or serial].

## 10. Single sources (normative for R.3)

Shapes this layer states twice elsewhere, each to be generated from one
source or pinned by a test (WP-R §5.3):

* the close-code meanings (`auth.md` §8.1) vs the action rows here —
  the policy table is the action source of truth, the meanings are
  cited, never re-derived;
* the back-off schedule and escalation predicate — pure functions with
  vectors, no second copy inside the supervisor loop;
* the liveness constants (§6.4) — one tuning module;
* the policy table vs the consumer documentation table — a test
  compares them so the docs cannot drift;
* the HTTP-status → error mapping (§3.6) vs the contract error table —
  the same test pattern;
* the TLS decision inputs (§2.3) — one function, both callers (client
  construction and the config-flow probe) read it.

## Improvements (this layer, WP-R §5)

* **CG-1 callback contract** (§4.4): awaitables awaited, exceptions
  contained, delivery never starved — written as behaviour, typed by
  the contract lane [P].
* **Diagnostics over logs** (N5, §1.1 and §9): the protocol/auth layers
  return values; this layer logs them, redacted [P — WP-R §5.5].
* **No wall-clock tests**: back-off, jitter (injected RNG), keepalive
  cadence, watchdog and escalation window are pure or clock-injected
  and fully vector-pinned (`vectors/transport.json`) [P — WP-R §5.4].
* **Single policy table** (§7.4) with one test per row replaces the
  scattered if-chains an earlier implementation carried; the fatal set
  {4003, 4006} is a named constant and an unreachability test
  (no retry path reaches them) [P — WP-R §5.3].
* **Honest unknowns**: every rule above that rests on an unrun check is
  tagged with its id (**F#10**, **F#11**, **LC-A.2-1**, **LC-R.2d-1**,
  **LC-R.2d-2**); none of them hardens into the public API beyond its
  named helper or flip point [P — CG-6].
* **Defect history as behaviour, not code**: the booting-Miniserver
  incident (§7.5) and the too-early-websocket outage (§3.2) are
  specified as rules with bounded windows and split phases — no
  inherited code, no folklore [P — WP-R §5.1].
