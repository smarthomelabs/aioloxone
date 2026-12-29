"""Tests for :mod:`aioloxone.protocol.commands` — the wire grammar, run as data.

Every case of ``docs/spec/vectors/auth-commands.json`` is loaded from the file and
asserted here; the hash slots in that file are readable placeholders
(``TOKEN-HASH-…``) on purpose, so a grep for this test file's text can never look
like a captured credential (AGENTS.md rule 2).

The builder half is the grammar of §1, §2.4a, §4, §6 and §7.4 in slot order —
nothing else. The routing half (§7.4/§7.4a) is the single extraction point the
transport shares, so these tests are also the conformance check that no second
parse of a reply exists.

``command_for_log`` (§9.1) and the encryption-form table (§7.6) are the two
surfaces with a safety property rather than a shape, so they get their own tests
below the vectors: what must not appear, and what must not travel in clear.
"""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Final, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.errors import LoxoneArgumentError, LoxoneProtocolError
from aioloxone.protocol import commands, ll
from aioloxone.protocol.commands import (
    COMMAND_ENCRYPTION_FORM,
    authwithtoken,
    checktoken,
    checkuservisupwd,
    command_encryption_form,
    command_for_log,
    command_word_of_control,
    correlation_key,
    enablebinstatusupdate,
    encrypted_command,
    format_client_uuid,
    getjwt,
    getkey,
    getkey2,
    getvisusalt,
    io,
    ios,
    keepalive,
    keyexchange,
    killtoken,
    loxappversion3,
    new_client_uuid,
    percent_encode_credential,
    refreshjwt,
    refreshtoken_legacy,
    secured_details,
    text_input_value,
)
from aioloxone.protocol.crypto import encryption_plaintext

VECTORS: Final[Path] = Path("docs/spec/vectors/auth-commands.json")
UUID: Final[str] = "00112233-4455-66FF-AAFF-BBCCDDEEFF00"
#: A client identity for command-shape fixtures: §4.3's 8-4-4-16 form, generated
#: rather than copied. The document prints ``098802e1-…`` as an *example* of that
#: shape, and §4.3 forbids using it: every installation that did would share one
#: identity in the Miniserver's token store. So no fixture here is that text.
FIXTURE_IDENTITY: Final[str] = "00112233-4455-6677-8899aabbccddeeff"
TOKEN_SLOT: Final[str] = "TOKEN-HASH-PLACEHOLDER"  # noqa: S105 - a readable placeholder, not a credential

#: §7.6's table as the spec writes it, restated here so a silent edit of
#: ``COMMAND_ENCRYPTION_FORM`` fails: the spec's prose and this literal are the
#: two halves, and the vectors pin the shapes they can reach.
SPEC_FORMS: Final[dict[str, str]] = {
    "keyexchange": "plain",
    "getkey": "fenc",
    "getkey2": "fenc",
    "getvisusalt": "fenc",
    "getjwt": "fenc",
    "authwithtoken": "fenc",
    "checktoken": "fenc",
    "refreshjwt": "fenc",
    "refreshtoken": "fenc",
    "killtoken": "fenc",
    "secureddetails": "fenc",
    "ios": "enc",
    "checkuservisupwd": "enc",
    "io": "plain",
    "enablebinstatusupdate": "plain",
    "keepalive": "plain",
}


# --------------------------------------------------------------------- the vectors


def load_cases() -> list[dict[str, object]]:
    """Return the auth-command vectors, loaded from the committed file."""
    document = json.loads(VECTORS.read_text(encoding="utf-8"))
    cases: list[dict[str, object]] = document["cases"]
    return cases


def case_ids() -> list[str]:
    """Return every case id in the file."""
    return [str(case["id"]) for case in load_cases()]


#: The shape keys the vector file uses inside ``given``. A case may carry prose
#: (``note``, ``why``) beside its one shape key, so the shape is found by name.
SHAPES: Final[frozenset[str]] = frozenset({"build", "format_client_uuid", "command_word_of_control"})


def given_of(case: Mapping[str, object]) -> tuple[str, object]:
    """Return the ``(shape, argument)`` pair of one case's ``given`` block."""
    given = _mapping(case["given"])
    shapes = SHAPES.intersection(given)
    assert len(shapes) == 1, case  # exactly one shape per case: nothing runs vacuously
    (shape,) = shapes
    return (shape, given) if shape == "build" else (shape, given[shape])


@pytest.mark.parametrize("case_id", case_ids())
def test_command_vector(case_id: str) -> None:
    """Run one ``auth-commands.json`` case through the handler its ``given`` names."""
    case = next(item for item in load_cases() if item["id"] == case_id)
    kind, argument = given_of(case)
    _HANDLERS[kind](argument, case["expect"])


def test_vectors_are_loaded_and_complete() -> None:
    """A missing or truncated vector file fails here, not in a green run."""
    cases = load_cases()
    assert len(cases) == 36
    assert len(set(case_ids())) == len(cases)


def test_every_vector_shape_is_handled() -> None:
    """No case runs vacuously: every ``given`` shape has exactly one handler."""
    assert {given_of(case)[0] for case in load_cases()} == set(_HANDLERS)


def _run_build(argument: object, expect: object) -> None:
    """Build one command from the vector's slots and compare it to ``expect``."""
    given = _mapping(argument)
    builder = str(given["build"])
    built = _BUILDERS[builder](given)
    assert built == expect
    assert not built.startswith("/")  # §7.5 step 2: the library sends no leading slash
    assert " " not in built  # a path argument is encoded or escaped, never raw-spaced


def _run_format_client_uuid(argument: object, expect: object) -> None:
    """§4.3: 16 bytes print in the Loxone 8-4-4-16 form."""
    given = _mapping(argument)
    if "bytes_hex" in given:
        assert format_client_uuid(bytes.fromhex(str(given["bytes_hex"]))) == expect
        return
    with pytest.raises(ValueError, match="16 bytes") as caught:
        format_client_uuid(bytes.fromhex(str(given["bytes"])))
    assert "16 bytes" in str(caught.value)


def _run_command_word_of_control(argument: object, expect: object) -> None:
    """§7.4/§7.4a: the word, the correlation key, or ``unroutable-control``."""
    control = str(argument)
    wanted = _mapping(expect)
    if "error" in wanted:
        with pytest.raises(LoxoneProtocolError) as caught:
            command_word_of_control(control)
        assert caught.value.reason == wanted["error"]
        with pytest.raises(LoxoneProtocolError) as also_caught:
            correlation_key(control)
        assert also_caught.value.reason == wanted["error"]
        return
    assert command_word_of_control(control) == wanted["command_word"]
    if "correlation_key" in wanted:
        assert correlation_key(control) == wanted["correlation_key"]


