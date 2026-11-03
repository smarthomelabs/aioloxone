# WP-F.5 — CI that scans, release that ships only the library

| | |
|---|---|
| Branch | `wp/F.5-ci-release-packaging` (base `main` = `d31f318`; branched at `a85e084` and **rebased** onto `main` when WP-F.2 and WP-F.11 landed — see §9) |
| Depends on | WP-F.1 — satisfied: `scripts/provenance/run_gate.sh`, `similarity.py --cache-dir`/`$AILOXONE_PROVENANCE_CACHE` and `citations.py` are on `main` |
| Findings addressed | L-7 (CI side: the provenance job had no corpus), L-15 (the `secrets` job never read a commit), L-16 (the sdist was the repository), L-17 (release published untested, actions on tags) |
| Protected files | `.github/workflows/ci.yaml`, `.github/workflows/release.yaml`, `.agents/skills/release/SKILL.md` are **untouched on this branch**; they change only as owner patches `11`–`14`. `.gitleaks.toml`, `pyproject.toml`, `scripts/`, `tests/`, `CHANGELOG.md` and `docs/provenance/owner-patches/README.md` carry the rest |
| Not done (out of scope) | flipping the gate to blocking (R.4), guards (F.2), provenance script logic (F.1), the integration repository's CI |

## Commits

| commit | what it does |
|---|---|
| `311c1e6` `provenance: run the gate scans in a clean git and uv context` | `run_gate.sh` calls `uv run --no-sync` (a re-sync inside a hook can rewrite the protected `uv.lock`), and `tests/provenance/git_env.py` drops every enclosing-repository pointer before a fixture runs `git` — see the proof in §3 and how it relates to `conftest.py` in §9 |
| `1da6fb5` `packaging: ship a library in the source archive, not the repository` | `[tool.hatch.build.targets.sdist]` include/exclude list, `scripts/check_package_contents.py`, `tests/test_package.py`, CHANGELOG line |
| `4c5f909` `gitleaks: name the synthetic values the history audit flags` | five precise `[[allowlists]]` entries in `.gitleaks.toml` + `tests/test_gitleaks_allowlist.py`, which pins config ↔ fixtures so neither side drifts alone |
| `88ff36a` `ci: deliver the scan and packaging gates as owner patches 11-14` | the four patch files |
| `fa57ba3` `docs: index patches 11-14 in the owner-patch README` | README rows + the corrections to measured counts |
| `cd18ff9` `docs: report WP-F.5` | this report |
| `75b571b` `docs: the final scan numbers on the branch tip` | the final gitleaks numbers in §8 |
| *(this commit)* `docs: rebase the report onto main d31f318 and split the git-context fix` | §9, the README `02b` correction in §5, the `git_env.py` docstring, and the post-rebase numbers |

Main moved under this branch while it was being written; §9 records the rebase, the
two overlapping changes it found, and one correction to `README` state.

## 1. Packaging: the sdist before and after (L-16)

Built with `uv build` on `main` (`a85e084`) and on this branch; the review measured
444 files at `44b9a80`, the tree has grown since.

| | sdist files | wheel files | repository-process paths | gate exit |
|---|---|---|---|---|
| before | **523** | 50 | **273** flagged by the gate (296 by prefix) | 1 |
| after | **185** | 50 (unchanged) | 0, plus one named exception | 0 |

What the old archive carried, counted by prefix:

| prefix | files | prefix | files |
|---|---|---|---|
| `docs/rework/` (prompts, night reports, this queue) | 198 | `.claude/` | 4 |
| `docs/provenance/` (audit, contract gate, **the owner patches**) | 54 | `tests/provenance/golden/` (synthetic reference corpus) | 3 |
| `.agents/` | 18 | `tests/meta/` | 2 |
| `scripts/guard/` | 7 | `AGENTS.md`, `CLAUDE.md`, `.gemini/`, `.opencode/`, `fork-synthetic.json` | 1 each |
| `.github/` (workflows, copilot instructions, hooks) | 5 | | |

The new include list ships `src/`, the licences, `README.md`/`CHANGELOG.md`,
`schema/`, `conftest.py`, `docs/contract.md`, `docs/spec/` and `tests/` — a
distribution packager can build *and test* from the sdist. It excludes the part of
the suite that tests this repository rather than the library and would fail open
for a packager because the files it reads are not shipped: `tests/provenance/`
(needs the golden corpus, which must never ship), `tests/meta/`,
`tests/test_check_coverage.py`. `legacy/` is unreachable: nothing outside the list
is included.

