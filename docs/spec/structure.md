# Behaviour specification — structure model (`LoxAPP3.json`)

Part of WP-R R.2 (`docs/spec/`). This file is the language-neutral behaviour
spec for the structure-file model: how a Miniserver structure document is
parsed once into a typed, read-only view — parsing contract, firmware
normalisation, the uuid index, units and `cfmt` formats, locks,
credential-safety rules, the structure diff, and the rooms/sections view.
An R.3 implementer who has never seen the pre-rewrite code must be able to
rebuild the layer from this spec plus the clean inputs of WP-R §3 alone.
Crisp rules are mirrored by the vectors `docs/spec/vectors/structure*.json`
and `docs/spec/vectors/cfmt*.json`; where this file says "vector", the case
ids are in those files.

Evidence tags (prompts README §4.4): **[D]** the Loxone *Structure File*
document v17 (31.3.2026) or v16, cited by page and section, and *Communicating
with the Miniserver* v16 where parsing crosses the wire; **[O]** a recorded
observation — an `LC-*`/`F#*` entry in `LIVE-CHECKS.md`, the read-only
captures of 2026-10-18, or a synthetic corpus entry (shapes only);
**[R]** a reverse-engineering note in the owner's Config-analysis set
(restated here, never quoted with its code locations); **[X]** another
client's behaviour, read not transcribed; **[I]** inferred — prescriptive
rules and residual doubts that no allowed source settles, each named for
R.3 and, where it is a claim about device behaviour, carrying a live-check
id `LC-R.2b-<n>` (or naming an open entry that already asks the question).
"[contract]" cites the repository's own session contract (`docs/contract.md`)
and the rework proposal's design rules, which are clean inputs (WP-R §3).
"[policy]" is a prescriptive decision of this spec — our own choice where
the allowed sources are silent or contradict each other; the premises a
policy rule leans on carry their own tags inside the rule. Vocabulary that
`docs/contract.md` itself fixes (`dataclass`, `None`) is the sanctioned
contract vocabulary, like `last_modified` and `controls`.

Two halves are explicitly **not** here: the device-address half of the
command-target question (physical device addresses accepted by some command
paths belong to the command-builder/transport layer of a later package), and
everything per-control-family (states, commands, value ranges — `docs/spec/`
controls files of R.2c). The wire forms (binary event tables, the printable
form of a uuid decoded from 16 raw bytes) belong to the protocol spec of
R.2a; this file only fixes what the *structure document itself* contains.

Rule numbering: `SR-<section>.<n>`; vectors cite these ids in `source`.

## 1. Parsing contract

The input is one structure document — the file the Miniserver serves at
`data/LoxAPP3.json`, whose shape is the subject of the *Structure File*
document [D v17 p. 2, "Structure File"/intro]. The parse is a single pure
step: bytes, text, or an already-loaded JSON object in; a frozen, typed,
read-only model out. "[contract]" rework-proposal design rule 1 ("Parse
once"): consumers never handle raw dictionaries afterwards.

- **SR-1.1 [D/O]** A state-name entry whose value is a string is the
  document's own spelling; the document defines `states` as a "list of state
  uuids for the control" [D v17 p. 15, Controls / Optional fields]. A real
  device file delivers every typed section documented in §2–§9 below
  [O capture 2026-10-18 shapes; research note "Structure file essentials"].
- **SR-1.2 [I, LC-R.2b-5]** A `states` entry whose value is a JSON *list*
  instead of a string is not a state-name binding (nothing in the allowed
  sources shows Loxone doing this; the claim it ever happens is old-code-only).
  The rebuild must still tolerate it: list values are never placed in the
  typed state-name map, and any uuid strings inside them are still counted
  by the belongs-to-this-server index (SR-4.2). Drop the tolerance if the
  live check observes none.
- **SR-1.3 [D-derived, policy]** Unknown keys and undocumented sections are
  kept and ignored, never rejected. The premise is observed: real files
  carry more than the document lists — extra `globalStates` names
  (`operatingMode`, `hasInternet`, `plannedTasks`, `pastTasks`,
  `userSettings`, …) [O research note "Structure file essentials"],
  `weatherFieldTypes`/`weatherTypeTexts` beyond the two documented weather
  states [O capture 2026-10-18], and the document itself grows fields each
  release (its revision history lists additions up to 17.0, e.g. a new
  category colour-shade "Since V17.0") [D v17 p. 12, cats; p. 155-157,
  Revision History]. A consumer that crashes on an undocumented key breaks
  on the next firmware.
- **SR-1.4 [policy, from O]** Malformed entries are skipped, not fatal: a
  section that is not an object parses as empty; an entry that is not an
  object is dropped; a string-typed field carrying the wrong JSON type
  falls back to its default (`""` for text, `0`/absent for integers where a
  default is stated below). Same premise as SR-1.3 plus the rework rule
  that a bad document must never take a consumer down "[contract]". The one
  fatal case: the document as a whole is not a JSON object (undecodable
  text or a JSON array/atom) — that is an unsupported-document error naming
  the structure file as the feature "[contract]", because there is nothing
  to model.
- **SR-1.5 [policy]** The model is read-only and never mutates its input.
  Every mapping the model exposes is read-only; collections copied at
  parse time where the model writes into its own shape. The input object,
  if one was handed in, keeps its shape; nested raw payloads may be shared
  by reference *provided nothing writes into them* (SR-1.7).
- **SR-1.6 [policy]** What stays raw: the whole document (`Structure.raw`)
  and each control's type-specific `details` payload [D v17 p. 15,
  "visualisation details"], kept as plain JSON for diagnostics only — the
  unsupported-block snippet a consumer may show a user "[contract]" rework
  differentiator]. `raw` is excluded from equality and from any debug
  representation, on `Structure` and on every `Control`. Type-specific
  payloads are never handed out as the serialisable model view (SR-1.8).
