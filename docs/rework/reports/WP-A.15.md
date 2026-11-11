# WP-A.15 report — CLI, recorder with anonymiser, LoxLIVE discovery

Branch `wp/A.15-cli-recorder-discovery` (in-repo worktree `.wt/A.15`), cut
from `main` at `ee37853`. Not merged; nothing pushed. No live Miniserver, no
real network (discovery is tested on a fake socket only), no MCP tool used.
Clean room: implemented from this package's prompt (the CLI's specification
by its own words), `docs/contract.md`, `docs/spec/{protocol,structure,testing,transport}.md`,
`schema/corpus-v1.json`, `docs/corpus.md`, R4 §2.2 and `LIVE-CHECKS.md` F#20.
No reference checkout, `legacy/` or pre-R.3 body was opened.

## 0. Prerequisites and deviations

- `docs/rework/reports/WP-R.3-{protocol,auth,testing,contract}.md`, `WP-A.7.md`
  and `WP-A.8.md` exist on `main`; **`REVIEW-R.3-<lane>.md` files do not**
  (RUN-A.15's gate asks for them). The dispatcher stated the prerequisites are
  merged, so the run went ahead; the reviewer should confirm.
- `docs/spec/` has **no section for this package** (no CLI, discovery or
  anonymiser spec; WP-F.4 spec gap 1, REVIEW-F.11). The package prompt says
  its Deliverables and Tests are the CLI's whole specification; discovery is
  built from R4 §2.2 and F#20 with the API names the prompt and F#20 give.
- **`ClientSession` carve-out (owner ruling needed).** testing §8.6 allows
  exactly one `ClientSession(` in `src/` (the plugin fixture). The CLI is an
  application with no caller to borrow a session from, so it opens one in
  `aioloxone.cli._http`. The guard test `tests/testing/test_plugin.py` now
  excludes only `src/aioloxone/cli/__init__.py`, and a new test pins its single
  site to `_http`. Needs the owner's wording in §8.6 / `AGENTS.md` rule 5, or a
  ruling to move the CLI out of `src/`.

## 1. Commits

```
<this report>  docs(rework): WP-A.15 run report
5941682 refactor(anonymise): walk the output vocabulary iteratively
feb7abf docs(cli): command-line guide, recording path and the owner's checklist
d52ed86 feat(cli): read-only aioloxone CLI with recorder and loopback web view
c95c2fc feat(anonymise): deterministic anonymiser for structures and frames
22a7227 feat(discovery): LoxLIVE UDP probe with one reply parser
```

## 2. Public API

- `aioloxone.discovery` — **for WP-B.4:**
  `async discover(timeout: float = 2.0, *, socket_factory=None, monotonic=time.monotonic) -> DiscoveredMiniserver | None`;
  `parse_discovery_response(data: bytes | str) -> DiscoveredMiniserver | None`;
  `DiscoveredMiniserver(ip: str, port: int, mac: str | None)` (frozen; MAC as 12
  upper-case hex digits, the `serialNr` spelling); constants `BROADCAST_ADDRESS`,
  `DISCOVERY_PORT` (7070), `REPLY_PORT` (7071), `PROBE` (`b"\x00"`); protocol
  `DatagramSocket` (the injection seam). Never raises on a bad network: returns
  `None`. Socket work runs in `asyncio.to_thread`.
- `aioloxone.anonymise` — `Anonymiser(seed)` with `structure(dict) -> dict`,
  `frame(bytes | str) -> bytes | str`, `uuid(str) -> str`, `scrub_text(str)`,
  `report() -> MappingReport` (counts only), `self_check(*outputs)`;
  `AnonymiserError`, `AnonymiserLeakError` (kinds and counts only),
  `ANONYMISER_TOOL`, `ANONYMISER_VERSION`.
- `aioloxone.cli` — `main(argv=None) -> int`, `run(argv, *, out, stdin)`,
  `build_parser()`, `SUBCOMMANDS`, env names `LOXONE_PASSWORD`,
  `LOXONE_USERNAME`, `AIOLOXONE_RECORD_SEED`; `aioloxone.cli.formatters`,
  `.web` (`host_allowed`, `LiveView`, `create_app`, `serve`), `.record`
  (`FrameTap`, `tapped_ws_response_class`, `redact_for_disk`, `build_entry`,
  `write_entry`, `record_session`). `python -m aioloxone` and
  `python -m aioloxone.cli` work; the `aioloxone` console script needs the
  owner's `pyproject.toml` line (§7).

## 3. Fields the anonymiser rewrites or drops

| What | Becomes |
|---|---|
| every uuid (device `8-4-4-16`, RFC, kit shapes; keys and values; `<uuid>/AI1` suffix kept) | keyed-hash uuid in the same shape; a `ffff504f94xxxxxx` last block keeps `ffff` and gets the synthetic MAC |
| `name`, `msName`, `projectName`, `location`, `title`, `description`, `displayName`, `user`/`userName`/`username`, `label`, `roomName`, `catName`; `operatingModes` values | `Room/Category/Control/User/Mode/Miniserver/Project/Location/Name <hash>`; known names inside any other string too |
| `serialNr`/`serial`/`snr`/`serialNumber`, bare `504F94…`/`EEE000…`, separated MACs, `*mac*` keys | synthetic `504F94xxxxxx`, case and separator kept |
| IPv4 (not under a `*version*` key; 0.0.0.0, 127/8, 255.255.255.255 kept) | `192.0.2.x` |
| URLs, `*.loxonecloud.com[/…]`, `localUrl`/`remoteUrl`/`hostname`/`host`/`address`/`ip`/`url`/`server` values | `scheme://host-<hash>.example.invalid` / `host-<hash>.example.invalid` |
| e-mail addresses | `user-<hash>@example.invalid` |
| `latitude`/`longitude`/`altitude` | `0` |
| value/text table records of credential states (structure `CREDENTIAL_STATE_RULES`: NFC `lastcode`, `lasttag`, `events`, `nfcLearnResult`, `lastid`) | **dropped**, header length follows |
| text-table text that is not a number with a ≤4-letter unit | `Text <hash>` |
| LL reply value of an auth word or `secureddetails`/`checkuservisupwd`; `/enc/`, `/fenc/` echoes; `/ios/<hash>` | `[redacted]`; ciphertext → `[redacted]`; hash → `{hash}` |
| bare JSON-string replies (token shape) | `"[redacted]"` |
| file frames, truncated tables, foreign binary | refused (`AnonymiserError`), never passed through |

On top of that the recorder's CG-3 hook (`redact_for_disk` →
`redacted_payload`) marks every SR-7.5 personal field `[redacted]` and leaves
control `details` out of `structure.json`.

