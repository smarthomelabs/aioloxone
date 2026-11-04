# WP-G.12 — Transport and test-kit spec corrections

Date: 2026-11-04 · Branch: `wp/G.12-transport-and-test-kit` off `main`
(`a14db66`) · Reviewer handoff only — nothing merged, nothing pushed.
Findings reference `docs/rework/reports/REVIEW-2026-11-03-lib-spec.md`.
Files written: `docs/spec/transport.md`, `docs/spec/testing.md`,
`docs/spec/vectors/transport.json`, dated notes under three existing
`LIVE-CHECKS.md` entries, and this report. `docs/contract.md`,
`docs/spec/README.md`, `docs/spec/contract-pending.md`, `protocol.md`,
`auth.md`, `structure.md` and the controls family were **not** touched:
cited only. No code file was read or written, and no expected value was
taken from `src/`.

## 1. Gate items this package mirrors — nothing invented here

Every rule below is interim until the owner rules on the named item; the
pointer is printed in the spec text at the rule itself, in the agreed
`CG-G10-<n> — see docs/spec/contract-pending.md` form.

| Gate item | What this package wrote | Where |
|---|---|---|
| **CG-G10-1** (lifecycle: who starts the supervisor; **meaning change**) | `connect()` stops after the structure; `start_updates()` sends `enablebinstatusupdate` **and** arms the reconnection loop; `run()` is exactly the two in order. The spec follows the interim rule and says plainly that a consumer written to today's contract sentence never reaches `CONNECTED`; the third name on the pre-socket refusals (`LoxoneUnsupportedError`) is named as part of CG-G10-1's proposed text, and no lane invents a subclass to dodge it | `transport.md` §3.7, §7.1, §3.6 |
| **CG-G10-2** (initial tables; **meaning change**) | the pass completes on **value + text in one window**, never on weather; the contract's ordering guarantee still enumerates four tables and the spec says so instead of paraphrasing it | `transport.md` §3.5 |
| **CG-G10-3** (structure store seam) | `load() -> tuple[bytes, str] \| None` / `save(body, last_modified)`, one shape, called before the version-token request, raw bytes only | `transport.md` §3.4 |
| **CG-G10-4** (secured write) | `command()` refuses an `isSecured` control with `LoxoneUnsupportedError(reason="secured-control")` before anything is sent; `secured_command(cmd, code)` is the only secured write; queue expiry word `secured-queue-expiry` | `transport.md` §5.1/§5.3; vector `secured-002` |
| **CG-G10-7** (Remote Connect codes) | each Remote Connect status keeps its own reason word (`remote-status-<n>`), no invented contract table is cited for them | `transport.md` §2.6; vectors `remote-*` |
| **CG-G10-8** (configuration refusals) | the configuration words of §2.1/§2.3/§2.6/§2.7 raise a connection-class error carrying the section's own sub-word, before any auth traffic | `transport.md` §3.6 row 13 |
| **CG-G10-9** (`tokenRights`) | `token_rights: int \| None`, carried **undecoded**, cited [D v16 p. 16-17, p. 30]; the old "no document names the bits" sentence is gone | `transport.md` §5.7 |
| **CG-G10-11** (opt-in marker interval) | `structure_change_push_seen` is described as a **gate flag**, not a flip point; the opt-in poll interval is the gate item's, not a constant this layer sets | `transport.md` §7.7, §10 |
| **CG-G10-13** (session accessor) | the adopted triple and cloud domain are exposed as the pending `target` accessor, described as contract, never as a present API | `transport.md` §2.6, §5.7 |

## 2. Finding dispositions

