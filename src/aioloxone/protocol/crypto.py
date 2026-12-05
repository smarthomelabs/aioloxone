"""Authentication primitives: the hash chain, the session key, salts, encryption.

Sans-I/O (AGENTS.md rule 4): no asyncio, no sockets, no files, no clock
reads and no logging. Rules cite ``docs/spec/auth.md`` by section and the
Loxone *Communicating with the Miniserver* document by page, tagged
**[D]** documented, **[O]** observed, **[R]** reverse-engineered, **[X]**
another implementation, **[I]** inferred. A rule that rests on an unrun
hardware check names that check and keeps its single switch-point here.

What lives in this module, in one place each:

* the credential hash chain (§3.2) — :func:`user_password_hash`,
  :func:`hmac_hex`;
* the key exchange payload (§2.1 to §2.4a) — :class:`SessionKey`,
  :func:`load_miniserver_public_key`, :func:`rsa_encrypt_session_key`;
* the message salt and its rotation decision (§5.1 to §5.2) — :class:`Salt`,
  :func:`rotate_now`;
* the encrypted-command plaintext and wire line (§7.2) —
  :func:`encryption_plaintext`, :func:`encrypt_command`;
* the reply-side padding acceptance and the ``fenc`` value decode
  (§7.3, §7.7) — :func:`strip_reply_padding`, :meth:`SessionKey.aes_decrypt`,
  :func:`decrypt_control`.

Every secret this module touches stays out of a message, a ``repr`` and a
diagnostic (§9.1); the dataclasses holding one print the field name and a
hidden marker instead of the value.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import TYPE_CHECKING, Final
from urllib.parse import quote, unquote

from aioloxone.redaction import _marked_repr

if TYPE_CHECKING:
    # Both are annotation-only here: this module never reads a clock and never
    # constructs a generator, it accepts one (§5.1, hard rule 4).
    import random
    from collections.abc import Mapping
    from datetime import datetime

from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.serialization import load_der_public_key

from aioloxone.errors import LoxoneProtocolError, LoxoneUnsupportedError
from aioloxone.protocol import const

__all__ = [
    "CREDENTIAL_ENCODING",
    "ENCRYPTED_COMMAND_NUL_TERMINATED",
    "HashAlg",
    "Salt",
    "SessionKey",
    "credential_bytes",
    "decrypt_control",
    "encrypt_command",
    "encryption_plaintext",
    "hmac_hex",
    "load_miniserver_public_key",
    "percent_encode_component",
    "rotate_now",
    "rsa_encrypt_session_key",
    "strip_reply_padding",
    "strip_salt_prefix",
    "user_password_hash",
]

#: The AES block size in bytes (§7.1). The session key is 32 bytes and the IV
#: 16, both from :mod:`aioloxone.protocol.const` (§10).
_BLOCK_BYTES: Final[int] = 16

#: At most two padding strips, so a plaintext that legitimately ends in
#: pad-shaped bytes is not eaten twice (§7.3).
_MAX_PAD_STRIPS: Final[int] = 2

#: The NUL terminator switch of the encrypted-command plaintext (§7.2).
#:
#: **Owner decision, restated 2026-11-03:** the default is ``False`` — the
#: plaintext is exactly ``salt/{salt}/{command}`` with nothing appended before
#: the zero padding [D v16 p. 26-27]. If firmware 17 ever turns out to want the
#: terminated form (**LC-R.2d-1**), this one constant becomes ``True`` and no
#: other rule in this package moves. The dependency the review found (S-11) is
#: real and lives in the state machine, not here: an aligned plaintext that is
#: rejected lands as a ``401`` on a token command, costs the one fresh-key retry
#: of auth.md §4.4a, and never costs the token.
ENCRYPTED_COMMAND_NUL_TERMINATED: Final[bool] = False

#: The single switch-point for the credential text encoding (§3.5, **F#8**).
#: The Miniserver may expect latin-1 percent-encoding for non-ASCII names;
#: until **F#8** runs, UTF-8 is what this library sends, in both places the
#: question touches: the bytes that enter the hash chain and the percent
#: encoding of a path segment.
CREDENTIAL_ENCODING: Final[str] = "utf-8"

#: The reason word of §3.1a: an algorithm outside :class:`HashAlg` is never guessed.
_HASH_ALG_UNSUPPORTED: Final[str] = "hash-alg-unsupported"

_ENVELOPE_SALT: Final[str] = "salt"
# Outbound the rotation envelope is spelled the document's way, ``nextSalt``
# [D v16 p. 9 "Update the {salt}"]; inbound the envelope word is matched
# case-insensitively, so the lookup keys below are lower-case (§7.4 step 6).
_ENVELOPE_NEXT_SALT: Final[str] = "nextSalt"
#: At most two envelope words, and the count of hex segments each one owns.
_ENVELOPE_SEGMENTS: Final[dict[str, int]] = {_ENVELOPE_SALT: 1, _ENVELOPE_NEXT_SALT.lower(): 2}

#: One PEM marker, on either side, in whatever label the device chose (§2.3).
_PEM_MARKER: Final = re.compile(r"-----BEGIN [^-]+-----|-----END [^-]+-----")


class HashAlg(StrEnum):
    """The digest the challenge spoke, and the whole exchange follows it (§3.1a).

    ``getkey2`` names the algorithm in its reply [D v16 p. 29]; a ``getkey``
    reply carries a key and nothing else, so the value is persisted with the
    token (auth.md §9.2) and reused for the later token commands.
    """

    SHA1 = "SHA1"
    SHA256 = "SHA256"

    @classmethod
    def parse(cls, value: str | None) -> HashAlg:
        """Return the algorithm named by a reply's ``hashAlg`` field.

        A missing or empty value means **SHA1** — the fallback Loxone's own
        client applies [X, ``TokenHandler._requestUserSalt``] — while any other
        value outside this enum fails the attempt with
        ``hash-alg-unsupported`` instead of being guessed at (§3.1a). The
        spelling is compared exactly: a name this file does not document is a
        firmware fact, not a case difference to forgive.
        """
        if value is None or not value.strip():
            return cls.SHA1
        try:
            return cls(value)
        except ValueError as exc:
            message = f"hash algorithm {value!r} is not supported"
            raise LoxoneUnsupportedError(_HASH_ALG_UNSUPPORTED, message) from exc


def credential_bytes(text: str) -> bytes:
    """Return the bytes of a credential or HMAC message that enter a hash.

    The single switch-point for **F#8** (§3.5): hash-chain inputs are UTF-8
    until a capture says the device reads latin-1. The user name that reaches
    here is the **raw** one — the percent-encoded form belongs to the path, not
    to the hash (auth.md §3.2, §3.5).
    """
    return text.encode(CREDENTIAL_ENCODING)


def percent_encode_component(value: str) -> str:
    """URI-Component-Encode one path segment (§3.5, §7.2's wire line).

    Nothing is safe beyond the unreserved set (letters, digits, ``-._~``), so
    ``/``, ``?``, ``#``, ``%`` and a space are always escaped [D v16 p. 27,
    "URI-Component-Encode"; X — Loxone's own client applies
    ``encodeURIComponent``]. The space becomes ``%20``, never ``+``.
    """
    # ``quote`` leaves exactly the unreserved set untouched and encodes with
    # UTF-8, which is the encoding F#8 leaves open; both halves switch together
    # with credential_bytes().
    return quote(value, safe="", encoding=CREDENTIAL_ENCODING)


def user_password_hash(alg: HashAlg, password: str, salt: str) -> str:
    """Return ``UPPER(hashAlg("{password}:{salt}"))`` — the ``pwHash`` of §3.2.

    The upper-casing is the document's own step [D v16 p. 29, p. 14 "the
    uppercase result of hashing"], and a lower-case value is rejected by the
    device [O]. ``password`` never leaves this function: it appears in no
    message, ``repr`` or diagnostic (§9.1).
    """
    digest = hashlib.new(_hash_name(alg), credential_bytes(f"{password}:{salt}"))
    return digest.hexdigest().upper()  # §3.2: the hash chain upper-cases this one only


def hmac_hex(alg: HashAlg, key_hex: str, message: str) -> str:
    """Return the lower-case hex HMAC of ``message`` under a hex-decoded key.

    The key is used as **raw decoded bytes**, not as hex text [D v16 p. 15
    step 1]. The output keeps the case the algorithm produces and is never
    case-changed [D v16 p. 30: "Do not convert the result to upper or lower
    case"]. Both chains of this package come through here: the login chain
    hashes ``"{user}:{pwHash}"`` (§3.2) and the secured-command chain hashes the
    bare ``visuHash`` (§6.1) — the difference is the caller's message, not a
    second implementation.
    """
    digest = hmac.new(bytes.fromhex(key_hex), credential_bytes(message), _hash_name(alg))
    return digest.hexdigest()


def _hash_name(alg: HashAlg) -> str:
    """Return the digest name :func:`hashlib.new` and :func:`hmac.new` accept."""
    return "sha1" if alg is HashAlg.SHA1 else "sha256"


def load_miniserver_public_key(pem: str) -> RSAPublicKey:
    """Import the Miniserver's public key from whatever framing it arrives in.

    The observed device answers ``jdev/sys/getPublicKey`` with an SPKI wrapped
    in ``CERTIFICATE`` markers **on one line, with no line breaks at all**
    [R live run 2026-10-18 §12, D v16 p. 26 "X.509 encoded key in ANS.1"], so
    the markers are stripped rather than required (§2.3), a single-line body is
    accepted, and the body is imported as ``SubjectPublicKeyInfo``.

    Anything that is not SPKI — a certificate chain, a PKCS#1 wrapper, garbage —
    raises :class:`~aioloxone.errors.LoxoneProtocolError` with reason
    ``public-key-not-spki`` (§2.3): the loader never guesses a wrapper. Chain
    verification is trust option (c) of §2.6 and owns that shape, not this
    function. The key itself never enters a message, a ``repr`` or a
    diagnostic (§2.6, §9.1).
    """
    body = _strip_pem_markers(pem)
    message = "the Miniserver public key is not a SubjectPublicKeyInfo"
    try:
        der = base64.b64decode(_join_base64(body), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise LoxoneProtocolError(message, reason="public-key-not-spki") from exc
    try:
        key = load_der_public_key(der)
    except ValueError as exc:
        raise LoxoneProtocolError(message, reason="public-key-not-spki") from exc
    if not isinstance(key, RSAPublicKey):
        raise LoxoneProtocolError(message, reason="public-key-not-spki")
    return key


def _strip_pem_markers(pem: str) -> str:
    """Return ``pem`` without any ``-----BEGIN ...-----`` / ``-----END ...-----`` marker.

    Markers are removed as **segments, not lines**: the observed device answers
    with the whole framing on one line and no line breaks at all [R live run
    2026-10-18 §12], so a line-based strip would delete the body along with the
    markers and report a valid key as unusable.
    """
    return _PEM_MARKER.sub("", pem).strip()


def _join_base64(body: str) -> str:
    """Return the base64 characters of ``body`` with all whitespace removed."""
    return "".join(body.split())


def rsa_encrypt_session_key(public_key: RSAPublicKey, session: SessionKey) -> str:
    """Return the base64 RSA payload of ``jdev/sys/keyexchange/{b64}``.

    The payload is the ASCII string ``"{hex(key)}:{hex(iv)}"`` — colon
    separated, lower-case hex, key first [D v16 p. 9 step 6a] — encrypted with
    **PKCS#1 v1.5** [D v16 p. 26 cipher table "RSA … PKCS1"; X — Loxone's own
    client's RSA path is the same family] and base64-encoded with no wrapping
    line breaks [D v16 p. 26 "Base64 with NoWrap"].

    RSA encryption is randomised, so no known-answer vector exists for this
    step (§2.2): the vectors cover what is deterministic. The caller sends the
    result **verbatim** — no percent-encoding (§2.4a); that builder is
    :func:`aioloxone.protocol.commands.keyexchange`.
    """
    payload = f"{session.key.hex()}:{session.iv.hex()}"
    encrypted = public_key.encrypt(credential_bytes(payload), padding.PKCS1v15())
    return base64.b64encode(encrypted).decode("ascii")


def strip_reply_padding(data: bytes) -> bytes:
    """Return ``data`` with the reply-side padding acceptance applied.

    This is the **only** acceptance point (§7.3) and the encrypt path must
    never call it. It removes trailing NUL bytes and a well-formed PKCS#7 pad —
    including "PKCS#7 over NUL", a buffer that was zero-padded and then
    PKCS#7-padded — so that all three shapes resolve to one plaintext, and it
    stops after two strips. The tolerance is this library's [P], not another
    client's behaviour: Loxone's own client strips zero padding only, so the
    PKCS#7 half rests on no **[X]** (the earlier tag there was an over-claim,
    corrected by WP-F.7 S-21). Which padding firmware 17 really sends is
    **LC-A.4-1**.
    """
    result = data
    for _ in range(_MAX_PAD_STRIPS):
        stripped = _strip_one_pad(result)
        if stripped == result:
            break
        result = stripped
    return result


def _strip_one_pad(data: bytes) -> bytes:
    """Remove one trailing pad — a PKCS#7 block, else trailing NUL bytes."""
    if not data:
        return data
    last = data[-1]
    if 0 < last <= _BLOCK_BYTES and data.endswith(bytes([last]) * last):
        return data[:-last]
    if last == 0:
        return data.rstrip(b"\x00")
    return data


