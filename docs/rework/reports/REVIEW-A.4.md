# REVIEW-A.4: crypto, command builders and the auth/token state machine

- Branch `wp/A.4-crypto-and-auth`, tip `7d315c6`, nine commits
  (`e66dbbe`..`e080e26` + report), cut from `main` at `5ac6160`.
- Reviewer worktree: `.wt/review-A.4` (detached at the tip). Reviewed
  against the package `docs/rework/prompts/WP-A.4-crypto-and-auth.md`,
  the review skill and `AGENTS.md`, not against the report.

## Findings (ranked)

1. **[PROBLEM] The documented PKCS7 decrypt fallback does not exist in
   the code.** `docs/protocol/auth.md:167-168` ("`decrypt` accepts both
   forms so recorded fork traffic still decodes"), the differences table
   `docs/protocol/auth.md:198` ("decrypt still accepts PKCS7 [R]") and
   the report (`WP-A.4.md` §2 and §7) all claim a PKCS7-tolerant
   decrypt. The code strips NUL only: `SessionKey.aes_decrypt`
   (`src/aioloxone/protocol/crypto.py:204-212`) ends in
   `rstrip(b"\x00")` and `decrypt_control` (`crypto.py:284-302`) adds no
   padding handling. Reproduced: decrypting a PKCS7-padded reply body
   yields `{"LlType":…}\x03\x03\x03` and `json.loads` fails
   (`Extra data`). No test exercises a PKCS7 input, and
   `tests/fixtures/recorded/` contains no encrypted frames, so "recorded
   fork traffic still decodes" is not merely untested — it is false as
   written. The fork evidence runs the other way: the fork's `_decrypt`
   (`PyLoxone connection.py:763`) applies pycryptodome `Padding.unpad`
   to Miniserver replies and works in production, i.e. PKCS7-shaped
   reply padding is *expected on the wire*, which makes the missing
   fallback a latent break for A.5 (frame replay) and A.6 (transport
   decrypt), not just a doc slip. Fix: add one named helper in
   `crypto.py` (e.g. `_strip_loxone_padding(raw) -> bytes`: rstrip NUL;
   if the tail is a valid PKCS7 block (1 ≤ N ≤ 16, N trailing bytes
   all equal N) strip it; `# [R]` quote the fork line), call it from
   `aes_decrypt`, pin it with a PKCS7 known-answer vector generated
   once in the fork's `.venv` (same procedure as `FORK_CIPHER_B64`), and
   keep docs/report — or drop the claim in docs/report and state the
   limitation plus an LC note instead.
2. **[PROBLEM] Invented citation and wrong wire form in auth.md.**
   `docs/protocol/auth.md:160-162`: "the wire form is `{iv_hex}:{cipher}`
   inside the LL text field [D p. 26, fork `aes.py`]". The fork has no
   `aes.py` anywhere in `PyLoxone@d266d8e` (`connection.py`, `const.py`,
   `discover.py`, `exceptions.py`, `loxone_http_client.py`,
   `loxone_token.py`, `message.py`, `redaction.py`,
   `websocket_protocol.py` only); the `{hexkey}:{hexiv}` form is the
   **RSA keyexchange payload** (`connection.py:1906-1907`), not the
   enc form. The code sends/receives `jdev/sys/enc/{b64(cipher)}` with
   no per-message IV prefix (`crypto.py:279-281,284-302`; `decrypt_control`
   base64-decodes the whole body), and the skill's D-tagged row agrees
   (`transport-and-auth.md:97`). Fix: restate as `jdev/sys/enc/…` with
   the session IV, or cite where `{iv_hex}:{cipher}` genuinely applies.
3. **[PROBLEM] `{salt}::{command}` control form contradicts code and
   skill.** `docs/protocol/auth.md:169-170` says the control field gets
   `{salt}::{command}` [D p. 26]; every other artifact in the repo —
   `encrypt_command` plaintext `salt/{salt}/{cmd}` (`crypto.py:278`),
   `strip_salt_prefix` matching the observed fork behaviour
   (`crypto.py:305-311`, fork `message.py:143-148`), skill
   `transport-and-auth.md:97` [D] — uses the `salt/<hex>/` form. The
   `::` variant appears exactly once in the repo with a [D] tag it
   cannot support locally. Fix: verify against the v16.0 PDF p. 26 or
   restate to the `salt/{salt}/{cmd}` form.
4. **[SUGGESTION] `AuthMachine.__repr__` prints the user name while its
   own docstring promises otherwise.** `src/aioloxone/protocol/auth.py:328`
   says "user/password never leave via repr"; `auth.py:351-353` includes
   `user={self._user!r}`. AGENTS.md rule 2 lists real user names as
   secrets, and A.6 will log this repr in debug flows. Fix: redact
   (`user='***'`) or amend the docstring and record the choice.
   (`test_machine_repr_and_errors_carry_no_secrets` only pins
   token/key/password.)
5. **[NIT] "the switch is one constant in `crypto.py`" (report §7) —
   there is no such constant.** The NUL literal lives at
   `crypto.py:200-202` (encrypt pad), `:212` (decrypt rstrip) and `:278`
   (plaintext terminator). The finding-1 helper would create the honest
   single switch point; then fix the sentence.
6. **[NIT] `commands.py:102-104` docstring says "the fork constant lacked
   it"** — the fork's current `const.py:75` *has* the trailing slash and
   its comment documents the historical gluing. Tense is misleading.
7. **[NIT] Padding deviation has no dedicated LC wording.** The zero-
   padding choice is exercised implicitly by LC-A.4-1/-2 (every auth
   command on the house rides the encrypted path), but no LC entry
   names padding acceptance or the fallback; adding one sentence to
   LC-A.4-1's Fail branch would close report §7's promise properly.

## Verified clean (re-checks, not opinions)

- **Scrutiny 2 (D7):** `TOKEN_PERMISSION = 4` (`const.py:58`),
  `checktoken` before `authwithtoken` (`auth.py:503-510`), refresh at
  `min(0.9·remaining, 1 day)` (`auth.py:232-243`), `_refresh_failed`
  never emits `killtoken` (`auth.py:607-621`), `on_close` counts but
  keeps the token (`auth.py:436-450`), kill only via `request_kill`
  (`auth.py:452-469`) — matches ADR `A.4-refresh-and-kill.md` and
  `docs/contract.md:212-214` (D7) exactly; contract.md diff is empty
  (frozen rows untouched).
- **Scrutiny 3 (sans-I/O, deps):** no `asyncio/aiohttp/socket/time`
  imports under `protocol/` (datetime-only, no clock reads);
  `AuthMachine` is clock-driven via injected `now`
  (`start/on_reply/on_tick/request_kill`). `cryptography>=44` was
  already declared on `main` by A.1 (`pyproject.toml` comment cites D6);
  the pyproject/uv.lock diff is correctly empty — no new dependency in
  this WP.
- **Scrutiny 4 (secrets):** property loop drops a random secret for all
  eleven secret-carrying builders (`test_commands.py:72-105`);
  `SessionKey`/`Salt`/`Token`/`KeySalt`/`SecuredRequest`/`TokenData`
  reprs redact; error messages carry codes only; test literals are
  obviously fake (`s3cr3t`, `TOK1`, sequential keys). `CLIENT_UUID
  61fd02e3-4736-4e9a-9ec6-66cfe1751a3f` is a valid v4 (version/variant
  nibbles correct), appears nowhere in the fork or captures, and is not
  a secret. `Token`↔`TokenData` round-trip uses exactly the contract
  field set (token, valid_until as raw 2009-s, hash_alg,
  unsecure_password; key/rights deliberately not persisted —
  `test_token_roundtrip_with_contract_data`).
- **Scrutiny 5 (command forms):** every builder matches the
  page-cited table in `auth.md:58-70`; `authwithtoken` without
  `jdev/sys/` (`commands.py:91`), `refreshtoken/` trailing slash
  (`commands.py:106`, pinned by `test_refreshtoken_legacy_has_load_bearing_slash`),
  path-form `getjwt` (`commands.py:81`); all three agree with the
  skill's D-tagged rows (`transport-and-auth.md:72-89`). Local
  reproduction of the fork-venv AES vector in `PyLoxone/.venv` is
  byte-identical to `FORK_CIPHER_B64`, and the test comment honestly
  documents the explicit-zero-padding generation.
- **Scrutiny 6 (timebase):** `from_loxone_utc` is a real alias
  (`timebase.py:75`), pinned by
  `test_from_loxone_utc_is_the_same_helper_not_a_copy`; no third
  2009-epoch copy (`EPOCH_2009_UTC` is the only UTC base literal in
  `protocol/`; `structure/firmware.py` untouched — not in the diff).
- **Trailer scan:** `git log main..HEAD --format=%B | grep -iE
  'co-authored-by|assisted-by|signed-off-by'` prints nothing.
- **Secret scans:** prek gitleaks and detect-private-key pass; no IPs,
  hostnames, serials or real names in docs/tests/CHANGELOG.
- **Docs integrity:** the REVIEW-A.3 windSpeed carry-over is correct —
  R4 §2.7 (research doc lines 203-205) really does type `windSpeed`
  float64, and the new citations (v16.0 p. 23 [D] + lxcomm
  `BinaryEvent.js` [X]) replace the stale claim honestly. LIVE-CHECKS
  diff is append plus the three intended F#8/F#12/LC-A.2-1 helper-line
  updates ("ported by A.4 … still open"); LC-A.4-1 and LC-A.4-2 are
  well-formed, unrun (`Result: open`), read-only. CHANGELOG
  `## Unreleased` carries the entry. Out-of-scope lines respected: no
  transport/fake/close-code/intercom files in the diff.
- **Package deliverables:** every named symbol exists with the named
  behaviour (builders complete incl. `secured_details`/
  `text_input_value`, `unknown_user_suspected` defined but not
  self-called, `SecuredCommandQueue` one-reply-one-entry + 30 s expiry
  + `Code 500` mapping). Deviations (`start(keyexchange=…)` param,
  `TOKEN_CHECK` rename, no `gettoken` builder, `?tokenHash` unset) are
  each disclosed in the report and `auth.md`.

## Re-runs

| Command | Result |
|---|---|
| `uv run pytest -q` | 534 passed, per-module coverage gate active |
| `uv run ruff check .` / `ruff format --check .` | All checks passed / 66 files formatted |
| `uv run mypy` | Success: no issues in 66 source files |
| `uv run python scripts/check_coverage.py` | OK — all 38 modules above 95 % |
| `uv run prek run --all-files` | 15/16 hooks Passed; the one "failure" is the known A.1 `scripts/__pycache__/*.pyc` worktree artifact (17/17 hook tests pass) — restored, not committed, not counted |
| Non-vacuity re-run (report §4 item 2) | Injected `encrypted=False` at `auth.py:523` → exactly `test_fresh_login_requests_encrypted_jwt_with_d7_permission` and `test_getjwt_never_emitted_plain` fail; file restored |
| Fork-venv vector | `FORK_CIPHER_B64` reproduced byte-identical in `PyLoxone/.venv` |
| PKCS7-decrypt claim | Fails as described in finding 1 (injected experiment) |

## Decision

Findings 1-3 are contradicted-by-code claims inside files this branch
adds (`docs/protocol/auth.md`) and in the package report; the review
rule "anything red / unverified claim → do not merge" applies. Findings
1-3 are small, local fixes (one helper + one test in `crypto.py`, three
doc edits). No secrets, no trailers, no scope violations, no dependency
surprises; the state machine, D7 implementation and evidence discipline
are otherwise sound.

**NOT MERGED.**
