# Changelog

All notable changes to this project are documented in this file. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), the version
numbers follow [Semantic Versioning](https://semver.org/). Work-package ids
(`A.4`) point at `docs/rework/prompts/`, and `F#<n>` / `LC-…` ids at
`LIVE-CHECKS.md`.

## Unreleased

Importing `aioloxone` gives you the session contract and the error
hierarchy — types, guards and schemas only. Nothing can talk to a
Miniserver yet: the implementations arrive with the transport work
packages (A.3–A.7).

### Added

- Typed lighting and input controls (`aioloxone.controls.lighting`,
  `aioloxone.controls.inputs`): every LightControllerV2, Dimmer,
  ColorPickerV2, LightsceneRGB, CentralLightController, Switch,
  TimedSwitch, Pushbutton, UpDownLeftRight (digital and analog), Slider,
  ValueSelector, Radio, TextInput and InfoOnly sensor block now arrives
  as a typed class with documented state streams decoded to Python types
  and exact command builders (`changeTo/…`, `hsv(…)`, `temp(…)`,
  `presence/on`, rocker pulse/hold, …). Digital values decode through
  one shared rule that gets `"0"`, `0` and empty values right (the
  shared upstream bug read `"0"` as on), analog streams drop the −1
  sentinel, and every guessed hardware rule names its live check
  (`LC-A.9-1` … `LC-A.9-7`) instead of hiding in code. Guides:
  `docs/controls/lighting.md`, `docs/controls/inputs.md`.
- The typed structure model (`aioloxone.structure`): one pure, tolerant
  parse turns `LoxAPP3.json` into frozen dataclasses — Miniserver
  identity, rooms and categories resolved into every control, sub-controls
  inline, restriction bits and the `jLocked` lock decoding, format and
  temperature-unit parsing, firmware-version helpers, one uuid index whose
  credential-state rule keeps NFC codes from ever leaving the library
  unredacted (PS-27, F#21), and a structure `diff()` for the reload path
  and dynamic devices. The parsed `Structure` is the shape the session
  contract promises (A.2). Open questions ride along as live checks:
  LC-A.8-1 (restriction bits in the wild), LC-A.8-2 (sunrise/sunset
  units), F#28 (locks never observed locked) (A.8, R4 §2.9).
- The session contract (`docs/contract.md`): `snapshot()`, the push API
  (`subscribe(uuid, cb)`, `subscribe_events`, `subscribe_connection`,
  `subscribe_structure_changed`), typed commands with declarative
  read-back verification, and one event union — a state value is only
  `confirmed` once the Miniserver reported it, because a `Code 200`
  reply never proves a write (A.2, R4 §2.8). Every data shape mirrors
  `schema/contract-v1.json` so a Go daemon can implement the same
  contract, and `CONTRACT_VERSION` says which version a document speaks.
- The `LoxoneError` hierarchy (`aioloxone.errors`): connection, auth,
  command and unsupported branches with the documented close-code
  mapping (4003 blocked and 4006 disabled are fatal). Messages and
  `str()` carry no secret, host, serial or token. Whether firmware 17
  ever sends 477 "invalid token" is open — live check LC-A.2-1.
- The conformance-corpus format v1 (`docs/corpus.md`,
  `schema/corpus-v1.json`) with a stdlib loader
  (`aioloxone.testing.corpus.load_corpus`) and a synthetic sample entry
  (`tests/corpus/sample-minimal`, layouts [D] from the v17 documents):
  recorded frames, the decoded events a conforming implementation must
  produce, and command wire forms, so Python and loxstudio's Go codec
  can run the same fixtures.
- A buildable, typed `aioloxone` 0.0.1 package with the six layer directories
  (`protocol/`, `transport/`, `structure/`, `controls/`, `testing/`, `cli/`)
  so that later work packages only add modules.
- The PyLoxone protocol code (`pyloxone_api`, fork commit `d266d8e`) with its
  full git history under `legacy/` as the porting reference. It is not
  packaged and never appears in the wheel or sdist.
- Every quality gate exists from the first commit: ruff (target `py313` on
  purpose, see `docs/decisions/A.1-dependency-set.md`), `mypy --strict` on
  sources and tests, pytest with a per-module coverage floor above 95 %,
  `prek`, CI on Python 3.13 and 3.14 on Linux and macOS, and a release
  workflow that publishes from a published GitHub release through PyPI
  trusted publishing only — no API tokens.

- Wire framing and the binary event tables (`aioloxone.protocol.framing`,
  `aioloxone.protocol.tables`): the 8-byte header, the strict header→body
  state machine (`FrameDecoder`), and decoders for value, text, daytimer
  and weather tables — so pushed states, keepalives and restart
  announcements arrive as typed messages (A.3, layouts in
  `docs/protocol/framing.md`). Daytimer and weather states are decoded at
  all: the old fork returned nothing for both. The estimated-length flag
  follows the published document (first bit of the info byte, v16.0 p. 20)
  rather than the fork's bit 7 — LC-A.3-1 keeps the hardware confirmation
  open, and so do LC-A.3-2 (daytimer table on firmware 17) and LC-A.3-3
  (the weather forecast entry's timestamp epoch).
- LL text-reply parsing (`aioloxone.protocol.ll`): both key spellings
  (`Code`/`code`), bare-JSON and HTML-error replies, and recognition of
  the authentication commands whose replies must never reach subscribers
  or logs unredacted (A.3, R4 §2.8).
- `LoxoneProtocolError`, raised for wire violations — a bad header, a
  body without a header, a body that overruns its declared length, an
  unknown identifier. The transport (A.6) reconnects on it instead of
  misparsing the rest of the stream.
- Eight new conformance-corpus entries (`framing-estimated`,
  `framing-keepalive`, `framing-out-of-service`, `ll-dialects`,
  `tables-value-basic`, `tables-text-alignment`, `tables-daytimer`,
  `tables-weather`), a replay helper (`aioloxone.testing.replay`) that
  runs every entry through the decoder in both the strict wire form and
  the recorded logical form, and the replay test for
  `tests/corpus/sample-minimal` that the A.2 report promised but never
  existed — the fixture itself decodes exactly as documented
  (`docs/rework/reports/WP-A.2.md` finding 1). The loader's expected-type
  list is now pinned to the schema enum, so the two cannot drift
  (finding 2).

- Climate and schedule controls (`aioloxone.controls.climate`,
  `aioloxone.controls.daytimer`): typed `IRoomControllerV2`,
  `IRoomController`, `AcControl`, `ClimateController`, `ClimateControllerUS`,
  `Ventilation`, `Daytimer`, `IRCDaytimer`, `IRCV2Daytimer` and
  `PoolDaytimer`, with a neutral mode/action vocabulary for the integration
  to map onto, and one command builder per documented command — including
  `increasetemperature`/`decreasetemperature`, `setFan` and `setAirDir`,
  which the old fork never had (A.11, Structure File v17).
  Three user-visible corrections come with it. An override now sends the
  documented `override/{modeId}/[{until}]/[{temp}]` instead of putting a
  temperature where the end time belongs, so a requested 21.5 °C arrives as
  `21.5` and not as `21.500000000000004` in the wrong slot (fork
  `climate.py:262`). Ventilation was redesigned from the document rather than
  ported: the fork's `setMode` presets and its `Low`/`Medium`/`High`/`Auto`/
  `Away` table do nothing on real hardware (*CONFIRMED NEGATIVE 2026-09-13*),
  so speed is now the self-reverting `setTimer` override and the presets are
  the block's own `timerProfiles`, with "automatic" as `setTimer/0`
  (`docs/decisions/A.11-ventilation-model.md`). And one temperature-unit rule
  now covers the library: a whole `°F`/`°C` token in the format decides,
  otherwise the Miniserver's setting, so a label like `%.1f°C Fußboden` is no
  longer read as Fahrenheit. Daytimer schedules are decoded at last — the
  fork discarded the table — into a `DaytimerSchedule` that answers "what is
  this schedule doing at that moment", across midnight, with no clock of its
  own. Nine live checks carry what hardware has not confirmed: LC-A.11-1 (the
  override argument order and where a mode id stops being one), LC-A.11-2
  (AcControl's unnamed modes 1-5), LC-A.11-3 (override-reason wording),
  LC-A.11-4 (the legacy controller's argument syntax), LC-A.11-5 (the
  schedule preset during a non-timer override), LC-A.11-6 (the Ventilation
  write path, owner's house after B.10), LC-A.11-7 (the Eco+ limit commands),
  LC-A.11-8 (which mode id is which weekday, and the daytimer sub-control
  type strings) and LC-A.11-9 (a schedule window that wraps past midnight).

## 0.0.1 - 2026-10-31

Placeholder release that reserves the name; no functionality yet.
