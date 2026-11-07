"""Keep the coding-agent files honest.

AGENTS.md is the single source of the project rules. Every other agent file is
either generated from it, a one-line import of it, or a thin wrapper that names
skills. This test fails when any of them drifts. It needs no network and no
Home Assistant, and runs in prek (`agent-files-test`) and in CI (`agent-files`).
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import stat
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = REPO_ROOT / ".agents" / "skills"
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", ".mypy_cache", ".ruff_cache", ".pytest_cache", "build", "dist"}

# The skills this repository must ship (folder names). Shared skills are
# canonical in aioloxone and vendored byte-identically into the integration.
EXPECTED_SKILLS = {
    "aioloxone-lib",
    "loxone-protocol",
    "live-check",
    "release",
    "review",
    "untrusted-input",
}

AGENTS_MAX_BYTES = 10 * 1024
MAX_HARD_RULES = 12
PORTABLE_FIELDS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
# Claude-only frontmatter fields, allowed per skill (other tools ignore them).
FIELD_ALLOWLIST = {"release": {"disable-model-invocation"}}
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
LINK_RE = re.compile(r"\]\(((?!https?://|#|mailto:)[^)\s]+)\)")
OVERRIDE_FILES = ("CLAUDE.local.md", "AGENTS.override.md", ".hermes.md")
LOXONE_WRITE_TOOLS = (
    "mcp__loxone__set_light",
    "mcp__loxone__set_blinds",
    "mcp__loxone__set_switch",
    "mcp__loxone__activate_scene",
    "mcp__loxone__control_gate",
)

# --- guard hook parity (WP-F.2, finding L-3) -----------------------------------
# The guards are a convenience layer, but they are the layer an agent notices, and
# there are three independent descriptions of when they run: Claude's matcher regexes
# in .claude/settings.json, OpenCode's tool map in .opencode/plugins/guard.ts and
# Copilot's matcher-less entry in .github/hooks/guard.json. Nothing but this test
# keeps them in step, and finding L-3 was exactly that drift: OpenCode's map named the
# shell and edit tools only and Claude's matcher named the four edit tools only, so
# every read-path rule in scripts/guard/ was edit-only in practice while looking
# enforced in three places at once.
#
# A capability is the set of tool names that mean the same thing in a host. Names
# differ per host — which is why parity is judged by capability, never by name — and
# each capability names the guard it is supposed to reach.
GUARD_CAPABILITIES: dict[str, dict[str, frozenset[str]]] = {
    "command": {
        "claude": frozenset({"Bash"}),
        "opencode": frozenset({"bash", "shell"}),
    },
    "write": {
        "claude": frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"}),
        "opencode": frozenset({"edit", "write", "patch"}),
    },
    "read": {
        "claude": frozenset({"Read", "Grep", "Glob"}),
        "opencode": frozenset({"read", "grep", "glob", "list"}),
    },
}
GUARD_FOR_CAPABILITY = {"command": "guard_bash.sh", "write": "guard_paths.sh", "read": "guard_paths.sh"}
OWNER_PATCH_DIR = REPO_ROOT / "docs" / "provenance" / "owner-patches"


def _walk(name: str) -> list[Path]:
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(REPO_ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        if name in filenames:
            found.append(Path(dirpath) / name)
    return sorted(found)


def _load_generator() -> ModuleType:
    path = REPO_ROOT / "scripts" / "sync-agent-files.py"
    spec = importlib.util.spec_from_file_location("sync_agent_files", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _frontmatter(text: str) -> tuple[dict[str, str | dict[str, str]], str]:
    """Parse the small YAML subset skill and agent frontmatter uses.

    Supports `key: value` lines and one level of nested `key:` maps. Anything
    else is a test failure, which keeps the frontmatter simple enough for every
    tool's parser.
    """
    assert text.startswith("---\n"), "file must start with a '---' frontmatter block"
    end = text.index("\n---\n", 4)
    block, body = text[4:end], text[end + 5 :]
    data: dict[str, str | dict[str, str]] = {}
    current: dict[str, str] | None = None
    for line in block.splitlines():
        if not line.strip():
            continue
        if line.startswith(("  ", "\t")):
            assert current is not None, f"indented line without a parent key: {line!r}"
            key, sep, value = line.strip().partition(":")
            assert sep, f"not a key: value line: {line!r}"
            current[key.strip()] = value.strip().strip("\"'")
            continue
        key, sep, value = line.partition(":")
        assert sep, f"not a key: value line: {line!r}"
        key, value = key.strip(), value.strip()
        if value:
            data[key] = value.strip("\"'")
            current = None
        else:
            current = {}
            data[key] = current
    return data, body


def _skill_dirs() -> list[Path]:
    return sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())


def test_every_claude_md_is_exactly_the_import() -> None:
    claude_files = _walk("CLAUDE.md")
    assert claude_files, "the root CLAUDE.md is missing"
    for path in claude_files:
        assert not path.is_symlink(), f"{path} must be a regular file, not a symlink"
        assert path.read_text(encoding="utf-8") == "@AGENTS.md\n", f"{path} must contain exactly '@AGENTS.md'"


def test_every_agents_md_has_a_sibling_claude_md() -> None:
    for agents in _walk("AGENTS.md"):
        assert agents.with_name("CLAUDE.md").is_file(), f"{agents} has no sibling CLAUDE.md"


def test_copilot_instructions_match_the_generator() -> None:
    generator = _load_generator()
    path = REPO_ROOT / ".github" / "copilot-instructions.md"
    content = path.read_text(encoding="utf-8")
    assert content.splitlines()[0].startswith("<!-- GENERATED by scripts/sync-agent-files.py")
    assert content == generator.render_copilot_instructions(REPO_ROOT), (
        "copilot-instructions.md is stale: run `uv run python scripts/sync-agent-files.py`"
    )


def test_generator_reports_nothing_stale() -> None:
    assert _load_generator().find_problems(REPO_ROOT) == []


def test_agents_md_is_small_and_starts_with_hard_rules() -> None:
    path = REPO_ROOT / "AGENTS.md"
    raw = path.read_bytes()
    assert len(raw) <= AGENTS_MAX_BYTES, f"AGENTS.md is {len(raw)} bytes; the limit is {AGENTS_MAX_BYTES}"
    lines = raw.decode("utf-8").splitlines()
    assert lines[0].startswith("# "), "AGENTS.md must open with its title"
    rest = [line for line in lines[1:] if line.strip()]
    assert rest[0] == "## Hard rules", "the first section after the title must be '## Hard rules'"
    section: list[str] = []
    for line in rest[1:]:
        if line.startswith("## "):
            break
        section.append(line)
    numbers = [int(m.group(1)) for line in section if (m := re.match(r"^(\d+)\. \S", line))]
    assert numbers, "the hard rules must be a numbered list"
    assert numbers == list(range(1, len(numbers) + 1)), f"hard rules must be numbered 1..n, got {numbers}"
    assert len(numbers) <= MAX_HARD_RULES, f"{len(numbers)} hard rules; at most {MAX_HARD_RULES}"


def test_expected_skills_are_present() -> None:
    assert {p.name for p in _skill_dirs()} == EXPECTED_SKILLS


@pytest.mark.parametrize("skill", sorted(EXPECTED_SKILLS))
def test_skill_frontmatter_and_links(skill: str) -> None:
    skill_dir = SKILLS_DIR / skill
    skill_md = skill_dir / "SKILL.md"
    assert skill_md.is_file(), f"{skill_dir} has no SKILL.md"
    text = skill_md.read_text(encoding="utf-8")
    data, body = _frontmatter(text)

    unknown = set(data) - PORTABLE_FIELDS - FIELD_ALLOWLIST.get(skill, set())
    assert not unknown, f"{skill}: non-portable frontmatter fields {sorted(unknown)}"
    name = data.get("name")
    assert name == skill, f"{skill}: name {name!r} must equal the folder name"
    assert isinstance(name, str)
    assert len(name) <= 64
    assert NAME_RE.match(name), f"{skill}: name must be lowercase words joined by hyphens"
    description = data.get("description")
    assert isinstance(description, str)
    assert 20 <= len(description) <= 1024, f"{skill}: description must be 20-1024 characters"
    metadata = data.get("metadata", {})
    assert isinstance(metadata, dict), f"{skill}: metadata must be a map of strings"

    assert len(text.splitlines()) <= 500, f"{skill}: SKILL.md over 500 lines; move detail to reference/"
    for target in LINK_RE.findall(body):
        resolved = (skill_dir / target.split("#", 1)[0]).resolve()
        assert resolved.exists(), f"{skill}: SKILL.md links to missing {target}"
    for extra in skill_dir.rglob("*.md"):
        if extra.name == "SKILL.md":
            continue
        for target in LINK_RE.findall(extra.read_text(encoding="utf-8")):
            resolved = (extra.parent / target.split("#", 1)[0]).resolve()
            assert resolved.exists(), f"{extra.relative_to(REPO_ROOT)} links to missing {target}"


def test_claude_skills_is_a_symlink_to_agents_skills() -> None:
    link = REPO_ROOT / ".claude" / "skills"
    assert link.is_symlink(), ".claude/skills must be a symlink (git config core.symlinks true on Windows)"
    assert os.readlink(link) == "../.agents/skills"
    assert link.resolve() == SKILLS_DIR.resolve()


def test_agent_wrappers_name_existing_skills() -> None:
    skills = {p.name for p in _skill_dirs()}
    referenced: dict[str, set[str]] = {}

    for path in sorted((REPO_ROOT / ".claude" / "agents").glob("*.md")):
        data, body = _frontmatter(path.read_text(encoding="utf-8"))
        assert data.get("name") == path.stem, f"{path}: name must equal the file name"
        assert data.get("description"), f"{path}: description is required"
        assert data.get("model") in {"opus", "sonnet", "haiku"}, f"{path}: set model explicitly, never inherit"
        listed = data.get("skills", "")
        assert isinstance(listed, str)
        names = {s.strip() for s in listed.strip("[]").split(",") if s.strip()}
        assert names, f"{path}: list the skills the agent loads"
        referenced[str(path.relative_to(REPO_ROOT))] = names | set(re.findall(r"\.agents/skills/([a-z0-9-]+)/", body))

    for path in sorted((REPO_ROOT / ".github" / "agents").glob("*.agent.md")):
        data, body = _frontmatter(path.read_text(encoding="utf-8"))
        assert data.get("description"), f"{path}: description is required"
        names = set(re.findall(r"\.agents/skills/([a-z0-9-]+)/", body))
        assert names, f"{path}: the body must point at at least one skill"
        referenced[str(path.relative_to(REPO_ROOT))] = names

    config = json.loads((REPO_ROOT / "opencode.json").read_text(encoding="utf-8"))
    for agent_name, agent in config.get("agent", {}).items():
        names = set(re.findall(r"skills? `([a-z0-9-]+)`", agent["prompt"]))
        names |= set(re.findall(r"`([a-z0-9-]+)`", agent["prompt"])) & skills
        assert names, f"opencode.json agent {agent_name}: the prompt must name a skill"
        referenced[f"opencode.json:{agent_name}"] = names

    assert referenced, "no agent wrappers found"
    for where, names in referenced.items():
        missing = names - skills
        assert not missing, f"{where} names skills that do not exist: {sorted(missing)}"


def test_override_files_are_gitignored() -> None:
    lines = {line.strip() for line in (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()}
    for name in OVERRIDE_FILES:
        assert name in lines, f".gitignore must list {name}"


def test_gemini_reads_agents_md() -> None:
    settings = json.loads((REPO_ROOT / ".gemini" / "settings.json").read_text(encoding="utf-8"))
    assert "AGENTS.md" in settings["context"]["fileName"]


def test_claude_settings_deny_production_writes_and_wire_existing_guards() -> None:
    settings = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    deny = set(settings["permissions"]["deny"])
    for tool in LOXONE_WRITE_TOOLS:
        assert tool in deny, f".claude/settings.json must deny {tool}"
    commands = [hook["command"] for groups in settings["hooks"].values() for group in groups for hook in group["hooks"]]
    assert commands
    for command in commands:
        wrapper = re.search(r"scripts/guard/[A-Za-z0-9_]+\.sh", command)
        assert wrapper, f"hook command does not call a guard script: {command}"
        chain = [wrapper.group(0)]
        guard = _claude_guard_for_command(command)
        assert guard, f"hook command resolves through the wrapper but execs no guard: {command}"
        if guard != wrapper.group(0).removeprefix("scripts/guard/"):
            chain.append(f"scripts/guard/{guard}")
        for rel in chain:
            script = REPO_ROOT / rel
            assert script.is_file(), f"{script} is missing"
            assert script.stat().st_mode & stat.S_IXUSR, f"{script} is not executable"


# --- guard hook parity (WP-F.2, finding L-3) -----------------------------------


def _claude_guard_tools(settings_text: str) -> dict[str, set[str]]:
    """`{guard script: tool names Claude routes to it}` from a settings.json body.

    Only PreToolUse matchers count: they decide which tool calls reach a guard, and
    a matcher is a regex over the tool name (`"Edit|Write|Read"`), so a tool is
    covered when the matcher matches its name. The guard a command reaches is read by
    :func:`_claude_guard_for_command`, which knows patch 22's `exec "$p" <guard>.sh`
    wrapper: counting the wrapper itself would report every capability as unrouted.
    """
    settings = json.loads(settings_text)
    covered: dict[str, set[str]] = {}
    for group in settings["hooks"].get("PreToolUse", []):
        matcher = re.compile(group.get("matcher", ""))
        for hook in group["hooks"]:
            guard = _claude_guard_for_command(hook["command"])
            if guard is None:
                continue
            names = covered.setdefault(guard, set())
            for capability, per_host in GUARD_CAPABILITIES.items():
                del capability
                names.update(name for name in per_host["claude"] if matcher.fullmatch(name))
    return covered


def _opencode_guard_tools(plugin_text: str) -> dict[str, set[str]]:
    """`{guard script: tool names the OpenCode plugin routes to it}` from guard.ts.

    The plugin holds one literal map, shared by its 1.x and 2.x entry points, so the
    map *is* the hook configuration for that host.
    """
    block = re.search(r"(?s)const GUARDS: Record<string, string> = \{(.*?)\n\}", plugin_text)
    assert block, ".opencode/plugins/guard.ts must define a GUARDS map"
    covered: dict[str, set[str]] = {}
    for tool, script in re.findall(r'(?m)^\s*(\w+):\s*"scripts/guard/([A-Za-z0-9_]+\.sh)"', block.group(1)):
        covered.setdefault(script, set()).add(tool)
    return covered


def _copilot_covers_all_tools() -> bool:
    """Copilot's hook file has no matcher: it runs the guards for every tool call.

    That is the one host that cannot drift into an edit-only hole, so the parity
    rule below is "at least this host covers", never "exactly".
    """
    hooks = json.loads((REPO_ROOT / ".github" / "hooks" / "guard.json").read_text(encoding="utf-8"))
    guards = set()
    for entry in hooks["hooks"]["preToolUse"]:
        found = re.search(r"scripts/guard/([A-Za-z0-9_]+\.sh)", entry.get("bash", ""))
        if found is not None:
            guards.add(found.group(1))
    return {GUARD_FOR_CAPABILITY[c] for c in GUARD_CAPABILITIES} <= guards


# --- the two shapes a Claude hook command can take (WP-H.5, owner patch 22) -----
# Before patch 22 the hook embedded the guard path in shell-double quotes, so the
# guard's own path was the text of the command. Patch 22 wrapped every hook in
# scripts/guard/hook.sh, which fails closed (`[ -x "$p" ] || exit 2`, never the 127 a
# missing command returns — finding A-5) and then `exec`s the guard. The command now
# names the *wrapper*, and the wrapper is not a guard: the guard is the last argument
# of `exec "$p"`. Reading the wrapper as the guard would report every capability as
# unrouted on this host while the guards were in fact running.
GUARD_PATH_RE = re.compile(r"scripts/guard/([A-Za-z0-9_]+\.sh)")
#: The tail of the wrapper: `exec "$p" <guard>.sh`, optionally inside the closing
#: single quote of the `/bin/sh -c '…'` the host hands to a shell.
GUARD_EXEC_RE = re.compile(r'"\$p"\s+([A-Za-z0-9_]+\.sh)\s*\'?\s*$')
#: Patch 22's fail-closed wrapper. It reaches a guard; it is not one.
HOOK_WRAPPER = "hook.sh"


def _claude_guard_for_command(command: str) -> str | None:
    """The guard script one `.claude/settings.json` hook command actually reaches.

    Two forms ship. The direct form names ``scripts/guard/<guard>.sh`` itself. The
    patch-22 wrapper resolves ``scripts/guard/hook.sh`` and ends in
    `exec "$p" <guard>.sh`, so the guard is that last argument. A command that names
    only the wrapper — an `exec "$p"` with no guard, or a wrapper whose exec is
    rewritten to run the wrapper again — reaches no guard and answers None, which is
    what makes the parity rule below fail on a broken chain instead of shrugging.
    """
    wrapper = re.search(r"scripts/guard/([A-Za-z0-9_]+\.sh)", command)
    if wrapper is not None and wrapper.group(1) == HOOK_WRAPPER:
        guard = GUARD_EXEC_RE.search(command)
        return guard.group(1) if guard is not None else None
    return wrapper.group(1) if wrapper is not None else None


GUARD_TABLE_KEY = {"Claude": "claude", "OpenCode": "opencode"}


def _covered(host: str, capability: str, table: dict[str, set[str]]) -> bool:
    """Whether a host routes at least one of a capability's tools to the guard for it."""
    names = GUARD_CAPABILITIES[capability][GUARD_TABLE_KEY[host]]
    return bool(names & table.get(GUARD_FOR_CAPABILITY[capability], set()))


