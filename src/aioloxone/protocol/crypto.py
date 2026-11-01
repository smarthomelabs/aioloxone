"""Crypto primitives on ``cryptography`` — sans-I/O, clock-free (WP-A.4, D6).

Wire forms are from *Communicating with the Miniserver* v16.0 p. 26-28 and
29-32 [D], cross-checked against the fork at ``d266d8e`` (paths given as
``connection.py:<line>``) and skill ``loxone-protocol``
(reference/transport-and-auth.md "Encryption"). Runtime dependency:
``cryptography`` only — no pycryptodome (decision D6).

Every class holding key material defines a redacting ``__repr__``; no
secret leaves through logs, exceptions or test output (AGENTS.md rule 2).
"""

from __future__ import annotations

import base64
import binascii
import hmac
import random
import re
import urllib.parse
from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha1, sha256
from typing import TYPE_CHECKING, Final

from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.serialization import load_der_public_key

if TYPE_CHECKING:
    from datetime import datetime

from aioloxone.protocol.const import (
    AES_KEY_SIZE,
    IV_BYTES,
    SALT_BYTES,
    SALT_MAX_AGE_SECONDS,
    SALT_MAX_USE_COUNT,
)

__all__ = [
    "HashAlg",
    "Salt",
    "SessionKey",
    "decrypt_control",
    "encrypt_command",
    "hmac_hex",
    "load_miniserver_public_key",
    "rsa_encrypt_session_key",
    "strip_reply_padding",
    "strip_salt_prefix",
    "user_password_hash",
]

_BLOCK_SIZE = 16

#: [D] The algorithms ``getkey2``/``getvisusalt`` can name in ``hashAlg``.
_HASHES: Final = {
    "SHA1": sha1,
    "SHA256": sha256,
}


class HashAlg(StrEnum):
    """Hash algorithm announced by a ``getkey2``/``getvisusalt`` reply. [D]."""

    SHA1 = "SHA1"
    SHA256 = "SHA256"

    @classmethod
    def parse(cls, value: str | None) -> HashAlg:
        """Parse a ``hashAlg`` field; a *missing* field means SHA1. [O].

        Pre-11.2 firmware omits the field (JoDehli/PyLoxone#498; fork
        ``connection.py:2197-2200`` defaults to SHA1). Anything the
        protocol does not define raises ``ValueError`` — never guess.
        """
        if value is None:
            return cls.SHA1
        try:
            return cls(value.upper())
        except ValueError as exc:
            msg = f"unsupported hash algorithm {value!r}"
            raise ValueError(msg) from exc


def user_password_hash(alg: HashAlg, password: str, salt: str) -> str:
    """Return ``UPPER(hashAlg("{password}:{salt}"))``. [D].

    The one line implementing the password/visualisation hash of R4 §2.5
    and §2.6 (fork ``connection.py:912-934`` and ``:847-884``). The
    digest is upper-case hex — the Miniserver compares it case-
    sensitively as upper (lower-case here fails login; regression-tested).
    """
    digest = _HASHES[alg.value](f"{password}:{salt}".encode())
    return digest.hexdigest().upper()


def hmac_hex(alg: HashAlg, key_hex: str, message: str) -> str:
    """Return ``HMAC-alg(key=hexdecode(key_hex), message)`` as hex. [D].

    The hex case is whatever ``hexdigest`` produces — *do not change it*
    (R4 §2.5: "do not convert the result to upper or lower case").
    Raises ``ValueError`` when ``key_hex`` is not hex (the fork degraded
    to ``None`` and logged; sans-I/O code raises and the caller decides).
    """
    try:
        key = bytes.fromhex(key_hex)
    except ValueError as exc:
        msg = "HMAC key is not a hex string"  # never quote the key itself
        raise ValueError(msg) from exc
    return hmac.new(key, message.encode(), _HASHES[alg.value]).hexdigest()


def load_miniserver_public_key(pem: str) -> RSAPublicKey:
    """Import the Miniserver's odd public-key PEM as an RSA key. [O].

    ``jdev/sys/getPublicKey`` labels the block ``CERTIFICATE`` but ships
    a one-line base64 SubjectPublicKeyInfo (R4 §2.4 step 2; skill
    reference "Bootstrap order" item 2). Strip the markers, rejoin the
    base64 (line breaks tolerated), import as SPKI. Anything that is not
    an RSA SPKI raises ``ValueError``; the PEM text is never quoted into
    the error (it would end up in logs).
    """
    body = re.sub(r"-----(BEGIN|END)[^-]*-----", "", pem)
    try:
        der = base64.b64decode("".join(body.split()), validate=True)
    except (binascii.Error, ValueError) as exc:
        msg = "public key PEM body is not valid base64"
        raise ValueError(msg) from exc
    try:
        key = load_der_public_key(der)
    except ValueError as exc:
        msg = "public key is not a DER SubjectPublicKeyInfo"
        raise ValueError(msg) from exc
    if not isinstance(key, RSAPublicKey):
        msg = f"public key is {type(key).__name__}, not RSA"
        raise TypeError(msg)
    return key


