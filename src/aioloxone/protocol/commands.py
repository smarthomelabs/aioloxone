"""Command builders, the encrypted-form table, reply routing and log redaction.

Sans-I/O (AGENTS.md rule 4): every function here maps text to text. Rules cite
``docs/spec/auth.md`` by section and the Loxone *Communicating with the
Miniserver* document by page, tagged **[D]** documented, **[O]** observed,
**[R]** reverse-engineered, **[X]** another implementation, **[I]** inferred.

Two shapes exist once in this module and are read everywhere else:

* the §7.6 table of which command travels in which form
  (:data:`COMMAND_ENCRYPTION_FORM`, :func:`command_encryption_form`) —
  the one place the ``enc``/``fenc``/plain decision lives;
* the §7.4 extraction of the command word from a reply's route echo
  (:func:`command_word_of_control`) and the §7.4a correlation key built from
  the same call (:func:`correlation_key`).

**Path arguments are already encoded.** A builder interpolates what it is
given: encoding a credential is :func:`percent_encode_credential`'s job and
happens exactly once, before the builder (§3.5). The hash, token and salt
slots are secrets (auth.md §9.1): they never enter a ``repr``, an error
message or a log line, which is what :func:`command_for_log` exists to keep
true.
"""

from __future__ import annotations

import secrets
from typing import Final, Literal

from aioloxone._reading import as_count
from aioloxone.errors import LoxoneArgumentError, LoxoneProtocolError
from aioloxone.protocol.crypto import percent_encode_component, strip_salt_prefix

__all__ = [
    "COMMAND_ENCRYPTION_FORM",
    "EncryptionForm",
    "authwithtoken",
    "checktoken",
    "checkuservisupwd",
    "command_encryption_form",
    "command_for_log",
    "command_word_of_control",
    "correlation_key",
    "enablebinstatusupdate",
    "encrypted_command",
    "format_client_uuid",
    "getjwt",
    "getkey",
    "getkey2",
    "getvisusalt",
    "io",
    "ios",
    "keepalive",
    "keyexchange",
    "killtoken",
    "loxappversion3",
    "new_client_uuid",
    "percent_encode_credential",
    "refreshjwt",
    "refreshtoken_legacy",
    "secured_details",
    "text_input_value",
]

EncryptionForm = Literal["plain", "enc", "fenc"]
"""How one command travels on the socket: in clear, encrypted, or encrypted
with its **response value** encrypted too [D v16 p. 27]."""

_DEV_PREFIX: Final[str] = "dev"
_JDEV_PREFIX: Final[str] = "jdev"
_SECURED_DETAILS_ACTION: Final[str] = "securedDetails"

#: The shortest route §7.4 step 3 accepts as a ``dev`` echo: ``dev/<area>/<word>``.
#: Anything shorter is not a control address at all, whatever its first segment says.
_DEV_ROUTE_MIN_SEGMENTS: Final[int] = 3
_REDACTED: Final[str] = "***"
_CLIENT_UUID_BYTES: Final[int] = 16

#: §7.6 — which command rides which form, as one constant table.
#:
#: The rule behind the rows: every command whose **reply** carries a secret
#: rides ``fenc``, every command whose **request** carries a secret rides at
#: least ``enc``, and only ``keyexchange`` and the pre-auth token-auth ``getkey``
#: travel plain — over ``ws`` and over ``wss`` alike (§7.6a, owner decision
#: 2026-11-03, which moved ``getkey2`` and ``getvisusalt`` onto ``fenc``).
#: ``getkey`` is the one row with a second case: on a socket that is not
#: authenticated yet there is no session key to decrypt its reply with, so
#: :func:`command_encryption_form` sends that one call plain.
#:
#: A table entry is this library's form, not a ceiling: the transport may
#: encrypt an ordinary command that this table calls ``plain`` (§7.6 "ordinary
#: commands the transport chooses to encrypt"), but no command ever drops
#: below its row.
COMMAND_ENCRYPTION_FORM: Final[dict[str, EncryptionForm]] = {
    "keyexchange": "plain",
    "getkey": "fenc",
    "getkey2": "fenc",
    "getvisusalt": "fenc",
    "getjwt": "fenc",
    "authwithtoken": "fenc",
    "checktoken": "fenc",
    "refreshjwt": "fenc",
    # The key is the **wire word**, so a transport that reads the form off a
    # command it is about to send finds the legacy alias's row too (§4.6:
    # ``jdev/sys/refreshtoken/…`` is what that builder puts on the socket).
    "refreshtoken": "fenc",
    "killtoken": "fenc",
    "secureddetails": "fenc",
    "ios": "enc",
    "checkuservisupwd": "enc",
    "loxappversion3": "enc",  # the structure download supports enc only [D v16 p. 26]
    "io": "plain",
    "enablebinstatusupdate": "plain",
    "keepalive": "plain",
}

