# Contract changes pending the owner's ruling — and what a lane builds today

Status: **normative interim rules** (WP-G.10, gate list for the owner). This
file is the only place an implementer reads about a contract change that has
not been ruled. `docs/spec/README.md` P-2 makes it binding: where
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

| id | item | supersedes / includes | compatibility | interim |
|---|---|---|---|---|
| CG-G10-1 | two-phase bootstrap: `connect()` then `start_updates()` | the bootstrap draft | **meaning change** (MAJOR unless contract v1 is ruled unreleased) | build the split; `run()` keeps the single call |
| CG-G10-2 | first-`CONNECTED` waits for the value and text tables only | the ordering-guarantee draft | **meaning change** of an existing guarantee (narrowing a wait that cannot complete) | two tables, one window |
| CG-G10-3 | `session.structure` after `connect()`; apply → emit → dispatch; the store seam shape | the structure-cache draft, seam shape corrected | additive (MINOR) + one clarifying sentence | bytes + marker, one shape |
| CG-G10-4 | `secured_command` is the only secured write; `command()` refuses a secured control; timeout row widened | the secured-write draft + T-12 | additive (MINOR) + one row widened | refuse before sending |
| CG-G10-5 | five credential names, one delivery ruling | the credential-list draft, corrected (T-11) | additive narrowing (MINOR) | marker, never raw |
| CG-G10-6 | one `PERSONAL_FIELDS`; `Structure.raw` never serialised; two always-redact consumers | the redaction draft + T-45 | additive (MINOR) | SR-7.5 is the set |
| CG-G10-7 | `LoxoneTokenError` internal; `AUTH_REQUIRED` three reasons only; the reason→error table | T-14 | clarification (MINOR) + a table no code may invent | table below |
| CG-G10-8 | the refusal words get classes: `LoxoneArgumentError`, protocol reasons, configuration word | T-13 | additive (MINOR) | table below |
| CG-G10-9 | `token_rights: int \| None`, raw and undecoded | the token-rights draft, type corrected | additive (MINOR) | `int \| None` |
| CG-G10-10 | `TokenData.client_uuid: str \| None = None`, persisted | T-33 | additive (MINOR) | persist and round-trip |
| CG-G10-11 | the carried items: device reads, `https_status`, minimum-firmware wording, opt-in structure check | four carried drafts (one reworded, one on hold) | additive (MINOR); the carried-opt-in item on hold | as carried |
| CG-G10-12 | the interface conflicts: one ruling per name, and that ruling *is* the snapshot-regeneration ruling | T-4 | mixed — each row carries its own class | deprecate, don't remove, in v1 |
| CG-G10-13 | a session accessor for the resolved target | T-50 | additive (MINOR) | build no hostname from fragments |
| CG-G10-14 | delete the stale "permission 2 or 4" sentence | T-71 | contract prose only | no code consequence |

### Old-id map

The previous round's gate ids appear **only in this subsection**. Anywhere
else in `docs/spec/`, a pointer to a pending contract change is written with a
`CG-G10` id — that is what the "every old mention names this file" check in
the WP-G.10 package measures, and these rows are the whole residual.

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

**Supersedes** the previous round's bootstrap proposal (`CG-F12-1` → this
file's Old-id map; the draft itself is in a report a lane may not read).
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
2. `await session.start_updates()` sends `enablebinstatusupdate` and returns
   when `transport.md` §3.5's predicate holds; the pass's first
   `ConnectionChanged(CONNECTED)` follows it. It is idempotent and latching:
   every later reconnect pass re-arms without the caller being asked again.
3. Between the two calls the session is `CONNECTING` and `snapshot()` is
   `None`. That is the documented no-information branch, never an error.
4. A first-pass failure — before `connect()` returns, or after
   `start_updates()` and before the first `CONNECTED` — raises the contract
   error out of the call the caller is in, leaves nothing running, and emits
   no `CONNECTED`. `AUTH_REQUIRED` is reached only for the three reasons of
   CG-G10-7.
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

**Carries** the previous round's redaction proposal **plus** T-45 (see the
Old-id map). **Spec owner:** `structure.md` SR-7.5,
SR-7.6; CG-3 as accepted by the owner on 2026-11-01.

