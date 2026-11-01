# Run WP-R.2c: Behaviour specification — controls (spec team)

Repo `aioloxone` · owner-held (not in QUEUE.md) · depends on R.1 merged ·
size M · started by the orchestrator after R.1. Runs in parallel with
R.2a and R.2b (file-disjoint: you write only `docs/spec/controls/` and
`docs/spec/vectors/controls*.json`).

Paste everything below the line into a fresh coding agent.

---

You are the **spec team** for phase **R.2c** of WP-R, the clean-room rewrite
of the Loxone Miniserver rework. Repository: **aioloxone**
(`~/github/aioloxone`), private remote `origin`; you never push, tag or
publish. You never contact the owner's live Miniserver or Home Assistant, and
never use any `mcp__loxone__*` tool.

**Your package:** per-control-family behaviour specs under
`docs/spec/controls/` plus language-neutral vectors
(`docs/spec/vectors/controls*.json`): for every Loxone control type the
merged library already models, the states and their decoding, the command
words and their exact wire form, value ranges and clamping rules — as
behaviour, with a non-code source per rule. An R.3 implementer who has never
seen the old code must be able to rebuild the controls layer from your specs
plus the clean inputs of WP-R §3 alone. Never write "as before": state the
rule.

**Your role (WP-R §3, spec-team row — binding):** you may read everything —
the old code (`~/github/PyLoxone` at `d266d8e`, `legacy/`), the Loxone PDFs,
the RE notes, live-check results, the research documents, the merged
`docs/controls/*.md` as fact input. What you **write** is prose and JSON
data only:

- Write only under `docs/spec/controls/`, plus
  `docs/spec/vectors/controls*.json`, append-only `LIVE-CHECKS.md` entries,
  and your report file.
- **No Python or other code files, anywhere** — not even a helper script.
  Throwaway shell commands (`python -c` with stdlib, `awk`) for computing
  values are fine; record them. Never take an expected value from the old
  project's virtualenv or tests.
- **No quoted code and no old-project identifiers.** No function/class/
  variable names, no `file.py:123` citations, no docstring text; the words
  `fork`, `PyLoxone`, `pyloxone`, `JoDehli`, `d266d8e`, `legacy` must not
  appear under `docs/spec/`. Gate:
  `uv run python scripts/provenance/citations.py docs/spec` prints nothing
  and `grep -rniE 'pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b'
  docs/spec/controls docs/spec/vectors/controls*.json` is empty. Loxone's
  own names — type names (`Jalousie`, `LightControllerV2`, `AudioZoneV2`),
  command words (`changeTo/`, `manualPosition/`, `override/{modeId}/...`),
  detail keys (`TWMin`, `TWMax`) — are protocol data: keep them, cite the
  *Structure File* v17 section (the text export in
  `~/Library/Caches/pyloxone/` is fine to cite by line range) or an
  observation.
- **Every rule has a non-code source**: **[D]** *Structure File* v17 (and
  v16 where older); **[O]** `LIVE-CHECKS.md` results (`LC-A.*`, `F#*`),
  recorded captures and corpus entries (shapes only, nothing copied out);
  **[R]** RE notes in `~/github/loxone-mac/docs/pyloxone/*.md` **except**
  `pyloxone-gaps.md`, `upstream-proposal.md`, `HANDOFF.md` (restate, tag
  [R]); **[X]** Loxone's own web client as behaviour reference, never
  transcribed. A rule whose only source is the old code is **[I]**: label
  it, name the helper shape for R.3, add a `LC-R.2c-<n>` entry — or drop it.
  Report the count per family and each disposition. **Old-code quirks are
  never requirements**: where behaviour was inherited only because the old
  code did it, either find a non-code source or mark [I]/drop.
- **State intended behaviour, not old defects**: e.g. "a digital input
  value of `"0"` is off; only the documented on-states are on" and "an
  explicit brightness of 0 % is sent as 0 %" (owner decision N7) — write the
  rule positively, no attribution to old code.
- Fixtures and vector samples are synthetic; no real names, serials, MACs,
  IPs, addresses or the owner's structure file (AGENTS.md rule 2).

**Work in your own worktree, never in the shared checkout:**

```bash
cd ~/github/aioloxone
git worktree add ~/github/wt/aioloxone-R.2c -b wp/R.2c-controls-spec main
cd ~/github/wt/aioloxone-R.2c
```

