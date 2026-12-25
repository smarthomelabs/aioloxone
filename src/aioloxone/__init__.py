"""aioloxone: async, typed client library for the Loxone Miniserver.

Pre-1.0. The session contract (contract v1) defines the public surface: the
shapes below, the error hierarchy in :mod:`aioloxone.errors`, the one
redaction rule set in :mod:`aioloxone.redaction`, and the prose rules in
``docs/contract.md``. :class:`aioloxone.transport.MiniserverClient` connects
to a Miniserver and keeps itself connected; :mod:`aioloxone.testing` ships a
fake Miniserver for tests.

The library speaks HTTP and the websocket exclusively through an
`aiohttp.ClientSession` owned by the caller and never imports Home Assistant.

This package root re-exports the names the committed interface snapshot
lists (``docs/provenance/interface/aioloxone/__init__.pyi``), the three public
names the accepted CG rulings add to the contract and error surfaces —
``Target`` (CG-G10-13), ``StructureStore`` (CG-G10-3) and
``LoxoneArgumentError`` (CG-G10-8) — and, since WP-P.8, the client and what a
consumer of it needs: ``MiniserverClient``, ``ApiKeyInfo``,
``AuthFailureLedger``, the one-call ``probe`` and the raw-command gate
``validate_command_path`` (review finding M16). The applied structure is one
type, :class:`aioloxone.structure.Structure`: this module exports that class,
and ``aioloxone.contract`` declares it without defining a second shape.

The five deferred names — the four that live in :mod:`aioloxone.transport` and
the raw-command gate in :mod:`aioloxone.protocol.commands` — resolve on first
attribute access (PEP 562), so importing ``aioloxone`` neither imports
``aiohttp`` nor ``cryptography``: the shipped fake Miniserver stays independent
of the client (``docs/spec/testing.md`` §8.5), and a consumer that only wants a
contract type does not load the crypto backend. ``from aioloxone import
MiniserverClient`` is still the one import path, and the type is static for a
type checker.

Nothing else is added here: the redaction rule set is reached through the
module CG-3 names, ``aioloxone.redaction``.
"""

from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING, Final

from .contract import (
    CONTRACT_VERSION,
    AuthRequired,
    Command,
    CommandResult,
    ConnectionChanged,
    ConnectionState,
    DaytimerEntry,
    DaytimerEvent,
    MiniserverSession,
    OutOfService,
    SessionEvent,
    SessionStats,
    SlotsExhausted,
    Snapshot,
    StateValue,
    StructureChanged,
    StructureStore,
    Target,
    TextStateEvent,
    TokenChanged,
    TokenData,
    Unsubscribe,
    VerifySpec,
    WeatherEntry,
    WeatherEvent,
    to_jsonable,
)
from .errors import (
    ErrorReason,
    LoxoneArgumentError,
    LoxoneAuthError,
    LoxoneCommandError,
    LoxoneCommandRejected,
    LoxoneConnectionError,
    LoxoneError,
    LoxoneInvalidCredentialsError,
    LoxoneLockedError,
    LoxoneOutOfServiceError,
    LoxoneProtocolError,
    LoxoneSecuredCodeError,
    LoxoneSlotsExhaustedError,
    LoxoneTimeoutError,
    LoxoneTokenError,
    LoxoneUnsupportedError,
    LoxoneUserBlockedError,
    LoxoneUserDisabledError,
)
from .structure import Structure

if TYPE_CHECKING:
    from .protocol.commands import validate_command_path
    from .transport import ApiKeyInfo, AuthFailureLedger, MiniserverClient, probe

__all__ = [
    "CONTRACT_VERSION",
    "ApiKeyInfo",
    "AuthFailureLedger",
    "AuthRequired",
    "Command",
    "CommandResult",
    "ConnectionChanged",
    "ConnectionState",
    "DaytimerEntry",
    "DaytimerEvent",
    "ErrorReason",
    "LoxoneArgumentError",
    "LoxoneAuthError",
    "LoxoneCommandError",
    "LoxoneCommandRejected",
    "LoxoneConnectionError",
    "LoxoneError",
    "LoxoneInvalidCredentialsError",
    "LoxoneLockedError",
    "LoxoneOutOfServiceError",
    "LoxoneProtocolError",
    "LoxoneSecuredCodeError",
    "LoxoneSlotsExhaustedError",
    "LoxoneTimeoutError",
    "LoxoneTokenError",
    "LoxoneUnsupportedError",
    "LoxoneUserBlockedError",
    "LoxoneUserDisabledError",
    "MiniserverClient",
    "MiniserverSession",
    "OutOfService",
    "SessionEvent",
    "SessionStats",
    "SlotsExhausted",
    "Snapshot",
    "StateValue",
    "Structure",
    "StructureChanged",
    "StructureStore",
    "Target",
    "TextStateEvent",
    "TokenChanged",
    "TokenData",
    "Unsubscribe",
    "VerifySpec",
    "WeatherEntry",
    "WeatherEvent",
    "probe",
    "to_jsonable",
    "validate_command_path",
]

#: The public names whose defining module this package must not import: the
#: transport's (``aiohttp``, so ``aioloxone.testing``'s fake Miniserver never
#: pulls the client in — ``docs/spec/testing.md`` §8.5) and the command gate's
#: (``cryptography``, through ``protocol.crypto``, which a consumer reading a
#: contract type has no use for). Each resolves on first attribute access.
#: ``from aioloxone import X`` works unchanged either way.
_DEFERRED_EXPORTS: Final[dict[str, str]] = {
    "ApiKeyInfo": "transport",
    "AuthFailureLedger": "transport",
    "MiniserverClient": "transport",
    "probe": "transport",
    "validate_command_path": "protocol.commands",
}


def __getattr__(name: str) -> object:
    """Resolve one deferred export on first use (PEP 562), or refuse the name.

    Raises:
        AttributeError: the name is not a deferred export and not defined here.
    """
    home = _DEFERRED_EXPORTS.get(name)
    if home is not None:
        from importlib import import_module  # noqa: PLC0415 - the indirection is the deferral

        return getattr(import_module(f".{home}", __name__), name)
    message = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(message)


try:
    __version__ = version("aioloxone")
except PackageNotFoundError:  # pragma: no cover - running from a bare source checkout
    __version__ = "0.0.0+unknown"
