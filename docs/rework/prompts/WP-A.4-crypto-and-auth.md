# WP-A.4: Crypto, command builders and the auth/token state machine

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.4-crypto-and-auth` off `main` |
| Depends on | WP-A.3 (merged: `protocol/ll.py`, `protocol/timebase.py`) |
| Runs in parallel with | WP-A.8 … A.12 (file-disjoint); not with WP-A.3 or A.5 |
| Size | M (≈ 2 days) |
| Owner | **D6** (`cryptography` replaces `pycryptodome`; if unanswered, use it and say so), **D7** (JWT permission: 2 unless the owner said 4) |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.4 -b wp/A.4-crypto-and-auth main
cd ~/github/wt/aioloxone-A.4
```

Read first: `AGENTS.md`, `src/aioloxone/protocol/AGENTS.md` (if present),
`.agents/skills/loxone-protocol/SKILL.md`, `.agents/skills/aioloxone-lib/SKILL.md`,
`docs/contract.md`, and

- `docs/rework/research/04-loxone-protocol-and-features.md` §2.5 (auth and encryption), §2.6 (secured commands), §2.8 (codes incl. 477), §5 M11, §6.1 (lxcommunicator lessons)
- `docs/rework/research/01-current-state-audit.md` §3.1 rows "Token lifecycle", "Command encryption", "Secured commands", "Auth-reply filter", "Secret-free logging"; §3.4
- `docs/rework/research/07-platinum-gap-audit.md` §6 last row (cryptography instead of pycryptodome)
- `docs/rework/research/08-domain-switch-workplan.md` §1.1 row "Token request client info" (new client UUID; never reuse the old token)

## Goal

All cryptography and authentication logic as **sans-I/O** code in
`src/aioloxone/protocol/`, so A.6 only moves bytes:

1. Crypto primitives on `cryptography`: RSA public-key import of the
   Miniserver's odd PEM, RSA-PKCS1v1.5 key exchange, AES-256-CBC with zero
   padding, `enc`/`fenc` wrapping with salt rotation, HMAC-SHA1/SHA256.
2. Command builders for every protocol command the library sends, with one
   redaction function for logs.
3. An explicit `AuthMachine` state machine: input = parsed LL replies, close
   events and the clock; output = commands to send and events (token
   changed, authenticated, auth failed). It covers token login, token
   reuse, refresh, `checktoken` at start, kill on explicit request only,
   and the 401/477 paths.
4. A `SecuredCommandQueue` that never runs a secured command late.

## Inputs

### Specification sources (clean room — WP-R §3)

R.1 rewrites this section: an **implementation run reads specifications, not
the reference project**. Read, in order:

- `docs/spec/<this package>.md` and `docs/spec/vectors/*.json` — behaviour,
  states, wire effects and language-neutral test vectors, written by the R.2
  spec team. If the spec for this package does not exist yet, report
  `BLOCKED: docs/spec/<this package>.md missing (R.2)` and stop: the fallback
  this prompt used to offer — reading the reference implementation — is exactly
  what WP-R removes.
- `docs/contract.md`, `schema/`, `src/aioloxone/contract.py` — the A.2 session
  contract.
- `docs/protocol/` and `docs/controls/` — in-repo protocol and control notes.
- `docs/rework/research/` — the in-repo research copies (R.2 strips their
  reference file:line citations so they can be allow-listed whole).
- Loxone documents in `~/Library/Caches/pyloxone/` (cite file and page, as the
  corpus does), `LIVE-CHECKS.md` results (a result is a fact), and
  `loxone/lxcommunicator` as a behaviour reference — read, cite `[X]`, never
  transcribe.

The map below names files in the reference project. It is for the **R.2 spec
team**, who may read everything and turn it into prose in `docs/spec/`. An
implementation run must not open, grep, `git show` or `git log -p` it, nor
anything else under the reference checkout, `legacy/` or an installed
`pyloxone*` package: the guard deny rules and `scripts/provenance/run_gate.sh`
make that a failed run, not a judgement call.

make that a failed run, not a judgement call.

Where a section below cites a reference file, line or test, that citation
is provenance for R.2 to restate as behaviour in `docs/spec/`: implement
the rule, never the citation.
#### Reference implementation map (spec team only)

Paths relative to `/Users/alexandergeeraerts/github/PyLoxone/`. Port
behaviour, not structure; the fork mixes all of this into one class.

