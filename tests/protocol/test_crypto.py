"""Crypto known-answer and behaviour tests (WP-A.4).

Known-answer vectors: HMAC/hash vectors ported from the fork's
``tests/test_cov_connection_token.py`` (its ``HEX_KEY`` setup — fake
values), and an AES ciphertext produced **once** with the fork's
pycryptodome code in ``PyLoxone/.venv`` (read-only) and pasted here, so
the ``cryptography`` implementation is proven byte-identical to the one
that worked on hardware. All key material is synthetic.
"""

from __future__ import annotations

import base64
import json
import random
import urllib.parse
from datetime import UTC, datetime, timedelta
from hashlib import sha1, sha256
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.padding import PKCS1v15
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from aioloxone.protocol.const import SALT_MAX_AGE_SECONDS, SALT_MAX_USE_COUNT
from aioloxone.protocol.crypto import (
    HashAlg,
    Salt,
    SessionKey,
    decrypt_control,
    encrypt_command,
    hmac_hex,
    load_miniserver_public_key,
    rsa_encrypt_session_key,
    strip_reply_padding,
    strip_salt_prefix,
    user_password_hash,
)

# --- synthetic key material (test values, not secrets) -----------------------
FAKE_KEY = "00112233445566778899aabbccddeeff"
FAKE_PW = "s3cr3t"  # the fork test-suite's fake secret
FAKE_SALT = "0011223344556677"
SESSION = SessionKey(key=bytes(range(32)), iv=bytes(range(16)))
NOW = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
ENVELOPE_SALT = Salt(hex="0123456789abcdef0123456789abcdef", created=NOW)

# Ciphertext of ``salt/{ENVELOPE_SALT}/jdev/sys/getjwt/hashvalue/adminuser/
# 4/098802e1-02b4-603c-ffffeee000d80cfd/aioloxone\0`` under SESSION, generated
# once in PyLoxone/.venv with pycryptodome AES-CBC over **explicit zero
# padding** (the protocol's "ZeroBytePadding", Communications v16 p. 26 [D];
# the fork itself padded PKCS#7 — pycryptodome's default — which worked only
# because the Miniserver terminates the text at the NUL byte [O]).
FORK_CIPHER_B64 = (
    "1S5LkjNh9cUt9AZ+557IM+2/ehCNFuMhZvvwM/QfHR3Zf4wgh3QSgcdblA/Q6zft"
    "Z0g5LVkvcGmyetiuin2p2MtLqVhn8nsPRAtV8Ga+0WVmxW7z8vhEJfw77FsZaFq4"
    "3suPTsIkB5prabJlx3lz57eEB096/IsTyxPcuhX2Qk0="
)
GETJWT_CMD = "jdev/sys/getjwt/hashvalue/adminuser/4/098802e1-02b4-603c-ffffeee000d80cfd/aioloxone"

# Reply-side oracle (REVIEW-A.4 finding 1): a *reply* body as the fork's
# _decrypt expects to find it on the wire — text + NUL terminator under
# PKCS#7 padding — encrypted once in PyLoxone/.venv with pycryptodome
# ``Padding.pad`` + AES-CBC (fork connection.py:749-765 [X]). Synthetic
# SESSION key/IV and the fake key/salt literals above; not secrets.
REPLY_JSON = (
    '{"LlType":"Web","Title":"jdev/sys/getkey2/admin",'
    '"Value":{"key":"00112233445566778899aabbccddeeff","salt":"0011223344556677","hashAlg":"SHA256"}}'
)
FORK_PKCS7_REPLY_B64 = (
    "1S5LkjNh9cUt9AZ+557IM+2/ehCNFuMhZvvwM/QfHR2wxwPgYyWPagSwzhxGpBIcdALwM1cRvCNG"
    "CIEw/2hFdcIousmqGeAD99fBc1gkxXUIGKb8tk6EIwNHA1NK0Jt2QpyL97vwIYtLsEcH2QdQPPQf"
    "7/u5ZchVGKjqp4LsZM26DiBLJk2mMxjS9UotWL+BmN39BrXL1NlBupV4HgSMu+xewwYkLJDFli3U"
    "nQNEXj0y0zy6an2pMgOEyAs0KlsR"
)


