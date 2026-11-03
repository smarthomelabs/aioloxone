# REVIEW-F.3 — `wp/F.3-r3-runbook-and-queue` (R.3 runbook, queue gating, dev deps, patch 09)

Reviewed at `abc87d2` (8 commits off `dba8649`). Merge surface tested against the
actual current `main` — which had moved again to `20fe4c5` (F.4 now merged) since
the dispatch note said `2c666d2`; the review was run against `20fe4c5`, which
contains everything the note listed plus F.4.

Scope verified: the diff touches exactly the allowed file list —
`docs/rework/queue/*` (61 `RUN-*.md`, `QUEUE.md`, `REVIEW-template.md`),
`docs/rework/prompts/README.md`, `docs/rework/prompts/WP-R-clean-room-rewrite.md`
(two hunks, both in §3; **§8 untouched**), `pyproject.toml` (dev group +
`[tool.mutmut]` only), `tests/provenance/test_r3_lanes.py`, `CHANGELOG.md`,
`docs/provenance/owner-patches/09-uv-lock-r3-dev-deps.patch`, the report.
Zero protected files (`uv.lock`, `scripts/guard/**`, `.claude/**`,
`opencode.json`, `.github/**`, `.pre-commit-config.yaml`), zero `src/aioloxone/`
edits. Trailer grep over `dba8649..HEAD`: empty. `citations.py docs/rework` and
`docs/spec`: 0 hits. No secrets or old-project identifiers in new prose (the
only hash-like content is patch 09's public PyPI URLs).

## Findings (ranked)

### 1. MAJOR — the report carries a false merge-hazard claim about WP-F.2

`docs/rework/reports/WP-F.3.md:300-304` says "`wp/F.2-clean-room-enforcement` …
its `WP-R §8` hunk restores `similarity.py --ref fork=d266d8e` … Drop that hunk
at merge." **Verified false.** `git merge-base main wp/F.2-clean-room-enforcement`
is `cdcfdce` and `git diff cdcfdce..wp/F.2-clean-room-enforcement` touches **no**
WP-R file (or any file outside owner-patches, its case scripts, its report, and
`tests/meta/test_agent_files.py`). F.2's *tree* still shows the pre-F.1 §8 text
because it branched before F.1 — the claim reads like the output of
`git diff main..wp/F.2` (or a tree comparison), which inverts main's own changes.
A `git merge` of F.2 into main therefore **cannot** revert §8: F.2 did not modify
it, so three-way merge keeps main's `run_gate.sh --blocking` form. An owner
following this instruction would hunt for a hunk that does not exist, or worse,
hand-edit a "restored" line that was never being restored.

Fix: replace the item with the truth — "F.2's branch tree predates F.1's §8
rewrite and still *shows* the old `similarity.py --ref` line; the merge keeps
main's side because F.2 changes no WP-R file; nothing to drop." Its companion
sentence ("does not carry the `.r3-targets` line in `.gitignore`") is true of the
tree but needs the same clarification. A wrong hazard claim aimed at the owner's
merge hand is itself a defect.

### 2. MAJOR — the runbook is not standalone at its very first owner step (L-4's own criterion)

`docs/rework/queue/RUN-R.3.md:23-27` orders the owner to "Apply the owner
patches … `05`, `06`, `07`, `08` (`docs/provenance/owner-patches/`)" and
`:41` runs `bash docs/provenance/owner-patches/protected-files-cases.sh`.
None of those five files exists on `main` — verified
`git ls-tree --name-only main docs/provenance/owner-patches/`: 01, 02a, 02b, 03,
04, 10, README, and only the `guard-push`/`guard-clean-room` case scripts. They
arrive with `wp/F.2-clean-room-enforcement`, which is not merged. The checklist
heads "nothing dispatches until every line holds", yet an owner starting R.3
from `RUN-R.3.md` alone (the package's stated goal) hits *file not found* at
line 2. Fix: one clause in item 2 — "after `wp/F.2-clean-room-enforcement` is
merged into `main` (F-QUEUE marks it *before R.3*)". Same checklist also omits
owner patch **`10`** (AGENTS.md, F-QUEUE owner step 1) — name it or say why it
is not a gate.

### 3. MINOR — the window-scope note covers `02b` but not `07`

`RUN-R.3.md:26-27` says "`02b` … is the unconditional variant … for the R.3
window and is reverted in R.4", implying the rest are permanent. F.2's own
report (`WP-F.2.md:222-224`, `:254`) states patch `07` is window-scoped too and
"is reverted in the same window" as `02b`. Fix: "…`02b` and `07` are the R.3
window variants, reverted in R.4".

### 4. MINOR — "`.wt/` is git-ignored" is true only through an untracked local mechanism

`RUN-R.3.md:114` and `QUEUE.md:5` state the convention as fact, but
`docs/../.gitignore` has no `.wt` entry (verified); the ignore lives solely in
`.git/info/exclude`, which exists only in this clone — and which the owner has
already appended three times (three duplicate `.wt/` lines sit in it now, the
runbook's `printf >>` pattern has no guard against re-adding). A fresh clone or
a second machine sees `.wt/` as untracked dirt in exactly the `git status`
hygiene checks the runbook leans on. Fix: add `.wt/` to the committed
`.gitignore` (the report's own note 1 already proposes handing such a block to
F.2's patch series — fold `.wt/` in there), or soften the sentence to "excluded
via `.git/info/exclude`" and make checklist step 0 write it once.

### 5. MINOR — the report's prek row undercounts the failures a fresh worktree sees

`WP-F.3.md:236` records "every hook **Passed except one**". On a fresh
worktree of the branch, `prek run --all-files` fails **two** hooks
(reproduced): `agent files meta test` (the tracked `scripts/__pycache__`
`.pyc`, pre-existing L-18) **and** `provenance gate (report-only)` — the hook's
inner `uv run python …` re-locks `uv.lock`, i.e. exactly the pre-patch-09 state
the branch documents (verified: after running the gate hook alone, `uv.lock` is
modified). Both causes end at merge: pristine current `main` (`20fe4c5`, `.pyc`
untracked by F.4) passes **all** hooks, and applying patch 09 aligns
pyproject/lock. Fix: add one line to the report row so the next reviewer does
not rediscover the second failure unattributed.

### 6. NIT — "the same three lines" vs the help text

`RUN-R.3.md:320-321` promises "`run_gate.sh --help` prints the same three
lines". Character-for-character, the two `uv run` lines are **identical** to the
merged help text (verified programmatically); the first differs in placeholder
wording only (`git ls-files -- <lane paths>` vs
`-- <the paths of your lane's row>`). Wording, not command — say "the same
three commands" or echo the help's placeholder.

## What I re-ran

| check | result |
|---|---|
| `uv sync` (expect dirty `uv.lock`) | dirty as foretold; `git checkout -- uv.lock` before every status/commit check; never committed |
| `ruff check .` / `ruff format --check .` | passed (117 files) |
| `uv run mypy` | success, 116 source files |
| `uv run pytest` | **1808 passed** — matches the report |
| `uv run prek run --all-files` on the branch | exit 1; two Failed hooks (`agent files meta test`, `provenance gate`) — attribution in findings 5 and the note below |
| `prek run --all-files` in a pristine detached `main` (`20fe4c5`) worktree | **all hooks Passed** — the `.pyc` meta-test failure is already fixed on main by F.4's untracking; the branch inherits it from `dba8649`. The hidden second failure was the gate hook via the `uv.lock` re-lock, reproduced in isolation |
| `git apply --check` patch 09 in throw-away `worktree add --detach $(mktemp -d) dba8649` | **clean** |
| patch 09 content | touches `uv.lock` only; nothing in `project.dependencies` (pyproject diff is `[dependency-groups]` + `[tool.mutmut]`); resolution markers `>=3.15` kept, `<3.15` split into `==3.14.*` + `<3.14` — 3.13 branch stays, exactly as claimed |
| patch 09 applied in a throw-away copy of the branch tip: `uv lock --check`; `uv sync --frozen --python 3.13`; `import hypothesis, pytest_benchmark, mutmut` | **all pass** on CPython 3.13 — the resolve claim is empirically true, not just reasoned |
| `tests/provenance/test_r3_lanes.py` | 4 passed; reads the live AUDIT.md + RUN-R.3 lane table (no frozen copy); pins orphan / exactly-one-owner / typo / top-level-directory |
| non-vacuity, re-done myself: M1 = drop `tests/controls/test_structure_mapping.py` from wave-0 row; M2 = give `controls-climate` `src/aioloxone/controls/weather.py` | M1 → orphan assert fails; M2 → `claimed by more than one lane: {'…weather.py': ['controls-climate','controls-energy']}` — both fail exactly as the report claims, restored and 4/4 again |
| runbook gate-output guide vs merged `run_gate.sh` | `ran, flagged N` / `skipped, flagged -` / `ran, error (exit N, see above)` / `provenance gate: summary` / `blocking mode, exit N` all verbatim; the `*.py`-filter semantics of `f38cadc` match "similarity and prerewrite skip a prose/JSON-only list while citations still scan it"; the guide's two skip causes are exactly the two reachable in a lane's `--blocking` run (the `--prerewrite`-unresolvable skip is report-mode / owner-opt-out only) |
| lane preflight commands, run for real | `grep -c CLEAN_ROOM scripts/guard/guard_bash.sh` → 2; `interface_snapshot.py --check` → "41 module(s), snapshot current"; `guard-clean-room-cases.sh` → "all clean-room guard cases behave"; all copy-pasteable |
| L-2 greps over everything the branch touched | `~/github/wt` and `~/projects/aioloxone`: **zero** outside the report's own before/after quotes; 60 setup blocks + RUN-R.3 converted, RUN-R.2d untouched and already `.wt/`-based (and non-clean-room by design); 12 files carry the "any worktree of it under `~/github`" deny line; host-start / no-session-in-shared-checkout / `.wt/<ID>` all stated in RUN-R.3, QUEUE, README §4.1 |
| L-11 closure | `QUEUE.md` R.3 gate paragraph + `R.3` on A.6/A.7/A.13–A.16 rows + wave-5 gate line; six `RUN-A.*` headers/Prerequisites name the 8 report/review files on `main`; "make[s] it a failed run" corrected in all six; `grep 'depends on A.5' docs/rework/queue` → empty; README §2 graph + index rows + `__init__.py` row name lane `contract` |
| `legacy/` decision | WP-R §3 rewritten to "guards, not a filtered branch"; RUN-R.3 lane prompt agrees ("guarded, not branch-filtered … R.4 removes it"); §8 untouched; probe-forbidden note present |
| F.2 cross-lane semantics | `.r3-forbidden` (path list, `/` = subtree), `.r3-removal` (one id; absent ⇒ every revision read denied), `CLEAN_ROOM=1` host inside the lane worktree — the runbook matches F.2's delivered patch series (05–08) per `git show wp/F.2-clean-room-enforcement:docs/rework/reports/WP-F.2.md` |
| merge surface: `git merge --no-commit --no-ff main` (`20fe4c5`) | **clean — zero conflicts**, including `CHANGELOG.md`: both sides' entries survive under one `### Added`/`### Changed`/`### Fixed` each, this branch's dev-deps entry first in Added, F.4's clean-room entry under Changed; no duplicated headings. `main` since `dba8649` touches neither `scripts/provenance/` nor `AUDIT.md` nor `RUN-R.3.md`, so the merged tree's `test_r3_lanes.py` + `tests/meta` pass — verified in the live merge: 23 passed. Then `git merge --abort`, `uv.lock`/`.pyc` restored, worktree clean |

Note on the expected `prek` attribution: the dispatch expected exactly one
failure (agent-files meta test, tracked `.pyc`). Verified — plus one hidden
behind it (finding 5), and on *current* main even that one is gone (F.4 merged).
Attribution stands; nothing from this branch fails prek that patch 09 + merge
does not clear.

## Verdict

Both MAJOR findings live in prose the owner acts on directly, and both fixes are
a paragraph or less, inside files this branch already owns (the report;
`RUN-R.3.md`). Findings 3–6 ride along for free. With those edits — none of
which touches the test, `pyproject.toml`, patch 09 or the merge surface, all of
which re-verified green — this is one small docs commit away from merging.

NOT MERGED

---

# Second pass — the round-1 delta

Reviewed at `232781a` on `review/F.3-findings-b` (branched from the WP tip
`abc87d2`). Delta under review: `abc87d2..232781a` = `4294f77` + `232781a`,
four files: `RUN-R.3.md`, `QUEUE.md`, `prompts/README.md`, `WP-F.3.md`. Merge
surface re-tested against the actual current `main`, still `20fe4c5`. Scope:
the delta and the merge surface only; the first pass above stands as written.

## Finding verdicts

**1. MAJOR — closed, and the corrected note is itself true.** Re-ran the
command the note now cites: merge-base of `main` and
`wp/F.2-clean-room-enforcement` is `cdcfdce`, and
`git diff --name-only cdcfdce..wp/F.2-clean-room-enforcement` lists exactly
**eleven** files — the four owner patches `05`–`08`, the owner-patches
`README.md`, the three case scripts, `WP-F.2.md`, `tests/meta/test_agent_files.py`
and `CHANGELOG.md`. No WP-R file, no `.gitignore`, so the merge cannot touch
§8 and nothing must be dropped. `grep -n 'Drop that hunk\|fork=d266d8e'` on
the report prints nothing. Residue sweep: `grep -rn 'fork=d266d8e'` over the
worktree hits only `WP-F.1.md:100`, which is **main's** own record of
F.1 replacing that form — not on this branch's diff; the count over lines this
branch adds is zero. One note on the rewritten note 3: it quotes the old §8
line as `similarity.py --ref <pinned-fork-commit>` rather than the literal
`fork=d266d8e`, which is why the residue grep is clean; the literal still sits
in F.2's own tree (`WP-R-clean-room-rewrite.md:453`), where F.2's merge leaves
it untouched because main already won that change.

**2. MAJOR — closed; no new breakage, no circular gate.** Item 2 now opens
"Merge `wp/F.2-clean-room-enforcement` into `main` first", cites the F-QUEUE
mark (verified: `F-QUEUE.md:14`, *Before R.3?* **yes** (owner applies)), names
the artefacts that make it a precondition (`05`–`08`,
`protected-files-cases.sh` — both absent from `main`'s `owner-patches/`
listing, present in F.2's), fixes the order with the reason (`05` creates
`scripts/guard/_policy.py`, `06`–`08` extend it — checked against the patches'
own `---/+++` headers), and names `10` with its disposition (on `main` via the
merged WP-F.4, F-QUEUE *recommended*, `sync-agent-files.py` after it, not a
dispatch gate). Re-judging L-4 standalone-ness: an owner holding only this
file can run step 0 (self-contained), step 1 (self-contained) and step 2
(the merge is named by branch, and F.2 depends on nothing in F-QUEUE, so the
gate does not circle back to R.3). Step 3's scripts all exist once steps 0–2
have run. No new file-not-found was introduced. Wording nit, not a finding:
"there is no file for step 2 to apply" reads as self-reference inside step 2
itself, and `guard-push-cases.sh`/`guard-clean-room-cases.sh` in step 3 are on
`main` — the missing one is only `protected-files-cases.sh`. The sense is
clear from the sentence's subject.

**3. MINOR — closed, and matching the source.** The runbook now says `02b`
and `07` are the window variants, both reverted in R.4, `05`, `06`, `08`
permanent. That is F.2's own wording: `WP-F.2.md` "Apply strictly in order:
`05` creates `_policy.py` and `06`–`08` extend it … `07` is window-scoped
(apply for R.3, revert in R.4 — the same window as `02b`), `08` and `05`/`06`
are permanent."

**4. MINOR — closed without touching `.gitignore`** (an accepted option: the
first pass allowed either the `.gitignore` line or the softened sentence).
All three sentences now name `.git/info/exclude` and carry the guarded
one-time write — `RUN-R.3.md` checklist step 0 and lane setup, `QUEUE.md`
header — and the `.gitignore` claim is now true: `grep '\.wt' .gitignore`
finds nothing, `.wt/` sits at line 7 of this clone's `info/exclude`, **once**
(the round-1 collapse holds; note that `git worktree` shares that one file,
so a lane worktree reads the same rule). Step 0 runs exactly the guarded
write the two prose sentences quote. The extra at `prompts/README.md:261` is
legitimate: same false claim, file already on this branch's allowed list
(`040331c` touched it), one hunk, no new mechanism. Residual "git-ignored"
phrases elsewhere in the tree are about `.r3-stubs/`/`.r3-targets`, which *are*
in `.gitignore` (lines 33 and 36) — unrelated and correct.

**5. MINOR — closed, both causes reproduced independently.** `prek
run --all-files` on this delta: exit 1, two `Failed` —
`agent files meta test` (tracked `sync-agent-files.cpython-314.pyc`,
9326 → 9333 bytes) and `provenance gate (report-only until WP-R R.3)`. Run in
isolation, the gate hook prints "report-only, so this run succeeds" and *still*
exits 1, with `uv.lock` rewritten by 395 insertions / 1 deletion — the exact
figure the report now carries, so the failure is the file modification and not
the findings. `git ls-tree main scripts/__pycache__/` is empty, so cause (a)
is indeed already gone on `main` and cause (b) ends with patch 09. The
report's row and its two-paragraph explanation are accurate as written.

**6. NIT — closed to the byte.** Diffed the runbook's fenced block against
the merged `run_gate.sh --help` "Lane command" block: **character-identical**,
`<lane paths>` placeholder included, both before and inside the simulated
merge.

## What I re-ran

| check | result |
|---|---|
| `uv sync` | dirty `uv.lock` as foretold; `git checkout -- uv.lock` before every status/commit check, never committed |
| `uv run pytest tests/provenance/test_r3_lanes.py -q --no-cov` | 4 passed |
| `uv run pytest` | **1808 passed**, coverage gate held |
| `ruff check .` / `ruff format --check .` | passed (117 files) |
| `uv run mypy` | success, 116 source files |
| `uv run prek run --all-files` | exit 1, two Failed hooks — finding 5 |
| `git apply --check` patch 09, throw-away `worktree add --detach $(mktemp -d) dba8649` | clean; worktree removed |
| `citations.py docs/rework` | 0 hits, exit 0 |
| trailer grep over `dba8649..HEAD` | empty |
| gate block vs merged `run_gate.sh --help` | character-identical, pre-merge and in the merge state |
| merge surface at `main` = `20fe4c5` | `git merge --no-commit --no-ff main`: clean, zero conflicts, `CHANGELOG.md` auto-merged (one `### Added` / `### Changed` / `### Fixed` each, F.3's dev-deps entry under Added, F.4's under Changed) |
| merged state, `test_r3_lanes.py` + `tests/meta` | **23 passed** |
| merged tree's `RUN-R.3.md` gate block vs merged `run_gate.sh --help` | identical; `git diff --cached HEAD -- scripts/provenance/run_gate.sh` empty, so no lane moved that help text |
| merged tree, `ls-files scripts/__pycache__` | empty — F.4's `.pyc` untracking survives the merge, so the merged branch does not resurrect it |

Two environment traps confirmed live, both mine to handle and neither a
finding against the branch: `uv run` re-locks the protected `uv.lock` while
patch 09 is unapplied (395 lines per invocation), and the base `dba8649` still
tracks `scripts/__pycache__/*.pyc`, which the suite recompiles on every run.

## Merge instructions for the owner

1. `git merge --no-ff wp/F.3-r3-runbook-and-queue` — no conflicts expected at
   `20fe4c5`; nothing to hand-edit, and **no WP-R §8 hunk to drop** (finding 1
   round 1 was itself the false alarm).
2. With that merge, apply `09-uv-lock-r3-dev-deps.patch` and `uv sync`. Until
   `uv.lock` and `pyproject.toml` agree, every `uv run`/`prek` invocation
   re-locks the protected lockfile — that is the gate hook's `Failed`.
3. `scripts/__pycache__/*.pyc` is untracked on current `main`; the merge keeps
   it untracked, so nothing to remove by hand.
4. Before wave 0, run `RUN-R.3.md` checklist steps 0–6 in order. Step 2 is now
   the gate that matters: **F.2 must be merged first**, because patches
   `05`–`08` and `protected-files-cases.sh` are its artefacts and the runbook
   has no other way to get them. F-QUEUE marks F.2 *Before R.3? yes*
   (owner applies); patch `10` is already on `main` and is *recommended*, not a
   dispatch gate.

## Verdict

All six findings closed, the disclosed `prompts/README.md` extra legitimate,
the delta confined to the four prose files, code/`pyproject.toml`/patch 09
untouched, and the merge at `20fe4c5` clean with the lane test and `tests/meta`
green inside the merged tree. One correction to hold the runner to, cosmetic:
the report's `## Commits` block still lists only the eight pre-review commits
and does not name `4294f77` or `232781a` — fold them in or say "plus the two
round-1 commits". It is prose in a report, not a claim about behaviour, so it
does not gate the merge.

MERGE-CANDIDATE
