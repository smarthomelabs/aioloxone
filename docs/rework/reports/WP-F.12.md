# WP-F.12 — report: the integration-facing spec gaps

| | |
|---|---|
| Package | [WP-F.12](../prompts/WP-F.12-library-spec-gaps.md) — library spec and contract gaps the integration depends on |
| Branch | `wp/F.12-integration-facing-spec`, off `main` at `73d6fca` (F.8 and F.7 already merged, so the package was never blocked) |
| Worktree | `.wt/F.12` — the shared checkout sits on a `wip` commit and was not touched |
| Written | `docs/spec/` prose, `docs/spec/vectors/*.json`, `LIVE-CHECKS.md` (appends above `## Settled`), this report |
| Not written | `docs/contract.md` (owner absent — §2 is the gate list instead), `src/`, `tests/`, queue files, `docs/spec/controls/intercom.md`, anything in `ha-loxone-miniserver` |
| Gate | 11 items (CG-F12-1 … CG-F12-11), **none applied**: ten are additive under the contract's own versioning rule, one (CG-F12-10) rewords an existing ordering guarantee; the spec carries one cross-reference line per item |
| Findings | E-31, E-42, E-70, E-71, E-87, E-91, E-92 from the integration review `REVIEW-2026-11-02-int-spec.md` (`FINDINGS.md` named in the prompt exists in neither repository; the review file is the same content, read read-only) |
| CHANGELOG | no line: this package changes no shipped behaviour and no shipped name (spec and vectors only) — the same call F.8 made when it merged (`58284fb`). Every shipped-name change this spec *implies* is listed in §6 so the implementing lane writes the entry. |

Commits, oldest first:

| commit | subject |
|---|---|
| `7cea66d` | spec(testing): name the harness API the integration imports |
| `6ddb4d2` | spec(transport): name the two-phase bootstrap connect() and start_updates() |
| `7228192` | spec(structure): rule CG-3's redaction names, add lastid, name the diff member |
| `af5dee4` | spec(transport): the reads the integration cannot build itself |
| `e204635` | spec(controls): specify the Irrigation family before anyone implements it |
| `c4d6d6b` | spec(controls): make a mood id an opaque text token |
| `8461f49` | spec(controls): give animation 6 no device class, on purpose |
| `c0cd5ba` | docs(live-checks): ask what animation 6 and mood ids look like |
| `a88cc38` | spec(controls): scope the -1 rule, retire the analog sentinel |
| `d427bf6` | docs(rework): report WP-F.12 - names, gate list, lanes and checks |

Three commits follow the table: it names gate item **CG-F12-10** at
`transport.md` §3.5's pending-ruling marker (§10 already named it), evidences the
two report-only cross-lane notes of §7, and updates this table.

---

## 1. Names, exactly as the integration must import them

Every row is a name the consumer writes in its own code. Behaviour stays in the
cited owning section — this section lists spellings, it restates no rule.

### 1.1 Test kit — what a consumer test imports (E-91, `testing.md` §8.4)

| Consumer need | Import | Note |
|---|---|---|
| device + contract-shaped client | `aioloxone.testing.MiniserverHarness`, `aioloxone.testing.run_harness(fake=…, client_session=…, config=…)` | the caller's `aiohttp.ClientSession` is required and never closed by the harness |
| the pieces | `harness.fake`, `harness.session` | |
| the documented pass, one call | `await harness.setup()` | `transport.md` §3.7's two steps, in order |
| the split itself | `await harness.session.connect()` then `await harness.session.start_updates()` | the harness does not pick the consumer's shape |
| broadcast a state | `harness.push(uuid, value)`, `harness.push_text(uuid, text)` | **these two broadcast** |
| set a state, no broadcast | `harness.feed(uuid, value)` | `feed` never broadcasts — a test that means "the device told the client" uses `push` |
| a write that moves a state | `harness.echo(action_uuid, action, state_uuid, value)` | |
| assert what the device received | `harness.sent` → tuple of `SentCommand` (decrypted, read-only) | |
| break the connection | `harness.inject(fault, **params)`, `harness.clear_faults()` | `Fault.DROP_TCP`, `Fault.STALL`, `Fault.CLOSE_4003` … `Fault.CLOSE_4008`, `Fault.CLOSE_CODE(code=…)` |
| an unmodelled route | `harness.fake.add_handler(prefix, fn)` | |
| fixture | `miniserver_harness` (function scope, from the `aioloxone` `pytest11` plugin) | extend by *requesting* it under your own prefix; never redefine `miniserver_harness`, `fake_miniserver`, `fake_miniserver_config`, `fake_miniserver_factory` in a consumer `conftest.py` |

