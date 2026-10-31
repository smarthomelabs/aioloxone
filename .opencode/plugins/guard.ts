// OpenCode adapter for the shared guards in scripts/guard/ (the same scripts
// Claude Code and Copilot run). OpenCode's `permission` block in opencode.json
// covers most shell rules; this plugin adds the path and content checks.
import type { Plugin } from "@opencode-ai/plugin"

const GUARDS: Record<string, string> = {
  bash: "scripts/guard/guard_bash.sh",
  edit: "scripts/guard/guard_paths.sh",
  write: "scripts/guard/guard_paths.sh",
  patch: "scripts/guard/guard_paths.sh",
}

export const LoxoneGuard: Plugin = async ({ $, directory }) => ({
  "tool.execute.before": async (input, output) => {
    const script = GUARDS[input.tool]
    if (!script) return
    const payload = new Response(JSON.stringify({ tool: input.tool, args: output.args }))
    const result = await $`${directory}/${script} < ${payload}`.cwd(directory).nothrow().quiet()
    if (result.exitCode !== 0) {
      throw new Error(result.stderr.toString().trim() || `blocked by ${script}`)
    }
  },
})
