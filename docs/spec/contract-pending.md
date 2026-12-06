# Contract changes pending the owner's ruling — and what a lane builds today

Status: **applied** (WP-H.1, 2026-11-05, on the owner ruling of 2026-11-04).
Every CG-G10 item below was accepted at its default and its *Proposed
contract text* now lives in `docs/contract.md` (commit `c2f6318`, branch
`wp/H.1-apply-cg-g10-ruling`); the snapshot rows of CG-G10-12 are carried by
owner patch `23-interface-snapshot-cg-g10-ruling.patch` (delivered committed
under `docs/provenance/proposed-patches/` per the owner's convention ruling of
2026-11-04). **The *Interim rule*
paragraphs below no longer bind: the contract states the ruling, and
`docs/spec/README.md` P-2 again defers to `docs/contract.md`.** This file
stays as the record of what conflicted and how it was decided.

**CG-P6-1 (work package P.6, 2026-12-05)** was ruled by the owner on
2026-12-06 and its text is applied to `docs/contract.md`; like every CG-G10
item it no longer binds from here.

Original status: **normative interim rules** (WP-G.10, gate list for the
owner). This
file was the only place an implementer reads about a contract change that has
not been ruled. `docs/spec/README.md` P-2 made it binding: where
`docs/contract.md` and `docs/spec/**` disagree, **the *Interim rule* below
binds until the owner rules on that id.**

How to read a section:

| Part | Who it is for | What it is |
|---|---|---|
| **Conflict** | everyone | the contradiction, with the exact `docs/contract.md` / spec / interface-snapshot location |
| **Proposed contract text** | the owner | paste-ready wording, quoted as proposed — no agent ever pastes it into `docs/contract.md` |
| **Interim rule (binding today)** | the implementer | one behaviour, buildable now, no second reading |
| **Implements in** | the queue | the lane(s) that build it |
| **Compatibility** | the owner | the class under contract §Versioning; a **meaning change** is marked as such and is not a MINOR |

Every row carries a non-code source: a contract location, a spec section, a
provenance gate id, or the 2026-11-03 specification review finding (`T-<n>`).
Compatibility class is quoted from contract §Versioning: additive = a new
optional field, a new event type, a new method (MINOR); removing or renaming a
public name, changing a callback signature or an exception type is MAJOR.

**Id discipline.** These ids are the gate ids: `CG-G10-1` … `CG-G10-14`. The
spec files cite them, and where an older spec line still cites the previous
round's gate id, that id means the item named here — the whole mapping from
the old ids is in §"Old-id map" below, in rows that name this file. A spec
pointer is written `contract pending gate item CG-G10-<n> — see
docs/spec/contract-pending.md`, so nothing depends on reading a report an
implementer may not open.


## Owner ruling (2026-11-04)

The owner accepted the **default of every item, CG-G10-1 … CG-G10-14**, as the
"ruling (default)" / *Interim rule* columns state them. Two clarifications:

- **Contract v1 is ruled unreleased.** No consumer has shipped against it, so the
  items marked *meaning change* (CG-G10-1, CG-G10-2, the mood-id and
  `analog_value` rows of CG-G10-12) land as v1 corrections, not as a MAJOR.
- **CG-G10-11:** the carried items are accepted; the opt-in
  `structure_check_interval` stays **on hold** until LC-F.12-4 answers.

The *Interim rules* in this file are therefore final. What remains is
mechanical and is owned by **WP-H.1** (`docs/rework/prompts/WP-H.1-apply-cg-g10-ruling.md`):
paste each item's *Proposed contract text* into `docs/contract.md` (and
`schema/contract-v1.json` where named), and bring `docs/provenance/interface/`
in line with CG-G10-12's ruling column, before the first R.3 lane is
dispatched. Until WP-H.1 is merged, this file keeps binding over
`docs/contract.md` (`docs/spec/README.md` P-2).

| id | item | supersedes / includes | compatibility | interim |
|---|---|---|---|---|
| CG-G10-1 | two-phase bootstrap: `connect()` then `start_updates()` | the bootstrap draft | **meaning change** (MAJOR unless contract v1 is ruled unreleased) | build the split; `run()` keeps the single call |
| CG-G10-2 | first-`CONNECTED` waits for the value and text tables only | the ordering-guarantee draft | **meaning change** of an existing guarantee (narrowing a wait that cannot complete) | two tables, one window |
| CG-G10-3 | `session.structure` after `connect()`; apply → emit → dispatch; the store seam shape | the structure-cache draft, seam shape corrected | additive (MINOR) + one clarifying sentence | bytes + marker, one shape |
| CG-G10-4 | `secured_command` is the only secured write; `command()` refuses a secured control; timeout row widened | the secured-write draft + T-12 | additive (MINOR) + one row widened | refuse before sending |
| CG-G10-5 | five credential names, one delivery ruling | the credential-list draft, corrected (T-11) | additive narrowing (MINOR) | marker, never raw |
| CG-G10-6 | one `PERSONAL_FIELDS`; `Structure.raw` never serialised; two always-redact consumers | the redaction draft + T-45 | additive (MINOR) | SR-7.5 is the set |
| CG-G10-7 | the auth reason→(error, `AuthRequired` reason) table; `LoxoneTokenError` recorded by the machine, raised on one branch; `AUTH_REQUIRED` only where the table says so | T-14 | clarification (MINOR) + a table no code may invent | table below; **two rows ⚠ awaiting the owner** |
| CG-G10-8 | the refusal words get classes: `LoxoneArgumentError`, protocol reasons, configuration word | T-13 | additive (MINOR) | table below |
| CG-G10-9 | `token_rights: int \| None`, raw and undecoded | the token-rights draft, type corrected | additive (MINOR) | `int \| None` |
| CG-G10-10 | `TokenData.client_uuid: str \| None = None`, persisted | T-33 | additive (MINOR) | persist and round-trip |
| CG-G10-11 | the carried items: device reads, `https_status`, minimum-firmware wording, opt-in structure check | four carried drafts (one reworded, one on hold) | additive (MINOR); the carried-opt-in item on hold | as carried |
| CG-G10-12 | the interface conflicts: one ruling per name, and that ruling *is* the snapshot-regeneration ruling | T-4 | mixed — each row carries its own class | deprecate, don't remove, in v1 |
| CG-G10-13 | a session accessor for the resolved target | T-50 | additive (MINOR) | build no hostname from fragments |
| CG-G10-14 | delete the stale "permission 2 or 4" sentence | T-71 | contract prose only | no code consequence |

### Old-id map

The previous round's gate ids appear **only in this subsection and in lines
that name this file** (the CG-G10-1 header's supersession note and CG-G10-11's
carried table key their rows by the old id, and every one of those lines names
`docs/spec/contract-pending.md`, which is exactly the pointer rule stated
above). Everywhere else in `docs/spec/`, a pointer to a pending contract change
is written with a `CG-G10` id — that is what the "every old mention names this
file" check in the WP-G.10 package measures, and these rows are the whole
residual for this file.

| old id (previous round, `docs/spec/contract-pending.md` item today) | this file |
|---|---|
| `CG-F12-1` | `docs/spec/contract-pending.md` §CG-G10-1 |
| `CG-F12-2` | `docs/spec/contract-pending.md` §CG-G10-4 |
| `CG-F12-3` | `docs/spec/contract-pending.md` §CG-G10-11 (carried) |
| `CG-F12-4` | `docs/spec/contract-pending.md` §CG-G10-9 (type corrected) |
| `CG-F12-5` | `docs/spec/contract-pending.md` §CG-G10-11 (carried) |
| `CG-F12-6` | `docs/spec/contract-pending.md` §CG-G10-11 (carried, wording fixed) |
| `CG-F12-7` | `docs/spec/contract-pending.md` §CG-G10-3 (seam shape corrected) |
| `CG-F12-8` | `docs/spec/contract-pending.md` §CG-G10-5 (list completed) |
| `CG-F12-9` | `docs/spec/contract-pending.md` §CG-G10-6 |
| `CG-F12-10` | `docs/spec/contract-pending.md` §CG-G10-2 |
| `CG-F12-11` | `docs/spec/contract-pending.md` §CG-G10-11 (carried, on hold) |


---

## CG-G10-1 — two-phase bootstrap: `connect()`, then `start_updates()`

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.


**Supersedes** the previous round's bootstrap proposal (its old id is the
first row of the Old-id map above; the draft itself sits in a report a lane may
not read).
**Finding** T-75 (first-pass failure edges). **Spec owner:**
`docs/spec/transport.md` §3.7, §7.1; the fake's ordering knob is
`testing.md` §3.

**Conflict.** `docs/contract.md` §Lifecycle describes one call:

> `connect()` bootstraps once: probe, key exchange, auth, structure (cached by
> `lastModified`), `enablebinstatusupdate`.

`docs/spec/transport.md` §3.7 splits the bootstrap in two because the consumer
must build its platforms from `session.structure` *before* device traffic
arrives, and §1.2 of the interface snapshot has `connect()` and no
`start_updates()`. A lane cannot honour both sentences.

**Proposed contract text** (replaces §Lifecycle's first bullet; the diagram
keeps its states and gains the edges marked *first pass*):

