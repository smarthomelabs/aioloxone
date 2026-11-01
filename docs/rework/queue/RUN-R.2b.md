# Run WP-R.2b: Behaviour specification — structure model (spec team)

Repo `aioloxone` · owner-held (not in QUEUE.md) · depends on R.1 merged ·
size M · started by the orchestrator after R.1. Runs in parallel with
R.2a and R.2c (file-disjoint: you write only `docs/spec/structure.md`,
`docs/spec/vectors/structure*.json` and `docs/spec/vectors/cfmt*.json`).

Paste everything below the line into a fresh coding agent.

---

You are the **spec team** for phase **R.2b** of WP-R, the clean-room rewrite
of the Loxone Miniserver rework. Repository: **aioloxone**
(`~/github/aioloxone`), private remote `origin`; you never push, tag or
publish. You never contact the owner's live Miniserver or Home Assistant, and
never use any `mcp__loxone__*` tool.

**Your package:** the behaviour spec for the structure-file model —
`docs/spec/structure.md` plus language-neutral vectors — describing how a
Miniserver structure document (the `LoxAPP3.json` family, schema in
`schema/`, document in the Loxone *Structure File* v16/v17 documents) is
parsed once into a typed, read-only model: firmware normalisation, the
uuid index, units and `cfmt` formats, locks, credential-safety rules and the
structure diff. An R.3 implementer who has never seen the old code must be
able to rebuild the layer from your spec plus the clean inputs of WP-R §3
alone. Never write "as before": state the rule.

**Your role (WP-R §3, spec-team row — binding):** you may read everything —
the old code (`~/github/PyLoxone` at `d266d8e`, `legacy/`), the Loxone PDFs,
the RE notes, live-check results, the research documents, the merged
`docs/structure.md` and `docs/controls/` material as *fact input*. What you
**write** is prose and JSON data only:

- Write only `docs/spec/structure.md`,
  `docs/spec/vectors/structure*.json`, `docs/spec/vectors/cfmt*.json`,
  append-only `LIVE-CHECKS.md` entries, and your report file.
- **No Python or other code files, anywhere** — not even a helper script.
  Throwaway shell commands (`openssl`, `python -c` with stdlib, `awk`) are
  fine for computing values; record them. Never compute an expected value in
  the old project's virtualenv or copy one from its tests.
- **No quoted code and no old-project identifiers.** No function/class/
  variable names, no `file.py:123` citations, no docstring text; the words
  `fork`, `PyLoxone`, `pyloxone`, `JoDehli`, `d266d8e`, `legacy` must not
  appear in anything you write. Gate:
  `uv run python scripts/provenance/citations.py docs/spec` prints nothing
  and `grep -rniE 'pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b'
  docs/spec/structure.md docs/spec/vectors/structure*.json
  docs/spec/vectors/cfmt*.json` is empty. Loxone's own field names
  (`softwareVersion`, `JalousieLocks`, `restrictions`, `LastModified`, the
  `squareMeasureligh` spelling), type names and uuid rules are protocol
  data — keep them, cite the document page or an observation.
- **Every rule has a non-code source**: **[D]** Loxone *Structure File*
  v16/v17 (cite section; the text exports in `~/Library/Caches/pyloxone/`
  are fine to quote line ranges of) and *Communicating with the Miniserver*
  where parsing crosses the wire; **[O]** `LIVE-CHECKS.md` entries
  (`LC-*`/`F#*`), recorded captures in `tests/fixtures/recorded/` (shapes
  only), `tests/corpus/`; **[R]** RE notes in
  `~/github/loxone-mac/docs/pyloxone/*.md` **except** `pyloxone-gaps.md`,
  `upstream-proposal.md`, `HANDOFF.md` (restate anything needed, tagged [R]);
  **[X]** Loxone's own web client as a behaviour reference, never
  transcribed. A rule whose only source is the old code is **[I]**: label
  it, name the helper shape for R.3, add a `LC-R.2b-<n>` entry — or drop it.
  Report the count and each disposition.
- **Fixtures are synthetic.** Never copy the owner's real structure file or
  capture contents anywhere; invented uuids/values only, and no real names,
  serials, MACs, IPs or addresses (AGENTS.md rule 2).

**Work in your own worktree, never in the shared checkout:**

```bash
cd ~/github/aioloxone
git worktree add ~/github/wt/aioloxone-R.2b -b wp/R.2b-structure-spec main
cd ~/github/wt/aioloxone-R.2b
```

**Read first, in this order:**
1. `AGENTS.md` (hard rules override; rule 11 trailers; rule 2 secrets).
2. `docs/rework/prompts/WP-R-clean-room-rewrite.md` — whole package; §3 role,
   §4 "R.2" item 3, §5 mandate.
