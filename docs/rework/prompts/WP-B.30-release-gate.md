# WP-B.30: Release gate: parity, translations, coverage, quality scale

| | |
|---|---|
| Repository | `ha-loxone-miniserver` (reads the fork read-only) |
| Branch | `wp/B.30-release-gate` off `main` |
| Depends on | WP-B.6 to WP-B.29 merged (B.24 may be absent: post-1.0) |
| Runs in parallel with | C.4, C.5, C.6, C.9 (this WP owns `tests/parity/`, `strings/{de,nl,cs}/`, `quality_scale.yaml` flips listed below) |
| Size | M (≈ 2 days) |
| Owner | none (translation review by native speakers is welcome but not required; say which languages need it) |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-B.30 -b wp/B.30-release-gate main
cd ~/github/wt/ha-loxone-miniserver-B.30
```

Read first: `AGENTS.md`, `.agents/skills/ha-quality-scale/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`; in the fork
(`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/00-rework-proposal.md` §6 (phase 2 exit criterion: "every
unique id in `entity_names.json` reproduced; snapshots green on
min/latest/beta HA"); `docs/rework/research/08-domain-switch-workplan.md`
§2.1 (statistics residual risk: unit / state class must not change for
the same entity_id), §6 test 7; `docs/rework/research/07-platinum-gap-audit.md`
§5, §7; `docs/rework/prompts/WP-B.2-quality-scale-suite.md` (rule
ownership table).

## Goal

The phase-2 exit gate, made executable:

1. **Parity complete:** `tests/parity/pending/` is gone; every one of the
   fork's 110 snapshot records is reproduced with the same domain,
   entity_id, unique_id, `has_entity_name`, original name and
   disabled-by-default state. Any record that cannot be reproduced is in an
   explicit, reasoned exception list: the per-platform files
   `tests/parity/declared_exceptions/<platform>.yaml` defined by B.5
   (expected to be empty or hold only deliberate domain changes; each
   entry names the WP and the decision record), which C.7's takeover
   "not continued" list must equal.
2. **Extended contract:** for the same fixture, `unit_of_measurement`,
   `state_class`, `device_class` and `suggested_display_precision` equal
   what the fork produces, so a takeover never triggers the recorder's
   "units changed / state class removed" issues (R8 §2.1). Produce the
   fork's values by running the fork's own test harness read-only, and
   commit them as `tests/parity/entity_contract.json`. B.12 committed an
   energy-only subset as `tests/parity/energy_contract.json`: fold it into
   the new file (values must agree; a difference is a finding) and delete it.
3. **Translations complete** in `de`, `nl` and `cs` for every key in `en`
   (`build_strings.py` gains a `--require-complete` flag used by CI from
   now on); fork `de`/`cs` strings are reused where the meaning is
   unchanged; `nl` is new.
4. **Coverage:** every module > 95 %, flow and diagnostics modules 100 %;
   flip `test-coverage`.
5. **Quality scale:** flip `entity-category`, `entity-device-class`,
   `entity-disabled-by-default`, `entity-translations`,
   `exception-translations`, `icon-translations`, `strict-typing` after
   their B.2 checks pass; every rule is now `done` or `exempt` except the
   docs rules (C.9) and `dependency-transparency` (C.10). Add
   `"quality_scale": "platinum"` to the manifest only when those three
   groups are done (it is informational for custom integrations, R7 §1);
   otherwise leave it out and say so.
6. **CI matrix green** on the floor, latest and beta.

## Inputs

### Port from (fork at `d266d8e`, read-only)

- `tests/snapshots/entity_names.json` (already copied by B.5).
- `tests/test_entity_name_snapshot.py:20,102-130`: the generator,
  controlled by `LOXONE_ENTITY_SNAPSHOT_OUT`. To produce the extended
  contract, copy that test to the scratch directory, extend the record
  with `unit_of_measurement`, `state_class`, `device_class`,
  `options.sensor.suggested_display_precision` (from the entity registry
  and the state attributes), and run it **with the fork's venv against the
  fork's fixture** without modifying the fork:
  ```
  V=/Users/alexandergeeraerts/github/PyLoxone/.venv
  cd /Users/alexandergeeraerts/github/PyLoxone
  LOXONE_ENTITY_SNAPSHOT_OUT=/tmp/entity_contract.json \
    $V/bin/python -m pytest -q -p no:cacheprovider --rootdir=. <scratch>/test_entity_contract.py
  ```
  (adapt the path so pytest uses the fork's `tests/conftest.py`; if that
  needs the file inside `tests/`, use a temporary copy and delete it, and
  confirm `git -C /Users/alexandergeeraerts/github/PyLoxone status` is
  unchanged afterwards).
- `custom_components/loxone/translations/de.json`, `cs.json` (200 and 126
  lines): wording to reuse.

### Code from earlier WPs

B.5 `tests/parity/`, B.1 `scripts/build_strings.py`, B.2
`tests/test_quality_scale.py`, `scripts/check_coverage.py`, every
platform module.

## Deliverables

- `tests/parity/test_parity.py`: pending mechanism removed; asserts the
  directory is gone; exception list support; extended-contract assertions.
- `tests/parity/entity_contract.json` with a header field naming the fork
  commit and the command that produced it.
- `tests/parity/exceptions.json` (likely `[]`).
- `strings/de/*.json`, `strings/nl/*.json`, `strings/cs/*.json` complete;
  `scripts/build_strings.py --require-complete`; CI uses it.
- Any small test additions needed to push a module over 95 % (no
  `# pragma: no cover` except for `TYPE_CHECKING` blocks; each pragma
  needs a comment).
- `quality_scale.yaml` flips listed in Goal 5; manifest `quality_scale`
  per the rule above.
- `docs/release-gate.md`: the gate checklist with today's results
  (parity count, contract diffs, coverage table, CI run links left blank
  for the owner).

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Statistics are keyed by entity_id; a changed unit or state class raises recorder issues but loses no data | [O] core code | R8 §2.1 | extended contract | – |
| Unique ids verbatim (D16) | decision | R8 §3 | `unique_ids.py` | – |
| Intercom outputs were `switch` upstream and `button` in the fork; upstream ids cannot be continued | [O] | R8 §3 last paragraph | exception list only if the fork snapshot is affected (it is not: the fork already uses `button`) | – |

## Tests

- The parity and contract tests above; the translation completeness
  check; `check_coverage.py` strict.
- **Non-vacuity proof:** change one unit (`kWh` → `Wh`) in a meter
  description; rename one translation key in `de`; delete a test that
  carries a module over 95 %. Each must fail the gate; restore; record in
  commit bodies.

## Documentation

- `CHANGELOG.md` `## Unreleased`: "Translations for German, Dutch and
  Czech" and the parity statement, prose voice.
- `docs/release-gate.md`.

## Out of scope

Fixing platform behaviour beyond what parity requires (report gaps as
findings against the owning WP instead), the docs site (C.9), takeover
tests (C.7), the release (C.10).

## Rules

- Do not push, tag, publish or open anything on GitHub; never contact the
  Miniserver or the owner's Home Assistant; never use `mcp__loxone__*`.
- The fork stays unchanged (`git status` clean before and after).
- Machine translation is allowed; mark strings you are unsure of in the
  report, never leave English in a non-English file.
- Small commits (`test(parity): …`, `i18n: …`, `chore(quality-scale):
  …`), no `Signed-off-by`, each ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```

## Verification

```
uv sync --locked
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/build_strings.py --check --require-complete
uv run python scripts/check_coverage.py --report
L=~/github/aioloxone/src
D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q          # HA 2026.11.0b0 (beta row of the matrix)
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q            # HA 2026.9.1, only if D2 floor <= 2026.9
PYTHONPATH=$L:. /Users/alexandergeeraerts/github/PyLoxone/.venv/bin/python -m pytest -q   # HA 2026.8.1, only if D2 floor <= 2026.8
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest   # if Docker runs
git -C /Users/alexandergeeraerts/github/PyLoxone status --short   # must be unchanged
```

If HA 2026.11.x stable has shipped, create a throwaway venv for it in your
scratch directory (`uv venv` + phcc for that version) and run the suite
there too; report the version.

## Report

README §4.8, plus: parity numbers (110 reproduced / exceptions), every
contract difference found and which WP owns the fix, coverage table,
translation notes per language, quality-scale status of all 54 rules.
