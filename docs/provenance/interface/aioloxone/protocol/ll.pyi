from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final

__all__ = ['AUTH_COMMANDS', 'Dialect', 'LLResponse', 'BareJson', 'HtmlError', 'ParsedReply', 'parse_ll', 'is_auth_response']

AUTH_COMMANDS: Final[frozenset[str]]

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
    def __post_init__(self) -> None: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class BareJson:
    data: Any = field(repr=False)
    is_auth_token: bool = ...
    control: str = field(default='', compare=False, repr=False)
    @classmethod
    def token_reply(cls, token: str) -> BareJson: ...
    @property
    def dialect(self) -> Dialect: ...

@dataclass(frozen=True, slots=True, kw_only=True)
class HtmlError:
    code: int
    text: str
    @property
    def dialect(self) -> Dialect: ...
type ParsedReply = LLResponse | BareJson | HtmlError

def parse_ll(text: str) -> ParsedReply: ...
def is_auth_response(reply: ParsedReply) -> bool: ...