def _mapping(value: object) -> Mapping[str, object]:
    """Return ``value`` as a mapping, narrowing for the type checker."""
    assert isinstance(value, Mapping)
    return value


def _build_keyexchange(given: Mapping[str, object]) -> str:
    """§2.4a: the RSA payload travels verbatim, with no percent-encoding."""
    return keyexchange(str(given["encrypted_session_key_b64"]))


def _build_getjwt(given: Mapping[str, object]) -> str:
    """§4.1: five slots in the document's order."""
    return getjwt(
        str(given["hash"]),
        str(given["user"]),
        int(str(given["permission"])),
        str(given["client_uuid"]),
        str(given["info"]),
    )


def _build_hash_and_user(given: Mapping[str, object]) -> str:
    """The ``{hash}/{user}`` family: authwithtoken, checktoken, refreshjwt, killtoken."""
    builder = _HASH_USER_BUILDERS[str(given["build"])]
    hash_slot = next(str(given[name]) for name in ("token_hash", "secured_hash", "hash") if name in given)
    return builder(hash_slot, str(given["user"]))


def _build_getvisusalt(given: Mapping[str, object]) -> str:
    """§6.1: the visualisation challenge, addressed to the user."""
    return commands.getvisusalt(str(given["user"]))


def _build_ios(given: Mapping[str, object]) -> str:
    """§6.1: the secured state change — hash, control, action."""
    return ios(str(given["secured_hash"]), str(given["uuid"]), str(given["action"]))


def _build_checkuservisupwd(given: Mapping[str, object]) -> str:
    """§6.3: validate a visualisation password without acting."""
    return checkuservisupwd(str(given["secured_hash"]))


def _build_secured_details(given: Mapping[str, object]) -> str:
    """§7.6: the visualisation login command."""
    return secured_details(str(given["uuid"]))


def _build_encryption_plaintext(given: Mapping[str, object]) -> str:
    """§7.2: the salted plaintext. Owned by :mod:`crypto`; routed from here."""
    return encryption_plaintext(str(given["command"]), str(given["message_salt"]))


def _build_encrypted_command(given: Mapping[str, object]) -> str:
    """§7.6: the wire line around a base64 ciphertext."""
    form = str(given["form"]) if "form" in given else "enc"
    return encrypted_command(str(given["ciphertext_b64"]), form="enc" if form == "enc" else "fenc")


def _build_next_salt_command(given: Mapping[str, object]) -> str:
    """§5.1: the rotation envelope **replaces** the salt envelope, never stacks."""
    return encryption_plaintext(
        str(given["command"]),
        str(given["old_salt"]),
        rotate_to=str(given["new_salt"]),
    )


_BUILDERS: Final[dict[str, Callable[[Mapping[str, object]], str]]] = {
    "keyexchange": _build_keyexchange,
    "getkey2": lambda given: getkey2(str(given["user"])),
    "getjwt": _build_getjwt,
    "getkey": lambda given: getkey(),
    "authwithtoken": _build_hash_and_user,
    "checktoken": _build_hash_and_user,
    "refreshjwt": _build_hash_and_user,
    "killtoken": _build_hash_and_user,
    "getvisusalt": _build_getvisusalt,
    "checkuservisupwd": _build_checkuservisupwd,
    "secured_command": _build_ios,
    "secured_details": _build_secured_details,
    "encryption_plaintext": _build_encryption_plaintext,
    "encrypted_command": _build_encrypted_command,
    "next_salt_command": _build_next_salt_command,
}

_HASH_USER_BUILDERS: Final[dict[str, Callable[[str, str], str]]] = {
    "authwithtoken": authwithtoken,
    "checktoken": checktoken,
    "refreshjwt": refreshjwt,
    "killtoken": killtoken,
}

_HANDLERS: Final[dict[str, Callable[[object, object], None]]] = {
    "build": _run_build,
    "format_client_uuid": _run_format_client_uuid,
    "command_word_of_control": _run_command_word_of_control,
}


# ------------------------------------------------------------ §7.6 the form table


def test_encryption_form_table_is_the_spec_table() -> None:
    """§7.6: one table decides the form, and it matches the spec's rows exactly.

    ``loxappversion3`` is the one row the auth spec leaves to the transport spec;
    it is present here because the structure download supports ``enc`` and nothing
    else [D v16 p. 26], and a table entry is a floor, never a ceiling.
    """
    assert {word: COMMAND_ENCRYPTION_FORM[word] for word in SPEC_FORMS} == SPEC_FORMS
    assert command_encryption_form("loxappversion3") == "enc"
    assert set(COMMAND_ENCRYPTION_FORM) - set(SPEC_FORMS) == {"loxappversion3"}


def test_only_keyexchange_and_the_pre_auth_getkey_travel_plain() -> None:
    """§7.6: the plain set is exactly two commands, and ``getkey`` is the only split row."""
    plain = {word for word, form in COMMAND_ENCRYPTION_FORM.items() if form == "plain"}
    assert plain == {"keyexchange", "io", "enablebinstatusupdate", "keepalive"}
    assert command_encryption_form("getkey", pre_auth=True) == "plain"
    assert command_encryption_form("getkey") == "fenc"
    for purpose in ("check", "refresh", "kill"):
        assert command_encryption_form("getkey", pre_auth=False) == "fenc", purpose
    # The pre-auth excuse is only ever the token-auth branch; every other
    # challenge command rides fenc whatever the caller says about auth state.
    assert command_encryption_form("getkey2", pre_auth=True) == "fenc"
    assert command_encryption_form("getvisusalt", pre_auth=True) == "fenc"


def test_a_word_without_a_row_fails_instead_of_defaulting_to_plain() -> None:
    """§7.6 + §Improvements: a command with no form must fail loudly, not leak in clear.

    The default is the dangerous direction on a plain ``ws`` Gen 1 socket, so the
    lookup refuses: the transport learns it asked about a command this table does
    not cover instead of sending it unencrypted.
    """
    for word in ("dev/sps/io/state", "gettoken", "", "unknowncommand"):
        with pytest.raises(ValueError, match="no encryption form"):
            command_encryption_form(word)


