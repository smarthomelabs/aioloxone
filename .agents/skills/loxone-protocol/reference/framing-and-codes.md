# Framing, response codes, close codes, time bases

## Binary header (8 bytes) [D]

| Byte | Meaning |
|---|---|
| 0 | always `0x03` |
| 1 | identifier: 0 text, 1 binary file, 2 value table, 3 text table, 4 daytimer table, 5 out-of-service (no payload; the socket then closes, e.g. during an update), 6 keepalive reply, 7 weather table |
| 2 | bit 0 = **estimated** size (gateway setups); an exact header always follows |
| 4–7 | payload length, uint32 little-endian |

Rules: a header is followed by exactly one payload frame; aiohttp delivers header and
payload as separate messages [D]. Enforce strict header → body sequencing and surface a
truncated record as a warning diagnostic rather than raising [D + P] — `docs/spec/protocol.md`
§3 (framing state machine) and §5.6 (truncation rule, a client policy: no firmware-truncation
claim is made); that the header→body assumption holds on a busy long-run stream is open
live check **F#9** in `LIVE-CHECKS.md`.

## Event table layouts (all little-endian) [D]

- **Value table:** 24 bytes per entry: UUID (16) + float64.
- **Text table:** UUID + icon UUID + uint32 length + UTF-8 text, padded to a multiple of 4.
- **Daytimer table:** UUID, float64 default value, int32 n; then n × {int32 mode, int32 from
  (minutes since midnight), int32 to, int32 needActivate, float64 value}.
- **Weather table:** UUID, uint32 lastUpdate (s since 2009 UTC), int32 n; then n × {int32
  timestamp, weatherType, windDirection, solarRadiation, relativeHumidity; float64
  temperature, perceivedTemperature, dewPoint, precipitation, windSpeed,
  barometricPressure}. The epoch of the per-entry `timestamp` is open (see
  [verification-debt.md](verification-debt.md)).

**UUID byte order [D]:** `Data1` uint32 LE, `Data2`/`Data3` uint16 LE, `Data4` 8 raw bytes.
String form `%08x-%04x-%04x-%02x…` (Loxone's `8-4-4-16`, the last 8 bytes as 16 hex digits
with no dash). Python: `uuid.UUID(bytes_le=raw)` matches this byte order; format its fields
in Loxone's `8-4-4-16` form, not `str(uuid)`.

## HTTP / LL codes [D]

| Code | Meaning |
|---|---|
| 400 | bad request, or a command before auth |
| 401 | unauthorised, or an encrypted request could not be decrypted |
| 403 | insufficient rights |
| 404 | unknown command |
| 406 / 409 | invalid code / code in use (NFC code management) |
| 420 | authentication timeout |
| 423 | user disabled; on NfcCodeTouch `output/{n}`: not permitted now |
| 429 | brute force (code changes) |
| 500 | failed (wrong visualisation password on `ios`) |
| 503 | restarting |
| 901 | maximum concurrent connections |

Codes beyond the PDF, from Loxone's own lxcommunicator [X]: **477 = invalid token** (treat
like 401, reauthenticate with the password), 426 = Miniserver update required, 423 =
forbidden, 201 and 301, 418 socket failed, 700–705 CloudDNS errors.

## Websocket close codes [D]

| Code | Meaning | Library policy |
|---|---|---|
| 4003 | blocked after too many failed logins (closes right after open) | fatal: no retry, raise `LoxoneAuthError` (retrying extends the lockout) [D + P] — `docs/spec/auth.md` §8.1, `docs/spec/transport.md` §7 |
| 4004 | some user changed | silent reconnect + `checktoken` [I] |
| 4005 | the connected user changed | silent reconnect + `checktoken` [I] |
| 4006 | the connecting user is disabled | fatal, `LoxoneAuthError` [D + P] — `docs/spec/auth.md` §8.1, `docs/spec/transport.md` §7 |
| 4007 | firmware update running | back off, reconnect [I] |
| 4008 | no event slot free | back off; surface a repair upstream of the library [I] |

Out-of-service header (identifier 5) and `503` mean "restarting": reconnect with backoff, do
not reauthenticate.

## LL algebra [O] (fw 17, not documented)

| Reply shape | Meaning |
|---|---|
| `Code 200` + `"0"` | an unknown command **or** a real zero. A reply never proves a write; read the state back |
| `Code 500` | the command name exists |
| HTML `<errorcode>404` with no `LL` | the route is unknown |
| `LL Code 404` | the command is unknown |
| Bare JSON (`getReadings`) | success, no envelope |
| `LL` key spelling | `getkey2`/`getvisusalt` use lowercase `code` with a JSON object `value`; most endpoints use `Code` with a string `value` |

Implementation consequence: parse the LL envelope in one sans-I/O function that accepts
both spellings and returns a typed result; decide success from the payload, never from the
transport status.

## Time bases [D unless tagged]

| Base | Used by |
|---|---|
| Seconds since 2009-01-01 **UTC** | token `validUntil`, weather `lastUpdate`, SpotPrice `cycleFrom`, IRCv2 `overrideEntries`, Wallbox `activeUntil` |
| Seconds since 2009 **local Miniserver time** | v1 binary statistics; AlarmClock `nextEntryTime` [I] |
| Unix seconds | Alarm `armedAt`, `nextLevelAt`, Ventilation `overwriteUntil`, StatisticV2, Wallbox2 `session` |
| Unix milliseconds | NFC `historyDate`, `codeDate` |
| Seconds since midnight | AlarmClock `alarmTime`; `globalStates.sunrise` |
| Minutes since midnight | daytimer entries; `globalStates.sunset` (the document itself is inconsistent with `sunrise`; open live check) |

Give every base exactly one named, tested conversion helper (`docs/spec/protocol.md` §9.2)
and pin it at fixed instants — `docs/spec/vectors/timebase.json` fixes both directions,
including the epoch itself and a pre-epoch negative value.
