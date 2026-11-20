# WP-L.1 — report: `fetch_file` and `sys_info`

| | |
|---|---|
| Package | WP-L.1 — the two §5.7 device reads the integration cannot build itself |
| Branch | `wp/L.1-fetch-file-sys-info`, off `main` at `b9b5ac2` |
| Worktree | `~/github/wt/L.1/aioloxone` |
| Written | `src/aioloxone/transport/reads.py` (new), `src/aioloxone/transport/session.py`, `src/aioloxone/contract.py`, `src/aioloxone/testing/server.py`, `tests/transport/test_reads.py` (new), `tests/testing/test_kit_scenarios.py`, `tests/testing/test_endpoints_http.py`, `tests/test_contract.py`, `docs/transport.md`, `CHANGELOG.md`, `LIVE-CHECKS.md` (one appended entry, **LC-L.1-1**), this report |
| Not written | `docs/spec/`, `docs/contract.md`, `tuning.py` (`MAX_FETCH_BYTES = 8 MiB` was already there), any device on the network |
| Gate | CG-F12-3, CG-G10-11 — both implemented; `docs/contract.md` already lists both operations, `tests/test_contract.py` now pins them as `MiniserverSession` members |
| Evidence | transport §5.7/§6.4/§9.1, auth §3.2/§4.4a/§7.6 [D], `/jdev/sys/info` [O R4 §2.12]; **LC-F.12-5 and LC-L.1-1 open** (see §5) |
| Coverage | `reads.py` 100.00 % (152 statements), `testing/server.py` 100.00 %; the per-module gate passes (all 61 modules above 95 %) |

Commits, oldest first — round 1, then the review fixes of §8:

| commit | subject |
|---|---|
| `c6c813f` | transport: read device files and sys_info over plain HTTP |
| `b721d19` | testing: the fake serves device files and sys_info |
| `ea16ba5` | docs: the two device reads in the transport doc and the changelog |
| *(report)* | docs(rework): report WP-L.1 (round 1) |
| `59a7603` | transport: accumulate the device file until EOF under the bound |
| `510c222` | transport: encode the file request user with the credential encoder |
| `deaf63b` | transport: refuse device file paths that cannot ride the token form |
| `6836b4c` | transport: refuse a getkey answer that is not hex as an unusable key |
| `c959d17` | transport: keep the credential out of tracebacks and log every failed read |
| `aabedd2` | transport: read sys_info over the file family's token form |
| `f49d527` | test(testing): pin handlers, faults and the socket answer for sys_info |
| `3862f40` | test(testing): pin the content type the fake serves for a file |
| `c72c3a1` | docs: tell protocol implementers about the two new session members |
| *(this commit)* | docs(rework): report the review round 2 fixes |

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
  held in full** — declared `Content-Length` first, then the bound enforced on
  the running total as the pieces accumulate to EOF (`iter_chunked`); a single
  `read()` returns only one buffered chunk, so the accumulation is what makes
  both the completeness and the bound real (review finding 1). Refusal is
  `LoxoneProtocolError(reason="oversize-body")` (transport §5.7, §6.4).
* Logging: the URL carries a credential, so it and the raw path reach no log
  record and no exception cause; **every failed §5.7 read** (401, 404,
  timeout, TLS, unreachable, oversize, any `sys_info` failure) writes
  transport §9.1's one DEBUG line — route word (leading segment, identifying
  segments dropped), the refusal word, and the byte count — success is silent
  (review finding 4).
* Errors: HTTP status → the §3.6 table via the existing `http_error`;
  timeouts and transport failures are wrapped at the module boundary
  `from None`, because the transport cause names the credential-carrying URL
  (review finding 3). Redirects are never followed — the adopted base moves
  only through §2.6, so a 3xx is a §3.6 error. A path that cannot ride the
  URL (`?`, `#`, a `..` segment, a scheme, a leading `//`, a control
  character) is refused `LoxoneArgumentError(reason="argument_out_of_range")`
  before even the getkey is sent (review finding 7), and a non-hex getkey
  value is `salt-unusable`, not a raw `ValueError` (review finding 8).

**`sys_info() -> str`**: the raw `/jdev/sys/info` text, decoded UTF-8 (never
`utf-8-sig`) so a BOM survives; no parsing, no size cap, no polling (contract
row `sys_info()`, [O R4 §2.12]). Its carrier is the file family's HTTP token
form — a plain `jdev/sys/getkey`, then the route on `?autht=` — the owner
decision of 2026-11-20, chosen in the one helper `sys_info_url` and pinned by
**LC-L.1-1** (review finding 2).

