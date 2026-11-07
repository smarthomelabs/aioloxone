"""The LL dialect parser: vectors, the §6.9 auth set, and the hostile-text sweep.

Every case of ``docs/spec/vectors/ll.json`` is loaded from the file and run
against :func:`aioloxone.protocol.ll.parse_ll` (§10.3). ``hypothesis`` then throws
arbitrary text and arbitrary JSON documents at the parser to prove the two
promises of §6.7 and §10.2: a decidable shape never raises, and an undecidable
one raises the single protocol error type with reason ``ll-unparsable`` — never
``ValueError``, never ``KeyError``, never a bare ``Exception``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.errors import LoxoneProtocolError
from aioloxone.protocol import ll as ll_module
from aioloxone.protocol.const import LL_AUTH_COMMAND_WORDS
from aioloxone.protocol.ll import (
    AUTH_COMMANDS,
    BareJson,
    Dialect,
    HtmlError,
    LLResponse,
    ParsedReply,
    command_word_of_control,
    is_auth_response,
    ll_value_shape,
    parse_ll,
    recognise_html_error,
)

VECTORS = Path(__file__).resolve().parents[2] / "docs" / "spec" / "vectors" / "ll.json"

#: The seven names of §6.5a — "this list is the one vocabulary".
DIALECT_NAMES = {
    "upper_code_string",
    "upper_code_object",
    "lower_code_string",
    "lower_code_object",
    "bare_json",
    "bare_json_string",
    "html_error",
}


def _cases() -> list[dict[str, Any]]:
    """Every case of the LL vector file."""
    document: dict[str, Any] = json.loads(VECTORS.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = document["cases"]
    return cases


def _case_ids() -> list[str]:
    """Vector case ids, so a dropped case fails by name."""
    return [str(case["id"]) for case in _cases()]


def _reply_from_vector(spec: dict[str, Any]) -> LLResponse:
    """Build the constructed reply an ``is_auth_response`` case describes (§6.9)."""
    value: Any = spec["value"]
    dialect = Dialect.LOWER_CODE_OBJECT if isinstance(value, Mapping) else Dialect.LOWER_CODE_STRING
    return LLResponse(control=spec["control"], code=int(spec["code"]), value=value, dialect=dialect)


@pytest.mark.parametrize("case_id", _case_ids())
def test_ll_vector(case_id: str) -> None:
    """One vector case, run exactly as the file states it (§6.1-§6.7, §6.9)."""
    case = next(entry for entry in _cases() if entry["id"] == case_id)
    given: dict[str, Any] = case["given"]
    expect: dict[str, Any] = case["expect"]
    if "is_auth_response" in given:
        assert is_auth_response(_reply_from_vector(given["is_auth_response"])) is expect["is_auth"]
        return
    text = given["text"]
    if "error" in expect:
        with pytest.raises(LoxoneProtocolError) as caught:
            parse_ll(text)
        assert caught.value.reason == expect["error"]
        return
    reply = parse_ll(text)
    assert ll_value_shape(reply) == expect["dialect"]
    if expect["dialect"] in {"upper_code_string", "upper_code_object", "lower_code_string", "lower_code_object"}:
        assert isinstance(reply, LLResponse)
        assert (reply.control, reply.code, dict_of(reply.value)) == (
            expect["control"],
            expect["code"],
            dict_of(expect["value"]),
        )
        assert reply.dialect.value == expect["dialect"]
    elif expect["dialect"] == "html_error":
        assert isinstance(reply, HtmlError)
        assert reply.code == expect["code"]
    elif expect["dialect"] == "bare_json_string":
        assert isinstance(reply, BareJson)
        assert reply.data == expect["data"]
    else:
        assert isinstance(reply, BareJson)
        assert reply.data == expect["value"]


def dict_of(value: Any) -> Any:
    """Normalise a vector value so a mapping compares equal to a parsed one."""
    return dict(value) if isinstance(value, Mapping) else value


def test_vector_file_runs_the_whole_seven_name_vocabulary() -> None:
    """§6.5a: the file's dialects are exactly the seven names, none re-typed here."""
    named = {name for case in _cases() if (name := case["expect"].get("dialect")) is not None}
    assert named == DIALECT_NAMES
    assert {member.value for member in Dialect} == DIALECT_NAMES


def test_auth_commands_are_the_one_shared_constant() -> None:
    """§10.5, §6.9: not a copy — the parser and the auth machine bind one object."""
    assert AUTH_COMMANDS is LL_AUTH_COMMAND_WORDS
    assert AUTH_COMMANDS is ll_module.AUTH_COMMANDS


