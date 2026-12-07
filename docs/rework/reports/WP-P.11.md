# WP-P.11 — builders remainder (L-M12, L-M13, L-M15, L-m27)

Branch `wp/P.11-builders`, base `caff962` (on `wp/P.1-provenance-zero`).
Seven fix commits + this report:

| sha | finding | subject |
|---|---|---|
| `f716d39` | L-M12 | contract: send the empty action as the cleared-text segment |
| `2192abb` | L-M13 (shared) | controls: a boolean is never a command number |
| `52994e6` | L-M13 (media) | media: validate the tts volume and refuse a boolean favourite id |
| `4b6cc0e` | L-M13 (security) | security: floor presence spans through the shared number check |
| `eb62417` | L-M13 (climate) | climate: never retype a time argument behind the caller's back |
| `33f9edf` | L-M15 | intercom: make the answer decoder reachable and add its state uuid |
| `dd5c94e` | L-m27 | discovery: probe on the event loop and accept only self-named replies |

## L-M12 — text clear and the bare ValueError

`Command.__post_init__` refused `action=""`; README §Command construction
says the empty action **is** a sendable segment — the cleared text value.
`Command(uuid, "")` is now legal (only an empty `uuid` refuses);
`TextInput.text_input_command("")` builds the clear. Firmware acceptance of
the trailing empty segment is `[I]` and got a new live check, **LC-A.9-9**
(`LIVE-CHECKS.md`, before LC-A.11-1). The read-back proof is the fake-server
test `test_an_empty_action_segment_clears_a_text_state`
(`tests/testing/test_state_and_echo.py`): `jdev/sps/io/{uuid}/` echoes onto
the text state, so the segment round-trips end-to-end on the fake.

Non-vacuous: reverting `f716d39` fails
`tests/test_contract.py::test_an_empty_action_is_a_sendable_segment`,
`tests/controls/test_inputs.py::test_clearing_a_text_input_sends_the_empty_segment`
and the echo test (all three run red before the fix — observed).

## L-M13 — nan / inf / True / unclamped and silently-retyped numbers

One shared refusal point: `_shared._refuse_non_finite` (behind
`number_argument` and `format_wire_number`) refuses `bool` first
(`a boolean is not a command number: {value!r}`,
`reason="argument_out_of_range"`), non-finite unchanged. Spec split per
README §Arguments out of range: continuous scales clamp, non-numbers refuse.

* `2192abb` — shared check + lighting: `_clamp_kelvin`/`temp_command` pass
  the argument unconverted (their `float(...)` cast masked `True`), and the
  `percent_to_position` explicit-zero shortcut no longer doubles as a bool
  bypass (`False == 0` reached the wire path).
  Non-vacuous: reverting fails
  `tests/controls/test_lighting.py::test_every_number_argument_is_refused_before_the_wire[True]`/`[False]`
  and `tests/controls/test_inputs.py::test_number_setters_refuse_a_value_that_is_not_a_number`
  (DID-NOT-RAISE observed pre-fix).
* `52994e6` — media: `tts_command` volume clamps 0-100 through the shared
  check (was `tts/hi/nan` / `tts/hi/250` verbatim) and `favourite_command`
  refuses a boolean. The family's number formatter was **not** fully
  replaced here — `format_temperature` and shading's `_decimal` /
  `_open_percent_argument` / `_tilt_argument` still checked their own
  arguments; fix round **P.11b (item 8)** routes them through the one gate.
  Non-vacuous: reverting fails
  `tests/controls/test_media.py::test_tts_volume_is_clamped_and_validated`
  and `test_favourite_refuses_a_boolean` (2 failed pre-fix, observed);
  0 is no longer a legitimate favourite id (**P.11b item 3**).
* `4b6cc0e` — security: `_clamped_span` floors `time/…`,`presence/…`,
  `deactivate/…` at 0 and refuses nan/inf/bool (was `max(seconds, 0)` →
  `presence/nan`, `time/True`). It kept a fraction at this commit; **P.11b
  (item 2)** makes these three whole seconds — see below.
  Non-vacuous: reverting fails
  `tests/controls/test_security.py::test_presence_spans_refuse_a_value_that_is_not_a_number`
  (4 params DID-NOT-RAISE pre-fix, observed).