#: The secret-bearing first argument of these words, by command word: the slot
#: that :func:`command_for_log` masks (the same list as the redaction rule set:
#: the hash and token segments of the token commands, ``jdev/sps/ios``,
#: ``checkuservisupwd``, ``keyexchange`` and the ``enc``/``fenc`` payloads).
_SECRET_FIRST_ARG_WORDS: Final[frozenset[str]] = frozenset(
    {
        "keyexchange",
        "enc",
        "fenc",
        "getjwt",
        "gettoken",
        "authwithtoken",
        "checktoken",
        "refreshjwt",
        "refreshtoken",
        "killtoken",
        "ios",
        "checkuservisupwd",
    }
)

#: Envelope words whose hex arguments are secrets (auth.md §5.3, §9.1): the
#: message salt, and the rotation form's previous and next salt.
_SECRET_ENVELOPE_WORDS: Final[dict[str, int]] = {"salt": 1, "nextsalt": 2}


def _command_path(area: str, word: str, *parts: str) -> str:
    """Join one ``jdev/{area}/{word}[/{part}...]`` command path.

    The one spelling of the document's path form: the ``jdev`` prefix, an
    area, the command word, then the document's positional slots in order.
    Parts are interpolated **unchanged** — credential encoding belongs to
    :func:`percent_encode_credential` at the caller, never to this join.
    """
    return "/".join((_JDEV_PREFIX, area, word, *parts))


def io(uuid: str, action: str) -> str:
    """Return ``jdev/sps/io/{uuid}/{action}`` — an ordinary control command.

    [D v16 p. 13 ``jdev/sps/io/{uuid}/{command}``, corpus pin
    ``tests/corpus/sample-minimal/commands.jsonl``]. Outbound the library sends
    the ``jdev/`` spelling; ``dev/`` is inbound-only material (§6.8 of the
    protocol spec).
    """
    return _command_path("sps", "io", uuid, action)


def secured_details(uuid: str) -> str:
    """Return ``jdev/sps/io/{uuid}/securedDetails`` (§6.6).

    The reply carries intercom and audio-zone **stream credentials**, which is
    why this command rides ``fenc`` rather than ``enc`` [D v16 p. 27 + P — with
    request-only encryption the credentials would leave the Miniserver in clear
    on a plain ``ws`` Gen 1 socket]. The result is never logged, serialised or
    cached beyond the session.
    """
    return io(uuid, _SECURED_DETAILS_ACTION)


def ios(hmac_hash: str, uuid: str, action: str) -> str:
    """Return ``jdev/sps/ios/{hash}/{uuid}/{action}`` — a secured control (§6.1).

    Step 5 of the document's own five [D v16 p. 14]. ``hmac_hash`` is the
    visualisation-password hash: a secret that must never reach a key, a log or
    an error (§7.4a, §9.1) — which is why :func:`correlation_key` keys a secured
    command on the uuid alone.
    """
    return _command_path("sps", "ios", hmac_hash, uuid, action)


def keyexchange(encrypted_key_b64: str) -> str:
    """Return ``jdev/sys/keyexchange/{b64}`` — sent **as plain text** (§2.4).

    No ``enc`` wrapper and no salt prefix [D v16 p. 9 step 7; X — Loxone's own
    client sends it with request encryption disabled]; **LC-R.2a-3** observes
    that the plain form is accepted on firmware 17.

    The base64 argument is interpolated **unchanged**: ``+``, ``/`` and ``=``
    appear verbatim, because the document's URI-Component-Encode step belongs
    to the encrypted-command cipher, not to this line (§2.4a) [X — Loxone's own
    client interpolates it raw while it does encode the cipher].
    """
    return _command_path("sys", "keyexchange", encrypted_key_b64)


