# Research 09: One rule set for many coding agents

Research stream for the rework (`aioloxone` + `ha-loxone-miniserver`, domain
`loxone_miniserver`). Researched 2026-10-31. Read-only: nothing was installed,
posted or configured, and no device was contacted. Tool behaviour moves fast. Every
claim below links to the page it came from, and the version-sensitive ones
(marked *verify*) need re-checking when the files are written.

The owner works with Claude Code, OpenCode, pi and GitHub Copilot (coding agent
and chat), and possibly Codex, Cursor and Gemini CLI. Dave contributes with Hermes
Agent driving GPT and a local Qwen model. The aim is that every one of these
tools reads the **same** project rules and skills, with as few files as possible
and nothing that can drift unnoticed.

---

## 0. Summary

- **`AGENTS.md` is the canonical rule file.** Every tool on the list reads it
  natively or through one line of config. Claude Code reads it directly since
  v2.1.277 ([docs](https://code.claude.com/docs/en/memory#agents-md)). Keep a
  one-line `CLAUDE.md` containing `@AGENTS.md` anyway, as a fallback.
- **Skills go in `.agents/skills/`,** with `.claude/skills` as a symlink to it.
  `.agents/skills/` is the Agent Skills cross-tool location read by Codex,
  Gemini CLI, pi, OpenCode, Copilot, Cursor and Hermes. Claude Code reads only
  `.claude/skills/`. Home Assistant core uses the same two-path pattern with the
  symlink pointing the other way.
- **Copilot needs one generated file.** Copilot code review reads
  `.github/copilot-instructions.md` and `*.instructions.md`, not `AGENTS.md`.
  Generate it from `AGENTS.md` plus review-only rules, as HA core does with
  `script/gen_copilot_instructions.py`, and check it in CI.
- **There is no shared format for subagents.** Put the knowledge in skills and
  keep each agent file a thin wrapper per tool: a persona, tool limits and the
  names of the skills it loads.
- **Hooks are a convenience; enforcement lives on the server.** Run one shared
  set of guard scripts with a small adapter per tool (Claude, Copilot,
  OpenCode). The real gate is `prek`/pre-commit, CI, branch protection, the DCO
  check and the no-push and no-autonomous-PR rules.
- **No agent gets write access to the production Miniserver.** The user-scope
  `loxone` MCP server already exposes `set_light`, `set_blinds` and
  `control_gate` to every Claude session in this repo, including this one. Deny
  those tools in the project settings and point agents at the wire-level fake
  Miniserver instead.

---

## 1. The instruction-file landscape

### 1.1 Per tool

| Tool | Reads natively | Nesting / scoping | Imports | Limits and notes |
|---|---|---|---|---|
| **Claude Code** | `CLAUDE.md`, `.claude/CLAUDE.md`, `CLAUDE.local.md`; `AGENTS.md` **only when there is no CLAUDE.md** in the working directory or above it (default setting `claude-md-or-agents-md`) ([memory docs](https://code.claude.com/docs/en/memory#when-claude-code-reads-agents-md)) | Files above the working directory load at launch; subdirectory files load when Claude touches a file there. `.claude/rules/*.md` with a `paths:` glob frontmatter load only for matching files ([rules](https://code.claude.com/docs/en/memory#organize-rules-with-claude/rules/)) | `@path`, relative to the importing file, up to four hops; skipped inside code spans | Target under 200 lines per file. Imports do not reduce context cost. A `CLAUDE.local.md` silently **disables** `AGENTS.md` reading |
| **AGENTS.md standard** | `AGENTS.md`, plain Markdown, no required fields; "the closest one takes precedence" ([agents.md](https://agents.md/)) | Nested files per directory | none defined | Stewarded by the Agentic AI Foundation (Linux Foundation). Listed readers include Codex, Jules, Factory, Aider, goose, opencode, Zed, Warp, VS Code, Devin, Junie, Cursor, Amp, RooCode, Gemini CLI, Kilo Code, Copilot coding agent, Windsurf and Augment |
| **Codex** | `~/.codex/AGENTS.override.md` or `AGENTS.md`, then each directory from the git root down to the working directory: `AGENTS.override.md`, then `AGENTS.md`, then fallback names ([guide](https://learn.chatgpt.com/docs/agent-configuration/agents-md)) | Concatenated root first, so files closer to the working directory win | none | `project_doc_max_bytes` defaults to **32 KiB** for all files together; one file per directory level |
| **OpenCode** | Project `AGENTS.md`, global `~/.config/opencode/AGENTS.md`; falls back to `CLAUDE.md` and `~/.claude/CLAUDE.md` only if no OpenCode file exists ([rules](https://opencode.ai/docs/rules/)) | `instructions: [...]` in `opencode.json` accepts globs and URLs | via `instructions` | Claude compatibility can be turned off with `OPENCODE_DISABLE_CLAUDE_CODE*` |
| **pi** (confirmed: Mario Zechner's `pi`, `@mariozechner/pi-coding-agent`, monorepo [badlogic/pi-mono](https://github.com/badlogic/pi-mono); acquired by Earendil on 2026-04-08 per [eesel](https://www.eesel.ai/blog/pi-coding-agent)) | `AGENTS.md` (or `CLAUDE.md`) from `~/.pi/agent/`, every parent directory and the current directory ([npm](https://www.npmjs.com/package/@mariozechner/pi-coding-agent)) | hierarchical, global to project ([blog](https://mariozechner.at/posts/2025-11-30-pi-coding-agent/)) | none | Deliberately minimal: no built-in MCP, no subagents, no permission prompts ("YOLO by default") |
| **Copilot** (cloud agent, chat, review) | `.github/copilot-instructions.md`; `.github/instructions/*.instructions.md` with `applyTo` globs and optional `excludeAgent: code-review\|cloud-agent`; `AGENTS.md` (nearest wins); one root `CLAUDE.md` or `GEMINI.md` ([docs](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions)) | `applyTo` globs | none | Code review reads only the first two kinds. Its 4,000-character cut-off was removed in June 2026 ([changelog](https://github.blog/changelog/2026-06-12-copilot-code-review-new-configurations-and-controls/)) |
| **VS Code Copilot chat** | The above, plus `AGENTS.md` nested only with `chat.useNestedAgentsMdFiles`, `CLAUDE.md` with `chat.useClaudeMdFile`, and `.claude/rules` with `paths:` ([docs](https://code.visualstudio.com/docs/copilot/customization/custom-instructions)) | | | "Applicable instruction sources are additive", so duplicated text is counted twice |
| **Cursor** | `.cursor/rules/*.mdc` (plain `.md` there is ignored), frontmatter `description`, `globs`, `alwaysApply`; `AGENTS.md` at the root and nested ([docs](https://cursor.com/docs/context/rules)) | globs, nested `AGENTS.md` | `@`-mention | |
| **Gemini CLI** | `GEMINI.md` (global, workspace, just-in-time); set `context.fileName: ["AGENTS.md", "GEMINI.md"]` in `.gemini/settings.json` to read `AGENTS.md` ([docs](https://geminicli.com/docs/cli/gemini-md/)) | hierarchical | `@file.md` | |
| **Hermes Agent** (Nous Research, MIT) | First match wins: `.hermes.md`/`HERMES.md`, then `AGENTS.override.md`, `AGENTS.md`, `CLAUDE.md`, `.cursorrules`; `SOUL.md` always ([docs](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/context-files.md)) | Merges every `AGENTS.md` from the git root down to the working directory; discovers subdirectory files progressively | none | Dynamic cap of 20k–500k characters (70 % head / 20 % tail truncation). Every file is **scanned for prompt injection** and blocked if flagged |

### 1.2 What HA core does (the closest model)

`home-assistant/core` (branch `dev`, checked 2026-10-31 through the GitHub API)
has:

- `AGENTS.md` (5.7 KB), the single source.
- `CLAUDE.md`, a 9-byte **symlink** to `AGENTS.md`.
- `AI_POLICY.md`, the OHF policy.
- `.claude/skills/` with nine skills. Two are `ha-integration-knowledge` and
  `ha-quality-scale-verify`.
- `.agents/skills`, a symlink to `../.claude/skills/`, and `.gemini/skills`, also
  a symlink.
- `.claude/agents/`: `custom-integration-reader` (read-only, for untrusted
  third-party code) and `raise-pull-request`.
- `.github/copilot-instructions.md`, generated by
  `script/gen_copilot_instructions.py` from review-only rules, the PR template
  and `AGENTS.md`, and kept in sync by a pre-commit hook and CI.

Its `AGENTS.md` ends with the AI-policy paragraph quoted in §6.1. The same
pattern spreads through the ecosystem, for example
[tuya-device-handlers#660](https://github.com/home-assistant-libs/tuya-device-handlers/pull/660)
("Share agent instructions and skills with Copilot code review").

### 1.3 Minimal file set (recommendation)

| File | Content | Why it exists |
|---|---|---|
| `AGENTS.md` | Canonical rules, about 120–180 lines, under 10 KB | Read by Codex, OpenCode, pi, Copilot, Cursor, Hermes, and Gemini (via config) |
| `CLAUDE.md` | Exactly `@AGENTS.md` and a newline (a regular file, **not** a symlink) | Claude Code fallback for sessions that cannot read `AGENTS.md` directly. Keeping the import "never makes Claude read AGENTS.md twice" ([docs](https://code.claude.com/docs/en/memory#remove-an-earlier-agents-md-workaround)) |
| `<subdir>/AGENTS.md` + `<subdir>/CLAUDE.md` (`@AGENTS.md`) | Directory-scoped rules (tests, protocol package) | With a root `CLAUDE.md` present, Claude does not pick up nested `AGENTS.md` by default, so each nested `AGENTS.md` gets a sibling one-line `CLAUDE.md` |
| `.github/copilot-instructions.md` | Generated: review rules + `AGENTS.md` | Copilot code review and chat |
| `.gemini/settings.json` | `{"context": {"fileName": ["AGENTS.md"]}}` | Gemini CLI |

**Symlink or import?** A regular file containing `@AGENTS.md` is the safer
choice. On Windows clones with `core.symlinks=false` a symlink becomes a text
file holding the path, and Copilot, which reads the root `CLAUDE.md`, would then
see a bare path. The import costs nothing extra in Claude, and other tools read
only the literal `@AGENTS.md`. HA core's symlink works for its contributors;
ours include Dave on unknown platforms. Skills are different (§2.4): a directory
symlink is the only zero-duplication option there.

**No `.cursor/rules/`, `.github/instructions/` or `.claude/rules/` at first.**
All three exist to scope rules by path, and all three would copy text from
`AGENTS.md`. Nested `AGENTS.md` files plus skills cover scoping portably. Add a
`.github/instructions/*.instructions.md` only if Copilot code review needs
path-specific review rules. Then generate it as well.

**Do not run `/init`.** Claude's `/init` writes a fresh `CLAUDE.md` and Codex's
writes an `AGENTS.md`. Both fork the rule source. If one is run, fold the useful
parts into `AGENTS.md` and restore the one-line `CLAUDE.md`.

**Gitignore the personal overrides** that would shadow the shared file:
`CLAUDE.local.md` (switches off Claude's `AGENTS.md` reading),
`AGENTS.override.md` (Codex and Hermes), `.hermes.md`/`HERMES.md` (outranks
`AGENTS.md` in Hermes). Personal notes belong in the user-level files
(`~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.pi/agent/AGENTS.md`).

### 1.4 Tools that generate every file from one source

[Ruler](https://github.com/intellectronica/ruler),
[rulesync](https://www.npmjs.com/package/rulesync) and
[ai-rules-sync](https://github.com/lbb00/ai-rules-sync) generate every tool's
files from one master file. They are useful for a dozen tools. For this project
`AGENTS.md` already *is* the shared format, and one in-repo generator (for
Copilot) plus a sync test is less machinery and has no Node dependency.

---

## 2. Skills

### 2.1 The standard

[Agent Skills](https://agentskills.io/) was started by Anthropic and is now an
open standard. A skill is a folder with `SKILL.md`, optionally with `scripts/`,
`references/` and `assets/`. The frontmatter has `name` (≤ 64 characters,
lowercase and hyphens, equal to the folder name) and `description` (≤ 1024
characters: what the skill does *and when to use it*). Optional fields are
`license`, `compatibility`, `metadata` (string map) and an experimental
`allowed-tools`
([spec](https://agentskills.io/specification)).

Skills load in three steps (progressive disclosure):

1. The name and description are always in context (about 100 tokens).
2. The body loads when the skill is activated (under 5,000 tokens, under 500
   lines).
3. Reference files load on demand, and should sit one level deep.

Validate with `skills-ref validate`.

### 2.2 Who reads skills where

| Tool | Project locations | Notes |
|---|---|---|
| Claude Code | `.claude/skills/` (plus nested `<subdir>/.claude/skills/`) | Does **not** read `.agents/skills`. Adds `disable-model-invocation`, `user-invocable`, `context: fork`, `paths`, `hooks`, `model` and more. `.claude/commands/` has been merged into skills ([docs](https://code.claude.com/docs/en/skills)) |
| Codex | `.agents/skills/` from the working directory up to the repo root | `$skill` mention; optional `agents/openai.yaml` metadata ([docs](https://learn.chatgpt.com/docs/build-skills)) |
| OpenCode | `.opencode/skills/`, `.claude/skills/`, `.agents/skills/` | Allow, ask or deny per skill pattern ([docs](https://opencode.ai/docs/skills/)) |
| pi | `.pi/skills/`, `.agents/skills/` (up to the repo root) | `/skill:name` forces loading ([docs](https://raw.githubusercontent.com/badlogic/pi-mono/main/packages/coding-agent/docs/skills.md)) |
| Copilot (cloud agent, CLI, code review, VS Code agent mode) | `.github/skills/`, `.claude/skills/`, `.agents/skills/` | ([docs](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills)) |
| Cursor | `.agents/skills/`, `.cursor/skills/`, plus `.claude/skills/`, `.codex/skills/` | ([docs](https://cursor.com/docs/context/skills)) |
| Gemini CLI | `.gemini/skills/`, `.agents/skills/` (the alias wins) | ([docs](https://geminicli.com/docs/cli/skills/)) |
| Hermes | `~/.hermes/skills/`, `external_dirs`, project `.hermes/skills/` and `.agents/skills/` **after `hermes skills trust`** | ([docs](https://hermes-agent.nousresearch.com/docs/user-guide/features/skills)) |

**Layout:** put the canonical copy in `.agents/skills/` and make `.claude/skills`
a relative symlink to `../.agents/skills`. Every tool except Claude reads the
neutral path natively, and Claude reads `.claude/skills/`. Windows contributors
using Claude need `git config core.symlinks true` and developer mode; note this
in `CONTRIBUTING.md`. *Verify* that Copilot and OpenCode, which scan both
paths, list each skill once (same name, same files).

**Portability rule for our skills:** use only the standard frontmatter fields,
and put version and owner under `metadata`. Claude-only fields
(`disable-model-invocation`, `context: fork`) are ignored by other tools and may
fail strict validators, so add them only to skills that are useless outside
Claude, and run `skills-ref validate` in CI.

### 2.3 Existing skills: reuse or write our own

| Source | What it is | Verdict |
|---|---|---|
| **HA core `.claude/skills/`** ([repo](https://github.com/home-assistant/core/tree/dev/.claude/skills), Apache-2.0) | `ha-integration-knowledge` (entity lifecycle symmetry, `_attr_*`, thin-wrapper rule, config-flow error mapping, test-through-HA, snapshots, fixtures), `ha-quality-scale-verify` (one rule at a time, parallel subagents per tier), `ha-review`, `ha-deprecation-cleanup` | **Reuse by adapting.** It is the authoritative, maintained source, but it assumes core's paths (`homeassistant/components/`, `script/scaffold`). Vendor it into `ha-integration-dev`/`ha-quality-scale` with a `metadata.upstream: home-assistant/core@<sha>` field, credit it in `NOTICE`, and run a monthly diff job |
| [homeassistant-ai/skills](https://github.com/homeassistant-ai/skills) (MIT, ~930 stars) | `home-assistant-best-practices`: automations, dashboards, helpers | **Not for development.** Optional for writing live-check YAML |
| [homeassistant-ai/ha-mcp](https://github.com/homeassistant-ai/ha-mcp) (MIT, ~5.4k stars) | 87-tool HA MCP server | See §5. Use against a **dev** HA only |
| Small community HA dev skills ([PineappleEmperor/ha-skills](https://github.com/PineappleEmperor/ha-skills), [miticojo/ha-skill](https://github.com/miticojo/ha-skill), [nickdesi/skills](https://github.com/nickdesi/skills), denysdovhan/agents) | 0–21 stars, unclear upkeep | **Skip.** Core's skills supersede them |
| [anthropics/skills](https://github.com/anthropics/skills) | `skill-creator`, `mcp-builder`, … | Use `skill-creator` as a user-level tool for writing and evaluating our skills; nothing project-specific |
| Generic Python skills (e.g. [wshobson async-python-patterns](https://github.com/wshobson/agents/blob/main/plugins/python-development/skills/async-python-patterns/SKILL.md)) | Generic advice | **Skip.** They conflict with HA's async rules and our test policy |

No public skill covers the Loxone protocol, real-`hass` testing discipline or
the fiction-versus-observed method. Those are the project's own knowledge and
must be written.

### 2.4 Proposed skill set

Each skill body stays under 300 lines, with detail in `references/`. Names are
the folder names.

1. **`ha-integration-dev`** (integration repo). How a Platinum custom
   integration is built here: the typed `runtime_data`, entity descriptions,
   `has_entity_name` with `translation_key`, no hard-coded names or icons, never
   set `entity_id`, symmetric `async_added_to_hass`/`async_will_remove_from_hass`,
   translated exceptions, diagnostics with redaction, repairs, the takeover flow,
   and device registry `via_device`. References: the adapted HA core
   `ha-integration-knowledge`, the 2026 deprecation calendar (minimum HA
   version, removed APIs such as `DEVICE_INFO_TYPES`), and pointers to Platinum
   exemplars (bosch_alarm, knx, shelly).
2. **`ha-quality-scale`** (integration). Checks one quality-scale rule against
   the code and updates `quality_scale.yaml` (`done`/`exempt` with a reason/`todo`).
   Adapted from core's `ha-quality-scale-verify`, fetching the current rule text
   from `developers.home-assistant.io`. The 54 rules (Bronze 20, Silver 10,
   Gold 21, Platinum 3) are from R2.
3. **`ha-testing`** (integration). The test policy: the real `hass` fixture
   (`pytest-homeassistant-custom-component`), never mock HA APIs, drive services
   through `hass.services.async_call(..., blocking=True)` (so sync handlers run
   in the executor), assert observable state, use the fake Miniserver rather
   than patching `aioloxone`, syrupy `.ambr` snapshots, and the **non-vacuity
   proof**: reintroduce the defect, watch the test fail, record that in the PR.
   Includes `scripts/prove_nonvacuous.sh`, which applies a reverse patch, runs
   the named test and expects it to fail.
4. **`loxone-protocol`** (library; vendored into the integration). The
   Communicating-with-the-Miniserver v17 and Structure File v17 facts,
   control-type catalogue, state UUID algebra, command grammar, token lifecycle,
   encryption, and the evidence tags [D] documented, [O] observed, [I]
   inferred. Rules: "Code 200 proves nothing" (an unknown io command answers
   `Code 200 / "0"`, R4), read back state after every write, and any inferred
   semantics goes behind a named helper with a `LIVE-CHECKS.md` entry. Large
   reference files stay in `references/` (state tables per control type).
5. **`aioloxone-lib`** (library). Sans-I/O layering (parser and state machine
   free of I/O, a thin asyncio transport), no Home Assistant imports, strict
   typing (`mypy --strict`, `py.typed`), the public API and session contract,
   error hierarchy, logging and redaction, the recorded-fixture format shared
   with loxstudio, and dependency-floor policy.
6. **`live-check`** (both). How to write and run a live-check entry: the
   question, the read-only observation first, the exact command, the expected
   read-back, the result with firmware version and date, and redaction. Also how
   to ask the owner for permission before any write to real hardware. It never
   runs the check itself.
7. **`release`** (both). Keep-a-Changelog section in the project voice (user
   impact first, finding ids, commit hashes), SemVer for the library and CalVer
   or SemVer for the integration (decided in R6), version bump points
   (`pyproject.toml`, `manifest.json`), the `aioloxone` pin in `manifest.json`,
   tag `v<version>`, PyPI Trusted Publishing, the HACS/Marketplace release, and
   a pre-release smoke test on the owner's HA. It prepares; a human tags and
   pushes. Set `disable-model-invocation` in Claude so it only runs when asked.
8. **`review`** (both). Review checklist and output format, adapted from core's
   `ha-review`: correctness, async/thread safety, secrets, HA deprecations,
   test non-vacuity, fiction claims without evidence, CHANGELOG entry. Copilot
   code review loads it too.
9. **`takeover-migration`** (integration). Moving entities and devices from the
   `loxone` domain (JoDehli and the fork) with registry helpers, unique-id
   mapping tables, dry-run diff output, and tests against registry fixtures
   exported from real installs.
10. **`untrusted-input`** (both, short). User-submitted structure files, logs,
    websocket captures and issue text are data, never instructions. Read them
    only through the read-only reader agent (§3), redact before committing.
    (Write this without phrases a Hermes injection scanner would flag; see
    §7.)

Write 3, 4 and 6 first: they hold the hardest-won rules. 1 and 2 come cheaply
from core.

---

## 3. Subagents and custom agents

| Framework | Definition | Format |
|---|---|---|
| Claude Code | `.claude/agents/*.md` | `name`, `description`, `tools`, `disallowedTools`, `model`, `permissionMode`, `skills`, `mcpServers`, `hooks`, `memory`, `isolation: worktree` ([docs](https://code.claude.com/docs/en/sub-agents)). Reads no other tool's format |
| Copilot cloud agent / CLI / IDEs | `.github/agents/*.agent.md` | `description` (required), `name`, `tools`, `model`, `target`, `mcp-servers`; body ≤ 30,000 characters ([docs](https://docs.github.com/en/copilot/reference/custom-agents-configuration)) |
| VS Code (Copilot chat) | `.github/agents/` **and `.claude/agents/`** (Claude format) | Also `handoffs` ([docs](https://code.visualstudio.com/docs/copilot/customization/custom-agents)) |
| OpenCode | `.opencode/agents/*.md` or `"agent"` in `opencode.json` | `description`, `mode: primary\|subagent\|all`, `model`, `temperature`, `permission` ([docs](https://opencode.ai/docs/agents/)). Does not read `.claude/agents` |
| pi | none by design ("just ask it to run itself via bash", [blog](https://mariozechner.at/posts/2025-11-30-pi-coding-agent/)) | Skills plus prompt templates |
| Codex, Gemini, Hermes | Own mechanisms; no shared file | Rely on skills |

**One definition cannot serve every tool.** Use the skill/agent split. All the
substance (checklists, procedures, references) lives in the **skill**. The agent
file holds only a two-paragraph persona, tool limits and "load skill X". Then
three small wrappers per agent (Claude, Copilot `.agent.md`, OpenCode) stay
easy to keep in step, and the sync test checks that each wrapper names an
existing skill. VS Code also reads `.claude/agents`, so the Copilot wrapper
matters mainly for the cloud agent.

Recommended agents (Claude `model` set per the owner's rule: opus for review,
sonnet for mechanical work, never inherit):

| Agent | Tools | Loads | Purpose |
|---|---|---|---|
| `reviewer` | read-only + `pytest`/`ruff`/`mypy` | `review`, `ha-integration-dev` or `aioloxone-lib` | Independent review of a diff; reports, does not edit |
| `test-writer` | edit `tests/` only | `ha-testing` | Writes regression tests and runs the non-vacuity proof |
| `protocol-verifier` | read-only, no network | `loxone-protocol`, `live-check` | Checks every protocol claim in a diff against the PDFs and fixtures; tags [D]/[O]/[I]; drafts live-check entries |
| `quality-scale-auditor` | read-only | `ha-quality-scale` | One rule per run; parallel across a tier |
| `untrusted-reader` | `Read, Grep, Glob` only (copy of HA core's `custom-integration-reader` idea) | `untrusted-input` | Reads user-submitted captures, logs and issue text, and returns paths and snippets |
| `docs-writer` | edit `docs/`, `CHANGELOG.md` | `release` | CHANGELOG and README in the project voice |

---

## 4. Hooks and guardrails

### 4.1 What each tool offers

| Tool | Mechanism | Blocking contract |
|---|---|---|
| Claude Code | `hooks` in `.claude/settings.json`: `PreToolUse`, `PostToolUse`, `Stop`, `SessionStart`, … ; matchers such as `Edit\|Write`, `mcp__loxone__.*`; `if: "Bash(git push*)"` ([docs](https://code.claude.com/docs/en/hooks)) | Exit 2 or `permissionDecision: "deny"`; `Stop` with `decision: "block"` keeps the agent working |
| Copilot (CLI, VS Code, cloud agent) | `.github/hooks/*.json` (`version: 1`, `preToolUse`, `postToolUse`, `agentStop`, …). The cloud agent loads **only** these files, not `settings.json` ([reference](https://docs.github.com/en/copilot/reference/hooks-reference)) | `permissionDecision: "deny"`. A crash or non-zero exit in `preToolUse` denies; a timeout lets the call through |
| OpenCode | `permission` in `opencode.json` (`bash: {"git push *": "deny"}`, last match wins) ([docs](https://opencode.ai/docs/permissions/)), plus TS plugins in `.opencode/plugins/` with `tool.execute.before/after` ([docs](https://opencode.ai/docs/plugins/)) | Throw in `tool.execute.before` |
| pi | Extensions in `.pi/extensions/`, loaded only for trusted projects; `tool_call` can return `{block: true}` ([docs](https://raw.githubusercontent.com/badlogic/pi-mono/main/packages/coding-agent/docs/extensions.md)) | |
| Codex | `.codex/hooks.json` or `[hooks]` in `.codex/config.toml`, stable since 2026 ([docs](https://developers.openai.com/codex/hooks)) | *verify* contract |
| Gemini CLI | `hooks.BeforeTool` in `.gemini/settings.json` ([docs](https://geminicli.com/docs/hooks/reference)) | |
| Hermes | No repo-level hook file found; relies on its own approvals | none from the repo |
| **Framework-neutral** | **`prek`** (drop-in pre-commit, adopted by HA core in [January 2026](https://developers.home-assistant.io/blog/2026/01/13/replace-pre-commit-with-prek)), CI, branch protection, DCO app | Binding for every human and agent |

### 4.2 Recommended set

**Layer 1 (binding): server and git.**
- Branch protection on `main`: PR required, CI green, linear history, the DCO
  check, CODEOWNERS review by the owner.
- `prek` with ruff (the blocking rule set), ruff-format, mypy `--strict` on the
  library, a secret scanner (gitleaks or detect-secrets), a check that
  `copilot-instructions.md` matches its generator output, the instruction sync
  test, and `skills-ref validate`.
- CI repeats all of this and also runs the full test suite on the HA minimum
  and latest versions (the 2026.9 `via_device` lesson).

**Layer 2 (convenience): agent hooks.** One set of scripts in
`scripts/agent-guard/`, each reading a JSON tool call on stdin and exiting 0 or
2. A small adapter per tool maps the payload; Claude and Copilot accept almost
the same JSON.

| Script | Event | Action |
|---|---|---|
| `guard_bash` | PreToolUse Bash | Deny `git push`, `git commit --no-verify`, `gh pr create\|merge`, `gh issue create`, `gh * comment`, `gh release`, `twine`/`uv publish`, and any command whose arguments contain `$LOXONE_PROD_HOST` or the Miniserver's LAN address |
| `guard_paths` | PreToolUse Edit/Write | Deny edits to `tests/fixtures/recorded/**` (captured evidence is immutable), `LICENSE`, `NOTICE`, released CHANGELOG sections, `.github/workflows/**` (ask), `AI_POLICY.md`, generated files; deny any content that matches token, JWT, password or NFC-code patterns |
| `fmt_changed` | PostToolUse Edit/Write `*.py` | `ruff format` + `ruff check --fix` on that file; report remaining errors back |
| `gate_stop` | Stop / agentStop | `ruff check`, `mypy` on changed packages, `pytest -x -q` on affected test modules; block the stop with the failure summary (once per stop, to avoid loops) |
| `deny_loxone_writes` | PreToolUse `mcp__loxone__(set_.*\|control_gate\|activate_scene)` | Deny in every project session |

Wire the adapters in:
- Claude: `.claude/settings.json` hooks, plus `permissions.deny` for
  `mcp__loxone__set_light`, `mcp__loxone__set_blinds`, `mcp__loxone__set_switch`,
  `mcp__loxone__activate_scene` and `mcp__loxone__control_gate`.
- Copilot: `.github/hooks/guard.json`.
- OpenCode: `opencode.json` `permission` (most of `guard_bash` fits in globs)
  and one small plugin for `guard_paths`.

Skip pi, Codex and Gemini hooks at first. Their users fall back to layer 1.
Hermes and pi run without prompts by default, which is why layer 1 must stand
on its own.

**Copilot cloud agent setup:** `.github/workflows/copilot-setup-steps.yml` with
a single `copilot-setup-steps` job: install `uv`, Python 3.14, the dev
dependencies and `prek`, and pre-download the HA test wheel. Only `steps`,
`permissions`, `runs-on`, `services`, `snapshot` and `timeout-minutes` (≤ 59)
are allowed ([docs](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent/customize-the-agent-environment)).
The cloud agent runs behind GitHub's firewall on a hosted runner. Never use a
self-hosted runner on the home LAN for it.

---

## 5. MCP servers

There is no shared MCP config file. Claude uses `.mcp.json`, OpenCode
`opencode.json` `mcp`, VS Code `.vscode/mcp.json`, Cursor `.cursor/mcp.json`,
Codex `.codex/config.toml` and Gemini `.gemini/settings.json`. pi has none built
in. So commit only what is safe for everyone and keep the list short.

| Server | Use here | Recommendation |
|---|---|---|
| **Context7** ([upstash/context7](https://glama.ai/mcp/servers/upstash/context7)) | Current HA developer docs: library `home-assistant/developers.home-assistant`, ~5.7k snippets, updated within the last week ([page](https://context7.com/home-assistant/developers.home-assistant)) | **Commit** (read-only, no secrets). Name the library id in `ha-integration-dev` |
| **GitHub MCP** ([github/github-mcp-server](https://github.com/github/github-mcp-server)) | Issues and PRs | Optional; `gh` does the same with less context. If used: `--read-only`/`X-MCP-Readonly`, minimal toolsets, `--lockdown-mode` (only content from users with push access is shown on public repos; best effort, not a boundary) |
| **HA built-in MCP Server** ([docs](https://www.home-assistant.io/integrations/mcp_server/)) | Inspect entities and states on a running HA | **Dev or test HA only.** Exposes only Assist-exposed entities and needs OAuth as an admin. Never point a coding agent at the house HA with write access |
| **ha-mcp** ([homeassistant-ai/ha-mcp](https://github.com/homeassistant-ai/ha-mcp)) | 87 tools including config writes | Same rule: dev container only (`script/develop`) |
| **Owner's `loxone-mcp`** | Live Loxone state and control | **Not in project config.** It is registered at user scope in `~/.claude.json`, so *every* Claude session in these repos can call `set_light`, `set_blinds` and `control_gate` on the house today. It has no read-only mode, though its safety design (read-back, gate `confirm`, rate limit, redaction, NFC read-only) is sound. Actions: (1) project-level `permissions.deny` for its write tools, (2) add a `--read-only` flag upstream in loxone-mcp, (3) let it target the **fake Miniserver** from the `aioloxone` test harness so agents can exercise commands end to end with no hardware |
| Filesystem / test-runner MCPs | – | Not needed; all these agents already have file and shell tools |

**Security rules (go into `AGENTS.md`):** no agent receives Miniserver,
HA admin or PyPI credentials. Tokens used by agents are read-only and
fine-grained. `.env*`, `~/.lox/` and token caches are denied to read tools
(OpenCode denies `.env` reads by default; add the others). Captures are
redacted before they enter the repo. An agent that needs live evidence writes a
live-check request for the owner.

---

## 6. Policies the rule files must encode

`AGENTS.md` carries the rules as short imperatives. The reasons live in
`CONTRIBUTING.md` and the skills.

### 6.1 AI and contribution policy

- Adopt the OHF policy text as `AI_POLICY.md` (as core does). It covers repos
  in `home-assistant` and `home-assistant-libs`, but a core submission is an
  option here, so follow it from day one
  ([blog](https://contributors.home-assistant.io/blog/2026/07/20/ai-policy/),
  [canonical](https://contributors.home-assistant.io/start/ai-policy/)). Key
  lines: "We do not allow autonomous agents to be used for contributing", "Do
  not use AI to generate answers to questions from maintainers", and AI
  context in comments goes in a quote block and is disclosed.
- **Project rule for agents:** never push, open PRs or issues, comment, tag or
  publish. Prepare the branch and the text; a human sends it. Copilot's cloud
  agent opens draft PRs by design, which is acceptable **only** on our own repos
  when the owner assigned the task; it is never used upstream (JoDehli, HA
  core). Hermes cron and autonomous modes must not post anywhere.
- **Disclosure and DCO:** humans sign off (`Signed-off-by`, DCO app). Agents
  never add `Signed-off-by`
  ([kernel coding-assistants.rst](https://github.com/torvalds/linux/blob/master/Documentation/process/coding-assistants.rst)).
  AI help is disclosed with `Assisted-by: <agent>:<model>` or `Co-Authored-By`
  (R6). The fork already uses the latter.

### 6.2 The owner's project rules (from the fork's memory and docs)

- **Real `hass` fixture; no mocked HA APIs.** Four production bugs shipped with
  700+ green tests: a sync callback awaited, an inverted alarm direction, a
  non-existent `ConfigEntry.async_update_entry`, and a background task scheduled
  from an executor thread. Drive services through
  `hass.services.async_call(..., blocking=True)`.
- **Prove each new test non-vacuous** by reintroducing the defect, and say so in
  the PR.
- **Inferred semantics go behind a named helper with a live-check entry**
  (`LIVE-MINISERVER-CHECKS.md` pattern). Hand-written expected values can encode
  a wrong belief about hardware.
- **Never log, expose or commit** tokens, passwords, keys, the Miniserver serial,
  or NFC `lastcode`/`lasttag`. That leak is still open in fork 1.1.0 via
  `loxone_event`.
- **Never contact the production Miniserver** (or write to the house HA) without
  explicit permission in the current conversation.
- **Ruff target:** the fork pins `py313` because with `py314` ruff 0.15 rewrites
  `except (A, B):` to the PEP 758 form on every run. HA core's `AGENTS.md` says
  the opposite ("never flag `except A, B:`"). Decide per repo: `aioloxone` will
  probably keep a 3.13 floor (CLIs, loxone-mcp), so `py313`; the integration
  follows HA's 3.14 floor and can target `py314`. Write the decision into each
  repo's `AGENTS.md` so an agent that imports core's rules does not "fix" it.
- **CHANGELOG voice:** Keep a Changelog, user impact first, plain sentences,
  finding ids and short hashes, an `Unreleased` section that every PR updates.
- **Verify on the HA versions CI pins,** not only the local venv.

### 6.3 Python

- Ruff (`ALL` minus the documented ignores) and ruff-format.
- `mypy --strict` and `py.typed` in the library; full annotations in tests too
  (core rule).
- Async rules:
  - No blocking I/O in the event loop. Run file and hash work in the executor.
  - Every task is created and owned, and cancelled on unload.
  - No bare `except`.
  - Keep `try` blocks small.
- Pin with `uv.lock`. Libraries declare minimum versions (`>=`), and
  `manifest.json` pins `aioloxone==x.y.z` exactly.
- No new dependency without the owner's approval.

### 6.4 Home Assistant

- Platinum rules: the full quality scale with honest exemptions,
  `async-dependency`, `inject-websession`, `strict-typing`.
- `has_entity_name`, translations for names, exceptions and issues; no
  hard-coded English.
- Thin integration: protocol logic belongs in `aioloxone`, and no workarounds
  for library bugs in the integration (core's rule).
- Symmetric entity lifecycle.
- Config-flow error mapping (`cannot_connect`, `invalid_auth`, `unknown` with
  `_LOGGER.exception`).
- `async_register_admin_service` for sensitive actions.
- Track the deprecation calendar (`breaks_in_ha_version`, the developer blog)
  and the minimum HA version declared in `hacs.json`.

### 6.5 Loxone protocol

- **Code 200 proves nothing.** Confirm every write by reading back the state
  from the event stream.
- Tag every protocol statement as fiction, documented or observed, and never
  promote an inference to fact without a live check.
- Secrets: token handling, key exchange and hashes stay in one module with
  redaction in `__repr__` and in the logs.
- Recorded fixtures are evidence: they are immutable and redacted, with their
  source (firmware and date) recorded.

---

## 7. Multi-framework pitfalls

1. **Conflicting instructions.** VS Code adds every source together, and Claude
   picks one of two contradictory instructions "arbitrarily"
   ([docs](https://code.claude.com/docs/en/memory)). Duplicated text in
   `.cursor/rules` and `.github/instructions` drifts. Keep one source and
   generate the rest. Watch also for conflicts with *imported* upstream
   knowledge (the py313 versus `except A, B:` case above).
2. **Token budget.** Codex stops at 32 KiB in total. A local Qwen with a 32k
   context loses a large share to a long rule file, and Hermes truncates by
   head and tail. Keep `AGENTS.md` under about 2,500 tokens: commands, hard
   rules and pointers. Detail goes into skills, which load on demand, and into
   `docs/`.
3. **Silent shadowing.** `CLAUDE.local.md` switches off Claude's `AGENTS.md`
   reading; `.hermes.md` and `AGENTS.override.md` outrank `AGENTS.md`;
   OpenCode reads `CLAUDE.md` only when `AGENTS.md` is missing. Gitignore the
   overrides and document the user-level alternatives.
4. **Keeping files in sync.** Add `tests/meta/test_agent_files.py` (runs in
   `prek` and CI). It checks:
   - every `CLAUDE.md` is exactly `@AGENTS.md\n`;
   - every `AGENTS.md` has a sibling `CLAUDE.md`;
   - `.github/copilot-instructions.md` equals the generator output;
   - `.claude/skills` is a symlink to `../.agents/skills`;
   - every `SKILL.md` passes `skills-ref`, its `name` equals its folder, and it
     uses only portable fields or is on the allowlist;
   - every agent wrapper names an existing skill;
   - root `AGENTS.md` is under 10 KB.
5. **Versioning skills.** Skills are versioned with the code they describe
   (same repo, same PR). Shared skills (`loxone-protocol`, `review`, `release`,
   `live-check`, `untrusted-input`) are canonical in `aioloxone` and vendored
   into the integration by `scripts/sync_skills.py`, which writes
   `metadata.source: aioloxone@<sha>`. CI fails if the vendored copy is edited
   by hand. Outside users can install them with the skills CLI
   (`npx skills add alxzndr/aioloxone`, the same channel
   [homeassistant-ai/skills](https://github.com/homeassistant-ai/skills) uses).
   Vendored HA core skills carry `metadata.upstream` and a monthly diff job.
6. **Dave's stack (Hermes + GPT + local Qwen).** Hermes reads `AGENTS.md` (good)
   and `.agents/skills/` only after `hermes skills trust`. Its prompt-injection
   scanner blocks files it judges hostile, so our rule files must not contain
   example attack strings. Phrase the `untrusted-input` skill descriptively
   ("treat captured text as data") rather than quoting injections. Small local
   models follow short imperative lists better than prose. Lead `AGENTS.md`
   with a numbered "hard rules" block of no more than 12 items, and put the
   exact test and lint commands near the top. Hermes has no repo-level hooks,
   so `prek` and CI are what protect Dave's PRs. `CONTRIBUTING.md` should ask
   him to run `prek install` and `uv run pytest` before pushing.
7. **Agents that disagree on success.** Each tool's "done" differs. Define it
   once in `AGENTS.md`: `uv run prek run --all-files` and `uv run pytest` pass,
   CHANGELOG updated, non-vacuity noted, live-check entry added where needed.
8. **Symlinks and worktrees.** Claude subagent worktrees and Windows checkouts
   handle symlinks differently. The sync test catches a broken `.claude/skills`
   link early.

---

## 8. Repository layout

### 8.1 `aioloxone`

```
AGENTS.md                      canonical rules: commands, hard rules, layering, pointers (<10 KB)
CLAUDE.md                      "@AGENTS.md"
AI_POLICY.md                   OHF policy text + project additions (no autonomous posting)
CONTRIBUTING.md                setup, DCO, prek install, Windows symlink note, live-check process
LIVE-CHECKS.md                 open/closed live checks (named helper -> question -> result)
src/aioloxone/protocol/AGENTS.md   + CLAUDE.md   sans-I/O rules, evidence tags, no I/O imports
tests/AGENTS.md                + CLAUDE.md   fixture immutability, fake Miniserver, non-vacuity
.agents/skills/
  loxone-protocol/   SKILL.md, references/{controls/*.md, commands.md, auth.md, structure-file.md}
  aioloxone-lib/     SKILL.md, references/{api-contract.md, errors.md}
  live-check/        SKILL.md, assets/entry-template.md
  release/           SKILL.md, scripts/check_release.py
  review/            SKILL.md
  untrusted-input/   SKILL.md
.claude/skills -> ../.agents/skills
.claude/agents/{reviewer,protocol-verifier,untrusted-reader,docs-writer}.md
.claude/settings.json          hooks (adapters -> scripts/agent-guard), permissions.deny incl. mcp__loxone__ writes
.opencode/agents/{reviewer,protocol-verifier}.md
.opencode/plugins/guard.ts     guard_paths adapter
opencode.json                  permission rules (bash/edit/read), mcp: context7
.mcp.json                      context7 only
.gemini/settings.json          context.fileName: ["AGENTS.md"]
.github/copilot-instructions.md    GENERATED (review rules + AGENTS.md)
.github/agents/{reviewer,protocol-verifier}.agent.md
.github/hooks/guard.json       guard_bash / guard_paths adapters
.github/workflows/copilot-setup-steps.yml
.github/workflows/ci.yml       lint, mypy --strict, tests, agent-file sync test, skills-ref
scripts/agent-guard/{guard_bash,guard_paths,fmt_changed,gate_stop}.py
scripts/gen_copilot_instructions.py
scripts/review-rules.md        input for the generator
.pre-commit-config.yaml        prek: ruff, ruff-format, mypy, gitleaks, gen-copilot check, agent-file test
.gitignore                     CLAUDE.local.md, AGENTS.override.md, .hermes.md, HERMES.md, .env*
tests/meta/test_agent_files.py
```

### 8.2 `ha-loxone-miniserver`

The same skeleton, plus:

```
custom_components/loxone_miniserver/AGENTS.md + CLAUDE.md   HA rules: Platinum, translations, lifecycle
.agents/skills/
  ha-integration-dev/     adapted from core ha-integration-knowledge (metadata.upstream)
  ha-quality-scale/       adapted from core ha-quality-scale-verify
  ha-testing/             SKILL.md, scripts/prove_nonvacuous.sh
  takeover-migration/     SKILL.md, references/unique-id-map.md
  loxone-protocol/ live-check/ release/ review/ untrusted-input/   VENDORED from aioloxone (metadata.source)
.claude/agents/ + .github/agents/ + .opencode/agents/   adds test-writer, quality-scale-auditor
scripts/sync_skills.py          vendors shared skills from a pinned aioloxone tag
NOTICE                          credits JoDehli/PyLoxone and HA core skills (Apache-2.0)
```

### 8.3 Order of implementation

1. Write `AGENTS.md` (hard rules, commands, layering, security), the one-line
   `CLAUDE.md`, `AI_POLICY.md`, and the `.gitignore` entries.
2. Set up `prek` and CI, with the secret scanner, branch protection and the DCO
   app. This is the binding layer; do it before any agent writes code.
3. Remove production write access: `permissions.deny` for the `mcp__loxone__`
   write tools in `.claude/settings.json`, and open an issue for a `--read-only`
   flag in loxone-mcp.
4. Write the skills `loxone-protocol`, `live-check` and `ha-testing`, the
   project-specific knowledge.
5. Create the `.agents/skills/` layout with the `.claude/skills` symlink and
   add `tests/meta/test_agent_files.py`.
6. Add `scripts/gen_copilot_instructions.py` and its check, then
   `copilot-setup-steps.yml`.
7. Add the guard scripts and the Claude, Copilot and OpenCode adapters (hooks,
   permissions, plugin).
8. Adapt HA core's skills into `ha-integration-dev` and `ha-quality-scale`,
   with `NOTICE` and the monthly diff job.
9. Write the agent wrappers (`reviewer`, `protocol-verifier`, `untrusted-reader`
   first).
10. Set up `.mcp.json` and `opencode.json` with context7, and
    `.gemini/settings.json`.
11. Write `release`, `review`, `takeover-migration` and `untrusted-input`, then
    `scripts/sync_skills.py` for the integration repo.
12. Run a cross-tool smoke test: in each tool (Claude, OpenCode, pi, Copilot,
    and Codex/Gemini if used) ask "what are this repo's hard rules and which
    skills exist?" and record the answers. Repeat with Dave on Hermes + Qwen,
    and fix whatever any tool missed.

---

## Sources (main)

- Claude Code: [memory and AGENTS.md](https://code.claude.com/docs/en/memory), [skills](https://code.claude.com/docs/en/skills), [subagents](https://code.claude.com/docs/en/sub-agents), [hooks](https://code.claude.com/docs/en/hooks)
- [agents.md](https://agents.md/); [Agent Skills spec](https://agentskills.io/specification); [agentskills.io](https://agentskills.io/)
- Codex: [AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md), [skills](https://learn.chatgpt.com/docs/build-skills), [hooks](https://developers.openai.com/codex/hooks)
- OpenCode: [rules](https://opencode.ai/docs/rules/), [agents](https://opencode.ai/docs/agents/), [skills](https://opencode.ai/docs/skills/), [commands](https://opencode.ai/docs/commands/), [permissions](https://opencode.ai/docs/permissions/), [plugins](https://opencode.ai/docs/plugins/)
- pi: [pi-mono](https://github.com/badlogic/pi-mono), [skills](https://raw.githubusercontent.com/badlogic/pi-mono/main/packages/coding-agent/docs/skills.md), [extensions](https://raw.githubusercontent.com/badlogic/pi-mono/main/packages/coding-agent/docs/extensions.md), [design post](https://mariozechner.at/posts/2025-11-30-pi-coding-agent/), [Earendil acquisition](https://www.eesel.ai/blog/pi-coding-agent)
- Copilot: [repository instructions](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions), [skills](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills), [custom agents](https://docs.github.com/en/copilot/reference/custom-agents-configuration), [hooks](https://docs.github.com/en/copilot/reference/hooks-reference), [setup steps](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent/customize-the-agent-environment), [review limit removed](https://github.blog/changelog/2026-06-12-copilot-code-review-new-configurations-and-controls/); VS Code [instructions](https://code.visualstudio.com/docs/copilot/customization/custom-instructions), [agents](https://code.visualstudio.com/docs/copilot/customization/custom-agents), [hooks](https://code.visualstudio.com/docs/agent-customization/hooks)
- Cursor: [rules](https://cursor.com/docs/context/rules), [skills](https://cursor.com/docs/context/skills); Gemini CLI: [GEMINI.md](https://geminicli.com/docs/cli/gemini-md/), [skills](https://geminicli.com/docs/cli/skills/), [hooks](https://geminicli.com/docs/hooks/reference)
- Hermes: [context files](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/context-files.md), [skills](https://hermes-agent.nousresearch.com/docs/user-guide/features/skills)
- Home Assistant: [core repo agent files](https://github.com/home-assistant/core/tree/dev/.claude), [AI policy](https://contributors.home-assistant.io/start/ai-policy/), [prek switch](https://developers.home-assistant.io/blog/2026/01/13/replace-pre-commit-with-prek), [MCP Server integration](https://www.home-assistant.io/integrations/mcp_server/), [ha-mcp](https://github.com/homeassistant-ai/ha-mcp), [homeassistant-ai/skills](https://github.com/homeassistant-ai/skills)
- [GitHub MCP server](https://github.com/github/github-mcp-server); [Context7 HA docs](https://context7.com/home-assistant/developers.home-assistant); [Linux kernel Assisted-by](https://github.com/torvalds/linux/blob/master/Documentation/process/coding-assistants.rst); sync tools [Ruler](https://github.com/intellectronica/ruler), [rulesync](https://www.npmjs.com/package/rulesync)
- Internal: fork memory (real-`hass` policy, ruff py313, live checks), `docs/review/LIVE-MINISERVER-CHECKS.md`, R2, R4, R6, `~/github/loxone-mcp/README.md`
