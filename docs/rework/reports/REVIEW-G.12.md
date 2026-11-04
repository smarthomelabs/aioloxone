# REVIEW-G.12 — transport and test kit (WP-G.12)

Reviewer subagent review. Branch under review: `wp/G.12-transport-and-test-kit`
tip `bbc7114`, 10 commits off `main` `a14db66`. Review branch:
`review/G.12-findings`. Review-only: findings ranked with `file:line` and a
concrete fix; the orchestrator merges.

## Scope under review

Binding scope: `docs/rework/prompts/WP-G.12-transport-and-test-kit.md`.
Yardstick: `docs/spec/README.md` (P-1…P-6, V-1…V-6) and
`docs/spec/contract-pending.md` (CG-G10-1…-14 interim rules). Mirror-fidelity
references: merged `protocol.md`/`auth.md` (G.11 shipped), `structure.md` §3.4,
`transport.md` PRE-state on `main`.

## Verification table

All commands run in `.wt/review-G.12` with `--no-sync`; `uv.lock` restored
before every `git status`; `UV_FROZEN=1` on hooks. The report's numbers are
the claim; the right column is my measurement.

| Check | Report claims | I measured |
|---|---|---|
| File scope | four files + report only | 6 paths, 0 out-of-scope, 0 `contract.md` diff ✔ |
| LIVE-CHECKS.md | `56 ++, 0 --`, 3 dated notes, 79 open | `56/0`, 3 notes, 0 header/Result edits, 79 open / 80 total ✔ |
| transport.json | 104 unique ids, `check_token` absent, 19 nine-key rows | 104/104, `check_token`=0, 19 row cases = 9 keys ✔ |
| V-1/V-2 structural | 0 | 0 extra keys, 0 `error`-next-to-`given`, 0 prose error words, every source `[DORXIP]`-tagged ✔ |
| getcertificate | one "never requested" line | 1 line ✔ |
| Trailers `a14db66..HEAD` | empty | empty ✔ |
| Orphan check (README §2.3) | 21 / 21 | 21 named / 21 on disk, unmapped/absent/twice `[]` ✔ |
| Independent vector re-derivation | (report §5) | **57 cases / 10 families, 0 mismatches** ✔ |
| Nine-key spot-verify | 19 conform | ≥6 full answers vs §7.4 table text, all match ✔ |
| Membership sweep (my impl) | 0 dangling | 23 `§`-refs + 3 LC + 2 CG + 3 R4 + 1 F#, **0 dangling** ✔ |
| T-64 `dev/`-only echo | `dev/`-only; 1 synthetic `jdev/` | sole `jdev/` echo in synthetic `ll-dialects`, 0 in any recorded capture, outbound `jdev/`-only ✔ |
| [X] re-fetch (3 cites) | not read this round | all 3 + `send` single-in-flight **supported** at `8cba727`; 0 JS landed ✔ |
| Mirror fidelity vs merged spec | pointers interim | 8 distinct gate ids (26 references), all exact mirrors / CG-verbatim, 0 contract prose ✔ |
| knob/fault → pin map | none dangling | 0 dangling `kit-*`, 0 missing vector ids, `code-401` sole honest gap ✔ |
| `pytest -q` | 1856 passed | **1856 passed** ✔ |
| `prek run --all-files` | all Passed | all hooks **Passed** ✔ |
| `citations.py docs/spec --report-only` | 0 hits | **0 hits** ✔ |
| blocking gate (pinned `--prerewrite`) | exit 0 | **exit 0**, citations ran 0, sim/prerewrite skipped (docs-only) ✔ |
| merge-tree vs main + G.1 + G.3 | — | all **exit 0**, no conflict ✔ |
| `pytest tests/provenance --no-cov` | — | **150 passed** ✔ |
| `git status --short` | clean | clean ✔ |

## ① Scope + gates — PASS

Diff `a14db66..HEAD` touches exactly six paths: `docs/spec/transport.md`
(+372/−122), `docs/spec/testing.md` (+147/−46),
`docs/spec/vectors/transport.json` (+228/−113), `LIVE-CHECKS.md` (+56/−0),
the report `WP-G.12.md`, and this review file. Every named out-of-scope path
is **empty**: `docs/spec/README.md`, `contract-pending.md`, `protocol.md`,
`auth.md`, `structure.md`, `controls/*`, `RUN-R.3.md`, `src/`, `tests/`,
`CHANGELOG.md`, `docs/contract.md`, `docs/testing/` — **zero contract prose
landed**, no code touched.