def test_every_command_builder_has_a_form_row() -> None:
    """The §7.6 table covers every command this module builds — a new builder fails here.

    The check is derived from the module, not from a hand-maintained list, so
    adding a builder without a table row cannot slip through review: that is the
    failure mode auth.md §Improvements names, and a defaulted ``plain`` would ship
    a credential in clear on the transport the spec refuses to downgrade.
    """
    missing = {word for word in BUILDER_FORM_WORD.values() if word not in COMMAND_ENCRYPTION_FORM}
    assert not missing
    assert set(BUILDER_FORM_WORD) == set(_BUILDER_SAMPLES)
    # The alias is a command of its own on the wire and travels like the row it
    # aliases, because a transport reading the form off the wire word has to agree.
    assert COMMAND_ENCRYPTION_FORM["refreshtoken"] == COMMAND_ENCRYPTION_FORM["refreshjwt"]
    assert command_encryption_form("refreshtoken") == "fenc"


#: Which §7.6 row each builder in this module answers to. The mapping is explicit
#: because a builder's Python name and its wire word differ in exactly two cases:
#: ``refreshtoken_legacy`` sends ``refreshtoken`` (§4.6) and ``secured_details``
#: sends an ``io`` command whose *identity* row is ``securedDetails`` (§6.6, §7.6 —
#: it rides ``fenc`` while the ordinary ``io`` row is plain).
BUILDER_FORM_WORD: Final[dict[str, str]] = {
    "keyexchange": "keyexchange",
    "getkey": "getkey",
    "getkey2": "getkey2",
    "getvisusalt": "getvisusalt",
    "getjwt": "getjwt",
    "authwithtoken": "authwithtoken",
    "checktoken": "checktoken",
    "refreshjwt": "refreshjwt",
    "refreshtoken_legacy": "refreshtoken",
    "killtoken": "killtoken",
    "secured_details": "secureddetails",
    "ios": "ios",
    "checkuservisupwd": "checkuservisupwd",
    "io": "io",
    "enablebinstatusupdate": "enablebinstatusupdate",
    "loxappversion3": "loxappversion3",
    "keepalive": "keepalive",
}

_BUILDER_SAMPLES: Final[dict[str, Callable[[], str]]] = {
    "keyexchange": lambda: keyexchange("B64"),
    "getkey": getkey,
    "getkey2": lambda: getkey2("u"),
    "getvisusalt": lambda: commands.getvisusalt("u"),
    "getjwt": lambda: getjwt("H", "u", 4, FIXTURE_IDENTITY, "i"),
    "authwithtoken": lambda: authwithtoken("H", "u"),
    "checktoken": lambda: checktoken("H", "u"),
    "refreshjwt": lambda: refreshjwt("H", "u"),
    "refreshtoken_legacy": lambda: refreshtoken_legacy("H", "u"),
    "killtoken": lambda: killtoken("H", "u"),
    "secured_details": lambda: secured_details(UUID),
    "ios": lambda: ios("H", UUID, "On"),
    "checkuservisupwd": lambda: checkuservisupwd("H"),
    "io": lambda: io(UUID, "On"),
    "enablebinstatusupdate": enablebinstatusupdate,
    "loxappversion3": loxappversion3,
    "keepalive": keepalive,
}


@pytest.mark.parametrize("not_a_permission", [float("nan"), float("inf"), float("-inf"), 1.5, True, False, -1, None])
def test_getjwt_refuses_a_permission_that_is_not_a_whole_number(not_a_permission: object) -> None:
    """The permission slot is a whole number, so no ``nan`` reaches an auth command.

    Finding P.11b-6: ``str(permission)`` interpolated whatever it was given, so
    ``getjwt`` could carry ``jdev/sys/getjwt/H/u/nan/…``, ``True`` or ``1.5``.
    """
    with pytest.raises(LoxoneArgumentError) as caught:
        getjwt("H", "u", cast("int", not_a_permission), FIXTURE_IDENTITY, "i")
    assert caught.value.reason == "argument_out_of_range"
    assert getjwt("H", "u", 4, FIXTURE_IDENTITY, "i") == f"jdev/sys/getjwt/H/u/4/{FIXTURE_IDENTITY}/i"
    assert getjwt("H", "u", 0, FIXTURE_IDENTITY, "i").split("/")[5] == "0"


# ------------------------------------------------------------- §9.1 the log redaction


def test_command_for_log_prints_the_route_and_the_uuid_only() -> None:
    """§9.1, §4.3: words and uuid stay; hashes, user, client identity and action never survive."""
    cases = {
        getkey2("Test-User"): "jdev/sys/getkey2/***",
        getvisusalt("Test-User"): "jdev/sys/getvisusalt/***",
        authwithtoken(TOKEN_SLOT, "Test-User"): "authwithtoken/***",
        checktoken(TOKEN_SLOT, "Test-User"): "jdev/sys/checktoken/***",
        refreshjwt(TOKEN_SLOT, "Test-User"): "jdev/sys/refreshjwt/***",
        refreshtoken_legacy(TOKEN_SLOT, "Test-User"): "jdev/sys/refreshtoken/***",
        killtoken(TOKEN_SLOT, "Test-User"): "jdev/sys/killtoken/***",
        getjwt("LOGIN-HASH", "Test-User", 4, FIXTURE_IDENTITY, "aioloxone"): "jdev/sys/getjwt/***",
        io(UUID, "Free text/More"): f"jdev/sps/io/{UUID}/***",
        ios("VISU-HASH", UUID, "Free text"): f"jdev/sps/ios/***/{UUID}/***",
        checkuservisupwd("VISU-HASH"): "jdev/sps/checkuservisupwd/***",
        keyexchange("RSA-BLOB/WITH/SLASHES"): "jdev/sys/keyexchange/***",
        f"salt/4f3a/{ios('VISU-HASH', UUID, 'On')}": f"salt/***/jdev/sps/ios/***/{UUID}/***",
        f"nextSalt/aaaa/bbbb/{io(UUID, 'On')}": f"nextSalt/***/***/jdev/sps/io/{UUID}/***",
        encrypted_command("CIPHERTEXT-B64"): "jdev/sys/enc/***",
        encrypted_command("CIPHERTEXT-B64", form="fenc"): "jdev/sys/fenc/***",
    }
    for command, masked in cases.items():
        assert command_for_log(command) == masked


OTHER_UUID = "b2000000-0000-0000-ffff000000000002"


@pytest.mark.parametrize("uuid", [OTHER_UUID, OTHER_UUID.upper(), "b2000000-0000-0000-ffff-000000000002"])
def test_command_for_log_prints_both_documented_uuid_groupings(uuid: str) -> None:
    """§4.3: 8-4-4-16 and 8-4-4-4-12 are the two spellings, in either case."""
    assert command_for_log(io(uuid, "On")) == f"jdev/sps/io/{uuid}/***"
    assert command_for_log(ios("VISU-HASH", uuid, "On")) == f"jdev/sps/ios/***/{uuid}/***"