def _parity_issues(label: str, settings_text: str, plugin_text: str) -> list[str]:
    """Every capability one host reaches and the other does not.

    Capability-level, not name-level: the tool names differ per host by design, and a
    capability neither host wires up (read, until patch 07) is a shared gap rather than
    a disagreement — the gap is what the second test measures.
    """
    tables = {"Claude": _claude_guard_tools(settings_text), "OpenCode": _opencode_guard_tools(plugin_text)}
    issues: list[str] = []
    for capability in GUARD_CAPABILITIES:
        reach = {host: _covered(host, capability, table) for host, table in tables.items()}
        if reach["Claude"] == reach["OpenCode"]:
            continue
        reached = ", ".join(sorted(host for host, on in reach.items() if on))
        missed = ", ".join(sorted(host for host, on in reach.items() if not on))
        guard = GUARD_FOR_CAPABILITY[capability]
        issues.append(f"{label}: {reached} routes the {capability} tools to {guard} and {missed} does not")
    return issues


def _capability_gaps(label: str, settings_text: str, plugin_text: str) -> list[str]:
    """Capabilities a host does not reach at all — the edit-only hole of finding L-3."""
    tables = {"Claude": _claude_guard_tools(settings_text), "OpenCode": _opencode_guard_tools(plugin_text)}
    return [
        f"{label}: {host} never routes the {capability} tools to {GUARD_FOR_CAPABILITY[capability]}"
        for capability in GUARD_CAPABILITIES
        for host, table in tables.items()
        if not _covered(host, capability, table)
    ]


