# WP-G.4: Blocking gate that a lane cannot steer

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/G.4-gate-hardening` off `main` |
| Depends on | nothing |
| Runs in parallel with | WP-G.1, WP-G.2 |
| Size | S (≈ 0.5 day) |
| Merge before R.3 | recommended, **not blocking** (the reviewer reproduces the gate), but it **must merge before owner patch 16 is applied**, which puts `scripts/provenance/` on the owner-only list |
| Protected files | none today (`scripts/provenance/` is edited directly) |
| Session | **without** `CLEAN_ROOM` (the tests build a reference corpus); read no reference source |

```
R=~/github/aioloxone
git -C $R worktree add $R/.wt/G.4 -b wp/G.4-gate-hardening main
cd $R/.wt/G.4
```

Read first: `scripts/provenance/run_gate.sh`, `similarity.py` (summary), `tests/provenance/test_run_gate.py`, RUN-R.3 gate block, FINDINGS.md G-11.

## Goal
In blocking mode the gate ignores every flag or environment variable a lane could use to soften
it. A scan that skipped a configured reference never reads as "ran".

## Findings
G-11: a citation-free re-derived body exits 0 when `--prerewrite` is absent, set to `HEAD`, or
followed by `--report-only`; a reference skipped under `PROVENANCE_ALLOW_MISSING_REFS=1` is
summarised `ran, flagged 0`; an unresolvable `AILOXONE_REFERENCE_CURRENT` is skipped silently in
blocking mode.

## Deliverables
1. `run_gate.sh`:
   - `--blocking` is sticky; a later `--report-only` is an error (exit 2).
   - In blocking mode `--prerewrite` is required. It must equal `docs/provenance/prerewrite-rev` (new file, `7de6aed`) or `$R3_PREREWRITE`, and must contain every target's path as it stood before R.3, or the target is new; otherwise exit 2.
   - The summary prints `ran (k of n refs)` and lists the skipped refs. Any skipped configured ref fails blocking mode, unless `PROVENANCE_ALLOW_MISSING_REFS=1` comes from the host environment; the run then prints that it was set (the guard denies the name on the command line, WP-G.3).
2. `run_gate.sh --help` and RUN-R.3's gate block stay identical (the existing test).

## Tests
- `tests/provenance/test_run_gate.py`, on a synthetic corpus (git env scrubbed): one row per G-11 evidence line, each failing on `main` and passing after the change (non-vacuity, pasted).
- A clean rebuild still exits 0; an interface-only body still exits 0 (L-1 stays fixed).

## Out of scope
Guard rules; CI wiring (patch 11 stays as is); thresholds and the allow-list content.

## Rules
- Read no reference source and no `legacy/` content.
- No live Miniserver or Home Assistant; no `mcp__loxone__*`.
- Never push, tag or publish; no AI attribution trailers; no agent `Signed-off-by`.
- No reference to the reference implementation beyond the variables provenance tooling already uses.

## Verification
```
uv run pytest tests/provenance -q && uv run prek run --all-files
uv run scripts/provenance/run_gate.sh --help | head -20
```

## Report
`docs/rework/reports/WP-G.4.md`: before/after for each G-11 line, and the test ids.
