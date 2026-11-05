# WP-H.5 — the guard fails closed when removed, and names every write (report)

Branch `wp/H.5-guard-defence-in-depth` (off `main`, base `5837da9`).
Package: `docs/rework/prompts/WP-H.5-guard-defence-in-depth.md`.
Closes red-team findings **A-5** (the R.3-gating one), **A-9, A-10, A-11,
A-12, A-16** as defence in depth
(`docs/rework/reports/REVIEW-2026-11-04-lib-redteam.md`).
Status: round 2 — REVIEW-H.5's F-1 shipped (patch 22 re-rolled), F-2/F-3/F-4
closed as text corrections against the shipped scope; nothing pushed, nothing
applied to a protected path — every protected change rides the proposed
patches below.

**A-5 verdict: closed.** The hook chain answers deny (exit 2), never 127,
when the guard or any of its parts is missing, moved or non-executable, and
the write classes the red team reached through (moves, parents, extractors,
tool outputs) are judged as writes.

## What changed (per finding; deny and allow both pinned)

All guard logic lives in `scripts/guard/_policy.py` (the bash adapters
delegate to it), plus a new `scripts/guard/hook.sh`, the settings wrappers,
and `.opencode/plugins/guard.ts`.

**A-5 — fail-closed hooks; moves and parents count as writes.**
Each of the six `settings.json` hook commands used to be
`"$CLAUDE_PROJECT_DIR"/scripts/guard/<name>`: with the guard moved away the
shell answers **127** ("command not found"), which every host reads as "no
opinion" — measured: old form exits 127 with the guard gone. All six now
wrap through `scripts/guard/hook.sh`
(`/bin/sh -c 'p="${CLAUDE_PROJECT_DIR:-$PWD}/scripts/guard/hook.sh"; [ -x "$p" ] || exit 2; exec "$p" <guard>'`),
and `hook.sh` itself refuses (exit 2) when the guard it names, `_lib.sh` or
`_policy.py` is missing or not executable — measured: every wrapped entry
exits 2 for a moved guard, a missing `guard_bash.sh`/`_lib.sh`/`_policy.py`
or a `chmod 644` adapter, while an intact chain passes verdicts through
unchanged (allow 0, deny 2). Shell side: `mv`/`git mv`/`git checkout`/`rsync`
name their destination and their source as writes (`owner_only_parent` also
judges the parent directory of a protected path, so `mv` of the `guard`
directory itself and of `.r3-forbidden` / `LANE.json` denies); allow side:
moves between own files and `cp` out stay allowed.

**A-16 — tool outputs and extractions are writes.**
`tar`/`bsdtar`/`unzip`/`cpio` extraction destinations (`EXTRACTORS`,
`extraction_destinations`; `ditto` rides the mover model) and output targets
(`MOVE_REMOVING` model, `sort -o`, `uniq` output, `curl -o`/`wget -O`) that
name a protected path or a lane-forbidden body deny; `rpm2cpio evil.rpm |
cpio -idmv` denies on its `cpio` leg. Allow side: archives read out, `-o`
into `$TMPDIR`. Residuals, measured allow (armed and unarmed alike, which
the write model runs) and listed here rather than claimed closed (REVIEW-H.5
F-2): `7z x evil.7z` — no `7z` in `EXTRACTORS` — and cpio's copy-out output
flag `-O out`, including the mode-cluster spelling `-vardmO out`: cpio's
extraction test reads an `i` in the first three flag letters, so an `O`
hidden in a cluster is invisible to it. A closure would extend `EXTRACTORS`
and add an output-flag branch, each with paired case rows; the sandbox
refuses a lane the writes anyway.
`git log --all --oneline -- <forbidden path>` stays **allowed** — history
metadata, per the A-16 ruling, and documented as such in the guard comment.

**A-12 — one publish rule; expansion-built switches screened where they are visible.**
`GIT_PUBLISH_VERBS` (push, send-pack, push-to-checkout, `subtree push`, and
`update-ref` on `refs/tags/`/`refs/heads/` namespaces), `gh` publish verbs
and `gh api` write methods (`--method=POST/PUT/PATCH/DELETE`, including
`--method=…` with equals, and the implicit POST of `-f`/`--field`/`--input`)
deny; verbs fed through `xargs git|gh` deny; an environment assignment whose
*name* is built by expansion (`export ${X}IP=…`) is refused outright
(`expansion_switch_denied`) because the guard cannot read which switch it
becomes. An armed lane additionally denies variable-built publish arguments
(`G=git; $G push`, `git $P`, `git ${P:-push}`) under A-9's runtime-name rule.
Residual (REVIEW-H.5 F-3, measured allow armed *and* unarmed): a subcommand
built by `$(…)`/backtick — `git $(echo push)`, `` git `echo push` `` — never
enters argv for either rule; the sandbox denies a lane the network anyway,
so it is recorded here rather than claimed closed. Allow side: `git tag -l`
listing, plain `gh api` GET, `git fetch`, and the red team's push spellings
that already denied keep denying.

