# P.6 — session lifecycle: design note

Status: **spec step**, 2026-12-05, for the builder of work package P.6
(core plan `P.0/reports/core-plan.md` §5.1 row P.6). Findings fixed:
**L-M1, L-M2, L-M3, L-M6, L-m6** of the aioloxone review of `main` @ `e4ecd1f`
(`P.0/reports/aioloxone-review.md`). The normative text is in
`docs/spec/transport.md` (§1.3, §3.7, §4.4, §7.6) and in the contract item
**CG-P6-1** of `docs/spec/contract-pending.md`. This note explains the design
and gives the builder's test plan. Where the note and the spec differ, the
spec binds (`docs/spec/README.md` P-1).

Nothing here is a protocol statement: every rule is a policy of this library
[P]. No Miniserver behaviour changes, so there is no `LIVE-CHECKS.md` entry.

## 1. What is wrong today

The places below are in `src/aioloxone/transport/session.py` as of this
branch.

| Finding | Mechanism (read on this branch) |
|---|---|
| L-M1 | `_invoke` (`:1563`) runs every callback inline in the receive task, a child of the pass's `TaskGroup` (`:970-972`). `close()` → `_end_pass` (`:1133`) cancels the session task and awaits it. The session task waits in `TaskGroup.__aexit__` for the receive task, and the receive task is inside the callback, which waits for `close()`. Neither side unwinds. |
| L-M2 | The same inline call. While a callback awaits `command()`, the pump is suspended inside the callback, so the reply that would resolve the command is never read and the command times out. A slow async callback also holds every later frame, keepalive replies included, and the watchdog (`websocket.py` `last_frame_at`, set only when the pump reads) can end the pass. |
| L-M3 | `_end_pass` wraps `await main` in `contextlib.suppress(asyncio.CancelledError)` (`:1139-1140`). It cannot tell "main was cancelled" from "the caller of `close()` was cancelled", so a caller's cancellation is swallowed. |
| L-M6 | `_may_start_pass` (`:458`) returns `False` while a session task runs. The second `connect()` then returns at once, before the structure exists, and still runs `self._auth_failures.clear()` (`:430`) on the shared ledger. |
| L-m6 | `docs/contract.md` §Callback rule says the implementation "checks with `inspect.iscoroutinefunction` and never awaits a sync callback". `_invoke` uses `inspect.isawaitable(result)`, so it awaits anything a sync callback returns, a `Task` included. |

## 2. Subscriber dispatch model

### 2.1 One dispatcher task, one FIFO queue

- The session owns one **dispatch queue**, an unbounded FIFO of *items*.
  An item is one contract event (`StateValue` with its uuid, or a
  `SessionEvent`) or one *barrier marker* (§2.5).
- One **dispatcher task** (`name="aioloxone-dispatch"`) takes items in order
  and delivers each one. It is **never** a child of a pass's `TaskGroup` and
  never the session task. It is a sibling the session owns directly.
