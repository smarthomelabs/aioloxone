# The fake Miniserver (`aioloxone.testing`)

**This page restates `src/aioloxone/testing/server.py`'s docstring and
`docs/spec/testing.md` (the normative source). Where the two disagree this
page describes what the code does and names the disagreement: the stale
§2/§3 entries are collected under "Where `docs/spec/testing.md` is behind
the kit" below, and the two §4.1a limits the code is narrower on are
stated with the faults.** It was regenerated on 2026-12-06: the earlier
version
described a different fake — an HTTP gate that is off by default (the
default is `AuthMode.BASIC`), a router table of endpoints that do not
exist, wrong fault semantics, and a `tests/testing/harness.py` that is
not where the harness lives.

The fake is a real aiohttp server on `127.0.0.1`: it terminates the
websocket at `/ws/rfc6455`, serves the bootstrap URLs, performs the RSA
key exchange, runs the server side of the token machine, decrypts
`enc`/`fenc` commands, answers in the reply dialects the transport
parses, frames binary tables with the 8-byte headers, injects faults and
replays a corpus entry. A test gets a device, not a mocked connection.
It ships in the package so the Home Assistant integration and any third
party test the same device the library does.

Three rules hold everywhere in this package:

- **Loopback only.** `start()` refuses a host that is not `127.0.0.1`
  (AGENTS.md rule 1, testing §1.2). It never listens elsewhere and never
  dials out. The access log is off: an `?autht=` URL carries a credential
  and is never logged.
- **Synthetic only.** The default structure, states, users, serial, MAC
  and names come from `structures.py` and the `FAKE_*` constants; nothing
  here has ever seen a real project.
- **No pytest dependency in the package import.** Only
  `aioloxone.testing.pytest_plugin` imports pytest; the harness names
  (`MiniserverHarness`, `run_harness`) are re-exported from
  `aioloxone.testing` lazily so importing the device never drags in the
  transport (testing §8.5).

## Using it

Consumers get the fixtures through the `pytest11` entry point named
`aioloxone`: install the package and these are fixtures.

| Fixture | Gives |
|---|---|
| `fake_miniserver_config` | the config `fake_miniserver` starts with — override it in your module to steer one test |
| `fake_miniserver` | a running fake on `127.0.0.1`, stopped on teardown |
| `fake_miniserver_factory` | `await factory(config)` or `create(corpus=…)` for a second device; `stop(fake)` mid-test; everything it made is stopped on teardown |
| `client_session` | the test's `aiohttp.ClientSession` (the one session the kit opens, and it is overridable) |
| `miniserver_harness` | a `MiniserverHarness`: the fake bound to a connected `aioloxone.transport.MiniserverClient`, already through `connect()` + `start_updates()` (testing §8.4) |

The default config runs the authentication gate (`AuthMode.BASIC`), so a
raw socket command outside the auth set is answered `400` and a
protected HTTP read needs credentials.

**First, the setup the fixtures need.** Every fixture in
`aioloxone.testing.pytest_plugin` except `fake_miniserver_config` — that
one is a plain synchronous fixture, so it runs in any mode — is an
`async def` generator decorated with the plain `@pytest.fixture`, so it
only runs when an async plugin is in **auto** mode. pytest-asyncio's
default *strict* mode refuses such a fixture with `requested an async
fixture 'fake_miniserver', with no plugin or hook that handled it`;
whether it refuses, and the exact wording, depends on the pytest and
pytest-asyncio versions in use. Add pytest-asyncio and the ini line this
repository's own `pyproject.toml` carries:

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
```

A minimal honest test, using the synthetic uuids the kit exports (never
invent one, and never a real device's):

```python
import base64

import aiohttp

from aioloxone.testing import SWITCH_ACTION_UUID, SWITCH_STATE_UUID, FakeMiniserver


async def test_a_switch_turns_on(fake_miniserver: FakeMiniserver) -> None:
    fake_miniserver.echo(SWITCH_ACTION_UUID, "on", SWITCH_STATE_UUID, 1.0)
    config = fake_miniserver.config
    credentials = base64.b64encode(f"{config.username}:{config.credential}".encode()).decode()
    headers = {"Authorization": f"Basic {credentials}"}
    async with aiohttp.ClientSession() as session:   # your client, not ours
        async with session.get(
            f"{fake_miniserver.url}/jdev/sps/io/{SWITCH_ACTION_UUID}/on",
            headers=headers,
        ) as response:
            assert response.status == 200
    assert fake_miniserver.states[SWITCH_STATE_UUID] == 1.0   # read back