- **SR-1.7 [D-derived]** Nothing inside the structure layer ever writes
  into `raw` or `details`, and no consumer may rely on the model
  re-reading them; typed data is complete at parse time. Premise: the
  document is static between reloads — the reload marker is `lastModified`
  [D v17 p. 9, lastModified; D Communicating v16 p. 25].
- **SR-1.8 [policy]** A lean serialisable view (dataclass fields minus
  `raw` and the uuid index) is offered for snapshots and diagnostics; the
  full-document view remains available only through the session contract's
  serialiser "[contract]". The lean view contains no secrets beyond the
  personal fields listed in §7 — those follow the single redaction hook
  (SR-7.6, pending contract-gate item CG-3).
- **SR-1.9 [D + O + I, LC-R.2b-2]** Key-spelling tolerance. Lowercase `lastModified`
  is the documented marker [D v17 p. 9] and the spelling a real device
  sends [O capture 2026-10-18]. For the area unit, the *documented* key is
  the mis-spelling `squareMeasureligh` [D v16 and v17 p. 9, msInfo] while
  the real device sends `squareMeasure` [O capture 2026-10-18] — so the
  model reads the real spelling first and falls back to the documented
  mis-spelling, and every other key whose two documented spellings ever
  differ resolves real-file-first, document-second. Accepting an all-
  initial-capital `LastModified` variant is old-code-only defensive
  tolerance with no observed sender: it is **[I, LC-R.2b-2]**, checked as
  part of the spelling survey; until then it costs nothing and may stay,
  checked after the lowercase name (lowercase wins when both are present).
- **SR-1.10 [O + policy]** Text decoding of a byte input is UTF-8 with a
  latin-1 fallback (latin-1 cannot fail), because the document contains
  free project text and non-UTF-8 single-byte payloads occur in Loxone
  text replies. Real files carry free names with non-ASCII letters [O
  shape]. Which code page the Miniserver writes for non-UTF-8 project
  text is not settled here — that doubt rides on the open encoding check
  F#8; the fallback is a prescriptive last resort so decoding itself
  never raises.

## 2. Firmware normalisation

The structure document carries **no firmware field** on current firmware:
`msInfo` is documented field-by-field (SR-3.1) and contains no version
[D v17 p. 9-11, absence — verified against v16 as well], and a real device
file's `msInfo` carries none [O capture 2026-10-18; research note
"Structure file essentials"]. The live version source is the reachability
request `jdev/cfg/apiKey`, whose reply names the machine and its version
[D Communicating v16 p. 8, step 1a + p. 10, and the response shape
`snr`, `version`, `key`, `httpsStatus`, `local` [D/O]]; a captured reply on
firmware 17 shows a four-part dotted version string [O capture 2026-10-18,
shape only]. Generation classification comes from `msInfo.miniserverType`
(SR-3.2) [D v17 p. 10], **never** from a version number.

Rules for a caller who hands the model layer a version value from any
source (a cached old document, the `cfg/apiKey` reply, or nothing):

- **SR-2.1 [O + I, LC-R.2b-1]** Normalise a version value to a dotted string:
  `None`/missing and empty are the empty string; a string is stripped of
  surrounding whitespace; a list/tuple of parts joins with `.` skipping
  `None` and empty parts; any other single value renders as its text.
  Both shapes are claimed for real files — the finished string on one
  generation, the list of parts on another — but the current document
  carries no firmware field at all, so the shape claim is [I, LC-R.2b-1]:
  the survey names which generations send which shape. (Joining a *string*
  part-by-part would interleave dots between characters — the rebuild must
  not do that.)
- **SR-2.2 [I, LC-R.2b-1]** Numeric parts: split a string on `.` or take
  the list parts; every part must be pure ASCII digits, else "not
  checkable" (`None`); the result is the integer tuple, empty input is
  "not checkable". A non-string, non-list input is "not checkable". A
  boolean is not a numeric part.
- **SR-2.3 [I, LC-R.2b-1]** Minimum-firmware check: compare the first
  three parts of SR-2.2 against the floor `(7, 0, 0)`, zero-padding
  shorter versions; a newer major is supported; "not checkable" counts as
  *supported* — a repair must never fire for a version the code could not
  verify. The floor itself is a claim about when the JSON websocket
  protocol (public-key tokens, token commands, structure download) became
  available; no allowed document states it, so it is **[I, LC-R.2b-1]**
  (an old-device or volunteer survey names the true floor; the symptom of
  a too-low floor is silent failure, which the connection layer reports
  anyway).
- **SR-2.4 [D + I, LC-R.2b-1]** The interplay of version strings with Gen 2
  classification: **none is specified, by rule.** `miniserverType` 0-4 is
  the documented and only classification [D v17 p. 10]. The circulated
  claim that devices on firmware 11 through 15 report a version whose first
  part is `8` has no source in any allowed document, capture, or note — it
  is recorded here as **[I, LC-R.2b-1]** (survey of `cfg/apiKey` versions
  across generations) and the model must not classify from any version
  number, which makes the claim non-load-bearing. Where the residual doubt
  matters (a floor check on an old device), SR-2.3's fail-open already
  covers it.
- **SR-2.5 [O]** The Loxone-epoch instant: Loxone's internal clock base is
  2009-01-01T00:00:00Z (Unix seconds `1230768000`). One documented use is
  the binary statistics stream — "seconds since 1.1.2009 in local
  Miniserver-time" [D v17 p. 19, BinaryFormat] — and the same base with
  the value *as milliseconds* is what the Message Center's `changed` state
  counts [O, named in F#21's family and LC-A.12-9; the seconds-vs-ms
  split per state is exactly what LC-A.12-9 settles]. Conversion rule: a
  numeric millisecond counter becomes an aware UTC datetime by adding
  base + value/1000; guards return nothing (not an error) for booleans,
  non-numbers, non-finite floats, and values outside the platform's
  datetime range, so a corrupt stream value cannot take a consumer down
  [policy]. Vectors: `structure-firmware.json`.