**A-9 — run-time-built names deny under an armed run.**
`_unfirmlink` (a symlinked path is judged at its target), brace expansion
(`brace_variants`), leading `VAR=` assignments and `--git-dir=` judged inside
`paths_denied_in`, `segment_runtime_names` (command substitution or variable
as a file name), `segment_git_env` (`GIT_DIR=`-style redirects),
`segment_stdin_program` (`… | xargs sh`, program read from stdin) and the
ANSI-C `$'…'` raw-text spelling all deny while armed; every one is
allow-paired with its literal sibling.

**A-10 — MCP payloads walked; lanes get a server allow-list.**
`mcp_payload_denied` walks the whole MCP tool payload recursively (nested
objects, lists) under `guard_paths.sh`, so `{"options":{"url":"file:///…"}}`
or `{"urls":[…]}` name their paths; a local-`file://` URL denies
(`LOCAL_FILE_URL`). `deny_loxone_writes.sh` gains the lane policy: under an
armed run (`CLEAN_ROOM=1`) a lane answers allow **only** for MCP servers its
own `LANE.json` names (`LANE_MCP_ALLOW`, empty by default → every server
denies); unarmed runs keep the historic loxone/hass verb behaviour.
Allow side: `mcp__docs__fetch` of the Loxone manual URL, own-file reads.
The payload walk is limited to `mcp__` tool calls so ordinary `edit`/`Bash`
payload text (this report's own words, for instance) is not mistaken for a
path. Residual (REVIEW-H.5 F-4): `curl
https://api.github.com/repositories/<id>/readme` stays allow armed — the
web-URL rule matches the reference by *name*, and a numeric repo id names it
only by construction, so it has no rule and no case row. The red team marked
that class defence-in-depth (the sandbox denies a lane the network); it is
listed here as accepted rather than claimed closed.

**A-11 — the opencode parser names every destination.**
`patchPaths` in `.opencode/plugins/guard.ts` (now exported for tests) reads
`*** Move to:` (the rename bypass — the destination file was written while
the parser named nothing), indented and lower-case markers, CRLF bodies
(the trailing `\r` made the destination a nonexistent file, which the path
rules allowed), git headers carrying a tab and timestamp, and — found while
testing — the **pure git rename** (`similarity index 100%`) which carries no
`---`/`+++` headers at all, only `rename from`/`rename to`; both names are
now judged. Allow side: ordinary edit/rename diffs of own files, `/dev/null`
headers excluded as before.

## Delivery: protected paths ride the patches

| patch | file | sha256 | base | apply |
|---|---|---|---|---|
| 22 | `docs/provenance/proposed-patches/22-guard-defence-in-depth.patch` | `971759d7f65dcf2a04f1357e18061f3ff9afedf6b4c5c2dba3bde18b2a28a2cb` (rerolled after REVIEW-H.5 F-1; supersedes `6ef26752…3a895`, differing from it only in the two re-pinned A-10 rows and their comment) | chain **main `5837da9` + `17` (owner-patches) → `20` → `21` → `24`** | `git apply`, 24 hunks / 9 files (`scripts/guard/{_policy.py,deny_loxone_writes.sh,hook.sh*,PARITY.sha256}`, `.claude/settings.json`, `.opencode/plugins/guard.ts`, the three `docs/provenance/owner-patches/guard-*.sh` case drivers; `*` = new file) |
| 22i | `docs/provenance/proposed-patches/22i-guard-defence-in-depth.patch` | `8736cf5ef73c695fb03adf68c926df8224a33d2049d1319c67b10191fdfaa01b` | `ha-loxone-miniserver` main `5756ec5` | `git apply`, 32 hunks / 8 files; **standalone** (no 22i chain) |

- **Apply order: 22 after 17, 20, 21, 24** (its hunks carry their bytes as
  context; chain apply proven in scratch, and re-proven as the round-trip
  below). README rows are the orchestrator's to add.
- **Round-trip proof**: fresh clone of `5837da9` → apply 17+20+21+24 →
  apply the **committed** 22 bytes → `scripts/guard`, `.claude/settings.json`,
  `.opencode/plugins/guard.ts` and `docs/provenance/owner-patches`
  byte-identical (`diff -r`) to the generation tree, and
  `bash scripts/guard/parity.sh` passes there ("12 files match"). This proof
  **caught a real defect**: the first regenerated patch carried a PARITY
  that was stale for the post-cpio `_policy.py`; fixed in scratch
  (`guard: refresh PARITY for the cpio extraction-cluster fix`) and
  re-proven. Round 2 (REVIEW-H.5 F-1) re-rolled 22 the same way: the
  patch-vs-patch diff against the superseded bytes shows **only** the two
  re-pinned A-10 rows and their comment (24 hunks / 9 files still), the
  applied trees are `diff -r`-identical everywhere else, PARITY is
  unchanged, and 22i is **not** re-rolled because no guard byte moved.
- **22i and the PARITY duty**: the integration's guard directory and
  `guard.ts` are byte-identical to the library **before 17**, so 22i carries
  the combined 17+20+21+22 guard bytes rather than 22's alone — after
  applying 22i, `diff -r` shows the integration's `scripts/guard` and
  `guard.ts` byte-identical to the library post-22 tree and its
  `guard-parity` passes (12 files). Both repositories therefore regenerate
  their PARITY **inside the patches** (22 regenerates the library's, 22i
  carries the same manifest bytes to the integration); no manual hashing is
  left for the owner. 22i also wraps the integration's five settings
  entries with its own paths, adds the second `mcp__.*` lane command
  (`guard_paths.sh`) the library gained with 17, and carries the same
  `guard.ts`; its six hook commands are byte-equal to the library's.
  22i applies clean with `git apply --check` on a fresh clone of `5756ec5`.
- Zero hunks touch rules outside the six findings: the 24 hunks sit only in
  the paths above, and the two settled neighbours (patch 17's `file://`
  denial, the A-14/A-15 clean-room resolutions from 21) re-verified
  unchanged after apply.

## Tests (19 new meta tests + case rows)

`tests/` is unprotected, so the pytest modules live directly on the branch;
the case-driver rows touch `docs/provenance/owner-patches/*.sh` and ride
inside patch 22.

- `tests/meta/patch22_support.py` + two modules apply the **shipped
  attachment itself** (chain 17→20→21→24→22 into a scratch tree, the WP-H.2
  `materialize_patch20` pattern; post-merge they switch to the committed
  tree) — the tests exercise the artefact the owner will apply, not a copy.
- `test_hook_wrappers.py` (11): wrapper form pinned (no shell-double-quoted
  guard path anywhere; every adapter keeps its entry); moved guard → every
  entry answers 2; the old form leaks 127 in the same situation (the defect
  itself, pinned); missing `hook.sh`/target/`_lib.sh`/`_policy.py` → 2;
  non-executable guard → 2; intact chain passes 0 and 2 through.
- `test_opencode_patch_parser.py` (8): imports the **exported** `patchPaths`
  from the materialised `guard.ts` with node (skipped when node is absent)
  and round-trips through it: `*** Move to:` bodies, CRLF, indented and
  lower-case markers, tab-timestamp headers, `/dev/null`, real `git diff`
  output for an edit and for a **header-less pure rename**, plus a
  hypothesis property test (generated apply_patch bodies, random ops and
  paths, CRLF or LF: the parser names exactly the destinations the body
  carries, never with a trailing `\r`).

## Case-script evidence

New rows are one per red-team bypass, each allow-paired. "base guard" =
base tree `a2f8d51` (main + 17+20+21+24) with only the **new** case scripts
overlaid — the same rows, unpatched guard.

| suite | base guard | patched guard |
|---|---|---|
| `guard-push-cases.sh` | **12 wrong** / 50 | **50 PASS, 0 FAIL** |
| `protected-files-cases.sh` | **25 wrong** / 179 | **179 PASS, 0 FAIL** |
| `guard-clean-room-cases.sh` | **30 wrong** / 387 | **387 PASS, 0 FAIL** |

Every wrong row is a `want deny → got allow`: the suites' new rows cannot
pass before the rules exist. The clean-room suite's allow rows are the same
armed-lane commands as the red team's "False positives — Allowed" list (own
reads, `uv run` tooling, `git diff`/`log`/`status`, cache reads, `$TMPDIR`
writes), and all still answer allow after the patch — the false-positive
list is preserved as measured, not assumed. The 30 base-guard misses and
the hook 127-vs-2 measurement together are the **non-vacuity proof**:
reverting the patch reintroduces exactly these failures (67 case rows fail,
and `test_unwrapped_form_would_have_leaked_127` is the pinned 127 side).

