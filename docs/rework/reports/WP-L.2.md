# WP-L.2 — report: library follow-ups from the integration's reviews

| | |
|---|---|
| Package | WP-L.2 — three follow-ups collected from WP-L.1, WP-B.29 and WP-B.26, plus release preparation (no bump, no tag) |
| Branch | `wp/L.2-followups`, off library `main` at `a6c021f` |
| Worktree | `~/github/wt/L.2/aioloxone` |
| Written | `src/aioloxone/transport/reads.py`, `src/aioloxone/transport/session.py`, `src/aioloxone/contract.py`, `src/aioloxone/redaction.py`, `tests/transport/test_reads.py`, `tests/transport/test_session.py`, `tests/test_contract.py`, `tests/test_redaction.py`, `CHANGELOG.md`, this report |
| Not written | `docs/spec/`, `docs/contract.md`, `docs/provenance/interface/**` (protected), `schema/contract-v1.json` (it does not name `Target` at all), any device on the network |
| Evidence | transport §5.7/§6.4, `controls/system.md` §1, owner ruling of 2026-11-10 (`docs/spec/contract-pending.md`), `structure.md` SR-7.5, `docs/contract.md` §Target/§Serialisation |
| Coverage | per-module gate passes: *check_coverage: OK - all 61 modules are above 95.00 %* |

Commits, oldest first:

| commit | subject |
|---|---|
| `95fd39c` | transport: cap sys_info while reading with the shared bounded reader |
| `ecae51f` | contract,transport: fill Target.serial from the probe's snr |
| `15332f9` | redaction: mark project-chosen names on per-type control subclasses |
| `86b8b14` | docs: CHANGELOG entries for the WP-L.2 follow-ups |
| *(this commit)* | docs(rework): report WP-L.2 |

---

## 1. Item 1 — `sys_info` reads the whole body before the cap applies (WP-B.29)

**Fix.** `_sys_info` no longer goes through the unbounded `_get`; it rides the
same `_bounded_get` that `fetch_file` already uses — Content-Length checked
first, then a bounded streaming accumulation (`iter_chunked`, bound checked
after every piece). The reader was reused, not copied: `_bounded_get` gained
one extra return value, the reply's charset (declared charset, else UTF-8 —
the fallback of the decode path it replaces, so the BOM still passes through
untouched), and `_get` now serves only the plain `getkey` GET, the one read
this package does not bound (no spec limit exists for it and none is
invented). The §9.1 log line for a failed `sys_info` now carries the real
byte count instead of `0`.

**Which limit applies — `MAX_SYS_INFO_BYTES`, not `MAX_FETCH_BYTES`.**
transport §5.7's `sys_info` row: *"the session hands out the **text** and
never a parsed object, because the parse, the BOM rule and the size cap
belong to `controls/system.md` (`parse_sys_info`, `MAX_SYS_INFO_BYTES`)"* —
so the cap's value is `controls/system.md` §1's: *"refuse anything above
**1 MiB** before the parser sees it [S, memory policy]"*. `MAX_FETCH_BYTES`
(8 MiB) stays the file family's bound — its own §5.7 row: *"One bounded
read: `MAX_FETCH_BYTES` = **8 MiB** … refused **before** the parser sees it
… as a protocol error with reason `oversize-body` [P]"*. The transport
imports the constant (`controls/system.md` §1's value lives in
`aioloxone.controls.system`); it is written once. `parse_sys_info` keeps its
own check — the cap now protects both sides: the transport never holds an
oversize reply, and the parser still refuses one handed to it directly.

