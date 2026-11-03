# WP-G.10: Contract gate list, spec precedence and the lane map R.3 can actually run

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/G.10-contract-gate-and-lanes` off `main` |
| Depends on | nothing (main 2ad4fd0 or later) |
| Runs in parallel with | WP-G.11, G.12, G.13, G.14 — this package owns only the two **new** files below and appends to `LIVE-CHECKS.md` nothing; the others cite its gate ids `CG-G10-<n>` from this prompt |
| Size | M (≈ 1 day) |
| Blocking | **Must merge, and the owner must rule its gate list, before R.3 wave 0** (findings T-1, T-2, T-3, T-4, T-5, T-8…T-14, T-21) |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add $R/.wt/G.10 -b wp/G.10-contract-gate-and-lanes main
cd $R/.wt/G.10
```

Read first: `AGENTS.md`; `docs/rework/prompts/WP-R-clean-room-rewrite.md` §3, §5.2; `docs/rework/queue/RUN-R.3.md` (lane table :72-83, interface rule :277-294, gate :324-343, out of scope :404-409); `docs/provenance/contract-gate.md`; `docs/contract.md`; `docs/rework/reports/WP-F.12.md` §1-§3, §6; `docs/provenance/interface/**` (interface only); this review's FINDINGS T-1…T-14, T-21, T-32, T-33, T-45, T-50, T-71, T-75, T-80.

**Files this package may edit:** new `docs/spec/README.md`, new `docs/spec/contract-pending.md`, and your report. Nothing else: not `docs/contract.md`, not `RUN-R.3.md`, not `WP-R`, not the four stale documents. Every change outside `docs/spec/` is delivered as an **owner gate list or proposed patch text in the report**.

## Goal

Today an R.3 lane can't win. The interface snapshot contradicts the spec. Four contract sections contradict the spec, and the proposed fixes sit in a report the lane may not read. Three vector files and one spec family have no lane. Pre-spec documents on the allow-list still teach the bugs WP-F fixed.

This package gives every lane:
- one readable statement of precedence;
- one readable list of pending contract changes, each with the interim rule a lane builds to;
- a proposed lane map with no orphans.

## Findings

- **T-1, T-2, T-3 — lane gaps.**
  - No row owns `src/aioloxone/transport/` or `transport.json`.
  - `auth-machine.json` is missing from the auth row.
  - Irrigation and controls/README have no row.
  - The `testing` harness needs a client session no lane builds (testing.md:236-273).
- **T-4 — interface snapshot vs spec.** List of conflicts:
  - lighting.pyi:11-25 — mood ids are `int` vs text tokens.
  - inputs.pyi:9,27 — `LOXONE_ERROR_VALUE` and `analog_value -> object`.
  - commands.pyi:10 — `refreshtoken_legacy`.
  - const.pyi:16-17 — `JSON_WEB_MIN_FIRMWARE` and constant `CLIENT_UUID`.
  - locks.pyi:41 — `is_writable` has no side input.
  - model.pyi:20,38,46 — `UNKNOWN='Unknown type'`, `Category.default_rating`, `user_rights: tuple[str,...]`.
  - `interface_check.py` fails on removed names, changed signatures and changed fields (RUN-R.3.md:341-343).
- **T-5 — stale pre-spec documents on the allow-list.** WP-R §3:108 lists `docs/protocol/` and `docs/controls/`; contract.md:25 links `docs/structure.md`; testing.md:303 syncs `docs/testing/fake-miniserver.md`. Examples:
  - framing.md:139 "Text messages carry no header";
  - climate.md:31-34, the 112 split;
  - shading.md:25, AWNING;
  - inputs.md:15, the −1 sentinel;
  - fake-miniserver.md:73-85, the HTTP structure download.
  - They also hold 123 old-project name or path citations, including a derived formula with its source path (framing.md:98).
- **T-8, T-9, T-10, T-12 — CG-F12-1, -10, -7, -2 unapplied and contradictory.** CG-F12-1 is a meaning change, not additive. The CG-F12-7 seam shape disagrees with transport.md:312-315.
- **T-11, T-45 — credential list and redaction.** The lists have five, three and four names. Delivery is "never leaves" vs "redacted value". `PERSONAL_FIELDS` is narrower than SR-7.5.
- **T-13 — no exception class for refusal words or configuration errors.**
- **T-14 — `LoxoneTokenError` → reauth vs the spec's internal token death; auth reasons with no contract mapping.**
- **T-21 — spec pointers to `CG-F12-n` text that lanes may not read.**
- **T-32, T-33, T-50, T-71, T-75, T-80 — smaller contract-side items.**

