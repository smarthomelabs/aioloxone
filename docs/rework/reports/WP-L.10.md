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
in `tests/` keeps working and the vectors still pin the encoders
(`tests/testing/test_encoding.py`, 350 tests over `tests/testing` +
`tests/test_anonymise*.py` pass). After the fix:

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

(to be pasted below from the runs of this session)

## What I did not do

- Did not apply patch 53 (owner act).
- Did not change `pyproject.toml` in any other way.
- Did not touch `session.py`, `transport/`, `contract.py`, `redaction.py`.
- Did not edit the other two m30 sub-findings (async corpus reads, serial
  overwrite); see above.
- Did not regenerate `docs/provenance/interface/` (owner-only) even though
  `aioloxone.testing.encoding`'s signatures still match its snapshot and the
  new protocol module is additive.
