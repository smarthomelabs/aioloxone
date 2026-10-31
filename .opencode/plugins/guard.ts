// OpenCode adapter for the shared guards in scripts/guard/ (the same scripts
// Claude Code and Copilot run). OpenCode's `permission` block in opencode.json
// covers most shell rules; this plugin adds the path and content checks.
//
// 2026-10-31: OpenCode 2.x loads plugins through a default export
// `{ id, setup(ctx) }` and exposes the hook as `ctx.tool.hook("execute.before")`;
// the v1 named export below is kept so OpenCode 1.x keeps working too.
import { spawnSync } from "node:child_process"
import type { Plugin } from "@opencode-ai/plugin"

const GUARDS: Record<string, string> = {
  bash: "scripts/guard/guard_bash.sh",
  shell: "scripts/guard/guard_bash.sh", // v2 name of the bash tool
  edit: "scripts/guard/guard_paths.sh",
  write: "scripts/guard/guard_paths.sh",
  patch: "scripts/guard/guard_paths.sh",
}

function runGuard(directory: string, tool: string, args: unknown) {
  const script = GUARDS[tool]
  if (!script) return
  const result = spawnSync(`${directory}/${script}`, {
    cwd: directory,
    input: JSON.stringify({ tool, args }),
    encoding: "utf8",
  })
  if (result.status !== 0) {
    throw new Error((result.stderr || "").toString().trim() || `blocked by ${script}`)
  }
}

// ---- OpenCode 1.x -----------------------------------------------------------
export const LoxoneGuard: Plugin = async ({ directory }) => ({
  "tool.execute.before": async (input, output) => {
    runGuard(directory, input.tool, output.args)
  },
})

// ---- OpenCode 2.x -----------------------------------------------------------
export default {
  id: "loxone-guard",
  setup: async (ctx: any) => {
    const directory: string =
      ctx?.location?.directory ?? ctx?.location?.worktree ?? ctx?.app?.path?.cwd ?? process.cwd()
    await ctx.tool.hook("execute.before", async (input: { tool: string; input: unknown }) => {
      runGuard(directory, input.tool, input.input)
    })
  },
}
