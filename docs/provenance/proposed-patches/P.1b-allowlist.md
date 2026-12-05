# P.1d → owner: replace the similarity allow-list — facts + import boilerplate + language idioms

Text-only proposal (WP-P.1, owner decision). Nothing here is applied by the
package. The block at the bottom is the **complete replacement** for
`scripts/provenance/allowlist.toml` (protected path; owner applies it).
**Rev 3** (P.1d) supersedes revs 1 and 2 of this file. It also supersedes
patches `45-climate-automatic-modes-allowlist.patch` and
`46-p1-allowlist-drop-unused-entries.patch`: both are diffs against the old
`allowlist.toml`, which this replacement overwrites whole, so neither applies
after it and neither is needed with it (the gate measures flagged 0 without
their entries). Apply the replacement instead of them. The facts entries are
unchanged from rev 1.

Apply by writing the block over the whole file (it is a full replacement, not
a patch). The shipped test
`tests/provenance/test_similarity.py::test_shipped_allowlist_loads_masks_and_explains_itself`
asserts that the shipped list masks something in the golden fixtures. Two
segments of the golden pair serve that (both committed on this branch):

* an import block plus `__all__` whose token shape is the
  `import-header-tables` entry's (`b7ee67e`). With the replacement reduced to
  its import-header entries only, the test passes (`masked 79`); with
  `import-header-tables` also removed, it fails (`masked 0`). So the test does
  **not** depend on any idiom entry the owner has yet to rule on;
* a four-class exception ladder (`3e5bed7`), masked by the old list and by
  `idiom-exception-class-only-docstring`.

Measured on a scratch checkout with this replacement as
`scripts/provenance/allowlist.toml` (plus patches 47 and 48): see
"Measurement" below.

## The rule this file encodes

