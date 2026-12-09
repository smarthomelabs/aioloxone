r"""Deterministic, best-effort anonymiser for structure files and recorded wire frames.

**A best-effort local tool.** It exists for one person who wants to share a
recording of their own Miniserver by their own choice — with a maintainer,
in a bug report. It lowers what such a recording gives away; it does not
prove that nothing identifying is left, and its output is reviewed by that
person (``scripts/record-checklist.md``) before it leaves their machine.
**A recording of real hardware is never committed to this repository**, not
even anonymised: the corpus is synthetic only (owner decision 2026-12-06).
The known limits are listed at the end of this docstring.

:class:`Anonymiser` rewrites a structure document and the frames recorded
next to it so they keep their *shape* and their internal consistency while
losing their identity (``AGENTS.md`` rule 2 lists what must not leak —
names, rooms, users, serials, MACs, IPs, hostnames, NFC codes):

* **uuids** are remapped through a keyed hash of the seed: one original always
  maps to one replacement, the Loxone ``8-4-4-16`` shape (and the RFC
  ``8-4-4-4-12`` shape) is kept, and the last block's ``ffff`` + MAC layout
  (``…-ffff504f94…``, R4 §2.2 / R8 §3 [O]) keeps its prefix while the MAC part
  is replaced by a synthetic one. A sub-control key ``<uuid>/AI1`` keeps its
  suffix, so it stays attached to its remapped parent;
* **names** (rooms, categories, controls, operating modes, the project, the
  Miniserver, users, locations) become ``<Kind> <hash>`` pseudonyms, and a
  known name is found in any free text in any case, from two characters on;
* **a schema decides what is kept** (WP-P.11c; design note
  ``docs/rework/design/P.11c-anonymiser-schema.md``): the structure file is
  walked by :data:`aioloxone._anonymise_schema.DOCUMENT`, a declarative tree of
  the paths the structure spec describes. A key the tree does not describe is
  *dropped* with its value, at any depth — an unknown section, ``caller``,
  ``mailer``, ``mediaServer``, ``times``, a field nobody documented, a list
  where no list is declared. A value is kept only in its leaf's kind: a uuid
  (remapped), a protocol word from its exact documented set (a control
  ``type``, a category ``type``), a number of its documented shape (integral,
  in range: a rating 0 to 10, restriction bits 0 to 63, a statistic frequency 0 to 12,
  …), a printf format, a unit, a custom icon ``Icons/<uuid>.png``; a name or
  free text becomes a pseudonym. A state-map key stays only when a state
  table of the controls spec lists it for the control's own ``type`` (never
  a command word or a detail field, review P.11c item 1), and any other
  state name becomes a pseudonym. Each accepted binding gets its role from
  its own name on an accepted path; a uuid bound under several names keeps
  the most restrictive one, and a list binding never keeps its values. A control's
  ``details`` block is left out whole (camera and intercom details carry
  ``user``/``pass``);
* **serial and MAC** become a synthetic ``504F94…`` value (the serial is the
  MAC without colons, R4 §2.2 [O], so both map alike); **IPs** become
  documentation addresses (``192.0.2.0/24``); **URLs**, **hostnames**, cloud
  addresses and **e-mail addresses** become ``example.invalid`` names;
  coordinates become ``0`` in ``msInfo``, and **coordinate-like text** (a
  decimal with four or more fraction digits within ±180 whatever its leading
  zeros, a decimal with a degree sign, a latitude/longitude pair judged as a
  pair — one matcher, :func:`_coordinates`, for the rewrite and the check; a
  number with an explicit non-geographic unit such as ``°C`` is a measurement)
  becomes a ``num-`` pseudonym wherever it is written;
* **location values** — the value of every state whose name places the house
  beside the recording date (``globalStates.sunrise``/``sunset``, dawn, dusk,
  the sun's position, day length, noon, ``miniserverTime``, a local clock, a
  time-zone or daylight-saving offset, ``lat``/``lon``, in any spelling and in
  German or Dutch; finding L-M10) — become ``0`` in the value table and a
  pseudonym in the text table. The weather table's forecast is kept (owner
  ruling 2026-12-06);
* **credential states** — the NFC reader's ``lastcode``/``lasttag``/``events``
  and the rest of the one rule set in
  :data:`aioloxone.structure.CREDENTIAL_STATE_RULES` — are *dropped* from
  value and text tables; a state the schema does not document reads ``0`` in
  the value table and a pseudonym in the text table, and a documented state's
  text is kept only when it is a bare number with a short unit or a clock
  time; the value of an auth or secured-details reply becomes the redaction
  marker.

The output is deterministic for a seed: the same input and seed produce
byte-identical output, and every replacement is a function of the original
alone, so two recordings of one house anonymise consistently.

:meth:`Anonymiser.self_check` scans an output for every original it saw,
validates a structure output against the same schema the rewrite used, and
raises :class:`AnonymiserLeakError` — naming only the *kinds* and counts,
never an original. :meth:`Anonymiser.report` gives the same shape of counts.

Known limits (what the review of a recording must still look for):

* a value-table number of a *documented* state is kept as it is — the spec
  gives no range per state, so a coordinate or a code stored in such a state
  survives; only location states by name are zeroed;
* a text that is a short number with an allowed unit or a clock time is kept
  for a documented state — ``51.05`` or a four-digit code with a unit is not
  told apart from a measurement;
* a longitude written with a ``W`` (or ``s``) hemisphere letter and no degree
  sign reads as watts (seconds) and is kept;
* names the structure never defines, postal addresses, licence plates,
  spelled-out e-mail addresses, tokens and base64 blobs inside text that is
  kept (a frame's text, a documented reading) are not recognised;
* the weather table's forecast is kept (owner ruling 2026-12-06);
* URL-like text without ``://`` is caught only in the shapes the patterns
  know (WP-L.5n, review L.5n): a protocol-relative ``//host.example/x`` whose
  first host label holds a letter, a UNC ``\\server\share`` with its share
  (behind the ``\\?\UNC\`` prefix too), and an encoded or half-encoded
  ``%3A%2F%2Fhost``. Not recognised: a single-label ``//printer/jobs``, a
  ``scheme:/host`` written with one slash, a double-encoded
  ``%253A%252F%252F``, a ``\\server`` without a share, a first host label of
  digits only (the ``://`` of ``1://host`` has that shape) and a bare host;
  a value nested in a JSON string inside a JSON string reads its escapes
  doubled and stays, and in a scheme-less ``//user:pw@host`` the e-mail rule
  rewrites the password with the host while the user name before the colon
  survives (review L.5n minor 4);
* the self-check scans for the shapes this module knows and the originals it
  saw; it cannot find what neither describes, and an original shorter than
  three characters — a one-letter host — is not searched for at all, because
  as a needle it reads every documented ``0``.

This module is pure: no I/O, no clock, no logging.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import re
from collections import Counter
from dataclasses import dataclass, replace
from struct import Struct
from typing import TYPE_CHECKING, Any, Final

from aioloxone._anonymise_schema import (
    CONTROL_STATES,
    DOCUMENT,
    EVERY_CONTROL_STATE,
    GLOBAL_STATES,
    MESSAGE_STATES,
    NAMED,
    WEATHER_STATES,
    ArrayOf,
    Either,
    IdMap,
    Leaf,
    NamedMap,
    Node,
    Record,
    Ref,
    StateMap,
    documented_states,
)
from aioloxone.controls import CONTROL_TYPES
from aioloxone.protocol.encoding import (
    encode_daytimer_table,
    encode_header,
    encode_text_table,
    encode_value_table,
    encode_weather_table,
    uuid_to_bytes_le,
)
from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.ll import AUTH_COMMANDS
from aioloxone.protocol.tables import (
    decode_daytimer_records,
    decode_text_records,
    decode_value_records,
    decode_weather_records,
)
from aioloxone.redaction import REDACTION_MARKER, is_personal_field
from aioloxone.structure import CREDENTIAL_STATE_RULES, parse_structure

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Mapping

__all__ = [
    "ANONYMISER_TOOL",
    "ANONYMISER_VERSION",
    "Anonymiser",
    "AnonymiserError",
    "AnonymiserLeakError",
    "MappingReport",
]

#: The ``redaction.tool`` a corpus ``meta.json`` names for this anonymiser.
ANONYMISER_TOOL: Final[str] = "aioloxone.anonymise"
#: Bumped whenever a rule here changes what an output looks like.
ANONYMISER_VERSION: Final[str] = "8"

_HEADER: Final = Struct("<BBBBI")
_HEADER_SIZE: Final[int] = 8
_HEADER_BYTE: Final[int] = 0x03
_ESTIMATED_BIT: Final[int] = 0x01
_UUID_BYTES: Final[int] = 16
#: A known name this long or longer is matched as a whole word, case-insensitively,
#: inside any text; a one-character name only as a whole value (``A`` is also the
#: ampere and the English article, so a word match would read every sentence).
_NAME_SUBSTRING_MIN: Final[int] = 2
#: Any other replaced value is matched as a word from this length on.
_VALUE_SUBSTRING_MIN: Final[int] = 3

#: Every printable uuid shape: the Loxone device form ``8-4-4-16``, RFC 4122
#: ``8-4-4-4-12`` and the kit's ``8-4-4-4-18`` (structure index SR-4.3). The
#: look-around keeps a sub-control suffix (``/AI1``) outside the match.
_UUID: Final = re.compile(
    r"(?<![0-9A-Fa-f-])[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-"
    r"(?:[0-9A-Fa-f]{16}|[0-9A-Fa-f]{4}-[0-9A-Fa-f]{18}|[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12})(?![0-9A-Fa-f-])"
)
#: The Loxone OUI inside a uuid's last block, after its four-digit prefix.
_UUID_MAC_BLOCK: Final = re.compile(r"(?P<prefix>[0-9a-f]{4})(?P<mac>504f94[0-9a-f]{6})")
#: Any ``scheme://host`` form. A one-letter scheme counts and a scheme has no
#: length limit: RFC 3986 §3.1 reads ``scheme = ALPHA *( ALPHA / DIGIT / "+" /
#: "-" / "." )`` without one, so ``z://host`` and a 17-letter scheme are URLs
#: and their host must not survive (WP-L.5l, WP-L.5n). The match is anchored
#: at the start of a run of scheme characters and starts a ``_fake_url``
#: replacement from the whole match, so a URL glued behind a word character
#: (``x_http://host``, whose ``_`` ends the run) and a run that starts with
#: non-letters (``1z://host``) are taken with their glue and their whole
#: rewritten form registered (WP-L.5n). Anchoring is also the linear-time
#: guard: inside one run only the first position is tried, so a long
#: token-like string without ``://`` costs one scan, not one per character
#: (review L.5n B2).
_URL: Final = re.compile(r"(?<![A-Za-z0-9+.-])[0-9+.-]*[A-Za-z][A-Za-z0-9+.-]*://[^\s\"'<>]+")
#: A protocol-relative reference ``//nasbox.home.lan/x``: an authority without a
#: scheme. The first host label must hold a letter — so ``//1.2``, ``//1.2.3``
#: and a bare IPv4 authority stay ordinary comments — and the host must carry
#: a dot, so a lone ``//`` comment, a slash pair glued into a word and a
#: single-label ``//printer/jobs`` stay ordinary text too. The label may start
#: with a digit or an underscore and spell a non-ASCII name (RFC 1123, IDN),
#: and a ``:`` that the ``_URL`` rule did not consume may stand before the
#: ``//``; a colon behind a scheme character is a scheme ``_URL`` has already
#: taken (WP-L.5n, review L.5n minors 1 and 2).
_RELATIVE_URL: Final = re.compile(
    r"(?:(?<![\w:/])|(?<![A-Za-z0-9+.\-]:)(?<=:))//"
    r"(?P<host>(?=[\w-]*[^\W\d])[\w-]+(?:\.[^\s./@?:#%|<>[\]\\\"']+)+)"
)
#: A UNC path ``\\nasbox\share``: a server between two leading backslashes (or
#: behind the ``\\?\UNC\`` and ``\\.\UNC\`` long-path prefixes) and the share's
#: separator, a backslash or a forward slash. The server name must hold a
#: letter — ``\\.\pipe\name`` and a bare IPv4 server are no match, the numeric
#: server is left to the address rule as before — but it may start with a
#: digit and spell a non-ASCII name (IDN); a bare ``\\server`` or a
#: one-backslash Windows path is no match (WP-L.5n, review L.5n minor 1).
_UNC_PATH: Final = re.compile(
    r"(?<![\w\\/])(\\\\)(?:[?.]\\UNC\\)?"
    r"(?P<host>(?=[\w-]*[^\W\d])[\w-]+(?:\.[^\s./@?:#%|<>[\]\\\"']+)*)(?=[\\/])"
)
#: A percent-encoded or half-encoded ``://`` (``http%3A%2F%2Fnasbox``,
#: ``http%3A//nasbox.lan``, ``http:%2F%2Fnasbox.lan``, in either hex case): a
#: URL inside a query parameter. A written ``%3A%2F%2F`` cannot be ordinary
#: text, so no dot is required after it: the whole authority up to the next
#: encoded separator is taken, a single-label host, ``%40`` user info and a
#: ``%3A`` port included; :func:`_encoded_host` keeps the host bare for the
#: replacement (review L.5n M1).
_PERCENT_URL: Final = re.compile(
    r"(?:%3a(?:%2f%2f|//)|:%2f%2f)(?P<host>(?:(?!(?:%2f|%3f|%23))[^\s|&\"'<>])+)",
    re.IGNORECASE,
)
#: The user part of a percent-encoded authority (everything through the last
#: ``%40``) and its port (from the first ``%3A`` on). The user pattern is
#: anchored at the start of the authority: the greedy ``.*`` there already
#: matches from position zero to the last ``%40``, so anchoring changes no
#: output — it stops ``re.sub`` from retrying ``.*`` from every position of a
#: long run that holds no ``%40``, which was quadratic (review L.5n N1). The
#: port pattern needs no anchor: its first match consumes the rest.
_PCT_USERINFO: Final = re.compile(r"(?i:\A.*%40)")
_PCT_PORT: Final = re.compile(r"(?i:%3a.*)")
#: E-mail addresses, Unicode-aware (``jörg@müller.de``): ``\w`` is Unicode on ``str``.
_EMAIL: Final = re.compile(r"(?<![\w.%+-])[\w.%+-]+@[\w-]+(?:\.[\w-]+)+(?![\w-])")
_CLOUD_HOST: Final = re.compile(r"\b(?:[A-Za-z0-9-]+\.)*loxonecloud\.com(?:/[A-Za-z0-9]+)?", re.IGNORECASE)
_SEPARATED_MAC: Final = re.compile(
    r"(?<![0-9A-Fa-f:-])[0-9A-Fa-f]{2}(?P<sep>[:-])(?:[0-9A-Fa-f]{2}(?P=sep)){4}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:-])"
)
#: A bare 12-digit MAC/serial with a Loxone OUI (Gen 2 ``50:4F:94``, Gen 1 ``EE:E0:00`` [I], R4 §2.2).
_BARE_SERIAL: Final = re.compile(r"(?<![0-9A-Fa-f])(?:504[Ff]94|[Ee]{3}000)[0-9A-Fa-f]{6}(?![0-9A-Fa-f])")
#: An IPv4 address; a sentence's full stop after it is not part of it (``cam is 10.9.8.77.``).
_IPV4: Final = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\d|\.\d)")
#: Phone numbers in international form, and long digit runs (account numbers,
#: unformatted phone numbers): a shape rule, not a field list.
#: Phone separators: space (any Unicode space, NBSP and thin space included),
#: ``/``, ``.``, ``-``, the Unicode dashes U+2010-U+2015, and parentheses.
_SEP: Final[str] = r"\s()/.\-\u2010-\u2015"
_PHONE: Final = re.compile(rf"(?<![\w+])\+\d[\d{_SEP}]{{5,}}\d(?!\w)")
_LONG_DIGITS: Final = re.compile(r"(?<![\w-])\d{9,}(?![\w-])")
#: Coordinate-like text (owner ruling 2026-12-06 on review MI-4 of WP-P.11a;
#: one matcher since WP-P.11c, :func:`_coordinates`): a decimal with four or
#: more fraction digits, a decimal with a degree sign, and a pair of decimals
#: with two or more fraction digits each. Leading zeros are read as the number
#: they spell. Each candidate is then held to a latitude/longitude range.
_COORDINATE: Final = re.compile(r"(?<![\w.,])(?P<deg>[-+]?\d+[.,]\d{4,})(?:\s?[NSEWnsew])?(?!\w|[.,]\d)")
_COORDINATE_DEGREES: Final = re.compile(
    r"(?<![\w.,])(?P<deg>[-+]?\d+(?:[.,]\d+)?)\s*°(?!\s*[CFK])"
    r"(?P<min>\s*\d{1,2}(?:[.,]\d+)?\s*['\u2032](?:\s*\d{1,2}(?:[.,]\d+)?\s*[\"\u2033])?)?"
    r"(?:\s*(?P<hemi>[NSEWnsew])(?![A-Za-z]))?"
)
_COORDINATE_PAIR: Final = re.compile(
    r"(?<![\w.,])(?P<lat>[-+]?\d+[.,]\d{2,})(?:\s*[;/]\s*|,\s*|\s+)(?P<lon>[-+]?\d+[.,]\d{2,})(?!\w|[.,]\d)"
)
_COORDINATE_FORMS: Final[tuple[re.Pattern[str], ...]] = (_COORDINATE_PAIR, _COORDINATE_DEGREES, _COORDINATE)
_DECIMAL_MARK: Final = re.compile(r"[.,]")
#: The largest absolute latitude and longitude.
_MAX_LATITUDE: Final[float] = 90.0
_MAX_LONGITUDE: Final[float] = 180.0
#: National phone candidates: digits with space, ``/``, ``.``, ``-`` or
#: parentheses between them (``0475 12 34 56``, ``(03) 123 45 67``,
#: ``0475/12.34.56``, ``0032 475 12 34 56``); :func:`_is_national_phone` decides.
#: A comma is deliberately not a separator: in Belgium it is the decimal mark,
#: so ``0475,1234`` is a number (a measurement), not a phone number.
#: A candidate may also start right after ``:``, ``.`` or ``/`` that follows a
#: letter: ``tel:0475 12 34 56``, ``GSM:…``, ``Tel.…``, ``Anna/…``.
_PHONE_CANDIDATE: Final = re.compile(
    rf"(?:(?<![\w.,/:+@\-\u2010-\u2015])|(?<=[^\W\d_][:./]))\(?\d[\d{_SEP}]*\d(?![\w@])"
)
#: Belgian national register number ``YY.MM.DD-XXX.XX`` (separators optional
#: but at least one): checked *before* the date exemption, which its first
#: three groups would otherwise satisfy.
_NATIONAL_NUMBER: Final = re.compile(
    r"(?<![\w.])(?=[\d. -]{12,15}(?![\w]))\d{2}[. ]?\d{2}[. ]?\d{2}[-. ]\d{3}[. ]?\d{2}(?![\w.]\d)"
)
#: IBAN: a country code, two check digits and 11-30 letters or digits, compact
#: (``BE71096123456769``) or in groups of four (``NL91 ABNA 0417 1643 00``).
_IBAN: Final = re.compile(
    r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}(?:[A-Z0-9]{11,30}|(?: [A-Z0-9]{4}){2,7}(?: [A-Z0-9]{1,3})?)(?![A-Za-z0-9])"
)
#: A MAC of any vendor: Cisco dotted (``a483.e71b.2c3d``) and bare 12 hex
#: digits holding at least one letter and one digit (``A483E71B2C3D``; an
#: all-digit run is a number and the digit-run rule takes it). The
#: colon/dash form is :data:`_SEPARATED_MAC`.
_DOTTED_MAC: Final = re.compile(r"(?<![0-9A-Fa-f.])[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}(?![0-9A-Fa-f.])")
_BARE_MAC: Final = re.compile(
    r"(?<![0-9A-Za-z_-])(?=[0-9A-Fa-f]*[A-Fa-f])(?=[0-9A-Fa-f]*\d)[0-9A-Fa-f]{12}(?![0-9A-Za-z_-])"
)
#: Dates are not phone numbers: ``2026-01-01 00``, ``11.11.2026``, ``11/11/26``.
_DATE_PREFIX: Final = re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}[./]\d{1,2}[./]\d{2,4}(?!\d)")
_PHONE_MIN_DIGITS: Final[int] = 8
_NUMBER_TEXT: Final = re.compile(r"\s*[-+]?\d+(?:[.,]\d+)?\s*")
_PHONE_MIN_GROUPS: Final[int] = 3
#: IPv6 candidates (validated with :mod:`ipaddress` before use).
_IPV6_CANDIDATE: Final = re.compile(r"(?<![\w:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])")
_DOCUMENTATION_V4: Final = ipaddress.ip_network("192.0.2.0/24")
_DOCUMENTATION_V6: Final = ipaddress.ip_network("2001:db8::/32")
#: The unit words a kept text-table value may carry (a measurement, never a name).
_UNITS: Final[tuple[str, ...]] = (
    "°C",
    "°F",
    "°",
    "%",
    "‰",
    "kWh",
    "MWh",
    "Wh",
    "kW",
    "MW",
    "W",
    "VA",
    "var",
    "kV",
    "V",
    "mA",
    "A",
    "Hz",
    "lx",
    "lux",
    "ppm",
    "dB",
    "hPa",
    "mbar",
    "bar",
    "Pa",
    "m³/h",
    "l/h",
    "l/min",
    "km/h",
    "m/s",
    "m²",
    "m³",
    "km",
    "cm",
    "mm",
    "m",
    "l",
    "ml",
    "kg",
    "g",
    "ms",
    "min",
    "s",
    "h",
    "d",
    "K",
    "€",
    "$",
)
#: A value text-table text may keep: a number (an integer of at most three
#: digits unless it carries a unit or a decimal part), optionally one unit; or a
#: clock time. Everything else — a word, a name, a code, an address — goes.
_SAFE_NUMBER: Final = re.compile(
    r"\s*[-+]?(?:(?P<int>\d{1,3})|\d{1,7}(?P<frac>[.,]\d{1,4})?)\s*(?P<unit>"
    + "|".join(re.escape(unit) for unit in sorted(_UNITS, key=len, reverse=True))
    + r")?\s*"
)
_SAFE_TIME: Final = re.compile(r"\s*\d{1,2}:\d{2}(?::\d{2})?\s*")
#: A kept ``msInfo`` field must look like what it is, or it is pseudonymised.
_LANGUAGE_CODE: Final = re.compile(r"[A-Za-z]{2,3}(?:[-_][A-Za-z]{2,4})?")
_VERSION: Final = re.compile(r"\d{1,4}(?:\.\d{1,6}){1,4}")


def _encoded_host(authority: str) -> str:
    """Return the bare host of a percent-encoded authority: no ``%40`` user, no ``%3A`` port."""
    host = _PCT_PORT.sub("", _PCT_USERINFO.sub("", authority))
    return host or authority


def _camel(snake: str) -> str:
    """Spell a rule-set field the way the raw document does: ``serial_nr`` -> ``serialNr``."""
    head, *rest = snake.split("_")
    return head + "".join(part.title() for part in rest)


# What is personal comes from ONE place, the redaction rule set (T-45,
# CG-G10-6): the anonymiser holds no copy of it and asks
# ``redaction.is_personal_field`` at each field. What the structure file may
# hold at each path comes from ONE other place, the schema of
# ``aioloxone._anonymise_schema`` (WP-P.11c), which the rewrite and the
# self-check both read.

#: The rule-set owner a structural section's objects are judged under: a
#: room's, a category's or a control's ``name`` is a project-chosen name
#: (SR-7.5 ``project_names``); any other structural section's objects are
#: judged like controls, the fail-safe reading.
_OWNER_BY_SECTION: Final[Mapping[str, str]] = {
    "rooms": "room",
    "cats": "category",
    "controls": "control",
    "subControls": "control",
    # Optional follow-up 9: a weather field type's ``name`` is a protocol label
    # (``temperature``), not a project-chosen name: an owner the rule set never marks.
    "weatherFieldTypes": "weather_field_type",
}


def _snake(camel: str) -> str:
    """Spell a raw key the way the rule set does: ``serialNr`` -> ``serial_nr``."""
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", camel).lower()


def _user_kind(field: str) -> str:
    """Return the pseudonym kind of a current-user field (every one of them is replaced)."""
    return "User" if is_personal_field("current_user", field) else "Value"


def _ms_info_kind(key: str) -> str:
    """Return the pseudonym label of an ``msInfo`` field: its first word for a marked one (``Project``)."""
    snake = _snake(key)
    if not is_personal_field("ms_info", snake):
        return "Value"
    word = snake.split("_", 1)[0]
    return "Miniserver" if word == "ms" else word.title()


def _national_phones(text: str) -> list[tuple[int, int]]:
    """Return the spans of national phone numbers in ``text`` (IPv4 addresses split a candidate)."""
    spans: list[tuple[int, int]] = []
    for match in _PHONE_CANDIDATE.finditer(text):
        pieces = [(match.start(), match.end())]
        if _IPV4.search(match[0]) is not None:
            pieces, cursor = [], match.start()
            for address in _IPV4.finditer(text, match.start(), match.end()):
                pieces.append((cursor, address.start()))
                cursor = address.end()
            pieces.append((cursor, match.end()))
        for start, end in pieces:
            spans.extend(
                inner.span() for inner in _PHONE_CANDIDATE.finditer(text, start, end) if _is_national_phone(inner[0])
            )
    return spans


def _is_address_field(key: str) -> bool:
    """Return whether a marked ``msInfo`` field holds a URL or host (by the rule set's own spelling)."""
    snake = _snake(key)
    return is_personal_field("ms_info", snake) and (
        snake.endswith("_url") or (snake.endswith("name") and "host" in snake)
    )


def _is_national_phone(candidate: str) -> bool:
    """Decide a :data:`_PHONE_CANDIDATE`: eight digits or more, and a leading 0 or three digit groups."""
    text = candidate.strip()
    if sum(char.isdigit() for char in text) < _PHONE_MIN_DIGITS:
        return False
    if _IPV4.fullmatch(text) is not None or _DATE_PREFIX.match(text) is not None:
        # A national register number starts like a date; _NATIONAL_NUMBER has
        # already replaced it, so a date prefix here really is a date.
        return False
    return text.lstrip("(").startswith("0") or len(re.findall(r"\d+", text)) >= _PHONE_MIN_GROUPS


def _is_version_key(key: str) -> bool:
    """Return whether a field holds a version (``17.2.8.28`` is not an IPv4 address there)."""
    lowered = key.lower()
    return "version" in lowered or "firmware" in lowered


def _is_name_field(section: str, key: str) -> bool:
    """Ask the one rule set whether ``key`` holds a project-chosen name in ``section``."""
    return is_personal_field(_OWNER_BY_SECTION.get(section, "control"), key)


#: The one marked ``msInfo`` field with a serial's shape.
_SERIAL_FIELD: Final[str] = _camel("serial_nr")
#: The sections whose ``name`` fields are learned as house names before any
#: rewrite (so a frame that repeats one is scrubbed), including sections the
#: schema then drops.
_NAME_SECTIONS: Final[frozenset[str]] = frozenset(
    {
        "controls",
        "rooms",
        "cats",
        "globalStates",
        "operatingModes",
        "weatherServer",
        "messageCenter",
        "times",
        "modes",
        "autopilot",
        "roomGroups",
    }
)
#: Values that are protocol words in a *text frame*: only uuids in them change.
_PROTOCOL_VALUE_KEYS: Final[frozenset[str]] = frozenset({"type", "image", "defaultIcon", "icon", "uuidAction"})
#: A uuid value with any suffix: the suffix is then judged by the sub-control suffix rule.
_UUID_SUFFIXED: Final = re.compile(rf"(?:{_UUID.pattern})(?:/[^/\s]{{1,64}})?")
#: A decimal id key: operating modes, weather codes (SR-3.5's canonical form, at most three digits).
_ID_KEY: Final = re.compile(r"-?(?:0|[1-9]\d{0,2})")
#: A sub-control suffix key (SR-4.5: ``AI2``, ``masterValue``).
_SUFFIX_SHAPE: Final = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,31}")
#: An I/O tag as a sub-control suffix (``AI1``, ``AQ2``, ``Q3``; SR-4.5 [O capture shapes]).
_IO_TAG: Final = re.compile(r"[A-Z]{1,4}\d{1,3}")
#: The documented built-in icon names (SR-3.4 calls ``image`` an "icon name"
#: and lists none, so the vocabulary is empty until a documented list exists;
#: design note P.11c §5).
_BUILTIN_ICONS: Final[frozenset[str]] = frozenset()
#: The one custom-icon form kept: exactly ``Icons/<uuid>.png`` (review P.11b item 3).
_CUSTOM_ICON: Final = re.compile(rf"Icons/(?:{_UUID.pattern})\.png")
#: The documented weather quantities, lower-cased without separators: the
#: weather-table entry fields (protocol §5.4 [D v16 p. 22-23]) and the
#: ``weatherServer.format`` keys (SR-3.10 [D]). A weather field ``name`` is kept
#: only when it spells one of them (``temperature``, ``Wind Speed``).
_WEATHER_QUANTITIES: Final[frozenset[str]] = frozenset(
    {
        "timestamp",
        "weathertype",
        "winddirection",
        "solarradiation",
        "relativehumidity",
        "temperature",
        "perceivedtemperature",
        "dewpoint",
        "precipitation",
        "windspeed",
        "barometricpressure",
    }
)
_LABEL_SEPARATORS: Final = re.compile(r"[\s_-]")
_HEX_COLOR: Final = re.compile(r"#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?")
#: The ``lastModified`` timestamp (SR-1.9).
_TIMESTAMP: Final = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}")
#: One printf conversion with bounded flags, width and precision (review P.11c
#: item 5: an unbounded width carried an eleven-digit run), or the ``%%`` escape.
_PRINTF: Final = re.compile(r"%%|%[-+ #0]{0,4}\d{0,2}(?:\.\d{1,2})?[diouxXeEfgGs]")
_UNIT: Final[str] = "(?:" + "|".join(re.escape(unit) for unit in sorted(_UNITS, key=len, reverse=True)) + ")"
#: A unit, or units joined by ``/`` (``l/m²/h``).
_UNIT_TEXT: Final = re.compile(rf"\s*{_UNIT}(?:/{_UNIT})*\s*")
#: An explicit non-geographic unit after a number: the number is a measurement,
#: not a coordinate (``21.5432 °C``; review P.11b item 6). The bare degree sign is geographic.
_MEASUREMENT_UNIT: Final = re.compile(
    r"\s*(?:"
    + "|".join(re.escape(unit) for unit in sorted(_UNITS, key=len, reverse=True) if unit != "°")
    + r")(?![A-Za-z])"
)
#: Sections whose map *values* are names (``{"0": "Holiday"}``).
_NAME_MAP_SECTIONS: Final[frozenset[str]] = frozenset({"operatingModes"})
#: The section a name sits in decides its pseudonym's kind (labels only).
_KIND_BY_SECTION: Final[Mapping[str, str]] = {
    "rooms": "Room",
    "cats": "Category",
    "controls": "Control",
    "subControls": "Control",
    "currentUser": "User",
    "operatingModes": "Mode",
}
#: Text states whose every value is free text a person typed or a device
#: reported (codes, a history, an address): pseudonymised whole, whatever it looks like.
_FREE_TEXT_STATES: Final[Mapping[str, frozenset[str]]] = {
    "nfccodetouch": frozenset({"codes", "history"}),
    "intercomv2": frozenset({"address"}),
    "intercom": frozenset({"address"}),
    "textinput": frozenset({"text"}),
}
#: Reply command words whose value is a credential or a secret detail. The
#: auth words are the protocol's own set; the two others carry secured details
#: and a visualisation-password check.
_SECRET_WORDS: Final[frozenset[str]] = frozenset(AUTH_COMMANDS) | frozenset({"secureddetails", "checkuservisupwd"})
#: The encrypted-command wrappers: everything after them is ciphertext.
_CIPHER_WRAPPERS: Final[tuple[str, ...]] = ("/enc/", "/fenc/")
#: Never personal: the nil uuid and the special-purpose IPv4 addresses.
_NIL_HEX: Final[str] = "0" * 32
_PUBLIC_IPS: Final[frozenset[str]] = frozenset({"0.0.0.0", "255.255.255.255"})  # noqa: S104 - matched, never bound
_LOOPBACK_PREFIX: Final[str] = "127."
#: State names whose *values*, read beside the recording date, place the house
#: (finding L-M10): sunrise and sunset give latitude by day length and
#: longitude by solar noon; dawn, dusk, the sun's position, the day's length,
#: noon, the Miniserver's local clock and any time-zone or daylight-saving
#: offset do the same. ``globalStates.sunrise`` and ``sunset`` are documented
#: members (structure SR-3.3 [D]); the rest are a fail-safe name rule [policy].
#: The rule reads the name lower-cased with ``_``, ``-`` and spaces removed
#: (``sun_rise``, ``sunRiseTime``, ``dayLength``), and knows the German and
#: Dutch words a project may use for the same states (``sonnenaufgang``,
#: ``zonsondergang``, ``zeitzone``, ``tijdzone``, ``zomertijd``; reviews MI-3
#: of WP-P.11a and item 7 of P.11b: ``solarMidday``, ``sunTransit``, ``sunAlt``).
_LOCATION_STATE: Final = re.compile(
    r"sunrise|sunset|sun(?:pos|height|angle|alt|transit)|dawn|dusk|twilight|azimuth|elevation|altitude|latitude"
    r"|longitude|noon|midday|transit|daylength|daylight|localtime|timezone|(?:utc|gmt|dst|tz)offset|miniservertime"
    r"|sonnenaufgang|sonnenuntergang|sonnenstand|dammerung|daemmerung|tageslange|tageslaenge|ortszeit|zeitzone"
    r"|sommerzeit|winterzeit|zeitverschiebung|mittag"
    r"|zonsopgang|zonsondergang|zonnestand|schemering|daglengte|middaguur|tijdzone|zomertijd|wintertijd"
)
#: A camel-case word of a state name that is a coordinate by itself (``lat``,
#: ``geoLat``, ``LON``), read whole so ``isLatched`` or ``longPress`` stay ordinary.
_LOCATION_WORDS: Final[frozenset[str]] = frozenset({"lat", "lon", "lng"})
_NAME_SEPARATORS: Final = re.compile(r"[\s_-]")


