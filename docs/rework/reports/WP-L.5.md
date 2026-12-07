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

(The list above runs oldest first; the review's nit about the label is
corrected here.)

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
provenance gate (mode: report)
  targets: src tests
  reference-current upstream/master does not resolve locally: skipping it
  skipping reference reference=/Users/alexandergeeraerts/github/wt/opencode-worker/home/github/PyLoxone@d266d8e:custom_components/loxone: repository or revision not readable here

-- scan similarity --
provenance similarity scan  (window 8, exact k=20, shape k=30)
  reference history@HEAD:legacy at a21a2c883ded
  corpus: 11 file(s), 3594 fingerprint(s) (fingerprint sets live in the user cache dir, never in the repository)

173 file(s) scanned, 0 over threshold (exact > 0.00 %, shape > 1.00 %).
not scannable (too short): 6 - src/aioloxone/__main__.py, src/aioloxone/cli/__main__.py, src/aioloxone/protocol/__init__.py, tests/cli/__init__.py, tests/testing/__init__.py, tests/transport/__init__.py

-- scan citations --
citations: 18 hit(s) in 4 file(s) under src, tests
tests/meta/test_guard_budget.py:335: term hit on 'pyloxone'  |  'rg -n "PyLoxone" src/aioloxone/protocol',  # the lane's own audit (G-16)
tests/r3/r3_support.py:1115: term hit on 'pyloxone'  |  The default corpus location is ``$HOME/github/PyLoxone`` at the pinned
tests/r3/r3_support.py:1122: term hit on 'pyloxone'  |  repo = root / "home" / "github" / "PyLoxone"
tests/r3/r3_support.py:1123: term hit on 'custom_components'  |  body = repo / "custom_components" / "loxone"
tests/r3/test_guard_patch17.py:139: term hit on 'pyloxone'  |  for root in ("~/github/PyLoxone", "~/github/wt", "~/.claude.json"):
tests/r3/test_guard_patch21_false_positives.py:13: term hit on 'pyloxone'  |  * ``Grep {"pattern":"PyLoxone","path":"docs/spec"}`` denied while bash ``rg`` of the
tests/r3/test_guard_patch21_false_positives.py:15: term hit on 'pyloxone'  |  * ``cat ~/Library/Caches/pyloxone`` (the documented cache directory, no filename):
tests/r3/test_guard_patch21_false_positives.py:323: term hit on 'pyloxone'  |  word = {"pattern": "PyLoxone", "path": "docs/spec"}
tests/r3/test_guard_patch21_false_positives.py:328: term hit on 'pyloxone'  |  assert tool(after, "Glob", {"pattern": "**/pyloxone_api/**"}, lane)[0]
tests/r3/test_guard_patch21_false_positives.py:329: term hit on 'pyloxone'  |  assert tool(after, "Glob", {"pattern": "**/pyloxone_api/**", "path": "."}, lane)[0]
tests/r3/test_guard_patch21_false_positives.py:340: term hit on 'pyloxone'  |  #: Library/Caches/pyloxone`` is denied while ``cat ~/Library/Caches/pyloxone`` passes.
tests/r3/test_guard_patch21_false_positives.py:349: term hit on 'pyloxone'  |  """A-15 in the finding's own spelling, ``cat ~/Library/Caches/pyloxone``: every platform."""
tests/r3/test_guard_patch21_false_positives.py:351: term hit on 'pyloxone'  |  command = "cat ~/Library/Caches/pyloxone"
tests/r3/test_guard_patch21_false_positives.py:356: term hit on 'pyloxone'  |  assert bash(after, "cat ~/Library/Caches/pyloxone-api/README.md", lane)[0]
tests/r3/test_guard_patch21_false_positives.py:357: term hit on 'pyloxone'  |  assert bash(after, "rg -n pyloxone ~/Library/Caches", lane)[0]
... 3 more hit(s); re-run with --all

