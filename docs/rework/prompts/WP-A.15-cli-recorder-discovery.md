# WP-A.15: CLI, recorder with anonymiser, LoxLIVE discovery

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/A.15-cli-recorder-discovery` off `main` |
| Depends on | WP-A.7, WP-A.8 (merged); WP-A.2 corpus format |
| Runs in parallel with | WP-A.13, A.14, A.9–A.12 and all B WPs; owns `src/aioloxone/cli/`, `src/aioloxone/discovery.py`, `src/aioloxone/anonymise.py`; must not run with WP-A.16 |
| Size | M (≈ 2 days) |
| Owner | **hardware, after merge:** the owner records the house corpus with `aioloxone record` (read-only), reviews the anonymised output with the checklist below and commits it in a separate WP-free commit or hands it to A.16 |

You work in a git worktree of `aioloxone`:

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-A.15 -b wp/A.15-cli-recorder-discovery main
cd ~/github/wt/aioloxone-A.15
```

Read first: `AGENTS.md`, `.agents/skills/aioloxone-lib/SKILL.md`,
`.agents/skills/loxone-protocol/SKILL.md`, `.agents/skills/untrusted-input/SKILL.md`,
`.agents/skills/live-check/SKILL.md`; `docs/contract.md` and the corpus
schema `schema/corpus-v1.json` (A.2); research
`docs/rework/research/01-current-state-audit.md`
§2.5 (where a CLI belongs in a library), §3.4 (CLI security fixes);
`04-loxone-protocol-and-features.md` §2.2 (discovery);
`09-ai-coding-setup.md` §6.5 (recorded fixtures are evidence);
`docs/rework/prompts/README.md` §4.3 rule 3.

## Goal

1. An `aioloxone` console script (`[project.scripts]`), written from
   this package's deliverables (no earlier CLI is a source), with the
   subcommands `raw`, `pretty`, `web`, `info`, `discover` and `record`. It
   is **read-only by construction**: no subcommand sends `io`/`ios`
   commands. Credentials come from a prompt or an environment variable,
   never from argv (argv shows in `ps`).
2. `aioloxone.discovery`: LoxLIVE UDP discovery (broadcast `0x00` to
   255.255.255.255:7070, listen on 7071, parse `LoxLIVE: … ip:port (Mac …)`),
   async, with the blocking socket work in a thread, usable by the
   integration's user-step prefill (B.4).
3. `aioloxone.anonymise`: a deterministic anonymiser for structure files and
   recorded frames, so real-house captures can become corpus entries:
   consistent uuid remapping that keeps the Loxone uuid shape and replaces
   the MAC block (`…-ffff504f94…`), names, rooms, categories, project name,
   users, serial, MAC, IPs, URLs, cloud addresses; credential states
   (NfcCodeTouch `lastcode`/`lasttag`, secured details) dropped from frames.
4. `aioloxone record`: connects read-only, stores the structure and N
   minutes (default 10) of frames as an A.2 corpus entry, anonymised before
   anything touches the disk, with `meta.json` (firmware, generation, date,
   duration, anonymiser version, evidence tag `O`).
5. **Always-redact (owner ruling CG-3, 2026-11-01):** the recorder has
   no unredacted mode. Every payload it writes passes through the one
   redaction hook (`redacted_payload`, marked personal fields:
   `serial_nr`, `project_name`, `location`, user names) *in addition to*
   the anonymiser, and no flag disables either. The integration's
   diagnostics share the same always-redact duty (ruled the same way;
   delivered by that repository's diagnostics package).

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

#### Where the CLI's rules come from

Earlier CLIs are not a source for this package: R.2d removed the last
map that named them. The rules that section used to carry live here
now — implement these, never a memory of another tool:

* formatter and web-view behaviour: this prompt's Deliverables and
  Tests sections are the whole specification;
* rejecting foreign `Host` headers in the web view (DNS rebinding) and
  binding to loopback: security rules of *this* library, pinned by the
  Tests below [P];
* never printing NFC credential states (`lastcode`/`lasttag`/`events`)
  in any format: contract v1 ordering guarantee 5 and `AGENTS.md`
  rule 2, enforced through the shared redaction rule set;
* the recorder's always-redact rule: owner ruling CG-3, quoted in the
  Rules section below;
* LoxLIVE discovery: R4 §2.2 and the live checks F#20 → LC-A.15-1;
* every test case is written from the behaviours above, not ported from
  any earlier test suite.

### Research and specification

- Live checks: **F#20** (ported entry — LoxLIVE discovery in the setup
  form), to be re-run as **LC-A.15-1**.
