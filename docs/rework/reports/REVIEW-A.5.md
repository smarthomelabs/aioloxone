# REVIEW-A.5 — Fake Miniserver test kit

| | |
|---|---|
| Branch | `wp/A.5-fake-miniserver` (`dec53be` … `6e746f8`, report `05c429e`) |
| Base | `79f8422` (all of A.2–A.4, A.8–A.12) |
| Merge | `a3e69b6` (`--no-ff` into `main`; `main` had moved only by the docs status note `5156e8e`, no conflicts) |
| Reviewer | reviewer subagent, dispatched for the owner gate "fake Miniserver passes key exchange and replay" |
| Verdict | **MERGED** |

Reviewed against `docs/rework/prompts/WP-A.5-fake-miniserver.md`, `AGENTS.md`
and the `review` skill checklist — not against the report. Every gate item
below was executed by this reviewer personally in an isolated worktree
(`.wt/review-A.5`, detached at `05c429e`), then re-executed post-merge on
`main`.

## Gate evidence (reviewer-executed)

### Key exchange — PASS

`uv run pytest tests/testing -q` → all pass; targeted runs:

- `-k "keyexchange or getkey2 or login or token or refresh or getjwt or 420 or
  deadline or checktoken"` → **23 passed**, including
  `test_auth_flow.py::test_full_login_authenticates_and_issues_a_token`,
  `::test_getkey2_dialect_is_lowercase_code`,
  `::test_plain_getjwt_is_declined` (400),
  `::test_token_reuse_checks_then_authenticates`,
  `::test_auth_with_token_can_answer_as_bare_json` and
  `::test_ll_reply_form_for_auth_with_token` (both bare-string and LL forms),
  `::test_refreshjwt_reissues_a_token`, `::test_legacy_refreshtoken_is_used_on_old_firmware`,
  `::test_checktoken_without_a_challenge_is_declined`,
  `::test_auth_deadline_answers_420_and_closes`,
  `::test_keyexchange_without_or_with_a_foreign_payload_is_declined`,
  `::test_token_replays_are_declined_when_no_token_matches`.
- HTTP-side refusal: `test_endpoints_http.py::test_plain_getjwt_is_declined_over_http_too` (in the passing set).

**Real crypto over a real socket, verified by reading the driver, not
trusted from the report:** `tests/testing/harness.py` imports
`aiohttp` (websocket), `aioloxone.protocol.crypto`
(`rsa_encrypt_session_key`, `encrypt_command`, `load_miniserver_public_key`,
`Salt`, `SessionKey`), `protocol.auth.AuthMachine`, `protocol.framing.FrameDecoder`
— the A.4 primitives drive the client side of a real loopback TCP socket. No
`mock`/`patch`/`monkeypatch` of aiohttp anywhere in `harness.py` or
`tests/testing/conftest.py` (grep-verified; the conftest docstring states the
rule).

### Replay — PASS

`uv run pytest tests/testing/test_corpus_replay.py tests/testing/test_status_updates.py
tests/testing/test_auth_flow.py -q` → **58 passed**.

- `tests/testing/test_corpus_replay.py` (15 tests) replays
  `tests/corpus/sample-minimal` end-to-end through the live fake
  (`from_corpus` → real websocket): `test_the_recorded_frames_go_out_after_subscribing`,
  `test_the_replayed_frames_are_the_recorded_ones`,
  `test_the_recorded_text_frames_are_replayed_verbatim`,
  `test_assert_sent_matches_corpus_passes_once_the_command_was_sent` and the
  negative `test_assert_sent_matches_corpus_names_what_is_missing`,
  `test_an_encrypted_command_satisfies_the_plain_expectation`,
  `test_a_recorded_secured_command_matches_the_real_wire`.
- A.3 entries: `ll-dialects` (fw-17 recorded reply dialects) is replayed
  through the fake (`test_corpus_replay.py:264-269`).