One exception is coded and named: `ALLOWED_UNTIL_R3 =
{"tests/fixtures/structure/fork-synthetic.json"}` (`AUDIT.md: Ported`, deleted by
the RUN-R.3 wave-0 fixtures lane). `tests/test_package.py` asserts the exception
set is exactly that one path, so the test dies with the fixture instead of
outliving it.

**Non-vacuity** — two directions, both run here:

- `scripts/check_package_contents.py <pre-patch dist>` → exit **1**, 40 offenders
  printed plus `… and 233 more`; on this branch's dist → exit **0** with the one
  exception line. Exit **2** when `dist/` holds no sdist or no wheel, so an empty
  listing cannot pass.
- `tests/test_package.py::test_built_artefacts_carry_no_repository_process_files`
  builds an sdist in `tmp_path` (marked `slow`). With the `include` list deleted
  from `pyproject.toml` it **fails**, naming `.claude/settings.json`,
  `.agents/agents/protocol-verifier.md`, `.gemini/settings.json`,
  `.github/copilot-instructions.md`, `scripts/guard/guard_paths.sh`, 535 files.
  `Non-vacuous: removing the sdist include list fails
  tests/test_package.py::test_built_artefacts_carry_no_repository_process_files.`

## 2. gitleaks: the job named `secrets` had never read a commit (L-15)

The CI step was `prek run gitleaks --all-files`, i.e. the hook entry
`gitleaks git --pre-commit --redact --staged --verbose`. Measured on a clean
checkout of `main`, which is what a runner has:

```
INF 0 commits scanned.
INF scanned ~0 bytes (0) in 105ms
INF no leaks found            exit 0
```

The first honest run (`gitleaks git … --log-opts="--all"`, pinned 8.28.0) read
**400 commits / 6.93 MB and reported 15 findings**; `gitleaks dir .` reported 14.
Every one is a synthetic test value, and `.gitleaks.toml` now allowlists each
*shape*, not each directory:

| entry | covers |
|---|---|
| redaction placeholders | `<redacted…>`, `**REDACTED**` in fixtures and docs |
| named synthetic key material (`regexTarget = "line"`) | `FAKE_*` / `OLD_TOK` constants, and the crypto tests' `"key": <32 hex>, "salt"` pair |
| synthetic NFC codes | the hex-with-dashes `lastcode`/`lasttag` shape the structure fixtures use, and the `xx0` placeholder — a digit-shaped code still reports |
| prose the generic heuristic misreads | two named files that discuss an AES key and IV in sentences |
| one commit | `b3796a2…`, a 22-char synthetic JWT-shaped value in a commit that no longer holds it |

`tests/fixtures/recorded/**` and `src/` are deliberately **not** allowlisted. The
block uses `[[allowlists]]`, not `[allowlist]`: gitleaks 8.28 rejects a config that
mixes the two, and `[extend] useDefault = true` is kept so the default rules still
run.

After the allowlists, on a clone of this branch:

```
gitleaks git --config .gitleaks.toml --redact --log-opts="--all"
  INF 415 commits scanned.
  INF scanned ~7083843 bytes (7.08 MB) in 286ms
  INF no leaks found                      report: 0 findings
gitleaks dir . --config .gitleaks.toml --redact
  INF scanned ~5835343 bytes (5.84 MB)    report: 0 findings
```

**Non-vacuity (probe).** Three synthetic values were planted in a throw-away clone:
a digit-shaped `lastcode`, a JWT-shaped `"token"`, and the same `lastcode` behind a
`FAKE_NFC` name. `gitleaks dir .` reported **3 findings**
(`loxone-nfc-credential`, `loxone-jwt-token-field`, `jwt`), and the committed
probes were reported by the history command too (**3 findings**, 416 commits). After
deleting them the work-tree scan is clean (**0 findings**); the history scan still
reports them, because the commits exist in that clone — which is exactly why the
one historical value is allowlisted by commit id rather than by pattern. The probe
behind `FAKE_NFC` was *not* reported: the `FAKE_*` entry is `regexTarget = "line"`,
so any secret on a line that names a `FAKE_*` constant is suppressed. That is the
deal this repository makes (AGENTS.md rule 2 names the convention), and the cost is
now visible: `tests/test_gitleaks_allowlist.py::test_a_digit_shaped_nfc_code_is_not_allowlisted`
fails if anyone widens that regex further.

