# WP-H.1 — Apply the owner's CG-G10 ruling to the contract and the interface snapshot

| | |
|---|---|
| Branch | `wp/H.1-apply-cg-g10-ruling` (off `main` = `6546c55`) |
| Tip at report | commits `c2f6318` (contract), `c916166` (contract-pending marks), `8a73700` (P-2), this report |
| Status | **complete except two blocks, both pre-existing on `main`** — see §Blocks |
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

**Not committed** — the pre-commit `pytest-fast` hook runs the whole fast
suite on any `.py`/`.json` commit and `main` is red there (§Blocks). The
change is staged-ready in the runner's worktree; the commit message is drafted
in §Blocks. A CHANGELOG `## Unreleased` entry is held in the same commit for
the same reason.

## 3. `docs/provenance/interface/**` — delivered as owner patch 19

`docs/provenance/` became owner-only with patch 16 (`protected-paths.txt`),
so per the run prompt the snapshot is **not** edited on this branch. It is
delivered as

    docs/provenance/owner-patches/19-interface-snapshot-cg-g10-ruling.patch
    sha256 046363937ef39666cb541f1133711639017073143102b9761acc69ad12277ead
    git apply --check: clean on this branch

⚠ **The patch file is UNTRACKED** — `git commit` of anything under
`docs/provenance/owner-patches/` is refused by the `protected-files` hook
(the list entry has no `+`, so even an addition is owner-only; the hook
output asked for `ALLOW_PROTECTED_EDIT=1`, an owner switch). The file lives
in the runner's worktree `.wt/H.1/` and must be picked up from there (or the
flow fixed) — **do not `git worktree remove` this worktree before the owner
has it**. It is also in the session's `$TMPDIR/wpH1-snap/`, which is
ephemeral.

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
| README note | `docs/provenance/interface/README.md` gains "The CG-G10-12 ruling shapes" section: the snapshot carries the ruling, R.3 lanes build to it, do not regenerate from today's code. `owner-patches/README.md` gains the table row for patch 19. |

`interface_snapshot.py --write` was **not** run (the package forbids it: it
would regenerate today's derived shapes and undo the ruling).

## 4. `docs/spec/contract-pending.md` and `docs/spec/README.md`

Top of the file: the status is now **applied**, stating once that the
*Interim rule* paragraphs no longer bind and P-2 defers to the contract
again. Each of the 14 sections carries "**Applied** in `docs/contract.md` by
WP-H.1 (`c2f6318`)"; CG-G10-7's marker says the two ⚠ rows went as built
(candidate A, ruling accepted all defaults); CG-G10-11's names the on-hold
item; CG-G10-12's names owner patch 19 as the snapshot half. Commit
`c916166`. `docs/spec/README.md` P-2 gains the one sentence (commit
`8a73700`).

## 5. interface_check — expected shapes and the rows R.3 must rebuild

Baseline (this branch, untouched snapshot): `uv run --no-sync python
scripts/provenance/interface_check.py src/aioloxone` → **43 module(s) keep
their interface, 2 with additions** (`cli/__init__.py`,
`transport/__init__.py` — no snapshot, absent on purpose), exit 0.

Ruled snapshot (patch 19's content applied to a scratch copy, passed via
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
| `uv run --no-sync pytest` | **1866 passed, 7 failed** — all 7 are the pre-existing `main` failures of §Blocks, none in files this package touches |
| `uv run --no-sync python scripts/check_coverage.py` | OK, 43/43 modules ≥ 95 % |
| `uv run --no-sync prek run --all-files` | every hook Passed **except** `agent-files meta test` and `pytest-fast`, Failed on the same 7 tests |
| `interface_check.py` (default and ruled) | as §5 |
| commit hooks on the four branch commits | all green (`protected-files`, `guard-parity`, `provenance-gate`, trailers, gitleaks, ruff, mypy as applicable) |

## Blocks (both pre-existing on `main`, neither caused by this package)

1. **Seven red tests on `main` gate every `.py`/`.json` commit.**
   `tests/meta/test_guard_budget.py` (4) and `tests/r3/test_guard_patch17.py`
   (3) rebuild "HEAD plus the delivered owner patches" by forward-applying
   patches `05–08`/`15`/`17` onto `git archive HEAD`. Since the owner applied
   those patches (`ec3e6f1`), the forward apply must fail ("already exists /
   does not apply") — deterministic at every descendant of `ec3e6f1`,
   including `main` = `6546c55`. `ec3e6f1` fixed two sibling tests to read
   the applied world; these seven still assume the delivered-but-unapplied
   world. Reproduce: `uv run --no-sync pytest tests/meta/test_guard_budget.py
   tests/r3/test_guard_patch17.py -q --no-cov` on `main`. Effect: the
   pre-commit `pytest-fast` hook (any `.py`/`.json` in a commit) refuses
   them, so **this package's `schema/contract-v1.json` change (+ its
   CHANGELOG entry) is staged-ready in `.wt/H.1` but uncommittable**, and
   every later H-wave python commit hits the same wall. Fixing tests/meta and
   tests/r3 is out of WP-H.1's binding scope. Draft commit, ready to run
   after the suite is green again:
   `git add schema/contract-v1.json CHANGELOG.md && git commit -m "schema:
   add the optional token_rights and client_uuid properties …"` (full body:
   *The owner ruling of 2026-11-04 accepted CG-G10-9 and CG-G10-10; both
   land as optional TokenData properties, additionalProperties stays false;
   absent stays valid, password stays rejected; no test expected value
   moves.*).
2. **Owner-patch delivery is owner-only in both directions.** With patch 16
   applied, `docs/provenance/owner-patches/` is on the list without `+`, so
   even an agent's *addition* of a new patch file is refused by
   `protected-files`. Patch 19 therefore sits **untracked** in `.wt/H.1`
   (sha256 above). The owner commits it with `ALLOW_PROTECTED_EDIT=1` (or the
   wave fixes the flow); the snapshot hunks inside it need the same commit
   anyway. Nightly-log phrasing "done when the patch files are merged" cannot
   be met by a runner tonight.

## Questions for the owner (wording, per the package's verbatim rule)

1. **`Target` (snapshot):** the CG-G10-13 ruling names the record's four
   members but never the Python class name; the snapshot pins `Target` (and
   `-> Target` on the property) because `interface_check` compares whole
   class statements and anything looser (e.g. `Incomplete`) would fail an
   R.3 lane that follows the ruling. Rename = reissue patch 19.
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
  reviewer needs the untracked patch (§3) and should re-run the §5 scratch
  procedure (`git apply` patch 19 into a copy, pass `--interface-dir`).