# --- hashing -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("alg", "digestmod", "expected"),
    [
        (HashAlg.SHA1, sha1, "3a08afe77e0e39ee15fd7a9ead31f21c27074570"),
        (HashAlg.SHA256, sha256, "87542d565c93b5526d09f48383aa63e5b4b3851a8841424356efa53a57b8f50b"),
    ],
)
def test_hash_credentials_follows_the_loxone_auth_protocol(alg: HashAlg, digestmod: Any, expected: str) -> None:
    """``HMAC(key, "user:UPPERHEX(H(password:userSalt))")`` — fork KAT port.

    Ported from the fork's ``test_hash_credentials_follows_the_loxone_auth_
    protocol``; the intermediate ``pwHash`` is derived here with hashlib so
    the composition is visible, and the final digests are the fork's pinned
    literals.
    """
    pw_hash = user_password_hash(alg, FAKE_PW, FAKE_SALT)
    assert pw_hash == pw_hash.upper()
    assert pw_hash == digestmod(f"{FAKE_PW}:{FAKE_SALT}".encode()).hexdigest().upper()
    assert hmac_hex(alg, FAKE_KEY, f"admin:{pw_hash}") == expected


def test_user_password_hash_is_upper_hex() -> None:
    """A lower-case pwHash fails the Miniserver's comparison — case pinned. [D]."""
    digest = sha1(f"{FAKE_PW}:{FAKE_SALT}".encode()).hexdigest()  # noqa: S324 - protocol mandates SHA1
    assert user_password_hash(HashAlg.SHA1, FAKE_PW, FAKE_SALT) == digest.upper()
    assert user_password_hash(HashAlg.SHA1, FAKE_PW, FAKE_SALT) != digest


def test_hmac_hex_keeps_the_hexdigest_case() -> None:
    """[D] "do not convert the result to upper or lower case"."""
    # fork KAT literal (test_refresh_token_command_legacy_firmware)
    assert hmac_hex(HashAlg.SHA1, FAKE_KEY, "TOKEN-1") == "b1ad4f235515e65a9f93b77f51cd299ffbe484a1"


def test_hmac_hex_sha256_vector() -> None:
    """Generated once with the fork's pycryptodome HMAC (see commit body)."""
    assert (
        hmac_hex(HashAlg.SHA256, FAKE_KEY, "TOKEN-1")
        == "43e75ec85c7314530623d4f70623ec730447e4d135683f7505ab64284dbe5494"
    )


def test_hmac_hex_rejects_non_hex_key_without_leaking_it() -> None:
    with pytest.raises(ValueError, match="hex") as excinfo:
        hmac_hex(HashAlg.SHA1, "not-hex!", "msg")
    assert "not-hex" not in str(excinfo.value)


def test_hash_alg_parse_defaults_missing_to_sha1_and_refuses_unknown() -> None:
    """Missing ``hashAlg`` means SHA1 [O, #498]; unknown values raise."""
    assert HashAlg.parse(None) is HashAlg.SHA1
    assert HashAlg.parse("sha256") is HashAlg.SHA256
    with pytest.raises(ValueError, match="unsupported"):
        HashAlg.parse("MD5")


# --- session key and RSA -------------------------------------------------------


def test_session_key_sizes_are_enforced() -> None:
    with pytest.raises(ValueError, match="AES key"):
        SessionKey(key=b"\x00" * 16, iv=bytes(range(16)))
    with pytest.raises(ValueError, match="IV"):
        SessionKey(key=bytes(range(32)), iv=b"\x00" * 8)


def test_session_key_repr_hides_material() -> None:
    text = repr(SESSION)
    assert "0001020304" not in text
    assert "***" in text


def test_session_key_generate_uses_injected_rng() -> None:
    key = SessionKey.generate(rng=random.Random(7))  # noqa: S311 - deterministic test seed, not crypto
    stream = random.Random(7)  # noqa: S311
    expected = SessionKey(key=stream.randbytes(32), iv=stream.randbytes(16))
    assert key == expected
    other = SessionKey.generate()  # SystemRandom default
    assert len(other.key) == 32
    assert len(other.iv) == 16


def _spki_pem(key_size: int = 1024) -> tuple[Any, str]:
    """A device-shaped PEM: CERTIFICATE markers around one-line SPKI base64 [O]."""
    private = rsa.generate_private_key(public_exponent=65537, key_size=key_size)
    der = private.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    pem = f"-----BEGIN CERTIFICATE-----\n{base64.b64encode(der).decode()}\n-----END CERTIFICATE-----"
    return private, pem


