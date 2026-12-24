"""Intercom controls: ``Intercom``, ``IntercomV2`` and the secured-details read.

Behaviour source: ``docs/spec/controls/intercom.md`` with the shared rules of
``docs/spec/controls/README.md``. Line anchors are the *Structure File* v17
text export: §Intercom 3439-3530, §IntercomV2 3531-3631, §Secured Details
929-935.

Everything uncaptured here rides on **LC-A.10-6**. Credentials (the stream and
SIP user/password pairs) exist only behind :meth:`SecuredDetails.credential`:
they never enter ``repr``, ``str``, a log line or any serialised payload
(access-security §Credential-bearing fields, ``docs/contract.md`` decision 1).
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import ClassVar, Final

from aioloxone._reading import as_number, as_whole_number, digital_state, text_or_empty
from aioloxone.contract import StateValue
from aioloxone.controls._shared import _refuse_unspellable_integer, _spellable
from aioloxone.errors import ErrorReason, LoxoneArgumentError, LoxoneProtocolError
from aioloxone.redaction import hidden_repr
from aioloxone.structure.model import Control

__all__ = [
    "INTERCOM_SECURED_DETAILS_ACTION",
    "INTERCOM_TYPES",
    "TYPES",
    "Intercom",
    "IntercomDeviceState",
    "IntercomOutput",
    "IntercomV2",
    "SecuredDetails",
    "StreamAddressParts",
    "bell_active",
    "parse_last_bell_events",
    "parse_secured_details",
    "secured_details_request",
]

#: The two intercom control types this module owns.
INTERCOM_TYPES: Final[frozenset[str]] = frozenset({"Intercom", "IntercomV2"})

#: The read for a control whose ``securedDetails`` flag is set; it travels on
#: the encrypted, authenticated path [D §Secured Details 929-935].
INTERCOM_SECURED_DETAILS_ACTION: Final[str] = "securedDetails"

#: A bell value at or above this reads as ringing. The document lists only 0
#: and 1, so the threshold is the single flip point of LC-A.10-6 [I].
BELL_RINGING_THRESHOLD: Final[float] = 0.5

_PUSHBUTTON_TYPE: Final[str] = "Pushbutton"
_PUSHBUTTON_ACTIVE_STATE: Final[str] = "active"
_BELL_EVENTS_STATE: Final[str] = "lastBellEvents"
_ANSWERS_STATE: Final[str] = "answers"
_ADDRESS_STATE: Final[str] = "address"
_BELL_IMAGES_DETAIL: Final[str] = "lastBellEventImages"
_BELL_STAMP_LENGTH: Final[int] = 14
_STREAM_PATH_FROM_ADDRESS: Final[str] = "/mjpg/video.mjpg"
_CLOUD_DNS_PLACEHOLDER: Final[str] = "cloudDNS"
_REMOTE_CONNECT_PLACEHOLDER: Final[str] = "remoteConnect"
_VIDEO_CHANNEL: Final[str] = "video"
_AUDIO_CHANNEL: Final[str] = "audio"
_VIDEO_SECTION: Final[str] = "videoInfo"
_AUDIO_SECTION: Final[str] = "audioInfo"
_STAMP_DIGITS: Final[str] = "0123456789"
_HEX_DIGITS: Final[str] = "0123456789abcdef"
_ID_GROUP_LENGTHS: Final[tuple[int, ...]] = (8, 4, 4, 16)


class IntercomDeviceState(StrEnum):
    """The v2 device state, decoded by table [D §IntercomV2 3591-3595]."""

    UNKNOWN = "unknown"
    OK = "ok"
    REBOOTING = "rebooting"
    INITIALIZING = "initializing"


#: Wire code -> device state; ``0`` genuinely *is* the unknown code [D §IntercomV2
#: 3591-3595], so this decodes by table and never by truthiness.
INTERCOM_DEVICE_STATES: Final[dict[int, IntercomDeviceState]] = {
    0: IntercomDeviceState.UNKNOWN,
    1: IntercomDeviceState.OK,
    2: IntercomDeviceState.REBOOTING,
    3: IntercomDeviceState.INITIALIZING,
}


def bell_active(raw: object) -> bool | None:
    """Report whether a ``bell`` state rings.

    0 is idle and 1 is ringing [D §Intercom 3507-3509, §IntercomV2 3576-3578];
    a value at or above :data:`BELL_RINGING_THRESHOLD` rings and a value below
    it does not — values other than 0 and 1 have never been observed [I —
    LC-A.10-6]. A missing or unreadable value is *no information*, so a
    falsy reading always clears the ringing view instead of keeping it.
    """
    number = as_number(raw)
    if number is None:
        return None
    return number >= BELL_RINGING_THRESHOLD


def _is_bell_stamp(member: str) -> bool:
    """Report whether one ``lastBellEvents`` member is a ``YYYYMMDDHHMMSS`` stamp.

    A member is kept when it is fourteen digits whose first eight form a real
    calendar date; anything else is a malformed member and is dropped
    [D §Intercom 3510-3513, intercom §States].
    """
    if len(member) != _BELL_STAMP_LENGTH or any(char not in _STAMP_DIGITS for char in member):
        return False
    return _is_real_date(member)


def _is_real_date(member: str) -> bool:
    """Report whether the date part of a stamp names a real day."""
    try:
        dt.date.fromisoformat(f"{member[:4]}-{member[4:6]}-{member[6:8]}")
    except ValueError:
        return False
    return True


def parse_last_bell_events(raw: object) -> tuple[str, ...]:
    """Split ``lastBellEvents`` into its raw stamps, in the delivered order.

    The state is text of ``YYYYMMDDHHMMSS`` stamps separated by ``|``
    [D §Intercom 3510-3513]. Malformed members are dropped and an unusable
    payload yields the empty list; the *absence* of the state is the consumer's
    unknown, so no conversion is guessed and no timezone is applied
    (intercom §States, LC-A.10-6 for the "oldest first" order).
    """
    if not isinstance(raw, str):
        return ()
    return tuple(member for member in (part.strip() for part in raw.split("|")) if _is_bell_stamp(member))


def secured_details_request(uuid: str) -> str:
    """Build the secured-details request for a control address.

    [D §Secured Details 933-935] The request is the fixed word at the control
    address; the session operation ``secured_details(uuid)`` owns sending it
    on the encrypted path (``docs/contract.md`` decision 1).
    """
    # An int past the interpreter's digit limit would raise a bare
    # ``ValueError`` from the f-string below; refuse it typed first (review
    # L.5g Major 1, README §Arguments out of range).
    _refuse_unspellable_integer(uuid)
    return f"jdev/sps/io/{uuid}/{INTERCOM_SECURED_DETAILS_ACTION}"


@dataclass(frozen=True, slots=True, kw_only=True)
class StreamAddressParts:
    """The addresses a stream URL placeholder is resolved against.

    ``remote_host`` is transport's ``dyndns_hostname(ip, serial, cloud_domain)``
    (transport.md §2.4) — the intercom layer never builds that host itself, and
    the adopted data-centre domain is part of it [P — CG-G10-13 interim rule].
    """

    resolved_ip: str = ""
    remote_host: str = ""
    remote_port: int | None = None

    def __repr__(self) -> str:
        """Print nothing: every part is a host, an ip or a port (never shown)."""
        return hidden_repr(self, ())


@dataclass(frozen=True, slots=True, kw_only=True)
class _ChannelCredentials:
    """One channel's user/password pair; never rendered, never compared."""

    user: str = ""
    password: str = ""

    def __repr__(self) -> str:
        """Return a ``repr`` naming both fields and carrying neither value (AGENTS rule 2)."""
        return hidden_repr(self, ())


