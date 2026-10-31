# Rework proposal: a new Loxone integration for Home Assistant

Date: 2026-10-28. This document combines six research reports in
[`research/`](research/). Each claim below cites the report it comes from
(R1–R6), where the sources, evidence and file:line references are.

| Report | Topic |
|---|---|
| [R1](research/01-current-state-audit.md) | Audit of the current fork |
| [R2](research/02-ha-best-practices.md) | Best practices for a model HA integration (2026) |
| [R3](research/03-technology-options.md) | Technology and architecture options |
| [R4](research/04-loxone-protocol-and-features.md) | Loxone protocol and feature catalogue |
| [R5](research/05-community-and-competitors.md) | User needs and competitors |
| [R6](research/06-naming-governance-migration.md) | Name, licence, governance and migration |
| [R3b](research/03b-go-advocate.md) | The case for Go (an advocate's challenge to R3) |
| [R3c](research/03c-rebuttal-and-verdict.md) | R3's rebuttal and final verdict |

---

## 1. Recommendation in one page

**Build a new project, written from scratch, in Python, under a new name and a new
domain, with a one-click takeover for existing users.**

1. **Technology: Python.** It stays inside Home Assistant. The protocol becomes a
   separate, typed PyPI library (working name `aioloxone`). Another language
   loses on every criterion that matters: an MQTT or Matter bridge drops
   features and breaks every entity id, and no library in another language is
   more mature than the fork's own (R3, weighted score 4.50 against 2.85 for an
   MQTT bridge and 2.15 for a Matter bridge). The protocol is the small part
   (about 4,000 lines); the mapping to Home Assistant (about 13,400 lines) is
   where the bugs lived (R3).
   **Challenged with Go (R3b/R3c).** An advocate argued for a Go daemon with a
   versioned API and a thin Python integration, the pattern Z-Wave JS and
   Matter use; HA core even bundles go2rtc, a Go binary. Its case was partly
   right: R3 had scored an MQTT bridge instead of this pattern, and a binary
   shipped inside a PyPI wheel does install on HA OS and Container. After
   verification Python still wins on the agreed weights (450 against 425 out
   of 500). The owner's existing Go client (loxstudio) covers about half of
   what HA needs: it only reads state, has no command path, TLS or token
   refresh, and puts the password in the websocket URL, so Go costs 2.5–4.5
   extra weeks. Go only wins (445 against 420) if the main goal is one Loxone
   runtime shared by HA, the MCP server, the macOS app and loxstudio.
   **Resulting plan:** define the session contract (the API between protocol
   and integration) first and implement it in Python. Share recorded protocol
   fixtures with loxstudio as a test suite for both languages, so a Go daemon
   can implement the same contract later. If Go is chosen anyway, a
   three-week kill gate applies: commands work live, no credentials in URLs,
   managed install works on HA OS and Container, entity ids match exactly,
   and the extra effort stays at or under 1.5 weeks.
2. **Code: keep the knowledge, not the structure.** The protocol library holds
   two months of hard-won, partly live-verified behaviour; port it into the new
   library. The Home Assistant layer is upstream's 2019 design (kwargs copied
   onto entities, raw dicts, 1,587-line `__init__.py`) with about 180 fixes on
   top; rebuild it on a typed control model (R1).
3. **Domain: new, with a takeover.** Four projects already install into the same
   `custom_components/loxone` folder and overwrite each other (R5). A takeover
   step in the config flow moves entities and devices with Home Assistant's own
   registry helpers, so entity ids, history, statistics, areas and
   customisations survive. The old fork's final release points users to it
   (R6).
4. **Quality bar: Platinum on the Integration Quality Scale.** That means a
   wire-level fake Miniserver for tests, a compatibility matrix and the
   live-check discipline the fork already has. Reliability is users' first
   need by a wide margin (R5: 54 connection issues with 501 comments; 17 % of
   all upstream issues are regressions).
5. **Name, in the style of HA's Platinum integrations:** the integration is
   called **Loxone Miniserver** (domain `loxone_miniserver`), the library is
   **`aioloxone`**, and Home Assistant appears only descriptively in the
   tagline "Loxone Miniserver for Home Assistant". All 132 Platinum
   integrations are named after the product they connect to, none carries
   "Home Assistant" in its name, and the project brand lives in the library
   (`xknx`, `uiprotect`, `aioshelly`). Details in §8.