Consumer-side names that must **not** appear (they shadow the kit and are the
drift N2 exists to prevent): `feed` meaning a broadcast, `sent_commands`,
`drop_connection`, `stall_connection`, `anonymise_official`.

### 1.2 Bootstrap (E-91, `transport.md` §3.7)

| Step | Call | Who |
|---|---|---|
| 1 | `await session.connect()` — probe, key, websocket, key exchange, auth, version token, structure | the library; returns with `session.structure` readable, `enablebinstatusupdate` **not** sent |
| 2 | build platforms, subscriptions, caches from `session.structure` | the caller; the library waits |
| 3 | `await session.start_updates()` — `enablebinstatusupdate`, returns when §3.5's predicate holds; the pass's first `ConnectionChanged(CONNECTED)` follows | the library |

Nothing reaches a subscriber before step 3; `start_updates()` is idempotent and
latching, so a reconnect re-arms without the caller; a consumer with no platform
split calls the supervisor entry point `run()` once (§7.1, which runs both phases
in this order) and keeps the contract's single-call behaviour. Names:
`MiniserverSession.connect`, `MiniserverSession.start_updates`, supervisor entry
point `run()` (§7.1) → gate item **CG-F12-1**.

### 1.3 Redaction (E-92, `structure.md` SR-7.6, CG-3 as ruled)

| Need | Name |
|---|---|
| marked-field set | `aioloxone.redaction.PERSONAL_FIELDS` |
| shareable payload | `aioloxone.redaction.redacted_payload(obj)` |
| serialiser keyword | `to_jsonable(obj, *, redact=…)` — **default off** for general callers |
| credential names withheld | `lastcode`, `lasttag`, `events`, `nfcLearnResult`, `lastid` (`structure.md` SR-7.1) |

