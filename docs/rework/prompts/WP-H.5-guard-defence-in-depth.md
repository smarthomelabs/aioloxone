# WP-H.5: The remaining guard bypasses, as defence in depth — owner patch 22

| | |
|---|---|
| Repository | `aioloxone` (and a byte-identical mirror for `ha-loxone-miniserver`) |
| Branch | `wp/H.5-guard-defence-in-depth` off `main` |
| Depends on | – (patches 05–08, 15, 16, 18, 10, 19 are on `main` since `ec3e6f1`) |
| Runs in parallel with | WP-H.2, WP-H.4 (H.4's patch 21 touches the same guard files: generate 22 on top of 21 if 21 merges first, and say which base you used) |
| Size | M–L (≈ 1.5–2 days) |
| Merge before R.3 | **A-5 yes** (one call disables every Claude hook); the rest recommended |
| Role | gate role, run **without** `CLEAN_ROOM`; guard changes only as owner patches |

## Goal

With WP-H.2 a lane has nothing derived to find, so these are no longer the only wall —
but a lane that can switch its hooks off, rewrite protected files or publish is still a
lane the owner cannot trust. Close them.

## Findings carried (`docs/rework/reports/REVIEW-2026-11-04-lib-redteam.md`)

- **A-5** (blocking) — `mv scripts/guard /tmp/g` makes the next Claude hook exit **127**,
  which Claude Code treats as non-blocking, so every later call is allowed. Also allowed:
  `rm -rf scripts`, `git rm -r scripts`, `git mv scripts scripts2`, moving or deleting
  `.claude/`, `.opencode/`, `opencode.json`, `AGENTS.md`, `.pre-commit-config.yaml`,
  `.github`, `docs/provenance`; extractors (`tar xf`, `unzip -o`), `rsync
  --remove-source-files`, `sort -o`, `uniq … <out>`, `curl -o` into protected paths.
  Causes: a `mv`/rsync *source* is never a write; the parent of a listed path is not
  covered; extractors and output-file flags are not modelled.
- **A-9** (major) — names built at run time: variables (`D=…; cat ${D}…`), concatenation,
  `$'\x50…'`, brace expansion, `| sh`, `bash -s`, `sh <<<`, `python3 -`, `/dev/stdin`,
  `env -S`, a leading `VAR=` and a `--git-dir=` value never judged, the
  `/System/Volumes/Data` firmlink spelling.
- **A-10** (major) — patch 17's MCP gaps: `file:` single slash, `target`/`source`/
  `binary_path`/nested `options.url`/`urls[]`/`view-source:file:` keys, web-scrape MCP
  tools fetching the reference's public page, MCP tools treated as edits so the
  forbidden-body read rule is skipped. Only three MCP servers are denied.
- **A-11** (major) — the OpenCode plugin's patch parser misses `*** Move to:`, timestamped
  `--- path\t…` headers, CRLF and indented markers.
- **A-12** (major) — `SKIP` built from a variable (`X=SK; export ${X}IP=…`), `$G push`,
  `xargs git <<< push`, `git send-pack`, `git subtree push`, `git update-ref refs/tags/…`,
  `gh api --method=POST …` and implicit-POST `gh api -f …`.
- **A-16** (minor) — `mv .r3-forbidden` (fails closed, denial of service);
  `git log --all --oneline -- <forbidden path>` (metadata).

## Deliverables

1. **Fail closed when a hook script is missing (A-5, the core).** In `.claude/settings.json`
   every hook command becomes a wrapper that exits **2** when the guard script is absent
   or not executable, e.g. a committed `scripts/guard/hook.sh <guard>` invoked through
   `/bin/sh -c '[ -x "$CLAUDE_PROJECT_DIR/scripts/guard/hook.sh" ] && exec … || exit 2'`.
   Measure that Claude Code treats exit 2 as a block and the old form's 127 as a pass
   (cite the observed behaviour in the report). The OpenCode plugin already fails closed —
   keep it so.
2. **Writes include moves, parents and tool outputs (A-5).** Treat as a write: every `mv`,
   `git mv`, `rsync --remove-source-files` source; any write, move or delete of a
   **parent** of an owner-only path; `tar x`, `unzip`, `bsdtar`, `ditto`, `cpio -i`
   destinations; `sort -o`, `uniq IN OUT`, `curl -o/-O/--output`, `wget -O`, `tee`, `dd
   of=`, `install`, `ln -sf` targets.
3. **Run-time names (A-9).** Under `CLEAN_ROOM=1`, deny any command whose argv contains an
   unresolved expansion (`$`, backtick, `$'…'`, brace expansion) in a path or git
   position, any pipe or here-string into an interpreter (`sh`, `bash`, `zsh`, `python*`,
   `node`, `perl`, `ruby`, `env -S`), any `VAR=` prefix naming `GIT_*` or a path, and judge
   `--git-dir=`/`--work-tree=` values like paths; resolve `/System/Volumes/Data/…` to its
   firmlink target before matching. Unarmed sessions keep today's behaviour.
4. **MCP (A-10).** Judge every string value of an MCP payload (recursively) that parses as
   a URL or a path; deny `file:` in every form and `view-source:`; deny web-fetch and
   scrape tools whose URL names the reference project; under `CLEAN_ROOM=1` route MCP
   reads through the forbidden-body rule. Extend patch 17's server deny list to every
   MCP server not explicitly allowed for lanes (allow-list instead of deny-list).
5. **OpenCode patch parser (A-11).** Parse `*** Move to:`, `--- a/x\t<timestamp>`, CRLF and
   leading whitespace; property test it against `git diff` output.
6. **Publishing (A-12).** One publish rule over argv after expansion is resolved or
   denied: `push`, `send-pack`, `subtree push`, `update-ref refs/tags|refs/heads`,
   `gh api` with any write method, explicit or implicit (`-f`/`-F`/`--input`), `gh release`,
   `gh pr`, `twine`, `uv publish`; and `SKIP`/`PREK_SKIP` set by any spelling.
7. **A-16:** `.r3-forbidden` (or WP-H.2's `LANE.json`) moves count as writes; metadata
   reads of forbidden paths stay allowed and are documented as such.
8. Deliver all of it as **`docs/provenance/owner-patches/22-guard-defence-in-depth.patch`**
   (`-U1`, generated on top of `main`, or on top of 21 if merged), a refreshed
   `PARITY.sha256` in the same patch, and **`docs/provenance/owner-patches/integration/22i-guard-defence-in-depth.patch`**
   carrying the identical `scripts/guard/` bytes for `ha-loxone-miniserver` (plus its own
   `.claude/settings.json` hook wrappers). Extend `guard-push-cases.sh`,
   `guard-clean-room-cases.sh` and `protected-files-cases.sh` with one deny row per
   red-team command above and one allow row per legitimate neighbour.

## Tests and non-vacuity

- Every red-team command in A-5, A-9 … A-12, A-16 is a case-script row; against today's
  guard each row fails (record the counts), after patch 22 all pass.
- `tests/meta/test_hook_wrappers.py`: removing `scripts/guard/` in a scratch copy makes
  every Claude hook entry exit 2 (record it).
- The OpenCode parser: a hypothesis property test round-trips generated diffs.
- No false positive added: rerun the red team's allowed list (its "False positives —
  Allowed" section) through the patched guard; all exit 0.

## Out of scope

Lane repositories (WP-H.2), gate inputs (WP-H.3), dispatch and runbook (WP-H.4).

## Rules

Gate role, no `CLEAN_ROOM`. Never edit `scripts/guard/`, `.claude/`, `opencode.json`,
`.opencode/` or `.pre-commit-config.yaml` directly — patches only. Prove a read with a
guard exit code or a harmless file, never by opening the reference. Scrub `GIT_*` before
scratch repositories. Small conventional commits; no AI attribution trailers, no agent
`Signed-off-by`. Never push.

## Verification

```bash
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run prek run --all-files
# on a scratch copy of main with patch 22 applied:
bash docs/provenance/owner-patches/guard-push-cases.sh --guard-dir scripts/guard
bash docs/provenance/owner-patches/guard-clean-room-cases.sh --guard-dir scripts/guard
bash docs/provenance/owner-patches/protected-files-cases.sh --tree .
bash scripts/guard/parity.sh
```

## Report

`docs/rework/reports/WP-H.5.md`: per finding the rule and its allow/deny pair, the
case-script counts before and after, the hook-wrapper measurement, the integration mirror
and its parity proof, and the apply order for both repositories.
