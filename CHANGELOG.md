# Changelog

All notable changes to this project are documented in this file. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), the version
numbers follow [Semantic Versioning](https://semver.org/). Work-package ids
(`A.4`) point at `docs/rework/prompts/`, and `F#<n>` / `LC-…` ids at
`LIVE-CHECKS.md`.

## Unreleased

The project scaffolding is in place; importing `aioloxone` still gives you an
empty namespace.

### Added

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
