# WP-L.5 — review minors m16, m17, m20, m22, m23, m24, m26, m29 (library)

Branch `wp/L.5-controls-minors` on `wp/P.11` (start `0969dfe`), worktree
`~/github/wt/L.5/aioloxone`. Brief: `~/github/wt/opencode/L.5-prompt.md`;
findings: `~/github/wt/P.0/reports/aioloxone-review.md` lines 174–192.
One commit per item; each fix's test was run against the unfixed code first
(the observed failure is quoted per item below).

## Per item

### m16 — climate: `temperature_unit` was a private copy of the structure rule

`Climate.temperature_unit` re-derived °C/°F from `MsInfo` + the control's
format with its own `_unit_token`/`_project_unit` helpers instead of calling
`structure_units.temperature_unit(ms_info, lox_format)` (which adds the
German unit words). Committed: `climate: read the temperature unit through
the structure rule`.

- Test: `tests/controls/test_climate.py::test_temperature_unit_is_the_structure_rule_itself`.
- Non-vacuity (observed before the fix): `'%.1f° Fußboden'` decoded to
  `TemperatureUnit.FAHRENHEIT` (assertion `FAHRENHEIT == CELSIUS` failed).

### m17 — lighting: `Dimmer.command_set_position` clamped to an invented 0–100

The streamed position number is in the **block's own units**
(`typed_states`/`min`/`max` describe that scale); the builder clamped to 100,
so a 0–255 Dimmer could never be driven past 100 and a legal `120` was
silently rewritten. Now `number_argument(position)` with no maximum — the
server clamps to its own limits [D §Dimmer 2465-2466]; the percent entry
point keeps its documented 0–100 clamp (`percent_to_position`), and the
`<= 0 → "off"` rule (ctl-lt-009, N7, LC-G.14-1) is unchanged. Committed:
`lighting: bound Dimmer positions by the block's own scale`.

- Test: `test_lighting.py::test_set_position_is_bounded_by_the_block_not_by_an_invented_hundred`;
  the pinned wire test `test_lighting_classes.py` re-pinned to
  `command_set_position(120) == "120"`.
- Non-vacuity (observed): `assert '100' == '120'` failed before the fix.

### m20 — structure: deep nesting is the typed error; a non-text control key is skipped