## 3. Section models

- **SR-3.1 [D]** `msInfo` types, with defaults when the section or a field
  is missing: serial number, Miniserver name, project name, local and
  remote URL, hostname (only when set to DHCP, since 13.3), temperature
  unit (`tempUnit` 0 = °C, 1 = °F; anything else = °C), currency symbol,
  area unit (SR-1.9), location address, latitude/longitude/altitude
  (since 12.16.14), category and room display titles, the generation
  (SR-3.2), the rating-sort flag (`sortByRating`), the current user
  (`uuid`, `name`, `isAdmin`, `changePassword`, and the rights field
  `userRights` — documented as a list of permission strings [D v17
  p. 10] but delivered on the captured device as an **integer bitmap**
  (all-bits-set), a contradiction no document mentions [O capture
  2026-10-18]; the model therefore keeps the delivered value: an
  integer is preserved whole — the bits are **not** decoded — a list
  is filtered to its string members, anything else becomes empty;
  which generations deliver which shape and what the bits mean is
  **LC-R.2b-7**), and the language code [O — documented field list
  v17 p. 9-11; `languageCode` is undocumented but delivered [O research
  note]].
  The deprecated heating/cooling-period fields are not modelled; the
  document marks them DEPRECATED and names replacement commands
  [D v17 p. 10]. All personal fields (§7).
- **SR-3.2 [D]** Generation from `miniserverType`: 0 Miniserver (Gen 1),
  1 Miniserver Go (Gen 1), 2 Miniserver (Gen 2), 3 Miniserver Go (Gen 2),
  4 Miniserver Compact; any other value or type is Unknown. Booleans are
  not codes [policy].
- **SR-3.3 [D + O]** `globalStates` is a name → state-uuid map, kept as
  delivered (undocumented names pass through — see SR-1.3). The documented
  members and their units: `sunrise` — seconds since midnight, `sunset` —
  minutes since midnight [D v17 p. 11]. The document contradicts itself:
  one base each, in the same list, almost certainly one wrong. **Do not
  convert either value**; the model hands out the two state uuids only,
  until LC-A.8-2 (re-asked as LC-A.12-7) names the base per state.
  `notifications`, `miniserverTime`, `favColors`, `favColorSequences`,
  `liveSearch`, `modifications` are [D v17 p. 11] and stay name → uuid;
  their payloads stream on the event tables (protocol spec of R.2a).
- **SR-3.4 [D]** `rooms` keyed by uuid → {uuid, name, image icon,
  default-rating number (`defaultRating`)} [D v17 p. 12]. `cats` keyed by
  uuid → {uuid, name, semantic type (`lights`, `indoortemperature`,
  `shading`, `media`, or free text [O]), colour number, colour shade
  (since 17.0)} [D v17 p. 12]. `defaultRating` is documented under
  **rooms only** — p. 12's category list is type, colour and colour
  shade — and no allowed source gives it to categories, so the typed
  category object carries **no rating field** (the rooms citation must
  not be stretched to cover cats).
- **SR-3.5 [O]** `operatingModes` maps integer ids — 0…11 and −1…−6 on the
  captured device — to project-chosen display names. The names are project
  text (the capture's project chose Dutch names): key logic on ids, never
  on the strings [O capture 2026-10-18 shapes; the document describes
  operating modes without enumerating ids [D v17 p. 12]]. Keys that are
  not integers or names that are not strings are skipped.
- **SR-3.6 [D + O]** `weatherServer` (present only with cloud weather)
  types `states` (the `actual`/`forecast` uuids) and `format` (per-quantity
  printf formats) [D v17 p. 12-13]; `weatherFieldTypes` entries carry
  `{id, name, analog, unit?, format?}` and `weatherTypeTexts` the code →
  text table [D shape absent from v17's field list — [O capture 2026-10-18,
  22 field entries with explicit units, 29 texts]]. Weather maps by field
  **id**, and the explicit `unit` on a field outranks its format string for
  display; per-field mapping itself is the controls layer's (R.2c).
  Everything else in the section stays raw.
- **SR-3.7 [D]** `messageCenter` (since 10.0) keyed per block → {uuid,
  name, command uuid (`uuidAction`, falling back to the key), states map};
  its `changed` state carries the modification timestamp [D v17 p. 14-15].
  Entry fetching is extras territory (R.6), not the structure model.
- **SR-3.8 [D]** Untyped top-level sections (autopilot, mediaServer,
  times, caller, mailer, modes, roomGroups, …) stay raw. The typed view
  exposes them only where a consumer of this layer needs them (SR-3.6,
  SR-3.7). Documented shapes exist for mediaServer [D v17 p. 13-14] and
  are cited there if R.3 wants them typed later.
- **SR-3.9 [D]** Control typing (per control family — state names,
  commands, ranges) is R.2c; this layer hands out the generic control
  (§4) and its registry hook: an unknown or empty type name yields the
  generic shape (empty type means "do not visualise" [D v17 p. 15], so
  `visualised` is exactly "the type string is not empty"), each unknown
  type logged once per process at debug level (noise control, policy).

## 4. Controls, rooms resolution, and the uuid index

The controls section is keyed by file key. Sub-controls appear in two file
shapes: nested under a control's `subControls` object and, on some
generations, as flat sibling keys `<parent>/<suffix>` in the controls
section (captured example suffixes `AI1`, `masterValue`) [O research note +
capture shapes]. Rules:

