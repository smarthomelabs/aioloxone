---
name: live-check
description: "Drafts LIVE-CHECKS.md entries that turn an unverified belief about Miniserver behaviour into a question the owner answers on real hardware: helper, doubt, read-only observation first, exact test, pass and fail criteria, recorded result. Use when code depends on inferred or undocumented Loxone semantics, when a test's expected value encodes hardware behaviour, when a reply looks like success but nothing was read back, or when you need evidence from a real device. The agent drafts; it never runs the check."
license: Apache-2.0
metadata:
  version: "1"
  owner: aioloxone maintainers
  canonical: aioloxone
---

# Live checks

A test can only prove the code does what we *believe* the Miniserver wants. A live check is
how a belief becomes evidence. An inverted alarm arm direction (arm-home sending the
arm-away command) once shipped with 707 green tests because the tests encoded the same
wrong guess; one live check settled it, and the settled rule is
`docs/spec/controls/access-security.md` §Alarm [O 2026-09-13]
([reference/worked-examples.md](reference/worked-examples.md)).

## Hard limits for agents

1. **You draft entries. You never run a check.** No command to a real Miniserver,
   Audioserver, intercom or Home Assistant instance, not even a read, unless the owner gave
   an explicit go **in the current conversation** for that exact action.
2. **Never write to real hardware.** No `jdev/sps/io/...` commands, no MCP tools that set
   lights, blinds, switches, gates or scenes, no `setMeterReading`, no lock/unlock, no
   `killtoken` on someone else's token. The owner sends writes.
3. **Code 200 proves nothing.** An unknown command answers `Code 200` / `"0"`. Every Test step
   that writes names the state to read back and the value that counts as a pass.
4. **Read-only first.** Every entry starts with a passive observation: watch the control's
   states while the owner drives it from the Loxone app. This often answers the question
   without guessing a write command (the LightsceneRGB lesson).
5. **Redact** results before they enter the repo: no serials, MACs, IPs, hostnames, user
   names, project or room names, tokens, hashes, NFC `lastcode`/`lasttag`/`events`
   (skill `untrusted-input`).

## When an entry is required

- A command word, argument order or state meaning is tagged [I], [X] or [R] in skill
  `loxone-protocol`, and code now depends on it.
- A test asserts a hardware semantic (alarm direction, ventilation, meter classes, light
  moods, cover direction, units, time bases) that no check has confirmed.
- A reply was treated as success without a read-back.
- A user report contradicts the current belief.

## Procedure

1. Put the belief behind **one named pure helper** (e.g. `alarm_arm_value`,
   `ventilation_timer_command`) so the fix is a one-line flip. Reference the entry id in the
   helper's docstring: `Unverified: LC-<n> in LIVE-CHECKS.md`.
2. Add the entry to the repo's `LIVE-CHECKS.md` with the template in
   [reference/entry-template.md](reference/entry-template.md). Next free id `LC-<n>`;
   ids are never reused.
3. File it under **Blocking** if the helper sends a command to hardware (a wrong guess moves
   something or changes security state), else under **Non-blocking**.
4. Mark the dependent tests: docstring `unverified (LC-<n>)`. Do not delete them.
5. In the PR text, list the new `LC-<n>` ids under "Needs a live check".
6. Stop. The owner (or a volunteer with the hardware) runs it and reports the raw result.
7. When a result comes in, record it in the entry (Result line, outcome heading), update the
   helper and its tests in the same PR, update the evidence tag in `loxone-protocol`, and
   move the row out of that skill's verification-debt list.

## Outcomes

| Heading | Meaning | Then |
|---|---|---|
| `CONFIRMED <date>` | hardware agrees with the helper | tag becomes [O]; remove `unverified` |
| `RESOLVED <date>` | hardware disagreed; helper fixed | fix + regression test that fails on the old value (non-vacuity) |
| `CONFIRMED NEGATIVE <date>` | the assumed command or state does nothing | remove or redesign the feature; do not guess the next command |
| `INCONCLUSIVE <date>` | the test setup could not answer (e.g. an unconfigured block) | write what setup would settle it; entry stays open |

## Per repository

- **aioloxone `LIVE-CHECKS.md`:** protocol questions: command words, argument order, reply
  shapes, close codes, time bases, auth behaviour. Read-only observation uses the CLI:
  `uv run aioloxone watch --uuid <control-uuid>` prints one control's states labelled from
  the structure file and never sends a command (the owner runs it with their credentials).
- **ha-loxone-miniserver `LIVE-CHECKS.md`:** HA mapping questions: which entity state the
  user sees after an action, device classes, units, availability during a restart. Observe
  with the entity's state in HA Developer Tools on the owner's instance, run by the owner.
  A protocol question found here gets its entry in aioloxone instead, linked from here.
