# WP-G.13: Structure spec — sub-control identity, fixture shapes, the firmware floor, interface-safe rulings

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/G.13-structure-identity-and-floor` off `main` |
| Depends on | nothing; follows CG-G10-5/-6/-12 defaults (G.10 prompt) |
| Runs in parallel with | G.10, G.11, G.12, G.14 — sole writer of `structure.md` and the `structure-*`/`cfmt-render` vectors |
| Size | M–L (≈ 2 days) |
| Blocking | **Must merge before R.3 wave 0 (`fixtures`) and lane `structure`** (T-18, T-19, T-4 structure rows) |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add $R/.wt/G.13 -b wp/G.13-structure-identity-and-floor main
cd $R/.wt/G.13
```

Read first:
- `AGENTS.md`; `RUN-R.2a.md` "Your role"; `RUN-R.3.md` "Wave 0" (:93-124).
- `docs/spec/structure.md`.
- Vectors `structure-*`, `cfmt-render`.
- `docs/provenance/interface/aioloxone/structure/*.pyi` (interface only).
- `LIVE-CHECKS.md` LC-R.2b-1, LC-A.8-1, F#8, F#21.
- *Structure File* v17 p. 9-18 (text export lines 300-520, 4210-4225), v16 for comparison.
- *Communicating with the Miniserver* v16 p. 4, 8, 29.

**Files this package may edit:**
- `docs/spec/structure.md`;
- vectors `structure-diff`, `structure-firmware`, `structure-index`, `structure-locks`, `structure-parse`, `structure-units`, `cfmt-render`;
- appended `LIVE-CHECKS.md` entries (plus dated notes under LC-R.2b-1 and LC-A.8-1);
- your report.

## Goal

The wave-0 fixture author must not have to invent a shape. The structure lane must be able to satisfy every vector without breaking the committed interface, except where a named CG-G10 ruling says otherwise.

## Findings

- **T-18 — blocking.** SR-4.5's identity rule (structure.md:455-462) contradicts SP-31, SI-08/10/13, SD-11 and SP-18. SF v17 L4219 shows both bare and full sub-control keys. The two-parents case is vacuous.
- **T-19 — blocking.** §3–§4 lack key tables (msInfo, cats, rooms, weatherServer containers) and the kit id shape (SR-4.3:402-408 vs the 35-character ids in the parse notes).
- **T-4 (structure rows):**
  - SR-6.4's side input vs `is_writable(control, lock_state)`;
  - SR-3.4 "no rating field" vs `Category.default_rating` — and SR-3.4's premise is false (SF v17 L495-496: "just like rooms and categories, controls can also be rated");
  - SP-29 int vs `user_rights: tuple[str,...]`;
  - SP-05/08/09 "Unknown" vs `'Unknown type'`;
  - vector projection keys with no mapping to field names.
- **T-22 (structure half):**
  - the floor constant is not pinned (SR23 cases pass `floor`);
  - SR23-05 `[10,3,0]` does not discriminate;
  - "documented" overclaims;
  - missing vs unparsable version semantics are not tied to transport.md:238.
- **T-11, T-45 (structure half):**
  - SR-7.4 says "one name short" (it is two);
  - the delivery semantics (SR-7.2 vs SR-4.4:443);
  - the marker string `[redacted]` appears only in a vector note;
  - SR-7.5's set must be the single `PERSONAL_FIELDS` (CG-G10-6).
