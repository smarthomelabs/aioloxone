"""Tests for :mod:`aioloxone.protocol.auth` — the token lifecycle, run as data.

Every case of ``docs/spec/vectors/auth-machine.json`` runs here: one case per
transition row of ``docs/spec/auth.md`` §4.10, plus the pure decisions of §4.6
(refresh delay) and §5.2 (salt rotation) and the ``hashAlg`` rule of §3.1a. The
file is **loaded, not retyped**, and each case is dispatched by the shape of its
``given`` block, so a case cannot be dropped, and an expected state name, action
or constant is never restated in Python (:func:`test_every_case_is_dispatched`
and :func:`test_no_case_is_run_twice_or_skipped` keep that honest).

The machine is driven the way the transport drives it — the documented path of
§4.10 to the state a case names, then the one input the case names — because the
machine has no state setter and a hand-made state would test a shape the
transport can never reach. Counters a case asks for (``refresh_failures``,
``public_key_failures``, ``stale_key_retry_used``, the age of the issued key) are
reached by *doing* the transitions that produce them, so a counter that only a
real sequence can set cannot be faked into place.

What the vectors pin with a conditional (``emit_if_token_text_changed``) is
pinned here in both directions: the fixture that changes the token text must
emit, the one that repeats it must not (§4.5).

Below the vectors sit the rules §4.10 states as invariants rather than rows —
the kill unreachable from every failure branch (§4.8), the machine raising
nothing past itself (§4.10), the §8.4 reason mapping restated as a table, the
§9.1 secrecy surface — and the two sans-I/O classes of §6.4.

Three dependencies of this lane are **not** this lane's row, and in the lane
repository they ship as interface stubs (WP-H.2 built the repository without the
bodies the audit calls Ported or Exposed). Each is met by a harness that replaces
the placeholder *only while the placeholder is there*, so every one of these
blocks stops applying by itself once the owning lane lands:
:func:`_fill_placeholder_constants` (§10, ``const.py``),
:func:`_install_timebase_placeholders` (``timebase.py``, protocol spec §9) and
:class:`_LaneReply` / :class:`_LaneBareJson` (``ll.py``, protocol spec §6.5a).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, fields
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.contract import Command, TokenChanged, TokenData, to_jsonable
from aioloxone.errors import (
    LoxoneAuthError,
    LoxoneConnectionError,
    LoxoneError,
    LoxoneInvalidCredentialsError,
    LoxoneProtocolError,
    LoxoneSecuredCodeError,
    LoxoneTimeoutError,
    LoxoneTokenError,
    LoxoneUnsupportedError,
    LoxoneUserBlockedError,
    LoxoneUserDisabledError,
)
from aioloxone.protocol import auth, commands, const, crypto
from aioloxone.protocol.auth import (
    Action,
    Authenticated,
    AuthMachine,
    AuthState,
    Emit,
    Fail,
    KeySalt,
    SecuredCommandExpired,
    SecuredCommandQueue,
    SecuredRequest,
    Send,
    Token,
    TokenKilled,
    parse_key_salt,
    refresh_delay,
    secured_reply_failure,
    unknown_user_suspected,
)
from aioloxone.protocol.crypto import HashAlg
from aioloxone.protocol.ll import BareJson, Dialect, HtmlError, LLResponse
from aioloxone.redaction import REDACTION_MARKER, redacted_payload

# ---------------------------------------------------------------- the lane harness

#: The §10 numbers this module reads (directly or through ``auth``), as
#: ``name -> (spec value, stub placeholder)``. See the module docstring: the lane
#: repository ships ``const.py`` as an interface stub, and §10 (T-2) is the only
#: place these numbers are written.
_SPEC_CONSTANTS: Final[dict[str, tuple[object, object]]] = {
    "SALT_MAX_AGE_SECONDS": (3600, None),
    "SALT_MAX_USE_COUNT": (100, 0),
    "SECURED_COMMAND_TIMEOUT": (30, 0),
    "TOKEN_PERMISSION": (4, 0),
    "MAX_REFRESH_DELAY": (86400, None),
    "TOKEN_REFRESH_MAX_FAILURES": (3, 0),
    "JSON_WEB_MIN_FIRMWARE": ((10, 2), None),
    # ``CLIENT_UUID`` is deliberately absent, and every rig below passes an identity of
    # its own: §4.3 makes that id **generated** per installation, so the spec fixes a
    # shape, forbids the document's printed example, and names no value to install.
    # Owner ruling: the shipped client description is exactly this word.
    "CLIENT_INFO": ("aioloxone", ""),
}


def _fill_placeholder_constants() -> list[str]:
    """Bind the §10 value of every constant still bound to its stub placeholder.

    Returns the names supplied. ``setattr`` rather than assignment: the
    declarations are ``Final``, which is exactly the signal that production code
    must not do this, so the harness does it and :func:`test_const_holds_the_spec
    _section_10_values` reports what was needed.
    """
    filled: list[str] = []
    for name, (value, placeholder) in _SPEC_CONSTANTS.items():
        if getattr(const, name, placeholder) != placeholder:
            continue
        setattr(const, name, value)
        filled.append(name)
    return filled


#: The §10 names this module supplied; empty once ``const.py`` carries its body.
FILLED_CONSTANTS: Final[list[str]] = _fill_placeholder_constants()

#: The 2009-01-01 base the protocol counts seconds from (protocol spec §9). Its
#: UTC reading is **[I]** and **LC-G.11-1** settles it on hardware.
_EPOCH_2009: Final[datetime] = datetime(2009, 1, 1, tzinfo=UTC)


def _from_2009(seconds: int) -> datetime:
    """Return the instant ``seconds`` after the 2009 base (protocol spec §9)."""
    return _EPOCH_2009 + timedelta(seconds=seconds)


def _to_2009(moment: datetime) -> int:
    """Return the count of seconds from the 2009 base to ``moment`` (§9.3)."""
    return int((moment - _EPOCH_2009).total_seconds())


def _install_timebase_placeholders() -> list[str]:
    """Give ``auth`` a working 2009-epoch conversion while ``timebase.py`` is a stub.

    ``aioloxone.protocol.timebase`` is not this lane's row and the lane
    repository holds only its interface, so every call into it raises
    ``NotImplementedError`` — which would hide the whole token-lifecycle half of
    §4.10 (``validUntil`` is read through it, and every ``TokenChanged`` event is
    built with it). The conversion is one line in each direction and its base is
    written in protocol spec §9, so the placeholder is not a behaviour a test
    could bend: a wrong base moves every expiry by the same offset and the
    assertions below compare *differences*.

    Each name is replaced only when the shipped helper raises, so this returns an
    empty list once the lane that owns ``timebase.py`` lands, and
    :func:`test_timebase_helpers_are_the_shipped_ones` then checks the shipped
    pair against this same arithmetic.
    """
    replaced: list[str] = []
    for name, replacement in (
        ("loxone_time_from_2009_epoch", _from_2009),
        ("loxone_time_to_2009_epoch", _to_2009),
    ):
        helper = getattr(auth, name)
        try:
            helper(0) if name.endswith("from_2009_epoch") else helper(_EPOCH_2009)
        except NotImplementedError:
            setattr(auth, name, replacement)
            replaced.append(name)
    return replaced


#: The timebase names this module supplied; empty once ``timebase.py`` is built.
PLACED_TIMEBASE: Final[list[str]] = _install_timebase_placeholders()


@dataclass(frozen=True, slots=True, kw_only=True)
class _LaneReply(LLResponse):
    """An :class:`~aioloxone.protocol.ll.LLResponse` this lane can build.

    ``ll.py`` is not this lane's row and the lane repository holds only its
    interface, so ``LLResponse.__post_init__`` raises. Subclassing keeps the
    ``isinstance`` identity the classifier of §7.4 depends on while skipping the
    validation that belongs to the ll lane's tests — which is safe here because
    ``auth`` reads only ``control``, ``code`` and ``value``. Built only as a
    fallback: :func:`_reply_for` asks the real class first.
    """

    def __post_init__(self) -> None:
        """Skip the shipped validation; the ll lane's own suite owns it (§6.5a)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _LaneBareJson(BareJson):
    """A :class:`~aioloxone.protocol.ll.BareJson` this lane can build (same reason)."""

    def __post_init__(self) -> None:
        """Skip the shipped validation; the ll lane's own suite owns it (§6.4)."""


# --------------------------------------------------------------------- the fixture text

VECTORS: Final[Path] = Path("docs/spec/vectors/auth-machine.json")

#: Everything below is fixture material belonging to no device (AGENTS.md rule
#: 2): the user name and token text are the ones the vector files print, the
#: password and hashes are readable placeholders.
USER: Final[str] = "test-user"
PASSWORD: Final[str] = "unit-test-password"  # noqa: S105 - a placeholder, not a credential
#: The client identity the ``auth-machine.json`` getjwt case presents (§4.3's
#: 8-4-4-16 form of a **generated** id — the file pins the value, so this fixture is
#: that value and the machine is built with it, exactly as a transport would build
#: itself from the id it persisted).
CLIENT_UUID: Final[str] = "00112233-4455-6677-8899aabbccddeeff"
#: The free-text client description of §4.1's last slot. §10 (owner ruling of
#: 2026-11-08) ships ``CLIENT_INFO`` as exactly ``aioloxone``, and the two
#: ``auth-machine.json`` ``get-key.200`` cases pin that word in the ``getjwt``
#: command — so this is the **constant**, not a string this file invented: the
#: machine's own default is the same constant, and reading it here as well keeps the
#: fixture and the shipped identity from drifting apart. Read at construction rather
#: than taken from the default because a Python default binds when ``auth`` is first
#: imported, which in this lane repository is before the harness above fills the
#: ``const`` placeholder (§10's value is ``aioloxone``, the stub's is ``''``; once
#: ``const.py`` carries its body the two paths are the same string). The document's
#: example, ``aioloxone client``, is a builder argument that
#: ``vectors/auth-commands.json`` feeds in explicitly; it is not the shipped value.
CLIENT_INFO: Final[str] = const.CLIENT_INFO
PERMISSION: Final[int] = 4  # §4.2, owner decision D7
FAKE_TOKEN_TEXT: Final[str] = "eyJhbGciOiJub25lIn0.PLACEHOLDER.TOKEN"  # noqa: S105 - a placeholder, not a credential
FAKE_ROTTEN_TOKEN_TEXT: Final[str] = "eyJhbGciOiJub25lIn0.PLACEHOLDER.ROTATED"  # noqa: S105 - a placeholder, not a credential
#: The text a refresh or a re-authentication hands back: §4.5 fires ``TokenChanged``
#: only on a text that really changed, and rows ``refreshing.200`` name the outcome
#: "replaced", so a grant has to differ from the token the session already holds.
FAKE_RENEWED_TOKEN_TEXT: Final[str] = "eyJhbGciOiJub25lIn0.PLACEHOLDER.RENEWED"  # noqa: S105
FAKE_NOT_A_TOKEN_TEXT: Final[str] = "plain-text-reply-not-a-jwt"  # noqa: S105 - a placeholder, not a credential
FAKE_KEY_HEX: Final[str] = "30313233343536373839616263646566"  # the crypto.json chain key
FAKE_SALT_HEX: Final[str] = "4f3a"
FAKE_KEYEXCHANGE_B64: Final[str] = "UkVQTEFDRU1FTlQ="
#: The finished key-exchange command - route plus RSA payload - which is what
#: :meth:`AuthMachine.start` is handed (row ``idle.start``, owner ruling): the
#: machine holds no public key and builds no route, it sends what it was given.
KEYEXCHANGE_COMMAND: Final[str] = commands.keyexchange(FAKE_KEYEXCHANGE_B64)
BASE: Final[datetime] = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)
TOKEN_LIFETIME: Final[timedelta] = timedelta(hours=2)
#: A grant outlives the stored fixture token, so "the reply's ``validUntil`` was
#: stored" is observable rather than a no-op (§4.5).
GRANT_LIFETIME: Final[timedelta] = timedelta(hours=3)
CONTROL: Final[str] = "11223344-5566-7788-99aabbccddee0011"
FAKE_VISU_CODE: Final[str] = "VISU-CODE-PLACEHOLDER"
HASH_SLOT: Final[str] = "HASH"

#: The route echo each command answers with, in the ``dev/`` spelling §7.4
#: documents (§7.4 step 2) except ``authwithtoken``, which carries no prefix at
#: all (§4.4). The hash slot is a placeholder: a secret never belongs in a key,
#: a log or a test name (§9.1).
_CONTROLS: Final[dict[str, str]] = {
    "keyexchange": f"dev/sys/keyexchange/{FAKE_KEYEXCHANGE_B64}",
    "getkey": "dev/sys/getkey",
    "getkey2": f"dev/sys/getkey2/{USER}",
    "getjwt": f"dev/sys/getjwt/{HASH_SLOT}/{USER}/{PERMISSION}/{CLIENT_UUID}/{CLIENT_INFO}",
    "authwithtoken": f"authwithtoken/{HASH_SLOT}/{USER}",
    "checktoken": f"dev/sys/checktoken/{HASH_SLOT}/{USER}",
    "refreshjwt": f"dev/sys/refreshjwt/{HASH_SLOT}/{USER}",
    "killtoken": f"dev/sys/killtoken/{HASH_SLOT}/{USER}",
    "getvisusalt": f"dev/sys/getvisusalt/{USER}",
    "checkuservisupwd": f"dev/sps/checkuservisupwd/{HASH_SLOT}/{USER}",
    "enc": "dev/sys/enc/+o7yNmz7L2jkZooiaDndlXmPZ2rH8PsPk%2BfVtR%2FU2YU%3D",
}

#: The command word outstanding in each state (§7.4); the states absent here have
#: nothing outstanding, so every word is an intruder there (§4.10).
_STATE_WORD: Final[dict[AuthState, str]] = {
    AuthState.KEY_EXCHANGE: "keyexchange",
    AuthState.TOKEN_KEY: "getkey",
    AuthState.TOKEN_CHECK: "authwithtoken",
    AuthState.GET_KEY: "getkey2",
    AuthState.ACQUIRING: "getjwt",
    AuthState.REFRESHING: "refreshjwt",
}

#: §8.4's reason → contract mapping, restated as data so a silent edit of the
#: machine's mapping fails: the spec's table and this literal are the two halves.
#: The vector file's ``class`` word is the *retryability family* — ``fatal`` (a
#: user fact, never retried), ``connection`` (reconnect, never ``AuthRequired``),
#: ``auth`` (an auth-class failure that reconnecting cannot heal), ``none`` (a
#: diagnostic, nothing raised).
_REASON_ERRORS: Final[dict[str, type[LoxoneError]]] = {
    "credentials-rejected": LoxoneInvalidCredentialsError,
    "user-blocked": LoxoneUserBlockedError,
    "user-disabled": LoxoneUserDisabledError,
    "token-rights-denied": LoxoneAuthError,
    "hash-alg-unsupported": LoxoneUnsupportedError,
    "public-key-stale": LoxoneConnectionError,
    "keyexchange-rejected": LoxoneConnectionError,
    "key-request-rejected": LoxoneConnectionError,
    "token-command-refused": LoxoneConnectionError,
    "token-acquisition-refused": LoxoneConnectionError,
    "auth-deadline": LoxoneConnectionError,
    "token-refresh-failed": LoxoneConnectionError,
    "connection-lost": LoxoneConnectionError,
    "timeout": LoxoneTimeoutError,
}

#: The two never-retried families (§8.1): the vector's ``class: "fatal"``.
_FATAL_ERRORS: Final[tuple[type[LoxoneError], ...]] = (
    LoxoneUserBlockedError,
    LoxoneUserDisabledError,
)

#: The command each key-request purpose issues once its fresh key lands (§4.4a),
#: as the routing word the machine's ``Send`` must carry.
_PURPOSE_WORD: Final[dict[str, str]] = {
    "token-auth": "authwithtoken",
    "check": "checktoken",
    "refresh": "refreshjwt",
    "kill": "killtoken",
}


# ------------------------------------------------------------- building the replies


#: The routes whose reply carries ``code`` rather than ``Code`` (§6.2, [O]): the two
#: login-side challenges. Every other route of this file answers ``Code``.
_LOWER_CODE_ROUTES: Final[tuple[str, ...]] = ("getkey2", "getvisusalt")


def _dialect_name(control: str, value: str | Mapping[str, object]) -> str:
    """Return the §6.5a dialect name of one reply, derived from what it carries.

    §6.5a makes a dialect exactly one cell of **key spelling** (``Code`` | ``code``)
    times **value type** (string | object), so the cell is a fact about the reply, not
    a choice the fixture may make: the two login-side challenges answer in the
    lowercase ``code`` spelling [O protocol spec §6.2] and every other route here in
    ``Code``, and an object value is the ``*_object`` cell while a text is the
    ``*_string`` one.

    The cell is therefore *computed* everywhere a reply is built. ``ll.py``'s own
    validation rejects an envelope whose dialect disagrees with its content, so a
    fixture that picked a dialect by hand would build a reply this library's parser
    cannot produce — the reason the parameter this helper replaces is gone.
    """
    lowered = control.lower()
    spelling = "lower" if any(route in lowered for route in _LOWER_CODE_ROUTES) else "upper"
    kind = "object" if isinstance(value, Mapping) else "string"
    return f"{spelling}_code_{kind}"


def _dialect(name: str) -> Dialect:
    """Return the ``Dialect`` member §6.5a names ``name``.

    The interface snapshot's ``Dialect`` carries only ``upper_code_string``,
    ``lower_code_object``, ``bare_json`` and ``html_error``; §6.5a makes the other
    two spellings *additive* members the ``ll`` lane adds. Until the member exists
    the closest existing one stands in — the dialect is read by nothing in this
    lane's code (auth §7.4 classifies by command word and code), so the stand-in
    cannot bend a transition, and it disappears the moment the member does.
    """
    return getattr(Dialect, name.upper(), Dialect.UPPER_CODE_STRING)


