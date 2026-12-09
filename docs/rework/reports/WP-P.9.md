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

---

# P.9b — fix round 1 (review `P.9-review-ds.md`, verdict FIX FIRST)

Run by the `lib-builder`/`release-engineer` on `wp/P.9-release-hygiene`, starting
at `f4d4d56`. Every blocker and major in the review is fixed or (for the flake)
named here; the cheap minors are fixed; the rest are argued below. All work is
in this repository; protected paths were touched only through proposed patches.

## 0. Commits

| commit | what |
|---|---|
| `171d5ae` | `testing: skip the artefact checks before building off an archive` (review item 3) |
| `ea7d26f` | `testing: fail on a shadowing install in a checkout instead of skipping` (item 5) |
| `781cf7b` | `docs: name the harness session fixture by its current name in the spec index` (item 6) |
| `d235863` | `provenance: re-cut patch 62 and deliver patch 63 for the release gates` (items 1, 2) |
| (this commit) | this report |

## 1. Blocker 1 — the `publish` job could not run its content gate → patch 63

`release.yaml`'s `publish` job had no `actions/checkout` (its first step was
`actions/download-artifact`), so `python3 scripts/check_package_contents.py dist`
ran on an empty runner workspace and died with exit 2 on every tag. Delivered as
`docs/provenance/proposed-patches/63-p9-publish-checkout.patch`: a
`actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1` step as the
first step of `publish`, before the download — the SHA already used by `quality`
and `build`, so no new third-party commit enters the release path, and the
workflow's SHA-pinning rule holds. The gate then scans the downloaded `dist/` as
its comment intends; the artefact-name check below it is unchanged.

Proven: `git apply --check` alone on this branch tip and on `main` `137717d`;
after a chain apply the parsed `publish.steps[0]["uses"]` is the pinned checkout
(Python/pyyaml check in `/tmp/p9bproof`, output in §6 below).

## 2. Blocker 2 — patch 62 red under `UV_FROZEN=1` → patch 62 re-cut

`ci.yaml` sets `UV_FROZEN: "1"` for the whole workflow; the extracted sdist
carries no `uv.lock`, so the delivered job's `uv sync --group dev` died on its
first run. Re-cut `62-p9-ci-sdist-job.patch` adds a step-level
`env: UV_FROZEN: "0"` to `The extracted sdist runs its own tests` and nothing
else — the narrowest override: every other step in the job still runs frozen,
and `uv build`/the content gate in the checkout keep the lockfile guarantee.

Proven on the extracted `0.2.0` archive with an empty uv cache (`/tmp/p9bextract`):

```
$ env UV_FROZEN=1 uv sync --group dev --offline
error: Unable to find lockfile at `uv.lock`, but `UV_FROZEN=1` was provided. …
$ env UV_FROZEN=0 uv sync --group dev --offline
 + webcolors==25.10.0
 + yarl==1.25.1
$ env UV_FROZEN=0 uv run --no-sync pytest -q … tests/protocol/test_framing.py
91 passed in 1.80s
```

(The `--offline` here is my cache standing in for CI's network; CI resolves the
dev group from PyPI on purpose, as the patch header says.)

Old delivered file: sha256 `9e0a9ead9a1d9e67fc6df6dd2473b13fa731323ace1e50824eaba1283d17e8bb`
(superseded). Re-cut file: sha256 `b856b08ae8a4d1a1ce50bce732cb69d4af679ee13c9c5beacbf00e8c0dfbd659`.

## 3. Major 3 — `tests/test_package.py` built before it skipped → fixed

Both artefact tests now call `_contents()` (which skips off an archive because
`scripts/` does not ship) before `_build()`. CI strength is unchanged; only the
extracted-archive case changes from failure to skip.

Non-vacuous: in a second extracted copy of the patched `0.2.0` sdist, reverting
only the call order (`build` before `contents`) and running
`tests/test_package.py` with `UV_OFFLINE=1 UV_CACHE_DIR=<empty>` gives