* `eb62417` — climate, five silent-retyping sites:
  `override_command` refuses a supplied `until` that is not a whole epoch
  second (was: slot silently dropped); `ventilation_timer_command` interval
  (was: 90.5/nan/True → `setTimer/0`, the **stop** form), `IRoomController.command_start_timer`
  seconds, `AcControl.command_set_override` duration (nan → the stop form)
  and `command_start_pause` all run through `number_argument` with their
  documented floors. At this commit the durations still accepted a fraction
  (`startpause/30.5`) and the annotations were widened `int → float`;
  **P.11b (items 2 and 5)** reverses both — a duration is a whole number of
  seconds and the annotations match the frozen interface again, which is why
  patch 50 no longer carries the climate/security hunks.
  `step_temperature_command(0)` now **raises** `argument_out_of_range`
  instead of returning `""`: with the empty action sendable (L-M12) `""`
  cannot double as a no-command marker; `ctl-cl-016`'s `null` is enforced as
  this refusal (`_step_case` rewritten), and `docs/spec/controls/climate.md`
  §commands + the vector's source line were updated in the same commit
  (docs/spec is not protected; the change matches the review-M12 ruling).
  Non-vacuous: reverting fails
  `tests/controls/test_climate.py::test_time_arguments_are_never_silently_retyped`
  (4 params), `test_fractional_durations_keep_their_fraction` (that test was
  replaced in **P.11b**: the fraction it asserted is now a refusal),
  `test_step_command_spells_the_amount` and
  `tests/controls/test_ventilation.py::test_timer_interval_refuses_a_value_that_is_not_a_number`
  (12 failed pre-fix, observed).

## L-M15 — IntercomV2.answers never worked

The property read `self.states.get("answers")`; the parser only ever puts
`name → uuid` text there (structure §SR-4.1), so the tolerant decoder behind
it never saw a payload and the property always returned `()`. Now:
`IntercomV2.answers(raw)` is a staticmethod decoding the live state value
the push API hands it, and `IntercomV2.answers_state_uuid` names the state
(pattern: `address_state_uuid`). `answers` is not in the intercom.md N6
frozen-name list. The `v2_with_answers` helper that `dataclasses.replace`d a
parser-impossible object into `states` is gone; the shapes are asserted on
the decoder directly, plus a regression that a states-map uuid decodes to
`()` (`test_answers_state_uuid_names_the_live_state`,
`test_v2_answers_yield_nothing_for_uuid_only_entries`).
Non-vacuous: reverting fails 9 intercom tests
(`TypeError: 'property' object is not callable` observed pre-fix).

Interface snapshot: `docs/provenance/interface/aioloxone/controls/intercom.pyi`
goes stale with this commit — delivered as **proposed patch 50** (below),
never applied on this branch.

## L-m27 — discovery on create_datagram_endpoint + sender check

