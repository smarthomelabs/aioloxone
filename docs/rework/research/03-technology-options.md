# 03 - Technology and architecture options for the Loxone to Home Assistant rework

Stream 3 of 6. Research date 2026-10-28. Read-only on the repository; no live devices
were contacted. Sources are listed at the end, and each claim refers to them as [Sn].
When a claim is my inference and not a sourced fact, the text says so.

---

## 0. Summary

- **What makes this integration hard is the mapping, not the protocol.** In the fork, the
  embedded protocol library (`custom_components/loxone/pyloxone_api`) is about 4,000 lines.
  The Home Assistant side is about 13,400 lines: entity mapping per control type, the config
  flow, repairs, services, translations, diagnostics. The upstream 0.10.2 review
  (`docs/fork-vs-upstream.md`) shows that nearly every recent bug sat in the *semantics*
  (LightControllerV2 moods, Window `targetPosition`, temperature units, `"0"` read as on),
  not in the websocket framing. Any architecture that does not make the semantic layer
  easier to get right and to test brings little benefit.
- **The Miniserver is already the "server".** HA moved Z-Wave and Matter into separate
  server processes because those processes own radio hardware, network state (fabrics,
  node interviews) and native SDKs [S14-S17]. Loxone has none of these problems. The
  Miniserver holds all state, runs all logic, survives HA restarts, and speaks a documented
  websocket protocol [S12]. That removes most of the reasons for a sidecar.
- **Loxone's own interfaces do not replace an integration (2026).**
  - Matter is still "experimental", covers 7 function blocks and is not recommended for
    production [S1, S2].
  - Native MQTT (Config 15.3, Dec 2024) has 16 subscriptions and 16 publishes, is wired
    by hand, and is explicitly "no real time" [S3].
  - HomeKit needs a Gen 2 Miniserver, allows at most 149 objects, and covers about 10 block
    types [S4].
  - The MCP Server (Config 17.1, June 2026) is a Gen 2, AI-oriented request/response tool
    API, documented as reached via the Loxone Cloud relay with OAuth 2.1 [S5, S6].
  - There is no official REST/OpenAPI and no official HA integration.
- **MQTT Discovery and Matter both drop real HA features.** Neither can carry a
  `media_player` (AudioZone), localised entity names, repairs, diagnostics or custom
  actions. Matter also has no alarm panel, scene, text or area. Both would change every
  `unique_id`/`entity_id` domain, which breaks the automations of about 900 known
  installations [S20].
- **Recommendation: A, done properly.** That means a native Python integration plus a
  separately published, typed, I/O-free-core Python library on PyPI, structured from day
  one to meet the HA core Bronze rules so that **B** (core) stays open.
- **Runner-up: E** (a Supervisor app plus a thin integration). It is worth considering only
  if non-HA consumers become a real requirement. A hybrid "library first, optional
  MQTT/Matter adapters on the same library later" is sensible. A second-language core
  (Rust/TS) is not.

---

## 1. Ground truth about the problem

### 1.1 What the Miniserver offers

- **Protocol.** The officially documented protocol is the websocket API in "Communicating
  with the Miniserver" (a 2025-06-03 version, plus a 2026-04 version for Config 17.0)
  [S12]. It covers:
  - token authentication (`getjwt`), RSA/AES command encryption, and Gen 1 versus Gen 2
    differences;
  - the `LoxAPP3.json` structure file;
  - binary state-event tables (value, text, daytimer, weather) after
    `jdev/sps/enablebinstatusupdate`.
