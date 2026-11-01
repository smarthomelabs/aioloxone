# Run WP-R.1: Provenance audit, gate tooling, prompt amendments

Repo `aioloxone` · owner-held (not in QUEUE.md) · depends on nothing · size M ·
started by the owner by hand. The A.5 owner gate stays closed until this run is
reviewed and merged.

Paste everything below the line into a fresh coding agent.

---

You are running phase **R.1** of WP-R, the clean-room rewrite of the Loxone
Miniserver rework. The library is **aioloxone** (`~/github/aioloxone`), the Home
Assistant integration is **ha-loxone-miniserver** (`~/github/ha-loxone-miniserver`).
Both have a private GitHub remote `origin`; you never push, tag or publish. You
never contact the owner's live Miniserver or Home Assistant, and never use any
`mcp__loxone__*` tool.

**Your role is the gate**, not an implementer: you may read the PyLoxone fork
(`~/github/PyLoxone`, commit `d266d8e`) and `legacy/` to build the reference
corpus and to classify files. You do **not** write or rewrite any code in
`src/aioloxone/`, and you do not write the behaviour specs (that is R.2).

**Work in your own worktree, never in the shared checkout:**

```bash
cd ~/github/aioloxone
git worktree add ~/github/wt/aioloxone-R.1 -b wp/R.1-provenance-gate main
cd ~/github/wt/aioloxone-R.1
```

**Read first, in this order:**
1. `AGENTS.md`. Its hard rules override this prompt. Rule 11: no AI
   attribution trailers of any kind and no `Signed-off-by` added by you.
2. `docs/rework/prompts/WP-R-clean-room-rewrite.md` — the whole package. Your
   scope is §4 "R.1"; §3 defines clean and tainted inputs; §5 is the
   improvement mandate the amended prompts must point at; §7.1 and §7.2 are
   the owner's decisions you carry.
3. `docs/rework/prompts/README.md` (§2 file ownership, §4 conventions, §5
   decisions) and the `review` skill under `.agents/skills/`.
4. `docs/rework/reports/NIGHT-aioloxone-2026-11-01.md` (what merged and how).

**Deliverables (all on your branch):**

1. `scripts/provenance/similarity.py` — winnowing (MOSS-style) scan.
   Tokenise with `tokenize`, drop comments, docstrings, NL/NEWLINE/INDENT/
   DEDENT; two passes: *exact* (tokens as written, k = 20) and *shape*
   (non-keyword names → `N`, strings → `S`, numbers → `#`, k = 30); window 8;
   per target file report the share of its fingerprints found in the
   reference corpus and the matched source lines. The reference corpus is
   built at run time from git refs given on the command line (`--ref
   fork=~/github/PyLoxone@d266d8e:custom_components/loxone`, `--ref
   legacy=<this repo>@<rev>:legacy`, later `--ref upstream=...`), cached under
   the user cache dir, **never committed**. Generic shapes (`__all__` lists,
   import blocks, dataclass boilerplate) are allow-listed by explicit
   fingerprint in `scripts/provenance/allowlist.toml`, each with a reason.
   Threshold: 0 % exact and ≤ 1 % shape per file after the allow-list.
   **Calibration:** run against `src/aioloxone` at commit `9d89ead` and
   reproduce WP-R §2.1's table within a few points (firmware.py ≈ 20 % exact,
   index.py ≈ 15 %); report your numbers next to the table's.
