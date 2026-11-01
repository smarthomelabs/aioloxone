# The fake Miniserver (`aioloxone.testing`)

The fake is a real aiohttp server on `127.0.0.1`: it terminates the
websocket at `/ws/rfc6455`, serves the bootstrap URLs, performs the key
exchange, runs the server side of the token state machine, decrypts the
commands you send it, answers with A.3-framed binary tables, and can be told
to stall, close, truncate or answer 420. A test gets a device, not a mocked
connection object — which is the only way to test the framing, the encrypted
replies, the keepalive watchdog and the reconnect paths at all
(`docs/rework/research/01-current-state-audit.md` §2.4 lists the seven
methods the fork had to patch to test any of this).

It is shipped in the package for that reason: the Home Assistant integration
(B.3) and any third party test the same device the library does.

Three rules hold everywhere in this package:

- **Loopback only.** `start()` refuses a host that is not `127.0.0.1`
  (AGENTS.md rule 1). It never listens elsewhere and never dials out.
- **Synthetic only.** The default structure, states, users, serial, MAC and
  names come from `structures.py`; nothing here has ever seen a real project
  (`structures.py` is code, not copied data).
- **No pytest dependency in the package import.** Only
  `aioloxone.testing.pytest_plugin` imports pytest; `import aioloxone.testing`
  stays clean, so a library test can use the fake without a plugin present.

## Using it

Consumers get the fixtures from the `pytest11` entry point named `aioloxone`:
install the package and `fake_miniserver` is a fixture.

| Fixture | Gives |
|---|---|
| `fake_miniserver` | a running fake on `127.0.0.1`, stopped on teardown |
| `fake_miniserver_config` | the config it starts with — override it in your module to steer one test |
| `fake_miniserver_factory` | `await factory.create(config)` / `create(corpus=…)` for a second device; every fake it made is stopped on teardown |

```python
async def test_a_switch_turns_on(fake_miniserver: FakeMiniserver) -> None:
    async with aiohttp.ClientSession() as session:  # your client, not ours
        async with session.ws_connect(fake_miniserver.ws_url) as ws:
            await ws.send_str("jdev/sps/io/<uuid>/on")
    assert fake_miniserver.states[SWITCH_STATE_UUID] == 1.0
```

Without pytest:

```python
async with run_fake_miniserver(FakeMiniserverConfig(seed=7)) as fake:
    ...                      # fake.url, fake.ws_url
factory = FakeMiniserverFactory()
second = await factory.create(corpus="tests/corpus/sample-minimal")
await factory.aclose()       # stops everything the factory made
```

The library's own suite deliberately does **not** load the plugin through the
entry point: an entry-point plugin is imported before pytest-cov starts
measuring, so the shipped package would measure 0 %. The root `conftest.py`
declares `pytest_plugins = ["aioloxone.testing.pytest_plugin"]` and
`addopts` carries `-p no:aioloxone`. Keep the two together — dropping the
`conftest.py` silently empties the coverage of `src/aioloxone/testing/*`.

## What it serves

`GET` routes, in router order (`build_app()`):

| Route | Reply |
|---|---|
| `/jdev/cfg/apiKey` | the bootstrap object the config flow reads [O R4 §2.4] |
| `/jdev/cfg/api` | XML device information (`Version`, `Boot`, `IP`, `MaxHeap`) |
| `/jdev/sys/getPublicKey` | the RSA public key PEM in an `LL` envelope |
| `/jdev/sys/info` | XML (not JSON — a client must survive that) |
| `/data/LoxAPP3.json` | the structure document |
| `/data/LoxAPPversion3.json`, `/jdev/sps/LoxAPPversion3` | `{"Loxone::Version": …}` |
| `/jdev/sps/home` | the current states as a JSON map |
| `/jdev/sps/io/listening` | `"[]"` — the fork's event-slot probe [R] |
| `/jdev/sps/io/…`, `/jdev/sps/ios/…`, `/jdev/sys/…`, `/jdev/sps/…` | the URL path *is* the command [D p. 33] |
| any other `/jdev/…`, `/data/…` | HTML `<errorcode>404`, no `LL` key [O R4 §2.8] |
| `POST` anything | `501` [O R4 §2.1] |
| `/ws/rfc6455` | the command socket |

`auth_mode=AuthMode.BASIC` puts an HTTP Basic gate in front of every route
above except the two catch-alls (an unknown route is a 404 whatever you send).
That gate is the kit's own policy [design], not a claim about firmware, and it
is off by default so the socket flow stays the only auth story.

