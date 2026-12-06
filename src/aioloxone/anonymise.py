"""Deterministic anonymiser for structure files and recorded wire frames.

A real-house capture can only become a corpus entry (``docs/corpus.md``) once
nothing in it identifies the house: ``AGENTS.md`` rule 2 lists what may never
be committed — names, rooms, users, serials, MACs, IPs, hostnames, NFC codes.
:class:`Anonymiser` rewrites a structure document and the frames recorded
next to it so they keep their *shape* and their internal consistency while
losing their identity:

* **uuids** are remapped through a keyed hash of the seed: one original always
  maps to one replacement, the Loxone ``8-4-4-16`` shape (and the RFC
  ``8-4-4-4-12`` shape) is kept, and the last block's ``ffff`` + MAC layout
  (``…-ffff504f94…``, R4 §2.2 / R8 §3 [O]) keeps its prefix while the MAC part
  is replaced by a synthetic one. A sub-control key ``<uuid>/AI1`` keeps its
  suffix, so it stays attached to its remapped parent;
* **names** (rooms, categories, controls, operating modes, the project, the
  Miniserver, users, locations) become ``<Kind> <hash>`` pseudonyms;
* **serial and MAC** become a synthetic ``504F94…`` value (the serial is the
  MAC without colons, R4 §2.2 [O], so both map alike); **IPs** become
  documentation addresses (``192.0.2.0/24``); **URLs**, **hostnames**, cloud
  addresses and **e-mail addresses** become ``example.invalid`` names;
  coordinates become ``0``;
* **credential states** — the NFC reader's ``lastcode``/``lasttag``/``events``
  and the rest of the one rule set in
  :data:`aioloxone.structure.CREDENTIAL_STATE_RULES` — are *dropped* from
  value and text tables; a text table's free text is kept only when it is a
  bare number with a short unit, otherwise it becomes a pseudonym; the value
  of an auth or secured-details reply becomes the redaction marker.

The output is deterministic for a seed: the same input and seed produce
byte-identical output, and every replacement is a function of the original
alone, so two recordings of one house anonymise consistently.

:meth:`Anonymiser.self_check` scans an output for every original it saw and
raises :class:`AnonymiserLeakError` — naming only the *kinds* and counts,
never an original. :meth:`Anonymiser.report` gives the same shape of counts.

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

from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.ll import AUTH_COMMANDS
from aioloxone.protocol.tables import (
    decode_daytimer_records,
    decode_text_records,
    decode_value_records,
    decode_weather_records,
)
from aioloxone.redaction import REDACTION_MARKER, is_personal_field, is_personal_section
from aioloxone.structure import parse_structure
from aioloxone.testing.encoding import (
    encode_daytimer_table,
    encode_header,
    encode_text_table,
    encode_value_table,
    encode_weather_table,
    uuid_to_bytes_le,
)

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
ANONYMISER_VERSION: Final[str] = "2"

_HEADER: Final = Struct("<BBBBI")
_HEADER_SIZE: Final[int] = 8
_HEADER_BYTE: Final[int] = 0x03
_ESTIMATED_BIT: Final[int] = 0x01
_UUID_BYTES: Final[int] = 16
_NAME_SUBSTRING_MIN: Final[int] = 3

#: Every printable uuid shape: the Loxone device form ``8-4-4-16``, RFC 4122
#: ``8-4-4-4-12`` and the kit's ``8-4-4-4-18`` (structure index SR-4.3). The
#: look-around keeps a sub-control suffix (``/AI1``) outside the match.
_UUID: Final = re.compile(
    r"(?<![0-9A-Fa-f-])[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-"
    r"(?:[0-9A-Fa-f]{16}|[0-9A-Fa-f]{4}-[0-9A-Fa-f]{18}|[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12})(?![0-9A-Fa-f-])"
)
#: The Loxone OUI inside a uuid's last block, after its four-digit prefix.
_UUID_MAC_BLOCK: Final = re.compile(r"(?P<prefix>[0-9a-f]{4})(?P<mac>504f94[0-9a-f]{6})")
_URL: Final = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]{1,15}://[^\s\"'<>]+")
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


def _camel(snake: str) -> str:
    """Spell a rule-set field the way the raw document does: ``serial_nr`` -> ``serialNr``."""
    head, *rest = snake.split("_")
    return head + "".join(part.title() for part in rest)


# What is personal comes from ONE place, the redaction rule set (T-45,
# CG-G10-6): the anonymiser holds no copy of it and asks
# ``redaction.is_personal_field`` / ``is_personal_section`` at each field. It
# adds only *structural* rules: which sections hold names, which values are
# protocol words, which shape a marked field has, and that a field nobody
# marked or kept is pseudonymised rather than passed through.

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
#: ``msInfo`` string fields that are not personal and are kept — each only
#: while it has its own shape; every *other* string of ``msInfo`` and
#: ``currentUser`` is pseudonymised, so an unknown field is never passed through.
_MS_INFO_KEPT: Final[Mapping[str, re.Pattern[str]]] = {"languageCode": _LANGUAGE_CODE, "swVersion": _VERSION}
#: ``msInfo`` numbers that are protocol codes the structure model reads
#: (generation, temperature unit) and are kept; every other number of
#: ``msInfo`` becomes ``0`` — an unknown numeric field is never passed through.
_MS_INFO_KEPT_NUMBERS: Final[frozenset[str]] = frozenset({"miniserverType", "tempUnit"})
#: The document sections whose layout is known: names sit in their ``name``
#: fields, other strings are scrubbed. Every string of any other top-level
#: section is pseudonymised whole (unknown metadata is never passed through).
_STRUCTURAL_SECTIONS: Final[frozenset[str]] = frozenset(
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
        "lastModified",
    }
)
#: Values that are protocol words, never free text: only uuids in them change.
_PROTOCOL_VALUE_KEYS: Final[frozenset[str]] = frozenset({"type", "image", "defaultIcon", "icon", "uuidAction"})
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
#: longitude by solar noon; dawn, dusk, the sun's position, the Miniserver's
#: local clock and any time-zone offset do the same. ``globalStates.sunrise``
#: and ``sunset`` are documented members (structure SR-3.3 [D]); the rest are
#: a fail-safe name rule [policy]. Matched case-insensitively anywhere in a
#: state name (``sunAzimuth``, ``sunsetOffset``).
_LOCATION_STATE: Final = re.compile(
    r"sunrise|sunset|dawn|dusk|twilight|azimuth|elevation|altitude|latitude|longitude"
    r"|sun_?(?:position|height|angle)|time_?zone|utc_?offset|tz_?offset|miniservertime",
    re.IGNORECASE,
)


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
    """Return one pattern matching any of ``words`` as a whole word (no letter or digit beside it)."""
    alternatives = "|".join(re.escape(word) for word in words)
    return re.compile(rf"(?<!\w)(?:{alternatives})(?!\w)") if alternatives else None


def _safe_state_text(text: str) -> bool:
    """Return whether a text-table value is a measurement that may be kept verbatim."""
    if not text.strip():
        return True
    if _SAFE_TIME.fullmatch(text) is not None:
        return True
    number = _SAFE_NUMBER.fullmatch(text)
    # A bare integer of four or more digits (a code, a PIN, a year) is not kept.
    return number is not None and (number["int"] is not None or number["frac"] is not None or bool(number["unit"]))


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


def _location_state_uuids(document: Mapping[str, Any]) -> set[str]:
    """Return the uuids of every state whose name places the house (:data:`_LOCATION_STATE`).

    Reads ``globalStates`` and every ``states`` map anywhere outside ``msInfo``
    (controls, sub-controls, unknown sections alike), lower-cased.
    """
    found: set[str] = set()
    pending: list[tuple[str, object]] = [(key, value) for key, value in document.items() if key != "msInfo"]
    while pending:
        key, node = pending.pop()
        if isinstance(node, list):
            pending.extend((key, item) for item in node)
        elif isinstance(node, dict):
            if key in {"globalStates", "states"}:
                found.update(
                    uuid.lower()
                    for name, uuid in node.items()
                    if isinstance(uuid, str) and _LOCATION_STATE.search(str(name)) is not None
                )
            pending.extend((str(child_key), child) for child_key, child in node.items())
    return found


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
    """

    def __init__(self, seed: int | str | bytes) -> None:
        """Key the replacements; nothing has been seen yet."""
        self._key = _seed_key(seed)
        self._uuids: dict[str, str] = {}
        self._originals: dict[str, set[str]] = {
            kind: set() for kind in ("name", "serial", "mac", "ip", "url", "email", "host", "uuid", "number")
        }
        self._pseudonyms: set[str] = set()
        self._credentials: frozenset[str] = frozenset()
        self._location: frozenset[str] = frozenset()
        self._free_text: frozenset[str] = frozenset()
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
            The anonymised document, same shape and same keys (uuid keys remapped).
        """
        index = parse_structure(document).index
        self._credentials = frozenset(uuid.lower() for uuid in index.credential_state_uuids)
        self._free_text = frozenset(
            uuid.lower()
            for uuid, (control, state) in index.state_owners.items()
            if state.lower() in _FREE_TEXT_STATES.get(control.type.lower(), frozenset())
        )
        self._location = frozenset(_location_state_uuids(document))
        self._collect(document)
        self._compile_names()
        result = self._rewrite_document(document)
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

    def self_check(self, *outputs: object) -> None:
        """Scan outputs for any original this anonymiser saw; raise when one survived.

        Accepted outputs: JSON-like data (mappings, lists, strings, numbers), a
        text frame (``str``) and a logical binary frame (``bytes``). A JSON
        value under a name key must be a pseudonym, the redaction marker, a
        uuid or empty; every other string is searched for original names,
        serials, MACs, IPs, URLs, hostnames, e-mail addresses and uuids. A
        binary frame is decoded record by record, its uuids checked in both
        printable and wire byte order, and a credential state's record is a
        leak by itself.

        Raises:
            AnonymiserLeakError: at least one original survived; the message
                carries kinds and counts only.
        """
        hits: Counter[str] = Counter()
        vocabulary = set(self._vocabulary)
        for output in outputs:
            self._learn_vocabulary(output, into=vocabulary)
        for output in outputs:
            self._check_output(output, hits, vocabulary)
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
        host = original.split("://", 1)[1].split("/", 1)[0].rsplit("@", 1)[-1].split(":", 1)[0]
        if host and _IPV4.fullmatch(host) is None:
            self._originals["host"].add(host)
        elif host:
            self._fake_ip(host)
        return self._keep(f"{scheme}://host-{self._digest('url', original)[:6]}.example.invalid")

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
        """Scrub one free-text string: uuids, URLs, e-mails, cloud hosts, MACs, serials, addresses, phones, names.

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
        return self._name_map[match.group(0)]

    def _compile_names(self) -> None:
        """Build the one pattern that finds a known name as a whole word, longest first."""
        names = sorted(
            (name for name in self._structure_names if len(name) >= _NAME_SUBSTRING_MIN),
            key=lambda name: (-len(name), name),
        )
        self._name_map = {name: self._structure_names[name] for name in names}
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
            elif section in _STRUCTURAL_SECTIONS:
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
        """Dispatch each top-level section to the rule its layout calls for."""
        out: dict[str, Any] = {}
        for section, content in document.items():
            if section == "msInfo" and isinstance(content, dict):
                out[section] = self._rewrite_ms_info(content)
            elif is_personal_section(section) or section not in _STRUCTURAL_SECTIONS:
                out[_remap_keys(self, section)] = self._pseudonymise_all(content)
            else:
                out[section] = self._rewrite(content, section=section, key=section)
        return out

    def _rewrite_ms_info(self, info: Mapping[str, Any]) -> dict[str, Any]:
        return {key: self._rewrite_ms_info_value(key, value) for key, value in info.items()}

    def _rewrite_ms_info_value(self, key: str, value: object) -> object:  # noqa: PLR0911 - one return per rule
        marked = is_personal_field("ms_info", _snake(key))
        if key == "currentUser" and isinstance(value, dict):
            return {
                field: self._rewrite_name_value(_user_kind(field), text) if isinstance(text, str) else text
                for field, text in value.items()
            }
        if marked and isinstance(value, int | float) and not isinstance(value, bool):
            self._counts["coordinates"] += 1  # a marked number: the coordinates
            return 0
        if isinstance(value, int | float) and not isinstance(value, bool) and key not in _MS_INFO_KEPT_NUMBERS:
            self._counts["numbers"] += 1  # an unknown number: a phone, an account, a code
            return 0
        if not isinstance(value, str):
            return self._pseudonymise_all(value) if isinstance(value, dict | list) else value
        if key == _SERIAL_FIELD:
            return self._fake_serial(value)
        if marked and _NUMBER_TEXT.fullmatch(value) is not None:
            self._counts["coordinates"] += 1  # a marked number delivered as text
            return "0"
        if _is_address_field(key):
            return self._rewrite_address(value)
        if key in _MS_INFO_KEPT and _MS_INFO_KEPT[key].fullmatch(value) is not None:
            return value
        # SR-7.5's other msInfo fields, a kept field without its shape, and every
        # field this code does not know.
        return self._rewrite_name_value(_ms_info_kind(key), value)

    def _pseudonymise_all(self, node: object) -> object:
        """Replace every string leaf (a uuid is remapped) and remap uuid keys: the unknown-section rule."""
        if isinstance(node, dict):
            return {_remap_keys(self, key): self._pseudonymise_all(value) for key, value in node.items()}
        if isinstance(node, list):
            return [self._pseudonymise_all(item) for item in node]
        if isinstance(node, str):
            return self._rewrite_name_value("Value", node)
        return node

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
        return self.scrub_text(value, version=_is_version_key(key))

    def _rewrite_address(self, value: str) -> str:
        """Rewrite a URL or host field: scrub what the patterns know, replace the rest whole."""
        scrubbed = self.scrub_text(value)
        if scrubbed != value or value in self._pseudonyms or not value:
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
        """Keep a value-table value, except a location state's, which becomes ``0`` (finding L-M10)."""
        if uuid.lower() not in self._location:
            return value
        self._counts["location_values"] += 1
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
        allowed unit) or a clock time is kept. A free-text state — the NFC
        reader's codes and history, an intercom's address — is never kept.
        """
        scrubbed = self.scrub_text(text)
        if uuid.lower() in self._location:
            self._counts["location_values"] += 1
        elif uuid.lower() not in self._free_text and scrubbed == text and _safe_state_text(text):
            return text
        self._counts["texts"] += 1
        return self._keep(f"Text {self._digest('text', text)[:6]}")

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

    def _check_json(self, node: object, hits: Counter[str], vocabulary: set[str], *, key: str) -> None:
        if isinstance(node, dict):
            for child_key, child in node.items():
                self._check_string(str(child_key), hits, vocabulary)
                self._check_json(child, hits, vocabulary, key=str(child_key))
        elif isinstance(node, list):
            for item in node:
                self._check_json(item, hits, vocabulary, key=key)
        elif isinstance(node, str):
            if key == "name" and node in self._originals["name"]:
                hits["name"] += 1
            self._check_string(node, hits, vocabulary, version=_is_version_key(key))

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
            hits[kind] += sum(
                1
                for original in self._originals[kind]
                if original and original.lower() in lowered and not self._inside_pseudonym(outside, original)
            )
        self._check_names(outside, hits, vocabulary)
        self._check_shapes(outside, hits, version=version)
        for kind in [kind for kind, count in hits.items() if not count]:
            del hits[kind]

    def _check_shapes(self, text: str, hits: Counter[str], *, version: bool) -> None:
        """Flag any address, MAC, serial, phone, e-mail or long digit run that is not a pseudonym.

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
        hits["email_shape"] += sum(
            1 for match in _EMAIL.finditer(text) if not match[0].lower().endswith("@example.invalid")
        )

    def _check_names(self, text: str, hits: Counter[str], vocabulary: set[str]) -> None:
        for name in self._originals["name"]:
            if name.casefold() in vocabulary:
                continue  # a protocol word that a project happens to use as a name
            if len(name) < _NAME_SUBSTRING_MIN:
                if text == name:
                    hits["name"] += 1
                continue
            pattern = _whole_words([name])
            if pattern is not None and pattern.search(text) and not self._inside_pseudonym(text, name):
                hits["name"] += 1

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
        reverse = {mapped: original for original, mapped in self._uuids.items()}
        decoders: dict[int, Callable[[bytes], tuple[list[Any], list[Any]]]] = {
            MessageType.VALUE_TABLE: decode_value_records,
            MessageType.TEXT_TABLE: decode_text_records,
            MessageType.DAYTIMER_TABLE: decode_daytimer_records,
            MessageType.WEATHER_TABLE: decode_weather_records,
        }
        decoder = decoders.get(identifier)
        if decoder is None:
            hits["undecodable"] += 1
            return
        entries, _ = decoder(body)
        for entry in entries:
            original = reverse.get(entry.uuid.lower(), entry.uuid.lower())
            if original in self._credentials:
                hits["credential"] += 1
            text = getattr(entry, "text", None)
            if original in self._location and (
                getattr(entry, "value", 0.0) != 0.0 or (isinstance(text, str) and text not in self._pseudonyms)
            ):
                hits["location"] += 1
            if isinstance(text, str):
                self._check_string(text, hits, vocabulary)