```

(The header is built by hand on purpose: `aiohttp.encode_basic_auth` only
exists in the 3.14 line — the locked version here — while
`pyproject.toml` allows `aiohttp>=3.11`, and `BasicAuth` with `auth=` is
deprecated in 3.14. Three lines of `base64` run on every allowed
version.)

The other exported ids (`DIMMER_*`, `TEXT_*`, `SECURED_*`, `INFO_*`,
`ROOM_UUID`, `CATEGORY_UUID`, `DEFAULT_ICON_UUID`,
`DEFAULT_LAST_MODIFIED`) come from the same import; they are the only
uuids the default device knows.

Without pytest:

```python
from aioloxone.testing import FakeMiniserverConfig, FakeMiniserverFactory, run_fake_miniserver

async with run_fake_miniserver(FakeMiniserverConfig(seed=7)) as fake:
    ...                      # fake.url, fake.ws_url
factory = FakeMiniserverFactory()
second = await factory.create(corpus="tests/corpus/sample-minimal")
await factory.aclose()       # stops everything the factory made
```

The library's own suite deliberately does **not** load the plugin through
the entry point (an entry-point plugin is imported before pytest-cov
starts measuring, which would report the testing package as never
executed): the root `conftest.py` declares
`pytest_plugins = ["aioloxone.testing.pytest_plugin"]` and `addopts`
carries `-p no:aioloxone`. Keep the two together.

## What it actually serves

`build_app()` registers exactly two aiohttp routes: `GET /ws/rfc6455`
and one catch-all. Everything else is dispatched by the command table
inside the fake (testing §2):

**HTTP (the catch-all).** Any method other than `GET` is recorded and
answered `501` [O]. Unauthenticated, by design: `jdev/cfg/apiKey`
(single-quoted pseudo-JSON in an LL string value, testing transport
§2.7), `jdev/sys/getPublicKey` (SPKI between `CERTIFICATE` markers, one
line) and `jdev/sys/getcertificate` (a two-certificate chain).
`jdev/sys/getkey` over HTTP mints a one-time key for the `?autht=` form.
`data/LoxAPP3.json` over HTTP is refused `401` — the structure file
rides the **authenticated websocket** only (transport §3.4) — and
`jdev/sps/enablebinstatusupdate` over HTTP is a `404`. Everything else
either carries the token form `?autht={hash}&user={user}` (the file
family plus `jdev/sys/info`, owner decision 2026-11-20 / LC-L.1-1 —
testing §2 still says "the file family only", so read transport §5.7's
`sys_info` row as the rule the fake follows) or
needs HTTP basic credentials of a configured user. A `jdev` path in a
modelled area (`sys`, `sps`, `cfg`) then runs as a command — its path
*is* the command [D]; a path outside those areas, `data/…` included,
answers the HTML `<errorcode>404</errorcode>` page with no `LL` key [O].

Two things answer **before** that HTML fallback, and both are how a test
reaches a route the kit does not model — with the guards the dispatch
puts in front of them:

- a file registered through `add_file`/`files` is served on the
  authenticated `?autht=` read even outside the modelled areas
  (`server.py:_http_file`) — the read needs a token form that verifies
  (an invalid one is a `401`), and an armed `set_read_refusal(code)`
  replaces the file body with an `LL` `Code <code>` inside HTTP `200`;
- an `add_handler` handler answers a path in any area — over HTTP too —
  because `_execute` consults the handler before it decides the path is
  unknown (`server.py:_execute`, `_handler_for`; testing §5.4), but only
  when execution reaches `_execute` and the handler returns a value.
  Over HTTP that means: `data/LoxAPP3.json` and
  `jdev/sps/enablebinstatusupdate` are answered `401`/`404` in
  `_http_route` before `_execute` runs, so a handler registered for
  either never sees the request, and a path outside the token form needs
  basic credentials first (`401` without them, measured). A handler that
  returns `None` falls through: to the `<errorcode>404</errorcode>` page
  for a path in no modelled area, and to the rest of `_execute`'s
  dispatch — the structure file, then the command table inside
  `sys`/`sps`/`cfg` — otherwise.

Everything else outside `sys`/`sps`/`cfg` gets the HTML page.

**Websocket.** Negotiates the `remotecontrol` subprotocol; reads text
commands only (a binary frame from a client carries no command and is
ignored); `keepalive` answers the identifier-6 header with no body.
`enc`/`fenc` ciphers are decrypted with the socket's session key and the
`salt/…` / `nextSalt/…` envelope is unwrapped — an unparsable or
unregistered envelope is refused `401`. The command words: `keyexchange`
(RSA PKCS#1 v1.5 of `"{key}:{iv}"`), `getkey`, `getkey2`, `getvisusalt`
(lower-case `code` + object dialect), `getjwt` (plain → `400`; login-hash
chain verified against the stored password), `authwithtoken`,
`checktoken`, `refreshjwt`, `killtoken`, `gettoken`/`refreshtoken`
(pre-JWT: refused `400` — the 10.2 floor), `io` (echo rules move states;
`securedDetails` only encrypted), `ios`, `checkuservisupwd`,
`enablebinstatusupdate` (ack, then value then text table by default,
then the corpus's `dir: "in"` frames), `LoxAPPversion3` (the version
token), `data/LoxAPP3.json` (the structure file under
`file_identifier`), `apiKey`, `getPublicKey`, `getcertificate`,
`jdev/sys/info` (BOM-prefixed XML, never an `LL`). Every other word in a
modelled area answers `Code 200` with value `"0"` — an unknown command,
control or action is indistinguishable from a real zero [O].

**The authentication gate** rides `AuthMode`: `BASIC` (the default)
answers anything outside the auth set (`keyexchange`, `getkey`,
`getkey2`, `getjwt`, `gettoken`, `authwithtoken`, `keepalive`) with `400`
on an unauthenticated socket and requires basic credentials on protected
HTTP routes; `NONE` switches the gate off for hand-written kit tests
only. With `BASIC` (or an armed `AUTH_TIMEOUT`) every socket gets the
auth deadline: after `auth_deadline` seconds (default 5.0, the number is
[I] → LC-A.5-1) an unauthenticated socket is answered `420` and closed.

**Reply encodings that exist**: the lower-case `code` + object dialect
for the two challenge commands; the `Code`-string dialect for ordinary
commands; object values for the token commands; `authwithtoken` an `LL`
envelope by default — the bare JSON string is the `auth_with_token_bare`
knob ([I] → LC-F.6-1). Under `fenc` only the value is encrypted by
default; `fenc_whole_reply` encrypts the whole envelope as one cipher,
the shape observed on hardware 2026-11-11 (LC-R.2a-1).

Two scopes are worth stating, because both are narrower than "every
message":

- `fenc_whole_reply` applies to **encrypted successful value replies** —
  the reply path `server.py:_value_reply` takes for a `200` under
  `fenc`. Refusals and fault answers travel the plain `_reply` path with
  their `Code` in clear, and `fenc` values that are not strings are
  serialised as compact JSON and then encrypted, so the client can parse
  the plaintext as a reply.
- every ordinary data message carries its own 8-byte header as a
  **separate** websocket message (a `str` on the text table with the icon
  uuid and ceil-4 padding, a number on the value table, a weather record
  on the identifier-7 table). The faults that exist to break a decoder
  are the deliberate exceptions: `ESTIMATED_HEADER` sends a header whose
  replacement never comes, `TRUNCATED_BODY` announces more body than it
  sends, `GARBAGE_HEADER` sends eight `\xff` bytes, `OVERSIZED_FRAME`
  sends one frame past the client's bound, and `OUT_OF_SERVICE` is a
  header with no body at all.

## Reading what happened

`fake.sent` is a tuple of `SentCommand`: `command` (decrypted text, no
query string — an `?autht=` credential is never kept), `route`, `args`,
`encrypted`, `secured`, `authenticated`, `user`, `transport`
(`"ws"`/`"http"`) and two timestamps (`monotonic`, `received_at`).
Device-side counters: `connections` (open now), `connections_opened`,
`issued_tokens` (`tokens_issued` is its alias), `revoked_tokens`,
`public_key_pem`, `last_modified`, `running`.

`Code 200` proves nothing: an unknown command, control or action is all
answered `Code 200` with `"0"` [O]. A test therefore asserts on
`fake.states` (read-back) or on a pushed table, never on the ack alone.

## Making state move

| Call | Effect |
|---|---|
| `feed(uuid, value)` | set a state, send nothing |
| `push(uuid, value)` | set a state and broadcast it: a `str` rides a text table, a number a value table [D v16 p. 21] |
| `push_text(uuid, text, icon_uuid=…)` | broadcast a text state with the icon its text entry carries |
| `push_weather(entry)` | broadcast one weather record (identifier-7 event) |
| `echo(action_uuid, action, state_uuid, value=None)` | teach the fake that this write moves that state — without a rule an `io` write is accepted and changes nothing, exactly like the real trap. `action=None` matches any action; `value=None` takes the action's own number — `on`/`off` in any case → `1.0`/`0.0`, and a numeric action text (`…/50` → `50.0`) that is **finite**: `nan` and `inf` do not fire — and never fires for any other action |
| `set_states({...})`, `set_last_modified(stamp)` | update the store without broadcasting / move `lastModified` and the version token with it |
| `add_handler(prefix, fn)` | answer a command the kit does not model; `fn(command, args, fake)` returns a reply value or `None` (pass on), plain or `async`; the longest matching prefix wins; an armed fault that matches answers **before** any handler |
| `accept_token(token)` | accept a token captured earlier, maybe from another fake (the persisted-token restart path) |
| `revoke_token(token)` | forget a token without a `killtoken`: later token-hash commands presenting it are answered `401`, an already-authenticated socket stays open |
| `add_file(path, body, content_type=…)` | serve a device file (a bell picture, an intercom still) on the authenticated `?autht=` read |
| `set_sys_info(text)` | replace the raw `/jdev/sys/info` answer (HTTP route and websocket command both) |
| `set_read_refusal(code)` | answer the token-form `jdev/sys/info` and `?autht=` file reads with HTTP 200 carrying an `LL` `Code <code>` — the shape observed live on LC-L.1-1 [O] |

## Steering before start (`FakeMiniserverConfig`)

Beyond `structure`/`states`/`users`/`username`/`credential`/`visu_code`
and `serial`/`device_name` (a config carries **either** a `corpus` **or**
a `structure`/`states` pair — never both, §6.1), the knobs deviating
from firmware on purpose are specified with their live checks in
testing §3. The ones tests reach for: `auth_mode` (default `BASIC`),
`auth_deadline` (5.0 s), `seed` and `clock` (determinism), `token_ttl` /
`max_token_ttl` (default cap 7 days), `tokens` (accepted from the start),
`auth_with_token_bare`, `initial_tables`, `ack_after_tables`,
`announce_empty_tables`, `file_identifier` (0 or 1),
`stale_key_401_after` (0 = every token command rides its own fresh key,
auth §4.4a), `keyexchange_401`, `ll_code_401` (`LlCode401(count=…,
seconds=…)` — re-armable; a knob the constructor received starts its
window when the fake is built, while a knob **assigned later** starts it
at the first token or password command that reads the new object, not at
the assignment: `server.py:_token_refusal` compares the object it last
saw and restarts `_ll401_since` when it differs),
`unsecure_pass`, `structure_text`, `sys_info_text`, `files`,
`https_status`, `fenc_whole_reply`, `enforce_salt_registration` (default
off), `require_visu_challenge` (default on).

## Faults

`inject(fault, **params)` arms a fault; `clear_faults()` disarms every
one. Re-arming replaces; counts never add up. A fault answers before any
`add_handler` handler, and its command is still recorded. Params:
`code=` (**required** for `CLOSE_CODE` and `HTTP_STATUS`), `seconds=`
(**required** for `REPLY_DELAY`), `count=` (default 1), `route=`,
`path=`, `size=`, `last_modified=`.

When a fault fires (testing §4.1a) — and, listed with them, the limits
where the kit is narrower than that section says:

- a socket fault without `route=` acts on **every open socket at the
  moment of `inject`**, or with no socket open on the next `count`
  sockets right after the handshake;
- an `LL_CODE_*` without `route=` answers the **next token or password
  command** (`getjwt`, `gettoken`, `authwithtoken`, `refreshjwt`,
  `checktoken`) — never `getkey2` or the key exchange;
- `route=` fires on the first command whose decrypted text starts with
  it. Over HTTP that reaches it for `LL_CODE_*` faults only; a routed
  *socket* fault matches websocket commands alone
  (`server.py:_fire_command_fault` requires `transport == "ws"`), which
  is what testing §4.1a says too ("matches websocket commands only"), so
  a `CLOSE_4004` armed with `route="data/LoxAPP3.json"` waits for a
  websocket command while the HTTP request for that path is answered
  normally;
- **the dispatcher is not on every route.** `_fire_command_fault` runs
  inside `_execute`, so a command answered before `_execute` never sees
  an armed fault and leaves it armed: over HTTP the `jdev/sys/getkey`
  answer is built in `_http_route` before `_execute` is reached
  (`server.py:_http_route`) — an `LL_CODE_503` armed for it answers the
  ordinary `LL` `Code 200` with a key and stays armed, measured — and on
  the socket `keepalive` is answered in `_on_text` (`server.py:_on_text`)
  with the identifier-6 header while the fault stays armed. That is the
  exception to §4.1a's "an HTTP `jdev/…`/`data/…` request matches too",
  recorded in `docs/rework/reports/WP-L.6.md`;
- `STALL`, `NO_REPLIES` and `REPLY_DELAY` hold until cleared, and
  `CHANGE_LAST_MODIFIED` moves the version token at once;
- **`AUTH_TIMEOUT` schedules a deadline; it is not a held flag.** Arming
  it calls `_arm_deadline(forced=True)` on every socket open at that
  moment (`server.py:inject`), and a socket opened while the fault is
  armed gets one at handshake time. The handle belongs to the
  connection, so `clear_faults()` — which clears the fault map only —
  does **not** cancel it: an already-armed socket is still answered
  `420` and closed when its deadline expires (`server.py:_deadline_due`).
  Read the fault as "arm the deadline now", and do not expect disarming
  it to save a socket that already has one;
- **`HTTP_STATUS` answers the next matching HTTP request, but a
  non-`GET` request is answered `501` before the fault is consulted**
  (`server.py:_http` checks the method first). A test that arms
  `HTTP_STATUS` and sends a POST gets the `501`, not `code=`.
  `REFUSE_CONNECTIONS` runs before both of them.

| `Fault` | What the device does |
|---|---|
| `CLOSE_4003` … `CLOSE_4008` | close with that code (blocked, user changed, connected user changed, user disabled, firmware update, no event slot) [D] |
| `CLOSE_1011`, `CLOSE_1000` | generic abnormal / ordinary server-side close |
| `CLOSE_CODE` | close with `code=` |
| `STALL` | answer nothing while armed, socket left open (the half-open case) |
| `DROP_TCP` | abort the TCP connection with no close frame |
| `REFUSE_CONNECTIONS` | drop the next `count` connection attempts outright (the transport is aborted — HTTP requests and websocket upgrades alike) |
| `NO_REPLIES` | the websocket never replies; pushes and HTTP keep flowing; the client's own timeout decides |
| `REPLY_DELAY` | delay **each** websocket answer by `seconds=` (required); late but correct; HTTP is answered regardless |
| `AUTH_TIMEOUT` | run the auth deadline **forced**: after the deadline answer `420` and close the socket, authenticated or not |
| `LL_CODE_503`, `LL_CODE_901`, `LL_CODE_477`, `LL_CODE_423` | answer `LL Code <n>` (restarting / connection limit / invalid token / user disabled) to the next token or password command, or to the `route=` command |
| `OUT_OF_SERVICE` | push the identifier-5 out-of-service header, then close [D] |
| `ESTIMATED_HEADER` | push an **estimated** header whose exact replacement never comes, then a body of another length (the decoder's resync branch) |
| `GARBAGE_HEADER` | push `\xff` × 8: bytes that decode to no header at all |
| `TRUNCATED_BODY` | announce a body longer than the frame carries |
| `CHANGE_LAST_MODIFIED` | move `lastModified` and the version token **immediately**. The default stamp is the current one with the literal text `+1` appended (`server.py:inject`), not an incremented number — pass `last_modified=` for a stamp of your own |
| `OVERSIZED_FRAME` | push one websocket frame over the client's 5 MiB read bound (`size=` to override) |
| `HTTP_STATUS` | answer the next eligible GET — the `/ws/rfc6455` upgrade included, since the check runs before `prepare` — with `code=`, restricted to paths starting with `path=` if given. A non-`GET` is answered the `501` first and `REFUSE_CONNECTIONS` runs before both |

`Fault` carries every member, so a test that lists `Fault` and injects
each one cannot silently skip a fault added later
(`tests/testing/test_faults.py` asserts exactly that).

## Corpus replay

`FakeMiniserver.from_corpus(path)` (or `FakeMiniserverConfig(corpus=…)`,
or the factory's `create(corpus=…)`) builds a fake from a conformance
entry (`docs/corpus.md`, schema `schema/corpus-v1.json`): the entry's
`structure.json` is served when it has one, its `frames.jsonl`
`dir: "in"` frames go out after `enablebinstatusupdate` in the strict
wire form (header frame, then payload frame): a binary frame keeps the
entry's own header and payload bytes, while an inbound **text** frame is
re-framed with a generated text-table header (`server.py:_corpus_frames`,
`_text_frames`). Its **`dir: "out"` text frames** are the expectation
`assert_sent_matches_corpus()` checks against the recorded commands.
`create(config=…, corpus=…)` is refused: a silently ignored config next
to a corpus is a trap (§6.1).

Matching is on the decrypted command text, and it is an **ordered
subsequence**: `assert_sent_matches_corpus` walks the recorded commands
forward for each expected line, so extra commands the client sends
between or after the expected ones are allowed, and a missing or
out-of-order expected line fails (`server.py:assert_sent_matches_corpus`).
The entry writes the per-run hash as `{hash}` (an entry never carries a
credential), so that segment matches any hash and every other segment
must match exactly; the login command's client-uuid and info slots
(positions 7–8 of `jdev/sys/getjwt/…`) are not compared — the user and
the permission are. `commands.jsonl` records the command calls and their
wire forms for the recording step; it is not the replay expectation.

## Determinism and teardown

`FakeMiniserverConfig(seed=…)` fixes the salts, the RSA key pair and the
synthetic tokens; `clock=` replaces the fake's clock (`validUntil`,
`received_at`, certificates). Two fakes with the same seed and clock
produce byte-identical frames (`tests/testing/test_determinism.py`
compares the raw frames). `stop()` cancels every task it spawned
(including a blocking route handler) before closing, is idempotent, and
frees the port; the plugin's factory stops every fake it created
(`tests/testing/test_cleanup.py` asserts the task baseline and the freed
port).

## The integration harness

`aioloxone.testing.MiniserverHarness` / `run_harness` (testing §8,
`harness.py`, **shipped** — this is the module the old page placed at
`tests/testing/harness.py`) bind one fake to one real
`aioloxone.transport.MiniserverClient`: `run_harness(client_session=…,
config=… or fake=…, **client_options)` never opens or closes your
session, pairs the configured user's credentials, yields before
`setup()` so you can drive `connect()`/`start_updates()` yourself, and
on exit closes the client and stops every device it built or started.
This is the one place the kit meets the client; `server.py` never
imports the client, so the fake is also testable against raw aiohttp.

## Behaviours the fake models, and how we know

Every belief is tagged in the code too: [D] documented, [O] observed,
[R] reverse-engineered, [X] another implementation's behaviour, [I]
inferred, [P] kit policy. Each [I] is a named config knob plus a
live-check entry, so a hardware answer changes one line.

| Behaviour | Tag | Live check |
|---|---|---|
| Unknown io command, control or action → `Code 200`, value `"0"`; unknown command word in a modelled area, same algebra | [O] | – (settled) |
| Unknown route (outside `sys`/`sps`/`cfg`, over either carrier) → HTML `<errorcode>404`, no `LL` | [O] | – |
| `POST` (any method but GET) → `501`, still recorded | [O] | – |
| `getkey2`/`getvisusalt` never reject a user; unknown user gets SHA256 + a salt that changes per call | [O] | – |
| Plain `getjwt` → `400`; pre-auth commands outside the auth set → `400` | [D] | – |
| No auth within `auth_deadline` → `420` + close; the *number* is inferred | [D]+[I] | LC-A.5-1 |
| Token lifetime, the clamp, the synthetic token text, salt registration | [I] + [P] knobs | LC-A.5-1 |
| Plain `jdev/sps/io` write on a control marked `isSecured` is **not** refused, and changes nothing | [I] | LC-A.5-1 item 6 |
| `enablebinstatusupdate`: ack, then value table, then text table; an empty table is not announced unless `announce_empty_tables` | [I] order | LC-A.5-2 |
| Text rows carry an icon uuid; unnamed states get `DEFAULT_ICON_UUID`; a `str` rides the text table, a number the value table | [D v16 p. 21] | – |
| Keepalive answer is header identifier 6 with no body | [D] | – |
| Secured `ios`: one challenge releases exactly one command; wrong hash or none → `Code 500` | [D v16 p. 14 + I] | LC-A.5-1 |
| `checkuservisupwd`: no challenge → `401`, wrong → `500`, right → `200` | [I] | LC-A.5-1 item 5 |
| `authwithtoken` bare-JSON-string shape (knob off by default; envelope is the default) | [I] | LC-F.6-1 |
| A spent one-time key, or a hash not minted for it → `401` on that token command | [P] | LC-F.7-1, LC-F.7-3 |
| `fenc` whole-reply encryption | [O 2026-11-11] | LC-R.2a-1 |
| `?autht=` file family + `jdev/sys/info`; refusal inside HTTP 200 | [D + O LC-L.1-1] | – |
| Corpus `{hash}` matches the hash it stands for | [P] | – (docs/corpus.md) |

## Where `docs/spec/testing.md` is behind the kit

The spec is normative; these three entries no longer describe the shipped
fake, and each is stated with the code that contradicts it so the next
reader does not "fix" the code against a stale sentence. All three are
listed in `docs/rework/reports/WP-L.6.md` under "code vs spec".

- **§2, the HTTP token form.** The row says `?autht={hash}&user={user}`
  is "the **file family only**". `_http_route` also accepts it for
  `jdev/sys/info`, which is the transport §5.7 rule (`sys_info`'s row
  documents the token-form refusal live on LC-L.1-1) plus the owner
  decision of 2026-11-20. The spec row predates the `sys_info` read.
- **§3, `initial_tables`.** The row says a daytimer or weather table
  "carries **no entries** today … so no test can drive a non-empty
  identifier-4 or identifier-7 event end to end yet". `push_weather`
  sends a live identifier-7 record and a kit scenario asserts the
  consumer receives it as a `WeatherEvent`, and a corpus's `dir: "in"`
  frames replay any table. What is still true: no config knob holds a
  daytimer or weather table, so the *initial* tables carry none.
- **§3, `ll_code_401`.** The row says the count and the clock run "from
  the moment the knob is set". That holds for the knob the constructor
  received, whose window starts when the fake is built; `_token_refusal`
  notices a knob assigned later only when the next token or password
  command arrives, and restarts `_ll401_since` then — so for a
  reassignment the window starts later than the assignment, never
  earlier.

## Limits

Plain HTTP only (no TLS: a self-signed variant would mean an
`SSLContext`, which library code never builds — AGENTS.md rule 5). No
statistics or Audioserver endpoints: both extend `add_handler` rather
than the core. No UDP discovery.

The fake keeps **no daytimer or weather data of its own**
(`server.py:_table`): those tables have no entries, so the initial
`enablebinstatusupdate` exchange carries a value table and a text table —
`initial_tables` defaults to those two — and nothing for identifier 4 or
7. Listing 4 or 7 in `initial_tables` with `announce_empty_tables` on
announces them **header only**, one eight-byte frame and no body
(`server.py:_table_frames`, measured). Weather reaches a consumer two ways, neither of
them a stored table: `push_weather(entry)` sends one live identifier-7
delta, and a corpus built with `dir: "in"` table frames replays those
frames verbatim after `enablebinstatusupdate` (`_corpus_frames`), so a
recorded daytimer or weather table can be driven end to end from a
corpus even though no config knob holds one.
