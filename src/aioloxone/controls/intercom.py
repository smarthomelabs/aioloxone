"""Intercom v1/v2: door stations, bells, outputs and secured details.

Typed :class:`~aioloxone.structure.model.Control` subclasses plus the pure
helpers for the doorbell state, the missed-bell list, the Pushbutton
outputs and the encrypted ``securedDetails`` reply with its stream URL and
credentials. Evidence tags per skill ``loxone-protocol``: [D] *Structure
File* v17 (line numbers of the local text export), [O] observed on the
maintainer's Miniserver fw 17.2.8.28, [X] the PyLoxone fork at
``d266d8e`` or another third-party implementation, [I] inferred — behind
a named helper with a ``LIVE-CHECKS.md`` entry.

Facts this module rests on (SF v17 line numbers):

* Intercom (SF 3439-3530): details ``deviceType``, ``videoInfo``/
  ``audioInfo`` empty since 8.1 — their content moved to
  ``securedDetails`` [D SF 3448-3459]; states ``bell`` 0/1,
  ``lastBellEvents`` (``YYYYMMDDHHMMSS`` stamps separated by ``|``,
  unanswered rings) [D SF 3496-3504], ``version``, ``lastBellTimestamp``
  (12.2.9.14) [D SF 3505-3511]; command ``answer`` deactivates the bell
  [D SF 3519-3520]; sub-controls 0-3 of type ``Pushbutton`` (``pulse``
  since 8.0) [D SF 3524-3526].
* Secured details (SF 3461-3494): ``videoInfo`` with ``alertImage``,
  ``streamUrl`` (mjpg or jpg; the URL may carry ``cloudDNS`` or
  ``remoteConnect`` placeholders that must be replaced [D SF 3467-3479]),
  ``user``/``pass``, and ``audioInfo`` with SIP ``host``/``user``/``pass``
  [D SF 3484-3494]. The request must travel on the encrypted path
  (``jdev/sps/io/{uuid}/securedDetails``) [D SF "Secured Details", R4
  §2.6]; the reply shape on the wire has not been captured here:
  LC-A.10-6.
* IntercomV2 (SF 3531-3631): states ``bell``, ``address`` (resolved IP),
  ``answers`` (array), ``muted`` (the Qb output), ``deviceState``
  0-3 [D SF 3576-3602]; commands ``answer``, ``playTts/{idx}``,
  ``mute/{0|1}``, ``setAnswers/...`` and the video-setting commands
  [D SF 3603-3625]; outputs again ``Pushbutton`` sub-controls [D SF
  3629-3630]. The v2 stream path ``http://<address>/mjpg/video.mjpg`` is
  third-party knowledge [X homebridge-loxone-proxy, verification debt 6]
  — LC-A.10-6.
* ``lastBellEvents`` timestamps carry no timezone in the document
  [D SF 3499]; whether they are Miniserver-local is [I] — LC-A.10-6 keeps
  the raw string authoritative.
* Bell decoding ``float(value) >= 0.5`` is the fork's [X ``event.py:45``]
  — LC-A.10-6.

This package builds and parses only; sending the encrypted request is
A.6's encrypted path, and the owner's contract decision keeps
``secured_details(uuid)`` a session contract operation (docs/contract.md,
"Decisions from the owner's contract review") — no second API is added
here. ``securedDetails`` is *not* a streamed state, so A.8's credential
state rule (``structure/index.py``) does not see its passwords: hiding
them is this module's ``__repr__`` plus the callers' duty (B.22, B.29).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar, Final

# Order matters (see security.py): the structure package must be loaded
# before this module can be imported from the middle of the controls
# package's own import of it.
from aioloxone.structure.model import Control

from ._shared import raw_bool, raw_number

if TYPE_CHECKING:
    from collections.abc import Iterable

    from aioloxone.structure.model import JsonValue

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

#: The Loxone type names both intercom generations report on the wire [D].
INTERCOM_TYPES: Final = ("Intercom", "IntercomV2")

#: The action word of the encrypted secured-details request [D SF 3461].
#: A.6 sends it on the encrypted path; this package only builds it.
INTERCOM_SECURED_DETAILS_ACTION: Final = "securedDetails"

#: Stream-path placeholders the ``streamUrl`` may carry instead of a host
#: [D SF 3470-3479].
CLOUD_DNS_PLACEHOLDER: Final = "cloudDNS"
REMOTE_CONNECT_PLACEHOLDER: Final = "remoteConnect"

#: The third-party v2 stream path suffix [X homebridge-loxone-proxy,
#: verification debt 6] — unverified, LC-A.10-6.
V2_STREAM_SUFFIX: Final = "/mjpg/video.mjpg"

_BELL_EVENT_LENGTH: Final = 14  # YYYYMMDDHHMMSS [D SF 3499]
_BELL_RING_THRESHOLD: Final = 0.5  # [I fork event.py:45] any non-idle value
_MAX_BELL_MONTH: Final = 12  # calendar bounds for the stamp, not protocol
_MAX_BELL_DAY: Final = 31


def bell_active(raw: object) -> bool | None:
    """Decode the ``bell`` state: ``True`` ringing, ``False`` idle, ``None`` unreadable.

    [D SF 3496-3497] ``0`` = not ringing, ``1`` = ringing. [I, fork
    ``event.py:45-49``] any value of at least 0.5 counts as ringing — the
    threshold has not been observed with other values: LC-A.10-6. A
    rising edge, not the level, is a ring; edge detection and the
    after-reconnect baseline are the integration's (B.16).
    """
    number = raw_number(raw)
    if number is None:
        return None
    return number >= _BELL_RING_THRESHOLD


def parse_last_bell_events(raw: object) -> tuple[str, ...]:
    """Split ``lastBellEvents`` into its ``YYYYMMDDHHMMSS`` stamps, oldest first.

    The format and pipe separation are [D SF 3510-3513]. "Oldest first"
    is [I]: the document's example is ascending but never states the
    order — LC-A.10-6. The document gives no timezone [D]; whether the
    Miniserver stamps local time is [I] (LC-A.10-6), so the raw strings
    stay authoritative — parse them with the Miniserver's zone when you
    need an instant (e.g. for ``camimage/{uuidAction}/{timestamp}``
    [D SF 3514-3515]).
    Malformed fields are dropped; an unusable payload gives the empty
    tuple.
    """
    if not isinstance(raw, str) or not raw.strip():
        return ()
    events: list[str] = []
    for part in raw.split("|"):
        text = part.strip()
        if len(text) != _BELL_EVENT_LENGTH or not text.isdigit():
            continue
        month, day = int(text[4:6]), int(text[6:8])
        if not 1 <= month <= _MAX_BELL_MONTH or not 1 <= day <= _MAX_BELL_DAY:
            continue
        events.append(text)
    return tuple(events)


def secured_details_request(uuid: str) -> str:
    """Build the secured-details request path for one intercom [D SF 3461, R4 §2.6].

    ``jdev/sps/io/{uuid}/securedDetails`` — the reply carries the stream
    URL and the credentials, so the request must travel on the encrypted
    path (A.6 sends it; the owner's contract review keeps
    ``secured_details(uuid)`` as the session operation). The ``uuid`` is a
    Loxone id, not a secret.
    """
    if not uuid:
        msg = "secured_details_request needs a non-empty uuid"
        raise ValueError(msg)
    return f"jdev/sps/io/{uuid}/{INTERCOM_SECURED_DETAILS_ACTION}"


def _text(mapping: Mapping[str, JsonValue], key: str) -> str:
    value = mapping.get(key)
    return value if isinstance(value, str) else ""


@dataclass(frozen=True, slots=True, kw_only=True)
class StreamAddressParts:
    """The two replacement bases for a ``streamUrl`` placeholder [D SF 3470-3479]."""

    resolved_ip: str = ""
    """Current resolved Miniserver IP — replaces ``cloudDNS``."""

    remote_host: str = ""
    """Current Remote-Connect hostname — replaces the host of ``remoteConnect``."""

    remote_port: int | None = None
    """Current Remote-Connect port — replaces the port of ``remoteConnect``."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SecuredDetails:
    """The decrypted ``securedDetails`` reply of an intercom [D SF 3461-3494].

    ``user``/``pass`` of both channels are credentials: they never appear
    in ``repr()``/``str()`` (a test greps the formatted output) and only
    :meth:`credential` hands them out on purpose. The whole object must
    never be logged, cached in diagnostics or placed on an event bus
    (AGENTS.md rule 2).
    """

    stream_url: str = ""
    alert_image: str = ""
    sip_host: str = ""
    _video_user: str = field(default="", repr=False)
    _video_pass: str = field(default="", repr=False)
    _audio_user: str = field(default="", repr=False)
    _audio_pass: str = field(default="", repr=False)

    @property
    def has_video_credentials(self) -> bool:
        """Whether the reply carried a video user *and* password."""
        return bool(self._video_user and self._video_pass)

    @property
    def has_audio_credentials(self) -> bool:
        """Whether the reply carried an audio (SIP) user *and* password."""
        return bool(self._audio_user and self._audio_pass)

    def credential(self, channel: str) -> tuple[str, str]:
        """Return ``(user, pass)`` for ``"video"`` or ``"audio"``.

        The values are credentials — the caller (B.22's camera/image)
        must treat them like a password: no logs, no diagnostics.
        """
        if channel == "video":
            return (self._video_user, self._video_pass)
        if channel == "audio":
            return (self._audio_user, self._audio_pass)
        msg = f"unknown secured-details channel {channel!r}"
        raise ValueError(msg)

    def resolve_stream_url(self, parts: StreamAddressParts) -> str:
        """Replace the ``cloudDNS``/``remoteConnect`` placeholders [D SF 3470-3479].

        ``cloudDNS`` becomes the resolved Miniserver IP. For
        ``remoteConnect`` the host *and* port become
        ``https://{adoptedip}.{snr}.dyndns.loxonecloud.com:{port}`` — the
        caller resolves that hostname (A.6/A.15 own Remote Connect, so
        this helper takes the text, it never looks anything up). When the
        matching part is missing the URL is returned unchanged.
        """
        url = self.stream_url
        if CLOUD_DNS_PLACEHOLDER in url and parts.resolved_ip:
            url = url.replace(CLOUD_DNS_PLACEHOLDER, parts.resolved_ip)
        if REMOTE_CONNECT_PLACEHOLDER in url and parts.remote_host and parts.remote_port is not None:
            url = url.replace(REMOTE_CONNECT_PLACEHOLDER, f"{parts.remote_host}:{parts.remote_port}")
        return url

    def __repr__(self) -> str:
        """Format without the credentials: names of the channels, never their values."""
        video = "set" if self.has_video_credentials else "none"
        audio = "set" if self.has_audio_credentials else "none"
        return (
            f"SecuredDetails(stream_url={self.stream_url!r}, alert_image={self.alert_image!r}, "
            f"sip_host={self.sip_host!r}, video_credentials={video}, audio_credentials={audio})"
        )


