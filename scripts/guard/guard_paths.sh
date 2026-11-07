#!/usr/bin/env bash
# PreToolUse guard for file tools. Claude Code runs it for
# "Edit|Write|MultiEdit|NotebookEdit|Read|Grep|Glob" (WP-F.2 added the read tools:
# a clean-room run is about what an agent *sees*, and the read tools never reached
# this guard at all); Copilot runs it for every call that carries a path; OpenCode's
# plugin routes bash, shell, edit, write, patch, read, grep, glob and list here.
# Claude’s mcp__.* matcher joins the file tools for the R.3 window (WP-G.1, finding
# G-8): an MCP tool carries its target under path, file_path or url, and it is judged
# here like any other tool’s — under CLEAN_ROOM every file:// URL is a denial too.
# Denies edits to protected or generated files, content that looks like a secret,
# and — with CLEAN_ROOM=1 — any path a clean-room run may not look at.
#
# The rules live in _policy.py (WP-F.2). This adapter only reads the payload: each
# target path is judged relative to its own git worktree, so a session started in
# a parent directory or in a sibling lane worktree enforces the same rules as one
# started in the checkout itself (finding L-2). A call that names no path and no
# search pattern is allowed here and judged by guard_bash.sh instead.
set -uo pipefail
# shellcheck source=scripts/guard/_lib.sh
source "$(dirname "$0")/_lib.sh"

GUARD_CONTENT="$(guard_field content)" GUARD_OLD="$(guard_field old)" guard_policy path