def _find_lines(lines: list[str], needle: list[str], from_index: int) -> int:
    """Where `needle` next appears in `lines`, at or after `from_index`; -1 when it does not."""
    stop = len(lines) - len(needle) + 1
    return next((i for i in range(from_index, stop) if lines[i : i + len(needle)] == needle), -1)


def _hunk_rows(hunk: str) -> list[str]:
    """The marked rows of one hunk body, in order.

    A hunk row that the repository's trailing-whitespace hook emptied — a blank
    context line stripped to nothing — is read back as a blank context line, the
    way `git apply` reads it (WP-F.2 report, section 6).
    """
    rows = []
    for raw in hunk.splitlines(keepends=True):
        line = f" {raw}" if raw in ("\n", "\r\n") else raw
        if line[:1] in {" ", "-", "+"}:
            rows.append(line)
    return rows


def _apply_hunk(
    lines: list[str], cursor: int, new_start: int, rows: list[str], source: tuple[Path, str]
) -> tuple[list[str], int]:
    """One hunk applied to `lines`; returns the file as it now stands and the next new-side cursor.

    `source` is `(patch, relative)`, used only to name the drift. Anchoring is the
    interesting part. Context is `-U1`, so a hunk's context line
    is often something every host config repeats (`      {`), and matching on it
    alone rewrites the wrong group. So a hunk is anchored on its whole old side -
    its context plus its removed lines, which is unique - and, like `git apply`,
    it is looked for at the line its `@@` header names before it is looked for
    anywhere else. When the old side is not there but the new side is, the file
    already holds this change (the owner applied the patch, or it was generated
    against exactly this state): applied is applied — move on, do not call it
    drift.
    """
    patch, relative = source
    old_side = [row[1:] for row in rows if row.startswith((" ", "-"))]
    new_side = [row[1:] for row in rows if row.startswith((" ", "+"))]
    if not old_side:  # a brand-new file: nothing to search for, all is added
        return new_side, 0
    lead = next((i for i, row in enumerate(rows) if not row.startswith(" ")), len(rows))
    # `cursor` follows the new-side line numbers, so it stays honest after a
    # hunk that added lines; `new_start - 1 - lead` is where this hunk starts
    # in the file as it stands now.
    want = max(cursor, new_start - 1 - lead)
    start = _find_lines(lines, old_side, want)
    if start < 0:
        start = _find_lines(lines, old_side, 0)
    if start < 0:
        applied = _find_lines(lines, new_side, want)
        if applied < 0:
            applied = _find_lines(lines, new_side, 0)
        if applied >= 0:
            return lines, applied + len(new_side)
        msg = f"{patch.name}: hunk text {old_side[0]!r} not found in {relative} (the patch drifted)"
        raise AssertionError(msg) from None
    at = start + lead  # where the hunk starts changing the file
    return [*lines[:at], *new_side[lead:], *lines[at + len(old_side) - lead :]], at + len(new_side) - lead