**Conflict.** Contract §Serialisation names only `to_jsonable(obj)`. CG-3's
ruling created `aioloxone.redaction` with `PERSONAL_FIELDS`, and SR-7.5
enumerates the personal fields **wider** than the marked set the first draft
carried (serial number, Miniserver name, project name, local/remote URLs,
hostname, location, latitude/longitude/altitude, currency, the current user's
name and uuid, media-server MAC/hosts, and every project-chosen name). The
contract also never says what happens to `Structure.raw`, which holds the
whole document.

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

## CG-G10-7 — `AUTH_REQUIRED` has three reasons; the token error is internal

**From** finding T-14. **Spec owner:** `auth.md` §4.6, §4.7, §4.10, §8;
contract §Lifecycle, §Events (`AuthRequired`), §Errors.

**Conflict.** Contract §Errors presents `LoxoneTokenError` as a raised error
mapped to "reauth flow", while `auth.md` §4.7 says the token error is
**recorded, not raised past the machine**, and §4.10 fails a pass with
connection-class or auth-class outcomes named by *reason*, six of which the
contract never maps. A lane reading only the contract raises a token error on
a dead token and emits `AUTH_REQUIRED` for reasons that mean "the network is
broken".

**Proposed contract text.** §Errors' `LoxoneTokenError` row and §Events'
`AuthRequired` row:

```
| `LoxoneTokenError` | **internal/diagnostic only**: the auth machine records
  it when it drops a dead token and runs its one password login
  (`auth.md` §4.7); it is not raised past the machine, and a consumer never
  catches it. Kept public for diagnostics and for the shipped name. |
  (none — not a consumer-visible failure) |
```

```
| `AuthRequired` | `reason` | credentials or the stored token can no longer
  work. The reason vocabulary is closed at three values —
  `invalid-credentials`, `user-blocked`, `user-disabled`. Every other auth
  failure is a connection-class failure (`RECONNECTING`), not a reauthentication
  request. |
```

**Interim rule (binding today).** The reason→(error, `AuthRequired` reason)
table. A lane implements **this table** and invents no other mapping; the
reason words are `auth.md` §4.10's, unchanged.

| auth reason (`auth.md` §4.10) | outcome | raised error | `AuthRequired.reason` |
|---|---|---|---|
| `public-key-stale` | connection class — retryable, keep the token, retry the key per §4.4a | `LoxoneConnectionError(reason="public-key-stale")` | none |
| `hash-alg-unsupported` | auth class — fail the pass, keep the token | `LoxoneAuthError(reason="hash-alg-unsupported")` | none |
| `credentials-rejected` | auth class — password rejected after a real challenge | `LoxoneInvalidCredentialsError(reason="credentials-rejected")` | `invalid-credentials` |
| `token-rights-denied` | auth class — the token's permission was refused (403) | `LoxoneAuthError(reason="token-rights-denied")` | **none** — the user must be given more rights, not re-entered |
| `token-invalid` | **internal** — token dropped, never killed, one password login in the same pass | none past the machine (`LoxoneTokenError` recorded) | none |
| `token-refresh-failed` | connection class — the token is kept, never killed | `LoxoneConnectionError(reason="token-refresh-failed")` | none |
| `user-blocked` (close 4003) | fatal, never retried | `LoxoneUserBlockedError` | `user-blocked` |
| `user-disabled` (close 4006) | fatal, never retried | `LoxoneUserDisabledError` | `user-disabled` |

And, unambiguously:

1. `AUTH_REQUIRED` / `AuthRequired` is emitted for **exactly** the three
   reasons `invalid-credentials`, `user-blocked`, `user-disabled`. Any other
   auth failure is `RECONNECTING` or a raised error, never a reauthentication
   request.
2. `token-invalid` never reaches the consumer as a raised error and never
   becomes `AUTH_REQUIRED`: §4.7's one password login is the recovery, and a
   login that then fails is `credentials-rejected`, which *does* map.
3. `AGENTS.md`'s rule stays absolute: a refresh that failed for connection
   reasons never kills or invalidates the stored token.
4. If the owner wants `token-rights-denied` to reach a consumer as
   reauthentication, that is a **fourth** reason and a ruling; the interim
   build says "none".

**Implements in.** `contract` (the two rows above), `auth` (the machine
already produces these reasons — its row owns `protocol/auth.py`), `transport`
(the outcome→state mapping).

**Compatibility.** Clarification (MINOR): no name moves, no signature changes.
The one *behavioural* narrowing — a token-invalid path that no longer surfaces
a token error — follows the spec that already binds, and the exception class
stays public so no consumer's `except` clause breaks.

---

## CG-G10-8 — the refusal words get exception classes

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
