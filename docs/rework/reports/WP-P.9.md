# WP-P.9 — packaging and release hygiene before aioloxone 0.2.0

* Branch `wp/P.9-release-hygiene`, made from `main` at `137717d` (P.8, P.10,
  L.5g and the owner patches 11-14, 47, 48, 50-53). Nothing was rebased,
  amended, reset, stashed or pushed; every commit is additive on the last.
* Goal (brief): the core plan's row **P.9** (`~/github/wt/P.0/reports/core-plan.md`
  §5.1 line 257) and the §2.8 / §2.9 rows for findings **L-M19, L-M9, L-m9,
  A-m8, L-B2** (code part). **L-m12** was in the row's finding list and is
  already patch 53 (`asyncio_default_fixture_loop_scope`), merged with `137717d`.
* Clean room: `legacy/`, PyLoxone and loxone-mac were not opened. No network:
  every socket in the tests is the shipped `FakeMiniserver` or `FakeClient`.
  Every `uv` command carried `--frozen`; no `git stash`, no `--no-verify`, no
  `SKIP=`, no tag, no push.
* Owner patches that already covered part of this scope: **13** (the sdist
  contents gate, `scripts/check_package_contents.py` + both workflows),
  **14** (the release gates: `quality` job, `needs:`, SHA pins) and **53**
  (`asyncio_default_fixture_loop_scope`). §1 says per item what that left.

## 0. Commits

| Commit | Subject | What it settles |
|---|---|---|
| `5da33f6` | `testing: ship the fixtures opt-in and make the sdist's suite run` | items 1, 2 and 4's README/CHANGELOG half, plus the five patches delivered there |
| `36e228f` | `provenance: deliver the P.9 owner patches (57-62)` | patch 60, the CHANGELOG section |
| `7c96bfe` | `testing: prove the opt-in in pytest-asyncio's strict mode` | the second half of item 1's proof: the child run is strict-mode |
| this commit | `docs: report the P.9 packaging and release-hygiene run` | this report |

The head in the status line is `7c96bfe`, the last commit the gates in §8 ran
against; this report is the commit after it and its own message carries the same
gate list.

## 1. The scope, item by item

| # | Scope item (brief) | Status | Where |
|---|---|---|---|
| 1 | **L-M19** — remove the `pytest11` entry point; document `pytest_plugins`; `pytest_asyncio.fixture`; rename `client_session`; child-pytest test | **PATCH-PROPOSED** (the entry point, `pyproject.toml` + `conftest.py`) + **DONE-HERE** (the fixtures, tests, README, docs, CHANGELOG) | patches 57; §2 |
| 2 | **L-M9** — sdist contents, tests runnable from the extracted sdist, a CI job that builds, extracts, tests and runs `check_package_contents.py` | **DONE-BY-OWNER-PATCH** (13: the content gate in `ci.yaml`'s `build` job and in `release.yaml` before publishing) + **DONE-HERE** (the archive's suite runs; one slow test and 26 guarded tests) + **PATCH-PROPOSED** (61: `tests/r3` leaves the archive; 62: the CI `sdist` job) | §3 |
| 3 | **L-m9** — `release.yaml` needs green CI, every action in the publishing job pinned by full SHA, trusted publishing with the `pypi` environment | **DONE-BY-OWNER-PATCH** (14). Verified here, nothing left to change | §4 |
| 4 | **A-m8 / L-B2** — description, classifiers, README, version 0.2.0, CHANGELOG section | **DONE-HERE** (README, CHANGELOG `## Unreleased` entries) + **PATCH-PROPOSED** (58 metadata, 59 version, 60 the CHANGELOG section) | §5 |

Two things the brief does not list and that are *not* done here: the 0.1.0
sdist's yank decision (finding L-M10/L-M11, owner decision OS-4) and any
attestation claim — an attestation is visible on the PyPI file page after the
owner publishes, never before.

## 2. Item 1 — the fixture plugin stops installing itself (L-M19)

**What was wrong.** `[project.entry-points.pytest11]` made *installing*
`aioloxone` register `aioloxone.testing.pytest_plugin` in every pytest run on
the machine. Home Assistant core's suite is one of those runs, and the kit
shipped a fixture called `client_session` — the name a host suite's own harness
uses. A library does not get to join someone else's test run, and a test kit
does not get to shadow a host fixture.