- Everything that delivers today enqueues instead: `_apply_state`, `_emit`
  (and through it `_set_state`, the supervisor's `flip` and `emit`, and
  `_on_auth_event`'s `TokenChanged`). Enqueueing never awaits and never
  blocks. It is a synchronous append. The internal `Awaitable` signatures of
  `Flip` and `emit` may stay as they are.
- The pump keeps doing everything that is not delivery: it applies
  `self._states`, settles read-back waiters, resolves command replies and
  runs the structure re-check. **None of these waits for a callback.**

As a result a callback can await any session method. The pump that routes
the reply runs in another task (L-M2), and the pass teardown never waits for
the task the callback runs in (L-M1).

### 2.2 Lifetime of the dispatcher

- **Start:** an enqueue starts a dispatcher when none is alive.
- **Stop:** the dispatcher returns when its queue is empty **and** no
  session task is alive (`self._main` is `None` or done). It checks this
  after every item, and when it wakes on an empty queue. There is no stop
  flag. So after `close()`, after a failed `connect()` or
  `start_updates()`, and after `run()` ends, the dispatcher drains what is
  queued and goes away by itself. "Nothing keeps running" (contract
  §Lifecycle) holds without a second teardown path.
- At most one dispatcher delivers at a time. A new one is started only by an
  enqueue that finds the previous one returned, which it does only with an
  empty queue. FIFO order therefore holds across a restart.
- Between `connect()` and `close()` the dispatcher may sit idle on the empty
  queue. That idle task is expected. `close()` still leaves no task behind
  (§4).

### 2.3 Ordering

- One FIFO for all subscribers keeps **every** contract ordering guarantee:
  per-uuid order (guarantee 2), `StructureChanged` before the states of new
  controls (guarantee 3, because the pump enqueues in the order it applies),
  and `ConnectionChanged` flips in the order they happened.
- Deliveries are **serial**. The dispatcher calls one callback, awaits it
  when it returned an awaitable (§2.4), then calls the next. A slow callback
  delays every later delivery, but no longer the pump, the watchdog, the
  keepalive or any command reply. That is the CG-1 consequence restated
  (transport §4.4).
- **Who receives an item is decided when it is delivered**, not when it was
  queued. The dispatcher reads the subscriber list as it takes the item,
  and copies it so a callback may subscribe or unsubscribe during delivery.
  Consequence, normative: once an unsubscribe handle returns, that callback
  never starts again. One that is already running finishes.
- **Session reads may be ahead of the event.** `state`, `snapshot()`,
  `structure` and `stats` reflect the pump, and the pump may already have
  applied newer values than the one being delivered. A callback that reads
  them sees a value **at least as new** as its event, never an older one.
  For transport §7.7 this means: a `StructureChanged` callback reading
  `session.structure` sees the structure the event announces, or a later
  one, never the one it replaced. A `ConnectionChanged` callback reading
  `session.state` may see a later state. The event's `state` is the flip it
  reports. This is a clarification. The contract never promised lock-step.

### 2.4 What is awaited (L-m6)

Rule [P — owner ruling CG-1, 2026-11-01, `docs/provenance/contract-gate.md`:
"A callback may return an awaitable; the transport awaits it."]: the
dispatcher calls `cb(payload)`. **If the result is awaitable**
(`inspect.isawaitable(result)`), it awaits it. Any other result is
ignored. This is today's code (`session.py:1567`), and it follows the
owner's ruling. What is wrong is the contract sentence ("checks with
`inspect.iscoroutinefunction` and never awaits a sync callback"). That
sentence contradicts CG-1, and it would also miss a `lambda` returning a
coroutine or an object with an `async def __call__`. CG-P6-1 corrects the
sentence to the ruling. The code keeps its test, and only moves it into
the dispatcher.

Consequence, stated so nobody is surprised: a sync callback that **returns**
a `Task` or `Future` has it awaited. Delivery then waits for that task, but
the pump no longer does. Home Assistant's `@callback` style returns `None`
and is unaffected. Owner question Q1 offers the narrower "coroutine
objects only" rule, which needs a new ruling because it narrows CG-1.

The annotation `Callable[[X], None | Awaitable[None]]` stays (no interface
change).

### 2.5 Barriers: what "delivered before it returns" means now

Three operations promise that an event has reached subscribers when they
return:

- `connect()`: the login's `TokenChanged` (owner ruling 2026-11-08,
  transport §3.1/§8.1);
- `start_updates()`: the first `ConnectionChanged(CONNECTED)` (contract
  ordering guarantee 1, transport §3.7 step 3);
- `close()`: the final `ConnectionChanged(CLOSED)` (transport §7.6).

`run()` also delivers `AuthRequired` before it raises a fatal row's error.
With a queue, each of these operations ends with a **barrier**. It enqueues
a marker and awaits a future that the dispatcher resolves when it reaches
the marker, so everything enqueued before it has been delivered. A marker
is never passed to a subscriber.

**Inside dispatch context there is no barrier wait** (§2.6). Waiting there
would wait for the very callback that is running. Those calls return as
soon as their own work is done. The events they enqueued are delivered
after the current callback returns.

### 2.6 Dispatch context

The dispatcher sets a module-level `contextvars.ContextVar` to the session's
identity around each callback call, and resets it afterwards. `asyncio`
copies the context into every task created inside the callback, so a task
the callback spawns, awaited or not, is also in dispatch context. Session
methods use this one test, "am I in this session's dispatch context?", to
decide:

- barriers (§2.5) are skipped;
- `close()` does not cancel the dispatcher (§4.2).

A context var is chosen over `asyncio.current_task() is dispatcher` because
the M1 pattern has a second form: a callback that does
`await asyncio.create_task(client.close())`. The current-task test misses
that form and deadlocks again on the barrier.

### 2.7 Exceptions in callbacks (CG-1)

| Raised by the callback or its coroutine | Outcome |
|---|---|
| any `Exception` | Logged once per callback object at WARNING with `exc_info`, through the existing once-only set. Delivery continues with the next subscriber. The session never ends. |
| `asyncio.CancelledError` while the dispatcher task is **not** being cancelled (`current_task().cancelling() == 0`), for example a callback that awaited a future someone else cancelled | Treated like an `Exception`: logged once, delivery continues. |
| `asyncio.CancelledError` while the dispatcher **is** being cancelled (`cancelling() > 0`) | Propagates. The dispatcher stops (only a cancelled `close()` does this, §4.2). |
| `KeyboardInterrupt`, `SystemExit` | Not caught. |

### 2.8 Back-pressure

The queue is **unbounded**. Bounding it would make the pump wait for
callbacks again, which re-creates L-M2 and, with a callback that awaits a
command, a deadlock that lasts until the timeout. Dropping items would break
"every value in arrival order". Instead:

- a new tuning constant `DISPATCH_BACKLOG_WARN = 10_000` items
  (`transport/tuning.py`, transport §6.2's single tuning module);
- when the queue length reaches it, log **one** WARNING naming the backlog
  size and nothing else (no uuid, no value). The warning re-arms when the
  queue next becomes empty.
- No new `SessionStats` field in this package (owner question Q3).

Sizing: a large house's initial value table is about 5,000 states (protocol
§10.4) and arrives as one burst of 5,000 items. 10,000 leaves room for two
such bursts before a stuck callback is reported.

## 3. State machine

`ConnectionState` and its transitions do **not** change. What changes is
internal:

| Internal state | Before | After |
|---|---|---|
| callbacks run in | the receive task (pass) or the caller's task (`_set_state` from `close()`, `start_updates()`) | the dispatcher task only |
| a state flip and its event | atomic: `_set_state` awaited delivery | `self._state` changes at once and the event is enqueued. Subscribers hear it in order, after the flip. |
| first pass in progress | `self._main` running, the `ready` future local to `_first_pass` | `self._connecting: asyncio.Future[None] \| None`, shared by every concurrent `connect()`, `run()` or `_connect()` caller (§5) |
| closing | `self._closed = True`, then work inline in the caller | `self._closed = True` (the latch, unchanged), plus `self._teardown: asyncio.Task[None] \| None`, one shared teardown task (`name="aioloxone-close"`) that every `close()` call awaits through `asyncio.shield` (§4) |
| dispatcher | none | `self._dispatcher: asyncio.Task[None] \| None`, `self._queue`, the context var (§2) |

## 4. `close()`

### 4.1 Normal call (not in dispatch context)

1. If `self._teardown` is `None`: set the latch `self._closed = True`, then
   start the teardown task. It runs exactly today's work: `supervisor.close()`,
   `_end_pass()`, the `CLOSED` flip (now an enqueue) and settling `_done`.
2. `await asyncio.shield(self._teardown)`.
3. Barrier (§2.5): wait until `CLOSED` has been delivered and the
   dispatcher has returned. The dispatcher returns by itself, because the
   session task is done and the queue is empty.
4. Return.

A second or concurrent `close()` skips step 1 and runs steps 2 to 4. So it
returns once the session is fully closed, not at once as it does today.
That is a change, and not a breaking one: the latch still makes it a
no-op for state and events.

`_end_pass` no longer suppresses `CancelledError` blindly. It waits for the
session task with `await asyncio.wait({main})`, which never raises for the
awaited task's own outcome. Then it lets the caller's own cancellation
propagate. Because `_end_pass` runs inside the shielded teardown task, the
only cancellation it can see there is aimed at the teardown task itself,
which nothing issues.

### 4.2 Cancelled `close()` (L-M3)

If the task calling `close()` is cancelled during step 2 or step 3:

