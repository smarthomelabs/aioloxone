# WP-L.10 — anonymiser imports, pytest-asyncio fixture scope

Lightweight work package, branch `wp/L.10-anonymise-imports` from `main`
`df2bc7d`. Source of both items: `~/github/wt/P.0/reports/aioloxone-review.md`,
findings **m30** and **m12**.

Protected paths were not touched: `session.py`, `transport/`, `contract.py`,
`redaction.py`, `scripts/guard/**`, `scripts/provenance/**`, `uv.lock` are
unchanged; `pyproject.toml` (owner-only) is changed only as a patch under
`docs/provenance/proposed-patches/`, never applied. Every `uv` command ran with
`--frozen`.

## Item m30 — importing `aioloxone.anonymise` loaded the fake Miniserver

**What the review saw.** `src/aioloxone/anonymise.py` imported six encoders
from `aioloxone.testing.encoding`. Importing that submodule runs the
`aioloxone.testing` package `__init__` first, which imports
`aioloxone.testing.corpus`, `.replay`, `.server` (the whole aiohttp fake) and
`.structures` (the synthetic device). Measured before the fix:

```
$ uv run --frozen python -c "import sys, aioloxone.anonymise; print([m for m in sys.modules if m.startswith('aioloxone')])"
['aioloxone.redaction', 'aioloxone.contract', ..., 'aioloxone.testing.corpus', 'aioloxone.testing.replay',
 'aioloxone.testing.encoding', 'aioloxone.testing.structures', 'aioloxone.testing.server',
 'aioloxone.testing', 'aioloxone.anonymise']
```

A byte-in/byte-out tool loaded an HTTP test server it never calls.

**What changed (commit `1beb1c4` `protocol: move the table encoders out of the test kit`).**

| file | change |
|---|---|
| `src/aioloxone/protocol/encoding.py` | new home of `encode_header`, `encode_value_table`, `encode_text_table`, `encode_daytimer_table`, `encode_weather_table`, `uuid_to_bytes_le`, moved with `git mv` from the kit; bodies, layouts and docstrings carried over, module docstring now states the three callers (fake, anonymiser, tests) and protocol §10.3 |
| `src/aioloxone/testing/encoding.py` | now a re-export module binding the same six objects from the protocol module (`from aioloxone.protocol.encoding import …`), same `__all__`, same signatures, no wrappers — `aioloxone.testing.encoding.encode_header is aioloxone.protocol.encoding.encode_header` |
| `src/aioloxone/anonymise.py` | import line points at `aioloxone.protocol.encoding`; nothing else changed |
| `src/aioloxone/testing/server.py` | the fake imports the encoders from `aioloxone.protocol.encoding` directly (no second hop) |
| `src/aioloxone/testing/structures.py` | one docstring reference updated to the new path |

Behaviour is identical by construction: the kit's names bind the same
function objects, so every existing `from aioloxone.testing.encoding import …`
in `tests/` keeps working and the vectors still pin the encoders. The subset
this paragraph originally called "350 tests" is 758 tests by collection
(`tests/testing` plus `tests/test_anonymise*.py`); the final full-suite run and
its pasted output are in the L.10d section. After the fix:

```
$ uv run --frozen python -c "import sys, aioloxone.anonymise; print([m for m in sys.modules if m.startswith('aioloxone.testing')])"
[]
```

**Test.** `tests/test_import_weight.py::test_the_anonymiser_never_imports_the_test_kit`
and `::test_the_protocol_encoders_never_import_the_test_kit`. Each runs a
fresh interpreter (`python -E -s -c`) and reads `sys.modules` there, because an
in-process check would see whatever an earlier test imported.

**Non-vacuous.** Reverting `anonymise.py`'s import to
`from aioloxone.testing.encoding import (…)` and running the new module gives:

