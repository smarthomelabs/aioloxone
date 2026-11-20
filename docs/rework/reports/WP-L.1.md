# WP-L.1 — report: `fetch_file` and `sys_info`

| | |
|---|---|
| Package | WP-L.1 — the two §5.7 device reads the integration cannot build itself |
| Branch | `wp/L.1-fetch-file-sys-info`, off `main` at `b9b5ac2` |
| Worktree | `~/github/wt/L.1/aioloxone` |
| Written | `src/aioloxone/transport/reads.py` (new), `src/aioloxone/transport/session.py`, `src/aioloxone/contract.py`, `src/aioloxone/testing/server.py`, `tests/transport/test_reads.py` (new), `tests/testing/test_kit_scenarios.py`, `tests/test_contract.py`, `docs/transport.md`, `CHANGELOG.md`, this report |
| Not written | `docs/spec/`, `docs/contract.md`, `LIVE-CHECKS.md`, `tuning.py` (`MAX_FETCH_BYTES = 8 MiB` was already there), any device on the network |
| Gate | CG-F12-3, CG-G10-11 — both implemented; `docs/contract.md` already lists both operations, `tests/test_contract.py` now pins them as `MiniserverSession` members |
| Evidence | transport §5.7/§6.4/§9.1, auth §3.2/§4.4a/§7.6 [D], `/jdev/sys/info` [O R4 §2.12]; **LC-F.12-5 open** (see §5) |
| Coverage | `reads.py` 100.00 % (119 statements); the per-module gate passes |

Commits, oldest first:

| commit | subject |
|---|---|
| `c6c813f` | transport: read device files and sys_info over plain HTTP |
| `b721d19` | testing: the fake serves device files and sys_info |
| `ea16ba5` | docs: the two device reads in the transport doc and the changelog |
| *(this report)* | docs(rework): report WP-L.1 |

---

## 1. What was built

**`fetch_file(path) -> (body, content_type)`** (`transport/reads.py`, session
method delegating to it). Two plain-HTTP GETs on the caller's injected session
against the adopted dial target: `jdev/sys/getkey` for a fresh one-time key
(auth §4.4a, HTTP carrier), then the file on
`{path}?autht={tokenHash}&user={user}` with `tokenHash = HMAC-{hashAlg}(key,
token)` (auth §3.2) under the algorithm persisted with the token
(`TokenData.hash_alg`). Plain, never `enc` — the file family is not
encryptable (auth §7.6). The URL assembly lives in **`file_fetch_url` alone**:
the single flip point while **LC-F.12-5** is open.

* Bound: a body above `MAX_FETCH_BYTES` (8 MiB) is refused **before it is
  read** — declared `Content-Length` first, one bounded streaming read
  (`read(max_bytes + 1)`) for a missing or lying length — both as
  `LoxoneProtocolError(reason="oversize-body")` (transport §5.7, §6.4).
* Logging: the URL carries a credential, so it and the raw path reach no log
  record; the one line a refused read writes is transport §9.1's — route word
  (leading path segment, identifying segments dropped) and byte count. There
  is no success log line at all.
* Errors: HTTP status → the §3.6 table via the existing `http_error`;
  timeouts and transport failures are wrapped at the module boundary.

**`sys_info() -> str`**: raw `GET jdev/sys/info`, decoded UTF-8 (never
`utf-8-sig`) so a BOM survives; no parsing, no size cap, no polling
(contract row `sys_info()`, [O R4 §2.12]).

**The fake** (`testing/server.py`): `fake.add_file(path, body,
content_type=...)` (or `config.files`) registers a file that the `?autht=`
token form serves after a valid token — an invalid token stays refused, the
structure is never served here (testing §3.4). `fake.set_sys_info(text)` (or
`config.sys_info_text`) sets `/jdev/sys/info`; the default answer is a fixed
synthetic XML tree **with a UTF-8 BOM**, the shape the reference parser
expects. `jdev/sys/info` is served ungated like the other sys endpoints —
see §5. An unregistered `?autht=` path falls through to the command handlers,
so every pre-existing HTTP test keeps its meaning.

## 2. Spec citations

