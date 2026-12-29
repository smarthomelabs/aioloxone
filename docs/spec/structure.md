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
"[T]" is test-assertion-backed, pending — the claim's only current
backing is this repository's own test assertion rather than an allowed
source; a [T] rule must not be relaxed before the named open live check
observes it, and it names that existing entry rather than minting a new
one (WP-F.9 S-50 introduced this sense, first written as "[P]"; review
round 1 renamed the token to [T] because the protocol spec's legend
already defines "[P]" as *policy of this library* — the vocabulary fold
is R.6's and records [T] as a new item there).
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
  section shapes the document never draws — `weatherFieldTypes` (printed
  with an "available since Miniserver 8" line) and `weatherTypeTexts`
  carry their names but no shape (SR-3.6) [D v17 p. 13, names; O capture
  2026-10-18] — and the document itself grows fields each
  release (its revision history lists additions up to 17.0, e.g. a new
  category colour-shade "Since V17.0") [D v17 p. 12, cats; p. 155-157,
  Revision History]. A consumer that crashes on an undocumented key breaks
  on the next firmware.
- **SR-1.4 [policy, from O]** Malformed entries are skipped, not fatal: a
  section that is not an object parses as empty; an entry that is not an
  object is dropped; a string-typed field carrying the wrong JSON type
  falls back to its default (`""` for text, `0`/absent for integers where a
  default is stated below). Same premise as SR-1.3 plus the rework rule
  that a bad document must never take a consumer down "[contract]".
  [P] The whole document must decode to a JSON object. Both text and
  pre-decoded mappings have a maximum depth of 1,000, counting the root
  as zero and each child as one level deeper. A non-object, undecodable
  input, excessive depth or parser recursion failure raises
  `LoxoneUnsupportedError` naming the structure file.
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
  representation, on `Structure` and on every `Control`, and `Structure.raw`
  is **never serialised** by anything this layer offers — neither the lean
  view nor the redaction hook emits it (SR-1.8; contract pending gate item
  CG-G10-6, `docs/spec/contract-pending.md`). Type-specific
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
  (SR-7.6, whose CG-3 ruling the owner set on 2026-11-01; the payload
  names are no longer pending). `Structure.raw` is never serialised: the
  lean view excludes it, and so does `redacted_payload` (SR-7.5, SR-7.6;
  contract pending gate item CG-G10-6, `docs/spec/contract-pending.md`).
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
  text is not settled here and rides on no open entry — the credential
  percent-encoding check F#8 asks about *auth request* escaping, not this
  document's bytes, and pointing at it here was a citation slip (WP-G.13
  T-77); no allowed source or open live check observes the structure
  file's code page. The fallback therefore stands on policy alone — a
  prescriptive last resort so decoding itself never raises — and no rule
  below may depend on the answer.
- **SR-1.11 [policy]** A leading BOM is stripped on **every** textual
  input, before parsing: the three bytes `EF BB BF` at the start of a byte
  input (removed before the SR-1.10 decode, WP-F.9 S-46), and the single
  character U+FEFF at the start of a *text* input (removed before the JSON
  parse — a stray codepoint no JSON parser accepts) (WP-G.13 T-43). No
  sender in the allowed sources has been observed writing either; the rule
  costs one comparison, makes a BOM-prefixed file parse like any other
  instead of failing SR-1.4's fatal branch, and is pinned by vector
  `SP-30` (text form; the byte form is the same rule on the other input
  shape).
- **SR-1.12 [policy]** Duplicate JSON keys in the structure text resolve
  **last occurrence wins** (WP-F.9 S-46). Every mainstream parser already
  agrees on this reading (Python's `json`, JavaScript's `JSON.parse`, Go's
  `encoding/json` all keep the last value), so pinning it costs no
  language a divergence; a consumer must never see the shadowed value.
  Vector `SP-32`.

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
  `None` and empty parts. Any other single value: an **integer** renders as
  plain base-10 text (no thousands separators, `-` only for negatives —
  `7` → `"7"`), while a **boolean or any non-integer number renders the
  empty string** [policy: platform-neutral text (WP-F.9 S-49) — a boolean is
  never a firmware version (SR-2.2) and float text is locale- and
  rounding-dependent, so both are treated as *not a version*, not rendered
  per-platform]. Both shapes are claimed for real files — the finished
  string on one generation, the list of parts on another — but the current
  document carries no firmware field at all, so the shape claim is [I,
  LC-R.2b-1]: the survey names which generations send which shape. (Joining
  a *string* part-by-part would interleave dots between characters — the
  rebuild must not do that.)
- **SR-2.2 [I, LC-R.2b-1]** Numeric parts: split a string on `.` or take
  the list parts; every part must be pure ASCII digits, else "not
  checkable" (`None`); the result is the integer tuple, empty input is
  "not checkable". A non-string, non-list input is "not checkable". A
  boolean is not a numeric part; a **non-negative non-boolean integer is
  an accepted part** (the list shape of SR-2.1 carries numbers, and a
  number part needs no text round trip [policy, WP-G.13 T-22]), while a
  negative integer part fails the digits test and makes the whole value
  "not checkable".
