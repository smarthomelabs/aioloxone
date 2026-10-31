# WP-A.1: Repository bootstrap for `aioloxone`

| | |
|---|---|
| Repository | `aioloxone` (`~/github/aioloxone`, empty clone made by the owner in phase 0) |
| Branch | `wp/A.1-repo-bootstrap` off `main` |
| Depends on | – (phase-0 owner actions in README §5) |
| Runs in parallel with | nothing in `aioloxone`; WP-B.1 may start once this is merged |
| Size | M (≈ 1.5 days) |
| Owner | **D3** (organisation name; use the placeholder `<org>` in URLs if unanswered and list every occurrence in the report), **D5** (Python 3.13 floor, ruff `py313`), **D6** (runtime deps `aiohttp` + `cryptography` only). If D5/D6 are unanswered, use the recommendation and say so. |

You work in a fresh git worktree of the new, empty `aioloxone` repository:

```
R=~/github/aioloxone
git -C $R fetch --all --prune
# an empty repo has no main yet: create the root commit first if needed
git -C $R rev-parse --verify main >/dev/null 2>&1 || \
  git -C $R commit --allow-empty -m "chore: initial commit" 
git -C $R worktree add ~/github/wt/aioloxone-A.1 -b wp/A.1-repo-bootstrap main
cd ~/github/wt/aioloxone-A.1
```

(If you had to create the empty root commit, add the Co-Authored-By trailer to it too.)

Read first:

- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/00-rework-proposal.md` §3, §4, §8
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/09-ai-coding-setup.md` §1.3, §4.2, §6, §8.1
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/07-platinum-gap-audit.md` §2.1 (`dependency-transparency`), §5.2, §6
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/06-naming-governance-migration.md` §4 (licensing), §5.2
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/research/08-domain-switch-workplan.md` §5 ("PyPI", "GitHub: new repositories")
- `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/prompts/README.md` §4 (all conventions)

## Goal

1. A buildable, typed, empty-but-honest `aioloxone` package (version
   `0.0.1`) that the owner can upload once to reserve the PyPI name through
   trusted publishing.
2. Every quality gate exists from the first commit: ruff, ruff-format,
   `mypy --strict` (source **and** tests), pytest with a per-module coverage
   gate, prek, CI on Python 3.13 and 3.14, and a release workflow that
   publishes from a GitHub release only.
3. The fork's protocol code arrives **with its git history** in a
   non-packaged `legacy/` folder, so later WPs port from it and blame survives.
4. Licence, NOTICE, CHANGELOG, LIVE-CHECKS, SECURITY, CONTRIBUTING and the
   agent files are in place.

## Inputs

### Port from (fork at `d266d8e`)

Nothing is ported as code in this WP. The history import takes
`custom_components/loxone/pyloxone_api/` (11 files, ~4,000 lines:
`connection.py` 2411, `__main__.py` 555, `message.py` 308,
`loxone_http_client.py` 264, `redaction.py` 92, `exceptions.py` 93,
`discover.py` 82, `const.py` 80, `loxone_token.py` 57,
`websocket_protocol.py` 44, `__init__.py` 14).

Config to mine (not copy blindly):

- `ruff.toml` (fork root): `target-version = "py313"` and the per-file
  ignores for `pyloxone_api` (lines ~30–38). Keep the py313 target and the
  reason (ruff 0.15 rewrites `except (A, B):` to PEP 758 under py314).
- `pytest.ini` (coverage floor 85; the new floor is per module > 95 %).
- `.github/workflows/ci.yaml`, `release.yaml` for shape only.
- `docs/review/LIVE-MINISERVER-CHECKS.md`: entries #8 (credential
  encoding), #9 (header→body sequencing), #10 (ping disabled), #11 (cloud
  redirect keeps scheme), #12 (`killtoken` for JWT), #15 (connection test and
  reauth), #20 (LoxLIVE discovery). These become `F#8`… entries in the new
  `LIVE-CHECKS.md` with their status (settled / open) and a pointer to the WP
  that will own them (A.4: F#8, F#12; A.3: F#9; A.7: F#10; A.6: F#11;
  A.15: F#20; F#15 moves to the integration and is only listed).

### Research

- R9 §8.1: the target layout of the repository (adapt to what exists now).
- R7 §2.1 `dependency-transparency`, §5.2 (mypy strict from day one), §6
  (aiohttp instead of `websockets`; `cryptography` instead of `pycryptodome`).
- R6 §4: NOTICE text and Apache-2.0 obligations.
- R8 §5: a real `0.0.1` reserves the PyPI name; a pending publisher does not;
  history import with `git filter-repo`.

### Code from earlier WPs

None.

## Deliverables

- `pyproject.toml`: build backend `hatchling`, `src/` layout, name
  `aioloxone`, version `0.0.1`, `requires-python = ">=3.13"`,
  dependencies `aiohttp>=3.11` and `cryptography>=44` (D6; floors, not pins:
  this is a library), licence `Apache-2.0` (SPDX expression), classifiers
  incl. `Typing :: Typed`, URLs with `<org>`. Dev group: `pytest`,
  `pytest-asyncio` (or `pytest-aiohttp`), `pytest-cov`, `freezegun`, `mypy`,
  `ruff`, `prek`. Tool sections: ruff (`target-version = "py313"`,
  `select = ["ALL"]` minus a short documented ignore list, each ignore with a
  comment), ruff-format, mypy (`strict = true`, `files = ["src", "tests",
  "scripts"]`, `exclude = ["legacy/"]`), pytest (`asyncio_mode = "auto"`,
  `--cov=aioloxone --cov-report=json`), coverage (`branch = true`,
  `omit = ["legacy/*"]`).
- `uv.lock` (committed).
- `src/aioloxone/__init__.py` (docstring, `__version__` from package
  metadata, empty `__all__`), `src/aioloxone/py.typed` (empty), and empty
  package directories with `__init__.py` for `protocol/`, `transport/`,
  `structure/`, `controls/`, `testing/`, `cli/` so later WPs only add
  modules. Nothing else in the package.
- `tests/test_package.py`: imports the package, checks `__version__`, checks
  `importlib.resources.files("aioloxone") / "py.typed"` exists (R7 §7.3 row
  "strict-typing"), checks that no module under `src/aioloxone` imports
  `homeassistant` (AST walk; this test stays forever).
- `scripts/check_coverage.py`: reads `coverage.json`, fails if any module
  under `src/aioloxone` is at or below 95.0 % (not rounded: 94.95 fails),
  prints a table; `--min` override for local runs. Typed, tested
  (`tests/test_check_coverage.py` with a synthetic coverage.json).
- `.pre-commit-config.yaml` for **prek**: ruff (check + format), mypy (local
  hook through `uv run mypy`), gitleaks, end-of-file/trailing-whitespace,
  check-json/toml/yaml, and a local hook placeholder `agent-files` that runs
  `uv run pytest tests/meta -q` when that folder exists.
- `.github/workflows/ci.yml`: on push/PR; jobs `lint` (prek run
  --all-files), `test` matrix Python 3.13 and 3.14 on ubuntu-latest and
  macos-latest (`uv sync --locked`, `uv run pytest`,
  `uv run python scripts/check_coverage.py`), `build` (`uv build`,
  `uvx twine check dist/*`). Pin actions by tag; `permissions: contents:
  read`.
- `.github/workflows/release.yml`: on `release: published`; job `build`
  (checks that the tag `v<version>` equals the package version, `uv build`,
  uploads `dist/`); job `publish` with `environment: pypi` (the owner adds
  required reviewers), `permissions: id-token: write`,
  `pypa/gh-action-pypi-publish` with attestations. No API tokens anywhere.
- `LICENSE` (Apache-2.0 full text), `NOTICE`:
  ```
  aioloxone
  Copyright 2026 The aioloxone authors

  This product includes software derived from PyLoxone
  (https://github.com/JoDehli/PyLoxone), Copyright 2019-2026 Joachim Dehli
  and contributors, licensed under the Apache License, Version 2.0.
  ```
- `README.md`: what the library is, status "pre-alpha", the trademark
  disclaimer from the proposal §8 ("Loxone and Miniserver are trademarks of
  Loxone Electronics GmbH. This project is not affiliated with, endorsed by
  or supported by Loxone."), credit to PyLoxone and Joachim Dehli.
- `CHANGELOG.md` (Keep a Changelog, `## Unreleased`, `## 0.0.1`),
  `SECURITY.md` (private vulnerability reporting, scope from R6 §5.2),
  `CONTRIBUTING.md` (uv, `prek install`, `uv run pytest`, DCO sign-off by
  humans, `Co-Authored-By`/`Assisted-by` disclosure, Windows
  `core.symlinks` note for `.claude/skills`, live-check process),
  `LIVE-CHECKS.md` (format from README §4.5, the ported `F#` entries above,
  an "Open" and a "Settled" section), `docs/decisions/A.1-dependency-set.md`
  (ADR: aiohttp + cryptography, no `websockets`, no `pycryptodome`, Python
  floor 3.13, ruff py313; links R7 §6, R9 §6.2), `docs/contract.md` (empty
  heading, filled by A.2).
- `.gitignore`: Python, `.venv`, `coverage.json`, `dist/`, plus
  `CLAUDE.local.md`, `AGENTS.override.md`, `.hermes.md`, `HERMES.md`,
  `.env*` (R9 §1.3).
- **History import** into `legacy/pyloxone_api/`:
  ```
  T=$(mktemp -d) && git clone --no-local /Users/alexandergeeraerts/github/PyLoxone $T/fork
  cd $T/fork && git checkout d266d8e -b import
  uvx git-filter-repo --force --path custom_components/loxone/pyloxone_api \
      --path-rename custom_components/loxone/pyloxone_api/:legacy/pyloxone_api/
  cd ~/github/wt/aioloxone-A.1
  git fetch $T/fork import && git merge --allow-unrelated-histories --no-ff FETCH_HEAD \
      -m "chore: import pyloxone_api history from the PyLoxone fork (d266d8e)"
  ```
  Add a `legacy/README.md`: source commit, purpose (porting reference; not
  packaged, not linted, not type-checked; deleted by WP-A.16). Exclude
  `legacy/` from hatch build, ruff, mypy, coverage and prek.
  Never touch the fork itself; `--no-local` clone into a temp dir.
- **Agent files**: copy the tree under
  `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/agent-files/aioloxone/`
  verbatim into the repository root (`AGENTS.md`, `CLAUDE.md`, `.agents/`,
  the `.claude/skills` symlink and whatever else is there; keep symlinks as
  symlinks: `cp -a`). Do not edit them. If the folder is missing or
  incomplete, do **not** write substitutes; report it.

## Semantics and evidence

No protocol semantics in this WP. Two decisions are recorded:

| Rule | Tag | Source | Where | Live check |
|---|---|---|---|---|
| The library never imports Home Assistant | policy | R2 §2.1 | `tests/test_package.py` | – |
| Ruff `py313` on purpose | policy | R9 §6.2, fork `ruff.toml` | `pyproject.toml` comment + ADR | – |

## Tests

- `tests/test_package.py` and `tests/test_check_coverage.py` as above.
- `uv build` produces an sdist and a wheel; the wheel contains
  `aioloxone/py.typed` and no `legacy/` (assert with
  `python -m zipfile -l dist/*.whl` in a test or the CI build job).
- **Non-vacuity proof:** (1) add `import homeassistant` to
  `src/aioloxone/__init__.py`, run `uv run pytest tests/test_package.py`,
  see the no-HA test fail, restore; (2) feed `check_coverage.py` a module at
  94.96 %, see it fail; (3) delete `py.typed`, see the test fail. Record in
  the commit bodies.

## Documentation

- `CHANGELOG.md` `## 0.0.1`: "Placeholder release that reserves the name;
  no functionality yet." `## Unreleased`: the bootstrap.
- `LIVE-CHECKS.md` with the ported `F#` entries.
- `docs/decisions/A.1-dependency-set.md`.

## Out of scope

Any protocol code (A.3+), the session contract (A.2), the fake Miniserver
(A.5), publishing to PyPI (the owner uploads 0.0.1 by creating the GitHub
release after merge), GitHub settings (branch protection, DCO app), Copilot
setup files beyond what the agent-files tree contains.

## Rules

- Do not push, tag, create a GitHub release, publish to PyPI, open PRs or
  issues. Do not contact the live Miniserver or Home
  Assistant; do not call `mcp__loxone__*` tools.
- Never copy the owner's private structure file or live captures.
- No dependency beyond `aiohttp` and `cryptography` at runtime (D6).
- Small commits, conventional subjects (`chore: …`, `ci: …`, `build: …`,
  `docs: …`), bodies citing the research section, ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```
  No `Signed-off-by`.

## Verification

```
cd ~/github/wt/aioloxone-A.1
uv sync --locked --all-extras
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
uv run prek run --all-files
uv build && uvx twine check dist/*
python3 -m zipfile -l dist/aioloxone-0.0.1-py3-none-any.whl | grep -E 'py.typed|legacy' 
git log --oneline --follow -- legacy/pyloxone_api/connection.py | tail -3   # history arrived
```

## Report

README §4.8, plus: the `<org>` placeholders left in files (D3), whether the
agent files were present and copied, the number of commits imported into
`legacy/`, the wheel contents, and the exact steps the owner takes to upload
0.0.1 (create the `pypi` environment, add the trusted publisher on PyPI for
`release.yml`, publish a GitHub release `v0.0.1`).