`discover()` no longer wraps a blocking socket in `asyncio.to_thread`. It
runs on the running loop via `create_datagram_endpoint(allow_broadcast=True)`
feeding an `asyncio.Queue`, sends `PROBE` to `target`, and accepts a reply
only when `parse_discovery_response(data)` matches **and** the claimed
`ip` equals the sender address the datagram arrived from — the reply text is
unauthenticated and forgeable by anyone on the LAN; the check is library
policy, not a firmware claim (`[I]`, no hardware claim made, no LC needed).
Timeout → `None`; `OSError` on bind/send → DEBUG + `None` (best-effort kept);
`finally: transport.close()` makes cancellation prompt (the old probe held
UDP 7071 until the worker thread's `recvfrom` ended). Public test seams
`socket_factory`/`monotonic` and the `DatagramSocket` protocol are removed;
`target=`/`bind=` replace them. CLI `discover(args.timeout)` unchanged.
Tests are loopback-only (`127.0.0.1` responder endpoint): self-named reply
accepted + exactly one `0x00` probe, forged reply claiming 203.0.113.7
ignored, noise-then-good, silence, unusable bind address, and the
cancellation test that re-binds the port immediately after `cancel()`.
Non-vacuous: reverting `dd5c94e` fails every probe test (old `discover` has
no `target`/`bind` kwargs → `TypeError`), and the cancellation test's
premise (prompt close) is exactly the removed defect.

## Proposed owner patch

* `docs/provenance/proposed-patches/50-p11-intercom-answers.patch` — the
  one stale interface-snapshot region left after fix round P.11b: intercom
  `answers` staticmethod + `answers_state_uuid`. The climate and security
  duration annotations are `int` in the source again, so the snapshot
  matches them and those hunks are gone (the file was
  `50-p11-intercom-answers-and-duration-types.patch` before P.11b).
  sha256 `590bc90b242629f25a59e1a3c5aa37774c9c2526c847394e4d2c06271851a3b0`.
  Base: `git apply --check` passes on the final head of this branch, and in
  a scratch clone (`git clone --no-hardlinks .`) the patch applies and
  `interface_check.py` on `controls/intercom.py` then reports only the
  pre-existing `INTERCOM_TYPES` difference the review reproduced on
  `caff962`. Apply order: any time after this branch merges (it only touches
  `docs/provenance/interface/**`).

## Not done here

* `src/aioloxone/anonymise.py` — untouched per brief (P.11a owns it).
* No pushes, tags, PRs, or issue comments; no protected path edited;
  `git status` clean at the head of this branch.

## Questions

None blocking. One note for the orchestrator: the fractional-duration
pass-through (`startpause/30.5`) rests on the README continuous-scale rule,
not on a capture; if the orchestrator wants hardware evidence for fractional
seconds on `time/`/`presence/`/`setTimer/`/`startpause/` before the
integration exposes fractional durations, an LC entry can be drafted — no
code change is needed to answer it (the builders format what they get).

## Gate evidence (real output, final head)

`uv run --frozen pytest -q -p no:cacheprovider`

```
3848 passed in 454.08s (0:07:34)
```

`uv run --frozen python scripts/check_coverage.py` (tail)

```
  96.70 %  src/aioloxone/discovery.py  (statements 77, missing 2)
  ...
check_coverage: OK - all 62 modules are above 95.00 %.
```

(All modules touched are 99-100 % except discovery 96.70 %: the two misses
are the `sendto`-OSError and `error_received` DEBUG branches, unreachable on
loopback without injection seams that were deliberately removed.)

`uv run --frozen mypy`

```
Success: no issues found in 182 source files
```

`uv run --frozen ruff check .` / `uv run --frozen ruff format --check .`

```
All checks passed!
183 files already formatted
```

`uv run --frozen prek run --all-files`

```
check yaml...............................................................Passed
check json...............................................................Passed
check toml...............................................................Passed
check for broken symlinks................................................Passed
check for added large files..................................................................Passed
detect private key...........................................................................Passed
fix end of files.............................................................................Passed
trim trailing whitespace.....................................................................Passed
ruff check...................................................................................Passed
ruff format..................................................................................Passed
Detect hardcoded secrets.....................................................................Passed
mypy --strict................................................................................Passed
protected files (owner-only list, licence, policy, released CHANGELOG).......................Passed
guard parity (scripts/guard/* against PARITY.sha256).........................................Passed
agent files in sync with AGENTS.md...........................................................Passed
agent files meta test........................................................................Passed
provenance gate (report-only until WP-R R.3).................................................Passed
pytest (fast subset, no network).............................................................Passed
```

`PROVENANCE_ALLOWLIST=$HOME/github/wt/P.1/prov/allowlist-final.toml PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh`

```
provenance gate: summary
  scan similarity: ran, flagged 0
  scan citations: ran, flagged 18
provenance gate: findings above are expected until WP-R R.3 is merged.
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
```

Similarity: **0 flagged** (target met). The 18 citation hits are all pre-existing
guard-test vocabulary (`tests/meta/test_guard_budget.py` ×1,
`tests/r3/r3_support.py` ×3, `tests/r3/test_guard_patch17.py` ×1,
`tests/r3/test_guard_patch21_false_positives.py` ×10 — they quote the banned
term to test the guard); none of these files is touched by this branch
(`git diff --name-only caff962..HEAD` does not contain them).

## Spec / evidence ledger touched

* `LIVE-CHECKS.md` — new **LC-A.9-9** (firmware acceptance of the empty
  clear segment, `[I]`).
* `docs/spec/controls/climate.md` + `docs/spec/vectors/controls-climate.json`
  — `ctl-cl-016` now enforced as the typed refusal (vector expectation stays
  `action: null`; only the source wording changed).
* `CHANGELOG.md` `## Unreleased` — user-impact entries for all four
  findings, breaking changes called out.

## P.11b — fix round (review `~/github/wt/P.0/reports/P.11-review.md`, items 1-10)

Branch `wp/P.11-builders`, base of this round `0969dfe`. Five code commits
plus this report; every review item is mapped to one, and every item carries
a test that fails without its change (each revert was re-run in this worktree
and its output is quoted below).

| item | what | commit |
|---|---|---|
| 1 | discovery binds the IPv4 wildcard | `f4ac8c2` |
| 2, 5 | durations are whole seconds (climate, security, daytimer, servicemode) and absolute-time slots are exact | `bee3eb2` |
| 3 | media favourite id is a positive whole number | `bee3eb2` |
| 6 | the climate plan validates a target before it computes an offset; the `getjwt` permission is a whole number | `bee3eb2`, `9d08eed` |
| 8 | one numeric validation path (`format_temperature`, shading `_decimal`/`_open_percent_argument`/`_tilt_argument`) | `bee3eb2` |
| 4 | the empty action is text, and only text (schema + constructor) | `44e1cfa` |
| 7 | the echo proof goes through the typed `Command` path | `44e1cfa` |
| 9 | `IntercomV2.answers` takes the delivered `StateValue` | `2c3f6b1` |
| 10 | LC-A.9-9 firmware acceptance stays explicitly open | `2c3f6b1` |
| — | report wording, `CHANGELOG.md`, patch 50 shrink | `docs: report the P.11b fix round` (this commit) |

Items 2, 3, 5, 6 and 8 share `bee3eb2` because they edit the same files
(`_shared.py`, `climate.py`); splitting them further would have meant
partial-hunk commits of one file, which is worse to review than one commit
that states the rule they all follow.

### 1 — the default probe binds the IPv4 wildcard (`f4ac8c2`)

`discover()` took `local_addr=("", 7071)` from `create_datagram_endpoint`, so
the resolver chose the address. On this host it answered `127.0.0.1`; the
review's probe got `::1` first. Either way the default search never hears a
Miniserver answering the host's own address, and `cli/__init__.py` calls
`discover(args.timeout)` with that default. The signature now names
`("0.0.0.0", REPLY_PORT)` and passes `family=socket.AF_INET`.

Test: `tests/test_discovery.py::test_the_default_bind_is_the_ipv4_wildcard`
omits `bind=`, aims the probe at a loopback responder, and asserts both the
request the loop received and the found server.

Non-vacuous: reverting `src/aioloxone/discovery.py` fails it —

```
FAILED tests/test_discovery.py::test_the_default_bind_is_the_ipv4_wildcard - AssertionError: the default reply socket is an explicit IPv4 wildcard
At index 0 diff: {'local_addr': ('', 7071), 'allow_broadcast': True} != {'local_addr': ('0.0.0.0', 7071), 'family': <AddressFamily.AF_INET: 2>, 'allow_broadcast': True}
```

### 2 and 5 — a duration is a whole number of seconds (`bee3eb2`)

New gate `_shared.whole_number_argument(value, *, minimum=None, clamp=False)`:
a boolean, a fraction, `nan`, both infinities, text, `None` and containers
refuse with `LoxoneArgumentError(reason="argument_out_of_range")`; an `int`
is returned exactly, never through `float`; `clamp=True` is the documented
duration floor (a negative span is its own zero), `clamp=False` refuses below
the floor, which is what an id needs.

| site | before | now |
|---|---|---|
| `ventilation_timer_command` interval | `setTimer/90.5/…`, `1e-13` → `setTimer/0` (stop) | whole seconds, floor 0 |
| `IRoomController.command_start_timer` | `starttimer/2/60.25` | whole seconds, floor 0 |
| `AcControl.command_set_override` duration | `setoverride/90.5/…`, `1e-13` → stop form | whole seconds, floor 0 |
| `AcControl.command_start_pause` | `startpause/30.5` | whole seconds, floor 0 |
| `PresenceDetector` `time/`,`presence/`,`deactivate/` | `presence/30.5` | whole seconds, floor 0 |
| `SmokeAlarm.service_mode_command` | local `_whole_seconds` | the shared gate |
| `Daytimer.start_override_command` | `startOverride/1/90.5` → `90`, `nan` → `0`, `inf` → bare `OverflowError` | whole seconds, floor 0 |
| `override_command` `{until}`, `startmodetimer`, `startVentilationTimer`, `startEmergencyTimer` | float-based integer read: `-10` accepted, `2**53 + 1` → `2**53` | `_absolute_time`: exact `int`, `-1`/`0` the only non-positive values |

Annotations are `int` again, which is what the frozen interface declares, so
the climate and security hunks left patch 50.

Tests: `test_climate.py::test_every_duration_is_whole_seconds`,
`::test_a_duration_keeps_every_digit_of_a_large_integer`,
`::test_absolute_time_slots_are_exact_whole_seconds`,
`test_security.py::test_presence_spans_are_whole_seconds`,
`test_ventilation.py::test_timer_interval_is_whole_seconds`,
`test_daytimer.py::test_the_override_duration_is_a_whole_number_of_seconds`.
The three tests that pinned fractional wire forms
(`test_fractional_durations_keep_their_fraction`,
`test_presence_span_keeps_a_fractional_second`,
`test_timer_interval_keeps_a_fractional_second`) were replaced, not deleted:
the value they asserted is now a refusal.

Non-vacuous (reverting `controls/climate.py`, `controls/security.py`,
`controls/daytimer.py`; `_shared.py` kept so the helper still exists):

```
FAILED tests/controls/test_climate.py::test_every_duration_is_whole_seconds - Failed: DID NOT RAISE LoxoneArgumentError
FAILED tests/controls/test_climate.py::test_a_duration_keeps_every_digit_of_a_large_integer - AssertionError: assert 'startpause/9007199254740992' == 'startpause/9007199254740993'
FAILED tests/controls/test_climate.py::test_absolute_time_slots_are_exact_whole_seconds - AssertionError: assert 'override/3/9007199254740992' == 'override/3/9007199254740993'
FAILED tests/controls/test_security.py::test_presence_spans_are_whole_seconds[30.5] - Failed: DID NOT RAISE LoxoneArgumentError
FAILED tests/controls/test_ventilation.py::test_timer_interval_is_whole_seconds - Failed: DID NOT RAISE LoxoneArgumentError
FAILED tests/controls/test_daytimer.py::test_the_override_duration_is_a_whole_number_of_seconds[inf] - OverflowError: cannot convert float infinity to integer
FAILED tests/controls/test_daytimer.py::test_the_override_duration_is_a_whole_number_of_seconds[True] - Failed: DID NOT RAISE LoxoneArgumentError
6 failed, ... (daytimer: 6 failed; security: 3 failed; ventilation: 1 failed)
```

### 3 — a favourite id is a positive whole number (`bee3eb2`)

`favourite_command` checked only for a boolean, so `playZoneFav/nan`,
`playZoneFav/-inf` and `playZoneFav/0.5` were all buildable, from the module
function and from `AudioZoneV2.play_favourite()`. Both now go through
`whole_number_argument(minimum=_FAVOURITE_MIN)` with `_FAVOURITE_MIN = 1`.

**Decision:** id 0 is refused. The brief asks for "finite positive integer
only"; the earlier text here called 0 a legitimate id, which was the
library's own reading and not documented ([D §Music Server Zone Gen. 2 1657]
only names the command). `docs/spec/controls/audio.md` §Range classes was
updated in the same commit. If the owner wants 0 back it is one constant.

