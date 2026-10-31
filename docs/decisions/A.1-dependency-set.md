# ADR A.1: runtime dependency set and Python floor

- Status: accepted — recorded by WP-A.1 on 2026-10-31. Decisions **D5** and
  **D6** were unanswered at run time, so this ADR records the recommended
  defaults from `docs/rework/prompts/README.md` §5; the owner overrules it by
  editing this file and `pyproject.toml` in one PR.
- Affects: `pyproject.toml`, `.pre-commit-config.yaml`, CI.

## Context

`aioloxone` will be the protocol library behind the Home Assistant
integration `loxone_miniserver`, and will also serve non-HA consumers (CLI,
loxone-mcp, bridges). Home Assistant's quality scale rule
[`inject-websession`](https://contributors.home-assistant.io/core/quality-scale/inject-websession/)
requires that a library accept Home Assistant's `aiohttp.ClientSession` for
all HTTP. The predecessor (PyLoxone fork, research R1/R7) used `websockets`
for the long-lived connection and `pycryptodome` for crypto, built its own
`SSLContext`, and therefore could not ride HA's session or its shipped
wheels.

The Python floor must cover both consumer groups: the Home Assistant
integration (HA ships 3.13/3.14) and standalone CLIs (loxone-mcp).

## Decision

1. Runtime dependencies are exactly **`aiohttp>=3.11`** and
   **`cryptography>=44`**, as floors, not pins (this is a library; exact
   resolution belongs in `uv.lock`).
   - The websocket runs over the caller's session (`session.ws_connect`), so
     **`websockets` is not used** (R7 §6: same frame delivery model, close
     codes read from `ws.close_code`, fake Miniserver shares the stack via
     `aiohttp.test_utils`).
   - Crypto (AES-CBC, RSA PKCS#1 v1.5, HMAC-SHA1/SHA256) uses
     **`cryptography`**, so **`pycryptodome` is not used**; Home Assistant
     already ships `cryptography`, so this adds no extra wheel (R7 §6).
2. **Python floor 3.13** (`requires-python = ">=3.13"`), the recommended
   D5. The integration targets 3.14 like HA core, but the library stays
   usable from 3.13 consumers.
3. **Ruff `target-version = "py313"` on purpose.** With `py314`,
   ruff ≥ 0.15 rewrites `except (A, B):` into the PEP 758 form
   `except A, B:` on every run — a `SyntaxError` below 3.14 — which would
   silently pin the interpreter below the declared floor. Targeting 3.13
   keeps the parenthesised form and makes the 3.14-only form a lint error
   (fork `ruff.toml` comment, R9 §6.2). Never write `except A, B:` here.
4. Dev group: `pytest`, `pytest-asyncio` (chosen over `pytest-aiohttp`;
   `asyncio_mode = "auto"` is the standard mechanism — A.5 may add
   `pytest-aiohttp` later with owner approval), `pytest-cov`, `freezegun`,
   `mypy`, `ruff` pinned equal to the prek hook, `prek`.

## Consequences

- The library must never create a `ClientSession` or an `SSLContext`; the
  caller owns those (AGENTS.md rule 5). This is now structurally enforced:
  no `websockets` import is possible.
- Crypto code uses one backend only; no dual-backend shims.
- Every 3.13/3.14 matrix cell in CI keeps the floor honest.
- Adding any runtime dependency requires the owner's approval in the PR
  (skill `aioloxone-lib` rule 7).

## Links

- `docs/rework/research/07-platinum-gap-audit.md` §2.1 (`dependency-
  transparency`), §5.2, §6 (`inject-websession`: from websockets to aiohttp)
- `docs/rework/research/09-ai-coding-setup.md` §6.2 (ruff target)
- `docs/rework/prompts/README.md` §5 (decisions D5, D6)
- fork config: `PyLoxone@d266d8e:ruff.toml` (py313 rationale comment)