def parse_secured_details(raw: object) -> SecuredDetails | None:
    """Parse a ``securedDetails`` reply body (JSON text or loaded mapping).

    [D SF 3461-3494] the shape is ``{"videoInfo": {...}, "audioInfo":
    {...}}``. [I] The exact reply envelope has not been captured here
    (LC-A.10-6): if the payload carries no ``videoInfo`` but ``streamUrl``
    at its top level, the payload itself is read as the video info — the
    one guess this parser makes, behind this named helper. An unusable
    payload gives ``None``.
    """
    payload: object = raw
    if isinstance(payload, (bytes, bytearray)):
        payload = payload.decode("utf-8", "replace")
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            return None
    if not isinstance(payload, Mapping):
        return None
    video = payload.get("videoInfo")
    if not isinstance(video, Mapping):
        video = payload if "streamUrl" in payload else {}
    audio = payload.get("audioInfo")
    if not isinstance(audio, Mapping):
        audio = {}
    return SecuredDetails(
        stream_url=_text(video, "streamUrl"),
        alert_image=_text(video, "alertImage"),
        sip_host=_text(audio, "host"),
        _video_user=_text(video, "user"),
        _video_pass=_text(video, "pass"),
        _audio_user=_text(audio, "user"),
        _audio_pass=_text(audio, "pass"),
    )


