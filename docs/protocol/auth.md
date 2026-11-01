# Authentication and token protocol (WP-A.4)

Implementation: `src/aioloxone/protocol/crypto.py` (primitives),
`commands.py` (command builders), `auth.py` (`AuthMachine`,
`SecuredCommandQueue`), `const.py` (tuning values). Everything here is
sans-I/O: the machine consumes parsed replies and injected clock values
and emits `Send`/`Emit`/`Fail` actions; the transport (A.6/A.7) does the
socket work.

Evidence tags follow skill `loxone-protocol`: [D] documented, [O]
observed, [R] reverse-engineered, [X] other implementation, [I]
inferred. "v16.0 p. n" = *Communicating with the Miniserver*, firmware
16.0 PDF; "R4 §n" = rework research document 04 (protocol & features);
"fork" = `PyLoxone@d266d8e`, paths relative to
`custom_components/loxone/pyloxone_api/` unless noted; "lxcomm" =
loxone/lxcommunicator [X].

## Connection sequence

```
 start()                                Miniserver
   │  jdev/sys/keyexchange/{b64}  ────▶   (AES key "keyExchange" [D p. 27],
   │  ◀── Code 200 ──────────────────     RSA-encrypted fresh session key)
   │  jdev/sys/getkey2/{user}     ────▶   (now encrypted with that key)
   │  ◀── {key, salt, hashAlg} ───────
   ├── have stored token ────────────▶   jdev/sys/checktoken/{tokenHash}/{user}
   │   ├─ Code 200 ──────────────────▶   authwithtoken/{tokenHash}/{user}
   │   │   └─ ok ("OK" or Code 200)  ══▶ AUTHENTICATED
   │   └─ 401/477/other → drop token, one fresh password login (below)
   ├── no token ─────────────────────▶   jdev/sys/getjwt/{hash}/{user}/{perm}/{uuid}/{info}
   │   ◀── fresh token + JWT ────────  ══▶ AUTHENTICATED  (TokenChanged)
   ⋮ on_tick at refresh_delay ───────▶   jdev/sys/refreshjwt/{tokenHash}/{user}
```

`getjwt` must be sent **encrypted** — on an HTTP-only Gen 1 a plain one
is answered `400` [D p. 30, R4 §2.5]. `checktoken` and
`authwithtoken` ride the already-encrypted socket as well.

### States (`AuthState`)

| State | Entered when |
|---|---|
| `IDLE` | start, or socket closed (`on_close`) |
| `KEY_EXCHANGE` | `start()` sent the finished `keyexchange` command |
| `TOKEN_CHECK` | keyexchange accepted **and** a stored token is present |
| `GET_KEY` | password login, or a dead token demoted us to one |
| `AUTHENTICATED` | `getjwt`/`authwithtoken` succeeded |
| `REFRESHING` | a `refreshjwt`/`refreshtoken` is in flight |
| `FAILED` | terminal for this attempt; transport decides retry policy |

Replies are routed by the command word inside the control field (after
stripping the per-message salt prefix), so one handler never fires on
another command's answer. `authwithtoken` may answer as a bare JSON
string instead of an LL envelope [O, `ll.py`]; that counts as success.

## Commands