def _is_location_state(name: str) -> bool:
    """Return whether a state name places the house (:data:`_LOCATION_STATE`, :data:`_LOCATION_WORDS`)."""
    compact = _NAME_SEPARATORS.sub("", name).casefold().replace("ä", "a")
    if _LOCATION_STATE.search(compact) is not None:
        return True
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", _NAME_SEPARATORS.sub(" ", name)).casefold().split()
    return any(word in _LOCATION_WORDS for word in words)


#: The event tables whose values belong to a state the schema classifies (WP-P.11c §3).
_EVENT_TABLES: Final[frozenset[int]] = frozenset({MessageType.VALUE_TABLE, MessageType.TEXT_TABLE})


#: The table decoders the self-check reads a binary frame with.
_DECODERS: Final[Mapping[int, Callable[[bytes], tuple[list[Any], list[Any]]]]] = {
    MessageType.VALUE_TABLE: decode_value_records,
    MessageType.TEXT_TABLE: decode_text_records,
    MessageType.DAYTIMER_TABLE: decode_daytimer_records,
    MessageType.WEATHER_TABLE: decode_weather_records,
}


class AnonymiserError(ValueError):
    """An input cannot be anonymised safely (a truncated table, a file frame, a bad uuid)."""


class AnonymiserLeakError(AnonymiserError):
    """The self-check found an original value in an output.

    The message names only the kinds and the number of hits — never an
    original — so the error itself is safe to print and to log.
    """

    def __init__(self, hits: Mapping[str, int]) -> None:
        """Store the counts per kind and build the message from them."""
        self.hits = dict(sorted(hits.items()))
        detail = ", ".join(f"{count} {kind}" for kind, count in self.hits.items())
        super().__init__(f"anonymiser self-check failed: original values survived ({detail})")


