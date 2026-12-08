---
name: release
description: "Prepares a release of aioloxone or ha-loxone-miniserver: CHANGELOG section in the project voice, SemVer version bump in the right files, library pin, checks, and the release-notes text. Use only when the user asks to prepare a release or a pre-release. It prepares a branch and text; a human tags, pushes and publishes."
license: Apache-2.0
disable-model-invocation: true
metadata:
  version: "1"
  owner: aioloxone maintainers
  canonical: aioloxone
---

# Release

You prepare. A human reviews, signs off, tags, pushes and publishes. Never run `git push`,
`git tag`, `gh release`, `uv publish`, `twine` or anything that uploads.

## Versioning

- SemVer for both repositories, separately: `MAJOR.MINOR.PATCH`; pre-releases
  `MAJOR.MINOR.PATCH-beta.N` (PEP 440 form in `pyproject.toml`: `1.2.0b1`).
- MAJOR: a removed or renamed public API (aioloxone), a removed entity, service, unique_id
  format change or raised Home Assistant minimum (integration).
- Tag: `v<version>`, created by the human on the release commit.

## Steps

1. **Collect.** `git log --oneline <last-tag>..HEAD` and the `## Unreleased` section of
   `CHANGELOG.md`. Every user-visible change in the log must appear there; ask about any that
   does not.
2. **Write the section** in the project voice
   ([reference/changelog-voice.md](reference/changelog-voice.md)): rename `## Unreleased` to
   `## <version> - <YYYY-MM-DD>`, add a fresh empty `## Unreleased` above it, open with one
   or two sentences on what a user notices, then `### Added` / `### Changed` /
   `### Fixed` / `### Removed` / `### Security` (Keep a Changelog), and a
   `### Breaking / migration` block when MAJOR or when users must act.
3. **Bump the version** (one commit `release: <version>`):

   | Repo | Files |
   |---|---|
   | aioloxone | `pyproject.toml` `[project] version`; `uv lock` to refresh `uv.lock` |
   | ha-loxone-miniserver | the integration package's `manifest.json` `version`; the exact pin `aioloxone==x.y.z` in `manifest.json` `requirements` (and the same pin in `pyproject.toml` / `uv.lock`); `hacs.json` `homeassistant` when the minimum HA version changes |

4. **Check.** `uv run prek run --all-files` and `uv run pytest` pass. Integration: the CI
   matrix (minimum HA, latest, beta) is green on the release branch; the pinned aioloxone
   version exists on PyPI (a human confirms); `manifest.json` `version` equals the planned tag.
   Then run the release gates locally, before the tag, exactly as `release.yaml` runs them after
   it: `uv build && uv run python scripts/check_package_contents.py dist` (it prints what each
   artefact carries and fails on repository-process files — finding L-16 was a 523-file sdist),
   and for tag `v<x>` the pair `dist/aioloxone-<x>.tar.gz` and `dist/aioloxone-<x>-py3-none-any.whl`
   must exist. A gate that only runs after the tag reports too late to be a gate.
5. **Hand over** a message to the human containing: the branch name, the commands they run
   (`git tag -s v<version>`, `git push origin v<version>`, and creating a **full GitHub
   release**, not just a tag, with the CHANGELOG section as notes; mark `-beta.N` as a
   pre-release), and what CI then does:
   - aioloxone: the release workflow builds sdist + wheel and publishes to PyPI with
     **trusted publishing** (OIDC, `pypi` environment with required reviewers; no tokens).
   - ha-loxone-miniserver: the release workflow checks the tag equals `manifest.json`
     `version` and attaches the zip; the Marketplace/HACS picks up the GitHub release.
6. **Integration only:** before a non-beta release, the owner runs the pre-release smoke test
   on their own Home Assistant (skill `live-check` rules apply: the agent does not run it).

## Never

- Edit a released CHANGELOG section (only `Unreleased` changes; fixes to history get a new
  entry).
- Release the integration against an unreleased aioloxone, or with a `>=` pin.
- Add `Signed-off-by` (the human signs off).
- Bump versions in a feature PR.