| Behaviour | Citation | Tag |
|---|---|---|
| getkey-then-`?autht=` file family, HMAC under the token's algorithm | auth §3.2, §4.4a, §7.6 (v16 p. 26), transport §5.7 | D |
| non-encryptable file family (plain, never `enc`) | auth §7.6 | D |
| `sys_info` raw text, BOM, no library parsing | docs/contract.md `sys_info()` row; R4 §2.12 | O |
| error classes from the status table | transport §3.6 (`http.HTTP_STATUS_ERRORS`) | D |
| oversize refusal word `oversize-body` | CG-G10-8 refusal-word table | D |
| log line: route word + byte count, never the URL | transport §9.1 | D |
| every generation accepts the token form on non-`/jdev` routes | **LC-F.12-5 — unobserved** | I |

## 3. Tests and non-vacuity

23 tests in `tests/transport/test_reads.py` (real loopback `aiohttp` servers,
no mocks; small `max_bytes`/`request_timeout` overrides instead of 8 MiB),
3 in `tests/testing/test_kit_scenarios.py` (harness end-to-end through the
fake's autht check), 2 member pins in `tests/test_contract.py`. Each defect
was reintroduced once; the failing lines are quoted verbatim.

| # | Defect reintroduced | Test that fails | Failing line (verbatim) |
|---|---|---|---|
| A | declared-`Content-Length` check removed (`if False:`) | `test_declared_oversize_is_refused_before_the_body_is_read` | `FAILED … ::test_declared_oversize_is_refused_before_the_body_is_read` — `aioloxone.errors.LoxoneTimeoutError: the Miniserver did not answer the file request in time` (nothing is refused; the unread body hangs until the timeout) |
| B | post-read byte cap removed | `test_a_lying_or_missing_length_is_caught_by_the_bounded_read` | `E Failed: DID NOT RAISE LoxoneProtocolError` |
| C | `utf-8` decode → `utf-8-sig` | `test_sys_info_returns_the_raw_text_bom_included`, `test_kit_sys_info_default_carries_a_bom` | `E assert '<?xml versio...iserverInfo/>' == '\ufeff<?xml ...iserverInfo/>'` (the BOM is gone) |
| D | raw path logged instead of route word | `test_the_authenticated_url_and_the_raw_path_are_never_logged` | `E AssertionError: assert 'some-uuid-123' not in 'device file...6): 11 bytes'` |
| E | `Code != 200` check on getkey removed | `test_a_refused_getkey_ll_code_maps_through_the_error_table` | `E aioloxone.errors.LoxoneProtocolError: the getkey answer carries no usable key reason=salt-unusable` |
| F | non-200 status check in `_get` removed | `test_a_refused_getkey_http_status_maps_through_the_error_table` | `E aioloxone.errors.LoxoneProtocolError: text message is neither an LL envelope, nor bare JSON, nor an HTML error page reason=ll-unparsable` |
| G | HTML-error branch in `_get_key` removed | `test_an_html_page_at_the_getkey_route_is_the_route_unknown` | `E aioloxone.errors.LoxoneProtocolError: the getkey answer carries no LL envelope reason=ll-unparsable` |
| H | `ClientError → LoxoneConnectionError` mapping removed | `test_a_getkey_request_to_an_unreachable_port_refuses` | `E aiohttp.client_exceptions.ClientConnectorError: Cannot connect to host 127.0.0.1:<port> ssl:False [Connect call failed …]` (the raw error escapes) |
| I | non-200 status check in `_bounded_get` removed | `test_a_refused_token_form_maps_through_the_http_error_table` | `E Failed: DID NOT RAISE LoxoneAuthError` |
| J | `html_404` detection in `_bounded_get` removed | `test_an_unknown_file_route_is_the_html_404` | `E aioloxone.errors.LoxoneConnectionError: the Miniserver answered HTTP 404 code=404` (the route-unknown class is gone) |
| K | timeout mapping in `_bounded_get` removed | `test_a_slow_file_request_times_out` | `E asyncio.exceptions.CancelledError` → `E TimeoutError` (the raw timeout escapes, `FAILED … - Ti…`) |
| L | HMAC arguments swapped (`HMAC(token, key)`) | `test_kit_file_fetch_autht` | `E ValueError: non-hexadecimal number found in fromhex() arg at position 1` (the fake's autht check receives a malformed digest and the fetch dies) |
| M | fake default `sys_info` served without its BOM | `test_kit_sys_info_default_carries_a_bom` | `E assert False` `+ where False = <built-in method startswith …>.startswith('\\ufeff')` |
| N | bound comparison `>` → `>=` | `test_declared_length_within_the_bound_is_read` | `E aioloxone.errors.LoxoneProtocolError: the device file is larger than the fetch limit reason=oversize-body` (a body exactly at the bound is wrongly refused) |

Not separately reintroduced, and why: the getkey/`sys_info` timeout and TLS
tests are the same mapping shape as H/K on sibling clauses (§3.6 one table);
the two `test_contract.py` member pins fail by construction if the protocol
drops a member (`hasattr` + `__protocol_attrs__` subset).

## 4. Commands and results

```
uv run --frozen pytest -q                        → 3776 passed in 376.42s (0:06:16)
uv run --frozen ruff check .                     → All checks passed!
uv run --frozen ruff format --check .            → 182 files already formatted
uv run --frozen mypy                             → Success: no issues found in 181 source files
uv run --frozen python scripts/check_coverage.py → check_coverage: OK - all 61 modules are above 95.00 %
uv run --frozen prek run --all-files             → 18 hooks, all Passed/Skipped, exit 0
```

(`sync-agent-files.py --check` not run: `AGENTS.md` untouched.)

## 5. Open questions for the owner

1. **`sys_info` auth form (LC-adjacent, new).** The spec pins no auth form for
   `jdev/sys/info` — testing §2 restricts `?autht=` to the file family, so
   `sys_info` is implemented as a **plain** GET and the fake serves it
   ungated like `apiKey`/`getPublicKey`/`getkey`. That *changed* the fake's
   previous behaviour (an ungated route where previously nothing served it,
   and the autht fall-through keeps old handler tests green). If real
   devices demand basic auth on `/jdev/sys/info`, one line in `sys_info` and
   the fake's gate flag flip. This wants a `LIVE-CHECKS.md` entry before
   `ha-loxone-miniserver` builds a diagnostics download on it.
2. **LC-F.12-5 (carried, open).** Whether every generation serves
   `camimage/…` and friends with the `?autht=` form is unobserved; the flip
   is one helper (`file_fetch_url`) and the same question decides the fake's
   gate.
3. **Log shape.** The refusal is one `WARNING` line —
   `device file read refused (route camimage): 11 bytes`. Route word =
   leading path segment, level and wording chosen to satisfy §9.1's minimum;
   if the owner wants the byte count of the *declared* length distinguished
   from the streamed one, `_log_failed_read` already receives either.

## 6. Notes for B.29 / B.22 (integration lanes)

* Fake API: `fake.add_file(path, body, content_type=...)` or
  `config.files={path: (body, content_type)}`; `fake.set_sys_info(text)` or
  `config.sys_info_text`. Paths match case-insensitively, leading `/`
  ignored. `fake.sent` records the HTTP route, so route order is assertable.
* Session API: `await session.fetch_file(path) -> (bytes, str)` and
  `await session.sys_info() -> str`. Both need a resolved target — call
  after `connect()`.
* **`MiniserverSession` gained two members**: any consumer-side fake session
  implementing the protocol must carry `fetch_file` and `sys_info` (mypy
  protocol conformance; see `tests/test_contract.py` `DummySession`).
* The harness logs in with a password, so `harness.session.fetch_file(...)`
  passes the fake's HMAC check with no extra setup — see
  `test_kit_file_fetch_autht` for the pattern.

## 7. Constraint log

No push/merge; no `git stash`, `--no-verify` or protected-file escape (the
three `prek` stash-patch cycles during commits were the hook's own and were
restored); no AI trailer or `Signed-off-by` (hook-verified); every `uv`
command `--frozen`; no LAN contact (loopback `aiohttp` servers and the fake
only); `~/github/PyLoxone` and `~/github/loxone-mac` untouched; `docs/spec/`
and `docs/contract.md` unedited; no invented types, ids or error words
(`oversize-body`, `ll-unparsable`, `salt-unusable`, `route-unknown` are the
CG-G10-8 table's); no existing test loosened — `test_endpoints_http.py` and
the kit scenarios pass unchanged, the one contract-test edit *adds* two
pinned members; no token, key, URL, serial or hostname appears in any test
fixture, log assertion or in this report (the failing-line port number is
loopback-only and ephemeral).
