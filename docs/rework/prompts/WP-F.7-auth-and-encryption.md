# WP-F.7: Auth spec fixes — vectors, encryption form, key freshness, token reuse, routing

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/F.7-auth-and-encryption` off `main` |
| Depends on | nothing (main 44b9a80 or later). Owner input on three marked decisions; defaults are given, so the package is not blocked on them |
| Runs in parallel with | WP-F.6, WP-F.9, WP-F.10, WP-F.11. Not with WP-F.8 on `transport.md` §5.6: this package owns §5.6 only, WP-F.8 owns the rest of `transport.md` |
| Size | M (≈ 1.5–2 days) |
| Blocking | **Must merge before R.3 lane `auth` starts** (wave 1); WP-F.8 builds on S-16 |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-F.7 -b wp/F.7-auth-and-encryption main
cd ~/github/wt/aioloxone-F.7
```

Read first: `AGENTS.md`; `docs/rework/prompts/WP-R-clean-room-rewrite.md` §3, §4 (R.2),
§5, §7.3; `docs/rework/queue/RUN-R.2a.md`, paragraph **"Your role"** (binding: you are the
spec team); `docs/provenance/contract-gate.md` (owner decisions); `docs/spec/auth.md`,
`docs/spec/protocol.md` §6, `docs/spec/transport.md` §4–5; vectors `crypto.json`,
`auth-commands.json`; `LIVE-CHECKS.md` entries LC-A.2-1, LC-A.4-1, LC-A.4-2, LC-A.5-1,
LC-R.2a-1…3, LC-R.2d-1; *Communicating with the Miniserver* v16 p. 3–4, 8–9, 13–16, 26–32;
`loxone/lxcommunicator` (commit `8cba727`) `modules/WebSocket.js`, `modules/TokenHandler.js`,
`vendor/CryptoAdapter.js` and `vendor/Commands.js` as [X] (read, cite, never transcribe).

**Files this package may edit:** `docs/spec/auth.md`, `docs/spec/vectors/crypto.json`,
`docs/spec/vectors/auth-commands.json`, a new `docs/spec/vectors/auth-machine.json`, and
`docs/spec/transport.md` **§5.6 only** (lines 296–305 on main). You may also append
`LIVE-CHECKS.md` entries and amend the *Test* text of **LC-R.2d-1** and **LC-A.4-2** (S-11,
S-15; this package owns those R.2-era entries, so the amendment is allowed). You also write
your report.

## Goal

The auth lane must be able to build a correct auth machine from `auth.md` and pass its own
vectors. Today it cannot:
- one vector cannot pass (S-10);
- two specs contradict each other on the encryption plaintext (S-11);
- the client uuid shape contradicts the document (S-12);
- reply routing is undefined (S-13);
- the token path, as specified, drops valid tokens (S-14, S-15).

On top of that, secret-bearing replies are not required to be encrypted (S-16), and the key
fetch has no trust model (S-17).

## Findings

### S-10 — blocking-for-R.3 — the `keyexchange` vector expects a different base64 string than it is given
`auth-commands.json:7-11`: given `UkVQTEFDRU1FTlQ=`, the vector expects
`jdev/sys/keyexchange/UkVQTEFDRU1FTQ==`. Decoding both:

```
python3 -c "import base64;print(base64.b64decode('UkVQTEFDRU1FTlQ='),base64.b64decode('UkVQTEFDRU1FTQ=='))"
```

prints `b'REPLACEMENT' b'REPLACEMEM'`. A concatenating builder (§2.1/§2.4) fails this vector.

### S-11 — blocking-for-R.3 — the NUL terminator: the specs contradict each other, and the live check cannot tell the forms apart
- **Contradiction.** `transport.md:296-305` terminates the plaintext with a NUL [I, LC-R.2d-1].
  `auth.md:353-358` and `crypto.json` `aes-256-cbc-full-block-no-extra-pad` have no terminator
  (a 32-byte plaintext encrypts to 32 bytes).
- **Missed evidence.** [X] `vendor/CryptoAdapter.js` encrypts with CryptoJS `ZeroPadding` and no
  terminator.
