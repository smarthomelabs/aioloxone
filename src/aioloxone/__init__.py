"""aioloxone: async, typed client library for the Loxone Miniserver.

Pre-alpha. The session contract (work package A.2, contract v1) defines the
public surface: the shapes below, the error hierarchy in :mod:`aioloxone.errors`,
the one redaction rule set in :mod:`aioloxone.redaction`, and the prose rules
in ``docs/contract.md``. Implementations arrive with the transport work
packages (A.6/A.7); until then no class here can talk to a Miniserver.
Version 0.0.1 on PyPI remains a name-reserving placeholder.

The library speaks HTTP and the websocket exclusively through an
`aiohttp.ClientSession` owned by the caller and never imports Home Assistant.

This package root re-exports the names the committed interface snapshot
lists (``docs/provenance/interface/aioloxone/__init__.pyi``) plus the three
public names the accepted CG rulings add to the contract and error surfaces —
``Target`` (CG-G10-13), ``StructureStore`` (CG-G10-3) and
``LoxoneArgumentError`` (CG-G10-8) — because the root re-exports every public
name of those two modules. Nothing else is added here: the redaction rule set
is reached through the module CG-3 names, ``aioloxone.redaction``.
"""

from importlib.metadata import PackageNotFoundError, version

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
    Structure,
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

__all__ = [
    "CONTRACT_VERSION",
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
    "to_jsonable",
]

try:
    __version__ = version("aioloxone")
except PackageNotFoundError:  # pragma: no cover - running from a bare source checkout
    __version__ = "0.0.0+unknown"
