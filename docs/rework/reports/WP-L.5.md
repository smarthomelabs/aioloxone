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

### m20 — structure: typed rejection of deep nesting and non-text control keys

`_load_document` caught `json.JSONDecodeError` but nothing else: a 1 000
000-deep document escaped as `RecursionError` (crashing consumers) and an
`int` key in `controls` escaped as `AttributeError: 'int' object has no
attribute 'partition'`. Both are now
`LoxoneUnsupportedError("structure file", …)` (consumers already branch on
`LoxoneError`; the session's document-rejection path is unchanged).
Committed: `structure: reject deep nesting and non-text control keys`.

- Tests: `tests/structure/test_parse.py::test_a_document_nested_too_deeply_is_refused_as_a_typed_error`,
  `test_a_non_text_control_key_is_refused_as_a_typed_error` (1 000 000-deep
  nesting needed to overflow on Python 3.14.8 — 100 000 parses fine).
- Non-vacuity (observed): `RecursionError: Stack overflow (used 16352 kB)`
  and `AttributeError: 'int' object has no attribute 'partition'`.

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

### m23 — lighting: scene index keys are canonical whole numbers

`_scene_lists` keyed its name mapping by the raw JSON key, so `"1.0"` and
`" 1"` produced duplicate scene entries. Keys go through `whole_number` and
the first spelling wins. Committed: `lighting: normalise scene keys to whole
numbers`.

- Test: `test_lighting.py::test_scene_keys_are_normalised_to_whole_numbers`.
- Non-vacuity (observed): the duplicate-key assertion failed before the fix.

### m24 — structure: the renderer's literal steps see the template, not the value

`render_value` collapsed `%%`→`%` and expanded a bare `°` over the
**finished** string, so (a) a value carrying `100%%` or `10°` was rewritten,
(b) `printf('%%d %d', 5)` lost its slot (the `%%d` escape text matched the
`%d` slot), and the `°` decision was decided by the value's tail. The format
is now scanned left to right: `%%` is literal and never hosts the slot, slot
occurrences become a NUL sentinel, the `°` rule runs on that skeleton, the
value is inserted last. Vectors CR-34…CR-37 added to
`docs/spec/vectors/cfmt-render.json` (derived with
`LC_ALL=C /usr/bin/printf '%%d %d' 5` → `%d 5`, re-verified).
Committed: `structure: keep escapes and degree signs out of rendered values`.

- Non-vacuity (observed): the four new vector cases failed before the rewrite
  (`%%d %d` rendered `%d 5` as `%<value>`, `100%%` collapsed, `10°` expanded).

### m26 — controls: `motion()` answers UNKNOWN when no reading arrived

`Jalousie.motion`, `Gate.motion` and `Window.motion` returned STOPPED when
the travel states were missing or unreadable — a verdict the reading never
carried. The shading spec's own rule is `direction` 0 = idle, **missing =
unknown** (§Improvements §5.1; WindowMonitor: "unreadable decodes to
unknown, never a guessed position"), so no new LIVE-CHECKS entry is needed.
New member `MotionDirection.UNKNOWN` (additive; no consumer in `src/`
switched on STOPPED). For Jalousie: UNKNOWN only when **neither** flag is
readable; one readable false flag stays STOPPED. Committed:
`controls: answer unknown when no travel reading arrived`.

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
the listen, the stream is pointed at devnull so the interpreter's shutdown
flush cannot fail the exit, and the normal `finally` still sends killtoken;
exit 0. `docs/cli.md` port row updated. Committed:
`cli: dial 443 under --tls and stop when the output pipe closes`.

- Tests: `test_the_tls_flags_choose_the_scheme_and_the_ssl_argument`
  (extended), `test_raw_exits_when_the_output_pipe_is_closed` (new; the
  last command the fake sees is killtoken).
- Non-vacuity (observed): `https://192.0.2.10:80` was dialed; the pipe test
  died with `TimeoutError` after 15 s.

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
