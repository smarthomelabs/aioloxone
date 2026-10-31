"""Sans-I/O protocol core.

Framing, LL envelopes, binary value/text/daytimer/weather tables, AES/RSA
key exchange, the token/JWT state machine and command builders. May import
only the standard library and ``cryptography``: no asyncio, aiohttp, sockets,
files, clocks or logging (AGENTS.md rule 4). Filled by work packages A.3
and A.4.
"""
