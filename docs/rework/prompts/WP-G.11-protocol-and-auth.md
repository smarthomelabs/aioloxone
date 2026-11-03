# WP-G.11: Protocol and auth spec fixes — one wrong vector, message mapping, routing, the auth machine's holes

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/G.11-protocol-and-auth` off `main` |
| Depends on | nothing; cites gate ids `CG-G10-*` from WP-G.10's prompt |
| Runs in parallel with | WP-G.10, G.13, G.14. **Not with G.12 on `transport.md`**: this package does not touch it — its transport-side halves (T-24, T-25, T-29, T-34) are G.12's |
| Size | M–L (≈ 2 days) |
| Blocking | **Must merge before R.3 lanes `protocol` and `auth`** (T-6, T-15, T-16, T-17) |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add $R/.wt/G.11 -b wp/G.11-protocol-and-auth main
cd $R/.wt/G.11
```

Read first:
- `AGENTS.md`; `RUN-R.2a.md` "Your role"; `docs/spec/protocol.md`, `docs/spec/auth.md`.
- Vectors `framing`, `tables`, `ll`, `timebase`, `crypto`, `auth-commands`, `auth-machine`.
- `docs/provenance/interface/aioloxone/protocol/*.pyi` (interface only).
- `LIVE-CHECKS.md` LC-A.3-2, LC-A.3-3, LC-R.2d-1, LC-R.2b-1, LC-F.6-1, LC-F.7-1…3, LC-F.8-1.
- *Communicating with the Miniserver* v16 p. 4, 8-9, 13-14, 16-17, 19-25, 26-32, 34.
- `loxone/lxcommunicator` @ `8cba727`, as [X]: `modules/WebSocket.js`, `modules/TokenHandler.js`, `vendor/WebSocketWrapper.js`, `vendor/CryptoAdapter.js`, `vendor/Commands.js`, `vendor/FeatureCheck.js`.

**Files this package may edit:**
- `docs/spec/protocol.md`, `docs/spec/auth.md`;
- vectors `framing`, `tables`, `ll`, `timebase`, `crypto`, `auth-commands`, `auth-machine`;
- a new `docs/spec/vectors/messages.json`;
- appended `LIVE-CHECKS.md` entries, and dated notes appended under LC-A.3-2, LC-A.3-3, LC-R.2d-1, LC-R.2b-1 and LC-A.2-1 (never rewriting their text);
- your report.

## Goal

The protocol lane can't pass its own vectors, and it has no spec for `messages.py`. The auth lane can build a machine that retries a blocked user and stalls after FAILED.

## Findings

