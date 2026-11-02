# WP-F.6: Protocol spec fixes — text-message headers, empty bodies, edge records

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/F.6-framing-and-text-replies` off `main` |
| Depends on | nothing (main 44b9a80 or later) |
| Runs in parallel with | WP-F.7, WP-F.9, WP-F.10, WP-F.11 (file-disjoint; see "Files") |
| Size | S–M (≈ 1 day) |
| Blocking | **Must merge before R.3 lane `protocol` starts** (wave 1); WP-F.8 builds on its framing rule |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-F.6 -b wp/F.6-framing-and-text-replies main
cd ~/github/wt/aioloxone-F.6
```

Read first: `AGENTS.md`; `docs/rework/prompts/WP-R-clean-room-rewrite.md` §3, §4 (R.2),
§5, §7.3; `docs/rework/queue/RUN-R.2a.md`, paragraph **"Your role"** (binding for this
package: you are the spec team); `docs/spec/protocol.md`; `docs/spec/vectors/framing.json`,
`ll.json`, `tables.json`, `timebase.json`; `docs/corpus.md`; *Communicating with the
Miniserver* v16 (`~/Library/Caches/pyloxone/CommunicatingWithMiniserver-v16.pdf`) p. 8–9,
13, 18–25, 32–33; `loxone/lxcommunicator` (GitHub, commit `8cba727`)
`vendor/WebSocketWrapper.js` and `modules/BinaryEvent.js` as [X] (read, cite, never
transcribe).

**Files this package may edit:** `docs/spec/protocol.md`, `docs/spec/vectors/framing.json`,
`ll.json`, `tables.json`, `timebase.json`, appended `LIVE-CHECKS.md` entries, and your report.
Do not edit `auth.md`, `transport.md`, `testing.md` or the controls/structure specs. The
neighbouring halves of S-3, S-8 and S-9 are done by WP-F.7, WP-F.8 and WP-F.10.

## Goal

`protocol.md` has to match the wire the Miniserver actually produces, so that the R.3
`protocol` lane can build a decoder that receives command replies at all. The most important
item is S-1. Today the spec says text messages carry no header, and it drops a text frame
that arrives while a body is pending. On the real wire every text reply follows an
identifier-0 header, so a decoder built from the current spec loses every reply.

## Findings

### S-1 — blocking-for-R.3 — text messages are preceded by a header, and the spec drops them
- `protocol.md:40-44` and `:280-281` say text messages carry no header ("[D v16 p. 21]").
  `:126-128` sends headers 0–4 and 7 to `AWAIT_BODY`. `:166-172` drops a text frame while a
  body is pending. `:86` describes identifier 1 as a "binary file (structure file …)".
- The document says the opposite:
  - v16 p. 19: messages "are always prequeled by a binary message that contains a
    MessageHeader".
  - v16 p. 21: for text messages "we did add it [the header] for those messages as well".
  - v16 p. 24–25: `data/LoxAPP3.json` on the socket is answered "with a Message-Header …
    accordingly".
  - v16 p. 21: files with text content arrive "as a text-message".
- [X] `vendor/WebSocketWrapper.js` (`onmessage`) treats a text frame without a header as an
  error. It delivers a text frame after a header under that header's type: 0 → reply,
  1 → file.
- With the current rules, header 0 → `AWAIT_BODY` → the text frame is dropped. The corpus
  cannot catch this, because its text lines carry no header.

### S-2 — major — zero-length headers leave the decoder waiting for a body that never comes
- An exact header with `nLen = 0` and identifier 0–4 or 7 waits in `AWAIT_BODY`
  (`protocol.md:124-128`). The next header then replaces it with a spurious `header-replaced`
  diagnostic, and the empty message is lost.
- [X] `WebSocketWrapper.js` completes such a header immediately.
- `LIVE-CHECKS.md` LC-A.5-2 asks whether an empty table is "announced empty", which matters for
  the initial-tables gate.

### S-3 — minor — the `dev/` vs `jdev/` echo evidence is misstated
- `protocol.md:322-337` says the corpus "records" a `jdev/` echo [O] that "contradicts" the
  `dev/` rule.
- `tests/corpus/ll-dialects/meta.json` is `"source": "synthetic"` and hand-built.
- v16 p. 13 says the answer "will contain 'dev' instead of 'jdev'".
- The allowed RE live captures (the `live/20261018-transport-auth/` captures in the RE-notes directory of the
  `loxone-mac` repository that WP-R §3 allow-lists, [R]) show `dev/…` for every captured endpoint.
- Routing stays prefix-agnostic. Only the evidence is wrong.

### S-4 — minor — an estimated header followed directly by its payload
- [X] `WebSocketWrapper.js` handles a real case: an estimated header followed by its payload
  with no exact header in between. It accepts the payload only when its size equals the
  estimate.