```
- `connect()` bootstraps once: probe, public key, websocket open, key
  exchange, authentication, the version token and the structure (cached by
  `lastModified`). It raises `LoxoneAuthError` / `LoxoneConnectionError`;
  after a raise nothing keeps running. It sends no
  `enablebinstatusupdate`, delivers nothing to any subscriber and emits no
  `ConnectionChanged`.
- `start_updates()` arms the push stream: `enablebinstatusupdate`, then the
  pass's first `ConnectionChanged(CONNECTED)` once the initial tables are in
  (§Ordering guarantees 1). It is idempotent; once called, every later
  reconnect pass re-arms itself. A session that never got this call stays
  `CONNECTING` with `snapshot() == None` — the documented no-information
  branch, not an error. A first pass that fails after this call ends the
  session as `connect()` does: the error carries out and nothing keeps
  running. `close()` does not un-latch it; calling it on a closed session
  raises `LoxoneConnectionError`.
```

```python
    async def connect(self) -> None: ...
    async def start_updates(self) -> None: ...
    async def close(self) -> None: ...
```

**Interim rule (binding today).**

1. `await session.connect()` returns with `session.structure` readable, no
   `enablebinstatusupdate` sent, no subscriber callback run, no
   `ConnectionChanged` emitted, `snapshot() is None`, `state == CONNECTING`.
   **One exception — `TokenChanged`** (owner ruling 2026-11-08): a token the
   Miniserver issues or refreshes during `connect()` is delivered to the
   caller's token callback before `connect()` returns, as `transport.md`
   §3.1/§8.1 already require ("the caller already holds any new token"), so a
   crash mid-connect never loses a freshly issued token. No other event or
   subscriber callback runs during `connect()`.
2. `await session.start_updates()` sends `enablebinstatusupdate` and returns
   when `transport.md` §3.5's predicate holds; the pass's first
   `ConnectionChanged(CONNECTED)` follows it. It is idempotent and latching:
   every later reconnect pass re-arms without the caller being asked again.
3. Between the two calls the session is `CONNECTING` and `snapshot()` is
   `None`. That is the documented no-information branch, never an error.
4. A first-pass failure — before `connect()` returns, or after
   `start_updates()` and before the first `CONNECTED` — raises the contract
   error out of the call the caller is in, leaves nothing running, and emits
   no `CONNECTED`. `AUTH_REQUIRED` is reached only where CG-G10-7's table
   names an `AuthRequired.reason`, and a first-pass auth failure reaches it only
   through that table — never because the pass failed.
5. `close()` stays idempotent and latching and does not un-latch
   `start_updates()`; calling `start_updates()` on a closed session raises
   `LoxoneConnectionError`.
6. `run()` (the supervisor entry point, `transport.md` §7.1) calls the two in
   this order and keeps the contract's single-call behaviour for a consumer
   that never adopts the split.

**Implements in.** `contract` (the `MiniserverSession` protocol, the
§Lifecycle sentences), and the `transport` lane for the implementation — the
proposed lane row is in the WP-G.10 report; until the owner adds it, a lane
that needs `src/aioloxone/transport/` reports BLOCKED and does not take it.

**Compatibility.** **Meaning change.** `connect()`'s documented effect shrinks
(one call becomes two), so under contract §Versioning this is MAJOR **unless**
the owner rules contract v1 unreleased — `docs/contract.md` Status says
"Nothing in this file is implemented yet", and no shipped consumer calls the
split today. The owner's ruling decides which of those two sentences the
CHANGELOG gets.

---

## CG-G10-2 — the first `CONNECTED` waits for the value and text tables only

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.


**Supersedes** the previous round's ordering-guarantee proposal (see the
Old-id map). **Finding** T-8. **Spec owner:**
`docs/spec/transport.md` §3.5.

**Conflict.** Contract §Ordering guarantees 1 requires the initial **value,
text, daytimer and weather** tables before the first `CONNECTED`.
`transport.md` §3.5 requires value + text only, because weather arrives only
"If an active Weather-Abo is up and running" [D v16 p. 22] — a predicate that
waits for it can never complete on a house without the subscription, and such
a house could never connect.

**Proposed contract text** (replaces ordering guarantee 1):

```
1. The **first `ConnectionChanged(CONNECTED)` of a session arrives only
   after** `enablebinstatusupdate` was accepted **and** the initial value and
   text tables have each completed within `INITIAL_TABLES_WINDOW`. The
   daytimer and weather tables are applied as they arrive and are never
   waited for: weather exists only with an active weather subscription [D],
   so waiting for it can never complete on a house without one. A window that
   expires without both required tables ends the pass as an ordinary
   retryable failure — never a silent `CONNECTED` on partial state. Before
   that first `CONNECTED`, `snapshot()` returns `None`.
```

**Interim rule (binding today).** Two tables, one window, exactly as
`transport.md` §3.5:

1. success is decided by the one pure predicate
   `initial_tables_complete(acked, arrived, now, window)` — never by a table
   count written out at a call site;
2. a **value** table (identifier 2) and a **text** table (identifier 3), each
   completed since the acknowledgement, satisfy it; an announced-empty table
   counts as arrived;
3. daytimer (4) and weather (7) are applied when they arrive and are never
   waited for; a late table applies under the normal per-uuid ordering and
   never re-opens `CONNECTED`;
4. the window (`INITIAL_TABLES_WINDOW`, one tuning constant) expiring without
   both required tables ends the pass as an ordinary retryable,
   connection-class failure;
5. before the first `CONNECTED` of a pass, `snapshot()` returns `None`.
   The fake's knob stays `initial_tables` (`testing.md` §3).