def test_load_miniserver_public_key_accepts_the_odd_pem() -> None:
    _, pem = _spki_pem()
    assert load_miniserver_public_key(pem).key_size == 1024


def test_load_miniserver_public_key_rejects_garbage() -> None:
    with pytest.raises(ValueError, match="base64"):
        load_miniserver_public_key("-----BEGIN CERTIFICATE-----\nnot base64 at all!!\n-----END CERTIFICATE-----")
    with pytest.raises(ValueError, match="SubjectPublicKeyInfo"):
        load_miniserver_public_key("-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----")


def test_load_miniserver_public_key_rejects_non_rsa() -> None:
    from cryptography.hazmat.primitives.asymmetric import ec

    der = (
        ec.generate_private_key(ec.SECP256R1())
        .public_key()
        .public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    )
    with pytest.raises(TypeError, match="not RSA"):
        load_miniserver_public_key(base64.b64encode(der).decode())


def test_rsa_encrypt_session_key_roundtrip_with_private_half() -> None:
    """Encrypt with the public half, decrypt with the private half [D form]."""
    private, _ = _spki_pem(key_size=2048)
    payload_b64 = rsa_encrypt_session_key(private.public_key(), SESSION)
    plain = private.decrypt(base64.b64decode(payload_b64), PKCS1v15())
    assert plain == f"{SESSION.key.hex()}:{SESSION.iv.hex()}".encode()


# --- AES and the enc/nextSalt envelope -----------------------------------------


def test_aes_encrypt_matches_the_fork_pycryptodome_vector() -> None:
    """The ported oracle: same plaintext, key and IV → identical ciphertext."""
    plain = f"salt/{ENVELOPE_SALT.hex}/{GETJWT_CMD}\x00"
    assert base64.b64encode(SESSION.aes_encrypt(plain)).decode() == FORK_CIPHER_B64


def test_aes_roundtrip_strips_zero_padding() -> None:
    cipher = SESSION.aes_encrypt("keepalive")
    assert len(cipher) == 16  # zero-padded to one block
    assert SESSION.aes_decrypt(cipher) == b"keepalive"


def test_encrypt_command_exact_shape_and_roundtrip() -> None:
    """``jdev/sys/enc/{urlenc(b64(AES("salt/{s}/{cmd}\\0")))} — the wire form [D]."""
    command = encrypt_command(GETJWT_CMD, ENVELOPE_SALT, SESSION)
    assert command.startswith("jdev/sys/enc/")
    body = command.removeprefix("jdev/sys/enc/")
    # base64 '+' survives raw and '=' is percent-encoded — the fork's exact
    # quoting (urllib default safe="/"), which fw 17 accepts [O].
    assert body.startswith("1S5LkjNh9cUt9AZ%2B557IM")
    assert "%3D" in body
    assert urllib.parse.unquote(body) == FORK_CIPHER_B64
    # the *outgoing* path is percent-encoded; unquote first — replies (the
    # input of decrypt_control) are not encoded [O].
    plain = decrypt_control(SESSION, urllib.parse.unquote(command))
    assert plain.startswith(f"salt/{ENVELOPE_SALT.hex}/{GETJWT_CMD}")


def test_encrypt_command_fenc_route() -> None:
    assert encrypt_command(GETJWT_CMD, ENVELOPE_SALT, SESSION, fenc=True).startswith("jdev/sys/fenc/")


def test_encrypt_command_next_salt_form() -> None:
    new_salt = Salt(hex="feedfacefeedfacefeedfacefeedface", created=NOW)
    command = encrypt_command("keepalive", ENVELOPE_SALT, SESSION, rotate_to=new_salt)
    plain = decrypt_control(SESSION, urllib.parse.unquote(command))
    assert plain.startswith(f"nextSalt/{ENVELOPE_SALT.hex}/{new_salt.hex}/keepalive")


# --- salt rotation ---------------------------------------------------------------


def test_salt_generate_uses_injected_rng_and_hides_value() -> None:
    salt = Salt.generate(NOW, rng=random.Random(3))  # noqa: S311 - deterministic test seed
    assert salt.hex == random.Random(3).randbytes(16).hex()  # noqa: S311
    assert salt.hex not in repr(salt)
    assert "***" in repr(salt)


