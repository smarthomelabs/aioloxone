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
    mcp__*) ;;
    *) exit 0 ;;
esac

# WP-H.5 (finding A-10): for a lane, MCP servers are an allow-list, not a deny-list.
# Patch 17 refused three servers by name in .claude/settings.json; plugin and connector
# servers (brightdata, Drive and the rest) ride in through configuration the lane does
# not control, and a scrape tool is the reference fetched over the network. Under a
# clean-room run every server not listed below is denied outright — a lane reads the
# spec and its own tree, nothing else. An unarmed session keeps the historic behaviour:
# this is the R.3-window switch, and the orchestrator's own run is untouched.
LANE_MCP_ALLOW="" # no MCP server is needed inside a lane; add a name only by the
                  # owner's ruling, written in the commit that changes this line.
if [ "${CLEAN_ROOM:-}" = "1" ]; then
    server="${lower#mcp__}"
    server="${server%%__*}"
    case " $LANE_MCP_ALLOW " in
        *" $server "*) ;;
        *)
            guard_deny "MCP server $server is not on the lane's allow-list (finding A-10): a clean-room run reaches no MCP server the owner has not named."
            ;;
    esac
fi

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