provenance gate: summary
  scan similarity: ran (1 of 3 refs), flagged 0
  skipped ref reference-current=/Users/alexandergeeraerts/github/wt/opencode-worker/home/github/PyLoxone@upstream/master:custom_components/loxone: not readable here, nothing from it was judged
  skipped ref reference=/Users/alexandergeeraerts/github/wt/opencode-worker/home/github/PyLoxone@d266d8e:custom_components/loxone: not readable here, nothing from it was judged
  scan citations: ran, flagged 18
provenance gate: findings above are expected until WP-R R.3 is merged.
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.
```

This is the run's own transcript, re-run for this correction at the same
`a21a2c8` the paste claims. What it records, said plainly:

* The gate configured **three** refs: `reference` (the pinned reference
  commit, `d266d8e`), `reference-current` (the reference's current main,
  `upstream/master`), and `history` (this repository at `HEAD:legacy`, which
  the gate configures itself while a `legacy/` directory exists). Two of the
  three — the reference pair — are not readable in this sandbox and the gate
  skipped them itself; nothing from them was judged.
* The similarity scan's "ran (1 of 3 refs)" is therefore the run against
  `history=…@HEAD:legacy` — the pre-rewrite corpus the builder brief
  excludes, not a reference corpus. **The "flagged 0" is not a reference
  verdict**: no permitted reference scan ran in this sandbox, and the
  permitted check here is the citations scan over `src tests` (the 18
  pre-existing R.3-harness term hits below, none in an L.5 file). The `prek`
  all-files provenance hook is no separate permitted check: it invokes the
  same default gate (`.pre-commit-config.yaml`), which selects the same
  excluded history corpus. The L.5b similarity finding should be read as
  unattributed here, not as a clean reference result.

## Fix round L.5c (review `P.0/reports/L.5b-review.md`, items 1-6)

The review's six numbered items, one commit each; every fix's test was run
against the `a21a2c8` source first (the observed failure is quoted per item
below). The review's nit — the commit-list label and the placeholder marker
in the L.5b gate section — rode along with the paste corrections of item 5
(the marker is gone with the real output that replaces it; the label says
"oldest first" now).

- **Item 2 (blocker)** — a scene id past `2**53` keeps its exact integer
  through the command and the active-scene label alike. `command_scene` and
  `command_learn` spelled the id through the general wire-number format,
  which rounds past `2**53`: scene 9007199254740993 (`2**53 + 1`) was sent
  as 9007199254740992 — the neighbour the block's own list also offers. The
  `activeScene` label join read the state value through the same float
  detour, so both ids answered with the same label. An integer argument is
  now spelled as itself in the shared wire formatter (the one wire-text
  writer, so any integer id a family sends — a scene id, an output id — is
  exact past `2**53`; below it, nothing changes), and the scene read — a
  `sceneList` key or an `activeScene` value — parses every spelling through
  `Decimal`, which carries an integer, a whole float and a whole-number text
  exactly. Committed: `lighting: spell and read scene ids exactly past
  2**53`. Test:
  `tests/controls/test_lighting.py::test_a_scene_id_past_2_53_stays_exact_through_the_command_and_the_label`.
  Non-vacuity (observed on the `a21a2c8` source):
  `assert '9007199254740992' == '9007199254740993'` failed — the command
  returned the neighbour and the label join answered both ids with `Low`.
- **Item 4 (major)** — a `sceneList` key whose whole-number spelling would
  explode past the interpreter's own integer-string limit is skipped, and
  its valid neighbour survives it. `"1e5000"` is exactly integral to
  `Decimal`, but the integer it names cannot be spelled inside the
  interpreter's integer-string limit (`sys.get_int_max_str_digits`, 4300
  digits on CPython's default): reading the list raised that `ValueError`
  and lost scene 1 with it. The expansion is now bounded **before** the
  conversion, so the oversized key names no scene and scene 1 keeps its
  label, on the read side and in the command check alike. Committed:
  `lighting: skip a scene key whose spelling explodes`. Test:
  `tests/controls/test_lighting.py::test_an_oversized_scene_key_is_skipped_and_its_neighbour_kept`.
  Non-vacuity (observed on the `a21a2c8` source): `ValueError: Exceeds the
  limit (4300 digits) for integer string conversion` raised out of both
  `scene_options()` and `command_scene(1)`.
- **Item 1 (blocker)** — `run(out=sys.stdout)` never rewrites the caller's
  stream, and the console entry point is the only stdout rewriter.
  `redirect_stdout` makes the caller's writer *be* `sys.stdout`; the old
  `out is sys.stdout` check read that caller-owned stream as the console's
  own and pointed devnull over its descriptor once the pipe closed (fstat
  went 4528 FIFO → 8630 character device). The silencing moved out of
  `run` — no handler rewrites a stream's descriptor any more — into the
  entry point, which points its own stdout at devnull after the run, when
  the reader is really gone. Committed: `cli: keep the stdout rewrite at
  the console entry point`. Tests:
  `tests/cli/test_cli.py::test_run_with_sys_stdout_keeps_the_descriptor_under_redirect_stdout`
  (the `redirect_stdout` case, the observed `8630` on the pre-fix source)
  and the two entry-point guards
  `test_the_console_entry_point_silences_only_its_dead_own_stdout` /
  `test_the_console_entry_point_leaves_a_descriptor_less_stdout_alone`.
- **Item 3 (major)** — the closed-pipe exit works for any descriptor
  number. The hangup watcher's zero-timeout `select` refused a FIFO
  duplicated to a descriptor above `FD_SETSIZE` outright
  (`ValueError: filedescriptor out of range`) and the quiet run stayed
  listening past the reader's exit; the poll is a `selectors` one now —
  `kqueue`, `epoll` or `poll`, no descriptor cap — and a poll error still
  leaves the detection to the write path. Committed: `cli: watch the
  output pipe on any descriptor number`. Tests:
  `tests/cli/test_cli.py::test_the_hangup_watcher_sees_a_high_descriptor`
  (a FIFO duplicated to fd 1100; no hangup while the reader is open, one
  when it closes) and
  `test_raw_exits_when_the_reader_closes_on_a_high_descriptor` (the full
  run, same fd). Non-vacuity (observed on the `a21a2c8` source): the
  watcher returned with `pipe_closed` unset — `assert False` — and the run
  was still pending at the `TimeoutError` (5 s).
- **Item 6 (minor)** — the pipe test's timer covers it from the start. The
  first line was read outside any timer, so a run that returned before
  emitting left the probe blocked in a read nothing would wake (still
  pending after 1.5 s in the reviewer's probe, terminated by hand). The
  choreography now sits under the caller's single `wait_for`: the first
  line is awaited beside the listener, so an early exit fails the probe at
  once, and the stream is drained until it stays quiet instead of a fixed
  0.3 s sleep. Committed: `tests: run the pipe probe under one timer from
  the first read`. Test:
  `tests/cli/test_cli.py::test_the_pipe_probe_fails_fast_when_the_run_returns_early`
  (an early-returning run fails the probe in well under a second).
  Non-vacuity (observed on the `a21a2c8` choreography): the first read
  stayed pending at 2.0 s and would never have returned.
- **Item 5 (report)** — the L.5b gate evidence above is the run's own
  transcript, re-run for this correction at the same `a21a2c8` the paste
  claims, with the ref set it records (the block above). Committed with
  this section: `docs: paste the L.5b gate evidence as it ran and record
  the L.5c round`.

### L.5c gates (run at the last code commit; the closing docs commit after it touches only this report and the changelog)

```
$ uv run --frozen pytest -q -p no:cacheprovider
3874 passed in 430.66s (0:07:10)