- **Commands.** Per-control commands are in the separate Structure File document. The
  community repository `mr-manuel/Loxone_api_documentation` adds OpenAPI YAML files
  (`miniserver-api.yaml`, an AudioServer `openapi.yaml`, `audioserver-admin-api.yaml`). It
  is reverse-engineered from the Loxone app bundle (Windows app 17.1.2) and from the
  community Lox AudioServer TypeScript source. It has 2 stars, no stated licence, and one
  open PR adding App V17 audio commands [S7, S8].
  - It is useful as a **reference** for AudioZoneV2 and AudioServer commands (upstream
    issue #525 points at it).
  - It is not an API Loxone guarantees. OpenAPI describes HTTP `GET` paths; it cannot
    describe the binary event stream, so it cannot be the basis of a push integration.

### 1.2 Population and installation mix

- **HA install types.** HA analytics on 2026-10-28 (opt-in) [S20] counted 713,938 active
  installations:
  - HA OS: 568,012 (79.6 %)
  - Container: 126,321 (17.7 %, plus 4,765 "unsupported container")
  - Supervised: 7,393
  - Core: 6,941
- **Core and Supervised are deprecated.** HA deprecated both install methods in 2025.6,
  and support ended with 2025.12 [S21]. Any design that needs a Supervisor app therefore
  fails about 18-19 % of users unless they run a container themselves.
- **MQTT is common.** The `mqtt` integration is active on 274,185 installations (38 %). It
  is a familiar dependency, not an exotic one.
- **Current users.** The custom domain `loxone` reports 908 opt-in installations, almost
  all on upstream 0.10.x/0.9.x versions [S20]. Every option that changes the entity
  `unique_id` namespace or the domain breaks these users' automations.

### 1.3 HA features the current integration actually uses

From the code (`manifest.json`, `__init__.py`, `services.yaml`, `translations/`):

- **15 platforms:** alarm_control_panel, binary_sensor, button, climate, cover, event,
  fan, light, media_player, number, scene, select, sensor, switch, text.
- **Config flow:** config flow plus options flow, with config-entry migration v4 to v5.
- **Diagnostics and health:** repairs (`issue_registry`) in `__init__.py`, `sensor.py` and
  `intercom.py`; `diagnostics.py`; `system_health.py`.
- **7 custom actions:** `event_websocket_command`, `event_secured_websocket_command`,
  `sync_areas`, `reload`, `enable/disable_sun_automation`, `quick_shade`.
- **Translations:** cs, de and en (about 200 lines in `en.json`).
- **Energy sensors** with `SensorDeviceClass.ENERGY` and `TOTAL_INCREASING` (Meter).
- **Area sync** from Loxone rooms, intercom handling, and event entities.

This list is the yardstick for "what can each architecture express".

---

## 2. Options

### A. Native Python custom integration (HACS) plus a separate PyPI protocol library

**How it works.** The integration runs inside the HA event loop. It depends on a pinned
library from PyPI (for example `pyloxone-api==X.Y.Z`) that owns:

- the websocket, authentication, token refresh and encryption;
- structure-file parsing and binary event decoding;
- ideally, a typed model of control types and their commands.

The integration owns entity mapping, the config flow, repairs and so on.

**HA features.** All of them. There is no restriction on entity types, device registry
(`via_device`, areas), config, options and reconfigure flows, repairs, diagnostics, system
health, custom actions with `services.yaml`, translation keys (entity names, states,
exceptions), energy dashboard, Assist exposure, device triggers, event entities or
`entity_category`.

**Latency and reliability.** Lowest possible: one hop, push, no extra process. Today's
failure mode, a reconnect storm or a stuck token, is a library-quality problem, not an
architectural one. The fork already fixed it (per `fork-vs-upstream.md`).

**Install and upgrade.** Same for every install type: HACS on OS, Container and Core.

- PyPI dependency conflicts are the one real hazard. HA installs requirements into its own
  environment, and the manifest documentation tells custom integrations not to re-list
  HA's own requirements [S18].
- The fork currently avoids PyPI entirely by vendoring. This works, but it means nothing
  else (CLI tooling, other projects, upstream) can depend on the library.
- Moving the library to PyPI with a pinned exact version is the standard practice in core
  [S18].

**Maintenance.** One language and one test harness (the real `hass` fixture, which the
memory notes say caught 4 bugs that mocks hid). One release train for the integration and
a slower one for the library. HA breaking changes (for example the 2026.9 `via_device`
change) hit the integration only.

**Testability.** This option scores best of all:

- The library can be tested with recorded Miniserver frames, needing neither HA nor a
  device.
- The integration can be tested with `pytest-homeassistant-custom-component` against a
  fake library client.

**Security.** Credentials stay in HA's config entry (`data`, as the fork already does
since v5). There are no extra listening ports.

**Community precedent.** This is the dominant pattern for local-push hubs in HA:
`aiohue`, `pyatv`, `aioesphomeapi` and `pydeconz`, and in the Loxone world PyLoxone itself,
`ArtifexEt/Loxone-Home-Assistant` (MIT, 3 stars, a rewrite of the same idea) [S22] and
Dycon's AGPL "HomeAssistantLoxoneBridge" [S23].

**Weakness.** Python only. No reuse for Apple Home, Google Home or Node-RED users, but
those have their own Loxone paths (homebridge-loxone-proxy, matterbridge-loxone,
ioBroker.loxone, node-red-contrib-loxone [S24]).

### B. Same, but aimed at an official HA core integration

**What changes compared with A:**

- **Library.** The library must be open source, on PyPI, and "built and published in
  public CI" (Bronze rule `dependency-transparency`) [S19]. Requirements must be pinned
  exactly, and git requirements are refused [S18].
- **Quality scale.** All 20 Bronze rules apply: config flow with full test coverage,
  `has-entity-name`, `runtime-data`, `entity-unique-id`, `test-before-setup`,
  `unique-config-entry`, documentation of actions, triggers and removal, and so on [S19].
- **First PR.** Reviewers ask for a first PR with **one platform only** [S19]. Fifteen
  platforms means many PRs and months of review.
- **Custom actions.** Core review culture pushes back on actions that duplicate entity
  features or expose raw protocol access. `event_websocket_command` and
  `event_secured_websocket_command` (raw commands) would likely have to become a
  diagnostic-only path or be dropped. `sync_areas` is likely to be challenged; this is my
  inference from typical review, not a written rule.
