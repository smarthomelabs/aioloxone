# Spec — test kit: fake Miniserver, corpus replay, pytest plugin, harness

Status: R.2 behaviour specification (WP-R §4 R.2d). This file specifies
the **test kit** shipped as `aioloxone.testing`: the public API, what the
fake Miniserver must simulate and which knobs deviate from the firmware
on purpose, corpus replay including the `{hash}` wildcard (contract-gate
item CG-4, accepted), the pytest plugin pairing (owner decision N1,
accepted as is), and the integration harness that ships in the package
and is **imported, never copied**, by the integration (owner decision
N2). The kit's format sibling, `docs/corpus.md`, and the schema
`schema/corpus-v1.json` stay authoritative for the corpus file format;
this file states the kit's *behaviour*.

## Evidence tags

The legend of [`protocol.md`](protocol.md) §"Evidence tags" applies
verbatim — [D] Loxone document (cited as there), [O] observed and
recorded in this repository, [R] a Config reverse-engineering note,
[X] another client's behaviour (read, cited, never transcribed),
[I] inferred — one named knob plus an open live-check id, [P] a policy
decision of *this* library (contract, owner decision, kit design).
Rules resting on an unrun hardware check name that check inline (CG-6).
Behaviour statements about the **Miniserver** carry a protocol tag;
statements about the **kit** itself (its fixtures, gates, and matching
rules) are design decisions and carry [P]; that split is the whole
tagging discipline of this file.

## 1. What ships, and where

1.1 The kit is public, shipped inside the package (`aioloxone.testing`),
typed, and held to the same coverage bar as the library [P — owner
decision N2's premise: the integration installs `aioloxone`, so anything
it must reuse lives in the package].

1.2 Three invariants hold everywhere in the kit [P]:

* **Loopback only.** The fake binds `127.0.0.1` on a free port and
  refuses any other bind host; it never dials out (`AGENTS.md` rule 1).
* **Synthetic only.** Every structure, state, user, serial, MAC, name
  and token is generated or comes from the synthetic default device;
  nothing in the kit has ever seen a real project (`AGENTS.md` rule 2).
* **No pytest at package import.** `import aioloxone.testing` imports
  no pytest; only the plugin module does [P].

1.3 Public surface (names are contract — additive changes only): the
corpus loader (`load_corpus`, `load_all_corpora`, `Corpus`,
`CorpusFrame`, `CorpusMeta`, `CorpusError`, `ExpectedEvent`,
`CommandRecord`), the frame replayer (`decode_frames`, `to_expected`),
the fake (`FakeMiniserver`, `FakeMiniserverConfig`,
`FakeMiniserverFactory`, `run_fake_miniserver`, `Fault`, `SentCommand`,
`UserAccount`, `AuthMode`, `EchoRule`), the synthetic device
(`default_structure`, `default_states` and its exported uuid constants —
including `DEFAULT_ICON_UUID`, the icon a text-table entry carries when a
test does not name one, §5.2), the corpus-driven conformance runner (a
later package), and — the
decision N2 addition — the **integration harness** of §8, whose names
§8.4 fixes [P — shipped kit API].

1.4 Determinism: every salt, key pair, token and uuid the fake mints
comes from an injectable seed; two runs with one seed produce
byte-identical frames — asserted against raw bytes, not decoded values
[P]. Teardown: `stop()` is idempotent, cancels every task it started,
frees the port; a cleanup test asserts the task count returns to
baseline and the port refuses connections again [P].

## 2. What the fake simulates — the rules it honours

The fake speaks real HTTP and a real websocket (`/ws/rfc6455`) through
the same aiohttp machinery as the real thing: a test gets a device, not
a patched object [P]. Each row states the rule, the spec section that
owns it, and why the fake's conformance matters.

