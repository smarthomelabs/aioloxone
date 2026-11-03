# WP-F.7 report — auth spec fixes: vectors, encryption form, key freshness, token reuse, routing

Spec team · branch `wp/F.7-auth-and-encryption` · base `main` at `44b9a80`+.
Worktree: `.wt/F.7` inside the repository — the prompt's `~/github/wt/...` path
is unusable here because agent file writes outside the checkout are denied
(orchestrator instruction, same as WP-R.2a).
Deliverables are prose + JSON vectors only: **no code file was written, no
`src/` or `tests/` file was touched, and no expected value was produced by
running this repository's code.** No `CHANGELOG.md` entry: that file is not in
this package's list, and nothing here changes behaviour a user can observe —
the deliverable is the specification the R.3 auth lane will implement.

## Deliverables

- `docs/spec/auth.md` (966 lines) — §1 diagram and plain-command set, §2.3/2.4a/2.5/2.6
  (endpoint, raw base64, key trust, stale-key failure reason), §3.1/3.1a/3.1b
  (where `hashAlg` comes from, the per-command key request), §4.1–4.10
  (startup path, success shape, refresh, token-code table, firmware floor,
  transition table), §5.2 (named rotation decision), §6.1/6.3/6.6
  (encryption form of secured commands), §7.2–7.7 (single plaintext owner,
  padding tolerance, extraction algorithm, correlation key, enc/fenc/plain
  table, TLS policy, `fenc` reply decryption), §8.2, §9 (redaction,
  persisted `hashAlg`), Improvements.
- `docs/spec/vectors/crypto.json` — 19 cases (12 existing, 7 added).
- `docs/spec/vectors/auth-commands.json` — 33 cases (23 existing, 10 added,
  1 deleted, 1 expectation fixed, 6 `source` lines corrected).
- `docs/spec/vectors/auth-machine.json` — **new**, 64 cases at first
  submission, 65 after review round 1 (F-1).
- `docs/spec/transport.md` §5.6 only — now a four-line pointer, no rule.
- `LIVE-CHECKS.md` — three appended entries (`LC-F.7-1..3`), two amended
  entries (`LC-R.2d-1`, `LC-A.4-2`), one insert-only withdrawal note
  (`LC-R.2a-2`).

Commits on the branch (`git log --oneline main..HEAD`, oldest first):

```
4e1933e docs(spec): auth.md sequence, key trust, token freshness and transitions
256e099 docs(spec): name the salt rotation decision and the enc/fenc choice for secured commands
1948fd7 docs(spec): make auth.md the single owner of the encryption plaintext and reply routing
4fb1c4e docs(spec): transport 5.6 becomes a pointer to the auth plaintext rule
dbf2858 docs(spec): add terminator-pair and reply-decryption vectors to crypto.json
35dbd2a docs(spec): fix the keyexchange vector, pin the client uuid form and the routing family
704274a docs(spec): add the auth state-machine vectors, one case per transition
751d56b docs: amend two live checks and add three for the auth findings
```

(The commit that adds this report follows them.)

## Findings and disposition

Evidence tags are the spec's own: **[D]** documented (*Communicating with the
Miniserver* v16, page cited), **[O]** observed by this library's captures,
**[R]** reverse-engineered evidence, **[X]** another implementation read for
behaviour (`loxone/lxcommunicator` @ `8cba727`), **[I]** inferred, **[P]**
policy of this library.

### S-10 — `keyexchange` vector expected a different base64 than it was given → **fixed**

`auth-commands.json` `keyexchange-plain-line` now expects
`jdev/sys/keyexchange/UkVQTEFDRU1FTlQ=`, i.e. the given argument verbatim.
`auth.md` §2.4a states the rule it was missing: the base64 of the key exchange
is interpolated **raw**, not percent-encoded, and is tagged **[X]**
(`modules/WebSocket.js` `_exchangeKeys` interpolates the base64 directly,
whereas `vendor/CryptoAdapter.js` `getLxAesEncryptedCmd` does encode the
cipher for `enc`/`fenc` commands — the two paths differ, and §7.2 says so for
the command cipher). New case `keyexchange-base64-not-percent-encoded` uses
`AP9c/v+/fw==` (the bytes `00ff5cfeffbf7f`) so a builder that percent-encodes
every argument fails on `+`, `/` and `=`. Verification prints
`b'REPLACEMENT'`; the old expectation decoded to `b'REPLACEMEM'`.

### S-11 — the NUL terminator contradiction → **fixed, one owner, default: none**

- `auth.md` §7.2 is now declared the **single owner** of the encrypted-command
  plaintext; `transport.md` §5.6 states no rule and points at it (grep for
  `NUL` in `transport.md` returns nothing).
- Default written: **no terminator** — the plaintext is exactly
  `salt/{salt}/{command}` **[D v16 p. 26 step 4, p. 27 websocket steps 1–3; X
  `vendor/CryptoAdapter.js` `aesEncrypt` uses CryptoJS `ZeroPadding`, which
  appends padding bytes and nothing else]**.