**Implements in.** `contract` (the guarantee's wording); `transport` (the
predicate and the window); `testing` (the knob's name, unchanged).

**Compatibility.** **Meaning change** of an existing guarantee — it narrows
what a consumer may rely on, four tables to two, and widens what can happen
(a window may now expire). Not additive; the proposal's MINOR label was wrong
because "the same consumer, fewer tables to wait for" is exactly a meaning.

---

## CG-G10-3 — reading the applied structure, and the structure-cache seam

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.


**Supersedes** the previous round's structure-cache proposal **with the seam
shape corrected** (its draft asked for `load() -> str | None` / `save(text)`;
the spec section it cites says the store is handed the raw **bytes** and the
marker — see the Old-id map). **Finding** T-9. **Spec owner:** `docs/spec/transport.md` §3.4; `structure.md` SR-8.

**Conflict.** The contract never says when `session.structure` becomes safe to
read, and names no structure cache at all. `transport.md` §3.4 requires the
store to be symmetric with the token store — raw body plus `lastModified`
marker — while the pending wording handed it a `str`, which loses the bytes
the parsing layer is supposed to receive.

**Proposed contract text** (appended to the §Lifecycle construction bullet and
to §Events' `StructureChanged` row):

```
`session.structure` is the structure the session has **applied**: it is
readable as soon as `connect()` returns, and on a change the session applies
the new structure, then emits `StructureChanged`, then dispatches states — so
a callback reading `session.structure` sees the structure its own event
announces. The diff is the consumer's (`structure.md` SR-8).

`StructureStore` is the persistent structure cache, one seam like
`token_store`:

    async load() -> tuple[bytes, str] | None      # (body, last_modified marker); None = nothing stored
    async save(body: bytes, last_modified: str) -> None

Construction takes `structure_store=None`, and then the cache is
memory-only. Without it the whole file is re-downloaded on every pass. A
stored document is project data: never logged, never handed to a shareable
payload except through the redaction hook.
```

**Interim rule (binding today).**

1. `session.structure` is readable after `connect()` returns, and every read
   returns the structure the session has applied — never a partially applied
   one.
2. On a change the order is exactly **apply → emit `StructureChanged` →
   dispatch states**; ordering guarantee 3 is unchanged by this.
3. The seam is one shape, used by both sides:
   `load() -> tuple[bytes, str] | None` and
   `save(body: bytes, last_modified: str)`. `None` means "nothing stored" —
   an empty body is never a valid stored document. The transport hands the
   store the **downloaded bytes** and the marker from the version-token
   comparison, and loads from it **before** the version-token request.
4. `structure_store=None` (the default) keeps today's memory-only behaviour.
5. A stored document is project data (`structure.md` SR-7.5): it is never
   logged, and a shareable copy comes from the redaction hook, never from the
   store.
6. The optional `StructureChanged.reason` field of the old proposal is **not**
   built: no consumer asked for it and a payload field is forever.

**Implements in.** `contract` (the `StructureStore` protocol and the
constructor annotation), `transport` (the cache use and the order),
`structure` (nothing moves: the parse input stays raw bytes).

**Compatibility.** Additive (MINOR): one new optional constructor parameter,
one new seam type; the read-path sentence clarifies rather than narrows —
reading `session.structure` after `connect()` was never possible before
`connect()` returned anything at all.

---

## CG-G10-4 — `secured_command` is the only secured write

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.


**Carries** the previous round's secured-write proposal **plus** T-12 (the
timeout row) and the S-54 decision recorded by WP-F.10 (see the Old-id map).
**Spec owner:** `transport.md` §5.3, §5.7;
`auth.md` §6; `controls/README.md` §Secured controls.

**Conflict.** `secured_command(cmd, code)` is in the shipped
`MiniserverSession` protocol but is not in the contract's operations list, so
nothing states its error mapping. The contract's `command(cmd)` row says
"one command to one control" without excluding a control the project marked
`isSecured`, so a lane may build a plain `command()` that silently sends a
secured control's action unsecured — the outcome `controls/README.md`
§Secured controls explicitly refuses ("Refusing to build a *secured* command
when no password source exists is preferred over silently sending it
unsecured").

**Proposed contract text.**

Operations table, a new row after `command(cmd)`:

```
| `secured_command(cmd, code)` | the same write for a control the project
  marked `isSecured`, sent with the visualisation password [D]. `code` never
  enters a log line, a `repr`, a `CommandResult` or a diagnostic. Mapping:
  wrong code → `LoxoneSecuredCodeError`; another non-success `Code` →
  `LoxoneCommandRejected` (carries `code`); no release inside
  `SECURED_COMMAND_TIMEOUT` → `LoxoneTimeoutError`; a `jLocked` control →
  `LoxoneLockedError` before anything is sent; no open pass →
  `LoxoneConnectionError`. `command()` on such a control is refused, not
  downgraded — see the row below. |
```

§Errors, the `LoxoneUnsupportedError` row gains one clause and the
`LoxoneTimeoutError` row is widened:

```
| `LoxoneUnsupportedError` | type/command/firmware unsupported (carries
  `reason`), **and `command()` called for a control the project marked
  `isSecured` — `reason="secured-control"`, raised before anything is sent** |
  repair issue / `ServiceValidationError` |
| `LoxoneTimeoutError` | reply or keepalive missing in time, **or a secured
  queue entry expiring unreleased inside `SECURED_COMMAND_TIMEOUT`** | as above |
```

**Interim rule (binding today).**

1. `secured_command(cmd, code)` is the **only** path a secured control's
   write takes; §5.3's secured queue is its only route and `auth.md` §6 its
   only rules.
2. `command(cmd)` for a control whose model flag `requires_code` is set raises
   `LoxoneUnsupportedError` with `reason="secured-control"` **before**
   anything is written to the socket. It never sends the action unsecured and
   never falls back.
3. The mapping of CG-G10-4's table is exact, including
   `LoxoneLockedError` *before* sending and `LoxoneConnectionError` when no
   pass is open.
4. A secured queue entry whose age reaches `SECURED_COMMAND_TIMEOUT` is
   dropped with `LoxoneTimeoutError` (reason `secured-queue-expiry`) naming
   the one entry; one reply releases exactly one entry.
5. `code` never enters a log line, a `repr`, a `CommandResult`, a diagnostic
   or a fixture (AGENTS rule 2).
6. Family builders are unaffected: they emit the identical action segment for
   secured and unsecured controls and never see a password — the route is the
   difference, supplied by the caller (`controls/README.md` §Secured
   controls).

**Implements in.** `contract` (the operations row, the two error rows, the
`reason` keyword: see CG-G10-8's note on `LoxoneUnsupportedError`'s
signature), `transport` (the queue and the refusal), the controls lanes
(their builders change nothing).

**Compatibility.** Additive (MINOR): documenting an already-public method, one
new `reason` value on an existing class, one row widened to cover a failure
that today has no contract home. It is not a meaning change for any caller
whose commands target unsecured controls; a caller who *was* sending a
secured control through `command()` was already getting an unsecured write,
which is the defect being refused.

---

## CG-G10-5 — five credential names, one delivery ruling

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.


**Supersedes** the previous round's credential-list proposal **corrected**
(that draft's list was `lastcode`, `lasttag`, `events`, `lastid`;
`nfcLearnResult` is missing) and resolves T-11 (five, three and four names in
three places) — see the Old-id map. **Spec owner:** `structure.md` SR-7.1,
SR-7.2; `testing.md` §2; contract §Ordering guarantees 5.

**Conflict.** `docs/contract.md` guarantee 5 withholds three names;
`structure.md` SR-7.1's row has five; the shipped model marks four. Delivery
is described in one place as "never leaves the library at all" and in another
as a redacted value reaching a `TextStateEvent`. A lane reading only the
contract ships the leak.

**Proposed contract text** (replaces the second half of guarantee 5):

```
5. Auth replies (`getkey2`, `getjwt`, `refreshjwt`, `getvisusalt`, …) are
   **never** delivered to state callbacks, and the NFC Code Touch credential
   states (`lastcode`, `lasttag`, `events`, `nfcLearnResult`, `lastid`) are
   **never delivered raw**: a credential value never appears in a state
   callback, a `TextStateEvent`, an event payload, a log line, a `repr` or any
   serialised payload. What a subscriber may receive for one of those uuids is
   the element-wise redaction with the marker `[redacted]` (see
   §Serialisation), and the structural rule of `structure.md` SR-7.2 for
   `nfcLearnResult`'s JSON array; a consumer never has a path to the raw
   value.
```

**Interim rule (binding today).** **One delivery ruling, and it is the
strict-but-buildable one:**

1. The withheld names are exactly five: `lastcode`, `lasttag`, `events`,
   `nfcLearnResult`, `lastid` (`structure.md` SR-7.1).
2. A raw credential value never leaves the library: not in a state callback,
   not in `TextStateEvent`, not in any `SessionEvent`, not in a log, not in a
   `repr`, not in `to_jsonable` output.
3. What a subscriber may see for one of those uuids is the **redacted value
   with the marker `[redacted]`**, including on `TextStateEvent`. Never raw,
   never "dropped silently": a redacted delivery keeps the shape and the
   arrival order, so a consumer's view does not stall on a withheld uuid.
4. `nfcLearnResult` is redacted **structurally** (SR-7.2): per array element
   replace `id`, replace `name`, keep `userUuid`/`deviceUuid`, keep the
   documented error sentinels.
5. Both readings ("never leaves at all" / "redacted value") mean this one
   rule. If the owner instead rules that these uuids deliver **nothing**, that
   is a new event-delivery policy and the owner says so in the ruling; until
   then, build the marker.

**Implements in.** `contract` (the guarantee sentence, §Serialisation),
`structure` (the marks — its row owns `model.py`), `testing` (the fake must
not stream a raw credential in any shipped fixture), `transport` (the
delivery path).

**Compatibility.** Additive narrowing (MINOR): it removes a possible leak, and
no consumer may depend on a credential arriving (AGENTS rule 2).

---

## CG-G10-6 — one `PERSONAL_FIELDS`, raw payloads never serialised

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.


**Carries** the previous round's redaction proposal **plus** T-45 (see the
Old-id map). **Spec owner:** `structure.md` SR-7.5,
SR-7.6; CG-3 as accepted by the owner on 2026-11-01.

**Conflict.** Contract §Serialisation names only `to_jsonable(obj)`. CG-3 was
**accepted** on 2026-11-01 and fixed the names of the module
`aioloxone.redaction` (`PERSONAL_FIELDS`, `redacted_payload`, `redact=`) —
**the module is not built yet**: no `src/aioloxone/redaction.py`, no
`PERSONAL_FIELDS` anywhere in `src/`; the R.3 `contract` lane creates it
(`RUN-R.3.md`'s contract row: "`redaction.py` (new, CG-3)";
`docs/spec/README.md` §2.2 marks it *(new)*). SR-7.5 enumerates the personal
fields **wider** than the marked set the first draft carried (serial number,
Miniserver name, project name, local/remote URLs, hostname, location,
latitude/longitude/altitude, currency, the current user's name and uuid,
media-server MAC/hosts, and every project-chosen name). The contract also never
says what happens to `Structure.raw`, which holds the whole document.

**Proposed contract text** (extends §Serialisation):

```
`to_jsonable(obj, *, redact=None)` converts contract objects to plain JSON
data. `aioloxone.redaction` is the single redaction rule set:
`PERSONAL_FIELDS` marks the fields, `redacted_payload(obj)` produces a
shareable payload, and `redact=` opts a general caller in — the default keeps
today's output. `PERSONAL_FIELDS` **is** the set of `structure.md` SR-7.5, in
one place: the serial number, Miniserver name, project name, local and remote
URLs, hostname, location, latitude/longitude/altitude, currency, the current
user's name and uuid, media-server MAC addresses and hosts, and every
project-chosen name (rooms, categories, controls, operating-mode names). The
whole-document payload (`Structure.raw`, and each control's `details`) is
**never** serialised: `to_jsonable` refuses it rather than emitting a copy
that happens to look clean. The output of `redacted_payload` keeps these
shapes and field names, so a schema-validating consumer sees one document
whether redacted or not. Two consumers never opt in, because they never opt
out: the recorder in `aioloxone.testing` and the integration's diagnostics
export always redact (CG-3's ruling), each with a test that fails when a
personal field survives.
```

**Interim rule (binding today).**

1. `aioloxone.redaction.PERSONAL_FIELDS` **is** SR-7.5's set, field for field;
   there is no second, narrower list anywhere in the library, and a model
   field outside the set is not "personal by feel".
2. `redacted_payload(obj)` returns the same shapes and field names as
   `to_jsonable(obj)` with markers in place of marked values;
   `to_jsonable(obj, *, redact=None)` keeps today's output by default.
3. `Structure.raw` (and a control's raw `details`) is **never serialised**:
   asking for it raises the contract's serialisation error — the class CG-2's
   accepted ruling assigns to a rejected payload type, named once in
   `errors.py`, not a new one invented here. A diagnostic that must show an
   unsupported block comes from `redacted_payload`, not from `raw`.
4. Exactly two consumers are always-on and cannot reach the unredacted path:
   the recorder in `aioloxone.testing` and the integration's diagnostics
   export; each has a test that fails when a personal field survives (CG-3's
   ruling).
5. Credential states are CG-G10-5's rule, not this one: `PERSONAL_FIELDS` is
   about the structure file's personal fields; the credential marks come from
   SR-7.1.

**Implements in.** `contract` (module `redaction.py`, the keyword, the set),
`structure` (what the model marks — its row owns `model.py`; WP-G.13 carries
the SR-7.5 wording), `testing` (the always-on recorder).

**Compatibility.** Additive (MINOR): a keyword defaulting to today's output,
one module, one set. Refusing `Structure.raw` is a behaviour change only for a
caller who was serialising project data wholesale, which AGENTS rule 2 already
forbade.

---

## CG-G10-7 — the auth reason → contract mapping; the token error is recorded, raised on one branch

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.
The two **⚠** rows went as built (candidate A) and the `public-key-stale` transient as classed: the ruling accepted every default, so the ⚠ markers below are settled history, not open questions.


**From** finding T-14. **Spec owner:** `auth.md` §2.5–§2.6, §4.6, §4.7, §4.10
and the reason→mapping table `auth.md` §8.4 (the section WP-G.11 supplies with
T-14's content); contract §Lifecycle, §Events (`AuthRequired`), §Errors.

**Reconciled with WP-G.11 (review R-1).** `auth.md` §8.4 states this mapping
from the machine's side and says the gate may adopt it verbatim; this section
is the contract-side mirror, and the two now answer every row the same way.
Two rows of the round-0 table were contested (`token-invalid`, whose surface
splits into branches, and `hash-alg-unsupported`); each contested branch is
marked **⚠ awaiting owner ruling — final class/reason may change under
CG-G10-7**, states the **one** behaviour an R.3 lane builds today, and names
both candidates. The tie went, every time, to `auth.md` §8.4 and to the reading
that cannot mis-route a consumer: never a reauthentication prompt for a fact
about the device or the network, and never a dead session with no prompt at all
when a credential really is needed.

**Conflict.** Contract §Errors presents `LoxoneTokenError` as a raised error
mapped to "reauth flow", while `auth.md` §4.7 says the token error is
**recorded, not raised past the machine**, and §4.10 fails a pass with
connection-class, auth-class or fatal outcomes named by *reason*, most of which
the contract never maps. A lane reading only the contract raises a token error
on a dead token and emits `AUTH_REQUIRED` for reasons that mean "the network is
broken".

**Proposed contract text.** §Errors' `LoxoneTokenError` row and §Events'
`AuthRequired` row:

```
| `LoxoneTokenError` | **recorded by the auth machine** when it drops a dead
  token and runs its one password login (`auth.md` §4.7): that recovery is
  internal and a consumer never sees it. The transport raises it on exactly one
  branch — the dead token with **no** password login available to fall back on
  (`auth.md` §8.4) — and on no other. | reauth flow, on that branch only |
```

```
| `AuthRequired` | `reason` | credentials or the stored token can no longer
  work. The reason vocabulary is the contract's existing four —
  `invalid-credentials`, `token-invalid`, `user-blocked`, `user-disabled` —
  and it is reached **only** from the mapping of `auth.md` §8.4: `token-invalid`
  fires only when the spec's one password-login fallback could not run. Every
  other auth failure is a connection-class failure (`RECONNECTING`), never a
  reauthentication request. |
```

**Owner option B** (not built, the owner's call): close the `AuthRequired`
vocabulary at three values by dropping `token-invalid` from §Events and from
`schema/contract-v1.json`'s description of the field (the field is a free
string with a described vocabulary, so this is prose, not a schema break).
Option B then needs a stated surface for the no-fallback branch — this section
builds option A because B leaves that session dead with no prompt.

**Interim rule (binding today).** One table, mirrored from `auth.md` §8.4. A
lane implements **this table** and invents no other mapping. The reason words
and the machine's own class tag (`auth` / `connection` / `fatal`) are
`auth.md` §4.10's and its vectors'; the raised class is the contract's.

| auth reason (`auth.md` §4.10 / §8.4) | machine class | raised error (transport) | `AuthRequired.reason` | why |
|---|---|---|---|---|
| `credentials-rejected` | auth | `LoxoneInvalidCredentialsError(reason="credentials-rejected")` | `invalid-credentials` | the password itself was refused after a real challenge (§4.7) |
| `token-invalid` | **internal** — the machine records it, drops the token (never kills), runs §4.7's one password login | **see the branch table below** | see the branch table | a dead token a password login healed is not the user's problem |
| `user-blocked` (close 4003) | fatal, never retried | `LoxoneUserBlockedError` | `user-blocked` | retrying extends the lockout (§8.1) |
| `user-disabled` (close 4006; on a token command also LL `423` — §4.7, the carrier WP-G.11's T-31 names) | fatal, never retried | `LoxoneUserDisabledError` | `user-disabled` | fatal from either carrier; the mapping is identical on purpose |
| `token-rights-denied` (403 on `getjwt`) | auth | `LoxoneAuthError(reason="token-rights-denied")` | **none** | the *rights config* rejects this client: re-entering a password changes nothing — a repair hint, not a reauth |
| `hash-alg-unsupported` **⚠** | auth (fail the pass, keep the token, not retried) | `LoxoneUnsupportedError(reason="hash-alg-unsupported")` — the `reason` keyword is CG-G10-8's widening | **none** | the challenge spoke an algorithm outside §3.1a: a firmware fact, not a credential fact |
| `public-key-stale` | connection (see the transient note below) | `LoxoneConnectionError(reason="public-key-stale")` | **none** | the server refused a key it served itself (§2.5); nothing here says the credentials are wrong |
| `keyexchange-rejected`, `key-request-rejected`, `token-command-refused`, `token-acquisition-refused`, `auth-deadline` | connection | `LoxoneConnectionError(reason=<the word>)` | **none** | §4.7's "any other code": nothing in the reply says the credentials are wrong |
| `token-refresh-failed` (connection kind, §4.6 exhausted) | connection | `LoxoneConnectionError(reason="token-refresh-failed")`; the transport reports `RECONNECTING` | **none** | the token is **kept** — an auth prompt would invite the user to destroy a working credential |
| `timeout` | connection | `LoxoneTimeoutError` | **none** | contract §Errors |
| `connection-lost` (a non-fatal close) | connection | `LoxoneConnectionError` | **none** | contract §Errors |
| `reply-in-wrong-state` | — | **nothing raised**: a diagnostic value only (§4.10) | **none** | defence-in-depth artefact, not a failure |
| `salt-rejected`, `salt-unusable` (§6.4, per secured-queue entry) | — | `LoxoneCommandRejected` carrying the reason, on that entry's future | **none** | one secured command failed; the connection is healthy |
| wrong visualisation password (`Code 500` on `ios`, §6.2) | — | `LoxoneSecuredCodeError` | **none** | a *different* password failed; the session stays authenticated |

`token-invalid` — what §4.7's one password login did decides the surface, and
only these branches exist. The first two rows are `auth.md` §8.4's row
(`failed` **or** `absent` → `LoxoneTokenError`); "failed" means **answered and
refused** — an *unanswered* login (timeout, close) is §4.7's last row and
§8.4's own "never an auth problem on connection failures" invariant, so it is
the connection branch, not an auth one.

| the one password login of §4.7 | raised error | `AuthRequired.reason` |
|---|---|---|
| succeeded | none | none |
| **answered and refused** **⚠** | `LoxoneTokenError` | `token-invalid` |
| **could not run**: the token store carries no password, so there is no fallback **⚠** | `LoxoneTokenError` | `token-invalid` |
| timed out, or the socket closed | `LoxoneConnectionError` | none |

And, unambiguously:

1. `AUTH_REQUIRED` / `AuthRequired` is emitted **only** from this table. Every
   reason not shown with a reason value is `RECONNECTING` or a raised error,
   never a reauthentication request.
2. The machine never raises past itself. `LoxoneTokenError` is *recorded* by
   §4.7 and *raised by the transport* only on the two `token-invalid` branches
   of the fallback table, and nowhere else.
3. `AGENTS.md`'s rule stays absolute: a refresh that failed for connection
   reasons never kills or invalidates the stored token.
4. If the owner wants `token-rights-denied` to reach a consumer as
   reauthentication, that is a fifth value and a ruling; the interim build says
   "none".

**⚠ `token-invalid` — awaiting owner ruling — final class/reason may change
under CG-G10-7.** Two branches of the fallback table are contested, and both
candidates below ask the user to re-enter credentials, so neither can leak and
neither can leave the session unprompted; the owner is choosing the *word and
class*, not whether a reauth happens.

- **Branch "could not run" (no password in the store)** — this branch did not
  exist in this package's round-0 table at all. Candidate A, **built here**:
  `LoxoneTokenError` + `AuthRequired(reason="token-invalid")` (`auth.md` §8.4;
  contract v1 §Events and `schema/contract-v1.json`'s described vocabulary).
  Candidate B (round 0, from the package prompt's "only `invalid-credentials`,
  `user-blocked`, `user-disabled`"): `LoxoneConnectionError(reason="token-invalid")`
  and **no** `AuthRequired`. A is built because on B a token-only installation
  whose token died gets a dead session with no prompt and no way for the
  consumer to learn a credential is needed — the mis-route a token policy must
  never make.
- **Branch "answered and refused"** — Candidate A, **built here**:
  `LoxoneTokenError` + `token-invalid`, i.e. `auth.md` §8.4's row verbatim
  ("failed **or** absent"). Candidate B: `LoxoneInvalidCredentialsError` +
  `invalid-credentials`, which is what `auth.md` §4.7's own bullet says about a
  `401` during a password login ("the password error, not the token error"). A
  is built so the two files state one surface; B is the more specific word for
  a consumer that translates the reason (`invalid_auth`).

**⚠ `hash-alg-unsupported` — awaiting owner ruling — final class/reason may
change under CG-G10-7.** Candidate A, built here
(`auth.md` §8.4): `LoxoneUnsupportedError(reason="hash-alg-unsupported")`.
Candidate B (round 0): `LoxoneAuthError(reason="hash-alg-unsupported")`. The
machine's class tag is **auth** under both readings (the vectors pin it) — the
disagreement is only the raised class. A is built because contract §Errors maps
`LoxoneAuthError` to "reauth flow", and an algorithm this library does not
implement is a firmware fact a reauthentication cannot fix;
`LoxoneUnsupportedError` already means "unsupported" and gains the `reason`
keyword under CG-G10-8.

**Transient, and why it cannot split the lanes.** `public-key-stale` is built as
**connection** class here, per the trust model of `auth.md` §2.5–§2.6 (the
*next pass* re-fetches the key; §4.4a is the unrelated fresh-key-per-token-command
rule) and per `G-QUEUE.md`'s owner question 3. Merged `auth.md` §4.10 still
tags `keyexchange.401` "auth class", and its vector `am-keyexchange.401` pins
`class: "auth"`, until WP-G.11 merges and changes both to `connection` (its
`PUBLIC_KEY_FAILURE_LIMIT` repair hint arrives with the same merge). The split
is safe in that window: the `auth` lane builds the machine to the vectors of
its own tree, and the class→error choice lives in the transport row, which
builds this table's right-hand columns. **The interim build is connection
class.**

**Implements in.** `contract` (the two rows above), `auth` (the machine emits
the reason words — its row owns `protocol/auth.py`), `transport` (the
class→error mapping, the fallback branch, and the one raise).

**Compatibility.** Clarification (MINOR): no name moves and no signature
changes. `token-invalid` stays in the documented `AuthRequired` vocabulary
(the interim narrows *when* it fires, not whether it exists), and
`LoxoneTokenError` stays public so no consumer's `except` clause breaks. Under
option B the change would instead remove a documented reason value — still
prose (the schema field is a free string), but a narrowing a strict consumer
could notice, and it is the owner's call, not this item's.

---

## CG-G10-8 — the refusal words get exception classes

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.


**From** finding T-13. **Spec owner:** `controls/README.md` §Arguments out of
range (the word `argument_out_of_range`), `protocol.md` §10.2 (one error type
on the wire path, machine-readable `reason`), `transport.md` §2.1 and §2.7
(the configuration class), `auth.md` §6 (secured controls).

**Conflict.** The specs refuse with machine words and the contract has no
class for most of them: an out-of-range enumeration must refuse before
sending, an unparsable non-JSON reply must raise "the single protocol error
type with a machine-readable reason", and a bad target or an unparsable probe
reply is "the configuration-class connection error" — yet the contract's error
table names no word for any of them, and its `LoxoneProtocolError` row covers
only "unparsable text reply".

**Proposed contract text.** §Errors gains one row, and two rows gain a clause:

```
| `LoxoneArgumentError` | a command refused **before sending** because an
  argument is outside its documented domain (`reason="argument_out_of_range"`)
  or the control has no such command (`reason="no_such_command"`). Base of
  `LoxoneCommandError`, also a `ValueError`: a refused command never reaches
  the wire (controls README §Arguments out of range). |
  `ServiceValidationError` |
```

```
| `LoxoneProtocolError` | wire violation: bad header, body without header,
  body overrun, unknown identifier, unparsable text reply, **a payload that is
  not XML (`reason="not_xml"`) or not an object (`reason="not_an_object"`)**
  (carries `reason`) | reconnect (framing resyncs); … |
| `LoxoneConnectionError` | unreachable, TLS/DNS failure, retryable close
  codes, **and a configuration refusal — a target that cannot be parsed or an
  unparsable probe reply (`reason="configuration"`, or the section's own
  sub-word such as `probe-reply-unparsable`)** | `ConfigEntryNotReady`; … |
```

**Interim rule (binding today).** One table, refusal word → class + `reason`:

| refusal word (spec) | raised | `reason` | raised when |
|---|---|---|---|
| `argument_out_of_range` | `LoxoneArgumentError(LoxoneCommandError, ValueError)` | `argument_out_of_range` | an enumeration argument (mode, mood, timer, scene, view word, table id) is outside its documented set, checked **before** any byte is written |
| `no_such_command` | `LoxoneArgumentError` | `no_such_command` | the action word does not exist for that control type, checked before sending |
| `secured-control` | `LoxoneUnsupportedError` | `secured-control` | `command()` for a control marked `isSecured` (CG-G10-4) |
| `not_xml` | `LoxoneProtocolError` | `not_xml` | a reply documented as XML does not parse as XML |
| `not_an_object` | `LoxoneProtocolError` | `not_an_object` | a reply documented as a key/value mapping parses to anything else |
| `oversize-body` | `LoxoneProtocolError` | `oversize-body` | a bounded read (`MAX_FETCH_BYTES`, a frame body) is refused before the parser sees it |
| `ll-refusal` | `LoxoneCommandRejected` | `ll-refusal` | a §5.7 read (`sys_info`, `fetch_file`) answered HTTP 200 with an `LL` envelope carrying a non-2xx `Code`; the code rides on the error, never the URL or token; never an authentication error (live LC-L.1-1) |
| `configuration` (and a section's own sub-word, e.g. `probe-reply-unparsable`) | `LoxoneConnectionError` | `configuration` / the sub-word | the target address cannot be built, or the probe reply is unusable |
| (existing words) | unchanged classes | unchanged | `protocol.md` §10.2, `auth.md`, `transport.md` as written |

Three consequences a lane must not improvise around:

1. `LoxoneArgumentError` is **additive and new**: base `LoxoneCommandError`,
   also inheriting `ValueError`, constructed with a required `reason` of
   exactly `argument_out_of_range` or `no_such_command`. Continuous scales
   **clamp** and never raise it (`controls/README.md` §Arguments out of
   range: class alone decides).
2. Random or hostile bytes still raise **only** the protocol error type on the
   wire path (`protocol.md` §10.2); `LoxoneArgumentError` belongs to the
   command path and is never raised by a decoder.
3. `LoxoneUnsupportedError` keeps its shipped first positional argument
   (`feature`) and **gains `reason: str | None = None` as a keyword** so the
   word can travel on the class the contract already documents (CG-G10-4).
   That widening is part of this item, not a new idea.

**Implements in.** `contract` (the new class in `errors.py`, the two widened
rows, the `reason` keyword), then the raising sites: `controls` lanes
(`argument_out_of_range`, `no_such_command`), `protocol` (`not_xml`,
`not_an_object`), `transport` (`configuration`, `oversize-body`,
`secured-control`).

**Compatibility.** Additive (MINOR): a new exception class under an existing
base, new `reason` values on existing classes, one keyword added. Nothing
that raised before stops raising; nothing an existing `except LoxoneError`
missed.

---

## CG-G10-9 — `token_rights` is an integer, raw and undecoded

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.


**Supersedes** the previous round's token-rights proposal **with the type
corrected** (its draft said `str | None`; the reply's `tokenRights` is a
bitmap number) — see the Old-id map. **Findings** T-10, T-32. **Spec owner:**
`auth.md` §4.1, §4.10's acquire/refresh rows; `structure.md` SR-3.1 (a
different field, `userRights`).

**Conflict.** The spec sentence "no document names the bits" overstates: the
document names `tokenRights` as a bitmap and lists permission bit-flags
[D v16 p. 16-17, p. 30], and the draft contract wording typed the value as a
`str` while the value on the wire is a number. The state machine's
`acquire.200` row also never stores the value, so a consumer that asks for it
gets `None` for a token that has rights.

**Proposed contract text** (appends to §"`TokenData`"):

```
`token_rights: int | None = None` carries the raw `tokenRights` value of the
`getjwt` reply [D v16 p. 16-17 "List of permission bit-flags", p. 30
"{tokenRights} holds a bitmap"], **undecoded**: the document names the bits
that gate *access*, but nothing names a bit the library would need to branch
on, so no rule in the library keys on them and none is invented.
`to_mapping()` / `from_mapping()` round-trip it when present and tolerate its
absence, so a token store written before the field exists keeps working and
never gains a guessed value. `MiniserverSession.token_rights: int | None` is
the current token's value, `None` before the first token.
```

**Interim rule (binding today).** `TokenData.token_rights: int | None = None`
and `session.token_rights: int | None`. Raw, undecoded, never defaulted to a
guessed value, absent in an old store round-trips as `None`. The machine
**stores** the value on every path that issues a token — `acquire.200` and
`refreshing.200` — so the session's read is the current token's value and not
perpetually `None`. **No helper that interprets a bit** is added by a lane:
interpreting the bitmap needs a document or a live check, and inventing one is
out of scope for R.3. The spec-side wording ("no document names the bits") and
the two §4.10 rows belong to `auth.md`, i.e. to WP-G.11 — see the hand-off in
the WP-G.10 report.

**Implements in.** `contract` (the field, property and schema property),
`auth` (the parse of the reply's field into the value — its row owns
`protocol/auth.py`).

**Compatibility.** Additive (MINOR): one optional dataclass field with a
default, one property, one optional schema property (`additionalProperties:
false` means the schema gains the property in the same change, which
§Versioning treats as MINOR).

---

## CG-G10-10 — the client uuid is per-session data, persisted

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.


**From** finding T-33. **Spec owner:** `auth.md` §4.1 (the `clientUuid` slot,
the 8-4-4-16 Loxone spelling), §4.3.

**Conflict.** The identity is built from the module constant `CLIENT_UUID`
(`protocol/const.py`), so every installation of the library presents one
client identity to the Miniserver. `TokenData` has no field to carry the
identity a token was issued for and `schema/contract-v1.json` keeps
`additionalProperties: false`, so there is nowhere to put it; `TokenChanged`
is the only persistence path, and a store that reloads a token without its
identity cannot prove the next `refreshjwt` belongs to the same client.
`docs/contract.md` §"`TokenData`" says nothing about it, while `auth.md` says
the identity is "persisted next to the token record".

**Proposed contract text** (appends to §"`TokenData`"):

```
`client_uuid: str | None = None` is the client identity the token was issued
for — the 16-byte id in Loxone's 8-4-4-16 printed form (`auth.md` §4.1), a
**per-session** value, not a library constant. It is persisted with the token
and round-tripped by `to_mapping()` / `from_mapping()` (absent in an old
store → `None`, never a guessed identity). `MiniserverSession` exposes the
identity it used; construction may override it, and the default stays stable
across passes for one store.
```

**Interim rule (binding today).** `TokenData.client_uuid: str | None = None`,
persisted and round-tripped as above; the session keeps one identity for its
lifetime and a token store written without the field loads as `None`. The
`CLIENT_UUID` constant stays (it is the shipped name and the default), but a
lane reads the identity through the session/token data, never by importing the
constant into a request builder. **Alternative the owner may prefer:** rule it
a library constant and keep today's behaviour — then this section is struck and
no field is added. Build the field: it is the reversible choice (an unused
optional field is nothing; a wrong shared identity cannot be undone per
installation).

**Implements in.** `contract` (the field, the round trip), `auth` (the builder
takes the value — its row owns `protocol/commands.py`, `protocol/auth.py`),
`transport` (session-level identity ownership).

**Compatibility.** Additive (MINOR): one optional field with a default;
`from_mapping` tolerating absence means an existing token store keeps loading.

---

## CG-G10-11 — carried items, unchanged (with one wording fix)

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.
Carried items applied; the opt-in `structure_check_interval` is **on hold (LC-F.12-4)** and out of contract v1.


**Carries over** four items of the previous round's gate list (their old ids
are in the Old-id map above) **unchanged in substance** — the full proposed
sentences are in the WP-F.12 report §2 for the owner; a lane needs none of
them, because the behaviour is already specified:

| carried draft (Old-id map) | what it adds | specified in | interim rule a lane builds |
|---|---|---|---|
| `CG-F12-3` (`docs/spec/contract-pending.md` Old-id map) | `fetch_file(path) -> tuple[bytes, str]`, `sys_info() -> str`, `MAX_FETCH_BYTES`, the `file_fetch_url` helper | `transport.md` §5.7 | build both reads exactly as §5.7 states them, bounded, never logged; the auth form behind the named helper because **LC-F.12-5** is open |
| `CG-F12-5` (`docs/spec/contract-pending.md` Old-id map) | `session.https_status: int \| None` | `transport.md` §2.3, §5.7 | the probe's field as a readout, refreshed per pass, `None` = the probe carried nothing; the TLS decision stays the constructor's |
| `CG-F12-6` (`docs/spec/contract-pending.md` Old-id map) | the contract names the minimum-firmware check | `auth.md` §4.9, `structure.md` SR-2.3 | **wording fix:** the constant is a **tuple of integers**, not a "dot-separated version tuple". `MINIMUM_SUPPORTED_FIRMWARE: Final[tuple[int, ...]]`, `meets_minimum_firmware(version, minimum=…) -> bool`, unverifiable versions count as supported. The floor's *value* is not a contract question and this item does not settle the `(7, 0, 0)`-vs-10.2 contradiction — that is WP-G.13's floor work with its own gate |
| `CG-F12-11` (`docs/spec/contract-pending.md` Old-id map) | opt-in `structure_check_interval` | `transport.md` §7.7 | **on hold, build nothing**: no polling is added unless **LC-F.12-4** comes back negative and the owner says so |

**Compatibility.** All additive (MINOR); the last is not built at all.

---

## CG-G10-12 — the interface conflicts, one ruling per name

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.
Its contract half is the §Versioning sentence recording the mood-id and `analog_value` rows as v1 corrections; its snapshot half — the ruling column itself — is applied to `docs/provenance/interface/**` by owner patch `23-interface-snapshot-cg-g10-ruling.patch` (delivered committed by WP-H.1 under `docs/provenance/proposed-patches/`; the snapshot files are owner-only since patch 16, so the owner applies it and moves the patch into `owner-patches/` in the same commit).


**From** finding T-4. **This item is also the ruling the runbook asks for**:
`docs/rework/queue/RUN-R.3.md` requires that a public shape move only under a
CG ruling, and each row below **is** the snapshot-regeneration ruling for its
name — the owner accepts the row, and the snapshot is regenerated from it in
the same pass (`uv run python scripts/provenance/interface_snapshot.py --write`,
whose diff is the review).

**Default: deprecate, don't remove, in v1.** Removing a public name is MAJOR
under §Versioning and there is no released consumer to break *and no way to
un-break one*: keep the name, mark it, and let it stop mattering.

| name (snapshot location) | the spec says | ruling (default) | class |
|---|---|---|---|
| `LOXONE_ERROR_VALUE` (`controls/inputs.pyi:9`) | `inputs.md` scopes the −1 rule to the named analog decoder; there is **no** general "−1 means no reading" | **keep the constant, deprecated and unused**: a docstring that says so, `__all__` entry kept, nothing reads it | additive (deprecation note); removal would be MAJOR |
| `analog_value(value: object) -> object` (`inputs.pyi:27`) | `inputs.md`: the analog decoder returns a reading or nothing | regenerate to `analog_value(value: object) -> float \| None` (the shape the spec always declared) | **meaning change** on the return type (MAJOR unless v1 is ruled unreleased) |
| `refreshtoken_legacy(...)` (`protocol/commands.pyi:10`) | `auth.md` §4: the modern refresh word is the one the machine sends | **keep it as a stub that raises `LoxoneUnsupportedError`** (`reason` = the word's own `legacy-command`): the name stays, the old endpoint is not sent | additive behaviour on a kept name |
| `lcv2_mood_id(value) -> int \| None` (`controls/lighting.pyi:11`) | `lighting.md` §Mood ids: ids are opaque **text** tokens | regenerate to `-> str \| None` | **meaning change** (MAJOR unless v1 unreleased) |
| `Mood.id: int`, `OFF_MOOD_IDS: frozenset[int]`, `ALL_ON_MOOD_ID: int` (`lighting.pyi:12-25`) | same section | `Mood.id: str`, `OFF_MOOD_IDS: frozenset[str]`, `ALL_ON_MOOD_ID: str`; the command side widens (`command_change_mood(mood_id: int \| str)`, `command_learn(mood_id: int \| str, …)`) | the read side is a **meaning change**; the command widening is additive |
| `is_writable(control, lock_state) -> bool` (`structure/locks.pyi:41`) | SR-6.1/SR-6.4: bits 4/5 are the *external*-scope pair, so writability depends on which kind of connection asks | add the keyword-only override: `is_writable(control, lock_state, *, external: bool \| None = None)` — `None` means "ask as an internal connection" (today's behaviour) | additive (a keyword with a default that reproduces today's answer) |
| `Category.default_rating` (`structure/model.pyi:38`) | SR-3.4 as drafted drops it; WP-G.13 reverses that draft | **keep the field** | additive (nothing moves) |
| `CurrentUser.user_rights: tuple[str, ...]` (`model.pyi:46`) | SR-3.1: `userRights` is a **bitmap integer**, and files have also carried names | `user_rights: int \| tuple[str, ...]` — the raw int is the primary reading, the tuple kept for the shape files really carry; the contradiction and its check stay named (`LC-R.2b-7`) | widening (additive for readers who only compare tuples) |
| `MiniserverType.UNKNOWN = 'Unknown type'` (`model.pyi:20`) | an unknown `msType` code is *unknown*, not an error | **keep the member**; change the vectors that assert its absence (WP-G.13 owns the vector edit) | additive (a kept name) |
| `CLIENT_UUID: Final[str]` (`protocol/const.pyi:16-17`), `JSON_WEB_MIN_FIRMWARE` | CG-G10-10; and a floor constant that duplicates the firmware floor owned by `auth.md` §4.9 / SR-2.3 | `CLIENT_UUID` per **CG-G10-10** (kept as the default, read through the session/token); `JSON_WEB_MIN_FIRMWARE` **kept, deprecated and unused**, the floor lives in `structure`/`auth` (CG-G10-11's firmware row) — one floor, one owner | additive (deprecation notes) |
| `StructureStore` (absent from the snapshot), `TokenData.token_rights`, `TokenData.client_uuid`, `session.https_status`, `session.target`, `LoxoneArgumentError`, `MiniserverSession.start_updates` | the items above | **additions**, per their own sections — `interface_check.py` treats additions as notes, so they need no regeneration ruling of their own beyond their section | additive |

**Interim rule (binding today).** Build to the **ruling** column. Where the
column says "keep … deprecated and unused", the lane keeps the name in
`__all__` and stops reading it; where it says "regenerate", the lane writes
the new shape and the snapshot is regenerated by the owner's accepted ruling,
**never** by the lane. A lane never regenerates the snapshot itself:
`interface_snapshot.py --check` staying green is the owner's step, and a lane
whose interface moved without an accepted ruling reports it.

**Implements in.** per row: `controls-lighting` (mood ids, analog value,
`LOXONE_ERROR_VALUE`), `structure` (`is_writable`, `user_rights`,
`MiniserverType`, `default_rating`), `auth` (`refreshtoken_legacy`,
`CLIENT_UUID`), `contract` (`start_updates`, the new class, the `TokenData`
fields).

**Compatibility.** Per row, and two rows are flagged **meaning change**: the
mood-id read type and the analog return type. Both follow spec rules the owner
has already accepted in `docs/spec/`, so the alternative is not "keep the old
shape" but "re-open those spec sections" — which is the owner's call, not a
lane's.

---

## CG-G10-13 — the session exposes the resolved target

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.


**From** finding T-50 (and WP-F.12 report §7 note 1, observed and left
untouched). **Spec owner:** `transport.md` §2.5–§2.7; `controls/intercom.md`
§Stream URL placeholders.

**Conflict.** The transport adopts a cloud domain per project (`transport.md`
§2.6: `loxonecloud.com` → e.g. `loxonecloud.cn`, "for every" later cloud
request and for the TLS hostname). The intercom's remote-connect form is built
by a consumer that cannot see the adopted domain, because no session member
exposes it — so a `.cn` project gets a `.com` stream host. Nothing in the
contract gives a consumer the resolved target.

**Proposed contract text** (appends to §Lifecycle's construction bullet):

```
`MiniserverSession.target` is the resolved target the session dialled, for
consumers that must build a URL to the same device (an intercom stream, a
still image): a frozen, log-safe record

    target: host: str        # the adopted host, the form the session uses
            port: int        # the adopted port
            serial: int | None
            cloud_domain: str | None   # the adopted DataCenter domain, None for a local target

It is refreshed per pass, carries **no credential and no token**, and is the
only way a consumer learns the adopted cloud domain. Its members are personal
data (`structure.md` SR-7.5: addresses and the serial), so the record is safe
to *hold* and to pass to a hostname builder but never safe to log or
serialise unredacted. Building a device URL from anything else — a hard-coded
domain, the constructor's host string, a journalled address — is a defect.
```

**Interim rule (binding today).**

1. Expose the resolved target as one read-only session accessor with exactly
   those four members (`host`, `port`, `serial`, `cloud_domain`), frozen,
   log-safe: no credential, no token, no URL with an auth form in it.
2. It reflects what the session adopted on the current pass (§2.5–§2.7), and
   `cloud_domain` is `None` for a purely local target.
3. Any URL a consumer builds to the device uses `transport`'s one hostname
   helper with the adopted domain — `dyndns_hostname(ip, serial, cloud_domain)`
   — and never a literal domain. Until the accessor exists, a lane that needs
   it reports the gap in its report; it does **not** invent a second hostname
   builder or a literal `.com`.
4. `target` is never logged beyond the redaction rules (host and serial are
   personal data — SR-7.5), and never serialised into a shareable payload
   unredacted.

**Implements in.** `transport` (the accessor and its per-pass refresh),
`contract` (the record type and the row), `controls-shading` (its row owns
`controls/intercom.py`, the first consumer; WP-G.14 carries the `.cn` vector).

**Compatibility.** Additive (MINOR): one read-only property and one new frozen
record.

---

## CG-G10-14 — delete the stale "permission 2 or 4" sentence

**Applied** in `docs/contract.md` by WP-H.1 (`c2f6318`); the *Interim rule* below is the final wording, kept as the record.


**From** finding T-71. **Spec owner:** `auth.md` §4.1; owner decision D7
(2026-11-01, recorded in contract §Decisions item 2).

**Conflict.** `docs/contract.md` §"`TokenData`" ends with:

> Whether tokens are requested with permission 2 (web, hours) or 4 (app,
> weeks) is decision D7 and belongs to A.4/A.7.

D7 was decided the same month the decision list was written — item 2 of the
same file says **permission 4 (app, weeks)** — so the contract keeps offering
a closed question, and a lane could build the wrong request from the sentence
nearest to `TokenData`.

**Proposed contract text** (replaces those two sentences):

```
Tokens are requested with permission 4 (app, weeks) — owner decision D7,
recorded below — and the permission is a request parameter, not contract
data: `TokenData` carries no permission field, and nothing in the library
infers a lifetime from the value.
```

**Interim rule (binding today).** Request permission 4 (`const.TOKEN_PERMISSION
== 4`), per `auth.md` §4.1 and D7; `TokenData` gains **no** permission field;
no rule branches on the permission value.

**Implements in.** `contract` (prose only, and no `TokenData` field); the
permission constant already lives where `auth.md` §4.1 puts it.

**Compatibility.** Contract prose only — no API, no behaviour, no class. This
is the cheapest item on the list and it removes a live ambiguity.

## Owner rulings of 2026-11-10 (WP-A.6 review)

- **`Target.serial` is `str | None`** (amends CG-G10-13; v1 is unreleased, so this is a
  correction, not a MAJOR). The Miniserver serial is hex/MAC text (the probe's `snr`), forwarded
  verbatim into URLs; an `int` cannot hold it. The transport fills it from the probe. The
  contract module, `schema/contract-v1.json` and the interface snapshot change together in the
  owner's snapshot update.
- **The transport redacts credential-bearing text states.** Only the transport holds both the
  structure and the delivery point, so it applies the structure's credential-state rule
  (`structure.md` SR-7.6, the single hook) to every text state before the value is stored in the
  state cache and before it is delivered to any subscriber. No consumer receives the raw value of
  a credential state. This must land before any integration platform consumes text states.

## Owner ruling of 2026-11-11 (WP-A.7): a first-pass 401 gets the grace window

Amends interim rule 4. A `401` on the **first** pass is not by itself proof of bad
credentials: a Miniserver that is still booting answers `401` to a valid token (the
2026-09-02 incident, LC-R.2d-2). The first pass therefore follows the same auth-failure
escalation as every later pass (transport.md §7.4: at least 5 failures **and** at least
300 s): while below that line, `run()` keeps retrying with the back-off schedule, the
session state is `CONNECTING`/`RECONNECTING`, and no `AUTH_REQUIRED` and no `AuthRequired`
are emitted. Only when the line is crossed does the first-pass auth failure surface as
`AuthRequired(reason=...)` — the CG-G10-7 table still decides the reason. Fatal close codes
(4003, 4006) and LL 423 stay immediate. ~~A caller of the bare `connect()` (outside `run()`)
still receives the error of that one pass; the grace window belongs to the supervisor.~~
*Superseded by the next section for a client that holds a stored token.*

## Owner ruling of 2026-11-11 (WP-A.7b): the first-pass 401 grace window also applies to `connect()`

Amends interim rule 4 again and supersedes the last sentence of the section above. Home
Assistant sets up with `connect()` then `start_updates()`, not `run()`, and builds a new
client on every setup retry; a power cut that restarts Home Assistant and the Miniserver
together met a `401` on the stored token and asked the user for credentials (the
2026-09-02 incident). Rule (`transport.md` §7.5):

- When the client was built with a **stored token**, a credentials rejection that ends
  `connect()` is judged by the **same** line as the supervisor's (≥ 5 failures **and**
  ≥ 300 s, `should_escalate_auth_failure` — no second threshold).
- Below the line, `connect()` raises a retryable `LoxoneConnectionError` with `code=401`
  (its `__cause__` is the `LoxoneInvalidCredentialsError`); the caller retries setup later
  (Home Assistant: `ConfigEntryNotReady`). No `AuthRequired`, no `ConnectionChanged`.
- The rejection that crosses the line raises `LoxoneInvalidCredentialsError` once; the
  history is then emptied.
- Without a stored token (a password login) a `401` is raised at once, as before. 4003,
  4006 and LL 423 stay immediate.
- The history survives the client: the caller owns an `AuthFailureLedger`
  (`aioloxone.transport`, fields `failures: int`, `first_failure: float | None`; methods
  `record(now: float) -> bool`, `clear() -> None`) and passes the same object to every client
  it builds for one Miniserver as `MiniserverClient(..., auth_failures=ledger)`. Times are the
  client's injected clock's `monotonic()`; clients sharing a ledger share one clock. A
  `connect()` that returns, or any other ending of its pass, empties the ledger. Without an
  injected ledger the client keeps a private one. The integration keeps one ledger per config
  entry for the life of the entry (not in per-setup runtime data, which a retry discards).
- `run()` is unchanged: it does not consult the caller's ledger; its supervisor keeps its own.

**Why a ledger, not a field of the token store or of `TokenData`:** the history is
process-lifetime state on a monotonic clock, so it must not be persisted (a reading of
`time.monotonic()` means nothing after a restart, and a restart after a power cut must start
a fresh window); `TokenData` is persisted and serialised by the contract schema, so a field
there would either be written to disk or need a non-persisted exception. A separate,
caller-owned object is the smallest shape that crosses client instances, and the supervisor
reuses the same class, so the counting exists once.

**Compatibility.** Additive (MINOR): a new keyword argument `auth_failures=None` on the
`MiniserverClient` constructor and a new class under `aioloxone.transport`; no new error type
(the below-the-line error is the existing `LoxoneConnectionError`). The interface snapshot
does not cover `aioloxone.transport`, so no owner snapshot item. **Meaning change** for a
consumer that called the bare `connect()` with a stored token: a `401` below the line used to
raise `LoxoneInvalidCredentialsError` and now raises `LoxoneConnectionError`; contract v1 is
unreleased (ruling of 2026-11-04), so this lands as a v1 correction.

## Owner rulings of 2026-11-11 (testing kit)

The owner accepted the recommendations of the R.3 review of the `testing` lane as one bundle.
The behaviour lives in the specs named below; this section records what touches the contract,
the interface snapshot or an owner-only file. The snapshot under `docs/provenance/interface/**`
is owner-only, so every **owner snapshot item** below is applied in the owner's snapshot update,
never by a lane. Until then `interface_check.py` reports these names as drift, and the drift is
expected.

- **GAP-12, the initial-tables predicate** (`transport.md` §3.5, vectors `initial-005` and
  `initial-008`). A value or text table counts if it completed **after `enablebinstatusupdate`
  was sent**. The window opens at the acknowledgement, and no acknowledgement still means no
  completion. This amends the wording "completed since the acknowledgement" in item 2 of
  CG-G10-2's interim rule above. The contract's ordering guarantee 1 does not mention the ack,
  so its text does not change. **Class:** a clarification of the predicate (it completes a pass
  that used to time out on firmware that acknowledges after the first table); no public name or
  signature moves.
- **GAP-14, `CommandReply` widens (owner snapshot item).** In
  `docs/provenance/interface/aioloxone/testing/server.pyi`, `CommandReply = str | None` becomes
  "any JSON value, or `None`": `CommandReply = JSONValue | None` with
  `JSONValue = str | int | float | bool | list[JSONValue] | dict[str, JSONValue]`, and
  `CommandHandler` keeps its shape over the wider alias. A non-`None` return is the `Code 200`
  value in its JSON type; `None` passes through to the core answer (`testing.md` §5.4).
  **Class:** additive widening. Every handler that returned `str | None` still type-checks.
- **GAP-13, the harness module (owner snapshot item).** A new module
  `aioloxone/testing/harness.pyi` holds `MiniserverHarness` and `run_harness`, which
  `aioloxone/testing/__init__.pyi` re-exports. `server.py` never imports the client
  (`testing.md` §8.5). **Class:** additive. The names are §8.4's, and the import path
  `aioloxone.testing` is unchanged.
- **New kit knobs (owner snapshot items, additive)** (`testing.md` §3, §4.1a, §5.5):
  - `FakeMiniserverConfig.unsecure_pass: bool = False` (K3);
  - `FakeMiniserverConfig.structure_text: str | None = None` (K5);
  - `FakeMiniserver.revoke_token(token: str) -> None` (K4);
  - the `route=` parameter on `LL_CODE_*` and socket faults, and `path=` on `HTTP_STATUS` (K1).
    These are keyword parameters of `inject(fault, **params)`, so no signature moves;
  - the re-armable `ll_code_401` (K2) is behaviour only, with no new name;
  - `LL_CODE_*` faults target the next token or password command (GAP-6). This is behaviour
    only, with no new name.
- **The pytest fixture's own `ClientSession` (owner-only file: `AGENTS.md` rule 5).** The
  carve-out is recorded in `testing.md` §8.6. Only the pytest plugin's `client_session` fixture,
  which serves `miniserver_harness`, may create an `aiohttp.ClientSession`, and a guard test pins
  it as the only `ClientSession(` in `src/`. The new fixture `client_session` in
  `aioloxone/testing/pytest_plugin.pyi` is an **owner snapshot item** (additive). Proposed
  wording for rule 5, for the owner to paste if wanted: "All HTTP and the websocket use the
  caller's `aiohttp.ClientSession`. Library code never creates a `ClientSession` or builds an
  `SSLContext`, except the `aioloxone.testing` pytest plugin's `client_session` fixture, which
  opens one session per test because a fixture has no caller to borrow one from."

---

## CG-P6-1 — where callbacks run, what is awaited, and `close()` from a callback

**Ruled** 2026-12-06 and applied to `docs/contract.md` in the P.6 build
(owner answers Q1–Q4 of `docs/rework/design/P.6-session-lifecycle.md` §8:
keep CG-1; a cancelled `close()` drops the undelivered events, `CLOSED`
included, and re-raises; an unbounded queue with no new stats field; apply
the text). Opened by work package P.6, 2026-12-05.

**From** review findings L-M1, L-M2, L-M3 and L-m6 (aioloxone review of
`main` @ `e4ecd1f`, 2026-12-05). **Spec owner:** `transport.md` §1.3, §3.7,
§4.4, §7.6. Design: `docs/rework/design/P.6-session-lifecycle.md`.

**Conflict.**

1. `docs/contract.md` §"Callback rule" says the implementation "checks with
   `inspect.iscoroutinefunction` and never awaits a sync callback". The
   implementation awaits whatever any callback returns when it is awaitable
   (L-m6), and the transport spec (§4.4 before P.6) said "a callback may
   return an awaitable and the transport awaits it". These are three
   readings of one rule. The binding one is the owner's ruling CG-1
   (2026-11-01, `docs/provenance/contract-gate.md`): "A callback may return
   an awaitable; the transport awaits it." The code follows it. The
   contract sentence is the stale one.
2. The contract says a callback "must not block". It does not say whether
   a callback may await the session it subscribed to. On 0.1.0, awaiting
   `close()` from a callback deadlocks the session (L-M1), and awaiting
   `command()` stalls the pump until the command times out (L-M2).
3. The contract does not say what `close()` does when its caller is
   cancelled. 0.1.0 swallows the cancellation (L-M3).

**Proposed contract text** (replaces §"Callback rule" and appends one
bullet to §Lifecycle after "`close()` is idempotent and latches"):

```
### Callback rule

Every `cb` is a plain callable run in the event loop, by one delivery task
per session, in the order the events happened. A callback may be sync or
async. If calling it returns an awaitable, the awaitable is awaited before
the next delivery. The check is on what the call returns, not on the
callable. Any other return value is ignored. A callback may await any
operation of the session it subscribed to: `command()`,
`secured_command()`, `close()`, and the rest. A slow callback delays later deliveries, never the
connection. Exceptions raised by a callback are logged (redacted) once per
callback and never end the session. Callbacks must not mutate what they
receive: every object the contract passes out is a frozen dataclass. While
a callback runs, the session's own reads (`state`, `snapshot()`,
`structure`) may already show newer values than the event it was given,
never older ones.

- `close()` never swallows its caller's cancellation. When it returns
  normally, `ConnectionChanged(CLOSED)` has been delivered. Called from
  inside a callback, it returns once the connection is closed, and
  `ConnectionChanged(CLOSED)` follows after that callback returns. A
  `close()` that is cancelled still finishes closing the connection, but
  the events not yet delivered, `CLOSED` included, are dropped.
```

**Interim rule (binding today).**

1. Delivery is `transport.md` §4.4: one dispatcher task, one FIFO queue,
   serial delivery; an event goes to the registrations in place when the
   dispatcher takes it, a state value only to those made before it was
   enqueued (§4.4.2, P.6b).
2. A callback's result is awaited when it is awaitable (`transport.md`
   §4.4.3, the CG-1 ruling).
3. Exceptions follow `transport.md` §4.4.4.
4. `close()` follows `transport.md` §7.6 rules 1–5. `connect()`,
   `start_updates()` and `run()` follow §3.7's "one first pass, shared" and
   "delivered before return".
5. No public name, signature, dataclass field or enum member moves. The
   interface snapshot is untouched.

**Implements in.** `transport` (`session.py`, `supervisor.py` only if its
`emit`/`flip` hooks change shape internally, `tuning.py` for
`DISPATCH_BACKLOG_WARN`). Work package P.6.

**Compatibility.** A v1 correction (contract §Versioning): no name or
signature moves. Item 1 corrects the contract sentence to the CG-1
ruling the code already follows, so no behaviour changes. Narrowing the
rule to coroutines only would change that ruling. It is owner question Q1
in the design note, not this item. Items 2 and 3 turn a deadlock, a stall and a swallowed
cancellation into defined behaviour. They break nothing that worked.

**P.6b addendum (2026-12-06, for the owner's review).** The P.6 review
(`P.0/reports/P.6-review.md`) led to three sentences in `docs/contract.md`
beyond the ruled text above, each restating what `transport.md` now pins:
(a) §"Callback rule": a failing callback is logged "by the callback's name
and the exception type only" (review item 1: the exception text can carry a
token); (b) §"Callback rule": a state callback receives the values applied
after it subscribed, an event callback every event still waiting (review
item 12: a snapshot-seeded consumer was replayed older values; this is what
0.1.0's inline delivery did for state values); (c) §Lifecycle: `connect()`
delivers the login's `TokenChanged` before it returns or raises (review
item 15: the old sentence said it delivers nothing, which the transport
spec and owner ruling 2026-11-08 contradict). No public name or signature
moves.

**P.6c addendum (2026-12-07, for the owner's review).** The P.6b review
(`P.0/reports/P.6b-review.md`, item 3) found that Home Assistant's
shutdown can return while the session's teardown still runs: it cancels
`run()` and does not await it. One sentence group is added to
`docs/contract.md` §Lifecycle, restating transport §7.6 rule 6: `close()`
awaited outside a callback is the awaited shutdown and returns only after
every task the session started has ended; a host that does not await
cancelled tasks awaits `close()` in its own stop hook. This is what
`close()` already did; the sentence makes it the contract a host can own.
No public name or signature moves.