- **SR-4.1 [D + O]** A control's typed view: file key (`uuid` — for a
  sub-control that is the `<parent>/<suffix>` key), command address
  (`uuidAction`, defaulting to the file key — the document calls
  `uuidAction` the control's unique identifier [D v17 p. 15]), name, type,
  resolved room and category objects (not uuids; `None` when the field is
  missing or the uuid dangles — sub-controls carry neither field and
  inherit nothing: consumers fall back to the parent [O]), state-name →
  uuid map (SR-1.1/1.2), `details` (raw by policy, SR-1.6), sub-controls
  (with the parent's file key on each), secured flag (`isSecured`,
  documented: the visualisation password is required [D v17 p. 15]), the
  restrictions bitmap (§6), lockable (`details.jLockable` [D v17 p. 16]),
  history flag (`details.hasHistory`), control-notes flag
  (`hasControlNotes` [D v17 p. 16]), the statistic block (SR-5.6), the
  rating (`defaultRating` — a *documented mandatory field* [D v17 p. 15];
  missing → none; exposing it is additive to the session contract), and
  `visualised`
  (SR-3.9).
- **SR-4.2 [O + I, LC-R.2b-6]** Two flat indexes over the whole document, built at
  parse time: (a) *belongs-to-this-server*: the command uuid (`uuidAction`
  string) and every state-uuid string of every block-like object at *any
  depth of any section* — message-center and autopilot blocks included
  ("any section/any depth" is the inferred generalisation of the two
  sections where it was observed: controls and message center — **[I,
  LC-R.2b-6]**); (b) *state owner*: each string state uuid of each typed
  control (sub-controls included) → (control, state name); when two
  controls bind the same state uuid the owner is the one whose file key
  sorts **first in plain lexicographic order of the key text** — no
  document-order or insertion-order dependence, because JSON key order
  is not observable in every language, so every implementation must
  pick the same owner [policy]. Index (a) answers "does this uuid come
  from this Miniserver" for both command-addressable and streamed
  uuids. Vectors: `structure-index.json`.
- **SR-4.3 [D + O + policy]** Loxone object id, printable form. Real
  files deliver 35-character lowercase ids shaped `8-4-4-16` (four hex
  groups, the last 16 digits undivided) — all ids in the captured device
  file have that shape [O capture 2026-10-18]; that is **not** RFC 4122's
  `8-4-4-4-12`. **Two shapes are recognised, and only these:** the
  35-character device shape, and the 42-character **fixture shape**
  `8-4-4-4-18` (four dashes, the last group 18 hex digits) used by this
  repository's synthetic fixture kit [policy: the kit's ids carry that
  shape throughout `tests/` — e.g. `tests/fixtures/structure/` — and
  recognising it keeps the shared kit usable unchanged]. The RFC shape
  is deliberately **not** recognised: no allowed source delivers it, and
  a leading match on it would truncate every 42-character fixture id to
  a 36-character prefix [policy]. The two recognised shapes are mutually
  exclusive — the device shape needs a hex digit exactly where the
  fixture shape carries its fourth dash, so no string can match both and
  no preference rule is needed or given. Extraction and comparison are
  case-insensitive, results lower-cased: the firmware treats command
  paths and uuid segments case-insensitively [O capture 2026-10-18,
  upper/lower-case command path test], and real files are lowercase [O].
  Two operations: *every id in a document* (walk all keys, string values
  and nested values at any depth — ids occur as data too, e.g. linked
  lists [D v17 p. 16, links]) and *leading id* of a string (a complete
  recognised shape starting at position 0; used by the integration's
  stale-entry rule, a later package). A string that contains no complete
  recognised shape at position 0 yields no id.
- **SR-4.4 [D-derived + policy]** Command-target gate, the state-kind half. The
  model must let a later layer answer, for any uuid: *command-addressable*
  (a `uuidAction` value), *state-only* (index (b)) or *unknown*. The gate
  that refuses a command must refuse (i) every state-only uuid — control
  commands address `uuidAction`, and every documented command path uses the
  control's uuid, never a state uuid [D v17 p. 16-17 locking commands,
  p. 21 statistic commands; D Communicating v16 throughout], and
  (ii) every credential state uuid (SR-7.2) even if other checks pass —
  credential states are subscribed-to (and hidden) or never emitted, never
  addressed [contract: credential states never leave the library at all].
  A section-level uuid (globalStates, message-center `changed`) is
  subscribable and never a control command target [D, by the same command-
  path citations]. The device-address half — the physical device-address
  strings some command paths accept instead of uuids — belongs to the
  command-builder/transport layer of a later package and is *not* decided
  here.
- **SR-4.5 [O]** Flat `<parent>/<suffix>` keys join the parent's
  sub-control list, deduplicated on the file key against the nested
  `subControls` object (nested first). Orphan flat keys (no parent in the
  section) stay top-level entries instead of vanishing. The all-controls
  index is parents plus sub-controls — a captured real project holds 36
  top-level controls and 84 in total, so ignoring sub-controls under-counts
  by more than half [O capture 2026-10-18 shapes].

## 5. Units and `cfmt` formats

