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

1.3 The transport starts these tasks, all owned by the session: the
**session task** (`aioloxone-session`: the passes and, between them, the
supervisor); inside each pass, the pass's task group (receive loop,
watchdog, keepalive, token refresh, a live structure re-check); the
**dispatcher task** of §4.4 (`aioloxone-dispatch`), which is a sibling of
the session task and never a member of a pass's group; while an awaitable a
callback returned is awaited, one **callback task** (`aioloxone-callback`,
§4.4.3); and the one **teardown task** of §7.6 (`aioloxone-close`). A
dispatcher stopped by a cancelled first `start_updates()` (§3.7) is still
the session's until its cancelled callback has unwound: the next dispatcher
starts delivering only after it has ended, and it never touches the queue
again (§4.4.2) [P — P.6b review item 4].
`close()` ends all of them and leaves no task or socket behind (§7.6) [P —
contract: `close()` is idempotent and latches; review findings L-M1/L-M2: a
callback run inside the pass's group deadlocks a `close()` and stalls the
pump; P.6 review item 15: the inventory names the teardown task].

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
session (`http`→`ws`, `https`→`wss`) [D v16 p. 8 step 3, R4 §2.1 —
step 3 names the path and the `remotecontrol`
`Sec-WebSocket-Protocol` and notes WSS for the second generation].

2.3 **TLS is never inferred from the port.** Port 443 may serve plain
HTTP (a Gen 1 answering `https://` there fails the TLS handshake)
[O R4 §2.1]. The decision is one pure function,
`decide_tls(scheme, ssl, https_status) → (tls, warn)` [P — WP-G.12
T-35 gives it named inputs so "the user chose" has exactly one
spelling]:

