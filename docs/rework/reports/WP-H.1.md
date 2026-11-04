# WP-H.1 — Apply the owner's CG-G10 ruling to the contract and the interface snapshot

| | |
|---|---|
| Branch | `wp/H.1-apply-cg-g10-ruling` (off `main` = `6546c55`, `main` merged in at `147455a`) |
| Tip at report | `c2f6318` (contract), `c916166` (contract-pending marks), `8a73700` (P-2), `0f8e9e0` (this report), `147455a` (merge `main` = `72793a5`), `5511342` (schema + CHANGELOG), `9ed3a06` (owner patch 23 + references), this report |
| Status | **complete** — both former blocks resolved by the owner (WP-H.0 merged, delivery convention ruled); remaining items are §Questions wording only |
| Role | gate (docs): no `CLEAN_ROOM`, `src/` untouched |

## 1. `docs/contract.md` — per CG item, the location that changed

All pasted text is the section's *Proposed contract text* verbatim (CG-G10-11:
the carried wording from `WP-F.12.md` §2 with the G.10 ruling's stated
wording fix). Commit `c2f6318`.

| item | where it landed in `docs/contract.md` |
|---|---|
| CG-G10-1 | §Lifecycle: first bullet replaced by the `connect()` / `start_updates()` bullets + the three-signature python block. The diagram is unchanged (the ruling keeps its states). |
| CG-G10-2 | §Ordering guarantees 1: replaced. |
| CG-G10-3 | first paragraph → new §Events subsection `### StructureChanged` (that is the "`StructureChanged` row" location); `StructureStore` paragraph + seam block → §Lifecycle, appended after the construction bullet. |
| CG-G10-4 | §The three operations: `secured_command(cmd, code)` row added after `command(cmd)`. §Errors: `LoxoneTimeoutError` row widened, `LoxoneUnsupportedError` row widened. |
| CG-G10-5 | §Ordering guarantees 5: replaced (five names, `[redacted]` delivery). |
| CG-G10-6 | §Serialisation: the redaction paragraph appended after the existing `to_jsonable` paragraph. |
| CG-G10-7 | §Events `AuthRequired` row replaced; §Errors `LoxoneTokenError` row replaced (option A — `token-invalid` stays in the vocabulary). |
| CG-G10-8 | §Errors: `LoxoneArgumentError` row added (between `LoxoneLockedError` and `LoxoneUnsupportedError`); `LoxoneProtocolError` and `LoxoneConnectionError` rows widened. |
| CG-G10-9 | §`TokenData`: `token_rights` paragraph appended. |
| CG-G10-10 | §`TokenData`: `client_uuid` paragraph appended after it. |
| CG-G10-11 | carried items applied: `fetch_file(path)` / `sys_info()` rows added to the operations table (after `secured_command`); `https_status` paragraph and the minimum-firmware paragraph appended in §Lifecycle (F.12 §2 places the firmware sentence there); with the ruling's **wording fix** applied to the firmware paragraph ("a dot-separated version tuple" → "a tuple of integers"). `structure_check_interval` left out with one sentence: "The opt-in `structure_check_interval` is on hold (LC-F.12-4): contract v1 adds no polling knob." |
| CG-G10-12 | §Versioning: first bullet records contract v1 as **unreleased**, citing the owner ruling of 2026-11-04, and lands the *meaning change* rows (CG-G10-1, CG-G10-2, the mood-id and `analog_value` rows) as v1 corrections. The snapshot half is §3 below. |
| CG-G10-13 | §Lifecycle: the `target` record paragraph + member block, appended after the construction bullet (the location the section names). |
| CG-G10-14 | §`TokenData`: the "permission 2 or 4 … belongs to A.4/A.7" sentence replaced by the D7-permission-4 paragraph. |

## 2. `schema/contract-v1.json`

