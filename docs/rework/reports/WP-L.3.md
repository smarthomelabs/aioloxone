# WP-L.3 — report: a Miniserver refusal inside an HTTP 200 reply is an error, not text

| | |
|---|---|
| Package | WP-L.3 — `sys_info()` and `fetch_file()` turn an ``LL`` refusal carried by an HTTP 200 into `LoxoneCommandRejected`, and the fake can be told to answer that way |
| Branch | `wp/L.3-ll-refusal`, off library `main` at `9af5803` |
| Worktree | `~/github/wt/L.3/aioloxone` |
| Written | `src/aioloxone/transport/reads.py`, `src/aioloxone/testing/server.py`, `tests/transport/test_reads.py`, `tests/testing/test_kit_scenarios.py`, `LIVE-CHECKS.md` (LC-L.1-1 Result line only), `CHANGELOG.md`, this report |
| Not written | `docs/spec/**`, `docs/contract.md` (owner-only; proposed wording in §5), `tests/fixtures/recorded/**`, any device on the network |
| Evidence | LC-L.1-1 Result (live observation, coordinator 2026-11-25, owner's Gen 1 on firmware 17.3.11.10) [O]; contract §"Errors" rows `LoxoneCommandRejected` / `LoxoneAuthError`; transport §5.7 `sys_info`/`fetch_file` rows and §9.1; protocol §6.1/§6.2/§6.5a/§6.7; auth §8's `token-rights-denied` reading of a 403 |
| Coverage | per-module gate passes: *check_coverage: OK - all 61 modules are above 95.00 %* |

Commits, oldest first:

| commit | subject |
|---|---|
| `e82ee58` | transport: raise the command-rejected error for an LL refusal inside an HTTP 200 |
| `897706b` | testing: let a fake refuse the token-form device reads with a given LL Code |
| `70ca750` | docs: record the LC-L.1-1 result from the owner's Gen 1 |
| `434a080` | docs: changelog the device-read refusal and the fake's refusal knob |

---

## 1. What was built and why

**The live observation (LC-L.1-1, [O]).** On the owner's Gen 1 (firmware
17.3.11.10, 2026-11-25) the token form (`?autht=…&user=…`, app token,
permission 4, `tokenRights` 1668) of `jdev/sys/info` answers **HTTP 200** with
the 66-byte body `{"LL": {"control": "dev/sys/info", "value": "", "Code": "403"}}`;
the authenticated websocket answers the same command with
`LLResponse(control='dev/sys/info', code=403, value='')` in plain and `fenc`
form; the same user over HTTP basic auth gets the XML (BOM included, which
`controls.system.parse_sys_info` accepts). Before this package, `sys_info()`
returned the 66-byte envelope **as if it were the diagnostics text** — the
transport §5.7 row says the session "hands out the **text**" — and the
consumer's parse failed downstream.

**The fix** (`transport/reads.py`):

- `_ll_refusal(body: bytes) -> LLResponse | None` recognises the refusal. It
  **reuses the one protocol parser** — `protocol.ll.parse_ll`, "The LL reply
  dialects: one parse function over a text message (§6)" — so every dialect
  and both `Code`/`code` spellings (§6.5a) are recognised without a second
  parser. A cheap byte gate first: unless the body, after leading whitespace
  and a UTF-8 BOM, opens with `{`, no parse is attempted (a JPEG or an XML
  body never reaches the parser); a brace-open body that parses to no
  envelope is reply data, not a refusal.
- A refusal is an `LL` envelope carrying a **concrete code outside the 2xx
  band**. The envelope §6.7 allows without a code — for which the parser
  synthesises `code = 0` — is explicitly *not* a refusal: `0` is no protocol
  code and §6.7 calls that shape decidable reply data.
- Both `_sys_info` and `fetch_file` raise `_refused(...)`, which builds
  **`LoxoneCommandRejected`** — the contract §"Errors" row for exactly this:
  *"non-success LL `Code` (carries `code`)"*, whose Home Assistant mapping is
  the plain `HomeAssistantError`. The error carries `code=403` and names the
  `control` echo in its message (`"the Miniserver refused dev/sys/info with
  Code 403"`); it never carries the URL, path, user or token (AGENTS.md rule
  2), and `reason="ll-refusal"` makes §9.1's one DEBUG line name the refusal.
