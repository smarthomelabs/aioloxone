# Interface stub written by scripts/r3/build-lane-repo.sh (WP-H.2). The
# implementation is absent by design: this repository never held a derived
# body (WP-R R.3, red-team A-1/A-2). Signatures are the committed snapshot
# bytes; module-level constants bind a placeholder sentinel of their type
# (values the snapshot carries are kept verbatim) so package imports
# resolve; every function body raises so a stale cross-lane import fails
# loudly instead of answering None. Imports the snapshot needs only for
# annotations may sit under TYPE_CHECKING to keep the stub import graph
# acyclic (round 2: the snapshot import set is a superset of what the
# real modules execute at runtime, and that superset cycles). ruff: noqa

from __future__ import annotations

ParsedReply: object = None  # stub placeholder: snapshot references it but binds nothing (WP-H.2)

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final

__all__ = ['AUTH_COMMANDS', 'Dialect', 'LLResponse', 'BareJson', 'HtmlError', 'ParsedReply', 'parse_ll', 'is_auth_response']

AUTH_COMMANDS: Final[frozenset[str]] = frozenset()

class Dialect(StrEnum):
    UPPER_CODE_STRING = 'upper_code_string'
    LOWER_CODE_OBJECT = 'lower_code_object'
    BARE_JSON = 'bare_json'
    HTML_ERROR = 'html_error'

@dataclass(frozen=True, slots=True, kw_only=True)
class LLResponse:
    control: str
    code: int
    value: str | Mapping[str, Any]
    dialect: Dialect
    def __post_init__(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class BareJson:
    data: Any = field(repr=False)
    is_auth_token: bool = ...
    control: str = field(default='', compare=False, repr=False)
    @classmethod
    def token_reply(cls, token: str) -> BareJson: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @property
    def dialect(self) -> Dialect: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class HtmlError:
    code: int
    text: str
    @property
    def dialect(self) -> Dialect: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
type ParsedReply = LLResponse | BareJson | HtmlError

def parse_ll(text: str) -> ParsedReply: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def is_auth_response(reply: ParsedReply) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