#: The four envelope cells of the §6.5a table, with the route and payload that spell
#: each: key spelling (``Code`` | ``code``) times value type (string | object).
_DIALECT_CELLS: Final[tuple[tuple[str, str | Mapping[str, object], str], ...]] = (
    ("dev/sys/getkey", FAKE_KEY_HEX, "upper_code_string"),
    ("dev/sys/getjwt/HASH/test-user", {"token": FAKE_TOKEN_TEXT}, "upper_code_object"),
    ("dev/sys/getkey2/test-user", {"key": FAKE_KEY_HEX, "salt": FAKE_SALT_HEX}, "lower_code_object"),
    ("dev/sys/getvisusalt/test-user", "denied", "lower_code_string"),
)


@pytest.mark.parametrize(("control", "value", "cell"), _DIALECT_CELLS)
def test_the_six_5a_table_is_what_the_fixtures_build(
    control: str, value: str | Mapping[str, object], cell: str
) -> None:
    """§6.5a: a dialect is one cell of key spelling times value type, never a choice.

    ``ll.py`` rejects an envelope whose dialect disagrees with its content, so the
    fixtures cannot be allowed to name a dialect freely: this pins the table itself,
    then checks that the reply handed to the machine carries the cell it spells. The
    cells the interface snapshot lacks as enum members stand in with the closest one
    here, which is why the member is compared through :func:`_dialect`.
    """
    assert _dialect_name(control, value) == cell
    reply = _raw_reply(control, 200, value)
    assert reply.dialect is _dialect(cell)


def _reply_for(word: str, code: int, value: str | Mapping[str, object]) -> LLResponse:
    """Return the reply a case names, in the dialect its content fixes (§6.5a)."""
    return _raw_reply(_CONTROLS[word], code, value)


def _raw_reply(
    control: str,
    code: int = 200,
    value: str | Mapping[str, object] = "OK",
) -> LLResponse:
    """Return a reply carrying an arbitrary ``control`` text (§7.4's step 5 cases)."""
    dialect = _dialect(_dialect_name(control, value))
    try:
        return LLResponse(control=control, code=code, value=value, dialect=dialect)
    except NotImplementedError:  # the lane stub: ll.py is not this row
        return _LaneReply(control=control, code=code, value=value, dialect=dialect)


def _bare_reply(text: str) -> BareJson:
    """Return the bare-JSON-string reply of §6.4 (the accepted ``authwithtoken`` variant)."""
    try:
        return BareJson.token_reply(text)
    except NotImplementedError:  # the lane stub
        return _LaneBareJson(data=text, is_auth_token=True)


def _authenticated() -> Emit:
    """Return the session event that ends every row entering ``AUTHENTICATED`` (§4.10).

    The action is field-less, so the one spelling of it is the whole expectation;
    :func:`_assert_event` additionally checks that no field ever appears on it.
    """
    return Emit(event=Authenticated())


def _grant(at: datetime, *, text: str = FAKE_ROTTEN_TOKEN_TEXT) -> dict[str, object]:
    """Return the token record a ``getjwt`` or ``refreshjwt`` success carries (§4.1)."""
    return {
        "token": text,
        "validUntil": _to_2009(at + GRANT_LIFETIME),
        "tokenRights": 7,
        "unsecurePass": True,
    }


def _challenge(*, algorithm: str | None = "SHA256", key: str = FAKE_KEY_HEX) -> dict[str, object]:
    """Return the ``{key, salt, hashAlg}`` object of §3.1's challenge reply."""
    value: dict[str, object] = {"key": key, "salt": FAKE_SALT_HEX}
    if algorithm is not None:
        value["hashAlg"] = algorithm
    return value


def _usable_challenge(value: Mapping[str, object]) -> dict[str, object]:
    """Return ``value`` with any placeholder key replaced by hex the chains decode.

    ``vectors/auth-machine.json`` writes the challenge key as ``"3031..."`` — a
    readable placeholder, not hex (its own note says the file pins behaviour, not
    crypto). A key the two chains cannot hex-decode is *no usable key* (§3.2,
    §6.1), so the file's literal cannot travel through the machine unchanged.
    The replacement is applied only to text that is not hex, and the placeholder
    is checked: when the vector file carries real hex the file's own value is
    used, so this cannot mask a change in the vector.
    """
    out = dict(value)
    key = out.get("key")
    if isinstance(key, str) and not _is_hex(key):
        assert key.startswith("3031"), f"unexpected challenge key in the vector: {key!r}"
        out["key"] = FAKE_KEY_HEX
    salt = out.get("salt")
    if isinstance(salt, str) and not _is_hex(salt):
        out["salt"] = FAKE_SALT_HEX
    return out


def _is_hex(value: str) -> bool:
    """Return whether ``value`` is hex text (the same reading §3.2 needs)."""
    try:
        bytes.fromhex(value)
    except ValueError:
        return False
    return True


def _value_for(word: str, code: int, at: datetime) -> str | Mapping[str, object]:
    """Return the payload a reply carries when the case does not spell one out.

    A non-``200`` reply carries a plain string: no row of §4.10 reads a failure
    body, and §9.1 forbids the fixture looking like a real credential.
    """
    if code != 200:
        return "denied"
    if word in _PLAIN_SUCCESS_VALUES:
        return _PLAIN_SUCCESS_VALUES[word]
    build = _GRANT_VALUES.get(word) or _GRANT_VALUES["_default"]
    return build(at)


# The replies whose success payload is a plain string, so their §6.5a cell is the
# common ``Code`` + string one (§6.1). ``getkey`` is the string shape of a shape that
# is itself unpinned (**LC-F.7-3**); the object shape is read in
# test_getkey_reply_object_shape_is_read_too. ``keyexchange`` answers the document's
# plain reply and §4.10 reads only its code, so no case here needs an object.
_PLAIN_SUCCESS_VALUES: Final[Mapping[str, str]] = {"getkey": FAKE_KEY_HEX, "keyexchange": "OK"}

# The replies whose success payload is an object, by the shape §4 names for each.
_GRANT_VALUES: Final[Mapping[str, Callable[[datetime], Mapping[str, object]]]] = {
    # The login-side challenge (§3.1): {key, salt, hashAlg}.
    "getkey2": lambda _: _challenge(),
    "getvisusalt": lambda _: _challenge(),
    # The token of the first pass: the rows that store it compare against the text
    # held before, so this is the one the fixture starts a session with.
    "getjwt": lambda at: _grant(at, text=FAKE_ROTTEN_TOKEN_TEXT),
    # A refresh hands back a different text: rows ``refreshing.200`` name the
    # outcome "replaced", so the grant has to differ from what the session holds.
    "refreshjwt": lambda at: _grant(at, text=FAKE_RENEWED_TOKEN_TEXT),
    # The envelope that carries a *new* token text: §4.5 emits TokenChanged only on
    # a text that changed, so the fixture changes it here too.
    "authwithtoken": lambda at: _grant(at, text=FAKE_RENEWED_TOKEN_TEXT),
    # Rows ``token-check.200-check`` and ``token-check.200-auth-envelope`` report the
    # weak-password flag and a stored expiry while the rights stand: a field the
    # reply does not carry is a field that stands (§9.2).
    "checktoken": lambda at: {
        "validUntil": _to_2009(at + GRANT_LIFETIME),
        "unsecurePass": True,
    },
    # Any other auth reply answers with a bare expiry object (§6.5a dialects).
    "_default": lambda at: {
        "validUntil": _to_2009(at + GRANT_LIFETIME),
        "tokenRights": 7,
        "unsecurePass": True,
    },
}


# ------------------------------------------------------------------------- the driver


class Rig:
    """One machine, driven along §4.10's documented paths with an injected clock.

    The rig holds the clock so the key-age and refresh-due cases can place an
    input at an exact instant, and it records the instant a ``getkey`` left the
    machine, which is the only way to know how old the issued key is without
    reading a private attribute.
    """

    def __init__(self, *, firmware: tuple[int, ...] | None = None) -> None:
        """Build the machine with §4.2's identity and no firmware report (§4.9).

        ``client_info`` is passed explicitly as §10's constant; see
        :data:`CLIENT_INFO` for why the lane stub makes the rig read it here instead
        of relying on the machine's default, which is the same constant.
        """
        self.now = BASE
        self.key_at: datetime | None = None
        #: The object payload of the last reply fed, so "was this field stored?" is
        #: answered from what the reply carried rather than from a guess (§9.2).
        self.fed: Mapping[str, object] = {}
        self.machine = AuthMachine(
            user=USER,
            password=PASSWORD,
            firmware_version=firmware,
            permission=PERMISSION,
            client_uuid=CLIENT_UUID,
            client_info=CLIENT_INFO,
        )

    # -- the fixture's own token -------------------------------------------
    def record(self) -> Token:
        """Return the stored token a restart would hand the machine (§4.4)."""
        return Token(
            token=FAKE_TOKEN_TEXT,
            valid_until=self.now + TOKEN_LIFETIME,
            rights=4,
            unsecure_password=False,
            hash_alg=HashAlg.SHA1,
        )

    def at(self, when: datetime) -> None:
        """Move the injected clock."""
        self.now = when

    def held_token(self) -> Token:
        """Return the token the machine holds, failing the test when it holds none."""
        token = self.machine.token
        assert token is not None
        return token

    # -- inputs -------------------------------------------------------------
    def start(self, *, token: bool) -> list[Action]:
        """Feed ``start``: the key exchange, with or without a stored token (§4.10)."""
        actions = self.machine.start(
            self.now,
            self.record() if token else None,
            keyexchange=KEYEXCHANGE_COMMAND,
        )
        return self._track(actions)

    def reply(
        self,
        word: str,
        code: int = 200,
        *,
        value: str | Mapping[str, object] | None = None,
    ) -> list[Action]:
        """Feed the reply of one command at the current instant.

        There is no dialect argument: §6.5a makes the dialect a fact about the
        envelope's key spelling and value type, and :func:`_reply_for` reads it from
        the payload built here.
        """
        payload = _value_for(word, code, self.now) if value is None else value
        self.fed = payload if isinstance(payload, Mapping) else {}
        return self.reply_object(_reply_for(word, code, payload))

    def reply_object(self, reply: LLResponse | BareJson | HtmlError) -> list[Action]:
        """Feed one already-built parsed reply."""
        if isinstance(reply, LLResponse) and isinstance(reply.value, Mapping):
            self.fed = reply.value
        return self._track(self.machine.on_reply(reply, self.now))

    def tick_due(self) -> list[Action]:
        """Feed a clock tick at the computed refresh point (§4.6)."""
        due = self.machine.next_refresh
        if due is None:
            # No token, no refresh point: the walk is on the token branch, where the
            # refresh point only exists once a token is held, so the clock moves to
            # a point that is certainly past any point a later grant will compute.
            self.at(self.now + TOKEN_LIFETIME)
            due = self.now
        assert due is not None
        self.at(max(due, self.now))
        return self._track(self.machine.on_tick(self.now))

    def close(self, code: int | None = None) -> list[Action]:
        """Feed a socket close, carrying the code when there is one (§8.1)."""
        if code is None:
            return self._track(self.machine.on_close(self.now))
        return self._track(self.machine.on_close_code(code, self.now))

    def timeout(self) -> list[Action]:
        """Feed the timeout of the outstanding command (§4.10)."""
        return self._track(self.machine.on_timeout(self.now))

    def check(self) -> list[Action]:
        """Feed the upper layer's "is my token still valid?" (§4.4)."""
        return self._track(self.machine.request_check(self.now))

    def kill(self) -> list[Action]:
        """Feed the upper layer's "the user removed the entry" (§4.8)."""
        return self._track(self.machine.request_kill(self.now))

    def _track(self, actions: list[Action]) -> list[Action]:
        """Remember when a key request left, so key age is measurable (§4.4a)."""
        if any(isinstance(action, Send) and _word(action) == "getkey" for action in actions):
            self.key_at = self.now
        return actions

    # -- documented paths to a state ----------------------------------------
    def password_login(self) -> None:
        """Walk the password path of §1/§4.1 to ``AUTHENTICATED``."""
        self.start(token=False)
        self.reply("keyexchange")
        self.reply("getkey2")
        self.reply("getjwt")

    def token_login(self) -> None:
        """Walk the token path of §4.4/§4.5 to ``AUTHENTICATED``."""
        self.start(token=True)
        self.reply("keyexchange")
        self.reply("getkey")
        self.reply("authwithtoken")

    def request_key(self, purpose: str) -> list[Action]:
        """Ask for the fresh key of one purpose (§4.4a) and stop in ``TOKEN_KEY``.

        §4.4a is unconditional under T-28: the request itself sends ``getkey`` and
        the token command follows the key's reply, so this returns the machine's
        actions rather than swallowing them.
        """
        if purpose == "refresh":
            return self.tick_due()
        if purpose == "check":
            return self.check()
        if purpose == "kill":
            return self.kill()
        # The pre-auth token branch: the key exchange itself asks (§4.4).
        self.start(token=True)
        return self.reply("keyexchange")

    def _age_the_key(self, given: Mapping[str, object]) -> None:
        """Move the clock so the issued key is older than §7.4's stale window."""
        age = given.get("key_age_seconds")
        assert isinstance(age, int | float), f"no key age given: {sorted(given)}"
        assert self.key_at is not None, "a key age needs an issued key"
        self.at(self.key_at + timedelta(seconds=float(age)))

    def enter_refreshing(self) -> None:
        """Send ``refreshjwt``: reach the refresh point, then answer its key request.

        A tick sends ``getkey``, not ``refreshjwt`` — no token command goes out with
        a key that has not just been fetched (§4.4a) — so ``REFRESHING`` is one reply
        further along than the tick that starts a refresh.
        """
        self.tick_due()
        self.reply("getkey")
        assert self.machine.state is AuthState.REFRESHING

    def fail_refreshes(self, count: int) -> None:
        """Fail ``count`` refreshes the way §4.6 counts them, and stop in ``REFRESHING``.

        A ``400`` reply is the plain failure §4.6 counts: the token is kept, the next
        refresh point is recomputed, the counter goes up by one. A ``401`` is not
        counted — it spends the key retry of §4.7 instead (row
        ``refreshing.401-first``) — so it is not used here.
        """
        for _ in range(count):
            self.enter_refreshing()
            self.reply("refreshjwt", 400)
        if self.machine.state is AuthState.AUTHENTICATED:
            self.enter_refreshing()

    def spend_the_key_retry(self, word: str) -> None:
        """Spend the one retry §4.7 gives and come back to the state the case names.

        The machine answers a first ``401`` with a ``getkey``; answering that key
        request re-issues the command, so the state and the outstanding command are
        what they were — only the retry is gone, which is exactly the given.
        """
        self.reply(word, 401)
        if self.machine.state is AuthState.TOKEN_KEY:
            self.reply("getkey")
        if self.machine.state is AuthState.TOKEN_KEY:
            self.reply("getkey")

    def reach(self, state: str, *, given: Mapping[str, object]) -> None:
        """Drive the machine into ``state``, then set what ``given`` asks for.

        ``state`` is the enum *member name* the vector file uses (``TOKEN_CHECK``),
        not its wire value: the file names states, the machine spells them lower-case.

        The path is a table (:data:`_PATHS`), not a ladder: each state has exactly
        one documented way in, and a state with no documented path fails here
        rather than silently testing a shape no transport can reach.
        """
        _PATHS[AuthState[state]](self, given)
        self._apply_given(given)

    def _apply_given(self, given: Mapping[str, object]) -> None:
        """Reach the per-session counters and the key age a case asks for."""
        streak = int(str(given.get("public_key_failures", 0)))
        for _ in range(streak):
            self.start(token=bool(given.get("stored_token")))
            self.reply("keyexchange", 401)
        if streak:
            # The streak ended a pass; the case's input is the next pass's reply, so
            # the machine is put back into KEY_EXCHANGE without a fresh exchange (§2.6).
            self.start(token=bool(given.get("stored_token")))
        if "stale_key_retry_used" in given:
            # The retry is not a knob to turn: the walk either spent it on a 401 or
            # did not. Where the case asks for a spent retry and the walk has not
            # spent one, the outstanding command is answered ``401`` here.
            want = bool(given["stale_key_retry_used"])
            if want and not self.machine.stale_key_retry_used:
                self.spend_the_key_retry(_outstanding_word(str(given["state"]), _purpose_of(given)))
            assert self.machine.stale_key_retry_used is want, f"the path did not build stale_key_retry_used={want!r}"
        if "refresh_failures" in given:
            assert self.machine.refresh_failures == int(str(given["refresh_failures"])), (
                f"the path did not build refresh_failures={given['refresh_failures']!r}"
            )
        if "key_age_seconds" in given:
            self._age_the_key(given)

    # -- one documented path per state (§4.10) -------------------------------
    def to_idle(self, given: Mapping[str, object]) -> None:
        """``IDLE``: a pass that ended, so a token the case stores is really held.

        ``AuthMachine`` is built ``IDLE``, but a case that stores a token means a
        session that ran and dropped — otherwise no row of §4.10 could watch a
        close or a kill decide what happens to a token the machine never had.
        """
        if given.get("stored_token"):
            # A case that stores a token means a session that ran and dropped: the
            # token gets in through ``start``, the only door the machine has (§4.4).
            self.start(token=True)
            self.reply("keyexchange")
            self.reply("getkey")
            self.reply("authwithtoken")
            self.close()
            assert self.machine.state is AuthState.IDLE
            assert self.machine.token is not None

    def to_key_exchange(self, given: Mapping[str, object]) -> None:
        """``KEY_EXCHANGE``: the pass has begun (row ``idle.start``)."""
        self.start(token=bool(given.get("stored_token")))

    def to_token_key(self, given: Mapping[str, object]) -> None:
        """``TOKEN_KEY``: a ``getkey`` is outstanding, for one of four purposes (§4.4a).

        Each purpose is reached the way the transport reaches it: the auth-with-token
        key request is what a first ``401`` produces (§4.7), the check and kill ones
        are the same on those commands, and the refresh one is what a due refresh
        sends (§4.4a, §4.6).
        """
        purpose = _purpose_of(given) or "token-auth"
        if purpose == "token-auth":
            self.start(token=True)
            self.reply("keyexchange")
            self.reply("getkey")
            self.reply("authwithtoken", 401)
            return
        self.password_login()
        if purpose == "check":
            self.check()
            self.reply("checktoken", 401)
        elif purpose == "kill":
            self.kill()
            self.reply("killtoken", 401)
        else:
            self.enter_refreshing()
            self.reply("refreshjwt", 401)

    def to_token_check(self, given: Mapping[str, object]) -> None:
        """``TOKEN_CHECK``: a token command is outstanding, awaiting its reply (§4.5)."""
        purpose = _purpose_of(given) or "token-auth"
        if purpose == "token-auth":
            # ``getkey`` answered in the token branch makes the machine send
            # ``authwithtoken`` and wait for it: that wait is the state (§4.4a).
            self.start(token=True)
            self.reply("keyexchange")
            self.reply("getkey")
            return
        self.password_login()
        if purpose == "check":
            self.check()
        else:
            self.kill()
        self.reply("getkey")  # the command goes out on the fresh key: that is the wait

    def to_get_key(self, given: Mapping[str, object]) -> None:
        """``GET_KEY``: the password path, or the fallback login after a dead token.

        ``GET_KEY`` holds no token of its own: it is reached by
        ``keyexchange.200-password`` (never had one) or by ``token-check.401-second``
        (just dropped one) — the second is the only route a case with a stored
        token can take here, and it arrives holding none.
        """
        stored = bool(given.get("stored_token"))
        self.start(token=stored)
        self.reply("keyexchange")
        if stored:
            # A row that holds a token and still ends in the password branch got
            # there the only way §4.7 allows: the token was refused twice, dropped,
            # and the fallback login began (row ``token-check.401-second``). The
            # machine sends that login's ``keyexchange`` itself; answering it is
            # what the row's state is.
            self.reply("getkey")
            self.reply("authwithtoken", 401)
            self.reply("getkey")
            self.reply("authwithtoken", 401)
            self.reply("keyexchange")

    def to_acquiring(self, given: Mapping[str, object]) -> None:
        """``ACQUIRING``: ``getjwt`` is outstanding on the password path (§4.1)."""
        del given
        self.start(token=False)
        self.reply("keyexchange")
        self.reply("getkey2")

    def to_authenticated(self, given: Mapping[str, object]) -> None:
        """``AUTHENTICATED``: a completed password login."""
        del given
        self.password_login()

    def to_refreshing(self, given: Mapping[str, object]) -> None:
        """``REFRESHING``: ``refreshjwt`` outstanding, after any asked-for failures."""
        self.password_login()
        self.fail_refreshes(int(str(given.get("refresh_failures", 0))))
        if self.machine.state is not AuthState.AUTHENTICATED:
            self.reply("getkey")  # the retry of the last failure, still outstanding
        self.enter_refreshing()

    def to_failed(self, given: Mapping[str, object]) -> None:
        """``FAILED``: the refreshes ran out (§4.6) or a login was refused (§4.7).

        A refusal is a ``getjwt`` ``500`` rather than a ``keyexchange`` ``401``, so
        the pass ends without spending the public-key repair state of §2.6 that a
        ``FAILED`` row does not ask for.
        """
        failures = int(str(given.get("refresh_failures", 0)))
        if failures:
            # Refresh failures only happen inside a session, so the session happens
            # first; running the schedule out fails the pass by itself (§4.6).
            self.password_login()
            self.fail_refreshes(failures)
            if self.machine.state is AuthState.FAILED:
                return
        self.start(token=False)
        self.reply("keyexchange")
        self.reply("getkey2")
        self.reply("getjwt", 500)