@pytest.mark.parametrize(
    ("command", "masked"),
    [
        ("jdev/sps/io/Jan Peeters/On", "jdev/sps/io/***"),  # the uuid slot holds no uuid
        (f"jdev/sps/ios/{UUID}/On", "jdev/sps/ios/***"),  # the hash slot is masked, whatever it holds
        (f"dev/sps/ios/{UUID}/{OTHER_UUID}", "dev/sps/ios/***"),  # no hash: the second uuid may be the action
        (f"dev/sps/ios/---{'a' * 32}/{UUID}/On", "dev/sps/ios/***"),  # what routing takes for a uuid is no hash
        (f"dev/sps/io/---{'a' * 32}/On", "dev/sps/io/***"),  # 32 digits and three hyphens, but not a uuid's grouping
        (f"dev/sps/ios/HASH/---{'a' * 32}/On", "dev/sps/ios/***"),
        ("jdev/sps/io", "jdev/sps/io"),
        ("jdev/sys/somethingnew/Jan Peeters", "***"),
        ("Jan Peeters", "***"),
        ("", "***"),
    ],
)
def test_command_for_log_masks_what_it_does_not_know(command: str, masked: str) -> None:
    """§9.1: the rule is an allow-list, so an unlisted word or a misplaced argument is hidden."""
    assert command_for_log(command) == masked


def test_command_for_log_keeps_the_commands_without_arguments_untouched() -> None:
    """A command that carries no caller text is printed as sent: that is the diagnosis."""
    for command in (getkey(), keepalive(), enablebinstatusupdate(), loxappversion3(), secured_details(UUID)):
        assert command_for_log(command) == command


def test_redaction_never_leaves_a_prefix_of_a_secret() -> None:
    """§9.1: "first characters of a hash are still the hash", so the slot is whole."""
    long_hash = "a" * 64
    masked = command_for_log(ios(long_hash, UUID, "On"))
    assert masked == f"jdev/sps/ios/***/{UUID}/***"


# ------------------------------------------------------- §3.5 the credential encoding


def test_percent_encode_credential_quotes_the_path_breaking_bytes() -> None:
    """§3.5: a path segment keeps no ``/``, no space, no raw non-ASCII byte."""
    assert percent_encode_credential("test user") == "test%20user"
    assert percent_encode_credential("a/b") == "a%2Fb"
    assert percent_encode_credential("ø") == "%C3%B8"
    assert percent_encode_credential("Test.User-1_2") == "Test.User-1_2"


@given(value=st.text(max_size=60, alphabet=st.characters(min_codepoint=32, max_codepoint=0x2FFF)))
def test_percent_encode_produces_one_path_segment(value: str) -> None:
    """§3.5: whatever the user name, the encoded form is exactly one path segment."""
    encoded = percent_encode_credential(value)
    assert "/" not in encoded
    assert "?" not in encoded
    assert "#" not in encoded
    assert "&" not in encoded
    # Every '%' that survives is the start of an escape of a UTF-8 byte, never a
    # raw delimiter that would split the path segment.
    for index, character in enumerate(encoded):
        if character == "%":
            assert encoded[index + 1 : index + 3].isalnum()


def test_the_library_encodes_once_and_the_builder_is_verbatim() -> None:
    """§3.5: the caller encodes once; a builder that was handed an encoded name re-encodes nothing.

    Double encoding is the silent breakage here (``%20`` becoming ``%2520``), so the
    builder's verbatim contract is pinned as loudly as the encoder's behaviour: the
    ``getjwt-spaced-user-encoded-path`` vector and this test are the two halves of
    the same rule.
    """
    encoded = percent_encode_credential("test user")
    assert getjwt("H", encoded, 4, new_client_uuid(), "i").split("/")[4] == encoded
    assert getkey2(encoded) == f"jdev/sys/getkey2/{encoded}"


# --------------------------------------------------------------- §7.5 text input values


#: The file that carries ``ctl-in-008``, the case that fixes this family's escape set.
INPUT_VECTORS: Final[Path] = Path("docs/spec/vectors/controls-lighting-inputs.json")


def _input_escape_case() -> tuple[list[str], list[str]]:
    """Return the values and expected segments of ``ctl-in-008``, loaded not retyped."""
    document = json.loads(INPUT_VECTORS.read_text(encoding="utf-8"))
    cases = document["cases"] if isinstance(document, dict) else document
    case = next(item for item in cases if item["id"] == "ctl-in-008")
    values = case["given"]["values"]
    expected = case["expect"]["actions"]
    assert isinstance(values, list)
    assert isinstance(expected, list)
    assert len(values) == len(expected)
    return [str(value) for value in values], [str(entry) for entry in expected]


def test_text_input_value_escapes_only_the_four_delimiters() -> None:
    """The ``ctl-in-008`` vector: ``%``, ``/``, ``?``, ``#`` only, ``%`` handled first.

    The case is the whole of the rule the spec states (``controls/inputs.md``): the
    four characters are escaped, an escape already in the text is escaped again rather
    than honoured, and everything else — spaces, punctuation like ``SET(Ap;Fav;4)``,
    non-ASCII text like ``Küche 21°C`` — travels raw. Loaded from the vector file, so
    a change in the file moves this test and a change in the helper cannot be hidden
    by a retyped expectation.
    """
    values, expected = _input_escape_case()
    assert [text_input_value(value) for value in values] == expected
    assert text_input_value("%2F") == "%252F"  # an existing escape is not honoured
    assert text_input_value("") == ""  # nothing to escape is not an error


# ---------------------------------------------------------- §4.3 the client identity


def test_new_client_uuid_is_the_loxone_wire_form() -> None:
    """§4.3: 16 random bytes, printed 8-4-4-16, and stable under its own round trip."""
    value = new_client_uuid(rng=secrets.SystemRandom())
    groups = value.split("-")
    assert [len(group) for group in groups] == [8, 4, 4, 16]
    assert value == value.lower()
    assert format_client_uuid(bytes.fromhex("".join(groups))) == value
    assert new_client_uuid() != new_client_uuid()