The library's recorder and the integration's diagnostics export call the hook
with redaction **on** and cannot reach the unredacted path (CG-3's ruling).
Contract text for §Serialisation → **CG-F12-9**.

### 1.4 Session reads and values the consumer cannot build (E-87, E-92, `transport.md` §5.7)

| Member | Shape | Gate item |
|---|---|---|
| `secured_command(cmd, code)` | already in `MiniserverSession`; error mapping fixed in §5.7 | CG-F12-2 |
| `fetch_file(path)` | `-> tuple[bytes, str]` (body, `Content-Type`), bound by `MAX_FETCH_BYTES`, never logged, one named helper `file_fetch_url` | CG-F12-3 |
| `sys_info()` | `-> str`, raw `/jdev/sys/info` text; parsing belongs to `controls/system.md` | CG-F12-3 |
| `TokenData.token_rights`, `session.token_rights` | raw `tokenRights`, undecoded, optional | CG-F12-4 |
| `session.https_status` | `int \| None` (1 TLS available, 2 certificate expired, `None` = probe carried nothing) | CG-F12-5 |
| `MINIMUM_SUPPORTED_FIRMWARE`, `meets_minimum_firmware(version)` | public check **before** construction (`aioloxone.structure`, `Final[tuple[int, …]]`; no top-level re-export is claimed) | CG-F12-6 |
| `session.structure` read path + `structure_store` seam | apply → emit → dispatch (§7.7); cache persistence like `token_store` | CG-F12-7 |

### 1.5 Structure diff members (E-92, `structure.md` SR-8.3)

`added`, `removed`, `changed`, `last_modified_changed`. The last one is named for
the file key it compares (`lastModified`), not for the event, so it cannot be
confused with the `StructureChanged` payload. It is **not** a gate item: the
contract does not name diff members, `structure.md` does.

### 1.6 New control names

Irrigation (`controls/irrigation.md`, E-71 — nothing shipped yet, so this file is
the first statement):

* class `Irrigation`, record `IrrigationZone`;
* constants `IRRIGATION_IDLE_ZONE`, `IRRIGATION_ALL_ZONES`, `IRRIGATION_MAX_ZONES`,
  `IRRIGATION_SELECT_OFF`, `IRRIGATION_SELECT_ALL`;
* decoders `irrigation_active_zone`, `irrigation_is_running`, `irrigation_zone_records`;
* builders `command_start`, `command_start_force`, `command_stop`, `command_select`,
  `command_select_all`, `command_select_off`, `command_set_duration`,
  `command_set_durations`;
* the one flip helper `irrigation_select_segment` (LC-F.12-1).

Lighting (E-42) — shipped names, **type change** on the read path:
`lcv2_mood_id(object) -> str | None`, `Mood.id: str`, `OFF_MOOD_IDS: frozenset[str]`
(`{"0", "778"}`), `ALL_ON_MOOD_ID: str` (`"777"`); command side only widens
(`command_change_mood(mood_id: int | str)`, `command_learn(mood_id: int | str, …)`).

Shading (E-70): `cover_kind(animation, gate=False)` unchanged in name; the Jalousie
table loses 6 and 3 (both → `None`), so `CoverKind.AWNING` has no producer.

Inputs (E-31): `analog_value(value) -> float | None` with **no** marker;
`LOXONE_ERROR_VALUE` retires.

---

## 2. Contract-gate list — additive (MINOR), none applied

The owner is absent, so no line of `docs/contract.md` moved. Rows follow the
`docs/provenance/contract-gate.md` shape: proposal, shape of the change,
compatibility. Ten of the eleven are additive under contract §Versioning ("a new
optional field, a new event type, a new method is a MINOR"); **CG-F12-10 rewords
an existing guarantee and is marked as such**. Quoted contract text is the
**proposed** wording, ready to paste; an agent never pastes it.

| id | proposal | shape of the change | compatibility |
|---|---|---|---|
| CG-F12-1 | two-phase bootstrap: `connect()` then `start_updates()` | new `MiniserverSession.start_updates()`; §Lifecycle's first bullet splits in two | new method = MINOR; `run()` keeps the single-call shape, so a consumer that never adopts the split behaves as today; the contract is unimplemented (contract.md Status: "Nothing in this file is implemented yet"), so no caller exists to break |
| CG-F12-2 | put `secured_command` in the operations table and fix its error mapping in §Errors | one table row + one §Errors sentence; no signature change (the member is already in `MiniserverSession`) | documenting an already-public name; MINOR |
| CG-F12-3 | `fetch_file(path)` and `sys_info()` | two new methods, one new constant `MAX_FETCH_BYTES` | new methods = MINOR |
| CG-F12-4 | the token's rights on `TokenData` and the session | one optional dataclass field with a default, one property, one optional schema property | optional field + property = MINOR; `additionalProperties: false` means the schema gains the property in the same change (an optional addition stays MINOR per §Versioning) |
| CG-F12-5 | `session.https_status` | one new read-only property | MINOR |
| CG-F12-6 | the contract names the minimum-firmware check consumers may call | one sentence in §Lifecycle; the names already exist in `aioloxone.structure` | documentation of already-public names = MINOR; the value and its evidence stay in `auth.md` §4.9 (and the merged constant's value diverges — §6) |
| CG-F12-7 | how a consumer reads the new structure, and a persistent structure cache | one clarifying sentence on `session.structure`; `structure_store` in the construction bullet; optional `StructureChanged.reason` | clarifying sentence is not a change; new constructor parameter + optional event field with default = MINOR |
| CG-F12-8 | `lastid` in ordering guarantee 5 | one word added to a withheld-names list | narrowing a leak: MINOR (no consumer may depend on a credential reaching it — `AGENTS.md` rule 2) |
| CG-F12-9 | §Serialisation names the redaction hook | keyword, module, set, function, two always-on consumers | CG-3 as accepted 2026-11-01; default off keeps today's output = MINOR |
| CG-F12-10 | ordering guarantee 1's table list vs §3.5's predicate | guarantee 1's enumeration reworded | **the one item that changes a meaning**; see its text below — without it the spec and the contract contradict (WP-F.8's S-25) |
| CG-F12-11 | opt-in `structure_check_interval`, default off | one constructor option | MINOR, and the only exception to the project's no-polling rule: it needs the owner's explicit nod, and only if LC-F.12-4 comes back negative |

### CG-F12-1 — bootstrap

Replace §Lifecycle's first bullet and add the method:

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
  branch, not an error. `close()` does not un-latch it; calling it on a
  closed session raises `LoxoneConnectionError`.
```

```python
    async def connect(self) -> None: ...
    async def start_updates(self) -> None: ...
    async def close(self) -> None: ...
```

Justification for the gate: the split is the only shape that lets a consumer
build platforms from the structure *before* device traffic arrives, and the
"HTTP first" alternative is impossible — the structure itself arrives over the
websocket (`transport.md` §3.4). `run()` (§7.1) still runs both phases, so the
existing single-call promise is preserved rather than narrowed.

### CG-F12-2 — `secured_command`

Add the fourth/fifth row to "The three operations" (owner decision 1 already
called `secured_details` "a fourth operation"; the table itself was never
extended):

```
| `secured_command(cmd, code)` | the same write for a control the project
  marked `isSecured`, sent with the visualisation password [D]. `code` never
  enters a log line, a `repr`, a `CommandResult` or a diagnostic. Mapping:
  wrong code → `LoxoneSecuredCodeError`; another non-success `Code` →
  `LoxoneCommandRejected` (carries `code`); no release inside
  `SECURED_COMMAND_TIMEOUT` → `LoxoneTimeoutError`; a `jLocked` control →
  `LoxoneLockedError` before anything is sent; no open pass →
  `LoxoneConnectionError` |
```

### CG-F12-3 — device files and diagnostics

```
| `fetch_file(path)` | one **finite** device file — a
  `camimage/{uuidAction}/{timestamp}` bell picture, an intercom still [D] —
  as `(body, content_type)`, over the session's adopted base and the HTTP
  token form. Bodies above `MAX_FETCH_BYTES` are refused before they are
  read. The URL carries the auth form, so neither the URL nor the raw path
  is ever logged; the log line is the route word and the byte count,
  redacted. Whether every generation serves these non-`/jdev` routes with
  that auth form is unobserved (LC-F.12-5) |
| `sys_info()` | the raw `/jdev/sys/info` text [O R4 §2.12]; parsing, size
  cap and BOM handling belong to the structure/control layer, not here, and
  nothing in the library polls it |
```

### CG-F12-4 — token rights

Append to §"`TokenData`":

```
`token_rights: str | None = None` carries the raw `tokenRights` value of the
`getjwt` reply [D], **undecoded**: no document names its bits, so no rule in
the library keys on it and none is invented. `to_mapping()` /
`from_mapping()` round-trip it when present and tolerate its absence, so a
token store written before the field exists keeps working and never gains a
guessed value. `MiniserverSession.token_rights: str | None` is the current
token's value, `None` before the first token.
```

### CG-F12-5 — `https_status`

```
`MiniserverSession.https_status: int | None` — the probe's `httpsStatus`
[O R4 §2.1: `1` TLS available, `2` certificate expired], refreshed on every
pass, `None` when the probe carried nothing. It is a readout for a repair
flow; the TLS decision stays the constructor's `ssl` choice.
```

### CG-F12-6 — minimum firmware

```
A consumer may check the supported floor before it builds a session, so
"firmware too old" is an answer in a configuration flow rather than a failed
connect: `aioloxone.structure.MINIMUM_SUPPORTED_FIRMWARE` (a dot-separated
version tuple) and `meets_minimum_firmware(version, minimum=…) -> bool`.
Unverifiable versions count as supported — a repair must never fire for a
version the code could not read. The floor's value and its evidence live in
`docs/spec/auth.md` §4.9 with `structure.md` SR-2.3 taking the same number
(CG-6: the live-check ids are named there); the contract names the check, not
the number.
```

### CG-F12-7 — structure re-read and the cache seam

```
`session.structure` is the structure the session has **applied**: on a change
the session applies the new structure, then emits `StructureChanged`, then
dispatches states, so a callback reading `session.structure` sees the
structure its own event announces [policy — transport §7.7; ordering
guarantee 3 unchanged]. The diff is the consumer's (`structure.md` SR-8).

`StructureStore` is the persistent structure cache, one seam like
`token_store`: `async load() -> str | None` and `async save(text: str) ->
None`. Construction takes `structure_store=None`, and then the cache is
memory-only. Without it the whole file is re-downloaded on every pass.
```

Optional extra in the same item, only if a consumer needs to tell a live push
from a reconnect: `StructureChanged.reason: str | None = None` with
`"pass"` / `"push"` — deliberately left out unless asked for, because a payload
field is forever.

### CG-F12-8 — `lastid`

```
5. Auth replies (`getkey2`, `getjwt`, `refreshjwt`, `getvisusalt`, …) are
   **never** delivered to state callbacks, and NFC Code Touch credential
   states (`lastcode`, `lasttag`, `events`, `lastid`) never leave the library
   at all [O, old-fork rule; AGENTS.md].
```

`lastid` is the raw tag id the reader streams as a runtime state; it appears in
no *Structure File* [D absence] and its evidence is another client's reader-state
list [X] (`structure.md` SR-7.1). A name missing from a withhold list leaks a tag
id into every diagnostic; adding it costs nothing.

### CG-F12-9 — serialisation and redaction

Extend §Serialisation:

```
`to_jsonable(obj, *, redact=None)` converts contract objects to plain JSON
data. `aioloxone.redaction` is the single redaction rule set:
`PERSONAL_FIELDS` marks the fields, `redacted_payload(obj)` produces a
shareable payload, and `redact=` opts a general caller in — the default
keeps today's output. The output of `redacted_payload` keeps these shapes
and field names, so a schema-validating consumer sees one document whether
redacted or not. Two consumers never opt in, because they never opt out: the
recorder in `aioloxone.testing` and the integration's diagnostics export
always redact (CG-3's ruling), each with a test that fails when a personal
field survives.
```

### CG-F12-10 — ordering guarantee 1 versus §3.5 (the meaning change)

Current text requires value, text, **daytimer and weather** tables before the
first `CONNECTED`. `transport.md` §3.5 requires value + text only, because
weather arrives only "If an active Weather-Abo is up and running" [D v16 p. 22]
and a predicate that waits for it can never complete on a house without the
subscription. Proposed:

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

Why this belongs at the gate and not in a spec edit: it changes what a consumer
may rely on (four tables → two), which is a *meaning* of the contract. Until the
ruling lands, `transport.md` §3.5 carries the pending-ruling marker and §10's
drift item is the pin.

### CG-F12-11 — opt-in structure check

```
- `structure_check_interval: float | None = None` — when set, the session
  re-reads the structure version token at most this often while the
  connection is live, so a change that pushes nothing on the open socket is
  noticed within the interval. Default `None`: push only, no polling. LC-F.12-4
  decides whether the option is ever needed; if a Config deploy does push
  something, this option is not added.
```

Justification: `modifications` is published for "structural changes made via API
(not via Loxone Config)" [D v17 p. 11 §globalStates], which reads as a Config
deploy being silent on the live socket. The integration's "a new control appears
without a reload" promise is only true within whatever delay LC-F.12-4 measures.

---

## 3. Which lane implements what

| Deliverable | Contract text | Code owner (R.3 wave 2 unless noted) |
|---|---|---|
| Harness names (E-91) | — | `testing` (wave 2, N2's delivery row): `src/aioloxone/testing/*` including the rebuilt harness; `tests/testing/harness.py` is `git rm`'d, not moved |
| Bootstrap split (E-91) | CG-F12-1 | **no R.3 lane row owns `src/aioloxone/transport/`** (it holds only `__init__.py`, AUDIT "Clean, A.6/A.7"): the session implementation belongs to A.6/A.7; the `MiniserverSession` protocol change belongs to `contract` (wave 1). Owner/queue item Q1 below |
| Redaction names (E-92, CG-3) | CG-F12-9 | `contract` (`src/aioloxone/redaction.py` is already its row), recorder side in `testing` |
| `secured_command` mapping, `fetch_file`, `sys_info`, `https_status`, `token_rights` (E-87/E-92) | CG-F12-2/3/4/5 | `contract` for the types and schema; same transport-implementation gap as above |
| `MINIMUM_SUPPORTED_FIRMWARE` named by the contract (E-87) | CG-F12-6 | `structure` — the names are already public there (`src/aioloxone/structure/firmware.py`, re-exported by `structure/__init__.py`); no new export is asked for. **The merged value `(7, 0, 0)` contradicts the [D] floor `(10, 2, 0)` of `auth.md` §4.9 / SR-2.3 — see §6** |
| Structure read path + `structure_store` (E-92) | CG-F12-7 | `contract` (protocol/constructor annotation), transport implementation for the cache use |
| `lastid` in guarantee 5 | CG-F12-8 | `contract` (sentence) + `structure` (SR-7.1 row is already there) |
| Ordering guarantee 1 wording | CG-F12-10 | `contract` (and the fake's knob stays `initial_tables`, `testing`) |
| `structure_check_interval` | CG-F12-11 | transport/A.6/A.7, only if LC-F.12-4 says so |
| Irrigation family (E-71) | — | **no owning lane**: `src/aioloxone/controls/irrigation.py` is new, so it has no AUDIT row and no RUN-R.3 row; the owner assigns it (the closest existing rows are `controls-shading` and `controls-energy`, neither is a claim). The single registration line in `src/aioloxone/controls/__init__.py` belongs to `controls-lighting` |
| Mood-id texts (E-42) | — | `controls-lighting` (`lighting.py`), interface snapshot regeneration in the same lane |
| Animation 6 (E-70) | — | `controls-shading` (`shading.py`) |
| Analog scope + `LOXONE_ERROR_VALUE` retirement (E-31) | — | `controls-lighting` (`inputs.py`) |

**Owner/queue items**

1. **Q1 — no lane owns the transport implementation.** Everything in §1.2 and
   §1.4 is new code with no RUN-R.3 row (`AUDIT.md` lists only
   `src/aioloxone/transport/__init__.py`, Clean, A.6/A.7). Either add a wave-2
   `transport` row or state that A.6/A.7 continues to own it; a lane that needs
   those files must report BLOCKED, not take them.
2. **Q2 — assign the Irrigation family** (§3 row above).
3. **Q3 — the fifth vector file**: `controls/README.md` §Vectors still lists four
   files; `controls-irrigation.json` is the fifth. That section is outside the
   one row this package may edit (`controls/README.md`'s family-files list), so it
   is a one-line owner patch or a controls-lane task.

---

## 4. New live checks (all `Result: open`, all above `## Settled`)

| id | question | [I] flip point | blocked work |
|---|---|---|---|
| **LC-F.12-1** | Irrigation `select/{zone}`: which id base opens zone 1? Takes over the integration's planned `LC-B.24-1` — one question, one id, in the repository that owns the rule | `irrigation_select_segment` | integration B.24 |
| **LC-F.12-2** | Does any project report Jalousie `animation` 6 (or 3), and behind what drive? | `cover_kind`'s Jalousie table | the cover family's device classes |
| **LC-F.12-3** | Does a firmware 17 controller stream mood ids as `ID…` tokens or bare numbers? | `lcv2_mood_id` (accepts both) | nothing blocks: the rule is shape-independent |
| **LC-F.12-4** | Does a Loxone Config deploy push anything on a live socket? | `structure_change_push_seen` | CG-F12-11, integration's stale-devices package |
| **LC-F.12-5** | Do device file routes answer an authenticated HTTP GET with the token form? | `file_fetch_url` | `fetch_file` (CG-F12-3), intercom stills |

Reused, not re-minted: **LC-F.10-4** (named analog no-value marker) is the id for
E-31's [I] — E-31 asks for "a new LC", and minting a second id for one question is
what this package is fixing elsewhere (LC-B.24-1 vs LC-F.12-1). `LC-A.10-4` was
left untouched (its `ts`-seconds over-claim belongs to A.10/B.11).

---

## 5. Findings: disposition and evidence tags

| finding | disposition | evidence |
|---|---|---|
| **E-31** −1 as "no reading" everywhere | Spec scopes the rule to `analog_value` and states the generic decoder has **no** marker; per-state sentinels stay with their owner file, cited not restated (TimedSwitch, lighting, shading, energy, irrigation); the merged `LOXONE_ERROR_VALUE = -1.0` retagged **[X]** (its `[O]` comment repeats the open question rather than citing an observation) and retired; the document flags a bad analog value in a *second state* (`UpDownLeftRight analog` has `value` **and** `error`) | [D §InfoOnlyAnalog 2933-2947, §UpDownLeftRight analog 5864-5867; D absence; X; S] — vectors `ctl-in-004`, `ctl-in-005` (both now carry `current`), `ctl-in-009` |
| **E-42** mood-id type | Ids are **opaque text tokens**: `lcv2_mood_id → str \| None`, comparison on text, no int coercion, case preserved (path arguments are case-sensitive); the document's own tokens (`ID1`, `favoriteMoods [ID1,ID12,…]`) are the evidence and no statement makes them integers; `setmoodid` proves ids are not durable identities | [D §LCV2 4088-4089, 4104-4106, 4125-4129, 4159-4161, 4198-4201, 4208-4210, 4216-4219; D absence; I LC-F.12-3] — vectors `ctl-lt-032…038` |
| **E-70** animation 6 | No page reference exists: both exports enumerate 0-5 and neither contains the word "awning", so 6 is **explicitly unsupported** → `cover_kind(6) is None`; the merged `6 → awning` and `3 → shutter` are another client's readings [X] and are retired; the control is never lost, only the class; the integration's "keep the legacy device class" instruction is for its own repository to withdraw | [D v17 §Jalousie 3694-3701, D v16 §Jalousie 3649-3656, D absence, X, I LC-F.12-2] — vectors `ctl-sh-016…018` |
| **E-71** irrigation without a spec | `docs/spec/controls/irrigation.md` written first, with vectors, frozen names, README family row and the implementing-lane question; `select` base is [I] behind one helper with **LC-F.12-1** (the id the integration planned as `LC-B.24-1`) | [D v17 §Irrigation 3626-3683 read end-to-end: states 3637-3658, commands 3660-3675; I LC-F.12-1] — vectors `ctl-ir-001…010` |
| **E-87** reads the session must own | `transport.md` §5.7 names `fetch_file`, `sys_info`, `https_status`, `token_rights`, `MINIMUM_SUPPORTED_FIRMWARE` and the `secured_command` mapping, with a gate item each; the time-zone half is a cross-lane note (§7) | [P; D for `httpsStatus` values and `camimage` (v17 §Intercom 3514-3515)] |
| **E-91** harness names + bootstrap order | `testing.md` §8.4 names table + `transport.md` §3.7 two-phase order, with "nothing before step 3" and `run()` preserving the single-call case | [P; §8.4 cites §5.1/§5.2/§4 rather than restating] |
| **E-92** CG-3 names, `lastid`, diff member, operations list | `structure.md` SR-7.6 fixes the four redaction names and the two always-redact consumers; SR-7.1 gains `lastid`; SR-8.3 names `last_modified_changed`; §5.7 + gate items carry the operations | [contract CG-3 ruling; D absence for `lastid`; P] |

Not done here, deliberately: the contract sentences (§2), any `src/` flip, and the
`controls/intercom.md` time-zone work (§7).

---

## 6. Public-API changes this spec implies (no contract item, but each needs a lane + CHANGELOG line)

| change | kind | owner |
|---|---|---|
| `lcv2_mood_id` `int \| None` → `str \| None`; `Mood.id: int` → `str`; `OFF_MOOD_IDS: frozenset[int]` → `frozenset[str]`; `ALL_ON_MOOD_ID: int` → `str` | **breaking** for typed consumers reading ids (the interface snapshot regenerates) | `controls-lighting` |
| `command_change_mood` / `command_learn` accept `int \| str` | widening, non-breaking | `controls-lighting` |
| `cover_kind` no longer yields `CoverKind.AWNING`, and 3 yields `None` | behaviour change; `CoverKind.AWNING` left without a producer — whether the member itself is removed is the owner's call | `controls-shading` |
| `LOXONE_ERROR_VALUE` removed from the public surface; `analog_value(object) -> object` becomes `-> float \| None` as the spec always declared | **breaking** (a public `Final` disappears) + behaviour (−1 stops being "no reading") | `controls-lighting` |
| `MINIMUM_SUPPORTED_FIRMWARE` value `(7, 0, 0)` → `(10, 2, 0)`: the merged constant is tagged `[O, fork CORE-30]` while `auth.md` §4.9 and SR-2.3 give the floor **10.2** with a [D] citation ("Tokens … Updated in 10.2") | behaviour change — devices between 7.0 and 10.2 flip from "supported" to "unsupported", which is the point of a floor | `structure` (its row owns `src/aioloxone/structure/*`); this package only records the contradiction, it writes no `src/` |
| `MINIMUM_SUPPORTED_FIRMWARE` exported publicly | already public in `aioloxone.structure`; nothing to do | — |
| `aioloxone.testing` harness names (§1.1) | new names, additive | `testing` |

Spec-only package ⇒ no `CHANGELOG.md` line from this branch; the rows above are
written by the lanes that implement them.

---

## 7. Cross-lane notes (observed, deliberately not edited)

1. **Intercom stream host vs the adopted cloud domain (`.cn`) — NOT touched.**
   `controls/intercom.md` §Stream URLs builds
   `https://{adoptedip}.{snr}.dyndns.loxonecloud.com:{port}` with the `.com`
   domain written into the template, while `transport.md` §2.6 adopts the
   `DataCenter` field of the CloudDNS reply and says it "replaces the cloud
   domain (`loxonecloud.com` → e.g. `loxonecloud.cn`) for every" later cloud
   request *and* for the TLS hostname rebuild (§2.6), and the same section
   builds `dyndns_hostname(ip, serial, cloud_domain)` with the adopted domain —
   "build exactly this hostname, `.cn` included" [D v16 p. 13 step 4a]. So a
   `.cn` project gets a `.com` stream host — the
   template should take the adopted domain, exactly as
   `dyndns_hostname(…, cloud_domain=…)` already does in the transport. Owner:
   `controls-shading` (its row owns `intercom.py`) or an owner patch. **This
   package edited neither `intercom.md` nor `transport.md`'s §2.6 for it** —
   recorded only.
2. E-87's **time-zone** half belongs to `controls/intercom.md`: the offset source
   is `globalStates.miniserverTime`, "the current date, time & UTC-offset of the
   Miniserver … updates only when the time is changed (e.g. shift to/from daylight
   saving time)" [D v17 p. 11 §globalStates 337-341]. Not a session concern, so no
   §5.7 member was invented for it.
3. `lastid`'s tag disagrees between `controls/access-security.md` ([X]) and
   `controls/README.md` §Credential-bearing fields ([O]). `structure.md` SR-7.1
   records the disagreement and keeps the row regardless; the controls lane settles
   the tag.
4. `controls/README.md` §Vectors names four vector files; `controls-irrigation.json`
   is the fifth (queue item Q3).
5. Anchor drift: `controls/lighting.md`'s states table and `inputs.md` cite line
   ranges 1-8 lines off the v17 text export this package re-read; the rows this
   package touched use the export's numbers, the untouched rows were left alone (the
   README's own rule: "§section names are the stable anchor, line numbers are a
   convenience"). A drift sweep belongs to the controls lanes, not here.
6. **LC-A.10-4 / `nfc_timestamp` seconds half needs a retag — NOT touched.**
   `controls/access-security.md` §NfcCodeTouch and `LIVE-CHECKS.md` LC-A.10-4
   both tag the mixed time bases `[D §NFC Code Touch 3855-3865]`, and the
   export supports only half of that: `historyDate` and `codeDate` are
   "unix timestamp in milliseconds" [D v17 §NFC Code Touch 3853-3858], while the
   history entry's `ts` is documented as "unix timestamp in utc" with **no unit
   at all** [D v17 §NFC Code Touch 3902-3903]. So "`ts` values are Unix seconds"
   is not a [D] fact: it is another client's field reading at best [X], and it
   belongs on LC-A.10-4's `[I]` list rather than its `[D]` line. The entry, its
   Result line and the family file were **left exactly as they are** — A.10/B.11
   own that retag, and this package's rules forbid editing that entry.
7. `docs/spec/controls/shading.md` §Jalousie's `mode` row and `irrigation.md` agree
   that a `ConfigMode, not documented` field is never decoded; if the shading lane
   ever models `availableModes` [D §Jalousie 3702-3703], that is a new [D] fact, not
   a relaxation of the fiction rule.

---

## 8. Verification

| check | command | result |
|---|---|---|
| citation lint (no reference-project citations in `docs/spec`) | `uv run --no-sync python scripts/provenance/citations.py docs/spec docs/contract.md --report-only` | `0 hit(s)`, exit 0 |
| every touched vector still parses | each file through `json.tool`/`json.loads` separately (never several files to one `json.tool` call) | all 20 vector files parse; `controls-lighting-inputs.json` 47 cases, `controls-shading-security-intercom.json` 40, `controls-irrigation.json` 10 |
| full hook suite | `uv run prek run --all-files` | all hooks passed (ruff, ruff-format, mypy strict, gitleaks, protected files, agent-file sync, provenance gate, fast pytest) |
| suite | `uv run pytest` | **1812 passed** — the branch adds no test and removes no behaviour (spec, vectors and live-check entries only), so the count equals the base's; `main` has since advanced to 1828 with WP-F.5's +16 tests, disjoint from this branch (REVIEW-F.12 nit 1) |
| write scope | `git diff --name-only $(git merge-base main HEAD)..HEAD` | 12 paths, all under `docs/spec/`, `docs/spec/vectors/` and `LIVE-CHECKS.md`, plus this report; no `src/`, no `tests/`, no queue file |
| contract untouched | `git diff main -- docs/contract.md` | empty |
| base drift | `git log --oneline $(git merge-base main HEAD)..main` | `main` advanced to `73a8774` (WP-F.5 CI/packaging, 19 files); **zero overlap** with this branch's files, so the merge is clean |
| `uv.lock` | every command ran under `UV_NO_SYNC=1` and `git checkout -- uv.lock` before each status/commit | `uv.lock` is not in any commit of this branch |
| provenance gate, blocking, lane-scoped (the form the reviewer measures) | `git ls-files -- <branch files> > .r3-targets && uv run scripts/provenance/run_gate.sh --blocking --targets-file .r3-targets` | exit 0 — **citations: ran, 0 hits**; **similarity: "skipped, flagged -"** because the target list holds no Python file. Stated plainly because the review template treats a skip as "judged nothing": this branch adds no code, so there is nothing for the token scan to judge, and the meaningful scan here is the citation lint, which ran |

Vectors were re-derived by reading the *Structure File* v17/v16 text exports by
line (never by running our own code): §Irrigation 3626-3683, §Jalousie 3684-3730,
v16 §Jalousie 3649-3656, §Gate 2830-2852, §LightControllerV2 4077-4235,
§InfoOnlyAnalog 2933-2947, §UpDownLeftRight analog 5849-5871, §globalStates
309-346, §Intercom 3505-3523; `CoverKind`/`lcv2_*`/`analog_value`/
`LOXONE_ERROR_VALUE` were read from `docs/provenance/interface/**` and the merged
modules read-only, to keep every `current` key honest.

## 9. How a reviewer falsifies this package

* **Mood ids**: revert lighting.md §Mood ids are text tokens and the seven new
  `ctl-lt-*` cases stop matching the shipped int decode
  (`lcv2_mood_id("ID1") is None`, `parse_mood_list` empties) — `ctl-lt-032` and
  `ctl-lt-036` are the two that fail first.
* **Animation 6**: shading.md §The animation values… plus `ctl-sh-017`/`018`
  contradict the merged table (`6 → awning`, `3 → shutter`); the falsifier is the
  whole-document search for "awning" in both exports, which returns nothing.
* **Analog −1**: `ctl-in-004`/`005` fail against the merged `analog_value`
  (it maps −1.0 to None), which is exactly what their `current` keys say.
* **Irrigation**: `ctl-ir-006…009` disagree with a 0-based `select` reading; the
  contradiction is inside the document (0 = "Deactivate all" vs 0 = "Zone 1") and
  is why LC-F.12-1 exists instead of a guess.
* **Gate discipline**: `git diff main -- docs/contract.md` is empty; every contract
  sentence lives in §2 of this report, and each spec section carries its
  "contract pending gate item CG-F12-<n>" line.
