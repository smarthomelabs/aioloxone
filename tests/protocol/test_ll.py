"""LL envelope tests (WP-A.3): the fw 17 dialects, branch on the payload. [O]

All shapes below were observed on firmware 17 (R4 §2.8, skill
``loxone-protocol`` "LL algebra"): they are *not* documented by Loxone.
"""

from __future__ import annotations

import json

import pytest

from aioloxone.errors import LoxoneProtocolError
from aioloxone.protocol.ll import (
    AUTH_COMMANDS,
    BareJson,
    Dialect,
    HtmlError,
    LLResponse,
    is_auth_response,
    parse_ll,
)


# --------------------------------------------------------------------- dialects
def test_upper_code_string_dialect() -> None:
    """[O] most endpoints: ``Code`` (string), ``value`` (string)."""
    reply = parse_ll('{"LL": {"control": "jdev/sps/io/uuid/on", "value": "1.0", "Code": "200"}}')
    assert reply == LLResponse(control="jdev/sps/io/uuid/on", code=200, value="1.0", dialect=Dialect.UPPER_CODE_STRING)


def test_lower_code_object_dialect() -> None:
    """[O] getkey2/getvisusalt: lowercase ``code``, JSON object ``value``."""
    reply = parse_ll('{"LL": {"control": "jdev/sys/getkey2/u", "code": 200, "value": {"key": "k", "salt": "s"}}}')
    assert isinstance(reply, LLResponse)
    assert reply.dialect is Dialect.LOWER_CODE_OBJECT
    assert reply.code == 200
    assert reply.value == {"key": "k", "salt": "s"}


def test_lowercase_spelling_wins_when_both_present() -> None:
    reply = parse_ll('{"LL": {"control": "c", "code": 200, "Code": 500, "value": "x"}}')
    assert isinstance(reply, LLResponse)
    assert (reply.code, reply.dialect) == (200, Dialect.LOWER_CODE_OBJECT)


def test_scalar_value_is_rendered_as_string() -> None:
    """Fork parity (message.py:83): non-object values reach callers as str."""
    reply = parse_ll('{"LL": {"control": "c", "Code": "200", "value": 5}}')
    assert isinstance(reply, LLResponse)
    assert reply.value == "5"


def test_raw_control_characters_are_accepted() -> None:
    """[O] JoDehli/PyLoxone#517: literal newlines/tabs in notification texts."""
    reply = parse_ll('{"LL": {"control": "dev/sps/io/abc/notify", "value": "line 1\nline 2\tend", "Code": "200"}}')
    assert isinstance(reply, LLResponse)
    assert reply.value == "line 1\nline 2\tend"


def test_bare_json_reply() -> None:
    """[O] getReadings: valid JSON with no LL envelope = success."""
    reply = parse_ll('{"10001": {"ActualValue": 2.5}}')
    assert reply == BareJson(data={"10001": {"ActualValue": 2.5}})
    assert reply.dialect is Dialect.BARE_JSON


def test_html_error_404() -> None:
    """[O] HTML <errorcode>404 without LL = unknown *route*."""
    reply = parse_ll("<html><body><errorcode>404</errorcode></body></html>")
    assert reply == HtmlError(code=404, text="<html><body><errorcode>404</errorcode></body></html>")
    assert reply.dialect is Dialect.HTML_ERROR


def test_html_error_without_code_is_zero() -> None:
    reply = parse_ll("<html><body><h1>Booh</h1></body></html>")
    assert isinstance(reply, HtmlError)
    assert reply.code == 0


# --------------------------------------------------------------------- refusals
@pytest.mark.parametrize("text", ["12345678", "null", '"text"', "[1, 2]"])
def test_scalars_and_arrays_are_bare_json(text: str) -> None:
    """Valid JSON without LL is a reply, not a protocol error. [O]"""
    assert isinstance(parse_ll(text), BareJson)


@pytest.mark.parametrize("text", ['{"LL": []}', '{"LL": null}', '{"LL": 5}'])
def test_ll_envelope_must_be_an_object(text: str) -> None:
    with pytest.raises(LoxoneProtocolError, match="not an object"):
        parse_ll(text)


@pytest.mark.parametrize("text", ['{"LL": {"code": 0, "value": 5}}', '{"LL": {"control": "", "Code": 200}}'])
def test_ll_envelope_needs_a_control(text: str) -> None:
    with pytest.raises(LoxoneProtocolError, match="control"):
        parse_ll(text)


