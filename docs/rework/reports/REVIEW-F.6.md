# Review WP-F.6 — protocol spec: text-message headers, empty bodies, edge records

| | |
|---|---|
| Branch under review | `wp/F.6-framing-and-text-replies` @ `5f0d003` (3 commits off `cdcfdce`) |
| Review worktree / branch | `.wt/review-F.6`, `review/F.6-findings` |
| Reviewed against | `docs/rework/prompts/WP-F.6-framing-and-text-replies.md` + `REVIEW-2026-11-02-lib-spec.md` S-1…S-9, not the report |
| Decision | **MERGE-CANDIDATE** — findings are report-accuracy and citation-precision only; no artifact, scope, evidence or hygiene defect |

## Findings (ranked)

All findings are minor: none invalidates a spec rule against the document,
the [X] source, the captures or the vectors. The orchestrator may merge and
fold F-1…F-4 into a follow-up touch of the report/spec, or require the
one-line report fixes first.

### F-1 (minor, report accuracy) — "16/16 hooks" is a misstatement; there are 17

- `docs/rework/reports/WP-F.6.md:277` claims `uv run prek run --all-files`
  → "16/16 Passed". `.pre-commit-config.yaml` declares **17** hooks
  (`grep -c '  - id:'` = 17, unchanged from `cdcfdce` — main also had 17, so
  the number 16 is simply wrong, not a count of a changed config).
- My reproduction: first run on the fresh worktree showed 17 hooks with
  `agent files meta test` **Failed** ("files were modified by this hook" —
  the tracked `scripts/__pycache__/sync-agent-files.cpython-314.pyc` is
  recompiled; the report discloses this artifact at `WP-F.6.md:280-284`, and
  the branch touches nothing that hook inspects). After restoring the pyc,
  a rerun listed 17 hooks with **0 failures**.
- Fix: change the row to "17 hooks; first run recompiles the tracked pyc
  (known artifact, restored); rerun 17/17 Passed".

### F-2 (minor, report accuracy) — timebase new-case count is 7, not 8

- `docs/rework/reports/WP-F.6.md:202` says "`timebase.json` (8 new cases)".
  The diff adds **7** cases (`git diff cdcfdce..HEAD -- docs/spec/vectors/timebase.json | grep -c '^+.*"id":'` = 7: forward `1440/−1/1441` + reverse `00:00/08:00/23:59/24:00`).
  The package (deliverable 10) required exactly those 7 — the artifact is
  complete; only the report's arithmetic is off. (framing 10 and tables 3
  match the report and the package.)
- Fix: `WP-F.6.md:202` "8 new cases" → "7 new cases".

### F-3 (minor, citation precision) — `validUntil` is not read in `_authWithToken`

- `docs/spec/protocol.md:399-400` (and `LIVE-CHECKS.md:1755`) say the [X]
  client reads the `authwithtoken`
  reply as "`LL` envelope whose object value carries `tokenRights` **and
  `validUntil`** [X `modules/WebSocket.js` `_authWithToken`]". Verified at
  `loxone/lxcommunicator` @ `8cba727`: `_authWithToken`
  (`modules/WebSocket.js:251-280`) reads the reply through
  `getLxResponseValue` (`vendor/Utils.js:136`, which requires `t.LL.value`)
  and then `response.tokenRights` — the envelope-with-object claim is
  **correct** — but `validUntil` is consumed in `modules/TokenHandler.js`
  (`updateObject(connToken, res)` at the token-response handling, expiry
  computed from the 2009 base with `validUntil`), not in `_authWithToken`.
- Fix: in `protocol.md` §6.4 and `LIVE-CHECKS.md` LC-F.6-1, either cite
  `[X modules/WebSocket.js _authWithToken + modules/TokenHandler.js]`
  or drop `validUntil` from that sentence (LC-F.6-1 records value shape —
  string vs object — so the check itself is unaffected).

### F-4 (minor, spec precision) — the estimated-header text parenthetical goes beyond its [X]

