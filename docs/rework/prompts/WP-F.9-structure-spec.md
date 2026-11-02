# WP-F.9: Structure spec fixes — vectors, timebases, firmware floor, rendering, credentials

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/F.9-structure-spec` off `main` |
| Depends on | nothing to start. The firmware floor (S-35) takes WP-F.7's decision (default 10.2); if F.7 is not merged yet, write 10.2 and note it |
| Runs in parallel with | WP-F.6, WP-F.7, WP-F.8, WP-F.10, WP-F.11 (file-disjoint) |
| Size | M (≈ 1.5 days) |
| Blocking | **Must merge before R.3 lane `structure` starts** (wave 1) |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-F.9 -b wp/F.9-structure-spec main
cd ~/github/wt/aioloxone-F.9
```

Read first: `AGENTS.md`; `docs/rework/prompts/WP-R-clean-room-rewrite.md` §3, §4, §5, §7.3;
`docs/rework/queue/RUN-R.2a.md`, paragraph **"Your role"** (binding: you are the spec team);
`docs/rework/queue/RUN-R.3.md` (interface rule); `docs/provenance/contract-gate.md`;
`docs/spec/structure.md`; vectors `structure-*.json` and `cfmt-render.json`;
`docs/spec/protocol.md` §6.8 and §9; `docs/spec/auth.md` §4.9; *Structure File* v16/v17
(`~/Library/Caches/pyloxone/StructureFile-v1{6,7}.txt/.pdf`) p. 13–17 and the
NfcCodeTouch section; *Communicating with the Miniserver* v16 p. 4, 14, 26, 29.

**Files this package may edit:** `docs/spec/structure.md`, `docs/spec/vectors/structure-*.json`,
`docs/spec/vectors/cfmt-render.json`, appended `LIVE-CHECKS.md` entries, and your report.

## Goal

The `structure` lane loads every vector and implements every rule. One vector contradicts its
rule (S-33). The prose and the vectors disagree on rendering (S-37). Two timebase and floor
rules contradict the Loxone documents (S-34, S-35). A credential field escapes redaction
(S-39). The spec also orders public-API changes that no contract-gate ruling covers (S-41).

## Findings

### S-33 — blocking-for-R.3 — SI-03 contradicts the rule it pins
- `structure-index.json:19-22`: the input `11111111-2222-3333-4444-55555555555555555555` is 44
  characters with a 20-digit last group:
  `python3 -c "s='11111111-2222-3333-4444-55555555555555555555';print(len(s),[len(p) for p in s.split('-')])"`
  → `44 [8, 4, 4, 4, 20]`.
- SR-4.3 (`structure.md:316-318`) defines the fixture shape as 42 characters, `8-4-4-4-18`.
  Leading matches with suffixes are allowed (SI-07), so the answer should be the 42-character
  prefix, but the vector expects the whole string.

### S-34 — major — the Message Center `changed` timebase contradicts the document
- SR-2.5 (`structure.md:181-192`) and SR-3.7 (`:255-257`) say `changed` is "milliseconds since
  2009" and tag it [O].
- SF v17 p. 14–15 (v17 .txt line 482; v16 .txt line 463) says "Unixtimestamp when the
  Systemstate entries have been modified".
- Neither cited check covers `changed`: F#21 is about `codeDate`, LC-A.12-9 about `getEntries`.

### S-35 — major — the 7.0 firmware floor ignores the document and `auth.md`
- SR-2.3 (`structure.md:161-170`) claims no document states the history.
- v16 states it:
  - encryption since 7.4.4.14 (p. 14);
  - command encryption since 8.1 (p. 26);
  - tokens since 9.0, password authentication removed in 9.3 (p. 4, 29);
  - JWT/`getjwt` since 10.2 (p. 4, 29).
- `auth.md` §4.9 logs in only through `getjwt`. See WP-F.7 S-18.

### S-36 — minor — two case rules for uuid path segments
- SR-4.3 (`structure.md:327-329`) says uuid segments are case-insensitive [O].
- `protocol.md:336-337`, `auth.md:132-133` and `controls/README.md:39` say path arguments are
  case-sensitive.

### S-37 — major — the rendering rule duplicates units on real format strings, and CR-08 contradicts it
- §5.2 (`structure.md:427-441`): substitute, turn `%%` into `%`, then append the unit. Real
  formats already carry the unit (`%.1f°`, `%.0f%%`), so the rule renders `21.5°°C` and `12%%`.