```
2 failed, 4 passed, 3 skipped     (uv: "Failed to resolve requirements from `build-system.requires` … hatchling … not found in the cache")
```

while the fixed tree gives `4 passed, 5 skipped` under the same conditions.

## 4. Major 4 — the flake, named not fixed (per brief)

`tests/transport/test_session_lifecycle.py::test_r2_concurrent_runs_share_one_first_pass_grace`
is **pre-existing** (review: 8/10 fails at base `137717d`, 4/10 at `f4d4d56`; it
reads the session task's name a tick before it is set). It is not touched by
this round. Release risk: it can still go red on the `v0.2.0` tag's CI run.
Measured on this round's tip `d235863`: the whole suite passed with it
(`4785 passed, 2 skipped`) and 10 isolated reruns gave 10 pass / 0 fail on an
idle machine.

## 5. Minors

* **Item 5 (fixed, `ea7d26f`)**: `test_importing_the_fake_adds_nothing_to_the_kit_import`
  now skips only when `(REPO_ROOT / ".git")` is absent (the L-M9 archive test's
  own condition) and otherwise asserts the measured tree is this one.
  Non-vacuous: in a checkout with a shadowing install the assertion fires; the
  pre-fix code skipped there.
* **Item 6 (fixed, `781cf7b`)**: `docs/spec/README.md` §2.2 harness row names
  `miniserver_client_session`. `run_harness(client_session=…)` keeps its keyword
  and that reference was left correct. **Argued, not done:** the same stale name
  in `docs/spec/contract-pending.md` 1194-1200 stays — that file is a decision
  log recording the 2026-11-11 ruling with the names of that day; rewriting the
  log entry is worse than a stale name in it.
* **Item 7 (sentence corrected here; exclusion kept)**: the §3 sentence's counts
  are the review's: 27 skips across the eight touched modules; seven `skipif`
  marks (five `_NEEDS_THE_SNAPSHOT` constants plus two inline) beside the
  module-level `pytestmark` in `test_gitleaks_allowlist.py`. Rather than rewrite
  §3 after the fact, §3 is to be read with this correction. The
  `/tests/corpus/house-2026-11-11` `exclude` line in patch 61 is **kept on
  purpose**: it bites only if such a directory ever exists again, it costs
  nothing, and per AGENTS.md rule 9 every future recording gets its own exclude
  line — deleting the retired one would weaken that pattern for zero gain.
* **Item 8 (no action, as the review itself concludes)**: `ci.yaml` keeps
  ref-name pins (only `actions/cache` is SHA-pinned there today); the brief's
  pinning requirement covers the publishing job, which stays SHA-pinned.

## 6. Proposed patches: committed copies, hashes, apply order

All seven committed under `docs/provenance/proposed-patches/`, base `main`
`137717d`, verified at this round's tip `d235863`. Apply order:
**57 → 59 → 58 → 61 → 62 → 63 → 60**.

| # | file | sha256 | alone on branch tip | alone on `main` |
|---|---|---|---|---|
| 57 | `57-p9-pytest11-entry-point.patch` | `2327087179e17ac23e67d60c5229549793a364fe659d80a59715dd9bb6701b3f` | OK | OK |
| 58 | `58-p9-metadata.patch` | `7a2b05c60a47fe7aed7998fad1f196da0cf8c709204f1ffdba4d8ebf3b469e3f` | OK | OK |
| 59 | `59-p9-version-0.2.0.patch` | `503fb1cd79fe858c713e8421577336f125345306a53509ee0a9f1f8323fb6262` | OK | OK |
| 60 | `60-p9-changelog-0.2.0.patch` | `336c555597a44ee59ca488e23a0d20b1b9d52020afd484614ff884d3a32513d6` | OK | **no** (see note) |
| 61 | `61-p9-sdist-test-inputs.patch` | `9ef56ce0b0387271e9e1c1134d102b264462f3bd8dfd70ca798b85caab5155c1` | OK | OK |
| 62 | `62-p9-ci-sdist-job.patch` (re-cut) | `b856b08ae8a4d1a1ce50bce732cb69d4af679ee13c9c5beacbf00e8c0dfbd659` | OK | OK |
| 63 | `63-p9-publish-checkout.patch` (new) | `41e481447d1dd9551da683fb6a7ad8e55bb79faf7694825548938dea9285695f` | OK | OK |

Note on 60: its context is the CHANGELOG of this branch (it renames the
`## Unreleased` heading that holds the 0.2.0 entries, which the branch adds), so
it cannot apply to a bare `137717d` checkout — it applies after the branch
merges, which is the real apply moment. Its header's "Base: main 137717d" was
already imprecise for the same reason; unchanged here, noted for the owner.

Chain `57→59→58→61→62→63→60` applied cleanly in order in `/tmp/p9bproof`; every
hunk ends on a context or added line and no patch carries trailing whitespace.

## 7. The full-patch run in /tmp (brief's proof)

In `/tmp/p9bproof` (clone of `d235863`, all seven patches applied):

```
$ uv sync --frozen --offline --group dev          # exit 0, lockfile consistent at 0.2.0
$ uv run --frozen --offline pytest -q -p no:cacheprovider
4787 passed in 326.72s (0:05:26)                  # the two pending-patch skips are real assertions now
$ uv build --offline
Successfully built dist/aioloxone-0.2.0.tar.gz
Successfully built dist/aioloxone-0.2.0-py3-none-any.whl
$ uv run --frozen --no-sync python3 scripts/check_package_contents.py dist
check_package_contents: no repository-process paths in the sdist or the wheel
```

And the YAML semantics of the patched workflows parse, with
`publish.steps[0].uses == actions/checkout@3d3c42e5…` and the sdist suite step
carrying `{'UV_FROZEN': '0'}` (pyyaml check in the same tree).

## 8. Gates in the worktree at `d235863`, each `uv run --frozen`

```
$ pytest -q -p no:cacheprovider
4785 passed, 2 skipped in 315.77s (0:05:15)
$ python scripts/check_coverage.py
check_coverage: OK - all 67 modules are above 95.00 %
$ mypy
Success: no issues found in 202 source files
$ ruff check
All checks passed!
$ ruff format --check
203 files already formatted
```

The two skips are the same pending-owner-patch skips as P.9 §8 (they flip to the
`4787 passed` above once patches 57 and 61 are applied, which §7 measures).
Not run in this round: `prek run --all-files` as a batch (every commit ran the
hook suite, all hooks green, including gitleaks, protected-files and the
report-only provenance gate) and the `PROVENANCE_TARGETS="src tests"` gate run
(nothing under `src/` changed). No network was used: every `uv` command carried
`--frozen`, and the /tmp runs additionally carried `--offline` against the warm
cache or an empty cache where an offline failure was the point.

WP P.9b STATUS: DONE | head d235863 | both release blockers fixed as patches 62/63, the archive skip-before-build and the shadowing-install guard fixed in tests, flake named pre-existing | report docs/rework/reports/WP-P.9.md#p9b

---

# P.9c — fix round 2 (review `P.9-final-review.md`, verdict FIX FIRST)

Branch `wp/P.9-release-hygiene` from `ed583fe`. Commits this round:
`2f87b4b` (flake count), `33810b6` (import-guard docstring), `03dff30`
(patches 62 and 63 re-cut).

## 1. Blocker — publishing no longer depends only on a hand-copied graph

`release.yaml` (patch 63, re-cut) gains a `ci` job that calls
`./.github/workflows/ci.yaml`; `ci.yaml` (patch 62, re-cut) gains
`on: workflow_call` beside its existing triggers, so pushes, pull requests,
manual runs and the weekly schedule start CI exactly as before. The graph
read back from the patched YAML in `/tmp/p9c-final` (clone of the committed
re-cuts, full chain applied):

```
ci      needs=none        permissions={'contents': 'read'}  uses=./.github/workflows/ci.yaml
build   needs=ci          permissions=inherit (workflow: contents read)
publish needs=[ci, build] permissions={'contents': 'read', 'id-token': 'write'}
```

`publish` therefore waits for every CI job on the exact commit it publishes,
including the extracted-sdist job — the called workflow's result is a single
`needs` dependency, and any red job in it holds `publish`. Permissions of a
called workflow are capped by the calling job's grant (GitHub Actions
`jobs.<job_id>.permissions`): the `ci` job grants `contents: read`, which is
exactly what `ci.yaml` declares and all of its jobs need, and CI reads no
secrets, so the call passes none. Under `workflow_call` the `test` matrix
(`github.event_name`/`github.ref_type` expression) yields the full tag-push
matrix (3.13 + 3.14, Ubuntu + macOS); the os comment now says so.

