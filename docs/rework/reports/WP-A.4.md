# WP-A.4 report: crypto, command builders and the auth/token state machine

Branch `wp/A.4-crypto-and-auth` cut from `main` at `5ac6160` (A.3 merged).
Package: `docs/rework/prompts/WP-A.4-crypto-and-auth.md`. Everything below
was run in `.wt/A.4`. Nothing pushed, tagged or merged.

## 1. Commits

```
e66dbbe protocol: extend timebase with Loxone local and unix converters
3d49e72 protocol: add crypto, command and auth constants
3ab57d1 protocol: add AES/RSA primitives and the credential hashes
ed21752 protocol: add text command builders and log redaction
5234a4d protocol: add the auth/token state machine and secured queue
6fe6f99 docs: drop the stale R4 windSpeed miscount claim
31c9d79 docs: add the auth protocol reference and the D7 decision record
e080e26 docs: log the A.4 live checks and changelog entry
```

This report is committed on top of those eight as
`docs(rework): add the WP-A.4 work-package report`; the printed report
footer carries the exact branch tip. No AI attribution trailers, no
`Signed-off-by` (AGENTS.md rule 11).

## 2. What changed and why

New modules (all under `src/aioloxone/protocol/`, sans-I/O per rule 4,
`cryptography` only per decision D6):

- **`const.py`** — every tuning value with a one-line source tag:
  `TOKEN_PERMISSION = 4` (owner decision D7; the fork asked 2,
  `const.py:56`), `MAX_REFRESH_DELAY = 1 day` [X lxcommunicator],
  `TOKEN_REFRESH_MAX_FAILURES = 3`, `TOKEN_REUSE_MIN_SECONDS = 100`
  [O fork `connection.py:2203`], salt rotation 100 uses / 1 h [O fork
  `connection.py:767-788`], `SECURED_COMMAND_TIMEOUT = 30` [policy fork
  `connection.py:886-905`], `CLIENT_UUID` — a freshly generated v4
  committed here, deliberately **not** the fork's id (a token is bound
  to its client [D v16.0 p. 30]; R8 §1.1), `CLIENT_INFO = "aioloxone"`.
- **`crypto.py`** — `HashAlg`; `user_password_hash` =
  `UPPER(hashAlg("{pw}:{salt}"))` and `hmac_hex` [D R4 §2.5];
  `load_miniserver_public_key` (SPKI between `CERTIFICATE` markers,
  rejects non-SPKI [O R4 §2.4]); `rsa_encrypt_session_key` (PKCS#1
  v1.5 [D p. 27]); `SessionKey`/`Salt` with `needs_rotation`;
  `encrypt_command`/`decrypt_control` — AES-256-CBC, `{iv_hex}:{cipher}`
  framing, control-field salt `{salt}::{cmd}` [D p. 26]; **zero
  padding** on encrypt [D p. 26 + X lxcomm `CryptoAdapter.js`
  ZeroPadding], decrypt also accepts PKCS7 because the fork's captures
  use it and the Miniserver terminates at the first NUL byte [R]. All
  secret-holding types define redacting `__repr__`.
- **`commands.py`** — every builder in the v16.0 **path forms**
  (verified against the v16.0 PDF text, not the fork): `getkey2` p. 29,
  `getjwt/{hash}/{user}/{perm}/{uuid}/{info}` p. 30, `authwithtoken`
  **without** the `jdev/sys` prefix p. 31, `refreshjwt` p. 31,
  `refreshtoken/` legacy with the load-bearing trailing slash p. 29,
  `checktoken` p. 31–32, `killtoken/{tokenHash}/{user}` p. 32,
  `getvisusalt`/`checkuservisupwd`/`ios` p. 34, plus `io`, `enc`,
  `keepalive`, `loxappversion3`, `secured_details`,
  `text_input_value`, `percent_encode_credential` (fork rule,
  `connection.py:218`; F#8 open) and `command_for_log` (fork port,
  `connection.py:108-128`, through `redaction.py`).
