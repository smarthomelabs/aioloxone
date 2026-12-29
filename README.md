# aioloxone

Async, typed Python client library for the Loxone Miniserver (Gen 1, Gen 2,
Go, Compact): framing, authentication, a push API over the websocket, a typed
structure model, and the client session your application owns.

## What is in 0.3.0

The library, end to end: the sans-I/O protocol layer, the transport over your own
`aiohttp.ClientSession` (supervisor, backoff, keepalive watchdog, close-code
policy, secured-command queue, token persistence), the typed structure and
control model, the fake Miniserver test kit with an in-memory `FakeClient`, and a
read-only command line.

The public API is still settling before 1.0, so a 0.x minor release can break it.
[`CHANGELOG.md`](CHANGELOG.md) lists every breaking change first, with what to
change.

Requirements: Python ≥ 3.13. Runtime dependencies: `aiohttp` and
`cryptography`, nothing else (see `docs/decisions/A.1-dependency-set.md`).

The first consumer is the Home Assistant integration *Loxone Miniserver*
(`loxone_miniserver`), which contains no protocol code of its own.

## Install

```bash
pip install aioloxone
```

## Testing against a fake Miniserver

`aioloxone.testing` ships a fake Miniserver — a real loopback aiohttp device that
performs the key exchange, the token machine, the secured commands, the binary
tables and the faults — plus a harness that binds it to a client. Both are
documented in [`docs/testing/fake-miniserver.md`](docs/testing/fake-miniserver.md),
with the normative rules in `docs/spec/testing.md`.

The fixtures are **opt-in**. Installing `aioloxone` registers no `pytest` plugin,
so the library never joins a test run you did not invite it to; name the module
in your own `conftest.py`:

```python
# conftest.py
pytest_plugins = ["aioloxone.testing.pytest_plugin"]
```

| Fixture | Gives |
|---|---|
| `fake_miniserver_config` | the config `fake_miniserver` starts with; override it to steer one test |
| `fake_miniserver` | a running fake on `127.0.0.1`, stopped on teardown |
| `fake_miniserver_factory` | more devices, all stopped on teardown |
| `miniserver_client_session` | the test's `aiohttp.ClientSession`, overridable, and the kit's prefix keeps your own `client_session` intact |
| `miniserver_harness` | the fake bound to a connected client, already through `connect()` and `start_updates()` |

The kit's async fixtures are declared with `pytest_asyncio.fixture`, so they work
in pytest-asyncio's default *strict* mode as well as in `auto`.

## Command line

`aioloxone` ships a read-only command line (`python -m aioloxone`, and the
`aioloxone` console script): `raw`, `pretty`, `web`, `info`, `discover` and
`record`. No subcommand sends a control command; the password comes from
`LOXONE_PASSWORD` or a prompt, never from the command line. `record` writes
an anonymised, redacted corpus entry. Keep the entry local, review it before
voluntary sharing, and never commit a hardware recording. See [`docs/cli.md`](docs/cli.md).

```bash
export LOXONE_PASSWORD=…
python -m aioloxone pretty --host miniserver.local --username reader
```

## Trademark

Loxone and Miniserver are trademarks of Loxone Electronics GmbH. This project
is not affiliated with, endorsed by or supported by Loxone.

## Acknowledgements

aioloxone is an independent implementation, written from Loxone's published
protocol documentation. Thanks to the PyLoxone community for years of work
on Loxone support in Home Assistant. How the code base was rebuilt is
recorded in [docs/provenance/AUDIT.md](docs/provenance/AUDIT.md).

## Licence

Apache License 2.0 — see [LICENSE](LICENSE) and [NOTICE](NOTICE).
