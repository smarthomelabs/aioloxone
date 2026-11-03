# Work-package prompts: Loxone Miniserver rework (aioloxone + ha-loxone-miniserver)

Prompts for coding agents, one per work package (WP). They turn the plan in
[`../00-rework-proposal.md`](../00-rework-proposal.md) and the research in
[`../research/`](../research/) into runs that one agent can finish in one
session (about 1–2 days of focused work each). Each prompt is
self-contained: goal, inputs with exact paths, files to create or change,
the facts that decide the semantics (with evidence tags), required tests
including the non-vacuity proof, docs, out-of-scope list, commit rules,
verification commands and the report format. The style follows
[`../../review/prompts/2026-10/`](../../review/prompts/2026-10/README.md).

Three repositories are involved:

| Prefix | Repository | Local checkout (assumed) | Default branch |
|---|---|---|---|
| **A** | `aioloxone`: the protocol library (PyPI, Apache-2.0) | `~/github/aioloxone` | `main` |
| **B** | `ha-loxone-miniserver`: the integration, domain `loxone_miniserver` | `~/github/ha-loxone-miniserver` | `main` |
| **C** | migration, takeover and release; mostly in **B**, one WP in this fork (`alxzndr/PyLoxone`, `master`) | `~/github/PyLoxone` | `master` |

Since **WP-R R.1** the fork is no longer an input for implementation runs.
The spec team (WP-R R.2) reads it and writes behaviour into `docs/spec/`;
implementation runs (R.3, and every A/B prompt amended by R.1) read
`docs/spec/` plus the clean inputs of WP-R §3 and must not open the reference
checkout, `legacy/` or an installed `pyloxone*` package. Fork paths left in an
unamended prompt are spec-team provenance only. Nobody writes to the reference
checkout, except WP-C.8 (the bridge release).

This is mechanically checkable: in every amended A prompt the section
`#### Reference implementation map (spec team only)` separates the run's own
inputs (above) from the spec-team map (below), so

```bash
for f in docs/rework/prompts/WP-A.{4,5,6,7,10,11,12,13,14,15,16}-*.md; do
  sed '/^#### Reference implementation map/,$d' "$f" |
    grep -n 'PyLoxone' | sed "s|^|$f:|"
done
```

prints nothing: none of the amended prompts' run-visible text names a
reference-checkout path. (A run's own worktree is `~/github/<repo>/.wt/<WP>`,
inside this repository — §4.1 — so a setup block never prints a path that could
be confused with the reference checkout.)

Dependencies amended by R.1 and R.3: **A.6 depends on the R.3 lanes** —
`protocol`, `auth`, `testing` and `contract` merged on `main` (WP-R §7.3 opens the
A.5 owner gate only then) — as well as the merged specs it needs to read instead
of a port map: `docs/spec/protocol.md`, `docs/spec/auth.md` and
`docs/spec/transport.md` for its own layer. Its "Port from" section is gone, so a
spec gap is a `BLOCKED` report, not a licence to read code. The same holds for
A.7 and A.13–A.16; A.4 and A.5 are already merged and are rebuilt by R.3.

---

## 1. Index

Size: S ≤ 1 day, M 1–2 days. **Owner** marks a WP that needs the
maintainer: `D<n>` = a decision from §5 before or during the run, `HW` =
access to real hardware (the agent prepares, the owner runs), `HW-Dave` =
Dave's Audioserver, `post-1.0` = not needed for 1.0.

### A — `aioloxone` (library)