- The vectors avoid this by passing a format with the unit already stripped.
- CR-08 (`cfmt-render.json:47-52`, format `%%`, unit `%`) yields `%%` under the stated rule but
  expects `%`.

### S-38 — major — number formatting is underspecified
- `structure.md:431-436` and `:371-372`. Event values are always float64, but formats use
  `%d`.
- The spec does not say whether `%d` truncates or rounds, or which rounding `%.Nf` uses
  (C semantics: `%.0f` of 2.5 gives `2`, `%.1f` of 0.35 gives `0.3`).
- Placeholder rounding, NaN/±inf and `-0` are also unspecified (`%.0f` of −0.4 gives `-0`).

### S-39 — major (security) — NFC tag ids escape the credential rule
- SR-7.3 (`structure.md:585-614`) calls the NFC learn result a payload "this layer does not
  fetch".
- SF v17 .txt 3873-3881: `nfcLearnResult` is a **state** holding a JSON array of
  `{name, id, …}`, where `id` is the tag id, i.e. the credential.
- The SR-7.1 credential list does not include it, so tag ids reach subscribers and logs.

### S-40 — major — writability ignores which connection side applies
- SR-6.1 (`structure.md:519-525`) leaves the internal/external choice to the transport.
- SR-6.4 (`:552-560`) and SL-25 (`structure-locks.json:151`) refuse writes whenever bit 5
  (external read-only, SF v17 p. 16) is set, even on a local connection.

### S-41 — major — the spec orders public-API changes that no contract-gate ruling covers
- `structure.md:292-294`, `:689-692` and `:711-713` order adding `defaultRating` to `Control`
  and removing unused fields.
- `RUN-R.3.md` makes the public interface binding unless a CG ruling changes it, and WP-R §5.2
  allows only gated, additive changes. `contract-gate.md` has no such item.

### S-42 — major — the lock vectors use an undefined query and a contradictory shape
`structure-locks.json:4` and SL-01…09:
- they assert an `external` query that SR-6.1 never defines;
- the note says "sorted list" while `expect` is an object;
- a missing key could mean false or "not asserted"; the file does not say which.

### Minor findings

- **S-43:** SR-4.1 (`:281`) defaults a missing `uuidAction` to the key, but index (a) and
  SR-4.4 (`:297-299`) count only literal values, and SI-08 (`structure-index.json:49`) leaves
  it out.
- **S-44:** SR-3.7 (`:255-257`) tags the block fields [D]; SF v17 p. 14–15 documents only
  `changed`.
- **S-45:** `:69-70` and `:250-251` call `weatherFieldTypes`/`weatherTypeTexts` undocumented;
  SF v17 p. 13 lists both, though without a shape.
- **S-46:** `:80-84` and `:120-127` have no rule for a leading UTF-8 BOM, duplicate JSON keys,
  or one sub-control key under two parents.
- **S-47:** SR-5.5 (`:419-421`) does not assign the conversions `o`, `C`, `S`, `Z` that SR-5.1
  accepts.
- **S-48:** `:409-412` vs §5.3 and T53-05: the order of bare-`°` detection versus unit
  replacement is ambiguous.
- **S-49:** SR25-05 ("the platform's datetime range") and SR21-07 ("renders as its text")
  depend on the platform; a Go implementation may differ.
- **S-50:** SR-7.1 (`:588-590`) "F#21 confirmed" [O] rests on a test assertion, not on
  hardware.
- **S-51:** SR-4.3 (`:318-319`) points at `tests/fixtures/structure/`, which holds a fixture
  whose file name carries the predecessor project's name.

## Deliverables

1. **S-33.** Change SI-03 to an 18-digit last group, or keep the input and expect the
   42-character prefix. Add a case: 42 characters plus a suffix.
2. **S-34.** SR-2.5 and SR-3.7: `changed` is Unix seconds [D SF v17 p. 14–15]. If an
   observation of a different base exists, put that reading behind a named helper with a new
   `LC-F.9-<n>`. Update the SR25 vectors.
3. **S-35.** SR-2.3: the floor comes from v16 p. 4, 14, 26, 29 [D]. Use 10.2, consistent with
   WP-F.7 S-18, unless the owner rules otherwise. Update the SR23 vectors.
4. **S-36.** Write one sentence and use it in SR-4.3: "uuid arguments compare case-insensitively;
   other path arguments (user names, free text) are case-sensitive". Name the two LC/O sources.
   Report the identical sentence for WP-F.6, WP-F.7 and WP-F.10 to mirror; do not edit their
   files.