6. **Effort:** about 11–14.5 weeks of focused, agent-assisted work to a 1.0
   that matches today's fork, adds the top features and meets the Platinum
   rules (R7, R8 refined the earlier 8–11). The phases are in §6.

**Where the streams disagreed.** R1 recommends keeping the `loxone` domain;
R5 and R6 recommend a new one. The decision here is a new domain, for four
reasons:

- **It's the only way out of the overwrite trap.** Two integrations with the
  same domain install into the same folder, so one overwrites the other, and
  the built-in Marketplace (HA 2026.11) refuses to install a second repository
  whose domain is already installed: core's
  `marketplace/repositories/integration.py` raises "The {domain} directory
  belongs to {owner}" (verified in the dev source on 2026-10-31; R7, R8).
- **Old and new can run side by side,** so a takeover can be rolled back (R6
  §6.5).
- **The cost is small.** Home Assistant has a helper for exactly this move,
  `async_update_entity_platform`, and HA core used it in 2026.11 to move HACS
  into the Marketplace (R6). R1's own estimate for the extra work is
  1–2 weeks.
- **It frees `loxone` for an official core integration later,** which is where
  this project could end up (R2 §5).

---

## 2. Why rework, and why now

- **The current code works, but every fix costs more than it should.**
  - 673 comments citing review findings and 55 VERIFY markers (R1).
  - A test suite that is large (1,294 tests) but checks mostly made-up data:
    about 25 control types exist only in the hand-written test fixture
    (R1 §5).
  - R4 found 6 controls that are "fiction both ways": the fork reads states
    that real Miniservers never send and sends commands they don't know, for
    example AudioZoneV2 and the energy blocks other than Meter.
- **Home Assistant moves fast in 2026.** The new device model (one config
  entry per device, child devices, `DeviceInfo` as a dataclass), event entities
  replacing device triggers, `native_*` climate properties, and a deprecation
  calendar running to 2027.11 all hit an old design harder than a new one
  (R2 §0, §2.11).
- **The field is fragmenting.** Five PyLoxone derivatives appeared in 2026.
  Every one is a single-person project, and four share the `loxone` domain
  (R5 §4). A project that is clearly positioned, tested and easy to migrate
  to can become the one people settle on.
- **Upstream is open to cooperation.** JoDehli ports fork fixes (0.10.2
  copied several of them) and points people to this fork. He has also said he
  wants the Audioserver work kept out of PyLoxone's single connection (R5,
  upstream #523). A separate project with a clean library suits both sides.

---

## 3. Architecture

```
            Loxone Miniserver (Gen1/Gen2/Go/Compact)           Audioserver   Intercom
                  │ HTTP bootstrap + WebSocket                      │ WS :7091   │ MJPEG
┌─────────────────┴────────────────────────────────────────────────┴────────────┴──────┐
│ aioloxone (PyPI, Apache-2.0, no Home Assistant imports, typed, mypy --strict)        │
│  (a) protocol core, sans-I/O: framing, LL envelopes, binary value/text/daytimer/     │
│      weather tables, AES/RSA key exchange, token/JWT state machine, command builders │
│  (b) asyncio transport: aiohttp session from HA, supervisor with backoff, watchdog,  │
│      close-code policy, secured-command FIFO, token persistence callback             │
│  (c) typed control model: Structure → Control[T] per Loxone type, typed states and   │
│      commands, the live-verified semantics (moods, units, locks, meter classes)      │
│  (d) optional modules on the same session/auth: statistics, Audioserver, intercom    │
│  + test kit: fake Miniserver (aiohttp WS) replaying recorded frames                  │
└──────────────────────────────────┬───────────────────────────────────────────────────┘
                                   │ callbacks (push), no polling
┌──────────────────────────────────┴───────────────────────────────────────────────────┐
│ loxone_miniserver (custom integration "Loxone Miniserver", later a core candidate)   │
│  entry.py      setup/unload/migrate, typed runtime_data, takeover from `loxone`      │
│  registry.py   ControlType → [EntityDescription] (declarative), sub-entities by       │
│                state key, unsupported types → disabled diagnostic entities           │
│  entity.py     one generic LoxoneEntity: subscribes to declared state keys,          │
│                availability per entry, lock/restriction aware                        │
│  platforms     thin: light, cover, climate, fan, sensor, binary_sensor, switch,      │
│                button, event, select, number, text, scene, media_player, camera,     │
│                weather, valve, lock, alarm_control_panel, image, update?             │
│  flows         user, DHCP discovery (504F94*), reauth, reconfigure, options,         │
│                selective import, takeover                                            │
│  services, repairs, diagnostics (self-redacting), icons.json, translations           │
└──────────────────────────────────────────────────────────────────────────────────────┘
          optional later, same library: loxone2mqtt daemon, Matter bridge (R3 §5)
```