Loxone decorates values with **(C-style) format strings** — the document's
own words [D v17 p. 13, weatherServer "This is a list on what (C-Style)
formats to use"] — written into detail fields (`actualFormat`,
`totalFormat`, `format` of a statistic output, …) [D, per type sections] —
and, beside printf, a **value-placeholder template language** recovered
from Config's own resources: a closed set of angle-bracket placeholders
(`<v>`, `<v.1>`, `<v.2>`, `<v.3>`, `<v.t>`, plus driver-only forms)
documented by the product's resource files [R units/formats notes].
Observed Config built-in literals: `%d°`, `%.1f°`, `%.3fkW`, `%.0fppm`,
`%fA`, `%1.3fV`, `%dK`, `%.3f%%`, `%.3fCm`, `%dms`, `%dus`, `%dpx`
[R binary census]. Observed on a real device: `%.3fkW`, `%.1fkWh`
(formats of meters), `%.1f°`, `%.0f%%`, `%.0fkm/h`, `%.1fl/m²/h`, `%.0fhPa`
(weather formats) [O capture 2026-10-18]. There is **no unit enum** for
control values: no unit-metadata key exists anywhere in the protocol; the
unit is embedded in the (user-editable) format string, and the suffix is a
separate column of Config's format table, not parseable as a closed set
[R units/formats notes, observed absence; scoped by the capture: weather
*field types* do carry an explicit `unit`, SR-3.6].

Consequences the rebuild must keep apart: **unit templates** (the closed
`<v…>` set), **statistics/display formats** (printf), and **weather field
`unit` strings** (explicit). Vectors: `structure-units.json` (parse side),
`cfmt-render.json` (render side).

### 5.1 Format recognition (`cfmt`)

- **SR-5.1 [D + policy, from R]** A *conversion specifier* is `%`, optional flags
  (any of `-`, `+`, space, `0`, `#`), an optional width (digits or `*`), an
  optional precision (`.` digits or `.*`), an optional length modifier
  (one of `h`, `l`, `ll`, `w`, `I`, `I32`, `I64`), and a conversion
  character (one of `c C d i o u s x X e E f g G a A n p S Z`); `%%` is a
  literal percent. This is the C-style grammar the document points at
  [D v17 p. 13]; the flag/width/length-modifier set is the full C-family
  form taken by analogy — a superset of everything observed [R: Config's
  own literals use only `%.Nf`, `%d`, `%s`, `%%` plus `%dms`-style
  suffixed forms] — and harmless, because the parse only classifies,
  never executes. Only the subset Config writes is *observed* [R]; the
  wider match is prescriptive **[policy]** — a superset is safe here
  precisely because classification never executes a format.
- **SR-5.2 [R]** A *value placeholder* is `<v` followed by any run of
  characters other than `<` and `>` and a closing `>`; a precision digit is
  the run `.` digits directly after `v` (as in `<v.2>`). Recognised
  placeholders inside display text are not part of the unit.
- **SR-5.3 [policy, from R]** The **unit text** of a format is: remove all
  value placeholders; remove every occurrence of the first conversion
  specifier's exact text (trimmed); collapse a leftover `%%` to `%`; trim
  outer whitespace.
  A bare `°` (U+00B0) unit is *the Miniserver's temperature unit*: replace
  it with the caller-supplied unit name (default °C) — the caller resolves
  it from `msInfo.tempUnit`, 0 = °C, 1 = °F [D v17 p. 9]. (Config's own
  temperature literals carry no C/F letter at all [R], so a bare `°` is
  the common case, not an edge.) A string containing neither a conversion
  nor a placeholder is not a format and is returned unchanged.
- **SR-5.4 [policy, from D/R]** The **precision** is the first digit run
  after `.` inside a conversion specifier (a `*` width/precision yields
  none), or, for a format whose value part is a placeholder, the digits of
  `<v.N…>`; absent = none.
- **SR-5.5 [policy]** The value **kind**: `integer` for conversion
  characters `d i u x X n`, `float` for `e E f g G a A`, `text` for
  `c s p`, `value` for a bare placeholder with no conversion, `none` for
  neither. A lone `%%` yields kind `none`, unit `%`. Numeric-ness (only
  integer/float/value kinds carry a number) is what a consumer may attach
  a numeric state class to; a text state must never be coerced [policy,
  from D: the state's stream type is set by the event table, R.2a].

### 5.2 Rendering (display side)

Rendering a value with its format is *display behaviour*, shared with the
fake Miniserver and consumer UIs, not wire behaviour: substitute the value
per its conversion (fixed-point at the given precision for `f`, integer
for `d`, text for `s`, decimal dot always — the format string is not
localised even where the locale would render a comma [R]; a conversion
carrying **no precision** behaves as C's printf does — six decimals for
the floating-point conversions `f e E g G a A`, no decimal point for the
integer ones), `%%` to `%`, then append
the unit text exactly as SR-5.3 produced it. Placeholders other than the
value placeholders (`<vn>`, `<vt1>`, namespaced ones…) are template
syntax the structure layer must not expand [R] — leave them verbatim.
Vectors: `cfmt-render.json`; expected strings were computed with C-printf
semantics and spot-checked with two independent tools (see the report).

### 5.3 Temperature unit decision

Whole whitespace-separated **unit tokens** of the resolved unit text
decide, in this order:

1. a token equal to `°F` or `F` → Fahrenheit;
2. a token equal to `°C`, `C` or `℃` → Celsius;
3. anything else — a bare `°` (already resolved by SR-5.3), a format
   without a unit (`%.1f`), an empty or missing format, or a missing
   `msInfo` — → the Miniserver's `msInfo.tempUnit` (Celsius when the whole
   section is absent) [D v17 p. 9].

A label around the unit never flips it: `%.1f°C Fußboden` is Celsius —
"Fußboden" (German: floor, the floor-heating label) is decoration around a
Celsius token; matching the unit as whole tokens is exactly what avoids
reading the label's capital F as Fahrenheit. The premise is [R]: the suffix
is user-typed free text and a substring test on it is unsound (an
imperial-only-by-`tempUnit` project is indistinguishable by unit text,
which is why branch 3 exists); the token list itself is the spec's
prescriptive decision (no allowed document enumerates unit spellings).
Vectors: `structure-units.json` (temperature cases).

### 5.4 Unit-category table