#: What a secret value prints as inside a ``repr`` of this module (§9.1): the
#: field is named, the value is not, and the mark is too short to truncate into
#: anything useful.
_HIDDEN_MARK: Final[str] = "<hidden>"

#: Which fields of each secret dataclass the shared hidden ``repr`` replaces (§9.1).
_SESSION_KEY_REPR_MARKS: Final[Mapping[str, str]] = {"key": _HIDDEN_MARK, "iv": _HIDDEN_MARK}
_SALT_REPR_MARKS: Final[Mapping[str, str]] = {"hex": _HIDDEN_MARK}


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionKey:
    """The AES-256 key and IV negotiated once per socket (§2.1, §7.1).

    There is **no per-message IV on the wire**: the IV is the exchanged one
    [D v16 p. 27, websocket steps 1 and 4]. Both fields are secrets (§9.1), so
    :meth:`__repr__` prints the two names and no value.
    """

    key: bytes
    iv: bytes

    def __repr__(self) -> str:
        """Return a ``repr`` naming both fields and carrying neither value (§9.1).

        The interface pins ``key`` and ``iv`` as plain fields, so the hiding is
        this method's job rather than a per-field flag: writing it here keeps the
        pinned field list byte-for-byte and still keeps a secret out of a log line
        that formats the whole object.
        """
        return _marked_repr(self, _SESSION_KEY_REPR_MARKS)

    def __post_init__(self) -> None:
        """Reject a key or IV of a size this protocol cannot use (§2.1).

        A wrong size here is a programming error, not a device fact, so it is
        the plain :class:`ValueError` — the base the pending
        ``LoxoneArgumentError`` (contract gate CG-G10-8,
        ``docs/spec/contract-pending.md``) will subclass when the contract lane
        lands it, which keeps a consumer's ``except ValueError`` correct across
        that change.
        """
        if len(self.key) != const.AES_KEY_SIZE:
            message = f"a session key is {const.AES_KEY_SIZE} bytes"
            raise ValueError(message)
        if len(self.iv) != const.IV_BYTES:
            message = f"a session IV is {const.IV_BYTES} bytes"
            raise ValueError(message)

    @classmethod
    def generate(cls, *, rng: random.Random | None = None) -> SessionKey:
        """Return a fresh 32-byte key and 16-byte IV for one socket (§2.1).

        ``rng`` is injected so a test is reproducible; ``None`` draws from
        :mod:`secrets`. Nothing here reads a clock or a socket.
        """
        return cls(key=_random_bytes(const.AES_KEY_SIZE, rng), iv=_random_bytes(const.IV_BYTES, rng))

    def aes_encrypt(self, text: str) -> bytes:
        """Return the AES-256-CBC cipher of ``text`` with **zero padding** (§7.1 to §7.3).

        Zero padding appends zero bytes up to the next block boundary and
        appends **nothing** to an already aligned plaintext — the difference
        from PKCS#7 that the aligned vectors of ``vectors/crypto.json`` pin. No
        terminator is added here; that switch is
        :data:`ENCRYPTED_COMMAND_NUL_TERMINATED`, applied by
        :func:`encryption_plaintext`.
        """
        encryptor = Cipher(algorithms.AES(self.key), modes.CBC(self.iv)).encryptor()
        return encryptor.update(_zero_pad(credential_bytes(text))) + encryptor.finalize()

    def aes_decrypt(self, data: bytes) -> bytes:
        """Return the plaintext **bytes** behind a cipher made with this session key.

        Steps 3 to 5 of §7.7: a short final block is tolerated by right-padding
        the **ciphertext** to the block size (§7.3 — the old-build shape Loxone's
        own client works around with ``checkBlockSize``; this is the stricter
        reading of that workaround, measured in bytes rather than that client's
        hex characters [X + P]), the CBC decrypt runs with this key and IV, and
        :func:`strip_reply_padding` takes the padding off. Empty input is
        ``fenc-reply-unusable``: it never becomes an empty success (§7.7).

        The bytes are not decoded here. §7.7's result is "the very value the
        command would have answered in clear", which is bytes until a reader
        chooses a text encoding; :func:`decrypt_control` is that reader, and the
        interface snapshot fixes this method's type as ``bytes``.
        """
        message = "an encrypted reply could not be decrypted"
        if not data:
            raise LoxoneProtocolError(message, reason="fenc-reply-unusable")
        decryptor = Cipher(algorithms.AES(self.key), modes.CBC(self.iv)).decryptor()
        return strip_reply_padding(decryptor.update(_pad_final_block(data)) + decryptor.finalize())