def _apply_patch_section(text: str, source: tuple[Path, str], section: str) -> str:
    """`text` with one patch's section for its file replayed over it, hunk by hunk."""
    lines = text.splitlines(keepends=True)
    cursor = 0
    for _old_start, new_start, hunk in re.findall(
        r"(?m)^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@.*?\n((?:(?!^@@ ).*\n?)+)", section
    ):
        lines, cursor = _apply_hunk(lines, cursor, int(new_start), _hunk_rows(hunk), source)
    return "".join(lines)


def _patched_text(patch_paths: list[Path], relative: str) -> str | None:
    """`relative` as the given owner patches would leave it, or None if they do not touch it.

    The patches are the deliverable of this branch: the guard config is only complete
    once they are applied, and nobody applies them here. Replaying them in memory lets
    the parity rule judge that state too, so the test can say "the shipped patch closes
    the gap", not only "the tree is fine today". The replay is byte-identical to
    `git apply` for every file the patches touch, which section 6 of the WP-F.2
    report proves; the anchoring rules that make it so live in `_apply_hunk`.
    """
    text: str | None = None
    for patch in patch_paths:
        body = patch.read_text(encoding="utf-8")
        section = re.search(
            rf"(?ms)^diff --git a/{re.escape(relative)} b/{re.escape(relative)}\n(.*?)(?=^diff --git |\Z)", body
        )
        if section is None:
            continue
        if text is None:
            origin = REPO_ROOT / relative
            text = origin.read_text(encoding="utf-8") if origin.is_file() else ""
        # A later patch looks from the top again: patches are written against each
        # other's output, but their hunks need not come in the same order.
        text = _apply_patch_section(text, (patch, relative), section.group(1))
    return text