```
E   AssertionError: importing aioloxone.anonymise loaded the test kit:
E     ['aioloxone.testing', 'aioloxone.testing.corpus', 'aioloxone.testing.encoding',
E      'aioloxone.testing.replay', 'aioloxone.testing.server', 'aioloxone.testing.structures']
FAILED tests/test_import_weight.py::test_the_anonymiser_never_imports_the_test_kit
```

Restored; the module passes (2 passed).

Within m30 the review also names two other `testing/server.py` points
(blocking corpus reads inside an async factory, `1920`–`1933`; a caller's
`msInfo.serialNr` overwritten, `474`–`478`, today `server.py:511`–`522` where
`_served_structure` sets `info["serialNr"] = self.serial`). Those are outside this
lightweight package's brief (the brief lists m30 as the import move only)
and are left for their own package.

## Item m12 — `asyncio_default_fixture_loop_scope` unset (owner patch 53)

**What the review saw.** `pyproject.toml:180` (`[tool.pytest.ini_options]`,
`asyncio_mode = "auto"`) and every pytest run:

```
.venv/lib/python3.14/site-packages/pytest_asyncio/plugin.py:300: PytestDeprecationWarning:
  The configuration option "asyncio_default_fixture_loop_scope" is unset.
```

`pyproject.toml` is owner-only (`scripts/guard/protected-paths.txt`), so this
package cannot change it.

**Delivered.** `docs/provenance/proposed-patches/53-l10-pytest-asyncio-fixture-scope.patch`

| field | value |
|---|---|
| patch | `53-l10-pytest-asyncio-fixture-scope.patch` |
| sha256 | `d32eae3a104cc09f9c5089fd1eef1ea2608abf8af0b9cf527aac6f776403b897` |
| base | `main` `df2bc7d` (branch tip `1beb1c4` does not touch `pyproject.toml`, so it applies there too) |
| hunk | `@@ -180,6 +180,7 @@ exclude = ["^legacy/"]`, inserts `asyncio_default_fixture_loop_scope = "function"` after `asyncio_mode = "auto"` |
| apply order | alone; independent of every other proposed patch (no other open patch touches this section) |

**`git apply --check`: not run, by the guard.** The agent shell refuses any
`git apply` whose headers name `pyproject.toml`
(`guard_bash.sh` → `_policy.py` `patch_write_denied` / finding G-12), and a
patch kept outside the worktree is refused as well. I did not try to route
around it. What I ran instead is a byte comparison of the hunk's old side
(three context lines, no removed lines) against `pyproject.toml` lines
180–185 of the base commit, which is exactly the precondition
`git apply --check` tests for a single clean-range hunk with no removed
lines:

```
OK: the patch old side is pyproject.toml:180-185, context and removed lines
```

The owner should still run `git apply --check docs/provenance/proposed-patches/53-l10-pytest-asyncio-fixture-scope.patch`
before applying; if the section has moved, regenerate the hunk (the diff is
one inserted line).

**Until the owner applies it the warning stays** on every pytest run; nothing
in this branch silences it.

## CHANGELOG

`## Unreleased` → `### Changed`: one entry saying `aioloxone.anonymise` no
longer loads the test kit, that the six encoders moved to
`aioloxone.protocol.encoding`, and that `aioloxone.testing.encoding` keeps the
same names, signatures and behaviour.

## Gates

Run in this worktree (`wp/L.10-anonymise-imports`, tip `b3dd782`) on Python
3.14, every `uv` command with `--frozen`.

```
$ uv run --frozen pytest -q -p no:cacheprovider
...
TOTAL                                     12769     76   3266     65    99%
4256 passed in 453.32s (0:07:33)
```

4256 tests, 0 failed, 0 skipped, 0 xfailed. The earlier report's "350 tests"
covered `tests/testing` plus `tests/test_anonymise*.py`, which collect 758 tests
at this tip; the number above is the whole suite the brief names at that tip.
Later rounds added tests; the final run, with its revision and pasted output,
is in the L.10d section.