| Finding | Disposition | Where |
|---|---|---|
| **T-7** TLS target dialled at a bare IP with no serial | **fixed** — rebuild placement separated: `apply_redirect_target` adopts the redirect target **verbatim** and never rebuilds; the new step `tls_dial_target(scheme, host, port, serial, cloud_domain)` is the single serial reader, placed after adoption/resolution. `remote-002` now carries a serial and expects the dashed hostname; `remote-013` and `tls-target-001…005` pin the plain pass-through, the rebuild and the `tls-target-no-serial` refusal | `transport.md` §2.5/§2.6; vectors `remote-*`, `tls-target-*` |
| **T-8** `connect()`/`start_updates()` vs the contract | **fixed as interim under CG-G10-1** — §3.7 states the split, who starts the supervisor, and that the difference is a meaning change, not an addition | `transport.md` §3.7 |
| **T-10** no readable structure in the connect→start window; seam shape | **fixed** — `session.structure` readable when `connect()` returns; store seam one shape (bytes + marker), CG-G10-3 pointer printed | `transport.md` §3.4, §3.7 |
| **T-12** three stories for a secured write | **fixed (transport side)** — `command()` never rides `ios` and refuses before sending; `secured_command` is the only secured write; the kit now says which refusal is ever under test | `transport.md` §5.1/§5.3; `testing.md` §2 |
| **T-13** refusal words map to no class | **fixed (transport side)** — §3.6 row 13 maps every configuration word of this layer to the CG-G10-8 interim class and says the refusal precedes auth | `transport.md` §3.6 |
| **T-24** "text files arrive under identifier 1 [D]" overclaim | **fixed** — retagged [I] with **LC-F.8-1**; the rule is protocol §3.5's widen-the-outstanding-request rule (identifier 0 **or** 1) mirrored in §3.4, and the fake's single flip is `file_identifier` | `transport.md` §3.1/§3.4; `testing.md` §2/§3 |
| **T-25** envelope-less replies cannot be routed by control word | **fixed (mirror)** — §4.2 mirrors G.11's rule: an envelope-less reply resolves the **oldest outstanding command**, and the HTML-404 and bare-string cases no longer wait for a word that never arrives | `transport.md` §4.2 |
| **T-29** 477 "next pass" vs "this pass"; "token check first" | **fixed** — §7.4's 477 row runs `auth.md` §4.7's **one password login in this pass**; §7.4 carries **no `check_token` column** (removed, with the reason printed: the next pass runs `authwithtoken`, never a pre-auth `checktoken`); the vector key `password_login_next` became `password_login` | `transport.md` §7.4; `vectors/transport.json` note |
| **T-32** `tokenRights` type and storage | **fixed** — `int \| None`, undecoded, [D v16 p. 16-17, p. 30], stored on acquire and refresh, CG-G10-9 cited | `transport.md` §5.7 |
| **T-34** `getcertificate` still offered; `keyexchange.401` class | **fixed** — the only mention of `getcertificate` is the sentence that it answers a chain and is **never requested** (`grep -n getcertificate docs/spec/transport.md` → 1 line); `keyexchange 401` is auth §4.10's row: fail the pass, no in-pass retry, connection class, counted against the public-key limit | `transport.md` §3.1, §5.7; `testing.md` §2/§3 |
| **T-35** TLS decision had three possible owners | **fixed** — `decide_tls(scheme, ssl, https_status)`: a typed scheme or a caller-built context **is** the choice; "no choice" has exactly one spelling (scheme-less host **and** `ssl=None`), and only then does the probe decide; the contradiction (`https://` + `ssl=False`) refuses as `url-choice`; `warn` is true **only** in the no-choice branch at `httpsStatus 2`; the port is never an input | `transport.md` §2.3; vectors `tls-001…007` |
| **T-36** §7.2 ended `run()` on any credential rejection | **fixed** — §7.2 now reads "a credentials rejection during password login **that §7.5's escalation predicate has escalated**", and §7.4 has that row explicitly | `transport.md` §7.2, §7.4 |
| **T-37** `fetch_file` auth unspecified | **fixed** — two GETs on the injected session: plain `jdev/sys/getkey`, then `{path}?autht={tokenHash}&user={user}` with `tokenHash = HMAC-hashAlg(key, token)` under the **persisted** `TokenData.hashAlg`; a fresh key per fetch; **plain, never `enc`** [D v16 p. 26 + auth §7.6's file exclusion]; `MAX_FETCH_BYTES` = 8 MiB, refused before the parser, reason `oversize-body`; the URL is unloggable as a whole; whether every generation serves these routes that way is **[D + I] LC-F.12-5** behind the named helper `file_fetch_url` | `transport.md` §5.7 |
| **T-38** row schema vs vector keys; matching mode undefined | **fixed** — one schema of exactly nine keys, used verbatim in the table and in every `close-*`/`code-*` case, with the exact-matching sentence printed (§7.4) | `transport.md` §7.4; `vectors/transport.json` |
| **T-39** faults not one-for-one; call style; missing fake behaviours | **fixed** — §4.2 is a mapping table (each fault names its §7.4 row or the section that owns it), one call style `inject(Fault.CLOSE_CODE, code=…)`, new members `OVERSIZED_FRAME`, `LL_CODE_423`, `HTTP_STATUS`; §2 gained the one-time key, the two key endpoints, the HTTP `autht` gate, LC-A.5-1 items 5/6 and the 401 triggers; the 401 family is a **knob**, with the reason stated | `testing.md` §2/§3/§4 |
| **T-40** HTTP 423/429/477/500 unmapped or contradictory; contract's two names | **fixed** — §3.6 is one row per status (13 rows) with the subclassing sentence; 423 → `LoxoneUserDisabledError` on **every** carrier, 429 → `LoxoneAuthError`, HTTP 477 → `LoxoneTokenError`, HTTP 500 → `LoxoneConnectionError` | `transport.md` §3.6 |
| **T-5** (testing half) "`docs/testing/fake-miniserver.md` must stay in sync" | **fixed** — §10 now says that document is non-normative history and **nothing syncs it**, pointing at `docs/spec/README.md` P-3 as the single precedence statement | `testing.md` §10 |
| **T-64** "both echo spellings occur" | **fixed** — §4.2 states the spellings once: the documented **and observed** echo is `dev/` (a recount of the recorded captures finds `dev/` only; this repository's single `jdev/` echo is a hand-authored synthetic corpus entry, not an observation), routing never depends on the spelling, and outbound the library sends `jdev/` only | `transport.md` §4.2 |
| **T-72** vector-level defects | **fixed** — `tls-003/004` rebuilt on the named inputs (no undefined `https_status: 0`, the `warn` branch is the one that can produce it), `escalate-*` pass the helper's own arguments `{consecutive, first_failure, now}`, `redirect-001` no longer expects a rebuild, `dyndns-002/004` wording is the host-not-host:port rule, `remote-001` is https for the HTTPS flags, `remote-003` retagged [D], the bracket wording belongs to the resolve-split | `vectors/transport.json` |
| **T-73** tag errors, incl. "4003–4008 close right after the handshake [D]" | **fixed** — 4003 alone keeps the right-after-handshake claim [D v16 p. 9]; 4004–4008 are meanings [D v16 p. 35] and the **moment** is the fault's, [P]; §2.5's adoption is [I] F#11; the `apiKey` row's tag now matches §2.7's `[R + O + X]` | `transport.md` §2.5; `testing.md` §2 |
| **T-74** `push_text` ownership/icon; `anonymise_official` | **fixed** — §5.2 owns the behaviour **and** the spelling `push_text(uuid, text, *, icon_uuid=DEFAULT_ICON_UUID)`; `anonymise_official` joins the forbidden names with the redaction reason (one rule set, `redaction.py` / SR-7.6) | `testing.md` §5.2, §8.4, §1.3 |
| **T-75** diagram edges, the between-phases state, `reason` words | **fixed (transport half)** — §3.7 states the in-between state (structure readable, nothing delivered to a subscriber, nothing reconnecting) and how a first-pass failure ends; §10 now lists the **closed set of event reason words** (§7.4's `reason` column + §2.6's Remote words + §3.6 row 13's configuration sub-words + `oversize-body`), so a reason word has a source list and a consumer matching any other word matches nothing | `transport.md` §3.7, §10 |
| **T-76** `structure_change_push_seen` mis-described; four constants homeless | **fixed** — described as a gate flag; the tuning list now names `INITIAL_TABLES_WINDOW`, the frame-size bound, `MAX_FETCH_BYTES` and the HTTP retry triple alongside the back-off constants | `transport.md` §6.4, §7.7 |

## 3. §3.6 — the HTTP-side map, as it now stands

One row per status, one place where this layer names a class for an HTTP
reply. Meanings [D v16 p. 9, 34] unless tagged; classes are contract v1
names [P].

| # | Signal | Raised |
|---|---|---|
| 1 | `401` | `LoxoneInvalidCredentialsError` |
| 2 | `403` | `LoxoneAuthError` |
| 3 | `423` | `LoxoneUserDisabledError` — same class as close 4006 and LL 423 |
| 4 | `429` | `LoxoneAuthError` (carries the code) |
| 5 | `477` | `LoxoneTokenError` |
| 6 | `500` | `LoxoneConnectionError` (retryable; the `ios` `Code 500` is auth §6.2, not HTTP) |
| 7 | `503` | `LoxoneOutOfServiceError` |
| 8 | `901` | `LoxoneSlotsExhaustedError` |
| 9 | transport failure / timeout | `LoxoneConnectionError` / `LoxoneTimeoutError` |
| 10 | HTML 404 page | `LoxoneUnsupportedError` (pre-socket, carries `reason`) |
| 11 | firmware below the floor | `LoxoneUnsupportedError` (carries the firmware string) |
| 12 | `POST` | never sent; firmware answers `501` [O R4 §2.1] |
| 13 | configuration refusals (`url-scheme`, `url-host`, `url-choice`, `probe-reply-unparsable`, `remote-status-<n>`, `remote-port-closed`, `tls-target-no-serial`) | `LoxoneConnectionError`, `reason="configuration"` — CG-G10-8 interim |

Subclassing sentence (the point T-40 asked for): the shipped hierarchy
puts the credential names under `LoxoneAuthError` and the
timeout/out-of-service/slots/protocol names under
`LoxoneConnectionError`, so the contract's two-name promise stays
literally true when a subclass carries the reason word; the only third
name is `LoxoneUnsupportedError` on the two pre-socket refusals, and
widening the contract sentence to name it is part of CG-G10-1.

## 4. §7.4 — one row schema, exactly matched

Nine keys, in this order, on every row and on every `close-*`/`code-*`
case, `null` where a column does nothing:

`{retry, fatal, min_delay, reset_backoff, password_login, event, reason, error, log_level}`

* `min_delay` is a floor in seconds applied **before** the caller's
  jitter; `0` means the plain §7.3 schedule governs; `null` only on rows
  that never schedule a pass (fatal and propagate rows).
* `reset_backoff: true` means the attempt counter returns to 0 —
  **close 4004/4005 only**, and the prose there says why: the outage is
  over, not "no wait".
* `password_login: true` means `auth.md` §4.7's **one password login in
  the current pass**, never a later one.
* Matching is exact: all nine keys are compared, absent is a failure.
* `check_token` is gone (T-29), with the reason printed next to the
  table so nobody reintroduces it.
* Added rows: LL `423` (user disabled, same class/event as close 4006),
  close 1000/1001/1011 spelled out, close 1009, close 1012/1013, the two
  LL 401 rows and the escalated-rejection row.

## 5. Vectors — what changed, and how every value was derived

`docs/spec/vectors/transport.json`: **104 cases** (88 before), 16 added,
**0 removed**, 29 with a changed `given`/`expect`, 15 with a citation
re-point. 44 unchanged cases were reused **byte-verbatim** from the
merged file so the diff shows only real changes
(`228 insertions, 113 deletions`). Families: `url=12, tls=7,
tls-target=5, dyndns=4, redirect=2, remote=13, probe=6, initial=7,
http=9, backoff=5, jitter=2, escalate=3, close=14, code=5, watchdog=2,
keepalive=2, verify=4, secured=2`.

Derivation, recorded. One stdlib-only script
(`python3`, modules `json`, `re`, `ipaddress`, `urllib.parse`; scratch
directory, nothing written outside the four files) computed every value
from the prose rules; **no expected value was read from `src/`**. The
rules it encoded, in words:

* back-off: `min(300, 1 * 2**n)` → `[1, 2, 4, 8, 16, 32, 64, 128, 256,
  300, 300, 300]` for n=0..11 (§7.3), recorded with the one-liner in the
  file's note.
* jitter: `[0.5*d, 1.0*d]` of the unscaled delay (§7.3).
* escalation: `consecutive >= 5 and now - first_failure >= 300` — the
  helper's own arguments (T-72).
* dyndns host: `f"{ip-dashes}.{serial}.{cloud_domain}"`, IPv6 colons
  also become dashes, documentation ranges only (RFC 5737 / RFC 3849),
  default domain `loxonecloud.com`.
* `apply_redirect_target`: `urllib.parse` split, path dropped, **no
  rebuild** (T-7).
* `tls_dial_target`: if `scheme == https` and the host is an IP literal
  → rebuild from `(ip, serial, cloud_domain)`, refuse
  `tls-target-no-serial` when the serial is absent; hostnames and plain
  dials pass through unchanged.
* `decide_tls`: five input combinations plus the contradiction, exactly
  the §2.3 branch table; `warn` reachable in one branch only.
* `parse_probe`: single→double quote normalisation of unescaped quotes,
  then JSON; absent fields `null`; unparsable → `probe-reply-unparsable`.
* `initial_tables_complete`: `acked` and both identifiers 2 and 3
  arrived strictly inside the window (arrival times measured after the
  ack, which sits at 0 — the convention that makes "tables before the
  ack never count" expressible).
* §3.6 map: status → class, straight from the table above, plus the
  HTML-404 carrier case.
* §7.4 rows: the nine keys read off the table, all nine present.

New cases and what each proves: `tls-006` (a caller-built TLS context
with no probe information → TLS on, `warn` false — the context is the
choice, the absence of `httpsStatus` never adds a warning), `tls-007`
(the contradiction `https://` + `ssl=False` → the `url-choice` refusal,
not a silent downgrade), `tls-target-001…005`
(hostname pass-through, plain pass-through, IPv4 rebuild with serial,
IPv6 rebuild, **no-serial refusal**), `remote-013` (a TLS Remote Connect
target at a bare IP with no serial → `tls-target-no-serial`),
`http-007` (429 → the **auth** family, not a network fact), `http-008`
(477 → `LoxoneTokenError`, which the contract lists and the old map left
unmapped), `http-009` (500 → `LoxoneConnectionError`, retryable), and
`close-1000/1001/1011` plus `code-423/code-901` (the rows §7.4 gained,
pinned with full nine-key answers). Among the **changed** cases,
`http-003` moved 423 from `LoxoneAuthError` to
`LoxoneUserDisabledError` (the only `expect` change in that family;
`http-006`'s HTML-404 → `LoxoneUnsupportedError` pair was already right
and only gained the row number in its citation).

**Membership sweep** (every identifier a `source` string cites must
resolve in this branch — headings or numbered rule markers of the spec
files, §7.4/§6 row keys, `LC-` entries, `CG-` items, `R4` report
headings), with its own script (stdlib, `re`/`json`):

```
swept files: README, auth, contract-pending, protocol, structure, testing, transport + research/04 (R4) + LIVE-CHECKS.md
cases: 104  unique ids: 104  families: backoff=5, close=14, code=5, dyndns=4, escalate=3,
        http=9, initial=7, jitter=2, keepalive=2, probe=6, redirect=2, remote=13, secured=2,
        tls=7, tls-target=5, url=12, verify=4, watchdog=2
cited identifiers resolved: 132
STRUCTURAL violations (V-1/V-2/V-4): 0
DANGLING citations: 0
```

Also checked: no `error` key next to any `given` (`set()`), every case has
`id`/`source`/`given`/`expect`, 19 `close-*`/`code-*` cases carry **exactly**
the nine keys, `check_token` appears nowhere, and every `source` opens with
a bracketed evidence tag.

## 6. Test kit — behaviours, knobs, faults, pins

**§2 (what the fake honours), new or corrected rows:** one-time session
key per token-hash command with a spent key refused `401` on that command
(auth §4.4a; the firmware half is **LC-F.7-3** / **LC-F.7-1**);
`jdev/sys/getPublicKey` as the one key endpoint with `getcertificate`
answered but **never requested** (a bootstrap scenario asserts the
recorded list); the HTTP `?autht=` form for the **file family only**
(transport §5.7, LC-F.12-5) and the structure file served nowhere but the
authenticated websocket; LC-A.5-1 item 5 (challenge-less visualisation
commands answer `500` over `ios`, `401` for `checkuservisupwd`) and item 6
(a plain write to a `isSecured` control is **accepted** and changes
nothing — the refusal under test is the client's, transport §5.1/§5.3);
the text-file answer under identifier **0 or 1** (`file_identifier`,
LC-F.8-1); close 4003's timing alone; the `apiKey` tag.

**§3 (knobs), six new**, each with its live check and its pin:
`announce_empty_tables` (LC-A.5-2; framing `stream-exact-header-2-empty-value-table`,
scenario `kit-empty-table-window`), `ack_after_tables` (LC-A.5-2; `initial-005`,
scenario `kit-ack-after-tables`), `file_identifier` 0|1 (LC-F.8-1; framing
`stream-header-1-text-file`/`stream-header-0-text-reply`,
`msg-text-file-produces-none`, scenario `kit-file-identifier-0`),
`stale_key_401_after` (LC-F.7-3/LC-F.7-1; `kit-stale-key-retry`),
`keyexchange_401` (policy pin for auth §4.10; `kit-keyexchange-401`),
`ll_code_401(count|seconds)` (LC-R.2d-2; `escalate-*`, `kit-401-quiet-retry`).
`require_visu_challenge`'s row now says the knob touches **only** the
fake's challenge bookkeeping.

**§4 (faults):** one call style (`inject(Fault.CLOSE_CODE, code=4999)`),
`OVERSIZED_FRAME` → close 1009, `LL_CODE_423` → the user-disabled row,
`HTTP_STATUS` → one §3.6 row per value, and the mapping table replacing
the loose "one-for-one" claim. The mapping was checked in both directions
with a stdlib script that parses §4.2 and transport §7.4:

```
§7.4 rows in transport.md: 20; row-codes named as targets in §4.2: 18
targets naming a row that does not exist: none
rows with no code-named target: code-401 (×2 rows) → named in §4.2 prose and by the §3 knobs;
                                 "any other server-sent close code" → CLOSE_CODE / unknown-close-code
vector row cases: 19; rows without a transport vector: code-401
```

**§5.2/§8.4:** `push_text(uuid, text, *, icon_uuid=DEFAULT_ICON_UUID)`
owned by §5.2 (behaviour *and* spelling, closing REVIEW-F.12 nit 4);
`run_harness(config=…)` is the **fake's** `FakeMiniserverConfig`, and
`fake=` together with `config=` is refused; `anonymise_official` added to
the forbidden consumer names.

**§9.3:** a pin register of nine named conformance scenarios, so every §3
knob and §4 fault names the case that pins it (§10 adds the register as a
single source). **§11** gained a third, explicit gap: the WP-G.12
additions are spec, not shipped kit, so the checklist describes the kit
before them.

## 7. LIVE-CHECKS.md

Appends only (`56 ++, 0 --`): dated notes `2026-11-04, WP-G.12` under
**LC-A.5-1** (items 5 and 6 specified kit-side, no new knob, Fail branch
unchanged), **LC-A.5-2** (the four doubts map to one knob each + the
predicate that takes the ack as an input + the pins), **LC-F.8-1**
(`file_identifier` is the single flip; the `?autht=` question belongs to
LC-F.12-5; the Fail branch now falls back on the named `file_fetch_url`
construction). No doubt, procedure, pass or fail branch was edited, and no
new LC entry was needed — every new knob maps to an id that already exists.

## 8. What was not read, and what was not touched

* **`lxcommunicator` was not read in this round.** The package prompt
  asked for it; the orchestrator's instruction not to read reference
  sources superseded that. Every `[X]` citation in the files I touched is
  **inherited** from the merged spec text (the `apiKey` quote-swap in
  `modules/WebSocket.js` `_resolveHost`, the `authwithtoken` bare-string
  success shape, the 0-length-header resolution in `WebSocketWrapper.js`),
  nothing new was claimed from another client, and none of those lines was
  strengthened. If the reviewer wants fresh `[X]` reading, that is a
  separate pass, not a silent addition here.
* No `docs/spec/facts.md` / `status.json` exists in this branch, so the
  sweep does not resolve `F#`/`J#` ids; the vectors' `source` strings cite
  this branch's sections, row keys, `LC-`/`CG-` ids and the research
  report only.
* No code, no `docs/contract.md`, no `docs/spec/README.md` (no vector
  **file** was added or removed — the 21 files are unchanged in name, so
  README §2.1's registry and the orphan check need no edit), no other
  spec file, no test file, no `CHANGELOG.md` (no user-facing change ships
  from a spec package).

## 9. Known gaps handed on

1. `code-401` has no `transport.json` case. The two LL-401 rows' in-pass
   decisions belong to the auth machine and are pinned by
   `vectors/auth-machine.json` (11 cases carrying 401); a transport-level
   row case would need a second input (stored token vs password
   credentials) that the row-lookup `given` shape does not have. The kit
   knob `ll_code_401` plus `kit-401-quiet-retry` covers the pass-level
   behaviour. Stated rather than papered over.
2. Every knob above stands in for an unrun hardware check:
   **LC-A.5-1**, **LC-A.5-2**, **LC-F.7-1**, **LC-F.7-3**, **LC-F.8-1**,
   **LC-F.12-5**, **LC-R.2d-2**. Nothing here claims a firmware fact those
   checks have not returned.
3. Decisions that remain the owner's, printed at the rules: CG-G10-1 and
   CG-G10-2 as **meaning changes**, the 8 MiB `MAX_FETCH_BYTES`, the 5 MiB
   frame bound, the 5-failures/300 s escalation thresholds, and the opt-in
   marker interval under CG-G10-11.

## 10. Verification

Run in `.wt/G.12` with `UV_FROZEN=1` (the lock is never committed; `uv.lock`
was restored before every status check):

| Command | Result |
|---|---|
| `python3 "$TMPDIR/g12-deriv/derive.py" > transport.json` then `python3 -m json.tool` | JSON OK; 104 cases |
| nine-key check (`expect` set equality on all `close-*`/`code-*`) | 19 row cases, non-conforming: `[]` |
| `error`-next-to-`given` check | `set()` |
| membership sweep | 132 identifiers resolved, **0 dangling**, 0 structural violations |
| fault↔row mapping script | bad targets `none`; every row has a trigger (see §6) |
| table/anchor check on both edited `.md` files | malformed table rows `0`; `<spec>.md N.N` citations missing a heading `0`; cited `LC-` ids dangling `0` |
| `uv run --no-sync pytest -q` | **1856 passed** in 68 s, coverage gate met |
| `uv run --no-sync prek run --all-files` | all hooks **Passed** (incl. gitleaks, mypy --strict, provenance gate) |
| `uv run --no-sync python scripts/provenance/citations.py docs/spec --report-only` | `citations: 0 hit(s) in 0 file(s) under docs/spec` |
| `grep -n getcertificate docs/spec/transport.md` | 1 line: the "answers a chain, never requested" sentence |
| `git log main..HEAD --format="%b" \| grep -Ei 'co-authored-by\|assisted-by\|signed-off-by'` | empty |
| `git status --short` | clean |

Commits on the branch (`git log --oneline main..HEAD`, before the commit
that adds this report):

```
db2d659 docs(spec): transport — the event reason words get their source list
1f8b5ec docs(spec): test kit — spell out the close-code faults and their rows
4d2d71d docs(live-checks): dated notes for LC-A.5-1, LC-A.5-2 and LC-F.8-1
e6ea57f docs(spec): test kit — the fake's missing behaviours, knobs, faults and pins
2e5974e docs(spec): transport vectors — nine-key rows, the rebuild family, re-derived
20ece78 docs(spec): transport section 7 — one row schema, the 477/4004 alignment, the fatal set
8886fa1 docs(spec): transport sections 4-6 — envelope-less queue, the secured refusal, fetch_file's auth
9428861 docs(spec): transport section 3 — the HTTP error map, the store seam, the split's semantics
48ce8be docs(spec): transport section 2 — decide_tls inputs, the rebuild step, honest tags
```

Branch left for review; not merged, not pushed.