def _purpose_of(given: Mapping[str, object]) -> str | None:
    """Return the key-request purpose a case names, from either of its words."""
    purpose = given.get("purpose")
    if isinstance(purpose, str):
        return purpose
    outstanding = given.get("outstanding")
    if isinstance(outstanding, str):
        return {word: name for name, word in _PURPOSE_WORD.items()}.get(outstanding)
    return None


def _outstanding_word(state: str, purpose: str | None) -> str:
    """Return the command word outstanding in ``state`` for ``purpose`` (§7.4)."""
    if AuthState[state] is AuthState.REFRESHING:
        return "refreshjwt"
    return _PURPOSE_WORD[purpose or "token-auth"]


def _state_of(rig: Rig) -> AuthState:
    """Return the machine's state through a fresh expression.

    An assert earlier in a test narrows the property's type for mypy, and a later
    state is a fact about a different moment, not a contradiction of that assert.
    """
    return rig.machine.state


def _word(action: Send) -> str:
    """Return the routing word of a ``Send``'s command (§7.4)."""
    return commands.command_word_of_control(action.command)


#: The one documented path into each state (§4.10), as data: a case's ``state``
#: selects the walk, so no case can be "prepared" by a shortcut the transport
#: could not take.
_PATHS: Final[dict[AuthState, Callable[[Rig, Mapping[str, object]], None]]] = {
    AuthState.IDLE: Rig.to_idle,
    AuthState.KEY_EXCHANGE: Rig.to_key_exchange,
    AuthState.TOKEN_KEY: Rig.to_token_key,
    AuthState.TOKEN_CHECK: Rig.to_token_check,
    AuthState.GET_KEY: Rig.to_get_key,
    AuthState.ACQUIRING: Rig.to_acquiring,
    AuthState.AUTHENTICATED: Rig.to_authenticated,
    AuthState.REFRESHING: Rig.to_refreshing,
    AuthState.FAILED: Rig.to_failed,
}


# ------------------------------------------------------------------ the vector file


def load_cases() -> list[dict[str, object]]:
    """Return every case of the committed behaviour vector file."""
    document = json.loads(VECTORS.read_text(encoding="utf-8"))
    cases: list[dict[str, object]] = document["cases"]
    return cases


def case_ids() -> list[str]:
    """Return every case id in the file."""
    return [str(case["id"]) for case in load_cases()]


def transition_cases() -> list[dict[str, object]]:
    """Return the cases that drive the machine (a ``given.input``)."""
    return [case for case in load_cases() if "input" in _mapping(case["given"])]


def decision_cases(name: str) -> list[dict[str, object]]:
    """Return the pure-decision cases whose ``given`` block carries ``name``."""
    return [case for case in load_cases() if name in _mapping(case["given"])]


def _mapping(value: object) -> Mapping[str, object]:
    """Return ``value`` as a mapping, narrowing for the type checker."""
    assert isinstance(value, Mapping)
    return value


def _expect(case: Mapping[str, object]) -> Mapping[str, object]:
    """Return one case's ``expect`` block."""
    return _mapping(case["expect"])


def drive(case: Mapping[str, object]) -> tuple[Rig, list[Action], Token | None]:
    """Bring one case's machine to its ``given`` state and feed its one input.

    Returns the rig, the actions the **input** produced (the setup's actions are
    never compared: they belong to the rows the setup's own cases pin), and the
    token held before the input.
    """
    given = _mapping(case["given"])
    rig = Rig()
    rig.reach(str(given["state"]), given=given)
    before = rig.machine.token
    actions = _apply_input(rig, given)
    return rig, actions, before


def _apply_input(rig: Rig, given: Mapping[str, object]) -> list[Action]:
    """Feed the one input a case names and return its actions."""
    inp = _mapping(given["input"])
    if "request" in inp:
        return _apply_request(rig, given, inp)
    if "clock" in inp:
        assert inp["clock"] == "refresh-due"
        return rig.tick_due()
    if "event" in inp:
        return _apply_event(rig, inp)
    if "reply" in inp:
        return _apply_reply(rig, inp)
    message = f"no input handler for {sorted(inp)}"
    raise AssertionError(message)


def _apply_request(rig: Rig, given: Mapping[str, object], inp: Mapping[str, object]) -> list[Action]:
    """Feed one of the requests the upper layer makes (§4.10: ``start``, ``kill``)."""
    kind = str(inp["request"])
    stored = bool(given.get("stored_token"))
    if kind == "start":
        # ``credentials`` says what the user supplied for this pass; a FAILED pass
        # can still hold a token and be restarted with a password (row
        # ``failed.new-pass``), so it says nothing about the stored token.
        if "credentials" in inp:
            assert inp["credentials"] == "password"
        return rig.start(token=stored)
    if kind == "check":
        return rig.check()
    if kind == "kill":
        return rig.kill()
    message = f"no input handler for request {kind!r}"
    raise AssertionError(message)


def _apply_event(rig: Rig, inp: Mapping[str, object]) -> list[Action]:
    """Feed one socket event: a close, carrying its code when there is one (§8.1)."""
    if inp["event"] == "close":
        code = inp.get("close_code")
        return rig.close(None if code is None else int(str(code)))
    assert inp["event"] == "timeout"
    return rig.timeout()


def _apply_reply(rig: Rig, inp: Mapping[str, object]) -> list[Action]:
    """Feed one parsed reply and return its actions."""
    word = str(inp["reply"])
    code = int(str(inp["code"]))
    shape = str(inp.get("value_shape") or "")
    if shape == "bare_json_string":
        # The bare string is the token text repeated (§4.5): the same text, so no
        # rotation and no event — which is what this case's expect block says.
        reply: LLResponse | BareJson = _bare_reply(FAKE_TOKEN_TEXT)
    else:
        supplied = inp.get("value")
        if isinstance(supplied, Mapping):
            payload: str | Mapping[str, object] = _usable_challenge(_mapping(supplied))
        else:
            payload = _value_for(word, code, rig.now)
        # The case names a §6.5a cell and the payload decides it (§6.5a): checking
        # the two against each other keeps the vector's own dialect claim meaningful
        # instead of letting this file paste whatever cell it was handed onto a
        # payload that spells something else.
        # The cell is the payload's own (§6.5a); a case that declares one declares
        # the same fact, so the two are checked against each other rather than one
        # of them pasted over the other.
        derived = _dialect_name(_CONTROLS[word], payload)
        assert shape in ("", derived), f"{word}: declared {shape}, the payload spells {derived}"
        reply = _reply_for(word, code, payload)
    return rig.reply_object(reply)


# ------------------------------------------------------------- the vector assertions


@pytest.mark.parametrize("case_id", [str(case["id"]) for case in transition_cases()])
def test_transition_vector(case_id: str) -> None:
    """Run one ``auth-machine.json`` case and assert its whole ``expect`` block."""
    case = next(item for item in load_cases() if item["id"] == case_id)
    given = _mapping(case["given"])
    if "input" not in given:
        pytest.fail(f"{case_id} is a pure decision and belongs to its own test")
    expect = _expect(case)
    rig, actions, before = drive(case)
    machine = rig.machine

    # First the state the row names, because an action handler may itself feed the
    # machine to observe what a retry does (§4.7).
    assert machine.state is AuthState[str(expect["next_state"])], case_id
    _check_token(case_id, expect.get("token"), before, machine.token)
    _check_recorded_state(case_id, expect, machine)
    _check_actions(case_id, expect, rig, actions, before)


def _check_token(case_id: str, want: object, before: Token | None, after: Token | None) -> None:
    """Assert the token outcome a case names (§4.10's ``token`` column)."""
    if want in ("dropped", "discarded"):
        assert after is None, case_id
    elif want == "replaced":
        assert after is not None, case_id
        if before is not None:
            assert after.token != before.token, case_id
    elif want == "unchanged":
        assert after == before, case_id
    elif want == "kept":
        # "kept" is the safety column: the token survived the input. It says
        # nothing about a text the reply rotated, which is what the emit
        # assertion of the same case pins.
        assert (after is None) == (before is None), case_id
        assert after is not None or before is None, case_id
    else:  # pragma: no cover - the vector file's own vocabulary
        message = f"{case_id}: unknown token outcome {want!r}"
        raise AssertionError(message)


def _check_recorded_state(case_id: str, expect: Mapping[str, object], machine: AuthMachine) -> None:
    """Assert the counters and instants a case's ``expect`` block names (§4.10)."""
    if "key_issued_at_stored" in expect:
        assert bool(expect["key_issued_at_stored"]) is (machine.key_issued_at is not None), case_id
    if "stale_key_retry_used" in expect:
        assert machine.stale_key_retry_used is bool(expect["stale_key_retry_used"]), case_id
    if "refresh_failures" in expect:
        assert machine.refresh_failures == int(str(expect["refresh_failures"])), case_id
    if "public_key_failures" in expect:
        assert machine.public_key_failures == int(str(expect["public_key_failures"])), case_id


@dataclass(slots=True)
class _Check:
    """The assertion context of one case's ``actions`` block.

    Each entry kind in §4.10's ``actions`` column gets one handler
    (:data:`_ENTRY_HANDLERS`), so the vector language is read as a table and an
    entry this suite does not know fails the case instead of being ignored. An
    entry that describes machine state (a stored field, a counter) consumes no
    returned action; an entry that names an action consumes exactly one, and
    :func:`_check_actions` fails on any action no entry asked for.
    """

    case_id: str
    rig: Rig
    pending: list[Action]
    before: Token | None
    last_error: LoxoneError | None = None

    @property
    def machine(self) -> AuthMachine:
        """Return the machine the case drove."""
        return self.rig.machine

    @property
    def token(self) -> Token | None:
        """Return the token held after the input."""
        return self.rig.machine.token

    def held(self) -> Token:
        """Return the held token, failing the case when none is held."""
        token = self.token
        assert token is not None, self.case_id
        return token

    def before_held(self) -> Token:
        """Return the token held before the input."""
        assert self.before is not None, self.case_id
        return self.before

    def take(self, predicate: Callable[[Action], bool]) -> Action:
        """Consume and return the returned action ``predicate`` names."""
        return _take(self.pending, predicate)

    def nothing_failed(self) -> None:
        """Assert no failure action is present: a recorded reason is not a failure."""
        assert not any(isinstance(a, Fail) for a in self.pending), self.case_id

    # -- one handler per entry kind of §4.10's actions column ----------------
    def send(self, entry: Mapping[str, object]) -> None:
        """The machine sent one command (§4.10 ``send``)."""
        word = str(entry["send"])
        _assert_send(self.case_id, entry, self.take(_is_send_for(word)), self.before, self.rig.fed)

    def retry(self, entry: Mapping[str, object]) -> None:
        """The ``401`` bought exactly one more attempt of the same command (§4.7).

        T-28 retired "re-issue on the key that just failed": the ``getkey`` the
        machine sent for the retry is answered here, and the command must come back
        out — once, whole, and hashed with the key that just landed. This feeds that
        key reply, so :func:`test_transition_vector` asserts the row's ``next_state``
        before it asserts the actions.
        """
        word = str(entry["retry_command_once"])
        reissued = [a for a in self.rig.reply("getkey") if isinstance(a, Send)]
        assert [_word(a) for a in reissued] == [word], self.case_id
        assert isinstance(reissued[0], Send)
        assert reissued[0].command == _expected_command(self.case_id, word, {}, self.before, self.rig.fed), (
            f"{self.case_id}: the retry is hashed with the fresh key (§3.2)"
        )

    def fail(self, entry: Mapping[str, object]) -> None:
        """The attempt failed with the reason and class §8.4 names (§4.10 ``fail``)."""
        action = self.take(_is_instance(Fail))
        assert isinstance(action, Fail)
        self.last_error = action.error
        _assert_failure(self.case_id, _mapping(entry["fail"]), action)

    def emit(self, entry: Mapping[str, object]) -> None:
        """One event went to the consumer (§4.10 ``emit``)."""
        _assert_event(self.case_id, str(entry["emit"]), self.take(_is_instance(Emit)))

    def emit_if_changed(self, entry: Mapping[str, object]) -> None:
        """The conditional emit of §4.5: an event only when the token text changed."""
        wanted = entry["emit_if_token_text_changed"]
        events = [a for a in self.pending if isinstance(a, Emit) and isinstance(a.event, TokenChanged)]
        if wanted is None:
            assert not events, f"{self.case_id}: the text did not change, so nothing is emitted"
            return
        _assert_event(self.case_id, str(wanted), events[0])
        self.pending.remove(events[0])
        assert self.held().token != self.before_held().token, f"{self.case_id}: an emit claims a changed token text"

    def diagnostic(self, entry: Mapping[str, object]) -> None:
        """The input was recorded as a diagnostic and changed nothing (§4.10)."""
        assert self.machine.diagnostics == (str(entry["diagnostic"]),), self.case_id
        self.nothing_failed()

    def record_error(self, entry: Mapping[str, object]) -> None:
        """The reason was recorded, not raised past the machine (§8.4)."""
        recorded = self.machine.recorded_error
        assert recorded is not None, self.case_id
        assert type(recorded).__name__ == str(entry["record_error"]), self.case_id
        assert recorded.reason == str(entry["reason"]), self.case_id
        self.nothing_failed()

    def dropped(self, entry: Mapping[str, object]) -> None:
        """The local token copy is gone (§4.7 drop, §4.8 discard)."""
        del entry
        assert self.token is None, self.case_id

    def counted(self, entry: Mapping[str, object]) -> None:
        """A per-session counter moved: asserted from the case's own column."""
        del entry

    def refresh_failures_reset(self, entry: Mapping[str, object]) -> None:
        """A successful refresh cleared the counter — the only reset (§4.6, T-70)."""
        del entry
        assert self.machine.refresh_failures == 0, self.case_id

    def repair_hint(self, entry: Mapping[str, object]) -> None:
        """The public-key repair flow of §2.6 is on."""
        del entry
        assert self.machine.public_key_repair_hint, self.case_id

    def pass_counters_reset(self, entry: Mapping[str, object]) -> None:
        """A new pass cleared the per-pass counters (§4.10, T-16)."""
        del entry
        assert self.machine.password_logins == 0, self.case_id
        assert self.machine.stale_key_retry_used is False, self.case_id
        assert self.machine.key_issued_at is None, self.case_id

    def token_stored(self, entry: Mapping[str, object]) -> None:
        """A new token text was stored (§4.1, §4.6)."""
        del entry
        before = self.before
        if before is None:
            # Nothing was held, so "stored" means "there is a token now" — the row
            # ``acquire.200`` is that case: the first token of the pass (§4.1).
            return
        assert self.held().token != before.token, self.case_id

    def expiry_stored(self, entry: Mapping[str, object]) -> None:
        """The reply's ``validUntil`` was stored, or stands when it says nothing (§4.5)."""
        held = self.held()
        if entry["store_valid_until"]:
            assert held.valid_until is not None, f"{self.case_id}: validUntil stored"
            return
        before = self.before
        if before is None:
            assert held.valid_until is None, f"{self.case_id}: nothing to stand"
        else:
            assert held.valid_until == before.valid_until, f"{self.case_id}: expiry stands (§4.5)"

    def rights_stored(self, entry: Mapping[str, object]) -> None:
        """``tokenRights`` was stored as the integer the reply gives, else it stands (§9.2)."""
        del entry
        carried = _mapping(self.rig.fed).get("tokenRights")
        held = self.held()
        if carried is None:
            before = self.before
            assert held.rights == (4 if before is None else before.rights), self.case_id
            return
        assert held.rights == int(str(carried)), self.case_id

    def unsecure_stored(self, entry: Mapping[str, object]) -> None:
        """``unsecurePass`` was stored on the record (§9.2)."""
        del entry
        carried = _mapping(self.rig.fed).get("unsecurePass")
        assert self.held().unsecure_password is bool(carried), self.case_id

    def weak_reported(self, entry: Mapping[str, object]) -> None:
        """The weak-password flag was surfaced (§4.1, §4.5)."""
        del entry
        assert self.machine.weak_password is True, self.case_id

    def hash_chain(self, entry: Mapping[str, object]) -> None:
        """The §3.2 chain the next command hashes with (§3.1a)."""
        _assert_hash_chain(self.case_id, _mapping(entry["hash_chain"]))

    def connection_state(self, entry: Mapping[str, object]) -> None:
        """§8.4: a connection failure reports ``RECONNECTING`` and never ``AUTH_REQUIRED``.

        The transport's own state machine is not this layer's, so the invariant
        this layer can carry is the one the row rests on: the error it hands over
        is connection-class, so the consumer can never read it as an auth prompt.
        """
        assert str(entry["never"]) == "AUTH_REQUIRED", self.case_id
        assert self.last_error is not None, self.case_id
        assert not isinstance(self.last_error, LoxoneAuthError), self.case_id