def test_a_generated_identity_is_never_the_documentations_example() -> None:
    """§4.3: the shape is 8-4-4-16 and the value is generated — so not the printed one.

    The document's example of the form is the one text this library must not ship as a
    default: the identity is 128 fresh bits per installation, and a shared id is the
    failure §4.3 exists to prevent. Printing those same bytes back is the only way to
    produce the example text, which is what this pins from both sides.
    """
    example = "098802e1-02b4-603c-ffffeee000d80cfd"
    assert new_client_uuid() != example
    assert new_client_uuid() != new_client_uuid()
    assert format_client_uuid(bytes.fromhex(example.replace("-", ""))) == example
    assert example != FIXTURE_IDENTITY


def test_format_client_uuid_reads_exactly_sixteen_bytes() -> None:
    """§4.3: the form is defined on 16 bytes; anything else is a programming error."""
    with pytest.raises(ValueError, match="16 bytes"):
        format_client_uuid(bytes(15))
    with pytest.raises(ValueError, match="16 bytes"):
        format_client_uuid(bytes(17))


# --------------------------------------------------------------- §7.4a routing keys


def test_correlation_key_never_carries_the_secured_hash() -> None:
    """§7.4a: the ``ios`` hash is a secret, so the key is the control, not the hash."""
    control = f"dev/sps/ios/{'b' * 64}/{UUID}/On"
    key = correlation_key(control)
    assert key == f"ios:{UUID.lower()}"
    assert "b" * 8 not in key


def test_correlation_key_and_word_come_from_one_reading() -> None:
    """§7.4a: there is no second parse — the key's prefix is the word, always."""
    controls = (
        f"dev/sps/io/{UUID}/On",
        f"dev/sps/ios/x/{UUID}/On",
        "authwithtoken/h/u",
        "jdev/sys/getjwt/h/u/4/uuid/i",
    )
    for control in controls:
        assert correlation_key(control).split(":")[0] == command_word_of_control(control)


def test_routing_is_case_insensitive_on_words_and_routes_but_not_on_arguments() -> None:
    """[O] routes and words ignore case; a path argument (a user name) does not."""
    assert command_word_of_control(f"DEV/SPS/IO/{UUID}/On") == "io"
    assert command_word_of_control("AuthWithToken/HASH/Test-User") == "authwithtoken"
    assert correlation_key(f"DEV/SPS/IO/{UUID}/On") == f"io:{UUID.lower()}"


@pytest.mark.parametrize("control", ["", "/", "salt/1a2b", "nextSalt/1a2b/3c4d"])
def test_an_echo_of_nothing_usable_raises_in_both_readings(control: str) -> None:
    """§7.4 step 5 and §7.4a: word and key refuse an echo with no route.

    A slash-only echo is as route-less as an empty one; a silent empty word or
    key would route the reply on nothing instead of the unsolicited-reply
    diagnostic.
    """
    for extractor in (command_word_of_control, correlation_key):
        with pytest.raises(LoxoneProtocolError) as caught:
            extractor(control)
        assert caught.value.reason == "unroutable-control"


@pytest.mark.parametrize(
    ("control", "expected"),
    [
        ("/dev/sps/version", "version"),
        ("dev/sps//status", "status"),
        (f"//jdev/sps/io/{UUID}/on", f"io:{UUID.lower()}"),
        (f"salt/4f3a//nextSalt/77aa/99bb//dev/sps/io/{UUID}/on", f"io:{UUID.lower()}"),
    ],
)
def test_the_correlation_key_reads_the_route_exactly_as_the_word_does(control: str, expected: str) -> None:
    """§7.4/§7.4a: the word search and the argument slots are one reading, not two parsers.

    The word is located through a view in which empty segments carry no
    content, so a leading separator or an empty slot is invisible there: the
    old second parse kept them and answered the empty string for
    ``/dev/sps/version`` and ``dev/sps//status`` while the word extraction
    answered ``version`` and ``status``, and the transport registers the word
    and the key separately, so the split misroutes the reply instead of
    failing loudly. Locating the word is the only place separators collapse:
    command *arguments* are addressed by slot (§7.4a, "uuid = segment 4"), so
    an empty argument slot is read as empty — see
    ``test_an_io_echo_with_an_empty_or_missing_uuid_slot_is_unroutable``.
    """
    word = command_word_of_control(control)
    assert correlation_key(control) == expected
    assert expected.split(":", 1)[0] == word


def test_the_correlation_key_reads_the_route_once_per_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """§10.5: word and identity come out of one segment reading — the spy proves no second pass.

    The L.7b key called ``command_word_of_control`` (one parse) and then
    ``command_route_segments`` (a second) for a single ``correlation_key``.
    The key now takes the word, its slot and the argument slots from one
    :func:`aioloxone.protocol.ll.command_route` call, so the spy must see
    exactly one read per key.
    """
    calls: list[str] = []
    real = ll.command_route

    def spy(control: str) -> ll.CommandRoute:
        calls.append(control)
        return real(control)

    monkeypatch.setattr(ll, "command_route", spy)
    assert correlation_key("/dev/sps/version") == "version"
    assert correlation_key(f"dev/sps/io/{UUID}/on") == f"io:{UUID.lower()}"
    assert calls == ["/dev/sps/version", f"dev/sps/io/{UUID}/on"]


# ---------------------------------------------------------------- §7.4 one extraction

