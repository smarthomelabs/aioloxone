"""``aioloxone web``: the live control tree on a loopback-only web page.

Two security rules of this library, pinned by ``tests/cli/test_web.py``:

* **Loopback only.** The server binds ``127.0.0.1`` and nothing else; there
  is no option to bind another address.
* **No foreign ``Host`` header.** A page on another site can make the browser
  resolve its own name to ``127.0.0.1`` (DNS rebinding) and read this page as
  same-origin. Every request whose ``Host`` is not ``localhost``,
  ``127.0.0.1`` or ``[::1]`` — with the bound port, or none — is answered
  ``400`` before any handler runs (:func:`host_allowed`).

The page shows the same tree as ``aioloxone pretty``; credential states show
the redaction marker, never a value (:func:`~aioloxone.cli.formatters.shown_value`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

from aiohttp import web

from . import formatters

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aioloxone.contract import StateValue
    from aioloxone.structure import Structure

__all__ = ["LOOPBACK", "LiveView", "bound_port", "create_app", "host_allowed", "serve"]

#: The only address the web view binds.
LOOPBACK: Final[str] = "127.0.0.1"
_ALLOWED_HOSTS: Final[frozenset[str]] = frozenset({"localhost", "127.0.0.1", "[::1]"})
_SECURITY_HEADERS: Final[dict[str, str]] = {
    "Content-Security-Policy": "default-src 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
_PAGE: Final[str] = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>aioloxone</title></head>
<body><h1>aioloxone (read-only)</h1><pre id="tree">loading…</pre>
<script src="/app.js"></script></body></html>
"""
_SCRIPT: Final[str] = """async function refresh() {
  const response = await fetch('/api/tree');
  const rooms = await response.json();
  const lines = [];
  const control = (node, depth) => {
    const pad = '  '.repeat(depth);
    lines.push(pad + (node.name || node.uuid) + ' [' + node.type + ']');
    for (const s of node.states) lines.push(pad + '  ' + s.name + ' = ' + s.value);
    for (const sub of node.sub_controls || []) control(sub, depth + 1);
  };
  for (const room of rooms) { lines.push(room.room); for (const c of room.controls) control(c, 1); }
  document.getElementById('tree').textContent = lines.join('\\n');
}
refresh();
setInterval(refresh, 2000);
"""


def host_allowed(host: str | None, port: int) -> bool:
    """Return whether a ``Host`` header names this loopback server.

    Args:
        host: The request's ``Host`` header, as sent.
        port: The port the server is bound to.

    Returns:
        ``True`` for ``localhost``, ``127.0.0.1`` or ``[::1]``, bare or with
        ``:<port>``; ``False`` for anything else, including a missing header.
    """
    if not host:
        return False
    value = host.strip().lower()
    if value.endswith("]") or ":" not in value:  # no port: a bare name, or a bracketed IPv6 literal
        name, given = value, ""
    else:
        name, _, given = value.rpartition(":")
    if given and not (given.isdigit() and int(given) == port):
        return False
    return name in _ALLOWED_HOSTS


@dataclass(slots=True)
class LiveView:
    """The values the page shows, kept current by the session's subscriptions."""

    structure: Structure
    selected: frozenset[str] | None = None
    values: dict[str, object] = field(default_factory=dict)

    def updater(self, uuid: str) -> Callable[[StateValue], None]:
        """Return the subscriber callback that stores ``uuid``'s value."""
        key = uuid.lower()

        def update(state: StateValue) -> None:
            self.values[key] = state.value

        return update

    def tree(self) -> list[dict[str, object]]:
        """Return the current tree (credential values redacted)."""
        return formatters.control_tree(self.structure, self.values, selected=self.selected)


def _local_port(request: web.Request) -> int | None:
    transport = request.transport
    sockname = transport.get_extra_info("sockname") if transport is not None else None
    return int(sockname[1]) if sockname else None


@web.middleware
async def _guard(
    request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
) -> web.StreamResponse:
    port = _local_port(request)
    if port is None or not host_allowed(request.headers.get("Host"), port):
        return web.Response(status=400, text="foreign Host header refused\n")
    response = await handler(request)
    response.headers.update(_SECURITY_HEADERS)
    return response


def create_app(view: LiveView) -> web.Application:
    """Build the web application: ``/``, ``/app.js`` and ``/api/tree``, behind the Host guard."""

    async def page(_request: web.Request) -> web.Response:
        return web.Response(text=_PAGE, content_type="text/html")

    async def script(_request: web.Request) -> web.Response:
        return web.Response(text=_SCRIPT, content_type="application/javascript")

    async def tree(_request: web.Request) -> web.Response:
        return web.json_response(view.tree())

    app = web.Application(middlewares=[_guard])
    app.router.add_get("/", page)
    app.router.add_get("/app.js", script)
    app.router.add_get("/api/tree", tree)
    return app


async def serve(view: LiveView, port: int) -> web.AppRunner:
    """Start the web view on ``127.0.0.1:port`` (``0`` picks a free port); the caller cleans up the runner."""
    runner = web.AppRunner(create_app(view))
    await runner.setup()
    site = web.TCPSite(runner, host=LOOPBACK, port=port)
    await site.start()
    return runner


def bound_port(runner: web.AppRunner) -> int:
    """Return the port a started runner listens on."""
    return int(runner.addresses[0][1])