_ENTRY_HANDLERS: Final[dict[str, Callable[[_Check, Mapping[str, object]], None]]] = {
    "send": _Check.send,
    "retry_command_once": _Check.retry,
    "fail": _Check.fail,
    "emit": _Check.emit,
    "emit_if_token_text_changed": _Check.emit_if_changed,
    "diagnostic": _Check.diagnostic,
    "record_error": _Check.record_error,
    "drop_token": _Check.dropped,
    "discard_token": _Check.dropped,
    "count_refresh_failure": _Check.counted,
    "count_public_key_failure": _Check.counted,
    "reset_refresh_failures": _Check.refresh_failures_reset,
    "repair_hint": _Check.repair_hint,
    "reset_pass_counters": _Check.pass_counters_reset,
    "store_token": _Check.token_stored,
    "store_valid_until": _Check.expiry_stored,
    "store_token_rights": _Check.rights_stored,
    "store_unsecure_pass": _Check.unsecure_stored,
    "report_weak_password": _Check.weak_reported,
    "hash_chain": _Check.hash_chain,
    "connection_state": _Check.connection_state,
}


def _check_actions(
    case_id: str,
    expect: Mapping[str, object],
    rig: Rig,
    actions: list[Action],
    before: Token | None,
) -> None:
    """Assert every action a case names, and nothing beyond the observable ones.

    Two readings of the same ``actions`` list, and both are needed. The entry loop
    below asks one question per entry — what a ``Send`` carries, what a counter reads
    like afterwards, whether a stored field stands — which a flat comparison cannot
    ask. The final assertion compares the **whole ordered list** of observable actions
    (:func:`_observables`) against the order the row names them in
    (:func:`_expected_observables`), because the entry loop consumes each action it
    recognises wherever it sits: only the ordered comparison can see ``TokenChanged``
    and ``Authenticated`` swapped, or ``Authenticated`` emitted before the row is
    finished — the owner ruling of 2026-11-08, §4.10 *Order*.
    """
    check = _Check(case_id=case_id, rig=rig, pending=list(actions), before=before)
    for raw in _sequence(expect.get("actions")):
        entry = _mapping(raw)
        kinds = [key for key in entry if key in _ENTRY_HANDLERS]
        if len(kinds) != 1:
            message = f"{case_id}: entry asks for nothing this suite knows: {sorted(entry)}"
            raise AssertionError(message)
        _ENTRY_HANDLERS[kinds[0]](check, entry)
    assert not check.pending, f"{case_id}: actions no vector asked for: {check.pending}"
    expected = _expected_observables(expect, changed=_text_changed(before, check.token))
    assert _observables(actions) == expected, f"{case_id}: the row's actions, in order"


#: The ``actions`` entry kinds that name a returned action; every other kind is a
#: statement about machine state (a store, a counter, a diagnostic) or a probe the
#: handler answers by feeding the machine again (``retry_command_once``).
_ACTION_ENTRIES: Final[frozenset[str]] = frozenset({"send", "emit", "emit_if_token_text_changed", "fail"})


def _text_changed(before: Token | None, after: Token | None) -> bool:
    """Return whether the row handed the consumer a **different** token text (§4.5)."""
    return after is not None and (before is None or after.token != before.token)


def _observables(actions: Sequence[Action]) -> list[tuple[str, str]]:
    """Return the actions a row returned, in the order it returned them.

    Each action becomes a ``(kind, name)`` pair — the command word of a ``Send``, the
    event class of an ``Emit``, the reason of a ``Fail`` — so the comparison is about
    the row's shape and the entry handlers stay the place that reads content.
    """
    seen: list[tuple[str, str]] = []
    for action in actions:
        if isinstance(action, Send):
            seen.append(("send", _word(action)))
        elif isinstance(action, Emit):
            seen.append(("emit", type(action.event).__name__))
        else:
            seen.append(("fail", str(action.error.reason)))
    return seen


def _expected_observables(expect: Mapping[str, object], *, changed: bool) -> list[tuple[str, str]]:
    """Return the ``(kind, name)`` pairs the case's ``actions`` list names, in order."""
    wanted: list[tuple[str, str]] = []
    for raw in _sequence(expect.get("actions")):
        entry = _mapping(raw)
        kinds = sorted(key for key in entry if key in _ACTION_ENTRIES)
        if len(kinds) != 1:
            continue
        kind = kinds[0]
        if kind == "send":
            wanted.append(("send", str(entry["send"])))
        elif kind == "fail":
            wanted.append(("fail", str(_mapping(entry["fail"])["reason"])))
        else:
            name = entry["emit_if_token_text_changed"] if kind.startswith("emit_if") else entry["emit"]
            if name is not None and (kind != "emit_if_token_text_changed" or changed):
                wanted.append(("emit", str(name)))
    return wanted


def _is_send_for(word: str) -> Callable[[Action], bool]:
    """Return the predicate for the ``Send`` of one command word."""

    def matches(action: Action) -> bool:
        return isinstance(action, Send) and _word(action) == word

    return matches


def _is_instance(kind: type[Action]) -> Callable[[Action], bool]:
    """Return the predicate for one action class."""

    def matches(action: Action) -> bool:
        return isinstance(action, kind)

    return matches


def _assert_send(
    case_id: str,
    entry: Mapping[str, object],
    action: Action,
    before: Token | None,
    fed: Mapping[str, object],
) -> None:
    """Assert the command text, the encryption flag and the slots of one ``Send``."""
    assert isinstance(action, Send)
    word = str(entry["send"])
    plain = str(entry["encryption"]) == "plain"
    assert action.encrypted is not plain, f"{case_id}: §7.6 encryption form"
    assert _word(action) == word, case_id
    if "purpose" in entry:
        named = _PURPOSE_WORD[str(entry["purpose"])]
        if word != "getkey":
            assert named == word, case_id
        # A ``getkey`` entry's ``purpose`` names the command the key is fetched
        # for; that command follows, and the §4.4a sweep asserts it.
        assert named != word, case_id
    expected = _expected_command(case_id, word, entry, before, fed)
    if expected is not None:
        assert action.command == expected, case_id


def _expected_command(
    case_id: str,
    word: str,
    entry: Mapping[str, object],
    before: Token | None,
    fed: Mapping[str, object] | None = None,
) -> str | None:
    """Return the command text §1/§4 give this ``Send``, built from the case's slots.

    Every hash slot is recomputed from the §3.2 chain over the fixture key and the
    token the machine held when the input arrived — never copied from a literal.
    """
    user = _encoded(str(entry.get("user", USER)))
    if word == "keyexchange":
        return commands.keyexchange(FAKE_KEYEXCHANGE_B64)
    if word == "getkey":
        return commands.getkey()
    if word == "getkey2":
        return commands.getkey2(user)
    if word in _PURPOSE_WORD.values():
        assert before is not None, f"{case_id}: a token command needs a held token"
        digest = crypto.hmac_hex(before.hash_alg, FAKE_KEY_HEX, before.token)
        built: object = getattr(commands, word)(digest, user)
        assert isinstance(built, str)
        return built
    if word == "getjwt":
        chain = _mapping(_chain_entry(case_id))
        algorithm = HashAlg(str(chain["hash_alg"]))
        challenge = fed or {}
        if "hashAlg" in challenge:
            # The reply names the algorithm the chain names; a missing field is the
            # SHA1 default of §3.1a, which is what the case's own chain says.
            assert HashAlg(str(challenge["hashAlg"])) is algorithm, case_id
        key = str(challenge.get("key", FAKE_KEY_HEX))
        salt = str(challenge.get("salt", FAKE_SALT_HEX))
        # ``info`` is not a credential: §3.5 encodes only the user argument, so the
        # spaces of the configured client info reach the command as they are.
        return commands.getjwt(
            _login_hash(algorithm, salt, key),
            user,
            int(str(entry["permission"])),
            str(entry["client_uuid"]),
            str(entry["info"]),
        )
    message = f"{case_id}: no expected form for {word}"
    raise AssertionError(message)


def _chain_entry(case_id: str) -> object:
    """Return the ``hash_chain`` entry of a case, which carries its algorithm."""
    case = next(item for item in load_cases() if item["id"] == case_id)
    for raw in _sequence(_expect(case).get("actions")):
        entry = _mapping(raw)
        if "hash_chain" in entry:
            return entry["hash_chain"]
    message = f"{case_id}: no hash_chain entry"
    raise AssertionError(message)


def _token_hash(algorithm: HashAlg, text: str, key: str = FAKE_KEY_HEX) -> str:
    """Return the §3.2 ``tokenHash`` for ``text`` under a fresh key."""
    return crypto_hmac(algorithm, key, text)


def _login_hash(algorithm: HashAlg, salt: str, key: str) -> str:
    """Return the §3.2 ``loginHash`` chain: ``HMAC(key, "{user}:{pwHash}")``."""
    password_hash = crypto.user_password_hash(algorithm, PASSWORD, salt)
    assert password_hash == password_hash.upper(), "the first link upper-cases (§3.2)"
    return crypto_hmac(algorithm, key, f"{USER}:{password_hash}")


def crypto_hmac(algorithm: HashAlg, key: str, message: str) -> str:
    """Return the lower-case hex HMAC of §3.2's second link."""
    digest = crypto.hmac_hex(algorithm, key, message)
    assert digest == digest.lower(), "the second link keeps the case it computed (§3.2)"
    return digest


def _encoded(user: str) -> str:
    """Return ``user`` as a path argument (§3.5)."""
    return commands.percent_encode_credential(user)


def _assert_hash_chain(case_id: str, chain: Mapping[str, object]) -> None:
    """Assert the algorithm and the two links of the chain the next command carries.

    The command itself is asserted in :func:`_expected_command`, which rebuilds
    ``loginHash`` from these values; what this adds is the case's own descriptor
    words — the first link upper-cases, the second keeps the case it computed, and
    a missing ``hashAlg`` defaults to SHA1 (§3.1a, §3.2).
    """
    algorithm = HashAlg(str(chain["hash_alg"]))
    if "reason" in chain:
        assert "default" in str(chain["reason"]).lower(), case_id
        assert algorithm is HashAlg.SHA1, case_id
    if "pw_hash" in chain:
        assert str(chain["pw_hash"]) == "UPPER"
        assert str(chain["login_hash"]) == "lowercase-hmac"
    password_hash = crypto.user_password_hash(algorithm, PASSWORD, FAKE_SALT_HEX)
    assert password_hash == password_hash.upper()
    login = _login_hash(algorithm, FAKE_SALT_HEX, FAKE_KEY_HEX)
    assert login == login.lower()
    assert len(login) == (40 if algorithm is HashAlg.SHA1 else 64)


def _assert_failure(case_id: str, want: Mapping[str, object], action: Fail) -> None:
    """Assert one failure action's reason and its §8.4 class."""
    error = action.error
    reason = str(want["reason"])
    assert error.reason == reason, f"{case_id}: reason {error.reason!r}"
    assert isinstance(error, _REASON_ERRORS[reason]), f"{case_id}: §8.4 class for {reason}"
    family = str(want["class"])
    if family == "fatal":
        assert isinstance(error, _FATAL_ERRORS), case_id
    elif family == "connection":
        assert isinstance(error, LoxoneConnectionError), case_id
    elif family == "auth":
        # Auth class means reconnecting cannot heal it (§8.4's "none"/auth rows).
        assert not isinstance(error, LoxoneConnectionError), case_id
    else:  # pragma: no cover - the vector file's own vocabulary
        message = f"{case_id}: unknown failure class {family!r}"
        raise AssertionError(message)


def _assert_event(case_id: str, name: str, event: Action) -> None:
    """Assert the emitted event's type, and that a token event carries a record."""
    assert isinstance(event, Emit)
    if name == "TokenKilled":
        assert isinstance(event.event, TokenKilled), case_id
        return
    if name == "Authenticated":
        # The session event of §4.10 carries **no field at all** — it is the one
        # AuthEvent with nothing to redact — so a stray attribute is a failure here.
        assert isinstance(event.event, Authenticated), case_id
        assert fields(event.event) == (), f"{case_id}: Authenticated is field-less"
        return
    assert isinstance(event.event, TokenChanged), case_id
    assert isinstance(event.event.token, TokenData), case_id


def _take(pending: list[Action], predicate: Callable[[Action], bool]) -> Action:
    """Remove and return the first unconsumed action ``predicate`` accepts."""
    for index, action in enumerate(pending):
        if predicate(action):
            return pending.pop(index)
    message = f"no action matched; remaining: {pending}"
    raise AssertionError(message)


def _sequence(value: object) -> list[object]:
    """Return ``value`` as a list of entries."""
    assert isinstance(value, list)
    return list(value)


# ------------------------------------------------------------------- file completeness


def test_vectors_are_loaded_and_complete() -> None:
    """The suite fails loudly if the vector file is empty, short or unreadable."""
    cases = load_cases()
    assert len(cases) == 72
    assert len(set(case_ids())) == len(cases)
    assert len(transition_cases()) + len(decision_cases("refresh_delay")) + len(decision_cases("rotate_now")) == len(
        cases
    )


def test_every_case_is_dispatched() -> None:
    """Every case id runs in exactly one test: no row of §4.10 goes unasked."""
    ids = set(case_ids())
    transitions = {str(case["id"]) for case in transition_cases()}
    decisions = {str(case["id"]) for case in decision_cases("refresh_delay")} | {
        str(case["id"]) for case in decision_cases("rotate_now")
    }
    assert transitions | decisions == ids
    assert not transitions & decisions


def test_no_case_is_run_twice_or_skipped() -> None:
    """Each case carries the one shape its test dispatches on, exactly once."""
    shapes: list[str] = []
    for case in load_cases():
        given = _mapping(case["given"])
        keys = [key for key in ("input", "refresh_delay", "rotate_now") if key in given]
        assert len(keys) == 1, case
        shapes.append(keys[0])
    assert len(shapes) == len(load_cases())
    assert set(shapes) == {"input", "refresh_delay", "rotate_now"}


def _cited_rows(case: Mapping[str, object]) -> tuple[str, ...]:
    """Return the §4.10 row ids a case's ``source`` string cites."""
    found: list[str] = []
    for chunk in str(case["source"]).split("]"):
        if "4.10 row " not in chunk:
            continue
        # A source string can carry prose after the row id ("row get-key.200 +
        # 3.1a default ..."), so the id is the first word of what follows.
        row = chunk.split("4.10 row ", 1)[1].split(",")[0].strip().split()[0].rstrip(":")
        if row:
            found.append(row)
    return tuple(found)