**Non-vacuity (config ↔ fixtures pin).** Delete the hex-with-dashes entry →
`test_synthetic_nfc_values_stay_allowlisted` **fails**. Widen the `FAKE_*` line
regex to `.*` → `test_a_digit_shaped_nfc_code_is_not_allowlisted` **and**
`test_an_unmarked_key_is_not_allowlisted` **fail**.

Patch `12` also greps `[1-9][0-9]* commits scanned` out of the log, so a scan that
read nothing is a red run rather than a green one.

## 3. The provenance job with a corpus, reproduced locally (L-7)

The clone (not read, only fingerprinted): `git clone --filter=blob:none
--no-checkout https://github.com/JoDehli/PyLoxone.git` → 794 commits reachable,
`origin/master` = `026e8b931fc1de0412f7c8bcc0daa615d1fa91fb`.

The ref spec and env exactly as patch `11` builds them:

```bash
refs="reference-current=$repo@026e8b931fc1de0412f7c8bcc0daa615d1fa91fb:custom_components/loxone"
PROVENANCE_REFS="$refs" PROVENANCE_JSON_DIR=… PROVENANCE_CACHE_DIR=… \
AILOXONE_PROVENANCE_CACHE=… PROVENANCE_GATE=report-only \
  uv run --no-sync scripts/provenance/run_gate.sh
```

Result (cold cache, 4 s):

| | |
|---|---|
| corpus | 43 files, 11 126 fingerprints |
| aioloxone files scanned | 113 |
| similarity | **ran, flagged 12**: `controls/inputs.py`, `controls/lighting.py`, `controls/shading.py`, `protocol/commands.py`, `protocol/const.py`, `structure/locks.py`, `structure/units.py`, `testing/encoding.py`, `testing/server.py`, `testing/structures.py`, `tests/protocol/test_ll.py`, `tests/structure/test_units.py` |
| citations | **ran, flagged 902** hits over 67 files |
| exit | 0, report-only (`PROVENANCE_GATE` stays commented in the workflow for R.4) |
| cache | 2 fingerprint files written under `$AILOXONE_PROVENANCE_CACHE` |

Against what CI does today, with no `PROVENANCE_REFS` at all, the corpus is
`legacy/` — **a different package, 95 files** — and the job still goes green
(similarity flagged 20 there, 12 with the real corpus). That is L-7: a run that
judged the wrong thing looked like a pass, and once R.4 deletes `legacy/` there
would be no corpus at all.

Two behaviours of the gate drive the shape of patch `11`, both measured:

- `PROVENANCE_GATE=blocking` with a configured-but-unreadable ref → exit **1**
  (`blocking mode refuses to run with a configured reference missing`), unless
  `PROVENANCE_ALLOW_MISSING_REFS=1` says otherwise. The patch never sets that
  variable.
- `PROVENANCE_GATE=report-only` with the same unreadable ref → exit **0**. So
  report-only mode cannot be the thing that decides whether there was a corpus:
  patch `11` adds a `Corpus resolved` step that fails the job when
  `PROVENANCE_REFS` is empty. Verified: with the variable empty the step prints the
  `::error::` and exits 1; with the value above it logs the refs to the step
  summary.

**The one thing the fetch cannot do.** `AILOXONE_REFERENCE_COMMIT: d266d8e` is a
commit in the fork `legacy/README.md` names, which is not the public repository:
`git rev-parse --verify d266d8e^{commit}` fails in the blobless clone (measured —
`pinned=unreachable`). The step says so with a `::warning::` and scans upstream
`master` either way. **Owner's one-time action:** publish that fork, or name a
public commit in `AILOXONE_REFERENCE_COMMIT`. Nothing else in these patches needs a
setting; no GitHub environment or permission is required (trusted publishing is
untouched).

**Non-vacuity (clean git context, commit `0122fa5`).** With `GIT_DIR`,
`GIT_WORK_TREE` and `GIT_INDEX_FILE` pointed at the real repository — what a git
hook exports — the provenance suite is **129 passed**. With `git_env.isolated_env()`
reduced to `dict(os.environ)` in a throw-away clone it is **3 failed, 23 errors**,
and the fixture's `git add -A` stages into the index it was handed. That was the
original defect: a plain `git commit` died in the pytest hook with the developer's
index rewritten to two synthetic files.

## 4. Patches 11–14: apply order and what each step was proven with

