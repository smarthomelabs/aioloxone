# Spec — protocol layer: authentication, tokens, secured commands, encryption

Status: R.2 behaviour specification (WP-R §4 R.2a), companion to
[`protocol.md`](protocol.md); tag legend and source definitions are
there. This file specifies the whole authentication surface of the
websocket protocol: key exchange, credential hashing, the token
lifecycle, per-message salts, secured (visualisation-password)
commands, command encryption, close-code policy and the authentication
deadline. Everything is sans-I/O: the machine consumes parsed replies
and injected clock values and emits *actions* (send this command, emit
this event, fail with this error); sockets, timers and persistence
belong to the transport spec [P].

Rules resting on an unrun hardware check carry that check's id; open
questions are named and keep their single switch-point helper.

## 1. Connection sequence (normative order)

```
client                                   Miniserver
  │ jdev/sys/keyexchange/{b64}  ────────▶  (session key RSA-encrypted)
  │ ◀── LL Code 200 ────────────────────   (connection-level ack)
  │ jdev/sys/getkey2/{user}     ────────▶  (plain, like the key exchange)
  │ ◀── {key, salt, hashAlg} ───────────
  │ stored token? yes:
  │   jdev/sys/checktoken/{tokenHash}/{user}   (encrypted)
  │   ├─ success ──▶ authwithtoken/{tokenHash}/{user}  (encrypted)
  │   │                └─ ok ══▶ AUTHENTICATED
  │   └─ 401/477/other ─▶ drop token (never kill), one password login:
  │ no token (or token dead):
  │   jdev/sys/getjwt/{hash}/{user}/{perm}/{clientUuid}/{info}  (encrypted!)
  │     ◀── {token, validUntil, tokenRights, unsecurePass, key}
  │                                   ══▶ AUTHENTICATED (TokenChanged)
  ⋮ clock reaches refresh point ──▶ jdev/sys/refreshjwt/{tokenHash}/{user}
```

1.1 Only `keyexchange` and `getkey2` travel as plain text commands;
`getjwt` **must** be encrypted — a plain `getjwt` is answered `400 Bad
Request` [D v16 p. 30]. `checktoken`, `authwithtoken`, `refreshjwt` and
`killtoken` ride the encrypted command form (§7) [D v16 p. 31 + P].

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

2.3 The public key is fetched over HTTP before the socket (`jdev/sys/
getcertificate` or `jdev/sys/getPublicKey`) [D v16 p. 8–9, 26]. The PEM
arrives between `CERTIFICATE` begin/end markers; what it wraps is a
1024-bit RSA **SubjectPublicKeyInfo** (SPKI), sometimes on one line —
the loader strips markers, decodes base64 and imports SPKI, and rejects
anything that is not SPKI rather than guessing [O — pinned behaviour].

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

2.5 The key-exchange reply is a normal LL reply (`Code 200` on success).
A `401` here means the stored public key is stale — the client must
re-fetch the certificate, not retry blindly [X — the error path of
Loxone's own web client, `modules/WebSocket.js`, records this
diagnosis].

## 3. Credential hashing (per-exchange)