**Read first, in this order:**
1. `AGENTS.md` (hard rules override; rule 11 trailers; rule 2 secrets).
2. `docs/rework/prompts/WP-R-clean-room-rewrite.md` — whole package; §3 role,
   §4 "R.2" item 4, §5 mandate (5.1 is your core), §7.1 (N6, N7).
3. `docs/provenance/AUDIT.md`, `docs/provenance/contract-gate.md` (R.1).
4. `docs/controls/*.md`, `docs/contract.md` (command names are frozen
   interface), `LIVE-CHECKS.md` (the `LC-A.9-*` … `LC-A.12-*` families),
   skills `loxone-protocol`, `live-check`, `untrusted-input`,
   `docs/rework/prompts/README.md` §4 (incl. §4.5, house hardware inventory).

**Deliverables (all on your branch):**

1. `docs/spec/controls/<family>.md`, one per family, covering every control
   type the merged library models (families: lighting, inputs, shading,
   access+security, intercom, climate, ventilation, daytimer, energy,
   audio, weather, system — merge or split families only if a file would
   exceed ~600 lines). Per type: registered name; states with their uuid
   roles and decoding rules; commands with exact wire strings, argument
   ranges and encoding rules (percent-encoding where it applies — pending
   F#8, keep the rule named and open); value ranges and clamping (colour
   temperature clamped to the picker's `TWMin`/`TWMax`; brightness including
   the explicit-0 rule; cover position inversion per family; ventilation
   level model, no invented percent API); timestamps and unit conversions
   (NFC times, sunrise/sunset shapes); credential-bearing fields and what
   must never be serialised; presence/arm-state matrices where the type has
   them. Every rule tagged with its non-code source; every [I] behind a
   named helper shape with a `LC-R.2c-<n>` entry.
2. `docs/spec/vectors/controls*.json` — crisp-rule vectors, one file per
   group of families, using the R.2 convention: `{"vectors_version": 1,
   "layer": "controls", "note": "...", "cases": [{"id", "source", "given",
   "expect" | {"error": ...}}, ...]}`, JSON primitives only, bytes as
   lowercase hex. Command construction (control state + arguments → command
   string), position/percent inversion, packed-value encodings (e.g. the
   documented climate custom-temperature packing), timestamp conversions,
   clamping edges (0, boundary, beyond-range), decode matrices (arm states,
   digital on/off).
3. Each spec file ends with `## Improvements` (WP-R §5 for your layer,
   intended behaviour written out): the explicit-0 brightness rule (N7) and
   the sweep of every truthiness-sensitive numeric/string state rule you
   encountered in your families (§5.1 — list them per family); capability
   tables that R.3 must generate or pin so docs cannot drift (§5.3); the
   frozen public names (`command_timer`, `command_automatic` etc., per
   `docs/contract.md` and owner decision N6).
4. `LIVE-CHECKS.md`: one `LC-R.2c-<n>` per [I] rule (README §4.5 format),
   appended only; reference existing `LC-A.9-*`…`LC-A.12-*` entries when the
   question is the same instead of duplicating.
5. Report `docs/rework/reports/WP-R.2c.md`: per family — rule count per tag,
   old-code-only rules and their disposition, open [I] rules with live-check
   ids; the vector inventory with computation commands; the §5.1 truthiness
   sweep list; exact commands run; what R.3 needs first.

**Out of scope:** any file outside your deliverable list; all code, tests,
`docs/contract.md`, `schema/`, protected files; `CHANGELOG.md`; the
protocol/auth/structure specs (R.2a/R.2b); the integration repository; new
control types or features (§5.6 — spec what the merged library models, no
more).

**Before reporting, run the full verification; everything must be green:**

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q
uv run python scripts/check_coverage.py
uv run prek run --all-files
uv run python scripts/provenance/citations.py docs/spec
grep -rniE 'pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b' docs/spec/controls docs/spec/vectors/controls*.json
python3 -m json.tool --quiet docs/spec/vectors/controls*.json
```

**Report** (write `docs/rework/reports/WP-R.2c.md`, commit, print): as
above. Verify every commit hash you cite against `git log`. Do not merge;
leave `wp/R.2c-controls-spec` for review with `queue/REVIEW-template.md`
(R.2 adds the checks "no code, no old-project identifiers" and "every rule
has a non-code source").
