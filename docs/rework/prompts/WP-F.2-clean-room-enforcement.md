# WP-F.2: Clean-room enforcement that holds — guard patches for the owner

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/F.2-clean-room-enforcement` off `main` |
| Depends on | nothing |
| Runs in parallel with | WP-F.1, WP-F.3, WP-F.4 (this package writes only under `docs/provenance/owner-patches/`) |
| Size | M (≈ 1.5 days) |
| Merge before R.3 | **yes**, and the owner applies the patches before any R.3 lane starts |
| Protected files | **all targets are protected** (`scripts/guard/*`, `.claude/settings.json`, `opencode.json`, `.opencode/plugins/guard.ts`, `.github/hooks/guard.json`, `.pre-commit-config.yaml`). You do **not** edit them: you deliver patches + case scripts under `docs/provenance/owner-patches/` for the owner to apply |
| Session | run **without** `CLEAN_ROOM` (gate tooling: the case scripts must name the forbidden paths). Read no reference source and no `legacy/` file |

```
R=~/github/aioloxone
git -C $R worktree add $R/.wt/F.2 -b wp/F.2-clean-room-enforcement main
cd $R/.wt/F.2          # start your agent host here
```

Read first: `AGENTS.md`; WP-R §3 (implementation row and "Enforcement for implementers");
`docs/rework/queue/RUN-R.3.md`; `docs/provenance/owner-patches/README.md`,
`guard-clean-room-cases.sh`, `guard-push-cases.sh`; `scripts/guard/*.sh`; `.claude/settings.json`;
`opencode.json`; `.opencode/plugins/guard.ts`; `.github/hooks/guard.json`.

## Goal

Under `CLEAN_ROOM=1` an R.3 implementer cannot read, through any ordinary tool path, (a) the
reference implementation and `legacy/`, or (b) the derived code its lane deletes (current
bodies and tests, in any checkout or in git history) — and cannot switch the guard off or edit
protected files by shell. Allowed work (the lane's own worktree, `docs/spec/`, the allow-listed
external inputs, the R.3 gate commands) keeps working.

## Findings (reproduce each with the existing case-script harness before fixing)

- **L-2.** Hooks run `"$CLAUDE_PROJECT_DIR"/scripts/guard/*` and evaluate paths relative to that
  root (`_lib.sh:16`, `guard_paths.sh:33`). Started in the shared checkout (on
  `wp/A.2-day-wip`, 170 commits behind `main`) the guard in use has **no** clean-room block
  (`grep -c CLEAN_ROOM` → 0). With a root that is a parent of the lane worktree, protected-file
  and `legacy/` rules miss because paths gain a `.wt/<x>/` prefix (Edit of
  `<wt>/scripts/guard/guard_bash.sh`, `<wt>/.claude/settings.json`,
  `<wt>/.github/workflows/ci.yaml` → ALLOW). Started in `.wt/main`, every edit in the lane
  worktree is DENY ("outside the repository").
- **L-3.** With `CLEAN_ROOM=1`, `guard_bash.sh:94-105` allows: a reader after `&&`/`;`
  (`true && cat <ref>/…`), `cd <ref> && cat …`, a relative path to the reference checkout,
  `git -C <ref> show <rev>:<path>`, `ls`/`cp -r` of the reference, `cd legacy; cat …`,
  `rg -n def legacy`, `git log -1 -p -- legacy/`, the `~/github/wt/aioloxone/legacy/…` alias,
  `uvx --from <reference-package>`, `pip download <reference-package>`; and every read of the
  derived code a lane deletes: `git show HEAD~1:<path>`, `git show main:<path>`,
  `git log --patch -- <path>`, `git diff HEAD~1 -- <dir>`, `git cat-file -p main:<path>`,
  `git archive main <dir> | tar -x -O`, `git restore --source=main <path>`,
  `cat ~/github/aioloxone/.wt/main/src/…`. Claude's `Read(./legacy/**)` covers one checkout,
  `legacy/` exists in at least three. The OpenCode plugin hooks only
  `bash/shell/edit/write/patch` (`guard.ts:11-17`): OpenCode's `read`, `grep`, `glob`, `list`
  never reach `guard_paths.sh`. `opencode.json` `external_directory: deny` blocks the
  allow-listed PDFs (`~/Library/Caches/pyloxone/`) and RE notes for the read tool, while bash
  reaches any path. `~/github/aioloxone/dist/*.whl` holds derived code.
- **L-14.** `check_protected.sh:20-41` (the prek hook called binding) protects only recorded
  captures, LICENSE/NOTICE/AI_POLICY, CLAUDE.md and released CHANGELOG. Staged edits to
  `scripts/guard/guard_bash.sh .claude/settings.json opencode.json .github/workflows/ci.yaml
  .pre-commit-config.yaml uv.lock AGENTS.md` → exit 0. Under `CLEAN_ROOM=1` the bash guard
  allows `sed -i … scripts/guard/guard_bash.sh` and
  `git checkout wp/A.2-day-wip -- scripts/guard/guard_bash.sh .claude/settings.json`;
  `git commit -F <file>` bypasses the trailer check; there is no `commit-msg` hook and no
  `.github/CODEOWNERS` although `check_protected.sh:5` relies on it.

## Deliverables (all under `docs/provenance/owner-patches/`)

Work on **copies**: `mkdir -p docs/provenance/owner-patches/work && cp -r scripts/guard
.claude/settings.json opencode.json .opencode .github/hooks .pre-commit-config.yaml work/`,
edit the copies, produce patches with `git diff --no-index -U1 <orig> <copy>` rewritten to
repository paths, then delete `work/` before committing. Check every patch with
`git apply --check` on a clean worktree of `main`, in sequence.

1. `05-guard-root-and-segments.patch` — guards resolve each target path with
   `git -C <dir of target> rev-parse --show-toplevel` and evaluate rules relative to *that*
   worktree (fixes nested `.wt/` paths and the `.wt/main` lockout); bash guard splits the
   command on `;`, `&&`, `||`, `|`, newlines, `$( )` and backticks and checks every segment;
   `git` global options (`-C`, `--git-dir`, `--work-tree`, `-c`, `--no-pager`) are normalised
   before matching subcommands; `legacy` matched as a path component; relative paths resolved
   against the session cwd (`cd X && …` handled by tracking `cd` within the command).
2. `06-guard-clean-room-derived-code.patch` — under `CLEAN_ROOM=1`:
   - deny any segment that **names** a tainted location (reference checkout in any spelling,
     `legacy`, the shared checkout's `src/` and `dist/`, `.wt/main`, `~/github/wt/aioloxone`),
     whatever the verb (`ls`, `cp`, `rsync`, `tar`, `python`, `open`, …);
   - deny git object reads of history: `show`, `cat-file`, `log -p`/`--patch`/`-u`,
     `diff`/`difftool` with any revision argument, `archive`, `restore --source`,
     `checkout <rev> -- …`, `grep <rev>`, `stash show -p`, `format-patch`, `blame` —
     allowed only for revisions reachable from the worktree's `HEAD` **after** the lane's
     removal commit and for paths not listed in `.r3-forbidden` (one path per line, written by
     the orchestrator into the lane worktree; document the format);
   - deny installing or fetching the reference package (`pip download|install`, `uv pip`,
     `uvx --from`, `uv add`, `uv tool`).
   Add `.r3-forbidden` to the documented lane setup (WP-F.3 puts it in RUN-R.3).
3. `07-agent-config-read-denies.patch` — `.claude/settings.json` Read denies for
   `**/legacy/**`, `~/github/aioloxone/.wt/main/**`, `~/github/aioloxone/src/**`,
   `~/github/aioloxone/dist/**`, `~/github/wt/aioloxone/**` (keep the existing ones);
   `.opencode/plugins/guard.ts` also hooks `read`, `grep`, `glob`, `list` (both plugin API
   versions) and maps their path argument for `guard_paths.sh`; `guard_paths.sh` applies the
   clean-room path rules to reads (it is currently written for edits only — the Claude matcher
   gains `Read|Grep|Glob` for it); `opencode.json` `external_directory` becomes an allow-list
   of exactly the WP-R §3 external inputs (PDF cache dir, the allowed RE-note directory minus
   the three excluded files) instead of a blanket deny.
4. `08-protected-files-everywhere.patch` — one shared list of owner-only paths
   (`scripts/guard/protected-paths.txt`) read by `guard_paths.sh` **and**
   `check_protected.sh`; `check_protected.sh` rejects staged changes to every listed path
   without `ALLOW_PROTECTED_EDIT=1`; `guard_bash.sh` denies shell writes to listed paths
   (`>`/`>>` redirection, `tee`, `sed -i`, `perl -i`, `cp`/`mv`/`rm` onto them,
   `git checkout|restore … --` of them, `git apply` touching them); a new `commit-msg` stage
   hook (`.pre-commit-config.yaml`, `default_install_hook_types: [pre-commit, commit-msg]`)
   rejecting `Co-Authored-By:`, `Assisted-by:` and agent `Signed-off-by:`; a
   `.github/CODEOWNERS` naming the owner for the listed paths (new file, also in the list).
5. `guard-clean-room-cases.sh` and `guard-push-cases.sh` extended (these are not protected —
   edit in place): every ALLOW row in the findings above becomes a **must deny** case; must-allow
   cases: the lane's own files, `docs/spec/**`, reading a PDF in the allow-listed cache dir,
   `uv run scripts/provenance/run_gate.sh --blocking --targets-file .r3-targets --prerewrite 7de6aed`,
   `uv run python scripts/provenance/similarity.py --all-files --ref "prerewrite=$PWD@7de6aed:src" <file>`,
   `uv run stubgen -o .r3-stubs src/aioloxone/<module>.py`, `git rm src/aioloxone/<module>.py`,
   `git log --oneline`, `git diff` (worktree vs index), `git commit -m "…"`. A new
   `protected-files-cases.sh` for deliverable 4 (stages probe edits in a temp clone).
6. `docs/provenance/owner-patches/README.md`: table rows for 05–08 (what / when / permanent?),
   apply order, the verify commands; correct the stale header ("none applied": 02b, 03, 04 are
   applied on `main`; 01 and 02a are applied in amended form).

## Tests

The case scripts are the tests. Each must be run **three** times and the output pasted in the
report: against the current guards (shows every new must-deny row failing — the non-vacuity
proof), against the patched copies (all pass), and with `CLEAN_ROOM` unset (the spec-team
allowances still pass). `uv run pytest tests/meta` stays green; add a meta test that the Claude
hook matchers and the OpenCode plugin `GUARDS` map cover the same tool set.

## Out of scope

Editing any protected file directly; `scripts/provenance/` (WP-F.1); queue/prompt text
(WP-F.3); CI workflows (WP-F.5); the shared checkout's branch (owner action, listed in WP-F.3).

## Rules

- Do not read reference sources or `legacy/` content; the case scripts only need path strings.
- No live Miniserver or Home Assistant; no `mcp__loxone__*` tool.
- Never push, tag or publish. No AI attribution trailers, no `Signed-off-by` added by you.
- Patches use `-U1` context (the `trailing-whitespace` hook strips a lone leading space of blank
  context lines — see the owner-patches README) and must `git apply --check` in sequence on `main`.

## Verification

```
for p in docs/provenance/owner-patches/0{5,6,7,8}-*.patch; do git apply --check "$p" || echo "FAIL $p"; done
tmp=$(mktemp -d); git worktree add --detach "$tmp" main && (cd "$tmp" && for p in "$OLDPWD"/docs/provenance/owner-patches/0{5,6,7,8}-*.patch; do git apply "$p"; done \
  && CLEAN_ROOM=1 bash "$OLDPWD"/docs/provenance/owner-patches/guard-clean-room-cases.sh --guard-dir scripts/guard \
  && bash "$OLDPWD"/docs/provenance/owner-patches/guard-push-cases.sh --guard-dir scripts/guard \
  && bash "$OLDPWD"/docs/provenance/owner-patches/protected-files-cases.sh); git worktree remove --force "$tmp"
uv run prek run --all-files && uv run pytest
```

## Report

`docs/rework/reports/WP-F.2.md`: per finding the rows that were ALLOW and are now DENY (table),
the three case-script runs, the patch list with apply order, the owner checklist (apply 05–08,
`uv run prek install --hook-type commit-msg`, start each R.3 host inside its lane worktree with
`CLEAN_ROOM=1`, run the case scripts once), and any spelling you could not close (with why).
