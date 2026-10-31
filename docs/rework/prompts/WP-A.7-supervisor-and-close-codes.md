# WP-A.7: Supervisor, close-code policy, token persistence

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.7-supervisor-and-close-codes` off `main` |
| Depends on | WP-A.6 (merged) |
| Runs in parallel with | WP-A.8 … A.12 (file-disjoint); not with WP-A.6 |
| Size | M (≈ 2 days) |
| Owner | none (LC entries are for later read-only runs) |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.7 -b wp/A.7-supervisor-and-close-codes main
cd ~/github/wt/aioloxone-A.7
```

Read first: `AGENTS.md`, `.agents/skills/loxone-protocol/SKILL.md`,
`.agents/skills/aioloxone-lib/SKILL.md`, `docs/contract.md`,
`docs/transport.md`, `docs/testing/fake-miniserver.md`, and

- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/04-loxone-protocol-and-features.md` §2.8 (close codes, LL codes, 477), §5 M6, M11, S13
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/01-current-state-audit.md` §3.1 rows "In-place reconnect supervisor", "Fatal close codes", "Read watchdog", "Token lifecycle", "Transient 401 during a Miniserver reboot"
- `/Users/alexandergeeraerts/github/PyLoxone/docs/incidents/2026-09-02-401-during-miniserver-reboot.md`
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/02-ha-best-practices.md` §2.1 ("It owns reconnection"), §1 Silver `log-when-unavailable`
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/03c-rebuttal-and-verdict.md` §2.2 (restart survival)

## Goal

The library owns reconnection completely, so the integration only reacts
to contract events:

1. `MiniserverClient.run()` (or a `Supervisor` wrapping the A.6 client)
   keeps a session alive in place: full open → auth →
   `enablebinstatusupdate` → listen per pass; exponential backoff 1 → 300 s
   with 0.5–1.0 jitter; only retryable errors are retried; programming
   errors propagate; `close()` is honoured during backoff.
2. A single close-code and error **policy table** decides, for every
   documented and observed code, whether to retry, how long to wait, which
   event to emit and whether a token check is needed.
3. Token persistence: a `TokenChanged` event on every change (login,
   refresh), never a kill on reload or on a failed refresh.
4. A booting Miniserver's transient 401s are retried within a bounded
   window before `AUTH_REQUIRED` (the 2026-09-02 incident), moved from the
   integration into the library.
5. Structure changes are detected (`lastModified` on reconnect, the
   `globalStates.modifications` push) and reported as `StructureChanged`.
6. Connection state events fire once per flip; the consumer can log
   loss/recovery once.

## Inputs

### Port from (fork at `d266d8e`)

Paths relative to `/Users/alexandergeeraerts/github/PyLoxone/`:

- `custom_components/loxone/pyloxone_api/connection.py`
  - `FATAL_CLOSE_CODES` and `raise_if_fatal_close` `:128-152` (4003, 4006
    only today)
  - `_TRANSIENT_NETWORK_ERRORS` `:155`
  - `reconnect_backoff_seconds` `:316-327`, `_notify_state` `:330`,
    `RETRYABLE_SESSION_ERRORS` `:337-355`
  - `_note_connection_lost` / `_note_connection_restored` `:675-692`,
    `_note_refresh_failure` `:614`
  - `run` `:1016-1188` (the docstring `:1020-1060` is the spec of today's
    behaviour; jitter and latch around `:1141`), `_close_and_reset`
    `:1190`, `close` `:1984-2048`
- `custom_components/loxone/__init__.py`: `AUTH_RETRY_MAX_ATTEMPTS = 5`,
  `AUTH_RETRY_MIN_ELAPSED_SECONDS = 300` (`:162-163`),
  `_should_escalate_auth_failure` `:694-706` (its VERIFY note),
  `run_loxone_session` `:1020+` (reload-after-30-s fallback, which the new
  design makes unnecessary).
- `custom_components/loxone/coordinator.py`: `_on_token_changed` `:135`,
  `_persist_token_data` `:163` (token persisted on every change),
  `set_connected_state` `:250`; `__init__.py:796` (token written at HA
  stop).
