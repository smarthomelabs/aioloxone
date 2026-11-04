# WP-H.1: Apply the owner's CG-G10 ruling to the contract and the interface snapshot

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/H.1-apply-cg-g10-ruling` off `main` |
| Depends on | the owner ruling recorded in `docs/spec/contract-pending.md` § "Owner ruling (2026-11-04)" |
| Runs in parallel with | nothing that edits `docs/contract.md`, `schema/` or `docs/provenance/interface/` |
| Size | S–M (≈ ½–1 day; mechanical, but every line is a contract line) |
| Merge before R.3 | **yes** — the first lane must read a contract and a snapshot that agree with the specs |
| Role | **gate**, not clean room: run without `CLEAN_ROOM`; you edit contract and snapshot text, never `src/` |

## Goal

After this package `docs/contract.md`, `schema/contract-v1.json` and
`docs/provenance/interface/**` say exactly what the owner ruled, so an R.3 lane
that builds to the specs passes `interface_check.py` and reads one truth.
`docs/spec/contract-pending.md` then shrinks to a record.

## The ruling

`docs/spec/contract-pending.md` § "Owner ruling (2026-11-04)": every CG-G10 item
at its default; contract v1 is unreleased (meaning changes land as v1
corrections); CG-G10-11's `structure_check_interval` stays on hold.

## Deliverables

1. **`docs/contract.md`** — for each CG-G10-1 … CG-G10-14 section in
   `contract-pending.md`, paste its *Proposed contract text* verbatim at the
   location the section names. Where a section offers alternatives, take the one
   its default names. CG-G10-11: carry the accepted items, leave
   `structure_check_interval` out and say "on hold (LC-F.12-4)" in one sentence.
   Record v1 as unreleased in §Versioning (one sentence, citing the ruling).
2. **`schema/contract-v1.json`** — the optional properties CG-G10-9 and CG-G10-10
   name (`token_rights`, `client_uuid`), and anything else a section names;
   `tests/test_schema.py` and the corpus tests stay green.
3. **`docs/provenance/interface/**`** — apply CG-G10-12's ruling column row by row
   to the `.pyi` snapshot files: regenerated shapes (`analog_value -> float | None`,
   mood ids as `str`, `is_writable` with its connection-side keyword,
   `user_rights: int | tuple[str, ...]`, …), kept-and-deprecated names stay, and the
   new names of the last row are added where the contract now defines them. Edit
   the snapshot by hand from the ruling; `interface_snapshot.py --write` regenerates
   from today's derived code and would undo the ruling, so do **not** run it with
   `--write`. Note in `docs/provenance/interface/README.md` that the snapshot now
   carries the CG-G10-12 shapes, which R.3 lanes build to.
4. **`docs/spec/contract-pending.md`** — mark every section "**Applied** in
   `docs/contract.md` by WP-H.1 (<commit>)". Keep the text as the record; the
   *Interim rule* paragraphs stop binding once applied, so say that once at the top.
5. **`docs/spec/README.md` P-2** — one sentence: contract-pending items marked
   Applied no longer override `docs/contract.md`.

## Tests

- `uv run pytest` green, including `tests/test_contract.py`, `tests/test_schema.py`
  and the provenance tests.
- `uv run python scripts/provenance/interface_check.py` (as RUN-R.3 calls it)
  reports the CG-G10-12 rows as the expected shapes. It is expected to flag the
  current derived modules where they still carry the old shapes: list those
  rows in the report; R.3 rebuilds them.
- Non-vacuity: revert one snapshot row (e.g. `lcv2_mood_id` back to `-> int | None`)
  and show the check now agrees with the old code and disagrees with the spec;
  restore.

## Out of scope

`src/`, `tests/` beyond the contract and schema tests' expected values, the
specs other than the two files named above, protected files, the integration
repository.

## Rules

- You are the gate role: you may read the current code's interface (stubs), never
  copy derived bodies anywhere.
- Every pasted contract line is the proposed text verbatim; a needed wording
  change is a question in the report, not an edit.
- Small conventional commits (`docs(contract): …`, `docs(provenance): …`). No AI
  attribution trailers, no agent `Signed-off-by`. Never push.

## Verification

```bash
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run python scripts/check_coverage.py
uv run prek run --all-files
uv run python scripts/provenance/interface_check.py
```

## Report

`docs/rework/reports/WP-H.1.md`: per CG item the contract location changed, the
schema and snapshot rows changed, the interface-check output with the rows R.3
must rebuild, the non-vacuity run, and any wording question for the owner. Leave
the branch for review with `docs/rework/queue/REVIEW-template.md`.