- **Why not the auth family, explicitly:** `LoxoneAuthError` maps to
  `ConfigEntryAuthFailed` → reauth flow. The observation proves a reauth
  would heal nothing — the same user under basic auth serves the XML — so the
  403 here says the *token's rights* refuse the route, the same reading auth
  §8 gives `token-rights-denied`: *"the rights config rejects this client —
  re-authenticating changes nothing"*. §5.7's own rows and the status table
  (§3.6, whose 403 row is for the **HTTP status**, not an in-body `Code` under
  an HTTP 200) name no other class; no new error class was invented.

**Pass-through, as the contract requires (item 2).** `docs/contract.md`'s
`sys_info()` row still holds for everything that is not a refusal: "the raw
`/jdev/sys/info` text [O R4 §2.12]". Concretely, what `sys_info()` returns:

| reply body under HTTP 200 | `sys_info()` returns |
|---|---|
| the real XML, BOM included (2 218 bytes on the observed device) | the text unchanged, BOM preserved (pre-existing `test_sys_info_returns_the_raw_text_bom_included`, unchanged) |
| an `LL` envelope with `Code 200` | the raw text unchanged — a `Code 200` proves nothing [O, transport §1] and §5.7 hands out the text (new `test_an_ll_envelope_with_code_200_is_still_returned_as_the_raw_text`) |
| an `LL` envelope with **no** code (§6.7's decidable shape) | the raw text unchanged (new `test_an_envelope_without_a_code_is_reply_data_not_a_refusal`) |
| an `LL` envelope with a non-2xx `Code` | raises `LoxoneCommandRejected` carrying the code (never returned) |

`fetch_file()` is the same rule over the bytes: a refusal envelope raises;
`{`-open garbage that parses to no envelope is returned as file bytes
(`test_a_body_that_opens_like_json_but_is_no_envelope_passes_through`).
The `getkey` leg of both reads is untouched — its non-200 `Code` keeps
mapping through the §3.6 table (`_get_key`), which is that row's own rule.

The 2xx band as the success window is [I]: no documented LL `Code` in 200–299
means a refusal, and no rule here branches on any value inside the band; the
one named decision is "concrete code outside 2xx = refusal".

## 2. The fake's new API (item 3, for the integration)

`FakeMiniserver.set_read_refusal(code: int | None)` —
`src/aioloxone/testing/server.py`:

- While armed (`fake.set_read_refusal(403)`), the two token-form §5.7 reads —
  the `?autht=` read of `jdev/sys/info` and every registered `?autht=` device
  file — answer **HTTP 200** with the observed LC-L.1-1 shape,
  `{"LL": {"control": <echo>, "value": "", "Code": "<code>"}}` (`Code` as the
  string dialect of §6.1, the control echoed per §6.8: `jdev/…` as `dev/…`).
- Only those: the basic-auth read and the websocket `jdev/sys/info` command
  keep serving their body, as they did on the observed device; the refusal
  fires **after** the `?autht=` gate authenticates, so the client still walks
  the whole real path (fresh `getkey`, hashed URL, refusal).
- `fake.set_read_refusal(None)` restores the bodies. Instance-level like
  `set_sys_info`, never on the shared config; not a `Fault` (the refusal is a
  property of the device's rights, not an injected wire fault).

A consumer test therefore writes:

```python
fake.set_read_refusal(403)
with pytest.raises(LoxoneCommandRejected):
    await session.sys_info()          # or await session.fetch_file(path)
```

## 3. Tests and non-vacuity

New in `tests/transport/test_reads.py` (7 cases): the exact 66-byte capture →
the error (asserting code, reason, control echo in the message, no token in
it, and the one §9.1 DEBUG line); the same through `fetch_file`; refusal
recognition parametrized over the `Code`-string (§6.1) and lower-case integer
(§6.2) dialects; the Code-200 and code-less pass-through rows; the
brace-open-non-envelope pass-through. New in `tests/testing/test_kit_scenarios.py`
(2 cases): the fake knob end to end through the real client for both reads,
including the restore to normal service after clearing the knob. The BOM-XML
case of item 3 is the **pre-existing** `test_sys_info_returns_the_raw_text_bom_included`
and `test_kit_sys_info_returns_the_raw_text`; both still pass, unloosened.

**Non-vacuity proof.** With the two `raise _refused(refusal)` guards
reintroduced-as-defect (`if False and …`, then reverted by edit), the suite
fails as it must:

```
>       with pytest.raises(LoxoneCommandRejected) as refused:
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E       Failed: DID NOT RAISE LoxoneCommandRejected

FAILED tests/transport/test_reads.py::test_the_observed_sys_info_refusal_in_an_http_200_is_a_rejected_command - Failed: DID NOT RAISE LoxoneCommandRejected
FAILED tests/transport/test_reads.py::test_an_ll_refusal_in_a_file_answer_is_a_rejected_command - Failed: DID NOT RAISE LoxoneCommandRejected
FAILED tests/transport/test_reads.py::test_the_refusal_recognition_uses_the_one_ll_parser_over_every_dialect[{"LL": {"control": "dev/sys/info", "value": "", "Code": "403"}}] - Failed: DID NOT RAISE LoxoneCommandRejected
FAILED tests/transport/test_reads.py::test_the_refusal_recognition_uses_the_one_ll_parser_over_every_dialect[{"LL": {"control": "dev/sys/info", "value": "", "code": 403}}] - Failed: DID NOT RAISE LoxoneCommandRejected
4 failed, 3 passed, 51 deselected in 0.19s
```

PR text: *Non-vacuous: reverting the `raise _refused(...)` guards in
`reads.py` fails the four refusal tests above; removing the fake hook fails
the two kit tests.*

## 4. LIVE-CHECKS.md

LC-L.1-1's **Result** line now carries the observation verbatim (status codes,
the 66-byte body, the websocket LL 403, the basic-auth XML parse at 27
children; no host, serial or user names). It records the **fail branch on the
observed device** and keeps two halves open: the Gen 2 wanted by the check was
not run, and part (a) — the unauthenticated GET — was not exercised. The
carrier helper `sys_info_url` was **not** flipped: the observation shows the
refusal rides the token's rights, not the carrier (basic auth on the same
device serves the XML), and flipping the helper would mean sending the
password, which transport §3.4 rules out as a client path.