- **The live check cannot discriminate.** Zero padding makes both forms byte-identical unless
  `len(plaintext) % 16 == 0`. Checked with
  `openssl enc -aes-256-cbc -K <crypto.json key> -iv <crypto.json iv> -nopad`:
  - the 28-byte plaintext gives the same 32-byte ciphertext with or without the NUL;
  - the 32-byte plaintext gives 32 bytes versus 48.

  LC-R.2d-1 (`LIVE-CHECKS.md:1668-1702`) tests with an ordinary login, which is almost never
  aligned, so it passes either way and settles nothing.

### S-12 — blocking-for-R.3 — the client uuid format contradicts the document
- `auth.md:155` orders "standard 8-4-4-12 form … not the wire-UUID printable form".
- v16 p. 30: the uuid "has to be in the following format as this one:
  `098802e1-02b4-603c-ffffeee000d80cfd`", which is 8-4-4-16.
- The `getjwt` vector (`auth-commands.json:19-30`) uses the document's form, so the prose and
  the vector disagree.

### S-13 — blocking-for-R.3 — "the command word of a control" is never defined
- `auth.md:381-394` (§7.4) and `:257`, `protocol.md:332-337`, and `transport.md:234-241`
  (FIFO "of one word") all route by "the command word", but nothing defines how to extract it.
- The undefined shapes include:
  - `authwithtoken/h/u` (no prefix);
  - `dev/sps/io/{uuid}/on` (is the word `io`, `on`, or the uuid?);
  - `dev/sps/enablebinstatusupdate`;
  - `dev/sps/LoxAPPversion3`;
  - `dev/sys/keyexchange/…`;
  - `dev/sys/enc/{cipher}` as an outer echo;
  - `nextSalt/…`;
  - `getkey` vs `getkey2`.
- Only five routing vectors exist (`auth-commands.json:98-127`).
- The source tag of `routing-bare-control-jdev-spelling` cites the corpus as [O], but that
  corpus entry is synthetic. The [D] source is v16 p. 13 ("the answer will contain 'dev'"), and
  the [R] live captures agree (WP-F.6 S-3).

### S-14 — blocking-for-R.3 — a stale one-time key turns a valid token into a "dead" one
- What the spec does:
  - `auth.md:19-35` calls `getkey2` once.
  - §4.6 (`:192-214`) refreshes with no key request.
  - §4.7 (`:216-225`) treats a `401` on `refreshjwt` as a dead token: drop it, then log in with
    the password.
  - §4.8 (`:227-232`) reuses the old key unless "the process lost the exchange key".
- What the sources say:
  - v16 p. 31–32: each token command hashes the token "with the result of a getkey-Request".
  - [X] `modules/TokenHandler.js` (`_sendTokenCommand`) requests `jdev/sys/getkey` before every
    token command.
  - [X] `modules/WebSocket.js` (`_handleUnauthorized`) treats a `401` that arrives more than
    about 4.5 s after the key was issued as a stale one-time key, not as a bad token or
    password.
- Result: a refresh hours after login uses a stale key, gets `401`, and the spec drops a valid
  token.

### S-15 — major — `checktoken` before authentication conflicts with v16 p. 9, and the fallback drops valid tokens
- v16 p. 9: any command other than the one "required to authenticate or acquire a token"
  before authentication gets `400`.
- `auth.md:25-30` sends `checktoken` before `authwithtoken`. Its diagram drops the token on
  "401/477/other", while §4.7 (`:216-222`) drops it only on 401/477.
- [X] `modules/WebSocket.js` (`wsOpened` → `_authWithToken`) authenticates with
  `authwithtoken` directly and uses `checktoken` only on an authenticated socket
  (`TokenHandler.js`).
- With a `400` reply, every restart drops a valid token.

### S-16 — major (security) — `enc` vs `fenc` is never chosen, so secret-bearing replies can travel in clear
- `auth.md:37-40` says only "the encrypted command form". With `enc`, the reply value is
  plaintext (v16 p. 27: "only the command itself is encrypted"). That exposes, on a plain `ws`
  Gen 1:
  - the `getjwt` reply (token + key);
  - the `refreshjwt` reply (a new token);
  - the `securedDetails` reply (stream and SIP credentials).
