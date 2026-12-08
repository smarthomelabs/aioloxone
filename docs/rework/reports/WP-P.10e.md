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

---

# P.10e2 — fix round 1: a pre-arm text push keeps the icon it was given

* Branch `wp/P.10e-prearm-push`, base `cc20d2c` (the P.10e tip).
* Directives: the independent review of P.10e (`P.10e-review-ds.md`, a P.0
  document kept outside this repository) — verdict FIX FIRST on one measured
  gap, plus two suggestions.
* Outcome: the one defect is fixed — a text pushed before `start_updates()`
  now reaches the arming text table with the icon the push was given, which is
  what the loopback fake does — and both suggestions are taken: the parity arm
  gained a never-connect pass, and the `docs/spec/testing.md` §5.2 gap is
  recorded here as a follow-up instead of edited. Scope: `client.py`, its two
  test modules, one `CHANGELOG.md` line, this section.

## 1. The finding, measured here

The review's Minor 1, restated: `push_text` returned before it posted, and
`_initial_tables()` re-pushed the stored text through `push()` →
`push_text()` with the **default** icon. So a pre-arm `push_text(...,
icon_uuid=X)` lost `X`, while the loopback fake — which keeps the icon it was
pushed (`server.py:787`, read by `_table`, `server.py:1640`) — carried it.

Reproduced on `cc20d2c` with a four-line script (temp directory, not the
repository), one text pushed pre-arm with an icon that is not the default:

```text
pre-arm   []
post-arm  [TextStateEvent(uuid='…-5002-…', icon_uuid='…-7001-…', text='hello'), ConnectionChanged(CONNECTED)]
```

`…-7001-…` is `DEFAULT_ICON_UUID`; the push named `…-7002-…`. Post-arm both
fakes carried the custom icon, so the divergence is the pre-arm path alone —
as the review scoped it.

## 2. The fix (`src/aioloxone/testing/client.py`, +7 / −3)

One dictionary beside the device store, one line in each push path — the same
mechanism the loopback fake uses, not a second rule:

* `__init__`: `self._text_icons: dict[str, str] = {}` — the icon each text
  state was pushed with, because a text table entry is icon uuid + text
  (protocol §5.1).
* `push_text`: `self._text_icons[uuid] = icon_uuid`, **before** the
  `_stream_armed` guard, so a pre-arm push keeps it.
* `push`: `push_text(uuid, value, icon_uuid=self._text_icons.get(uuid,
  DEFAULT_ICON_UUID))` — the by-type dispatch keeps the icon too, as the wire
  fake's does, and `_initial_tables()` goes through `push`, so the arming table
  now carries it without a line of its own.
* The `push_text` docstring now says the pre-arm call keeps the icon as well as
  the text.

Nothing else moved: redaction still happens at delivery time, the guard is
still on arming, and no other path gained a branch.

## 3. Tests (red first, then green)

`tests/testing/test_fake_client.py::test_a_text_push_keeps_the_icon_it_was_given`
— the direct pin: a pre-arm `push_text` with `CUSTOM_ICON_UUID` delivers
nothing, the arming table delivers `(uuid, CUSTOM_ICON_UUID, "hello")`, a later
`push()` of the same uuid keeps the icon, and `close()` adds no delivery. Red on
`cc20d2c`, failing on the icon, not on a count:

```text
E  At index 0 diff: ('0f1e5a17-5002-…5002', '0f1e5a17-7001-…7001', 'hello') !=
                    ('0f1e5a17-5002-…5002', '0f1e5a17-7002-…7002', 'hello')
FAILED tests/testing/test_fake_client.py::test_a_text_push_keeps_the_icon_it_was_given - 1 failed, 72 deselected in 0.21s
```

`tests/testing/test_fake_client_equivalence.py::test_a_pre_arm_push_is_one_behaviour_on_both_fakes`
— the parity arm now pushes the text through each fake's own `push_text` with
the custom icon and projects `(uuid, icon_uuid, text)`, so the icon is part of
what the two fakes must agree on. Red on `cc20d2c`:

```text
E  'text_event': [('0f1e5a17-5002-…5002', '0f1e5a17-7001-…7001', 'hello')]   <- in-memory
E  'text_event': [('0f1e5a17-5002-…5002', '0f1e5a17-7002-…7002', 'hello')]   <- loopback
1 failed, 7 deselected in 0.41s
```

**Non-vacuous.** With both new tests in place, only the source hunk reverted
(`git checkout -- src/aioloxone/testing/client.py`, then the fixed file restored
from a copy):

```text
2 failed, 79 deselected in 0.32s
```

Non-vacuous: reverting the `_text_icons` tracking in `push_text`/`push` fails
`tests/testing/test_fake_client.py::test_a_text_push_keeps_the_icon_it_was_given`
and `tests/testing/test_fake_client_equivalence.py::test_a_pre_arm_push_is_one_behaviour_on_both_fakes`.