@dataclass(frozen=True, slots=True)
class MappingReport:
    """What the anonymiser replaced: counts only, never an original value.

    Attributes:
        counts: Replacement or drop counts per kind (``uuids`` counts distinct
            originals; the others count rewritten occurrences).
    """

    counts: Mapping[str, int]

    def as_dict(self) -> dict[str, int]:
        """Return the counts as a plain, sorted dict."""
        return dict(sorted(self.counts.items()))

    def summary(self) -> str:
        """Return one line of ``kind=count`` pairs (for a log line or a ``meta.json`` note)."""
        return ", ".join(f"{kind}={count}" for kind, count in self.as_dict().items()) or "nothing replaced"


def _seed_key(seed: int | str | bytes) -> bytes:
    """Turn any seed into the HMAC key (typed, so ``1`` and ``"1"`` differ)."""
    if isinstance(seed, bytes):
        material = b"bytes:" + seed
    elif isinstance(seed, int):
        material = b"int:" + str(seed).encode()
    else:
        material = b"str:" + seed.encode()
    return hashlib.sha256(b"aioloxone-anonymise-v" + ANONYMISER_VERSION.encode() + b"\x00" + material).digest()


def _split_like(hex_digits: str, template: str) -> str:
    """Lay ``hex_digits`` out in the dash pattern of ``template``."""
    out: list[str] = []
    position = 0
    for group in template.split("-"):
        out.append(hex_digits[position : position + len(group)])
        position += len(group)
    return "-".join(out)


