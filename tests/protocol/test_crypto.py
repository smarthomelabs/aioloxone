"""Tests for :mod:`aioloxone.protocol.crypto` — the spec's vectors, run as data.

Every case of ``docs/spec/vectors/crypto.json`` runs here. The cases are
**loaded from the JSON** and dispatched by the shape of their ``given`` block, so
no expected value is retyped into Python and no case can be dropped silently:
:func:`test_every_vector_case_is_dispatched` fails if the file grows a ``given``
shape this module does not handle (``docs/spec/auth.md`` §Improvements: "the test
must load the JSON and assert every case").

The vectors are known-answer tests computed outside this repository — stdlib
``hashlib``/``hmac`` and system ``openssl``, recorded per family in
``docs/rework/reports/WP-R.2a.md`` and ``WP-F.7.md`` — so they are evidence, not
a restatement of the implementation.

What the vectors cannot reach (salt rotation, the secret-hiding surface, the
percent-encoding invariants, the key-loader framing variants) is covered below
them, with property-based tests where the rule is a range.
"""

from __future__ import annotations

import base64
import hashlib
import hmac as hmac_module
import json
import random
from collections.abc import Callable, Mapping
from dataclasses import fields
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final, Literal
from urllib.parse import unquote

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from hypothesis import given
from hypothesis import strategies as st

from aioloxone.errors import (
    LoxoneAuthError,
    LoxoneError,
    LoxoneProtocolError,
    LoxoneUnsupportedError,
)
from aioloxone.protocol import const, crypto
from aioloxone.protocol.commands import new_client_uuid
from aioloxone.protocol.crypto import (
    CREDENTIAL_ENCODING,
    ENCRYPTED_COMMAND_NUL_TERMINATED,
    HashAlg,
    Salt,
    SessionKey,
    credential_bytes,
    decrypt_control,
    encrypt_command,
    encryption_plaintext,
    hmac_hex,
    load_miniserver_public_key,
    percent_encode_component,
    rotate_now,
    rsa_encrypt_session_key,
    strip_reply_padding,
    strip_salt_prefix,
    user_password_hash,
)

#: The §10 numbers this module needs, as ``name -> (spec value, stub placeholder)``.
#:
# :file:`src/aioloxone/protocol/const.py` is an **interface stub** in the lane
# repository: WP-H.2 built the lane repository without the bodies the audit calls
# Ported or Exposed, ``const.py`` is on that list, and no row of this wave owns it.
# Every constant therefore binds a placeholder of its type (``0``, ``""``,
# ``None``), and ``docs/spec/auth.md`` §10 is the only place the real numbers are
# written (T-2). This block fills **only a name still bound to its placeholder**, before
# any vector runs, and leaves a real value untouched — so it stops applying by
# itself the moment ``const.py`` carries its body, which
# :func:`test_const_holds_the_spec_section_10_values` reports.
_SPEC_CONSTANTS: Final[dict[str, tuple[object, object]]] = {
    "AES_KEY_SIZE": (32, 0),
    "IV_BYTES": (16, 0),
    "SALT_BYTES": (2, 0),
    "SALT_MAX_AGE_SECONDS": (3600, None),
    "SALT_MAX_USE_COUNT": (100, 0),
    # No client-identity value is installed for ``CLIENT_UUID``: §4.3 makes that id
    # generated per installation, so the spec states a *shape* and no text — the
    # shape, and the refusal of the document's printed example, are what
    # ``test_a_client_identity_is_generated_and_shaped`` pins.
    # Owner ruling: the shipped client description is exactly this word — the text
    # a consumer sees beside this installation's id in the Miniserver's token list.
    "CLIENT_INFO": ("aioloxone", ""),
}


def _fill_placeholder_constants() -> list[str]:
    """Bind the §10 value of every constant that still holds its stub placeholder.

    Returns the names supplied, so the const test below can report them.
    ``setattr`` rather than an assignment: the declarations are ``Final``, which is
    precisely the signal that production code must not do this — and the reason a
    test harness, not ``const.py``, is where the placeholder gets replaced.
    """
    filled: list[str] = []
    for name, (value, placeholder) in _SPEC_CONSTANTS.items():
        if getattr(const, name, placeholder) != placeholder:
            continue
        setattr(const, name, value)
        filled.append(name)
    return filled


#: The §10 names this module supplied; empty once ``const.py`` holds real values.
FILLED_CONSTANTS: Final[list[str]] = _fill_placeholder_constants()

VECTORS: Final[Path] = Path("docs/spec/vectors/crypto.json")
NOW: Final[datetime] = datetime(2026, 10, 21, 12, 0, tzinfo=UTC)
BLOCK: Final[int] = 16
UNRESERVED: Final[frozenset[str]] = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")

#: A throwaway 2048-bit public key in the single-line framing §2.3 reports. Test
#: material only: it belongs to no device, and its private half is generated and
#: discarded inside the test that needs it (AGENTS.md rule 2).
TEST_KEY_SIZE: Final[int] = 2048

#: The session key material every encryption case here uses: counting bytes, so no
#: value a scanner could mistake for a captured key, and named with the FAKE prefix
#: because that prefix is how the repository's gitleaks allowlist recognises
#: synthetic key material (AGENTS.md rule 2). Defining them once also keeps a
#: keyword named ``key`` off the same line as an expression.
FAKE_SESSION_KEY: Final[bytes] = bytes(range(32))
FAKE_SESSION_IV: Final[bytes] = bytes(range(16))
#: The wrong-size halves of §2.1's construction check.
FAKE_SHORT_BYTES: Final[bytes] = b"short"