| Command | Builder | Tag | Notes |
|---|---|---|---|
| `jdev/sys/keyexchange/{b64}` | `keyexchange` | D p. 25–27 | RSA-EncryptOAEP(SPKI pubkey) of the fresh 32-byte session key, base64; sent with the static AES key `"keyExchange"` |
| `jdev/sys/getkey2/{user}` | `getkey2` | D p. 29 | answers `{key, salt, hashAlg}`; salt is a nonce, `hashAlg` varies per response [O R4 §2.5] |
| `jdev/sys/getjwt/{hash}/{user}/{perm}/{clientuuid}/{info}` | `getjwt` | D p. 30 | `hash` = the login HMAC, `perm` = 4 (D7); must be encrypted, plain gets `400` [D p. 30] |
| `authwithtoken/{hash}/{user}` | `authwithtoken` | D p. 31 | **no `jdev/sys/` prefix** [D]; `hash` is the token hash; no `?tokenHash=true` — that flag is for token→token `getjwt`, which we never send |
| `jdev/sys/refreshjwt/{tokenHash}/{user}` | `refreshjwt` | D p. 31 | fw ≥ 10.2 (`JSON_WEB_MIN_FIRMWARE`) |
| `jdev/sys/refreshtoken/{tokenHash}/{user}` | `refreshtoken_legacy` | D p. 29/31 | fw < 10.2; note the trailing slash, without it the hash glues onto the command word [O fork `connection.py:1015`] |
| `jdev/sys/checktoken/{tokenHash}/{user}` | `checktoken` | D p. 31–32 | sent at start before `authwithtoken` (M11, R4 §5); LC-A.4-2 |
| `jdev/sys/killtoken/{tokenHash}/{user}` | `killtoken` | D p. 31/32 | documented form hashes **HMAC(key, token)**; the fork sent the raw token (fork `connection.py:951`) — F#12 open |
| `jdev/sys/getvisusalt/{user}` | `getvisusalt` | D p. 34 | plain, like `getkey2` |
| `jdev/sps/checkuservisupwd/{hash}` | `checkuservisupwd` | D p. 34 | config-flow validation (B.4); the machine itself never sends it |
| `jdev/sps/ios/{hash}/{uuid}/{action}` | `ios` | D p. 34 | secured state change, must be encrypted |

`percent_encode_credential` quotes a user/password the way the fork
does (fork `connection.py:218`): percent-encoding with `%2F`, `%3F`,
`%23` forced. Whether the Miniserver hashes non-ASCII credentials as
UTF-8 or latin-1 is **F#8 (ported, open)** — we hash the `str` as UTF-8
and encode URLs as UTF-8.

## Password hash and token hash [D R4 §2.5, v16.0 p. 29]

```
pwHash   = UPPER(hashAlg("{password}:{salt}"))        # SHA1 or SHA256 per challenge
hash     = HMAC(hexkey, "{user}:{pwHash}")            # sent as getjwt crypt=
tokenHash = HMAC(hexkey, token)                       # every token-bound command
```

`hexkey` is the `key` from `getkey2` used as raw hex bytes. `hashAlg`
applies to the **whole exchange** once seen (fork `connection.py:2197`)
— a mid-login algorithm switch would hash with the wrong one. HMAC hex
keeps the case the algorithm produces; `pwHash` is upper-cased (a
lower-case `pwHash` is rejected — regression-tested).

## Refresh policy (decision D7)

- Refresh at `refresh_delay = min(0.9 × remaining, 1 day)` [X lxcomm
  `TokenHandler.js` MAX_REFRESH_DELAY; the fork waited half the
  lifetime]. `on_tick(now)` fires it; there is no timer in here.
- Success emits `TokenChanged` (transport persists the new token).
- A failed refresh **keeps the stored token** and retries on the next
  tick; after `TOKEN_REFRESH_MAX_FAILURES` (3) the machine emits
  `Fail(LoxoneTokenError)`. It never sends `killtoken` on failure —
  "Do not invalidate" [R4 §5 M11, lxcomm only kills on an LL-level
  token error, never on a connection error].
