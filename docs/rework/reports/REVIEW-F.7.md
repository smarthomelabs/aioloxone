# REVIEW — WP-F.7 (auth spec: vectors, encryption form, key freshness, routing)

Reviewer worktree: `.wt/review-F.7`, branch `review/F.7-findings` off
`wp/F.7-auth-and-encryption` at `ea1beb6`. Reviewed against the package
`docs/rework/prompts/WP-F.7-auth-and-encryption.md` via
`git diff cdcfdce..HEAD` (9 commits), not against the report.

**Verdict: NOT MERGED** — two security-relevant prose findings (F-1, F-2)
need one small follow-up commit on the package branch; everything else is
green, and the fixes are a deletion of one clause, three corrected [X]
parentheticals and two one-line text touches.

---

## Findings, ranked

### F-1 (major — spec-internal contradiction on the dead-token rule)

`docs/spec/auth.md:391-393` (§4.6, refresh-failure split, second bullet)
lists among the failures that **keep** the stored token:

> “…, and a `401` whose stale-key retry (§4.4a) is already used — **keeps
> the stored token**, increments `refresh_failures` …”

Every other place says the opposite for exactly that input:

- §4.4a, `auth.md:338-339`: “A `401` inside the window, **or a second
  `401` after the retry, is the dead-token signal of §4.7**.”
- §4.7 table row 2, `auth.md:423`: “`401` with a still-fresh key, **or a
  second `401` after that retry** → token dead → **dropped**, never killed.”
- §4.10 rows `token-check.401-fresh-key` (`auth.md:520`) and
  `refreshing.401-fresh-key` (`auth.md:547`): “401 with a fresh key, or a
  second 401 → **drop** the token.”
- The vectors pin the drop side:
  `docs/spec/vectors/auth-machine.json` `am-token-check.401-retry-already-used`
  expects `drop_token` + `token: dropped` (with `key_age_seconds: 9.0`,
  `stale_key_retry_used: true`).

“A `401` whose stale-key retry is already used” *is* “a second `401`” —
the counters are per outstanding command (§4.10, `auth.md:487-489`), so an
already-used retry can only mean the reply to the single retry. An
implementer following §4.6 builds a machine that fails the vector above;
an implementer following §4.7 violates §4.6. This is the exact defect
class S-15/S-11 were opened for (two statements of one token rule), and
§4.7:416-418/431-433 declares itself “one rule, one table”.