- **History.** JoDehli's 2017 core PR #9706 stalled partly on exactly the "move the
  communication to a separate library" requirement [S25].

**HA features.** Everything in A, minus some freedom in custom actions and naming, plus:
discovery listed in the integration catalogue, brand assets, translations through Lokalise,
and the HA core team carrying API migrations (when HA changes an API, core integrations
are migrated by the person making the change). That last point is the largest long-term
maintenance benefit.

**Install and upgrade.** Best possible: no HACS, it ships with HA. Upgrade is tied to HA's
monthly release, which is slower for urgent fixes.

**Migration.** If core uses the domain `loxone`, a custom integration of the same domain
overrides it, so existing users can stay on HACS until core reaches parity. Config-entry
versions (the fork is at v5, upstream at v4) must be reconciled before core adopts the
schema. This one-way door already exists between fork and upstream.

**Verdict.** B is a *destination*, not a starting architecture. Done right, A makes B
cheap. B without A first would mean shipping fifteen platforms through review with
nothing for users in the meantime.

### C. External bridge (Go, Rust, TypeScript or C#) using MQTT Discovery

**How it works.** A daemon connects to the Miniserver and publishes HA discovery payloads
to `homeassistant/<component>/<object_id>/config`, or the newer *device-based* discovery
with a `cmps` map. It mirrors state to topics and subscribes to command topics. HA's
built-in `mqtt` integration creates the entities [S9]. Zigbee2MQTT, ESPHome (in MQTT mode)
and Tasmota work this way.

**What MQTT Discovery can express (verified against the current docs [S9, S10, S11]):**

- **33 components:** alarm control panel, binary sensor, button, camera, cover, climate,
  date, datetime, device tracker, device trigger, event, fan, humidifier, image, infrared,
  lawn mower, light, lock, notify, number, scene, select, sensor, siren, switch, update,
  tag, text, time, vacuum, valve, water heater.
- **Climate:** modes, presets, target low and high, the `action_topic` for `hvac_action`,
  humidity, fan and swing modes. This is enough for the IRC and IRCv2 controllers.
- **Light:** `effect_list` plus effect topics (LightControllerV2 moods as effects),
  `color_temp_kelvin`, RGB/XY/HS and brightness, in default, JSON or template schema.
- **Device registry:** identifiers, connections, manufacturer, model, `model_id`, HW/SW
  version, serial, `suggested_area`, `configuration_url` and `via_device`. Also
  `entity_category`, `default_entity_id` and `enabled_by_default`.
- **Other:** availability (with all/any/latest modes), `origin` metadata, and a
  `migrate_discovery` path.

**What it cannot express:**

- **No `media_player`** in the platform list. The AudioZone/AudioZoneV2 entities would be
  lost; the only workarounds are a mess of select, number and button entities.
- **No camera stream.** The `camera` component accepts image bytes only, so an intercom
  video stream cannot be represented.
- **No configuration UI owned by the bridge inside HA.** There is no per-integration config
  flow, options flow or reconfigure. Credentials, filters and options live in the bridge's
  own UI or YAML. MQTT *subentries* exist only for manually defined devices [S9].
- **No repairs, diagnostics download or system health** for the bridge. All of these move
  to the bridge's own web UI and logs.
- **No custom HA actions.** `quick_shade`, `sync_areas` and the raw command actions must
  become button, text or select entities, or raw `mqtt.publish` calls in automations.
- **No translation keys.** Entity names are literal strings in the payload, so they cannot
  follow the HA user's language. Only `device_class`-derived default names localise.
- **Areas are applied once.** `suggested_area` is used only at first registration; no
  later sync.
- **Unique IDs change.** All entities move to the `mqtt` platform with new unique IDs, so
  existing entity IDs, customisations and automation references do not migrate.

**Latency and reliability.** One extra hop through the broker: low single-digit
milliseconds on a LAN, which is negligible. Retained discovery and state survive HA
restarts. On the other hand, retained-topic garbage (stale entities after Loxone config
changes) is a known pain that the bridge must clean up with empty retained payloads.

**Install.** Needs a broker (Mosquitto app or container) and the bridge (app or
container). Easy on OS. Container users run two more containers.

**Maintenance.** The bridge plus the discovery-schema layer. The HA semantics (what a
LightControllerV2 *is* in HA terms) still have to be written, now as JSON payload
generators, without HA's entity base classes and without the `hass` test fixture.

**Testability.** The bridge can be unit-tested. End-to-end needs a broker and HA. HA
updates can change MQTT schema behaviour silently for you.

**Security.** Every state, including any you forget to redact (the fork redacts
`lastcode`/`lasttag` NFC credentials), is published to a broker that many other clients
read. Broker ACLs become part of the threat model.

**Precedent in the Loxone world:**

- LoxBerry MQTT Gateway, `node-lox-mqtt-gateway` (2017), `loxone2mqtt` (2017) and
  `loxMqttRelay` (Rust and Python, MIT, 17 stars, active Aug 2026) [S26, S27].