def test_ll_envelope_needs_a_usable_code() -> None:
    with pytest.raises(LoxoneProtocolError, match="code"):
        parse_ll('{"LL": {"control": "c", "value": "1"}}')
    with pytest.raises(LoxoneProtocolError, match="not a number"):
        parse_ll('{"LL": {"control": "c", "Code": "abc", "value": "1"}}')


def test_bool_code_is_not_a_code() -> None:
    with pytest.raises(LoxoneProtocolError, match="code"):
        parse_ll('{"LL": {"control": "c", "code": true, "value": "1"}}')


def test_garbage_text_raises() -> None:
    with pytest.raises(LoxoneProtocolError, match="neither an LL envelope"):
        parse_ll('{"LL": not json')


def test_llresponse_rejects_empty_control() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        LLResponse(control="", code=200, value="1", dialect=Dialect.UPPER_CODE_STRING)


# --------------------------------------------------------------------- auth replies
@pytest.mark.parametrize(
    "control",
    [
        "jdev/sys/getkey2/{user}",
        "dev/sys/getjwt",
        "jdev/sys/refreshjwt",
        "authwithtoken/hash/{user}",  # bare form, first segment
        "jdev/sys/getvisusalt/{user}",
        "keyexchange",
    ],
)
def test_auth_replies_are_recognised(control: str) -> None:
    """[O, old fork] auth replies are protocol traffic, never state (connection.py:179)."""
    reply = parse_ll(json.dumps({"LL": {"control": control, "Code": "200", "value": "x"}}))
    assert isinstance(reply, LLResponse)
    assert is_auth_response(reply) is True


def test_state_replies_are_not_auth() -> None:
    reply = parse_ll('{"LL": {"control": "jdev/sps/io/uuid/on", "value": "1", "Code": "200"}}')
    assert is_auth_response(reply) is False


def test_salt_prefixed_auth_reply_is_still_auth() -> None:
    """[O, fork ``message.py:143-148`] an encrypted reply echoes the salt envelope.

    Regression, found by the WP-A.5 fake: the control of an encrypted reply is
    ``salt/<hex>/jdev/sys/<cmd>/...``, and the prefix used to hide the command
    word, so a ``getjwt`` answer looked like ordinary state and would have been
    forwarded to subscribers with the token in it.
    """
    control = "salt/1a2b3c4d5e6f7a8b/jdev/sys/getjwt/hash/user/4/client-uuid/aioloxone"
    reply = parse_ll(json.dumps({"LL": {"control": control, "code": 200, "value": "jwt-placeholder"}}))
    assert isinstance(reply, LLResponse)
    assert is_auth_response(reply) is True


def test_authwithtoken_bare_string_is_marked_secret() -> None:
    """[O, old fork] a bare JSON string from authwithtoken is the raw token."""
    reply = parse_ll('"jwt-placeholder"')
    assert isinstance(reply, BareJson)
    assert is_auth_response(reply) is False  # shape alone cannot know it is the token
    token = BareJson.token_reply("jwt-placeholder")
    assert is_auth_response(token) is True
    assert "jwt-placeholder" not in repr(token)  # never leaks through generic formatting


def test_html_is_never_auth() -> None:
    assert is_auth_response(HtmlError(code=404, text="<html/>")) is False


def test_auth_command_list_is_the_fork_list_plus_checktoken() -> None:
    """[O fork ``connection.py:159-176``; D p. 31-32] the never-forward set.

    The fork's list, plus ``checktoken``: the fork never sent it, this library's
    :class:`~aioloxone.protocol.auth.AuthMachine` does, and its reply answers a
    token probe on the encrypted socket.  WP-A.5's fake showed a ``checktoken``
    answer would otherwise reach subscribers as ordinary state.
    """
    fork_list = {
        "keyexchange",
        "getkey",
        "getkey2",
        "getvisusalt",
        "getjwt",
        "gettoken",
        "refreshjwt",
        "refreshtoken",
        "authwithtoken",
        "killtoken",
    }
    assert frozenset(fork_list | {"checktoken"}) == AUTH_COMMANDS


def test_checktoken_reply_is_never_forwarded() -> None:
    """The token probe is protocol traffic, with the token hash in its control."""
    reply = parse_ll('{"LL": {"control": "jdev/sys/checktoken/hash/loxone", "code": 401, "value": ""}}')
    assert isinstance(reply, LLResponse)
    assert is_auth_response(reply) is True