Test: `test_media.py::test_a_favourite_id_is_a_positive_whole_number`
(9 parameters, both entry points).
Non-vacuous (corrected in P.11e, review P.11b item 8): reverting
`favourite_command` to its `0969dfe` body fails **seven** of the nine
parameters — `[nan]`, `[inf]`, `[-inf]`, `[0.5]`, `[0]`, `[-3]` and `["12"]`
DID-NOT-RAISE — and `[True]` and `[False]` pass, because `0969dfe` already
refused a boolean. The earlier text here said all nine failed; the seven are
the proof. Rerun in P.11e: `7 failed, 2 passed, 26 deselected`.

### 4 — the empty action is text, and only text (`44e1cfa`)

`schema/contract-v1.json` demanded `action.minLength: 1`, so the payload the
library produces for a cleared text input failed its own language-neutral
mirror. The `minLength` is gone (and the property says why), and
`Command.__post_init__` refuses a non-string action with
`LoxoneArgumentError(reason="argument_out_of_range")` — `None`, `False`,
`True`, `0`, `1.5` and bytes were previously accepted and failed much later
inside the command builder with a bare `TypeError`.

Tests: `test_contract.py::test_an_empty_action_is_a_sendable_segment`
(now also covered by the schema sample), `::test_command_refuses_an_action_that_is_not_text`
(6 parameters), and the empty action joined `tests/test_schema.py`'s
round-trip samples.