- **First-replay claim verified:** `git grep sample-minimal main` shows only
  `tests/corpus/test_a3_framing_tables.py` and `tests/test_corpus_schema.py`
  on main — decoder/schema level, never through a server. The claim holds.
- `enablebinstatusupdate` initial tables asserted:
  `test_status_updates.py::test_initial_value_table_carries_every_number_state`,
  `::test_initial_text_table_carries_the_text_state`,
  `::test_push_before_subscribing_shows_up_in_the_initial_table`,
  `::test_initial_tables_are_a_knob` (all pass; part of the 58).

### Non-vacuity — reviewer re-ran one proof, PASS

Reintroduced defect #1 from the report: unknown **command word** answers
`Code 404` instead of the `Code 200` + `"0"` trap (`server.py`, the `case _`
arm of `_command`). Named self-tests:

```
FAILED tests/testing/test_state_and_echo.py::test_an_unknown_command_word_is_the_zero_trap_too
FAILED tests/testing/test_endpoints_http.py::test_any_sps_path_is_a_command
```

`server.py` then restored and `cmp`-verified **byte-identical** to the
pre-proof copy; working tree clean afterwards (only the known
`scripts/__pycache__` artifact, restored, not counted, not committed).

## Full verification re-run (README §4.6 block)

On the branch (`05c429e`) and post-merge on `main` (`a3e69b6`):

