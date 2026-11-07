# Owner patches: WP-R R.1, WP-F.2, WP-F.5, WP-G.1, WP-G.2, WP-G.3 and WP-G.5

Twenty patch files. **None of them is applied by the branch that carries them**:
every file they touch is protected — guard scripts, agent configuration,
`AGENTS.md`, `uv.lock`, `.gitleaks.toml`, `.pre-commit-config.yaml`,
`.github/workflows/` — with one timing caveat the list itself creates:
`.agents/skills/release/SKILL.md`, which patch `14` edits, joins the owner-only
list only when `16` is applied (until then it is an ordinary file, and `14`
before `16` is not guarded by the list). The packages propose and the owner
applies. Each patch carries its own reason at the top.

| patch | what it does | when | permanent? |
|---|---|---|---|
| `01-guard-push-policy.patch` | catches `/usr/bin/git push`, `command git push`, `env git push`, `\git push`; documents the one-push exception WP-R §7.2 recommends | **landed** (amended form, `main`) | yes |
| `02a-guard-clean-room-reads.patch` | the WP-R §3 read block in both guard scripts, behind `CLEAN_ROOM=1` | **landed** (amended form, `main`) | yes, inert unless the switch is set |
| `02b-agent-config-clean-room-denies.patch` | the same denies *unconditionally* in `.claude/settings.json` and `opencode.json` | **applied** (`44b9a80`) — those denies are live in every agent session today, not queued for R.3; the R.4 step is to *revert* them, and until someone does, "the R.3 window" means "now" | no — R.4 reverts it |
| `03-agents-rule-4-no-logging.patch` | rule 4 reworded for night-report N5: `protocol/` returns diagnostics, the transport logs | **landed** (`main`) | yes |
| `04-prek-ci-provenance-job.patch` | the provenance gate as a prek hook and a CI job, both report-only | **landed** (`main`) | yes; R.4 flips it to blocking |
| `05-guard-root-and-segments.patch` | WP-F.2 L-2: judge each path in the worktree that owns it, split a command into segments, track `cd`, normalise `git -C …` spellings | now, both repositories | yes |
| `06-guard-clean-room-derived-code.patch` | WP-F.2 L-3: every verb reaches the reference, not just the four readers; the lane's own `src`/`tests`/`dist` and another checkout's; git history objects; `.r3-forbidden`/`.r3-removal`; package-index fetches | for R.3 (with `CLEAN_ROOM=1`) | yes, inert unless the switch is set |
| `07-agent-config-read-denies.patch` | WP-F.2 L-3: hook `read`/`grep`/`glob`/`list` to the path rules, turn `external_directory` into WP-R §3's allow-list, add the shared-checkout and alias read denies | only for the R.3 window, revert in R.4 | no |
| `08-protected-files-everywhere.patch` | WP-F.2 L-14: one owner-only list read by the guards, the pre-commit hook and a new `CODEOWNERS`; the shell writes that reach it; a `commit-msg` hook for AGENTS.md rule 11 | now, both repositories | yes |
| `09-uv-lock-r3-dev-deps.patch` | WP-F.3: the `uv.lock` entries for the three dev tools the R.3 lane prompt asks for (`hypothesis`, `pytest-benchmark`, `mutmut`), dev-group only | now, with the WP-F.3 merge: until it is applied, every `uv run`/`uv sync` re-locks this protected file in your worktree | yes |
| `10-agents-md-map-and-clean-room.patch` | WP-F.4: the AGENTS.md repository map made true, coverage truth, the clean-room pointer (regenerate derived files after applying) | now | yes |
| `11-ci-provenance-corpus.patch` | WP-F.5 L-7: give the provenance job a corpus — clone the public reference repository `--filter=blob:none --no-checkout` into `runner.temp`, pass upstream `master` (and the pinned baseline, where it resolves) as `PROVENANCE_REFS`, cache the fingerprints under the resolved commits, fail the run when no corpus resolved | now, with the packaging change on the WP-F.5 branch | yes; R.4 uncomments `PROVENANCE_GATE` |
| `12-ci-gitleaks-history.patch` | WP-F.5 L-15: the `secrets` job runs the pinned gitleaks release binary (version and sha256 in job env) over `--all` history and over the work tree, and greps the `N commits scanned` line so a scan that read nothing fails; the prek hook stays as it is for local commits | now | yes |
| `12b-gitleaks-history-allowlists.patch` | WP-F.5 L-15, second half: the allowlists that scan needs to be green — five `[[allowlists]]` entries naming the 15 synthetic values the first honest history run reports, one verified shape at a time, never a directory; `src/` and `tests/fixtures/recorded/**` stay fully scanned | **before** `12`'s history job has its first green run, or that job reports those 15 | yes |
| `13-ci-sdist-contents.patch` | WP-F.5 L-16: the `build` job runs `scripts/check_package_contents.py dist` instead of printing twenty names and passing | now, paired with the sdist packaging commit on that branch | yes |
| `14-release-gates.patch` | WP-F.5 L-17: `release.yaml` re-runs pytest, the coverage gate and the provenance gate on the tagged commit before `build`, re-checks artefact contents before `publish`, refuses a tag whose version does not match the artefact names, and pins every third-party action there by full commit SHA with the tag in a comment | now | yes; R.4 may replace the duplicated checks with a `workflow_call` ci.yaml — owner decision, WP-F.5 report |
| `15-guard-clean-room-reads-v2.patch` | WP-G.2 G-1, G-2, G-3, G-7, G-9, G-10, G-16: paths judged as the volume opens them (another case, a glob, a component that holds the reference, another checkout's derived tree — a listed directory stays derived until **every** path the anchor holds under it has been rebuilt, not merely any one of them), git as an allow-list of argv shapes instead of a deny-list of flags (`git grep`, any revision in a `git diff` argv and the three path-listing flags `--stat`/`--name-only`/`--name-status` refused, as they print or name the removal's bodies), `.r3-forbidden`/`.r3-removal` judged fail-closed — with the rules armed a **missing** `.r3-forbidden` denies every read under `src/` and `tests/` whether or not a hash was exported — and arming taken from the marker as well as the switch, one-liners and `find … -exec` refused, percent-escaped and padded reference names matched, the tool's own `workdir` honoured *and* fenced, a hard link out of the lane denied, the lane's own words and gate tools no longer read as theft, and a budget (`6 s`, 150 distinct paths, checked at every mode's "allow") below every host's hook timeout with a plugin deadline whose expiry is a denial | for R.3, after `05`–`08` | yes, inert unless a lane arms it, at one more policy process per tool call (the WP-G.2 review measured +50–125 ms on an unarmed session) |
| `16-protected-writes-v2.patch` | WP-G.3 G-5, G-6, G-12, G-14 (the guard half), G-17: the owner-only comparison folds case the way the volume does, writers modelled off argv (`dd of=`, `>|`, `cp -t`, `ln`, `awk -i inplace`, `perl -pi`, an interpreter given `-c`/`-e`, a globbed or `$variable` target under a listed directory), git writers that name **or could reach** a listed path including the whole-tree forms, a patch from stdin/glob/missing file refused, `.git/**` of any repository and the user-level agent config never writable, hook bypasses refused (`-n`, `--no-v…`, `-c core.*`/`include*`/`alias.*`, `git config` writes to those keys, `PREK_SKIP`-style owner switches matched after quote removal and in `${…}` building), `uv` calls that would rewrite `uv.lock` denied, both staged-tree gates refuse a repository whose common `core.bare` is true, and `apply_patch` plus a patch's own headers reach the path rules — with the gate's own inputs
and the orchestrator's `scripts/r3/` on the owner-only list, and a lane that runs
`scripts/r3/dispatch.sh` or `gate.sh` refused while the rules are armed (REVIEW-G.1
finding 1) | now, after `05`–`08`+`15` | yes, except the six `protected-paths.txt` lines R.4 drops (list below) |
| `17-r3-window-mcp-and-sandbox.patch` | WP-G.1 G-7, G-8: the R.3-window MCP and web-tool denies in both agent configs (the user-level MCP servers that read any file, the browser tools, `WebFetch`/`WebSearch`), the `mcp__.*` hook now runs `guard_paths.sh` (it ignored MCP tool input before), a `file://` deny in `_policy.py` for path/url-shaped tool payload keys while a lane is armed (G-8's hole with the guard's own vocabulary), and the Claude Code `sandbox` block — deny-read roots (reference checkout, other checkouts' derived trees, `legacy/`, the user MCP config), allow-read the current directory, network to the package index only | for R.3, after `05`–`08`, **with `15` before it** (its `_policy.py` hunk is generated on `15`'s output) | no — R.4 reverts it |
| `23-interface-snapshot-cg-g10-ruling.patch` | WP-H.1: apply the owner's CG-G10 ruling of 2026-11-04 to the interface snapshot and its README (CG-G10-12 ruling column: the regenerated shapes, the kept names, and the additions of CG-G10-1/3/8/9/10/11/13) | now, **before the first R.3 lane is dispatched** | yes |
| `18-lib-guard-gates-comment.patch` | WP-G.5 G-13/G-17: the `scripts/guard/_lib.sh` "which gates bind" comment the integration wrote in its `F.2-guard-gates-comment.patch`, carried here **verbatim** so one text lives in both repositories and `_lib.sh` stays byte-identical (the text names the integration's docs — one repository owns them, the other points); plus `scripts/guard/parity.sh` and `scripts/guard/PARITY.sha256` and the `guard-parity` prek hook — the manifest pins the content of `scripts/guard/*` the two repositories agree on, the hook hashes the directory on every commit and on `prek run --all-files`, and the next commit in whichever repository drifts fails | now, after `05`–`08` and `15`–`16`; the integration applies its `F.2-guard-gates-comment.patch` for the comment and its `18i-guard-parity.patch` for the same parity bytes | yes |

## State, honestly

`01`, `02a`, `03` and `04` are in `main` — `git apply --check` no longer passes
for them, because the applied text is what changed (the owner's amended form of
`01`, later edits around `03`'s and `04`'s hunks). Keep the files: they are the
provenance of what is in the guard today, and the case scripts below still test
the result. `02b` **is** applied — measured in WP-F.5, and it contradicts the
earlier note here: `44b9a80` applied it for the R.3 window, `.claude/settings.json`
carries its `Read(./legacy/**)`, `Read(~/github/PyLoxone/**)`,
`Read(~/github/wt/**PyLoxone*)`, `Bash(git log -p:*)` and `Bash(git blame:*)` lines,
`opencode.json` carries its `"read": { … "deny" }` block, and
`git apply --check -R` is clean for it on `main`. (`external_directory` is still
`"deny"` there, but that value predates `02b` and is not part of it — the deny is
what `07` widens.) That reverse check is the general way to tell a landed patch
from a rejected one: applied forward a landed patch fails too.

`09`, `10`, `11`, `12`, `12b`, `13` and `14` are pending. The WP-F.5 five are
`git apply --check` clean on `main` alone and in the numbered order; measured, they
are order-independent (`12` fits pristine `main`, `11` fits after `12`), so the
numbered order is convention plus one real dependency: **`12b` before patch `12`'s
history job has its first green run**, or that job reports the synthetic findings
the allowlists name — 14 of them from a single-branch `main` (407 commits), 14 in
its work tree. `11`, `12` and `13` edit `ci.yaml`, `14` edits `release.yaml` and
`.agents/skills/release/SKILL.md`, and `12b` edits `.gitleaks.toml` — which is why
`12b` exists: that file is in `OWNER_ONLY` (`scripts/guard/guard_paths.sh:51`), so
WP-F.5 proposes the allowlists rather than editing them on a branch, and
`tests/test_gitleaks_allowlist.py` pins the config as the patch leaves it and works
before and after the owner applies it.

`05`–`08` are new in WP-F.2 and are **not** applied anywhere: they were verified
against a throw-away `main` worktree. Apply them **in the numbered order**. That
is how the hunks were generated — each against its predecessor's output — and it
is the order the report's byte-identity proof replays. The load-bearing facts,
measured (review finding 7): `05` creates `_policy.py`; `06` extends it; `07`
and `08` each need the file `05`–`06` leave behind but not each other — `05 08`
applies on its own, and `05 06 08 07` yields a byte-identical tree — while `07`
or `08` alone are rejected:

```bash
for p in 05-guard-root-and-segments 06-guard-clean-room-derived-code \
         07-agent-config-read-denies 08-protected-files-everywhere; do
    git apply --check "docs/provenance/owner-patches/$p.patch" &&
    git apply "docs/provenance/owner-patches/$p.patch"
done
```

`15` is new in WP-G.2 and is **not** applied anywhere either. It rewrites the
guard `05`–`08` build, so its hunks are generated against their output and it
follows them: apply **`05 06 07 08 15`** with the loop above extended by
`15-guard-clean-room-reads-v2.patch`. Measured, in throw-away detached worktrees
at `df26724` (the commit `05`–`08` build; `main` has moved since): `15` is
`git apply --check` clean after `05 06 07 08`, and rejected after `05 06`
(`scripts/guard/_policy.py:436`), on pristine `df26724` and on pristine `main`
(`scripts/guard/_lib.sh:19`, and `scripts/guard/_policy.py: No such file or
directory` in both) — it needs `08`'s owner-only list as much as `05`'s
`_policy.py`. Applying it produces a tree byte-identical to the one the hunks
were generated from, for all four files it touches, and `git apply --reverse
--check` passes on the applied tree. `15` adds no tool capability, so
`tests/meta/test_agent_files.py`'s in-memory replay (which globs
`0[5-8]-*.patch`) still judges the state patch `07` leaves; the new
`tests/meta/test_guard_budget.py` replays `05 06 07 08 15` itself, runs the shell
guard over a command too wide to check, proves the order both ways (clean after
`05`–`08`, rejected without them), and pins the two rules the WP-G.2 review found
missing: a lane that lost its `.r3-forbidden` cannot read `src/` with nothing
exported, and a per-call `workdir` outside the lane is a denial.

Two of `15`'s knobs belong to `16` and are named here so the hand-off is in one
place: writing `.r3-forbidden` and `.r3-removal` is WP-G.3's half (patch `16`),
and so is adding `GUARD_TOKEN_BUDGET` — which relaxes the wide-command budget —
to the list of guard switches the environment may not set (review F-5). Until
`16` lands, `GUARD_TOKEN_BUDGET` is only ever read from the host environment,
which a lane has no write access to.

The evidence for `15` is `guard-clean-room-cases.sh`, run three ways against the
guard of each state, as WP-G.2's report tables: against `05`–`08` alone **106 of
the 250 rows fail** (98 rows the old guard lets through, 8 rows it denies that the
lane's own gate needs); against `05 06 07 08 15` all 250 behave; with
`CLEAN_ROOM` unset the R.2 spec-team
allowances still hold, and a row run inside a lane directory is still held to the
rules by that lane's `.r3-forbidden`. `guard-push-cases.sh` and
`protected-files-cases.sh` stay green on the same tree.

`16` is new in WP-G.3 and is **not applied anywhere either**. Its hunks are generated
against the `05 06 07 08 15` tree (`-U1`), so it follows `15`; measured in throw-away
trees at `main` @ `4854def` — where `05`–`08`+`15` leave the six files byte-identical to
where they were at `df26724`: `git apply --check` clean after `05 06 07 08 15`, rejected
on pristine `main`, after `05 06` and after `05 08` (`_policy.py` needs `05`, the
owner-only list needs `08`, and `15` rewrote the regions `16` edits); applying it
reproduces the tree the hunks came from for **all six** files, a second independent
build of the hunks is byte-identical, and `git apply -R` takes the tree back byte for
byte. `17`'s hand-off note asked whether `16` collides with it: it does not — `16` is
`--check` clean on the `05`–`08`+`15`+`17` tree, `17` is clean after `16`, the two stack
orders agree byte for byte on all six files they touch between them, and `16` reverses
out of a tree that carries `17` without disturbing it. Apply **`05 06 07 08 15 16`**
with the loop above extended by `16-protected-writes-v2.patch`, or `05 06 07 08 15 16 17`
with `17` last.

Evidence: both case scripts, three runs each, in `docs/rework/reports/WP-G.3.md`.
`protected-files-cases.sh` is 145 rows — against `05`–`08`+`15` **53 fail** (the G-5
writers, the G-6 hook bypasses and owner switches, the G-12 gate inputs and `uv` rows),
against `05`–`08`+`15`+`16` all 145 behave, with `CLEAN_ROOM` unset as well; the new
section F is the G-14 regression (a linked worktree whose `pre-commit` hook runs the
script itself, then `core.bare` read back in the sandbox *and* in the shared
repository). `guard-clean-room-cases.sh` is 327 rows — **54 fail** against
`05`–`08`+`15` (44 holes and 10 `scripts/r3` rows), and with `16` all 327 behave
**against a patched worktree**, in clean-room mode and with the switch unset; run
`--guard-dir` against an archive-extracted tree instead and four `$primary` walk rows
answer `allow` for the wrong reason — the guard's sibling-worktree enumeration needs a
real checkout (the diagnosis is in `WP-G.3.md` §10).
The 250 rows WP-G.2 measured still behave on the `16` tree: `16` denies `uv run` and
`uv sync` unless they carry `--locked`/`--frozen`/`--no-sync`, and every lane gate
command in those rows does, so the gate's own spelling is what the rows now use.

Six of the eleven lines `16` adds to `protected-paths.txt` are the R.3 window and **R.4
drops them**: `scripts/provenance/`, `docs/provenance/interface/`,
`docs/provenance/owner-patches/`, `tests/provenance/test_r3_lanes.py`, `pyproject.toml`,
`conftest.py`. Five stay for good: `.r3-forbidden` and `.r3-removal` (an agent writes its
own clean-room rules by editing them), `.agents/skills/release/SKILL.md`,
`docs/provenance/prerewrite-rev` (the anchor every diff is measured from) and
`scripts/r3/` — WP-G.1's review found that a lane could simply run
`bash scripts/r3/dispatch.sh protocol`, and dispatch makes its removal commit with
`--no-verify`, so `16` makes those scripts owner-only to edit **and** refuses to run them
while the clean-room rules are armed; every direct execution spelling is refused, and the
variable and piped spellings (`D=…; bash $D`, `cat … | bash`) sit in the argv-blind class
the guard already names, their damage bounded by dispatch's own state refusals, the pins
and the human gate. The intended caller is the orchestrator's unarmed session.
One consequence to know before applying:
`docs/provenance/owner-patches/` joins the list, so after `16` the case scripts in this
directory are owner-only too — a later edit to them is the owner's, not a lane's.
The one ordering that is **not** free: land `16` before, or with the opening of, the
R.3 window — `docs/provenance/prerewrite-rev` is the pin the blocking gate reads
(`run_gate.sh`, WP-G.4) and until `16` no rule protects it from a lane's edit.

`17` is new in WP-G.1, **not applied anywhere**, and order-pinned one way: its
hunks were generated against the `05 06 07 08 15` tree. Measured in
throw-away trees at `a14db66`: `git apply --check` clean after `05 06 07 08 15`
and after `05 06 07 08 09 15` (`09` touches only `uv.lock` and is
order-independent), **rejected** on pristine `main` and after `05 06` (its
`.claude/settings.json` hunks need `07`'s read-deny lines); it stacks after
`05 06 07` without `08` and after `05 06 07 08` without `15` — `15`'s hunks
and `17`'s do not collide inside `_policy.py`, so the numbered
order is proven, not load-bearing. Applying the numbered chain produces a tree
byte-identical to the tree the hunks were generated from — sha256-equal for all
four files it touches (`.claude/settings.json`, `opencode.json`,
`scripts/guard/_policy.py`, `scripts/guard/guard_paths.sh`) — and
`git apply --reverse --check` passes on the applied tree. All three case
scripts pass on the `05`–`08`+`15`+`17` tree. The new behaviour has one
measured pair, replayed by `tests/r3/test_guard_patch17.py` from HEAD: a
`mcp__chrome-devtools__navigate_page` payload carrying a `file://` path is
**allowed** by the `05`–`08`+`15` guard (no path key — finding G-8) and
**denied** after `17`, and stays inert with `CLEAN_ROOM` unset. One stacking
note for the owner: `17`'s `_policy.py` hunk sits in `mode_path`; if `16`
(WP-G.3) edits that region, re-stack `17` on the merged guard — measure with
`git apply --check`, never with `-3`.

`18` is new in WP-G.5 and is **not applied anywhere**. Its hunks are generated
against the `05 06 07 08 15 16` tree (the hook entry's context is `08`'s
`commit-trailers` hook); measured in a throw-away worktree at `113f617`:
`git apply --check` clean after `05 06 07 08 15 16` **and** after
`05 06 07 08 15 16 17` — `17` edits neither `_lib.sh` nor `.pre-commit-config.yaml`,
so `18` slots in before or after it. The comment replacement reproduces the
integration's `F.2-guard-gates-comment.patch` byte for byte, so the same
`_lib.sh` comes out of `… 16 18` here and of `… F.2-guard-gates-comment … 16
18i` there. A `-U1` hunk can match a tree it was not cut against, so what
makes the order true is not the check but the manifest: `PARITY.sha256` pins
the content of all eleven `scripts/guard/` files the chain is supposed to produce
(`parity.sh` hashes the directory except the manifest itself, and the
`guard-parity` hook asks it on every commit), and a tree built in the wrong
order or carrying an un-mirrored edit fails it instead of passing quietly.
Non-vacuous: `git apply --exclude=scripts/guard/_lib.sh` (the chain without
`18`'s comment) leaves `parity.sh` exiting 1 naming `scripts/guard/_lib.sh`;
applied whole it reports `11 files match`. The known documented exception is
`17`: while it is applied, this check fails here on `_policy.py` and
`guard_paths.sh` — the library-only split `17` introduces — and the hook runs
on every commit, so **every library commit fails for that whole window**; an
agent may not bypass a failing hook, which makes "accept the split until
R.4" a human-bypass-per-commit cost, not a free option. At R.3 open, pick one
close: hold `18`/`18i` until R.4 reverts `17` (the drift the manifest would
catch then is the documented split itself), or apply `17`'s two guard hunks
in the integration — they apply verbatim, the trees are equal pre-`17` —
**and** regenerate `PARITY.sha256` from the post-`17` bytes in **both**
repositories in the same change; mirroring alone leaves both sides failing
the manifest, which pins the pre-`17` hashes. The same close ships in
`parity.sh`'s own header. Both repositories' `parity.sh` and `PARITY.sha256`
are the same bytes; the proof
that the two `scripts/guard/` directories are identical after their documented
lists — an empty `diff -rq`, two passing `parity.sh` runs, and the non-vacuity
above — is `docs/rework/reports/WP-G.5.md`.

These files go through the repository's own hooks, which is a detail worth
knowing before you apply them: `trailing-whitespace` strips the single leading
space of a blank context line, so every patch here uses one line of context
(`diff -U1`) and a hunk is not truncated by it.

`02b` is the heavy variant of `02a`: use `02a` unless R.3 runs in a repository
where the environment variable can be trusted to be set. Its cost is real — in
that window a reviewer subagent loses `git show`, and the R.2 spec team cannot
work in the same checkout. `07` has the same window and the same revert step,
because R.2 needs the read access back.

## Applying 11, 12, 12b, 13 and 14 (WP-F.5: CI, release and packaging)

The rows are in the table above. These five need no repository setting beyond the
patches themselves — no GitHub environment, no token, trusted publishing untouched
— with one exception worth naming before you apply them.

Apply them in the numbered order. It is convention for `11`/`12`/`13` (`ci.yaml`,
different jobs, measured order-independent) and for `14` (`release.yaml` plus
`.agents/skills/release/SKILL.md`), and a real dependency for `12b`: the
history-scanning job patch `12` adds reads `.gitleaks.toml`, so until `12b` is
applied that job reports the synthetic findings the allowlists name: 14 from a
single-branch `main` (407 commits), 15 from a single-branch `wp/F.5` (416 — that one
extra line is `tests/test_gitleaks_allowlist.py` naming a `FAKE_AES_KEY` constant,
which is the test doing its job), 17 over every ref of the owner's repository (453;
that last count drifts with the machine's refs, the 17 does not).
This branch's tree still reports them, with `main`'s config, because the branch
deliberately does not carry the config change.

One thing `11` cannot do on its own: the pinned baseline `d266d8e` is a commit in
the fork `legacy/README.md` names, not in the public repository, so the step emits
a workflow warning and scans upstream `master` either way. Publishing that fork, or
naming a public commit in `AILOXONE_REFERENCE_COMMIT`, is the owner's one-time
action; nothing else in these five patches needs a setting.

```bash
git apply --check docs/provenance/owner-patches/11-ci-provenance-corpus.patch  # and 12, 12b, 13, 14
git apply docs/provenance/owner-patches/11-ci-provenance-corpus.patch \
          docs/provenance/owner-patches/12-ci-gitleaks-history.patch \
          docs/provenance/owner-patches/12b-gitleaks-history-allowlists.patch \
          docs/provenance/owner-patches/13-ci-sdist-contents.patch \
          docs/provenance/owner-patches/14-release-gates.patch
actionlint .github/workflows/*.yaml  # release binary: github.com/rhysd/actionlint/releases
uv build && uv run python scripts/check_package_contents.py dist
uv run pytest tests/test_gitleaks_allowlist.py -q    # pins the config to the fixtures, both states
uv run prek run --all-files
```

## Verify after applying

```bash
bash docs/provenance/owner-patches/guard-push-cases.sh --guard-dir scripts/guard
bash docs/provenance/owner-patches/guard-clean-room-cases.sh --guard-dir scripts/guard
bash docs/provenance/owner-patches/protected-files-cases.sh --tree .
uv run python scripts/sync-agent-files.py --check     # after 03
uv run prek install --hook-type commit-msg            # after 08
uv run prek run --all-files
uv run pytest tests/meta -q                            # the hook-parity test
```

For `12` and `12b`, the scan itself is the check, and the order shows up here: the
history job is only green once the allowlists are in. With `12` applied and `12b`
not, it reports the synthetic values the allowlists name; after `12b`, nothing. The
counts depend on which refs the checkout carries, so they are measured, not guessed,
and quoted with their ref set (WP-F.5 review finding 7). gitleaks 8.28.0, `main`'s
config, `--log-opts="--all"`:

| checkout | refs | commits | history | work tree |
|---|---|---|---|---|
| `main` @ `9a9955c`, single branch | 2 | 407 | **14** | 6.26 MB, **14** |
| `wp/F.5`, branch tip, single branch | 2 | 416 | **15** | 6.37 MB, **15** |
| the owner's repository (every `wp/*` and `review/*` ref) | 56 | 453 | **17** | 6.37 MB, **15** |
| any of the three, after `12b` | | | **0** | **0** |

```bash
GITLEAKS_VERSION=v8.28.0   # the same version patch 12 pins, and its sha256
gitleaks git --config .gitleaks.toml --redact --log-opts="--all"
gitleaks dir . --config .gitleaks.toml --redact
uv run pytest tests/test_gitleaks_allowlist.py -q
    # 9 passed, before and after 12b: it replays the patch to read the effective config
```

The three history findings beyond `main`'s 14: one in `tests/contract/test_contract.py`
(that file only appears in another branch's history, so a `main` checkout never reads
it) and two in `tests/test_gitleaks_allowlist.py`, which names a `FAKE_AES_KEY`
constant — that file is the pin for these very allowlists, so it trips the generic
key rule on purpose and `12b` covers it by name.

The three case scripts take a guard directory (or, for `protected-files-cases.sh`,
a whole patched tree) so they can be run **before** anything in the repository
changes:

```bash
tmp=$(mktemp -d) && git worktree add --detach "$tmp" main
( cd "$tmp" && for p in 05-guard-root-and-segments 06-guard-clean-room-derived-code \
                       07-agent-config-read-denies 08-protected-files-everywhere; do
      git apply "../../docs/provenance/owner-patches/$p.patch"; done )
bash docs/provenance/owner-patches/guard-clean-room-cases.sh --guard-dir "$tmp/scripts/guard"
bash docs/provenance/owner-patches/protected-files-cases.sh --tree "$tmp"
git worktree remove --force "$tmp"
```

Run against the guards as `main` has them, the same scripts FAIL — the pre-patch runs
for the current rows are in `WP-G.3.md` §3 (WP-F.2 recorded 53 and 47 when the scripts
were smaller, before patches `15` and `16` changed what the scripts ask).
That is the point: it is the non-vacuity proof
that the patches close real gaps, and the WP-F.2 report pastes all three runs
(pre-patch, patched, and `CLEAN_ROOM` unset with the R.2 spec-team allowances).

`protected-files-cases.sh` also proves the `commit-msg` integration for real: it
installs the hooks in a throw-away repository and commits, and case E4 shows that
writing the new hook with `pass_filenames: false` — which the pre-commit docs
suggest for that stage — makes prek 0.5.9 pass no message file at all, so the hook
would approve every message. That is why the hook in `08` keeps the default.

## Not patches

- The `CHANGELOG.md` entry for the gate is in the branch: that file is not
  protected below `## Unreleased`.
- `docs/provenance/AUDIT.md` names three clean inputs that still carry a
  reference citation (`contract.py`, `errors.py`, one corpus `meta.json`). Those
  are one-sentence restatements in files a gate already approved, so they wait
  for the owner's ruling at the contract gate — `docs/provenance/contract-gate.md`
  item CG-5 — rather than being patched here.
- `lxcommunicator`'s licence (WP-R §3 clean input) is not in these patches: R.1
  could not read the project's licence from the local copy, so the owner decides
  where the citation lives.
- `.github/CODEOWNERS` in `08` names `@OWNER`, a placeholder: a real GitHub handle
  is personal data and does not enter the repository (AGENTS.md rule 2). Replace it
  in the same commit that applies `08`, or the rules resolve no owner (which blocks
  nothing, and breaks nothing).
- The integration repository (`ha-loxone-miniserver`) needs `05`, `06`, the
  `scripts/guard/` hunks of `07`, `08`, `15` and `16`, and gets them as its
  own files (WP-G.5, finding G-13): verbatim copies of `05`, `06`, `15` and
  `16`; `07i-agent-config-read-denies.patch` (the same `scripts/guard/` and
  `guard.ts` hunks, with the `.claude/settings.json` and `opencode.json`
  denies written against *that* repository's files and naming the same
  library-checkout paths `07` names); and `08i-protected-files.patch` (`08`
  with `.github/CODEOWNERS` *appended to* the file its `F.2-codeowners.patch`
  creates, not created over it). Its `18i-guard-parity.patch` carries the
  same `parity.sh` and `PARITY.sha256` bytes as `18`; the `_lib.sh` comment
  lives there in its `F.2-guard-gates-comment.patch` and here in `18` — one
  text, two patches, byte-identical `scripts/guard/` either way. The
  integration's `README-G.5.md` carries its full apply order and the measured
  transcripts, and `scripts/guard/parity.sh` — through `18`/`18i` — keeps the
  two directories honest after the owner applies.