- None of these is a full HA discovery bridge. `loxMqttRelay` relays topics; it does not
  emit HA discovery (its README does not mention it).

**Language choice inside C.** TypeScript has the most active libraries:

- `loxone-ts-api` (MIT, active Sep 2026, token auth, AES, typed binary events);
- `@smarteon/loxone-client` (BSD-3, Kotlin multiplatform with JS output);
- `loxone-ts-client` (Oct 2026, 0 stars).

Rust has `loxwebsocket` (crate 0.3.1, Oct 2026, protocol "V17.0", explicitly unstable
0.x API). Go has `XciD/loxone-ws` (MIT, 8 stars, "beta", Travis-era). C# has Loxone's
**official** `LxCommunicator.NET` (NuGet, .NET 6/Standard 2.0), which is the only
vendor-maintained library besides the JavaScript `lxcommunicator` (last npm release 2020)
[S13, S24, S28, S29].

### D. External Matter bridge (matter.js, connectedhomeip or rs-matter)

**How it works.** A bridge exposes an Aggregator endpoint with one bridged endpoint per
Loxone control. HA's `matter` integration (via the Matter Server app) commissions it like
any bridge. So do Apple Home and Google Home.

**Coverage.** HA's Matter integration has these platforms: binary_sensor, button, camera,
climate, cover, event, fan, light, lock, number, select, sensor, siren, switch, update,
vacuum, valve, water_heater [S17]. Mapping Loxone onto those:

| Loxone control | Matter device type | Status in HA |
|---|---|---|
| Switch, Pushbutton | On/Off Plug-in Unit or Light | good |
| Dimmer, ColorPickerV2, LightControllerV2 circuits | Dimmable, CT or Extended Color Light | good |
| LCV2 moods | Mode Select becomes a `select` | changes semantics (not a light effect) |
| Jalousie, Window, Gate | Window Covering, Closure (1.5) | position works; Loxone "shade" and "automatic" modes are lost |
| IRC / IRCv2 | Thermostat | Matter "Auto" is HA `heat_cool`, which does not match Loxone's schedule modes [S30] |
| Ventilation | Fan | partial |
| Analog/digital InfoOnly | Temperature, humidity, contact, occupancy sensors | partial: generic analogs have no device type |
| Meter | Electrical Power/Energy Measurement | possible (Matter 1.3+); HA support not verified for bridged meters |
| Alarm, SmokeAlarm | none for an alarm panel; Smoke/CO alarm for smoke | **alarm_control_panel lost** |
| AudioZone | Speaker exists, but HA Matter has no `media_player` platform | **lost** |
| Intercom | Camera/doorbell (Matter 1.5) | HA camera support is new; unclear for bridges |
| TextInput, PresenceDetector settings, scenes, custom actions | none | **lost** |

Areas, translations, repairs, diagnostics, options and custom actions are all absent.
Entity names come from `NodeLabel` and endpoint labels.

**Limits.** Apple Home caps a bridge at about 150 accessories [S31], and HomeKit-derived
controllers apply similar limits. Loxone's own Matter test found "heavy network
congestion" [S1, S2]. Large Loxone installations often have several hundred controls.

**Precedent.**

- `matterbridge-loxone` (TypeScript, MIT, 6 stars, active, built on `loxone-ts-api`)
  maps lights, switches, sensors, shading, radio buttons and AC [S32].
- 1Home Server is a commercial product doing the same.
- Loxone's own experimental bridge has 7 block types [S1].

**Verdict.** Valuable for *Apple and Google* users. For HA it is a lossy translation
through a standard designed for lowest-common-denominator devices. It would be a feature
*on top of* a good library, not the integration.

### E. Supervisor app (formerly "add-on") running a bridge, plus a thin integration

HA renamed add-ons to "apps" in 2026.2 [S33]. The pattern is a long-running server (any
language) with a versioned websocket API, and a Python core integration that is a thin
client using a small Python client library from PyPI. Examples:

- `zwave_js` requires `zwave-js-server-python` and talks to the Node `zwave-js-server`;
- `matter` talks to the matter.js server;
- `music_assistant` requires `music-assistant-client` [S15, S16, S17].

**Why HA chose it for Z-Wave JS, Matter and Music Assistant:**

1. **Hardware and network ownership.** The Z-Wave stick and the Matter fabric/Thread state
   must persist across HA restarts. Z-Wave "keeps running between Home Assistant
   restarts", and other consumers (Node-RED, MQTT) can share it [S14].
2. **The best implementation is not in Python.** The native CHIP SDK needed a dedicated
   `chip-wheels` build project per platform. The 2026 move to matter.js (TypeScript)
   removed native dependencies and generates cluster models from the spec [S15, S16]. The
   Python server was archived on 2026-06-23 and replaced by `matterjs-server` behind the
   **same websocket API**. This shows the decoupling paid off: HA swapped the server's
   language without touching the integration.
3. **Heavy or long-running workloads.** Music Assistant does audio streaming and library
   indexing that should not run in HA's event loop.