@dataclass(frozen=True, slots=True, kw_only=True)
class SecuredDetails:
    """The non-credential half of a ``securedDetails`` reply, plus one accessor.

    [D §Intercom 3470-3503] The credential pairs are held in fields excluded
    from ``repr`` and equality, so the ``repr``/``str`` of this record is
    safe to log and only :meth:`credential` reaches the values
    (access-security §Credential-bearing fields, AGENTS rule 2). The
    addresses are hidden from the ``repr`` too: URL syntax allows a
    user/password pair in the userinfo of any URL, so the library treats
    the stream URL as credential-bearing wherever one may sit — a safe
    default that needs no live check [I]. No field of this record is
    printable and the serialiser refuses it outright (SR-7.4).
    """

    stream_url: str = ""
    alert_image: str = ""
    sip_host: str = ""
    _video: _ChannelCredentials = field(default_factory=_ChannelCredentials, repr=False, compare=False)
    _audio: _ChannelCredentials = field(default_factory=_ChannelCredentials, repr=False, compare=False)

    def __repr__(self) -> str:
        """Return a ``repr`` naming every field and carrying no value: the URL can hold credentials."""
        return hidden_repr(self, ())

    @property
    def has_video_credentials(self) -> bool:
        """Report whether the video channel carries any credential at all."""
        return bool(self._video.user or self._video.password)

    @property
    def has_audio_credentials(self) -> bool:
        """Report whether the SIP channel carries any credential at all."""
        return bool(self._audio.user or self._audio.password)

    def credential(self, channel: str) -> tuple[str, str]:
        """Return the ``(user, password)`` pair of one channel.

        This is the only accessor; an unknown channel name is an enumeration
        refusal, so a typo cannot silently return the other channel's pair.
        The refusal spells the channel message-safe, so a value whose own
        ``repr`` raises or an integer past the interpreter's integer-string
        limit refuses with the typed word instead of the value's own
        exception (review L.5m follow-up).
        """
        if channel == _VIDEO_CHANNEL:
            return (self._video.user, self._video.password)
        if channel == _AUDIO_CHANNEL:
            return (self._audio.user, self._audio.password)
        msg = f"unknown secured-details channel {_spellable(channel)}"
        raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)

    def resolve_stream_url(self, parts: StreamAddressParts) -> str:
        """Replace the stream URL's placeholders textually [D §Intercom 3475-3489].

        ``cloudDNS`` becomes the resolved Miniserver IP and ``remoteConnect``
        becomes ``{host}:{port}`` from the Remote Connect lookup the transport
        owns — with the *adopted* data-centre domain inside that host, never a
        hard-coded ``loxonecloud.com`` (vector ``ctl-ic-007``).
        """
        url = self.stream_url
        url = url.replace(_CLOUD_DNS_PLACEHOLDER, parts.resolved_ip)
        authority = parts.remote_host
        if parts.remote_port is not None:
            authority = f"{authority}:{parts.remote_port}"
        return url.replace(_REMOTE_CONNECT_PLACEHOLDER, authority)