Enforcement moved into the read; the cap's *ownership* did not move — the
value and rule stay in `controls/system.md`. `docs/contract.md` §Operations
still says the size cap "belong[s] to the structure/control layer, not here"
(unchanged reading: the rule is that layer's, the §5.7 row cites it);
the one-sentence clarification is an owner edit, see §5.

**Non-vacuity (pre-fix, foreground run of the three new tests):**

```
FAILED tests/transport/test_reads.py::test_an_oversize_sys_info_is_refused_before_the_body_is_read[with-length] - TypeError: sys_info() got an unexpected keyword argument 'max_bytes'
FAILED tests/transport/test_reads.py::test_an_oversize_sys_info_is_refused_before_the_body_is_read[without-length] - TypeError: sys_info() got an unexpected keyword argument 'max_bytes'
FAILED tests/transport/test_reads.py::test_sys_info_default_bound_is_the_diagnostics_cap - aioloxone.errors.LoxoneTimeoutError: the Miniserver did not answer the device read in time
3 failed, 44 deselected in 13.41s
```

The third line is the defect itself: with a lying `Content-Length` and no
body, the unbounded read *waits for the whole declared body* and surfaces a
timeout — proof the old path read the whole reply before any limit could
apply. Post-fix the same three pass, refusing with `reason="oversize-body"`:
`test_an_oversize_sys_info_is_refused_before_the_body_is_read`
[with-length, without-length] and
`test_sys_info_default_bound_is_the_diagnostics_cap` (the default bound is
`MAX_SYS_INFO_BYTES`: 1 MiB + 1 refused, exactly 1 MiB arrives — the bound
is `>` not `>=`).

## 2. Item 2 — `Target.serial` is always `None` (WP-L.1 review)

**The spec does not leave this open.** Where the serial comes from is the
owner ruling of 2026-11-10 (`docs/spec/contract-pending.md`, WP-A.6 review):

> **`Target.serial` is `str | None`** (amends CG-G10-13; v1 is unreleased, so
> this is a correction, not a MAJOR). The Miniserver serial is hex/MAC text
> (the probe's `snr`), forwarded verbatim into URLs; an `int` cannot hold it.
> **The transport fills it from the probe.** The contract module,
> `schema/contract-v1.json` and the interface snapshot change together in the
> owner's snapshot update.

So the source is **the §2.7 API-key probe's `snr`**, not `msInfo.serialNr`
and not anything post-login — the transport's only version and capability
source before the socket opens (§2.7), already the one reader of the serial
for dialling (§2.6: `tls_dial_target` takes `serial or probe.serial`). No
source was invented.

**Fix.** `Target.serial: str | None` carrying the probe's `snr` verbatim,
and `_http_phase` passes `serial=probe.serial` instead of `None`. The
redaction of the record is untouched — every member, `serial` included, is
still marked, so `redacted_payload` shows `[redacted]`.

**The protected-snapshot question.** The ruling defers the snapshot
regeneration to the owner (files under `docs/provenance/interface/` are
owner-only). The repository already has the mechanism for exactly this:
`tests/test_contract.py::AUTHORED_ANNOTATION_DELTA` pins, *by name and
ruling*, every public annotation that legitimately differs from the
committed snapshot ("a lane never regenerates the snapshot (CG-G10-12)"), in
both directions — an unruled new difference fails, and a ruled delta that
the regenerated snapshot no longer needs fails too. `contract.Target.serial`
is pinned there with the 2026-11-10 ruling as its text; when the owner
regenerates the snapshot the test names the entry to delete.
`test_the_ruled_widening_is_what_the_snapshot_still_lacks` asserts the
Awaitable shape; that pair of assertions is now scoped to entries whose
ruling is CG-1's — the `path in live` pinning still covers every entry, in
both tests, so nothing hollows out. `schema/contract-v1.json` names no
`Target`, so it needs nothing now (see the owner question in §5).

The existing assertion `assert client.target.serial is None`
(`test_the_session_reports_its_probe`) pinned the defect this item removes;
it now asserts `== fake.config.serial`. No other test was loosened.

**Non-vacuity (pre-fix, foreground):**

```
E   AssertionError: assert None == '001122334455'
    +  where Target(host='127.0.0.1', port=51789, serial=None, cloud_domain=None) = <aioloxone.transport.session.MiniserverClient object>.target
1 failed, 47 deselected in 0.29s
```

(`tests/transport/test_session.py::test_the_session_reports_its_probe`; the
serial `001122334455` is the shipped synthetic `FAKE_SERIAL`, never a real
one.)

## 3. Item 3 — `redacted_payload` keeps `control.name` (WP-B.26)

**The rules.** SR-7.5 (`structure.md`): personal fields of the structure
file are *"…every project-chosen name (rooms, categories, controls,
operating-mode names)"* and *"This list *is* the mark list — one set, pinned
… by vector `SI-31`"*. `docs/contract.md` §Serialisation: `PERSONAL_FIELDS`
*"is the set of structure.md SR-7.5, in one place: … every project-chosen
name (rooms, categories, controls, operating-mode names)"*.

**Diagnosis.** `PERSONAL_FIELDS` already carries `control.name` and
`room.name` — the set was right, the owner resolution was not.
`_convert_dataclass` asks `redaction.owner_of(node)`, which used the *leaf*
class name; every registered per-type control is a subclass of `Control`
(`IRoomControllerV2`, `LightControllerV2`, …), so a real control resolved to
`iroom_controller_v2`, matched no group, and its `name` — user-chosen,
owner-private — reached the diagnostics payload unmarked. The generic
`Control` and the nested `Room`/`Category` objects resolved correctly, which
is why the leak survived its tests.

**Fix.** `owner_of` falls back to the nearest base class whose snake_case
name is a registered owner (MRO order), the same whole-hierarchy match
`structure/model.py::_serialisable_field` already uses for the
never-serialised `raw`/`details` blocks. A class with no owner base keeps
today's behaviour (leaf name; `my_jwtdata` still resolves to `my_jwtdata`).
No field was added to any set, no second set exists (T-45 unchanged), shapes
and field names are unchanged, and uuids, type strings, booleans and
numbers — everything the integration's diagnostics need — pass through
untouched.

**Non-vacuity (pre-fix, foreground):**

```
>       assert owner_of(typed) == "control"  # the per-type class resolves to its base's owner
E       AssertionError: assert 'iroom_controller_v2' == 'control'
tests/test_redaction.py:365: AssertionError
1 failed, 32 deselected in 0.19s
```

(`tests/test_redaction.py::test_project_chosen_names_never_survive_a_shareable_payload`
— new; it redacts both a typed `IRoomControllerV2` and the generic `Control`,
nested and bare, and asserts the control name, room name and category name
never appear in the JSON while `uuid`, `type`, `is_secured` and
`restrictions` do.)

## 4. Item 4 — release preparation, nothing released

CHANGELOG `## Unreleased`: the WP-L.1 `### Added` bullet now states the
1 MiB read bound next to the 8 MiB one; `### Changed` carries
`Target.serial` as probe text; `### Fixed` carries the name-redaction leak
and the `sys_info` read bound. No version bump, no tag, nothing published
(hard rule; the release skill's steps 3–6 are the human's).

What a release would need, from the release skill (`.agents/skills/release/SKILL.md`):

* **Version bump location:** `pyproject.toml` `[project] version` (currently
  `0.0.1`), then `uv lock` to refresh `uv.lock`; one commit `release: <version>`.
  The diff against 0.0.1 is additive-with-one-correction, i.e. a MINOR
  (`0.1.0`) — the owner's call, contract v1 and the package are both
  unreleased.
* **CHANGELOG:** rename `## Unreleased` to `## <version> - <YYYY-MM-DD>` and
  add a fresh empty `## Unreleased` above it.
* **Tag name:** `v<version>` (e.g. `v0.1.0`), created and signed by the human
  on the release commit; pre-releases `MAJOR.MINOR.PATCH-beta.N`, PEP 440
  `1.2.0b1` in `pyproject.toml`.
* **Then:** a full GitHub release (not just the tag) with the CHANGELOG
  section as notes; the release workflow builds sdist + wheel and publishes
  to PyPI via trusted publishing (OIDC, `pypi` environment). `uv run prek
  run --all-files` and `uv run pytest` green on the release commit (§6 today).

## 5. Owner questions

1. **Snapshot/schema catch-up for `Target.serial` (from item 2).** The code
   now implements the 2026-11-10 ruling and the drift is pinned in
   `AUTHORED_ANNOTATION_DELTA` with the id `contract.Target.serial`. When the
   owner regenerates `docs/provenance/interface/aioloxone/contract.pyi`
   (`serial: str | None`), that test will say the delta is no longer needed —
   delete the entry then. `schema/contract-v1.json` currently describes no
   `Target` at all, so nothing was changed there: does the owner want
   `Target` added to the schema (and the `serial` type pinned with it)?
2. **`docs/contract.md` still spells `Target.serial` as `int | None`**
   (§Target, inside the CG-G10-13 block) and its §Operations `sys_info` row
   still reads "size cap … belong[s] to the structure/control layer, not
   here". Both sentences predate this WP and the contract file is
   owner-editable only; the first needs the same owner snapshot update as
   question 1, the second is fine as it stands (the cap's *rule and value*
   are `controls/system.md`'s; the §5.7 row cites them and this WP moved only
   the *enforcement point*) — flagged so the owner rules, not so the owner
   must act.
3. Nothing stopped this package; the spec left no source open (item 2's
   source is the owner ruling quoted above).

## 6. Commands, final tree, foreground

| command | last line |
|---|---|
| `uv run --frozen pytest -q` | `3807 passed in 407.27s (0:06:47)` |
| `uv run --frozen ruff check .` | `All checks passed!` |
| `uv run --frozen ruff format --check .` | `182 files already formatted` |
| `uv run --frozen mypy` | `Success: no issues found in 181 source files` |
| `uv run --frozen python scripts/check_coverage.py` | `check_coverage: OK - all 61 modules are above 95.00 %.` |
| `uv run --frozen prek run --all-files` | every hook `Passed` (last: `pytest (fast subset, no network) ... Passed`) |

Environmental note: one earlier full-suite run (`-x`) stopped after a single
unnamed failure that no later run reproduced — two further full runs
(3807 passed), the fast subset (3803), the slow subset (4) and every
per-commit hook run are green. The repository documents timing flakes of
this shape (`docs/rework/reports/WP-A.15.md`, ~1 in 10 on
counter-waiting session tests before its fix).

## 7. Notes for the integration (`ha-loxone-miniserver`)

* `Target.serial` is now `str | None` with the probe's `snr` verbatim: use
  it directly as the `serial` in device info and hostname building — never
  `int()` it, and expect text like `001122334455`, not a number.
  `session.target.serial` is filled after a resolved pass; it is still
  personal data (never log it; `redacted_payload` marks it).
* `client.sys_info()` can now raise `LoxoneProtocolError` with
  `reason="oversize-body"` — quickly when the declared `Content-Length` is
  itself over the cap; a declared length *under* the cap with a body that
  never arrives still ends as `LoxoneTimeoutError` at the request timeout,
  bounded but not refused. Its `str | None` device-error
  mapping table gains that reason word; nothing else about the return value
  changed.
* A bare per-type control passed to `redacted_payload` on its own now shows
  `[redacted]` for its `name` (before, only the whole-structure path — the one
  the integration's diagnostics use — marked control names; that path is
  unchanged, so the integration's own exports look the same). The integration
  must not depend on control names surviving redaction — SR-7.5 says they
  never may.
* No API removals; the module-level `aioloxone.transport.reads.sys_info`
  gained a keyword `max_bytes: int | None = None` (`None` resolves to
  `MAX_SYS_INFO_BYTES` on use — review F5); the session method `sys_info()`
  signature is unchanged.

---

# Review round 2 (fixes for `L.2-review.md`, MERGE-WITH-FIXES)

Seven fixes, one commit each, on top of round 1's `5de30ae`. Each was made
non-vacuous by reintroducing the defect in the foreground first; the real
failing line is pasted below every item. `docs/contract.md` and `docs/spec/`
are owner-only and were not touched — F8 is proposed text, nothing more.

|F|Commit|What|
|---|---|---|
|F1|`37b96b4`|`transport: fall back to UTF-8 for an unknown declared reply charset|
|F2|`b395ce7`|`tests: pin the oversize refusal to arrive before EOF or timeout|
|F3|`1daffeb`|`transport: read only a bounded head of a non-200 body|
|F4|`fd3ca67`|`contract: keep the serial out of Target's repr|
|F5|`6f860fb`|`transport: read MAX_SYS_INFO_BYTES lazily, not at import|
|F6|`d2af656`|`tests: pin the ruled Target.serial delta to its two shapes|
|F7|`21b64e8`|`docs: state what the redaction fix really covered and what the cap refuses|

## R2.1 — F1: unknown declared charset must not escape as `LookupError`

`_bounded_get` now resolves the declared name once through
`_reply_charset` → `codecs.lookup(declared).name`, falling back to
`_DEFAULT_REPLY_CHARSET` (`utf-8`) on `LookupError`/`ValueError` — what
main effectively did via aiohttp's `get_encoding`. No non-`LoxoneError`
can leave the read (contract §Errors). Tests: a reply with
`Content-Type: text/xml; charset=bogus-xyz` comes back decoded, and a
declared `iso-8859-1` body still decodes with its charset.

Non-vacuity (before the fix):

```
FAILED tests/transport/test_reads.py::test_an_unknown_declared_charset_falls_back_to_utf8 - LookupError: unknown encoding: bogus-xyz
```

## R2.2 — F2: the no-length refusal is pinned to arrive before EOF

The `without-length` case of the sys_info oversize test and
`test_a_chunked_oversize_body_trickling_in_is_refused` now serve a
chunked stream that never sends EOF and assert the refusal arrives under
1 s inside a 5 s `request_timeout`. A reader that checked only after the
full read waits out the timeout.

Non-vacuity (mutation M2: size check moved after the read loop, then
restored; `git diff` of `reads.py` verified empty before committing):

```
FAILED tests/transport/test_reads.py::test_an_oversize_sys_info_is_refused_before_the_body_is_read[without-length] - aioloxone.errors.LoxoneTimeoutError: the Miniserver did not answer the device read in time
FAILED tests/transport/test_reads.py::test_a_chunked_oversize_body_trickling_in_is_refused - aioloxone.errors.LoxoneTimeoutError: the Miniserver did not answer the device read in time
```

## R2.3 — F3: a non-200 body is read only as `_ERROR_BODY_PREFIX`

The §3.6 branch of `_bounded_get` reads at most 64 KiB of the error body
(`response.content.read`) and decodes it with the same charset rule as a
200, just enough for `recognise_html_error`. A 500 whose body streams on
and on answers with `LoxoneConnectionError(code=500)` in milliseconds.

Non-vacuity (before the fix, an endless 64 KiB-piece 500 body):

```
FAILED tests/transport/test_reads.py::test_a_non_200_body_is_read_only_as_a_bounded_prefix - AssertionError: assert None == 500
 +  where None = LoxoneTimeoutError('the Miniserver did not answer the device read in time').code
```

## R2.4 — F4: `Target`'s repr hides the serial

`serial` is `field(default=None, repr=False)`, the `ApiKeyInfo`
precedent; the docstring says why. `host` stays visible — it is the
record's reason to exist and `ApiKeyInfo` keeps comparable context.

Non-vacuity (before the fix):

```
>       assert "001122334455" not in repr(target)
E       assert '001122334455' not in "Target(host...c.loxcloud')"
E         '001122334455' is contained here:
E           , serial='001122334455', cloud_domain='abc.loxcloud')
```

## R2.5 — F5: the transport imports the cap lazily

`reads.py` no longer imports `aioloxone.controls.system` at module level;
`sys_info`'s keyword became `max_bytes: int | None = None` and
`_default_sys_info_bound()` imports the constant on first default read.
A new subprocess test counts `aioloxone.controls` modules after
`import aioloxone.transport.session` in a fresh interpreter and requires
zero. **Owner question (unchanged from review Q4): the constant's final
home.** Option (b) — one home below both layers, re-exported from
`controls.system` — touches `transport.md` §6.4's tunables list, so it is
a spec edit, not a lane change; this fix is the review's option (a).

Non-vacuity (before the fix):

```
FAILED tests/transport/test_reads.py::test_importing_the_transport_loads_no_controls_registry - AssertionError: assert '13' == '0'
```

## R2.6 — F6: the `Target.serial` delta entry asserts its shapes

`test_the_ruled_widening_is_what_the_snapshot_still_lacks` gained an
`elif path == "contract.Target.serial":` branch asserting
`live_text == "str | None"` and `snapshot_text == "int | None"`.

Non-vacuity, both halves: with the live annotation drifted to
`serial: bytes | None`, round 1's test still passed (presence-only —
`1 passed`), which is the gap; the new branch fails the same drift:

```
E               AssertionError: assert 'bytes | None' == 'str | None'
tests/test_contract.py:1035: AssertionError
```

The drift was reverted; both files verified unchanged against their
committed state before the round-2 commits.

## R2.7 — F7: wording

CHANGELOG and report §7 now say: the leak was a bare per-type control
passed to `redacted_payload` on its own (the whole-structure path already
marked names), and the immediate refusal holds when the declared
`Content-Length` is over the cap (a declared length under the cap with a
body that never arrives still ends as the bounded `LoxoneTimeoutError`).
The CHANGELOG's sys_info entry also gained the F1/F3 facts.

## R2.8 — F8: proposed owner edits (not applied; owner-only files)

`docs/contract.md` line 136 — from

    serial: int | None

to

    serial: str | None   # the API-key probe's snr, verbatim; never in the repr

`docs/contract.md` lines 45-47, the `sys_info()` row — from "parsing,
size cap and BOM handling belong to the structure/control layer, not
here" to:

> `sys_info()` — the raw `/jdev/sys/info` text [O R4 §2.12]; the cap's
> value and rule are `controls/system.md`'s (`MAX_SYS_INFO_BYTES`,
> 1 MiB); the session enforces it **while reading** (declared length
> first, then the accumulating body) and refuses a larger reply as
> `LoxoneProtocolError(reason="oversize-body")`; a non-200 answer's body
> is read only as a bounded head. Parsing and BOM handling stay in the
> structure/control layer, and nothing in the library polls it.

`docs/spec/transport.md` §5.7, the `sys_info` row — the same sentence
"the parse, the BOM rule and the size cap belong to
`controls/system.md`" needs the same split: the **value and rule** stay
in `controls/system.md`; the **enforcement while reading** moves to this
row (same wording as above). §6.4's tunables list is unaffected unless
the owner takes F5 option (b), which would move the constant's home and
must keep `controls/system.md`'s public name.

## R2.9 — Commands, final tree, foreground

|Command|Last line|
|---|---|
|`uv run --frozen pytest -q -p no:cacheprovider`|`3812 passed in 403.28s (0:06:43)`|
|`uv run --frozen ruff check .`|`All checks passed!`|
|`uv run --frozen ruff format --check .`|`182 files already formatted`|
|`uv run --frozen mypy`|`Success: no issues found in 181 source files`|
|`uv run --frozen python scripts/check_coverage.py`|`check_coverage: OK - all 61 modules are above 95.00 %.`|
|`uv run --frozen prek run --all-files`|every hook `Passed` (last: `pytest (fast subset, no network) ... Passed`)|
