# 01 — Current-state audit of the PyLoxone fork (for the rework)

Date: 2026-10-28 · Subject: `alxzndr/PyLoxone` `master` at `36ad1c2` (release 1.1.0) ·
Method: read-only reading of the code, tests and review docs, plus `ruff`
complexity statistics and a test collection run (`pytest --collect-only`). I did not
contact the Miniserver or Home Assistant. File:line references are to this commit.

---

## 0. Summary

- **The protocol knowledge is good. The HA layer is the problem.**
  `pyloxone_api/` has no Home Assistant imports and holds roughly two months of
  hard-won, partly live-verified protocol behaviour: authentication, the
  reconnect supervisor, the watchdog, close codes, secured commands and
  redaction. The HA layer works and is well tested, but it is upstream's 2019
  design (a kwargs-to-setattr entity, raw structure-file dicts) with about 180
  fixes layered on top.
- **Size:** 17,335 LOC in `custom_components/loxone`. About 10,400 of those are
  code, 4,500 are comments or docstrings, and the code cites finding IDs 673
  times. Tests: 20,951 LOC, **1,294 collected tests**, an 85 % coverage gate.
- **The user-facing contract is narrow and can be written down precisely**
  (section 4). Unique ids are mostly the Loxone `uuidAction` or a *state* uuid,
  with about 15 suffix variants. A new project can keep every entity id and
  every customisation **only if it keeps the `loxone` domain** or ships an
  explicit registry migration.
- **Recommendation:** rebuild the HA layer on a typed control model in a new
  repository (or a hard-forked tree). Carry over `pyloxone_api` as a separate,
  refactored package, together with the live-verified semantics helpers and
  the test fixtures and harness ideas. Do not patch `__init__.py`, `sensor.py`
  or `LoxoneEntity` further.

---

## 1. Architecture map

### 1.1 Modules (LOC, `wc -l`)

| Layer | Module | LOC | Responsibility |
|---|---|---:|---|
| Protocol | `pyloxone_api/connection.py` | 2411 | HTTP bootstrap, RSA/AES key exchange, token auth/refresh/kill, websocket session, `run()` reconnect supervisor, keepalive watchdog, secured-command queue, message dispatch |
| | `pyloxone_api/message.py` | 308 | Binary header + value/text state table parsing |
| | `pyloxone_api/loxone_http_client.py` | 264 | aiohttp GET with error → exception mapping |
| | `pyloxone_api/__main__.py` | 614 | Stand-alone CLI (`raw`/`pretty`/`web`), NFC redaction |
| | `discover.py`, `loxone_token.py`, `exceptions.py`, `const.py`, `websocket_protocol.py` | 356 | UDP LoxLIVE discovery, token dataclass, exception tree, constants, frame-level `send/recv` |
| Core | `__init__.py` | 1587 | setup/unload/migrate, 4 domain services, auto-groups, auth-failure tracker, 3 repair issues, token-on-stop, stale-entry cleanup, **`LoxoneEntity` base class** |
| | `coordinator.py` | 321 | `DataUpdateCoordinator` (no polling) owning the connection; token persistence; message fan-out |
| | `helpers.py` | 654 | device-info building, range maps, room/cat lookup, `get_all`/`iter_controls`, lock parsing, units, firmware parsing |
| | `config_flow.py` | 497 | user/reauth/options flows, LoxLIVE prefill |
| | `miniserver.py`, `diagnostics.py`, `system_health.py`, `const.py` | 515 | host device, redacted diagnostics, health, constants |
| Platforms | `sensor.py` | 2196 | ~20 entity classes (analog, text, TextState, Meter family, NFC ×4, Tracker, ClimateController, MessageCenter, keep-alive/version/traffic, IRC sub-sensors, YAML sensor) |
| | `climate.py` | 1281 | `IRoomController`, `IRoomControllerV2`, `AcControl` + pure planners |
| | `cover.py` 745, `lights/*` 1155 + `light.py` 357, `window_monitor.py` 477, `media_player.py` 493, `binary_sensor.py` 458, `select.py` 455, `switch.py` 437, `fan.py` 341, `alarm_control_panel.py` 325, `button.py` 237, `number.py` 234, `intercom.py` 176, `text.py` 164, `scene.py` 156, `event.py` 107 | | One file per HA platform; `intercom.py` and `window_monitor.py` are cross-platform helpers |

### 1.2 Data flow

```mermaid
flowchart LR
  subgraph lib["pyloxone_api (no HA imports)"]
    HTTP["LoxoneAsyncHttpClient<br/>apiKey, LoxAPP3.json, getPublicKey"]
    WS["LoxoneConnection.open()<br/>RSA→AES session key, ws connect"]
    RUN["run(on_state, callback)<br/>connection.py:1016 supervisor"]
    LST["start_listening()<br/>keep_alive / check_refresh_token /<br/>reconnect_task / _process_message"]
    EVT["_websocket_event()<br/>parse_header + parse_message"]
  end
  subgraph core["integration core"]
    CO["LoxoneCoordinator<br/>_async_setup (coordinator.py:189)"]
    HM["handle_message (coordinator.py:261)"]
    TOK["_on_token_changed → entry.data"]
  end
  subgraph ha["Home Assistant"]
    BUS(["bus: loxone_event (+entry_id)"])
    DSP(["dispatcher: loxone_{entry}_{uuid}<br/>loxone_message_{entry}<br/>loxone_connected_{entry}"])
    ENT["LoxoneEntity.event_handler({uuid: value})"]
    SEND(["bus: loxone_send / loxone_send_secured"])
  end
  HTTP --> WS --> RUN --> LST --> EVT -->|"callback(dict)"| HM
  RUN -->|"on_state(bool)"| CO -->|"set_connected_state"| DSP
  LST -->|token_change_callback| TOK
  HM --> BUS
  HM --> DSP --> ENT
  ENT -->|"_send() → api.send_websocket_command"| WS
  ENT -.->|"no coordinator: fallback"| SEND -.-> WS
  BUS -.->|"scene.py mood list"| ENT
```