**What changed, and where it lives.**

| Piece | Status | Detail |
|---|---|---|
| the `pytest11` entry point | patch **57** | the block goes; the comment says how a consumer opts in, and `addopts` loses `-p no:aioloxone` (it switched off an entry point that no longer exists) |
| the suite's own loading | patch **57** (comment only) + unchanged code | the root `conftest.py` already read `pytest_plugins = ["aioloxone.testing.pytest_plugin"]`; only its docstring changed |
| the fixtures | `5da33f6` | all four async fixtures are declared with `pytest_asyncio.fixture` |
| `client_session` → `miniserver_client_session` | `5da33f6` | renamed in the plugin, in the suite that uses it, in the spec (§7.1, §8.4, §8.6) and in the consumer page. **No alias**: 0.1.0 shipped no usable fixture and the old name is exactly the collision the rename removes — a deprecation alias would put `client_session` back into a host's namespace, which is the bug. `run_harness(client_session=…)` keeps its keyword: that is the harness API, not the fixture |
| docs | `5da33f6` | `README.md` gains a "Testing against a fake Miniserver" section with the opt-in; `docs/testing/fake-miniserver.md` (fixture table, the asyncio-mode paragraph, the "how this suite loads it" paragraph); `docs/spec/testing.md` §7.1, §7.2, §8.4's two rows and §8.6 |
| CHANGELOG | `5da33f6` | two `### Breaking changes (0.2.0)` entries, one `### Added (0.2.0)` entry |

**The tests** (`tests/testing/test_plugin.py`, `5da33f6` and `7c96bfe`):

* `test_the_release_declares_no_pytest11_entry_point` — reads the pyproject
  **with the pending patch applied** (patch 57 in a scratch directory, materialised
  from `HEAD`), so it holds on today's tree and after the owner applies it, and
  fails if a re-roll leaves the block in place or the tree reintroduces it.
* `test_the_suites_own_loading_is_a_consumers` — the root conftest names the
  plugin and the effective `addopts` no longer carry the stale switch.
* `test_a_consumers_run_does_not_load_the_kit` — a child `pytest` in a temporary
  project with nothing but a test file: `aioloxone.testing.pytest_plugin` may not
  be in `sys.modules`. **Skips only while patch 57 is pending**, and the skip
  asserts the patch exists, so a tree that keeps the entry point without a patch
  fails instead of skipping.
* `test_a_consumers_run_reaches_the_kit_when_it_names_the_plugin` — the other
  half, in pytest-asyncio's *strict* mode: the child's `conftest.py` names the
  plugin, its own async test is marked, and the kit's `fake_miniserver` fixture
  runs. The child switches the entry point off (`-p no:aioloxone`) **only** while
  patch 57 is pending, which is the state the patch produces.

**Non-vacuity, measured.**

