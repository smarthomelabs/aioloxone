# Structure file (`LoxAPP3.json`), statistics, weather, system info

## `msInfo` [D/O]

- `serialNr`, `msName`, `projectName`, `localUrl`, `remoteUrl`, `hostname` (≥ 13.3).
- `tempUnit` (0 °C / 1 °F), `currency`, `location`, `latitude`/`longitude`/`altitude` (≥ 12.1).
- `miniserverType`: 0 Gen 1, 1 Go Gen 1, 2 Gen 2, 3 Go Gen 2, 4 Compact.
- `currentUser{name, uuid, isAdmin, changePassword, userRights}`; `languageCode` [O].
- No firmware field on fw 17 [O]; take the version from `jdev/cfg/apiKey`.
- Heating/cooling period fields are deprecated; use `jdev/sps/calendargetheatperiod` /
  `calendargetcoolperiod` [D].
- Redact `serialNr`, `msName`, `projectName`, URLs, location and user names before a structure
  file enters a fixture (skill `untrusted-input`).

## `globalStates` [D]

- `sunrise` documented in **seconds** since midnight, `sunset` in **minutes** (inconsistent in
  the document itself; verify before use).
- `notifications`: `{uid, ts, type 10, title, message, data{lvl 1/2/3, uuid}}`.
- `miniserverTime`, `favColors`, `favColorSequences`, `liveSearch`, `modifications`.
- Also published, undocumented [O]: `operatingMode`, `hasInternet`, `cloudservice`,
  `plannedTasks`, `pastTasks`, `userSettings`, `userSettingsTs`, `propsVersion`,
  `trustVersion`.

## Other sections [O]

`operatingModes` (ids 0…11 and −1…−6, names are project text), `modes`, `rooms`,
`roomGroups`, `cats` (category `type`: lights, indoortemperature, shading, media; ≥ 17.0 adds
`colorShade`), `weatherServer`, `times`, `caller`, `mailer`, `mediaServer`, `autopilot`
(`changed`/`history` states; API not public [D]), `messageCenter`.

## Control fields [D]

| Field | Meaning |
|---|---|
| `type == ""` | do not visualise |
| `restrictions` bits | 0/4 = referenced only (internal/external); 1/5 = **read-only** → offer no write entities |
| `hasControlNotes` | notes via `jdev/sps/io/{uuid}/controlnotes` (≤ 500 chars) |
| `preset{uuid,name}` | reset with `/dev/sps/resettodefaultall/{presetUuid}` |
| `links` | uuid list of linked controls |
| `details.jLockable` + state `jLocked` | JSON `{locked: 0 / 1 visu / 2 logic, reason}`; empty = not locked; lock with `/jdev/sps/io/{uuid}/lockcontrol/{0\|1}/{reason}`, unlock `/unlockcontrol`, **admin only**. Never observed locked live (open check) |
| `details.hasHistory` | `jdev/sps/io/{uuid}/gethistory` → `[{ts, what, trigger, impacts[], triggerType, triggerUuid}]` (≥ 14.5) |
| `subControls` | inline, no parent indirection [O] |
| `isSecured` | the control needs the visualisation password (secured command path) |

Device counts on the maintainer's Miniserver [O], for scale only: 36 top-level controls, 84
with sub-controls; 25 with a room, 21 with sub-controls, 7 with `statistic`; type mix
dominated by LightControllerV2 and Meter.

## Icons [D]

Fetch `{iconUuid}.svg` or `.png` over websocket or HTTP; a text reply is SVG, binary is PNG;
cacheable per Miniserver. v13.1+ uses `iconAndColor` JSON for the Status block.

## Statistics

| Generation | Discovery | Fetch | Format | Tag |
|---|---|---|---|---|
| v1 `statistic` | `{frequency 0–12, outputs[{id, name, format, uuid, visuType}]}` | `statistics.json[/{uuid}]`, `statisticdata.xml/{uuid}/{YYYYMM[DD]}`, `binstatisticdata/{uuid}/{date}` (websocket); HTTP `/stats/...` | uint32 **s since 2009, local time** + float64 × outputs | D |
| v2 `statisticV2` | `groups[{id, mode, accumulated, dataPoints[{title, format, output}]}]`; `jdev/sps/getStatisticInfo/{uuid}` → `[{id, activeSince}]` | `dev/sps/getStatistic/{uuid}/{raw\|diff}/{fromUtc}/{toUtc}/{all\|hour\|day\|month\|year}/{groupId}[/{output}]` over HTTP or websocket | uint32 **Unix UTC** + float64 per output | D |

- The maintainer's Meters use v1 with `frequency: 6` (hourly average) [O].
- `getReadings` is a snapshot, not history [O].
- `setMeterReading/…` and `convertStats/` exist in Config [R]: they are writes; never use them.

## Weather [D/O]

- `weatherServer.states{actual, forecast}`; forecast covers 96 h [D].
- `weatherFieldTypes`: 22 entries `{id, name, analog, unit?, format?}`, ids 1–11 and 26–36
  [O]; `weatherTypeTexts`: 29 entries [O].
- Values arrive only through identifier-7 tables. Map `weatherType` to an HA condition by
  type **id**, never by localised text.

## System information

| Endpoint | Content | Tag |
|---|---|---|
| `/jdev/cfg/api` | `snr`, `version`, `hasEventSlots`, `isInTrust`, `local` | D/O |
| `/jdev/cfg/apiKey` | `snr`, `version`, `key`, `httpsStatus`, `local` | D/O |
| `/jdev/sys/info` | **undocumented** XML: `Version`, `ContentVersion` (a counter), `Boot`, `Load`, `IP`, `Name`; children `WatchdogWarnings`, `RebootReason`, `CrashedPicoC`, `CarrierErrors`, `SdUsage`, `SDerrors`, `SDlocks`, `MaxHeap`, `RdPerf`/`WrPerf`, `AuthErrors`, `SocketErrors`, `NTPErrors`, … | O |
| `/jdev/sys/getcertinfo` | TLS certificate info (empty on Gen 1) | O |
| `jdev/sps/getstatsdate` | date of `statistics.json` | D |
| `messageCenter` section | System Status, state `changed`; entries fetched separately | D |

## Audioserver and intercom (pointers)

- `mediaServer{type, host, MAC, localIP}` lists servers [D]. The Audioserver has its own
  websocket API on port 7091, subprotocol `remotecontrol`; listen-only needs no auth and
  pushes `audio_event`s keyed by `playerid`; commands need RSA-wrapped JWT auth [X]. Track
  metadata lives there, not on the Miniserver [D].
- Intercom v1: secured `videoInfo.streamUrl` (MJPEG/JPEG); `lastBellEvents`
  `YYYYMMDDHHMMSS|…`; images `camimage/{uuid}/{timestamp}` [D].
- IntercomV2: states `address`, `bell`, `muted`, `answers`, `deviceState`; commands `answer`,
  `playTts/{idx}`, `mute/{0|1}` [D]. Stream path `http://<address>/mjpg/video.mjpg` is [X]
  (homebridge-loxone-proxy) and still needs a live check.
