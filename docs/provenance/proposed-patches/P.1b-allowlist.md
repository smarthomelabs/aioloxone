# P.1b → owner: replace the similarity allow-list with facts + import boilerplate

Text-only proposal (WP-P.1b, owner decision). Nothing here is applied by the
package. The block below is the **complete replacement** for
`scripts/provenance/allowlist.toml` (protected path; owner applies it).

## The rule this file encodes

> The only structural matches that may remain masked are **protocol facts**
> (the eight entries from `~/github/wt/P.1/prov/allowlist-facts.toml`, kept
> verbatim as part 1) and **import/re-export boilerplate** (part 2: import
> statements and `__all__` / re-export name lists only). Everything else that
> matched was **rewritten** into genuinely better structure, not excused.

Every part-2 token sequence was dumped from **this repository's own masked
token stream** with `similarity.py --show-shapes` (never from a reference
file), covers a contiguous import/`__all__` header line range verified to
contain only import statements, `__all__` name entries and comments, and is
masked in the `shape` pass only.

## Measurement

With this file as the only allow-list, over `src` and `tests` against all
three corpora (`reference@d266d8e`, `reference-current@upstream/master`,
`history@HEAD:legacy`): `scan similarity: ran, flagged 0`, and every JSON
counter (`hits`, `excused`, `inherited`, `baseline_excused`) is zero for every
file; only `masked` windows remain and they are exactly the entries below.
The old cumulative allow-list (1120 lines, R.3/A.6-era entries) is retired
whole: P.1b's rewrites made its logic-excusing entries unnecessary.

## Two facts entries now mask nothing

`jalousie-animation-table` and `sys-info-known-children-set` still match
nothing after P.1b (the animation table became an index-is-number tuple; the
`sysinfo` word set moved into a `frozenset` built differently). They are kept
verbatim because the facts list is the owner's file; deleting them changes no
measurement. The owner may drop them in the same commit.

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

# P.1b boilerplate allowlist — masks ONLY import statements and __all__ /
# re-export name lists. The P.1b rule: the only structural matches that may
# remain masked are protocol facts (allowlist-facts.toml) and this
# import/re-export boilerplate; every other window was rewritten. One entry per
# file's import header; each token sequence was dumped from THIS repository's
# own masked token stream (similarity.py --show-shapes), never from a reference.