| WP | Prompt | Depends on | Size | Owner |
|---|---|---|---|---|
| A.1 | [Repository bootstrap](WP-A.1-repo-bootstrap.md) | – | M | D3, D5, D6 |
| A.2 | [Session contract and conformance-corpus format](WP-A.2-session-contract.md) | A.1 | M | review of the contract |
| A.3 | [Sans-I/O framing, LL envelope and event tables](WP-A.3-framing-and-tables.md) | A.2 | M | – |
| A.4 | [Crypto, command builders and the auth/token state machine](WP-A.4-crypto-and-auth.md) | A.3 | M | D6, D7 |
| A.5 | [Fake Miniserver test kit](WP-A.5-fake-miniserver.md) | A.3, A.4 | M | – |
| A.6 | [Transport on an injected aiohttp session, bootstrap, Remote Connect v17](WP-A.6-transport-and-bootstrap.md) | A.5, R.3 | M | HW (live check, non-blocking) |
| A.7 | [Supervisor, close-code policy, token persistence](WP-A.7-supervisor-and-close-codes.md) | A.6, R.3 | M | – |
| A.8 | [Typed structure model, units, locks, structure diff](WP-A.8-structure-model.md) | A.2 | M | – |
| A.9 | [Controls: lighting, switching and inputs](WP-A.9-controls-lighting-inputs.md) | A.8 | M | – |
| A.10 | [Controls: shading, access, security, intercom](WP-A.10-controls-shading-security.md) | A.8 | M | – |
| A.11 | [Controls: climate, ventilation, daytimers](WP-A.11-controls-climate.md) | A.8, A.3 | M | – |
| A.12 | [Controls: energy, audio zone, weather, system](WP-A.12-controls-energy-media-system.md) | A.8, A.3 | M (may split: AudioZoneV2 can move to a follow-up run) | – |
| A.13 | [Statistics API (StatisticV2 and v1)](WP-A.13-statistics.md) | A.7, A.8, R.3 | M | HW (live check), post-1.0 consumer |
| A.14 | [Audioserver module scaffold (listen-only, optional)](WP-A.14-audioserver-scaffold.md) | A.6, R.3 | S–M | HW-Dave, D15 |
| A.15 | [CLI, recorder with anonymiser, LoxLIVE discovery](WP-A.15-cli-recorder-discovery.md) | A.7, A.8, R.3 | M | HW (owner records the house corpus) |
| A.16 | [Conformance suite, soak tests, phase-1 acceptance](WP-A.16-conformance-and-acceptance.md) | A.7, A.9–A.12, A.15, R.3 | M | HW (phase-1 exit run) |

`R.3` is the owner-held clean-room rebuild (`../queue/RUN-R.3.md`, WP-R §4 and
§7.3): the four lanes `protocol`, `auth`, `testing` and `contract` merged on
`main`. It is not a package in this index and no orchestrator dispatches it.

### B — `ha-loxone-miniserver` (integration)

| WP | Prompt | Depends on | Size | Owner |
|---|---|---|---|---|
| B.1 | [Repository bootstrap, manifest, CI matrix, translation build](WP-B.1-repo-bootstrap.md) | A.1 | M | D2, D3, D9, D10 |
| B.2 | [Quality-scale file and self-check suite](WP-B.2-quality-scale-suite.md) | B.1 | M | – |
| B.3 | [entry.py, typed runtime_data, hub device, availability, test harness](WP-B.3-entry-runtime-harness.md) | B.1, A.7, A.8 | M | – |
| B.4 | [Config flow: user, DHCP, reauth, reconfigure, options (100 %)](WP-B.4-config-flow.md) | B.3, A.6, A.15 | M | – |
| B.5 | [Control registry, generic entity, command path, parity scaffold](WP-B.5-registry-and-entity.md) | B.3 | M | D13, D16 |
| B.6 | [light](WP-B.6-light.md) | B.5, A.9 | M | HW (live checks) |
| B.7 | [scene](WP-B.7-scene.md) | B.5, A.9 | S | – |
| B.8 | [cover](WP-B.8-cover.md) | B.5, A.10 | M | HW (live check) |
| B.9 | [climate](WP-B.9-climate.md) | B.5, A.11 | M | – (no room controller in the house) |
| B.10 | [fan (Ventilation)](WP-B.10-fan.md) | B.5, A.11 | M | HW (live check, write) |
| B.11 | [sensor: core](WP-B.11-sensor-core.md) | B.5, A.9, A.12 | M | – |
| B.12 | [sensor: energy model](WP-B.12-sensor-energy.md) | B.5, A.12 | M | HW (live check, read-only) |
| B.13 | [binary_sensor](WP-B.13-binary-sensor.md) | B.5, A.9, A.10 | M | – |
| B.14 | [switch](WP-B.14-switch.md) | B.5, A.9–A.11 | S | – |
| B.15 | [button](WP-B.15-button.md) | B.5, A.9–A.11 | S | – |
| B.16 | [event](WP-B.16-event.md) | B.5, A.9, A.10, A.12 | M | HW (NFC, read-only) |
| B.17 | [select](WP-B.17-select.md) | B.5, A.9, A.10 | S | – |
| B.18 | [number](WP-B.18-number.md) | B.5, A.9, A.11 | S | – |
| B.19 | [text](WP-B.19-text.md) | B.5, A.9 | S | – |
| B.20 | [alarm_control_panel](WP-B.20-alarm-control-panel.md) | B.5, A.10, B.4 | S–M | D14 |
| B.21 | [media_player (AudioZoneV2)](WP-B.21-media-player.md) | B.5, A.12 | M | HW-Dave / volunteer |
| B.22 | [camera and image (intercom)](WP-B.22-camera-image.md) | B.5, A.10, A.6 | M | volunteer hardware |
| B.23 | [weather](WP-B.23-weather.md) | B.5, A.12 | S–M | HW (read-only) |
| B.24 | [lock and valve](WP-B.24-lock-valve.md) | B.5, A.10, A.12 | S | post-1.0; also adds `aioloxone.controls.irrigation` on a second branch in the library |
| B.25 | [Dynamic and stale devices, structure caching](WP-B.25-dynamic-stale-devices.md) | B.5, A.6, A.7, A.8 | M | – |
| B.26 | [Unsupported controls, selective import, supported-blocks page](WP-B.26-unsupported-selective-import.md) | B.4, B.5, A.15 | M | D18 |
| B.27 | [HA → Loxone value picker](WP-B.27-value-picker.md) | B.4, B.5, A.9 | M | D17 |
| B.28 | [Services](WP-B.28-services.md) | B.5, B.8, B.21 | S–M | – |
| B.29 | [Diagnostics, system health, repairs, `/jdev/sys/info` health sensors](WP-B.29-diagnostics-health-repairs.md) | B.3, B.5, A.12, A.15 | M | – |
| B.30 | [Release gate: parity, translations, coverage](WP-B.30-release-gate.md) | B.6–B.29 | M | – |

