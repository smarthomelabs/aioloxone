---
name: review
description: "Reviews a diff in aioloxone or ha-loxone-miniserver and reports findings in a fixed format: correctness, async and thread safety, secrets, protocol evidence, test non-vacuity, Home Assistant rules and deprecations, unique_id stability, changelog and AI disclosure. Use when asked to review a branch, a PR, uncommitted changes or a patch, including Copilot code review. Review only: it never edits files."
license: Apache-2.0
metadata:
  version: "1"
  owner: aioloxone maintainers
  canonical: aioloxone
  upstream: home-assistant/core@e352a161d42f8c5eaddba73610763d049fe2e6fb .claude/skills/ha-review/SKILL.md
---

# Review

## Scope

- Unless told otherwise, review the branch plus uncommitted changes against the base:
  resolve `BASE_REF` to `upstream/main`, else `origin/main`, else `main`, and read
  `git diff "$(git merge-base "$BASE_REF" HEAD)"` plus `git status --short`.
- Read the producing side of every value the new code consumes (defaults, fallbacks,
  callbacks), not only the diff. For state added to an entity, transport or model, find
  where it is reset on reconnect, reload or structure change.
- Just review. Do not edit, commit, push or comment anywhere. You may run read-only checks:
  `uv run pytest <path> -x -q`, `uv run mypy`, `uv run ruff check .`. Never contact a real
  Miniserver or Home Assistant.

## What to check

Work through [reference/checklist.md](reference/checklist.md). The items that most often
decide the verdict:

1. **Secrets** reach a log, exception text, `__repr__`, the event bus, diagnostics or a
   fixture (tokens, hashes, keys, visu passwords, NFC `lastcode`/`lasttag`/`events`,
   serial/MAC, IPs). Always `[CRITICAL]`.
2. **Write treated as success** because of `Code 200`, or an entity state set optimistically
   from a command instead of the read-back.
3. **Protocol claim without evidence:** a new command, state key, argument order or code
   meaning with no tag ([D]/[O]/[R]/[X]/[I]) and no `LC-<n>` entry for [I]/[X]/[R]
   (skill `loxone-protocol`).
4. **Async/thread safety:** blocking I/O in the loop; loop APIs called from a thread
   (HA runs plain `def` service handlers in the executor); un-owned tasks; sync callback
   awaited.
5. **Tests:** a regression test with no non-vacuity proof in the PR text; integration tests
   that mock HA APIs instead of using the real `hass` fixture and
   `hass.services.async_call(..., blocking=True)`; expected values for hardware semantics
   with no live check.
6. **Integration only:** unique_id or device identifier format changed; hard-coded English;
   `_attr_icon`; `entity_id` set by code; a deprecated HA API from the calendar in skill
   `ha-integration-dev`; protocol code in the integration.
7. **Process:** no `## Unreleased` CHANGELOG line for a user-visible change; a commit by an
   agent carrying `Signed-off-by`; any `Co-Authored-By:`/`Assisted-by:` trailer (the project
   forbids AI attribution trailers; disclosure belongs in the PR description); an edited file under `tests/fixtures/recorded/`.

If the diff touches `quality_scale.yaml` (integration), verify each added or changed rule with
skill `ha-quality-scale` and include the result.

## Verification

Before reporting, re-check each finding: open the code at the cited line, confirm it on the
base branch when you mark it pre-existing, and confirm any suggested fix does not break
another rule in this skill. Drop findings you cannot substantiate.

## Output format

One line per finding, file and line where possible, then the overall assessment:

```
1. [CRITICAL] src/aioloxone/transport/session.py:143 - token hash logged at DEBUG via f-string
2. [PROBLEM] the integration package, cover entity (line 87) - position set from the command, not read back
3. [SUGGESTION] tests/test_alarm.py:45 - add the non-vacuity note for the arm-home regression test
4. [NIT][PRE-EXISTING] src/aioloxone/errors.py:12 - unused constant
Overall assessment: request changes.
```

- Categories: `[CRITICAL]` (security, data loss, writes the wrong thing to hardware),
  `[PROBLEM]` (bug or rule violation), `[SUGGESTION]`, `[NIT]`.
- Add `[PRE-EXISTING]` after the category when the issue exists on the base branch and the
  change only touches or sits next to it; pre-existing findings alone never make the
  assessment "request changes".
- Assessment is one of: approve, request changes, comment.
- Do not list what is already good.

Adapted from Home Assistant core's `ha-review` skill (Apache-2.0,
home-assistant/core@e352a161d42f8c5eaddba73610763d049fe2e6fb).