def getkey2(user: str) -> str:
    """Return the **inner** path ``jdev/sys/getkey2/{user}`` (§3.1).

    The reply answers ``key`` (hex), ``salt`` (hex) and ``hashAlg``
    [D v16 p. 29]. The command rides ``fenc`` (§7.6, owner decision
    2026-11-03), so the wire line is that cipher of this path, not this path.
    ``user`` is a case-sensitive, already-encoded path argument [O].
    """
    return _command_path("sys", "getkey2", user)


def getkey() -> str:
    """Return ``jdev/sys/getkey`` — the challenge without a user salt (§3.1b).

    The bare key request that immediately precedes **every** token-hash command
    (§4.4a); no user slot, and the same line is used whichever wrapper carries
    it. Plain only on the pre-auth token-auth branch, ``fenc`` on an
    authenticated socket (§7.6).
    """
    return _command_path("sys", "getkey")


def _permission_slot(permission: object) -> str:
    """Return the ``permission`` slot of :func:`getjwt`: a whole number, or a refusal.

    The slot carries the permission this client requests — 4 is the app
    permission this library asks for (owner decision D7) [D v16 p. 30]. No
    document names a fraction, a boolean or a negative permission there, and
    ``str(...)`` used to put ``nan``, ``True`` and ``1.5`` on an
    authentication command (finding P.11b-6). So the value is read as a whole
    number — an ``int`` exactly, through the shared reader of this package —
    and anything else refuses with ``LoxoneArgumentError`` and the layer's
    ``argument_out_of_range`` [README §Arguments out of range].

    The gate lives here rather than in ``controls._shared`` because
    ``protocol/`` is the lower layer and may not import the controls: this is
    the same rule, written where it can be reached from an auth command.
    """
    if isinstance(permission, bool):
        msg = f"a boolean is not a permission: {permission!r}"
        raise LoxoneArgumentError(msg, reason="argument_out_of_range")
    whole = as_count(permission)
    if whole is None or whole < 0:
        msg = f"{permission!r} is not a whole permission"
        raise LoxoneArgumentError(msg, reason="argument_out_of_range")
    return str(whole)


def getjwt(
    hmac_hash: str,
    user: str,
    permission: int,
    client_uuid: str,
    info: str,
) -> str:
    """Return ``jdev/sys/getjwt/{hash}/{user}/{permission}/{uuid}/{info}`` (§4.1).

    Slots in that order [D v16 p. 30]: the login hash of §3.2, the encoded user,
    the permission this client requests (4 = app, owner decision D7), this
    client's identity in the Loxone 8-4-4-16 form (:func:`format_client_uuid`)
    and a URL-encoded client description. ``getjwt`` **must** be encrypted —
    a plain ``getjwt`` is answered ``400 Bad Request`` [D v16 p. 30].

    The permission is a whole number and nothing else: ``str(permission)`` used
    to spell ``nan``, ``True`` and ``1.5`` into an authentication command, so
    the slot is read by :func:`_permission_slot` (finding P.11b-6).
    """
    return _command_path("sys", "getjwt", hmac_hash, user, _permission_slot(permission), client_uuid, info)


def authwithtoken(hmac_hash: str, user: str) -> str:
    """Return ``authwithtoken/{hash}/{user}`` — no ``jdev/sys/`` prefix (§4.4).

    The document's authentication command is literally that string [D v16 p. 31].
    The hash slot is the ``tokenHash`` of §3.2; the plain token text has been
    accepted since firmware 11.2 but this library always sends the hashed form
    [P]. Rides ``fenc`` (§7.6).
    """
    return f"authwithtoken/{hmac_hash}/{user}"


def checktoken(hmac_hash: str, user: str) -> str:
    """Return ``jdev/sys/checktoken/{hash}/{user}`` — verify without renewing.

    [D v16 p. 31-32]. Not part of the startup path: the transport asks for it
    only on an already authenticated socket, because before authentication the
    Miniserver answers any command that is not the authenticate-or-acquire-token
    command with ``400`` (§4.4) [D v16 p. 9].
    """
    return _command_path("sys", "checktoken", hmac_hash, user)


def refreshjwt(hmac_hash: str, user: str) -> str:
    """Return ``jdev/sys/refreshjwt/{hash}/{user}`` — the JWT refresh (§4.6).

    [D v16 p. 31]; the floor is firmware 10.2, when JSON Web Tokens arrived
    (§4.9). Rides ``fenc``: its reply is a new token (§7.6).
    """
    return _command_path("sys", "refreshjwt", hmac_hash, user)


