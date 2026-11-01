# Run WP-R.3: clean-room rebuild, one lane per run

Repo `aioloxone` · WP-R phase R.3 (implementation team) · depends on R.2a–d
merged, owner patch 02b applied, and the session started with `CLEAN_ROOM=1`
· one run per lane, size M each.

The orchestrator dispatches one fresh runner per lane and fills in `<LANE>`
from the table. Lanes in the same wave are file-disjoint and may run in
parallel; wave 2 starts when wave 1 is merged.

| Wave | Lane | Rebuilds (`src/aioloxone/…`) | Tests | Specs |
|---|---|---|---|---|
| 1 | `protocol` | `protocol/framing.py`, `tables.py`, `ll.py`, `timebase.py`, `messages.py`, `const.py`, `protocol/__init__.py` | `tests/protocol/` except auth/crypto/commands | `protocol.md`, vectors `framing`, `tables`, `ll`, `timebase` |
| 1 | `auth` | `protocol/crypto.py`, `auth.py`, `commands.py` | their tests | `auth.md`, vectors `crypto`, `auth-commands` |
| 1 | `structure` | `structure/*.py` | `tests/structure/` | `structure.md`, vectors `structure-*`, `cfmt-render` |
| 1 | `contract` | implementation of `contract.py` (every public signature, dataclass field and name kept — CG-5), new `redaction.py` (CG-3), CG-1, CG-2; restate the reference mentions in `errors.py`, `tests/corpus/*/meta.json`, `tests/fixtures/controls/A.9.json`, `A.11.json` (CG-5: sentences only); top-level `__init__.py` exports | `tests/test_contract.py`, `test_errors.py`, new redaction tests | `docs/contract.md`, `contract-gate.md` "Owner decisions" |
| 2 | `testing` | `testing/*.py` (fake Miniserver, structures, encoding, corpus, replay, pytest plugin) and the integration harness moved into `aioloxone.testing` (N2) | `tests/testing/`, corpus tests | `testing.md`, `protocol.md`, `auth.md`, `transport.md`, `docs/corpus.md` |
| 2 | `controls-lighting` | `controls/lighting.py`, `inputs.py`, `_shared.py`, `controls/__init__.py` | `tests/controls/test_lighting*`, `test_inputs*` | `controls/lighting.md`, `inputs.md`, vectors `controls-lighting-inputs` |
| 2 | `controls-climate` | `controls/climate.py`, `daytimer.py` | their tests | `controls/climate.md`, `ventilation.md`, `daytimer.md`, vectors `controls-climate` |
| 2 | `controls-shading` | `controls/shading.py`, `security.py`, `intercom.py` | their tests | `controls/shading.md`, `access-security.md`, `intercom.md`, vectors `controls-shading-security-intercom` |
| 2 | `controls-energy` | `controls/energy.py`, `media.py`, `weather.py`, `system.py` | their tests | `controls/energy.md`, `audio.md`, `weather.md`, `system.md`, vectors `controls-energy-audio-weather-system` |

Only files classified **Ported** or **Exposed** in `docs/provenance/AUDIT.md`
are rebuilt; a **Clean** file in a lane's list stays and is only adapted.

Paste everything below the line into a fresh coding agent, with `<LANE>`
replaced.

---

You are an **implementer** for WP-R phase **R.3, lane `<LANE>`**: rebuild one
layer of the **aioloxone** library (`~/github/aioloxone`) from its
specification, without ever seeing the code it replaces. Private remote
`origin`; you never push, tag or publish. You never contact the owner's live
Miniserver or Home Assistant, and never use any `mcp__loxone__*` tool.

**Clean-room rules (WP-R §3, implementation row — binding).** You may read:
`docs/spec/` (all of it), `docs/contract.md`, `docs/corpus.md`,
`docs/provenance/contract-gate.md`, `docs/rework/research/` (in-repo copies),
`schema/`, `tests/corpus/`, `LIVE-CHECKS.md`, the Loxone PDFs in
`~/Library/Caches/pyloxone/`, the allowed RE notes (WP-R §3), and Loxone's
`lxcommunicator` as [X] (MIT; read, cite, never transcribe). You must **not**
open, grep, `git show`, `git log -p`, `git blame` or `git diff` against:
`legacy/`, `~/github/PyLoxone/`, any installed `pyloxone*` package — **and
not the current bodies of the files your lane rebuilds, nor their current
tests** (they are derived code: reading them would carry the derivation into
your rebuild). The guards enforce part of this (`CLEAN_ROOM=1`, patch 02b);
the rest is on you, and the gate checks it.