- R4 §2.2: the Miniserver does not advertise via mDNS; `msInfo.serialNr` is
  the MAC without colons; OUI `50:4F:94` (Gen 1 may use `EE:E0:00` [I]).

### Code from earlier WPs

`aioloxone.transport.session.MiniserverClient` (A.6/A.7), contract events
(A.2), `aioloxone.structure` (A.8) incl. `redacted_state_uuids`,
`aioloxone.controls` (A.9–A.12, for `pretty` labels if merged; fall back to
raw names otherwise), `aioloxone.testing` (A.5: FakeMiniserver, corpus
loader).

## Deliverables

- `src/aioloxone/cli/__init__.py`, `__main__.py`, `formatters.py`, `web.py`,
  `record.py`; `[project.scripts] aioloxone = "aioloxone.cli:main"`;
  `python -m aioloxone` works too. Options: `--host`, `--port`,
  `--username`, password from `LOXONE_PASSWORD` or an interactive prompt,
  `--tls/--no-tls`, `--verify/--no-verify`, `--uuid` filter (repeatable),
  `--format`, `--duration`, `--out`.
- `src/aioloxone/discovery.py`: `async discover(timeout) ->
  DiscoveredMiniserver | None` (ip, port, mac), `parse_discovery_response`.
- `src/aioloxone/anonymise.py`: `Anonymiser(seed)` with
  `structure(dict) -> dict`, `frame(bytes|str) -> bytes|str`,
  `uuid(str) -> str`, a mapping report (counts only, never the originals),
  and a self-check that scans the output for any original name, serial,
  MAC, IP or uuid and fails loudly.
- `scripts/record-checklist.md` (owner-facing): what to check in
  `git diff` before committing a recording (no names, rooms, IPs, MACs,
  serials, user names, codes; uuids remapped; `meta.json` filled).
- Tests: `tests/cli/test_formatters.py`, `test_web.py`, `test_record.py`,
  `tests/test_discovery.py`, `tests/test_anonymise.py`.
- Remove nothing from `legacy/` (A.16 deletes it).

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| LoxLIVE broadcast 7070 → reply on 7071 | R / O | R4 §2.2; RE note `discovery.md`; ported live check F#20 (open) | `discover` | F#20 → `LC-A.15-1` |
| Web view must reject foreign Host headers (DNS rebinding) | P (security rule of this library) | this prompt's Tests; `AGENTS.md` never-rules | `web.host_allowed` | – |
| NFC credential states never printed in any format | P (security rule) | contract v1 ordering guarantee 5; `AGENTS.md` rule 2 | formatters + anonymiser | – |
| Serial = MAC without colons; uuid last block carries the MAC | O | R4 §2.2, R8 §3 | `Anonymiser.uuid` | – |