**Does it fit Loxone?**

- (1) **No.** The Miniserver is the stateful hub; the websocket is a client connection,
  and reconnecting after an HA restart costs one structure-file download.
- (2) **No.** The protocol is small: the whole fork library, including a CLI and web view,
  is about 4,000 lines of Python. Python handles AES/RSA through `pycryptodome` and binary
  parsing through `struct` without native-build pain.
- (3) **No.** Event rates from a Miniserver are tiny compared with HA's capacity. This is
  my inference; no published benchmark was found.
- **The one real advantage:** multiple consumers sharing one Miniserver connection
  (Miniservers limit concurrent websocket clients), and a server process that could also
  offer MQTT or Matter outputs.

**HA features.** Same as A (the thin integration is a normal integration). But the thin
integration still has to contain the whole entity-mapping layer: `zwave_js`'s discovery
schemas live in Python in core. So E *adds* a second codebase and a versioned schema
between them, and does not remove the hardest part.

**Install.** One click on HA OS (app plus integration, auto-discovered via the hassio
discovery mechanism that Z-Wave JS and Matter use). Container users must run the server
container themselves; the Matter integration documents the app on OS as "the only
supported option" [S17]. With the app, Supervised and Core users depend on Supervisor.

**Maintenance.** Two languages if the server is not Python, two release trains, and
API-schema versioning (Z-Wave JS carries `schemaVersion` negotiation for this reason).
This is a heavy burden for a team of one or two people.

**Testability.** Good per component. End-to-end needs the server running in CI.

**Security.** An extra listening websocket on the host network (Z-Wave JS server binds
3000). Needs authentication or a bind restricted to the Supervisor network.

### F. Loxone's own newer interfaces (verified status, October 2026)

| Interface | Status | Usable as the HA backbone? |
|---|---|---|
| **Matter** | Experimental since Config 14.4 beta (2023). The Miniserver acts as a *bridge*, not a controller. 7 blocks: Switch, Jalousie, Light, Ventilation, Window, Gate (as Door Lock), IRC (as Thermostat). Loxone advises against "active customer or vital installations" because of network congestion, and offers no support [S1, S2]. I found no 2026 evidence of certification. | No. Too few types, unsupported. |
| **MQTT (native)** | Config 15.3.12.2 (Dec 2024). Network periphery, one broker, **16 subscriptions / 16 publishes, "no real time communication"**, Gen 2 only [S3]. Each topic is wired by hand in Loxone Config. | No. It is for sending a few values, not mirroring a building. |
| **HomeKit** | Gen 2, firmware 12.2.12.1+, up to 149 objects, about 10 block types (Lighting Controller, Automatic Blinds, IRC, Ventilation, Switch, Stairwell, Multifunction switch, Virtual inputs, Audio on/off, Scenes) [S4]. HA's `homekit_controller` could pair it, but HomeKit allows **one controller only**, so the user would have to drop Apple Home. | A zero-code fallback for small setups; poor fidelity. |
| **MCP Server** | Config 17.1 (June 2026), Gen 2, network periphery plugin. Reached as streamable HTTP at `connect.loxonecloud.com/<serial>/mcp` with OAuth 2.1, according to a third-party proxy's docs. Tools such as `control_find`, `control_command`, `control_state`, `control_history` and `code_run`. `control_state` fills only from deltas, with no initial snapshot [S5, S6]. Loxone's own KB page returned 403 to my fetch, so the local-endpoint question is not settled. | No. It is AI tool-calling, request/response, Gen 2 only and cloud-relayed. HA already has its own MCP and Assist; a better use is the reverse direction. |
| **REST/OpenAPI** | None official. The `/jdev/sps/io/...` HTTP GET API exists (polling, basic auth). The mr-manuel OpenAPI is community reverse-engineering [S7]. | No push, so no. |
| **Official HA integration** | None. No Loxone announcement found [S25]. | n/a |

The vendor-maintained artefacts that matter are the **protocol PDF** (updated 2026-04
for 17.0) and the structure-file document [S12], plus `LxCommunicator.NET` and
`lxcommunicator` (JavaScript, stale) [S13, S24]. The protocol is still the only complete,
supported, push-capable interface, and it is stable enough that a 2017-era library design
(PyLoxone) still works on Config 17.

### G. (Extra) Variants I considered and rejected

- **Rust core with PyO3 bindings.** HA builds wheels (musllinux, amd64/aarch64) only for
  *core* requirements. A custom integration that requires a compiled package must ship
  its own wheels for every HA platform, or users hit build failures on install. No
  performance need justifies it. `loxwebsocket` (PyPI 0.6.0 by Jakob Gliwa, Cython-built,
  placeholder repository URLs in its metadata) shows the pattern exists, but at hobby
  maturity [S34].
- **Node-RED or ioBroker as the hub.** These are established Loxone paths
  (`ioBroker.loxone` 4.0.2, March 2026) but push HA users into a second automation
  platform.
