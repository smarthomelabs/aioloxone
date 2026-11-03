# Spec — protocol layer: authentication, tokens, secured commands, encryption

Status: R.2 behaviour specification (WP-R §4 R.2a), companion to
[`protocol.md`](protocol.md); tag legend and source definitions are
there. Revised by WP-F.7 (review findings S-8, S-10…S-22): the token
startup path, the per-command key request, the encrypted-form map, the
routing algorithm and the state machine's transitions are now written
out instead of implied. This file specifies the whole authentication
surface of the websocket protocol: key exchange, credential hashing, the
token lifecycle, per-message salts, secured (visualisation-password)
commands, command encryption, close-code policy and the authentication
deadline. Everything is sans-I/O: the machine consumes parsed replies
and injected clock values and emits *actions* (send this command, emit
this event, fail with this error); sockets, timers and persistence
belong to the transport spec [P].

Rules resting on an unrun hardware check carry that check's id; open
questions are named and keep their single switch-point helper.

## 1. Connection sequence (normative order)

```
client                                    Miniserver
  │ jdev/sys/keyexchange/{b64}  ────────▶   (RSA-encrypted key+iv, plain)
  │ ◀── LL Code 200 ────────────────────    (connection-level ack)
  │ stored token? ── YES ──
  │   jdev/sys/getkey           ────────▶   (plain; fresh key, this command only)
  │   authwithtoken/{tokenHash}/{user}      (fenc — request and response value)
  │     ├─ ok ═══════════════════════▶ AUTHENTICATED
  │     │      (expiry refreshed from validUntil when the reply carries one, §4.5)
  │     ├─ 401/477, key still fresh ──▶ drop the token (never kill),
  │     │                               then exactly one password login
  │     ├─ 401, key older than TOKEN_KEY_MAX_AGE ──▶ retry this command ONCE
  │     │                               with a fresh key; the token stays alive
  │     │                               (a retry answered 401 again is the
  │     │                               dead-token branch above)
  │     │                               (retry answered 401 again → the
  │     │                               dead-token branch above, §4.7)
  │     └─ any other code ──▶ token KEPT, this pass fails as retryable (§4.7)
  │ stored token? ── NO (or just dropped) ──
  │   jdev/sys/getkey2/{user}   ────────▶   (plain; key + salt + hashAlg)
  │   jdev/sys/getjwt/{loginHash}/{user}/{perm}/{clientUuid}/{info}   (fenc)
  │     ◀── {token, validUntil, tokenRights, unsecurePass, key}
  │                                   ══▶ AUTHENTICATED (TokenChanged)
  ⋮ clock reaches the refresh point (§4.6):
  │   jdev/sys/getkey           ────────▶   (a fresh key again)
  │   jdev/sys/refreshjwt/{tokenHash}/{user}   (fenc)
```

One row of this diagram per step, with every branch, is the transition
table of §4.10, pinned case by case by `vectors/auth-machine.json`.

1.1 The plain-text set is exactly `keyexchange`, `getkey`, `getkey2`
and `getvisusalt` (§7.6) [D v16 p. 8–9, 14, 26–27]. Loxone's own client
backs only two of the four: it sends `keyexchange` with request encryption
disabled [X `_exchangeKeys`, `EncryptionType.NONE`] and sends `getkey`
plain **on the password path** only [X `_getKeyAndAuthenticate`; the same
client asks for `getkey` with request **and** response encryption on the
token path when its full-connection-encryption feature is enabled]. It
never sends `getkey2` in the clear — `TokenHandler._requestUserSalt` uses
request and response encryption — and `getvisusalt` appears nowhere in that
client, so nothing about that command's encryption form is [X]. Keeping
`getkey2` and `getvisusalt` plain is therefore **this library's policy
[P]**, and §7.6 states the trade-off as a named decision. **every
other command this file specifies rides the encrypted form of §7**, and
§7.6 names `enc` or `fenc` for each. `getjwt` **must** be encrypted — a
plain `getjwt` is answered `400 Bad Request` [D v16 p. 30]. `checktoken`,
`authwithtoken`, `refreshjwt`, `killtoken` and `securedDetails` ride
**`fenc`** (§7.6) so that their secret-bearing replies — a token, a new
token, stream credentials — never travel in clear on a plain `ws`
connection [D v16 p. 27 + X + P].

1.2 Before authentication, any command other than the
authentication/token-acquisition set is answered `400`, and if the
client has not authenticated within the first seconds after opening, the
Miniserver sends code `420` and closes the socket [D v16 p. 9]. The
number of seconds is not documented [I]: it is the named fake-server
knob `auth_deadline` (default 5 s) and part of **LC-A.5-1**.

1.3 A socket on which `getjwt` succeeded is authenticated [D v16
p. 30]. A socket authenticated with a token stays authenticated across
the same socket.

## 2. Key exchange

2.1 The client generates a fresh AES-256 key (32 bytes) and IV (16
bytes) per socket. The RSA-encrypted payload is the ASCII string
`"{hex(key)}:{hex(iv)}"` — colon-separated lowercase hex, key first
[D v16 p. 9 step 6a]. It is RSA-encrypted, base64-encoded (no wrapping
line breaks [D v16 p. 26, "Base64 with NoWrap"]) and sent as
`jdev/sys/keyexchange/{b64}` [D v16 p. 9 step 7].

2.2 RSA padding is **PKCS#1 v1.5** — the document's cipher table lists
"RSA … PKCS1" [D v16 p. 26]; Loxone's own client's RSA path uses the
same PKCS#1 v1.5 family via its JavaScript RSA library [X,
`vendor/CryptoAdapter.js` `rsaEncrypt` via `JSEncrypt`]. RSA encryption
is randomised: **no known-answer vector exists for this step**; vectors
cover only what is deterministic (§vectors).

2.3 **The endpoint is `jdev/sys/getPublicKey`, fetched over HTTP before
the socket** — the one endpoint this document names for the key
(`jdev/sys/getcertificate`, which answers a *certificate chain*, is not
used: the loader here accepts SPKI only, and a chain would be rejected
by it; the chain route belongs to trust option (c) of §2.6)
[D v16 p. 26 step 1 + R live run 2026-10-18 §11]. The reply is a normal
LL reply with a string value [R live run 2026-10-18 §11], and the value
is PEM framed between `CERTIFICATE` begin/end markers while actually
wrapping a **1024-bit RSA SubjectPublicKeyInfo** — on one line, with no
line breaks at all, on the observed device [R live run 2026-10-18 §12 +
D v16 p. 26 "X.509 encoded key in ANS.1" + O]. The loader therefore
strips whatever marker pair is present, decodes the base64 (accepting a
single-line body) and imports SPKI; it rejects anything that is not SPKI
rather than guessing [P].

2.4 The key exchange command itself is sent **as plain text** — no
`enc` wrapper, no salt prefix [D v16 p. 9 step 7 describes the bare
command; X — Loxone's own client sends it with request encryption
disabled, `modules/WebSocket.js` `_exchangeKeys`]. Residual doubt: one
earlier project in this lineage encrypted the key-exchange line under a
fixed AES key (`"keyExchange"`) that appears in no Loxone document; the
documented plain form is normative here, and **LC-R.2a-3** observes on
firmware 17 that a plain `keyexchange` is accepted on the Gen 1 house
device. The command builder for this line is one named helper
(`keyexchange(b64) -> str` [P]).

2.4a **The base64 argument is sent raw: no percent-encoding.** The
document's step for this line names no encoding step (the URI-Component
Encode step belongs to the encrypted-command cipher and the HTTP `?sk=`
append, v16 p. 27 steps 8 and 11), and Loxone's own client interpolates
the base64 into the command without encoding it while it *does* encode
the encrypted-command cipher [X, `modules/WebSocket.js` `_exchangeKeys`
versus `vendor/CryptoAdapter.js` `getLxAesEncryptedCmd`] [X]. So
`+`, `/` and `=` appear verbatim in the path (pinned by
`vectors/auth-commands.json`). If a future capture shows the server
percent-decoding path segments, the flip is that one builder.