class IntercomDeviceState(StrEnum):
    """``deviceState`` of an IntercomV2 [D SF 3596-3601]."""

    UNKNOWN = "unknown"
    OK = "ok"
    REBOOTING = "rebooting"
    INITIALIZING = "initializing"


_DEVICE_STATE_BY_CODE: Final[Mapping[int, IntercomDeviceState]] = {
    0: IntercomDeviceState.UNKNOWN,
    1: IntercomDeviceState.OK,
    2: IntercomDeviceState.REBOOTING,
    3: IntercomDeviceState.INITIALIZING,
}


def _device_state(raw: object) -> IntercomDeviceState | None:
    number = raw_number(raw)
    if number is None:
        return None
    return _DEVICE_STATE_BY_CODE.get(int(number), IntercomDeviceState.UNKNOWN)


@dataclass(frozen=True, slots=True, kw_only=True)
class IntercomOutput:
    """One intercom output: a ``Pushbutton`` sub-control [D SF 3524-3526, 3629-3630].

    ``pulse_command`` is ``pulse`` — the fork's door-strike lesson:
    a switch holding ``on`` kept the strike energised (0.10.x, #466);
    since 8.0 the intercom honours ``pulse`` [D SF 3526].
    """

    uuid_action: str
    name: str
    active_state_uuid: str | None = None

    @property
    def pulse_command(self) -> str:
        """``pulse`` — one impulse on the output [D SF 3526]."""
        return "pulse"


