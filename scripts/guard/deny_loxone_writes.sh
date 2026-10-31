#!/usr/bin/env bash
# PreToolUse guard for MCP tools (Claude: matcher "mcp__.*"). Any tool of a
# Loxone or Home Assistant MCP server that changes state on real hardware is
# denied in every session in this repository. Read tools are left to the
# permission prompt ("ask" in .claude/settings.json): contacting the house at
# all needs the owner's explicit go in the current conversation.
set -uo pipefail
# shellcheck source=scripts/guard/_lib.sh
source "$(dirname "$0")/_lib.sh"

tool="$(guard_field tool)"
case "$tool" in
    mcp__*) ;;
    *) exit 0 ;;
esac

lower="$(printf '%s' "$tool" | tr '[:upper:]' '[:lower:]')"
case "$lower" in
    *loxone* | *homeassistant* | *home_assistant* | *hass* | *ha-mcp* | *ha_mcp*) ;;
    *) exit 0 ;;
esac

verb="${lower##*__}"
case "$verb" in
    set_* | control_* | activate_* | send_* | write_* | call_* | press_* | trigger_* | turn_* | toggle* | open_* | close_* | lock* | unlock* | arm* | disarm* | create_* | update_* | delete_* | remove_* | restart* | reload*)
        guard_deny "MCP tool $tool changes real hardware or a live Home Assistant. Agents never write to the house; use the fake Miniserver or a dev Home Assistant."
        ;;
esac
exit 0
