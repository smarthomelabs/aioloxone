# Owner patches from WP-R R.1

Five patch files, none applied. Every file they touch is protected — guard
scripts, agent configuration, `AGENTS.md`, `.pre-commit-config.yaml`,
`.github/workflows/` — so R.1 proposes and the owner applies. Each patch applies
to `main` with `git apply --check` clean, was generated against the R.1 base, and
carries its own reason at the top.

```bash
git apply --check docs/provenance/owner-patches/<name>.patch   # would it apply
git apply docs/provenance/owner-patches/<name>.patch           # apply
```

| patch | what it does | when | permanent? |
|---|---|---|---|
| `01-guard-push-policy.patch` | catches `/usr/bin/git push`, `command git push`, `env git push`, `\git push`; documents the one-push exception WP-R §7.2 recommends | now, both repositories | yes |
| `02a-guard-clean-room-reads.patch` | the WP-R §3 read block in both guard scripts, behind `AIOLXONE_CLEAN_ROOM=1` | now | yes, inert unless the switch is set |
| `02b-agent-config-clean-room-denies.patch` | the same denies *unconditionally* in `.claude/settings.json` and `opencode.json` | only for the R.3 window, revert in R.4 | no |
| `03-agents-rule-4-no-logging.patch` | rule 4 reworded for night-report N5: `protocol/` returns diagnostics, the transport logs | now, then run `scripts/sync-agent-files.py` | yes |
| `04-prek-ci-provenance-job.patch` | the provenance gate as a prek hook and a CI job, both report-only | now | yes; R.4 flips it to blocking |

These files go through the repository's own hooks, which is a detail worth
knowing before you apply them: `trailing-whitespace` strips the single leading
space of a blank context line, and `02a`/`04` therefore use one line of context
(`diff -U1`) so a hunk is not truncated by it. The committed form is the
hook-clean form, and every patch was re-checked with `git apply --check` in that
form, plus applied in sequence (`01` then `02a`, same file) to a clean worktree:
both land and the result contains the push rule and the clean-room block.

`01` and `02a` touch the same file, so apply them in that order (both were
checked together). `02b` is the heavy variant of `02a`: use `02a` unless R.3 runs
in a repository where the environment variable can be trusted to be set. Its
cost is real — in that window a reviewer subagent loses `git show`, and the R.2
spec team cannot work in the same checkout.

## Verify after applying

```bash
bash docs/provenance/owner-patches/guard-push-cases.sh
bash docs/provenance/owner-patches/guard-clean-room-cases.sh
uv run python scripts/sync-agent-files.py --check     # after 03
uv run prek run --all-files
```

`guard-push-cases.sh` was run against the patched guard: 19 of 19 cases behave.
Run against the guard as it is today it reports three failures — `/usr/bin/git
push origin main`, `/opt/homebrew/bin/git push` and `\git push` are allowed —
which is the gap WP-R §7.2 records, and the reason the patch exists.

`guard-clean-room-cases.sh` was run against the patched guards: 18 of 18 cases
behave, including the three cases that must stay allowed with the switch **off**
(the spec team reads the reference on purpose).

Both scripts take `--guard`/`--guard-dir` so they can be run against a patched
copy before anything in the repository changes:

```bash
tmp=$(mktemp -d) && cp scripts/guard/*.sh "$tmp"/ && git apply --directory=. \
    docs/provenance/owner-patches/01-guard-push-policy.patch
bash docs/provenance/owner-patches/guard-push-cases.sh
```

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
