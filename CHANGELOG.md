# Changelog

All notable changes to this project are documented in this file. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), the version
numbers follow [Semantic Versioning](https://semver.org/). Work-package ids
(`A.4`) point at `docs/rework/prompts/`, and `F#<n>` / `LC-…` ids at
`LIVE-CHECKS.md`.

## Unreleased

### Added

- Contributors can run `uv run --frozen python scripts/bench/run_bench.py`
  offline to measure table decoding, structure parsing and subscriber delivery
  with synthetic data.

### Security

- Printing `Command` or `SecuredRequest` no longer reveals action text.
  `redacted_payload()` marks it as `[redacted]` and also masks the secured
  code. The action sent to the device is unchanged.
- **Breaking.** `message_center_issue_id()` now masks the hardware block in
  dashed and dashless UUIDs before hashing the entry. Repair ids no longer
  expose the serial in listings and diagnostics. Retire ids ending in the
  raw entry UUID and recreate active repairs. Keep a separate namespace per
  installation.
- Use `MiniserverClient.token_only()` to connect with a stored token and
  no password fallback. If the token is invalid or the authentication
  machine forgets it during key exchange, login fails with `LoxoneTokenError`.
  You can call `kill_token()` before closing to request revocation of
  your own superseded or unused validation token.
- **Breaking.** A direct probe that fails `expected_serial` now raises
  `LoxoneConnectionError` with `ErrorReason.SERIAL_MISMATCH` instead of
  `URL_CHOICE`. The session closes before login, including on reconnect,
  and reports the same reason to connection subscribers.
- The DEBUG log no longer shows your account name, the client identity or the
  text of a command. A sent command is logged as its route, its command word
  and the control uuid, with `***` for every other argument. The one action that
  still shows is the fixed `securedDetails`. The `repr` of a protocol `Send`
  action follows the same rule. If you read these log lines to see which action
  was sent, note that `On` and `Off` are masked too.
- Printing a parsed reply, a received text file, a record of the value or text
  table, or the recorder's frame buffer no longer shows its contents. A reply
  can carry a token or a key, and recorded frames are not anonymised yet. The
  fields themselves are unchanged; only `repr()` leaves them out. Daytimer and
  weather records still print their readings.
- The NFC Code Touch credential states (`lastcode`, `lasttag`, `events`,
  `nfcLearnResult`, `lastid`) are now redacted when the Miniserver sends them as
  a number too. Before, only the text form was replaced by `[redacted]`; a
  numeric one reached state callbacks and `snapshot()`. `FakeClient` does the
  same. A daytimer or weather record for one of these states is dropped.
- A state that a new structure is the first to name as a credential is now
  redacted from the start. After a reconnect, values that arrive before the
  structure check are held until it is done, so they reach your callbacks after
  `StructureChanged`; if the connection drops first, they are discarded. A
  stored value that cannot be read no longer interrupts applying a new
  structure.
- A refused `fetch_file()` or `sys_info()` no longer repeats the Miniserver's own
  text in its error message, except the two fixed echoes `jdev/sys/info` and
  `dev/sys/info`. The DEBUG line of a failed read says `other` instead of the
  file name for a path it does not know. The line about an unsolicited reply
  follows the same rule as a sent command, and hides the uuid too when the reply
  does not make clear which part is the control.
- In a redacted `nfcLearnResult`, a member the Loxone document does not name is
  now left out. `userUuid` and `deviceUuid` show only a complete uuid or `0`;
  anything else there is `[redacted]`. The documented error values still show.

- **Breaking.** Direct TLS connections to an IP now require a trusted
  `expected_serial`, including automatic upgrades. A serial
  from an HTTP reply could previously determine the certificate name.
  Without a configured identity the connection stops with
  `tls-target-no-serial` (NEW-3).
- **Breaking.** A session with a TLS context and a scheme-less address
  now starts the first probe over HTTPS on port 443. For a different TLS
  port, use an explicit HTTPS URL (SL-3).
- **Breaking.** Probe and public-key redirects now require the same
  scheme, host and port at every hop. Websocket upgrades refuse all
  redirects. Both checks stop with `url-choice` before contacting the
  redirect target. Use `remote_serial` for cloud resolution. An HTTPS
  cloud lookup can no longer select a plain connection (SI-18, SL-3).
- When using `remote_serial`, omit `ssl` or pass a TLS context. The client
  now refuses `ssl=False` with `url-choice` before contacting Remote Connect.
  Previously this combination disabled certificate checks on HTTPS requests
  and the secure websocket (NEW-1).
- The client checks HTTP metadata against an 8 MiB limit and logical frame
  bodies against a 64 MiB limit before adding each chunk to the buffer.
  Probes, structure files and secured details reject JSON deeper than
  1,000 levels. Invalid CloudDNS ports raise `url-host`.
- Display formats longer than 256 characters show their first 256 characters
  literally, without unit expansion or an appended unit. A width or precision
  longer than two digits makes that conversion literal. Rendered values are
  capped at 1,024 characters.
- CLI text output escapes non-printable characters, including line separators
  in structure changes. Connection tracebacks no longer name the host.
- The recorder requests owner-only access when creating files and leaves
  existing files intact on a collision. Keep hardware recordings outside the
  repository. The release gate rejects nested corpus payloads and requires
  synthetic provenance in both archives.

### Fixed

- A library error after the first `CONNECTED` now tells subscribers the
  session is `CLOSED`. Previously a stopped session could still appear
  connected and show stale values as live.
- Token snapshots now reflect metadata-only replies. Missing rights remain
  `None` and an omitted expiry preserves the stored value. Explicit zero
  updates either field. A boolean `tokenRights` falls back to zero and a
  boolean `validUntil` means an unknown lifetime.
- When a probe offers an automatic TLS upgrade on unsupported firmware,
  the session reports `firmware-below-floor` before asking for a serial.
  A configured identity mismatch still takes precedence.

### Breaking / migration

- **Breaking.** If you use `protocol.auth.Token.rights` directly, check for
  `None` before comparing permissions. This distinguishes missing rights from
  an explicit zero.
- Pass `expected_serial=` from trusted configuration to `MiniserverClient`
  and `probe()` for direct connections by IP. `ApiKeyInfo.check_serial()` and
  the TLS hostname builder ignore colons and ASCII case. A mismatch raises
  `LoxoneConnectionError` with reason `serial-mismatch` before login. For
  Remote Connect use only `remote_serial=`. An unusable serial DNS label
  or combining the two serial options raises `url-choice`.
- **Breaking.** In the CLI, `--tls --host <ip>` now stops with
  `tls-target-no-serial`, even with `--no-verify`. Automatic TLS upgrades
  at an IP also require a serial. The CLI has no serial option. Set
  `--host` to a hostname covered by the certificate. See the
  [TLS migration guide](docs/transport.md#migrating-direct-tls-connections).

## 0.3.0 - 2026-12-28

### Added

- Import `ErrorReason` from `aioloxone` to check fixed exception reasons by
  name. Its members compare equal to the existing reason strings.
  For enum reasons, `repr()` of the reason or an event carrying it now shows
  the enum member, with `str()`, `==`, and JSON serialization preserving the
  existing string behavior.

## 0.2.0 - 2026-12-10

### Breaking changes

- `session.structure` and `Snapshot.structure` are now
  `aioloxone.structure.Structure`, the structure layer's model. The two-member
  `aioloxone.contract.Structure` protocol is gone, so `Structure` has one
  definition and one import path — `from aioloxone import Structure`, or
  `aioloxone.structure`. Code that annotated a session's structure as
  `aioloxone.contract.Structure`, or implemented that protocol itself, imports
  the class instead, and a `cast("Structure", session.structure)` is now
  redundant.
- **The pytest plugin is opt-in.** Installing `aioloxone` no longer registers a
  `pytest11` entry point. The fake Miniserver's fixtures used to load into every
  pytest run on a machine that had the library installed — someone else's test
  run, Home Assistant core's included — which is not a library's decision to
  make. A suite that wants them names the module in its own `conftest.py`:
  `pytest_plugins = ["aioloxone.testing.pytest_plugin"]`. That is the whole
  setup; see `docs/testing/fake-miniserver.md`.
- **The kit's session fixture is `miniserver_client_session`**, renamed from
  `client_session`, with no alias: the old name shadowed a fixture a host suite
  may well own (Home Assistant's harness publishes a `client_session`), and an
  alias would shadow it again. A suite that requested or overrode the fixture
  renames that fixture with it; `run_harness(client_session=…)` keeps its
  keyword.

### Added

- `aioloxone.testing.FakeClient` is a session a consumer's tests can put in
  place of the one the integration builds, so they never dial a device: an
  in-memory implementation of the public session surface — connect, structure,
  probe, `https_status`, the four subscription methods, `command`,
  `secured_command`, `start_updates`, an awaited `close` and the event stream —
  with no socket and no crypto. `close` returns, and delivers `CLOSED`, on every
  path the client's does: a session that never connected, one that opened a pass
  and never armed, one that armed, and one whose attempt raised. It replaces the
  call that builds the session,
  not the class: it takes no host, user, password or token, and it is a
  `MiniserverSession`, not a `MiniserverClient`, so the field that holds it is
  annotated `MiniserverSession`. It serves the structure document the shipped
  fake Miniserver serves, is steered by the same `push`/`feed`/`echo`
  vocabulary and the same `Fault` enumeration (`inject`, `clear_faults`) —
  `route=` on a socket fault and `path=` on `HTTP_STATUS` pick the command or
  the request the fault fires on, exactly as they do on the wire fake — and
  records the same `SentCommand` objects, so the same scenario produces the
  same observable results on both; connect, a command, a push, a close, a
  routed close 4003 and a fault naming the structure download are asserted to
  do so. The structure download is modelled as it is on the wire — a request on
  the authenticated websocket — so `route=` naming it fires inside `connect()`
  while an `HTTP_STATUS` naming it never answers it. A fault the bootstrap
  requests meet fails the attempt, as it does on the wire: `connect()` raises
  the row's error and no reconnect is counted, because no pass opened. Such an
  ending is not announced either — no stream was armed to carry it — so a
  subscriber registered before `connect()` receives the `CLOSED` flip of the
  `close()` that follows and nothing before it, as it does against a device.
  A status
  answering `fetch_file` or `sys_info` raises that status's own transport error
  and leaves the pass running. The probe record carries the `https_status`,
  `local` and `in_trust` values the constructor was given, and outlives
  `close()` — and an attempt that failed after the probe answered — so a
  consumer of the TLS and relay fields is testable without a device; an attempt
  whose probe itself failed answers `None`, as the client does. A selector a
  fault does not use — `route=` on a fault that never
  consults it, `path=` on anything but `HTTP_STATUS` — is refused with
  `ValueError` instead of being accepted and ignored.
  Importing it adds no `aiohttp`, no `cryptography` and no `pytest`. The names
  the two fakes share live in `aioloxone.testing.device`;
  `aioloxone.testing` re-exports every name it did before, unchanged, and
  `aioloxone.testing.server` re-exports them too — its `__all__` gains the four
  synthetic-identity constants — so no import path a consumer uses changes.
- `aioloxone.probe(session, host, *, port=None, ssl=None, sleep=None)` reads a
  Miniserver's API-key probe — serial, firmware version, `httpsStatus`, the
  cloud-relay and trust flags — without building a session: no public key, no
  websocket, no login. A discovery or configuration flow gets the device facts
  from the library instead of assembling `HttpApi` and `DialTarget` itself. The
  serial stays out of the `repr`, the TLS value and the configuration refusals
  are the constructor's own, and `sleep` is the §3.3 back-off a test injects
  (there is no reason for a configuration flow to pass one).
- `aioloxone.validate_command_path(path)` checks a raw command path that a
  consumer did not build from a typed control, and returns it unchanged or
  refuses it with `LoxoneArgumentError` before anything is sent: empty, `.` and
  `..` segments (also after percent-decoding), `?`, `#`, `@`, backslash and
  control characters, malformed or structural percent escapes, and an argument
  that is neither a finite number nor an id (`nan`, `inf`, `1e400`,
  `manualPosition/5O`). A typo no longer becomes a `Code 200` that the
  Miniserver answers with `"0"`.
- `from aioloxone import ...` now also gives `MiniserverClient`, `ApiKeyInfo`,
  `AuthFailureLedger`, `probe` and `validate_command_path`, so a consumer needs
  no submodule path for the client and its companions. All five resolve on
  first use, so `import aioloxone` imports neither `aiohttp` nor
  `cryptography`: the shipped fake Miniserver stays independent of the client,
  and a consumer that only reads a contract type does not load the crypto
  backend.
- `AcControlMode` and `VentilationDetails` (`aioloxone.controls.climate`) and
  `AUTO_ACTIVE_STATE` and `AUTO_STATE_FALLBACK`
  (`aioloxone.controls.shading`) are in their module's `__all__`: they were
  public names a consumer could import, but a `from module import *` or a
  linter could not see them.
- The test kit's async fixtures are declared with `pytest_asyncio.fixture`, so
  they work in pytest-asyncio's default *strict* mode as well as in `auto`: the
  mode a consuming suite picks is no longer the kit's business. The price of
  opting in is one dependency the consumer already has to run an async suite.
- The sdist ships a test suite that runs. The archive no longer carries the
  lane-dispatch tests (`tests/r3/`, which drive this repository's own tooling
  and cannot start without it), and the tests that read repository-only evidence
  skip with a reason instead of failing on a missing file, so `pytest` from an
  extracted archive is green for a packager. CI builds the sdist, extracts it
  and runs that suite, and the release workflow runs the same content gate on
  the artefacts it is about to publish.

- `aioloxone.redaction` answers the default-deny questions in public:
  `has_registered_owner`, `has_allow_list`, `is_allowed_field` and
  `is_never_shown_field` (whether a record field is always marked).
  `is_raw_block` stays exported next to them.

- Clearing a text value can be built and sent. An empty action is a
  sendable segment — it is how a cleared text input travels — so
  `Command(uuid=…, action="")` is legal, `TextInput.text_input_command("")`
  builds it, and the JSON Schema mirror accepts it while `None`, `False` and
  `0` are refused at construction with `LoxoneArgumentError` instead of
  failing later inside the command builder with a `TypeError`. The refusal
  names only the type of the rejected action, never its contents, so a
  mapping or bytes carrying a code or token cannot reach a log through it. Whether
  **firmware** clears the input on the trailing-slash route is *not*
  established: it is inferred and stays open as live check **LC-A.9-9**,
  whose pass line is a confirmed empty `text` value (WP-P.11).
- A command argument that is not a real number refuses instead of doing
  something surprising, in the builders that go through the two shared
  gates. `_shared.number_argument` serves the continuous scales (dimmer,
  light-controller and shading positions, colour pickers, colour
  temperature, media and tts volumes, Slider and ValueSelector values,
  Daytimer default values and every temperature formatter of the climate
  family, including the Economy offsets): `nan`, both infinities, a boolean
  and a non-number raise `LoxoneArgumentError`, and a valid number clamps
  into the documented domain. `_shared.whole_number_argument` serves the
  durations and counted ids: `setTimer`, `starttimer`, `startpause`,
  `setoverride`, `startOverride/`, the security spans and service-mode
  spans are **whole seconds** and refuse a fraction rather than rounding one
  (their documented floor still clamps a negative one), and
  `playZoneFav/{id}` takes a non-negative whole id and refuses a negative
  id, a fraction, a boolean, `nan` and both infinities (0 is accepted: the
  protocol leaves the starting id unspecified). An
  absolute-time slot (`override/…/{until}`, `startmodetimer`,
  `startVentilationTimer`, `startEmergencyTimer`) is kept as the exact
  integer it was given — a stamp past 2^53 no longer loses its low bit —
  with `0` and `-1` the only non-positive values it accepts, and the
  low-level `getjwt` permission is read the same way. An integer argument
  in an integer slot is written to the wire from its own digits, up to the
  interpreter's integer-string limit (4,300 digits by default); a longer one
  is refused with `LoxoneArgumentError` instead of a bare `ValueError`. Not every builder
  uses these gates, and these keep their own policy: the enumeration slots
  (mode, service-mode, temperature and profile ids, the AC mode, fan and
  airflow slots) read through `as_whole_number`, which refuses a fraction,
  `nan`, an infinity, a boolean and junk text but accepts numeric text and
  is not exact past 2^53; the ventilation speed and intensity read through
  `as_number` with a local 0–100 clamp and round a fractional percentage;
  `volume_step_command` ignores its `volume_modes` argument by design (the
  step words do not depend on the mask today); and `accepts_absolute_volume`
  reads its mask with a lenient fallback (an unreadable mask counts as 0),
  because it answers a question about device metadata, not a command
  argument. Breaking: `step_temperature_command(0)` raises where it
  returned `""` — with the empty action sendable, the empty string is no
  longer a safe "no command" marker — and a fractional duration, which used
  to reach the wire, now raises.
- `AcControl.command_set_override` keeps every digit of a whole duration:
  `2**53 + 1` was sent as `9007199254740992`, and `10**400` was refused
  although `startpause` accepted it.
- Setting a target in the Economy window with an extreme but finite value
  (`-1e308`, `1e308`) raises `LoxoneArgumentError` instead of a bare
  `OverflowError`.
- A ventilation timer profile whose `interval` is not whole seconds (a
  fraction, an infinity, NaN, a boolean, non-integral text such as
  `"1e-400"`, or no interval at all) is no longer read as 0:
  `VentilationPreset.interval_seconds` is `None`, and `command_preset`
  refuses it instead of building a zero-duration `setTimer/0/…` action.
  Whole numeric text (`"90"`) is still read, exactly. A whole interval past 2^53 keeps its exact value. Breaking for
  type checkers: `interval_seconds` is now `int | None`.
- `IntercomV2.answers` finally answers. It read the structure file's
  name-to-uuid map, so it always returned `()`; it is now a static decoder
  of one live delivery, `IntercomV2.answers(value)`, and the new
  `IntercomV2.answers_state_uuid` names the state to subscribe to
  (breaking; the property never worked). What a subscriber callback
  receives is a `StateValue`: `answers` accepts that delivery as it stands
  (it decodes its `value`), and `answers(state.value)` decodes the same.
  Narrow `answers_state_uuid` (it is `None` when the block has no such
  state) and use the decoded tuple inside a callback that returns `None`;
  the docstring shows the pattern, and a test type-checks and runs it.
  Which payload shapes a real project sends is open live check
  **LC-A.10-6**.
- Discovery no longer blocks or trusts strangers. `discover()` runs on the
  event loop instead of a worker thread, a cancelled search releases UDP
  7071 immediately, and a reply counts only when it claims the very address
  it arrived from — the reply text is unauthenticated and forgeable by
  anyone on the network. The default reply socket is now the IPv4 wildcard
  on UDP 7071: it used to be resolved from a blank host, which answered a
  loopback address, so a search started without `bind=` never heard a
  Miniserver answering at the host's own address. Breaking for users of the
  test seams: `discover(socket_factory=…, monotonic=…)` is gone; `target=`
  and `bind=` (used loopback-only by the tests) replace them.

- Eight small review defects in the rebuilt model layer are fixed, each with a
  test that failed without the fix.  `Climate` temperature readings now use
  the structure file's own unit rule instead of a private copy that could
  drift; a `Dimmer` position command is bounded by the block's own min and
  max instead of an invented 0–100 ceiling, so a block that counts to 255
  can be driven to its true end; a structure file nested too deep for
  Python is refused as a typed `LoxoneUnsupportedError` instead of crashing
  with `RecursionError`, and a non-text key in `controls` is skipped with a
  debug log (SR-1.4) where an `AttributeError` was possible; name-and-category kind guessing for digital inputs now
  requires a whole word (a trailing plural is allowed), so a short table
  word buried inside a longer one no longer decides the kind; light-scene
  index keys that differ only in spelling ("1.0", " 1") no longer produce
  duplicate entries; the display renderer keeps `%%` escapes and degree
  signs in the text a value carries instead of re-expanding them, so
  `100%%` renders as written and literal format text — an escaped NUL
  included — survives the slot substitution; `motion()` on a Jalousie, Gate
  or Window now answers the new `MotionDirection.UNKNOWN` when the travel
  flags carry no direction rather than claiming the cover stands still (a
  false flag beside an unreadable peer is no direction either); and the
  command line dials port 443 when given `--tls` without `--port` and stops
  quietly when its output pipe closes (`aioloxone raw | head` exits instead
  of listening forever, also when the stream goes quiet after its last
  line, and a caller's `run(out=...)` stream keeps its descriptor).

### Changed

- Importing `aioloxone.anonymise` no longer loads the test kit. The six
  server-side frame encoders it uses (`encode_header`, the four table
  encoders and `uuid_to_bytes_le`) moved to `aioloxone.protocol.encoding`, so
  the anonymiser no longer pulls in the fake Miniserver, its corpus loader
  and its synthetic device. `aioloxone.testing.encoding` still exposes the
  same six names with the same signatures and behaviour; only the
  recommended import path changed. `import aioloxone.testing as kit` still
  binds `kit.encoding` (`kit.encoding.encode_header` keeps working), and
  every name the package exposed before the move is still there.
- `Anonymiser` takes an optional `firmware` (the version text the probe
  reported), and `Anonymiser.self_check` an optional `structure=` (the
  structure output, always validated from its root). Both are keyword-only
  additions; existing calls keep working.
- Callbacks are delivered from a queue after the connection has applied
  each value, so inside a callback `state`, `snapshot()` and `structure` may
  already show a newer value than the event being delivered, never an older
  one. A `StructureChanged` callback sees the announced structure or a later
  one. `connect()`, `start_updates()` and `close()` still return only after
  their own events were delivered; a test that pushes a value and reads its
  subscriber's output must yield to the event loop first. Delivery logs one
  warning when 10,000 events wait for a slow callback.
- The test suite is about a minute and a half faster. The R.3 gate worlds, the
  provenance fingerprint corpus and the interface stub snapshot are built once
  per session instead of once per test, and the patch-path plugin tests drive
  one long-lived node process instead of one per patch. No assertion moved and
  no test was lost; the one proof that needs twenty real dispatches is marked
  `slow` and still runs in CI's macOS jobs.
- What the library says about the protocol got checked against the
  documentation and corrected. `Fault` members now state the close situation
  they actually mean (4003 is a user blocked after failed logins, not a
  blocked device; the `LL_CODE_*` faults expire at the next token or
  `route=` command, not at any command), the alarm, ventilation, NFC, smoke,
  meter, weather and lighting members carry the document section each claim
  rests on, and claims with no evidence were deleted rather than softened. A
  kit built on the library (Home Assistant, loxone-mcp) reads these
  docstrings; they now say what the device does.
- Internals were tidied where the provenance gate still matched the old
  reference project; behaviour and the public API are unchanged. The
  value readers (number, flag, text) shared by every control family live in
  one small module, `aioloxone._reading`; enum tables, dispatch tables and
  test fixtures went back to the plain literal form when the cleverer one
  only moved tokens around; and the similarity gate now flags no file and
  excuses no window over `src/` and `tests/` (small matches in seven files
  stay visible under the threshold on purpose) with an allow-list that masks
  nothing but eight protocol facts, this repository's own import headers, and
  the two language idioms the owner allowed (see
  `docs/provenance/proposed-patches/P.1b-allowlist.md`).
- The README's Credits section became Acknowledgements: the library is
  described as an independent implementation written from Loxone's published
  documentation, with the rebuild recorded in
  [docs/provenance/AUDIT.md](docs/provenance/AUDIT.md).
- A reply route is now read the same way by every part of the library
  (L.7, review items m7 and 2). `commands.command_word_of_control` and
  `ll.command_word_of_control` were two implementations of the one §7.4
  extraction that disagreed on empty routes, and the §7.4a correlation key
  kept a third parse that treated separators differently: a route like
  `/dev/sps/version` extracted the word `version` but keyed on the empty
  string, and the transport would match such a reply against nothing. There
  is now one segment reading in `aioloxone.protocol.ll` (`command_route`),
  used by both word extractions and by the key, and it keeps command
  arguments at their wire positions: an echo with an empty `io` uuid slot
  (`dev/sps/io//<uuid>`) is refused `unroutable-control` instead of matching
  an outstanding command (L.7c, review findings 1 and 3), and so is an `ios`
  echo with an empty uuid slot (`dev/sps/ios/<hash>//<uuid>`): the uuid-shape
  scan behind the documented slot no longer selects the uuid of a later slot
  (L.7d, review finding 6). A route shorter than three non-empty segments
  whose first segment is `jdev` — `jdev`, `JdEv/sys`,
  `salt/example/jdev/sys` — reads the word `dev`, as the auth spec's step-2
  normalization applies before its length rule, instead of `jdev` (L.7d,
  review finding 3). A route of nothing
  but separators stays the `unroutable-control` refusal.
- The fake Miniserver mints its RSA key pair at most once per seed instead
  of once per instance, and mints it on `start()` on a worker thread instead
  of in the constructor on the event loop (L.7, review items m28 and 1).
  Building one costs 50-200 ms of CPU, and a test session that starts many
  fakes on a handful of seeds paid for one key per fake, on the loop.
  "At most once per seed" is bounded: a session using more than 32 distinct
  seeds can evict and remint one, and two fakes started at the same instant
  on one cold seed may each mint (the same pair, one of them kept). An
  unseeded fake still mints fresh values every time. A key read that
  overlaps a cold `start()` now waits for the one pair the start installs
  instead of minting a second pair the worker would replace, and an
  application served straight from `build_app()` prepares the pair off the
  loop during `AppRunner.setup()` before it can serve (L.7c, review
  finding 2).
- Seeded fakes draw their salts and tokens from an earlier position of the
  seeded stream than 0.1.0 did, because key generation no longer consumes
  the instance's own stream. The key pair of a cold seed is unchanged and
  every value stays a pure function of the seed, but absolute minted values
  differ from 0.1.0; compare runs within one version, not across it.

### Fixed

- `aioloxone record` scrubs the host of more URL-shaped values.
  A scheme of one letter now counts as a scheme (RFC 3986 §3.1), so
  `z://host` is scrubbed like `http://host`; the host taken off a URL is the
  host alone, never its port, query or brackets, and a trailing root dot does
  not hide it; and a host shorter than three characters, such as the `0` of
  `zqx://0`, is no longer used as an original to search for, where it read the
  `0` of every documented number and refused a recording it could not tell
  apart. The version is part of the key the pseudonyms are derived from, so a
  recording made with the previous rules and one made with these share no name
  and no uuid.
- `aioloxone record` scrubs more URL-shaped values: schemes glued
  behind a word character (`x_http://host`) or longer than sixteen
  characters, and hosts written without `://` or with an encoded one
  (`//host.example/x`, `\\server\share`, `%3A%2F%2Fhost`, `http%3A//host`,
  digit-led, underscore and non-ASCII names and encoded `user%40host`
  authorities included); an address field the patterns only partly scrub
  is now replaced whole. Recordings made with these rules say
  `"redaction": {"tool": "aioloxone.anonymise", "version": "8"}`.
- Structure files over 5 MiB now load. The limit for one websocket message is
  now 64 MiB: a message must be smaller than 67,108,864 bytes. A larger one is
  refused with an error that names the limit. Before, files over 5 MiB could
  never load, and the connection reported that the Miniserver had closed it.
  A close 1009 that the Miniserver sends itself is still reported as the
  Miniserver's close, with its code.
- A failure inside your own structure cache no longer reaches `connect()` as
  an exception of your class, nor closes a session that is reconnecting. It
  is logged by its type only, and the session goes on without the cache.
- `kill_token()` now returns `True` only when the Miniserver acknowledged the
  kill with `Code 200` inside an `LL` envelope, and `False` when no kill was
  sent or it was refused, answered without an envelope, or failed. An
  acknowledgement is not a verified removal. In every case the
  client forgets the token, including one passed to the constructor, so no
  later connection uses it. A kill now waits for a running token refresh or
  login to finish instead of interleaving with it.
- A command answered with an encrypted reply while the structure file is
  downloading no longer has that answer taken for the file. Before, the
  command timed out and the download failed the whole connection. The reply
  now reaches the command that waits for it, and the download goes on.
- A late reply of a command that already timed out is no longer taken for
  the structure file during a download. A Miniserver refusal of the file
  request still fails the connection at once instead of after 60 s, and the
  file is decoded once, off the event loop, so a large download no longer
  stalls replies and keepalives.
- A downloaded structure file whose version differs from the one the
  Miniserver announced is refused, never applied or cached under the
  announced version.
- A Miniserver that drops the connection right after it connected no longer
  makes the client log in again every second: the reconnect delay only starts
  over after the session stayed connected for 60 s, not counting the time it
  takes to close the socket. Close codes 4004 and 4005, which report a
  changed user, still reconnect at once as before.
- A reconnect whose structure file did not change no longer re-parses and
  re-applies it, so controls and subscriptions keep their identity.
- A subscriber callback can now await the session it subscribed to.
  Callbacks run in one delivery task per session instead of inside the
  connection, so awaiting `close()` from a callback no longer deadlocks the
  session, and awaiting `command()` or `secured_command()` from a callback
  no longer times out because the reply was never read. A slow callback
  delays only later callbacks, never the keepalive or command replies.
- `close()` no longer swallows its caller's cancellation: a `close()`
  inside `asyncio.timeout(...)` now raises `TimeoutError` when the timeout
  fires. The connection is still closed, but the callback that was running
  is cancelled and the events not yet delivered, the final
  `ConnectionChanged(CLOSED)` included, are dropped.
- `close()` awaited from a callback now returns as soon as the connection
  is closed; `ConnectionChanged(CLOSED)` is delivered after that callback
  returns, as the last event. A second or concurrent `close()` now returns
  only once the session is fully closed.
- A second `connect()` called while the first is still connecting now waits
  for it and returns only once the structure is readable, or raises the
  same error the first call raises. Before, it returned at once with no
  structure and reset the shared login-failure ledger.
- A callback that raises is logged once, naming the subscriber by the
  registration number this session gave it and, for a built-in, `asyncio` or
  `aioloxone` exception, the exception type only. The exception's message,
  traceback and chain are never logged, so a token a callback put into its
  error cannot reach the log, and neither can a name the callback gave itself.
- A callback that cancels its own task no longer stops delivery for every
  other subscriber, and a cancelled `close()` no longer lets the remaining
  subscribers of the event in hand run.
- A subscriber that reads `snapshot()` and then subscribes no longer
  receives older values that were still waiting for delivery, so an entity
  that rebinds after a structure change cannot briefly show a stale value.
- Concurrent `run()` and `connect()` calls on a first-pass login refusal
  now behave the same whichever came first: `connect()` applies its retry
  window once, `run()` keeps retrying with one reconnect loop, and
  `close()` stops everything. Before, two `run()` calls could leave a
  reconnect loop running after `close()`.
- `close()` called in the same moment a reconnect was due no longer lets
  that reconnect start, and once `state` reads `CLOSED` no task of the
  session is left unless a callback is still running.
- `close()` is now documented as the awaited shutdown: awaited outside a
  callback, it returns only after every task the session started has
  ended. A host that cancels `run()` at shutdown without awaiting it, as
  Home Assistant does, must await `close()` in its own stop hook.
- A callback whose name cannot be read safely no longer stops delivery.
  The log line names the subscriber by its registration number and, for a
  built-in, `asyncio` or `aioloxone` exception, the type by identity; any
  other type is "a consumer-defined exception type". It never reads the
  callback object, so a callable whose attribute lookup raises can no longer
  skip other subscribers or put its text into asyncio's error log.
- A `connect()` called just as a `run()` first pass was refused with 401
  now reports that refusal instead of starting a second first pass that
  `run()`'s retry loop would orphan.
- After a cancelled first `start_updates()`, the retry delivers its events
  only once the cancelled callback has finished its cleanup, and that
  callback can no longer let the retry's `connect()` or `start_updates()`
  return before their events were delivered.
- A failed first `start_updates()` can be retried after a new `connect()`,
  and it raises only after the events its pass queued were delivered. A
  repeated `connect()` or `start_updates()` on a live session returns at
  once instead of waiting behind unrelated callbacks.
- A scene command refuses an argument that is not a whole scene number with
  the library's own `argument_out_of_range` error instead of a bare Python
  error: the text form (`"1e309"`, `"5"`) used to raise `TypeError` from the
  sign check, and a fraction (`1.5`) used to be spelled onto the wire as a
  scene number no numbering produces. An exact integer keeps every digit up
  to the interpreter's integer-string limit, and a whole float (`2.0`) still
  spells the whole number it names.
  (Backlog L.5e; the shared formatter's own `OverflowError` for an integer
  beyond the float range was already fixed before this release.)
- `to_jsonable()` no longer raises a bare `OverflowError` for an aware
  datetime that hugs the ends of the calendar range: shifting such a datetime
  to UTC can fall outside that range, so it is published as an ISO 8601
  string in its own offset instead, which the schema accepts.
  (Backlog L.5g.)
- A smoke alarm's service mode no longer raises a bare Python `ValueError`
  for a duration the interpreter cannot spell: the counted whole-number gate
  refuses an integer past the interpreter's integer-string limit with
  `argument_out_of_range` (a negative duration that clamps to its floor still
  builds the floor), and the command spells its duration through the shared
  wire formatter like the other counted arguments.
  (Backlog L.5g.)
- An integer too long for the interpreter to spell is refused cleanly in the
  negative sign too: the continuous gate's refusal message and two builders'
  own messages used to `repr()` the value and raise a bare `ValueError`
  while building the refusal, so every builder that goes through the shared
  number gates now answers with `argument_out_of_range` for such an integer
  in either direction.
  (Backlog L.5g.)
- The light-scene builder that addresses a scene by name no longer raises a
  bare Python `AttributeError` for a name that is not text — `10**400`,
  `None`, bytes and the like refuse with `argument_out_of_range`, the same
  word a blank or separator-carrying name already used.
  (Backlog L.5g.)
- A test driving `aioloxone.testing.FakeClient` no longer sees a state it
  pushed before `start_updates()` delivered twice once the stream arms, nor
  delivered at `close()` on a pass that never arms: the pre-arm push sets
  the device store only, and the arming tables carry it once — the delivery
  the loopback fake gives (WP-P.10e).
- A text pushed on `aioloxone.testing.FakeClient` with its own `icon_uuid`
  now reaches a subscriber with that icon. A text entry is icon uuid + text,
  so the device keeps the icon with the text: the arming table carries the
  icon the push was given, and a later `push()` of the same text keeps it,
  as the loopback fake already did. Before, the arming table carried the
  fake's default icon, so a test that named an icon before `start_updates()`
  silently read the default (WP-P.10e).
- The command builders the L.5g review named no longer raise a bare Python
  `ValueError` for an integer past the interpreter's integer-string limit:
  `override_command`, `alarm_arm_command`, `alarm_command`,
  `jalousie_auto_command` and `secured_details_request` refuse such an
  integer with `argument_out_of_range` before it is spelled,
  `totals_command` and `command_action` name it by sign and digit count in
  their message, and a rocker direction the table does not carry refuses
  typed instead of raising an unspellable `KeyError`. The same gates reach
  `ventilation_timer_command` and `node_value_command`, and
  `LightControllerV2.command_change_mood` and `command_learn` refuse a mood
  id of that shape with the typed word rather than the interpreter's error.
  The `until` slot of `override_command` and the three `ClimateControllerUS`
  timer builders read their end time through the same gate, so an end time
  too long to spell refuses there too.
  (WP L.5h, L.5h2, L.5h3.)
- Decode-side readers no longer raise bare Python errors for hand-built
  numbers: a pool daytimer entry value beyond the float range names no cycle
  instead of raising `OverflowError`, an infinite minute of day covers no
  window instead of raising `OverflowError`, a namespaced message-center issue
  id refuses an entry uuid or namespace past the interpreter's integer-string limit with
  `argument_out_of_range` — the same word an empty uuid already used — and a
  `/jdev/cfg/api` reply that is such an integer reads as an unreadable reply
  and refuses with `not_an_object`. Every value that decoded before still
  decodes.
  (WP-L.5i).
- The `Ventilation.command_preset` refusal for an argument that is not one of
  the block's profiles names the argument: when the argument carries an
  `.index` that is a method of its own type — a plain string, say — the
  message used to spell that method out
  (`<built-in method index of str object at 0x…>`) instead of the value, and
  it now spells the value the caller passed.
  (Backlog L.5j.)

- Control text no longer raises a bare Python `ValueError` for an integer
  past the interpreter's integer-string limit — the shared text reader
  answers the empty text for it, and with it every reader that renders
  names and labels through it — and the IRC daytimer's temperature reader
  answers no id instead of a bare `OverflowError` for an integer beyond the
  float range.
  (Backlog L.5k.)

- Six refusals no longer run the refused value's own `str` or `repr`. The
  alarm arm mode of `alarm_arm_command`, the action word of `alarm_command`,
  the mode of `jalousie_auto_command`, the learned mood name of
  `LightControllerV2.command_learn`, the name of
  `lightscene_scene_command_by_name` and the channel of
  `SecuredDetails.credential` are now spelled through the shared
  message-safe naming, so a value whose own `repr` raises is named by its
  type (and the secured-details channel names an integer too long to spell
  by its digit count), and each answers
  its own `argument_out_of_range` instead of the value's own exception; a
  name that is not text at all is refused for its type before anything calls
  `strip()` on it.
  (WP L.5p.)
- A number refusal no longer blows up when the refused value's own `repr`
  raises. A builder whose refusal spells the argument through the shared
  number gates — the ventilation speed and interval of
  `ventilation_timer_command`, for one — now names a value whose `__repr__`
  raises by its type (`<unprintable ClassName>`) instead of leaking the
  `__repr__`'s own exception in place of the refusal. The refusal still
  arrives as a `LoxoneArgumentError` with the usual reason word (Backlog
  L.5m item 1).
- The record built from a `securedDetails` reply — and the per-channel pair
  inside it — can no longer be serialised at all, redacted or not: it holds
  stream user names and passwords, and even a marker-shaped copy would say
  which channel holds a usable pair. Asking for one now raises, and its
  debug representation prints every field name with no value behind it.
- The debug representation of a parsed structure, a control, a room, a
  category, a message-center entry, a statistic output, a resolved target, a
  dial target and an NFC access record no longer prints project names,
  addresses or user names — and the redacted payload now refuses the same
  values: the NFC access-history user name, a dial target's host, cloud
  domain and port and an API-key probe's serial are marked there too, and a
  test proves that for every hardened record the payload hides every field its
  repr hides. A held record reaches `%r` log lines and test failure output.
  Each record names the fields it shows; anything else prints as
  `***` — including a field a library subclass adds, because the library's
  subclasses keep the hiding repr (a test forbids replacing it); a
  `@dataclass` subclass of your own generates a fresh repr that prints
  everything. A subclass of a record that refuses serialisation refuses it
  too.
- The message-center and statistic-output display names are now marked as
  project text in redacted payloads — previously a statistic output's name
  leaked when a control was redacted on its own instead of through the whole
  structure — and the two serialisation paths now answer identically.
- `to_jsonable` no longer emits a model's private internal fields (the
  control rating view among them); they were never part of the published
  shape.
- The shareable payload is now default-deny: under `redact=True` a record the
  redaction rule set does not know is refused instead of having its fields
  passed through, a registered record that publishes by allow-list emits
  only its listed fields, and a record field named like something no owner
  may ever show — a name, title, message, user, ip, mac, host, serial or
  snr — is marked under every owner. Plain JSON data you pass in keeps its
  keys judged as before: a `name` key in your own dict is not marked just
  for its spelling.
  The records that used to print personal or project text through their
  debug representation — system information, the config-API probe, message-
  center entries and notifications, ventilation modes and presets, moods,
  RGB light scenes, wallbox sessions, radio details and options, intercom
  outputs, stream addresses, parsed URLs, discovered Miniservers among them
  — now print a hiding representation and have no payload at all until
  someone registers the fields that may travel. The token, the API-key
  probe result, the dial target, the NFC access record, the session key and
  the salt publish by allow-list too, so a field your own subclass of one of
  them adds has no payload either (see the fail-closed entry below). A radio's out-of-range
  error names the control by its action uuid instead of its project name.
- A redacted payload of a whole parsed structure — directly, or inside a
  snapshot — no longer leaks room, category or control names. Two paths did:
  a room or control the project filed under a key spelled like another
  record (`token_data`, say) lost its name marks, and a field a subclass of
  a room, control or of the structure itself added travelled verbatim. Under
  `redact=True` the structure is now walked as typed records, so every room,
  category and control is judged by its own class; the payload keeps the
  lean view's shape and still leaves out the raw document and the index.
  A control's state names are Loxone's own: a state called `name` or
  `title` now keeps its uuid in the redacted payload. In plain JSON data you
  pass in, an entry key under `rooms`, `categories`, `controls`,
  `all_controls` or `message_center` no longer changes how that entry is
  judged; `aioloxone.redaction.holds_entries` names those sections.
- **Breaking for `redact=True` callers that pass their own types:** the
  shareable payload is now fail-closed. `redacted_payload` and
  `to_jsonable(..., redact=True)` publish only this library's own record
  types — the exact classes, each by its declared fields and the fields its
  allow-list names. A subclass you define of any library record (a room, a
  control, the structure, a token, a target), a dataclass of your own, and any
  object with its own `to_jsonable()` now raise `TypeError` naming only the
  class, at any depth: such a type can add, substitute or drop values, and
  the library cannot know which. Previously a subclass was judged by its
  base's rules and a custom `to_jsonable()` view was redacted as plain data,
  which let a subclass publish values its own view had replaced or left
  out. Unredacted serialisation is unchanged. Convert your own types to
  plain JSON data before redacting them; plain data keeps the key rules.
- Inside a redacted record, only the maps whose keys are identities or
  Loxone state names — the structure's room, category, control and
  message-center maps and the `states` maps — treat their keys as data. Any
  other mapping field keeps the usual key rules, so a key such as
  `ms_info` or `token_data` inside it still marks what sits beneath it.
- A control, room or category whose file key is spelled like the raw
  `mediaServer` section, `raw` or `details` now appears in the redacted
  structure as its own entry with its name marked and its state uuids
  intact; before, the entry was dropped or replaced by a single marker
  (which the Home Assistant integration's device diagnostics then shipped as
  the control). The raw `mediaServer` section itself is still marked whole.
  This applies to the parsed structure only: in a plain document such as a
  raw recording, an entry keyed `mediaServer` is still marked whole and an
  entry keyed `raw` or `details` is still left out, so `aioloxone record`
  never writes a private host filed under such a key.
- **Breaking for `redact=True` callers that pass custom containers or
  scalars:** a value whose type is not exactly `dict`, `list`, `tuple`, `str`,
  `int`, `float`, `bool` or `None` (an aware `datetime`, the parser's
  read-only dict view and the library's own enums are kept) now raises
  `TypeError` naming only the class, before any of its data is read — a
  `dict`, `list` or `str` subclass, or a `Mapping` of your own, could hand
  over different values than it shows. A `@dataclass` subclass of one of
  those types is refused the same way, including a dataclass mapping passed
  as a snapshot's states: decorating a class does not make its data part of
  the contract. A value under a field that is already
  marked, or inside a raw section, is still dropped or marked rather than
  refused. A record now counts as the library's own only when its class is
  the library's class object, whatever module name it carries.
- `to_jsonable` no longer runs a property or other descriptor named
  `to_jsonable` while looking for an object's own view, in either mode: only
  a plain method defined on the class is a view. An object whose
  `to_jsonable` is a property is refused as outside the contract, and the
  refusal names only its class — a dataclass one included: the unredacted
  walk used to fall back to its fields and publish the very values the
  declared view was there to leave out, while the redacted mode refused it.
- **Breaking for `redact=True` callers that pass custom mapping keys:** a
  key the payload will publish is judged by its exact type before it is
  formatted. A `str` subclass, or an `int` enum with its own `__str__` or
  `__format__`, used as a key now raises `TypeError` naming only its class,
  instead of that display form becoming the key of an otherwise marked
  payload. It holds wherever keys are published: an ordinary mapping, a
  snapshot's states, a mapping whose values are marked whole (the
  operating-mode names) and the raw media-server section. Exact `str` and
  `int` keys are unchanged.

- A scene id above 2**53, given as an integer or as text, arrives exactly
  as it was given. `LightsceneRGB`
  spelled the id through the general wire-number format, which rounds past
  2**53, so scene 9007199254740993 was sent as its neighbour 9007199254740992
  when the block's own list offers both, and the `activeScene` label join
  read the state value through the same float detour, so both ids answered
  with the same label. An integer argument is now spelled as itself, and the
  scene read — a `sceneList` key or an `activeScene` value — parses every
  spelling through `Decimal`, so a large id keeps its identity (review round
  L.5c). A state from the binary value table is a binary64 float and holds
  only what that float holds.
- A `sceneList` key whose whole-number spelling would explode past the
  interpreter's integer-string limit (`"1e5000"`) is skipped as no scene at
  all, where reading the list used to raise `ValueError` and lose the valid
  neighbour key with it (review round L.5c). An interpreter with no
  integer-string limit (`PYTHONINTMAXSTRDIGITS=0`) keeps CPython's default
  bound instead of refusing every id, and a float scene value reads under a
  decimal context that traps `FloatOperation`.
- `aioloxone raw | head` exits on any descriptor number, and a caller's
  stream stays a caller's. The closed-pipe watcher refused a FIFO duplicated
  to a descriptor above `select`'s 1024 cap and the run kept listening after
  the reader was gone; the poll is a `selectors` poll now (kqueue, epoll, no
  descriptor cap). And the exit's stdout silencing moved to the console
  entry point: `run(out=...)` — including `run(out=sys.stdout)` under
  `contextlib.redirect_stdout`, where the caller's writer *is* `sys.stdout` —
  never rewrites the stream's descriptor any more; only the console script
  points its own stdout at devnull, when its reader is really gone (review
  round L.5c).

### Security

- `aioloxone record` no longer gives away where the house is. The sunrise and
  sunset times in a recording, read beside its date, place a house to a few
  tens of kilometres; they, the Miniserver's local clock and any other
  sunrise, sunset, dawn, dusk, sun-position or time-zone state now read `0`
  (a pseudonym in the text table), and the anonymiser's self-check refuses an
  entry where one survived. The recording `tests/corpus/house-2026-11-11`,
  made before this fix, carries those two values and is inside the 0.1.0
  sdist on PyPI; an owner patch leaves it out of future sdists, and it is
  retired with 0.1.1 (see below).
- The anonymiser is now default-deny in the whole structure file, not only in
  `msInfo`. A key, text or number it does not know as part of the Loxone
  structure format is replaced (a pseudonym, or `0` for a number) instead of
  passing through, so a name typed into a free-text field, a host name, a
  token, a `user=`/`pass=` pair, a street address or a phone number stored as
  a number no longer reaches a recording. A control's `details` block (where a
  camera keeps its user and password) is dropped by the anonymiser itself.
  Known room, category and control names are now found in any case and from
  two characters on. Recordings made with the new rules say
  `"redaction": {"tool": "aioloxone.anonymise", "version": "3"}`; the
  anonymised structure keeps fewer fields than before.
- A number in the structure is kept only where the record that holds it
  uses that key for a protocol number (a room's or control's rating, a
  control's restriction bits, a category's colour, the id of a weather
  field, timer or mode, a statistic's frequency). Every number of `caller`,
  `mailer`, `mediaServer` and of a section the anonymiser does not know now
  reads `0`, so a phone number or a coordinate stored under a key called
  `id`, `color` or `frequency` no longer reaches a recording. (The first
  version of this entry claimed that already; it was not true for those
  key names.)
- A recording no longer keeps text that looks like a coordinate
  (`51.0543`, `51,0543`, `51.05, 3.72`): it is replaced wherever it is
  written, and the self-check refuses it. Ordinary measurements (`21.5 °C`,
  `1013 hPa`) and clock times are kept, and so is the weather forecast.
- Location states are found in more spellings: `sun_rise`, `dayLength`,
  `solarNoon`, `localTime`, `gmtOffset`, `lat`/`lon` and the German and
  Dutch words for sunrise, sunset and dusk now read `0` as well.
- A state name or sub-control key that holds one of your room, category or
  control names is replaced; an icon, a control or category type and a
  weather label are kept only in their documented forms (a surname or a
  token in those places is replaced, and so is a control type the library
  does not know or a category type outside the four documented ones).
- The anonymiser now works from a schema of the structure file instead of
  rules about key names. Three review rounds showed the old rules leaking:
  a phone number survived under `frequency` in a room or a nested object,
  a private word survived as a state name once it was used twice, and an
  icon field kept any lower-case word. Now a key the structure spec does
  not describe at that place is removed together with its value, at any
  depth (unknown sections, `caller`, `mailer`, `mediaServer`, `times`,
  `modes`, `autopilot`, `roomGroups` included); a number is kept only in
  its documented range (a rating 0 to 10, restriction bits 0 to 63, a
  statistic frequency 0 to 12, …); a state name is kept only when the
  controls spec documents it for that control's type, even if the type
  occurs once; and an icon only as a custom `Icons/<uuid>.png`. The
  self-check validates the written structure against the same schema.
  Value-table numbers and text-table texts of states the spec does not
  document now read `0` or a pseudonym. Recordings made with these rules
  say anonymiser version `4`; they keep fewer fields and state names than
  before, while every control, room and category whose id is schema-valid
  stays.
- Coordinates are found in more spellings, the same way when anonymising
  and when checking: with leading zeros (`0013,1275`), with a degree sign or
  minutes (`51°3'15"N`), and as a pair even when one half is round
  (`53.26; 0.00`, `53,26; 13,12`). A reading with an explicit unit such as
  `21.5432 °C` is a measurement again and is kept (the previous version
  replaced it).
- `solarMidday`, `sunTransit`, `sunAlt`, `zeitzone`, `tijdzone`,
  `zomertijdOffset` and similar state names count as location states, in
  the value table and the text table.
- Recordings of real hardware are no longer part of this project. The
  test corpus is synthetic only; the real-house recording
  `tests/corpus/house-2026-11-11` is retired with 0.1.1, and a hand-built
  entry of the same shape replaces it in the tests. `aioloxone record` stays,
  as a best-effort local tool for someone who wants to share a recording of
  their own Miniserver: review its output with
  `scripts/record-checklist.md` and never commit it. Its documentation now
  lists what the anonymiser does not catch.
- Last hardening round of the anonymiser (recordings say version `5`). A
  state name is kept only when a state table of the controls spec lists it,
  so a command word (`on`) or a detail field (`maxLength`) no longer keeps
  its values; a state bound as a list, a credential state and a free-text
  state never keep their values, whatever other name shares their uuid, and
  a section the anonymiser removes can no longer change a kept value. A
  degree written with decimals (`51.00°`) is a coordinate; a reading with a
  unit (`21.5432 W`) is kept. A format keeps only one bounded conversion, so
  it cannot carry a long digit run. An IPv4-shaped `swVersion` is kept only
  when it is the firmware the Miniserver reported. A text reply the
  Miniserver sends as a binary message is dropped like any other text reply.
  The self-check now applies exactly the rewrite's rules. A huge integer no
  longer aborts a recording, and empty location text no longer counts as a
  leak. An unknown control type string reaches the debug log only when it
  is shaped like a type name.

## 0.1.0 - 2026-11-29

The first functional release. Importing `aioloxone` gives you the session
contract, the error hierarchy and a client
(`aioloxone.transport.MiniserverClient`) that keeps itself connected, plus the
typed structure model, the control families, the redaction hook and a fake
Miniserver for tests (`aioloxone.testing`). Contract v1 is pre-1.0: a later
0.x minor may still change public names.

### Added

- The ventilation block's own capabilities grow two typed flags:
  `Ventilation.typed_details.has_air_quality` and
  `Ventilation.typed_details.has_heat_exchanger` decode the `hasAirQuality`
  and `hasHeatExchanger` details the device delivers but no document names
  [O owner's Gen 1, fw 17.3, 2026-11-26]. A consumer hides the matching
  reading (`airQualityIndoor`/`airQualityMax`; the spec names no heat-exchanger reading yet)
  only when the block *names* the flag `false` — tell absence from an
  explicit false by testing the raw key in `details`, exactly as the
  humidity flags are handled today (WP-L.4).

- The session can read two things off the device over plain HTTP:
  `await client.fetch_file(path)` returns one finite device file — a
  `camimage/{uuidAction}/{timestamp}` bell picture, an intercom still — as
  `(body, content_type)`, refusing a body over 8 MiB before it is read into
  memory, and `await client.sys_info()` returns the raw `/jdev/sys/info`
  diagnostics text exactly as served, refusing a body over the parser's
  1 MiB diagnostics cap before it is read. Both ride the HTTP token form; a
  refused read maps through the status table, so a 401 on either is a
  `LoxoneInvalidCredentialsError` (a refused read, not a reauth trigger).
  Neither the authenticated URL nor the file path ever reaches a log line.
  `MiniserverSession` gained the two `fetch_file` and `sys_info` members —
  additive, a MINOR, but a consumer that implements the protocol itself (a
  hand-written fake session, checked with `isinstance`) must add both before
  the check passes again. The fake Miniserver serves both —
  `fake.add_file(path, body, content_type=...)` and `fake.set_sys_info(text)`
  — so a consumer test can exercise them without a Miniserver on the network
  (WP-L.1).

- The fake Miniserver can now refuse those two reads the way a real device
  does: `fake.set_read_refusal(403)` makes the token-form `sys_info` and every
  registered `?autht=` file read answer HTTP 200 with an `LL` refusal envelope
  (the shape observed on **LC-L.1-1**), and `fake.set_read_refusal(None)`
  restores the bodies, so a consumer test can drive the client's refusal
  handling without a Miniserver on the network (WP-L.3).

- The fake Miniserver and the integration harness can push a weather table:
  `FakeMiniserver.push_weather(entry)` and `MiniserverHarness.push_weather(entry)`
  broadcast one weather record as the Miniserver's identifier-7 weather event,
  so a consumer test can exercise `WeatherEvent` delivery without a Miniserver
  on the network (WP-B.23).

- A read-only command line, `python -m aioloxone` (WP-A.15, `docs/cli.md`):
  `raw` prints every state and event, `pretty` the room, control and state
  tree, `web` the same tree on a page served on 127.0.0.1 only, `info` the
  firmware and counts, `discover` the Miniserver that answers the LoxLIVE
  probe, and `record` an anonymised corpus entry. No subcommand sends a
  control command, the password is read from `LOXONE_PASSWORD` or a prompt
  and never from the command line, and an NFC reader's codes and tags show
  `[redacted]` in every view. The web view refuses any request whose `Host`
  header does not name the loopback server. Each run removes the token it
  logged in with from the Miniserver when it ends, and `discover` exits 3
  when nothing answers.

- `aioloxone record` always redacts: the structure and every frame are
  anonymised before anything is written, every file passes the one
  redaction hook as well, and the recorder refuses to write when its
  self-check still finds an original value. There is no option that turns
  this off. Review a recording with `scripts/record-checklist.md` before
  committing it.

- `aioloxone.discovery.discover(timeout)` finds a Miniserver on the local
  network with the LoxLIVE broadcast and returns its address, port and MAC,
  or `None`; `parse_discovery_response` is the one place the reply format
  lives. It runs its socket work in a thread and stays silent on networks
  that drop broadcasts.

- `aioloxone.anonymise.Anonymiser(seed)` turns a structure file and recorded
  frames into shareable test data: uuids keep their Loxone shape, names,
  serial, MAC, addresses, phone numbers and URLs are replaced, a field it
  does not know is replaced rather than kept, text states are kept only
  when they are a measurement, NFC credential records are dropped, and a
  self-check fails loudly, without printing the original, when anything —
  or anything shaped like an address or a phone number — survived.
  It also recognises national phone numbers (`0475 12 34 56`,
  `(03) 123 45 67`, `0032 475 12 34 56`) and e-mail addresses with accents
  (`jörg@müller.de`) wherever they appear, keeps a language code or
  firmware version only when it looks like one, and always replaces what a
  `TextInput` holds. A number written with a decimal comma (`0475,1234`) is
  treated as a measurement. Names inside free sentences cannot be recognised
  automatically; `scripts/record-checklist.md` lists exactly where to read
  them before a recording is committed. It now also catches an IP address
  at the end of a sentence, phone numbers written with non-breaking spaces
  or dashes or glued to `tel:`/`GSM:`, IBANs, Belgian national register
  numbers and MAC addresses of any vendor, and replaces unknown numbers in
  the Miniserver's `msInfo`; weather field labels such as `temperature` are
  kept. The checklist's manual pass lists every place to read and what no
  tool can recognise (postal addresses, licence plates, names in sentences,
  coordinates written in text).

- `aioloxone.transport.AuthFailureLedger` and `MiniserverClient(auth_failures=...)`:
  pass the same ledger to every client built for one Miniserver so the 401 count
  survives a client thrown away after a failed setup; a successful `connect()`
  clears it.

- A rebuilt fake Miniserver for tests (`aioloxone.testing`, R.3 lane
  `testing`, `docs/spec/testing.md`). It speaks the real protocol on
  127.0.0.1 only — key exchange, one-time keys, `enc`/`fenc`, tokens,
  secured commands, binary tables and pushes — and is byte-for-byte
  reproducible from its seed. Faults can target one route (`route=`,
  `path=`), the 401 window can be re-armed, tokens revoked, and command
  handlers may return any JSON value. `aioloxone.testing.harness`
  (`MiniserverHarness`, `run_harness`, the `miniserver_harness` pytest
  fixture) runs a real `MiniserverClient` against it, so integrations can
  test against a Miniserver without one on the network.

- The session now stays up on its own (WP-A.7, `docs/transport.md`). Once
  `start_updates()` has reported `CONNECTED` — or with the single call
  `run()` — every dropped connection is followed by a new one, with the
  stored token, after a back-off that doubles from 1 s to 5 minutes with
  random jitter, and the push stream is re-armed for you. You see one
  `RECONNECTING` when the connection drops and one `CONNECTED` when it is
  back, however many attempts it took. One table decides every Loxone close
  and error code: a blocked (4003) or disabled (4006, or 423) user is never
  retried and emits `AuthRequired`; a firmware update (4007) waits at least
  a minute; a full house of connections (4008/901) keeps trying and tells
  you once with `SlotsExhausted`; a restart tells you once with
  `OutOfService`. A Miniserver that is still booting and refuses the
  password is retried quietly — only five refusals spread over at least five
  minutes ask you to re-enter credentials — both on a running session and on
  the first connection made through `run()`, so a reboot no longer locks such
  an installation out for hours. A bare `connect()` still reports its own
  refusal at once. A new or refreshed token always reaches you as
  `TokenChanged`; `close()` never deletes it on the Miniserver. When the
  project changes, the new structure is loaded and `StructureChanged` arrives
  before any state of a new control. `stats.reconnects` counts the passes.

- `MiniserverClient` talks to a Miniserver for one connection pass (WP-A.6,
  `docs/transport.md`). Every request and the websocket ride the
  `aiohttp.ClientSession` you pass in, and TLS is the value you decide —
  the library creates no session and no `SSLContext`, and never guesses TLS
  from the port. `connect()` probes the device, exchanges keys,
  authenticates and loads the structure (downloaded only when its
  `lastModified` changed, through an optional `structure_store`);
  `start_updates()` then arms the push stream and reports `CONNECTED` only
  once the initial value and text states are in. Commands wait for the
  Miniserver's reply and fail loudly on a refusal; with a `VerifySpec` the
  result says whether the state stream really confirmed the write, because
  a `Code 200` alone proves nothing. Secured commands, `securedDetails`,
  the 30 s keepalive with a 90 s read watchdog, and Remote Connect /
  CloudDNS resolution for installations reached through Loxone's cloud are
  part of it. Reconnecting after a dropped pass is WP-A.7's.
- A provenance gate (`scripts/provenance/run_gate.sh`, WP-R R.1), so
  "nothing here is derived from the reference implementation" is a
  measurement and not a promise. `similarity.py` fingerprints every
  source file twice — tokens as written, and a normalised *shape* where
  every name, string and number is erased so a renamed copy still
  matches — and reports the share of each file's fingerprints that also
  occurs in a reference corpus built at run time from git refs and
  cached outside the repository; the threshold is 0 % exact and 1 %
  shape per file after `allowlist.toml` masks generic boilerplate, and
  every allow-list entry carries its own token window and reason and is
  re-checked on load. `citations.py` fails on a comment that cites the
  reference implementation, because a citation documents derivation even
  where the scan finds nothing. `audit.py` turns both reports into
  `docs/provenance/AUDIT.md`, which classifies every file under `src/`,
  `tests/`, `schema/` and `scripts/`. The gate runs in prek and CI
  report-only until R.3 is merged (the tree still holds ported files),
  and the rework prompts now send an implementation run to `docs/spec/`
  instead of to the reference source.
- The gate now proves the thing an R.3 rebuild must get right (WP-F.1).
  `interface_snapshot.py` records each lane module's public interface —
  `stubgen` output, no bodies — under `docs/provenance/interface/`, so
  the binding contract (CG-5) lives in git instead of git-ignored
  scratch; `interface_check.py` fails a rebuild that drops or changes a
  public name, signature, dataclass field or base, and reports additions
  without failing. `similarity.py --mask-interface` hides that recorded
  interface from the pre-rewrite scan — keeping a signature
  byte-identical is required, so it is not evidence of copying — while
  bodies, parameter defaults and decorator arguments stay visible.
  `run_gate.sh` gained a lane mode (`--targets-file`, `--prerewrite`
  with the rebuilt tests compared too), now fails a blocking run whose
  reference corpus is missing instead of passing it, defaults to the
  reference's current main branch as well as the pinned commit, and ends
  every run with one ran-or-skipped line per scan and its flagged count.
  The citation lint no longer lets a `provenance-allow` marker or a
  same-named own module silence it from inside the flagged file.
- The three tools WP-R R.3 step 3 asks every lane for are declared dev
  dependencies (WP-F.3): `hypothesis` for the property tests over every
  encoder/decoder pair, `pytest-benchmark` for the table-decode baseline
  on a synthetic large house and `mutmut` for the mutation baseline, with
  `[tool.mutmut]` naming the target set mutmut 3.x reads it from and the
  files its sandbox needs. Nothing ships because of it: the library still
  depends on `aiohttp` and `cryptography` alone (D6). `uv.lock` is an
  owner-only file, so the lockfile half of the change arrives as owner
  patch `09-uv-lock-r3-dev-deps.patch`; until the owner applies it, a
  checkout that declares these tools fails `uv sync --locked`.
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
- The crypto, command builders and the auth/token state machine
  (`aioloxone.protocol.crypto`, `.commands`, `.auth`, `.const`): AES-256
  command encryption with zero padding and the rotating salt (reply
  decryption also accepts the PKCS#7 padding the fork's captures show
  on the wire), RSA
  session-key exchange, the documented credential and token hashes
  (SHA1/SHA256 per challenge), every text command as a typed builder,
  and `AuthMachine` — a sans-I/O state machine that logs in with a
  password or reuses a stored token (`checktoken` first), refreshes at
  `min(0.9 × remaining, 1 day)` with permission 4, keeps the token
  across reloads and failed refreshes, and kills it only on entry
  removal (decision D7; LC-A.4-1, LC-A.4-2, F#8, F#12 ride along). A
  `SecuredCommandQueue` runs visualisation-password commands one
  `getvisusalt` round-trip at a time and drops any entry older than
  30 s, so a gate never opens long after the user gave up (A.4, R4
  §2.5–2.6, `docs/protocol/auth.md`).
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
- Typed controls for blinds, alarms, NFC readers and intercoms
  (`aioloxone.controls.shading`, `.security`, `.intercom`): Jalousie,
  Window, Gate and WindowMonitor with the documented open-percent
  inversion on positions and a gate stop built on the documented
  `stop` word — whether firmware honours it is gated by LC-A.10-1;
  Alarm with the 2026-09-13 live-verified arm commands
  (`delayedon/0` home, `delayedon/1` away — the old suite had it
  backwards) and the `armed`/`disabledMove` mode read; SmokeAlarm causes;
  PresenceDetector without the fork's invented illuminance and noise
  states (fiction F#23 — the raw data stays reachable untyped);
  NfcCodeTouch and Tracker with one timestamp helper that keeps Unix
  milliseconds and seconds apart and credential records whose `repr`
  cannot leak a code; Intercom and IntercomV2 bells, missed-ring lists,
  pulse outputs and a secured-details record that hides its passwords
  in every formatted form. Commands are plain action strings; they
  become typed commands with the transport. Open points are live
  checks LC-A.10-1 to LC-A.10-6 (A.10, R4 §2.12-§2.13).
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
- Energy, media, weather and system controls
  (`aioloxone.controls.energy|media|weather|system`, A.12): typed read
  models for `Meter` (register roles, the documented `totalFormatNeg`
  format chain, storage percentages), `EnergyManager`/`EnergyManager2`
  load payloads, `PowerUnit` fuse and device-info bitmasks, Wallbox Gen. 2
  (both spellings of the type name, charging sessions with the `-1337`
  no-price sentinel), the Energy Flow Monitor node tree and its two read
  commands, `WallboxManager`, `LoadManager`, spot-price and PV forecasts;
  `AudioZoneV2` commands and state decoding — the fork's
  `on`/`off`/`mute`/`source` commands and `metadata`-style states are
  fiction and were deliberately not ported; weather tables decoded by A.3
  map onto a typed snapshot whose conditions are keyed by the stable Loxone
  ids, never by project-language text; and the system surface — Message
  Center entries with a neutral severity enum, push notifications, the
  `sys/info` diagnostics tree, `cfg/api` capability flags and the
  sunrise/sunset helpers with the document's contradictory units isolated
  in one named place. Writes stay out until 1.0 (post-1.0 list), open
  hardware questions ride along as LC-A.12-1…9, and `docs/controls/`
  explains each evidence tag.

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
- A fake Miniserver to write tests against (`aioloxone.testing`): a real
  aiohttp server on `127.0.0.1` that speaks the wire rather than standing in
  for a connection object — key exchange, password login and token reuse,
  encrypted and visualisation-password commands, the binary value and text
  tables in A.3 framing, keepalive, every documented close code, and the
  bootstrap HTTP endpoints (A.5). Synthetic structure and states only, so no
  project data is ever shipped. Tests steer the device instead of patching it:
  `push` and `feed` move a state, `echo` teaches the fake which state a write
  moves, `sent` says what actually arrived (decrypted, with the transport),
  and `inject(Fault.X)` stalls, drops the TCP transport without a close frame,
  refuses the next upgrade, answers 420/477/503/901, sends the out-of-service
  header, an estimated or garbage header, a truncated body, or a new
  `lastModified`. `from_corpus` replays a conformance entry and
  `assert_sent_matches_corpus` checks the commands the session owed it. The
  pytest fixtures `fake_miniserver`, `fake_miniserver_config` and
  `fake_miniserver_factory` ship with the package, so the Home Assistant
  integration tests the same device (B.3). Every protocol belief the fake
  encodes carries an evidence tag, and each inference is a named config knob
  with a live check (LC-A.5-1, LC-A.5-2); guide:
  `docs/testing/fake-miniserver.md`.

### Changed

- The section display titles are personal data: `catTitle` and `roomTitle`
  of `msInfo` show `[redacted]` in every `redacted_payload`, in `info` and
  in a recorded structure file (SR-7.5, owner ruling 2026-11-26, vector
  SI-31) (WP-L.4).

- The spec now records the owner's rulings from the WP-L.2 and WP-L.3
  reviews: `Target.serial` is text, the diagnostics size cap belongs to
  `controls/system.md` and the session enforces it while reading, the
  rights-side refusal of a §5.7 read is its own error row, the fake's
  `set_read_refusal` knob is specified, section titles joined the personal
  list, and the two ventilation flags above became spec text. Documentation
  only — the behaviour each row describes is already shipped (WP-L.4).

- `Target.serial` is the serial as text, and it now carries one. The
  resolved target record's `serial` member is `str | None` holding the API-key
  probe's `snr` verbatim — the serial is hex/MAC text forwarded unchanged into
  hostnames, which an `int` cannot hold (owner ruling of 2026-11-10,
  `docs/spec/contract-pending.md`). Before, the member was typed `int | None`
  and the session left it `None` on every pass, so a consumer building a
  CloudDNS or Remote-Connect URL from `session.target` had no serial to build
  with. The redaction rules are unchanged: the member is still marked, so a
  `redacted_payload` of the record shows `[redacted]` (WP-L.2).

- **Behaviour change:** a device read that answers HTTP 200 with an `LL`
  refusal inside the body is an error now, not text. A Miniserver whose token
  rights refuse the route answers the token form of `/jdev/sys/info` this way
  — `Code 403` inside a 66-byte envelope, observed live (**LC-L.1-1**) — and
  `sys_info()` used to hand that envelope out as if it were the diagnostics
  text (and `fetch_file()` as if it were the file), so the consumer only found
  out when parsing failed. Both reads now raise `LoxoneCommandRejected`
  carrying the code — the class the contract names for a non-success LL
  `Code`, an ordinary `HomeAssistantError` in Home Assistant, deliberately
  *not* an auth class: the same user serves the XML under basic auth, so a
  reauth would heal nothing. A `Code 200` envelope and every non-envelope
  body (the BOM-prefixed XML, a camera still) still pass through exactly
  unchanged (WP-L.3).

- **Behaviour change:** a room controller's automatic operating modes now
  read as `ClimateMode.AUTO`, not heat or cool (owner ruling 2026-11-11).
  `OperatingMode.AUTO_HEAT` and `AUTO_COOL` (IRCv2 codes 1 and 2,
  "Automatic, only heating/cooling allowed") and the legacy
  `IRoomController` modes 1 and 2 ("Automatic, currently heating/cooling")
  all present as `AUTO` through `OperatingMode.climate_mode`,
  `IRoomController.climate_mode` and `IRoomController.MODE_TO_CLIMATE`.
  Heating or cooling right now is the action, not the mode, so writing
  `setOperatingMode/1` reads `AUTO` back. The manual modes and the legacy
  modes 3-6 keep `HEAT`/`COOL`. A consumer that told the heating-only
  automatic mode apart by its `HEAT` reading must read the operating mode
  itself. Spec: `docs/spec/controls/climate.md`, vectors `ctl-cl-034`
  and `ctl-cl-035`.

- `schema/contract-v1.json` carries the owner ruling of 2026-11-04
  (WP-H.1, CG-G10-9/CG-G10-10): `TokenData` gains the optional
  `token_rights` (the raw `getjwt` rights bitmap, undecoded) and
  `client_uuid` (the per-session client identity) properties. Nothing is
  required and `additionalProperties` stays false, so a token store
  written before the fields keeps loading and a password field is still
  rejected. Contract v1 is unreleased; see `docs/contract.md` §Versioning.
- The source distribution is a library again (F.5). `uv build` used to
  put the working tree into the sdist — 523 files including the rework
  paperwork, the owner patches, the guard scripts, the CI workflows, the
  agent configuration and a fixture the provenance audit classifies as
  Ported. It now carries the package, its licences, the contract and the
  specifications, the schemas and the library's own tests: 185 files, so
  a distribution packager can build and test from the sdist and gets
  nothing that belongs to this repository's process. The three test
  modules that read repository tooling (`tests/provenance/`,
  `tests/meta/`, `tests/test_check_coverage.py`) stay out with the files
  they read. The wheel is unchanged.
  `scripts/check_package_contents.py` checks both artefacts and is what
  CI and the release run, so the contents cannot drift back.
- Agent instruction files are clean-room safe (F.4): every protocol
  statement in the skills now carries an evidence tag and a
  `docs/spec/` section or `LIVE-CHECKS.md` id instead of naming the
  reference implementation, and the Copilot review preamble flags any
  `Co-Authored-By:`/`Assisted-by:` trailer instead of asking for one.
  Compiled `.pyc` files are no longer tracked, so a fresh worktree stays
  clean after the first test run.

### Fixed

- A shareable payload no longer keeps a control's name. `redacted_payload`
  judged an object by its own class, and a registered per-type control
  (`IRoomControllerV2` and the rest of the controls registry) is a subclass of
  `Control` whose name matched no group of `PERSONAL_FIELDS`, so the
  project-chosen `name` — the field SR-7.5 names for every control — survived
  `redacted_payload`: a per-type control passed to it on its own kept its name.
  The whole-structure payload, the diagnostics path a consumer normally
  serialises, marked control names before and marks them still. The owner of
  an object now falls back to the nearest base class the sets know, so
  `control.name` is marked wherever it
  sits. Shapes, field names and the mark list are unchanged: uuids, type
  strings, states and numbers stay exactly as a diagnostics consumer needs
  them (WP-L.2).

- `client.sys_info()` refuses a large reply before reading it, not after. The
  size cap of `controls/system.md` §1 (1 MiB) is now enforced while the reply
  streams — the declared length first, then the accumulating body — so a body
  over it is a `LoxoneProtocolError` with `reason="oversize-body"` and never
  fills memory. Before, the whole reply was read first, so a device that
  declared a huge `Content-Length` and wrote nothing held the read until the
  request timeout instead of being refused at once.
  The same reads now also read a non-200 answer only as far as the head of its
  body — enough to tell an unknown route from a refused token — so a huge error
  body is never accumulated either, and a reply that declares a charset the
  machine does not know decodes as UTF-8 instead of failing (WP-L.2, review round 1).

- `parse_secured_details` accepted only a `str` or a plain `dict`, but
  `secured_details()` answers a read-only mapping (`MappingProxyType`), so the
  documented composition — feed the session's answer straight to the parser —
  raised `not_an_object` on every real reply. Both checks now accept any
  `Mapping`, matching the section reader and the JWT decoder. Found by the
  Home Assistant integration (WP-B.22): its camera tests could never fetch
  intercom details; the unit pair was never composed in a test before.

- A real Miniserver can be reached at all: it answers a fully encrypted
  (`fenc`) command with one cipher of the whole reply, which the session
  dropped as an unparsable unsolicited reply, so `getkey2` timed out on every
  connection (observed on firmware 17.3, LC-R.2a-1). Such a reply is now
  decrypted with the session key and routed; the value-only shape still works.
  The fake Miniserver can serve the real shape with `fenc_whole_reply=True`.

- A LightControllerV2 with an `EIBDimmer` circuit now counts it:
  `circuit_controls` lists it and `lcv2_circuit_level` reads its `position`
  like a Dimmer's, so a controller lit only through an EIB dimmer no longer
  reads as unknown. That an EIB dimmer can be such a circuit is not yet
  observed on hardware (LC-A.9-8).

- `color_temp_range` and `ColorPickerV2.typed_details` now ignore a kelvin
  bound that is not a whole number above 0. They fall back to
  `minKelvin`/`maxKelvin`, then to that end's default. When the minimum is
  not below the maximum, both defaults (2700/6500) are used. Before, a
  `TWMin` of 0 was reported as a 0 K bound, and an inverted `TWMin`/`TWMax`
  pair sent a 3000 K request out as `temp(100,2700)`.
  `typed_details.tw_min`/`tw_max` now read `None` wherever the range helper
  ignores a bound.

- A Home Assistant restart together with a Miniserver power cut no longer asks
  for credentials. A Miniserver that is still booting answers 401 to a valid
  stored token; with a stored token, `connect()` now treats that as a retryable
  `LoxoneConnectionError` (`code=401`) until the supervisor's 401 line is crossed
  (at least 5 failures spanning at least 300 s), and only then raises
  `LoxoneInvalidCredentialsError`, once. Without a stored token, and for close
  codes 4003/4006 and LL 423, the error stays immediate. `run()` is unchanged.

- A connection no longer fails when the Miniserver acknowledges the status
  stream after it has already sent the first state table. A table that
  arrives after `enablebinstatusupdate` was sent now counts towards
  `CONNECTED`, even when it comes before the acknowledgement (transport §3.5,
  owner ruling GAP-12; whether real firmware does this is LC-A.5-2).

- Auth replies are recognised as auth replies on an encrypted socket
  (`aioloxone.protocol.ll.is_auth_response`): the reply's `salt/<hex>/`
  envelope is stripped before the command word is compared, and `checktoken`
  joins the never-forward set the fork never sent [D p. 31-32]. A JWT or
  token reply can therefore no longer be handed to a state subscriber, or
  logged, on the encrypted path.

### Tooling

- A lane is a fresh separate repository now, not a worktree (WP-H.2,
  red-team findings A-1…A-4, A-17). `scripts/r3/build-lane-repo.sh <lane>`
  builds `$R3_LANES/<lane>` (default `~/r3-lanes`, refused inside the shared
  checkout or under any `github` path): a standalone git repository whose
  one base commit never contained derived code — allow-listed clean inputs,
  the committed interface snapshots rendered as stubs whose bodies raise,
  `.r3-forbidden`, and a tracked, read-only `LANE.json` recording the base,
  the targets and the hashes. Before the commit exists the build runs the
  gate's own similarity scan (byte identity and winnowing fingerprints
  against `docs/provenance/prerewrite-rev`) over the whole lane tree and
  deletes the half-built lane on any flag, so a body marked Clean, a renamed
  body and a near-copy all fail the build. `dispatch.sh` builds through it,
  records the lane in `.r3-lane-state/` and prints a start line rooted in
  the lane; its stray-worktree rule now allows only the shared checkout and
  the managed `.wt/` area. `scripts/r3/import-lane.sh <lane>` brings a
  finished lane back as patches — a preamble commit that removes the derived
  paths and restores the stubs, then the lane's own commits — refusing any
  patch outside the lane's row and the owner-only list, and verifying per
  touched path that the branch holds exactly the lane tip. `scripts/r3/
  close-lane.sh <lane>` then removes the lane, refusing while it is dirty or
  holds work the import did not carry. The old worktree removal loop is
  gone: there is no earlier tree in a lane to read, and no removal plan to
  keep.
- The R.3 lane setup is a script now, not a hand-off (WP-G.1, findings G-3,
  G-4, G-7, G-8, G-14, G-15). `scripts/r3/dispatch.sh <lane>` — the
  orchestrator's, run before any host starts — refuses to dispatch while the
  shared checkout sits on another branch, reads `core.bare` as anything but
  `false`, or lists a prunable or stray worktree; creates the lane worktree;
  regenerates the audit and writes `.r3-forbidden` from it; makes the
  `remove derived implementation` commit itself, so the derived bodies are
  gone before a lane could read them; writes `.r3-removal` and `.r3-targets`;
  seals all three read-only; and prints the host start line, which arms
  `CLEAN_ROOM`, pins the control files by hash and connects no MCP server at
  all. `scripts/r3/dispatch.sh --gate <lane>` then runs the lane's blocking
  provenance gate outside the sandbox, where the scan can read the reference.
  `scripts/r3/sandbox.sb` (with `sandbox-run.sh` and `sandbox-probe.sh`) wraps
  a host in the OS read sandbox that closes what a regex guard cannot —
  measured on this machine: the reference checkout, other checkouts' derived
  trees, `legacy/` and the user MCP config are unreadable inside it, the
  lane's specs and vectors stay readable. `.claude/settings.json` and
  `opencode.json` change only through the new owner patch
  `17-r3-window-mcp-and-sandbox.patch` (R.3-window MCP, browser and
  `WebFetch` denies, the `mcp__.*` hook into the path guard, a `file://` deny
  in tool payloads, Claude's sandbox block), and `docs/rework/queue/RUN-R.3.md`
  now matches the scripts. No library behaviour changes; nothing here applies
  itself.
- The blocking provenance gate can no longer be steered into a pass by the run
  it is judging (WP-G.4, finding G-11). `--blocking` is sticky — a later
  `--report-only` is a usage error, not a downgrade — and it requires
  `--prerewrite`: the rev must equal the pin committed in HEAD as
  `docs/provenance/prerewrite-rev` — the working-tree copy is not trusted,
  because the judged process owns it — or the rev the dispatch exported as
  `R3_PREREWRITE`; a `src/` or `tests/` target that git reports as a rename
  or copy since that rev, whose origin the run did not also declare, is
  refused, while added paths are judged as the new work they are. A scan that
  ran on part of the
  configured corpus now says `ran (k of n refs)` and names the refs it skipped,
  honouring `PROVENANCE_ALLOW_MISSING_REFS=1` prints that the opt-out was set,
  and an unresolvable default `reference-current` fails a blocking run instead
  of shrinking the corpus in silence. The gate also drops the git plumbing
  variables a hook exports (`GIT_DIR` and friends) before its first
  `git` call, and normalises every target path (`//`, `./`, interior `..`), so
  a caller cannot redirect its reference lookups to another repository or
  spell its way past a check. Report-only mode — what prek and CI run — still
  never blocks; its summary gained the same counts.
- The agent guardrails now hold where they previously only looked like they
  did (WP-F.2, delivered as `docs/provenance/owner-patches/05`–`08` for the
  owner to apply). A path is judged in the worktree that owns it and a shell
  command is judged segment by segment, so a session started from a parent
  directory or a sibling lane worktree is no wider than one started in the
  checkout; the clean-room rules reach every verb, the lane's own
  `src`/`tests`/`dist`, another checkout's copy of the same code, git history
  objects and a package-index fetch that names the reference (an
  owner-approved `uv add` still works); and the read tools (`Read`, `Grep`,
  `Glob`, OpenCode's `read`/`grep`/`glob`/`list`) reach the path rules at all,
  which they never did before. Owner-only paths live in one list —
  `scripts/guard/protected-paths.txt` — that the guards, the `protected-files`
  hook and a new `.github/CODEOWNERS` all read, so a guard script, an agent
  config, a CI workflow or the lockfile can no longer be staged and committed
  untouched — and neither can the git-ignored `.claude/settings.local.json`,
  which the guards refuse by path because the staged-tree hook cannot see it —
  and a `commit-msg` hook enforces AGENTS.md rule 11 on the message
  itself rather than on the `git commit` command line. Case scripts for all of
  it are in `docs/provenance/owner-patches/`, and a meta test now fails when the
  three agent hosts disagree about which tools reach a guard. No library
  behaviour changes; nothing here applies itself.
- One tool call can no longer switch the guard off (WP-G.3, findings G-5, G-6,
  G-12, G-14 and G-17, delivered as
  `docs/provenance/owner-patches/16-protected-writes-v2.patch` for the owner to
  apply after `05`–`08` and `15`). The owner-only comparison folds case the way
  the volume does, so `SCRIPTS/guard/_policy.py` is the file it names; the writers
  that reach it are modelled off argv rather than off redirection (`dd of=`, `>|`,
  `cp -t`, `ln`, `awk -i inplace`, `perl -pi`, an interpreter given `-c` or `-e`, a
  globbed or `$variable` target under a listed directory, a patch read from stdin,
  a glob or a name with no file behind it); the git writers that name *or could
  reach* a listed path are denied, whole-tree forms included; `.git/**` of any
  repository and the user-level agent config are never writable; and a hook
  bypass counts as a write to the gate — `-n`, `--no-verify`,
  `-c core.hooksPath=…`, a `git config` write to `core.*`, `include*` or
  `alias.*` (with `--global` too) and the owner's own skip switches, however the
  shell builds their name. `uv` calls that would rewrite the owner's `uv.lock` are
  denied (`--locked`, `--frozen` and `--no-sync` still run), and
  `check_protected.sh` and `gate_stop.sh` refuse to judge a repository whose
  common `core.bare` is true: a scratch `git init` that inherited `GIT_DIR` from a
  pre-commit hook wrote exactly that into the shared config, which is why the case
  scripts scrub the plumbing variables first and why section F of
  `protected-files-cases.sh` is that regression. Eleven lines join the owner-only
  list, six of them only for the R.3 window — the gate's own inputs, from
  `scripts/provenance/` to `pyproject.toml` — and R.4 drops those six again (the
  list is in `docs/provenance/owner-patches/README.md`). The
  orchestrator's own `scripts/r3/` joins it for good: WP-G.1's review measured that a lane
  could run `bash scripts/r3/dispatch.sh <otherlane>`, and that script commits with
  `--no-verify`, so `16` also refuses to *run* `dispatch.sh` or `gate.sh` while the
  clean-room rules are armed — every direct execution spelling is refused, and the
  orchestrator's unarmed session is the intended caller. No library behaviour changes;
  nothing here applies itself.
- The two repositories' guard directories now have a shared witness (WP-G.5,
  findings G-13 and G-17, delivered as
  `docs/provenance/owner-patches/18-lib-guard-gates-comment.patch` for the
  owner to apply after `05`–`08` and `15`–`16`). `scripts/guard/_lib.sh` said
  its gates were binding while only two were, and the truer comment — written
  in the integration repository — had no twin here, so the byte-identical
  guard promise broke on exactly that hunk. `18` carries the corrected comment
  verbatim into this repository and adds `scripts/guard/parity.sh` and
  `PARITY.sha256`: the manifest pins the content of all eleven `scripts/guard/`
  files the documented patch chains produce, a `guard-parity` prek hook hashes
  the directory on every commit, and the same bytes live in both repositories,
  so drift fails the next commit wherever it was caused. The README's
  integration line now names what that repository really needs (`05`, `06`,
  the `scripts/guard/` hunks of `07`, `08`, `15`, `16` — delivered there as
  `07i`, `08i` and copies), and the `.agents/skills/release/SKILL.md` claim is
  true with its timing: it joins the owner-only list when `16` is applied.
- The clean-room lane machinery now checks its own work (WP-H.4, delivered
  as proposed patches `21` and `24` to apply after `17` and `20`).
  `dispatch.sh` no longer trusts the lane builder's exit code: after a build
  it re-verifies the lane against the plan — every row stub present and
  tracked, the `LANE.json` manifest naming the tracked files and the real
  `.r3-forbidden` hash, nothing outside the allow-list — and refuses with the
  half-trusted tree removed (`24`). The clean-room guard stops flagging the
  honest audit work it asked for (red-team A-14, A-15): a stubbed package
  read is judged by the build manifest, a `Grep` pattern is a word rather
  than a location, a pathless `Glob` judges its own pattern root, the cache
  directory itself and `git tag -l` pass, and inside the lane sandbox the
  deny roots are path-resolved so `uv run` and `git status` work in a
  permitted lane without opening a sibling lane or any denied content
  (`21`, which also regenerates `PARITY.sha256` for the file `17` moved).
  `guard-clean-room-cases.sh` takes its roots from arguments or environment
  and passes 341/341 in a clean clone, and every fenced lane command in
  `RUN-R.3` is now fed to the armed guard by a test. No library behaviour
  changes; nothing here applies itself.
- The blocking gate now sits outside the lane it judges (WP-H.3, red-team
  findings A-6 and A-7, delivered as proposed patch `25` against the chain
  `main` + `17` + `20` + `21` + `24`). `scripts/r3/gate.sh <lane>` rebuilds the
  judged set from the orchestrator's own records — the lane table's row
  cross-checked against `LANE.json`, the hash-verified `.r3-forbidden`, and
  everything the imported branch changed under `src/` and `tests/` — and an
  empty set, a row disagreement or a change outside the row refuses. It scans a
  throw-away worktree whose toolchain comes from the base ref's own blobs
  (hash-checked before the scan), overlaid with only the judged paths, and
  refuses a `PROVENANCE_REFS`, `PROVENANCE_TARGETS`,
  `PROVENANCE_ALLOW_MISSING_REFS` or `R3_PREREWRITE` that could point the scan
  somewhere else. `.r3-targets` is out of the lane contract: `dispatch.sh` no
  longer writes it and the runbook, the gate paragraph in §Lane setup, §Cleanup
  and the review template say so, with the order import → gate → close because
  the gate still reads `LANE.json` from the lane tree the close deletes. The
  lane's own in-sandbox `uv run --no-sync scripts/provenance/run_gate.sh
  --blocking --prerewrite <pin>` stays as the lane's self-check — it can steer
  nothing that binds. `tests/r3/test_gate_inputs.py` runs the shipped artefact
  over a synthetic lane: an honest lane passes, a lane with its gate input
  re-planted is judged on the row's list, the A-6 and A-7 replays fail closed on
  the new gate and pass on the old one, and each refusal is shown to be a real
  refusal. Nothing applies itself; the library is untouched.
- The guard now fails closed when it is removed, and refuses the writes it
  could not name (WP-H.5, red-team A-5, A-9, A-10, A-11, A-12, A-16,
  delivered as proposed patch `22` to apply after `17`, `20`, `21` and `24`,
  with the integration mirror `22i`). The hook entries used to embed the
  guard path in shell double quotes, so a moved or deleted guard made the
  shell answer "command not found" — exit 127, which every host reads as "no
  opinion" and answers allow. All six entries now resolve through
  `scripts/guard/hook.sh`, which refuses (exit 2) when the script it names,
  its shared library or its policy module is missing or not executable.
  A write now counts as named wherever it can arrive from: a move or rename
  destination (`mv`, `git mv`, `git checkout`, `rsync` — A-5), an archive
  extract destination for `tar`, `unzip`, `bsdtar` and `cpio`, with `ditto`
  judged as a mover and an `rpm2cpio` pipeline denied on its `cpio` leg
  (A-16), an output file for `sort -o`, `uniq` and `curl -o`/`wget -O`
  writing into a protected path (A-16), and under an armed clean-room run a
  name built at run time — command substitution into a filename, brace expansion, a
  `VAR=` or `--git-dir=` prefix, a program name read from stdin, the ANSI-C
  `$'…'` quoting (A-9). `gh` and `git` publish verbs, the `gh api` write
  methods and an expansion-built variable name can no longer slip between
  the arguments (A-12); an MCP tool call reaches the path rules through its
  whole payload, and an armed lane answers allow only for servers its own
  manifest names (A-10). The opencode patch parser names every destination
  a patch writes — `*** Move to:`, CRLF bodies, indented and lower-case
  markers, git headers carrying a tab and timestamp, and the pure git
  rename that has no headers at all (A-11). `guard-push-cases.sh` passes
  50/50, `protected-files-cases.sh` 179/179 and `guard-clean-room-cases.sh`
  387/387 against the patched guard and fail 12, 25 and 30 of their new
  rows against the unpatched one, and two new meta test modules drive the
  shipped patch artefacts directly. No library behaviour changes; nothing
  here applies itself.

## 0.0.1 - 2026-10-31

Placeholder release that reserves the name; no functionality yet.