def _random_bytes(count: int, rng: random.Random | None) -> bytes:
    """Return ``count`` random bytes from ``rng``, or from :mod:`secrets`."""
    return secrets.token_bytes(count) if rng is None else rng.randbytes(count)


def _zero_pad(data: bytes) -> bytes:
    """Append zero bytes up to the next 16-byte boundary; none if aligned."""
    return data + b"\x00" * (-len(data) % _BLOCK_BYTES)


def _pad_final_block(data: bytes) -> bytes:
    """Right-pad ``data`` with zeros up to the next 16-byte boundary (§7.3)."""
    remainder = len(data) % _BLOCK_BYTES
    return data if not remainder else data + b"\x00" * (_BLOCK_BYTES - remainder)


@dataclass(frozen=True, slots=True, kw_only=True)
class Salt:
    """The per-message salt of the encrypted-command plaintext (§5.1).

    ``hex`` is a short lower-case hex string — Loxone's own client draws two
    random bytes and prints four hex digits [X, ``generateSalt``] — and
    ``uses`` counts the commands built under it. The salt is a secret: it never
    reaches a log line, an exception message or a ``repr`` (§5.3, §9.1), which is
    what :meth:`__repr__` exists to keep true while ``hex`` stays the plain
    field the interface pins.

    ``created`` is injected: this layer reads no clock (§Improvements).
    """

    hex: str
    created: datetime
    uses: int = 0

    def __repr__(self) -> str:
        """Return a ``repr`` that hides the salt and keeps the schedulable fields (§5.3)."""
        return _marked_repr(self, _SALT_REPR_MARKS)

    @classmethod
    def generate(cls, now: datetime, *, rng: random.Random | None = None) -> Salt:
        """Return a fresh salt stamped ``now`` (§5.1).

        A reconnect starts a fresh salt with the fresh key exchange (§5.2), so
        this is called once per socket, by the transport.
        """
        return cls(hex=_random_bytes(const.SALT_BYTES, rng).hex(), created=now)

    def needs_rotation(self, now: datetime) -> bool:
        """Return whether an **open** socket should rotate this salt now (§5.2).

        The checks are the age bound then the command-count bound; the
        ``socket_open`` check that comes first in §5.2 is the caller's —
        a closed socket never rotates, because deciding before the socket check
        would burn a rotation the server never saw (transport §5.5). Callers
        that hold a socket-less connection call
        :func:`rotate_now` with ``socket_open=False`` instead.
        """
        return rotate_now(
            socket_open=True,
            salt_age_seconds=(now - self.created).total_seconds(),
            commands_since_salt=self.uses,
        )

    def record_use(self) -> Salt:
        """Return this salt with one more command built under it (§5.2)."""
        return replace(self, uses=self.uses + 1)


