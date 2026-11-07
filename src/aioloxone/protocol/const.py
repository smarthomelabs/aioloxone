# Interface stub written by scripts/r3/build-lane-repo.sh (WP-H.2). The
# implementation is absent by design: this repository never held a derived
# body (WP-R R.3, red-team A-1/A-2). Signatures are the committed snapshot
# bytes; module-level constants bind a placeholder sentinel of their type
# (values the snapshot carries are kept verbatim) so package imports
# resolve; every function body raises so a stale cross-lane import fails
# loudly instead of answering None. Imports the snapshot needs only for
# annotations may sit under TYPE_CHECKING to keep the stub import graph
# acyclic (round 2: the snapshot import set is a superset of what the
# real modules execute at runtime, and that superset cycles). ruff: noqa

from __future__ import annotations

from typing import Final

__all__ = ['AES_KEY_SIZE', 'IV_BYTES', 'SALT_BYTES', 'SALT_MAX_USE_COUNT', 'SALT_MAX_AGE_SECONDS', 'SECURED_COMMAND_TIMEOUT', 'TOKEN_PERMISSION', 'MAX_REFRESH_DELAY', 'TOKEN_REFRESH_MAX_FAILURES', 'TOKEN_REUSE_MIN_SECONDS', 'JSON_WEB_MIN_FIRMWARE', 'CLIENT_UUID', 'CLIENT_INFO']

AES_KEY_SIZE: Final[int] = 0
IV_BYTES: Final[int] = 0
SALT_BYTES: Final[int] = 0
SALT_MAX_USE_COUNT: Final[int] = 0
SALT_MAX_AGE_SECONDS: Final[Incomplete] = None
SECURED_COMMAND_TIMEOUT: Final[int] = 0
TOKEN_PERMISSION: Final[int] = 0
MAX_REFRESH_DELAY: Final[Incomplete] = None
TOKEN_REFRESH_MAX_FAILURES: Final[int] = 0
TOKEN_REUSE_MIN_SECONDS: Final[int] = 0
JSON_WEB_MIN_FIRMWARE: Final[Incomplete] = None
CLIENT_UUID: Final[str] = ''
CLIENT_INFO: Final[str] = ''
