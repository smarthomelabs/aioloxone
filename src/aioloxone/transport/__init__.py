"""Asyncio transport over the caller's ``aiohttp.ClientSession``.

Supervisor with backoff, keepalive watchdog, close-code policy,
secured-command FIFO and the token persistence callback. Filled by work
packages A.6 and A.7.
"""