| Command | Branch | Post-merge `main` |
|---|---|---|
| `uv run pytest -q` | 1682 passed | **1682 passed** |
| `uv run python scripts/check_coverage.py` | all 43 modules > 95 % | **all 43 > 95 %** |
| `uv run mypy` (strict, via hook too) | pass | **pass, 102 source files** |
| `uv run prek run --all-files` | pass — all 16 hooks incl. gitleaks, protected files, agent sync, fast pytest subset | (covered by the above; branch run passed; sole "Failed" line was the known A.1 artifact: the meta-test hook's pytest run rewrites the tracked `scripts/__pycache__/*.pyc`; its own output was `17 passed`) |
| `uv run python -c "import aioloxone.testing"` | pass, no `pytest` in `sys.modules` (asserted) | — |

`server.py` coverage 98.90 %; the five missing statements (`1013`, `1160`,
`1677-1679`) were opened and confirmed to be exactly the three teardown-race
guards the report names.

## Findings

No CRITICAL, no PROBLEM. The package is delivered as specified; every
out-of-scope line (statistics, Audioserver, TLS, client) was checked absent.

1. [SUGGESTION] `conftest.py` + `pyproject.toml` (`addopts … -p no:aioloxone`)
   — the plugin/coverage coupling. Reviewer judgement: **acceptable
   test-infrastructure decision**, correctly documented, and the two changes
   are coupled for a real reason: a probe run with `addopts` bypassed showed
   the `pytest11` entry point *autoloading* (`aioloxone` registered from
   metadata) and then colliding with the root conftest's
   `pytest_plugins` — confirming the consumer path works and the pairing is
   load-bearing. Consumer surface verified two further ways:
   `test_the_plugin_is_registered_as_a_pytest_entry_point` passes, and an
   isolated probe under the repo config got `fake_miniserver` from the
   shipped plugin (1 passed). Remains an **owner decision** to keep (see
   owner items).
2. [SUGGESTION] `server.py:1592-1606` — initial daytimer/weather tables: the
   send mechanism, encoders and the `initial_tables` knob exist and are
   covered, but no self-test emits a daytimer or weather *table frame* through
   a live fake (the empty-table omission is the tagged `[I]` of LC-A.5-2, and
   the corpus path is general enough to replay them). Not blocking: the
   deliverable's four table types are modelled; a data source for
   daytimer/weather frames through the config path is an A.6/A.15-era
   follow-up.
3. [NIT][PRE-EXISTING] pytest-asyncio `asyncio_default_fixture_loop_scope`
   deprecation warning on every run — environment noise, present on main
   before this branch.

## Specific scrutiny outcomes (all decided)

1. **Key exchange:** see Gate evidence. Real A.4 crypto, real loopback
   socket, nothing mocked (harness imports + grep evidence above).
2. **Replay:** see Gate evidence. sample-minimal + ll-dialects replayed
   end-to-end; initial value/text tables asserted; first-replay claim true.
3. **`protocol/ll.py`:** `strip_salt_prefix` is the A.4 crypto helper
   (fork-port [O], idempotent); `checktoken` matches `auth._COMMAND_WORDS`
   which already had it [D p. 31-32]. Regression tests
   `test_salt_prefixed_auth_reply_is_still_auth` and
   `test_checktoken_reply_is_never_forwarded` pass. Never-forward rule: the
   only predicate consumers are `protocol/auth.py` and the test harness;
   `transport/` is still `__init__.py` (A.7 pending), so no live leak path
   exists today and the fix is prophylactic and pinned.
4. **Corpus matching rule:** the "old rule" existed only in the branch's own
   intermediate commit `dec53be` (main never had it) and is gone; final rule
   `_command_matches` (server.py:1977) is consistent with `docs/corpus.md`
   (`{hash}` placeholder convention, line 69-70/96) and the A.2 loader's
   validation (`corpus.py:347-350`). The report's argument checks out: the
   old word-only auth matching let any login satisfy any recorded login, and
   a full-string getjwt comparison could never match (per-run client uuid).
   User + permission stay strict; both directions tested (match and
   near-miss-red).
5. **conftest/pyproject:** see finding 1.
6. **Sans-I/O and rules:** no `asyncio/aiohttp/socket/ssl/file/clock/logging`
   import added under `protocol/` (diff grep clean); `uv.lock` untouched, no
   new runtime dependency; the only `0.0.0.0` in the repo is the negative
   test `test_start_refuses_a_non_loopback_host` and `start()` refuses any
   non-loopback host (`server.py:752-759`). `testing/` doing I/O is allowed
   (shipped test kit).
7. **Secrets:** gitleaks hook passes; kit constants are synthetic
   (`TEST-FAKE-0001`, `00:00:00:00:00:00`, `fake-password`, `loxone`);
   structure names synthetic; `UserAccount.__repr__` masks the password;
   `test_secrets.py` sweeps reprs/logs for credential-shaped blobs;
   `test_no_fault_member_is_left_unarmed` passes (23 faults, all armed). No
   `tests/fixtures/recorded/` file touched (protected-files hook passes;
   diffstat contains none). Reviewer test-run output contained no secrets.
8. **Non-vacuity:** one of the four proofs re-run end-to-end (above),
   restored byte-identically.
9. **Post-merge:** full pytest + coverage + mypy on `main` (above).

Trailers: `git log main..HEAD --format=%B | grep -iE
'co-authored-by|assisted-by|signed-off-by'` → **nothing**.

## Open owner items

- **LC-A.5-1** (auth corners: 420 deadline seconds, token lifetime/clamp,
  JWT claim reading, salt counter, challenge-less visualisation command,
  plain write to `isSecured`) — read-only hardware observations, open; each
  doubt sits behind a named config knob.
- **LC-A.5-2** (which header identifiers follow `enablebinstatusupdate`, in
  what order, empty-table announcement, ack position) — read-only capture,
  open; knob `initial_tables`.
- **conftest/plugin decision:** accept the
  root `conftest.py` + `-p no:aioloxone` pairing (reviewer verified it keeps
  the kit's coverage gate honest and the consumer entry point works), or
  move the kit's self-tests to a separate pytest run with `-p aioloxone`.
- **B.3 harness decision:** copy `tests/testing/harness.py` into
  `ha-loxone-miniserver`'s tests, or ship a harness in `aioloxone.testing`
  (report §5 argues both sides; A.6's real client may moot it).
- **Corpus command-matching rule:** now `{hash}` wildcard + strict
  user/permission + getjwt client-owned args skipped, tagged `[design]`;
  owner to confirm as the corpus contract or fold it into `docs/corpus.md`.

## Decision

All green; gate evidence independently produced. **MERGED** as `a3e69b6`.