## Reading what happened

`fake.sent` is a tuple of `SentCommand`: `command` (decrypted text), `route`,
`args`, `encrypted`, `secured`, `authenticated`, `user`, `transport`
(`"ws"`/`"http"`) and two timestamps. `fake.connections`,
`fake.tokens_issued`, `fake.issued_tokens` and `fake.revoked_tokens` report
the device's side.

`Code 200` proves nothing: an unknown command, an unknown control and an
unknown action are all answered `Code 200` with `"0"` [O R4 §2.8]. A test
therefore asserts on `fake.states` (read-back) or on a pushed table, never on
the ack alone.

## Making state move

| Call | Effect |
|---|---|
| `feed(uuid, value)` | set a state, send nothing (the fork's `feed`, kept for parity) |
| `push(uuid, value)` | set a state and broadcast it now: a `str` rides a text table, a number a value table [D v16.0 p. 21] |
| `echo(action_uuid, action, state_uuid, value=None)` | teach the fake that this write moves that state — without a rule an `io` write is accepted and changes nothing, exactly like the real trap |
| `set_states({...})`, `set_last_modified(stamp)` | replace the store / move `lastModified` (what `Fault.CHANGE_LAST_MODIFIED` arms) |
| `add_handler(prefix, fn)` | answer a command the kit does not model; `fn(command, args, session)` returns a reply value or `None`, plain or `async`; the longest matching prefix wins |
| `accept_token(token)` | accept a token a test captured earlier (the refresh path) |

The synthetic device (`default_structure()`): one Miniserver, one room, one
category, a `Switch`, a `Dimmer`, an `InfoOnlyAnalog`, a text state and one
control marked secured. Its uuid constants are exported
(`SWITCH_UUID`, `SWITCH_ACTION_UUID`, `SWITCH_STATE_UUID`, `DIMMER_UUID`,
`DIMMER_VALUE_UUID`, `INFO_UUID`, `INFO_STATE_UUID`, `TEXT_UUID`,
`TEXT_STATE_UUID`, `SECURED_UUID`, `SECURED_ACTION_UUID`, `ROOM_UUID`,
`CATEGORY_UUID`, `DEFAULT_ICON_UUID`, `DEFAULT_LAST_MODIFIED`) so a test never
has to invent one — and never reaches for a real device's.

## Faults

`inject(fault, **params)` arms a fault; `clear_faults()` drops what is armed.
Params are `code=` (for `CLOSE_CODE`), `count=` (for `REFUSE_CONNECTIONS`),
`seconds=` (for `REPLY_DELAY`) and `last_modified=` (for
`CHANGE_LAST_MODIFIED`). Triggers are named in `Fault`'s own docstring: some
fire on the next connection, some on the next command, some on the next
binary message, one on the next structure request.

| `Fault` | What the device does |
|---|---|
| `CLOSE_4003` … `CLOSE_4008` | close right after the handshake with that code (blocked, user changed, user changed, user disabled, firmware update, no event slot) [D R4 §2.8] |
| `CLOSE_1011`, `CLOSE_1000` | generic abnormal / server-initiated clean close |
| `CLOSE_CODE` | close with `code=` |
| `STALL` | answer nothing, push nothing, keep the socket open (the half-open case) |
| `DROP_TCP` | kill the transport with no close frame — how a client tells an abrupt drop from a polite close |
| `REFUSE_CONNECTIONS` | `503` the next `count` websocket upgrades |
| `NO_REPLIES` | never reply; the client's own timeout decides |
| `REPLY_DELAY` | sleep `seconds` (default 0.05) before the next reply |
| `AUTH_TIMEOUT` | `420` on the next unauthenticated command, then close [D R4 §2.1] |
| `LL_CODE_503`, `LL_CODE_901` | restarting / too many connections on the next command [D] |
| `LL_CODE_477` | invalid token on the next token-bound command [X lxcommunicator] |
| `OUT_OF_SERVICE` | out-of-service header (identifier 5), then close [D p. 20] |
| `ESTIMATED_HEADER` | an estimated-size header in front of the exact one [D p. 20] |
| `GARBAGE_HEADER` | a frame whose first byte is not `0x03` |
| `TRUNCATED_BODY` | announce more body than follows (a desynchronised stream) |
| `CHANGE_LAST_MODIFIED` | serve a new `lastModified` from the next structure request |

`Fault` carries every member, so a test that lists `Fault` and injects each
one cannot silently skip a fault added later
(`tests/testing/test_faults.py` asserts exactly that).

## Corpus replay

`FakeMiniserver.from_corpus(path)` builds a fake from a conformance entry
(`docs/corpus.md`): the entry's `structure.json` is served when it has one,
its `dir: "in"` frames go out after `enablebinstatusupdate`, and its
`commands.jsonl` becomes the expectation that
`assert_sent_matches_corpus()` checks. `FakeMiniserverConfig(corpus=…)` is the
same thing; `create(config=…, corpus=…)` is refused, because a silently
ignored config next to a corpus is a trap.

Matching is on the decrypted command text. The entry writes the per-run hash
as `{hash}` (an entry never carries a credential), so that argument matches
any hash and every other argument must match exactly: another control, or
another action, stays red. The login command additionally carries the
*client's* own uuid and app name, which a replay by another client cannot pin,
so those two arguments are not compared — the user and the permission are.

## Determinism and teardown

`FakeMiniserverConfig(seed=…)` fixes the salts, the RSA key pair and the
synthetic tokens, so two fakes with the same seed produce byte-identical
frames (`tests/testing/test_determinism.py` compares the raw frames, not
decoded values). `stop()` cancels the tasks it spawned before closing, is
idempotent, and frees the port; the plugin's factory stops every fake it
created. `tests/testing/test_cleanup.py` asserts the task count returns to the
baseline and that the port refuses connections again.

## Behaviours the fake models, and how we know

Every belief is tagged in the code too: [D] documented, [O] observed,
[R] reverse-engineered from another implementation, [X] another
implementation's behaviour, [I] inferred. Each [I] is a named config knob plus
a live-check entry, so a hardware answer changes one line.

| Behaviour | Tag | Source | Live check |
|---|---|---|---|
| Unknown io command, control or action → `Code 200`, value `"0"` | O | R4 §2.8 | – (settled) |
| Unknown command word, any route, same algebra | O | R4 §2.8 | – |
| Unknown route → HTML `<errorcode>404`, no `LL` | O | R4 §2.8 | – |
| `getkey2`/`getvisusalt` never reject a user; unknown user gets SHA256 + changing salt | O | R4 §2.5 pitfall | – |
| `POST` → 501 | O | R4 §2.1 | – |
| Plain `getjwt` (and the other token commands) → `400` | D | R4 §2.5, p. 30 | – |
| No auth within a few seconds → `420` + close; the *number* is inferred | D / I | R4 §2.1 | LC-A.5-1 |
| Issued token lifetime, the clamp, JWT claims, salt counter, challenge-less visualisation command | I | – | LC-A.5-1 |
| Plain `jdev/sps/io` write on a control marked `isSecured` is **not** refused | I | – | LC-A.5-1 |
| 4003/4004/4005/4006/4007/4008 closes | D | R4 §2.8 | – |
| `enablebinstatusupdate`: ack, then value table, then text table; a table with no rows is not announced | I | R4 §2.4 step 6, v16.0 p. 22 (order not documented) | LC-A.5-2 |
| Text rows carry an icon uuid; unnamed states get `DEFAULT_ICON_UUID` | D | v16.0 p. 21 | – |
| A `str` state rides the text table, a number the value table | D | v16.0 p. 21 | – |
| Keepalive answer is header identifier 6 with no body frame | D | R4 §2.1 | – |
| Secured `ios` write: one fresh `getvisusalt` challenge per command, wrong hash → `500` | D | p. 34 | – |
| `checkuservisupwd` without an outstanding challenge → `401` | I | – | LC-A.5-1 |
| `io/listening` answers `"[]"` | R | fork polls it for event slots | – |
| Encrypted reply carries the `salt/<hex>/` envelope | O | fork `message.py` 143-148 | – |
| HTTP Basic gate on `/jdev` and `/data` | design | kit policy, off by default | – |
| Corpus command matching treats `{hash}` as the hash it stands for | design | docs/corpus.md | – |

## Limits

Plain HTTP only (no TLS: a self-signed variant would mean an `SSLContext`,
which library code never builds — AGENTS.md rule 5). No statistics endpoints
(A.13), no Audioserver (A.14): both extend `add_handler` rather than the core.
No `enc`-style UDP discovery. The library's own self-tests drive the fake with
raw aiohttp plus the A.4 primitives (`tests/testing/harness.py`, not shipped)
so the fake is never validated against the client that will consume it.
