# WP-G.13 report — structure identity, fixture shapes, the firmware floor

| | |
|---|---|
| Branch | `wp/G.13-structure-identity-and-floor` (20 commits on `main` `dce0cd0`: 17 first round, rebased onto `dce0cd0` after the WP-G.10 merge; 3 review-round-1 deltas for `REVIEW-G.13.md` findings 1–7) |
| Edited | `docs/spec/structure.md`; vectors `structure-{parse,firmware,index,locks,units,diff}.json`, `cfmt-render.json`; dated notes under `LIVE-CHECKS.md` LC-A.8-1 and LC-R.2b-1; this report |
| Not touched | `protocol.md`, `auth.md` (cited as G.11 shipped them at `ffde9cf`), `controls/*`, `docs/contract.md`, `docs/provenance/**`, `src/**` |

## Pre-decisions this package built on (listed up front)

1. **CG-G10-5 / CG-G10-6 / CG-G10-12 defaults are binding** (G.10 prompt):
   five credential names delivered only element-wise redacted with marker
   `[redacted]`, never raw (CG-G10-5); one `PERSONAL_FIELDS` set equal to
   SR-7.5 with `Structure.raw` never serialised and two always-on consumers
   (CG-G10-6); interface conflicts resolved "deprecate, don't remove, in
   v1" (CG-G10-12). After the rebase these are no longer prompts-only:
   `main` carries `docs/spec/contract-pending.md` with exactly these ids
   and defaults (CG-G10-6's row reads "SR-7.5 is the set"), and this
   package's pointer lines ("contract pending gate item CG-G10-\<n\>",
   `docs/spec/contract-pending.md`) name the merged file.
2. **Floor ruling:** `MINIMUM_SUPPORTED_FIRMWARE = (10, 2, 0)` — see the
   floor section.
3. **File-order tie-break:** when one derived identity appears under two
   parents, `all_controls` resolves to the **first parent in file order**
   (a sort-based pick resolves differently and the SP-34 vector ids are
   laid out to prove it).
4. **Two render inputs (T-44 ruling, following the package prompt):** the
   renderer takes `unit` (step-4 append text) **and** `temperature_unit`
   (step-3 bare-`°` expansion) as separate inputs; the old single
   double-duty `unit` in `cfmt-render.json`'s note is retired. The
   snapshot already spells the same split at `clean_unit(lox_format,
   temperature_unit=…)`.
5. **Side-unknown fail-closed (SR-6.4):** `external=None` refuses when
   *either* read-only bit is set (the package prompt's mandated
   ruling). This is a **divergence from the merged CG-G10-12 row
   wording**, which calls `None` "ask as an internal connection (today's
   behaviour)" — a wording that contradicts its own parenthetical (the
   merged `Restrictions.read_only` is either-bit fail-closed) and
   vectors `SL-33`; named in SR-6.4, handed off below for the gate
   owner's correction. (Added as the fifth pre-decision in review
   round 1 — the review rightly noted a prescriptive ruling must not
   ship unlisted.)

