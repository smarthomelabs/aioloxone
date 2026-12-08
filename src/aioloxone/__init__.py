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

The four names that live in :mod:`aioloxone.transport` resolve on first
attribute access (PEP 562), so importing ``aioloxone`` does not import
``aiohttp`` and the shipped fake Miniserver stays independent of the client
(``docs/spec/testing.md`` §8.5). ``from aioloxone import MiniserverClient`` is
still the one import path, and the type is static for a type checker.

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
from .protocol.commands import validate_command_path
from .structure import Structure

if TYPE_CHECKING:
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

#: The public names whose module imports ``aiohttp``: resolved on first
#: attribute access, so ``import aioloxone`` stays light and
#: ``aioloxone.testing``'s fake Miniserver never pulls the transport in
#: (``docs/spec/testing.md`` §8.5). ``from aioloxone import X`` works unchanged.
_DEFERRED_EXPORTS: Final = frozenset({"ApiKeyInfo", "AuthFailureLedger", "MiniserverClient", "probe"})


def __getattr__(name: str) -> object:
    """Resolve one deferred export on first use (PEP 562), or refuse the name.

    Raises:
        AttributeError: the name is not a deferred export and not defined here.
    """
    if name in _DEFERRED_EXPORTS:
        from . import transport  # noqa: PLC0415 - the import this indirection exists to defer

        return getattr(transport, name)
    message = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(message)


try:
    __version__ = version("aioloxone")
except PackageNotFoundError:  # pragma: no cover - running from a bare source checkout
    __version__ = "0.0.0+unknown"