The full category table the rebuild pins. Every cell is a rule; the source
is per row. Categories marked [I] have no allowed non-code source pinning
their unit spellings and carry LC-R.2b-3 (a read-only format census over a
volunteer project settles all [I] cells at once).

| category | unit text(s) | rule | source |
|---|---|---|---|
| temperature | `°`→ resolved via `tempUnit`; `°C`, `°F`, `℃` | SR-5.3/§5.3 | [D p. 9] + [R literals] + [O device formats] |
| statistic frequency | code, not a unit: 0 none, 1 every change, 2/3/4/5/6 average per 1/5/10/30/60 min (2-6 deprecated as of 12.0), 7 reserved, 8 interval 5 min, 9 10 min, 10 30 min, 11 60 min, 12 15 min | SR-5.6 codes as delivered | [D v17 p. 17-18, Statistic] |
| volume | `l`, `m3`, `l/h`, `m3/h` | unit-template grammar | [R documented unit-template set: `<v>l`, `<v.1>l`, `<v.2>m3`, `<v.1>l/h`, `<v.2>m3/h`] |
| power | `W`, `kW` | display formats carry it verbatim | [R `<v>W`, `<v.3>kW` literals] + [O device `%.3fkW`] |
| energy | `Wh`, `kWh` | display formats carry it verbatim | [R `<v>Wh`, `<v.3>kWh`] + [O device `%.1fkWh`]. `MWh` has no source — [I, LC-R.2b-3] |
| percentage | `%` (from `%%`) | SR-5.3 collapse | [R `%.3f%%`] + [O weather `%.0f%%`] |
| illuminance / irradiance | `lx`, `W/m²` | no observed format carries either today | [I, LC-R.2b-3]; the weather field table has irradiance *fields* whose explicit `unit` (SR-3.6) is authoritative there [O capture 2026-10-18] |
| longitude / latitude | `°` | coordinates are numbers [D v17 p. 10]; no format observed | [I, LC-R.2b-3] |
| plain integers | (none) | counts and code states carry no unit: window/door counts [D v17 p. 142-143], device-state codes 0/1/2 [D v17 p. 88] | [D] |
| time | `s`, `min`, `h`, `d` | bases *are* documented (below); the single-letter display suffix is not observed | [I, LC-R.2b-3] for the suffixes |

The documented **time bases** (values, not suffixes): sunrise seconds /
sunset minutes since midnight (SR-3.3, contradictory, LC-A.8-2 /
LC-A.12-7); daytimer entries in minutes since local midnight [D
Communicating v16, daytimer section]; statistics v1 stream timestamps in
seconds since 2009 *local* Miniserver time [D v17 p. 19]; statisticV2
command ranges and results in Unix **UTC** seconds [D v17 p. 21-24]; the
`<v.u>` template formats seconds-since-2009 as a date [R]; observed
Config literals add `%dms` and `%dus` [R]; pause timers in seconds
[D v17, ACControl `pauseTime`].

- **SR-5.6 [D]** Statistic block (v1): frequency code (table above,
  delivered raw) and outputs `{id 0-6, name, format, uuid, visuType}` with
  visuType 0 line chart / 1 digital / 2 bar chart; a control's number of
  outputs is the value-count of its binary statistic stream [D v17
  p. 17-19]. `statisticV2` (`groups[{id, mode, accumulated, activeSince,
  dataPoints[{title, format, output}]}]` [D v17 p. 19-21]) stays raw at
  this layer until the statistics package types it; its formats feed the
  same unit rules (SR-5.1).

### 5.5 Single source

The category table above, the credential rules (SR-7.1) and the restriction
bit map (SR-6.1) are each stated once. R.3 generates or pins them by test so
prose, code and docs cannot drift (WP-R §5.3); this file is the pinned
copy. Any new unit spelling enters the table first, with a source or an
LC id.

## 6. Locks and restrictions

- **SR-6.1 [D]** `restrictions` (available since 11.0) is a bit map on a
  control [D v17 p. 15-16, Controls / Optional fields]: bit 0 = referenced
  only, internal — show the control only inside the system-scheme block,
  not in room lists; bit 1 = read-only, internal — visualise values, never
  send commands; bits 2-3 reserved; bit 4 = bit 0 again for *external*
  connections; bit 5 = bit 1 again, external. The model decodes bits as
  `bits & (1 << index)`, exposes per-bit queries plus per-connection
  helpers "referenced only (either of 0/4)" and "read-only (either of
  1/5)", keeps the raw integer, and treats "which of internal/external
  applies to *this* connection" as the transport layer's decision (it
  knows local-vs-remote; the `local` attribute of the probe reply is its
  evidence [D Communicating v16 p. 8-10]) — the structure layer only
  decodes. Whether the bits appear as documented for a real integration
  user is open: **LC-A.8-1** asks exactly this (the owner's project marks
  nothing, so no non-zero value has ever been observed); no duplicate
  entry.
- **SR-6.2 [D]** Locking, available since 11.3.2.11: "all controls can
  potentially be (un)locked via API" and report their state; **which**
  support API locking is a per-control boolean in its details,
  `jLockable` [D v17 p. 16]. There is no documented per-type lock list and
  the model must not hard-code one — the lock-capable *set* is the set of
  controls whose details carry the flag, computed per project. The one
  type observed carrying it on a real device is Jalousie (details carry
  the flag and a `jLocked` state side by side) [O capture 2026-10-18].
