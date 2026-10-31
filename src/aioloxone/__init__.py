"""aioloxone: async, typed client library for the Loxone Miniserver.

Pre-alpha. Version 0.0.1 is a placeholder that reserves the PyPI name: the
public surface is still empty. The session contract arrives with work package
A.2 (`docs/contract.md`), the sans-I/O protocol core with A.3/A.4, the
transport with A.6/A.7 and the typed structure model with A.8 onwards.

The library speaks HTTP and the websocket exclusively through an
`aiohttp.ClientSession` owned by the caller and never imports Home Assistant.
"""

from importlib.metadata import PackageNotFoundError, version

__all__: list[str] = []

try:
    __version__ = version("aioloxone")
except PackageNotFoundError:  # pragma: no cover - running from a bare source checkout
    __version__ = "0.0.0+unknown"
