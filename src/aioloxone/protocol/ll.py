"""The LL reply dialects: one parse function over a text message (§6).

``docs/spec/protocol.md`` §6 lists every shape a text message can carry and
§6.5a names the seven dialects — the cell of **key spelling (``Code`` | ``code``) x value type
(string | object)**, plus the three envelope-less shapes.
§6.5b (owner ruling 2026-11-07) settles the value side of that matrix for every
reply whose value is neither a string nor an object: it is valid reply data,
carried through unchanged, and it names the **non-object** cell of its key
spelling, so the vocabulary stays the seven names.
§6.7 rules that anything matching none of them raises the single protocol error
type with reason ``ll-unparsable``, and §10.5 requires the key-spelling decision
to live in this one function.

Sans-I/O like the rest of the layer (§1.4, ``AGENTS.md`` rule 4): the parser
never touches a transport, never logs (§10.1), and — because §6.2 says to branch
on the payload keys and never on the transport — it cannot know or care which
socket a reply arrived on.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final, cast

from aioloxone.errors import ErrorReason, LoxoneProtocolError
from aioloxone.protocol.const import LL_AUTH_COMMAND_WORDS

__all__ = [
    "AUTH_COMMANDS",
    "BareJson",
    "CommandRoute",
    "Dialect",
    "HtmlError",
    "LLResponse",
    "ParsedReply",
    "ReplyValue",
    "command_route",
    "command_word_of_control",
    "is_auth_response",
    "ll_value_shape",
    "parse_ll",
    "recognise_html_error",
]

#: The reply words that belong to the connection itself: consumed internally,
#: never delivered to state callbacks (§6.9, ``auth.md`` §7.5, contract v1
#: ordering guarantee 5). This is §10.5's single constant — the same frozenset
#: object as :data:`aioloxone.protocol.const.LL_AUTH_COMMAND_WORDS`, so the
#: parser and the auth state machine cannot drift apart.
AUTH_COMMANDS: Final[frozenset[str]] = LL_AUTH_COMMAND_WORDS

#: The key spellings of §6.5a's matrix.
_CODE_KEYS: Final = ("Code", "code")

#: An HTML error page carries its number in this element, case-insensitively
#: (§6.5).
_ERROR_CODE = re.compile(r"<errorcode>\s*(\d+)\s*</errorcode>", re.IGNORECASE)

#: A ``dev/<area>/<word>/...`` echo needs this many segments for segment 3 to
#: exist (auth spec §7.4 step 3).
_DEV_PATH_MIN_SEGMENTS: Final[int] = 3

#: The index of the routing word inside a ``dev/`` path: segment 3 (§7.4 step 3).
_WORD_SEGMENT_INDEX: Final[int] = 2

#: The first segments that mark a ``dev/<area>/<word>/…`` route (§7.4 step 3):
#: the documented ``dev`` echo and the tolerated ``jdev`` spelling, whose
#: leading ``j`` step 2 strips before the rule applies [D v16 p. 13, P].
_DEV_ROUTE_WORDS: Final[frozenset[str]] = frozenset({"dev", "jdev"})

#: Tags that make a body an HTML document rather than an unparsable string: the
#: unknown-route answers of §6.5 are whole pages, and the recognition must not
#: mistake prose that merely contains a tag for one [P].
_HTML_DOCUMENT = re.compile(r"<\s*(?:!doctype\s+html|html|head|body|errorcode)\b", re.IGNORECASE)


class Dialect(StrEnum):
    """The seven dialect names of §6.5a — the one vocabulary of this layer.

    The same seven strings are the ``dialect`` key of
    ``docs/spec/vectors/ll.json``, the ``value_shape`` key of
    ``docs/spec/vectors/auth-machine.json`` and the wording of **LC-F.6-1**; the
    three members the shipped interface lacked
    (``UPPER_CODE_OBJECT``, ``LOWER_CODE_STRING``, ``BARE_JSON_STRING``) are
    additive under §10.6 and the four existing members kept their wire text.
    """

    UPPER_CODE_STRING = "upper_code_string"
    UPPER_CODE_OBJECT = "upper_code_object"
    LOWER_CODE_STRING = "lower_code_string"
    LOWER_CODE_OBJECT = "lower_code_object"
    BARE_JSON = "bare_json"
    BARE_JSON_STRING = "bare_json_string"
    HTML_ERROR = "html_error"


#: The value an ``LL`` envelope can carry.
#
#: §6.1 records a string and §6.2 an object; §6.5b (owner ruling 2026-11-07)
#: adds every other JSON value — a number, a boolean, an array, ``null`` — as
#: valid reply data carried through unchanged. The members below mirror that
#: vocabulary one-for-one rather than the minimal type lattice (``int`` and
#: ``bool`` are subtypes of ``float`` in a type checker): a reader comparing this
#: line with §6.5b should see the same six kinds of value, and a consumer that
#: wants text or an object still has to narrow before it uses one.
type ReplyValue = str | Mapping[str, Any] | int | float | bool | list[Any] | None


@dataclass(frozen=True, slots=True, kw_only=True)
class LLResponse:
    """An ``LL`` envelope: the route echo, the code, the value and the dialect (§6.1, §6.2, §6.5b).

    ``control`` is the path echo of §6.8 exactly as it arrived — this layer does
    not rewrite the ``dev``/``jdev`` spelling, it only refuses to depend on it.

    ``value`` is :data:`ReplyValue`: the reply's value exactly as it decoded,
    never coerced and never dropped (§6.5b). A consumer that needs text or an
    object narrows first — ``isinstance(reply.value, str)``, ``… , Mapping`` —
    because firmware is allowed to answer either of them with a number, a
    boolean, an array or ``null``.

    ``control`` and ``value`` are left out of the ``repr`` (auth spec §9.1): a
    ``getjwt`` or ``getkey2`` reply carries its token, key and salt in the value,
    and the echo of a token or secured command carries the hash and the user.
    """

    control: str = field(repr=False)
    code: int
    value: ReplyValue = field(repr=False)
    dialect: Dialect

    def __post_init__(self) -> None:
        """Keep the dialect honest about the value it describes (§6.5a).

        The dialect is exactly one cell of *key spelling x value type*, so a
        ``…_object`` dialect carrying a non-object value (or the reverse) is a
        construction bug, not wire behaviour: it is reported as an argument
        error, keeping §10.2's protocol error type for unparsable *text*.
        §6.5b widened what the non-object half of the cell may hold — text,
        a number, a boolean, an array and ``null`` are all string-cell values —
        so the test here stays exactly one question: is the value an object.
        """
        object_valued = self.dialect is Dialect.UPPER_CODE_OBJECT or self.dialect is Dialect.LOWER_CODE_OBJECT
        if object_valued != isinstance(self.value, Mapping):
            message = f"dialect {self.dialect.value!r} does not match the type of value"
            raise ValueError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class BareJson:
    """A reply with no ``LL`` envelope: a JSON document, or a single JSON string (§6.3, §6.4).

    ``data`` is hidden from ``repr`` because the bare-string shape is a token
    when it is a token at all (§6.4's secrecy note; ``auth.md`` §9.1): printing
    the reply must never print the credential. ``control`` is empty and excluded
    from comparison — §6.7 states that an envelope-less reply carries no control
    word, and the ``control`` slot exists only so the transport can record which
    outstanding command the reply resolved without claiming the reply named it.
    """

    data: Any = field(repr=False)
    is_auth_token: bool = False
    control: str = field(default="", compare=False, repr=False)

    @classmethod
    def token_reply(cls, token: str) -> BareJson:
        """Build the bare-JSON-string shape that carries a token (§6.4).

        The shape is the **[I]** variant **LC-F.6-1** exists to observe: the
        documented and [X]-observed success of ``authwithtoken`` is an ``LL``
        envelope with an object value. :func:`ll_value_shape` names this shape
        rather than raising on it; the auth machine consumes it but never
        requires it.
        """
        return cls(data=token, is_auth_token=True)

    @property
    def dialect(self) -> Dialect:
        """Name the shape: ``bare_json_string`` for a lone string, else ``bare_json`` (§6.5a)."""
        if isinstance(self.data, str):
            return Dialect.BARE_JSON_STRING
        return Dialect.BARE_JSON


@dataclass(frozen=True, slots=True, kw_only=True)
class HtmlError:
    """An HTML error page: an unknown **route** (§6.5).

    ``code`` is the number in the ``<errorcode>`` element, or ``0`` when the
    page carries none. This is not ``LL Code 404``: an HTML page means the
    *route* was unknown, an ``LL`` 404 means the route was known and the command
    was not [O]. ``text`` is the device's own page and is left out of the
    ``repr``, like every other reply body (auth spec §9.1).
    """

    code: int
    text: str = field(repr=False)

    @property
    def dialect(self) -> Dialect:
        """Name the shape (§6.5a)."""
        return Dialect.HTML_ERROR


#: What :func:`parse_ll` can return for any decidable text message (§6).
type ParsedReply = LLResponse | BareJson | HtmlError


def parse_ll(text: str) -> ParsedReply:
    """Parse one text message into a typed reply, accepting every §6 shape.

    Branching is on the payload's keys, never on the transport (§6.2). Raw
    control characters inside JSON string values are tolerated: the parser runs
    in non-strict mode so a reply of that externally reported class decodes
    instead of being rejected (§6.6 [P]).

    Raises:
        LoxoneProtocolError: reason ``ll-unparsable`` when the text matches none
            of §6.1-§6.5's shapes, or when an ``LL`` envelope carries neither a
            usable ``control`` nor a code (§6.7). The ``value`` slot is never a
            reason to refuse a reply: §6.5b makes any JSON value legal reply data.
    """
    document, decoded = _load_json(text)
    if decoded:
        envelope = document.get("LL") if isinstance(document, dict) else None
        if isinstance(envelope, Mapping):
            return _parse_envelope(envelope)
        return _bare(document)
    page = recognise_html_error(text)
    if page is not None:
        return page
    message = "text message is neither an LL envelope, nor bare JSON, nor an HTML error page"
    raise LoxoneProtocolError(message, reason=ErrorReason.LL_UNPARSABLE)


def ll_value_shape(reply: ParsedReply) -> str:
    """Name the shape of an already parsed reply — the classifier **LC-F.6-1** reads (§6.4, §10.6).

    A function over :func:`parse_ll`'s *result*, never a second text parser: the
    text was decided the moment it parsed, so this classifies and cannot raise.
    The returned vocabulary is §6.5a's seven names, which is also the
    ``value_shape`` vocabulary of ``docs/spec/vectors/auth-machine.json``; the
    prose of §10.6 sketches two of them in hyphenated form (``ll-object``,
    ``bare-json-string``), and the vector note settles the underscored names as
    the ones to use.
    """
    return reply.dialect.value


def recognise_html_error(text: str) -> HtmlError | None:
    """Recognise an HTML error page and report its error code (§6.5).

    The ``<errorcode>`` element is matched case-insensitively and its number is
    reported, or ``0`` when the page carries none [O]. Recognition needs a
    document, not a stray tag: prose that merely mentions a tag stays unparsable
    (§6.7) rather than becoming an error page [P].
    """
    stripped = text.strip()
    if not stripped.startswith("<") or _HTML_DOCUMENT.search(stripped) is None:
        return None
    match = _ERROR_CODE.search(stripped)
    return HtmlError(code=int(match[1]) if match else 0, text=text)


@dataclass(frozen=True, slots=True, kw_only=True)
class CommandRoute:
    """One positional reading of a ``control`` echo: the §7.4 word, its slot, every segment.

    Attributes:
        word: The lower-cased routing word, or ``None`` when the echo carries
            no route at all — empty, separators or envelopes only (§7.4 step 5).
        word_index: The position :attr:`word` holds in :attr:`segments`, so an
            argument slot is ``word_index + n`` and is never recomputed.
        segments: Every segment of the echo in its wire position, empty slots
            included: §7.4a addresses a command argument by slot ("uuid =
            segment 4"), so an empty slot must not promote the segment behind it.
            Left out of the ``repr``: a secured command's argument is a secret
            (§7.4a, §9.1), and a route reaches log lines and test output.
    """

    word: str | None
    word_index: int
    segments: tuple[str, ...] = field(repr=False)


def command_route(control: str) -> CommandRoute:
    """Return the one positional reading of a ``control`` echo (auth spec §7.4).

    The single segment reading of the layer: :func:`command_word_of_control`
    and :func:`is_auth_response` take the §7.4 word out of it, and the
    transport's §7.4a correlation key (``commands.correlation_key``) takes the
    word, its slot and the argument slots — all from this one call, never a
    second parse (§10.5).

    §7.4 steps 1 to 4, in order. Steps 1 and 2 locate the route through a
    view in which empty segments carry no content (a separator is not routing
    material, so neither a leading separator nor an empty slot guides the
    search) and the envelopes are off: a leading ``salt/<hex>/``; a following
    ``nextsalt`` **with its two hex segments** because the envelope wraps the
    real command [D v16 p. 9 "Update the {salt}", p. 26 step 4]; and the
    leading ``j`` of a ``jdev`` echo, since the documented echo carries
    ``dev`` where the client sent ``jdev`` [D v16 p. 13] while routing never
    depends on which spelling arrives (§6.8) — and that normalization applies
    before the length rule, so a route shorter than three nonempty segments
    whose first segment is ``jdev`` reports the word ``dev`` as well (the
    wire segments keep their spelling; the search view does not). Step 3 or
    4 then picks the word:
    segment 3 of a ``dev/<area>/…`` route, segment 1 of an un-prefixed
    command, always lower-cased because words and routes are case-insensitive
    while path arguments are not [O]. Collapsing empty segments guides the
    *search* for the word only: :attr:`CommandRoute.segments` keeps the wire
    positions, because §7.4a addresses arguments by slot and an empty argument
    slot never promotes the argument behind it.
    """
    segments = tuple(control.split("/"))
    view = [(index, segment) for index, segment in enumerate(segments) if segment]
    while view and view[0][1].lower() == "salt":
        view = view[2:]
    if view and view[0][1].lower() == "nextsalt":
        view = view[3:]
    if not view:
        return CommandRoute(word=None, word_index=0, segments=segments)
    if view[0][1].lower() == "jdev":
        # §7.4 step 2, applied before the length rule: the documented echo
        # carries ``dev`` where the client sent ``jdev`` [D v16 p. 13], so a
        # short route (no segment 3 to pick instead) reports the word ``dev``
        # too. The search view only: :attr:`CommandRoute.segments` keeps the
        # wire spelling, and the word's slot stays the ``jdev`` segment's.
        view[0] = (view[0][0], "dev")
    if len(view) >= _DEV_PATH_MIN_SEGMENTS and view[0][1].lower() in _DEV_ROUTE_WORDS:
        word_index, word_segment = view[_WORD_SEGMENT_INDEX]
    else:
        word_index, word_segment = view[0]
    return CommandRoute(word=word_segment.lower(), word_index=word_index, segments=segments)


def _command_word(control: str) -> str | None:
    """Extract auth spec §7.4's word as a value rather than raising.

    Shared by :func:`command_word_of_control` (which raises ``unroutable-control``
    when nothing is usable) and :func:`is_auth_response` (which reports ``False``
    instead), so §10.5's "one extractor" holds for both callers: both read
    :func:`command_route`'s word and never locate a route themselves.
    """
    return command_route(control).word


def command_word_of_control(control: str) -> str:
    """Extract the routing command word from a ``control`` echo (auth spec §7.4, §6.8).

    The single extraction point: the transport's correlation key reads the
    same :func:`command_route` result rather than parsing a second time
    (§10.5). Steps 1 and 2 (envelopes off, the ``jdev`` tolerance) and steps 3
    and 4 (segment 3 of a ``dev/<area>/…`` path, segment 1 of an un-prefixed
    command, always lower-cased because words and routes are case-insensitive
    while path *arguments* are not [O]) are :func:`command_route`'s.

    Raises:
        LoxoneProtocolError: reason ``unroutable-control`` when the echo carries
            no route at all (empty, or envelopes only) — the reply addresses
            nothing and the transport handles it as its unsolicited-reply
            diagnostic (auth spec §7.4 step 5).
    """
    word = _command_word(control)
    if word is None:
        message = "reply control carries no command word to route on"
        raise LoxoneProtocolError(message, reason=ErrorReason.UNROUTABLE_CONTROL)
    return word


def is_auth_response(reply: ParsedReply) -> bool:
    """Say whether a parsed reply is connection traffic that must never reach subscribers (§6.9).

    One arm per decidable shape, which is how §6.9 and §6.7 read: the test is
    not "what class is this", it is "what does this shape carry".

    * an ``LL`` envelope is auth traffic when its **extracted** command word is
      on :data:`AUTH_COMMANDS` — the set §6.9 names once, shared with the auth
      state machine (§10.5). Extraction, not substring: the word is what
      §7.4's steps produce, so a ``getkey2`` reply is auth traffic under either
      key spelling, with or without the leading ``j``, inside or outside a salt
      envelope (§6.8);
    * an envelope-less JSON body is auth traffic **only** when it is flagged a
      token reply (§6.4). §6.7 states that such a reply carries no control word,
      so there is nothing here to test: the request side knows what it sent
      (auth spec §7.4a serialises those commands) and flags the reply;
    * an HTML error page is never auth traffic — §6.5 makes it an unknown
      *route*, a command's failure, not the connection's.

    Anything else is a shape :func:`parse_ll` must never produce, and is refused
    by name rather than answered by a default branch.
    """
    match reply:
        case LLResponse(control=control):
            word = _command_word(control)
            return word is not None and word in AUTH_COMMANDS
        case BareJson(is_auth_token=flagged):
            return flagged
        case HtmlError():
            return False
    # The three arms above are the three decidable shapes of §6, so reaching here
    # means this layer built something it cannot describe: a code bug, named — not
    # a guess, and not a wire failure either (§10.2 reserves the protocol error
    # type for what came off the socket). Same stance as the unmapped carrier of
    # :func:`aioloxone.protocol.messages.to_contract_events`.
    message = f"is_auth_response has no §6.9 rule for reply shape {type(reply).__name__}"
    raise RuntimeError(message)


def _load_json(text: str) -> tuple[Any, bool]:
    """Parse ``text`` as JSON, returning the document and whether that worked.

    Non-strict mode lets control characters inside strings through (§6.6). A
    document of ``null`` is not a reply: JSON's ``null`` decodes to nothing at
    all, so it is reported as unparsable by the caller's own shape tests.
    """
    try:
        return json.loads(text, strict=False), True
    except (ValueError, RecursionError):
        return None, False


def _bare(document: Any) -> BareJson:
    """Wrap an envelope-less JSON document (§6.3) or a lone JSON string (§6.4)."""
    return BareJson(data=document)


def _parse_envelope(envelope: Mapping[str, Any]) -> LLResponse:
    """Parse an ``LL`` envelope into the dialect cell it is (§6.1, §6.2, §6.5a, §6.5b).

    Key spelling picks the half of the cell — ``Code`` or ``code``, branching on
    the payload's keys (§6.2) — and the value picks the other: an object, or
    everything else (§6.5b). ``Code`` arrives as a string in the common dialect
    and is accepted as an integer too (§6.1).
    """
    control = envelope.get("control")
    spelling = _code_spelling(envelope)
    code = _code_value(envelope, spelling)
    if code is None and not (isinstance(control, str) and control):
        message = "LL envelope carries neither a usable control nor a code"
        raise LoxoneProtocolError(message, reason=ErrorReason.LL_UNPARSABLE)
    text_control = control if isinstance(control, str) else ""
    value = _reply_value(envelope)
    return LLResponse(
        control=text_control,
        code=0 if code is None else code,
        value=value,
        dialect=_cell(spelling, value),
    )


def _code_spelling(envelope: Mapping[str, Any]) -> str | None:
    """Return which of ``Code`` / ``code`` the envelope spells its code with."""
    for key in _CODE_KEYS:
        if key in envelope:
            return key
    return None


def _code_value(envelope: Mapping[str, Any], spelling: str | None) -> int | None:
    """Read the code as an integer, accepting the string spelling of §6.1.

    Raises:
        LoxoneProtocolError: reason ``ll-unparsable`` when a present code is not
            an integer or an integer written as text — there is no cell for it
            and §6.7 rules that shape unparsable. A reply with no code field at
            all is *not* an error here: §6.7 makes it decidable when a control
            is present.
    """
    if spelling is None:
        return None
    raw = envelope[spelling]
    if isinstance(raw, bool):
        raw = None
    if isinstance(raw, int):
        return int(raw)
    if isinstance(raw, str):
        try:
            return int(raw.strip())
        except ValueError:
            pass
    message = "LL envelope carries a code that is not a number"
    raise LoxoneProtocolError(message, reason=ErrorReason.LL_UNPARSABLE)


def _reply_value(envelope: Mapping[str, Any]) -> ReplyValue:
    """Carry an envelope's ``value`` slot through unchanged (§6.1, §6.2, §6.5b).

    §6.5b (owner ruling 2026-11-07) rules that a value which is a number, a
    boolean, an array or ``null`` is a **valid** reply once the control and code
    are: the value is carried through unchanged, never coerced to a string and
    never reported as ``ll-unparsable``. So this function does not validate the
    value at all — ``json.loads`` can only produce ``None``, ``bool``, ``int``,
    ``float``, ``str``, ``list`` and ``dict``, which are exactly the members of
    :data:`ReplyValue`, and the cast below states that decoder contract instead of
    re-checking it.

    A reply with **no** ``value`` slot is the other case and keeps its earlier
    reading: §6.1's value is a string, and a reply that carries no value slot
    carries no text, so it is empty text [P]. Absence and an explicit ``null``
    are different facts and stay distinguishable here, exactly as §6.2's ``code``
    slot distinguishes an absent code (decidable, §6.7) from an explicit
    ``null`` code (no cell for it, §6.1).
    """
    if "value" not in envelope:
        return ""
    return cast("ReplyValue", envelope["value"])


def _cell(spelling: str | None, value: ReplyValue) -> Dialect:
    """Name the §6.5a cell of a key spelling and a value type.

    Only the object half is decided by inspection (§6.5a); every other value —
    including the number, boolean, array and ``null`` of §6.5b — is the
    **non-object** cell of its own key spelling, which is what keeps the dialect
    vocabulary at seven names instead of growing a name per JSON type.
    """
    upper = spelling != "code"
    if isinstance(value, Mapping):
        return Dialect.UPPER_CODE_OBJECT if upper else Dialect.LOWER_CODE_OBJECT
    return Dialect.UPPER_CODE_STRING if upper else Dialect.LOWER_CODE_STRING