2.5 The key-exchange reply is a normal LL reply (`Code 200` on success).
A `401` here means the public key the client encrypted with is not the
one the Miniserver expects: **the pass fails with reason
`public-key-stale`** and no retry of `keyexchange` happens inside the
pass [X — Loxone's own web client refuses the connection outright on
this reply ("the public key might have changed! don't allow connection
→ security!") and closes, `modules/WebSocket.js` `wsOpened`; this
library's equivalent is the failed pass, and whether the *next* pass
re-fetches the key is the trust decision of §2.6, not a retry of this
one]. Whether the reply's value position carries anything usable is not
specified here: Loxone's own client decrypts it as a one-time key
[X, `modules/WebSocket.js` `_exchangeKeys`, which AES-decrypts the reply
value], this library never does and always issues its own key request
(§4.4a), so the machine does not depend on that shape [P].

2.6 **Trust model for the public-key fetch** [P — owner decision,
default (a) until ruled]:

* **(a) accept and document** *(the default this spec states)*: the key
  is fetched over plain HTTP from the configured host on every bootstrap
  pass, is not pinned and is not verified against any stored value, and
  the fact is documented for the user. Rationale: the fetch is
  device-local, the session key it protects is ephemeral, and the threat
  is a same-LAN man-in-the-middle — which the application-layer
  encryption of this protocol was never designed to defeat [D v16 p. 3,
  14: Loxone itself recommends TLS/WSS for real transport security].
* (b) *pin per config entry*: store the key (or its fingerprint) at
  first use, refuse a changed key, and surface a repair when it changes.
  **Proposed contract-gate item (CG-PK-1, owner decides — this package
  changes no contract):** a key-change event plus a repair flow; it adds
  an API surface, so it is a proposal, not a rule.
* (c) `getcertificate` with chain verification against the Loxone root
  [D v16 p. 8 step 2] — the only option that removes the
  man-in-the-middle doubt, and the only one that needs certificate
  storage and a root update policy.

Whatever the ruling, the fetched key never enters a log, a `repr` or a
diagnostic (§9).

## 3. Credential hashing (per-exchange)

3.1 Challenge. `jdev/sys/getkey2/{user}` (plain) answers a JSON object
with `key` (hex), `salt` (hex) and `hashAlg` (`"SHA1"` or `"SHA256"`)
[D v16 p. 29]. That reply arrives in the **lowercase `code` dialect**
with an object value — a per-endpoint dialect, protocol §6.2 — but that
casing is *not* what p. 29 states: it is observed on firmware 17
[O + R live run 2026-10-18 §11], and the repository's `ll-dialects`
corpus entry that also shows it is hand-built (`"source": "synthetic"`),
so the corpus is an illustration, not the evidence [P]. The salt is a
**nonce for this exchange** [D + O — never cache it across exchanges].

3.1a **`hashAlg` handling.** A missing `hashAlg` means **SHA1** — the
fallback Loxone's own client applies [X, `modules/TokenHandler.js`
`_requestUserSalt` defaults a missing value to SHA1] [X + P]. Any value
other than `SHA1` or `SHA256` **fails the attempt** with reason
`hash-alg-unsupported` [P — an unknown algorithm is never guessed at];
the algorithm applies to the whole exchange (§3.2) and is persisted with
the token (§9.2) so that a later token command can hash with it even
though `getkey` answers a key and nothing else (§4.4a).

3.1b **`jdev/sys/getkey`** (plain) is the same challenge without the
user salt: it answers a key only, and that key is a **one-time value for
the single command that uses it** [D v16 p. 15, 31–32 + X — Loxone's own
client reads the reply value as the key and requests it again before the
next token command, `modules/WebSocket.js` `getSaltedHash`]. Whether the
reply is a bare string or an object is unpinned here: **LC-F.7-3**.
`hashAlg` is chosen **per response** and applies to the whole exchange;
if any step of one login mixes algorithms the result is rejected [O].

3.2 The hash chain, one exchange at a time [D v16 p. 14–15, 29–30]:

```
pwHash    = UPPER( hashAlg( "{password}:{salt}" ) )        # hex, upper-cased
loginHash = hex( HMAC-{hashAlg}( key = bytes.fromhex(key),
                                 msg = "{user}:{pwHash}" ) )
tokenHash = hex( HMAC-{hashAlg}( key = bytes.fromhex(key),
                                 msg = token ) )
```

