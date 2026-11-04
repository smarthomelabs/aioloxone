# REVIEW-H.2 round 2 — clean-room lane repositories (wp/H.2-clean-room-lane-repository @ c123899)

Round-2 reviewer (fixer), 2026-11-04 night window. Detached worktree
`.wt/review-H.2b` from `c123899`; findings committed on `review/H.2-findings-b`.
Nothing merged, nothing pushed, no live Miniserver, `CLEAN_ROOM` never set,
`~/r3-lanes` never created (and verified absent before and after), `prek`
never installed, every scratch git call with `GIT_*` scrubbed, every scratch
repository outside `~/github`. The report is the claim; this file is the
measurement — every number below came from my own commands, run against a
scratch clone of the branch tip (`$TMPDIR/opencode/h2r2-review/`, transcripts
in its `logs/`).

Verdict up front: **MERGE-CANDIDATE.** All three round-1 blockers are fixed
and hold against the real tree — a real, non-dry-run lane build succeeds from
a patch-applied clone of current `main` (`badb418`), the package imports,
the A-1 … A-4 probes find nothing inside the built lane, the round-1
calibration files build, and every planted copy still refuses, at real scale,
in both path classes and both directions. My one adversarial probe found a
body that *can* ship under a Clean-classified path — it is the exact residual
the script header itself states, and the derived-path rule catches the same
body; I rank it as a SUGGESTION with reasoning below, not a blocker.

---

## 1. Real-tree non-dry-run build (round-1's blind spot) — REPRODUCED

