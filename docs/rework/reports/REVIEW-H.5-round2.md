# REVIEW-H.5 round 2 — closure re-review of WP-H.5 (patches 22 rerolled + 22i)

Branch `wp/H.5-guard-defence-in-depth` @ `28b9b98` (fix commits `eb30823`
re-roll, `28b9b98` text; base `5837da9`). Reviewer ran everything below in a
detached worktree plus scratch clones outside `~/github` (GIT_* scrubbed);
the shared checkout and the other `.wt/*` were not touched. Nothing merged,
nothing pushed. Round 1 (`REVIEW-H.5.md`) green-lit A-5 and A-9…A-16 at rule
level, the gates and the round-trips; this round verifies **closure of
F-1…F-4 and regressions only**.

**Verdict: MERGE-CANDIDATE.** All four findings are closed as measured, the
rerolled artefact now carries its own claimed counts exactly, the residual
sentences match the shipped code in both directions, 22i is correctly not
re-rolled, and every gate reproduces. Two non-blocking notes at the end.

## Findings, closure status

### F-1 (blocker) — CLOSED

`git show --stat eb30823` touches only
`docs/provenance/proposed-patches/22-guard-defence-in-depth.patch`; the
patch's sha256 on the branch is the claimed
`971759d7f65dcf2a04f1357e18061f3ff9afedf6b4c5c2dba3bde18b2a28a2cb`. The
patch-vs-patch diff against the superseded blob `6ef26752…3a895`
(`git show fe40ab1:…`) is **only** the two re-pinned rows
(`src/aioloxone/protocol/ll.py` → `src/aioloxone/structure/index.py`), the
grown row comment, and the forced `@@ -888,6 +893,85 @@` / `index`
bookkeeping — 24 hunks / 9 files still, unchanged.

Round-trip on my own fresh clone of `5837da9` (GIT_*-scrubbed):
`git apply --check` **clean at every step** 17 → 20 → 21 → 24 → rerolled 22;
`scripts/guard/parity.sh` → **"12 files match"** on the final tree. The
old-22 and new-22 applied trees are `diff -r`-identical **except**
`docs/provenance/owner-patches/guard-clean-room-cases.sh` — so zero hunks
move at patch 17's `file_url_denied` site or patch 21's A-14/A-15 sites
(`_policy.py`, `guard_paths.sh`, `PARITY.sha256` byte-equal between the two
generations, proven by tree diff, not by reading).

Re-pinned rows are semantically right, not just green: lane-post in the
driver rebuilds `ll.py` from the spec and leaves
`src/aioloxone/structure/index.py` as the other lane's un-rebuilt body (the
same state the suite's pre-existing row
`check deny … 'command:cat src/aioloxone/structure/index.py' "$lane"` pins).

### F-2, F-3, F-4 — CLOSED as text corrections (measured, both directions)

Every residual/claim sentence in `WP-H.5.md` (A-16/A-12/A-10 paragraphs, the
`Round 2 — REVIEW-H.5 closure` table) and in `CHANGELOG.md` was
spot-measured against the patched guard on my own chain tree — nothing
claimed closed that answers allow, nothing claimed allow that answers deny:

| claim in text | expected | measured (armed / unarmed) |
|---|---|---|
| `7z x evil.7z` residual, "no `7z` in `EXTRACTORS`" | allow | allow / allow ✓ (`EXTRACTORS = ("tar","bsdtar","unzip","cpio")`) |
| cpio `-O out` + cluster `-vardmO out` residual | allow | allow / allow ✓ (`"i" in word[1:4]` is the shipped test) |
| `rpm2cpio evil.rpm \| cpio -idmv` denies on the cpio leg | deny | deny ✓ |
| `tar x -C` / `unzip -d` / `bsdtar -x -C` into `scripts/guard` deny | deny | deny ✓ ✓ ✓ |
| `ditto` rides the mover model (`SHELL_MOVERS`) | deny | deny / deny ✓ |
| `sort -o`, `uniq` output, `curl -o`, `wget -O` into a protected path | deny | deny ✓ ✓ ✓ ✓ |
| allow side: archive read-out, `-o` into `$TMPDIR` | allow | allow ✓ ✓ |
| `export ${X}IP=` name-expansion refused (`expansion_switch_denied`) | deny | deny ✓ |
| armed `$G push` / `git $P` / `git ${P:-push}` deny (A-9 runtime-name rule) | deny | deny ✓ ✓ ✓ |
| F-3 residual `git $(echo push)` and backtick "allow armed *and* unarmed" | allow | allow / allow ✓ both spellings |
| F-4 residual numeric-id `curl …/repositories/1234/readme` "stays allow armed" | allow | allow ✓ (and the name rule that does exist still denies a named-reference URL ✓) |

