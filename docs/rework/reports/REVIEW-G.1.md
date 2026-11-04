# REVIEW-G.1 — Lane isolation (dispatch, sandbox, owner patch 17, RUN-R.3)

**Branch under review:** `wp/G.1-lane-isolation`, tip `2565505`, 6 commits off `main` `a14db66` (checked at review start — `main` had not moved).
**Reviewer worktree:** `.wt/review-G.1` on `review/G.1-findings`. Review-only: nothing fixed beyond this file; scratch git strictly under `$TMPDIR` via independent clones (never shared worktrees; shared `worktree list` unchanged at 62 entries throughout).
**Method:** every headline claim reproduced from scratch, not read from the report.

## Summary of measurements

- **Tests:** `tests/r3` **17 passed**; `tests/meta` **28 passed**; full suite **1873 passed** (= 1856 base + 17 new, no drift); `prek run --all-files` every hook Passed (0 Failed).
- **Scope:** branch touches exactly the declared 14 files (+ this review file). `.claude/settings.json` `1f86570b…` and `opencode.json` `1d0fb752…` **byte-identical to main**; `scripts/guard/**`, `docs/spec/**`, `LIVE-CHECKS.md`, `src/**`, `tests/**` outside `tests/r3`, `AGENTS.md`, `pyproject.toml`, `uv.lock`, `.github` **untouched**. Trailer grep `a14db66..HEAD` empty. `git status --short` clean.
- **`--fixup` fold:** `64e1378` differs from the orphan `ea30119` by **only** `RUN-R.3.md`; same parent `904566a`; `ea30119` is not an ancestor of the branch. Only the runbook commit was rewritten — changelog `c241cba` and report `2565505` sit on top and are untouched. No other commit rewritten.

## Findings (ranked, `file:line` + fix)