**Convention deviation for owner acceptance (review suggestion 3):**
this package amended the **LC-R.2b-1 heading** ("the 7.0 floor claim
(superseded — see the 2026-11-04 note)") where the package permission
literally covered "dated notes under" the entry, and other lanes this
round left bodies *and* titles untouched. The reviewer accepted it
(dated, attributed, id and body preserved, T-22 itself says "amend",
every cross-reference uses the id not the title, `git merge-tree` clean
against both live-check lanes). Owner choice: **accept as-is, or trim
the heading back** — the dated note below carries the supersession on
its own. Not edited further pending that ruling.

## Finding dispositions

| Finding | Disposition |
|---|---|
| **T-18** (blocking) | **Fixed.** SR-4.5 rewritten: a `subControls` key containing `/` is the identity verbatim; a bare key completes to `<parent's effective command address>/<key>` — the parent's `uuidAction`, its file key when missing [D *Structure File* v17 L4218-4220 shows bare `AI1` beside `uuidaction/AI2`; + P]. One identity under two parents: both kept per parent, `all_controls` first-parent-in-file-order; flat-vs-nested same identity: dedup, nested wins. SP-31's source restated (verbatim keys), SP-33/34/35 added (the old two-parents case was vacuous because both its keys were nested under distinct full prefixes — the new case pins *one identity* under two parents). SP-18's old "joins parent" naming is superseded by the SR-4.5 rule; the vector itself keys the full prefix and still passes. |
| **T-19** (blocking) | **Fixed.** SR-3.10 adds the section key tables — `lastModified`, `msInfo`, `globalStates`, `rooms`, `cats`, `operatingModes`, `weatherServer` (incl. `weatherFieldTypes`/`weatherTypeTexts` container shapes and placement), `messageCenter`, `controls` — each row cited to a *Structure File* v17 text-export line, marked "what to write, not a whitelist" (SR-1.3 keeps unknown keys). SR-4.3 gains the kit rule: fixtures use the 35-character `8-4-4-16` device shape; the 42-character shape stays recognised on read only. The minimal-house sentence names the sections wave 0 must carry (§3.10 "Minimal synthetic house"). |
| **T-4** (structure rows) | **Fixed per CG-G10-12 defaults.** (a) SR-6.4 names `is_writable(control, lock_state, *, external: bool \| None = None)`; the keyword changes a snapshot signature, so it carries gate item **CG-G10-12** instead of pretending to match it. (b) SR-3.4 keeps `Category.default_rating` — the snapshot has it and SF v17 L495-496 says controls/rooms/categories can all be rated; the "no rating field" sentence is withdrawn; keeping it is the CG-G10-12 deprecate-don't-remove default. (c) SP-25/SP-29 read `user_rights` per CG-G10-12 interim (a): `int \| tuple[str, …]`, delivered int preserved whole; option (b) (private int, public filtered tuple) is written as the owner choice with the CG default binding the interim build. (d) SP-05/08/09 expect the snapshot enum text `"Unknown type"` (was `"Unknown"`). (e) Every vector file note now carries a projection table (vector key → interface field/enum/helper). |
| **T-22** (structure half) | **Fixed.** Floor pinned `SR23-09` (`{"minimum_constant": true}` → `[10, 2, 0]`); default-floor cases `SR23-10` (`10.1.9.0` → false), `SR23-11` (`10.2.0.0` → true), `SR23-12` (`10.1.0.beta` unparsable → true). `SR23-05` replaced (`[10, 3, 0]` → true did not discriminate; `[10, 1, 9]` → false does). "Documented" overclaim withdrawn: the floor is tagged **[P built on D** *Communicating with the Miniserver* v16 p. 4, 29**]** — JWTs arrive at 10.2 and `auth.md` §4.9 specifies only the JWT path; pre-JWT tokens are documented as deprecated, not absent. Missing vs unparsable split: a *missing* version never reaches this layer (transport fails as `probe-reply-unparsable`, transport.md §3.4 probe table, cited — G.12's file); present-but-unparsable fails open (supported), also at the default floor (SR23-12). SR-2.2 extended + vectored: non-negative non-bool ints are accepted list parts (`SR22-10`), a negative int part makes the value not checkable (`SR22-11`). |
| **T-11** | **Fixed.** SR-7.4 now says the contract sentence is **two** names short (`nfcLearnResult`, `lastid`) and cites **CG-G10-5** as the five-name replacement of CG-F12-8. |
| **T-45** (structure half) | **Fixed.** SR-7.2 names the marker text `[redacted]` (the `REDACTION` constant) and carries CG-G10-5's delivery ruling — credential values delivered only redacted with it, `TextStateEvent` payloads included, never raw. SR-7.5 is declared *the* mark list ("this list *is* the mark list — one set"), pinned for the structure-model view by **SI-31**, with SR-7.6 stating the one-set rule under **CG-G10-6** (which carries CG-F12-9's wording plus T-45). `Structure.raw` never serialised is stated in SR-1.8 and SR-7.6. |
| **T-41** | **Fixed.** §9's additive-names table pins `unix_timestamp(value)` (structure/firmware; `loxone_timestamp` stays the 2009-base helper — the security controls layer's same-named snapshot helper is module-scoped, shares no code, and is called out), `render_value(value, lox_format, *, unit="", temperature_unit="°C")` (structure/units), and `command_target(uuid)` → `command`/`state`/`credential`/`unknown` (structure/index). The firmware note states once that instants, never text, are compared (`+00:00` and `Z` renderings are the same instant). `structure_ids` is vectored: `SI-26` (unanchored: keys, embedded-in-text ids) and `SI-27` (the anchoring contrast). |
| **T-42** | **Fixed.** SR-4.2 defines *block-like* (carries a string `uuidAction` or an object `states`); `globalStates` is not block-like yet its string uuids count in index (a) — `SI-24`. SR-4.4 closes: a section-level uuid classifies `unknown` and the gate refuses `unknown` alongside `state`/`credential` — `SI-25`; a dual-role uuid (command address of one control, state uuid of another) classifies **command** — `SI-28`; the credential check outranks the state class, the command class outranks everything for sendability. |
| **T-43** | **Fixed.** SR-1.11 strips a leading BOM on *every* textual input: the `EF BB BF` bytes at the start of a byte input (before the SR-1.10 decode) and the U+FEFF character at the start of a text input (before the JSON parse); pinned by `SP-30` (text form). No allowed source is observed sending either — stated. |
| **T-44** | **Fixed.** Value placeholders are a **closed set**: `<v>` and `<v.N>` only; every other `<…>` is a template token — stripped from the unit text, rendered verbatim, never a slot (`SR52-10` flipped value→none, `SR52-23` driver token `<v.u>`, `SR52-24` digit suffix `<v1>`). Bare `°` is defined once (U+00B0, SR-5.3's single definition) and expands from `temperature_unit`; step 4's append uses `unit` and never runs for a bare-`°` format (the `°` is itself the non-empty remainder). `%.f` is precision 0 (`SR54-21`, `CR-29`); the specifier scan skips `%%` and keeps scanning (`CR-30`: `%%d` has no slot, renders `%d`); non-finite render bare `nan`/`inf`/`-inf` with width ignored (`CR-31`); C99 length modifiers `hh h ll l L j z t` are grammar (`SR51-22`). Vectors `CR-32` (`%.1f° Fußboden` with a decoy `unit`) and `CR-30` are exactly the prompt's named cases; CR-15/16/32 givens now carry both inputs with `unit: "kWh"` as the decoy a conflating renderer leaks. |
| **T-63** | **Fixed.** The F#27/LC-A.11-2 pointers are gone from SR-4.3 (no entry `F#27` exists; LC-A.11-2 is an AcControl question); LC-A.8-1 is the cited case and the capture stands as the observation. SR-4.3's own pointer fixed; sibling mirrors left to G.11/G.14 as reported, nothing mirrored here. |
| **T-77** | **Fixed.** SR-1.8/SR-7.6 read *CG-3 as ruled* (owner ruling 2026-11-01, names fixed, default off, two always-on consumers). SR-1.10's wrong F#8 pointer corrected (spelling survey → LC-R.2b-2; the latin-1 half cites its capture-based rule). The "[O F#21 confirmed half]" residue in `SI-12` is retagged **[T]** (this repository's own test assertion, not hardware) with the rule kept and never relaxed until hardware confirms. Page cites `p. 9`→`p. 10` fixed where the msInfo/cCurrentUser tables live. |
| **T-78** | **Fixed.** `SI-29` pins the `nfcLearnResult` **JSON-text** form redacted element-wise (against `SI-22`'s parsed array; `SI-23` unparsable→whole). `SI-30` pins `lastid` redacted whole with a non-credential name beside it passing through. Sentinel matching is specified in SR-7.2: the documented error sentinels (`00 00 00 00 00 00 00 00 E8`/`EE`/`EF`/all-zeros) stay visible [D v17 p. 91] so a failed-learn diagnostic keeps meaning; anything else that is not a parseable array of objects is replaced whole. |
| **T-79** | **Fixed — every listed crisp rule is vectored.** wrong-typed fields + `tempUnit:true` → `SP-37`; `""` vs `None` (null marker) → `SP-38`; latin-1 fallback → `SP-40` (new `{"bytes": "<base-16>"}` given form); `"01"` operating-mode keys → `SP-36` (canonical decimal: `0`, `-3` keys; `01`, `-0`, `+3`, `1.0` not); uuidAction fallback → `SP-39`; non-finite with width → `CR-31`; `%.f` → `SR54-21` + `CR-29`; C99 modifiers → `SR51-22`; `10.1.0.beta` → `SR23-12`; `has_changes` → asserted in **all 13** diff expects (true and false cases); SR-8.2 columns → `SD-06` (room) + new `SD-13` (resolved-`cat` move; renamed from `category` in review round 1 — finding 1). |

## Review round 1 (REVIEW-G.13.md, review commit `f0dea02`)

| Review finding | Disposition (delta commits on top of `8c05cbc`) |
|---|---|
| **1 [PROBLEM]** SD-13 feeds `category`, spec key is `cat` | **Fixed** (`baa5352`): id, keys and wording renamed to `cat`; expect re-derived from the section-8 prose with `cat` — matches; non-vacuity preserved (an implementation ignoring the `cat` column still fails). The first-round battery's blindness is owned above. |
| **2 [PROBLEM]** SR-6.4 `None` vs CG-G10-12 row wording, unflagged | **Fixed** (`eba3e61`): SR-6.4 carries the named-divergence sentence (the row's "ask as an internal connection" contradicts its own "(today's behaviour)" parenthetical and `SL-31…34`, which split on bitmap 32; P-2 binds, vectors pin fail closed); pre-decision 5 and the Hand-offs line added; `contract-pending.md` untouched. |
| **3 [suggestion]** LC-R.2b-1 heading edit | **Recorded** for the owner's accept-or-trim ruling (conventions note under pre-decisions); no further edit pending the ruling. |
| **4 [suggestion]** SR23-01 bare-`[D]` floor tag | **Fixed** (`eba3e61`): retagged `[P built on D Communicating v16 p.4, 29]`. |
| **5 [nit]** step-4 "value placeholder" vs SR-5.3 "template tokens" | **Fixed** (`eba3e61`): step 4 removes every `<…>` template token, value placeholders and non-slot tokens alike — same removal as SR-5.3. |
| **6 [nit]** SR-4.2 "every string" literally key-inclusive | **Fixed** (`eba3e61`): "every string **value** … values only, never the state names", citing `SI-08`/`SI-09`. |
| **7 [nit]** report header "15 commits" | **Fixed** (this commit): header now states the round-1 total. |

## The floor ruling, as written

`MINIMUM_SUPPORTED_FIRMWARE = (10, 2, 0)`, pinned spec-side by
`SR23-09`. Basis tag: **[P built on D** *Communicating with the
Miniserver* v16 p. 4, 29**]** — JWTs were introduced with firmware 10.2
and `auth.md` §4.9 (as G.11 renumbered it) specifies only the JWT
acquisition path, so 10.2 is where this library's only specified token
path begins; the older pre-JWT `gettoken`/`refreshtoken` forms are
documented as deprecated, not absent, so a device between 7.0 and 10.2
may well answer — the floor is this library's decision, not a claim about
the first firmware that served the websocket protocol (which no allowed
source documents).

The merged pre-rewrite constant is the different value `(7, 0, 0)` [O,
old-code claim with its own flagged-unverified comment]. This spec does
not touch code; the `structure` lane's flip is the follow-up and carries
the exact CHANGELOG line recorded in SR-2.3:

> supported-firmware floor moves to 10.2 because the library specifies
> JWT acquisition only

## Fixture-readiness key list, ticked against §3.10

The minimal synthetic house (SR-3.10's own floor statement) and every
key it must carry, each ticked against the §3.10 table row that defines
it:

| house key | §3.10 row |
|---|---|
| `lastModified` (string) | Top-level `lastModified` (SF L214-219) ✓ |
| `msInfo.tempUnit` (int 0/1) | `msInfo` table, `tempUnit` row (SF L238) ✓ |
| `msInfo.miniserverType` (int 0-4) | `msInfo` table, `miniserverType` row (SF L281-286) ✓ |
| `globalStates.sunrise` / `.sunset` (uuid strings) | `globalStates` table ✓ |
| `rooms` — one room `{uuid, name}` | `rooms` table (keyed by uuid, SF L358; `uuid` L361, `name` L363) ✓ |
| `cats` — one category `{uuid, name}` | `cats` table (keyed by uuid, SF L370; rated per SF L496) ✓ — the readiness walk **caught the table missing its `name` row** (SR-3.4 carries it [D v17 p. 12]); row added |
| `controls` — plain control with `states` | `controls` table (`name`, `type`, `states`, `room`, `cat`) ✓ |
| `controls` — `NfcCodeTouch` control (credential states) | `controls` table + SR-7.1 row ✓ |
| `controls` — one control with `restrictions` (int) | `controls` table (`restrictions`, since 11.0) ✓ |
| `controls` — parent with nested `subControls` **and** flat `<parent>/<suffix>` sibling | `controls` table + SR-4.5's two shapes ✓ |
| every id in 35-char `8-4-4-16` shape | SR-4.3 kit rule ✓ |
| `operatingModes` (int-id → name) — joins when §3.5/index vectors run | `operatingModes` table ✓ |
| `messageCenter` block (uuidAction + states incl. `changed`) | `messageCenter` table ✓ |
| `weatherServer` with `weatherFieldTypes`/`weatherTypeTexts` | `weatherServer` table (container placement stated) ✓ |

No key in that list has to be invented by the fixture author.

## Vectors added or changed, with derivation commands

All expectations were re-derived **from the prose only** (never repo
code) with stdlib Python and BSD `printf`, then cross-checked against the
committed JSON. The full battery (floor/parts/unix-bound, identity +
sort orders, SR-5 classification, render-vs-`printf`, diff logic, index
sorts, SP-36…40) printed **`ALL RE-DERIVATIONS MATCH THE VECTORS`**; the
single transient mismatch during development was script-side (Python's
`True == 1` conflated boolean `tempUnit` with integer code 1 — exactly
what SR-3.2 forbids; re-run with strict JSON types: `MATCH`).

Scalar derivations, as run:

```
$ LC_ALL=C /usr/bin/printf '%.f\n' 21.5    → 22      (CR-29, SR54-21: %.f = precision 0)
$ LC_ALL=C /usr/bin/printf '%.f\n' 0.5     → 0       (half-to-even down)
$ LC_ALL=C /usr/bin/printf '%%d\n'         → %d      (CR-30: %%d carries no slot)
$ LC_ALL=C /usr/bin/printf '%.1f\n' 21.5   → 21.5    (CR-32)
$ LC_ALL=C /usr/bin/printf '%8.2f\n' nan   → nan     (CR-31 bare string; a padded
                                                      '     nan' from naive %8.2f fails)
$ python3 - <<'PY'                          # floor + parts, independent of repo code
  (10,1,9) < (10,2,0) → False              # SR23-05, SR23-10
  (10,2,0) == (10,2,0) → True              # SR23-11
  '10.1.0.beta' unparsable → True          # SR23-12 fail-open at the default floor
  parts([10,1,9]) → (10,1,9)               # SR22-10 int parts accepted
  parts([7,-1]) → None; parts('7.1.-2') → None   # SR22-11 / SR22-07
  bounds -62135596800 ≤ x ≤ 253402300799 from datetime(1,1,1)/datetime(9999,12,31,23,59,59)
  every SR25 instant via datetime.fromtimestamp(secs, timezone.utc)  # all match
PY
```

`structure-firmware.json`: added `SR23-09` (constant), `SR23-10/-11/-12`
(default-floor, no `floor` key), `SR22-10/-11` (int parts); `SR23-05`
replaced; note rewritten (floor ruling, `(7, 0, 0)` divergence + CHANGELOG
duty, missing-vs-unparsable, projection table, instants rule, commands).

`structure-parse.json`: `SP-05/08/09` → `"Unknown type"`; `SP-31` source
restated; added `SP-33` (bare key completes against parent `uuidAction`;
a file-key completion yields `11111111-…/AI1` ≠ expected
`cccccccc-…/AI1` → fails), `SP-34` (same identity, two parents, parents
laid out so **file order ≠ sort order** and the winner's name is pinned),
`SP-35` (flat-vs-nested dedup, nested entry wins the view), `SP-36…40`
(T-79 rows); `SP-40`'s base-16 given derived with
`text.encode('latin-1').hex()` after asserting the bytes raise
`UnicodeDecodeError` under UTF-8 (one `0xE9` byte where latin-1 writes
é). Note rewritten with the projection table.

`structure-index.json`: added `SI-24` (globalStates uuids in index (a);
sorted set re-derived), `SI-25` (section uuid classifies `unknown`),
`SI-26/-27` (unanchored every-id vs position-0 leading id — same string
in both), `SI-28` (dual uuid classifies `command`), `SI-29` (learn-result
text form, per-element marker, `userUuid`/`deviceUuid` kept), `SI-30`
(`lastid` whole-value marker), `SI-31` (the SR-7.5 mark list on the model
view: 11 `MsInfo` fields, current-user name+uuid, four project-name
fields, raw `mediaServer` section-by-rule; every list sorted, names only,
never values); `SI-12` retagged [T]. Projection table appended to note.

`structure-locks.json`: added `SL-31…34` (`"connection": "unknown"` =
`external=None`: clean and referenced-only stay writable, **either**
read-only bit refuses — contrasts `SL-29/-30`'s opposite-side trues);
note gains the connection→`external` mapping and projection table.

`structure-units.json`: `SR52-10` kind `value`→`none` (closed set);
added `SR52-23`, `SR52-24`, `SR54-21`, `SR51-22`; classification
re-derived for **every** parse case with a prose-written scanner
(unit text incl. bare-° substitution, precision, kind) — all match;
projection table appended.

`structure-diff.json`: `has_changes` asserted in **all** expects (12
existing rewritten + `SD-13` new; the rule "true iff any of the four
moved" re-evaluated for every case; lists verified sorted); `SD-13`
(the resolved-`cat` uuid move is a change; document key `cat` per
SR-3.10 — renamed in review round 1) joins `SD-06` (room move);
projection table. **Honesty note (review round 1):** the first-round
diff battery re-derived each case's expect from the *given pair*, so it
could not catch a `given` key that a spec-conforming parser would not
read — it keyed both sides with the same wrong spelling (`category`,
finding 1). The re-derivation after the rename keys `cat` and matches.

`cfmt-render.json`: added `CR-29…33` (commands above); `CR-15/16/32`
givens split into `unit` (decoy `"kWh"`) + `temperature_unit` — the
battery checks every bare-`°` case shows `temperature_unit` and **never**
the decoy text; note names `render_value(…, unit=…, temperature_unit=…)`,
states the two-input semantics and records the commands. Float cases
cross-checked against `LC_ALL=C /usr/bin/printf`.

## Contract-gate items cited

- **CG-G10-5** — five credential names, marker-only delivery incl.
  `TextStateEvent` (SR-7.2/SR-7.4; replaces CG-F12-8, list completed).
- **CG-G10-6** — one `PERSONAL_FIELDS` = SR-7.5; `Structure.raw` never
  serialised; two always-redact consumers (SR-1.8/SR-7.5/SR-7.6; carries
  CG-F12-9 plus T-45).
- **CG-G10-12** — per-name interface rulings: `is_writable`'s side
  keyword, `"Unknown type"` enum text, `user_rights` union interim,
  `Category.default_rating` kept (deprecate-don't-remove default).
- **CG-3** — cited as **ruled** (2026-11-01): `aioloxone.redaction`,
  `PERSONAL_FIELDS`, `redacted_payload`, `to_jsonable(redact=…)` default
  off.
Additive names (`unix_timestamp`, `render_value`, `command_target`) need
no gate item (the interface check flags removals/changes only) — the one
signature change, `is_writable`, is CG-G10-12's. Interface check by
reading: every other name a rule mentions (`software_version_string`,
`parse_firmware_version`, `meets_minimum_firmware`,
`MINIMUM_SUPPORTED_FIRMWARE`, `parse_structure`, `StructureIndex`,
`structure_ids`, `leading_loxone_id`, `REDACTION`,
`CREDENTIAL_STATE_RULES`, `Restrictions`, `parse_lock`, `LockState`,
`TemperatureUnit`, `parse_format`, `clean_unit`, `temperature_unit`,
`StructureDiff.has_changes`, `diff`, …) exists in
`docs/provenance/interface/aioloxone/structure/*.pyi`.

## LIVE-CHECKS annotations — and why no new LC-G.13 entry

Two dated (2026-11-04) notes, no entry closed, **no new entry**:

- **LC-R.2b-1** (title amended): item (2)'s 7.0-floor framing is
  *superseded* spec-side — the floor is now the library's 10.2 decision,
  not a protocol-availability claim; the id stands. Survey halves (1)
  string-vs-list shapes per generation and (3) the 11–15-reports-8 claim
  are untouched and keep SR-2.1/SR-2.4's [I, LC-R.2b-1] tags; the
  optional 6.x/7.0.x connect step is now corroborating curiosity, not a
  floor test.
- **LC-A.8-1**: scope widened — when a marked project is found, also
  report (a) whether external-read-only carries **only** bit 5 or bits
  1+5 (the per-side reading is [I] until seen) and (b) what firmware does
  on the opposite side (a local command to an external-read-only control
  is library-side *allowed*); the entry stays open.

Zero new entries because no new rule of this package asks an *unasked*
hardware question: every inference rides an already-open entry (identity
generalisation → LC-R.2b-6; shapes → LC-R.2b-1; spellings → LC-R.2b-2;
bits in the wild → LC-A.8-1) or is **prescriptive by ruling** — the
file-order tie-break, `unknown`-refusal, command precedence,
side-unknown fail-closed (explicitly stated to need no observation in
the LC-A.8-1 note), the closed placeholder set and canonical mode keys
are library decisions, not claims about devices — so an LC entry for
them would ask nothing anyone can observe.

## Non-vacuity proofs (per headline vector)

- `SR23-10`: any always-true floor helper, or one still comparing against
  `(7, 0, 0)`, fails (`10.1.9.0` → must be false; the retired `SR23-05`
  passed under both defects — that is why it was replaced).
- `SR23-09`: reading the merged `(7, 0, 0)` constant fails.
- `SP-33`: completing the bare key against the **file** key yields
  `11111111-…/AI1` ≠ `cccccccc-…/AI1` → fails.
- `SP-34`: dedup-to-one-parent drops a `sub_controls` entry → fails;
  a sort-based `all_controls` pick names `"Bare under second"` where the
  vector pins `"Verbatim under first"` → fails (ids deliberately invert
  file vs sort order).
- `SP-35`: last-write-wins names `"Flat"` where `"Nested"` is pinned →
  fails.
- `SR52-10/-23/-24`: any non-closed placeholder regex (e.g. `<v…>` permissive)
  classifies `kind: value` → fails.
- `CR-30`: a renderer that does not skip `%%` finds a `%d` slot and
  renders the number → fails; `CR-29`: the no-precision default (six
  decimals) renders `21.500000` → fails; `CR-31`: naive `%8.2f` padding
  renders `     nan` → fails; `CR-32`: conflating the two inputs leaks
  `kWh` → fails.
- `SL-32/-33`: a per-side helper without the fail-closed default returns
  `true` on the opposite-side bitmaps (where `SL-29/-30` demand `true`)
  → fails on the unknown side.
- `SI-24`: excluding non-block-like `globalStates` from index (a) returns
  `[]` → fails. `SI-25`: treating an unlisted uuid as commandable →
  fails. `SI-28`: state-class-first returns `"state"` → fails. `SI-27`:
  an unanchored *leading* extractor finds the embedded id → fails.
- `SI-29`: whole-value marking of a parseable learn-result text returns
  the string `"[redacted]"`, not the element-wise array → fails.
  `SI-30`: a credential row without `lastid` passes the raw tag id
  through → fails.
- `SP-36`: `int()`-coercing key logic accepts `"01"`/`"-0"` → extra keys
  → fails. `SP-37`: `tempUnit == true` treated as code 1 (Python's
  `True == 1`) renders Fahrenheit → fails. `SP-40`: UTF-8-strict-only
  decoding raises → fails.
- `SD-*`: an `has_changes` that checks only `added`/`removed` fails the
  marker-only true case and the room-rename false case; the 13 expects
  pin both polarities.

## Verification

- `python3 -m json.tool` on all seven vector files — all OK.
- `grep -n '7, 0, 0\|7\.0\.0' docs/spec/structure.md docs/spec/vectors/structure-firmware.json`
  — exactly two hits, both the "merged value differs" divergence notes
  (structure.md SR-2.3; the firmware vector note). No other 7.0-floor
  text remains.
- `uv run --no-sync python scripts/provenance/citations.py docs/spec --report-only`
  → `citations: 0 hit(s) in 0 file(s) under docs/spec`.
- Banned-word grep `grep -rniE 'pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b' docs/spec`
  — no hits in any file this package wrote; remaining hits are
  pre-existing content in files owned elsewhere (listed under
  out-of-scope observations).
- `UV_FROZEN=1 uv run --no-sync prek run --all-files` → every hook Passed.
- `UV_FROZEN=1 uv run --no-sync pytest` → **1828 passed** (the expected
  count; no drift — no test loads `docs/spec/vectors`, so the vector
  changes cannot move the count, and none did).
- Trailer grep `git log main..HEAD --format=%B | grep -iE 'co-authored-by|assisted-by|signed-off-by'`
  → empty. `git status --short` → clean (`uv.lock` reverted after every
  `uv run`; never committed).
- Re-derivation battery → `ALL RE-DERIVATIONS MATCH THE VECTORS`
  (commands above; scripts were throwaway stdlib files under `$TMPDIR`,
  written from the prose, never importing `aioloxone`).

## Out-of-scope observations (not edited)

- `docs/spec/controls/shading.md:118` contains the banned word "legacy"
  ("keep the legacy device class") — G.14's file, sole-writer rule
  respected; flagged for G.14/review.
- `src/aioloxone/structure/index.py:37` comment says "fork"
  (`fork REDACTION`) — src is out of scope for this package; the
  `structure` lane's cleanup.
- After the rebase, `docs/spec/contract-pending.md:872` and
  `docs/spec/README.md:62` carry the word "legacy" (a literal pre-JWT API
  name `refreshtoken_legacy`, and the precedence rule "not `legacy/`" as
  a non-source). Both are G.10's merged files — inherited from `main`,
  untouched here — and the usages read as names/rules rather than
  project-nostalgia wording; flagged for the gate owner's wording pass.

## Hand-offs

- `structure` lane: flip `MINIMUM_SUPPORTED_FIRMWARE` to `(10, 2, 0)`
  with the CHANGELOG line above; implement the §9 additive names and the
  CG-G10-12 `is_writable` keyword when the gate rules.
- Contract owner: CG-G10-5/-6/-12 rows are now cited by spec behaviour
  and vectors (`SI-31`, `SP-25/29`, `SL-31…34`) — the rulings can be
  taken as-is from the defaults. **Correction needed on the
  CG-G10-12 `is_writable` row** (`docs/spec/contract-pending.md`): its
  `None` wording "ask as an internal connection (today's behaviour)"
  contradicts both its own parenthetical (merged `Restrictions.read_only`
  is either-bit fail-closed) and vectors `SL-31…SL-34` (split on bitmap
  32); it should read *"side unknown: refuse when either read-only bit
  is set"*. `structure.md` SR-6.4 names the divergence; this lane does
  not edit the gate file.
- Gate note for G.10: this package's pointer lines name
  `docs/spec/contract-pending.md`, which the merged gate list provides.