- **SR-2.3 [P built on D v16 p. 4, 29]** Minimum-firmware check: compare the
  first three parts of SR-2.2 against the floor `(10, 2, 0)`, zero-padding
  shorter versions; a newer major is supported; "not checkable" counts as
  *supported* — a repair must never fire for a version the code could not
  verify. **The floor is this library's decision, not a Loxone statement.**
  What the document supports: JSON Web Tokens "have been introduced in
  version 10.2" [D Communicating v16 p. 4 banner + p. 29 "Tokens … Updated
  in 10.2"], and JWT acquisition over `getjwt` is the *only* token path
  this library's auth spec specifies (`docs/spec/auth.md` §4.9, cited —
  G.11's section). What it does **not** say: that older firmware cannot
  talk at all. The pre-JWT `gettoken`/`refreshtoken` tokens are documented
  as superseded, **not** as removed — v16 p. 29's token section keeps the
  pre-JWT forms in view — so a device between 7.0 and 10.2 may well speak
  the websocket protocol; the library simply has no specified token path
  for it, and *that* is why the floor sits where JWT acquisition begins.
  Earlier milestones on the same page-sources sit below it and cannot
  raise the floor: transport/command-layer encryption since 7.4.4.14 [D v16
  p. 14], command encryption since 8.1 [D v16 p. 26], token authentication
  since 9.0 with password authentication removed in 9.3 [D v16 p. 4, p. 29].
  **The floor is one named constant: `MINIMUM_SUPPORTED_FIRMWARE =
  (10, 2, 0)`** in the rebuilt layer's firmware module (the
  at-or-above-floor helper takes it as its default). Vectors pin the
  constant itself (`SR23-09`) and run the default-floor cases
  (`10.1.9.0` → false, `10.2.0.0` → true) without passing a floor.
  **Behaviour change to record:** the merged pre-rewrite constant is the
  different value `(7, 0, 0)` carried over from the earlier implementation
  with its own flagged-unverified comment [O, old-code claim]; this spec
  moves the floor to
  10.2, so the `structure` lane's rebuild is a behaviour change it must
  record in `CHANGELOG.md` (one line: the supported-firmware floor moves to
  10.2 because the library specifies JWT acquisition only) — this spec
  file does not ship code and does not touch that constant itself.
  **Missing vs unparsable — two layers, two answers:** a *missing* version
  never reaches this check — the transport requires the `version` field of
  the `cfg/apiKey` reply and fails the bootstrap as
  `probe-reply-unparsable` before any floor decision (transport.md §3.4
  probe table, cited — G.12's file). A version that is *present but
  unparsable* (SR-2.2 "not checkable") counts as *supported* here: this
  layer fails open because it could not verify; the transport has already
  failed closed on what it could not parse. The floor follows the
  WP-F.7 S-18 decision whose default the owner set to 10.2, reaffirmed by
  the G-round owner step; if the owner's final ruling lands elsewhere the
  floor constant and the `SR23-*` vectors change in that one place only.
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
- **SR-2.5 [D + policy]** Two clock bases meet in this layer and must not
  be confused (WP-F.9 S-34 rewrote this rule):
  1. **The Loxone-epoch instant** — Loxone's internal clock base is
     2009-01-01T00:00:00Z (Unix seconds `1230768000`) — documented for the
     binary statistics stream: "seconds since 1.1.2009 in local
     Miniserver-time" [D v17 p. 19, BinaryFormat]. That conversion belongs
     to the statistics package, not here; this layer only keeps the base
     named and single-sourced (the §5.4 time-base list).
  2. **Unix seconds** — the Message Center's `changed` state counts Unix
     seconds, not milliseconds since 2009: the document says "Unixtimestamp
     when the the Systemstate entries have been modified the last time"
     [D v17 p. 14-15; same sentence in v16 p. 14]. The earlier reading here
     ("milliseconds since 2009", tagged [O]) cited F#21 and LC-A.12-9, and
     neither check observes `changed` — the mis-tag is withdrawn, no
     observation of a different base exists, and no live check stands
     behind this rule.
  Conversion rule — the one named helper is **`unix_timestamp(value)`**, a
  *new additive* name of the rebuilt firmware module: a numeric Unix-second
  value becomes an aware UTC datetime; guards return nothing
  (not an error) for booleans, non-numbers, non-finite floats, and values
  outside the **fixed bound** `-62135596800 ≤ x ≤ 253402300799`, i.e.
  `0001-01-01T00:00:00+00:00` through `9999-12-31T23:59:59+00:00`
  [policy: a fixed bound so every language renders the same accept/reject;
  it replaces the earlier "the platform's datetime range" wording, which
  was platform-dependent (WP-F.9 S-49)]. A corrupt stream value therefore
  cannot take a consumer down. Fractional seconds keep their fraction where
  representable. **Name map (WP-G.13 T-41, one place):** the interface
  snapshot's existing `loxone_timestamp` is the *2009-base* helper — it
  converts a Loxone-epoch (seconds-since-2009 family) counter, the base of
  item 1 above, and stays reserved for that; it is **not** this conversion.
  The vector projection key `unix_seconds` names the input unit and maps to
  `unix_timestamp()`, never to `loxone_timestamp`. Additive name, so no
  contract-gate item: the interface check reports additions and only
  removals or changes break (the security controls layer already ships a
  same-named snapshot helper for its credential-event fields — same epoch
  family, module-scoped names; they share no code and both stay).
  **Datetimes are compared as instants** (the whole-document rule for every
  vector file, stated once here): an expectation is an absolute UTC instant;
  a harness parses the rendered text and compares instants, never bytes —
  `+00:00` (the rendering `structure-firmware.json` uses) and `Z` (the
  rendering `timebase.json` uses) are the same instant and both are
  conforming renderings of one result. Vectors:
  `structure-firmware.json` (SR25 cases).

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
  **Field type for the rights — owner choice with the CG default binding
  the interim (WP-G.13 T-4):** (a) CG-G10-12 default — the public field
  is `user_rights: int | tuple[str, ...]` (the delivered value,
  union-typed; the interface snapshot's narrower `tuple[str, ...]` is
  regenerated as part of the CG-G10-12 snapshot ruling — that ruling is
  itself the regeneration decision RUN-R.3 requires), and vectors
  `SP-25`/`SP-29` read that field directly; or (b) the public field
  stays a filtered `tuple[str, ...]` and the preserved integer rides on
  a *private* attribute — under (b) `SP-29` asserts the private view
  and the public projection says `()`. Until the owner rules, build
  (a); the vectors as shipped pin (a).
  The deprecated heating/cooling-period fields are not modelled; the
  document marks them DEPRECATED and names replacement commands
  [D v17 p. 10]. All personal fields (§7).
- **SR-3.2 [D + P]** Generation from `miniserverType`: 0 Miniserver (Gen 1),
  1 Miniserver Go (Gen 1), 2 Miniserver (Gen 2), 3 Miniserver Go (Gen 2),
  4 Miniserver Compact; any other value or type is the unknown generation.
  **The unknown label is the enum value `"Unknown type"`** — the interface
  snapshot keeps `MiniserverType.UNKNOWN = "Unknown type"` per the CG-G10-12
  default (keep the member; *the vectors change*, `SP-05`/`SP-08`/`SP-09`
  expect `"Unknown type"`), and the five documented names are the five
  sibling enum values verbatim (contract pending gate item CG-G10-12,
  `docs/spec/contract-pending.md`). Booleans are not codes [policy].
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
- **SR-3.4 [D + P]** `rooms` keyed by uuid → {uuid, name, image icon,
  default-rating number (`defaultRating`)} [D v17 p. 12]. `cats` keyed by
  uuid → {uuid, name, semantic type (`lights`, `indoortemperature`,
  `shading`, `media`, or free text [O]), colour number, colour shade
  (since 17.0)} [D v17 p. 12]. **Categories carry a rating too** — the
  document states it in the Controls chapter: `defaultRating` there is
  "just like rooms and categories, controls can also be rated" [D v17
  L496], so ratings exist for all three kinds and the category's p. 12
  member list simply omits the key (a documentation gap [P]). The typed
  category object therefore **carries `default_rating` (number | None,
  missing → none)**; the earlier sentence withdrawing it ("no rating
  field") rested on the p. 12 list alone and is withdrawn here — its
  premise is false (WP-G.13 T-4). The interface snapshot already carries
  `Category.default_rating`; keeping it is the CG-G10-12 default
  (contract pending gate item, `docs/spec/contract-pending.md`), so spec
  and interface agree without a change to either.
- **SR-3.5 [O]** `operatingModes` maps integer ids — 0…11 and −1…−6 on the
  captured device — to project-chosen display names. The names are project
  text (the capture's project chose Dutch names): key logic on ids, never
  on the strings [O capture 2026-10-18 shapes; the document describes
  operating modes without enumerating ids [D v17 p. 12]]. Keys that are
  not integers or names that are not strings are skipped; "integer" here
  means **canonical decimal text** — an optional `-` directly followed by
  digits with no leading zero (`0` and `-3` are keys, `01`, `-0`, `+3` and
  `1.0` are not), so one id can never arrive under two spellings
  [policy, WP-G.13 T-79: the key feeds a typed int map].
- **SR-3.6 [D + O]** `weatherServer` (present only with cloud weather)
  types `states` (the `actual`/`forecast` uuids) and `format` (per-quantity
  printf formats) [D v17 p. 12-13]; `weatherFieldTypes` entries carry
  `{id, name, analog, unit?, format?}` and `weatherTypeTexts` the code →
  text table: both section **names** are documented [D v17 p. 13,
  weatherServer section], and the "available since Miniserver 8" line is
  printed under `weatherFieldTypes` only — `weatherTypeTexts` carries no
  since-line (review round 1, WP-F.9 S-45 wording) — while neither entry
  **shape** is, so the shape is
  [O capture 2026-10-18, 22 field entries with explicit units, 29 texts]
  (WP-F.9 S-45 corrected the earlier blanket [O]/"undocumented" wording on
  the names). Weather maps by field
  **id**, and the explicit `unit` on a field outranks its format string for
  display; per-field mapping itself is the controls layer's (R.2c).
  Everything else in the section stays raw.
- **SR-3.7 [D + O]** `messageCenter` (since 10.0) keyed per block → {uuid,
  name, command uuid (`uuidAction`, falling back to the key), states map}.
  The document fixes exactly one member: the block's `changed` state,
  "Unixtimestamp when the the Systemstate entries have been modified the
  last time" — Unix **seconds**, converted by SR-2.5's `unix_seconds()`
  [D v17 p. 14-15]. The other block fields (uuid, name, uuidAction, the
  states map) are the captured device's shape, not documented ones —
  retagged **[O capture 2026-10-18 shapes]** (WP-F.9 S-44: the earlier [D]
  tag on this rule stretched the `changed` citation over fields the page
  does not list). Entry fetching is extras territory (R.6), not the
  structure model.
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
- **SR-3.10 [D + O + P] Section key tables (the fixture author's floor).**
  The wave-0 synthetic house is authored from these tables — the key
  spellings, container shapes and per-entry members below are what a
  section carries (WP-G.13 T-19; a fixture author must not have to invent
  a shape). `SF L` cites the *Structure File* v17 text-export line.
  Undocumented members a real file delivers are marked [O]; unknown keys
  are kept and ignored (SR-1.3), so the tables are what to *write*, not a
  whitelist of what may *appear*.

  **Top-level `lastModified`** — string (SF L214-219); the reload marker
  (SR-1.9, SR-8.4).

  **`msInfo`** — object keyed by field name (SF L221-306):

  | key | JSON type | note | cite |
  |---|---|---|---|
  | `serialNr` | string | personal (SR-7.5) | SF L224 |
  | `msName` | string | personal | SF L226 |
  | `projectName` | string | personal | SF L228 |
  | `localUrl` | string | personal | SF L230 |
  | `remoteUrl` | string | personal | SF L232 |
  | `hostname` | string | only when dhcp; since 13.3; personal | SF L234 |
  | `tempUnit` | integer | 0 = °C, 1 = °F, else °C (SR-3.1) | SF L238 |
  | `currency` | string | symbol text; personal | SF L242 |
  | `squareMeasure` / `squareMeasureligh` | string | real spelling first, documented mis-spelling fallback (SR-1.9) | SF L244 + [O] |
  | `location` | string | address text; personal | SF L246-250 |
  | `latitude`, `longitude`, `altitude` | number | since 12.16.14; personal | SF L255-257 |
  | `catTitle`, `roomTitle` | string | section display titles; project-chosen, personal (SR-7.5, owner ruling 2026-11-26) | SF L275, L278 |
  | `miniserverType` | integer | 0-4 (SR-3.2) | SF L281-286 |
  | `sortByRating` | boolean | rating-sort flag | SF L287-289 |
  | `currentUser` | object | `{name, uuid, isAdmin, changePassword, userRights}` — `userRights` documented as a permission-string list (SF L296-303), delivered as an integer bitmap [O capture; SR-3.1, LC-R.2b-7] | SF L290-303 |
  | `languageCode` | string | undocumented but delivered [O research note] | — |
  | `heatPeriodStart/End`, `coolPeriodStart/End` | — | DEPRECATED, **not modelled** (SR-3.1) | SF L258-274 |

  **`globalStates`** — object: state-name → state-uuid string (SF L309-
  345). Documented members: `sunrise` (SF L313), `sunset` (L316) — bases
  contradictory, never converted (SR-3.3, LC-A.8-2) — `favColorSequences`
  (L318), `favColors` (L321), `notifications` (L323), `miniserverTime`
  (L337), `liveSearch` (L342), `modifications` (L344). Undocumented names
  pass through (SR-1.3); their uuid strings are counted by the index
  (SR-4.2's `globalStates` clause).

  **`rooms`** — object keyed by room uuid (SF L358); entry object:
  `uuid` (L361), `name` (L363), `image` (icon name, L364),
  `defaultRating` (number, L366). Names are personal (SR-7.5).

  **`cats`** — object keyed by category uuid (SF L370); entry object:
  `name` (personal, SR-7.5; SR-3.4's member list [D v17 p. 12]),
  `type` (semantic text `lights`/`indoortemperature`/`shading`/`media` or
  free text [O], L373-378), `color` (number, L380), `colorShade` (number,
  since V17.0, optional, L382-385), `defaultRating` (number — the
  Controls chapter states that rooms and categories are rated: SF L496,
  see SR-3.4).

  **`operatingModes`** — object keyed by decimal-integer text with
  project-chosen display-name strings as values (ids 0…11 and −1…−6 on
  the captured device [O capture — SR-3.5]); keys that are not decimal
  integers, or values that are not strings, are skipped. The document
  names the section without enumerating members (SF L354-356).

  **`weatherServer`** (present only with cloud weather, SF L388-417) —
  object containing:
  - `states` — object `{actual: uuid, forecast: uuid}` (SF L392-404);
  - `format` — object quantity → C-style printf string; documented keys
    `relativeHumidity`, `temperature`, `windSpeed`, `precipitation`,
    `barometricPressure` (SF L405-411);
  - `weatherTypeTexts` — **inside `weatherServer`**, object code → text:
    decimal-integer-string keys, string values (name documented SF L412-
    414; container shape [O capture 2026-10-18, 29 texts; the
    repository's own kit section fixture carries exactly this shape]);
  - `weatherFieldTypes` — **inside `weatherServer`**, an **array** of
    entries `{id, name, analog, unit?, format?}` (name + "available since
    Miniserver 8" line documented SF L415-417 — the line sits under
    `weatherFieldTypes` only, SR-3.6; entry shape and array container
    [O capture 2026-10-18, 22 entries; R units/formats note:
    `weatherServer.weatherFieldTypes[]` with a `unit` and a `format` per
    id]).

  Everything else in the section stays raw (SR-3.6).

  **`messageCenter`** — object keyed per block (SF L470-482); entry shape
  delivered [O capture, SR-3.7]: `uuid`, `name`, `uuidAction` (falls back
  to the key), `states` object whose one documented member is `changed`
  ("Unixtimestamp … modified the last time", SF L481 — Unix seconds,
  SR-2.5).

  **`controls`** — object keyed by file key (SR-4.5): mandatory entry
  fields `name`, `type`, `uuidAction`, `defaultRating`, `isSecured`
  (SF L488-499); optional `room`, `cat`, `states`, `securedDetails`,
  `details`, `statistic`, `restrictions` (SF L501-521) and
  `hasControlNotes` (SF p. 16). Sub-controls nest under `subControls`
  (identity rule SR-4.5; both sub-control id forms shown at SF
  L4218-4220).

  **Minimal synthetic house (the wave-0 floor).** A minimal house the §3/§4
  vectors can run against must carry, at the top level: `lastModified`,
  `msInfo` (with `tempUnit` and `miniserverType`), `globalStates` (with
  `sunrise` and `sunset` uuids), `rooms`, `cats`, and `controls` — and
  inside `controls`, at least: one plain control with `states`, one
  `NfcCodeTouch`-typed control, one control carrying `restrictions`, one
  parent with a **nested** `subControls` object and one flat
  `<parent>/<suffix>` sibling key (SR-4.5's two shapes), every id in the
  35-character device shape (SR-4.3). `operatingModes`, `messageCenter`
  and `weatherServer` join as soon as a §3.5/§3.7/§3.6 or
  `structure-index` vector runs against the same house. Names and uuids
  invented (SR-7.5, AGENTS rule 2).

## 4. Controls, rooms resolution, and the uuid index

The controls section is keyed by file key. Sub-controls appear in two file
shapes: nested under a control's `subControls` object and, on some
generations, as flat sibling keys `<parent>/<suffix>` in the controls
section (captured example suffixes `AI1`, `masterValue`) [O research note +
capture shapes]. Rules:

- **SR-4.1 [D + O]** A control's typed view: file key (`uuid` — for a
  sub-control that is the `<parent>/<suffix>` key), command address
  (`uuidAction`, defaulting to the file key — the document calls
  `uuidAction` the control's unique identifier and lists it as mandatory
  [D v17 p. 15]; the default is defensive for files that violate the
  document. **Ruling (WP-F.9 S-43):** the default is a property of *this
  typed view* — the control's *effective command address* — and is never
  injected into the whole-document uuid index, which counts only literal
  string values (SR-4.2); command-target classification nevertheless reads
  the effective address, so a defaulted control is command-addressable by
  its file key (vectors `SI-08` for the index, `SI-21` for the
  classification), name, type,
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
  missing → none), and
  `visualised`
  (SR-3.9).

  **Adding the rating to the public `Control` is not ordered here.** It is
  a public-API change with no contract-gate ruling (WP-F.9 S-41); the model
  keeps the parsed value internally but the public exposure is a *proposed*
  contract-gate item — text in `docs/rework/reports/WP-F.9.md`, one-line
  pointer here — and is **deferred until the owner rules**. `RUN-R.3.md`
  makes the public interface binding unless a CG ruling changes it, and
  WP-R §5.2 allows only gated, additive changes; `docs/provenance/
  contract-gate.md` carries no rating item today, so R.3 must not add the
  public field on this spec's authority.
- **SR-4.2 [O + I + P, LC-R.2b-6]** Two flat indexes over the whole
  document, built at parse time: (a) *belongs-to-this-server*: the command
  uuid (`uuidAction` string) and every state-uuid string of every block-like
  object at *any depth of any section* — message-center and autopilot blocks
  included ("any section/any depth" is the inferred generalisation of the
  two sections where it was observed: controls and message center — **[I,
  LC-R.2b-6]**). **Block-like, defined (WP-G.13 T-42):** a JSON object is
  *block-like* iff it carries a `uuidAction` member whose value is a string
  or a `states` member whose value is an object; such an object
  contributes its `uuidAction` string (when present) and **every string
  value found anywhere inside its `states` object** — values only, never
  the state *names* (`SI-08`/`SI-09`: names like `state` or `changed`
  never enter the index; SR-1.2's list tolerance
  included). **Section maps (T-42):** the top-level `globalStates` object
  is not block-like (it is a name → uuid map), and its string values are
  **counted in index (a) too** — every one of them, documented names and
  undocumented extras alike: these uuids stream on the event tables, so
  "does this uuid come from this Miniserver" must answer yes (vectors
  `SI-24`, `SI-25`). (b) *state owner*: each string state uuid of each typed
  control (sub-controls included) → (control, state name); when two
  controls bind the same state uuid the owner is the one whose file key
  sorts **first in plain lexicographic order of the key text** — no
  document-order or insertion-order dependence, because JSON key order
  is not observable in every language, so every implementation must
  pick the same owner [policy]. Index (a) answers "does this uuid come
  from this Miniserver" for both command-addressable and streamed
  uuids, and counts **literal string values of the document only**: the
  SR-4.1 file-key default is a property of the typed control, never
  injected into the index, so a control whose `uuidAction` is defaulted
  contributes its literal strings and not its key (WP-F.9 S-43; the
  classification of that defaulted key nevertheless says *command* —
  SR-4.4; vectors `SI-08` and `SI-21`). Vectors: `structure-index.json`.
- **SR-4.3 [D + O + policy]** Loxone object id, printable form. Real
  files deliver 35-character lowercase ids shaped `8-4-4-16` (four hex
  groups, the last 16 digits undivided) — all ids in the captured device
  file have that shape [O capture 2026-10-18]; that is **not** RFC 4122's
  `8-4-4-4-12`. **Two shapes are recognised, and only these:** the
  35-character device shape, and the 42-character **kit shape**
  `8-4-4-4-18` (four dashes, the last group 18 hex digits), **accepted on
  read only** [policy, WP-G.13 T-19: the *kit rule* is that synthetic
  fixture material — the wave-0 house included — carries device-shaped
  35-character ids, `8-4-4-16`; the 42-character shape stays recognised
  when *reading* so corpora already written with it keep loading
  unchanged, and no new fixture author uses it (the repository's live
  structure-kit fixtures already carry the 35-character shape; the one
  corpus file written with 42-character ids is the derived synthetic house
  wave 0 deletes and re-authors)]. The RFC shape
  is deliberately **not** recognised: no allowed source delivers it, and
  a leading match on it would truncate every 42-character kit id to
  a 36-character prefix [policy]. The two recognised shapes are mutually
  exclusive — the device shape needs a hex digit exactly where the
  kit shape carries its fourth dash, so no string can match both and
  no preference rule is needed or given. **Case rule (WP-F.9 S-36, one
  sentence, mirrored by the sibling specs): uuid arguments compare
  case-insensitively; other path arguments (user names, free text) are
  case-sensitive.** Extraction and comparison are therefore
  case-insensitive with lower-cased results, backed by the 2026-10-18
  capture's upper/lower-case command-path test [O capture 2026-10-18]
  and by real files being lowercase [O]. (The pointer this rule used to
  carry — a 2026-09-10 run "recorded at `LC-A.11-2` citing F#27" — is
  withdrawn: `LC-A.11-2` asks an AcControl mode-number question and only
  passes the fact in passing, and no entry `F#27` exists in
  `LIVE-CHECKS.md` (WP-G.13 T-63); the capture stands as the observation.)
  The *other arguments* half of the
  sentence is what `protocol.md` §6.8 and `controls/README.md` already
  state as "path *arguments* are case-sensitive" — read together, uuids
  are the named exception; this file is the single source and the sibling
  specs mirror it (WP-G.11/G.14 carry the mirror — reported to
  WP-F.6/F.7/F.10 and never executed there; nothing is mirrored here).
  Two operations, and they differ in anchoring:
  *every id in a document* — interface `structure_ids(lox_config)` —
  walks **all keys, all string values and nested values at any depth**
  and returns every complete recognised shape found **anywhere in each
  string** (unanchored: a key `<id>/AI1` contributes `<id>`, and an id
  embedded inside free text — ids occur as data, e.g. linked lists [D v17
  p. 16, links] — contributes it too), lower-cased, deduplicated; and
  *leading id of a string* — interface `leading_loxone_id(value)` — a
  complete recognised shape **starting at position 0** only, used by the
  integration's stale-entry rule (a later package). A string with no
  complete recognised shape at position 0 yields no *leading* id even
  when *every-id* extraction finds one inside it. Vectors: `SI-26`/`SI-27`
  (`structure_ids`), `SI-01`…`SI-07` (shapes and leading extraction).
- **SR-4.4 [D-derived + policy]** Command-target gate, the state-kind half. The
  model must let a later layer answer, for any uuid: *command-addressable*
  (the control's **effective command address** — a `uuidAction` value or,
  when defaulted, the file key; SR-4.1's ruling), *state-only* (index (b))
  or *unknown*. The gate
  that refuses a command must refuse (i) every state-only uuid — control
  commands address `uuidAction`, and every documented command path uses the
  control's uuid, never a state uuid [D v17 p. 16-17 locking commands,
  p. 21 statistic commands; D Communicating v16 throughout], and
  (ii) every credential state uuid (SR-7.2) even if other checks pass —
  credential states are subscribed-to (and hidden) or never emitted, never
  addressed [contract: credential states never leave the library at all].
  **Precedence and the unknown class (WP-G.13 T-42) [P]:** classification
  checks the command class **first** — a uuid that is both some control's
  effective command address and some other control's state-uuid string is
  classified *command* (a command may still be sent; the state binding
  stays visible to `state_owner`), and the credential check runs before
  the state class only because it outranks it for refusal. **A uuid
  classified `unknown` is refused as a command target too**: the gate
  accepts a target iff it classifies *command*, and refuses *state*,
  *credential* and *unknown* alike — fail closed, a uuid the document
  never mentions has no business being commanded (the device-address half
  below is the named exception path, decided elsewhere). A section-level
  uuid (globalStates member, message-center `changed`) is
  subscribable and never a control command target [D, by the same command-
  path citations]; it is in no command set and not in index (b) (which
  covers typed *controls* only), so it classifies *unknown* and the gate
  refuses it by the rule above — "never a command target" and "classifies
  unknown" are now the same statement, which is exactly what T-42 asked
  to reconcile. Vectors: `SI-15`…`SI-18`, `SI-21`
  (classification), `SI-28` (dual uuid → command), `SI-25` (a section
  uuid as target → *unknown*). The
  device-address half — the physical device-address
  strings some command paths accept instead of uuids — belongs to the
  command-builder/transport layer of a later package and is *not* decided
  here.
- **SR-4.5 [D + O + policy]** Flat `<parent>/<suffix>` keys join the parent's
  sub-control list, deduplicated on the identity below against the nested
  `subControls` object (nested first). Orphan flat keys (no parent in the
  section) stay top-level entries instead of vanishing. The all-controls
  index is parents plus sub-controls — a captured real project holds 36
  top-level controls and 84 in total, so ignoring sub-controls under-counts
  by more than half [O capture 2026-10-18 shapes].
  **Sub-control identity (WP-G.13 T-18, replacing the WP-F.9 S-46 rule,
  which contradicted every vector that keys `subControls` with full ids).**
  The *Structure File* shows both sub-control id forms side by side —
  bare (`AI1`) and carrying the parent's `uuidAction` as prefix
  (`uuidaction/AI2`) — in one example [D v17 L4218-4220, `setcircuitnames`
  "Json Key must be subcontrol IDs"], so a `subControls` key is read as:
  1. a key **containing `/`** is the identity **verbatim** — no prefix is
     added (a file that carries `<uuid>/<suffix>` keys inside
     `subControls`, as the captured device and every vector here do,
     therefore yields exactly those keys);
  2. a **bare key** (no `/`) is completed to
     **`<parent's effective command address>/<key>`** — the parent's
     `uuidAction`, or the parent's file key when `uuidAction` is missing
     (SR-4.1's default) [D v17 L4219 shows the `uuidaction` prefix + P
     for completing the bare form].
  A bare suffix under two parents (the classic `AI1`) therefore yields two
  *distinct* identities, each listed under its own parent and each its own
  `all_controls` key — no cross-parent collision, and implementations must
  not key `all_controls` on the bare suffix.
  **Same identity under two parents [P]:** files do carry a nested entry
  whose verbatim key names *another* parent (e.g. parent A's
  `subControls` list carries `B/AI1` while B completes its own bare `AI1`
  to the same identity). Both entries are **kept, each under its own
  parent's `sub_controls` list**, with their own payloads; `all_controls`
  resolves that identity to the entry of the **first parent in file
  order** (the order the parents appear in the controls section) —
  prescriptive, so every implementation ships one winner.
  A flat key names its parent by prefix, so a flat key and a nested
  entry with the *same identity* are the SR-4.5 dedup case (nested
  first), never a two-parents entry pair. Vectors: `structure-parse.json`
  (`SP-31` verbatim keys under two parents, `SP-33` bare-key completion,
  `SP-34` same identity under two parents, `SP-35` flat-vs-nested dedup).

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
  optional precision (`.` with an optional digit run, or `.*` — a `.` with
  **no** digits is C's precision zero: `%.f` is a float conversion at
  precision 0 [R: C99 7.21.6.1 by analogy]), an optional length modifier
  (one of `hh`, `h`, `ll`, `l`, `L`, `j`, `z`, `t` — the C99 set (the
  `j`/`z`/`t`/`hh`/`L` members added by WP-G.13 T-79 so a C99-modifier
  format classifies instead of falling through) — plus the Windows
  extensions `w`, `I`, `I32`, `I64`), and a conversion
  character (one of `c C d i o u s x X e E f g G a A n p S Z`); `%%` is a
  literal percent, **never a slot and never a unit anchor** — a scan for
  the first conversion specifier skips `%%` and keeps scanning. This is
  the C-style grammar the document points at
  [D v17 p. 13]; the flag/width/length-modifier set is the full C-family
  form taken by analogy — a superset of everything observed [R: Config's
  own literals use only `%.Nf`, `%d`, `%s`, `%%` plus `%dms`-style
  suffixed forms] — and harmless, because the parse only classifies,
  never executes. Only the subset Config writes is *observed* [R]; the
  wider match is prescriptive **[policy]** — a superset is safe here
  precisely because classification never executes a format.
- **SR-5.2 [R + policy] Template tokens and value placeholders — two
  notions, not one (WP-G.13 T-44).** A *template token* is `<` followed by
  any run of characters other than `<` and `>` and a closing `>` — the
  whole angle-bracket template language. Inside display text a template
  token is never part of the unit and is **never expanded**: rendering
  leaves it verbatim. A *value placeholder* — the closed set of template
  tokens this layer treats as a value slot — is **exactly** `<v>` and
  `<v.N>` (`.` plus a digit run directly after `v`, as in `<v.2>`);
  everything else — `<v.t>`, `<v.u>`, `<v.pr>`, `<vn>`, `<vt1>`,
  `<v1>`…`<v3>`, namespaced tokens — is template syntax the structure
  layer must not expand and must not read as a value [P: the documented
  families carry other things — block name, input text, a 2009-base
  instant (SR-5.4) — so only the two plain-value spellings are slots;
  the earlier open grammar matched `<vn>`/`<vt1>` as values, which is
  what this closure fixes]. Only a value placeholder makes a format
  numeric (SR-5.5), carries precision (SR-5.4) or opens a render slot
  (SR-5.7).
- **SR-5.3 [policy, from R]** The **unit text** of a format is: remove all
  template tokens; remove every occurrence of the first conversion
  specifier's exact text (trimmed); collapse a leftover `%%` to `%`; trim
  outer whitespace.
  **The bare degree sign, defined once here (the only definition in this
  file; §5.3's decision and SR-5.7's renderer cite it):** a `°` (U+00B0)
  is *bare* when it does not sit immediately before a letter — the
  spellings `°C`, `°F` and `°E` carry their own letter and are not bare,
  `℃` is its own character and unrelated. A bare `°` **means the
  Miniserver's temperature unit**: wherever a bare `°` stands in format
  text it resolves to the caller-supplied temperature unit name
  (default °C) — the caller resolves it from `msInfo.tempUnit`,
  0 = °C, 1 = °F [D v17 p. 9]. (Config's own
  temperature literals carry no C/F letter at all [R], so a bare `°` is
  the common case, not an edge.) A string containing neither a conversion
  specifier nor a template token is not a format and is returned
  unchanged.
- **SR-5.4 [policy, from D/R]** The **precision** is the first digit run
  after `.` inside a conversion specifier — an empty digit run (bare `.`,
  as in `%.f`) is precision **0**, matching C; a `*` width/precision
  yields none — or, for a format whose value part is a value placeholder,
  the digits of `<v.N>`; absent = none.
- **SR-5.5 [policy]** The value **kind**: `integer` for conversion
  characters `d i u x X n o Z`, `float` for `e E f g G a A`, `text` for
  `c s p C S`, `value` for a *value placeholder* (SR-5.2's closed set)
  with no conversion, `none` for
  neither — an unlisted template token (`<v.pr>`, `<vn>`…) is not a
  value slot and cannot make a format numeric. WP-F.9 S-47 assigns the four SR-5.1 conversions this list had
  omitted: `o` (octal integer) and `Z` (the `z`/size integer form) join
  `integer`; `C` and `S` (the wide-char/wide-string forms, the direct
  analogues of `c`/`s`) join `text`. None of the four appears in any observed
  Config literal [R: census uses only `%.Nf`, `%d`, `%s`, `%%`, `%dms`-style],
  so the assignment is by C-family analogy, not observation — it exists only
  so SR-5.1's wider grammar has no unclassified conversion. A lone `%%` yields
  kind `none`, unit `%`. Numeric-ness (only
  integer/float/value kinds carry a number) is what a consumer may attach
  a numeric state class to; a text state must never be coerced [policy,
  from D: the state's stream type is set by the event table, R.2a].

### 5.2 Rendering (display side)

Rendering a value with its format is *display behaviour*, shared with the
fake Miniserver and consumer UIs, not wire behaviour. WP-F.9 S-37 rewrote
this rule: the earlier text substituted the value, collapsed `%%` to `%`
and then **appended the SR-5.3 unit text** — but a real Loxone format
carries its unit *inside* the format string (`%.1f°`, `%.0f%%`, `%.3fkW`),
so that rule rendered `21.5°°C` and `12%%`, and it made CR-08 (format `%%`,
unit `%`) come out `%%` against its expected `%`. The rule now renders the
**first value slot only**, keeps the literal text around it, and appends
the caller's unit **only when the format carries none**.

- **SR-5.7 [policy, from R/D]** Rendering a value with a format:
  1. **First value slot.** The slot is the earliest of the first *conversion
     specifier* (SR-5.1) and the first *value placeholder* (SR-5.2). Only
     that slot formats the value; a format with neither (a lone `%%`, plain
     text) has no slot and the value is unused. Every **further** occurrence
     of the first specifier's exact text is replaced by the same formatted
     value, mirroring SR-5.3's remove-every-occurrence unit rule [R: the
     `%a/%a`-style Config shape this mirrors is the observed one; policy for
     the rest].
  2. **Number.** Format the value per SR-5.8 (below) and substitute it at
     the slot. Decimal dot always — the format string is not localised even
     where the locale would render a comma [R]. A text conversion (`c s p
     C S`, SR-5.5) renders the value verbatim; applying a numeric conversion
     to a non-number that is not one of SR-5.8's non-finite values renders
     empty and never raises [policy].
  3. **Literal text.** Keep the text around the slot exactly as written,
     with two substitutions: a leftover `%%` collapses to `%`, and a **bare
     `°`** (U+00B0, SR-5.3's single definition) expands to the caller's
     **`temperature_unit`** input — the §5.3 outcome resolved from
     `msInfo.tempUnit` [D v17 p. 9], a caller input distinct from the
     append text `unit` (WP-G.13 T-44; `cfmt-render.json`'s `given` names
     both: `unit` feeds step 4, `temperature_unit` feeds this step, and a
     case with a bare `°` pins them to different values so a renderer that
     conflates them fails). The snapshot spells the same split at
     `clean_unit(lox_format, temperature_unit=…)`.
     Placeholders other than the value placeholders (`<vn>`, `<vt1>`,
     namespaced ones…) are template syntax the structure layer must not
     expand [R] — leave them verbatim.
  4. **Unit append — only if the format carries none.** *Carries a unit*
     has exactly one test, computed on the format text: remove every
     `<…>` template token — value placeholders and non-slot tokens alike,
     the same removal SR-5.3's unit text performs — and every occurrence
     of the first conversion specifier,
     collapse `%%` to `%`, trim outer whitespace — the remainder is the
     SR-5.3 raw unit text, and the format **carries a unit iff that
     remainder is non-empty**. Non-empty → append nothing (step 3 already
     kept the literal, including the expanded `°`; a bare `°` in the
     remainder is itself non-empty, so a bare-`°` format never reaches the
     append branch — its temperature text came from step 3's
     `temperature_unit`). Empty → append the caller's `unit` text (the
     SR-5.3 output — e.g. a weather field's explicit `unit`, SR-3.6).
     This is what keeps `%.1f°` rendering `21.5°C` once, `%.0f%%` rendering
     `12%`, and a unit-less `%.1f` rendering `21.5°C` by appending. A lone
     `%%` carries its `%` and renders `%` with nothing appended (CR-08).
- **SR-5.8 [policy + R]** Numeric rules (WP-F.9 S-38 — event values are
  float64 [D: the binary event table, protocol spec], yet formats carry
  `%d`, so the boundary cases are the common path, not edges):
  - C-`printf` semantics on the binary double: `%.Nf` rounds half to even
    on the exact binary value — `2.5` at `%.0f` renders `2`, and `0.35`
    (whose double is `0.34999…`) at `%.1f` renders `0.3`.
  - Integer conversions (`d i u x X o n`, SR-5.5) **truncate toward zero**
    (C's implicit integer cast): `7.9` at `%d` renders `7`, `-2.9` renders
    `-2`.
  - **Non-finite** values render the chosen platform-neutral lowercase
    strings `nan`, `inf`, `-inf` for *every* conversion, precision and
    width ignored [policy: C99 printf on the C libraries here spells them
    lowercase — `printf(1)` under `LC_ALL=C` and Python's `%` both print
    `nan`/`inf`/`-inf`; other C libraries (e.g. old MSVC `INF`) do not, and
    rendering never reaches the wire, so the spelling is ours to fix].
  - **Negative zero** renders as C does: a value that rounds to zero keeps
    its sign (`-0.4` at `%.0f` → `-0`, `-0.04` at `%.1f` → `-0.0`), while
    truncation to an integer drops it (`-0.4` at `%d` → `0`).
  - A conversion carrying **no precision** behaves as C's printf does — six
    decimals for the floating-point conversions `f e E g G a A`, no decimal
    point for the integer ones. `<v.N>` formats at N decimals (0 when the
    digit is absent) with the same half-to-even rule [R].
Vectors: `cfmt-render.json`; expected strings were computed with C-printf
semantics and reproduced with two independent tools — `printf(1)` under
`LC_ALL=C` and Python's `%`, plus awk for `%d` of a float because the
`%d` handling of a float argument is tool-dialect-dependent: BSD
`/usr/bin/printf` errors (`7.9: not completely converted`, exit 1) and
bash's builtin errors (`invalid number`), while the zsh builtin truncates
like C and prints `7` — awk matches C and is what the rule follows.
Commands in `docs/rework/reports/WP-F.9.md`.

**Display budgets [P]:** a format longer than 256 characters is treated as
literal text and truncated to that length. Parsing, unit cleaning and
rendering return the same prefix unchanged, including whitespace, tokens,
percent signs and degree signs. No unit is appended. A conversion width
or precision with more than two digits makes that conversion literal.
Rendered output is truncated to 1,024 characters. These limits bound the
consumer-facing display path without changing the wire format [P].

### 5.3 Temperature unit decision

Whole whitespace-separated **unit tokens** of the **raw** unit text —
the SR-5.3 text **before** its bare-`°` replacement — decide, in this
order (WP-F.9 S-48 fixes the order explicitly: detection runs on the raw
text first, the §5.3 outcome *is* what SR-5.3 substitutes into a bare
`°`; resolving the `°` before deciding would feed the decision its own
answer and make every bare-`°` format read as the replacement's default):

1. a token equal to `°F` or `F` → Fahrenheit;
2. a token equal to `°C`, `C` or `℃` → Celsius;
3. anything else — a bare `°` (which is therefore *never* a decision of
   its own: it means "follow the device"), a format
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

The minutes-since-midnight **domain** (0–1440 inclusive), the `1440` →
`24:00` end-of-day rendering and the never-wrap "report out-of-domain"
discipline are fixed by the protocol spec, `protocol.md` §9.4 (WP-F.6) —
cited there, not restated here; this layer converts neither daytimer
entries nor the sunrise/sunset global states (SR-3.3), so it only names
the base and points at the owner of the conversion.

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
  1/5)" and — the definition the `SL-*` vectors' `external` key lacked
  (WP-F.9 S-42) — **"external (either of 4/5)": true iff the bitmap sets
  *any* external-scope bit, i.e. this control is restricted differently
  for connections from outside the local network** [D v17 p. 16, the
  bit-pair wording "just like bit #0, but for external connections" /
  "same as bit #1" with the "(external)" label],
  keeps the raw integer, and treats "which of internal/external
  applies to *this* connection" as the transport layer's decision (it
  knows local-vs-remote; the `local` attribute of the probe reply is its
  evidence [D Communicating v16 p. 8-10]) — the structure layer only
  decodes, and only SR-6.4's writability question takes the side as an
  input. Whether the bits appear as documented for a real integration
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
- **SR-6.4 [D + I, F#28]** Writability takes the **connection side** as an
  input (WP-F.9 S-40): a command may be sent iff, for the side the caller
  is on, the structure file does not mark the control read-only **for that
  side** and the decoded lock state is unlocked. Side scoping is the
  document's own: the read-only bits are labelled "(internal)" and
  "(external)", and bit 5 is "same as bit #1" *for external connections*
  [D v17 p. 15-16, restrictions bitmap] — so the gating bit is **bit 1 on a
  local (internal) connection, bit 5 on an external connection**, never
  "either of 1/5". The earlier rule refused a write whenever *either* bit
  was set, so an external-only read-only flag wrongly blocked a local
  command; that is withdrawn. The named helper is
  **`is_writable(control, lock_state, *, external: bool | None = None)`** —
  the keyword is the side (contract pending gate item CG-G10-12,
  `docs/spec/contract-pending.md`: the snapshot signature takes no side,
  so the keyword is that gate's row). `external=False` asks as a local
  connection (bit 1 gates), `external=True` as an external one (bit 5
  gates), and **`external=None` — the default — means the caller cannot
  tell the side apart**: the helper then refuses when *either* read-only
  bit is set (fail closed on an unknown side; the transport derives the
  side from the probe reply's `local` attribute and knows it whenever
  the reply carries one — transport.md §3.4's probe table, cited —
  G.12's file). **Named divergence (WP-G.13 review round 1):** the
  CG-G10-12 row words the same default as *"`None` means 'ask as an
  internal connection' (today's behaviour)"*, and that wording
  contradicts **both** its own parenthetical — today's merged
  `Restrictions.read_only` is the either-bit, fail-closed reading, so
  "as internal" is not today's behaviour — **and** this rule with
  vectors `SL-31`…`SL-34` (bitmap 32 under an unknown side: writable
  under "as internal", refused here). Under README P-2 the interim
  reading binds, and `SL-31`…`SL-34` pin **fail closed**; the gate row
  needs the owner's correction to *"side unknown: refuse when either
  read-only bit is set"* — recorded as a hand-off in this package's
  report; `contract-pending.md` is not this layer's file to edit.
  The **caller** (the transport, which knows
  local-vs-remote — SR-6.1) passes the side; the structure layer answers the
  pure question `(restrictions, lock, side) → writable`. Whether firmware
  itself enforces the bits *per side* or globally is unobserved — no non-zero
  restriction value and no locked control has ever been seen live
  (**LC-A.8-1**, **F#28**) — so the side split is the documented reading
  carried as **[I]** here, behind the named writability helper, whose live
  question LC-A.8-1 already asks. The library-side check still runs **before
  sending** and raises the locked error [O, never-observed; AGENTS rule 7 —
  a `Code 200` proves nothing]. "Referenced only" does not by
  itself forbid commands [D: only bits 1/5 say "not allowed to send any
  commands"]; consumers use it for placement only.
  Vectors: `structure-locks.json` (`SL-23`…`SL-30` name the side,
  `SL-31`…`SL-34` the side-unknown default `external=None`).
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

- **SR-7.1 [O + T + I, F#21 + LC-R.2b-6]** *Which states carry
  credentials*: a table control-type → set of state names whose **values**
  are credentials. Today one row: `NfcCodeTouch` → `lastcode`, `lasttag`,
  `events`, **`nfcLearnResult`**, **`lastid`**. The
  NFC reader is the credential carrier and its
  `lastcode`/`lasttag` never publishable — but F#21's "confirmed meanwhile"
  half rests on **this repository's own test assertion, not on hardware**,
  so it is tagged **[T]** (pending the F#21 live observation): the rule is
  kept, never relaxed, until hardware confirms it; the contract already
  forbids the values leaving the library regardless. `events`
  may echo a typed code because an installer can name an action after a
  code — inferred, carried by F#21, which also asks whether `events`
  echoes codes in the clear. **`lastid` (WP-F.12, integration review
  E-92)** is the raw tag id the reader streams as a runtime state; none of
  the four runtime names (`lastcode`, `lasttag`, `events`, `lastid`)
  appears in the *Structure File* [D absence], so the evidence for
  `lastid` is another client's reader-state list [X] beside this
  repository's own claim, and `controls/access-security.md` §Credentials
  ([X]) and `controls/README.md` §Credential-bearing fields ([O]) tag it
  differently — the controls lane settles that tag; the **row** does not
  wait for it, because a name in this table costs nothing and a missing
  name leaks a tag id into every diagnostic [P]. It is a plain text value,
  so SR-7.2's whole-value marker applies to it — no structural rule.
  **`nfcLearnResult` (WP-F.9 S-39)** is a
  *state* on the reader, documented as a "json array with nfc objects",
  each with `name`, `id` (**"Tag Id, always given"** — the NFC tag id, i.e.
  the credential itself), `userUuid` and `deviceUuid` [D v17 p. 91]. It is
  therefore a credential state, not a not-fetched payload (SR-7.3
  corrected). Its value is a JSON array, so its redaction is **structural**
  (SR-7.2): for each element, replace `id` with the marker, and replace
  `name` too (a user-chosen tag name is personal data under SR-7.5; a `0`
  carrying none is left as-is). `userUuid`/`deviceUuid` stay, because uuids
  may show (SR-7.2), but only as a complete recognised id (SR-4.3) or the
  documented `0`; anything else in those two slots gets the marker, and a
  member the document does not name is dropped with its key, because both are
  device text [policy]. The documented error sentinels (`00 00 00 00 00 00
  00 00 E8`/`EE`/`EF`/all-zeros) stay so a failed-learn diagnostic keeps
  its meaning [D v17 p. 91]. A value that does not parse as a JSON array of
  objects is replaced **whole** (fail-safe). State-name matching is
  case-insensitive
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
  A credential value that is structured JSON — today only `nfcLearnResult`,
  SR-7.1 — is redacted **element-wise** per its row instead of marked whole,
  and is redacted the same whether it arrives as JSON *text* or as an
  already-parsed array; text that claims to be the learn result but does not
  parse is replaced whole. The replacement happens once, at the index, not
  in callers (vectors `SI-22` parsed form, `SI-29` text form, `SI-23`
  unparsable, `SI-30` a plain-text row). The marker is the fixed text `[redacted]` — the current
  module constant `REDACTION` — and it is the marker CG-G10-5's default
  wording carries: credential values are delivered **only** redacted with
  it, including on `TextStateEvent` payloads, never raw (contract pending
  gate item CG-G10-5, `docs/spec/contract-pending.md`; this file states
  the behaviour, the gate owns the contract sentence).
- **SR-7.3 [D + policy]** The reader's `history` payload (entry objects
  with user names, code/tag names and types 0-13 [D v17 p. 91-92])
  contains personal data too; this structure layer does not fetch it, but
  the extras that do (a later package) must route it through the same
  single hook (SR-7.6). WP-F.9 S-39 corrected the earlier wording, which
  had put the **NFC learn result** in this not-fetched group as well: the
  document lists `nfcLearnResult` as a *state* of the reader [D v17 p. 91],
  so this layer does see it on the event stream, and it lives in the SR-7.1
  table, not here. Recorded here so the rebuild does not create a second
  redaction path for the payloads that *are* fetch-only.
- **SR-7.4 [policy, contract]** Auth replies and secured-details results
  never reach state subscribers; secured details are never serialised or
  cached beyond the session [contract]. Cross-referenced so the structure
  serialiser (SR-1.8) stays lean. The same guarantee enumerates the NFC
  credential states as `lastcode`, `lasttag`, `events` and is **two names
  short** of SR-7.1's row: `nfcLearnResult` and `lastid` belong in it, and
  **gate item CG-G10-5** — the five-name wording that replaces CG-F12-8 —
  is that additive sentence (contract pending gate item CG-G10-5,
  `docs/spec/contract-pending.md`). Until it lands, this row is the
  source and the contract sentence is its summary — an implementation
  reading only the contract sentence would ship the leak, which is
  precisely the defect the integration review found [P].
- **SR-7.5 [D + policy]** Personal fields *of the structure file*: the
  serial number, Miniserver name, project name, local and remote URLs,
  hostname, location address, latitude/longitude/altitude, currency, the
  current user's name and uuid, media-server MAC/hosts (raw), and every
  project-chosen name (rooms, categories, controls, operating-mode names,
  the message-center display names, the statistic-output display names,
  and the `catTitle`/`roomTitle` section display titles — owner rulings
  2026-11-26 and 2026-12-05) are project or personal data.
  The user name of an NFC access-history entry is personal the same way
  although it is read outside the file (owner ruling 2026-12-06). Nothing
  may put them into fixtures, docs or logs [AGENTS rule 2]; synthetic
  fixtures use invented names, uuids and values only. This list *is* the
  mark list — one set, pinned for the structure-model view by vector
  `SI-31` (`structure-index.json`).
- **SR-7.6 [contract, CG-3 ruled]** The shareable payload is **one
  hook**, and the owner's CG-3 ruling of 2026-11-01 fixes the names, so
  this is no longer "pending": module **`aioloxone.redaction`**, the
  marked-field set **`PERSONAL_FIELDS`** — one set, equal to SR-7.5's
  list (T-45: exactly one such set exists library-wide) —, the payload function
  **`redacted_payload(obj)`**, and the serialiser keyword
  **`to_jsonable(obj, *, redact=…)`**, whose default is **off** — general
  callers keep today's output until they ask for the redacted view. This
  layer's part is what the model *marks* (SR-7.5 personal fields, SR-7.1
  credential values); turning a mark into a payload is
  `aioloxone.redaction`'s, and the no-second-path rule is Improvement 1.
  `redacted_payload`'s output keeps `to_jsonable`'s shapes and field names
  (a redacted payload is the same document with markers in it, so a
  schema-validating consumer sees one shape red or not) [P]. **Always-on
  consumers** (the ruling's one change to the proposal): the library's
  recorder and the integration's diagnostics export call the hook with
  redaction **on** and cannot reach the unredacted path at all — each
  carries a test that fails when a personal field survives [contract,
  CG-3]. *Contract text:* `docs/contract.md` §Serialisation still names
  only `to_jsonable(obj)`; the keyword, the module, `PERSONAL_FIELDS`,
  `redacted_payload` and the two always-redact consumers are additive
  wording — **gate item CG-G10-6**, which carries CG-F12-9's wording plus
  the one-set rule (contract pending gate item CG-G10-6,
  `docs/spec/contract-pending.md`). This file states the behaviour; the
  gate owns the sentence.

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
  all moved" is true when any of the four is non-empty. The four public
  member names are **`added`**, **`removed`**, **`changed`** and
  **`last_modified_changed`** — the marker member is named for the
  *file-key* it compares (`lastModified`, SR-8.4), not for the event, so a
  consumer cannot confuse it with the `StructureChanged` payload [P,
  integration review E-92].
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
**private** field that no consumer uses is removed rather than carried
(WP-R §5.3). Removals and additions of *public* `Control`/`Structure` fields
are contract-gate matters, not this spec's to order (WP-F.9 S-41): only the
private view is trimmed freely, and any public removal needs a CG ruling.
`defaultRating` on controls (SR-4.1) is the documented-mandatory field the
earlier model omitted; its parsed value is kept internally, but exposing it
on the public `Control` is the *proposed* contract-gate item of SR-4.1 and
stays **deferred until the owner rules** — R.3 does not ship the public
field on this spec's authority alone.

**Additive names this spec pins** (WP-G.13 T-41/T-42/T-44): each is a
*new* public name, so the interface check — which reports removals and
changes only — passes without a gate item, and no existing name is
renamed or removed.

| Name | Module | Rule | Kind |
|---|---|---|---|
| `unix_timestamp(value)` | `structure/firmware` | SR-2.5 — the Unix-seconds conversion; the existing `loxone_timestamp` keeps its 2009-base job | new function |
| `render_value(value, lox_format, *, unit="", temperature_unit="°C")` | `structure/units` | SR-5.7 — display-side rendering of the first value slot; `unit` feeds the step-4 append, `temperature_unit` feeds the step-3 bare-`°` expansion (the snapshot's `clean_unit` already takes a `temperature_unit` keyword — same split) | new function |
| `command_target(uuid)` | `structure/index` | SR-4.4 — the closed-set classification as a query: `command`, `state`, `credential`, `unknown` | new method |

`is_writable` gains SR-6.4's side keyword and is therefore NOT a free
addition: it changes a snapshot signature, which is contract pending gate
item CG-G10-12 (`docs/spec/contract-pending.md`).

## Improvements (WP-R §5 for this layer)

Written out as intended behaviour, per the §5 mandate; R.3 reports each
done / deferred / rejected.

1. **One redaction hook (WP-R §5.2, CG-3).** The model marks personal
   fields (SR-7.5) and credential values (SR-7.1) and one function
   (`aioloxone.redaction`, names: SR-7.6) produces the shareable payload;
   the default serialisation keeps today's output
   until a caller asks. No second redaction path anywhere (diagnostics,
   recorder, CLI and fixtures all go through it). SR-7.3 exists so the
   fetched history payload joins that hook, not a parallel one; the
   streamed learn result joins through SR-7.1/SR-7.2 (WP-F.9 S-39).
2. **Single-source tables (WP-R §5.3).** The unit-category table (§5.4
   above), the credential-state rule (SR-7.1) and the restriction bit map
   (SR-6.1) are
   generated or pinned by test from the spec's data, so prose and code
   cannot drift; each table cell carries its source tag or LC id in code
   comments by section id of this file, not by any external citation.
3. **No dead model fields (WP-R §5.3).** The typed view is §9 exactly;
   private fields nobody consumes are dropped, and the documented mandatory
   `defaultRating` is kept parsed internally — its *public* addition is the
   proposed contract-gate item of SR-4.1, deferred until the owner rules
   (WP-F.9 S-41), not a field R.3 adds on this list's authority. No public
   field is dropped without a CG ruling.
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
  until settled; minutes-domain rendering per base owned by
  `protocol.md` §9.4).
- LC-A.8-1 — restriction bits in the wild, and the per-side enforcement
  of the read-only pair behind SR-6.4's side split (SR-6.1/SR-6.4).
- F#28 — lock wire behaviour, `jLocked` shape, bare-number tolerance
  (SR-6.3/6.4).
- F#21 — credential-values-are-values half is [T] pending this check
  (SR-7.1); `events` echo and NFC date formats open.
- LC-F.9-1 — `nfcLearnResult` streamed shape and the element-wise
  credential redaction of its array (SR-7.1/SR-7.2).
- LC-R.2b-1 — firmware version shapes and the firmware-11-15-reports-8
  claim (SR-2.1/2.2/2.4). The **floor** half this entry also carried is
  now settled by documentation at 10.2 [D Communicating v16 p. 4, 14, 26,
  29] (SR-2.3, WP-F.9 S-35) — the entry's floor question needs no
  volunteer; F.11's rewrite may fold that in.
- LC-R.2b-2 — key-spelling survey (SR-1.9).
- LC-R.2b-3 — unit-suffix census pinning the [I] rows of §5.4.
- LC-R.2b-4 — cover-lock ("manual / automatic / all") reachability over
  this API (SR-6.5).
- LC-R.2b-5 — whether any `states` value is ever a list (SR-1.2).
- LC-R.2b-6 — whole-document depth of uuid and credential walks
  (SR-4.2, SR-7.1).
- LC-R.2b-7 — `userRights`: which shape each generation delivers, and
  what the bitmap bits mean (SR-3.1).