- **LIVE-CHECKS.md** — `56 ++, 0 --`, three dated notes `2026-11-04,
  WP-G.12` under **LC-A.5-1**, **LC-A.5-2**, **LC-F.8-1**; no `###` entry
  header and no `Result:` line added or edited; `open` count unchanged at
  **79** (total `Result:` lines 80 on both `main` and the branch). The
  notes are append-only under existing entries and settle no hardware
  question. ✔
- **transport.json** — `python3 -m json.tool` clean; **104** cases, **104**
  unique ids, no dupes; every case carries `id`/`source`/`given`/`expect`;
  `error`-next-to-`given` = `set()`; `check_token` appears **0** times in
  the file; all **19** `close-*`/`code-*` cases carry **exactly** the nine
  §7.4 keys (set equality, no extras, no absences). ✔
- **getcertificate** in transport.md → one line only (§3.1: "answers a
  certificate *chain* and is never requested"). ✔
- **Trailers** `a14db66..HEAD` → none. ✔
- **Orphan check (README §2.3 one-liner)** → `files named in 2.1: 21`,
  `vectors on disk: 21`, `unmapped: []`, `named but absent: []`, `named
  twice: []`. `transport.json` pre-existing, no new vector file. ✔
- **Gates** (all `--no-sync`, lock restored before status):
  `uv run --no-sync pytest -q` → **1856 passed**; `prek run --all-files`
  (UV_FROZEN=1) → **all hooks Passed** incl. gitleaks, mypy --strict,
  provenance gate; `citations.py docs/spec --report-only` → **0 hits**.

## ② Independent vector re-derivation — PASS (0 mismatches)

Derivation ran in `$TMPDIR`, stdlib only (`json`, `ipaddress`,
`urllib.parse`), encoding **only the prose rules** of `transport.md`; no
expected value read from `src/`. **57 cases across 10 families, 0
mismatches.** Rules encoded and verified:

| Vector | Rule re-derived from prose | Result |
|---|---|---|
| `backoff-001…005` | `min(300, 1·2**n)` (§7.3): 1,8,256,300,300 | match |
| `jitter-001…002` | `[0.5d, 1.0d]` of the delay (§7.3): `[4,8]`, `[150,300]` | match |
| `escalate-001…003` | `consecutive≥5 AND now−first_failure≥300` on the **helper's own args** `{consecutive,first_failure,now}` (§7.5) | match |
| `dyndns-001…004` | host-only builder; dots+colons→dashes (`2001:db8::1`→`2001-db8--1`); `host:port` and bracketed input **rejected** `dyndns-host-form` (§2.4) | match |
| `redirect-001…002` | `apply_redirect_target` adopts final URL **verbatim**, strips path, **no rebuild** (§2.5/§2.6) | match |
| `tls-001…007` | `decide_tls(scheme,ssl,https_status)` 5+1 branch table (§2.3): no-choice = no scheme **AND** `ssl=None`; `warn` **true only** at no-choice+`httpsStatus 2`; `https://`+`ssl=False` → `url-choice`; port never an input | match |
| `tls-target-001…005` | `tls_dial_target`: https+IP→dyndns rebuild (IPv4/IPv6, adopted domain); hostname/plain pass-through; https+IP+**no serial** → `tls-target-no-serial` (§2.6) | match |
| `remote-001…013` | resolve (getip url / 307 Location / CloudDNS split-pair + `PortOpen*` flag + `DataCenter`) then `tls_dial_target`; refusal words `remote-status-<n>`, `remote-port-closed`, `tls-target-no-serial` (§2.6) | match (13/13) |
| `http-001…009` | §3.6 status→class map incl. `http-003` 423→`LoxoneUserDisabledError`, `http-007` 429→auth, `http-008` 477→`LoxoneTokenError`, `http-009` 500→connection, `http-006` HTML-404→`LoxoneUnsupportedError` | match |
| `initial-001…007` | `initial_tables_complete(acked,arrived,now,window)`: ack at 0, value(2)+text(3) strictly inside window; empty announcement counts; daytimer(4)/weather(7) **never gate**; no-ack → false | match |

Nine-key spot-verify ≥6 full answers read off the §7.4 table text —
`close-4003` (fatal/user-blocked/`LoxoneUserBlockedError`), `close-4006`
(user-disabled), `code-423` (LL 423 = same class+event as close 4006, T-31),
`code-477` (`password_login: true` = auth §4.7 one-login-this-pass),
`close-4004` (`reset_backoff: true`, the only such rows), `close-4007`
(`min_delay: 60`, `firmware-update`), `close-4999` (`unknown-close-code`),
`code-420/503/901`, `close-1000/1001/1006/1011/1009/1012/1013` — **all nine
keys match the table cells**. `warn` confirmed single-branch (only
`tls-002` is `warn:true`). The two LL-401 rows and the escalated-rejection
row are propagate/machine rows with no `close-*`/`code-*` vector — the
handed-on `code-401` gap (§9.1), consistent.

## ③ Mirror fidelity vs merged spec — PASS (no drift, no restating, interim-phrased)

Each rule is a **pointer to the merged owner**, phrased as interim/pending,
with no contract prose landed (`docs/contract.md` diff = 0). Both sides
quoted.

| transport.md rule | merged owner (quoted) | verdict |
|---|---|---|
| §4.2 envelope-less reply "resolves the **oldest outstanding command**", serialised end-to-end, HTML body via §6.5 recogniser **immediately** | `protocol.md` §6.7: "An envelope-less reply resolves the **oldest outstanding command** on the socket … serialised end-to-end — request out, reply in, next … an HTML error body resolves its outstanding command through the §6.5 recogniser rather than waiting for the command's timeout … The queue half of this sentence is **transport spec §4.2's**, mirrored there by WP-G.12" | **exact mirror** — G.11 explicitly names §4.2 as the mirror target |
| §3.1/§3.4 "text-file answer under identifier **0 or 1** … while a file request is outstanding a text body under 0 or 1 answers it … the framer stays identifier-faithful, only the outstanding request widens" [I], anchor **LC-F.8-1**, fake flip `file_identifier` | `protocol.md` §1.1 id-1 row: "That a file with **text** content … arrives under identifier 1 … rather than under identifier 0 … is **[I]** … The rule that closes the gap is §3.5's file-answer rule: while a file request is outstanding, a text body under identifier **0 or 1** completes it. Observation anchor: **LC-F.8-1**" | **exact mirror**, T-24 [D]→[I]+LC-F.8-1 retag honoured; not restated as a new rule |
| §7.4 LL **477** row: "the machine drops the stored token (never kills it) and runs `auth.md` §4.7's **one password login in this pass** … (*not* 'next pass')", `password_login: true` | `auth.md` §4.7 dead-token row: "a **second** `401` … or `477` | token dead | dropped, never killed | exactly one password login **in this pass**" | **exact**, T-29 "this pass" honoured |
| §3.1/§5.7 `keyexchange 401`: "fail the pass, no in-pass retry, connection class, counted against the public-key limit" (report §2 T-34) | `auth.md` §4.10 `keyexchange.401`: "fail the pass; no in-pass retry … count the pass against `PUBLIC_KEY_FAILURE_LIMIT` … `public-key-stale`, **connection class**" | **exact mirror** |
| 423 = `LoxoneUserDisabledError` on **every** carrier — §3.6 row 3 "same class as close 4006 and as LL 423 (auth §4.7/§8.4)", §7.4 `code-423` "same user fact as close 4006, one meaning per carrier, T-31" | `auth.md` §8.4 `user-disabled` row: "(close 4006, or LL `423` on a token command — **T-31**) | `LoxoneUserDisabledError` | `user-disabled` | fatal from either carrier; the mapping is identical on purpose"; §4.7 423 row "fatal … exactly like close 4006"; §4.10 `token-check.423` "exactly like close 4006" | **all three files agree** (auth §8.4/§4.7/§4.10 ↔ transport §3.6/§7.4) |
| §5.7 `token_rights: int \| None`, **undecoded**, [D v16 p.16-17, p.30], stored on acquire+refresh | CG-G10-9 interim: "`TokenData.token_rights: int \| None = None` … Raw, undecoded, never defaulted … stores the value on every path that issues a token — `acquire.200` and `refreshing.200`" | **exact** (CG-G10-9 verbatim) |
| §5.1 `command()` on `isSecured` → `LoxoneUnsupportedError(reason="secured-control")` **before** anything is written; §5.3 `secured_command` only path; `secured-queue-expiry` | CG-G10-4 interim rules 1/2/4: "`command(cmd)` for a control … raises `LoxoneUnsupportedError` with `reason="secured-control"` **before** anything is written to the socket … never falls back"; "age reaches `SECURED_COMMAND_TIMEOUT` … `LoxoneTimeoutError` (reason `secured-queue-expiry`)" | **exact** |
| §3.4 store seam `load() -> tuple[bytes, str] \| None` / `save(body, last_modified)`, one shape, load **before** the version-token request, raw bytes only | CG-G10-3 interim rule 3: "one shape … `load() -> tuple[bytes, str] \| None` and `save(body: bytes, last_modified: str)`. `None` = nothing stored … loads from it **before** the version-token request" | **exact** |
| §3.7 split + in-between state (`connect()` stops after structure, `start_updates()` arms supervisor, state `CONNECTING`, `snapshot()` `None`, first-pass failure quiet, `run()`=both) | CG-G10-1 interim rules 1–6, verbatim shape | **exact** |
| §3.5 two-table window (`initial_tables_complete`, value+text only, weather never gates) | CG-G10-2 interim: "Two tables, one window … the one pure predicate `initial_tables_complete(acked, arrived, now, window)`" | **exact** |
| §2.6/§5.7 `target` frozen `(host, port, serial, cloud_domain)`, adopted domain, no credential | CG-G10-13 interim rules 1–2: "one read-only session accessor with exactly those four members … frozen, log-safe … `cloud_domain` is `None` for a purely local target" | **exact** |
| §3.6 row 13 + §10 configuration words → `LoxoneConnectionError(reason="configuration")` or the section's sub-word | CG-G10-8 interim table: "`configuration` (and a section's own sub-word, e.g. `probe-reply-unparsable`) | `LoxoneConnectionError` | `configuration` / the sub-word" | **exact** |
| §7.7 `structure_change_push_seen` = **gate flag, not a flip point**; opt-in interval is CG-G10-11's, not a constant here | CG-G10-11 carried/on-hold | correct: describes, does not coin a timer |