Non-vacuous: reverting `contract.py` + the schema fails
`test_command_refuses_an_action_that_is_not_text` for all six parameters
(`DID NOT RAISE LoxoneArgumentError`), and reintroducing only the old
`if not self.action` guard makes the schema sample raise
`ValueError: Command.action must not be empty` at collection
(`ERROR tests/test_schema.py`).

### 7 — the echo proof goes through the typed `Command` (`44e1cfa`)

The previous claim was wrong: `tests/testing/test_state_and_echo.py` sent
`commands.io(TEXT_UUID, "")` straight at the fake, so no `Command` was
built and the test passed on both revisions. The new
`tests/transport/test_session.py::test_a_typed_empty_action_clears_the_text_state`
builds the action with `text_input_command("")`, sends it as
`Command(uuid=TEXT_UUID, action="")` through `session.command()` (the
library's only write path) against the shipped fake Miniserver, and proves
the read-back twice: `fake.states[TEXT_STATE_UUID] == ""` and the pushed
`StateValue` sequence `["to clear", ""]`.

Non-vacuous: reintroducing the pre-`f716d39` guard (`if not self.action:
raise ValueError`) fails it —
`FAILED ...::test_a_typed_empty_action_clears_the_text_state - ValueError: Command.action must not be empty`.
Against `caff962`'s `contract.py` the same `ValueError` stops
`tests/test_schema.py` at collection. Reverting to `0969dfe` does *not* fail
it (that guard is already gone there), which is exactly the point of the
correction: the typed path is what the test now covers.

### 6 — the plan validates a target first; the auth permission is a number (`bee3eb2`, `9d08eed`)

`set_temperature_plan` computed the Economy offsets (`comfort - low`) before
looking at the caller's value, so with comfort 21 °C: `target_low=nan`
surfaced a bare `ValueError` out of `math.floor`, `±inf` an `OverflowError`,
and `True` produced `setAbsentMinTemperature/20` — a plausible command built
from 1 °C. Every supplied target is now read through `number_argument`
before plan selection, and the refusal is the typed one.

The same review paragraph's second half: `protocol/commands.py::getjwt`
interpolated `str(permission)`, so an auth command could carry `nan`, `True`
or `1.5`. `_permission_slot` reads it as a whole number and refuses
otherwise — in `protocol/`, because that layer may not import the controls.

Tests: `test_climate.py::test_plan_validates_every_target_before_it_computes_an_offset`
(5 parameters, module rule + `IRoomControllerV2.command_set_temperature_plan`)
and `tests/protocol/test_commands.py::test_getjwt_refuses_a_permission_that_is_not_a_whole_number`
(8 parameters, plus the accepted `4` and `0`).

Non-vacuous (reverting `controls/climate.py`):

```
FAILED ...::test_plan_validates_every_target_before_it_computes_an_offset[nan] - ValueError: cannot convert float NaN to integer
FAILED ...::test_plan_validates_every_target_before_it_computes_an_offset[inf] - OverflowError: cannot convert float infinity to integer
FAILED ...::test_plan_validates_every_target_before_it_computes_an_offset[True] - Failed: DID NOT RAISE LoxoneArgumentError
```

and reverting `protocol/commands.py` fails 8 parameters of the `getjwt` test
(`[1.5]`, `[True]`, `[False]`, `[-1]`, `[None]`, both infinities, `nan` —
DID-NOT-RAISE).

### 8 — one numeric validation path (`bee3eb2`)

The refusal is written once, in `_shared._command_number`, and reached from
`number_argument`, from `format_wire_number`, and from the two family
formatters that used to check for themselves:
`climate.format_temperature` and shading's `_decimal`,
`_open_percent_argument` and `_tilt_argument`. The accepted wire spellings
are unchanged (the literal assertions such as `manualLamelle/70.005`,
`manualPosition/100` and `format_temperature(21.500000000000004) == "21.5"`
still pass untouched); what changed is the refusal text, which is now the
layer's for every family, and the fact that a magnitude beyond the float
range refuses instead of raising `OverflowError`.

The earlier claim in this report ("the audio lane's private number formatter
is gone in favour of the one shared wire-number spelling") and in
`CHANGELOG.md` ("through one shared check") described one of two gates and a
set of paths that still checked themselves. Both texts now say what the code
does: two gates (continuous scale, whole number), and every family formatter
validating through them.

*Correction in P.11e (review P.11b item 5):* "every family formatter" was
still wider than the code. Not every number-taking command path goes through
the two gates, and the P.11e decision is to **describe** these rather than
consolidate them in a fix round that may only fix the review's items:
the enumeration slots (`as_whole_number`: mode, service-mode, temperature and
profile ids, the AC mode/fan/airflow slots), the ventilation speed and
`_intensity` (`as_number` plus a local clamp, rounding a fraction),
`volume_step_command` (ignores its mask by design) and
`accepts_absolute_volume` (media's lenient `_whole_number` fallback, a
device-metadata reader). `CHANGELOG.md` now lists the builders behind each
gate and names these exceptions.

Tests: `test_shading.py::test_a_position_argument_refuses_through_the_shared_gate`
(5 parameters) and
`test_climate.py::test_the_temperature_formatter_validates_through_the_shared_gate`
(6 parameters), which assert the layer's own message per value.

Non-vacuous: reverting `controls/shading.py` fails all five shading
parameters —

```
FAILED ...test_a_position_argument_refuses_through_the_shared_gate[nan-nan is not a finite number] - AssertionError: assert 'open percent...een 0 and 100' == 'nan is not a finite number'
```

and reverting `controls/climate.py` fails all six climate parameters
(`temperature is not an accepted value: …` vs the shared text).

### 9 — `IntercomV2.answers` takes the `StateValue` the session delivers (`2c3f6b1`)

A subscriber callback receives a `StateValue`; passing it to `answers`
returned `()` while `answers(state.value)` decoded. `answers` now reads the
value off a delivered `StateValue`, so `subscribe(answers_state_uuid,
intercom.answers)` works, and the docstring says so. LC-A.10-6 gained the
passive observation that settles which payload shape a real project sends
(shape reported, never content).

Test: `test_intercom.py::test_v2_answers_take_the_state_value_the_session_delivers`.
Non-vacuous: reverting `controls/intercom.py` fails it —
`AssertionError: assert () == ('Welcome', 'Come back later')`.

### 10 — LC-A.9-9 stays open (`2c3f6b1`)

`CHANGELOG.md`, the `TextInput.text_input_command` docstring,
`tests/controls/test_inputs.py::test_clearing_a_text_input_sends_the_empty_segment`
and `LIVE-CHECKS.md` LC-A.9-9 all said or implied that firmware clears the
input. None of them can: the library builds the segment and the fake echoes
it. All four now say that what is demonstrated is the construction and the
fake read-back, and LC-A.9-9's pass line is a **confirmed empty `text`
value** — an absent state or an undecodable push is inconclusive, and the
result line stays `open`.

No code changed for this item, so no test fails without it; the tests that
cover the construction are `tests/test_contract.py::test_an_empty_action_is_a_sendable_segment`,
`tests/controls/test_inputs.py::test_clearing_a_text_input_sends_the_empty_segment`
and the transport echo test above.

### Gates at the head of this round

Run in this worktree, output pasted as printed:

```
$ uv run --frozen pytest -q -p no:cacheprovider
3892 passed in 488.73s (0:08:08)

$ uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 62 modules are above 95.00 %.

$ uv run --frozen mypy
Success: no issues found in 182 source files

$ uv run --frozen ruff check
All checks passed!

$ uv run --frozen ruff format --check
183 files already formatted

$ uv run --frozen prek run --all-files
check yaml.....Passed
check json.....Passed
check toml.....Passed
check for broken symlinks.....Passed
check for added large files.....Passed
detect private key.....Passed
fix end of files.....Passed
trim trailing whitespace.....Passed
ruff check.....Passed
ruff format.....Passed
Detect hardcoded secrets.....Passed
mypy --strict.....Passed
protected files (owner-only list, licence, policy, released CHANGELOG).....Passed
guard parity (scripts/guard/* against PARITY.sha256).....Passed
agent files in sync with AGENTS.md.....Passed
agent files meta test.....Passed
provenance gate (report-only until WP-R R.3).....Passed
pytest (fast subset, no network).....Passed

$ PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
provenance gate: summary
  scan similarity: ran, flagged 0
  scan citations: ran, flagged 18
provenance gate: findings above are expected until WP-R R.3 is merged.
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
```

The 18 citation hits are the same four files the review listed
(`tests/meta/test_guard_budget.py`, `tests/r3/r3_support.py`,
`tests/r3/test_guard_patch17.py`,
`tests/r3/test_guard_patch21_false_positives.py`) — none is in this diff.
`pytest` and `check_coverage` were run before the last (docs) commit; the
fast pytest subset re-ran inside `prek` at the final head.

### Spec documents changed

`docs/spec/controls/README.md` §Arguments out of range now states the
duration rule and replaces the two-family exception; §PresenceDetector
(access-security), §Commands (daytimer) and §Range classes (audio, climate)
name their classes. Each is a behaviour decision the review asked for, so
each is written where the next reader looks rather than only in code —
tagged `[P]` (this library's decision, recorded for the owner) where no
document states one.

### Not done here

* Review item 11 (the fixed `await asyncio.sleep(0.05)` in the discovery
  cancellation test, and the sender-predicate/close split) is **not** in
  the brief's list 1-10 and is not touched. It stays open.
* `favourite_command(0)`: refused, per the brief. One constant reverses it
  if the owner reads "positive" as "non-negative".
* No pushes, tags, PRs or issue comments; no protected path edited;
  `git status` clean at the head of this round.

## P.11f — owner ruling after the third review

The review of P.11e (`P.0/reports/P.11e-review.md`, FIX FIRST) found three edge
cases. Owner ruling 2026-12-07: the orchestrator fixes all three, then P.11 merges.

| Item | Fix | Test (fails on `e9f40de`, passes after) |
| --- | --- | --- |
| 1 a preset interval given as text `"1e-400"` read as 0 (and `"90.000000000000001"` as 90) | `_preset_interval` reads an int as it stands, a float only when finite and whole, numeric text exactly through `Decimal`; whole text such as `"90"` still reads | `test_a_parsed_preset_never_turns_an_unreadable_interval_into_zero["1e-400"]`, `["90.000000000000001"]` (and `["90.5"]` as text) |
| 2 an integer longer than the interpreter's integer-string limit raised a bare `ValueError` | the last gate refuses it with `argument_out_of_range`; the CHANGELOG and docstring scope the integer guarantee to that limit | `test_an_integer_past_the_string_limit_is_refused_not_a_bare_value_error` |
| 3 the zero-duration route described as the documented stop action | CHANGELOG, `parse` and `command_preset` docstrings and the test docstring call `setTimer/0/…` a zero-duration action the library builds; the stop claim stays with the documented short `setTimer/0` | — |

## P.11g — favourite id 0 (owner decision 2026-12-07)

The merge gate against the integration failed one test,
`tests/platforms/test_media_player.py::test_playing_a_favourite_sends_its_number`:
the integration's §5 sends `playZoneFav/0`, and P.11b had made the library refuse
0 under a positive-integer floor marked [P]. The protocol leaves the starting id
unspecified, so the owner decided that no id that could exist is refused: the
floor is 0, a negative id still refuses. Code, test, `docs/spec/controls/audio.md`,
`README.md` and the CHANGELOG say so; the earlier "positive whole number"
sections of this report are superseded on that point.
