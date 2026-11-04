# Night log: aioloxone — 2026-11-04 (WP-G packages wave)

Orchestrator: fifth night, running into the 4th. The WP-G wave from
`docs/rework/queue/G-QUEUE.md` (second review 2026-11-03: guards G-1…G-17,
spec T-1…T-82): dispatch each package to a fresh runner with the run prompt
from the queue, review with `docs/rework/queue/REVIEW-template.md`, merge if
green, re-run once with findings, park on a second failure. Previous log:
`NIGHT-aioloxone-2026-11-03.md` (F wave, closed 16:12 with 12/12 merged).

## State at start

- `main` = `df26724` (the owner committed the G wave: `G-QUEUE.md`, ten
  package prompts, `REVIEW-2026-11-03-lib-guards.md`,
  `REVIEW-2026-11-03-lib-spec.md`, on top of the closed F log at `2ad4fd0`).
- Waves per G-QUEUE: 1 = G.2, G.4, G.10, G.11, G.13, G.14; 2 = G.3, G.1,
  G.12; 3 = G.5. No R.3 lanes, no A/B/C packages. No pushes, tags or PRs.
- Patches `05`–`08`/`10`–`14` are **held** per G-QUEUE: G-1…G-16 show the
  current guard set leaks under `CLEAN_ROOM=1`; the G patches
  (`15`→`16`→`17`→`18`) are what the owner will apply. `09` is the owner's
  to apply — unapplied all night, so the `uv.lock` re-lock trap was live
  throughout.

## Environment notes (carried, verified again tonight)

- Worktrees at `.wt/<ID>` inside the checkout (`external_directory: deny`
  still refuses `~/github/wt/`); `.wt/main` is the orchestrator's merge
  worktree — runners and reviewers forbidden its working tree.
- `uv.lock` trap: every plain `uv run` re-locks the protected file until
  patch 09 lands; hygiene: `uv sync` once, `uv run --no-sync`, `git
  checkout -- uv.lock` before status checks, `UV_FROZEN=1` for hooks; never
  commit. It bit the G.13 runner mid-session (no damage, work uncommitted —
  lane resumed warm).