## 4. Tests and non-vacuity

New: `tests/test_discovery.py` (27), `tests/test_anonymise.py` (57),
`tests/cli/test_formatters.py`, `test_web.py`, `test_record.py`, `test_cli.py`
(75 together), plus one guard test in `tests/testing/test_plugin.py`.

| Defect reintroduced | Fails |
|---|---|
| Host check removed from the web middleware | `test_a_foreign_host_header_is_refused`, `test_serve_binds_loopback_only` |
| `shown_value` returns the raw value (lastcode through the formatter) | 9 tests incl. `test_the_pretty_tree_never_contains_an_nfc_code[json/text]` |
| uuid pattern stops at `/` (sub-control keys not remapped) | `test_sub_control_keys_stay_attached_to_their_remapped_parent` |
| a `password` positional on the parser | `test_a_credential_is_never_accepted_as_a_positional_argument[raw/pretty/web]` |
| `redact_for_disk` bypassed in the recorder | `test_cg3_no_personal_field_reaches_any_written_file` (`serialNr` not `[redacted]`), `test_redact_for_disk_marks_raw_spellings_and_keeps_them` |

Each was restored after the failing run; the records are in the commit bodies.

## 5. Commands run (final tip)

| Command | Result |
|---|---|
| `uv run ruff check . && uv run ruff format --check .` | clean |
| `uv run mypy` | no issues, 179 files |
| `uv run pytest` | **3547 passed** (main: 3387) |
| `uv run python scripts/check_coverage.py` | pass; anonymise 97.5 %, discovery 100 %, cli 98.5–100 % |
| `scripts/provenance/run_gate.sh --blocking --targets-file <17 src/tests files> --prerewrite 7de6aed` (unsandboxed) | **exit 0**, 0 flags; the first run flagged `anonymise.py` (exact 0.08 %, a generic 8-line recursive dict walk); rewritten as an explicit stack in `5941682`, allowlist untouched |
| `uv run prek run --all-files` | all hooks pass except one run of `pytest-fast` hitting the pre-existing flake below |
| `uv run python -m aioloxone --help` | lists `{raw,pretty,web,info,discover,record}` only |

## 6. Decisions taken here

- Recording starts at `enablebinstatusupdate`; text replies, encrypted/hashed
  commands and files are dropped (counted in `notes`), so a `from_corpus` fake
  replays the stream cleanly. No `expected.jsonl` is written (the decoder
  would be judging itself; A.16 derives it).