### C — migration, takeover and release

| WP | Prompt | Repo | Depends on | Size | Owner |
|---|---|---|---|---|---|
| C.1 | [Takeover fixtures and legacy-entry reader](WP-C.1-takeover-fixtures-and-reader.md) | B | B.3, A.5 | M | – |
| C.2 | [Takeover config-flow steps](WP-C.2-takeover-flow.md) | B | C.1, B.4 | M | – |
| C.3 | [Adoption engine](WP-C.3-adoption-engine.md) | B | C.2 | M | – |
| C.4 | [Finish, rollback, "Miniserver replaced", duplicate-uuid guard](WP-C.4-finish-rollback-rekey.md) | B | C.3, B.29 | M | – |
| C.5 | [Automation and script scanner, `takeover_review`](WP-C.5-automation-scanner.md) | B | C.3 | M | D8 |
| C.6 | [Compatibility shims: service aliases and legacy events](WP-C.6-compat-shims.md) | B | C.3, B.28 | M | D11 |
| C.7 | [Takeover end-to-end suite](WP-C.7-takeover-e2e.md) | B | C.4–C.6, B.30 | M | – |
| C.8 | [Fork bridge release 1.2.0](WP-C.8-fork-bridge-1.2.0.md) | **fork** | C.2 | M | ships with 1.0 |
| C.9 | [Docs site, migration guide, compatibility matrix](WP-C.9-docs-site-migration-guide.md) | B | B.26, C.3 | M | D12 |
| C.10 | [Beta, 1.0, `hacs/default`, announcements](WP-C.10-release-and-announcements.md) | A + B + fork | everything | M | HW, D15 (owner executes) |

