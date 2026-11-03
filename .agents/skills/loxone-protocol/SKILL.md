---
name: loxone-protocol
description: "Loxone Miniserver protocol facts with evidence tags: HTTP and websocket transport, token auth and encryption, secured commands, binary framing, LL response-code algebra, close codes, structure file, control types and verified semantics. Use whenever you read, write or review code, tests or docs that build a Miniserver command, parse a reply or event table, map a control type, or claim how a Miniserver behaves."
license: Apache-2.0
metadata:
  version: "1"
  owner: aioloxone maintainers
  canonical: aioloxone
---

# Loxone protocol

Facts about the Miniserver, each with its evidence tag. Treat the tag, not the tone.

| Tag | Meaning | Source |
|---|---|---|
| **[D]** | Documented by Loxone | *Communicating with the Miniserver* v17.0 and *Structure File* v17.0 (both 31.3.2026) |
| **[O]** | Observed on a real Miniserver | the maintainer's Gen 1 Miniserver, fw 17.2.8.28 (2026-09 live checks, 2026-10 read-only captures) |
| **[R]** | Reverse-engineered from Loxone Config 17.2.8.28 | absence in the binary is not proof |
| **[X]** | Another implementation or community source | lxcommunicator, ioBroker, openHAB, homebridge-loxone-proxy |
| **[I]** | Inferred, unverified | — |
| **[P]** | Policy of this library (a decision, not a hardware claim) | `docs/contract.md`, owner decisions, `docs/spec/*` §Evidence tags |

## Rules (apply to every change)

1. **Tag every protocol statement** you add to code comments, docstrings, docs, test names
   or PR text with one of the tags below. Never promote [I], [X] or [R] to fact in prose.
2. **`Code 200` proves nothing.** An unknown io command answers `Code 200` with value `"0"`,
   the same as a real zero [O]. Confirm a write by reading the state back from the event
   stream. `Code 500` shows the command name exists; `LL Code 404` means unknown command.
3. **Inferred semantics go behind a named helper** (one pure function, e.g.
   `alarm_arm_value`, `ventilation_timer_command`) plus a `LIVE-CHECKS.md` entry
   (skill `live-check`). The helper is the one line to flip when hardware disagrees.
4. **Hand-written expected values can encode a wrong belief.** A test expectation for
   hardware semantics (alarm direction, ventilation, meters, light moods) is trusted only
   after a live check confirmed it; until then the test name or docstring says
   `unverified (LC-<n>)`.
5. **Command words and routes are case-insensitive; path arguments are not** [O]. The user
   segment of `getkey2/{user}` and `getvisusalt/{user}` is case-sensitive, and an unknown or
   mis-cased user gets a fabricated salt (SHA256), not an error [O]. Keep the Structure
   File's camel-case spellings.
6. **Secrets stay in one place.** Key exchange, hashes, tokens and visualisation passwords
   live in `src/aioloxone/protocol/` (crypto, token state machine) and are redacted by
   `src/aioloxone/redaction.py`. Auth replies (`getkey*`, `getjwt`, `refreshjwt`,
   `getvisusalt`, …) are never forwarded to state callbacks. NFC `lastcode`, `lasttag`
   and `events` never leave the library.
7. **Branch on the payload, not the transport.** LL key spelling varies per endpoint
   (`code` vs `Code`), some endpoints return bare JSON, and port 443 may be plain HTTP [O].
8. **Never fabricate.** Six control families are known "fiction both ways" — they were
   shipped reading states real Miniservers never send and sending commands they do not
   know; the settled list is in [reference/controls.md](reference/controls.md) and restated
   per family in `docs/spec/controls/` (e.g. `audio.md` §Fiction,
   `access-security.md` §PresenceDetector). Before mapping a state or command, find it in
   [reference/controls.md](reference/controls.md) or the v17 PDFs. If it is not there, it
   is [I] and needs a live check.
9. **Unknown control types are tolerated:** log once at DEBUG and expose nothing.
10. **Never contact real hardware from an agent.** Use the fake Miniserver
    (`aioloxone.testing.FakeMiniserver`) and recorded frames. Evidence from hardware comes
    from the owner through a live check.

## Where to look

| Question | Reference |
|---|---|
| Ports, TLS, bootstrap order, discovery, Remote Connect | [reference/transport-and-auth.md](reference/transport-and-auth.md) |
| getkey2/getjwt, hashes, token lifecycle, encryption, secured commands | [reference/transport-and-auth.md](reference/transport-and-auth.md) |
| Header bytes, binary table layouts, UUID byte order, time bases | [reference/framing-and-codes.md](reference/framing-and-codes.md) |
| HTTP/LL codes, close codes, LL algebra, codes beyond the PDF | [reference/framing-and-codes.md](reference/framing-and-codes.md) |
| `msInfo`, `globalStates`, control fields, `restrictions`, `jLocked`, statistics, weather | [reference/structure-file.md](reference/structure-file.md) |
| Control types: states, commands, HA mapping, fiction list, verified semantics | [reference/controls.md](reference/controls.md) |
| What still needs a live check before code depends on it | [reference/verification-debt.md](reference/verification-debt.md) |

## Checklist before you commit protocol code

- [ ] Every new command string and state key is tagged and found in a reference file.
- [ ] Writes are verified by read-back in the code path or the test (not by `Code 200`).
- [ ] Inferred behaviour sits behind a named helper and has an `LC-<n>` entry.
- [ ] Time values use the right base (2009 UTC, 2009 local, Unix s, Unix ms, since midnight).
- [ ] No secret reaches a log line, an exception message, `__repr__` or a callback.
- [ ] Tests run against `FakeMiniserver` or recorded frames, never a real host.
- [ ] Recorded fixtures under `tests/fixtures/recorded/` were added, not edited.

## Per repository

- **aioloxone:** this skill is canonical here. Protocol questions go into this repo's
  `LIVE-CHECKS.md`. Protocol code lives only in `src/aioloxone/protocol/` (sans-I/O) and
  `src/aioloxone/transport/`.
- **ha-loxone-miniserver:** vendored copy, do not edit here; change it in aioloxone. The
  integration contains **no** protocol code: no command strings built from parts, no
  binary parsing, no auth. If a mapping needs a new command, add a typed method to
  aioloxone first. HA mapping questions go into the integration's `LIVE-CHECKS.md`.