**Fix:** delete the clause “and a `401` whose stale-key retry (§4.4a) is
already used” from `auth.md:392` (the second bullet then reads “timeout,
socket close, `400`, `420`, any other code” — every member of which truly
keeps the token; a second `401` belongs to the first bullet's §4.7 branch),
and add the mirroring vector `am-refreshing.401-retry-already-used`
(`state: REFRESHING`, `code: 401`, `stale_key_retry_used: true` →
`GET_KEY`, `drop_token`, `token: dropped`) so the refresh side of the rule
is pinned like the auth side already is.

### F-2 (major — security — mis-described [X] behind the plain-command set)

`docs/spec/auth.md:49-51` (§1.1) grounds the plain set on:

> “[… + X — Loxone's own client **sends each of these with request
> encryption disabled**]”

“these” = `keyexchange`, `getkey`, `getkey2`, `getvisusalt`. Read against
`loxone/lxcommunicator @ 8cba727` (re-fetched and read for this review,
behaviour only):

- `keyexchange`: plain — true (`modules/WebSocket.js` `_exchangeKeys`
  sends `EncryptionType.NONE`).
- `getkey`: plain only on the password path
  (`_getKeyAndAuthenticate` sends `NONE`); on the token path
  `getSaltedHash` requests it with `REQUEST_RESPONSE_VAL` whenever the
  full-connection-encryption feature is on. Not “each time”.
- `getkey2`: **never plain** — `modules/TokenHandler.js`
  `_requestUserSalt` always sends it with `REQUEST_RESPONSE_VAL`. The
  parenthetical is false for this command.
- `getvisusalt`: **not sent by that client at all** — the command appears
  nowhere in the repository's tree at that commit, so no encryption claim
  about it is verifiable from [X].

And the file then contradicts itself: the `fenc` row of §7.6
(`auth.md:819`) claims “Loxone's own client sends the token commands **and
the visualisation-salt request** with request **and** response encryption”
— the second half cannot be true if the client never sends the command.
Same-family error as the inverted `_exchangeKeys` citation this very
package correctly fixed (§2.5); it survived only on the other side of the
table.

The *policy* (those four commands travel plain, per the package brief and
§7.6's reasoning that challenge nonces are not credentials) is defensible
and is not challenged here — but the [X] evidence as written is not true
of the cited source, and the owner's pending S-16/S-17 decisions would be
informed by the accurate picture: Loxone's own client treats the `getkey2`
reply — the user salt and one-time key that protect the password hash —
as worth response encryption.

**Fix:** in §1.1 replace the [X] parenthetical with an accurate one
(`keyexchange` plain [X]; `getkey` plain on the password path, request- or
request+response-encrypted on the token path per the other client's
feature gate; `getkey2` request+response-encrypted by the other client —
keeping it plain is this library's policy [P], see §7.6); at `auth.md:819`
delete “and the visualisation-salt request”; at the §7.6 plain row
(`auth.md:821`) keep only the `keyexchange`/`getkey` [X] and mark the
`getkey2`/`getvisusalt` plainness [P]. Optionally add one sentence stating
that Loxone fenc-encrypts `getkey2` and why this library does not follow
(rationale + owner flag), so the divergence is a named decision, not an
artifact of a wrong citation.

### F-3 (minor — the pointer still carries a rule fragment)

`docs/spec/transport.md:296-299` replaced the old §5.6 rule with a
pointer, but the parenthetical “(`nul_terminated`, **default: none**, open
check **LC-R.2d-1**)” restates the default — and `auth.md:692` then claims
“`transport.md` §5.6 points here and **states no rule of its own**.” The
content currently agrees, so there is no contradiction *yet*; the failure
mode is drift: if the owner rules the terminated form (the open S-11
question), this pointer silently goes stale in the file whose whole point
is to hold no rule. `grep -n NUL docs/spec/transport.md` is indeed empty.

**Fix:** drop “default: none” from the §5.6 parenthetical — e.g. “(the
`nul_terminated` switch; its default and the open check **LC-R.2d-1** are
in `auth.md` §7.2)”.

### F-4 (minor — report overstates the §4.5 cross-lane pointer; the pointer itself is sound)

The report (`docs/rework/reports/WP-F.7.md:466-468`) says `auth.md` §4.5
“reuses `LC-F.6-1`, **the helper name `ll_value_shape`** and **the stable
case id `bare-json-string-token-reply`**” and “**says explicitly** that
§6.4 is meant ‘as it will exist after both lanes merge’.” Neither name nor
the merge qualifier appears in §4.5 (`auth.md:350-355` — it cites only
“protocol spec §6.4” and `LC-F.6-1`). I verified the pointer does resolve
across exactly the two lanes that will merge together: `wp/F.6-framing-and-
text-replies` `docs/spec/protocol.md` §6.4 exists and names
`ll_value_shape`, `LC-F.6-1` exists in that branch's `LIVE-CHECKS.md`, and
the case id `bare-json-string-token-reply` exists there
(`docs/spec/vectors/ll.json`) — it already exists on the merge base too.
No third unmerged branch is involved. But the base `protocol.md` §6.4
still tags the bare-string shape **[O]** while `auth.md` §4.5 tags it
**[I]**, so a reader of the two current-main files sees an unexplained
tag clash until F.6 lands — precisely what the missing qualifier sentence
was supposed to defuse.

**Fix:** either add to §4.5 the sentence the report believes is there
(one line: “§6.4 as it will read after `wp/F.6` merges, which re-tags this
shape [I] and names the classifier `ll_value_shape`”) and name the helper,
or correct the report. The spec fix is preferable — it makes the lane
dependency visible in the file R.3 reads.

### F-5 (minor — one transition row contradicts its own section's reachability rule)

§4.10's bullet (`auth.md:490-495`) says a reply “whose command word
addresses **nothing outstanding** never reaches the machine”, yet row
`authenticated.stray-reply` (`auth.md:544`) takes, in state
`AUTHENTICATED`, “any auth reply **with nothing outstanding**” as a
machine input producing `reply-in-wrong-state`. As written the row is
unreachable: the transport drops exactly that reply one layer earlier.

**Fix:** scope the bullet's first clause to non-auth words (“addresses
nothing outstanding and is not an auth word”), keeping auth-word replies
forwarded for the diagnostic, or mark the row explicitly as
defence-in-depth for a transport that forwards. The action column needs no
change either way.

### F-6 (minor — “diagram identical to table” slightly overclaimed)

§4.7 (`auth.md:416-418`, `431-433`) says the §1 diagram restates the four
table rows “identical[ly]” / “exactly these four rows”. The diagram
(`auth.md:31-35`) shows the stale-key retry branch but not its outcome —
a retry that is answered `401` again lands in row 2 (drop).

**Fix:** half a line on the diagram's retry branch: “retry answered `401`
again → dead-token branch above”. Keeps the “restate exactly” claim true.

### F-7 (info — LC-A.4-2 residual, deferral is correct)

`LIVE-CHECKS.md:216-217` (Helper) and `239-243` (Fail) still name the old
private handler names (`_handle_checktoken`, `AuthMachine`) and a
`checktoken` fallback while the amended *Test*/*Pass* now say `checktoken`
is not on the path. The package's amendment mandate covered the *Test*
text and the pass criteria (package deliverable 6), not the *Fail* text —
so flagging rather than editing was the right call, and the entry is not
misleading for its purpose: a `checktoken` on a startup connection is
still exactly the failure signal the *Fail* bullet hunts. Correctly
deferred; the F.11 prompt should carry it explicitly so it cannot rot.

### F-8 (info — report wording only)

Report `WP-F.7.md:286` writes `rotate_now(socket_open, salt_age,
commands_since_salt)`; the spec signature (`auth.md:574`) is
`rotate_now(salt_age, commands_since_salt, socket_open)`. The vectors pass
fields by name (`given.rotate_now.{socket_open,…}`), so no behaviour is
affected. Fix the report sentence when the report is next touched.

---

## What I re-ran, and the result

| Check | Result |
|---|---|
| `uv run python scripts/provenance/citations.py docs/spec` | 0 hits |
| `python3 -m json.tool` on all `docs/spec/vectors/*.json` | all valid |
| `grep -n NUL docs/spec/transport.md` | empty |
| clean-room grep (`pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b`) over `docs/spec` | empty |
| `uv run prek run --all-files` | **exit 1 — not this package**: the only modified file is the tracked `scripts/__pycache__/sync-agent-files.cpython-314.pyc`, introduced by merge `11cc06d` (`git log -1 --` on that path), which the meta hook regenerates on any branch; every other hook Passed, gitleaks included. Report discloses it and proposes the one-line F.11 `git rm --cached`. Restored with `git checkout --`; tree clean |
| `uv run pytest` | **1774 passed**, coverage gate held |
| trailer grep over all 9 commits | prints nothing |
| `git diff --numstat cdcfdce..HEAD` | only the seven allowed files; zero `src/`/`tests/`; no `CHANGELOG.md` |
| `git diff -- LIVE-CHECKS.md` deletions | 8 lines, all inside LC-A.4-2 (3) and LC-R.2d-1 (5); LC-R.2a-2 note is insert-only, below the entry, id not reused; LC-F.7-1..3 appended above `## Settled`, each ending `- **Result:** open` |

**Independently re-derived `crypto.json`, 19/19 PASS**, openssl + stdlib
only, using the file's own KEY/IV:

- Encrypts: 28 B → 32 B, 32 B → 32 B (aligned, no terminator), 33 B →
  48 B (aligned + NUL), and the crux case — the 28 B plaintext plus one
  NUL is **byte-identical** to the pre-existing 28 B ciphertext
  (`…1fd4d985`), which is exactly why LC-R.2d-1 must force a block-aligned
  plaintext (the amended *Test* does: salt-byte-count knob, aligned length,
  both forms compared). Each case round-trips through `openssl -d -nopad`
  to the exact padded buffer.
- Decrypts: each input **rebuilt by encrypting the stated buffer** (23 B +
  9×NUL; + 9×`0x09`; + 3×NUL + 6×`0x06`) — the rebuilt base64 equals the
  given input in all three, and the raw decrypt equals buffer + pad, so
  the expected value after §7.3's ordered strip (PKCS#7, then NULs, at
  most two strips) is confirmed. Short-final-block: encrypting
  `{"value":"PLACEHOLDER-00000038"}` yields a 32-byte ciphertext ending
  `0x00` (the placeholder suffix is chosen for that); the vector is its
  first 31 bytes; right-padding the ciphertext with one zero recovers the
  full value. Exactly the §7.3 rule.
- The 12 pre-existing cases re-checked with **both** `hashlib`/`hmac` and
  `openssl dgst` (raw-ASCII `-hmac` keys) — all match; both percent-encode
  cases match `urllib.parse.quote(safe="")`.

**auth-commands.json**: 33 cases, ids unique; the S-10 expectation now
equals the given argument verbatim (`UkVQTEFDRU1FTlQ=` decodes to
`REPLACEMENT`; old expectation decoded to `REPLACEMEM`); the
`refreshtoken-pre102-trailing-slash` case is gone; both uuid-form cases
re-derived by string slicing of the 32 hex digits; all 20 routing cases
walked by hand through the §7.4 six-step algorithm and the §7.4a key table
(envelopes, `j` strip, segment 3 vs 1, `io:<uuid>`/`ios:<uuid>` with the
secret hash excluded, outer `enc` fallback, `getkey` ≠ `getkey2`,
`unroutable-control`) — all consistent.

**auth-machine.json ↔ §4.10**: 53 rows, 53 unique ids; 64 unique cases;
every row covered (`authenticated.close-fatal` by the two split fatal-code
cases, as the report states; 52 direct + 2 splits + `hash-alg-missing` +
`retry-already-used` + 8 pure decisions = 64, matching the report's
“56 + 4 + 4”); only the nine named states appear; all eight pure-decision
cases recomputed (`0.9×7200=6480`; `min(0.9×864000, 86400)=86400`; past /
missing → 0.5 s; `3599<3600` no, `≥3600` yes, `100≥100` yes, closed → no);
the three report hand-walks match §4.10 and the vectors line by line; no
row contradicts §4.7 except via F-1; never-kill structural invariant holds
(no refresh or connection-failure row reaches `killtoken`).

**Sources re-read**: CMv16 pp. 3, 4, 8–9, 13–15, 26–27, 29–32 extracted
from the PDF — `getPublicKey` [D p. 26 step 1] ✓, `getcertificate` = chain
[✓ p. 8 step 2, named in §2.3/§2.6 only as the *not-used* option (c)] ✓,
400-before-auth / 420 / 4003 [✓ p. 9], `enc` “only the command itself” vs
`fenc` response [✓ p. 27], getjwt must be encrypted [✓ p. 30], uuid
8-4-4-16 example [✓ p. 30], `authwithtoken` un-prefixed + token hashed
“with the result of a getkey-Request” [✓ pp. 31–32, all four token
commands], 10.2 JWT [✓ pp. 4, 29], TLS 11.2 relaxation + pre-11.2.10.22
requirement [✓ pp. 3, 14]. `lxcommunicator @ 8cba727` fetched and read:
`HASH_VALID_TIME = 5*1000-500`, `_handleUnauthorized` stale-key retry with
“don't throw away tokens”, `getSaltedHash` per-command `getkey`,
`_exchangeKeys` refuse-and-close on `401` with `getPublicKey`,
`authwithtoken`/token commands at `REQUEST_RESPONSE_VAL`, `ZeroPadding` +
`checkBlockSize`, `TOKEN.REFRESH` without trailing slash, 1-day cap +
`delta*0.9`, 1-hour salt rotation — all [X] citations **real**, except the
F-2 parentheticals.

**S-11 ownership**: `grep` for `salt/`-shaped plaintext forms across
`docs/spec` finds the rule only in `auth.md` §7.2 (`protocol.md:334`
mentions the envelope for routing, not the plaintext); the default and the
one-switch flip are one place (`auth.md:694-700`); the verbatim sentence
F.8 must carry occurs **exactly once**, in §7.6 (`auth.md:811-815`), and
not in `transport.md`.

**Secrets**: every base64/digest blob re-derives from the synthetic
KEY/IV or is a `PLACEHOLDER`-class string; the JWT sample is
`{"alg":"none"}.PLACEHOLDER.TOKEN`; uuids are fixed synthetic or the
document's own example; no IP/MAC/serial/hostname/user name anywhere;
the amended LC entries record lengths and counts only. Clean.

**[R] descriptive citations — judged honest, not fake hygiene**:
“live run 2026-10-18 §11/§12” resolves to the `loxone-mac` repo's
`docs/pyloxone/live/README.md` — “Live read-only check — fw 17.2.8.28,
2026-10-18”, whose sections 11 (auth/info endpoints) and 12 (certificate
handling) exist and match what §2.3/§3.1 cite; the “Config reverse-
engineering note on secured controls, sections 1 and 3” matches the notes
family named in the protocol.md tag legend. The path is withheld because
the note directory's name is the exact token the repository's provenance
gate keeps out of files — and merged `structure.md` on the base already
cites the same capture descriptively (“capture 2026-10-18”, 16 occurrences),
so the convention predates this package. A reader with `loxone-mac` access
can verify every [R] claim; one line in the tag legend mapping the
descriptive handles would make it mechanical (optional, not required for
merge).

**F.9 agreement**: `wp/F.9-structure-spec` `structure.md` states the
10.2 floor and says explicitly it “follows the WP-F.7 S-18” decision —
consistent.

**CHANGELOG judgement**: no entry is acceptable here — the package edits
only specification prose and docs-only vectors; no user-visible behaviour
exists to announce, the file was outside the allowed list, and the report
states the reason. Rule 12's CHANGELOG clause is a code-change rule read
against the diff, this diff cannot regress CI.

---

## Merge decision

F-1 and F-2 must be fixed on `wp/F.7-auth-and-encryption` (one commit: one
deleted clause, one new vector, three corrected [X] parentheticals); F-3
and F-4 are one-liners the same commit should carry; F-5/F-6 optional.
Everything security-critical that could be checked mechanically — every
vector, every document page, every [X] file, the LIVE-CHECKS hygiene, the
table↔vector bijection, secrets, trailers, scope — passed independently.

**NOT MERGED**

---
---

# Second pass — the delta `ea1beb6..c72d9ed` and the merge surface

Second-pass reviewer: worktree `.wt/review-F.7b`, branch
`review/F.7-findings-b` off `wp/F.7-auth-and-encryption` at `c72d9ed`.
Reviewed **only** the delta — `86d44d6` (spec fixes) + `c72d9ed` (report round
1) — plus the merge surface against `main` at `20fe4c5` (F.1, F.4, F.6, F.9,
F.10 merged). The package branch does not carry the first pass, so
`docs/rework/reports/REVIEW-F.7.md` was restored here verbatim from `3f06d62`
(byte-identical, 319 lines) and **nothing above this line was edited**. Nothing
was fixed, nothing was merged, nothing was pushed; no Miniserver was contacted.

**Verdict: MERGE-CANDIDATE.** Both majors are closed and re-verified
independently, F-3…F-6 and F-8 are closed, F-7's deferral still stands, and the
gates pass on this base. Four small follow-ups (N-1…N-4 below) are listed;
N-2 — one clause the delta inserted **twice** into the §1 diagram — is the only
one worth deleting in the merge commit itself.

## The delta, finding by finding

### F-1 (major) — CLOSED, and only that clause moved

The token rule now has exactly one normative statement (`auth.md:437-442`,
§4.7 row 2) and every other mention routes to it instead of restating an
outcome. Walked line by line at HEAD:

| where | text as it now reads | token outcome stated here? |
|---|---|---|
| §1 diagram, `auth.md:31-38` | `401/477`, key still fresh → drop; the stale-key retry branch now carries "(a retry answered `401` again … dead-token branch above)" — **twice**, see N-2 | routes only |
| §4.4a, `auth.md:351-352` | "A `401` inside the window, or a second `401` after the retry, **is the dead-token signal of §4.7**" | routes only |
| §4.6 dead-token bullet, `auth.md:406-408` | "an answered `401`/`477` with a still-fresh key, **or a second `401` after the stale-key retry of §4.4a is itself answered `401`**, → the dead-token branch of §4.7" | routes only |
| §4.6 keep-token bullet, `auth.md:409-417` | members are now "timeout, socket close, `400`, `420`, any other code" — the offending clause is gone, and every remaining member truly keeps the token | yes, disjoint set |
| §4.7 row 2, `auth.md:440` | "`401` with a still-fresh key, or a second `401` after that retry \| token dead \| **dropped, never killed**" | **the rule** |
| §4.10 `token-check.401-fresh-key`, `auth.md:539` | "401 with a fresh key, or a second 401 → GET_KEY, **drop** the token (never kill), send `getkey2/{user}`" | restates row 2, same outcome |
| §4.10 `refreshing.401-fresh-key`, `auth.md:566` | same input, same actions | restates row 2, same outcome |
| vectors, 4 cases | `am-token-check.401-fresh-key` / `.401-retry-already-used` / `am-refreshing.401-fresh-key` / **new** `am-refreshing.401-retry-already-used` — all `GET_KEY` + `drop_token` + `token: dropped` + a plain `getkey2` follow-up | pinned |

`grep` over `docs/spec` for the second-401 input finds **no** surviving
keep-token statement for it: the only `token kept` rows left are
`token-key.other` (a `401` on the *`getkey` reply* — a different command, §4.7
does not apply to it), `*.timeout`, `*.close`, `token-check.400`/`.other`,
`refreshing.fail-*` and `refreshing.failures-exhausted`, i.e. exactly the set
§4.6 now lists. No table row was touched by the delta; only §4.6, §4.10's
closing paragraph and the diagram moved.

The new vector is the exact refresh-side twin of the auth-side one
(`auth-machine.json:493-494` vs `1292-1325`): same shape, `state: REFRESHING`,
`reply: refreshjwt`, `code: 401`, `key_age_seconds: 9.0`,
`stale_key_retry_used: true`, expect `GET_KEY` + `drop_token` +
`LoxoneTokenError/token-invalid` + plain `getkey2` + `token: dropped`, and it
additionally pins `refresh_failures: 0` — correct, because §4.6 counts only the
non-401 failures, so a dead-token drop must not burn the refresh budget. Its
`given` is reachable under §4.10's own bookkeeping ("per outstanding command",
`auth.md:504-506`): `refreshing.401-stale-key` → `TOKEN_KEY` → back to
`REFRESHING` with the retry spent. And `next_state: GET_KEY` **is** what §4.7's
table prescribes for a drop — "exactly one password login in this pass", whose
first command is `getkey2/{user}` (row `keyexchange.200-password` and §4.4a use
the same state for the same purpose). No contradiction with §4.7; the spec text
is the arbiter and the vector obeys it. The `source` string cites the row that
exists (`refreshing.401-fresh-key`, read with §4.4a and §4.7 row 2) — see N-4
for its older twin.

### F-2 (major, security) — CLOSED on the four commands; one precision residual (N-1)

The per-command split in §1.1 (`auth.md:53-64`) and §7.6 (`auth.md:846-865`)
is right, and each claim is falsifiable against a named file and symbol with no
code transcribed:

| command | delta's claim | my re-check at `loxone/lxcommunicator @ 8cba727` |
|---|---|---|
| `keyexchange` | plain, [X] `_exchangeKeys`, `EncryptionType.NONE` | **true** — that method sends the key-exchange command with the `NONE` form |
| `getkey` | plain **on the password path**, [X] `_getKeyAndAuthenticate` | **true** — that method is the password path and picks `NONE` explicitly |
| `getkey2` | never plain: `TokenHandler._requestUserSalt` uses request **and** response value | **true** — that helper is the only sender of `jdev/sys/getkey2` in the tree and passes `REQUEST_RESPONSE_VAL`; so our plainness is [P] |
| `getvisusalt` | not sent by that client at all → nothing about its form is [X] | **true** — `getvisusalt`/`getvisusal` occurs nowhere in that tree (all `*.js`, including the browser bundle) |

So the fenc row of §7.6 no longer claims the visualisation-salt request is
response-encrypted by that client, the plain row's [X] is limited to
`keyexchange` + `getkey` (password path), and the runner's **extra** fix at
§6.1 (`auth.md:638-641`, `[D p. 14 + X]` → `[D p. 14 + P — … no [X] is
available …]`) is correct and in scope: it is the same mis-description of the
same command in a file this package owns, and leaving it would have re-introduced
F-2 one section later. The named-decision bullet (`auth.md:848-865`) does what a
named decision must: it states what Loxone protects and why (the reply carries
the user salt and the one-time key that shield the password hash), why this
library does not follow (that pair is single-use and per-session; the login hash
built from it rides `fenc`), the residual risk in one sentence (an observer
inside the same session sees nonce material that is spent by session end), and
the flip cost (one cell in §7.6's table plus §7.7's reply parse, nothing else
moves). It reaches the owner as a question — see N-3 for where it is missing.

### F-3 (minor) — CLOSED

`transport.md:296-301` now reads "(the `nul_terminated` switch; its default and
the open check **LC-R.2d-1** are in `auth.md` §7.2)": no default, no rule, the
pointer points at the single owner. `grep -n NUL docs/spec/transport.md` is
empty on this branch. `auth.md` §7.2's claim that §5.6 states no rule of its own
is now literally true.

### F-4 (minor) — CLOSED, and true against merged `main`

`auth.md:363-372` names `ll_value_shape(text)`, says the classifier must *name*
the bare-string shape rather than raise `ll-unparsable`, cites
`vectors/ll.json` case `bare-json-string-token-reply` as a classification shape
that claims no observation, tags the success-shape claim **[I]** and keeps
**LC-F.6-1** as the settling check. Verified against `git show main:docs/spec/protocol.md`
(main `20fe4c5`, containing F.6): §6.4 is exactly the section that names
`ll_value_shape`, re-tags the bare-string claim **[I]** on the same grounds and
carries `LC-F.6-1`; `bare-json-string-token-reply` exists in main's `ll.json`
with the "[I LC-F.6-1 protocol.md 6.4] classification shape only" source.
Every hunk in `main` since the merge base leaves `transport.md` alone, so
F-7's §5.6 pointer has no counter-party. The dependency is now visible in the
file R.3 reads, which was the point. Note for the merge: **this branch's own
`protocol.md`/`ll.json` are the pre-F.6 versions** (F.6 is not an ancestor of
`c72d9ed`), so §4.5's names resolve only on the merged tree — which is the
correct direction, since the branch touches neither file and main's copy wins.

### F-5 (minor) — CLOSED

`auth.md:507-514` scopes the first clause to a reply that "addresses nothing
outstanding **and is not an auth word**", and makes the auth-word case
explicitly two-headed — a different state's command, or nothing outstanding at
all, the latter named as row `authenticated.stray-reply` and marked
"defence-in-depth for a transport that forwards". The row is now reachable and
the action column is unchanged, so no vector moved.

### F-6 (minor) — requirement met, but the clause went in twice (see N-2)

### F-7 (info) — deferral still correct

Unchanged by the delta (`LIVE-CHECKS.md` is untouched since `ea1beb6`), still
recorded in the report under "Residual, deliberately not touched (for
WP-F.11)" (`WP-F.7.md:456-460`). Carry it to WP-F.11 explicitly: LC-A.4-2's
*Helper* and *Fail* bullets still name `_handle_checktoken` and the
`checktoken` fallback while *Test*/*Pass* say `checktoken` is not on the path.

### F-8 (info) — CLOSED

`WP-F.7.md:289` now writes `rotate_now(salt_age, commands_since_salt,
socket_open)` and cites `auth.md` §5.2, whose signature at `auth.md:597` is that
order.

## New findings (all small; none moves a rule)

**N-1 (minor — precision of one [X] bracket, security-adjacent).** §1.1
(`auth.md:56-59`, and the report's corrected table row at `WP-F.7.md:536`) says
that client "sends `getkey` plain **on the password path** only" and asks for it
"with request **and** response encryption **on the token path** when its
full-connection-encryption feature is enabled". At `8cba727` the
`REQUEST_RESPONSE_VAL` form is chosen in the hashed-request helper
`WebSocket.getSaltedHash` — the per-command key request every token command
goes through (this is the site §4.4a cites) — and the *same* helper picks the
plain form when that feature is off; the token path's own key request
(`TokenHandler._getOneTimeSalt`) passes no form at all, which resolves to plain
by default and request-only under the feature. So the "only" over-claims (that
client sends `getkey` plain by default on its token paths too) and the named
site is imprecise. Direction is conservative — it makes Loxone look *more*
protective than it is, and our `getkey` plainness is still [X]-backed by the
exact `NONE` site — so this is not a re-open of F-2; it also descends from this
review's own round-1 fix text, not from a fresh mis-read by the runner.
Suggested wording: "plain on the password path [X `_getKeyAndAuthenticate`], and
plain by default elsewhere: its per-command key request
(`WebSocket.getSaltedHash`) asks for request **and** response encryption only
when its full-connection-encryption feature is on, request-only for the
no-form call the token handler makes". Same family, pre-existing, and worth
fixing in the same pass: the `enc` row of §7.6 (`auth.md:845`) says "Loxone's
own client's default for ordinary commands is request-only encryption", which is
the feature-gated behaviour, not the default.

**N-2 (minor — the delta duplicated its own insertion; report-vs-artifact).**
`auth.md:35-38` carries the F-6 clause twice:

```
  │     │                               (a retry answered 401 again is the
  │     │                               dead-token branch above)
  │     │                               (retry answered 401 again → the
  │     │                               dead-token branch above, §4.7)
```

Delete the first pair (lines 35-36) and keep the one with the §4.7 pointer.
Not a contradiction — the two say the same thing — but it is duplicated prose in
the normative diagram §4.7 claims restates its four rows "exactly", and the
report's F-6 entry (`WP-F.7.md:585-590`) describes a *single* added clause, so
the report no longer matches the artifact. Cheapest fix in the merge commit.

**N-3 (nit — the new owner question is not in the owner's queue).** It lands
twice (§7.6's *Owner flag*, `auth.md:859-865`; and `WP-F.7.md:555`
"*New owner question (F-2)*"), so it is not lost — but the numbered
"Owner decisions and Owner questions" list (`WP-F.7.md:298-321`) still holds
only S-11, S-17 and S-18. Add it as item 4 so the owner's decision queue is
complete in the one place they read.

**N-4 (nit, pre-existing — the two twin vectors cite differently).**
`auth-machine.json:494` sources `am-token-check.401-retry-already-used` to
"[P auth.md 4.10 row `token-check.401-retry-already-used`]" — there is no such
row; the input is folded into `token-check.401-fresh-key`. The new twin cites
the row that exists. Since the delta already reworded the twin's source for
this reason, reword this one to match ("row `token-check.401-fresh-key`, read
with §4.4a").

## Vectors: nothing pre-existing moved, arithmetic reproduced

`git diff ea1beb6..HEAD -- docs/spec/vectors/auth-machine.json` = **35
insertions, 0 deletions** (one new case; the only later edit is its `source`
string, inside the inserted block). 65 cases, 65 unique ids. The §4.10 ↔ vector
cross-check reproduces the runner's arithmetic exactly: **53 rows**, of which
**52** have an exact `am-<row-id>` case; `authenticated.close-fatal` is covered
by the 4003/4006 pair; **5 folded** cases in total (`close-fatal-4003`,
`close-fatal-4006`, `get-key.200-hash-alg-missing`,
`token-check.401-retry-already-used`, `refreshing.401-retry-already-used`);
**8 pure-decision** cases (4 × `am-refresh-delay-*`, 4 × `am-rotation-*`);
52 + 5 + 8 = 65 ✓. §4.10's closing sentence (`auth.md:575-584`) counts the
folded cases as **five** — 2 fatal codes + 1 hash-alg + 1 retry per side — which
matches the file ✓. Every `docs/spec/vectors/*.json` parses and ids are unique
in all eighteen files.

## Merge surface against `main` (`20fe4c5`)

`git merge --no-commit --no-ff main` in `.wt/review-F.7b`, then
`git merge --abort` (tree verified clean afterwards, `c72d9ed`). Result: **one
conflict, `LIVE-CHECKS.md`, and nothing else**. main's post-base changes do not
touch `docs/spec/auth.md`, `docs/spec/transport.md`,
`docs/spec/vectors/auth-machine.json` or this report; `protocol.md` and
`ll.json` come over from F.6 untouched by F.7; the two tracked `.pyc` files this
base still carries (`scripts/__pycache__/sync-agent-files.cpython-314.pyc`,
`tests/meta/__pycache__/test_agent_files.cpython-314-pytest-9.0.3.pyc`) are
deleted on main and unmodified here, so **the merge removes the tracked-`.pyc`
wart** (F.4's `git rm --cached` wins cleanly) — the report's caveat is true of
this base only.

1. **`CHANGELOG.md` — no entry, and that still stands.** Since the merge base
   main's CHANGELOG gained entries from F.1 and F.4 only; the three
   spec-lane merges (F.6, F.9, F.10) added none. F.7 is spec prose + docs-only
   vectors + `LIVE-CHECKS.md` with no `src/` and `tests/` hunk at all, so there
   is no user-visible change to announce and the file was outside its allowed
   list. Three precedents agree; do not add an entry to satisfy the letter of
   rule 12.
2. **`docs/spec/transport.md` — clean.** `git diff cdcfdce..main --
   docs/spec/transport.md` is empty (F.10 took `docs/spec/controls/`, F.6 took
   `protocol.md`), so F-7's §5.6 pointer merges by itself.
3. **`LIVE-CHECKS.md` — one conflict region, keep both, mind the shared tail.**
   `main` added `LC-F.6-1`, `LC-F.9-1`, `LC-F.10-4`, `LC-F.10-5` in the open
   region, moved `LC-F.10-1..3` under `## Settled` with a rewritten intro (the
   "None yet —" paragraph is deleted), and left `LC-A.4-2`, `LC-R.2a-2`,
   `LC-R.2d-1` alone; F-7's amendments to `LC-A.4-2` and `LC-R.2d-1` and its
   insert-only `LC-R.2a-2` withdrawal note therefore **merge cleanly** (verified
   in the merged tree: the amended *Test* order `keyexchange`, `getkey`,
   `authwithtoken` with "`checktoken` is **not** on this path" is present, and
   the withdrawal note citing `auth.md` §4.9 is present). The single conflict
   (`<<<<<<< HEAD` at 1768, `=======` at 1871, `>>>>>>> main` at 2013) is
   F-7's `LC-F.7-1..3` against main's four open-region appends. Resolution:
   * take **both** blocks; put ours **between `LC-F.6-1` and `LC-F.9-1`**, which
     is main's own ascending-lane order in that region (F.6 → F.9 → F.10-4 →
     F.10-5) — appending ours last is acceptable but leaves `LC-F.7-*` after
     `LC-F.10-5`;
   * **anchor trap:** both sides end their appended list with the *identical*
     line `- **Result:** open` immediately before `## Settled`, so git factored
     it out of the conflict and prints it once, after the `>>>>>>> main` marker.
     Inside the conflict, `LC-F.7-1`/`LC-F.7-2` carry their own `- **Result:**
     open` and `LC-F.7-3` does **not**, and main's `LC-F.6-1`/`LC-F.9-1`/
     `LC-F.10-4` do while `LC-F.10-5` does not. Keeping both blocks verbatim
     silently leaves one of the eight entries **without** its `- **Result:**
     open` line — the entry that ends the block you placed first. So: add
     `- **Result:** open` (preceded by a blank line) right after `LC-F.7-3`'s
     "**Why it matters:**" paragraph — i.e. before `### LC-F.9-1` in the
     recommended order — and let the single shared line after the marker belong
     to whichever entry ends the file's open region (`LC-F.10-5`). Then check
     `grep -c '^- \*\*Result:\*\*'` equals the entry count in the open region,
     and that `## Settled` still directly follows the last entry's Result line;
   * `LC-F.7-1..3` must stay **above** `## Settled` — none of them is settled,
     and LC-A.4-2/LC-R.2d-1 stay where they are (only their text changed).
4. **Post-merge cross-references, checked in the merged tree.** F.9's merged
   `structure.md:192` cites `docs/spec/auth.md` §4.9; F-7's §4.9
   (`auth.md:467-484`) still carries the 10.2 floor, the no-pre-JWT decision and
   the reciprocal "structure floor … takes the same 10.2 (WP-F.9)", so the pair
   resolves both ways. F-7 §4.5's pointer resolves into main's `protocol.md`
   §6.4 (`ll_value_shape` named, `[I]`, `LC-F.6-1`) and into main's `ll.json`
   case id, as quoted in F-4 above.

## Verification (second pass, this worktree)

| check | result |
|---|---|
| `git diff ea1beb6..HEAD` read in full | 4 files, every hunk maps to F-1…F-6/F-8 or the §6.1 extra; `LIVE-CHECKS.md` not in the delta |
| `git diff --numstat cdcfdce..HEAD -- LIVE-CHECKS.md` | `141 8`; the 8 deletions recounted by hand: 3 in `LC-A.4-2` (hunk +227), 5 in `LC-R.2d-1` (hunk +1701); `LC-R.2a-2` note insert-only; `LC-F.7-1..3` appended above `## Settled` |
| trailer grep `cdcfdce..HEAD` (9 commits) | empty |
| `git diff --numstat cdcfdce..HEAD` file set | the 7 allowed files only; zero `src/`, zero `tests/`, no `CHANGELOG.md` |
| §4.10 ↔ `auth-machine.json` cross-check | 53 rows / 52 exact / close-fatal via the 4003+4006 pair / 5 folded / 8 pure-decision = 65 unique ✓ |
| `git diff ea1beb6..HEAD -- …/auth-machine.json` | insertions only (35 +/0 −) ✓ |
| `python3 -m json.tool` on all 18 vector files | all valid; ids unique in every file |
| `uv run python scripts/provenance/citations.py docs/spec` | 0 hits |
| clean-room grep (`pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b`) over `docs/spec` | empty |
| `grep -n NUL docs/spec/transport.md` | empty |
| `grep` for "as it will exist after both lanes merge" / "after both lanes" across the branch | only `WP-F.7.md:573`, which states that no such formulation is left |
| `uv run prek run --all-files` | **all 18 hooks Passed, exit 0** (gitleaks, mypy, protected files, provenance gate included). Caveat, not this package: the run rewrites the tracked `scripts/__pycache__/sync-agent-files.cpython-314.pyc`, so `git status` is dirty afterwards — on **this** base two `.pyc` are still tracked (`scripts/…sync-agent-files.cpython-314.pyc` and `tests/meta/__pycache__/test_agent_files.cpython-314-pytest-9.0.3.pyc`); main tracks **neither**, so the merge deletes both. Restored with `git checkout --`; tree left clean |
| `uv run pytest` | **1774 passed**, total coverage 99 %, gate held |
| `loxone/lxcommunicator @ 8cba727` (`8cba7276b2bc…`) re-cloned into `$TMPDIR`, read for behaviour only | `getvisusalt` absent; `keyexchange` sent with the `NONE` form in `_exchangeKeys`; `getkey` with `NONE` in `_getKeyAndAuthenticate`; `getkey2` only from `TokenHandler._requestUserSalt` with `REQUEST_RESPONSE_VAL`; token commands `REQUEST_RESPONSE_VAL`; per-command `getkey` inside `getSaltedHash` — the delta's four [X] claims confirmed, with N-1's precision note |
| `git merge --no-commit --no-ff main` (main `20fe4c5`) | single conflict `LIVE-CHECKS.md`, resolved per the instructions above in review; aborted, tree clean |
| report-vs-artifact accuracy of "Review round 1" | accurate, except N-2 (the doubled diagram clause vs "gained the missing outcome" singular) and N-1/N-3 (the `getkey` row of the corrected [X] table; the question absent from the numbered owner list). The counts it claims are all reproducible: 65 cases, 53/53 rows, 52 + 2 + 5 + 8, 64 → 65, five folded cases, `1774 passed`, coverage 99 % |

**Secrets**: the delta adds no new literal beyond `PLACEHOLDER`-class strings and
the synthetic `test-user`/`eyJhbGciOiJub25lIn0.PLACEHOLDER.TOKEN` shapes already
in the file; no host, serial, MAC or real name. Clean.

**Verdict for the human merging:** merge `wp/F.7-auth-and-encryption` into
`main` after `git merge main` with the `LIVE-CHECKS.md` resolution above, and
take N-2 (delete `auth.md:35-36`) plus optionally N-1/N-3/N-4 in the merge or an
immediate follow-up. Nothing here blocks the merge.

**MERGE-CANDIDATE**