**`quality` disposition: deleted.** The brief keeps it unless fully redundant;
it is. Its pytest, coverage gate and provenance gate on the 3.13 floor are a
subset of CI's `test` and `provenance` jobs, which now run for the same commit
and hold `publish` anyway: patch 62's P.9d re-cut (recheck major 1) gives the
`test` job's checkout full history on exactly one cell, `ubuntu-latest` +
`3.13`, so the history-dependent tests a shallow clone skips
(`tests/provenance`, `tests/meta/test_guard_budget.py`, `tests/r3`) run there
too; CI's matrix adds 3.14 and macOS that `quality` never ran; the job's own
comment cited the R.4 plan to "make
ci.yaml reusable and delete this duplication", which is what this is. Keeping
it would also *break* the run: artefacts of a called workflow's jobs live in
the calling run, and `quality` and CI's provenance job both upload an artefact
named `provenance-reports`; upload-artifact fails on the second upload of a
name. Its only distinct property, full-commit-SHA action pins, is moot once
the release path depends on CI's ref-pinned jobs either way; the remaining
release jobs keep their SHA pins.

## 2. Major — publish checkout now has its contents grant

`publish.permissions` is now `contents: read` **and** `id-token: write`
(visible in the graph above): a job-level `permissions` map replaces the
workflow-level one, so the workflow's `contents: read` was absent inside the
job and patch 63's `actions/checkout` would have had no repository-read token
on a private repository.

