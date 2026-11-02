# WP-F.11: LIVE-CHECKS.md clean-room rewrite — neutral helper lines, F#21 correction

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/F.11-live-checks-clean-room` off `main` |
| Depends on | nothing |
| Runs in parallel with | WP-F.6 … WP-F.10. They only **append** entries at the end of `## Open`; this package edits existing entries in place. Rebase whichever merges second; conflicts are limited to the tail of `## Open` |
| Size | S (≈ half a day) |
| Blocking | **Must merge before any R.3 lane starts** (wave 1). Every lane's implementer may read `LIVE-CHECKS.md` (`RUN-R.3.md`) |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-F.11 -b wp/F.11-live-checks-clean-room main
cd ~/github/wt/aioloxone-F.11
```

Read first:
- `AGENTS.md`.
- `docs/rework/prompts/WP-R-clean-room-rewrite.md` §3. The allow-list row: "`LIVE-MINISERVER-CHECKS`
  / `LIVE-CHECKS` entries (results are facts; the spec team rewrites any entry that quotes
  code)".
- `docs/rework/queue/RUN-R.2a.md`, paragraph **"Your role"** (binding: you are the spec team).
- `docs/rework/queue/RUN-R.3.md` (the implementer allow-list).
- The skill `live-check` (entry format).
- `LIVE-CHECKS.md`.
- The `docs/spec/` sections each entry names, so the new *Helper* line can point at the
  spec's named helper.

**Files this package may edit:** `LIVE-CHECKS.md` (in place: the *Helper*, *The doubt(s)* and
*Fail* lines of the entries listed below, plus the F#21 text), and your report. This is the
one package allowed to edit existing entries rather than append, by the WP-R §3 mandate quoted
above. Ids, results, dates and *Settled* outcomes stay untouched.

## Goal

Every R.3 implementer may read `LIVE-CHECKS.md`, so the file must contain no old-project
identifiers, module paths, `file:line` positions, or descriptions of what the old code did.
About 28 entries still contain them.

## Findings

### S-77 — major (clean room) — `LIVE-CHECKS.md` still names old-project code
- Roughly 28 entries cite old-project helper names, module paths, archive-directory paths,
  `file:line` positions, or "the old project did X" sentences. The affected entries:
  - F#8, F#9, F#10, F#11, F#12, F#20, F#21, F#28;
  - LC-A.3-1, LC-A.3-2, LC-A.4-1, LC-A.5-1, LC-A.8-1, LC-A.8-2;
  - LC-A.9-1 … LC-A.9-7;
  - LC-A.10-1, LC-A.10-2, LC-A.10-5;
  - LC-A.11-1, LC-A.11-5, LC-A.11-8;
  - LC-A.12-3, LC-A.12-9;
  - the file preamble (lines 3–8);
  - the lines near 339 and 954.
- List them yourself with:

  ```bash
  awk '/^### /{h=$0} /legacy\/|_api\/|[Ff]ork/{print h}' LIVE-CHECKS.md | sort -u
  ```

- WP-R §3 requires the spec team to rewrite such entries. `RUN-R.3.md` lets implementers read
  the file.
- F#21 also says the `codeDate` wire format is undocumented. SF v17 .txt 3857-3858 documents
  it: "unix timestamp in milliseconds from the latest change of some code".
  `controls/access-security.md:100` already says so.

## Deliverables

1. For every entry the `awk` command lists, rewrite the **Helper** line to name the
   **new-design** helper and the spec section that defines it. Example shape: "the framing
   decoder's estimated-header rule (`docs/spec/protocol.md` §2.4–2.5)".
2. Rewrite every *doubt* or *Fail* sentence that describes old code ("the old client did X",
   "port target …") as a behaviour statement with its evidence tag ("[I] the decoder assumes X;
   no observation records it").
3. Rewrite the file preamble (lines 3–8) without the old project's name, commit or review-file
   path. Keep the meaning: the `F#` entries were carried over from an earlier review list and
   keep their numbers.
4. **F#21:** split doubt (1) into "[D] `codeDate` is Unix milliseconds (SF v17 NfcCodeTouch
   states)" and the remaining open doubt (whether firmware follows it, and the auth-event
   trigger).
5. Keep every id, *Result:* line, date and *Settled* outcome exactly as it is. Change no pass
   or fail criterion beyond the wording. Note any criterion that only made sense against old
   code in the report, for the owning package.
6. In the report, list three items outside `docs/spec/` for the owner. These are files on, or
   reachable from, the implementer allow-list that carry old-project words or references:
   - `docs/controls/security.md`;
   - `docs/decisions/A.11-ventilation-model.md` (cited by `docs/spec/controls/ventilation.md`;
     WP-F.10 removes that pointer);
   - the fixture file in `tests/fixtures/structure/` whose name carries the old project's name
     (WP-F.9 removes the pointer to it).

## Tests / verification of the fix

- The `awk` command above prints nothing.
- `grep -nE '\.py:[0-9]+|legacy/|_api/|[Ff]ork' LIVE-CHECKS.md` is empty, and the RUN-R.2a.md
  gate grep, pointed at `LIVE-CHECKS.md` instead of `docs/spec`, is empty too.
- `git diff --stat` touches `LIVE-CHECKS.md` and your report only. Then compare old and new
  with `git diff --word-diff LIVE-CHECKS.md`: no `**Result:**` value and no id changed.

## Out of scope

- Adding or removing entries; changing results.
- Any file other than `LIVE-CHECKS.md` and your report. The owner items are reported, not
  edited.
- Code.

## Rules

- **Spec-team rules:** `RUN-R.2a.md` "Your role" applies in full. You may read the old
  project's material to understand an entry, but what you write contains **no** old-project
  identifiers, paths, `file:line` positions, docstrings, or any word the RUN-R.2a.md gate
  pattern forbids.
- No secrets, IPs, serials or real house data.
- Never contact a Miniserver or Home Assistant. No `mcp__loxone__*` tools.
- Commits: conventional (`docs(live-checks): …`). **No AI attribution trailers** (no
  `Co-Authored-By`, no `Assisted-by`) and no `Signed-off-by` added by you. **Never push.**

## Verification commands

```bash
cd ~/github/wt/aioloxone-F.11
awk '/^### /{h=$0} /legacy\/|_api\/|[Ff]ork/{print h}' LIVE-CHECKS.md | sort -u   # empty
grep -nE '\.py:[0-9]+|legacy/|_api/|[Ff]ork' LIVE-CHECKS.md   # empty
# plus: the RUN-R.2a.md gate grep with LIVE-CHECKS.md as its target prints nothing
uv run python scripts/provenance/citations.py LIVE-CHECKS.md
uv run prek run --all-files
```

## Report

`docs/rework/reports/WP-F.11.md`, committed and printed. It contains:
- each rewritten entry id, with one line on what changed;
- the F#21 correction;
- any criterion flagged for its owning package;
- the three owner items outside `docs/spec/`.

Do not merge.