def _channel(payload: object) -> dict[str, object]:
    """Return one reply section, or an empty one when it is not an object."""
    return dict(payload) if isinstance(payload, Mapping) else {}


def parse_secured_details(raw: object) -> SecuredDetails | None:
    """Decode a ``securedDetails`` reply into :class:`SecuredDetails`.

    The reply is a JSON object with ``videoInfo`` (``streamUrl``, optional
    ``alertImage``, ``user``, ``pass``) and ``audioInfo`` (``host``, optional
    ``user``, ``pass``) [D §Intercom 3470-3503]. The envelope itself has never
    been captured here, so the one documented guess is kept: a payload with a
    top-level ``streamUrl`` and no ``videoInfo`` wrapper *is* the video info
    [I — LC-A.10-6]. Text that is not JSON, and JSON that is not an object,
    refuse with ``not_an_object`` (README §Refusal words); an empty payload is
    *no information*.
    """
    payload = raw
    if payload is None:
        return None
    if isinstance(payload, str):
        text = payload.strip()
        if not text:
            return None
        try:
            payload = json.loads(text)
        except ValueError:
            msg = "secured details reply is not JSON"
            raise LoxoneProtocolError(msg, reason=ErrorReason.NOT_AN_OBJECT) from None
    if not isinstance(payload, Mapping):
        msg = "secured details reply is not a JSON object"
        raise LoxoneProtocolError(msg, reason=ErrorReason.NOT_AN_OBJECT)
    video = _channel(payload.get(_VIDEO_SECTION))
    if not video and "streamUrl" in payload:
        video = dict(payload)
    audio = _channel(payload.get(_AUDIO_SECTION))
    return SecuredDetails(
        stream_url=text_or_empty(video.get("streamUrl")),
        alert_image=text_or_empty(video.get("alertImage")),
        sip_host=text_or_empty(audio.get("host")),
        _video=_ChannelCredentials(user=text_or_empty(video.get("user")), password=text_or_empty(video.get("pass"))),
        _audio=_ChannelCredentials(user=text_or_empty(audio.get("user")), password=text_or_empty(audio.get("pass"))),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class IntercomOutput:
    """One ``Pushbutton`` output of an intercom [D §Intercom 3527-3530]."""

    uuid_action: str
    name: str
    active_state_uuid: str | None = None

    @property
    def pulse_command(self) -> str:
        """Return the door-strike word: one impulse, never a held ``on``.

        A held ``on`` keeps the strike energised is another client's field
        guidance [X]; ``pulse`` is handled by the outputs since 8.0
        [D §Intercom 3529-3530, LC-A.10-6 to confirm on hardware].
        """
        return "pulse"

    def __repr__(self) -> str:
        """Print the two uuids; the output name is project text (never shown)."""
        return hidden_repr(self, ("uuid_action", "active_state_uuid"))


def _pushbutton_output(sub: Control) -> IntercomOutput | None:
    """Read one sub-control as an intercom output, or nothing when it is not one.

    The match is on the wire ``type``, so no other control class has to be
    loaded to read an intercom [D §Intercom 3527-3530].
    """
    if sub.type != _PUSHBUTTON_TYPE:
        return None
    return IntercomOutput(
        uuid_action=sub.uuid_action,
        name=sub.name,
        active_state_uuid=sub.states.get(_PUSHBUTTON_ACTIVE_STATE) or None,
    )


def _outputs(control: Control) -> tuple[IntercomOutput, ...]:
    """Return the ``Pushbutton`` outputs of an intercom, in sub-control order."""
    return tuple(output for output in (_pushbutton_output(sub) for sub in control.sub_controls) if output is not None)


def _answer_texts(payload: object) -> tuple[str, ...]:
    """Read the v2 ``answers`` state through every shape this repository has seen.

    The document states only "Array of Answers" [D §IntercomV2 3581-3582]; the
    JSON-string, ``details``-copy and uuid-only shapes are decoder tolerance
    for payloads never captured here [I — LC-A.10-6]. An entry that is only a
    uuid yields no text.
    """
    texts = [text for entry in _answer_entries(payload) if (text := _answer_entry(entry))]
    return tuple(texts)


def _answer_entries(payload: object) -> tuple[object, ...]:
    """Return the answer entries of whichever shape arrived."""
    if isinstance(payload, str):
        text = payload.strip()
        if text.startswith(("[", "{")):
            try:
                payload = json.loads(text)
            except ValueError:
                return (text,) if text else ()
        else:
            return (text,) if text else ()
    if isinstance(payload, Mapping):
        nested = payload.get(_ANSWERS_STATE)
        return _answer_entries(nested) if nested is not None else (payload,)
    if isinstance(payload, list):
        return tuple(payload)
    return ()


def _answer_entry(entry: object) -> str:
    """Return the text of one answer entry, or the empty string for none."""
    if isinstance(entry, dict):
        for key in ("answer", "text", "value"):
            candidate = entry.get(key)
            if isinstance(candidate, str) and candidate:
                return candidate
        return ""
    text = text_or_empty(entry)
    return "" if not text or _is_loxone_id(text) else text


def _is_loxone_id(text: str) -> bool:
    """Report whether an entry is nothing but a Loxone object id.

    The id shape belongs to ``docs/spec/structure.md`` SR-4.3: four lowercase
    hex groups of 8-4-4-16. An answer entry in that shape carries no text
    [I — LC-A.10-6].
    """
    groups = text.casefold().split("-")
    if len(groups) != len(_ID_GROUP_LENGTHS):
        return False
    return all(
        len(group) == width and all(char in _HEX_DIGITS for char in group)
        for group, width in zip(groups, _ID_GROUP_LENGTHS, strict=True)
    )


class Intercom(Control):
    """The Loxone Intercom [D §Intercom 3439-3530]."""

    loxone_type: ClassVar[str] = "Intercom"

    @property
    def outputs(self) -> tuple[IntercomOutput, ...]:
        """Return the pushbutton outputs (ids 0-3) [D §Intercom 3527-3528]."""
        return _outputs(self)

    @property
    def stores_bell_images(self) -> bool:
        """Report whether recorded bell images are fetchable, 8.3+ [D §Intercom 3460-3463]."""
        return digital_state(self.details.get(_BELL_IMAGES_DETAIL)) is True

    @staticmethod
    def bell_active(raw: object) -> bool | None:
        """Decode a ``bell`` value (see :func:`bell_active`)."""
        return bell_active(raw)

    @staticmethod
    def last_bell_events(raw: object) -> tuple[str, ...]:
        """Split ``lastBellEvents`` (see :func:`parse_last_bell_events`)."""
        return parse_last_bell_events(raw)

    def answer_command(self) -> str:
        """Return the word that deactivates the bell [D §Intercom 3525-3526]."""
        return "answer"

    @staticmethod
    def secured_details_request(uuid: str) -> str:
        """Build the secured-details request (see :func:`secured_details_request`)."""
        return secured_details_request(uuid)

    @staticmethod
    def parse_secured_details(raw: object) -> SecuredDetails | None:
        """Decode a secured-details reply (see :func:`parse_secured_details`)."""
        return parse_secured_details(raw)

    @staticmethod
    def resolve_stream_url(details: SecuredDetails, parts: StreamAddressParts) -> str:
        """Resolve the stream URL placeholders of ``details`` (see :meth:`SecuredDetails.resolve_stream_url`)."""
        return details.resolve_stream_url(parts)


class IntercomV2(Control):
    """The Loxone Intercom V2 [D §IntercomV2 3531-3631]."""

    loxone_type: ClassVar[str] = "IntercomV2"

    @property
    def outputs(self) -> tuple[IntercomOutput, ...]:
        """Return the pushbutton outputs (ids 0-N) [D §IntercomV2 3624-3625]."""
        return _outputs(self)

    @staticmethod
    def answers(raw: object) -> tuple[str, ...]:
        """Decode one delivery of the live ``answers`` state (see :func:`_answer_texts`).

        Finding L-M15: this used to be a property reading ``self.states``,
        which the parser only ever fills with ``name → uuid`` text
        (structure §SR-4.1), so the decoder never saw a payload and the
        property always returned ``()``.

        What a subscriber callback receives is a
        :class:`aioloxone.contract.StateValue`, and :meth:`answers` takes it
        as it arrives — the payload is its ``value``. The state uuid is
        optional, so narrow it first, and use the decoded tuple inside the
        callback: the push API discards what a synchronous callback returns
        (contract CG-1) ::

            uuid = intercom.answers_state_uuid
            if uuid is not None:

                def on_answers(state: StateValue) -> None:
                    show(intercom.answers(state))

                client.subscribe(uuid, on_answers)

        Both spellings decode identically, ``answers(state)`` and
        ``answers(state.value)``, because the push API's delivery is what a
        caller actually holds (finding P.11b-9). This example is checked by
        strict mypy and run in ``tests/controls/test_intercom.py`` (review
        P.11b item 6). The ``answers`` state is expected on the **text**
        table, and which of its shapes a real project sends is the open live
        check **LC-A.10-6**.
        """
        return _answer_texts(raw.value if isinstance(raw, StateValue) else raw)

    @property
    def answers_state_uuid(self) -> str | None:
        """Return the uuid of the ``answers`` state [D §IntercomV2 3581-3582]."""
        return self.states.get(_ANSWERS_STATE) or None

    @property
    def address_state_uuid(self) -> str | None:
        """Return the uuid of the ``address`` state [D §IntercomV2 3579-3580]."""
        return self.states.get(_ADDRESS_STATE) or None

    @staticmethod
    def bell_active(raw: object) -> bool | None:
        """Decode a ``bell`` value (see :func:`bell_active`)."""
        return bell_active(raw)

    @staticmethod
    def device_state(raw: object) -> IntercomDeviceState | None:
        """Decode ``deviceState`` by table; an unnamed code is *unknown* [D §IntercomV2 3591-3595]."""
        code = as_whole_number(raw)
        if code is None:
            return None
        return INTERCOM_DEVICE_STATES.get(code, IntercomDeviceState.UNKNOWN)

    @staticmethod
    def muted(raw: object) -> bool | None:
        """Decode ``muted`` — the Qb output [D §IntercomV2 3583-3584]."""
        return digital_state(raw)

    def answer_command(self) -> str:
        """Return the word that deactivates the bell [D §IntercomV2 3607-3608]."""
        return "answer"

    def mute_command(self, *, muted: bool) -> str:
        """Build ``mute/1`` or ``mute/0`` for the control block [D §IntercomV2 3612-3613]."""
        return "mute/1" if muted else "mute/0"

    def play_answer_command(self, index: int) -> str:
        """Build ``playTts/{idx}`` for one answer text [D §IntercomV2 3609-3611].

        The index is an enumeration of the delivered answers, so a negative or
        non-integral index names nothing and refuses instead of sending.
        """
        whole = as_whole_number(index)
        if whole is None or whole < 0:
            msg = "answer index must be a non-negative integer"
            raise LoxoneArgumentError(msg, reason=ErrorReason.ARGUMENT_OUT_OF_RANGE)
        return f"playTts/{whole}"

    @staticmethod
    def stream_url_from_address(address: str) -> str:
        """Build the direct MJPG stream URL of a v2 device.

        [X — another client's knowledge, not a structure-file fact; LC-A.10-6
        asks a volunteer to confirm it. This one constant is the flip point, so
        a confirmed negative deletes it.]
        """
        return f"http://{address}{_STREAM_PATH_FROM_ADDRESS}"


#: The intercom types this module registers with the area registry.
TYPES: tuple[type[Control], ...] = (Intercom, IntercomV2)