3. `docs/provenance/AUDIT.md`, `docs/provenance/contract-gate.md` (R.1).
4. `docs/structure.md`, `docs/contract.md`, `schema/`, `LIVE-CHECKS.md`
   (F#21, F#28, LC-A.8-* in particular), skills `loxone-protocol`,
   `live-check`, `untrusted-input`, `docs/rework/prompts/README.md` §4.

**Deliverables (all on your branch):**

1. `docs/spec/structure.md` — in prose, with tags and sources per rule:
   - Parsing contract: tolerant of unknown keys and missing sections; casing
     variants accepted (`lastModified`/`LastModified`, the documented
     `squareMeasureligh` spelling); the model is read-only and does not
     mutate its input; what is kept raw and excluded from equality/repr.
   - Firmware normalisation: `softwareVersion` string and list forms,
     non-numeric parts, the `majorVersion` interplay for Gen 2 classifications,
     the documented 11–15 reporting 8.x.y behaviour — state Gen rules and
     mark any residual doubt.
   - Index rules: uuid lookups, printable uuid form, which uuid kinds the
     token/target gate refuses (the state-kind half; the device-address half
     belongs to a later layer — say so).
   - Units and formats: the full unit table by category and `unitNumber`
     (temperature incl. the floor-heating carve-out, frequency, volume,
     power, energy `kWh`, percentage, illumination `W/m²`, longitude/
     latitude `°`, plain integers, time `s`/`min`/`h`/`d`), and the `cfmt`
     rendering rules; every table cell a rule with a [D] citation or an [I]
     with a live-check id (F#21 open).
   - Locks: `restrictions` as bit indices (F#28 open), `jLocked`/lock-state
     categories, the lock-capable type list, jalousie lock bits (manual /
     automatic / all), the operating-unit flag explicitly *not* used as a
     lock flag — all with the structure-file section citations.
   - Credential safety: which state kinds carry credentials (NFC code/tag/
     event states, text states feeding them) as one data-driven rule the
     rebuild must keep in a single place; what a shareable payload must drop
     (personal fields: serial number, project name, location, user names —
     the §5.2 redaction hook, recorded here as intended behaviour pending
     contract-gate item CG-3).
   - Structure diff: identity is the uuid, never the name; what counts as
     changed; the structure-changed event semantics from `docs/contract.md`
     restated as behaviour.
   - Rooms/sections/categories: the typed view the model must expose.
2. `docs/spec/vectors/structure*.json` and `docs/spec/vectors/cfmt*.json` —
   crisp-rule vectors with the R.2 convention (see `docs/spec/`'s sibling
   files if R.2a has landed; if not, use exactly this shape):
   `{"vectors_version": 1, "layer": "structure"|"cfmt", "note": "...",
   "cases": [{"id", "source", "given", "expect" | {"error": ...}}, ...]}`;
   bytes as lowercase hex, JSON primitives only. Firmware-string cases, unit
   lookups, `cfmt` renderings (each formatting string with sample values),
   restriction-bit decodes, jalousie-lock bit decodes, diff cases
   (synthetic mini-documents inline as `given`).
3. `docs/spec/structure.md` ends with `## Improvements` (WP-R §5 for this
   layer, intended behaviour written out): the single redaction hook of
   §5.2/CG-3 as the model contract; capability/unit tables generated or
   pinned by test so prose cannot drift (§5.3); no dead model fields;
   parse-once-and-share read-only model as a performance behaviour for the
   large-house baseline.
4. `LIVE-CHECKS.md`: one `LC-R.2b-<n>` entry per [I] rule (format per
   README §4.5), appended only; where an existing `LC-A.8-*`/F# entry already
   asks the question, name it instead of duplicating.
5. Report `docs/rework/reports/WP-R.2b.md`: rule count per tag; the
   old-code-only rules and their disposition; open [I] rules with live-check
   ids; the vector inventory with computation commands; exact commands run;
   what R.3 needs first.

**Out of scope:** any file outside your deliverable list; all code, tests,
`docs/contract.md`, `schema/` (read-only for you), protected files (patch
under `docs/provenance/owner-patches/` if truly needed); `CHANGELOG.md`; the
controls families (R.2c); the integration repository; removing `docs/
structure.md` or any earlier doc.

**Before reporting, run the full verification; everything must be green:**

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q
uv run python scripts/check_coverage.py
uv run prek run --all-files
uv run python scripts/provenance/citations.py docs/spec
grep -rniE 'pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b' docs/spec/structure.md docs/spec/vectors/structure*.json docs/spec/vectors/cfmt*.json
python3 -m json.tool --quiet docs/spec/vectors/structure*.json docs/spec/vectors/cfmt*.json
```

**Report** (write `docs/rework/reports/WP-R.2b.md`, commit, print): as above.
Verify every commit hash you cite against `git log`. Do not merge; leave
`wp/R.2b-structure-spec` for review with `queue/REVIEW-template.md` (R.2 adds
the checks "no code, no old-project identifiers" and "every rule has a
non-code source").