5. **S-37.** §5.2: render **only the first conversion specifier** (or the value placeholder),
   keep the literal text around it, and append the SR-5.3 unit **only if the format carries
   none**. State exactly how "carries a unit" is decided. Fix CR-08. Add vectors that start
   from real format strings:
   - `%.1f°` with each temperature unit;
   - `%.0f%%`;
   - `%.3fkW`;
   - `%dms`;
   - `<v.1> °C`.
6. **S-38.** State the numeric rules (recommended: C printf semantics on the binary value;
   `%d` of a float truncates toward zero; NaN/inf render as the platform-neutral strings you
   choose; `-0` as C does). Add vectors: 2.5→`%.0f`, 0.35→`%.1f`, −0.4→`%.0f`, 7.9→`%d`,
   NaN, inf. Compute each with `LC_ALL=C printf` and Python `%`, and record both.
7. **S-39.** Add `nfcLearnResult` to the SR-7.1 credential rule: redact each element's `id`, and
   `name` where it is personal. Correct SR-7.3. Add a vector in `structure-index.json`.
8. **S-40.** Writability takes the connection side (local/external) as an input: bit 1 applies
   locally, bit 5 externally. Rewrite SR-6.4 and SL-24/25, and add the opposite-side cases.
9. **S-41.** Write the `defaultRating` addition as a **proposed** contract-gate item (text in
   your report and a one-line pointer in the spec; do not edit `contract-gate.md`), and mark it
   deferred until the owner rules. Limit "remove unused fields" to private fields.
10. **S-42.** Define `external` in SR-6.1 (or drop it from the vectors), correct the note, and
    state that `expect` is a partial projection: listed keys must match, unlisted keys are not
    asserted.
11. **S-43…S-51.**
    - S-43: state which rule wins for a defaulted `uuidAction`, with a vector.
    - S-44, S-45: retag.
    - S-46: add BOM, duplicate-key and two-parent rules, with SP vectors.
    - S-47: assign the four conversions.
    - S-48: detect a bare `°` before replacement, with a Fahrenheit vector.
    - S-49: give a fixed datetime bound, and float/boolean cases for SR21-07.
    - S-50: retag [P].
    - S-51: drop the directory pointer and describe the fixture shape only. Name the fixture
      file in your report for the owner; renaming it is outside `docs/spec/`.

## Tests / verification of the fix

- Recompute every changed or new `cfmt-render.json` case twice (Python `%` and
  `LC_ALL=C printf`), and every SI/SL/SR vector by hand. List the commands in the report.
- Confirm that SI-03 passes the SR-4.3 rule by stepping through the rule in the report.

## Out of scope

- `contract-gate.md` and `docs/contract.md` (S-41 is a proposal only).
- `tests/fixtures/`.
- The other specs (S-36 mirrors are reported, not edited).
- Code.

## Rules

- **Spec-team rules:** `RUN-R.2a.md` "Your role" applies in full. In particular:
  - Write only the files listed above.
  - No code files.
  - Expected values only from stdlib or system tools, with the command recorded.
  - Every rule carries a non-code source tag; [I] rules carry an LC id.
  - No old-project identifiers.
- No real project data, serials, names or MACs in vectors.
- Never contact a Miniserver or Home Assistant. No `mcp__loxone__*` tools.
- Commits: conventional (`docs(spec): …`). **No AI attribution trailers** (no
  `Co-Authored-By`, no `Assisted-by`) and no `Signed-off-by` added by you. **Never push.**

## Verification commands

```bash
cd ~/github/wt/aioloxone-F.9
uv run python scripts/provenance/citations.py docs/spec
# clean-room gate grep: the second-to-last command of the verification block in docs/rework/queue/RUN-R.2a.md, run on docs/spec, prints nothing
grep -n 'tests/fixtures' docs/spec/structure.md     # no directory pointer left in SR-4.3
for f in docs/spec/vectors/*.json; do python3 -m json.tool "$f" >/dev/null || echo "BAD $f"; done
uv run prek run --all-files
```

## Report

`docs/rework/reports/WP-F.9.md`, committed and printed. It contains:
- each finding id and its disposition;
- the recomputation commands;
- the proposed CG item text (S-41);
- the fixture file name for the owner (S-51);
- the S-36 sentence for the other packages to mirror;
- the new LC entries.

Do not merge.
