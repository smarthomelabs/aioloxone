# WP-B.1: Integration repository bootstrap, manifest, CI matrix, translation build

| | |
|---|---|
| Repository | `ha-loxone-miniserver` (domain `loxone_miniserver`) |
| Branch | `wp/B.1-repo-bootstrap` off `main` (or the initial commit, see below) |
| Depends on | WP-A.1 (merged: `aioloxone` exists at `~/github/aioloxone` and builds) |
| Runs in parallel with | WP-A.2, WP-A.3, WP-A.8 (other repository) |
| Size | M (≈ 2 days) |
| Owner | **D2** HA floor (if unanswered: `2026.11.0`), **D3** organisation name (if unanswered: write `<org>` and list every place in the report), **D9** versioning (if unanswered: SemVer, start at `0.1.0`), **D10** brand artwork (if unanswered: ship the placeholder described below and say so) |

You work in a git worktree of the new, empty repository
`ha-loxone-miniserver`. If the repository has no commit yet, create the
first commit on `main` in the checkout itself (`git commit --allow-empty -m
"chore: initial commit"` plus the trailer below) and then cut the worktree:

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-B.1 -b wp/B.1-repo-bootstrap main
cd ~/github/wt/ha-loxone-miniserver-B.1
```

Read first (fork paths are relative to
`/Users/alexandergeeraerts/github/PyLoxone`, commit `d266d8e`):

- `docs/rework/prompts/README.md` (conventions §4, decisions §5, file ownership §2);
- `docs/rework/00-rework-proposal.md` §3, §4, §8 (name, trademark text);
- `docs/rework/research/07-platinum-gap-audit.md` §1, §3, §4 (brands), §7.3;
- `docs/rework/research/08-domain-switch-workplan.md` §1.2, §5 (HACS, brands, PyPI);
- `docs/rework/research/02-ha-best-practices.md` §2.4, §3, §6, §7 (checklist);
- `docs/rework/research/09-ai-coding-setup.md` §1.3, §8.2 (repository layout).

## Goal

A repository that every later B-WP can build on without touching shared
files at the same time:

1. A valid custom integration skeleton for `loxone_miniserver` that passes
   hassfest and the HACS action with no ignores, and loads in HA (it may
   only raise `ConfigEntryNotReady` for now).
2. A Python project managed by `uv`, with ruff (py314), mypy `--strict`,
   pytest on the real `hass` fixture, and coverage reporting.
3. CI: tests on the HA floor, latest stable and beta; hassfest; HACS
   action; ruff; mypy; the coverage gate (wired here, enforced by B.2).
4. **Conflict-free translations and icons**: per-area source fragments and
   a generator, so 20 parallel platform WPs never edit the same JSON.
5. The project files: README with the trademark disclaimer, LICENSE,
   NOTICE, CHANGELOG, LIVE-CHECKS.md (entity-level fork checks ported),
   SECURITY.md, CONTRIBUTING.md, the agent files.

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/manifest.json` (keys to keep, the `group`
  dependency and `websockets`/`pycryptodome` requirements to **drop**).
- `hacs.json` (`name`, `country` to drop, `homeassistant` to raise to D2).
- `.github/workflows/ci.yaml`, `hassfest.yaml`, `validate.yaml`,
  `release.yaml` (structure only; the new CI is uv-based).
- `pytest.ini` (`asyncio_mode`, the coverage ratchet comment at `:11-16`).
- `custom_components/loxone/translations/{en,de,cs}.json` (only as the
  list of sections that exist: `config`, `options`, `entity`, `services`
  `:100`, `issues` `:174`; do not copy strings yet, platform WPs do).
