# 04 — Loxone protocol and feature catalogue, with the gap list

Research stream 4 of 6 for the PyLoxone rework. Written 2026-10-28. Read-only: no device was
contacted for this report; everything "observed" comes from earlier captures on record.

## How to read this

Every claim carries a source tag. Treat the tag, not the tone.

| Tag | Meaning | Source |
|---|---|---|
| **[D]** | Documented by Loxone | *Communicating with the Miniserver* v17.0 (31.3.2026, 31 pp.) and *Structure File* v17.0 (31.3.2026, 157 pp.); the v16 editions where noted |
| **[O]** | Observed on a real Miniserver | Maintainer's Gen 1 Miniserver, firmware 17.2.8.28: the 2026-09 live checks (`docs/review/LIVE-MINISERVER-CHECKS.md`), the 2026-10-18 read-only HTTP captures (`~/github/loxone-mac/docs/pyloxone/live/`), and the type, state and key counts of the real `LoxAPP3.json` fixture (names, rooms and serials deliberately left out) |
| **[R]** | Reverse-engineered from LoxoneConfig 17.2.8.28 (the same version pair as the device) | `~/github/loxone-mac/docs/pyloxone/*` |
| **[X]** | Taken from another implementation or community source | see §6 |
| **[I]** | Inferred by me; unverified | — |

"Current status" columns describe `custom_components/loxone` at fork release 1.1.0
(commit `36ad1c2`):
- **supported**: the control has a working entity.
- **partial**: some of the control's documented surface is missing.
- **fiction**: the code reads states or sends commands that the v17 documentation and the device
  do not have.
- **missing**: the control produces no entity.

---

## 1. Key findings

1. **The v17 documentation answers several questions the fork listed as open.** Ventilation timer
   profiles are selected with `setTimer/{interval}/{speed}/{modeId}/{timerProfileIdx}` [D]. That is
   the command the "Ventilation fan model rework" was waiting for, so it is no longer blocked.
   `increasetemperature/{amount}` and `decreasetemperature/{amount}` are now documented for IRCv2,
   and so are `setFan` and `setAirDir`. The secured-command path is still `jdev/sps/ios/{hash}/{uuid}/{cmd}`,
   and `jdev/sps/checkuservisupwd/{hash}` (new in 16.0) checks a visualisation password without
   running anything. The PresenceDetector now has commands (`time/`, `presence/`, `deactivate/`).
2. **The fork's mysterious `override/{temp*2560+112}/{temp}` is now explained.** The IRCv2
   daytimer encoding documents it [D]: the low byte is the mode flags (0x10 = custom
   temperature, 0x20 = heating allowed, 0x40 = cooling allowed; 0x70 = 112) and the next 16 bits
   are the temperature × 10, so ×2560. The "modeId" is therefore a packed custom-temperature mode.
   Two problems remain [I]. The second path segment is documented as `{until}` (seconds since
   2009), not as a temperature. And a float temperature produces a non-integer string.
3. **Weather and daytimer event tables arrive and are thrown away.** `WeatherStatesTable.as_dict()`
   and `DaytimerStatesTable.as_dict()` both return `{}`. The binary layouts are fully documented [D].
   The device publishes a `weatherServer` with 22 typed fields, units included [O].
4. **Statistics are a mature, documented API that the fork does not use.** StatisticV2 has
   `getStatisticInfo` and `getStatistic/{uuid}/{raw|diff}/{from}/{to}/{hour|day|…}/{group}/{output}`
   [D]. That is a direct feed for HA long-term-statistics backfill and for the energy dashboard.
   The device's Meters still use v1 `statistic` blocks (`binstatisticdata`) [O].
5. **The energy blocks other than `Meter` are effectively not modelled.** `EnergyManager2`
   publishes `Gpwr/Spwr/Ppwr/Ssoc/MinSoc/MaxSpwr`, `PowerUnit` publishes `outputPower/CP1..7/…`, and
   `Wallbox2` publishes `connected/enabled/active/mode/limit/session…` [D]. The fork runs the
   Meter register loop (`actual/total/totalNeg/storage`) over all of them, which yields nothing or
   almost nothing. `EnergyFlowMonitor`, `SpotPriceOptimizer`, `PvProductionForecast`,
   `WallboxManager` and `LoadManager` are missing, and these are the blocks Loxone has added since
   13.x.
6. **AudioZoneV2 has fiction both ways.** The fork reads `active/mute/source/sourceList/favouriteList/metadata`,
   which do not exist [D][R], and sends `on/off/mute/source/` for this type. It ignores what is
   documented: the `power`, `volume`, `playState`, `clientState`, `serverState` and `bluetooth`
   states, and the `tts/{text}/{vol}`, `playZoneFav/{id}`, `volUp/volDown`, `bluetooth/`
   and `presence/` commands. Track metadata lives in the separate Audioserver API (§2.13), not in
   the Miniserver.
7. **External access changed in v17.** `dns.loxonecloud.com` is deprecated "since 2026" in favour
   of `connect.loxonecloud.com`, which has `/{serial}` (307 redirect) and `/getip?snr=` (JSON
   `{"url"}`) [D]. The fork's cloud path is `dns.loxonecloud.com/<serial>`. The old Remote Connect
   is supported "at least until end of 2026".