- A socket close while `REFRESHING` counts as one failure and returns
  to `IDLE`; the token is kept and re-checked on the next `start()`
  (AGENTS.md "never kill after a refresh failed for connection
  reasons").
- `checktoken`/`authwithtoken`/`refreshjwt` answered 401 **or 477**
  (`_TOKEN_DEAD_CODES`): the token is dropped — never killed — and one
  password login runs. 477 = invalid token [X lxcomm]; whether fw 17
  ever sends it is LC-A.2-1 (open).

## Kill policy (decision D7)

`request_kill()` is called **only** when the integration removes the
config entry — not on reload, not on errors. The token persists across
HA reloads; the transport persists it via the contract callback. If the
machine lost the key (fresh process), `request_kill` runs one `getkey2`
first because the documented kill hashes `HMAC(key, token)` [D p. 32].
Any answer completes the kill on our side (code 200 proves nothing
[O]); the token copy is discarded and `TokenKilled` is emitted. Kill is
best-effort: A.7 logs a failure and moves on.

Permission requested is **4** = app permission (weeks), not the fork's
2 = web permission (hours) [decision D7; fork `const.py:56`]. LC-A.4-1
observes the resulting refresh behaviour on the house.

## Secured commands (visualisation password) [D p. 34]

State changes for controls with the *secured* flag ride
`jdev/sps/ios/…` instead of `jdev/sps/io/…`:

```
getvisusalt/{user}  ──▶ {key, salt, hashAlg}
visuHash = UPPER(hashAlg("{visuPassword}:{salt}"))
hash     = HMAC(key, visuHash)
jdev/sps/ios/{hash}/{uuid}/{action}      (encrypted)
```

`SecuredCommandQueue` holds the requests (the salt exists only when the
reply lands), never half-built commands, and enforces:

- **One `getvisusalt` round-trip per command, one reply releases one
  entry.** Draining the queue on a single reply once sent a failed
  "open gate" as a later "disarm" (fork `connection.py:2250-2255`,
  upstream fix `a61c502`).
- **Never send a late command.** An entry older than 30 s
  (`SECURED_COMMAND_TIMEOUT`) is dropped with `SecuredCommandExpired
  ("expired")` — a gate must not open long after the user gave up
  [policy, fork `connection.py:886-905`].
- A failed or unusable salt reply drops *its own* entry
  (`"salt-rejected"`/`"salt-unusable"`), nothing else.
- `Code 500` on `ios` = wrong visualisation password →
  `LoxoneSecuredCodeError` [D p. 34]. `Code 200` proves nothing [O] —
  read the state back.

The visualisation password never appears in a `repr`, log or error.

## Encryption details

- Commands are AES-256-CBC with the session key and IV negotiated
  once per socket via `keyexchange`; the wire form is
  `jdev/sys/enc/{urlenc(b64(cipher))}` (`fenc` also encrypts the
  reply) — there is **no per-message IV on the wire** [D p. 26-27,
  step-by-step §9; skill `loxone-protocol` transport-and-auth]. The
  `{hexkey}:{hexiv}` form is the *RSA keyexchange payload* [D p. 27,
  step 10a `{key}:{iv}`; fork `connection.py:1906-1907`], not an `enc`
  body. Encrypted replies echo plain base64 (not percent-encoded) in
  the control field [O fork `connection.py:749-765`].
- **Padding: zeros out, tolerant back.** The v16.0 doc specifies
  `ZeroBytePadding` for the client cipher [D p. 26] and lxcomm's
  `CryptoAdapter.js` uses `ZeroPadding` [X], so `aes_encrypt` zero-pads.
  The fork instead PKCS#7-padded its commands and worked because the
  Miniserver terminates the text at the first NUL byte [X fork], and
  its reply decoder runs `Padding.unpad` *then* `rstrip(b"\x00")` in
  production (`connection.py:749-765`, unpad at `:763`) — i.e. replies
  are expected PKCS#7-over-NUL [X]. `strip_reply_padding` is the one
  decrypt-side acceptance point for NUL, PKCS#7 or both stacked [R];
  encryption never uses it. Whether fw 17 really replies PKCS#7-padded
  is unobserved by this library — LC-A.4-1.
- Every encrypted text message carries the salt in the *plaintext*:
  v16.0 step 4 prepends `salt/{salt}/{cmd}` [D p. 26], as the code,
  the fork (`message.py:143-148`) and the skill all do; rotation uses
  `nextSalt/{prevSalt}/{nextSalt}/{cmd}` [D p. 9, websocket §"Update
  the {salt}"]. `Salt` rotates after 100
  uses or 1 h [O fork `connection.py:767-788`]; **not** on a closed
  socket — a reconnect always starts from the stored salt counter
  reset, and rotation is a pure decision (`Salt.needs_rotation`).
- The public key arrives as base64 SPKI between `CERTIFICATE
  BEGIN/END` markers [O R4 §2.4]; `load_miniserver_public_key` parses
  it, rejecting non-SPKI input rather than guessing.
- `rsa_encrypt_session_key` uses **PKCS#1 v1.5** padding, as the v16.0
  document describes [D p. 27] and the fork implements; Gen 1 and Gen 2
  both accept it [O fork].

## Known-answer evidence

Vectors live in `tests/protocol/test_crypto.py` and are pasted, not
executed, from two oracles (each stated in a test comment): the fork's
pycryptodome code (`PyLoxone/.venv`, read-only) for the AES ciphertext,
and lxcomm-compatible hash/HMAC vectors for both algorithms (ported from
the fork's `test_hash_credentials_follows_the_loxone_auth_protocol`).
Non-vacuity proofs for the five named defects are recorded in the commit
bodies (`git log main..wp/A.4-crypto-and-auth`).

## Differences from the fork (and why)

| # | Fork | Us | Why |
|---|---|---|---|
| 1 | Waits half the token lifetime to refresh | `min(0.9·remaining, 1 day)` | lxcomm's shipped rule [X]; fewer expiring-under-load windows |
| 2 | Sends `killtoken/{raw token}/{user}` | `killtoken/{HMAC}/{user}` | documented form [D p. 32]; F#12 open whether the raw form was required |
| 3 | Permission 2 | Permission 4 | owner decision D7 |
| 4 | PKCS7 padding | Zero padding | [D p. 26 "ZeroBytePadding"] + lxcomm [X]; decrypt accepts PKCS#7 and NUL shapes via `strip_reply_padding` [R] |
| 5 | Reuses fork client UUID | Fresh fixed v4 `CLIENT_UUID` | a token is bound to the client id [D p. 30]; domain switch must not inherit fork tokens (R8 §1.1) |
| 6 | `getjwt` emitted with `tokenHash=true` on refresh | never set | the flag's flow (token→token reissue) is unused: we refresh with `refreshjwt` |
| 7 | Kills the token when auth fails repeatedly | only `request_kill` kills | D7 + M11; a connection failure must not burn a valid token |
| 8 | Secured queue drains all entries on one `getvisusalt` reply (pre-fix) | one reply, one entry | fork's own upstream fix `a61c502` |

## Open protocol questions carried by this package

- **F#8** (ported to A.4, still open): non-ASCII credential encoding,
  UTF-8 vs latin-1 — `percent_encode_credential` + `user_password_hash`
  are the single places to change.
- **F#12** (ported to A.4, still open): whether `killtoken` needs the
  raw token (fork) or the HMAC (doc) — `commands.killtoken` is the one
  call site.
- **LC-A.4-1** (open): refresh timing and permission 4 on the house,
  read-only log observation over two days.
- **LC-A.4-2** (open): first connect after an HA restart really runs
  `checktoken` then `authwithtoken`.
- **LC-A.2-1** (open, owned by A.4 mapping): does fw 17 ever answer 477
  for a stale token; `_TOKEN_DEAD_CODES` is the single place to extend.

Pre-10.2 firmware has **no documented token acquisition** over the
text socket (`gettoken` is the legacy app path; the fork never used it
here either): `AuthMachine` only ever issues `getjwt` for acquisition
and `refreshtoken_legacy` for refresh. If a real pre-10.2 device shows
up, that is a new LC entry, not a guess.
