# WP-A.5: Fake Miniserver test kit

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.5-fake-miniserver` off `main` |
| Depends on | WP-A.3, WP-A.4 (merged) |
| Runs in parallel with | WP-A.8 … A.12 (file-disjoint) |
| Size | M (≈ 2 days) |
| Owner | none |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.5 -b wp/A.5-fake-miniserver main
cd ~/github/wt/aioloxone-A.5
```

Read first: `AGENTS.md`, `tests/AGENTS.md` (if present),
`.agents/skills/loxone-protocol/SKILL.md`, `.agents/skills/aioloxone-lib/SKILL.md`,
`docs/contract.md`, `docs/corpus.md`, `docs/protocol/framing.md`,
`docs/protocol/auth.md`, and

- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/04-loxone-protocol-and-features.md` §2.1–§2.8, §2.12
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/01-current-state-audit.md` §2.4 (why the fork's harness patched seven methods), §6.2 ("wire-level fake Miniserver")
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/07-platinum-gap-audit.md` §5.1 (coverage of reconnect/token paths), §6 last rows
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/02-ha-best-practices.md` §3 ("The library has its own test suite, against a fake Miniserver")

## Goal

A wire-level fake Miniserver, shipped in the package as
`aioloxone.testing`, that the library's tests **and** the integration's
tests (B.3 onwards) use instead of mocks:

1. It speaks real HTTP and a real websocket over aiohttp: the bootstrap
   endpoints, the RSA/AES key exchange, token auth, encrypted commands,
   secured commands, `enablebinstatusupdate` with initial tables, deltas and
   keepalive.
2. It models the LL algebra honestly: unknown commands answer `Code 200`
   with value `"0"`, so tests cannot mistake a reply for a successful write.
3. It can inject every fault the supervisor (A.7) must handle.
4. It can replay a corpus entry (A.2 format) and record what the client sent.

## Inputs

### Port from (fork at `d266d8e`)

There is no fake server in the fork; the closest material, paths relative
to `/Users/alexandergeeraerts/github/PyLoxone/`:

- `tests/conftest.py:84-205`: `mock_connection` with `feed(uuid, value)`,
  `drop()` and `sent` (the *interface* the integration tests liked; keep
  those names on the fake so B.3 can offer the same helpers).
- `tests/test_connection_lifecycle.py` (543), `tests/test_reconnect.py`
  (396), `tests/test_tls_configuration.py` (118): the scenarios they
  simulate with patches become fault-injection switches here.
- `custom_components/loxone/pyloxone_api/connection.py:2127+`
  (`_websocket_event`): the replies the client expects, per command.

### Research

R4 §2.4 is the bootstrap order the fake must serve. R4 §2.8 lists the
codes. R4 §2.12 the `/jdev/sys/info` XML children (`Version`,
`ContentVersion`, `Boot`, `Load`, `IP`, `Name`; children `WatchdogWarnings`,
`RebootReason`, `SDerrors`, `MaxHeap`, …).

### Code from earlier WPs

A.2: `testing/corpus.py`, the corpus format. A.3: `protocol/framing.py`,
`tables.py`, `ll.py`. A.4: `protocol/crypto.py`, `commands.py`, `auth.py`
(use the same primitives on the server side; the server needs the RSA
private key and AES decryption).

## Deliverables

- `src/aioloxone/testing/__init__.py`: public `FakeMiniserver`,
  `FakeMiniserverConfig`, `Fault`, `SentCommand`, `run_fake_miniserver`
  (async context manager that binds `127.0.0.1:<free port>`).
- `src/aioloxone/testing/server.py`: `FakeMiniserver` built on
  `aiohttp.web.Application`:
  - **HTTP**: `GET /jdev/cfg/apiKey` (`snr`, `version`, `key` hex,
    `httpsStatus`, `local`, `isInTrust`), `GET /jdev/cfg/api`
    (`hasEventSlots`), `GET /jdev/sys/getPublicKey` (SPKI inside
    CERTIFICATE markers on **one line**, as [O]), `GET /data/LoxAPP3.json`
    (the configured structure; `lastModified` settable), `GET
    /jdev/sps/LoxAPPversion3`, `GET /jdev/sys/info` (XML, configurable
    counters), `GET /jdev/sps/io/{uuid}/{cmd}` (same handler as the
    websocket), every other path → HTML `<errorcode>404` (R4 §2.8). `POST`
    → 501. HTTP basic auth checked against the configured user.
  - **Websocket** `/ws/rfc6455`: `jdev/sys/keyexchange/{b64}` (RSA
    decrypt, store session key/IV), `jdev/sys/enc/…` and `fenc` decryption
    with salt bookkeeping, `getkey2/{user}` (`code` lowercase, JSON object
    dialect; `hashAlg` configurable per user, SHA256 and a fresh salt for
    unknown users, reproducing the [O] pitfall), `getjwt` (rejects plain
    with 400), `authwithtoken`, `refreshjwt`, legacy `refreshtoken/`,
    `checktoken`, `killtoken` (records), `getvisusalt` (invents a salt for
    any user [O]), `jdev/sps/ios/{hash}/{uuid}/{cmd}` (500 on wrong
    code), `jdev/sps/io/{uuid}/{cmd}` (recorded; reply per the LL algebra;
    `Code 200` + `"0"` for unknown commands), `enablebinstatusupdate`
    (sends the initial value, text, daytimer and weather tables as
    header + body frames), `keepalive` (header identifier 6), and an
    authentication deadline (no auth within N seconds → `420` and close).
  - **State**: a `states: dict[str, float | str]` store;
    `push(uuid, value)` sends a delta table (value or text by type);
    `echo` rules (`echo(uuid, action, state_uuid, value)`) so a command can
    produce a state change, for read-back tests; `sent: list[SentCommand]`
    with decrypted command text, `secured`, timestamps.
  - **Faults** (`Fault` enum + `inject(fault, **kw)`): close with a code
    (4003, 4004, 4005, 4006, 4007, 4008, 1011, 1000), stall (stop sending,
    keep the socket open: half-open), drop TCP without close frame, `420`
    auth timeout, LL `503` restarting, LL `901` slots full, LL `477`,
    out-of-service header then close, estimated header before the exact one,
    reply delay, refuse the next N connections, change `lastModified`.
  - **Handler registry**: `add_handler(prefix: str, fn)` for HTTP and
    websocket command prefixes, so later modules (`testing/statistics.py`
    in A.13, `testing/audioserver.py` in A.14) extend the fake without
    editing this file.
  - **Corpus replay**: `FakeMiniserver.from_corpus(path)` serves the
    corpus `structure.json`, sends `frames.jsonl` "in" frames in order
    after `enablebinstatusupdate`, and keeps "out" frames as expectations
    (`assert_sent_matches_corpus()`).
- `src/aioloxone/testing/pytest_plugin.py`: fixtures `fake_miniserver`
  (function scope, started on a free port, structure from a parameter or
  the synthetic default), `fake_miniserver_factory`. Register as a pytest
  plugin through an entry point `pytest11 = { aioloxone = "aioloxone.testing.pytest_plugin" }`
  so the integration gets it by installing `aioloxone`; the plugin must not
  import pytest at package import time (only in the plugin module).
- `src/aioloxone/testing/structures.py`: a small synthetic default
  structure (msInfo, one room, one category, a `Switch`, a `Dimmer`, an
  `InfoOnlyAnalog`, a text state) built in code, no copied data.
- `tests/testing/`: self-tests that drive the fake with **raw** aiohttp
  clients and the A.4 primitives (not with the future client): full key
  exchange and login, token reuse, encrypted command, secured command good
  and bad code, keepalive, every fault, replay of `tests/corpus/sample-minimal`.

## Semantics and evidence

The fake encodes protocol beliefs; each one carries a tag in its docstring
and is listed in `docs/testing/fake-miniserver.md`:

| Behaviour modelled | Tag | Source | Live check |
|---|---|---|---|
| Unknown io command → `Code 200`, value `"0"` | O | R4 §2.8, loxone-mac live README §2 | – (settled) |
| Unknown route → HTML `<errorcode>404`, no LL | O | R4 §2.8 | – |
| `getvisusalt`/`getkey2` never reject a user; unknown user gets SHA256 + changing salt | O | R4 §2.5 pitfall | – |
| `POST` → 501 | O | R4 §2.1 | – |
| Plain `getjwt` → 400 | D | R4 §2.5 | – |
| No auth within a few seconds → 420 + close | D | R4 §2.1 | LC-A.5-1 (how many seconds? read-only: open a socket on the house and wait; owner, optional) |
| 4004/4005/4007/4008 closes | D | R4 §2.8 | – |
| `enablebinstatusupdate` sends value, text, daytimer, weather tables in that order | I | R4 §2.4 step 6 (order not documented) | LC-A.5-2 (order and count of initial tables on the house; read-only capture with A.15 `record`) |
| Keepalive reply is header identifier 6 with no body | D | R4 §2.1 | – |

## Tests

- Self-tests per endpoint and per fault as listed above; each asserts both
  what the client receives and what the fake recorded.
- A determinism test: two runs with the same seed produce byte-identical
  frames (inject `random` for salts and keys).
- A cleanup test: after the context manager exits there are no open
  sockets or pending tasks (`asyncio.all_tasks()` diff).
- **Non-vacuity proof:** make the fake answer unknown commands with `Code
  404`, accept a plain `getjwt`, skip the out-of-service header, and send
  the keepalive with a body; each must break named self-tests. Record in
  the commit bodies.

## Documentation

- `docs/testing/fake-miniserver.md`: how to use it from the library and
  from the integration (fixture names, `push`, `echo`, `sent`, faults,
  replay), and the table of modelled behaviours with tags.
- `CHANGELOG.md` `## Unreleased`; `LIVE-CHECKS.md`: LC-A.5-1, LC-A.5-2.

## Out of scope

The client (A.6), statistics endpoints (A.13), Audioserver (A.14), TLS
(the fake runs plain HTTP; a TLS variant with a self-signed certificate is
optional if cheap and needs no blocking `SSLContext` creation inside the
event loop).

## Rules

- The fake is test code shipped in the package; it must still be typed and
  covered (> 95 %), and it must never listen on anything but `127.0.0.1`.
- No real structure data; synthetic only.
- Do not push, tag, publish, open PRs or issues. Do not contact the live
  Miniserver or Home Assistant; no `mcp__loxone__*` tools.
- Conventional commits (`feat(testing): …`), ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```
  No `Signed-off-by`.

## Verification

```
cd ~/github/wt/aioloxone-A.5
uv sync --locked --all-extras
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
uv run prek run --all-files
uv run python -c "import aioloxone.testing as t; print(t.FakeMiniserver)"   # importable without pytest
```

## Report

README §4.8, plus: the list of faults and endpoints implemented, anything
in R4 the fake could not model and why, and how the integration will load
the pytest plugin.