def _owner_patches() -> list[Path]:
    if not OWNER_PATCH_DIR.is_dir():
        return []
    return sorted(OWNER_PATCH_DIR.glob("0[5-8]-*.patch"))


def test_guard_hooks_do_not_disagree_about_their_reach() -> None:
    """Where Claude and OpenCode both claim a capability, they must claim it wholly.

    Copilot is the floor, not a comparator: its hook file has no matcher, so it runs
    both guards for every tool call and cannot drift into an edit-only hole.

    Non-vacuous: give the Claude matcher `Edit|Write|MultiEdit|NotebookEdit` and the
    OpenCode map an extra `read: guard_paths.sh` entry, and this test names the tool
    Claude is missing. It passes on the committed tree because both hosts are missing
    the read tools in the same way - a shared gap, not a disagreement - and it is
    patch 07 that closes the gap, which the next test proves.
    """
    settings = (REPO_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8")
    plugin = (REPO_ROOT / ".opencode" / "plugins" / "guard.ts").read_text(encoding="utf-8")
    assert _copilot_covers_all_tools(), (
        ".github/hooks/guard.json must run both guards (it has no matcher, so it is the parity floor)"
    )
    assert _parity_issues("as committed", settings, plugin) == []


def test_owner_patches_close_the_read_capability_gap() -> None:
    """The state the WP-F.2 patches describe must reach the guards for all three capabilities.

    The patches are delivered, not applied — nobody applies them — so they are
    replayed in memory here (and the replay is byte-identical to `git apply`, which is
    proved in the WP-F.2 report). Without this test the parity rule above would bless
    the edit-only config forever.

    Non-vacuous the durable way: delete the `.claude/settings.json` section from patch
    `07` — or the `guard.ts` section, or the whole patch — and this test names the
    capability the package then fails to close. It keeps passing once the owner has
    applied the patches, because the replay treats an already-applied section as
    applied; a committed-tree-only assertion would have turned this gate red for every
    run after that first commit (review finding 2).
    """
    patches = _owner_patches()
    if not patches:
        pytest.skip("no owner patches in docs/provenance/owner-patches/")

    committed_settings = (REPO_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8")
    committed_plugin = (REPO_ROOT / ".opencode" / "plugins" / "guard.ts").read_text(encoding="utf-8")
    settings: str | None
    plugin: str | None
    if '"Edit(./.github/hooks/**)"' in committed_settings:
        # The owner has applied patch 07 (and later ones have built on it): the
        # committed configs are the state to judge, and replaying 05-08 over them again
        # would only measure how far later patches moved their context lines.
        settings, plugin = committed_settings, committed_plugin
    else:
        settings = _patched_text(patches, ".claude/settings.json")
        plugin = _patched_text(patches, ".opencode/plugins/guard.ts")
    assert settings is not None, "an owner patch must touch .claude/settings.json"
    assert plugin is not None, "an owner patch must touch .opencode/plugins/guard.ts"
    assert _capability_gaps("with the owner patches applied", settings, plugin) == []
    assert _parity_issues("with the owner patches applied", settings, plugin) == []
    # The patched configs are still the JSON the hooks load, and the guard scripts the
    # new denies point at still exist.
    json.loads(settings)
    for script in set(GUARD_FOR_CAPABILITY.values()):
        assert (REPO_ROOT / "scripts" / "guard" / script).is_file(), f"scripts/guard/{script} is missing"