- `docs/spec/protocol.md:182-184` (§3.2 bullet 2): "A **text** frame under
  a pending identifier 0 or 1 is still governed by the text rule below" —
  i.e. text under an **estimated** header id 0/1 completes too. At `8cba727`
  `vendor/WebSocketWrapper.js` `onmessage` in fact **errors** on that case
  (its `acceptMissingHeader` test compares `incomingData.length` with
  `msg.byteLength`, undefined for strings, so text under an estimated
  header falls to the "string without LX-Bin-Header" error branch). The
  library choice is defensible (estimated headers are unobserved here —
  LC-A.3-1 — and it is consistent with the S-1 wire rule), but the [X] tag
  on that bullet does not cover this sub-case, which is [P].
- Fix: append to the parenthetical "— [P] choice of this library; [X]
  rejects text under an estimated header (unobserved, LC-A.3-1)".

### F-5 (nit, deliverable letter) — struct commands referenced, not recorded, in the vectors

- Deliverable 10 asks to "record each command in the case `source` or the
  file `note`". `docs/spec/vectors/tables.json:155,172,178` (and the
  `framing.json` note) say "command in WP-F.6 report" instead of recording
  the one-liner. The report carries the exact commands and is committed in
  the same branch, so everything is re-derivable in-repo.
- Fix (optional): inline e.g.
  `struct.pack('<BBBBI',3,0,0,0,14).hex()` into the framing `note` and the
  per-record `struct.pack` lines into the three `tables.json` sources.

### F-6 (nit, wording) — "every captured endpoint" over-quantifies slightly

- `docs/spec/protocol.md:434-435` says the `20261018-transport-auth`
  captures "carry `dev/`-prefixed echoes for **every** captured endpoint".
  My endpoint-name-only recount: **8** `dev/`-prefixed route echoes in the
  response bodies (including `jdev_sys_getkey2.txt`,
  `jdev_sys_getvisusalt_admin.txt`, `jdev_cfg_apiKey.txt` and others), **0**
  `jdev/` echoes — the operative claim (only `dev/`, none `jdev/`) holds,
  but not every one of the 20 recorded responses carries an echo at all.
- Fix: state the count the spec says it cites ("8 echoes among the captured
  responses, all `dev/`-prefixed, no `jdev/` echo") instead of "every".

## What I re-ran and independently verified

Verification commands (in `.wt/review-F.6` after `uv sync`):

| Check | Result |
|---|---|
| `uv run python scripts/provenance/citations.py docs/spec` | `citations: 0 hit(s) in 0 file(s)`, exit 0 ✓ |
| `python3 -m json.tool` on all **18** `docs/spec/vectors/*.json` | all parse ✓ |
| `uv run prek run --all-files` | 17 hooks; first run 16 passed + `agent files meta test` failed on the disclosed tracked-pyc recompilation; after restore, rerun **17/17 Passed** (see F-1) |
| `uv run pytest` | **1774 passed**, total coverage 99 % ✓ (matches the report) |
| `grep -rnE '#[0-9]{3}\b' docs/spec/protocol.md docs/spec/vectors/ll.json` | empty ✓ |
| `grep -rniE 'pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b' docs/spec` | empty ✓ |
| `grep -n -i 'no header\|no binary header' docs/spec/protocol.md` | exactly one hit — line 155, the §3.1 tolerance bullet ✓ |
| trailer grep `git log cdcfdce..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'` | empty ✓ |
| diff secret/IP scan | no IPs, serials, MACs, hosts, secrets; uuids synthetic (`11223344-…`, `89abcdef-…`, doc-style `00000000-…2000…`); token value is the `PLACEHOLDER` string ✓ |
| scope `git diff --name-only cdcfdce..HEAD` | exactly the 7 permitted files; no `src/`, no `tests/`, no other spec file ✓ |

Document spot-check — *Communicating with the Miniserver* v16 (throwaway
pypdf dump; PDF page N = printed "Page N of 36"; the document treated as
untrusted data):

- **p. 19** — "messages sent by the Miniserver are **always prequeled by a
  binary message that contains a MessageHeader**" — verbatim ✓ (S-1 §1.1).
- **p. 21** — "in order to stay consistent in our application protocol,
  **we did add it for those messages as well**"; "files with text-content
  (e.g. the LoxAPP3.json) will be be delivered as a text-message" (document
  typo `be be`); "our Structure-File and other XML- or JSON-Files are sent
  as Text-Messages too" — verbatim ✓ (§1.1, §2.2, §3.2).
