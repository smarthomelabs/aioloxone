# REVIEW-R.2a — behaviour specification: protocol and auth

Reviewer: review subagent (clean-room gate) · branch under review
`wp/R.2a-protocol-auth-spec` at `a5b68f4` (commits `e767c2c`, `a5b68f4`,
base `abf0853`). Review is committed on `review/R.2a-findings`, stacked on
the tip: `wp/R.2a-protocol-auth-spec` is checked out at `.wt/R.2a` (the
runner's worktree, left untouched), so the findings cannot be committed to
the package branch from here. The orchestrator merges nothing from this
file.

## Decision

**NOT MERGED.** One rule is presented as `[O]` fact whose cited repository
evidence states the opposite, and that misattribution is repeated as a
firmware fact in a vector-file note (findings 1–2). Everything else in the
package passes the gate, including every vector group reproduced
independently below. Findings 1–2 are small, mechanical fixes; the branch
is otherwise merge-quality.

## Findings

1. `[PROBLEM]` docs/spec/protocol.md:317-321 (§6.8) — the echo-spelling
   rule ("replies echo the `dev/...` prefix — the leading `j` of the sent
   `jdev/...` is absent in replies") is tagged `[O — pinned by the corpus
   entry ll-dialects]`, but `tests/corpus/ll-dialects/frames.jsonl` echoes
   `control` **with** the `j` (`jdev/sys/getkey2/{user}`,
   `jdev/sps/io/c0ffee60-…/on`) — the cited pin contradicts the rule.
   The belief is actually supported by Loxone's own web client
   (`loxone/lxcommunicator`, `modules/WebSocket.js`: the `_handleResponse`
   doc example `{"LL":{"control":"dev/sps/version",…}}` and the
   `_recoverResponse` example `dev/sps/listcmds`) — i.e. it is `[X]`, not
   the cited `[O]`. And it over-generalises: the same spec's §7.4 /
   LC-R.2a-1 capture-note shape keeps `jdev/` inside the `salt/<hex>/`
   envelope, so "absent in replies" is not universally true even on the
   best reading. WP-R exists precisely to kill "folklore with a wrong
   pin"; R.3 reads `tests/corpus/` (allow-listed) and will find the
   contradiction unadjudicated.
   **Fix:** re-cite §6.8 as [X] (`WebSocket.js`, reply-handling examples —
   cite, never transcribe), drop the false ll-dialects attribution (or
   record the contradiction explicitly), and state the normative rule the
   way §7.4 already requires: the `control` field echoes the addressed
   route as a path; both `dev/…` and `jdev/…` spellings occur in the
   record; routing (`command_word_of_control`) must never depend on the
   prefix. If the spelling itself matters to R.3, give it an LC entry,
   not a mis-pinned [O].
2. `[PROBLEM]` docs/spec/vectors/auth-commands.json:4 (note) — repeats
   "replies echo the dev/… spelling without the leading j [O]" as a
   firmware fact; same mis-tag as finding 1 (it is [X] at best) and the
   routing cases (lines 99-113) then model only the no-`j` spelling.
   **Fix:** make the note prefix-agnostic ("routing never depends on the
   prefix"), and turn the duplication into a strength: give one routing
   case a `jdev/sys/getkey2/…` input with the same expected command word,
   proving the non-dependence the spec demands. `ll.json` needs no change
   (its note says "control as echoed" and its inputs are synthetic).
3. `[SUGGESTION]` docs/spec/protocol.md:153-155 (§3.2, third bullet) —
   "only a standalone exact header may interrupt a pending body" is stated
   unconditionally and contradicts §2.5, under which an *estimated*
   pending header is replaced even by a longer header-shaped frame (tail
   becomes body). Scope the §3.2 sentence to "under an **exact** pending
   header" and add the missing vector: estimated header, then a >8-byte
   frame starting `0x03`, expect header replaced, tail as body (§2.5's
   "[D + P]" case is unpinned today).
4. `[SUGGESTION]` docs/spec/protocol.md:136-137 + docs/spec/framing.json
   case `stream-single-byte-frame-latin1` — §3.1 tags the single-byte
   behaviour `[I]`, but §3.4 presents it as `[O]`+`[P]` with no LC entry,
   so the run file's "[I] ⇒ named helper + live check" contract is half
   met; the vector's source "(LC-A.5-1-adjacent, observation open)"
   points at the auth-deadline check, which is unrelated. Point the
   observation at **F#9** (framing long-run, already open) or drop the
   `[I]` in §3.1 to match §3.4's split.
5. `[NIT]` tag hygiene: auth.md:89-90 (§2.5) cites Loxone's web client
   error path as `[O]` — legend says `[O]` is firmware observation, this
   is `[X]`; §3.4/§6.6's `[O]` for public issue #517 is likewise an
   external tracker, not "recorded in this repository"; §2.4's compound
   tag `[I→D/I]` is nonstandard; §9 table row 2 carries `[I]` without
   helper/LC (marked as a pointer outside this spec — fine, but flag it
   so a grep for [I] with LC stays clean).
6. `[NIT]` `refreshtoken_legacy` (decision item 1, see below): accepted
   as-is; optionally rename the vector `build` key and §4.9 handle to
   `refreshtoken_pre102` when this file is next touched.
7. `[NIT]` protocol.md:238-239, 379 — v16 p. 22 says "minutes since
   midnight" without naming the zone; "(local)" is the spec's (sensible)
   reading tagged [D]. Parenthesise as a reading or note the inference.
8. `[NIT]` report tag tallies (protocol [D] 37 / [I] 7 / [P] 27) do not
   reproduce under a plain marker grep (a recount gives ≈ 34 / 4 / 25 —
   compound tags like `[D + P]` and `[I,` read differently); the report
   would be cheaply more reproducible by stating its grep.
9. `[PRE-EXISTING]` `uv run prek run --all-files`: the "agent files meta
   test" hook fails its first pass by rewriting tracked
   `scripts/__pycache__/sync-agent-files.cpython-314.pyc`; identical to
   what the runner reported; restore (`git checkout -- scripts/__pycache__`)
   and the hook is green. Infra wart, not this branch.

## Gate checks re-run (all on `.wt/review-R.2a` at `a5b68f4`)

| check | result |
|---|---|
| `git diff --name-only abf0853..HEAD` | only `docs/spec/**` (2 md + 6 json), `LIVE-CHECKS.md`, report — zero `.py`/`.sh`, zero `src/`/`tests/` |
| `uv run python scripts/provenance/citations.py docs/spec` | 0 hits; **non-vacuity proven** — a canary file with `fork`+`helpers.py:392` under a temp copy yields 2 hits, exit 1 |
| `grep -rniE 'pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b' docs/spec` | empty (`refreshtoken_legacy` survives only as one identifier; `_` blocks `\b` — see decision 1) |
| `python3 -m json.tool` × 6 vector files | all parse; convention fields (`vectors_version`, `layer`, `note`, per-case `source`) present; JSON primitives + lowercase-hex verified; 77 cases match the report |
| trailer scan `abf0853..HEAD` | empty (no `Co-authored-by`/`Assisted-by`/agent `Signed-off-by`) |
| `uv run ruff check .` / `ruff format --check .` / `uv run mypy` | pass (112 files) |
| `uv run pytest -q` | **1774 passed** (matches report) |
| `uv run python scripts/check_coverage.py` | OK, 43 modules > 95 % |
| `uv run prek run --all-files` | all hooks pass incl. gitleaks ("Detect hardcoded secrets") except the pre-existing `__pycache__` meta-test hiccup (finding 9); re-run green after restore |
| `./scripts/provenance/run_gate.sh` | exit 0, report-only (src hits expected until R.3) |
| `scripts/__pycache__` artifact | appeared twice (runner-known), restored, not counted, not committed |
| secrets shape | placeholders only (`test-password`, `4f3a`, `0123…66` keys, `TOKEN-HASH-PLACEHOLDER`, alg-none placeholder JWT); no serial/IP/hostname/project name; no ll-dialects contents reproduced (its strings differ from ll.json's); `"keyExchange"` appears only as the label of the *rejected* claim in auth.md §2.4 |

## Vector re-derivation (independent)

* **Crypto (12/12 reproduced, two tools):** pw-hash SHA1/SHA256 UPPER —
  `hashlib` and `openssl dgst` both give `ADA6B4E2…7BA55` and
  `0E0D8092…5987`; login-HMAC SHA1/SHA256 — `hmac.new` and
  `openssl dgst -hmac` both give `cc955b0e…6c99` / `c72a846d…97df`;
  token-hash and visu-chain HMACs reproduced; both AES cases re-encrypted
  with `openssl enc -aes-256-cbc -nopad` (exact ciphertext hex + b64) and
  the first round-trips through `openssl enc -d` to
  `salt/4f3a/jdev/sps/io/AI1/on` + 4 NULs; FIPS-197 AES-256 KAT matches on
  the same openssl build; percent-encode cases match
  `urllib.parse.quote(safe="")`.
* **Framing:** `struct.pack("<BBBBI",3,2,0,0,48)` = `0302000030000000`,
  estimated case `030201000f270000` ✓; latin-1 of `ff` = `ÿ` ✓;
  truncation arithmetic verified (declared 40 = 24-byte record + 16-byte
  partial of a 24-byte record ⇒ 1 entry + `truncated-table:value`).
* **Tables:** value records re-decoded (uuid LE-order + floats 1.5/−0.25);
  text body re-parsed end-to-end (records 36/44/44, `"Grüße"` = 7 bytes
  padded to 8, consumed exactly 124 bytes); daytimer 28+24×2 = 76 =
  body length, entries (1,480,1320,1,1.0)/(2,0,60,0,0.0); weather entry
  5×int32+6×float64 = 68, first entry ints `(315532800,3,180,250,65)`,
  floats `21.5, 20.9, 15.2, 0.0, 3.4, 1013.25` ✓.
* **Timebase:** both directions re-derived with `datetime` (epoch 0,
  504921600 ↔ 2025-01-01, 1e9 → 2040-09-09T01:46:40Z, −86400 →
  2008-12-31, Unix offset 1230768000) ✓.
* **auth-commands:** slot grammars match the v16 pages cited (see below);
  hash slots are placeholders with the KAT chain documented.

## Document verification (item 2)

v16 PDF re-extracted in full with `pypdf` and 24 spec rules checked
against the printed pages: header layout + reserved byte (p. 19),
identifier table incl. id 5/6 (p. 20), **estimated = "1st Bit"** (p. 20),
value table 24 B (p. 21), text padding "multiple of 4" + "starts at
multiple of 4" (pp. 21-22), daytimer struct incl. minutes-since-midnight
(p. 22), weather `lastUpdate` "Seconds since 2009, UTC" (p. 22) and the
**68-byte entry** = 5×int32 + 6×float64 with `windSpeed` double (p. 23),
UUID wire order + the document's own `%08x-%04x-%04x-%02x…` format string
(p. 23), secured-command five steps + Code 200/500 + `checkuservisupwd`
(p. 14, revision-history 16.0), Hashing "might need to be converted to
ASCII" (p. 15), cipher table `RSA/PKCS1/NoWrap`, `CBC/ZeroBytePadding`,
`getkey2` fields (p. 26, 29), **pw-hash formula
`UPPER(hashAlg("{password}:{salt}"))`** + `"{user}:{pwHash}"` HMAC + "Do
not convert the result to upper or lower case" (pp. 29-30), `getjwt` slot
order + must-be-encrypted-else-400 + permission integer (2 hours / 4
weeks) + example client uuid + reply fields + `validUntil` since-2009
(p. 30), `authwithtoken/{hash}/{user}` literally without prefix + 11.2
plaintext note (p. 31), `refreshjwt`/`checktoken`/`killtoken` forms
(pp. 31-32), keepalive 5-min + id 6 + quality hints (pp. 32-33), error
codes p. 34 + 420/400/4003 p. 9, close codes 4004-4008 (p. 35),
keyexchange payload `"{key}:{iv}"` + bare `jdev/sys/keyexchange/{b64}`
(p. 9 steps 6a-7), `nextSalt` (p. 9), salt `salt/{salt}/{cmd}` +
`enc`/`fenc` + URI-Component-Encode + no-IV-on-wire (pp. 26-27).
**All consistent.**

**Keyexchange plain-vs-encrypted:** verified myself — v16 p. 9 step 7 is
the bare command, pp. 26-27 contain no fixed key of any kind, and
`modules/WebSocket.js` `_exchangeKeys` sends it with `EncryptionType.NONE`
(plus its 401-means-stale-pubkey path, confirming auth.md §2.5's [X]/[O]
dynamics). The merged `docs/protocol/auth.md:60` claims a "static AES key
`\"keyExchange\"` [D p. 25–27]" — the cited pages do not say that. The
spec's resolution (plain form normative [D+X], dropped fixed-key rule,
LC-R.2a-3 to observe fw-17) is correct. The string `"keyExchange"` in
auth.md:81 quotes the rejected claim's label — acceptable.

**[R] rule:** auth.md §6.4's password-per-user / flag-per-control is true
— verified in `loxone-mac/docs/pyloxone/secured-controls.md` §1 and §3
(permitted note) — but the spec does not name the note; name it (NIT
covered under 5).

**[O]/observation integrity:** ll-dialects corpus contents are *not*
reproduced (shapes differ); the fw-17 algebra record matches §§6.1-6.5;
the only observation misstep is the §6.8 pin (finding 1).

## Decisions the orchestrator asked for

**Item 1 — `refreshtoken_legacy` (auth.md:242, auth-commands.json:52):
ACCEPT, NIT (finding 6).** The rule's content is carried entirely by the
wire form (`jdev/sys/refreshtoken/{tokenHash}/{user}/` + trailing-slash
rationale), which is stated in full, so the spec does not lean on the
identifier as an interface — the vector merely needs *a* dispatch key for
the builder, and every sibling case uses Loxone's own word only because
two builders share the "refresh" concept. It is this repository's own
name (`src/aioloxone/protocol/commands.py:99`), so the run file's ban
("no identifiers from the earlier project") is not implicated, and the
`\blegacy\b` gate genuinely passes (underscore blocks the word boundary).
Cosmetic residual: a language-neutral vector file would survive a
neutral key (`refreshtoken_pre102`) and prose "kept for pre-10.2
firmwares" — recommend but do not require.

**Item 3 — the `[P]` tag: ACCEPT the deviation.** [I] means "a claim
about the hardware we could not prove" and the package binds [I] to a
live check; [P] means "a decision of this library" — a robustness stance,
a tuning constant, or an owner decision (D7, N5) that no hardware
observation could falsify. Collapsing [P] into [I] would either fabricate
meaningless live checks or re-bury policy as folklore — the exact defect
WP-R §5.1 names ("state the intent"). Both files carry [P] in their
legend tables, [P] items cite the page or safety rationale that motivates
them, and no [P] item masquerades as a protocol fact in either direction
(I spot-checked every policy row: header strictness, overrun-raises,
truncate-don't-raise, keepalive cadence constants, permission 4, never-
kill, secured-queue expiry, [P] is used exactly where a client decision —
not a belief — is being recorded). Condition recorded for R.6: fold [P]
into the repository's documented tag vocabulary (AGENTS rule 8 list or
the skill) so the tag set stays a single truth.

## [I] discipline and disposition table

Every [I] in both specs names a helper and a check id — §2.4
`header_is_estimated`/LC-A.3-1; §5.5+§9.1 `weather_entry_time`/LC-A.3-3;
auth §1.2 `auth_deadline`/LC-A.5-1; §3.5 `percent_encode_credential`/F#8;
§4.4 token-check branch/LC-A.4-2; §4.9 builder/LC-R.2a-2; §7.4
`command_word_of_control`/LC-R.2a-1 — except §3.4's single-byte split
(finding 4) and the out-of-spec §9 pointer (NIT). No [I] is stated as
bare fact. The report's disposition table matches the specs: #3 (fixed
key) dropped-with-reason in §2.4 + LC-R.2a-3, #4 (bit 7) dropped in
§2.4 + LC-A.3-1, #5 split, #6 [P] policy + [X] hourly, #12 [P] owner
decisions — all verified in place. LC-R.2a-1..3 are appended in README
§4.5 format, append-only, each naming the one helper to flip; the house
device is never required for LC-R.2a-2 (volunteer entry, correctly
drafted under hard rule 1).

## Merge posture

Findings 1-2 require a spec-side fix; the orchestrator can bounce the
branch to the runner for the two edits (both are wording/attribution
plus one extra routing vector), or apply them under this review's
direction and re-run the two greps + `json.tool`. Everything else in the
package — including both decisions above — is approved as submitted.

NOT MERGED
