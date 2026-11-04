# REVIEW-G.11 — protocol and auth spec fixes

| | |
|---|---|
| Package | [WP-G.11](../prompts/WP-G.11-protocol-and-auth.md) — framing vector repair, message mapping, routing, public surface, the auth machine's holes |
| Branch | `wp/G.11-protocol-and-auth` at `ffde9cf`, 9 commits off `df26724` (the branch's declared base — see §Lineage: `main` has since moved to `dce0cd0`, which merged G.10 and the R-1 reconciliation) |
| Review worktree | `.wt/review-G.11`, branch `review/G.11-findings` (this file's commit) |
| Artifacts reviewed | `docs/spec/protocol.md`, `docs/spec/auth.md`, vectors `framing`/`tables`/`timebase`/`ll`/`crypto`/`auth-commands`/`auth-machine` + new `messages.json`, `LIVE-CHECKS.md`, report `WP-G.11.md` |
| Verdict | **NOT MERGED** — two one-line defects (§F-1, §F-2), both inside the package's own deliverables; everything else measured green |

Reviewed as spec prose and vector data: no `src/` touched, no vectors loaded by a
test yet (data only). Every numeric expectation re-derived with stdlib/`openssl`
outside the repo (§Re-derived), every [X] claim re-fetched (§X-source), the
gates re-run in blocking form (§Re-ran).

## Lineage — the report's "owner rewrote lineage mid-session" note

Verified: `git merge-base HEAD main` at review start was the branch's claimed
base `df26724` itself, and every commit's `--name-only` list is package-only
(`docs/spec/protocol.md`, `docs/spec/auth.md`, the nine vector files,
`LIVE-CHECKS.md`, the report). **Update the branch does not carry:** `main`
has moved — `wp/G.10-contract-gate-and-lanes` merged (`614d1eb`) including the
CG-G10-7 reconciliation (`e0d109e`) and the G.10 review (`dce0cd0`). The merge
surface below is measured against that `main`, not against `df26724`.

## Findings, ranked

### F-1 [PROBLEM] `docs/spec/vectors/framing.json:341-347` — the new 1-byte-frame case contradicts §3.4, the new §3.2.1 table, and the existing latin-1 case

`stream-single-byte-frame-is-not-a-header` gives one binary frame `01` and
expects `{"error": "body-without-header"}`, sourced to "[P protocol.md 3.2.1
row AWAIT_HEADER]". But the branch's own §3.2.1 row for exactly that shape
(`protocol.md:247`) says **"binary, exactly 1 B → deliver decoded text reply
per §3.4"**, and §3.4 (`protocol.md:265`) is unconditional: "when a binary
frame of one byte (not a header) does arrive, **the decoder must deliver it**
to subscribers as text … which maps every byte and therefore **never
raises**". The pre-existing `stream-single-byte-frame-latin1`
(`framing.json:358`, `ff` → `text_reply "\u00ff"`) pins the same shape with
the opposite outcome. Two vectors, identical state and identical frame
shape, opposite expectations — the R.3 framer lane cannot build both, and
the §3.2.1 preamble ("every row is pinned by a case … the single lookup
R.3 implements") is false while this case exists.

Fix (one case, spec text untouched — §3.4 is pre-existing and the branch
deliberately kept it): change the case to expect delivery, re-title and
re-source it, e.g. `"id": "stream-single-byte-frame-delivered"` with
`"expect": {"messages": [{"message": "text_reply", "text": "\u0001"}]}`
(0x01 is legal UTF-8, so the decode succeeds on the first try) and source
"[P protocol.md 3.4, T-68] the stream path of the §3.4 tolerance;
`parse-header-too-short` pins the parse path". Non-vacuity: with the case as
shipped, an implementer following §3.4 fails it; with the fix, raising on
one-byte frames fails it while the latin-1 case alone would not (it never
exercises the no-pending-header path with a byte below 0x20). If the
orchestrator instead prefers the raise, that is a §3.4 policy rewrite — the
package's scope and the base spec both say deliver.

### F-2 [PROBLEM][PRE-EXISTING] `docs/spec/vectors/auth-machine.json:802` — a dangling row source survived the sweep this package claims

`am-get-key.200-hash-alg-missing` sources "[P auth.md 4.10 row
`get-key.200-hash-alg-missing`]" — no such row exists in §4.10 (before or
after the rewrite); the real row is `get-key.200` with the §3.1a default.
The reference is pre-existing at `df26724`, but the package's deliverable was
exactly this defect class (T-68's dangling source), the file was rebuilt
around the table (`f631001`), and the report's non-vacuity is
rename-detection ("reverting any of the auth-machine renames leaves sources
naming rows that no longer exist") — which is structurally blind to a
dangling name no rename touches. My membership sweep (every source
row-token must be in §4.10's id column) finds this one and only it, for all
72 cases. Fix (one string): `"[P auth.md 4.10 row get-key.200 + §3.1a default
— hashAlg missing means SHA1]"`. Re-pointing the sweep from renames to row
membership makes it genuinely non-vacuous.

### F-3 [SUGGESTION] `docs/spec/auth.md:1073` — §8.4's `token-invalid` row should say "answered and refused", not "failed"

The reconciled CG-G10-7 section on `main` (`contract-pending.md`, branch
table) has four branches and states "failed means **answered and refused** —
an *unanswered* login (timeout, close) is … the connection branch", then
claims "the two now answer every row the same way". §8.4 says only "failed
**or absent** → `LoxoneTokenError`" — an implementer can read a fallback
login that *timed out* as "failed" and raise `LoxoneTokenError` +
`token-invalid` where the contract side rules `LoxoneConnectionError` +
none. One-word fix in the §8.4 cell ("answered-and-refused **or absent**");
not merge-blocking because §4.7's last row and §8.4's preamble invariant
still point the right way.

### F-4 [NIT] `docs/spec/auth.md:73` — §1.1 drops the qualifier §7.6 keeps

"`_getOneTimeSalt` passes no encryption form at all, **which resolves to
plain**" — re-verified at `8cba727`: with no form passed,
`WebSocket._checkEncryptionTypeForSocket` forces `REQUEST` (`enc`) when the
full-connection-encryption feature is **on**, and `NONE` only otherwise. §7.6's
"goes out plain **by default**" is the correct phrasing; make §1.1 match.

### F-5 [NIT] `docs/spec/protocol.md:564` — §6.7 attributes the machine-side serialisation rule to auth §7.4a, which does not state it

"The machine-side half (auth commands never overlap) is auth spec §7.4a's."
§7.4a is the correlation-key table (pre-existing); the never-overlap property
is structural in §4.10 (one send per transition, one outstanding auth
command per state). Either cite §4.10 there, or add the sentence to §7.4a in
the F-2/F-3 fix pass.

### F-6 [NIT] `docs/spec/vectors/auth-machine.json:271,297,323,355` — key-name drift within one file

The `token-key.200-*` expects use `"key_issued_at_stored": true` while the
retry vectors use the action `{"store_key_issued_at": true}` for the same
fact. Harmless as data, but one name should win in the file's `note`
vocabulary before the lane builds a parser.

### F-7 [merge-time, orchestrator] the R-2 README row, and one stale README sentence

Confirmed on the simulated merge (see §Merge surface): README §2.3's own
check prints `named: 20 disk: 21 unmapped: ['messages.json']` — the §2.1
normative sentence is false in merged state until the row lands. Add at
merge:
`| `messages` | `messages.json` | `protocol.md` §3.6 message → contract event mapping | `src/aioloxone/protocol/messages.py` |`
and while in the file: README §2.2's module-map row for
`src/aioloxone/protocol/messages.py` (README:120 on `main`) still says
"*(no vector — the fake's conformance cases)*" — false once `messages.json`
exists.

### F-8 [INFO] a paragraph on `main` goes stale at this merge

`contract-pending.md` §CG-G10-7's "Transient" note ("Merged auth.md §4.10
still tags `keyexchange.401` auth class … until WP-G.11 merges and changes
both to `connection`") resolves at this merge — G.11 does change both.
Housekeeping for whoever next touches contract-pending; not a G.11 defect.

## The T-14 two-row ruling (for the reconciliation)

I read T-14's exact text in `REVIEW-2026-11-03-lib-spec.md` (row T-14),
contract v1 as shipped (`docs/contract.md:128`, `:165`, `:172`;
`schema/contract-v1.json`'s described vocabulary — four values including
`token-invalid`) and both candidate tables. **T-14 supports the G.11 §8.4
side on both rows** — i.e. the direction `e0d109e` already built (candidate
A):

- **`token-invalid`.** T-14 lists "`token-invalid` is never emitted" as a
  **defect**, and prescribes "a CG item **rewording** the `LoxoneTokenError`
  row" — not removing the reason from the vocabulary. Contract:165 maps
  `LoxoneTokenError` → "reauth flow"; that mapping is only honoured if a
  dead-token branch actually reaches `AUTH_REQUIRED` — G.11's
  "answered-and-refused or absent" branch. G.10's round-0 alternative
  (route through `credentials-rejected`) cannot fire when the store holds no
  password (token-only install), leaving a dead session with no prompt — the
  mis-route T-14's own invariant ("never … a dead session with no prompt at
  all when a credential really is needed") forbids. G.10's reconciliation
  concedes this ("A is built because …"). So no re-litigating is needed:
  `main`'s interim table and `auth.md` §8.4 agree, modulo F-3's one word.
- **`hash-alg-unsupported`.** Contract v1 already ships
  `LoxoneUnsupportedError` mapped to "type/command/firmware unsupported →
  repair issue" (`docs/contract.md:172`) — the exact semantics of "the
  challenge spoke an algorithm outside §3.1a". G.10 round-0's
  `LoxoneAuthError` carries the wrong contract semantics (:165-adjacent,
  reauth-flavoured) and the word cannot appear in the four-value
  `AuthRequired` vocabulary anyway. G.11's `LoxoneUnsupportedError` + none
  is the T-14-consistent row; `main`'s interim table builds it, flagged for
  the owner. The machine's `class: "auth"` tag in the vectors stays (it is
  §4.10's own taxonomy: fail the attempt, not the connection) and both files
  say so identically.

The owner ruling on CG-G10-7 therefore only picks the word/class of the two
⚠ branches; both files already build one behaviour.

## Owner-decision defaults (check that they are visible as pre-decisions)

Both are correctly framed and tagged: §7.6 carries "**Owner decision, default
written here (WP-G.11 step 8 / owner q.4)**" with the [X] citation
(`TokenHandler._requestUserSalt` encrypts both challenges — re-verified at
`8cba727`), the superseded "single-use nonce" argument recorded, accepted
cost, and the one-cell flip path; the pre-auth `getkey` plainness is a named
**[P]** divergence with its own owner flag. §7.2's NUL default is restated
as "**Owner decision, restated 2026-11-03 (owner q.2)**" with the explicit
S-11 dependency on §4.4a's retry-every-first-401 rule (an aligned-plaintext
rejection costs one retry, never a token) and the matching LC-R.2d-1 dated
note. The report §2 flags both to the owner. `tokenRights` stored as the
reply's integer, [D v16 p. 16–17 + p. 30], contract surface cited as
CG-G10-9; `PUBLIC_KEY_FAILURE_LIMIT` [P], `const.py`, additive under CG-5,
CG-PK-1 marked v2; §2.6 states the knowing divergence from v16 p. 8/p. 26
"store on the client". All G-QUEUE step-3 recommended resolutions that touch
this lane are adopted as written defaults.

## Re-derived (every number, outside the repo)

| claim | independent computation | result |
|---|---|---|
| T-6 old vector was wrong | `struct.unpack('<BBBBI', bytes.fromhex('0306ff5a00000000'))` → `(3,6,255,90,0)`: cInfo `0xff` sets bit 0 → estimated **true**, ≠ old expect `false` | defect proven |
| new reserved case | `'030600ff00000000'` → `(3,6,0,255,0)` → `{6, false, 0}` | matches |
| `0xfe` → false, `0x01` → true | `(3,6,254,0,0)` / `(3,6,1,0,0)` | match |
| all 7 `parse_header` cases + short + id-8 + bad-byte-0 | `struct` per case | all OK |
| nLen-8 interruption shape | `0302000008000000` → id 2, nLen 8; second frame `0306000000000000` = keepalive | matches vector + §3.2.1 row |
| estimated id-1 mismatch | `030101000f270000` → estimated, nLen 9999 vs 6-byte body | matches |
| int32 ceiling | `datetime(2009,1,1,utc)+2^31−1 s` = **2077-01-19T03:14:07Z**; `date -u -r 2147483647` cross-check (2038 = Unix base, correctly not the 2009 base) | matches |
| uint32 ceiling | `+2^32−1 s` = **2145-02-07T06:28:15Z**; `date -u -r 4294967295` | matches |
| all 9 `from-/to-2009` cases | `datetime` arithmetic both directions, incl. de-duplicated `-86400` case | all OK |
| spaced-user HMAC | `hmac.new(…,sha1)` → `2564ce98…35d4`; `openssl mac -digest SHA1 -macopt hexkey:…` → same | matches |
| loader DER sha-256 | `hashlib` and `base64 -d \| shasum -a 256` → `f14d6673…4dacc8`; `openssl asn1parse` confirms the body is SPKI (`rsaEncryption` + BIT STRING) | matches |
| daytimer zero-count record | `struct '<16sdi'` on 28 bytes → (uuid, 0.5, 0); uuid prints Loxone 8-4-4-16 | matches |
| weather `600000000` | → 2028-01-06T10:40:00Z | matches |
| `fenc` wire form | `urllib.parse.quote(b64, safe='')` slot check on `encrypted-wire-form-fenc` | matches |

## X-source (re-fetched live, `8cba727`, behaviour only)

- `_handleUnauthorized` **is dead**: defined on the constructor, zero callers
  in `WebSocket.js`; the 401 branch of `_handleBadAuthResponse` recursively
  calls *itself* with `_handleUnauthorized`'s signature — the very typo that
  strands it (not cited in the spec, and none is needed). **T-28's
  dead-code finding holds.**
- The live path marks the token invalid on **any** 401 during token
  authentication (`_handleResponseByCode`, no age test). **Matches §4.4a.**
- `getSaltedHash`: `GET_KEY` with `REQUEST_RESPONSE_VAL` **only** under
  `ENCRYPTED_CONNECTION_FULLY`, `NONE` otherwise. **The N-1 precision is
  exact.** `_getOneTimeSalt` passes no form — see F-4's qualifier nit.
- `_requestUserSalt` sends `getkey2` with request **and** response
  encryption — the fenc table's [X] holds; `_sendTokenCommand` calls
  `getSaltedHash` per command; missing `hashAlg` defaults SHA1;
  `_handleRefreshFailed` kills only on an answered error. All as cited.
- No reference code landed: the added diff contains no quoted implementation
  lines (only prose identifiers); all [X] cite file + behaviour, no secrets.

## Mechanical sweeps

- auth-machine: 72 cases (65→72 ✓), ids unique, id/source/given/expect
  shape complete; every source row-token exists in §4.10 **except F-2**;
  the renamed `401-retry-already-used` dangling id is gone from all of
  `docs/spec/`.
- Hand-walks re-walked against the table: pre-auth 4003 (`am-keyexchange.
  close-fatal-4003` → FAILED fatal, not IDLE); FAILED→new pass (KEY_EXCHANGE,
  `refresh_failures: 3` carried); check→authenticated (no follow-up
  `authwithtoken`); first-401 retry with `stale_key_retry_used: true` incl.
  the 1 s fresh-key twin; second 401 → drop + one fenc `getkey2`; 423 ×2 →
  FAILED `user-disabled` fatal, token kept. First-401 retry on the pre-auth
  side sends `getkey` **plain**, on the refresh side **fenc** — consistent
  with the §7.6 owner table.
- §8.4 covers every reason word emitted by §4.10 and every `expect.fail.
  reason` in the vectors (mechanical set-check: zero missing).
- `messages.json`: 10 cases ≥ 1 per §3.6 row (all 8 rows covered).
- Dialect vocabulary: the only `value_shape` names used in auth-machine are
  members of §6.5a's seven-name set.
- §3.2.1: every bracketed vector id exists in `framing.json` (scripted).

## LIVE-CHECKS

0 deleted lines; **10 dated notes** (LC-A.2-1, LC-A.3-2 ×2, LC-A.3-3,
LC-R.2b-1, LC-R.2d-1 ×2, LC-F.6-1, LC-F.7-1, LC-F.8-1) — each lands under
its named entry, none touches a Test/Pass/Fail body (the only added
Test/Pass/Fail/Result lines belong to the new entry). **LC-G.11-1** is
self-contained (own Question/Test/Pass/Fail, own `- **Result:** open`), names
its helper, and sits above `## Settled`.

## Merge surface

- Ownership: exactly the 12 allowed files; zero diff on `transport.md`,
  `testing.md`, `structure.md`, `controls/`, `contract.md`,
  `docs/spec/README.md`, the queue, `src/`, `tests/`, `schema/`.
- `git merge-tree` vs `main` (`dce0cd0`): **clean**, no conflicts.
- vs `wp/G.10-contract-gate-and-lanes`: clean (its content is already in
  `main` anyway).
- vs `wp/G.14-controls-and-live-checks`: clean auto-merge; combined
  LIVE-CHECKS tail reads LC-F.12-3 → LC-G.14-1 → LC-G.14-2 → LC-G.11-1 →
  `## Settled`, and the two lanes' dated notes touch disjoint entries. **The
  keep-both recipe does not fight in either order.**
- Merged-state §2.3 check: `unmapped: ['messages.json']` — F-7's row must
  land in the merge commit (or an immediately following owner-authorized
  README commit).

**Merge order:** G.10 is already in `main`, so this is a single-parent merge
of G.11 into `main` — not an octopus. Merge G.11 **before G.14** (keeps
LC-G.11-1 adjacent to the F-cluster tail and lets G.14's LIVE-CHECKS
appendices re-auto-merge against the newer base; the reverse order is also
clean, so this is preference, not necessity). Take F-7's README row (and the
§2.2 sentence fix) in the merge commit; F-1/F-2 must be fixed on the branch
first (owner's call: F-3…F-6 may ride the same fix commit or follow).

## Re-ran (measurement, not the report's claim)

| check | result |
|---|---|
| `git merge-base HEAD main` == branch base `df26724` | ✓ (main has since moved — §Lineage) |
| every commit `--name-only` package-only; 9 commits | ✓ |
| trailer scan `df26724..HEAD` (`co-authored-by`/`assisted-by`/`signed-off-by`/attribution) | empty ✓ |
| `python3 -m json.tool` all 21 vector files | all parse ✓ |
| `uv run --no-sync pytest` | **1828 passed** ✓ (report's number reproduced) |
| merged-state `tests/spec*` | covered by the full run: `main` touched no `tests/`/`src/` since `df26724`, so this tree's spec tests are the merged ones |
| `uv run --no-sync prek run --all-files` | every hook Passed (incl. gitleaks, detect-private-key, mypy, protected files) |
| `bash scripts/provenance/run_gate.sh --blocking --targets-file .r3-targets` | **exit 0**; citations ran, 0 hits; similarity "skipped, flagged -" (no Python targets — not a pass, stated) |
| `citations.py docs/spec --report-only` | 0 hits ✓ |
| `git status --short` (after `git checkout -- uv.lock`) | clean ✓ |
| secrets scan | `detect-private-key` + gitleaks Passed; user/uuid/key material synthetic ("0123456789abcdef" ASCII, `test user`, placeholder hashes); the genrsa private half is not in the repo (grep for PRIVATE-key markers empty) ✓ |
| [X] re-fetch at `8cba727` | both cited sites fetched; every claim held (§X-source) |

Overall assessment: **request changes** — fix F-1 and F-2 (both one-liners in
the vectors), optionally F-3–F-6 in the same pass; then this is a clean
single-parent merge with the README row taken in the merge commit.

NOT MERGED