* **the user chose TLS**: `scheme` is an explicit `https`/`wss` the
  caller typed (§2.1's parse kept it), or `ssl` carries a caller-built
  context (§1.2). TLS; what the probe reports changes nothing;
* **the user chose plain**: an explicit `http`/`ws` scheme, or
  `ssl=False` (§1.2). Plain;
* **"no choice"** — this is the only spelling of "no choice", and it
  is a conjunction: the input carried **no scheme** (a bare `host` or
  `host:port`) **and** `ssl=None`. Only then does the probe decide:
  `httpsStatus` 1 → TLS; 2 → stay plain and surface a warning
  [D + O R4 §2.1 — the field and its values]; the field absent → plain
  [P];
* `warn` is true in exactly one branch: the no-choice branch answered
  by an expired certificate (2). A TLS choice the caller made is not
  this library's to second-guess — a handshake failure reports itself
  [P];
* `port` is not an input and never a TLS signal (the rule of this
  paragraph's first sentence; pinned by `tls-003`, whose URL carried
  port 443 and whose decision never saw it).

[P] Both direct entry points apply this decision **before** the API-key
probe on every pass. A TLS context with a scheme-less input selects HTTPS
on 443 even when the input includes a port. An explicit HTTPS URL keeps
its port. The standalone probe's `port` keyword takes precedence.

A caller that supplies a contradiction — an explicit `https` scheme
or `remote_serial` with `ssl=False`, or a plain scheme with a TLS
context — is refused as a configuration error (§3.6's map,
`url-choice`) before any probe or cloud resolution [P]. Cases: `vectors/transport.json`
(`tls-*`).

2.4 TLS hostnames: certificates cover the Loxone dynamic-DNS name
`{ip-with-dashes}.{serial}.dyndns.{cloud-domain}`, default domain
`loxonecloud.com` — the name resolves locally as well; an IP-address
connection cannot pass certificate verification unless a custom
certificate covers it [D R4 §2.1]. The builder
`dyndns_hostname(ip, serial, cloud_domain="loxonecloud.com")` is the one
place the shape is written [P]; a vector pins it (`dyndns-*`). The
builder's input is the **host alone, never a `host:port` string and
never bracketed**: it rejects an input carrying a port, brackets,
whitespace or a slash rather than dash-encoding it [P — §2.6 splits
first; a builder that dashes a port in produces a hostname no certificate
and no resolver can name]. Port vs bare-IPv6 is decided by parsing the
input as an address first: an address-shaped input (dotted quad or any
IPv6, bracketless included) is a host, and only a non-address input whose
part after the final colon is a decimal port is a `host:port` [P —
otherwise `2001:db8::1` would be rejected by a naive colon split].
Dashing rules applied to that post-split host [D v16 p. 11]: IPv4 dots
become dashes; IPv6 colons become dashes (brackets were stripped by the
§2.6 split, not here), so the documentation address `2001:db8::1` builds
`2001-db8--1.{serial}.dyndns.{cloud_domain}` — two consecutive dashes
where the compressed `::` was [P — mechanical consequence of the
document's replace rule, pinned by `dyndns-002`]; bracketed input is the
split step's business and rejected by the builder, pinned by
`dyndns-004`. `cloud_domain` takes a non-default value only from the
adopted `DataCenter` of §2.6 — never from a caller's free text — so the
rebuilt host and the certificate always name the same data center [D v16
p. 13 + P]. Cases: `dyndns-*`.

2.5 **Cloud redirect keeps the session's view of the device.** [P] Check
every redirect of the API-key probe and public-key GET before following it.
A GET that starts with HTTPS must stay on HTTPS, and `ssl=False` cannot
redirect to HTTPS. A conflict raises `url-choice`. Automatic HTTP discovery
can change scheme. Apply §2.6 before each secure hop, including the first one.
If the session sets `auth=` or a default `Authorization`, `Cookie` or
`Proxy-Authorization` header, refuse a change of origin (scheme, host or
effective port) with `url-choice` before the next GET. Compare the target
after any TLS hostname rebuild.
Leave the session defaults intact. Same-origin redirects remain allowed.
When the API-key probe is served through a Loxone cloud address, the served URL
redirects to the device's own address, and the redirect can change
scheme, host and port together. Rule: after following redirects, the
transport adopts the **final URL's** scheme/host/port as the session
base (path `/jdev/cfg/apiKey` stripped); the websocket is then dialled
in the scheme that matches the adopted HTTPS-ness [I — ported open
question **F#11**: the historical failure was dialling `wss://` against
a plain endpoint after a redirect — externally reported, no capture in
this repository; the rule here is the fix, and until F#11 runs the
adoption is marked unverified]. The
adoption is one helper (`apply_redirect_target`) [P]. Loxone's own
client applies the same shape: it dials the cloud entry point over
plain HTTP, follows the redirect, and switches to `wss` only when the
probe reports TLS available [X, `modules/WebSocket.js`, `_resolveHost`].

2.6 Remote resolution. When the address is a Loxone cloud address, the
websocket must be dialled at a resolved target **before** connecting
[D R4 §2.3]. [P] aiohttp can follow redirects during the handshake.
Before key exchange, require TLS on the open socket for `wss` and plain
transport for `ws`. Close a mismatched socket and raise `url-choice`
without waiting for the peer to acknowledge the close frame.
This checks only the final transport. It cannot detect a `wss` to `wss`
redirect or an intermediate change of scheme. Resolution order, each
step a pure URL decision plus one HTTP GET through the injected session
[P]:

1. **Remote Connect (firmware ≥ 17):** `connect.loxonecloud.com/{snr}`
   → a 307 whose `Location` is the device URL; the newer
   `connect.loxonecloud.com/{snr}/getip?snr={snr}` answers a JSON
   object whose `url` member is the same target [D R4 §2.3]. The
   service speaks TLS only — every documented Remote Connect request
   and every documented target is `https` [D v16 p. 13] — so its
   resolved target is never a plain dial. Error
   statuses 400/404/500/504 map to the connection error with the code
   in the message [P — the map of §3.6; the contract's error table
   names the class, not these service statuses].
2. **CloudDNS (deprecated in 2026; Loxone supports it "at least until
   end of 2026"):** `dns.loxonecloud.com/?getip&snr={snr}&json=true`
   answering `{Code, IP, PortOpen, LastUpdated, IPHTTPS,
   PortOpenHTTPS, DataCenter}`; codes 200/403/405/409/412/418/481/482/483,
   each mapped to a distinct reason word [D R4 §2.3 + P]. Parse rules,
   all [D v16 p. 11–12] unless tagged otherwise:
   * `IP` and `IPHTTPS` are **`host:port` strings** — "Current IP & port
     reported by the Miniserver" [D v16 p. 12], the document's own
     resolved-IP example is `123.123.123.123:12345` [D v16 p. 13] — and
     the resolver **splits** them; bracketed IPv6 (`[2001:db8::1]:443`)
     splits at the colon after the closing bracket [P — mechanical
     consequence of the two [D] statements];
   * [P] Check a supplied port for at most five decimal digits before
     conversion. Values outside 1–65,535 and malformed port strings raise
     `LoxoneConnectionError` with reason `url-host`.
   * `PortOpen` and `PortOpenHTTPS` are **flags** ("indicates whether or
     not the port reported is open" [D v16 p. 12]), never port numbers.
     The scheme decision of §2.3 plus `prefer_https` (§2.5: TLS is
     available when `IPHTTPS` is present or `httpsStatus` = 1 on the
     redirect path) selects the pair to dial; the selected pair's flag
     false yields the connection error with the distinct reason word
     `remote-port-closed` — "indicates configuration issues on the
     Miniserver" [D v16 p. 12 + P] — and the resolver never silently
     dials a port the service just reported closed, nor switches scheme
     around it [P];
   * `LastUpdated` is informational (the time of the last IP update
     [D v16 p. 12]) and `DataCenter`, when present, **replaces the cloud
     domain** (`loxonecloud.com` → e.g. `loxonecloud.cn`) for every
     later cloud request of the installation **and for the TLS hostname
     rebuild below** — the adopted domain is what §2.4's builder is
     called with, so host and certificate stay in one data center
     [D v16 p. 13 + P]; a 405 from a data-center endpoint falls back to
     the base endpoint once [D v16 p. 13].
   When the probe says TLS is available (`IPHTTPS` present, or
   `httpsStatus` = 1 on the redirect path), the *scheme* chosen is
   `https`/`wss` even though the entry point was plain HTTP [X, same
   `_resolveHost` behaviour as §2.5].
3. A plain address with no cloud component skips resolution entirely
   [P].

**A TLS target is never dialled at an IP.** Whatever produced the
address — direct configuration, CloudDNS `IP`/`IPHTTPS`, a Remote Connect `url` or 307
`Location`, or the §2.5 adopted redirect — a TLS dial whose host is a
bare IP is rebuilt as `dyndns_hostname(ip, serial, cloud_domain):port`
(§2.4), `cloud_domain` the adopted `DataCenter` of the bullet above or
the default when none was adopted, because "certificates cannot be
created for IP-Addresses" [D v16 p. 10–11 + P — p. 11 step 2 and p. 13
step 4a build exactly this hostname, `.cn` included, from the resolved IP
and port; applying the rebuild to the §2.5 adopted-redirect IP is this
library's [P] on that [D] fact; p. 11 says the same host works locally
with the device's own IP]. A plain (non-TLS) dial keeps the IP [D v16
p. 10: plain HTTP/WSS-vs-WS needs no hostname].

**Rebuild placement, normative** [P — WP-G.12 T-7]: the adoption helper
`apply_redirect_target` (§2.5) adopts the final URL's scheme/host/port
**verbatim — it never rebuilds**; the rebuild is one later step,
`tls_dial_target(scheme, host, port, serial, cloud_domain)`, applied
before the first TLS probe, each TLS redirect, and the final dial.
It is the single place that reads a
serial for dialling: a host that is already a hostname passes through
unchanged [P]; a bare-IP host under a TLS scheme is rebuilt with §2.4's
builder. Only the configured `expected_serial` (direct) or `remote_serial`
(cloud) supplies the DNS label. A missing serial raises
`tls-target-no-serial` before the secure request, even when a previous
plain HTTP reply reported a serial. An unusable DNS label raises
`url-choice` [P, SECFIX-L1 Q2]. This applies equally to automatic upgrades.
[P] The CLI supplies no serial. TLS at an IP therefore raises
`tls-target-no-serial` even with `--no-verify`.

[P] The direct session and standalone probe take a keyword-only
`expected_serial: str | None = None`. Supplying it together with
`remote_serial` raises `url-choice` before resolution. If configured, it
must match the direct probe's `snr` on every pass, including hostname and
plain connections. Remove colons and lowercase ASCII letters on both sides.
Reject an empty identity. Apply the same rule to the configured serial
before validating the single DNS label in §2.4. Keep `ApiKeyInfo.serial`
verbatim. The spelling returned by `apiKey` is unverified (LC-SECFIX-L1-1).
A mismatch raises `url-choice` before key retrieval without echoing either
value. Matching an HTTP reply does not authenticate that transport.
Cases in `vectors/transport.json` include
`remote-*`, `tls-target-*` and `direct-*`. A `plain_probe` input checks
the dial after automatic discovery using the supplied target's configured
serial, if any.

The adopted triple and the adopted domain are what the session's
`target` accessor exposes (§5.7; **contract pending gate item
CG-G10-13 — see `docs/spec/contract-pending.md`**).

The resolution functions are pure URL-in/URL-out; `vectors/transport.json`
pins them (`remote-*`, `dyndns-*`, `tls-target-*`) with synthetic
serials only.

2.7 The API-key probe (`GET /jdev/cfg/apiKey`, §3.1) is the transport's
only version and capability source before the socket opens. **Parse
rule** [R + X]: the LL reply's `value` is a **string holding
single-quoted pseudo-JSON** — keys and string values in `'` — not a JSON
document and not an object value; the normaliser swaps unescaped single
quotes to double quotes and parses the result as JSON [R: the RE note's
`/jdev/cfg/apiKey` row shows exactly that shape and its field set, and
the same note's live capture `20261018-transport-auth` (`jdev_cfg_apiKey`
— shape cited, contents not copied); X: Loxone's own client swaps the
quotes before parsing, `modules/WebSocket.js` `_resolveHost`]. A value
that is still not parsable after the swap, or that parses to something
other than a key/value mapping, is the configuration-class connection
error `probe-reply-unparsable` carrying no reply bytes [P — the probe gates
the whole bootstrap; guessing field values from an unparsable reply
would pick TLS or plain at random]. A JSON `null` in an optional field
reads as absent [P].

[P] Probe values and cloud JSON objects have a maximum depth of 1,000
(root at zero, each child one level deeper). A deeper probe fails with
`probe-reply-unparsable` for text and decoded mappings alike. The cloud
reader treats a document exceeding this limit as absent.

Fields, and the behaviour when one is absent [R + O + P]:

| Field | Type | Absent means |
|---|---|---|
| `snr` | string, **required** | `probe-reply-unparsable`. The transport reports it verbatim and checks it against a configured direct serial (§2.6). It is personal data (§9.2) and cannot supply the TLS name [P]. |
| `version` | string, **required** | `probe-reply-unparsable` — the firmware floor decision (§4.9 of `auth.md`) reads it [P] |
| `key` | string (hex text) | no API key is known; nothing in this library's flow requires it [R — the field is present and hex-encoded on the observed device + P] |
| `httpsStatus` | integer: `1` TLS available, `2` certificate expired | no TLS information: §2.3's no-information branch applies — this is the ordinary Gen 1 shape [D v16 p. 8 step 1b, p. 10 + R — absent in the Gen 1 capture + O] |
| `local` | boolean | unknown locality; access-restriction behaviour is not inferred [D v16 p. 8 step 1c — since 12.1] |
| `isInTrust` | boolean | unknown trust state; no rule keys on it [R — present in the RE note's capture of the sibling `jdev/cfg/api` shape + P] |

`local` false means the request arrived through a cloud relay — §2.5
then applies [D v16 p. 8 step 1c — since 12.1; the adoption itself is
[I] until F#11 runs]. The firmware version is read from this probe, never
from `msInfo` (firmware 17 has no firmware field there) [O R4 §2.4]. The
typed probe result is public: serial, version, https status, local,
trust [P — the integration's config flow consumes it]. Cases:
`vectors/transport.json` (`probe-*`).

## 3. Bootstrap — one connection pass

3.1 The order is fixed [D — the documented connection sequence, R4
§2.4; each step's wire shape is specified in `auth.md` /
`protocol.md`, not here]:

```
HTTP  GET /jdev/cfg/apiKey            reachability + version + httpsStatus
HTTP  GET /jdev/sys/getPublicKey      RSA SPKI, auth §2.3 — the one key
                                      endpoint; getcertificate answers a
                                      certificate *chain* and is never
                                      requested here (auth §2.3)
      ── websocket opened on request: keyexchange immediately ──
WS    keyexchange → auth machine (auth §1) → AUTHENTICATED
                                      (the machine's Authenticated event,
                                      auth §4.10)
WS    jdev/sps/LoxAPPversion3         version token vs cached lastModified →
                                      download only on change
WS    data/LoxAPP3.json               text-file answer under identifier
                                      0 or 1 (§3.4, protocol §3.5 — [I],
                                      LC-F.8-1); the file is never parsed
WS    enablebinstatusupdate           initial tables complete (§3.5)
      → ConnectionChanged(CONNECTED)   only after §3.5's predicate holds
```

**How the pass learns it is authenticated** [P — owner ruling
2026-11-08]: from the auth machine's `Authenticated` action and from
nothing else — never by reading the machine's state, never by
inspecting an auth reply itself (auth §7.5). The machine emits it on
every entry into `AUTHENTICATED`, after `TokenChanged` when both happen
(auth §4.10), so by the time the pass moves on to the version token the
caller already holds any new token (§8.1). Only the first
`Authenticated` of a pass advances the bootstrap; a later one (a token
check, a refresh, a counted refresh failure returning to
`AUTHENTICATED`) moves no step and is not forwarded to subscribers.

3.2 The HTTP phase and the websocket phase are separate operations
[P], and the public two-phase shape is §3.7's [P]. The rule that
forces a split at all: the Miniserver closes a socket that has not
authenticated within the first seconds (auth §1.2 [D v16 p. 9]); a
socket opened *before* the caller is ready would sit unauthenticated
past that deadline — the external tracker's "websocket opened too
early" outage is the public report of exactly this failure class,
externally reported and restated per WP-R §3, no capture in this
repository; the design response is [P].
Because §3.4 put the structure download on the authenticated socket,
the phase a caller may finish first is **not** "everything HTTP" —
there is no route to the structure file that skips authentication
(§3.4) — so the caller-facing break sits after authentication and the
structure, at §3.7's step 2, and the caller never holds a socket that
the deadline could bite [P]. Consequence, normative: **the key exchange
runs as the first act on the socket, immediately at open**, never before
it [P + D v16 p. 9 step 7].

3.3 Every bootstrap GET is bounded: per-request timeout, then at most
two retries (three tries total) with an exponential base of 1 s
(1 s, 2 s) — long enough to beat a first-second network hiccup, short
enough that an unreachable device lands in the consumer's
"not ready" retry semantics within seconds [P — client policy; the
budget is one named constant triple (`HTTP_CONNECT_TRIES` = 3,
`HTTP_RETRY_BASE_DELAY` = 1 s, `HTTP_REQUEST_TIMEOUT`) so a tuning
change is one commit]. Retries apply to transport-level failures (connection
refused, DNS, timeout) only — never to an answered 4xx [P].

3.4 Structure download is cache-gated and travels **the authenticated
websocket** — the owner's choice of path (default (a) of WP-F.8; the
alternative, authenticated HTTP with `?autht={hash}&user={user}` and a
fresh one-time key per request [D v16 p. 31], stays unspecified here on
purpose: basic auth is documented as a debugging affordance, not a
client path [D v16 p. 4], and the HTTP form of these two requests is not
observed in this repository). Send `jdev/sps/LoxAPPversion3` on the
socket first; when the token it answers equals the cached structure's
`lastModified`, no download happens [D v16 p. 25 + R4 §2.4 step 5 +
contract §"Lifecycle" — "structure (cached by `lastModified`)"]. The
download request is the literal `data/LoxAPP3.json`; the Miniserver
answers "a Message-Header … accordingly" [D v16 p. 24–25]: an **exact
header** whose body is a **text** frame holding the whole file (protocol
§1.1, §2.2, §3.2) — the transport never parses it [P]. Which header
identifier a *text-content* file carries is **[I]** (protocol §2.2 —
the document names 1 "Binary File" and reads as the *frame type*
separating the two), so the rule R.3 builds is protocol §3.5's
**file-answer rule, mirrored here**: while a file request is
outstanding, a text body the framer completed under identifier **0 or
1** answers it; the framer stays identifier-faithful, only the
outstanding request widens, and the body is never parsed as LL
[P — protocol §3.5; the observation anchor is **LC-F.8-1**, the fake's
single flip is `file_identifier` (0|1), `testing.md` §3]. The raw bytes
plus the new `last_modified` are
handed to the parsing layer [P]. The seam is deliberately symmetric with
the token store and has **one shape** — a session built with a
`structure_store` calls `load() -> tuple[bytes, str] | None` **before**
the version-token request (the pair is (body, `last_modified`); `None`
means nothing stored, and an empty body is never a valid stored
document) and `save(body: bytes, last_modified: str)` after a download;
the transport hands it the raw downloaded bytes and the marker of
the version-token comparison, never a parsed object, and never re-encodes
[P — **contract pending gate item CG-G10-3 — see
`docs/spec/contract-pending.md`** (additive; interim rule binds
today); an unchanged marker means no download on the next start — the
contract already promises the cache by *what* it caches
(`lastModified`), the store says *where*, and "where" stays the
caller's; without a store the cache is memory-only and the file
re-downloads every pass]. A stored document is project data
(`structure.md` SR-7.5): never logged, and a shareable copy comes from
the redaction hook (`structure.md` SR-7.6), never from the store [P].

**The store never decides whether the session lives** [P — review
L-M5]. Both calls run consumer code (a file, a database, a recorder);
an exception from either is caught at its one guarded seam, logged at
WARNING by its type only — never its text, traceback or chain, which
can carry a path a consumer chose — and the pass continues without the
cache: a failed `load` means the file is downloaded and parsed as if no
store were configured, a failed `save` leaves the cache in memory only.
`connect()` therefore raises only the error classes §3.6 and this
section name, and a supervised pass whose store fails keeps reconnecting
instead of closing the session for good.

**An unchanged marker neither parses nor applies** [P — review m1].
On a later pass (a reconnect, a live re-check) the version token is
compared with the **applied** structure's `lastModified` before anything
is parsed: equal, the applied structure, its control index and every
`Control` object identity stay as they are, nothing is downloaded even
when the store holds a copy of the same marker, and no
`StructureChanged` is emitted (§8.1's "no second event"). Only a
differing marker downloads, parses and applies, in the order above.

**What answers the file request** [P — review m2 and P.7b items 1,
4 and 7; the identifier half stays §3.4's [I] **LC-F.8-1**]. While the
request is outstanding, a text body under identifier 0 or 1 is the
candidate answer, with one exception the receive pump tells by the
envelope's `{"LL"` prefix alone, never by decoding the body
(`ll_envelope_prefix`): an `LL` envelope under identifier 0 is parsed
(it is small) and is a command's own reply when an outstanding command
waits for it; the Miniserver **refusing the file request** when its
`control` echoes the request (`refuses_file_request`: compared without
case or surrounding slashes, and an echo that ends in the request path
counts [I — which prefix firmware puts in front of a `data/` path is not
recorded]), which fails the pass **at once** with
`LoxoneConnectionError`, never by waiting out the file timeout; and
otherwise a **late reply of a command that already timed out**, which
answers nothing and is dropped as unsolicited (§4.2). A text body under
identifier 0 that opens no document (`opens_a_document`: its first
character past a byte-order mark and whitespace is not `{`) and is not an
`LL` envelope is tried as a **whole-cipher `fenc` reply** first: the file
is a JSON document and is never a cipher, so a body that decrypts with the
session key to an `LL` envelope is that command's reply and is routed as
one ([O] **LC-R.2a-1**; P.7c item 1 — a secured command or a
`securedDetails` answered during a download is never taken for the file).
Any other body goes to the waiter as it always has. The candidate is
decoded **once, off the event loop**, by the structure parser with its
own input rules (a byte-order mark, the `LastModified` spelling, nesting
too deep — `structure.md` SR-1.9 to SR-1.11): a multi-megabyte file is
never decoded on the loop that routes replies and keepalives. The parsed
document is the answer only when its `lastModified` equals the marker
the version token **announced** — never compared with its own marker —
and it carries no `"LL"` key (an envelope with structure-shaped keys is
still an envelope); anything else fails the pass as above, and nothing
is cached, saved, applied or announced.
The `/web/` variant needs the optional web interface and 404s without it
[O, RE note `endpoints-and-hosts.md` §3].

Auth and form, normative for this path:

* both requests are sent **plain on the authenticated socket**: the
  file family is not encryptable — `LoxAPP3.json` supports `enc` at most
  and encrypting the *response* would load a Gen 1 [D v16 p. 26], and
  auth §7.6 keeps the structure download out of the encrypted set;
  sending it under `enc`/`fenc` is a builder defect, not a variant [P];
* an unauthenticated structure request **fails**: before authentication
  any command outside the auth set is answered `400` and, past the
  deadline, `420` + close (auth §1.2 [D v16 p. 9]) — there is no route
  to the structure file that skips authentication, and an
  unauthenticated download must fail every kit test (testing §2)
  [D-derived; the observed refusal on firmware 17 and the observed
  success of this websocket path are **LC-F.8-1** [I]];
* the two requests are ordinary LL/text-file traffic after
  authentication, so §4's routing applies: the version token is an LL
  reply routed by its word (`loxappversion3`, auth §7.4a) and the file
  is a `text_file` out of the framer (protocol §3.5) delivered to
  whoever asked — never to the LL parser, never to state subscribers
  [P — protocol §3.5].

3.5 `enablebinstatusupdate` is a websocket-only command; over HTTP the
route answers HTML 404 and that is not a bug [O R4 §2.4 step 6].
Success of the whole pass is defined by **one named predicate**, not by
a table count:

* the `Code 200` acknowledgement of `enablebinstatusupdate` opens a
  bounded window — the single constant `INITIAL_TABLES_WINDOW` (default
  5 s, tuning module §6.4) [P — the acknowledgement-before-tables order,
  the table set and the empty-table announcement are the [I] of
  **LC-A.5-2**; the fake's knobs `initial_tables` (set + order),
  `announce_empty_tables` and `ack_after_tables` (`testing.md` §3) are
  one flip per open sub-question];
* `initial_tables_complete(acked, arrived, now, window)` [P — one pure
  function, the single source of the pass-success decision; vectors
  `initial-*`] holds once the acknowledgement has arrived and a **value**
  table (identifier 2) and a **text** table (identifier 3) have each
  completed **after `enablebinstatusupdate` was sent** and before the
  window closes; an announced-empty table counts as arrived (protocol
  §3.1: an exact zero-length header completes as an empty message;
  WP-F.6) [D + P];
* **a table that completes before the acknowledgement counts**
  [P — owner ruling 2026-11-11, GAP-12]. The window *opens* at the ack,
  but a table only has to follow the *send*, not the ack. A pass sends
  `enablebinstatusupdate` exactly once, so every table that completes
  after that send belongs to this pass, and no stale table can exist.
  The client therefore records table arrivals from the moment it sends
  the command, and the predicate's `arrived` input holds only tables
  that completed after the send. An arrival before the ack is a negative
  offset from it (vector `initial-008`). No acknowledgement still means
  no completion (vector `initial-005`). This is how a client survives
  firmware that acknowledges after the first table, the fourth doubt of
  **LC-A.5-2**, which the fake's `ack_after_tables` knob drives
  (`testing.md` §3, scenario `kit-ack-after-tables`);
* daytimer (identifier 4) and weather (identifier 7) tables are
  **applied when they arrive and are never waited for**: weather arrives
  only "If an active Weather-Abo is up and running" [D v16 p. 22], so a
  predicate requiring it can never complete on a house without the
  subscription [D + P]; late tables apply under the normal
  per-uuid ordering (contract ordering guarantee 2) and never re-open
  CONNECTED [P];
* the window expiring without both required tables ends the pass as an
  ordinary retryable failure (connection class, §7.2) — it is never a
  silent CONNECTED on partial state [P];
* the first `CONNECTED` of the pass is emitted only when the predicate
  holds [P — **contract pending gate item CG-G10-2 — see
  `docs/spec/contract-pending.md`**: contract ordering guarantee 1 still
  enumerates value, text, daytimer *and* weather — a wait that can never
  complete on a house without a weather subscription — while the gate
  item's interim rule narrows the wait to value + text in one window and
  binds today; the item is classified a **meaning change**, this spec
  follows the interim rule and pre-empts nothing (WP-F.8's S-25 question
  is exactly this item), and §10's drift pin stays].

3.6 **The HTTP-side error map — one row per status, the single place
this layer names a class for an HTTP reply.** Meanings are
[D v16 p. 9, 34] unless tagged; classes are contract v1 §"Errors" names
[P]; the mapping itself is this library's decision [P]. `connect()` and
`start_updates()` raise **only classes of the two contract families**
plus one named pre-socket refusal each (rows 10–11): the shipped
hierarchy puts `LoxoneInvalidCredentialsError`, `LoxoneTokenError`,
`LoxoneUserBlockedError` and `LoxoneUserDisabledError` under
`LoxoneAuthError`, and `LoxoneTimeoutError`, `LoxoneOutOfServiceError`,
`LoxoneSlotsExhaustedError` and `LoxoneProtocolError` under
`LoxoneConnectionError` — so the contract's "raises `LoxoneAuthError` /
`LoxoneConnectionError`" stays literally true when a specific subclass
carries the reason word. The only third name is
`LoxoneUnsupportedError` on the two pre-socket refusals below — a name
contract §"Errors" already documents; widening §Lifecycle's two-name
sentence to name it too is part of CG-G10-1's proposed contract text,
and no lane invents a subclass to dodge it [P].

| # | Signal on the HTTP side | Raised | Notes |
|---|---|---|---|
| 1 | `401` | `LoxoneInvalidCredentialsError` | password refused after a real challenge [D v16 p. 34]; under the auth family |
| 2 | `403` | `LoxoneAuthError` | insufficient rights [D v16 p. 34] |
| 3 | `423` | `LoxoneUserDisabledError` | requesting **user disabled** [D v16 p. 34] — the *same* class as close 4006 and as LL `423` (auth §4.7/§8.4): one meaning, every carrier; **not** the generic auth error |
| 4 | `429` | `LoxoneAuthError` (carries the code) | brute-force counter [D v16 p. 34]; a credential-side throttle, not a network fact; the supervisor's quiet-retry window for *password-login* rejections stays §7.5's |
| 5 | `477` | `LoxoneTokenError` | "invalid token" [X — the code Loxone's own client handles; device reachability LC-A.2-1]; the contract's `LoxoneTokenError` row names 477; on the **socket** the auth machine decides inside the pass (auth §4.7 — one password login, this pass), this row is the HTTP-carried carrier |
| 6 | `500` | `LoxoneConnectionError` | server-side failure [D v16 p. 34], retryable; the `Code 500` reading "wrong visualisation password" belongs to the `ios` command path (auth §6.2), not to HTTP |
| 7 | `503` | `LoxoneOutOfServiceError` | restart announced [D v16 p. 34 + auth §8.3] |
| 8 | `901` | `LoxoneSlotsExhaustedError` | connection limit [D v16 p. 34] |
| 9 | transport failure (refused, DNS, reset) / timeout | `LoxoneConnectionError` / `LoxoneTimeoutError` | wrapped at the boundary (contract §"Errors") |
| 10 | HTML 404 page (unknown route, §6.5 of the protocol spec) | `LoxoneUnsupportedError` (carries `reason`) | the route does not exist on this firmware [O R4 §2.1]; a pre-socket refusal class, third name in the note above |
| 11 | firmware below the floor (`auth.md` §4.9), read from the probe | `LoxoneUnsupportedError` (carries the firmware string) | report `firmware-below-floor` after the direct identity check and before planning the dial, including automatic TLS upgrades [P] |
| 12 | `POST` | (never sent) | firmware answers `501` [O R4 §2.1]; this library never POSTs [P] |
| 13 | configuration refusals — `url-scheme`, `url-host` (§2.1), `url-choice` (§2.3, §2.5, §2.6, including a serial mismatch, invalid DNS label, conflicting direct and remote options or a websocket TLS mismatch), `probe-reply-unparsable` (§2.7), `remote-status-<n>` and `remote-port-closed` (§2.6), `tls-target-no-serial` (§2.6) | `LoxoneConnectionError` with `reason="configuration"` or the section's own sub-word | the CG-G10-8 interim table (`docs/spec/contract-pending.md`); these are raised **before** any auth traffic, and a bad configuration never surfaces as an auth prompt [P] |

Cases: `vectors/transport.json` (`http-*`, `remote-*`, `probe-*`,
`tls-target-*`). The LL-close side of the map is §7.4; the same
subclass note governs it.

3.7 **The two-phase public shape: `connect()` then `start_updates()`.**
§3.1 is one order; it is exposed as **two** operations so a consumer can
build what the structure implies before any device traffic arrives — the
split §3.2 already requires, now named [P; the integration's setup order
is the consumer this shape exists for]. The one order, in the public
names:

1. `await session.connect()` — §3.1's steps **up to and including the
   structure phase**: probe, public key, websocket open, key exchange as
   the first act on the socket (§3.2), authentication, the version token
   and the structure download (§3.4). It returns once the structure is
   parsed; from that moment `session.structure` is readable. It sends no
   `enablebinstatusupdate` [P].
2. *The caller* builds its own view from `session.structure` (its
   platform layer, its subscriptions, its caches) — the library knows
   nothing about this step and waits [P].
3. `await session.start_updates()` — `enablebinstatusupdate`, returning
   when §3.5's predicate holds. **It also starts the supervisor** (§7.1):
   this call arms the reconnection loop; before it, nothing reconnects
   and a failed half-bootstrap ends quietly. The pass's first
   `ConnectionChanged(CONNECTED)` follows it, exactly as §3.5 states
   [P — contract ordering guarantee 1].

Normative consequences:

* **Nothing is delivered to a subscriber before step 3.** No state value,
  no text/daytimer/weather table entry and no `CONNECTED` reaches a
  callback before `start_updates()` was called. Before step 3 there is no
  status traffic to deliver — the initial tables are the answer to
  `enablebinstatusupdate` (§3.5) — and the library invents none; if a
  device pushes a frame early anyway, the pump (§4.1) decodes and applies
  it (per-uuid ordering stays contract guarantee 2) and still emits no
  `CONNECTED`, which is the one thing consumers wait for [P].
* `start_updates()` is **idempotent and latching**: a second call on a
  live session is a no-op, and once it has been called every later pass
  (§7.1) includes the `enablebinstatusupdate` step without the caller
  doing anything, so ordering guarantee 1 holds for every later
  `CONNECTED` and no reconnect needs the caller to re-arm updates [P].
* **One first pass, shared** [P — review finding L-M6; P.6 review items
  2, 8, 11]. Every concurrent entry into step 1 (`connect()`, and `run()`'s
  first step) shares one first pass in progress, in any arrival order. The
  first caller runs it; its cancellation ends the pass. The pass's own
  outcome (success, or its unjudged error) is published once the pass has
  ended, together with **one** barrier marker (§4.4.6). Every participant
  waits for that outcome without being able to cancel it for the others,
  then waits for that one marker — on success **and on failure** — and
  then:
  * every `connect()` participant returns, or raises **the same exception
    object**: §7.5's judgement of the outcome, computed once per pass by
    whichever `connect()` participant reads it first. The `auth_failures`
    ledger is touched once per pass, and only when a `connect()` takes part;
  * every `run()` participant reads the outcome by `run()`'s rule: a
    credentials rejection enters the supervisor's §7.5 window. One
    supervisor takes it, whoever arrived first; the other `run()` callers
    wait for that same supervisor. A `connect()` raising for the same pass
    does not end that window.
  A caller arriving after a successful first pass on a live session returns
  at once, without a barrier. If the caller running the pass is cancelled,
  the pass ends, that caller re-raises `CancelledError`, and every waiting
  caller raises `LoxoneConnectionError` ("connect() was cancelled", no
  `reason`, no `code`), unjudged. A pass that fails on its own is not
  cancelled a second time: the runner waits for its end. `start_updates()`
  uses the same shape for its own concurrent callers: they share the first
  call's outcome and its one barrier marker, and a call after the first
  `CONNECTED` was delivered returns at once.
* **Delivered before return** [P — §4.4.6 barriers]. `connect()` returns,
  or raises, only after the login's `TokenChanged` (§8.1) has been
  delivered.
  `start_updates()` returns only after the first
  `ConnectionChanged(CONNECTED)` has been delivered. `run()` raises a final
  row's error only after its `AuthRequired` has been delivered. Called from
  dispatch context (§4.4.6), none of them waits for delivery: those events
  reach subscribers after the current callback returns.
* `snapshot()` keeps the meaning contract §"Ordering guarantees" gives it
  (`None` until the first `CONNECTED`). The window between steps 1 and 3
  is read through `session.structure`, never through a partial snapshot —
  this rule changes no reading of that guarantee, it is why the split is
  safe [P].
* Failure semantics of step 1 are §3.1/§3.3/§3.6's: when `connect()`
  raises, nothing keeps running (contract §"Lifecycle"). A caller that
  never reaches step 3 (its own setup failed after `connect()`) gets no
  `CONNECTED` and no pushes; `close()` on a half-bootstrapped session is
  legal and ends the pass (§7.6) [P]. Between step 1 and step 3 the
  state is `CONNECTING` — the documented no-information branch, never an
  error — and `snapshot()` is `None`; a first-pass failure after
  `start_updates()` and before the first `CONNECTED` raises the contract
  error out of the call the caller is in, leaves nothing running, and
  emits no `CONNECTED`; calling `start_updates()` on a closed session
  raises `LoxoneConnectionError`, and `close()` does not un-latch it
  [P — CG-G10-1's interim rules 1/3/4/5]. A failed first
  `start_updates()` ends its pass and **un-latches**, so `connect()` then
  `start_updates()` may try again. What the failed pass queued for
  subscribers is delivered before the call raises (outside dispatch
  context), so nothing runs once it has raised. A **cancelled** first call
  instead cancels the running callback and drops the queued items, as a
  cancelled `close()` does (§7.6 rule 4), but does not stop delivery for
  later passes [P — P.6 review item 9].
* **A consumer with no platform split makes one call**: the supervisor
  entry point `run()` (§7.1) is exactly `await connect()` followed by
  `await start_updates()`, so the single-call behaviour the contract
  describes still exists and the split is opt-in by calling the two
  operations directly [P].
* The public names, adding `start_updates()` to the contract's operation
  list, the `CONNECTING` sentence and the "nothing before step 3"
  sentence are the interim rule of **contract pending gate item
  CG-G10-1 — see `docs/spec/contract-pending.md`**: the gate classifies
  it a **meaning change** (a consumer written to today's `connect()`
  calls it and never reaches `CONNECTED`), the interim rule binds
  today, and this spec follows it — the gate's ruling decides the
  contract wording, not this section [P].

## 4. The receive pump and reply routing

4.1 The pump hands the framing decoder **every** websocket message in
arrival order, verbatim; decoded events become contract events **through
the one mapping of protocol §3.6** (`messages.to_contract_events` — the
transport adds no row and invents no event), decoder
diagnostics are logged (redacted), decoder errors end the pass with the
protocol error and a reconnect decision per §7 [P — protocol §1.4,
§3.6, owner decision N5]. Where a contract event needs a wall-clock
value — `StateValue.ts` — the transport injects its own receive instant
(protocol §3.6's field note; the protocol layer never reads a clock)
[P]. A single-byte binary frame is surfaced as a text
reply per the decoder rule (protocol §3.4), not a transport invention
[D→protocol].

4.2 Text LL replies route by the command word inside the reply's
`control` field (auth §7.4 — the prefix-agnostic extraction; protocol
§6.8). Spellings, stated once and mirrored from protocol §6.8: the
documented and observed echo is the **`dev/`** spelling (the echo drops
the leading `j`; a recount of the recorded captures finds `dev/` echoes
only, and this repository's one `jdev/` echo sits in a synthetic corpus
entry — a hand-authored spelling, not an observation), routing never
depends on which spelling arrives, and **outbound the library sends
`jdev/` only** [D + P — protocol §6.8]. A reply whose word matches an outstanding
command resolves it; two outstanding commands of one correlation key
resolve in send order (FIFO, auth §7.4a) [P].

**Envelope-less replies, mirrored from protocol §6.7 (the queue half —
protocol §6.7 says it belongs to this section) [P, built on X]:**
a bare-JSON, bare-JSON-string or HTML reply carries no control word, so
word routing can never deliver it (protocol §6.7's decidability note).
Rule: an envelope-less reply resolves the **oldest outstanding
command**, and the commands able to produce one — the auth commands of
protocol §6.7, `authwithtoken` the known member — are serialised
end-to-end (request out, reply in, next): the auth machine never has
two in flight (auth §7.4a/§4.10), and the transport keeps their sends
one at a time, so "oldest outstanding" is always well defined and no
correlation key is invented [X — Loxone's own client keeps exactly one
request in flight and hands every arriving text body to it,
`modules/WebSocket.js` `send`; read, cited, never transcribed]. An
HTML error body resolves its outstanding command through protocol §6.5's
recogniser **immediately**, rather than waiting for the command's
timeout [P].
A reply that addresses nothing outstanding is
delivered as an unsolicited-reply diagnostic and logged once, never
dropped silently, and never ends the session [P — a `Code 200` proves
nothing, and neither does an unsolicited one [O]].

4.3 Auth replies are consumed by the auth machine and **never** reach
subscribers or logs unredacted (protocol §6.9, auth §7.5, contract
ordering guarantee 5) [P — restated here because the transport is the
deliverer].

4.4 Callbacks (`subscribe`, `subscribe_events`, `subscribe_connection`,
`subscribe_structure_changed`) are delivered by **one dispatcher task per
session through one FIFO queue**. The owner ruling CG-1 (accepted
2026-11-01) sets what is awaited and what is contained. Review findings
L-M1, L-M2 and L-m6 and contract pending gate item CG-P6-1 (see
`docs/spec/contract-pending.md`) set where callbacks run [P]. Unsubscribe
is a callable, safe to call twice [P — contract].

4.4.1 **Enqueue, never deliver inline.** Every point that hands an event
to subscribers appends one item to the session's dispatch queue and
returns without awaiting. That covers a state value applied by the pump,
a `TextStateEvent` or other table event, `ConnectionChanged`,
`StructureChanged`, `TokenChanged`, `SlotsExhausted`, `OutOfService` and
`AuthRequired`. The pump, the pass, the supervisor and every public
operation continue at once. Everything that is not delivery stays where
it is and never waits for a callback: applying a value to the session's
states, settling a read-back waiter (§5.2), resolving a command reply
(§4.2), and the structure re-check (§7.7) [P].

4.4.2 **The dispatcher.** One task, named `aioloxone-dispatch` and owned
by the session. It is never a member of a pass's task group and never the
session task (§1.3). An enqueue that finds no dispatcher alive starts
one. The dispatcher takes items in queue order. It delivers each item to
the registrations in place **when it takes the item**, from a copy of the
list, so a callback may subscribe or unsubscribe during delivery. A
registration is identified by itself, never by its callable: the same
callable registered twice is two registrations, and each unsubscribe
handle ends its own. Once an unsubscribe handle has returned, that
registration is never started again. **A per-uuid state value** is
delivered only to the registrations made **before it was enqueued**: the
session's reads are never older than a queued value (§4.4.5), so a
consumer that seeds from `snapshot()` and then subscribes sees no value
older than its seed. Every other item (an event: no snapshot holds it)
keeps FIFO for every registration in place when it is taken, a late one
included [P — P.6 review items 12 and 13: resolving state values at
delivery replayed queued values behind a snapshot seed; the integration's
weather entity subscribes after the table that created it, and must still
receive the next one].
The dispatcher returns when the queue is empty **and** no session task is
alive. At most one dispatcher delivers at a time, so FIFO order holds
across a restart [P].

4.4.3 **Serial delivery, and what is awaited.** For each subscriber the
dispatcher calls `cb(payload)`. **If the result is awaitable**
(`inspect.isawaitable`), it awaits it before the next call. Any other
result is ignored. The test is on the result, never on the callable, so a
`lambda` returning a coroutine and an object with an `async def __call__`
are awaited too. A coroutine result is awaited as its own task
(`aioloxone-callback`), in dispatch context, so a callback that cancels its
current task cancels only that task [P — owner ruling CG-1, 2026-11-01
(`docs/provenance/contract-gate.md`); review finding L-m6; contract pending
gate item CG-P6-1 corrects the contract sentence to this rule].
A slow callback therefore delays every later delivery, and only delivery.
The pump, the watchdog (§6.3), the keepalive (§6.2) and command replies
are never held by a callback [P].

4.4.4 **Exceptions.** An `Exception` raised by the call or by the awaited
result is logged once per callback object at WARNING, and delivery
continues with the next subscriber. The session never ends. The log line
carries no text the consumer can write: it names the subscriber by its
registration number in this session and the exception **type** only where
that type is a built-in, an `asyncio` or an `aioloxone` exception (matched
by identity);
any other type is "a consumer-defined exception type". Never the
exception's message, its traceback or its chain, which a callback that
receives a `TokenChanged` can fill with the token (§9), and never a
callback's or a consumer type's `__module__`, `__qualname__` or `__name__`,
which consumer code can set to the token as well; describing the failure
runs no consumer code [P — P.6 review item 1, P.6c review item 1]. An `asyncio.CancelledError` that the callback causes
is that callback's failure and is handled the same way: raised by the
call, raised or caused by its awaited result (its own task cancelled), or
a cancellation of the delivering task requested by the synchronous call
itself, which is withdrawn. Only a cancellation of the delivering task
from outside the callback — a stopped delivery (§7.6 rule 4) — stops the
dispatcher; it stops even when the callback absorbs it, and it starts no
further subscriber of the item in hand. A dispatcher that ends any other
way resolves every queued barrier marker, so no waiter is left hanging.
`KeyboardInterrupt` and `SystemExit` are not caught [P — CG-1; P.6 review
items 6 and 7].

4.4.5 **Ordering and reads.** One FIFO keeps contract ordering guarantees
2 and 3, and the order of `ConnectionChanged` flips. The session's reads
(`state`, `snapshot()`, `structure`, `stats`) reflect the pump. They may
be **ahead** of the event being delivered, never behind it: a callback
reads a value at least as new as its event. §7.7's rule that a
`StructureChanged` callback sees the structure the event announces holds
in this form: the callback sees the announced structure or a later one,
never the one it replaced [P].

4.4.6 **Dispatch context and barriers.** The dispatcher sets a
`contextvars.ContextVar` to the session's identity around each callback
call, and every task a callback creates inherits it. Code running with it
set is **in dispatch context**. Some operations promise that an event was
delivered before they return: `connect()`, `start_updates()` and `run()`
(§3.7) and `close()` (§7.6). Each of them ends with a **barrier**: a
marker enqueued after its events, resolved by the dispatcher when it
reaches the marker, and never passed to a subscriber. Concurrent callers
of one operation share its one marker, each waiting shielded; a later
call whose events were already delivered enqueues no new marker (§3.7). In
dispatch context the barrier is **skipped**, because waiting would wait
for the running callback. The operation returns once its own work is done
[P — L-M1: the deadlock has a second form, a callback awaiting a task that
calls `close()`; P.6 review item 10].

4.4.7 **Back-pressure.** The queue is unbounded. A bound would make the
pump wait for callbacks again (L-M2), and dropping items would break
"every value in arrival order". When the queue length reaches
`DISPATCH_BACKLOG_WARN` (10,000 items, in §6.4's tuning module), the
session logs **one** WARNING that carries the length and nothing else: no
uuid, no value. The warning re-arms when the queue is next empty [P —
sizing: the initial table of at least 5,000 states in protocol §10.4
arrives as one burst of that many items].

## 5. The command path

5.1 `command(Command(uuid, action, verify))` encodes through the auth
builders and sends the **`io` route only**. `command()` is never a
secured write: on a control whose model flag `isSecured` is set it
raises `LoxoneUnsupportedError` with `reason="secured-control"` **before
anything is written to the socket** — it does not ride the `ios` route
(a `Command` carries no visualisation-password slot), never sends the
action unsecured, and never falls back [P — **contract pending gate
item CG-G10-4 — see `docs/spec/contract-pending.md`** (additive; interim
rule binds); the refusal word is CG-G10-8's table]. The `ios` route
exists solely for §5.3's `secured_command`. **Escaping ownership**,
mirrored verbatim from the rule's
owner (controls `README.md` §Command construction): *The transport
inserts the controls builder's action segment verbatim and never
re-escapes it; credential path segments follow auth §3.5.* The builder
therefore returns the final, escaped action segment, and a
transport-side blanket escaper would double-escape every family escaper
[**P** — WP-F.10 S-52]. The route is then
`jdev/sps/io/{uuid}/{action-segment}`, assembled by one builder [P]. The
command awaits its LL reply with a timeout (default per the tuning
module, §6.3 family); a non-success code raises the contract's rejected
error carrying the code [P — contract]. Nothing on this path is
fire-and-forget [P].

5.2 A write is confirmed only by read-back. With `verify` set
(`VerifySpec`: state uuid, predicate, timeout — contract), the result's
`verified` is True when a matching update arrives from the stream within
the timeout, False when a non-matching update arrives or none arrives,
and None when no verification was requested (contract §"State is
unknown until confirmed" [O — the `Code 200` + `"0"` algebra]) [P]. A
mismatch is debug-logged and returned as False; it never raises [P].

5.3 Secured (visualisation-password) commands run **only** through
`secured_command(cmd, code)` (§5.7) and its queue, whose rules are auth
§6.4 — one `getvisusalt`
round-trip per command, exactly one reply releases exactly one entry,
an entry whose age has reached or exceeded `SECURED_COMMAND_TIMEOUT`
(30 s, tunable constant) is dropped with the expired error — raised as
`LoxoneTimeoutError` naming the one entry — a failed salt reply fails only its
own entry [P + D v16 p. 14 — **CG-G10-4 interim rule** (`contract
pending`, see `docs/spec/contract-pending.md`)]. The transport owns the queue's *existence*
(a FIFO with per-entry expiry on release), the auth spec owns the
*rules*; the named historical defect — one reply draining several
entries — must fail a conformance test [P — auth §6.4].

5.4 `secured_details(uuid)` requests `jdev/sps/io/{uuid}/securedDetails`
encrypted (auth §6.6, R4 §2.6 [D]); its result is returned as a mapping
that is never logged, never serialised, never cached beyond the session
(owner contract decision 1) [P]. The final object read enforces §2.7's
depth limit on decoded mappings and text, including text retained by the
`fenc` fallback. Excessive depth raises `LoxoneProtocolError` [P].

5.5 Salt rotation (auth §5.2) is a pure decision the transport calls
at exactly one point — just before building an encrypted command — and
never on a socket that is not open [P — auth §5.2 + the ordering note
that deciding before the socket check would burn a rotation the server
never saw].

5.6 The encrypted-command **plaintext** is owned by `auth.md` §7.2 —
this section states no rule of its own, and the single
encrypted-command builder there is the one place the terminator exists
(the `nul_terminated` switch, default `False` per the owner decision of
2026-11-03 recorded there; its open check is **LC-R.2d-1**, also in
`auth.md` §7.2) [P].

5.7 **Reader-side operations the session owns.** The writes, reads and
values a consumer cannot build for itself without re-inventing address
handling, TLS hostnames and authentication; they are named here so the
contract's operation list can carry them [P — integration review E-87,
E-92; each row cites its own gate item in
`docs/spec/contract-pending.md`: CG-G10-4, CG-G10-13, CG-G10-11
(carried), CG-G10-9]. Naming an operation here states its behaviour; it
does not move a rule that belongs to another section or file.

[P] Bootstrap, cloud and one-time-key HTTP metadata each have an 8 MiB
limit (`MAX_FETCH_BYTES`), independent of the file body and `sys_info`
limits below. For successful responses, reject an excessive declared
length before reading. Check the cumulative size before adding each
chunk. An exact fit is accepted. A chunk crossing the limit counts
towards the diagnostic byte count but stays out of the buffer. Both
refusals use `oversize-body`. For non-200 responses read at most 64 KiB.

| Member | Shape | Behaviour, and who owns it |
|---|---|---|
| `secured_command` | `async secured_command(cmd: Command, code: str) -> CommandResult` | the **only** secured write (CG-G10-4): §5.3's queue is its only path and `auth.md` §6 its only rules; the error mapping is the contract's: a wrong visualisation code → `LoxoneSecuredCodeError`, another non-success `Code` → `LoxoneCommandRejected` carrying the code, no release inside `SECURED_COMMAND_TIMEOUT` → `LoxoneTimeoutError` (reason `secured-queue-expiry`, §5.3), a `jLocked` control → `LoxoneLockedError` before anything is sent, no open pass → `LoxoneConnectionError`. `code` never enters a log line, a `repr`, a `CommandResult` or a diagnostic [P — CG-G10-4 interim rule; contract §"Errors"; `AGENTS.md` rule 2] |
| `fetch_file` | `async fetch_file(path: str) -> tuple[bytes, str]` — the body and the reply's `Content-Type` | a GET of one **finite** device file (a `camimage/{uuidAction}/{timestamp}` bell picture, an intercom still) against the session's adopted base (§2.5) on the injected session (§1.2). **Auth form, specified** [P, on D] (T-37): two GETs on the injected session — first the plain `jdev/sys/getkey` (the one-time key of auth §4.4a, HTTP carrier, spent by the one request that follows it; the same request the pre-auth token branch sends, auth §7.6's plain row), then `{path}?autht={tokenHash}&user={user}` with `tokenHash = HMAC-{hashAlg}(key, token)` per auth §3.2 and the **persisted `TokenData.hashAlg`** (auth §4.4a's rule for a key that arrives without an algorithm). **Plain, never `enc`:** the file family is not encryptable — v16 p. 26 excludes files (a camera image is a file) and `auth.md` §7.6 names the exclusion [D v16 p. 26 + P]. A **fresh key per fetch**, never reusing the auth-path keys. One bounded read: `MAX_FETCH_BYTES` = **8 MiB** (tuning module §6.4) — sized well above any still image this protocol family documents, refused **before** the parser sees it on the same discipline as §6.5's frame bound, as a protocol error with reason `oversize-body` [P]. **Never logged**: the auth form puts a credential in the query string, so the URL is unloggable as a whole — the log line carries the route word and the byte count, redacted (§9.2) [P]. Whether every generation serves these **non-`/jdev` file routes** with that auth form is unobserved — **LC-F.12-5** [D + I]; until it runs, the auth construction is one named helper (`file_fetch_url`) and the flip is local |
| `sys_info` | `async sys_info() -> str` — the raw `/jdev/sys/info` text | the undocumented diagnostics endpoint [O R4 §2.12]; the session hands out the **text** and never a parsed object, because the parse and the BOM rule belong to `controls/system.md` (`parse_sys_info`); the size cap's **value and rule** stay there too (`MAX_SYS_INFO_BYTES`, 1 MiB), while its **enforcement** is this row's: the session refuses a larger reply while reading (declared length first, then the accumulating body) as `oversize-body`, and reads a non-200 body only as a bounded head [P]. An HTTP 200 whose body is an `LL` envelope with a non-2xx `Code` is the device refusing the read (live **LC-L.1-1**: a Gen 1 answers the token form with `Code 403`) and raises `LoxoneCommandRejected(reason="ll-refusal")` carrying the code; the same rule holds for `fetch_file` [O + P]. Nothing in the library polls it: a consumer that polls owns that timer (`AGENTS.md`'s push rule) |
| `https_status` | `session.https_status: int \| None` | the §2.7 probe field as the session's own view, refreshed per pass: `1` TLS available, `2` certificate expired, `None` = the probe carried nothing (§2.3's no-choice branch). The certificate-expired repair reads it; the TLS *decision* stays §2.3's [D v16 p. 8 step 1b + P] |
| `token_rights` | `TokenData.token_rights: int \| None` (optional, additive) and `session.token_rights: int \| None` | the raw `tokenRights` value of `auth.md` §4.1's reply — a documented **bitmap number** [D v16 p. 16–17 "List of permission bit-flags", p. 30 "{tokenRights} holds a bitmap"], stored as the integer the reply gives (`auth.md` §4.5/§9.2) and carried **undecoded**: the documents name bits that gate access, but none that this library would branch on, so no rule keys on them and none is invented [P — `contract pending` gate item **CG-G10-9**, interim rule binds]. A consumer surfaces the value (its own "user lacks a right" repair); the structure's separate `userRights` field is `structure.md` SR-3.1's, contradiction and check (LC-R.2b-7) included. A token store written before the field exists round-trips with it absent, never with a guessed value [P] |
| `target` | `session.target` — frozen record `(host, port, serial, cloud_domain)` | the resolved target the session dialled, refreshed per pass from §2.5–§2.7's adoption/resolution: what a consumer needs to build a URL to the **same** device (an intercom stream, a still image) — including the adopted cloud domain, whose only other reader is §2.4's builder. Carries no credential and no token; host and serial are personal data, so the record is safe to hold and to feed the hostname builder, never to log or serialise unredacted (§9.2). Building a device URL from anything else — a literal domain, the constructor's host string — is a defect [P — `contract pending` gate item **CG-G10-13**, interim rule binds; `controls/intercom.md` is the first consumer] |
| minimum firmware | `aioloxone.structure.MINIMUM_SUPPORTED_FIRMWARE`, `meets_minimum_firmware(version)` | the public constant a consumer checks **before** building a client, so "firmware too old" is a config-flow answer and not a failed connect. The floor's value, its evidence and the "report unsupported before the socket opens" rule are `auth.md` §4.9's (with `structure.md` SR-2.3 taking the same number) — cited here, never re-derived [P] |

`fetch_file` and `sys_info` are caller-initiated reads; they make the
library no more polling than `command()` does [P]. `secured_command` is
already in the contract's `MiniserverSession` protocol but missing from
`docs/contract.md`'s operations list — that list is CG-G10-4; `target`
is CG-G10-13; the device reads, `https_status` and the minimum-firmware
wording are CG-G10-11's carried items, and `token_rights` is CG-G10-9 —
this section adds no signature of its own beyond those interim rules.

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
diagnostics — externally reported, not captured here [P — policy; the
open hardware question is **F#10** (intermediaries dropping idle
sockets); until it runs, "no library ping" is marked unverified and the
flip is one websocket option].

6.3 Watchdog: when **no frame at all** (text or binary, keepalive
answer included) has arrived for the read-timeout window (default 90
s), the transport closes the socket with a timeout-error reason; the
supervisor then treats it as one of §7's retryable endings [P — the 90
s is a tuning constant, the 5-minute server rule is [D]; protocol §8.3].
A stalled but open socket must therefore be noticed within the window
(a conformance case with the loop clock advanced, never real sleeping)
[P].

6.4 All tunables (keepalive cadence, read timeout, open timeout,
command timeout, verification default, the bootstrap budget triple
`HTTP_REQUEST_TIMEOUT` / `HTTP_CONNECT_TRIES` / `HTTP_RETRY_BASE_DELAY`
(§3.3), `INITIAL_TABLES_WINDOW` (§3.5), the websocket frame-size bound
(§6.5), `MAX_FETCH_BYTES` (§5.7), the back-off base, cap and jitter
bounds (§7.3), and the dispatch backlog warning `DISPATCH_BACKLOG_WARN`
(§4.4.7)) live in one tuning module that the pump and the session
import; none is written twice
(WP-R §5.3; protocol §8.3; T-76 closes the four that had no home in this
list) [P].

6.5 The websocket accepts messages up to a bounded maximum size
(`MAX_MESSAGE_SIZE` = 64 MiB = 67,108,864 bytes, one named constant):
large enough for **the structure file**, which rides this same socket as
one text message (§3.4), and for the biggest initial table a large
synthetic house is specified to produce (protocol §10.4's ≥ 5,000-state
target), small enough that one message cannot grow without limit. The
**effective boundary** is measured, not assumed [O — the pinned aiohttp
3.14.5 reader on loopback, P.7b]: a message is accepted only when it is
**strictly smaller** than the setting, so the largest accepted message is
67,108,863 bytes and a message of exactly 67,108,864 bytes is refused.
The size of real structure files is **not** observed in this repository:
the review's cite is one file of 6.28 MB that the old 5 MiB bound
refused, and the largest file is **LC-P.7-1**, open — so 64 MiB is a
client decision, tunable, with no measured margin behind it [P — review
M4]. A message over the bound is refused **by this client**: aiohttp's
reader reports it as a `WSMsgType.ERROR` message carrying
`WebSocketError` code 1009 and closes the socket itself, and that
carrier — not the final close code, which a failed close write turns
into 1006 — makes the pass end with
`LoxoneProtocolError(reason="oversize-message")`, its message naming the
limit and no close code; `connect()` raises it and a supervised pass
retries it (§7.2) [O — the same reader; P.7b review item 5]. A close
**1009 the Miniserver sends** arrives as a close frame instead: it is
the Miniserver's close, reported as `LoxoneConnectionError` with
`close_code=1009` and §7.4's close-1009 row, the code on the flip. No
truncation, never a stop. The sans-I/O decoder applies the same ceiling to a
**declared logical body** and to the **accumulated body across websocket
messages**, refusing it before buffering with `LoxoneProtocolError(reason="oversize-message")` [P].

## 7. Reconnection, back-off and the close-code policy

7.1 The supervisor owns reconnection completely: one pass = bootstrap +
listen until the pass ends; every pass repeats the whole documented
sequence (open → key exchange → auth → `enablebinstatusupdate` →
listen) [P — contract §"Lifecycle"; consumers never see a raw socket
error]. The supervisor is **started by `start_updates()`** (§3.7), and
`run()` is exactly `connect()` followed by `start_updates()` — after
§3.7's latching, every later pass re-runs the whole sequence including
`enablebinstatusupdate` without the caller being involved [P —
CG-G10-1's interim rule 2/6].

7.2 Retryable vs fatal, and "propagate" means exactly one thing.
Retryable: network/timeout errors, protocol framing errors, the close
codes and codes listed in the table below, **any server-sent close code
not in that table** (the unknown-code row), and a server-initiated clean
close. "Propagate" is reserved for **exceptions raised by this library's
own code** — a programming error surfacing from the dispatch path — plus
the fatal close codes 4003 and 4006, the user-disabled answers that
reach the supervisor from the machine (LL `423`, auth §4.7/§8.2 — the
same class and event as close 4006, auth §8.4), and a credentials
rejection during password login **that §7.5's escalation predicate has
escalated**; below the predicate's bounds such a rejection is retried
quietly (§7.5), and only those end `run()` and carry the contract error
out
[P — contract §"Errors": "the supervisor retries only the documented
retryable set"; an unlisted *remote* code is a fact about the server,
not a defect in this library, and stopping the supervisor for it would
need a human reload of the entry].

7.3 Back-off: the unscheduled delay before attempt *n* (0-based) is
`min(300, 1 · 2ⁿ)` seconds — 1, 2, 4, 8, 16, 32, 64, 128, 256, then
300 forever — a pure function of the attempt count, `reconnect_backoff
_seconds`; the **caller** scales it by a jitter factor in [0.5, 1.0]
drawn from an injected RNG so the schedule itself is testable without
randomness and no test sleeps on the wall clock [P — client policy,
years of field operation of the predecessor behind the shape; the
schedule is vector-pinned (`backoff-*`)]. A pass that stayed connected
for at least `BACKOFF_RESET_MIN_SECONDS` (60 s, one tuning constant)
ends its outage and resets the attempt counter to 0; every other pass —
one that never reached `CONNECTED`, or that dropped sooner — keeps the
outage going and advances the counter. Consecutive failed passes advance
it [P — review M8: resetting on merely *reaching* `CONNECTED` let a
Miniserver that drops the client right after it draw one full login
(HTTP probe, key exchange, token login) per second, unbounded; 60 s is a
client policy, not a measured server rule]. The connected time runs
from `CONNECTED` to the moment the pass **drops** — sampled before the
awaited teardown, so a slow websocket close never counts as time
connected [P — P.7b review item 6]. A row's `reset_backoff` (close
4004/4005) still resets at once: there the device says the outage is
over, so those two codes are not bounded by this rule.

7.4 The policy table is **one mapping** from every known signal to a
row, and the row has **one schema**, used verbatim by the vectors
(T-38):

```
row = {retry, fatal, min_delay, reset_backoff, password_login,
       event, reason, error, log_level}
```

* `retry` — the supervisor schedules another pass. `false` means the
  signal ends `run()`;
* `fatal` — the never-retried set (`AGENTS.md`: 4003/4006 and the
  user-disabled answers) — `retry` is `false` exactly when `fatal` is
  true, and the pair is pinned separately so neither column can drift
  into meaning "just slow";
* `min_delay` — a **floor in seconds** applied after §7.3's schedule
  and the caller's jitter; given on **every** row; `0` means the plain
  schedule governs; `null` only on rows that never schedule a pass
  (`fatal` and propagate rows);
* `reset_backoff` — the attempt counter returns to 0 before the next
  schedule is computed: the outage is treated as over. True only on the
  rows that say so below (close 4004/4005) — everywhere else `false`,
  consecutive failures keep advancing the schedule;
* `password_login` — true means this signal authorises **exactly the
  one password login of `auth.md` §4.7 in the current pass**, reached
  only through §4.7's dead-token branch; no row ever authorises a login
  on a *later* pass;
* `event` — the *extra* contract event beyond the standard
  `ConnectionChanged` flip of §1.4 (`auth_required`, `slots_exhausted`,
  `out_of_service`, `connection_changed` when the row names a reason on
  the flip itself); `null` = the standard flip only;
* `reason` — the event's reason word, else `null`;
* `error` — the contract exception carried out of `run()`, `null` when
  nothing carries out (a propagate row carries the library's own
  exception, not a named contract error, so `null` there too);
* `log_level` — the level of the **one line per outage** of §9.1's
  close-code decision rule (`"info"` / `"debug"`).

**Matching is exact:** every `close-*`/`code-*` vector's `expect`
carries all nine keys; a column that does nothing for the row is
`null`, never absent. No subset matching, no wildcards [P].
One test per row. A signal the table does not name
splits two ways (§7.2): a **server-sent close code** falls to the
unknown-close-code row below (retryable), and only an **exception raised
by this library's own code** propagates [P]. Close-code meanings
are [D v16 p. 9, 35] and their auth-layer reading is `auth.md` §8.1;
the actions are this library's decisions [P], and none of the
4004/4005/4007/4008 *actions* has been exercised on hardware — they are
client decisions, not hardware claims (auth §8.1 note). Cases:
`vectors/transport.json` (`close-*`, `code-*`).

Rows whose signal is a **reply inside the auth phase** (LL `477`, LL
`401`) are **machine signals first**: `auth.md` §4.4a/§4.7 decides them
*inside the pass* (one fresh-key retry, then the one password login),
and the supervisor's row below states only what the supervisor sees
when that machinery has decided. The table deliberately contains no
`check_token` column (T-29): the next pass runs the stored-token path
(`authwithtoken`, never a pre-auth `checktoken` — `auth.md` §4.4), and
a password login happens **only** through §4.7's dead-token branch — a
"token check first" column would read as the very ordering this
mirrors.

| Signal | retry | fatal | min_delay | reset_backoff | password_login | event | reason | error | log_level |
|---|---|---|---|---|---|---|---|---|---|
| close **4003** (blocked) — **fatal, never retried**; retrying extends the lockout [D + P; `AGENTS.md`] | false | true | null | false | false | `auth_required` | `user-blocked` | `LoxoneUserBlockedError` | `info` |
| close **4006** (user disabled) — **fatal, never retried** [D + P; `AGENTS.md`] | false | true | null | false | false | `auth_required` | `user-disabled` | `LoxoneUserDisabledError` | `info` |
| LL **423** on a token command (requesting **user** disabled — the same user fact as close 4006, one meaning per carrier, auth §4.7/§8.2, T-31) | false | true | null | false | false | `auth_required` | `user-disabled` | `LoxoneUserDisabledError` | `info` |
| close **4004** / **4005** (a user changed / the connected user changed) — reconnect promptly: the outage is over, so the next schedule is computed from attempt 0; the next pass runs the stored-token path (§4.7 branch decides any login) [D + P] | true | false | 0 | **true** | false | null | null | null | `info` |
| close **4007** (firmware update) — back off with a 60 s floor; **do not** reauthenticate beyond the normal pass [D + P] | true | false | 60 | false | false | `connection_changed` | `firmware-update` | null | `info` |
| close **4008** / LL **901** (no event slot / connection limit) — back off and keep trying; `SlotsExhausted` **once per outage** (informational; the consumer raises its repair) [D + P] | true | false | 0 | false | false | `slots_exhausted` | null | null | `info` |
| LL **420** (auth deadline) [D + P] | true | false | 0 | false | false | null | null | null | `info` |
| LL **503** / out-of-service header (identifier 5) — restart announced; **do not** reauthenticate any differently (auth §8.3) [D + P] | true | false | 0 | false | false | `out_of_service` | null | null | `info` |
| LL **477** (invalid token — [X]; firmware reachability **LC-A.2-1**): the machine drops the stored token (never kills it) and runs `auth.md` §4.7's **one password login in this pass**; the supervisor keeps the pass alive (T-29: *not* "next pass") [P] | true | false | 0 | false | **true** | null | null | null | `info` |
| **LL 401 during the bootstrap auth phase with a stored token** — machine signal: first `401` = one fresh-key retry (`auth.md` §4.4a, no supervisor action); second = §4.7's dead-token branch (that row above) | true | false | 0 | false | false | null | null | null | `debug` |
| **LL 401 during bootstrap with password credentials**, below §7.5's bounds — retry quietly (booting Miniserver) [P] | true | false | 0 | false | false | null | null | null | `debug` |
| **a credentials rejection during password login that §7.5's predicate has escalated** (§7.5, §7.2) [P] | false | true | null | false | false | `auth_required` | `invalid-credentials` | `LoxoneInvalidCredentialsError` | `info` |
| close 1000 / 1001 / 1006 / 1011, TCP/network errors, watchdog timeout | true | false | 0 | false | false | null | null | null | `info` |
| close **1009** (message too big — follows §6.5's oversized frame; the bound is ours, so the line names it once per outage) | true | false | 0 | false | false | null | null | null | `info` |
| close **1012** (restart) / **1013** (try again later) | true | false | 0 | false | false | null | null | null | `info` |
| **any other server-sent close code** (unlisted 4xxx — e.g. a future 4009 — or an unlisted 1xxx): the supervisor must survive a code invented after this spec; meanings unknown ⇒ no auth action, no token decision, no login (§7.2) | true | false | 0 | false | false | `connection_changed` | `unknown-close-code` | null | `info` |
| exception raised by this library's own code — propagate (§7.2) | false | true | null | false | false | null | null | null | `info` |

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

The history the predicate judges — the count of consecutive rejections
and the monotonic reading of the first — lives in one small mutable
object, `AuthFailureLedger` (`policy.py`): `record(now) -> bool` adds a
rejection and answers with the predicate, `clear()` starts the run over.
It holds no threshold of its own [P]. The supervisor keeps **its own**
ledger per session and empties it on any non-401 ending and on a pass
that reached `CONNECTED` (unchanged behaviour).

**The bare `connect()` gets the same line** (owner ruling 2026-11-11,
`contract-pending.md` § "Owner ruling of 2026-11-11 (WP-A.7b)"): a
consumer that sets up with `connect()` + `start_updates()` and builds a
**new client per setup attempt** (Home Assistant) never reaches the
supervisor's window on its first pass, so the history must outlive the
client. The caller owns one ledger per Miniserver and passes it to every
client it builds (`MiniserverClient(auth_failures=ledger)`); without one
the client keeps a private ledger, so only repeated `connect()` calls on
that one client accumulate. When the client was **built with a stored
token**, a `connect()` that ends on a credentials rejection (the
`PASSWORD_REJECTED` reading of `classify`, §7.4) records it at the
client clock's `monotonic()`:

* below the line — `LoxoneConnectionError(code=401)`, its `__cause__` the
  rejection; retryable, no event, the session stays `CONNECTING` and
  nothing keeps running (CG-G10-1 interim rule 4);
* the rejection that crosses the line — `LoxoneInvalidCredentialsError`,
  and the ledger is emptied: the escalation is reported once, as the
  supervisor ends its `run()` once;
* any other ending of the pass, and a `connect()` that returns, empty the
  ledger ("consecutive", as on the supervisor);
* without a stored token (a password login, nothing a boot could
  explain) the 401 is raised at once and the ledger is not touched; 4003,
  4006 and LL 423 are raised at once as before (and empty the ledger).

`run()` does not consult the caller's ledger: its first pass hands a 401
to the supervisor exactly as before. Every client that shares a ledger
must read one monotonic clock (the default `SystemClock` does, within one
process) [P].

7.6 `close()` during back-off or during a pass ends `run()` promptly —
one tick, not one back-off wait — and the final event is
`ConnectionChanged(CLOSED)`; the latch means a closed session never
reopens (contract §"Lifecycle") [P]. The rules of `close()` [P — review
findings L-M1, L-M3; contract pending gate item CG-P6-1 — see
`docs/spec/contract-pending.md`]:

1. **One teardown.** The first call sets the latch — the session's and
   the supervisor's, in the same tick, so no pass starts after it, not even
   a reconnect whose back-off ended in that tick, and a pass that has not
   taken its first step refuses before any I/O — and starts one teardown
   task, named `aioloxone-close`. The teardown stops the supervisor, ends
   the pass (the session task and its group; one cancellation, whoever
   asks first), closes the socket, flips to `CLOSED` (an enqueue, §4.4.1)
   and settles what `run()` waits for. A pass's ending (`wait_ended()`) is
   settled before its socket closes. Every call, whether first, second or
   concurrent, awaits that teardown **shielded**. The teardown never waits
   for the dispatcher, so awaiting it from a callback cannot deadlock.
   When no dispatcher is alive at the flip, the teardown **is** the
   dispatcher for the final events: it delivers `CLOSED` itself, so once
   `state` reads `CLOSED` no task of the session is left unless a callback
   is still running [P — P.6 review items 3, 4, 5]. Cancelling `run()` is
   not a shutdown a host can rely on when it does not await the cancelled
   task: the teardown may still be waiting for the pass to end. Rule 6
   names the call a host awaits [P — P.6b review item 3].
2. **Outside dispatch context**, `close()` then runs its barrier
   (§4.4.6). It returns once `ConnectionChanged(CLOSED)` has been
   delivered and the dispatcher has returned. A second or concurrent call
   also returns only then, and delivers nothing new.
3. **Inside dispatch context** (a callback, or a task it created),
   `close()` returns once the teardown is done, without the barrier: the
   pass has ended, the socket is closed and `state` is `CLOSED`.
   `ConnectionChanged(CLOSED)` is delivered after the current callback
   returns, as the last event, and the dispatcher then returns. A callback
   of the teardown's own final delivery that calls `close()` returns at
   once: the connection is already closed.
4. **Cancellation is never swallowed.** If the task calling `close()` is
   cancelled while it waits, by `cancel()` or by an enclosing
   `asyncio.timeout`, `close()` re-raises the `CancelledError`. The
   teardown task keeps running to its end. Outside dispatch context,
   `close()` also **cancels the dispatcher**. The running callback sees
   `CancelledError` at its next await, and no further subscriber is
   started, not even for the item in hand. Every item still queued,
   `CLOSED` included, is discarded and never delivered. When the teardown
   is delivering the final events itself, it is stopped the same way and
   still ends normally, so a later `close()` returns quietly. The teardown waits for the
   session task with a wait that does not raise for that task's own
   cancellation (`asyncio.wait`), so no `suppress(CancelledError)` can
   absorb the caller's cancellation.
5. Cancelling `run()` closes the session through rule 2, because `run()`'s
   own handler consumed the cancellation, and `run()` then re-raises it.
6. **The awaited shutdown.** `await close()` from outside dispatch
   context is the one call a host awaits to shut a session down. It
   returns only when the teardown has ended, the session task (pass,
   supervisor, socket close included) has ended, `CLOSED` has been
   delivered and every dispatcher has returned, including one still
   unwinding a callback a cancelled first `start_updates()` stopped
   (§1.3); a `run()` running in another task returns at the next loop
   turn. A host whose shutdown cancels background tasks without awaiting
   them (Home Assistant) awaits `close()` in its own stop hook, before
   that cancellation, rather than relying on `run()`'s cancellation [P —
   P.6b review item 3].

7.7 The structure file is re-checked on every reconnect pass: the
version token (§3.4) compared with the cached `lastModified`. On a
difference the order is fixed: download, **apply** the new structure,
then emit `StructureChanged(last_modified)`, then dispatch states [P —
contract ordering guarantee 3 requires only that the event precede the
states of a newly-appearing control; applying first is what makes the
event usable, because a consumer reading `session.structure` from inside
the callback must see the structure the event announces and not the one
it replaces, and the event's payload stays `last_modified`]. Joining old
and new is the consumer's diff (`structure.md` §8), never the session's:
the session applies and announces [P]. An event table that arrives before
the pass has validated its structure is held and dispatched after that
step, in arrival order: only the validated structure says which states are
credentials (contract ordering guarantee 5). A pass that ends first
discards what it held [P].

While the session is live, the structure's `modifications` global state
(its uuid is delivered by the structure layer, `structure.md` SR-3.3) is
the live signal — and narrower than its name: the document publishes it
for "structural changes made via API (not via Loxone Config)" [D v17
p. 11 §globalStates; R4 §2.9]. Rules [P + D]:

* a `modifications` change triggers §3.4's cache gate **immediately, on
  the live socket** — not "on the next pass": deferring the download
  would let states of new controls arrive against the stale model, the
  one thing ordering guarantee 3 forbids;
* the emit order of the paragraph above applies to the push as well, so
  model, event and states agree at every point a consumer can observe
  [P];
* a Loxone Config deploy that pushes nothing on the live socket is
  therefore noticed at the next pass, where §3.4's version-token
  comparison runs. Whether such a deploy pushes anything at all — on
  `modifications` or on any other state — has never been observed:
  **LC-F.12-4** [I] names the gate flag `structure_change_push_seen` —
  a **gate flag, not a flip point**: it records whether such a push has
  ever been observed, it lives in the live-watch decision, and no
  behaviour toggles when it is set; the live rule stands either way,
  the flag only states what the observation has evidenced (T-76). The
  library **polls nothing** for it
  (`AGENTS.md`'s push rule); a bounded detection delay for the consumer
  would be an opt-in interval, default off, and that is a contract
  question — **CG-G10-11** (the carried opt-in item, on hold — see
  `docs/spec/contract-pending.md`) — not a timer this layer
  invents [P].

## 8. Token persistence

8.1 The transport never stores a token itself. Every issued or refreshed
token leaves the session exactly once, as `TokenChanged(token:
TokenData)`, and persisting it is the caller's act [P — contract
§"Events", owner decision D7]. `TokenData` carries no password field
(auth §9.2).

8.2 `close()` sends no `killtoken`; only an explicit kill call — the
caller's entry-removal path — does (auth §4.8 [P + D7]). A kill is
best-effort: any reply code completes it locally, a transport failure
is logged at most once (auth §4.8). **One serialisation boundary**
[P — review M7, P.7b items 2-3]: every input of the auth machine runs
under `_auth_lock` — a pass's token adoption and `start`, each refresh
tick and its exchange, and the whole kill including its failure
handling — so a kill never sees a machine a refresh or a
re-authentication has moved halfway, and no input lands between a kill's
`getkey` and its `killtoken`. The pass teardown takes no lock: it fails
every outstanding command first, which ends a kill waiting on a reply of
the dying pass and releases the lock to the next pass (no circular wait).
The kill is **bound to the current pass**: `killtoken` goes out only on
a pass that has authenticated (a new socket before its key exchange
carries none). Whatever happens, every local copy is forgotten at the
end — the machine's (`forget_token()`, the `idle.kill-requested` /
`failed.kill-requested` reading of auth §4.10), `session.token`, and a
constructor token not yet adopted — so a later pass logs in with the
password and never presents a token the caller removed. The call
**reports only what the client saw**: `kill_token()` returns `True`
when `killtoken` was sent and answered `Code 200` inside an `LL`
envelope — the Miniserver's acknowledgement, not a verified removal
(`Code 200` proves nothing on its own [O]; a body without an envelope is
no acknowledgement, P.7c item 2); `False` when nothing was sent (no
authenticated pass, no token — a second kill included), or the kill was
refused, timed out or met a dead socket; the server-side entry then
ages out on its own (auth §4.8). The session stays supervised after a
kill; keeping a later supervised pass from acquiring a new token is not
part of this call — the caller closes the session [P].

8.3 A refresh that failed for connection reasons keeps the stored token
(auth §4.6, contract invariants); the supervisor's next pass runs the
token path normally [P].

## 9. Diagnostics, logging and redaction

9.1 Log points of this layer, and only these: a caller's
`StructureStore` failing to load or save (once per pass, WARNING, the
store's exception **type** only — §3.4, review L-M5); each structure-file
download's byte count (DEBUG, the number only, never content — §6.5,
**LC-P.7-1**); bootstrap step failures
(once per pass, DEBUG detail / INFO summary), each adopted redirect or
resolved target (host only, no credentials), decoder diagnostics
returned per protocol §5.6/§3.2/§2.5 (every value, once each per
occurrence), close-code decisions (one INFO line per outage at its
policy level, per-attempt detail at DEBUG), callback exceptions (once
per subscriber per outage at WARNING), unsolicited replies (once),
kill failures (once), and one line per failed §5.7 read carrying the
route word and the byte count — never a URL, whose query carries a
credential (§5.7) [P — WP-R §5.5 hygiene, the review's
"log at most once per outage" rule].

9.2 Every logged command travels through the redaction rule set
(command-for-log; the one hook and its names are `structure.md` SR-7.6's
— this layer is a caller, never a second rule set); auth replies, salts,
tokens, hashes, secured
details, personal structure fields never appear unredacted anywhere
[P — `AGENTS.md` never-rules; auth §9; contract §"Errors" — messages
carry no secret, host or serial].

## 10. Single sources (normative for R.3)

Shapes this layer states twice elsewhere, each to be generated from one
source or pinned by a test (WP-R §5.3):

* the close-code meanings (`auth.md` §8.1) vs the action rows here —
  the policy table is the action source of truth, the meanings are
  cited, never re-derived;
* the bootstrap order (§3.1) — the step list exists once, and §3.7 names
  the public operations that expose it without stating a step of its own
  (WP-R §5.3);
* the initial-tables completion predicate (§3.5) — one function, one
  window constant, and the single `CONNECTED` call site; contract
  ordering guarantee 1's four-table wording against it is the pending
  ruling of **CG-G10-2** (its interim rule narrows the wait to value +
  text and binds today; see `docs/spec/contract-pending.md`) or a test
  fails on the drift;
* the API-key probe field table (§2.7) — one parse function feeding the
  typed probe result, the TLS decision (§2.3) and the fake's probe
  answer (`testing.md` §2), so no second reader of the pseudo-JSON can
  appear;
* the back-off schedule and escalation predicate — pure functions with
  vectors, no second copy inside the supervisor loop; a pass's connected
  duration is read from the session's one injected clock against the
  `BACKOFF_RESET_MIN_SECONDS` constant (§7.3); the run they judge
  is counted by one class, `AuthFailureLedger`, which the supervisor and
  `connect()` (§7.5) both use, so no second threshold or counter exists;
* the liveness constants (§6.4) — one tuning module;
* the policy table vs the consumer documentation table — a test
  compares them so the docs cannot drift;
* the HTTP-status → error mapping (§3.6) vs the contract error table —
  the same test pattern;
* the reader-side reads (§5.7) — one helper builds a device file URL and
  owns its size bound and its log line, so no second place in the
  library assembles an authenticated URL (the query carries a
  credential), and the diagnostics text of `/jdev/sys/info` has exactly
  one parser, `controls/system.md`'s [P];
* the TLS decision inputs (§2.3) — one function, both callers (client
  construction and the config-flow probe) read it;
* the TLS dial rebuild (§2.6) — one step, `tls_dial_target`, the only
  reader of the serial for dialling; `apply_redirect_target` adopts
  verbatim and never rebuilds;
* the §7.4 row schema — the nine columns are stated once, and the
  `close-*`/`code-*` vectors use them verbatim with exact matching
  (§7.4): a vector that gains or loses a key fails the completeness
  check, not a reviewer's memory;
* the **event reason words** — the closed set this layer may put on an
  event or an error is the `reason` column of §7.4 (`user-blocked`,
  `user-disabled`, `firmware-update`, `invalid-credentials`,
  `unknown-close-code`), the Remote words of §2.6 (`remote-status-<n>`,
  `remote-port-closed`, `tls-target-no-serial`) and the configuration
  sub-words of §3.6 row 13 (`url-scheme`, `url-host`, `url-choice`,
  `probe-reply-unparsable`, plus `oversize-body` of §5.7); no other site
  coins a reason word, and a consumer that matches on a word outside this
  list is matching on nothing [P — T-75: the words had no source list];
* the resolved target (§5.7 `session.target`, CG-G10-13) — the only
  surface exposing the adopted host/port/domain to consumers, so no
  second place in the library assembles a device URL from fragments;
* what answers a structure-file request — two helpers in `rules.py`,
  `ll_envelope_prefix` (the pump's envelope test, no decode) and
  `refuses_file_request` (the envelope that refuses the request), and
  one off-loop decode that compares the announced marker (§3.4, review
  m2, P.7b items 1, 4, 7);
* the caller-owned cache seams — one guarded `load` and one guarded
  `save` (`_load_from_store`, `_save_structure`; §3.4, review L-M5), so
  no other call site can let a store's exception end a pass.

## Improvements (this layer, WP-R §5)

* **CG-1 callback contract** (§4.4): awaitables awaited, exceptions
  contained, delivery never starved. Since P.6, one dispatcher task
  delivers, so a callback can await the session it subscribed to
  (CG-P6-1) [P].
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
  tagged with its id (**F#10**, **F#11**, **LC-A.2-1**, **LC-A.5-1**,
  **LC-A.5-2**, **LC-F.8-1**, **LC-F.12-4**, **LC-F.12-5**,
  **LC-R.2d-1**, **LC-R.2d-2**, **LC-P.7-1**); none of them hardens
  into the public API beyond its named helper or flip point [P — CG-6].
* **Defect history as behaviour, not code**: the booting-Miniserver
  incident (§7.5) and the too-early-websocket outage (§3.2) are
  specified as rules with bounded windows and split phases — no
  inherited code, no folklore [P — WP-R §5.1].