`_load_document` caught `json.JSONDecodeError` but nothing else: a 1 000
000-deep document escaped as `RecursionError` (crashing consumers) and an
`int` key in `controls` escaped as `AttributeError: 'int' object has no
attribute 'partition'`. Deep nesting is now
`LoxoneUnsupportedError("structure file", …)` (consumers already branch on
`LoxoneError`; the session's document-rejection path is unchanged). The
non-text key is a malformed **entry**, not a fatal parse error: SR-1.4
skips it with a debug log and its text-keyed neighbours parse (L.5b item
5, the orchestrator's ruling — the spec wins; the original commit's typed
rejection is reverted in behaviour). Committed:
`structure: reject deep nesting and non-text control keys`, then
`structure: skip a non-text control key per SR-1.4 instead of refusing`.

- Tests: `tests/structure/test_parse.py::test_nesting_deeper_than_the_parser_holds_is_the_typed_error`,
  `test_a_control_key_that_is_not_text_is_skipped` (1 000 000-deep
  nesting needed to overflow on Python 3.14.8 — 100 000 parses fine).
- Non-vacuity (observed): `RecursionError: Stack overflow (used 16352 kB)`;
  the skip test raises `LoxoneUnsupportedError` on the refusal version.

### m22 — inputs: kind phrases now match whole words

The name/category word tables matched with `in`, so any table word embedded
in a longer word chose the kind. Words are now matched whole, with one
optional trailing `s` (keeps the pinned `"Windows" → WINDOW` and
`"Motion detection"` rows); the tables themselves stay flip data.
`[I — LC-A.9-6]` (the word rule is this library's, unchanged in spirit).
Committed: `inputs: match kind phrases as whole words`.

- Tests: four added table rows in `test_inputs.py` (`"Wetter gut"`,
  `"Gast da"`, `"Outdoor lights"`, category `"Gastring"` → `None`).
- Non-vacuity (observed): all four returned a kind before the whole-word rule.

### m23 — lighting: scene index keys are canonical whole numbers, exactly

`_scene_lists` keyed its name mapping by the raw JSON key, so `"1.0"` and
`" 1"` produced duplicate scene entries. Keys go through `_scene_number`
(Decimal, exact integrality; L.5b item 2) and the first spelling wins; a
near-integer spelling names no scene and can replace no label. Committed:
`lighting: normalise scene keys to whole numbers`, then
`lighting: read sceneList keys with exact integrality`.

- Tests: `test_lighting.py::test_scene_keys_are_normalised_to_whole_numbers`,
  `test_scene_keys_keep_the_valid_label_and_the_integer_identity`.
- Non-vacuity (observed): the duplicate-key assertion failed before the
  fix; on the reviewed base `0a250f9` the reviewer's case returned
  `(('1',), ('Fractional',))` instead of `(('1',), ('Whole',))`.

### m24 — structure: the renderer's literal steps see the template, not the value

`render_value` collapsed `%%`→`%` and expanded a bare `°` over the
**finished** string, so (a) a value carrying `100%%` or `10°` was rewritten,
(b) `printf('%%d %d', 5)` lost its slot (the `%%d` escape text matched the
`%d` slot), and the `°` decision was decided by the value's tail. The format
is now scanned left to right: `%%` is literal and never hosts the slot, slot
occurrences are kept apart from the literal runs as typed pieces (no in-band
marker at all — L.5b item 3: an escaped NUL is legal template text), the `°`
rule runs on each whole literal run, the value is inserted last. Vectors
CR-34…CR-37 added to
`docs/spec/vectors/cfmt-render.json` (derived with
`LC_ALL=C /usr/bin/printf '%%d %d' 5` → `%d 5`, re-verified).
Committed: `structure: keep escapes and degree signs out of rendered values`.

- Non-vacuity (observed): the four new vector cases failed before the
  rewrite — base rendered CR-34 as `'%5 5'`, CR-35 as `'100%'`, CR-36 as
  `'10°C!'` and CR-37 as `'°n'`; the L.5b NUL test rendered
  `'AdataB data'` where `'A\x00B data'` is expected.

### m26 — controls: `motion()` answers UNKNOWN when no reading arrived

`Jalousie.motion`, `Gate.motion` and `Window.motion` returned STOPPED when
the travel states were missing or unreadable — a verdict the reading never
carried. The shading spec's own rule is `direction` 0 = idle, **missing =
unknown** (§Improvements §5.1; WindowMonitor: "unreadable decodes to
unknown, never a guessed position"), so no new LIVE-CHECKS entry is needed.
New member `MotionDirection.UNKNOWN` (additive; no consumer in `src/`
switched on STOPPED). For Jalousie: only two readable false flags are
STOPPED — a false flag beside an unreadable peer is UNKNOWN too, because
the unreadable flag could be true (L.5b item 4; the round's first cut
pinned the one-readable-false guess as tested behaviour, which the review
rejected). Committed:
`controls: answer unknown when no travel reading arrived`, then
`controls: a false travel flag beside an unreadable peer is no direction`.

- Tests: `test_motion_reads_the_two_travel_flags` (extended),
  `test_gate_reads_position_and_direction`, `test_window_direction_table`.
- Non-vacuity (observed): all three failed with
  `AttributeError: type object 'MotionDirection' has no attribute 'UNKNOWN'`.

### m29 — cli: `--tls` dials 443; `raw` stops when its pipe closes

(a) `--port` defaulted to 80 even with `--tls`, so `aioloxone info --tls`
knocked on HTTP 80. The default is now `None`; `_host` picks 443 under
`--tls`, 80 otherwise, an explicit `--port` always wins. (b) In `raw`, a
print into a closed pipe raised `BrokenPipeError` inside the subscriber,
where the session's callback guard swallowed it — the CLI listened forever
and output was unflushed. Lines now print flushed; `BrokenPipeError` ends
the listen, the process's own stdout is pointed at devnull so the
interpreter's shutdown flush cannot fail the exit, and the normal `finally`
still sends killtoken; exit 0. `docs/cli.md` port row updated. Committed:
`cli: dial 443 under --tls and stop when the output pipe closes`, then
`cli: watch the output pipe's hangup, not only the next write` and
`cli: keep a caller's out stream descriptor on the closed-pipe exit`
(L.5b items 1 and 6).

- Tests: `test_the_tls_flags_choose_the_scheme_and_the_ssl_argument`
  (extended), `test_raw_exits_when_the_output_pipe_is_closed`,
  `test_raw_exits_when_the_reader_closes_on_a_quiet_stream` (a real
  `os.pipe`; the reader closes after the first lines and no event follows),
  `test_run_never_rewrites_a_caller_stream_descriptor` (real pipe; the
  write end is the same FIFO after the run).
- Non-vacuity (observed): `https://192.0.2.10:80` was the host argument
  `_host` produced before the fix (the test asserts the parser's choice; it
  dials nothing); the write-failure pipe test died with `TimeoutError`
  after 15 s, and on the reviewed base the reader-closed probe stayed
  pending with no cleanup, while the caller-descriptor probe left a
  character device (`st_mode` 8630) where the FIFO (4528) was.

## Not done (not in this brief; noted only)

- m26's `auto_mode` no-information case (needs a signature change),
  m23's `command_change_mood`/`command_learn` (open protocol questions),
  m29's SIGTERM/killtoken-on-signal — all outside the eight ids listed in
  the L.5 brief.

## Questions

None open. (Provenance citation scan lists 18 pre-existing term hits in
`tests/r3/*` and `tests/meta/test_guard_budget.py` — the gate's own footer
calls them expected until WP-R R.3 merges; none is an L.5 file.)

## Gates (pasted at the final HEAD)

Commits on this branch (oldest last):

```
3aa4c5e climate: read the temperature unit through the structure rule      (m16)
e4402bd lighting: bound Dimmer positions by the block's own scale          (m17)
b446f81 structure: reject deep nesting and non-text control keys           (m20)
eece56a inputs: match kind phrases as whole words                          (m22)
5de4a0f lighting: normalise scene keys to whole numbers                    (m23)
bcb4005 structure: keep escapes and degree signs out of rendered values    (m24)
38b57bf controls: answer unknown when no travel reading arrived            (m26)
573110c cli: dial 443 under --tls and stop when the output pipe closes     (m29)
```

```
$ uv run --frozen pytest -q -p no:cacheprovider
3862 passed in 509.96s (0:08:29)

$ uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 62 modules are above 95.00 %.

$ uv run --frozen mypy
Success: no issues found in 182 source files

$ uv run --frozen ruff check . && uv run --frozen ruff format --check .
All checks passed!
183 files already formatted

$ uv run --frozen prek run --all-files
check yaml...................................................................................Passed
check json...................................................................................Passed
check toml...................................................................................Passed
check for broken symlinks....................................................................Passed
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

$ PROVENANCE_TARGETS="src tests" PROVENANCE_ALLOWLIST=$HOME/github/wt/P.1/prov/allowlist-final.toml \
    uv run --frozen --no-sync scripts/provenance/run_gate.sh
provenance gate: summary
  scan similarity: ran, flagged 0
  scan citations: ran, flagged 18
provenance gate: findings above are expected until WP-R R.3 is merged.
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
```

Similarity flags nothing (allowlist applied); the 18 citation hits are the
pre-existing R.3-harness term hits listed under Questions, none in an L.5
file. Every per-commit `prek` run (both stages) passed without `--no-verify`
or `SKIP`.

## Fix round L.5b (review `P.0/reports/L.5-review.md`, items 1-8)

Take-over: the previous agent was stopped mid-run; its uncommitted work
(items 2-5, the m20 test-ID correction, changelog) was reviewed against the
brief and kept, with two exceptions it had left broken: the units rewrite
split the template into one piece per character, so a `°` never saw the
letter that follows it and CR-20 rendered `21.5 °CC` — the scan now keeps
whole literal runs apart from the formatted value instead; and
`test_units.py` carried a duplicated copy of
`test_a_literal_percent_is_skipped_before_the_first_specifier` — removed.
Non-vacuity below was re-proven in this session by reverting the fix and
running the test against the unfixed code.

- **Item 1 (m29 blocker)** — `raw` watches the output pipe's hangup with a
  zero-timeout `select` (FIFOs only, 0.1 s poll) beside the event wait, so
  a reader that closes after the last line ends the listen without a
  further event. Committed: `cli: watch the output pipe's hangup, not only
  the next write`. Test:
  `test_raw_exits_when_the_reader_closes_on_a_quiet_stream` (real
  `os.pipe`, reader closed, no further event). Non-vacuity: `TimeoutError`
  after 15 s on the pre-fix code.
- **Item 2 (m23)** — scene keys parsed with exact integrality; committed as
  described under m23 above.
- **Item 3 (m24)** — no in-band NUL marker; literal runs and the formatted
  value are typed pieces. Committed: `structure: keep escapes and degree
  signs out of rendered values`. Test:
  `test_a_literal_nul_in_the_template_is_never_the_slot_marker`.
  Non-vacuity: `'AdataB data'` (with conversion) on the pre-fix code;
  `'AB'` without.
- **Item 4 (m26)** — `Jalousie.motion` answers UNKNOWN for a false flag
  beside an unreadable peer; only two false flags are STOPPED. The ruling
  choice is *make motion return no-information per the README* (removing
  the reviewer-flagged assertion would have kept a guess in the code).
  Committed: `controls: a false travel flag beside an unreadable peer is no
  direction`. Test: `test_motion_reads_the_two_travel_flags` (both orders).
  Non-vacuity: `STOPPED is UNKNOWN` failed on the pre-fix code.
- **Item 5 (m20)** — a non-text control key is a malformed entry, skipped
  with a debug log per SR-1.4; deep nesting stays the typed error;
  `_controls` docstring states it. Committed: `structure: skip a non-text
  control key per SR-1.4 instead of refusing`. Test:
  `test_a_control_key_that_is_not_text_is_skipped`. Non-vacuity:
  `LoxoneUnsupportedError` raised on the refusal version.
- **Item 6 (m29)** — closed-pipe cleanup redirects only the process's own
  stdout; a caller's `run(out=…)` stream keeps its descriptor. Committed:
  `cli: keep a caller's out stream descriptor on the closed-pipe exit`.
  Test: `test_run_never_rewrites_a_caller_stream_descriptor`. Non-vacuity:
  write end became a character device (`8630`) instead of the FIFO
  (`4528`).
- **Item 7 (m23)** — docstrings/comments distinguish tolerated inputs from
  observed deliveries. Committed: `docs: spell out which scene-key inputs
  are tolerated, not observed`. Docstring and test-comment wording only —
  no behaviour change, so no regression test attaches.
- **Item 8 (report)** — the m20 test ids, the m24 base outputs, the TLS
  non-vacuity wording and the sections the L.5b changes superseded are
  corrected in place, in this commit.

Incident, for the record: the first commit's prek run was interrupted by a
command timeout while the hooks held prek's unstaged-changes patch; the
round's inherited working-tree changes (the ten files above) were lost
from the tree and restored by applying prek's patch file
(`.../prek/patches/1796579818468-47812.patch`, all 15 hunks) — verified by
re-diff against the take-over state and re-run of every touched test.
No commit was amended, rebased or reset; the restored state is the one
committed above.

### L.5b gates (pasted at the final HEAD)

Commits of this round (oldest last):

```
ead309c cli: watch the output pipe's hangup, not only the next write        (item 1)
92dcd5f cli: keep a caller's out stream descriptor on the closed-pipe exit  (item 6)
bfbdddd structure: keep escapes and degree signs out of rendered values     (item 3)
68a14ad controls: a false travel flag beside an unreadable peer is no direction (item 4)
ed3a25c structure: skip a non-text control key per SR-1.4 instead of refusing (item 5)
92fcc9c lighting: read sceneList keys with exact integrality                (item 2)
424f1aa docs: spell out which scene-key inputs are tolerated, not observed  (item 7)
```

GATE-OUTPUT-PLACEHOLDER

```
$ uv run --frozen pytest -q -p no:cacheprovider
3866 passed in 412.95s (0:06:52)

$ uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 62 modules are above 95.00 %.

$ uv run --frozen mypy
Success: no issues found in 182 source files

$ uv run --frozen ruff check && uv run --frozen ruff format --check
All checks passed!
183 files already formatted

$ uv run --frozen prek run --all-files
check yaml...........................................Passed
check json...........................................Passed
check toml...........................................Passed
check for broken symlinks............................Passed
check for added large files..........................Passed
detect private key...................................Passed
fix end of files.....................................Passed
trim trailing whitespace.............................Passed
ruff check...........................................Passed
ruff format..........................................Passed
Detect hardcoded secrets.............................Passed
mypy --strict........................................Passed
protected files (owner-only list, licence, policy, released CHANGELOG)Passed
guard parity (scripts/guard/* against PARITY.sha256).Passed
agent files in sync with AGENTS.md...................Passed
agent files meta test................................Passed
provenance gate (report-only until WP-R R.3).........Passed
pytest (fast subset, no network).....................Passed

$ PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
provenance gate: summary
  scan similarity: ran (1 of 3 refs), flagged 0
  skipped ref reference-current=…/PyLoxone@upstream/master:custom_components/loxone: not readable here, nothing from it was judged
  skipped ref reference=…/PyLoxone@d266d8e:custom_components/loxone: not readable here, nothing from it was judged
  scan citations: ran, flagged 18
provenance gate: findings above are expected until WP-R R.3 is merged.
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
```

The reference scans were skipped by the gate itself (the reference
checkouts are not readable in this sandbox — they were not opened). The 18
citation hits are the pre-existing R.3-harness term hits listed under
Questions, none in an L.5 file. Every per-commit `prek` run passed without
`--no-verify` or `SKIP`.
