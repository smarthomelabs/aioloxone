# WP-G.11 — report: protocol and auth spec fixes

| | |
|---|---|
| Package | [WP-G.11](../prompts/WP-G.11-protocol-and-auth.md) — one wrong vector, message mapping, routing, the auth machine's holes |
| Branch | `wp/G.11-protocol-and-auth` off `main` at `df26724` |
| Worktree | `.wt/G.11` — the shared checkout was not touched |
| Written | `docs/spec/protocol.md`, `docs/spec/auth.md`, vectors `framing` / `tables` / `timebase` / `ll` / `crypto` / `auth-commands` / `auth-machine`, new `docs/spec/vectors/messages.json`, `LIVE-CHECKS.md` (dated notes + `LC-G.11-1` above `## Settled`), this report |
| Not written | `transport.md` (G.12), `contract.md` (gate ids cited only), `structure.md` (G.13), controls (G.14), `src/`, `tests/` |
| Findings | T-6, T-14…T-17, T-22…T-34, T-59…T-70 from `REVIEW-2026-11-03-lib-spec.md`, as scoped by the WP-G.11 prompt (the transport halves T-24-transport, T-25-transport, T-29, T-34-transport are G.12's; the SR-4.3 sentence is mirrored here and owned elsewhere by G.13/G.14) |
| CHANGELOG | no line: spec and vectors only, no shipped behaviour and no shipped name changes — the F.12 call applies. The shipped names this spec now *implies* (additive surface of `protocol.md` §10.6) are listed there and each is marked additive under CG-5 for the G.10 lane. |

Environment note, stated for the record: mid-session the branch this
worktree was cut from was rewritten by the owner and the worktree moved to
the rewritten tip (`df26724`, the commit that adds this package's prompt).
The already-drafted edits were re-verified against the newer base — the
auth lane at `df26724` already carried the WP-F.7 retry/fenc work, so the
T-28/T-30 fixes here are written **against that** text, not against the
older one. Nothing from the newer base was lost (`git diff HEAD` showed
only this package's own changes at every commit).

Commits, oldest first:

| commit | subject |
|---|---|
| `4655c6a` | docs(spec): repair the estimated-bit framing vector and add header cases |
| `a93827c` | docs(spec): add table, timebase and dialect vectors and a messages file |
| `d99cdb5` | docs(spec): map messages to events, decide routing, name the public surface |
| `add65eb` | docs(spec): first-401 retry without an age gate, fenc challenges, fatal closes any-state |
| `f631001` | docs(spec): rebuild the auth-machine vectors around the fixed table |
| `cd40d6c` | docs(spec): fenc wire form, securedDetails, spaced-user chain, nextSalt correction |
| `5ff9025` | docs(live-checks): date-note eight entries and add LC-G.11-1 |
| `6bd58e9` | docs(spec): close the minors the review table lists for this lane |

## 1. Finding dispositions

| id | disposition |
|---|---|
| **T-6** | blocking, fixed: `framing.json` reserved-byte case now gives `030600ff00000000` → `{6, false, 0}`; dedicated cases pin `0xfe → false`, `0x01 → true`; dated correction note in the file's `note`. |
| **T-14** | fixed: new `auth.md` §8.4 maps **every** machine reason to (contract error, `AuthRequired` reason ∣ none) — it is written to be adoptable verbatim as **CG-G10-7**'s content. |
| **T-15** | fixed: one any-state row `any.close-fatal` outranks every per-state `close` row; vectors spell 4003 in KEY_EXCHANGE, 4006 in GET_KEY, 4003 in REFRESHING (plus the AUTHENTICATED pair). |
| **T-16** | fixed: `failed.new-pass` is FAILED + `start` → **KEY_EXCHANGE**, send `keyexchange`, reset per-pass counters only; vector `am-failed.new-pass` carries `refresh_failures: 3` over. |
| **T-17** | fixed: `protocol.md` §3.6 maps identifier → event with snapshot field names (`timers`→`entries`, weather `last_update` as aware datetime, `confirmed=True`, text tables → `TextStateEvent` **only** [P decision written]); new `vectors/messages.json`, 10 cases, ≥ 1 per row. |
| **T-22 (auth half)** | fixed: §4.9 is `[P on D v16 p. 4, 29]` — the floor is the library's decision on documented JWT facts; `LC-R.2b-1` carries the dated note withdrawing its 7.0-floor framing. |
| **T-23** | fixed: `protocol.md` §10.6 names `ProtocolDiagnostic` (+ fields), `TextFile`, `Dialect.BARE_JSON_STRING` and the two other matrix members, `ll_value_shape` **as a function over `parse_ll`'s result** (§6.4 text corrected to match), the minutes pair, `recognise_html_error`, `weather_entry_time` — each marked additive under CG-5 with its module. |
| **T-24 (spec half)** | fixed: the id-1 file reading retagged **[I]** under `LC-F.8-1`; new §3.5 rule "while a file request is outstanding, a text body under id 0 **or 1** completes it"; framing vectors `stream-header-1-text-file`, `stream-exact-header-1-empty-text-file`, `stream-estimated-id-1-text-file-mismatch`; `LC-F.8-1` Fail branch widened by dated note. |
| **T-25 (spec half)** | fixed: §6.7 split into decidability vs addressability; envelope-less replies resolve the **oldest outstanding command**; `authwithtoken` serialised end-to-end citing [X] the client's single-in-flight request; transport §4.2 mirror is **G.12**'s. |
| **T-26** | fixed: new `protocol.md` §6.5a defines dialect = key spelling × value type with the **seven-name set**; `ll.json` gained `upper-code-object-token-auth-shape`, `lower-code-string`, `upper-code-404-string`; `auth-machine.json` `value_shape` now uses the same names (`envelope-object` → `upper_code_object`/`lower_code_object`, `bare-string` → `bare_json_string`); `LC-F.6-1` note names the shared vocabulary. |
| **T-27** | fixed: `token-check.200-check` → **AUTHENTICATED**, stores `validUntil` + `unsecurePass` (+`tokenRights` when present), no `TokenChanged`, no follow-up `authwithtoken`; vector rebuilt. |
| **T-28** | fixed as the prompt directs: the **first** 401 to any token command retries **once** with a fresh `getkey` **whatever the key's age**; the **second** 401 drops the token; the rule is retagged **[P] anchored on LC-F.7-1** (its dated note records the dead-code finding); every `token-key.200-*` row stores `key_issued_at`; the retry vectors carry `stale_key_retry_used: true`; `TOKEN_KEY_MAX_AGE` retired (never shipped → no public-surface removal). |
| **T-30** | fixed as owner decision, default written (§1.1, §7.6): `getkey2`, `getvisusalt` and the authenticated-socket `getkey` ride **fenc**; `keyexchange` and the **pre-auth token-auth `getkey`** stay plain [P] citing the [X] one-time-salt fetch behaviour; the "salt is a nonce" claim corrected in §3.1 (userSalt is **stable per user** [D v16 p. 29]; the *key* is the one-time value). Affected vectors updated (`encryption: fenc` on getkey2/getvisusalt sends and `authwithtoken`-after-drop `getkey2`). |
| **T-31** | fixed: rows `token-check.423` / `refreshing.423` → FAILED `user-disabled` **fatal** [D v16 p. 34], both spelled as vectors; `423` removed from every retryable list (§4.7, §8.2). |
| **T-32** | fixed: `acquire.200` / `refreshing.200` store `tokenRights` **as the reply's integer**, cited v16 p. 16–17 + p. 30; §9.2 persists it; contract surface named as **CG-G10-9** (cite-only). |
| **T-33** | fixed: §4.3 cites **CG-G10-10** for the client-uuid persistence mechanics; the rule text stays, the gate is not decided here. |
| **T-34** | fixed: `keyexchange.401` → **connection class**, reason `public-key-stale`; `PUBLIC_KEY_FAILURE_LIMIT` (3, `const.py`) with a repair hint at the limit; §2.6 option (a) written as the v1 ruling — key refetched **every pass**, storing nothing, diverging knowingly from v16 p. 8/p. 26 "store on the client"; CG-PK-1 marked **v2**. Vector `am-keyexchange.401-limit`. |
| **T-59** | fixed: `LC-R.2d-1` dated note 2 spells out that the entry's "terminated with a single NUL" text is stale against the normative `nul_terminated=False`. |
| **T-60** | fixed: §9 base table separates `validUntil` ("seconds since 1.1.2009", **no timezone in the document** — the UTC reading is **[I]**, **LC-G.11-1** new) from weather `lastUpdate` (uint32 **UTC [D p. 22]**). |
| **T-61** | fixed: ceilings corrected to `2077-01-19T03:14:07Z` (signed int32) and `2145-02-07T06:28:15Z` (uint32), "both signs" dropped for the unsigned field, the duplicated `to-2009-cross-check-unix-offset` case de-duplicated (`2008-12-31T00:00:00Z → -86400`), `weather-entry-time-*` family added, `1e9 = 2^30` wording fixed. |
| **T-62** | fixed: `LC-A.3-2` dated notes — the record is **28 + 24 × count**, the body's `24 + 24 × count` is called out as a typo; `daytimer-zero-count` pins the 28-byte zero-count record. |
| **T-63** | fixed here (this file's half): §4.2 mirrors the SR-4.3 case-insensitivity sentence (compare case-folded, store as parsed). `structure.md`/controls mirrors are G.13/G.14's. |
| **T-65** | fixed: §3.2.1 per-state decision table (0x03-led frame under an exact body, `nLen = 8` body starting `0x03`, short frames); §10.6 holds the canonical diagnostic/reason list with the raise-vs-value ruling — `minutes-out-of-range` **raises** (both directions, §9.4 reworded), `ll-unparsable` **raises**, and the split rule is one sentence (survives → value, cannot → raise). |
| **T-66** | fixed: §4.2's recipe corrected to `UUID(bytes_le=raw16)` + `str(u)[:23] + str(u)[24:]`, and the false "generic fields accessor byte-swaps Data4" claim removed. |
| **T-67** | fixed: §6.8 rules **outbound `jdev/` only [P]** (`dev/` is the deprecated XML spelling, v16 p. 13) and §6.5 names the single HTML recogniser `recognise_html_error` (§10.6 lists it). |
| **T-68** | fixed: missing vectors added — text in AWAIT_HEADER (`stream-text-without-header-is-reply`), 1-byte stream frame (`stream-single-byte-frame-is-not-a-header`), zero-length ids 1/3/4/7 (`stream-exact-header-{1,3,4,7}-empty-*`), truncated entries (`weather-truncated-entry-second-record`, `text-truncated-inside-text-field` already), §6.9 auth-word set (`auth-word-set-dev-echo`, `auth-word-set-io-echo-not-auth`), reverse minutes out of domain (`to-minutes-midnight-out-of-domain`); the §10.3 round-trip claim now points at real reverse cases (`to-minutes-*`, `to-2009-*`). |
| **T-69** | fixed: the plain set is [P]/[D]-as-policy, not [D] (§1.1); `getkey` "one-time" retagged **[X + P]** — the documents state neither single use nor expiry (LC-F.7-1 measures any); 477 marked as code that client **emits itself**, so the [X] does not evidence the device; "getjwt-only" is [P on D] (§4.9); the N-1 `getkey`-form precision applied exactly (`_getOneTimeSalt` passes no form; `getSaltedHash` uses REQUEST_RESPONSE_VAL only under the feature). |
| **T-70** | fixed: HMAC vector `login-hash-hmac-sha1-spaced-user` (raw `test user` in the message) paired with `getjwt-spaced-user-encoded-path` (encoded `test%20user` in the path); `nextSalt` plaintext added to §7.2 and `routing-nextsalt-envelope-stripped` corrected to the replaces-never-stacks shape; `encrypted-wire-form-fenc`, `secured-details-path-form` and three `publickey-loader-*` vectors added; `refresh_failures` is **per session** (§4.6, `am-failed.new-pass` pins carry-over); `idle.kill-requested` discards locally with `TokenKilled` and **sends nothing**; the dangling row id behind `am-token-check.401-retry-already-used` is closed by the rename to `am-token-check.401-second`. |

## 2. The two owner decisions, as written defaults

1. **The fenc table (§7.6, "owner decision, default written here", owner
   q.4):** `getkey2`, `getvisusalt` and every `getkey` on an authenticated
   socket ride `fenc`; `keyexchange` and the pre-auth token-auth `getkey`
   are the only plain lines. The old "single-use nonce material" argument
   for a plain `getkey2` is recorded as superseded, with the accepted cost
   (one extra AES pass before login, the §7.7 parse on two more replies)
   and the one-cell flip path named. The pre-auth `getkey` plainness is
   kept as a named [P] divergence from Loxone's encrypted token path with
   its own one-cell flip.
2. **The NUL terminator (§7.2, owner q.2):** `nul_terminated=False`
   stands, and the safety of that default now rests explicitly on the
   §4.4a first-401 rule: an aligned-plaintext rejection costs one fresh-key
   retry and never a token or a password re-entry. `LC-R.2d-1` carries the
   matching dated correction.

## 3. Vector ledger and recompute commands

All new/changed expectations were computed twice with independent
tooling; nothing was computed inside any earlier project's environment.
Placeholder material only — no digest-looking strings outside the KAT
files, no secrets.

| family | cases (added `+` / changed `~`) | tooling |
|---|---|---|
| `framing` | `~` reserved-byte T-6 fix; `+` `parse-header-estimated-clear-high-reserved-bits`, `parse-header-estimated-set-low-bit-only`, `stream-text-without-header-is-reply`, `stream-exact-header-1/3/4/7-empty-*`, `stream-estimated-id-1-text-file-mismatch`, `stream-nlen8-body-interrupted-by-header-shaped-frame`, `stream-single-byte-frame-is-not-a-header` | `python3 -c "import struct;print(struct.unpack('<BBBBI',bytes.fromhex('030600ff00000000')))"` and the `struct.pack('<BBBBI',3,id,flags,len)` inverse for every header; stream cases are header-hex concatenations checked by re-unpacking. |
| `tables` | `+` `daytimer-zero-count`, `weather-truncated-entry-second-record` | `struct.pack('<16sdi', uuid16, 0.5, 0)` (28-byte record) and the weather record from the v16 p. 22–23 structs; both re-read by hand-unpacking. |
| `timebase` | `~` `from-2009-int32-scale` wording, `to-2009-cross-check-unix-offset` de-duplicated; `+` `from-2009-int32-ceiling`, `from-2009-uint32-ceiling`, `weather-entry-time-zero`, `weather-entry-time-2019`, `to-minutes-midnight-out-of-domain` | (a) `python3 -c "import datetime;print(datetime.datetime(2009,1,1,tzinfo=datetime.timezone.utc)+datetime.timedelta(seconds=2147483647))"` → `2077-01-19 03:14:07+00:00`, `…4294967295…` → `2145-02-07 06:28:15+00:00`; (b) `date -u -r 2147483647` / `date -u -r 4294967295` (BSD). Anchor cross-check `1230768000`. Minutes values by integer arithmetic, both directions. |
| `ll` | `+` `upper-code-object-token-auth-shape`, `lower-code-string`, `upper-code-404-string`, `auth-word-set-dev-echo`, `auth-word-set-io-echo-not-auth`; note carries the seven-name matrix | shape classification — no computation; matrix names cross-checked against `Dialect` in the interface snapshot. |
| `messages` | **new file**, 10 cases covering every §3.6 row | frame bodies reassembled with `struct` per §5 layouts; the weather instant cross-checked with the two timebase tools (`600000000 → 2028-01-06T10:40:00Z`). |
| `crypto` | `+` `login-hash-hmac-sha1-spaced-user`, `publickey-loader-single-line-cert-framed-accepted`, `publickey-loader-bare-body-accepted`, `publickey-loader-non-spki-rejected` | HMAC: `printf 'test user:ADA6B4E2…BA55' \| openssl mac -digest SHA1 -macopt hexkey:3031…6566 HMAC` = `2564CE98…` and `hmac.new(…, hashlib.sha1).hexdigest()` = `2564ce98…`. Loader: `openssl genrsa 1024` → `openssl rsa -pubout -outform DER` (private material discarded immediately, never stored); `base64 -d \| shasum -a 256` and `hashlib.sha256(base64.b64decode(b))` both → `f14d6673…4dacc8`. |
| `auth-commands` | `+` `getjwt-spaced-user-encoded-path`, `secured-details-path-form`, `encrypted-wire-form-fenc`; `~` `routing-nextsalt-envelope-stripped` (nextSalt-only envelope), five source precisions | literal slot-order strings from v16 §§; percent-encoding per §3.5's unreserved set, checked against `urllib.parse.quote(safe='')`. |
| `auth-machine` | `~` 401 rows renamed (`401-first`, `401-first-fresh-key`, `401-second` × check and refresh sides), `200-check`→AUTHENTICATED, close-fatal and 477 sources re-pointed, fenc encryptions; `+` `am-keyexchange.close-fatal-4003`, `am-get-key.close-fatal-4006`, `am-refreshing.close-fatal-4003`, `am-token-check.423`, `am-refreshing.423`, `am-keyexchange.401-limit`, `am-idle.kill-requested`, both `first-fresh-key` cases → 72 cases | behaviour vectors: every value is a state, action or constant from the spec text — nothing computed; uniqueness + id/source/given/expect shape checked by script. |

## 4. The six hand walks, against the table

1. **Pre-auth 4003:** `am-idle.start` (IDLE + `start` → KEY_EXCHANGE,
   send `keyexchange` plain) → the blocked Miniserver "closes right after
   it opens" [D v16 p. 9] → `any.close-fatal` outranks `keyexchange.close`
   → FAILED `user-blocked` fatal, never retried — vector
   `am-keyexchange.close-fatal-4003`. Before the fix this reached IDLE and
   the transport's backoff would have retried a blocked user forever.
2. **FAILED → new pass:** FAILED + `start` → `am-failed.new-pass` →
   KEY_EXCHANGE, send `keyexchange`, per-pass counters reset,
   `refresh_failures: 3` **carried over** (per-session, T-70).
3. **check → authenticated:** `am-authenticated.check-requested` (getkey
   **fenc**, purpose `check`) → `am-token-key.200-check` (`key_issued_at`
   stored, send `checktoken` fenc) → `am-token-check.200-check` →
   **AUTHENTICATED**, `store_valid_until` + `store_unsecure_pass`, no
   `TokenChanged`, no follow-up `authwithtoken` (T-27).
4. **First 401 → retry → success:** refresh due → getkey → `refreshjwt`
   answered 401 with `stale_key_retry_used: false` →
   `am-refreshing.401-first` → TOKEN_KEY, fresh `getkey` (fenc),
   `retry_command_once`, token **kept**, `stale_key_retry_used: true` →
   the retry answered 200 → `am-refreshing.200` → AUTHENTICATED, new
   token stored, `refresh_failures = 0`. The `first-fresh-key` twins pin
   that a key issued 1 s ago behaves identically — the removed age gate
   would have dropped the token there.
5. **Second 401 → drop:** same walk, but the retried command is answered
   401 again → `am-refreshing.401-second` (or `am-token-check.401-second`
   on the auth side) → **drop** the token (never kill),
   `LoxoneTokenError` recorded with `token-invalid`, exactly one
   `getkey2` **fenc** password login (4.7 row 2).
6. **423:** `authwithtoken` answered 423 → `am-token-check.423` → FAILED
   `user-disabled` **fatal**, token kept (a user fact, not a token fact),
   never retried; §8.4 raises `LoxoneUserDisabledError` and emits
   `AuthRequired(user-disabled)` — identical to the close-4006 path.

## 5. LIVE-CHECKS ledger

New: **LC-G.11-1** (`validUntil` UTC-vs-local reading is [I]; helper
`loxone_time_from_2009_epoch`; closes protocol.md §9's [I] row).

Dated notes appended (entry text never rewritten): **LC-A.2-1** (477 is
another client's vocabulary; single extension point), **LC-A.3-2** (notes
1+2: 28-byte header pinned; the body's `24 + 24 × count` called out),
**LC-A.3-3** (ceilings corrected; `weather_entry_time` remains the switch
point), **LC-R.2b-1** (7.0-floor framing withdrawn, version-shapes half
stays open), **LC-R.2d-1** (notes 1+2: NUL default stands, retry-once
dependency, stale terminated-with-NUL text), **LC-F.6-1** (seven-name
vocabulary for both outcomes), **LC-F.7-1** (dead-code [X] finding; the
entry now anchors the first-401 policy), **LC-F.8-1** (Fail branch widened
to text bodies under id 0 or 1).

## 6. Contract-gate ids this spec now cites

| id | where | what |
|---|---|---|
| **CG-G10-7** | `auth.md` §8.4 | the reason → (error, `AuthRequired` ∣ none) table — content supplied |
| **CG-G10-9** | `auth.md` §9.2 | `token_rights: int \| None` on `TokenData` |
| **CG-G10-10** | `auth.md` §4.3 | client-uuid persistence mechanics |
| **CG-5** | `protocol.md` §10.6 | every named public symbol marked additive |
| **CG-PK-1** | `auth.md` §2.6 | re-marked **v2** (repair flow), untouched in v1 |

No `docs/contract.md` edit: this package cites gates, it does not open or
apply them.

## 7. lxcommunicator

`loxone/lxcommunicator` @ `8cba727` was read **for behaviour only** —
`modules/WebSocket.js`, `modules/TokenHandler.js`, `vendor/CryptoAdapter.js`
— through raw.githubusercontent.com fetches, never cloned into the
repository, no code pasted anywhere in this package: every [X] cites a
file and describes behaviour. The two findings taken from that read
(T-28's dead-code `_handleUnauthorized`, T-69's N-1 `getkey`-form
precision) were confirmed at the cited sites before being written.

## 8. Verification

| check | result |
|---|---|
| `python3 -m json.tool` on every `docs/spec/vectors/*.json` | all parse; ids unique; every case has id/source/given/expect |
| `uv run --no-sync python scripts/provenance/citations.py docs/spec --report-only` | **0 hits** |
| `uv run --no-sync pytest` | **1828 passed** (matches the base count — the vectors are data, no test reads them yet; the implementing lanes will) |
| `uv run --no-sync prek run --all-files` | all hooks Passed (ruff, mypy strict, gitleaks, protected files, agent sync, provenance gate, fast pytest) |
| trailer scan `main..HEAD` | no `Co-Authored-By`, no `Assisted-by`, no agent-added `Signed-off-by`, no AI attribution |
| `git status --short` at the end | clean (`uv.lock` untouched) |

Non-vacuity, stated the way the gate asks: reverting the T-6 fix makes
`framing.json`'s reserved-byte case assert `estimated:false` for a header
whose cInfo `0xff` sets the estimated bit — the very contradiction the
review recomputes with `struct.unpack('<BBBBI')`; reverting any of the
auth-machine renames leaves vectors whose `source` names table rows that
no longer exist, which is how T-68's dangling reference was originally
found.

Do not merge — owner merges.