def test_auth_command_word_set_is_the_documented_eleven() -> None:
    """§6.9: the blocklist words, stated once in ``const.py`` and shared by name."""
    assert (
        frozenset(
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
        == AUTH_COMMANDS
    )


@pytest.mark.parametrize(
    ("control", "word"),
    [
        ("dev/sps/io/11223344/on", "io"),
        ("jdev/sps/imp/11223344/on", "imp"),
        ("JDEV/SYS/getkey2/user", "getkey2"),
        ("authwithtoken/abcdef/some-user", "authwithtoken"),
        ("dev/sys/getjwt", "getjwt"),
    ],
)
def test_command_word_extraction(control: str, word: str) -> None:
    """Auth spec §7.4, and §6.8: the word is case-insensitive, the arguments are not."""
    assert command_word_of_control(control) == word


def test_command_word_extraction_removes_the_salt_envelopes() -> None:
    """Auth spec §7.4 step 1: ``salt/<hex>/`` then a following ``nextSalt/<prev>/<next>/`` come off."""
    assert command_word_of_control("salt/1a2b/dev/sys/getjwt") == "getjwt"
    assert command_word_of_control("salt/1a2b/nextSalt/1a2b/3c4d/dev/sps/io/u/on") == "io"
    assert command_word_of_control("nextSalt/1a2b/3c4d/authwithtoken/hash/user") == "authwithtoken"


@pytest.mark.parametrize("control", ["", "/", "salt/1a2b", "nextSalt/1a2b/3c4d"])
def test_unroutable_control_raises_the_protocol_reason(control: str) -> None:
    """Auth spec §7.4 step 5: a control that addresses nothing raises ``unroutable-control``."""
    with pytest.raises(LoxoneProtocolError) as caught:
        command_word_of_control(control)
    assert caught.value.reason == "unroutable-control"


def test_bare_json_reply_never_claims_a_control() -> None:
    """§6.7: an envelope-less reply carries no control word, so it is not routed by word."""
    reply = parse_ll('{"controls":{}}')
    assert isinstance(reply, BareJson)
    assert reply.control == ""
    assert is_auth_response(reply) is False


def test_token_reply_is_the_bare_string_shape_and_is_auth_traffic() -> None:
    """§6.4: the named helper classifies the bare-string token shape instead of raising."""
    reply = BareJson.token_reply("eyJhbGciOiJub25lIn0.PLACEHOLDER.TOKEN")
    assert ll_value_shape(reply) == "bare_json_string"
    assert is_auth_response(reply) is True
    assert "PLACEHOLDER" not in repr(reply)  # §6.4's secrecy note: the carrier must not print itself


def test_html_error_page_never_counts_as_auth_traffic() -> None:
    """An unknown route answers HTML; it carries no control word (§6.5, §6.7)."""
    page = recognise_html_error("<html><body><errorCode>404</errorCode></body></html>")
    assert isinstance(page, HtmlError)
    assert page.code == 404
    assert is_auth_response(page) is False


def test_an_html_page_naming_an_auth_command_is_still_not_auth_traffic() -> None:
    """§6.9's "never" for the HTML arm is about the **shape**, not about its text.

    An error page can quote the route that failed, and a 404 page for
    ``getjwt`` is still an unknown *route* (§6.5), which is a command's failure
    and not connection traffic. The rule reads the shape, so nothing here
    pattern-matches the page body.
    """
    page = HtmlError(code=404, text="<html><body>unknown route dev/svp/json/getjwt</body></html>")
    assert is_auth_response(page) is False


def test_a_reply_shape_with_no_rule_is_refused_not_answered() -> None:
    """§6.9's rule has one arm per decidable shape; a fourth object is a bug and says so.

    The answer is never a quiet ``False``: a reply this layer cannot describe
    must not be sorted into "safe to deliver to subscribers" or "auth traffic"
    by a default branch (§6.7's decidability rule, read as a duty on this
    function too).
    """

    class _ShapeNoOneKnows:
        """A reply object :func:`parse_ll` must never build."""

    stranger = cast("ParsedReply", _ShapeNoOneKnows())
    with pytest.raises(RuntimeError) as caught:
        is_auth_response(stranger)
    assert str(caught.value) == "is_auth_response has no §6.9 rule for reply shape _ShapeNoOneKnows"


def test_html_recognition_needs_a_document() -> None:
    """§6.7: prose that merely mentions a tag is unparsable, not an error page."""
    assert recognise_html_error("see <errorcode> for details") is None
    page = recognise_html_error("<html><body>no element here</body></html>")
    assert isinstance(page, HtmlError)
    assert page.code == 0


def test_an_fenc_echo_names_no_inner_command_and_is_not_auth_by_word() -> None:
    """§6.4, §7.4a, LC-F.7-2: the documented ``authwithtoken`` echo is the outer ``fenc`` route.

    The reply is an ``LL`` object envelope, which is the *shape* the auth machine
    consumes; but the extracted word is ``fenc``, and ``fenc`` identifies nothing,
    so it is not on §6.9's word set. Auth spec §7.5 puts that classification on
    the **outstanding request** — the transport knows what it sent under the
    ``fenc`` key — so this layer reports ``False`` and never guesses (open
    observation **LC-F.7-2**).
    """
    reply = parse_ll('{"LL":{"control":"dev/sys/fenc/X","value":{"tokenRights":4},"Code":"200"}}')
    assert isinstance(reply, LLResponse)
    assert ll_value_shape(reply) == "upper_code_object"
    assert command_word_of_control(reply.control) == "fenc"
    assert is_auth_response(reply) is False


def test_the_inner_echo_of_the_same_command_is_auth_traffic() -> None:
    """§7.4 step 4: the un-prefixed ``authwithtoken`` echo carries the word itself."""
    reply = parse_ll('{"LL":{"control":"authwithtoken/abcdef/user","value":{"tokenRights":4},"Code":"200"}}')
    assert isinstance(reply, LLResponse)
    assert is_auth_response(reply) is True


def test_response_dialect_must_describe_its_value() -> None:
    """§6.5a: a dialect is one cell of spelling x value type — a mismatch is a construction bug."""
    with pytest.raises(ValueError, match="dialect"):
        LLResponse(control="dev/x/y", code=200, value="text", dialect=Dialect.UPPER_CODE_OBJECT)


def test_envelope_without_value_slot_is_empty_text() -> None:
    """A code-only envelope is decidable (§6.7) and carries no text (§6.1)."""
    reply = parse_ll('{"LL":{"control":"dev/sys/x","Code":"200"}}')
    assert isinstance(reply, LLResponse)
    assert reply.value == ""
    assert reply.code == 200


@pytest.mark.parametrize(
    "bad",
    [
        '{"LL":{"control":"c","value":[1],"Code":"200"}}',
        '{"LL":{"value":1}}',
        '{"LL":{"control":"c","value":"x","Code":"OK"}}',
        '{"LL":{"control":"c","value":"x","Code":true}}',
        '{"LL":{"control":"c","value":"x","code":null}}',
    ],
)
def test_shapes_with_no_cell_are_unparsable(bad: str) -> None:
    """§6.7 + §6.1: no cell for a value that is neither text nor an object, nor for a code that is no number."""
    with pytest.raises(LoxoneProtocolError) as caught:
        parse_ll(bad)
    assert caught.value.reason == "ll-unparsable"


@pytest.mark.parametrize("code", ["200", " 401 ", 200, 0])
def test_code_accepts_text_and_integer_spellings(code: object) -> None:
    """§6.1: the code arrives quoted in most captures and is accepted unquoted too."""
    reply = parse_ll(json.dumps({"LL": {"control": "dev/sps/x", "value": "OK", "Code": code}}))
    assert isinstance(reply, LLResponse)
    assert reply.code == int(str(code))


#: Any JSON document, built the way ``hypothesis`` recommends for JSON.
_JSON = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False) | st.text(max_size=12),
    lambda children: st.lists(children, max_size=3) | st.dictionaries(st.text(max_size=6), children, max_size=3),
    max_leaves=8,
)