def refreshtoken_legacy(hmac_hash: str, user: str) -> str:
    """Return the pre-JWT ``jdev/sys/refreshtoken/{hash}/{user}`` line.

    **Nothing in this library sends it.** The machine has no pre-JWT path
    (§4.9): ``gettoken`` acquisition is unspecified, so the 10.2 floor stands
    and this builder survives only as shipped interface. The shape is the other
    client's pre-JWT refresh form, which carries **no** trailing slash — the
    trailing slash this project once sent was **[I]** and is gone [X,
    ``vendor/Commands.js`` ``TOKEN.REFRESH``]. **F#12** covers the analogous
    doubt for ``killtoken``.
    """
    return _command_path("sys", "refreshtoken", hmac_hash, user)


def killtoken(hmac_hash: str, user: str) -> str:
    """Return ``jdev/sys/killtoken/{hash}/{user}`` with the hashed token (§4.8).

    ``tokenHash = HMAC(key, token)`` [D v16 p. 32], hashed with the key of a key
    request issued immediately before this command (§4.4a). Whether the server
    also requires — or merely tolerates — the raw-token form for JWTs is
    **F#12**; this builder is the single call site that would change.
    """
    return _command_path("sys", "killtoken", hmac_hash, user)


def getvisusalt(user: str) -> str:
    """Return the **inner** path ``jdev/sys/getvisusalt/{user}`` (§6.1).

    The reply answers ``{key, salt, hashAlg}`` for the visualisation-password
    chain [D v16 p. 14]. This library only ever sends it on an authenticated
    socket, where the session key exists, so it rides ``fenc`` (§7.6, owner
    decision WP-G.11) — and because the other client never sends this command at
    all, nothing about its form here is **[X]**.
    """
    return _command_path("sys", "getvisusalt", user)


def checkuservisupwd(hmac_hash: str) -> str:
    """Return ``jdev/sps/checkuservisupwd/{hash}`` — validate without acting (§6.3).

    [D v16 p. 14 + revision history 16.0]. The auth machine never sends it;
    configuration flows do. It embeds a hash derived from the visualisation
    password, so it rides ``enc`` like ``ios``: the hash must not travel in
    clear, and the reply is a code, so response encryption would buy nothing.
    """
    return _command_path("sps", "checkuservisupwd", hmac_hash)


def enablebinstatusupdate() -> str:
    """Return ``jdev/sps/enablebinstatusupdate`` — the websocket-only command.

    [D v16 p. 19; transport §3.5 owns what its ``Code 200`` starts].
    """
    return _command_path("sps", "enablebinstatusupdate")


def loxappversion3() -> str:
    """Return ``jdev/sps/LoxAPPversion3`` — the structure-version request.

    [D v16 p. 8; transport §3.4 owns the caching round trip]. The structure
    download is not an auth command (§7.6); ``enc`` is the only encryption form
    the document allows for it [D v16 p. 26].
    """
    return _command_path("sps", "LoxAPPversion3")


def keepalive() -> str:
    """Return ``keepalive`` — the liveness line (§8.1 of the protocol spec).

    The document's own wording is the bare command [D v16 p. 32], and the
    repository's corpus pins the outbound text line as exactly that
    (``tests/corpus/framing-keepalive/frames.jsonl``). The answer is a binary
    header with identifier 6 and no payload.
    """
    return "keepalive"


def encrypted_command(ciphertext_b64: str, *, form: EncryptionForm = "enc") -> str:
    """Return the wire line that carries an encrypted command (§7.2's wire half).

    ``jdev/sys/enc/{percent-encoded base64 cipher}``, or ``fenc`` when the
    Miniserver must encrypt its response value too [D v16 p. 27]. The two forms
    differ in that one word and nothing else.

    ``ciphertext_b64`` is already the cipher of a plaintext built by
    :func:`aioloxone.protocol.crypto.encryption_plaintext`; this function adds
    no padding, no envelope and no terminator — §7.2 owns those, in one place.
    """
    return _command_path("sys", form, percent_encode_component(ciphertext_b64))