- `protocol.md:111-117` and `:143-158` would turn that sequence into an overrun or a truncated
  table.

### S-5 — minor — negative `count` in the daytimer and weather tables
- `nrEntries` is a signed int32 (v16 p. 22–23).
- `protocol.md:238-276` never says what a negative count means. A naive loop misaligns the next
  record.

### S-6 — minor — a missing pad after the last text record drops a complete record
- `protocol.md:214-236` and `:267-276` drop a record whose text bytes are complete but whose
  pad is cut off at the end of the body.
- [X] `BinaryEvent.js` `readTextEvents` keeps the record. No evidence shows firmware ever omits
  the final pad, so this is a robustness rule, not a hardware claim.

### S-7 — minor — the minutes-since-midnight helper has no `1440` and no reverse direction
- `protocol.md:403-407` promises vectors in "both directions". `timebase.json` has only
  `0`, `480` and `1439`, in one direction.
- `controls/daytimer.md:43` makes `1440` legal ("bounded by 1440"). Neither its rendering nor
  the out-of-range behaviour is defined.

### S-8 (protocol part) — major — the bare-JSON-string `authwithtoken` reply is tagged [O] without an observation
- `protocol.md:299-302` (§6.4) and the `ll.json` case `bare-json-string-token-reply` rest on a
  synthetic corpus entry. The other sources do not support it:
  - `docs/rework/research/04` §2.8 does not list the shape.
  - The RE notes and live captures do not show it.
  - [X] `modules/WebSocket.js` (`_authWithToken`) reads the reply as an LL envelope whose
    object value carries `tokenRights` and `validUntil`.
- By the R.2 rule and CG-6 this must be [I] with a live-check id. WP-F.7 and WP-F.8 fix the
  auth and fake halves.

### S-9 (protocol part) — minor — external-tracker issue numbers point implementers at a forbidden source
- `protocol.md:184-185` and `:313`, and `ll.json:55` ("public upstream issue …"), give
  implementers the issue numbers of the predecessor's public tracker, which WP-R §3 forbids
  them to read.
- `ll.json:55` tags the rule [O]. `protocol.md:313` tags the same rule [P] and says it is "not a
  capture recorded here".

## Deliverables

1. **`protocol.md` §1, §2.2, §3, §6 (S-1).** State the wire rule with [D v16 p. 19, 21, 24–25]
   and [X]:
   - Every text message follows an exact header with identifier 0 (command reply) or
     identifier 1 (a file with text content).
   - In `AWAIT_BODY` under identifier 0 or 1, the next **text** frame is the body. It completes
     the message regardless of its UTF-8 byte length. A length that differs from `nLen` yields
     a diagnostic value (name it, e.g. `text-length-mismatch`); it never raises and is never
     logged in this layer.
   - A text frame under any other pending identifier keeps today's resync rule.
   - A text frame in `AWAIT_HEADER` is still delivered as a reply, retagged as a [P] tolerance:
     the corpus's logical form needs it, and it is not the wire rule.
   - Decide and state what a **binary** frame does under a pending identifier 0. Recommended:
     treat it as body data and decode it UTF-8 with the §3.4 fallback.
   - Correct the identifier 1 row: a text file is a text frame after header 1; a binary file is
     a binary frame after header 1.
   - Add a message kind for a text file (e.g. `text_file`) next to `text_reply`, and say which
     layer consumes it. Command replies go to the LL parser; text files go to whoever asked.
   - Update §10.5 (the identifier table is stated once).
2. **`protocol.md` §3.1 (S-2).** An exact header with `nLen = 0` and identifier 0–4 or 7
   completes immediately with an empty message (an empty table, an empty reply) [X + P].
3. **`protocol.md` §6.8 (S-3).** Cite [D v16 p. 13] and the [R] live captures for the `dev/`
   echo. State that the corpus entry `ll-dialects` is synthetic and its `jdev/` echo is
   unobserved. Keep routing prefix-agnostic as [P]. Add a follow-up line in your report for the
   testing lane, which owns `tests/corpus/`, to correct that entry.
4. **`protocol.md` §2.5/§3.2 (S-4).** Under an estimated pending header, a non-header binary
   frame whose length equals the estimate completes the message with a diagnostic
   (`estimated-without-exact`). Any other non-header frame triggers the resync diagnostic. Tag
   it [X `WebSocketWrapper.js`] + LC-A.3-1.
5. **`protocol.md` §5.3/§5.4/§5.6 (S-5).** A negative `count` emits a truncation diagnostic
   naming the table and stops decoding that body. Say whether earlier complete records are
   kept (recommended: yes).
