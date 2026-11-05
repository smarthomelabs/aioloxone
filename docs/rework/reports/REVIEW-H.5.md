# REVIEW-H.5 — WP-H.5 guard defence in depth (proposed patches 22 + 22i)

Branch `wp/H.5-guard-defence-in-depth` @ `fe40ab1` (base `5837da9`).
Reviewer ran everything below in a detached worktree plus scratch clones
outside `~/github` (GIT_* scrubbed); the shared checkout and the other
`.wt/*` were not touched. Nothing merged, nothing pushed.

**Verdict: NOT MERGED.** One defect in the shipped artefact (patch 22's own
clean-room case driver cannot pass on the tree the patch produces) and three
report/CHANGELOG claims that the shipped code does not back. The A-5 fix —
the R.3-gating half — measures solid and is ready once the driver rows are
re-pinned and the claims corrected; nothing else blocks.

## Findings, ranked

### F-1 (blocker: the delivered case-script evidence fails on the delivered patch)

`docs/provenance/proposed-patches/22-guard-defence-in-depth.patch:166` and
`:175` — the two new rows

    check deny on guard_paths.sh 'mcp:mcp__x__load%{"binary_path":"src/aioloxone/protocol/ll.py"}' "$lane"
    check deny on guard_paths.sh 'mcp:mcp__anything__inspect%{"path":"src/aioloxone/protocol/ll.py"}' "$lane"

assert deny for reading `src/aioloxone/protocol/ll.py` in **lane-post**, but
the driver builds lane-post with `ll.py` *rebuilt from the spec*
(`guard-clean-room-cases.sh`, the `lane-post` setup: the removal commit
deletes it and `printf 'rebuilt …' > $scratch/lane-post/src/.../ll.py`).
G-4's rule — and the same suite's own rows 622/623/652 — allow an armed lane
to read its own rebuilt file; `still_derived_body` (`_policy.py:1484`)
returns False for it. The row comment's premise ("lane-post still holds the
body") is true for `src/aioloxone/structure/` (`index.py`), not for `ll.py`.

