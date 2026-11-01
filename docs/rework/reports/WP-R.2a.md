# WP-R.2a report — behaviour specification: protocol and auth

Spec team · branch `wp/R.2a-protocol-auth-spec` · base `main` at
`abf0853` (R.1 merged at `5909b56`, verified against `git log`).
Worktree: `.wt/R.2a` inside the repository — the prompt's
`~/github/wt/...` path is unusable here because `opencode.json` denies
file writes outside the checkout (orchestrator instruction 1).
No `CHANGELOG.md` entry (three concurrent R.2 runs, per the run file).

## Deliverables

- `docs/spec/protocol.md` — push stream, 8-byte header, frame forms,
  concatenation/replacement, tables, LL dialects, keepalive, timebase.
- `docs/spec/auth.md` — key exchange, hashing, token lifecycle, salts,
  secured commands, encryption, close codes, auth deadline, F#8.
- `docs/spec/vectors/{framing,tables,ll,timebase,crypto,auth-commands}.json`
  — 77 cases, convention per the run file, JSON primitives only.
- `LIVE-CHECKS.md`: three appended entries `LC-R.2a-1..3`.

## Rule counts per tag

Tag occurrences across the two specs (counted by grepping each tag
marker; each file's legend table contributes one occurrence per tag, so
the net rule/case counts are one lower per tag per file):

| tag | protocol.md | auth.md |
|---|---|---|
| [D] | 37 | 53 |
| [O] | 16 | 11 |
| [R] | 1 (legend only) | 1 |
| [X] | 3 | 6 |
| [I] | 7 | 6 |
| [P] (policy of this library) | 27 | 39 |

