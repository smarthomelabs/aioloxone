# WP-F.5: CI that actually scans, and a release that ships only the library

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/F.5-ci-release-packaging` off `main` |
| Depends on | WP-F.1 merged (uses `run_gate.sh --blocking` semantics and `PROVENANCE_ALLOW_MISSING_REFS`) |
| Runs in parallel with | WP-F.3, WP-F.4, R.3 lanes (owns `pyproject.toml` `[tool.hatch.build.*]` only, plus owner patches) |
| Size | S–M (≈ 1 day) |
| Merge before R.3 | **no**. Must be merged and applied before R.4 flips the gate to blocking, and before any release |
| Protected files | `.github/workflows/ci.yaml`, `.github/workflows/release.yaml`, `.pre-commit-config.yaml`: deliver `docs/provenance/owner-patches/11-ci-provenance-corpus.patch`, `12-ci-gitleaks-history.patch`, `13-ci-sdist-contents.patch`, `14-release-gates.patch` |

```
R=~/github/aioloxone
git -C $R worktree add $R/.wt/F.5 -b wp/F.5-ci-release-packaging main
cd $R/.wt/F.5          # start your agent host here
```

Read first: `AGENTS.md`; WP-R §1 goal 4, §4 R.4/R.6; `.github/workflows/ci.yaml`, `release.yaml`;
`.pre-commit-config.yaml`; `.gitleaks.toml`; `pyproject.toml`; `scripts/provenance/run_gate.sh`
(after WP-F.1); `docs/provenance/owner-patches/README.md`.

## Goal

WP-R goal 4 ("a repeatable gate proves it in CI") holds on a runner; the secret scan really scans
the history; the sdist and the release contain only what a library user needs, and a release
cannot skip the checks CI runs.

## Findings

- **L-7 (CI side).** The `provenance` job (`ci.yaml:139-158`) has no reference corpus on a
  runner: the reference checkout is absent and only `legacy/` (a different package) is scanned;
  after R.4 nothing is scanned. Proof (local): a docstring- and comment-stripped copy of
  `src/aioloxone/structure/index.py` → `run_gate.sh --blocking` exit 1 with the reference,
  exit 0 without it.
- **L-15.** `ci.yaml:119-132` "gitleaks (history)" runs `prek run gitleaks --all-files`; the hook
  entry is `gitleaks git --pre-commit --redact --staged --verbose`. On a clean checkout:
  `0 commits scanned … scanned ~0 bytes … no leaks found`, while `gitleaks dir` on the same tree
  with a probe file finds the probe (`leaks found: 1`).
- **L-16.** `pyproject.toml:64-66` excludes only `/legacy` from the sdist. `uv build` →
  `aioloxone-0.0.1.tar.gz` with 444 files: 169 under `docs/rework/` (prompts, night reports,
  research), `docs/provenance/owner-patches/*`, `.claude/settings.json`, `.gemini/settings.json`,
  `scripts/guard/*`, `.github/workflows/*`, `tests/provenance/golden/reference_impl.py`, and the
  structure fixture AUDIT.md classifies Ported. The wheel is clean (only `aioloxone/` +
  dist-info).
- **L-17.** `release.yaml` builds and publishes on a published release without tests, provenance,
  wheel/sdist content checks (those exist only in `ci.yaml`); third-party actions are pinned by
  tag (`pypa/gh-action-pypi-publish@v1.14.3`, `actions/*@v5`/`@v7`).

## Deliverables

1. `11-ci-provenance-corpus.patch` (ci.yaml): before the gate, fetch the public reference
   repository (URL and pinned commit as workflow `env`, the same values `run_gate.sh` defaults
   to) with `git clone --filter=blob:none --no-checkout` into `$RUNNER_TEMP`, fetch its current
   main branch too, and pass both via `PROVENANCE_REFS`; cache the fingerprint dir
   (`AILOXONE_PROVENANCE_CACHE`) with `actions/cache` keyed on the resolved commits. Nothing from
   the clone is uploaded or committed. Job stays report-only until R.4 (a commented
   `PROVENANCE_GATE: blocking` line for R.4 to uncomment) — but a missing corpus is already an
   error in CI (`PROVENANCE_ALLOW_MISSING_REFS` not set).
2. `12-ci-gitleaks-history.patch` (ci.yaml): replace the prek call with the pinned gitleaks
   release binary (version = the hook's `rev`, SHA-256 verified) running
   `gitleaks git --config .gitleaks.toml --redact --log-opts="--all"` and
   `gitleaks dir . --config .gitleaks.toml --redact`. Keep the prek hook for local commits.
3. **sdist contents** (`pyproject.toml`, not protected — edit directly): explicit
   `[tool.hatch.build.targets.sdist] include` = `src/`, `tests/` (excluding
   `tests/provenance/golden/`), `schema/`, `docs/contract.md`, `docs/spec/`, `README.md`,
   `LICENSE`, `NOTICE`, `CHANGELOG.md`, `pyproject.toml`, `conftest.py`. Decide whether tests
   belong in the sdist at all (state the choice; downstream packagers usually want them).
   `13-ci-sdist-contents.patch` (ci.yaml `build` job): list sdist and wheel, fail on any path
   under `docs/rework`, `docs/provenance`, `.claude`, `.gemini`, `.opencode`, `.github`,
   `scripts/guard`, `legacy`, `tests/provenance/golden`, and on any file whose name the citation
   lint flags as a path hit.
4. `14-release-gates.patch` (release.yaml): the `build` job calls the CI jobs (make `ci.yaml`
   `workflow_call`-able, or duplicate test + provenance + content checks) and `publish` needs
   them; all third-party actions pinned by full commit SHA with the tag in a comment.
5. `docs/provenance/owner-patches/README.md`: rows 11–14 (append; keep the other packages' rows).
6. `CHANGELOG.md` `## Unreleased`: one line on the sdist contents change.

## Tests

- `tests/test_package.py` gains a test that builds the sdist (`uv build --sdist` in `tmp_path`,
  marked `slow`) and asserts the forbidden prefixes are absent — non-vacuity: drop the `include`
  list, see it fail.
- For each workflow patch: apply it in a scratch clone and run the changed steps locally where
  possible (`act` is not required): the gitleaks commands on the repository (expect 0 leaks, and
  1 leak on a probe file you create and delete), the sdist listing script, `run_gate.sh` with the
  `PROVENANCE_REFS` value the workflow builds (pointing at a local clone you make of the public
  repository — do not read its files, only pass the path). Paste outputs.
- `actionlint` (via `uvx` or the release binary) on the patched workflows.

## Out of scope

Flipping the gate to blocking (R.4); guards (WP-F.2); provenance script logic (WP-F.1); the
integration repository's CI.

## Rules

- Do not read reference sources; the clone exists only so the scan can fingerprint it.
- No live Miniserver or Home Assistant; no `mcp__loxone__*` tool. No tokens or secrets in
  workflows (trusted publishing stays as is).
- Never push, tag or publish; do not create GitHub environments or settings. No AI attribution
  trailers, no `Signed-off-by` added by you.
- Workflow files only as owner patches (`-U1`, `git apply --check` clean on `main`, in order 11–14).

## Verification

```
uv run ruff check . && uv run ruff format --check .
uv run mypy && uv run pytest && uv run python scripts/check_coverage.py
uv run prek run --all-files
uv build && tar tzf dist/aioloxone-*.tar.gz | grep -E '^[^/]+/(docs/rework|docs/provenance|\.claude|scripts/guard|legacy)' ; echo "expect no output"
for p in docs/provenance/owner-patches/1{1,2,3,4}-*.patch; do git apply --check "$p" || echo "FAIL $p"; done
```

## Report

`docs/rework/reports/WP-F.5.md`: before/after sdist listing counts; the gitleaks history scan
result (commits and bytes scanned); the provenance job's run with a corpus (local reproduction);
the patch list, apply order, and the owner's one-time settings (none expected beyond applying).
