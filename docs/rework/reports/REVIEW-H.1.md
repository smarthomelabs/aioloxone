# REVIEW-H.1 — wp/H.1-apply-cg-g10-ruling @ 1dc228d

| | |
|---|---|
| Reviewed | `wp/H.1-apply-cg-g10-ruling` @ `1dc228d` (off `main`, `main` merged at `147455a`), detached worktree `.wt/review-H.1` |
| Package | `docs/rework/prompts/WP-H.1-apply-cg-g10-ruling.md` |
| Report | `docs/rework/reports/WP-H.1.md` (claims re-measured, not trusted) |
| Reviewer | reviewer subagent, 2026-11-05; merge authority stays with the orchestrator |
| Verdict | **MERGE-CANDIDATE** — findings are `[NIT]`/`[INFO]` plus one `[NIT][PRE-EXISTING]` gate-tooling gap; nothing blocks |

## Findings (ranked)

1. `[NIT][PRE-EXISTING]` **blocking gate cannot go green for any package that touches
   `CHANGELOG.md`** — the queue-literal run (`run_gate.sh --blocking` over all 7 branch
   files, pinned `--prerewrite 7de6aed`) **exits 1** on `citations: ran, flagged 14`; all
   14 hits are released CHANGELOG history (`CHANGELOG.md:79,111,143,159,161,191,210,214`
   +4 more) citing the fork/PyLoxone — the audit trail `citations.py`'s own docstring
   says prose history keeps. Reproduced identically on `git show main:CHANGELOG.md`
   (11 matching lines on both sides; the branch's added lines scan **0 hits** —
   measured on the extracted `+`-lines), and the released CHANGELOG is protected
   against editing, so the package can neither avoid the target nor clean it. Every
   prior package that ran the blocking gate green excluded or never had a root
   CHANGELOG target. Fix belongs to the queue/gate owner, not this branch: state in
   `docs/rework/queue/REVIEW-template.md` (or `run_gate.sh`) that released-CHANGELOG
   history is excluded from the blocking target set, or give `citations.py` a
   released-section boundary rule like `check_protected.sh` uses. Not a branch defect;
   does not block the merge.
2. `[NIT]` `docs/contract.md` §Serialisation now opens twice with "converts contract
   objects…" (existing `to_jsonable(obj)` paragraph, then the accepted CG-G10-6
   paragraph verbatim after it) — report Q5, kept per the package's verbatim rule;
   one-line owner edit if wanted.
3. `[NIT]` `docs/contract.md:36` §Operations `secured_command` row ends "…see the row
   below" verbatim; with the carried `fetch_file`/`sys_info` rows (lines 37–47) now
   between it and the §Errors `LoxoneUnsupportedError` row, the pointer is ambiguous —
   report Q3, kept verbatim.
4. `[NIT]` `LoxoneTokenError` tension: §Errors row (`docs/contract.md:293`, verbatim
   CG-G10-7) says raised "on exactly one branch", while CG-G10-7's fallback table also
   raises on "answered and refused" — both texts verbatim and both accepted by the
   ruling; report Q6 stands as the owner-facing note.
5. `[INFO]` Snapshot-only names the ruling does not textually name — record class
   `Target` and `LoxoneArgumentError.__init__(message, *, reason)` — are pinned in the
   patch and *stated* both in the patch header (lines 31–34) and report Q1/Q2; rename
   = reissue patch 23. Correct handling; owner's eyes only.