Round 2 re-measured every number above against the **rerolled** 22, on a
fresh clone of `5837da9` (chain 17+20+21+24, then the committed rerolled
bytes): patched 50/50, 179/179 and 387/387; base guard with only the new
case scripts overlaid 12/25/30 wrong, all `want deny → got allow`. The two
re-pinned A-10 rows sit in the base 30 as `{"…":"src/aioloxone/structure/index.py"}`
answers allow — the allow→deny flip the rows are supposed to pin.

## Verification

- `uv run --no-sync pytest` → **1986 passed**.
- `uv run prek run --all-files` → **all Passed** (mypy strict, ruff,
  gitleaks, protected-files, guard-parity, agent files, provenance gate,
  fast pytest).
- `uv run --no-sync mypy` → clean (strict, 137 files).
- Patch round-trip and 22i byte-parity proofs as above.
- Environmental note: the r3 lane suites intermittently fail while another
  session runs `tests/r3` concurrently in `.wt/H.3` (shared per-user lane
  scratch — observed as flaky `test_build_lane_repo` /
  `test_import_close_lane` rows during overlap windows). Re-runs with a
  quiet window are green, including the full-suite and prek runs above; the
  failures are a machine-contention artefact, not branch behaviour.

## Deviations

- The queue allowed shipping A-5 alone if the rest stalled; everything
  coded and measured cleanly, so all six findings ship together. A-5
  remains the R.3-gating part and is reported as such above.
