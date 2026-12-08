# P.7 — session robustness: design note

Status: **design step**, 2026-12-07, for the builder of work package P.7
(core plan `P.0/reports/core-plan.md` §5.1 row P.7). Findings fixed:
**L-M5, L-M4, L-M7, L-M8, L-m1, L-m2** of the aioloxone review of `main` @
`e4ecd1f` (`P.0/reports/aioloxone-review.md`). The normative text is in
`docs/spec/transport.md` (§3.4, §6.5, §7.3, §8.2, §9.1), `docs/spec/auth.md`
(§4.8) and `docs/contract.md` (§`StructureStore`). Where the note and the spec
differ, the spec binds (`docs/spec/README.md` P-1).

Nothing here is a protocol statement of the Miniserver: every rule is a policy
of this library [P]. The one open hardware question is the largest structure
file ever served, **LC-P.7-1** in `LIVE-CHECKS.md`, which no rule can flip.

The P.6 lifecycle rules (transport §3.7, §4.4, §7.6) stay exactly as built:
nothing below adds a task, moves a delivery or changes `close()`.

## 1. What is wrong on the branch base

| Finding | Mechanism (read on the branch base) |
|---|---|
| L-M5 | `_load_structure` awaits `store.load()` before the version token and `store.save()` after a download, both unguarded. A consumer store raising `OSError` reaches `connect()` raw (after an `ERROR "the pass ended on a defect in aioloxone itself"` line), and on a supervised pass `_supervise` treats it as a defect, sets `CLOSED` and never reconnects. |
| L-M4 | `MAX_MESSAGE_SIZE` is 5 MiB, sized for the initial value table only, while `data/LoxAPP3.json` rides the same socket as one text frame. A 6.28 MB file → aiohttp's own 1009 drop, reported as `LoxoneConnectionError("the Miniserver closed the websocket")` — blamed on the device, and retried forever under the supervisor. |
| L-M7 | `kill_token()` calls `machine.request_kill()` **before** taking `_auth_lock`. Mid-refresh that answers `input-in-wrong-state`, sends nothing, and the method still drops `_token_data` — a false success; the machine keeps the token and the next pass authenticates with it. `close()`-less endings without a close code leave the machine `AUTHENTICATED`, and the kill's send then fails, swallowed, with the machine still holding the token. |
| L-M8 | `Supervisor._decide` calls `_start_outage()` whenever `ending.connected` — i.e. as soon as a pass *reached* CONNECTED — which zeroes the attempt counter, the once-per-outage flags and the 401 window. A device that drops right after CONNECTED draws one full login per 0.75–2 s, forever. |
| L-m1 | Every reconnect parses the cached body again even when the version token equals the applied marker, and `_apply_structure` replaces the whole `Control` index: new object identities on every pass, without a `StructureChanged`. |
| L-m2 | During a file request every text body that is not an outstanding command's reply answers the file. A late reply of a command that already timed out becomes "the structure", `_parse_matching` fails, the pass ends. |

## 2. The fixes

### 2.1 One guarded store seam (L-M5)

Two small methods on the session, `_load_from_store` and `_save_structure`, are
the only callers of the consumer's `StructureStore`. Each catches `Exception`
(a `CancelledError` still ends the pass — that is the caller closing), logs at
WARNING **by type only** through the existing `_error_label` (the §4.4.4 rule:
a consumer exception's text and chain can carry a path or a token), and
returns "no cache". A failed `load` means a normal download; a failed `save`
leaves the cache memory-only. Nothing else changes, and `_supervise`'s defect
path is unreachable from a store.

### 2.2 The frame bound, and whose bound a 1009 is (L-M4)

`MAX_MESSAGE_SIZE` becomes 64 MiB — sized from the structure file, which has no
bound of its own, with the largest **observed** file named by **LC-P.7-1**
(open: no size recorded yet). The oversize ending is mapped at its one place,
`WebsocketChannel.receive_loop`: the socket ending with close 1009 after
aiohttp enforced our `max_msg_size` is `LoxoneProtocolError(reason=
"oversize-message")`, whose message names the limit; `connect()` raises it and
a supervised pass retries it as §7.4's 1009 row. A close 1009 the Miniserver
sends carries the same code and cannot be told apart, so it is read the same
way, and the flip carries no close code (ours did not come from the device).

### 2.3 The kill (L-M7)

`kill_token()` takes `_auth_lock` **first**, then asks the machine. It returns
`bool`: `True` when a `killtoken` went out, `False` when none could. Whenever
the kill cannot be sent (the machine is mid-refresh, or the send fails on a
pass that ended without a code) the machine's copy is discarded through a new
**pure input** on the machine, `forget_token()`, which emits `TokenKilled` and
never builds a command — the `idle.kill-requested` / `failed.kill-requested`
row of auth §4.10. `_token_data` is cleared in every case, so a later pass
never presents a token the caller removed.

### 2.4 Back-off reset after a minimum connected time (L-M8)

`PassEnding` gains `connected_seconds` (the session reads it from its one
clock between the CONNECTED flip and the pass's ending). `Supervisor` gains
`reset_min_seconds` (`BACKOFF_RESET_MIN_SECONDS`, 60 s): only a pass connected
at least that long starts a new outage. A row's `reset_backoff` (close
4004/4005) still resets at once. The §7.5 401 window likewise only restarts on
a pass that stayed up — "consecutive" is per outage.

### 2.5 An unchanged marker is not parsed again (L-m1)

`_load_structure` compares the version token with the applied marker before
anything else; equal, it reuses `self._structure` (no download, no parse, no
apply, no event, and no `Control` identity churn).

### 2.6 Only a structure-shaped body answers the file request (L-m2)

> Superseded by the P.7b fix round: `structure_answer_marker` decoded the
> file twice on the event loop and rejected formats the parser accepts; the
> rule now lives in transport §3.4 (`ll_envelope_prefix`,
> `refuses_file_request`, one off-loop decode against the announced marker).

One pure helper, `rules.structure_answer_marker(text) -> str | None`, reads a
text body as the file only when it is a JSON object, and returns its top-level
`lastModified` (a string). The pump resolves the file waiter only with such a
body, and `_load_structure` compares the body's own marker with the version
token. An LL envelope — a live reply is still routed by `_answers_outstanding`
first — a late reply, HTML or anything else is not the file; a body carrying
an `"LL"` key is an envelope even when it also carries structure-shaped keys.

## 3. Tests

`tests/transport/test_session_robustness.py`, one family per finding, each
awaiting under `asyncio.timeout(LIMIT)` so a regression fails instead of
hanging; plus the pure `structure_answer_marker` vectors. Existing tests
touched only where an oracle encoded the defect: the supervisor's flapping
assumptions (three), and one assertion in `test_session_failures.py` that read
the fake's **last** command, which keepalive traffic can legitimately own.