- **T-6 — blocking.** `framing.json:18-23`. The given `0306ff5a00000000` has cInfo 0xff, so the estimated bit is set, yet the case expects `estimated:false`. Recompute with `python3 -c "import struct;print(struct.unpack('<BBBBI',bytes.fromhex('0306ff5a00000000')))"`.
- **T-17 — blocking.** There is no message→contract-event mapping, and vector field names differ from the snapshot's (messages.pyi).
- **T-15 — blocking.** Pre-auth `*.close` rows go to IDLE on 4003/4006 (auth.md:525-568 vs :513-515). Evidence: v16 p.9.
- **T-16 — blocking.** `am-failed.new-pass` sends keyexchange while staying in IDLE (auth-machine.json:1467).
- **T-23** — the public surface is unnamed: diagnostics, `TextFile`, `ll_value_shape` vs `parse_ll`, the bare-string `Dialect`, the minutes helper.
- **T-24** — the id-1 text-file reading is over-tagged [D] (protocol.md:47-51, 97). v16 p.21 and p.24 read as the *header type* separating the two; [X] `_textMessageHandler` accepts both.
- **T-25** — envelope-less replies can't be routed (protocol.md §6.3-§6.7).
- **T-26** — `Code` + object has no dialect; three vocabularies.
- **T-27** — `token-check.200-check` (auth.md:533).
- **T-28** — the stale-key [X] cites dead code (WebSocket.js:357 `_handleUnauthorized` has no caller; :834-840 is live). First-401 policy.
- **T-30** — the plain `getkey2`/`getvisusalt` rationale and the "salt nonce" claim (auth.md:183-184, 232-235, 636-639, 844-863).
- **T-31** — LL 423 class.
- **T-32** — tokenRights is documented (v16 p.16-17, p.30); acquire.200 and refresh.200 must store it.
- **T-33** — client-uuid persistence (follow CG-G10-10).
- **T-34** — public-key trust: `keyexchange.401` class.
- **T-14** — the auth reason → contract mapping table (supplies CG-G10-7's content).
- **T-22 (auth half)** — §4.9 retagged [P on D v16 p.4, 29]; LC-R.2b-1 gets a dated note withdrawing its 7.0 framing.
- **T-59** — LC-R.2d-1's stale text.
- **T-60…T-62, T-65…T-70** — minors per FINDINGS.

## Fix

1. **T-6:** `framing.json` case given `030600ff00000000` → `{identifier:6, estimated:false, payload_length:0}`. Add `0306fe0000000000` → estimated false and `0306010000000000` → estimated true.
2. **T-17:** add protocol.md §3.6, a message→event table. It covers:
   - value → `StateValue(value, ts, confirmed=True)`;
   - text → `TextStateEvent` (and whether a StateValue is also emitted: decide, [P]);
   - daytimer → `DaytimerEvent`;
   - weather `lastUpdate` → aware datetime;
   - id 5 → `OutOfService`;
   - ids 0, 1 and 6 → none.
   - A field-name mapping from vector keys to snapshot fields (`timers`→`entries`, …).
   - New `vectors/messages.json`, ≥ 1 case per row, in the house convention.
3. **T-23:** add protocol.md §10.6 "Public surface". Name:
   - the diagnostic carrier and its fields;
   - `TextFile`;
   - `Dialect.BARE_JSON_STRING`;
   - `ll_value_shape` as a function over `parse_ll`'s result;
   - the minutes helper pair in timebase.
   - Mark each one additive under CG-5. Diagnostic and reason names move from the vector note into a §10 list (add `text-pad-short`). Decide raise-vs-value for each, including `minutes-out-of-range` and `ll-unparsable` (T-65).
4. **T-24:**
   - Retag the id-1 file rule [I] under LC-F.8-1.
   - Add the rule: while a file request is outstanding, a text body under id 0 or 1 completes it.
   - Append a dated note to LC-F.8-1 widening its Fail branch.
   - Add a framing vector for each id.
5. **T-25:**
   - §6.7 applies to `LL` envelopes only.
   - New rule: an envelope-less reply resolves the oldest outstanding command. Auth commands that can produce one (`authwithtoken`) are serialised, with [X] `_currentRequest` single-in-flight cited.
   - G.12 mirrors this in transport §4.2.
6. **T-26:**
   - Define a dialect as key spelling × value type.
   - One name set shared by `ll.json`, `auth-machine.json` and the LC-F.6-1 text (appended note).
   - Add cases: `Code`+object, `code`+string, `Code "404"`.
7. **Auth machine:**
   - **T-15:** add `*.close-fatal` rows (or one any-state row) plus vectors: 4003 in KEY_EXCHANGE, 4006 in GET_KEY, 4003 in REFRESHING.
   - **T-16:** FAILED + start → KEY_EXCHANGE with counters reset; fix the vector.
   - **T-27:** `token-check.200-check` → AUTHENTICATED; store validUntil and unsecurePass.
   - **T-28:** on the first 401 to any token command, retry once with a fresh `getkey` and fresh salt; drop the token on the second. Retag [P] with LC-F.7-1 (appended note: the [X] citation was a non-called handler). Every token-key row stores `key_issued_at`. Expect `stale_key_retry_used: true` in the retry vectors.
   - **T-31:** LL 423 → FAILED `user-disabled`, fatal, plus a vector.
   - **T-32:** store `tokenRights` (int) in acquire.200 and refreshing.200; cite v16 p.16-17, p.30.
   - **T-34:** `keyexchange.401` → connection class, with reason `public-key-stale` and a repair hint after `PUBLIC_KEY_FAILURE_LIMIT` consecutive passes (one named constant, [P]). Write the trust paragraph: option (a) for v1, refetched every pass, diverging knowingly from v16 p.8/p.26 "store on the client"; CG-PK-1 is v2.
   - **T-14:** add §8.3, a reason → (contract error, AuthRequired reason | none) table covering every reason the machine emits.
   - **T-70 (part):** `refresh_failures` is per session, not per pass, so the limit accumulates. Add a kill-while-not-authenticated row (discard locally, `TokenKilled`, no send).
   - Name each new constant's module and map it to existing interface names (T-2).
8. **T-30 / owner q.4:**
   - Correct §3.1: the key is one-time, the userSalt is stable per user [D v16 p.29].
   - Move `getkey2`, `getvisusalt` and the authenticated-socket `getkey` to `fenc` in §7.6. Keep `keyexchange` plain, and keep the pre-auth token-auth `getkey` plain [P], citing [X] TokenHandler.js:428-431.
   - Mark it **owner decision, default written here**, and update the affected vectors.
9. **S-11 / owner q.2:** keep `nul_terminated=False`. Write the dependency on step 7's retry rule explicitly: an aligned-plaintext rejection costs one retry, never a token. Append a dated note to LC-R.2d-1 correcting its "Observe first" text.
10. **T-60…T-62, T-65…T-70:**
    - `validUntil` UTC → [I] plus a new LC.
    - 2077-01-19 ceiling; drop "both signs"; fix the duplicate timebase case; add a `weather_entry_time` family.
    - LC-A.3-2 note: 28 bytes.
    - Per-state framing decision table.
    - `bytes_le` recipe.
    - `jdev/` only [P] and the HTML recogniser.
    - Missing vectors (T-68).
    - Retags (T-69).
    - HMAC vector for user `test user` (raw name in the HMAC, encoded in the path).
    - `nextSalt` plaintext in §7.2, and the both-envelopes vector corrected.
    - `fenc`/`securedDetails` builder vectors.
    - The REVIEW-F.7 N-1 `getkey` precision.
    - The dangling row id in `am-token-check.401-retry-already-used`.
    - The SR-4.3 uuid case sentence mirrored (T-63).
11. Every new [I] rule gets an appended `LC-G.11-<n>` entry.

## Tests / verification of the fix

- **Recompute every new or changed vector twice.**
  - Framing and tables: `struct` by hand.
  - Crypto: `hashlib`/`hmac` and `openssl dgst` / `openssl enc -aes-256-cbc -K … -iv … -nopad`.
  - Record the commands per family.
- **Walk these paths by hand against the table, and list them:** pre-auth 4003, FAILED→new pass, check→authenticated, first-401 retry→success, second 401→drop, 423.
- **Mechanical checks:** every vector file parses; ids are unique; every case has id/source/given/expect; `messages.json` covers every §3.6 row.

## Out of scope

- `transport.md` and `testing.md` (G.12), `structure.md` (G.13), controls (G.14), `docs/contract.md` (gate items go to G.10's list; cite their ids).
- Code.

## Rules

- Spec-team rules apply in full. Write only the files listed; no code; expected values computed only with `openssl`, Python stdlib or `awk`, with the command recorded; every rule source-tagged; no old-project identifiers or names.
- `lxcommunicator` is [X]: cite the file and describe the behaviour, never paste its code.
- Placeholders only, no secrets. Never contact a Miniserver, Home Assistant or a Loxone cloud service; no `mcp__loxone__*` tools.
- Commits are conventional. **No AI attribution trailers** and no `Signed-off-by` added by you. **Never push.**

## Verification commands

```bash
cd ~/github/aioloxone/.wt/G.11
python3 -c "import struct;print(struct.unpack('<BBBBI',bytes.fromhex('030600ff00000000')))"
for f in docs/spec/vectors/*.json; do python3 -m json.tool "$f" >/dev/null || echo "BAD $f"; done
uv run --no-sync python scripts/provenance/citations.py docs/spec --report-only
uv run prek run --all-files
```

## Report

`docs/rework/reports/WP-G.11.md`, committed and printed. It contains:
- each finding id and its disposition;
- the two owner decisions written as defaults (fenc table, NUL);
- every vector added or changed, with its recompute commands;
- the hand walks of the machine;
- new and annotated LC entries;
- the list of CG-G10 ids this spec now cites;
- a statement that `lxcommunicator` was read for behaviour only.

Do not merge.
