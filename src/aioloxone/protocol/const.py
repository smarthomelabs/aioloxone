"""Protocol constants for crypto, auth and secured commands (WP-A.4).

Every value carries a source comment; evidence tags follow skill
``loxone-protocol``. Fork paths are relative to ``PyLoxone@d266d8e``,
``custom_components/loxone/pyloxone_api/``.
"""

from __future__ import annotations

from typing import Final

__all__ = [
    "AES_KEY_SIZE",
    "CLIENT_INFO",
    "CLIENT_UUID",
    "IV_BYTES",
    "JSON_WEB_MIN_FIRMWARE",
    "MAX_REFRESH_DELAY",
    "SALT_BYTES",
    "SALT_MAX_AGE_SECONDS",
    "SALT_MAX_USE_COUNT",
    "SECURED_COMMAND_TIMEOUT",
    "TOKEN_PERMISSION",
    "TOKEN_REFRESH_MAX_FAILURES",
    "TOKEN_REUSE_MIN_SECONDS",
]

#: [D] AES-256 session key size in bytes (Communicating with the Miniserver
#: v16.0 p. 27 "AES-256 key"; fork ``const.py:41``).
AES_KEY_SIZE: Final = 32

#: [D] AES-CBC initialisation vector size in bytes (fork ``const.py:40``).
IV_BYTES: Final = 16

#: [O] Size of the rotating command salt in bytes (fork ``const.py:43``;
#: the Miniserver accepts any hex salt, this is the value that worked).
SALT_BYTES: Final = 16

#: [O] Rotate the command salt after this many uses (fork ``const.py:45``,
#: ``connection.py:777-788``).
SALT_MAX_USE_COUNT: Final = 100

#: [O] Rotate the command salt after this many seconds (1 h; fork
#: ``const.py:44``).
SALT_MAX_AGE_SECONDS: Final = 60 * 60

#: [policy] Seconds a secured command may wait for its ``getvisusalt``
#: reply before it is dropped instead of sent late — a gate must never
#: open long after the user asked (fork ``const.py:48``,
#: ``connection.py:886-905``).
SECURED_COMMAND_TIMEOUT: Final = 30

#: [D] JWT token permission to request. 2 = web permission (hours),
#: 4 = app permission (weeks). Decided 2026-11-01 (decision D7,
#: docs/contract.md "Decisions from the owner's contract review"): we ask
#: for 4, persist the token, keep it across reloads and kill it only on
#: entry removal. The fork asked for 2 (``const.py:56``).
TOKEN_PERMISSION: Final = 4

#: [X] Refresh at ``min(0.9 * remaining, 1 day)`` — the day cap is
#: lxcommunicator's ``MAX_REFRESH_DELAY`` (R4 §6.1; fork ``const.py:58``
#: carried the same cap).
MAX_REFRESH_DELAY: Final = 60 * 60 * 24

#: [policy] Failed token refreshes tolerated before the session gives up
#: (fork ``const.py:25``). Failing never kills the stored token (M11).
TOKEN_REFRESH_MAX_FAILURES: Final = 3

#: [O] A stored token is reused only while it has more than this many
#: seconds to live; otherwise log in with the password (fork
#: ``connection.py:2203``).
TOKEN_REUSE_MIN_SECONDS: Final = 100

#: [D] Firmware that introduced the JSON-web token commands
#: (``getjwt``/``refreshjwt``); older firmware refreshes with the legacy
#: ``jdev/sys/refreshtoken/`` — note the trailing slash, without it the
#: hash glued straight onto the command word (fork ``const.py:75``,
#: R4 §2.5). Communicating with the Miniserver v16.0 p. 29.
JSON_WEB_MIN_FIRMWARE: Final = (10, 2)

#: Fixed client identity for token requests [D p. 30: the ``{uuid}``
#: identifies the client and must be stable per client installation].
#: Generated once for aioloxone (v4) and committed; deliberately *not*
#: the fork's ``edfc5f9a-…`` id (R8 §1.1: a token issued to another
#: client is never reused across the domain switch).
CLIENT_UUID: Final = "61fd02e3-4736-4e9a-9ec6-66cfe1751a3f"

#: [D p. 30] URL-encoded client description sent with ``getjwt``.
CLIENT_INFO: Final = "aioloxone"
