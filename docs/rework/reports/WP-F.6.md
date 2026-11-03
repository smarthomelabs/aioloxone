# WP-F.6 report — protocol spec fixes: text-message headers, empty bodies, edge records

| | |
|---|---|
| Branch | `wp/F.6-framing-and-text-replies` off `main` (`cdcfdce`, dependency "main ≥ 44b9a80" satisfied) |
| Kind | spec team — prose (`docs/spec/protocol.md`) + JSON vectors + one appended live check |
| Findings | S-1 … S-9 (protocol parts), from `docs/rework/reports/REVIEW-2026-11-02-lib-spec.md` |
| Files touched | `docs/spec/protocol.md`, `docs/spec/vectors/{framing,ll,tables,timebase}.json`, appended `LIVE-CHECKS.md`, this report |

## Per-finding summary

### S-1 — text messages are preceded by a header, and the spec dropped them (blocking-for-R.3)

- **§1.1** rewritten: every message the Miniserver sends, binary *or*
  text, is preceded by its 8-byte header [D v16 p. 19 "always
  prequeled by a binary message that contains a MessageHeader", p. 21
  "we did add it for those messages as well", p. 24–25
  `data/LoxAPP3.json` "will respond with a Message-Header …
  accordingly"] + [X `vendor/WebSocketWrapper.js` `onmessage`, which
  treats a text frame without a pending header as an error and delivers
  a text frame under the pending header's type].
- **§2.2** identifier table corrected: identifier 0 = text message
  (body is the next text frame; a binary frame is decoded as text per
  §3.2/§3.4 [P]); identifier 1 = *file*, not "binary file" — a text
  file arrives as a **text** frame, a binary file as a **binary**
  frame, the header identifier being 1 either way [D v16 p. 21 "files
  with text-content … will be delivered as a text-message", p. 24
  SVG-vs-PNG decided by the response type in the Message-Header].
- **§3.2** rules rewritten and given an explicit consultation order:
  under a pending identifier **0 or 1** the next **text** frame *is the
  body*; it completes the message regardless of its UTF-8 byte length;
  a length that differs from `nLen` yields the diagnostic value
  `text-length-mismatch` and never raises and is never logged (§10.1).
  Under a pending identifier **0** a **binary** frame is body data
  decoded with the §3.4 UTF-8/latin-1 fallback (decision stated, tagged
  [P] — frame type carries no meaning under id 0 and firmware behaviour
  here is unrecorded). Under identifiers 2/3/4/7 a text frame keeps the
  old resync rule.
- **§3.1** text-in-`AWAIT_HEADER` retagged from [O] to a **[P]
  tolerance**: "a text message that arrives while no header is pending
  is delivered as a reply" — needed by the corpus's logical form
  (§1.2), not the wire rule. This is the *only* "no header" sentence
  left (grep below).
- **§3.5** new: message kinds out of the framer — `text_reply` (id 0),
  `text_file` / `binary_file` (id 1, by frame type), plus the tables,
  keepalive and out-of-service; `text_reply` goes to the LL parser,
  files go to whoever asked, never to the LL parser or state
  subscribers. **§10.5** updated: the identifier table (§2.2) and the
  kind set (§3.5) are stated once, everything else derives.
- **§6** opening no longer says text replies carry no header; §7
  identifier wording aligned.

**S-1 sequence walked by hand through the rewritten §3** (header 0,
`nLen = N`, then a text frame of `N` bytes):

1. Frame 1 (8 bytes, `0x03`, identifier 0, parses) → §2.3 strict parse
   ok; §3.1 bullet 1: identifier 0 is not 5/6, `nLen ≠ 0` → move to
   `AWAIT_BODY(header 0, exact, N)`.
2. Frame 2 (text) in `AWAIT_BODY`: §3.2 order — bullet 1 (header-shaped
   frame under *estimated* header) not applicable (header is exact);
   bullet 2 (non-header frame under *estimated* header) not applicable;
   bullet 3 applies: **text under a pending identifier 0 is the body** —
   the message completes as `text_reply`, UTF-8 byte length equals
   `nLen` so no `text-length-mismatch` diagnostic, decoder returns to
   `AWAIT_HEADER`.
3. Result: one `text_reply` message, no diagnostics. Under the *old*
   §3.2 this sequence hit "a text message mid-body … drops the pending
   body **and** the text message" → every reply lost; the old
   `AWAIT_HEADER`-only text rule never fired because the header put the
   decoder into `AWAIT_BODY`.

### S-2 — zero-length headers completed immediately

**§3.1** new clause: an **exact** header (estimated bit clear) with
`nLen = 0` and identifier 0–4 or 7 completes immediately with an empty
message (empty text reply, empty file, empty table) and the decoder
never enters `AWAIT_BODY` [X `vendor/WebSocketWrapper.js` resolves a
zero-length header at once + P — the alternative strands the decoder
until the next header arrives, producing a spurious `header-replaced`
and losing the empty message]. Pinned by two new framing cases, one of
them the "announced empty" form **LC-A.5-2** asks about for the
initial-tables gate.

### S-3 — `dev/` vs `jdev/` evidence corrected

**§6.8** rewritten: the echo **drops the leading `j`** [D v16 p. 13
"the answer will contain 'dev' instead of 'jdev'"], the allow-listed RE
live captures (`live/20261018-transport-auth/`, shapes and counts
cited, contents not copied) show **8** `dev/`-prefixed echoes and **0**
`jdev/` echoes among the captured responses (all sent paths carry
`jdev/`) [R], and the web client shows
the same [X `modules/WebSocket.js`]. The corpus entry `ll-dialects` is
**synthetic** (`"source": "synthetic"`, hand-built — verified in
`tests/corpus/ll-dialects/meta.json`), so its `jdev/` echo is an
unobserved hand-authored spelling, not a contradiction. Routing stays
prefix-agnostic [P].

### S-4 — estimated header followed directly by its payload

**§2.5** gained a pointer; **§3.2** bullets 1–2 state the rule: under
an estimated pending header a non-header frame whose length **equals**
the estimate **is** the payload — the message completes with the
diagnostic `estimated-without-exact`; any other length cannot be
trusted → resync diagnostic, header dropped, `AWAIT_HEADER`. Tagged [X
`vendor/WebSocketWrapper.js`, which accepts such a payload only when
the sizes are exactly equal] + LC-A.3-1 (estimated headers remain
unobserved here). Text under a pending id 0/1 stays governed by the
S-1 text rule.

### S-5 — negative `count` in daytimer and weather tables

**§5.3 / §5.4**: `nrEntries` is a signed int32 [D v16 p. 22–23] and a
negative count must never drive the cursor. **§5.6**: a negative count
is handled like a truncation — complete records before it are kept, one
truncation diagnostic naming the table, decoding of that body stops; no
wrapping or negation (a naive `28 + 24 × count` cursor would misalign
every later record) [D for the signedness + P for the handling].

### S-6 — body ending inside the final pad keeps the record

**§5.2** new bullet: a text record whose declared text bytes are all
present is emitted even when the body ends inside its final pad, plus a
`text-pad-short` diagnostic [X `modules/BinaryEvent.js` `readTextEvents`
keeps text already read when the buffer ends mid-pad + P — no evidence
shows firmware omitting the final pad; robustness rule, not a hardware
claim]. §5.6 cross-references it (text bytes themselves short → record
dropped, contrast stated).

### S-7 — minutes-since-midnight helper domain

**§9.4** new: domain **0–1440 inclusive**, 1440 = end of the day;
forward rendering prints `24:00` (distinct from `00:00`; ISO-8601's own
end-of-day form, the recommendation adopted); the reverse direction
maps `24:00` back to 1440. Out-of-domain values (`-1`, `1441`) are
**reported, never wrapped or clamped**: the helper returns a failure the
caller surfaces as a diagnostic / protocol error value with reason
`minutes-out-of-range` (consistent with §10.1/§10.2). This section is
the single source for that domain: WP-F.10's `controls/daytimer.md`
("Window bounds" paragraph) delegates the minutes domain here instead
of restating a bound — see the F.10 note below.

### S-8 (protocol part) — bare-JSON-string `authwithtoken` retagged [I]

**§6.4** rewritten: the bare-JSON-string shape is kept as a classifier
output of the named helper `ll_value_shape` (a JSON string is decidable
and must not raise `ll-unparsable`), but the claim that `authwithtoken`
answers this way is retagged **[I]** with live check **LC-F.6-1**:
the recorded fw-17 LL algebra (research 04 §2.8 — verified, it does not
list the shape), the RE notes and the live captures (verified: no
`authwithtoken` reply among them) do not support it, and [X
`modules/WebSocket.js` `_authWithToken`] reads the reply as an **`LL`
envelope whose object value** carries `tokenRights` (with `validUntil`
consumed from that object value in `modules/TokenHandler.js`).
The auth state machine must treat the LL-envelope-with-object shape as
the expected success. `ll.json` case `bare-json-string-token-reply`
retagged [I LC-F.6-1] (id kept so F.7/F.8 references hold); the
`ll.json` note now splits the observed dialect set from the [I] one.

### S-9 (protocol part) — external tracker issue numbers removed

`issue #517` is gone from **§3.4** and **§6.6** and from `ll.json`; the
fact is stated as "externally reported, not captured in this
repository". The `ll.json` tolerance case retagged [O] → **[P]**,
matching `protocol.md` §6.6. `F#9` / `F#10` stay (this repository's own
live-check ids).

## New vectors and their derivation commands

All bodies were built and every expected value re-derived with throwaway
`python3` + stdlib `struct` only (no repository code was run to produce
or check any expected value). The build commands (each a
`python3 - <<'EOF'` heredoc, run 2026-11-02 in the worktree):

- Headers: `struct.pack('<BBBBI', 3, identifier, info, 0, nLen).hex()` —
  e.g. `hdr(0,0,14) = 030000000e000000`, `hdr(1,0,6) = 0301000006000000`,
  `hdr(1,0,8) = 0301000008000000`, `hdr(0,1,9999) = 030001000f270000`,
  `hdr(0,0,1) = 0300000001000000`, `hdr(0,0,0) = 0300000000000000`,
  `hdr(2,0,0) = 0302000000000000`, `hdr(2,1,24) = 0302010018000000`,
  `hdr(0,0,5) = 0300000005000000`.
- `framing.json` (10 new cases): `stream-header-0-text-reply` (text
  `{"ok":"hello"}` measured `len(t.encode('utf-8')) = 14` → `nLen 14`),
  `stream-header-1-text-file` (`<svg/>` = 6 bytes),
  `stream-header-1-binary-file` (the public 8-byte PNG signature
  `89504e470d0a1a0a`), `stream-estimated-exact-text-reply`,
  `stream-header-0-binary-body-latin1` (`0xff` is invalid UTF-8, latin-1
  → `ÿ`), `stream-exact-header-0-empty-text-reply`,
  `stream-exact-header-2-empty-value-table`,
  `stream-estimated-without-exact-equal-length` (24-byte value-table
  body, `struct.unpack_from('<d', b, 16) = 1.5`, uuid printed per the
  `<IHH`+raw rule), `stream-estimated-without-exact-different-length`
  (10-byte frame), `stream-header-0-text-length-mismatch` (`hello!` =
  6 bytes vs `nLen 5`).
- `tables.json` (3 new cases):
  `daytimer-negative-count` — `rec1 = uuid + struct.pack('<d',0.5) +
  struct.pack('<i',1) + struct.pack('<iiii',1,480,1320,1) +
  struct.pack('<d',1.0)`, `rec2 = uuid + struct.pack('<d',0.0) +
  struct.pack('<i',-1)`; verified `struct.unpack_from('<i', body, 76) =
  -1`, rec1 fields unpack back exactly;
  `weather-negative-count` — `uuid + struct.pack('<I',600000000) +
  struct.pack('<i',-1)`, unpacked `lastUpdate = 600000000`, signed count
  `= -1`;
  `text-pad-short-keeps-record` — `uuid + icon + struct.pack('<I',5) +
  b"hello" + b"\x00"` → body 42 bytes, full record 44 (`36 + ceil4(5)`),
  text `b"hello"` present, 1 of 3 pad bytes in the body.
- `timebase.json` (7 new cases): forward `1440 → "24:00"`
  (`f"{1440//60:02d}:{1440%60:02d}"`), `-1` and `1441 →
  {"error":"minutes-out-of-range"}`, reverse `00:00/08:00/23:59/24:00 →
  0/480/1439/1440` (`int(h)*60+int(m)`).
- All 13 new framing/tables cases were then **re-decoded** by a second
  throwaway script using `struct.unpack_from` only (header parse
  `<BBBBI`, uuid `<IHH`+raw 8, value `<d`, text `36+ceil4`, daytimer
  `<i` count + `<iiiid` entries, weather `<I`/`<i` + `<iiiii`+`<d`×6) —
  every expected message, entry and diagnostic matched ("ALL OK"). The
  timebase expectations matched an integer-arithmetic check of the same
  script. No helper script is committed.

## New live-check entries (LIVE-CHECKS.md hygiene)

**One** entry added: **LC-F.6-1** ("Does `authwithtoken` answer with a
bare JSON string or an LL envelope?"), carrying the §6.4 [I] rule. It
was appended as a contiguous block at the end of the open section,
immediately above `## Settled`, ending with its own `- **Result:** open`
line. `git diff --numstat cdcfdce -- LIVE-CHECKS.md` = **47 insertions,
0 deletions** — a pure append; no other entry, id, or the `## Settled`
heading was touched.

## Follow-up: testing lane (owns `tests/corpus/`)

1. Correct `tests/corpus/ll-dialects/meta.json`: its `jdev/…` echo is
   hand-authored (`"source": "synthetic"`); its `"evidence": "O"` tag
   overstates that spelling (§6.8 cites [D v16 p. 13] + [R] for the
   `dev/` echo; routing stays prefix-agnostic so no behaviour changes).
2. The corpus stores text replies as header-less logical lines, which is
   why the corpus cannot catch S-1 (§1.2/§3.1 keep accepting that form
   as a [P] tolerance). A corpus entry or schema note showing header 0 +
   text would pin the wire rule where the corpus replays it — the
   testing lane's call.

## Left for the neighbouring halves (not written here)

- **WP-F.7 (auth.md)**: consume the §6.4 retag — the expected
  `authwithtoken` success shape is the LL envelope with an object value
  ([X]); the bare-string path is classifier-only until LC-F.6-1 runs;
  classifier name `ll_value_shape`.
- **WP-F.8 (transport.md, testing.md)**: the fake must send header 0
  before every text reply (their S-1 part); the framer's kind set
  (§3.5, incl. `text_file`/`binary_file`) and diagnostic names
  (`text-length-mismatch`, `estimated-without-exact`, `text-pad-short`,
  reason `minutes-out-of-range`) are what the kit and the fake must
  emit/expect; §3.1's empty-header completion is what the fake uses for
  "announced empty" tables (LC-A.5-2).
- **WP-F.10 (controls/daytimer.md)**: §9.4 fixes the domain, the
  `24:00` rendering and the reverse direction; WP-F.10's "Window
  bounds" paragraph delegates the minutes domain to §9.4 rather than
  restating a bound, so this spec stays the single source.

## Clean-room statement

`loxone/lxcommunicator` @ `8cba727` (clone in `$TMPDIR`, outside the
repository) was **read for behaviour only** and is cited by file and
function; nothing from it is transcribed into spec text or vectors. No
reference implementation, legacy tree or derived code body was opened
during this package; sources used were the v16 PDF (pages re-read via a
throwaway pypdf dump), `docs/spec/`, `LIVE-CHECKS.md`, the corpus meta,
the allow-listed RE live captures (endpoint-name grep only), research
document 04 §2.8, and vectors derived with stdlib `struct` arithmetic.
AI help on this package is to be disclosed in the PR description by the
human sending it.

## Verification summary (all run in `.wt/F.6` after `uv sync`)

| Check | Result |
|---|---|
| `uv run python scripts/provenance/citations.py docs/spec` | `citations: 0 hit(s)` / `no citations found`, exit 0 |
| `grep -rniE 'pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b' docs/spec` | empty (exit 1) |
| `grep -rnE '#[0-9]{3}\b' docs/spec/protocol.md docs/spec/vectors/ll.json` | empty (exit 1) |
| `grep -n -i 'no header\|no binary header' docs/spec/protocol.md` | exactly one line — the §3.1 tolerance bullet |
| `python3 -m json.tool` every `docs/spec/vectors/*.json` | all 18 files parse |
| hand re-decode of all 13 new framing/tables cases + timebase arithmetic (throwaway `python3`, `struct` only) | all match ("ALL OK") |
| `uv run prek run --all-files` | 17 hooks declared; first run recompiles the tracked `scripts/__pycache__/sync-agent-files.cpython-314.pyc` (known artifact, restored, not committed); rerun 17/17 Passed |
| `uv run pytest` | 1774 passed, total coverage 99 % |

Known recurring artifact: the agent-files meta hook recompiles the
tracked `scripts/__pycache__/sync-agent-files.cpython-314.pyc` on its
first run; restored before committing and not part of this branch (the
2026-11-01 night report records the same chore; untracking it belongs to
A.16).

## Review round 2 (review `ce40fab`, MERGE-CANDIDATE, findings F-1…F-6)

Fixed on this branch: **F-1** (verification table: 17 hooks declared,
first-run `.pyc` recompile noted as the known artifact, rerun 17/17);
**F-2** (`timebase.json` new-case count 8 → 7 — forward 3 + reverse 4);
**F-3** (`tokenRights` cited to `modules/WebSocket.js` `_authWithToken`,
`validUntil` to `modules/TokenHandler.js`, in §6.4, the LC-F.6-1 entry
and this report; check subject unchanged); **F-4** (§3.2 bullet 2: a
text frame after an estimated header completing is now tagged a [P]
choice of this library with the note that [X] errors on that case — its
size gate compares the estimate against a binary `byteLength` a text
frame does not carry — LC-A.3-1 anchor kept); **F-6** (§6.8 and this
report: the capture count "8 `dev/` echoes, 0 `jdev/` echoes among the
responses, all sent paths `jdev/`" replaces "every captured endpoint";
count reproduced in the worktree). **F-5** skipped as optional per the
review. The LC-F.6-1 edit touched only this package's own appended
entry; `git diff --numstat cdcfdce -- LIVE-CHECKS.md` stays a pure
append (47 insertions, 0 deletions).

## Review round 3 (cross-lane dangling quote from the WP-F.10 review `d4e187d`, finding 2)

The §9.4 [P] basis quoted `"bounded by 1440"` from `controls/daytimer.md`;
WP-F.10's branch replaces that phrasing with a delegation to §9.4
("Window bounds"), so the quote would dangle after either merge order.
Re-pointed in `protocol.md` §9.4 (now cites the delegation and the
`to`-exclusive tiling in that paragraph, no quoted phrase) and in this
report's S-7 summary and F.10 bullet. Verified against
`wp/F.10-controls-spec` read-only; no sweep hit remains on
`grep -n 'daytimer\|1440' docs/spec/protocol.md
docs/rework/reports/WP-F.6.md` that quotes sibling-owned text.
`LIVE-CHECKS.md` untouched this round.

Do not merge; branch left for review with `docs/rework/queue/REVIEW-template.md`.