```
$ uv run --frozen python scripts/check_coverage.py
Coverage gate: every module must be above 95.00 %
 100.00 %  src/aioloxone/__init__.py  (statements 6, missing 0)
 100.00 %  src/aioloxone/protocol/encoding.py  (statements 49, missing 0)
 100.00 %  src/aioloxone/testing/_surface_probe.py  (statements 36, missing 0)
 100.00 %  src/aioloxone/testing/encoding.py  (statements 3, missing 0)
...
```
(exit 0; the full table is printed above the excerpt; every module is at or
above 95 %, most at 100 %.)

```
$ uv run --frozen mypy
Success: no issues found in 191 source files
```

```
$ uv run --frozen ruff check
All checks passed!
```

```
$ uv run --frozen prek run --all-files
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
(exit 0; every hook that had files ran and passed. The commit-time hook ran the
same list for each commit, plus `commit message trailers`.)

The `PytestDeprecationWarning: The configuration option
"asyncio_default_fixture_loop_scope" is unset` lines in that run are item m12
itself: they stay until the owner applies patch 53. With
`-o asyncio_default_fixture_loop_scope=function` on a collection run the
warning is absent, against `4256 tests collected` on that run (L.10c corrected
the count this line first carried, `4247`), which is the only difference the
setting makes here.


## What I did not do

- Did not apply patch 53 (owner act).
- Did not change `pyproject.toml` in any other way.
- Did not touch `session.py`, `transport/`, `contract.py`, `redaction.py`.
- Did not edit the other two m30 sub-findings (async corpus reads, serial
  overwrite); see above.
- Did not regenerate `docs/provenance/interface/` (owner-only). Two additions are
  outside the snapshot and want the owner's regeneration: the new
  `aioloxone.protocol.encoding` module (L.10's encoder move) and the module
  `src/aioloxone/testing/_surface_probe.py`, whose helpers
  `manifest(path=...)` and `surface(module)` were already present at `bb01631`
  (there is no `.pyi` stub).

## L.10b — fix round for the Codex review

Review: `~/github/wt/P.0/reports/L.10-review.md` (FIX FIRST) at `bbc0305`.
Branch tip after this round: `b3dd782`. Items 1–5, one commit per item.

### Item 1 — `kit.encoding` is bound again (the review's blocker)

`src/aioloxone/testing/server.py` on `main` did `from .encoding import …`,
which binds the submodule on the package, so `import aioloxone.testing as kit;
kit.encoding.encode_header` worked. The moved `server.py` imports
`aioloxone.protocol.encoding`, which binds nothing on the kit, so a fresh
interpreter got `AttributeError: module 'aioloxone.testing' has no attribute
'encoding'`. Commits `ed53ba1`, `dfb4a98` (the fix), `b3dd782` (the coverage
finish).

| file | change |
|---|---|
| `src/aioloxone/testing/__init__.py` | binds the compatibility module explicitly: `from . import encoding as _encoding` … `encoding = _encoding`, with the comment saying why; no `noqa` and no reliance on an unused-import rule |
| `src/aioloxone/testing/encoding.py` | docstring says the package's `__init__` imports it, so `kit.encoding` survives |
| `src/aioloxone/testing/_surface_probe.py` | ships the measurement: a bare `import aioloxone.testing` is run in a fresh interpreter and reported as one JSON document (`dirmods`, the manifest it read, and the surface: `__all__`, resolved names, `dirmods`, `kit.encoding`'s type and its `encode_header.__name__`) |
| `tests/fixtures/testing_surface.json` | the manifest recorded from `main` before the move: the 39 `__all__` names in declared order, the 44 public `dir()` names (`encoding` among them), `"encoding": "module"` and `"encode_header": "encode_header"` |
| `tests/test_import_weight.py` | drives the probe and compares the surface against the manifest |
| `CHANGELOG.md` | the `Changed` entry now names the kept import form |
| `tests/protocol/test_no_io_imports.py` | commit `6b215a2` (item 3 side): `protocol/encoding.py` stays inside the lane's rules — every import is stdlib, `__future__` or `aioloxone.protocol` |

Tests (all in `tests/test_import_weight.py`, each spawning `python -E -s`):

- `test_a_bare_kit_import_binds_the_encoding_submodule`
- `test_a_bare_kit_import_resolves_every_published_name`
- `test_the_kit_surface_is_what_main_exposed`
- `test_the_kit_still_binds_the_submodules_main_bound`
- plus the probe's own unit tests (manifest reading, `encoding_state`,
  `surface`, `report`, `main`, `__main__`) and the two import-weight tests.

How the subprocess sees the world (as of L.10c; this round first used a `.pth`
file in the working directory, which Python does not read there, so the child
imported the editable installation and a removed binding went unnoticed):
`-E -s` drops `PYTHON*` variables and the user site, the surface tests copy
`src/` and `tests/fixtures/` into a temporary root, and the child program
itself puts the copy's `src` first on `sys.path` before importing anything.
Removing a binding from the copy now fails the surface test
(`test_the_surface_test_bites_on_the_copied_tree`). That keeps the fresh-interpreter
property, keeps the repository's `conftest.py` out, and makes the gate measure
the shipped probe (100 %). The import-weight tests import one module and read
`sys.modules` in the child.

**Non-vacuous.** Removing the `from . import encoding as _encoding` /
`encoding = _encoding` pair from `src/aioloxone/testing/__init__.py`:

```
FAILED tests/test_import_weight.py::test_a_bare_kit_import_binds_the_encoding_submodule
FAILED tests/test_import_weight.py::test_the_kit_surface_is_what_main_exposed
FAILED tests/test_import_weight.py::test_the_kit_still_binds_the_submodules_main_bound
FAILED tests/test_import_weight.py::test_the_probe_measures_a_bound_encoding[aioloxone.testing]
FAILED tests/test_import_weight.py::test_the_probe_describes_a_surface
5 failed, 9 passed in 1.31s
```

Restored; 14 passed.

Also checked by hand against the branch as the review described it: the probe
reads `"encoding": "module"` and `"encode_header": "encode_header"` from the
fresh process.

### Item 2 — Gates filled in

The placeholder is replaced above with the five commands, their exit codes and
their pasted output, including the exact count `4256 passed`. The old "350
tests" sentence counted a subset; the whole suite was 4256 at that tip. The
final full-suite run is pasted in the L.10d section.

### Item 3 — docstring says which callers load the kit (commit `f9ee779`)

`src/aioloxone/protocol/encoding.py`: the module docstring no longer says
"either caller" (three were listed) and no longer claims the fake stays
kit-free — the fake *is* the kit, so importing it loads the package. It now
names the kit as the one caller that needs the test kit (through
`aioloxone.testing.encoding`) and the two that reach the protocol core directly
and load no part of `aioloxone.testing`: `aioloxone.anonymise` and this module.
`uuid_to_bytes_le`'s `Raises` no longer says "a kit caller". Commit `6b215a2`
adds the lane-level guard so the claim cannot rot:
`tests/protocol/test_no_io_imports.py::test_the_frame_encoders_import_only_the_standard_library_and_the_protocol`.

**Non-vacuous.** Adding `from aioloxone.testing.encoding import encode_header
as _kit_header` inside a function of `protocol/encoding.py`:

```
E   assert all(name == "aioloxone.protocol" or ... for name in outside), outside
FAILED tests/protocol/test_no_io_imports.py::test_the_frame_encoders_import_only_the_standard_library_and_the_protocol
```

Restored; the lane module passes (34 passed).

### Item 4 — patch 53's preamble (commit `fad4911`)

The preamble attributed a session-scoped loop to the plugin's default. With
the option unset, pytest-asyncio 1.4.1 (installed here) uses each async
fixture's own caching scope, so this suite's function-scoped fixtures already
run on the function loop. The preamble now states only what the setting does
(one scope for the defaulted fixtures, matching them) and what it does not
claim. The diff body is unchanged — one inserted line, same hunk — and its old
side still equals `pyproject.toml` lines 180–185 of `main` `df2bc7d`, checked
byte for byte.

| field | value after L.10b |
|---|---|
| sha256 | `84a1dbd8c2931ae27e990681b2de37fbed9f945b5e22534edcd752acc11bdff2` |
| base | `main` `df2bc7d` (unchanged; `pyproject.toml` is untouched on the branch) |
| hunk | unchanged, `@@ -180,6 +180,7 @@`, one inserted line |

The earlier sha256 in this report (`d32eae…`) is superseded.

### Item 5 — the conftest contamination is described in the test file

`tests/test_import_weight.py`'s module docstring now says, directly: the root
`conftest.py` loads `aioloxone.testing.pytest_plugin`, which imports
`aioloxone.testing` and with it `server`, `corpus` and the rest, before any
test runs, so an in-process check would read `conftest`'s import; each probe
runs in a fresh `-E -s` interpreter; `-E` ignores `PYTHON*` variables and `-s`
drops the user site, and neither is full isolation because the interpreter can
still run a system `sitecustomize` or a `.pth` file. The earlier `-E -s`
sentence claiming `sitecustomize` was excluded is gone. (File content only; it
ships in the item-1 commits.)

### Gates for L.10b

```
$ uv run --frozen pytest -q -p no:cacheprovider
4256 passed in 453.32s (0:07:33)
$ uv run --frozen python scripts/check_coverage.py
Coverage gate: every module must be above 95.00 %
$ uv run --frozen mypy
Success: no issues found in 191 source files
$ uv run --frozen ruff check
All checks passed!
$ uv run --frozen prek run --all-files
(exit 0, every hook Passed)
```

`git status` is clean at `b3dd782` plus this report commit.

### Branches for the reviewer

- `ed53ba1` is an incomplete earlier commit of item 1: its message carries a
  stray word ("diskkes") and a sentence quoting an `as _encoding` import that
  the commit did not contain yet (that import arrived in `b3dd782`).
  `dfb4a98` is the corrected replacement and is content-identical to
  `ed53ba1`; both stay in the branch because history is not rewritten
  (AGENTS.md: add commits only). A squash on merge removes them.
- The first commit's hook run exceeded the shell's 120 s timeout before the
  commit was made; the same command was then run with a 900 s limit and
  committed. No hook was skipped and no `--no-verify` was used.

## L.10d — owner ruling after the final review

The final review (`P.0/reports/L.10c-review.md`, FIX FIRST) found one test bug
and four text corrections. Owner ruling 2026-12-07: the orchestrator fixes all
five, then L.10 merges.

| Item | Fix |
| --- | --- |
| 1 `_imported_names` kept both package components for a level-2 import | the base drops one component per extra dot (Python's rule; beyond the top package raises); new cases: `test_relative_imports_resolve_by_pythons_rule` (4 forms), `test_the_encoder_guard_rejects_a_forbidden_stdlib_module`, `test_the_encoder_guard_rejects_the_test_kit_through_a_relative_import` |
| 2 the 4,260-test claim and the absent L.10c section | the claims now point here; the run below is the real one, with its revision; the `.pth` account says how the probe selects the copied tree now |
| 3 the `_surface_probe.pyi` stub | there is none: the helpers live in `_surface_probe.py`, present since `bb01631` |
| 4 encoder docstring | the actual import paths and the two standalone import checks |
| 5 import-weight docstring | the false failure of an in-process check and why only a fresh interpreter shows a bare import |

Gates, run by the orchestrator after the fix commit:

```
$ uv run --frozen pytest -q -p no:cacheprovider   # at 40dd922
4266 passed in 487.52s (0:08:07)
$ uv run --frozen pytest -q -p no:cacheprovider --no-cov tests/testing tests/test_anonymise*.py
758 passed in 84.24s (0:01:24)
$ uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 65 modules are above 95.00 %.
$ uv run --frozen mypy
Success: no issues found in 191 source files
$ uv run --frozen ruff check
All checks passed!
```