* `Non-vacuous: reverting the four @pytest_asyncio.fixture decorators in
  src/aioloxone/testing/pytest_plugin.py to @pytest.fixture fails
  tests/testing/test_plugin.py::test_a_consumers_run_reaches_the_kit_when_it_names_the_plugin`,
  with the child's own words: `'test_a_kit_fixture_runs' requested an async
  fixture 'fake_miniserver', with no plugin or hook that handled it`.
* `Non-vacuous: keeping the entry point without patch 57 fails
  test_a_consumers_run_does_not_load_the_kit` (the skip asserts the patch file
  exists before it skips).
* `Non-vacuous: reintroducing [project.entry-points.pytest11] after the owner
  applied patch 57 fails test_the_release_declares_no_pytest11_entry_point`
  (the patch no longer applies to the block it removes).

## 3. Item 2 — the sdist carries a suite that runs (L-M9)

**What was measured first.** `uv build`, extract, and `pytest` from the extracted
tree — 11 collection errors and 27 failures, on 4,352 tests that did pass:

```
ERROR tests/r3/test_build_lane_repo.py - FileNotFoundError: .../tests/provenance/git_env.py
ERROR tests/r3/test_dispatch.py - FileNotFoundError: .../tests/provenance/git_env.py
ERROR tests/r3/test_guard_patch21_false_positives.py - FileNotFoundError: .../tests/meta/guard_chain.py
ERROR tests/r3/test_runbook_lines_pass_the_guard.py - FileNotFoundError: .../docs/rework/queue/RUN-R.3.md
ERROR tests/test_package.py - FileNotFoundError: .../scripts/check_package_contents.py
FAILED tests/test_contract.py::test_the_contract_module_matches_the_committed_interface_snapshot
FAILED tests/controls/test_climate.py::test_every_interface_name_exists
FAILED tests/test_gitleaks_allowlist.py::test_every_allowlist_entry_is_documented_and_narrow
FAILED tests/protocol/test_messages.py::test_expected_events_has_the_line_shape_docs_corpus_md_documents
FAILED tests/transport/test_policy.py::test_the_documentation_table_is_the_policy_table
...
27 failed, 4352 passed, 1 skipped
```

So a packager who ran `pytest` on the archive saw 38 red lines before writing a
single test of their own. Two different causes, two different fixes:

1. **Repository-process tests** that judge this repository, not the library:
   `tests/r3/` (lane dispatch: it drives `scripts/r3/`, `tests/provenance/`,
   `tests/meta/guard_chain.py` and a runbook under `docs/rework/`) and the
   artefact-content checks in `tests/test_package.py` (they load
   `scripts/check_package_contents.py`). `tests/r3/` leaves the archive —
   **patch 61**, one line beside the existing `/tests/provenance` and
   `/tests/meta` entries. The artefact checks stay in the file and load their
   script **on demand**, skipping with a reason when `scripts/` is absent
   (`5da33f6`), so a checkout still runs them.
2. **Tests that read evidence that does not ship** — the frozen interface
   snapshots under `docs/provenance/interface/` (16 tests), `.gitleaks.toml` (8),
   `docs/corpus.md` (1) and `docs/transport.md` (1). They now carry a
   `pytest.mark.skipif` on the file they read, with the reason naming WP-P.9
   (`5da33f6`): 26 tests, five `skipif` decorations and one module-level
   `pytestmark`. Shipping the evidence instead was the alternative; it is
   repository paper, `docs/provenance` is a forbidden prefix in
   `scripts/check_package_contents.py`, and the suite's job in an archive is to
   prove the library.

**The gate that keeps it true.** `tests/test_package.py::test_the_extracted_sdist_runs_its_own_tests`
(slow, `5da33f6`): builds the sdist, extracts it, runs `pytest --collect-only`
over the whole shipped suite (the part that was broken) and then one module for
real, with the extracted `src` on `PYTHONPATH` — no network, no second install.
While patch 61 is pending it skips (the archive still carries `tests/r3`), and
the skip asserts the patch exists, so a tree that drops the exclusion without a
patch fails. **Patch 62** is the CI job that does the same with `uv sync` and a
full run, so the check does not depend on someone remembering it.

**Non-vacuity, measured.**

* `Non-vacuous: dropping "/tests/r3" from the sdist exclude list after patch 61
  is applied fails tests/test_package.py::test_the_extracted_sdist_runs_its_own_tests`
  — measured in a scratch clone: `AssertionError: the sdist still carries
  tests/r3 (['/tests/provenance', '/tests/meta', '/tests/test_check_coverage.py',
  '/tests/corpus/house-2026-11-11']) and no delivered patch removes it (L-M9)`.
* `Non-vacuous: removing the skip guards fails the shipped suite` — the 27
  failures above are that measurement, taken before the guards existed.

## 4. Item 3 — `release.yaml` (L-m9): already answered by owner patch 14

Nothing to deliver. Verified on this branch, not assumed:

* `publish` — `needs: [quality, build]`; `quality` re-runs pytest, the coverage
  gate and the provenance gate on the tagged commit, so the release does not
  trust that another workflow happened to run on it (the `workflow_run` reading
  of "needs green CI" would trust it).
* `environment: pypi` with `id-token: write` and nothing else; trusted
  publishing, `attestations: true`, no token.
* every `uses:` in the workflow is a 40-hex commit with the tag in a comment:
  `actions/checkout@3d3c42e5…` (v7.0.1), `astral-sh/setup-uv@37802adc…` (v7.6.0),
  `actions/upload-artifact@330a01c4…` (v5.0.0),
  `actions/download-artifact@634f93cb…` (v5.0.0),
  `pypa/gh-action-pypi-publish@7245906f…` (v1.14.3). Nothing to look up, so no
  TODO line and no SHA in this report is a guess: they were already in the
  repository's workflows, and none was fetched (there is no network here).
* the tag-versus-version check is kept twice — `pyproject.toml` against the tag
  in `build`, the artefact names against the tag in `publish`, and the content
  gate runs again on the downloaded artefacts, which is the last moment before
  they are public.

## 5. Item 4 — metadata, version and the CHANGELOG (A-m8, L-B2)

**README** (`5da33f6`, unprotected, so edited here). "Status: pre-alpha" and
"0.0.1 ... is a placeholder that reserves the name — **there is no
functionality yet**" were the two lines a reviewer reads first, and both were
false. It now says what 0.2.0 contains, that a 0.x minor can break the API and
that `CHANGELOG.md` lists those first, and it documents the opt-in fixtures.

**Description and classifiers — patch 58.** The description stops describing an
empty name reservation; `Development Status :: 3 - Alpha` replaces
`2 - Pre-Alpha` (0.x with a settling API is Alpha, not Beta, and the CHANGELOG
says the same in words); `Environment :: Console` for the CLI and
`Programming Language :: Python :: 3 :: Only` for the 3.13 floor are added. No
`License ::` classifier: the PEP 639 `license = "Apache-2.0"` +
`license-files` form deprecates them.

**Version — patch 59.** `version = "0.2.0"` and the project's own `uv.lock`
entry in one patch: a lockfile whose project version disagrees with
`pyproject.toml` makes `uv run --frozen` refuse, which is every gate and every
workflow. No dependency changed, so nothing else in the lock should move.

**CHANGELOG — entries here, section rename as patch 60.** The 0.2.0 entries are
under `## Unreleased` in `5da33f6` (two breaking entries, two added entries; every
earlier entry untouched). The rename to `## 0.2.0 - YYYY-MM-DD` with a fresh
empty `## Unreleased` above it is patch 60: the prek hook `protected-files`
refuses a commit that touches a released section, and that switch is the
owner's. The date is left literal on purpose — the day of the tag is the day the
section is released, and a date written here would be a guess the tag then
contradicts. The two subheadings lose their now-redundant `(0.2.0)` suffix.