## Fix

1. **`docs/spec/README.md`, normative:**
   - **Precedence:** `docs/spec/**` and `docs/contract.md` are normative. Where they disagree, `docs/spec/contract-pending.md`'s *interim rule* binds until the owner rules. `docs/protocol/`, `docs/controls/`, `docs/structure.md` and `docs/testing/fake-miniserver.md` are **non-normative history**; an implementer never takes a rule from them.
   - **Module map:** for each spec section, the module that implements it and the vector file(s) that pin it. Cover all 20 vector files, `messages.py` (G.11 adds `messages.json`), the transport/supervisor modules and the irrigation module.
   - **Vector conventions (T-80):** one convention for failure cases. Recommend `expect: {"error": "<word>"}`, with `errors` lists inside `expect`. Say that `current` keys are prose, never an expectation, and are retired after R.3.
2. **`docs/spec/contract-pending.md`.** One section per item, each holding (a) the proposed contract text, (b) the **interim rule an R.3 lane builds to** today, (c) which lane builds it, and (d) the compatibility class. Do not copy WP-F.12 blindly; correct it:
   - **CG-G10-1** (supersedes CG-F12-1):
     - `connect()` / `start_updates()` / `run()`;
     - `start_updates()` starts the supervisor;
     - the CONNECTING state between the two calls;
     - first-pass failure edges in the diagram (T-75).
     - Mark it a **meaning change** (MAJOR, under contract §Versioning, unless contract v1 is ruled unreleased). Interim: build the split, because `run()` keeps the single-call shape.
   - **CG-G10-2** (= CG-F12-10 text): guarantee 1 waits for value and text only. Interim: two tables.
   - **CG-G10-3** (CG-F12-7 corrected):
     - `session.structure` readable after `connect()`;
     - apply → emit → dispatch;
     - `StructureStore` seam `load() -> tuple[bytes, str] | None`, `save(body: bytes, last_modified: str)` — one shape, matching transport.md §3.4.
   - **CG-G10-4** (CG-F12-2 plus T-12):
     - `secured_command(cmd, code)` is the only secured write;
     - `command()` on an `isSecured` control raises `LoxoneUnsupportedError(reason="secured-control")` before sending;
     - widen the `LoxoneTimeoutError` row to cover secured-queue expiry.
   - **CG-G10-5** (CG-F12-8 corrected): five credential names. One delivery ruling, with default "delivered only element-wise redacted with marker `[redacted]`, including on `TextStateEvent`; never raw".
   - **CG-G10-6** (CG-F12-9 plus T-45):
     - one `PERSONAL_FIELDS` set equal to SR-7.5;
     - `Structure.raw` never serialised;
     - two always-redact consumers.
   - **CG-G10-7** (T-14):
     - `LoxoneTokenError` is internal or diagnostic only;
     - `AUTH_REQUIRED` only for `invalid-credentials`, `user-blocked`, `user-disabled`;
     - a reason→(error, AuthRequired reason | none) table covering `public-key-stale`, `hash-alg-unsupported`, `credentials-rejected`, `token-rights-denied`, `token-invalid`.
   - **CG-G10-8** (T-13): a refusal-word table. Proposed: new `LoxoneArgumentError(LoxoneCommandError, ValueError)` carrying `reason` for `argument_out_of_range` and `no_such_command`; `LoxoneProtocolError(reason)` for `not_xml` and `not_an_object`; `LoxoneConnectionError(reason="configuration")` for configuration words. Additive, MINOR.
   - **CG-G10-9** (CG-F12-4 corrected): `token_rights: int | None` (D v16 p.16-17, p.30 bitmap), raw and undecoded.
   - **CG-G10-10** (T-33): `TokenData.client_uuid: str | None = None`, persisted, round-tripped. Alternative: rule it a library constant.
   - **CG-G10-11:** CG-F12-3, -5, -6 and -11 carried over unchanged. CG-F12-6's wording becomes "tuple of integers".
   - **CG-G10-12** (T-4): one row per interface conflict, with default "deprecate, don't remove, in v1":
     - `LOXONE_ERROR_VALUE` stays, deprecated and unused;
     - `refreshtoken_legacy` stays as a stub raising `LoxoneUnsupportedError`;
     - `lcv2_mood_id -> str | None` (regenerate the snapshot);
     - `Mood.id: str`, `OFF_MOOD_IDS: frozenset[str]`;
     - `is_writable(control, lock_state, *, external: bool | None = None)`;
     - `Category.default_rating` kept (G.13 reverses SR-3.4);
     - `user_rights: int | tuple[str, ...]`;
     - `MiniserverType.UNKNOWN` kept and the vectors changed (G.13);
     - `CLIENT_UUID` per CG-G10-10.
     - State that each ruling **is** the snapshot-regeneration ruling RUN-R.3:294 requires.
   - **CG-G10-13** (T-50): a session accessor for the resolved target (host, port, serial, cloud domain), used by intercom.
   - **CG-G10-14** (T-71): delete contract.md:147-148's stale "2 or 4" sentence.