- `custom_components/loxone/pyloxone_api/connection.py`
  - `command_for_log` `:108-128` (secret-free logging)
  - auth-command list and `is_auth_response` `:159-188` (A.3 has
    `is_auth_response`; keep the list in one place)
  - `SecuredCommand` `:201-216`, `percent_encode_credential` `:218-229`
  - `_check_auth_response` `:632-652`, `_signal_token_changed` `:654`
  - `_send_text_command` encryption part `:693-747`, `_decrypt` `:749`,
    `_generate_salt` `:767`, `_new_salt_needed` `:777`
  - `_refresh_token` `:790-808`, `_hash_token` `:810-845`
  - `_secured_command_text` `:847-884`, `_pop_secured_command` `:886-905`,
    `_drop_secured_command` `:906`
  - `_hash_credentials` `:912-934`, `kill_token` `:936-968` (VERIFY note
    at `:951`)
  - the auth branches of `_websocket_event` `:2127+`: keyexchange `:2172`,
    getkey2 `:2182-2230` (client id string at `:2219-2221`), getvisusalt
    `:2248+`, gettoken/getjwt `:2290+`
  - the pycryptodome imports `:30-34` (to be replaced)
- `custom_components/loxone/pyloxone_api/loxone_token.py` (57 lines):
  `LxJsonKeySalt`, `LoxoneToken.seconds_to_expire`.
- `custom_components/loxone/pyloxone_api/const.py`: `TOKEN_PERMISSION`,
  `SALT_*`, `IV_BYTES`, `AES_KEY_SIZE`, `SECURED_COMMAND_TIMEOUT` (30 s),
  `MAX_REFRESH_DELAY`, `TOKEN_REFRESH_MAX_FAILURES`, the `CMD_*` strings
  (note the trailing `/` on `CMD_REFRESH_TOKEN` for pre-10.2 firmware).
- `custom_components/loxone/pyloxone_api/redaction.py` (92 lines): only the
  log-redaction ideas; credential-state redaction belongs to A.8.
- Tests with known-answer vectors and edge cases:
  `tests/test_cov_connection_token.py` (713 lines; e.g.
  `test_hash_credentials_follows_the_loxone_auth_protocol` `:646`,
  `test_refresh_token_command_legacy_firmware` `:497`,
  `test_refresh_response_401_resets_the_token_and_asks_for_a_reconnect`
  `:611`), `tests/test_connection_unit.py` (675), `tests/test_111_nfc_credential_leak.py`
  (redaction expectations).

### Research

R4 §2.5 is the authority for the wire forms. Differences from the fork that
this WP adopts (all from R4 §5 M11 and §6.1):

- `checktoken/{tokenHash}/{user}` at start instead of a blind refresh.
- Refresh at `min(0.9 × remaining, 1 day)` (lxcommunicator); the fork
  waits half the lifetime (`test_refresh_loop_sleeps_half_the_lifetime…`
  `:198`). Put the rule in `refresh_delay(remaining)`.
- Never kill a token after a failed refresh; kill only on explicit
  removal (`killtoken`, encrypted).
- `477` = invalid token, treated like 401: drop the token, password login.
- A new client UUID and info string for `aioloxone` (not the fork's
  `edfc5f9a-…/pyloxone_api`); a token issued to another client is never
  reused (R8 §1.1).

### Code from earlier WPs

A.2: `contract.TokenData`, `errors.py`. A.3: `protocol/ll.py`
(`parse_ll`, `LLResponse`, dialects), `protocol/timebase.py`.

## Deliverables

- `src/aioloxone/protocol/crypto.py`: `load_miniserver_public_key(pem: str)`
  (strip `-----BEGIN CERTIFICATE-----` markers, rejoin the one-line base64,
  import as SubjectPublicKeyInfo), `SessionKey` (AES key 32 B, IV 16 B,
  `random` injectable for tests), `rsa_encrypt_session_key(pub, key) ->
  str` (`"{hexkey}:{hexiv}"`, PKCS1v1.5, base64), `aes_encrypt(cmd: str)`
  and `aes_decrypt(data)` with zero padding, `Salt` (hex, use count, age;
  `needs_rotation(now)` after 100 uses or 1 h, never on a closed socket),
  `encrypt_command(cmd, salt, rotate_to=None, *, fenc=False) -> str`
  (`jdev/sys/enc/{urlenc(b64(AES("salt/{s}/{cmd}\0")))}` or
  `nextSalt/{old}/{new}/{cmd}`), `hmac_hex(alg, key_hex, msg)`,
  `user_password_hash(alg, password, salt)` (UPPER hex).
