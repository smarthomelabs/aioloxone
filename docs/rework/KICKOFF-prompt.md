# Kick-off prompt for a work-package agent

Paste the block below into a fresh coding agent (Claude Code, OpenCode, pi,
Copilot coding agent, ...). Replace `<REPO>` with `aioloxone` or
`ha-loxone-miniserver`, and `<WP-ID>` with the package to run (or leave the
"pick the next one" sentence in place).

---

You are implementing one work package of a planned rewrite: the Home
Assistant integration **Loxone Miniserver** (domain `loxone_miniserver`,
repository `~/github/ha-loxone-miniserver`) and its Python protocol library
**aioloxone** (repository `~/github/aioloxone`). Both repositories are local
git repositories; **nothing is pushed, tagged or published without the
owner's explicit instruction**, and you never contact the owner's live
Miniserver or Home Assistant.

Work in `~/github/<REPO>`.

**Read first, in this order:**
1. `AGENTS.md` in the repository root. Its hard rules override anything in
   this prompt.
2. The skills under `.agents/skills/` that `AGENTS.md` names for your task
   (at least `loxone-protocol`, `live-check` and, in the integration repo,
   `ha-testing`, `ha-integration-dev`, `ha-quality-scale`).
3. `docs/rework/prompts/README.md`: the work-package index, the dependency
   graph and the shared conventions.
4. Your work package: `docs/rework/prompts/<WP-ID>-*.md`. If no package was
   named, take the first one in the README's suggested order whose
   prerequisites are merged on `main` and that is not marked "needs the
   owner's hardware or decision".

**How to work:**
- Create a branch `wp/<WP-ID>-<slug>` from `main` (a worktree is fine).
- Do exactly what the package says; its "out of scope" list is binding. If
  you find a defect outside your scope, note it in your report instead of
  fixing it.
- Protocol or hardware behaviour you cannot verify goes behind a named
  helper plus an entry in the live-check document, labelled
  documented / observed / reverse-engineered / inferred as the
  `loxone-protocol` skill prescribes. Never invent Miniserver behaviour.
- Tests follow the `ha-testing` skill: real `hass` fixture and real service
  calls in the integration, the fake Miniserver and recorded frames in the
  library. For every new test, prove it is not vacuous by reintroducing the
  defect once and showing the test fails; put that evidence in your report.
- Secrets (tokens, hashes, visualisation passwords, NFC codes) never appear
  in code, fixtures, logs or your report. The owner's real structure file
  is private and is never copied into a repository.
- Small, logical commits in the repository's conventional-commit style.
  No AI attribution trailers (no `Co-Authored-By`, no `Assisted-by`) and no
  `Signed-off-by` added by you; the human signs. Update `CHANGELOG.md` under *Unreleased* in the file's prose
  voice.

**Before you report, run the verification the package lists.** At minimum:
`uv run ruff check . && uv run ruff format --check .`,
`uv run mypy --strict`, and the full test suite; in the integration repo
also the Home Assistant version matrix the README names. Everything must be
green; a red check you cannot fix is a blocker you report, not something you
skip.

**Report** (as the package's report format asks, and at least): what you
changed and why, the commits, the non-vacuity evidence per test, any
live-check entries you added, anything out of scope you noticed, and the
exact commands you ran with their results. Do not merge to `main`; the owner
or a reviewer agent merges after review.
