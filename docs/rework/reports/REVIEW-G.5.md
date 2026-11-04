# REVIEW-G.5 — WP-G.5 cross-repo guard parity (library + integration)

| | |
|---|---|
| Reviewed | library `wp/G.5-cross-repo-guard-parity` @ `3947d11` (2 commits off `113f617` = current `main`); integration `wp/G.5-cross-repo-guard-parity` @ `f215bef` (3 commits off `5722f35` = current `main`) — neither main moved |
| Package | `docs/rework/prompts/WP-G.5-cross-repo-guard-parity.md`; findings G-13, G-17 (`REVIEW-2026-11-03-lib-guards.md:348`, `:399`) |
| Reviewer setup | this worktree (`review/G.5-findings`, library); integration side read-only via refs plus throw-away `--detach` worktrees under `$TMPDIR`; every git call with the `GIT_*` plumbing variables scrubbed; both primaries verified non-bare before and after; nothing pushed, no hooks installed anywhere, `--no-sync`/`UV_FROZEN=1` throughout |
| Verdict | **MERGE-CANDIDATE** — every claim reproduced; one operational documentation gap (G5-1) to close before R.3 opens, none of it affecting tonight's apply sequences |

## 1. The parity battery — re-run from the committed files, in full

Both scratch trees were `git worktree add --detach` of the two branch tips;
every `git apply` used the committed patch bytes in that tree.

Library chain `05 06 07 08 15 16 18`: all 7 applied, `bash scripts/guard/parity.sh`
→ `guard-parity: 11 files match PARITY.sha256`, exit 0.

Integration chain — the README-G.5 "one full order", identical to the library
report §3 list (verified: the two 23-line command lists `diff` empty, and my
run reproduced that exact order): `F.2-ci-checkout F.3-ci-matrix G.3-ci-beta-row
F.2-gitleaks-allowlist F.2-secrets-history G.3-gitleaks-history-floor
F.2-hacs-private F.2-release-zip F.2-codeowners F.2-dco F.2-guard-gates-comment
G.2-agents-md G.2-prek-uv-sources G.12-takeover-migration-skill
G.12-ha-integration-dev-skill G.12-live-checks-integration-entries
05 06 07i 08i 15 16 18i` — **23/23 applied**, `parity.sh` green, exit 0.

`diff -rq "$lib/scripts/guard" "$int/scripts/guard"` → **empty**. Both
`parity.sh` → 11/11. The central claim holds.

Non-vacuity, both directions, reproduced:

- (a) library tree `05…16` then `git apply --exclude=scripts/guard/_lib.sh 18`
  → `guard-parity: scripts/guard/_lib.sh differs from PARITY.sha256`, exit 1;
  revert + apply `18` whole → green (see G5-2 on the transcript wording).
- (b) integration tree, full documented order **without**
  `F.2-guard-gates-comment.patch` → exit 1 naming `scripts/guard/_lib.sh`;
  applying that one patch → `11 files match`, exit 0. Neither repository can
  satisfy the manifest alone.

## 2. Verbatim claims — byte-compared, not eyeballed

| claim | method | result |
|---|---|---|
| `05`/`06`/`15`/`16` copies byte-identical to library committed files | `cmp` integration branch blob vs library branch file | 4× IDENTICAL |
| `07i` `_policy.py` + `guard_paths.sh` + `.opencode/plugins/guard.ts` hunks == library `07`'s | per-file hunk extraction + `cmp` | 3× IDENTICAL |
| `07i`/`07` config-hunk split (report §2) | `--- a/` file sets equal; final patched `.claude/settings.json` `Read(…)` deny sets `comm`-equal (zero lib-only, zero int-only); `opencode.json` `permission.read` dicts `==` (no key or value differs) — the patch-text delta is exactly the 02b lines the integration lacks and `07i` must therefore create | split as §2 states |
| `08i` = `08` with ONLY the CODEOWNERS create→append change | per-file hunk `cmp` | `_policy.py`, `check_protected.sh`, `guard_bash.sh` IDENTICAL; CODEOWNERS differs as designed; see G5-3 for the three metadata-only diffs |
| `18i` `parity.sh` + `PARITY.sha256` hunks == `18`'s | per-file hunk extraction + `cmp` | 2× IDENTICAL (and the on-disk files equal via §1's empty `diff -rq`) |
| `18`'s comment hunk == `F.2-guard-gates-comment.patch` replacement | extract `_lib.sh` hunks, diff the `+`/`-` lines (context/index legitimately differ with the base) | replacement lines IDENTICAL |

## 3. G-13 repro (§1 of the report) — honest transcript