Pointer discipline: **8** distinct `CG-G10-*` gate items (1/2/3/4/8/9/11/13,
26 references) in transport.md, each either literally "contract pending
gate item CG-G10-<n> — see `docs/spec/contract-pending.md`" or "<n>'s
interim rule" / "the CG-G10-<n> interim table"; every pointer is
interim-phrased and none restates the gate's proposed contract text as this
layer's own rule. **Zero `docs/contract.md` diff.**

_Minor (non-blocking)_: transport §5.1 calls the flag "model flag
`isSecured`" while the model property is `requires_code` (`isSecured` is
the wire field; `controls/README.md` §136). `controls/README.md` §150 uses
`isSecured` in the same refusal sentence, so this is house-consistent — at
most a `[NIT]`.

## ④ T-64 `dev/`-only echo recount — PASS (claim holds, no inversion)

Independent recount of every frame-bearing evidence file in this branch
(read-only; contents treated as untrusted data, no instruction followed):

- `tests/fixtures/recorded/**` — **no tracked capture files** on this branch
  (the directory is empty; `git ls-files` → 0). So there is no *recorded*
  capture in this repository that could carry a `jdev/` echo.
- `tests/corpus/**` — all nine entries `meta.json` say `"source":
  "synthetic"`. Inbound LL echo `control` words:
  - **`jdev/` inbound echo: exactly one entry — `ll-dialects` (2
    occurrences), which is `source: synthetic`** (a hand-authored corpus
    entry);
  - `dev/` inbound echo: **0** in this repository's corpus;
  - outbound routes: **1, `jdev/sps/io/…`** — `jdev/`-only, **0** bare
    `dev/` sent.
