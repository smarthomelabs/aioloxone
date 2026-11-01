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

## 0.0.1 - 2026-10-31

Placeholder release that reserves the name; no functionality yet.