- **Bundled binary in HA core** (as HA did with go2rtc, a Go binary, in 2024.11). This is
  precedent that HA *can* ship non-Python helpers, but it was justified by WebRTC
  complexity that Python could not match. Loxone has no such need.

---

## 3. Existing protocol libraries

| Language | Package | Licence | Last activity | Maturity notes |
|---|---|---|---|---|
| Python | **fork-embedded `pyloxone_api`** | Apache-2.0 | 2026-10 | About 4,000 lines; live-tested; not on PyPI |
| Python | `pyloxone-api` (JoDehli) | Apache-2.0 | 2021 (repo archived 2023) | Dead; the name is a candidate to revive with upstream's consent |
| Python | `loxwebsocket` 0.6.0 | unstated | 2026-07 | Cython plus aiohttp/orjson; placeholder project URLs; 5 releases |
| Python | `loxone-api` 0.1.25 | unstated | 2025-12 | aiohttp; no repository link; 19 releases |
| TypeScript | `loxone-ts-api` 2.1.1 (andrasg) | MIT | 2026-09 | Token auth, AES Gen 1/2, typed events, reconnect; based on node-lox-ws-api; 7 stars |
| TypeScript | `@smarteon/loxone-client` 1.0.4 | BSD-3 | 2026-07 | Kotlin multiplatform output; same vendor as `loxone-java` (26 stars, active) |
| TypeScript | `loxone-ts-client` 0.3.0 | MIT | 2026-10-27 | Brand new, 0 stars |
| JavaScript | `node-lox-ws-api` 0.4.5 | MIT | 2020 | Ancestor of most JavaScript work; stale |
| JavaScript | `lxcommunicator` 1.1.1 (**Loxone official**) | MIT | 2020 | Stale |
| C# | `LxCommunicator` (**Loxone official**), `Loxone.Net` | MIT-style | maintained | Only active vendor library |
| Rust | `loxwebsocket` crate 0.3.1 | MIT | 2026-10 | Tokio and rustls; "0.x may break on minor"; 0 stars |
| Rust | `avrabe/mcp-loxone` | MIT/Apache | 2026-06 | An MCP server, not a library; 37 stars |
| Go | `XciD/loxone-ws` | MIT | old (Travis CI) | Beta, 8 stars |
| Java | `Smarteon/loxone-java`, openHAB Loxone binding | BSD-3 / EPL | active | The openHAB binding is the most battle-tested non-Python implementation |

**Takeaway.** No library in any language is clearly more mature than the fork's own.
Switching language would mean adopting a 0-30-star library or rewriting. The fork's
Python library, published properly, would arguably be the most-tested Loxone client on
PyPI (1,283 tests and 91 % coverage at integration level).

---

## 4. Weighted decision matrix

Scores run from 1 (poor) to 5 (best). The weights reflect the owner's situation: a small
team, an existing user base of about 900+ installations, and HA as the primary target.

| Criterion | Weight | A: HACS + PyPI lib | B: core | C: MQTT bridge | D: Matter bridge | E: app + thin integration | F: Loxone native (HomeKit/Matter/MCP) |
|---|---:|---:|---:|---:|---:|---:|---:|
| HA feature fidelity (entity types, config flow, repairs, diagnostics, actions, translations, energy, Assist) | 25 | 5 | 4 | 2 | 1 | 5 | 1 |
| Install and upgrade for OS and Container users | 15 | 5 | 5 | 3 | 2 | 3 | 4 |
| Maintenance burden for one or two maintainers | 15 | 4 | 3 | 3 | 2 | 2 | 5 |
| Testability (real `hass`, CI, recorded frames) | 10 | 5 | 5 | 3 | 2 | 4 | 1 |
| Latency and reliability | 10 | 4 | 4 | 4 | 3 | 4 | 3 |
| Security | 5 | 4 | 5 | 3 | 4 | 3 | 3 |
| Reach and precedent (non-HA consumers, upstream collaboration, community norms) | 10 | 3 | 4 | 5 | 5 | 4 | 3 |
| Migration cost for existing users (domain, unique_ids, entity IDs) | 10 | 5 | 3 | 1 | 1 | 4 | 1 |
| **Weighted total (out of 500)** | 100 | **450** | **405** | **285** | **215** | **375** | **255** |
| **Normalised (out of 5)** | | **4.50** | **4.05** | **2.85** | **2.15** | **3.75** | **2.55** |

Notes on the scoring:

- **B scores lower than A** on fidelity (core review constrains raw-command actions),
  maintenance (review latency, monthly release coupling) and migration (v4/v5
  reconciliation, domain hand-over). Its install, security and long-term upkeep are better.
  It ranks this low only as a *starting point*; as the end state of A it is the best
  outcome.
- **F's maintenance score of 5** reflects "no code", not quality. It fails every other
  criterion.
- **Sensitivity.**
  - Raising "Reach" to 25 and cutting fidelity to 10: C rises to about 3.4 and E to about
    3.8, while A still leads with about 4.1.
  - Only if Apple and Google users become *the* goal does D overtake A, and then D sits on
    top of A's library, not in place of it.

