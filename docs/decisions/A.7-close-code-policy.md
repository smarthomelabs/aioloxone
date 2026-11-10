# ADR A.7: the close-code policy table and the supervisor

- Status: accepted — implements `docs/spec/transport.md` §7 (R.2d) and the
  CG-G10-1 interim rules; recorded by WP-A.7.
- Affects: `src/aioloxone/transport/policy.py` (`ClosePolicy`,
  `CLOSE_POLICY`, `LL_POLICY`, `POLICY_ROWS`, `classify`,
  `reconnect_backoff_seconds`, `reconnect_delay`,
  `should_escalate_auth_failure`), `src/aioloxone/transport/supervisor.py`
  (`Supervisor`, `PassEnding`), `src/aioloxone/transport/session.py`
  (`MiniserverClient.run`, the flip point, structure re-checks),
  `src/aioloxone/transport/tuning.py` (`AUTH_ESCALATION_MIN_*`),
  `docs/transport.md`.

## Context

The library owns reconnection completely (contract §Lifecycle): a consumer
sees `RECONNECTING` and `CONNECTED`, never a socket error. Every signal that
can end a pass — a websocket close code, an LL code inside the auth phase,
the out-of-service header, a network failure, the watchdog — needs exactly
one answer to five questions: retry or stop, how long to wait, which event to
emit, whether the outage is over, and whether the current pass may log in
with the password. Answering them in if-chains spread over the receive loop,
the auth path and the reconnect loop is how the defects of the predecessor
arose (an immediate `AUTH_REQUIRED` on a rebooting device's 401, the
2026-09-02 incident; retry storms; duplicate availability events).

The close-code *meanings* are Loxone's [D v16 p. 9, 35] and live in
`docs/spec/auth.md` §8.1. The *actions* are this library's decisions [P];
none of the 4004/4005/4007/4008 actions has been exercised on hardware.

## Decision

1. **One table, one row schema.** `ClosePolicy` has the nine columns of
   transport §7.4 (`retry`, `fatal`, `min_delay`, `reset_backoff`,
   `password_login`, `event`, `reason`, `error`, `log_level`) plus the row's
   name. `CLOSE_POLICY` maps close codes, `LL_POLICY` maps LL codes, and
   `POLICY_ROWS` lists every row once; `classify(error)` is the single place
   that maps a pass ending to a row. The vectors `close-*`/`code-*` are
   matched exactly (all nine keys), and the table in `docs/transport.md` is
   compared with `POLICY_ROWS` by a test.
2. **No `check_token` column** (transport §7.4, T-29), although the package
   prompt listed one: every pass runs the stored-token path
   (`authwithtoken`), never a pre-auth `checktoken` (auth §4.4), and a
   password login happens only through the auth machine's dead-token branch
   (auth §4.7). 4004/4005 therefore reconnect promptly from attempt 0 with
   the stored token; the machine decides any login.
3. **Never retried: 4003, 4006, LL 423, and an escalated credentials
   rejection.** `FATAL_CLOSE_CODES = {4003, 4006}` is a named constant with an
   unreachability test. These rows flip to `AUTH_REQUIRED`, emit
   `AuthRequired(reason)` and carry the contract error out of `run()`.
4. **Everything a server can send is retryable.** An unlisted close code is
   the `unknown-close-code` row; a library error the table does not name (a
   403 on `getjwt`, an unsupported answer on a reconnect) is a fact about the
   server and is retried like a lost connection [P — §7.2's rationale: a
   stop would need a human reload]. Only an exception that is no
   `LoxoneError` — a defect in this library — propagates; during supervision
   it also closes the session so a consumer that does not await `run()` still
   sees it end.
5. **Back-off** `min(300, 2ⁿ)` s, scaled by a jitter factor in [0.5, 1.0]
   from an injected `random.Random`, then raised to the row's floor. A pass
   that reaches `CONNECTED` ends the outage (attempt 0 again).
6. **The 401 window** (transport §7.5, the 2026-09-02 incident): a
   password-login rejection is retried quietly until at least 5 consecutive
   rejections span at least 300 s. "Consecutive" is literal: any other ending,
   or a pass that reached `CONNECTED`, starts the count over. The thresholds are
   [I] (LC-R.2d-2) and live in `tuning`. **Owner ruling 2026-11-11** (amends
   CG-G10-1 interim rule 4): under `run()` a first-pass 401 enters the same
   window — retried with back-off, the session stays `CONNECTING` (a retry
   before the first `CONNECTED` is no `RECONNECTING` flip), `AuthRequired`
   only past the line. First-pass 4003/4006/LL 423 stay immediate and emit
   nothing (rule 4 unchanged for them); a bare `connect()` still raises its
   own pass's 401.
7. **One flip point.** `ConnectionChanged` is emitted only where the
   lifecycle state changes, and only on a real change, so the failed
   attempts of one outage emit nothing. `SlotsExhausted` and `OutOfService`
   fire once per outage (the pump no longer emits `OutOfService` itself).
8. **One session object across passes.** The supervisor takes a pass
   function (`run_pass`), not a client factory: subscriptions, the
   structure cache and the auth machine's per-session `refresh_failures`
   (auth §4.10, T-70) must survive a reconnect, and a fresh client per pass
   would reset them.
9. **Structure changes** (transport §7.7): every pass compares the version
   token with the applied structure's marker; the live `modifications`
   global state runs the same gate on the live socket, holding tables until
   the new structure is applied and announced.

## Consequences

- Adding or changing a rule is one row edit; the vectors and the docs test
  catch drift.
- The four [I] rows each have a live check (LC-A.7-1 … LC-A.7-3 for
  4004/4005, 4007, 4008; LC-R.2d-2 for the 401 window); LC-A.7-5 covers the
  `modifications` signal.
- A consumer that never calls `start_updates()` gets no reconnection — the
  CG-G10-1 interim rule — and a consumer that wants the single call uses
  `run()`.