- `guard.ts` additionally gained the pure-rename rule (found by its own
  regression test, same class as the `*** Move to:` bypass); disclosed here
  as it goes slightly beyond the finding's literal wording.
- The 22i `mcp__.*` matcher picks up the library's 17-era second entry
  (`guard_paths.sh`) as part of the byte-parity duty — without it the
  integration could not run the A-10 payload walk at all.

## Round 2 — REVIEW-H.5 closure

| finding | choice made | where it lives |
|---|---|---|
| F-1 (blocker) | **Re-pinned** both MCP rows to `src/aioloxone/structure/index.py` — the body lane-post really still holds — and made the row comment name it; patch 22 re-rolled from the same chain (its patch-vs-patch diff is only these lines), PARITY and 22i untouched | `22-guard-defence-in-depth.patch`, hunk `guard-clean-room-cases.sh @@ -888,6 +893,85 @@` (two `+` rows, comment block grown by one line); provenance commit `eb30823` |
| F-2 | **Text corrected** to the shipped scope: `EXTRACTORS = (tar, bsdtar, unzip, cpio)`, `ditto` as mover, `rpm2cpio` pipelines deny on the cpio leg; `7z x` and cpio `-O`/`-vardmO` written up as measured residuals, not claims | A-16 paragraph above; CHANGELOG entry |
| F-3 | **Text corrected**: `expansion_switch_denied` refuses expansion-built variable **names**; armed lanes also deny `$G push`, `$P`, `${P:-push}`; `git $(echo push)`/backtick stated as the residual (measured allow both switches) | A-12 paragraph above; CHANGELOG entry |
| F-4 | **Claim amended**: the numeric-id API `curl` is listed as an accepted residual (red team's own defence-in-depth class; sandbox covers it), no rule or row claimed | A-10 paragraph above |

Final committed artefacts: 22
`971759d7f65dcf2a04f1357e18061f3ff9afedf6b4c5c2dba3bde18b2a28a2cb`
(re-rolled), 22i
`8736cf5ef73c695fb03adf68c926df8224a33d2049d1319c67b10191fdfaa01b`
(byte-unchanged, deliberately not re-rolled: no guard byte moved). 22i
re-verified on a fresh clone of integration `5756ec5`: applies standalone,
its `scripts/guard` and `guard.ts` land byte-identical to the library
post-rerolled-22 tree, parity "12 files match" there. Apply order
unchanged: 22 after 17, 20, 21, 24. H.4's disaster-class check on the
re-roll: the patch-vs-patch diff contains no hunk outside the case-script
block (patch 17's `file_url_denied` site and patch 21's A-14/A-15 edits are
byte-equal in both patch generations), and the meta modules that pin those
neighbours pass against the shipped rerolled bytes.

## For the owner

1. Apply 22 **after** 17, 20, 21, 24 (chain check + apply proven); then run
   `bash scripts/guard/parity.sh` (expect "12 files match") and the three
   case scripts (expect the right-hand counts above).
2. Apply 22i on the integration at (or after) `5756ec5`; expect
   `diff -r scripts/guard` empty against the library post-22 and parity
   passing there too.
3. `proposed-patches/README.md` rows for 22 and 22i (bases, shas and the
   order above are in the table here).

## Commits on this branch

- `7adb176` provenance: propose patch 22 - guard defence in depth
- `ab71688` provenance: deliver integration mirror 22i for patch 22
- `1ec5751` tests(meta): drive the WP-H.5 guard artefacts from the shipped patch
- `a1fffc0` docs: changelog entry for the WP-H.5 guard defence in depth
- `eb30823` provenance: re-pin the A-10 MCP body rows to the structure body - reroll 22