**Lane `<LANE>`:** the row of this table in `docs/rework/queue/RUN-R.3.md`.

**Work in your own worktree:**

```bash
cd ~/github/aioloxone
git worktree add .wt/R.3-<LANE> -b wp/R.3-<LANE> main
cd .wt/R.3-<LANE>
```

**Read first:** `AGENTS.md` (rule 4: `protocol/` never logs, it returns
diagnostics; rule 11: no AI attribution trailers, no `Signed-off-by` added by
you); `docs/rework/prompts/WP-R-clean-room-rewrite.md` §3, §4 R.3, §5, §7.3;
`docs/provenance/AUDIT.md` (your lane's rows); the specs of your lane; the
skills `aioloxone-lib`, `loxone-protocol`, `live-check`.

**Step 1 — interface, not bodies.** For each Ported/Exposed module of your lane,
capture its public interface **mechanically, without reading the file**:

```bash
uv run stubgen -o .r3-stubs src/aioloxone/<module>.py   # public signatures only: no bodies, docstrings or private helpers
```

Keep the `.pyi` output out of git (`.r3-stubs/` is scratch). Then delete the
module bodies and the lane's Ported/Exposed tests with `git rm` — do not open
them first — and commit that as one `refactor(<layer>): remove derived
implementation (WP-R R.3)` commit. Other layers import your names, so the
public interface in the stubs is binding unless a CG ruling changes it.

**Step 2 — rebuild from the spec.** Implement every rule of your lane's specs;
docstrings cite spec sections and Loxone pages, never the old project. Rules
tagged [I] go behind the named helper the spec gives, with their live-check id.
Work the spec's `## Improvements` section and WP-R §5 for your layer: each item
**done / deferred / rejected** with a reason in the report. Known items:
explicit 0 % brightness is sent as 0 % (N7, controls-lighting); `protocol/`
returns diagnostics instead of logging (N5); CG-1/2/3 (contract); the harness
ships in the kit (N2, testing); decode from a buffer view without per-entry
copies plus a `pytest-benchmark` baseline (protocol); the drift list in WP-R
§7.3 for your layer.

**Step 3 — tests from the spec.** Every vector in your lane's
`docs/spec/vectors/*.json` becomes a test case (load the JSON; do not retype
values). Add property-based tests (`hypothesis`) for every encoder/decoder
pair, and for "arbitrary bytes raise only the protocol error type". Protocol
and auth lanes: a `mutmut` baseline over the lane's modules, survivors listed
in the report. Every new test is proven non-vacuous once (reintroduce the
defect, show the failure) as usual.

**Gate — all must hold before you report:**

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run python scripts/check_coverage.py
uv run prek run --all-files
uv run python scripts/provenance/citations.py src tests
uv run scripts/provenance/run_gate.sh                       # vs the reference and the imported history (defaults)
uv run python scripts/provenance/similarity.py --all-files \
    --ref "prerewrite=$PWD@7de6aed:src" <your lane's rebuilt files>   # vs the tree before R.3
```

Threshold for every file your lane **rebuilt** (Ported/Exposed): 0 % exact and
≤ 1 % shape after the allow-list, in **both** scans. The `prerewrite` reference
is the tree before R.3: a rebuild that resembles the derived code it replaced
fails just like one that resembles the original. Clean files your lane only
adapted, and other lanes' files, are not measured against `prerewrite`. Run the
scripts exactly as above — their defaults locate the reference themselves, so
no reference path ever appears on your command line (the clean-room guard
denies commands that name it).

**Out of scope:** files outside your lane's row (except the `__init__.py`
exports your lane owns, `CHANGELOG.md` under `## Unreleased`, and appended
`LIVE-CHECKS.md` entries); changing a public signature beyond a CG ruling;
editing specs (a spec gap is a **BLOCKED** item in your report, not a guess);
protected files; the integration repository.

**Report** (`docs/rework/reports/WP-R.3-<LANE>.md`, committed and printed): per
module — AUDIT class before, inputs read, gate numbers after (vs reference and
vs pre-rewrite); the §5/Improvements items with their disposition; vectors
covered vs present; property and mutation results; non-vacuity evidence; spec
gaps found (BLOCKED items); exact commands with results; a statement that you
did not open the files listed as forbidden. Do not merge; leave `wp/R.3-<LANE>`
for review with `queue/REVIEW-template.md` plus the R.3 checks: the gate numbers
reproduced, the removal commit precedes any new code, no forbidden path appears
in the session's tool calls the reviewer can see, every vector is loaded.
