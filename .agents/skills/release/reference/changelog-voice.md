# CHANGELOG voice

Format: [Keep a Changelog](https://keepachangelog.com). The file starts with a short header
saying what the version numbers are and what ids mean (finding ids like `PS-27`, `LC-12`,
issues as `#nnn`). Every PR adds its lines under `## Unreleased`.

## How entries read

- **User impact first.** Start with what the user notices or must do, then the cause, then
  the internal detail. A reader who stops after the first sentence must know whether the
  change affects them.
- **Plain sentences**, second person where it helps ("your keypad codes"), no marketing, no
  "improved", "enhanced", "robust".
- **Concrete.** Name the entity, service, state, option or command. Say what changed for
  automations, statistics and entity ids.
- **Traceable.** Finding ids, `LC-<n>` live-check ids, issue numbers and short commit hashes
  (`4230276`) in parentheses where they help a maintainer.
- **Honest about evidence.** Say when something is not yet verified on hardware ("live check
  LC-29 is still open").
- **Security fixes** say what leaked, where to, and whether the user must act.
- One bullet per change; bullets may run several lines. No empty sections.

## Example

```markdown
## 1.1.1 - 2026-10-31

A privacy hotfix: codes typed on an NFC Code Touch no longer reach the event bus, the
recorder database or the debug log files.

### Fixed

- The NFC Code Touch streams how each person authenticated: the `lastcode` and `lasttag`
  states carry the typed code and the held tag. Both were forwarded unfiltered on the event
  bus and written to the debug log, so keypad codes ended up in the recorder database and in
  log files (PS-27). Both paths now strip the reader's credential states, resolved once from
  the structure file. Check any automation that read those uuids from the event; the
  access event with the user and time is unchanged (`df019c4`).
```

## Per repository

- aioloxone: entries speak to library users (integration authors, CLI users): API names,
  exception types, behaviour on the wire. Mention the minimum firmware when it matters.
- ha-loxone-miniserver: entries speak to Home Assistant users: entities, services, repairs,
  options, what to do after upgrading. Name the aioloxone version when the pin changes.