3.1 Challenge. `jdev/sys/getkey2/{user}` (plain) answers — lowercase
`code` dialect — a JSON object with `key` (hex), `salt` (hex) and
`hashAlg` (`"SHA1"` or `"SHA256"`) [D v16 p. 29]. The salt is a **nonce
for this exchange** [D + O — never cache it across exchanges].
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
* `pwHash` is **upper-cased** before it enters the HMAC message; a
  lower-case `pwHash` is rejected by the server [O — regression
  behaviour].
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
| `clientUuid` | a stable client identity UUID, printed with dashes in standard 8-4-4-12 form (the document's example `098802e1-02b4-603c-ffffeee000d80cfd`); not the wire-UUID printable form of the protocol spec §4.2 | D p. 30 |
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

4.3 The client identity is a **freshly generated, then persisted, fixed
UUID v4** owned by this library — deliberately not inherited from any
earlier client's identity, because tokens are looked up per client id on
the Miniserver [D v16 p. 30 + P — decision recorded in the rework plan].

4.4 Re-use. With a stored token, the startup path is `checktoken`
first — "introduced to allow verifying that a token is still valid,
without renewing it" [D v16 p. 31–32] — then `authwithtoken`
(`/tokenHash-or-token/{user}`; **no `jdev/sys/` prefix** — the document's
auth command is literally `authwithtoken/{hash}/{user}` [D v16 p. 31]).
The hash slot of `authwithtoken` is the `tokenHash` of §3.2; since 11.2
the plaintext token is also accepted [D v16 p. 31] — this library always
sends the hashed form [P]. That a restarted client really runs
`keyexchange → getkey2 → checktoken → authwithtoken` without touching
the password is unobserved for a client of this shape: **LC-A.4-2** [I;
helper: the token-check branch of the state machine].

4.5 `authwithtoken` may answer as a bare JSON *string* (the token
itself) instead of an LL envelope; that counts as success [O — protocol
spec §6.4; the state machine's token-auth success is `OK`, a `Code 200`
LL reply, or the bare-string shape].

4.6 **Refresh policy** [P built on D]:

* refresh point = `min(0.9 × remaining_lifetime, 1 day)`, evaluated on
  injected clock values (no timers live in the protocol layer); the
  0.9 margin and the one-day cap follow the shipped rule of Loxone's own
  client (`modules/TokenHandler.js`, `MAX_REFRESH_DELAY` = 1 day,
  `delta * 0.9`) [X];
* command: `jdev/sys/refreshjwt/{tokenHash}/{user}` [D v16 p. 31]; a
  successful refresh yields a new `token`, `validUntil` and
  `unsecurePass` [D p. 31] and the machine emits `TokenChanged` so the
  transport persists the new token;
* a **failed refresh keeps the stored token** and retries at the next
  tick; after **3** consecutive failures (constant
  `TOKEN_REFRESH_MAX_FAILURES`) the machine fails the attempt with the
  token error; it **never** sends `killtoken` after a failed refresh [P
  — AGENTS/contract invariant "never kill after a refresh failed for
  connection reasons"; Loxone's own client logs the same rule on
  connection errors during refresh [X]];
* a socket close while a refresh is in flight counts as one failure and
  returns the machine to idle with the token kept and re-checked on the
  next start [P];
* refresh timing on the house (permission 4, cadence, zero-pad
  commands accepted) is **LC-A.4-1**.

4.7 **Invalid-token policy.** `checktoken`, `authwithtoken` or
`refreshjwt` answered `401` **or `477`** marks the token dead: the
stored token is **dropped, never killed**, and exactly one fresh
password login runs [P]. `477` means "invalid token" in Loxone's own
client [X]; whether firmware 17 ever sends `477` instead of `401` is
**LC-A.2-1** — until then the `477` member of the dead-code set is
marked unverified and the set is the single place to extend. A `401`
during password login (no token in flight) is rejected credentials:
the password error, not the token error (§3.4 for the mis-cased-user
trap).

4.8 **Kill policy.** `killtoken` is sent **only** when the user removes
the integration — never on reload, never on errors, never after failed
refreshes [P — owner decision D7]. Documented form
`jdev/sys/killtoken/{tokenHash}/{user}`, `tokenHash = HMAC(key, token)`
[D v16 p. 32]; if the process lost the exchange key, one `getkey2` runs
first to re-obtain a key [D p. 32 makes the hash mandatory]. Whether the
server also requires (or merely tolerates) the raw-token form for JWTs
is **F#12** — the command builder is the one call site. Any reply code
completes the kill **on our side** (`Code 200` proves nothing [O]): the
local token copy is discarded and `TokenKilled` is emitted; kill is
best-effort and a transport log records the failure at most [P].

4.9 **Pre-10.2 firmware** has no documented token *acquisition* over the
text socket (the pre-JWT `gettoken` path was never in use for this
transport [O — nothing in the observation record shows it]). The machine
therefore only ever acquires via `getjwt` and refreshes via
`refreshtoken_legacy` (`jdev/sys/refreshtoken/{tokenHash}/{user}/`,
firmware < 10.2, note the **trailing slash** without which the hash
glues onto the command word) [I — the trailing-slash shape rests on an
old-client behaviour note only; helper: that one command builder;
**LC-R.2a-2** asks a volunteer with pre-10.2 firmware, and if nobody
ever runs it the command stays behind its builder]. Refreshing a pre-JWT
token returns a JWT [D v16 p. 29, 31].

4.10 The state machine is a pure transition function over (state, parsed
reply, injected now) with action outputs [P]. States: `IDLE` (start or
socket closed), `KEY_EXCHANGE`, `TOKEN_CHECK` (key exchange accepted and
a stored token exists), `GET_KEY` (password login, or a dead token
demoted one), `AUTHENTICATED`, `REFRESHING`, `FAILED` (terminal for this
connection attempt; retry policy belongs to the transport). Replies are
routed by the command word inside the reply's `control` field (§7.4), so
one reply never fires another command's handler [P].

## 5. Salts (per-message, distinct from the challenge salt)

5.1 After the key exchange the client generates a random **message
salt** — a short hex string (Loxone's own client uses 2 random bytes →
4 hex digits [X, `generateSalt`]) — and prepends `salt/{salt}/{cmd}` to
every encrypted plaintext [D v16 p. 9 step 8, p. 26 step 4]. This salt
is **not** the `getkey2`/`getvisusalt` challenge salt [D v16 p. 26 step
3 note].

5.2 Rotation uses the in-plaintext re-salt command
`nextSalt/{prevSalt}/{nextSalt}/{cmd}` [D v16 p. 9, "Update the {salt}"].
Rotation is a **pure decision** on connection state — "rotate now?" —
never a side effect [P]. The client must rotate at least once per hour
[the salt-change rule of Loxone's own client, `modules/WebSocket.js`
[X]] and may additionally rotate after a bounded command count [P —
client policy; earlier clients used 100, keep the constant tunable]; it
never rotates on a closed socket, and a reconnect starts a fresh salt
counter with the fresh key exchange [P].

5.3 The salt, like every auth artefact, never appears in a log line, an
exception message or a repr [P — redaction rules are the shared
redaction module's, referenced here].

## 6. Secured commands (visualisation password)

6.1 Flow for controls flagged *secured*: state changes ride

```
jdev/sys/getvisusalt/{user}          (plain; answers {key, salt, hashAlg})
visuHash = UPPER( hashAlg("{visuPassword}:{salt}") )
secHash  = hex( HMAC-{hashAlg}(key = bytes.fromhex(key), msg = visuHash) )
jdev/sps/ios/{secHash}/{uuid}/{action}     (encrypted command)
```

[D v16 p. 14 — the document's own five steps]. Note the chain has **two
HMAC inputs of different shape than the login chain**: the HMAC message
here is the bare `visuHash`, not `user:hash` [D p. 14].

6.2 `Code 200` means the password was right and the command executed;
**`Code 500` means the visualisation password was wrong** — the machine
maps it to the secured-password error, distinct from the command
rejected error [D v16 p. 14]. `Code 200` still proves nothing about the
actuator state — read back [O].

6.3 `jdev/sps/checkuservisupwd/{hash}` validates a password **without
acting** (firmware ≥ 16.0) [D v16 p. 14 + revision history 16.0]; the
auth machine itself never sends it — configuration flows do [P].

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
encrypted) return stream credentials for intercoms/audio zones; the
result is never logged, serialised or cached beyond the session (owner
contract decision 1) [D + P — consumed by the session layer, builder
lives here].

## 7. Command encryption

7.1 AES-256-CBC with the session `key` and `iv` negotiated once per
socket via §2: 32-byte key, 16-byte IV, **zero-byte padding** on the
client cipher [D v16 p. 26 cipher table: "CBC, ZeroBytePadding"]. There
is **no per-message IV on the wire** — the IV is the exchanged one [D
v16 p. 27, websocket steps 1 and 4: encrypt/decrypt with "the key, iv
and salt negotiated during the websocket connection establishment"]
[P].

7.2 The encrypted-text command form (websocket) [D v16 p. 27]:

```
plaintext = "salt/{salt}/{command}"
cipher    = base64( AES-256-CBC(zeropad(plaintext)) )
wire      = "jdev/sys/enc/" + percent_encode(cipher)
```

`jdev/sys/fenc/{cipher}` is identical except that the Miniserver
AES-encrypts its **response value** too [D v16 p. 27]. The HTTP-only
`?sk=` session-key append variant [D p. 27 steps 10–12] belongs to the
HTTP layer, not this socket spec. Icons, files and statistics are not
encryptable commands [D v16 p. 26].

7.3 **Padding: zeros out, tolerant back.** Outgoing: zero padding only
[D p. 26 + X — `vendor/CryptoAdapter.js` uses ZeroPadding for encrypt
and decrypt]. Incoming: the reply-side acceptance point strips trailing
NUL bytes and also accepts a well-formed PKCS#7 pad over them — this
"PKCS#7 over NUL" shape is what Loxone's own client's decrypt path and
the padding-tolerant shapes of other clients imply [X], never observed
by this library (**LC-A.4-1** covers observing the reply padding) — so
it is a *tolerance*, named as one function (`strip_reply_padding`), and
the encrypt path must never call it [P + R]. Tolerate additionally a
final block that is short: right-pad the ciphertext with zeros to the
block size before decrypting — a documented workaround for old
Miniserver builds [X, `checkBlockSize`, whose comment cites an old-server
bug].

7.4 **Reply envelope of encrypted commands.** The reply's `control`
field identifies which command an LL reply answers. For encrypted
commands the observed shape carries the per-message salt envelope
`salt/{salt}/{command}` before the command word [I — old capture note
only; named helper `command_word_of_control(control)` strips an optional
`salt/<hex>/` prefix, then matches the command word case-insensitively;
**LC-R.2a-1** records one raw fw-17 reply]. The helper must equally
accept a bare command-word control field — routing never depends on the
envelope being present [P], and it never depends on the route behind
the envelope carrying `dev/...` rather than `jdev/...` — both spellings
occur in the record and the prefix is not routing material (protocol
spec §6.8) [P]. `fenc` replies carry plain (not
percent-encoded) base64 ciphertext in the value position [I — same
observation, same live check].

7.5 Auth-command replies (§1 command set + `keyexchange`) are consumed by
the auth machine and are **never** forwarded to subscribers and never
logged unredacted [P — contract v1 invariant; protocol spec §6.9].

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
auth; `401` unauthorised **or an encrypted request that failed to
decrypt**; `403` insufficient rights; `404` unknown command; `420`
authentication timeout (§1.2); `423` user disabled; `429` brute force;
`500` failed — wrong visualisation password on `ios` (§6.2); `503`
restarting; `901` connection limit. Extra codes handled by Loxone's own
client: `477` invalid token (§4.7) [X].

8.3 An out-of-service header (protocol spec §2.2, identifier 5) and a
`503` mean *restarting*: reconnect with backoff, **do not**
reauthenticate [D v16 p. 20 + P].

## 9. Secrecy invariants (normative across this whole file)

9.1 These never appear in a log line, an exception message, a `repr`, a
diagnostic payload or a subscriber callback: passwords, password/
visualisation hashes, exchange keys and salts, message salts, tokens
(`repr` shows `***`), JWT text, and the `getkey2`/`getvisusalt` reply
contents [P — contract v1 + `LIVE-CHECKS` redaction discipline].

9.2 The persisted token object carries the token (persistence needs it),
`validUntil`, `hashAlg` and the `unsecurePass` flag — and deliberately
**no password field** [P — contract v1 `TokenData`].

## Improvements (this layer, WP-R §5)

* **Vectors replace earlier known-answer tests.** The A.4-era crypto
  known-answer tests were produced inside the reference project's
  environment and are replaced by `vectors/crypto.json` and
  `vectors/auth-commands.json`, computed only with system `openssl` and
  Python stdlib `hashlib`/`hmac`/`struct` from the documented formulas
  (commands recorded in the R.2a report and in each vector file's
  `note`). [P]
* **Diagnostics over logs** (N5): the auth machine returns actions and
  reasons; it never logs. Kill-best-effort reporting travels as an
  action result [P].
* **One hash chain, one command grammar**: the hash chain (§3.2) exists
  once (one function per step), the wire grammar (§4, §7.2) exists once
  (one builder per command); the auth command-word set (§7.5) is shared
  with the LL parser as a single constant. These are the shapes stated
  twice in this layer that R.3 must generate or pin [P — WP-R §5.3].
* **Property tests** (WP-R §5.4): for every text under 4 KiB,
  `decrypt(encrypt(t)) == t` under the zero-pad/strip rules; reply
  padding acceptance accepts exactly {NUL, PKCS#7, PKCS#7-over-NUL,
  short-final-block} shapes and raises nothing else; every command
  builder emits a path with the documented slot count for arbitrary
  credential input (no crashes, no unescaped separators) [P].
* **No clock, no timers** in this layer: refresh cadence and salt
  rotation are pure functions of injected values (§4.6, §5.2), so the
  cadence is testable without time [P].
* **Never-kill invariant made structural**: no code path from the
  refresh or connection-failure branches reaches the kill builder; only
  the explicit entry-removal entry point does (§4.6–§4.8) — a test of
  unreachability, not a comment [P].
* **Marked unknowns**: every rule above that rests on an unrun check is
  tagged with its id (`LC-A.2-1`, `LC-A.4-1`, `LC-A.4-2`, `LC-A.5-1`,
  `F#8`, `F#12`, `LC-R.2a-1…3`); R.3 hardens none of them into the
  public API beyond its named helper.
