# Verification debt

Each item needs one live check (skill `live-check`) before code depends on it. Until then the
code path sits behind a named helper and its tests say `unverified (LC-<n>)`.

| # | Question | Current belief | Tag |
|---|---|---|---|
| 1 | Wallbox Gen 2 wire type: `Wallbox2` or `Wallbox`? | `Wallbox2` | I |
| 2 | Is `jdev/sps/ios/{hash}/{uuid}/{cmd}` still accepted on fw 17? | yes (v17 PDF), absent from Config's binary | D vs R |
| 3 | IRCv2 `override` argument order (`{modeId}/{until}/{temp}`) | documented order; implementations in the field put a temperature in the `{until}` slot | D vs O — `LC-A.11-1` |
| 4 | Epoch of the per-entry weather table `timestamp` | not stated | I |
| 5 | `globalStates.sunset` unit (minutes vs seconds) | minutes per the document, which contradicts `sunrise` | D (inconsistent) |
| 6 | IntercomV2 stream path | `http://<address>/mjpg/video.mjpg` | X |
| 7 | UpDownDigital: `PulseUp` vs `UpOn` for a press | `PulseUp` | D |
| 8 | `CentralPresence` commands | none documented | R |
| 9 | Does `getStatistic` work on v1-statistic meters? | unknown | I |
| 10 | LCV2 off-mood rule (moods 0/778 off; plain turn-on prefers 777) | derived from a structure file | I |
| 11 | Close codes 4004/4005 → silent reconnect + `checktoken`; 4007 → back off; 4008 → repair | policy | I |
| 12 | Username/password encoding: latin-1 (flow) vs UTF-8 percent-encoding (commands) | inconsistent | I |
| 13 | `jLocked` refuses commands while the app still allows them? | refuse | D, never observed |
| 14 | LightsceneRGB colour write command; `color` vs `red/green/blue` authority | unknown; 4 candidates ignored by an unconfigured block (INCONCLUSIVE 2026-09-10) | O inconclusive |
| 15 | Gate `stop` stops a moving gate | assumed | I |
| 16 | Legacy IRoomController `mode/`, `service/`, `settemp/` argument syntax | `/`-separated | I |

When a check resolves, move the row to `LIVE-CHECKS.md` "Resolved" with the result, update the
tag in [controls.md](controls.md) or the relevant reference, and flip or delete the helper's
`unverified` marker in the same PR.