## 6. Proposed patches

Six files, one concern each, each `git apply --check` clean **on this tree**
(`36e228f`) and proved as a chain in a scratch clone (§8).

| # | file | sha256 | base | order |
|---|---|---|---|---|
| 57 | `57-p9-pytest11-entry-point.patch` | `2327087179e17ac23e67d60c5229549793a364fe659d80a59715dd9bb6701b3f` | `137717d` | 1 |
| 58 | `58-p9-metadata.patch` | `7a2b05c60a47fe7aed7998fad1f196da0cf8c709204f1ffdba4d8ebf3b469e3f` | `137717d` | 3 |
| 59 | `59-p9-version-0.2.0.patch` | `503fb1cd79fe858c713e8421577336f125345306a53509ee0a9f1f8323fb6262` | `137717d` | 2 |
| 60 | `60-p9-changelog-0.2.0.patch` | `336c555597a44ee59ca488e23a0d20b1b9d52020afd484614ff884d3a32513d6` | `36e228f` (the CHANGELOG as `5da33f6` left it) | 6 |
| 61 | `61-p9-sdist-test-inputs.patch` | `9ef56ce0b0387271e9e1c1134d102b264462f3bd8dfd70ca798b85caab5155c1` | `137717d` | 4 |
| 62 | `62-p9-ci-sdist-job.patch` | `9e0a9ead9a1d9e67fc6df6dd2473b13fa731323ace1e50824eaba1283d17e8bb` | `137717d` | 5 |

Apply order **57 → 59 → 58 → 61 → 62 → 60**, then drop the files into
`docs/provenance/owner-patches/` as the convention asks. 59 comes before 58
because 58's hunk starts at the description line while 59's only trailing
context line is the old description; 60 is last because it reads the CHANGELOG
the other commits left. Every patch ends on a context or added line (62 ends at
end-of-file, where no context exists) and none carries trailing whitespace, so
the `trailing-whitespace` hook leaves them alone — the first draft was trimmed
by that hook and re-checked with `git apply`.