| patch | files | applies alone on `main` | proven by |
|---|---|---|---|
| `11-ci-provenance-corpus.patch` | `ci.yaml` | `git apply --check` clean | the step body was run verbatim with the blobless clone as `AILOXONE_REFERENCE_URL`: `GITHUB_OUTPUT` got `current=026e8b9…` and `pinned=unreachable`, the `::warning::` fired, `GITHUB_ENV` got `PROVENANCE_REFS=reference-current=<repo>@<sha>:custom_components/loxone`; `actions/cache` key is `provenance-fingerprints-<pinned>-<current>`; the gate run in §3 is that env |
| `12-ci-gitleaks-history.patch` | `ci.yaml` | clean | the pinned `GITLEAKS_SHA256` equals the published `gitleaks_8.28.0_linux_x64.tar.gz` digest in that release's `checksums.txt` (fetched and compared) and the asset name the step builds is in that manifest; the verify-and-extract logic was run against this host's asset — published digest `OK`, one hex char flipped → `FAILED` exit 1, so `set -e` aborts the job; both scan commands run over this repository (0 leaks) and on a probe (3 leaks); the `commits scanned` grep fails on the 0-commit case |
| `13-ci-sdist-contents.patch` | `ci.yaml` | clean | `python3 scripts/check_package_contents.py dist` on both artefacts: exit 1 before, exit 0 after, exit 2 on an empty `dist/` |
| `14-release-gates.patch` | `release.yaml`, `.agents/skills/release/SKILL.md` | clean | tag/artefact match step: passes for `v0.0.1` against the built names, fails for `v9.9.9` listing what `dist/` holds; the corpus-resolved guard fires when `PROVENANCE_REFS` is empty; content gate re-run on the downloaded artefacts |

- Each applies **alone** on a clean clone of `main` with `git apply --check`, with
  `git apply`, and with `patch -p1` — measured on `a85e084` (the base when the
  patches were generated) **and re-measured on `d31f318`** (current `main`) after the
  rebase in §9.
- The set applies in one command and in order `11` → `12` → `13` → `14`: **3 files
  changed, 193 insertions, 12 deletions**, and the result is byte-identical to the
  intended edits.
- `actionlint` 1.7.7 on the patched pair: **exit 0** (pristine `main`: 0). It takes
  files, not a directory: `actionlint .github/workflows/*.yaml`.
- `-U1` hunks with **no blank context line**: `trailing-whitespace` strips the
  single leading space of a blank context line and `git apply` then refuses the
  file, so a blank line is written as a delete-and-re-add pair and each hunk carries
  the following base line as context. All four patches survive
  `prek run trailing-whitespace end-of-file-fixer` unchanged. (`-U0` is not an
  option: it needs `--unidiff-zero`, which is not what `git apply` users type.)
- `runner` context is not available in a job-level `env`, so patch `11` spells the
  cache path out twice rather than factoring it out.

## 5. README rows for patches 11–14, and one correction there

`docs/provenance/owner-patches/README.md` keeps the shape `main` gave it (one table
plus a "State, honestly" section) and gains rows `11`–`14` appended in number order
— the other packages' rows are untouched — a "Applying 11–14 (WP-F.5)" section with
the apply order, the one-time action and the verify commands, and a state note that
`09`, `10` and `11`–`14` are pending. The rows:

| patch | what it does | when | permanent? |
|---|---|---|---|
| `11-ci-provenance-corpus.patch` | WP-F.5 L-7: give the provenance job a corpus — clone the public reference repository `--filter=blob:none --no-checkout` into `runner.temp`, pass upstream `master` (and the pinned baseline, where it resolves) as `PROVENANCE_REFS`, cache the fingerprints under the resolved commits, fail the run when no corpus resolved | now, with the packaging change on the WP-F.5 branch | yes; R.4 uncomments `PROVENANCE_GATE` |
| `12-ci-gitleaks-history.patch` | WP-F.5 L-15: the `secrets` job runs the pinned gitleaks release binary (version and sha256 in job env) over `--all` history and over the work tree, and greps the `N commits scanned` line so a scan that read nothing fails; the prek hook stays as it is for local commits | now | yes |
| `13-ci-sdist-contents.patch` | WP-F.5 L-16: the `build` job runs `scripts/check_package_contents.py dist` instead of printing twenty names and passing | now, paired with the sdist packaging commit on that branch | yes |
| `14-release-gates.patch` | WP-F.5 L-17: `release.yaml` re-runs pytest, the coverage gate and the provenance gate on the tagged commit before `build`, re-checks artefact contents before `publish`, refuses a tag whose version does not match the artefact names, and pins every third-party action there by full commit SHA with the tag in a comment | now | yes; R.4 may replace the duplicated checks with a `workflow_call` ci.yaml — owner decision |