def _intercom_outputs(control: Control) -> tuple[IntercomOutput, ...]:
    """Collect the Pushbutton sub-controls of an intercom, in structure order."""
    outputs: list[IntercomOutput] = []
    for sub in control.sub_controls:
        # Match the wire type field: until the Pushbutton class is
        # registered the generic instance reports loxone_type "", but its
        # declared type is still "Pushbutton" [D SF 3524].
        if sub.type != "Pushbutton":
            continue
        if not sub.uuid_action:
            continue
        outputs.append(
            IntercomOutput(
                uuid_action=sub.uuid_action,
                name=sub.name or sub.uuid_action,
                active_state_uuid=sub.states.get("active") or None,
            )
        )
    return tuple(outputs)


def _answers_of(control: Control) -> tuple[str, ...]:
    """Read the ``answers`` array: typed detail first, raw-state fallback [D SF 3584]."""
    raw_states = control.raw.get("states")
    raw_answers = raw_states.get("answers") if isinstance(raw_states, Mapping) else None
    candidates: Iterable[object] = (control.details.get("answers"), raw_answers)
    for candidate in candidates:
        payload = candidate
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except ValueError:
                continue
        if isinstance(payload, list):
            return tuple(item for item in payload if isinstance(item, str))
    return ()


class Intercom(Control):
    """Loxone Intercom (v1, Door Controller) — SF v17 3439-3530."""

    loxone_type: ClassVar[str] = "Intercom"

    @property
    def outputs(self) -> tuple[IntercomOutput, ...]:
        """The 0-3 ``Pushbutton`` outputs [D SF 3524-3526]."""
        return _intercom_outputs(self)

    @property
    def stores_bell_images(self) -> bool:
        """``details.lastBellEventImages`` — the Miniserver stores bell pictures [D SF 3453-3456, since 8.3]."""
        return bool(self.details.get("lastBellEventImages"))

    @staticmethod
    def bell_active(raw: object) -> bool | None:
        """Decode a pushed ``bell`` value — see :func:`bell_active`."""
        return bell_active(raw)

    @staticmethod
    def last_bell_events(raw: object) -> tuple[str, ...]:
        """Split a pushed ``lastBellEvents`` value — see :func:`parse_last_bell_events`."""
        return parse_last_bell_events(raw)

    def answer_command(self) -> str:
        """``answer`` — deactivate the bell [D SF 3519-3520]."""
        return "answer"

    @staticmethod
    def secured_details_request(uuid: str) -> str:
        """Encrypted request path — see :func:`secured_details_request`."""
        return secured_details_request(uuid)

    @staticmethod
    def parse_secured_details(raw: object) -> SecuredDetails | None:
        """Parse the reply — see :func:`parse_secured_details`."""
        return parse_secured_details(raw)

    @staticmethod
    def resolve_stream_url(details: SecuredDetails, parts: StreamAddressParts) -> str:
        """Replace the URL placeholders — see :meth:`SecuredDetails.resolve_stream_url`."""
        return details.resolve_stream_url(parts)


