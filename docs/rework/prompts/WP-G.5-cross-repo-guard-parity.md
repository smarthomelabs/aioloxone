# WP-G.5: Guard parity between aioloxone and ha-loxone-miniserver

| | |
|---|---|
| Repository | `aioloxone` (patches and parity check) and `ha-loxone-miniserver` (its patch copies and README rows) |
| Branch | `wp/G.5-cross-repo-guard-parity` off `main` in **each** repository |
| Depends on | WP-G.2, WP-G.3 (patches 15/16 must exist to be mirrored) |
| Runs in parallel with | WP-G.1, WP-G.4 |
| Size | S (≈ 0.5–1 day) |
| Merge before R.3 | **no** for the library lanes; yes before any integration clean-room run |
| Protected files | all targets → owner patches only, in both repositories' `docs/provenance/owner-patches/` |
| Session | **without** `CLEAN_ROOM`; read no reference source |

```
for r in aioloxone ha-loxone-miniserver; do R=~/github/$r; git -C $R worktree add $R/.wt/G.5 -b wp/G.5-cross-repo-guard-parity main; done
```

Read first: both owner-patches READMEs (library `README.md`, integration `README-F.2.md`/`-F.3.md`/`-F.5.md`); FINDINGS.md G-13, G-17.

## Goal
After the owner applies each repository's documented patch list, `scripts/guard/*` are
byte-identical in both repositories, and every patch applies in its documented order.

## Findings
- **G-13** (measured on integration main e9f551c):
  - library `08` fails there after `F.2-codeowners.patch` (".github/CODEOWNERS: already exists");
  - `07` edits the shared `_policy.py` and `guard_paths.sh` but the README tells the integration to skip it, and its agent-config hunks fail there (`.claude/settings.json:20`, `opencode.json:4`);
  - the integration's `F.2-guard-gates-comment.patch` edits `_lib.sh` with no library twin;
  - `NOTICE-clean-room.patch` fails on integration main.
- **G-17**: README rows that misstate what is protected or applied.

## Deliverables
1. Library: `18-lib-guard-gates-comment.patch` (the integration's `_lib.sh` comment, verbatim, so one text lives in both); README rows corrected ("integration needs 05, 06, the `scripts/guard/` hunks of 07, 08, 15, 16"; `.agents/skills/release/SKILL.md` protected only once 16 is applied).
2. Integration:
   - `07i-agent-config-read-denies.patch` (its own `settings.json`/`opencode.json`/`guard.ts` hunks, naming the library checkout's paths as patch 07 does);
   - `08i-protected-files.patch` (08 with CODEOWNERS *appended to*, not created);
   - copies of 05/06/15/16 checked to apply after its F.2/F.3/F.5 patches;
   - the NOTICE patch regenerated or marked landed.
3. `scripts/guard/parity.sh` in both repositories (through the patch), comparing sha256 of `scripts/guard/*` with `scripts/guard/PARITY.sha256`. A prek hook runs it.

## Tests
- In throw-away worktrees of both repositories, apply each documented list in order (pasted), then `diff -rq` the two `scripts/guard/` directories: empty.
- Non-vacuity: leave out patch 18 and `parity.sh` fails on `_lib.sh`.

## Out of scope
Guard behaviour (WP-G.2/G.3); the integration's CI patches beyond ordering.

## Rules
- Read no reference source and no `legacy/` content.
- No live Miniserver or Home Assistant; no `mcp__loxone__*`.
- Never push, tag or publish; no AI attribution trailers; no agent `Signed-off-by`.
- `-U1` patches; no reference to the reference implementation beyond paths patch 07 already names.

## Verification
```
# library tree: 05 06 07 08 15 16 18 ; integration tree: its F.* list, then 05 06 07i 08i 15 16
diff -rq "$libtmp/scripts/guard" "$inttmp/scripts/guard" && echo identical
bash "$libtmp/scripts/guard/parity.sh" && bash "$inttmp/scripts/guard/parity.sh"
```

## Report
`docs/rework/reports/WP-G.5.md` in each repository: both apply transcripts, the empty `diff -rq`, and the corrected README rows.
