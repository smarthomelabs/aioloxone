# 05 - What users need, and how the competition does it

Research stream 5 of 6 for the Loxone / Home Assistant rework.
Date: 2026-10-28. Sources: the GitHub CLI (read-only), the Home Assistant analytics
endpoint, web search and web pages. Nothing was posted anywhere and no device was contacted.

Method notes:

- All 362 issues, 126 PRs and 44 discussions of `JoDehli/PyLoxone` were pulled through `gh`
  (issue numbers and PR numbers share one sequence, which ends at #535). `alxzndr/PyLoxone`
  has **0 issues** (1 star, 0 forks), so the fork has no public user voice yet.
- Themes were assigned by title keyword, first match wins, then checked by hand against the
  most commented threads. Counts are therefore approximate (about +/- 10 %), but the ranking
  is stable under every rule order tried.
- loxforum.com returns HTTP 403 to automated fetches; its threads are cited from search
  snippets only. A Reddit search turned up no relevant r/homeassistant or r/loxone threads,
  so Reddit is effectively absent from the evidence.

---

## 1. The numbers in one table

| Metric | Value | Source |
|---|---|---|
| Upstream stars / forks | 316 / 89 | `gh repo view JoDehli/PyLoxone` |
| Upstream age | created 2017-10-31 | same |
| Upstream issues | 362 (349 closed, 13 open) | `gh issue list --state all` |
| Upstream PRs | 126 (64 merged, 58 closed unmerged, 4 open) | `gh pr list --state all` |
| Upstream discussions | 44 | GraphQL |
| Upstream releases | 48; 26 of them since 2025-11-16 (0.9.0 to 0.10.2) | releases API |
| Commits by JoDehli | 635 of about 715 (89 %); next is gigatexel at 35 | contributors API |
| Opt-in installs reporting domain `loxone` | **908**, rank 310 of 5,918 custom integrations | [analytics custom_integrations.json](https://analytics.home-assistant.io/custom_integrations.json) |
| Versions behind that 908 | 0.10.1: 226, 0.10.2: 208, 0.9.22: 117, 0.9.24: 103, older 0.9.x: about 170, 0.8.x and older: about 60, smartmacherei 1.7.x/1.8.x: 18, LOXHome-IO 0.11.3: 1, PyLoxoneExtended: 1 | same |
| Fork `alxzndr/PyLoxone` 1.0.x installs | 0 reported (the fork's own 0.10.x numbers collide with upstream's) | same |

The analytics count is only the installations that opted in to usage analytics, so the real
user base is a multiple of 908 (typical HA opt-in ratios suggest several thousand). Every
fork that keeps the `loxone` domain reports into the same bucket, which is itself a finding:
the user base is already split across at least four codebases under one name.

About 48 % of reporting installs run a release less than three weeks old (0.10.1 or 0.10.2).
Users update quickly, which works for shipping fixes and against stability: a bad release
reaches half the base within days (see the regression evidence in 2.3).

---

## 2. Upstream issues and PRs, clustered

### 2.1 Theme counts

Non-overlapping, first-match classification of all 362 issues (comments = total comments in
the theme, a proxy for pain):

| # | Theme | Issues | Open | Comments | Trend |
|---|---|---|---|---|---|
| 1 | Connection / reconnect / lost or stale state | 54 | 1 | **501** | every year since 2019; peaks 2023 (16), 2025 (10) |
| 2 | Install / setup / config flow / "error setting up entry" | 41 | 0 | 243 | falling since 2022 |
| 3 | HA-core compatibility, deprecations, blocking calls, `websockets` pin | 35 | 1 | 166 | peak 2024 (14) |
| 4 | Buttons, virtual inputs, switches, text inputs | 34 | 1 | 218 | steady; peak 2024 (11) |
| 5 | Lights (LightControllerV2, dimmers, RGBW, moods, scenes) | 34 | 0 | **277** | steady |
| 6 | Sensors: units, precision, device_class, state_class | 34 | 2 | 195 | steady |
| 7 | Unclassifiable (empty titles, "Help!", "Not working?") | 32 | 0 | 209 | |
| 8 | Climate / HVAC (IRC, IRCv2, AC control, ventilation) | 19 | 2 | 108 | rising |
| 9 | Auth / TLS / cloud DNS / 401 | 15 | 0 | 100 | rising: 9 of 15 since 2025 |
| 10 | Covers, gates, windows | 13 | 1 | 55 | steady |
| 11 | Entity discovery, devices, naming | 13 | 0 | 105 | |
| 12 | Alarm, NFC Code Touch, secured commands | 12 | 2 | 41 | |
| 13 | Performance / event flood / latency | 8 | 0 | 35 | |
| 14 | Energy / meters / wallbox | 6 | 0 | 31 | |
| 15 | Intercom | 6 | 1 | 24 | |
| 16 | Audio (AudioZoneV2, Audioserver) | 4 | 2 | 27 | new in 2026 |
| 17 | Several Miniservers | 2 | 0 | 11 | |

Two cross-cutting counts matter more than any single theme:

- **60 of 362 issue titles (17 %) describe a regression**: "since update", "after upgrade to",
  "no longer", "broken", a version number. Examples: #109 "updated 0.3.9 in hassio 2022.3.3
  and stop working" (30 comments), #229 "Dimmer lights are broken after update to 0.6.0",
  #378 "Pyloxone 0.7.3: Connection between Home Assistant and Loxone drops" (46),
  #441 "Wrong states since 0.9.0" (33), #437 "push button stopped working when upgrading from
  0.9.0 to 0.9.1", #438 "401 error since 0.9.0", #490 "Update from 0.9.10 to 0.9.14 causes
  SyntaxError", #527 "Connection fails during startup after 0.10.0".
- **10 issues are triggered by Miniserver firmware or hardware generation** (#134, #147,
  #169, #175, #226, #234, #301, #467, #498, #83). Users update Loxone Config independently of
  HA, and the integration has no compatibility matrix.

### 2.2 The most discussed threads

| Issue | Comments | Title | Root cause / outcome |
|---|---|---|---|
| #397 | 57 | "PyLoxone stops working after some time (Task exception was never retrieved)" | `ConnectionResetError` not handled; "should be solved in the newest release" |
| #378 | 46 | "Pyloxone 0.7.3: Connection between Home Assistant and Loxone drops" | `websockets` library update; fixed in 0.8.0 |
| #178 | 36 | "Does not enable new devices or entities even after reload" | unsupported block types silently dropped (EIB shading) |
| #58 | 36 | "Error on connection to PyLoxone" | 2021 auth/connection |
| #441 | 33 | "Wrong states since 0.9.0" | missed state updates after the API rewrite; workaround: downgrade to 0.8.1 |
| #296 | 31 | "Only current temperature on IRC2?" | feature removed in a rewrite; users asked for a fork "with this enabled" |
| #256 | 31 | "Error doing job: Task exception was never retrieved" | unhandled task exceptions |
| #109 | 30 | "updated 0.3.9 in hassio 2022.3.3 and stop working" | HA core change |
| #83 | 30 | "Local only access for the gen2 miniserver" | docs told Gen2 users to go through `dns.loxonecloud.com` |
| #164 | 29 | "Device_class missing on sensors" | energy dashboard and statistics unusable |
| #174 | 28 | "Number of digits in analog sensors" | Loxone format string ignored |
| #387 | 27 | "HA can't turn off Loxone lights" | turned out to be a duplicate IP |
| #131 | 22 | "Lights automatically switching scenes after turn-on" | LCV2 on/off semantics |
| #200 | 21 | "Feature Request: Option to invert binary sensors" | |
| #100 | 21 | "Not possible to set brightness and color for a light from HA to Loxone" | |
| #299 | 19 | "PushButton sends timestamp as state for both pressed and unpressed" | wontfix |
| #294 | 19 | "Virtual buttons in pyLoxone never triggered" | |

Seven of the top ten are about the connection staying up and the states being right. Users
forgive missing features. A lost connection or a wrong state is what makes them write
30-comment threads.

### 2.3 Recurring pain, in the users' words

1. **"Works for hours, then silently stops."** #27, #48, #59, #155, #162, #221, #224 "Entities
   not updated after connection to Miniserver is dropped", #360 "keepalive ping timeout",
   #377 "communication stops after first interaction", #378, #397, #436, #457, #486, #487
   "Miniserver becomes unreachable on HA reboot; only recovers on power cycle". On the HA
   forum a user documented an automation that detects stale sensors and reloads the
   integration as a workaround ([HA forum, 2023](https://community.home-assistant.io/t/loxone-and-home-assistant/63246?page=3)).
   A 2026 report pins one cause precisely: #532 "Keepalive response swallows the next
   value-states message (state updates lost)", still open.
2. **Wrong state after reconnect or Miniserver restart.** #42 "Sensor values drop to 0 when
   restarting HA", #441, #475 "entities briefly change to `on` after Miniserver restart"
   ("can trigger automations and switch real devices incorrectly"), #491 multiple instances
   cross-wired. This is a safety issue (#475 involves an irrigation valve).
3. **Every HA release can break it.** 35 compatibility issues: TEMP_CELSIUS removal (#154),
   blocking calls in the event loop (#277, #288, #302, #328, #329), `websockets` pins (#334,
   #371, #521), async_forward_entry_setup (#307), HA 2025.8 (#420), Python 3.14 (#483/#484).
   The maintainer even opened #318 "Do not report any deprecated warnings from Home
   Assistant as bug".
4. **New Loxone objects do not appear.** #159, #178, #212, #216, #293, #396 "New Virtual
   Inputs do not show up", #422, #465 "No new Buttons", discussion #315 "After every config
   change in Loxone, I need to restart HA". Users expect a Loxone Config save to flow through.
5. **Pushbuttons and virtual inputs are confusing.** #53, #146, #241, #266, #281 "On initial
   setup all button show as on/off switches" (wontfix), #294, #299 (wontfix), #343, #382
   "Button triggers pressed automation on miniserver program reload", #392, #437. Upstream's
   own README "Known Limitations": "Pushbuttons are stateless. They can not be used to
   reliably trigger automations." The LoxWiki page repeats "pushbuttons are not supported"
   ([LoxWiki](https://loxwiki.atlassian.net/wiki/spaces/LOXEN/pages/1956315184/Home+Assistant+%3C-%3E+Loxone+integration)).
6. **Sensor metadata is wrong.** #46, #64 "Not happy with automatic units", #80, #89, #164,
   #174, #180, #181, #306 "state_class removed for all humidity sensors", #359 "Double
   temperature unit conversion", #402 "Device_Class missing" (open, the only open issue with
   reactions besides #466), #481, #492. Discussion #473 is an RFC on "heuristics vs
   customization". The energy dashboard depends on getting this right.
7. **Lights do the unexpected.** #20, #130 "Toggling instead sending ON", #131, #193, #229,
   #274 "Can no longer set color temperature on RGBW lights", #317, #387, #414, #426
   "Controlling more than 2 lights at a time unreliable", #511.
8. **Rewrites remove features.** #296 (IRC2 modes removed), #34 "Scenes disappeared after
   update to 0.25", #51, #229, #255, #441, #437. Users downgrade and ask for pinned versions.

### 2.4 Long-standing feature requests

| Request | Issues | Age | Status upstream |
|---|---|---|---|
| Official / core HA integration | #23 (11 comments, 2 reactions), #18, #8 | since 2019-2020 | not pursued |
| Local-only Gen2 access, no cloud DNS | #83 (30), #104, #112, #445 "Disable HTTPS self-signed verification" | 2021 to 2025 | partly: TLS-verify option merged 2026-07 (#502) |
| Full climate control (IRC, IRCv2 modes, AC, ventilation) | #24, #113, #141, #161, #217, #239 (wontfix), #296, #365, #398 (open since 2025-06), #534 (open) | 2020 to now | piecemeal |
| Intercom (V1 and V2) with video | #102, #186, #254, #271, #390, #466 (open) | 2022 to now | V2 still open |
| Audio as media players, now-playing, TTS | #105 (2022), #346, #523 (15 comments), #525 | 2022 to now | maintainer has no Audioserver; suggested a separate integration |
| Memory flags, status blocks, text values without a visualisation block | #82, #357, #529 (open), discussion #322 | 2021 to now | open |
| HA to Loxone data flow (send values back) | #125, #202, #231, discussions #349, #374, #458 | 2022 to now | only by service call to a virtual input |
| Several Miniservers | #403 (wontfix: "I would need a second mini server"), #491 | 2025 to 2026 | fixed by an outside PR (#499) |
| Invert binary sensors | #138, #200 (21) | 2022 to 2023 | closed |
| Room in entity id / area mapping | #232, discussion #510 RFC | 2024 to 2026 | |
| Presence sensor illuminance and noise | #461 (open), discussion #311 | 2024 to 2026 | open |
| NFC Code Touch authentication events | #253 (17) | 2024 | closed |
| Air devices (window/door sensors, valves, handles) | #421 (13), #431, #520, discussion #451 | 2025 to 2026 | partial |
| WindowMonitor | #524 (open, in progress) | 2026 | |
| Night alarm | #323 (open since 2024-11) | 2024 | open |

### 2.5 What the PRs tell us

- 126 PRs from about 45 authors, but only 64 merged; 58 closed unmerged (46 %). gigatexel
  alone opened 19, of which 6 merged; several closed as "Code cleanup", "Reload integration
  from UI", "Integrate VI's that are not configured as DI". Outside contributions are welcome
  in words but often end up reimplemented by the maintainer (#350 -> #353, #285/#287 -> #286).
- Outside PRs fixed some of the hardest bugs: multi-instance cross-wiring (#499), non-ASCII
  Basic Auth (#507), TLS verification (#502), config-entry migration (#503), LL control
  characters (#519), keepalive body read (#533, closed).
- #526 (alxzndr, test harness and CI) is open; upstream had about 69 tests before it.
- In #523 (2026-10-19 to 10-21) the maintainer said: "To keep one connection stable is already
  a big challenge", "I don't have much time", "I want to avoid having everyone who has access
  to Claude or similar tools contribute to this project. Our user numbers are constantly
  growing", and pointed contributors to the alxzndr fork. He proposed separate packages for
  audio rather than a second websocket in PyLoxone.

### 2.6 Discussions (44)

The Q&A category is dominated by "how do I get a value from HA into Loxone" (#337, #349,
#374, #415, #458) and by "is X supported" (#363, #370, #384, #429, #451, #468). Ideas: #290
"Rewrite and separate Pyloxone" (11 comments, 2024-08), #356 "MQTT", #452 Audioserver, #473
and #510 (RFCs on device_class and device metadata). This confirms that users lack a
reference of what each Loxone block becomes in HA.

---

## 3. What people say outside GitHub

### Home Assistant community forum

- [Loxone and Home Assistant](https://community.home-assistant.io/t/loxone-and-home-assistant/63246)
  (2018 to 2025, 3 pages). Complaints: PyLoxone 0.6.15 breaking on HA 2025.11 (import of
  `STATE_ALARM_ARMED_AWAY`), the 2023 beta that "can't reconnect at all" plus a stale-sensor
  reload automation, entities going unavailable after HA 2024.8 (`areAlarmSignalsOff`), "ON"
  toggling lights off. Wishes: dynamic text values both ways, RGB from LCV2 to Zigbee bulbs,
  0-10 V analogue outputs. Workarounds: Node-RED with `node-red-contrib-loxone`, Loxone as a
  "dumb IO module" with all logic in HA, REST notify, raw websocket events.
- [I want to integrate Loxone with my Home Assistant](https://community.home-assistant.io/t/i-want-to-integrate-loxone-with-my-home-assistant/949630)
  (2025-11). First answer: Loxone's experimental Matter bridge; second (2026-01): PyLoxone,
  but "MQTT and virtual inputs for some aspects".
- [What is your experience with Loxone?](https://community.home-assistant.io/t/what-is-your-experience-with-loxone-what-is-it-worth-to-integrate-with-it/681625)
  (2024-2025). The common pattern is a hybrid: Loxone for "critical stuff like door-lock,
  heating, shading, lights and alarm", HA for experiments and Zigbee. Loxone is "so closed
  ... doesn't talk much with modern IoT standards".
- [Home Assistant <-> Loxone integration](https://community.home-assistant.io/t/home-assistant-loxone-integration/689153)
  (2024-02) and the matching [LoxWiki page](https://loxwiki.atlassian.net/wiki/spaces/LOXEN/pages/1956315184/Home+Assistant+%3C-%3E+Loxone+integration):
  a blueprint that pushes HA entities to Loxone virtual inputs over REST and lets Loxone
  virtual outputs call HA's REST API. Exists because PyLoxone does not do HA -> Loxone.
- [Sending data from Home Assistant to Loxone](https://community.home-assistant.io/t/sending-data-from-home-assistant-to-loxone/625396)
  (blueprint). Same gap.
- [smartmacherei fork announcement](https://community.home-assistant.io/t/loxone-miniserver-integration-real-time-over-udp-all-your-loxone-devices-grouped-by-hardware-and-ha-loxone-with-a-label-fork-of-pyloxone-v1-7-1/1025120)
  (2026-09-14) and [LoxMQ](https://community.home-assistant.io/t/loxmq-a-self-hosted-bridge-that-gets-loxone-smart-home-data-onto-mqtt-native-binary-50-ms-boot-no-cloud/1013167)
  (2026-06-07): new projects are being announced at a rate of several per quarter.
- [Loxone Intercom Gen. 1 full integration with SIP](https://community.home-assistant.io/t/loxone-intercom-gen-1-10-2020-full-integration-with-sip/1029247):
  intercom users reverse-engineer their own solution.

### LoxForum and LoxBerry (German-speaking core community)

Thread titles found by search (bodies blocked by HTTP 403):
[MQTT - LOXONE - Homeassistant](https://www.loxforum.com/forum/german/software-konfiguration-programm-und-visualisierung/473591-mqtt-loxone-homeassistant),
[Verbindung Loxberry zu Homeassistant via MQTT](https://www.loxforum.com/forum/projektforen/loxberry/allgemeines-aa/477566-verbindung-loxberry-zu-homeassistant-via-mqtt),
[Nutzung pyloxone mit HA klappt nur kurze Zeit](https://www.loxforum.com/forum/german/software-konfiguration-programm-und-visualisierung/457255-nutzung-pyloxone-mit-ha-klappt-nur-kurze-zeit) ("using pyloxone with HA only works for a short time"),
[Home Assistant (pyloxone) Textwerte zu Loxone](https://www.loxforum.com/forum/hardware-zubeh%C3%B6r-sensorik/452290-home-assistant-pyloxone-textwerte-zu-loxone) (text values to Loxone),
[Loxone <-> Home Assistant plug&play als zentrale Visualisierungs- und Logikebene](https://www.loxforum.com/forum/german/software-konfiguration-programm-und-visualisierung/491295-loxone-home-assistant-plug-play-als-zentrale-visualisierungs-und-logikebene),
[Geräte für Home Assistant direkt in Loxone integrieren?](https://www.loxforum.com/forum/german/software-konfiguration-programm-und-visualisierung/480594-ger%C3%A4te-f%C3%BCr-home-assistant-direkt-in-loxone-integrieren).
The same three motifs recur: connection that dies after a while, text and values from HA
back to Loxone, and the MQTT route via LoxBerry as the "reliable" alternative.

The LoxBerry route ([wiki: Loxone -> MQTT](https://wiki.loxberry.de/konfiguration/widget_help/widget_mqtt/mqtt_gateway/mqtt_schritt_fur_schritt_loxone_mqtt),
[MQTT -> Loxone](https://wiki.loxberry.de/konfiguration/widget_help/widget_mqtt/mqtt_gateway/mqtt_schritt_fur_schritt_mqtt_loxone),
[Lox2MQTT plugin thread](https://www.loxforum.com/forum/projektforen/loxberry/plugins/389693-plugin-lox2mqtt)):
the Miniserver sends UDP to LoxBerry (port 11884), LoxBerry publishes MQTT, HA consumes MQTT;
the reverse direction writes into virtual inputs named after the topic. It needs a second
box, manual virtual inputs per value, and manual MQTT entities in HA, but users trust it
because each piece is simple and survives restarts.

### Reddit

No relevant threads surfaced. The Loxone + HA audience lives on the HA forum, GitHub and
LoxForum, mostly in German, Czech and Dutch-speaking countries.

---

## 4. Competitors and alternatives

### 4.1 Home Assistant integrations (direct competitors)

| Project | Stars | Created / last push | Licence | Domain | Architecture |
|---|---|---|---|---|---|
| [JoDehli/PyLoxone](https://github.com/JoDehli/PyLoxone) | 316 | 2017 / 2026-10-24 | Apache-2.0 | `loxone` | HACS custom integration, websocket, bundled API |
| [alxzndr/PyLoxone](https://github.com/alxzndr/PyLoxone) (this fork) | 1 | 2026-09 / 2026-10-28 | Apache-2.0 | `loxone` | same, rewritten internals, 1,283 tests |
| [smartmacherei/Loxone-Integration](https://github.com/smartmacherei/Loxone-Integration) | 14 | 2026-07-13 / 2026-10-25 | Apache-2.0 | `loxone` | PyLoxone fork + program download/upload over FTP + UDP push |
| [SVENS0Nb/LOXHome-IO](https://github.com/SVENS0Nb/LOXHome-IO) | 2 | 2026-07-19 / 2026-10-01 | Apache-2.0 | appears in analytics as `loxone` | PyLoxone fork, selective import |
| [ArtifexEt/Loxone-Home-Assistant](https://github.com/ArtifexEt/Loxone-Home-Assistant) | 3 | 2026-03-13 / 2026-03-26 | MIT | `loxone_home_assistant` | new code, WSS-only, network scan |
| [Si-Al-Ri/loxdaemon-loxone](https://github.com/Si-Al-Ri/loxdaemon-loxone) + [hass-loxdaemon-app](https://github.com/Si-Al-Ri/hass-loxdaemon-app) | 1 + 1 | 2026-07-31 / 2026-08-23 | Apache-2.0 | `loxone` | HA add-on (lxcommunicator, derived from ioBroker.loxone) + thin integration over a private websocket; alpha |
| [MephistoJB/PyLoxone](https://github.com/MephistoJB/PyLoxone) | 0 | 2026-09-14 / 2026-10-22 | Apache-2.0 | `loxone` | independent PyLoxone fork, Window Handle Air |
| [MephistoJB/loxone-hardware-bridge](https://github.com/MephistoJB/loxone-hardware-bridge) | 1 | 2026-09-14 | MIT | own | physical hardware via `/jdev/sps/enumdev`, polling + push |
| [Dycon .../HomeAssistantLoxoneBridge](https://github.com/Dycon-Technologies-GmbH-Co-KG/HomeAssistantLoxoneBridge) | 2 | 2026-05-31 / 2026-06-01 | AGPL-3.0 | `loxone_bridge` | company-published, bidirectional incl. HA -> virtual inputs |
| darkjumpy/PyLoxoneExtended | 0 | 2026-10-23 | Apache-2.0 | `loxone` | fork (1 install in analytics) |

What each does better than PyLoxone:

- **smartmacherei** (Thomas, Austrian integrator, 30 releases in 3 months, 18 installs in
  analytics). (a) Discovers **physical** inputs and outputs from the Miniserver program, so
  Tree switches and Air contacts appear without a visualisation block, grouped under their
  real hardware device; (b) "Way 2": real-time push over UDP by **modifying the Miniserver
  program** (with verified backup, FTP upload, restart); (c) "Way 3": **HA -> Loxone by
  labelling an HA entity `loxone`**, which writes a virtual UDP input into the program;
  (d) Gateway/Client (multi-Miniserver) systems; (e) LCV2 moods as light effects; (f) polling
  budget (200 requests/30 s, 2 concurrent). The price: the HA user needs Loxone Config and FTP
  rights (effectively admin), and the integration rewrites the customer's program. A bold
  approach that integrators can accept and many end users cannot.
- **LOXHome-IO**: **selective import**. Setup lists every supported entity with room,
  category, platform and source type; "nothing is imported until it is explicitly selected".
  Sauna, WindowMonitor as `lock`, NFC outputs as door profiles, explicit `assumed_state` for
  estimated lock states, "Allow insecure HTTP" opt-in, raw UUID services limited to admins.
  The most careful security and safety model in the field.
- **ArtifexEt**: the widest **block coverage** of any HA project (about 45 block types:
  Sauna, PoolController, CarCharger, Fronius, Heatmixer, Hourcounter, Tracker, AlarmClock,
  Daytimer, Remote, CentralAudioZone, ACControl...); intercom as camera + doorbell + TTS +
  answer/mute; audio with source browsing, seek, TTS; Miniserver CPU/heap/tasks diagnostics;
  network discovery; unsupported blocks exposed as disabled diagnostic entities instead of
  dropped; a declared minimum firmware (10.2) checked in the config flow. Dormant since
  2026-03.
- **LoxDaemon**: separates the connection into an add-on process, so an HA reload does not
  drop the Miniserver session. The same direction JoDehli suggested in #523.
- **loxone-hardware-bridge**: reads physical hardware state (battery, radio quality, last
  reception) that the structure file never exposes.
- **Dycon bridge**: automatic HA -> Loxone push of *all* HA entities to virtual inputs, and a
  webhook for Loxone virtual outputs restricted to the Miniserver IP.

### 4.2 Bridges and other ecosystems

| Project | Popularity | Activity | Licence | Notes; what it does better |
|---|---|---|---|---|
| [openHAB Loxone binding](https://www.openhab.org/addons/bindings/loxone/) (in openhab-addons) | part of openHAB core add-ons | maintained | EPL-2.0 | Pawel Pieczul's token auth, credited in PyLoxone's README. UPnP auto-discovery; one channel per control, room/control labels. Official, reviewed, release-tied: never breaks on a platform update. |
| [ioBroker.loxone](https://github.com/UncleSamSwiss/ioBroker.loxone) | 28 stars, about **1.5k installs** ([iobroker.live](https://iobroker.live/badges/loxone-installed.svg)) | 2026-10-02 | Apache-2.0 | Fetches "all information available", name sync, Sentry crash reporting, uses Loxone's own `lxcommunicator`. |
| [homebridge-loxone-proxy](https://github.com/rudyberends/homebridge-loxone-proxy) | 24 stars, about 181 npm downloads/month | 2026-06 | Apache-2.0 | Homebridge "verified" plugin; full HomeKit Secure Video for Intercom/IntercomV2 with prebuffering; explicit item-mapping overrides. |
| [node-red-contrib-loxone](https://github.com/codmpm/node-red-contrib-loxone) | 78 stars | 2024-04 | MIT | The most-starred Loxone bridge; most popular HA workaround for bidirectional logic. |
| [matterbridge-loxone](https://github.com/andrasg/matterbridge-loxone) | 6 stars, about 5.3k npm downloads | 2026-09 | MIT | Works on Gen1; exposes memory flags/status values via `InfoOnlyAnalog`; Matter lets HA consume it natively. |
| Loxone native Matter bridge ([report](https://matter-smarthome.de/en/development/loxone-is-experimenting-with-matter/)) | official, experimental | | proprietary | Switch, Jalousie, light, ventilation, Window, Gate, IRC; 250-device limit; Loxone itself warns of network congestion and gives no support. The first thing HA forum users now suggest. |
| [1Home Server for Loxone](https://www.1home.io/how-it-works/loxone-matter) | commercial, EUR 599 | | proprietary | Matter bridge with automatic configuration from the Loxone API, up to 250 devices, Lua automations; HA via Matter. |
| [Homey Loxone app](https://homey.app/a/nl.daverutten.loxone) | v0.1.2 | 2026 | | Seven device types incl. audio zone and a "raw control". |
| [LoxBerry](https://github.com/mschlenstedt/LoxBerry) MQTT gateway + [Lox2MQTT](https://github.com/nufke/LoxBerry-Plugin-Lox2MQTT) | 97 + 4 stars | 2026-10 / 2025-07 | Apache-2.0 / MIT | De facto standard in the German community; UDP in, MQTT out. |
| [loxMqttRelay](https://github.com/Jakob-Gliwa/loxMqttRelay) | 17 stars, 7.1k Docker pulls | 2026-08 | (none) | LoxBerry gateway without LoxBerry; Docker. |
| [LoxMQ](https://github.com/quaddan/loxmq) | 4 stars | 2026-10 | Apache-2.0 | GraalVM native binary, MQTT v5, Prometheus metrics, health checks, OpenAPI. No HA discovery. |
| [JoDehli/Pyloxone2Mqtt](https://github.com/JoDehli/Pyloxone2Mqtt) | 1 star | 2025-03 | | Maintainer's own MQTT experiment, abandoned ("the rewrite fixes all problems", #398). |
| [avrabe/mcp-loxone](https://github.com/avrabe/mcp-loxone), [eisber/lox-cli](https://github.com/eisber/lox-cli), [discostu105/lox](https://github.com/discostu105/lox) | 37 / 53 / 30 stars | 2026 | various | The AI-agent / CLI wave: config-as-code, MCP control. Shows demand for programmatic access beyond HA entities. |
| [Loxone/lxcommunicator](https://github.com/Loxone/lxcommunicator) | 65 stars | 2024-11 | MIT | Loxone's own JS reference client; used by ioBroker, Homebridge, LoxDaemon. No Python equivalent exists. |

### 4.3 Patterns across the competition

1. **Every 2026 HA competitor is a PyLoxone fork or derivative** except ArtifexEt and Dycon.
   Four of them (smartmacherei, LoxDaemon, MephistoJB, LOXHome-IO) keep the `loxone` domain,
   so installing one deletes the other ("any HACS action on one will overwrite or delete the
   other", LoxDaemon README). Users cannot try alternatives side by side.
2. **Bidirectionality is the feature the competition advertises**, and PyLoxone lacks it
   (smartmacherei Way 3, Dycon, the LoxWiki blueprint, LoxBerry, Node-RED).
3. **Visualisation-independent discovery** (physical I/O, memory flags) is the second
   (smartmacherei, hardware-bridge, matterbridge's `InfoOnlyAnalog`, #529).
4. **Selective import** and disabled-by-default for diagnostics is the third (LOXHome-IO,
   ArtifexEt, smartmacherei).
5. **None of them has a test suite against a recorded Miniserver, a compatibility matrix,
   or more than one maintainer.** ArtifexEt has CI; smartmacherei verifies on "the demo
   installation". This is the gap.

---

## 5. Synthesis

### 5.1 Top 15 user needs, ranked by evidence

Evidence = issues + comments + forum threads + competitor emphasis.

| Rank | Need | Evidence |
|---|---|---|
| 1 | **A connection that never silently dies, and reconnects in place** | 54 issues / 501 comments, top 3 threads (#397, #378, #256), LoxForum "klappt nur kurze Zeit", forum reload automations, #532 open |
| 2 | **Correct state, always**: no missed updates, no phantom `on` after restart, no stale values | #441 (33), #475 (safety), #42, #224, #532, #491 |
| 3 | **Upgrades that do not break**: HA core releases, Python, `websockets`, and own releases | 60 regression titles (17 %), 35 compat issues, #318, half of users on a release under 3 weeks old |
| 4 | **New Loxone objects appear without restarts or guessing** | #178 (36), #159, #212, #293, #396, #422, #465, discussion #315 |
| 5 | **Pushbuttons and virtual inputs usable as automation triggers** | 34 issues / 218 comments; documented as "known limitation" by upstream and LoxWiki |
| 6 | **Correct sensor metadata** (device_class, state_class, unit, precision) and an energy dashboard that works | 34 issues / 195 comments, #164 (29), #174 (28), #402 open, RFC #473 |
| 7 | **HA -> Loxone data flow** (values and text to the Miniserver) | discussions #349, #374, #458; #125, #202, #231; LoxWiki and forum blueprints; smartmacherei Way 3; Dycon; LoxBerry |
| 8 | **Lights that behave like HA lights** (LCV2 on/off, moods, RGBW, colour temperature, groups) | 34 issues / 277 comments, #131, #100, #274, #426 |
| 9 | **Complete climate control** (IRC/IRCv2 modes and setpoints, AC, ventilation, humidity/CO2) | #296 (31), #398 open, #534 open, 19 issues |
| 10 | **Local-only, secure auth that just works** on Gen1, Gen2, Go, Compact, any firmware, non-ASCII passwords | #83 (30), #260 (20), #438, #444, #448, #498, #506, 10 firmware-triggered issues |
| 11 | **Values outside the visualisation**: memory flags, status blocks, physical I/O, hardware health | #529, #357, #82; smartmacherei and hardware-bridge exist for this |
| 12 | **Intercom with video, doorbell event, door open** | 6 issues incl. #466 open; ArtifexEt and homebridge-loxone-proxy do it; SIP thread |
| 13 | **Audio zones as real media players** (source, now-playing, TTS, events) | #523 (15 comments, real protocol research), #525, #346, #105, discussion #452 |
| 14 | **Several Miniservers / Gateway-Client** | #403, #491; smartmacherei verified on 4 Miniservers |
| 15 | **Selective import and a clear mapping reference** (what each block becomes, and choose what to import) | discussions #429, #363, #370; LOXHome-IO's whole pitch; 32 unclassifiable "help" issues |

Honourable mentions: alarm night mode (#323), NFC/access events (#253), Air devices (#421),
binary sensor inversion (#200), area mapping (#232, RFC #510).

### 5.2 Differentiators a new project should own

1. **Provable reliability.** A recorded-Miniserver test harness, a protocol conformance suite
   (keepalive, LL framing, binary event tables, token refresh, reconnect), soak tests, and a
   published compatibility matrix (Miniserver gen x firmware x HA version). No competitor has
   this, and it is exactly what the top three needs ask for. The fork's 1,283 tests and live
   checks are the head start; make them visible (badge, matrix page, release notes that list
   live checks).
2. **Reconnect without entity churn and a state model with "unknown until confirmed".**
   Never infer state from a command; never flash `on` during restart; availability per entry.
   Sell it as a safety property (#475's irrigation valve).
3. **Bidirectional by design, without rewriting the customer's program by default.** Offer
   HA -> Loxone through the documented API (virtual inputs, text inputs, sliders via
   `jdev/sps/io`) with an entity-picker UI. Program modification (smartmacherei's approach)
   should at most be an explicit, separate opt-in.
4. **Selective import, plus a live mapping preview** (LOXHome-IO style) and a generated
   "supported blocks" reference from the code, so "is X supported?" answers itself.
5. **Pushbuttons as HA `event` entities** (pressed, double, long), not switches. Solves a
   seven-year complaint natively with modern HA primitives.
6. **Unsupported blocks never vanish**: expose raw states as disabled diagnostic entities
   (ArtifexEt), and raise a Repair with "copy this structure snippet into an issue".
7. **Separate domain and a migration path.** A new domain avoids the HACS overwrite trap and
   allows side-by-side trial; a one-click importer keeps entity IDs, areas and statistics.
8. **Modular extras, one connection.** Audio (Audioserver websocket), intercom video and
   physical hardware as optional modules that reuse the core session and auth, which is the
   architecture JoDehli asked for in #523.
9. **Python library on PyPI** with typed models, usable by CLI/MCP tools. The AI-agent wave
   (mcp-loxone, lox-cli) and ioBroker/Homebridge show demand; Python lacks an equivalent of
   `lxcommunicator`.
10. **Diagnostics that self-redact** (tokens, NFC codes, passwords) and a "Check connection"
    button (smartmacherei) that tests login, TLS, firmware and permissions.

### 5.3 Adoption risks

**Migration pain.**
- Entity IDs, unique IDs, areas, long-term statistics and automations reference the current
  `loxone` domain. Any unique-ID scheme change orphans statistics. The fork already has a
  "one-way door" warning (`docs/fork-vs-upstream.md`); a rework must not add another.
- Same-domain forks overwrite each other in HACS. A new domain avoids that but then needs an
  importer for the registry and statistics, or users will not move.
- Users' automations depend on quirks: pushbutton timestamps (#299), `loxone_event` payloads,
  `event_websocket_command` service calls (#351, #449), LCV2 scene entities. Each needs a
  compatibility shim or a Repair issue with instructions.
- Half the base updates within three weeks; a broken first release of a rework would reach
  hundreds of homes quickly. Ship as an opt-in beta channel first.

**Trust.**
- The fork has 1 star, 0 issues and 0 reported 1.x installs; upstream has 316 stars, nine
  years and about 900 opt-in installs. Users choose by stars and by "who answers my issue".
- Upstream's maintainer has publicly expressed concern about AI-generated contributions and
  stability (#523). A rework built largely with AI assistance must earn trust through
  evidence (tests, live-check logs, small changelogs), not volume. Conversely, he has pointed
  people to the alxzndr fork and is porting fork fixes (0.10.2), so cooperation is plausible.
- Fragmentation fatigue: five PyLoxone derivatives appeared in 2026 alone. Another "fork" will
  be met with scepticism unless it is clearly positioned (a library + integration with a
  migration path, ideally endorsed upstream or aimed at HA core).
- Program modification and admin/FTP rights (smartmacherei) are a trust boundary many owners
  and installers will not cross; avoid making them necessary.

**Maintainer bus factor.**
- Upstream: JoDehli wrote 89 % of commits; 46 % of PRs were closed unmerged; features waited
  years (#83, #296, #403 "I would need a second mini server"). He owns no Audioserver, no
  EIB, no second Miniserver, so hardware coverage is bounded by one house.
- Every competitor is a one-person project; ArtifexEt went dormant after two weeks.
- The fork is also one person with one installation. Mitigations: a hardware-free test
  harness so others can contribute safely; recorded structure files and event captures from
  volunteers (as SebastianEitzert did for audio in #523); a CODEOWNERS list per module; and
  a long-term path toward HA core, where review and CI are shared. HA core has no Loxone
  integration today, the oldest open wish in the tracker (#23, 2020).

---

## Appendix: links

- Upstream issues: https://github.com/JoDehli/PyLoxone/issues?q=is%3Aissue
- Upstream discussions: https://github.com/JoDehli/PyLoxone/discussions
- HA analytics, custom integrations: https://analytics.home-assistant.io/custom_integrations.json
- Competitor repositories: see the tables in section 4; all figures as of 2026-10-28.