**Correction found while indexing (`02b`).** The "State, honestly" section on `main`
says `02b` "has never been applied", citing `external_directory: "deny"` in
`opencode.json`. Measured on `main`: `44b9a80` is titled *"chore: apply WP-R owner
patch 02b for the R.3 window"*; `.claude/settings.json` carries exactly the lines
that patch adds (`Read(./legacy/**)`, `Read(~/github/PyLoxone/**)`,
`Read(~/github/wt/**PyLoxone*)`, `Bash(git log -p:*)`, `Bash(git blame:*)`);
`opencode.json` carries its `"read": { … "deny" }` block; and
`git apply --check -R` on `02b` is clean. The cited `external_directory` value is
context in that patch, not a change — its own message says it "is already `deny`" —
and it is patch `07` that turns it into an allow-list. The README now records
`02b` as applied, with that evidence and the general rule: a landed patch fails
`git apply --check` forward too, so `-R` is how you tell the two apart. If the
owner meant "`02b` should be reverted before R.3", that is a different statement and
worth saying in its own line — see owner question 8.

## 6. CHANGELOG

One line under `### Changed` in `## Unreleased`: the source distribution is a
library again — 523 files down to 185, what the three excluded test modules are and
why, the wheel unchanged, and `scripts/check_package_contents.py` named as the thing
that keeps it from drifting back.

## 7. Owner questions

1. **Patch 14 duplicates ci.yaml's checks** (the prompt's allowed alternative) rather
   than making `ci.yaml` `workflow_call`-able, because that is a `ci.yaml` change
   beyond these four patches. Should R.4 convert `ci.yaml` to a reusable workflow and
   delete the copy in `release.yaml`?
2. **L-17 is only half-covered by these patches**: every third-party action in
   `release.yaml` is now SHA-pinned, but `ci.yaml` still has **15 tag-pinned
   `uses:`** (`actions/checkout@v7` ×7, `astral-sh/setup-uv@v7` ×6,
   `actions/upload-artifact@v5` ×2 — patch 12 removed two from the `secrets` job).
   They are not security-critical in a review-gated workflow, and pinning them is a
   `ci.yaml` change of its own; want it as patch 15?
3. **`d266d8e`**: publish the fork or name a public commit (see §3). Until then the
   provenance job warns and compares upstream `master` only.
4. **sdist scope**: `tests/` ships so packagers can run the suite, minus
   `tests/provenance/`, `tests/meta/` and `tests/test_check_coverage.py`. The prompt
   said "exclude the golden corpus"; this is that plus the two modules that would
   fail open without unshipped files. Confirm, or narrow to `src/` only.
5. **`fork-synthetic.json`** is the one allowed exception in the artefact gate, with
   a test that pins the exception set; it dies with the RUN-R.3 fixtures-lane
   deletion. If that lane keeps the file, the exception needs a ruling.
6. **Older patches**: `01`/`02a` are applied but no longer reversible cleanly (the
   push rule was rewritten by `163ec4a`), and `02b`/`03`/`04` are applied. Should the
   applied files be moved out of `docs/provenance/owner-patches/` so the index lists
   only pending work?
7. **Citation noise for R.4**: the two new test files each add one `fork` term hit
   (they name `tests/fixtures/structure/fork-synthetic.json`), so the citations scan
   reports 902 rather than 901. Harmless while report-only; when R.4 makes the gate
   blocking, either the fixture is renamed (R.3 fixtures lane) or those two lines
   are reworded.
8. **`02b` — applied or to be reverted?** `main`'s README says it was never applied;
   the evidence in §5 says it is applied (`44b9a80`, the entries are in both config
   files, reverse-apply clean). If the intent was "applied only for the R.3 window,
   revert in R.4", say so in the `when` column and the state note; if the intent was
   "never applied", the two config files need a revert patch, not a note.
9. **Two mechanisms for the same defect** (§9): `main` scrubs the inherited git
   plumbing in `conftest.py`; this branch adds the per-fixture `git_env.py` that also
   pins identity, config and `HOME`. Keep both, or fold the two extra variables and
   the identity pin into the conftest fixture and delete the module?

