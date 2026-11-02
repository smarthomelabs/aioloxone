# Library spec review — aioloxone @ 44b9a80 (2026-11-02)

77 findings: 10 blocking-for-R.3 (B), 34 major (M), 33 minor (m). Citations: `v16 p.N` = *Communicating
with the Miniserver* v16; `SF v17` = Structure File v17; [X] = Loxone `lxcommunicator` @ 8cba727 (MIT).
Recomputed and correct: every value in crypto.json (hashlib/hmac/openssl), tables.json, framing.json,
timebase.json, cfmt-render.json; structure firmware/lock/diff/mask vectors; numeric controls vectors.
Full evidence per finding is in the package that fixes it (package numbers are the consolidated ones).

| id | sev | finding | package |
|---|---|---|---|
| S-1 | B | `protocol.md:40-44` (+:280,:126,:166,:86) says text messages carry no header; v16 p.19/21/24–25 and [X] say every text reply follows an identifier-0 header → decoder drops every LL reply, login never completes | F.6 |
| S-2 | M | zero-length header waits for a body that never comes; [X] completes it at once | F.6 |
| S-3 | m | `dev/` vs `jdev/` echo evidence cites a synthetic corpus entry as observed | F.6 |
| S-4 | m | estimated header followed directly by its payload not handled ([X] accepts when length equals estimate) | F.6 |
| S-5 | m | negative int32 count in daytimer/weather table undefined | F.6 |
| S-6 | m | missing pad after the last text record drops a complete record | F.6 |
| S-7 | m | minutes-since-midnight: 1440 legal but unrendered; reverse direction has no vectors | F.6 |
| S-8 | M | bare-JSON-string `authwithtoken` reply tagged [O] with no observation; [X] reads an LL object | F.6 |
| S-9 | m | external-tracker issue numbers point implementers at a forbidden source | F.6 |
| S-10 | B | `auth-commands.json:7-11` keyexchange vector: given `UkVQTEFDRU1FTlQ=` (REPLACEMENT), expects `…UkVQTEFDRU1FTQ==` (REPLACEMEM) | F.7 |
| S-11 | B | NUL terminator: `transport.md:296-305` vs `auth.md:353-358` + crypto vectors; LC-R.2d-1 cannot discriminate (identical ciphertext unless len % 16 == 0) | F.7 |
| S-12 | B | `auth.md:155` client uuid "8-4-4-12"; v16 p.30 requires 8-4-4-16 | F.7 |
| S-13 | B | command-word extraction for reply routing undefined (authwithtoken, dev/sps/io, enc, nextSalt, getkey vs getkey2); 5 vectors only | F.7 |
| S-14 | B | login key reused for token commands; a 401 on refreshjwt then drops a valid token; v16 p.31–32 and [X] fetch a fresh key per token command | F.7 |
| S-15 | M | checktoken before authentication conflicts with v16 p.9; diagram vs §4.7 on which codes drop the token | F.7 |
| S-16 | M, security | enc vs fenc never chosen per command → token replies in clear on Gen 1 | F.7 |
| S-17 | M, security | getcertificate vs SPKI-only loader; no key-trust model; [X] refuses the connection | F.7 |
| S-18 | M | pre-10.2 legacy refresh path unreachable → floor 10.2 | F.7 |
| S-19 | M | no auth state-machine transition table; hashAlg missing/unknown undefined | F.7 |
| S-20 | m | tag errors (getvisusalt plain, lowercase code [D], pwHash upper-case [O]→[D]) | F.7 |
| S-21 | m | PKCS#7-over-NUL tolerance overclaims [X]; no decrypt vectors | F.7 |
| S-22 | m | refresh delay/rotation have no vectors; 3-failure consequence vague | F.7 |
| S-23 | B | `testing.md:80` fake decrypts `jdev/sps/enc` instead of `jdev/sys/enc` | F.8 |
| S-24 | M | auth deadline 10 s (`testing.md:101`) vs 5 s (`auth.md:47`, LC-A.5-1) | F.8 |
| S-25 | M | CONNECTED waits for a weather table that only comes with a weather subscription (v16 p.22) — contract-gate question | F.8 |
| S-26 | M | HTTP structure download has no stated authentication | F.8 |
| S-27 | M | `apiKey` reply (single-quoted pseudo-JSON) not specified; no vector | F.8 |
| S-28 | M | CloudDNS vectors remote-003/004 contradict v16 p.11–13 (PortOpen is a flag, IP is ip:port, TLS needs dyndns host) | F.8 |
| S-29 | M | any unknown close code ends `run()` for good, incl. 1009 | F.8 |
| S-30 | m | error vectors outside `expect` in transport.json | F.8 |
| S-31 | m | websocket path cited to p.26–27, it is p.8 | F.8 |
| S-32 | m | testing.md §11: dangling §1.6, Gen-1 vs firmware mix-up, names test files the lane must not read | F.8 |
| S-33 | B | SI-03: 44-character input against the 42-character 8-4-4-4-18 rule | F.9 |
| S-34 | M | Message Center `changed` is Unix time (SF v17 p.14–15), spec says ms since 2009 tagged [O] | F.9 |
| S-35 | M | 7.0 firmware floor contradicts v16 p.4/14/26/29 and auth.md §4.9 | F.9 |
| S-36 | m | uuid-segment case-insensitivity vs "path arguments are case-sensitive" | F.9 |
| S-37 | M | §5.2 appends units to formats that already carry one ("°°C"); CR-08 contradicts | F.9 |
| S-38 | M | number formatting underspecified (%d of float, rounding, NaN/inf, −0) | F.9 |
| S-39 | M, security | `nfcLearnResult` tag ids not under the credential rule (SF v17 .txt 3873-3881) | F.9 |
| S-40 | M | writability ignores local vs external connection (bit 5) | F.9 |
| S-41 | M | spec orders public-API changes (defaultRating, removed fields) with no contract-gate ruling | F.9 |
| S-42 | M | lock vectors use an undefined `external` query; note contradicts vector shape | F.9 |
| S-43…S-51 | m | defaulted uuidAction not indexed; SR-3.7 [D]→[O]; weather fields are documented (SF v17 p.13); BOM/duplicate keys/double parent; conversions o,C,S,Z missing; bare-° order ambiguous; SR25-05/SR21-07 platform-dependent; "F#21 confirmed" [O]→[P]; SR-4.3 fixture named after the old project | F.9 |
| S-52 | B | escaping ownership circular (README: transport escapes; transport/TextInput/tts: builders do; vectors pre-escaped) | F.10 |
| S-53 | M | "raise" vs "clamp" for out-of-range arguments contradicts within README and vectors | F.10 |
| S-54 | M, security | no rule routes `isSecured` controls through `ios` | F.10 |
| S-55 | m | three vectors use 8-4-4-4-12 uuids | F.10 |
| S-56 | m | unresolvable ids PC-18, PC-30, PS-27, F#31 | F.10 |
| S-57 | M | 11 "[O live run 2026-09-10/13]" claims not recorded in LIVE-CHECKS.md | F.10 |
| S-58 | B | empty `activeMoods`: prose vs `ctl-lt-007` disagree; no priority between moods, circuits, master | F.10 |
| S-59 | M | Dimmer rescale exists only in the vectors | F.10 |
| S-60 | M | missing lighting/input vectors; claimed Radio/TextInput vectors don't exist | F.10 |
| S-61 | M | −1.0 analog sentinel tagged [D], undefined in the document; destroys a real −1.0 °C | F.10 |
| S-62…S-65 | m | setBrightness/0 [D] as off; requested `v` silently replaced; ctl-lt-008 circuit type/citation; separator default undocumented | F.10 |
| S-66 | M | Jalousie `mode` is ConfigMode, spec decodes it as sun automation (`autoActive`); no LC id | F.10 |
| S-67 | M | missing NFC/WindowMonitor/Alarm vectors; missing `output` defaults to 0 = "first factor" | F.10 |
| S-68 | m | ctl-ic-006 bad LC id, contradicts ≥ 0.5 rule | F.10 |
| S-69 | M | 112 split for `activeMode` rests on false arithmetic (bit 5 marks custom temperature) | F.10 |
| S-70 | M | IRCv2 capability bit numbering ambiguous, no LC id/vector | F.10 |
| S-71 | M | ventilation.md points to an off-allow-list decision record with old-project references | F.10 |
| S-72…S-74 | m | daytimer vectors overclaim [D]; `action: ""` should be null; Economy floor tagged [D] | F.10 |
| S-75 | M | PVProductionForecast states and getForecasts shape contradict SF v17 .txt 4796-4848 | F.10 |
| S-76 | m | three energy "§5.3 pins" without vectors | F.10 |
| S-77 | M | ~28 LIVE-CHECKS.md entries cite old-project helpers/paths/file:line; F#21 calls codeDate undocumented (SF v17 documents it) | F.11 |

Owner decisions (defaults given): NUL terminator (default no); public-key trust model (default accept and
document); firmware floor (default 10.2); structure download over websocket or authenticated HTTP (default
websocket). Contract-gate questions: S-25 ordering guarantee, S-54 visualisation password on `Command`, S-41 `defaultRating`.