2. `scripts/provenance/citations.py` — fails on `fork`, `d266d8e`,
   `pyloxone`, `PyLoxone`, `JoDehli`, `pyloxone_api`, and fork file:line
   patterns (`helpers.py:`, `connection.py:`, `colorpickers.py:`, … — derive
   the list from the fork's file names) in `src/` and `tests/`. Docs may keep
   history; `docs/spec/` (R.2) may not.
3. Tests for both scripts: a golden pair under `tests/provenance/` — one
   snippet that is a renamed copy of a fork function must be flagged by the
   shape pass, one independently written snippet with the same behaviour must
   pass. Prove both directions (non-vacuity: break the detector once, show the
   test fails).
4. `docs/provenance/AUDIT.md` — every file in `src/`, `tests/`, `schema/`,
   `scripts/` on `main` classified **Ported** (its package prompt had a "Port
   from" section, or its docstrings say ported/fork, or a scan hit),
   **Exposed** (written in a run whose prompt listed fork inputs, no scan hit)
   or **Clean** (bootstrap, written from the allow-list only). Per file:
   class, the package that wrote it, scan numbers, citation hits. Per owner
   decision R-D1 both Ported and Exposed are rebuilt in R.3; say so at the top.
   Verify the corpus claim (every `tests/corpus/*/meta.json` is
   `source: synthetic` with a Loxone-document or observation source).
5. Prompt amendments, in this order:
   - `WP-A.6`, `A.7`, `A.13`, `A.14`, `A.15`, `A.16` (the packages behind the
     A.5 gate) and their `queue/RUN-*.md`: replace "Port from (fork at
     `d266d8e`)" with "Specification sources" (`docs/spec/<layer>.md` from R.2,
     the Loxone PDFs with page numbers, `docs/contract.md`, live checks,
     lxcommunicator as [X]), move any "differences from the fork" tables into
     behaviour wording, add the clean-room rules of WP-R §3 to "Rules", and
     reference WP-R §5 for the improvements of that layer. Remove fork paths
     from "Read first". Update the RUN files' stale "no remote" sentence.
   - The README's dependency notes: A.6 now also depends on R.2's
     `protocol.md`/`auth.md` specs being merged.
   - Do **not** touch the integration repo; R.5 does that.
6. The contract-gate list (`docs/provenance/contract-gate.md`): the WP-R §5.2
   items and N3 (corpus `{hash}` wildcard matching), each with the proposed
   additive change and its compatibility note. Proposals only; the owner
   decides.
7. Owner patches for protected files, as files under
   `docs/provenance/owner-patches/` (unified diffs, not applied):
   - both repos' `scripts/guard/guard_bash.sh`: catch `git` after `/`,
     `command git`, `env git`, `\git`; allow exactly `git push origin main`
     without `--force`/`-f`/`+refspec`, deny every other push (WP-R §7.2);
     include a test case list for each pattern;
   - `.claude/settings.json`, `opencode.json` and `scripts/guard/guard_paths.sh`
     clean-room deny rules for implementers (WP-R §3: `legacy/`,
     `~/github/PyLoxone/` except `docs/rework/research/`, `pyloxone_api`,
     `git show|log -p|blame` on those paths), as an opt-in profile R.3 runs
     enable;
   - AGENTS.md rule 4 wording for N5 (no logging in `protocol/`; diagnostics
     are returned and the transport logs them).
8. CI and prek: both scripts as a **report-only** job (it fails on today's
   code by design until R.3 is done); R.4 flips it to blocking.
9. `CHANGELOG.md` under `## Unreleased`, in the file's prose voice.

**Out of scope:** any change to `src/aioloxone/`, writing `docs/spec/`,
history rewriting, removing `legacy/`, NOTICE/README wording (R.4), the
integration repository (R.5), editing protected files (you write patches).

**Before reporting, run the full verification; everything must be green, or
you report the blocker instead of skipping it:**

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run python scripts/check_coverage.py
uv run prek run --all-files
uv run python scripts/provenance/similarity.py --ref fork=... --ref legacy=... src tests   # report-only, expected to flag
uv run python scripts/provenance/citations.py src tests                                    # report-only, expected to flag
```

**Report** (write it to `docs/rework/reports/WP-R.1.md`, commit it, and also
print it): the calibration table, the AUDIT.md summary (counts per class and
per package), every prompt changed, the owner patches and how to apply them,
the contract-gate list, non-vacuity evidence for the script tests, exact
commands with results, and what R.2 needs first. Do not merge to `main`; leave
`wp/R.1-provenance-gate` for review with `queue/REVIEW-template.md`.