- **SR-6.3 [D + I, F#28]** Lock *state* is not part of the frozen structure —
  it streams through the control's `jLocked` **text state**: JSON
  `{locked: 0|1|2, reason}` with 0 not locked, 1 locked by the
  visualisation, 2 locked by logic; an empty string means not locked
  [D v16/v17 p. 16-17, Locking and Unlocking Controls; reason text
  p. 17]. Decode rule: the three codes name the lock sources; a code
  outside them, a missing/`null`/empty value, text that is not JSON, or
  JSON that is not an object all read as **not locked** — a parse problem
  never blocks a control (policy; the alternative fails open into a
  permanent lock on any format surprise). A reason is kept only when it is
  a string, and a boolean is not a lock code. Accepting a bare number (or JSON number) `0|1|2` as the locked
  code is defensive [I, named in F#28 — that open entry's observation
  step settles whether the state ever carries a bare number; no duplicate
  entry]. A locked control also exposes its `jLocked` state uuid so a
  consumer can subscribe to lock changes [D, the state is part of the
  control's states].
- **SR-6.4 [D + I, F#28]** Writability: a command may be sent iff the
  structure file does not mark the control read-only (bit 1 or 5) and the
  decoded lock state is unlocked. The library-side check runs **before
  sending** and raises the locked error — because no locked control has
  ever been observed live and wire behaviour behind a lock is unproven
  [O, never-observed; F#28 is the open check and names this rule; AGENTS
  rule 7 — a `Code 200` proves nothing]. "Referenced only" does not by
  itself forbid commands [D: only bits 1/5 say "not allowed to send any
  commands"]; consumers use it for placement only.
- **SR-6.5 [D]** Jalousie: the operating-unit flag `isAutomatic` ("if this
  is a Jalousie with Automatic") names the *cover family* — **it is
  explicitly not a lock flag** and must never gate writability; the
  movement lock is the separate `locked` state, the QI output, which
  overrules even the safety position, and it exists only on Automatic
  types; `safetyActive`, `autoAllowed`, `autoActive` are distinct
  operating states, none of them locks; `infoText` explains a lock or
  safety cause [D v17 p. 87-88, Jalousie]. The blind-level lock trio
  "manual / automatic / all" — the categories a cover lock is expected to
  distinguish — has no source in any structure-file section, command
  path, capture, or Config note in the allowed inputs; the rebuild must
  **not** model manual/auto/all as structure data. If cover locks turn out
  to be reachable over this API at all, they arrive as states or commands
  and are named by **LC-R.2b-4** (read-only observation on a project
  configured with cover locks); per-type lock semantics otherwise belong
  to R.2c.

## 7. Credential safety

One data-driven rule, kept in one place, so a later package extends the
data without touching logic (WP-R §5.3).

- **SR-7.1 [O + I, F#21 + LC-R.2b-6]** *Which states carry credentials*: a table
  control-type → set of state names whose **values** are credentials.
  Today one row: `NfcCodeTouch` → `lastcode`, `lasttag`, `events`. The
  NFC reader is confirmed as the credential carrier and its
  `lastcode`/`lasttag` as never publishable (F#21, "confirmed meanwhile"
  half; the contract forbids them leaving the library at all). `events`
  may echo a typed code because an installer can name an action after a
  code — inferred, carried by F#21, which also asks whether `events`
  echoes codes in the clear. State-name matching is case-insensitive
  [policy]. Text-state blocks wired to feed those states are covered by
  the same table row when observed: the document lists no such state
  [D p. 90-92 lists `historyDate`/`codeDate`, which are timestamps, not
  credentials], so today no TextState row exists — the mechanism (add a
  row) is the rule. The whole-document walk (SR-4.2's shape) covers
  sub-controls and nested placements without hard-coding sections; nested
  credential blocks appearing "wherever Loxone files them" is the
  inferred half **[I, LC-R.2b-6]**, settled by the same survey as
  SR-4.2's.
- **SR-7.2 [O + policy]** Only *values* are sensitive: state names and
  uuids may show (a log line may prove the state exists), values are
  replaced by a fixed marker wherever a credential state's value would be
  published, logged, serialised, or used as a command target (SR-4.4).
  The replacement happens once, at the index, not in callers.
- **SR-7.3 [D + policy]** The reader's `history` payload (entry objects
  with user names, code/tag names and types 0-13 [D v17 p. 91-92]) and
  the NFC learn result (tag ids, user uuids [D v17 p. 91]) contain
  personal data too; this structure layer does not fetch either, but the
  extras that do (a later package) must route them through the same
  single hook (SR-7.6). Recorded here so the rebuild does not create a
  second redaction path.
- **SR-7.4 [policy, contract]** Auth replies and secured-details results
  never reach state subscribers; secured details are never serialised or
  cached beyond the session [contract]. Cross-referenced so the structure
  serialiser (SR-1.8) stays lean.
- **SR-7.5 [D + policy]** Personal fields *of the structure file*: the
  serial number, Miniserver name, project name, local and remote URLs,
  hostname, location address, latitude/longitude/altitude, currency, the
  current user's name and uuid, media-server MAC/hosts (raw), and every
  project-chosen name (rooms, categories, controls, operating-mode names)
  are project or personal data. Nothing may put them into fixtures, docs
  or logs [AGENTS rule 2]; synthetic fixtures use invented names, uuids
  and values only.
- **SR-7.6 [contract, CG-3]** The shareable payload is **one hook**: the
  model marks the personal fields (SR-7.5) and the credential values
  (SR-7.1) as redactable, and one function produces a shareable payload
  from any model object. Intended behaviour, pending the contract gate
  (contract-gate item CG-3): default output unchanged until a caller asks
  for the redacted view; the two named consumers are the diagnostics
  export and the recorder. Recorded here as *intended model behaviour* —
  this spec does not pre-empt the gate.

## 8. Structure diff

- **SR-8.1 [D + policy]** Identity is the **file-key uuid**, never the
  name: the diff joins old and new over the all-controls index by key.
  (The document's uniqueness claims [D p. 15 uuidAction, p. 12 room uuid
  "unique identifier"] plus the integration requirement that a renamed
  control is the *same* consumer entity.) A rename is therefore a
  *change*, not a remove+add.
- **SR-8.2 [policy]** A control "changed" when any of: type, name,
  resolved-room uuid (empty when absent), resolved-category uuid, the
  state-name → uuid map, or the `details` payload differ. Those are
  exactly what drives consumer identity, areas and state wiring. Purely
  raw-only drift (an undocumented extra key on the control itself) is not
  a change; byte-level equality is the job of the reload marker
  (SR-8.4).
- **SR-8.3 [policy]** The diff reports: added keys, removed keys, changed
  keys (each sorted), and whether the reload marker moved; "anything at
  all moved" is true when any of the four is non-empty.
- **SR-8.4 [D + contract]** The reload marker is `lastModified`
  [D v17 p. 9; D Communicating v16 p. 25 — compare it with
  `jdev/sps/LoxAPPversion3` before re-downloading]. The structure-changed
  event names the marker as its payload, is emitted when the document
  changed on the Miniserver, and **precedes any state value of a
  newly-appearing control** — the reload is applied before dispatch
  [contract ordering guarantees]. Caching the marker and re-fetching is a
  later layer's job; this layer supplies marker, diff and index.
  Vectors: `structure-diff.json`.

## 9. Typed view the model must expose

Summary of the read surface (all frozen, all serialisable via the lean
view of SR-1.8):

- `last_modified` (string, "" when missing) — marker for the version
  command and the diff [D].
- `ms_info` (SR-3.1) with the generation enum (SR-3.2) and temperature
  unit (§5.3 fallback).
- `global_states`: name → uuid map plus the two sunrise/sunset uuids
  exposed by name, units deliberately unresolved (SR-3.3, LC-A.8-2).
- `rooms` / `categories`: keyed typed objects (SR-3.4), plus the
  section titles from `msInfo` (`roomTitle`, `catTitle` — a project may
  rename "Room" to "Zone") [D p. 10].
- `operating_modes`: int → display text (SR-3.5).
- `controls`: top-level keyed map, exactly what the session contract's
  structure protocol promises [contract]; `all_controls`: parents plus
  sub-controls (SR-4.5).
- each `Control`: SR-4.1, with `state_owner(uuid)` and the command-target
  classification (SR-4.4) available through the index.
- `weather_server` (SR-3.6) and `message_center` (SR-3.7) or their absence.
- the index (SR-4.2), id helpers (SR-4.3), credential rule (SR-7.1),
  restriction decode (SR-6.1) and lock decode (SR-6.3) as pure helpers over
  model values.

No dead fields: every typed field above traces to a row of this spec; a
field that no consumer uses is removed rather than carried (WP-R §5.3).
`defaultRating` on controls (SR-4.1) was the documented-mandatory field
the earlier model omitted — R.3 ships it.

## Improvements (WP-R §5 for this layer)

Written out as intended behaviour, per the §5 mandate; R.3 reports each
done / deferred / rejected.

1. **One redaction hook (WP-R §5.2, CG-3).** The model marks personal
   fields (SR-7.5) and credential values (SR-7.1) and one function produces
   the shareable payload; the default serialisation keeps today's output
   until a caller asks. No second redaction path anywhere (diagnostics,
   recorder, CLI and fixtures all go through it). SR-7.3 exists so the
   history/learn payloads join that hook, not a parallel one.
2. **Single-source tables (WP-R §5.3).** The unit-category table (§5.4
   above), the credential-state rule (SR-7.1) and the restriction bit map
   (SR-6.1) are
   generated or pinned by test from the spec's data, so prose and code
   cannot drift; each table cell carries its source tag or LC id in code
   comments by section id of this file, not by any external citation.
3. **No dead model fields (WP-R §5.3).** The typed view is §9 exactly; the
   documented mandatory `defaultRating` is the one *missing* field R.3
   adds; anything nobody consumes is dropped.
4. **Parse once and share, as a performance behaviour (WP-R §5.5).** One parse
   per structure document, shared read-only by all consumers; the large-
   house baseline (≥ 5,000 states synthetic house) records parse +
   index-build + diff time once and treats a regression on this layer as
   a defect. Consumers never re-walk the document — the index (SR-4.2)
   and the typed view (§9) replace every walk; the diff (SR-8) replaces
   full re-creation.
5. **Vectors replace old tooling (WP-R §5.4).** Every crisp rule here has its
   case in `docs/spec/vectors/structure*.json` / `cfmt*.json`,
   language-neutral so a second implementation (the Go client) consumes
   the same truth; expected values are hand-computed or stdlib/`printf`
   computed, never taken from any earlier project's test output.

## Open items this spec hands on

- LC-A.8-2 / LC-A.12-7 — sunrise/sunset base (SR-3.3: no conversion
  until settled).
- LC-A.8-1 — restriction bits in the wild (SR-6.1).
- F#28 — lock wire behaviour, `jLocked` shape, bare-number tolerance
  (SR-6.3/6.4).
- F#21 — credential-values-are-values half confirmed; `events` echo and
  NFC date formats open (SR-7.1).
- LC-R.2b-1 — firmware version shapes, the 7.0 floor, and the
  firmware-11-15-reports-8 claim (SR-2).
- LC-R.2b-2 — key-spelling survey (SR-1.9).
- LC-R.2b-3 — unit-suffix census pinning the [I] rows of §5.4.
- LC-R.2b-4 — cover-lock ("manual / automatic / all") reachability over
  this API (SR-6.5).
- LC-R.2b-5 — whether any `states` value is ever a list (SR-1.2).
- LC-R.2b-6 — whole-document depth of uuid and credential walks
  (SR-4.2, SR-7.1).
- LC-R.2b-7 — `userRights`: which shape each generation delivers, and
  what the bitmap bits mean (SR-3.1).
