# Contributing

<!-- Staged section only. Setup, tests, DCO and the live-check process for humans
     are added around it when the repository is created. -->

## Day one

```bash
git clone https://github.com/<org>/aioloxone   # <org>: decision D3, see README
cd aioloxone
uv sync                       # installs the project and the dev tools from uv.lock
uv run prek install           # once per clone: the gates run on every commit
uv run pytest                 # full suite, per-module coverage floor
uv run prek run --all-files   # everything CI's lint job runs
```

Python 3.13 or newer (the floor is 3.13; see
`docs/decisions/A.1-dependency-set.md`).

## Working with AI assistants

AI coding assistants are welcome here. Most of this project was written with
one. These rules apply to every contribution, whichever tool you use. They
follow the [Open Home Foundation AI policy](AI_POLICY.md) and add rules of our
own for working with real hardware.

### You are accountable for every line

- Read and understand everything you submit, and be ready to explain it in
  review in your own words. If a reviewer asks why a line is there, "the
  assistant wrote it" is not an answer.
- Sign the [Developer Certificate of Origin](https://developercertificate.org/)
  yourself: `git commit -s`. The DCO check blocks commits without
  `Signed-off-by:`. An assistant must never add that line for you.
- Answer maintainers' questions yourself. AI may polish your grammar or
  translate your words, but the substance must be yours.

### Disclose the help

Say in the pull-request description which assistant helped and with what
(for example "tests drafted with OpenCode/Qwen, reviewed and rewritten by me").
Commit messages carry **no** AI attribution trailers: no `Co-Authored-By:`,
no `Assisted-by:`. The only trailer is your own `Signed-off-by:`. The
`protected-files` hook and the agents' guards refuse commits that add such
trailers.

If you quote AI output in an issue or review comment, put it in a quote block,
say where it came from, and add your own comment on why it matters.

### No autonomous agents

- A human opens every issue and pull request, writes or reviews every comment,
  and sends it. No agent posts on its own, and that includes scheduled
  (cron) agent runs and Copilot replying to review threads.
- The Copilot cloud agent may open **draft** pull requests in this repository
  only when a maintainer assigned the task.
- No agent ever contacts an upstream project: Home Assistant core,
  home-assistant-libs, JoDehli/PyLoxone or Loxone. Upstream work is done by a
  person, under that project's own rules.

### Evidence from real devices

The Loxone documentation is incomplete. Several behaviours the old code relied
on turned out to be wrong when tested on a real Miniserver, and the tests had
encoded the same wrong belief. So:

- A change that adds or changes a protocol command, a state mapping or a
  hardware semantic needs evidence. Accepted evidence is a redacted capture
  under `tests/fixtures/recorded/`, a structure-file excerpt, or a settled
  entry in `LIVE-CHECKS.md` with date, firmware and Miniserver generation. A
  page reference in Loxone's v17 documents also counts.
- "The Miniserver answered `Code 200`" is not evidence. An unknown command
  answers the same way. Show the state read back afterwards.
- If you cannot test on hardware, put the behaviour behind a named helper and
  add a `LIVE-CHECKS.md` entry describing the check. Someone with the hardware
  can then settle it.
- Redact before you commit or post anything: passwords, tokens, hashes,
  visualisation passwords, NFC codes and tags, serial numbers, MAC and IP
  addresses, cloud URLs, and personal names in project, room or user names.
- Never point an assistant at a Miniserver or Home Assistant you care about
  with write access. Use the fake Miniserver from `aioloxone.testing`, or a dev
  Home Assistant.

### Small, reviewable pull requests

- One topic per pull request. Each one says what changed, why, what evidence
  backs it, and how you proved the new tests fail without the fix (reintroduce
  the defect, watch the test fail).
- Run `uv run prek run --all-files` and `uv run pytest` before you push. CI and
  branch protection enforce the same checks.
- We close generated churn without review: mass reformatting, speculative
  refactors, rewording that changes nothing, "improvements" nobody asked for,
  and dependency additions that were not agreed first.

### Setting up your assistant

- The project rules for every tool live in `AGENTS.md`. `CLAUDE.md` only
  imports it, and `.github/copilot-instructions.md` is generated from it with
  `uv run python scripts/sync-agent-files.py`. Edit `AGENTS.md` only.
- Skills live in `.agents/skills/`. `.claude/skills` is a symlink to that
  folder. On Windows, enable Developer Mode and run
  `git config core.symlinks true` before cloning.
- Run `uv run prek install` once per clone. The agent hooks in `.claude/`,
  `.github/hooks/` and `.opencode/` add to it but do not replace it.
- Keep personal notes in your user-level configuration, for example
  `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md` or `~/.pi/agent/AGENTS.md`. Do
  not create `CLAUDE.local.md`, `AGENTS.override.md` or `.hermes.md` in the
  repository: they hide `AGENTS.md` from some tools, and `.gitignore` excludes
  them.
- Hermes reads `.agents/skills/` only after `hermes skills trust`. Pi, Hermes
  and Codex run without our agent hooks, so prek and CI are what protect your
  pull request.
- Do not run `/init` or a similar command that writes a fresh `CLAUDE.md` or
  `AGENTS.md`. If one ran by accident, move anything useful into `AGENTS.md`
  and run the sync script again.