6. **`protocol.md` §5.2/§5.6 (S-6).** A text record whose text bytes are complete is emitted
   even if the body ends inside its pad, with a `text-pad-short` diagnostic [X + P].
7. **`protocol.md` §9 (S-7).** The minutes helper's domain is 0–1440, where 1440 is the end of
   the day. Give its printed form (recommended `24:00`) and its reverse direction. Values
   outside the domain are reported, not wrapped; say how.
8. **`protocol.md` §6.4 and `ll.json` (S-8, protocol part).** Retag the bare-string dialect
   [I], name its helper (the reply-shape classifier), and add `LC-F.6-1`. The check: one
   redacted `authwithtoken` reply, recording only its envelope shape and value type. Keep the
   parser able to classify the shape, but note that the documented/[X] success shape is an LL
   envelope with an object value.
9. **`protocol.md`, `ll.json` (S-9, protocol part).** Remove the issue numbers and state the
   fact as "externally reported, not captured in this repository". Align the `ll.json` tag to
   [P].
10. **Vectors.** Add these to `framing.json`:
    - header 0 + text → `text_reply`;
    - header 1 + text → `text_file`;
    - estimated header 0 → exact header 0 → text;
    - header 0 → binary frame (your §3 decision);
    - exact header 2 with `nLen = 0` → empty `value_table`;
    - exact header 0 with `nLen = 0` → empty `text_reply`;
    - estimated header + equal-length payload;
    - estimated header + different-length payload.

    Add these to `tables.json`:
    - daytimer and weather with `count = -1`;
    - text body ending inside the final pad.

    Add these to `timebase.json`:
    - minutes 1440, −1 and 1441;
    - `to_minutes_since_midnight` for `00:00`, `08:00`, `23:59` and `24:00`.

    Build bodies with Python `struct.pack` and record each command in the case `source` or the
    file `note`.
11. **`LIVE-CHECKS.md`**: append `LC-F.6-1` (S-8). If you add any further [I] rule, give it an
    `LC-F.6-<n>` entry. Append only.

## Tests / verification of the fix

- Re-decode every new `framing.json` and `tables.json` case by hand with a throwaway
  `python3 -c` using `struct.unpack_from`. Record the commands in the report. No helper script
  is committed.
- Walk the S-1 sequence (header 0, `nLen = N`, then a text frame of N bytes) through the
  rewritten §3 by hand, and quote the rule numbers that apply at each step in the report.
- Check that no rule in `protocol.md` still says text messages carry no header:
  `grep -n -i 'no header\|no binary header' docs/spec/protocol.md` must show only the
  tolerance sentence.

## Out of scope

- `auth.md`, `transport.md` (the HTTP-vs-websocket structure download is WP-F.8's S-26) and
  `testing.md` (the fake sending header 0 before each reply is WP-F.8's S-1 part).
- `tests/corpus/` and `docs/corpus.md` (testing lane).
- Code of any kind, and `docs/contract.md`.

## Rules

- **Spec-team rules:** `RUN-R.2a.md` "Your role" applies in full. In particular:
  - Write only under `docs/spec/`, plus appended `LIVE-CHECKS.md` entries and your report.
  - No code files.
  - Every rule carries a non-code source tag; [I] rules name a helper and a live-check id.
  - No old-project identifiers. The gate grep must stay empty.
- Read Loxone's `lxcommunicator` for behaviour only. Cite the file; never paste its code.
- No secrets, IPs, serials or real house data in prose or vectors. Use synthetic uuids only.
- Never contact a Miniserver, Home Assistant or a Loxone cloud service. No `mcp__loxone__*`
  tools.
- Commits: conventional (`docs(spec): …`). **No AI attribution trailers** (no
  `Co-Authored-By`, no `Assisted-by`) and no `Signed-off-by` added by you. **Never push.**

## Verification commands

```bash
cd ~/github/wt/aioloxone-F.6
uv run python scripts/provenance/citations.py docs/spec           # prints nothing
# clean-room gate grep: the second-to-last command of the verification block in docs/rework/queue/RUN-R.2a.md, run on docs/spec, prints nothing
grep -rnE '#[0-9]{3}\b' docs/spec/protocol.md docs/spec/vectors/ll.json   # empty
for f in docs/spec/vectors/*.json; do python3 -m json.tool "$f" >/dev/null || echo "BAD $f"; done
uv run prek run --all-files
```

## Report

`docs/rework/reports/WP-F.6.md`, committed and printed. It contains:
- each finding id with what changed (file:section);
- the new vectors and the exact commands that produced or checked them;
- the new LC entries;
- the follow-up for the testing lane (correcting the corpus `jdev/` echo);
- a statement that you read `lxcommunicator` only for behaviour and transcribed nothing.

Do not merge. Leave the branch for review.