**Design rules:**

1. **Parse once.** The structure file becomes typed dataclasses when it
   loads; entities never handle raw dicts (R1 §2.2, R2 §2.3).
2. **One generic entity class, configured declaratively.** Each Loxone control
   type maps to a list of entity descriptions. New types are data, not
   subclasses (pattern from Shelly, ESPHome and UniFi Protect, R2 §4).
3. **State is unknown until the Miniserver confirms it.** Never assume a state
   from a command, and never flash "on" during a restart (R5 differentiator 2).
   A `Code 200` reply never proves a write worked (R4 §2.8), so writes are
   verified by reading the state back.
4. **One connection per Miniserver, shared by every module,** including the
   Audioserver and intercom extras. This is the model JoDehli asked for in
   #523 (R5).
5. **Secrets never leave the library.** Tokens, hashes, NFC codes and visual
   passwords stay off the event bus, out of the logs and out of diagnostics.
   (The current fork still leaks NFC `lastcode`/`lasttag` through
   `loxone_event`, see §9.)
6. **Every inferred semantic sits behind a named helper with a live-check
   entry.** The fork's discipline carries over unchanged (R1 §3.2).

**What carries over (R1 §6.1):**

- **Protocol behaviour:** the supervisor, watchdog, close codes, token
  persistence, encryption, secured FIFO, auth-reply filter and log redaction.
- **Semantics helpers and their tests:** LCV2 moods and circuits, unit parsing
  with `msInfo.tempUnit`, NFC Unix timestamps, alarm direction, dimmer ranges,
  meter classes, locks.
- **`entity_names.json`,** as the compatibility oracle for the takeover.
- **The live-check catalogue,** as the specification for what still needs
  hardware.

**What gets deleted (R1 §6.3):**

- YAML platforms;
- internal bus-event plumbing;
- legacy auto-groups (central objects replace them);
- `generate_scenes_delay`;
- the HA version shims below the new floor;
- the finding-ID comment archaeology, which moves to `docs/decisions/`.

---

## 4. Quality bar and engineering practice

**Target: Platinum** (R2 §1 has every rule and a draft `quality_scale.yaml`).
Concretely:

- **Library:**
  - separate repository;
  - trusted publishing to PyPI from CI;
  - `py.typed` and `mypy --strict`;
  - uses Home Assistant's aiohttp session for both HTTP and the websocket
    (`inject-websession`).
- **Integration:**
  - `runtime_data`;
  - `has_entity_name` with translation keys;
  - `icons.json`;
  - exception translations;
  - repairs;
  - diagnostics with redaction;
  - DHCP discovery;
  - reauth and reconfigure flows;
  - stale-device removal;
  - dynamic devices (reload when the structure file's `lastModified`
    changes);
  - `PARALLEL_UPDATES`;
  - entity categories;
  - entities disabled by default where noisy.
- **Testing:**
  - The real `hass` fixture with real service calls (a lesson the fork paid
    for).
  - Syrupy snapshots per platform.
  - 100 % coverage of the config flows.
  - A **fake Miniserver** that performs the key exchange and replays recorded,
    redacted frames from real houses, so protocol tests no longer depend on
    mocks.
  - A **conformance suite** (keepalive, framing, binary tables, token refresh,
    reconnect) and soak tests.
- **CI matrix:**
  - the minimum HA version, the latest release and the beta;
  - hassfest;
  - the HACS/Marketplace action;
  - ruff;
  - mypy.

  Use `pytest-homeassistant-custom-component` until core's in-tree
  `pytest-home-assistant` ships; never install both (R2 §3).
- **Published compatibility matrix:** Miniserver generation × firmware × HA
  version, filled in from live checks and volunteer captures. No competitor
  has one, and it answers users' top three needs directly (R5 §5.2).
- **Deadlines the design meets from day one (R2 §2.11):**
  - 2026.11: climate `native_*`;
  - 2026.12: changed options-flow reload behaviour;
  - 2027.5: `step_id` mandatory;
  - 2027.8 to 2027.9: device-registry removals;
  - 2027.11: the old climate property names are removed.

---

## 5. Feature scope