**The fake** (`testing/server.py`): `fake.add_file(path, body,
content_type=...)` (or `config.files`) registers a file that the `?autht=`
token form serves after a valid token — an invalid token stays refused, the
structure is never served here (testing §3.4). `fake.set_sys_info(text)` (or
`config.sys_info_text`) sets `/jdev/sys/info` on both carriers, from instance
state that never mutates the shared config; the default answer is a fixed
synthetic XML tree **with a UTF-8 BOM**, the shape the reference parser
expects. `jdev/sys/info` is behind the same gate as the other authenticated
routes and honours handlers and `LL_CODE_*` route faults (review findings 2
and 5). An unregistered `?autht=` path falls through to the command handlers,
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
| `sys_info` carrier: file-family token form, gated fake | owner decision 2026-11-20, **LC-L.1-1**; testing §2, transport §3.4 rule out the alternatives | I |
| pre-send path refusal and its word | contract §Errors, `LoxoneArgumentError` row ("refused **before sending** … `reason="argument_out_of_range"` … never reaches the wire") | D |
| non-hex challenge → `salt-unusable` | auth §6.4: "a failed or unusable salt reply fails its own entry only (reasons `salt-rejected`, `salt-unusable`)" | D |

## 3. Tests and non-vacuity (round 1; §8 continues the table)