class IntercomV2(Control):
    """Loxone Intercom Gen 2 — SF v17 3531-3631.

    ``details.serialNo`` is a device serial [D SF 3543]: redact it before
    it enters a log or fixture (skill ``untrusted-input``); this class
    deliberately offers no accessor for it.
    """

    loxone_type: ClassVar[str] = "IntercomV2"

    @property
    def outputs(self) -> tuple[IntercomOutput, ...]:
        """The 0-N ``Pushbutton`` outputs [D SF 3629-3630]."""
        return _intercom_outputs(self)

    @property
    def answers(self) -> tuple[str, ...]:
        """The configured answer texts [D SF 3584].

        The document files ``answers`` under *States*, real structure files
        under *details* [O fork fixture] — both are read, the typed
        ``details`` mapping first; a JSON-string form is accepted.
        """
        return _answers_of(self)

    @property
    def address_state_uuid(self) -> str | None:
        """The ``address`` state uuid (the device's resolved IP) [D SF 3574-3576]."""
        return self.states.get("address") or None

    @staticmethod
    def bell_active(raw: object) -> bool | None:
        """Decode a pushed ``bell`` value — see :func:`bell_active`."""
        return bell_active(raw)

    @staticmethod
    def device_state(raw: object) -> IntercomDeviceState | None:
        """Decode ``deviceState`` (0-3, newer codes → ``UNKNOWN``) [D SF 3596-3601]."""
        return _device_state(raw)

    @staticmethod
    def muted(raw: object) -> bool | None:
        """Decode the ``muted`` (Qb) flag [D SF 3586-3587]."""
        return raw_bool(raw)

    def answer_command(self) -> str:
        """``answer`` — deactivate the bell [D SF 3603-3604]."""
        return "answer"

    def mute_command(self, *, muted: bool) -> str:
        """``mute/1`` / ``mute/0`` — mute or unmute the control block [D SF 3609-3610]."""
        return "mute/1" if muted else "mute/0"

    def play_answer_command(self, index: int) -> str:
        """``playTts/{idx}`` — play answer number ``idx`` [D SF 3606-3608]."""
        if index < 0:
            msg = f"answer index must be >= 0, got {index}"
            raise ValueError(msg)
        return f"playTts/{index}"

    @staticmethod
    def stream_url_from_address(address: str) -> str:
        """Build the third-party v2 stream URL ``http://{address}/mjpg/video.mjpg`` [X].

        [I→LC-A.10-6, verification debt 6] the stream path is *not* in the
        structure file; this is homebridge-loxone-proxy's observation,
        kept behind one helper so a live check can flip it in one place.
        """
        return f"http://{address}{V2_STREAM_SUFFIX}"


TYPES: tuple[type[Control], ...] = (Intercom, IntercomV2)