def test_every_transition_row_of_the_spec_has_a_case() -> None:
    """§4.10's table and the file agree on the states, row for row.

    The spec says the vectors pin the table "row for row, not sampled"; the check
    that keeps that true as the table grows is that every state the table names as
    a starting state is a state some case starts in — including the pre-auth ones,
    which is what the single ``any.close-fatal`` row exists for (§4.10, T-15).
    """
    text = Path("docs/spec/auth.md").read_text(encoding="utf-8")
    table = text.split("4.10 **The state machine", 1)[1].split("## 5.", 1)[0]
    rows = {line.split("|")[1].strip().strip("`") for line in table.splitlines() if line.startswith("| `")}
    assert len(rows) >= 50, f"the spec's transition table was not found ({len(rows)} rows)"
    # Every row a case cites is a row of the table: the file cannot drift from the
    # spec silently, which is what "row for row, not sampled" is worth as a check.
    cited = {row for case in transition_cases() for row in _cited_rows(case)}
    assert cited <= rows, sorted(cited - rows)
    started = {row.split(".")[0] for row in rows} - {"any"}
    # The table spells two states differently from the enum: the row prefix names
    # the exchange, not the member (§4.10).
    spelled = {"keyexchange": "KEY_EXCHANGE", "acquire": "ACQUIRING"}
    starting = {spelled.get(name, name.upper().replace("-", "_")) for name in started}
    stated = {state.name for state in AuthState}
    assert starting <= stated, sorted(starting - stated)
    exercised = {str(_mapping(case["given"])["state"]) for case in transition_cases()}
    assert starting <= exercised, sorted(starting - exercised)
    # The one any-state row is exercised where the spec says it outranks the
    # per-state rows: a pass that has begun, and a session already running.
    fatal = {
        str(_mapping(case["given"])["state"]) for case in transition_cases() if "any.close-fatal" in _cited_rows(case)
    }
    assert {AuthState.KEY_EXCHANGE.name, AuthState.AUTHENTICATED.name} <= fatal


# ------------------------------------------------------- the pure decisions of §4.6/§5.2


@pytest.mark.parametrize("case_id", [str(c["id"]) for c in decision_cases("refresh_delay")])
def test_refresh_delay_vector(case_id: str) -> None:
    """§4.6: ``min(0.9 x remaining, 1 day)``, and the named minimum for no lifespan."""
    case = next(item for item in load_cases() if item["id"] == case_id)
    given = _mapping(_mapping(case["given"])["refresh_delay"])
    now = _from_2009(int(str(given["now"])))
    raw = given.get("valid_until")
    remaining = timedelta(0) if raw is None else _from_2009(int(str(raw))) - now
    assert refresh_delay(remaining) == timedelta(seconds=float(str(_expect(case)["delay_seconds"])))


@pytest.mark.parametrize("case_id", [str(c["id"]) for c in decision_cases("rotate_now")])
def test_rotation_vector(case_id: str) -> None:
    """§5.2: the closed socket first, then the hour, then the command count."""
    case = next(item for item in load_cases() if item["id"] == case_id)
    given = _mapping(_mapping(case["given"])["rotate_now"])
    rotate = crypto.rotate_now(
        socket_open=bool(given["socket_open"]),
        salt_age_seconds=float(str(given["salt_age_seconds"])),
        commands_since_salt=int(str(given["commands_since_salt"])),
    )
    expect = _expect(case)
    assert rotate is bool(expect["rotate"])
    # The salt the machine would use is the one it rotates to, so a rotation
    # decision and a salt change are the same event (§5.1): the caller passes
    # ``rotate_to`` only when this predicate said yes.
    assert rotate is bool(expect["salt_changes"])


def test_refresh_delay_is_the_documented_formula_over_a_range() -> None:
    """§4.6 as a range rule: 0.9 margin, one-day cap, never negative, never zero."""
    assert refresh_delay(timedelta(0)) == auth.TOKEN_REFRESH_MIN_DELAY
    assert refresh_delay(timedelta(seconds=-999)) == auth.TOKEN_REFRESH_MIN_DELAY
    assert refresh_delay(timedelta(days=30)) == timedelta(seconds=const.MAX_REFRESH_DELAY)


@given(seconds=st.integers(min_value=-100000, max_value=10000000))
def test_refresh_delay_is_bounded_and_never_negative(seconds: int) -> None:
    """The delay is ``0.9 x remaining`` capped at one day and never below the minimum."""
    delay = refresh_delay(timedelta(seconds=seconds))
    assert delay >= auth.TOKEN_REFRESH_MIN_DELAY
    assert delay <= timedelta(seconds=const.MAX_REFRESH_DELAY)
    if seconds > 0:
        assert delay == min(timedelta(seconds=seconds * 0.9), timedelta(seconds=const.MAX_REFRESH_DELAY))


# --------------------------------------------------------------- §4.9 firmware floor


@pytest.mark.parametrize("version", [(10, 1), (9, 9), (2,)])
def test_a_firmware_below_the_floor_fails_before_a_byte_is_sent(version: tuple[int, ...]) -> None:
    """§4.9: below 10.2 the attempt fails as unsupported and nothing travels."""
    rig = Rig(firmware=version)
    actions = rig.start(token=False)
    assert rig.machine.state is AuthState.FAILED
    assert len(actions) == 1
    assert isinstance(actions[0], Fail)
    error = actions[0].error
    assert isinstance(error, LoxoneUnsupportedError)
    assert error.reason == "firmware-below-floor"
    assert str(".".join(str(part) for part in version)) in str(error)


@pytest.mark.parametrize("version", [None, (10, 2), (11, 0), (17,)])
def test_the_floor_and_above_proceeds_to_the_key_exchange(version: tuple[int, ...] | None) -> None:
    """§4.9: no report cannot prove a breach, and the floor itself is supported."""
    rig = Rig(firmware=version)
    actions = rig.start(token=False)
    assert rig.machine.state is AuthState.KEY_EXCHANGE
    assert actions == [Send(command=commands.keyexchange(FAKE_KEYEXCHANGE_B64), encrypted=False)]


# ------------------------------------------------------ §4.10's rules stated as sweeps


def test_killtoken_is_unreachable_except_through_the_kill_entry_point() -> None:
    """§4.8: no failure branch, timeout or close may kill a token.

    A test of unreachability, not a comment (auth.md §Improvements): every case of
    the vector file is replayed and the routing word ``killtoken`` must appear in
    exactly the one row that asks for it.
    """
    for case in transition_cases():
        _rig, actions, _ = drive(case)
        words = {_word(a) for a in actions if isinstance(a, Send)}
        if "killtoken" in words:
            assert str(case["id"]) == "am-token-key.200-kill", case["id"]
    assert "killtoken" in _CONTROLS  # the word exists; only its entry point does not


def test_no_failure_ever_drops_a_token_it_was_not_told_to_drop() -> None:
    """§4.6/§4.8: a connection failure keeps the token; only §4.7's dead token goes."""
    for case in transition_cases():
        rig, actions, before = drive(case)
        if before is None:
            continue
        dropped = any(isinstance(a, Fail) for a in actions) and rig.machine.token is None
        if dropped:
            assert str(case["id"]) in {"am-token-key.200-kill", "am-idle.kill-requested"}, case["id"]
        if before is not None and _expect(case).get("token") == "kept":
            assert rig.machine.token is not None, case["id"]


def test_a_reply_for_another_command_changes_nothing_in_every_state() -> None:
    """§4.10: one reply never fires another command's handler."""
    for state in AuthState:
        rig = Rig()
        if state is not AuthState.IDLE:
            rig.reach(state.name, given={"state": state.name, "stored_token": True})
        assert rig.machine.state is state, state
        expected = _STATE_WORD.get(state)
        intruder = "refreshjwt" if expected != "refreshjwt" else "checktoken"
        before = (rig.machine.state, rig.machine.token)
        assert rig.reply(intruder, 200) == [], state
        assert (rig.machine.state, rig.machine.token) == before, state
        assert rig.machine.diagnostics == ("reply-in-wrong-state",), state


def test_an_unroutable_reply_is_a_diagnostic_and_never_a_failure() -> None:
    """§7.4 step 5: an echo that addresses nothing is named, not swallowed."""
    rig = Rig()
    rig.password_login()
    for control in ("", "salt/4f3a/"):
        assert rig.reply_object(_raw_reply(control)) == [], control
        assert rig.machine.diagnostics == ("unroutable-control",), control
    assert rig.machine.state is AuthState.AUTHENTICATED


def test_an_encrypted_outer_echo_resolves_against_what_is_outstanding() -> None:
    """§7.4a **[I]** **LC-F.7-2**: an ``enc`` echo names no inner command."""
    rig = Rig()
    rig.start(token=True)
    rig.reply("keyexchange")
    rig.reply("getkey")
    assert rig.machine.state is AuthState.TOKEN_CHECK
    actions = rig.reply_object(_reply_for("enc", 200, {"validUntil": _to_2009(rig.now)}))
    assert actions == [_authenticated()]
    assert _state_of(rig) is AuthState.AUTHENTICATED


def test_an_html_error_body_is_left_to_the_transport() -> None:
    """§6.7 (protocol spec): the machine has no HTML-error rule and raises nothing."""
    from aioloxone.protocol.ll import HtmlError  # local: one use, and it is a stub class

    rig = Rig()
    rig.password_login()
    before = rig.machine.state
    assert rig.reply_object(HtmlError(code=503, text="<html>restarting</html>")) == []
    assert rig.machine.state is before
    assert rig.machine.diagnostics == ("reply-in-wrong-state",)


@pytest.mark.parametrize("code", [0, 1, 404, 429, 500, 503, 901, 999])
def test_an_unlisted_code_never_becomes_an_auth_failure(code: int) -> None:
    """§4.7's last row: any other code is connection class, never ``AuthRequired``."""
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange")
    rig.reply("getkey2")
    assert rig.machine.state is AuthState.ACQUIRING
    actions = rig.reply("getjwt", code)
    assert len(actions) == 1
    first = actions[0]
    assert isinstance(first, Fail)
    error = first.error
    assert isinstance(error, LoxoneConnectionError)
    assert not isinstance(error, LoxoneAuthError)
    assert error.reason == "token-acquisition-refused"


def test_the_machine_raises_nothing_past_itself() -> None:
    """§4.10: every input in every state returns actions or a diagnostic, never a raise.

    The codes are the ones no row names (``477`` on a key request, ``429`` on a
    token command, ``401`` on a refresh) and the shapes a hostile or confused
    transport could hand over, so an unexpected branch cannot escape as an
    exception the consumer was never told about.
    """
    inputs: list[tuple[str, Callable[[Rig], list[Action]]]] = [
        ("getkey 477", lambda rig: rig.reply("getkey", 477)),
        ("authwithtoken 429", lambda rig: rig.reply("authwithtoken", 429)),
        ("refreshjwt 401", lambda rig: rig.reply("refreshjwt", 401)),
        ("unroutable", lambda rig: rig.reply_object(_raw_reply("salt/4f3a/"))),
        ("bare json", lambda rig: rig.reply_object(_bare_reply(FAKE_TOKEN_TEXT))),
        ("close", lambda rig: rig.close()),
        ("close 4003", lambda rig: rig.close(4003)),
        ("timeout", Rig.timeout),
        ("check", Rig.check),
        ("kill", Rig.kill),
    ]
    for state in AuthState:
        for label, feed in inputs:
            rig = Rig()
            if state is not AuthState.IDLE:
                rig.reach(state.name, given={"state": state.name, "stored_token": True})
            actions = feed(rig)
            assert isinstance(actions, list), (state, label)
            for action in actions:
                assert isinstance(action, Send | Emit | Fail), (state, label)
            assert isinstance(rig.machine.state, AuthState), (state, label)
            assert rig.machine.diagnostics == () or all(
                reason
                in {
                    "reply-in-wrong-state",
                    "unroutable-control",
                    # One word for "this input makes no sense in this state", from
                    # the close, tick, timeout and request doors alike (§4.10).
                    "input-in-wrong-state",
                }
                for reason in rig.machine.diagnostics
            ), (state, label)


def test_a_tick_or_timeout_outside_the_states_that_wait_changes_nothing() -> None:
    """§4.10: ``IDLE``, ``AUTHENTICATED`` and ``FAILED`` have nothing outstanding."""
    for state in (AuthState.IDLE, AuthState.FAILED):
        rig = Rig()
        if state is AuthState.FAILED:
            rig.start(token=False)
            rig.close(4003)
        assert rig.machine.state is state
        assert rig.timeout() == []
        assert rig.machine.diagnostics == ("input-in-wrong-state",)
        assert rig.tick_due() == []


def test_a_check_before_authentication_is_refused_as_a_diagnostic() -> None:
    """§4.4: ``checktoken`` before authentication answers ``400`` — so never ask."""
    rig = Rig()
    assert rig.check() == []
    assert rig.machine.diagnostics == ("input-in-wrong-state",)
    rig.start(token=True)
    assert rig.check() == []
    assert rig.machine.token is not None  # the restart path keeps its token


@pytest.mark.parametrize("state", [AuthState.KEY_EXCHANGE, AuthState.REFRESHING])
def test_kill_without_an_authenticated_socket_is_refused(state: AuthState) -> None:
    """§4.10: ``request_kill`` is legal in ``AUTHENTICATED``, ``IDLE`` and ``FAILED``."""
    rig = Rig()
    if state is AuthState.KEY_EXCHANGE:
        rig.start(token=True)
    else:
        rig.password_login()
        rig.tick_due()
        rig.reply("getkey")
    assert rig.machine.state is state
    assert rig.kill() == []
    assert rig.machine.diagnostics == ("input-in-wrong-state",)
    assert rig.machine.token is not None


def test_kill_with_no_socket_discards_the_local_copy() -> None:
    """§4.8: nothing to carry the command means no command, and a local discard."""
    rig = Rig()
    actions = rig.start(token=True)
    assert actions  # the key exchange went out
    rig.close(1001)
    assert rig.machine.state is AuthState.IDLE
    killed = rig.kill()
    assert rig.machine.token is None
    assert killed == [Emit(event=TokenKilled())]
    assert rig.kill() == []  # nothing left to discard, and no second event


def test_a_restart_with_an_expired_token_still_tries_it() -> None:
    """§4.4: the restart path compares no lifetimes — the Miniserver decides (§4.4)."""
    rig = Rig()
    # ``valid_until`` on its own line: a credential-shaped keyword name next to an
    # arithmetic expression is the line shape the secret scanner reports, whatever the
    # value is (AGENTS.md rule 2 — and this one is a fixture, not a credential).
    yesterday = rig.now - timedelta(days=1)
    expired = Token(token=FAKE_TOKEN_TEXT, valid_until=yesterday)
    actions = rig.machine.start(rig.now, expired, keyexchange=KEYEXCHANGE_COMMAND)
    assert rig.machine.state is AuthState.KEY_EXCHANGE
    assert rig.machine.token is expired
    assert actions == [Send(command=commands.keyexchange(FAKE_KEYEXCHANGE_B64), encrypted=False)]


def test_start_sends_the_key_exchange_command_it_was_handed() -> None:
    """``start`` takes the **finished** command: it sends, it does not build (§4.10).

    The transport owns the Miniserver public key and the RSA step (§2.6), so it builds
    ``jdev/sys/keyexchange/{b64}`` with the command builder and hands that text here.
    Prepending the route again would put the route in the payload and send a command
    no Miniserver recognises on every single pass, so both halves are pinned: the
    command is sent verbatim, and a text that is only a payload is *not* completed
    into one — a caller that forgot the route has to be visible, not half-patched.
    """
    machine = AuthMachine(user=USER, password=PASSWORD)
    (action,) = machine.start(BASE, None, keyexchange=KEYEXCHANGE_COMMAND)
    assert isinstance(action, Send)
    assert action.command == KEYEXCHANGE_COMMAND
    assert action.command.count("keyexchange") == 1, action.command
    assert action.encrypted is False  # §7.6: the key exchange is one of the plain set
    assert action.command == commands.keyexchange(FAKE_KEYEXCHANGE_B64)  # the transport's text

    bare = AuthMachine(user=USER, password=PASSWORD)
    (verbatim,) = bare.start(BASE, None, keyexchange=FAKE_KEYEXCHANGE_B64)
    assert isinstance(verbatim, Send)
    assert verbatim.command == FAKE_KEYEXCHANGE_B64, "no route is added on the machine's side"


def test_refresh_failures_are_per_session_across_passes() -> None:
    """§4.6 / T-70: neither a reconnect nor a new pass resets the counter."""
    rig = Rig()
    rig.password_login()
    rig.fail_refreshes(2)
    assert rig.machine.refresh_failures == 2
    assert rig.machine.state is AuthState.REFRESHING
    rig.close(1006)  # row ``refreshing.fail-close``: the failed refresh counts too
    assert rig.machine.refresh_failures == 3
    assert rig.machine.token is not None  # the token of the session survives (§4.6)
    rig.start(token=True)  # row ``failed.new-pass``: a new pass, the same session
    assert rig.machine.refresh_failures == 3
    rig.reply("keyexchange")  # the token branch: a key first, then the token (§4.4a)
    rig.reply("getkey")
    rig.reply("authwithtoken")
    assert _state_of(rig) is AuthState.AUTHENTICATED
    assert rig.machine.refresh_failures == 3  # a successful login is not the reset
    rig.request_key("refresh")
    rig.reply("getkey")
    rig.reply("refreshjwt")
    assert rig.machine.refresh_failures == 0  # the only reset (§4.6)


@pytest.mark.parametrize("purpose", ["check", "kill", "refresh"])
def test_every_token_command_is_preceded_by_its_own_key_request(purpose: str) -> None:
    """§4.4a: no token command ever travels on a key fetched for another command.

    The hash slot is recomputed here from the key that just landed and the token
    held at that moment, so a command rebuilt on an older key cannot pass.
    """
    rig = Rig()
    rig.password_login()
    token = rig.machine.token
    assert token is not None
    word = _PURPOSE_WORD[purpose]
    asked = rig.request_key(purpose)
    assert [_word(a) for a in asked if isinstance(a, Send)] == ["getkey"], purpose
    issued = [a for a in rig.reply("getkey") if isinstance(a, Send)]
    assert [_word(a) for a in issued] == [word], purpose
    assert isinstance(issued[0], Send)
    assert issued[0].command == getattr(commands, word)(_token_hash(token.hash_alg, token.token), USER), (
        f"{purpose}: the command carries the §3.2 hash of the key that just landed"
    )
    assert issued[0].encrypted is True  # every token command rides ``fenc`` (§7.6)


# ------------------------------------------------------------------ §4.5 token renewal


