# WP-B.27: HA → Loxone value picker (value links)

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.27-value-picker` off `main` |
| Depends on | WP-B.4 (`subentry_flow.py` extension point), WP-B.5 (command path), WP-A.9 (typed Slider, Switch, Pushbutton, TextInput, UpDownAnalog controls with command builders) |
| Runs in parallel with | WP-B.26, WP-B.28, platform WPs (this WP owns `subentry_flow.py`, `value_links.py`, `strings/*/value_links.json`) |
| Size | M (≈ 2 days) |
| Owner | **D17** storage (if unanswered: one config subentry per link) |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-B.27 -b wp/B.27-value-picker main
cd ~/github/wt/ha-loxone-miniserver-B.27
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, `.agents/skills/loxone-protocol/SKILL.md`;
in the fork (`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/00-rework-proposal.md` §5.1 item 7 and §5.3 (never rewrite
the Miniserver program); `docs/rework/research/05-community-and-competitors.md`
§5.2 (differentiator 3) and the "HA to Loxone data flow" row (issues #125,
#202, #231, discussions #349, #374, #458); `docs/rework/research/04-loxone-protocol-and-features.md`
§2.8 (Code 200 proves nothing), §3.7 (Slider, Switch, Pushbutton,
UpDownAnalog), §6.1 (smartmacherei UDP push, as a user need);
`docs/rework/research/02-ha-best-practices.md` §2.5 (subentries).
Structure File v17 (`~/Library/Caches/pyloxone/StructureFile-v17.txt`):
the "Covered Config Items" of `Pushbutton` (~line 4756: "Virtual Input
(Pushbutton)"), `Slider` (~5193: "Virtual Input (Slider)"), `Switch`
(~5701: "Virtual Input (Switch)"), `TextInput` (~5758: "Virtual text
input"), `UpDownLeftRight digital`/`analog` (~5822).

## Goal

Users want Home Assistant values (a temperature from a Zigbee sensor, an
electricity price, presence from a phone) in their Loxone program. Today
they write automations that call `loxone.event_websocket_command`, or
install a tool that rewrites the Miniserver program (smartmacherei). This
WP adds a supported, UI-only path that uses the documented websocket API
and never changes the customer's program:

1. A config **subentry** type `value_link` under a Miniserver entry: pick a
   source HA entity (`EntitySelector`, optional attribute), a target
   Loxone **virtual input** control from the structure (only controls whose
   type is one a virtual input visualises as: `Slider`, `Switch`,
   `Pushbutton`, `TextInput`, `UpDownAnalog`; filtered to writable ones:
   not read-only by `restrictions`, not locked), and a transform:
   numeric (scale, offset, clamp to the control's min/max, rounding to its
   step), boolean (on/off mapping, `on`/`off`/`pulse` per type), or text
   (template-free; truncation to `maxLength`).
2. A listener per link sends on state change through the B.5 command path,
   with a **minimum interval** (default 5 s, configurable) and
   **send-on-change only** (no resend of an equal value), plus an initial
   send when the link is created and after each reconnect.
3. Each send is read back (the target's state must reflect the value
   within the timeout); a link whose sends are not confirmed three times in
   a row gets a repair issue `value_link_unconfirmed` (it might point at a
   control the program never uses, or the Miniserver rejects it silently).
4. `unknown`/`unavailable` source states are never sent (configurable
   "send a fallback value" is out of scope).
5. Each link has a diagnostic sensor (disabled by default): last sent
   value and time, last confirmation result.

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/__init__.py:245-351`: the
  `event_websocket_command` routing (`uuid` xor `device`), which users use
  today for this purpose; `docs` recipes in the fork `README.md:451-556`
  (look for the virtual input examples) as the user story.
- `custom_components/loxone/number.py:46-234` (`LoxoneNumber`,
  `LoxoneValueSelector`): min/max/step handling; `text.py:25`
  `text_input_command` (the encoding rule, F#31).

### Code from earlier WPs

B.4 `subentry_flow.py` (`async_get_supported_subentry_types` returns
`{}`); B.5 `commands.async_send(…, verify=True)`, `CommandResult.verified`;
A.9 control classes and their command builders (`SliderControl.set(value)`,
`SwitchControl.on()/off()`, `PushbuttonControl.pulse()`,
`TextInputControl.set(text)`, `UpDownAnalogControl.set(value)`; use the
names A.9 actually exported); A.8 restrictions/lock flags; B.3 runtime and
reconnect events.

## Deliverables

- `subentry_flow.py`: `ValueLinkSubentryFlow(ConfigSubentryFlow)` with
  steps `user` (source entity), `target` (control picker grouped by room;
  a `SelectSelector` of eligible controls), `transform` (fields depend on
  the target type, using `visible=` conditions where helpful, 2026.11),
  and `reconfigure`; `async_get_supported_subentry_types` returns
  `{"value_link": ValueLinkSubentryFlow}`.
- `value_links.py`: `ValueLink` dataclass from subentry data,
  `transform_value(link, state) -> str | None` (pure; one function per
  kind), `async_setup_value_links(hass, entry)` (called from `entry.py`
  after the session starts: add one line through the existing post-start
  hook in `entry.py`, or ask B.3's hook if one exists; document the edit),
  `async_track_state_change_event` listeners with owned unsubscribes,
  rate limiting, reconnect resend, the unconfirmed counter and issue.
- `sensor.py`: one import line for `value_links.SCHEMAS` (diagnostic
  sensor per link) like `energy`/`health`; B.11 owns `sensor.py`.
- `strings/en/value_links.json` (config_subentries texts, issue, sensor
  name), `icons/value_links.json`.
- `docs/decisions/B.27-value-links.md`: subentries vs options (D17), why
  only virtual-input visualised types, why no program rewrite.
- `tests/value_links/`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| A virtual input is visualised as Pushbutton (type 71), Slider, Switch, TextInput or UpDownLeftRight | [D] | Structure File v17 "Covered Config Items" | target filter `is_value_link_target(control)` | – |
| Slider/UpDownAnalog command is the value itself; Switch `on`/`off`; Pushbutton `pulse`; TextInput the text | [D] | R4 §3.7; Structure File | A.9 builders | `LC-B.27-1`: owner links an HA number helper to a virtual input Slider (if the house has none, a volunteer), sets 3 values, reads the Loxone value back in the app |
| A reply `Code 200` does not prove the value arrived | [O] | R4 §2.8 | read-back via `verify=True` | – |
| Rounding to the control's `step` and clamping to min/max is what the Loxone UI does | [I] | R4 §3.7 | `transform_numeric()` | covered by `LC-B.27-1` (send 21.37 to a step-0.5 slider) |
| Text needs encoding only for `%`, `/`, `?`, `#` | [I] F#31 | fork `text.py:25` | A.9 `text_input_command` | F#31 |

## Tests (real `hass`, fake Miniserver; real subentry flow through `hass.config_entries.subentries`)

- Create a link from an `input_number` helper to the fixture `Slider`:
  setting the helper sends the value (assert `sent_commands()`), equal
  value → no send, fast changes → rate limited (freezegun), clamping and
  step rounding, `unknown` source → nothing sent.
- Switch target from an `input_boolean`; Pushbutton target sends `pulse`
  on `on`; TextInput target truncates and encodes.
- Reconnect (`drop_connection()` then reconnect) → one resend.
- Fake server never echoes the value → after three sends the
  `value_link_unconfirmed` issue exists; an echo clears it.
- Read-only (restrictions 1) and locked controls are not offered as
  targets.
- Subentry reconfigure and removal (listener unsubscribed: further source
  changes send nothing).
- **Non-vacuity proof:** remove the equal-value check; remove clamping;
  send `unknown`; drop the restriction filter. Each must fail a named test;
  record in commit bodies.

## Documentation

- `CHANGELOG.md` `## Unreleased`: "Send Home Assistant values to Loxone
  virtual inputs without changing the Loxone program" in prose voice.
- `docs/integration.md`: a "Sending values to Loxone" section with a
  UI-first example (C.9 polishes).
- `LIVE-CHECKS.md`: `LC-B.27-1`.

## Out of scope

Writing to non-virtual-input controls, templates as transforms, UDP push,
any FTP or program change (proposal §5.3), bulk import of links.

## Rules

- Do not push, tag, publish or open anything on GitHub; never contact the
  Miniserver or the owner's Home Assistant; never use `mcp__loxone__*`.
- All writes go through `commands.async_send`; no direct library calls.
- Small commits (`feat(value_links): …`), no `Signed-off-by`, each ending
  with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```

## Verification

```
uv sync --locked
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/build_strings.py --check
uv run python scripts/check_coverage.py --report     # subentry_flow.py must be 100 %
L=~/github/aioloxone/src
D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q          # HA 2026.11.0b0
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q            # HA 2026.9.1, only if D2 floor <= 2026.9
PYTHONPATH=$L:. /Users/alexandergeeraerts/github/PyLoxone/.venv/bin/python -m pytest -q   # HA 2026.8.1, only if D2 floor <= 2026.8
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest   # if Docker runs
```

## Report

README §4.8, plus: the D17 answer used, the subentry API calls used (they
are recent; name the HA version that introduced each), and the eligible
target types found in the fixture.