def _parse_outcome(text: str) -> ParsedReply | LoxoneProtocolError:
    """Return what :func:`parse_ll` answered: the reply, or the error it raised."""
    try:
        return parse_ll(text)
    except LoxoneProtocolError as exc:
        return exc


@given(document=_JSON)
def test_any_json_document_is_decidable_or_raises_only_the_protocol_reason(document: Any) -> None:
    """§6.3 + §10.2 with ``hypothesis``: JSON never produces a foreign exception type."""
    outcome = _parse_outcome(json.dumps(document))
    if isinstance(outcome, LoxoneProtocolError):
        assert outcome.reason == "ll-unparsable"
        return
    assert ll_value_shape(outcome) in DIALECT_NAMES


@given(text=st.text(max_size=200))
def test_arbitrary_text_never_raises_anything_else(text: str) -> None:
    """§10.2's hostile-bytes promise for the text path, over arbitrary unicode."""
    outcome = _parse_outcome(text)
    if isinstance(outcome, LoxoneProtocolError):
        assert outcome.reason == "ll-unparsable"
        return
    assert ll_value_shape(outcome) in DIALECT_NAMES
    assert is_auth_response(outcome) in (True, False)


@given(
    word=st.text(alphabet=st.characters(blacklist_characters="/"), max_size=8).filter(bool),
    code=st.integers(min_value=0, max_value=1000),
)
def test_envelope_of_either_spelling_parses_and_is_classified(word: str, code: int) -> None:
    """§6.1/§6.2 with ``hypothesis``: both spellings, string or object value, all classify."""
    control = f"dev/sps/{word}/arg"
    for spelling, value, dialect in (("Code", "OK", "upper_code_string"), ("code", {"k": 1}, "lower_code_object")):
        text = json.dumps({"LL": {"control": control, "value": value, spelling: code}})
        reply = parse_ll(text)
        assert isinstance(reply, LLResponse)
        assert reply.code == code
        assert reply.dialect.value == dialect
        assert is_auth_response(reply) is (word.lower() in AUTH_COMMANDS)