def rsa_encrypt_session_key(public_key: RSAPublicKey, session: SessionKey) -> str:
    """RSA-PKCS1v1.5-encrypt ``"{hexkey}:{hexiv}"`` and return base64. [D].

    This is the payload of ``jdev/sys/keyexchange/`` (v16.0 p. 25; fork
    ``connection.py:1902-1913``). Loxone uses PKCS#1 v1.5 although it
    "has been broken for a long time" (fork comment ``connection.py:1893``)
    — match the protocol, do not improve it.
    """
    payload = f"{session.key.hex()}:{session.iv.hex()}".encode()
    cipher_text = public_key.encrypt(payload, padding.PKCS1v15())
    return base64.b64encode(cipher_text).decode("ascii")


def strip_reply_padding(data: bytes) -> bytes:
    r"""Remove the padding bytes a Miniserver *reply* carries. [R].

    The single acceptance point for reply padding (the encrypt side
    stays zero-padded in :meth:`SessionKey.aes_encrypt` — [D p. 26
    "ZeroBytePadding"] + lxcomm ``CryptoAdapter.js`` ZeroPadding [X]).
    Two reply shapes are known: zero/NUL padding, and PKCS#7 over a
    NUL-terminated text — the fork runs pycryptodome ``Padding.unpad``
    then ``rstrip(b"\x00")`` on every reply and works in production
    (``connection.py:749-765``, unpad at ``:763``) [X]. This helper
    therefore strips trailing NULs, then — if the remainder ends in a
    valid PKCS#7 block (1 ≤ N ≤ 16 and N trailing copies of byte N) —
    that block and any NULs beneath it.

    The residual ambiguity is accepted [R]: content that genuinely ends
    in N copies of byte N is indistinguishable from padding, but LL
    reply bodies end in ``}``, a quote or a digit (all ``> 0x10``), so
    no real reply is affected. Whether firmware 17 really answers
    PKCS#7-padded is unobserved by this library — LC-A.4-1.
    """
    stripped = data.rstrip(b"\x00")
    if not stripped:
        return stripped
    count = stripped[-1]
    if 1 <= count <= _BLOCK_SIZE and stripped.endswith(bytes((count,)) * count):
        stripped = stripped[:-count].rstrip(b"\x00")
    return stripped


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionKey:
    """The AES-256 session key and CBC IV established once per socket. [D].

    The protocol mandates one fixed IV per session (fork API-25 comment,
    ``connection.py:704-710``); the salt rotation in :class:`Salt` is the
    IV-reuse mitigation. ``rng`` is injectable so tests generate
    deterministically; the default is ``SystemRandom`` (operating-system
    entropy — the only "impurity" allowed here, no clock, no I/O handle).
    """

    key: bytes
    iv: bytes

    def __post_init__(self) -> None:
        """Enforce the sizes the protocol requires. [D]."""
        if len(self.key) != AES_KEY_SIZE:
            msg = f"AES key must be {AES_KEY_SIZE} bytes, got {len(self.key)}"
            raise ValueError(msg)
        if len(self.iv) != IV_BYTES:
            msg = f"IV must be {IV_BYTES} bytes, got {len(self.iv)}"
            raise ValueError(msg)

    def __repr__(self) -> str:
        """Secret-free: neither key nor IV is shown."""
        return "SessionKey(key='***', iv='***')"

    __str__ = __repr__

    @classmethod
    def generate(cls, *, rng: random.Random | None = None) -> SessionKey:
        """Draw a fresh key and IV (fork ``connection.py:469-472``)."""
        source = rng if rng is not None else random.SystemRandom()
        return cls(key=source.randbytes(AES_KEY_SIZE), iv=source.randbytes(IV_BYTES))

    def aes_encrypt(self, text: str) -> bytes:
        r"""AES-256-CBC encrypt UTF-8 text with zero padding. [D].

        Loxone pads with ``\\x00`` bytes to the 16-byte block; the
        command plaintext additionally carries a trailing ``\\x00``
        terminator that the protocol does not document but requires
        (fork ``connection.py:729-731``). [D] for the cipher, [O] for the
        terminator.
        """
        data = text.encode()
        pad = -len(data) % _BLOCK_SIZE
        encryptor = Cipher(algorithms.AES(self.key), modes.CBC(self.iv)).encryptor()
        return encryptor.update(data + b"\x00" * pad) + encryptor.finalize()

    def aes_decrypt(self, data: bytes) -> bytes:
        r"""AES-256-CBC decrypt, then :func:`strip_reply_padding`. [D/R].

        Replies arrive zero-padded or PKCS#7-padded and NUL-terminated,
        so trailing bytes carry no information (fork ``_decrypt``,
        ``connection.py:749-765``); both shapes are accepted by the one
        named helper, and it is applied on decrypt only.
        """
        decryptor = Cipher(algorithms.AES(self.key), modes.CBC(self.iv)).decryptor()
        return strip_reply_padding(decryptor.update(data) + decryptor.finalize())