> The only structural matches that may remain masked are **protocol facts**
> (part 1, the owner's eight-entry facts list, verbatim), **import /
> re-export boilerplate** (part 2: the contiguous import/`__all__` header of
> the file named in the reason) and **universal language idioms** (part 3,
> `idiom-*`: one narrow shape per entry, the reason naming every file it fires
> in). Anything else that matches a reference is rewritten, never excused; a
> match under the share threshold may also stay visible.

The TOML's own top comment states the same rule. Every token sequence was
dumped from **this repository's own masked token stream** with
`similarity.py --show-shapes` (never from a reference file).

## Part 3, the idioms — for the owner's ruling

Seven entries. Each row says where the sequence occurs in `src`/`tests`
("fires") and what the gate reports when that one entry is removed from this
list (report mode, all three refs, targets `src tests`). Entries are global:
a sequence is masked wherever it occurs, and every 30-token window touching it
is dropped.

| id | sequence | fires | removed alone |
|---|---|---|---|
| `idiom-property-returns-one-attribute` | `return N . N @ N def N ( N ) ->` | 19× in 6 files: `protocol/auth.py` 11, `testing/server.py` 3, `transport/session.py` 2, `transport/supervisor.py`, `controls/inputs.py`, `tests/test_contract.py` | `protocol/auth.py` 560-577 (3 hits, 0.27 %), `transport/session.py` 381-393 (3 hits, 0.17 %); flagged 0 |
| `idiom-annotated-empty-container` | `N . N : N [ N , N ] = { } N . N : N [ N ] = [ ]` | 3× in `testing/server.py` | `testing/server.py` 779-781 (1 hit, 0.04 %); flagged 0 |
| `idiom-exception-class-only-docstring` | `class N ( N ) :` ×3 | 11× in 3 files: `errors.py` 7, both golden fixtures 2 each | **`errors.py` 74-165 flagged** (3 hits, 3.06 %) |
| `idiom-dict-literal-of-attribute-reads` | `S : N . N ,` ×5 (rev 2: ×3) | 24× in 6 files: `transport/rules.py`, `tests/protocol/test_auth.py` 17, `tests/structure/test_parse.py` 2, `tests/test_redaction.py`, `tests/transport/test_vectors.py`, `tests/controls/test_climate.py` | **`transport/rules.py` 46-52 flagged** (2 hits, 1.27 %); under threshold: `test_climate.py` 1684-1689, `test_auth.py` 1312-1318, `test_parse.py` 66-70, `test_redaction.py` 113-118, `test_vectors.py` 179-184 |
| `idiom-dict-literal-of-spec-numbers` | `# : N . N ,` ×3 | 24× in 4 files: `controls/shading.py` 7, `controls/intercom.py` 2, `structure/model.py` 3, `tests/controls/test_security.py` 12 | `tests/controls/test_security.py` 454-459, 462-467 (2 hits, 0.20 %); flagged 0 |
| `idiom-enum-literal-of-spec-words` | `class N ( N ) : N = S N = S N = S N = S class N ( N ) :` (rev 2: `N = S` ×5) | 1×, `controls/security.py` (`SmokeCause`, then the `NfcHistoryType` header) | `controls/security.py` 128-148 (2 hits, 0.39 %); flagged 0 |
| `idiom-table-of-bare-values` | `N . N : N ,` ×3 | 12× in 2 files: `tests/testing/test_faults.py` 10, `anonymise.py` 2 | `tests/testing/test_faults.py` 264-269 (1 hit, 0.16 %); flagged 0 |

Removing all seven: flagged 2 (`errors.py`, `transport/rules.py`) and 11 more
files with hits under the threshold (besides the visible `shading.py` window). Only two entries prevent a flag; the
other five hide hits that would stay under the threshold — the owner may drop
any of them and accept the visible hit, as this round did for the window
contact reader.

Dropped in rev 3 (review P.1c): `idiom-table-of-check-factories` (masked no
hit at all), `idiom-type-guarded-row-reader` (the control flow of one
function, not an idiom: `controls/shading.py` 728-732 now stays visible as one
shape hit, 0.20 %, under the threshold; the code is unchanged from `main`) and
`idiom-strict-integer-parse` (the `tests/controls/test_weather.py` oracle is
rewritten in its own form and no longer matches).

Narrowed in rev 3: `idiom-dict-literal-of-attribute-reads` from three rows to
five — the fewest that still cover its named tables; three rows also fired in
`cli/formatters.py`, `protocol/auth.py` and `transport/policy.py`, which hit
nothing. `idiom-enum-literal-of-spec-words` from any five string constants
(30 occurrences in 10 files) to the one sequence that covers its hits.

## Part 2, the import headers

34 entries, one per file header the scan hit; four are new in rev 3
(`import-header-climate`, `-energy`, `-media`, `-shading`): this round merged
each of those modules' `_reading` imports into one statement, and the new
header windows hit the corpus (each under the threshold, 0.06-0.36 %).

## Part 1, the facts — kept verbatim, and now doubly covered

The eight facts entries are the owner's file (kept outside the repository) and
are reproduced verbatim. Removing **all eight together** still leaves the scan
at flagged 0 with no hit anywhere new: every window they mask is also covered
by a part-2 header or a part-3 idiom. The owner may prune any of them in the
same commit without changing a flag.

## Measurement

With this replacement as the only allow-list, over `src` and `tests` against
all three corpora (`reference@d266d8e`, `reference-current@upstream/master`,
`history@HEAD:legacy`), at `08ce206`:

- report mode: `scan similarity: ran, flagged 0`. Every JSON counter (`hits`,
  `excused`, `inherited`, `baseline_excused`) is zero for every file except
  one shape hit in `controls/shading.py` 728-732 (0.20 %, left visible on
  purpose). `masked` windows remain in 50 files (shape) and 8 (exact).
- blocking mode (`--blocking --prerewrite 7de6aed`): `scan similarity: ran,
  flagged 0`, `scan prerewrite: ran, flagged 78`, `scan citations: ran,
  flagged 18`, exit 1. With the **old** shipped list the same run measures
  prerewrite 18, citations 18. Neither list is green in blocking mode; see
  `P.1-r4-blocking.md` for the decision R.4 needs.
- test suites on a scratch checkout with this replacement installed: see
  `docs/rework/reports/WP-P.1.md` §10.

## Replacement content for `scripts/provenance/allowlist.toml`

```toml
# Allow-list for scripts/provenance/similarity.py — the provenance gate (WP-R §4).
#
# The rule: the only structural matches that may stay masked are
#   (1) protocol facts — the owner's eight-entry facts list (part 1, verbatim):
#       the documented words, numbers and orders the spec itself fixes;
#   (2) import/re-export boilerplate — the contiguous import/`__all__` header
#       of the file named in the reason (part 2);
#   (3) universal language idioms — one narrow shape per entry, each reason
#       naming every file it fires in (part 3, for the owner's ruling).
# Anything else that matches a reference is rewritten, never excused here; a
# match that stays under the share threshold may also simply stay visible.
#
# Forms (exactly one per entry):
#
#   snippet = """<python>"""     token sequence masked in both passes
#   tokens  = "<tok tok ...>"    explicit token window, masked in `pass`
#   fingerprint = <int>          one window fingerprint excused in `pass`
#
# `shape` documents the entry; for `fingerprint` entries similarity.py checks that
# `shape` really hashes to `fingerprint`, so an entry cannot drift. A masking
# entry must cover at least 8 tokens. Nothing here is a path, a glob or a
# wildcard: a masked sequence has to occur verbatim, token for token, and it is
# masked wherever it occurs. Run `similarity.py --show-shapes` to see a hit's
# token window before allowing it.

[[allow]]
id = "auth-command-word-set"
pass = "exact"
tokens = '"keyexchange" , "getkey" , "getkey2" , "getvisusalt" , "getjwt" , "gettoken" , "checktoken" , "refreshjwt" , "refreshtoken" , "authwithtoken" , "killtoken" ,'
shape = '"keyexchange" , "getkey" , "getkey2" , "getvisusalt" , "getjwt" , "gettoken" , "checktoken" , "refreshjwt" , "refreshtoken" , "authwithtoken" , "killtoken" ,'
reason = "The eleven auth command words docs/spec/protocol.md §6.9 lists, in the spec's own order: a protocol fact, not expression. Added for src/aioloxone/protocol/const.py (LL_AUTH_COMMAND_WORDS, the one constant §6.9/§10.5 require) and tests/protocol/test_ll.py, which restates the documented set to pin the constant against the spec."

[[allow]]
id = "jalousie-animation-table"
pass = "exact"
tokens = "{ 0 : CoverKind . BLIND , 1 : CoverKind . SHUTTER , 2 : CoverKind . CURTAIN , 4 : CoverKind . CURTAIN , 5 : CoverKind . CURTAIN , }"
shape = "{ 0 : CoverKind . BLIND , 1 : CoverKind . SHUTTER , 2 : CoverKind . CURTAIN , 4 : CoverKind . CURTAIN , 5 : CoverKind . CURTAIN , }"
reason = "The Jalousie details.animation table as data: 0 Blinds, 1 Shutters, 2/4/5 Curtain [D SF v17 §Jalousie 3694-3701], with 3 and 6 deliberately absent (docs/spec/controls/shading.md §The animation values the document does not name; vector ctl-sh-016). The CoverKind member names are pinned by docs/provenance/interface/aioloxone/controls/shading.pyi. Exact pass only (the shape pass already masks a five-row table via structure-int-keyed-member-table). Added for src/aioloxone/controls/shading.py (JALOUSIE_ANIMATIONS, R.3 lane controls-shading)."

[[allow]]
id = "sys-info-known-children-set"
pass = "exact"
tokens = 'frozenset ( { "WatchdogWarnings" , "RebootReason" , "CrashedPicoC" , "CarrierErrors" , "SdUsage" , "Suspicious" , "AuthErrors" , "SocketErrors" , "ResolvErrors" , "MissingFileErrors" , "BootAreaErrors" , "TooLessMemoryErrors" , "WeatherErrors" , "FilesystemErrors" , "ProtocolErrors" , "NTPErrors" , "MailErrors" , "SiaErrors" , "LastTimeChanged" , "SDerrors" , "SDlocks" , "MaxHeap" , "RdPerf" , "WrPerf" , "Link" , "LAN" , } )'
shape = 'frozenset ( { "WatchdogWarnings" , "RebootReason" , "CrashedPicoC" , "CarrierErrors" , "SdUsage" , "Suspicious" , "AuthErrors" , "SocketErrors" , "ResolvErrors" , "MissingFileErrors" , "BootAreaErrors" , "TooLessMemoryErrors" , "WeatherErrors" , "FilesystemErrors" , "ProtocolErrors" , "NTPErrors" , "MailErrors" , "SiaErrors" , "LastTimeChanged" , "SDerrors" , "SDlocks" , "MaxHeap" , "RdPerf" , "WrPerf" , "Link" , "LAN" , } )'
reason = "The 26 /jdev/sys/info child names docs/spec/controls/system.md §/jdev/sys/info lists as the frozen KNOWN_SYS_INFO_CHILDREN set, in the spec's own order, held as frozenset({...}): live-observed Loxone element names [R live run 2026-10-18 §13], not expression. This exact list only. Exact pass. Added for src/aioloxone/controls/system.py (R.3 lane controls-energy, wp/R.3-controls-energy f896d9e), which hit the pin system.py."

[[allow]]
id = "meter-register-state-order"
pass = "exact"
tokens = '( "actual" , "total" , "totalNeg" , "storage" , "totalDay" , "totalWeek" , "totalMonth" , "totalYear" , "totalNegDay" , "totalNegWeek" , "totalNegMonth" , "totalNegYear" , )'
shape = '( "actual" , "total" , "totalNeg" , "storage" , "totalDay" , "totalWeek" , "totalMonth" , "totalYear" , "totalNegDay" , "totalNegWeek" , "totalNegMonth" , "totalNegYear" , )'
reason = "The twelve Meter register states in the order docs/spec/controls/energy.md §Meter states them (actual, total, totalNeg, storage, totalDay/Week/Month/Year, totalNeg{Day,Week,Month,Year}; v17 §Meter 4398-4430): Structure File state names as a tuple literal, data only. Exact pass. Added for src/aioloxone/controls/energy.py (R.3 lane controls-energy, wp/R.3-controls-energy f896d9e), which hit the pin energy.py."

[[allow]]
id = "text-input-escape-table"
pass = "exact"
tokens = '( ( "%" , "%25" ) , ( "/" , "%2F" ) , ( "?" , "%3F" ) , ( "#" , "%23" ) , )'
shape = '( ( "%" , "%25" ) , ( "/" , "%2F" ) , ( "?" , "%3F" ) , ( "#" , "%23" ) , )'
reason = "The TextInput escape set of docs/spec/controls/inputs.md §TextInput, exactly %, /, ?, # with % first, each paired with its RFC 3986 percent-encoding (vector ctl-in-008). Data only. Exact pass. Added for src/aioloxone/controls/inputs.py (R.3 lane controls-lighting, wp/R.3-controls-lighting 2784344), which hit the pin protocol/commands.py."

[[allow]]
id = "inputs-types-family-order"
pass = "exact"
tokens = "Switch , TimedSwitch , Pushbutton , UpDownDigital , UpDownAnalog , Slider , ValueSelector , Radio , TextInput , InfoOnlyAnalog , InfoOnlyDigital , InfoOnlyText , TextState ,"
shape = "Switch , TimedSwitch , Pushbutton , UpDownDigital , UpDownAnalog , Slider , ValueSelector , Radio , TextInput , InfoOnlyAnalog , InfoOnlyDigital , InfoOnlyText , TextState ,"
reason = "The thirteen inputs class names, pinned by docs/provenance/interface/aioloxone/controls/inputs.pyi, in the family order docs/spec/controls/inputs.md lists them: the module's TYPES tuple (README §Registration). Exact pass. Added for src/aioloxone/controls/inputs.py (R.3 lane controls-lighting, wp/R.3-controls-lighting 2784344), which hit the pin inputs.py."

[[allow]]
id = "test-lighting-registered-type-map"
pass = "exact"
tokens = '{ "LightControllerV2" : LightControllerV2 , "Dimmer" : Dimmer , "EIBDimmer" : EIBDimmer , "ColorPickerV2" : ColorPickerV2 , "LightsceneRGB" : LightsceneRGB , "CentralLightController" : CentralLightController ,'
shape = '{ "LightControllerV2" : LightControllerV2 , "Dimmer" : Dimmer , "EIBDimmer" : EIBDimmer , "ColorPickerV2" : ColorPickerV2 , "LightsceneRGB" : LightsceneRGB , "CentralLightController" : CentralLightController ,'
reason = "The six lighting wire type names of docs/spec/controls/lighting.md (Families, in that order), each mapped to the pinned class of the same name (lighting.pyi): the registration table the test checks against the shared registry. Data only. Exact pass. Added for tests/controls/test_lighting_structure.py (R.3 lane controls-lighting, wp/R.3-controls-lighting 2784344), which hit the pin test_lighting_structure.py."

[[allow]]
id = "kit-close-fault-code-map"
pass = "exact"
tokens = "Fault . CLOSE_4003 : 4003 , Fault . CLOSE_4004 : 4004 , Fault . CLOSE_4005 : 4005 , Fault . CLOSE_4006 : 4006 , Fault . CLOSE_4007 : 4007 , Fault . CLOSE_4008 : 4008 ,"
shape = "Fault . CLOSE_4003 : 4003 , Fault . CLOSE_4004 : 4004 , Fault . CLOSE_4005 : 4005 , Fault . CLOSE_4006 : 4006 , Fault . CLOSE_4007 : 4007 , Fault . CLOSE_4008 : 4008 ,"
reason = "The close faults of docs/spec/testing.md §4.2 mapped to the close code each one's pinned member name spells (CLOSE_4003 -> 4003 ... CLOSE_4008 -> 4008; auth.md §8.1, transport.md §7.4). Data. Exact pass. Added for src/aioloxone/testing/server.py _CLOSE_CODES (R.3 testing), which hit the pin testing/server.py."

#
# Part 2 — import/re-export boilerplate — and part 3 — universal language
# idioms (P.1c, narrowed in P.1d). Part 2 entries (import-header-* /
# reexport-header-*) each mask the contiguous import/`__all__` header of the
# file named in the reason. Part 3 entries (idiom-*) each mask one narrow
# shape, and the reason names every file it fires in: a property returning one
# attribute, an annotated empty-container initialiser, a run of exception
# classes with only a docstring, a five-row dict literal of attribute reads,
# a dict literal of spec numbers, a four-member string enum, a table of bare
# values. Every token sequence below was dumped from THIS repository's own
# masked token stream (similarity.py --show-shapes), never from a reference
# file.
[[allow]]
id = "reexport-header-src-aioloxone"
pass = "shape"
tokens = "from N . N import N , N from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) N = [ S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S ,"
shape = "from N . N import N , N from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) N = [ S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S ,"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in src/aioloxone/__init__.py (lines 21-117): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-framing"
pass = "shape"
tokens = "from N . N import N from N . N import N from N . N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N . N import ( N , N , N , N , ) N = [ S , S , S , S , S , S , S , S , S , S ,"
shape = "from N . N import N from N . N import N from N . N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N . N import ( N , N , N , N , ) N = [ S , S , S , S , S , S , S , S , S , S ,"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in src/aioloxone/protocol/framing.py (lines 32-65): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-tables"
pass = "shape"
tokens = "from N import N from N . N import N , N from N . N import N from N . N . N import N from N . N . N import N , N from N . N . N import N as N N = [ S , S , S , S , S , S , S , S , S , S , S , S ,"
shape = "from N import N from N . N import N , N from N . N import N from N . N . N import N from N . N . N import N , N from N . N . N import N as N N = [ S , S , S , S , S , S , S , S , S , S , S , S ,"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in src/aioloxone/protocol/tables.py (lines 23-43): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "reexport-header-aioloxone-structure"
pass = "shape"
tokens = "from . N import N , N from . N import ( N , N , N , N , N , N , N , ) from . N import ( N , N , N , N , N , N , N , ) from . N import N , N , N , N , N , N from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from . N import N , N , N from . N import N , N , N , N , N , N N = [ S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S ,"
shape = "from . N import N , N from . N import ( N , N , N , N , N , N , N , ) from . N import ( N , N , N , N , N , N , N , ) from . N import N , N , N , N , N , N from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from . N import N , N , N from . N import N , N , N , N , N , N N = [ S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S ,"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in src/aioloxone/structure/__init__.py (lines 15-102): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "reexport-header-aioloxone-testing"
pass = "shape"
tokens = "from N import N , N from . N import ( N , N , N , N , N , N , N , N , ) from . N import N , N from . N import ( N , N , N , N , N , N , N , N , N , N , ) from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N , N from . N import ( N , N , N , N , N , N , N , N , ) from . N import N , N from . N import ( N , N , N , N , N , N , N , N , N , N , ) from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in src/aioloxone/testing/__init__.py (lines 37-82): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-reads"
pass = "shape"
tokens = "from N import N import N import N from N . N import N from N import N , N import N from N . N import ( N , N , N , N , N , N , ) from N . N import N from N . N . N import N from N . N . N import N from N . N . N import N , N , N , N from N . N import N from N . N . N import N , N from N . N . N import N"
shape = "from N import N import N import N from N . N import N from N import N , N import N from N . N import ( N , N , N , N , N , N , ) from N . N import N from N . N . N import N from N . N . N import N from N . N . N import N , N , N , N from N . N import N from N . N . N import N , N from N . N . N import N"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in src/aioloxone/transport/reads.py (lines 65-90): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-session"
pass = "shape"
tokens = "from N import N import N import N import N import N import N import N from N import N from N . N import N , N , N from N import N , N from N import N from N import N , N , N , N , N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import ( N , N , N , N , N , N , ) from N . N . N import N from N . N . N import N , N , N , N , N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N , N , N , N from N . N . N import N from N . N import N , N from N . N . N import ( N , N , N , N , N , N , ) from N . N . N import N , N , N , N from N . N . N import N , N , N from N . N . N import ( N , N , N , N , N , ) from N . N . N import N , N from N . N . N import N , N , N , N , N , N"
shape = "from N import N import N import N import N import N import N import N from N import N from N . N import N , N , N from N import N , N from N import N from N import N , N , N , N , N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import ( N , N , N , N , N , N , ) from N . N . N import N from N . N . N import N , N , N , N , N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N , N , N , N from N . N . N import N from N . N import N , N from N . N . N import ( N , N , N , N , N , N , ) from N . N . N import N , N , N , N from N . N . N import N , N , N from N . N . N import ( N , N , N , N , N , ) from N . N . N import N , N from N . N . N import N , N , N , N , N , N"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in src/aioloxone/transport/session.py (lines 33-137): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_climate"
pass = "shape"
tokens = "from N import N import N import N from N . N import N from N import N , N , N from N import N from N import N from N import N , N , N , N import N from N import N , N from N import N as N from N . N import N from N . N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N , N , N from N . N . N import N from N . N . N import N from N import ( N , N , N , N , N , )"
shape = "from N import N import N import N from N . N import N from N import N , N , N from N import N from N import N from N import N , N , N , N import N from N import N , N from N import N as N from N . N import N from N . N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N , N , N from N . N . N import N from N . N . N import N from N import ( N , N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/controls/test_climate.py (lines 11-88): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_daytimer"
pass = "shape"
tokens = "from N import N import N import N from N . N import N from N import N , N from N import N , N , N from N import N from N import N , N import N from N import N , N from N import N as N from N . N import N , N from N . N import N from N . N import N as N from N . N . N import N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N from N . N . N import N , N from N . N . N import N from N import ( N , N , N , N , N , )"
shape = "from N import N import N import N from N . N import N from N import N , N from N import N , N , N from N import N from N import N , N import N from N import N , N from N import N as N from N . N import N , N from N . N import N from N . N import N as N from N . N . N import N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N from N . N . N import N , N from N . N . N import N from N import ( N , N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/controls/test_daytimer.py (lines 17-68): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_energy"
pass = "shape"
tokens = "from N import N import N from N import N , N from N import N import N from N import N from N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N , N from N . N . N import N from N import ( N , N , N , N , )"
shape = "from N import N import N from N import N , N from N import N import N from N import N from N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N , N from N . N . N import N from N import ( N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/controls/test_energy.py (lines 12-75): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_inputs"
pass = "shape"
tokens = "from N import N import N import N from N . N import N from N import N from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N import N from N import ( N , N , )"
shape = "from N import N import N import N from N . N import N from N import N from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N import N from N import ( N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/controls/test_inputs.py (lines 12-48): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_intercom"
pass = "shape"
tokens = "from N import N import N import N from N import N from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N from N . N import N from N . N . N import N , N from N import ( N , N , N , N , )"
shape = "from N import N import N import N from N import N from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N from N . N import N from N . N . N import N , N from N import ( N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/controls/test_intercom.py (lines 8-49): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_lighting"
pass = "shape"
tokens = "from N import N import N import N import N from N . N import N , N from N import N from N import N , N , N import N from N import N , N from N import N as N from N . N import N , N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N import N from N import ( N , N , )"
shape = "from N import N import N import N import N from N . N import N , N from N import N from N import N , N , N import N from N import N , N from N import N as N from N . N import N , N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N import N from N import ( N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/controls/test_lighting.py (lines 15-61): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_lighting_classes"
pass = "shape"
tokens = "from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import N from N . N . N import ( N , N , N , N , N , ) from N . N import N from N . N import N from N . N . N import N from N import N"
shape = "from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import N from N . N . N import ( N , N , N , N , N , ) from N . N import N from N . N import N from N . N . N import N from N import N"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/controls/test_lighting_classes.py (lines 10-32): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_media"
pass = "shape"
tokens = "from N import N import N from N import N from N . N import N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N from N . N . N import N from N import ( N , N , N , N , )"
shape = "from N import N import N from N import N from N . N import N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N from N . N . N import N from N import ( N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/controls/test_media.py (lines 12-53): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_security"
pass = "shape"
tokens = "from N import N import N as N import N import N from N . N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N from N . N import N from N . N import N from N . N . N import N from N . N . N import N from N import ( N , N , N , N , )"
shape = "from N import N import N as N import N import N from N . N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N from N . N import N from N . N import N from N . N . N import N from N . N . N import N from N import ( N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/controls/test_security.py (lines 8-67): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_shading"
pass = "shape"
tokens = "from N import N import N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N import N from N . N . N import N from N import ( N , N , N , N , )"
shape = "from N import N import N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N import N from N . N . N import N from N import ( N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/controls/test_shading.py (lines 9-72): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_system"
pass = "shape"
tokens = "from N import N import N import N from N . N import N from N import N , N from N import N as N from N import N import N from N import N from N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N from N . N . N import N , N , N from N import N , N"
shape = "from N import N import N import N from N . N import N from N import N , N from N import N as N from N import N import N from N import N from N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N from N . N . N import N , N , N from N import N , N"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/controls/test_system.py (lines 13-56): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_ventilation"
pass = "shape"
tokens = "from N import N import N from N . N import N from N import N , N import N from N import N , N from N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N from N import ( N , N , N , N , N , )"
shape = "from N import N import N from N . N import N from N import N , N import N from N import N , N from N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N from N import ( N , N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/controls/test_ventilation.py (lines 15-50): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_auth"
pass = "shape"
tokens = "from N import N import N from N . N import N , N , N from N import N , N from N import N , N , N from N import N from N import N import N from N import N from N import N as N from N . N import N , N from N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N , N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N from N . N . N import N , N , N , N"
shape = "from N import N import N from N . N import N , N , N from N import N , N from N import N , N , N from N import N from N import N import N from N import N from N import N as N from N . N import N , N from N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N , N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N from N . N . N import N , N , N , N"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/protocol/test_auth.py (lines 37-92): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_commands"
pass = "shape"
tokens = "from N import N import N import N from N . N import N , N from N import N from N import N import N from N import N from N import N as N from N . N import N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N"
shape = "from N import N import N import N from N . N import N , N from N import N from N import N import N from N import N from N import N as N from N . N import N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/protocol/test_commands.py (lines 17-61): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_crypto"
pass = "shape"
tokens = "from N import N import N import N import N as N import N import N from N . N import N , N from N import N from N import N , N , N from N import N from N import N , N from N . N import N import N from N . N . N import N from N . N . N . N import N , N from N . N . N . N import N as N from N . N . N . N import N , N , N from N import N from N import N as N from N . N import ( N , N , N , N , ) from N . N import N , N from N . N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N import N import N as N import N import N from N . N import N , N from N import N from N import N , N , N from N import N from N import N , N from N . N import N import N from N . N . N import N from N . N . N . N import N , N from N . N . N . N import N as N from N . N . N . N import N , N , N from N import N from N import N as N from N . N import ( N , N , N , N , ) from N . N import N , N from N . N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/protocol/test_crypto.py (lines 19-80): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_ll"
pass = "shape"
tokens = "from N import N import N from N . N import N from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N import N as N from N . N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N from N . N import N from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N import N as N from N . N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/protocol/test_ll.py (lines 10-38): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_tables"
pass = "shape"
tokens = "from N import N import N from N import N from N import N from N import N from N import N from N import N import N from N import N from N import N as N from N . N import N , N from N . N import N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N , N , N"
shape = "from N import N import N from N import N from N import N from N import N from N import N from N import N import N from N import N from N import N as N from N . N import N , N from N . N import N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N , N , N"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/protocol/test_tables.py (lines 14-46): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_timebase"
pass = "shape"
tokens = "from N import N import N from N import N , N , N , N from N import N from N import N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N from N import N , N , N , N from N import N from N import N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/protocol/test_timebase.py (lines 8-33): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_gate_inputs"
pass = "shape"
tokens = "from N import N import N import N import N import N from N import N from N import N import N from N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N import N import N import N from N import N from N import N import N from N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/r3/test_gate_inputs.py (lines 45-75): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_contract"
pass = "shape"
tokens = "from N import N import N import N import N import N import N from N . N import N , N , N from N import N , N from N import N from N import N , N , N , N , N import N from N import N , N from N import N as N from N . N import N import N from N import N as N from N import N from N import N as N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N import N import N import N import N from N . N import N , N , N from N import N , N from N import N from N import N , N , N , N , N import N from N import N , N from N import N as N from N . N import N import N from N import N as N from N import N from N import N as N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/test_contract.py (lines 2-53): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_schema"
pass = "shape"
tokens = "from N import N import N from N import N , N from N import N from N import N import N from N import N , N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N from N import N , N from N import N from N import N import N from N import N , N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/test_schema.py (lines 7-39): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_state_and_echo"
pass = "shape"
tokens = "from N import N from N . N import N , N from N . N import N , N , N from N . N import N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from . N import N"
shape = "from N import N from N . N import N , N from N . N import N , N , N from N . N import N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from . N import N"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/testing/test_state_and_echo.py (lines 7-35): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-test_policy"
pass = "shape"
tokens = "from N import N import N import N from N import N from N import N import N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N import N from N import N from N import N import N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , )"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in tests/transport/test_policy.py (lines 8-46): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-climate"
pass = "shape"
tokens = "from N import N import N from N . N import N , N , N from N import N , N from N import N , N , N from N import N , N , N , N , N from N . N import N , N , N , N from N . N import N from N . N . N import N from N . N . N import N from . N import N"
shape = "from N import N import N from N . N import N , N , N from N import N , N from N import N , N , N from N import N , N , N , N , N from N . N import N , N , N , N from N . N import N from N . N . N import N from N . N . N import N from . N import N"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in src/aioloxone/controls/climate.py (lines 23-36): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-energy"
pass = "shape"
tokens = "from N import N from N . N import N , N , N , N from N import N from N import N , N from N import N , N from N import N , N , N from N . N import N , N , N , N , N , N from N . N import N from N . N import N from N . N . N import N from N . N . N import N , N from N . N . N import N"
shape = "from N import N from N . N import N , N , N , N from N import N from N import N , N from N import N , N from N import N , N , N from N . N import N , N , N , N , N , N from N . N import N from N . N import N from N . N . N import N from N . N . N import N , N from N . N . N import N"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in src/aioloxone/controls/energy.py (lines 24-37): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-media"
pass = "shape"
tokens = "from N import N import N . N from N import N from N import N from N import N , N , N from N . N import N from N . N import N from N . N import N from N . N . N import N"
shape = "from N import N import N . N from N import N from N import N from N import N , N , N from N . N import N from N . N import N from N . N import N from N . N . N import N"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in src/aioloxone/controls/media.py (lines 20-30): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "import-header-shading"
pass = "shape"
tokens = "from N import N from N import N from N import N from N import N , N , N from N . N import N , N , N , N from N . N import N from N . N . N import N from . N import N , N"
shape = "from N import N from N import N from N import N from N import N , N , N from N . N import N , N , N , N from N . N import N from N . N . N import N from . N import N , N"
reason = "language idiom: import/re-export header. Pure import statements, __all__ name entries and comments in src/aioloxone/controls/shading.py (lines 19-29): an import list states which public names a module uses; it carries no logic."

[[allow]]
id = "idiom-property-returns-one-attribute"
pass = "shape"
tokens = "return N . N @ N def N ( N ) ->"
shape = "return N . N @ N def N ( N ) ->"
reason = "language idiom: a method that ends in `return self._x` followed by the next decorated one-argument method (a run of read-only properties). The clear form the review demanded back; the shape says 'one decorated accessor', nothing about the class. It fires in src/aioloxone/protocol/auth.py, src/aioloxone/transport/session.py, src/aioloxone/transport/supervisor.py, src/aioloxone/testing/server.py, src/aioloxone/controls/inputs.py and tests/test_contract.py."

[[allow]]
id = "idiom-annotated-empty-container"
pass = "shape"
tokens = "N . N : N [ N , N ] = { } N . N : N [ N ] = [ ]"
shape = "N . N : N [ N , N ] = { } N . N : N [ N ] = [ ]"
reason = "language idiom: annotated empty-container initialisers in an __init__ (self._icons: dict[str, str] = {}). The literal form the review restored; the shape says 'attribute, annotation, empty container'. It fires only in src/aioloxone/testing/server.py."

[[allow]]
id = "idiom-exception-class-only-docstring"
pass = "shape"
tokens = "class N ( N ) : class N ( N ) : class N ( N ) :"
shape = "class N ( N ) : class N ( N ) : class N ( N ) :"
reason = "language idiom: three classes in a row, each with one base and only a docstring (an exception ladder). It fires in the src/aioloxone/errors.py ladder and in the golden fixtures tests/provenance/golden/reference_impl.py and renamed_copy.py; the shape says 'subclass, nothing else'."

[[allow]]
id = "idiom-dict-literal-of-attribute-reads"
pass = "shape"
tokens = "S : N . N , S : N . N , S : N . N , S : N . N , S : N . N ,"
shape = "S : N . N , S : N . N , S : N . N , S : N . N , S : N . N ,"
reason = "language idiom: a dict literal whose values are plain attribute reads (a projection table: key: this object's field). Five rows in a row is the shape, the fewest that still covers the named tables: src/aioloxone/transport/rules.py (operator table), tests/protocol/test_auth.py (handler table) and the projections in tests/structure/test_parse.py, tests/test_redaction.py, tests/transport/test_vectors.py and tests/controls/test_climate.py; it fires nowhere else."

[[allow]]
id = "idiom-dict-literal-of-spec-numbers"
pass = "shape"
tokens = "# : N . N , # : N . N , # : N . N ,"
shape = "# : N . N , # : N . N , # : N . N ,"
reason = "language idiom: a dict literal keyed by protocol numbers with enum-member values, three rows in a row: the document's table typed out as data. It fires in the animation tables of src/aioloxone/controls/shading.py, in src/aioloxone/controls/intercom.py, src/aioloxone/structure/model.py and in the NFC pins of tests/controls/test_security.py."

[[allow]]
id = "idiom-enum-literal-of-spec-words"
pass = "shape"
tokens = "class N ( N ) : N = S N = S N = S N = S class N ( N ) :"
shape = "class N ( N ) : N = S N = S N = S N = S class N ( N ) :"
reason = "language idiom: a StrEnum whose members are the documented wire words. The shape is one class header, four members and the next class header: SmokeCause's four cause words followed by the NfcHistoryType header in src/aioloxone/controls/security.py, the only place it fires; the words themselves are protocol facts."

[[allow]]
id = "idiom-table-of-bare-values"
pass = "shape"
tokens = "N . N : N , N . N : N , N . N : N ,"
shape = "N . N : N , N . N : N , N . N : N ,"
reason = "language idiom: a dispatch table of name: value pairs, three rows in a row; no logic in the shape. It fires in the fault-trigger tables of tests/testing/test_faults.py and in src/aioloxone/anonymise.py."
```