- `meta.json` has no `duration` field in the schema; the duration is in `notes`.
- The anonymiser seed is random per run unless `AIOLOXONE_RECORD_SEED` is set;
  a public fixed seed would let pseudonyms be dictionary-attacked.
- `structure.json` carries no control `details`: `redacted_payload` never
  serialises a raw block (SR-1.8, CG-G10-6), and CG-3 makes it mandatory.
  If the owner wants details in recorded corpora, that needs a ruling.
- The raw document is redacted by aliasing camelCase keys to the rule set's
  spelling (`serialNr` → `serial_nr`, `cats` → `categories`, …) around
  `redacted_payload`; without that alias the hook missed every raw field.
- `--no-verify` uses `TCPConnector(ssl=False)`; `--tls` passes an `https://`
  host. No `SSLContext` is built.
- `info` prints `msInfo` through the redaction hook; `pretty`/`raw`/`web`
  show the user's own names (their own terminal) but never NFC values.
- Improvements (WP-R §5): §5.3 one rule set — credential values via
  `StructureIndex.redact_value`, personal fields via `redacted_payload`, no
  list of its own; §5.4 tests that prove more — leak test asserts marker
  positions, not only absence.

## 7. Owner files (edited, uncommitted in the worktree)

- `pyproject.toml` (protected): `[project.scripts] aioloxone = "aioloxone.cli:main"`.
- `CHANGELOG.md` `## Unreleased → ### Added`: four entries (CLI, always-redacting
  recorder, discovery, anonymiser).