- `docs/review/LIVE-MINISERVER-CHECKS.md`: the entity-level checks
  (#1–#7, #13, #14, #16–#19, #21–#34 and the 2026-09 resolved entries).
  Protocol-level checks (#8–#12, #15, #20) go to the library (A.1).
- `tests/test_docs_readme.py` (idea for a headings test; B.2 builds it).

### Research

- R7 §4: the `brand/` rules (`icon.png` 256×256 required, `icon@2x.png`
  512×512, `logo.png` landscape shortest side 128–256, `logo@2x.png`,
  `dark_*` only if needed; PNG, transparent, trimmed, no HA or Loxone
  branding, no symlinks).
- R7 §3: the documentation template order for `docs/integration.md`.
- R8 §1.2: `hacs.json` changes; R8 §5: `hacs/default` requirements.
- R2 §6: release and distribution; R2 §3: test harness and CI matrix.

### Code from earlier WPs

- `~/github/aioloxone` (A.1): package name `aioloxone`, `src/` layout,
  version `0.0.1` or later. No API is used yet.

## Deliverables

- `custom_components/loxone_miniserver/manifest.json`:
  `domain` `loxone_miniserver`, `name` `Loxone Miniserver`,
  `integration_type` `hub`, `iot_class` `local_push`, `config_flow` true,
  `dhcp` `[{"macaddress": "504F94*"}]` (add `EEE000*` only behind a
  comment in `docs/decisions/B.1-dhcp-matchers.md`: Gen 1 using that OUI is
  [I], R4 §2.2), `loggers` `["custom_components.loxone_miniserver",
  "aioloxone"]`, `requirements` `["aioloxone==<A.1 version>"]`,
  `codeowners` `["@alxzndr"]`, `documentation`, `issue_tracker`,
  `version`, `categories` `["hubs_protocols.building_automation"]`. No
  `dependencies`. `quality_scale` is informational only for custom
  integrations (the loader forces `custom`, R7 §1): set `"platinum"` only
  when B.30 confirms; leave it out now.
- `custom_components/loxone_miniserver/__init__.py`: `async_setup`
  (returns True), `async_setup_entry` that raises `ConfigEntryNotReady`
  with a translation key (`not_implemented`), `async_unload_entry`. B.3
  replaces both.
- `custom_components/loxone_miniserver/const.py`: `DOMAIN`,
  `LEGACY_DOMAIN = "loxone"`, `MANUFACTURER = "Loxone"`. Append-only for
  later WPs.
- `custom_components/loxone_miniserver/config_flow.py`: a minimal
  `ConfigFlow` with `VERSION = 1`, `MINOR_VERSION = 1` and an empty user
  step that aborts `not_implemented` (hassfest needs the module; B.4
  replaces it).
- `hacs.json`: `{"name": "Loxone Miniserver", "homeassistant": "<D2>",
  "zip_release": true, "filename": "loxone_miniserver.zip"}`; no
  `country`.
- `custom_components/loxone_miniserver/brand/`: `icon.png`,
  `icon@2x.png`, `logo.png`, `logo@2x.png` generated by
  `scripts/make_placeholder_brand.py` (a plain geometric mark in a neutral
  colour, original, no text that imitates Loxone, no green) so the
  Marketplace `brands` check passes. `docs/brand.md` states the size rules
  and that the owner replaces the art (D10). Write PNGs without new
  dependencies (`zlib` + `struct`), or with `uvx pillow` at dev time only.
- **Translation and icon build** (README §2 file ownership):
  - `strings/<lang>/<area>.json` for `lang` in `en`, `de`, `nl`, `cs` and
    `area` in: `config`, `options`, `exceptions`, `issues`, `services`,
    `entry`, `light`, `scene`, `cover`, `climate`, `fan`, `sensor`,
    `energy`, `binary_sensor`, `switch`, `button`, `event`, `select`,
    `number`, `text`, `alarm_control_panel`, `media_player`, `camera`,
    `image`, `weather`, `lock`, `valve`, `health`, `dynamic`,
    `unsupported`, `value_links`, `diagnostics`, `takeover`. Each fragment
    holds a partial tree in HA's translation schema (for example
    `{"entity": {"light": {...}}}`); start every fragment as `{}`.
  - `icons/<area>.json`, same area list, partial `icons.json` trees.
  - `scripts/build_strings.py`: deep-merges the fragments per language into
    `custom_components/loxone_miniserver/translations/<lang>.json` and the
    icon fragments into `icons.json`, sorted keys, 2-space indent, trailing
    newline; **fails on a key defined in two fragments**; `--check` exits 1
    when a generated file differs. A language may lack keys (HA falls back
    to English); B.30 makes de/nl/cs complete.
- `pyproject.toml` (uv; not a distributable package): `requires-python
  ">=3.14"`; dev dependencies `pytest-homeassistant-custom-component` pinned
  to the release that matches the D2 floor (today `0.13.375` tracks
  2026.11.0b0; pin the newest available for the floor and write the
  mapping in `docs/development.md`), `syrupy`, `pytest-cov`, `freezegun`,
  `mypy`, `ruff`; `[tool.uv.sources] aioloxone = { path = "../aioloxone",
  editable = true }` (a worktree resolves `../aioloxone` relative to the
  project; document that the main checkout lives at `~/github/aioloxone`
  and add `scripts/link-aioloxone.sh` that rewrites the path for a
  worktree if needed); ruff `target-version = "py314"`, rule set `ALL`
  minus documented ignores; mypy `strict = true` for
  `custom_components` and `tests`; pytest `asyncio_mode = "auto"`,
  `--cov=custom_components/loxone_miniserver --cov-report=json
  --cov-report=term-missing:skip-covered`, `testpaths = ["tests"]`.
  **Never** add `pytest-home-assistant` next to phcc (R2 §3).
- `uv.lock` committed.
- `tests/conftest.py`: only `enable_custom_integrations` (autouse) and a
  smoke test fixture; B.3 adds the harness. `tests/test_bootstrap.py`:
  manifest keys, `hacs.json` keys, the integration loads
  (`async_setup_component`), `build_strings --check` clean, brand PNG
  headers have the right sizes.
- `.github/workflows/ci.yml`: jobs `lint` (ruff check/format, mypy,
  `build_strings --check`), `test` matrix `ha: [floor, latest]` (phcc pin
  overridden per job with `uv add --dev` into a throwaway lock, or a
  `requirements-ha-<v>.txt` per row; pick one and document it in
  `docs/development.md`), `test-beta` on a weekly schedule plus manual
  dispatch, `continue-on-error: true`; `hassfest`
  (`home-assistant/actions/hassfest@master`); `hacs`
  (`hacs/action@main`, `category: integration`, no `ignore`); `coverage`
  uploads `coverage.json` as an artifact (B.2 adds the gate script).
  `aioloxone` in CI: check out `<org>/aioloxone` next to the project at the
  pinned tag, or at `main` until 0.1.0 exists; document the switch-over.
- `.github/workflows/release.yml`: on a published GitHub release, check
  tag == `manifest.json` `version`, zip `custom_components/loxone_miniserver`
  as `loxone_miniserver.zip`, attach it. Nothing else publishes.
- `README.md`: tagline "Loxone Miniserver for Home Assistant", the
  disclaimer from proposal §8 verbatim ("Loxone and Miniserver are
  trademarks of Loxone Electronics GmbH. This project is not affiliated
  with, endorsed by or supported by Loxone."), install as a custom
  repository, a "work in progress, not for production" banner, credits
  to PyLoxone and Joachim Dehli.
- `LICENSE` (Apache-2.0), `NOTICE` (credits JoDehli/PyLoxone, Copyright
  2019–2026 Joachim Dehli and contributors, Apache-2.0; and the HA core
  skills if the agent files vendor them, R9 §8.2), `SECURITY.md`,
  `CONTRIBUTING.md` (DCO, `prek install`, `uv run pytest`, the Windows
  symlink note for `.claude/skills`, the real-`hass` test policy),
  `CHANGELOG.md` (Keep a Changelog, `## Unreleased`).
- `LIVE-CHECKS.md`: format from README §4.5; ported fork entries as
  `F#<n>` with their current status (open / resolved / confirmed) and a
  pointer to the B-WP that will own them (light F#29/F#30/F#13, cover
  F#34, fan F#2/F#3, climate F#4/F#26/F#27/F#32, media F#5–F#7/F#14, …).
- `docs/integration.md`: the R7 §3 template headings in order, each with
  "TODO (WP-x)" naming the WP that fills it (C.9 completes).
  `docs/development.md`: the commands from README §4.6, the three local HA
  venvs and the `PYTHONPATH` trick, Docker hassfest.
- `.pre-commit-config.yaml` for `prek`: ruff, ruff-format, mypy,
  `build_strings --check`, gitleaks.
- `.gitignore`: `CLAUDE.local.md`, `AGENTS.override.md`, `.hermes.md`,
  `HERMES.md`, `.env*`, `coverage.json`, `.venv/`.
- Agent files: copy the tree under
  `/Users/alexandergeeraerts/github/PyLoxone/docs/rework/agent-files/ha-loxone-miniserver/`
  verbatim into the repository root (`AGENTS.md`, `CLAUDE.md`,
  `.agents/skills/…`, `.claude/…`, `.github/…`). Copy, do not read for
  content, do not edit. Keep `.claude/skills` a relative symlink if the
  source has one. If the folder does not exist, copy nothing, do not write
  substitutes, and say so in the report.
- `docs/decisions/B.1-dhcp-matchers.md`, `docs/decisions/B.1-ha-floor.md`
  (D2 answer or the default used), `docs/decisions/B.1-versioning.md`.

## Semantics and evidence

| Rule | Tag | Source | Where | Live check |
|---|---|---|---|---|
| Custom integrations cannot claim a tier; `quality_scale` in the manifest only adds a codeowners check at silver+ | [O] core code | R7 §1 (`loader.py:976-981`, `hassfest/manifest.py`) | manifest | – |
| hassfest does not read a custom `quality_scale.yaml` | [O] core code | R7 §1, §8.6 | B.2 builds the substitute | – |
| `brand/icon.png` 256² is required by the Marketplace `brands` check | [D] HA docs | R7 §4 | `brand/` | – |
| Marketplace refuses a second repository owning an installed domain | [O] core code | R8 §0, §5 | domain choice | – |
| OUI `50:4F:94` is Loxone; Gen 1 may use `EE:E0:00` | [O] / [I] | R4 §2.2 | `dhcp` | `LC-B.1-1`: owner reads the house Miniserver's MAC prefix from the router (ipscope, read-only) |
| `categories` missing → HACS action warns | [D] | R7 §4, R2 §2.11 | manifest | – |

## Tests

- `tests/test_bootstrap.py` as above, on the real `hass` fixture.
- `scripts/build_strings.py` unit tests in `tests/test_build_strings.py`:
  merge of two fragments, duplicate key → error, `--check` detects drift.
- **Non-vacuity proof:** (1) put the same key into two fragments, run the
  duplicate test, see it fail-as-expected flip; (2) hand-edit
  `translations/en.json`, see `--check` fail; (3) write a 255×255
  `icon.png`, see the brand-size test fail. Restore each; record commands
  and failing test names in the commit bodies.

## Documentation

- `CHANGELOG.md` `## Unreleased`: "Repository created" in prose voice.
- `LIVE-CHECKS.md` with the ported entries and `LC-B.1-1`.
- `docs/integration.md`, `docs/development.md`, `docs/brand.md`, the
  three ADRs.

## Out of scope

Any entity, the connection, the real config flow (B.3, B.4), the
quality-scale file and self-checks (B.2), the docs site (C.9), the
release to PyPI (A.1/C.10).

## Rules

- Do not push, tag, publish or open anything on GitHub; never contact the
  Miniserver or the owner's Home Assistant; never use `mcp__loxone__*`.
- No dependency beyond those listed; `aioloxone` is the only runtime
  requirement.
- ruff targets py314 in this repository on purpose (README §4.3.9).
- Small commits (`chore: …`, `build: …`, `ci: …`, `docs: …`), no
  `Signed-off-by`, each ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```

## Verification

```
uv sync --locked
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/build_strings.py --check
L=~/github/aioloxone/src
D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q          # HA 2026.11.0b0
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q            # HA 2026.9.1, only if D2 floor <= 2026.9
PYTHONPATH=$L:. /Users/alexandergeeraerts/github/PyLoxone/.venv/bin/python -m pytest -q   # HA 2026.8.1, only if D2 floor <= 2026.8
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest   # if Docker runs
```

Check whether the two older venvs have `syrupy` and `pytest-cov`; write
what is missing into `docs/development.md` (do not install into them;
they are shared with the fork).

## Report

README §4.8, plus: the D2/D3/D9/D10 answers used, the phcc version pinned
and the HA version it tracks, hassfest and HACS results (local or "CI
only"), whether the agent files were present and copied, every `<org>`
placeholder left.
