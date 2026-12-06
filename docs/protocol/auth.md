# Authentication and token protocol

**This page is a restatement of `docs/spec/auth.md`, which is the
normative source.** Every rule here carries the spec section it restates.
Where the **code and the spec** differ, this page describes what the code
does and names the disagreement, and `docs/rework/reports/WP-L.6.md`'s
"code vs spec" section is the list of them; where this page's own prose
and the spec differ with no such note, the spec wins. The earlier
WP-A.4-era prose on this page contradicted the spec and the code (OAEP
padding, a static `"keyExchange"` AES key, `checktoken` at startup, a
nonce salt, a plain `getvisusalt`, a trailing-slash `refreshtoken`) and
was regenerated on 2026-12-06 to match them.

Implementation: `src/aioloxone/protocol/crypto.py` (primitives, `Salt`),
`commands.py` (command builders and the §7.6 encryption-form table),
`auth.py` (`AuthMachine`, `SecuredCommandQueue`), `const.py` (tuning
values). Everything there is sans-I/O: the machine consumes parsed
replies and injected clock values and emits `Send`/`Emit`/`Fail`
actions; the transport does the socket work (spec §4.10, §Improvements).

Evidence tags follow skill `loxone-protocol`: [D] documented, [O]
observed, [R] reverse-engineered, [X] another implementation, [I]
inferred, [P] this library's policy. "v16 p. n" = *Communicating with
the Miniserver*.

## Connection sequence (spec §1)

```
client                                    Miniserver
  │ jdev/sys/keyexchange/{b64}  ────────▶   (RSA-encrypted key+iv, plain)
  │ ◀── LL Code 200 ────────────────────    (connection-level ack)
  │ stored token? ── YES ──
  │   jdev/sys/getkey           ────────▶   (plain — the one plain getkey,
  │                                          §7.6; fresh key, this command only)
  │   authwithtoken/{tokenHash}/{user}      (fenc — request and response value)
  │     ├─ ok ═══════════════════════▶ AUTHENTICATED (Authenticated)
  │     ├─ 401, retry unused ────────▶ retry ONCE with a fresh key, token kept
  │     ├─ 401 again, or 477 ────────▶ drop the token (never kill), one login
  │     ├─ 423 ──────────────────────▶ FATAL user-disabled, token KEPT (§4.7)
  │     └─ any other code ──▶ token KEPT, pass fails as retryable (§4.7)
  │ stored token? ── NO (or just dropped) ──
  │   jdev/sys/getkey2/{user}   ────────▶   (fenc — owner decision, §7.6)
  │   jdev/sys/getjwt/{loginHash}/{user}/{perm}/{clientUuid}/{info} (fenc)
  │     ◀── {token, validUntil, tokenRights, unsecurePass, key}
  │                                   ══▶ AUTHENTICATED (TokenChanged, Authenticated)
  ⋮ clock reaches the refresh point (§4.6):
  │   jdev/sys/getkey           ────────▶   (fenc — authenticated socket)
  │   jdev/sys/refreshjwt/{tokenHash}/{user}   (fenc)
```

- The key exchange travels **plain** — no `enc` wrapper, no salt prefix,
  base64 interpolated verbatim (§2.4, §2.4a). That is the documented
  form [D v16 p. 9 step 7], and it is **not** encrypted under any static
  AES key: the `"keyExchange"` key appeared in an earlier project in
  this lineage and in no Loxone document, and is not this library's form
  (§2.4). **Whether firmware 17 accepts the plain form is still open:**
  spec §2.4 says "**LC-R.2a-3** observes on firmware 17 that a plain
  `keyexchange` is accepted", but that entry's own record in
  `LIVE-CHECKS.md` reads "**Result:** open" — no capture of the first
  command on the socket has been recorded. What is established is the
  documented form and the code that sends it; the acceptance is
  unverified until the entry settles. The spec sentence and the record
  disagree, and the record is the evidence.
- **`checktoken` is not part of the startup path.** The machine sends it
  only on an already authenticated socket as a deliberate validity probe
  (`AuthMachine.request_check`); before authentication the Miniserver
  answers any non-authentication command `400` (§4.4, §1.2).
- Every token-hash command (`checktoken`, `authwithtoken`, `refreshjwt`,
  `killtoken`) is immediately preceded by **its own `jdev/sys/getkey`**;
  one key serves exactly one command (§4.4a).
- `getjwt` **must** be encrypted — a plain one is answered `400`
  [D v16 p. 30] (§1.1).
- Before authentication the Miniserver closes unauthenticated sockets
  after an undocumented number of seconds (`420`); the seconds are [I],
  a fake-server knob `auth_deadline`, LC-A.5-1 (§1.2).

### States (`AuthState`, spec §4.10)

Nine states (`auth.py:AuthState`):