* The `key` is used as **raw hex-decoded bytes**, as hex text would be
  wrong [D v16 p. 15 step 1 — the key "might need to be converted to
  ASCII"; the operation is HMAC over the decoded bytes].
* `pwHash` is **upper-cased** before it enters the HMAC message: the
  document specifies "the uppercase result of hashing" [D v16 p. 29, and
  p. 14 step 4 "the uppercase {visuPwHash}"]; that a lower-case `pwHash`
  is rejected by the server is separately observed [O].
* The HMAC output keeps the hex case the algorithm produces (lower-case
  for the standard implementations) and must **not** be case-changed
  [D v16 p. 30: "Do not convert the result to upper or lower case"].
* A password hash alone is not a login: the chain always includes the
  `{user}:{pwHash}` HMAC [D v16 p. 29–30].

3.3 `checkuservisupwd`-class and token-bound commands use `tokenHash`
over the **raw token string** [D v16 p. 31–32].

3.4 Unknown users are never rejected at the challenge: `getkey2` and
`getvisusalt` fabricate a salt for any user name, and the failure
surfaces later as a `401` [O]. Discriminator [O]: request twice; a salt
that changes between calls together with `hashAlg = SHA256` marks an
unknown (or mis-cased) user — real users get a stable salt and often
SHA1. Username path segments are **case-sensitive** (path arguments
are, command words are not) [O].

3.5 Credentials placed in path segments are percent-encoded **UTF-8**
first [I — the open encoding question is **F#8**: the Miniserver may
expect latin-1 percent-encoding for non-ASCII names; helpers
`percent_encode_credential` and the password-hash input encoding are
the two single switch-points]. The encoding set treats nothing as safe
beyond unreserved characters (letters, digits, `-._~`), so `/`, `?`,
`#`, `%` and spaces are always escaped [P, matching "URI-Component-
Encode" [D v16 p. 27] and the escaping Loxone's own client applies to
encrypted payloads [X, `getLxAesEncryptedCmd` uses `encodeURIComponent`]].

## 4. Token lifecycle

4.1 Acquisition. `jdev/sys/getjwt/{hash}/{user}/{permission}/{clientUuid}/{info}`
[D v16 p. 30], slots in this order:

| Slot | Content | Evidence |
|---|---|---|
| `hash` | the `loginHash` of §3.2 | D p. 30 |
| `user` | percent-encoded user name | D p. 29–30 |
| `permission` | integer; this library requests **4** = app permission (§4.2) | D p. 30 + P |
| `clientUuid` | this client's identity, 16 bytes (§4.3) printed in the **Loxone 8-4-4-16 form**: lower-case hex, dashes after the first three groups, the last group 16 hex digits with no dashes — the document's own example `098802e1-02b4-603c-ffffeee000d80cfd` [D p. 30]. It is *not* the RFC 4122 8-4-4-4-12 spelling, and it is not the byte-swapped field read of a wire UUID (§4.3) | D p. 30 |
| `info` | URL-encoded free-text client description | D p. 30 |

The reply object carries `token`, `validUntil`, `tokenRights`,
`unsecurePass`, `key` [D v16 p. 30]. `validUntil` is seconds since
2009-01-01 UTC (timebase table) [D p. 30]. `unsecurePass` is a
**flag**, not a credential [D p. 30]; a true value is surfaced as a
prominent weak-password warning [D p. 30].

4.2 **Permission 4** (app, weeks) is this library's fixed request value
(owner decision D7) [P]. The document ties lifetime to permission: web
(2) lasts hours, app (4) weeks [D v16 p. 30]. Whether permission 4 holds
its weeks-long lifetime with *this* client's command shapes on firmware
17 is **LC-A.4-1**.

4.3 **The client identity** is 128 random bits, generated once and then
persisted for the life of the installation — deliberately not inherited
from any earlier client's identity, because the Miniserver looks tokens
up per client id and the document asks for exactly this: derived from the
device's identity, or generated automatically and stored within the app
[D v16 p. 30 + P — decision recorded in the rework plan].

* **Bits:** any 128 random bits. A UUID v4 is an acceptable generator;
  its version and variant bits mean nothing to the Miniserver, which
  treats the value as an opaque text key [D p. 30 + P].
* **Printing:** the Loxone **8-4-4-16** form of §4.1 — lower-case hex of
  the 16 bytes, dashes after groups 1–3, the last group 16 digits with no
  dash [D p. 30]. That is the same *textual shape* as the wire UUID's
  printable form (protocol spec §4.2) with none of its binary field
  order: this value never comes off a struct, so no byte-swap and no
  generic UUID stringifier's tail applies [P].
* **Persistence:** written once, next to the token record, and re-read on
  the next start; a fresh id per start piles up one stored token per
  restart in the Miniserver's token store [D p. 30 + P].
* The id is not a secret but is not logged either: it identifies this
  installation (§9.1).

4.4 **Re-use — the startup path with a stored token.** The order is
`keyexchange` → fresh key (§4.4a) → `authwithtoken`, with the password
never touched [D v16 p. 30–31 + X — Loxone's own client authenticates
with `authwithtoken` directly on an opened socket and never asks
`checktoken` there, `modules/WebSocket.js` `wsOpened` → `_authWithToken`]
[P]. That a restarted client of *this* shape really walks that path is
**LC-A.4-2** [I; helper: the token-auth branch of the state machine].

* `authwithtoken/{tokenHash}/{user}` — **no `jdev/sys/` prefix**; the
  document's auth command is literally that string [D v16 p. 31], and it
  is sent encrypted with request *and* response encryption (§7.6)
  [D p. 31 "Encrypt and send the {authCmd}" + X + P].
* The hash slot is the `tokenHash` of §3.2; since 11.2 the plaintext
  token is also accepted [D v16 p. 31] — this library always sends the
  hashed form [P].
* **`checktoken` is not part of the startup path.** It is optional, and
  the machine sends it **only on an already authenticated socket** as a
  deliberate "is my token still valid" probe [P — v16 p. 9 answers any
  command that is not the authenticate-or-acquire-token command with
  `400` before authentication, and `checktoken` is a verification command,
  not the authentication command [D p. 9, 31–32]; Loxone's own client
  keeps `checktoken` inside its token handler on a live socket and uses
  `authwithtoken` to authenticate [X]]. Sent before authentication it
  would answer `400` and, with the old drop-on-other rule, throw away a
  valid token on every restart [P].
* `checktoken`'s own reply, when the transport does ask for it, carries
  `validUntil` and `unsecurePass` [D v16 p. 32]; `Code 200` means the
  token is valid, `401`/`477` means it is not (§4.7), and every other
  code leaves the token alone (§4.7).

4.4a **A fresh key for every token-hash command.** `checktoken`,
`authwithtoken`, `refreshjwt` and `killtoken` each hash the token "with
the result of a getkey-Request" [D v16 p. 31–32], so **each one is
immediately preceded by its own `jdev/sys/getkey`** (plain, §3.1b) and
the key is used for that one command only [D p. 31–32 + X — Loxone's own
client requests `jdev/sys/getkey` inside `getSaltedHash`, which every
token command calls through `modules/TokenHandler.js` `_sendTokenCommand`]
[P]. One key never serves two commands, and a key obtained for a refresh
is never reused for a kill.

* Where `hashAlg` comes from: `getkey` answers a key and nothing else,
  so the machine hashes with the **persisted `TokenData.hashAlg`** of
  §9.2, or with the `hashAlg` of a `getkey2` when a password login is in
  flight (§3.1a) [P].
* **A `401` on a token command is not automatically a dead token.** If
  the key used for that hash is older than the constant
  `TOKEN_KEY_MAX_AGE`, the reply is read as *the key expired, not the
  token*: the machine issues a fresh `getkey` and retries the same
  command **once**, and the token is **kept** [X — Loxone's own client
  treats a `401` that arrives more than ≈ 4.5 s after the key was issued
  as a stale one-time salt and retries without discarding the token,
  `modules/WebSocket.js` `_handleUnauthorized` with `HASH_VALID_TIME` =
  5 s minus 500 ms]. The value 4.5 s is another client's shipped number,
  not a documented firmware timeout: it is a named constant with its own
  open check, **LC-F.7-1** [I]. A `401` inside the window, or a second
  `401` after the retry, is the dead-token signal of §4.7.

4.5 **The success reply of `authwithtoken`.** The expected shape is a
normal **`LL` envelope with `Code 200` whose object value carries
`validUntil`, `tokenRights` and `unsecurePass`** — the shape Loxone's own
client parses [X, `modules/WebSocket.js` `_authWithToken` reads the reply
value's `tokenRights`, and the token commands ride the object-value
dialect] and the shape the token commands answer in generally (§3.1)
[X + P]. Success is therefore: a `Code 200` envelope (object *or* string
value) **or** the bare-JSON-string shape.

* The **bare JSON string** (the raw token text, no envelope) is an
  accepted **[I]** variant, not an observation: this repository has never
  recorded an `authwithtoken` reply [P — protocol spec §6.4 retags the
  claim **[I]** on the same grounds, and **LC-F.6-1** (WP-F.6, now on
  `main`) is the check that settles the shape]. The classifier named there,
  `ll_value_shape(text)`, must *name* this shape rather than raise
  `ll-unparsable` on it — pinned by `vectors/ll.json`
  (`bare-json-string-token-reply`), which is a classification shape only
  and claims no observation [I protocol.md §6.4]; the machine consumes it
  but must not *require* it.
* On success the machine **updates the stored expiry from `validUntil`
  when the reply carries one** — a token whose remaining lifetime
  silently shortened must still refresh on time [D v16 p. 31–32 + P] —
  and emits `TokenChanged` **only when the token text actually changed**
  (a re-authentication on the same token persists nothing and must not
  look like a rotation) [P]. `unsecurePass`, when present, refreshes the
  weak-password flag (§4.1) [D p. 30 + P].
* A bare-string reply carries no `validUntil`: the stored expiry stands
  and the next refresh point is computed from it (§4.6) [P].

4.6 **Refresh policy** [P built on D]:

* **delay** = `min(0.9 × remaining_lifetime, TOKEN_REFRESH_MAX_DELAY)`
  with `TOKEN_REFRESH_MAX_DELAY` = 1 day, evaluated on injected clock
  values (no timers live in the protocol layer); the 0.9 margin and the
  one-day cap follow the shipped rule of Loxone's own client
  (`modules/TokenHandler.js`, `MAX_REFRESH_DELAY` = 1 day, `delta * 0.9`)
  [X];
* **unknown lifespan refreshes now:** a `validUntil` that is missing,
  already passed or not a number gives the named minimum
  `TOKEN_REFRESH_MIN_DELAY` (0.5 s) instead — Loxone's own client's
  "lifespan unknown, try to refresh right away" case [X,
  `modules/TokenHandler.js` `_startKeepAlive`] [X + P]. The delay is
  never negative and never a timer in this layer;
* **one fresh key first:** the refresh command is preceded by its own
  `getkey` (§4.4a) — a refresh hours after the login on the login's key
  is the exact case that produced false dead tokens [D v16 p. 31–32 + X];
* command: `jdev/sys/refreshjwt/{tokenHash}/{user}`, sent on `fenc`
  (§7.6) [D v16 p. 31 + P]; a successful refresh yields a new `token`,
  `validUntil` and `unsecurePass` [D p. 31], the machine stores them and
  emits `TokenChanged` (a successful refresh always changes the token
  text, so the event is unconditional there) [P + D p. 31];
* **failures split in two kinds, and only one of them can lose a token:**
  * an answered `401`/`477` with a still-fresh key, **or a second `401`
    after the stale-key retry of §4.4a is itself answered `401`**, → the
    dead-token branch of §4.7;
  * everything else — timeout, socket close, `400`, `420`, any other
    code — **keeps the stored token**, increments `refresh_failures`, and
    retries at the next computed point. After
    `TOKEN_REFRESH_MAX_FAILURES` (3) consecutive such failures the
    machine fails the attempt with reason `token-refresh-failed` and
    **the token is kept**; the transport reports this as a
    connection-class failure (`RECONNECTING`) and **never** as
    `AUTH_REQUIRED`, because no reply in that set says the credentials
    are wrong (§4.10, row `refreshing.failures-exhausted`) [P];
* it **never** sends `killtoken` after a failed refresh [P —
  AGENTS/contract invariant "never kill after a refresh failed for
  connection reasons"; Loxone's own client states the same rule for
  connection errors during refresh, although it *does* kill on an
  answered refresh error [X, `modules/TokenHandler.js`
  `_handleRefreshFailed`] — this library keeps the token in both cases
  and lets §4.7 decide on the answered codes] [P];
* a socket close while a refresh is in flight counts as one failure and
  returns the machine to `IDLE` with the token kept [P];
* delay, cap, minimum and failure counter are pure functions of injected
  values and are pinned by `vectors/auth-machine.json`
  (`am-refresh-delay-*`);
* refresh timing on the house (permission 4, cadence, zero-pad commands
  accepted) is **LC-A.4-1**.

4.7 **Invalid-token policy — one rule, one table, identical to the
diagram of §1.** Applies to `checktoken`, `authwithtoken` and
`refreshjwt` [P]:

| reply | reading | token | next step |
|---|---|---|---|
| `401`, key older than `TOKEN_KEY_MAX_AGE`, retry not yet used | the one-time key expired, not the token (§4.4a) | **kept** | fresh `getkey`, same command retried once |
| `401` with a still-fresh key, or a second `401` after that retry | token dead | **dropped, never killed** | exactly one password login in this pass (`LoxoneTokenError` recorded, not raised past the machine) |
| `477` | "invalid token" in Loxone's own client [X]; whether firmware 17 ever sends it is **LC-A.2-1**, so this member stays marked unverified and this table is the single place to extend it | **dropped, never killed** | exactly one password login |
| any other code (`400`, `403`, `420`, `423`, `429`, `500`, `503`, `901`, …), a timeout or a close | nothing in this set says the token is invalid | **kept** | the pass fails as **retryable** — `token-command-refused`, timeout or connection — and the transport reconnects |

* A `401` during a **password** login (no token in flight) is rejected
  credentials: the password error, not the token error (§3.4 for the
  mis-cased-user trap).
* Dropping is local only. No branch here implies `killtoken` (§4.8) [P].
* The diagram of §1 and the table of §4.10 restate exactly these four
  rows; a change lands in all three places, which is why
  `vectors/auth-machine.json` pins each one (WP-R §5.3, stated twice).

4.8 **Kill policy.** `killtoken` is sent **only** when the user removes
the integration — never on reload, never on errors, never after failed
refreshes [P — owner decision D7]. Documented form
`jdev/sys/killtoken/{tokenHash}/{user}`, `tokenHash = HMAC(key, token)`
[D v16 p. 32], on `fenc` (§7.6), **immediately preceded by its own
`getkey`** like every other token command (§4.4a) — the machine never
reuses the key it authenticated or refreshed with, so the old "if the
process lost the exchange key, run one `getkey2` first" escape hatch is
gone [D p. 32 makes the hash mandatory + X + P]. Whether the server also
requires (or merely tolerates) the raw-token form for JWTs is **F#12** —
the command builder is the one call site. Any reply code completes the
kill **on our side** (`Code 200` proves nothing [O]): the local token
copy is discarded and `TokenKilled` is emitted; kill is best-effort and
a transport log records the failure at most [P].

4.9 **Supported firmware floor: 10.2.** Token acquisition over this
transport exists only as `getjwt`, and JSON Web Tokens arrived in 10.2
[D v16 p. 4, 29]. The machine therefore has **no pre-JWT path**: `gettoken`
acquisition is not specified at all, and the pre-JWT `refreshtoken`
command is **removed** from the builders — its trailing-slash shape was
[I], sourced only from an old-client behaviour note, and Loxone's own
client's pre-JWT refresh form carries no trailing slash at all [X,
`vendor/Commands.js` `TOKEN.REFRESH`]. A Miniserver whose bootstrap
reports firmware below 10.2 is reported **unsupported** before the
socket opens, carrying the firmware string it came from [P — a floor the
library states beats a token path that cannot work; the bootstrap
version field is `jdev/cfg/apiKey`, D v16 p. 8 step 1].
**Owner decision (default written here):** a lower floor needs a
specified `gettoken` acquisition (command form, slots, reply shape,
hashing) — until that exists, 10.2 stands. **LC-R.2a-2** is withdrawn as
"path removed" with a dated note under the entry; its id is never
reused. The structure floor is `structure.md`'s and takes the same 10.2
(WP-F.9).