def test_a_renewed_token_text_in_a_checktoken_reply_rotates_and_emits() -> None:
    """§4.5/§4.10 row ``token-check.200-check``: a new text is stored and announced."""
    rig = Rig()
    rig.start(token=True)
    rig.reply("keyexchange")
    rig.reply("getkey")
    # The login reply carries no token field, so the text stands (§4.5: an emit
    # only when the text actually changed) — but the row still enters
    # AUTHENTICATED, so it still ends with the session event (§4.10, 2026-11-08).
    assert rig.reply(
        "authwithtoken",
        value={"validUntil": _to_2009(rig.now + TOKEN_LIFETIME), "tokenRights": 4},
    ) == [_authenticated()]
    held = rig.held_token()
    assert held.token == FAKE_TOKEN_TEXT
    rig.check()
    rig.reply("getkey")
    actions = rig.reply(
        "checktoken",
        value={"validUntil": _to_2009(rig.now + TOKEN_LIFETIME), "token": FAKE_ROTTEN_TOKEN_TEXT},
    )
    assert [type(a) for a in actions] == [Emit, Emit]
    assert _observables(actions) == [("emit", "TokenChanged"), ("emit", "Authenticated")]
    assert rig.held_token().token == FAKE_ROTTEN_TOKEN_TEXT


def test_a_jwt_looking_checktoken_string_renews_the_token() -> None:
    """The renewal path of ``token-check.200-check`` **[I]**, **LC-F.7-3**."""
    rig = Rig()
    rig.password_login()
    rig.check()
    rig.reply("getkey")
    actions = rig.reply("checktoken", value=FAKE_RENEWED_TOKEN_TEXT)
    assert [type(a) for a in actions] == [Emit, Emit]
    assert _observables(actions) == [("emit", "TokenChanged"), ("emit", "Authenticated")]
    event = actions[0]
    assert isinstance(event, Emit)
    assert isinstance(event.event, TokenChanged)
    assert rig.machine.token is not None
    assert rig.machine.token.token == FAKE_RENEWED_TOKEN_TEXT


def test_a_plain_checktoken_string_is_not_read_as_a_token() -> None:
    """A string that is not JWT-shaped renews nothing (§4.5, §9.2)."""
    rig = Rig()
    rig.password_login()
    before = rig.machine.token
    rig.check()
    rig.reply("getkey")
    assert rig.reply("checktoken", value=FAKE_NOT_A_TOKEN_TEXT) == [_authenticated()]
    assert rig.machine.token == before


def test_the_same_token_text_returned_never_looks_like_a_rotation() -> None:
    """§4.5: a re-authentication on the token already held emits no ``TokenChanged``.

    The row still ends with ``Authenticated`` — the session event says the socket is
    authenticated, not that the credential rotated (§4.10 *Outputs*, 2026-11-08) — so
    this test distinguishes the two events rather than asserting an empty row.
    """
    rig = Rig()
    rig.start(token=True)
    rig.reply("keyexchange")
    rig.reply("getkey")
    actions = rig.reply(
        "authwithtoken",
        value={"validUntil": _to_2009(rig.now + TOKEN_LIFETIME), "token": FAKE_TOKEN_TEXT},
    )
    assert actions == [_authenticated()]
    assert rig.machine.state is AuthState.AUTHENTICATED
    assert rig.held_token().token == FAKE_TOKEN_TEXT


# ---------------------------------------------------------------- §3.1's challenge parse


def test_parse_key_salt_reads_the_documented_object() -> None:
    """§3.1/§3.1a: ``{key, salt, hashAlg}`` in the lowercase-``code`` dialect."""
    salt = parse_key_salt(_reply_for("getkey2", 200, _challenge()))
    assert salt == KeySalt(key=FAKE_KEY_HEX, salt=FAKE_SALT_HEX, hash_alg=HashAlg.SHA256)
    sha1 = parse_key_salt(_reply_for("getkey2", 200, _challenge(algorithm=None)))
    assert sha1.hash_alg is HashAlg.SHA1  # absent means SHA1 [X + P]


def test_parse_key_salt_names_an_unusable_challenge_and_never_guesses() -> None:
    """§3.1a/§6.4: no key, no salt, or text the chains cannot decode is ``salt-unusable``."""
    cases: list[Mapping[str, object]] = [
        {},
        {"key": FAKE_KEY_HEX},
        {"salt": FAKE_SALT_HEX},
        {"key": "", "salt": FAKE_SALT_HEX},
        {"key": FAKE_KEY_HEX, "salt": ""},
        {"key": "3031...", "salt": FAKE_SALT_HEX},  # not hex: the chains cannot decode it
        {"key": "zz", "salt": FAKE_SALT_HEX},
    ]
    for value in cases:
        with pytest.raises(LoxoneProtocolError) as caught:
            parse_key_salt(_reply_for("getkey2", 200, value))
        assert caught.value.reason == "salt-unusable"
    with pytest.raises(LoxoneProtocolError) as caught:
        parse_key_salt(_reply_for("getkey2", 200, "a bare string"))
    assert caught.value.reason == "salt-unusable"
    with pytest.raises(LoxoneUnsupportedError) as unsupported:
        parse_key_salt(_reply_for("getkey2", 200, _challenge(algorithm="MD5")))
    assert unsupported.value.reason == "hash-alg-unsupported"


def test_a_non_hex_challenge_key_fails_the_pass_as_connection_class() -> None:
    """The machine keeps its promise: a bad challenge is an action, not a ``ValueError``."""
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange")
    actions = rig.reply("getkey2", value={"key": "3031...", "salt": FAKE_SALT_HEX, "hashAlg": "SHA256"})
    assert len(actions) == 1
    first = actions[0]
    assert isinstance(first, Fail)
    assert first.error.reason == "salt-unusable"
    assert isinstance(first.error, LoxoneConnectionError)
    assert rig.machine.state is AuthState.FAILED


def test_getkey_reply_object_shape_is_read_too() -> None:
    """LC-F.7-3 leaves the ``getkey`` reply open, so both shapes yield a key (§4.4a)."""
    rig = Rig()
    rig.start(token=True)
    rig.reply("keyexchange")
    actions = rig.reply("getkey", value={"key": FAKE_KEY_HEX})
    assert len(actions) == 1
    first = actions[0]
    assert isinstance(first, Send)
    assert _word(first) == "authwithtoken"


def test_a_getkey_reply_with_no_key_is_not_read_as_an_empty_key() -> None:
    """An unusable key reply is ``salt-unusable``; an empty key never hashes (§4.4a)."""
    for value in ("", {}, {"key": ""}, {"other": FAKE_KEY_HEX}):
        rig = Rig()
        rig.start(token=True)
        rig.reply("keyexchange")
        actions = rig.reply("getkey", value=value)
        assert len(actions) == 1, value
        first = actions[0]
        assert isinstance(first, Fail)
        assert first.error.reason == "salt-unusable"


@pytest.mark.parametrize("value", ["0", "zz", "3031...", "  ", "00 11", FAKE_KEY_HEX + "z"])
def test_a_getkey_key_that_is_not_hex_is_no_usable_key(value: str) -> None:
    """§4.4a, §3.2: a key neither chain can decode fails as a challenge does.

    The token commands hash the token under ``bytes.fromhex(key)``, so a key that is
    not hex text is not a key: the ``getkey2`` reading of §3.1a and §6.1 makes it
    ``salt-unusable`` and returns it as an action. Letting the hex decode run instead
    would push a bare ``ValueError`` past a machine that promises to raise nothing
    (§4.10), and a transport that does not expect one would die on a device quirk.
    """
    rig = Rig()
    rig.start(token=True)
    rig.reply("keyexchange")
    actions = rig.reply("getkey", value=value)
    assert len(actions) == 1, value
    first = actions[0]
    assert isinstance(first, Fail)
    assert first.error.reason == "salt-unusable", value
    assert isinstance(first.error, LoxoneProtocolError), value
    assert rig.machine.state is AuthState.FAILED
    assert rig.machine.token is not None  # a bad key says nothing about the token (§4.6)
    # The key never becomes part of a command, so nothing printable carries it.
    assert str(value) not in repr(first)


def test_the_key_stamp_is_the_instant_the_key_reply_arrived() -> None:
    """Rows ``token-key.200-*``: ``now`` is the reply's instant, not the request's.

    ``key_issued_at`` is the diagnostic that lets a repair conversation say how old a
    spent key is (§4.4a, T-28 retired the age *gate* but kept the stamp). Stamped on
    the request it would report the age of a round trip that had not happened yet, so
    every row that stores it is a reply row.
    """
    rig = Rig()
    rig.start(token=True)
    rig.reply("keyexchange")
    issued = rig.now + timedelta(seconds=3)
    rig.at(issued)
    rig.reply("getkey")
    assert rig.machine.key_issued_at == issued
    rig.reply("authwithtoken")
    # The next chain, one minute later: asking for a key stores nothing, and the stamp
    # moves exactly when the second key arrives.
    rig.at(issued + timedelta(minutes=1))
    rig.tick_due()
    assert rig.machine.key_issued_at is None, "a request out there stores no instant (§4.4a)"
    later = rig.now + timedelta(seconds=5)
    rig.at(later)
    rig.reply("getkey")
    assert rig.machine.key_issued_at == later


@given(
    value=st.one_of(
        st.none(),
        st.text(max_size=40),
        st.dictionaries(st.text(max_size=8), st.text(max_size=8), max_size=4),
        st.dictionaries(st.text(max_size=8), st.integers(), max_size=4),
    )
)
def test_any_challenge_value_raises_only_the_two_protocol_readings(value: object) -> None:
    """Arbitrary challenge text yields ``salt-unusable`` or ``hash-alg-unsupported``."""
    reply = _reply_for("getkey2", 200, value if isinstance(value, Mapping | str) else "x")
    try:
        salt = parse_key_salt(reply)
    except (LoxoneProtocolError, LoxoneUnsupportedError):
        return
    assert isinstance(salt, KeySalt)
    assert salt.key
    assert salt.salt


# ------------------------------------------------------------- §3.4's unknown-user hint


def test_unknown_user_suspicion_is_the_observed_pair_only() -> None:
    """§3.4: a *changing* salt together with SHA256 suggests an unknown user [O]."""
    sha1 = KeySalt(key=FAKE_KEY_HEX, salt=FAKE_SALT_HEX, hash_alg=HashAlg.SHA1)
    same_sha1 = KeySalt(key=FAKE_KEY_HEX, salt="beef", hash_alg=HashAlg.SHA1)
    sha256 = KeySalt(key=FAKE_KEY_HEX, salt="beef", hash_alg=HashAlg.SHA256)
    stable256 = KeySalt(key=FAKE_KEY_HEX, salt=FAKE_SALT_HEX, hash_alg=HashAlg.SHA256)
    assert unknown_user_suspected(sha256, stable256) is True
    assert unknown_user_suspected(stable256, sha256) is True
    assert unknown_user_suspected(sha1, same_sha1) is False  # the salts differ, SHA1
    assert unknown_user_suspected(sha1, sha1) is False
    assert unknown_user_suspected(sha256, sha256) is False


@given(salt=st.text(max_size=8))
def test_a_stable_salt_never_suggests_an_unknown_user(salt: str) -> None:
    """§3.4: the discriminator is a *change*; one salt is never a hint."""
    first = KeySalt(key=FAKE_KEY_HEX, salt=salt, hash_alg=HashAlg.SHA256)
    second = KeySalt(key=FAKE_KEY_HEX, salt=salt, hash_alg=HashAlg.SHA1)
    assert unknown_user_suspected(first, second) is False


# ------------------------------------------------------------------ §4.1/§9.2 the record


def test_the_token_record_persists_what_the_contract_needs_and_no_more() -> None:
    """§9.2: token, expiry, algorithm, weak flag, rights — and no key, no password."""
    token = Token(
        token=FAKE_TOKEN_TEXT,
        key=FAKE_KEY_HEX,
        valid_until=BASE + TOKEN_LIFETIME,
        rights=7,
        unsecure_password=True,
        hash_alg=HashAlg.SHA256,
    )
    data = token.to_data()
    assert data.token == FAKE_TOKEN_TEXT
    assert data.token_rights == 7
    assert data.unsecure_password is True
    assert data.hash_alg == "SHA256"
    assert data.valid_until == _to_2009(BASE + TOKEN_LIFETIME)
    assert data.client_uuid is None  # CG-G10-10: the transport writes the identity
    assert FAKE_KEY_HEX not in repr(data)
    back = Token.from_data(data)
    assert back.token == FAKE_TOKEN_TEXT
    assert back.key == ""  # §4.4a: a restarted client asks for a fresh key
    assert back.valid_until == token.valid_until
    assert back.hash_alg is HashAlg.SHA256
    assert back.rights == 7  # §9.2: the rights the grant carried, not a default
    assert back.unsecure_password is True  # the weak-password warning survives restart


def test_a_grant_without_rights_keeps_the_field_absent() -> None:
    """[P] §9.2 stores no guessed rights on a grant or its later check."""
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange")
    rig.reply("getkey2")
    rig.reply("getjwt", value={"token": FAKE_TOKEN_TEXT, "validUntil": _to_2009(BASE + TOKEN_LIFETIME)})
    assert rig.held_token().to_data().token_rights is None
    rig.check()
    rig.reply("getkey")
    rig.reply("checktoken", value={"tokenRights": 0})
    assert rig.held_token().to_data().token_rights == 0
    assert rig.held_token().valid_until == BASE + TOKEN_LIFETIME
    assert rig.machine.next_refresh == rig.now + auth.TOKEN_REFRESH_MIN_DELAY


def test_a_reloaded_token_keeps_zero_rights_and_a_blank_weak_flag() -> None:
    """§9.2 with §4.1: a record with no rights and no warning reloads as both.

    A restart must not invent rights the grant did not give, nor drop the zero
    that a limited token really has: ``rights`` is an int the consumer compares,
    and ``None`` where ``0`` was stored turns a comparison into a crash.
    """
    until = BASE + TOKEN_LIFETIME
    token = Token(token=FAKE_TOKEN_TEXT, valid_until=until, rights=0)
    data = token.to_data()
    assert data.token_rights == 0
    back = Token.from_data(data)
    assert back.rights == 0
    assert back.unsecure_password is False


def test_remaining_is_the_expiry_minus_the_instant() -> None:
    """§4.6 reads the lifetime from here; the machine reads no clock."""
    until = BASE + timedelta(minutes=5)
    token = Token(token=FAKE_TOKEN_TEXT, valid_until=until)
    assert token.remaining(BASE) == timedelta(minutes=5)
    assert token.remaining(BASE + timedelta(hours=1)) == timedelta(minutes=-55)


def test_no_hash_survives_the_repr_of_a_send() -> None:
    """§9.1: the action a transport prints carries no hash of any kind.

    Three commands reach the consumer inside a :class:`Send`, and each carries a hash
    in its first slot: the ``getjwt`` login hash of §3.2 and §4.1, the token hash of
    §4.4a that every token command carries, and the ``jdev/sps/ios`` hash of §6.2. The
    dataclass repr would print all three whole into a reconnect report or a failed
    assertion, so ``Send`` renders its command through the same redactor the log line
    uses (§9.1) — the secret is hidden, the line that diagnoses it is kept.
    """
    password_login = Rig()
    password_login.start(token=False)
    password_login.reply("keyexchange")
    (login_send,) = password_login.reply("getkey2")
    assert isinstance(login_send, Send)
    login_hash = _login_hash(HashAlg.SHA256, FAKE_SALT_HEX, FAKE_KEY_HEX)

    token_login = Rig()
    token_login.start(token=True)
    token_login.reply("keyexchange")
    (token_send,) = token_login.reply("getkey")
    assert isinstance(token_send, Send)
    token_hash = _token_hash(HashAlg.SHA1, FAKE_TOKEN_TEXT)

    secured = Send(command=commands.ios(login_hash, CONTROL, "on"), encrypted=True)
    exchange = Send(command=KEYEXCHANGE_COMMAND, encrypted=False)

    for action, secret in (
        (login_send, login_hash),
        (token_send, token_hash),
        (secured, login_hash),
        (exchange, FAKE_KEYEXCHANGE_B64),
    ):
        rendered = repr(action)
        assert secret not in rendered, rendered
        assert secret[:8] not in rendered, "a prefix of a secret is still the secret (§9.1)"
        assert "***" in rendered, rendered
    # What the report needs stays readable: the command, its form, the flags.
    assert "getjwt" in repr(login_send)
    assert "encrypted=True" in repr(login_send)
    assert "authwithtoken" in repr(token_send)
    assert "jdev/sys/keyexchange" in repr(exchange)
    assert "encrypted=False" in repr(exchange)


def test_secrets_stay_out_of_every_repr_the_machine_hands_out() -> None:
    """§9.1: tokens, keys and salts print as nothing."""
    token = Token(token=FAKE_TOKEN_TEXT, key=FAKE_KEY_HEX, valid_until=BASE)
    salt = KeySalt(key=FAKE_KEY_HEX, salt=FAKE_SALT_HEX, hash_alg=HashAlg.SHA1)
    request = SecuredRequest(uuid=CONTROL, action="on", code=FAKE_VISU_CODE, created=BASE)
    for item in (token, salt, request):
        for secret in (FAKE_TOKEN_TEXT, FAKE_KEY_HEX, FAKE_SALT_HEX, FAKE_VISU_CODE):
            assert secret not in repr(item), item
    assert repr(token.valid_until) in repr(token)  # the non-secret fields stay diagnosable


# ------------------------------------------------------------------ §6.4 secured queue


def _queue() -> SecuredCommandQueue:
    """Return a queue with §6.4's 30 s no-late-commands bound."""
    return SecuredCommandQueue(timeout=timedelta(seconds=30))


def _secured_request(created: datetime = BASE) -> SecuredRequest:
    """Return one queued state change."""
    return SecuredRequest(uuid=CONTROL, action="on", code=FAKE_VISU_CODE, created=created)


