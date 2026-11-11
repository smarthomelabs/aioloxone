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
import json
import re
from collections import Counter
from dataclasses import dataclass, replace
from struct import Struct
from typing import TYPE_CHECKING, Any, Final, cast

from aioloxone.protocol.framing import MessageType
from aioloxone.protocol.ll import AUTH_COMMANDS
from aioloxone.protocol.tables import (
    decode_daytimer_records,
    decode_text_records,
    decode_value_records,
    decode_weather_records,
)
from aioloxone.redaction import REDACTION_MARKER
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
ANONYMISER_VERSION: Final[str] = "1"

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
_EMAIL: Final = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\b")
_CLOUD_HOST: Final = re.compile(r"\b(?:[A-Za-z0-9-]+\.)*loxonecloud\.com(?:/[A-Za-z0-9]+)?", re.IGNORECASE)
_SEPARATED_MAC: Final = re.compile(
    r"(?<![0-9A-Fa-f:-])[0-9A-Fa-f]{2}(?P<sep>[:-])(?:[0-9A-Fa-f]{2}(?P=sep)){4}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:-])"
)
#: A bare 12-digit MAC/serial with a Loxone OUI (Gen 2 ``50:4F:94``, Gen 1 ``EE:E0:00`` [I], R4 §2.2).
_BARE_SERIAL: Final = re.compile(r"(?<![0-9A-Fa-f])(?:504[Ff]94|[Ee]{3}000)[0-9A-Fa-f]{6}(?![0-9A-Fa-f])")
_IPV4: Final = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
#: Text-table text that is kept: a number with at most a short unit (``21.5°C``, ``On``, ``3 kWh``).
_SAFE_TEXT: Final = re.compile(r"[\d\s.,:;+\-/%°()]*(?:[^\W\d_]{1,4}[\d\s.,:;+\-/%°()²³]*)?")