- the teardown task **keeps running** (it is shielded) and finishes the
  pass and socket teardown within one tick. The session is latched closed,
  and `state` is `CLOSED` once the teardown has run;
- `close()` **cancels the dispatcher task**. The callback running at that
  moment gets `CancelledError` at its next await. Items still queued, the
  `CLOSED` event included, are **discarded and never delivered**. Owner
  question Q2 offers "drain instead";
- `close()` **re-raises the `CancelledError`**. It never swallows it,
  whether it came from `task.cancel()` or `asyncio.timeout()`. Inside
  `asyncio.timeout`, the caller sees `TimeoutError`.

A later `close()` waits for the teardown task, does not deliver anything
new, and returns.

### 4.3 `close()` in dispatch context (L-M1)

Steps 1 and 2 run as above. The teardown never waits for the dispatcher, so
awaiting it from a callback is safe. Step 3 (the barrier) is skipped and the
dispatcher is not cancelled. `close()` returns with the pass ended, the
socket closed and `state is CLOSED`. `ConnectionChanged(CLOSED)` is delivered
after the current callback returns, as the last event. Then the dispatcher
returns and nothing is left running.

### 4.4 `run()` and `Supervisor.run`

`run()`'s `except asyncio.CancelledError: await self.close(); raise` stays.
The cancellation was consumed by the `except`, so `close()` completes
normally (barrier included) and `run()` re-raises. The `uncancel()` in
`Supervisor.run` (`supervisor.py:160-165`) absorbs only the cancel that
`Supervisor.close()` issued to the private session task. No caller's
cancellation reaches that task, so it stays as it is. The builder adds a
test that pins this (T-13).

## 5. `connect()`: one shared first pass (L-M6)

- The first caller that finds no first pass in progress creates
  `self._connecting`, a future, and runs the pass and the §7.5 judgement
  (`_judge_first_pass`) exactly as today. It is the only caller that runs
  `self._auth_failures.clear()` or `record()`.
- When it finishes, it settles `self._connecting` with its outcome: success,
  or **the very exception it raises**, judged. Then it runs its barrier.
- Every concurrent caller of `connect()`, `_connect()` or `run()`'s first
  step that finds `self._connecting` pending awaits
  `asyncio.shield(self._connecting)`. Then it runs its own barrier and
  returns or re-raises **the same exception object**. It never touches the
  ledger.
- A caller that arrives after a successful first pass, with the session task
  alive and the structure applied, returns at once (today's
  `test_connect_twice_is_one_pass`).
- `_may_start_pass`'s refusals stay: a closed session, or a supervised
  session whose supervisor ended.

Cancellation:

- **A waiting caller cancelled.** Only that caller raises `CancelledError`
  (the shield). The pass continues for everyone else.
- **The running caller cancelled.** Today's behaviour stays: the pass ends
  (`_end_pass`) and the caller re-raises `CancelledError`. The shared future
  is failed with `LoxoneConnectionError("connect() was cancelled")`, with no
  `reason` and no `code`, mirroring `start_updates()` (`session.py:520`). The
  failure is marked retrieved, so asyncio logs no "never retrieved" warning.
  Waiting callers raise that error, nothing keeps running, and a later
  `connect()` may try again.

`start_updates()` already shares its `_arming` future this way and keeps
doing so. It gains only the barrier.

## 6. Public behaviour changes

Contract v1 rule: deprecate, don't remove. **No public name, signature,
dataclass field or enum member changes.** The interface snapshot
(`docs/provenance/interface/aioloxone/contract.pyi`) is untouched, and
`transport/` has no snapshot file.