6. `[INFO]` Patch 23 carries a hunk for `docs/provenance/owner-patches/README.md` (the
   table row for the owner's apply-and-move commit). The branch itself adds/edits
   **nothing** under `owner-patches/` (`git log main..HEAD --
   docs/provenance/owner-patches/` empty, diff empty), consistent with the owner's
   Option-4 ruling; the owner applies that hunk when moving the file.

No secrets, no attribution trailers, no scope violation, no derived-body copy found
(patch 23's hunks are stub signatures hand-written from the ruling column; its context
lines come from the owner-owned `.pyi` snapshot, not from `src/`).

## Owner-note compliance (each with my own command)

| requirement | command | result |
|---|---|---|
| schema on branch, commit `5511342` | `git show 5511342 --stat`; parse `HEAD:schema/contract-v1.json` | `TokenData` props include `token_rights` (`["integer","null"]`), `client_uuid` (`["string","null"]`), out of `required`, `additionalProperties: false` unchanged |
| schema/contract/corpus tests green | `uv run --no-sync pytest tests/test_schema.py tests/test_contract.py tests/corpus -q` | **79 passed** |
| independent payload spot-check | `jsonschema` on 7 docs | absent / int / null / both-null valid; `token_rights: "3"` and `password` rejected |
| patch is 23 under proposed-patches, sha256 | `shasum -a 256 docs/provenance/proposed-patches/23-interface-snapshot-cg-g10-ruling.patch` | `b17772f03a1b020fe14f7ae6e30949fd5c4050a7d35ad58118d0e50f1a9fcb05` ✔ |
| applies clean at tip | `git apply --check <patch>` at `1dc228d` | exit 0 |
| no `19-interface` reference | `git grep -n "19-interface"` | empty (exit 1) |
| `owner-patches/` untouched | `git log main..HEAD -- docs/provenance/owner-patches/`; `git diff main...HEAD -- …` | both empty |
| `ALLOW_PROTECTED_EDIT` never set | grep of branch-added lines | only the report's verbatim quote of the owner ruling + the "never used" statement — discussion only |
| patch numbered 23, refs updated | report §3, contract-pending CG-G10-12 marker, patch header | all say 23 |

## Contract verbatim (check 2)

Script-compared every *Proposed contract text* fenced block of CG-G10-1…14
(whitespace-collapsed) against `docs/contract.md`: **every block and every table row
lands verbatim** at the location the section names (CG-G10-4 and CG-G10-8 second blocks
are two-row blocks whose rows sit non-adjacent in the §Errors table — each row matched
verbatim individually; trailing `…` cells per report Q4). Locations verified by
inspection: §Lifecycle bullets + python block (1), guarantee 1 replaced (2), §Events
`### StructureChanged` + §Lifecycle `StructureStore` seam (3), operations row + two
error rows (4), guarantee 5 (5), §Serialisation (6), `AuthRequired` +
`LoxoneTokenError` rows, option A (7), `LoxoneArgumentError` row + widened protocol/
connection rows (8/9/10), §"`TokenData`" paragraphs (9, 10, 14: the "permission 2 or 4"
sentence is gone, D7 paragraph in), §Versioning first bullet records v1 **unreleased**
citing the 2026-11-04 ruling and lands the four meaning-change rows as v1 corrections
(`docs/contract.md:345-349`), CG-G10-13 `target` record in §Lifecycle. CG-G10-11:
`fetch_file`/`sys_info` rows after `secured_command`, `https_status` and minimum-
firmware paragraphs with the ruling's wording fix ("a tuple of integers",
`docs/contract.md:153-154`, "dot-separated" appears nowhere), and the single on-hold
sentence "The opt-in `structure_check_interval` is on hold (LC-F.12-4): contract v1 adds
no polling knob." (`docs/contract.md:161-162`). LC-F.12-4 and LC-F.12-5 exist in
`LIVE-CHECKS.md`. 14 **Applied** markers in `contract-pending.md`; P-2's one sentence in
`docs/spec/README.md`. No wording drift found beyond what the report questions.

## Patch 23 vs the CG-G10-12 ruling column (check 3)