def rotate_now(
    *,
    socket_open: bool,
    salt_age_seconds: float,
    commands_since_salt: int,
) -> bool:
    """Return whether the next encrypted command should carry a salt rotation.

    A pure decision on injected values — no clock, no socket, no side effect
    (§5.2), pinned by ``vectors/auth-machine.json`` (``am-rotation-*``). The
    order of the checks is the rule:

    1. a socket that is not open never rotates, whatever the counters say;
    2. an age at or past ``SALT_MAX_AGE`` (1 h, the hour Loxone's own client
       rotates on [X, ``WebSocket._getEncryptedCommand``]) rotates;
    3. a command count at or past ``SALT_MAX_COMMANDS`` rotates [P — this
       library's additional bound];
    4. otherwise the salt stays.

    A rotation is consumed only when the command that carries it is built
    (:func:`encryption_plaintext` with ``rotate_to``), so an undecided
    decision changes nothing.
    """
    if not socket_open:
        return False
    if salt_age_seconds >= const.SALT_MAX_AGE_SECONDS:
        return True
    return commands_since_salt >= const.SALT_MAX_USE_COUNT


def encryption_plaintext(
    command: str,
    salt_hex: str,
    *,
    rotate_to: str | None = None,
    nul_terminated: bool | None = None,
) -> str:
    """Return the whole encryption plaintext for one command (§7.2's owner).

    Without a rotation that is ``salt/{salt}/{command}`` [D v16 p. 26 step 4,
    p. 27 websocket steps 1 to 3]; with one it is
    ``nextSalt/{prev}/{next}/{command}``, which **replaces** the salt envelope —
    the two never stack, so no plaintext holds both (T-70) [D v16 p. 9 "Update
    the {salt}"; X — ``WebSocket._getEncryptedCommand`` builds the rotation form
    instead of the salted one].

    ``nul_terminated`` is the one-line switch of §7.2; ``None`` (the default
    everywhere) takes :data:`ENCRYPTED_COMMAND_NUL_TERMINATED`, so the flip
    stays one line in one helper. Nothing else is appended: no newline, no
    terminator, and the zero padding is :meth:`SessionKey.aes_encrypt`'s.
    """
    if rotate_to is None:
        plaintext = f"{_ENVELOPE_SALT}/{salt_hex}/{command}"
    else:
        plaintext = f"{_ENVELOPE_NEXT_SALT}/{salt_hex}/{rotate_to}/{command}"
    terminate = ENCRYPTED_COMMAND_NUL_TERMINATED if nul_terminated is None else nul_terminated
    return f"{plaintext}\x00" if terminate else plaintext