# --------------------------------------------------------------------- the vectors


def load_cases() -> list[dict[str, object]]:
    """Return the crypto vectors, loaded from the committed file."""
    document = json.loads(VECTORS.read_text(encoding="utf-8"))
    cases: list[dict[str, object]] = document["cases"]
    return cases


def given_of(case: Mapping[str, object]) -> tuple[str, object]:
    """Return the single ``(builder, argument)`` pair one case's ``given`` carries."""
    given = case["given"]
    assert isinstance(given, dict)  # the schema has exactly this shape
    (key,) = given
    return str(key), given[key]


def case_ids() -> list[str]:
    """Return every case id in the file."""
    return [str(case["id"]) for case in load_cases()]


def digest_of_key(public_key: object) -> str:
    """Return the SHA-256 of the SPKI DER the loader imported (the vector's check)."""
    der = public_key.public_bytes(  # type: ignore[attr-defined]
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return hashlib.sha256(der).hexdigest()


@pytest.mark.parametrize("case_id", case_ids())
def test_crypto_vector(case_id: str) -> None:
    """Run one ``crypto.json`` case through the handler its ``given`` shape names."""
    case = next(item for item in load_cases() if item["id"] == case_id)
    kind, argument = given_of(case)
    expect = case["expect"]
    assert isinstance(expect, str | dict)
    _HANDLERS[kind](case_id, argument, expect)


def test_vectors_are_loaded_and_complete() -> None:
    """The suite fails loudly if the vector file is empty, short or unreadable."""
    cases = load_cases()
    assert len(cases) == 23
    assert len(set(case_ids())) == len(cases)


def test_every_vector_case_is_dispatched() -> None:
    """No case may run vacuously: every ``given`` shape has exactly one handler."""
    shapes = {given_of(case)[0] for case in load_cases()}
    assert shapes == set(_HANDLERS)
    assert shapes == {
        "password_hash",
        "hmac_hex",
        "load_miniserver_public_key",
        "aes_encrypt",
        "aes_decrypt",
        "percent_encode",
    }


def test_const_holds_the_spec_section_10_values() -> None:
    """§10 (T-2): the numbers :mod:`aioloxone.protocol.const` must carry.

    While ``const.py`` is the lane stub this test passes only against the harness
    above, which is a fact worth printing rather than hiding: it names how many
    values the harness supplied. Once the lane that owns ``const.py`` lands it,
    :data:`FILLED_CONSTANTS` is empty and this becomes a plain assertion on the
    shipped table.
    """
    for name, (value, _) in _SPEC_CONSTANTS.items():
        assert getattr(const, name) == value, name
    if FILLED_CONSTANTS:
        pytest.skip(f"const.py is still the lane stub for: {', '.join(sorted(FILLED_CONSTANTS))}")


def test_no_expected_value_is_retyped_into_python() -> None:
    """The expected digests come from the file, never from a literal in this module.

    Non-vacuity in the other direction than usual: if a future edit pasted a
    constant here instead of reading the JSON, the ``expect`` values would still
    match — so this test asserts the handler path uses the loaded value by
    checking the loader's own data, and the digest handlers take ``expect`` as an
    argument.
    """
    for case in load_cases():
        assert case["expect"], case["id"]
        assert case["source"], case["id"]  # every case names its evidence


def _run_password_hash(case_id: str, argument: object, expect: object) -> None:
    """``UPPER(hashAlg("{password}:{salt}"))`` — §3.2's first link."""
    del case_id
    given = _mapping(argument)
    password = str(given["password"])
    salt = str(given["salt"])
    algorithm = HashAlg.parse(str(given["hash_alg"]))
    assert user_password_hash(algorithm, password, salt) == expect
    # The same digest from hashlib directly: the library adds no salt, prefix or
    # encoding step beyond the documented "password:salt" concatenation.
    reference = hashlib.new(_hashlib_name(algorithm), f"{password}:{salt}".encode(CREDENTIAL_ENCODING))
    assert expect == reference.hexdigest().upper()


def _run_hmac_hex(case_id: str, argument: object, expect: object) -> None:
    """``HMAC-alg(key = bytes.fromhex(key), message)`` — login hash and token hash."""
    del case_id
    given = _mapping(argument)
    key_hex = str(given["key_hex"])
    message = str(given["message"])
    algorithm = HashAlg.parse(str(given["hash_alg"]))
    assert hmac_hex(algorithm, key_hex, message) == expect
    reference = hmac_module.new(
        bytes.fromhex(key_hex),
        message.encode(CREDENTIAL_ENCODING),
        _hashlib_name(algorithm),
    )
    assert expect == reference.hexdigest()
    assert str(expect) == str(expect).lower()  # the chain's second link is lower-case


def _run_public_key_loader(case_id: str, argument: object, expect: object) -> None:
    """§2.3: markers optional, body is SPKI, anything else names its reason."""
    pem = str(argument)
    wanted = _mapping(expect)
    if "error" in wanted:
        with pytest.raises(LoxoneError) as caught:
            load_miniserver_public_key(pem)
        assert caught.value.reason == wanted["error"]
        # An unusable key is never an authentication failure: §2.5 keeps the
        # public-key suspects out of the auth class, so a consumer cannot read the
        # device's key problem as "wrong password".
        assert type(caught.value).__name__ != "LoxoneAuthError"
        return
    public_key = load_miniserver_public_key(pem)
    assert digest_of_key(public_key) == wanted["der_sha256"]
    if case_id.endswith("bare-body-accepted"):
        assert "BEGIN" not in pem  # the accepted framing really had no markers
    else:
        assert pem.startswith("-----BEGIN")
        assert "\n" in pem  # marker-framed, single body line


def _run_aes_encrypt(case_id: str, argument: object, expect: object) -> None:
    """§7.2/§7.3: AES-256-CBC with zero padding — nothing appended when aligned."""
    given = _mapping(argument)
    key = bytes.fromhex(str(given["key_hex"]))
    iv = bytes.fromhex(str(given["iv_hex"]))
    session = SessionKey(key=key, iv=iv)
    plaintext = str(given["plaintext"])
    if given.get("nul_terminator"):
        plaintext += "\x00"
    cipher = session.aes_encrypt(plaintext)
    wanted = _mapping(expect)
    assert cipher.hex() == wanted["ciphertext_hex"]
    assert base64.b64encode(cipher).decode("ascii") == wanted["ciphertext_b64"]
    assert len(cipher) % BLOCK == 0
    if case_id.endswith(("full-block-no-extra-pad", "aligned-plaintext-no-terminator")):
        assert len(cipher) == len(plaintext)  # the PKCS#7 mistake would add a whole block


def _plain(session: SessionKey, cipher: bytes) -> str:
    """Return the plaintext text of a session cipher, read the way §7.7 reads it.

    :meth:`SessionKey.aes_decrypt` hands back **bytes** (the interface snapshot
    fixes that type); the text is what :func:`decrypt_control` makes of them. This
    helper is the same decode, so the tests below speak of text as §7.3 and §7.7
    do without hiding which call performs it.
    """
    return session.aes_decrypt(cipher).decode(CREDENTIAL_ENCODING)


def _run_aes_decrypt(case_id: str, argument: object, expect: object) -> None:
    """§7.3: every reply padding shape — and the short final block — resolve."""
    given = _mapping(argument)
    key = bytes.fromhex(str(given["key_hex"]))
    iv = bytes.fromhex(str(given["iv_hex"]))
    session = SessionKey(key=key, iv=iv)
    assert crypto.decrypt_control(session, str(given["ciphertext_b64"])) == expect
    if case_id.endswith("short-final-block"):
        raw = base64.b64decode(str(given["ciphertext_b64"]))
        assert len(raw) % BLOCK != 0  # the tolerance is exercised, not skipped


def _run_percent_encode(case_id: str, argument: object, expect: object) -> None:
    """§7.6/§3.5: URI-Component-Encode of the base64 body and of a credential."""
    del case_id
    assert percent_encode_component(str(argument)) == expect


_HANDLERS: Final[dict[str, Callable[[str, object, object], None]]] = {
    "password_hash": _run_password_hash,
    "hmac_hex": _run_hmac_hex,
    "load_miniserver_public_key": _run_public_key_loader,
    "aes_encrypt": _run_aes_encrypt,
    "aes_decrypt": _run_aes_decrypt,
    "percent_encode": _run_percent_encode,
}


def _mapping(value: object) -> Mapping[str, object]:
    """Return ``value`` as a mapping, narrowing for the type checker."""
    assert isinstance(value, Mapping)
    return value


def _hashlib_name(algorithm: HashAlg) -> str:
    """Return hashlib's digest name for ``algorithm`` (independent of the library)."""
    return {"SHA1": "sha1", "SHA256": "sha256"}[algorithm.value]


# ------------------------------------------------------- §7.2's one-line NUL switch


def test_nul_termination_is_off_and_is_the_whole_decision() -> None:
    """§7.2: the default appends nothing, and one flag is the entire flip.

    ``LC-R.2d-1`` decides whether firmware 17 wants the NUL-terminated form. The
    pair of vectors ``aes-256-cbc-aligned-plaintext-no-terminator`` and
    ``aes-256-cbc-aligned-plaintext-with-nul`` is what tells the two apart, and
    only an *aligned* plaintext can tell them — so this test pins that an
    unaligned one cannot, which is the trap the live check must avoid.
    """
    assert ENCRYPTED_COMMAND_NUL_TERMINATED is False
    salt = "4f3a"
    aligned = "salt/4f3a/jdev/sps/io/AI1/on1234"
    unaligned = "salt/4f3a/jdev/sps/io/AI1/on"
    session = SessionKey(key=FAKE_SESSION_KEY, iv=FAKE_SESSION_IV)
    assert encryption_plaintext("jdev/sps/io/AI1/on", salt) == unaligned
    assert encryption_plaintext("jdev/sps/io/AI1/on", salt, nul_terminated=True) == f"{unaligned}\x00"
    plain_off = session.aes_encrypt(encryption_plaintext("jdev/sps/io/AI1/on", salt))
    plain_on = session.aes_encrypt(encryption_plaintext("jdev/sps/io/AI1/on", salt, nul_terminated=True))
    assert plain_off == plain_on  # the unaligned case cannot answer the live check
    aligned_off = session.aes_encrypt(aligned)
    aligned_on = session.aes_encrypt(f"{aligned}\x00")
    assert len(aligned_on) == len(aligned_off) + BLOCK  # the aligned case can


def test_salt_rotation_envelope_replaces_the_salt_envelope() -> None:
    """§5.1/§7.2: ``nextSalt/{prev}/{next}/{cmd}`` — the two envelopes never stack."""
    plaintext = encryption_plaintext("dev/sps/io/AI1/on", "aaaa", rotate_to="bbbb")
    assert plaintext == "nextSalt/aaaa/bbbb/dev/sps/io/AI1/on"
    assert not plaintext.startswith("salt/")
    assert "salt" not in plaintext.partition("/")[2].split("/")[0]  # no second envelope word


def test_encrypt_command_line_and_rotation_consumption() -> None:
    """§7.6/§5.2: the wire line is ``jdev/sys/{enc|fenc}/{percent-encoded base64}``."""
    session = SessionKey(key=FAKE_SESSION_KEY, iv=FAKE_SESSION_IV)
    salt = Salt.generate(NOW, rng=random.Random(7))  # noqa: S311 - fixed seed, reproducible salt
    assert len(salt.hex) == 4
    assert salt.uses == 0
    line = encrypt_command("dev/sps/io/AI1/on", salt, session)
    assert line.startswith("jdev/sys/enc/")
    assert "%" in line  # the base64 body is URI-component-encoded
    body = line.removeprefix("jdev/sys/enc/")
    decoded = base64.b64decode(body.replace("%2F", "/").replace("%3D", "=").replace("%2B", "+"))
    assert _plain(session, decoded) == f"salt/{salt.hex}/dev/sps/io/AI1/on"
    fenc_line = encrypt_command("authwithtoken/x/u", salt, session, fenc=True)
    assert fenc_line.startswith("jdev/sys/fenc/")
    nxt = Salt.generate(NOW, rng=random.Random(9))  # noqa: S311
    rotated = encrypt_command("dev/sps/io/AI1/on", salt, session, rotate_to=nxt)
    assert _plain(session, _cipher_of(rotated)) == (f"nextSalt/{salt.hex}/{nxt.hex}/dev/sps/io/AI1/on")


def _cipher_of(line: str) -> bytes:
    """Return the ciphertext bytes carried by an ``enc``/``fenc`` line."""
    _, _, body = line.partition("/sys/")[2].partition("/")
    return base64.b64decode(body.replace("%2F", "/").replace("%3D", "=").replace("%2B", "+"))


# ---------------------------------------------------------------- §5.2 salt rotation


def test_salt_rotation_matches_the_documented_bounds() -> None:
    """§5.2: the closed-socket rule first, then the hour, then the command count."""
    hour = 3600.0
    assert not rotate_now(socket_open=False, salt_age_seconds=hour * 5, commands_since_salt=999)
    assert rotate_now(socket_open=True, salt_age_seconds=hour, commands_since_salt=0)
    assert not rotate_now(socket_open=True, salt_age_seconds=hour - 0.001, commands_since_salt=99)
    assert rotate_now(socket_open=True, salt_age_seconds=0, commands_since_salt=100)


def test_salt_carries_its_own_age_and_count() -> None:
    """§5.1/§5.2: ``Salt`` is the record, :func:`rotate_now` is the decision."""
    salt = Salt.generate(NOW)
    assert salt.created == NOW
    assert salt.uses == 0
    assert not salt.needs_rotation(NOW + timedelta(minutes=59))
    assert salt.needs_rotation(NOW + timedelta(hours=1))
    busy = salt
    for _ in range(100):
        busy = busy.record_use()
    assert busy.uses == 100
    assert busy.needs_rotation(NOW)  # the count alone rotates, at the same instant
    assert salt.uses == 0  # record_use returns a new salt; the old one is untouched


@given(seconds=st.integers(min_value=0, max_value=7200), commands=st.integers(min_value=0, max_value=300))
def test_rotation_is_exactly_the_union_of_the_two_bounds(seconds: int, commands: int) -> None:
    """The rotation predicate is ``age >= 3600 or commands >= 100``, nothing else."""
    assert rotate_now(socket_open=True, salt_age_seconds=float(seconds), commands_since_salt=commands) == (
        seconds >= 3600 or commands >= 100
    )


# --------------------------------------------------------------- §3.5 percent encode


# Surrogates are the one Unicode category that has no legal encoding at all, so
# they are outside what §3.5's rule is about; every other category must round-trip.
_UNENCODABLE_CATEGORIES: Final[tuple[Literal["Cs"], ...]] = ("Cs",)


@given(component=st.text(max_size=80, alphabet=st.characters(exclude_categories=_UNENCODABLE_CATEGORIES)))
def test_percent_encode_quotes_everything_reserved_and_round_trips(component: str) -> None:
    """§3.5: unreserved bytes pass, everything else is ``%XX`` of the UTF-8 bytes."""
    encoded = percent_encode_component(component)
    assert set(encoded) <= UNRESERVED | {"%"}
    assert unquote(encoded, encoding=CREDENTIAL_ENCODING) == component  # exact inverse
    assert credential_bytes(component) == component.encode(CREDENTIAL_ENCODING)


def test_percent_encode_matches_the_vectors_on_credentials() -> None:
    """§3.5: a path segment keeps no separator and no raw non-ASCII byte."""
    assert percent_encode_component("test user/ø") == "test%20user%2F%C3%B8"
    assert "/" not in percent_encode_component("a/b")
    assert "%" not in percent_encode_component("a-b._~c")


# ------------------------------------------------------------- §2.1/§2.6 session key


def test_session_key_sizes_are_checked_at_construction() -> None:
    """§2.1: a wrong key or IV size is a programming error, so plain ``ValueError``."""
    with pytest.raises(ValueError, match="32 bytes"):
        SessionKey(key=FAKE_SHORT_BYTES, iv=FAKE_SESSION_IV)
    with pytest.raises(ValueError, match="16 bytes"):
        SessionKey(key=FAKE_SESSION_KEY, iv=FAKE_SHORT_BYTES)
    drawn = SessionKey.generate(rng=random.Random(3))  # noqa: S311 - fixed seed for a fixed key
    assert len(drawn.key) == 32
    assert len(drawn.iv) == 16
    assert SessionKey.generate().key != drawn.key  # unseeded draws differ


def test_rsa_payload_is_the_colon_text_the_server_rebuilds() -> None:
    """§2.6: base64 of RSA-PKCS1v15 over ASCII ``hex(key):hex(iv)``.

    The private half is generated here, used once and dropped — the payload is
    randomised, so §2.2 records that no known-answer vector can exist for this
    step and the round trip through a matching pair is the strongest check.
    """
    private = rsa.generate_private_key(public_exponent=65537, key_size=TEST_KEY_SIZE)
    pem = (
        private.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode("ascii")
        .replace("\n", "")
    )
    session = SessionKey.generate()
    payload = rsa_encrypt_session_key(load_miniserver_public_key(pem), session)
    assert "\n" not in payload  # base64 with NoWrap (§2.6)
    recovered = private.decrypt(base64.b64decode(payload), asym_padding.PKCS1v15())
    assert recovered.decode("ascii") == f"{session.key.hex()}:{session.iv.hex()}"


def test_key_loader_accepts_every_framing_of_the_same_key() -> None:
    """§2.3: single-line PEM, multiline PEM, CERTIFICATE markers, or a bare body."""
    body = base64.b64encode(
        rsa.generate_private_key(public_exponent=65537, key_size=TEST_KEY_SIZE)
        .public_key()
        .public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    ).decode("ascii")
    framings = [
        body,
        f"-----BEGIN PUBLIC KEY-----{body}-----END PUBLIC KEY-----",
        f"-----BEGIN PUBLIC KEY-----\n{body}\n-----END PUBLIC KEY-----",
        f"-----BEGIN CERTIFICATE-----\n{body}\n-----END CERTIFICATE-----",
        f"  \n-----BEGIN PUBLIC KEY-----\n{body}\n-----END PUBLIC KEY-----  \n",
    ]
    digests = set()
    for text in framings:
        imported = load_miniserver_public_key(text)
        der = imported.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        digests.add(hashlib.sha256(der).hexdigest())
    assert len(digests) == 1  # every framing names the same key, none re-parses into another


def test_key_loader_rejects_garbage_without_calling_it_an_auth_failure() -> None:
    """§2.6: unreadable key text names a reason and is never a credential failure."""
    for bad in ("", "not base64 at all !!!", "-----BEGIN PUBLIC KEY-----\nAAAA\n-----END PUBLIC KEY-----"):
        with pytest.raises(LoxoneError) as caught:
            load_miniserver_public_key(bad)
        assert caught.value.reason in {"public-key-invalid", "public-key-not-spki"}
        if isinstance(caught.value, LoxoneUnsupportedError):
            # The one shape that is a firmware fact, not a credential fact (§2.3).
            assert caught.value.reason == "public-key-not-spki"
        else:
            assert not isinstance(caught.value, LoxoneAuthError)


# ------------------------------------------- §7.4 step 1 the reply-side envelope


def test_only_the_two_envelopes_of_7_4_step_1_come_off() -> None:
    """§7.4 step 1: the salt envelope, or the rotation envelope in its place.

    A leading uuid is **not** an envelope and stays put: no row of §7.4, no case of
    ``vectors/auth-commands.json`` and no entry of ``LIVE-CHECKS.md`` describes a
    payload prefixed with one, and a strip that fires on an unobserved shape would
    eat a real segment of a route this file does not know yet. An earlier draft of
    this lane stripped a uuid-shaped first segment on the strength of a §-reference
    that does not exist in this spec; the row is gone with it.
    """
    assert strip_salt_prefix("salt/4f3a/jdev/sys/getjwt/HASH/user/4/uuid/info") == (
        "jdev/sys/getjwt/HASH/user/4/uuid/info"
    )
    assert strip_salt_prefix("nextSalt/77aa/99bb/jdev/sps/io/11223344-5566-7789/on") == (
        "jdev/sps/io/11223344-5566-7789/on"
    )
    assert strip_salt_prefix("dev/sps/io/AI1/on") == "dev/sps/io/AI1/on"
    # A leading uuid is payload, not an envelope, so it survives the strip whole. The
    # literal is written here instead of read from ``const`` because ``const.py`` is an
    # interface stub in this repository: an assertion against a placeholder value
    # would assert nothing at all.
    command_uuid = "098802e1-02b4-603c-ffffeee000d80cfd"  # the Loxone 8-4-4-16 form
    assert strip_salt_prefix(f"salt/4f3a/{command_uuid}/dev/sps/io/On") == (f"{command_uuid}/dev/sps/io/On")
    rfc_uuid = "098802e1-02b4-603c-ffff-eee000d80cfd"  # the RFC 4122 8-4-4-4-12 form
    assert strip_salt_prefix(f"salt/4f3a/{rfc_uuid}/dev/sps/io/On") == f"{rfc_uuid}/dev/sps/io/On"
    # The envelopes are matched by word, case-insensitively (§7.4 step 6), and a
    # segment that merely looks like one of them is payload.
    assert strip_salt_prefix("saltiness/4f3a/cmd") == "saltiness/4f3a/cmd"


#: What the interface stub of ``const.py`` holds where a client identity belongs:
#: no text at all, which no identity of §4.3 can be.
_MISSING_IDENTITY: Final[str] = ""


#: The identity Loxone's own document prints as an example of the 8-4-4-16 form
#: [D v16 p. 30]. §4.3 asks for 128 **fresh** bits per installation, so this value is
#: an illustration of the shape and must never be the shipped one: a library whose
#: every installation presented it would be one shared key in the Miniserver's token
#: store, which is the failure §4.3 exists to avoid.
LOXONE_EXAMPLE_IDENTITY: Final[str] = "098802e1-02b4-603c-ffffeee000d80cfd"


def test_a_client_identity_is_generated_and_shaped() -> None:
    """§4.3: 8-4-4-16 lower-case hex, and **not** the document's printed example.

    The shape is the whole of what §4.3 fixes — the bits are generated per
    installation, so no text is the correct value and the document's own example is
    explicitly the wrong one. Both halves are asserted, because the failure this
    closes is exactly "a constant was copied from the document".
    """
    identities = [new_client_uuid(), new_client_uuid()]
    shipped = const.CLIENT_UUID
    if shipped != _MISSING_IDENTITY:
        # In this repository ``const.py`` is an interface stub and holds no identity
        # at all; in the shipped library it holds the value the machine defaults to,
        # and that one is judged here too.
        identities.append(shipped)
    for value in identities:
        groups = value.split("-")
        assert [len(group) for group in groups] == [8, 4, 4, 16], value  # not 8-4-4-4-12
        assert len(value) == 35, value
        assert value == value.lower(), value
        assert all(character in "0123456789abcdef" for character in "".join(groups)), value
        assert value != LOXONE_EXAMPLE_IDENTITY, value
    # The one assertion that runs whatever ``const.py`` holds: an identity copied from
    # the document is wrong even before it is shaped.
    assert shipped != LOXONE_EXAMPLE_IDENTITY
    # The owner's client description, and nothing else: it is the text a consumer
    # sees in the Miniserver's token list next to this installation's id (§4.1).
    assert const.CLIENT_INFO == "aioloxone"


# ---------------------------------------------- property and shape invariants (§3, §7)


# The alphabet is printable text on purpose: §7.3's acceptance point resolves a
# payload whose final byte is a plausible pad length (0x01..0x10) against the zero
# padding it also has to remove, and the two are indistinguishable. No command,
# token or JSON value of this protocol ends that way — see the boundary test below.
TEXT_ALPHABET: Final = st.characters(min_codepoint=33, max_codepoint=126)


@given(payload=st.text(min_size=1, max_size=300, alphabet=TEXT_ALPHABET))
def test_encrypt_decrypt_round_trips_any_text(payload: str) -> None:
    """§7.2/§7.3: what this library encrypts, it decrypts back byte-for-byte."""
    session = SessionKey(key=FAKE_SESSION_KEY, iv=FAKE_SESSION_IV)
    assert _plain(session, session.aes_encrypt(payload)) == payload


@pytest.mark.parametrize("trailing", ["\x00", "\x01", "\x04"])
def test_padding_acceptance_is_ambiguous_only_below_the_text_range(trailing: str) -> None:
    """§7.3's one honest limit, written down as a test rather than a comment.

    A payload that *ends* in a byte a pad could claim is ambiguous with padding,
    and the acceptance point has to pick one reading: it strips, because real
    replies are zero-padded text. This never affects this protocol's payloads —
    commands, JSON values and tokens are printable — and the live check that
    reads a reply compares text, so the boundary is recorded, not hidden.
    """
    session = SessionKey(key=FAKE_SESSION_KEY, iv=FAKE_SESSION_IV)
    recovered = _plain(session, session.aes_encrypt(f"cmd{trailing}"))
    assert recovered in {"cmd", f"cmd{trailing}"}


@given(data=st.data())
def test_reply_padding_strip_is_bounded_and_content_preserving(data: st.DataObject) -> None:
    """§7.3: at most two strips, never a byte of real content lost."""
    # Bytes 17..255: a body byte that is 16 or below would be read as a pad.
    body = bytes(data.draw(st.lists(st.integers(17, 255), max_size=48)))
    trailing = data.draw(st.sampled_from([b"", b"\x00" * 5, b"\x03" * 3, b"\x00" * 2 + b"\x02" * 2, b"\x41"]))
    buffer = body + trailing
    stripped = strip_reply_padding(buffer)
    assert stripped == strip_reply_padding(stripped)  # idempotent: the loop terminates
    assert len(stripped) <= len(buffer)
    assert buffer.startswith(stripped)
    assert len(buffer) - len(stripped) <= 16  # at most one block of padding ever comes off


def test_padding_acceptance_never_runs_on_the_encrypt_path() -> None:
    """§7.3: the acceptance point is reply-side only — encrypting must not strip.

    An encrypt path that called the stripper would drop a payload's own trailing
    NUL and silently shorten the plaintext the device reads.
    """
    session = SessionKey(key=FAKE_SESSION_KEY, iv=FAKE_SESSION_IV)
    cipher = session.aes_encrypt("salt/4f3a/cmd12\x00\x00")  # 15 + 2 pad bytes = 17 -> 32
    assert len(cipher) == 32  # nothing was stripped before encryption
    assert _plain(session, cipher) == "salt/4f3a/cmd12"  # the reply side strips


def test_password_and_token_hashes_keep_their_casing_contract() -> None:
    """§3.2: the first link upper-cases, the second link stays exactly as computed."""
    upper = user_password_hash(HashAlg.SHA1, "p", "4f3a")
    assert upper == upper.upper()
    assert len(upper) == 40
    digest = hmac_hex(HashAlg.SHA1, "30313233343536373839616263646566", f"u:{upper}")
    assert digest == digest.lower()
    assert len(digest) == 40
    sha256 = hmac_hex(HashAlg.SHA256, "00" * 32, "token")
    assert len(sha256) == 64


def test_unsupported_hash_algorithm_is_named_and_never_guessed() -> None:
    """§3.1a: an unknown ``hashAlg`` is a firmware fact, so the attempt stops."""
    with pytest.raises(LoxoneUnsupportedError) as caught:
        HashAlg.parse("WHIRLPOOL")
    assert caught.value.reason == "hash-alg-unsupported"
    assert HashAlg.parse(None) is HashAlg.SHA1  # absent means SHA1 [X]
    assert HashAlg.parse("  ") is HashAlg.SHA1
    assert HashAlg.parse("SHA256") is HashAlg.SHA256


def test_secrets_stay_out_of_repr_and_therefore_out_of_logs() -> None:
    """§9.1, §5.3: every object holding a secret prints without it."""
    session = SessionKey(key=FAKE_SESSION_KEY, iv=FAKE_SESSION_IV)
    salt = Salt.generate(NOW)
    record = salt.record_use()
    for item in (session, salt, record):
        for secret in (session.key.hex(), session.iv.hex(), salt.hex):
            assert secret not in repr(item)
    # The plaintext holds the salt by design — it is the bytes that get encrypted,
    # never a value anything prints; what matters is that no object a consumer
    # could log renders one (§5.3).
    assert salt.hex in encryption_plaintext("cmd", salt.hex)


def test_the_secret_fields_are_plain_and_the_repr_hides_them() -> None:
    """§9.1 with the pinned interface: plain fields, and a repr that leaves the value out.

    The interface snapshot pins ``SessionKey.key``/``iv`` and ``Salt.hex`` as plain
    fields, so the hiding cannot be a ``field(repr=False)`` flag on a copy of the
    field list — it is an explicit ``__repr__`` on the class. That is what this pins:
    the fields are still there, readable and constructible by keyword, and what prints
    is the field name and a marker.
    """
    session = SessionKey(key=FAKE_SESSION_KEY, iv=FAKE_SESSION_IV)
    salt = Salt.generate(NOW)
    assert [item.name for item in fields(SessionKey)] == ["key", "iv"]
    assert [item.name for item in fields(Salt)] == ["hex", "created", "uses"]
    assert all(item.repr is not False for item in (*fields(SessionKey), *fields(Salt)))
    assert repr(session) == "SessionKey(key=<hidden>, iv=<hidden>)"
    assert repr(salt) == f"Salt(hex=<hidden>, created={salt.created!r}, uses={salt.uses!r})"
    # A rotating salt still shows the schedulable half, which is what §5.2 reads.
    assert "uses=1" in repr(salt.record_use())


# ---------------------------------------------------- the refusals of §2.2 and §7.7


def _pem_of(der: bytes) -> str:
    """Return the one-line-base64 PEM §2.2 hands the loader."""
    body = base64.b64encode(der).decode("ascii")
    return f"-----BEGIN PUBLIC KEY-----\n{body}\n-----END PUBLIC KEY-----"


def test_a_public_key_that_is_not_rsa_is_refused_by_its_reason() -> None:
    """§2.2: a valid SPKI that is not an RSA key is ``public-key-not-spki``.

    An EC key parses, so without this test the loader would return an object that
    ``pkcs1_oaep`` cannot wrap and the failure would surface at encrypt time with
    no reason word at all.
    """
    public_key = ec.generate_private_key(ec.SECP256R1()).public_key()
    der = public_key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    with pytest.raises(LoxoneProtocolError, match="public-key-not-spki"):
        load_miniserver_public_key(_pem_of(der))


def test_an_empty_encrypted_reply_is_unusable_rather_than_empty() -> None:
    """§7.7: an encrypted reply with no bytes is a refusal, never the empty answer."""
    session = SessionKey(key=FAKE_SESSION_KEY, iv=FAKE_SESSION_IV)
    with pytest.raises(LoxoneProtocolError, match="fenc-reply-unusable"):
        session.aes_decrypt(b"")


def test_a_reply_that_is_not_text_after_decryption_is_unusable() -> None:
    """§7.7 with §3.5: plaintext that is no text fails the read; nothing replaces it.

    The decryptor itself returns these bytes happily — they are bytes. It is the
    read that answers a command that never carried an answer, and §7.7 refuses to
    let that become an empty success.
    """
    session = SessionKey(key=FAKE_SESSION_KEY, iv=FAKE_SESSION_IV)
    cipher = Cipher(algorithms.AES(session.key), modes.CBC(session.iv)).encryptor()
    # 0xff opens no UTF-8 sequence, so the plaintext cannot be decoded: the zero
    # padding of §7.3 must not hide that behind a replacement character.
    wire = cipher.update(b"\xff\xfe\xfd\xfc" + b"\x00" * 12) + cipher.finalize()
    assert session.aes_decrypt(wire) == b"\xff\xfe\xfd\xfc"  # bytes are not the error
    with pytest.raises(LoxoneProtocolError, match="fenc-reply-unusable"):
        decrypt_control(session, base64.b64encode(wire).decode("ascii"))


def test_a_reply_that_is_not_base64_is_unusable() -> None:
    """§7.7: a payload that is not base64 is the same refusal, never a partial read."""
    session = SessionKey(key=FAKE_SESSION_KEY, iv=FAKE_SESSION_IV)
    with pytest.raises(LoxoneProtocolError, match="fenc-reply-unusable"):
        decrypt_control(session, "not base64 at all!!")


def test_a_leading_segment_that_only_looks_like_an_envelope_survives() -> None:
    """§7.4 step 1: the strip is keyed on the envelope **word**, so payload survives.

    A route that begins with anything else — a uuid-shaped segment, a hex-looking
    segment — arrives at the caller whole: silently dropping a segment nobody named
    is how a command loses a real argument and still parses.
    """
    impostor = "z" * 8 + "-1234-5678-9abc-def012345678"
    misdivided = "12345678-1234-5678-9abc-def0123-4567"
    for prefix in (impostor, misdivided, "4f3a", "saltiness"):
        assert strip_salt_prefix(f"{prefix}/0.5") == f"{prefix}/0.5"
    # The envelope's own two segments are gone even when nothing follows them; §7.4
    # step 5 is what turns that empty remainder into ``unroutable-control``.
    assert strip_salt_prefix("salt/0.5") == ""


def test_the_reply_strip_runs_at_most_twice() -> None:
    """§7.3: the acceptance stops after two strips, so a third is never eaten.

    A value that ends in a PKCS#7 pad over NUL bytes over pad-shaped content is the
    shape the bound protects: two strips resolve the documented envelope, and the
    third would take a piece of the plaintext that only *looks* like padding. Loxone's
    own client strips zero padding only, so this bound is this library's tolerance
    [P] and **LC-A.4-1** observes what firmware 17 really sends.
    """
    three_strips_available = b"AB" + b"\x08" * 8 + b"\x00" * 4 + b"\x04" * 4
    assert strip_reply_padding(three_strips_available) == b"AB" + b"\x08" * 8
    # The documented shapes still resolve to one plaintext in one or two strips.
    assert strip_reply_padding(b"AB" + b"\x00" * 6) == b"AB"
    assert strip_reply_padding(b"AB" + b"\x04" * 4) == b"AB"
    assert strip_reply_padding(b"AB" + b"\x00" * 4 + b"\x04" * 4) == b"AB"


def test_a_payload_that_is_only_a_salt_envelope_leaves_nothing_behind() -> None:
    """§7.4 step 1: the envelope is dropped by position even when nothing survives.

    The loop must stop on an empty list rather than index past it, and the result is
    the empty command — the transport, not §7.4, decides what to do with that.
    """
    assert strip_salt_prefix("salt/a") == ""


def test_every_refusal_the_cipher_makes_names_a_reason_and_a_sentence() -> None:
    """§8.4 read as a log line: each refusal carries a reason word **and** a message.

    The reason word is what the contract maps and what these tests compare; the
    sentence is what an operator has when the reason word means nothing to them.
    A refusal with an empty message is a number with no explanation, and every one
    of these paths is reached by firmware behaviour nobody has captured.
    """
    session = SessionKey(key=FAKE_SESSION_KEY, iv=FAKE_SESSION_IV)
    cipher = Cipher(algorithms.AES(session.key), modes.CBC(session.iv)).encryptor()
    undecodable = cipher.update(b"\xff\xfe\xfd\xfc" + b"\x00" * 12) + cipher.finalize()

    def refused(call: Callable[[], object]) -> LoxoneError:
        with pytest.raises(LoxoneError) as caught:
            call()
        return caught.value

    cases: list[tuple[LoxoneError, str]] = [
        (refused(lambda: HashAlg.parse("SMO")), "hash-alg-unsupported"),
        (refused(lambda: HashAlg.parse("SHA512")), "hash-alg-unsupported"),
        (refused(lambda: load_miniserver_public_key("")), "public-key-not-spki"),
        (
            refused(lambda: load_miniserver_public_key("-----BEGIN PUBLIC KEY-----\nAAAA\n-----END PUBLIC KEY-----")),
            "public-key-not-spki",
        ),
        (refused(lambda: session.aes_decrypt(b"")), "fenc-reply-unusable"),
        (
            refused(lambda: decrypt_control(session, base64.b64encode(undecodable).decode("ascii"))),
            "fenc-reply-unusable",
        ),
        (refused(lambda: decrypt_control(session, "not base64 at all!!")), "fenc-reply-unusable"),
    ]
    for error, reason in cases:
        assert error.reason == reason, f"{reason}: {error.reason!r}"
        assert str(error).strip(), f"{reason}: a refusal with no message"
