# shellcheck shell=bash
# Shared helpers for the agent guard adapters in scripts/guard/.
#
# Each guard reads one JSON tool-call payload on stdin and exits 0 (allow) or
# 2 (deny, reason on stderr and as a JSON permissionDecision on stdout). The
# payload shapes differ per tool; guard_field normalises them:
#   Claude Code: {"tool_name": ..., "tool_input": {...}, "stop_hook_active": ...}
#   Copilot:     {"toolName": ..., "toolArgs": "<json string>"}
#   OpenCode:    the plugin in .opencode/plugins/guard.ts sends {"tool": ..., "args": {...}}
# These scripts are a convenience layer. The binding gates are prek, CI,
# branch protection, CODEOWNERS and the DCO check.

GUARD_PAYLOAD="$(cat)"
export GUARD_PAYLOAD

GUARD_ROOT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
export GUARD_ROOT

# guard_field tool|command|path|content|old|stop_active
guard_field() {
    python3 - "$1" <<'PY'
import json
import os
import sys

want = sys.argv[1]
try:
    data = json.loads(os.environ.get("GUARD_PAYLOAD") or "{}")
except ValueError:
    data = {}
args = data.get("tool_input")
if args is None:
    args = data.get("toolArgs", data.get("args", {}))
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {}
if not isinstance(args, dict):
    args = {}
tool = data.get("tool_name") or data.get("toolName") or data.get("tool") or ""

def first(*keys):
    for key in keys:
        value = args.get(key)
        if isinstance(value, str) and value:
            return value
    return ""

if want == "tool":
    print(tool)
elif want == "command":
    print(first("command", "cmd", "script"))
elif want == "path":
    print(first("file_path", "filePath", "path", "notebook_path"))
elif want == "content":
    parts = [first("content"), first("new_string"), first("newString"), first("file_text"), first("new_str"), first("new_source")]
    for edit in args.get("edits") or []:
        if isinstance(edit, dict):
            parts.append(edit.get("new_string") or edit.get("newString") or "")
    print("\n".join(p for p in parts if p))
elif want == "old":
    print(first("old_string", "oldString", "old_str"))
elif want == "stop_active":
    print("1" if data.get("stop_hook_active") else "")
PY
}

# guard_deny "reason"  -> never returns
guard_deny() {
    python3 -c 'import json, sys; print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": sys.argv[1]}))' "$1"
    echo "BLOCKED by $(basename "$0"): $1" >&2
    exit 2
}