- [X] the token and `authwithtoken` commands use request+response encryption (`fenc`).
- Undefined: decryption of a `fenc` reply value, and the policy over TLS (v16 p. 3, 14:
  optional since 11.2).

### S-17 — major (security) — the public-key endpoint and trust model, and an [X] citation that inverts the source
- **Endpoint.** `auth.md:69-74` allows "`getcertificate` or `getPublicKey`" but accepts only
  SPKI. `getcertificate` returns a certificate chain to verify against the Loxone root
  (v16 p. 8, step 2), so the loader would reject it.
- **Trust.** No trust model is stated: the key is fetched over plain HTTP on every pass, never
  verified and never pinned.
- **Inverted citation.** `auth.md:87-91` cites [X] for "re-fetch the certificate" after a `401`
  on `keyexchange`. [X] `modules/WebSocket.js` refuses the connection instead ("the public key
  might have changed! don't allow connection -> security!") and closes.

### S-18 — major — the pre-10.2 path is unreachable, and its [I] rule contradicts [X]
- `auth.md:239-249` acquires tokens only via `getjwt` (10.2+, v16 p. 4, 29), yet refreshes
  "pre-JWT" tokens on firmware below 10.2. The builder is dead code.
- The trailing slash rests on earlier code only. [X] `vendor/Commands.js` has no trailing slash
  in the pre-JWT refresh form.
- WP-F.9 (S-35) aligns the structure floor, which says 7.0 today.

### S-19 — major — the auth state machine has states but no transition table
- §4.10 (`:251-258`) lists seven states and no transitions. Undefined cases include:
  - non-200 replies to `keyexchange` and `getkey2`;
  - `400` and `420` in each state;
  - timeouts;
  - a reply arriving in the wrong state;
  - a close in each state.
- The behaviour for a missing or unknown `hashAlg` is unspecified. [X] `TokenHandler.js`
  defaults a missing value to SHA1.
- No vector file pins any transition.

### S-8 (auth part) — major — the bare-string `authwithtoken` success shape is [O] without an observation
- `auth.md:187-190`: see WP-F.6 S-8. [X] reads the reply as an LL envelope whose object value
  carries `validUntil`, `tokenRights` and `unsecurePass`.
- The spec never says what the machine does with the `validUntil` in that reply.

### S-20 — minor — tag and consistency fixes
- `auth.md:37` ("only `keyexchange` and `getkey2` travel plain") contradicts `:288`
  (`getvisusalt` is plain).
- `:95-97` tags the lowercase-`code` dialect [D v16 p. 29], but the page does not say it. It is
  [O]/[R].
- `:115-117` tags upper-casing [O], but v16 p. 29 states it, so the tag is [D].

### S-21 — minor — reply-padding tolerance overclaims [X], and there are no decrypt vectors
`auth.md:367-379` tags the PKCS#7-over-NUL acceptance [X]. [X] `CryptoAdapter.js` `aesDecrypt`
strips zero padding only and pads a short final block. No vector covers decryption.

### S-22 — minor — the refresh, rotation and failure-limit rules have no vectors, and one consequence is vague
- §4.6 and §5.2 lack vectors for:
  - the refresh delay, including `validUntil` already passed or missing ([X] `_startKeepAlive`
    refreshes almost at once);
  - the rotation decision.
- "After 3 consecutive failures the machine fails the attempt" does not say whether the token
  is kept or which state follows.

## Deliverables

1. **S-10.** Fix the expected value to `jdev/sys/keyexchange/UkVQTEFDRU1FTlQ=`. In §2.4, state
   whether the base64 argument is percent-encoded. [X] sends it raw; if you choose raw, say so
   and tag it [X]. Add a vector whose base64 contains `+`, `/` and `=`.
2. **S-11.**
   - `auth.md` §7.2 becomes the single owner of the plaintext rule.
   - Default: no terminator [D v16 p. 26–27 + X `CryptoAdapter.js`]. The terminator stays a
     one-line flip in the single encrypted-command builder, named, with LC-R.2d-1. *Owner
     decision:* if the owner wants the terminated form shipped, write that as [P] instead; the
     rest of this item is unchanged.
   - Replace `transport.md` §5.6 with a two-line pointer to `auth.md` §7.2.
   - Add `crypto.json` cases for an aligned plaintext (exactly 32 bytes) with and without a
     trailing NUL, computed with `openssl enc -aes-256-cbc -nopad`.
   - Amend LC-R.2d-1's *Test* text so the login plaintext is forced to a multiple of 16 bytes
     (e.g. by choosing the salt length), and explain why: without alignment both forms
     encrypt identically.
3. **S-12.** §4.1 and §4.3: the client uuid is 128 random bits (v4 is fine), persisted, and
   printed in the Loxone 8-4-4-16 form [D v16 p. 30]. Add a vector from 16 fixed bytes to the
   printed id.
4. **S-13.** Write the extraction algorithm in §7.4 as numbered steps:
   1. Strip an optional `salt/<hex>/` or `nextSalt/<hex>/<hex>/` envelope.
   2. Strip a leading `j`.
   3. For `dev/<area>/<word>/…`, the word is segment 3.
   4. For an un-prefixed command (`authwithtoken/…`), the word is segment 1.

   Then define the **correlation key** the transport uses. Recommended: the word, plus the uuid
   for `io` and `ios`, plus FIFO within a key. Add vectors for every shape listed under S-13,
   including an `ios` echo; note that its hash segment is a secret and is never logged or
   returned. Retag `routing-bare-control-jdev-spelling` to the `dev/` evidence above.
5. **S-14.**
   - Every token-hash command (`checktoken`, `authwithtoken`, `refreshjwt`, `killtoken`) is
     preceded by its own key request. Name the command: `jdev/sys/getkey` [D v16 p. 31–32 + X].
     State where `hashAlg` comes from: `getkey` returns only a key, so use the persisted
     `TokenData.hashAlg`, or a `getkey2`.
   - A `401` on a token command whose key is older than a bounded window (one named constant)
     is retried once with a fresh key, and does not mark the token dead [X]. If you keep the
     [X] number, give the window its own `LC-F.7-<n>`.
   - Update §1's diagram and §4.6–4.8.
6. **S-15.**
   - Make the startup path: `keyexchange` → fresh key → `authwithtoken` (fenc, S-16)
     [D v16 p. 30–31 + X].
   - `checktoken` becomes optional, and only on an authenticated socket.
   - One rule for every code other than 401/477: the token is **kept** and the pass fails as
     retryable.
   - Make the diagram and §4.7 identical, and amend LC-A.4-2's expected order and pass
     criteria.
7. **S-16.**
   - Add a per-command table to §1 or §7:
     - `fenc`: `getjwt`, `refreshjwt`, `checktoken`, `authwithtoken`, `killtoken`,
       `securedDetails`;
     - `enc` or plain (decide): `ios`;
     - plain: `keyexchange`, `getkey`, `getkey2`, `getvisusalt`.
   - Specify `fenc` reply decryption: the value is base64; AES-256-CBC with the session key
     and iv; then the §7.3 padding strip.
   - Add an `aes_decrypt` vector computed with `openssl`.
   - State the TLS policy. Recommended: the same table over `wss` [P].
8. **S-17.**
   - Name one endpoint: `jdev/sys/getPublicKey` [D v16 p. 26 + R live capture].
   - Correct §2.5: a `401` on `keyexchange` fails the pass with a named reason. Whether the
     next pass re-fetches is the trust decision.
   - Write the trust model as an explicit [P] paragraph. *Owner decision* — default to option
     (a) until the owner rules:
     - (a) accept and document the plain-HTTP key fetch;
     - (b) pin the key per config entry and surface a repair on change (needs a contract-gate
       item if it adds an event; write it as "proposed CG item");
     - (c) `getcertificate` with chain verification.
9. **S-18.** Declare the supported firmware floor in §4.9 as 10.2 [D v16 p. 4, 29]. *Owner
   decision:* a lower floor needs a specified `gettoken` acquisition. Remove the
   `refreshtoken_legacy` rule and its vector. Mark LC-R.2a-2 "withdrawn — path removed" by
   appending a dated note under it; do not delete it, because ids are never reused. Tell
   WP-F.9 the floor in your report.
10. **S-19.**
    - Add a transition table to §4.10: state × input → next state, actions, error reason. The
      inputs are parsed reply shapes (codes 200/400/401/420/477/other, timeout, close).
    - Create `docs/spec/vectors/auth-machine.json` with one case per row, in the house
      convention (`vectors_version`, `layer`, `note`, `cases[{id, source, given, expect}]`).
    - `hashAlg` rule: missing → SHA1 [X]; any value other than SHA1/SHA256 → fail with
      reason `hash-alg-unsupported` [P].
11. **S-8 (auth part).** §4.5: the documented/[X] success shape (LL `Code 200`, object value)
    comes first. The bare string is an accepted [I] variant (LC-F.6-1 from WP-F.6). The
    machine updates the stored expiry from `validUntil` when present, and emits `TokenChanged`
    only if the token text changed.
12. **S-20, S-21, S-22.**
    - Correct the three tags.
    - Tag the PKCS#7 acceptance [P].
    - Add `aes_decrypt` vectors: NUL-padded, PKCS#7, PKCS#7-over-NUL, short final block.
    - Add refresh-delay vectors: normal; `validUntil` in the past; `validUntil` missing; the
      one-day cap.
    - Add rotation-decision vectors: under the hour, at the hour, at the count limit, on a
      closed socket.
    - State that after the failure limit the token is **kept** and the transport reports
      `RECONNECTING`, never `AUTH_REQUIRED`, for connection-class failures.
13. Every new [I] rule gets an `LC-F.7-<n>` entry, appended.

## Tests / verification of the fix

- Recompute every new crypto vector twice: once with Python `hashlib`/`hmac`/`base64`, once
  with `openssl` (`openssl dgst -sha256 -hmac …`, `openssl enc -aes-256-cbc -K … -iv … -nopad`,
  and `-d` for decryption). Record both commands per family in the report.
- Re-run the existing crypto KATs to confirm nothing regressed. The reviewer recomputed all of
  them on main and they are correct.
- `auth-machine.json`: walk at least the token-reuse path, the stale-key 401 path and the
  400-on-token path by hand against the new table, and list them in the report.
- Confirm that `transport.md` §5.6 no longer states a plaintext rule:
  `grep -n 'NUL' docs/spec/transport.md` shows only the pointer.

## Out of scope

- The rest of `transport.md` and `testing.md` (WP-F.8), `protocol.md` (WP-F.6), and
  `structure.md` (WP-F.9).
- `docs/contract.md`. A proposed CG item is written as a proposal in `auth.md` and listed in
  your report; the owner decides.
- Code of any kind.

## Rules

- **Spec-team rules:** `RUN-R.2a.md` "Your role" applies in full. In particular:
  - Write only the files listed above.
  - No code files.
  - Compute expected values only with `openssl`, Python stdlib or `awk`, and record the
    command.
  - Every rule carries a non-code source tag.
  - No old-project identifiers.
- `lxcommunicator` is [X]: cite the file and describe the behaviour; never paste its code.
- No secrets in vectors: placeholders only, as the existing files do.
- Never contact a Miniserver, Home Assistant or a Loxone cloud service. No `mcp__loxone__*`
  tools.
- Commits: conventional (`docs(spec): …`). **No AI attribution trailers** (no
  `Co-Authored-By`, no `Assisted-by`) and no `Signed-off-by` added by you. **Never push.**

## Verification commands

```bash
cd ~/github/wt/aioloxone-F.7
uv run python scripts/provenance/citations.py docs/spec
# clean-room gate grep: the second-to-last command of the verification block in docs/rework/queue/RUN-R.2a.md, run on docs/spec, prints nothing
for f in docs/spec/vectors/*.json; do python3 -m json.tool "$f" >/dev/null || echo "BAD $f"; done
python3 -c "import base64;print(base64.b64decode('UkVQTEFDRU1FTlQ='))"
uv run prek run --all-files
```

## Report

`docs/rework/reports/WP-F.7.md`, committed and printed. It contains:
- each finding id and its disposition;
- the three owner decisions (S-11 terminator, S-17 trust model, S-18 floor), with the default
  you wrote;
- every vector added, with its two recomputation commands;
- the new and amended LC entries;
- the floor for WP-F.9;
- a statement that `lxcommunicator` was read for behaviour only.

Do not merge.