Row by row against `docs/spec/contract-pending.md:939-951`: `analog_value -> float |
None` (inputs.pyi); `lcv2_mood_id -> str | None`, `Mood.id: str`,
`OFF_MOOD_IDS: Final[frozenset[str]]`, `ALL_ON_MOOD_ID: Final[str]`, command widening
`command_change_mood(mood_id: int | str)` / `command_learn(mood_id: int | str, name)`
(lighting.pyi); `is_writable(..., *, external: bool | None = None)` (locks.pyi);
`user_rights: int | tuple[str, ...]` (model.pyi); keeps untouched — no hunks touch
`LOXONE_ERROR_VALUE`, `refreshtoken_legacy`, `Category.default_rating`,
`MiniserverType.UNKNOWN`, `CLIENT_UUID`, `JSON_WEB_MIN_FIRMWARE`; additions present —
`StructureStore` Protocol (`load -> tuple[bytes, str] | None`, `save(body,
last_modified)`), `TokenData.token_rights`/`.client_uuid`, `MiniserverSession.
start_updates`/`.token_rights`/`.https_status`/`.target`, record `Target(host, port,
serial, cloud_domain)`, `LoxoneArgumentError(LoxoneCommandError, ValueError)`,
`LoxoneUnsupportedError.__init__` `*, reason` keyword; `__all__` updated in both files;
the interface-README note ("The CG-G10-12 ruling shapes", "Do not 'fix' a row by
regenerating") is inside the patch. **Snapshot in tree unchanged from main**
(`git diff main...HEAD -- docs/provenance/interface/` → 0 lines), so
`interface_snapshot.py --write` was never run.

## interface_check (check 4)

- Default (`interface_check.py src/aioloxone`): **exit 0**, "43 module(s) keep their
  interface, 2 with additions" (`cli/__init__.py`, `transport/__init__.py`) — matches
  report §5 baseline.
- Ruled: applied the full patch (all hunks, `git apply --directory`) to a scratch copy
  of `docs/provenance/` inside the review worktree — the protected directory itself was
  never modified — and ran `--interface-dir`: **exit 1, exactly the 6 drift modules**
  of report §5 (`contract.py`, `errors.py`, `controls/inputs.py`, `controls/lighting.py`,
  `structure/locks.py`, `structure/model.py`), each drift line mapping to a ruling row.
  Scratch removed afterwards; worktree back to clean.
- Non-vacuity reproduced: reverting `lcv2_mood_id` to `-> int | None` in the ruled
  scratch drops `changed: lcv2_mood_id` while `Mood`, `OFF_MOOD_IDS`, `ALL_ON_MOOD_ID`
  and `LightControllerV2` still drift; restoring brings the row back. The check is
  sensitive to that exact row.

## Provenance gate, lane-scoped blocking form (check 6)

`git ls-files -- <7 branch files> > .r3-targets && uv run --no-sync
scripts/provenance/run_gate.sh --blocking --targets-file .r3-targets --prerewrite
"$(cat docs/provenance/prerewrite-rev)"` (pin `7de6aed`):

```
scan similarity: skipped, flagged -     (no Python targets — docs-only package; NOT counted as a pass)
scan prerewrite: skipped, flagged -     (same; NOT counted as a pass)
scan citations:  ran, flagged 14        → blocking mode, exit 1
```

The two skips are the correct reachable outcome for a prose/JSON-only target list
(same as REVIEW-F.12/G.10/G.12/G.13 recorded), and are stated here as judged-nothing,
not as passes. The 14 citation flags are finding 1 above: released CHANGELOG history,
identical on `main`, zero from this branch's lines. Docs-role package: reading stubs
is allowed; I found **no derived-body copy anywhere in the diff**, including patch 23's
hunks (stub signatures only).

## Verification re-run by me (check 5)

| command | result |
|---|---|
| `uv sync --frozen` | once, clean; `uv.lock` untouched |
| `uv run --no-sync pytest` | **1873 passed, 0 failed** (96 s) |
| `uv run --no-sync mypy` | Success, 127 files |
| `uv run --no-sync python scripts/check_coverage.py` | OK, 43/43 modules ≥ 95 % |
| `uv run --no-sync prek run --all-files` | every hook **Passed** (gitleaks, mypy --strict, protected-files, guard-parity, provenance gate report-only, pytest-fast) |
| `interface_check.py` default + ruled + non-vacuity | as above |
| blocking gate | as above (finding 1) |
| `git log main..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'` | prints nothing |
| commit subjects | `docs(contract):`, `docs(spec):` ×2, `docs(rework):` ×2, `schema:`, `provenance:`, one merge — all conventional |
| scope `git diff --name-status main...HEAD` | exactly the 7 allowed files — `CHANGELOG.md`, `docs/contract.md`, `schema/contract-v1.json`, `docs/spec/contract-pending.md`, `docs/spec/README.md`, the new patch under `proposed-patches/`, the report; nothing else |
| secret grep of branch-added lines + gitleaks hook | clean |

Overall assessment: **approve**. Findings 2–4 are owner wording questions the package
correctly raised instead of editing; finding 1 is queue/gate tooling and pre-existing.

**MERGE-CANDIDATE** — merge authority stays with the orchestrator (`.wt/main`,
`--no-ff`); the owner still needs to apply patch 23 (and move it into `owner-patches/`
in the same commit) before the first R.3 lane is dispatched.