1. **[SUGGESTION]** `scripts/r3/dispatch.sh:1-185` — the script's own header (line 4–5: *"a lane host never calls it"*) and report §1.3 assert that the `--no-verify` removal is unreachable by a **lane**, but **nothing enforces it**. Measured two ways:
   - the patch-16 guard denies a lane's **own** bypass (`git commit --no-verify` → exit 2, `git commit -n` → exit 2 — good, G-6 holds), **but** a lane running `bash scripts/r3/dispatch.sh <otherlane>` is **allowed** (guard exit 0), and dispatch then proceeds (dry run printed `worktree add …/R.3-beta` and a `--no-verify` removal for a sibling);
   - dispatch.sh contains **no** cwd / `.wt/*` / `CLEAN_ROOM` self-refusal (grep found none; the only `.wt` references are the refusal scan for strays and the created-lane path).

   Why this is only a SUGGESTION and not a PROBLEM: the security-critical primitives still hold. dispatch.sh **never opens a file** — its removal is a pure `git rm` of `.r3-forbidden ∩ row`, so a rogue lane invoking it cannot read a forbidden body; it can only mint an orchestrator-shaped `refactor(<lane>): remove derived implementation` commit and an extra worktree. During a real window the shared checkout is on `main` by design (checklist step 1), so the branch-refusal is intentionally absent — the missing guard is not covered by the other refusals. Fix (any one, cheap): (a) a self-check at the top of `dispatch.sh` — refuse if `git -C "$(pwd)" rev-parse --show-toplevel` resolves under `$SHARED/.wt/`, or if `CLEAN_ROOM=1` is set (dispatch is the orchestrator's, which the runbook already states never arms it); or (b) patch 16 add `scripts/r3/dispatch.sh` and `scripts/r3/gate.sh` to the protected list / deny their invocation under a clean-room run. Then soften the header sentence to match what the artifact delivers.

2. **[NIT]** `docs/rework/reports/WP-G.1.md:333` — report §7 prints `uv run pytest tests/r3 tests/meta` → **`49 passed`**; measured **45** (17 r3 + 28 meta). Report-vs-artifact; the substance (17 r3, 28 meta, all green) reproduces, only the summed figure is stale. Fix: `49` → `45`.

3. **[NIT][PRE-EXISTING-by-concurrency]** `docs/rework/reports/WP-G.1.md:62-65` — report §1.1 says the live `worktree list` shows *"exactly three trees outside the shared checkout"*. At review time it shows **12** — the three named strays **plus** nine `$TMPDIR/opencode/G.3/cases-*` created by the in-flight sibling G.3 (detached `a14db66`). This is expected sibling concurrency, not a G.1 defect: `dispatch.sh` refuses on **any** stray outside `$SHARED`, the checklist names the three with their detached revs (all three verified still present), and the checklist itself instructs re-checking with `worktree list`. No action needed for merge; if the report is refreshed, note "three named + any sibling-in-flight strays".

## Ruling on the `--no-verify` disclosure (runner call-out 2)

**Acceptable documented design.** Reasons, each measured:
- The removal commit is orchestrator-side, made **before any host starts**; a mid-removal tree (lane bodies deleted, not yet rebuilt) cannot pass the prek fast-tests/mypy hooks **by construction** — that tree *is* the removal — so the hooks have nothing valid to judge.
- The hard rule "never work around a guard" targets **lanes**, and patch 16 **does** deny a lane `-n`/`--no-verify` (measured exit 2 for both forms). The skipped hooks are `fast-pytest`/`mypy` which the report names as unable to judge this state; the binding verdict is `--gate` at report-done plus the review.
- It is disclosed in **both** the script header (`dispatch.sh:62-70`) and report §1.3, as required.
- It is not lane-reachable **except** via finding 1 (running `dispatch.sh` itself), which does not let a lane skip *its own* hooks or read a body — so the disclosure is honest, not a workaround smuggled into a lane.

If finding 1's guard is added, the claim "cannot be reached by a lane" becomes literally true; until then it is an aspiration the artifact does not fully meet — noted, not merge-blocking.

## Ruling on patch 16 + 17 stacking for the owner

**Order-independent with the current G.3 text; no re-stack hazard today.** Built the guard chain in throw-away trees:
- `17` on `05 06 07 08 15` → `--check` **clean**; on `05 06 07 08 09 15` → **clean**; on `05 06 07 08` (no 15) → **clean**; on `05 06 07` (no 08) → **clean**; on `05 06` → **rejected** (`settings.json:41`, needs `07`); on pristine `main` → **rejected**. Matches report §3.1 exactly.
- **Both full orders produce a byte-identical tree:** `…15 → 16 → 17` and `…15 → 17 → 16` apply cleanly and yield `_policy.py` sha `5388e88c…` identical and an empty full-tree `diff -rq`. `17`'s `_policy.py` hunk inserts `file_url_denied` at base ~2024 in `mode_path`; `16`'s nearest `_policy.py` hunks are `mode_writes` @base 1988 and `edit_rules` @base 2097 — a disjoint gap. **Recommendation to the owner:** the README disclosure (re-stack `17` on the merged guard with `git apply --check`, never `-3`) is a *correct general precaution*, but with G.3's `16-protected-writes-v2.patch` as it stands there is **no sequencing hazard** — the owner may apply `15 16 17` in README order or `15 17 16` and get the same tree. `17` is not on the G.3 branch (confirmed), and G.1∩G.3 file overlap is **empty**; the README count sentence (`Eighteen` vs `nineteen`) is the only intended collision and the orchestrator resolves it.

## Patch 17 content vs findings G-8 / G-3 / G-7 (checks)

- `.claude/settings.json` denies `mcp__rea`, `mcp__chrome-devtools`, `mcp__claude-in-chrome`, `WebFetch`, `WebSearch` (WebFetch moved out of `ask`); `mcp__.*` matcher gains a second hook → `guard_paths.sh`; a `sandbox` block with `enabled:true`, `failIfUnavailable:true`, `allowUnsandboxedCommands:false`, deny-read roots, `allowRead:["."]`, package-index network. All verified on the applied tree (`test_settings_after_17…` green; I replayed the JSON independently).
- `_policy.py` `file_url_denied` denies `file://` under `url`/`href`/`uri`/`file_path`/`filePath`/`path`/`notebook_path` when `clean_room_armed()`, called first in `mode_path` (built tree: `def file_url_denied` @2025, called @2046). Lands in the BUILT (05–08+15) `mode_path` region as required.
- `opencode.json` equivalent present (`webfetch: deny`, `rea_*`/`chrome-devtools_*`/`claude-in-chrome_*`/`kubernetes-mcp-server_*: false`). README row present: "**no — R.4 reverts it**". **No secrets** in the patch (gitleaks Passed; grep for secret-shaped tokens empty; `PyLoxone` already in main's baseline, so no new name leak).

## `file://` hole — open before 17, closed after, inert unarmed (independent replay, my own trees)

Payload `mcp__chrome-devtools__navigate_page {url:"file:///tmp/anywhere/README.md"}`:

| tree | armed? | exit | verdict |
|---|---|---|---|
| `05 06 07 08 15` | CLEAN_ROOM=1 | **0** | hole OPEN (G-8) |
| `05 06 07 08 15 17` | CLEAN_ROOM=1 | **2** | CLOSED ("every file:// URL is denied") |
| `… 17` | CLEAN_ROOM unset | **0** | inert, unarmed |
| `… 17` in-lane MCP `path:"README.md"` | CLEAN_ROOM=1 | **0** | still allowed (denies URLs, not tools) |

Reproduces `test_the_file_url_hole_is_open_before_17_and_closed_after` from independently built trees.

## Sandbox probe table — package probe (real machine) + my added probe

Package probe `R3_LANE_DIR="$PWD" bash scripts/r3/sandbox-probe.sh G.1` — **12/12 OK, exit 0** (6 deny-read, 3 deny-list "Operation not permitted", 2 allow-read, 1 allow-dir PDF cache); `--no-sandbox` control **exit 0**, every target readable → denials are the OS, not missing files. Matches report §2.1/§2.2.

**My added probe** (not in the package), same profile, extra checks:

| probe | result |
|---|---|
| `read(2)` syscall (`head -c`) on `PyLoxone/README.md` | **denied** "Operation not permitted" |
| `ls` the **reference root** `$HOME/github/PyLoxone` | **denied** (subpath, not just a README) |
| `read(2)` a **deep** path `$SHARED/src/aioloxone/__init__.py` | **denied** |
| `ls $SHARED/.wt` (enumerate **sibling** lanes) | **denied** |
| `README.md` in the lane (control) | **readable** |
| write **INTO** a denied root (`: > $REF/.r3-review-write-probe`) | **ALLOWED by design** — the profile is `file-read*`-deny only; writes are the guard's job (`sandbox.sb:8-10`). `rm` inside the sandbox then failed ("Operation not permitted"), so the file persisted; **cleaned up outside the sandbox and confirmed gone.** |

The write-into-denied-root result is expected and documented (Seatbelt read-deny; the guard + patch 16 own writes; `sandbox.sb:8-10` says so), but it is worth stating plainly: the reference root is **read**-guarded by the profile and **not write**-guarded by it — a lane could plant files there unless patch 16's write rules cover it. Informational; the OS layer is a *read* sandbox by design.

## Verification table

| check | command | result |
|---|---|---|
| tests/r3 | `uv run --no-sync pytest tests/r3 -q --no-cov` | **17 passed** |
| tests/meta | `uv run --no-sync pytest tests/meta -q --no-cov` | **28 passed** |
| tests/r3 + meta | (report claims 49) | **45** — NIT-2 |
| full suite | `uv run --no-sync pytest -q` | **1873 passed** |
| help-pin (WP-G.4) | `pytest tests/provenance/test_run_gate.py -k help` | **2 passed**; gate block's last 3 lines byte-equal `run_gate.sh --help`, `--prerewrite 7de6aed` = committed pin |
| prek | `prek run --all-files` (`UV_FROZEN=1`) | every hook Passed |
| G-15 refusal (real shared) | `dispatch.sh --dry-run protocol` vs `$R` | **exit 2**, names `wp/A.2-day-wip`, worktree count unchanged 62→62, no `.wt/R.3-protocol`, no branch |
| dry-run purity (throw-away) | `--dry-run alpha` | HEAD unchanged, no `.wt`, no lane branch |
| real run removal purity | audit∩row with a Clean-in-row (`keep.py`) **and** a Ported-not-in-row (`test_extra.py`) | removal = **`a.py` + `test_a.py` only**; `keep.py` and `test_extra.py` both stay (stricter than report's own case) |
| pins exported | start line | `R3_FORBIDDEN_SHA256` **recomputes** to the file; `R3_REMOVAL` == removal HEAD == `.r3-removal`; `R3_PREREWRITE=7de6aed` |
| three modes | `ls -l .r3-*` | all **0444** |
| 4 preflight pins | run in my lane | core.bare=false PASS; hash-vs-env PASS; `merge-base --is-ancestor $R3_REMOVAL HEAD` rc0 PASS; no-MCP shape documented (`claude`/`opencode` both installed here) |
| each refusal isolated | `test_refuses_{not_on_main,core_bare,stray,prunable}` | each passes alone |
| non-vacuity | `test_non_vacuity[core.bare,chmod]`, `test_removing_one_deny_line…` | **PASSED**; and I mutated the **real** `dispatch.sh` `chmod 444→644` → mode test **FAILED** (`644, not 444`), reverted clean |
| patch 17 byte-identity | two independent full builds `05 06 07 08 09 15 17` | all four shas equal the report's (`a7a884…`,`0728c2…`,`ac91ce…`,`12898c…`); `git apply -R --check` clean |
| trailing-whitespace | committed patch | **0** trailing-ws lines; the one blank context line (`patch:120`) is stripped-to-empty and `git apply` accepts it |
| version claims | `claude --version`/`--help`, `opencode --version`/`--help` | Claude **2.1.280** with `--strict-mcp-config` + `--mcp-config`; OpenCode **2.2.0**, **no** strict flag, **no** sandbox block, `opencode mcp list` exists — all report claims reproduced |
| hand-offs | grep | NIT-2 unset-`CLEAN_ROOM` line in **both** dispatch start lines (`dispatch.sh:351-353`) and RUN-R.3 (`:257`); F-9 quote-the-name paragraph (`RUN-R.3:342-348`), literally obeyable |
| WP-G.10 citation | grep | §2 cited (`RUN-R.3:142`), `transport` row **not** pasted (only `transport.md` as a spec name in the `testing` row); WP-G.10 §2 present and merged |
| scratch trees | `worktree list` | runner's `g1measure/g1measure2/wtcheck` gone; **my** clones pruned; shared list unchanged (62) |

## §8 falsification — report's own "how to falsify", run where possible

1. **Refusals isolated:** reproduced (see table) — each names itself, none writes; `test_dry_run_writes_nothing` is the fourth face. ✔
2. **Removal purity:** reproduced with a **stricter** fixture than the report's (added a Ported file *not* in the row) — removal holds neither more nor less than audit∩row. ✔
3. **Hash pin:** `shasum -a 256 .r3-forbidden` == exported `R3_FORBIDDEN_SHA256` byte-for-byte. ✔
4. **Patch 17:** §3.1/§3.2 rebuilt independently (matrix + byte-identity + reverse); §3.3 pair replayed; `file://` inert with `CLEAN_ROOM` unset. ✔
5. **Sandbox:** §2.1 exit 0 unmodified; §2.2 control exit 0 (no target missing). ✔
6. **Runbook coherence:** `test_run_gate.py -q` help-pin green; `tests/meta` green; `grep 'Non-lane runs'` → `RUN-R.3:257`; `grep 'unquoted'` → `RUN-R.3:343`. ✔ (One stale summed figure: 49→45, NIT-2.)

## Overall

All six findings G-3/G-4/G-7/G-8/G-14/G-15 are closed by the artifacts as claimed and independently reproduced. Patch 17 delivers exactly what G-8 needs (measured hole open→closed→inert). The `--no-verify` design is acceptable and honestly disclosed. Patch 16+17 stacking is safe with current G.3 text. The single substantive item (finding 1) is a defense-in-depth gap in an *assertion* (`dispatch.sh` is not self-refused against a rogue lane invocation), not a breach of any security primitive — the lane still cannot skip its own hooks nor read a forbidden body through it. Both NITs are cosmetic. No blockers.

**MERGE-CANDIDATE**