## 3. Minor — patch 62 ends on unchanged context

The sdist job moved above the `build` job it extends; its hunk ends on
`build`'s unchanged comment line (`# Publishing is a separate, …`). Verified
programmatically: all five hunks of 62+63 end on a non-blank line starting
with a space (context). `ci.yaml` has no `needs`, so file order stays
cosmetic.

## 4. Nits

* §4 flake history: `6/10` → `4/10` failures at `f4d4d56` (6 passes; 8/10 at
  base unchanged) — `2f87b4b`.
* `test_importing_the_fake_client_registers_no_pytest_plugin` docstring now
  describes what it asserts (importing the kit pulls in no pytest module) and
  the consumer opt-in (§7.1 `pytest_plugins` line; no `pytest11` entry point
  any more) — `33810b6`. Non-vacuity: the test's assertions are unchanged; it
  still fails if the kit imports pytest (the pre-L-M19 tree fails it).

## 5. Proposed patches: committed copies, hashes, apply order

No patch 64 was needed: the whole `release.yaml` change sits in 63. Re-cut
files (superseding `b856b08a…` and `41e48144…` of §6); 57/58/59/60/61 are
byte-identical to §6 (hashes re-measured here and unchanged):

| # | file | sha256 |
|---|---|---|
| 57 | `57-p9-pytest11-entry-point.patch` | `2327087179e17ac23e67d60c5229549793a364fe659d80a59715dd9bb6701b3f` |
| 58 | `58-p9-metadata.patch` | `7a2b05c60a47fe7aed7998fad1f196da0cf8c709204f1ffdba4d8ebf3b469e3f` |
| 59 | `59-p9-version-0.2.0.patch` | `503fb1cd79fe858c713e8421577336f125345306a53509ee0a9f1f8323fb6262` |
| 60 | `60-p9-changelog-0.2.0.patch` | `336c555597a44ee59ca488e23a0d20b1b9d52020afd484614ff884d3a32513d6` |
| 61 | `61-p9-sdist-test-inputs.patch` | `9ef56ce0b0387271e9e1c1134d102b264462f3bd8dfd70ca798b85caab5155c1` |
| 62 | `62-p9-ci-sdist-job.patch` (re-cut, P.9c) | `9688709432c8930c360cd639828e9f514a41bbd19ad82199471afed59bc64338` |
| 63 | `63-p9-publish-checkout.patch` (re-cut, P.9c) | `32e2c7c2b79068647da6238b270190da7bb54e87f03cdb9f0f3f7cb4dafc9126` |