def _whole_words(words: Iterable[str]) -> re.Pattern[str] | None:
    """Return one pattern matching any of ``words`` as a whole word, ignoring case."""
    alternatives = "|".join(re.escape(word) for word in words)
    return re.compile(rf"(?<!\w)(?:{alternatives})(?!\w)", re.IGNORECASE) if alternatives else None


def _url_host(url: str) -> str:
    """Return the host of a ``scheme://host`` string, without user, port, path, query or fragment.

    Only this part of the URL is a name that can appear elsewhere, so only this
    part becomes an original to hunt for (WP-L.5l). A bracketed IPv6 literal is
    returned without its brackets, and its port is not read as one. An
    authority with more than one colon and no brackets is an IPv6 literal
    written without them (not a legal RFC 3986 authority): the digits before
    its first colon are a hextet, not a host, so the literal is returned whole.
    A trailing root dot is not part of the name either: ``nas.example.lan.``
    and ``nas.example.lan`` are one host, so the dot must not defeat the needle.
    """
    authority = re.split(r"[/?#]", url.split("://", 1)[1], maxsplit=1)[0]
    host = authority.rsplit("@", 1)[-1]
    if host.startswith("["):
        return host[1:].split("]", 1)[0]
    if host.count(":") > 1:
        return host
    return host.split(":", 1)[0].rstrip(".")


def _is_format(text: str) -> bool:
    """Return whether ``text`` is a printf format with at most a unit beside it (``%.1f°C``)."""
    conversions = [found for found in _PRINTF.findall(text) if found != "%%"]
    if len(conversions) != 1:
        return False  # exactly one supported conversion; anything else is text
    rest = _PRINTF.sub("", text)
    return not rest.strip() or _UNIT_TEXT.fullmatch(rest) is not None


def _is_unit(text: str) -> bool:
    """Return whether ``text`` is a unit (``°C``, ``km/h``, ``l/m²/h``) with no padding."""
    return _UNIT_TEXT.fullmatch(text) is not None and text.strip() == text


def _is_icon(text: str) -> bool:
    """Return whether ``text`` is a documented built-in icon or exactly a custom ``Icons/<uuid>.png``."""
    return text in _BUILTIN_ICONS or _CUSTOM_ICON.fullmatch(text) is not None


def _is_control_type(text: str) -> bool:
    """Return whether ``text`` is a control type the controls spec documents or the registry knows, or empty.

    An empty type means "do not visualise" (SR-3.9 [D]). A known type is kept
    even when a project also uses the word as a name (``Dimmer``).
    """
    return not text or text in CONTROL_TYPES or text in CONTROL_STATES


def _is_weather_label(text: str) -> bool:
    return len(text) <= 64 and _LABEL_SEPARATORS.sub("", text).casefold() in _WEATHER_QUANTITIES  # noqa: PLR2004


def _in_shape(node: Leaf, value: object) -> bool:
    """Return whether ``value`` is a JSON number of the leaf's documented shape (integral, in range)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    if not node.low <= value <= node.high:  # a NaN is in no range; a huge int never meets a float
        return False
    return not node.integral or isinstance(value, int) or value.is_integer()


def _personal_verdict(key: str, value: object) -> str:
    """Judge a marked ``msInfo`` field: a coordinate becomes ``0``, the serial and the addresses their fakes.

    A marked number (latitude, longitude, altitude) — delivered as a number or
    as numeric text — becomes ``0``; the serial a synthetic one; a URL or host
    field an ``example.invalid`` address; every other marked text a pseudonym.
    """
    if isinstance(value, bool):
        return "drop"
    if isinstance(value, int | float) or (isinstance(value, str) and _NUMBER_TEXT.fullmatch(value)):
        return "zero"
    if not isinstance(value, str):
        return "drop"
    if key == _SERIAL_FIELD:
        return "serial"
    return "address" if _is_address_field(key) else "pseudonym"


def _resolve(node: Node, value: object) -> Node | None:
    """Follow a :class:`Ref`, and pick the :class:`Either` option of the value's JSON type (or none)."""
    if isinstance(node, Ref):
        node = NAMED[node.name]
    if isinstance(node, Either):
        return next((option for option in node.options if _accepts(option, value)), None)
    return node


def _accepts(node: Node, value: object) -> bool:
    """Return whether ``value`` has the JSON type an :class:`Either` option describes."""
    if isinstance(node, Leaf):
        if node.kind == "number":
            return isinstance(value, int | float) and not isinstance(value, bool)
        if node.kind == "bool":
            return isinstance(value, bool)
        return isinstance(value, str)
    if isinstance(node, ArrayOf):
        return isinstance(value, list)
    return isinstance(value, dict)


#: Leaf kinds whose string is never kept as it is.
_ALWAYS: Final[Mapping[str, str]] = {
    "name": "pseudonym",
    "text": "pseudonym",
    "serial": "serial",
    "address": "address",
}
#: Leaf kinds where the redaction hook writes its marker: names, marked personal fields, the user uuid.
_MARKED: Final[frozenset[str]] = frozenset({"name", "personal", "text", "serial", "address", "uuid"})
#: Leaf kinds kept when the string has its own shape; anything else is pseudonymised.
_SHAPES: Final[Mapping[str, Callable[[str], bool]]] = {
    "format": _is_format,
    "unit": _is_unit,
    "weather_label": _is_weather_label,
}
#: Shapes that a project name cannot spoil (a type, a code, a timestamp, a version).
_PLAIN_SHAPES: Final[Mapping[str, Callable[[str], bool]]] = {
    "control_type": _is_control_type,
    "timestamp": lambda text: _TIMESTAMP.fullmatch(text) is not None,
    "language": lambda text: _LANGUAGE_CODE.fullmatch(text) is not None,
}
#: The fixed state-name vocabularies of the schema's non-control state maps.
_STATE_VOCABULARIES: Final[Mapping[str, frozenset[str]]] = {
    "global": GLOBAL_STATES,
    "message": MESSAGE_STATES,
    "weather": WEATHER_STATES,
}


def _safe_state_text(text: str) -> bool:
    """Return whether a text-table value is a measurement that may be kept verbatim."""
    if not text.strip():
        return True
    if _SAFE_TIME.fullmatch(text) is not None:
        return True
    number = _SAFE_NUMBER.fullmatch(text)
    # A bare integer of four or more digits (a code, a PIN, a year) is not kept.
    return number is not None and (number["int"] is not None or number["frac"] is not None or bool(number["unit"]))


def _number_value(text: str) -> float:
    """Read a decimal with a point or a comma and any leading zeros (``0013,1275`` is 13.1275)."""
    return float(text.replace(",", "."))


def _is_measurement(text: str, end: int) -> bool:
    """Return whether the number ending at ``end`` carries an explicit non-geographic unit (``°C``, ``%``)."""
    return _MEASUREMENT_UNIT.match(text, end) is not None


def _coordinate_span(match: re.Match[str]) -> bool:
    """Decide one candidate of :data:`_COORDINATE_FORMS` (the one coordinate rule; WP-P.11c §4)."""
    text = match.string
    if match.re is _COORDINATE_PAIR:
        lat, lon = _number_value(match["lat"]), _number_value(match["lon"])
        if _is_measurement(text, match.end()) or abs(lat) > _MAX_LATITUDE or abs(lon) > _MAX_LONGITUDE:
            return False
        return not (lat.is_integer() and lon.is_integer())  # judged as a pair: one round part does not exempt it
    value = abs(_number_value(match["deg"]))
    if value > _MAX_LONGITUDE:
        return False
    if match.re is _COORDINATE_DEGREES:
        # The written token decides (review P.11c item 3): ``51.00°`` is a decimal
        # degree although its value is whole; only a bare whole ``45°`` is an angle.
        written = _DECIMAL_MARK.search(match["deg"]) is not None
        return written or not value.is_integer() or bool(match["min"]) or bool(match["hemi"])
    # A unit right after the digits wins over a hemisphere letter (review P.11c
    # item 7): ``21.5432 W`` is watts, ``21.5432 s`` seconds.
    return not value.is_integer() and not _is_measurement(text, match.end("deg"))


def _coordinates(text: str) -> list[tuple[int, int]]:
    """Return the spans of coordinate-like text: pairs, then degree forms, then long decimals.

    The one matcher the rewrite and the self-check share (review P.11b item 4):
    any leading zeros, point or comma decimals, degree signs with minutes,
    seconds or a hemisphere, and a pair judged as a pair; a number with an
    explicit non-geographic unit is a measurement (review P.11b item 6).
    """
    spans: list[tuple[int, int]] = []
    for pattern in _COORDINATE_FORMS:
        for match in pattern.finditer(text):
            start, end = match.span()
            if _coordinate_span(match) and all(end <= left or start >= right for left, right in spans):
                spans.append((start, end))
    return sorted(spans)


def _is_ipv4_shaped(text: str) -> bool:
    """Return whether ``text`` reads as an IPv4 address (four dotted numbers of at most 255)."""
    return _IPV4.fullmatch(text) is not None and all(int(octet) <= 255 for octet in text.split("."))  # noqa: PLR2004


def _is_private_ipv4(text: str) -> bool:
    """Return whether an IPv4-shaped string is a real address that is not a documentation one."""
    try:
        address = ipaddress.IPv4Address(text)
    except ValueError:
        return False
    return not (
        address in _DOCUMENTATION_V4 or address.is_loopback or address.is_unspecified or text == "255.255.255.255"
    )


def _is_private_ipv6(text: str) -> bool:
    """Return whether an IPv6-shaped string is a real address that is not a documentation one."""
    try:
        address = ipaddress.IPv6Address(text)
    except ValueError:
        return False
    return not (address in _DOCUMENTATION_V6 or address.is_loopback or address.is_unspecified)


def _role_names(rules: Mapping[str, frozenset[str]], control_type: str) -> frozenset[str]:
    """Return the lower-cased state names a per-type rule set lists for ``control_type`` (any case)."""
    lowered = control_type.lower()
    return frozenset(name.lower() for kind, names in rules.items() if kind.lower() == lowered for name in names)


def _remap_keys(anonymiser: Anonymiser, text: str) -> str:
    """Remap the uuids inside a key or a protocol value and change nothing else."""
    return _UUID.sub(lambda match: anonymiser.uuid(match[0]), text)


