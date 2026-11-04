# shellcheck shell=bash
# Shared helpers for the agent guard adapters in scripts/guard/.
#
# Each guard reads one JSON tool-call payload on stdin and exits 0 (allow) or
# 2 (deny, reason on stderr and as a JSON permissionDecision on stdout). The
# payload shapes differ per tool; guard_field normalises them:
#   Claude Code: {"tool_name": ..., "tool_input": {...}, "stop_hook_active": ...}
#   Copilot:     {"toolName": ..., "toolArgs": "<json string>"}
#   OpenCode:    the plugin in .opencode/plugins/guard.ts sends {"tool": ..., "args": {...}}
# These scripts are a convenience layer. Binding today: prek and CI. The
# gates this comment used to list as binding - branch protection, CODEOWNERS
# and the DCO check - did not exist when WP-F.2 audited them (finding I-10).
# CODEOWNERS and the DCO workflow ship as owner patches beside this file
# (docs/provenance/owner-patches/F.2-codeowners.patch, F.2-dco.patch) and
# bind once applied; GitHub answers HTTP 403 for branch protection and
# rulesets while the repository is private on the free plan, so until that
# changes the human reviewing each merge is the gate
# (docs/decisions/F.2-branch-protection.md).

GUARD_PAYLOAD="$(cat)"
export GUARD_PAYLOAD

GUARD_ROOT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
export GUARD_ROOT

# Where the shell of the hook runs: the policy module resolves a relative path
# against this, the way the shell would. Set below, once `guard_field` exists,
# because neither host guarantees `$PWD` of the hook process is that directory
# (WP-G.2, finding G-9): OpenCode's bash tool takes a `workdir` per call and Claude
# Code carries the session's `cwd` in the payload, so the payload wins and `$PWD` is
# only the last resort.

# The shared policy module (WP-F.2). Path arithmetic, the protected-path list and
# the clean-room rules live there and nowhere else, so every adapter enforces the
# same thing and the two repositories keep these scripts byte-identical.
GUARD_POLICY="$(dirname "$0")/_policy.py"
export GUARD_POLICY

# guard_policy <path|clean-room|writes|publish> — run the module and pass its verdict on:
# exit code 2 with the deny JSON means deny, anything else lets the call through.
# It *returns* rather than exits (WP-F.2 review, finding 1) because a hook has more
# than one rule to ask: a guard that denies still ends the adapter, through
# `|| exit $?` at the call site, but a guard that allows must let the rest run.
# With `exit` here, `CLEAN_ROOM=1` ended guard_bash.sh at the clean-room rule and
# the owner-only write rules below it never ran — the switch that armed one half
# disarmed the other.
guard_policy() {
    GUARD_TOOL="$(guard_field tool)" python3 "$GUARD_POLICY" "$1"
    return $?
}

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
elif want == "cwd":
    # OpenCode's bash tool names it `workdir`; Claude Code's payload carries the
    # session directory at the top level; Copilot uses `cwd` inside its arguments.
    print(first("workdir", "cwd", "working_directory") or (data.get("cwd") if isinstance(data.get("cwd"), str) else ""))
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

# GUARD_CWD: the directory a relative path resolves against (finding G-9). Payload
# first — OpenCode's per-call `workdir`, then the session `cwd` the host sends — and
# the hook's own `$PWD` only when the host said nothing. A relative `workdir` is taken
# relative to the hook's directory, which is the best answer available.
GUARD_CWD="$PWD"
GUARD_CWD_HINT="$(guard_field cwd)"
if [ -n "$GUARD_CWD_HINT" ]; then
    GUARD_CWD="$GUARD_CWD_HINT"
fi
export GUARD_CWD GUARD_CWD_HINT

# guard_deny "reason"  -> never returns
guard_deny() {
    python3 -c 'import json, sys; print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": sys.argv[1]}))' "$1"
    echo "BLOCKED by $(basename "$0"): $1" >&2
    exit 2
}