@dataclass(frozen=True, slots=True, kw_only=True)
class Salt:
    """The rotating per-session command salt. [D/O].

    Rotation policy is observed fork behaviour [O] (``connection.py:767-788``):
    after :data:`~aioloxone.protocol.const.SALT_MAX_USE_COUNT` uses or
    :data:`~aioloxone.protocol.const.SALT_MAX_AGE_SECONDS` of age. The
    class is immutable so the *transport* decides when the new salt is
    adopted — a send that fails on a closed socket must not rotate the
    chain (fork ``connection.py:725-727``; that check needs the socket,
    so it lives in A.6, not here).
    """

    hex: str
    created: datetime
    uses: int = 0

    def __repr__(self) -> str:
        """Secret-free: the salt value is never shown."""
        return f"Salt(hex='***', created={self.created!r}, uses={self.uses!r})"

    __str__ = __repr__

    @classmethod
    def generate(cls, now: datetime, *, rng: random.Random | None = None) -> Salt:
        """Draw a fresh 16-byte hex salt stamped ``now`` (fork ``:767-774``)."""
        source = rng if rng is not None else random.SystemRandom()
        return cls(hex=source.randbytes(SALT_BYTES).hex(), created=now)

    def needs_rotation(self, now: datetime) -> bool:
        """Whether this salt must rotate before its *next* use. [O].

        ``uses >= 100`` means the 101st send rotates — matching the fork,
        which increments on check (``connection.py:777``). Age is
        exclusive of exactly 1 h, also like the fork.
        """
        if self.uses >= SALT_MAX_USE_COUNT:
            return True
        return (now - self.created).total_seconds() > SALT_MAX_AGE_SECONDS

    def record_use(self) -> Salt:
        """Return a copy with one more use recorded (``now`` is not touched)."""
        return Salt(hex=self.hex, created=self.created, uses=self.uses + 1)


def encrypt_command(
    cmd: str,
    salt: Salt,
    session: SessionKey,
    *,
    rotate_to: Salt | None = None,
    fenc: bool = False,
) -> str:
    r"""Wrap ``cmd`` as ``jdev/sys/enc/…`` (or ``fenc``) with the salt envelope. [D].

    Plaintext is ``"salt/{salt}/{cmd}\\x00"`` (v16.0 p. 26 step 4) or,
    when ``rotate_to`` is given,
    ``"nextSalt/{old}/{new}/{cmd}\\x00"`` (v16.0 p. 9; fork
    ``connection.py:728-735``). The cipher is base64, then URI-component
    encoded exactly like the fork (``quote`` default — ``=`` is escaped,
    ``+`` and ``/`` pass through; that is what fw 17 accepts [O]).
    ``fenc`` additionally encrypts the *response*; ``rotate_to`` must
    already be recorded by the caller if the send succeeds.
    """
    plain = f"nextSalt/{salt.hex}/{rotate_to.hex}/{cmd}\x00" if rotate_to is not None else f"salt/{salt.hex}/{cmd}\x00"
    cipher_b64 = base64.b64encode(session.aes_encrypt(plain)).decode("ascii")
    route = "fenc" if fenc else "enc"
    return f"jdev/sys/{route}/{urllib.parse.quote(cipher_b64)}"


def decrypt_control(session: SessionKey, control: str) -> str:
    """Decrypt the body of an encrypted reply's ``control`` field. [O].

    Encrypted replies echo ``jdev/sys/enc/{base64}`` in ``control`` —
    base64 *without* percent-encoding on the way back
    (fork ``_decrypt``, ``connection.py:749-765``; R4 §2.5). Returns the
    decrypted text, which may still carry a ``salt/…/`` prefix — use
    :func:`strip_salt_prefix` to address the command.
    """
    body = control.split("/enc/", maxsplit=1)[1] if "/enc/" in control else control
    try:
        raw = base64.b64decode(body, validate=False)
    except (binascii.Error, ValueError) as exc:
        msg = "encrypted reply is not valid base64"
        raise ValueError(msg) from exc
    if len(raw) % _BLOCK_SIZE:
        msg = "encrypted reply length is not a multiple of the AES block size"
        raise ValueError(msg)
    return session.aes_decrypt(raw).decode()


def strip_salt_prefix(control: str) -> str:
    """Remove the ``salt/<hex>/`` prefix encrypted replies carry. [O].

    Port of the fork's ``clean_up_control`` (``message.py:143-148``).
    Idempotent: plain controls pass through unchanged.
    """
    return re.sub(r"^salt/[0-9a-fA-F]+/?", "", control)