**Count:** 16 (A) + 30 (B) + 10 (C) = **56 WPs**. That is above the
expected 25–40 because the brief asks for one WP per platform. The small
platform WPs can be run back to back in one agent session (see §3, "run
bundles"), which brings the number of agent runs to about 42.

---

## 2. Dependency graph

```mermaid
flowchart LR
  A1[A.1 bootstrap] --> A2[A.2 contract]
  A2 --> A3[A.3 framing]
  A3 --> A4[A.4 crypto+auth]
  A3 & A4 --> A5[A.5 fake MS]
  R3[R.3 lanes protocol/auth/testing/contract] --> A6[A.6 transport]
  A5 --> A6
  A6 --> A7[A.7 supervisor]
  A2 --> A8[A.8 structure]
  A8 --> A9[A.9 lighting] & A10[A.10 shading/security] & A11[A.11 climate] & A12[A.12 energy/media/system]
  A7 & A8 --> A13[A.13 statistics] & A15[A.15 CLI/recorder]
  A6 --> A14[A.14 audioserver]
  A7 & A9 & A10 & A11 & A12 & A15 --> A16[A.16 conformance+acceptance]

  A1 --> B1[B.1 bootstrap] --> B2[B.2 QS suite]
  B1 & A7 & A8 --> B3[B.3 entry+harness]
  B3 --> B4[B.4 config flow] & B5[B.5 registry+entity]
  B5 --> P[B.6–B.24 platforms]
  A9 & A10 & A11 & A12 --> P
  B5 --> B25[B.25 dynamic] & B29[B.29 diag/health]
  B4 & B5 --> B26[B.26 unsupported/selective] & B27[B.27 value picker]
  P --> B28[B.28 services]
  P & B25 & B26 & B27 & B28 & B29 --> B30[B.30 release gate]

  B3 & A5 --> C1[C.1 fixtures+reader] --> C2[C.2 flow]
  B4 --> C2 --> C3[C.3 adoption]
  C3 & B29 --> C4[C.4 finish/rollback]
  C3 --> C5[C.5 scanner]
  C3 & B28 --> C6[C.6 shims]
  C4 & C5 & C6 & B30 --> C7[C.7 e2e]
  C2 --> C8[C.8 fork bridge]
  B26 & C3 --> C9[C.9 docs]
  C7 & C8 & C9 & A16 --> C10[C.10 release]
```

**Critical path** (longest chain, about 22–28 agent-days):
A.1 → A.2 → A.3 → A.4 → A.5 → A.6 → A.7 → B.3 → B.5 → (the slowest
platform: B.6 light or B.9 climate) → B.30 → C.7 → C.10.
The takeover chain C.1 → C.2 → C.3 → C.4/C.5/C.6 runs beside the
platform work and must be done before C.7. A.8 and A.9–A.12 run beside
A.3–A.7 and are off the critical path as long as they finish before B.5's
dependants start.

### What runs in parallel without file conflicts

File ownership is designed so that WPs in the same wave touch disjoint
files. The shared files and the rule for each:

| Shared file | Rule |
|---|---|
| `CHANGELOG.md` `## Unreleased` (both repos) | Append only; merge conflicts are trivial (keep both). |
| `LIVE-CHECKS.md` (both repos) | Append only; IDs are scoped by WP (§4.5), so they never collide. |
| `quality_scale.yaml` (B) | A WP flips only the rules the README of B.2 assigns to it; one line per rule. |
| `src/aioloxone/controls/__init__.py` (A) | Written by A.8 with one import per area module; A.9–A.12 only edit their own `controls/<area>.py`. |
| `src/aioloxone/testing/` (A) | A.5 owns the server core and a handler registry; later WPs add their own module (`testing/statistics.py`, `testing/audioserver.py`) and register handlers. |
| `src/aioloxone/__init__.py` exports (A) | Written by A.2. During R.3 the **`contract` lane** owns it (`RUN-R.3.md`: CG-1/2/3 change what is exported); outside R.3 only A.7 and A.16 edit it. Other WPs export from their submodule. |
| `.github/workflows/ci.yml` (A) | A.1 owns it; A.16 adds the weekly soak job. |
| Platform modules (B) | B.5 creates every platform module as a stub (`PARALLEL_UPDATES`, empty schema tuple). Each platform WP owns exactly its module(s) and its test file and snapshot. |
| `translations/*.json`, `icons.json` (B) | Generated by `scripts/build_strings.py` (B.1) from per-area fragments `strings/<lang>/<area>.json` and `icons/<area>.json`. A WP edits only its fragment and re-runs the script; a conflict in the generated file is resolved by re-running it. |
| `tests/parity/pending/<platform>.txt` (B) | Written by B.5 from the fork's `entity_names.json` (sensor records split into `sensor.txt` for B.11 and `energy.txt` for B.12; no `scene.txt`, the snapshot has no scenes). A platform WP empties and deletes its own file. Records it deliberately does not reproduce (fork fiction, domain changes) go to `tests/parity/declared_exceptions/<platform>.yaml`, which C.7's "not continued" list must equal. |
| `sensor.py` (B) | Owned by B.11. B.5 pre-wires one import line each for `energy.SCHEMAS` (B.12), `health.SCHEMAS` (B.29), `unsupported.SCHEMAS` (B.26) and `value_links.SCHEMAS` (B.27). |
| `unique_ids.py` (B) | Owned by B.5; fork formats are frozen. WPs that introduce entities the fork never had add one line each to `NEW_SUFFIXES`. |
| Small cross-module edits (B) | B.25 adds `async_structure_updated` to `entity.py`, B.26 adds fields to `ControlSchema`, B.27 adds a post-start call in `entry.py`; each says so in its commit. |
| `tests/fixtures/LoxAPP3.json` (B) | Ported once by B.3 and then frozen. A WP that needs more controls adds `tests/fixtures/controls/<WP>.json` and loads it through the overlay helper from B.3. |
| `config_flow.py` (B) | B.4 creates extension points: `options_flow.py` (`OPTION_STEPS`; edited by B.4, B.20, B.26, C.6), `subentry_flow.py` (B.27), `TakeoverFlowMixin` in `takeover/flow.py` (C.2); C.4 extends B.4's reconfigure step. |
| `takeover/shims.py`, `takeover/scanner.py` (B) | C.4 creates no-op `async_remove_legacy_aliases` stubs that C.6 fills; C.2 creates a stub `scanner.async_count_findings` that C.5 replaces. |
| `entry.py` (B) | B.3 calls stub hooks `takeover.async_adopt_if_needed()` (filled by C.3) and `dynamic.async_watch_structure()` (filled by B.25). |
| `repairs.py` (B) | B.29 owns it and a fix-flow registry keyed by issue-id prefix; C.4 registers `takeover/repairs.py`. |
| `services.py`, `services.yaml` (B) | B.28 owns them; platform WPs implement the entity methods the services call. |

Pairs that must **not** run at the same time: A.3/A.4 (A.4 uses A.3's LL
types), A.6/A.7, B.3/B.4/B.5 (all edit the harness), C.2/C.3, and any
two WPs that both name the same platform module.

---

## 3. Suggested order (waves)

| Wave | WPs (parallel inside a wave) | Gate before the next wave |
|---|---|---|
| 0 | Owner: phase-0 actions and decisions in §5 | names reserved, D1–D6 answered |
| 1 | A.1 → A.2; then B.1 (parallel to A.2) | contract reviewed by the owner |
| 2 | A.3, A.8, B.2 | – |
| 3 | A.4, A.9, A.10, A.11, A.12 | – |
| 4 | A.5 | fake Miniserver passes key exchange and replay |
| 5 | A.6 → A.7 | library connects to the fake end to end |
| 6 | B.3, A.13, A.14, A.15 | owner records the house corpus with A.15 (read-only) |
| 7 | B.4, B.5 | parity scaffold green (pending lists in place) |
| 8 | B.6–B.24, B.25, B.29, C.1, A.16 | owner runs the phase-1 acceptance (A.16) |
| 9 | B.26, B.27, B.28, C.2 → C.3 | – |
| 10 | C.4, C.5, C.6, C.9 | – |
| 11 | B.30, then C.7 | every unique id reproduced on min/latest/beta HA |
| 12 | C.8, C.10 | beta soak on both houses |

**Run bundles** (one agent session may run these back to back, in this
order, committing each WP separately): B.14 + B.15 + B.19; B.17 + B.18;
B.7 + B.23; A.13 + A.14 if Dave is ready; C.5 + C.6 only if the agent
stays under two days.

---

## 4. Shared conventions (every prompt repeats the essentials)

### 4.1 Worktree and branch

One worktree per WP, **inside** its repository, cut from the default
branch — one convention for every document in this rework:

```
R=~/github/aioloxone            # or ~/github/ha-loxone-miniserver
git -C $R worktree add "$R/.wt/<WP>" -b wp/<WP>-<slug> main
cd "$R/.wt/<WP>"                # start the agent host HERE
```

`.wt/` is excluded via `.git/info/exclude` (write it once per clone:
`grep -qxF '.wt/' .git/info/exclude || echo '.wt/' >> .git/info/exclude`), so
several runs share one clone without stepping on
each other. Start the host **inside** the worktree and never in the shared
checkout: the guards judge a path in its own worktree, so a host rooted one
directory up — or in `.wt/main` — cannot edit the lane it is supposed to be
building (finding L-2). The shared checkout is the orchestrator's and the
owner's, not a run's project dir, and it must sit on `main`.

Branch names: `wp/A.3-framing-and-tables`, `wp/B.6-light`,
`wp/C.3-adoption-engine`; the fork bridge uses `release/1.2.0-bridge`
off `master`. The owner merges; agents never merge into `main`.

Until `aioloxone` is on PyPI, the integration's `pyproject.toml` (B.1)
points `[tool.uv.sources] aioloxone` at `../aioloxone` (editable), which a
worktree resolves to the **shared checkout** — whatever branch happens to be
checked out there. So a B WP that must see a library branch names the worktree
explicitly instead of trusting that path: `scripts/link-aioloxone.sh
<library worktree>` (B.1), or `uv run --with-editable <library worktree> …` in
a throw-away integration worktree. Either way the shared checkout is never the
source of a B run's library code (finding L-10).

### 4.2 Commits

- Small commits with Conventional Commit subjects (`feat(transport): …`,
  `fix(light): …`, `test(parity): …`, `docs: …`).
- Bodies cite **this repository's** sources: the spec section a rule comes
  from (`docs/spec/auth.md §4.2`), the Loxone page behind it (`Structure
  File v17 p.21`), the live-check id (`LC-A.6-1`), the contract ruling
  (`CG-3`), a review finding id (`API-06`, `PC-31`, `L-9`), an upstream
  hash or issue number, and the research section (`R4 §2.8`). Never another
  project's file and line: `connection.py:1016-1188` in a commit body is
  what the citation lint fails on, and it re-states a derivation the
  specification exists to replace (§4.4).
- Bodies carry the non-vacuity evidence: the command run with the defect
  reintroduced and the names of the tests that failed.
- Commits carry no AI attribution trailers (no `Co-Authored-By`, no
  `Assisted-by`); AI help is disclosed in the PR description (`AGENTS.md`
  rule 11).
- Agents never add `Signed-off-by` (the human signs off under the DCO;
  R9 §6.1).

### 4.3 Hard rules

1. Do not push, tag, publish to PyPI, open PRs or issues, or comment on
   GitHub. Prepare branches and texts; a human sends them.
2. Never contact the live Miniserver or
   the owner's Home Assistant. Never call the `mcp__loxone__*`
   tools. Never use the loxone-mcp server. Real-hardware steps are written
   as live-check entries for the owner (§4.5).
3. Never copy content from the owner's private structure file
   (`~/github/loxone-mac/Tests/LoxoneKitTests/Fixtures/LoxAPP3.device.json`)
   or the captures in `~/github/loxone-mac/docs/pyloxone/live/` into a
   repository. Quote shapes (keys, types, counts) only. Fixtures are
   synthetic or produced by the A.15 anonymiser.
4. Secrets (tokens, password hashes, keys, salts, visualisation codes,
   NFC `lastcode`/`lasttag`, the Miniserver serial in logs) never reach
   logs, the event bus, diagnostics or fixtures.
5. Tests for the integration use the real `hass` fixture
   (`pytest-homeassistant-custom-component`) and real service calls
   (`hass.services.async_call(..., blocking=True)`) against the fake
   Miniserver from `aioloxone.testing`; never patch HA APIs, never build
   entities with `__new__` or `SimpleNamespace`. Library tests use the fake
   Miniserver, not mocks of the transport.
6. Every new test is proved non-vacuous: reintroduce the defect (or remove
   the behaviour), run the test, see it fail, restore. Record command and
   failing test names in the commit body.
7. Anything inferred rather than documented or observed goes behind a
   named helper with a docstring that states the evidence tag, plus a
   `LIVE-CHECKS.md` entry.
8. No new runtime dependency beyond those named in the prompt without the
   owner's approval (D6 lists the approved set).
9. Ruff: `aioloxone` targets **py313** (decision D5; ruff 0.15 rewrites
   `except (A, B):` to PEP 758 under py314). The integration targets
   **py314** like HA core. Do not "fix" either.
10. Read the repository's `AGENTS.md` and the skills a prompt names before
    coding. If a file a prompt names does not exist yet (the agent files
    are being written in parallel, see §4.7), follow the rules repeated in
    the prompt and say so in the report.

### 4.4 Evidence tags

Every protocol or semantics claim in code, tests, docs and commit bodies
carries a tag, as in R4:

| Tag | Meaning | Where to look |
|---|---|---|
| **[D]** documented | Loxone *Structure File* v17 (`~/Library/Caches/pyloxone/StructureFile-v17.txt`, v16 alongside) and *Communicating with the Miniserver* v17 (URL in R4 Appendix A; download to `~/Library/Caches/pyloxone/` if missing, never commit it) |
| **[O]** observed | This repository's `LIVE-CHECKS.md` (settled entries keep their old number as `F#29`, §4.5) and, for behaviour observed in another project's notes, the RE notes WP-R §3 allow-lists (`~/github/loxone-mac/docs/pyloxone/`, except the three that quote old code — the spec team restates anything those hold) |
| **[R]** reverse-engineered | `~/github/loxone-mac/docs/pyloxone/*.md` (LoxoneConfig 17.2.8.28) |
| **[X]** other implementation | R4 §6 (lxcommunicator, ioBroker, openHAB, homebridge-loxone-proxy) |
| **[I]** inferred | Must sit behind a named helper and have a live-check entry |

### 4.5 Live checks

Each repo has a `LIVE-CHECKS.md` (created by A.1 / B.1, ported from the
fork's `docs/review/LIVE-MINISERVER-CHECKS.md`; ported entries keep their
fork number as `F#29`). New entries are numbered **`LC-<WP>-<n>`**
(`LC-A.6-1`, `LC-B.10-2`), so parallel WPs never collide. Format: Where
(helper), The doubt (with tag), Test (read-only observation first, then
the exact command, the expected read-back), Pass, Fail (which helper to
change). The owner's house (Gen 1, firmware 17.2.8.28, no TLS) has:
LightControllerV2 ×20 (Dimmer ×36, Switch ×8, ColorPickerV2 Rgb ×3 inside),
Meter (legacy) ×7, Switch ×2, LightsceneRGB ×2, and one each of Alarm
(unsecured), Gate, Jalousie, NfcCodeTouch, Ventilation, Tracker. Everything
else needs a volunteer.

### 4.6 Verification commands

**Library (`aioloxone`)**, from the worktree root:

```
uv sync --locked --all-extras
uv run pytest -q                                 # includes the fake-Miniserver tests
uv run ruff check . && uv run ruff format --check .
uv run mypy                                      # strict, configured in pyproject (A.1)
uv run python scripts/check_coverage.py          # every module > 95 % (A.1)
uv run prek run --all-files                      # once A.1 has configured prek
git ls-files -- <this package's paths> > .r3-targets
uv run scripts/provenance/run_gate.sh --blocking --targets-file .r3-targets
```

The last two lines are the provenance verdict (WP-R R.1, hardened by WP-F.1):
`--blocking` scans **your files only** and exits 1 on a hit, while prek's own
gate hook stays report-only until WP-F.5 wires the CI job — so `prek` passing is
never the provenance result. A WP-R R.3 lane adds `--prerewrite <rev>` and
`scripts/provenance/interface_check.py`: `queue/RUN-R.3.md` has that block.

**Integration (`ha-loxone-miniserver`)**, from the worktree root:

```
uv sync --locked                                 # phcc pinned to the HA floor (D2)
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/build_strings.py --check   # generated translations/icons up to date (B.1)
uv run python scripts/check_coverage.py          # every module > 95 %, config_flow/diagnostics 100 % (B.2)

# Local Home Assistant venvs (HA and phcc preinstalled; aioloxone from the tree under
# test, installed into nothing):
L=~/github/aioloxone/.wt/<WP>/src                # the library worktree you are testing against, or
                                                 # ~/github/aioloxone/.wt/main once it is merged:
                                                 # never the shared checkout, whose branch is
                                                 # somebody else's work (finding L-10)
D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q          # HA 2026.11.0b0 (phcc 0.13.375, patched locally)
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q            # HA 2026.9.1, below the floor 2026.11 (D2): run it
                                                 # only if D2 sets the floor at or below it, otherwise
                                                 # report "skipped: below floor"

# hassfest and the HACS action locally, if Docker (Rancher Desktop) is running; otherwise rely on CI:
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest
```

Never run an integration test from a virtualenv inside **another** project: an
old checkout's `.venv` carries that project's `site-packages` — under the
clean-room rules, possibly the reference implementation — and the run then
proves nothing about the tree you are testing. Below-floor HA versions belong to
the CI matrix, or are reported `skipped: below floor`.

The CI matrix (B.1) runs: minimum HA (the floor), latest stable, beta
(allowed to fail, scheduled weekly), plus hassfest, `hacs/action`, ruff,
mypy and the coverage gate. Until 2026.11.0 is released (expected early
November 2026), "minimum" and "beta" are both 2026.11.0b*.

**Fork (WP-C.8 only)**: the fork's own commands, as in the 2026-10
prompts (`$V/bin/python -m pytest -q`, `scripts/lint --check`, the two
cached venvs).

### 4.7 Agent files

The rule files for both repos are being written in parallel under
`docs/rework/agent-files/` in the fork (`aioloxone/` and
`ha-loxone-miniserver/`, each mirroring its repository root). WP-A.1 and
WP-B.1 copy them verbatim into the new repositories. All prompts refer to
them by their in-repo paths: `AGENTS.md`, `CLAUDE.md`,
`.agents/skills/<name>/SKILL.md` (`loxone-protocol`, `aioloxone-lib`,
`live-check`, `release`, `review`, `untrusted-input` in the library;
`ha-integration-dev`, `ha-quality-scale`, `ha-testing`,
`takeover-migration` plus the vendored shared ones in the integration).

### 4.8 Report format (end of every run)

1. What changed (files, one line each) and the commits (`git log --oneline main..`).
2. Verification output: each command, pass/fail, coverage numbers.
3. Non-vacuity evidence: defect reintroduced → failing tests.
4. Evidence: which facts were confirmed in the Structure File / PDFs ([D]),
   which stay [I], and the live-check IDs added.
5. Deviations from the prompt and why; anything left for the owner
   (decisions, hardware steps), with the exact question.

---

## 5. Owner actions and decisions

### Before wave 1 (phase 0, owner only; not an agent WP)

- Reserve the GitHub organisation and the repositories `aioloxone` and
  `ha-loxone-miniserver` (fresh repositories, **not** forks), the PyPI
  name `aioloxone` (a real 0.0.1 built by A.1, uploaded by the owner
  through trusted publishing; a pending publisher does not reserve a name),
  and the docs domain if any, on the same day (R6 §8, R8 §5).
- Trademark search (EUIPO TMview "LOX*", classes 9/38/42).
- Private note to JoDehli (draft in C.10) before anything public.
- Enable branch protection, the DCO app and private vulnerability
  reporting on both repositories (R9 §4.2).
- Clone both empty repositories to `~/github/aioloxone` and
  `~/github/ha-loxone-miniserver`.

### Decisions the prompts depend on

| ID | Decision | Recommended | Needed by |
|---|---|---|---|
| D1 | Go / no-go; Python plan (proposal §10.1/1b) | Python, hybrid H1 (contract first) | all |
| D2 | Minimum HA version | 2026.11.0 | B.1 |
| D3 | GitHub organisation name (placeholder `<org>` in prompts) | **Decided 2026-11-01: `smarthomelabs`** (github.com/smarthomelabs) | A.1, B.1 |
| D4 | Two repositories vs monorepo | two | A.1, B.1 |
| D5 | Python floor: library 3.13 (ruff py313), integration 3.14 | as stated | A.1 |
| D6 | Runtime dependencies of `aioloxone`: `aiohttp` + `cryptography` only (drop `websockets`, `pycryptodome`) | yes | A.1, A.4 |
| D7 | JWT permission: 2 (web, hours) as today, or 4 (app, weeks) with kill on removal | **Decided 2026-11-01: 4 (app)**, token killed on entry removal, kept across reloads; persistence via `TokenChanged` | A.4, A.7 |
| D8 | Legacy auto-groups `group.loxone_*`: drop and list them in `takeover_review` | drop | C.5 |
| D9 | Integration versioning | SemVer, tag = manifest version | B.1, C.10 |
| D10 | Brand icon: original artwork (no Loxone green, no HA logo) | owner supplies or approves | B.1 |
| D11 | Legacy shims default for taken-over entries | on, one minor release, then deprecation issue | C.6 |
| D12 | Docs host | MkDocs Material on GitHub Pages of the org | C.9 |
| D13 | Device model | one device per control with `via_device_id` (fork parity); child devices later | B.5 |
| D14 | Secured alarm code format default | `text` (fork 1.1) | B.20 |
| D15 | Collaborators (Dave, JoDehli) and release timing | invite Dave before beta; release after HA 2026.11.1 | A.14, C.10 |
| D16 | Unique ids | verbatim fork formats (R8 §3), no serial prefix | B.5 |
| D17 | Value-picker storage | config subentries per link | B.27 |
| D18 | Selective import default | import everything; preview offers exclusion | B.26 |
| D19 | May the loxstudio captures (real frames from the house, private repo) be converted by the A.15 anonymiser into the public corpus? | **Decided 2026-11-01: yes**; the owner reviews the anonymised diff once per batch, `meta.redaction` names the anonymiser version | A.2, A.15 |
| D20 | `appropriate-polling`: B.29 polls `/jdev/sys/info` every 15 min for health sensors, so the rule becomes `done` with a comment instead of R2's `exempt` | accept | B.2, B.29 |

---

## 6. What the proposal contains that is not a WP here

- Phase 0 itself (names, trademark search, GitHub settings): owner actions above.
- The Go kill gate (proposal §1, R3c §5): only relevant if D1 picks Go.
- Writing the agent files (`AGENTS.md`, skills, hooks): a parallel workstream; A.1/B.1 only install them.
- Post-1.0 features (proposal §5.2) beyond the library hooks: LTS
  statistics backfill in the integration (A.13 provides the API),
  daytimer calendar, central objects as groups, SpotPrice/PV forecast,
  Wallbox2 control, `checkuservisupwd` per-entry codes, control history,
  niche control types, Audioserver control/metadata (phase 2), the
  `loxone2mqtt` and Matter adapters, HA core submission.
- Adoption of the conformance corpus by loxstudio (Go) and the migration
  of loxone-mcp to `aioloxone`: other repositories.
- The six-month security-fix period and archival of the fork after 1.0.
