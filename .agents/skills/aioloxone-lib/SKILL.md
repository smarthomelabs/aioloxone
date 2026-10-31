---
name: aioloxone-lib
description: "How the aioloxone library is built: sans-I/O protocol core, asyncio transport over a caller-owned aiohttp session, typed control model, error hierarchy, logging and redaction, fake-Miniserver tests, typing and dependency policy. Use whenever you write, change, test or review code under src/aioloxone/ or tests/ in the aioloxone repository."
license: Apache-2.0
metadata:
  version: "1"
  owner: aioloxone maintainers
---

# aioloxone library

Async, typed Python client for the Loxone Miniserver. Consumers: the `loxone_miniserver` Home
Assistant integration, the CLI, other tools. Protocol facts live in skill `loxone-protocol`;
this skill is about how the code is built.

## Layers (dependency direction is downward only)

| Package | May import | Must not |
|---|---|---|
| `src/aioloxone/protocol/` — framing, LL envelopes, value/text/daytimer/weather tables, AES/RSA key exchange, token/JWT state machine, command builders | stdlib (`struct`, `uuid`, `dataclasses`, `hashlib`, `hmac`), `cryptography` | `asyncio`, `aiohttp`, sockets, files, `time`/`datetime.now()` (pass the clock in), logging side effects, `homeassistant` |
| `src/aioloxone/model/` — structure → `Control[T]` per Loxone type, typed states and commands, semantics helpers | `protocol` | I/O, `homeassistant` |
| `src/aioloxone/transport/` — session over the injected `aiohttp.ClientSession`, supervisor (backoff 1→300 s, jitter 0.5–1.0), keepalive watchdog (30 s / 90 s), close-code policy, secured-command FIFO (30 s expiry), token persistence callback | `protocol`, `model`, `asyncio`, `aiohttp` | `homeassistant`, creating sessions or SSL contexts |
| `src/aioloxone/extras/` — statistics, audioserver, intercom on the same session/auth | all above | a second connection to the Miniserver |
| `src/aioloxone/testing/` — `FakeMiniserver` (aiohttp test server), recorded-frame replayer | all above, `aiohttp.test_utils` | real network |
| `src/aioloxone/cli.py`, `src/aioloxone/redaction.py` | all above | sending commands (the CLI is read-only) |

A protocol function takes bytes/str/values and returns typed results or raises; the
transport feeds it frames and performs the I/O it asks for. That is what makes protocol code
testable from recorded frames without a socket.

## Rules

1. No `homeassistant` import anywhere (`src/`, `tests/`). Integration concerns (entities,
   translations, config entries) do not exist here.
2. `mypy --strict` clean, `py.typed` shipped, every public name annotated. Use dataclasses
   (`frozen=True, slots=True, kw_only=True`) for models; no `Any` in public signatures.
3. All HTTP and the websocket go through the caller's `aiohttp.ClientSession`; the SSL
   context (or `ssl=False`) is passed in by the caller. Contract details:
   [reference/api-contract.md](reference/api-contract.md).
4. The library owns reconnection, token refresh, keepalive and re-sync. Consumers see
   `subscribe_connection` callbacks, never raw socket errors.
5. Errors end in the `LoxoneError` hierarchy; logging and redaction rules in
   [reference/errors-and-logging.md](reference/errors-and-logging.md).
6. Ruff targets **py313 on purpose**: with py314 the formatter rewrites `except (A, B):` to
   the PEP 758 form `except A, B:`, a SyntaxError below 3.14. Python floor is 3.13. Never
   write `except A, B:`; never change `target-version`.
7. Dependencies: floors with `>=` in `pyproject.toml`, exact resolution in `uv.lock`. Runtime
   deps are `aiohttp` and `cryptography` only; no `websockets`, no `pycryptodome`. No new
   runtime or dev dependency without the owner's approval in the PR.
8. Inferred Miniserver behaviour goes behind a named helper in `model/` or `protocol/` with an
   `LC-<n>` entry (skill `live-check`).

## Tests

Details: [reference/testing.md](reference/testing.md). In short: protocol code is tested
from bytes and recorded frames; transport and client behaviour against `FakeMiniserver`;
never mock `aiohttp` internals; never a real host. Coverage above 95 % per module. Every bug
fix gets a regression test plus a non-vacuity proof in the PR text.

## Commands

```bash
uv sync                                 # install from uv.lock
uv run pytest                           # full suite, coverage gate
uv run pytest tests/protocol -x -q      # one area
uv run mypy                             # strict, config in pyproject.toml
uv run ruff check --fix . && uv run ruff format .
uv run prek run --all-files             # everything CI's lint stage runs
```