def format_client_uuid(raw: bytes) -> str:
    """Print 128 random bits in the **Loxone 8-4-4-16** form (§4.1, §4.3).

    Lower-case hex of the 16 bytes with dashes after the first three groups and
    a 16-digit undashed tail — the document's own example
    ``098802e1-02b4-603c-ffffeee000d80cfd`` [D v16 p. 30]. That is *not* the RFC
    4122 8-4-4-4-12 spelling and it is not a wire UUID: this value never comes
    off a ``struct``, so no byte swap and no generic UUID stringifier's tail
    applies [P].

    A wrong length is a programming error, so it raises the plain
    :class:`ValueError` the pending ``LoxoneArgumentError`` (contract gate
    CG-G10-8) will subclass — see
    :meth:`aioloxone.protocol.crypto.SessionKey.__post_init__`.
    """
    if len(raw) != _CLIENT_UUID_BYTES:
        message = f"a client identity is {_CLIENT_UUID_BYTES} bytes"
        raise ValueError(message)
    hex_text = raw.hex()
    return f"{hex_text[:8]}-{hex_text[8:12]}-{hex_text[12:16]}-{hex_text[16:20]}{hex_text[20:]}"


def new_client_uuid(*, rng: secrets.SystemRandom | None = None) -> str:
    """Return a fresh client identity: 128 random bits, printed per §4.3.

    The value is generated **once** and persisted for the life of the
    installation — a fresh id per start piles up one stored token per restart in
    the Miniserver's token store [D v16 p. 30 + P]. Persistence belongs to the
    transport (contract gate CG-G10-10 decides where it lives); this function
    only draws the bits, and ``rng`` is injectable so a test is reproducible.
    Any 128 random bits are acceptable: a UUID v4 is an acceptable *generator*
    and its version and variant bits mean nothing to the Miniserver, which
    treats the value as an opaque text key [D p. 30 + P]. It is not a secret,
    but it is not logged either (§4.3, §9.1).
    """
    draw = secrets.token_bytes if rng is None else rng.randbytes
    return format_client_uuid(draw(_CLIENT_UUID_BYTES))


def command_encryption_form(command_word: str, *, pre_auth: bool = False) -> EncryptionForm:
    """Return the form the §7.6 table gives ``command_word``.

    ``pre_auth`` is the single second case in that table: the ``getkey`` of the
    token-auth branch rides a socket on which no session key exists yet, so its
    reply could not be decrypted, and it travels plain [P — Loxone's own client
    likewise issues its one-time-salt fetch with no encryption form and its
    per-command key request with request-and-response encryption only when its
    full-connection-encryption feature is on, read for behaviour 2026-11-03].
    Moving that one cell to ``fenc`` is the one-cell change §7.6 flags; nothing
    else in this table moves with it.

    Unknown words are ``ValueError``, not a silent default to plain: §7.6's
    table must cover every command this package names, and a command that
    arrives without a row has to fail loudly rather than leak in clear
    (auth.md §Improvements, "a new command without a form fails a test").
    """
    word = command_word.lower()
    if word == "getkey" and pre_auth:
        return "plain"
    try:
        return COMMAND_ENCRYPTION_FORM[word]
    except KeyError as exc:
        message = f"no encryption form is documented for command {word!r}"
        raise ValueError(message) from exc


def percent_encode_credential(value: str) -> str:
    """Percent-encode a credential or user name for a path segment (§3.5).

    Nothing is safe beyond the unreserved characters (letters, digits,
    ``-._~``), so ``/``, ``?``, ``#``, ``%`` and a space are always escaped —
    the "URI-Component-Encode" of the document [D v16 p. 27], matching the
    escaping the other client applies with ``encodeURIComponent`` [X]. Encoding
    is UTF-8; whether the device expects latin-1 for non-ASCII names is the open
    question **F#8**, and :data:`aioloxone.protocol.crypto.CREDENTIAL_ENCODING`
    and this function are its two single switch-points.

    Call this **once**, on the raw value, before the builder: the builder
    interpolates what it is given, so the hash chain sees the raw user name
    (``test user``) while the path sees the encoded one (``test%20user``) — the
    pairing ``vectors/auth-commands.json`` (``getjwt-spaced-user-encoded-path``)
    and ``vectors/crypto.json`` (``login-hash-hmac-sha1-spaced-user``) pin
    together [P — WP-G.11 T-70]. Username path segments stay case-sensitive [O].
    """
    return percent_encode_component(value)