- **T-41** — `unix_seconds()` vs `loxone_timestamp`; two ISO forms; the render function is unnamed; `structure_ids` has no vector.
- **T-42** — index ambiguities.
- **T-43** — the BOM in text.
- **T-44** — bare °, the double-duty `unit` input, value placeholders.
- **T-63, T-77…T-79** — minors (F#27/LC-A.11-2 pointers, SR-1.8 "pending CG-3", SR-1.10 → F#8, the S-50 residue, the `nfcLearnResult` text form, a `lastid` vector, unvectored rules).

## Fix

1. **T-18:**
   - SR-4.5: a subControls key containing `/` is the identity verbatim; a bare key becomes `<parent uuidAction>/<key>` [D SF v17 L4219 shows both forms + P].
   - The same derived key under two parents → both kept, each under its own parent; `all_controls` resolves by first parent in file order [P].
   - Vectors: bare key; same key under two parents (non-vacuous); flat-vs-nested dedup.
2. **T-19:**
   - Key tables for msInfo, rooms, cats, weatherServer (incl. where `weatherFieldTypes`/`weatherTypeTexts` sit and their container shapes), globalStates, operatingModes, each row cited by SF v17 line.
   - Rule: the kit uses the device id shape `8-4-4-16`. The 42-character shape stays accepted on read only.
   - State which sections a minimal synthetic house must carry.
3. **T-4 (per CG-G10-12 defaults):**
   - **SR-6.4:** `is_writable(control, lock_state, *, external=None)`. `None` (side unknown — every firmware before 12.1, v16 p.8) refuses if either bit is set. Add a vector. Append a per-side question to LC-A.8-1 with a dated note.
   - **SR-3.4:** keep `default_rating` on categories, citing SF v17 L495-496; withdraw the "no rating field" sentence.
   - **SP-29:** the field is `int | tuple[str, ...]` per CG-G10-12, or the vector asserts a private int. Write both as an owner choice with the CG default.
   - **SP-05/08/09:** expect `"Unknown type"`.
   - Each vector file note gets a projection table: vector key → interface field/enum value.
4. **T-22:**
   - SR-2.3 is tagged [P built on D v16 p.4, 29]: JWT acquisition (the only path specified) begins at 10.2; legacy tokens are documented as deprecated, not absent.
   - Name the constant `MINIMUM_SUPPORTED_FIRMWARE = (10, 2, 0)` and note that the merged pre-rewrite value differs, so this is a behaviour change the lane records in CHANGELOG.
   - Vectors: `{"minimum_constant": true}` → `[10,2,0]`; default-floor cases `10.1.9.0` → false and `10.2.0.0` → true.
   - Replace SR23-05 with `[10,1,9]` → false, and state that non-negative non-bool ints are accepted parts.
   - State: missing version → transport `probe-reply-unparsable`; present but unparsable → supported.
   - Append a dated note under LC-R.2b-1 withdrawing its 7.0 framing (the id is kept).
5. **T-11 / T-45:**
   - SR-7.4 says two names short.
   - SR-7.2's prose carries the marker `[redacted]` and the delivery ruling of CG-G10-5 (TextStateEvent included).
   - SR-7.5 is declared the `PERSONAL_FIELDS` set, with one vector pinning it.
   - `Structure.raw` is never serialised.
6. **T-41:**
   - Map `unix_seconds()` to an interface name explicitly. Recommended: a new additive name, with `loxone_timestamp` documented as the 2009-base helper.
   - Vectors compare instants; state the ISO form once.
   - Name the cfmt render function (additive) and add `structure_ids` vectors (keys with `/`, embedded ids).
7. **T-42:**
   - define "block-like";
   - count globalStates uuids;
   - `unknown` is refused as a command target;
   - command precedence over state for a dual uuid [P];
   - vectors.
8. **T-43:** SR-1.11 also strips a leading U+FEFF in text.
9. **T-44:**
   - one definition of bare °;
   - two inputs, `unit` and `temperature_unit`;
   - a closed value-placeholder set (`<v>`, `<v.N>` …; anything else is verbatim);
   - vectors `%.1f° Fußboden` and `%%d`.
10. **Minors T-63, T-77…T-79:**
    - mirror nothing (G.11/G.14 mirror SR-4.3), but fix SR-4.3's own pointers (drop F#27, LC-A.11-2);
    - retags;
    - the `nfcLearnResult` text-form and `lastid` vectors;
    - the unvectored crisp rules listed in FINDINGS T-79.
11. Every new [I] rule gets an appended `LC-G.13-<n>`.

## Tests / verification of the fix

- **Recompute every new or changed vector** with a stdlib script written from the prose, plus `LC_ALL=C /usr/bin/printf` for the cfmt cases, and record the commands.
- **Fixture-readiness walk:** write (in the report, not as a file) the key list a minimal synthetic house needs, and tick each key against a §3 table row.
- **Interface check by reading:** every public name a rule mentions exists in `docs/provenance/interface/aioloxone/structure/*.pyi`, or carries a CG-G10 id.

## Out of scope

- `auth.md` §4.9 (G.11 retags it), transport, controls, `docs/contract.md`, the interface snapshot (G.10 gate list).
- Code.

## Rules

- Spec-team rules apply in full. Write only the files listed; stdlib, `printf` or `awk` for expected values, with the command recorded; every rule source-tagged; no old-project identifiers or names; invented names and uuids only.
- No Miniserver, Home Assistant or Loxone cloud contact; no `mcp__loxone__*`.
- Commits are conventional; **no AI attribution trailers**, no `Signed-off-by` added by you; **never push**.

## Verification commands

```bash
cd ~/github/aioloxone/.wt/G.13
for f in docs/spec/vectors/structure-*.json docs/spec/vectors/cfmt-render.json; do python3 -m json.tool "$f" >/dev/null || echo "BAD $f"; done
grep -n '7, 0, 0\|7\.0\.0' docs/spec/structure.md docs/spec/vectors/structure-firmware.json   # only the "merged value differs" note
uv run --no-sync python scripts/provenance/citations.py docs/spec --report-only
uv run prek run --all-files
```

## Report

`docs/rework/reports/WP-G.13.md`, committed and printed. It contains:
- each finding id and its disposition;
- the floor ruling as written (default 10.2) and the CHANGELOG line the lane must write;
- the fixture key list;
- every vector added or changed, with its commands;
- the CG-G10 ids cited;
- the annotated LC entries.

Do not merge.