class Anonymiser:
    """Deterministic anonymiser for one house's structure and frames.

    Feed the structure first (:meth:`structure`): it learns the names, the
    serial and the credential states, so later frames are scrubbed of every
    name the house uses. Then pass each frame through :meth:`frame`, and
    finally hand every output to :meth:`self_check` before anything is
    written.

    Args:
        seed: The secret that keys every replacement. The same seed gives the
            same output; a different seed gives unrelated replacements. It is
            never written anywhere by this class.
        firmware: The firmware version text the session's probe reported, the
            one version an IPv4-shaped version field may keep (review P.11c
            item 9). Without it every IPv4-shaped version is pseudonymised.
    """

    def __init__(self, seed: int | str | bytes, *, firmware: str | None = None) -> None:
        """Key the replacements; nothing has been seen yet."""
        self._key = _seed_key(seed)
        self._firmware = firmware or None
        self._uuids: dict[str, str] = {}
        self._originals: dict[str, set[str]] = {
            kind: set() for kind in ("name", "serial", "mac", "ip", "url", "email", "host", "uuid", "number")
        }
        self._pseudonyms: set[str] = set()
        #: The state roles of the original uuids, classified on the paths the schema
        #: accepts (review P.11c items 2 and 8). A uuid bound under several names takes
        #: the most restrictive role: credential (dropped), location (zeroed), free
        #: text or list-bound (never kept), and only then documented reading (kept).
        self._credentials: set[str] = set()
        self._location: set[str] = set()
        #: Original uuids of documented states (WP-P.11c §3): their event-table values are kept.
        self._readings: set[str] = set()
        self._free_text: set[str] = set()
        #: Uuids reached through a tolerated list reference (SR-1.2): never a reading.
        self._listed: set[str] = set()
        self._vocabulary: set[str] = set()
        self._counts: Counter[str] = Counter()
        self._name_pattern: re.Pattern[str] | None = None
        self._name_map: dict[str, str] = {}
        #: Original name -> the pseudonym the structure pass chose (its kind is the section's).
        self._structure_names: dict[str, str] = {}

    # ------------------------------------------------------------------ public

    def uuid(self, value: str) -> str:
        """Return the replacement of one uuid, keeping its shape and a sub-control suffix.

        Args:
            value: A uuid in the device, RFC or kit shape, optionally followed by
                ``/<suffix>`` (a sub-control key such as ``<uuid>/AI1``).

        Returns:
            The remapped uuid in the same shape, lower-cased, with the suffix
            unchanged. The nil uuid maps to itself.

        Raises:
            AnonymiserError: ``value`` does not start with a uuid.
        """
        head, slash, suffix = value.partition("/")
        if _UUID.fullmatch(head) is None:
            message = "not a uuid"
            raise AnonymiserError(message)
        return self._map_uuid(head) + slash + suffix

    def structure(self, document: Mapping[str, Any]) -> dict[str, Any]:
        """Return an anonymised copy of a structure document (``LoxAPP3.json`` shape).

        The input is never mutated. Learns the house's names, serial and
        credential states for :meth:`frame` and :meth:`self_check`.

        Args:
            document: The structure document as loaded from JSON.

        Returns:
            The anonymised document: only the paths the structure schema
            describes (:data:`aioloxone._anonymise_schema.DOCUMENT`), each value
            only in its documented kind — uuids remapped, names and free text
            pseudonymised, an off-shape number dropped. An undocumented state
            name becomes a pseudonym; every other undescribed key is dropped
            with its value, at any depth; a control's ``details`` block is left
            out.
        """
        index = parse_structure(document).index
        self._credentials = {uuid.lower() for uuid in index.credential_state_uuids}
        self._free_text = {
            uuid.lower()
            for uuid, (control, state) in index.state_owners.items()
            if state.lower() in _FREE_TEXT_STATES.get(control.type.lower(), frozenset())
        }
        self._location, self._readings, self._listed = set(), set(), set()
        self._collect(document)
        self._compile_names()
        result = self._rewrite_document(document)
        self._readings -= self._credentials | self._free_text | self._listed | self._location
        self._learn_vocabulary(result)
        return result

    def frame(self, frame: bytes | str) -> bytes | str:
        """Return an anonymised copy of one recorded frame.

        Args:
            frame: A websocket text message (``str``), or one *logical* binary
                frame — the 8-byte header followed by its payload, the corpus
                form (``docs/corpus.md``).

        Returns:
            The same kind of frame. Table records of credential states are
            dropped and the header length follows; uuids are remapped; free
            text is scrubbed; an auth or secured-details reply value becomes
            the redaction marker.

        Raises:
            AnonymiserError: the frame is a file, a truncated or malformed
                table, or not a Loxone binary frame — nothing that cannot be
                rewritten record by record is ever passed through.
        """
        self._counts["frames"] += 1
        if isinstance(frame, str):
            return self._text_message(frame)
        return self._binary_frame(frame)

    def report(self) -> MappingReport:
        """Return the replacement counts (never an original value)."""
        counts = Counter(self._counts)
        counts["uuids"] = len(self._uuids)
        return MappingReport(counts={kind: count for kind, count in counts.items() if count})

    def self_check(self, *outputs: object, structure: Mapping[str, Any] | str | None = None) -> None:
        """Scan outputs for any original this anonymiser saw; raise when one survived.

        Accepted outputs: JSON-like data (mappings, lists, strings, numbers), a
        text frame (``str``) and a logical binary frame (``bytes``). A JSON
        value under a name key must be a pseudonym, the redaction marker, a
        uuid or empty; every other string is searched for original names (in
        any case), serials, MACs, IPs, URLs, hostnames, e-mail addresses and
        uuids. A mapping that carries a documented top-level section is
        validated against the schema the rewrite used: a key the schema does
        not describe, a value off its kind, an undocumented state name that is
        not a pseudonym, or a control's ``details`` block, is a leak. A binary
        frame is decoded record by record, its uuids checked in both printable
        and wire byte order; a credential state's record is a leak by itself,
        and so is a location state's value, or an undocumented state's, other
        than ``0`` or a pseudonym.

        Args:
            *outputs: Every other output (frames, ``meta.json``, any JSON data).
            structure: The structure output, as data or as its JSON text. It is
                always validated against the schema from its decoded root,
                whatever sections it carries (review P.11c item 6): an object
                with no documented section at all is a leak, not a pass.

        Raises:
            AnonymiserLeakError: at least one original survived; the message
                carries kinds and counts only.
        """
        hits: Counter[str] = Counter()
        vocabulary = set(self._vocabulary)
        root: object = json.loads(structure) if isinstance(structure, str) else structure
        everything = (*outputs, root) if structure is not None else outputs
        for output in everything:
            self._learn_vocabulary(output, into=vocabulary)
        for output in outputs:
            self._check_output(output, hits, vocabulary)
        if structure is not None:
            self._check_json(root, hits, vocabulary, key="")
            if isinstance(root, dict):
                self._walk(DOCUMENT, root, control_type="", hits=hits)
            else:
                hits["unreviewed_value"] += 1
        if hits:
            raise AnonymiserLeakError(hits)

    # ------------------------------------------------------------------ replacements

    def _digest(self, kind: str, value: str) -> str:
        return hmac.new(self._key, f"{kind}\x00{value}".encode(), hashlib.sha256).hexdigest()

    def _keep(self, pseudonym: str) -> str:
        self._pseudonyms.add(pseudonym)
        return pseudonym

    def _map_uuid(self, original: str) -> str:
        lower = original.lower()
        mapped = self._uuids.get(lower)
        if mapped is not None:
            return mapped
        if lower in self._pseudonyms:
            return lower
        hex_digits = lower.replace("-", "")
        if hex_digits == _NIL_HEX:
            return lower
        digest = self._digest("uuid", hex_digits)
        replacement = digest[: len(hex_digits)]
        if len(hex_digits) == 32:  # noqa: PLR2004 - the device and RFC shapes: 16 bytes
            block = _UUID_MAC_BLOCK.fullmatch(hex_digits[16:])
            if block is not None:
                prefix = block["prefix"] if block["prefix"] == "ffff" else digest[16:20]
                replacement = digest[:16] + prefix + self._fake_mac_hex(block["mac"])
        mapped = _split_like(replacement, lower)
        if mapped in self._pseudonyms or mapped in self._uuids:  # pragma: no cover - a 64-bit collision
            message = "uuid remapping collided; choose another seed"
            raise AnonymiserError(message)
        self._uuids[lower] = mapped
        self._originals["uuid"].add(lower)
        return self._keep(mapped)

    def _fake_mac_hex(self, mac12: str) -> str:
        """Return a synthetic ``504f94xxxxxx`` for a 12-hex-digit MAC (lower case)."""
        lower = mac12.lower()
        fake = "504f94" + self._digest("mac", lower)[:6]
        if lower != fake:
            self._originals["mac"].add(lower)
        self._pseudonyms.update({fake, fake.upper()})
        return fake

    def _fake_serial(self, original: str) -> str:
        if original in self._pseudonyms or not original:
            return original
        hex_digits = re.sub(r"[^0-9A-Fa-f]", "", original)
        self._counts["serials"] += 1
        self._originals["serial"].add(original)
        if len(hex_digits) == 12:  # noqa: PLR2004 - a MAC-shaped serial
            fake = self._fake_mac_hex(hex_digits)
        else:
            fake = "504f94" + self._digest("serial", original)[:6]
        return self._keep(fake.upper() if original.upper() == original else fake)

    def _fake_separated_mac(self, match: re.Match[str]) -> str:
        original = match.group(0)
        if original in self._pseudonyms:
            return original
        self._counts["macs"] += 1
        fake = self._fake_mac_hex(re.sub(r"[:-]", "", original))
        if original.upper() == original:
            fake = fake.upper()
        pairs = [fake[i : i + 2] for i in range(0, 12, 2)]
        return self._keep(match["sep"].join(pairs))

    def _fake_ip(self, original: str) -> str:
        octets = original.split(".")
        if (
            original in self._pseudonyms
            or original in _PUBLIC_IPS
            or original.startswith(_LOOPBACK_PREFIX)
            or any(int(octet) > 255 for octet in octets)  # noqa: PLR2004 - not an address at all
        ):
            return original
        self._counts["ips"] += 1
        self._originals["ip"].add(original)
        return self._keep(f"192.0.2.{int(self._digest('ip', original)[:4], 16) % 254 + 1}")

    def _fake_url(self, original: str) -> str:
        if original in self._pseudonyms:
            return original
        scheme = original.split("://", 1)[0].lower()
        self._counts["urls"] += 1
        self._originals["url"].add(original)
        host = _url_host(original)
        if host and _IPV4.fullmatch(host) is None:
            self._originals["host"].add(host)
        elif host:
            self._fake_ip(host)
        return self._keep(f"{scheme}://host-{self._digest('url', original)[:6]}.example.invalid")

    def _fake_embedded_host(self, match: re.Match[str]) -> str:
        """Replace the host inside a URL-like form that carries no scheme of its own.

        The whole rewritten form is kept as a pseudonym, like :meth:`_fake_url`
        keeps a whole URL, so the schema check accepts the value the rewrite
        wrote (``_settled``) while the host alone stays a needle. A percent-
        encoded authority is replaced whole — its ``%40`` user and ``%3A``
        port go with it — and both the authority as written and the bare host
        remain needles (review L.5n M1).
        """
        whole = match.group(0)
        start, end = match.span("host")
        host = match["host"]
        if host in self._pseudonyms:
            return whole
        plain = _encoded_host(host)
        if plain != host:
            self._originals["host"].add(host)
        replaced = whole[: start - match.start()] + self._fake_host(plain) + whole[end - match.start() :]
        return self._keep(replaced) if replaced != whole else whole

    def _fake_host(self, original: str) -> str:
        if original in self._pseudonyms or not original:
            return original
        self._counts["hosts"] += 1
        self._originals["host"].add(original)
        return self._keep(f"host-{self._digest('host', original)[:6]}.example.invalid")

    def _fake_email(self, original: str) -> str:
        if original in self._pseudonyms:
            return original
        self._counts["emails"] += 1
        self._originals["email"].add(original)
        return self._keep(f"user-{self._digest('email', original)[:6]}@example.invalid")

    def _fake_name(self, kind: str, original: str) -> str:
        if not original.strip() or original in self._pseudonyms or original == REDACTION_MARKER:
            return original
        if _UUID.fullmatch(original) is not None:
            return self._map_uuid(original)
        self._counts["names"] += 1
        self._originals["name"].add(original)
        return self._keep(f"{kind} {self._digest('name', original)[:6]}")

    # ------------------------------------------------------------------ text scrubbing

    def scrub_text(self, text: str, *, version: bool = False) -> str:
        """Scrub one free-text string: uuids, URLs, e-mails, hosts, MACs, serials, phones, coordinates, names.

        Uuids are remapped first and every other rule runs only on the text
        between them, so a uuid's hex digits are never read as a MAC, a serial or
        a digit run. Known names are matched as whole words only, so a room
        called ``Light`` never rewrites ``LightControllerV2``.

        Args:
            text: Any string from a structure or a frame.
            version: The string is a version number (``17.2.8.28`` looks like an
                IPv4 address), so the IP rule is skipped.

        Returns:
            The scrubbed string.
        """
        if not text or text in self._pseudonyms:
            return text
        out: list[str] = []
        position = 0
        for match in _UUID.finditer(text):
            out.extend((self._scrub_segment(text[position : match.start()], version=version), self._map_uuid(match[0])))
            position = match.end()
        out.append(self._scrub_segment(text[position:], version=version))
        return "".join(out)

    def _scrub_segment(self, text: str, *, version: bool) -> str:
        if not text:
            return text
        out = _URL.sub(lambda m: self._fake_url(m.group(0)), text)
        out = _EMAIL.sub(lambda m: self._fake_email(m.group(0)), out)
        out = _CLOUD_HOST.sub(lambda m: self._fake_host(m.group(0)), out)
        # The scheme-less URL forms (WP-L.5n) run after the e-mail and cloud rules so a
        # value those rules already rewrite keeps the replacement it had before.
        out = _RELATIVE_URL.sub(self._fake_embedded_host, out)
        out = _UNC_PATH.sub(self._fake_embedded_host, out)
        out = _PERCENT_URL.sub(self._fake_embedded_host, out)
        out = _SEPARATED_MAC.sub(self._fake_separated_mac, out)
        out = _BARE_SERIAL.sub(lambda m: self._fake_serial(m.group(0)), out)
        out = _DOTTED_MAC.sub(lambda m: self._fake_dotted_mac(m.group(0)), out)
        out = _BARE_MAC.sub(lambda m: self._fake_serial(m.group(0)), out)
        out = _IBAN.sub(lambda m: self._fake_number(m.group(0)), out)
        out = _NATIONAL_NUMBER.sub(lambda m: self._fake_number(m.group(0)), out)
        out = _IPV6_CANDIDATE.sub(lambda m: self._fake_ipv6(m.group(0)), out)
        if not version:
            out = _IPV4.sub(lambda m: self._fake_ip(m.group(0)), out)
        out = _PHONE.sub(lambda m: self._fake_number(m.group(0)), out)
        out = _LONG_DIGITS.sub(lambda m: self._fake_number(m.group(0)), out)
        for start, end in reversed(_coordinates(out)):
            out = out[:start] + self._fake_number(out[start:end]) + out[end:]
        for start, end in reversed(_national_phones(out)):
            out = out[:start] + self._fake_number(out[start:end]) + out[end:]
        if self._name_pattern is not None:
            out = self._name_pattern.sub(self._replace_known_name, out)
        return out

    def _fake_dotted_mac(self, original: str) -> str:
        if original in self._pseudonyms:
            return original
        self._counts["macs"] += 1
        fake = self._fake_mac_hex(original.replace(".", ""))
        if original.upper() == original:
            fake = fake.upper()
        return self._keep(".".join(fake[i : i + 4] for i in range(0, 12, 4)))

    def _fake_ipv6(self, original: str) -> str:
        try:
            address = ipaddress.IPv6Address(original)
        except ValueError:
            return original  # a clock time or another colon run, not an address
        if original in self._pseudonyms or address.is_loopback or address.is_unspecified:
            return original
        self._counts["ips"] += 1
        self._originals["ip"].add(original)
        return self._keep(f"2001:db8::{self._digest('ipv6', str(address))[:4]}")

    def _fake_number(self, original: str) -> str:
        if original in self._pseudonyms:
            return original
        self._counts["numbers"] += 1
        self._originals["number"].add(original)
        return self._keep(f"num-{self._digest('number', original)[:6]}")

    def _replace_known_name(self, match: re.Match[str]) -> str:
        self._counts["names"] += 1
        return self._name_map[match.group(0).casefold()]

    def _compile_names(self) -> None:
        """Build the one pattern that finds a known name as a whole word in any case, longest first."""
        names = sorted(
            (name for name in self._structure_names if len(name.strip()) >= _NAME_SUBSTRING_MIN),
            key=lambda name: (-len(name), name),
        )
        self._name_map = {}
        for name in names:
            self._name_map.setdefault(name.casefold(), self._structure_names[name])
        self._name_pattern = _whole_words(names)

    # ------------------------------------------------------------------ structure walk

    def _collect(self, document: Mapping[str, Any]) -> None:
        """First pass: learn every name before any string is scrubbed."""
        for section, content in document.items():
            if section == "msInfo" and isinstance(content, dict):
                self._collect_ms_info(content)
            elif section in _NAME_MAP_SECTIONS and isinstance(content, dict):
                for name in content.values():
                    if isinstance(name, str):
                        self._remember_name(_KIND_BY_SECTION[section], name)
            elif section in _NAME_SECTIONS:
                self._collect_names(content, section=section)

    def _collect_ms_info(self, info: Mapping[str, Any]) -> None:
        for key, value in info.items():
            if key == "currentUser" and isinstance(value, dict):
                for field, text in value.items():
                    if isinstance(text, str) and _UUID.fullmatch(text) is None:
                        self._remember_name(_user_kind(field), text)
            elif (
                isinstance(value, str)
                and is_personal_field("ms_info", _snake(key))
                and key != _SERIAL_FIELD
                and not _is_address_field(key)
            ):
                self._remember_name(_ms_info_kind(key), value)

    def _collect_names(self, node: object, *, section: str) -> None:
        pending: list[tuple[object, str]] = [(node, section)]
        while pending:
            current, where = pending.pop()
            if isinstance(current, list):
                pending.extend((item, where) for item in current)
            elif isinstance(current, dict):
                for key, value in current.items():
                    if _is_name_field(where, key) and isinstance(value, str) and _UUID.fullmatch(value) is None:
                        self._remember_name(_KIND_BY_SECTION.get(where, "Name"), value)
                    elif not isinstance(value, str):
                        pending.append((value, key if key in _KIND_BY_SECTION or key in _OWNER_BY_SECTION else where))

    def _remember_name(self, kind: str, value: str) -> None:
        if value.strip() and value != REDACTION_MARKER and value not in self._structure_names:
            self._structure_names[value] = self._fake_name(kind, value)

    def _rewrite_document(self, document: Mapping[str, Any]) -> dict[str, Any]:
        """Rewrite a structure document by :data:`~aioloxone._anonymise_schema.DOCUMENT` (WP-P.11c)."""
        _, result = self._walk(DOCUMENT, document, control_type="", hits=None)
        return dict(result) if isinstance(result, dict) else {}

    # ------------------------------------------------------------------ the schema walk (WP-P.11c)

    def _walk(self, node: Node, value: object, *, control_type: str, hits: Counter[str] | None) -> tuple[bool, object]:  # noqa: PLR0911 - one return per node kind
        """Rewrite ``value`` found at a ``node`` of the schema; return ``(kept, new value)``.

        Without ``hits`` the result is the anonymised value (``kept`` false:
        the path is dropped). With ``hits`` the output is *checked* by the same
        rules: whatever the rewrite would drop or change is counted, and
        ``value`` is returned unchanged.
        """
        resolved = _resolve(node, value)
        if hits is not None and value == REDACTION_MARKER and isinstance(resolved, Leaf) and resolved.kind in _MARKED:
            return True, value  # the redaction hook's own marker, where it writes one (cli.record.redact_for_disk)
        if resolved is None:
            return self._dropped(value, hits)
        if isinstance(resolved, Leaf):
            return self._leaf(resolved, value, hits=hits)
        if isinstance(resolved, ArrayOf):
            if not isinstance(value, list):
                return self._dropped(value, hits)
            items = [self._walk(resolved.item, item, control_type=control_type, hits=hits) for item in value]
            return True, value if hits is not None else [new for kept, new in items if kept]
        if not isinstance(value, dict):
            return self._dropped(value, hits)
        return True, self._mapping(resolved, value, control_type=control_type, hits=hits)

    def _mapping(
        self, node: Node, value: Mapping[str, object], *, control_type: str, hits: Counter[str] | None
    ) -> dict[str, object]:
        """Walk an object by its node: a record, an id map, a state map or a named map."""
        if isinstance(node, Record):
            return self._record(node, value, hits=hits)
        if isinstance(node, IdMap):
            return self._id_map(node, value, hits=hits)
        if isinstance(node, StateMap):
            return self._state_map(node, value, control_type=control_type, hits=hits)
        if isinstance(node, NamedMap):
            return self._named_map(node, value, hits=hits)
        return {}  # pragma: no cover - _resolve leaves no other node here

    def _dropped(self, value: object, hits: Counter[str] | None) -> tuple[bool, object]:
        """Drop a value the schema does not describe here (or, checking, count it)."""
        if hits is not None:
            hits["unreviewed_value"] += 1
            return False, value
        self._counts["dropped"] += 1
        self._learn_shapes(value)
        return False, None

    def _record(self, node: Record, value: Mapping[str, object], *, hits: Counter[str] | None) -> dict[str, object]:
        out: dict[str, object] = {}
        kind = value.get("type")
        control_type = kind if isinstance(kind, str) else ""
        for key, child in value.items():
            if key in node.omitted:
                if hits is not None:
                    hits[key] += 1
                else:
                    self._counts[f"{key}_blocks"] += 1
                    self._learn_shapes(child)
                continue
            field = node.fields.get(key)
            if field is None and node.marked_by and is_personal_field(node.marked_by, _snake(key)):
                field = Leaf("personal", label=key)  # a marked field of the one rule set (SR-7.5)
            if field is None:
                if hits is not None:
                    hits["unreviewed_key"] += 1
                else:
                    self._counts["dropped"] += 1
                    self._learn_shapes([key, child])
                continue
            kept, new = self._walk(field, child, control_type=control_type, hits=hits)
            if kept:
                out[key] = new
        return out

    def _id_map(self, node: IdMap, value: Mapping[str, object], *, hits: Counter[str] | None) -> dict[str, object]:
        out: dict[str, object] = {}
        for key, child in value.items():
            new_key = self._id_key(node.key, str(key), hits=hits)
            if new_key is None:
                if hits is not None:
                    hits["unreviewed_key"] += 1
                else:
                    self._counts["dropped"] += 1
                    self._learn_shapes([key, child])
                continue
            kept, new = self._walk(node.value, child, control_type="", hits=hits)
            if kept:
                out[new_key] = new
        return out

    def _id_key(self, kind: str, key: str, *, hits: Counter[str] | None) -> str | None:
        """Return the kept (remapped) id key of ``kind``, or ``None`` when it is not one."""
        if kind == "decimal":
            return key if _ID_KEY.fullmatch(key) is not None else None
        head, slash, suffix = key.partition("/")
        if _UUID.fullmatch(head) is not None:
            if kind == "uuid" and slash:
                return None
            return self._uuid_ref(head, slash, suffix, hits=hits)
        if kind == "subcontrol" and not slash and _SUFFIX_SHAPE.fullmatch(key) is not None:
            return self._suffix(key, hits=hits)  # SR-4.5: a nested sub-control keyed by its suffix alone
        return None

    def _uuid_ref(self, head: str, slash: str, suffix: str, *, hits: Counter[str] | None) -> str:
        """Remap a uuid reference; its sub-control suffix keeps only a documented form."""
        mapped = head if hits is not None else self._map_uuid(head)
        return mapped + slash + (self._suffix(suffix, hits=hits) if slash else "")

    def _suffix(self, suffix: str, *, hits: Counter[str] | None) -> str:
        """Keep a sub-control suffix that is an I/O tag or a documented state word; pseudonymise any other."""
        tag = _IO_TAG.fullmatch(suffix) is not None and suffix.casefold() not in self._name_map
        if tag or suffix in EVERY_CONTROL_STATE or suffix in self._pseudonyms:
            return suffix
        if hits is not None:
            hits["unreviewed_key"] += 1
            return suffix
        self._counts["keys"] += 1
        self.scrub_text(suffix)
        return self._keep(f"K{self._digest('suffix', suffix)[:8]}")

    def _state_map(
        self, node: StateMap, value: Mapping[str, object], *, control_type: str, hits: Counter[str] | None
    ) -> dict[str, object]:
        """Keep a documented state name, pseudonymise any other; the value must be a state uuid (or a list)."""
        names = _STATE_VOCABULARIES.get(node.vocabulary) or documented_states(control_type)
        out: dict[str, object] = {}
        for key, child in value.items():
            uuids = child if isinstance(child, list) else [child]
            if not uuids or not all(isinstance(uuid, str) and _UUID.fullmatch(uuid) is not None for uuid in uuids):
                self._dropped([key, child], hits)
                continue
            documented = key in names
            if hits is not None:
                if not documented and key not in self._pseudonyms:
                    hits["unreviewed_key"] += 1
                continue
            self._classify(
                str(key),
                [str(uuid).lower() for uuid in uuids],
                control_type=control_type,
                documented=documented,
                listed=isinstance(child, list),
            )
            new_key = key if documented else self._deny_key(str(key))
            mapped = [self._map_uuid(str(uuid)) for uuid in uuids]
            out[new_key] = mapped if isinstance(child, list) else mapped[0]
        return out if hits is None else dict(value)

    def _named_map(
        self, node: NamedMap, value: Mapping[str, object], *, hits: Counter[str] | None
    ) -> dict[str, object]:
        out: dict[str, object] = {}
        for key, child in value.items():
            if key not in node.keys:
                self._dropped([key, child], hits)
                continue
            kept, new = self._walk(node.value, child, control_type="", hits=hits)
            if kept:
                out[key] = new
        return out

    def _leaf(self, node: Leaf, value: object, *, hits: Counter[str] | None) -> tuple[bool, object]:
        """Judge one scalar by its leaf's kind, then apply the verdict (or, checking, count it)."""
        verdict = self._leaf_verdict(node, value)
        if verdict == "drop":
            return self._dropped(value, hits)
        if node.kind == "uuid":
            head, slash, suffix = str(value).partition("/")
            mapped = self._uuid_ref(head, slash, suffix, hits=hits)
            return True, value if hits is not None else mapped
        if hits is not None:
            if not self._settled(verdict, value):
                hits["unreviewed_text" if isinstance(value, str) else "unreviewed_value"] += 1
            return True, value
        return True, self._apply(node, verdict, value)

    def _settled(self, verdict: str, value: object) -> bool:
        """Return whether an output value is what the rewrite leaves at a leaf with this verdict.

        ``0`` stands only where the rewrite writes it: in place of a marked
        coordinate (review P.11c item 6).
        """
        if verdict in {"keep", "uuid"} or (verdict == "zero" and value in (0, "0")):
            return True
        return isinstance(value, str) and (not value.strip() or value in self._pseudonyms)

    def _classify(self, key: str, uuids: list[str], *, control_type: str, documented: bool, listed: bool) -> None:
        """Give the uuids of one accepted state binding their role (review P.11c items 2 and 8).

        Every role is read from the binding's own name on a path the schema
        accepts — never from a subtree the rewrite drops: a credential state
        of the control's type (:data:`aioloxone.structure.CREDENTIAL_STATE_RULES`)
        is dropped, a location name zeroed, a free-text state never kept, and
        a list reference (tolerated for ownership only, SR-1.2) never kept
        either, whichever name it carries; only a scalar documented binding
        is a reading.
        """
        lowered = key.lower()
        if lowered in _role_names(CREDENTIAL_STATE_RULES, control_type):
            self._credentials.update(uuids)
        if _is_location_state(key):
            self._location.update(uuids)
        if lowered in _role_names(_FREE_TEXT_STATES, control_type):
            self._free_text.update(uuids)
        if listed:
            self._listed.update(uuids)
        elif documented:
            self._readings.update(uuids)

    def _apply(self, node: Leaf, verdict: str, value: object) -> object:  # noqa: PLR0911 - one return per verdict
        """Apply a leaf verdict to ``value``."""
        text = str(value)
        if verdict == "keep":
            return value
        if verdict == "uuid":
            return _remap_keys(self, text)
        if verdict == "zero":
            self._counts["coordinates"] += 1
            return "0" if isinstance(value, str) else 0
        if verdict == "serial":
            return self._fake_serial(text)
        if verdict == "address":
            return self._rewrite_address(text)
        if node.kind == "name":
            return self._rewrite_name_value(node.label, text)
        if node.kind == "personal":
            return self._rewrite_name_value(_ms_info_kind(node.label), text)
        return self._deny_text(text)

    def _leaf_verdict(self, node: Leaf, value: object) -> str:
        """Return ``keep``, ``uuid`` (remap), ``zero``, ``serial``, ``address``, ``pseudonym`` or ``drop``."""
        kind = node.kind
        if kind == "number":
            return "keep" if _in_shape(node, value) else "drop"
        if kind == "bool":
            return "keep" if isinstance(value, bool) else "drop"
        if kind == "personal":
            return _personal_verdict(node.label, value)
        return "drop" if not isinstance(value, str) else self._string_verdict(node, value)

    def _string_verdict(self, node: Leaf, value: str) -> str:  # noqa: PLR0911 - one return per kind
        """Judge a string leaf: protocol words in their shape stay, uuids are remapped, the rest is replaced."""
        kind = node.kind
        if kind in _ALWAYS:
            return _ALWAYS[kind]
        if kind == "uuid":
            return "uuid" if _UUID_SUFFIXED.fullmatch(value) is not None else "drop"
        if kind == "color":
            return "keep" if _HEX_COLOR.fullmatch(value) is not None else "drop"
        if kind == "icon":
            return "uuid" if _is_icon(value) else "pseudonym"
        if kind == "enum":
            return "keep" if value in node.values else "pseudonym"
        if kind == "version":
            return "keep" if self._trusted_version(value) else "pseudonym"
        plain = _PLAIN_SHAPES.get(kind)
        if plain is not None:
            return "keep" if plain(value) else "pseudonym"
        return "keep" if self._shaped(value, _SHAPES[kind]) else "pseudonym"

    def _trusted_version(self, text: str) -> bool:
        """Return whether ``text`` may stand as a version where an IPv4 address would otherwise be read.

        A version that cannot be an IPv4 address (``16.1.11``) is a version by its
        shape. One that can (``17.2.8.28``) is trusted only when it is the
        firmware text the caller passed in from the session's probe (review
        P.11c item 9): an address planted in a version field is pseudonymised.
        """
        if _VERSION.fullmatch(text) is None:
            return False
        return not _is_ipv4_shaped(text) or text == self._firmware

    def _shaped(self, value: str, check: Callable[[str], bool]) -> bool:
        """Return whether a protocol value has its shape and names nothing the house uses."""
        return check(value) and (self._name_pattern is None or self._name_pattern.search(value) is None)

    def _learn_shapes(self, node: object) -> None:
        """Scrub every string of a block that is left out, so the self-check knows its originals."""
        pending: list[object] = [node]
        while pending:
            current = pending.pop()
            if isinstance(current, dict):
                pending.extend(current.keys())
                pending.extend(current.values())
            elif isinstance(current, list):
                pending.extend(current)
            elif isinstance(current, str) and _VERSION.fullmatch(current) is None:
                self.scrub_text(current)  # a bare version names nobody (see _deny_text)

    def _deny_key(self, key: str) -> str:
        """Pseudonymise a state name nobody documented; scrub it first so its shapes are learned."""
        if key in self._pseudonyms:
            return key
        self._counts["keys"] += 1
        self.scrub_text(key)
        return str(self._rewrite_name_value("Key", key))

    def _deny_text(self, value: str) -> str:
        """Pseudonymise a string whole; scrub it first so its shapes are learned for the self-check.

        A bare version number (``17.2.8.28``) is replaced too, but not learned
        as an original: it names nobody, and ``msInfo.swVersion`` keeps the same text.
        """
        if not value.strip() or value in self._pseudonyms or value == REDACTION_MARKER:
            return value
        if _VERSION.fullmatch(value) is not None:
            self._counts["names"] += 1
            return self._keep(f"Value {self._digest('name', value)[:6]}")
        self.scrub_text(value)
        return str(self._rewrite_name_value("Value", value))

    def _rewrite(self, node: object, *, section: str, key: str) -> object:
        """Rewrite a structural section: names by field, protocol words by uuid only, the rest scrubbed."""
        if isinstance(node, dict):
            if key in _NAME_MAP_SECTIONS:
                return {_remap_keys(self, k): self._rewrite_name_value("Mode", v) for k, v in node.items()}
            out: dict[str, object] = {}
            for child_key, child in node.items():
                tracked = child_key in _KIND_BY_SECTION or child_key in _OWNER_BY_SECTION
                child_section = child_key if tracked else section
                out[_remap_keys(self, child_key)] = self._rewrite_field(child_key, child, section=child_section)
            return out
        if isinstance(node, list):
            return [self._rewrite(item, section=section, key=key) for item in node]
        if isinstance(node, str):
            return self.scrub_text(node)
        return node

    def _rewrite_name_value(self, kind: str, value: object) -> object:
        if isinstance(value, str):
            if _UUID.fullmatch(value) is not None:
                return self._map_uuid(value)
            return self._structure_names.get(value) or self._fake_name(kind, value)
        return self._rewrite(value, section="", key="")

    def _rewrite_field(self, key: str, value: object, *, section: str) -> object:
        if not isinstance(value, str):
            return self._rewrite(value, section=section, key=key)
        if _is_name_field(section, key):
            return self._rewrite_name_value(_KIND_BY_SECTION.get(section, "Name"), value)
        if key in _PROTOCOL_VALUE_KEYS:
            return _remap_keys(self, value)
        return self.scrub_text(value, version=_is_version_key(key) and self._trusted_version(value))

    def _rewrite_address(self, value: str) -> str:
        """Rewrite a URL or host field: keep only a settled whole form, replace the rest whole.

        The scrubbed form is kept only when it is itself a pseudonym — an
        already-settled value or a whole URL or scheme-less form the rewrite
        just registered. A value the patterns only partly scrubbed is never
        settled and written: the field goes to one host pseudonym instead,
        as an unrecognised value always did (review L.5n B1).
        """
        scrubbed = self.scrub_text(value)
        if scrubbed in self._pseudonyms or not scrubbed:
            return scrubbed
        return self._fake_host(value)

    # ------------------------------------------------------------------ frames

    def _text_message(self, text: str) -> str:
        try:
            parsed = json.loads(text)
        except ValueError:
            return self.scrub_text(text)
        if isinstance(parsed, str):
            # A bare JSON string is how a token reply can arrive (protocol §6.7):
            # nothing tells it apart from any other bare string, so it goes whole.
            self._counts["secret_replies"] += 1
            return json.dumps(REDACTION_MARKER)
        if isinstance(parsed, dict):
            parsed = self._redact_reply(parsed)
        return json.dumps(self._rewrite(parsed, section="", key=""), ensure_ascii=False, separators=(",", ":"))

    def _redact_reply(self, reply: dict[str, Any]) -> dict[str, Any]:
        envelope = reply.get("LL")
        if not isinstance(envelope, dict):
            return reply
        control = envelope.get("control")
        if not isinstance(control, str):
            return reply
        envelope = dict(envelope)
        secret = False
        lowered = control.lower()
        for wrapper in _CIPHER_WRAPPERS:
            if wrapper in lowered:
                envelope["control"] = control[: lowered.index(wrapper) + len(wrapper)] + REDACTION_MARKER
                secret = True
        if "/ios/" in lowered:
            parts = control.split("/")
            position = [part.lower() for part in parts].index("ios") + 1
            if position < len(parts):
                parts[position] = "{hash}"
            envelope["control"] = "/".join(parts)
        # Any path segment, not only the routing word: ``securedDetails`` is the
        # last segment of an ``io`` command, and over-redacting a reply is safe.
        if secret or any(segment.lower() in _SECRET_WORDS for segment in control.split("/")):
            if "value" in envelope:
                envelope["value"] = REDACTION_MARKER
            self._counts["secret_replies"] += 1
        return {**reply, "LL": envelope}

    def _binary_frame(self, frame: bytes) -> bytes:
        if len(frame) < _HEADER_SIZE or frame[0] != _HEADER_BYTE:
            message = "not a Loxone binary frame"
            raise AnonymiserError(message)
        _, identifier, info, _, _ = _HEADER.unpack_from(frame)
        body = frame[_HEADER_SIZE:]
        if not body:
            return bytes(frame)  # header-only: keepalive, out-of-service, an estimated header
        rewrite = self._table_rewriters().get(identifier)
        if identifier == MessageType.TEXT:
            text = self._text_message(body.decode("utf-8", errors="replace")).encode()
            return self._header(identifier, info, text) + text
        if rewrite is None:
            message = f"binary frames under identifier {identifier} are not anonymised"
            raise AnonymiserError(message)
        new_body = rewrite(body)
        return self._header(identifier, info, new_body) + new_body

    @staticmethod
    def _header(identifier: int, info: int, body: bytes) -> bytes:
        header = bytearray(encode_header(MessageType(identifier), body, estimated=bool(info & _ESTIMATED_BIT)))
        header[2] = info  # keep every info bit the original carried
        return bytes(header)

    def _table_rewriters(self) -> dict[int, Callable[[bytes], bytes]]:
        return {
            MessageType.VALUE_TABLE: self._value_table,
            MessageType.TEXT_TABLE: self._text_table,
            MessageType.DAYTIMER_TABLE: self._daytimer_table,
            MessageType.WEATHER_TABLE: self._weather_table,
        }

    def _decoded(self, records: tuple[list[Any], list[Any]]) -> list[Any]:
        entries, diagnostics = records
        if diagnostics:
            message = "a table frame is truncated or malformed; it cannot be rewritten record by record"
            raise AnonymiserError(message)
        return entries

    def _kept(self, entries: Iterable[Any]) -> Iterator[Any]:
        for entry in entries:
            if entry.uuid.lower() in self._credentials:
                self._counts["credential_records"] += 1
                continue
            yield entry

    def _value_table(self, body: bytes) -> bytes:
        entries = self._decoded(decode_value_records(body))
        return encode_value_table(
            replace(entry, uuid=self._map_uuid(entry.uuid), value=self._state_value(entry.uuid, entry.value))
            for entry in self._kept(entries)
        )

    def _state_value(self, uuid: str, value: float) -> float:
        """Keep the value of a documented state; a location state's or an undescribed one's becomes ``0``.

        Finding L-M10 for the location states; WP-P.11c §3 for a state the
        schema does not document (an undocumented name, a uuid the structure
        never listed).
        """
        lowered = uuid.lower()
        if lowered in self._location:
            self._counts["location_values"] += 1
            return 0.0
        if lowered in self._readings or value == 0:
            return value
        self._counts["undescribed_values"] += 1
        return 0.0

    def _text_table(self, body: bytes) -> bytes:
        entries = self._decoded(decode_text_records(body))
        return encode_text_table(
            replace(
                entry,
                uuid=self._map_uuid(entry.uuid),
                icon_uuid=self._map_uuid(entry.icon_uuid),
                text=self._state_text(entry.uuid, entry.text),
            )
            for entry in self._kept(entries)
        )

    def _state_text(self, uuid: str, text: str) -> str:
        """Keep a text-table value only when it is a measurement; pseudonymise everything else.

        Scrubbing runs first, so every address, MAC, phone or name the text
        carries is learned for the self-check; then only a bare number (with an
        allowed unit) or a clock time of a documented state is kept. A free-text
        state — the NFC reader's codes and history, an intercom's address — and
        a state the schema does not document are never kept (WP-P.11c §3).
        """
        if not text:
            return text
        scrubbed = self.scrub_text(text)
        lowered = uuid.lower()
        if lowered in self._location:
            self._counts["location_values"] += 1
        elif self._text_kept(lowered, text) and scrubbed == text:
            return text
        self._counts["texts"] += 1
        return self._keep(f"Text {self._digest('text', text)[:6]}")

    def _text_kept(self, uuid: str, text: str) -> bool:
        """Return whether a text-table value may stand as it is: the one rule of rewrite and check.

        A documented reading that is not free text, not a location state, and
        whose text is a measurement or a clock time (:func:`_safe_state_text`).
        The check adds the shape scan on top, which finds what scrubbing would
        have changed.
        """
        return uuid not in self._location and self._is_reading(uuid) and _safe_state_text(text)

    def _is_reading(self, uuid: str) -> bool:
        """Return whether a state's text may be kept: a documented state that is not free text."""
        return uuid in self._readings and uuid not in self._free_text

    def _daytimer_table(self, body: bytes) -> bytes:
        entries = self._decoded(decode_daytimer_records(body))
        return encode_daytimer_table(replace(entry, uuid=self._map_uuid(entry.uuid)) for entry in self._kept(entries))

    def _weather_table(self, body: bytes) -> bytes:
        entries = self._decoded(decode_weather_records(body))
        return encode_weather_table(replace(entry, uuid=self._map_uuid(entry.uuid)) for entry in self._kept(entries))

    # ------------------------------------------------------------------ self-check

    def _learn_vocabulary(self, node: object, *, into: set[str] | None = None) -> None:
        """Remember the protocol words of an output: its keys and its ``type`` values."""
        target = self._vocabulary if into is None else into
        pending: list[object] = [node]
        while pending:
            current = pending.pop()
            if isinstance(current, list):
                pending.extend(current)
                continue
            if not isinstance(current, dict):
                continue
            target.update(name.casefold() for name in current if isinstance(name, str))
            kind = current.get("type")
            if isinstance(kind, str):
                target.add(kind.casefold())
            pending.extend(current.values())

    def _check_output(self, output: object, hits: Counter[str], vocabulary: set[str]) -> None:
        if isinstance(output, bytes | bytearray):
            self._check_binary(bytes(output), hits, vocabulary)
        elif isinstance(output, str):
            try:
                parsed = json.loads(output)
            except ValueError:
                self._check_string(output, hits, vocabulary)
            else:
                self._check_json(parsed, hits, vocabulary, key="")
        else:
            self._check_json(output, hits, vocabulary, key="")
            if isinstance(output, dict):
                self._check_structure(output, hits)

    def _check_structure(self, document: Mapping[object, object], hits: Counter[str]) -> None:
        """Validate a structure output against the schema the rewrite used (WP-P.11c §6).

        Applies to a mapping that carries a documented top-level section. A key
        the schema does not describe, a value off its kind, an undocumented
        state name that is not a pseudonym, an array where none is declared and
        a control's ``details`` block are each counted: an output that did not
        come from :meth:`structure` — or a hand-edited one — fails here.
        """
        if not any(section in DOCUMENT.fields for section in document):
            return
        self._walk(DOCUMENT, document, control_type="", hits=hits)

    def _check_json(self, node: object, hits: Counter[str], vocabulary: set[str], *, key: str) -> None:
        if isinstance(node, dict):
            for child_key, child in node.items():
                self._check_string(str(child_key), hits, vocabulary)
                self._check_json(child, hits, vocabulary, key=str(child_key))
        elif isinstance(node, list):
            for item in node:
                self._check_json(item, hits, vocabulary, key=key)
        elif isinstance(node, str):
            if key == "name" and node.casefold() in {name.casefold() for name in self._originals["name"]}:
                hits["name"] += 1
            self._check_string(node, hits, vocabulary, version=_is_version_key(key) and self._trusted_version(node))

    def _check_string(self, text: str, hits: Counter[str], vocabulary: set[str], *, version: bool = False) -> None:
        if not text:
            return
        hits["uuid"] += sum(1 for found in _UUID.findall(text) if found.lower() in self._originals["uuid"])
        outside = _UUID.sub("\x00", text)
        hits["ip"] += sum(1 for found in _IPV4.findall(outside) if found in self._originals["ip"])
        compact = re.sub(r"[:-]", "", outside.lower())
        hits["mac"] += sum(
            1 for mac in self._originals["mac"] if mac in compact and not self._inside_pseudonym(compact, mac)
        )
        lowered = outside.lower()
        for kind in ("serial", "url", "email", "host", "number"):
            for original in self._originals[kind]:
                # A short original is never a needle (finding L-M11). A one-letter
                # host such as the ``0`` of ``zqx://0`` would read the ``0`` of every
                # documented number, so it can neither find a leak nor let a
                # recording through; a host of one character is no identity (WP-L.5l).
                if len(original) < _VALUE_SUBSTRING_MIN:
                    continue
                if original.lower() in lowered and not self._inside_pseudonym(outside, original):
                    hits[kind] += 1
        self._check_names(outside, hits, vocabulary)
        self._check_shapes(outside, hits, version=version)
        for kind in [kind for kind, count in hits.items() if not count]:
            del hits[kind]

    def _check_shapes(self, text: str, hits: Counter[str], *, version: bool) -> None:
        """Flag any address, MAC, serial, phone, e-mail, coordinate or long digit run that is not a pseudonym.

        This scan does not depend on what the anonymiser learned: a value the
        structure never named (an intercom's address, a typed phone number) is
        still caught here, and the recorder then refuses to write.
        """
        for found in [] if version else _IPV4.findall(text):
            if _is_private_ipv4(found):
                hits["ip_shape"] += 1
        for found in _IPV6_CANDIDATE.findall(text):
            if _is_private_ipv6(found):
                hits["ip_shape"] += 1
        shapes = (
            ("mac_shape", _SEPARATED_MAC),
            ("mac_shape", _DOTTED_MAC),
            ("mac_shape", _BARE_MAC),
            ("iban_shape", _IBAN),
            ("national_number_shape", _NATIONAL_NUMBER),
            ("serial_shape", _BARE_SERIAL),
            ("phone_shape", _PHONE),
            ("digits_shape", _LONG_DIGITS),
        )
        for kind, pattern in shapes:
            hits[kind] += sum(1 for match in pattern.finditer(text) if match[0] not in self._pseudonyms)
        hits["phone_shape"] += sum(
            1 for start, end in _national_phones(text) if text[start:end] not in self._pseudonyms
        )
        if _coordinates(text):
            hits["coordinate_shape"] += 1
        hits["email_shape"] += sum(
            1 for match in _EMAIL.finditer(text) if not match[0].lower().endswith("@example.invalid")
        )

    def _check_names(self, text: str, hits: Counter[str], vocabulary: set[str]) -> None:
        """Count every known name in ``text``, in any case; a one-character name only as the whole text."""
        outside: str | None = None
        for name in self._originals["name"]:
            if name.casefold() in vocabulary:
                continue  # a protocol word that a project happens to use as a name
            # A project-chosen name counts from two characters; any other replaced
            # value (``m²`` from msInfo) only from three, as before (finding L-M11).
            minimum = _NAME_SUBSTRING_MIN if name in self._structure_names else _VALUE_SUBSTRING_MIN
            if len(name.strip()) < minimum:
                if text.strip().casefold() == name.strip().casefold():
                    hits["name"] += 1
                continue
            pattern = _whole_words([name])
            if pattern is None or pattern.search(text) is None:
                continue
            if outside is None:
                outside = self._without_pseudonyms(text)
            if pattern.search(outside) is not None:
                hits["name"] += 1

    def _without_pseudonyms(self, text: str) -> str:
        """Return ``text`` with every pseudonym cut out (a name inside ``Room 3fa2c1`` is not a leak)."""
        cleaned = text
        for pseudonym in sorted(self._pseudonyms, key=len, reverse=True):
            if pseudonym.casefold() in cleaned.casefold():
                cleaned = re.sub(re.escape(pseudonym), "\x00", cleaned, flags=re.IGNORECASE)
        return cleaned

    def _inside_pseudonym(self, text: str, original: str) -> bool:
        """Return whether every occurrence of ``original`` in ``text`` lies inside a pseudonym."""
        cleaned = text
        for pseudonym in sorted(self._pseudonyms, key=len, reverse=True):
            if pseudonym in cleaned or pseudonym.lower() in cleaned:
                cleaned = cleaned.replace(pseudonym, "\x00").replace(pseudonym.lower(), "\x00")
        return original not in cleaned and original.lower() not in cleaned

    def _check_binary(self, frame: bytes, hits: Counter[str], vocabulary: set[str]) -> None:
        for original in self._originals["uuid"]:
            hex_digits = original.replace("-", "")
            if len(hex_digits) == 32 and uuid_to_bytes_le(original) in frame:  # noqa: PLR2004 - 16-byte uuids
                hits["uuid"] += 1
        if len(frame) <= _HEADER_SIZE or frame[0] != _HEADER_BYTE:
            return
        identifier = frame[1]
        body = frame[_HEADER_SIZE:]
        if identifier == MessageType.TEXT:
            self._check_output(body.decode("utf-8", errors="replace"), hits, vocabulary)
            return
        decoder = _DECODERS.get(identifier)
        if decoder is None:
            hits["undecodable"] += 1
            return
        reverse = {mapped: original for original, mapped in self._uuids.items()}
        entries, _ = decoder(body)
        for entry in entries:
            self._check_entry(identifier, reverse.get(entry.uuid.lower(), entry.uuid.lower()), entry, hits, vocabulary)

    def _check_entry(
        self, identifier: int, original: str, entry: object, hits: Counter[str], vocabulary: set[str]
    ) -> None:
        """Check one decoded table record against the state classes of its original uuid (WP-P.11c §3)."""
        if original in self._credentials:
            hits["credential"] += 1
        text = getattr(entry, "text", None)
        value = getattr(entry, "value", 0.0)
        replaced = not text or text in self._pseudonyms if isinstance(text, str) else value == 0.0
        if original in self._location:
            if not replaced:
                hits["location"] += 1
        elif identifier in _EVENT_TABLES and not replaced and original not in self._credentials:
            if isinstance(text, str):
                if not self._text_kept(original, text):
                    hits["unreviewed_text" if original in self._readings else "undescribed_value"] += 1
            elif original not in self._readings:
                hits["undescribed_value"] += 1
        if isinstance(text, str):
            self._check_string(text, hits, vocabulary)