`$defs.TokenData` gains the two optional properties CG-G10-9 / CG-G10-10 name
— `token_rights` (`["integer","null"]`) and `client_uuid` (`["string","null"]`)
— kept out of `required`, `additionalProperties: false` unchanged. Nothing
else in the sections names a schema change (option B of CG-G10-7 was not
taken, so the `AuthRequired.reason` description keeps its four values).
`tests/test_schema.py`, `tests/test_contract.py` and the corpus tests pass
with no expected-value edits; spot-verified that absent / present / null
payloads validate, `password` stays rejected and `token_rights: "3"` is
rejected.

**Committed** as `5511342` (schema + the CHANGELOG `## Unreleased` entry) once
`main` was green again — WP-H.0 merged the applied-world test fix and the
pre-commit `pytest-fast` hook accepted the commit (see §Blocks, resolved).

## 3. `docs/provenance/interface/**` — delivered as owner patch 23

`docs/provenance/` became owner-only with patch 16 (`protected-paths.txt`),
so per the run prompt the snapshot is **not** edited on this branch. Per the
owner's delivery ruling of 2026-11-04 ("Option 4": new owner patches are
committed under `docs/provenance/proposed-patches/`, never added under
`owner-patches/`; the owner moves a patch when applying it), the snapshot
change is delivered as the **committed** file

    docs/provenance/proposed-patches/23-interface-snapshot-cg-g10-ruling.patch
    sha256 b17772f03a1b020fe14f7ae6e30949fd5c4050a7d35ad58118d0e50f1a9fcb05
    base for git apply --check: 9ed3a06 (clean there and re-verified clean at
    the final tip — later commits touch none of the patch's files)
    apply order: after 18, before the R.3 window; independent of 20/21/22

It is numbered **23**, not 19: `19-guard-push-global-options` is already
applied on `main`. The patch is hand-written from the ruling column — not
`interface_snapshot.py --write` output, which would regenerate today's
derived shapes and undo the ruling. When the owner applies it, the owner
moves the file into `docs/provenance/owner-patches/` in the same commit (the
patch itself carries the `owner-patches/README.md` table row for that
commit).

Ruling column, row by row, as the patch applies it:

| ruling row | snapshot change |
|---|---|
| `LOXONE_ERROR_VALUE` keep, deprecated | unchanged (kept, `__all__` kept) |
| `analog_value -> float \| None` | `controls/inputs.pyi` regenerated shape |
| `refreshtoken_legacy` keep, stub raises | unchanged (signature stays; behaviour is code's, not the stub's) |
| `lcv2_mood_id -> str \| None` | `controls/lighting.pyi` |
| mood ids `str` | `Mood.id: str`, `OFF_MOOD_IDS: Final[frozenset[str]]`, `ALL_ON_MOOD_ID: Final[str]`, and the command widening `command_change_mood(mood_id: int \| str)`, `command_learn(mood_id: int \| str, name: str)` |
| `is_writable` connection-side keyword | `structure/locks.pyi`: `*, external: bool \| None = None` |
| `Category.default_rating` keep | unchanged |
| `user_rights: int \| tuple[str, ...]` | `structure/model.pyi` (`CurrentUser`) |
| `MiniserverType.UNKNOWN` keep | unchanged |
| `CLIENT_UUID` per CG-G10-10, `JSON_WEB_MIN_FIRMWARE` keep | unchanged (kept; the constants live in `const.pyi`) |
| additions row | `contract.pyi`: `StructureStore` (Protocol, `load`/`save` per CG-G10-3), `TokenData.token_rights`, `TokenData.client_uuid`, `MiniserverSession.start_updates`, `MiniserverSession.token_rights`, `MiniserverSession.https_status`, `MiniserverSession.target`, record `Target(host, port, serial, cloud_domain)`; `errors.pyi`: `LoxoneArgumentError(LoxoneCommandError, ValueError)` and `LoxoneUnsupportedError.__init__` gains `*, reason: str \| None = None` (CG-G10-8 consequence 3, part of that accepted item). `__all__` lines gain the new names. |
| README note | `docs/provenance/interface/README.md` gains "The CG-G10-12 ruling shapes" section: the snapshot carries the ruling, R.3 lanes build to it, do not regenerate from today's code. `owner-patches/README.md` gains the table row for patch 23 (for the owner's move commit). |

