"""Command builders — every text command the library sends, as strings.

Sans-I/O (WP-A.4): each builder returns exactly the path the Miniserver
sees; encryption wrapping is :func:`aioloxone.protocol.crypto.encrypt_command`,
sending is the transport (A.6). Every command name is tagged and comes
from *Communicating with the Miniserver* v16.0 (pages in comments),
skill ``loxone-protocol`` (reference/transport-and-auth.md), or the fork
at ``d266d8e`` (``connection.py`` / ``const.py`` line numbers).

:func:`command_for_log` is the one redaction rule for outgoing commands;
payload-side redaction lives in ``aioloxone.redaction``.
"""

from __future__ import annotations

import urllib.parse

__all__ = [
    "authwithtoken",
    "checktoken",
    "checkuservisupwd",
    "command_for_log",
    "enablebinstatusupdate",
    "getjwt",
    "getkey2",
    "getvisusalt",
    "io",
    "ios",
    "keepalive",
    "keyexchange",
    "killtoken",
    "loxappversion3",
    "percent_encode_credential",
    "refreshjwt",
    "refreshtoken_legacy",
    "secured_details",
    "text_input_value",
]

_REDACTION = "…"


def io(uuid: str, action: str) -> str:
    """Plain state command ``jdev/sps/io/{uuid}/{action}``. [D p. 15]."""
    return f"jdev/sps/io/{uuid}/{action}"


def ios(hmac_hash: str, uuid: str, action: str) -> str:
    """Secured state command ``jdev/sps/ios/{hash}/{uuid}/{action}``. [D p. 34]."""
    return f"jdev/sps/ios/{hmac_hash}/{uuid}/{action}"


def keyexchange(encrypted_key_b64: str) -> str:
    """Send the RSA-encrypted session key. [D p. 25].

    ``encrypted_key_b64`` is the output of
    :func:`aioloxone.protocol.crypto.rsa_encrypt_session_key`.
    """
    return f"jdev/sys/keyexchange/{encrypted_key_b64}"


def getkey2(user: str) -> str:
    """Request ``{key, salt, hashAlg}`` for ``user``. [D p. 29].

    ``{user}`` is a path argument and therefore *case-sensitive* and
    percent-encoded by the caller (:func:`percent_encode_credential`) —
    command words are case-insensitive, arguments are not [O].
    """
    return f"jdev/sys/getkey2/{user}"


def getjwt(hmac_hash: str, user: str, permission: int, client_uuid: str, info: str) -> str:
    """Request a JSON web token. [D p. 30].

    Must be sent **encrypted** — a plain ``getjwt`` is declined with
    ``400 Bad Request`` [D p. 30]. The ``?tokenHash=true`` /
    ``?authHash=True`` parameters of p. 30 only apply when a token buys
    the next token; our flow re-authenticates with the password instead
    (docs/protocol/auth.md).
    """
    return f"jdev/sys/getjwt/{hmac_hash}/{user}/{permission}/{client_uuid}/{info}"


def authwithtoken(hmac_hash: str, user: str) -> str:
    """Authenticate the websocket with a stored token. [D p. 31].

    ``hmac_hash`` is ``HMAC(getkey-key, token)`` — the token hash, not
    the password hash. The fork sends this plain in its path but our
    policy encrypts every auth command (see ``AuthMachine``).
    """
    return f"authwithtoken/{hmac_hash}/{user}"


def refreshjwt(hmac_hash: str, user: str) -> str:
    """Refresh a JSON web token (fw ≥ 10.2). [D p. 31]."""
    return f"jdev/sys/refreshjwt/{hmac_hash}/{user}"


def refreshtoken_legacy(hmac_hash: str, user: str) -> str:
    """Refresh with the legacy command (fw < 10.2); converts to a JWT. [D p. 29/31].

    The trailing ``/`` on the command word is load-bearing: without
    it the hash is glued onto the word
    (``jdev/sys/refreshtoken<hash>/…``). The fork's current constant
    carries the slash and its comment documents that historical bug
    (``const.py:75``; R4 §2.5 — caught by the fork's own test).
    """
    return f"jdev/sys/refreshtoken/{hmac_hash}/{user}"


