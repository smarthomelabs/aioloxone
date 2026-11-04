# WP-G.14 — Controls spec corrections + LIVE-CHECKS hygiene

Date: 2026-11-04 · Branch: `wp/G.14-controls-and-live-checks` off `main` (`df26724`) ·
Reviewer handoff only; nothing merged or pushed. Findings reference
`docs/rework/reports/REVIEW-2026-11-03-lib-spec.md`.

## Pre-decisions listed up front (owner decisions still open)

Per the escalation rule ("cite the contract gate item and keep the existing
default as the interim rule — do not invent"), this WP decided nothing on its
own. Four CG-G10 gate items (defined in the WP-G.10 prompt; `docs/contract.md`
has no CG-G10 rows yet and was **not** touched) bind rules this WP wrote into
the controls family; each default below is interim until the owner rules:

| Gate item | Interim rule now written into the specs | Where |
|---|---|---|
| **CG-G10-4** (secured write, from CG-F12-2 + T-12) | `secured_command(cmd, code)` is the only secured write; `command()` on an `isSecured` control raises `LoxoneUnsupportedError(reason="secured-control")` **before** anything is sent; builders never see a code. | README §Secured controls; `ctl-se-013` |
| **CG-G10-5** (credential delivery, from CG-F12-8 + T-11) | One list of five credential names (`lastcode`, `lasttag`, `events`, `nfcLearnResult`, `lastid`); interim delivery: **delivered element-wise redacted with marker `[redacted]`, including on `TextStateEvent`; never raw**. | README §Credential-bearing fields; access-security §Credentials |
| **CG-G10-8** (refusal words, from T-13) | The refusal-word → exception table (below) is pinned as the spec's own `[S]` vocabulary; the CG proposal (`LoxoneArgumentError(LoxoneCommandError, ValueError)` with `reason`; `LoxoneProtocolError(reason)` for `not_xml`/`not_an_object`; `LoxoneConnectionError` for configuration words) is cited as pending, never as a present class list. | README §Refusal words |
| **CG-G10-13** (session accessor, from T-50) | The intercom camera URL builds via a **pending** `dyndns_hostname(ip, serial, cloud_domain)` helper fed by the pending session accessor (host, port, serial, cloud domain); the specs describe them as contract, never as a present API. | intercom §Remote camera access; `ctl-ic-007` |

One further pre-decision, marked `[P]` in README §Arguments out of range:
the old flat "time spans clamp" sentence contradicted irrigation's refusal.
The interim rule adopted: whole-second **watering and service-mode timers**
(irrigation durations, SmokeAlarm `servicemode/{n}`) refuse negatives with
`argument_out_of_range`; every other documented time span clamps. Recorded
for the owner in the paragraph itself.

## Finding dispositions

| Finding | Disposition | Where |
|---|---|---|
| **T-3** irrigation lane / README §Vectors incomplete | **fixed (controls side)** — README §Vectors now lists all five vector files incl. `controls-irrigation.json`, and README itself is named as the binding shared-rules file. The lane/queue row proposal belongs to G.10, not here. | README §Vectors |
| **T-11** credential-name list drift (3 vs 4 vs 5) | **fixed** — one list of five in README §Credential-bearing fields and access-security §Credentials; `lastid` tagged **[X]** (shape from another client, never captured here); the no-drift promise reworded so it can pass (it now points at the README set as the single source); delivery = CG-G10-5 interim. | README, access-security |
| **T-12** three stories for a secured write | **fixed** — one story: `secured_command` is the only secured write; `command()` on `isSecured` refuses with `LoxoneUnsupportedError(reason="secured-control")` before sending; the old "routing fact / open question" wording is gone. | README §Secured controls; `ctl-se-013` |
| **T-13** refusal words map to no exception | **fixed** — one word→(exception, `reason`) table in README §Refusal words, all families, interim under CG-G10-8 (table below). | README §Refusal words |
| **T-20** weather id table missing | **fixed** — the full id → (frozen member, device English text) table for ids 0–7 and 10–29 with the 8/9 gap, [O LC-A.12-8] per row, wording-conflict rule (device text wins), unknown-id fallback; LC-A.12-8's note now points at the section. | weather §Condition decoding |
| **T-46** hue "0-100" | **fixed** — hue **0–360**, saturation/value 0–100, the continuous-scale clamp applied before building; the document's own `hsv(200,100,100)` sample and the `hsv({hue},{saturation},{value})` grammar cited [D §ColorPickerV2 2208, 2261-2262]; clamp vector `ctl-lt-039`. | lighting §Colour |
| **T-47** 0 % sent as `{pos}`=0 | **fixed** — an explicit 0 % builds the **`off`** command, never the bare position 0 that the firmware's documented under-min clamp (SF §Dimmer 2465-2466 "under min, min will be set") would raise to min; `off` sets position 0 [D §Dimmer 2461-2462]. The at-or-below-min **decode** retagged: the LC-F.10-3 citation narrowed to what that run covered (the 75↔50 mid-scale map and 1-2 % steps), the remainder `[S]`+`[I]` with new **LC-G.14-1**. `ctl-lt-009` rebuilt; the moved rescale case became `ctl-lt-040`. | lighting §Dimmer; README §Arguments out of range |
| **T-48** Mood off table vs `ID…` tokens | **fixed** — the off set is token-aware: `"0"`, `"778"` **and their `ID` forms** `"ID0"`/`"ID778"` (the document spells ids as `ID…` tokens [D §LCV2 4104-4106, 4161]), all-on `"777"`/`"ID777"`; any other token is **neither off nor all-on** — "unknown ≠ off", never guessed. Token spellings are `[I]`; **LC-F.12-3 amended** to record the real `moodList`/`activeMoods` spellings. Vector `ctl-lt-042`. | lighting §Mood ids are text tokens |
| **T-49** bit base 1-based vs 0-based | **fixed** — README §Bit bases: every 1-based "Bit n"/"N Bit" list with no bit 0 decodes `1 << (N − 1)`, following the document's own worked example ("5th bit" printed 0x10, §IRC Daytimer v2 L2398-2411); 0-based lists keep their own reading. Vectors flipped: `ctl-cl-032`, `ctl-en-010`. LC-A.12-2 amended + **widened** (FURTHER ASK: one read-only IRCv2 `capabilities` report settles all four masks; anchor-fix note appended same day). | README §Bit bases; LC-A.12-2 |
| **T-50** intercom `.com` hard-coded | **fixed** — URL built via the pending CG-G10-13 `dyndns_hostname(…, cloud_domain)`; the adopted data-centre domain is never a constant; `ctl-ic-007` uses the `.cn` domain to prove the point. | intercom; `ctl-ic-007` |
| **T-51** LIVE-CHECKS hygiene | **fixed** — 25 dated `**Note (2026-11-04, WP-G.14):**` amendments (list below): every Ported/Exposed module path and test-function pointer superseded with the owning spec section + vector id; LC-A.11-1's "≥112 split" test restated under the flag decode; LC-R.2c-1's "shipped builder" sentence marked pre-rewrite; LC-R.2c-2 given the new spaced-form witness (SF L4263 `hsv(0, 100, 100)`). Nothing deleted or rewritten — entry text stands. | LIVE-CHECKS.md |
| **T-52** [O] claims with no record | **fixed** — each named line retagged to its real source: the case rule is now spelled out in README (routes case-insensitive; builders emit the SF camel-case spellings) while its two `[O, loxone-protocol skill case rule]` tags **stay `[O]`** (README §Command construction, audio §Commands) — the observation is genuine, `loxone-protocol` skill `reference/controls.md` records it `[O] 2026-10-18`, the same live run SR-4.3 cites; it was the *unrecorded* `[O]`s that were retagged: predecessor-capture `[O R4 §2.12]` → `[R live run 2026-10-18 §13]`; field-shape observations of unlisted states → `[I]` + LC (LC-A.10-6, LC-G.14-2, LC-A.12-2, LC-A.12-6); `lastid` → `[X]`; genuine captures keep `[O]` with their id. | all family files |
| **T-53** audio builder names vs frozen list | **fixed** — one set, matched to the snapshot: `volume_command`, `tts_command`, `ZoneAvailability`, `accepts_absolute_volume`, `PLAY`, `PAUSE`, `RESET_BLUETOOTH_PAIRINGS` … ; the "shipped word is lower-case [O skill rule]" story replaced by the documented command words + case rule. | audio §Commands, §Frozen names |
| **T-54** sys/info children deferred to code | **fixed** — the known child names are **listed in the spec** (§`/jdev/sys/info`, incl. `ntp_errors_n`; keep-unknown rule kept), pinned by `ctl-sy-009`; LC-A.12-6 amended to the spec location. | system §/jdev/sys/info |
| **T-55** registration rule missing | **fixed** — per-module self-registration: each family module registers its own type names through the registry hook the shared module exposes (README §Registration); irrigation's old "registration line sits with lighting" requirement rewritten. | README, irrigation |
| **T-56** range classes untagged | **fixed** — README §Arguments out of range states the two classes once (continuous scales clamp / enumerations refuse) and **every command argument named in the finding carries its class in its family row**: `output/{n}` (access-security), `servicemode/{n}` (access-security, exception), `time/{s}` + `comfortTolerance` 0.5–3.0 (climate), TTS text (audio, `[I]`+LC-A.12-4), daytimer `default`/`startOverride` `{value}` (no domain → format, clamp nothing) and `{howLongInSecs}` (clamp to 0, no refusal exception), scene/mood ids (lighting enumerations), EFM view words (energy enumeration → `ctl-en-008` refuses). | README + all family command tables |
| **T-57** shade auto-run "resolution order" | **fixed (dropped)** — `autoState`/`autoInfoText` appear in field deliveries but in **no** structure-file version, and LC-A.10-1 never mentioned the alternative name; the invented order is deleted: `autoActive` is the only auto marker with a document line [D §Jalousie 3732-3733], the shipped fallback stays one pending branch under **LC-A.10-1**, and neither marker ⇒ `None`. | shading §Automation |
| **T-58** NFC history `ts` unit | **fixed** — renamed to the history entry's `ts` (the `history` command's JSON array; `events` is the F#21 credential state, not the record carrier); SF §NFC 3902-3903 says only "unix timestamp in utc" — **no unit stated** — so the seconds reading is **[I]** under LC-A.10-4 (one converter, unit argument); `codeDate`/`historyDate` stay ms [D 3855-3861]. LC-A.10-4 carries the dated terminology note. | access-security §NfcCodeTouch; README §Timestamp bases |
| **T-63** (G.14 half) uuid case rule / F#27 | **fixed** — README §Vectors mirrors SR-4.3 (uuid arguments compare case-insensitively) and pins the Loxone printable form 8-4-4-**16** (never the RFC 8-4-4-12 shape); the nonexistent **F#27** citation is gone from the controls lane (it remains an open item for the full LIVE-CHECKS restatement, below). | README §Vectors |
| **T-77** (G.14 half) access-security residue | **fixed** — the "[O F#21 confirmed half" residue rewritten: F#21's confirmed half is cited as covering `lastcode`/`lasttag` only, `[X]` carries `nfcLearnResult`'s shape, `[I]` + LC-A.10-4 the never-captured date fields; no stale p. 9 page cite remains. | access-security §Credentials |
| **T-80** (G.14 half) three error conventions | **fixed** — one convention: refusals expect inside `expect` (`expect.error` single word, `expect.errors` per-action list). Converted: `ctl-cl-019`, `ctl-en-008`, `ctl-au-008`, `ctl-sy-010`, `ctl-sy-012`, `ctl-lt-025` (top-level `error` → `expect.error`), `ctl-ir-007` (top-level `errors` → `expect.errors`). `current` keys stay prose-only, documented as never an expectation and retired at R.3; no `given` key is named `current` (turn-on input is `last_color`). | all five vector files + README §Vectors |
| **T-81** anchor drift, unresolvable ids, citation slips | **fixed** — anchors re-derived against StructureFile-v17 with `awk` block scans before every cite (Dimmer 2452→2459-2466, Alarm 1056→1053-1054 & the 1044-1128 block, IRCv2 override 3198→3226-3234, Intercom 3496→3507-3509, §Intercom states 3458-3459, `/data/` 3460-3463, V2 3576-3628, SmokeAlarm 5220-5291, NFC 3855-3931, §Ventilation 5993-6016, ColorPickerV2 kelvin 2185-2193, LightsceneRGB 4252-4273); **E-31/E-42/E-70/E-71** replaced with `WP-F.12.md`/`WP-F.10.md` reports and `control-types.json` — **in the `.md` files on the first pass; REVIEW-G.14 F-1 caught two ids that survived in vector strings** (`ctl-sh-017` source `(E-70)`, `ctl-lt-032` `current` `— E-42`) and the delta removes them (both sentences already carry resolvable evidence); **"R4"** replaced with `[R live run 2026-10-18 §11/§13]` (gate grep `pyloxone|jodehli|d266d8e|fork|legacy` over `docs/spec`: empty); citation slips fixed (`ctl-lt-021` step 3→2, `ctl-lt-027` anchor, `ctl-cl-028` re-anchored to the real §Ventilation 5993-6016 value table with `[S]` slug labels, `ctl-se-003` 1120-1121, `ctl-se-007` §SmokeAlarm 5290-5291, `ctl-se-010` §NFC 3905-3908); energy negatives cite the §EFM 2643-2668 sign lines and `ctl-en-011` is extended (see vectors); PresenceDetector `activeSince` documented as **seconds since** the state row it belongs to; the irrigation `Time span` cite now points at the §Analog value lines (ms durations); the circular LC-F.10-1 citation broken (cites the owner's dated run, not itself); LightsceneRGB's spaced `hsv(0, 100, 100)` state sample [D L4262-4263] documented — reads tolerate spaces on both spellings, builders emit the unspaced form (one separator constant, LC-R.2c-2). | all family files + vectors |
| **T-82** missing `**Result:**` lines | **fixed** — `**Result:** open` appended to **LC-A.9-7** and to **F#15** (the latter marked as an integration-repo pointer entry). | LIVE-CHECKS.md |

## Weather table (T-20)

`weather.md` §Condition decoding now carries the full table; condensed here
(member names are the frozen public ones; evidence per row is
`[O LC-A.12-8]` — the maintainer's firmware-17 device list — except where
noted):

| id | member | | id | member | | id | member |
|---|---|---|---|---|---|---|---|
| 0 | `UNKNOWN` (no entry in the device's 29-entry list) | | 10 | `LIGHT_RAIN` | | 20 | `LIGHT_SNOW` |
| 1 | `CLEAR_SKY` | | 11 | `RAIN` | | 21 | `SNOW` |
| 2 | `CLEAR` | | 12 | `HEAVY_RAIN` | | 22 | `HEAVY_SNOW` |
| 3 | `PARTLY_CLOUDY` | | 13 | `DRIZZLE` | | 23 | `LIGHT_SNOW_SHOWERS` |
| 4 | `HEAVY_CLOUD_COVER` | | 14 | `SLEET` | | 24 | `HEAVY_SNOW_SHOWERS` |
| 5 | `CLOUDY` | | 15 | `HEAVY_FREEZING_RAIN` | | 25 | `LIGHT_SLEET` |
| 6 | `FOG` | | 16 | `LIGHT_SHOWER` | | 26 | `SLEET_WET` (comma form `[I]`) |
| 7 | `OVERCAST` | | 17 | `HEAVY_RAIN_SHOWERS` | | 27 | `HEAVY_SLEET` |
| 8, 9 | "not in use" → `UNKNOWN` | | 18 | `THUNDERSTORMS` | | 28 | `LIGHT_SLEET_SHOWERS` |
| | | | 19 | `STRONG_THUNDERSTORMS` | | 29 | `HEAVY_SLEET_SHOWERS` |

Every id outside the table, and any non-numeric value, decodes *unknown* —
never guess for a future firmware `[S]`. On the ids 4-7 wording conflict
between the public knowledge base and the device, **the device text wins**
(LC-A.12-8 owns the `weatherTypeTexts` dump). `ctl-we-001`/`ctl-we-002` pin
the table and the fallback.

## Refusal-word table (T-13) — README §Refusal words

One mapping for all families (interim under CG-G10-8; the words themselves are
`[S]` vocabulary pinned by the vectors):

| Word | Raised by | Exception | `reason` |
|---|---|---|---|
| `argument_out_of_range` | command builders (enumerations, §Arguments out of range) | `LoxoneArgumentError` (`LoxoneCommandError`, `ValueError`) | `argument_out_of_range` |
| `no_such_command` | command lookup (a word the family does not model, e.g. audio `mute`) | `LoxoneArgumentError` | `no_such_command` |
| `not_xml` | readers of an XML reply (`/jdev/sys/info`) | `LoxoneProtocolError` | `not_xml` |
| `not_an_object` | readers of a JSON/reply object (`/jdev/cfg/api`, secured details) | `LoxoneProtocolError` | `not_an_object` |
| `secured-control` | `command()` on an `isSecured` control | `LoxoneUnsupportedError` | `secured-control` |
| configuration words (`remote-port-closed`, …) | the transport, not a builder | `LoxoneConnectionError` | the word |

Reply-error rejections keep the classes named in `transport.md` §5.7; a
refused command never reaches the wire.

## Bit-base ruling (T-49) and the flipped vectors

Ruling (README §Bit bases): a 1-based "Bit n"/"N Bit" list with no bit 0
decodes **`1 << (n − 1)`**; the worked example is the document's own
custom-temperature flag, the "5th bit" printed `0x10` (SF L2398-2411).
Non-1-based lists (audio `volumeModes`) keep their own reading. Recompute:

```console
$ python3 - <<'PY'
bit = lambda n: 1 << (n - 1)                  # 1-based default
assert bit(5) == 0x10                         # SF L2398-2411 worked example
assert {bit(1), bit(2), bit(3), bit(4), bit(6)} == {0x01, 0x02, 0x04, 0x08, 0x20}
print(bin(6), bin(1), bin(66))                # ctl-cl-032 raws: bits 2+3, bit 1, bit 2 + unnamed 0x40
print({m: [n for n in range(1, 11) if m & bit(n)] for m in (1, 2, 10)})  # ctl-en-010 fuses
PY
0b110 0b1 0b1000010
{1: [1], 2: [2], 10: [2, 4]}
```

- **`ctl-cl-032`** (IRCv2 `capability_bits`, raws `[6, 1, 66]`):
  heat `[F, T, F]`, cool `[T, F, T]`, shading `[T, F, F]`, ventilation and
  passive and range-capable all `F` — 0x06 = cooling+shading (not
  range-capable), raw 1 = heat only, 0x42 = cooling + an unnamed 0x40 bit.
  Under the old 0-based reading these were inverted; the 0-based alternative
  remains the one-line flip LC-A.12-2 decides.
- **`ctl-en-010`** (PowerUnit): given restructured to explicit
  `device_info_masks [2, 1]` + `fuse_masks [2, 1, 10]`; expect mask `1` =
  Bit 1 = backup-mode active, mask `2` = over-current **only** (backup
  false — the old expectation read both bits under `1 << n`), fuse mask 2 →
  output 2, mask 1 → none, mask 10 → outputs 2 and 4.
- No other vector used a bit base (`ctl-en-005` was already consistent).

## Vector changes (T-47/-48/-49/-50/-63/-80/-81, all five files re-derived)

Files re-serialised `json.dump(..., indent=2, ensure_ascii=False)` + trailing
newline; the irrigation file's old `\uXXXX`-escaped prose became literal text
in that pass (formatting only). Every `expect` value re-derived by hand from
the corrected spec rules; stdlib-only, no library code. Full semantic diff
vs `df26724` (source-only rows are anchor/citation sweeps listed under T-81):

| Vector | Semantic change | Generator |
|---|---|---|
| `ctl-lt-009` | **T-47**: was the rescale case (`percent_to_position 0` → `position 0.0`); now `command_set_position value 0` on a 50-100 circuit → `{"action": "off"}` (the bare 0 would be clamped up to min) | table rule |
| `ctl-lt-040` | **new** — the moved rescale case: `percent_to_position(0, 10, 90)` → `position 0.0` (0 is never rescaled into the dead-band; the builder spells it `off`, `ctl-lt-009`) | `0 if p <= 0 else …` |
| `ctl-lt-039` | **new (T-46)** — clamp vector: `command_hsv h=370 s=120 v=50` → `hsv(360,100,50)` | `python3 -c "print(min(max(370,0),360), min(max(120,0),100))"` |
| `ctl-lt-042` | **new (T-48)** — `is_on` with `active_moods ["ID0","ID778"]` → `is_on false` (mood axis decides off on the token set; must not read as on) | token-set membership |
| `ctl-cl-032` | **T-49 flip** (above) | bit snippet above |
| `ctl-cl-033` | **new** — comfortTolerance clamp: `[0.1, 5.0]` → `setComfortTolerance/0.5`, `setComfortTolerance/3` [D §IRCv2 3252-3258 "Min = 0.5, max = 3.0"] | `min(max(v,0.5),3.0)` |
| `ctl-cl-019`, `ctl-en-008`, `ctl-sy-010`, `ctl-sy-012`, `ctl-lt-025` | **T-80** — top-level `error` moved to `expect.error` (convention only; words unchanged) | key move |
| `ctl-ir-007` | **T-80** — top-level `errors` list moved into `expect` alongside `expect.actions` (per-action refusal list) | key move |
| `ctl-au-008` | **T-53/-80** — `op` renamed to the frozen `mute`; `error` → `expect.error`; source retagged honestly ("[D absence … + S negative pin]" — no claim that each word was re-probed on hardware) | key/name move |
| `ctl-en-011` | **T-81/-20** — extended: production `−3.0` → `consuming` (not producing but consuming), load `−2.0` → `providing`, wallbox `−2.0` → `providing` ("same as consumption"), cited to §EFM 2643-2668 | sign rule `kind = "…" if actual < 0 else "…"` per node type |
| `ctl-sy-009` | **T-52/-54** — `expect` key `npe_errors_n` → `ntp_errors_n`; source retagged `[R live run 2026-10-18 §13 + S]` (the `npe_` spelling is retired) | key rename |
| `ctl-se-013` | **T-12** — now `op command` on a secured Alarm: `expect {requires_code: true, error: "secured-control"}` (plain path refuses before sending; builders never see a code) | refusal rule |
| `ctl-ic-007` | **new (T-50)** — `resolve_stream_url` with template placeholder `remoteConnect`, ip `192.0.2.10`, serial `08669876`, cloud domain `loxonecloud.cn`, port 443 → `https://192-0-2-10.08669876.dyndns.loxonecloud.cn:443/cgi-bin/viewer/video.jpg` (`.cn` chosen deliberately: the domain is never a constant; ip/serial are RFC 5737 / synthetic doc values) | `f"https://{ip.replace('.', '-')}.{serial}.dyndns.{domain}:{port}/cgi-bin/viewer/video.jpg"` |
| source-only sweeps | T-81 anchors: `ctl-cl-011/012` (§IRCv2 3226-3234), `ctl-cl-014/015` (§IRCv2 3304-3310) and `ctl-cl-017` (§IRCv2 3237-3245), `ctl-cl-028` (§Ventilation 5993-6016, `[S]` slug labels), `ctl-lt-018/019/020` (§LightsceneRGB 4264-4273), `ctl-lt-022` (off ids reworded to the token-aware set), `ctl-lt-026` (LC-F.10-3 narrowed, T-47), `ctl-lt-021` (on-state step 3→2), `ctl-lt-027` (ColorPickerV2 2185-2193), `ctl-ic-005` (§Secured Details 929-935 + §Intercom 3458-3459), `ctl-ic-006` (§Intercom 3507-3509, §IntercomV2 3576-3578 + `[I]` LC-A.10-6), `ctl-se-001/002/003/016` (§Alarm 1053-1054/1095-1096/1102-1113/1120-1121 + the owner's 2026-09-13 run, breaking the circular LC-F.10-1 cite), `ctl-se-007` (§SmokeAlarm 5290-5291), `ctl-se-010/015` (§NFC 3905-3908) | `awk` block scans vs SF v17 |

## LIVE-CHECKS.md amendments (append-only; entry text never edited)

25 dated `Note (2026-11-04, WP-G.14)` notes + appends + 2 new entries. Each
supersedes only the **pointer lines** to Ported/Exposed modules and
`tests/…` functions (T-51); every note states that the question, test and
pass/fail pair stand:

| Entry | Amendment content |
|---|---|
| F#28, LC-A.8-1, LC-A.8-2 | helper pointers → `structure.md` §6 / `structure-locks.json` / `system.md` §Sun times (`ctl-sy-001`/`ctl-sy-003`) |
| LC-A.3-3, LC-A.12-5 | weather epoch pointers → `protocol.md` §5 + `weather.md` §Timestamps |
| LC-A.10-4 | **T-58** terminology/evidence note: field is the history entry's `ts` (not `events.ts`), unit undocumented → seconds reading is `[I]`, `codeDate`/`historyDate` stay [D] ms |
| LC-A.12-1 | Meter `storage_percent` flip point → `energy.md` §Meter (`ctl-en-001…003`) |
| LC-A.12-2 | **T-49**: default now `1 << (n − 1)` with the 0x10 worked example; `1 << n` remains the flip this entry decides; **FURTHER ASK**: one IRCv2 `capabilities` raw value settles all four masks; same-day anchor-fix note corrects the note's own anchors to L3029-3036 / L3193-3200 |
| LC-A.12-3 | Wallbox2/Wallbox alias rule → `energy.md` §Wallbox2 / WallboxManager |
| LC-A.12-4 | audio flip points → `audio.md` §Volume modes / §Commands / §Presence / §Connection |
| LC-A.12-6 | known sys/info children → `system.md` §`/jdev/sys/info`, `ctl-sy-009` |
| LC-A.12-7 | sun-unit constants → `system.md` §Sun times |
| LC-A.12-8 | promised table delivered → `weather.md` §Condition decoding (`ctl-we-001/002`); wording-conflict question stands |
| LC-A.11-1 | (a) vector pointers (`ctl-cl-011/012`, `ctl-cl-008`, `ctl-cl-029…031`); (b) the "≥112 split" test **restated** under the flag decode (0x10 + next-16-bits; 16/48/80 are 0 °C custom values) — superseded wording kept above the note |
| LC-A.11-2…-9 | test-function pointers → climate/ventilation/daytimer spec sections + vector ids (`ctl-cl-022…027`, `ctl-dt-001…003`) |
| LC-R.2c-1 | motion pointer (`alarm_command`, `ctl-se-005/006`); "shipped builder" sentence marked pre-rewrite-library |
| LC-R.2c-2 | number/colour flip-point pointers; **new documented witness**: SF §LightsceneRGB L4263 prints the state example `hsv(0, 100, 100)` spaced |
| LC-A.9-7, F#15 | **T-82**: `**Result:** open` appended |
| LC-F.12-3 | **T-48 FURTHER ASK**: record how off/all-on moods are spelled (`"0"`/`"777"`/`"778"` vs `ID…` tokens); the token-aware tables hold both spellings until this run decides |
| **LC-G.14-1** (new) | Does a Dimmer position at/below the circuit min read as 0 %? (`position_to_percent` at-or-below-min branch, `ctl-lt-026`) |
| **LC-G.14-2** (new) | Which free-form `details.type` strings do real Meters carry? (retired the unrecorded field-run `[O]`) |

## REVIEW-G.10 R-7 (folded in, 2026-11-04)

R-7 reported that the controls README still taught the top-level
`"error"`-instead-of-`"expect"` spelling that G.10's `docs/spec/README.md`
§3 **V-2** forbids. The offending sentence exists on G.10's own base; on
this branch the T-80 rewrite had already replaced it (all five files were
migrated at `9d2c2fe`). What R-7 correctly exposed was the ownership
wording, fixed in a follow-up commit after `7c44c4f`: §Vectors now **cites** §3 V-1
and V-2 as the single normative owner of the case shape and the failure
spelling instead of restating them, names **V-3** for keeping vectors
language-neutral (the §Refusal words class table binds the library, never
a vector), and keeps **CG-G10-8** (`docs/spec/contract-pending.md`) as the
single word→class mapping.

Hand-off items for G.10 (their file, not edited here):

1. **V-2's history sentence is done and slightly undercounts.** On
   `df26724` it is **seven** top-level keys across seven cases —
   `ctl-cl-019`, `ctl-en-008`, `ctl-au-008`, `ctl-sy-010`, `ctl-sy-012`,
   `ctl-lt-025` (`error`) plus `ctl-ir-007` (`errors`) — not six; this
   lane migrated all seven, so when G.14 and G.10 land together the
   "they are history, the owning lane migrates them" clause can be
   marked settled for the controls layer.
2. **§2.1 rows:** this WP adds **no new vector file** (the five
   `controls-*.json` all existed; only README §Vectors gained the fifth
   row per T-3), so the 20/20 mapping check needs no new row from here.

## REVIEW-G.14 dispositions (2026-11-04, delta on `b8cf32c`)

| Finding | Disposition |
|---|---|
| **F-1 (blocking)** | **fixed** (`d9c6018`): `(E-70)` dropped from `ctl-sh-017`'s source (the sentence already carries the [D absence] anchors + `S`), `— E-42` dropped from `ctl-lt-032`'s `current` (prose stands alone). The T-81 row above now states the first pass missed the two vector strings. Non-vacuity: `grep -rn 'E-[0-9][0-9]' docs/spec/vectors/controls-*.json` printed exactly the two lines at `b8cf32c`, prints nothing now. |
| **F-2** | **taken** (`b24c27b`): nine spots (system.md eight — the review counted seven — and `ctl-sy-009`) use the base idiom `[R live run 2026-10-18 §n]`; `live/README.md` appears nowhere in `docs/spec` now. The sibling `research/04 §2.12` anchor resolves in-repo (`docs/rework/research/04-loxone-protocol-and-features.md` §2.12) and stays. |
| **F-3** | **taken where honest** (`035ab68`): `current` added to `ctl-lt-009`, `ctl-lt-042`, `ctl-cl-033`, `ctl-en-010`, `ctl-se-013` — each claim re-verified read-only against merged `src/` (dimmer `f"{position:g}"` → `"0"`; `lcv2_is_on` unreadable-token-as-on; `command_comfort_tolerance` raises; `1 << n` in energy; no pre-send secured refusal). **`ctl-cl-032` gets none**: the review's row cites `energy.py`, but the merged `CapabilityBits` (`climate.py`) already carries 1-based values 1/2/4/8/16/32 — that case does **not** diverge from the merged library, and a `current` there would state a false delta. |
| **F-4** | **taken** (`52ed1b8`): the Dimmer clamp is quoted verbatim — "if position is over min [sic — the document's own misprint for *under*], min will be set" — against the export line L2465-2466. |
| **F-5** | **taken** (`e63a1bf`): README §Bit bases cites `6274-6281`, spanning "Bit 1: Fuse for Output 1,…" at L6281; the same defect in `ctl-en-010`'s source (also introduced this branch) fixed in the same commit. Residual **pre-existing** instances on `df26724` — `energy.md:85` (`fuse` cited `6274-6279`) and `energy.md:89` ("Bit 10" cited inside `6285-6296`; it is at L6298) — are outside this review's allowed delta and the first is base-original, so they go to the owner list below instead. |
| **F-6** | **taken** (this file): the T-52 row now states the two skill-case-rule `[O]` tags stay `[O]` — genuine observations of the 2026-10-18 live run — and only the unrecorded `[O]`s were retagged. |
| **F-7** | **noted, not touched** (this file): the three residual module pointers (`F#9`→`protocol/framing.py`, `LC-A.2-1`→`errors.py`/protocol, `F#21`→`tests/structure/test_index.py`) sit outside the prompt's `src/aioloxone/controls/\|tests/controls/` grep scope, in G.11/G.13/A-lane territory; all 19 in-scope hits remain above their dated amendments. |

**Legacy observation (G.13 runner, `shading.md:118`)**: on `df26724` that line
quotes the review request *"keep the legacy device class"* — the referent is the
**pre-rewrite integration's** device class (the sentence itself says "the
pre-rewrite integration kept the class"), not Loxone's own terminology; this
branch's shading commit `48323a2` had already reworded it to *"keep the old
device class"*, so
nothing remains: the gate grep over `docs/spec` (incl. `\blegacy\b`) is empty on
this branch and no further change was made.

## Owner items

1. **Full LIVE-CHECKS restatement (T-51 remainder)**: 15 `F#…` ids are cited
   across docs but have no entry in `LIVE-CHECKS.md` §Open: F#2, F#3, F#4,
   F#13, F#16, F#17, F#18, F#22, F#24, F#25, F#27, F#30, F#31, F#32, F#34
   (defined: F#8-12, F#15, F#20, F#21, F#28). They are pre-WP-G.14 carry-overs
   (incl. the F#27 T-63 flagged as nonexistent, cited here for F#21 halves and
   F#15 for the wallbox gap, whose entry now carries its Result line); this WP
   cannot invent entries — needs a numbering-owner restatement pass.
2. **CG-G10-4/-5/-8/-13 decisions** (table at top) and the time-span
   exception `[P]` in README §Arguments out of range: interim rules are in
   the specs; `docs/contract.md` §10 stays untouched until the owner rules.
3. **LC-A.5-1** exists ("the auth corners the fake has to invent — owned by
   A.5"); no WP-G.14 action — the A.5/testing lane owns it.
4. **Patch 09 / uv.lock**: the owner's dev-dependency patch is still unmerged;
   `uv.lock` re-locks during `uv run` in worktrees and was again **not
   committed** — run `git checkout -- uv.lock` before reviewing `git status`.
5. Vector `current` keys describe the merged pre-rewrite library (prose only,
   never expectations); they retire with the R.3 base→live rewrite.
6. **F-7 hand-off** (queue for G.11/G.13/A-lanes): LIVE-CHECKS module pointers
   outside the controls grep scope — `F#9` → `src/aioloxone/protocol/framing.py`
   (:79), `LC-A.2-1` → `errors.py`/protocol (:171, 173), `F#21` →
   `tests/structure/test_index.py` (:380).
7. **Pre-existing PowerUnit anchor nits** (base `df26724`, outside REVIEW-G.14's
   allowed delta): `energy.md:85` cites the `fuse` bitmask as `6274-6279` (the
   Bit-1 line is L6281) and `energy.md:89` cites "Bit 10: Device is
   overheating" inside `6285-6296` (it is at L6298). One-line fixes for whichever
   lane next loads `energy.md` (likely R.3).

## Verification

Per the package prompt (worktree venv, `uv run --no-sync …`):

- `python3 -m json.tool` on all five vector files — clean.
- Negative-vector check (every `expect` with `error`/`errors` uses the one
  convention; refusal words ∈ README table) — ok, computed ad hoc with
  stdlib `json` over the five files (no script ships for it yet).
- `uv run --no-sync python scripts/provenance/citations.py docs/spec` —
  `0 hit(s)`.
- `grep -rniE 'pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b' docs/spec` —
  empty.
- `uv run --no-sync pytest` — **1828 passed** (identical to base `df26724`;
  no library code changed).
- `uv run --no-sync prek run --all-files` — green.
- `git status --short` — clean (after `git checkout -- uv.lock`).