---

## 5. Recommendation

### Recommended: A, built to be B-ready

1. **Split the library out** of `custom_components/loxone/pyloxone_api` into its own
   repository and PyPI package (Apache-2.0, released from public CI with trusted
   publishing). This satisfies Bronze `dependency-transparency` from day one [S19].
   - Coordinate the name with JoDehli (`pyloxone-api` is his archived package), in line
     with the fork's collaboration strategy.
   - Pin it exactly in `manifest.json`.
2. **Layer the library:**
   - **(a)** A *sans-I/O protocol core*: framing, binary event tables, encryption,
     token/JWT state machine, command encoding. Pure functions, tested with recorded
     frames.
   - **(b)** An asyncio transport (websockets or aiohttp, with reconnect and keepalive).
   - **(c)** A **typed control model** generated from the structure file: one class per
     Loxone control type with typed states and typed command builders. The Structure File
     document and the mr-manuel OpenAPI are cross-check sources.

   The doubtful semantics the fork already isolates (`lcv2_is_on`,
   `digital_value_is_on`, temperature units) belong in (c) as named, documented,
   unit-tested functions. Upstream, other HA forks and future adapters can then share the
   *semantics*, not just the socket.
3. **Keep the integration thin over (c),** and track the Bronze, Silver and Gold rules as
   a checklist (`quality_scale.yaml` in the repository) so that a core submission later is
   a packaging exercise. Keep the existing `loxone` domain, `unique_id` scheme and
   config-entry v5, so existing users see no change.
4. **Optional later adapters** reuse (b) and (c) in **Python**:
   - a small `loxone2mqtt` daemon that emits HA Discovery for users who want MQTT or
     non-HA consumers;
   - or a matter.js bridge fed by a tiny websocket façade, if Apple and Google exposure is
     wanted.

   Neither is needed for HA users. Both become cheap once the typed model exists.

### Runner-up: E (Supervisor app plus thin integration)

Choose E only if one of these becomes true:

- **(i)** several consumers must share one Miniserver session;
- **(ii)** a non-Python implementation proves materially better, as matter.js did for
  Matter;
- **(iii)** the owner wants one bridge serving HA, MQTT and Matter.

E keeps full HA fidelity and the domain and unique_ids. It costs a second release train,
a schema-versioned API, and a worse Container story. If E is ever chosen, the matter.js
history argues for **defining the websocket API first and writing the first server in
Python** on the same library. That allows a later language swap without touching HA.

### Not recommended

- **C (MQTT) as the primary path.** It loses media_player, translations, repairs,
  diagnostics and custom actions, and it breaks every existing entity ID.
- **D (Matter).** Lossy, and a 150-accessory ceiling on Apple.
- **F (relying on Loxone's native interfaces).** Experimental or hand-wired, Gen 2 only,
  and not designed for full mirroring.
- **Rewriting the protocol in another language for the HA path.** No mature target
  library exists, and HA's in-process model is Python.

### Open questions for the other streams

- Confirm whether Loxone's MCP server is reachable locally (without the cloud relay).
  Loxone's KB page blocked automated fetches.
- Measure peak event rates on a large live installation. This needs owner consent,
  because this stream did not touch live devices.
- Agree the library name and ownership with upstream before publishing to PyPI.

---

## Sources

- [S1] Loxone blog, "Experimental integration of the Matter Standard":
  https://www.loxone.com/enen/blog/experimental-integration-of-matter/ (403 to fetch;
  content via S2 and search snippets)
- [S2] matter-smarthome.de, "Loxone is Experimenting with Matter" (2023-09-03):
  https://matter-smarthome.de/en/development/loxone-is-experimenting-with-matter/ ;
  smartapfel.com beta article
- [S3] Loxone KB "MQTT": https://www.loxone.com/enus/kb/mqtt/ ; devicebase changelog
  "Added MQTT client integration" (Config 15.3.12.2, 2024-12-04):
  https://devicebase.net/en/loxone-config/updates/added-mqtt-client-integration/5ik
- [S4] Loxone KB "HomeKit": https://www.loxone.com/enen/kb/homekit/ (via search
  snippets); HA HomeKit Device: https://www.home-assistant.io/integrations/homekit_controller/
- [S5] Loxone "Config & App 17.1: AI, LOXONE radio & more" (2026-06-30):
  https://www.loxone.com/enen/blog/config-app-17-1/ ; KB "MCP Server":
  https://www.loxone.com/enen/kb/mcp-server/
- [S6] ivantichy/loxone-mcp-proxy README (native MCP endpoint, OAuth 2.1, cloud relay,
  tools, delta-only state): https://github.com/ivantichy/loxone-mcp-proxy
- [S7] mr-manuel/Loxone_api_documentation:
  https://github.com/mr-manuel/Loxone_api_documentation ;
  https://mr-manuel.github.io/Loxone_api_documentation/