- **`auth.py`** — `AuthMachine` (`IDLE → KEY_EXCHANGE → TOKEN_CHECK |
  GET_KEY → AUTHENTICATED ⇄ REFRESHING`, `FAILED` terminal; replies
  routed by command word after salt stripping; bare-string
  `authwithtoken` success [O]); `Token` (+`to_data`/`from_data` for the
  contract's persistence), `KeySalt`, `parse_key_salt`,
  `unknown_user_suspected`; `refresh_delay = min(0.9·remaining, 1 day)`
  [X]; `SecuredCommandQueue` (FIFO, one reply releases one entry, 30 s
  expiry drops, `Code 500` → `LoxoneSecuredCodeError` [D p. 34]).
- **`timebase.py`** (extend) — `from_loxone_utc` is an **alias** of the
  A.3 `loxone_time_from_2009_epoch` (deliberately not a third copy of
  the epoch rule; A.8's `structure/firmware.loxone_timestamp` stays the
  firmware-timestamp home), plus `from_loxone_local(tz)`, `from_unix`,
  `from_unix_ms`.

Docs: `docs/protocol/auth.md` (state flow, every command with tag, the
eight fork deviations with reasons),
`docs/decisions/A.4-refresh-and-kill.md` (D7 as implemented),
CHANGELOG `## Unreleased`, LIVE-CHECKS (below), and the REVIEW-A.3
cosmetic carry-over: the stale "R4 §2.7 miscounted `windSpeed`"
attribution reworded in `docs/protocol/framing.md` and
`src/aioloxone/protocol/tables.py` — the R4 text (research doc
lines 203-204) actually **agrees** with the 68-byte layout; citations
now v16.0 p. 23 [D] + lxcomm `BinaryEvent.js` [X]. `WP-A.3.md` §3 keeps
its wording as the historical report of that package.

Tests: 100 new assertions across `test_crypto.py`, `test_commands.py`,
`test_auth.py`, `test_timebase.py`; suite total 534.

## 3. Protocol findings (evidence)

- Command shapes were taken from the v16.0 PDF itself, which resolved a
  latent mismatch: the query-string `getjwt` found in some third-party
  notes does not exist — the PDF's line for p. 30 is
  `jdev/sys/getjwt/{hash}/{user}/{permission}/{uuid}/{info}`, and
  `authwithtoken/{hash}/{user}` carries **no `jdev/sys/` prefix** [D].
  No contradiction found between R4 §2.5–2.8 and the v16 PDF on the
  points this package implements (hash formulas, encryption
  requirements, token commands); where they differ in emphasis (477)
  the tag follows the source actually seen.
- Padding is zeros [D p. 26, X lxcomm]; the fork's PKCS7 worked only
  because the Miniserver stops reading at the first NUL byte [R] —
  kept decrypt-compatible.
- The challenge `hashAlg` applies to the whole exchange [O, fork
  `connection.py:2197`]; the machine stores it per login.
- `authwithtoken` may answer as a bare JSON string instead of an LL
  envelope [O, `ll.py`] — treated as success, `TokenChanged` not
  re-emitted.
- Pre-10.2 firmware has **no documented token acquisition** over the
  text socket; `gettoken` is only routed as a reply word (the fork's
  quirk), never sent. Not guessed further — a new LC entry when such a
  device exists.
- D7 implemented as decided: permission 4, `checktoken` before use,
  refresh `min(0.9·remaining, 1 day)`, never kill after failed refresh
  (incl. connection-reason closes), kill only via `request_kill`.
- `F#8` and `F#12` remain open; both LIVE-CHECKS entries now name the
  ported single-place helpers (`percent_encode_credential` +
  `user_password_hash`; `commands.killtoken`). There is no separate
  findings ledger file in-tree — LIVE-CHECKS.md `## Open` **is** the
  ledger.

Live checks added (none run — no hardware contact): **LC-A.4-1**
refresh cadence + permission 4 on the house (read-only, two-day log);
**LC-A.4-2** first connect after HA restart runs `checktoken` →
`authwithtoken`. **LC-A.2-1** (477 on fw 17) stays open;
`_TOKEN_DEAD_CODES` in `auth.py` is the one-line extension point.

## 4. Non-vacuity (each defect reintroduced, watched it fail)

Each row: defect reintroduced in the file, full suite run
(`uv run pytest -q --no-cov`), exact failures, file restored from
backup and suite re-greened (534 passed after every restore). Recorded
in the commit bodies above.

1. **Lower-case `pwHash`** (`crypto.py`) →
   `test_hash_credentials_follows_the_loxone_auth_protocol` (both SHA1
   and SHA256 parametrised cases) + `test_user_password_hash_is_upper_hex`
   + `test_secured_queue_fifo_one_reply_per_command` — 4 failed.
2. **Plain `getjwt`** (`encrypted=False` in `_handle_getkey2`) →
   `test_fresh_login_requests_encrypted_jwt_with_d7_permission`,
   `test_getjwt_never_emitted_plain` — 2 failed.
3. **`killtoken` after the third failed refresh** (`_refresh_failed`) →
   `test_three_failed_refreshes_fail_without_killtoken` — 1 failed.
4. **Expired secured command sent** (expiry drop loop removed from
   `on_visusalt`) → `test_secured_queue_expiry_at_thirty_second_boundary`
   and `test_secured_queue_expired_never_sent_even_after_later_reply`
   — 2 failed. Variant, **queue drained on one reply** (the upstream
   API-15 bug) → `test_secured_queue_fifo_one_reply_per_command`
   — 1 failed.
5. **`command_for_log` returns the input** →
   `test_command_for_log_drops_every_secret` (all eleven parametrised
   builders) + `test_command_for_log_redacts_auth_secrets_but_keeps_paths`
   — 12 failed.

## 5. Verification (all run in `.wt/A.4`, all green)

| Command | Result |
|---|---|
| `uv run ruff check .` | All checks passed! |
| `uv run ruff format --check .` | 66 files already formatted |
| `uv run mypy` | Success: no issues found in 66 source files |
| `uv run pytest` | **534 passed**, per-module coverage gate active |
| `uv run python scripts/check_coverage.py` | OK — all 38 modules above 95 % |
| `uv run prek run --all-files` | 15/15 hooks Passed (incl. gitleaks, protected files, fast tests) |

Known churn: `scripts/__pycache__/sync-agent-files.cpython-314.pyc`
is tracked, but the `agent-files-test` hook re-bakes it with the
worktree's absolute paths, so in a worktree it can never byte-match
HEAD: with a freshly `git checkout --`'d copy prek reports that one
hook "files were modified" (its 17 tests pass), and the next run is
15/15 green. Left uncommitted and restored at the end either way.

Prek's first pass trimmed trailing whitespace in the new
`docs/protocol/auth.md`; squashed into its doc commit via `--fixup`
before the final green run.

## 6. Notes for dependants

- **A.5 (fake Miniserver):** answer `keyexchange` sent with the static
  AES key `"keyExchange"`; `getkey2` → `{key, salt, hashAlg}` (vary the
  salt, pick the algorithm per reply — the machine stores it); token
  replies per `_parse_token`'s expected JSON; `authwithtoken` may answer
  as a bare string (test both forms); one `getvisusalt` reply per
  queued secured command, in order.
- **A.6/A.7 (transport):** `AuthMachine.start(now, token,
  keyexchange=…)` takes the **finished** `jdev/sys/keyexchange/{b64}`
  string — the transport builds it (`random AES key` →
  `rsa_encrypt_session_key` → `commands.keyexchange`), because the
  machine holds no crypto state. Call `on_tick(now)` from the loop
  (no timers inside); honour `Send.encrypted`; persist the token on
  `TokenChanged` via the contract callback; call `on_close` on every
  socket close; `request_kill` **only** on entry removal (D7) —
  best-effort per its docstring. Auth replies stay out of subscriber
  forwarding and every logged command goes through `command_for_log` /
  `redaction.py` (AGENTS.md "Never"). Expect roughly one `refreshjwt`
  per day with permission-4 tokens (daily `MAX_REFRESH_DELAY` cap).
- **A.8:** reuse `timebase` — `from_loxone_utc` is an alias of the A.3
  helper; do not add a third epoch copy; the firmware-timestamp helper
  stays in `structure/firmware`.
- **B.4 (config flow):** `checkuservisupwd` builder is ready; the
  machine never sends it. `LoxoneInvalidCredentialsError` distinguishes
  rejected passwords (401/477 on `getjwt`) from transport faults.

## 7. Deviations and touched-settled things

- `start(..., *, keyexchange)` parameter instead of the machine owning
  the RSA step — keeps `auth.py` free of key material lifecycles;
  recorded in `docs/protocol/auth.md`.
- No `gettoken` builder (pre-10.2 acquisition undocumented); enum
  member `TOKEN_CHECK` (auto-valued) — the old name tripped the secret
  guard and S105 for no meaning.
- `authwithtoken` sent without `?tokenHash=true`: the flag belongs to
  the token→token `getjwt` flow we never send [D p. 30].
- Kill uses the documented HMAC form, the fork used the raw token —
  F#12 decides; `commands.killtoken` is the single call site.
- REVIEW-A.3 cosmetic carry-over done as specified (two locations;
  WP-A.3's own report left as history).
- Zero padding chosen over the fork's PKCS7 with a decrypt fallback —
  the one place where behaviour could differ on old firmwares; if
  LC-A.4-1/LC-A.4-2 ever show a Gen 1 rejecting zero-padded commands,
  the switch is one constant in `crypto.py`.
