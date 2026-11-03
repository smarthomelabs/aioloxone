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
