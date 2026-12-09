# P.11c — a schema-driven anonymiser

Status: design for WP-P.11c (branch `wp/P.11a-anonymiser`), written before the code.
Inputs: the P.11a review (MA-1, MI-1 … MI-4), the P.11b review (items 1–7) and the
probes `P.11a-probes/probe.py` and `probe2.py` kept by the reviewer.

## 1. Why the anonymiser changes shape

Three review rounds found new leak shapes in a walker that decided by *key name*,
*count* and *regex*: a number under `frequency` survived because `frequency` is a
statistic key, wherever it stood (`rooms.<r>.statistic.frequency`,
`controls.<c>.extraData.statistic.frequency`, a list under `restrictions`); a room
name became "protocol vocabulary" because two state maps repeated it; an icon passed
because its *shape* looked like an icon. None of these rules can be default-deny: each
describes what a value looks like, not where the structure format allows it.

P.11c replaces the rules with one **declarative schema of the structure file**. A path
is kept only if the schema describes it; a value only if it has the kind the schema gives
that path. `self_check()` validates the output against the same schema. There is one
source of truth, so a value the rewrite keeps is a value the check accepts, and a value
that slipped through the rewrite fails the check.

## 2. The schema

The schema is a tree of five node types, in `src/aioloxone/_anonymise_schema.py`:

| Node | JSON | Rule |
|---|---|---|
| `Record(fields)` | object | a key not in `fields` is **dropped** with its value |
| `IdMap(key, value)` | object | the key must have the key kind (§2.2); otherwise the entry is dropped |
| `StateMap(vocabulary)` | object | name → state uuid (or a list of uuids, SR-1.2); §2.3 |
| `NamedMap(keys, value)` | object | a fixed set of documented keys; others dropped |
| `ArrayOf(item)` | array | the only place an array is kept; an array anywhere else is dropped |
| `Either(options)` | any | the first option whose JSON type matches decides |
| `Leaf(kind, …)` | scalar | §2.1 |

The record type of a value comes **only from the path that leads to it**: the tree says
that `controls.<key>` is a control and `controls.<key>.subControls.<key>` is a control;
it says nothing about `rooms.<r>.statistic`, so that key is dropped. The immediate key
label is never consulted on its own, and nothing is counted.

### 2.1 Leaf kinds

| Kind | Kept when | Otherwise |
|---|---|---|
| `uuid` | a uuid, optionally `/suffix` (SR-4.3, SR-4.5) — remapped | dropped |
| `name` | never: project text, replaced by a `<Kind> <hash>` pseudonym | — |
| `text` | never: free text, replaced by a `Value <hash>` pseudonym | — |
| `control_type` | a type the controls spec documents (§2.3) or the registry knows, or empty (SR-3.9) | pseudonym |
| `enum(values)` | exactly one of `values` (category `type`: SR-3.4) | pseudonym |
| `icon` | a documented built-in icon name, or exactly `Icons/<uuid>.png` (uuid remapped) | pseudonym |
| `format` | a printf format with at most a unit (`%.1f°C`), naming no known name | pseudonym |
| `unit` | a unit from the unit list | pseudonym |
| `weather_label` | a documented weather quantity (protocol §5.4, SR-3.10) | pseudonym |
| `color` | `#rrggbb` text [O] | dropped |
| `number(integral, low, high)` | a JSON number (not a boolean), integral if asked, inside `[low, high]` | dropped |
| `bool` | a JSON boolean | dropped |
| `timestamp` | `YYYY-MM-DD hh:mm:ss` (SR-1.9) | pseudonym |
| `personal` | never: an `msInfo` field the redaction rule set marks (SR-7.5) — a number (the coordinates) becomes `0`, the serial a synthetic one, a URL or host an `example.invalid` address, any other text a pseudonym | — |
| `language`, `version` | `languageCode`, `swVersion` in their own shape | pseudonym |

Numbers carry their documented shape:

| Path | Shape | Source |
|---|---|---|
| `rooms/cats/controls/subControls.defaultRating` | integer 0–10 | SR-3.4, SR-3.10 (a rating; bound is policy) |
| `cats.color` | integer 0–0xFFFFFF, or `#rrggbb` text | SR-3.10 "number" [D]; text [O capture] |
| `cats.colorShade` | integer 0–100 | SR-3.10 (bound is policy) |
| `controls.restrictions` | integer 0–63 | SR-6.1: bits 0–5 |
| `statistic.frequency` | integer 0–12 | SR-5.6 frequency codes |
| `statistic.outputs[].id` | integer 0–6 | SR-5.6 |
| `statistic.outputs[].visuType` | integer 0–2 | SR-5.6 |
| `weatherFieldTypes[].id` | integer 0–999 | SR-3.6 [O] (policy bound) |
| `weatherFieldTypes[].analog` | boolean or integer 0–1 | SR-3.6 [O] |
| `msInfo.tempUnit` | integer 0–9 | SR-3.1 |
| `msInfo.miniserverType` | integer 0–9 | SR-3.2 |
| `msInfo.currentUser.userRights` | integer 0–2³²−1, or an array of pseudonymised strings | SR-3.1, LC-R.2b-7 |

A phone number (`32475123456`), a coordinate (`51.0543`) or any fraction under one of
these keys is outside its shape and dropped.

### 2.2 Key kinds of id maps

| Key kind | Kept | Where |
|---|---|---|
| `uuid` | a uuid | `rooms`, `cats`, `messageCenter` |
| `control` | a uuid or `<uuid>/<suffix>` | `controls` (SR-4.5 flat sub-controls) |
| `subcontrol` | a uuid, `<uuid>/<suffix>` or a bare suffix | `subControls` (SR-4.5) |
| `decimal` | canonical decimal text (SR-3.5) | `operatingModes`, `weatherTypeTexts` |

A sub-control **suffix** is kept when it is an I/O tag (`AI1`, `AQ2`: up to four capitals
and up to three digits) that is not itself a known name, or a documented state word of any
control type (`masterValue`); any other suffix is pseudonymised (review P.11b item 2: the
textual suffix of a uuid-shaped key gets the same rule as a state name).

### 2.3 State maps

A state-map key is kept only when it is a **documented state for that position**:

* `controls.<c>.states` and `subControls.<s>.states`: the words the controls spec
  documents for the control's `type` (`docs/spec/controls/*.md`), plus `jLocked`, which
  SR-6.3 gives every control. The control type is read from the record the state map
  belongs to — the record that the *path* says is a control — never from a count, so a
  type that occurs once keeps its documented states (review P.11b item 5);
* `globalStates`: the documented members of SR-3.3;
* `messageCenter.<b>.states`: `changed` (SR-3.7);
* `weatherServer.states`: `actual`, `forecast` (SR-3.6).

Any other key is **pseudonymised** (not dropped: its uuid still binds the event-table
records to the structure). The value must be a uuid (or a list of uuids, SR-1.2); any other
value drops the entry.

The per-type table is a literal in the schema module (the library ships without `docs/`).
`tests/anonymise_spec_states.py` regenerates it from the spec — the back-quoted wire words
of each type's section — and `tests/test_anonymise_schema.py` asserts the literal equals
the spec. Editing the spec without the table, or the table without the spec, fails a test.

### 2.4 The document

```
root
├─ lastModified            timestamp
├─ msInfo                  Record: SR-3.10 msInfo table (+ swVersion [O]); currentUser Record;
│                          its personal fields are those the redaction rule set marks (CG-G10-6:
│                          the schema keeps no second list of personal fields)
├─ globalStates            StateMap(global)
├─ operatingModes          IdMap(decimal → name "Mode")
├─ rooms                   IdMap(uuid → {uuid, name, image: icon, defaultRating})
├─ cats                    IdMap(uuid → {uuid, name, type: enum, color, colorShade, defaultRating})
├─ controls                IdMap(control → CONTROL)
├─ messageCenter           IdMap(uuid → {uuid, name, uuidAction, states: StateMap(message)})
└─ weatherServer           Record{states, format: NamedMap(documented quantities → format),
                                  weatherTypeTexts: IdMap(decimal → text),
                                  weatherFieldTypes: ArrayOf({id, name, analog, unit, format})}
CONTROL = Record{name, type: control_type, uuidAction, defaultRating, isSecured, room, cat,
                 states: StateMap(control), securedDetails, statistic, restrictions,
                 hasControlNotes, subControls: IdMap(subcontrol → CONTROL)}
statistic = Record{frequency, outputs: ArrayOf({id, name, format, uuid, visuType})}
```

