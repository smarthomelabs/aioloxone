# Owner patches: WP-R R.1, WP-F.2 and WP-F.5

Fifteen patch files. **None of them is applied by the branch that carries them**:
every file they touch is protected — guard scripts, agent configuration,
`AGENTS.md`, `uv.lock`, `.pre-commit-config.yaml`, `.github/workflows/`,
`.agents/skills/release/SKILL.md` — so the packages propose and the owner applies.
Each carries its own reason at the top.

| patch | what it does | when | permanent? |
|---|---|---|---|
| `01-guard-push-policy.patch` | catches `/usr/bin/git push`, `command git push`, `env git push`, `\git push`; documents the one-push exception WP-R §7.2 recommends | **landed** (amended form, `main`) | yes |
| `02a-guard-clean-room-reads.patch` | the WP-R §3 read block in both guard scripts, behind `CLEAN_ROOM=1` | **landed** (amended form, `main`) | yes, inert unless the switch is set |
| `02b-agent-config-clean-room-denies.patch` | the same denies *unconditionally* in `.claude/settings.json` and `opencode.json` | not applied; only for the R.3 window, revert in R.4 | no |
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
| `13-ci-sdist-contents.patch` | WP-F.5 L-16: the `build` job runs `scripts/check_package_contents.py dist` instead of printing twenty names and passing | now, paired with the sdist packaging commit on that branch | yes |
| `14-release-gates.patch` | WP-F.5 L-17: `release.yaml` re-runs pytest, the coverage gate and the provenance gate on the tagged commit before `build`, re-checks artefact contents before `publish`, refuses a tag whose version does not match the artefact names, and pins every third-party action there by full commit SHA with the tag in a comment | now | yes; R.4 may replace the duplicated checks with a `workflow_call` ci.yaml — owner decision, WP-F.5 report |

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

`09`, `10` and `11`–`14` are pending. `11`–`14` (WP-F.5) are `git apply --check`
clean on `main` and apply in the numbered order; `11`, `12` and `13` edit
`ci.yaml` — different jobs, but `12`'s hunk offsets assume `11` has landed — and
`14` edits `release.yaml` and `.agents/skills/release/SKILL.md`.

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

These files go through the repository's own hooks, which is a detail worth
knowing before you apply them: `trailing-whitespace` strips the single leading
space of a blank context line, so every patch here uses one line of context
(`diff -U1`) and a hunk is not truncated by it.

`02b` is the heavy variant of `02a`: use `02a` unless R.3 runs in a repository
where the environment variable can be trusted to be set. Its cost is real — in
that window a reviewer subagent loses `git show`, and the R.2 spec team cannot
work in the same checkout. `07` has the same window and the same revert step,
because R.2 needs the read access back.

## Applying 11–14 (WP-F.5: CI, release and packaging)

The rows are in the table above. These four need no repository setting beyond the
patches themselves — no GitHub environment, no token, trusted publishing untouched
— with one exception worth naming before you apply them.

Apply them in the numbered order: `11`, `12` and `13` edit `ci.yaml` (different
jobs, but `12`'s hunk offsets assume `11` has landed), `14` edits `release.yaml` and
`.agents/skills/release/SKILL.md`.

One thing `11` cannot do on its own: the pinned baseline `d266d8e` is a commit in
the fork `legacy/README.md` names, not in the public repository, so the step emits
a workflow warning and scans upstream `master` either way. Publishing that fork, or
naming a public commit in `AILOXONE_REFERENCE_COMMIT`, is the owner's one-time
action; nothing else in these four patches needs a setting.

```bash
git apply --check docs/provenance/owner-patches/11-ci-provenance-corpus.patch  # and 12, 13, 14
git apply docs/provenance/owner-patches/11-ci-provenance-corpus.patch \
          docs/provenance/owner-patches/12-ci-gitleaks-history.patch \
          docs/provenance/owner-patches/13-ci-sdist-contents.patch \
          docs/provenance/owner-patches/14-release-gates.patch
actionlint .github/workflows/*.yaml  # release binary: github.com/rhysd/actionlint/releases
uv build && uv run python scripts/check_package_contents.py dist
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

Run against the guards as `main` has them, the same scripts FAIL — 53 clean-room
rows and 47 protected-file rows. That is the point: it is the non-vacuity proof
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
- The integration repository (`ha-loxone-miniserver`) needs `05`, `06` and `08`
  too; its guard scripts stay byte-identical to these, but `07`'s `src`/`dist`/
  `.wt/main` entries name *this* library's checkout, so that file gets its own copy
  of those four lines there.
