"""Sans-I/O protocol core.

Framing, LL envelopes, binary value/text/daytimer/weather tables, AES/RSA
key exchange, the token/JWT state machine and command builders. May import
only the standard library and ``cryptography``: no asyncio, aiohttp,
sockets, files, clocks or logging (AGENTS.md rule 4). Framing, tables and
LL envelopes arrived with work package A.3 (``framing.py``, ``tables.py``,
``ll.py``, ``messages.py``, ``timebase.py``); crypto, the token state
machine and command builders arrive with A.4.
"""