`interface_snapshot.py --write` was **not** run (the package forbids it: it
would regenerate today's derived shapes and undo the ruling).

## 4. `docs/spec/contract-pending.md` and `docs/spec/README.md`

Top of the file: the status is now **applied**, stating once that the
*Interim rule* paragraphs no longer bind and P-2 defers to the contract
again. Each of the 14 sections carries "**Applied** in `docs/contract.md` by
WP-H.1 (`c2f6318`)"; CG-G10-7's marker says the two ⚠ rows went as built
(candidate A, ruling accepted all defaults); CG-G10-11's names the on-hold
item; CG-G10-12's names owner patch 23 as the snapshot half. Commit
`c916166`. `docs/spec/README.md` P-2 gains the one sentence (commit
`8a73700`).

## 5. interface_check — expected shapes and the rows R.3 must rebuild

Baseline (this branch, untouched snapshot): `uv run --no-sync python
scripts/provenance/interface_check.py src/aioloxone` → **43 module(s) keep
their interface, 2 with additions** (`cli/__init__.py`,
`transport/__init__.py` — no snapshot, absent on purpose), exit 0.

Ruled snapshot (patch 23's content applied to a scratch copy, passed via
`--interface-dir`; the protected directory itself was never modified): exit
1, **6 modules drift** — these are exactly the rows R.3 must rebuild:

| module | flagged against the ruling |
|---|---|
| `aioloxone/contract.py` | `changed: MiniserverSession` (lacks `start_updates`, `token_rights`, `https_status`, `target`), `changed: TokenData` (lacks `token_rights`, `client_uuid`), `removed public name: StructureStore`, `removed public name: Target`, `removed from __all__: StructureStore, Target` |
| `aioloxone/errors.py` | `removed public name: LoxoneArgumentError`, `changed: LoxoneUnsupportedError` (lacks the `reason` keyword), `removed from __all__: LoxoneArgumentError` |
| `aioloxone/controls/inputs.py` | `changed: analog_value` (`-> object` vs `-> float \| None`) |
| `aioloxone/controls/lighting.py` | `changed: lcv2_mood_id`, `Mood`, `OFF_MOOD_IDS`, `ALL_ON_MOOD_ID`, `LightControllerV2` (command widening) |
| `aioloxone/structure/locks.py` | `changed: is_writable` (no `external` keyword) |
| `aioloxone/structure/model.py` | `changed: CurrentUser` (`user_rights` tuple vs union) |

No other module drifts; every drift row maps to a CG-G10-12 ruling row or an
additions-row name.

**Non-vacuity:** reverting `lcv2_mood_id` to `-> int | None` in the ruled
scratch snapshot removes `changed: lcv2_mood_id` from the drift list (the
check then agrees with the old derived code on that name) while `Mood`,
`OFF_MOOD_IDS`, `ALL_ON_MOOD_ID` and `LightControllerV2` still drift (it
still disagrees with the ruling on the rest) — so the check is sensitive to
that exact row, not to noise. Restoring the row brings `changed:
lcv2_mood_id` back. The same proof transfers to the applied patch: reverting
that one hunk and re-running flips the same row.

## 6. Verification

| command | result |
|---|---|
| `uv sync --frozen` | once, clean; `uv.lock` never touched |
| `uv run --no-sync ruff check .` / `ruff format --check .` | passed (128 files) |
| `uv run --no-sync mypy` | passed (127 files) |
| `uv run --no-sync pytest` | **1873 passed, 0 failed** (final tip; the 7 former `main` failures fixed by WP-H.0, merged here) |
| `uv run --no-sync python scripts/check_coverage.py` | OK, 43/43 modules ≥ 95 % |
| `uv run --no-sync prek run --all-files` | every hook Passed (re-run after the final commit) |
| `interface_check.py` (default and ruled) | as §5 |
| commit hooks on every branch commit | all green (`protected-files`, `guard-parity`, `provenance-gate`, trailers, gitleaks, ruff, mypy as applicable) |

## Blocks (both RESOLVED by the owner, 2026-11-04/05)

1. **RESOLVED — Seven red tests on `main` gated every `.py`/`.json` commit.**
   `tests/meta/test_guard_budget.py` (4) and `tests/r3/test_guard_patch17.py`
   (3) rebuilt "HEAD plus the delivered owner patches" by forward-applying
   patches `05–08`/`15`/`17`, which the owner's `ec3e6f1` had already applied.
   WP-H.0 merged the applied-world fix into `main` (`72793a5`, merged into this
   branch at `147455a`); the full suite is green and the schema commit
   `5511342` passed the `pytest-fast` hook.
2. **RESOLVED — Owner-patch delivery was owner-only in both directions.**
   Owner ruling of 2026-11-04 (verbatim): *"Option 4: do not use
   ALLOW_PROTECTED_EDIT. Deliver every new owner patch (23, 20, 21, 22/22i) as
   a committed file under docs/provenance/proposed-patches/ (not owner-only) on
   the package's branch, reviewed and merged normally. Do not add or edit
   anything under docs/provenance/owner-patches/. … When the owner applies a
   patch, the owner moves it into owner-patches/ in the same commit."*
   Delivered accordingly as the committed patch 23 (§3); no
   `ALLOW_PROTECTED_EDIT` was used and `owner-patches/` is untouched on this
   branch. Owner also ruled: *"the new owner patch must not be numbered 19
   (19-guard-push-global-options is already applied on main); renumber it to
   the next free number (23) and update every reference"* — done in `9ed3a06`.

## Questions for the owner (wording, per the package's verbatim rule)

1. **`Target` (snapshot):** the CG-G10-13 ruling names the record's four
   members but never the Python class name; the snapshot pins `Target` (and
   `-> Target` on the property) because `interface_check` compares whole
   class statements and anything looser (e.g. `Incomplete`) would fail an
   R.3 lane that follows the ruling. Rename = reissue patch 23.
2. **`LoxoneArgumentError.__init__` (snapshot):** pinned as
   `(message: str, *, reason: str)`; the ruling states "constructed with a
   required reason" but not the message's position/default.
3. **§Operations `secured_command` row** ends "…see the row below" (verbatim);
   with the carried `fetch_file` / `sys_info` rows now below it, "the row
   below" reads most naturally as the §Errors `LoxoneUnsupportedError` row —
   kept verbatim, flagging the pointer.
4. **Ellipses in the CG-G10-7/G8 row blocks** ("`ConfigEntryNotReady`; …",
   "reconnect (framing resyncs); …") were taken as "keep the current cell's
   remainder"; the widened raised-when cells are verbatim.
5. **§Serialisation** now opens twice with "converts contract objects…"
   (the existing `to_jsonable(obj)` paragraph stays, the accepted redaction
   paragraph pastes verbatim after it). If the owner wants the first
   paragraph replaced rather than followed, that is a one-line edit.
6. **`LoxoneTokenError` tension (both texts verbatim, both accepted):**
   the §Errors row says the transport raises it "on exactly one branch —
   no password login available", while the CG-G10-7 fallback table (which
   `auth.md` §8.4 mirrors) also raises it when the login was "answered and
   refused". A consumer-side reading of the contract alone would miss that
   branch; the sentence is the proposed text, so it stands until the owner
   rewords it.

## Out of scope respected / notes

- `src/` untouched; `tests/` untouched (no expected-value edits were needed);
  no protected file modified; `interface_snapshot.py --write` never run;
  no push, tag, PR; no `prek install`; no `CLEAN_ROOM`; uv discipline
  (`sync --frozen` once, then `--no-sync`), `uv.lock` never modified.
- Review: leave the branch to `docs/rework/queue/REVIEW-template.md`; the
  reviewer needs committed patch 23 (§3) and should re-run the §5 scratch
  procedure (`git apply` patch 23 into a copy, pass `--interface-dir`).
