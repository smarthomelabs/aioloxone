# ADR A.4: token refresh and kill policy

- Status: accepted — implements owner decision D7 (contract review,
  2026-11-01); recorded by WP-A.4.
- Affects: `src/aioloxone/protocol/auth.py` (`AuthMachine`,
  `refresh_delay`), `src/aioloxone/protocol/const.py`
  (`TOKEN_PERMISSION`, `MAX_REFRESH_DELAY`, `TOKEN_REFRESH_MAX_FAILURES`,
  `TOKEN_REUSE_MIN_SECONDS`), `docs/protocol/auth.md`.

**D7 amendment (2026-12-29)** [P]. For points 5 and 6 below, see
[auth §§4.7–4.8](../spec/auth.md). Explicit best-effort revocation also
covers this client's unused validation and superseded tokens. Token-only
sessions fail on a dead token without attempting a password login.

## Context

A Loxone token is a long-lived credential (permission 2: hours,
permission 4: weeks). Three implementations disagreed:

- the fork requested permission 2 and refreshed after **half the
  remaining lifetime**; it killed the token when repeated auth failures
  exhausted its counter;
- lxcommunicator [X] refreshes at `min(0.9 × remaining,
  MAX_REFRESH_DELAY = 1 day)` and kills only when the Miniserver
  answers the *token command itself* with a token error — never after a
  refresh died for connection reasons;
- the v16.0 document [D p. 31–32] offers `checktoken` before use and
  warns that a `Code 200` proves nothing.

The dangerous failure mode is asymmetric: refreshing too late costs a
reconnect; killing a valid token because a *socket* failed costs the
user a re-auth prompt (and, with permission 4, was never the plan).
AGENTS.md therefore already forbids killing after a connection-reason
refresh failure, and R4 §5 M11 says "Do not invalidate".

## Decision

1. **Permission 4** (`TOKEN_PERMISSION`), per owner decision D7 — app
   permission, weeks-long tokens. The fork's 2 is not carried over.
2. **Refresh at `refresh_delay = min(0.9 × remaining, 1 day)`**, driven
   by `on_tick(now)`; the helper is the single tuning knob (lxcomm's
   shipped rule, adopted because it bounds the worst case to one day of
   clock drift regardless of token length).
3. **Check, then use.** A stored token is reused only with more than
   `TOKEN_REUSE_MIN_SECONDS` (100 s) to live [O fork]; on connect the
   machine runs `checktoken` first and only then `authwithtoken`
   (LC-A.4-2 observes this on the house).
4. **Failure never kills.** A failed refresh keeps the stored token and
   retries on the next tick; after `TOKEN_REFRESH_MAX_FAILURES` (3) the
   machine ends the attempt with `Fail(LoxoneTokenError)` — no
   `killtoken`. A socket close while `REFRESHING` counts as one failure
   and the token survives for the next `start()`.
5. **Kill only on entry removal.** `request_kill()` is called by the
   integration exactly when the config entry is removed — not on reload,
   not on error storms. The token persists across reloads via the
   contract's token-persistence callback. The kill uses the documented
   `killtoken/{HMAC(key, token)}/{user}` form; whether the Miniserver
   actually requires it (the fork sent the raw token) stays open as
   F#12.
6. **Dead-token codes are 401 and 477** (`_TOKEN_DEAD_CODES`): the
   token is *dropped*, never killed, and one password login runs.
   Whether fw 17 ever sends 477 is LC-A.2-1 (open); the mapping lives
   in one constant so an observed code is a one-line change.

## Consequences

- Transport (A.6/A.7) needs only: a monotonic tick, the persistence
  callback on `TokenChanged`, and a kill hook on entry removal. No
  retry policy in the machine.
- With permission 4 and the 1-day cap, refreshes happen daily on
  healthy weeks-long tokens — visible in debug logs; LC-A.4-1 confirms
  the schedule and that permission 4 tokens really last longer on the
  house.
- A clock jump (HA restore from snapshot) can make `remaining` negative
  → `refresh_delay` returns zero → refresh immediately; a token the
  server already rotated answers normally and `TokenChanged` persists
  the newest copy.
- Non-vacuity: `killtoken` after the third failed refresh fails
  `test_three_failed_refreshes_fail_without_killtoken`; see commit
  bodies on `wp/A.4-crypto-and-auth`.