Against `main`'s `client.py` (`git show main:… > …`, restored the same way):
`2 failed, 79 deselected in 0.46s` — so both arms are red on the base commit,
not only on the P.10e tip.

## 4. The two suggestions

1. **A never-connect arm — taken.** `_observe_a_pre_arm_push` now takes a
   `mode` (`"arm"`, `"noarm"`, `"never"`) instead of `arm: bool`, and `"never"`
   skips `connect()` altogether: subscribe, push a value and a text, close. The
   assertions pin `[]` deliveries and `["closed"]` for that pass on both fakes,
   so the report's own §2 third row — never connected, then push, then close —
   is a regression pin rather than a probe. Measured only as a whole: the parity
   test fails on `main`'s `client.py` (§3), which is where that row diverged;
   I did not isolate the never pass from the other two in that run.
2. **The `docs/spec/testing.md` §5.2 follow-up — recorded, not edited.** The
   review is right that the spec and the code now disagree: §5.2 (`:248`) says
   `push(uuid, value)` broadcasts, with no pre-arm qualifier, and §12.4, which
   the `push` docstring cites, is the fault-and-parity section. The brief bounds
   this round to `client.py`, its tests, the changelog line and this report, so
   the sentence is not in the spec. What a package allowed to touch `docs/spec/`
   should add to §5.2, as a proposal for the owner:

   > 5.2 … Before `start_updates()` there is no stream to broadcast on: `push`,
   > `push_text` and an echo rule set the device store only — the text with the
   > icon it was given — and the arming tables deliver it once, when the stream
   > arms. A pass that never arms delivers nothing, `close()` included
   > [D — the arming tables carry the device's states, protocol §5, §2 row for
   > `enablebinstatusupdate`; measured on the loopback kit].

   Until that lands, the executable statement is the parity arm in §3 above,
   and `push`'s docstring cites §12.4, which is where the parity rule lives.

## 5. Gates

`uv run --frozen pytest -q -p no:cacheprovider tests/testing`:

```text
356 passed in 25.27s
```

Full `uv run --frozen pytest -q -p no:cacheprovider`:

```text
4789 passed in 370.79s (0:06:10)
```

`uv run --frozen python scripts/check_coverage.py`:

```text
  98.88 %  src/aioloxone/testing/client.py  (statements 555, missing 2)
check_coverage: OK - all 67 modules are above 95.00 %.
```

The two missing lines are `692` and `1006` — the same two pre-existing paths the
P.10e report named at `689`/`1002` (the verify-waiter cancel and the
not-connected `_reconnect` guard), shifted by the four lines this round adds.
The new lines are covered.

`uv run --frozen mypy`:

```text
Success: no issues found in 202 source files
```

`uv run --frozen ruff check .`:

```text
All checks passed!
```

`uv run --frozen ruff format --check .`:

```text
203 files already formatted
```

`uv run --frozen prek run --all-files` (the brief did not list it; rule 12 of
`AGENTS.md` does):

```text
check yaml...................................................................................Passed
check json...................................................................................Passed
check toml...................................................................................Passed
check for broken symlinks....................................................................Passed
check for added large files..................................................................Passed
detect private key...........................................................................Passed
fix end of files.............................................................................Passed
trim trailing whitespace.....................................................................Passed
ruff check...................................................................................Passed
ruff format..................................................................................Passed
Detect hardcoded secrets.....................................................................Passed
mypy --strict................................................................................Passed
protected files (owner-only list, licence, policy, released CHANGELOG).......................Passed
guard parity (scripts/guard/* against PARITY.sha256).........................................Passed
agent files in sync with AGENTS.md...........................................................Passed
agent files meta test........................................................................Passed
provenance gate (report-only until WP-R R.3).................................................Passed
pytest (fast subset, no network).............................................................Passed
```

## 6. Changelog

One line under `## Unreleased` `### Fixed`, after the P.10e line, user impact
first:

```text
- A text pushed on `aioloxone.testing.FakeClient` with its own `icon_uuid`
  now reaches a subscriber with that icon. A text entry is icon uuid + text,
  so the device keeps the icon with the text: the arming table carries the
  icon the push was given, and a later `push()` of the same text keeps it,
  as the loopback fake already did. Before, the arming table carried the
  fake's default icon, so a test that named an icon before `start_updates()`
  silently read the default (WP-P.10e).
```

## 7. What I did not do

* No spec or `docs/contract.md` edit — the §5.2 wording is proposed in §4.
* No change to `server.py`, the harness, the transport, the fault vocabulary or
  the public API: `push_text`'s signature and `DEFAULT_ICON_UUID` are unchanged,
  and `_text_icons` is private state on one fake.
* Nothing in the brief's rule list was touched: no reference repository, no
  `legacy/`, no network, no stash, no `--no-verify`, no `SKIP=`, no protected
  path, no recorded fixture, no push, tag or merge; every path above is inside
  this repository, and the two probe scripts lived in the session temp directory.