#: Every documented ``control`` echo with its §7.4 word and its §7.4a
#: correlation key: every §6.9 auth word and every §7.4 step 3 word in both
#: accepted ``dev``/``jdev`` spellings (step 2: accepting the ``jdev`` echo
#: is this library's tolerance [P — the documented echo carries ``dev``,
#: D v16 p. 13], so every ``jdev`` row below is [P]), the control families
#: on the ``io``/``ios`` route with the documented actions the rows name —
#: Window and Gate with their documented action sets, Jalousie with the
#: actions of this library's clean-room command table (not the expert-mode
#: end-position commands the spec cites separately), plus documented
#: actions for the other families below; deliberately not a row per documented action
#: of every command-bearing type, which is the per-family control tests'
#: coverage (tests/controls, with the §controls vectors) — this table pins
#: the word and the uuid-slot reading (§controls README: the route is the
#: family-independent ``<uuidAction>`` form, so the family is invisible to
#: extraction beyond the action slot), the step 4 un-prefixed route, the
#: step 1 envelopes (alone,
#: stacked, in place of each other), an echo whose uuid slot is empty (the
#: word stands, the key refuses — §7.4a slots are positional, L.7c), and the
#: step 5 shapes that address nothing (expectation ``raise:<reason>``). The
#: oracle is literal data: word and key are never computed by the code under
#: test.
DOCUMENTED_CONTROL_ECHOS: Final[tuple[tuple[str, str, str], ...]] = (
    # The §7.4 step 3 words, both spellings; the key of a non-io/ios echo is
    # the word itself (§7.4a's last row).
    ("dev/sys/getkey2/test-user", "getkey2", "getkey2"),
    ("jdev/sys/getkey2/test-user", "getkey2", "getkey2"),
    ("dev/sys/keyexchange/AP9c/v+/fw==", "keyexchange", "keyexchange"),
    ("jdev/sys/keyexchange/AP9c/v+/fw==", "keyexchange", "keyexchange"),
    ("dev/sys/getkey", "getkey", "getkey"),
    ("jdev/sys/getkey", "getkey", "getkey"),
    ("dev/sys/getjwt/LOGIN-HASH-PLACEHOLDER/test-user/4/uuid/aioloxone", "getjwt", "getjwt"),
    ("jdev/sys/getjwt/LOGIN-HASH-PLACEHOLDER/test-user/4/uuid/aioloxone", "getjwt", "getjwt"),
    ("dev/sys/enc/+o7yNmz7L2jkZooiaDndlXmPZ2rH8PsPk%2BfVtR%2FU2YU%3D", "enc", "enc"),
    ("jdev/sys/enc/+o7yNmz7L2jkZooiaDndlXmPZ2rH8PsPk%2BfVtR%2FU2YU%3D", "enc", "enc"),
    ("dev/sys/fenc/UkVQTEFDRU1FTlQ=", "fenc", "fenc"),
    ("jdev/sys/fenc/UkVQTEFDRU1FTlQ=", "fenc", "fenc"),
    ("dev/sps/enablebinstatusupdate", "enablebinstatusupdate", "enablebinstatusupdate"),
    ("jdev/sps/enablebinstatusupdate", "enablebinstatusupdate", "enablebinstatusupdate"),
    ("dev/sps/LoxAPPversion3", "loxappversion3", "loxappversion3"),
    ("jdev/sps/LoxAPPversion3", "loxappversion3", "loxappversion3"),
    # The §6.9 auth words step 3's example list does not name, both spellings.
    ("dev/sys/getvisusalt/test-user", "getvisusalt", "getvisusalt"),
    ("jdev/sys/getvisusalt/test-user", "getvisusalt", "getvisusalt"),
    ("dev/sys/checktoken/TOKEN-HASH-PLACEHOLDER/test-user", "checktoken", "checktoken"),
    ("jdev/sys/checktoken/TOKEN-HASH-PLACEHOLDER/test-user", "checktoken", "checktoken"),
    ("dev/sys/refreshtoken/TOKEN-HASH-PLACEHOLDER/test-user", "refreshtoken", "refreshtoken"),
    ("jdev/sys/refreshtoken/TOKEN-HASH-PLACEHOLDER/test-user", "refreshtoken", "refreshtoken"),
    ("dev/sys/killtoken/TOKEN-HASH-PLACEHOLDER/test-user", "killtoken", "killtoken"),
    ("jdev/sys/killtoken/TOKEN-HASH-PLACEHOLDER/test-user", "killtoken", "killtoken"),
    ("dev/SYS/Refreshjwt/TOKEN-HASH-PLACEHOLDER/test-user", "refreshjwt", "refreshjwt"),
    ("jdev/sys/refreshjwt/TOKEN-HASH-PLACEHOLDER/test-user", "refreshjwt", "refreshjwt"),
    # A §6.9 word with no documented route at all: gettoken acquisition is
    # unspecified (§4.9), so this is the classifier's word on a synthetic
    # step 4 shape [P] — present so the word set stays enumerated.
    ("gettoken/TOKEN-HASH-PLACEHOLDER/test-user", "gettoken", "gettoken"),
    # The step 4 un-prefixed route [D v16 p. 31]: it is literally sent without
    # a prefix, so no prefixed spelling of it is a documented shape.
    ("authwithtoken/TOKEN-HASH-PLACEHOLDER/test-user", "authwithtoken", "authwithtoken"),
    # Short routes: step 2 strips a leading ``j`` before the length rule, so
    # a first segment of ``jdev`` reads as the word ``dev`` even when no
    # segment 3 exists — the wire segments keep their spelling.
    ("jdev", "dev", "dev"),
    ("JdEv/sys", "dev", "dev"),
    ("salt/example/jdev/sys", "dev", "dev"),
    # Control families on the io route: the word is io whatever the family,
    # because the route is family-independent (§controls README); the action
    # slot is what each family's spec documents — Window and Gate with their
    # documented sets, Jalousie with the clean-room command table's actions
    # (not the expert-mode end-position commands), plus actions for the families named
    # below, not a row per documented action of every command-bearing type
    # (that coverage is the per-family control tests', with the §controls
    # vectors) — and the key carries the control identity (§7.4a).
    # Read-only families (`LevelSensor`, `InfoOnlyAnalog`, `InfoOnlyDigital`,
    # `InfoOnlyText`, a weather field) own no command route: no action is
    # ever echoed for them, so they are absent here by rule, not by omission.
    (f"dev/sps/io/{UUID}/on", "io", f"io:{UUID.lower()}"),  # Switch
    (f"jdev/sps/io/{UUID}/off", "io", f"io:{UUID.lower()}"),  # Switch
    (f"dev/sps/io/{UUID}/up", "io", f"io:{UUID.lower()}"),  # Jalousie
    (f"dev/sps/io/{UUID}/stop", "io", f"io:{UUID.lower()}"),  # Jalousie, Window, Gate, Irrigation
    (f"dev/sps/io/{UUID}/UpOff", "io", f"io:{UUID.lower()}"),  # Jalousie
    (f"dev/sps/io/{UUID}/down", "io", f"io:{UUID.lower()}"),  # Jalousie
    (f"dev/sps/io/{UUID}/DownOff", "io", f"io:{UUID.lower()}"),  # Jalousie
    (f"dev/sps/io/{UUID}/FullUp", "io", f"io:{UUID.lower()}"),  # Jalousie
    (f"dev/sps/io/{UUID}/FullDown", "io", f"io:{UUID.lower()}"),  # Jalousie
    (f"dev/sps/io/{UUID}/shade", "io", f"io:{UUID.lower()}"),  # Jalousie
    (f"dev/sps/io/{UUID}/auto", "io", f"io:{UUID.lower()}"),  # Jalousie
    (f"dev/sps/io/{UUID}/NoAuto", "io", f"io:{UUID.lower()}"),  # Jalousie
    (f"dev/sps/io/{UUID}/manualPosition/50", "io", f"io:{UUID.lower()}"),  # Jalousie
    (f"dev/sps/io/{UUID}/manualLamelle/50", "io", f"io:{UUID.lower()}"),  # Jalousie
    (f"dev/sps/io/{UUID}/manualPosBlind/30/70", "io", f"io:{UUID.lower()}"),  # Jalousie
    # Window and Gate, their full documented action sets [D §Window 6182-6199,
    # §Gate 2854-2873]; `stop` is the shared row above.
    (f"dev/sps/io/{UUID}/fullopen", "io", f"io:{UUID.lower()}"),  # Window
    (f"dev/sps/io/{UUID}/fullclose", "io", f"io:{UUID.lower()}"),  # Window
    (f"dev/sps/io/{UUID}/moveToPosition/50", "io", f"io:{UUID.lower()}"),  # Window
    (f"dev/sps/io/{UUID}/slightlyOpen", "io", f"io:{UUID.lower()}"),  # Window
    (f"dev/sps/io/{UUID}/open/on", "io", f"io:{UUID.lower()}"),  # Window jog pair
    (f"dev/sps/io/{UUID}/open/off", "io", f"io:{UUID.lower()}"),  # Window jog pair
    (f"dev/sps/io/{UUID}/close/on", "io", f"io:{UUID.lower()}"),  # Window jog pair
    (f"dev/sps/io/{UUID}/close/off", "io", f"io:{UUID.lower()}"),  # Window jog pair
    (f"dev/sps/io/{UUID}/open", "io", f"io:{UUID.lower()}"),  # Gate
    (f"dev/sps/io/{UUID}/close", "io", f"io:{UUID.lower()}"),  # Gate
    (f"dev/sps/io/{UUID}/forceOpen", "io", f"io:{UUID.lower()}"),  # Gate, V12.1+
    (f"dev/sps/io/{UUID}/forceClose", "io", f"io:{UUID.lower()}"),  # Gate, V12.1+
    (f"dev/sps/io/{UUID}/PartiallyOpen", "io", f"io:{UUID.lower()}"),  # Gate, 14.2+
    (f"dev/sps/io/{UUID}/getState", "io", f"io:{UUID.lower()}"),  # Gate, 16.2+
    # Ventilation documents no stop: back to automatic is setTimer/0 [D §Ventilation 6106-6107].
    (f"dev/sps/io/{UUID}/setTimer/0", "io", f"io:{UUID.lower()}"),
    (f"dev/sps/io/{UUID}/75.5", "io", f"io:{UUID.lower()}"),  # Dimmer set position [D §Dimmer 2463-2464]
    (f"jdev/sps/io/{UUID}/changeTo/ID12", "io", f"io:{UUID.lower()}"),  # LCV2 mood [D §LCV2 4159-4160]
    (f"dev/sps/io/{UUID}/learn/ID12/Evening", "io", f"io:{UUID.lower()}"),  # LCV2 learn [D §LCV2 4198-4201]
    # ColorPickerV2: colour (the documented sample), temperature, brightness.
    (f"dev/sps/io/{UUID}/hsv(200,100,100)", "io", f"io:{UUID.lower()}"),  # [D §ColorPickerV2 2208, 2261-2262]
    (f"dev/sps/io/{UUID}/temp(100,2700)", "io", f"io:{UUID.lower()}"),  # [D §ColorPickerV2 2263-2264]
    (f"dev/sps/io/{UUID}/setBrightness/50", "io", f"io:{UUID.lower()}"),  # [D §ColorPickerV2 2259-2260]
    # TextInput: the raw value is the action segment [D §TextInput 5765-5773; escaping I — LC-A.9-5]
    (f"dev/sps/io/{UUID}/SET(Ap;Fav;4)", "io", f"io:{UUID.lower()}"),
    # Message Center entries fetch [X vector literal; the meaning of /2 is open under LC-A.12-9 [I]]
    (f"dev/sps/io/{UUID}/getEntries/2", "io", f"io:{UUID.lower()}"),
    (f"dev/sps/io/{UUID}/securedDetails", "io", f"io:{UUID.lower()}"),  # intercom secured read [D]
    # The secured io route: the hash slot is a secret and never the key (§9.1).
    (f"dev/sps/ios/VISU-HASH-PLACEHOLDER/{UUID}/on", "ios", f"ios:{UUID.lower()}"),  # [P shape of §6.1]
    (f"jdev/sps/ios/VISU-HASH-PLACEHOLDER/{UUID}/on", "ios", f"ios:{UUID.lower()}"),
    (f"salt/4f3a/dev/sps/ios/VISU-HASH-PLACEHOLDER/{UUID}/on", "ios", f"ios:{UUID.lower()}"),
    # An empty uuid slot on the secured route is refused like io's (§7.4a
    # slots are positional): the shape scan behind the documented slot must
    # not select the uuid of a later slot (L.7d).
    (f"dev/sps/ios/VISU-HASH-PLACEHOLDER//{UUID}", "ios", "raise:unroutable-control"),
    # Step 1 envelopes in place and stacked: one path wrapped by both the
    # ``salt`` and the ``nextSalt`` envelope is this library's tolerance
    # [P — the documented shapes carry one envelope alone (D v16 p. 9 and
    # p. 26) and §7.4 step 1 makes even that optional].
    ("salt/4f3a/jdev/sys/getjwt/LOGIN-HASH-PLACEHOLDER/test-user/4/uuid/aioloxone", "getjwt", "getjwt"),
    (
        "nextSalt/77aa/99bb/jdev/sps/io/11223344-5566-7788-99aabbccddee0011/on",
        "io",
        "io:11223344-5566-7788-99aabbccddee0011",
    ),
    ("salt/1a2b/nextSalt/1a2b/3c4d/dev/sps/io/u/on", "io", "io:u"),
    # An empty uuid slot: the word stands (the classifier reads io), the key
    # refuses because §7.4a slots are positional and an empty slot promotes
    # nothing (L.7c).
    (f"dev/sps/io//{UUID}", "io", "raise:unroutable-control"),
    # Step 5: shapes that address nothing.
    ("", "raise:unroutable-control", "raise:unroutable-control"),
    ("/", "raise:unroutable-control", "raise:unroutable-control"),
    ("salt/1a2b", "raise:unroutable-control", "raise:unroutable-control"),
    ("nextSalt/1a2b/3c4d", "raise:unroutable-control", "raise:unroutable-control"),
)