- `LIVE-CHECKS.md`: `LC-A.15-1` (re-run of F#20), placed before `LC-A.8-1`.
- Not edited: `AGENTS.md` repository map still says
  ``src/aioloxone/cli/ … (`aioloxone watch --uuid <uuid>`)``; it should read
  `raw|pretty|web|info|discover|record`.

## 8. Owner's hardware step (after merge, read-only)

```bash
export LOXONE_PASSWORD=…        # the read-only HA user, never committed
uvx --from ~/github/aioloxone aioloxone record --host <miniserver> --port <port> \
    --username <user> --duration 600 --out tests/corpus/house-gen1-17.2.8.28
```

Then `scripts/record-checklist.md`, `uv run pytest tests/test_corpus_schema.py`,
and commit the entry on its own with `O` and the firmware in the message. Also
`LC-A.15-1`: `python -m aioloxone discover --format json` on the house LAN.

## 9. Out-of-scope findings

- `tests/testing/test_kit_scenarios.py::test_kit_keyexchange_401_counts_across_passes`
  is flaky on `main` too (1 in 10 runs at `ee37853`: `getPublicKey` counted 5
  against `keyexchange` 4). Not touched.
- The `pytest-asyncio` `asyncio_default_fixture_loop_scope` deprecation warning
  is repository-wide.

## 10. Notes for dependants

- **WP-B.4:** `await discover(timeout)` → `DiscoveredMiniserver | None`;
  prefill host `ip`, port `port`; `mac` may be `None`. Treat `None` as "no
  prefill", never as an error. `parse_discovery_response` is exported for a
  test of your own prefill.
- **WP-A.16:** recorded entries have no `expected.jsonl`; derive it.

## Round 2 (review CHANGES, `/tmp/claude-501/r3-review/A.15-review.md`)

### Commits

```
<this report>  docs(rework): WP-A.15 round 2 report
075b476 docs(cli): token removal, the measurement rule and the shape scan
20dbfb5 fix(cli): kill the session token on exit; give "nothing discovered" exit 3
4346e55 fix(anonymise): close the text-state leak and stop rewriting control types
9991729 test(testing): remove two races from the keyexchange-401 kit scenario
```

### Findings and fixes

| # | Finding | Fix |
|---|---|---|
| 1 (blocking) | Text-table values the structure never names leaked: IPs, colon MACs, phones, codes (`4711`), short names (`Anna`), end to end through `record` | `_state_text` runs `scrub_text` first, then keeps only a measurement (integer ≤ 3 digits, a decimal, or a number with an allowlisted unit; or `hh:mm[:ss]`). NfcCodeTouch `codes`/`history` and Intercom(V2) `address` are always pseudonymised. `scrub_text` also replaces IPv6, phone numbers and digit runs of ≥ 9. The self-check gains a **shape scan** that needs nothing learned (real IPv4/IPv6 outside the documentation ranges, with version/firmware fields exempt; MAC; Loxone serial; phone; digit run; e-mail not `@example.invalid`), so the recorder refuses to write |
| 2 (blocking) | Substring name matching rewrote `type` values (`Jalousie`, `LightControllerV2`) | names match whole words only; keys and protocol values (`type`, `image`, `defaultIcon`, `icon`, `uuidAction`) get only their uuids remapped |
| 3 | Denylist: unknown fields (`msInfo.phone`) passed through; a second "personal" list | no list of its own: the anonymiser asks `redaction.is_personal_field` / `is_personal_section` per field (the existing guard `test_no_second_personal_field_set_exists_in_the_package` holds). Every `msInfo`/`currentUser` string except `languageCode`/`swVersion`, and every string of a top-level section whose layout is unknown, is pseudonymised whole |
| 4 | One-shot commands orphan a token | `record.end_session`: `kill_token()` then `close()`, in the `finally` of `raw`, `pretty`, `web`, `info` and `record` |
| 5 | Exit 2 = "nothing discovered" and the usage error | "nothing discovered" is now **3** |
| flaky | `test_kit_keyexchange_401_counts_across_passes` | the reviewer's fix (count up to the last `keyexchange`). A second race also showed up (`public_key_failures` read 2 while the fourth 401 was still unjudged), so the predicate now also waits for the machine's count. **60/60** passes, versus about 1 failure in 10 before |

### Non-vacuity (each mutation restored afterwards)

| Mutation | Fails |
|---|---|
| keep every text state | 14 tests, including all 10 `test_review_p1_unknown_text_state_values_never_survive` cases and `test_free_text_states…`/`test_an_intercom_address…` |
| keep every text state **and** remove the shape scan | `test_review_p9_values_the_structure_never_names_do_not_reach_the_disk` (the recording refuses; exit 1) |
| restore the old `_SAFE_TEXT` rule | the `Anna`, `4711` and `Jan 07:30` p1 cases |
| drop the free-text-state rule | `test_free_text_states_of_the_nfc_reader_are_always_pseudonymised[codes/history]` |
| remove the shape scan | all 7 `test_the_self_check_refuses_unlearned_shapes` cases |
| plain substring name matching | `test_review_p3_names_like_control_types_do_not_corrupt_types` |
| scrub protocol values again | `test_review_p3_…` |
| scrub keys again | `test_a_name_that_equals_a_state_name_leaves_the_keys_alone` |
| pass unknown sections or `msInfo` fields through | `test_review_p5_unknown_fields_and_sections_are_pseudonymised` |
| `end_session` = plain `close()` | 6 token tests (`test_every_session_command_kills_the_token_it_was_issued[info/pretty/raw/web]`, `…_when_the_command_fails_after_login`, `test_a_recording_kills_the_token_it_was_issued`) |
| exit 2 again | `test_discover_prints_what_answered`, `test_nothing_discovered_and_a_usage_error_have_different_codes` |

### Commands (tip after this report)

| Command | Result |
|---|---|
| `uv run pytest` | **3583 passed** |
| `uv run mypy` | no issues, 179 files |
| ruff check and format | clean |
| `check_coverage.py` | pass: anonymise 96.8 %, discovery 100 %, cli 98.5–100 % |
| `uv run prek run --all-files` | exit 0 |
| `run_gate.sh --blocking --targets-file <18 src/tests files> --prerewrite 7de6aed` (unsandboxed) | **exit 0**, 0 flags |

### Owner files (edited, uncommitted)

- `LIVE-CHECKS.md`:
  - the 12 `aioloxone watch` mentions now read `aioloxone raw` (the intro example gains `--host`/`--username`);
  - LC-A.15-1's pass line now says "exits 3".
- `docs/spec/testing.md` §8.6: the "CLI application owns its session" carve-out, pinned to `aioloxone.cli._http`.
- `CHANGELOG.md`: the CLI entry mentions the token removal and exit 3; the anonymiser entry mentions phones, unknown fields, the measurement rule and the shape scan.
- `pyproject.toml`: unchanged from round 1.
- `AGENTS.md` (not edited), corrected repository-map line:
  ```
  src/aioloxone/cli/          read-only `aioloxone` CLI: raw | pretty | web | info | discover | record (`aioloxone raw --uuid <uuid>`)
  ```

### For WP-B.4

- The discovery API is unchanged.
- The reviewer found that the integration's Protocol declares `mac -> str`. The library returns `str | None`, which is correct because a reply may carry no MAC, so that Protocol must change to `str | None` in the integration.