def _salt_reply() -> LLResponse:
    """Return a ``getvisusalt`` success in §3.1's dialect."""
    return _reply_for("getvisusalt", 200, _challenge())


def test_the_queue_releases_exactly_one_entry_per_salt_reply() -> None:
    """§6.4: one round-trip per command; draining several on one reply is the defect."""
    queue = _queue()
    queue.push(_secured_request())
    queue.push(_secured_request(created=BASE + timedelta(seconds=1)))
    assert len(queue) == 2
    assert queue.pending[0].action == "on"
    actions = queue.on_visusalt(_salt_reply(), BASE + timedelta(seconds=2))
    assert len(actions) == 1
    assert isinstance(actions[0], Send)
    assert len(queue) == 1
    assert queue.on_visusalt(_salt_reply(), BASE + timedelta(seconds=3))  # second entry
    assert len(queue) == 0
    assert queue.on_visusalt(_salt_reply(), BASE + timedelta(seconds=4)) == []  # nothing queued


def test_the_secured_command_carries_the_chains_hash_and_travels_encrypted() -> None:
    """§6.1: ``visuHash`` upper, then HMAC over the **bare** hash, then ``ios`` on ``enc``."""
    queue = _queue()
    queue.push(_secured_request())
    actions = queue.on_visusalt(_salt_reply(), BASE + timedelta(seconds=1))
    send = actions[0]
    assert isinstance(send, Send)
    assert send.encrypted is True
    visu_hash = crypto.user_password_hash(HashAlg.SHA256, FAKE_VISU_CODE, FAKE_SALT_HEX)
    assert visu_hash == visu_hash.upper()
    secured = crypto.hmac_hex(HashAlg.SHA256, FAKE_KEY_HEX, visu_hash)
    assert send.command == commands.ios(secured, CONTROL, "on")
    assert FAKE_VISU_CODE not in send.command


def test_a_queued_entry_past_the_bound_is_dropped_as_expired() -> None:
    """§6.4: a gate must not act long after the user gave up."""
    queue = _queue()
    queue.push(_secured_request())
    outcomes = queue.on_visusalt(_salt_reply(), BASE + timedelta(seconds=30))
    assert outcomes == [SecuredCommandExpired(request=_secured_request(), reason="expired")]
    assert len(queue) == 0  # the entry is consumed either way: no replay later


def test_a_failed_salt_reply_lands_on_its_entry_only() -> None:
    """§6.4: ``salt-rejected`` and ``salt-unusable`` fail one entry, never the queue."""
    queue = _queue()
    queue.push(_secured_request())
    queue.push(_secured_request(created=BASE + timedelta(milliseconds=1)))
    rejected = queue.on_visusalt(_reply_for("getvisusalt", 500, "denied"), BASE)
    assert isinstance(rejected[0], SecuredCommandExpired)
    assert rejected[0].reason == "salt-rejected"
    unusable = queue.on_visusalt(_reply_for("getvisusalt", 200, {}), BASE + timedelta(seconds=1))
    assert isinstance(unusable[0], SecuredCommandExpired)
    assert unusable[0].reason == "salt-unusable"
    assert len(queue) == 0


def test_clearing_the_queue_returns_what_a_disconnect_dropped() -> None:
    """§6.4: a reconnect empties the queue and the transport reports the loss."""
    queue = _queue()
    queue.push(_secured_request())
    assert queue.clear() == [_secured_request()]
    assert queue.pending == ()
    assert queue.clear() == []


def test_a_wrong_visualisation_password_is_never_a_session_failure() -> None:
    """§6.2/§8.4: ``Code 500`` on ``ios`` is the *other* password, and the session stands."""
    failure = secured_reply_failure(_reply_for("checkuservisupwd", 500, "denied"))
    assert isinstance(failure, LoxoneSecuredCodeError)
    assert not isinstance(failure, LoxoneAuthError)
    assert secured_reply_failure(_reply_for("checkuservisupwd", 200, '{"Value":"On"}')) is None
    assert secured_reply_failure(_reply_for("checkuservisupwd", 423, "denied")) is None


# --------------------------------------------------------------- the §10 table itself


def test_const_holds_the_spec_section_10_values() -> None:
    """§10 (T-2): the numbers ``aioloxone.protocol.const`` must carry.

    While ``const.py`` is the lane stub this test passes only against the harness
    above, which is a fact worth printing rather than hiding; once the lane that
    owns ``const.py`` lands, :data:`FILLED_CONSTANTS` is empty and this is a plain
    assertion on the shipped table.
    """
    for name, (value, _) in _SPEC_CONSTANTS.items():
        assert getattr(const, name) == value, name
    if FILLED_CONSTANTS:
        pytest.skip(f"const.py is still the lane stub for: {', '.join(sorted(FILLED_CONSTANTS))}")


def test_timebase_helpers_are_the_shipped_ones() -> None:
    """Protocol spec §9: the 2009 base and the unsigned second count.

    Same shape as the §10 test: the placeholder is installed only while the
    shipped helper raises, so this names the dependency instead of hiding it.
    """
    assert _to_2009(_from_2009(500_000_000)) == 500_000_000
    if PLACED_TIMEBASE:
        pytest.skip(f"timebase.py is still the lane stub for: {', '.join(sorted(PLACED_TIMEBASE))}")


def test_an_absent_or_unusable_valid_until_means_an_unknown_lifespan() -> None:
    """§4.6: a missing or non-numeric ``validUntil`` is not a reason to stop refreshing."""
    rig = Rig()
    rig.password_login()
    assert rig.machine.next_refresh is not None
    rig2 = Rig()
    rig2.start(token=True)
    rig2.reply("keyexchange")
    rig2.reply("getkey")
    rig2.reply("authwithtoken", value={"tokenRights": 4})
    assert rig2.machine.token is not None
    assert rig2.machine.next_refresh == rig2.now + auth.TOKEN_REFRESH_MIN_DELAY