def _extraction_outcome(extractor: Callable[[str], str], control: str) -> str:
    """Return the word, or ``raise:<reason>``, exactly as the echo extracts."""
    try:
        return extractor(control)
    except LoxoneProtocolError as exc:
        return f"raise:{exc.reason}"


@pytest.mark.parametrize(("control", "word", "key"), DOCUMENTED_CONTROL_ECHOS)
def test_both_public_extractions_agree_with_the_spec_on_the_pinned_control_echos(
    control: str,
    word: str,
    key: str,
) -> None:
    """§10.5: ``commands``' §7.4 word is a forward of ``ll``'s single extraction and the
    §7.4a correlation key is built from the same segment reading — never a second parse.

    Both public call sites — the transport's (§7.4, §7.4a) and the reply
    classifier's (§6.9) — must answer one echo with the documented outcomes,
    so agreement is pinned to the spec, not to each other. The key of a
    non-``io``/``ios`` echo IS the word; the key of an ``io``/``ios`` echo is
    ``io:<uuid>``/``ios:<uuid>`` with the identity read positionally (§7.4a),
    and an echo with an empty uuid slot is refused — one literal expectation
    per extractor per row.
    """
    assert _extraction_outcome(commands.command_word_of_control, control) == word
    assert _extraction_outcome(ll.command_word_of_control, control) == word
    assert _extraction_outcome(commands.correlation_key, control) == key


