# WP-L.8 — report: three fail-closed gaps the P.5e review left open

| | |
|---|---|
| Package | WP-L.8 — items 1–3 of `P.5e-review.md`: custom data types behind `@dataclass`, a declared but uncallable lean view, and published mapping keys |
| Branch | `wp/L.8-hostile-types`, cut from `main` at `9431b09` |
| Worktree | `~/github/wt/L.8/aioloxone` |
| Written | `src/aioloxone/contract.py`, `src/aioloxone/redaction.py` (module docstring only), `tests/test_redaction.py`, `docs/contract.md`, `CHANGELOG.md`, this report |
| Not written | `docs/spec/**`, `docs/provenance/**`, `scripts/**`, `pyproject.toml`, `tests/fixtures/recorded/**`, any device, anything outside this worktree |
| Evidence | `docs/contract.md` §Serialisation (the fail-closed paragraph and the threat model) and the review's three probes; no protocol statement is involved, so no [D]/[O]/[R] tag and no `LC-<n>` entry applies |
| Coverage | per-module gate passes: `check_coverage: OK - all 62 modules are above 95.00 %` (`contract.py` 99 %, `redaction.py` 100 %; the one uncovered line in `contract.py`, `_convert_dataclass`'s `has_registered_owner` guard at 1451, is unreachable by construction and predates this round) |

Commits, oldest first:

| commit | subject |
|---|---|
| `05b5d29` | contract: refuse dataclass data types, uncallable views and keys before publishing |
| this commit | docs: report the L.8 fix round |

One commit for the three items, not one per item: all three are the *same*
decision in the same walk — the shareable walk's type rule has to run before
the dataclass fallback and before a key is formatted — and a single commit
keeps the only state the full gate set ran on identical to the committed
state. The three regression tests are separate, so a bisect still names the
item.

---

## 1. What changed, item by item

### 1.1 A `@dataclass` does not make a data type publishable (review blocker 1)

`_refuse_custom_type` answered `is_dataclass(cls)` before it asked whether the
class is a built-in data base, so a dataclass subclass of `dict`, `list`,
`tuple` or `str` — and a dataclass implementing `Mapping` — fell through to
the built-in data paths and published its content in both shareable APIs.
The early return is gone; `issubclass(cls, _DATA_BASES) or
_declares_lean_view(cls)` now runs for a dataclass too. Plain dataclasses are
unaffected: the removed `return` and falling off the end of the function both
return `None`, so they still reach `_convert_owned_record`, which refuses them
with the same message as before. No library record subclasses a data base
(`contract._DATA_BASES` checked against `contract._library_records()` in this
session; the registry test pins the registry itself).

Tests:

- `tests/test_redaction.py::test_a_dataclass_of_a_custom_data_type_is_refused_before_its_data_is_read[_DataclassDict|_DataclassList|_DataclassTuple|_DataclassStr]`
- `tests/test_redaction.py::test_a_dataclass_mapping_inside_a_record_is_refused_before_its_getitem_runs`
  — the nested case the review asked for: a dataclass `Mapping` passed as
  `Snapshot.states`. The mapping counts its own `__getitem__`/`__iter__`
  reads and the test asserts the count stays `0`, so the refusal really
  happens before any data is read.

### 1.2 A declared but uncallable lean view is refused in both modes (review blocker 2)

`_own_lean_view` finds `to_jsonable` with `inspect.getattr_static` and never
runs a descriptor, which is right — but it then answered "no view" for a
property-backed `to_jsonable`, and the unredacted walk fell back to the
dataclass's declared fields and published exactly the values the view exists
to leave out. Redacted mode already refused the object. The lookup now
refuses a declared view it cannot call (`_refuse_foreign`, so the message and
the class-only wording are the ones the P.5e descriptor test already pins)
instead of reporting "no view". The descriptor is still never executed.

The changelog sentence this item restores ("An object whose `to_jsonable` is a
property is refused as outside the contract") and the corresponding sentence
in `docs/contract.md` §Serialisation ("in either mode") were already written
in P.5e; the code was narrower than both. No promise was added, one was made
true.

Test: `tests/test_redaction.py::test_a_declared_but_uncallable_view_is_refused_in_both_modes`
(three wrappers: direct, under a dict, inside a list) — a frozen dataclass
whose `to_jsonable` is a property that returns a shape-only callable. It
asserts refusal in both shareable APIs *and* in the default mode, that the
sentinel appears in neither the message nor its `args`, and that the property
appended nothing to the run log.

### 1.3 Published mapping keys take the exact-type check (review major 3)

A key is published like a value, but `_json_key` only rewrote an `int` and
let a `str` through untouched, and `_convert_mapping` passed a `str` key
along without asking at all. So a `str` subclass key travelled as itself, and
an `int`-valued enum key was formatted through the consumer's own
`__str__`/`__format__` — putting a private label in the key of an otherwise
marked payload, in an ordinary mapping, in `Snapshot.states`, in
`operating_modes` (whose values are marked whole) and in the raw
`mediaServer` section.

`_json_key` gained `redact=`; under `redact=True` a key whose type is not
exactly `str` or `int` is refused by class *before* it is formatted, which is
the same rule `_refuse_custom_type` applies to values. No library enum needs
an exemption: none of this library's published records keys a mapping by one
(`MessageCenterSummary.counts`, the only enum-keyed map, belongs to a record
with no registered owner, so it is refused whole either way — checked in this
session). The three call sites pass the flag, and `_mark_every_leaf` now
formats each key once, for both the raw-block test and the output. Exact `str`
and `int` keys behave exactly as before, in both modes.

Test: `tests/test_redaction.py::test_a_published_mapping_key_takes_the_exact_type_check`
— a `str` subclass and an `IntEnum` whose `__str__`/`__format__` return the
sentinel, each in a plain mapping, in a snapshot's states, under
`operating_modes` and in the raw media-personal section, through both
shareable APIs; the sentinel never reaches the message, and a module-level log
proves neither display hook was called. It also pins the unchanged side:
`{"a": 1, 2: [3], "b": {4: "x"}}` still redacts to
`{"a": 1, "2": [3], "b": {"4": "x"}}` with exact-`str` key types, and
`{"operating_modes": {3: …}}` still marks the value under the key `"3"`.

## 2. Non-vacuity evidence

Every probe was run in this session; each mutation was reverted and the file
compared with the fixed copy (`md5` identical).

1. **Base commit** (`9431b09`, before any edit) — the three new tests fail:

   ```text
   FAILED tests/test_redaction.py::test_a_dataclass_of_a_custom_data_type_is_refused_before_its_data_is_read[_DataclassDict] - Failed: DID NOT RAISE TypeError
   FAILED tests/test_redaction.py::test_a_dataclass_of_a_custom_data_type_is_refused_before_its_data_is_read[_DataclassList] - Failed: DID NOT RAISE TypeError
   FAILED tests/test_redaction.py::test_a_dataclass_of_a_custom_data_type_is_refused_before_its_data_is_read[_DataclassTuple] - Failed: DID NOT RAISE TypeError
   FAILED tests/test_redaction.py::test_a_dataclass_of_a_custom_data_type_is_refused_before_its_data_is_read[_DataclassStr] - Failed: DID NOT RAISE TypeError
   FAILED tests/test_redaction.py::test_a_dataclass_mapping_inside_a_record_is_refused_before_its_getitem_runs - Failed: DID NOT RAISE TypeError
   FAILED tests/test_redaction.py::test_a_declared_but_uncallable_view_is_refused_in_both_modes[<lambda>0] - Failed: DID NOT RAISE TypeError
   FAILED tests/test_redaction.py::test_a_declared_but_uncallable_view_is_refused_in_both_modes[<lambda>1] - Failed: DID NOT RAISE TypeError
   FAILED tests/test_redaction.py::test_a_declared_but_uncallable_view_is_refused_in_both_modes[<lambda>2] - Failed: DID NOT RAISE TypeError
   FAILED tests/test_redaction.py::test_a_published_mapping_key_takes_the_exact_type_check - Failed: DID NOT RAISE TypeError
   9 failed, 159 deselected in 3.49s
   ```

2. **Item 1 reverted** (`if is_dataclass(cls): return` put back in
   `_refuse_custom_type`) — `5 failed`, the five item-1 cases, each
   `Failed: DID NOT RAISE TypeError` (`tests/test_redaction.py:1130`).
3. **Item 2 reverted** (`if not inspect.isfunction(view): return None`
   restored in `_own_lean_view`) — `3 failed`, the three wrappers, at
   `tests/test_redaction.py:2019`.
4. **Item 3 reverted** (the three `_json_key` calls back to their
   `redact`-less form) — `1 failed`,
   `test_a_published_mapping_key_takes_the_exact_type_check`, at
   `tests/test_redaction.py:2078`.

`Non-vacuous: reverting the _refuse_custom_type early return fails
test_a_dataclass_of_a_custom_data_type_is_refused_before_its_data_is_read and
test_a_dataclass_mapping_inside_a_record_is_refused_before_its_getitem_runs;
reverting the _own_lean_view refusal fails
test_a_declared_but_uncallable_view_is_refused_in_both_modes; reverting the
_json_key exact-type check fails
test_a_published_mapping_key_takes_the_exact_type_check.`

## 3. Questions

None. The brief fixed the scope (items 1–3, `contract.py` and `redaction.py`
only) and the threat model in `docs/contract.md` already states the behaviour
each item restores, so nothing needed a ruling. The review's **Minor** finding
is left alone — see §5.

## 4. Commands and results (every one with `--frozen`)

| command | last line |
|---|---|
| `uv run --frozen pytest -q -p no:cacheprovider` | `3968 passed in 469.19s (0:07:49)` |
| `uv run --frozen python scripts/check_coverage.py` | `check_coverage: OK - all 62 modules are above 95.00 %.` |
| `uv run --frozen mypy` | `Success: no issues found in 182 source files` |
| `uv run --frozen ruff check` | `All checks passed!` |
| `uv run --frozen ruff format --check` | `183 files already formatted` |
| `uv run --frozen prek run --all-files` | every hook `Passed`, last line `pytest (fast subset, no network).............................Passed` |
| `PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh` | `scan similarity: ran, flagged 0`; `scan citations: ran, flagged 18` — none in a file this round touched (`tests/r3/**`, `tests/meta/test_guard_budget.py`, the guard tests that name what they hunt), and the gate is report-only until R.4 |

## 5. What I did not do

- The review's **Minor** finding — that the documented read-only-view
  exception accepts *any* `MappingProxyType`, including a consumer's proxy
  around a custom cached state map — is unchanged. Closing it means deciding
  whether the trust is in the exact type or in a representation only the
  library creates, which is an owner ruling on `docs/contract.md`
  §Serialisation, and it is outside the brief's three items.
- The three items do not change the behaviour of any of the library's own
  types: the registry test, the G4 allow-lists, the floor tests, the lean-view
  exclusions and the integration-shaped snapshot tests all pass unchanged, and
  no library record subclasses a data base or keys a published mapping by an
  enum (§1.1, §1.3).
- No `LIVE-CHECKS.md` entry and no new capture: nothing here is a claim about
  Miniserver behaviour, only about which Python values the library's own
  serialiser will publish.
