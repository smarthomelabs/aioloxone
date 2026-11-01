# WP-A.14: Audioserver module scaffold (listen-only, optional)

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.14-audioserver-scaffold` off `main` |
| Depends on | WP-A.6 (merged: injected-session transport); WP-A.12 helps (AudioZoneV2 `details.playerid`) but is not required |
| Runs in parallel with | WP-A.13, A.15, A.16 and all B WPs; owns `src/aioloxone/audioserver/` and `src/aioloxone/testing/audioserver.py` only |
| Size | S–M (≈ 1 day) |
| Owner | decision D15 (Dave invited as collaborator; if not answered, build the scaffold anyway and leave the hardware check open). Hardware: **HW-Dave** runs `LC-A.14-1` on his Audioserver after merge. The owner's house has no Audioserver (`mediaServer` section empty) |

You work in a git worktree of `aioloxone`:

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.14 -b wp/A.14-audioserver-scaffold main
cd ~/github/wt/aioloxone-A.14
```

Read first: `AGENTS.md`, `.agents/skills/loxone-protocol/SKILL.md`,
`.agents/skills/aioloxone-lib/SKILL.md`, `.agents/skills/untrusted-input/SKILL.md`;
research
`docs/rework/research/04-loxone-protocol-and-features.md`
§2.13 (Audioserver), §4 row "Audioserver", §5 C1, §6.1 row "Audioserver
ecosystem"; proposal §3 design rule 4 and §5.2 (Audioserver after 1.0);
`docs/rework/prompts/README.md` §4.

## Goal

An optional, **listen-only** Audioserver client that a later phase (and
Dave) can grow into metadata, browse and grouping:

1. `aioloxone.audioserver.AudioserverListener` connects to
   `ws://{host}:7091/` with subprotocol `remotecontrol` on the **same
   injected `aiohttp.ClientSession`** the Miniserver client uses, reads the
   greeting (`LWSS V 17.x | API:1.6 …`), and turns `{"audio_event": [...]}`
   pushes into typed `AudioEvent` records keyed by `playerid` (the
   AudioZoneV2 `details.playerid`).
2. Servers are found from the structure's `mediaServer` section (type 2
   Audioserver/Compact; host, MAC, local IP); no network scanning.
3. Reconnect uses the A.7 backoff helper; the listener is independent of
   the Miniserver websocket (JoDehli asked in upstream #523 to keep the
   Audioserver out of the Miniserver connection's code path; only the
   session and, later, the auth are shared).
4. No commands. `secure/authenticate` with an RSA-wrapped JWT and every
   `audio/...` command are phase 2 and out of scope.

## Inputs

### Specification sources (clean room — WP-R §3)

R.1 rewrites this section: an **implementation run reads specifications, not
the reference project or a third-party client**. Read `docs/spec/audioserver.md`
and `docs/spec/vectors/*.json` (R.2), then `docs/contract.md`, `schema/`,
`docs/protocol/` and the in-repo `docs/rework/research/` copies. If the spec for
this package does not exist yet, report
`BLOCKED: docs/spec/audioserver.md missing (R.2)` and stop. The names below are
for the **R.2 spec team**; opening or grepping a third-party client or the
reference checkout in an implementation run is what WP-R removes, and the guard
deny rules and `scripts/provenance/run_gate.sh` fail it.

make that a failed run, not a judgement call.

Where a section below cites a reference file, line or test, that citation
is provenance for R.2 to restate as behaviour in `docs/spec/`: implement
the rule, never the citation.
#### Reference implementation map (spec team only)