`LC-A.15-1` (owner's house, read-only): `aioloxone discover` on the house
LAN returns the Miniserver's IP and port.

**Owner step after merge (HW, read-only):**

```
export LOXONE_PASSWORD=…        # the read-only HA user, never committed
uvx --from ~/github/aioloxone aioloxone record --host <miniserver> --port <port> \
    --username <user> --duration 600 --out tests/corpus/house-gen1-17.2.8.28
```

Then follow `scripts/record-checklist.md`, run `uv run pytest
tests/test_corpus_schema.py`, and commit with the evidence tag `O` and the
firmware in the message. The agent never runs this.

## Tests

- Formatters: cover every case the Deliverables name; the `pretty` tree
  and the web JSON
  never contain `lastcode`/`lasttag` values (grep the output).
- Web: bound to 127.0.0.1; requests with `Host: evil.example` → 400;
  `Host: localhost:<port>` → 200; served through aiohttp's test client.
- Record: against the FakeMiniserver with a structure containing names,
  rooms, an NfcCodeTouch and a fake serial; the written corpus validates
  against `schema/corpus-v1.json`; the anonymiser self-check passes; none of
  the original strings appear in any written file; the recording replays in
  the FakeMiniserver and decodes to the same number of events.
- **CG-3 leak test (mandatory):** a recording run against a
  FakeMiniserver whose structure carries synthetic personal fields
  (`serial_nr`, `project_name`, `location`, user names) fails — byte
  for byte — to produce any of them in **any** written file, including
  `meta.json` and any debug dump. Bypassing the redaction hook in the
  recorder must fail this test (non-vacuity proof); there is no flag
  that makes the test or the hook optional.
- Anonymiser: deterministic for a seed; uuids keep the `8-4-4-16` shape;
  sub-control keys `<uuid>/AI1` stay consistent with their parent.
- Discovery: parse good and bad replies; the async wrapper with a fake
  socket pair; no real broadcast in tests.
- CLI: credentials are never accepted as a positional argument; `--help`
  lists no write subcommand.
- **Non-vacuity proof:** remove the Host check, let `lastcode` through the
  pretty formatter, skip remapping of sub-control keys, accept a password
  positional, bypass the CG-3 redaction hook in the recorder; see the
  tests fail; record in commit bodies; restore.

## Documentation

- `CHANGELOG.md` `## Unreleased` (prose).
- `README.md` "Command line" section; `docs/cli.md`; `docs/corpus.md`
  (how a recording becomes a fixture, link to the checklist).
- `LIVE-CHECKS.md`: `LC-A.15-1`.

## Out of scope

Write commands of any kind, an interactive shell, statistics download
(A.13 API is enough), Audioserver recording (A.14 phase 2), packaging the
CLI for Home Assistant (it never ships inside the integration).

## Rules
- **Clean room (WP-R §3).** Implement from `docs/spec/`, `docs/contract.md` and
  `schema/`, `docs/protocol/` and `docs/controls/`, the in-repo
  `docs/rework/research/` copies, the Loxone PDFs with page numbers and
  `LIVE-CHECKS.md`. Do not open, grep, `git show` or `git log -p` the reference
  checkout (`~/github/PyLoxone`, `~/github/wt/*PyLoxone*`), `legacy/`, or an
  installed `pyloxone*` package. A missing
  spec is a `BLOCKED` report, not a licence to read code.
- **Improve, don't re-port (WP-R §5).** Read §5 before you design: §5.1 lists
  inherited defects you must not reproduce, §5.2 keeps API changes additive and
  gated, §5.3 single source of truth, §5.4 tests that prove more, §5.5 design
  and performance, §5.6 what "better" does not mean. Name in your report which
  §5 item each deliberate improvement answers.

- Do not push, tag, publish, open PRs or post on GitHub. Never contact the
  live Miniserver or Home Assistant; never call `mcp__loxone__*`; never run
  `record` or `discover` against a real network.
- Never copy the owner's structure file or captures into the repository,
  not even to test the anonymiser; build synthetic inputs.
- **CG-3 (owner ruling 2026-11-01):** the recorder *always* produces a
  redacted payload — unconditional, no opt-out flag; the leak-failing
  test named in Tests is a deliverable, not an option.
- No HA imports; ruff py313; `mypy --strict`; no new dependency (argparse,
  aiohttp web).
- Conventional commits (`feat(cli): …`); no AI attribution trailers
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
uv run aioloxone --help
```

## Report

README §4.8, plus: the list of fields the anonymiser rewrites or drops, the
exact owner command for the recording, and anything the deliverables left
open that you decided yourself, and why.