- [S8] JoDehli/PyLoxone issue #525 (AudioZoneV2): https://github.com/JoDehli/PyLoxone/issues/525
- [S9] HA MQTT integration docs (discovery, device-based discovery, platforms):
  https://www.home-assistant.io/integrations/mqtt/ (source:
  home-assistant.io `source/_integrations/mqtt.markdown`)
- [S10] HA MQTT Climate: https://www.home-assistant.io/integrations/climate.mqtt/
- [S11] HA MQTT Light: https://www.home-assistant.io/integrations/light.mqtt/
- [S12] Loxone, "Communicating with the Miniserver" (2025-06-03 version, and a 2026-04
  version for 17.0): https://www.loxone.com/wp-content/uploads/datasheets/CommunicatingWithMiniserver.pdf ;
  https://www.loxone.com/enen/wp-content/uploads/sites/3/2026/04/1700_Communicating-with-the-Miniserver.pdf
- [S13] Loxone/LxCommunicator.NET: https://github.com/Loxone/LxCommunicator.NET ; NuGet
  https://www.nuget.org/packages/LxCommunicator
- [S14] HA community, Z-Wave JS architecture overview:
  https://community.home-assistant.io/t/zwave-home-assistant-overview/277253
- [S15] XDA, "Home Assistant quietly rewrote its Matter server from Python to TypeScript":
  https://www.xda-developers.com/home-assistant-quietly-rewrote-its-matter-server-from-python-to-typescript-heres-what-changed/
- [S16] Smart Home Field Guide, "HA Matter Server 9.0":
  https://smarthomefieldguide.com/blog/ha-matter-server-9-matterjs-rewrite/ ;
  matter-js/python-matter-server (archived 2026-06-23); matter-js/matterjs-server
- [S17] HA Matter docs: https://www.home-assistant.io/integrations/matter/ ;
  home-assistant/core `homeassistant/components/matter/` platform files; `zwave_js` and
  `music_assistant` manifests (requirements `zwave-js-server-python`,
  `music-assistant-client`)
- [S18] HA developer docs, integration manifest (requirements):
  https://contributors.home-assistant.io/core/integrations/manifest/
- [S19] HA integration quality scale and rules (Bronze list, dependency-transparency;
  one-platform first PR): https://contributors.home-assistant.io/core/quality-scale/rules/ ;
  https://contributors.home-assistant.io/core/quality-scale/
- [S20] HA analytics (2026-10-28): https://analytics.home-assistant.io/data.json ;
  https://analytics.home-assistant.io/custom_integrations.json
- [S21] HA blog, "Deprecating Core and Supervised installation methods, and 32-bit
  systems" (2025-05-22):
  https://www.home-assistant.io/blog/2025/05/22/deprecating-core-and-supervised-installation-methods-and-32-bit-systems/
- [S22] ArtifexEt/Loxone-Home-Assistant: https://github.com/ArtifexEt/Loxone-Home-Assistant
- [S23] Dycon HomeAssistantLoxoneBridge:
  https://github.com/Dycon-Technologies-GmbH-Co-KG/HomeAssistantLoxoneBridge
- [S24] npm registry search "loxone" (versions and dates as of 2026-10-28):
  https://registry.npmjs.org/-/v1/search?text=loxone
- [S25] HA core PR #9706 "Added Loxone platform" (2017): https://github.com/home-assistant/core/pull/9706 ;
  LoxWiki "Home Assistant - Loxone integration"
- [S26] Jakob-Gliwa/loxMqttRelay: https://github.com/Jakob-Gliwa/loxMqttRelay
- [S27] alladdin/node-lox-mqtt-gateway: https://github.com/alladdin/node-lox-mqtt-gateway ;
  LoxBerry MQTT Gateway: https://wiki.loxberry.de/plugins/mqtt_gateway/start
- [S28] Jakob-Gliwa/loxwebsocketclient-rs (crate `loxwebsocket`):
  https://github.com/Jakob-Gliwa/loxwebsocketclient-rs ; crates.io search "loxone"
- [S29] XciD/loxone-ws (Go): https://github.com/XciD/loxone-ws ; andrasg/loxone-ts-api:
  https://github.com/andrasg/loxone-ts-api ; Smarteon/loxone-java and loxone-client-kotlin
- [S30] Home-Assistant-Matter-Hub, supported device types (Matter "Auto" versus HA
  heat_cool): https://t0bst4r.github.io/home-assistant-matter-hub/supported-device-types/
- [S31] Matterbridge README (150-accessory Apple Home bridge limit):
  https://matterbridge.io/README.html
- [S32] andrasg/matterbridge-loxone: https://github.com/andrasg/matterbridge-loxone
- [S33] HA 2026.2 release (add-ons renamed apps):
  https://www.home-assistant.io/blog/2026/02/04/release-20262/
- [S34] PyPI JSON API for `loxwebsocket`, `loxone-api`, `pyloxone-api`,
  `loxone-mcp-server` (queried 2026-10-28): https://pypi.org/pypi/<name>/json