8. **Locking, control history, control notes, presets and `restrictions` are all unused.**
   `jLocked` is parsed in places, but `lockcontrol`/`unlockcontrol` (admin only), `gethistory`
   (when `hasHistory`, which 22 of the device's controls carry [O]), `controlnotes` and the
   read-only bit of `restrictions` are not. The read-only bit should stop the integration from
   offering write entities at all.
9. **Several protocol facts are only observed, not documented, and the client must handle them [O]:**
   - LL dialects are chosen per endpoint.
   - An unknown io command answers `Code 200 / "0"`, so a reply never confirms a write.
   - `getvisusalt` invents a salt for any username.
   - `hashAlg` varies per response.
   - The public key is an SPKI with CERTIFICATE markers and no line breaks.
   - Port 443 can be plain HTTP.
   - `POST` returns 501.
   - `/jdev/sys/info` is an undocumented diagnostics tree.
10. **Most of the control-type breadth is uncovered.** The catalogue in §3 lists 81 types,
    counting the central objects and daytimer variants individually. The fork supports 24 of them,
    16 are partial (6 of those are fiction), and 41 are missing. Most of the missing ones are niche
    (pool, sauna, steak thermometer). A few are common in real installs: Daytimer and the IRC
    daytimers, the central objects, AlarmClock, EnergyFlowMonitor, Hourcounter and UpDownAnalog.
    Wallbox2, a common block, is only partial. ioBroker covers 48 types; this fork has entities for
    40, but 16 of those are partial or fiction (§6).
11. **The most-requested missing feature is the intercom camera.** Six upstream issues ask for it,
    and two other integrations implement it from MJPEG on the intercom (§6). Climate, audio and
    LightControllerV2 depth follow.

---

## 2. Protocol summary for implementers

### 2.1 Transports and ports

| Item | Fact | Tag |
|---|---|---|
| Websocket path | `ws[s]://{host}:{port}/ws/rfc6455`, subprotocol `remotecontrol` | D |
| HTTP API | `GET /jdev/...` (JSON) or `/dev/...` (XML, deprecated); the reply echoes `dev/...` | D |
| Methods | GET only; `POST` → `501 Not Implemented` | O |
| TLS | Gen 2 and Compact only (since Nov 2019). Gen 1 has none, and its "encryption" is application-layer AES (§2.5) | D |
| TLS hostname | certificates cover hostnames only. Use `{ip-with-dashes}.{snr}.dyndns.loxonecloud.com:{port}`; this works locally too (e.g. `192-168-1-47.{snr}.dyndns...:443`) as long as the CloudDNS certificate is in place. With a custom certificate, an IP connection fails verification | D |
| TLS discovery | `GET /jdev/cfg/apiKey` → `httpsStatus` (1 = TLS available, 2 = certificate expired); CloudDNS returns `IPHTTPS`/`PortOpenHTTPS` | D |
| Port 443 | may serve **plain HTTP** (Gen 1: `https://` fails with `WRONG_VERSION_NUMBER`). Never infer TLS from the port | O |
| `/api/*`, `/web/*` | need the web interface (HTML 404 otherwise); `/data/LoxAPP3.json` works without it | O |
| Concurrency | 31 websocket clients with live status ("event slots"; `hasEventSlots` in `jdev/cfg/api`). HTTP connections: 48 on Gen 1, 256 on Gen 2. When full: code 901 or close code 4008 | D |
| Idle timeout | the Miniserver closes a socket that has sent nothing for 5 min. `keepalive` → binary header with identifier 6 | D |
| Auth deadline | authenticate "within the first few seconds", or the reply is `420` and the socket closes; any other command before auth gets `400` | D |
| Case | routes and command words are case-insensitive; **path arguments (usernames) are case-sensitive** | O |

### 2.2 Discovery

| Mechanism | Fact | Tag |
|---|---|---|
| LoxLIVE broadcast | the fork sends `0x00` to UDP 255.255.255.255:7070 and listens on 7071 for `LoxLIVE: … ip:port (Mac …)`. Config does not use it (no 7070/7071 literal) | O (fork) / R |
| Config's method | ICMP + ARP sweep, then `GET /jdev/sys/searchdata` (403 over HTTP as admin); UDP 7090 to extensions, frame layout unknown | R/O |
| MAC = serial | `msInfo.serialNr` is the MAC without colons; `jdev/cfg/api` `snr` has colons. Loxone OUI `50:4F:94` (Gen 2; Gen 1 also uses `EE:E0:00`) | O / I for Gen 1 |
| mDNS | Config resolves `_http._tcp.local`; no Loxone-specific service type | R |
| HA hook | an HA `dhcp` matcher on `504F94*` (plus `EEE000*`) is cheap and reliable [I]; `zeroconf` cannot match | I |

### 2.3 External access

| Path | Request | Response | Tag |
|---|---|---|---|
| CloudDNS (deprecated 2026) | `dns.loxonecloud.com/?getip&snr={snr}&json=true` | `{Code, IP, PortOpen, LastUpdated, IPHTTPS, PortOpenHTTPS}`; Code 200/403/405/409 (unsecure password)/412/418/481/482/483 | D |
| Remote Connect ≥ 17.0 | `connect.loxonecloud.com/{snr}` → 307 Location; `/getip?snr=` → `{"url": …}`; 400/404/500/504 errors | D |
| Remote Connect < 17 | same host, old response; HTTPS/WSS only; no Gen 1; old service supported "at least until end of 2026" | D |
| Websocket via cloud | resolve first: the websocket does **not** follow redirects | D |

### 2.4 Connection bootstrap (recommended order)

1. `GET /jdev/cfg/apiKey` → `snr`, `version`, `key` (hex), `httpsStatus`, `local`, `isInTrust`
   [D][O]. Use it as the reachability probe and the firmware version source. `msInfo` has **no**
   firmware field on fw 17 [O].
2. On HTTP (no TLS), fetch the public key. `jdev/sys/getcertificate` (verify the chain against the
   Loxone root) is documented; `jdev/sys/getPublicKey` (HTTP path, still live) works [D][O]. The
   PEM is labelled `CERTIFICATE` but holds a 1024-bit RSA **SubjectPublicKeyInfo**, on one line
   with no breaks: strip the markers, rejoin and import as SPKI [O].
3. Open the websocket, generate an AES-256 key and IV, RSA-PKCS1v1.5-encrypt `"{key}:{iv}"` and
   send `jdev/sys/keyexchange/{b64}` [D].
4. Authenticate: `authwithtoken/{hash}/{user}`, or `getkey2` + `getjwt` (§2.5).
5. `jdev/sps/LoxAPPversion3` → compare with the cached `lastModified`; download
   `data/LoxAPP3.json` only on a change [D].
6. `jdev/sps/enablebinstatusupdate` → initial value, text, daytimer and weather tables, then
   deltas [D]. Over HTTP this route returns HTML 404 on fw 17 [O]. It is a websocket-only command,
   so this is not a bug.
7. Keepalive every ≤ 60 s (the fork uses 30 s, with a 90 s read timeout).

### 2.5 Authentication and encryption

| Step | Wire form | Notes | Tag |
|---|---|---|---|
| Challenge | `jdev/sys/getkey2/{user}` → `{key, salt, hashAlg}` | `key` and `salt` are hex. **`hashAlg` is per response** (a real user got SHA1, an unknown name SHA256). The salt is a nonce, so never cache it | D/O |
| Password hash | `pwHash = UPPER(hashAlg("{password}:{userSalt}"))` | | D |
| Login hash | `hash = HMAC-{SHA1\|SHA256}(key=hexdecode(key), "{user}:{pwHash}")` → hex; **do not change case** | | D |
| Token | `jdev/sys/getjwt/{hash}/{user}/{permission}/{clientUuid}/{info}` | **must be encrypted** (plain → 400). Returns `token`, `validUntil` (s since 2009), `tokenRights`, `unsecurePass`, `key` | D |
| Permissions | 2 = web (short-lived), 4 = app (weeks); more bits up to 0x10000 (Admin 1, Config 8, Sys-WS 0x100, User-Mgmt 0x800, Trust-JWT 0x4000, …); 0 = Intercom Gen 2 token | the fork asks for 2 | D |
| Token hash | `?tokenHash=true` (≥ 12.2.10.6); token-for-token: `?authHash=True` (≥ 12.2) | | D |
| Use | websocket `authwithtoken/{hash}/{user}`; HTTP `?autht={hash}&user={user}`; since 11.2 the plaintext token is also accepted | | D |
| Refresh | `jdev/sys/refreshjwt/{tokenHash}/{user}` (websocket; HTTP "not verified") | legacy `gettoken/refreshtoken` deprecated; refresh converts them to JWT | D |
| Check | `jdev/sys/checktoken/{tokenHash}/{user}` | fork does not use it | D |
| Kill | `jdev/sys/killtoken/{tokenHash}/{user}` | fork does this on entry removal | D |
| Encrypted cmd | `jdev/sys/enc/{urlenc(b64(AES-CBC("salt/{salt}/{cmd}")))}` (`fenc` also encrypts the reply); rotate with `nextSalt/{old}/{new}/{cmd}` | AES-256-CBC, zero-byte padding, 16-byte IV; RSA-ECB-PKCS1. Not for icons, files or statistics | D |
| Encryption need | application-layer encryption is optional over TLS since 11.2 (`getjwt`/refresh needed it before 11.2.10.22) | HTTP-only Gen 1 still needs it for `getjwt` | D |
| Observed lifetime | refresh about every 5 h observed (permission 2) | | O |

Pitfall [O]: `getvisusalt`/`getkey2` never reject an unknown or mis-cased user. The failure shows up
later as a wrong-password 401, which would send a reauth flow after a *username* problem. A cheap
discriminator is two calls in a row: if the salt changes and `hashAlg` is SHA256, the user is
unknown.

### 2.6 Secured commands and secured details

- **Secured command [D]:** `getvisusalt/{user}` → `{key, salt, hashAlg}`; then
  `visuHash = UPPER(hashAlg("{visuPw}:{salt}"))`, `hash = HMAC(key, visuHash)`, and send
  `jdev/sps/ios/{hash}/{uuid}/{cmd}`. Code 200 means OK; **Code 500 means a wrong password**.
- **Check without acting [D] (≥ 16.0):** `jdev/sps/checkuservisupwd/{hash}`. Use it to validate a
  code entered in a config or options flow.
- **Per user [R]:** the visualisation password belongs to a *user* (`visupass` in the user
  record). `isSecured` belongs to a *control* (1 of 36 controls on the device [O]).
- **Not in Config [R]:** `jdev/sps/ios` does not appear in Config 17.2.8.28. That is absence in the
  binary, not proof; the v17 document still specifies it.
- **Secured details [D]:** `jdev/sps/io/{uuid}/securedDetails` must be requested encrypted. It
  carries intercom `videoInfo` (`streamUrl`, `alertImage`, `user`, `pass`) and `audioInfo` (SIP
  host, user, pass).

### 2.7 Framing

| Header byte | Meaning | Tag |
|---|---|---|
| 0 | always `0x03` | D |
| 1 | identifier: 0 text, 1 binary file, 2 value table, 3 text table, 4 daytimer table, 5 out-of-service (no payload; the socket then closes, e.g. during an update), 6 keepalive reply, 7 weather table | D |
| 2 | bit 0 = **estimated** size (gateway setups); an exact header always follows | D |
| 4–7 | payload length, uint32 LE | D |

Event layouts, all little-endian [D]:
- **Value table:** 24 bytes per entry: UUID (16) + float64.
- **Text table:** UUID + icon UUID + uint32 length + UTF-8 text, padded to a multiple of 4.
- **Daytimer table:** UUID, float64 default value, int32 n; then n × {int32 mode, int32 from
  (min since midnight), int32 to, int32 needActivate, float64 value}.
- **Weather table:** UUID, uint32 lastUpdate (s since 2009 UTC), int32 n; then n ×
  {int32 timestamp, weatherType, windDirection, solarRadiation, relativeHumidity; float64 temperature,
  perceivedTemperature, dewPoint, precipitation, windSpeed, barometricPressure}.

UUID byte order: `Data1` uint32 LE, `Data2`/`Data3` uint16 LE, `Data4` 8 raw bytes. String form:
`%08x-%04x-%04x-%02x…`.

### 2.8 Response codes, close codes, and the LL algebra

**HTTP/LL codes [D]:**
- 400: bad request, or a command before auth.
- 401: unauthorised, or an encrypted request could not be decrypted.
- 403: insufficient rights.
- 404: unknown command.
- 420: authentication timeout.
- 423: user disabled. On NfcCodeTouch, 423 means "not permitted now".
- 429: brute force (code changes).
- 409/406: code in use / invalid code.
- 500: failed (wrong visualisation password on `ios`).
- 503: restarting.
- 901: maximum concurrent connections.

**Websocket close codes [D]:**
- 4003: blocked after too many failed logins (closes right after it opens).
- 4004: some user changed.
- 4005: the connected user changed.
- 4006: the connecting user is disabled.
- 4007: firmware update running.
- 4008: no event slot free.

The fork maps 4003 and 4006. **4004/4005 should trigger a silent reconnect plus a token check,
4007 a back-off, and 4008 a repair issue** [I].

Loxone's own client, lxcommunicator, also handles codes that are not in the PDF [X]:
- **477**: invalid token. Treat it like 401 and reauthenticate with the password.
- 426: Miniserver update required.
- 423: forbidden (e.g. an NFC output).
- 201 and 301.
- 700–705: CloudDNS errors.

**LL algebra [O]:** these rules are not documented but were verified on fw 17:

| Reply shape | Meaning |
|---|---|
| `Code 200` + `"0"` | an unknown command **or** a real zero. A command reply therefore never proves a write; read the state back |
| `Code 500` | the command name exists |
| HTML `<errorcode>404` with no `LL` | the route is unknown |
| `LL Code 404` | the command is unknown |
| Bare JSON (`getReadings`) | success, with no envelope |
| `LL` key spelling | `getkey2`/`getvisusalt` use lowercase `code` with a JSON object; most other endpoints use `Code` with a string |

Branch on the payload, not on the transport.

### 2.9 Structure file essentials

**`msInfo` [D/O]:**
- `serialNr`, `msName`, `projectName`, `localUrl`, `remoteUrl`, `hostname` (≥ 13.3)
- `tempUnit` (0 °C / 1 °F), `currency`, `location`, `latitude`/`longitude`/`altitude` (≥ 12.1)
- `miniserverType`: 0 Gen 1, 1 Go Gen 1, 2 Gen 2, 3 Go Gen 2, 4 Compact
- `currentUser{name, uuid, isAdmin, changePassword, userRights}`
- `languageCode` [O]
- The heating and cooling period fields are deprecated; use `jdev/sps/calendargetheatperiod` and
  `calendargetcoolperiod`.

**`globalStates` [D]:**
- `sunrise`: documented in *seconds* since midnight.
- `sunset`: documented in *minutes*. This inconsistency is in the document itself; verify before use.
- `notifications`: push messages `{uid, ts, type 10, title, message, data{lvl 1/2/3, uuid}}`.
- `miniserverTime`, `favColors`, `favColorSequences`, `liveSearch`, `modifications`.

The device additionally publishes these undocumented states [O]: `operatingMode`, `hasInternet`,
`cloudservice`, `plannedTasks`, `pastTasks` (task scheduler), `userSettings`, `userSettingsTs`,
`propsVersion` and `trustVersion`.

**Other top-level sections [O]:**
- `operatingModes`: ids 0…11 and −1…−6; the names are project text.
- `modes`, `rooms`, `roomGroups`, `cats`: category `type` is lights, indoortemperature, shading
  or media; ≥ 17.0 adds `colorShade`.
- `weatherServer`, `times`, `caller`, `mailer`, `mediaServer`, `autopilot` (automatic rules, with
  `changed`/`history` states) and `messageCenter`.

**Control fields [D]:**

| Field | Meaning |
|---|---|
| `type == ""` | do not visualise |
| `restrictions` bits | 0/4 = referenced only (internal/external), 1/5 = read-only (internal/external) |
| `hasControlNotes` | notes via `jdev/sps/io/{uuid}/controlnotes` (≤ 500 chars) |
| `preset{uuid,name}` | reset with `/dev/sps/resettodefaultall/{presetUuid}` |
| `links` | uuid list of linked controls |
| `details.jLockable` + state `jLocked` | JSON `{locked: 0/1 visu/2 logic, reason}`; lock with `/jdev/sps/io/{uuid}/lockcontrol/{0\|1}/{reason}` and unlock with `/unlockcontrol` — **admin only** |
| `details.hasHistory` | `jdev/sps/io/{uuid}/gethistory` → `[{ts, what, trigger, impacts[], triggerType (user\|control\|logic\|automaticRule\|scene\|centralGw\|device\|generic), triggerUuid}]` (≥ 14.5) |

**Device counts [O]:**
- 36 top-level controls, 84 including `subControls`. Sub-controls are inline, with no parent
  indirection.
- All 36 carry `name/type/uuidAction/cat/defaultRating/isFavorite/isSecured/restrictions/details/states`.
- 25 have a `room`, 21 have `subControls`, 7 have `statistic`.
- Type mix: 20 LightControllerV2 (36 Dimmer, 8 Switch and 3 ColorPickerV2 sub-controls), 7 Meter,
  2 Switch, 2 LightsceneRGB, 1 each of Alarm, Gate, Jalousie, NfcCodeTouch and Ventilation.

**Icons [D]:**
- Fetch `{iconUuid}.svg` or `.png` over the websocket or HTTP.
- A text reply is an SVG; a binary reply is a PNG.
- Icons are cacheable per Miniserver.
- The `Status` block references icons by UUID; v13.1+ uses `iconAndColor` JSON instead.

### 2.10 Statistics

| Generation | Discovery | Fetch | Format | Tag |
|---|---|---|---|---|
| v1 `statistic` | `{frequency 0–12, outputs[{id, name, format, uuid, visuType 0 line/1 digital/2 bar}]}` | `statistics.json[/{uuid}]`, `statisticdata.xml/{uuid}/{YYYYMM[DD]}`, `binstatisticdata/{uuid}/{date}` (websocket); HTTP `/stats/...` | binary: uint32 **s since 2009, local Miniserver time** + float64 × outputs | D |
| v2 `statisticV2` | `groups[{id, mode, accumulated, dataPoints[{title, format, output}]}]`; `jdev/sps/getStatisticInfo/{uuid}` → `[{id, activeSince}]` | `dev/sps/getStatistic/{uuid}/{raw\|diff}/{fromUtc}/{toUtc}/{all\|hour\|day\|month\|year}/{groupId}[/{output}]` over HTTP **or** the websocket | binary: uint32 **unix UTC** + float64 per requested output | D |

Notes:
- The device's 7 Meters use v1 with `frequency: 6` (hourly average) [O].
- `getReadings` is a snapshot, not history [O].
- `setMeterReading/{0|1}/{idx}/{value}` and `convertStats/` exist in Config [R]. They are writes;
  do not use them.

### 2.11 Weather

**Structure [D/O]:**
- `weatherServer.states{actual, forecast}`: forecast covers 96 h.
- `format` per quantity: the device has `%.1f°`, `%.0f%%`, `%.0fkm/h`, `%.1fl/m²/h`, `%.0fhPa` [O].
- `weatherTypeTexts`: 29 entries on the device.
- `weatherFieldTypes`: 22 entries, each with `{id, name, analog, unit?, format?}`. Ids are 1–11 and
  26–36; units include °C, km/h, l/m²/h and hPa [O].

**Values:** they arrive only through identifier-7 tables; the entry layout is in §2.7. Map
`weatherType` to an HA condition by the Loxone type id, not by the localised text.

### 2.12 System information and health

| Endpoint | Content | Tag |
|---|---|---|
| `/jdev/cfg/api` | `snr`, `version`, `hasEventSlots`, `isInTrust`, `local` | D/O |
| `/jdev/cfg/apiKey` | `snr`, `version`, `key`, `httpsStatus`, `local` | D/O |
| `/jdev/sys/info` | **undocumented** XML tree. Attributes: `Version`, `ContentVersion` (a counter, not a schema), `Boot`, `Load`, `IP`, `Name`. Children: `WatchdogWarnings`, `RebootReason`, `CrashedPicoC`, `CarrierErrors`, `SdUsage`, `SDerrors`, `SDlocks`, `MaxHeap`, `RdPerf`/`WrPerf`, `AuthErrors`, `SocketErrors`, `NTPErrors`, `WeatherErrors`, `MailErrors`, `Link`/`LAN` day counters | O |
| `/jdev/sys/getcertinfo` | TLS certificate info (empty on Gen 1) | O |
| `/jdev/sps/status`, `jdev/sps/state` | SPS status | R |
| `jdev/sps/getstatsdate` | date of `statistics.json` | D |
| `messageCenter` section | the System Status, with state `changed`. Entries are fetched separately; the fork already turns them into repairs | D / fork |

### 2.13 Audioserver, intercom, NFC and user management

**Audioserver [D]:**
- The `mediaServer{type 2 Audioserver/Compact, 1 Music Server, 0 Casatunes; host, MAC, localIP}`
  section lists the servers. The device's section is empty [O].
- The Audioserver has its **own** websocket API: clients connect to it directly, and remotely
  through a Miniserver proxy. Loxone documents its existence but not its protocol. This is what
  carries track metadata, cover art, queues, favourites and grouping, so a real media player needs
  it.

**Audioserver protocol, as reverse-engineered by the community [X]:**
- Port 7091, subprotocol `remotecontrol`.
- A listen-only connection needs no auth and pushes `audio_event`s keyed by `playerid` (that is
  AudioZoneV2 `details.playerid`).
- Commands need `secure/authenticate` with an RSA-wrapped JWT.
- Details are in §6.1.

**Intercom (v1) [D]:**
- `securedDetails.videoInfo.streamUrl` is MJPEG or JPEG. Replace `cloudDNS` with the resolved IP,
  and `remoteConnect` with `https://{adoptedip}.{snr}.dyndns.loxonecloud.com:{port}`.
- `lastBellEvents` holds `YYYYMMDDHHMMSS|…` stamps; images are at `camimage/{uuid}/{timestamp}`.
- `lastBellTimestamp` is available from 12.2.9.14.

**IntercomV2 [D]:**
- Details: `deviceUuid`, `serialNo`, `trustAddress`/`trustMember` (12.4).
- States: `address` (the resolved IP), `bell`, `muted`, `answers`, `deviceState`, video settings.
- Commands: `answer`, `playTts/{idx}`, `mute/{0|1}`, `setAnswers/...`, video settings, and
  `getnumberbellimages`.
- The video comes from the intercom device itself. JWT permission `0` is the "token used to
  authenticate with the Intercom Gen. 2".
- The stream URL is not in the structure file. homebridge-loxone-proxy uses
  `http://<address>/mjpg/video.mjpg` for v2, and the `alertImage` host with `/mjpg/video.mjpg` and
  `/jpg/image.jpg` plus Miniserver basic auth for v1 [X].

**NFC Code Touch [D]:**
- Commands: `output/{n}` (423 = not permitted), `history` (JSON entries with `ts`, `output`,
  `type 0–13`, `user`, `description`), `codes` and `code/create|update|activate|deactivate|delete`,
  `nfc/startlearn` and `nfc/stoplearn`.
- `historyDate` and `codeDate` are in milliseconds.
- Code changes can return 409/406/429. Users and groups are managed through the Sys-WS and
  User-Mgmt permissions.

**Time bases (a classic bug source) [D]:**

| Time base | Used by |
|---|---|
| Seconds since 2009-01-01 **UTC** | token `validUntil`, weather `lastUpdate`, SpotPrice `cycleFrom`, IRCv2 `overrideEntries`, Wallbox `activeUntil` |
| Seconds since 2009 **local time** | v1 binary statistics, AlarmClock `nextEntryTime` [I] |
| Unix seconds | `armedAt`, `nextLevelAt`, `overwriteUntil`, StatisticV2, Wallbox2 `session` |
| Unix milliseconds | NFC `historyDate`/`codeDate` |
| Seconds since midnight | AlarmClock `alarmTime`, `sunrise` |
| Minutes since midnight | daytimer entries, `sunset` |

---

## 3. Control type catalogue (Structure File v17)

**Priority:**
- **P1**: in most installs.
- **P2**: common.
- **P3**: niche or specialised.

Evidence for priority: the maintainer's device [O], the other implementations' support lists [X],
and Loxone's product focus (energy blocks since 13.x) [I].

### 3.1 Lighting

| Type | Key states | Key commands | Sub-controls | Best HA mapping | Prio | Status |
|---|---|---|---|---|---|---|
| LightControllerV2 | `activeMoods`, `moodList`, `favoriteMoods`, `additionalMoods`, `circuitNames`, `daylightConfig`, `presence` | `changeTo/{id}`, `addMood/`, `removeMood/`, `plus`, `minus`, `learn/{id}/{name}`, `presence/{on,off}` | Dimmer, ColorPickerV2, Switch per circuit plus master | `light` (effects = moods), `scene` per mood, `switch` presence; **better:** `select` "active mood" plus multi-mood via service, sub-lights enabled by default for HA-native control | P1 | supported (moods 0/778 off rule unverified #29) |
| Dimmer / EIBDimmer | `position`, `min`, `max`, `step` | `on`, `off`, `{pos}` | — | `light` brightness scaled to min/max | P1 | supported |
| ColorPickerV2 | `color` (`hsv()`/`temp(b,K)`), `sequence`, `sequenceColorIdx` | `hsv()`, `temp()`, `setBrightness/`, `daylight()`, `setSequence/…` | — | `light` HS + color_temp (TWMin/TWMax), effect "daylight"/sequence | P1 | supported (no sequences/daylight) |
| Switch (as LCV2 circuit) | `active` | `on`, `off` | — | `light` on/off | P1 | supported |
| LightController (v1) | `activeScene`, `sceneList` | `{n}`, `on` (scene 9), `off`, `plus`, `minus` | ColorPicker (v1) | `light` + scenes/select | P3 (legacy) | missing |
| ColorPicker (v1) | `color` (`hsv`/`lumitech`), `favorites` | `on`, `off`, `hsv()`, `lumitech()` | — | `light` | P3 | missing |
| LightsceneRGB | `activeScene`, `color`, `red/green/blue` [O] | `{n}`, `on`, `off`, `{n}/learn` | — | `light` + `select` scenes. **No colour-set command is documented** | P3 | partial (writes unverified, inconclusive live) |
| CentralLightController | — (details.controls) | `selectedcontrols/{ids}/{on\|reset}`, `setMoods/{uuid:mood,…}` | — | `button`s "all on/off", `scene` | P2 | missing |

### 3.2 Shading, openings and access

| Type | Key states | Key commands | Best HA mapping | Prio | Status |
|---|---|---|---|---|---|
| Jalousie | `position` (0 = up), `shadePosition`, `up`/`down`, `targetPosition[Lamelle]`, `autoAllowed`/`autoActive`, `safetyActive`, `locked`, `infoText`, `deviceState`; details `animation`, `isAutomatic`, `type` 348/502 | `FullUp`, `FullDown`, `up`/`UpOff`, `down`/`DownOff`, `stop`, `shade`, `auto`, `NoAuto`, `manualPosition/0-100`, `manualLamelle/`, `manualPosBlind/p/l` | `cover` (blind/shutter/curtain/awning) + tilt; `switch` sun automation; `binary_sensor` safety/locked/problem (deviceState); `event` from `gethistory`. Never expose end-position adjustment | P1 | supported (sun auto as `select`; no safety/lock/problem sensors) |
| Gate | `position` (1 = open), `active` −1/0/1, `preventOpen`/`preventClose` | `open`, `close`, `stop`, `forceOpen`, `forceClose`, `PartiallyOpen` (14.2), `getState` (16.2) | `cover` garage/gate (from `animation`); `button` partial open; `binary_sensor` obstruction from `prevent*` | P1 | supported (stop unverified #34) |
| Window | `position` (1 = open), `direction`, `targetPosition`, `lockedReason`, `type` (15.3) | `fullopen`, `fullclose`, `moveToPosition/0-100`, `slightlyOpen`, `stop`, jog `open/on\|off`, `close/on\|off` | `cover` window | P2 | supported |
| WindowMonitor | `windowStates` (bitmask CSV: 1 closed, 2 tilted, 4 open, 8 locked, 16 unlocked), `numOpen/Closed/Tilted/Offline/Locked/Unlocked` | — | per-contact `binary_sensor` window/lock, counters `sensor` | P2 | supported |
| CentralJalousie / CentralGate / CentralWindow | — | `selectedcontrols/{ids}/{cmd}` | `button`s or a group cover | P2 | missing |
| NfcCodeTouch | `historyDate`, `codeDate`, `deviceState` bitmap, `nfcLearnResult`, `keyPadAuthType`, plus observed `lastuser`/`lastcode`/`lasttag`/`lastid`/`events` | `output/{n}`, `history`, `codes`, `code/*`, `nfc/*` | `event` (access granted/denied, with user and type from `history`); `button` per output (secured!); `sensor` last user; never codes or tags | P2 | partial (sensor + bus event; no output buttons; `history` unused) |
| MailBox | `packetReceived`, `mailReceived`, `notificationsDisabledInput`, `disableEndTime` | `confirmPacket`, `confirmMail`, `disableNotifications/{s}` | `binary_sensor` ×2, `button` confirm | P3 | missing |

### 3.3 Climate and HVAC

| Type | Key states | Key commands | Best HA mapping | Prio | Status |
|---|---|---|---|---|---|
| IRoomControllerV2 | `tempActual`, `tempTarget`, `activeMode` 0–4, `operatingMode` −1…5, `currentMode`, `comfortTemperature[Cool]`, `comfortTolerance`, `absentMin/MaxOffset`, `frost/heatProtectTemperature`, `comfortTemperatureOffset`, `overrideEntries`, `openWindow`, `capabilities`, `co2`, `humidityActual` (15.1), `fan`, `ventMode` (16.2), `co2Target` (16.3), `shadingOut` | `override/{modeId}/[{until}]/[{temp}]`, `stopOverride`, `setComfortTemperature[Cool]/`, `setComfortTolerance/`, `setAbsentMin/MaxTemperature/`, `setManualTemperature/`, `setOperatingMode/`, `setComfortModeTemp/`, `increase/decreasetemperature/{amt}`, `setFan/`, `setAirDir/`, `activatePresenceSchedule`, `set/` (daytimer) | `climate` (presets = eco/comfort/away=building protection/manual; HVAC modes from operatingMode; fan/swing when `linkedAcControls`/`linkedFancoils`); `sensor` CO2/humidity; `binary_sensor` window open; `number` comfort/eco temperatures (config category); daytimer as calendar/schedule (§4) | P1 | supported (deepest platform). Gaps: inc/dec, fan/airflow, CO2/humidity sensors, `{until}` timer, override arg order |
| IRoomController (v1) | `tempActual/Target`, `mode` 0–6, `serviceMode`, `temperatures[]`, `override`, `manualMode`, `stop` | `mode/`, `service/`, `starttimer/`, `stoptimer`, `settemp/{id}/{v}` | `climate` | P3 | partial (unverified) |
| ClimateController | `controls[{uuid,demand}]`, `currentMode`, `autoMode`, `serviceMode`, `heating/coolingTempBoundary`, `actual/averageOutdoorTemp`, `nextMaintenance`, `standbyReason`, `excessEnergy` | `autoMode/{-1..2}`, `setServiceMode/`, `setHeating/CoolingBoundary/`, `ventilation/`, `resetMaintenance` | `select` mode, `sensor`s (outdoor, demand, standby reason, maintenance timestamp), `button` reset maintenance | P2 | partial (summary sensor only) |
| ClimateControllerUS | `mode`, `currentStatus` bitmask, `stage`, `humidity`, `demandHeat/Cool`, `fan`, timers | `setMode/`, `startmodetimer/…`, `ventilation/`, `useEmergency/` | `climate` (heat_cool + aux heat) + sensors | P3 (US) | partial |
| AcControl | `status`, `mode` 1–5, `fan` 1–6, `ventMode` 1–7, `temperature`, `targetTemperature`, `pauseUntil`, `pauseReason`, `silentMode`, `override`, `minTemp/maxTemp` | `on`, `off`, `toggle`, `setTarget/`, `setMode/`, `setFan/`, `setAirDir/`, `setoverride/…`, `startpause/`, `cancelpause`, `setsilentmode/` | `climate` with fan + swing, `binary_sensor` paused | P2 | supported |
| Ventilation | `speed`, `mode`, `activeTimerProfile`, `ventReason`, `overwriteUntil`, `presence`, `humidityIndoor`, `airQualityIndoor`, `temperatureIndoor/Outdoor/Target`, `controlInfo` | `setTimer/{interval}/{speed}/{modeId}/{profileIdx}`, `setTimer/0`, `setAbsence/PresenceMin/Max/`, `ackFilterChange` | `fan` percentage (= timed override; profile duration per option) + preset modes = `timerProfiles` names + "Automatic" (= `setTimer/0`); `sensor` CO2/humidity/temperatures; `number` presence/absence min/max; `button` ack filter; `repairs` from `controlInfo` | P2 | **fiction** (preset via `setMode`, reads `mode`) |
| Heatmixer | `tempTarget`, `tempActual` | — | `sensor` ×2 | P3 | missing |
| SolarPumpController | `bufferTemp0–4`, `bufferState0–4`, `collectorTemp`, `heatOverload` | — | `sensor`s | P3 | missing |
| Daytimer / IRCDaytimer / IRCV2Daytimer / PoolDaytimer | `mode`, `modeList`, `value`, `override`, `entriesAndDefaultValue` (daytimer table, id 4), `needsActivation`, `resetActive` | `startOverride/{v}/{s}`, `stopOverride`, `set/{n}/{entries}`, `default/`, `pulse` | `sensor`/`binary_sensor` current value; `calendar` (read-only, one event per entry for today and tomorrow) [I]; services for override; the IRCv2 custom-temperature decoding as in §1 | P2 | missing (table discarded) |

### 3.4 Energy and EV

| Type | Key states | Key commands | Best HA mapping | Prio | Status |
|---|---|---|---|---|---|
| Meter | `actual`, `total`, `totalNeg`, `storage`, `totalDay/Week/Month/Year`, `totalNegDay…`; details `type` uni/bi/storage, `actualFormat`, `totalFormat`, `totalFormatNeg`, `storageFormat`, `storageMax` | `reset` | `sensor` power (measurement), energy `total_increasing` (total, totalNeg as export), battery % from `storage/storageMax`; period totals disabled; LTS backfill (§4) | P1 | supported (no period totals, storage %, statisticV2) |
| EnergyFlowMonitor | `Ppwr`, `Gpwr`, `Spwr`, `Pre`, `Pri`, `CO2`, `actual0…N`; details `nodes` tree (Grid/Storage/Production/Load/Wallbox/Group) | `getNodeValue/{view}/{uuids}`, `get/{actual\|day\|week\|month\|year\|lifetime}` | grid, production, storage power `sensor`s; import/export price; **the energy-dashboard anchor** (node ctrlUuids → Meter sensors); totals via StatisticV2 | P1 for new installs | missing |
| EnergyManager2 | `Gpwr`, `Spwr`, `Ppwr`, `Ssoc`, `MinSoc`, `MaxSpwr`, `loads` JSON | `setMinSoc/`, `setMaxSpwr/`, `{loadUuid}/activate\|deactivate\|automatic`, `manage` | `sensor`s, `number` MinSoc/MaxSpwr, `select` per load (auto/on/off) | P2 | **fiction** (Meter loop finds no keys) |
| EnergyManager (v1) | `currentPower`, `currentBat`, `loads` | `trigger/{id}`, `turnOn/{id}`, `turnOff/{id}` | `sensor`s + `switch` per load | P3 | fiction |
| Wallbox2 (wire type to confirm) | Meter states `actual`/`total` + `connected`, `enabled`, `active`, `loadshed`, `phaseSwitching`, `mode`, `limit`, `modeUnplug`, `session` JSON, `pricePerkWh`, `limitedBy`, `temporaryLimitation`; details `min`, `max`, `modes` | `allow/on\|off`, `setmode/{1-5,99}`, `manualLimit/{kW}`, `modeUnplug/`, `updateMode/…` | `switch` allow charging, `select` mode, `number` manual limit, `binary_sensor` plugged in/charging, `sensor` power/energy/session energy/cost; `event` session end from the Tracker sub-control | P2 (growing) | partial (registered as "Wallbox", Meter registers only) |
| WallboxManager | `Cp`, `Ap`, `Peco`, `Pmax`, prices, `actual0..N`, `limitedBy0..N` | `getNodeValue/` | `sensor`s | P3 | missing |
| CarCharger (Gen 1) | `status`, `charging`, `connected`, `power`, `energySession`, `limitMode`, `currentLimit` | `charge/on\|off`, `limitMode/`, `limit/` | as Wallbox2 | P3 | missing |
| PowerUnit | `outputPower`, `CP1–CP7`, `fuse` bitmask, `supplyTimeRemaining`, `batteryStateOfCharge`, `deviceInfo` bitmask | — | `sensor` per output, battery, `binary_sensor` fuse tripped/backup active/overheat | P3 | **fiction** |
| SpotPriceOptimizer | `current` price, `active`, `demand`, `period`, `minRuntime`, `forecastsTimestamp`, `cycleFrom/Until` | `start/{h}/{h}`, `cancel`, `getForecasts`, `getCheapestForecasts/…` | `sensor` current price (HA "current electricity price" attribute + forecast attribute), `binary_sensor` active, `button` start/cancel | P2 (dynamic tariffs) | missing |
| PvProductionForecast | `today`, `tomorrow`, `after`, `period`, `ready`, `timestamp` | `getForecasts` (hourly kWh) | `sensor` energy forecast; HA **energy solar forecast platform** (`energy` platform `async_get_solar_forecast`) | P2 | missing |
| LoadManager | `currentPower`, `maxPower`, `availablePower`, `maxPowerExceeded`, `lockedLoads`, `statusLoads` | — | `sensor`s + `binary_sensor` | P3 | missing |
| Fronius (Energy Monitor) | `prodCurr`, `consCurr`, `gridCurr`, `batteryCurr`, `stateOfCharge`, `prod*Day/Month/Year/Total`, `earnings*` | — | `sensor`s (energy dashboard) | P3 (legacy) | missing |

### 3.5 Security and safety

| Type | Key states | Key commands | Best HA mapping | Prio | Status |
|---|---|---|---|---|---|
| Alarm | `armed`, `armedAt`, `level` 1–6, `nextLevel`, `nextLevelAt`, `disabledMove`, `startTime`, `events` [O]; Tracker sub-control | `on[/0\|1]`, `delayedon[/0\|1]` (/0 = movement off, **verified**), `off`, `quit`, `dismv/{0\|1}` | `alarm_control_panel` (triggered when `level > 0`; pending/arming from `armedAt`); `button` acknowledge (`quit`); `switch` motion; `event` alarm level change; `sensor` level | P1 | supported (no quit, no level event) |
| SmokeAlarm | `level` (1 pre, 2 main), `alarmCause` bitmask (smoke/water/temp/arc), `testAlarm`, `acousticAlarm`, `timeServiceMode`, `areAlarmSignalsOff` | `mute`, `confirm`, `servicemode/{s}`, `startDrill` | `binary_sensor` smoke / moisture / heat by cause bits, `button` mute/confirm, `switch` service mode | P2 | partial |
| AlarmChain | `activeAlarmType` bitmap, `activeAlarmText`, `nextAlarmText`, `nextAlarmLevelAt` | `quit` | `binary_sensor` + `event` + `button` | P3 | missing |
| AalSmartAlarm / AalEmergency | `alarmLevel`/`status`, `alarmCause`, `disableEndTime` | `confirm`/`quit`, `trigger`, `disable/{s}`, `startDrill` | `binary_sensor` + `button`s | P3 | missing |
| PresenceDetector | `active`, `activeSince`, `locked`, `infoText`, `time` | `time/{s}`, `presence/{s}`, `deactivate/{s}` (v17) | `binary_sensor` occupancy; `number` overrun time; services for timed presence on/off | P1 | partial + fiction (illuminance/noise) |
| CentralAlarm | — | `selectedcontrols/{ids}/{on\|off\|quit\|delayedon}` | an `alarm_control_panel` group | P3 | missing |

### 3.6 Media, communication and notification

| Type | Key states | Key commands | Best HA mapping | Prio | Status |
|---|---|---|---|---|---|
| AudioZoneV2 | `serverState`, `clientState`, `playState`, `power`, `volume`, `volumeStep`, `defaultVolume`, `maxVolume`, `alarm/bell/buzzer/ttsVolume`, `bluetooth`, `isLocked`, `presenceFrom/To`; details `server`, `playerid`, `volumeModes`, `groupObjects`, `playerGroup` | `play`, `pause`, `prev`, `next`, `volume/{v}`, `volUp`, `volDown`, `tts/{text}/{vol}`, `playZoneFav/{id}`, `bluetooth/{0\|1}`, `presence/{on\|off}` | `media_player` (play/pause/next/prev/volume, `play_media` for favourites and TTS); `tts`-like `notify`/service; `switch` bluetooth; metadata, browse and group only through the Audioserver API | P1 where an Audioserver exists | **fiction** (mute/source/on/off/metadata) + partial |
| AudioZone (Music Server v1) | `playState`, `power`, `volume`, `songName`, `artist`, `album`, `cover`, `progress`, `duration`, `shuffle`, `repeat`, `source`, `sourceList` | `play`, `pause`, `on`, `off`, `volume/`, `source/{1-8}`, `shuffle`, `repeat/`, `progress/` | `media_player` (full metadata on the Miniserver!) | P3 (legacy) | missing |
| CentralAudioZone | — | `selectedcontrols/{ids}/{play\|pause\|volup\|voldown}` | `button`s | P3 | missing |
| Intercom | `bell`, `lastBellEvents`, `lastBellTimestamp`, `version`; secured `videoInfo` | `answer`; Pushbutton outputs `pulse` | `camera` (MJPEG from `streamUrl`), `event` doorbell, `button` outputs, `image` last bell picture (`camimage/…`) | P2 | partial (no camera/image) |
| IntercomV2 | `bell`, `address`, `muted`, `answers`, `deviceState`, video settings | `answer`, `mute/`, `playTts/{idx}`, `setAnswers/…` | `camera` (from the device at `address`), `event` doorbell, `button` outputs, `switch` mute, `select` play answer, `binary_sensor` connectivity | P1 where present | partial (no camera) |
| Remote (Media controller) | `mode`, `active`, `timeout`; details `modeList` | `mode/{id}`, `on`, `off`, `reset`, `play`, `pause`, `volplus`, `dirup`, `num{x}` … | `remote` entity (`send_command`), `select` mode | P3 | missing |
| TextState / TextInput / InfoOnlyText | text | `{text}` (TextInput) | `sensor` / `text` | P2 | supported |
| Tracker | `entries` (`|`-separated, `\x14` newlines) | — | `event` per new entry (logbook) rather than a 255-character sensor | P2 | partial |
| Webpage / Application | details `url`, `urlHd` | — | none; could become a configuration URL or attribute | P3 | missing (fine) |
| MessageCenter (section) | `changed` | (entries via the System Status service) | `sensor` severity + repairs | P2 | supported |

### 3.7 Inputs, sensors and logic

| Type | Key states | Key commands | Best HA mapping | Prio | Status |
|---|---|---|---|---|---|
| Switch | `active`, `lockedOn` | `on`, `off` | `switch` | P1 | supported |
| Pushbutton | `active`; details `type` 511 = scene, 71 = VI | `pulse`, `on`, `off` | `button`; **type 511 → `scene`**; `event` on `active` edges | P1 | supported (no scene mapping, no event) |
| TimedSwitch | `deactivationDelay`, `deactivationDelayTotal`; `isStairwayLs` | `on`, `off`, `pulse` | `switch` + remaining-time `sensor` | P2 | supported |
| InfoOnlyAnalog / InfoOnlyDigital | `value` / `active`; details `format`, `text.on/off` | — | `sensor` / `binary_sensor` | P1 | supported |
| Slider / UpDownAnalog | `value`, `error`; details `min`, `max`, `step` | `{value}` | `number` | P2 | Slider supported; **UpDownAnalog missing** |
| ValueSelector | `value`, `min`, `max`, `step` (states) | `{value}` | `number` | P2 | supported |
| UpDownDigital | — | `UpOn`/`UpOff`/`PulseUp`, `DownOn`/`DownOff`/`PulseDown` | 2 `button`s (Pulse*) | P3 | supported (sends `UpOn`; `PulseUp` is the documented pulse) |
| Radio | `activeOutput` | `{id}`, `reset`, `next`, `prev` | `select` | P2 | supported |
| Hourcounter | `total`, `remaining`, `overdue`, `overdueSince`, `active`, `lastActivation` | `reset`, `resetAll` | `sensor` (duration), `binary_sensor` overdue (problem), `button` reset | P2 | missing |
| StatusMonitor | `numState0–9`, `numDef`, `inputStates` | — | `sensor` counts | P3 | missing |
| PulseAt | `isActive`, `startTime`, `pulseDuration` | `setTime/`, `pulse`, … | `time` entity + `button` | P3 | missing |
| Sequential | `activeSequence`; details `sequences` | `triggerSequence/{id}` | `select` | P3 | missing |
| Irrigation | `currentZone`, `zones` JSON, `rainActive`, `expectedPrecipitation`, `rainTime` | `start`, `startForce`, `stop`, `select/{zone}`, `setDuration/…` | `valve` per zone (HA `valve` platform) or `switch` + `sensor`s | P3 | missing |
| PoolController | many (temperatures, cycle, valve, pump, cover) | many | `water_heater`/`climate` + `cover` + `select` cycle + `sensor`s | P3 | missing |
| Sauna | `active`, `power`, `tempActual`, `tempBench`, `tempTarget`, `timer`, `mode`, `humidity*`, `error` | `on`, `off`, `temp/`, `humidity/`, `mode/`, `starttimer` | `climate` (heat only) + `sensor`s | P3 | missing |
| SteakThermo (Touch & Grill) | temperatures, targets, alarms, timer, battery | `setSensor/…`, `startTimer`, `quitAlarm` | `sensor`s, `number` targets, `event` alarm | P3 | missing |
| AlarmClock | `isEnabled`, `isAlarmActive`, `entryList`, `nextEntryTime`, `snoozeTime` | `snooze`, `dismiss`, `entryList/put/…`, `setRingDuration/` | `sensor` next alarm (timestamp), `binary_sensor` ringing, `button` snooze/dismiss, `event` ring | P2 | missing |
| SystemScheme, MsShortcut | layout and links only | — | none (MsShortcut can feed multi-Miniserver discovery) | P3 | missing (fine) |

### 3.8 Registry-only and undocumented types worth knowing [R]

- **`EIBDimmer`:** handled, but not in the v17 document.
- **`AudioGroup`/`AudioPlayerGroup`:** audio grouping.
- **`CentralPresence`:** listed among the central objects, but without a command list.
- **`PresenceController`** and **`DaylightController`:** human-centric lighting.
- **`AutomaticScene`/`AutoPilotRule`:** "Automatic rules" and scenes from the app. The `autopilot`
  section on the device has `changed`/`history` states; the API is documented as not public.
- **`TaskScheduler`:** fits the `plannedTasks`/`pastTasks` global states.
- **`Trust`/`TrustM`:** Loxone Trust (multi-Miniserver).
- **`WallDisplayController`/`TouchDisplayController`, `FanController`, `Valve`, `Heatmixer2`.**

Config can create all of these, but none has been seen in a `LoxAPP3.json`. The integration must
stay **tolerant of unknown types**: log them once at DEBUG and expose nothing.

---

## 4. Cross-cutting features users would value

| Feature | What the protocol offers | Proposed HA design | Fork today |
|---|---|---|---|
| **Assist / voice** | Rooms and categories (`cats.type` lights/shading/indoortemperature/media), names, moods | Apply HA areas from Loxone rooms at device creation (already done), floors from `roomGroups` [I]. Expose only real entities with clean names; moods as `scene` so "activate movie mood" works. `cats.type` → device class hints. LLM-friendly attributes (no `uuid` noise) | areas yes; groups and attributes noisy |
| **Energy dashboard** | Meter `type` uni/bi/storage, `totalNeg`; the EFM node tree classifies Grid/Production/Storage/Load/Wallbox; Wallbox2 session energy; SpotPrice current price and forecasts; PV forecast | Per Meter: power + `total_increasing` import, `totalNeg` export, storage SoC. Use the EFM tree to label which meter is grid, solar or battery (diagnostic attribute + docs, or a config-flow helper that writes the energy preferences) [I]. Price sensor in currency per kWh from `msInfo.currency`. Solar forecast via the `energy` platform hook | Meters only |
| **Statistics backfill** | StatisticV2 `getStatistic/diff/…/hour` (hourly sums, unix UTC); v1 `binstatisticdata` (2009-local epoch) | On first setup and after an outage, import missing hours with `async_import_statistics` into the entity's own statistic id (or an external `loxone:` id), for `total_increasing` energy and for temperatures (mean/min/max from raw). Runs as a background task, rate-limited | none |
| **Weather** | weather table (identifier 7): current plus 96 h hourly, typed fields | `weather` entity (`WeatherEntityFeature.FORECAST_HOURLY`), condition map from the Loxone weather type id, plus optional sensors for irradiance/wind gust that HA weather lacks | discarded |
| **Intercom camera + doorbell** | v1: secured `streamUrl` MJPEG + `camimage`; v2: device `address`, JWT permission 0; `bell`, `lastBellTimestamp` | `camera` (MJPEG, still from `alertImage`/`camimage`), `event` doorbell (done), `image` "last visitor", `button` door outputs (done), mute and answers | doorbell + buttons only |
| **Audioserver** | Miniserver: transport, volume, TTS, favourites, power, bluetooth. Audioserver websocket: metadata, cover, queue, browse, grouping | Phase 1: honest `media_player` from documented Miniserver states and commands, plus a `loxone.audio_tts` service. Phase 2: an Audioserver client for metadata, browse media and grouping (`join`/`unjoin`) | fiction-heavy |
| **Presence** | PresenceDetector `active`/`activeSince`, CentralPresence, LCV2/AudioZone `presence` bitmask and `presence/{on,off}` | occupancy `binary_sensor`, `switch` "presence enabled" per light/audio zone, services for timed presence | sensor + LCV2 switch |
| **Alarms with history** | Alarm `level`/`startTime`/`events`, Tracker sub-control, `gethistory` | `alarm_control_panel` + `event` entity "alarm" (level changes, acknowledged) + logbook from Tracker; acknowledge button | panel only |
| **Scenes and moods** | LCV2 moods; Pushbutton `type 511` scene; `autopilot` scenes (not public); central `setMoods` | `scene` per mood (done), `scene` for scene pushbuttons; avoid `group` platform entities | moods yes |
| **Central controls** | Central* `details.controls` + `selectedcontrols` | HA groups natively (light/cover groups) built from `details.controls`, plus central `button`s; also a better replacement for the legacy `generate_groups` | legacy groups |
| **Daytimers and schedules** | daytimer table, `set/…`, operating modes, IRCv2 daytimer custom temperatures | read-only `calendar` per daytimer/IRC (entries for today and tomorrow); `sensor` current value; services `start_override`/`stop_override`. Writing schedules is risky; defer | none |
| **Locks and admin lock control** | `jLocked` JSON; `lockcontrol`/`unlockcontrol` (admin); `restrictions` read-only bits | per-control `binary_sensor` "locked" (diagnostic, with reason); make write entities read-only or unavailable for commands when `restrictions` bit 1/5 is set or `jLocked.locked > 0`; admin-only `lock` service | `jLocked` partially parsed |
| **Notifications** | `globalStates.notifications` push events (title, message, level, uuid) | `event` entity "notification", plus an optional persistent_notification bridge. HA → Loxone notify is not a Miniserver API [I] | global notification text sensor |
| **System health and diagnostics** | `/jdev/sys/info` counters; `cfg/api` (`hasEventSlots`, `local`, `isInTrust`); `msInfo` type and hostname; certificate status `httpsStatus`; message center; token `unsecurePass` | diagnostic sensors (reboot reason, SD usage/errors, heap, last time change, event slots), `update`-style firmware sensor (version only), repair "weak password" from `unsecurePass`, repair "certificate expired" | version + traffic + keepalive |
| **Multi-Miniserver / client-gateway** | estimated headers (gateway); `centralGw` trigger type; Trust (`isInTrust`, IntercomV2 `trustAddress`, Trust-JWT permission); MsShortcut details | one entry per Miniserver (done); detect a client-gateway project (controls from client Miniservers come through the gateway, with larger messages); use `trustAddress` for intercom video | per-entry isolation done |
| **Discovery** | LoxLIVE UDP, OUI 50:4F:94, `cfg/apiKey` | `dhcp` matcher + `cfg/apiKey` probe → discovered flow; keep the LoxLIVE probe in the form | LoxLIVE in form |
| **Control history** | `gethistory` (14.5+) | logbook entries, or an `event` "history" on each refresh triggered by state change; very useful for "why did the blinds close?" | none |

---

## 5. Prioritised gap and nice-to-have list

**Effort:**
- S: up to 1 day.
- M: up to 1 week.
- L: more than 1 week.

**Risk:**
- **Low**: the change is read-only or documented.
- **Med**: it writes, documented but unverified on hardware.
- **High**: it writes, undocumented or reverse-engineered.

### Must

| # | Gap | User value | Effort | Risk |
|---|---|---|---|---|
| M1 | **Remove fiction**: AudioZoneV2 phantom states and commands; PresenceDetector illuminance/noise; the Meter loop over EnergyManager/EnergyManager2/PowerUnit/Wallbox; Ventilation `setMode` presets | no dead controls, honest UI | S | Low |
| M2 | **Ventilation rework** using the documented `setTimer/{interval}/{speed}/{modeId}/{profileIdx}` and `setTimer/0`; presets from `timerProfiles`; read `speed`/`activeTimerProfile`/`ventReason` | fixes a confirmed-broken entity | M | Med |
| M3 | **AudioZoneV2 rebuilt from v17**: `power`, `playState`, `volume`, `volUp`/`volDown` (respect `volumeModes`), `playZoneFav`, `tts`, bluetooth, `serverState`/`clientState` availability | the most-requested multimedia control | M | Med |
| M4 | **Weather table parser + `weather` entity** (hourly forecast) | every install with a weather subscription; zero write risk | M | Low |
| M5 | **Energy model**: Meter `type`/`totalNeg`/`storage`/`storageMax`/period totals; real EnergyManager2, PowerUnit and Wallbox2 states; EnergyFlowMonitor sensors | energy dashboard correctness for modern installs | M–L | Low (reads) / Med (writes) |
| M6 | **Close-code and error handling**: 4004/4005/4007/4008/901/420/503, out-of-service header, `httpsStatus` | robust reconnects through updates and user changes | S | Low |
| M7 | **Remote Connect v17**: `connect.loxonecloud.com/getip?snr=` (JSON `url`), with a fallback to `dns.loxonecloud.com` | cloud users keep working after 2026 | S | Low |
| M8 | **Respect `restrictions` read-only bits and `jLocked`**: no command entities, or commands refused with a clear error | prevents silent no-ops and wrong expectations | S | Low |
| M9 | **Read-back verification of writes** (§2.8 LL algebra): never treat `Code 200` as success; a debug-level mismatch log and an optional repair | catches the next `allStop`-style bug | S | Low |
| M10 | **Intercom `camera`**: v1 MJPEG from the secured `streamUrl` (or the `alertImage` host, `/mjpg/video.mjpg` [X]); v2 from the `address` state (`http://<ip>/mjpg/video.mjpg` [X]); snapshot via `camimage/{uuid}/{ts}` or `/jpg/image.jpg`; `image` "last visitor" | the most-requested missing feature (six upstream issues) | M | Med (secured details; device auth on v2) |
| M11 | **Token and keepalive hygiene**: treat 477 like 401; refresh at `min(0.9·remaining, 1 day)`; never kill a token after a failed refresh; use `checktoken` at startup instead of a blind refresh; consider permission 4 (app, weeks) with a kill on unload | fewer reauth loops, fewer orphaned tokens | S | Low |

### Should

| # | Gap | User value | Effort | Risk |
|---|---|---|---|---|
| S1 | Statistics backfill (StatisticV2 hour diffs; v1 binary) into HA long-term statistics | history from before HA was installed; recovery after outages | M–L | Low |
| S2 | Intercom extras: IntercomV2 `answers` as a `select`/`playTts` service, `deviceState` connectivity, bell-image history from `lastBellEvents` (camera itself is M10) | richer doorbell UX | S | Med |
| S3 | Daytimer table parser + Daytimer/IRC daytimer entities (current value sensor, read-only `calendar`, override services); decode IRCv2 custom temperatures | schedules visible in HA | M | Low |
| S4 | IRCv2 completion: `increase/decreasetemperature`, `setFan`/`setAirDir` (16.2), CO2/humidity sensors, override `{until}` (fix the argument order), `capabilities`-driven HVAC modes | better climate UX | S–M | Med |
| S5 | Central objects → native HA groups + central buttons (replacing `generate_groups`) | "all blinds down" etc. | M | Med |
| S6 | Alarm: `quit` button, alarm `event`, motion switch (`dismv`), Tracker as `event`; SmokeAlarm cause-specific binary sensors, mute/confirm buttons | safety UX | S–M | Med |
| S7 | SpotPriceOptimizer + PvProductionForecast (price sensor, solar forecast platform) | dynamic tariff users | M | Low |
| S8 | Wallbox2 control: allow switch, mode select, manual limit number, session sensors/events | EV owners | M | Med |
| S9 | `/jdev/sys/info` diagnostics sensors, `unsecurePass` repair, event-slot monitoring, `cfg/api` local/trust info | proactive health | S | Low |
| S10 | Pushbutton `type 511` → `scene`; Pushbutton/Tracker `event` entities | scenes in Assist; automation triggers | S | Low |
| S11 | `checkuservisupwd` to validate secured codes in an options flow; visualisation code stored per entry for secured controls (NfcCodeTouch outputs, secured gates) | secured controls usable | S | Med |
| S12 | Control history (`gethistory`) → logbook | "why did it do that?" | M | Low |
| S13 | Structure caching with `LoxAPPversion3` (skip the download when unchanged) + reload on the `modifications` global state | faster start, auto-refresh after a Config deploy | S | Low |
| S14 | Missing common types: AlarmClock, Hourcounter, UpDownAnalog, ClimateController controls (mode select, service mode) | coverage | M | Med |

### Could

| # | Gap | User value | Effort | Risk |
|---|---|---|---|---|
| C1 | Audioserver websocket client (metadata, cover, browse, grouping) | full media players | L | High (undocumented) |
| C2 | Irrigation as HA `valve`s, Sauna/Pool as climate/water_heater, SteakThermo, MailBox, LoadManager, StatusMonitor, Heatmixer, SolarPump, PulseAt, Sequential, Remote | niche completeness | M each | Med |
| C3 | Lock/unlock controls (admin `lockcontrol`) as a `lock` or service | installers | S | Med |
| C4 | `globalStates.notifications` → `event`, plus the task scheduler (`plannedTasks`) as calendar | notifications in HA | S–M | Low |
| C5 | DHCP discovery (`504F94*`) + Trust/MsShortcut multi-Miniserver hints | onboarding | S | Low |
| C6 | Icons: download Loxone SVGs for `TextState` and rooms (cached) | visual parity | M | Low |
| C7 | Legacy types (LightController v1, ColorPicker v1, AudioZone v1, CarCharger, Fronius, EnergyManager v1) | old installs | M | Med |
| C8 | Controller-level `presence/{on,off}` for AudioZoneV2; LCV2 `addMood`/`removeMood` services | power users | S | Med |

### Verification debt to carry into the rework

Each item needs one live check before code depends on it:

- Wallbox Gen 2 wire type (`Wallbox2` vs `Wallbox`).
- `jdev/sps/ios` still accepted on fw 17.
- IRCv2 `override` argument order.
- Weather entry timestamp epoch.
- `sunset` units.
- IntercomV2 stream path.
- `PulseUp` vs `UpOn` for UpDownDigital.
- `CentralPresence` commands.
- Whether `getStatistic` works on v1-statistic meters.
- The LCV2 off-mood rule (#29).

---

## 6. Other implementations and community evidence

This section summarises the parallel web-research pass of 2026-10-28, which read source through
the GitHub API. All of it is [X]. Star counts are as seen on that date.

### 6.1 Other implementations

| Project | Transport and auth | Types and notable features | Lessons for the rework |
|---|---|---|---|
| **lxcommunicator** (Loxone's own JS lib, github.com/Loxone/lxcommunicator, ★65) | getkey2 → getjwt, enc/fenc, salt/nextSalt, refreshjwt, checktoken, killtoken | reference client | **Token refresh at `min(0.9·remaining, 1 day)`; do not kill the token when a refresh fails for connection reasons.** Keepalive every 2 s after the last confirmation, socket dropped after 4 s without a reply (aggressive; the doc only requires < 5 min). Its codes beyond the PDF: **477 = invalid token** (treat like 401), 423 = forbidden (e.g. NFC output), 426 = Miniserver update required, 201/301, 418 socket failed, 700–705 CloudDNS errors. Only close code 4003 is modelled |
| **ioBroker.loxone** (★28, uses lxcommunicator) | lxcommunicator | **48 types**, the broadest: incl. AalEmergency, AalSmartAlarm, AlarmClock, AudioZone(V2), all Central*, Daytimer, IRCDaytimer, IRCV2Daytimer, Fronius, Hourcounter, LightController v1, MailBox, Remote, UpDownAnalog, WindowMonitor, an `Unknown` fallback. **Weather server sync** (none/actual/24 h/96 h); rooms and categories → enums | Proves Daytimer, Central and Weather parsing in production; the "unknown type → generic" pattern |
| **openHAB binding** (own Java client) | auto hash (fw 8) or token (fw ≥ 9); auto-detects WSS on Gen 2 and **does not double-encrypt over TLS** | ~25 types incl. LeftRight/UpDown analog and digital, Sauna, WebPage; LCV2 moods as their own things | Keepalive 240 s; 3 MB binary / 512 KB text limits (large structures hit "message size exceeds maximum"); "too many failed logins → stop retrying until credentials change" |
| **homebridge-loxone-proxy** (★24) | lxcommunicator | Alarm, Gate, Intercom(V2) **doorbell + camera + HKSV + two-way audio**, Irrigation, IRCv2, Jalousie, LCV2 moods, NfcCodeTouch (from `events`), PresenceDetector, Ventilation → Fanv2, WindowMonitor, Window | **Intercom video:** v1 takes the host from `videoInfo.alertImage` and streams `http://<host>/mjpg/video.mjpg` (snapshot `/jpg/image.jpg`) with Miniserver basic auth; v2 waits for the `address` state, then `http://<ip>/mjpg/video.mjpg` (no snapshot endpoint) |
| **ArtifexEt/Loxone-Home-Assistant** (★3, HA custom) | WSS + token | 40+ types; camera (intercom MJPEG), AudioZone media player with browse and TTS, hub CPU/memory sensors, restart action, unknown → diagnostic sensor | Shows the camera and browse features are feasible in HA; reported PresenceDetector lux/dB is unconfirmed by v17 |
| **smartmacherei/Loxone-Integration** (★14, PyLoxone fork) | **UDP push** + polling fallback; HA→Loxone via UDP virtual inputs | physical I/O discovery, devices grouped by hardware with battery/online diagnostics, gateway/client multi-Miniserver | Users want hardware-level device grouping and HA→Loxone value pushing |
| Dycon bridge, LoxBerry Lox2MQTT / MQTT Gateway, loxMqttRelay, Pyloxone2Mqtt | WSS / MQTT / HTTP virtual inputs | relays | Users bridge through MQTT when entity coverage is missing |
| **Audioserver ecosystem**: PyLoxone #523 (15 comments), mr-manuel/Loxone_api_documentation (OpenAPI), sonn-audio/core (formerly lox-audioserver, full emulator), PyLoxone-Audio (2026-10), TheRudin MA bridge | Audioserver websocket on **port 7091**, subprotocol `remotecontrol`, greeting `LWSS V 17.x \| API:1.6 …` (7095 serves the Miniserver side) | Listen-only needs **no auth** and pushes `{"audio_event":[…]}` per `playerid` (no initial dump). Commands need `audio/cfg/getkey` → `secure/authenticate/<user>/<rsa>/<jwt_enc>`, then `audio/<pid>/play\|pause\|position/<s>`, `audio/cfg/dgroup/create\|delete`, `audio/cfg/getroomfavs/…`. `eventype` 1 doorbell, 2 alarm clock, 3 TTS, 5 sound, 7 announcement, 100 alarm, 101 fire (debounce about 1.5 s) | Confirms C1 is feasible and that listen-only metadata is a cheap first step. Music Assistant upstream has no Loxone provider |

HA core has **no official Loxone integration**. `home-assistant/brands` only carries the custom
integration's icon. Loxone's own Matter bridge and native MQTT are alternative routes users mention
(not verified).

### 6.2 Demand evidence (JoDehli/PyLoxone issues, 362 scanned)

| Theme | Issues | Effect on priority |
|---|---|---|
| IRoomController(V2) / climate, incl. humidity and CO2 | #24, #113, #141, #161, #179, #255, #339, #365, #416, #534 | IRCv2 stays P1; S4 confirmed |
| **Intercom / IntercomV2 camera** | #102, #186, #254, #271, #390, #466 (open) | **camera promoted to Must (M10)** |
| Audio zones / media player | #105, #346, #523 (open), #525 (open) | M3 confirmed; C1 has an active community |
| LightControllerV2 moods and sub-controls | #7, #16 (20 comments), #79, #282, #317, #428, #511 | P1 |
| Alarm panel | #199, #207, #245, #323 (night), #335, #413 | S6 |
| NFC Code Touch auth | #253 (17 comments) | S11 (secured outputs) |
| Meter / energy / Wallbox | #96, #185, #450, #407 | M5, S8 |
| Sensors: invert, nested values, presence lux/noise, Air sensors, WindowMonitor, status blocks | #200 (21 comments), #213, #461, #421, #524, #357, #529 | "read any state" helper; M1 for #461 |
| Multiple Miniservers, valve actuator, statistics, tunable white | #403, #431, #84, #127 | S1 statistics |

No PyLoxone issue asks for EnergyFlowMonitor, Weather, Daytimer, AlarmClock, Sauna or Irrigation.
ioBroker (Daytimer, AlarmClock, Weather), openHAB (Sauna) and homebridge (Irrigation) cover them, so
the absence probably reflects what PyLoxone users have learned to expect, not a lack of need [I].
Weather stays Must because it is cheap and read-only. EnergyFlowMonitor stays in M5 because it is
the energy dashboard's natural anchor on 13.1+ installs.

---

## Appendix A — Sources

- Loxone, *Communicating with the Miniserver* V17.0, 31.3.2026:
  `https://www.loxone.com/enen/wp-content/uploads/sites/3/2026/04/1700_Communicating-with-the-Miniserver.pdf`.
  A V16.0 edition dated 2025.06.03 is also served at
  `https://www.loxone.com/wp-content/uploads/datasheets/CommunicatingWithMiniserver.pdf`; it adds a
  "distributed data centers" section for the old Remote Connect.
- Loxone, *Structure File* V17.0, 31.3.2026 (local copy `~/Library/Caches/pyloxone/StructureFile-v17.txt`); V16 for diffs.
- Reverse engineering of LoxoneConfig 17.2.8.28: `~/github/loxone-mac/docs/pyloxone/`
  (`HANDOFF.md`, `pyloxone-gaps.md`, `protocol-constants.json`, `control-types.json`, `control-classes.md`,
  `secured-controls.md`, `statistics-weather-visibility.md`, `units-and-formats.md`, `discovery.md`,
  `endpoints-and-hosts.md`, `version-history.md`, `extensions-and-services.md`).
- The maintainer's device structure (`LoxAPP3.device.json`): used for type, state and key counts only.
- Other implementations:
  - https://github.com/Loxone/lxcommunicator
  - https://github.com/UncleSamSwiss/ioBroker.loxone
  - https://github.com/openhab/openhab-addons/tree/main/bundles/org.openhab.binding.loxone
  - https://github.com/rudyberends/homebridge-loxone-proxy
  - https://github.com/ArtifexEt/Loxone-Home-Assistant
  - https://github.com/smartmacherei/Loxone-Integration
  - https://github.com/mr-manuel/Loxone_api_documentation
  - https://sonn-audio.github.io/docs/loxone/
  - https://github.com/JoDehli/PyLoxone/issues/523 (Audioserver reverse engineering)
  - https://github.com/JoDehli/PyLoxone/issues (demand survey)
  - Loxone Structure File V17 PDF: https://www.loxone.com/enen/wp-content/uploads/sites/3/2026/04/1700_Structure-File.pdf
- This repository: `README.md`, `docs/fork-vs-upstream.md`, `docs/review/LIVE-MINISERVER-CHECKS.md`,
  `custom_components/loxone/**` at `36ad1c2`.