- **GIT_* scrub is now a dispatch-line rule** (queue's own run prompt): two
  `core.bare=true` leaks the previous night traced to scratch-repo
  environments inheriting hook `GIT_*`. Every lane brief carries the
  `env -u GIT_DIR …` list and the stop-and-report rule.
- No lane may run `prek install` (shared hooks dir).
- Gate discipline tonight: the owner is absent, so **no lane edits
  `docs/contract.md`** — contract items stay as the CG-G10 gate list in
  `docs/spec/contract-pending.md` (G.10) with interim rules; owner step 2
  (rule the gate) stays open.

## Log

| Time | Pkg | Action | Result |
|---|---|---|---|
| ~22:30 (11-03) | wave 1 | G.2, G.4, G.10, G.11, G.13, G.14 dispatched in parallel off `df26724`, each with the queue's run prompt verbatim + the environment corrections | running |
| ~23:05 | G.10 | reported: new `docs/spec/README.md` (precedence P-1…P-6 incl. the four pre-spec docs demoted to non-normative history, module map + mechanical vector-orphan check, V-1…V-6 vector conventions) + new `docs/spec/contract-pending.md` (CG-G10-1…14 with binding interim rules; CG-G10-1/-2 marked meaning-changes; CG-G10-9 `token_rights: int \| None` corrects F.12's `str`; five credential names; Old-id map for CG-F12) + report with paste-ready RUN-R.3/WP-R/contract.md proposals only (contract.md byte-identical; 3 files, 1828 passed, hooks green; no CG id renamed) | review dispatched |
| ~23:20 | G.4 | reported: blocking gate hardened against G-11 — `--blocking` sticky (late `--report-only` = exit 2), `--prerewrite` required and pinned to `docs/provenance/prerewrite-rev` (`7de6aed`) or `R3_PREREWRITE`, target paths checked against the pin (tracked-but-unpinned = rename-dodge → exit 2), partial corpus never reads as full pass (`ran (k of n refs)`), unresolvable `reference-current` fails blocking, gate scrubs the git plumbing env (closes F.8's named residual); every G-11 evidence row measured before/after; +14 tests → 1842 | review dispatched |
| ~00:10 | G.13 | session cut mid-verification (`structure.md` uncommitted, branch still at base) — resumed warm with commit-first instructions | resumed |
| ~00:20 | G.11 | reported: T-6 `framing.json` wrong case fixed (`030600ff…` → `{6,false,0}`) + 10 new framing rows; new `messages.json` (10 cases, §3.6 map); `auth-machine` 65→72 (renamed 401 rows, any-state close-fatal, 423 fatal, first-401 stale-key retry — T-28 retires `TOKEN_KEY_MAX_AGE`, `key_issued_at` everywhere); fenc table written as owner-default (T-30: `getkey2`/`getvisusalt`/authenticated `getkey` ride fenc; `keyexchange` + pre-auth token-auth `getkey` stay plain as a named [P]); §8.4 = CG-G10-7 content; `PUBLIC_KEY_FAILURE_LIMIT`; KATs dual-derived (openssl+hashlib); two declared deviations from the prompt's allow-list (`git diff <rev>` refused, `git grep` refused) | review dispatched |
| ~00:40 | G.2 | reported: owner patch **`15`** (1644 lines, delivered not applied) — reads judged as the volume opens them (case/globs/escapes/split components), git reduced to an argv allow-list shape grammar (`git show`/`--cached`/`:path`/`git grep` dead), marker-integrity fails closed, raw+squashed text before rewriting, `workdir` resolved inside the lane, budgets DENY (150 tokens/6 s, plugin timeout 9 s > script 6 s); case rounds 233 rows: 98 FAIL unpatched → 0 patched in both switch states; gate's 28 commands measured allowed under arms; two deviations (diff-rev, git grep) flagged for review ruling; residual = argv blindness (rides with G.1's sandbox) | review dispatched |
| ~00:55 | G.10 | review `68720e1` **MERGE-CANDIDATE** (merge does not rule the gate): R-1 CG-G10-7 clashes with G.11's §8.4 on `token-invalid` + `hash-alg-unsupported` (time-critical reconciliation); R-2 G.11's `messages.json` lacks the README §2.1 row (merge-time fix); R-3…R-6 cheap correctness; id integrity holds for all 14 ids cited across siblings | reconciliation dispatched warm (R-1 in `contract-pending.md`, R-3…R-6; G.11's file untouched) |
| ~01:10 | G.14 | reported (19 commits): controls vectors migrated to G.10's V-2 spelling (seven cases, correcting V-2's "six"); refusal-word/class alignment per CG-G10-8; LIVE-CHECKS hygiene round (notes under existing entries, appends); R-7 folded mid-package at the orchestrator's request (controls/README §Vectors now cites G.10 §3 instead of restating; hand-off notes recorded for G.10) | review dispatched |
| ~01:15 | G.11, G.2 | reviews dispatched (T-6/auth-machine/§8.4-for-T-14 for G.11; full attack reproduction of patch 15 for G.2) | running |

| ~01:40 | G.4 | review `bd2547a` **NOT MERGED** — P1 pin read from the worktree (steerable: worktree copy says `HEAD` → row B reopens), P2 the new path rule false-refuses legitimate new work (docs/provenance/interface/README.md, planned redaction.py, 126 post-pin files; zero real renames since the pin), P3 the reviewer's own documented gate command exits 2, P4 path rule bypassable by `../` spelling, P5 wrong fraction in report-mode summary, P6 depth-1 CI clone turns 17 tests red; S1/S2/S4 small | re-run dispatched warm with the six fixes + decisions (rule 3 → rename-detection on src/tests only; P6 → skip-with-reason) |
| ~01:55 | G.2 | first review session died provider-side with zero output (no branch, no file) — re-dispatched same session with commit-first discipline and the merge surface updated for the moved `main` | running |
| ~02:10 | G.10 | reconciliation round landed `e0d109e`: CG-G10-7 rebuilt as the contract-side mirror of G.11's auth.md §8.4 (14↔14 rows; two branches kept ⚠ for the owner: token-invalid refused/could-not-run outcome, hash-alg class); R-3…R-6 fixed; R-2/R-7/R-8 documented (R-2 = messages.json README row at merge; R-7 already folded in G.14 mid-package; R-8 record-only) | merge-ready |
| ~02:20 | G.10 | **merged** `614d1eb` (three new files: docs/spec/README.md, docs/spec/contract-pending.md, report; contract.md byte-identical — the gate list stays UNRULED, owner step 2 stays open); review `68720e1` cherry-picked → `dce0cd0`; 1828 passed, hooks green | merged |
| ~02:40 | G.13 | resumed session completed the package: 17 commits (identity SR-4.5, key tables SR-3.10, floor 10.2.0 pinned spec-side with the (7,0,0) divergence + lane's flip duty, CG-G10-5/-6/-12 pointers, ~30 vectors re-derived with a prose-only battery `ALL RE-DERIVATIONS MATCH`); rebased onto `dce0cd0` after the G.10 merge (zero overlap) | review dispatched |
| ~03:00 | G.14 | review `7e02c0d` **NOT MERGED** — F-1: two E-ids survive in the vectors (`ctl-sh-017` "(E-70)", `ctl-lt-032` "— E-42") while T-81's claim says replaced; everything else green (7 migrations byte-checked, 10 cases independently re-derived, 21 `current` keys honest, LIVE-CHECKS arithmetic exact); F-2…F-7 non-blocking | re-run dispatched warm |
| ~03:05 | G.11 | review `33e260f` **NOT MERGED** — F-1 `framing.json:341` contradicts §3.4 and its own §3.2.1 row; F-2 dangling source `get-key.200-hash-alg-missing` (T-68's class, sweep was rename-based not membership-based); T-14 ruling: **candidate A (G.11 §8.4) on both contested rows** — the merged CG-G10-7 reconciliation converges, the owner ruling only picks the two ⚠ branches; [X] sites re-verified live | re-run dispatched warm + R-2 hand-off (README §2.1 messages.json row) |
| ~03:10 | G.13 | review `f0dea02` **NOT MERGED** — PROBLEM 1: SD-13 uses key `category` where the document key is `cat` (vector fails its own given; reviewer's independent 187-check battery failed exactly this one); PROBLEM 2: SR-6.4 `external=None` fail-closed contradicts the merged CG-G10-12 row's "None = ask as internal" wording (which contradicts its own parenthetical vs merged locks.py) — unflagged clash; LC-R.2b-1 title amendment ruled acceptable but a convention deviation for the owner; 4 cheap nits | re-run dispatched warm |
| ~03:15 | G.4 | re-run complete: 3 delta commits (`708959e`/`0d0d5fc`/`605f796`) — pin read from HEAD, rule 3 restricted to src/tests + rename-detection (dodge → 2, new work judged under every spelling), refusal message names the working command, targets normalised, fraction fixed, pin-guarded skips (depth-1 clone: 15 passed 25 skipped, was 17 failed); S1/S2/S4 taken; hand-offs: patch 16 must make prerewrite-rev owner-only (G.3), ci.yaml fetch-depth 0 + patch 11 --prerewrite (owner) | round-2 review dispatched |
| ~03:20 | G.2 | review (re-dispatched session) `eb750d3` **NOT MERGED** — package's proof reproduces exactly (98→0→0, 233 rows, order matrix, byte identity, 1833) but F-1 subtree-directory body leak (one rebuilt file flips a listed directory to allow — `grep -rn` prints a sibling's untouched body; invisible to the case script's row ordering), F-2 missing-.r3-forbidden fail-closed conditioned on the exported hash (G-3's `rm` hole open in the apply window), F-3 `git log --stat` allowed while `git diff --name-only <rev>` refused on the same rationale, F-4 four unsupported report/README claims; both declared deviations ACCEPTED by ruling; F-10 window note: docs/provenance/** unprotected until patch 16 while G.4's pin lives there | re-run dispatched warm (patch 15 regenerated from fixed sources, three rounds re-run) |
| ~03:25 | G.13, G.14 | re-runs complete (deltas: SD-13 `cat` rename + divergence sentence + nits; E-ids dropped + F-2…F-6, `ctl-cl-032` honestly refused a `current` — merged CapabilityBits is already 1-based so the case does not diverge) — orchestrator verified deltas directly (scope, grep, json, trailers, merge sims) per the F.5 precedent | **G.14 merged** `3a32e75`, **G.13 merged** `78b12bc`; reviews cherry-picked `ade73ff`, `e02c0a4`; merged main: 1828 passed, 17 hooks pass, LIVE-CHECKS 78 open Result lines (74 + G.14's 4, G.13 added 0) |

| ~03:40 | G.11 | re-run complete (4 delta commits): F-1 single-byte-frame case re-derived per §3.4 (delivered decoded `\u0001` reply, id renamed), F-2 dangling source fixed + sweep rebuilt **membership-based** (231 cases, 215 section refs, 88 row refs, dangling 0; non-vacuous with the old string re-injected), F-3 §8.4 `token-invalid` cell converged to the merged contract-pending table, R-2 README §2.1 `messages.json` row + §2.3 counts 21/21 | **merged** `a3d5e65` (README add/add resolved to the branch: main's README + the row, 8 changed lines, verified); review `33e260f` cherry-picked `1821d4f`; merged main: 1828 passed, hooks green, orphan check 21/21 clean, LIVE-CHECKS 79 open Result lines |

| ~03:50 | G.4 | **round-2 review `4602995` MERGE-CANDIDATE** (`.wt/review-G.4b`, report §7 of the review): P1–P6 all fixed exactly as ruled (12 independent materialisations incl. the dirty-pin probe, the rename matrix under every spelling, the depth-1 `file://` clone 125/25-skipped/0-failed); the G.2 reviewer's scratch `tests/provenance` failure report settled as **materialisation junk** (their own main-baseline was red; every real tree green) — merge safe; three non-blocking residuals N1–N3 (unborn-HEAD index fallback bounded by patch 16; "rename or copy" overclaims — awk matches `R` only; symlink spellings escape the path rule, content scan still flags) | **merged** `5ccabf0`; reviews `bd2547a`+`4602995` cherry-picked `e1abbc7`/`c6070a9`; merged main: 1849 passed, hooks green |
| ~03:55 | queue | orchestrator hand-off taken from G.4 review §5: `REVIEW-template.md`'s reviewer gate command gains the pinned `--prerewrite` (it was the first command reviewers run and G.4 turned it into a usage error); `tests/provenance` still green after the edit | `d2f48ec` |
| ~04:00 | wave 2 | **G.12 dispatched** (sole writer `transport.md`/`testing.md`/`transport.json`; mirror G.11's merged §6.7/§3.6; CG-F12 residual pointers in transport.md convert to CG-G10 ids; CG-G10-1/-2 interim rules as gate-pointered interim spec; source-membership sweep standard set by G.11's review; expected base count 1849). **G.1 and G.3 hold** until G.2 merges: patch 16 is generated on top of `15` and patch ordering 15→17 is the queue's stated dependency, plus all three edit the owner-patches README | running / holding |

| ~04:20 | G.2 | re-run complete: patch 15 **regenerated** (1741 lines/57 hunks) — F-1 subtree predicate = anchor's `ls-tree -r` minus changed set; F-2 armed + missing list denies with NOTHING exported (`.r3-removal` presence NOT required, plus a pre-removal git-object lock); F-3 `GIT_PATH_LIST_FLAGS` refused for `log`/`show`; F-6 `budget_exit()` at every mode's allow point; case script 233→250 rows (three rounds: 106 FAIL unpatched / 0 / 0); four report claims corrected; meta tests 5→7; F-5/F-7/F-8 taken, F-9/F-10 report-only | round-2 review dispatched warm |
| ~04:50 | G.2 | **round-2 review `a6c9880` MERGE-CANDIDATE**: fresh builds + ~60 own probes (nested subtrees, untracked siblings, deleted-not-modified, `--check` with/without rev); mutation non-vacuity at case-script level (predicate reverted → exactly the 4 walk rows flip) and meta level (F-2 branch reverted → 1 test fails); patch integrity reproduced (order matrix incl. current main, two-build cmp — only `_policy.py` moved since round 1); middle column of the three-column table reproduces round-1's findings exactly; two nits (stale docstring example; `CLEAN_ROOM=1` hostile in non-lane checkouts → G.1 dispatch-text line, handed off) | **merged** `7e09c03` |
| ~05:00 | G.2 | reviews onto main: round-2 cherry-picked clean (`a14db66`); round-1 needed a straight blob commit (its draft-commit parent made cherry-pick a DU conflict — resolved by extracting `eb750d3`'s file, verified byte-identical). Merged main: **1856 passed** (1828 + G.4's 21 + G.2's 7), hooks green | wave 1 **6/6** |
| ~05:10 | wave 2 | **G.3 dispatched** (patch 16 on `05–08+15-final`; hand-offs folded in: `docs/provenance/**` owner-only incl. `prerewrite-rev` + preflight probe, `scripts/provenance/` owner-only, `GUARD_TOKEN_BUDGET` denied-switch; README 17→18, parallel-README warning given) and **G.1 dispatched** (dispatch.sh/sandbox/patch 17 stacking after 15/RUN-R.3; G.2 round-2 NIT-2 + F-9 handed off as its lines; G-15 strays named; no G.10 lane-row paste — owner gate call) | running |

| ~05:20 | G.12 | session killed by a provider compaction error ("Compaction summary reached the output token limit") — ground truth checked: worktree clean at its base `d2f48ec`, zero commits, nothing lost | resumed warm: fast-forward onto `a14db66`, commit-first discipline explicit, expected base count corrected to 1856 |
| ~05:35 | G.12 | the resumed session died the SAME way (its own context now poisons every compaction) — on-disk state again clean at base, zero commits | **fresh session dispatched** (old one abandoned): same brief + hard commit-first rule ("two attempts died holding drafts"), ff to `a14db66` as first command |

| ~06:10 | G.12 | fresh session **completed the package**: 10 commits off `a14db66` — transport.md §2–§10 rebuilt (decide_tls inputs + `tls_dial_target`, 13-row HTTP map, nine-key §7.4 schema, `check_token` removed, secured refusal, `fetch_file` auth behind `file_fetch_url` LC-F.12-5, reason-word source list), `transport.json` re-derived (104 cases, +16, 44 byte-verbatim), testing.md knobs/faults/pin-register, three dated LIVE-CHECKS notes; 1856 passed, sweep 0 dangling, scope strict. Honest gaps declared: `lxcommunicator` not freshly read (my no-reference rule superseded the prompt — reviewer told to re-fetch the three `[X]` cites behaviour-only); `code-401` has no transport row (auth-machine pins it — accepted shape); `F#` ids unresolved because the register never existed (retired class, T-77) | review dispatched |
| ~06:25 | G.12 | reviewer session died silently with zero output (no worktree even) — third provider casualty of the night | re-dispatched same session with hard commit-first ordering and risk-ranked ①–⑥ |

| ~06:40 | G.1 | reported complete (6 commits off `a14db66`, +2053/−107, 14 files): `scripts/r3/{dispatch,gate,sandbox-run,sandbox-probe}.sh` + `sandbox.sb` (dispatch refuses on the REAL shared checkout's parked state; removal commit = audit∩row, three files 0444, pins exported; Seatbelt probe 9/9 denied roots on real machine + non-vacuous control); **owner patch 17** delivered-not-applied (stacks after `05→08+15`, rejected on pristine/`05 06`, whitespace-hook stable); RUN-R.3 rewritten around dispatch.sh (+4 preflight pins, NIT-2 unset-CLEAN_ROOM line, F-9 quote line, smoke trap, Cleanup section, checklist names `.wt/main` blocker + 3 strays); `tests/r3` 17 tests with committed mutations + patch-17 replay; 1873 passed (= 1856 + 17), hooks green. Five disclosures incl. one mid-package `--fixup` fold of its own unmerged commit and the **`--no-verify`-by-design** removal commit (reviewer ruling requested) | review dispatched |

| ~07:10 | G.12 | review `c3a38a2` **MERGE-CANDIDATE** (commit-first held: skeleton + six refinement commits, nothing lost to the flaky provider): no CRITICAL/PROBLEM, five nits/INFO; independent 57-case re-derivation 0 mismatches; mirror fidelity verbatim across protocol/auth/CG rules; **T-64 `dev/`-only claim survives the recorded-capture recount** (the sole `jdev/` echo is in the synthetic `ll-dialects` corpus, recorded captures empty); all three inherited `[X]` cites re-fetched at `8cba727` and supported — the known gap closed; nine-key 19/19; scope strict; merge sims clean vs main + both siblings | **merged** `cff4dd0`; review landed `74b7bfc` byte-identical (tip-only cherry-pick conflicted like G.2 round 1 — blob extraction, same recipe); merged main: **1856 passed**, hooks green; reviewer's worktree pruned |

| ~07:30 | G.1 | review `cd0db1a` **MERGE-CANDIDATE**: every headline claim reproduced independently (dispatch refusal vs the real parked checkout, removal purity under a stricter fixture, hash/444/pins, `file://` hole open→closed→inert, two-build byte identity + whitespace stability, sandbox probe, version claims, both hand-offs literally obeyable, mutation flipped the chmod test); rulings: **`--no-verify` on the removal commit = acceptable documented design** (mid-removal tree can't pass hooks by construction, orchestrator-side, lanes barred) and **patch 16/17 stacking order-independent** (both orders byte-identical); one SUGGESTION (no in-lane self-refusal of `dispatch.sh` — closer offered: patch 16 protects `scripts/r3/*`) + 2 nits; added probe surfaced the Seatbelt profile is **read-deny only** (writes into denied roots pass the OS layer — guard write rules are the closing layer; owner note + strengthened case for G.3) | **merged** `4854def`; review `a33426a` byte-identical (DU recipe again); 1873 passed, hooks green; reviewer worktree pruned; **hand-off queued to G.3**: patch 16 protects `scripts/r3/dispatch.sh`/`gate.sh` (or owner-only `scripts/r3/**`) + case row lane-invokes-dispatch → deny |

| ~07:45 | G.3 | (a) delivered round 2 of its OWN review-triggered change from the queued G.1 hand-off: both halves taken (owner-only `scripts/r3/` + armed-session refusal to RUN `dispatch.sh`/`gate.sh`, execution-shaped match), 6+10 case rows, patch regenerated at 881 lines, 16↔17 order-independence re-measured, 3 commits (`697c955`/`f21c68f`/`6161f35`); its own new G-6 rule blocked its own commit message spelling the skipped-hooks flag — "which is the rule working"; (b) session then cut provider-side mid-final-runs | resumed warm: finish the runs, rebase onto `a33426a` resolving the known README collision (16+17 rows both, count true post-rebase), §10 + report, scratch cleanup |

| ~08:10 | G.3 | round 2 settled on a REBASED branch (`a33426a`): 19 patch files on branch, README "Nineteen" measured-true, rows 15/16/17 all present, CHANGELOG carries both entries; patch 16 census 884 lines/30 hunks/6 files (+635/−53); apply matrix re-measured post-rebase (6/6 byte-identical on `05–08+15`, rejects on main/`05 06`/`05 08`, reverse clean); **16↔17 order-independence re-confirmed both orders + 16 reverses out of a 17-tree**; hand-off interactions measured: marker write denied both switch states ⇒ `dispatch.sh` must run UNARMED, `bash scripts/r3/dispatch.sh protocol` allow-unarmed/deny-armed, interface snapshot script still allowed. Sessions then cut TWO more times (mid-battery, then with `N` = baseline-hole count for the 10 new rows outstanding; `protected-baseline` 145/53 and `push-baseline` 19/0 complete) | third resume dispatched, closeout-only: finish clean-room rounds, fill N, report commit, gates, prune |
| ~08:20 | hygiene | stale `$TMPDIR` scratch of the dead first G.2 session removed from the shared registry (detached at `dce0cd0`, clean, contained) — registry now holds only intentional lane/review worktrees + the owner's known `wt/aioloxone-main` stray | swept |

| ~08:40 | G.3 | fourth cut — but the runner had already committed everything (8 commits, report §10 in `20bf821`); orchestrator closed the remainder directly: prek 17/17 Passed on the committed tip, status clean, trailer greps empty, `$TMPDIR` scratch + `.g3-build` driver trees pruned (registry clean), `.g3-build/runs6` kept as the authoritative battery evidence for the reviewer. **The 4 clean-room-patched FAILs resolved** (orchestrator traced the mechanism in `_policy.py` before reading the report's own diagnosis, which matches): rows `rg/grep-def $primary[/.wt]` are G.2-era rows that deny only when the tested tree is a real CHECKOUT of the repo — the battery trees are `git archive` bare dirs, so `guard_repository()`'s worktree-list enumeration has nothing to enumerate; they answer allow identically on baseline AND patched (patch 16 neither closes nor opens them); the runner flagged them to WP-G.2's owner in §10 and the arithmetic stands: 54 baseline holes = 44 round-1 + 10 new rows, 50 closed by 16, 4 environmental residue | review dispatched with the 4-row ruling as check 1 (reviewer must reproduce the 4 rows in a worktree-based tree → expect 0 FAIL), plus an attack-surface ruling (lane unsets CLEAN_ROOM → runs dispatch.sh: what closes it?), mutation non-vacuity for the 6+10 new rows, and the full patch-16 integrity matrix |
| ~08:45 | G.3 | merged-state note for the owner brief: the environmental 4 rows are a **case-script methodology fact** (clean-room sibling-detection rows require worktree-based test trees, not archives) — worth one line in the morning brief so the next package's battery is built right | logged |

| ~09:10 | G.3 | review `801db08` **MERGE-CANDIDATE** (10-run battery re-measured from scratch — the runner's runs6 evidence was gone from disk): the 4-row environmental diagnosis **CORRECT and independently proven** (archive trees: 327/54 → 327/4; real linked worktrees: 327/50 → **327/0** — mechanism traced to `derived_locations()` needing a `.git` to enumerate; arithmetic 54 = 44 + 4 archive artifacts + 6 dispatch holes; the README's own battery recipe is already worktree-based, so no systematic under-test); **attack-surface ruling: acceptable residual** (lane cannot disarm its host's arming; direct execution spellings all deny armed; `D=…; bash $D` and `cat … \| bash` allow armed — named, bounded by owner-only edits + dispatch's state refusals + pins + human gate; one-line dispatch self-check offered); patch integrity full matrix ✓; mutations flip exactly the claimed rows; gates 1873/28/17-green. Findings: **F-R3-1 [PROBLEM] CHANGELOG fold-duplicate** ("Ten" vs "Eleven") — fixed pre-merge by the orchestrator together with F-R3-4 (overclaim softened + the G.2 F-10 sequencing sentence added to the README: apply `16` before or with the R.3 window opening) and F-R3-5 (README counts folded to 145/327 with the worktree-vs-archive caveat + case-script header warning) — fixup `2c7c5c2`; **F-R3-2/3 [PRE-EXISTING landmines for the owner]: `tests/meta` goes red on OWNER-APPLIED trees** (timeout assertion fails at `05…15` applied, before `16`; the replay drifts with `16` in `guard.ts` — and `17` alone triggers the same on today's main) — owner must not misattribute to `16`'s content, fix site is the meta tests; 3 nits noted | **merged** `5f15b53`; review landed `113f617` byte-identical (blob recipe); merged main: **1873 passed**, hooks green, wave 2 **3/3** |
| ~09:20 | wave 3 | **G.5 dispatched** — the last package (cross-repo guard parity vs the integration repository; depends G.2 ✓ + G.3 ✓) | running |

| ~09:55 | G.5 | runner session reported then died provider-side AT the finish line — but its detached trailing steps completed on their own: the library report was committed (`3947d11`) with both gates filled in, §8 values independently re-run by the orchestrator (library pytest **1873**, prek all-Passed). Final branches: library 2 commits (`8404328`/`3947d11`) off `113f617`, integration 3 commits (`cc6546d`/`da43294`/`f215bef`) off `5722f35`; both clean, trailers empty; library patch census 20 = README "Twenty". Claims: G-13 reproduced (07/08 atomic failures on the integration chain), patch 18 verbatim-carrying the `_lib.sh` gate comment, `07i`/`08i`/`18i` + byte-identical 05/06/15/16 copies for the integration, `parity.sh`+manifest both sides, 23-apply battery with **empty `diff -rq`** of the two `scripts/guard/` dirs and non-vacuity BOTH directions; NOTICE-clean-room recorded landed (both-direction rejects measured); documented exception: patch 17's window-open split fails parity library-side (two closes named) | dual-repo review dispatched (re-runs both chains herself, byte-compares every verbatim claim, rules on whether the 17-split breaks library commits while 17 is applied) |

| ~10:20 | G.5 | review `f98dd27` **MERGE-CANDIDATE** — dual-repo battery reproduced end-to-end (library chain 7/7 green, integration 23/23 green, empty `diff -rq`, non-vacuity both directions, all byte-compares hold, NOTICE both-direction rejects, gates 1873 / prek-green / 129+25). One operational finding **G5-1 [major, fix before `17` lands]**: while `17` is applied the `always_run` parity hook fails EVERY library commit and the bypass refusal is unconditional — neither documented close turns green as written (mirroring alone leaves both repos red: `PARITY.sha256` must be regenerated in BOTH in the same change; "accept the split" costs a human bypass per commit). Plus G5-2 [minor]: §4 re-green transcript only holds fresh-tree; G5-3 [info]: `08i`-verbatim sentence needs its index-line/hunk-offset qualification | fixups implemented by the orchestrator BEFORE merge: rewrote the 17 paragraph in BOTH patch headers (byte-identical again), library README row, report §4 + preamble clause, README-G.5 §3 — manifest sha256, blob index and hunk count moved with the new `parity.sh` bytes; battery re-run: lib 7/7 + int 23/23 green, cross-repo diff empty, and close (ii) (mirror + regenerate both) measured end-to-end green; integration gates re-run on the fix (venv needs the `.wt/aioloxone` sibling — the runner's transient symlink; repointed at `.wt/main`): prek all-Passed, 129/25 reproduced. Library fixup `c025d44`, integration fixup `92ea77d` | **library merged** `262d35b`; review landed `6e5b70d` byte-identical; merged main: **1873 passed, 0 non-pass hook lines** — G wave **10/10** |
| ~10:40 | close | integration merge NOT performed by the orchestrator: its `main` is checked out in the shared integration checkout and any ref move would leave the owner looking at a stale, dirty-status tree — recorded below as a one-command owner step (branch green at exactly `92ea77d`, ff-clean); scratch batteries removed, lane trees pruned in both repos | final state below |

## Final state (close)

### Repositories

| | tip | state |
|---|---|---|
| library `main` | `6e5b70d` | waves 1–3 merged **10/10**; 1873 passed, all 17 hooks Passed, orphan check 21/21, LIVE-CHECKS 79 open Result lines; unpushed (owner pushes) |
| library review/fix trail | — | `REVIEW-G.5.md` = `6e5b70d` (byte-identical to `f98dd27`); branches `wp/G.5-cross-repo-guard-parity` @ `c025d44`, `review/G.5-findings` @ `f98dd27` kept as evidence |
| integration `main` | `5722f35` (unchanged) | branch `wp/G.5-cross-repo-guard-parity` @ `92ea77d` reviewed-green and ff-clean — **owner applies with one command** (see below); gates reproduced on that exact tip |

### Owner step for the integration repository

```bash
cd ~/github/ha-loxone-miniserver
git merge --no-ff wp/G.5-cross-repo-guard-parity   # or --ff-only; both clean, main unmoved
```

(If you merge from a worktree instead of the main checkout, the fast-forward from
`5722f35` to `92ea77d` is a no-file-conflict doc-only change: 7 patch files +
`README-G.5.md` + `CHANGELOG.md` + short report.)
Note for integration worktrees: the venv's editable `aioloxone` resolves as the
sibling `../aioloxone`, so a nested `.wt/<lane>` needs a `.wt/aioloxone` symlink
(a `.wt/main` one is already in place) before `uv sync` works there.

### Merged packages (10)

| pkg | merge/land | one-liner |
|---|---|---|
| G.10 | `614d1eb` | contract-vs-spec matrix CG-G10, CG-G10-7 rebuilt as auth.md §8.4 mirror |
| G.14 | `3a32e75` | prompts B.17–B.30 + C.1–C.10 aligned (round-2 owner items 6/7 open) |
| G.13 | `78b12bc` | prompts B.3–B.16 aligned to corrected specs |
| G.11 | `a3d5e65` | platform specs realigned |
| G.4 | `5ccabf0` | blocking provenance gate + `prerewrite-rev` pin + path-rule/rename fix |
| G.2 | `7e09c03` | guard root/segments, clean-room v2 patch `15`, case scripts |
| G.12 | `cff4dd0` | transport/test-kit spec + integration skill patches |
| G.1 | `4854def` | R.3 dispatcher + Seatbelt sandbox + patch `17` + RUN-R.3 rewrite |
| G.3 | `5f15b53` | protected writes + hook-bypass closes (patch `16`), dispatcher-run refusal |
| G.5 | `262d35b` | cross-repo guard parity: patch `18` + `parity.sh`/`PARITY.sha256`, G5-1 closes executable and measured |

### Owner patches waiting (nothing applies itself)

* Held per queue: `05`–`14` + `12b`.
* **Now**: `09` (lock/dependency sync).
* Then: `05 → 06 → 07 → 08 → 15`, then `16` and `17` in either order
  (order measured independent both ways) — but `16` **before or with** the
  step that puts `prerewrite-rev` into the apply order (G.2 F-10).
* `18` after `15`/`16` (library chain `05 06 07 08 15 16 18` measured green).
* Integration: one full order in its `README-G.5.md` (23 steps, measured
  green); `07i`/`08i` replace `07`/`08` there; `G.12-wp-b1-venv-line` retired.
* **The R.3 window (patch `17`)**: at window open pick one of the two closes
  now written in `parity.sh`'s header and the library README row — hold
  `18`/`18i` until R.4 reverts `17`, or mirror `17`'s two guard hunks into
  the integration **and** regenerate `PARITY.sha256` in both repositories in
  the same change. Accepting the split un-closed costs a human hook bypass on
  every library commit for the whole window.
* **Meta-test landmines on applied trees (pre-existing, not patch content):**
  `tests/meta/test_guard_budget.py` timeout assertion goes red once `05…15`
  are applied; `test_agent_files.py` replay drifts with `16` (or `17` alone)
  applied — fix site is the meta tests; do not misattribute to the patches.

### Owner decisions raised (morning brief)

1. CG-G10-7 two ⚠ rows; CG-G10-12 `None` wording correction.
2. LC-R.2b-1 title accept-or-trim; G.14 owner items 6/7; patch 11 rebake.
3. ci.yaml `fetch-depth: 0`; README §2.2 stale "when WP-G.11 adds it".
4. Dispatch runs UNARMED (marker writes are denied armed — by design, now
   documented); Seatbelt profile is read-deny only — guard write rules are
   the closing layer; dispatch self-check one-liner (REVIEW-G.3 attack
   surface) optional.
5. Case-script batteries must use worktree-based trees, not `git archive`
   dirs (archive trees misjudge sibling-checkout walk rows).
6. `.wt/main` blocks the owner's parked branch switch (named in RUN-R.3);
   stray `wt/aioloxone-main` and the `wp/A.2-day-wip` park are owner's to
   clean; lane/review branches are evidence, prune at owner's leisure.

### Hygiene at close

Both primaries non-bare, shared working trees untouched. All `$TMPDIR`
scratch and every `.wt/G.*` / `.wt/review-G.*` lane tree pruned in both
repositories (library keeps only `.wt/main`; integration keeps only its own
campaign trees + the `.wt/aioloxone` venv symlink). No pushes, tags, PRs or
comments anywhere; no AI attribution trailers (greps empty on every branch);
recorded fixtures untouched; the live Miniserver was never contacted.