Ranked by user need (R5 §5.1) crossed with the protocol catalogue (R4 §5).
"Fork" says where the current fork stands.

### 5.1 Version 1.0: parity plus the features users ask for most

| # | Feature | Need rank (R5) | Fork today | Source |
|---|---|---|---|---|
| 1 | Connection that never silently dies: reconnect in place, all documented close codes (4004/4005/4007/4008/901/420/503), 477 treated as invalid token, `checktoken` at start | 1 | good, gaps | R4 M6, M11 |
| 2 | Correct state: unknown until first value, no phantom on, read-back verification of writes | 2 | partly | R4 M9 |
| 3 | Remote Connect v17 (`connect.loxonecloud.com`), with the old host as fallback | 10 | missing | R4 M7 |
| 4 | New Loxone objects appear without a restart: reload on `lastModified` / `modifications`, structure caching | 4 | missing | R4 S13 |
| 5 | Pushbuttons, Tracker and NFC accesses as `event` entities | 5 | partly | R5, R4 S10 |
| 6 | Correct sensor metadata and energy model: Meter types and period totals, real EnergyManager2 / PowerUnit / Wallbox2 states, EnergyFlowMonitor | 6 | Meter only | R4 M5 |
| 7 | HA → Loxone values through the documented API (virtual inputs, text, sliders) with an entity picker, without rewriting the customer's program | 7 | service only | R5 differentiator 3 |
| 8 | Lights: LCV2 moods, circuits and master as today, RGBW, colour-temperature range, moods as effects | 8 | good | R1 §3.2 |
| 9 | Climate: IRCv2 complete (`increase/decreasetemperature`, `setFan`, `setAirDir`, override `{until}` fixed), Ventilation rebuilt on `setTimer` | 9 | partly, ventilation broken | R4 M2, S4 |
| 10 | Intercom: camera (MJPEG/snapshot), doorbell event, answer, mute, door outputs as pulse buttons | 12 | partly, no camera | R4 M10, S2 |
| 11 | AudioZoneV2 rebuilt from the v17 spec (power, play state, volume, favourites, TTS, Bluetooth) | 13 | fiction | R4 M3 |
| 12 | Weather entity from the weather tables (hourly forecast) | – | missing | R4 M4 |
| 13 | Several Miniservers, including Gateway/Client hints | 14 | works, untested on hardware | R4 C5 |
| 14 | Selective import with a preview, and a generated "supported blocks" page | 15 | missing | R5 differentiator 4 |
| 15 | Unsupported blocks appear as disabled diagnostic entities, plus a repair with a copyable structure snippet | 15 | dropped silently | R5 differentiator 6 |
| 16 | Locks and `restrictions`: read-only controls offer no write entities; locked controls refuse with a clear error | – | locks yes | R4 M8 |
| 17 | Diagnostics sensors from `/jdev/sys/info` (reboot reason, SD-card errors, heap), event-slot monitoring | – | missing | R4 S9 |
| 18 | Takeover from `loxone` (upstream v4, fork v5, smartmacherei detection) with rollback | – | n/a | R6 §6.3 |

### 5.2 After 1.0

- **Statistics backfill into long-term statistics** (StatisticV2 hourly
  differences). This gives history from before HA was installed (R4 S1).
- **Schedules:** daytimers and IRC daytimers as sensors and a read-only
  calendar (R4 S3).
- **Central objects** as native HA groups plus central buttons (R4 S5).
- **Alarm and smoke alarm UX:** quit button, events, causes (R4 S6).
- **SpotPriceOptimizer and PV production forecast** (R4 S7).
- **Wallbox2 control** (R4 S8).
- **Secured codes** checked with `checkuservisupwd` and stored per entry for
  secured controls (R4 S11).
- **Control history to the logbook** (R4 S12).
- **The Audioserver module** (listen first, then control), contributed and
  verified by Dave on his hardware, as an optional module on the shared
  session (R4 C1, R5 §5.2.8).
- **Niche types as demand shows:** irrigation as `valve`, sauna, pool, steak
  thermometer, mailbox and others (R4 C2).
- **Optional adapters on the same library:** `loxone2mqtt`, or a Matter bridge
  (R3 §5).

### 5.3 Explicitly out of scope

- **Rewriting the Miniserver program** (FTP/UDP injection, as smartmacherei
  does). At most a separate, explicit opt-in later; it needs admin rights and
  changes the customer's program (R5).
- **Loxone's own logo and branding** (R6 §3).

---

## 6. Plan and effort