The steps:

1. **Setup.** `async_setup_entry` (`__init__.py:857`) runs
   `coordinator.async_config_entry_first_refresh()`. That calls `_async_setup`
   (`coordinator.py:189`), which builds a `LoxoneConnection` and calls
   `open(connect_websocket=False)`: HTTP bootstrap and the structure file only
   (upstream #527). A 401 during setup is retried up to the bounded window
   (`_should_escalate_auth_failure`, `__init__.py:694`; 5 attempts and ≥300 s)
   and only then escalates to `ConfigEntryAuthFailed` and reauth.
2. **Identity.** Setup stamps the entry `unique_id` with the Miniserver serial
   (`__init__.py:973-975`), registers the host device (`miniserver.py:108`) and
   **attaches `loxone_via`/`loxone_via_device_id` attributes to the
   `ConfigEntry` object** (`__init__.py:981,989`).
3. **Platforms.** `async_forward_entry_setups` sets up 15 platforms
   (`const.py:13-29`). Each platform walks the raw structure dict with
   `get_all()` or `iter_controls()` (`helpers.py:502,558`) and constructs entities
   with `Cls(**control_dict)`. Stale registry entries are then removed
   (`__init__.py:1173`; skipped if >50 % would go), and the obsolete intercom
   switches are migrated.
4. **Session.** `run_loxone_session` (`__init__.py:1020`) is the entry's
   background task: `api.run(set_connected_state, callback=handle_message)`.
   `LoxoneUnauthorisedError` starts reauth plus a repair issue. Any other
   escaping exception schedules a reload after 30 s.
5. **Fan-out.** `handle_message` (`coordinator.py:261-296`) fires the public
   `loxone_event` bus event with *every* message, sends one
   `loxone_message_{entry}` signal, then one `loxone_{entry}_{uuid}` signal per
   uuid. Entities subscribe per state uuid in `async_added_to_hass`
   (`__init__.py:1334-1380`).
6. **Commands.** `LoxoneEntity._send` (`__init__.py:1456-1509`) refuses
   commands to a locked control (`jLocked`), hops onto the event loop if it is
   called from a worker thread, and sends through the entry's API as a tracked
   background task. With no coordinator, it falls back to the
   `loxone_send`/`loxone_send_secured` bus events, which every entry's listener
   filters against `coordinator.known_uuids` (`__init__.py:1086-1134`).

### 1.3 Control type → HA entity mapping

| Loxone `type` | Platform(s) | Setup site |
|---|---|---|
| `Alarm` | alarm_control_panel | `alarm_control_panel.py:139` |
| `InfoOnlyDigital`, `PresenceDetector`, `SmokeAlarm` | binary_sensor | `binary_sensor.py:193-209` |
| `WindowMonitor` | binary_sensor + sensor (per contact device) | `window_monitor.py:239,262`, `sensor.py:1030` |
| `Pushbutton`, `UpDownDigital`, `Intercom`/`IntercomV2` outputs + Answer | button | `button.py:32-54` |
| `Intercom`/`IntercomV2` bell | event | `event.py:35` |
| `IRoomControllerV2`, `IRoomController`, `AcControl` | climate | `climate.py:454-476` |
| `IRoomControllerV2` override reason / comfort temps | sensor | `sensor.py:1101` |
| `IRoomControllerV2` comfort override, `LightControllerV2` presence, `IntercomV2` mute, `Switch`, `TimedSwitch` | switch | `switch.py:35` |
| `Jalousie`, `Gate`, `Window` | cover | `cover.py:161` |
| `Jalousie` sun automation | select | `select.py:141` |
| `Ventilation` (+ presence/humidity/CO2/temp sub-entities) | fan (+ binary_sensor/sensor *created on the fan platform*) | `fan.py:118-195` |
| `LightControllerV2` (+ sub-controls `Switch`/`Dimmer`/`EIBDimmer`/`ColorPickerV2`), standalone `Dimmer`/`EIBDimmer`/`ColorPickerV2`, `LightsceneRGB` | light | `light.py:239-351` |
| `LightsceneRGB` scenes, `Radio` | select | `select.py:119,153` |
| `LightControllerV2` moods | scene | `scene.py:68` |
| `AudioZoneV2` | media_player | `media_player.py:245` |
| `Slider`, `ValueSelector` | number | `number.py:33` |
| `TextInput` | text **and** sensor | `text.py:58`, `sensor.py:1012` |
| `InfoOnlyAnalog`, `InfoOnlyText`, `TextState`, `Meter`/`EnergyManager`/`EnergyManager2`/`PowerUnit`/`Wallbox`, `PresenceDetector` sub-sensors, `Tracker` (recursive), `NfcCodeTouch` (4 sensors), `ClimateController(US)` | sensor | `sensor.py:1003-1098` |
| top-level `messageCenter`, `globalStates.notifications`, Miniserver keep-alive/version/traffic | sensor | `sensor.py:1146-1170`, `:985-1001` |

### 1.4 Lifecycle, services, events, diagnostics, repairs

- **Entry lifecycle.** `async_migrate_entry` (`__init__.py:429-484`) migrates
  v1→v5; v4→v5 moves host/port/username/password/verify_ssl from `options` to
  `data`. An update listener reloads the entry on configuration changes but
  ignores token-only writes (`_entry_config_snapshot`, `TOKEN_DATA_KEYS`
  `const.py:63`). Unload cancels the session, unloads the platforms, then
  cleans up the coordinator (`__init__.py:169-235`). The token is persisted
  on every refresh (`coordinator.py:128`) and again at HA stop
  (`__init__.py:796`).
- **Services.** Four domain services are registered once in `async_setup`
  (`__init__.py:290`): `event_websocket_command`,
  `event_secured_websocket_command`, `sync_areas` and `reload`. The cover
  platform registers three entity services: `enable_sun_automation`,
  `disable_sun_automation` and `quick_shade`.
- **Events.** Fired: `loxone_event` (`coordinator.py:288`) and
  `loxone_nfc_auth` (`sensor.py:782`). Listened to: `loxone_send` and
  `loxone_send_secured`. The scene platform listens to `loxone_event` itself
  (`scene.py:127`) and *activates* moods by firing `loxone_send`
  (`scene.py:153`).
- **Repairs.** The integration raises six issue kinds:
  - `yaml_config_present` (`__init__.py:397`)
  - `auth_failed_<entry>` (`:721`)
  - `unsupported_firmware_<entry>` (`:759`, below firmware 7.0.0)
  - `intercom_switches_replaced_<entry>` (`intercom.py:126`)
  - Message Center `message_center_<entry>_<uuid>` (`sensor.py:487`), using
    the `loxone_status`/`loxone_device_status` translation keys
- **Diagnostics.** `diagnostics.py` returns the redacted structure file. The
  keys redacted are `serialNr`, `mac`, `localUrl`, `remoteUrl`, `projectName`,
  `token`, `salt`, `password`, `username` and `key`. The non-JSON objects that
  platforms leak into control dicts are stripped as well. It also reports the
  token's validity and refresh-failure counters, read from a private attribute
  (`api._refresh_failures`, `diagnostics.py:86`). **System health** reports per
  entry.

---

## 2. Structural debt (fix by rewriting, not by patching)

### 2.1 Oversized, multi-purpose files

| File | LOC | What is mixed in |
|---|---:|---|
| `pyloxone_api/connection.py` | 2411 | Crypto, auth state machine, transport, supervisor, queueing and message routing in one class hierarchy. `start_listening` defines `keep_alive`, `check_refresh_token` and `reconnect_task` as **nested closures** (`:1239-1411`), so none of them can be unit-tested without the whole class. |
| `sensor.py` | 2196 | ~20 classes and 10+ pure helper families (Meter, NFC, MessageCenter, TextState, Tracker, presence). The setup function `async_setup_entry` has complexity **36** (`sensor.py:964`). |
| `__init__.py` | 1587 | Nine responsibilities (see 1.1), including the 340-line `LoxoneEntity` base class (`:1250-1587`) that every platform imports from the package root. |
| `climate.py` | 1281 | Three device models plus `NativeTemperatureCompat` (`:402`), a 200-line pure planning layer (`plan_set_temperature`, complexity 21, `:224`) and the legacy/V2 mode tables. |

**Complexity hot spots.** I ran `ruff C901` with the threshold lowered to 12
to rank functions; the project config sets 25. Ranked:

| Function | Complexity |
|---|---:|
| `connection.start_listening` | 56 |
| `connection._websocket_event` | 56 |
| `sensor.async_setup_entry` | 36 |
| `connection.open` | 32 |
| `__init__.async_setup_entry` | 24 |
| `connection._do_start_listening` | 24 |
| `lightcontroller.event_handler` | 22 |
| `climate.plan_set_temperature` | 21 |
| `connection.run` | 19 |
| `light.async_setup_entry` | 18 |

Under the project's own config, `--select C901,PLR0912,PLR0915 --statistics`
reports 34 violations (17 too-many-branches, 13 too-many-statements, 4 C901).

### 2.2 Legacy upstream patterns still present

1. **kwargs → setattr entity.** `LoxoneEntity.__init__(**kwargs)` copies every
   key of the raw control dict onto the instance (`__init__.py:1296-1322`;
   `@DynamicAttrs` docstring). There are 47 `Loxone*(**dict)` constructor calls.
   Platforms add runtime objects to those dicts before the call:
   - `config_entry`, `async_add_devices` and `hass` (`fan.py:119-195`;
     `sensor.py:1094` puts `"hass": hass` in)
   - an `enabled_default` flag (`light.py:287`)

   `diagnostics.py` has to strip those objects before dumping the dicts
   (comment at `diagnostics.py:50`). Attribute presence is therefore dynamic:
   28 `getattr(self, …)` defensive reads, plus 57 `self.states` and 15
   `self.details` reads on untyped dicts.
2. **Metaprogramming to retrofit behaviour.**
   - `LoxoneEntity.__init_subclass__` rewrites every subclass's
     `extra_state_attributes` property to merge lock and flag attributes
     (`__init__.py:1410-1426`).
   - `InPlaceEntityIdChange.__init_subclass__` injects an HA 2026.11 hook
     (`helpers.py:83-97`).
3. **Shared-structure mutation with three layers of defence.**
   - `get_all` deep-copies every control (`helpers.py:540-550`).
   - `iter_controls` mutates the original via
     `add_room_and_cat_to_value_values` and *then* shallow-copies
     (`helpers.py:580`).
   - Because rooms get overwritten in place, the room and category lookups had
     to become idempotent: they accept a name where a uuid is expected
     (`helpers.py:341-366`).

   The comments in the three places contradict each other.
4. **YAML remnants.**
   - `async_setup_platform` survives in 6 platforms (`sensor.py:950`,
     `binary_sensor.py:169`, `cover.py:136`, `fan.py:97` (a no-op),
     `light.py:229`, `media_player.py:226`).
   - `PLATFORM_SCHEMA` in `sensor.py:92`.
   - `LoxoneCustomSensor` (`sensor.py:1177`) and `LoxoneCustomBinarySensor`
     (`binary_sensor.py:415`).
   - An *unscoped* `loxone_event` subscription path in
     `LoxoneEntity.async_added_to_hass` for entities without an entry
     (`__init__.py:1342-1348`).

   The README still documents "Read any state as a YAML sensor" (`README.md:487`).
5. **Bus events as internal API.**
   - Scenes are activated by firing `loxone_send` (`scene.py:153`) and created
     by listening to the global `loxone_event` (`scene.py:127`), not the
     dispatcher.
   - `_send` falls back to the bus (`__init__.py:1481-1487`).
   - `loxone_event` fires once per wire message, carrying the whole message
     (`coordinator.py:288`).
6. **Auto-groups via the legacy `group` platform.** `create_loxone_groups`
   (`__init__.py:591`) needs the following:
   - signature sniffing across HA versions (`_GROUP_ACCEPTS_CONTEXT`, `:486`)
   - a call to `async_block_till_done` inside production code (`:615`)
   - a scan of `hass.states` for a `device_type` attribute string (`:569-588`)
   - `"dependencies": ["group"]` in the manifest

   New entries default it off (`const.py:149`), but installs without the
   option key still get the groups.
7. **Monkeypatching HA objects.** `config_entry.loxone_via` and
   `loxone_via_device_id` are set on the `ConfigEntry` (`__init__.py:981,989`;
   read via `helpers.py:140-160`).
8. **Two device-info APIs.** `get_or_create_device` (17 calls) is a
   compatibility wrapper around `device_info_for` (40 calls) and drops
   `config_entry`, so those devices get no `via_device`. Example: the LCV2
   presence switch (`switch.py:403`).
9. **A dead option.** `generate_scenes_delay` is written by the flow
   (`config_flow.py:400`), shown in the options UI (`:474`) and migrated
   (`__init__.py:442`), but **nothing reads it**: `scene.py` no longer delays.
10. **A deprecated alias.** `send_secured__websocket_command`
    (`connection.py:2118`) still exists and is patched in the test harness
    (`tests/conftest.py`).
11. **HA-version shims everywhere.**
    - `_device_info_name` handles dict and dataclass forms (`__init__.py:1242`)
    - `supports_via_device_id` (`helpers.py:164`)
    - the group signature sniffing
    - `NativeTemperatureCompat`
    - `InPlaceEntityIdChange`

    The floor is HA 2026.7. A new project should pick a recent floor and drop
    these.
12. **Comment archaeology.** 673 finding-ID references (`API-`/`CORE-`/`PS-`/
    `PC-`/`WP-`) in shipped code. Comments and docstrings are 30 % of
    non-blank lines. They are valuable history but make the code hard to read.
    The rationale belongs in an ADR/decision log, with tests pinning it.

### 2.3 Duplication

- `_state_uuid(states, name)` is defined four times (`alarm_control_panel.py:19`,
  `fan.py:34`, `cover.py:54`, `media_player.py:47`).
- Two whole-structure uuid walkers:
  - `coordinator._collect_structure_uuids` (`coordinator.py:38`)
  - `helpers.structure_ids` (`helpers.py:33`)
- Every platform repeats the per-control loop:
  `for c in iter_controls(...): try: …(**c) except Exception: _LOGGER.exception(...)`.
  There are 78 `except Exception` in total.
- Fan sub-entities are four near-identical dict literals (`fan.py:136-193`).
  `meter_sub_sensor_kwargs`, `presence_sub_sensor_kwargs` and
  `intercom_output_kwargs` are three more bespoke "sub-entity kwargs" builders
  for the same idea: one entity per state of a control.

### 2.4 Testability

The harness (`tests/conftest.py:84-205`) is good in spirit: it drives the real
`hass` fixture and the real coordinator. But it works by **patching seven
methods of `LoxoneConnection`**: `open`, `start_listening`, `run`, `close`,
two `send` variants and the deprecated alias. So:

- The supervisor, auth, watchdog and parser are tested separately
  (`test_connection_unit.py`, `test_cov_connection_token.py`,
  `test_reconnect.py`), against private attributes.
- There is no fake Miniserver at the wire level, so the encrypted command
  path, `getvisusalt` sequencing and frame ordering are only unit-asserted.
- The fixture `tests/fixtures/LoxAPP3.json` is **hand-written**: serial
  `TEST-SERIAL-0001`, `softwareVersion` `7.1.0.28`, 41 control types. A
  rewrite should build a wire-level fake server and anonymised real
  structure files.

### 2.5 Coupling between the library and HA

The coupling is low, which helps the rework:

- `pyloxone_api` imports nothing from HA.
- The integration touches only `open/run/close/send_*`, `structure_file`,
  `messages_received/sent` and one private counter (`diagnostics.py:86`).

The weaknesses are on the API surface:

- The structure file is an untyped dict.
- State updates are `dict[str, Any]` callbacks.
- Connection state is a bare `bool` callback.
- `__main__.py` (614 LOC, CLI plus a web server) ships inside
  `custom_components/`, so it gets installed into every user's HA.

### 2.6 Inconsistent naming

- Classes: `Loxonelightscene` (`scene.py:132`) next to `LoxoneLightsceneRGB`.
- `DEVICE_TYPE_*` strings mix `"Sensor analog"`, `"digital_sensor"`,
  `"TimeSwitch"` (not the Loxone type `TimedSwitch`) and real Loxone type
  names (`const.py:180-196`). They are user-visible as the `device_type`
  attribute.
- Unique-id suffixes mix `/x`, `-x` and `_x` (section 4.3).
- `async_add_devices` and `async_add_entities` are both used.
- One literal remains: `"generate_lightcontroller_subcontrols"`
  (`light.py:246`), next to the constant.

---

## 3. What is genuinely good and must be carried over

### 3.1 Protocol knowledge (`pyloxone_api/`)

| Asset | Where | Why it matters |
|---|---|---|
| In-place reconnect supervisor: full open→auth→`enablebinstatusupdate`→listen per pass; exponential backoff 1→300 s with 0.5–1.0 jitter; only `RETRYABLE_SESSION_ERRORS` retried; programming errors propagate; `close()` latch checked during backoff | `connection.py:1016-1188`, `:316`, `:348` | Fixed upstream #475/#486/#491. Entities flip `available` instead of being destroyed by reloads. |
| Fatal close codes 4003 (user blocked) / 4006 (user disabled) → no retry, reauth | `connection.py:131-152` | Retrying extends a lockout. |
| Read watchdog: 30 s keepalive, socket declared dead after 90 s without a frame; websockets' own ping disabled | `const.py` (`KEEP_ALIVE_PERIOD`, `WEBSOCKET_READ_TIMEOUT`), `connection.py:268-302`, `:1239-1262` | The transport ping caused spurious 1011 drops (#486/#457/#514). Half-open sockets are now detected. |
| Token lifecycle: getkey2 → HMAC(SHA1/SHA256) → getjwt/gettoken; refresh scheduling; `refreshtoken/` trailing-slash fix for pre-10.2; token persisted on every change; **not** killed on reload | `connection.py:790-845`, `:912-968`, `coordinator.py:128-187`, `const.py` | Upstream never persisted the token. Killing it on reload forced a password login every time. |
| Command encryption: AES-256-CBC with session key/IV via RSA, `salt/…\0` / `nextSalt/…`, salt rotation (100 uses / 1 h); salt not rotated on a closed socket | `connection.py:693-765` | The protocol is idiosyncratic (zero terminator, no percent-encoding on replies). This is easy to get wrong. |
| Secured commands: `getvisusalt` → SHA(pwd:salt) upper → HMAC → `jdev/sps/ios/…`; a queue of *parameters*; 30 s expiry so a gate never opens late | `connection.py:201-216`, `:847-910`, `const.py:SECURED_COMMAND_TIMEOUT` | Safety property for gates and alarms. |
| Auth-reply filter: replies to `getkey*/getjwt/refresh*/getvisusalt/…` are never forwarded to the callback (and therefore never to the HA bus) | `connection.py:163-188`, `:1698` | The 1.0.0 security fix; upstream ported it (`f61acd9`). |
| Secret-free logging (`command_for_log`) | `connection.py:108-128` | Tokens and HMACs never reach logs. |
| Binary parsing: little-endian `<d`, `bytes_le` uuids, Loxone uuid text form (`8-4-4-16`), text-table 4-byte alignment, truncated-record warning, strict header→body sequencing | `message.py:99-260`, `connection.py:305` | Correct and pinned by tests. |
| Bootstrap discipline: 3 GET tries with backoff; `LoxAPP3.json` parsed in the executor; websocket *not* opened until platforms are ready (#527); Cloud-DNS redirect keeps the scheme | `connection.py:970-1000`, `:1726`, `coordinator.py:225`, `connection.py:231-266` | Setup stays inside `ConfigEntryNotReady` semantics. |
| Transient 401 during a Miniserver reboot is retried, with a bounded escalation to reauth | `__init__.py:694-720`, `docs/incidents/2026-09-02-…` | A real incident: the entry was dead for 10.5 h. |
| LoxLIVE UDP discovery (7070/7071) | `discover.py` | The Miniserver does not advertise via mDNS. |

### 3.2 Live-verified semantics (keep the helpers and their tests)

| Semantics | Where | Status |
|---|---|---|
| Alarm: `delayedon/0` = ARMED_HOME (motion off), `/1` = AWAY; read `armed && disabledMove` → HOME | `alarm_control_panel.py:27-76` | **Live-verified 2026-09-13.** The test suite had encoded the wrong guess (LIVE-CHECKS §RESOLVED). |
| Dimmer min/max rescale both ways; brightness 1–2 does not round to off | `helpers.py:302-340`, `lights/dimmer.py` | **Live-verified** (HA 128 → Loxone 75 on a 50–100 circuit). |
| Meter classification: `actual` = power/measurement, `total` = energy/total_increasing; `totalNeg` uses `totalFormatNeg`; unit from format | `sensor.py:161-230`, `:590-650` | **Live-verified** on 7 meters. |
| Jalousie position inversion (Loxone 1.0 = closed) | `cover.py` | **Live-verified.** |
| Ventilation: `setMode` does nothing; speed is a self-reverting `setTimer` override; presets are `timerProfiles` | `fan.py` (still wrong) | **Live-verified *negative*.** A rewrite must redesign the fan, not port it. |
| LCV2: moods 0/778 are off; manual mode follows circuits, master as fallback; plain turn-on prefers mood 777 | `lights/lightcontroller.py:34-210` | Derived from the real structure file (13 of 20 controllers lack `masterValue`); behaviour live check #29 is open. |
| NFC: `codeDate`/`historyDate` epoch handling; `lastcode`/`lasttag` never exposed; `loxone_nfc_auth` per access with a baseline after reconnect | `sensor.py:636-800`, `helpers.py:423` (`loxone_timestamp`) | Shapes from the real structure file; check #21 partially confirmed. |
| Control locks (`jLocked`, structure file v16) → attributes + refusing commands | `helpers.py:591`, `__init__.py:1382-1408,1468-1475` | Spec-backed; never observed locked live (#28). |
| Temperature unit from whole unit tokens or `msInfo.tempUnit` (not `"F" in fmt`) | `climate.py:72`, `helpers.py:622-654` | Deliberately differs from upstream `e9f0c71`. |
| Window `stop` is unconditional; the Gate stop command needs verification | `cover.py:75` | Fork decision; live check #34 open. |
| Text input: only `/ ? # %` percent-encoded | `text.py:25` | #31 open for in-value signs. |
| Credentials must be latin-1 encodable (flow error) vs UTF-8 percent-encoding in commands | `config_flow.py:210`, `connection.py:218` | Inconsistent assumption; live check #8 open. |

### 3.3 Test-harness ideas worth keeping

- **The real `hass` fixture with a stub session.** `mock_connection.feed()` and
  `drop()` (`conftest.py:84-205`) exercise real service calls,
  availability flips and reconnects. The project memory records that mocks
  hid four real bugs.
- **Contract tests.** `test_contracts.py` (group table ⇔ emitted
  `device_type`) and **`tests/snapshots/entity_names.json`**: 110 entities,
  each with unique_id, entity_id, name and device. This snapshot is a
  ready-made compatibility oracle for a rewrite.
- **`test_lint_ratchet.py`**, the multi-instance isolation tests and the
  stale-entry tests.
- **The live-check catalogue as a process.** Each doubtful rule sits behind a
  named pure helper with a numbered live check. Keep this discipline.

### 3.4 Security fixes to preserve

- No `eval()` (PC-01).
- Auth replies are kept off the bus.
- Secrets are stripped from logs.
- Diagnostics are redacted and scoped per entry.
- Credentials live in `data`, not `options`.
- `killtoken` is sent encrypted.
- The CLI redacts NFC credentials in every format.
- The CLI web view is loopback-only with a Host-header check.

**Gap found during this audit (not verified live):**

- `coordinator.handle_message` republishes *every* state value on
  `loxone_event` (`coordinator.py:288`), so the `lastcode`/`lasttag` text
  states of an `NfcCodeTouch` appear to reach the HA bus and, by default, the
  recorder's events table.
- No test asserts otherwise. The tests in `test_wp610_nfc_lightscene.py` check
  entities and the `loxone_nfc_auth` payload only.
- The rewrite should filter credential states centrally, as the CLI does.

---

## 4. Compatibility contract for existing users

### 4.1 Config entry (version 5)

| Where | Key | Type / default |
|---|---|---|
| `entry.domain` | `loxone` | — |
| `entry.unique_id` | Miniserver serial (`msInfo.serialNr`) | stamped on setup; `None` until the first success |
| `entry.data` | `host`, `port` (int, default 8080), `username`, `password`, `verify_ssl` (bool, default True) | v4→v5 moved them here |
| `entry.data` (written by the integration) | `token`, `hash_alg`, `valid_until`, `unsecure_password` | `TOKEN_DATA_KEYS`; must not trigger a reload |
| `entry.options` | `generate_groups` (absent ⇒ legacy ON; new ⇒ False), `generate_scenes` (True), `generate_scenes_delay` (3, **unused**), `generate_lightcontroller_subcontrols` (False), `alarm_code_format` (`text`/`number`) | `config_flow.py:396-405,457-495` |

Entries at v1–v4 must still migrate (`__init__.py:429`). Going back from v5 to
upstream is already a one-way door (`docs/fork-vs-upstream.md`).

### 4.2 Devices

- Each control is a device with identifier `(loxone, <uuidAction>)` and
  `via_device` = the host device `(loxone, <serial>)`.
- A window-monitor contact is a device with the contact uuid as identifier.
- Entities on a control: `has_entity_name=True`. The primary entity has
  name `None`, so it takes the device name. Sub-entities have short names:
  `"Override Reason"`, `"Total"`, `"Presence Detection"`, `"Mute"`,
  `"Answer"` and so on.
- A leading copy of the device name is stripped from entity names
  (`__init__.py:1276-1294`).
- Entity ids are generated by HA from the area plus the device name (e.g.
  `light.bedroom_bedroom_light_controller`) and are stored in the registry.
  They survive only if the unique ids match.

### 4.3 Unique-id formats (registry key = platform `loxone` + domain + unique_id)

| Pattern | Entities |
|---|---|
| `<uuidAction>` | primary entity of every control: alarm, covers, climates, switches, lights (LCV2, Dimmer, EIBDimmer, ColorPickerV2, LightsceneRGB), media_player, number, Radio select, text **and** the TextInput/InfoOnlyText sensor (same id, different domain), pushbutton and intercom output buttons, InfoOnlyAnalog/Digital, smoke, presence, Tracker, NfcCodeTouch `lastuser`, ClimateController, MessageCenter |
| `<sub-control uuidAction>` (Loxone's own `…/AI1`, `…/AI2`, or a child uuid) | LCV2 sub-lights, nested Tracker (`<alarm uuid>/sensors`) |
| `<state uuid>` | Meter-family registers (`Actual`/`Total`/`Total Neg`/`Level`), IRC `Override Reason`/`Comfort Temperature (Cool)`, presence `Illuminance`/`Noise`, Ventilation `Presence`/`Humidity`/`Air Quality`/`Temperature`, LCV2 `Presence Detection` switch, WindowMonitor counters, `globalStates.notifications` sensor |
| `<uuidAction>/answer`, `/bell`, `/mute`, `/up`, `/down`, `/scene`, `/sun-auto` | Intercom Answer button, Doorbell event, IntercomV2 Mute switch, UpDownDigital buttons, LightsceneRGB scene select, Jalousie auto select |
| `<uuidAction>-code_date`, `-history_date`, `-device_state` | NfcCodeTouch diagnostic sensors |
| `<contact uuid>-window`, `-lock`, `-state` | WindowMonitor contact binary sensor / lock / position (`window_monitor.py:326-420`) |
| `<uuidAction>_override` | IRoomControllerV2 Comfort Override switch (`switch.py:340`) |
| `<lcv2 uuidAction>-<moodId>` (e.g. `…-777`) | Mood scenes (`scene.py:144`) |
| `<serial>-loxone_keep_alive_sensor_uuid`, `<serial>-loxone_software_version_uuid`, `<serial>-loxone_traffic_inbound`, `<serial>-loxone_traffic_outbound` | Miniserver diagnostic sensors (`sensor.py:1243,1289,1333`) |
| `<uuidAction>-<name>` or `<uuidAction>` | YAML `LoxoneCustomSensor` (`sensor.py:1197`); legacy |

Consequences for a rewrite:

- **Keep these strings byte-for-byte.** Alternatively, migrate them
  deliberately with `er.async_update_entity(new_unique_id=…)` in a version-6
  migration.
- Stale-entry cleanup assumes a unique id *starts with* a Loxone id
  (`leading_loxone_id`, `__init__.py:1187`). The serial-prefixed ids are
  outside that rule on purpose.

### 4.4 Services, events, attributes

**Services.** These are the user-facing names to keep:

| Service | Fields | Notes |
|---|---|---|
| `loxone.event_websocket_command` | `uuid` xor `device`, `value` | |
| `loxone.event_secured_websocket_command` | adds `code` | |
| `loxone.sync_areas` | `create_areas` | |
| `loxone.reload` | `entry_id` | |
| `loxone.enable_sun_automation` | — | cover entity service |
| `loxone.disable_sun_automation` | — | cover entity service |
| `loxone.quick_shade` | — | cover entity service |

**Bus events.** These are a de facto API:

- `loxone_event`: `{<uuid>: value, …, entry_id}`, plus `keep_alive`.
- `loxone_nfc_auth`: `uuid`, `name`, `user`, `code_date`, `entry_id`.
- Inbound `loxone_send`: `uuid`, `value`.
- Inbound `loxone_send_secured`: `uuid`, `value`, `code`.

**Attributes** that automations may read:

- `uuid`, `room`, `category`, `device_type`, `state_uuid`
- the platform-specific attributes documented in `README.md:166-205`

### 4.5 Changing the domain name

Everything in Home Assistant is keyed by the integration domain:

- config entries
- entity registry `platform`
- device identifiers `(domain, id)`
- service names
- repair issues
- translations
- the `custom_components/<domain>` folder
- HACS identity

So a new domain (e.g. `loxone_ng`) is a **different integration**, and the
consequences are:

1. **Old entries do not load.** The user has to add the Miniserver again.
2. **Entity ids change.** New registry entries get new entity ids (or `_2`
   suffixes while the old ones linger). Customisations, area assignments,
   disabled states and long-term-statistics continuity (statistics are keyed
   by entity id) are lost unless they are migrated.
3. **Automations break.** Automations and scripts that call `loxone.*`
   services or listen for `loxone_event`/`loxone_nfc_auth` stop working.
4. **Both integrations would connect at once.** Running both side by side
   doubles the Miniserver sessions and tokens. Each one consumes one of the
   Miniserver's limited connections.

A new domain is still achievable without user pain, but only through an
explicit migrator:

1. An `import` step reads the `loxone` entry's `data`/`options`.
2. For each registry entry,
   `er.async_update_entity_platform(entity_id, new_platform, new_config_entry_id=…, new_unique_id=…)`
   moves it. This needs the old entry to be *not loaded*.
3. Devices are moved with `dr.async_update_device(new_identifiers=…)`.
4. The old entry is removed, and a repair issue names the renamed services
   and events. Ideally a thin shim re-exposes `loxone_event` for a deprecation
   period.

A rename is therefore a release-sized feature, not a find-and-replace.
**Recommendation:** keep `domain: loxone` and the unique-id formats. Rebrand
the project name, repository and manifest `name` freely; those carry no
compatibility weight.

---

## 5. Coverage

### 5.1 Supported control types (41 in the test fixture)

`Alarm`, `AcControl`, `AudioZoneV2`, `ClimateController` (+`ClimateControllerUS`),
`ColorPickerV2` (Rgb/TunableWhite/Lumitech), `Dimmer`, `EIBDimmer`,
`EnergyManager`, `EnergyManager2`, `Gate`, `InfoOnlyAnalog`, `InfoOnlyDigital`,
`InfoOnlyText`, `Intercom`, `IntercomV2`, `IRoomController`, `IRoomControllerV2`,
`Jalousie`, `LightControllerV2`, `LightsceneRGB`, `MessageCenter`, `Meter`,
`NfcCodeTouch`, `PowerUnit`, `PresenceDetector`, `Pushbutton`, `Radio`,
`Slider`, `SmokeAlarm`, `Switch`, `TextInput`, `TextState`, `TimedSwitch`,
`Tracker`, `UpDownDigital`, `ValueSelector`, `Ventilation`, `Wallbox`, `Window`,
`WindowMonitor`, plus global notifications. `IRCV2Daytimer` is in the fixture
but produces no entity; `DaytimerStatesTable` and `WeatherStatesTable` are not
parsed (`message.py:262-290`).

### 5.2 Verified on real hardware vs fixture fiction

The real structure file of the maintainer's installation (Gen 1, 17.2.8.28)
contains the following, per `docs/review/2026-10-upstream-0.10.2-gaps.md:9-20`:

- LCV2 ×20, with Dimmer ×36 and Switch ×8 inside them
- ColorPickerV2 Rgb ×3
- Meter (legacy) ×7
- one each of Gate, Jalousie, Alarm, NfcCodeTouch, Ventilation, Tracker
- Switch ×2, LightsceneRGB ×2

| Evidence level | Types |
|---|---|
| **Live behaviour verified** | connection/auth/reconnect/log noise, Meter, Dimmer range, Jalousie position, Alarm arm/disarm, Ventilation (verified *broken*) |
| **Real structure shape only** (read paths plausible, commands unverified) | LightControllerV2 (#29), ColorPickerV2 Rgb (#30), NfcCodeTouch (#21), Gate (#34 stop), Tracker (#17), LightsceneRGB (#22, write path **inconclusive**: ignored all four candidate commands) |
| **Fixture fiction** (no real instance available to the project) | `IRoomController` (#4), `IRoomControllerV2` (#26, #27, #32), `AcControl` (#27), `TextInput` (#31), `SmokeAlarm`, `InfoOnlyDigital` device-class inference (#16), `Window`, TunableWhite/Lumitech pickers (#30), `AudioZoneV2` power/mute/source (#5–7, #14), `UpDownDigital` (#18), Intercom/IntercomV2 (#17b), `PresenceDetector` sub-sensors (#23), `WindowMonitor` (#24), `TextState` icon (#25), Meter-family variants `EnergyManager*`/`PowerUnit`/`Wallbox` (#19), `Slider`, `ValueSelector`, `Radio`, `Pushbutton`, `MessageCenter`, secured alarm (#33), locks (#28) |

### 5.3 Open live checks

`docs/review/LIVE-MINISERVER-CHECKS.md` lists 34 numbered checks.

- **Settled:** connection/auth, meters, dimmer, jalousie position, alarm
  direction (resolved), ventilation (confirmed broken).
- **Still open:** everything else.

The two that matter most:

- **Blocking:** #2/#3 ventilation needs a redesign, and the command verbs are
  unknown. #4 is the legacy IRC mode table. #5–7 are the audio-zone commands.
- **Non-blocking, protocol level:** #8 UTF-8 vs latin-1 credentials, #10
  ping disabled, #11 cloud redirect, #12 `killtoken` for JWT.

The code holds 55 `VERIFY` markers across 15 files:

| File | `VERIFY` markers |
|---|---:|
| `config_flow.py` | 9 |
| `media_player.py` | 7 |
| `__init__.py` | 6 |
| `sensor.py` | 5 |
| `climate.py` | 4 |
| `light.py` | 4 |
| `select.py` | 4 |
| `connection.py` | 4 |
| other 7 files | 12 |

---

## 6. Recommendations

### 6.1 Keep (port with minimal semantic change)

- `pyloxone_api` behaviour: the supervisor, watchdog, auth/token/encryption,
  secured queue, parsers, close codes, auth-reply filter and log redaction.
  Port it into its **own package** with typed models: `Structure`,
  `Control[T]`, `StateUpdate` and a `ConnectionState` enum. Keep it HA-free,
  and move the CLI out of `custom_components`.
- Every pure semantics helper listed in 3.2, with its tests, behind the same
  "named helper + live check" discipline.
- The compatibility contract in section 4: the domain, entry v5 keys and
  migrations, the unique-id formats, services, events and repairs.
- The test assets: `entity_names.json` as the compatibility oracle, the
  real-`hass` harness approach, the multi-instance and stale-entry tests, and
  the incident and live-check documents as specifications.

### 6.2 Rewrite

- **The entity layer.** Replace kwargs/setattr with typed control dataclasses
  parsed once from `LoxAPP3.json`. Use one declarative
  `ControlType → [EntityDescription]` registry, with sub-entities described
  as `(state key → description)`. Add a generic `LoxoneStateEntity` that
  subscribes to declared state keys. Merge lock and flag attributes
  explicitly, with no `__init_subclass__`. Use translation keys for
  sub-entity names.
- **`__init__.py`** split into `entry.py` (setup/unload/migrate),
  `services.py`, `repairs.py` and `entity.py`. Keep the runtime state in a
  typed `runtime_data` dataclass and stop setting attributes on `ConfigEntry`.
- **Connection internals.** Turn the nested closures into separately testable
  tasks under an `asyncio.TaskGroup`. Implement auth as an explicit state
  machine. Add a **wire-level fake Miniserver** for tests: an aiohttp
  websocket that performs the key exchange and serves frames.
- **Ventilation fan** from the live findings (presets from `timerProfiles`),
  once the commands are captured.
- **Credential filtering on `loxone_event`** (NfcCodeTouch states).

### 6.3 Delete

- YAML platforms, `PLATFORM_SCHEMA`, `LoxoneCustom*` and the unscoped bus
  path.
- The internal use of `loxone_send` by scenes and the `_send` fallback. Keep
  the inbound listener only as a documented legacy API.
- Legacy auto-groups (`group` dependency): offer them as an opt-in, or drop
  them with a repair notice.
- `generate_scenes_delay` (remove it in the v6 migration).
- `send_secured__websocket_command`, `get_or_create_device`, the duplicate
  helpers, the HA < 2026.11 shims (pick a new floor) and the finding-ID
  comment archaeology (move it to `docs/decisions/`).

### 6.4 Effort estimate

The baseline: this fork produced 183 commits, about 40k changed lines and
1,294 tests in about eight weeks of intensive agent-assisted work. About half
of that was finding and fixing upstream bugs. That knowledge is now written
down and does not have to be paid for again.

| Option | Scope | Estimate (focused, agent-assisted) | Risk |
|---|---|---|---|
| **A. Incremental rebuild in place** | Strangler pattern: introduce the typed control model and generic entity, migrate platforms one at a time behind the snapshot oracle, split `__init__.py`, refactor `connection.py` into tasks, then delete legacy | **4–6 weeks** | Lowest. Tests stay green throughout. But the upstream file layout and naming linger, and the history stays tied to the fork. |
| **B. Clean-room rewrite, Python, same domain** | New repo. Port `pyloxone_api` as a package (1–1.5 wk incl. a fake server), new HA layer to parity (3–4 wk), port semantics helpers and tests, plus v5→v6 migration and a snapshot-equality gate (1 wk) | **6–9 weeks to parity**, plus open live checks | Medium. Parity regressions are caught by `entity_names.json` and the ported helper tests. Behaviour drift is possible on fixture-fiction types. |
| **C. Clean-room with a new domain** | B plus the registry and device migrator, service and event shims, and documentation | **B + 1–2 weeks** | Higher: user-visible migration, and statistics and automations are at risk. |
| **D. Non-Python core** (e.g. Rust/Go/Swift protocol daemon) | An HA integration must still be Python. Options: the core as a Python-wrapped extension, or a sidecar/add-on with a local API or MQTT discovery (losing config flows, repairs and the native entity model in the MQTT case) | **B + 4–8 weeks**, and a permanent two-runtime maintenance cost | Highest. Only worth it if the protocol core is shared with another product (the owner's `loxone-mac` work suggests a Swift client exists). |

**Recommendation: B, keeping the `loxone` domain**, with the new project
name applied to the repository, branding and manifest `name`. Seed it with
the packaged `pyloxone_api`, the semantics helpers, `entity_names.json` and
the live-check catalogue. Gate the first release on a 100 % unique-id match
against the snapshot and on a v5→v6 migration test.