- The flip is one named switch on the single encrypted-command builder
  (`encrypted_command(..., nul_terminated=False)`), which is the only place
  the two forms differ, plus **LC-R.2d-1**.
- LC-R.2d-1's *Test* now forces a block-aligned plaintext (§ "LIVE-CHECKS"
  below) because, as the review says, an unaligned plaintext proves nothing.
  Three vectors pin that fact: `aes-256-cbc-unaligned-nul-same-as-stripped`
  (28 B and 28 B+NUL encrypt identically), `aes-256-cbc-aligned-plaintext-no-terminator`
  (32 B → 32 B) and `aes-256-cbc-aligned-plaintext-with-nul` (33 B → 48 B).
- JSON hygiene: no control character enters a vector file — the two terminated
  cases carry `"nul_terminator": true` and the bare plaintext, so the case
  names §7.2's switch directly.

### S-12 — client uuid form → **fixed to the document's 8-4-4-16**

§4.1/§4.3: 128 random bits (a v4 generator is fine), generated once,
persisted beside the token record (§9.2), and printed as
`8-4-4-16` — lower-case hex, dashes after groups 1–3, a 16-digit undashed
tail — per **[D v16 p. 30]**, whose own example
`098802e1-02b4-603c-ffffeee000d80cfd` is now a vector
(`client-uuid-loxone-form-document-example`), plus a second from fixed bytes
(`client-uuid-loxone-form-fixed-bytes`). The RFC 4122 `8-4-4-4-12` sentence is
gone, so prose and the `getjwt` vector agree. The formatter's family key is
`format_client_uuid` so it cannot be confused with the `getjwt` builder's
`client_uuid` slot.

### S-13 — "command word of a control" undefined → **algorithm written, correlation key defined**

§7.4 is a six-step extraction algorithm (`command_word_of_control` is the only
extractor): strip an optional `salt/<hex>/`, then an optional
`nextSalt/<hex>/<hex>/`; strip a leading `j`; `dev/<area>/<word>/…` → segment
3; an un-prefixed command → segment 1; nothing usable → `unroutable-control`
(never a silent drop); words lower-cased and case-insensitive, path arguments
not **[O]**; `getkey` ≠ `getkey2` because segment text is compared, not a
prefix. §7.4a then defines the transport's **correlation key**: `io:<uuid>`,
`ios:<uuid>`, `enc`/`fenc` (the outer echo names no inner command), otherwise
the word alone; two outstanding commands on one key resolve FIFO; and the
`ios` hash segment is a secret that never enters a key, a log, an error or a
repr (§7.4a + §9.1). §7.5 adds that an `enc`-echoed auth reply is classified
from the **outstanding request**, so an encrypted `authwithtoken` stays
invisible to subscribers whichever echo arrives.

Eleven routing/correlation vectors added, one per shape the review listed
(un-prefixed `authwithtoken`, `io` echo, `jdev` `io` echo, `ios` echo,
`enablebinstatusupdate`, `LoxAPPversion3`, `keyexchange` echo, outer `enc`
echo, `nextSalt` envelope, `getkey` vs `getkey2`, envelope-only unroutable).

