# WP-A.13: Statistics API (StatisticV2 and v1)

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.13-statistics` off `main` |
| Depends on | WP-A.7, WP-A.8 (merged) |
| Runs in parallel with | WP-A.14, A.15, A.9–A.12, all B WPs; must not run with a WP that edits `transport/session.py` |
| Size | M (≈ 1.5 days) |
| Owner | hardware, read-only, after merge: `LC-A.13-1`/`-2` on the house (7 Meters with v1 statistics). The integration consumer (LTS backfill) is **post-1.0** and not part of this WP |

You work in a git worktree of `aioloxone`:

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.13 -b wp/A.13-statistics main
cd ~/github/wt/aioloxone-A.13
```

Read first: `AGENTS.md`, `.agents/skills/loxone-protocol/SKILL.md`,
`.agents/skills/aioloxone-lib/SKILL.md`, `.agents/skills/live-check/SKILL.md`;
research
`docs/rework/research/04-loxone-protocol-and-features.md`
§1 item 4, §2.10, §2.13 (time bases), §4 row "Statistics backfill", §5 S1;
`docs/rework/prompts/README.md` §4.

## Goal

A typed, read-only statistics API on the existing `MiniserverClient`, so a
later integration WP can backfill Home Assistant long-term statistics:

1. Discovery: which controls have statistics, their generation (v1
   `statistic` block or v2 `statisticV2` groups), outputs and frequency,
   from the A.8 structure model.
2. StatisticV2: `getStatisticInfo/{uuid}` → `[{id, activeSince}]`;
   `getStatistic/{uuid}/{raw|diff}/{fromUtc}/{toUtc}/{all|hour|day|month|year}/{groupId}[/{output}]`
   → typed points (Unix UTC seconds + float64 per requested output), over
   HTTP **or** the websocket.
3. v1: `statistics.json[/{uuid}]` index and `binstatisticdata/{uuid}/{date}`
   (websocket) or HTTP `/stats/...` → typed points with **seconds since 2009
   in the Miniserver's local time** converted to aware UTC using a time
   zone the caller supplies (the Miniserver's `msInfo.location`/time-zone
   is not authoritative; document the rule).
4. Statistics requests never go through the encrypted command path (the
   v17 document excludes statistics from `enc`).

## Inputs

### Specification sources (clean room — WP-R §3)

R.1 rewrites this section: an **implementation run reads specifications, not
the reference project**. Read, in order:

- `docs/spec/<this package>.md` and `docs/spec/vectors/*.json` — behaviour,
  states, wire effects and language-neutral test vectors, written by the R.2
  spec team. If the spec for this package does not exist yet, report
  `BLOCKED: docs/spec/<this package>.md missing (R.2)` and stop: the fallback
  this prompt used to offer — reading the reference implementation — is exactly
  what WP-R removes.
- `docs/contract.md`, `schema/`, `src/aioloxone/contract.py` — the A.2 session
  contract.
- `docs/protocol/` and `docs/controls/` — in-repo protocol and control notes.
- `docs/rework/research/` — the in-repo research copies (R.2 strips their
  reference file:line citations so they can be allow-listed whole).
- Loxone documents in `~/Library/Caches/pyloxone/` (cite file and page, as the
  corpus does), `LIVE-CHECKS.md` results (a result is a fact), and
  `loxone/lxcommunicator` as a behaviour reference — read, cite `[X]`, never
  transcribe.

The map below names files in the reference project. It is for the **R.2 spec
team**, who may read everything and turn it into prose in `docs/spec/`. An
implementation run must not open, grep, `git show` or `git log -p` it, nor
anything else under the reference checkout, `legacy/` or an installed
`pyloxone*` package: the guard deny rules and `scripts/provenance/run_gate.sh`
make that a failed run, not a judgement call.

make that a failed run, not a judgement call.

Where a section below cites a reference file, line or test, that citation
is provenance for R.2 to restate as behaviour in `docs/spec/`: implement
the rule, never the citation.
#### Reference implementation map (spec team only)

Nothing to port: the fork never fetches statistics. Reuse its parsing
discipline for binary payloads: `custom_components/loxone/pyloxone_api/message.py:99-260`
(little-endian, truncated-record warnings) and the binary-file message type
(`message.py:169` `BinaryFile`).

### Research and specification

- Structure File v17 (`~/Library/Caches/pyloxone/StructureFile-v17.txt`):
  section Statistic (~594) and StatisticV2 (~688); the Meter statistics
  notes (~4432).
- *Communicating with the Miniserver* v17 (download per README §4.4 if
  missing): binary file responses over the websocket, and that statistics
  are not encrypted.
- `~/github/loxone-mac/docs/pyloxone/statistics-weather-visibility.md` [R].
- R4 §2.10 note: the owner's 7 Meters use v1 with `frequency: 6` (hourly
  average) [O]; `getReadings` is a snapshot, not history; never call
  `setMeterReading` or `convertStats` (writes).

### Code from earlier WPs

`aioloxone.structure` (A.8: `Control.statistic`, `Control.statistic_v2`),
`aioloxone.transport.http` (A.6: GET client), `aioloxone.transport.session`
(A.6/A.7: websocket request/response correlation for text and binary-file
replies), `aioloxone.protocol.framing` (A.3: binary file identifier 1),
`aioloxone.protocol.timebase` (A.4), `aioloxone.testing` (A.5: handler
registry `add_handler(prefix, fn)`).