| State | Entered when |
|---|---|
| `IDLE` | start, or socket closed |
| `KEY_EXCHANGE` | `start()` sent the plain `keyexchange` command |
| `TOKEN_KEY` | the fresh `getkey` of §4.4a is outstanding (purpose recorded) |
| `TOKEN_CHECK` | a token command (`checktoken` or `authwithtoken`) is in flight |
| `GET_KEY` | password login: `getkey2` outstanding, or a dead token demoted us to one |
| `ACQUIRING` | `getjwt` outstanding |
| `AUTHENTICATED` | `authwithtoken`/`getjwt` succeeded |
| `REFRESHING` | the `refreshjwt` is in flight |
| `FAILED` | terminal for this attempt; transport decides retry policy |

Replies are routed by the command word extracted from the control-field
path echo: envelopes stripped, a leading `j` optional, the word
lower-cased (§7.4). `getkey` and `getkey2` are different words, never
prefix-matched (§7.4 step 6).

Spec §7.4 — and §Improvements, "one place per rule" — requires
`command_word_of_control` to be the **single extraction point**, with the
transport's correlation key derived from that same call. **The code has
two extractors and one inline re-reading**, which is the known m7
discrepancy and not what the spec asks for:
`ll.command_word_of_control` walks the segments itself in
`_command_word` (`is_auth_response` calls it); `commands.command_word_of_control`
walks them a second time over the shared `_route_segments` /
`_is_dev_prefixed` helpers (the auth machine's `_classify_reply` and the
transport's outstanding-command registration call that one); and
`commands.correlation_key` re-derives the word inline before keying it
(§7.4a) instead of asking the extractor — `transport/websocket.py` calls
both, one line apart. The two walks agree on every **documented** form —
`dev/<area>/<word>/…`, the `jdev` spelling, and either salt envelope,
measured — so routing of a well-formed echo is deterministic, and the
rule rather than the behaviour is what drifted. A malformed echo can
still split them, because `_command_word` drops empty segments and
`_route_segments` keeps them: measured, `/dev/sys/getkey2` gives
`getkey2` from the LL helper and an empty word from the commands helper,
and `dev//getkey2` gives `dev` and `getkey2`. Recorded in
`docs/rework/reports/WP-L.6.md` under "code vs spec".

`authwithtoken` may answer as a bare JSON string with no
envelope; that counts as success, but the shape is an accepted **[I]**
variant, not an observation — no `authwithtoken` reply has ever been
recorded here, and LC-F.6-1 settles it (§4.5).

## Commands (builders in `commands.py`; forms per §7.6)

| Command | Builder | Form | Notes |
|---|---|---|---|
| `jdev/sys/keyexchange/{b64}` | `keyexchange` | plain | payload `"{hex(key)}:{hex(iv)}"` RSA-encrypted with **PKCS#1 v1.5** [D v16 p. 26 cipher table "RSA … PKCS1"; X Loxone's own client's RSA path is the same family], base64 NoWrap; fresh AES-256 key + IV per socket; sent verbatim, no percent-encoding (§2.1, §2.2, §2.4a) |
| `jdev/sys/getPublicKey` | — (transport fetches) | HTTP or HTTPS — whatever the adopted dial target says | the key is fetched **before** the socket on the target `plan_dial` adopted (a redirect, a CloudDNS answer or a no-choice TLS upgrade), not pinned, re-fetched every pass — trust option (a), the shipped default (`session.py:_http_phase`, `rules.py:plan_dial`; §2.6). Spec §2.6 says "over plain HTTP"; the code follows the scheme the dial adopted, so on an `https` target this fetch is a `getPublicKey` over TLS. Recorded in `docs/rework/reports/WP-L.6.md` |
| `jdev/sys/getkey` | `getkey` | plain pre-auth token branch; `fenc` once authenticated | answers a key only; one-time value for the single command that uses it (§3.1b, §4.4a, §7.6) |
| `jdev/sys/getkey2/{user}` | `getkey2` | `fenc` (owner decision) | answers `{key, salt, hashAlg}` in the lowercase `code` object-value dialect [O]; the salt is the user's **`userSalt`, stable per user** across exchanges and sessions — **not** a per-exchange nonce; the one-time value of the exchange is the **key** (§3.1) |
| `jdev/sys/getjwt/{hash}/{user}/{perm}/{clientUuid}/{info}` | `getjwt` | `fenc` | `hash` = the login HMAC (§3.2), `perm` = 4 (§4.2), `info` = `CLIENT_INFO` = `aioloxone` (§4.1) |
| `authwithtoken/{hash}/{user}` | `authwithtoken` | `fenc` | **no `jdev/sys/` prefix** [D v16 p. 31]; always the hashed form [P]; no `tokenHash=true` flag (§4.4) |
| `jdev/sys/checktoken/{hash}/{user}` | `checktoken` | `fenc` | **not** at startup: an authenticated-socket-only probe (§4.4) |
| `jdev/sys/refreshjwt/{hash}/{user}` | `refreshjwt` | `fenc` | firmware floor 10.2, when JWTs arrived (§4.9) |
| `jdev/sys/refreshtoken/{hash}/{user}` | `refreshtoken_legacy` | `fenc` | **nothing in this library sends it** — there is no pre-JWT path; the builder is shipped interface only, while §4.9 says the command is "**removed** from the builders": it is not, which is report row 1. The shape carries **no** trailing slash; the trailing slash this project once sent was [I] and is gone [X, `vendor/Commands.js` `TOKEN.REFRESH`] (§4.9) |
| `jdev/sys/killtoken/{hash}/{user}` | `killtoken` | `fenc` | documented form hashes `HMAC(key, token)` [D v16 p. 32]; whether the server also accepts the raw token for JWTs is F#12 (§4.8) |
| `jdev/sys/getvisusalt/{user}` | `getvisusalt` | `fenc` | **not plain**: only ever sent on an authenticated socket, where the session key exists (§6.1, §7.6) |
| `jdev/sps/checkuservisupwd/{hash}` | `checkuservisupwd` | `enc` | validates a visu password without acting (fw ≥ 16.0); the machine never sends it — configuration flows do (§6.3) |
| `jdev/sps/ios/{hash}/{uuid}/{action}` | `ios` | `enc` | secured state change; the hash is a secret, never a log line, key or repr (§6.1, §7.4a, §9.1) |
| `jdev/sps/io/{uuid}/securedDetails` | `secured_details` | `fenc` | the reply carries stream/SIP credentials — that is why the response value is encrypted too; never logged, serialised or cached (§6.6) |

The form rule (§7.6) for the **auth commands of the socket**: every one
whose **reply** carries a secret rides `fenc`, every one whose **request**
carries a secret rides at least `enc`, and within this set only
`keyexchange` plus the pre-auth token-auth `getkey` travel plain — over
`ws` and `wss` alike (§7.6a). The pre-auth `getkey` is the map's own
second case, not an exception to it: the row says `fenc` and
`command_encryption_form(word, pre_auth=True)` answers `plain`, because
on a socket that is not authenticated yet there is no session key to
read an encrypted reply with. The table is one constant map
(`COMMAND_ENCRYPTION_FORM` + `command_encryption_form`).

Plain is not exclusive to those two commands: the same map carries `io`,
`enablebinstatusupdate` and `keepalive` as `plain`, and the `?autht=`
file reads are GETs with no `enc`/`fenc` wrapper at all, on whichever
scheme the dial adopted — `http` or `https` (transport §5.7). Nor is the
map where the transport reads the form: `_request(command, form)` takes
the form as an argument and `_wire` builds the line from that argument
alone, so a row is a default, not a floor and not a ceiling. The one
place the two part company today is `loxappversion3`, `enc` in the map
([D v16 p. 26]) and sent `plain` by the structure load
(`session.py:_load_structure` → `_request` → `_wire`). Recorded in
`docs/rework/reports/WP-L.6.md` under "code vs spec".

`percent_encode_credential` escapes everything outside unreserved
characters (letters, digits, `-._~`) as UTF-8, so `/`, `?`, `#`, `%` and
spaces are always escaped; whether the Miniserver hashes non-ASCII
credentials as UTF-8 or latin-1 is **F#8** (open), and this builder plus
the password-hash input encoding are the two switch points (§3.5).

## Password hash and token hash (spec §3.2)

```
pwHash    = UPPER( hashAlg( "{password}:{salt}" ) )      # hex, upper-cased
loginHash = hex( HMAC-{hashAlg}( key = bytes.fromhex(key),
                                 msg = "{user}:{pwHash}" ) )
tokenHash = hex( HMAC-{hashAlg}( key = bytes.fromhex(key),
                                 msg = token ) )          # over the raw token
```

- The HMAC `key` is the hex-decoded bytes, not the hex text [D v16
  p. 15].
- `pwHash` is upper-cased before the HMAC; a lower-case `pwHash` is
  rejected by the server [O]. The HMAC output keeps the case the
  algorithm produces and is never case-changed [D v16 p. 30].
- `hashAlg` applies to the **whole exchange** and has exactly two
  accepted values: **`SHA1`** and **`SHA256`** (`crypto.HashAlg`). A
  missing, `null` **or blank** `hashAlg` means SHA1 — Loxone's own
  client's fallback [X], and `HashAlg.parse` treats `None` and a
  whitespace-only string alike, so an explicit JSON `null` takes the
  missing field's branch (measured); any other **name** fails the
  attempt with reason `hash-alg-unsupported` and is never guessed at
  (the comparison is exact, so `sha1` in lower case is refused too). A
  `hashAlg` that is neither a string nor `null` — a number, an array —
  fails the challenge with `salt-unusable` instead, because a reply
  field that is not a name is not a name this code reads
  (`auth.py:parse_key_salt`). Spec §3.1a names only the
  missing-field fallback and `hash-alg-unsupported`; the `null`, blank
  and non-string readings are the code's, recorded in
  `docs/rework/reports/WP-L.6.md`. `hashAlg` is persisted with the token
  so a later token command can hash (§3.1a, §9.2).
- Unknown users are never rejected at the challenge: `getkey2` and
  `getvisusalt` fabricate a salt for any name and the failure surfaces
  later as `401`; a salt that *changes* between calls with
  `hashAlg = SHA256` marks an unknown or mis-cased user, and the user
  path segment is case-sensitive [O] (§3.4).

## Token lifecycle (spec §4)

- **Permission 4** (app, weeks) is the fixed request value — decision
  D7 [D v16 p. 30 ties lifetime to permission] (§4.2); LC-A.4-1
  observes whether permission 4 holds its weeks-long lifetime here.
- **Client identity**, three paths in the shipped code (§4.3): the
  session takes the caller's `client_uuid` when one was passed; failing
  that the id stored in the token record (`TokenData.client_uuid`) when a
  token was passed; failing that it **generates** 128 random bits
  (`commands.new_client_uuid`, printed Loxone 8-4-4-16) at construction
  and keeps them for the session
  (`session.py:MiniserverClient.__init__`, `resolved_uuid or
  new_client_uuid()`). The id travels into `getjwt` and is written back
  into every `TokenChanged`
  (`session.py:_on_auth_event`), which is what makes a restart re-use
  the stored entry instead of piling up one token per start (§4.3).
  `const.CLIENT_UUID` is only the `AuthMachine` constructor's own
  default (`auth.py:511`), used when a machine is built without an id;
  the session never leaves it at that value. Where the identity lives
  beside the token record is gate item CG-G10-10 — and the code has
  decided it: `TokenData.client_uuid`.
- **Fresh key per command** (§4.4a), and the **first `401` on any token
  command is not a dead token**: whatever the key's age, the machine
  issues a fresh `getkey` and retries the same command once, keeping the
  token. §4.4a's own list of token-hash commands is `checktoken`,
  `authwithtoken`, `refreshjwt` **and `killtoken`**, so the spec's "any
  token command" reads wider than the code: the retry belongs to the
  three that share the §4.7 handler — `authwithtoken`, `checktoken` and
  `refreshjwt` (`auth.py:_token_command_failure`, reached from
  `_token_check_reply` and `_refresh_reply`). **`killtoken` is
  deliberately not one of them:**
  the kill transition leaves `TOKEN_KEY` for `IDLE` when the key reply
  lands, so the kill's own reply is dropped with `reply-in-wrong-state`
  (`auth.py:_token_key_reply`, `on_reply`) and a `401` on a kill never
  spends a retry — kill is best-effort by design. The old age-gated
  retry (`TOKEN_KEY_MAX_AGE`) is retired — its [X] anchor turned out to
  be dead code — and `key_issued_at` is stored as diagnostic metadata
  only, stamped on the key reply (§4.4a).
- **`authwithtoken` success** is a `Code 200` envelope (object or string
  value) or the bare-JSON-string [I] variant (§4.5). Three reply shapes
  matter to the stored expiry, and the code treats them differently:
  - **A nonempty object value** (`auth.py:_token_check_reply`,
    `_store_reply_fields`) refreshes the rights from `tokenRights` when
    present and always rewrites the expiry through
    `_loxone_instant(value.get("validUntil"), now)` — a helper that
    answers **`now`** for a value that is missing or not a number
    (`auth.py:_loxone_instant`). So an object reply **without**
    `validUntil` does not keep the stored expiry: the expiry becomes the
    instant of the reply and the next refresh point becomes the 0.5 s
    minimum. Measured: an object `{"tokenRights": 4}` against a token
    with five days remaining set `valid_until == now` and
    `next_refresh == now + 0.5 s`. Spec §4.5 states only that the expiry
    is updated "when the reply carries one", which describes the field
    and not this overwrite.
  - **A bare-string value, and an empty object `{}`,** never reach
    `_store_reply_fields` (`if not isinstance(value, Mapping) or not
    value`): the stored expiry stands and the next refresh point is
    computed from it (measured: five days left → the one-day cap). That
    is §4.5's bare-string bullet, widened by the code to the empty
    object.
  - `TokenChanged` fires **only when the token text actually changed**,
    then `Authenticated` always (§4.5).
- **Refresh policy** (§4.6): delay = `min(0.9 × remaining_lifetime,
  TOKEN_REFRESH_MAX_DELAY)` (1 day) on injected clock values; a missing,
  past or non-numeric `validUntil` gives `TOKEN_REFRESH_MIN_DELAY` (0.5
  s) instead — unknown lifespan refreshes now. Each refresh runs its own
  `getkey` first. A successful refresh stores the new token, emits
  `TokenChanged` then `Authenticated`, and resets the failure counter.
  Failures split: the first `401` is the one retry above; a second `401`
  or `477` is the dead-token branch; `423` is **fatal** `user-disabled`
  (like close 4006); everything else (timeout, close, `400`, `420`, …)
  **keeps the token**, increments a **per-session** counter, and retries
  at the next point — after `TOKEN_REFRESH_MAX_FAILURES` (3) the attempt
  fails with the token kept and the transport reports a connection-class
  failure, never `AUTH_REQUIRED`. A close while `REFRESHING` counts as
  one failure: below the limit the machine returns to `IDLE` and fails
  the pass as `connection-lost`; the increment that fills the limit ends
  the attempt in `FAILED` with reason `token-refresh-failed` instead,
  the token still kept (`auth.py:_close`, `_refresh_exhausted`). **A failed
  refresh never sends `killtoken`** (AGENTS.md invariant).
- **Invalid token** (§4.7, one table): second `401` or `477` → the token
  is **dropped locally, never killed**, and exactly one password login
  runs in the pass; `477` itself is unverified on firmware 17 —
  LC-A.2-1, and the table is the single place to extend. **`423` is a
  third kind**: the requesting *user* is disabled, a user fact and not a
  token fact, so the token is **kept** and the attempt ends in `FAILED`
  with reason `user-disabled`, never retried — the same mapping and the
  same class as close `4006`
  (`auth.py:_token_command_failure`, `_CODE_USER_DISABLED`; §4.7 row 3,
  §4.10 rows `token-check.423`/`refreshing.423`, §8.4). **Any other
  code or a timeout keeps the token and ends the command differently on
  the two sides of the table.** On `authwithtoken`/`checktoken` the pass
  fails as retryable, `token-command-refused`
  (`auth.py:_token_check_reply`). On `refreshjwt` the code or the
  timeout counts one refresh failure and, below the limit, re-enters
  `AUTHENTICATED` with `Authenticated` emitted — the session is usable
  again at once — and only the count that fills the limit ends the
  attempt in `FAILED` with `token-refresh-failed` (`auth.py:_refresh_failed`;
  §4.6, §4.10 row `refreshing.fail-reply`). The fatal closes
  `4003`/`4006` are the any-state row above every other one
  (`auth.py:_close`, `_FATAL_CLOSE_CODES`; §4.10 row `any.close-fatal`),
  and a *non-fatal* close reaches only the states with something
  outstanding: while `REFRESHING` it counts one refresh failure —
  below the limit it returns to `IDLE` and fails the pass
  `connection-lost`, and the increment that fills the limit ends the
  attempt in `FAILED` with reason `token-refresh-failed` and the token
  kept (`auth.py:_close`, `_refresh_exhausted`; §4.10 row
  `refreshing.fail-close` and its `refreshing.failures-exhausted`
  override) — while in `IDLE` or `FAILED` it records the
  `input-in-wrong-state` diagnostic and changes neither the token nor
  the state. A `401` during a **password** login means wrong
  credentials, not a dead token.
- **Where this page and the spec differ:** the diagram of spec
  §1 has no `423` row and sends "any other code" down the retryable
  path, while §§4.7 and 4.10 carry the explicit fatal row that the code
  implements. The diagram is the stale copy — §4.7 is the table this
  page restates. §4.7's own "any other code … the pass fails as
  **retryable**" row is imprecise on the refresh side in the same way:
  §4.6 and §4.10's `refreshing.fail-reply` row say a failed refresh
  below the limit re-enters `AUTHENTICATED`, and the code follows those
  two. Recorded in `docs/rework/reports/WP-L.6.md`.
- **Kill policy** (§4.8): `request_kill` is the only door to
  `killtoken`, called **only** when the user removes the integration —
  never on reload, errors or failed refreshes. On an authenticated
  socket its own `getkey` precedes it (the old "run one `getkey2`
  first" escape hatch for a lost key is **gone** — every token command
  rides a fresh key). **The order is part of the rule:** the machine
  builds `[Send(killtoken), Emit(TokenKilled)]` and discards its own
  token copy while building that list, returning to `IDLE` and clearing
  `_purpose` in the same step (`auth.py:_token_key_reply` →
  `_kill_locally`), so the token is gone from the machine before anything
  reaches the wire. The transport then sends, clears its token view when
  it handles that `TokenKilled` event during the drive
  (`session.py:_on_auth_event`), and clears it once more after the drive
  whatever happened — a `LoxoneError` from the send is logged once at
  INFO and swallowed (`session.py:kill_token`) — so a failed send leaves
  no stored token
  either. A preliminary `getkey` that is refused never reaches the kill:
  the machine fails the pass `key-request-rejected` and keeps its token
  copy, so no `TokenKilled` is emitted (`auth.py:_token_key_reply`).
  With no socket (`IDLE` or `FAILED` while holding a token) it
  sends nothing, discards the local copy and emits `TokenKilled`. Any
  reply code completes the kill on our side (`Code 200` proves nothing
  [O]); kill is best-effort.
- **Firmware floor 10.2** (§4.9): token acquisition over this transport
  exists only as `getjwt`, and the machine has no pre-JWT path; a
  bootstrap below 10.2 (field `jdev/cfg/apiKey`) is reported
  **unsupported** before the socket opens.

## Message salts (spec §5)

Distinct from the §3 challenge salt: a random 4-hex-digit message salt
prepended as `salt/{salt}/{cmd}` to every encrypted plaintext [D v16
p. 9 step 8, p. 26 step 4]. Rotation uses
`nextSalt/{prev}/{next}/{cmd}` and **replaces the salt envelope — the
two never stack** (§7.2). The decision is pure —
`rotate_now(salt_age, commands_since_salt, socket_open)` /
`Salt.needs_rotation(now)` [P]: a closed socket never rotates;
`SALT_MAX_AGE_SECONDS` (1 h) or `SALT_MAX_USE_COUNT` (100) triggers it;
a reconnect starts a fresh salt with the fresh key exchange (§5.2). The
salt never appears in a log, exception or repr (§5.3, §9.1).

## Secured commands (visualisation password) (spec §6)

```
jdev/sys/getvisusalt/{user}                (fenc; answers {key, salt, hashAlg})
visuHash = UPPER( hashAlg("{visuPassword}:{salt}") )
secHash  = hex( HMAC-{hashAlg}(key = bytes.fromhex(key), msg = visuHash) )
jdev/sps/ios/{secHash}/{uuid}/{action}     (enc)
```

The HMAC message here is the **bare `visuHash`**, not `user:hash` like
the login chain [D v16 p. 14] (§6.1). `Code 500` on `ios` means the
visualisation password was wrong — mapped to the secured-password error,
distinct from a rejected command [D v16 p. 14]; `Code 200` still proves
nothing about the actuator — read back [O] (§6.2). The *secured* flag
belongs to the control, the password to the user [R] (§6.4).

`SecuredCommandQueue` stores **requests** (uuid, action, password
handle), never half-built commands, because the hash exists only once
the salt reply lands; **one `getvisusalt` round-trip per command and one
reply releases exactly one entry** (draining several entries on one
reply once replayed a failed "open gate" as a later "disarm"); an entry
whose age has reached `SECURED_COMMAND_TIMEOUT` (30 s) is dropped
expired — no late commands; a failed or unusable salt reply fails
**its own entry only** (`salt-rejected`/`salt-unusable`) (§6.4). The
visualisation password never appears in a `repr`, log or error.

## Encryption details (spec §7)

```
plaintext = "salt/{salt}/{command}"
cipher    = base64( AES-256-CBC(zeropad(plaintext)) )
wire      = "jdev/sys/" + ("enc" | "fenc") + "/" + percent_encode(cipher)
```

- AES-256-CBC with the session key and IV negotiated once per socket;
  **no per-message IV on the wire** [D v16 p. 27] (§7.1). `fenc` is
  identical except the Miniserver also encrypts its response value
  (§7.2).
- **Padding: zeros out, tolerant back.** Client cipher uses zero-byte
  padding [D v16 p. 26 "CBC, ZeroBytePadding"]; an aligned plaintext
  gains nothing (PKCS#7 would add a whole block). The plaintext carries
  **no terminator** — `crypto.encryption_plaintext(..., nul_terminated=…)`
  is the single named switch, and `None` (its default) takes
  `ENCRYPTED_COMMAND_NUL_TERMINATED`, which is `False`; the owner
  decision keeps that default. Note which helper carries it: the keyword
  lives on **`crypto.encryption_plaintext`**, and `commands.encrypted_command`
  has no `nul_terminated` keyword at all, although spec §7.2's example
  shows `encrypted_command(..., nul_terminated=False)` — the spec names
  the wrong helper, the one switch is the crypto one
  (`crypto.py`, `commands.py`). LC-R.2d-1 is the live check (§7.2). On
  the reply side `strip_reply_padding` is the one acceptance point and
  the encrypt path never calls it: it removes trailing NULs and a
  well-formed PKCS#7 pad (including PKCS#7 over NUL), at most two
  strips. The tolerance is [P], not another client's behaviour —
  Loxone's own client strips zero padding only, and an earlier [X] tag
  here was an over-claim (corrected by WP-F.7 S-21). Which padding
  firmware 17 really sends is LC-A.4-1 (§7.3).
- **Short final block:** right-pad the ciphertext with zeros to 16 bytes
  before decrypting (§7.3), and again in the `fenc` reply path (§7.7).
- **Decrypting an `fenc` reply** (§7.7): the session accepts **two
  shapes**, and only one of them has been observed.
  - **The whole envelope as one cipher — [O 2026-11-11].** The house
    Gen 1 (firmware 17.3.11.10) answered `getkey2` under `fenc` with a
    364-byte text that is not JSON: base64 of 17 AES blocks, so the
    whole `LL` reply was encrypted with the session key, not only its
    value (`LIVE-CHECKS.md` `LC-R.2a-1`, result "Fail — a third shape,
    fixed"). `MiniserverClient._whole_fenc_reply` — the concrete class;
    `MiniserverSession` is the contract it implements — decrypts such a
    text only while an `fenc` command is outstanding, and routes the
    plaintext reply. A text that still does not parse — or that arrives
    with no `fenc` command waiting or no session key — is discarded as
    unsolicited (`session.py:_route_text`), never turned into a
    failure.
  - **The value alone — §7.7's accepted reading, not an observation
    [I].** The value arrives as plain base64, not percent-encoded; a
    percent-encoded value is additionally accepted. Decode, pad,
    AES-256-CBC decrypt with the session key and IV,
    `strip_reply_padding`, parse as a clear reply. No capture has ever
    shown a value-only `fenc` reply; the shape is kept because the
    value-only reading is what §7.2/§7.7 describe, and dropping it
    would break a device that answers that way (`session.py`,
    `_decode_reply`). An **invalid nonempty encrypted success value** on
    this routed path is `fenc-reply-unusable`, never an empty success; a
    non-200 reply whose value does not decrypt is passed through as it
    arrived, because its code already says what happened. Where that
    error can be raised is narrow: the reply must have been routed to a
    waiting command, that command's form must be `fenc`, the value must
    be a nonempty string, a session key must exist, and the code must be
    `200` (`session.py:_decode_reply`); every other combination returns
    the reply untouched. A text the whole-envelope branch cannot read
    leaves the waiting request outstanding rather than failing it, so the
    caller still times out on it (`session.py:_request`).
  - Spec §7.7 describes the value-only shape only; the whole-envelope
    shape the code also handles is missing there. Recorded in
    `docs/rework/reports/WP-L.6.md` under "code vs spec".
  - A `401` on the request means "could not decrypt" [D v16 p. 27
    step 14] — which is why the key exchange must be first on the
    socket.
- The public key arrives as base64 SPKI between `CERTIFICATE BEGIN/END`
  markers, on one line with no line breaks on the observed device [O +
  R]; the loader strips whatever marker pair is present, decodes,
  imports and rejects a certificate chain, garbage, or anything that is
  not an RSA public key (reason `public-key-not-spki`) (§2.3,
  `crypto.load_miniserver_public_key`). **It is not SPKI-only in the
  code:** `load_der_public_key` also imports a **PKCS#1** `RSAPublicKey`
  DER, which I checked here with a locally generated key — both
  encodings load. Spec §2.3 (and the loader's own docstring) say SPKI
  only and name "a PKCS#1 wrapper" as taking the rejection door, so the
  code accepts one shape more than the spec states. The shape the device
  sends is SPKI and stays the documented one; PKCS#1 acceptance is an
  artefact of the backend's loader, not a rule of this library.
  Recorded in `docs/rework/reports/WP-L.6.md`.
- Auth-command **replies** are consumed by the machine and **never**
  forwarded to subscribers, never logged unredacted; when an encrypted
  auth command echoes only the outer `enc` route, classification comes
  from the outstanding request (§7.5). The one auth-path value that does
  leave the session is the machine's own `TokenChanged` event — the
  persistence exception stated under "Secrecy" below.

## Secrecy (spec §9)

Never in a log line, exception message, `repr`, diagnostic payload or
subscriber callback: passwords, password/visualisation hashes, the
`ios`/`checkuservisupwd` hash, exchange keys and challenge salts,
message salts, tokens (`repr` shows `***`), JWT text, the fetched public
key, and the `getkey2`/`getvisusalt` reply contents (§9.1). The
persisted token object (`contract.TokenData`) carries `token`,
`valid_until`, `hash_alg`, `unsecure_password` and — when a reply
supplied them — `token_rights` and `client_uuid`, and deliberately **no
password** (§9.2, `contract.py:TokenData`). The wire names are the
reply's, not the record's: `_store_new_token` and `_store_reply_fields`
read `validUntil`, `hashAlg`, `unsecurePass` and `tokenRights` off the
reply and write the fields above. Spec §9.2 still calls `token_rights`
"not yet carried" (gate item CG-G10-9); the field and `client_uuid` both
ship today, so the spec's sentence is stale and the field list above is
the code's. The client identity is not a secret, but §4.3's "not logged
either" is not what the code does: the transport logs every command it
sends at DEBUG through `command_for_log`, which masks the `getjwt` hash
slot and leaves the client-uuid slot behind it in place, so
`sent jdev/sys/getjwt/***/{user}/{perm}/{clientUuid}/{info}` does reach
the log. Recorded in `docs/rework/reports/WP-L.6.md` under "code vs
spec".

**The one exception is the persistence event, and it is deliberate.**
`MiniserverClient` forwards the machine's `TokenChanged` to
`subscribe_events`, with the transport's own client id filled in
(`session.py:_on_auth_event`), so that event's `TokenData.token` **is the
raw token text** and does reach an event subscriber. That is the
contract's persistence rule rather than a leak: `docs/contract.md`'s event
table reads "a fresh token was issued or refreshed — persist it now", and
`TokenData` is the record the token store writes, with `repr` showing
`***`. What this page's rule still means, absolutely, is that no
**auth reply** reaches a subscriber: no `getkey2`/`getkey` key, no
salt, no login or token hash, no `getvisusalt` reply content, and no
bare reply body. Spec §9.1 lists "tokens" among the values that never
appear "in a subscriber callback" without naming this exception, so §9.1
and the persistence contract contradict each other at exactly this point;
the code follows the persistence contract. Recorded in
`docs/rework/reports/WP-L.6.md` under "code vs spec".

## Constants (spec §10, module `const.py`)

`salt/{salt}/{cmd}` rotation: `SALT_MAX_USE_COUNT` 100,
`SALT_MAX_AGE_SECONDS` 3600; refresh: `MAX_REFRESH_DELAY` 86400 s,
`TOKEN_REFRESH_MIN_DELAY` 0.5 s, `TOKEN_REFRESH_MAX_FAILURES` 3;
`SECURED_COMMAND_TIMEOUT` 30 s; `TOKEN_PERMISSION` 4; `CLIENT_INFO`
`"aioloxone"`; `JSON_WEB_MIN_FIRMWARE` 10.2. `TOKEN_KEY_MAX_AGE` is
retired and never shipped (§10).

## Open protocol questions (spec §Improvements "Marked unknowns", LIVE-CHECKS.md)

The auth spec keeps this list under its **Improvements** section, not
under §10 (which is the constants table). What each id still owes, and
what is already recorded:

- **F#8** — non-ASCII credential encoding, UTF-8 vs latin-1 (§3.5).
- **F#12** — whether `killtoken` needs the raw token or the HMAC;
  `commands.killtoken` is the one call site (§4.8).
- **LC-A.2-1** — does firmware 17 ever answer 477 (§4.7).
- **LC-A.4-1** — refresh cadence, permission 4 lifetime, and which
  reply padding firmware 17 sends on the house (§4.6, §7.3).
- **LC-A.4-2** — the restarted client really walks
  `keyexchange` → `getkey` → `authwithtoken`; `checktoken` is **not**
  on that path (§4.4).
- **LC-A.5-1** — the undocumented pre-authentication close deadline
  (§1.2).
- **LC-R.2a-1** — the `fenc` reply encoding. **Recorded 2026-11-11**
  (owner's Gen 1, firmware 17.3.11.10): the whole `LL` reply arrives as
  one base64 cipher for `getkey2`, which the session now handles; the
  value-only shape stays accepted and unobserved. Still open inside the
  entry: whether the decrypted reply's control field is bare or carries
  a `salt/<hex>/` envelope — routing works either way (§7.7).
- **LC-R.2a-3** — the plain `keyexchange` form on firmware 17.
  **Result: open** in `LIVE-CHECKS.md`, although spec §2.4 cites it as
  an observation; the code sends the documented plain form (§2.4).
- **LC-R.2d-1** — the un-terminated aligned plaintext (§7.2).
- **LC-F.6-1** — the bare-JSON-string `authwithtoken` shape (§4.5).
- **LC-F.7-1…3** — the one-time key treatment and the first-401 retry;
  the outer-echo correlation fallback; the `getkey` reply shape
  (§3.1b, §4.4a, §7.4a).
- **LC-G.11-1** — see LIVE-CHECKS.md.

`LC-R.2a-2` is withdrawn ("path removed"): pre-JWT token acquisition is
unspecified and the floor stands at 10.2 (§4.9).