3. **Report §Owner gate list:** the CG-G10 table in `docs/provenance/contract-gate.md` shape. Rows that edit protected or queue files go here as exact proposed text:
   - **RUN-R.3 rows:**
     - a wave-2 `transport` lane owning `src/aioloxone/transport/*`, `tests/transport/*`, vectors `transport` and the §8.4 client half;
     - `auth` gains vector `auth-machine`;
     - `controls-shading` gains `irrigation.py` and `controls-irrigation.json`;
     - every controls row gains `controls/README.md`;
     - `protocol` gains `messages`;
     - `testing` waits for `transport`, or moves to wave 3.
   - **WP-R §3:108:** remove `docs/protocol/` and `docs/controls/`; add `docs/spec/contract-pending.md`.
   - **contract.md:25:** link `docs/spec/structure.md`.
   - **Retire or banner** the four stale documents, an owner patch. The reason is twofold: they contradict the spec, and they carry old-project citations a clean-room implementer must not read.
   - **Interface snapshot regeneration** after the CG-G10-12 rulings.

## Tests / verification of the fix

- Every vector file under `docs/spec/vectors/` appears in exactly one module-map row. Verify with a `python3` one-liner over the directory and the README table; record it.
- Every `CG-F12-n` mention in `docs/spec/` resolves to a `CG-G10` section: `grep -rn 'CG-F12' docs/spec` lists only lines also naming `contract-pending.md`. The pointers themselves are added by G.11–G.14; record the residual list.
- Each interim rule names exactly one behaviour; a reviewer can read none of them two ways.

## Out of scope

- `docs/contract.md`, `RUN-R.3.md`, `WP-R`, `AUDIT.md`, the interface snapshot, the four stale documents: proposals only.
- Any other spec file (G.11–G.14 own them).
- Code.

## Rules

- Spec-team rules (`RUN-R.2a.md` "Your role") apply in full. Write only the files listed; every rule carries a non-code source tag; no old-project identifiers or names.
- Never contact a Miniserver, Home Assistant or a Loxone cloud service; no `mcp__loxone__*` tools; no secrets.
- Commits are conventional (`docs(spec): …`). **No AI attribution trailers** (no `Co-Authored-By`, no `Assisted-by`) and no `Signed-off-by` added by you. **Never push.**

## Verification commands

```bash
cd ~/github/aioloxone/.wt/G.10
uv run --no-sync python scripts/provenance/citations.py docs/spec --report-only
ls docs/spec/vectors/*.json | wc -l          # every file is in the module map
grep -rn 'CG-F12' docs/spec
git diff main --stat -- docs/contract.md docs/rework docs/provenance   # must be empty
uv run prek run --all-files
```

## Report

`docs/rework/reports/WP-G.10.md`, committed and printed. It contains:
- each finding id and its disposition;
- the full gate list (CG-G10-1…14) with compatibility class;
- the proposed RUN-R.3 rows and the WP-R §3 / contract.md:25 / stale-document patch texts;
- the module map's orphan check output;
- a statement that no file outside the two new spec files changed.

Do not merge.