def test_salt_needs_rotation_after_max_uses() -> None:
    """[O] fork semantics: the 101st use rotates (fork increments on check)."""
    used = ENVELOPE_SALT
    for _ in range(SALT_MAX_USE_COUNT):
        assert not used.needs_rotation(NOW)
        used = used.record_use()
    assert used.needs_rotation(NOW)
    assert used.uses == SALT_MAX_USE_COUNT
    assert ENVELOPE_SALT.uses == 0  # immutable bookkeeping: the transport adopts copies


def test_salt_needs_rotation_after_max_age() -> None:
    old = ENVELOPE_SALT
    assert not old.needs_rotation(old.created + timedelta(seconds=SALT_MAX_AGE_SECONDS))  # exactly 1 h: no
    assert old.needs_rotation(old.created + timedelta(seconds=SALT_MAX_AGE_SECONDS + 1))


# --- reply decryption --------------------------------------------------------------


def test_decrypt_control_accepts_bare_base64_and_prefixes() -> None:
    cipher = base64.b64encode(SESSION.aes_encrypt(f"salt/{ENVELOPE_SALT.hex}/keepalive")).decode()
    assert decrypt_control(SESSION, f"jdev/sys/enc/{cipher}").startswith("salt/")  # replies are not percent-encoded [O]
    assert decrypt_control(SESSION, f"dev/sys/enc/{cipher}").startswith("salt/")
    assert decrypt_control(SESSION, cipher).startswith("salt/")


def test_decrypt_control_decodes_a_pkcs7_padded_fork_reply() -> None:
    """KAT (REVIEW-A.4 finding 1): a PKCS#7+NUL reply decodes down to ``json.loads``.

    ``FORK_PKCS7_REPLY_B64`` is the fork-venv ciphertext of
    ``salt/{ENVELOPE_SALT}/`` + reply JSON + NUL under pycryptodome
    ``Padding.pad`` (the wire shape the fork's ``_decrypt`` unpads,
    ``connection.py:763`` [X]). Before ``strip_reply_padding`` the tail
    survived and ``json.loads`` raised ``Extra data``.
    """
    plain = decrypt_control(SESSION, f"jdev/sys/enc/{FORK_PKCS7_REPLY_B64}")
    assert plain == f"salt/{ENVELOPE_SALT.hex}/{REPLY_JSON}"
    payload = json.loads(plain.removeprefix(f"salt/{ENVELOPE_SALT.hex}/"))
    assert payload["Value"]["hashAlg"] == "SHA256"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (b"keepalive\x00\x00\x00", b"keepalive"),  # zero padding + terminator [D p. 26]
        (b"keepalive\x00", b"keepalive"),  # bare NUL terminator
        (b"keepalive" + b"\x0b" * 11, b"keepalive"),  # pure PKCS#7 [X fork :763]
        (b"keepalive\x00" + b"\x0a" * 10, b"keepalive"),  # NUL under PKCS#7 — the observed shape
        (b'{"ok":true}' + b"\x09" * 9, b'{"ok":true}'),  # a JSON final byte is never padding
        (b"ab\x02", b"ab\x02"),  # one 0x02 without matching neighbours stays
        (b"plain", b"plain"),
        (b"", b""),
        (b"\x00" * 16, b""),
        (b"\x10" * 16, b""),  # full PKCS#7 block
    ],
)
def test_strip_reply_padding_accepts_both_padding_shapes(raw: bytes, expected: bytes) -> None:
    """One decrypt-side acceptance point for NUL, PKCS#7 and both stacked [R]."""
    assert strip_reply_padding(raw) == expected


def test_decrypt_control_rejects_corrupt_bodies() -> None:
    with pytest.raises(ValueError, match="base64"):
        decrypt_control(SESSION, "jdev/sys/enc/!!!not base64!!!")
    with pytest.raises(ValueError, match="block size"):
        decrypt_control(SESSION, f"jdev/sys/enc/{base64.b64encode(b'1234').decode()}")


def test_strip_salt_prefix_is_idempotent() -> None:
    """Port of the fork's ``clean_up_control`` (message.py:143-148)."""
    assert strip_salt_prefix(f"salt/{ENVELOPE_SALT.hex}/jdev/sys/getkey2/admin") == "jdev/sys/getkey2/admin"
    assert strip_salt_prefix("jdev/sps/ios/hash/uuid/On") == "jdev/sps/ios/hash/uuid/On"