| Kit behaviour | Honours | Tag |
|---|---|---|
| HTTP is GET-only; `POST` answers `501` (transport §3.6 row 12) and the request is still recorded, so a client that POSTs fails loudly instead of quietly | transport §3.6 | [O R4 §2.1] |
| Unknown route (HTTP or websocket word) → HTML `<errorcode>404`, no `LL` | protocol §6.5 | [O] |
| LL algebra: unknown command word, unknown control or unknown action → `Code 200` with value `"0"`, indistinguishable from a real zero | protocol preamble, contract read-back rule | [O] |
| Reply dialects per endpoint: `getkey2`/`getvisusalt` answer the lowercase-`code` object dialect; ordinary commands the `Code`-string dialect; `authwithtoken` answers the **`LL`-envelope-with-object-value shape by default** — the bare JSON string is the knob `auth_with_token_bare` (§3), never the default | protocol §6, §6.4; auth §4.5 | [X + I → LC-F.6-1] |
| Challenge endpoints never reject a user name: real user → stable salt (SHA1 typical), unknown or mis-cased → fresh salt each call + `SHA256` | auth §3.4 | [O] |
| A plain (unencrypted) `getjwt` is refused (`400`); token commands ride the encrypted form | auth §1.1 | [D v16 p. 30] |
| `jdev/sys/getPublicKey` (HTTP, unauthenticated) answers the RSA public key in SPKI form — the **one** key endpoint of the client path. `jdev/sys/getcertificate` exists and answers a certificate **chain**, and the fake answers it too, but a conforming client never requests it (transport §3.1): §9's bootstrap scenario asserts the recorded request list names `getPublicKey` and does **not** name `getcertificate` | transport §3.1; auth §2.3 | [D v16 p. 30 for the two routes + P — the "never requested" half is this library's client rule] |
| Key exchange: RSA-decrypt the session `"{key}:{iv}"`, hold it per socket, no per-message IV; reply per auth §2.5; `keyexchange_401` (§3) makes it answer `401`, which is the auth §4.10 row `keyexchange.401` — fail the pass, no in-pass retry, connection class | auth §2, §7, §4.10 | [D v16 p. 9 for the exchange + P for the knob] |
| **A session key is one-time**: every token-hash command (`authwithtoken`, `refreshjwt`, `getjwt`, `checktoken`, and the `?autht=` HTTP form below) is preceded by its own `jdev/sys/getkey`, and a key already spent — or a hash that does not match the key the fake minted for it — is refused `401` **on that command**, never silently accepted. The strict one-key-one-command device is the default; `stale_key_401_after` (§3) is the single flip | auth §4.4a, §3.3; transport §5.7 | [P — mirrors auth §4.4a's rule; whether firmware really refuses a reused key, and how old a key may be, is **LC-F.7-3** and **LC-F.7-1** [I]] |
| HTTP carries the token form `?autht={tokenHash}&user={user}` (the HMAC of auth §3.2 under the one-time key) for the **file family only** — transport §5.7's `fetch_file`; a wrong HMAC or a spent key is refused and the request URL is never logged, because the credential sits in the query string. It is **not** a structure-download path: the fake serves `data/LoxAPP3.json` on the authenticated websocket and nowhere else (transport §3.4's chosen path), so a client that asks over HTTP gets a refusal, not a file | transport §5.7, §3.4; auth §3.2, §4.4a, §7.6 | [D v16 p. 26, 31 for the form and the file exclusion + I → **LC-F.12-5** for whether every generation serves these file routes with that form] |
| Encrypted commands: `jdev/sys/enc/` and `jdev/sys/fenc/` decryption (the routes of auth §7.2's wire line) with per-message salt bookkeeping, `nextSalt` rotation tracked, `fenc` encrypts the reply value too — the per-command `enc`/`fenc`/plain choice is auth §7.6's table and the reply decryption is auth §7.7 | auth §5, §7.2, §7.6, §7.7 | [D v16 p. 26–27] |
| Token machine: `authwithtoken`, `getjwt`, `refreshjwt`, `killtoken` (and `checktoken` only on an already-authenticated socket — auth §4.4) recorded, dead-token answers (`401`/armed `477`) drop-without-kill semantics; `ll_code_401` (§3) answers `401` for the first `count` token commands or for `seconds` — the booting-Miniserver stretch of transport §7.5 and the fresh-key retry of auth §4.4a, so both rows of transport §7.4's LL-401 pair have a trigger | auth §1, §4, §4.4a, §4.7 | [D + X per auth + P for the knob] |
| `getvisusalt` → `ios/{hash}/…`: one challenge per command, wrong hash → `Code 500`; with **no** challenge outstanding the fake answers `Code 500` over `ios` and `Code 401` for `checkuservisupwd` (`require_visu_challenge` off relaxes the *kit's* gate only) — LC-A.5-1 item 5 is the hardware question behind that pair of codes | auth §6.1–6.3 | [D v16 p. 14 for the challenge and the `500` + I → **LC-A.5-1** item 5 for the challenge-less answer] |
| A plain (unencrypted) `jdev/sps/io` write to a control the structure marks `isSecured` is **accepted** by the fake and changes nothing (no echo rule ⇒ the `Code 200`-with-`"0"` trap), because whether firmware refuses it is unobserved — LC-A.5-1 item 6. No test may rely on that refusal; the refusal under test is always the **client's** (transport §5.1: `command()` on a secured control raises before sending; transport §5.3's `secured_command` is the only secured write) | transport §5.1, §5.3; auth §6 | [P + I → **LC-A.5-1** item 6] |
| Every message it sends is preceded by its own exact 8-byte header as a **separate** websocket message: identifier **0** before every text reply (`nLen` = the reply's UTF-8 byte length), identifier **1** before a **binary** file; a **text-content** file answer (`data/LoxAPP3.json`, an SVG) carries identifier **0 or 1** — which one firmware uses has never been observed here, so the fake's `file_identifier` (0\|1) knob (§3) is the single flip and the client-side rule stays protocol §3.5's widen-the-outstanding-request rule (mirrored in transport §3.4); when `announce_empty_tables` (§3) makes it announce a table it has nothing for, the announcement is the exact zero-length header alone with no body frame (the decoder completes it as an empty message, protocol §3.1) | protocol §1.1, §1.2, §2.2, §3.1, §3.5; transport §3.4 | [D v16 p. 19, 21, 24–25 for the header discipline + I → **LC-F.8-1** for the text-file identifier, **LC-A.5-2** for the empty announcement] |
| `enablebinstatusupdate`: by default the acknowledgement, then the initial tables as header+body frame pairs (two websocket messages each, re-split from the corpus's logical form); deltas afterwards as one-table pushes; the default set is the value table then the text table (transport §3.5 needs those two; daytimer/weather only via `initial_tables`), `ack_after_tables` (§3) puts the `Code 200` after the first table frame — LC-A.5-2's fourth doubt — and `announce_empty_tables` announces a table with nothing in it | protocol §5, §8; transport §3.5 | [D v16 p. 22 for the table set + I → **LC-A.5-2** (which tables, order, empty announcement, ack position)] |
| A `str` state rides the text table (icon uuid, ceil-4 padding), a number the value table | protocol §5.1–5.2 | [D v16 p. 21] |
| `keepalive` answers a header identifier 6 with no body frame | protocol §8.1 | [D v16 p. 32] |
| Out-of-service: header identifier 5, no body, then close | protocol §2.2 | [D v16 p. 20] |
| Close code **4003** (blocked) closes the socket **immediately after the handshake** — that timing is documented for 4003 alone; codes **4004–4008** carry the meanings of v16 p. 35 (a user changed / the connected user changed / the requesting user disabled / firmware update / no event slot) and the fake sends whichever code §4's fault arms, **at the moment the fault says** (mid-pass, after the tables, wherever the scenario needs it) — nothing here claims a close moment for them beyond what the fault states | auth §8.1; transport §7.4 | [D v16 p. 9 for 4003's timing, p. 35 for the 4004–4008 meanings + P — when a real device actually closes is undocumented, so the fault owns the moment] |
| Authentication deadline: an unauthenticated socket is answered `420` and closed after `auth_deadline` seconds | auth §1.2 | [D v16 p. 9; the *number* [I] → LC-A.5-1] |
| A structure file carries `lastModified` and `jdev/sps/LoxAPPversion3` answers the version token it is compared against — both requests on the **authenticated websocket** (the file answer under identifier **0 or 1** — the `file_identifier` knob of §3, the observation **LC-F.8-1** — plus a text body; LL reply for the token), matching transport §3.4 | transport §3.4; protocol §3.5 | [D v16 p. 24–25 for the two requests and the header+body answer; R4 §2.4 for the order; the identifier [I] → **LC-F.8-1**] |
| An **unauthenticated** structure request — either of the two requests, on a socket that has not authenticated — is refused `400`, and past the auth deadline `420` + close; the fake enforces the authentication the real device needs, on by default (§3's `http_auth` gate) | transport §3.4; auth §1.2 | [D v16 p. 9; observed refusal [I] → LC-F.8-1] |
| `jdev/cfg/apiKey` answers exactly transport §2.7's shape: an LL string value holding **single-quoted** pseudo-JSON with `snr`, `version`, `key`, `local`, `isInTrust`, and `httpsStatus` only when the §3 `https_status` knob says TLS is available (off = the Gen 1 shape, field absent) | transport §2.7 | [R + X per transport §2.7] |
| Secured-details route exists and answers only on the encrypted path | auth §6.6, transport §5.4 | [D + R4 §2.6] |

## 3. Knobs that deviate from firmware **on purpose**

Each is a named `FakeMiniserverConfig` field or method; the deviation
is the point — a test drives the case the firmware *might* do, or the
case the firmware question (right column) has not yet answered. Every
[I] row is a hardware question with exactly one flip point, per CG-6.

| Knob | Default | Deviation and why | Check |
|---|---|---|---|
| `auth_deadline` | the `auth.md` §1.2 default (5 s) — one number, stated once there | The documented rule is "within the first few seconds" [D]; the number is invented so tests are deterministic. The knob and its number are named in `auth.md` §1.2 — this row points at it and must not restate a different one (an earlier 10 s here contradicted the auth spec and the LC-A.5-1 pass criterion) | **LC-A.5-1** [I] |
| `token_ttl` / `max_token_ttl` | clamp at 7 days | Firmware clamps long lifetimes; the clamp shape is invented | **LC-A.5-1** [I] |
| `enforce_salt_registration` | off | Whether firmware counts salts at all is unobserved; the knob lets R.3 test the strict variant | **LC-A.5-1** [I] |
| `require_visu_challenge` | on | Two halves, and the knob only touches the kit's own bookkeeping: **on** the fake insists a `getvisusalt` challenge is outstanding before it accepts an `ios/…` or `checkuservisupwd` command, the real flow [D v16 p. 14]; **off** skips that check so a test reaches a secured control cheaply. What it does **not** do is make the device friendly: with no challenge outstanding the fake still answers §2's pair — `Code 500` over `ios`, `Code 401` for `checkuservisupwd` — which is LC-A.5-1 **item 5**, and a plain `jdev/sps/io` write to a control marked `isSecured` is **accepted and does nothing** (item 6), so no test may rely on a refusal; the refusal that is ever under test is the client's own (transport §5.1/§5.3) | **LC-A.5-1** items 5 and 6 [I] |
| `auth_with_token_bare` | off — success answers the `LL`-envelope-with-object shape | The envelope shape is what the auth spec expects (auth §4.5, protocol §6.4); on flips the reply to the bare JSON string so a test can drive the accepted [I] variant. Both shapes are consumed by the auth machine | **LC-F.6-1** [I] |
| `initial_tables` (which tables, in what order) | value table, then text table — the default LC-A.5-2 states | The order is not documented and a table the device has nothing for may never be announced; the knob is the single flip when the capture lands, and accepts any subset/order of value/text/daytimer/weather. Transport §3.5's predicate needs value + text, so the default satisfies it. The other two doubts of the same live-check are two further knobs below, one per doubt — never a hidden guess inside `initial_tables` | **LC-A.5-2** [I] — pin: `vectors/transport.json` (`initial-*`, the ack and arrival set are the predicate's own inputs) |
| `announce_empty_tables` | off — a table the device has nothing for is not announced | LC-A.5-2's third doubt: firmware may announce an empty table or stay silent. On, the fake sends the exact zero-length header alone with no body frame (§2), which is how transport §3.5's "announced-empty counts as arrived" branch gets exercised at all | **LC-A.5-2** [I] — pin: `vectors/framing.json` (`stream-exact-header-2-empty-value-table`, `stream-exact-header-3-empty-text-table`) + scenario `kit-empty-table-window` (§9.3) |
| `ack_after_tables` | off — the `Code 200` for `enablebinstatusupdate` precedes the first table header | LC-A.5-2's fourth doubt: the acknowledgement may sit after the first table frame. On, the fake answers last, and a client that counts frames instead of calling `initial_tables_complete` (§3.5 of the transport spec) fails here rather than passing on the fake and failing on hardware | **LC-A.5-2** [I] — pin: `vectors/transport.json` (`initial-*`: the ack is an explicit input, and `initial-005` is the no-ack case of the same branch) + scenario `kit-ack-after-tables` (§9.3) |
| `file_identifier` | `1` | Which identifier a **text-content** file answer carries is unobserved (protocol §2.2 reads as the *frame type* separating the two, protocol §3.5 widens the outstanding request to 0 **or** 1). The knob is `0` or `1` and the rule under test is the client's widen-don't-guess rule, in both settings | **LC-F.8-1** [I] — pin: `vectors/framing.json` (`stream-header-1-text-file`, `stream-header-0-text-reply`) + `vectors/messages.json` (`msg-text-file-produces-none`) |
| `stale_key_401_after` | off — strict: one key serves exactly one token-hash command | The number of commands one key may serve, and how old a key may be, are both hardware questions (LC-F.7-3, LC-F.7-1). Set it to `2` and the fake becomes the "a key is reusable" device, which is how auth §4.4a's **one** fresh-key retry and transport §7.4's first LL-401 row get driven; `0` (strict) is the default because it is the harsher of the two answers | **LC-F.7-3**, **LC-F.7-1** [I] — pin: scenario `kit-stale-key-retry` (§9.3) |
| `keyexchange_401` | off | The key exchange itself answers `401` — the corner auth §4.10's row `keyexchange.401` names: fail the pass, **no** in-pass retry, no re-fetch inside the pass, count the pass against `PUBLIC_KEY_FAILURE_LIMIT`. A policy pin, not a hardware doubt: nothing here claims firmware does this | – [P] — pin: scenario `kit-keyexchange-401` (§9.3); vectors `vectors/auth-machine.json` carry the state-machine half |
| `ll_code_401` (`count=` or `seconds=`) | off | The booting-Miniserver stretch: refuse token and password commands with `401` for the first `count` attempts or for `seconds` after the socket opens. This is the trigger for transport §7.5's quiet-retry rule and for the escalation predicate — below 5 consecutive failures spanning 300 s nothing may escalate | **LC-R.2d-2** [I] for the two thresholds — pin: `vectors/transport.json` (`escalate-*`, the pure helper's arguments) + scenario `kit-401-quiet-retry` (§9.3) |
| `hashAlg` per user | SHA256 synthetic | Reproduces the observed unknown-user discriminator on purpose (auth §3.4) | – [O] |
| **authentication gate** (`http_auth`) | **on** — the fake enforces the authentication the real device needs: no protected route (structure download, `sps/io` writes, secured commands, encrypted-path-only commands) answers an unauthenticated request (§2) | A kit gate mirroring auth §1.2 [D v16 p. 9]; off exists for hand-written kit tests only — off must never be the default a conformance scenario runs with, because an unauthenticated structure download that passes the kit fails on hardware. The gate's *behaviour* is the spec; the config field carrying it is the lane's naming choice, and the gate may ride the existing `AuthMode` enum [P] | – [P] |
| `https_status` in the probe answer (`https_status`) | off — `jdev/cfg/apiKey` omits `httpsStatus` entirely, the Gen 1 shape (§2) | On, the fake answers `httpsStatus: 1` (or `2`, expired certificate) so a test can drive the TLS-decision rows of transport §2.3 without a TLS-capable device; the field is a *claim the fake makes about itself*, never a firmware fact [D v16 p. 10 — the field and its values; which devices carry it is the §2.7 observation] | – [P] |
| `users`, `visu_code`, `serial`, `device_name`, `mac_address`, `api_key`, `seed` | synthetic constants | Test fixtures; never real values (`AGENTS.md` rule 2) | – [P] |
| corpus `{hash}` wildcard matching | on | §6: the matching rule is a corpus-author agreement, not firmware behaviour | – [P] |

## 4. Faults — what the supervisor must be able to survive

4.1 **One call style** [P]: `inject(fault, **params)` arms a fault,
`clear_faults()` disarms every one. A fault is an enum member plus
keyword parameters — `inject(Fault.CLOSE_CODE, code=4999)`, never
`Fault.CLOSE_CODE(code=4999)`: the member is a value, the parameters
belong to the call. `Fault` stays an enumeration a test can walk
(§4.4).

4.2 **The list, and the row each one must end in.** The earlier claim
that the list "mirrors transport §7.4 one-for-one" was loose in both
directions — two policy rows had no trigger and three faults had no row
to name. It is now a mapping table, and the mapping is the
specification: for every fault, the scenario that injects it must end in
the row of transport §7.4 named below (or in the named section that owns
it, where the signal is not a code the device sent) [P].

| `Fault` member | Parameters, and what the device then does | Row of transport §7.4 (or the named owner) |
|---|---|---|
| `CLOSE_4003` | close the socket with 4003 (blocked) — the one code whose documented moment is "right after the handshake" (§2) | `close-4003`: fatal, never retried, `auth_required`/`user-blocked` |
| `CLOSE_4004`, `CLOSE_4005` | a user was changed / the connected user was changed, at the moment the scenario asks | `close-4004`/`close-4005`: reconnect promptly with `reset_backoff` true |
| `CLOSE_4006` | the requesting user is disabled | `close-4006`: fatal, never retried, `user-disabled` |
| `CLOSE_4007` | firmware update running | `close-4007`: retry with the 60 s floor, no different reauthentication |
| `CLOSE_4008` | no event slot free | `close-4008`/`code-901`: back off, `slots_exhausted` once per outage |
| `CLOSE_CODE` | `code=` — **any** close code: one this spec does not list (4999), or the websocket's own 1009/1012/1013, or 1006 | the listed `close-1009`, `close-1012`/`close-1013` rows; an unlisted code is the **unknown-close-code** row, which is the point of the fault |
| `CLOSE_1000`, `CLOSE_1011` | a server-initiated clean close / an abrupt 1011 | `close-1000`/`close-1001`/`close-1006`/`close-1011` row (retryable, delay floor 0) |
| `OVERSIZED_FRAME` | one websocket message frame larger than transport §6.5's bound (the client's own 5 MiB constant), sent when armed | `close-1009`: the client refuses the frame as a connection error, the pass ends retryable, the body is never truncated silently |
| `DROP_TCP` | the TCP connection dies with no close frame | the `TCP/network errors` half of that row |
| `STALL` | half-open socket: answer nothing, push nothing | the **watchdog timeout** row (§6.3 of the transport spec) |
| `NO_REPLIES` | accepted requests, no answers | the same watchdog row |
| `REPLY_DELAY` | `seconds=` — a late but correct answer | **no failure row**: below the watchdog bound a slow reply must change nothing; above it, the watchdog row |
| `REFUSE_CONNECTIONS` | `count=` refusals at connect | §3.3's bounded retry budget, then §3.6 row 9 (`LoxoneConnectionError`) — not a §7.4 row, because no socket was ever open |
| `AUTH_TIMEOUT` | `420` then close, at `auth_deadline` | `code-420` |
| The **401 family — deliberately not a `Fault`** | `ll_code_401`, `stale_key_401_after`, `keyexchange_401` live in **§3 as knobs** (T-39's one-for-one gap closed by naming the reason, not by adding a fault): a credential-side answer is a property of the device the auth machine must decide *inside* the pass (auth §4.4a/§4.7), and arming it mid-pass lets a scenario reach a state the firmware cannot be in | the two **LL 401** rows of §7.4 and `keyexchange.401` (auth §4.10, connection class) |
| `LL_CODE_423` | answer `Code 423` to a token command (requesting **user** disabled) | the `code-423` row — fatal, same class and event as close 4006 |
| `LL_CODE_477` | answer `Code 477` (armed invalid token) | the `code-477` row: drop-without-kill and §4.7's one password login **in this pass** |
| `LL_CODE_503` | answer `Code 503` | the `code-503` / out-of-service row |
| `LL_CODE_901` | answer `Code 901` | the `close-4008`/`code-901` row (slots exhausted) |
| `HTTP_STATUS` | `code=` — an HTTP reply on the bootstrap/file path: 401, 403, 423, 429, 477, 500, 503, 901, or an HTML 404 page | one row of transport §3.6's map per value — the HTTP carriers of the same meanings (423 → user disabled, 477 → `LoxoneTokenError`) |
| `OUT_OF_SERVICE` | header identifier 5, no body, then close | the `code-503` / out-of-service row (auth §8.3: do not reauthenticate differently) |
| `ESTIMATED_HEADER`, `GARBAGE_HEADER`, `TRUNCATED_BODY` | framing-level corruption: an estimated header that is never replaced, bytes no header decodes, a body shorter than its `nLen` | **not a §7.4 row** — §7.2's retryable framing class, owned by protocol §2.3/§2.5/§3.2 and pinned by `vectors/framing.json`; the conformance duty is that the pass ends retryable and the diagnostic is surfaced, never a silent partial message |
| `CHANGE_LAST_MODIFIED` | `last_modified=` — the version token answers a different marker | transport §7.7's re-check order (download → apply → `StructureChanged` → states), not a failure row |

4.3 Why a fault exists at all: every fault must have at least one
client-side conformance scenario that ends in the transport action the
row above names (the supervisor package supplies the scenarios, the kit
supplies the trigger) — and a fault whose row is "not a §7.4 row" still
needs its scenario, because "retryable, with a diagnostic" is an action
too [P].

4.4 The fault enum is the enumeration: a test that walks every `Fault`
member and injects it must exist, so a fault added later cannot silently
go untested, and the row column above is what that walk asserts against
[P]. An unlisted close code (`CLOSE_CODE` with `code=4999`) and the
websocket's own 1009/1012/1013 need scenarios too — transport §7.4 makes
them retryable, and the fault that triggers them is what proves the
supervisor does not stop on a code it does not know [P].

## 5. Observability — how a test learns what happened

5.1 The fake records every command it accepted: `sent` is a tuple of
`SentCommand` carrying the **decrypted** command text, route, args,
encrypted/secured/authenticated flags, user, transport (`"ws"`/`"http"`)
and timestamps [P]. Device-side counters: connection count, tokens
issued/revoked [P].

5.2 State movement: `push(uuid, value)` broadcasts (text vs value table
by type); `push_text(uuid, text, *, icon_uuid=DEFAULT_ICON_UUID)` is the
text-table **spelling** — it takes a `str` and never guesses its way into
the value table, and its `icon_uuid` keyword is the icon the text-table
entry carries (protocol §5.1: a text entry is icon uuid + text), so a
test that cares which icon a consumer sees can say so instead of reading
the fake's default. Both are the kit's by-type selection rule; the names
are what §8.4 fixes [P]; `feed(uuid, value)` sets without broadcasting
(never a broadcast under a misleading name); `echo(action_uuid, action,
state_uuid, value)` teaches the fake that a write moves a state —
**without an echo rule an `io` write is accepted and changes nothing,
exactly like the real trap** (the `Code 200` algebra applied to the
fake) [P]; `set_states`, `set_last_modified` adjust the store [P].

5.3 A test asserts on `fake.states` or a pushed table, never on the ack
alone — the kit exists to make the read-back discipline natural [P —
contract].

5.4 Extension point: `add_handler(prefix, fn)` answers routes the core
kit does not model (statistics in a later package, the Audioserver
emulator, anything new); longest-prefix wins; the core module is not
edited to add one [P].

5.5 A token a test captured earlier can be accepted on a fresh socket
(`accept_token`) — the persisted-token restart path needs a fake that
remembers across instances [P].

## 6. Corpus replay and the `{hash}` wildcard (CG-4, accepted)

6.1 A fake built from a corpus entry (`from_corpus(path)` / config
`corpus=…` — never both a config and a corpus at once; that is refused,
because a silently ignored config beside a corpus is a trap) serves the
entry's `structure.json` when it has one, sends its `dir: "in"` frames
after `enablebinstatusupdate`, and keeps its `dir: "out"` frames as
expectations checkable with `assert_sent_matches_corpus()` [P —
`docs/corpus.md`]. The wire form is always the strict two-message
sequence of §2 (protocol §1.2): each `dir: "in"` **binary** logical frame
is re-split into header message + body message(s); each `dir: "in"`
**text** logical line — the corpus stores a text message as one logical
line, header-less — gets the exact identifier-0 header **synthesised**
and sent ahead of it (`nLen` = the line's UTF-8 byte length; a text file
would ride identifier 1), because the wire never carries a header-less
text message (protocol §1.1, §3.1) [P — the synthesis is a corpus-format
bridge, not firmware behaviour; the conformance row is that a client
fed a replay sees the identical message sequence as one fed the split
wire form].

6.2 **The `{hash}` rule, stated for corpus authors** (this is the
contract-gate CG-4 confirmation; `schema/corpus-v1.json` stays the
formal authority): a recorded or synthetic command line records the
**unencrypted** wire path; a command whose path embeds a credential
hash — the secured form `jdev/sps/ios/{hash}/{uuid}/{action}` and its
kin — must write the literal placeholder `{hash}` in the hash position,
because a real hash is a secret and a stable one is a replayable
credential [P — CG-4; `AGENTS.md` rule 2]. Conversely, every other
argument must be exact.

6.3 Replay matching: on the decrypted command text; `{hash}` matches
any hash, everything else byte-exacts (another control or another
action stays red) [P]. The login command additionally carries the
*client's* own uuid and app-info strings — data the entry cannot pin
across client implementations — so those two arguments are not
compared; user and permission are [P].

## 7. pytest plugin and the pairing (N1, accepted as is)

7.1 The fixtures ship through the `pytest11` entry point named
`aioloxone`: installing the package gives any consumer the fixtures
`fake_miniserver` (function scope, running, synthetic default device),
`fake_miniserver_config` (its config, steerable per module), and
`fake_miniserver_factory` (more devices; every fake stopped on
teardown) [P — owner decision N2's delivery mechanism].

7.2 The library's own suite must **not** load the plugin through the
entry point — an entry-point plugin is imported before coverage
measurement starts and would measure the shipped kit at zero. The
pairing is therefore a rule with two halves that stay together: the
root conftest declares the plugin module explicitly, and the addopts
carry `-p no:aioloxone` [P — owner decision N1, accepted as is;
dropping either half silently empties the kit's coverage, and the
pairing is guarded by a meta-test that fails when only one half is
present].

## 8. The integration harness ships here (N2)

8.1 The integration's test suite imports its harness from
`aioloxone.testing` and **never copies it** (owner decision N2:
"Ship it in `aioloxone.testing`; the integration imports it, never
copies it") [P]. Rationale written out: a copied harness drifts from
the protocol the kit enforces, and a protocol-correct harness is
protocol knowledge — exactly the kind the integration must not own.

8.2 What the harness provides, as behaviour [P]:

* a fake Miniserver started on loopback bound to a contract-shaped
  client session (bootstrap → connect → subscribe → command), so a
  consumer test ends with *events flowing and commands recorded*, not
  with sockets;
* the same steering helpers under the names §8.4 fixes — set-and-push,
  echo rules, faults, and the recorded-command list;
* teardown owned by the harness: no task, socket or fake outlives the
  test;
* the harness uses only the public kit API — the same face the
  integration sees — never a private back door [P].

8.3 The kit's own self-tests must **not** use the harness or the
future client: the fake is validated against raw aiohttp plus the
protocol-layer primitives, so the fake is never proven by the very
client it later proves [P — the conformance discipline; the harness is
additionally covered through its own tests].

8.4 **The names** (normative). §8.2 states what the harness does; a
consumer cannot import behaviour, so this table is the interface. The
R.3 lane **`testing`** (`queue/RUN-R.3.md` wave 2 — owner decision N2's
delivery row) ships exactly these names in `aioloxone.testing`; a
consumer imports them and defines no harness, fake or fault helper of
its own [P]. Every behaviour behind a name is owned by the section cited
in the last column — this table renames nothing and states no rule.

| What a consumer test does | Name it imports | Owned by |
|---|---|---|
| build one device + one contract-shaped client | `MiniserverHarness` (class), `run_harness(fake=…, client_session=…, config=…)` (async context manager) | §8.2; the caller's `aiohttp.ClientSession` is a **required** argument and is never closed by the harness (kit mirror of `AGENTS.md` rule 5) [P]. **`config=` is the fake's config** — a `FakeMiniserverConfig` for the device the harness builds, nothing else; pass `config=` to get a device built from it, or `fake=` to bring a device you already built, and **both together is refused** (a config that steers a different device than the one under test is the silent-ignored-config trap §6.1 refuses for the same reason) [P] |
| read the pieces | `harness.fake` (the `FakeMiniserver`), `harness.session` (the contract-shaped client) | §8.2 |
| run the whole documented pass for the common case | `await harness.setup()` (bootstrap → connect → structure → updates, `transport.md` §3.7's two steps in order) | §8.2 |
| drive the split itself | `await harness.session.connect()`, then `await harness.session.start_updates()` | `transport.md` §3.7 — the harness does not choose the consumer's bootstrap shape [P] |
| broadcast a state so subscribers see it | `harness.push(uuid, value)`, `harness.push_text(uuid, text, *, icon_uuid=DEFAULT_ICON_UUID)` | §5.2 — `push` picks value vs text table by type; `push_text` is §5.2's text-table spelling (a `str`, and the icon uuid the text entry carries, defaulting to the kit's `DEFAULT_ICON_UUID`) |
| set a state **without** broadcasting | `harness.feed(uuid, value)` | §5.2 — `feed` never broadcasts, so a test that means "the device told the client" must call `push`/`push_text` |
| teach the fake that a write moves a state | `harness.echo(action_uuid, action, state_uuid, value)` | §5.2 |
| assert what the device received | `harness.sent` → tuple of `SentCommand` (decrypted) | §5.1 — a read-only view, never a list the test appends to |
| break the connection on purpose | `harness.inject(fault, **params)`, `harness.clear_faults()` | §4's `Fault` enum is the enumeration: `Fault.DROP_TCP`, `Fault.STALL`, `Fault.CLOSE_4003` … `Fault.CLOSE_4008`, `Fault.CLOSE_CODE(code=…)` |
| answer a route the kit does not model | `harness.fake.add_handler(prefix, fn)` | §5.4 |
| as a fixture | `miniserver_harness` (function scope, yielded by the `aioloxone` `pytest11` plugin beside §7.1's three kit fixtures), already set up and torn down | §7.1's mechanism, §8.2's teardown ownership |

**Extending the fixture without shadowing it** [P]: a consumer extends
`miniserver_harness` by *requesting* it and returning something derived
— `def loxone_harness(miniserver_harness, hass): …` — under the
consumer's own prefix. Redefining `miniserver_harness` (or
`fake_miniserver`, `fake_miniserver_config`, `fake_miniserver_factory`)
in a consumer `conftest.py` *replaces* the plugin fixture for every test
under that directory: the kit's teardown stops owning the device, so a
fake, socket or task outlives the test (§1.4's cleanup invariant) and the
consumer's suite silently stops exercising the shipped kit. The four kit
fixture names and `miniserver_harness` are reserved for the kit; a
consumer-side name that means the same thing (`feed` for a broadcast,
`sent_commands`, `drop_connection`, `stall_connection`) is the drift N2
exists to prevent — the kit's spelling is the one above (§5.1, §5.2, §4).
`anonymise_official` is on the same list for a sharper reason than
naming: making a real structure file shareable is **one** redaction rule
set (`redaction.py`, the structure layer's SR-7.6 hook), and a
consumer-side copy of that job is a second, unreviewed set that decides
what counts as a secret — the failure AGENTS rule 2 exists to prevent,
not a style preference. A consumer that needs a shareable copy calls the
hook; it never writes a redactor [P].

## 9. Conformance corpus, per-layer vectors, and their split

9.1 The corpus (`tests/corpus/`, `docs/corpus.md`) pins **wire →
events** for a whole session: a conforming decoder and a conforming
fake meet at one entry. `docs/spec/vectors/*.json` pin **rule →
answer** per layer, language-neutral. The kit loads both; neither
replaces the other [P].

9.2 New kit capabilities arrive with their entries/vectors in the same
change; the kit never grows a behaviour no case pins [P — WP-R §5.3].

9.3 **The pin register** [P] — the rule of §9.2 made checkable for the
kit: every knob of §3 and every fault of §4 names the case that pins it,
either a vector family or one of the conformance scenario ids below (the
ids are stable; the scenario package chooses the file layout). A knob
with no row here is a defect, not an oversight.

| Pin | What it proves |
|---|---|
| `kit-empty-table-window` | with `announce_empty_tables` on, an announced-empty value and text table satisfy `initial_tables_complete` inside the window (§3.5 of the transport spec) and CONNECTED is emitted with an empty house — the predicate must not require a non-empty body |
| `kit-ack-after-tables` | with `ack_after_tables` on, the pass still completes, and a client that counts frames instead of calling the predicate fails: the ack, not the frame count, is the input |
| `kit-file-identifier-0` | with `file_identifier=0`, the structure download still completes (the outstanding file request accepts identifier 0 **or** 1, protocol §3.5) and the bytes reach the store intact; with `1`, the same |
| `kit-stale-key-retry` | with `stale_key_401_after=0` (strict), the first `401` on a token command triggers exactly **one** fresh-key retry (auth §4.4a) and no second, and the stored token survives; with `2`, no retry is needed and none happens |
| `kit-keyexchange-401` | `keyexchange_401` fails the pass with the connection-class error, no in-pass retry and no re-fetch inside the pass, and repeated passes count against `PUBLIC_KEY_FAILURE_LIMIT` (auth §4.10, §2.6) |
| `kit-401-quiet-retry` | `ll_code_401(count=3)` retries quietly and reconnects; a stretch that satisfies `should_escalate_auth_failure` (5 consecutive, ≥ 300 s) escalates once and stops — the two halves of §7.5 with the fake as the booting device |
| `kit-bootstrap-routes` | an ordinary `setup()` records `jdev/cfg/apiKey`, `jdev/sys/getPublicKey`, the key exchange, the version token, `data/LoxAPP3.json` and `enablebinstatusupdate` **in that order**, and records no `jdev/sys/getcertificate`, no POST and no unauthenticated structure request (§2, transport §3.1) |
| `kit-one-time-key` | every token-hash command in a full pass is preceded by its own `jdev/sys/getkey`, and the recorded request list shows no command reusing a key (§2's one-time row, auth §4.4a) |
| `kit-file-fetch-autht` | `fetch_file` sends the plain `jdev/sys/getkey` then `?autht=…&user=…`, is refused on a wrong HMAC, succeeds on the right one, and the request URL never appears in a log line (§2, transport §5.7 and its §9.2 redaction rule) |

## 10. Single sources (normative for R.3)

* `docs/testing/fake-miniserver.md` is **non-normative history**: it
  describes the kit as an earlier build shipped it, states behaviour this
  spec has since corrected, and **nothing syncs it** — no doc test, no
  generator, no "keep in sync" duty (T-5). `docs/spec/README.md`'s
  precedence rule (P-3) is the single statement of which documents win:
  `docs/spec/**` plus `docs/contract.md` are the rules, everything else
  is background. The §2 table lives in the kit's code docstrings, where a
  kit test can hold it against this file; it has no second home in a
  prose document [P — WP-R §5.3].
* `Fault` is the enumeration for both the kit's tests and the
  supervisor's scenario matrix (§4) — one import, no list copies. The
  fault→row mapping (§4.2) lives **only** in this file: the scenario
  package cites the ids, it does not restate the rows.
* The pin register (§9.3) is the one list of which case pins which
  knob/fault; §3 and §4 point at it instead of repeating it.
* The `{hash}` placeholder string exists once (loader/matcher constant,
  schema description cites it).
* The synthetic uuid constants exist once (`structures.py`) and every
  fixture, test and doc cites them.
* The plugin pairing (§7.2) is guarded by one meta-test.
* The harness interface (§8.4) exists once: the kit exports those names
  and the consumer imports them. One kit test imports every name in the
  §8.4 table — a rename fails an import, it does not quietly stale the
  table — and the consumer's suite keeps no harness, fake or fault
  helper of its own (§8.1) [P — WP-R §5.3].

## 11. Kit capability checklist (non-normative — for A.13/A.16 planning)

**This checklist is non-normative status information, not a spec**: it
describes *this kit* (our code, not the server) as a planning snapshot,
so every row is [I]-level in the sense of §Evidence tags — the rules the
fake honours carry their own tags in §2. What this table adds is *which
capabilities the kit exercises at kit level today*. It deliberately
names **no test files**: the test-kit lane owns `tests/testing/` and
must not read the current bodies while rebuilding (WP-R §3, the
implementation row), so a checklist that named files would point it at
them. Tick the row in the same PR that changes the capability [P].

| Kit capability | Status |
|---|---|
| Auth flow (key exchange, token machine, `refreshjwt`, `killtoken`) | exercised at kit level |
| Secured commands (one challenge releases one entry, refusals) | exercised at kit level |
| State, echo, zero-trap replies, pushes | exercised at kit level |
| Status/initial tables, text vs value tables, the per-message header of §2 | exercised at kit level |
| HTTP endpoints incl. GET-only and 404 HTML shape | exercised at kit level |
| Fault injection (every `Fault` member walked, §4) | exercised at kit level |
| Corpus replay and `{hash}` wildcard (§6), text-line header synthesis (§6.1) | exercised at kit level |
| Determinism under a seed (§1.4) | exercised at kit level |
| Plugin registration and import purity (§7, N1) | exercised at kit level |
| Redaction / no secrets in frames (§1.2's synthetic-only invariant) | exercised at kit level |
| Lifecycle and cleanup (own device per test, no task leaks) | exercised at kit level |
| Framing/encoding helpers as the fake sees them | exercised at kit level |

Three gaps A.13 must design around, stated as of this branch:

1. **Pre-10.2 firmware is out of the kit's world** — this library's
   firmware floor is 10.2 (auth §4.9), the fake therefore serves no
   pre-JWT `gettoken` acquisition, and no kit test drives one. A device
   below the floor is reported unsupported before the socket opens, so
   its token flow is untestable here by design; if the owner ever
   lowers the floor, the fake needs a specified pre-JWT variant first
   (auth §4.9's owner decision).
2. **No client-side conformance scenarios exist yet** — every §4 fault
   has its *trigger* but no supervisor scenario consuming it; the
   transport layer is a placeholder package at writing time. Those
   scenarios are R.3's supervisor deliverable with A.16 as the
   acceptance suite; A.13 must not gate on them.
3. **The WP-G.12 additions are spec, not shipped kit** — the §2 rows
   (one-time key, the two key endpoints, the `autht` file gate, the
   challenge-less visualisation answers, the identifier 0-or-1 file
   answer), the §3 knobs (`stale_key_401_after`, `keyexchange_401`,
   `ll_code_401`, `announce_empty_tables`, `ack_after_tables`,
   `file_identifier`) and the new §4 members (`OVERSIZED_FRAME`,
   `LL_CODE_423`, `HTTP_STATUS`) do not exist in the kit yet, so the
   table above describes the kit **before** them. §4.4's enumeration
   walk and §9.3's register are what turn each one into a visible gap
   rather than a silent one [P].

## Improvements (this layer, WP-R §5)

* **Harness shipped, not copied** (§8): the integration gets protocol
  truth by import; drift becomes impossible by construction (N2) [P].
* **Fault-list completeness** (§4): enumeration tests replace
  hand-maintained scenario lists [P — WP-R §5.3].
* **Completeness as a table** (§4.2, §9.3): every fault names the policy
  row it must end in and every knob names the case that pins it, so an
  untested deviation reads as an empty cell a reviewer sees, not as an
  absence in prose — and §4.4's walk makes the empty cell fail [P — T-39].
* **Determinism as acceptance criterion** (§1.4): byte-identical frames
  under one seed, compared raw [P].
* **Vacuity defence** (§5.3): the kit makes "assert on the ack" the
  unnatural path and "assert on read-back" the natural one — the
  `Code 200` trap is designed out [P — WP-R §5.4].
* **Vectors shared across languages**: corpus entries and vectors are
  JSON data with stable ids; a second implementation runs the same
  files (WP-R §5.4) [P].