| # | Change | Class (contract §Versioning) | Breaking? |
|---|---|---|---|
| B-1 | Callbacks run in a dedicated dispatcher task, no longer in the receive task or the caller's task. A callback may await any session method. | relaxation; contract wording via CG-P6-1 | No |
| B-2 | Delivery is decoupled from application: `state`, `snapshot()` and `structure` may be ahead of the event being delivered (never behind). | clarification (CG-P6-1) | No. Nothing promised lock-step, and the §7.7 promise holds as "the announced structure or newer". |
| B-3 | The contract's callback sentence is corrected to the CG-1 ruling the code already follows: whatever awaitable a callback returns is awaited (L-m6). | contract wording correction (CG-P6-1); no code behaviour change | No |
| B-4 | `close()` re-raises the caller's cancellation (L-M3). Under `asyncio.timeout` this is a `TimeoutError`. | bug fix (asyncio convention) | No |
| B-5 | A cancelled `close()` cancels the running callback and drops the undelivered events, `CLOSED` included. | new rule (CG-P6-1) | No (previously a hang) |
| B-6 | `close()` from a callback returns before `CLOSED` is delivered. `CLOSED` arrives after the callback, as the last event. | new rule (CG-P6-1) | No (previously a permanent deadlock) |
| B-7 | A second or concurrent `close()` waits for the teardown instead of returning at once. | clarification | No |
| B-8 | A second concurrent `connect()` waits for the first pass and returns or raises its outcome (L-M6). | bug fix (the docstring's promise) | No |
| B-9 | `connect()` and `start_updates()` called from dispatch context return without waiting for their events to be delivered. | new rule (CG-P6-1) | No |
| B-10 | A backlog warning at `DISPATCH_BACKLOG_WARN` queued items. | additive log line | No |

`CHANGELOG.md` `## Unreleased` (the builder writes it, user impact first):
under **Fixed**, B-1, B-4, B-6 and B-8 as four plain sentences; under
**Changed**, B-2.

Integration impact (for the integration owner, not this package): the
integration's callbacks are sync and schedule tasks. Nothing it does today
changes meaning. Tests that read an event list right after an
`await client.<op>()` keep working because of the barriers. A test that pushes a value and reads
the subscriber list **without yielding** now needs a yield (the transport
tests already use `eventually`).

## 7. Test plan for the builder

Ground rules: the shipped `FakeMiniserver` over loopback, steered only
through its public API (`tests/transport/conftest.py` header, testing.md
§5). Put the tests in `tests/transport/test_session_lifecycle.py`. Every
await that a reverted fix would turn into a hang runs under
`async with asyncio.timeout(5)`, so a regression **fails** instead of
hanging CI. Every test names its non-vacuity revert. The builder performs
each revert once, records the failing test id in the report, and restores
the fix.

Shared helpers: `_connected(...)` (exists), `eventually`/`settle` (exist), a
`before = asyncio.all_tasks()` snapshot for "no task left", and
`fake.connections == 0` for "socket closed".

Ways to trigger each subscribe method:

| Method | Trigger with the fake |
|---|---|
| `subscribe(uuid, cb)` | `fake.push(SWITCH_STATE_UUID, 1.0)` |
| `subscribe_events(cb)` | `fake.push_text(TEXT_STATE_UUID, "x")` (a `TextStateEvent`) |
| `subscribe_connection(cb)` | `start_updates()`, whose `CONNECTED` flip is the trigger, or a supervised reconnect after `fake.inject(Fault.CLOSE_1000)` (`RECONNECTING`, then `CONNECTED`) |
| `subscribe_structure_changed(cb)` | after `start_updates()`: `fake.inject(Fault.CHANGE_LAST_MODIFIED)`, then `fake.inject(Fault.CLOSE_1000)`. The reconnect pass downloads and emits `StructureChanged` (transport §7.7). |

| id | Scenario | Expected outcome | Non-vacuous: revert → fails |
|---|---|---|---|
| T-1a…d | **`await client.close()` from an async callback**, once per subscribe method | `close()` returns inside the timeout. Then `state is CLOSED`. The connection subscriber's **last** event is `ConnectionChanged(CLOSED)`, delivered exactly once, after the closing callback returned. `fake.connections == 0`. After `settle()`, `asyncio.all_tasks() - before == set()`. No "Task was destroyed but it is pending" in `caplog`. | Deliver inline from the pump (restore `await self._invoke(...)` in `_apply_state`/`_emit`): T-1a/b/d time out (deadlock). T-1c fails on the barrier skip: revert the dispatch-context check and `start_updates()` hangs. |
| T-2 | A callback that does `await asyncio.create_task(client.close())` | As T-1a | Replace the context-var test with `current_task() is dispatcher`: times out on the barrier. |
| T-3 | A **sync** callback that does `asyncio.get_running_loop().create_task(client.close())` (today's integration pattern) | As T-1a once the spawned task finishes (`eventually`) | None. This pattern works today, and the test only guards it against a regression of the new design. It is listed so the report does not claim a revert for it. |
| T-4a…d | **`await client.command(Command(SWITCH_ACTION_UUID, "on"))` from an async callback**, once per subscribe method that fires while a pass is open (state, events, connection on `CONNECTED`, structure-changed), with `command_timeout=0.5` | The command returns `CommandResult(code=200)` and does **not** raise `LoxoneTimeoutError`. The oracle is the outcome, not the wall clock. | Inline delivery: `LoxoneTimeoutError` after 0.5 s. |
| T-5 | The same with `Command(..., verify=VerifySpec(...))` and `fake.echo(...)` so the state streams back | `result.verified is True` | Inline delivery: timeout, or `verified` is `False`. |
| T-6 | `secured_command(...)` from a state callback (the fake's secured-command support, `tests/testing/test_secured_commands.py` pattern) | succeeds | Inline delivery: timeout on `getvisusalt`. |
| T-7 | **Slow callback does not stall the pump.** The callback awaits an `asyncio.Event` held by the test. Push uuid A (callback blocks), then push uuid B. | While blocked: `client.snapshot().states[B]` has the new value (`eventually`), and a `command()` from the test completes. After `event.set()`: B's subscriber received B, after A's callback returned (FIFO). | Inline delivery: the snapshot never shows B while blocked, so `eventually` fails. |
| T-8 | **Cancelled `close()` by timeout.** A callback blocked on an `Event`. Push, then `async with asyncio.timeout(0.2): await client.close()`. | `TimeoutError` raised. `state is CLOSED`. The blocked callback recorded a `CancelledError`. `CLOSED` was **not** delivered. After `settle()` no task is left and `fake.connections == 0`. | Restore `contextlib.suppress(asyncio.CancelledError)` in `_end_pass` and drop the dispatcher cancel: `close()` returns normally, so `pytest.raises(TimeoutError)` fails. |
| T-9 | **Cancelled `close()` by `task.cancel()`** while it waits on the shielded teardown | `CancelledError` out of the task, teardown finished (`fake.connections == 0` eventually), no task left | Same revert: the task completes without raising. |
| T-10 | **Second `close()` after a cancelled one** (T-8 setup) | Returns inside the timeout. No second `CLOSED`. No exception. | Make every `close()` after the latch return at once: still passes, so pair it with T-11 below. |
| T-11 | **Concurrent `close()`** from two tasks while a pass is open | Both return only after `CLOSED` was delivered (each asserts it is in the event list on return), exactly one `CLOSED` | Return at once after the latch: the second caller's assertion fails. |
| T-12 | **`close()` from a callback returns before `CLOSED`.** The callback awaits `close()`, then records `events[:]`. | The recorded list does **not** contain `CLOSED`. The final list ends with `CLOSED`. | Make the in-context `close()` wait for the barrier: times out (deadlock). |
| T-13 | **`run()` cancelled** (`test_cancelling_run_closes_the_session` exists; extend it) | `run()` raises `CancelledError`, `CLOSED` delivered, no task left | Swallow the cancel in `run()`: the task completes normally. |
| T-14 | **Concurrent `connect()`**: `t = create_task(client.connect()); await asyncio.sleep(0); await client.connect()` | The second call returns only once `client.structure` is readable (read it immediately). `t` completes without error. One `jdev/sys/keyexchange` in `fake.sent`. | Restore the early `return` of `_may_start_pass`: `client.structure` raises `LoxoneConnectionError`. |
| T-15 | **Concurrent `connect()`, failing pass.** `fake.inject(Fault.REFUSE_CONNECTIONS, count=1)` or an `HTTP_STATUS` fault on the probe path | Both calls raise, **the same exception object** (`is`) | Let the waiter run its own judgement: two different objects, or the second returns. |
| T-16 | **Ledger touched once.** A stored token, a shared `AuthFailureLedger` already holding one failure, and the fake answering the token login with 401 below the §7.5 line. Two concurrent `connect()` calls. | Both raise `LoxoneConnectionError(code=401)`. `ledger.failures == 2` (one new record; the waiter neither cleared nor recorded). | Restore `self._auth_failures.clear()` on the waiter's path: `failures == 1`. |
| T-17 | **Waiter cancelled.** Second `connect()` cancelled while it waits. | The waiter raises `CancelledError`. The first `connect()` succeeds, and `client.structure` is readable. | Await `self._connecting` without `shield`: the first caller fails too. |
| T-18 | **Runner cancelled.** First `connect()` cancelled while the second waits. | The runner raises `CancelledError`. The waiter raises `LoxoneConnectionError`. After `settle()` no task is left, and a later `connect()` succeeds. | Leave the shared future pending on cancel: the waiter hangs, so it times out. |
| T-19 | **Callback raising**: a sync `raise`, an async `raise` after an `await`, and an async callback raising `CancelledError` itself, each next to a healthy subscriber on the same uuid | The healthy subscriber gets every value in order. `caplog` holds exactly one "a subscriber callback raised" per broken callback over two pushes. `state is CONNECTED`. A `command()` still works. | Catch only `Exception` (drop the `CancelledError` row of §2.7): the third case stops the dispatcher, so the healthy subscriber misses the second value. |
| T-20 | **What is awaited (L-m6, CG-1).** (a) A sync callback returning a `loop.create_future()` that the test resolves later; (b) a `lambda v: coro(v)`; (c) an instance with `async def __call__`; (d) `functools.partial(async_fn, x)`; (e) a plain sync callback returning `None` | (a) The next subscriber is called only after the test resolves the future, so delivery awaited it. (b)–(d) The coroutine body ran, with no `RuntimeWarning: coroutine ... was never awaited` (run under `warnings.simplefilter("error", RuntimeWarning)`). (e) Delivered, nothing awaited, no error logged. | (b)/(c) Switch to `inspect.iscoroutinefunction(cb)` (the contract's stale sentence): the coroutine is never awaited and the warning fails the test. (a) Switch to `inspect.iscoroutine(result)`: the next subscriber is called before the future resolves. |
| T-21 | **Unsubscribe with a backlog.** Callback X blocked. Queue three values for uuid A with subscriber Y. Unsubscribe Y. Release X. | Y received nothing that was not already running | Resolve subscribers at enqueue time: Y receives the queued values. |
| T-22 | **Backlog warning.** `monkeypatch.setattr(tuning, "DISPATCH_BACKLOG_WARN", 3)`. A blocked callback, five pushes, release, then five more pushes with the callback blocked again. | Exactly one WARNING per crossing (two in total). The log line has no uuid and no value. | Remove the re-arm: one warning only. |
| T-23 | **Barriers.** (a) `connect()` with a fresh login: the `TokenChanged` subscriber has it on return; (b) `start_updates()`: `CONNECTED` delivered on return; (c) `close()`: `CLOSED` delivered on return; (d) `run()` with a 4006 close: `AuthRequired` delivered before `run()` raises | All four hold with no yield between the return and the assertion | Remove the barrier: each assertion fails (the event is still queued). |
| T-24 | **Ordering across the queue.** An async state callback that yields (`await asyncio.sleep(0)`) between values, ten values for one uuid, plus a structure change with a new control (`tests/transport/test_structure_change.py` pattern) | Values arrive in send order, and `StructureChanged` comes before any state of the new control | Two dispatchers or one task per callback: order breaks (shown with a callback that sleeps longer on even values). |
| T-25 | **Nothing keeps running after a failed `connect()`**, after a token login that emitted `TokenChanged` | `connect()` raises, the token event was delivered, after `settle()` no task is left | Make the dispatcher not stop on "no session task": a task is left. |

Coverage: the 95 % per-module gate applies (`scripts/check_coverage.py`).
The dispatcher's `CancelledError` row and the backlog re-arm are the
branches most likely to be missed. T-19 and T-22 cover them.

## 8. Open questions for the owner

- **Q1** (L-m6) Keep your CG-1 ruling (await any awaitable a callback
  returns; the contract sentence is corrected to it), or narrow it to
  coroutine objects only, so that a `Task`/`Future` returned by a sync
  callback is never awaited? **Recommendation: keep CG-1.** With the
  dispatcher, awaiting a returned task stalls only delivery, never the
  connection, and narrowing it would change an owner ruling for no defect
  anyone has hit.
- **Q2** A cancelled `close()`: cancel the running callback and drop the
  undelivered events (`CLOSED` included), or let the dispatcher drain in the
  background? **Recommendation: drop.** The caller asked to stop now, and
  draining lets a stuck callback outlive the unload.
- **Q3** Back-pressure: unbounded queue with a one-shot WARNING at 10,000
  items, and no new `SessionStats.dispatch_backlog` field for now?
  **Recommendation: yes.** The field can come later as an additive MINOR
  change if diagnostics need it.
- **Q4** Apply CG-P6-1's proposed contract text to `docs/contract.md` as a v1
  correction (no public name moves)? **Recommendation: yes**, in the same
  PR as the build.

## 9. P.6b fix round (2026-12-06)

The P.6 review (`P.0/reports/P.6-review.md`, FIX FIRST) found ownership and
cancellation gaps in the build. The spec text is updated in
`docs/spec/transport.md` §1.3, §3.7, §4.4.2-§4.4.4, §4.4.6 and §7.6; this
section records the design choices behind it. Where it and §2-§5 above
differ, this section and the spec win.

| Review item | Design choice |
|---|---|
| 1 (log leak) | `_log_failure` logs `module.qualname` of the callback and `type(exc).__qualname__`; no `exc_info`, for the `Exception` and the `CancelledError` rows alike. |
| 2, 11 (shared first pass) | A `_Bootstrap` record replaces the `_connecting` future. It holds the pass's **unjudged** outcome and one barrier marker. `connect()` judges it once per pass (`_Bootstrap.verdict`), `run()` reads it by its own rule; `_grace_first_pass` hands one error object to the supervisor once (`self._graced`). Arrival order no longer matters. |
| 3 (HA shutdown) | Home Assistant does not wait for a cancelled `run()`. The teardown task becomes the dispatcher for the final events when none is alive, so `CLOSED` is delivered in the teardown's own step and no `aioloxone-*` task outlives the flip. A callback of that final delivery calling `close()` returns at once (it would otherwise wait for the teardown that runs it). The integration stays unchanged. |
| 4 (latch) | `close()` calls `Supervisor.stop()` synchronously with the session latch; the supervisor checks it after the back-off sleep, and `_pass` refuses before any I/O when the latch is set. |
| 5 (cleanup race) | `_finish_pass` settles `_ended` before awaiting the socket close; `_first_pass` waits for a pass that failed on its own instead of cancelling it; `_end_pass` cancels only when nobody has yet (`cancelling() == 0`). |
| 6, 7 (stop vs. callback cancellation) | An awaitable result runs as its own task (`aioloxone-callback`), so a callback's self-cancel stays there; a synchronous call's cancellation request on the delivering task is withdrawn (`uncancel`). Only a rise of the delivering task's `cancelling()` stops delivery, even if the callback absorbed it. A generation counter and the stop latch are checked between subscribers. A dispatcher that ends abnormally resolves every queued marker. |
| 8 (failure barrier) | Every participant of the shared pass waits for the one marker enqueued when the outcome was published, on failure too. |
| 9 (failed first arm) | `start_updates()` failure un-latches (`_updates_latched`, `_delivering`), ends the pass and delivers what was queued before raising; a cancelled first call stops delivery without latching it (`_stop_dispatch(latch=False)`: the next enqueue starts a fresh dispatcher). |
| 10 (repeat calls) | `connect()` on a live session returns without a barrier; `start_updates()` keeps the first call's marker (`self._armed`) and later calls reuse it. |
| 12, 13 (registrations) | `_Subscription` records replace bare callables; an unsubscribe handle ends its own record. A per-uuid state value goes only to records registered before it was enqueued (the snapshot already holds it); events keep FIFO for every record in place when taken — the integration's weather entity subscribes after the table that created it and must get the next one. |
| 14 | Not done in this round: T-3/T-4 compatibility guards stay as they are; the per-defect failures of the new tests are in the report. |
| 15 | `docs/contract.md` §Lifecycle names the login's `TokenChanged`; §1.3 names the teardown and callback tasks. |