def encrypt_command(
    cmd: str,
    salt: Salt,
    session: SessionKey,
    *,
    rotate_to: Salt | None = None,
    fenc: bool = False,
) -> str:
    """Return the wire line that carries ``cmd`` encrypted under ``session``.

    ``jdev/sys/enc/{percent-encoded base64 cipher}``, or ``fenc`` when
    ``fenc=True`` and the Miniserver must encrypt its **response value** too
    [D v16 p. 27]. Which commands ride which form is the table of §7.6, owned
    by :mod:`aioloxone.protocol.commands`; this function takes the caller's
    answer and never decides.

    The plaintext rule is :func:`encryption_plaintext`'s; a rotation replaces
    the salt envelope and consumes ``salt`` — the caller swaps its stored salt
    for ``rotate_to`` once this line has been built (§5.2).
    """
    previous = salt.hex
    next_salt = None if rotate_to is None else rotate_to.hex
    plaintext = encryption_plaintext(cmd, previous, rotate_to=next_salt)
    cipher = base64.b64encode(session.aes_encrypt(plaintext)).decode("ascii")
    form = "fenc" if fenc else "enc"
    return f"jdev/sys/{form}/{percent_encode_component(cipher)}"


def decrypt_control(session: SessionKey, control: str) -> str:
    """Return the text behind an encrypted reply value or route echo (§7.7).

    The value arrives as **plain base64**, not percent-encoded [I — the shape
    is **LC-R.2a-1**]; a percent-encoded value is also accepted, because
    mirroring the outbound URI-Component-Encode step inbound is a shape another
    client could produce [P]. Decoding uses the **session key and IV** — there
    is no per-message IV on this socket [D v16 p. 27 websocket step 1] — and the
    result parses under the same rules as a clear reply, so an object value
    stays an object value.

    Input that is not valid base64, whose plaintext nothing in §7.3 accepts, or
    whose plaintext is no text in the one encoding this protocol's path segments
    are written in (§3.5), is ``fenc-reply-unusable`` — never an empty success.
    """
    text = _join_base64(_unquote_if_encoded(control))
    message = "an encrypted reply could not be read"
    try:
        raw = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise LoxoneProtocolError(message, reason="fenc-reply-unusable") from exc
    plain = session.aes_decrypt(raw)
    try:
        return plain.decode(CREDENTIAL_ENCODING)
    except UnicodeDecodeError as exc:
        raise LoxoneProtocolError(message, reason="fenc-reply-unusable") from exc