@pytest.mark.parametrize("value", [float("nan"), float("inf"), 10**15, True, "not a number"])
def test_an_invalid_token_instant_uses_the_unknown_lifespan(value: object) -> None:
    """[P] Non-finite, out-of-range and wrong-typed reply values never escape as defects."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    assert auth._loxone_instant(value, now) == now  # noqa: SLF001 - the reply boundary helper


@pytest.mark.parametrize("value", [float("nan"), float("inf"), True, "4", None])
def test_an_invalid_token_rights_value_becomes_zero(value: object) -> None:
    """[P] Rights are read only from a finite number, never from a boolean or text."""
    assert auth._as_int(value) == 0  # noqa: SLF001 - the reply boundary helper


def test_a_refresh_point_in_the_past_still_starts_the_refresh() -> None:
    """§4.6: the delay only postpones; a token that is already old refreshes now."""
    rig = Rig()
    rig.start(token=True)
    rig.reply("keyexchange")
    rig.reply("getkey")
    rig.reply("authwithtoken", value={"tokenRights": 4})
    actions = rig.tick_due()
    assert len(actions) == 1
    first = actions[0]
    assert isinstance(first, Send)
    assert _word(first) == "getkey"
    assert first.encrypted is True  # post-auth: §7.6's ``fenc``


# ------------------------------------------------- the readings no transition can fake


def test_a_challenge_field_that_is_not_a_text_is_refused() -> None:
    """§3.1a: a ``hashAlg`` that is not a name at all is refused, never coerced.

    ``0`` is what a numeric firmware field arrives as; reading it as "no hashAlg
    given" would pick SHA1 and hash the login with an algorithm the device never
    named — the guess §3.1a forbids.
    """
    reply = _reply_for("getkey2", 200, {"key": FAKE_KEY_HEX, "salt": FAKE_SALT_HEX, "hashAlg": 0})
    with pytest.raises(LoxoneProtocolError, match="salt-unusable"):
        parse_key_salt(reply)


@pytest.mark.parametrize(
    "value",
    [{}, {"token": ""}, {"token": None}, {"token": 0}],
    ids=["no-field", "blank", "null", "not-text"],
)
def test_an_acquisition_reply_with_no_token_text_fails_the_pass(value: dict[str, object]) -> None:
    """§4.1: ``getjwt`` 200 with no token in the value is a protocol failure, T-46.

    Hard rule 7 is exactly this shape: the command was accepted and answered
    nothing. A pass that carried on would hold an empty token and lose every later
    command to a ``401`` it would blame on the key.
    """
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange")
    rig.reply("getkey2")
    assert _state_of(rig) is AuthState.ACQUIRING
    actions = rig.reply("getjwt", 200, value=value)
    assert len(actions) == 1
    first = actions[0]
    assert isinstance(first, Fail)
    assert first.error.reason == "salt-unusable"
    assert _state_of(rig) is AuthState.FAILED
    assert rig.machine.token is None


def test_the_weak_password_flag_is_stored_without_a_second_warning() -> None:
    """§4.1 with §4.5: only the rows that open or renew a session surface the warning.

    ``unsecurePass`` on a periodic ``checktoken`` refreshes the flag the consumer
    reads; the document's "prominent warning" belongs to the pass that established
    the session, so the two reads of §4.1 are two properties and a consumer can
    report once instead of on every tick.
    """
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange")
    rig.reply("getkey2")
    rig.reply("getjwt", 200, value={**_grant(rig.now, text=FAKE_ROTTEN_TOKEN_TEXT), "unsecurePass": False})
    assert rig.machine.weak_password is False
    assert rig.machine.weak_password_reported is False
    rig.check()
    rig.reply("getkey")
    rig.reply("checktoken", 200, value={"unsecurePass": True})
    assert rig.machine.weak_password is True
    assert rig.machine.weak_password_reported is False


def test_a_tick_before_the_refresh_point_changes_nothing() -> None:
    """§4.6: the computed point is a point, not a suggestion, and an early tick is quiet."""
    rig = Rig()
    rig.password_login()
    due = rig.machine.next_refresh
    assert due is not None
    assert rig.machine.on_tick(due - timedelta(seconds=1)) == []
    assert _state_of(rig) is AuthState.AUTHENTICATED
    assert rig.machine.diagnostics == ()


def test_a_bare_reply_never_reaches_the_key_handlers() -> None:
    """§6.4 with §7.4: only an LL reply carries a route, so only one reaches a handler.

    The bare string is the shape LC-F.6-1 leaves open for ``authwithtoken``; reading
    it as a challenge here would invent a §3.1 reply shape for the login branch.
    """
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange")
    assert _state_of(rig) is AuthState.GET_KEY
    assert rig.reply_object(_bare_reply(FAKE_TOKEN_TEXT)) == []
    assert _state_of(rig) is AuthState.GET_KEY
    assert rig.machine.token is None
    assert rig.machine.diagnostics == ("reply-in-wrong-state",)


@pytest.mark.parametrize(
    ("carried", "stored"),
    [(7.0, 7), ("7", 0), (True, 0), (None, 7)],
    ids=["float", "string", "bool", "missing"],
)
def test_token_rights_are_stored_as_the_integer_the_reply_gives(carried: object, stored: int) -> None:
    """§9.2, T-32: the reply's number is stored; a field that is no number is 0.

    The missing field is §4.5's case: a reply that names no rights leaves the rights
    of the token already held exactly as they were, because nothing was said.
    """
    rig = Rig()
    rig.password_login()
    value: dict[str, object] = {
        "token": FAKE_RENEWED_TOKEN_TEXT,
        "validUntil": _to_2009(rig.now + GRANT_LIFETIME),
    }
    if carried is not None:
        value["tokenRights"] = carried
    rig.request_key("refresh")
    rig.reply("getkey")
    rig.reply("refreshjwt", 200, value=value)
    assert rig.held_token().rights == stored


@pytest.mark.parametrize(
    "value",
    [{"salt": FAKE_SALT_HEX}, {"key": ""}, {"key": 0}],
    ids=["no-field", "blank", "not-text"],
)
def test_a_key_reply_object_that_carries_no_key_is_no_key(value: dict[str, object]) -> None:
    """§7.4, LC-F.7-3: an object value with no readable ``key`` fails the pass.

    The other half of the shape the spec leaves open — a ``getkey`` answer that
    arrives as an object. A missing, blank or non-text key is no key: hashing the
    login against nothing would send a command the device must refuse, and the next
    ``401`` would be blamed on a stale key.
    """
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange")
    actions = rig.reply("getkey2", 200, value=value)
    assert len(actions) == 1
    first = actions[0]
    assert isinstance(first, Fail)
    assert isinstance(first.error, LoxoneProtocolError)
    assert first.error.reason == "salt-unusable"
    assert _state_of(rig) is AuthState.FAILED


def test_a_stored_token_key_reply_that_carries_no_key_refuses_the_command() -> None:
    """§4.4a: a ``getkey`` for a stored token that names no key stops the chain.

    This is ``_key_from_value``'s third answer. Hashing the stored token against no
    key at all would send a command the device must refuse, and spending the chain's
    one retry on it would leave the real ``401`` untried.
    """
    rig = Rig()
    rig.password_login()
    rig.check()
    rig.reply("checktoken", 401)
    assert _state_of(rig) is AuthState.TOKEN_KEY
    actions = rig.reply("getkey", 200, value={"salt": FAKE_SALT_HEX})
    assert len(actions) == 1
    first = actions[0]
    assert isinstance(first, Fail)
    assert isinstance(first.error, LoxoneProtocolError)
    assert first.error.reason == "salt-unusable"
    assert _state_of(rig) is AuthState.FAILED
    assert rig.machine.token is not None


def test_a_check_reply_refreshes_the_rights_and_keeps_the_ones_it_omits() -> None:
    """§9.2 with §4.5: ``checktoken`` refreshes the rights it names and nothing else.

    The acquisition rows are not the only writers: §9.2 says the bitmap is
    "refreshed from ``authwithtoken``/``checktoken`` replies that carry one", and the
    row that carries none leaves the stored bitmap alone. A periodic check that
    zeroed the rights would tell a consumer its token had lost its permissions, and
    the only cure it could offer is a new login.
    """
    rig = Rig()
    rig.token_login()
    assert rig.held_token().rights == 7  # what the fixture's auth-with-token grant gave
    rig.check()
    rig.reply("getkey")
    rig.reply("checktoken", 200, value={"tokenRights": 9, "validUntil": _to_2009(rig.now + GRANT_LIFETIME)})
    assert rig.held_token().rights == 9
    rig.check()
    rig.reply("getkey")
    rig.reply("checktoken", 200, value={"validUntil": _to_2009(rig.now + GRANT_LIFETIME)})
    assert rig.held_token().rights == 9


def test_a_fresh_token_command_gets_its_own_retry_after_another_spent_one() -> None:
    """§4.10's counter rule: the retry is one per command chain, not one per session.

    The flag is set when a retry is spent and cleared when a fresh token command is
    issued. Read per session it would deny the next command its documented retry,
    and a whole family of stale-key ``401``s would be answered by dropping a token
    that was never invalid (§4.7's first row).
    """
    rig = Rig()
    rig.token_login()
    rig.check()
    rig.reply("getkey")
    rig.reply("checktoken", 401)
    assert rig.machine.stale_key_retry_used is True
    rig.reply("getkey")
    rig.reply("checktoken", 200)
    assert _state_of(rig) is AuthState.AUTHENTICATED
    assert rig.machine.stale_key_retry_used is True  # still the last chain's reading
    rig.check()
    assert rig.machine.stale_key_retry_used is False  # a new chain, a retry of its own
    rig.reply("getkey")
    actions = rig.reply("checktoken", 401)
    assert [type(a).__name__ for a in actions] == ["Send"]
    assert _word(actions[0]) == "getkey"
    assert rig.machine.token is not None


# ------------------------------------------- what the §8.4 classes must also carry


@pytest.mark.parametrize(
    ("code", "reason"),
    [
        (401, "credentials-rejected"),
        (403, "token-rights-denied"),
        (420, "auth-deadline"),
        (400, "token-acquisition-refused"),
        (500, "token-acquisition-refused"),
    ],
    ids=["401", "403", "420-deadline", "400", "500"],
)
def test_the_answered_code_travels_in_the_error_it_came_from(code: int, reason: str) -> None:
    """§8.2 with §8.4: a failure the device answered carries the code it answered.

    The vectors pin the reason word and the class; the code is the third part of what
    a consumer sees, and it is the only thing that tells an operator whether the
    Miniserver said "no credentials", "no rights" or "not yet" (§8.2's code list).
    """
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange")
    rig.reply("getkey2")
    actions = rig.reply("getjwt", code)
    assert len(actions) == 1
    first = actions[0]
    assert isinstance(first, Fail)
    assert first.error.reason == reason
    assert first.error.code == code


def test_a_key_request_the_device_refused_carries_its_code() -> None:
    """§2.5 with §8.2: ``getkey2`` refused is a connection failure naming the code."""
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange")
    actions = rig.reply("getkey2", 401)
    first = actions[0]
    assert isinstance(first, Fail)
    assert first.error.reason == "key-request-rejected"
    assert first.error.code == 401


def test_a_fatal_ll_code_on_a_token_command_carries_its_code() -> None:
    """§8.2 with §4.10: ``423`` on ``checktoken`` is user-disabled, code and all."""
    rig = Rig()
    rig.token_login()
    rig.check()
    rig.reply("getkey")
    actions = rig.reply("checktoken", 423)
    first = actions[0]
    assert isinstance(first, Fail)
    assert isinstance(first.error, LoxoneUserDisabledError)
    assert first.error.reason == "user-disabled"
    assert first.error.code == 423


def test_a_failure_of_shape_carries_no_code_because_nothing_answered() -> None:
    """§8.4: a reply that is unusable names no code; only an answer has one.

    Reading the machine's own 200 into the error would tell the operator the device
    refused, when in fact it answered successfully with nothing usable in it.
    """
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange")
    rig.reply("getkey2")
    actions = rig.reply("getjwt", 200, value={})
    first = actions[0]
    assert isinstance(first, Fail)
    assert first.error.reason == "salt-unusable"
    assert first.error.code is None


def test_a_successful_exchange_clears_the_public_key_streak() -> None:
    """§2.6: the streak counts consecutive failures, so success resets it.

    Without the reset four exchanges spread over a day — each one fixing a transient
    fetch failure — would reach ``PUBLIC_KEY_FAILURE_LIMIT`` and start telling the
    user their stored key is the suspect when every key was accepted in the end.
    """
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange", 401)
    rig.start(token=False)
    rig.reply("keyexchange", 401)
    assert rig.machine.public_key_failures == 2
    assert rig.machine.public_key_repair_hint is False
    rig.start(token=False)
    rig.reply("keyexchange")
    assert rig.machine.public_key_failures == 0
    assert rig.machine.public_key_repair_hint is False


@pytest.mark.parametrize(
    ("carried", "stored"),
    [(FAKE_KEY_HEX, FAKE_KEY_HEX), (None, ""), ("", ""), (0, "")],
    ids=["text", "missing", "blank", "not-text"],
)
def test_the_key_stored_with_a_token_comes_from_the_reply_that_granted_it(carried: object, stored: str) -> None:
    """§4.1 with §9.2: the key the token will be hashed with is the reply's, as text.

    A grant that names no key, or names one that is not text, stores the empty
    string: the next ``401`` then fetches a key rather than hashing the token against
    something the device never sent (§4.4a).
    """
    value: dict[str, object] = {**_grant(Rig().now), "key": carried}
    if carried is None:
        value.pop("key")
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange")
    rig.reply("getkey2")
    rig.reply("getjwt", 200, value=value)
    assert rig.held_token().key == stored


def test_every_failure_the_machine_surfaces_names_a_reason_and_a_message() -> None:
    """§8.4: every surfaced error is a reason word **and** a sentence.

    The reason word is what the contract maps; the message is what a log line and a
    UI show. A failure with an empty message is undiagnosable after the fact, and
    these paths are reached by firmware behaviour nobody has captured.
    """

    def keyexchange_refused(rig: Rig) -> list[Action]:
        rig.start(token=False)
        return rig.reply("keyexchange", 400)

    def key_request_refused(rig: Rig) -> list[Action]:
        rig.start(token=False)
        rig.reply("keyexchange")
        return rig.reply("getkey2", 401)

    def credentials_refused(rig: Rig) -> list[Action]:
        rig.start(token=False)
        rig.reply("keyexchange")
        rig.reply("getkey2")
        return rig.reply("getjwt", 403)

    def user_disabled(rig: Rig) -> list[Action]:
        rig.token_login()
        rig.check()
        rig.reply("getkey")
        return rig.reply("checktoken", 423)

    def blocked(rig: Rig) -> list[Action]:
        rig.password_login()
        return rig.close(4003)

    def refresh_limit(rig: Rig) -> list[Action]:
        rig.token_login()
        rig.enter_refreshing()
        rig.fail_refreshes(2)
        return rig.reply("refreshjwt", 400)

    def deadline(rig: Rig) -> list[Action]:
        rig.start(token=False)
        rig.reply("keyexchange")
        return rig.timeout()

    for drive_case, reason in [
        (keyexchange_refused, "keyexchange-rejected"),  # §2.5: only 401 names the key
        (key_request_refused, "key-request-rejected"),
        (credentials_refused, "token-rights-denied"),
        (user_disabled, "user-disabled"),
        (blocked, "user-blocked"),
        (refresh_limit, "token-refresh-failed"),
        (deadline, "timeout"),
    ]:
        rig = Rig()
        actions = drive_case(rig)
        failures = [action for action in actions if isinstance(action, Fail)]
        assert failures, reason
        error = failures[0].error
        assert error.reason == reason, f"{reason}: {error.reason!r}"
        assert str(error).strip(), f"{reason}: an error with no message"


def test_a_key_exchange_refusal_carries_the_code_that_refused_it() -> None:
    """§2.5 with §8.2: both keyexchange refusals keep the code the device answered.

    401 and 400 are different diagnoses — the stored key against the command itself —
    and the reason words say which; the code is what lets an operator match the line
    to the Miniserver's own log of the same pass.
    """
    for code, reason in [(401, "public-key-stale"), (400, "keyexchange-rejected")]:
        rig = Rig()
        rig.start(token=False)
        actions = rig.reply("keyexchange", code)
        first = actions[0]
        assert isinstance(first, Fail)
        assert first.error.reason == reason
        assert first.error.code == code


def test_a_key_refused_for_a_token_command_carries_its_code() -> None:
    """§4.4a / row ``token-key.500``: a refused key request reports the code, not 200."""
    rig = Rig()
    rig.token_login()
    rig.request_key("refresh")
    actions = rig.reply("getkey", 500)
    first = actions[0]
    assert isinstance(first, Fail)
    assert first.error.reason == "key-request-rejected"
    assert first.error.code == 500


def test_the_refresh_that_gives_up_carries_the_code_that_finished_it() -> None:
    """Rows ``refreshing.fail-reply``/``failures-exhausted``: the counted codes, too.

    A refusal below the limit is counted silently and the token is kept, so the code
    only surfaces once the retry line is reached — and then it is the code of the
    refusal that finished the line, which is what the transport logs with the
    ``RECONNECTING`` report (§4.6, §8.2).
    """
    rig = Rig()
    rig.token_login()
    rig.enter_refreshing()
    rig.fail_refreshes(2)
    actions = rig.reply("refreshjwt", 500)
    first = actions[0]
    assert isinstance(first, Fail)
    assert first.error.reason == "token-refresh-failed"
    assert first.error.code == 500


def test_a_refresh_timeout_at_the_limit_reports_the_exhausted_reason() -> None:
    """Rows ``refreshing.fail-timeout`` and ``refreshing.failures-exhausted``.

    Under the limit a timeout is counted silently; **at** the limit the reason is
    ``token-refresh-failed``, not ``timeout``. The transport maps one word to
    ``RECONNECTING`` and the other to a retry of the same pass, and §8.4 is explicit
    that an exhausted refresh line is never an ``AUTH_REQUIRED``: an auth prompt
    invites the user to destroy the token that still works (§4.6).
    """
    rig = Rig()
    rig.token_login()
    rig.fail_refreshes(const.TOKEN_REFRESH_MAX_FAILURES - 1)
    actions = rig.timeout()
    assert rig.machine.state is AuthState.FAILED
    assert rig.machine.token is not None, "§4.6: the exhausted line keeps the token"
    (first,) = actions
    assert isinstance(first, Fail)
    assert first.error.reason == "token-refresh-failed"
    assert isinstance(first.error, LoxoneConnectionError)
    assert not isinstance(first.error, LoxoneTimeoutError), "the exhausted word, not the timeout"
    assert rig.machine.refresh_failures == const.TOKEN_REFRESH_MAX_FAILURES


def test_a_close_that_ends_the_last_refresh_attempt_fails_the_attempt() -> None:
    """§4.6 counts a close like a code or a timeout, so the last one exhausts (T-70).

    Below the limit ``refreshing.fail-close`` owns the reply: back to ``IDLE`` with
    ``connection-lost``, which is what a reconnect looks like. The close that brings
    the counter to ``TOKEN_REFRESH_MAX_FAILURES`` is the exhausted row instead: the
    attempt fails, the token stays, and the reason says the refresh line is spent
    rather than that the socket moved.
    """
    below = Rig()
    below.token_login()
    below.enter_refreshing()
    (lost,) = below.close(1006)
    assert isinstance(lost, Fail)
    assert lost.error.reason == "connection-lost"
    assert below.machine.state is AuthState.IDLE
    assert below.machine.refresh_failures == 1

    exhausted = Rig()
    exhausted.token_login()
    exhausted.fail_refreshes(const.TOKEN_REFRESH_MAX_FAILURES - 1)
    (final,) = exhausted.close(1006)
    assert isinstance(final, Fail)
    assert final.error.reason == "token-refresh-failed"
    assert isinstance(final.error, LoxoneConnectionError)
    assert final.error.close_code == 1006, "the close that finished the line is named"
    assert exhausted.machine.state is AuthState.FAILED
    assert exhausted.machine.token is not None
    assert exhausted.machine.refresh_failures == const.TOKEN_REFRESH_MAX_FAILURES


def test_three_passes_that_each_close_during_a_refresh_end_the_attempt() -> None:
    """§4.6 / T-70: closes accumulate across passes, and the third one bites.

    A device that drops the socket during every refresh never reaches the answered-code
    row at all, so a per-pass counter would refresh forever. Each pass restarts
    normally; the count does not, and the third close fails the attempt with the
    exhausted word instead of starting a fourth pass.
    """
    rig = Rig()
    rig.token_login()
    for attempt in range(1, const.TOKEN_REFRESH_MAX_FAILURES + 1):
        rig.enter_refreshing()
        (action,) = rig.close(1006)
        assert isinstance(action, Fail)
        assert rig.machine.refresh_failures == attempt
        if attempt < const.TOKEN_REFRESH_MAX_FAILURES:
            assert action.error.reason == "connection-lost"
            assert rig.machine.state is AuthState.IDLE
            rig.start(token=True)  # row ``failed.new-pass``/``idle.start``: the next pass
            rig.reply("keyexchange")
            rig.reply("getkey")
            rig.reply("authwithtoken")
        else:
            assert action.error.reason == "token-refresh-failed"
            assert rig.machine.state is AuthState.FAILED
            assert rig.machine.token is not None


def test_a_fatal_close_code_is_the_code_the_error_carries() -> None:
    """§8.1: the two codes that are never retried say which of them it was."""
    for code, reason in [(4003, "user-blocked"), (4006, "user-disabled")]:
        rig = Rig()
        rig.password_login()
        actions = rig.close(code)
        first = actions[0]
        assert isinstance(first, Fail)
        assert first.error.reason == reason
        assert first.error.code == code


def test_a_token_refusal_recorded_on_the_way_out_carries_its_code() -> None:
    """§4.10 row ``authwithtoken.477``: the recorded error is the one to report later.

    The pass does not fail — the machine drops the token and logs in again — so the
    only trace of the refused token is what it recorded. Without the code in it the
    transport cannot tell a dead token (477) from a key that expired (401) when it
    reports the reconnect.
    """
    rig = Rig()
    rig.start(token=True)  # a stored token: key exchange, then a key, then the token
    rig.reply("keyexchange")
    rig.reply("getkey")  # authwithtoken is out there, unanswered
    actions = rig.reply("authwithtoken", 477)
    assert any(isinstance(action, Send) and "getkey2" in str(action.command) for action in actions)
    error = rig.machine.recorded_error
    assert error is not None
    assert error.reason == "token-invalid"
    assert error.code == 477


def test_an_unusable_challenge_names_its_reason_and_its_message() -> None:
    """§2.4: a challenge with nothing usable in it is a protocol failure with both.

    This is the one failure the machine reports with no code — the device answered
    successfully, so 200 is not the answer's diagnosis either. The reason word and
    the sentence are all the operator gets, so both have to be there.
    """
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange")
    rig.reply("getkey2")
    actions = rig.reply("getjwt", 200, value={})
    first = actions[0]
    assert isinstance(first, Fail)
    assert first.error.reason == "salt-unusable"
    assert first.error.code is None
    assert str(first.error).strip()


def test_the_grant_sets_every_field_of_the_stored_token() -> None:
    """§4.1 with §9.2: expiry, rights, the weak flag and the algorithm are the reply's.

    The vectors say a token was stored; this says *as what*. An expiry the machine
    invented renews at the wrong minute (§4.6) and can outlive the device's own
    validity; rights that are not the grant's make the consumer's rights check wrong
    in the unsafe direction; the flag the device raised is the warning the user has
    to see (§4.5); and the algorithm is the challenge's, because the token is hashed
    with it from now on (§3.1a).
    """
    expiry = Rig().now + timedelta(hours=9)
    rig = Rig()
    rig.start(token=False)
    rig.reply("keyexchange")
    rig.reply("getkey2", 200, value=_challenge(algorithm="SHA1"))
    rig.reply(
        "getjwt",
        200,
        value={
            "token": FAKE_TOKEN_TEXT,
            "validUntil": _to_2009(expiry),
            "tokenRights": 5,
            "unsecurePass": False,
        },
    )
    held = rig.held_token()
    assert held.token == FAKE_TOKEN_TEXT
    assert held.valid_until == expiry
    assert held.rights == 5
    assert held.unsecure_password is False
    assert held.hash_alg is HashAlg.SHA1
    assert rig.machine.weak_password is False


def test_a_refresh_grant_replaces_every_field_it_carries() -> None:
    """Row ``refreshing.200``: a renewal is a whole record, not a new token text.

    The point of renewing is a later expiry and the rights that go with it; a renew
    that kept the old expiry would schedule the next refresh against a lifetime the
    device has already replaced, and the following one would arrive after the token
    died (§4.6). A field the reply omits stands — asserted in the §4.5 renewal tests.
    """
    rig = Rig()
    rig.token_login()
    rig.enter_refreshing()
    expiry = rig.now + timedelta(days=3)
    rig.reply(
        "refreshjwt",
        200,
        value={
            "token": FAKE_RENEWED_TOKEN_TEXT,
            "validUntil": _to_2009(expiry),
            "tokenRights": 9,
            "unsecurePass": True,
        },
    )
    held = rig.held_token()
    assert held.token == FAKE_RENEWED_TOKEN_TEXT
    assert held.valid_until == expiry
    assert held.rights == 9
    assert held.unsecure_password is True


def test_a_plain_close_carries_the_code_that_closed_the_socket() -> None:
    """§8.1: an ordinary close keeps its code, because the policy is read from it.

    1006 and 1011 both mean "socket went away" to the machine and both keep the
    token; which of them it was is what the transport logs beside its backoff step,
    and the two 4003/4006 codes that never come back this way are asserted in the
    fatal-close test above.
    """
    for code in (1006, 1011, 4007):
        rig = Rig()
        rig.password_login()
        actions = rig.close(code)
        first = actions[0]
        assert isinstance(first, Fail)
        assert first.error.reason == "connection-lost"
        assert first.error.close_code == code


def test_token_forgotten_during_key_exchange_never_starts_password_login() -> None:
    """[P] Losing the only credential while keyexchange is pending ends the pass (§4.7)."""
    rig = Rig()
    rig.machine = AuthMachine(user=USER, password=None)
    actions = rig.start(token=True)
    actions += rig.machine.forget_token()
    (failure,) = rig.reply("keyexchange")
    actions.append(failure)
    actions += rig.reply("getkey2")
    assert [_word(action) for action in actions if isinstance(action, Send)] == ["keyexchange"]
    assert isinstance(failure, Fail)
    assert isinstance(failure.error, LoxoneTokenError)
    assert failure.error.reason == "token-invalid"
    assert rig.machine.state is AuthState.FAILED


def test_token_only_rejects_an_unexpected_password_challenge() -> None:
    """[P] Even an erroneous transition to GET_KEY cannot send getjwt (§4.7)."""
    rig = Rig()
    rig.machine = AuthMachine(user=USER, password=None)
    rig.machine._state = AuthState.GET_KEY  # noqa: SLF001 - inject an otherwise unreachable state
    (failure,) = rig.reply("getkey2")
    assert isinstance(failure, Fail)
    assert isinstance(failure.error, LoxoneTokenError)
    assert failure.error.reason == "token-invalid"
    assert rig.machine.state is AuthState.FAILED


@pytest.mark.parametrize("word", ["authwithtoken", "checktoken", "refreshjwt"])
@pytest.mark.parametrize("code", [401, 477])
def test_token_only_refusal_never_starts_password_login(word: str, code: int) -> None:
    """[P] A second 401 or a 477 ends a token-only pass (auth §4.7)."""
    rig = Rig()
    rig.machine = AuthMachine(user=USER, password=None)
    if word == "authwithtoken":
        rig.start(token=True)
        rig.reply("keyexchange")
    else:
        rig.token_login()
        rig.request_key("refresh" if word == "refreshjwt" else "check")
    rig.reply("getkey")
    if code == 401:
        retry = rig.reply(word, code)
        assert [_word(a) for a in retry if isinstance(a, Send)] == ["getkey"]
        rig.reply("getkey")
    (failure,) = rig.reply(word, code)
    assert isinstance(failure, Fail)
    assert isinstance(failure.error, LoxoneTokenError)
    assert failure.error.reason == "token-invalid"
    assert failure.error.code == code
    assert rig.machine.password_logins == 0
    assert rig.machine.token is None
    (restart,) = rig.start(token=False)
    assert isinstance(restart, Fail)
    assert isinstance(restart.error, LoxoneTokenError)


def test_command_action_is_private_but_sent_verbatim() -> None:
    """[P] A free-text action stays on the wire and out of shared diagnostics (§9.1)."""
    action = "synthetic/action text"
    cmd = Command(uuid=CONTROL, action=action)
    assert action not in repr(cmd)
    assert redacted_payload(cmd) == {"uuid": CONTROL, "action": REDACTION_MARKER, "verify": None}
    assert to_jsonable(cmd) == {"uuid": CONTROL, "action": action, "verify": None}
    assert commands.io(cmd.uuid, cmd.action) == f"jdev/sps/io/{CONTROL}/{action}"


def test_secured_action_is_private_but_sent_verbatim() -> None:
    """[P] The secured queue releases the original action and marks both sensitive fields (§9.1)."""
    action = "synthetic/secured text"
    request = SecuredRequest(uuid=CONTROL, action=action, code=FAKE_VISU_CODE, created=BASE)
    assert action not in repr(request)
    assert redacted_payload(request) == {
        "uuid": CONTROL,
        "action": REDACTION_MARKER,
        "code": REDACTION_MARKER,
        "created": BASE.isoformat(),
    }
    queue = _queue()
    queue.push(request)
    (send,) = queue.on_visusalt(_salt_reply(), BASE)
    assert isinstance(send, Send)
    assert send.command.endswith(f"/{CONTROL}/{action}")
