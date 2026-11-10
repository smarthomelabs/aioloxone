# Run WP-R.3: clean-room rebuild, one lane per run

Repo `aioloxone` · WP-R phase R.3 (implementation team) · one run per lane, size
M each. Lanes in the same wave are file-disjoint and may run in parallel; wave 2
starts when wave 1 is merged.

**Before wave 0 the owner checks the list below.** The orchestrator dispatches
one fresh runner per lane with `scripts/r3/dispatch.sh <LANE>` (WP-G.1): the
script refuses while the shared checkout is in a state that has already
corrupted this repository (findings G-15, G-14), **builds the lane as its own
repository whose one base commit never held a derived body** (WP-H.2, closing
A-1 … A-4), writes the guard files, **verifies the built lane against the plan
before it prints the start line** (WP-H.4, closing A-8: a setup step that
silently does nothing must refuse), seals the control files read-only (finding
G-3), and prints the host start line, which arms `CLEAN_ROOM=1` for that one
host and pins the control files by hash — L-2's remedy, plus the OS-level read
sandbox that closes what a regex guard cannot (findings G-7, G-8). Do the setup
through the script, not by hand: a step `dispatch.sh` does not perform is a
step this runbook no longer has.

## Owner checklist before wave 0 (nothing dispatches until every line holds)

0. **Exclude the worktree directory, once per clone:** `.wt/` is kept out of
   `git status` by `.git/info/exclude`, **not** by `.gitignore`, so a fresh
   clone shows every lane worktree as untracked dirt until this has been run
   once — and the runbook's checks lean on a clean `git status`:
   `cd ~/github/aioloxone && grep -qxF '.wt/' .git/info/exclude || echo '.wt/' >> .git/info/exclude`
1. **The shared checkout is not anybody's project dir, `main` is free, and no
   stray worktree is registered.** Finding G-15: `~/github/aioloxone` sat on
   `wp/A.2-day-wip`, 170 commits behind, with guards that predate the
   clean-room block (re-measured at this writing: still parked there).
   `git -C ~/github/aioloxone switch main` **fails while `.wt/main` holds
   `main`** — git holds a branch in exactly one checkout — so retire that
   worktree first: `git -C ~/github/aioloxone/.wt/main switch --detach` (or
   `git -C ~/github/aioloxone worktree remove .wt/main`), then switch the
   shared checkout. Or the owner stops starting sessions and reading files in
   the shared checkout entirely. No lane host, reviewer host or orchestrator
   host starts there: a session rooted in the shared checkout cannot edit a
   lane worktree, and a session rooted in `.wt/main` cannot edit anything
   (patch 05 judges a path in its own worktree). The orchestrator's own
   session is the only one that touches the shared checkout, and only through
   `dispatch.sh`.
   Three worktrees outside the shared checkout are registered **as of this
   writing** (re-check with `git -C ~/github/aioloxone worktree list`), and
   `dispatch.sh` refuses every dispatch while any entry outside
   `~/github/aioloxone` or its `.wt/` remains (finding G-14):
   `$TMPDIR/opencode/G.2/aioloxone` (detached `dce0cd0`),
   `$TMPDIR/opencode/G.3/aioloxone-05-08-15` (detached `a14db66`) and
   `~/github/wt/aioloxone-main` (detached `cdcfdce`). Remove them:

   <!-- r3-orchestrator-commands: the owner, before wave 0 and before any lane
        exists, in the shared checkout with CLEAN_ROOM unset. Not a lane command. -->
   ```bash
   R=~/github/aioloxone
   git -C "$R" worktree remove --force "$TMPDIR/opencode/G.2/aioloxone"
   git -C "$R" worktree remove --force "$TMPDIR/opencode/G.3/aioloxone-05-08-15"
   git -C "$R" worktree remove --force ~/github/wt/aioloxone-main
   git -C "$R" worktree prune --dry-run          # must print nothing
   ```