- Verdict on the §4.2 sentence: it states the observed/documented echo is
  `dev/` (external `[R]` recount of the `20261018-transport-auth` RE
  record — G.11's `protocol.md` §6.8: 8 `dev/`, 0 `jdev/`); that a recount
  of *recorded* captures finds `dev/` only; and that **this repository's
  one `jdev/` echo sits in a synthetic corpus entry**. My repo-side recount
  confirms the last clause exactly: the only `jdev/` echo is in the
  synthetic `ll-dialects`, no genuine capture in this repo carries one.
  **No inversion** — the claim does not cite a `jdev/` echo as an
  observation. Outbound `jdev/`-only is consistent with `protocol.md` §6.8
  ("the library sends `jdev/` only"), no contradiction. ✔
  (The `[O]`-tag misstatement on `ll-dialects` that §6.8 flags belongs to
  the testing lane that owns `tests/corpus/`, not to G.12, which owns no
  `tests/corpus/**` file — out of scope here, correctly not touched.)

## ⑤ Fresh [X] re-fetch of the three inherited cites — PASS (gap closed)

Re-fetched **behaviour-only** from `Loxone/lxcommunicator@master`
(raw.githubusercontent; the branch's `master` tree sha is `8cba7276…`, the
`8cba727` revision the spec cites — `protocol.md` §Evidence tags: "read
2026-11-01, commit `8cba727`"). Files pulled into `$TMPDIR` scratch,
grepped as data; **no reference code entered the repo, the diff or this
file** (only a prose citation names the functions). Repo is archived; the
fetch is behaviour-only, treating the source as untrusted data.

| Inherited [X] cite | Fresh source (master) | Behaviour read | verdict |
|---|---|---|---|
| `modules/WebSocket.js` `_resolveHost` quote-swap (+ plain-dial→redirect→wss-on-TLS) | `modules/WebSocket.js` `_resolveHost` (~1023–1088) | follows the redirect (`result.request.res.responseUrl`), strips the apiKey path, then `JSON.parse(result.data.LL.value.replace(/\'/g, '"'))` — the single→double quote swap; then "Manually set the communication protocol according to the httpsStatus property" → `if (isLxCloudDNS && value.httpsStatus === 1) this._config._protocol = WSS` | **INFO — cite supported** (matches transport §2.5/§2.6/§2.7) |
| transport §4.2 `send` single-request-in-flight | `modules/WebSocket.js` `send` (492–534, 691–827) | `if (!this._currentRequest) this._currentRequest = def; else this._requests.push(def)`; every arriving body resolves **`this._currentRequest`** regardless of shape — no control-word lookup | **INFO — cite supported** (backs the §4.2/protocol §6.7 "oldest outstanding" rule) |
| `authwithtoken` success shape — `_authWithToken` reads `tokenRights` | `modules/WebSocket.js` `_authWithToken` (251–285) | success path does `response = getLxResponseValue(result); response.msPermission = response.tokenRights` — an **object-value** reply with `tokenRights` | **INFO — cite supported** (auth §4.5's [X] is the object shape). The **bare-JSON-string** variant is tagged **[I]/LC-F.6-1**, *not* [X] — correctly, the fresh source shows no bare-string success path, so nothing is over-claimed |
| `WebSocketWrapper.js` 0-length-header resolution (protocol §2) | `vendor/WebSocketWrapper.js` `onmessage` (122–134) | on an 8-byte header, `else if (self.incomingData.length === 0 && eventType !== OUTOFSERVICE && eventType !== KEEPALIVE)` → "received header telling 0 bytes payload - resolve request with null!" | **INFO — cite supported** (protocol §2 "resolves a zero-length header at once"; keepalive/out-of-service excluded, consistent with the spec's per-identifier treatment) |

All three inherited [X] cites (plus the `send` single-in-flight cite the
queue mirror rests on) are **supported** by the fresh source at the cited
revision. The report's §8 statement that `lxcommunicator` was *not* read
this round and nothing new was claimed is honest and now independently
corroborated by me. No mismatch → **no PROBLEM**. No reference code
transcribed anywhere (`.js` files added by the branch: none).

## ⑥ Report-vs-artifact + merge surface — PASS

**Single ownership.** `git diff --name-only a14db66..HEAD` = exactly
`transport.md`, `testing.md`, `vectors/transport.json`, `LIVE-CHECKS.md`,
`WP-G.12.md`, `REVIEW-G.12.md`. G.1/G.3 siblings touch **none** of these.

**Report §2 dispositions → real hunks** (`git log --stat`): the nine
branch commits are section-scoped and every disposition's "Where" is
touched by the commit that names it — §2 (`48ce8be`), §3 (`9428861`),
§4-6 (`8886fa1`), §7 (`20ece78`), vectors (`2e5974e`), kit behaviours/
knobs/faults/pins (`e6ea57f`), LIVE-CHECKS notes (`4d2d71d`), close-code
faults (`1f8b5ec`), reason-word source list (`db2d659`). Spot checks that
the claim matches the artifact:
- T-32 "no document names the bits" **gone** from transport.md (it is
  G.11/auth.md's wording now) ✔;
- T-34 `getcertificate` → one "never requested" line ✔; the kit's
  `kit-bootstrap-routes` scenario asserts `getPublicKey` recorded and
  `getcertificate` **not** recorded ✔;
- T-37 `fetch_file` behind the named `file_fetch_url` helper, **[D + I]
  LC-F.12-5** (entry exists, LIVE-CHECKS.md:2420), 8 MiB `MAX_FETCH_BYTES`
  refused as `oversize-body`, plain never `enc` — no invented firmware
  fact ✔;
- §9.1 `code-401` gap **honest**: I confirmed there is no `code-401`
  vector and the two LL-401 rows + the escalated-rejection row are
  machine/propagate rows with no row-lookup `given` shape ✔.

**§6 knob/fault → pin mapping (my re-run).** Every `kit-*` id referenced
in testing.md §3/§4 exists in the §9.3 register (**0 dangling**); every
vector id the mapping cites (`initial-*`, `escalate-*`, `close-*`,
`code-*`, and the cross-family `stream-header-1-text-file`,
`stream-header-0-text-reply`, `stream-exact-header-2-empty-value-table`,
`stream-exact-header-3-empty-text-table` in `framing.json`,
`msg-text-file-produces-none` in `messages.json`) resolves on disk (**0
missing**, 739 vector ids scanned). The six new knobs and three new faults
all name an existing pin; **`code-401` is the only §7.4 row without a
`transport.json` case** — the handed-on gap, stated not papered over.

**Verification of the merge surface (all measured here, not from the
report):**

| Command | Result |
|---|---|
| `git rev-parse main` | `a14db66` (unchanged) |
| `git merge-tree --write-tree main wp/G.12-…` | exit 0, no conflict |
| `git merge-tree --write-tree wp/G.1-lane-isolation wp/G.12-…` | exit 0, no conflict |
| `git merge-tree --write-tree wp/G.3-protected-writes-and-hooks wp/G.12-…` | exit 0, no conflict |
| blocking gate `run_gate.sh --blocking --targets-file .r3-targets --prerewrite "$(cat docs/provenance/prerewrite-rev)"` | **exit 0**; citations ran 0 hits; similarity + prerewrite **skipped, flagged `-`** (docs-only, no Python target — correct, not a pass) |
| `pytest tests/provenance -q --no-cov` | **150 passed** (no `tests/spec*` exists; provenance suite is the spec-gate tests) |
| `git status --short` | clean |

**Evidence-tag note (T-73, `git grep`)**: transport §2.5 adoption is
`[I … F#11]`; §2.7 apiKey parse rule is `[R + X]`, field table `[R + O +
P]`; the 4003 "right after the handshake" claim is scoped to **4003
alone** in testing §2 (`[D v16 p.9 for 4003's timing, p.35 for the
4004–4008 meanings + P]`). The report §2 T-73 sentence says the apiKey
row's tag "matches §2.7's `[R + O + X]`" — the artifact tag is
`[R + X]`; a one-token description slip in the **report prose**, the spec
artifact itself is internally consistent (`[R + X]` = `[R + X]`). `[NIT]`.

## Findings (ranked)

**No `[CRITICAL]`. No `[PROBLEM]`.** The package is scope-clean, every
vector re-derives from the prose independently, every mirror-fidelity
pointer matches the merged owner verbatim with no contract prose landed,
the [X] cites hold against fresh source, the `dev/`-only claim is not
inverted by its own evidence, all gates are green, and the merge surface
is clean against `main` and both wave-2 siblings. What remains is a set of
non-blocking `[NIT]`/`[INFO]` notes; none of them makes the assessment
"request changes", and a reviewer must not merge-fix them (the orchestrator
merges).

1. `[NIT]` `docs/rework/reports/WP-G.12.md:55` (§2, T-73 row) — the report
   prose says the `apiKey` row's tag "now matches §2.7's `[R + O + X]`",
   but the artifact tag is `[R + X]` (`transport.md` §2.7 parse rule; the
   field table is `[R + O + P]`, `testing.md` §2 is `[R + X]`). The **spec
   artifact is internally consistent** (`[R + X]` = `[R + X]`); only the
   report's description of it is one token off. Fix: change the report
   sentence to `[R + X]`. (Claims-ledger text, not a shipped rule.)
2. `[NIT]` `docs/spec/transport.md:620` — §5.1 calls it "a control whose
   model flag `isSecured` is set"; per `controls/README.md` §136 the model
   property is `requires_code` and `isSecured` is the wire field.
   `controls/README.md` §150 uses `isSecured` in the same refusal sentence,
   so this is house-consistent; `CG-G10-4` interim rule 2 says
   `requires_code`. If touched, say "the `isSecured` control (model
   `requires_code`)". Non-blocking.
3. `[INFO]` §7.4 row count — the report §6/§4 says "§7.4 rows in
   transport.md: 20"; the §7.4 table has **17** rule rows and the vector
   file has **19** `close-*`/`code-*` cases (a code can share a row).
   Presentation only; every row/target mapping itself checks out (0
   dangling). No action.
4. `[INFO]` `code-401` has no `transport.json` case — confirmed honest.
   The two LL-401 rows and the escalated-credentials row are auth-machine /
   propagate rows whose decision needs an input (stored token vs password)
   the row-lookup `given` shape does not carry; they are pinned by
   `vectors/auth-machine.json` + the `ll_code_401` knob +
   `kit-401-quiet-retry`. The report §9.1 states this rather than papering
   over it — correct handling, not a defect.
5. `[INFO][PRE-EXISTING]` `tests/corpus/ll-dialects/meta.json` carries an
   `[O]` tag on its `jdev/` echo, which `protocol.md` §6.8 flags as a
   misstatement to be corrected by the testing lane that owns
   `tests/corpus/`. It is **not** a G.12 file and correctly not touched
   here; recorded only so the owner's testing lane does not lose it.

Overall assessment: **approve**.

## Verdict

**MERGE-CANDIDATE.**

WP-G.12 is a spec-only change confined to its four owned files plus the
report; nothing out of scope moved and no contract prose landed. I
re-derived 57 vectors across 10 families from the prose with a stdlib
script in `$TMPDIR` and got **0 mismatches**, spot-verified ≥6 full
nine-key answers against the §7.4 table text, ran my own membership sweep
(**0 dangling**), and recounted `tests/**` for the T-64 echo claim — the
single `jdev/` echo is in the synthetic `ll-dialects` entry, so the §4.2
claim does not invert its own evidence. Every mirror-fidelity rule is a
pointer that matches its merged owner verbatim (protocol §6.7/§3.5/§6.8,
auth §4.7/§4.10/§8.4, CG-G10-1/-2/-3/-4/-8/-9/-13) and is interim-phrased.
The three inherited `[X]` cites were re-fetched behaviour-only at the cited
`8cba727` and all **supported**, with no reference code landed. LIVE-CHECKS
is append-only (3 dated notes, 79 open unchanged). All gates green
(`pytest` 1856, `prek` all Passed, citations 0, blocking gate exit 0) and
the merge-tree sims against `main` and both in-flight siblings (G.1, G.3)
are conflict-free. The five open items are `[NIT]`/`[INFO]` only.

Merge in the existing `.wt/main` worktree after confirming it is clean
(`git -C …/.wt/main status --short` empty). The report-prose `[R + O + X]`
→ `[R + X]` fix (finding 1) may be folded in by the human at merge or left
as a follow-up — it does not gate the merge.
