# WP-B.5: Control registry, generic entity, command path, parity scaffold

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.5-registry-and-entity` off `main` |
| Depends on | WP-B.3 (merged); WP-A.8 (structure model, locks, restrictions); A.9–A.12 not required (no platform is implemented here) |
| Runs in parallel with | WP-B.4 (file-disjoint: this WP never touches the flow modules or `strings/*/config.json`/`options.json`) |
| Size | M (≈ 2 days) |
| Owner | **D13** device model (if unanswered: one device per control with `via_device_id`, fork parity), **D16** unique ids (if unanswered: verbatim fork formats) |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-B.5 -b wp/B.5-registry-and-entity main
cd ~/github/wt/ha-loxone-miniserver-B.5
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, `.agents/skills/loxone-protocol/SKILL.md`;
in the fork (`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/00-rework-proposal.md` §3 (design rules 1–6);
`docs/rework/research/01-current-state-audit.md` §1.3, §2.2, §2.3, §4.2–§4.4,
§6.2; `docs/rework/research/02-ha-best-practices.md` §2.2–§2.4, §2.6, §2.7;
`docs/rework/research/08-domain-switch-workplan.md` §3 (unique-id decision
and its two guards); `docs/rework/research/04-loxone-protocol-and-features.md`
§2.8 (Code 200 proves nothing), §2.9 (restrictions, jLocked).

## Goal

The one place where Loxone controls become Home Assistant entities, so
that every platform WP is "data plus a thin entity class":

1. **Registry** (`registry.py`): a declarative table of `ControlSchema`
   entries (Z-Wave JS / Matter discovery-schema pattern, R2 §2.3) mapping
   a Loxone control type (plus optional predicate on details/states) to
   one or more `(platform, EntityDescription, entity class)`. Each
   platform module owns its schemas; the registry collects them.
2. **Generic entity** (`entity.py`): `LoxoneEntity` subscribes to the
   state uuids its description declares through the library's per-uuid
   callbacks, writes state only when a value changed, is unavailable while
   the connection is down or the control has left the structure, shows
   `unknown` until the Miniserver has sent a value (design rule 3), and
   implements `async_entity_id_changed` (2026.11 in-place id change).
3. **Command path** (`commands.py`): one decorator/helper through which
   every write goes: awaits the library's `CommandResult`, maps
   `aioloxone` errors to translated `HomeAssistantError` /
   `ServiceValidationError`, refuses locked or read-only controls with a
   translated error, and handles read-back verification (`verified` False
   → debug log and a hook B.29 can turn into a repair). No fire-and-forget
   (R7 `action-exceptions`, fork `__init__.py:1493`).
4. **Unique ids** (`unique_ids.py`): one function per fork format,
   byte-for-byte (R1 §4.3, R8 §3); **no serial prefix** (D16).
5. **Devices** (`devices.py`): one device per control
   `(DOMAIN, uuidAction)`, `via_device_id` to the hub, `suggested_area`
   from the Loxone room, model = Loxone type; window-monitor contacts get
   their own device; the fork's name-stripping rule.
6. **Platform stubs** for every platform (README §2), each with
   `PARALLEL_UPDATES` and an empty `SCHEMAS` tuple, and generic platform
   setup that instantiates entities from the registry.
7. **Parity scaffold**: the fork's 110-entity snapshot as the oracle,
   with per-platform pending lists that only shrink.

## Inputs

### Port from (fork at `d266d8e`; port behaviour, not structure)

- `custom_components/loxone/__init__.py`: `LoxoneEntity` `:1250-1587` —
  `name` with the device-name stripping `:1277-1294`; subscriptions
  `async_added_to_hass` `:1334-1380`; flag states `:1382-1390`; lock state
  `:1391-1408`; `_state_uuids` `:1428`; `_send` `:1456-1509` (locked
  refusal `:1468`, executor hop, fire-and-forget to replace); `available`
  `:1539-1550`; `async_write_ha_state` `:1552`. Stale cleanup
  `_async_remove_stale_entries` `:1173-1215` (B.25 ports it; note the
  `leading_loxone_id` rule).
- `custom_components/loxone/helpers.py`: `device_info_for` `:195-250`,
  `get_or_create_device` `:267` (the variant without `via_device`; do not
  port), `parse_control_lock` `:591` (now in `aioloxone`, A.8),
  `leading_loxone_id` `:59`.
- `custom_components/loxone/const.py:180-196` `DEVICE_TYPE_*` strings
  (user-visible as `device_type`; decide below).
- Unique-id formats (R1 §4.3 table; verify each in the fork code before
  writing the function): `<uuidAction>`; sub-control uuid (`…/AI1`,
  `<alarm>/sensors`); `<state uuid>`; `<uuid>/answer|/bell|/mute|/up|/down|/scene|/sun-auto`;
  `<uuid>-code_date|-history_date|-device_state` (`sensor.py` NFC
  classes `:713-923`); `<contact uuid>-window|-lock|-state`
  (`window_monitor.py:326-420`); `<uuid>_override` (`switch.py:340`
  area, `LoxoneRoomControllerOverride` `:323`); `<lcv2 uuid>-<moodId>`
  (`scene.py:144` area); `<serial>-loxone_keep_alive_sensor_uuid`,
  `-loxone_software_version_uuid`, `-loxone_traffic_inbound`,
  `-loxone_traffic_outbound` (`sensor.py` `:1227-1385`).
- `tests/snapshots/entity_names.json` (110 records; per domain: sensor 53,
  light 18, binary_sensor 8, button 7, switch 5, cover 4, climate 3,
  alarm_control_panel 2, event 2, fan 2, number 2, select 2,
  media_player 1, text 1) and `tests/test_entity_name_snapshot.py`
  (how it was produced).
- Fork tests to mine: `tests/test_loxone_entity.py`,
  `tests/test_entity_naming.py`, `tests/test_devices.py`,
  `tests/test_control_lock.py`, `tests/test_entity_id_change.py`,
  `tests/test_send_thread_safety.py`.

### Code from earlier WPs

B.3 `runtime.py` (`LoxoneRuntime`, `add_entities`), `devices.py`
(`hub_device_info`), harness (`feed`, `sent_commands`, `loxapp3_with`).
A.8 `aioloxone.structure` (`Control`, `restrictions` read-only bit,
`jLocked` parse, rooms, categories), A.2 `StateValue(value, ts,
confirmed)`, `Command`, `CommandResult`, errors (`LoxoneLockedError`,
`LoxoneCommandError`, `LoxoneConnectionError`).

## Deliverables

- `registry.py`:
  ```python
  @dataclass(frozen=True, kw_only=True)
  class ControlSchema:
      control_types: frozenset[str]
      platform: Platform
      description: LoxoneEntityDescription
      entity_cls: type[LoxoneEntity]
      predicate: Callable[[Control], bool] | None = None
      sub_controls: bool = False          # match sub-controls too
  def schemas_for(control: Control) -> list[ControlSchema]
  def all_schemas() -> tuple[ControlSchema, ...]   # from every platform module's SCHEMAS
  def unmatched_controls(structure) -> list[Control]  # B.26 uses it
  ```
- `entity.py`: `@dataclass(frozen=True, kw_only=True) class
  LoxoneEntityDescription(EntityDescription)` with `state_keys:
  tuple[str, ...]` (Loxone state names), `unique_id_fn`, `value_fn`,
  `available_fn`, `attrs_fn`, `writes: bool` (False → never offered for a
  read-only control), `primary: bool` (name `None`, takes the device
  name); `class LoxoneEntity(Entity)` with `_attr_has_entity_name = True`,
  `_attr_should_poll = False`, the subscription lifecycle
  (`async_added_to_hass` + `async_on_remove`), changed-only
  `async_write_ha_state`, `available`, extra attributes `uuid`, `room`,
  `category` (R1 §4.4 lists them as de facto API; drop `platform` and
  `device_type`, and record that in `docs/decisions/B.5-attributes.md`),
  lock attributes (`locked`, `lock_reason`) from `jLocked`,
  `async_entity_id_changed`.
- `commands.py`: `async def async_send(entity, command: Command, *,
  secured_code: str | None = None, verify: bool = True) -> CommandResult`
  and a decorator `@loxone_command` for entity methods. Translation keys:
  `command_failed`, `control_locked` (placeholder `reason`),
  `control_read_only`, `not_connected`, `secured_code_wrong`,
  `command_timeout`. Hook `on_unverified(entity, command, result)`
  (no-op; B.29 may register).
- `unique_ids.py`: `primary(control)`, `sub_control(uuid)`,
  `state(uuid)`, `suffixed(uuid, suffix)` with the allowed suffix set
  (`/answer`, `/bell`, `/mute`, `/up`, `/down`, `/scene`, `/sun-auto`,
  `-code_date`, `-history_date`, `-device_state`, `-window`, `-lock`,
  `-state`, `_override`), `mood(lcv2_uuid, mood_id)`,
  `miniserver_diag(serial, kind)` with the four kinds; a module docstring
  table mapping each to the fork source line. Fork formats are frozen.
  Platform WPs may add **new** formats for entities the fork never had
  (e.g. `/access`, `/press`, `/entries`, `/level`, `/camera`,
  `/last_bell`, `/zone<id>`, `-cause_<name>`, `-locked`,
  `<serial>-loxone_notifications`, `<serial>-loxone_weather`): provide
  `NEW_SUFFIXES: dict[str, str]` (suffix → owning WP) that they extend
  one line each, and a test that no new suffix collides with a fork one.
- `devices.py` (extend): `control_device_info(control, runtime)` and
  `contact_device_info(contact, runtime)`; device name = control name;
  name stripping helper `strip_device_prefix(name, device_name)` (fork
  `:1277-1294`); `via_device_id` from `runtime.hub_device_id`; never
  `async_get_device` (deprecated), only `async_get_device_by_identifier`.
  Duplicate-uuid guard hook: `def claim_unique_id(hass, platform, uid,
  entry_id) -> bool` returning True today (C.4 implements the guard and
  the `duplicate_uuid_across_miniservers` issue).
- Platform modules (stubs): `light.py`, `scene.py`, `cover.py`,
  `climate.py`, `fan.py`, `sensor.py` (also imports `energy.SCHEMAS` and
  `health.SCHEMAS`), `energy.py`, `health.py`, `binary_sensor.py`,
  `switch.py`, `button.py`, `event.py`, `select.py`, `number.py`,
  `text.py`, `alarm_control_panel.py`, `media_player.py`, `camera.py`,
  `image.py`, `weather.py`, `lock.py`, `valve.py`. Each: `PARALLEL_UPDATES
  = 0` (read-only) or `1` (command platforms) with a one-line reason,
  `SCHEMAS: tuple[ControlSchema, ...] = ()`, and
  `async_setup_entry(hass, entry: LoxoneConfigEntry, async_add_entities)`
  calling `platform_setup.async_setup_platform(...)`.
  `platform_setup.py`: builds entities for every control and schema of
  that platform, stores `async_add_entities` in
  `runtime.add_entities[platform]` for B.25, applies the
  `writes`/read-only rule and the `claim_unique_id` hook, catches **no**
  broad exceptions (the fork had 78 `except Exception`).
  `const.py`: `PLATFORMS` with all of the above (lock/valve included with
  empty schemas; B.24 decides).
- `tests/parity/entity_names.json` (copied verbatim from the fork),
  `tests/parity/pending/<platform>.txt` generated by
  `scripts/gen_parity_pending.py` (one unique id per line, sorted), and
  `tests/parity/test_parity.py`: sets up the integration against the
  fixture structure on the fake Miniserver, then for every snapshot record
  whose unique id is **not** pending asserts an entity exists with the same
  domain, entity_id, unique_id, `has_entity_name`, original name and
  disabled-by-default; asserts every pending id is still absent (a WP that
  produces an id must also remove it from pending) and that pending files
  only contain ids from the snapshot. Records that a platform WP decides
  not to reproduce (fork fiction, deliberate domain changes) move to
  `tests/parity/declared_exceptions/<platform>.yaml` (one entry per unique
  id: `reason`, evidence tag and source, owning WP, decision record);
  `test_parity.py` asserts each declared id is absent and appears in no
  pending file. Create the empty directory with a README. Pending file split: `sensor.txt` for
  core sensors, `energy.txt` for records whose `device_model` is `Meter`,
  `EnergyManager`, `EnergyManager2`, `PowerUnit` or `Wallbox`; one file
  per other domain.
- A test-only dummy schema in `tests/registry/` proving the machinery end
  to end (no production schema in this WP).
- `strings/en/entry.json` + `strings/en/exceptions.json`: the command
  error keys above.
- `quality_scale.yaml`: flip `common-modules`, `entity-event-setup`,
  `entity-unique-id`, `has-entity-name`, `entity-unavailable`,
  `parallel-updates`, `devices`.
- `docs/decisions/B.5-unique-ids.md` (D16; R8 §3 table), `B.5-device-model.md`
  (D13), `B.5-attributes.md`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| A `Code 200` reply never proves a write; read the state back | [O] | R4 §2.8 LL algebra | `async_send(verify=True)` | – |
| `restrictions` bit 1/5 = read-only (internal/external); 0/4 = referenced only | [D] | R4 §2.9 | `writes` rule in `platform_setup` | `LC-B.5-1`: none in the house carry it? owner checks the house structure for any control with restrictions 1/5 (read-only inspection of the private file) |
| `jLocked.locked` 0 none, 1 visu, 2 logic; commands to a locked control are refused | [D] v16 | R4 §2.9, fork `__init__.py:1468` | `control_locked` error | F#28 (ported in B.1) |
| Unique ids belong to the project, the serial to the hardware: keep them verbatim | decision | R8 §3 | `unique_ids.py` | – |
| State unknown until the Miniserver confirms | design | proposal §3 rule 3 | `LoxoneEntity` | – |
| Name stripping of a leading device name | [O] fork | `__init__.py:1277-1294` | `strip_device_prefix` | – |

## Tests (real `hass`, fake Miniserver)

- Registry: a dummy schema matches by type and predicate; sub-control
  matching; `unmatched_controls` lists types without a schema.
- Entity: `unknown` before the first value, value after `feed()`,
  unchanged value → no state write (count `state_changed` events),
  `drop_connection()` → unavailable, reconnect → available; a control
  removed from the structure → unavailable.
- Locks: `feed(jLocked, '{"locked":1,"reason":"x"}')` → attributes set and
  a write raises `ServiceValidationError` with `control_locked`; no
  command reaches `sent_commands()`.
- Read-only control (restrictions 1) creates no write entity.
- Command path: fake replies `Code 500` → `HomeAssistantError
  command_failed`; connection down → `not_connected`; timeout →
  `command_timeout`; success with read-back → no error, verified.
- Unique ids: one parametrised test per fork format against literal
  strings from `entity_names.json`.
- Devices: control device has `via_device_id` = hub, area from the room;
  name stripping cases from fork `tests/test_entity_naming.py`.
- Parity: `test_parity.py` passes with every record pending (B.5 produces
  none) and the scaffold detects a produced-but-pending id (test with the
  dummy schema).
- **Non-vacuity proof:** make the command path fire-and-forget again
  (`hass.async_create_background_task`), always write state, ignore
  `jLocked`, prefix a unique id with the serial. Each must fail a named
  test; record in commit bodies.

## Documentation

- `docs/development.md`: "Adding a control type" (a schema, a
  description, strings and icons fragments, parity pending file, LIVE
  check if inferred) with a complete small example. Every platform prompt
  points to this section.
- `CHANGELOG.md` `## Unreleased` (developer-facing line).
- The three ADRs; `LIVE-CHECKS.md` `LC-B.5-1`.

## Out of scope

Any production schema or platform behaviour (B.6–B.24), dynamic add/remove
(B.25), unsupported-control entities (B.26), services (B.28).

## Rules

- Do not push, tag, publish or open anything on GitHub; never contact the
  Miniserver or the owner's Home Assistant; never use `mcp__loxone__*`.
- Platforms never parse raw structure dicts; they use `aioloxone` control
  classes.
- Small commits (`feat(entity): …`, `feat(registry): …`, `test(parity):
  …`), no `Signed-off-by`, each ending with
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
uv run python scripts/check_coverage.py --report
L=~/github/aioloxone/src
D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q          # HA 2026.11.0b0
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q            # HA 2026.9.1, only if D2 floor <= 2026.9
PYTHONPATH=$L:. /Users/alexandergeeraerts/github/PyLoxone/.venv/bin/python -m pytest -q   # HA 2026.8.1, only if D2 floor <= 2026.8
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest   # if Docker runs
```

## Report

README §4.8, plus: the public names platform WPs will use, the pending
file sizes per platform, the D13/D16 answers used, and any fork unique-id
format you found that R1 §4.3 does not list.
