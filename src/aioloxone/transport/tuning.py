"""Every tunable of the transport layer, in one module (`docs/spec/transport.md` §6.4).

The pump, the websocket channel, the HTTP helper and the session import these
names; none of the values is written a second time anywhere in the library
(WP-R §5.3, transport §10 "the liveness constants — one tuning module"). A
tuning change is one commit to this file.

Every value here is a client policy [P] unless its comment names a document
fact; the server-side rules they are sized against are cited where they apply.
"""

from __future__ import annotations

from typing import Final

from aioloxone.protocol import const

__all__ = [
    "AUTH_ESCALATION_MIN_FAILURES",
    "AUTH_ESCALATION_MIN_SECONDS",
    "BACKOFF_BASE_SECONDS",
    "BACKOFF_CAP_SECONDS",
    "BACKOFF_RESET_MIN_SECONDS",
    "COMMAND_TIMEOUT",
    "DISPATCH_BACKLOG_WARN",
    "FILE_TIMEOUT",
    "HTTP_CONNECT_TRIES",
    "HTTP_REQUEST_TIMEOUT",
    "HTTP_RETRY_BASE_DELAY",
    "INITIAL_TABLES_WINDOW",
    "JITTER_MAX",
    "JITTER_MIN",
    "KEEPALIVE_INTERVAL",
    "MAX_FETCH_BYTES",
    "MAX_MESSAGE_SIZE",
    "OPEN_TIMEOUT",
    "READ_TIMEOUT",
    "SECURED_COMMAND_TIMEOUT",
    "VERIFY_TIMEOUT",
    "WS_CLOSE_TIMEOUT",
]

#: Seconds between two ``keepalive`` commands. The Miniserver closes a socket
#: that sent nothing for more than 5 minutes [D v16 p. 32]; the client must send
#: at least every 60 s and ships 30 s (transport §6.2) [P].
KEEPALIVE_INTERVAL: Final[float] = 30.0

#: Seconds without **any** inbound frame before the watchdog closes the socket
#: with a timeout reason (transport §6.3) [P].
READ_TIMEOUT: Final[float] = 90.0

#: Seconds the websocket handshake may take (transport §6.4) [P].
OPEN_TIMEOUT: Final[float] = 10.0

#: Seconds the closing handshake may take before the socket is dropped [P].
WS_CLOSE_TIMEOUT: Final[float] = 5.0

#: Seconds one command waits for its LL reply (transport §5.1, the §6.3 family) [P].
COMMAND_TIMEOUT: Final[float] = 10.0

#: Seconds the structure-file download may take on the socket (transport §3.4);
#: a large project's file is several megabytes [P].
FILE_TIMEOUT: Final[float] = 60.0

#: Default read-back window the command builders hand :class:`aioloxone.contract.VerifySpec`
#: (transport §5.2; the package prompt names 3 s) [P].
VERIFY_TIMEOUT: Final[float] = 3.0

#: The bootstrap GET budget triple (transport §3.3): per-request timeout, total
#: tries (two retries), and the exponential base (1 s, then 2 s) [P].
HTTP_REQUEST_TIMEOUT: Final[float] = 10.0
HTTP_CONNECT_TRIES: Final[int] = 3
HTTP_RETRY_BASE_DELAY: Final[float] = 1.0

#: Seconds after the ``enablebinstatusupdate`` acknowledgement in which the value
#: and the text table must both arrive (transport §3.5; the order is [I] LC-A.5-2) [P].
INITIAL_TABLES_WINDOW: Final[float] = 5.0

#: The websocket message bound handed to aiohttp, in bytes (transport §6.5): it
#: must hold the structure file, which rides the same socket as one text message
#: (transport §3.4), and the biggest initial table a large synthetic house
#: produces (protocol §10.4). aiohttp accepts a message only when it is strictly
#: smaller than this, so the largest accepted message is 67,108,863 bytes [O —
#: pinned aiohttp 3.14.5, measured on loopback, P.7b]. No real file size is
#: recorded here, so the value is a decision with no measured margin; the largest
#: file a real Miniserver serves is **LC-P.7-1** (open) [P].
MAX_MESSAGE_SIZE: Final[int] = const._MAX_MESSAGE_SIZE  # noqa: SLF001 - the sans-I/O decoder cannot import transport

#: The largest device file one fetch may read (transport §5.7) [P].
MAX_FETCH_BYTES: Final[int] = 8 * 1024 * 1024

#: Queued subscriber deliveries at which the session logs one WARNING (transport
#: §4.4.7); it re-arms once the queue is empty. Room for two initial tables of a
#: large house (protocol §10.4: at least 5,000 states each) [P].
DISPATCH_BACKLOG_WARN: Final[int] = 10_000

#: The reconnect schedule's base and cap and the jitter bounds (transport §7.3);
#: :mod:`aioloxone.transport.policy` reads them from here [P].
BACKOFF_BASE_SECONDS: Final[float] = 1.0
BACKOFF_CAP_SECONDS: Final[float] = 300.0
JITTER_MIN: Final[float] = 0.5
JITTER_MAX: Final[float] = 1.0

#: Seconds a pass must stay connected before its ending counts as a new outage
#: and the schedule starts over (transport §7.3, review M8): a pass that drops
#: sooner keeps advancing it, so a flapping Miniserver cannot draw one full
#: login per second. `close` 4004/4005 (`reset_backoff`) still reset at once:
#: they are the device saying the outage is over. [P]
BACKOFF_RESET_MIN_SECONDS: Final[float] = 60.0

#: The transient-401 escalation window (transport §7.5): a credentials rejection
#: during password login escalates to ``AUTH_REQUIRED`` only after at least this
#: many consecutive failures **and** at least this many seconds since the first
#: of them. Both bounds are [I] — shaped by the 2026-09-02 incident, not
#: measured; the open check is **LC-R.2d-2**, and a change is one value here.
AUTH_ESCALATION_MIN_FAILURES: Final[int] = 5
AUTH_ESCALATION_MIN_SECONDS: Final[float] = 300.0

#: The secured-command queue's no-late-commands bound (transport §5.3, auth §6.4).
#: Its one written value is the auth constant; this is the same object, re-exported
#: so the transport reads every tunable from one module.
SECURED_COMMAND_TIMEOUT: Final[int] = const.SECURED_COMMAND_TIMEOUT