Owner commands, in order (`ALLOW_PROTECTED_EDIT=1` is the owner's switch, and
the CHANGELOG rename needs it too):

```bash
cd <public aioloxone checkout>
git apply docs/provenance/proposed-patches/57-p9-pytest11-entry-point.patch
git apply docs/provenance/proposed-patches/59-p9-version-0.2.0.patch
git apply docs/provenance/proposed-patches/58-p9-metadata.patch
git apply docs/provenance/proposed-patches/61-p9-sdist-test-inputs.patch
git apply docs/provenance/proposed-patches/62-p9-ci-sdist-job.patch
ALLOW_PROTECTED_EDIT=1 git commit -am "release: 0.2.0 packaging, metadata and release hygiene"
git apply docs/provenance/proposed-patches/60-p9-changelog-0.2.0.patch   # then set the date
uv lock --check && uv sync && uv run pytest
```

## 7. What the artefacts carry (measured, `0.2.0`, patches applied)

```
aioloxone-0.2.0.tar.gz: 257 files  .gitignore=1 CHANGELOG.md=1 LICENSE=1 NOTICE=1 PKG-INFO=1
  README.md=1 conftest.py=1 docs=43 pyproject.toml=1 schema=2 src=68 tests=136
aioloxone-0.2.0-py3-none-any.whl: 74 files  aioloxone=68 aioloxone-0.2.0.dist-info=6

check_package_contents: no repository-process paths in the sdist or the wheel
```

`docs/` is `contract.md` plus `spec/` (42 files); `tests/` is `cli/ controls/
corpus/ fixtures/ protocol/ structure/ testing/ transport/` and 24 modules,
without `provenance/`, `meta/`, `r3/` or `test_check_coverage.py`; no capture, no
recording, no fixture with a real position, serial, host or name, and
`tests/corpus/house-2026-11-11` stays out (finding L-M10). One file ships that
the include list does not name: `.gitignore`. Hatchling writes it into every
sdist and neither a target-level nor a build-level `exclude` removes it (both
tried in the scratch clone); it holds this repository's ignore rules —
`__pycache__/`, `.venv`, `.env`, `dist/` — and no secret, path or name. Left as
it is rather than fought with a build hook, and named here so it is a decision
someone can revisit.

## 8. Gates

### 8.1 This branch (`7c96bfe`), every command `uv run --frozen`

```
$ uv run --frozen pytest -q -p no:cacheprovider
4785 passed, 2 skipped in 471.97s (0:07:51)                       [exit 0]

$ uv run --frozen python scripts/check_coverage.py
...
  97.37 %  src/aioloxone/transport/supervisor.py  (statements 122, missing 1)
 100.00 %  src/aioloxone/transport/tuning.py  (statements 26, missing 0)
  98.31 %  src/aioloxone/transport/websocket.py  (statements 152, missing 3)

check_coverage: OK - all 67 modules are above 95.00 %.            [exit 0]

$ uv run --frozen mypy
Success: no issues found in 202 source files                      [exit 0]

$ uv run --frozen ruff check .
All checks passed!                                                [exit 0]

$ uv run --frozen ruff format --check .
203 files already formatted                                       [exit 0]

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
                                                                  [exit 0]
```

Two skips are the pending-patch state and say so:
`test_a_consumers_run_does_not_load_the_kit` (the installed distribution still
declares the entry point) and `test_the_extracted_sdist_runs_its_own_tests` (the
archive still carries `tests/r3`). Both are green-and-real in the scratch clone
below, which is the point of the skip shape.