- Tests to mine: `tests/test_reconnect.py` (396),
  `tests/test_connection_lifecycle.py` (543), `tests/test_setup_retry.py`,
  the refresh-loop tests in `tests/test_cov_connection_token.py:198-470`.

### Research

R4 §2.8: close codes 4003 blocked, 4004 some user changed, 4005 the
connected user changed, 4006 user disabled, 4007 firmware update, 4008 no
event slot; LL 420 auth timeout, 503 restarting, 901 max connections; 477
invalid token [X]. R4 recommends [I]: 4004/4005 silent reconnect plus token
check, 4007 back-off, 4008 a repair issue (the integration raises it from
the event).

### Code from earlier WPs

A.2 events and errors; A.4 `AuthMachine`, `Token`; A.5 faults; A.6
`MiniserverClient` (one pass), `HttpApi.get_structure` with cache.

## Deliverables

- `src/aioloxone/transport/policy.py`: `ClosePolicy` (frozen) and the
  table `CLOSE_POLICY: Mapping[int, ClosePolicy]` plus `LL_POLICY` for
  LL codes, each row: `retry: bool`, `min_delay`, `reset_backoff: bool`,
  `check_token: bool`, `password_login: bool`, `event` to emit, `log_level`.
  Rows (one test per row):

  | Code | Policy |
  |---|---|
  | 4003 user blocked | no retry → `AuthRequired(blocked)`, raise `LoxoneUserBlockedError` out of `run()` |
  | 4006 user disabled | no retry → `AuthRequired(disabled)` |
  | 4004 some user changed | silent reconnect now, `checktoken` |
  | 4005 connected user changed | silent reconnect now, `checktoken` |
  | 4007 firmware update | retry, min delay 60 s, `ConnectionChanged(RECONNECTING, reason="firmware_update")` |
  | 4008 / LL 901 slots full | retry with backoff, `SlotsExhausted` once per outage |
  | LL 420 auth timeout | retry |
  | LL 503 restarting | retry with backoff |
  | LL 401 during bootstrap | bounded window: retry quietly; after ≥ 5 attempts **and** ≥ 300 s → `AuthRequired(invalid_credentials)` |
  | LL 477 invalid token | drop token, password login on the next pass |
  | out-of-service header (identifier 5) | `OutOfService`, retry after backoff |
  | 1000/1001/1006/1011, network errors | retry with backoff |
  | anything else (programming errors) | propagate |
- `src/aioloxone/transport/supervisor.py`: `Supervisor(client_factory,
  *, clock, rng)` with `async run()` and `async close()`; backoff
  `reconnect_backoff_seconds(attempt)` ported verbatim plus jitter applied
  by the caller; the latch: `close()` during backoff or connect ends `run()`
  promptly with `ConnectionChanged(CLOSED)`; one `ConnectionChanged` per
  real flip (no duplicates across retries); `stats.reconnects`.
- `MiniserverClient` (A.6 file `session.py`): `async run()` delegates to
  the supervisor; `TokenChanged` emitted on login and every refresh (the
  consumer persists it); `close()` never kills the token; explicit
  `async kill_token()` for entry removal.
- Structure change detection: on each reconnect compare
  `LoxAPPversion3` with the last `lastModified`; also watch the
  `globalStates.modifications` state uuid once the structure is known
  (A.8 provides the uuid; until A.8 merges, take the uuid as a constructor
  argument). Emit `StructureChanged(last_modified)`; the new structure is
  downloaded on the next pass, and states of new controls arrive after the
  event (contract ordering rule).
- `src/aioloxone/__init__.py`: export `Supervisor` if public, and the
  policy types needed by consumers (read-only).