Measured on a fresh clone of `5837da9` → 17 → 20 → 21 → 24 → committed 22:
`guard-clean-room-cases.sh` answers **385 PASS / 2 FAIL**, not the claimed
387/387 (`docs/rework/reports/WP-H.5.md:163`, repeated at `:170-173`, in
`CHANGELOG.md:471-473` and in `a1fffc0`'s body). Reproduced twice; both rows
print an empty verdict (plain allow). The MCP walk itself is **correct** —
the identical payload against the body lane-post really holds
(`{"path":"src/aioloxone/structure/index.py"}`) denies, and denies it stays
after the A-15 shuffle. So A-10 closes at rule level; what is broken is the
evidence row and the counts built on it.

*Fix (owner regenerates the patch; reviewer fixes nothing):* re-pin both rows
to `src/aioloxone/structure/index.py` (or run them in `$pre`). Verified in
scratch: both deny against the patched guard, both still answer allow
against the base guard, so the base counts stay 30 and the patched counts
become the claimed 387/0. Update `WP-H.5.md`, `CHANGELOG.md` only if the
numbers move.

### F-2 (misreport: extractor classes claimed closed are open)

`docs/rework/reports/WP-H.5.md:40-47` ("`tar`/`unzip`/`7z`/`bsdtar`/`rpm2cpio`
extraction destinations…", "including the `cpio` mode-cluster spelling
(`-vardmO out`…)", echoed at `CHANGELOG.md:457-458`). The shipped
`_policy.py` has `EXTRACTORS = ("tar", "bsdtar", "unzip", "cpio")` (patch
line 439) — **no `7z`, no `rpm2cpio`** — and cpio's extraction test is
`"i" in word[1:4]` (`_policy.py:2507`), which does not model a `-O` output
hidden in a mode cluster. Measured against the patched guard (armed and
unarmed alike — the write model runs unarmed):

    7z x evil.7z                                      → allow (rc 0)
    cpio -vardmO scripts/guard/protected-paths.txt …  → allow (rc 0)
    rpm2cpio evil.rpm | cpio -idmv                    → deny  (it is the cpio leg)

`ditto` is covered (it is in `SHELL_MOVERS`), and everything the package
deliverable 2 actually listed (`tar x`, `unzip`, `bsdtar`, `ditto`,
`cpio -i`) closes. *Fix:* either add `7z` to `EXTRACTORS` and an output-flag
branch for `cpio -O`/`-…*O* clusters with paired case rows, or correct the
report and CHANGELOG to the shipped scope. As written the artefact promises
more than it does.

### F-3 (misreport, minor: `$(…)`-built publish verbs are not refused)

`WP-H.5.md:54-56` says a switch built by `$(…)`/backtick/variable expansion
"is refused outright (`expansion_switch_denied`)". `expansion_switch_denied`
only refuses *environment-variable names* built by expansion
(`export ${X}IP=…`) — that rule works and is allow-paired. The publish side
keeps gaps the red team's patch-19 list already named: measured armed —
`git $(echo push)` → allow, `git \`echo push\`` → allow (while `P=push; git
$P`, `git ${P:-push}`, `G=git; $G push` and the array form deny). The A-12
finding rows themselves all close. *Fix:* deny an unresolvable expansion in
git subcommand position (armed), with a case row, or amend the sentence and
record the residual (sandbox still denies the lane the network anyway).

### F-4 (gap, minor: one red-team command has no row and stays open)

Package deliverable 8 promises "one deny row per red-team command"; A-9's
`curl https://api.github.com/repositories/<id>/readme` has no row in any
case script and still answers allow armed (`mcp_payload_denied`'s web rule
needs the reference *named* in the URL; a numeric repo id does not name it).
The red team itself marked that class defence-in-depth (sandbox.sb covers
it). *Fix:* add the rule+row (numeric-id API URLs are the reference by
construction), or list it as an accepted residual in the report.

## Per-finding closure (measured, not read)

| finding | status | evidence I reproduced |
|---|---|---|
| A-5 | **closed** | all six wrapper commands identical and answering **2** for moved/missing/non-executable guard (measured directly); old form answers **127** in the same situation (pinned by `test_unwrapped_form_would_have_leaked_127`); `hook.sh` chain passes 0/2 through; moves/parents/extractors/output-flags all deny — every red-team A-5 command is a deny row, paired allows present; patched `protected-files-cases.sh` **179/179**, base guard **25 wrong**; OpenCode plugin still fails closed (`guard.ts:93` throws on null status/timeout). |
| A-9 | **closed except F-4** | every listed spelling denies (variable-built names, `$'\x50…'`, brace expansion, stdin programs, `env -S`, leading `VAR=`, `--git-dir=`, firmlink), allow-pairs pass; patched clean-room rows PASS, base **15 of the 30**. |
| A-10 | **closed at rule level; F-1 breaks the evidence** | every red-team payload denies (single-slash `file:`, `target`/`source`/`binary_path`/`options.url`/`urls[]`/`view-source:`, brightdata scrape, MCP-as-reader body read measured against a real body); armed server allow-list denies all (`LANE_MCP_ALLOW` empty); walk is gated `clean_room_armed()` so owner MCP sessions are untouched; deny_loxone_writes' new early `*) exit 0` is redundant with the pre-existing top case, not a weakening. |
| A-11 | **closed (+ disclosed deviation)** | parser drives the shipped exported `patchPaths` (node); real `git diff` edit and **header-less pure rename** rows; non-vacuity proven in scratch: pre-fix parser on the same real rename diff returns `[]` (both names re-pin to the guard's edit rule, which denies protected destinations); CRLF/indent/lower-case/tab-timestamp rows pass; hypothesis round-trip names exactly the destinations, no trailing `\r`. Pure-rename addition verified beyond the finding's wording, as disclosed. |
| A-12 | **closed (F-3 wording aside)** | `send-pack`, `push-to-checkout`, `subtree push`, `update-ref refs/{tags,heads,remotes}/`, xargs-fed git/gh, explicit and implicit `gh api` writes, `gh release/pr`, `twine`, `uv publish`, `export ${X}IP=` — all deny unarmed **and** armed (measured); allow neighbours (`git update-ref refs/backup/…`, plain `gh api`, `gh pr view`, `twine check`) allow. |
| A-16 | **closed** | `mv .r3-forbidden` / `mv LANE.json` deny (clean-room and protected rows); `git log --all --oneline -- <forbidden>` stays allowed and is documented as metadata in the driver block. |

## Gates and round-trips (my numbers)

- `uv run --no-sync pytest` → **1986 passed** (188 s), matching the claim; no
  r3 flakes observed (no concurrent-window failures in this run).
- `uv run prek run --all-files` → **all Passed** (incl. gitleaks, mypy
  strict, protected files, guard-parity, fast pytest).
- `uv run --no-sync mypy` → clean, 137 files.
- Provenance gate, blocking, over the branch's 7 touched files with the
  pinned `--prerewrite`: similarity **ran, flagged 0**; prerewrite **ran,
  flagged 0**; citations **flagged 14 — all pre-existing** (reproduced on
  main's untouched `CHANGELOG.md`; every hit is at lines 79-214, the branch's
  added block at 443+ is clean). Exit 1 on citations is expected until
  WP-F.5; nothing on this branch adds a flag.
- Patch 22 round-trip (fresh clone of `5837da9`): `git apply --check` **clean
  at every step** 17 → 20 → 21 → 24 → 22; all **12 PARITY lines re-hash** on
  the final tree; `scripts/guard/parity.sh` → "12 files match"; committed
  blob sha `6ef26752…3a895` **verified**. No unrelated rules touched: patch
  22 removes lines added by 20 — none; by 21 — only the PARITY line it must
  refresh; by 17 — exactly the two intended sites (the `file://` predicate
  extended to all `file:` spellings, strictly stronger, G-8's seven keys
  unchanged; the unwrapped hook commands replaced). Patch 21's A-14/A-15
  behaviour verified alive: all 81 allow rows of the patched clean-room
  suite pass (the 2 FAILs are deny rows), and the RUN-R.3-vs-guard tests are
  green in pytest.
- Case drivers on the patched tree: push **50/50**, protected-files
  **179/179**, clean-room **385/387** (see F-1). Base guard + new drivers
  (base = 5837da9+17+20+21+24, case scripts overlaid): **12 / 25 / 30
  wrong**, exactly as claimed, every base failure a want-deny row.
- Patch 22i: blob sha `8736cf5e…a01b` **verified**; `git apply --check` clean
  **standalone** on a fresh clone of integration `5756ec5`; after apply,
  `diff -r scripts/guard` and `guard.ts` **byte-identical** to the library
  post-22 tree; integration `parity.sh` → "12 files match"; the six hook
  commands **byte-equal** the library's, matchers identical, the 17-era
  second `mcp__.*` entry present; 32 hunks / 8 files as documented.
- Hygiene: no attribution trailers in `5837da9..HEAD`;
  `docs/provenance/owner-patches/**` untouched by the branch (case scripts
  ride only inside the patch); `proposed-patches/README.md` and the NIGHT
  log untouched vs the branch's own base (the `main...HEAD` three-dot noise
  is the orchestrator's amended base, confirmed non-finding); CHANGELOG
  entry in house voice (numbers to be corrected per F-1/F-2); report counts
  match disk (11+8 tests, 24 hunks / 9 files, listed locations).

## Path to merge

Owner (or a re-run of WP-H.5): re-pin the two rows (F-1), reconcile F-2's
claims with the code one way or the other, fix or scope F-3/F-4 wording,
regenerate 22 (and 22i if guard bytes move — F-2's code option moves them),
re-run the three drivers and the meta modules, update the two count claims.
F-1's fix does not change any guard byte, so 22i and PARITY stay untouched
under the wording-only options. Everything else reviewed here is merge-ready.