The `[P]` row exists because WP-R §5.1 wants fork quirks replaced by
*stated intent*: robustness stances (drop-and-resync, overrun-raises,
truncate-don't-raise, never-kill) are written as decisions of this
library, each justified by a page or a safety rationale, so they no
longer masquerade as hardware facts.

## Old-code-only rules and their disposition

Every rule whose only traceable source was the earlier implementation
(one or two steps of grep away — the spec text itself contains no
citations of it):

| # | rule as inherited | disposition |
|---|---|---|
| 1 | encrypted-command replies carry a `salt/<hex>/` envelope in `control`; `fenc` value is plain base64 | kept as **[I]** behind `command_word_of_control` (must tolerate both shapes) + **LC-R.2a-1** |
| 2 | legacy `refreshtoken/{hash}/{user}/` trailing slash | kept as **[I]** behind its single builder + **LC-R.2a-2** (needs pre-10.2 volunteer) |
| 3 | key-exchange line encrypted with a fixed AES key `"keyExchange"` | **dropped as a rule** — v16 p. 9 step 7 and the web client's own start path both send it plain; the plain form is spec'd [D+X], the residual doubt gets **LC-R.2a-3**; the merged protocol note that claimed the fixed key is contradicted by the page it cited (auth spec §2.4 says so) |
| 4 | estimated flag on info-bit 7 | **dropped** — v16 p. 20 says 1st bit; spec follows the page, residual observation stays on **LC-A.3-1** |
| 5 | single-byte frames decoded latin-1 | split: existence of odd small frames is [O] (public upstream issue #517 class); the latin-1 fallback is restated as a **[P]** lossless-by-construction client choice, no hardware claim left |
| 6 | salt rotation after 100 commands | the count becomes **[P]** policy (tunable, may be 0); the hourly bound is [X] |
| 7 | body-overrun trims vs raises; text mid-body; exact-header replacement; truncated tables | rewritten as explicit **[P]** policies (protocol spec §§3.2, 5.6), not folklore |
| 8 | `checktoken` before `authwithtoken` on start | commands [D]; *the client sequence* stays **[I]** on the existing **LC-A.4-2** |
| 9 | 5 s auth deadline | **[I]** knob on existing **LC-A.5-1** (v16 p. 9 gives only "the first few seconds") |
| 10 | `killtoken` raw-token form | open **F#12**, one builder named |
| 11 | 477 treated as dead token | **[X]** + existing **LC-A.2-1** |
| 12 | permission 4, fresh client UUID, never-kill-on-connection-failure | **[P]** owner decisions (contract v1 / WP-R decision list), not protocol claims |

No rule was silently dropped; #3 and #4 were dropped *as rules* and
recorded as doubts/deviations.

## Open [I] rules and their live-check ids

`LC-R.2a-1` (reply envelope), `LC-R.2a-2` (pre-10.2 refresh form),
`LC-R.2a-3` (plain keyexchange acceptance on fw 17), plus inherited:
`LC-A.3-1` (estimated bit observation), `LC-A.3-2` (daytimer on fw 17),
`LC-A.3-3` (weather entry epoch — vector pins the *belief* only),
`LC-A.4-1` (permission-4 lifetime, refresh cadence, reply padding),
`LC-A.4-2` (checktoken sequence), `LC-A.2-1` (477), `LC-A.5-1` (auth
deadline seconds), `F#8` (credential encoding), `F#12` (kill form),
`F#9`/`F#10` (framing long-run, idle-drop watchdog).

## Vector inventory — how each group was computed

All computation ran as throwaway shell commands: Python 3 stdlib
(`struct`, `hashlib`, `hmac`, `base64`, `datetime`, `urllib.parse`) and
system `openssl` (LibreSSL-fronted OpenSSL 3.x). **Nothing was computed
in, or next to, any earlier project's environment**; the Loxone PDF was
re-read with `pypdf` from a cache-tools venv purely to *read* the
document (no value derivation there).

| file | cases | derivation |
|---|---|---|
| `framing.json` | 18 | headers/tables assembled with `struct.pack("<BBBBI",3,id,info,0,len)`; expected values follow v16 p. 19-20 layouts |
| `tables.json` | 9 | records packed with `struct.pack` per v16 p. 21-23; uuid printouts via the p. 23 format string; truncation cases by byte-count arithmetic |
| `ll.json` | 9 | dialect shapes restated from the fw-17 record + corpus entry (shapes only); no derivation needed |
| `timebase.json` | 11 | `datetime(2009,1,1,UTC) + timedelta(seconds=N)` both directions |
| `crypto.json` | 12 | see below, every value reproduced twice |
| `auth-commands.json` | 18 | slot grammar from v16 pages as cited per case; hash slots are non-secret placeholders (guard + rule 2 — digests are KAT'd in `crypto.json`) |

### Crypto derivations and the two-tool spot checks

Key material is printable ASCII by design so openssl can re-derive each
case independently (`30313233…66` = `"0123456789abcdef"`, etc.).

```
python3  hashlib.sha1(b"test-password:4f3a").hexdigest().upper()
openssl  printf 'test-password:4f3a' | openssl dgst -sha1 | awk '{print toupper($2)}'
         -> ADA6B4E2EF3634208652B3FCF6C63E110277BA55            (match)
python3  hashlib.sha256(...)   == openssl dgst -sha256 upper    (match)
         -> 0E0D8092198CC9935DABE0773BA12B188086F046E8DC3B2C9CAE0E6EEA905987
python3  hmac.new(bytes.fromhex(K), msg, hashlib.sha1).hexdigest()
openssl  echo -n "$msg" | openssl dgst -sha1 -hmac "0123456789abcdef"
         -> cc955b0e038858f9d2716c1f5163a49a4b4e6c99            (match)
python3  hmac.new(K32bytes, msg256, hashlib.sha256).hexdigest()
openssl  echo -n "$msg256" | openssl dgst -sha256 -hmac "0123456789abcdef0123456789ABCDEF"
         -> c72a846dff44749de4a8eb2879364866e17aa080fae8b1f78f52ea3e302197df (match)
AES      printf 'salt/4f3a/jdev/sps/io/AI1/on\0\0\0\0' | openssl enc -aes-256-cbc \
           -K 3031...4645 -iv 4142...3739 -nopad | base64
         -> +o7yNmz7L2jkZooiaDndlXmPZ2rH8PsPk+fVtR/U2YU=
         round trip: openssl enc -d -nopad on the raw ciphertext returned
         the exact 32-byte padded plaintext (xxd-verified).
AES primitive validated against FIPS-197 AES-256 ECB KAT with the same
openssl build: key 603deb10...dff4, plaintext 6bc1bee2...172a ->
f3eed1bdb5d2a03c064b5a7e3db181f8 (exact match).
32-byte full-block case: same openssl enc -nopad pipeline ->
fa8ef2366cfb2f68e4668a226839dd95442db7e935a3382dd94accf73d3b8990.
percent-encode: urllib.parse.quote(s, safe="") (matches the escaping
the web client applies with encodeURIComponent on the same alphabet).
```

Four hash-family values reproduced across the two tools (≥ the three
required); both AES vectors verified by an openssl decrypt round trip
plus the FIPS-197 primitive check.

## Clean-room verification

```
uv run python scripts/provenance/citations.py docs/spec   -> 0 hits
grep -rniE 'pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b' docs/spec -> empty
grep -rniE 'fork|dehli|custom_components' docs/spec       -> empty (substring, stricter)
python3 -m json.tool on each vectors/*.json               -> all parse
```

The run file's `python3 -m json.tool --quiet docs/spec/vectors/*.json`
is not a valid invocation of this stdlib tool (no `--quiet`, one input
file); each file was parsed with `python3 -m json.tool <file>` instead,
plus `check json` in prek (Passed).

Full repository gates, all green on the branch:
`uv run ruff check .` · `uv run ruff format --check .` · `uv run mypy` ·
`uv run pytest -q` (1774 passed) · `uv run python scripts/check_coverage.py`
(43 modules > 95 %) · `uv run prek run --all-files` (all hooks Passed,
gitleaks included). The known tracked-`__pycache__` artifact appeared
and was restored with `git checkout -- scripts/__pycache__`, uncommitted.

## Notes on inputs

- Loxone *Communicating with the Miniserver* v16.0 PDF re-read in full
  for every cited page (8–9, 14–15, 18–23, 25–27, 29–35); the v17 PDF
  remains unavailable (CDN 403 history — LC-A.3-1 carries it).
- `loxone/lxcommunicator` read from GitHub (`master`, tree
  `8cba7276b2bc136eb80805298d3ca06358f80956`):
  `vendor/CryptoAdapter.js`, `modules/WebSocket.js`,
  `modules/TokenHandler.js`, `modules/BinaryEvent.js`,
  `vendor/Commands.js` — behaviour cited as [X], nothing transcribed.
- The three RE notes forbidden by WP-R §3 were not read for citation;
  their content was not needed (the one [R] rule cites a permitted note).
- The edit-time secret guard rejected digest-shaped strings in command
  paths (`.../getjwt/<64 hex>`); rather than loosen anything, the
  command vectors use non-secret placeholder slots and `crypto.json`
  carries the KAT digests. A consumer chains crypto → auth-commands.
- Corpus contents were read for shapes only; no recorded content is
  reproduced under `docs/spec/`.

## What R.3 needs first

1. Implement `protocol/framing + tables + ll + timebase` from
   `docs/spec/protocol.md` + `vectors/{framing,tables,ll,timebase}.json`
   — the vectors are directly executable as test data; the §10.5
   duplication list is the generate-or-pin checklist for this layer.
2. Then the auth/crypto module from `docs/spec/auth.md` +
   `vectors/{crypto,auth-commands}.json`; the shared auth-command-word
   constant must be one object used by both the LL parser and the
   machine (stated twice today).
3. The property tests and the ≥ 5,000-state decode benchmark (§
   Improvements of both specs) belong to the same runs.
4. Before R.3 hardens anything inferred, re-read the `LC-R.2a-*` and
   inherited `LC-A.*`/`F#*` rows: each names the one helper to flip.
   The key-exchange form (LC-R.2a-3) is the cheapest observation and
   gates the whole start sequence.

## Commits on the branch

- `e767c2c` docs(spec): protocol and auth behaviour specification for R.3
  (`docs/spec/` + `LIVE-CHECKS.md` appends)
- the commit adding this report follows it (`git log -1` when reviewing)