[[allow]]
id = "reexport-header-src-aioloxone"
pass = "shape"
tokens = "from N . N import N , N from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) N = [ S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S ,"
shape = "from N . N import N , N from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) N = [ S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S ,"
reason = "Pure import/re-export header in src/aioloxone/__init__.py (lines 21-117: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-framing"
pass = "shape"
tokens = "from N . N import N from N . N import N from N . N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N . N import ( N , N , N , N , ) N = [ S , S , S , S , S , S , S , S , S , S ,"
shape = "from N . N import N from N . N import N from N . N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N . N import ( N , N , N , N , ) N = [ S , S , S , S , S , S , S , S , S , S ,"
reason = "Pure import/re-export header in src/aioloxone/protocol/framing.py (lines 32-65: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-tables"
pass = "shape"
tokens = "from N import N from N . N import N , N from N . N import N from N . N . N import N from N . N . N import N , N from N . N . N import N as N N = [ S , S , S , S , S , S , S , S , S , S , S , S ,"
shape = "from N import N from N . N import N , N from N . N import N from N . N . N import N from N . N . N import N , N from N . N . N import N as N N = [ S , S , S , S , S , S , S , S , S , S , S , S ,"
reason = "Pure import/re-export header in src/aioloxone/protocol/tables.py (lines 23-43: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "reexport-header-aioloxone-structure"
pass = "shape"
tokens = "from . N import N , N from . N import ( N , N , N , N , N , N , N , ) from . N import ( N , N , N , N , N , N , N , ) from . N import N , N , N , N , N , N from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from . N import N , N , N from . N import N , N , N , N , N , N N = [ S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S ,"
shape = "from . N import N , N from . N import ( N , N , N , N , N , N , N , ) from . N import ( N , N , N , N , N , N , N , ) from . N import N , N , N , N , N , N from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from . N import N , N , N from . N import N , N , N , N , N , N N = [ S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S , S ,"
reason = "Pure import/re-export header in src/aioloxone/structure/__init__.py (lines 15-102: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "reexport-header-aioloxone-testing"
pass = "shape"
tokens = "from N import N , N from . N import ( N , N , N , N , N , N , N , N , ) from . N import N , N from . N import ( N , N , N , N , N , N , N , N , N , N , ) from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N , N from . N import ( N , N , N , N , N , N , N , N , ) from . N import N , N from . N import ( N , N , N , N , N , N , N , N , N , N , ) from . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
reason = "Pure import/re-export header in src/aioloxone/testing/__init__.py (lines 37-82: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-reads"
pass = "shape"
tokens = "from N import N import N import N from N . N import N from N import N , N import N from N . N import ( N , N , N , N , N , N , ) from N . N import N from N . N . N import N from N . N . N import N from N . N . N import N , N , N , N from N . N import N from N . N . N import N , N from N . N . N import N"
shape = "from N import N import N import N from N . N import N from N import N , N import N from N . N import ( N , N , N , N , N , N , ) from N . N import N from N . N . N import N from N . N . N import N from N . N . N import N , N , N , N from N . N import N from N . N . N import N , N from N . N . N import N"
reason = "Pure import/re-export header in src/aioloxone/transport/reads.py (lines 65-90: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-session"
pass = "shape"
tokens = "from N import N import N import N import N import N import N import N from N import N from N . N import N , N , N from N import N , N from N import N from N import N , N , N , N , N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import ( N , N , N , N , N , N , ) from N . N . N import N from N . N . N import N , N , N , N , N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N , N , N , N from N . N . N import N from N . N import N , N from N . N . N import ( N , N , N , N , N , N , ) from N . N . N import N , N , N , N from N . N . N import N , N , N from N . N . N import ( N , N , N , N , N , ) from N . N . N import N , N from N . N . N import N , N , N , N , N , N"
shape = "from N import N import N import N import N import N import N import N from N import N from N . N import N , N , N from N import N , N from N import N from N import N , N , N , N , N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import ( N , N , N , N , N , N , ) from N . N . N import N from N . N . N import N , N , N , N , N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N , N , N , N from N . N . N import N from N . N import N , N from N . N . N import ( N , N , N , N , N , N , ) from N . N . N import N , N , N , N from N . N . N import N , N , N from N . N . N import ( N , N , N , N , N , ) from N . N . N import N , N from N . N . N import N , N , N , N , N , N"
reason = "Pure import/re-export header in src/aioloxone/transport/session.py (lines 33-137: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_climate"
pass = "shape"
tokens = "from N import N import N import N from N . N import N from N import N , N , N from N import N from N import N from N import N , N , N , N import N from N import N , N from N import N as N from N . N import N from N . N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N , N , N from N . N . N import N from N . N . N import N from N import ( N , N , N , N , N , )"
shape = "from N import N import N import N from N . N import N from N import N , N , N from N import N from N import N from N import N , N , N , N import N from N import N , N from N import N as N from N . N import N from N . N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N , N , N from N . N . N import N from N . N . N import N from N import ( N , N , N , N , N , )"
reason = "Pure import/re-export header in tests/controls/test_climate.py (lines 11-88: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_daytimer"
pass = "shape"
tokens = "from N import N import N import N from N . N import N from N import N , N from N import N , N , N from N import N from N import N , N import N from N import N , N from N import N as N from N . N import N , N from N . N import N from N . N import N as N from N . N . N import N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N from N . N . N import N , N from N . N . N import N from N import ( N , N , N , N , N , )"
shape = "from N import N import N import N from N . N import N from N import N , N from N import N , N , N from N import N from N import N , N import N from N import N , N from N import N as N from N . N import N , N from N . N import N from N . N import N as N from N . N . N import N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N from N . N . N import N , N from N . N . N import N from N import ( N , N , N , N , N , )"
reason = "Pure import/re-export header in tests/controls/test_daytimer.py (lines 17-68: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_energy"
pass = "shape"
tokens = "from N import N import N from N import N , N from N import N import N from N import N from N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N , N from N . N . N import N from N import ( N , N , N , N , )"
shape = "from N import N import N from N import N , N from N import N import N from N import N from N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N , N from N . N . N import N from N import ( N , N , N , N , )"
reason = "Pure import/re-export header in tests/controls/test_energy.py (lines 12-75: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_inputs"
pass = "shape"
tokens = "from N import N import N import N from N . N import N from N import N from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N import N from N import ( N , N , )"
shape = "from N import N import N import N from N . N import N from N import N from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N import N from N import ( N , N , )"
reason = "Pure import/re-export header in tests/controls/test_inputs.py (lines 12-48: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_intercom"
pass = "shape"
tokens = "from N import N import N import N from N import N from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N from N . N import N from N . N . N import N , N from N import ( N , N , N , N , )"
shape = "from N import N import N import N from N import N from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N from N . N import N from N . N . N import N , N from N import ( N , N , N , N , )"
reason = "Pure import/re-export header in tests/controls/test_intercom.py (lines 8-49: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_lighting"
pass = "shape"
tokens = "from N import N import N import N import N from N . N import N , N from N import N from N import N , N , N import N from N import N , N from N import N as N from N . N import N , N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N import N from N import ( N , N , )"
shape = "from N import N import N import N import N from N . N import N , N from N import N from N import N , N , N import N from N import N , N from N import N as N from N . N import N , N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N import N from N import ( N , N , )"
reason = "Pure import/re-export header in tests/controls/test_lighting.py (lines 15-61: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_lighting_classes"
pass = "shape"
tokens = "from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import N from N . N . N import ( N , N , N , N , N , ) from N . N import N from N . N import N from N . N . N import N from N import N"
shape = "from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import N from N . N . N import ( N , N , N , N , N , ) from N . N import N from N . N import N from N . N . N import N from N import N"
reason = "Pure import/re-export header in tests/controls/test_lighting_classes.py (lines 10-32: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_media"
pass = "shape"
tokens = "from N import N import N from N import N from N . N import N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N from N . N . N import N from N import ( N , N , N , N , )"
shape = "from N import N import N from N import N from N . N import N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N from N . N . N import N from N import ( N , N , N , N , )"
reason = "Pure import/re-export header in tests/controls/test_media.py (lines 12-53: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_security"
pass = "shape"
tokens = "from N import N import N as N import N import N from N . N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N from N . N import N from N . N import N from N . N . N import N from N . N . N import N from N import ( N , N , N , N , )"
shape = "from N import N import N as N import N import N from N . N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N from N . N import N from N . N import N from N . N . N import N from N . N . N import N from N import ( N , N , N , N , )"
reason = "Pure import/re-export header in tests/controls/test_security.py (lines 8-67: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_shading"
pass = "shape"
tokens = "from N import N import N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N import N from N . N . N import N from N import ( N , N , N , N , )"
shape = "from N import N import N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N import N from N . N . N import N from N import ( N , N , N , N , )"
reason = "Pure import/re-export header in tests/controls/test_shading.py (lines 9-72: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_system"
pass = "shape"
tokens = "from N import N import N import N from N . N import N from N import N , N from N import N as N from N import N import N from N import N from N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N from N . N . N import N , N , N from N import N , N"
shape = "from N import N import N import N from N . N import N from N import N , N from N import N as N from N import N import N from N import N from N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N from N . N . N import N , N , N from N import N , N"
reason = "Pure import/re-export header in tests/controls/test_system.py (lines 13-56: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_ventilation"
pass = "shape"
tokens = "from N import N import N from N . N import N from N import N , N import N from N import N , N from N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N from N import ( N , N , N , N , N , )"
shape = "from N import N import N from N . N import N from N import N , N import N from N import N , N from N import N as N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import N from N import ( N , N , N , N , N , )"
reason = "Pure import/re-export header in tests/controls/test_ventilation.py (lines 15-50: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_auth"
pass = "shape"
tokens = "from N import N import N from N . N import N , N , N from N import N , N from N import N , N , N from N import N from N import N import N from N import N from N import N as N from N . N import N , N from N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N , N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N from N . N . N import N , N , N , N"
shape = "from N import N import N from N . N import N , N , N from N import N , N from N import N , N , N from N import N from N import N import N from N import N from N import N as N from N . N import N , N from N . N import ( N , N , N , N , N , N , N , N , N , N , ) from N . N import N , N , N , N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N from N . N . N import N , N , N , N"
reason = "Pure import/re-export header in tests/protocol/test_auth.py (lines 37-92: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_commands"
pass = "shape"
tokens = "from N import N import N import N from N . N import N , N from N import N from N import N import N from N import N from N import N as N from N . N import N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N"
shape = "from N import N import N import N from N . N import N , N from N import N from N import N import N from N import N from N import N as N from N . N import N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N"
reason = "Pure import/re-export header in tests/protocol/test_commands.py (lines 17-61: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_crypto"
pass = "shape"
tokens = "from N import N import N import N import N as N import N import N from N . N import N , N from N import N from N import N , N , N from N import N from N import N , N from N . N import N import N from N . N . N import N from N . N . N . N import N , N from N . N . N . N import N as N from N . N . N . N import N , N , N from N import N from N import N as N from N . N import ( N , N , N , N , ) from N . N import N , N from N . N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N import N import N as N import N import N from N . N import N , N from N import N from N import N , N , N from N import N from N import N , N from N . N import N import N from N . N . N import N from N . N . N . N import N , N from N . N . N . N import N as N from N . N . N . N import N , N , N from N import N from N import N as N from N . N import ( N , N , N , N , ) from N . N import N , N from N . N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
reason = "Pure import/re-export header in tests/protocol/test_crypto.py (lines 19-80: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_ll"
pass = "shape"
tokens = "from N import N import N from N . N import N from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N import N as N from N . N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N from N . N import N from N import N from N import N , N import N from N import N from N import N as N from N . N import N from N . N import N as N from N . N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , )"
reason = "Pure import/re-export header in tests/protocol/test_ll.py (lines 10-38: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_tables"
pass = "shape"
tokens = "from N import N import N from N import N from N import N from N import N from N import N from N import N import N from N import N from N import N as N from N . N import N , N from N . N import N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N , N , N"
shape = "from N import N import N from N import N from N import N from N import N from N import N from N import N import N from N import N from N import N as N from N . N import N , N from N . N import N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , ) from N . N . N import N , N , N"
reason = "Pure import/re-export header in tests/protocol/test_tables.py (lines 14-46: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_timebase"
pass = "shape"
tokens = "from N import N import N from N import N , N , N , N from N import N from N import N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N from N import N , N , N , N from N import N from N import N import N from N import N from N import N as N from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , )"
reason = "Pure import/re-export header in tests/protocol/test_timebase.py (lines 8-33: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_gate_inputs"
pass = "shape"
tokens = "from N import N import N import N import N import N from N import N from N import N import N from N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N import N import N import N from N import N from N import N import N from N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
reason = "Pure import/re-export header in tests/r3/test_gate_inputs.py (lines 45-75: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_contract"
pass = "shape"
tokens = "from N import N import N import N import N import N import N from N . N import N , N , N from N import N , N from N import N from N import N , N , N , N , N import N from N import N , N from N import N as N from N . N import N import N from N import N as N from N import N from N import N as N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N import N import N import N import N from N . N import N , N , N from N import N , N from N import N from N import N , N , N , N , N import N from N import N , N from N import N as N from N . N import N import N from N import N as N from N import N from N import N as N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
reason = "Pure import/re-export header in tests/test_contract.py (lines 2-53: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_schema"
pass = "shape"
tokens = "from N import N import N from N import N , N from N import N from N import N import N from N import N , N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N from N import N , N from N import N from N import N import N from N import N , N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , )"
reason = "Pure import/re-export header in tests/test_schema.py (lines 7-39: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_state_and_echo"
pass = "shape"
tokens = "from N import N from N . N import N , N from N . N import N , N , N from N . N import N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from . N import N"
shape = "from N import N from N . N import N , N from N . N import N , N , N from N . N import N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , N , ) from . N import N"
reason = "Pure import/re-export header in tests/testing/test_state_and_echo.py (lines 7-35: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."

[[allow]]
id = "import-header-test_policy"
pass = "shape"
tokens = "from N import N import N import N from N import N from N import N import N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , )"
shape = "from N import N import N import N from N import N from N import N import N from N . N import ( N , N , N , N , N , N , N , N , N , N , N , ) from N . N import N from N . N . N import ( N , N , N , N , N , N , N , N , N , N , N , N , )"
reason = "Pure import/re-export header in tests/transport/test_policy.py (lines 8-46: only import statements, __all__ name entries and comments). An import list states which public names a module uses or re-exports; it carries no logic. Masked as boilerplate by P.1b."
```