$ uv run --frozen python scripts/check_coverage.py
check_coverage: OK - all 62 modules are above 95.00 %.

$ uv run --frozen mypy
Success: no issues found in 182 source files

$ uv run --frozen ruff check
All checks passed!

$ uv run --frozen ruff format --check
183 files already formatted

$ PROVENANCE_TARGETS="src tests" uv run --frozen --no-sync scripts/provenance/run_gate.sh
provenance gate: summary
  scan similarity: ran (1 of 3 refs), flagged 0
  skipped ref reference-current=…/PyLoxone@upstream/master:custom_components/loxone: not readable here, nothing from it was judged
  skipped ref reference=…/PyLoxone@d266d8e:custom_components/loxone: not readable here, nothing from it was judged
  scan citations: ran, flagged 18
provenance gate: findings above are expected until WP-R R.3 is merged.
provenance gate: report-only, so this run succeeds; R.4 makes it blocking.

$ uv run --frozen prek run --all-files
check yaml...................................................................................Passed
check json...................................................................................Passed
check toml...................................................................................Passed
check for broken symlinks....................................................................Passed
check for added large files..................................................................Passed
detect private key...........................................................Passed
fix end of files.............................................Passed
trim trailing whitespace.....................................Passed
ruff check...................................................Passed
ruff format..................................................Passed
Detect hardcoded secrets.....................................Passed
mypy --strict................................................Passed
protected files (owner-only list, licence, policy, released CHANGELOG).......................Passed
guard parity (scripts/guard/* against PARITY.sha256).........................................Passed
agent files in sync with AGENTS.md...................Passed
agent files meta test................................Passed
provenance gate (report-only until WP-R R.3).........Passed
pytest (fast subset, no network).....................Passed
```

The same ref-set record as the L.5b run above: the similarity scan's
"1 of 3 refs" is the excluded `HEAD:legacy` corpus, not a reference verdict;
the citations hits are the pre-existing R.3-harness term hits, none in an
L.5 file. The layer's whole-number read was left as it is
(`aioloxone._reading.as_whole_number` still rounds a large spelling through
a float) — the review's item 2 is the scene ids' exactness, and a global
exactness change to every family's id read is out of this round's scope.

Commits of this round (oldest first):

```
437b267 lighting: spell and read scene ids exactly past 2**53              (item 2)
a2ae51a lighting: skip a scene key whose spelling explodes                 (item 4)
3920114 cli: keep the stdout rewrite at the console entry point            (item 1)
7f49264 tests: run the pipe probe under one timer from the first read      (item 6)
fd08dd0 cli: watch the output pipe on any descriptor number                (item 3)
```

One ordering note: the `_scene_lists` docstring's sentence about the id
limit landed in the item-2 commit (`437b267`), one commit before the bound
itself (`a2ae51a`) — doc-only ordering, the sentence describes the bound the
next commit adds.

## L.5d — owner ruling after the final review

The final review (`P.0/reports/L.5c-review.md`, FIX FIRST) found six items the
fix rounds introduced. Owner ruling 2026-12-06: the orchestrator fixes items 1–3
and trims the wording of items 4–6, then L.5 merges.

| Item | Fix | Test (fails on `2f51840`, passes after) |
| --- | --- | --- |
| 1 `sys.get_int_max_str_digits() == 0` refused every id | the bound is read at call time; `0` falls back to CPython's default 4300 | `test_an_unlimited_interpreter_keeps_the_scene_list` (fresh interpreter with `PYTHONINTMAXSTRDIGITS=0`) |
| 2 `Decimal(1.0)` raised under a trapped `FloatOperation` | floats go through `Decimal.from_float` | `test_a_float_scene_reads_under_a_trapping_decimal_context` |
| 3 the pipe probes closed the read end twice | one owner (`_ReadEnd`) closes it exactly once | `test_a_read_end_closes_once_and_never_a_reused_number` |
| 4 exactness past `2**53` claimed for every input | CHANGELOG and both docstrings: integer or text input; a value-table state is a binary64 float | — |
| 5 "an integer never goes through a float" | docstring: inside the float range; the `math.isfinite` check is named | — |
| 6 the prek provenance hook listed as a permitted check | removed: it runs the same default gate on the same excluded corpus | — |

Not fixed (backlog L.5e): an integer argument beyond the float range (`1e309`)
still raises `OverflowError` in the finiteness check, on both revisions.