Apply order unchanged: **57 → 59 → 58 → 61 → 62 → 63 → 60**. Proven in
`/tmp/p9c-verify`, `/tmp/p9c-hooktest` and `/tmp/p9c-final` (clones of this
branch): all seven apply alone on the branch tip, and the chain applies in
order with `git apply --check` before each `git apply`. Note for the owner:
62 and 63 ship as a pair — a release commit whose `ci.yaml` lacks
`workflow_call` cannot run the new graph at all.

**Hook interaction, proven after the fact:** the `trailing-whitespace` commit
hook strips the single leading space of the blank *context* lines inside the
patch bodies (4 lines across the two files); the committed copies are the
trimmed ones. In `/tmp/p9c-hooktest` the trimmed committed files still pass
the whole solo-plus-chain proof above and both patched workflows parse — `git
apply` accepts an empty line as blank context.

## 6. Validation of the patched workflows (offline)

`python -c "import yaml; yaml.safe_load(...)"` passes for both patched files
in every scratch clone (job lists, triggers and the graph block in §1 are
that parse's output). `actionlint` is **not installed offline** here, so the
linter was not run; the checks are the YAML parse, the graph/permissions
readback and the documented permissions-capping rule. No network, no real
Miniserver, no push, no tag.

## 7. Gates in the worktree at `03dff30`, each `uv run --frozen`

```
$ pytest -q tests/test_package.py tests/testing -p no:cacheprovider
361 passed, 2 skipped in 20.31s
$ pytest -q -p no:cacheprovider                     # run to make the coverage gate meaningful
4785 passed, 2 skipped in 378.05s (0:06:18)
$ python scripts/check_coverage.py
check_coverage: OK - all 67 modules are above 95.00 %
$ mypy
Success: no issues found in 202 source files
$ ruff check
All checks passed!
$ ruff format --check
203 files already formatted
```

`src/` is unchanged, so the full run was not required by the brief; it was run
because `check_coverage.py` on the targeted run's partial `coverage.json`
fails by construction (measured: exit 1, 122 modules below gate). The two
skips are the same pending-owner-patch skips as §8 of P.9b. Not run this
round: `prek run --all-files` as a batch (every commit ran the full hook
suite green, gitleaks, protected-files and provenance included) and the
provenance gate target run (nothing under `src/` or `tests/` protocol code
changed; the hook already ran the report-only gate on every commit).

WP P.9c STATUS: DONE | head 03dff30 | release now calls the whole CI workflow on the release commit and publish needs it (quality deleted as a strict, artefact-colliding subset), publish checkout granted contents: read, patch 62 ends on context, both nits fixed | report docs/rework/reports/WP-P.9.md#p9c

---

# P.9d — fix round 3 (recheck `P.9c-recheck.md`)

Run by the `lib-builder` on `wp/P.9-release-hygiene`, starting at `a066b04`.
Recheck major 1 and minor 2 are fixed; minor 3 (the called run's concurrency
group) is, by the recheck's own analysis, a fail-closed watch item for the
first release run, so nothing changes for it.

## 0. Commits

| commit | what |
|---|---|
| `4c15f46` | `provenance: re-cut patch 62 for the full-history test cell` (major 1, minor 2; the P.9c "strict subset" sentence correction rides along) |
| (this commit) | this report |

## 1. Major 1 — the full-history tests now run on one `test` cell

The recheck measured that CI's shallow `test` checkout skips 29
history-dependent tests (`tests/provenance` pin checks,
`tests/meta/test_guard_budget.py`, `tests/r3/test_guard_patch17.py`,
`tests/r3/test_guard_patch21_false_positives.py`), so deleting `quality`
left them running nowhere. Patch 62's second hunk now gives the `test` job's
checkout `with: fetch-depth: ${{ fromJSON(matrix.os == 'ubuntu-latest' &&
matrix.python == '3.13' && '0' || '1') }}`: full history on exactly the
`ubuntu-latest` + `3.13` cell, depth 1 everywhere else. The matrix keys are
`matrix.python` and `matrix.os`, as `ci.yaml` declares them. One deliberate
deviation from the recheck's literal sketch: GitHub expressions treat the
number `0` as falsy, so `&& 0 || 1` would resolve to `1` on every cell; the
string-plus-`fromJSON` form is the idiom the same file's `os` expression
already uses, and the brief allowed "or equivalent".

The P.9c report's "strict subset" sentence (§1, line 632 at `a066b04`) is
corrected in `4c15f46`: the subset claim now says the history-dependent
tests run on that one cell.

## 2. Minor 2 — the matrix comment names the caller's event

The `os` matrix comment no longer claims `workflow_call` is neither push nor
pull_request; it now reads that a call from `release.yaml` carries the
caller's `release` event. The patch's prose header carries the same
correction.

## 3. Patch 62 re-cut: digest, chain, validation

Re-cut in a `/tmp` copy of the worktree (`cp -R`, fresh `git init`): applied
57 -> 59 -> 58 -> 61, applied the P.9c patch 62 on top, made the two
`ci.yaml` edits there, and regenerated the diff with `git diff` against the
post-61 tree. The patch ends on an unchanged non-blank context line (the
`build` job's comment). The commit hooks trimmed one blank diff-context
line, so the digest below is of the committed bytes.

* new sha256 (committed, post-hooks):
  `a60cc60d15064578a44aef639c191491704fdc7f608b23c3fa375e31b52dd0e1`,
  superseding the P.9c re-cut
  `9688709432c8930c360cd639828e9f514a41bbd19ad82199471afed59bc64338`
* chain 57 -> 59 -> 58 -> 61 -> 62 -> 63 -> 60: `git apply --check` plus
  `git apply` OK for all seven, twice — once from working-tree copies and
  once from the committed copies extracted with `git show` after the hooks
  ran (`OK 57-p9-pytest11-entry-point` through `OK 60-p9-changelog-0.2.0`).
* PyYAML parses both chained workflows: `ci.yaml` jobs
  `[agent-files, build, lint, provenance, sdist, secrets, test, typing]`,
  `release.yaml` jobs `[build, ci, publish]`.

## 4. Gates (`uv run --frozen`, in the worktree at `4c15f46`)

```
$ uv run --frozen ruff check
All checks passed!
$ uv run --frozen ruff format --check
203 files already formatted
```

`src/` and `tests/` are untouched (one patch file and the report), so
pytest, the coverage gate and mypy were not run this round; every commit ran
the full pre-commit hook suite (gitleaks, protected-files and the provenance
gate included).

WP P.9d STATUS: DONE | head 4c15f46 | patch 62 re-cut gives the ubuntu-latest + 3.13 test cell full history, the matrix comment names the caller's release event, and the 57-to-60 chain applies on the committed bytes | report docs/rework/reports/WP-P.9.md#p9d