35 test functions in `tests/transport/test_reads.py` (40 collected with the
path parametrise; real loopback `aiohttp` servers, no mocks; small
`max_bytes`/`request_timeout` overrides instead of 8 MiB), 5 device-read
cases in `tests/testing/test_kit_scenarios.py` (harness end-to-end through
the fake's autht check), 9 `sys_info`/file-form cases in
`tests/testing/test_endpoints_http.py`, 2 member pins in
`tests/test_contract.py`. Each defect was reintroduced once; the failing
lines are quoted verbatim.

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

Not separately reintroduced, and why: the getkey/`sys_info` timeout and TLS
tests are the same mapping shape as H/K on sibling clauses (§3.6 one table);
the two `test_contract.py` member pins fail by construction if the protocol
drops a member (`hasattr` + `__protocol_attrs__` subset). Round 2 moved the
bound into the accumulation loop and gave `sys_info` the shared `_get` path;
the moved code is re-proven in §8 (rows 1 and 2).

## 4. Commands and results (final tree, after round 2)

```
uv run --frozen pytest -q                        → 3799 passed in 401.50s (0:06:41)
uv run --frozen ruff check .                     → All checks passed!
uv run --frozen ruff format --check .            → 182 files already formatted
uv run --frozen mypy                             → Success: no issues found in 181 source files
uv run --frozen python scripts/check_coverage.py → check_coverage: OK - all 61 modules are above 95.00 %
uv run --frozen prek run --all-files             → 18 hooks, all Passed/Skipped, exit 0
```

## 5. Open questions for the owner

1. **LC-L.1-1 (new, from review finding 2).** The owner decision of
   2026-11-20 put `sys_info()` on the file family's token form; whether a
   real device answers `jdev/sys/info` with it (or expects the socket
   carrier, whose non-LL reply first needs a reply-router ruling) is
   unobserved on every generation — the entry carries the exact test. Until
   it settles, a device that refuses the token form turns every B.29 poll
   into a `LoxoneInvalidCredentialsError`.
2. **LC-F.12-5 (carried, open).** Whether every generation serves
   `camimage/…` and friends with the `?autht=` form is unobserved. The flip
   is `file_fetch_url` for the URL **and** the preceding plain `getkey` GET
   in `fetch_file` — two places, as the review notes; run it before B.22
   ships images.
3. **Log level and reason word (review finding 4).** Every failed read now
   writes one DEBUG line, `device read failed (route camimage): oversize-body,
   11 bytes` — §9.1 names the route word and the byte count but no level;
   DEBUG matches its "DEBUG detail" for raised failures, but INFO is one
   word away if the owner prefers a summary level.
4. **401 on a device read vs the reauth flow (review finding 10).** A 401 on
   the token form (spent key, wrong HMAC, or LC-F.12-5's "route refuses the
   token form") maps through §3.6 row 1 to `LoxoneInvalidCredentialsError` —
   conforming, but that is the class the integration's reauth flow watches.
   Should a consumer treat a failed image or diagnostics fetch as a reauth
   trigger, or only ever surface it? B.22/B.29 need the answer before they
   wire the reads.

## 6. Notes for B.29 / B.22 (integration lanes)

* Fake API: `fake.add_file(path, body, content_type=...)` or
  `config.files={path: (body, content_type)}`; `fake.set_sys_info(text)` or
  `config.sys_info_text`. Paths match case-insensitively, leading `/`
  ignored. `fake.sent` records the HTTP route, so route order is assertable.
* Session API: `await session.fetch_file(path) -> (bytes, str)` and
  `await session.sys_info() -> str`. Both need a resolved target and a
  token — call after `connect()`. Both ride the HTTP token form, so each is
  two GETs on the wire; nothing polls them, so a B.29 schedule owns its own
  cadence (and see §5 question 4 before treating their 401 as reauth).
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

## 8. Review round 2 (fix-first review at `~/github/wt/L.1/L.1-review.md`)

Eleven findings; all fixed on this branch. The block that matters most —
`fetch_file` truncating any multi-chunk body — is finding 1, now fixed with a
whole-body test that failed on the previous code by exactly the margin the
review reported. Each code item's test was run against the pre-fix tree first;
the real failing line is quoted (the hashes are the fake's synthetic ones,
truncated here).

| # | Fix | Commit | Failing line before the fix (verbatim) |
|---|---|---|---|
| 1 (BLOCKER) | Accumulate the body to EOF with `iter_chunked`, bound on the running total | `59a7603` | `E assert 1000 == 300000` (`len(body)` vs `len(_PICTURE)`, a 300 000-byte body in 1 000-byte writes) and `E Failed: DID NOT RAISE LoxoneProtocolError` for the chunked oversize |
| 2 (HIGH, owner decision) | `sys_info` rides the file-family token form via `sys_info_url`; fake re-gated, token form served, instance override, [I] + **LC-L.1-1** | `aabedd2` | `E AssertionError: assert 'jdev/sys/getPublicKey' == 'jdev/sys/getkey'` (no getkey before sys_info); `E assert 200 == 401` twice (unauth `sys/info`, wrong HMAC) |
| 3 (MED) | `allow_redirects=False`, 3xx through the table, every read raised `from None` | `c959d17` | `E Failed: DID NOT RAISE LoxoneConnectionError` (the 302 was followed) and `E AssertionError: assert 'autht' not in 'Traceback ...'` — the traceback carried `.../camimage/x?autht=904f…&user=camuser` |
| 4 (MED) | One DEBUG line per failed read (401/404/timeout/TLS/unreachable/oversize/sys_info), never WARNING; success silent | `c959d17` | `E assert 0 == 1` for each of the four new log tests (no line written before) |
| 5 (LOW-MED) | fake `sys/info` honours handlers and `LL_CODE_*` route faults and the socket answer; override on the instance, not the shared config | `f49d527` (pins) on `aabedd2` | `E LoxoneProtocolError: … reason=ll-unparsable` (re-adding the ungated branch bypasses the handler); the socket test fails on timeout when `_sys_info` drops the override |
| 6 (LOW) | `percent_encode_credential` (auth §3.5, F#8) instead of `urlencode` | `510c222` | `E AssertionError: assert '…user=Vision%20Air%201' in '…user=Vision+Air+1'` |
| 7 (LOW) | Pre-send refusal of `?`/`#`/`..`/scheme/leading `//`/control chars, `LoxoneArgumentError(argument_out_of_range)` | `deaf63b` | `E Failed: DID NOT RAISE LoxoneArgumentError` (all six parametrised paths) |
| 8 (LOW) | Non-hex getkey value → `salt-unusable` | `6836b4c` | `E ValueError: non-hexadecimal number found in fromhex() arg at position 0` |
| 9 (LOW) | Kit registers a PNG and asserts its type | `3862f40` | `E assert (b'\x89PNG', 'image/jpeg') == (b'\x89PNG', 'image/png')` (fake pinned to always answer `image/jpeg`) |
| 10 (LOW) | CHANGELOG: the two `MiniserverSession` members (MINOR, `isinstance` fakes must add them) and the 401→`LoxoneInvalidCredentialsError` note | `c72c3a1` | docs only — the `isinstance` claim was checked, not tested: a member-less object fails the runtime-checkable protocol |
| 11 (NOTE) | LC-F.12-5 flip is `file_fetch_url` **and** the getkey GET in `fetch_file` — named in §5 question 2 | docs only | — |

The review's "what holds" table needed no change; the reviewer's own eleven
defect patches except one are the round-1 §3 proofs, and the one survivor
(content type) is §8 row 9.

## Integrator fixes at merge

Review round 2 (`~/github/wt/L.1/L.1-review-r2.md`, MERGE-WITH-FIXES):

| Item | Change | Failing line before the fix |
|---|---|---|
| r2-1, r2-3 | The aiohttp error is no longer in flight when the library raises: both reads assign the refusal in the handler and raise it after the `except` block, so neither `__cause__` nor `__context__` holds an exception whose text is the credential URL. | `E AssertionError: assert TimeoutError() is None` (`…__context__`) in `test_a_timed_out_read_carries_no_credential_in_its_exception_chain` |
| r2-2 | `raise_for_status=False` on both GETs: a caller session built with `raise_for_status=True` no longer turns a 401 into "unreachable"; the §3.6 table decides. | `FAILED tests/transport/test_reads.py::test_a_raising_caller_session_keeps_the_status_table_and_the_credential_out` |
| r2-4 | A `%` in a device path is refused before sending: `%2e%2e` would otherwise rebuild a `..` the segment check never sees. | `FAILED …::test_a_path_that_cannot_ride_the_url_is_refused_before_anything_is_sent[camimage/%2e%2e/%2e%2e/x]` |
| r2-5 | The whole-body test runs with and without a Content-Length (chunked). | test only |

Notes: r2-6 (a path refused before sending writes no log line; the `sys_info` route word is `jdev`) recorded here; r2-7 (two descriptive round-1 commit subjects) left as history.