4.10 **The state machine: transition table.** A pure function over
(state, input, injected now) with action outputs [P].

* **Inputs** are: a parsed LL reply classified by its command word
  (§7.4) plus its code, a clock value (the refresh point computed by
  §4.6), a socket event (`close`, carrying the close code when there is
  one, §8.1), a `timeout` for the outstanding command, and the two
  requests the upper layer makes (`start`, `kill`). The machine never
  reads a clock or a socket [P].
* **States** (nine): `IDLE` (start or socket closed), `KEY_EXCHANGE`,
  `TOKEN_KEY` (the fresh `getkey` of §4.4a is outstanding, with its
  `purpose` and `key_issued_at`), `TOKEN_CHECK` (`checktoken` **or**
  `authwithtoken` outstanding), `GET_KEY` (`getkey2` for a password
  login), `ACQUIRING` (`getjwt` outstanding), `AUTHENTICATED`,
  `REFRESHING`, `FAILED` (terminal for this attempt; retry policy is the
  transport's). Versus the seven states of the R.2a draft, `TOKEN_KEY`
  and `ACQUIRING` are new and `TOKEN_CHECK` now covers both token
  commands [P — S-14 needs a state per key request].
* **Per-pass counters**, all reset at `start`: `stale_key_retry_used`
  (per outstanding command, §4.4a), `refresh_failures` (§4.6),
  `password_logins` (§4.7, at most one).
* **A reply that is not outstanding is not an input.** A reply whose
  command word addresses nothing outstanding **and is not an auth word**
  never reaches the machine (transport §4.2, unsolicited-reply
  diagnostic); a reply whose word **is** an auth word — whether it belongs
  to a *different* state's command or nothing is outstanding for it at all
  (§4.10 row `authenticated.stray-reply`, defence-in-depth for a transport
  that forwards) — is dropped with reason `reply-in-wrong-state` and
  changes nothing — one reply never fires another command's handler [P].
* **`close`** returns the machine to `IDLE` with the token kept and a
  connection-class failure, except the fatal codes 4003/4006 (§8.1),
  which land in `FAILED` and are never retried [P — AGENTS hard rule].

| id | state | input | next state | actions | reason / class |
|---|---|---|---|---|---|
| `idle.start` | IDLE | `start` (token or password) | KEY_EXCHANGE | send `keyexchange` plain | — |
| `keyexchange.200-token` | KEY_EXCHANGE | `keyexchange` 200, stored token present | TOKEN_KEY | send `getkey` plain, purpose `token-auth` | — |
| `keyexchange.200-password` | KEY_EXCHANGE | `keyexchange` 200, no token | GET_KEY | send `getkey2/{user}` plain | — |
| `keyexchange.401` | KEY_EXCHANGE | `keyexchange` 401 | FAILED | fail the pass; no in-pass retry, no re-fetch here (§2.5, §2.6) | `public-key-stale`, auth class |
| `keyexchange.other` | KEY_EXCHANGE | 400 / 404 / other code | FAILED | fail the pass | `keyexchange-rejected`, connection class |
| `keyexchange.timeout` | KEY_EXCHANGE | timeout | FAILED | fail the pass | `timeout`, connection class |
| `keyexchange.close` | KEY_EXCHANGE | close | IDLE | fail the pass, token kept | `connection-lost`, connection class |
| `token-key.200-token-auth` | TOKEN_KEY | key reply 200, purpose `token-auth` | TOKEN_CHECK | send `authwithtoken` **fenc**; store `key_issued_at = now` | — |
| `token-key.200-check` | TOKEN_KEY | key reply 200, purpose `check` | TOKEN_CHECK | send `checktoken` **fenc** | — |
| `token-key.200-refresh` | TOKEN_KEY | key reply 200, purpose `refresh` | REFRESHING | send `refreshjwt` **fenc** | — |
| `token-key.200-kill` | TOKEN_KEY | key reply 200, purpose `kill` | IDLE | send `killtoken` **fenc**; discard the local token, emit `TokenKilled` | — |
| `token-key.other` | TOKEN_KEY | 401 / 400 / other code | FAILED | fail the pass, token kept | `key-request-rejected`, connection class |
| `token-key.timeout` | TOKEN_KEY | timeout | FAILED | fail the pass, token kept | `timeout`, connection class |
| `token-key.close` | TOKEN_KEY | close | IDLE | fail the pass, token kept | `connection-lost`, connection class |
| `token-check.200-check` | TOKEN_CHECK | `checktoken` 200 (object value) | TOKEN_KEY | store `validUntil`; send `getkey` purpose `token-auth` | — |
| `token-check.200-auth-envelope` | TOKEN_CHECK | `authwithtoken` 200, object value | AUTHENTICATED | update expiry from `validUntil`; refresh the weak-password flag; emit `TokenChanged` only if the token text changed (§4.5) | — |
| `token-check.200-auth-bare-string` | TOKEN_CHECK | `authwithtoken` 200 as a bare JSON string | AUTHENTICATED | accepted **[I]** variant (LC-F.6-1): keep the stored expiry, no `TokenChanged` (same token text) | — |
| `token-check.401-stale-key` | TOKEN_CHECK | 401, `now − key_issued_at > TOKEN_KEY_MAX_AGE`, retry unused | TOKEN_KEY | fresh `getkey` for the same purpose, retry that command **once**; token kept | §4.4a, LC-F.7-1 |
| `token-check.401-fresh-key` | TOKEN_CHECK | 401 with a fresh key, or a second 401 | GET_KEY | **drop** the token (never kill), send `getkey2/{user}` — the one password login of §4.7 | `token-invalid`, recorded |
| `token-check.477` | TOKEN_CHECK | 477 (unverified member, LC-A.2-1) | GET_KEY | as the row above | `token-invalid` |
| `token-check.400` | TOKEN_CHECK | 400 | FAILED | token **kept**, fail retryable | `token-command-refused`, connection class |
| `token-check.other` | TOKEN_CHECK | 403 / 420 / 423 / 429 / 500 / 503 / 901 / other | FAILED | token **kept**, fail per §8.2 | `token-command-refused`, per §8.2 |
| `token-check.timeout` | TOKEN_CHECK | timeout | FAILED | token kept | `timeout`, connection class |
| `token-check.close` | TOKEN_CHECK | close | IDLE | token kept | `connection-lost`, connection class |
| `get-key.200` | GET_KEY | `getkey2` 200 | ACQUIRING | hash with the reply's `hashAlg` (§3.2); send `getjwt` **fenc** | — |
| `get-key.hash-alg-unknown` | GET_KEY | 200 with `hashAlg` ∉ {SHA1, SHA256} | FAILED | fail the attempt (§3.1a) | `hash-alg-unsupported`, auth class |
| `get-key.other` | GET_KEY | 401 / 400 / other code | FAILED | fail the pass | `key-request-rejected`, connection class |
| `get-key.timeout` | GET_KEY | timeout | FAILED | fail the pass | `timeout`, connection class |
| `get-key.close` | GET_KEY | close | IDLE | fail the pass | `connection-lost`, connection class |
| `acquire.200` | ACQUIRING | `getjwt` 200 | AUTHENTICATED | store token, `validUntil`, `hashAlg`, `unsecurePass`; emit `TokenChanged`; weak-password warning when flagged | — |
| `acquire.401` | ACQUIRING | 401 | FAILED | fail the attempt | `credentials-rejected`, auth class |
| `acquire.400` | ACQUIRING | 400 | FAILED | fail retryable — the documented cause is an **unencrypted** `getjwt` (§1.1), so this row also means the builder regressed | `token-acquisition-refused`, connection class |
| `acquire.403` | ACQUIRING | 403 | FAILED | fail the attempt | `token-rights-denied`, auth class |
| `acquire.420` | ACQUIRING | 420 (auth deadline, §1.2) | FAILED | fail retryable, reconnect | `auth-deadline`, connection class |
| `acquire.other` | ACQUIRING | any other code | FAILED | fail retryable | `token-acquisition-refused`, connection class |
| `acquire.timeout` | ACQUIRING | timeout | FAILED | fail retryable | `timeout`, connection class |
| `acquire.close` | ACQUIRING | close | IDLE | fail the pass | `connection-lost`, connection class |
| `authenticated.refresh-due` | AUTHENTICATED | clock: refresh point reached (§4.6) | TOKEN_KEY | send `getkey`, purpose `refresh` | — |
| `authenticated.check-requested` | AUTHENTICATED | upper layer asks for a token check | TOKEN_KEY | send `getkey`, purpose `check` — only ever legal here (§4.4) | — |
| `authenticated.kill-requested` | AUTHENTICATED | the user removed the integration (§4.8) | TOKEN_KEY | send `getkey`, purpose `kill` | — |
| `authenticated.close-fatal` | AUTHENTICATED | close 4003 or 4006 | FAILED | never retried (§8.1) | `user-blocked` / `user-disabled`, fatal |
| `authenticated.close` | AUTHENTICATED | any other close | IDLE | token kept, reconnect | `connection-lost`, connection class |
| `authenticated.stray-reply` | AUTHENTICATED | any auth reply with nothing outstanding | AUTHENTICATED | diagnostic only (§4.10 rule above) | `reply-in-wrong-state` |
| `refreshing.200` | REFRESHING | `refreshjwt` 200 | AUTHENTICATED | store new token, `validUntil`, `unsecurePass`; emit `TokenChanged`; `refresh_failures = 0` | — |
| `refreshing.401-stale-key` | REFRESHING | 401, key older than `TOKEN_KEY_MAX_AGE`, retry unused | TOKEN_KEY | fresh `getkey`, retry the refresh once; token kept | §4.4a, LC-F.7-1 |
| `refreshing.401-fresh-key` | REFRESHING | 401 with a fresh key, or a second 401 | GET_KEY | drop the token (never kill), one password login (§4.7) | `token-invalid` |
| `refreshing.477` | REFRESHING | 477 (LC-A.2-1) | GET_KEY | as the row above | `token-invalid` |
| `refreshing.fail-reply` | REFRESHING | 400 / 420 / other code | AUTHENTICATED | token kept, `refresh_failures += 1`, retry at the next point | `token-refresh-failed` (counted) |
| `refreshing.fail-timeout` | REFRESHING | timeout | AUTHENTICATED | token kept, `refresh_failures += 1` | `timeout`, connection class |
| `refreshing.fail-close` | REFRESHING | close | IDLE | token kept, `refresh_failures += 1` | `connection-lost`, connection class |
| `refreshing.failures-exhausted` | REFRESHING | `refresh_failures == TOKEN_REFRESH_MAX_FAILURES` | FAILED | fail the attempt with the token **kept**; the transport reports `RECONNECTING`, **never** `AUTH_REQUIRED` (§4.6) | `token-refresh-failed`, connection class |
| `failed.new-pass` | FAILED | the transport starts a new pass | IDLE | reset the per-pass counters | — |
| `failed.any-other` | FAILED | any other input | FAILED | diagnostic only | — |

Every row is a case in `vectors/auth-machine.json`, and five cases pin the
distinctions a single row folds up: the fatal close codes 4003 and 4006
spelled separately (the table folds them into `authenticated.close-fatal`),
the missing-`hashAlg` default of §3.1a, and the used-up stale-key retry of
§4.4a on the authentication side **and** on the refresh side
(§4.7 row 2 is one rule for both) [P — a §4.6 that contradicts §4.7 here is
exactly the two-statements-of-one-token-rule defect this section exists to
remove]. `vectors/auth-machine.json` also carries the pure decisions —
`am-refresh-delay-*` (§4.6) and `am-rotation-*` (§5.2) [P — S-19: a state
machine with no pinned transition is a sketch].

## 5. Salts (per-message, distinct from the challenge salt)

5.1 After the key exchange the client generates a random **message
salt** — a short hex string (Loxone's own client uses 2 random bytes →
4 hex digits [X, `generateSalt`]) — and prepends `salt/{salt}/{cmd}` to
every encrypted plaintext [D v16 p. 9 step 8, p. 26 step 4]. This salt
is **not** the `getkey2`/`getvisusalt` challenge salt [D v16 p. 26 step
3 note].

5.2 Rotation uses the in-plaintext re-salt command
`nextSalt/{prevSalt}/{nextSalt}/{cmd}` [D v16 p. 9, "Update the {salt}"].
Rotation is a **pure decision** on connection state — `rotate_now(salt_age,
commands_since_salt, socket_open) → bool` — never a side effect [P]. The
named constants and the order of the checks are:

1. `socket_open` is false → **never rotate**; the salt and its counters
   stay exactly as they are (deciding before the socket check would burn
   a rotation the server never saw — transport §5.5) [P];
2. `salt_age >= SALT_MAX_AGE` (1 h) → rotate. The hour is the
   salt-change rule of Loxone's own client, `modules/WebSocket.js`
   `_getEncryptedCommand` [X];
3. `commands_since_salt >= SALT_MAX_COMMANDS` (100, tunable) → rotate
   [P — client policy, the count is an additional bound, not the
   primary one];
4. otherwise → do not rotate.

A rotation is consumed only when the command that carries it is
actually built, and a reconnect starts a fresh salt and fresh counters
with the fresh key exchange [P]. `vectors/auth-machine.json`
(`am-rotation-*`) pins the four cases: under the hour, at the hour, at
the count limit, and a closed socket.

5.3 The salt, like every auth artefact, never appears in a log line, an
exception message or a repr [P — redaction rules are the shared
redaction module's, referenced here].

## 6. Secured commands (visualisation password)

6.1 Flow for controls flagged *secured*: state changes ride

```
jdev/sys/getvisusalt/{user}          (plain; answers {key, salt, hashAlg})
visuHash = UPPER( hashAlg("{visuPassword}:{salt}") )
secHash  = hex( HMAC-{hashAlg}(key = bytes.fromhex(key), msg = visuHash) )
jdev/sps/ios/{secHash}/{uuid}/{action}     (encrypted command, §7.6)
```

[D v16 p. 14 — the document's own five steps]. Note the chain has **two
HMAC inputs of different shape than the login chain**: the HMAC message
here is the bare `visuHash`, not `user:hash` [D p. 14]. The `ios`
command rides **`enc`**, not `fenc` (§7.6): the secret is the hash in the
request, and the reply value is the control's state, not a credential
[D p. 14 + X + P]. `jdev/sys/getvisusalt` is one of the four plain
commands (§1.1) [D p. 14 + P — the document's sequence sends it before any
session key exists; no [X] is available, because the other client this
spec cites never sends that command].

6.2 `Code 200` means the password was right and the command executed;
**`Code 500` means the visualisation password was wrong** — the machine
maps it to the secured-password error, distinct from the command
rejected error [D v16 p. 14]. `Code 200` still proves nothing about the
actuator state — read back [O].

6.3 `jdev/sps/checkuservisupwd/{hash}` validates a password **without
acting** (firmware ≥ 16.0) [D v16 p. 14 + revision history 16.0]; the
auth machine itself never sends it — configuration flows do [P]. It
embeds a hash derived from the visualisation password, so it rides
**`enc`** like `ios` (§7.6) [P — the hash must not travel in clear; the
reply is a code, so response encryption buys nothing].

6.4 **The secured-command queue** (owned jointly with the transport:
the queue's *rules* are protocol behaviour and are specified here) [P]:

* the queue stores *requests* (uuid, action, secured-password handle),
  never half-built commands, because the hash exists only once the salt
  reply lands;
* **one `getvisusalt` round-trip per command; exactly one reply
  releases exactly one queued entry** — draining several entries on one
  reply is a named historical defect (a failed "open gate" replayed
  later as a "disarm") and must fail a conformance test [P];
* **no late commands**: an entry whose age at its release moment has
  reached or exceeded `SECURED_COMMAND_TIMEOUT` (30 s) is dropped with
  the expired error — a
  gate must not act long after the user gave up [P — safety policy, the
  constant is tunable];
* a failed or unusable salt reply fails **its own entry only** (reasons
  `salt-rejected`, `salt-unusable`), never the queue [P];
* the visualisation password belongs to the *user*; the *secured* flag
  belongs to the control [R — the Config reverse-engineering note on
  secured controls, sections 1 and 3]. The password never appears in a
  `repr`, log or error message [P].

6.5 Corpus conformance shape (contract-gate item CG-4, confirming the
corpus schema as spec): a recorded secured command's wire line must
either address `jdev/sps/io/{uuid}/…` or use the `{hash}` placeholder in
the `ios` position — the schema file `schema/corpus-v1.json` stays the
authority and this paragraph exists so corpus authors learn the rule
here [P].

6.6 **Secured details** (`jdev/sps/io/{uuid}/securedDetails`, requested
encrypted — **`fenc`**, §7.6) return stream credentials for intercoms
and audio zones, which is exactly why the response value is encrypted
too: with plain `enc` the credentials would leave the Miniserver in clear
on a Gen 1 socket [D v16 p. 27 + P]; the result is never logged,
serialised or cached beyond the session (owner contract decision 1)
[D + P — consumed by the session layer, builder lives here].

## 7. Command encryption

7.1 AES-256-CBC with the session `key` and `iv` negotiated once per
socket via §2: 32-byte key, 16-byte IV, **zero-byte padding** on the
client cipher [D v16 p. 26 cipher table: "CBC, ZeroBytePadding"]. There
is **no per-message IV on the wire** — the IV is the exchanged one [D
v16 p. 27, websocket steps 1 and 4: encrypt/decrypt with "the key, iv
and salt negotiated during the websocket connection establishment"]
[P].

7.2 **The encrypted-command plaintext — this section is its single
owner.** [D v16 p. 26 step 4, p. 27 websocket steps 1–3]

```
plaintext = "salt/{salt}/{command}"
cipher    = base64( AES-256-CBC(zeropad(plaintext)) )
wire      = "jdev/sys/" + ("enc" | "fenc") + "/" + percent_encode(cipher)
```

* **No terminator.** The plaintext is exactly the salted command: no NUL
  byte, no newline, nothing appended before the zero padding [D v16
  p. 26–27, whose worked example is `salt/{salt}/{cmd}` with `{cmd}` =
  `jdev/sps/io/AI1/on` — a bare command; X — `vendor/CryptoAdapter.js`
  `aesEncrypt` pads with CryptoJS `ZeroPadding`, which appends padding
  bytes and nothing else]. `transport.md` §5.6 points here and states no
  rule of its own.
* **The flip is one line in one helper.** The terminated form stays
  reachable as a single named switch in the encrypted-command builder
  (`encrypted_command(..., nul_terminated=False)` — the keyword default
  is the whole decision, and that builder is the only place the two
  forms differ), together with **LC-R.2d-1** [P]. *Owner decision:* if
  the terminated form is to ship, that default becomes `True` and no
  other rule in this file moves.
* **Why the live check needs an aligned plaintext:** with zero padding,
  a plaintext and that plaintext plus one NUL encrypt identically unless
  the plaintext is a multiple of 16 bytes — pinned by `vectors/
  crypto.json` (`aes-256-cbc-unaligned-nul-same-as-stripped`,
  `aes-256-cbc-aligned-plaintext-no-terminator`,
  `aes-256-cbc-aligned-plaintext-with-nul`) [P].
* `zeropad` appends zero bytes until the length is a multiple of 16; an
  already aligned plaintext gains **nothing** (PKCS#7 would add a whole
  block — the difference the aligned vectors pin) [D p. 26 + X].
* `jdev/sys/fenc/{cipher}` is identical except that the Miniserver
  AES-encrypts its **response value** too [D v16 p. 27]; §7.6 decides
  which commands use which form, §7.7 decrypts the reply.
* The `enc`/`fenc` cipher is percent-encoded on the way out (§7.2 wire
  line) [D v16 p. 27 step 2 + X — `getLxAesEncryptedCmd` encodes the
  base64]; the base64 of the **key exchange** is not (§2.4a).
* The HTTP-only `?sk=` session-key append variant [D p. 27 steps 10–12]
  belongs to the HTTP layer, not this socket spec. Icons, files and
  statistics are not encryptable commands [D v16 p. 26].

7.3 **Padding: zeros out, tolerant back.** Outgoing: zero padding only
[D p. 26 + X — `vendor/CryptoAdapter.js` uses ZeroPadding for encrypt
and decrypt]. Incoming: the reply-side acceptance point is one named
function, `strip_reply_padding`, and the encrypt path must never call it
[P]. What it accepts is **this library's tolerance [P], not another
client's behaviour**: it removes trailing NUL bytes and a well-formed
PKCS#7 pad — "PKCS#7 over NUL" included, i.e. a buffer that was
zero-padded and *then* PKCS#7-padded — so that all three shapes resolve
to one plaintext. Loxone's own client strips **zero padding only** (its
decrypt path uses `ZeroPadding`) and pads a short final block: the
PKCS#7 half of this rule therefore has no [X] behind it, and the earlier
[X] tag here was an over-claim [P]. The strips run at most twice, so a
plaintext that legitimately ends in pad-shaped bytes is not eaten twice
[P].

* **Short final block:** right-pad the **ciphertext** with zeros to the
  AES block size (16 bytes) before decrypting — the old-build workaround
  Loxone's own client applies [X, `checkBlockSize`, whose comment cites
  an old-server bug]. That client measures the shortfall in *hex
  characters*, which pads to 8 bytes; the rule here is the stricter one
  [X + P].
* Every accepted shape is pinned by `vectors/crypto.json`
  (`aes-256-cbc-decrypt-*`), each computed with `openssl` and confirmed
  by decrypting it back [P]. **LC-A.4-1** remains the check that
  observes which padding firmware 17 really sends.

7.4 **Extracting the command word — the algorithm.** The reply's
`control` field is a path echo, and reply routing keys the whole auth
machine on it. `command_word_of_control(control)` is the single
extraction point; the transport's correlation key (§7.4a) is built from
the same call [P]. Steps, applied in order:

1. **Strip envelopes.** Optionally remove a leading `salt/<hex>/`; then,
   if the next segment is `nextsalt`, remove it **and its two hex
   segments** (`nextSalt/<prev>/<next>/`) and continue with what follows,
   because that envelope wraps the real command [D v16 p. 9 "Update the
   {salt}", p. 26 step 4]. Envelopes are optional: routing never depends
   on one being present [P].
2. **Strip a leading `j`** from the remaining path — the document states
   the answer carries `dev` where the client sent `jdev` [D v16 p. 13],
   and the repository's corpus sample also shows the `jdev` echo, but
   that sample is hand-built (`"source": "synthetic"`), so
   accept-both is [P] while the `dev/` spelling is the documented one
   [D + P]. Routing never depends on which arrives (protocol spec §6.8).
3. **`dev/<area>/<word>/…`** (three or more segments): the word is
   **segment 3**, lower-cased — `getkey2`, `keyexchange`, `enc`, `io`,
   `ios`, `enablebinstatusupdate`, `loxappversion3`. Segments 1–2 (`dev`
   and `sys`/`sps`) are never routing material.
4. **An un-prefixed command** (fewer than three segments, or a first
   segment that is not `dev`): the word is **segment 1**, lower-cased —
   `authwithtoken/{hash}/{user}` → `authwithtoken` [D v16 p. 31].
5. **Nothing usable** (empty, or envelopes only) → error
   `unroutable-control`: the reply addresses nothing and is handled as
   transport §4.2's unsolicited-reply diagnostic [P].
6. Words and routes are case-insensitive, path **arguments** are not
   [O]; the returned word is always lower-case so one constant set
   (§7.5) serves every spelling. `getkey` and `getkey2` are **different**
   words: extraction compares segment text, never a prefix.

7.4a **The correlation key the transport matches on.** Routing on the
word alone collapses commands that must not collapse, so the key is [P]:

| command | correlation key | note |
|---|---|---|
| `io` | `io:<uuid>` | uuid = segment 4, lower-cased (`dev/sps/io/{uuid}/{action}`) |
| `ios` | `ios:<uuid>` | `dev/sps/ios/{hash}/{uuid}/{action}` — the **hash segment is a secret**: never part of the key, never logged, never returned in an error or a repr (§9.1) |
| `enc`, `fenc` | `enc`, `fenc` | the outer echo names no inner command — fallback below |
| every other word | the word alone | `keyexchange`, `getkey`, `getkey2`, `getvisusalt`, `getjwt`, `checktoken`, `authwithtoken`, `refreshjwt`, `killtoken`, `enablebinstatusupdate`, `loxappversion3`, … |

* Two outstanding commands sharing one key resolve **in send order
  (FIFO)** [P — transport §4.2 owns the queue].
* **Outer-echo fallback.** If an encrypted command's reply echoes the
  outer route (`dev/sys/enc/{cipher}`) instead of the inner command, the
  word is `enc`/`fenc` and identifies nothing: the transport resolves it
  FIFO among the outstanding **encrypted** commands and classifies it
  with the request side's knowledge of what it sent (§7.5) [I —
  unrecorded by this library: **LC-F.7-2**]. A client must never
  *require* the inner echo [P].
* Every shape listed under S-13 of the review is pinned by
  `vectors/auth-commands.json` (`routing-*`, `correlation-*`).

7.5 Auth-command replies (§1 command set + `keyexchange`) are consumed by
the auth machine and are **never** forwarded to subscribers and never
logged unredacted [P — contract v1 invariant; protocol spec §6.9]. The
word set is protocol spec §6.9's, matched against §7.4's extracted word.
When an encrypted auth command echoes only the outer `enc` route, the
classification comes from the **outstanding request**, not from the
echo: the transport knows what it sent under that key, so an encrypted
`authwithtoken` stays invisible to subscribers whichever echo arrives
[P — same open check as §7.4a, **LC-F.7-2**].

7.6 **Which command travels in which form.** **Every command whose reply
carries a secret rides `fenc`, every command whose request carries a
secret rides at least `enc`, and only `keyexchange`, `getkey`,
`getkey2` and `getvisusalt` travel plain — over `ws` and over `wss`
alike.** [P, built on D v16 p. 27 and X]

| form | commands | why |
|---|---|---|
| `fenc` (request **and** response value encrypted) | `getjwt`, `refreshjwt`, `checktoken`, `authwithtoken`, `killtoken`, `securedDetails` | their **replies** carry a token, a new token, a token's expiry, or stream/SIP credentials; with `enc` "only the command itself is encrypted" [D v16 p. 27], so those values would leave the Miniserver in clear on a plain `ws` Gen 1 socket [D p. 27 + X — Loxone's own client sends the token commands with request **and** response encryption, `EncryptionType.REQUEST_RESPONSE_VAL` in `modules/WebSocket.js` / `modules/TokenHandler.js` + P] |
| `enc` (request only) | `ios`, `checkuservisupwd`, and ordinary commands the transport chooses to encrypt | the secret (the secured-command hash) is in the **request**; the reply is a state value or a code [D v16 p. 14 + X — Loxone's own client's default for ordinary commands is request-only encryption + P] |
| plain | `keyexchange`, `getkey`, `getkey2`, `getvisusalt` | they must work before any key exists, and none of them carries a credential of its own: the key exchange carries an RSA-encrypted blob and the two challenge commands answer a nonce [D v16 p. 8–9, 14, 26–27 + X `keyexchange` and `getkey` on the password path + **P** `getkey2` and `getvisusalt` — see the bullet below] |

* **`getkey2` in the clear is a named decision of this library [P], not
  Loxone's practice, and it is the one place this table deliberately
  differs from that client.** Loxone encrypts `getkey2` with request **and**
  response value (`TokenHandler._requestUserSalt`), because that reply
  carries the user salt and the one-time key that together protect the
  password hash from anyone reading the socket. We do not follow, for two
  stated reasons: that pair is **single-use and per-session** — a captured
  `getkey2` reply lets nobody log in later, because the next session asks
  for a fresh key and salt — and the value an attacker would actually want,
  the login hash built from it, rides `fenc` and never appears in clear [P].
  The residual exposure is an observer **inside the same session**, who sees
  nonce material that is spent by the time the session ends. *Owner flag:*
  if Loxone's posture is preferred, `getkey2` moves to the `fenc` row of
  this table and its reply is decrypted by §7.7 — one cell plus that parse
  step; no other rule in this file moves.
* `getvisusalt` is plain because the document's own visualisation-login
  sequence sends it before any session key exists [D v16 p. 14]; that client
  never sends the command, so its form here is [D] and [P] only, never [X].

* `keepalive` and the structure download are not auth commands and stay
  where the transport spec puts them [P].
* **Never** encrypt what the document excludes: icons, files,
  `LoxAPP3.json` (which supports `enc` only) and statistics [D v16
  p. 26].

7.6a **Policy over TLS (`wss`)**: the same table, unchanged [P]. Reasons:
Loxone lifted the *mandatory* application-layer encryption for token
acquisition since 11.2 under TLS [D v16 p. 3, p. 29], but the same
document family still states that **older firmware (before 11.2.10.22)
requires application-layer encryption for token commands even when TLS is
in place** [D v16 p. 14], and the library cannot assume a generation
before it has talked to it. One table over both transports is also the
only version that cannot silently downgrade a `wss` session's token
replies to clear. Cost: one extra AES pass per auth command, which the
Gen 2 hardware absorbs [P].

7.7 **Decrypting an `fenc` reply value.** [D v16 p. 27 websocket step 4]

1. take the LL reply's `value` as text: **plain base64**, not
   percent-encoded [I — same observation and same live check as §7.4,
   **LC-R.2a-1**]; additionally accept a percent-encoded value and decode
   it first, since mirroring the outbound URI-Component-Encode step
   inbound is a shape another implementation could produce [P];
2. base64-decode;
3. if the final block is short, right-pad the ciphertext with zeros to
   the block size (§7.3) [P + X];
4. AES-256-CBC decrypt with the **session key and iv of §2** — there is
   no per-message iv on this socket [D v16 p. 27 websocket step 1];
5. `strip_reply_padding` (§7.3); the result is the very value the
   command would have answered in clear, and it parses under the same
   rules as a clear reply (protocol spec §6), so an object value stays
   an object value [P].

A value that is not valid base64, or whose plaintext nothing in §7.3
accepts, is the protocol error `fenc-reply-unusable`: it never becomes an
empty success [P]. A `401` *on the request* keeps its documented meaning
"could not decrypt" [D v16 p. 27 step 14] — which is also why the key
exchange must be the first thing on the socket (transport §3.2).
Vectors: `vectors/crypto.json` (`aes-256-cbc-decrypt-*`).

## 8. Close codes and error codes

8.1 Websocket close codes [D v16 p. 9 (4003), p. 35 (4004–4008)] and the
policy of this library [P — the policy column is contract v1, the code
meanings are Loxone's]:

| Code | Meaning [D] | Library policy [P] |
|---|---|---|
| 4003 | blocked after too many failed logins; the socket closes right after opening | **fatal, never retried** — retrying extends the lockout; reauthentication flow (user-blocked) |
| 4004 | some user was changed | silent reconnect + token check |
| 4005 | the connected user was changed | silent reconnect + token check |
| 4006 | the connecting user is disabled | **fatal, never retried**; reauthentication flow (user-disabled) |
| 4007 | a firmware update is running | back off and reconnect; do not reauthenticate |
| 4008 | no event slot free for this session | back off; surface the slots-exhausted event; keep trying |

The two codes that must **never** be retried are **4003 and 4006** [P —
hard rule in `AGENTS.md`]. The meanings are [D]; the *policy* column is
this library's decision (recorded verification debt notes that the
4004/4005/4007/4008 policies have never been exercised on hardware, but
they are client decisions, not hardware claims).

8.2 LL/HTTP codes relevant here [D v16 p. 9, 34]: `400` command before
auth — or, on a token command, "refused, says nothing about the token"
(§4.7); `401` unauthorised, **an encrypted request that failed to
decrypt** [D p. 27 step 14], or the one-time key expired (§4.4a); `403`
insufficient rights; `404` unknown command; `420` authentication timeout
(§1.2); `423` user disabled; `429` brute force; `500` failed — wrong
visualisation password on `ios` (§6.2); `503` restarting; `901`
connection limit. Extra codes handled by Loxone's own client: `477`
invalid token (§4.7) [X].

8.3 An out-of-service header (protocol spec §2.2, identifier 5) and a
`503` mean *restarting*: reconnect with backoff, **do not**
reauthenticate [D v16 p. 20 + P].

## 9. Secrecy invariants (normative across this whole file)

9.1 These never appear in a log line, an exception message, a `repr`, a
diagnostic payload or a subscriber callback: passwords, password/
visualisation hashes, the `ios`/`checkuservisupwd` secured-command hash
(§7.4a), exchange keys and salts, message salts, tokens (`repr` shows
`***`), JWT text, the fetched public key (§2.6), and the
`getkey2`/`getvisusalt` reply contents [P — contract v1 + `LIVE-CHECKS`
redaction discipline].

9.2 The persisted token object carries the token (persistence needs it),
`validUntil`, `hashAlg` and the `unsecurePass` flag — and deliberately
**no password field** [P — contract v1 `TokenData`]. `hashAlg` is not
optional decoration: §4.4a needs it to hash a token command with a key
that arrived without an algorithm. The client identity of §4.3 persists
beside it, so a restart re-uses both [P].

## Improvements (this layer, WP-R §5)

* **Vectors replace earlier known-answer tests.** The A.4-era crypto
  known-answer tests were produced inside the reference project's
  environment and are replaced by `vectors/crypto.json` and
  `vectors/auth-commands.json`, computed only with system `openssl` and
  Python stdlib `hashlib`/`hmac`/`struct` from the documented formulas
  (commands recorded in the R.2a report and in each vector file's
  `note`); `vectors/auth-machine.json` adds the transition and
  pure-decision cases, which need no crypto at all. [P]
* **Diagnostics over logs** (N5): the auth machine returns actions and
  reasons; it never logs. Kill-best-effort reporting travels as an
  action result [P].
* **One place per rule (added by WP-F.7).** The encrypted-command
  plaintext rule lives once, in §7.2, and `transport.md` §5.6 is a
  pointer; the `enc`/`fenc`/plain choice lives once, in §7.6's table,
  which the command builders read as one constant map; the token-code
  reading lives once, in §4.7's table, which §1's diagram and §4.10's
  transitions restate without adding a rule; `command_word_of_control`
  (§7.4) is the only extractor, and the transport's correlation key is
  derived from it rather than parsed a second time [P — WP-R §5.3].
* **One hash chain, one command grammar**: the hash chain (§3.2) exists
  once (one function per step), the wire grammar (§4, §7.2) exists once
  (one builder per command, `nul_terminated` as its only switch); the
  auth command-word set (§7.5) is shared with the LL parser as a single
  constant. These are the shapes stated twice in this layer that R.3
  must generate or pin [P — WP-R §5.3].
* **State table, not folklore**: §4.10 is the machine, and
  `vectors/auth-machine.json` carries one case per row. A transition
  that no vector pins is treated as unwritten [P].
* **Property tests** (WP-R §5.4): for every text under 4 KiB,
  `decrypt(encrypt(t)) == t` under the zero-pad/strip rules; reply
  padding acceptance accepts exactly {NUL, PKCS#7, PKCS#7-over-NUL,
  short-final-block} shapes and raises nothing else; every command
  builder emits a path with the documented slot count for arbitrary
  credential input (no crashes, no unescaped separators); the §7.6 map
  covers every command this file names, so a new command without a form
  fails a test rather than defaulting to plain [P].
* **No clock, no timers** in this layer: refresh cadence (§4.6, including
  the unknown-lifespan minimum) and salt rotation (§5.2) are pure
  functions of injected values, so the cadence is testable without time
  [P].
* **Never-kill invariant made structural**: no code path from the
  refresh or connection-failure branches reaches the kill builder; only
  the explicit entry-removal entry point does (§4.6–§4.8) — a test of
  unreachability, not a comment [P].
* **Marked unknowns**: every rule above that rests on an unrun check is
  tagged with its id (`LC-A.2-1`, `LC-A.4-1`, `LC-A.4-2`, `LC-A.5-1`,
  `F#8`, `F#12`, `LC-R.2a-1`, `LC-R.2d-1`, `LC-F.6-1`, `LC-F.7-1…3`;
  `LC-R.2a-2` is withdrawn, path removed, §4.9); R.3 hardens none of
  them into the public API beyond its named helper.