def _unquote_if_encoded(value: str) -> str:
    """Percent-decode ``value`` when it carries an escape, else pass it through."""
    return unquote(value, encoding=CREDENTIAL_ENCODING, errors="replace") if "%" in value else value


def strip_salt_prefix(control: str) -> str:
    """Return ``control`` with any leading salt envelope removed (§7.4 step 1).

    Two envelopes come off, in this order, and they are the only two §7.4 names:

    1. ``salt/{hex}/` — the envelope an encrypted reply's ``control`` field may
       carry [I, **LC-R.2a-1**];
    2. ``nextSalt/{prev}/{next}/`` — the rotation envelope, which replaces the
       salt one rather than stacking with it (§7.2, T-70).

    Both are **optional**: routing never depends on either being present, and
    firmware 17 answers a secured command with no envelope at all, so absence is
    the normal path rather than an error (§7.4 step 1) [P]. Segments are dropped
    by **position**, never by value, so a hash segment is never echoed back in an
    error (§9.1).

    Nothing else is removed. A payload that began with some other segment — a
    command uuid, say — keeps it: no row of §7.4, no case of
    ``vectors/auth-commands.json`` and no capture in ``LIVE-CHECKS.md`` describes
    such a prefix, and a strip that fires on a shape nobody observed would eat a
    real segment of a route this file does not know yet.
    """
    segments = control.split("/")
    while segments:
        drop = _ENVELOPE_SEGMENTS.get(segments[0].lower())
        if drop is None or len(segments) <= drop:
            break
        segments = segments[drop + 1 :]
    return "/".join(segments)