#: Every raise site of this module: the call, its machine reason, and the exact
#: opening of the human-readable message. ``reason`` is what a consumer branches
#: on; the message is what lands in a log line, so both are pinned here (§10.2 —
#: an error with a lost message or a lost reason is a defect, and a test that
#: reads only ``reason`` would not notice either).
RAISES: list[tuple[Any, str, str]] = [
    (
        lambda: parse_ll("plain words"),
        "ll-unparsable",
        "text message is neither an LL envelope, nor bare JSON, nor an HTML error page",
    ),
    (
        lambda: parse_ll('{"LL":{"value":1}}'),
        "ll-unparsable",
        "LL envelope carries neither a usable control nor a code",
    ),
    (
        lambda: parse_ll('{"LL":{"control":"c","value":"x","Code":"nope"}}'),
        "ll-unparsable",
        "LL envelope carries a code that is not a number",
    ),
    (
        lambda: parse_ll('{"LL":{"control":"c","value":[1],"Code":"200"}}'),
        "ll-unparsable",
        "LL envelope carries a value that is neither text nor an object",
    ),
    (
        lambda: command_word_of_control(""),
        "unroutable-control",
        "reply control carries no command word to route on",
    ),
]


@pytest.mark.parametrize(("call", "reason", "message_prefix"), RAISES, ids=lambda v: str(v)[:40])
def test_every_raise_carries_a_reason_and_a_readable_message(call: Any, reason: str, message_prefix: str) -> None:
    """§10.2: the protocol error type, its machine reason, and a message a human can act on."""
    with pytest.raises(LoxoneProtocolError) as caught:
        call()
    assert caught.value.reason == reason
    assert str(caught.value).startswith(message_prefix)


def test_a_control_reply_without_a_code_carries_code_zero() -> None:
    """§6.3: a reply control with a value and no usable Code is still the LL data.

    The code field is what the transport branches on, so "absent" has to have one
    agreed reading; this implementation reports 0 and the transport decides.
    """
    reply = parse_ll('{"LL":{"control":"j","value":"on"}}')
    assert isinstance(reply, LLResponse)
    assert (reply.control, reply.value, reply.code) == ("j", "on", 0)


@pytest.mark.parametrize("text", ['{"LL":{"control":"","value":"on"}}', '{"LL":{"value":"on"}}'])
def test_an_envelope_with_no_usable_control_is_unparsable(text: str) -> None:
    """§6.3 + §10.2: no control and no code means nothing to route to, so it is not a reply."""
    with pytest.raises(LoxoneProtocolError) as caught:
        parse_ll(text)
    assert caught.value.reason == "ll-unparsable"


def test_a_nextsalt_envelope_is_stripped_before_the_word_is_taken() -> None:
    """§7.4 step 1: ``salt/<hex>/nextsalt/<prev>/<next>/`` wraps the real command.

    The envelope is optional and never routing material, so the word has to come
    out the same with or without it — otherwise the auth machine would wait for a
    command word that the reply does not carry.
    """
    plain = "dev/sys/getkey2"
    wrapped = f"salt/aabb/nextsalt/ccdd/eeff/{plain}"
    assert command_word_of_control(plain) == "getkey2"
    assert command_word_of_control(wrapped) == "getkey2"
    reply = parse_ll(f'{{"LL":{{"control":"{wrapped}","value":"1","Code":"200"}}}}')
    assert is_auth_response(reply) is True


def test_an_html_page_keeps_its_text() -> None:
    """§6.5: the page is the evidence of an unknown route — the carrier keeps it whole."""
    page_text = "<html><body><errorCode>404</errorCode></body></html>"
    page = recognise_html_error(page_text)
    assert isinstance(page, HtmlError)
    assert page.text == page_text


def test_a_non_string_control_still_yields_an_empty_control_field() -> None:
    """§6.3: ``control`` is a string field; a reply that carries another type routes nowhere.

    The envelope can hold a code and a non-string control at once, which is
    reply data with nothing to route to: the field is reported empty rather than
    as the foreign object, so a caller cannot log or compare a value it cannot
    send back.
    """
    reply = parse_ll('{"LL":{"control":5,"value":"1","Code":"200"}}')
    assert isinstance(reply, LLResponse)
    assert reply.control == ""
    assert reply.code == 200