## 5. Owner questions

1. **`docs/spec/testing.md` §3 row.** A new fake knob needs its row (the spec
   is owner-only, so nothing was written). Proposed wording: *"`set_read_refusal`
   (method, `int | None`) | off — serve the bodies | The rights-side refusal of
   the token-form §5.7 reads, the shape of LC-L.1-1 [O]: HTTP 200 carrying the
   `LL` refusal envelope instead of the body, after the `?autht=` gate
   authenticates. It exists so a consumer drives the client's
   `LoxoneCommandRejected` path; only the token-form reads refuse, matching
   the device."*
2. **Refusal-word table (CG-G10-8 interim list).** This lane emits
   `reason="ll-refusal"` on `LoxoneCommandRejected` from the two §5.7 reads.
   The class is the contract's own row; the *word* is new so §9.1's line names
   it. Confirm the word or name another.
3. **LC-L.1-1 follow-ups.** (a) The unauthenticated GET is still unobserved;
   (b) the Gen 2 half is unobserved. If the Gen 2 also answers the token form
   with `Code 403`, the owner still has the carrier decision the LC's Fail
   branch names (`sys_info_url` alone vs the socket carrier plus a §3.5
   reply-router ruling) — this lane deliberately left the carrier untouched
   and made the refusal visible instead.
4. **Integration note (B.29).** A diagnostics poll against such a device now
   gets `LoxoneCommandRejected` on every poll with the app token. That is the
   honest signal (a refused read, never a reauth); whether the integration
   should ask the owner for a user with the right for diagnostics is the
   integration's product decision.

## 6. Commands, final tree, foreground

Each with `--frozen`, last line pasted:

| command | last line |
|---|---|
| `uv run --frozen pytest -q` | `3821 passed in 399.29s (0:06:39)` |
| `uv run --frozen ruff check .` | `All checks passed!` |
| `uv run --frozen ruff format --check .` | `182 files already formatted` |
| `uv run --frozen mypy` | `Success: no issues found in 181 source files` |
| `uv run --frozen python scripts/check_coverage.py` | `check_coverage: OK - all 61 modules are above 95.00 %.` |
| `uv run --frozen prek run --all-files` | every hook `Passed` (final: `pytest (fast subset, no network).....Passed`) |

## 7. Constraint log

No push, merge, tag, issue or PR; no `git stash`, `--no-verify` or
guard-bypass variables; no AI attribution or `Signed-off-by` trailers; every
`uv` call `--frozen`; no LAN host contacted, no `mcp__loxone__*` tool used;
`docs/spec/**` and `docs/contract.md` untouched (wording proposed in §5); no
new public error class; no existing test loosened; no secret, serial, host or
project name in code, logs, tests or docs; `tests/fixtures/recorded/**`
untouched.
