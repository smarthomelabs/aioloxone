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
  // WP-G.3 (finding G-5): `apply_patch` was not in this map, so the one OpenCode tool
  // that rewrites files by a name written *inside its own text* reached no guard at
  // all, and `patch` was asked only for its argv — which never names the destination.
  apply_patch: "scripts/guard/guard_paths.sh",
  // WP-F.2 (finding L-3): the read tools reach the path rules too. A clean-room run
  // is about what an agent *sees*, and OpenCode's read, grep, glob and list calls
  // never came here, so every path rule was edit-only in practice. OpenCode sends a
  // read call as {filePath} and grep/glob/list as {path}, which is what guard_field
  // path and _policy.py already look for; both plugin API versions below share this
  // map, so OpenCode 1.x and 2.x gain the check together.
  read: "scripts/guard/guard_paths.sh",
  grep: "scripts/guard/guard_paths.sh",
  glob: "scripts/guard/guard_paths.sh",
  list: "scripts/guard/guard_paths.sh",
}

// The tools whose arguments carry a patch, and therefore their own destinations.
const PATCH_TOOLS = new Set(["patch", "apply_patch"])

// `*** Update File:` is apply_patch's spelling of a destination; `--- a/…` and
// `+++ b/…` are git's. A patch the guard cannot read is a write whose destination the
// guard cannot name, so the body is read here and every name in it is asked of the
// path rules before the tool runs (findings G-5 and G-12).
// Exported for tests/meta/test_opencode_patch_parser.py, which round-trips real
// `git diff` output and generated apply_patch bodies through this parser.
export function patchPaths(tool: string, args: Record<string, unknown>): string[] {
  if (!PATCH_TOOLS.has(tool)) return []
  const names: string[] = []
  for (const key of ["patchText", "input", "patch", "diff"]) {
    const text = args[key]
    if (typeof text !== "string") continue
    // `\r?` first: a CRLF patch left the `\r` on every name (red-team A-11) — the
    // destination was then a file that does not exist, so the path rules allowed it.
    for (const line of text.split(/\r?\n/)) {
      // apply_patch names destinations in `*** Update|Add|Delete File:` markers and,
      // for a rename, an additional `*** Move to:` line — none of which the old
      // pattern matched: `*** Move to: scripts/guard/_policy.py` parsed as nothing,
      // and leading whitespace or lower-case markers did too (finding A-11).
      const marked = /^\s*\*\*\*\s+(?:(update|add|delete) file|move to):\s*(.+?)\s*$/i.exec(line)
      if (marked) {
        names.push(marked[2].trim())
        continue
      }
      // git headers carry a tab and a timestamp after the name
      // (`--- scripts/guard/_policy.py\t2026-11-04 …`); the old anchored `\S+$`
      // refused to match those lines at all (finding A-11).
      const header = /^\s*(?:---|\+\+\+)\s+(\S+?)(?:[\t ].*)?$/.exec(line)
      if (header && header[1] !== "/dev/null") {
        names.push(header[1].replace(/^[ab]\//, ""))
        continue
      }
      // a pure git rename (similarity 100 %) carries no --- / +++ headers at
      // all, only `rename from` / `rename to` lines (same class as the
      // `*** Move to:` bypass, finding A-11)
      const renamed = /^rename (?:from|to) (\S+)$/.exec(line)
      if (renamed) {
        names.push(renamed[1])
      }
    }
  }
  return [...new Set(names.filter((name) => name.length > 0 && !name.includes("*")))]
}

function runGuardScript(directory: string, script: string, tool: string, args: unknown) {
  // WP-G.2 (finding G-10): the guard walks paths and asks git questions, and a hook
  // that overruns the host's timeout does not block — it fails *open*. So the plugin
  // owns a deadline of its own (9 s, above the policy's internal 6 s budget, which
  // denies first) and a timeout is a denial, not a pass: spawnSync reports ETIMEDOUT
  // on `error` with a null status, which used to read as "no verdict".
  const result = spawnSync(`${directory}/${script}`, {
    cwd: directory,
    input: JSON.stringify({ tool, args }),
    encoding: "utf8",
    timeout: 9000,
  })
  const timedOut = (result.error as NodeJS.ErrnoException | undefined)?.code === "ETIMEDOUT"
  if (timedOut || result.status === null) {
    throw new Error(
      `guard budget exceeded: ${script} did not answer within 9 s, and a guard that times out lets the call through. Split the command or name fewer paths.`,
    )
  }
  if (result.status !== 0) {
    throw new Error((result.stderr || "").toString().trim() || `blocked by ${script}`)
  }
}

function runGuard(directory: string, tool: string, args: unknown) {
  const given = (args ?? {}) as Record<string, unknown>
  // A patch is judged by what its headers name, one path at a time, and then its argv
  // is judged as usual: `apply_patch` and `patch` both reach the path rules this way.
  for (const path of patchPaths(tool, given)) {
    runGuardScript(directory, GUARDS["edit"], "edit", { file_path: path })
  }
  const script = GUARDS[tool]
  if (!script) return
  runGuardScript(directory, script, tool, args)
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