def command_word_of_control(control: str) -> str:
    """Return the lower-case command word a reply's ``control`` echo addresses.

    The single extraction point (§7.4); the transport's correlation key comes
    from the same reading (:func:`correlation_key`), never from a second parse.
    Steps, in order:

    1. drop an optional ``salt/{hex}/`` or ``nextSalt/{prev}/{next}/`` envelope
       — the rotation envelope sits **in place of** the salt one, and routing
       never depends on either being present (§7.2, T-70);
    2. accept both ``jdev/`` and ``dev/``: the document states the answer carries
       ``dev`` where the client sent ``jdev`` [D v16 p. 13], the ``jdev`` echo
       appears only in a hand-built synthetic corpus entry, so accepting both is
       this library's tolerance and ``dev/`` is the documented spelling (§6.8)
       [D + P];
    3. ``dev/<area>/<word>/…`` (three or more segments) → **segment 3**, so the
       route prefix is never routing material and ``enablebinstatusupdate`` still
       answers at segment 3;
    4. anything else → **segment 1**, which is how the un-prefixed
       ``authwithtoken/{hash}/{user}`` routes [D v16 p. 31];
    5. an echo that is empty or nothing but an envelope addresses no command:
       :class:`~aioloxone.errors.LoxoneProtocolError` with reason
       ``unroutable-control``, handled as transport §4.2's unsolicited-reply
       diagnostic and never a silent drop.

    The word is always lower-case — words and routes are case-insensitive while
    path **arguments** are not [O] — so one constant set serves every spelling,
    and the comparison is on segment text, never a prefix: ``getkey`` and
    ``getkey2`` are different commands.
    """
    segments = _route_segments(control)
    if not segments:
        raise _unroutable()
    if _is_dev_prefixed(segments):
        return segments[2].lower()
    return segments[0].lower()


def correlation_key(control: str) -> str:
    """Return the key the transport matches a reply against (§7.4a).

    Routing on the word alone collapses commands that must not collapse, so an
    ``io`` reply keys on ``io:<uuid>`` and a secured ``ios`` reply on
    ``ios:<uuid>`` — where the hash segment of ``ios`` is a **secret** and never
    part of the key, never logged, never returned in an error (§9.1). Every
    other word keys on itself, including the outer ``enc``/``fenc`` echo, which
    names no inner command: the transport resolves that key FIFO among the
    outstanding encrypted commands and classifies it from what it sent (§7.5,
    **[I]** — **LC-F.7-2** observes which echo firmware 17 actually returns; a
    client must never *require* the inner one).

    The uuid is lower-cased, matching :func:`command_word_of_control`'s
    case-insensitive reading of routes.
    """
    segments = _route_segments(control)
    if not segments:
        raise _unroutable()
    dev_prefixed = _is_dev_prefixed(segments)
    word = (segments[2] if dev_prefixed else segments[0]).lower()
    offset = 2 if dev_prefixed else 0
    if word == "io":
        return f"io:{_uuid_segment(segments, offset + 1)}"
    if word == "ios":
        # dev/sps/ios/{hash}/{uuid}/{action}: the hash segment is skipped, and
        # it is never named in the error either (§9.1). The slot is then found by
        # shape as well as by position: see :func:`_ios_uuid`.
        return f"ios:{_ios_uuid(segments, offset + 2)}"
    return word


def command_for_log(command: str) -> str:
    """Return ``command`` with every secret slot replaced by ``***`` (§9.1).

    The rule set is the shared redaction rule set, applied to a command path:
    the hash and token segments of ``authwithtoken``, ``getjwt``, ``gettoken``,
    ``refreshjwt``, ``refreshtoken``, ``checktoken``, ``killtoken``,
    ``jdev/sps/ios`` and ``checkuservisupwd``, the ``keyexchange`` payload and
    the ``enc``/``fenc`` payloads — plus the message-salt segments of a
    ``salt/`` or ``nextSalt/`` envelope, since the salt is a secret too (§5.3).

    What survives is what diagnosis needs and nothing else: command words, the
    uuid, the action, the permission, the client identity. No segment is
    truncated into a prefix of a secret — a hash's first characters are still
    the hash's (§9.1). ``aioloxone.redaction`` (contract gate CG-3) is the
    package-wide rule set when it lands; this function is the command-path half
    of it and the transport's only logging entry point for a command line.
    """
    segments = command.split("/")
    out: list[str] = []
    index = 0
    while index < len(segments):
        segment = segments[index]
        lowered = segment.lower()
        out.append(segment)
        index += 1
        hidden = _SECRET_ENVELOPE_WORDS.get(lowered)
        if hidden is None and lowered in _SECRET_FIRST_ARG_WORDS:
            hidden = 1
        for _ in range(hidden or 0):
            if index >= len(segments):
                break
            out.append(_REDACTED)
            index += 1
    return "/".join(out)


