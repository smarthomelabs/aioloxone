# WP-H.3: The blocking gate runs outside the lane, on inputs the lane cannot touch

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/H.3-gate-outside-the-lane` off `main` |
| Depends on | WP-H.2 merged (lane repositories and `LANE.json`) |
| Runs in parallel with | WP-H.4, WP-H.5 |
| Size | M (≈ 1 day) |
| Merge before R.3 | **yes** — closes A-6, A-7 |
| Role | gate/orchestrator tooling, run **without** `CLEAN_ROOM` |

## Goal

Today `scripts/r3/gate.sh` runs the **lane's** `run_gate.sh`, reads the prerewrite pin
from the lane's HEAD and the target list from the lane's `.r3-targets`. The red team
rewrote all three from inside a lane and got `gate: pass` (A-6, A-7). After this package
the gate is the orchestrator's code, run from the orchestrator's `aioloxone` checkout,
on the lane's *imported branch*, with the pin and targets taken from dispatch's own
records.

## Findings carried

- **A-6** — lane removes `protected-paths.txt`, rewrites `docs/provenance/prerewrite-rev`
  and `scripts/provenance/run_gate.sh`, commits; `dispatch.sh --gate` prints
  `--prerewrite HEAD` and `gate: pass`.
- **A-7** — `.r3-targets` is unprotected: delete, replace or rewrite it, and the gate
  scans what the lane chose.

## Deliverables

1. `scripts/r3/gate.sh <lane>`:
   - runs `scripts/provenance/run_gate.sh --blocking` **from the orchestrator's
     checkout** (its own `main`), never a file from the lane or the imported branch;
   - targets = the lane row's paths from the orchestrator's `RUN-R.3.md` lane table, read
     from the orchestrator's tree (and cross-checked with `LANE.json` from WP-H.2, which
     the orchestrator wrote); a mismatch refuses;
   - prerewrite pin = `docs/provenance/prerewrite-rev` read from the orchestrator's
     `main`, never from the lane; a pin that is not an ancestor of `main` refuses;
   - scans the lane's *imported* branch (`wp/R.3-<lane>`, WP-H.2's `import-lane.sh`) in
     a detached worktree the orchestrator creates under `.wt/gate-<lane>` and removes
     afterwards;
   - fails closed on any missing input (no pin, no targets, no reference corpus).
2. Remove `.r3-targets` from the lane contract; if a lane needs to see its targets, it
   reads them from `LANE.json` (read-only, WP-H.2).
3. `docs/rework/queue/RUN-R.3.md` §Gate: the orchestrator's gate step, in this shape;
   `REVIEW-template.md`'s R.3 checks point at the gate output, not at the lane's own run.

## Tests and non-vacuity

`tests/r3/test_gate_inputs.py` on a synthetic repository under `tmp_path`:
- a lane branch that edits `run_gate.sh`, `prerewrite-rev` and `protected-paths.txt`
  still gets the orchestrator's verdict (a planted re-derived body fails);
- the A-6 sequence from the red-team report, replayed, now fails the gate (record it);
- a missing pin or target list refuses (exit ≠ 0).

## Out of scope

The lane repository (WP-H.2), guard rules (WP-H.5), the R.3 lanes.

## Rules

Gate role, no `CLEAN_ROOM`. Protected files only as owner patches. Scrub `GIT_*` before
creating scratch repositories. Small conventional commits; no AI attribution trailers, no
agent `Signed-off-by`. Never push.

## Verification

```bash
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run prek run --all-files
```

## Report

`docs/rework/reports/WP-H.3.md`: the gate's inputs and where each comes from, the A-6/A-7
replays before and after, non-vacuity runs, and the RUN-R.3 diff.