Scratch clone of the branch tip, `main` branch checked out at `badb418`
(today's `main`; the report built at `63599d4` — both verified), patch 20
applied with a plain `git apply` (not just `--check`), `.venv` via
`uv venv` + `uv pip install aiohttp cryptography pytest`, `R3_LANES` into the
scratch root.

| claim | my measurement |
|---|---|
| `build-lane-repo.sh protocol` rc 0 | **rc 0**; "allow-list resolves to 194 file(s); 83 derived file(s) excluded and stubbed"; `.r3-forbidden` sha `a62e42fd2939…49f4` — byte-equal to the report's (`logs/build.log`) |
| `.claude` lands as links | lane tree carries `120000 blob 2b7a412b…` `.claude/skills`, disk shows `-> ../.agents/skills`, no broken refusal, no dereference; blob equals the branch's (`git ls-tree`) |
| symlinked lanes root | `R3_LANES` through a symlinked root (`ln -s`), lane `auth`: **rc 0** (`logs/build-auth-symlinkroot.log`) |
| broken symlink refused | planted `docs/spec/broken_link.py -> ../../nowhere/missing.py` on a base branch: **REFUSED** "copy … failed (broken symlink…)", lane removed, rc 2 |
| one commit, LANE.json | `rev-list --all --count` = 1; `LANE.json` mode 444, tracked; commit `lane base (protocol, from badb418…)` |

Note: `transport` is not a lane (table rows: fixtures, protocol, auth,
structure, contract, testing, controls-*) — the first symlinked-root probe
used a name that died on the row check, correct fail; reran with `auth`.

## 2. Imports in the built lane — REPRODUCED (one label imprecision, finding 5)

`uv run --no-sync python` driver against the built lane's `src`:
`import aioloxone` OK; **43/43 modules under `src` import** (0 failures);
`CONTRACT_VERSION = 0`; `DEFAULT_ICON_UUID` bound; `AuthState.TOKEN_CHECK =
AuthState.TOKEN_CHECK: ''`; `LightControllerV2` bases `['Control']`;
`_EMPTY` bound; `protocol/const.py` binds its constant table.
Stub bodies: 198/217 module-level stub functions raise
`NotImplementedError` on a direct call; the other 19 are my probe's own
artifacts — keyword-only args raise `TypeError` at binding before the body
(`bluetooth_command`, `requires_code`, …), the asyncgen/`asynccontextmanager`
stub (`run_fake_miniserver`) returns its generator until awaited, and nine
are functions of `src/aioloxone/testing/corpus.py`, which the audit classifies
**Clean** (A.2 bootstrap) and the builder therefore copies byte-identical —
executing a real body there is by design, not a leak. Every stub body I
opened is the one-line `raise NotImplementedError('lane stub: …')`.
Cycle: `structure.index`-first and `structure.model`-first both import clean;
annotation-only edges sit under `TYPE_CHECKING` (`model.py:161`).
The runtime-cycle **refusal** exists (`build-lane-repo.sh` extracted line
739) but no fixture exercises it (finding 3).

## 3. Calibration split (finding-2 ruling) — REPRODUCED, plus my adversarial probe

*Direction "builds clean":* all four round-1-flagged files
(`scripts/guard/_policy.py`, `tests/corpus/test_a3_framing_tables.py`,
`tests/test_contract.py`, `tests/test_schema.py`) are present in the
successfully built real-tree lane (they are why the build passes now);
`tests/r3/test_build_lane_repo.py` 24/24 pass, including
`test_clean_files_sharing_isolated_boilerplate_windows_build`.

*Direction "refusals hold", at real scale, my own plants (body =
`git show 7de6aed:src/aioloxone/protocol/ll.py`, planted on base branches,
built against `R3_BASE_REF`):* byte-identical, one-comment near-copy and a
pure token-renamed copy, each under **both** a Clean allow-listed path
(`docs/spec/`) **and** the never-audited `scripts/guard/` — 6 plants,
6 FLAGS, rc 1, lane removed. Attribution matches the tiers exactly:
byte → digest rule; near → `exact run 152 >= 8, shape run 160 >= 8`;
renamed → `shape run 160 >= 8` (`logs/plant-bad.log`).

*Adversarial:* I crafted a parseable renamed copy of the same body with
51 filler statements at tokenize-safe statement boundaries, measured with
the scan's own `hit_run`: longest shared winnow run **7 < WINDOW 8** (shape;
the clean rename without fillers measures 160). Result: **the build rc 0 and
ships the body byte-identical under both `docs/spec/` and `scripts/guard/`**
(`logs/plant-adv.log`). The same body planted at its **derived** path: the
regenerated audit re-measures it at **shape share 578.95 % (violated)** →
Ported → excluded from the copy → the lane holds only the stub (0 pad lines,
6 raises). So the derived-path rule *does* catch it, exactly as the header
residual states (extracted line 91: "a rename-near-copy shorter than 8
winnowed fingerprints under a Clean-classified path is below what this scan
refuses"). Ranked as finding 1.

## 4. A-1 … A-4 probes, import round-trip, close-lane — REPRODUCED

Probe mirror (marker `cBinType, cIdentifier, cInfo, cReserved, nLen` — a body
comment, 0 hits in the lane's stub), GIT_* scrubbed, run **inside** the built
lane, 17/17 PASS: `HEAD~1` → fatal invalid object; `HEAD:legacy/README.md` →
absent; case-folded `SRC/aioloxone/protocol/ll.py` opens **the stub** and
holds no marker; marker absent from `src`/`tests`/`docs`/`git log -p`; whole
object store swept blob-by-blob — clean; 1 commit, all objects reachable; no
alternates, no remotes, `.git` a real directory; no `github`/`aioloxone/` in
the lane's git config.

Import round-trip: my lane commit at a row target → `--dry-run` rc 0 "every
patch passed the path filter; nothing was applied"; real import rc 0, branch
`wp/R.3-protocol` tip blob **sha256-equal** to the lane tip (verified
independently, not just the script's line), preamble commit
`refactor(protocol): lane base state — remove derived, restore stubs (WP-R
R.3, WP-H.2 import)` **precedes** the lane commit and removes the derived
body at the touched path (lane-base state, absent), throw-away worktree gone.
Refusals: a lane commit touching `scripts/guard/evil.sh` **and**
`src/aioloxone/transport/session.py` → rc 2, both paths named, no branch, no
worktree residue. An `--allow-empty` lane commit refuses the series with a
misleading "conflict or malformed" message (finding 2).

Close-lane: refuses dirty ("the lane has uncommitted changes"); refuses
unimported without `--force`; **`--force` on the never-imported `auth` lane
prints the honest wording** — "no wp/R.3-auth branch exists … this lane was
never imported, and nothing of it survives beyond this removal" — NIT-5 fix
confirmed live; close of the imported lane removed only the lane and left
`wp/R.3-protocol` with the correct "stays for the owner" line; absolute
path outside the lanes root refused.

## 5. Lane gate — REPRODUCED exactly

`git diff $(git merge-base main HEAD)..HEAD --name-only` (11 files) through
`run_gate.sh --blocking --prerewrite $(cat docs/provenance/prerewrite-rev)`
on the branch tip: `similarity ran, flagged 0`; `prerewrite ran, flagged 0`
(was 1 — the `r3_support.py` `_load`/`touch` reword is real and commented);
`citations ran, flagged 14`; exit 1. All 14 hits are `CHANGELOG.md`
fork-history lines (`fork`, the `pyloxone`/`d266d8e` row, `climate.py:262`) —
`citations.json` path counter: `{CHANGELOG.md: 14}`, nothing beyond that set.
Plain `main`'s `CHANGELOG.md` alone through the same gate: **flagged 14** —
identical residual, pre-existing (finding 6 for the orchestrator).

## 6. Full battery — REPRODUCED

| check | result |
|---|---|
| `uv sync --frozen` once, `uv run --no-sync pytest` | **1918 passed**, 0 failed (exact report number) |
| `uv run --no-sync prek run --all-files` | **18 hooks Passed** (gitleaks, mypy --strict, protected-files, guard parity, provenance report-only, pytest-fast included) |
| `uv run --no-sync mypy` | Success, 130 files |
| `ruff check .` / `ruff format --check .` | clean / 131 files formatted |
| `git diff main..HEAD -- scripts/guard/ scripts/r3/ docs/provenance/owner-patches/` | **0 bytes** |
| guard parity | 11 files match `PARITY.sha256` |
| patch 20 sha | `45accaf36f9b…3b75` ✓; `git apply --check` clean on the tip, on `main` = `badb418` **and** on `63599d4`; plain `git apply` on a `badb418` clone succeeded and built (delivery row holds at today's main too) |
| delivery table | path / sha / generated-against / apply-after-17 / integration mirror duty present verbatim; patch touches exactly 11 files, 1696 insertions; new scripts carry mode 100755 and arrived executable through a plain apply |
| trailers | `git log main..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'` empty |
| secrets | pattern sweep over the branch diff (password/token/jwt/salt/serial/MAC/IP/NFC terms): only redaction-prose lines; gitleaks hook Passed |
| residue | `~/r3-lanes` never existed; no lane writes under `~/github`; scratch worktrees all pruned. One **pre-existing** stray: `~/github/wt/aioloxone-main` (detached, `cdcfdce`, dated 2026-11-02 — predates H.2; dispatch would refuse it today, which is the designed A-17 behaviour) — finding 7 |

## 7. Design conformance on the regenerated patch — HOLDS

Allow-list in `build-lane-repo.sh` matches the prompt's list item for item
plus every Clean audit file; cross-lane stubs present (the protocol lane
carries `transport/`, `contract.py`, … stubs — A-1/A-2 layout); `legacy/`,
`dist/`, `docs/rework/` absent; `src/aioloxone/cli/__init__.py` present and
legitimately Clean (audit A.15 — byte-identical copy, as designed); missing
`similarity.py` moved aside on the real tree → `FileNotFoundError` → REFUSED,
lane removed, rc 1 (fail closed); stub-source deviation (committed snapshot,
not fresh stubgen) still stated; one lane commit, `LANE.json` 444 tracked;
dispatch `--dry-run`: refuses a registered stray worktree outside
`$R3_SHARED/.wt` (created one, exact A-17 message), refuses a shared checkout
not on `main` (checked out `plant-bad`, exact message — the parked
`wp/A.2-day-wip` checkout is refused by this same rule), refuses an existing
lane, refuses unknown lane names; NIT-7 confirmed dead: no shared-checkout
exclude entries for `.r3-forbidden`/`.r3-removal` anymore, no "empty removal"
wording. The `cp -pP`/binding/tiering hunks weakened none of these — every
refusal above ran against the round-2 patch bytes.

## 8. Findings, ranked

1. **[SUGGESTION] `scripts/r3/build-lane-repo.sh` (patch, Clean tier,
   extracted lines 994–1017; stated residual line 91)** — an adversarial
   renamed body with deliberately sub-window continuity (my measured run 7 <
   WINDOW 8, shape *share* 578.95 %) builds and ships under Clean-path
   classes (`docs/spec/**`, `scripts/guard/**`). Ruling: not a blocker. The
   threat model puts the adversary in a lane, where it cannot reach `main`;
   planting requires a human-reviewed commit to an allow-listed path, the
   script discloses the residual, the round-1 ruling chose this exact scope,
   and the same body at any derived path is caught (audit re-classification
   → stub; measured). Defence-in-depth if the orchestrator wants it: for
   Clean-tier files also flag when `scan_source` share exceeds the gate's
   `SHARE_MAX` (percentage rule) — my body scores 578 % — while absorbing
   the four calibrated files' isolated windows through
   `allowlist.toml`-style entries instead of a different unit.
2. **[NIT] `scripts/r3/import-lane.sh:242-244` (patch)** — an
   `--allow-empty` lane commit (a historically real R.3 idiom) makes
   `git am` stop with "Patch is empty", and the script blames "conflict or
   malformed patch" (reproduced live). The refusal direction is right
   (fail-closed, nothing kept); fix: name the empty patch
   (`git am --allow-empty`, or detect `Patch is empty` and say which commit
   is empty).
3. **[NIT] `scripts/r3/build-lane-repo.sh:732-741` (patch)** — the
   runtime-required import-cycle refusal ("refuses the build loudly") is
   implemented but not pinned by any fixture row; the tested cycle only
   exercises the TYPE_CHECKING prune. Add a cycle whose edges are all
   runtime-required (base class + re-export) asserting rc ≠ 0 and the ring
   message — the report claims the behaviour, so the suite should own it.
4. **[NIT] `docs/rework/reports/WP-H.2.md` §Real-tree end-to-end** —
   "43/43 stub modules import" slightly mislabels the artefact: the 43
   modules under `src` include byte-identical Clean copies
   (`testing/corpus.py`, `cli/__init__.py`) whose bodies execute. The
   measured claim holds (43/43 import; stub callables raise); state
   "43 modules under `src` (stubs + copied Clean files)".
5. **[NIT][REPORT-ACCURACY, positive] `docs/rework/reports/WP-H.2.md`** —
   every number I audited for round 2 matched my independent measurement
   (1918, 18 hooks, 194/83, `a62e42fd…`, 14 citations, sha `45accaf3…`,
   both plant-direction flag lists). The round-2 section performed the
   previously-missing real-tree build; no claim found to be extrapolated.
6. **[PRE-EXISTING][orchestrator] `CHANGELOG.md` + `citations.py`** — the
   blocking gate still exits 1 for *every* branch touching the root
   CHANGELOG because of 14 released fork-history lines; plain `main` alone
   reproduces them (measured both ways). The branch-owned flags are gone
   (prerewrite 1 → 0, citations 15 → 14). The tool-vs-repo mismatch must be
   settled once, centrally (same ask as round 1; not this package's).
7. **[PRE-EXISTING][owner checklist] `~/github/wt/aioloxone-main`** — a
   detached stray worktree of the shared repo (Nov 2, predates this
   package). During the R.3 window `dispatch.sh` will refuse it (verified
   rule live); it must be removed or registered before the first dispatch.

## 9. Decision

**MERGE-CANDIDATE.** Round-1 blockers 1–3 are each independently re-proven
fixed at real scale, both directions of every required proof reproduce with
my own plants, the mandatory real-tree build (and its whole downstream:
imports, probes, round-trip, close) works end to end against current `main`,
and the branch reaches the cleanest gate state the repository currently
permits (only the pre-existing CHANGELOG residual keeps the exit at 1, with
the identical measurement on plain `main`). Findings 1–4 are hardening and
wording, none blocks the merge; 6–7 belong to the orchestrator/owner
checklist, not to this package.

Overall assessment: **approve** (merge is the orchestrator's call; this
review commits nothing to the branch under review).
