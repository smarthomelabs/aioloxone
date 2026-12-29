"""Protocol and connection constants, and the diagnostic value carrier.

Every value here is a *single source* (``docs/spec/protocol.md`` §10.5): the
auth state machine, the transport, the command builders and the fake Miniserver
read these instead of restating a number. Citations name the spec section and,
where the spec cites it, the Loxone page it rests on.

The module also carries :class:`ProtocolDiagnostic`, the structured *value*
``docs/spec/protocol.md`` §10.1 requires: the protocol layer survives some
malformations and returns them, it never logs (owner decision N5). This layer
imports nothing outside the standard library and logs nothing
(``AGENTS.md`` rule 4).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = [
    "AES_KEY_SIZE",
    "CLIENT_INFO",
    "CLIENT_UUID",
    "IV_BYTES",
    "JSON_WEB_MIN_FIRMWARE",
    "LL_AUTH_COMMAND_WORDS",
    "LL_CODE_OK",
    "MAX_REFRESH_DELAY",
    "SALT_BYTES",
    "SALT_MAX_AGE_SECONDS",
    "SALT_MAX_USE_COUNT",
    "SECURED_COMMAND_TIMEOUT",
    "TOKEN_PERMISSION",
    "TOKEN_REFRESH_MAX_FAILURES",
    "TOKEN_REUSE_MIN_SECONDS",
    "ProtocolDiagnostic",
]

#: The websocket message and logical-body ceiling (transport §6.5). Private:
#: the public tuning alias lives in ``transport.tuning``.
_MAX_MESSAGE_SIZE: Final[int] = 64 * 1024 * 1024

#: AES key length in bytes. ``auth.md`` §2.1: the client generates a fresh
#: AES-256 key — 32 bytes — and IV per socket.
AES_KEY_SIZE: Final[int] = 32

#: Initialisation-vector length in bytes. ``auth.md`` §2.1 (16 bytes, [D v16
#: p. 27]); there is no per-message IV on the wire (``auth.md`` §7.1).
IV_BYTES: Final[int] = 16

#: Length in **bytes** of the per-message salt. ``auth.md`` §5.1: a short hex
#: string, 2 random bytes printed as 4 lower-case hex digits, which is what
#: Loxone's own client generates ([X, ``generateSalt``]). This is the message
#: salt, *not* the ``getkey2``/``getvisusalt`` challenge salt.
SALT_BYTES: Final[int] = 2

#: Rotations after this many encrypted commands. ``auth.md`` §5.2 step 3
#: (``SALT_MAX_COMMANDS`` is the spec-side alias; the snapshot name is kept).
SALT_MAX_USE_COUNT: Final[int] = 100

#: Rotations after this many seconds — 1 h, stated as the spec states it
#: (``auth.md`` §5.2 step 2, which is the salt-change rule of Loxone's own
#: client [X]).
#:
#: The annotation is a bare ``Final`` on purpose: the committed interface
#: snapshot fixes this name's type as unknown, and this module states the value
#: in the unit the spec gives instead of re-annotating a shipped name
#: (WP-R.3 round 2, item 6). Consumers see ``int``.
SALT_MAX_AGE_SECONDS: Final = 60 * 60

#: Seconds a secured-command queue entry may wait for its release slot
#: before it is dropped with reason ``secured-queue-expiry`` — ``auth.md``
#: §6.4, mirrored by ``transport.md`` §5.3.
SECURED_COMMAND_TIMEOUT: Final[int] = 30

#: Token permission this library always requests: 4 (app, weeks).
#: ``auth.md`` §4.2 [P on D v16 p. 30].
TOKEN_PERMISSION: Final[int] = 4

#: Upper bound in seconds on the refresh delay computed from a token's
#: remaining lifetime. ``auth.md`` §4.6 and its §10 constant row: 1 day, with
#: the delay itself ``0.9 * remaining`` capped at this value [X,
#: ``modules/TokenHandler.js`` ``MAX_REFRESH_DELAY``]. Bare ``Final`` for the
#: same reason as :data:`SALT_MAX_AGE_SECONDS`; consumers see ``int``.
MAX_REFRESH_DELAY: Final = 24 * 60 * 60

#: Consecutive refresh failures after which the attempt fails with the token
#: kept. ``auth.md`` §4.6 and the §4.10 row ``refreshing.failures-exhausted``.
TOKEN_REFRESH_MAX_FAILURES: Final[int] = 3

#: Minimum seconds between reusing a token-verification key, a reuse guard of
#: this client.
#:
#: **No allowed input states this shipped number.** ``auth.md`` §10's constant
#: row names it "an unrelated reuse guard" and warns against reading it as
#: ``TOKEN_REFRESH_MIN_DELAY``, and ``LIVE-CHECKS.md`` **LC-F.7-1** is the open
#: check that measures how long firmware really accepts a one-time key. ``0`` is
#: the **lane-stub placeholder** this repository was built with — the value is
#: not in the spec, and it is neither a measured tolerance nor a decision that
#: the guard should read as off. This lane invents none, so the placeholder
#: stands with the shipped type (``Final[int]``) until the owner or the auth lane
#: states the number (WP-R.3 protocol report, **BLOCKED-const-1**).
TOKEN_REUSE_MIN_SECONDS: Final[int] = 0

#: Firmware floor for JSON Web Tokens: 10.2. ``auth.md`` §4.9 [P on D v16
#: p. 4, 29], restated by that spec's §10 constant row. Kept for interface
#: compatibility only — the floor is owned by ``auth.md`` §4.9 /
#: ``structure.md`` SR-2.3 and this constant is deprecated and unused (contract
#: gate CG-G10-10/CG-G10-11).
#:
#: A firmware version is a tuple of integers in this library — that is the shape
#: every firmware floor and comparison uses (``MINIMUM_SUPPORTED_FIRMWARE`` and
#: ``meets_minimum_firmware`` in the structure layer) — so 10.2 is ``(10, 2)``,
#: not a display string no comparator can take (WP-R.3 round 2, item 8).
JSON_WEB_MIN_FIRMWARE: Final = (10, 2)

#: This client's identity, 128 bits printed in the Loxone 8-4-4-16 form
#: (``auth.md`` §4.1/§4.3, [D v16 p. 30]).
#:
#: ``auth.md`` §4.3 requires the identity to be *generated*, deliberately not
#: inherited from any earlier client, because the Miniserver looks tokens up per
#: client id. The value below is therefore **this library's own** 128 random
#: bits, drawn once for the source file and printed in §4.1's form (lower-case
#: hex, dashes after groups 1-3, the last group 16 digits with no dash). It is
#: emphatically not the document's worked example id, which every reader of
#: D v16 p. 30 shares and which must never reach a Miniserver as an identity:
#: ``tests/protocol/test_no_io_imports.py`` fails if the two ever match.
#: This is only the shipped default a session uses when no identity is
#: configured (CG-G10-10); a deployment generates its own at first start and
#: persists it beside the token record, because a fresh id per start piles up
#: one stored token per restart (§4.3).
CLIENT_UUID: Final[str] = "4a9ec631-f3b4-3ddc-460a83cf8915b2f7"

#: Free-text client description sent in the ``info`` slot of the token
#: commands (``auth.md`` §4.1, [D v16 p. 30]).
CLIENT_INFO: Final[str] = "aioloxone"

#: Replies whose command word is one of these words are traffic of the
#: connection itself: they are consumed internally and never delivered to
#: state callbacks (``docs/spec/protocol.md`` §6.9, ``auth.md`` §7.5; contract
#: v1 ordering guarantee 5). One constant for the parser and the state
#: machine — §10.5 forbids stating this set twice.
LL_AUTH_COMMAND_WORDS: Final[frozenset[str]] = frozenset(
    {
        "keyexchange",
        "getkey",
        "getkey2",
        "getvisusalt",
        "getjwt",
        "gettoken",
        "checktoken",
        "refreshjwt",
        "refreshtoken",
        "authwithtoken",
        "killtoken",
    }
)

#: The success value of an ``LL`` reply's ``Code``/``code`` field
#: (``docs/spec/protocol.md`` §6.1). It proves only "not unparsable":
#: an unknown command answers ``Code 200`` with value ``"0"`` too [O].
LL_CODE_OK: Final[int] = 200


@dataclass(frozen=True, slots=True, kw_only=True)
class ProtocolDiagnostic:
    """Something the protocol layer survived, as a value rather than a log line.

    ``docs/spec/protocol.md`` §10.1 and §10.6: the layer reports every anomaly
    it walks past as this structured value and never calls a logging facility;
    the transport decides what to log and how to redact (owner decision N5).
    A diagnostic is never raised — §10.2's single protocol error type is the
    only raising channel, and the split rule is: *if the layer can still
    produce the object the frame promised, it is a value; if it cannot, it is
    a raise.*

    ``reason`` is the machine-readable name from §10.6's canonical list
    (``header-replaced``, ``mid-body-resync``, ``estimated-without-exact``,
    ``text-length-mismatch``, ``truncated-table:<table>``, ``text-pad-short``).
    ``subject`` names the helper that survived it; ``detail`` carries the
    counts a reader needs. Detail values are redaction-safe by construction:
    only ``str`` and ``int`` are allowed, and the layer never places a
    credential, token, salt, password or control text in a diagnostic
    (``AGENTS.md`` rule 2).

    The spec places this carrier in ``aioloxone/protocol/diagnostics.py``
    (§10.6). That module is outside the WP-R.3 ``protocol`` lane's file row,
    so the lane keeps the carrier here, in the leaf module every protocol
    module may import without a cycle; moving it to ``diagnostics.py`` is a
    one-line follow-up for the owner (WP-R.3 protocol report, BLOCKED-diag-1).
    """

    reason: str
    subject: str
    detail: Mapping[str, str | int] = field(default_factory=dict, compare=False)