Everything else is dropped — keys and values, at any depth: `autopilot`, `times`,
`modes`, `roomGroups`, `caller`, `mailer`, `mediaServer` (SR-3.8: untyped, kept raw by the
model, so the structure spec does not describe them) and every unknown top-level section.
A control's `details` block stays out, as in P.11a (camera and intercom credentials). A
dropped subtree is still *scrubbed* so its shapes are learned: a phone number that sat in
`caller` and reappears in a frame is still found by the self-check.

## 3. Event tables

The structure walk classifies every state uuid it keeps:

| Class | Value table | Text table |
|---|---|---|
| credential (SR-7, NFC) | record dropped | record dropped |
| location (§4) | `0` | pseudonym |
| free text (NFC `codes`/`history`, intercom `address`, `TextInput.text`) | kept | pseudonym |
| documented reading (§2.3) | kept | kept only as a measurement or clock time, never a coordinate |
| anything else (an undocumented state, an unknown uuid) | `0` | pseudonym |

The daytimer and weather tables keep their values (owner ruling 2026-12-06).

## 4. Location rules

* **One coordinate matcher**, `_coordinates(text)`, used by the rewrite *and* the
  self-check. It finds a decimal with four or more fraction digits (point or comma) with any
  number of leading zeros (`0013,1275`), a decimal with a degree sign or degree-minute-second
  form (`51.05°`, `51°3'15"N`), and a **pair** of decimals separated by `;`, `/`, a space
  or `, ` — a pair is judged as a pair: both parts within ±90/±180 and at least one not
  round (`53.26; 0.00`, `53,26; 13,12`). A number followed by an explicit non-geographic
  unit (`°C`, `°F`, `%`, `W`, `kWh`, `hPa`, … the unit list) is a measurement and is not a
  coordinate (`21.5432 °C` is kept — review P.11b item 6).
* The astronomical/time-zone state list gains the P.11b aliases: `solarMidday`,
  `sunTransit`, `sunAlt`, `zeitzone`, `tijdzone`, `zomertijdOffset` (and the
  `sommerzeit`/`winterzeit`/`wintertijd` words of the same family).

## 5. Icons

The structure spec documents `image` as an "icon name" (SR-3.4) and lists **no** built-in
icon vocabulary. The built-in vocabulary is therefore empty until a documented list exists,
and the only kept icon form is a custom icon, exactly `Icons/<uuid>.png` with the uuid
remapped. `IconsFilled/lightbulb-3.svg`, `unknownperson` and `Icons/<uuid>-private.png`
all become pseudonyms (review P.11b item 3). The parser reads `image` as opaque text, so a
pseudonym costs the model nothing.

## 6. self_check

`self_check()` walks a structure output with the same tree. A dropped key, an off-kind
value, an unreviewed state key (not documented and not a pseudonym), an array where none is
declared, a `details` block: each is a hit. The string scans of P.11a (originals, shapes,
names) still run over the whole output, and the coordinate scan uses the §4 matcher. A
binary frame is checked against the §3 classes: a non-zero value or a kept text of a state
that is not a documented reading is a hit.

## 7. What this costs

* Recordings keep less: undocumented state names become `Key <hash>`, undocumented
  sections are gone, undocumented states read `0`. The parsed model keeps every control,
  room and category; a control of an undocumented type keeps its uuid but no state names.
* Recordings say the current `aioloxone.anonymise.ANONYMISER_VERSION` (`6` since WP-L.5l).
* Residual: a documented reading's value-table number is kept whatever it is (the spec
  documents no range per state); a documented free-text-shaped state that the spec does not
  name as free text keeps a measurement-shaped text.