- Tests in `tests/transport/test_supervisor.py`, `test_policy.py`,
  `test_token_persistence.py`, `test_structure_change.py`, all against
  `FakeMiniserver` faults with a controllable loop clock (no real sleeps
  longer than 50 ms; use an injected `clock`/`sleep` or `asyncio` time
  travel).

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| 4003/4006 fatal; retrying extends a block | D/O | R4 §2.8, fork `connection.py:128-135`, upstream eea3580 | `CLOSE_POLICY` | – |
| 4004/4005 → silent reconnect + `checktoken` | I | R4 §2.8 | `CLOSE_POLICY[4004/4005]` | LC-A.7-1 (owner changes a different user's password in Loxone Config while the CLI runs read-only; observe 4004 and a clean reconnect) |
| 4007 → long backoff | I | R4 §2.8 | `CLOSE_POLICY[4007]` | LC-A.7-2 (next firmware update on the house: CLI runs read-only; record close code, downtime, reconnect) |
| 4008/901 slots full → event + backoff | D/I | R4 §2.1, §2.8 | `CLOSE_POLICY[4008]` | LC-A.7-3 (volunteer, or a test bench with 31 clients; not on the house) |
| Backoff 1 → 300 s, jitter 0.5–1.0, only retryable errors | O | fork `connection.py:316-355`, API-09; upstream #475/#486/#491 | `reconnect_backoff_seconds` | – (settled) |
| Bounded 401 window 5 attempts / 300 s | O (incident) / I (thresholds) | fork `__init__.py:162-163, 694-706`, incident 2026-09-02 | `should_escalate_auth_failure` | carried as F#15-related VERIFY: LC-A.7-4 (reboot the house Miniserver during the beta; observe how long 401s last) |
| 477 → password login | X | R4 §2.8 lxcommunicator | `LL_POLICY[477]` | LC-A.2-1 |
| Token persisted on every change, not killed on reload | O | fork `coordinator.py:135-187`, R1 §3.1 | `TokenChanged` | – |
| `modifications` global state signals a Config deploy | D | R4 §2.9, S13 | `StructureWatcher` | LC-A.7-5 (owner deploys a trivial change in Loxone Config; observe `StructureChanged` within one minute; read-only on the HA side) |

## Tests

- One test per policy row driving the fake's fault injection, asserting
  emitted events (exact sequence), retry timing (with the injected clock),
  and what the fake recorded (`checktoken`, password login, no `killtoken`).
- Supervisor: a programming error (`TypeError` raised from a subscriber is
  **not** this; inject one into the client factory) propagates out of
  `run()`; `close()` during backoff returns within one tick; 200 rapid
  reconnect cycles leave no tasks or open sockets (short soak; the long one
  is A.16).
- Connection events: a reconnect flip emits exactly one RECONNECTING and
  one CONNECTED; three failed attempts in a row emit no extra events.
- Token: refresh during a long session emits `TokenChanged`; reconnect
  reuses the persisted token through `checktoken`; `close()` sends no
  `killtoken`; `kill_token()` does.
- Structure change on reconnect and via `modifications` push.
- **Non-vacuity proof:** remove 4004 from the table (it then falls into the
  generic retry with backoff: the "silent reconnect now" test fails), make
  4003 retryable, emit `CONNECTED` on every retry, kill the token in
  `close()`, drop the 300 s condition from the 401 window; each must fail
  named tests. Record in the commit bodies.

## Documentation

- `docs/transport.md`: the policy table (generated from `CLOSE_POLICY` by
  a small script or kept in sync by a test that compares the doc table
  with the code), the event sequence per scenario.
- `docs/decisions/A.7-close-code-policy.md`.
- `CHANGELOG.md` `## Unreleased`; `LIVE-CHECKS.md`: LC-A.7-1 … LC-A.7-5;
  F#10 status (ping disabled carried over; re-observation is LC-A.6-2).

## Out of scope

Repairs and HA logging (B.3/B.29 react to the events), the CLI (A.15),
the long soak (A.16), structure parsing (A.8).

## Rules

- No sleeps on the real clock in tests beyond a few milliseconds.
- Every log line at most once per outage at INFO; per-attempt details at
  DEBUG. No secrets in logs.
- Do not push, tag, publish, open PRs or issues. Do not contact the live
  Miniserver or Home Assistant; no `mcp__loxone__*` tools.
- Conventional commits (`feat(supervisor): …`), bodies citing fork lines,
  R4 §2.8 rows and the incident doc, ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```
  No `Signed-off-by`.

## Verification

```
cd ~/github/wt/aioloxone-A.7
uv sync --locked --all-extras
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
uv run prek run --all-files
```

## Report

README §4.8, plus: the final policy table, every row that is [I] and its
live check, and the event sequences for: Miniserver reboot, firmware
update, user blocked, slots full.