## 8. Verification

`uv run` without `--no-sync` re-syncs and **rewrites `uv.lock`, which is a protected
file** (reproduced: one changed line), so every command below ran with
`uv run --no-sync`. `uv.lock` is otherwise in sync and untouched on this branch.

| command | result |
|---|---|
| `uv run --no-sync ruff check .` | All checks passed! |
| `uv run --no-sync ruff format --check .` | 122 files already formatted |
| `uv run --no-sync mypy` | Success: no issues found in 121 source files |
| `uv run --no-sync pytest` | **1827 passed** on the rebased branch, coverage 99 % total (1825 before the rebase onto `d31f318`) |
| `uv run --no-sync python scripts/check_coverage.py` | OK — all 43 modules above 95.00 % |
| `uv run --no-sync prek run --all-files` | every hook Passed (incl. gitleaks, protected files, agent files, provenance gate, fast pytest) |
| `uv build` + `tar tzf … \| grep -E '^(docs/rework\|docs/provenance\|scripts/guard\|\.agents\|\.claude\|\.gemini\|\.github/workflows\|tests/provenance\|tests/meta\|AGENTS\.md\|…)'` | **no output**; 185 files, wheel 50 |
| `git apply --check` on `11`, `12`, `13`, `14` (each alone, then all four in sequence) | clean on `a85e084` and on `d31f318`; then 3 files / +193 / −12 |
| `actionlint .github/workflows/*.yaml` on the patched pair | exit 0 |
| gitleaks history + work-tree scans on the rebased tip | history **428 commits / 7.20 MB / no leaks**; work tree 6.17 MB / no leaks (the §2 figures are the same scans before the rebase) |
| `uv build` + `scripts/check_package_contents.py dist` after the rebase | exit 0: sdist 185 files, wheel 50, one named exception |

New tests: 19 (`tests/test_package.py` 8, `tests/test_gitleaks_allowlist.py` 8,
`tests/provenance/test_git_env.py` 3), plus the existing 129 provenance tests still
green under a poisoned git environment. Nothing was pushed, tagged or published; no
issue or PR was opened; no commit carries an AI attribution or `Signed-off-by`
trailer; no secret, hostname or real identifier is in code, logs, fixtures or this
report (the SHAs and URLs here are public release artefacts).

## 9. Merge surface: the rebase and two overlapping changes

The package started on `a85e084`. While it ran, `main` took WP-F.11
(`199e468`, LIVE-CHECKS clean-room rewrite), WP-F.2 (`16013c6`, guard enforcement
and owner patches `05`–`08`), their reviews and night logs, and two commits that
touch this package's subject matter:

- **`3354464` `tests: a suite run from the commit hook must not inherit the
  committing git`** — the same defect this branch's first commit fixes, solved
  globally: `conftest.py` pops `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`,
  `GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`, `GIT_COMMON_DIR` and
  `GIT_PREFIX` from `os.environ` at import. That is the better place for the root
  fix, and this branch does not touch `conftest.py`. What `git_env.py` still adds is
  per-fixture: `GIT_NAMESPACE` and `GIT_SPARSE_CHECKOUT` (which the conftest list
  leaves alone), and `git_identity()` — an explicit author,
  `GIT_CONFIG_GLOBAL`/`GIT_CONFIG_SYSTEM` at `_devnull` and `HOME` pointed at the
  scratch repository, so a scratch commit cannot pick up the developer's identity,
  aliases or global hooks. The module docstring now says exactly that instead of
  describing the old failure as if it were unfixed. Owner question 9 asks whether to
  fold the two halves together.
- **`d1337bd` `docs(provenance): README carries ten patches and the measured apply
  order`** — the file this package must also edit. Resolved by keeping `main`'s
  shape (one table, one state section) and appending `11`–`14`, so WP-F.2's rows and
  its measured `05`–`08` order are untouched; §5 records the `02b` correction that
  came out of the same reading.

Everything else merged around this branch cleanly: `CHANGELOG.md` auto-merged (both
`### Changed` entries stand), and `LIVE-CHECKS.md`, `tests/meta/`, the guard case
scripts and the reports are untouched here. Re-measured after the rebase: the four
patches still apply alone and in sequence on `d31f318`, `actionlint` is clean, the
full suite is 1827 passed, `prek run --all-files` is all-Passed, and the artefact
gate is still silent on the sdist listing.