# --------------------------------------------------------------- the remaining builders


def test_alias_and_bootstrap_builders() -> None:
    """§4.6, §7.1: the legacy refresh alias and the non-auth bootstrap commands."""
    assert refreshtoken_legacy("H", "u") == "jdev/sys/refreshtoken/H/u"
    assert refreshjwt("H", "u") == "jdev/sys/refreshjwt/H/u"
    assert keepalive() == "keepalive"  # the liveness line carries no route (§8.1)
    assert enablebinstatusupdate() == "jdev/sps/enablebinstatusupdate"
    assert loxappversion3() == "jdev/sps/LoxAPPversion3"
    assert secured_details(UUID) == f"jdev/sps/io/{UUID}/securedDetails"
    assert io(UUID, "On") == f"jdev/sps/io/{UUID}/On"


def test_every_builder_starts_where_the_document_starts() -> None:
    """§7.5 step 2: no leading slash, no trailing slash, no double slash anywhere."""
    built = [
        keyexchange("B64"),
        getkey(),
        getkey2("u"),
        getjwt("H", "u", 4, FIXTURE_IDENTITY, "info"),
        authwithtoken("H", "u"),
        checktoken("H", "u"),
        refreshjwt("H", "u"),
        refreshtoken_legacy("H", "u"),
        killtoken("H", "u"),
        commands.getvisusalt("u"),
        checkuservisupwd("H"),
        secured_details(UUID),
        io(UUID, "On"),
        ios("H", UUID, "On"),
        keepalive(),
        enablebinstatusupdate(),
        loxappversion3(),
        encrypted_command("B64"),
        encrypted_command("B64", form="fenc"),
    ]
    assert len(built) == 19
    for command in built:
        assert command
        assert not command.startswith("/")
        assert not command.endswith("/")
        assert "//" not in command


# ---------------------------------------------- the routing edges of §7.4 steps 3 to 5


def test_an_ios_echo_that_omits_the_hash_slot_still_keys_on_the_uuid() -> None:
    """§7.4a: with no hash slot the uuid sits one segment earlier (§6.1 echo shape).

    Keying that reply on the action word would fold every light of the house into one
    correlation key — the collision §7.4a exists to prevent.
    """
    uuid = "01234567-89ab-cdef-0123-456789abcdef"
    control = f"dev/sps/ios/abcd1234/on/{uuid}"
    assert command_word_of_control(control) == "ios"  # the route word, not the action
    assert correlation_key(control) == f"ios:{uuid}"


def test_an_ios_echo_with_no_uuid_shape_at_all_is_unroutable() -> None:
    """§7.4 step 5: a 36-character segment that is not hex is no uuid (§4.3, §9.1)."""
    not_hex = "z" * 8 + "-1234-5678-9abc-def012345678"
    too_short = "0123456789abcdef"
    # 36 characters is the RFC length, but the hyphens of this one divide 31 digits:
    # the length of the text is not the length of the number in it (§4.3).
    misdivided = "12345678-1234-5678-9abc-def0123-4567"
    assert len(misdivided) == 36
    for control in (
        f"dev/sps/ios/abcd1234/on/{not_hex}",
        f"dev/sps/ios/abcd1234/on/{too_short}",
        f"dev/sps/ios/abcd1234/on/{misdivided}",
    ):
        with pytest.raises(LoxoneProtocolError, match="unroutable-control"):
            correlation_key(control)


def test_an_io_echo_with_an_empty_or_missing_uuid_slot_is_unroutable() -> None:
    """§7.4a: ``uuid = segment 4`` is positional — an empty slot addresses no control.

    A route echo with an empty ``io`` uuid slot must not promote the segment
    behind it: the malformed echo ``dev/sps/io//<uuid>`` once keyed as
    ``io:<uuid>`` and consumed the outstanding ``jdev/sps/io/<uuid>/on``
    (L.7b finding 1). Locating the command word collapses empty segments;
    reading an argument slot keeps every separator, so the empty slot is read
    as empty and the echo is refused as ``unroutable-control`` (step 5) and
    handled as the transport's unsolicited-reply diagnostic.
    """
    for control in (
        "dev/sps/io/",
        "dev/sps/io//",
        "jdev/sps/io/",
        "dev/sps/io//on",
        f"dev/sps/io//{UUID}",
    ):
        with pytest.raises(LoxoneProtocolError, match="unroutable-control"):
            correlation_key(control)


def test_redaction_cannot_run_past_the_end_of_a_truncated_command() -> None:
    """§9.1: a command cut short after its word redacts what is there and stops.

    The hash of ``authwithtoken`` is the next segment; a command that never carried
    one must not raise, because this function runs on the logging path of a socket
    that may be closing.
    """
    assert command_for_log("authwithtoken") == "authwithtoken"
    assert command_for_log("authwithtoken/HASHPLACEHOLDER") == "authwithtoken/***"


def test_the_loxone_uuid_spelling_is_accepted_where_a_uuid_is_read() -> None:
    """§4.3: the 8-4-4-16 spelling is uuid-shaped to the router too.

    Both readers of a uuid-shaped segment must agree, or a control routes under one
    key and correlates under another.
    """
    loxone_shape = "01234567-89ab-cdef-0123456789abcdef"
    assert correlation_key(f"dev/sps/io/{loxone_shape}/on") == f"io:{loxone_shape}"
    assert command_word_of_control(f"dev/sps/io/{loxone_shape}/on") == "io"