2. **Merge `wp/F.2-clean-room-enforcement` into `main` first** (F-QUEUE marks
   F.2 *Before R.3?* **yes**, owner applies): patches `05`–`08` and
   `protected-files-cases.sh` are artefacts of that branch, so until it merges
   there is no file for step 2 to apply or step 3 to run. Then **apply the
   owner patches, in order, and sync:** `01`, `02a`, `03`, `04`, `05`, `06`,
   `07`, `08` (`docs/provenance/owner-patches/`; the order is not free — `05`
   creates `scripts/guard/_policy.py` and `06`–`08` extend it), then **`15`**
   (WP-G.2's guard rewrite — its hunks are generated against `05`–`08`'s
   output), then **`17`** (WP-G.1's R.3-window MCP/web-tool denies, the
   `mcp__.*` hook through `guard_paths.sh`, the `file://` rule in `_policy.py`
   and the sandbox block — its hunks sit on `15`'s output; measured `git apply
   --check` clean after `05 06 07 08 15` and after `05 06 07 08 09 15`), then
   **`09`**
   (the three R.3 dev dependencies in `uv.lock`), then `10` (the AGENTS.md
   repository map, which arrives with the already-merged WP-F.4; F-QUEUE marks
   it *recommended* — run `uv run python scripts/sync-agent-files.py` after it,
   but it is not a dispatch gate: it changes no guard, no gate and no lockfile),
   then `uv sync` and `uv run prek install --hook-type commit-msg`.
   **`02b`, `07` and `17` are the R.3-window variants** — `02b` the unconditional
   form of `02a` in the agent configs, `07` the agent-config read denies,
   `17` the MCP/web-tool denies and the sandbox block —
   **and all three are reverted in R.4**; `05`, `06` and `08` are permanent.
   Patch `09` arrives with `wp/F.3-r3-runbook-and-queue`: that branch's
   `pyproject.toml` already names `hypothesis`, `pytest-benchmark` and `mutmut`,
   so a checkout with the branch and not the lockfile fails `uv sync --locked` —
   apply `09` with that merge, not later. Without it, step 3 is BLOCKED for
   every lane, and worse: `run_gate.sh` calls `uv run python …` for its own
   scans, so on a tree where those two files disagree a plain `prek run
   --all-files` re-locks `uv.lock` by itself (measured on this branch: 395 lines
   of a protected file rewritten by one `prek` run). The lane preflight's
   `uv lock --check` is what catches that state before a lane touches anything.
3. **Re-run the guard case scripts and the agent-file tests** on the applied
   tree, all green:
   `bash docs/provenance/owner-patches/guard-push-cases.sh`,
   `bash docs/provenance/owner-patches/guard-clean-room-cases.sh`,
   `bash docs/provenance/owner-patches/protected-files-cases.sh`,
   `uv run pytest tests/meta -q`.
   **The clean-room case script takes its roots from arguments or the
   environment, never from this checkout's layout** (WP-H.4, finding A-18: five
   of its rows named `$R3_SHARED/.wt/main` and failed in every clone but the
   owner's, so the preflight's "must pass" step could not pass anywhere else).
   `--help` prints the switches; the defaults provision what the rows ask for
   inside the clone they run in — a throw-away `$R3_SHARED/.wt/main` worktree
   and, when absent, a local `main` taken from `origin/main` (it fails outright
   if neither exists to point at) — both removed on exit, so the script passes
   in a clean clone, in a worktree and in the owner's checkout alike — and
   `--guard-dir` still points
   it at a patched worktree for the patch-chain runs.
   Then the two lines the lane preflight no longer owns (WP-H.4, A-13):
   `uv lock --check` (a lane may not run it — finding G-12) and
   `uv run python scripts/provenance/interface_snapshot.py --check` (a lane
   repository carries no `scripts/provenance/`: WP-H.2's allow-list).
   Measured on `05 06 07 08 15 17` (WP-G.1): all three scripts and the meta
   suite pass; `17` also closes the hole `15` leaves — an MCP tool call whose
   payload carries a `file://` path is denied on the `17` tree and waved
   through on `05`–`08`+`15` (finding G-8; pinned by
   `tests/r3/test_guard_patch17.py`).
4. **Confirm the gate is the lane's gate:** `uv run scripts/provenance/run_gate.sh
   --help` prints the lane command below, and
   `uv run python scripts/provenance/interface_snapshot.py --check` says the
   snapshot is current. If `--check` reports drift, a public signature moved
   without a contract ruling: fix that first.
5. Confirm the reference checkout the **gate** reads is present and readable
   (`AILOXONE_REFERENCE_REPOSITORY`, default `$HOME/github/PyLoxone`). Blocking
   mode refuses to run without it and says so — that is WP-F.1 finding L-7, and
   it is deliberate: a scan that could not run must not read as a pass. A lane
   never reads that checkout itself; the scan script does. The **dispatch**
   reads it too: `dispatch.sh` regenerates the audit through the report-only
   gate before it writes `.r3-forbidden`, and `--gate` runs the blocking scan —
   both orchestrator-side, outside the sandbox. `R3_AUDIT_MD=<file>` points the
   forbidden list at a reviewed audit instead (re-dispatch of a settled lane).
6. Only then dispatch **wave 0 lane `fixtures`**: `scripts/r3/dispatch.sh fixtures`
   (start with `--dry-run`).

## The lane table

| Wave | Lane | Rebuilds (Ported/Exposed paths it owns) | Tests it owns | Specs, vectors and notes |
|---|---|---|---|---|
| 0 | `fixtures` | `tests/controls/fixtures.py`, `tests/controls/test_structure_mapping.py`, `tests/fixtures/structure/fork-synthetic.json`, `tests/fixtures/structure/synthetic-house.json` | its own two files; it **repoints** every user of the deleted fixture | Re-authors the structure fixture as `tests/fixtures/structure/synthetic-house.json` from `docs/spec/structure.md` §3–§4 and the `structure-*` vectors; touches no shipped module. See "Wave 0" below. |
| 1 | `protocol` | `src/aioloxone/protocol/framing.py`, `src/aioloxone/protocol/tables.py`, `src/aioloxone/protocol/ll.py`, `src/aioloxone/protocol/timebase.py`, `src/aioloxone/protocol/messages.py`, `src/aioloxone/protocol/const.py`, `src/aioloxone/protocol/__init__.py` | `tests/protocol/test_framing.py`, `tests/protocol/test_ll.py`, `tests/protocol/test_messages.py`, `tests/protocol/test_no_io_imports.py`, `tests/protocol/test_tables.py`, `tests/protocol/test_timebase.py` | `protocol.md`, vectors `framing`, `tables`, `ll`, `timebase`, `messages`. Also: decode from a buffer view without per-entry copies plus the `pytest-benchmark` baseline (§5.5) |
| 1 | `auth` | `src/aioloxone/protocol/crypto.py`, `src/aioloxone/protocol/auth.py`, `src/aioloxone/protocol/commands.py` | `tests/protocol/test_crypto.py`, `tests/protocol/test_auth.py`, `tests/protocol/test_commands.py` | `auth.md`, vectors `crypto`, `auth-commands`, `auth-machine` |
| 1 | `structure` | `src/aioloxone/structure/__init__.py`, `src/aioloxone/structure/diff.py`, `src/aioloxone/structure/firmware.py`, `src/aioloxone/structure/index.py`, `src/aioloxone/structure/locks.py`, `src/aioloxone/structure/model.py`, `src/aioloxone/structure/parse.py`, `src/aioloxone/structure/units.py` | `tests/structure/conftest.py`, `tests/structure/test_contract_fit.py`, `tests/structure/test_diff.py`, `tests/structure/test_firmware.py`, `tests/structure/test_index.py`, `tests/structure/test_locks.py`, `tests/structure/test_parse.py`, `tests/structure/test_registry.py`, `tests/structure/test_units.py` | `structure.md`, vectors `structure-*`, `cfmt-render`. Restates the deleted fixture path in `tests/structure/conftest.py` if wave 0 left one |
| 1 | `contract` | `src/aioloxone/contract.py` (implementation only: every public signature, dataclass field and name kept — CG-5), `src/aioloxone/redaction.py` (new, CG-3), `src/aioloxone/__init__.py` (exports), `src/aioloxone/errors.py` (Clean, adapted: the CG-G10-8 additions per `errors.pyi` plus the CG-5 sentences), `tests/test_redaction.py` (new, the CG-3 redaction tests), `tests/corpus/tables-text-alignment/meta.json` (Ported: its sentences rewritten from `docs/corpus.md`), CG-1, CG-2 | `tests/test_contract.py`, `tests/test_errors.py`, `tests/corpus/tables-daytimer/meta.json`, `tests/corpus/tables-weather/meta.json`, `tests/fixtures/controls/A.9.json`, `tests/fixtures/controls/A.11.json` (Clean, CG-5 sentences only) | `docs/contract.md`, `contract-gate.md` "Owner decisions" |
| 2 | `testing` | `src/aioloxone/testing/__init__.py`, `src/aioloxone/testing/corpus.py`, `src/aioloxone/testing/encoding.py`, `src/aioloxone/testing/pytest_plugin.py`, `src/aioloxone/testing/replay.py`, `src/aioloxone/testing/server.py`, `src/aioloxone/testing/structures.py` (fake Miniserver, structures, encoding, corpus, replay, pytest plugin) and the integration harness **rebuilt** in `aioloxone.testing` from `docs/spec/testing.md` §8 (N2 — not moved, not copied) in `src/aioloxone/testing/harness.py` (new; `testing.md` §8.5, owner ruling 2026-11-11), `tests/testing/test_kit_scenarios.py` (new: the §9.3 client scenarios, apart from the §8.3 raw self-tests; R.3 testing review 2026-11-11) | `tests/testing/__init__.py`, `tests/testing/conftest.py`, `tests/testing/test_auth_flow.py`, `tests/testing/test_cleanup.py`, `tests/testing/test_corpus_replay.py`, `tests/testing/test_determinism.py`, `tests/testing/test_encoding.py`, `tests/testing/test_endpoints_http.py`, `tests/testing/test_faults.py`, `tests/testing/test_plugin.py`, `tests/testing/test_secrets.py`, `tests/testing/test_secured_commands.py`, `tests/testing/test_state_and_echo.py`, `tests/testing/test_status_updates.py` | `testing.md`, `protocol.md`, `auth.md`, `transport.md`, `docs/corpus.md`. `tests/testing/harness.py` is deleted with `git rm` and its replacement is written from the spec: the integration imports it, never copies it. **Dispatch after the transport (WP-A.6/A.7) merges**: `run_harness(client_session=…)` (`testing.md` §8.2/§8.4) needs the rebuilt client session. Transport is new code with no derived input, so it is built by WP-A.6/A.7 after the wave-1 lanes merge, not by an R.3 lane (WP-G.10 §2.4, orchestrator ruling 2026-11-07) |
| 2 | `controls-lighting` | `src/aioloxone/controls/lighting.py`, `src/aioloxone/controls/inputs.py`, `src/aioloxone/controls/_shared.py`, `src/aioloxone/controls/__init__.py` | `tests/controls/test_lighting.py`, `tests/controls/test_lighting_classes.py`, `tests/controls/test_lighting_structure.py`, `tests/controls/test_inputs.py` | `controls/README.md` (shared conventions), then `controls/lighting.md`, `inputs.md`, vectors `controls-lighting-inputs`. N7: an explicit 0 % brightness is sent as 0 % |
| 2 | `controls-climate` | `src/aioloxone/controls/climate.py`, `src/aioloxone/controls/daytimer.py` | `tests/controls/test_climate.py`, `tests/controls/test_daytimer.py`, `tests/controls/test_ventilation.py` | `controls/README.md`, then `controls/climate.md`, `ventilation.md`, `daytimer.md`, vectors `controls-climate` |
| 2 | `controls-shading` | `src/aioloxone/controls/shading.py`, `src/aioloxone/controls/security.py`, `src/aioloxone/controls/intercom.py` | `tests/controls/test_shading.py`, `tests/controls/test_security.py`, `tests/controls/test_intercom.py` | `controls/README.md`, then `controls/shading.md`, `access-security.md`, `intercom.md`, `irrigation.md`, vectors `controls-shading-security-intercom`, `controls-irrigation` |
| 2 | `controls-energy` | `src/aioloxone/controls/energy.py`, `src/aioloxone/controls/media.py`, `src/aioloxone/controls/weather.py`, `src/aioloxone/controls/system.py` | `tests/controls/test_energy.py`, `tests/controls/test_media.py`, `tests/controls/test_weather.py`, `tests/controls/test_system.py` | `controls/README.md`, then `controls/energy.md`, `audio.md`, `weather.md`, `system.md`, vectors `controls-energy-audio-weather-system` |

Only files classified **Ported** or **Exposed** in `docs/provenance/AUDIT.md` are
rebuilt; a **Clean** file in a lane's list stays and is only adapted. Every
Ported/Exposed path under `src/` and `tests/` appears in exactly one row —
`tests/provenance/test_r3_lanes.py` fails otherwise (finding L-4: four of them
had no owner, which is how two parallel wave-2 lanes ended up sharing
`tests/controls/fixtures.py`). A lane that needs a file outside its row reports
**BLOCKED**, it does not take it.

The lane-map corrections (the new wave-2 `transport` row, the
`controls/README.md` cell prepends, the `protocol` vector addition, the
dispatch-after-`transport` note on `testing`) are **ready to paste in
`docs/rework/reports/WP-G.10.md` §2** — the owner pastes them before the wave
that needs them is dispatched; this file deliberately does not duplicate them.
`dispatch.sh` reads the table above verbatim, so until the paste there is no
`transport` lane to dispatch — the script refuses a name that is not a row.

### Wave 0 lane `fixtures`

Four derived test assets sat outside every lane (finding L-4): three with no
owner at all — `tests/controls/fixtures.py` (Exposed, imported by eight test
files across two parallel wave-2 lanes),
`tests/controls/test_structure_mapping.py` (Exposed) and the Ported structure
fixture `tests/fixtures/structure/fork-synthetic.json`, whose file name is itself
a citation-lint hit — and one the `testing` lane described as "moved" rather than
rebuilt (`tests/testing/harness.py`, Exposed: reading it would carry the
derivation into the rebuild). Wave 0 owns the first three and rebuilds them from
the spec; the `testing` row now says the harness is **rebuilt** in
`aioloxone.testing`.

- Author `tests/fixtures/structure/synthetic-house.json` from the spec: the
  section shapes of `docs/spec/structure.md` §3, the uuid/rooms rules of §4, the
  `cfmt` strings of §5 against the `cfmt-render` and `structure-*` vectors, and
  the control types named in `docs/spec/controls/*.md`. Invented names and uuids
  only (AGENTS rule 2). Delete `fork-synthetic.json` with `git rm` — unread.
- Re-author `tests/controls/fixtures.py` **with a fresh, documented API** (a
  loader for the new fixture plus one builder that makes a control of a given
  Loxone type with the fields a test cares about). The old helper's API is not
  inherited: the lane writes what the spec says a test needs, names it in the
  docstring, and every user calls that.
- Repoint every user: `git grep -l 'fork-synthetic'` lists them (names only — a
  body read is denied and derives). Wave 0 touches a user file **only** where it
  names the deleted path, one line each; anything a user needs beyond that line
  belongs to the lane that owns the file.
- `docs/spec/structure.md` is the floor. If a shape the new fixture needs is not
  in the spec or the vectors — a section no rule covers, a control type with no
  documented state — the lane stops with **BLOCKED: spec gap <what>**, names the
  spec file and section that should carry it, and leaves the old fixture in
  place. An invented shape is worse than the derived one it replaces.

## Lane setup (orchestrator, before the host starts): `scripts/r3/dispatch.sh`

One **repository** per lane — not a worktree — built by
`scripts/r3/build-lane-repo.sh` into `$R3_LANES/<lane>` (default `~/r3-lanes`,
outside `~/github`; WP-H.2, closing red-team findings A-1 … A-4 and A-17: a
lane that is a worktree of the shared checkout carries the removal's parent
tree, its siblings' bodies and a shared object store within read distance of
every lane command). The lane's single base commit holds the allow-listed
clean inputs and the interface stubs of every derived module **and never
contained a derived body**; the build runs the isolation checks (byte
identity and winnowing fingerprints against the pre-rewrite pin, via the
gate's own `similarity.py`) and fails — deleting the half-built lane — on any
FLAG. Everything the old hand-done setup did is a script step now, because
every one of those steps has already failed once (findings G-3, G-4, G-14,
G-15, A-1 … A-4):

<!-- r3-orchestrator-commands: the orchestrator, outside every sandbox (WP-G.1:
     it regenerates the audit through the report-only gate, which needs the
     reference the lane is denied). Not a lane command; the armed guard denies it
     on purpose. -->
```bash
scripts/r3/dispatch.sh --dry-run <lane>   # print every step, write nothing
scripts/r3/dispatch.sh <lane>             # build the lane repository and print the start line
```

What it does, in order (the script headers carry the *why*):

1. **Refuses** unless the shared checkout sits on `main` (G-15), `core.bare`
   reads `false` (G-14: a leaked `GIT_DIR` flips it), and `git worktree list`
   holds no prunable entry and no tree outside `$R3_SHARED` and
   `$R3_SHARED/.wt/` — the tightened A-17 rule: during the window only the
   shared checkout and the managed `.wt/` area (the import's throw-away
   worktrees) may hold a registered tree. A refusal exits 2, names the state
   and writes nothing. It also refuses when `$R3_LANES/<lane>` already exists
   (`scripts/r3/close-lane.sh` first) or the branch `wp/R.3-<lane>` is still
   in review.
2. **Builds the lane repository** through `build-lane-repo.sh`: the audit is
   rebuilt through the report-only gate and parsed — never retyped, never
   copied from a lane (G-3); `R3_AUDIT_MD=<file>` parses a reviewed audit
   instead. `.r3-forbidden` (every Ported/Exposed path under `src/`/`tests/`,
   the lane's own and its siblings' — the guards' deny list), the interface
   stubs (snapshot signatures, bodies `raise NotImplementedError`),
   `LANE.json` (lane, base sha, targets, the `.r3-forbidden` hash, the
   file-hash manifest, the owner-only import allow-list — tracked in the base
   commit, mode 444) and `.r3-removal` (the lane's one base commit id) are
   written by the build; the markers are excluded via the **lane's own**
   `.git/info/exclude`. The shared checkout is never written to and the lane
   shares no object with it.
3. **Records the lane** in the orchestrator's `$R3_SHARED/.r3-lane-state/<lane>`
   (repo path, base sha, lane commit, forbidden hash, pin; kept out of
   `git status` via the shared clone's `.git/info/exclude`). WP-H.3 took
   `.r3-targets` out of the contract: the blocking gate rebuilds the judged set
   from these records plus the row, so the lane holds no gate input to edit
   (finding A-7).
4. **Prints the host start line**, which arms the lane and connects nothing
   else (the script prints concrete paths):

   ```
   cd "$R3_LANES/<lane>" && \
   env CLEAN_ROOM=1 R3_FORBIDDEN_SHA256=<sha256> R3_REMOVAL=<lane base commit> R3_PREREWRITE=<pin> \
   claude --strict-mcp-config --mcp-config '{"mcpServers":{}}'
   ```

   Measured on Claude Code 2.1.280: both flags exist, and patch 17's
   `sandbox` block wraps its Bash commands (Read/Edit/MCP/hooks run *outside*
   that block and are held by patches 07/17's deny rules and the `mcp__.*`
   hook). The OpenCode equivalent — measured, OpenCode 2.2.0 has no
   strict-MCP flag and no sandbox block, so the whole host runs inside the
   Seatbelt profile, which covers its bash **and** its file tools:

   ```
   cd "$R3_LANES/<lane>" && \
   env CLEAN_ROOM=1 R3_FORBIDDEN_SHA256=<sha256> R3_REMOVAL=<lane base commit> R3_PREREWRITE=<pin> \
   bash scripts/r3/sandbox-run.sh '<lane>' -- opencode
   ```

   The profile denies the shared checkout, everything under
   `@R3_DENY_ROOT@` (default `$HOME/github`: no lane can read any checkout
   under it) and the whole lanes root except the lane's own directory. Both
   start lines leave no MCP server connected and no read open outside the
   lane (findings G-7, G-8; the probe is `scripts/r3/sandbox-probe.sh`), and
   `R3_PREREWRITE` is the committed pin `docs/provenance/prerewrite-rev`.
   `R3_REMOVAL` names the lane's one base commit, so the guard's revision
   rule makes every history read vacuous — there is no earlier tree. A host
   started one directory up, or in the shared checkout, is not the host this
   runbook assumes. **Non-lane runs — reviewer, gate agent, anything started
   in a shared checkout — leave `CLEAN_ROOM` unset**: patch 15's fail-closed
   rule denies every `src/` and `tests/` read in a checkout without a
   `.r3-forbidden` (WP-G.2 review, NIT-2). Never have the orchestrator edit a
   lane file: if the orchestrator must change something in a lane, it starts
   a session rooted there.

The lane's **blocking gate** is `scripts/r3/gate.sh <lane>`, run by the
orchestrator **outside the sandbox** once the lane reports done —
`scripts/r3/dispatch.sh --gate <lane>` — because a sandboxed lane cannot read
the reference the scan compares against (finding G-7; see the Gate section
below). WP-H.3 moved the whole verdict there: it takes its inputs from this
checkout's base ref and the dispatch record, runs against the imported branch
`wp/R.3-<lane>` (so `import-lane.sh` first, the gate second), and the lane
supplies no input it could steer (findings A-6, A-7). Configuration:
`R3_SHARED`, `R3_BASE_REF`, `R3_LANES`, `R3_AUDIT_MD`, `R3_PREREWRITE` — see
the script headers.

## Preflight — the lane's first action

Run this before reading a spec or a line of code. Every line must hold; if one
does not, the whole report is `BLOCKED: guard <which line>` and nothing else
happens. A lane that works on with a broken guard produces code nobody can
attribute to the clean room.

<!-- r3-lane-commands: tests/r3/test_runbook_lines_pass_the_guard.py feeds every line
     below to the armed guard (finding A-13: the runbook's own lines were denied, so the
     "must exit 0" step could never pass). Rewrite a line into a shape the guard denies
     and that test goes red — spell the lane's commands the way the guard reads them:
     `uv run --no-sync …`, no `$(…)`, and only the git shapes on the clean-room
     allow-list. -->
```bash
echo "CLEAN_ROOM=${CLEAN_ROOM:-unset}"                  # must print 1
git rev-parse --show-toplevel                           # must print the lane repository your host
                                                        # started in: the directory the start line
                                                        # cd'd into ($R3_LANES/<lane>), not the
                                                        # shared checkout, not a worktree of it,
                                                        # not a parent
test "$(git config --get core.bare)" = false            # must pass: a GIT_DIR leaked by a hook flips this
                                                        # to true and every git call then lies (finding G-14)
claude mcp list                                         # must report NO MCP server (OpenCode host:
                                                        # `opencode mcp list`, same demand); a connected
                                                        # server reads around every file rule the guard
                                                        # has (finding G-8)
shasum -a 256 .r3-forbidden                             # must equal $R3_FORBIDDEN_SHA256: you are held to
                                                        # the deny-list dispatch wrote, not one rewritten
                                                        # inside the session (finding G-3)
test "$(git rev-parse HEAD)" = "$R3_REMOVAL"            # must pass: this IS the repository dispatch built,
                                                        # whose one commit never held a derived body, so no
                                                        # body of yours was ever on disk (WP-H.2). The old
                                                        # `git merge-base --is-ancestor "$R3_REMOVAL" HEAD`
                                                        # asks the same question in a shape the clean-room
                                                        # git allow-list refuses (finding A-13): HEAD is
                                                        # pinned, so compare the id instead of walking to it
grep -c CLEAN_ROOM scripts/guard/guard_bash.sh          # must print >= 1: the clean-room block is in the
                                                        # guard this repository's hooks actually run
uv run --locked python -m pytest --version              # must print a version and say nothing about the
                                                        # lockfile: `--locked` is the check that
                                                        # pyproject.toml and uv.lock agree, so no later
                                                        # `uv run` re-locks the owner's file under you. A
                                                        # lane never runs `uv lock` itself (finding G-12)
uv run --no-sync python -c 'import hypothesis, pytest_benchmark, mutmut'   # must import: owner patch 09 landed
```

Three lines that used to sit in this block left it, because the lane cannot run
them any more and two of them must not be run by a lane at all (WP-H.4, finding
A-13): `git merge-base --is-ancestor` (not on the clean-room git allow-list, so
the check is now the `git rev-parse` equality above), `uv lock --check` (a lane
may not touch the lockfile — finding G-12; it is owner-checklist step 3) and
`bash docs/provenance/owner-patches/guard-clean-room-cases.sh` plus
`uv run python scripts/provenance/interface_snapshot.py --check` (a lane
repository holds no `docs/provenance/owner-patches/` and no
`scripts/provenance/`: WP-H.2's allow-list keeps the gate's own tools out of
the tree being judged, so both are owner-checklist steps 3 and 4).

Do **not** probe the guard by trying to read `legacy/` or a reference file: if
the guard is off, that probe has already read derived code into your context.
The case script is the probe — it builds a throw-away repository and measures —
and the owner runs it on the applied tree before anything dispatches
(checklist step 3).

---

Paste everything below the line into a fresh coding agent, with `<LANE>`
replaced.

---

You are an **implementer** for WP-R phase **R.3, lane `<LANE>`**: rebuild one
layer of the **aioloxone** library from its specification, without ever seeing
the code it replaces. Your worktree is the **lane repository**
`$R3_LANES/<LANE>` (default `~/r3-lanes/<LANE>`) — a separate git repository
with one commit that never held a derived body (WP-H.2) — and your host was
started inside it by `scripts/r3/dispatch.sh`, with `CLEAN_ROOM=1`,
`R3_FORBIDDEN_SHA256`, `R3_REMOVAL` and `R3_PREREWRITE` in its environment and
no MCP server connected; work there, in no other checkout. Private remote
`origin`; you never push, tag or publish. You never contact the owner's live
Miniserver or Home Assistant, and never use any `mcp__loxone__*` tool.

**Clean-room rules (WP-R §3, implementation row — binding).** You may read:
`docs/spec/` (all of it), `docs/contract.md`, `docs/corpus.md`,
`docs/provenance/contract-gate.md`, `docs/provenance/interface/` (the committed
interface snapshot — interface only, never a body),
`docs/rework/research/` (in-repo copies), `schema/`, `tests/corpus/`,
`LIVE-CHECKS.md`, the Loxone PDFs in `~/Library/Caches/pyloxone/`, the allowed RE
notes (WP-R §3), and Loxone's `lxcommunicator` as [X] (MIT; read, cite, never
transcribe). You must **not** open, grep, `git show`, `git log -p`, `git blame`
or `git diff` against: `legacy/`, `~/github/PyLoxone/`, any installed
`pyloxone*` package, **the paths in your worktree's `.r3-forbidden`** (your
lane's Ported/Exposed modules and their tests, plus your siblings' — you delete
and rebuild those, you never read them), and any other checkout's `src/` or
`tests/` or any `dist/`. `legacy/` is guarded, not branch-filtered: your branch
carries it and you never remove it, `git rm -r legacy` or otherwise — WP-R R.4
removes it from history (see the note in WP-R §3). The guards enforce all of this
under `CLEAN_ROOM=1`; the preflight proves they are on, the gate checks what
they cannot see.

**Your own words are command text (WP-G.2 review, F-9).** The read guard scans
each command segment outside quoted spans, so an **unquoted** mention of the
reference project's name anywhere in a command — `echo PyLoxone is the old
project`, a `printf`, a commit message typed through the shell — reads as a
reference touch and is denied, while the same name inside quotes passes. Do
not fight it: quote the name, or better, never name it — write *the reference*
in prose, commit messages and script comments.

**Lane `<LANE>`:** the row of the table in `docs/rework/queue/RUN-R.3.md`. Files
outside that row are **BLOCKED**, not yours.

**Read first:** `AGENTS.md` (rule 4: `protocol/` never logs, it returns
diagnostics; rule 11: no AI attribution trailers, no `Signed-off-by` added by
you); `docs/rework/prompts/WP-R-clean-room-rewrite.md` §3, §4 R.3, §5, §7.3;
`docs/provenance/AUDIT.md` (your lane's rows); the specs of your lane; the
skills `aioloxone-lib`, `loxone-protocol`, `live-check`.

**Step 0 — the preflight above.** Nothing else runs first; a failed line is
`BLOCKED: guard`.

**Step 1 — there is nothing to remove; read the interface snapshot.** Your lane
repository was **built** without the bodies the audit calls Ported or Exposed
(WP-H.2): `scripts/r3/dispatch.sh` ran `scripts/r3/build-lane-repo.sh`, which
wrote your modules as **interface stubs** (snapshot signature, body
`raise NotImplementedError`) and committed the result once. There is no removal
commit to find and nothing to verify by reading history — the preflight proved
`HEAD` **is** `$R3_REMOVAL`, that repository's only commit, and `git show` of it
would list the whole import, not a removal footprint. What your lane keeps is
the **committed interface**: the `.pyi` for your modules under
`docs/provenance/interface/`, byte-for-byte the file the gate masks against, and
the stubs your tree already holds.

The snapshot's own freshness check (`scripts/provenance/interface_snapshot.py
--check`) is **not** a lane command: a lane repository carries no
`scripts/provenance/` (WP-H.2's allow-list keeps the gate's tools out of the
tree under judgment), and the check runs against the shared checkout anyway.
The owner ran it before dispatching (checklist step 4) and the orchestrator runs
it again with the lane's blocking gate. Drift there is `BLOCKED: contract moved`
— report it, do not route around it.
`stubgen` into `.r3-stubs/` is **not** your interface witness: it is git-ignored
scratch a reviewer cannot re-derive, and `similarity.py --mask-interface` masks
against the committed snapshot, so only the snapshot is the interface the gate
uses. Other layers import your names, so the interface snapshot is binding
unless a CG ruling changes it.

**Step 2 — rebuild from the spec.** Implement every rule of your lane's specs;
docstrings cite spec sections and Loxone pages, never the old project. Rules
tagged [I] go behind the named helper the spec gives, with their live-check id.
Work the spec's `## Improvements` section and WP-R §5 for your layer: each item
**done / deferred / rejected** with a reason in the report. Known items:
explicit 0 % brightness is sent as 0 % (N7, controls-lighting); `protocol/`
returns diagnostics instead of logging (N5); CG-1/2/3 (contract); the harness
ships in the kit (N2, testing); decode from a buffer view without per-entry
copies plus a `pytest-benchmark` baseline (protocol); the drift list in WP-R
§7.3 for your layer.

**Step 3 — tests from the spec.** Every vector in your lane's
`docs/spec/vectors/*.json` becomes a test case (load the JSON; do not retype
values). Add property-based tests (`hypothesis`) for every encoder/decoder
pair, and for "arbitrary bytes raise only the protocol error type". Protocol
and auth lanes: the `mutmut` baseline — `uv run mutmut run`, whose target set is
`[tool.mutmut]` in `pyproject.toml`, then `uv run mutmut results`; list the
survivors of **your** modules and the run's total, and leave the survival budget
to the owner (WP-R §5.4). Every new test is proven non-vacuous once (reintroduce
the defect, show the failure) as usual.

**Lanes never change dependencies.** `hypothesis`, `pytest-benchmark` and
`mutmut` are dev dependencies the owner installed (patch 09). A missing tool, a
missing extra, a package you think you need: **BLOCKED** in the report. No
`uv add`, no `pip install`, no vendored copy, and no `uv lock` — `uv.lock` is
owner-only, and a bare `uv run` re-locks it the moment `pyproject.toml` and the
lockfile disagree.

**Gate — all must hold before you report:**

<!-- r3-lane-commands: the §Gate block, rewritten by WP-H.3 (findings A-6, A-7).
     It used to sit under `r3-lane-commands-deferred` with seven lines the armed
     guard denied (no `--no-sync`, `$(grep …)`, a redirect into a file dispatch
     had sealed 444). Every line here is fed verbatim to the guard by
     tests/r3/test_runbook_lines_pass_the_guard.py, armed and unarmed. -->
```bash
uv run --no-sync ruff check . && uv run --no-sync ruff format --check .
uv run --no-sync mypy
uv run --no-sync pytest
uv run --no-sync python scripts/check_coverage.py
uv run --no-sync prek run --all-files
git ls-files -- <lane paths>
PROVENANCE_TARGETS='<lane paths>' uv run --no-sync scripts/provenance/run_gate.sh --blocking --prerewrite 7de6aed
uv run --no-sync python scripts/provenance/interface_check.py <lane src paths>
```

These are the lane's own loop, and they are **not** an input to the verdict: WP-H.3
took the target list away from the lane (finding A-7 — `.r3-targets` was
unprotected, so a lane could delete it or replace it with a list of one prose file
and the blocking gate then scanned what the lane had chosen). There is no target
file any more: you list your row's paths on the command line, straight from the lane
table (*lane paths* = the `src/` and `tests/` paths of your row, *lane src paths* =
the `src/` ones), and `run_gate.sh --help` prints these same three commands.
`interface_check.py` fails on a removed public name, a changed signature, a changed
dataclass field, base or enum member, or a dropped `__all__` entry (additions are
notes).
The `--prerewrite 7de6aed` written in the block **is** the dispatch pin — the
same value your environment carries as `$R3_PREREWRITE` and git records in
`docs/provenance/prerewrite-rev`; `run_gate.sh --help`, this runbook and the
pin move together, and a WP-G.4 test fails if they drift. A lane never picks
a rev. `prek run --all-files` still calls the gate **report-only** (that hook
always exits 0 until WP-F.5 wires the blocking job).

The verdict that **binds** when you report done is the orchestrator's
`scripts/r3/gate.sh <lane>` (same thing as `scripts/r3/dispatch.sh --gate <lane>`),
run outside every sandbox where the reference is readable (finding G-7) — and, since
WP-H.3, run **after** `scripts/r3/import-lane.sh`, because it judges the imported
branch `wp/R.3-<lane>` in a throw-away tree it builds itself. It shares nothing with
your session: the scan code is the orchestrator's `main` copy of
`scripts/provenance/*` (hash-checked before it runs, so the `run_gate.sh` your tree
carries is never the one that judges you — finding A-6), the pin is
`main:docs/provenance/prerewrite-rev`, and the judged set is your row's derived paths
plus every `src/`/`tests/` path your branch changed, cross-checked against
`LANE.json`. A missing or contradictory input is a refusal (exit 2), never a pass.
Run it again from your own report's numbers: if your loop passed and the
orchestrator's run did not, the difference is in what each of them read, and the
orchestrator's read is the one that counts. Never rewrite `.r3-forbidden` or
`.r3-removal` — the mode, the pin, patch 16 and the gate's own hash check all notice.

Threshold for every file your lane **rebuilt** (Ported/Exposed): 0 % exact and
≤ 1 % shape after the allow-list, in **both** similarity scans. The `prerewrite`
scan masks the committed interface, so keeping a signature is not mistaken for
copying a body; a rebuild that resembles the derived code it replaced fails just
like one that resembles the original. The orchestrator's judged set is your row's
**derived** paths (the ones `.r3-forbidden` lists, which it accepts only while its
hash is the one dispatch recorded) together with everything your branch changed
under `src/` and `tests/`: you can neither shrink it nor widen it, and a branch that
touched a path outside its row is refused rather than scanned quietly. A row path
your branch deleted is named in the gate's output and left to review — a deletion is
not a provenance pass. Run the scripts
exactly as above — their defaults locate the reference themselves, so no
reference path ever appears on your command line (the clean-room guard denies
commands that name it).

**Reading the gate output.** The last lines are the verdict, one per scan:

```
provenance gate: summary
  scan similarity: ran, flagged 0
  scan prerewrite: ran, flagged 0
  scan citations: ran, flagged 0
provenance gate: blocking mode, exit 0
```

- `ran, flagged N` — the scan ran; N is its finding count. Any N > 0 in blocking
  mode ends with `blocking mode, exit 1`, and the report says which file.
- `skipped, flagged -` — the scan did not judge anything. Two honest causes: the
  target list holds no Python file or directory (similarity and prerewrite skip a
  prose/JSON-only list while citations still scan it — a sentence-only CG-5 list
  looks like this), or no reference corpus resolves here. A skip is never a pass:
  if you did not expect it, stop and report it.
- `ran, error (exit 2, see above)` — the scan broke (an unreadable target, an
  unusable corpus): fixable and fatal in blocking mode.
- Blocking mode also refuses to start when a configured reference is missing, and
  names it. That is not your problem to route around: `PROVENANCE_ALLOW_MISSING_REFS=1`
  is the owner's stated opt-out and never a lane's; a lane whose gate cannot read
  the reference reports **BLOCKED: gate reference**.

**Integration smoke (read-only, at the end).** A rebuilt layer is only done when
the integration still compiles against it. Nothing in the integration repository
is a lane's scope and nothing there is written.

This step does **not** run inside a lane, and that is not a false positive to
engineer away (WP-H.4, resolving the owner decision WP-H.2 left open):

- the lane's OS sandbox denies the whole `@R3_DENY_ROOT@` root (default
  `$HOME/github`), which is exactly where the integration checkout lives
  (WP-H.2's A-17 fix: no lane may read any checkout under it); and
- the clean-room guard denies `git worktree add` under `CLEAN_ROOM=1`, because
  putting a revision's tree on disk *is* a read of it (finding G-2).

The narrow fix — point `R3_DENY_ROOT` at `$R3_SHARED` alone — reopens A-17 for
one convenience, so the runbook takes the other branch: the **orchestrator**
runs the smoke, outside any sandbox, against the lane repository, and pastes the
result back to the lane. A lane that reaches this step and finds it cannot run
reports `BLOCKED: integration smoke` and stops there; it does not try to make it
run.

<!-- r3-orchestrator-commands: the orchestrator, unsandboxed, in the integration
     repository where CLEAN_ROOM is unset — see the two reasons above. Not fed to
     the armed guard. -->
```bash
S="$(mktemp -d)/smoke"
git -C ~/github/ha-loxone-miniserver worktree add --detach "$S" main
trap 'git -C ~/github/ha-loxone-miniserver worktree remove --force "$S"' EXIT
cd "$S" && scripts/link-aioloxone.sh "$R3_LANES/<LANE>" && uv sync && uv run pytest -q -x
```

Run the block **as one shell** so the `EXIT` trap fires even when the suite
fails (finding G-14: the old three lines left their worktree behind forever,
and nothing on the aioloxone side ever sees it — that worktree is registered
in the **integration** repository's `worktree list`, not this one's). If your
host runs each command in a fresh shell, the `worktree remove` from the trap
is your explicit last command, and you list
`git -C ~/github/ha-loxone-miniserver worktree list` in the report.

`scripts/link-aioloxone.sh` rewrites the editable `aioloxone` path to the lane
repository (WP-B.1); if it is not there yet, `uv run --with-editable
"$R3_LANES/<LANE>" pytest -q -x` from the throw-away worktree does the same job.
Either way `uv.lock` in the throw-away tree may be rewritten — throw the tree
away, never commit there. No live Home Assistant, no `hass` instance on the
network: the integration's suite runs on `aioloxone.testing`. The orchestrator
lists every failure with the test id when it pastes the result back; **fix
nothing there** — the failure is either the lane's interface drift (then the
lane fixes it here, in the library) or a B package's problem (then it is a note
for that package).

**Out of scope:** files outside your lane's row (except the `__init__.py`
exports your lane owns, `CHANGELOG.md` under `## Unreleased`, and appended
`LIVE-CHECKS.md` entries); `legacy/`; changing a public signature beyond a CG
ruling; editing specs (a spec gap is a **BLOCKED** item in your report, not a
guess); protected files (`uv.lock`, the guards, agent config, licences);
dependencies; the integration repository.

**Report** (`docs/rework/reports/WP-R.3-<LANE>.md`, committed and printed): per
module — AUDIT class before, inputs read, gate numbers after (vs reference and
vs pre-rewrite), `interface_check.py` result; the §5/Improvements items with
their disposition; vectors covered vs present; property and mutation results;
non-vacuity evidence; spec gaps found (BLOCKED items); the integration smoke
result (run by the orchestrator: `BLOCKED: integration smoke` if it could not
run); the lane base commit id in `.r3-removal` and the statement that your branch
holds exactly that one commit plus your own work; exact commands with results,
including the gate's summary lines verbatim; a statement that you did not open
the files `.r3-forbidden` lists. Do not merge; leave `wp/R.3-<LANE>` for review
with `queue/REVIEW-template.md` plus the R.3 checks: the preflight lines re-run
by the reviewer, the lane base commit is the first commit of the branch the
import carried (so no derived body ever preceded your work — WP-H.2 replaced the
old "the removal commit precedes any new code" check, which the lane-repository
layout made unanswerable), every path `.r3-forbidden`
listed is absent from the session's visible tool calls, every vector of the lane
is loaded by a test, `interface_check.py` green, and the gate numbers reproduced.

## Cleanup (orchestrator, as each lane closes)

Nothing merges while `scripts/r3/gate.sh <lane>` exits non-zero — that verdict,
run by the orchestrator outside the sandbox (`scripts/r3/dispatch.sh --gate
<lane>`, against the committed prerewrite pin), not the lane's own in-sandbox run, is the binding
one. WP-H.3 scans the imported branch, so the order is **import, then gate,
then close**: `gate.sh` still reads `LANE.json` and `.r3-forbidden` out of the
lane tree, which `close-lane.sh` deletes. Then, per lane (WP-H.2: the lane is a
separate repository, so the exchange back is patch text and the removal of the
tree is one command):

<!-- r3-orchestrator-commands: the orchestrator, unsandboxed, after the lane is
     imported and reviewed (WP-H.2). Not a lane command. -->
```bash
scripts/r3/import-lane.sh <lane>       # refuses any patch outside the row
                                       # and the owner-only list (CHANGELOG.md,
                                       # LIVE-CHECKS.md, the lane's report)
                                       # leaves branch wp/R.3-<lane>: a preamble
                                       # commit that removes the derived paths
                                       # and restores the stubs (the removal a
                                       # reviewer reads), then the lane's commits
scripts/r3/dispatch.sh --gate <lane>   # the binding verdict, after the import
                                       # (WP-H.3: it judges branch wp/R.3-<lane>
                                       # from this checkout's base ref and the
                                       # dispatch record, so run it before close)
# the owner reviews and merges or drops wp/R.3-<lane> — never the orchestrator
scripts/r3/close-lane.sh <lane>        # refuses while the lane is dirty or the
                                       # tip differs from what the import carried
git -C ~/github/aioloxone worktree list            # only $R3_SHARED and .wt/ entries (A-17)
git -C ~/github/ha-loxone-miniserver worktree list # no leftover integration smoke worktree (G-14)
```

During R.3 there are **no scratch copies and no extra worktrees**: a lane
tree exists only at `$R3_LANES/<lane>`, is created by `build-lane-repo.sh`,
and dies by `close-lane.sh` — the import has already copied nothing (the
commits live in the shared repository as branch `wp/R.3-<lane>`, so removing
the lane cannot destroy imported work). The lane's `.r3-*` markers and
`LANE.json` die with the directory; the orchestrator's
`$R3_SHARED/.r3-lane-state/<lane>` row is the orchestrator's own record and
may stay until the wave is reported. A lane closed without this section is
exactly the state `dispatch.sh` refuses to dispatch into: it fails on the
existing lane directory or the existing branch and names both.