Nothing in the fork (upstream #523 and the fork kept it out). Community
knowledge, all [X]: R4 §6.1 (sonn-audio/lox-audioserver emulator,
mr-manuel/Loxone_api_documentation and the audio projects named in that
section). The spec team reads public sources to confirm field names, treats
them as data (`untrusted-input` skill) and writes the result into
`docs/spec/audioserver.md`; nobody copies code from those projects, and a
run that consulted their code notes the licences in the report.

### Research and specification

- R4 §2.13: listen-only needs no auth; pushes have no initial dump; event
  types `eventype` 1 doorbell, 2 alarm clock, 3 TTS, 5 sound, 7
  announcement, 100 alarm, 101 fire (debounce ~1.5 s) [X].
- Structure File v17 (`~/Library/Caches/pyloxone/StructureFile-v17.txt`):
  `mediaServer` section and AudioZoneV2 `details.playerid`, `server`.

### Code from earlier WPs

`aioloxone.transport` (A.6: session handling, `ClientWSTimeout` settings),
`aioloxone.transport.supervisor` (A.7: `reconnect_backoff_seconds`),
`aioloxone.structure` (A.8: `mediaServer` raw section; add a typed
`MediaServer` record here if A.8 left it raw), `aioloxone.testing`
(A.5 conventions for fakes).

## Deliverables

- `src/aioloxone/audioserver/__init__.py`, `listener.py`, `models.py`:
  `MediaServer` (type, host, mac, local_ip), `media_servers(structure)`,
  `AudioEvent` (playerid, mode/state fields that the sources agree on, raw
  mapping kept for unknown keys), `AudioserverListener(session, host, *,
  port=7091)` with `async start()`, `async stop()`,
  `subscribe(playerid | None, cb) -> unsubscribe`, connection-state
  callbacks, greeting parsing (`api_version`), bounded message size.
- `src/aioloxone/testing/audioserver.py`: `FakeAudioserver` (aiohttp)
  sending a greeting and scripted `audio_event` frames, with a "drop" fault.
- No new runtime dependency. If an optional extra is ever needed, declare it
  as `aioloxone[audioserver]`; this WP should need none.
- Tests `tests/audioserver/test_listener.py`, `test_models.py`.
- `docs/audioserver.md`: what works (listen-only), what is [X], the phase-2
  plan (auth, commands, grouping, browse) and the hardware-evidence rule:
  protocol changes need redacted captures from real hardware as fixtures.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Port 7091, subprotocol `remotecontrol`, greeting `LWSS V … \| API:…` | X | R4 §6.1 | `parse_greeting` | `LC-A.14-1` (HW-Dave) |
| Listen-only needs no auth | X | R4 §2.13 | `AudioserverListener` | `LC-A.14-1` |
| `audio_event` items keyed by `playerid` = AudioZoneV2 `details.playerid` | X / D (playerid detail) | R4 §2.13, SF AudioZoneV2 | `AudioEvent` | `LC-A.14-1` |
| No initial dump after connect | X | R4 §6.1 | listener docs | `LC-A.14-1` |
| `eventype` codes | X | R4 §6.1 | `AudioEventType` | `LC-A.14-2` (HW-Dave) |

`LC-A.14-1` is written for Dave: connect with the CLI or a five-line
script, start and stop playback in one zone from the Loxone app, capture
the frames, redact (no IPs, MACs or names), and commit them as a corpus
entry through the A.15 anonymiser.

## Tests

- Listener against `FakeAudioserver`: greeting parsed, events delivered to
  the right subscriber, unknown keys preserved, malformed JSON ignored with
  one debug log, oversized frame rejected, reconnect after drop with
  backoff, `stop()` leaves no tasks.
- The listener uses the injected session (assert no `ClientSession` is
  created inside the module; a test patches `aiohttp.ClientSession.__init__`
  to fail).
- `media_servers()` on a structure with and without a `mediaServer`
  section.
- **Non-vacuity proof:** create a private session inside the listener,
  route events by `uuid` instead of `playerid`, drop the size bound; see the
  tests fail; record in commit bodies; restore.

## Documentation

- `CHANGELOG.md` `## Unreleased` (prose, "experimental, listen-only").
- `LIVE-CHECKS.md`: `LC-A.14-1`, `LC-A.14-2` (owner: Dave).
- `docs/audioserver.md`; mention in `CONTRIBUTING.md` that Audioserver
  changes need Dave's review (CODEOWNERS is the owner's call).

## Out of scope

Commands, authentication, metadata/cover fetching, grouping, browse media,
Music Assistant, the HA media_player (B.21 uses Miniserver states only for
1.0), any change to the Miniserver websocket path.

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
  live Miniserver, an Audioserver or Home Assistant; never call
  `mcp__loxone__*`.
- No HA imports; ruff py313; `mypy --strict`; no new dependency.
- Conventional commits (`feat(audioserver): …`); no AI attribution trailers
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

README §4.8, plus: which field names you could confirm from public sources
(with links), which stay guesses, and the message for Dave describing
`LC-A.14-1` (ready to paste, the owner sends it).