#: Keys whose string value is a project-chosen name (SR-7.5's names, plus the
#: user and location fields of other sections).
_NAME_KEYS: Final[frozenset[str]] = frozenset(
    {
        "name",
        "msName",
        "projectName",
        "location",
        "title",
        "description",
        "displayName",
        "userName",
        "username",
        "user",
        "label",
        "roomName",
        "catName",
    }
)
_SERIAL_KEYS: Final[frozenset[str]] = frozenset({"serialNr", "serial", "snr", "serialNumber"})
_HOST_KEYS: Final[frozenset[str]] = frozenset(
    {"localUrl", "remoteUrl", "hostname", "host", "address", "ip", "ipAddress", "url", "cloudAddress", "server"}
)
_COORDINATE_KEYS: Final[frozenset[str]] = frozenset({"latitude", "longitude", "altitude"})
#: Sections whose map *values* are names (``{"0": "Holiday"}``).
_NAME_MAP_SECTIONS: Final[frozenset[str]] = frozenset({"operatingModes"})
#: The section a name sits in decides its pseudonym's kind.
_KIND_BY_SECTION: Final[Mapping[str, str]] = {
    "rooms": "Room",
    "cats": "Category",
    "controls": "Control",
    "subControls": "Control",
    "currentUser": "User",
    "operatingModes": "Mode",
    "msInfo": "Name",
}
_KIND_BY_KEY: Final[Mapping[str, str]] = {
    "msName": "Miniserver",
    "projectName": "Project",
    "location": "Location",
    "user": "User",
    "userName": "User",
    "username": "User",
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
            kind: set() for kind in ("name", "serial", "mac", "ip", "url", "email", "host", "uuid")
        }
        self._pseudonyms: set[str] = set()
        self._credentials: frozenset[str] = frozenset()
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
        self._collect(document, section="")
        self._compile_names()
        result = cast("dict[str, Any]", self._rewrite(document, section="", key=""))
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
        """Scrub one free-text string: uuids, URLs, e-mails, cloud hosts, MACs, serials, IPs, known names.

        Args:
            text: Any string from a structure or a frame.
            version: The string is a version number (``17.2.8.28`` looks like an
                IPv4 address), so the IP rule is skipped.

        Returns:
            The scrubbed string.
        """
        if not text or text in self._pseudonyms:
            return text
        out = _UUID.sub(lambda m: self._map_uuid(m.group(0)), text)
        out = _URL.sub(lambda m: self._fake_url(m.group(0)), out)
        out = _EMAIL.sub(lambda m: self._fake_email(m.group(0)), out)
        out = _CLOUD_HOST.sub(lambda m: self._fake_host(m.group(0)), out)
        out = _SEPARATED_MAC.sub(self._fake_separated_mac, out)
        out = _BARE_SERIAL.sub(lambda m: self._fake_serial(m.group(0)), out)
        if not version:
            out = _IPV4.sub(lambda m: self._fake_ip(m.group(0)), out)
        if self._name_pattern is not None:
            out = self._name_pattern.sub(self._replace_known_name, out)
        return out

    def _replace_known_name(self, match: re.Match[str]) -> str:
        self._counts["names"] += 1
        return self._name_map[match.group(0)]

    def _compile_names(self) -> None:
        """Build the one pattern that finds a known name inside free text, longest first."""
        names = sorted(
            (name for name in self._structure_names if len(name) >= _NAME_SUBSTRING_MIN),
            key=lambda name: (-len(name), name),
        )
        self._name_map = {name: self._structure_names[name] for name in names}
        self._name_pattern = re.compile("|".join(re.escape(name) for name in names)) if names else None

    # ------------------------------------------------------------------ structure walk

    def _collect(self, node: object, *, section: str) -> None:
        """First pass: learn every name and serial before any string is scrubbed."""
        if isinstance(node, dict):
            for key, child in node.items():
                if isinstance(child, str):
                    self._collect_leaf(key, child, section=section)
                elif key in _NAME_MAP_SECTIONS and isinstance(child, dict):
                    for name in child.values():
                        if isinstance(name, str):
                            self._remember_name(_KIND_BY_SECTION[key], name)
                else:
                    self._collect(child, section=key if key in _KIND_BY_SECTION else section)
        elif isinstance(node, list):
            for item in node:
                self._collect(item, section=section)

    def _collect_leaf(self, key: str, value: str, *, section: str) -> None:
        if key in _NAME_KEYS and _UUID.fullmatch(value) is None:
            self._remember_name(self._kind(section, key), value)

    def _remember_name(self, kind: str, value: str) -> None:
        if value.strip() and value != REDACTION_MARKER and value not in self._structure_names:
            self._structure_names[value] = self._fake_name(kind, value)

    @staticmethod
    def _kind(section: str, key: str) -> str:
        return _KIND_BY_KEY.get(key) or _KIND_BY_SECTION.get(section, "Name")

    def _rewrite(self, node: object, *, section: str, key: str) -> object:
        """Second pass: rewrite every key and value."""
        if isinstance(node, dict):
            if key in _NAME_MAP_SECTIONS:
                return {self.scrub_text(k): self._rewrite_name_value("Mode", v) for k, v in node.items()}
            out: dict[str, object] = {}
            for child_key, child in node.items():
                child_section = child_key if child_key in _KIND_BY_SECTION else section
                out[self.scrub_text(child_key)] = self._rewrite_field(child_key, child, section=child_section)
            return out
        if isinstance(node, list):
            return [self._rewrite(item, section=section, key=key) for item in node]
        if isinstance(node, str):
            return self.scrub_text(node)
        return node

    def _rewrite_name_value(self, kind: str, value: object) -> object:
        if isinstance(value, str):
            return self._structure_names.get(value) or self._fake_name(kind, value)
        return self._rewrite(value, section="", key="")

    def _rewrite_field(self, key: str, value: object, *, section: str) -> object:
        if isinstance(value, str):
            return self._rewrite_string_field(key, value, section=section)
        if key in _COORDINATE_KEYS and isinstance(value, int | float) and not isinstance(value, bool):
            self._counts["coordinates"] += 1
            return 0
        return self._rewrite(value, section=section, key=key)

    def _rewrite_string_field(self, key: str, value: str, *, section: str) -> str:
        if key in _NAME_KEYS:
            return self._rewrite_name(key, value, section=section)
        if key in _SERIAL_KEYS:
            return self._fake_serial(value)
        if key in _COORDINATE_KEYS:
            self._counts["coordinates"] += 1
            return "0"
        if value and ("mac" in key.lower() or key in _HOST_KEYS):
            return self._rewrite_address(key, value)
        return self.scrub_text(value, version="version" in key.lower())

    def _rewrite_name(self, key: str, value: str, *, section: str) -> str:
        if _UUID.fullmatch(value) is not None:
            return self._map_uuid(value)
        return self._structure_names.get(value) or self._fake_name(self._kind(section, key), value)

    def _rewrite_address(self, key: str, value: str) -> str:
        """Rewrite a MAC or host field: scrub what the patterns know, replace the rest whole."""
        scrubbed = self.scrub_text(value)
        if scrubbed != value or value in self._pseudonyms:
            return scrubbed
        return self._fake_serial(value) if "mac" in key.lower() else self._fake_host(value)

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
        return encode_value_table(replace(entry, uuid=self._map_uuid(entry.uuid)) for entry in self._kept(entries))

    def _text_table(self, body: bytes) -> bytes:
        entries = self._decoded(decode_text_records(body))
        return encode_text_table(
            replace(
                entry,
                uuid=self._map_uuid(entry.uuid),
                icon_uuid=self._map_uuid(entry.icon_uuid),
                text=self._state_text(entry.text),
            )
            for entry in self._kept(entries)
        )

    def _state_text(self, text: str) -> str:
        if _SAFE_TEXT.fullmatch(text) is not None:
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
            if key in _NAME_KEYS and node in self._originals["name"]:
                hits["name"] += 1
            self._check_string(node, hits, vocabulary)

    def _check_string(self, text: str, hits: Counter[str], vocabulary: set[str]) -> None:
        if not text:
            return
        hits["uuid"] += sum(1 for found in _UUID.findall(text) if found.lower() in self._originals["uuid"])
        hits["ip"] += sum(1 for found in _IPV4.findall(text) if found in self._originals["ip"])
        compact = re.sub(r"[:-]", "", text.lower())
        hits["mac"] += sum(
            1 for mac in self._originals["mac"] if mac in compact and not self._inside_pseudonym(compact, mac)
        )
        lowered = text.lower()
        for kind in ("serial", "url", "email", "host"):
            hits[kind] += sum(
                1
                for original in self._originals[kind]
                if original and original.lower() in lowered and not self._inside_pseudonym(text, original)
            )
        self._check_names(text, hits, vocabulary)
        for kind in [kind for kind, count in hits.items() if not count]:
            del hits[kind]

    def _check_names(self, text: str, hits: Counter[str], vocabulary: set[str]) -> None:
        for name in self._originals["name"]:
            if name.casefold() in vocabulary:
                continue  # a protocol word that a project happens to use as a name
            if len(name) < _NAME_SUBSTRING_MIN:
                if text == name:
                    hits["name"] += 1
            elif name in text and not self._inside_pseudonym(text, name):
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
            if isinstance(text, str):
                self._check_string(text, hits, vocabulary)