One `prek` run in this session was red and the log is worth keeping: the `pytest
(fast subset, no network)` hook failed on
`tests/transport/test_session_lifecycle.py::test_r2_concurrent_runs_share_one_first_pass_grace`
(`assert 0 == 1`) while three full suites ran at once in this session (this
branch's gate run, the scratch clone's, and another worktree's). The test is a
concurrency test, unrelated to anything this package touches; alone it passes
three times in a row, and the whole hook suite then passed unchanged
(`18 hooks, EXIT=0`, the run pasted above). Reported rather than hidden: the
first red was load, not a regression, and the measurement is what says so.

### 8.2 A scratch clone with all six patches applied

`git clone` of this branch into `/tmp`, the six patches applied in the order of
§6, then:

```
$ git log --oneline -1
7c96bfe testing: prove the opt-in in pytest-asyncio's strict mode

$ uv run --frozen pytest -q -p no:cacheprovider
4787 passed in 493.25s (0:08:13)                                  [exit 0]

$ uv build --out-dir dist
Building source distribution...
Building wheel from source distribution...
Successfully built /tmp/p9-final/dist/aioloxone-0.2.0.tar.gz
Successfully built /tmp/p9-final/dist/aioloxone-0.2.0-py3-none-any.whl

$ python scripts/check_package_contents.py dist
aioloxone-0.2.0.tar.gz: 257 files  .gitignore=1 CHANGELOG.md=1 LICENSE=1 NOTICE=1 PKG-INFO=1 README.md=1 conftest.py=1 docs=43 pyproject.toml=1 schema=2 src=68 tests=136
aioloxone-0.2.0-py3-none-any.whl: 74 files  aioloxone=68 aioloxone-0.2.0.dist-info=6

check_package_contents: no repository-process paths in the sdist or the wheel
                                                                  [exit 0]
```

No skips: with patch 57 in place the child pytest run proves the plugin is not
loaded, and with patch 61 in place the extracted-sdist test builds, extracts and
runs the archive's suite for real (4,787 passed). `uv build` in the clone
produced `aioloxone-0.2.0.tar.gz` and `aioloxone-0.2.0-py3-none-any.whl`, which
is the pair `release.yaml`'s artefact-name check wants for tag `v0.2.0`.

## 9. Release notes draft and the owner's steps

### 9.1 What the GitHub release says (from the CHANGELOG's 0.2.0 section)

> **0.2.0 — the first release with the library in it.**
>
> Breaking since 0.1.0: `session.structure` is `aioloxone.structure.Structure`
> (one type, one import path), the fake Miniserver's pytest fixtures are opt-in
> — `pytest_plugins = ["aioloxone.testing.pytest_plugin"]` — and the kit's
> session fixture is `miniserver_client_session`, so a host suite's own
> `client_session` is never shadowed. `aioloxone.testing.FakeClient` is new: the
> public session surface in memory, no socket and no crypto.

### 9.2 Owner steps

* **OS-1 (public repository).** The library repository has to be public and
  reachable before the tag: `release.yaml`'s provenance job clones a reference
  corpus and the PyPI page links the source.
* **OS-2 (PyPI publisher, `pypi` environment).** Confirm the trusted publisher
  for `aioloxone` (workflow `release.yaml`, environment `pypi`) and that the
  environment has required reviewers. No token is stored anywhere.
* **OS-3 (release).** Apply the six patches (§6), set the date in the CHANGELOG
  heading, commit, then `git tag -s v0.2.0 && git push origin v0.2.0` and create
  a full GitHub release (not just a tag) whose notes are §9.1. Afterwards check
  the PyPI file page: `aioloxone-0.2.0.tar.gz` and
  `aioloxone-0.2.0-py3-none-any.whl`, both with an attestation whose "Details"
  names **this** workflow run. That is the one claim in §2.8's table nobody can
  check from here, so it is a check for the owner, not a statement in a report.

## 10. What I did not do

* Nothing ran under Python 3.13 here; the interpreter was 3.14.8, and CI's other
  leg is the one that covers 3.13.
* No live hardware, no network, no `~/.lox/`, no structure file: every socket is
  the shipped fake on loopback, and every secret in a fixture is synthetic.
* The integration's pin bump (`aioloxone==0.2.x`, `manifest.json`, its lockfile)
  is the `release-engineer` skill's *next* step after the owner publishes, and is
  not in this work package.
* `uv lock` was not run here (the lockfile is owner-only and every command was
  `--frozen`); patch 59's one-line `uv.lock` edit is what keeps `--frozen` green
  until the owner confirms with `uv lock --check`.
* The 0.1.0 sdist's yank decision (L-M10/L-M11, OS-4) is the owner's, and no
  attestation, workflow run or PyPI state is claimed anywhere above.

WP P.9 STATUS: DONE | head 7c96bfe | the fixtures are opt-in, the sdist's suite runs, and six owner patches carry what only the owner may commit