The corrected CHANGELOG wording ("`tar`, `unzip`, `bsdtar` and `cpio` …
`rpm2cpio` pipelines denied on their `cpio` leg", "an expansion-built
*variable name*") matches the shipped scope; over-claims for `7z`,
`rpm2cpio` as extractor, `cpio -O` and `$(…)`-built publish verbs are gone.

## Case drivers (my numbers, patched tree vs base)

| suite | patched rerolled-22 tree | base guard + new case scripts overlaid |
|---|---|---|
| `guard-clean-room-cases.sh` | **387 PASS / 0 FAIL** (rc 0) — both re-pinned rows PASS as `deny` | **30 wrong**, both re-pinned rows present as `want deny → got allow` |
| `guard-push-cases.sh` | **50 / 50** (rc 0) | **12 wrong** |
| `protected-files-cases.sh` | **179 / 179** (rc 0) | **25 wrong** |

All 67 base-guard failures are `want deny → got allow` — the non-vacuity
proof reproduces, and the two F-1 rows sit in the base 30 exactly as the
report's round-2 paragraph claims. This is the F-1 flip measured: 385→387,
with the flip rows non-vacuous in both directions.

## 22i (not re-rolled — correct)

Blob sha on the branch `8736cf5ef73c695fb03adf68c926df8224a33d2049d1319c67b10191fdfaa01b`
— matches the claim; unchanged since round 1 (`git diff` shows no commit
touching it). Applied **standalone** (`git apply --check` clean) on a fresh
clone of integration `5756ec5`: after apply, `diff -r scripts/guard` and
`guard.ts` are **byte-identical** to my post-rerolled-22 library chain tree,
and the integration's `parity.sh` answers "12 files match". The reroll moved
only the case-script file inside patch 22, and 22i's eight files
(`settings.json`, `guard.ts`, `PARITY.sha256`, `_policy.py`,
`deny_loxone_writes.sh`, `guard_paths.sh`, `hook.sh`,
`protected-paths.txt`) contain **no case script** — the drivers live only in
the library's `docs/provenance/owner-patches/` and are not mirrored — so the
"zero guard-byte moves, 22i stays" claim is exactly right.

## Gates (my run, `28b9b98` worktree, `uv sync --frozen` once then `--no-sync`)

- `uv run --no-sync pytest` → **1986 passed** (219 s), matching the claim.
- `uv run prek run --all-files` → **all Passed** (gitleaks, mypy strict,
  protected files, guard-parity, agent files, provenance gate report-only,
  fast pytest).
- `uv run --no-sync mypy` → clean, 137 files.

## Hygiene

- No attribution/DCO trailers in any branch commit (grep over `50fa2c9..HEAD`
  — the pre-amend base twin — and `5837da9..HEAD`): empty.
- `docs/provenance/owner-patches/**`, both READMEs untouched by branch
  commits; the case scripts ride only inside patch 22 (owner ruling
  respected).
- `WP-H.5.md` closure section lists F-1…F-4 with fix choice, location
  (file + hunk header `@@ -888,6 +893,85 @@` + provenance commit `eb30823`)
  and the final shas of 22 (`971759d7…`) and 22i (`8736cf5e…`); the delivery
  table carries the supersession note for `6ef26752…`.

## Notes (non-blocking)

1. **`git fetch` wording, pre-existing.** The A-12 allow side lists "`git
   fetch`". Unarmed it allows (measured); **armed**, a marker-less checkout
   denies it via the *older* WP-R §3 clean-room git allow-list — byte-identical
   behaviour on the base tree, nothing to do with patch 22's publish rule
   (round 1's scope green-lit this sentence). If a future touch revisits the
   paragraph, say "git fetch (outside an armed lane)".
2. **`Commits on this branch` list in `WP-H.5.md` is stale** (stops at
   `eb30823`, omits `fe40ab1`, `810b7ba`, `28b9b98`). Cosmetic; the owner's
   squash/merge commit list is what lands.

## Path to merge

None open. Owner applies 22 after 17, 20, 21, 24 and 22i standalone on the
integration (both round-trips re-proven here), then the two README rows per
the report's owner list.
