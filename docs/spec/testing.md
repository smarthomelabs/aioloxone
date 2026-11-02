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
(`default_structure`, `default_states` and its exported uuid constants),
the corpus-driven conformance runner (a later package), and — the
decision N2 addition — the **integration harness** of §8 [P — shipped
kit API].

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
| HTTP is GET-only; `POST` answers `501` | transport §3.6 | [O R4 §2.1] |
| Unknown route (HTTP or websocket word) → HTML `<errorcode>404`, no `LL` | protocol §6.5 | [O] |
| LL algebra: unknown command word, unknown control or unknown action → `Code 200` with value `"0"`, indistinguishable from a real zero | protocol preamble, contract read-back rule | [O] |
| Reply dialects per endpoint: `getkey2`/`getvisusalt` answer the lowercase-`code` object dialect; ordinary commands the `Code`-string dialect; `authwithtoken` may answer a bare JSON string | protocol §6 | [O] |
| Challenge endpoints never reject a user name: real user → stable salt (SHA1 typical), unknown or mis-cased → fresh salt each call + `SHA256` | auth §3.4 | [O] |
| A plain (unencrypted) `getjwt` is refused (`400`); token commands ride the encrypted form | auth §1.1 | [D v16 p. 30] |
| Key exchange: RSA-decrypt the session `"{key}:{iv}"`, hold it per socket, no per-message IV; reply per auth §2.5 | auth §2, §7 | [D v16 p. 9] |
| Encrypted commands: `jdev/sps/enc/` decryption with per-message salt bookkeeping, `nextSalt` rotation tracked, `fenc` encrypts the reply value too | auth §5, §7 | [D v16 p. 26–27] |
| Token machine: `checktoken` → `authwithtoken`, `getjwt`, `refreshjwt`, `killtoken` recorded, dead-token answers (`401`/armed `477`) drop-without-kill semantics | auth §1, §4 | [D + X per auth] |
| `getvisusalt` → `ios/{hash}/…`: one challenge per command, wrong hash → `Code 500` | auth §6.1–6.2 | [D v16 p. 14] |
| `enablebinstatusupdate`: acknowledgement, then the initial tables as header+body frame pairs (two websocket messages each, re-split from the corpus's logical form); deltas afterwards as one-table pushes | protocol §5, §8; transport §3.5 | [D + order [I] → LC-A.5-2] |
| A `str` state rides the text table (icon uuid, ceil-4 padding), a number the value table | protocol §5.1–5.2 | [D v16 p. 21] |
| `keepalive` answers a header identifier 6 with no body frame | protocol §8.1 | [D v16 p. 32] |
| Out-of-service: header identifier 5, no body, then close | protocol §2.2 | [D v16 p. 20] |
| Close codes 4003–4008 close right after the handshake | auth §8.1 | [D] |
| Authentication deadline: an unauthenticated socket is answered `420` and closed after `auth_deadline` seconds | auth §1.2 | [D v16 p. 9; the *number* [I] → LC-A.5-1] |
| A structure file is served with `lastModified`, and `LoxAPPversion3` answers the version token | transport §3.4 | [D R4 §2.4] |
| Secured-details route exists and answers only on the encrypted path | auth §6.6, transport §5.4 | [D + R4 §2.6] |

## 3. Knobs that deviate from firmware **on purpose**

Each is a named `FakeMiniserverConfig` field or method; the deviation
is the point — a test drives the case the firmware *might* do, or the
case the firmware question (right column) has not yet answered. Every
[I] row is a hardware question with exactly one flip point, per CG-6.

| Knob | Default | Deviation and why | Check |
|---|---|---|---|
| `auth_deadline` | 10 s | The documented rule is "within the first few seconds" [D]; the number is invented so tests are deterministic | **LC-A.5-1** [I] |
| `token_ttl` / `max_token_ttl` | clamp at 7 days | Firmware clamps long lifetimes; the clamp shape is invented | **LC-A.5-1** [I] |
| `enforce_salt_registration` | off | Whether firmware counts salts at all is unobserved; the knob lets R.3 test the strict variant | **LC-A.5-1** [I] |
| `require_visu_challenge` | on | Real flow is one challenge per command [D]; off accepts a secured write without the dance so tests can reach a secured control cheaply | – [P] |
| `auth_with_token_bare` | bare string | Both success shapes are accepted by the auth machine (auth §4.5); the knob exercises each | – [P] |
| `initial_tables` (which tables, in what order) | value, text, daytimer, weather | The order is not documented; the knob is the single flip when the capture lands | **LC-A.5-2** [I] |
| `hashAlg` per user | SHA256 synthetic | Reproduces the observed unknown-user discriminator on purpose (auth §3.4) | – [O] |
| `auth_mode` HTTP gate | off | The kit puts its own Basic-auth gate in front of its routes; a kit policy, **not** a firmware claim | – [P] |
| `users`, `visu_code`, `serial`, `device_name`, `mac_address`, `api_key`, `seed` | synthetic constants | Test fixtures; never real values (`AGENTS.md` rule 2) | – [P] |
| corpus `{hash}` wildcard matching | on | §6: the matching rule is a corpus-author agreement, not firmware behaviour | – [P] |

## 4. Faults — what the supervisor must be able to survive

`inject(fault, **params)` arms a fault; `clear_faults()` disarms. The
list mirrors the supervisor's policy rows (transport §7.4) one-for-one:
`CLOSE_4003`…`CLOSE_4008`, `CLOSE_1011`, `CLOSE_1000`, `CLOSE_CODE`
(with `code=`), `STALL` (half-open socket: answer nothing, push
nothing), `DROP_TCP` (no close frame), `REFUSE_CONNECTIONS` (`count`
refusals), `NO_REPLIES`, `REPLY_DELAY` (`seconds=`), `AUTH_TIMEOUT`
(`420` + close), `LL_CODE_503`, `LL_CODE_901`, `LL_CODE_477`,
`OUT_OF_SERVICE`, `ESTIMATED_HEADER`, `GARBAGE_HEADER`,
`TRUNCATED_BODY`, `CHANGE_LAST_MODIFIED` (`last_modified=`) [P —
transport §6.3, §7.4; protocol §2.5, §3.2; auth §8].

Rule: the fault enum is the enumeration — a test that walks every
`Fault` member and injects it must exist, so a fault added later cannot
silently go untested [P]. Every fault must have at least one client-side
conformance scenario that ends in the transport action the policy table
promises (the supervisor package supplies the scenarios; the kit
supplies the trigger) [P].

## 5. Observability — how a test learns what happened

5.1 The fake records every command it accepted: `sent` is a tuple of
`SentCommand` carrying the **decrypted** command text, route, args,
encrypted/secured/authenticated flags, user, transport (`"ws"`/`"http"`)
and timestamps [P]. Device-side counters: connection count, tokens
issued/revoked [P].

5.2 State movement: `push(uuid, value)` broadcasts (text vs value table
by type); `feed(uuid, value)` sets without broadcasting; `echo(action
_uuid, action, state_uuid, value)` teaches the fake that a write moves
a state — **without an echo rule an `io` write is accepted and changes
nothing, exactly like the real trap** (the `Code 200` algebra applied
to the fake) [P]; `set_states`, `set_last_modified` adjust the store
[P].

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
after `enablebinstatusupdate` — re-splitting each logical frame into
the strict two-message wire form (protocol §1.2) — and keeps its
`dir: "out"` frames as expectations checkable with
`assert_sent_matches_corpus()` [P — `docs/corpus.md`].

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
* the same steering helpers under the names the consumer tests already
  read: set-and-push (`push`/`feed`), echo rules, faults, and the
  recorded-command list;
* teardown owned by the harness: no task, socket or fake outlives the
  test;
* the harness uses only the public kit API — the same face the
  integration sees — never a private back door [P].

8.3 The kit's own self-tests must **not** use the harness or the
future client: the fake is validated against raw aiohttp plus the
protocol-layer primitives, so the fake is never proven by the very
client it later proves [P — the conformance discipline; the harness is
additionally covered through its own tests].

## 9. Conformance corpus, per-layer vectors, and their split

9.1 The corpus (`tests/corpus/`, `docs/corpus.md`) pins **wire →
events** for a whole session: a conforming decoder and a conforming
fake meet at one entry. `docs/spec/vectors/*.json` pin **rule →
answer** per layer, language-neutral. The kit loads both; neither
replaces the other [P].

9.2 New kit capabilities arrive with their entries/vectors in the same
change; the kit never grows a behaviour no case pins [P — WP-R §5.3].

## 10. Single sources (normative for R.3)

* The table of modelled behaviours (§2) exists in the kit's code
  docstrings *and* in `docs/testing/fake-miniserver.md` — a doc test or
  generation, not manual sync (WP-R §5.3).
* `Fault` is the enumeration for both the kit's tests and the
  supervisor's scenario matrix (§4) — one import, no list copies.
* The `{hash}` placeholder string exists once (loader/matcher constant,
  schema description cites it).
* The synthetic uuid constants exist once (`structures.py`) and every
  fixture, test and doc cites them.
* The plugin pairing (§7.2) is guarded by one meta-test.

## 11. Kit status, per work-package lens (for A.13/A.16 planning)

Statuses describe **this kit** (our code, not the server), so every row
is [I]-level in the sense of §Evidence tags — the rules honoured carry
their own tags in §2; what this table adds is *what is exercised today*,
named by the test files under `tests/testing/` (172 kit tests at writing
time). It is a snapshot: a change to any listed file should tick the row
in the same PR [P].

| Kit area | Exercised today by | Status |
|---|---|---|
| Auth flow (key exchange, token machine, `refreshjwt`, `killtoken`) | `test_auth_flow.py` | exercised at kit level |
| Secured commands (one challenge releases one entry, refusals) | `test_secured_commands.py` | exercised at kit level |
| State, echo, zero-trap replies, pushes | `test_state_and_echo.py` | exercised at kit level |
| Status/initial tables, text vs value tables | `test_status_updates.py` | exercised at kit level |
| HTTP endpoints incl. GET-only and 404 HTML shape | `test_endpoints_http.py` | exercised at kit level |
| Fault injection (every `Fault` member walked, §4) | `test_faults.py` | exercised at kit level |
| Corpus replay and `{hash}` wildcard (§6) | `test_corpus_replay.py` | exercised at kit level |
| Determinism under a seed (§1.4) | `test_determinism.py` | exercised at kit level |
| Plugin registration and import purity (§7, N1) | `test_plugin.py` | exercised at kit level |
| Redaction / no secrets in frames (§1.6) | `test_secrets.py` | exercised at kit level |
| Lifecycle and cleanup (own device per test, no task leaks) | `test_cleanup.py` | exercised at kit level |
| Framing/encoding helpers as the fake sees them | `test_encoding.py` | exercised at kit level |

Two gaps A.13 must design around, stated as of this branch:

1. **Gen-1 token acquisition (`gettoken`) is not served by the fake** —
   the pre-JWT path was never in use for the reference installation
   (auth §4.9) and no kit test drives it. A.13's gen-1 token-flow tests
   need the fake to serve it first; until then gen-1 token behaviour is
   untestable here and stays behind auth §4.9's tags.
2. **No client-side conformance scenarios exist yet** —
   `src/aioloxone/transport/` is a placeholder package, so every §4
   fault has its *trigger* but no supervisor scenario consuming it.
   Those scenarios are R.3's supervisor deliverable with A.16 as the
   acceptance suite; A.13 must not gate on them.

## Improvements (this layer, WP-R §5)

* **Harness shipped, not copied** (§8): the integration gets protocol
  truth by import; drift becomes impossible by construction (N2) [P].
* **Fault-list completeness** (§4): enumeration tests replace
  hand-maintained scenario lists [P — WP-R §5.3].
* **Determinism as acceptance criterion** (§1.4): byte-identical frames
  under one seed, compared raw [P].
* **Vacuity defence** (§5.3): the kit makes "assert on the ack" the
  unnatural path and "assert on read-back" the natural one — the
  `Code 200` trap is designed out [P — WP-R §5.4].
* **Vectors shared across languages**: corpus entries and vectors are
  JSON data with stable ids; a second implementation runs the same
  files (WP-R §5.4) [P].
