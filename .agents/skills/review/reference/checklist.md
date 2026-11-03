# Review checklist

Tick each item that the diff touches. Each failing item is a finding in the output format of
`SKILL.md`.

## Correctness

- [ ] Every new branch handles the reply shapes of the LL algebra (`code`/`Code`, bare JSON,
      HTML 404) where it parses Miniserver replies.
- [ ] Writes are confirmed by read-back; no state is assumed from a command or a `Code 200`.
- [ ] Time values use the correct base (2009 UTC, 2009 local, Unix s, Unix ms, since midnight).
- [ ] Units, device classes and state classes match the control's format/details.
- [ ] Unknown control types and missing optional states are tolerated (no `KeyError` on a
      real structure file).
- [ ] Reconnect: new state is reset or re-synced after `enablebinstatusupdate`.
- [ ] Error paths raise the documented exception type (`LoxoneConnectionError`,
      `LoxoneAuthError`, `LoxoneCommandError`, `LoxoneUnsupportedError`), never bare
      `Exception`; `try` blocks are small; no bare `except`.

## Async and thread safety

- [ ] No blocking call in the event loop: file I/O, `time.sleep`, building an `SSLContext`,
      synchronous hashing of large payloads, synchronous imports.
- [ ] No loop API (`create_task`, `async_create_background_task`, futures) called from a
      thread. In the integration, plain `def` service and entity handlers run in the
      executor; they must hop to the loop (`hass.add_job`, `run_coroutine_threadsafe`) or be
      `async def`.
- [ ] Callbacks are not awaited unless they are coroutine functions (`inspect.iscoroutinefunction`).
- [ ] Every created task is owned (stored or tracked by the entry) and cancelled on close/unload.
- [ ] Callbacks registered in setup are removed in teardown (symmetric lifecycle).

## Secrets and privacy

- [ ] No password, token, JWT, key, salt, HMAC, visu password, serial, MAC, IP, hostname,
      user name or NFC `lastcode`/`lasttag`/`events` in logs, exceptions, `__repr__`,
      events, diagnostics, test fixtures, docs or CHANGELOG.
- [ ] New log lines use `%s` arguments (no f-strings) and go through `redaction.py` when
      they include commands or replies.
- [ ] Auth replies stay out of state callbacks.
- [ ] Integration: diagnostics redaction list covers any new field; a snapshot test pins it.

## Protocol evidence

- [ ] Each new command word, argument order, state key or code meaning carries a tag and
      matches skill `loxone-protocol`.
- [ ] [I]/[X]/[R] behaviour sits behind a named helper with an `LC-<n>` entry in
      `LIVE-CHECKS.md`; dependent tests say `unverified (LC-<n>)`.
- [ ] No state or command from the "fiction both ways" list.

## Tests

- [ ] Each bug fix has a regression test, and the PR text states the non-vacuity proof
      (defect reintroduced, test failed, with the failure line).
- [ ] aioloxone: protocol behaviour is tested against `FakeMiniserver` or recorded frames,
      not by mocking `aiohttp`.
- [ ] Integration: tests use the real `hass` fixture; services are called through
      `hass.services.async_call(..., blocking=True)`; assertions check observable state,
      registry entries or the fake Miniserver's received commands, not mock call counts on
      HA APIs.
- [ ] Hardware semantics in expected values are confirmed by a live check or marked
      unverified.
- [ ] Files under `tests/fixtures/recorded/` are added, never modified; new captures have a
      `meta.json` and are redacted.
- [ ] Coverage stays above 95 % per module; integration `config_flow.py` and
      `diagnostics.py` at 100 %.

## Home Assistant (integration only)

- [ ] No protocol code in the integration package (`ha-loxone-miniserver`); no workaround for an
      aioloxone bug.
- [ ] Unique_id formats and device identifiers unchanged, or changed with a migration and a
      migration test (takeover contract, skill `takeover-migration`).
- [ ] `has_entity_name`, `translation_key`, no hard-coded English, no `_attr_icon`, no code
      that sets `entity_id`.
- [ ] Exceptions raised to users carry `translation_domain`/`translation_key`; config-flow
      errors map to `cannot_connect`/`invalid_auth`/`unknown` (only `unknown` logs).
- [ ] No API on the deprecation calendar in skill `ha-integration-dev` (e.g. `via_device`,
      dict access to `DeviceInfo`, update listener plus reload helpers, missing `step_id`).
- [ ] Every platform module defines `PARALLEL_UPDATES`.
- [ ] `quality_scale.yaml` changes verified rule by rule (skill `ha-quality-scale`).

## Library (aioloxone only)

- [ ] No `homeassistant` import; `protocol/` has no I/O, clock or asyncio import.
- [ ] No `aiohttp.ClientSession()` or `ssl.create_default_context()` created by the library.
- [ ] Public API typed; `mypy --strict` clean; no PEP 758 `except A, B:` (ruff target py313).
- [ ] No new runtime dependency without the owner's approval in the PR.

## Process

- [ ] `## Unreleased` in `CHANGELOG.md` has a line for each user-visible change, in the
      project voice.
- [ ] No AI attribution trailers in any commit (`Co-Authored-By:`, `Assisted-by:`); no
      `Signed-off-by` added by an agent (the human signs off for the DCO); AI help is
      disclosed in the PR description.
- [ ] The PR is one topic; no mass reformatting or speculative refactors mixed in.
- [ ] `AGENTS.md` edits are followed by `uv run python scripts/sync-agent-files.py` (the
      generated `.github/copilot-instructions.md` matches).