#: The one-pass character map behind :func:`text_input_value`: the code point of
#: each escaped character to the escape that replaces it. The map is a
#: :meth:`str.translate` table, so a ``%`` in the text becomes ``%25`` in the same
#: pass that handles ``/``, ``?`` and ``#`` — the escape it inserts can never be
#: re-read as text to escape, which is the whole of the "% first" rule
#: (§controls/inputs.md, ``ctl-in-008``).
_TEXT_INPUT_ESCAPES: Final[dict[int, str]] = {ord("%"): "%25", ord("/"): "%2F", ord("?"): "%3F", ord("#"): "%23"}


def text_input_value(value: str) -> str:
    """Return the final action segment for a ``TextInput`` set (§controls).

    Escape exactly ``%``, ``/``, ``?`` and ``#`` — ``%`` **first**, so an escape
    sequence already in the text cannot masquerade as one — and send everything
    else raw, including non-ASCII text, spaces and punctuation such as
    ``SET(Ap;Fav;4)`` **[I]**; **LC-A.9-5** is the check that would flip this to
    blanket URI encoding, and this helper is that flip's single switch-point. No
    truncation happens library-side. The builder that embeds the result is
    ``aioloxone.controls.inputs.text_input_command``.
    """
    return value.translate(_TEXT_INPUT_ESCAPES)


def _route_segments(control: str) -> list[str]:
    """Return the routing segments of ``control``: envelopes off, ``jdev`` → ``dev``.

    An unusable echo collapses to the empty list so both entry points report the
    same ``unroutable-control`` verdict.
    """
    stripped = strip_salt_prefix(control)
    if not stripped:
        return []
    segments = stripped.split("/")
    if segments[0].lower() == _JDEV_PREFIX:
        segments[0] = _DEV_PREFIX
    return segments


def _is_dev_prefixed(segments: list[str]) -> bool:
    """Return whether ``segments`` is a ``dev/<area>/<word>/…`` route (§7.4 step 3)."""
    return len(segments) >= _DEV_ROUTE_MIN_SEGMENTS and segments[0].lower() == _DEV_PREFIX


def _ios_uuid(segments: list[str], position: int) -> str:
    """Return the control uuid of an ``ios`` echo, by slot first and then by shape.

    The documented echo is ``dev/sps/ios/{hash}/{uuid}/{action}`` (§6.1), but a
    reply that omits the hash slot puts the uuid one segment earlier — pinned by
    ``routing-ios-without-hash-keys-on-uuid`` — and keying that reply on the
    *action* word would fold every control of one type together, the collision
    §7.4a exists to prevent. So: the documented slot when it holds a uuid, then a
    uuid-shaped segment after it, then ``unroutable-control``. The reading is
    positional only: no secret is compared by value and no segment is echoed in an
    error (§9.1).
    """
    for candidate in (segments[position : position + 1], segments[position + 1 :]):
        for segment in candidate:
            if _is_uuid_text(segment):
                return segment.lower()
    raise _unroutable()


def _is_uuid_text(text: str) -> bool:
    """Return whether ``text`` is 32 hex digits in either hyphenation (§4.3.

    Both spellings occur on this protocol: RFC 4122's 8-4-4-4-12 (36 characters)
    and Loxone's own 8-4-4-16 (35), so the shape test accepts both lengths.
    """
    body = text.replace("-", "")
    if len(text) not in (_UUID_TEXT_LENGTH, _UUID_TEXT_LENGTH_LOXONE):
        return False
    if len(body) != _UUID_HEX_LENGTH:
        return False
    return all(char in "0123456789abcdefABCDEF" for char in body)


def _uuid_segment(segments: list[str], position: int) -> str:
    """Return the lower-cased uuid at ``position``, or an ``unroutable-control`` raise."""
    if position >= len(segments) or not segments[position]:
        raise _unroutable()
    return segments[position].lower()


def _unroutable() -> LoxoneProtocolError:
    """Return the error for an echo that addresses no command (§7.4 step 5)."""
    message = "a reply addresses no command"
    return LoxoneProtocolError(message, reason="unroutable-control")


#: The two hyphenated uuid text lengths this protocol prints (§4.3, and the
#: count of hex digits underneath either hyphenation.
_UUID_TEXT_LENGTH: Final[int] = 36
_UUID_TEXT_LENGTH_LOXONE: Final[int] = 35
_UUID_HEX_LENGTH: Final[int] = 32