def checktoken(hmac_hash: str, user: str) -> str:
    """Check a token's validity without renewing it. [D p. 31-32].

    Used at connect instead of a blind refresh (R4 §5 M11).
    """
    return f"jdev/sys/checktoken/{hmac_hash}/{user}"


def killtoken(hmac_hash: str, user: str) -> str:
    """Invalidate a token explicitly. [D p. 32].

    Documented form is the *token hash*; the fork sent the raw token
    (``connection.py:951-963``, VERIFY note) — open question F#12 in
    ``LIVE-CHECKS.md`` decides between them. Send **encrypted** [D p. 32].
    """
    return f"jdev/sys/killtoken/{hmac_hash}/{user}"


def getvisusalt(user: str) -> str:
    """Request the visualisation ``{key, salt, hashAlg}`` challenge. [D p. 34]."""
    return f"jdev/sys/getvisusalt/{user}"


def checkuservisupwd(hmac_hash: str) -> str:
    """Validate a visualisation-password hash without acting (fw ≥ 16.0). [D p. 34]."""
    return f"jdev/sps/checkuservisupwd/{hmac_hash}"


def enablebinstatusupdate() -> str:
    """Subscribe to binary value/text/daytimer/weather tables. [D p. 20-23]."""
    return "jdev/sps/enablebinstatusupdate"


def loxappversion3() -> str:
    """Ask the structure-file version for the cache check. [D p. 12]."""
    return "jdev/sps/LoxAPPversion3"


def keepalive() -> str:
    """Keep the socket alive (reply: header identifier 6). [D p. 32]."""
    return "keepalive"


def secured_details(uuid: str) -> str:
    """Read a control's ``securedDetails`` (intercom video/SIP). [D p. 34].

    Must be requested **encrypted**; the result is credentials and is
    never logged or cached beyond the session (contract decision 1).
    """
    return f"jdev/sps/io/{uuid}/securedDetails"


def command_for_log(command: str) -> str:
    """Redact every secret from a command for the debug log. [O].

    Port of the fork's ``command_for_log`` (``connection.py:108-128``):
    every token/auth command carries a secret — a token, an HMAC, a key —
    so only the command path survives (``jdev/sys/killtoken/…``). Plain
    ``jdev/sps/io/…`` commands carry no secret and stay readable, which
    is what a debug log is for; note a ``TextInput`` value inside such a
    command is user text and travels with it.
    """
    if command.startswith("jdev/sps/io/"):
        return command
    keep = 3 if command.startswith(("jdev/", "dev/")) else 1
    parts = command.split("/")
    path = "/".join(parts[:keep])
    return f"{path}/{_REDACTION}" if len(parts) > keep else path


def percent_encode_credential(value: str) -> str:
    """Percent-encode a credential (username) for use inside a command. [I].

    Fork rule (``connection.py:218-229`` API-12): the hash is always
    taken over the *raw UTF-8* value; only the command path is encoded.
    VERIFY [I]: we encode UTF-8 (``"Ége"`` → ``"%C3%89ge"``); community
    knowledge points at latin-1 — F#8 in ``LIVE-CHECKS.md`` is the open
    live check, and this helper is the single place to flip.
    """
    return urllib.parse.quote(value, safe="")


def text_input_value(value: str) -> str:
    """Encode a ``TextInput`` value for the command path. [O].

    Only what breaks the path is encoded, ``%`` first so an existing
    escape cannot masquerade: ``%``, ``/``, ``?``, ``#``. Everything else
    goes out raw, including non-ASCII ("Küche 21°C") — the structure
    file spells ``{uriEncodedReason}`` only where it wants encoding, and
    the fork history (WP-7.3 relaxed by WP-7.8, upstream ``6911e14``)
    shows full ``quote()`` broke raw-text commands (F#31).
    """
    encoded = value
    for char, escape in (("%", "%25"), ("/", "%2F"), ("?", "%3F"), ("#", "%23")):
        encoded = encoded.replace(char, escape)
    return encoded