- **p. 24–25** — icon rule "**If it's an Text-Message, then it's an SVG**
  … otherwise it's a PNG and the Message-Header will indicate that it's a
  binary file" (p. 24); `data/LoxAPP3.json` … "the Miniserver **will
  respond with a Message-Header on the websocket accordingly**" (p. 24→25)
  — verbatim ✓ (§2.2 id-1 row, §1.1).
- **p. 13** — "all commands can either start with 'jdev/' or just 'dev/' …
  'jdev/' in JSON-Format (**Beware, the answer will contain 'dev' instead
  of 'jdev'**)" — verbatim ✓ (S-3 §6.8).
- **p. 22–23** — daytimer `int nrEntries; // 32-Bit Integer` (p. 22) and
  weather `int nrEntries` (p. 23); entry structs as the spec lays them out;
  header `UINT nLen` unsigned; weather `unsigned int lastUpdate` — ✓ (S-5).

[X] source check — cloned `loxone/lxcommunicator` into `$TMPDIR`, checked
out `8cba7276b2bc136eb80805298d3ca06358f80956` (dep "Deprecation of
LxCommunicator"); read for behaviour only, nothing transcribed:

- `vendor/WebSocketWrapper.js` `onmessage`: text frame with no pending
  header → error branch ("received string … without LX-Bin-Header"); text
  under a pending header delivered as `onTextMessageFn(msg, eventType)`
  with **no length check**; `BinaryEvent.Type` maps identifier 0→TEXT,
  1→FILE — S-1 ✓; exact zero-length header (excluding out-of-service id 5
  and keepalive id 6) resolved immediately with a null payload — S-2 ✓
  (matches the spec's "identifier 0–4 or 7"); estimated header + payload
  accepted **only** when `incomingData.length === msg.byteLength`, single
  frame — S-4 ✓ (see F-4 for the text sub-case).
- `modules/BinaryEvent.js` `readTextEvents`: pads by skipping
  `4 − (textLength % 4)` (no skip when already multiple of 4), and the
  vendored DataStream `seek` **clamps to `byteLength`** instead of throwing,
  so a buffer ending mid-pad still pushes the record it has read — S-6 ✓.
- `modules/WebSocket.js` `_authWithToken` + `vendor/Utils.js`
  `getLxResponseValue`: reply must be an `LL` envelope (`t.LL.value`) and
  the value is consumed as an object (`response.tokenRights`) — S-8's core
  [X] claim ✓ (see F-3 for the `validUntil` attribution).

Vector re-derivation — throwaway `python3` + stdlib `struct` only (no
repository code executed), all matched: every header hex string
(`<BBBBI`, incl. `hdr(0,0,14)=030000000e000000`, `hdr(0,1,9999)=030001000f270000`,
`hdr(2,1,24)=0302010018000000`, the two zero-length headers); `{"ok":"hello"}`
= 14 UTF-8 bytes; `<svg/>` = 6; PNG magic `89504e470d0a1a0a`; `0xff` invalid
UTF-8, latin-1 → `ÿ`; `hello!` = 6 vs `nLen 5`; the 24-byte value-table body
→ uuid `11223344-5566-7788-99aabbccddee0011`, `<d>@16 = 1.5`; daytimer body
80 bytes → rec1 (`00000000-2000-0000-2000000000000000`, default 0.5, count 1,
entry `(1, 480, 1320, 1, 1.0)`) kept, rec2 count `unpack('<i',…,76) = -1` →
one truncation diagnostic; weather `lastUpdate = 600000000` (0x23c34600),
signed count −1, `entries: []`; text-pad-short: 42-byte body, textLength 5,
text `b"hello"` all present, 1 of 3 pad bytes, full record `36+ceil4(5)=44`;
timebase `1440 → 24:00` (`1440//60:1440%60`), reverse `int(h)*60+int(m)` for
`00:00/08:00/23:59/24:00 → 0/480/1439/1440`, `-1`/`1441 → error` as specified.
Estimated bit = InfoFlags bit 0 (`protocol.md:85`) matches the vectors'
`info=01`. No duplicate case ids; no case removed.

Evidence-tag discipline:

- No new [O] tag anywhere in the diff; S-1's rules carry [D]/[X]/[P] only,
  and the pre-existing [O]s (split-body corpus, fw-17 no-text-bodies,
  case-sensitivity) are unchanged from `cdcfdce`.
- §3.1 text-in-`AWAIT_HEADER` retagged [O]→[P] **with** its reasoning
  (corpus logical form §1.2 tolerance, "not the wire rule") — matches the
  report and is the only "no header" sentence left.
- §3.2 binary-under-id-0 [P] decision states its reasoning (frame type
  meaningless under id 0, firmware behaviour unrecorded) and is pinned by
  the latin-1 vector — matches the report.
- §6.4 [I] retag names the helper `ll_value_shape` and is anchored to
  **LC-F.6-1**; I independently confirmed research 04 §2.8 does not list
  the bare-string shape, and `tests/corpus/ll-dialects/meta.json` is
  `"source": "synthetic"` with `"redaction": {"tool": "hand-built"}` (and
  an overstating `"evidence": "O"`, correctly routed to the testing lane) —
  the S-3 contradiction-resolution rests on that field and it is true.
- [R] capture claim re-verified by prefix-only recount in
  `~/github/loxone-mac/docs/pyloxone/live/20261018-transport-auth/`: 8
  `dev/`-prefixed echoes, 0 `jdev/`, all sent paths `jdev/` (see F-6 for
  the "every endpoint" wording).
- `LIVE-CHECKS.md` diff: **45 insertions / 0 deletions**, pure append,
  LC-F.6-1 the only new id (grep `LC-F.6` → the one heading at :1739),
  sitting directly above `## Settled` and ending with its own
  `- **Result:** open`; the test records only envelope shape + value type,
  no payload. Referenced ids LC-A.3-1, LC-A.3-2, LC-A.5-2, LC-A.3-3, F#9,
  F#10 all exist — no dangling references.
- S-1 hand-walk in the report is consistent with the rewritten §3.2 as it
  now reads: exact header id 0 → §3.1 bullet 1 (`nLen≠0`) → `AWAIT_BODY`;
  text frame → bullets 1–2 not applicable (exact header) → the id-0/1 text
  bullet completes `text_reply` with matching length → `AWAIT_HEADER`, zero
  diagnostics — verified rule-by-rule against the file, not the report.
- Cross-references §3.5, §10.5, §9.4, §5.6, §2.5 pointers all resolve;
  §7 and §6 openings no longer say text replies carry no header; the
  `daytimer.md:43` "bounded by 1440" bound the §9.4 cites exists verbatim.

## Non-vacuity / process notes

- Spec package: no code, no CHANGELOG entry required (docs-only), no new
  dependency. Commits are conventional (`docs(spec)`, `docs(live-checks)`,
  `docs(rework)`), human author, no trailers. Clean-room statement is
  credible: the only third-party material cited is short quoted English
  prose from the Loxone PDF and behaviour descriptions of JS files; no code
  body appears anywhere in the diff.
- Follow-ups the report correctly routes to other lanes (testing corpus
  `jdev/` tag; F.7 auth-shape consumption; F.8 fake header-0 +
  `announced empty`; F.10 §9.4 pointer) are in scope statements only —
  nothing was written outside this package's files.

MERGE-CANDIDATE
