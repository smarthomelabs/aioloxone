# P.1c → owner: replace the similarity allow-list — facts + import boilerplate + language idioms

Text-only proposal (WP-P.1, owner decision). Nothing here is applied by the
package. The block at the bottom is the **complete replacement** for
`scripts/provenance/allowlist.toml` (protected path; owner applies it).
**Rev 2** supersedes this file's rev 1 and patch
`46-p1-allowlist-drop-unused-entries.patch`; the facts entries themselves are
unchanged from rev 1.

Apply by writing the block over the whole file (it is a full replacement, not
a patch). Ship it **together with** the golden-fixture segment committed on
this branch (`tests: give the golden pair a masked-by-both-lists segment`,
`3e5bed7`): the shipped test
`tests/provenance/test_similarity.py::test_shipped_allowlist_loads_masks_and_explains_itself`
asserts that the shipped list masks something in the golden fixtures, and that
segment carries a four-class exception ladder masked by the old list and by
this replacement alike. Measured on a scratch checkout: the full
`tests/provenance` suite (159 tests) passes with the old list **and** with
this replacement; it **fails** if the replacement is applied without the
segment — deliberately.

## The rule this file encodes

> The only structural matches that may remain masked are **protocol facts**
> (the owner's eight-entry facts list, kept verbatim as part 1), **import /
> re-export boilerplate** (part 2: contiguous import/`__all__` headers), and
> the **universal language idioms the P.1b review demanded back** (part 3,
> `idiom-*`). Everything else that matched was **rewritten** into the clearer
> form, not excused.

Every token sequence was dumped from **this repository's own masked token
stream** with `similarity.py --show-shapes` (never from a reference file).
Rev 1 listed two facts entries as masking nothing; after the P.1c restores
that statement was stale, and the true picture is below.

## Part 3, the idioms — one entry per narrow shape, for the owner's ruling

Each entry masks one universal shape; the review's rule was that restored
clear forms may stay gate-masked only if the shape is a language idiom, each
listed here for a ruling. Dropping an entry re-flags its file (verified:
removing `idiom-property-returns-one-attribute` brings the accessor runs in
`protocol/auth.py` and `transport/session.py` back as hits; removing
`import-header-test-ll` brings back `tests/protocol/test_ll.py` 24-35).

| id | pass | shape | where it fires |
|---|---|---|---|
| `idiom-property-returns-one-attribute` | shape | `return N . N @ N def N ( N ) ->` | accessor runs in `protocol/auth.py`, `transport/session.py` |
| `idiom-annotated-empty-container` | shape | `N . N : N [ N , N ] = { } N . N : N [ N ] = [ ]` | `testing/server.py` `__init__` |
| `idiom-exception-class-only-docstring` | shape | `class N ( N ) :` three in a row | `errors.py` ladder; golden fixtures |
| `idiom-dict-literal-of-attribute-reads` | shape | `S : N . N ,` three rows in a row | `transport/rules.py` operator table, `tests/protocol/test_auth.py` handler table, the vector/redaction/climate/parse projections |
| `idiom-dict-literal-of-spec-numbers` | shape | `# : N . N ,` three rows in a row | the animation tables in `controls/shading.py`, the NFC pins in `tests/controls/test_security.py` |
| `idiom-enum-literal-of-spec-words` | shape | `N = S` five members in a row | `SmokeCause`, `NfcHistoryType` in `controls/security.py` |
| `idiom-table-of-check-factories` | shape | `N . N : N ( N . N , # ) ,` twice | `tests/testing/test_faults.py` triggers |
| `idiom-table-of-bare-values` | shape | `N . N : N ,` three rows | the same triggers table's plain rows |
| `idiom-type-guarded-row-reader` | shape | guard, read, guard (`isinstance` refuse-`None` chain) | `controls/shading.py` window-contact reader |
| `idiom-strict-integer-parse` | **exact** | the one spelling of reject-bool / keep-int / parse-string-or-nothing | `tests/controls/test_weather.py` `read_int` oracle (review item B2) |

The first nine are `shape`-pass masks of normalized token sequences; the last
is an `exact`-pass mask of one literal spelling. Nothing here is a path, glob
or wildcard: each masked sequence must occur token for token.

## Part 1, the facts — kept verbatim, and now doubly covered

The eight facts entries are the owner's file (kept outside the repository) and
are reproduced verbatim. Measured after the P.1c restores: removing **any one
of them, or all eight together**, still leaves the scan at flagged 0 — every
window they mask is now *also* covered by a part-2 header or a part-3 idiom
occurrence (masking excuses any hit window that overlaps a masked sequence).
They cost nothing and document which protocol words the scan would otherwise
flag; the owner may prune any of them in the same commit without changing a
measurement.

## Measurement

With this replacement as the only allow-list, over `src` and `tests` against
all three corpora (`reference@d266d8e`, `reference-current@upstream/master`,
`history@<pin>:legacy`):

- report mode: `scan similarity: ran, flagged 0`; every JSON counter (`hits`,
  `excused`, `inherited`, `baseline_excused`) is zero for every file; only
  `masked` windows remain (54 files in `shape`, 9 in `exact`) and they are
  exactly the entries below.
- blocking mode (`--blocking --prerewrite 7de6aed`): `scan similarity: ran,
  flagged 0`, `scan prerewrite: ran, flagged 78`, `scan citations: ran,
  flagged 18`, exit 1. With the **old** shipped list the same run measures
  prerewrite 16, citations 18 — the prerewrite scan flags files whose old-list
  masks were reference-shaped; the narrow replacement excuses less there.
  Neither list is green in blocking mode; see `P.1-r4-blocking.md` for the
  decision R.4 needs.

## Replacement content for `scripts/provenance/allowlist.toml`

```toml
# Allow-list for scripts/provenance/similarity.py — the provenance gate (WP-R §4).
#
# A hit on one of these shapes is not evidence of derivation: the shape is
# Python boilerplate that any file of this kind contains. Every entry states the
# shape it excuses and why, in a sentence a reviewer can disagree with.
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
# wildcard: a masked sequence has to occur verbatim, token for token.
#
# Every entry below was added because a *specific* file hit on it; the file is
# named in the reason. Run `similarity.py --show-shapes` to see a hit's token
# window before allowing it. Entries are not added for files that hit on their
# own logic — those are rebuilt by WP-R R.3, not excused.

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
# idioms (P.1c). The only structural matches that may remain masked are:
#   (1) protocol facts: the owner's eight-entry facts list (part 1, verbatim);
#   (2) import/re-export boilerplate (import-header-* / reexport-header-*:
#       contiguous import/`__all__` headers of the named file);
#   (3) universal language idioms the P.1b review demanded back (idiom-*: a
#       property returning one attribute, an annotated empty-container
#       initialiser, an exception class with only a docstring, a plain literal
#       of spec values, a type-guarded row reader, a strict integer parse).
# Everything else was rewritten, never excused. Every token sequence below was
# dumped from THIS repository's own masked token stream
# (similarity.py --show-shapes), never from a reference file.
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
id = "idiom-property-returns-one-attribute"
pass = "shape"
tokens = "return N . N @ N def N ( N ) ->"
shape = "return N . N @ N def N ( N ) ->"
reason = "language idiom: a property whose whole body is `return self._x`. The clear form the review demanded back; the shape says 'one decorated accessor', nothing about the class."

[[allow]]
id = "idiom-annotated-empty-container"
pass = "shape"
tokens = "N . N : N [ N , N ] = { } N . N : N [ N ] = [ ]"
shape = "N . N : N [ N , N ] = { } N . N : N [ N ] = [ ]"
reason = "language idiom: annotated empty-container initialisers in an __init__ (self._icons: dict[str, str] = {}). The literal form the review restored; the shape says 'attribute, annotation, empty container'."

[[allow]]
id = "idiom-exception-class-only-docstring"
pass = "shape"
tokens = "class N ( N ) : class N ( N ) : class N ( N ) :"
shape = "class N ( N ) : class N ( N ) : class N ( N ) :"
reason = "language idiom: an exception class whose entire body is its docstring. The ladder in errors.py is nine of them; the shape says 'subclass, nothing else'."

[[allow]]
id = "idiom-dict-literal-of-attribute-reads"
pass = "shape"
tokens = "S : N . N , S : N . N , S : N . N ,"
shape = "S : N . N , S : N . N , S : N . N ,"
reason = "language idiom: a dict literal whose values are plain attribute reads (a projection table). Two adjacent rows is the whole shape; it is how Python spells 'key: this object's field'."

[[allow]]
id = "idiom-dict-literal-of-spec-numbers"
pass = "shape"
tokens = "# : N . N , # : N . N , # : N . N ,"
shape = "# : N . N , # : N . N , # : N . N ,"
reason = "language idiom: a dict literal keyed by protocol numbers with enum-member values (the animation tables, the NFC pin). The document's table typed out as data."

[[allow]]
id = "idiom-enum-literal-of-spec-words"
pass = "shape"
tokens = "N = S N = S N = S N = S N = S"
shape = "N = S N = S N = S N = S N = S"
reason = "language idiom: a StrEnum whose members are the documented wire words (SmokeCause, NfcHistoryType). Four members in a row is the shape; the words themselves are protocol facts."

[[allow]]
id = "idiom-table-of-check-factories"
pass = "shape"
tokens = "N . N : N ( N . N , # ) , N . N : N ( N . N , # ) ,"
shape = "N . N : N ( N . N , # ) , N . N : N ( N . N , # ) ,"
reason = "language idiom: a test dispatch table calling one factory per row (the close-code triggers). Two adjacent built rows; the shape says 'member: check(member, number)'."

[[allow]]
id = "idiom-table-of-bare-values"
pass = "shape"
tokens = "N . N : N , N . N : N , N . N : N ,"
shape = "N . N : N , N . N : N , N . N : N ,"
reason = "language idiom: a test dispatch table of name: handler pairs (the fault triggers). Three adjacent rows; no logic in the shape."

[[allow]]
id = "idiom-type-guarded-row-reader"
pass = "shape"
tokens = "if not N ( N , N ) : return None N = N . N ( S ) if not N ( N , N ) or not N :"
shape = "if not N ( N , N ) : return None N = N . N ( S ) if not N ( N , N ) or not N :"
reason = "language idiom: guard the row, read the key, guard the value — the isinstance-guarded mapping-row reader the review restored (one test, one extraction, one refusal)."

[[allow]]
id = "idiom-strict-integer-parse"
pass = "exact"
tokens = "isinstance ( value , float ) : return int ( value ) if value . is_integer ( ) else None if isinstance ( value , str ) : try : return int ( value . strip ( ) ) except ValueError : return None"
shape = "isinstance ( value , float ) : return int ( value ) if value . is_integer ( ) else None if isinstance ( value , str ) : try : return int ( value . strip ( ) ) except ValueError : return None"
reason = "language idiom: reject a bool, keep an int, accept an integral float and an int-spelling string, else nothing. The independent oracle the weather property test needed back (B2); exact pass, this spelling only."
```