Integration `main` `5722f35` detached tree + the documented pending chain
(16 F.*/G.2/G.12 patches, then library `05`/`06` — note: the copies are not
yet in that main, they arrive with this branch, so `05`/`06` were applied from
library files, matching the report's wording "the library's guard patches as
they stood before this package"). Then library `07`: `error: patch failed:
.claude/settings.json:20` + `error: patch failed: opencode.json:4`; library
`08`: `error: .github/CODEOWNERS: already exists in working directory`. Line
numbers and messages match report §1 and finding G-13 exactly.
`NOTICE-clean-room.patch` on `main`: `git apply --check` fails AND
`git apply -R --check` fails, both at `NOTICE:2` — §5/README-G.5 §5 measured
true; "recorded as landed, deleting is the owner's cosmetic option" is honest
wording for it. `G.12-wp-b1-venv-line.patch`: README-G.5 "stays retired"
matches README-G.2.md:51-54, which records the reason (superseded by the
G.2 floor-block rewrite; "do not apply; retire or delete at your leisure") —
retired-with-reason, not silently dropped.

## 4. Hook-stability of the delivered patches (§6)

Applied-as-committed is proven by §1 (git applied the branch-tip bytes).
Hook-idempotence on the committed bytes: library `trim trailing whitespace` +
`fix end of files` over `18` (and `17`) → both Passed, tree unmodified;
integration's own config (same `pre-commit-hooks` v6.0.0 pair) over `07i`,
`08i`, `18i` → both Passed, `git status --short` empty afterwards. The
hook-stripped blank context lines are the committed ones
(`18` has 7 empty-in-patch blank lines, `07i` 8, `08i` 15, `18i` 4 — the
space-stripped form the hooks converge to). §6's two-commit story is true and
its end-state is what ships.

## 5. The 17-split ruling (report §7) — finding G5-1 below

Measured on a scratch library tree carrying `05…16` + `18`, applying `17`
(`--check` clean there, consistent with the README's stacking claims — the
literal claim "`18 --check` clean after `05 06 07 08 15 16 17`" was separately
verified in a second tree):

```
$ bash scripts/guard/parity.sh
guard-parity: scripts/guard/_policy.py differs from PARITY.sha256
guard-parity: scripts/guard/guard_paths.sh differs from PARITY.sha256   # exit 1
```

The `guard-parity` hook is `always_run: true` (`.pre-commit-config.yaml:73-78`
as `18` delivers it; same in `18i`). A real commit attempt in that tree ran
the hook and **Failed**; an isolated `prek run guard-parity` printed the same
two lines and exited 1. So **yes: with `17` applied, every library commit is
blocked for the whole R.3 window** — and "just bypass" is not available to an
agent: `scripts/guard/guard_bash.sh:46` refuses hook bypasses *unconditionally*
(not CLEAN_ROOM-gated), and `16` widens that refusal. The dispatch script's
`--no-verify` removal commits survive only because they are the orchestrator's
unarmed acts. Ruling: **a documented workaround is needed before the owner
applies `17`** — see G5-1; tonight's sequences are unaffected because `17`'s
row says "for R.3" and neither README puts it in tonight's set.

## 6. READMEs, counts, scope, gates

- Library: `ls docs/provenance/owner-patches/*.patch | wc -l` → **20**; README
  says "Twenty" (README.md:3). The integration-needs bullet (README.md:350-367)
  matches my battery exactly (copies 05/06/15/16, `07i` for `07`'s guard hunks,
  `08i`, `18i` + `F.2-guard-gates-comment` as the comment's landing there).
  `.agents/skills/release/SKILL.md` timing sentence true: `08`'s
  `protected-paths.txt` does not name it (grep count 0); `16` adds it (patch
  line 876). "State, honestly" `18` paragraph: both stacking claims spot-verified
  (§5 above and `--check` clean after `…15 16` in §1).
- Integration `README-G.5.md`: one full order = what the battery needs
  (reproduced step for step in §1); NOTICE disposition measured true (§3).
- Scope: library `git diff --name-only main..HEAD` = `CHANGELOG.md`,
  `18-lib-guard-gates-comment.patch`, owner-patches `README.md`,
  `docs/rework/reports/WP-G.5.md` — zero hits in `scripts/guard/`,
  `.pre-commit-config.yaml`, `.claude/`, `opencode.json`, `src/`, `tests/`.
  Integration diff = `docs/provenance/owner-patches/**` (7 new patches +
  `README-G.5.md`), `CHANGELOG.md`, short report — zero hits in
  `custom_components/**`, `.github/**`, shipped code.
- Gates (all `--no-sync` + `UV_FROZEN=1`): library `pytest -q` → **1873 passed**
  with the coverage gate; `prek run --all-files` → exit 0, all 17 hooks
  (incl. guard-parity's absence — `18` is not applied on the branch, correct).
  Integration branch tip: `prek run --all-files` → exit 0, all 16 hooks;
  `pytest -x -q -m "not slow" --no-cov` → **129 passed, 25 skipped** — the
  claimed subset count, reproduced. (Integration env needed a sibling
  `../aioloxone` for the path dependency — expected layout, noted for the
  night log.)
- Trailers: `git log main..HEAD --format=%B` greps empty in BOTH repos.
  `git status --short` clean in both primaries; both non-bare at the end.
- Merge surface: `git merge-tree --write-tree main wp/G.5-…` clean in both
  repos (`7485129…` library, `30eb5d5…` integration, exit 0 each).
- Census for the night log: **library 20 patch files**; the integration branch
  **adds 7** patch files (`05`/`06`/`15`/`16`/`07i`/`08i`/`18i`; the review
  brief's "+6" undercounts by one) and carries 26 in total. Both README
  apply-order statements are literally followable tonight: library numbered
  chain `05…16`+`18` (hold `17` for R.3), integration README-G.5 one-full-order.

## Findings, ranked

### G5-1 — major (fix before `17` lands, not before merge) — the 17-split closes are directionally right but not executable as written

- `docs/provenance/owner-patches/18-lib-guard-gates-comment.patch:125-131`
  (the `parity.sh` header's 17 paragraph, which ships as
  `scripts/guard/parity.sh`) and `docs/provenance/owner-patches/README.md:209-215`.
  Measured (§5): while `17` is applied the always-run `guard-parity` hook fails
  EVERY library commit, and agents cannot bypass (`guard_bash.sh:46`,
  unconditional). Neither documented close turns green as written:
  **"mirror `17`'s two guard hunks into the integration"** restores byte-identity
  but leaves BOTH repositories failing the manifest — `17` changes `_policy.py`
  and `guard_paths.sh`, and the manifest pins their pre-`17` hashes; the missing
  half is *regenerate `PARITY.sha256` in both repositories in the same change*
  (the header's general bullet at `18-…patch:118-122` implies it, the 17
  paragraph never says it). **"accept the documented split until R.4"** reads
  cost-free but means every library commit (lanes included) needs a human-only
  bypass for the whole window.
  Fix: 3–4 sentences in both places — at R.3 open, either (i) hold `18`/`18i`
  until `17` is reverted (the drift the manifest would catch is the documented
  split itself), or (ii) apply `17`'s two guard hunks in the integration —
  they apply verbatim, the trees are equal pre-`17` — **and** regenerate
  `PARITY.sha256` from the post-`17` bytes in BOTH repositories in the same
  change; spell out that "accept the split" blocks every agent commit because
  the bypass refusal is unconditional. Both files move as an owner patch (one
  README edit + a re-cut `18` before the owner applies it — cheapest now).

### G5-2 — minor — §4 non-vacuity transcript re-green step is not reproducible as pasted

- `docs/rework/reports/WP-G.5.md:144-146`: after the `--exclude` partial apply,
  applying `18` whole fails `PARITY.sha256: already exists` (the partial apply
  already created it), so "full chain instead → 11 files match" only holds as
  the *fresh-tree* run (which I confirmed independently). Same-tree re-green
  needs `git apply -R --exclude=scripts/guard/_lib.sh 18` first — that is how I
  got exit 0. Fix: one clarifying clause, or re-paste the two transcripts as
  fresh-tree runs. Claim itself is true; only the transcript's sequence is loose.

### G5-3 — informational — "08 with only the CODEOWNERS hunk changed" is content-true, text-approximate

- `docs/rework/reports/WP-G.5.md:66-70`, integration README-G.5 §3. Per-file
  `cmp` (§2 table) shows three further text-only differences: `08i` carries
  `index 0000000…` lines for `protected-paths.txt`/`check_commit_msg.sh` that
  `08` omits, and the `.pre-commit-config.yaml` hunk headers carry the
  integration's offsets. Content and resulting bytes are equal where it counts
  (the config legitimately differs per repo — disclosed in report §2). No fix
  required; if touched for G5-1, a half-sentence "beyond index lines and hunk
  offsets" keeps the sentence literally true.

### G5-4 — informational — night-log numbers

- The integration branch adds **7** patch files, not 6 (see §6). Both mains
  had not moved; serial merge is safe in either order (independent repos),
  merge-trees clean.

## Verification table

| # | check | result |
|---|---|---|
| 1 | library chain 05 06 07 08 15 16 18 from committed files | 7/7 applied, parity 11/11 |
| 1 | integration 23-step README-G.5 order, reproduced exactly | 23/23 applied, parity 11/11 |
| 1 | `diff -rq` of patched `scripts/guard/` | empty |
| 1 | non-vacuity (a) lib minus `18`'s `_lib.sh` hunk → fails naming `_lib.sh`, whole-`18` green | pass (see G5-2) |
| 1 | non-vacuity (b) integration minus `F.2-guard-gates-comment` → fails naming `_lib.sh`, apply → green | pass |
| 2 | byte-compares (copies, 07i hunks+deny convergence, 08i, 18i, 18↔F.2 comment) | all IDENTICAL where claimed |
| 3 | G-13 repro on integration main + pending chain; NOTICE both-direction fail; venv-line retirement recorded | pass |
| 4 | whitespace/EOF hooks over the four new patches in both repos → no modification | pass |
| 5 | counts: 20 = "Twenty"; integration bullet; SKILL.md timing vs `16`; "State honestly" stacking ×2 | pass |
| 6 | 17-split measured: parity fails ×2 files; real commit blocked at hook; bypass refusal unconditional | measured → G5-1 |
| 7 | scope diffs (both repos, zero shipped/protected); library pytest 1873 + prek all-files; integration prek all-files + 129/25; trailers empty; status clean; primaries non-bare; scratch removed + pruned; nothing pushed | pass |
| 8 | merge-tree clean both repos; census 20 / +7 | pass |

MERGE-CANDIDATE
