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
  check (was `tts/hi/nan` / `tts/hi/250` verbatim), `favourite_command(True)`
  refuses, and the family's private `_decimal` formatter is deleted in
  favour of the one `format_wire_number` (audio lane keeps one number
  helper). Non-vacuous: reverting fails
  `tests/controls/test_media.py::test_tts_volume_is_clamped_and_validated`
  and `test_favourite_refuses_a_boolean` (2 failed pre-fix, observed).
* `4b6cc0e` — security: `_clamped_span` is `format_wire_number(number_argument(seconds, minimum=0))`,
  so `time/…`,`presence/…`,`deactivate/…` floor at 0, keep a fraction and
  refuse nan/inf/bool (was `max(seconds, 0)` → `presence/nan`, `time/True`).
  Non-vacuous: reverting fails
  `tests/controls/test_security.py::test_presence_spans_refuse_a_value_that_is_not_a_number`
  (4 params DID-NOT-RAISE pre-fix, observed).
* `eb62417` — climate, five silent-retyping sites:
  `override_command` refuses a supplied `until` that is not a whole epoch
  second (was: slot silently dropped); `ventilation_timer_command` interval
  (was: 90.5/nan/True → `setTimer/0`, the **stop** form), `IRoomController.command_start_timer`
  seconds, `AcControl.command_set_override` duration (nan → the stop form)
  and `command_start_pause` all run through `number_argument` with their
  documented floors; durations are continuous so a fraction survives
  (`startpause/30.5`), annotations widened `int → float` (see patch 50).
  `step_temperature_command(0)` now **raises** `argument_out_of_range`
  instead of returning `""`: with the empty action sendable (L-M12) `""`
  cannot double as a no-command marker; `ctl-cl-016`'s `null` is enforced as
  this refusal (`_step_case` rewritten), and `docs/spec/controls/climate.md`
  §commands + the vector's source line were updated in the same commit
  (docs/spec is not protected; the change matches the review-M12 ruling).
  Non-vacuous: reverting fails
  `tests/controls/test_climate.py::test_time_arguments_are_never_silently_retyped`
  (4 params), `test_fractional_durations_keep_their_fraction`,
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

* `docs/provenance/proposed-patches/50-p11-intercom-answers-and-duration-types.patch`
  — regenerates the three stale interface-snapshot lines/regions: intercom
  `answers` staticmethod + `answers_state_uuid`, climate `float` duration
  annotations (`ventilation_timer_command`, `command_start_timer`,
  `command_set_override`, `command_start_pause`, `command_timer`), security
  presence-duration annotations.
  sha256 `4e62ed969664bd844f6b0d3fe9c8f7676e84177278a3ec728f2cb5a0c54347ee`.
  Base: verified with `git apply --check` on `33f9edf` (its own commit's
  tree) and on the final head of this branch. Apply order: any time after
  this branch merges (it only touches `docs/provenance/interface/**`).
  Note: `git apply --check` proven; the file was committed through
  `trim-trailing-lines` (whitespace-only context lines), re-checked after.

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
