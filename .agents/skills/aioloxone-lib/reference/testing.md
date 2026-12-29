# Testing aioloxone

## Layout

```
tests/protocol/      pure unit tests: bytes in, typed values out (no event loop needed)
tests/model/         structure → Control[T], semantics helpers
tests/transport/     client against FakeMiniserver: auth, reconnect, close codes, token refresh
tests/conformance/   the conformance suite (also run against other implementations' fixtures)
tests/fixtures/recorded/<capture-id>/   existing immutable evidence; new recordings stay local
tests/fixtures/structure/               small hand-made structure files, each tagged synthetic
tests/meta/          agent-file sync test
```

## Rules

1. **Never a real host.** Tests use `aioloxone.testing.FakeMiniserver` (aiohttp test server
   that performs the key exchange, token auth and binary framing) or recorded frames. Tests
   needing hardware do not exist; that is what `LIVE-CHECKS.md` is for.
2. **Do not mock `aiohttp`** or patch transport internals. The fake speaks the same stack the
   client uses, so reconnect, close-code and token paths are exercised for real.
3. **Recorded evidence beats hand-written data.** Existing captures under
   `tests/fixtures/recorded/` are immutable evidence; new hardware recordings
   stay local and are reviewed before voluntary sharing. Hand-made structure
   files are marked `synthetic` in their name and never claim a state or
   command that is not [D] or [O].
4. **Immutable fixtures.** Leave existing evidence untouched. Keep all new hardware
   recordings outside the repository and add only synthetic test cases.
5. **Freeze time** with an injected clock (protocol) or `freezegun`/loop time control
   (transport) for token expiry and backoff; no `sleep` in tests.
6. **Non-vacuity.** For every regression test: reintroduce the defect (revert the fix or flip
   the helper), run the test, see it fail, restore. Paste the failing assertion line into the
   PR text under "Non-vacuity".
7. **Coverage** above 95 % per module (`uv run pytest` enforces the per-module gate in CI);
   untestable lines need a reason in a `# pragma: no cover` comment.
8. Fully annotate test functions (mypy runs on `tests/` too).

## Recorded capture format (shared with loxstudio)

```
tests/fixtures/recorded/<capture-id>/
  meta.json      {"firmware": "17.2.8.28", "miniserver_type": "gen1", "date": "YYYY-MM-DD",
                  "source": "<contributor handle>", "redaction": "aioloxone-redact <version>",
                  "actions": "what was done during the capture, e.g. armed the Alarm block from the app"}
  LoxAPP3.json   redacted structure file
  frames.jsonl   one frame per line:
                 {"dir": "in"|"out", "t": <monotonic seconds>, "kind": "text"|"header"|"binary",
                  "payload": "<text>" | "<base64>"}
```

Create captures with the CLI's recorder (read-only session, redaction applied on write); the
contributor runs it, never an agent against a real host. New hardware recordings stay outside
the repository; the format above describes existing immutable evidence, not a commitment to
commit them.

## Conformance suite

Each item is one test module, parametrised over recorded captures where they exist:

| Area | Asserts |
|---|---|
| Keepalive | `keepalive` every 30 s; socket declared dead after 90 s without a frame; reconnect follows |
| Framing | header → payload sequencing; estimated-size headers; out-of-service header; truncated records warn, not crash |
| Binary tables | value, text (4-byte padding), daytimer and weather tables decode to the expected typed values |
| Auth | getkey2 SHA1 and SHA256 paths; encrypted getjwt; 401 vs fabricated-salt discrimination; 477 → reauth |
| Token refresh | refresh at `min(0.9 × remaining, 1 day)`; no kill after a failed refresh; persistence callback on every change |
| Reconnect | backoff bounds and jitter; `close()` latch respected during backoff; state re-sync after reconnect |
| Close codes | 4003/4006 fatal (`LoxoneAuthError`, no retry); 4004/4005/4007/4008 per policy |
| LL algebra | `code`/`Code` spellings, bare JSON, HTML 404, `Code 200` + `"0"` never marks a write confirmed |
| Secrets | no secret from a known-secret fixture appears in logs, `repr()` or callbacks |

## Commands

```bash
uv run pytest                                # everything, with coverage gate
uv run pytest tests/conformance -q           # conformance only
uv run pytest tests/protocol/test_tables.py::test_text_table_padding -x
uv run pytest -m "not slow" -x -q            # the fast subset prek runs
```