## Deliverables

- `src/aioloxone/statistics.py`: `StatisticsSource` enum (V1, V2),
  `StatisticDescriptor` (control uuid, generation, outputs with name,
  format, unit, visuType; v2 groups with mode, accumulated, dataPoints),
  `statistic_descriptors(structure)`, `StatisticPoint(ts: datetime,
  values: tuple[float, ...])`, `Interval` enum, `Mode` enum (raw, diff),
  `async get_statistic_info(client, uuid)`, `async get_statistic_v2(client,
  uuid, *, start, end, interval, group_id, output=None, mode=Mode.DIFF,
  via="websocket")`, `async get_statistic_v1(client, uuid, day_or_month,
  tz)`, pure decoders `decode_v2(payload, n_outputs)`,
  `decode_v1(payload, n_outputs, tz)` and URL builders. Rate limiting is the
  caller's job; document a recommended pause.
- `src/aioloxone/testing/statistics.py`: FakeMiniserver handlers for the
  v2 and v1 routes (HTTP and websocket), serving synthetic series registered
  with `fake.add_statistics(uuid, points, generation)`; registered through
  the A.5 handler registry (no edits to A.5's core module beyond one import
  line, if the registry needs it).
- Tests `tests/test_statistics.py`, `tests/test_statistics_wire.py`.
- `docs/statistics.md`: API, time-base rules, what the integration should
  do with it (backfill design sketch for the post-1.0 WP, no code).

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| v2 timestamps are Unix UTC seconds; values float64 per output | D | SF StatisticV2 | `decode_v2` | – |
| v1 timestamps are seconds since 2009 in **local** Miniserver time | D | SF Statistic, R4 §2.13 | `decode_v1` | `LC-A.13-1` |
| `getStatistic` works on v1-statistic meters | I (R4 verification debt) | R4 §5 | `get_statistic_v2` raises `LoxoneUnsupportedError` when info is empty | `LC-A.13-2` |
| Statistics are not sent encrypted | D | Communicating v17 | request path | – |
| Binary payload length must be a multiple of the record size; partial record dropped with a warning | I (fork discipline) | fork `message.py` | decoders | – |

`LC-A.13-1` and `LC-A.13-2` are read-only and suit the owner's house: fetch
one day of one Meter through `binstatisticdata` and through `getStatistic`
with the A.15 CLI or a short script, compare with the Loxone app's chart
for the same hour (DST day preferred for `-1`).

## Tests

- Decoders: synthetic payloads built with `struct` (one output, three
  outputs, empty, truncated record, DST transition for v1 in
  `Europe/Brussels`).
- Wire: the client fetches v2 and v1 series from the FakeMiniserver over
  HTTP and over the websocket; the request is not wrapped in `jdev/sys/enc`;
  wrong uuid → typed error; the fake records the exact route.
- Descriptors: the A.8 fixture's meters yield the expected descriptors.
- **Non-vacuity proof:** decode v1 with the 2009 epoch as UTC instead of
  local, send the request through the encrypted path, drop the
  truncated-record guard; see the tests fail; record in commit bodies;
  restore.

## Documentation

- `CHANGELOG.md` `## Unreleased`: "Added: statistics API…" in prose.
- `LIVE-CHECKS.md`: `LC-A.13-1`, `LC-A.13-2`.
- `docs/statistics.md`.

## Out of scope

Home Assistant LTS import (post-1.0 integration WP), `getReadings`,
`setMeterReading`, `convertStats`, statistics UI, caching.

## Rules
- **Clean room (WP-R §3).** Implement from `docs/spec/`, `docs/contract.md` and
  `schema/`, `docs/protocol/` and `docs/controls/`, the in-repo
  `docs/rework/research/` copies, the Loxone PDFs with page numbers and
  `LIVE-CHECKS.md`. Do not open, grep, `git show` or `git log -p` the reference
  checkout (`~/github/PyLoxone`, `~/github/wt/*PyLoxone*`), `legacy/`, or an
  installed `pyloxone*` package: the reference map above is R.2 input. A missing
  spec is a `BLOCKED` report, not a licence to read code.
- **Improve, don't re-port (WP-R §5).** Read §5 before you design: §5.1 lists
  inherited defects you must not reproduce, §5.2 keeps API changes additive and
  gated, §5.3 single source of truth, §5.4 tests that prove more, §5.5 design
  and performance, §5.6 what "better" does not mean. Name in your report which
  §5 item each deliberate improvement answers.

- Do not push, tag, publish, open PRs or post on GitHub. Never contact the
  live Miniserver or Home Assistant; never call `mcp__loxone__*`.
- Read-only API: no builder for any statistics write.
- No HA imports; ruff py313; `mypy --strict`; no new dependency (use
  `zoneinfo`).
- Conventional commits (`feat(statistics): …`); no AI attribution trailers
  (`AGENTS.md` rule 11).
  No `Signed-off-by`.

## Verification

```
uv sync --locked --all-extras
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_coverage.py
uv run prek run --all-files
```

## Report

README §4.8, plus: the exact route formats you confirmed in the Structure
File (line numbers), the local-time conversion rule you chose, and the
command the owner runs for `LC-A.13-1`/`-2`.
