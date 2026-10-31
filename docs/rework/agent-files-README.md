# Agent files for `aioloxone` and `ha-loxone-miniserver` (staged)

These are the AI-coding rule files for the two new repositories:

- **`aioloxone`**: the Python protocol library on PyPI.
- **`ha-loxone-miniserver`**: the Home Assistant custom integration "Loxone
  Miniserver", domain `loxone_miniserver`.

Neither repository exists yet. Each subtree here is laid out exactly as it will
sit at its repository's root, so it can be copied over unchanged.

The layout follows [R9](../research/09-ai-coding-setup.md):

- `AGENTS.md` is the single source of the rules.
- Every other instruction file is generated from `AGENTS.md`, imports it in
  one line, or is a thin wrapper that names skills.
- The real enforcement is prek, CI, branch protection and the DCO check.

Written 2026-10-31.

## Open decision

> **DECISION PENDING: ruff `target-version`.** The files are written with R9's
> suggestion: **py313 in `aioloxone`, py314 in `ha-loxone-miniserver`.**
>
> - **py313 (the fork's reasoning, `ruff.toml`).** With a py314 target, ruff
>   0.15's formatter rewrites `except (A, B):` into the PEP 758 form
>   `except A, B:` on every run. That form is a `SyntaxError` below Python
>   3.14. It silently undid a fork fix once. A py313 target keeps the
>   parenthesised form and keeps a 3.13 floor possible. `aioloxone` wants that
>   floor, because CLIs and loxone-mcp use it.
> - **py314 (HA core style).** Home Assistant's floor is 3.14. Core's
>   `AGENTS.md` says "never flag `except A, B:`", so contributors who import
>   core's rules and tools expect it.
>
> Where the choice is written down:
>
> - `aioloxone/AGENTS.md` ("Commands"): py313 on purpose, never write the
>   unparenthesised form.
> - `ha-loxone-miniserver/AGENTS.md` ("Commands"): py314, do not flag or
>   rewrite the PEP 758 form.
> - `ha-integration-dev`: the same rule.
>
> Change those three places if the decision differs. The ruff setting itself
> goes in each repository's `pyproject.toml`, which is not staged here.

## Layout

```
agent-files/
  README.md                         this file (not copied)
  aioloxone/                        -> root of the aioloxone repository
  ha-loxone-miniserver/             -> root of the ha-loxone-miniserver repository
```

Both subtrees have the same skeleton. The table says what each file does and
which tools read it. "Both" means the file is byte-identical in both
repositories unless the table notes a difference.

| File | Repos | Purpose | Read by |
|---|---|---|---|
| `AGENTS.md` | both, different | Canonical rules (under 10 KB). Opens with at most 12 numbered hard rules, then purpose and architecture, repo map, commands, definition of done, commit and PR rules, AI policy, never-do list, pointers. Library: no Home Assistant imports, sans-I/O core, injected session, strict typing, recorded fixtures. Integration: quality-scale rules with rule ids, entity and flow patterns, translations, deprecation calendar, takeover contract | Codex, OpenCode, pi, Copilot (agent and chat), Cursor, Hermes, Zed and others natively; Claude Code via `CLAUDE.md` or natively; Gemini via `.gemini/settings.json` |
| `CLAUDE.md` | both | Exactly `@AGENTS.md`. A regular file, not a symlink, so Windows clones and Copilot (which also reads the root `CLAUDE.md`) see the import, not a bare path | Claude Code |
| `.github/copilot-instructions.md` | both, generated | A header line saying it is generated, a short Copilot review preamble, then `AGENTS.md` verbatim | Copilot code review and chat (code review does not read `AGENTS.md`) |
| `scripts/sync-agent-files.py` | both | Regenerates the Copilot file, rewrites every `CLAUDE.md` next to an `AGENTS.md`, and restores the `.claude/skills` symlink. `--check` writes nothing and exits 1 when something is stale. The meta test imports `render_copilot_instructions` and `find_problems` from it | prek, CI, humans |
| `.gemini/settings.json` | both | `{"context": {"fileName": ["AGENTS.md"]}}` | Gemini CLI |
| `opencode.json` | both, different prompts | Points `instructions` at `AGENTS.md`. Permissions: shell allowed except push, tag, hook bypass, sign-off, gh writes, publishing, ssh/nc/websocat (denied) and curl/wget/webfetch (ask). Loxone and Home Assistant MCP tools disabled. Agent entries `reviewer`, `test-writer`, `protocol-verifier` | OpenCode |
| `.opencode/plugins/guard.ts` | both | Runs `guard_bash.sh` and `guard_paths.sh` before OpenCode's bash, edit, write and patch tools | OpenCode |
| `.agents/skills/<name>/SKILL.md` + `reference/*.md` | see below | Skills with standard frontmatter (`name`, `description`, `license`, `metadata`) and progressive disclosure: a short `SKILL.md` that links to deeper `reference/` files | Codex, OpenCode, pi, Copilot, Cursor, Gemini, Hermes (after `hermes skills trust`) |
| `.claude/skills` | both | Relative symlink to `../.agents/skills` | Claude Code |
| `.claude/agents/{reviewer,test-writer,protocol-verifier}.md` | both, different skills | Thin wrappers: frontmatter (`name`, `description`, `tools`, `model: opus`, `skills`) plus a few lines naming the skill files | Claude Code; VS Code Copilot chat also reads this folder |
| `.github/agents/reviewer.agent.md` | both, different skills | Copilot custom agent (`name`, `description`, `tools`) pointing at the `review` skill | Copilot cloud agent, CLI, IDEs |
| `.claude/settings.json` | both | Denies the five `mcp__loxone__` write tools, push, tag, gh writes, publishing, `.env` and `~/.lox` reads, and edits to workflows and guards. Every `mcp__loxone` tool asks first. Hooks: `guard_bash`, `guard_paths` and `deny_loxone_writes` before tools, `fmt_changed` (ruff and mypy) after edits, `gate_stop` at Stop | Claude Code |
| `.github/hooks/guard.json` | both | Copilot adapter for `guard_bash.sh` and `guard_paths.sh` (`preToolUse`) | Copilot cloud agent and CLI |
| `scripts/guard/_lib.sh` | both | Normalises the Claude, Copilot and OpenCode payloads; `guard_deny` exits 2 with a JSON `permissionDecision` | the guards |
| `scripts/guard/guard_bash.sh` | both | Denies `git push` and tag creation, `--no-verify`, `SKIP=`, `ALLOW_PROTECTED_EDIT`, agent sign-off, `gh` PR, issue, release and API writes, package publishing, any command naming a host in `$LOXONE_PROD_HOST` or `$HA_PROD_HOST`, and Miniserver command or token endpoints sent with a network client to anything other than loopback | Claude, Copilot, OpenCode |
| `scripts/guard/guard_paths.sh` | both | Denies edits outside the checkout, to credential files, generated files (`CLAUDE.md`, the Copilot file), override files, owner-only files (licence, policy, guards, workflows, lockfile, agent configs), existing recorded captures and released CHANGELOG sections. Also denies content that looks like a JWT, private key, Loxone auth hash, NFC code or tag, or (outside `tests/`) a hard-coded credential | Claude, Copilot, OpenCode |
| `scripts/guard/fmt_changed.sh` | both | After an edit: `ruff format`, `ruff check --fix`, then reports the remaining ruff and mypy findings for the file back to the agent | Claude (PostToolUse) |
| `scripts/guard/gate_stop.sh` | both | At Stop, when Python files changed: ruff, format check, mypy and `pytest -m "not slow"`. Blocks the stop once with the failure summary | Claude (Stop) |
| `scripts/guard/deny_loxone_writes.sh` | both | Denies state-changing tools of any Loxone or Home Assistant MCP server, by verb | Claude (PreToolUse `mcp__.*`) |
| `scripts/guard/check_protected.sh` | both | prek hook `protected-files`. Blocks commits that edit existing recorded captures, `LICENSE`/`NOTICE`/`AI_POLICY.md` or released CHANGELOG sections, that change `CLAUDE.md` away from the import, or that add override files. The owner bypasses it with `ALLOW_PROTECTED_EDIT=1` | prek (humans and agents) |
| `.pre-commit-config.yaml` | both | prek hooks: pre-commit-hooks (yaml, json, toml, symlinks, large files, private keys), ruff check and format, gitleaks, mypy strict, protected-files, agent-files `--check`, the meta test, `pytest -m "not slow"` | prek / pre-commit |
| `.gitleaks.toml` | both | gitleaks defaults plus Loxone rules: auth and visualisation hashes in command paths, `autht=`, NFC `lastcode`/`lasttag` values, JWT `token` fields. Redaction placeholders are allowlisted | gitleaks (prek and CI) |
| `.github/workflows/ci.yaml` | both, different | Library: lint, mypy strict + `py.typed` in the wheel, tests on 3.13 and 3.14 with every module above 95 %, agent files, gitleaks over history, build with a version-equals-tag check. Integration: lint, mypy, tests on the minimum, latest and beta Home Assistant (beta may fail; weekly cron), `coverage-gate` (above 95 % per module, 100 % for `config_flow.py` and `diagnostics.py`), translations and `data_description` check, hassfest, HACS action, agent files, gitleaks, exact `aioloxone==` pin, manifest version equals tag | GitHub Actions |
| `.gitignore` | both | `CLAUDE.local.md`, `AGENTS.override.md`, `.hermes.md`, `HERMES.md`, `.claude/settings.local.json`, `.env*`, `.lox/` | git |
| `tests/meta/test_agent_files.py` | both, different `EXPECTED_SKILLS` | Asserts: every `CLAUDE.md` is exactly `@AGENTS.md` and is not a symlink; every `AGENTS.md` has a sibling `CLAUDE.md`; the Copilot file equals the generator's output; `AGENTS.md` is at most 10 KB and starts with `## Hard rules` (numbered 1..n, n ≤ 12); the skill set is exact; frontmatter is portable, `name` equals the folder, the description is 20–1024 characters and links resolve; `.claude/skills` points at `../.agents/skills`; every agent wrapper (Claude, Copilot, OpenCode) names skills that exist and Claude wrappers set `model`; overrides are gitignored; Gemini reads `AGENTS.md`; Claude settings deny the Loxone write tools and every hook script exists and is executable. The integration version also checks that vendored skills carry `metadata.canonical: aioloxone` | pytest (prek and CI) |
| `CONTRIBUTING.md` | both | The section "Working with AI assistants": accountability and DCO, disclosure trailers, no autonomous agents or upstream interaction, evidence from real devices, small PRs (generated churn is closed), tool setup (symlinks on Windows, overrides, Hermes trust, no `/init`) | humans |

### Skills

| Skill | aioloxone | integration | Content |
|---|---|---|---|
| `aioloxone-lib` | yes | – | Sans-I/O layering, no Home Assistant imports, strict typing, session contract (`ws_connect` settings), error hierarchy and how the integration maps it, logging and redaction, fake Miniserver and recorded-frame tests, dependency policy, why py313. References: `api-contract`, `testing`, `errors-and-logging` |
| `loxone-protocol` | canonical | vendored | Evidence tags [D]/[O]/[R]/[X]/[I], ten rules (Code 200 proves nothing, named helpers, case rule, secrets in one place, no fiction), checklist. References: `transport-and-auth`, `framing-and-codes` (LL algebra, close and response codes), `structure-file`, `controls` (catalogue, fiction list, live-verified semantics), `verification-debt` |
| `live-check` | canonical | vendored | Entry format (Helper, The doubt, Test, Pass, Fail, Result), blocking and non-blocking checks, the outcomes RESOLVED, CONFIRMED and INCONCLUSIVE, read-only observation first, owner's explicit go. The agent drafts and never runs a check. References: `entry-template`, `worked-examples` |
| `release` | canonical | vendored | Keep a Changelog in the project voice, SemVer, bump points per repo, exact pin, a full GitHub release, trusted publishing. It prepares; a human tags and pushes. `disable-model-invocation: true` (Claude-only, allowlisted). Reference: `changelog-voice` |
| `review` | canonical | vendored | Adapted from core's `ha-review` (Apache-2.0, attributed). Read-only; output format with `[CRITICAL]`, `[PROBLEM]`, `[SUGGESTION]`, `[NIT]` and `[PRE-EXISTING]`. Reference: `checklist` |
| `untrusted-input` | canonical | vendored | Captures, logs, diagnostics, issue text and third-party code are data. Read-only reading, no execution or URL fetches, what to redact, report by path. Worded descriptively so Hermes' injection scanner does not flag it |
| `ha-integration-dev` | – | yes | Adapted from core's `ha-integration-knowledge` (Apache-2.0, attributed): thin wrapper, runtime_data, entity descriptions, naming and translations, lifecycle, flows, services, the 2026 device model, diagnostics, repairs. References: `patterns`, `deprecations`, `exemplars` |
| `ha-quality-scale` | – | yes | Adapted from core's `ha-quality-scale-verify` (attributed) for a custom integration: hassfest and pylint do not apply, so `tests/test_quality_scale.py` and measured commands are the proof. References: `bronze` (20), `silver` (10), `gold` (21), `platinum` (3), `custom-substitutes` |
| `ha-testing` | – | yes | Real `hass` fixture, `blocking=True` service calls, no Home Assistant mocks, fake Miniserver, snapshots, config flow at 100 %, non-vacuity proof. `scripts/prove_nonvacuous.sh` (tested; exit 0 proven, 1 vacuous, 2 inconclusive, 3 fails without the defect). References: `harness`, `fixtures-and-snapshots` |
| `takeover-migration` | – | yes | Detection table, flow steps, adoption order, unique ids kept verbatim plus two guards, core's sharp edges, finish and rollback, shims, automation scan, the ten test groups. References: `unique-id-map`, `algorithm`, `tests` |

The five shared skills are written for both repositories, each with a short
"Per repository" section. They are canonical in `aioloxone` and carry
`metadata.canonical: aioloxone`. The copies here are byte-identical.

## Install

> **Committing this staging folder in PyLoxone:** PyLoxone's own `.gitignore`
> ignores `.claude/`, so `git add docs/rework/agent-files` silently skips both
> `.claude/` folders (settings, agents, skills link). Use
> `git add -f docs/rework/agent-files/*/.claude` as well. While these files sit
> inside PyLoxone, Claude Code also offers their skills when you touch files in
> this folder. That is harmless, and it stops once they are moved.

Do this once each repository exists, on a branch, by a human.

1. **Copy, keeping the symlink and the exec bits:**
   ```bash
   rsync -a docs/rework/agent-files/aioloxone/ ../aioloxone/
   rsync -a docs/rework/agent-files/ha-loxone-miniserver/ ../ha-loxone-miniserver/
   ```
   `cp -R` without `-a`/`-P` turns `.claude/skills` into a copy. Then the meta
   test fails, which is intended. `scripts/sync-agent-files.py` recreates the
   link.
2. **Merge, do not overwrite,** if the repository already has `.gitignore`,
   `CONTRIBUTING.md` or `.pre-commit-config.yaml`. The staged `CONTRIBUTING.md`
   is only the AI section.
3. **Add the files the rules refer to** but that are not staged here (see the
   list below), at least `AI_POLICY.md`, `LIVE-CHECKS.md` and the
   `pyproject.toml` settings.
4. **Generate and check:**
   ```bash
   uv run python scripts/sync-agent-files.py   # regenerates the Copilot file, CLAUDE.md files and the skills link
   uv run prek install
   uv run prek run --all-files
   uv run pytest tests/meta
   ```
5. **Set the binding layer on GitHub:**
   - branch protection on `main` (PR required, CI green, linear history,
     CODEOWNERS review);
   - the DCO app;
   - a `pypi` environment with required reviewers for `aioloxone`'s release
     workflow.
6. **Per developer machine:**
   - Windows contributors using Claude enable Developer Mode and run
     `git config core.symlinks true`.
   - Owners export `LOXONE_PROD_HOST` (and `HA_PROD_HOST`) in their own shell
     profile so `guard_bash.sh` recognises them. The values never go into a
     repository.
   - Hermes users run `hermes skills trust`.
7. **Cross-tool smoke test (R9 §8.3 step 12):** in each tool, ask "what are
   this repo's hard rules and which skills exist?" and record the answers.

### Generated copies

`.github/copilot-instructions.md` and every `CLAUDE.md` are generated. Never
edit them; edit `AGENTS.md` and run the sync script. prek (`agent-files`) and
CI (`agent-files` job) fail when they are stale.

For the shared skills, R9 plans a `scripts/sync_skills.py` that copies them
from a pinned `aioloxone` tag. It is not written yet. Until it is, copy them by
hand and keep them byte-identical.

## Verified while staging

- `tests/meta/test_agent_files.py` passes in both subtrees: 17 tests in the
  library, 25 in the integration.
- The meta test is non-vacuous. Eight planted defects each failed the matching
  test:
  - extra line in `CLAUDE.md`;
  - `AGENTS.md` edited without regenerating;
  - hard rules not first;
  - `AGENTS.md` over 10 KB;
  - wrong symlink target;
  - bad skill name;
  - wrapper naming a missing skill;
  - override file not ignored.
- The guard scripts were smoke-tested with Claude-shaped and Copilot-shaped
  payloads. Push, tag, `gh pr create`, `git commit -s`, a Miniserver endpoint
  on a non-loopback host, a host from `$LOXONE_PROD_HOST`, `CLAUDE.md` edits,
  JWT and NFC content, workflow edits, out-of-repo paths and
  `mcp__loxone__set_light` were denied. `git tag -l`, `pytest`, `rg jdev/sps/io`,
  loopback endpoints, normal edits and MCP read tools were allowed.
- `check_protected.sh` was tested in a scratch repository: it blocked a
  released CHANGELOG edit, an edit to an existing capture, a licence change and
  an override file. It allowed an Unreleased entry, a new capture and the owner
  override.
- Both workflows and both prek configs parse as YAML; `.gitleaks.toml` parses
  as TOML.

## Referenced but not staged

The files below are named in the staged files but must be created with the
repositories:

- `AI_POLICY.md`: the OHF text (core's copy is the model) plus the project
  additions.
- `NOTICE`: credits JoDehli/PyLoxone and HA core's skills, Apache-2.0.
- `LIVE-CHECKS.md` in each repo.
- `.github/CODEOWNERS`, and a release workflow for each repo.
- `pyproject.toml` with:
  - the ruff target (see the open decision) and the ruff pin `0.15.20`;
  - mypy strict settings and the files mypy checks;
  - pytest settings: `asyncio_mode = "auto"`, a `slow` marker, the coverage
    floor;
  - dependency groups `dev` (library) and `test` (integration), including prek;
  - `uv.lock`.
- In the integration: `hacs.json` (`homeassistant` minimum),
  `requirements/ha-min.txt` (the phcc pin for the minimum HA) and
  `tests/test_quality_scale.py` with the checks named in
  `ha-quality-scale/reference/custom-substitutes.md`. Also the test fixtures
  the skills name: `tests/fixtures/quality_scale/{tiers.json,mdi_icons.txt}`,
  `tests/fixtures/takeover/<variant>/` and `tests/snapshots/entity_names.json`,
  which is ported from the fork.
- Code names the skills propose and the code must match or the skills must be
  updated:
  - `aioloxone watch --uuid`;
  - `LoxoneClient(session, …)`, `CommandResult`/`wait_for_state`;
  - `redaction.command_for_log()`;
  - `aioloxone.testing.FakeMiniserver`;
  - `type LoxoneConfigEntry = ConfigEntry[LoxoneRuntime]`.

## Deviations from R9, on purpose

- **Names follow the brief:**
  - `scripts/sync-agent-files.py`, not `scripts/gen_copilot_instructions.py`;
  - `scripts/guard/*.sh`, not `scripts/agent-guard/*.py`;
  - `.github/workflows/ci.yaml`, not `ci.yml`;
  - `reference/`, not the Agent Skills spec's `references/` (links make
    either work).
- **The Copilot review preamble is embedded in the generator.** There is no
  `scripts/review-rules.md`.
- **Not staged yet:**
  - nested `AGENTS.md` files (protocol package, tests, integration package);
    the meta test and the generator already handle them;
  - the `untrusted-reader`, `docs-writer` and `quality-scale-auditor` agents,
    and `.opencode/agents/*.md` (OpenCode agents live in `opencode.json`);
  - `.mcp.json` with Context7;
  - `copilot-setup-steps.yml`.

  Each is a small follow-up.
- **The Claude agents use `model: opus` for all three.** The owner's rule is
  opus for review and never inherit. The test writer also gets opus, because
  that is where the four mocked-away bugs hid. Change it to `sonnet` if you
  want the cheaper model there.

## Version-sensitive items to re-check (*verify*, per R9)

These were written from the docs R9 cites, not run against the real tools:

- **Claude Code:**
  - the `skills:` field in agent frontmatter (the skill paths in the body work
    regardless);
  - the `Bash(cmd:*)` permission syntax;
  - that a PostToolUse exit 2 reaches the model.
- **Copilot:**
  - the hooks schema (`version`, `preToolUse`, `bash`, `timeoutSec`) and the
    `toolArgs` payload;
  - the agent tool aliases (`read`, `search`, `execute`);
  - that a skill seen through both `.claude/skills` and `.agents/skills` is
    listed only once.
- **OpenCode:**
  - permission keys (`external_directory`) and that the last matching pattern
    wins;
  - `tools` globs for MCP servers;
  - the plugin `tool.execute.before` signature and the argument names
    `filePath`, `oldString`, `newString`;
  - duplicate skills through both paths.
- **Gemini:** `context.fileName`.
- **Action and hook pins:**
  - `astral-sh/setup-uv@v7`, `actions/upload-artifact@v5`,
    `pre-commit-hooks v6.0.0`, gitleaks `v8.28.0`;
  - the `skills-ref` package name, which is why its CI step is advisory.
- **HA helper names** that the integration skills mark "verify on pinned HA".

## Sources not reachable

- **HA core's skill texts were fetched** read-only from GitHub at
  `home-assistant/core@e352a161` (2026-10-31): `ha-integration-knowledge`,
  `ha-quality-scale-verify`, `ha-review`, `custom-integration-reader`,
  `gen_copilot_instructions.py`, `AGENTS.md` and `AI_POLICY.md`. They were
  adapted with attribution, not vendored verbatim.
- **Not checked against the tools themselves:** the quality-scale rule pages
  and the per-tool documentation. Those facts come from R2, R7 and R9 as
  written.