- `src/aioloxone/protocol/commands.py`: builders returning strings, one
  per command: `io(uuid, action)`, `ios(hash, uuid, action)`,
  `keyexchange(b64)`, `getkey2(user)`, `getjwt(hash, user, permission,
  client_uuid, info)`, `authwithtoken(hash, user)`, `refreshjwt(hash,
  user)`, `refreshtoken_legacy(hash, user)`, `checktoken(hash, user)`,
  `killtoken(hash, user)`, `getvisusalt(user)`, `checkuservisupwd(hash)`,
  `enablebinstatusupdate()`, `loxappversion3()`, `keepalive()`,
  `secured_details(uuid)`. Plus `command_for_log(cmd) -> str` (replaces
  every hash, token, key and the encrypted blob with `…`),
  `percent_encode_credential(value)` (fork rule, with the open question F#8
  in its docstring), `text_input_value(value)` (encode only `%`, `/`, `?`,
  `#`; fork `text.py:25` and WP-7.8 history; F#31).
- `src/aioloxone/protocol/auth.py`:
  - `Token` (frozen: token, key, valid_until (aware datetime from seconds
    since 2009 UTC), rights, unsecure_password, hash_alg) with
    `to_data()`/`from_data()` matching `contract.TokenData`.
  - `AuthMachine`: states `IDLE → KEY_EXCHANGE → (CHECK_TOKEN |
    GET_KEY) → AUTHENTICATED → REFRESHING → AUTHENTICATED`, plus
    `FAILED`. Methods `start(now, token: Token | None) -> list[Action]`,
    `on_reply(LLResponse, now) -> list[Action]`, `on_tick(now)`,
    `request_kill() -> list[Action]`. `Action` is a union of
    `Send(command, encrypted: bool)`, `Emit(event)`, `Fail(error)`.
  - Handles: `getkey2` with `hashAlg` per response (SHA1 or SHA256), JWT
    request **encrypted** (a plain one gets 400), `authwithtoken` with
    `?tokenHash`, `refreshjwt` and the legacy `refreshtoken/` with the
    trailing slash for pre-10.2 firmware (decided from the firmware version
    passed to `start`), 401 and 477 → drop token, password login once, then
    `Fail(LoxoneInvalidCredentialsError)`; refresh failures counted
    (`TOKEN_REFRESH_MAX_FAILURES` 3) without killing the token.
  - `unknown_user_suspected(first: KeySalt, second: KeySalt) -> bool`:
    salt changed **and** `hashAlg == SHA256` (R4 §2.5 pitfall [O]). The
    machine does not call it on its own; the config flow (B.4) can.
  - `SecuredCommandQueue`: FIFO of `SecuredRequest(uuid, action, code,
    created)`; `push`, `on_visusalt(reply, now) -> Send | Drop`; entries
    older than 30 s are dropped with a `SecuredCommandExpired` result, never
    sent (safety property for gates and alarms). `Code 500` on `ios` →
    `LoxoneSecuredCodeError`.
- `src/aioloxone/protocol/timebase.py` (extend): `from_loxone_utc(s)`,
  `from_loxone_local(s, tz)`, `from_unix(s)`, `from_unix_ms(ms)`.
- Constants module `src/aioloxone/protocol/const.py` with the values above
  (each with a one-line source comment) and `CLIENT_UUID` (generate once, a
  fixed v4 UUID literal committed in this WP) and `CLIENT_INFO = "aioloxone"`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| `pwHash = UPPER(hashAlg("{password}:{userSalt}"))`, `hash = HMAC(hexkey, "{user}:{pwHash}")`, keep HMAC hex case | D | R4 §2.5 | `user_password_hash`, `hmac_hex` | – |
| `hashAlg` varies per response; salt is a nonce | O | R4 §2.5 | `AuthMachine` | – (settled) |
| Public key is SPKI inside CERTIFICATE markers, one line | O | R4 §2.4 step 2 | `load_miniserver_public_key` | – (settled) |
| `getjwt` must be encrypted on HTTP-only Gen 1 | D | R4 §2.5 | `AuthMachine` | – |
| Refresh at `min(0.9·remaining, 1 day)` | X | R4 §6.1 lxcommunicator | `refresh_delay` | LC-A.4-1 (read-only: log refresh times over two days on the house, permission per D7) |
| `checktoken` at start | D | R4 §2.5, M11 | `AuthMachine.start` | LC-A.4-2 (first connect after an HA restart uses `checktoken`, then `authwithtoken`; observe in debug log) |
| 477 = invalid token | X | R4 §2.8 | `AuthMachine.on_reply` | LC-A.2-1 (existing) |
| `killtoken` form for JWT | D (VERIFY) | fork `connection.py:951`, F#12 | `commands.killtoken` | F#12 (ported, open) |
| Credential percent-encoding UTF-8 vs latin-1 | I | fork `connection.py:218`, `config_flow.py:210`, F#8 | `percent_encode_credential` | F#8 (ported, open) |
| Salt rotates after 100 uses or 1 h, not on a closed socket | O | fork `connection.py:767-788` | `Salt.needs_rotation` | – |
| Secured command expires after 30 s | policy | fork `const.py`, `connection.py:886-905` | `SecuredCommandQueue` | – |
| `Code 500` on `ios` = wrong visualisation password | D | R4 §2.6 | `SecuredCommandQueue` | F#33 (alarm, integration side) |
| JWT permission 2 vs 4 | decision | D7, fork `const.py` | `const.TOKEN_PERMISSION` | LC-A.4-1 |

## Tests

- Known-answer tests: HMAC/hash vectors from
  `docs/spec/vectors/auth.json` (R.2 writes them language-neutrally, both
  algorithms), AES round trip with a fixed key/IV plus a recorded ciphertext
  computed with `openssl enc` (document the exact command in the test),
  RSA: encrypt with a test keypair's public half, decrypt with the private
  half. Do not generate a vector inside the reference project's environment:
  the first A.4 run did, and WP-R §5.4 replaces those vectors precisely
  because of it.
- `AuthMachine` scenario tests as tables of (reply in → actions out):
  fresh login; token reuse with `checktoken` OK; `checktoken` 401 →
  password login; refresh success emits `TokenChanged`; three failed
  refreshes → `Fail(LoxoneTokenError)` and **no** `killtoken`; 477 →
  password login; pre-10.2 firmware uses `refreshtoken/`; a plain `getjwt`
  is never emitted; `request_kill` emits an encrypted `killtoken`.
- `SecuredCommandQueue`: FIFO order, expiry at 30.0 s boundary with an
  injected clock, `Code 500` mapping.
- `command_for_log`: no token/hash/HMAC substring survives for every
  builder (property-style loop over builders with random secrets).
- **Non-vacuity proof:** reintroduce (1) a lower-case `pwHash`, (2) a
  plain `getjwt`, (3) `killtoken` after the third failed refresh, (4)
  sending an expired secured command, (5) `command_for_log` returning the
  input; each must fail named tests. Record in the commit bodies.

## Documentation

- `docs/protocol/auth.md`: the state diagram, every command with its tag,
  the differences from the fork and why.
- `docs/decisions/A.4-refresh-and-kill.md` (refresh rule, kill only on
  removal, permission per D7).
- `CHANGELOG.md` `## Unreleased`; `LIVE-CHECKS.md`: LC-A.4-1, LC-A.4-2;
  update F#8 and F#12 "ported to A.4, still open".

## Out of scope

Sockets, retries and backoff (A.6/A.7), the fake server (A.5), close-code
policy (A.7), secured details parsing for intercom video (A.6/B.22),
`checkuservisupwd` flows in the integration (post-1.0).

## Rules
- **Clean room (WP-R §3).** Implement from `docs/spec/`, `docs/contract.md` and
  `schema/`, `docs/protocol/` and `docs/controls/`, the in-repo
  `docs/rework/research/` copies, the Loxone PDFs with page numbers and
  `LIVE-CHECKS.md`. Do not open, grep, `git show` or `git log -p` the reference
  checkout (`~/github/PyLoxone`, `~/github/wt/*PyLoxone*`), `legacy/`, or an
  installed `pyloxone*` package: the reference map above is R.2 input. A missing
  spec is a `BLOCKED` report, not a licence to read code.
- **Improve, don't re-port (WP-R §5).** Read §5 before you design: §5.1 lists
  inherited defects you must not reproduce, §5.2 keeps API changes additive and
  gated, §5.3 single source of truth, §5.4 tests that prove more, §5.5 design
  and performance, §5.6 what "better" does not mean. Name in your report which
  §5 item each deliberate improvement answers.

- Sans-I/O: no asyncio/aiohttp/socket imports in `protocol/`.
- Secrets never appear in logs, exceptions, `repr` or test output; every
  class holding secrets defines a redacting `__repr__`.
- Runtime dependency: `cryptography` only (D6). Remove nothing from the
  fork; you do not touch it.
- Do not push, tag, publish, open PRs or issues. Do not contact the live
  Miniserver or Home Assistant; no `mcp__loxone__*` tools.
- Conventional commits (`feat(auth): …`, `feat(crypto): …`), bodies citing
  fork lines and R4 sections; no AI attribution trailers
  (`AGENTS.md` rule 11).
  No `Signed-off-by`.

## Verification

```
cd ~/github/wt/aioloxone-A.4
uv sync --locked --all-extras
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
uv run prek run --all-files
```

## Report

README §4.8, plus: the permission used (D7), the new client UUID, every
deviation from the fork's auth behaviour with its reason, and any rule in
R4 §2.5 the Communicating v17 PDF contradicts (page number).