Estimates assume the agent-assisted pace of this fork (R1 §6.4: 183 commits,
about 40k changed lines and 1,294 tests in about eight weeks). About half of
that work was discovering upstream bugs. That knowledge is now written down
and doesn't have to be paid for again.

| Phase | Weeks | Content | Exit criterion |
|---|---|---|---|
| 0. Decide and reserve | 0.5 | Approve the name, trademark search (EUIPO TMview "LOX*" classes 9/38/42), reserve the GitHub org, PyPI name and domain on the same day; private note to JoDehli; Apache-2.0 + NOTICE; DCO; CONTRIBUTING with the AI policy | names reserved, JoDehli informed |
| 1. Library | 2–2.5 | `aioloxone`: sans-I/O core + transport + typed model, ported knowledge, fake Miniserver, conformance suite, recorded frames from your house (redacted) | runs the CLI against your Miniserver read-only; conformance green |
| 2. Integration to parity | 3–4 | entry/runtime_data, declarative registry, generic entity, all platforms for supported types, flows (user, DHCP, reauth, reconfigure, options), repairs, diagnostics, translations, icons | every unique id in `entity_names.json` reproduced; snapshots green on min/latest/beta HA |
| 3. Takeover and bridge | 2.5–3.5 | takeover flow with snapshot and rollback, automation scan as a repair, event/service shims (opt-in, one cycle), fork bridge release (R8 measured 13–17 working days against HA 2026.11's registry APIs) | takeover tested on recorded `.storage` from upstream v4, fork v5 and multi-Miniserver |
| 4. Top features | 2–3 | §5.1 items 3–17 not already covered by parity | live checks for each on your house, or on volunteers' |
| 5. Beta and 1.0 | 1 + soak | beta as a custom repository, run on your house and Dave's, then 1.0, `hacs/default` submission, announcement | two weeks without regressions on both houses |

**Total: about 11–14.5 weeks to 1.0,** with phases 1 and 2 partly in
parallel (R7 adds about 9 days of quality-scale work not covered by the
phases above; R8 raised phase 3). Phase 4 can be split around 1.0 if you want an earlier release.

---

## 7. Migration and communication

- **The takeover** (R6 §6.3), in the new integration's config flow:
  1. Finds the old `loxone` entries, including upstream v4 and fork v5 data
     shapes.
  2. Disables the old entry, writes a snapshot to `.storage`, and moves
     entities and devices with `async_update_entity_platform` /
     `async_update_device`. Entity ids, history, statistics, areas and
     customisations stay.
  3. Raises one repair issue that lists the automations using `loxone.*`
     services, `loxone_event` or device triggers.
  4. Offers rollback for as long as the old integration is installed.
- **The bridge release** (fork 1.2.0, feature-frozen):
  - a repair issue that says the fork continues under the new name;
  - a "Discovered: Loxone Miniserver" card if the new one is installed;
  - no data changes.
- **Sunset:** security fixes for six months, then archive the fork, without
  deleting it.
- **Communication order** (R6 §7):
  1. A private note to JoDehli first.
  2. Then the fork README and a release note.
  3. Then a community forum thread and a Loxforum post.
  4. A friendly, optional note to Loxone.

  Positioning: "a tested, local Home Assistant integration for Loxone
  Miniservers, with a migration path from PyLoxone".
- **Timing:** release after HA 2026.11.1, so the instructions and screenshots
  show the Marketplace (R6 §6.6).

---

## 8. Name

**Decision (2026-10-30): name it like HA's Platinum integrations do.**

On 2026-10-30, Home Assistant core had 132 integrations at Platinum, the top
quality tier. Three things hold for every one of them:

1. **They are named after the product, never a coined project name.** The
   domain and display name are the brand or product itself: `shelly`
   "Shelly", `knx` "KNX", `bosch_alarm` "Bosch Alarm", `unifiprotect`
   "UniFi Protect", `victron_gx` "Victron GX", `heos` "Denon HEOS",
   `comelit` "Comelit SimpleHome".
2. **None carries "Home Assistant" or "HA" in its name.** Inside Home
   Assistant that is implied. In the HACS catalog only 87 of 4,291
   integrations (2 %) do it, mostly small projects.
3. **The project's own brand lives in the library.** KNX uses `xknx`,
   UniFi Protect `uiprotect`, Shelly `aioshelly`, Tedee `aiotedee`, Home
   Connect `aiohomeconnect`, Comelit `aiocomelit`.

So:

| Layer | Name | Why |
|---|---|---|
| Integration display name | **Loxone Miniserver** | What users search for in "Add integration"; product naming, like "Victron GX" or "Enphase Envoy" |
| Domain | **`loxone_miniserver`** | Free in the HACS catalog (checked 2026-10-30). It differs from upstream's `loxone`, so the two never overwrite each other, and it leaves `loxone` free for an official core integration later |
| Library (PyPI) | **`aioloxone`** | The `aioshelly`/`aiotedee` pattern; free on PyPI and GitHub |
| Repositories | **`aioloxone`** (library) and **`ha-loxone-miniserver`** (integration) | The `xknx` model: the library carries the project's identity; the `ha-` prefix is the usual signal for the Home Assistant part |
| Tagline (README, docs, release notes) | **"Loxone Miniserver for Home Assistant"** | Names Home Assistant descriptively without claiming its brand |
| GitHub organisation (optional) | your choice, e.g. **`aioloxone`**, or a secondary brand such as Loxkeeper or LoxAssistant (both free on PyPI and as an organisation, 2026-10-30) | Only visible on GitHub and the docs site, so it does not need to carry Loxone and HA itself |

**Trademark.** "Loxone Miniserver" names the product the integration works
with, the same descriptive use Platinum integrations make of "UniFi
Protect" or "Bosch Alarm" (R6 §3, EU Trade Mark Regulation Art. 14(1)(c)).
Because it sits close to Loxone's own product name, the README must say
plainly: "Loxone and Miniserver are trademarks of Loxone Electronics GmbH.
This project is not affiliated with, endorsed by or supported by Loxone."
Never use "official" or "certified", and never Loxone's green logo or
colours; the icon is original (R6 §3). "Home Assistant" is a trademark of
the Open Home Foundation: use it only to describe compatibility ("for Home
Assistant"), never in the integration's name or icon.

**Alternatives considered** (R6 §2 and the name rounds of 2026-10-30):
- coined names: Loxwire, Loxweave, Hausdraht, Schakel, Loxkeeper,
  Loxhaven, Loxsense;
- English names without a Loxone link: Switchwork, Housegrid, Hearthwire;
- blends of Loxone and Home Assistant: LoxAssistant, LoxHA.

They were set aside because HA users search for "Loxone", and because
Platinum practice puts the product name on the integration and any project
brand in the library or organisation. Rejected outright: LoxLink, Loxhub,
LoxBridge and "Miniserver" on its own (taken or confusing), and HALox
(taken on PyPI).

---

## 9. Do this now, independent of the rework

1. **NFC credential leak in the current release, confirmed in code.**
   `coordinator.handle_message` fires every state value unfiltered as
   `loxone_event` and logs it at debug level. That includes the NFC reader's
   `lastcode` and `lasttag` (`coordinator.py:281-294`), so codes typed on the
   keypad reach the event bus, the recorder database and debug logs. Fix:
   strip the credential state ids, computed once from the structure file,
   before both. Ship as 1.1.1.
2. **README attribution:** the fork's README credits "Jörg Dehli"; the author
   is Joachim Dehli (R6).
3. **Commit this research** (`docs/rework/`), so the new project can
   link to it.

---

## 10. Decisions for you

1. **Go / no-go** for a rework of this scope (about 11–14.5 weeks to 1.0).
1b. **Primary goal:** an excellent HA integration that can work with upstream
    and maybe HA core (Python, recommended), or one Loxone runtime for all
    your tools (Go daemon, with the kill gate in §1).
2. **Domain:** a new domain with takeover (recommended), or keep `loxone` and
   accept the collisions.
3. **Name:** decided (§8): "Loxone Miniserver", domain `loxone_miniserver`,
   library `aioloxone`. Still to do: reserve `aioloxone` on PyPI (a 0.0.1
   placeholder) and the repository/organisation names on one day, and pick
   the optional organisation name.
4. **Repositories:** a GitHub organisation with two repositories, `aioloxone`
   and the integration (recommended), or a monorepo until 1.0.
5. **Minimum Home Assistant version** for the new project. Recommended:
   2026.11, which drops the compatibility shims and matches the Marketplace
   launch.
6. **Collaborators:** whether Dave (Audioserver) and JoDehli are invited at the
   start or after 1.0.
7. **Whether to aim for HA core** after 1.0. This keeps `loxone` free and
   shapes the library from day one, but core's 2026 AI policy forbids
   autonomous agents opening PRs or issues (R2 §5).
