# WP-G.14: Controls spec fixes and live-check hygiene

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/G.14-controls-and-live-checks` off `main` |
| Depends on | nothing; follows CG-G10-4/-5/-8/-13 defaults (G.10 prompt) |
| Runs in parallel with | G.10, G.11, G.12, G.13 — sole writer of `docs/spec/controls/*` and `controls-*.json`. `LIVE-CHECKS.md`: dated notes under existing entries plus appends above `## Settled`; merge with the keep-both recipe |
| Size | L (≈ 2–3 days) |
| Blocking | **Must merge before R.3 wave 2 controls lanes** (T-3, T-12, T-13, T-20) |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add $R/.wt/G.14 -b wp/G.14-controls-and-live-checks main
cd $R/.wt/G.14
```

Read first:
- `AGENTS.md`; `RUN-R.2a.md` "Your role".
- `docs/spec/controls/*.md`; vectors `controls-*.json`.
- `docs/provenance/interface/aioloxone/controls/*.pyi` (interface only).
- `docs/spec/transport.md` §2.4-§2.6, §5.7 (read only).
- `LIVE-CHECKS.md`: LC-A.9-*, LC-A.10-*, LC-A.11-*, LC-A.12-*, LC-R.2c-*, LC-F.10-*, LC-F.12-*, F#21, F#28.
- *Structure File* v17 (every section a family file cites).

**Files this package may edit:**
- `docs/spec/controls/*.md`, `docs/spec/vectors/controls-*.json`;
- `LIVE-CHECKS.md`: appended entries, and **dated amendment notes appended under existing entries** (the text above a note is never rewritten);
- your report.

## Goal

Four parallel controls lanes must build the same refusal behaviour, the same secured-write path and the same bit decoding, and must never need a shape that exists only in code. The live-check list they read must name spec sections, not the modules they are about to rebuild.

## Findings

- **T-20 — blocking.** There is no `WeatherCondition` id→member table (weather.md:39-50; ctl-we-001).
- **T-12 — blocking (controls half).** The README secured-routing story (:98-111) contradicts transport and CG-F12-2; access-security.md:59-64 names no refusing party.
- **T-13 — blocking (controls half).** The refusal words have no exception mapping.
- **T-3 (controls half).** README §Vectors lists 4 of 5 files.
- **T-46** — hue 0-100 vs SF v17 L2208 `hsv(200,100,100)`.
- **T-47** — Dimmer 0 % vs SF v17 L2459-2466; the [O LC-F.10-3] tag overclaims.
- **T-48** — the off/all-on mood tables are numeric-only.
- **T-49** — the bit base is incoherent (SF v17 L2398-2411 is 1-based; IRCv2 capability L3030-3036 is decoded 0-based; PowerUnit vs LoadManager differ).
- **T-50** — intercom `.com` vs the adopted data centre; no session accessor.
- **T-51** — LIVE-CHECKS names Ported/Exposed modules and test functions (LC-A.11-1…9, LC-A.12-*, LC-R.2c-*, F#28, LC-A.8-*, LC-A.3-3); LC-A.11-1 still carries the ≥112 test; there are 15 unresolvable F# ids.
- **T-52** — unrecorded [O] claims.
- **T-53** — audio names.
- **T-54** — system child names and `npe_errors_n`.
- **T-55** — registration.
- **T-56** — range classes.
- **T-57** — the Jalousie marker.
- **T-58** — NFC `ts`.
- **T-11 (controls half)** — `lastid` [O]→[X]; five names in README and access-security.md.
- **T-63 (controls half), T-77 (controls half), T-80, T-81, T-82** — minors.

## Fix

1. **T-20:** weather.md gets the full id → (member, English text) table for 0-7 and 10-29, [O] + LC-A.12-8. Append a dated note under LC-A.12-8 replacing its module pointer with this section.
2. **T-12:**
   - README: `secured_command(cmd, code)` is the only secured write.
   - `command()` on `isSecured` → `LoxoneUnsupportedError(reason="secured-control")` before sending (CG-G10-4).
   - Builders never see a code.
   - Delete the "open question" sentence.
   - Fix access-security.md:59-64 and ctl-se-013.
3. **T-13:**
   - README table mapping refusal word → exception and reason, per CG-G10-8.
   - One vector failure convention (`expect.error`, matching G.10's vectors note).
   - Move ctl-ir-007's top-level `errors` into `expect`.
4. **T-46:** hue 0-360, saturation and value 0-100; add a clamp vector with hue above 100.
5. **T-47:**
   - A 0 % request sends `off` [D SF v17 L2461-2462].
   - At-or-below-min decoding retagged [S]/[I] with a new LC.
   - Narrow the LC-F.10-3 citation to what the run covered.
   - Flip ctl-lt-009/026.
6. **T-48:**
   - The off and all-on tables are token-aware: an unknown token is "not off"; numeric and `ID`-prefixed forms are compared by the documented rule.
   - Append to LC-F.12-3 a request to record the off and all-on tokens.
   - Fix lighting.md:93-96's "cannot break the rule".
7. **T-49:**
   - Default `1 << (N-1)` for every 1-based "N Bit"/"Bit N" list with no bit 0, citing SF v17 L2398-2411 as the document's own convention.
   - Flip ctl-cl-032 and ctl-en-010.
   - Append to LC-A.12-2 the IRCv2 capability question.
8. **T-50:** the intercom stream URL is built via transport's `dyndns_hostname(ip, serial, cloud_domain)` with the adopted domain, reading the CG-G10-13 accessor. Add a `.cn` vector.
9. **T-51:**
   - Under each affected entry, append a dated amendment that replaces each module and test-function pointer with the owning spec section and vector ids, and marks the old line superseded.
   - LC-A.11-1's amendment restates its test under the 0x10-flag decode.
   - List the 15 unresolvable F# ids in the report as an owner item for a full restatement.
10. **T-52:** every unrecorded [O] is retagged [X], [R] or [I]+LC; no claim cites the predecessor project's list.
11. **T-53, T-54:**
    - audio.md: one name set, matching the snapshot.
    - system.md: list the known child names and define the fields (`ntp_errors_n`).
12. **T-55:** README rule — each family module registers its own types through the registry hook in `_shared.py`; no lane edits another lane's file.
13. **T-56:**
    - Tag every command argument with its range class.
    - README "time spans" names irrigation's refusal as the exception, or irrigation clamps. Decide, [P].
    - comfortTolerance gets a class and a vector.
14. **T-57:** name the alternative auto-run marker with its SF v17 line, or drop the resolution order.
15. **T-58:** NFC history `ts` → [I] LC-A.10-4, renamed from `events.ts`; append a dated note under LC-A.10-4.
16. **T-11:** README and access-security.md list the five names, with `lastid` tagged [X].
17. **T-63, T-77, T-80…T-82:**
    - mirror SR-4.3's uuid case sentence in README:66;
    - fix the F#21 [O] residue;
    - add the fifth file to README §Vectors;
    - mark `current` keys prose-only, retired after R.3;
    - fix anchor drift (FINDINGS T-81 list) and citation slips;
    - replace E-xx and "R4" ids with resolvable citations;
    - energy negative Production/Load/Wallbox (SF L2654-2667);
    - PresenceDetector `activeSince` in the timestamp table;
    - irrigation.md:40 → §Analog values;
    - break the circular LC-F.10-1 citation;
    - LightsceneRGB spaced `hsv` noted;
    - append `**Result:** open` under LC-A.9-7 and F#15.
18. Every new [I] rule gets an appended `LC-G.14-<n>`.

## Tests / verification of the fix

- **Recompute every changed or added controls vector** with stdlib python from the prose, and record the commands.
- **Mechanical:**
  - every uuid is 8-4-4-16;
  - every case has id/source/given/expect, and no top-level `error`/`errors` remains;
  - ids unique;
  - all five files parse.
- **Grep `LIVE-CHECKS.md`** for `src/aioloxone/controls/` and `tests/controls/`: every remaining hit sits above a dated amendment that supersedes it. List the hits.

## Out of scope

- transport/auth/structure/protocol specs (G.11–G.13), `docs/contract.md` (G.10's list), rewriting existing LIVE-CHECKS entry text (amend by note only), `docs/controls/` (non-normative, G.10's owner patch).
- Code.

## Rules

- Spec-team rules apply in full. Write only the files listed; stdlib for expected values, with the command recorded; every rule source-tagged; no old-project identifiers or names; invented names and uuids only.
- No Miniserver, Home Assistant or Loxone cloud contact; no `mcp__loxone__*`.
- Commits are conventional; **no AI attribution trailers**, no `Signed-off-by` added by you; **never push**.

## Verification commands

```bash
cd ~/github/aioloxone/.wt/G.14
for f in docs/spec/vectors/controls-*.json; do python3 -m json.tool "$f" >/dev/null || echo "BAD $f"; done
python3 - <<'PY'
import json,glob
for f in glob.glob('docs/spec/vectors/controls-*.json'):
    for c in json.load(open(f))['cases']:
        assert 'expect' in c and 'error' not in c and 'errors' not in c, (f, c['id'])
print('ok')
PY
grep -n 'src/aioloxone/controls/\|tests/controls/' LIVE-CHECKS.md | wc -l
uv run --no-sync python scripts/provenance/citations.py docs/spec --report-only
uv run prek run --all-files
```

## Report

`docs/rework/reports/WP-G.14.md`, committed and printed. It contains:
- each finding id and its disposition;
- the weather table;
- the refusal-word table;
- the bit-base ruling with the flipped vectors;
- every vector changed, with its commands;
- every LIVE-CHECKS amendment (entry id, what it supersedes);
- the CG-G10 ids cited;
- the owner item for the full LIVE-CHECKS restatement.

Do not merge.