Retag: `routing-bare-control-dev-spelling` is **[D v16 p. 13]** ("the answer
will contain `dev` instead of `jdev`") and `routing-bare-control-jdev-spelling`
is **[P]** — the `jdev` echo appears only in the hand-built `ll-dialects`
corpus sample, whose `meta.json` says `"source": "synthetic"`, so it is an
illustration and not evidence. Any **[O]** claim that rested on that sample
was demoted to **[P]** or **[D]**.

### S-14 — a stale one-time key killed valid tokens → **fixed**

- Every token-hash command (`authwithtoken`, `checktoken`, `refreshjwt`,
  `killtoken`) is preceded by **its own `jdev/sys/getkey`** request
  **[D v16 p. 15, 31–32; X `modules/TokenHandler.js` `_sendTokenCommand`]**;
  the machine has a dedicated `TOKEN_KEY` state for it and a `getkey` builder
  vector (`getkey-plain-line`).
- `hashAlg` provenance written (§3.1a): `getkey` answers a key only, so the
  algorithm comes from the persisted `TokenData.hashAlg`, or from a
  `getkey2`; missing → SHA1 **[X `TokenHandler.js`]**, unknown → fail
  `hash-alg-unsupported` **[P]**.
- A `401` on a token command whose key is older than **`TOKEN_KEY_MAX_AGE`
  = 4.5 s [X]** (`modules/WebSocket.js` `HASH_VALID_TIME = 5*1000-500`) is
  retried **once** with a fresh key and never marks the token dead; inside the
  window the token is treated as dead (§4.4a, §4.7 table, §4.10 rows
  `*-stale-key` / `*-retry-already-used`). Because that number is another
  client's shipped constant and not a documented firmware timeout, it has its
  own live check: **LC-F.7-1**.
- §1's diagram and §4.6–4.8 were rewritten to that flow; the never-kill
  invariant stays structural (no refresh or connection-failure path reaches
  the kill builder).

### S-15 — `checktoken` before authentication → **fixed**

Startup is `keyexchange` → fresh `getkey` → `authwithtoken` (**[D v16 p. 30–31
+ X `WebSocket.js` `wsOpened` → `_authWithToken`]**); `checktoken` is optional
and only on an **already authenticated** socket, because v16 p. 9 answers
`400` to anything else before authentication **[D]**. One rule for every code
other than `401`/`477`: the token is **kept** and the pass fails as retryable
(§4.7's table and §1's diagram are now the same statement — §4.10 says the
diagram and table restate §4.7's table without adding a rule). LC-A.4-2's
expected order and pass criteria amended accordingly.

### S-16 — `enc` vs `fenc` never chosen → **fixed (security)**

§7.6 is a per-command table with the reason per row, and §7.6a repeats it for
`wss`:

| form | commands |
|---|---|
| `fenc` | `getjwt`, `refreshjwt`, `checktoken`, `authwithtoken`, `killtoken`, `securedDetails` |
| `enc` | `ios`, `checkuservisupwd`, ordinary commands the transport encrypts |
| plain | `keyexchange`, `getkey`, `getkey2`, `getvisusalt` |

Rationale tags: with `enc` "only the command itself is encrypted" **[D v16
p. 27]**, so a token, a new token or stream/SIP credentials would leave a Gen
1 in clear on plain `ws`; Loxone's own client sends the token commands with
request **and** response encryption **[X `EncryptionType.REQUEST_RESPONSE_VAL`
in `modules/WebSocket.js` / `modules/TokenHandler.js`]**; `ios` and
`checkuservisupwd` keep their secret in the **request** and answer a state
value or a code **[D p. 14 + P]**. §7.7 specifies `fenc` reply decryption in
five steps (plain base64 value **[I, LC-R.2a-1]**, tolerant of a
percent-encoded one **[P]**; short-block pad; AES-256-CBC with the **session**
key and iv **[D p. 27 step 1]**; `strip_reply_padding`; parse as a clear
reply), with `fenc-reply-unusable` for anything else and `401` keeping its
documented meaning "could not decrypt" **[D p. 27 step 14]**. Icons, files,
`LoxAPP3.json` and statistics stay unencrypted **[D p. 26]**.

**The sentence WP-F.8 must carry unchanged** (`transport.md` will point at
§7.6, not restate it):

> **Every command whose reply carries a secret rides `fenc`, every command
> whose request carries a secret rides at least `enc`, and only `keyexchange`,
> `getkey`, `getkey2` and `getvisusalt` travel plain — over `ws` and over
> `wss` alike.**

### S-17 — key endpoint and trust model → **fixed (security)**

- One named endpoint: **`jdev/sys/getPublicKey`** **[D v16 p. 26 + R live
  capture]**. `jdev/sys/getcertificate` answers a *certificate chain* **[D p.
  8 step 2]**, which an SPKI loader would reject; it is named in §2.6 only as
  alternative (c) of the trust decision, not as the loader's endpoint.
- Trust model written as an explicit **[P]** paragraph: the key is fetched
  over plain HTTP on every pass, is used only for the RSA-wrapped session key,
  is never persisted, and is accepted without verification (option (a), the
  owner default) — with the residual risk stated in plain words rather than
  hidden behind a tag.
- The inverted **[X]** citation is corrected: `modules/WebSocket.js`
  `_exchangeKeys` **refuses and closes** on a `401` for `keyexchange` ("the
  public key might have changed … don't allow connection"), it does not
  re-fetch. Our rule: a `401` on `keyexchange` **fails the pass** with the
  named reason `public-key-stale` and no automatic re-fetch inside the pass
  **[P]**; whether the *next* pass re-fetches is the trust decision, i.e.
  option (a). Option (b) is recorded as **proposed CG-PK-1** (§2.6), not as a
  contract fact.

### S-18 — unreachable pre-10.2 path → **fixed**

§4.9 declares the supported firmware floor **10.2** **[D v16 p. 4, 29]** and
reports a bootstrap below it as `unsupported` before the socket opens. The
pre-JWT `refreshtoken` builder and its vector are **removed** (its
trailing-slash shape was **[I]**, sourced only from an old-client note, and
Loxone's own pre-JWT refresh form has no trailing slash **[X
`vendor/Commands.js` `TOKEN.REFRESH`]**). `LC-R.2a-2` carries a dated,
insert-only **Withdrawn** note under it — nothing above the note was edited
and the id is not reused.

**For WP-F.9: the auth floor is 10.2.** `structure.md`'s 7.0 must be aligned
with it (WP-F.9's own S-35).

### S-19 — no transition table → **written, and pinned**

§4.10 is a 53-row table (`id | state | input | next state | actions |
reason/class`) over nine states — `IDLE`, `KEY_EXCHANGE`, `TOKEN_KEY`,
`GET_KEY`, `ACQUIRING`, `TOKEN_CHECK`, `AUTHENTICATED`, `REFRESHING`, `FAILED`
— covering 200/400/401/403/420/429/477/other, timeout, close (incl. fatal
4003/4006), clock, requests, a reply in the wrong state and the failure
limit. `vectors/auth-machine.json` has one case per row plus three the table
folds (the two fatal codes separately, the missing-`hashAlg` default, the
used-up stale-key retry) and the eight pure-decision cases: **56 + 4 + 4 =
64**, i.e. 53 rows + 4 folded + 8 decisions. After review round 1 it is
**57 + 4 + 4 = 65** (`am-refreshing.401-retry-already-used`). `hashAlg`: missing → SHA1 **[X]**, unknown → `hash-alg-unsupported`
**[P]**.

### S-8 (auth part) — the bare-string `authwithtoken` success shape → **fixed**

§4.5 now puts the documented/`[X]` shape first: `Code 200` LL envelope whose
**object value** carries `tokenRights`, `validUntil` and `unsecurePass` **[D
v16 p. 30–31 + X `WebSocket.js` `_authWithToken`]**; the bare JSON string is
an accepted **[I]** variant with live check **LC-F.6-1** (WP-F.6), classified
by `ll_value_shape` (protocol spec §6.4, which retags the claim **[I]**;
WP-F.6 is merged into `main` at `771be87`, and §4.5 now names that helper
and the `vectors/ll.json` case `bare-json-string-token-reply` — review F-4). The machine's behaviour with `validUntil` is now stated: store it when
present, leave the expiry unknown when not, and emit `TokenChanged` **only if
the token text changed** (a re-authentication on the same token persists
nothing) — pinned by `am-token-check.200-auth-envelope` vs
`am-token-check.200-auth-bare-string`.

### S-20 — tag and consistency fixes → **fixed**

The plain set is one list used in both places, so `getvisusalt` is plain in
§1.1 and §7.6 (and `getkey` too). The lower-case-`code` dialect claim was
**dropped from [D]** — v16 p. 29 does not say it — and is now the protocol
spec's **[O]/[R]** matter, referenced not restated. Upper-casing the password
hash is **[D v16 p. 29]**, not [O].

### S-21 — padding tolerance overclaimed [X], no decrypt vectors → **fixed**

§7.3 says plainly that the reply-side acceptance (`strip_reply_padding`) is
**this library's tolerance [P], not another client's behaviour**, and that the
earlier **[X]** tag was an over-claim: Loxone's own client strips **zero
padding only** and pads a short final block (`checkBlockSize`, whose comment
cites an old-server bug — that part stays **[X + P]**, and ours is the
stricter rule since that client measures the shortfall in hex characters).
Tolerated shapes: NUL, well-formed PKCS#7, PKCS#7-over-NUL, short final
block; at most two strips so genuine pad-shaped bytes are not eaten twice;
the encrypt path never calls it. Four `aes_decrypt` vectors added (§
"Vectors"). **LC-A.4-1** remains the check for what firmware 17 really sends.

### S-22 — no vectors for refresh/rotation/failure limit, vague consequence → **fixed**

- Refresh delay (§4.6, `am-refresh-delay-*`): `0.9 × remaining`, capped at one
  day **[X `TokenHandler.js` `MAX_REFRESH_DELAY`]**, and a **named 500 ms
  minimum** when `validUntil` is missing or already past **[X
  `_startKeepAlive` + P]** — never a negative delay.
- Rotation (§5.2, `am-rotation-*`): a named pure decision
  `rotate_now(salt_age, commands_since_salt, socket_open)` (`auth.md` §5.2) with an ordered
  check list — closed socket never rotates, `SALT_MAX_AGE` = 1 h **[X
  `WebSocket.js` `_getEncryptedCommand`]**, `SALT_MAX_COMMANDS` = 100
  (tunable) **[P]**.
- Failure limit made concrete: after `TOKEN_REFRESH_MAX_FAILURES` (3) the
  token is **kept**, the pass fails `token-refresh-failed` (connection class)
  and the transport reports **`RECONNECTING`, never `AUTH_REQUIRED`**
  (`am-refreshing.failures-exhausted`).

## Owner decisions and Owner questions

Defaults written, per the package brief. Each alternative is a one-line
question for the owner; nothing else in the file moves if the answer flips.

1. **S-11 terminator** — default **no NUL terminator** **[D + X]**, one-line
   flip `nul_terminated=True` in the single builder.
   *Owner question: ship the NUL-terminated plaintext anyway (the
   conservative-by-history choice) and let LC-R.2d-1 settle it later, or ship
   the un-terminated form this spec defaults to?*
2. **S-17 key trust** — default **option (a)**: accept and document the
   plain-HTTP `getPublicKey` fetch **[P]**, no pinning, no verification.
   *Owner question: (a) as written, (b) pin the key per config entry and
   surface a repair on change — which needs contract-gate item **CG-PK-1**, or
   (c) fetch `getcertificate` and verify the chain against the Loxone root?*
3. **S-18 firmware floor** — default **10.2** **[D]**, no pre-JWT path at all.
   *Owner question: keep the 10.2 floor, or lower it — which requires
   specifying `gettoken` acquisition and re-opening LC-R.2a-2?*

Two smaller calls the same brief delegated, recorded here for completeness:
`ios`/`checkuservisupwd` ride **`enc`** (not `fenc`) because their secret is
in the request and their reply is a state value **[D p. 14 + P]**, and the
same enc/fenc table is used over `wss` rather than relaxed under TLS
**[P]**.

## Vectors added, with the two recomputation commands

All inputs are synthetic placeholders; nothing was copied from
`tests/fixtures/recorded/**`; no value came from running this repository's
code. Shared constants:

```
KEY=3031323334353637383961626364656630313233343536373839414243444546
IV=41424344454630313233343536373839
```

### crypto.json — encryptions (5 cases; 2 pre-existing re-verified, 3 new)

Every encrypt case was checked three ways: `openssl` ciphertext equals
`ciphertext_hex`; Python `base64.b64encode` of those bytes equals
`ciphertext_b64`; `openssl -d -nopad` round-trips to the exact zero-padded
buffer (32/32/32/48/32 bytes):

```
printf '%s' "<plaintext><NUL if nul_terminator>" | head -c <padded-len> | \
  openssl enc -aes-256-cbc -K $KEY -iv $IV -nopad | xxd -p
python3 -c "import base64,binascii;print(base64.b64encode(binascii.unhexlify('<hex>')).decode())"
```

| case | note |
|---|---|
| `aes-256-cbc-aligned-plaintext-no-terminator` | 32 B in → 32 B out, `fa8ef2…3d3b8990` |
| `aes-256-cbc-aligned-plaintext-with-nul` | 33 B → 48 B, ends `…305ae4439` |
| `aes-256-cbc-unaligned-nul-same-as-stripped` | 29 B → 32 B, **identical** to the pre-existing 28-byte case (`…1fd4d985`) — the proof that LC-R.2d-1 needs alignment |

### crypto.json — decryptions (4 new)

Each **input** was built as the `openssl` encryption of a stated buffer, so
the expectation is not "whatever openssl spits out":

```
printf '%s' '<buffer>' | openssl enc -aes-256-cbc -K $KEY -iv $IV -nopad | base64
printf '%s' '<given-b64>' | base64 -d | openssl enc -d -aes-256-cbc -K $KEY -iv $IV -nopad | xxd -p
```

| case | buffer encrypted to build the input | expectation after §7.3 strip |
|---|---|---|
| `aes-256-cbc-decrypt-nul-padded` | `{"value":"PLACEHOLDER"}` + 9×`0x00` | `{"value":"PLACEHOLDER"}` |
| `aes-256-cbc-decrypt-pkcs7` | same + 9×`0x09` | same |
| `aes-256-cbc-decrypt-pkcs7-over-nul` | same + 3×`0x00` + 6×`0x06` | same |
| `aes-256-cbc-decrypt-short-final-block` | `{"value":"PLACEHOLDER-00000038"}`; the full ciphertext ends `0x00`, the vector gives the **first 31 bytes** | full value recovered after right-padding the ciphertext |

### crypto.json — the 12 pre-existing cases re-run

```
python3 -c "import hashlib;print(hashlib.<alg>(b'<pw>:<salt>').hexdigest().upper())"
openssl dgst -<alg> -r <<< '<pw>:<salt>'                      # agrees
python3 -c "import hmac,binascii,hashlib;print(hmac.new(binascii.unhexlify(KEY),b'<msg>',hashlib.<alg>).hexdigest())"
printf '%s' '<msg>' | openssl dgst -<alg> -hmac '<raw key ascii>'    # agrees
```

All 19 cases PASS, each hash/HMAC family confirmed by both tools; the AES
cases by the three-way check above.

### auth-commands.json — builders, formatter, routing (10 added, 1 fixed, 1 deleted)

| case(s) | re-derivation (no repo code) |
|---|---|
| `keyexchange-plain-line`, `keyexchange-base64-not-percent-encoded` | `python3 -c "import base64;print(base64.b64decode('UkVQTEFDRU1FTlQ='), base64.b64decode('AP9c/v+/fw=='))"` → `b'REPLACEMENT'`, `b'\x00\xff\xdc\xfe\xff\xbf\x7f'`; expectation is the given argument verbatim, so the check is string equality plus "decodes as base64" |
| `client-uuid-loxone-form-document-example`, `client-uuid-loxone-form-fixed-bytes` | `python3 -c "h='<32 hex>';print(f'{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:]}')"` and, independently, `python3 -c "import uuid;u=uuid.UUID(hex='<32 hex>');print(u.hex[:8]+'-'+u.hex[8:12]+'-'+u.hex[12:16]+'-'+u.hex[16:])"` — both give the expected string |
| `getkey-plain-line` | `jdev/sys/getkey` — slot-count rule of §4.1b **[D p. 15, 31–32]**, no computation |
| `routing-*` (11) | §7.4/§7.4a re-implemented **inside the checker only** (`python3 - <<'PY'` heredoc, never added to the repo); all 20 routing cases PASS, incl. `io:{uuid}` equality across the `dev`/`jdev` spellings and the `ios` key that excludes the hash segment |
| deleted `refreshtoken-pre102-trailing-slash` | removed with the floor (S-18) |

### auth-machine.json — 64 new cases (65 after review round 1)

Behaviour vectors: **nothing had to be computed**. Every value is a state
name, an action or a named constant taken from the spec text; the only
arithmetic is the delay/rotation arithmetic, which the `given` block states in
full (`0.9 * 7200 = 6480`, `min(0.9 * 864000, 86400) = 86400`, `3599 < 3600`,
`100 >= 100`). Recomputation is therefore a cross-check against the prose:

```
python3 -m json.tool docs/spec/vectors/auth-machine.json | grep -c '"id"'   # 64 then, 65 now; all unique
python3 - <<'PY'  # table-vs-case cross-check
import json, re
spec = open('docs/spec/auth.md').read()
rows = re.findall(r'^\| `([^`]+)` \|', spec.split('| id | state | input |')[1], re.M)
ids  = [c['id'][3:] for c in json.load(open('docs/spec/vectors/auth-machine.json'))['cases']
        if '4.10' in c['source']]
print(len(rows), len(ids), set(rows) - set(ids))     # 53 56 set()  -> every row has a case
PY
```

The three hand-walks the review asked for (state-by-state against §4.10):

1. **Token reuse, password never sent:** `am-idle.start` → `am-keyexchange.200-token`
   (`stored_token: true` → `TOKEN_KEY`, sends `getkey`) →
   `am-token-key.200-token-auth` (`authwithtoken` over `fenc`) →
   `am-token-check.200-auth-envelope` (`AUTHENTICATED`, `store_valid_until`,
   `TokenChanged` only on a changed token text). No `getkey2`, no `getjwt`,
   no password hash anywhere on the path.
2. **Stale key, then dead:** `am-token-check.401-stale-key` (key age 9.0 s >
   4.5 s → back to `TOKEN_KEY`, one retry, `token: kept`) →
   `am-token-key.200-token-auth` → `am-token-check.401-retry-already-used`
   (retry spent → `drop_token`, `LoxoneTokenError`, then `getkey2` for a
   password login). A first `401` never drops the token.
3. **`400` on a token command:** `am-token-check.400` → `FAILED` with
   `token-command-refused` (connection class) and `token: kept` — the
   S-15 defect (every restart dropping a valid token) is now a failing test.

## LIVE-CHECKS.md

**Added**, immediately above `## Settled`, each ending `- **Result:** open`:

| id | decides |
|---|---|
| **LC-F.7-1** | how long a one-time key stays usable — sets `TOKEN_KEY_MAX_AGE`, the boundary between "retry once" and "token dead" (S-14) |
| **LC-F.7-2** | whether an encrypted reply echoes the inner command or only `dev/sys/enc/{cipher}` — decides §7.4a's FIFO fallback and, with it, whether an encrypted `authwithtoken` reply can reach a subscriber (S-13) |
| **LC-F.7-3** | whether one key serves one token command and whether `getkey` answers a bare string or an object — decides whether §4.4a's per-command request is a requirement or a policy, and where `hashAlg` must come from (S-14) |

**Amended** (own lines only, as the package owns these R.2-era entries):

- **LC-R.2d-1** *Test* — before: "one login with the terminator stripped …
  one login with it restored. Record only the outcome per attempt". After:
  the plaintext must be **block-aligned** or the test proves nothing; the
  owner prints `len(plaintext)` (length only), chooses the **message-salt byte
  count** to land on a multiple of 16, and only then compares the two forms,
  recording code + aligned length.
- **LC-A.4-2** *Test* and *Pass* — before: expected order `keyexchange`,
  `getkey2`, `checktoken`, `authwithtoken`; pass = that order. After: expected
  order `keyexchange`, `getkey`, `authwithtoken` (`checktoken` is not on the
  path; every token command rides its own key request), record the `getkey`
  **count**, and a `400`/non-`401`/`477` counts as a pass of the token rule
  only if the token is still in the store afterwards.
- **LC-R.2a-2** — insert-only dated **Withdrawn** note under the entry (path
  removed behind the 10.2 floor); nothing above it edited, id not reused.

**Residual, deliberately not touched (for WP-F.11):** LC-A.4-2's *Helper* and
*Fail* bullets still name the old private handler names and the `checktoken`
fallback. They are outside the *Test*-text amendment this package was allowed,
and rewriting them means deciding who owns that entry now. Flagging rather
than editing.

## Cross-lane notes

- **WP-F.8** (owns the rest of `transport.md`): §5.6 is a pointer, ready to
  point at §7.6's table as well; carry the verbatim S-16 sentence quoted
  above and do not restate the plaintext rule.
- **WP-F.6**: while this package was open, the branch
  `wp/F.6-framing-and-text-replies` was read with `git show` only — never
  merged, cherry-picked or edited by this lane. It has since been **merged
  into `main` at `771be87`**, so review round 1 restated `auth.md` §4.5
  against `git show main:docs/spec/protocol.md` §6.4 as it now reads: the
  bare-string success shape is **[I]**, the classifier is `ll_value_shape`,
  the pinned classification-only case is `vectors/ll.json`
  (`bare-json-string-token-reply`) and the live check is **LC-F.6-1**. The
  dependency is now visible in `auth.md` itself, not only here. Nothing from
  F.6's §1.1/§2.2/§3.2 fixes is restated in this file.
- **WP-F.9**: auth floor **10.2**; `LC-R.2a-2` is withdrawn.
- **R.3 auth lane**: blocked no longer by S-10…S-13 — every transition,
  routing shape and encryption form has a vector, and the auth word set is
  shared with the LL parser as one constant (§7.5).

## [X] handling

`loxone/lxcommunicator` at commit `8cba727` (`modules/WebSocket.js`,
`modules/TokenHandler.js`, `vendor/CryptoAdapter.js`, `vendor/Commands.js`)
was **read for behaviour only**: each [X] citation names the file and
describes what it does. **No code was transcribed, paraphrased into an
identifier, or copied into a comment**, and no [X] statement is presented as a
firmware fact. `docs/provenance/citations.py docs/spec` finds **0 hits**. The
clean-room grep over `docs/spec` (`pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b`)
prints nothing. The three **[R]** citations name their source descriptively
("live run 2026-10-18 §11/§12", "the Config reverse-engineering note") rather
than by path, because one of those note directories carries a term this
repository keeps out of files.

## Review round 1 — delta dispositions (`REVIEW-F.7.md`, review `3f06d62`)

Verdict was NOT MERGED: two security-relevant prose findings and four smaller
ones. All are fixed in the delta commits on top of `ea1beb6`; no earlier commit
was rewritten. `LIVE-CHECKS.md` is **untouched in the delta** — the diff since
`ea1beb6` touches `docs/spec/auth.md`, `docs/spec/transport.md` (§5.6 only),
`docs/spec/vectors/auth-machine.json` and this report, and nothing else.

### F-1 — §4.6 contradicted §4.7 on the already-used stale-key retry (major)

Deleted the wrong clause and moved the case where it belongs, so the token rule
is stated once again:

- before (§4.6, second bullet): "everything else — timeout, socket close,
  `400`, `420`, any other code, **and a `401` whose stale-key retry (§4.4a) is
  already used** — **keeps the stored token**, increments `refresh_failures` …"
- after: that bullet's members are only the codes that truly keep the token
  ("timeout, socket close, `400`, `420`, any other code"), and the **first**
  bullet now reads "an answered `401`/`477` with a still-fresh key, **or a
  second `401` after the stale-key retry of §4.4a is itself answered `401`**, →
  the dead-token branch of §4.7".

Added the mirroring vector **`am-refreshing.401-retry-already-used`**
(`REFRESHING` + `refreshjwt` 401 + `stale_key_retry_used: true` → `GET_KEY`,
`drop_token`, `token: dropped`), the refresh-side twin of
`am-token-check.401-retry-already-used`; §4.10's closing sentence now counts the folded cases correctly — **five**
cases pin a distinction a single row folds up (the two fatal close codes,
the missing-`hashAlg` default, and the used-up stale-key retry on each side)
— and names why this one is pinned on both sides. No table row changed (the two folded rows already read "or a second
401"), and the vector cross-check still covers 53/53 rows.

### F-2 — a mis-described [X] behind the plain-command set (major, security)

The reviewer re-read `loxone/lxcommunicator @ 8cba727`; this lane did **not**
re-read it (no reference-implementation reads this round) and adopted that
picture. The corrected evidence, stated for the owner:

| command | what that client really does | our form | tag after the fix |
|---|---|---|---|
| `keyexchange` | request encryption disabled (`_exchangeKeys`, `EncryptionType.NONE`) | plain | [D + X] |
| `getkey` | plain **on the password path** (`_getKeyAndAuthenticate`); request+response on the token path when its full-connection-encryption feature is on | plain | [D + X, path-qualified] |
| `getkey2` | **never plain** — `TokenHandler._requestUserSalt` uses request **and** response encryption | plain | **[P]** (our decision) |
| `getvisusalt` | **not sent by that client at all** — the command appears nowhere in that tree | plain | **[D + P]** only |

Changes: §1.1's parenthetical replaced with that accurate description; the
`fenc` row of §7.6 no longer claims that client sends "the visualisation-salt
request" encrypted; §7.6's plain row attributes [X] to `keyexchange` and
`getkey` (password path) only and marks `getkey2`/`getvisusalt` **[P]**; and
§7.6 gained a named-decision bullet: **Loxone `fenc`s `getkey2` because its
reply carries the user salt and the one-time key that protect the password
hash; we keep it plain because that pair is single-use and per-session and the
login hash built from it rides `fenc`, so the only observer who sees it is
inside the same session and cannot replay it** — with the flip spelled out
(one table cell plus §7.7's reply parse) and flagged for the owner below.
One further citation of the same kind, `auth.md` §6.1's "[D p. 14 + X]" on
`getvisusalt` being plain, is now "[D p. 14 + P — … no [X] is available,
because the other client this spec cites never sends that command]": same
mis-description, so fixed with it rather than left standing.

*New owner question (F-2):* keep `getkey2` plain [P], or match Loxone and ride
`fenc` (one cell in §7.6's table plus decrypting that reply through §7.7)?

### F-3 — §5.6 still carried a rule fragment (minor)

`transport.md` §5.6 now reads "(the `nul_terminated` switch; its default and
the open check **LC-R.2d-1** are in `auth.md` §7.2)" — the words "default:
none" are gone, so `auth.md` §7.2's claim that §5.6 states no rule of its own
is now literally true. `grep -n NUL docs/spec/transport.md` still prints
nothing.

### F-4 — the report claimed lines §4.5 did not contain (minor)

Fixed in the **spec**, not only here: §4.5 now names the classifier
`ll_value_shape(text)`, cites `vectors/ll.json` (`bare-json-string-token-reply`)
as the classification-only case that claims no observation, states that §6.4
retags the bare-string success shape **[I]**, and keeps **LC-F.6-1** as the
check that settles it — all worded against `git show main:docs/spec/protocol.md`
§6.4 after WP-F.6's merge at `771be87`, so no "after both lanes merge"
formulation is left anywhere in the file.

### F-5 — `authenticated.stray-reply` was unreachable as written (minor)

§4.10's bullet is scoped: a reply whose word "addresses nothing outstanding
**and is not an auth word**" never reaches the machine (transport §4.2), while
a reply whose word **is** an auth word — "whether it belongs to a *different*
state's command or nothing is outstanding for it at all", marked
defence-in-depth for a transport that forwards — is dropped with
`reply-in-wrong-state`. No action column changed.

### F-6 — §4.7's "restates exactly these four rows" was not met by §1 (minor)

The §1 diagram's stale-key branch gained the missing outcome, so the diagram
now shows all four §4.7 rows: "(a retry answered 401 again is the dead-token
branch above)".

### F-7 — LC-A.4-2's *Helper*/*Fail* staleness (info, no action)

Left as it was; the deferral note stays in this report under
"Residual, deliberately not touched (for WP-F.11)" for the reviewer to carry to
WP-F.11.

### F-8 — report signature order (info, report only)

Corrected to the spec's order: `rotate_now(salt_age, commands_since_salt,
socket_open)` (`auth.md` §5.2).

## Verification

| check | result |
|---|---|
| `uv run python scripts/provenance/citations.py docs/spec` | 0 hits — clean |
| clean-room grep on `docs/spec` | no output — clean (`getcertificate` alone remains, allowed) |
| `python3 -m json.tool` on every `docs/spec/vectors/*.json` | all valid, no `BAD` line |
| `python3 -c "import base64;print(base64.b64decode('UkVQTEFDRU1FTlQ='))"` | `b'REPLACEMENT'` |
| re-derive `crypto.json` (openssl + hashlib/hmac/base64) | 19/19 PASS |
| re-derive `auth-commands.json` builder/format/routing families | 33/33 PASS (20 routing + 2 uuid + 2 keyexchange + builder slot cases) |
| `auth-machine.json` | 65 cases after review round 1 (64 at first submission), unique ids, 53/53 table rows covered — 52 exact-id cases, `authenticated.close-fatal` via its two per-code cases, 5 folded cases, 8 pure-decision cases |
| `grep -n 'NUL' docs/spec/transport.md` | no match — §5.6 states no plaintext rule |
| `uv run prek run --all-files` | **all hooks pass**, one caveat below (a tracked `.pyc`, not this package's file) |
| `uv run pytest` | **1774 passed**, coverage 99 % total, every module at or above the 95 % gate |

### One pre-existing wart, reported not fixed

`uv run prek run --all-files` ends with `agent files meta test … Failed —
files were modified by this hook`, and `git status` then shows one modified
file: `scripts/__pycache__/sync-agent-files.cpython-314.pyc`. That `.pyc` is
**tracked** (it slipped in through the `wp/A.11` merge `11cc06d`) even though
`.gitignore` ignores `__pycache__/` and `*.py[cod]`, so the meta test
regenerates it and every lane that runs `--all-files` sees a dirty tree that
has nothing to do with its own diff. It is not in this package's file list, so
this branch **does not commit it**: it was restored with `git checkout --` on
that single path. Worth one line of cleanup in WP-F.11 (`git rm --cached` that
file, no code change); anyone comparing branches should know why the tree
looks dirty mid-run.
