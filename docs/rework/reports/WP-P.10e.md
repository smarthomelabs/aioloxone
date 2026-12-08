# WP P.10e — a `FakeClient` push before arming waits for the arming tables

* Branch `wp/P.10e-prearm-push`, from `main` at `f570346`.
* Brief: the orchestrator's P.10e prompt (kept outside the repository); the defect
  is the "new, minor" finding of the P.10d recheck report (P.0 work package, kept
  outside this repository), left for a later package with its fix hint.
* Outcome: `FakeClient.push()`/`push_text()` before `start_updates()` now set the
  device store only — the arming tables deliver the value once, and a pass that
  never arms delivers nothing at `close()`, exactly what the loopback fake and the
  wire do. One commit, test-first, non-vacuity run included.

## 1. The defect

From the P.10d recheck (quoted):

> **What happens.** A value pushed before the stream is armed is now delivered at
> `close()`, where the wire delivers nothing. `push()` posts to the queue whether
> or not the stream is armed (`client.py:688-694`), and the new drain flushes that
> queue at teardown. Measured with `/tmp/p10d-recheck/prearm_push.py`:
> - never connected, then `push`, then `close`: the fake delivers `[1.0]`, the
>   wire `[]`;
> - `connect`, then `push`, then `close`: the fake delivers `[1.0]`, the wire `[]`.
>
> **Fix, in a later package.** Make `push`/`push_text` before arming only update
> the device store, since `start_updates()` already delivers that store through
> `_initial_tables`. Alternatively, have `_drained` drop queued state items when no
> stream was ever armed. Then add a parity arm for it.

The recheck found the close-flush half of the divergence; measuring it in full
(§2) showed a second half the recheck did not name: once the stream *did* arm,
the fake delivered the pre-arm push **twice** — the queued pre-arm item and the
`_initial_tables()` item.

## 2. What the wire does (measurement)

Script: the session's `p10e/prearm_measure.py` (kept outside the repository, like
the recheck's). It subscribes before connecting, pushes `1.0` and `"hello"` before
arming, then runs six scenarios on both fakes: arm / never arm / never connect,
each ending at `close()`.

Measured on `main` before the fix (in-memory = `FakeClient`, loopback = the wire
fake through `run_harness`):

| scenario | loopback (wire) | in-memory (main) |
|---|---|---|
| push before arm → `start_updates()` → `close()` | each value delivered **once**, with the arming tables | each value delivered **twice** (queued item + initial-tables item) |
| connect → push → `close()` (never armed) | **nothing** delivered | `[1.0, 'hello']` delivered at `close()` |
| never connect → push → `close()` | **nothing** delivered | `[1.0]` delivered at `close()` |

So the wire's semantics are: a pre-arm push updates the device store only —
`_broadcast` writes only to conns with `status_enabled` (`server.py:1049`) — and
the arming tables, built from that store (`_enable_status` → `_table_frames()`,
`server.py:1657`, `_table`, `server.py:1634`), carry it exactly once. The
recheck's first fix hint is the one this package takes; the alternative (dropping
queued items in `_drained` when never armed) would have left the double delivery
at arm time untouched.

The same script after the fix — every scenario agrees (the loopback's extra
`TokenChanged` is the known token difference, filtered by the parity projection):

```text
--- loopback/arm
    snapshot_after_push_before_arm: None
    before_close: [StateValue(value=1.0, ts=..., confirmed=True), StateValue(value='hello', ts=..., confirmed=True)]
    at_and_after_close: [StateValue(value=1.0, ts=..., confirmed=True), StateValue(value='hello', ts=..., confirmed=True)]
--- in-memory/arm
    snapshot_after_push_before_arm: None
    before_close: [StateValue(value=1.0, ts=..., confirmed=True), StateValue(value='hello', ts=..., confirmed=True)]
    at_and_after_close: [StateValue(value=1.0, ts=..., confirmed=True), StateValue(value='hello', ts=..., confirmed=True)]
--- loopback/noarm
    before_close: []
    at_and_after_close: []
--- in-memory/noarm
    before_close: []
    at_and_after_close: []
--- loopback/never
    before_close: []
    at_and_after_close: []
--- in-memory/never
    before_close: []
    at_and_after_close: []
```

(Full unedited output in the session's temp dir; `ts` values elided here, the two
fake rows per scenario are identical up to the timestamp.)

## 3. Test first (red on `main`)

`tests/testing/test_fake_client.py::test_a_push_before_arming_waits_for_the_stream_and_close_never_flushes_it`
— subscribe before connect, push before `start_updates()`, arm, assert one
delivery; then a second fake that never arms, asserting nothing arrives at
`close()`. Run on `main` before the fix:

```text
        await client.connect()
        client.push(SWITCH_STATE_UUID, 1.0)
        assert values.items == [], "a pre-arm push must not reach a subscriber before the stream arms"
        await client.start_updates()
>       (delivered,) = await values.next()
        ^^^^^^^^^^^^
E       ValueError: too many values to unpack (expected 1, got 2)

tests/testing/test_fake_client.py:176: ValueError
=========================== short test summary info ============================
FAILED tests/testing/test_fake_client.py::test_a_push_before_arming_waits_for_the_stream_and_close_never_flushes_it
1 failed in 0.17s
```

The parity arm
`tests/testing/test_fake_client_equivalence.py::test_a_pre_arm_push_is_one_behaviour_on_both_fakes`
runs the same scenario — an empty store, subscribe, connect, push a value and a
text, then arm or not, then close — against both fakes and projects the delivery
order, the last value per uuid, the text events and the connection flips. On
`main`, the in-memory projection carried four state deliveries and two text
events where the loopback carried two and one:

```text
E         At index 0 diff: {'state_deliveries': [('0f1e5a17-4002-4a01-a1b2c3d4e5f64002', 21.5), ('0f1e5a17-5002-4a01-a1b2c3d4e5f65002', 'hello'), ('0f1e5a17-4002-4a01-a1b2c3d4e5f64002', 21.5), ('0f1e5a17-5002-4a01-a1b2c3d4e5f65002', 'hello')], 'states': {...}, 'text_event': ['hello', 'hello'], 'events': [('text_state', None), ('text_state', None), ('connection', None), ('connection', None)], 'connection': []} != {'state_deliveries': [('0f1e5a17-4002-4a01-a1b2c3d4e5f64002', 21.5 ...
E
E         ...Full output truncated, use '-vv' to show

tests/testing/test_fake_client_equivalence.py:239: AssertionError
=========================== short test summary info ============================
FAILED tests/testing/test_fake_client_equivalence.py::test_a_pre_arm_push_is_one_behaviour_on_both_fakes
1 failed, 7 passed in 0.43s
```

(The `connection: []` in that first run is a projection gap of the runner, not a
fake difference: the runner did not subscribe to `subscribe_connection` yet. With
the subscription added the arm still failed — `1 failed in 0.78s` — on the double
delivery alone.)

## 4. The fix

`src/aioloxone/testing/client.py`, one flag and two guards:

* `_stream_armed` starts `False` (`__init__`); `start_updates()` sets it `True`
  **before** `_initial_tables()` runs, so the arming tables deliver the store —
  including the pre-arm push — exactly once, and the idempotent second call and
  the reconnect path keep it armed as the wire's latch does.
* `push()` and `push_text()` update `_device_states` and return before arming: no
  `_apply_state`, no queue post, no `TextStateEvent`. Redaction is untouched —
  `_initial_tables()` → `push_text()` redacts at delivery time as today.
* The echo path (`command` → `matching_echo` → `push`, `client.py:633`) shares the
  guard for free, so a command executed between `connect()` and arming behaves as
  the wire does: the store moves, the arming tables carry it.

`snapshot()` keeps returning `None` before the first `CONNECTED` on both sides
(measured, §2), and `test_start_updates_delivers_connected_and_enables_the_snapshot`
— the initial-snapshot test — is unaffected: the flag is set before
`_initial_tables()`.

## 5. Green, and non-vacuous

Both new tests pass with the fix (`80 passed in 0.68s` over the two modules), and
the whole of `tests/testing` passes (§6).

Non-vacuity: with the `push` guard reintroduced as `if False:` (defect back),

```text
=========================== short test summary info ============================
FAILED tests/testing/test_fake_client.py::test_a_push_before_arming_waits_for_the_stream_and_close_never_flushes_it
FAILED tests/testing/test_fake_client_equivalence.py::test_a_pre_arm_push_is_one_behaviour_on_both_fakes
2 failed in 0.34s
```

`Non-vacuous: reverting the _stream_armed guard in push() fails
test_a_push_before_arming_waits_for_the_stream_and_close_never_flushes_it and
test_a_pre_arm_push_is_one_behaviour_on_both_fakes (2 failed)`

The guard was then restored and the run re-greened (§6).

## 6. Gates

All with `uv run --frozen` on the worktree, after commit `8e1108c` (the pre-commit
hook ran ruff, mypy --strict, the secrets scan, the protected-files check, the
commit-trailer check, the guard parity, the provenance gate and the fast pytest
subset on the same diff; all passed).

`pytest -q tests/testing`:

```text
TOTAL                                     13974   5507   3646    343    56%

12 files skipped due to complete coverage.
Coverage JSON written to file coverage.json
355 passed in 20.10s
```

Full `pytest -q`:

```text
Legend:
  Outliers: 1 Standard Deviation from Mean; 1.5 IQR (InterQuartile Range) from 1st Quartile and 3rd Quartile.
  OPS: Operations Per Second, computed as 1 / Mean
4788 passed in 404.84s (0:06:44)
```

`scripts/check_coverage.py`:

```text
  98.88 %  src/aioloxone/testing/client.py  (statements 553, missing 2)
...
check_coverage: OK - all 67 modules are above 95.00 %.
```

The two missing lines of `client.py` (689, 1002) are pre-existing paths — the
verify-waiter cancel and the not-connected `_reconnect` guard — not this
change's; the new guards are covered.

`mypy`:

```text
Success: no issues found in 202 source files
```

`ruff check`:

```text
All checks passed!
```

`ruff format --check`:

```text
203 files already formatted
```

## 7. Changelog

One line under `## Unreleased` `### Fixed` (the section the recent work packages
append to), user impact first:

```text
- A test driving `aioloxone.testing.FakeClient` no longer sees a state it
  pushed before `start_updates()` delivered twice once the stream arms, nor
  delivered at `close()` on a pass that never arms: the pre-arm push sets
  the device store only, and the arming tables carry it once — the delivery
  the loopback fake gives (WP-P.10e).
```

## 8. Notes and what I did not do

* `docs/spec/testing.md` §5.2 states the push semantics but not the pre-arm case;
  §12.4 states parity with the wire but not this scenario either. The brief and
  the recheck report are the directive, and the brief bounds the diff to
  `src/aioloxone/testing/client.py`, its tests and the CHANGELOG line, so the
  spec is not edited here — the new parity arm is the executable statement of the
  rule.
* The measurement script and its outputs live in the session temp directory, not
  in the repository.
* Nothing else moved: `server.py`, the harness and the transport are untouched;
  no push, tag or merge was made.
