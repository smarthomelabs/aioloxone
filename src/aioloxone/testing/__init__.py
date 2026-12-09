"""Test kit shipped with the library.

Two things live here, and both ship *in the package* so the Home Assistant
integration can use them without a dev extra:

* the conformance-corpus loader (:mod:`aioloxone.testing.corpus`, format:
  ``docs/corpus.md``) and the frame replayer (:mod:`aioloxone.testing.replay`),
  added by work package A.2/A.3;
* the wire-level fake Miniserver (:mod:`aioloxone.testing.server`, added by
  work package A.5): a real aiohttp HTTP + ``/ws/rfc6455`` server that
  performs the key exchange, token auth, secured commands and binary framing,
  injects faults and replays a corpus entry;
* the in-memory fake client (:mod:`aioloxone.testing.client`, added by work
  package P.10): :class:`~aioloxone.testing.client.FakeClient` is the public
  session surface of :class:`aioloxone.contract.MiniserverSession` with no
  socket and no crypto, steered by the same structure document, the same
  ``push``/``feed``/``echo`` vocabulary and the same ``Fault`` enumeration as
  the wire fake (``docs/spec/testing.md`` §12).

Importing this package never imports ``pytest``: the fixtures
(``fake_miniserver``, ``fake_miniserver_factory``, ``miniserver_client_session``,
``miniserver_harness``) live in :mod:`aioloxone.testing.pytest_plugin`, which a
consumer names in its own ``conftest.py`` (``pytest_plugins =
["aioloxone.testing.pytest_plugin"]``). There is no ``pytest11`` entry point, so
installing the library adds no plugin to anyone else's test run (finding L-M19),
and a library import stays free of test dependencies.

Usage from the library and from the integration:

.. code-block:: python

    from aioloxone.testing import FakeMiniserverConfig, run_fake_miniserver

    async with run_fake_miniserver(FakeMiniserverConfig(seed=7)) as fake:
        async with session.ws_connect(fake.ws_url, protocols=("remotecontrol",)) as ws:
            await ws.send_str("keepalive")
            await ws.receive()  # the identifier-6 header, no body (protocol §8.1)
        assert [command.command for command in fake.sent] == ["keepalive"]

The behaviour is specified in ``docs/spec/testing.md``: the rules the fake
honours (§2, restated in :mod:`aioloxone.testing.server`'s docstring), the
knobs that deviate from firmware on purpose (§3), the fault list (§4), the
corpus replay (§6) and the pytest plugin pairing (§7).
"""

import importlib as _importlib
from typing import TYPE_CHECKING, Any

from .client import FakeClient
from .corpus import (
    CommandRecord,
    Corpus,
    CorpusError,
    CorpusFrame,
    CorpusMeta,
    ExpectedEvent,
    load_all_corpora,
    load_corpus,
)
from .replay import decode_frames, to_expected
from .server import (
    AuthMode,
    EchoRule,
    FakeMiniserver,
    FakeMiniserverConfig,
    FakeMiniserverFactory,
    Fault,
    LlCode401,
    SentCommand,
    UserAccount,
    run_fake_miniserver,
)
from .structures import (
    CATEGORY_UUID,
    DEFAULT_ICON_UUID,
    DEFAULT_LAST_MODIFIED,
    DIMMER_UUID,
    DIMMER_VALUE_UUID,
    INFO_STATE_UUID,
    INFO_UUID,
    ROOM_UUID,
    SECURED_ACTION_UUID,
    SECURED_UUID,
    SWITCH_ACTION_UUID,
    SWITCH_STATE_UUID,
    SWITCH_UUID,
    TEXT_STATE_UUID,
    TEXT_UUID,
    default_states,
    default_structure,
)

if TYPE_CHECKING:
    from .harness import MiniserverHarness, run_harness

#: ``kit.encoding``: on ``main`` the ``from .encoding import …`` in ``server.py``
#: bound this submodule on the package; ``server.py`` now imports
#: ``aioloxone.protocol.encoding`` directly, so the package binds it itself
#: (review P.0 m30, fix round L.10b item 1). Read, never called;
#: ``tests/test_import_weight.py`` pins the surface in a fresh interpreter
#: against ``tests/fixtures/testing_surface.json``.
encoding = _importlib.import_module(f"{__name__}.encoding")


#: The two names of :mod:`aioloxone.testing.harness`, re-exported **lazily**:
#: the harness imports the client, and the device must stay importable without
#: it (testing §8.5) — ``import aioloxone.testing.server`` runs this package
#: first, so an eager import here would drag the transport in.
_HARNESS_NAMES = frozenset({"MiniserverHarness", "run_harness"})


def __getattr__(name: str) -> Any:
    """Resolve the harness names on first use (PEP 562)."""
    if name in _HARNESS_NAMES:
        from . import harness  # noqa: PLC0415 - deferred on purpose, see _HARNESS_NAMES

        return getattr(harness, name)
    message = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(message)


__all__ = [  # noqa: RUF022 - grouped by layer, not alphabet
    # Synthetic structure ids: the only uuids the fake knows by default, so a
    # test never has to invent one (and never reaches for a real device's).
    "CATEGORY_UUID",
    "DEFAULT_ICON_UUID",
    "DEFAULT_LAST_MODIFIED",
    "DIMMER_UUID",
    "DIMMER_VALUE_UUID",
    "INFO_STATE_UUID",
    "INFO_UUID",
    "ROOM_UUID",
    "SECURED_ACTION_UUID",
    "SECURED_UUID",
    "SWITCH_ACTION_UUID",
    "SWITCH_STATE_UUID",
    "SWITCH_UUID",
    "TEXT_STATE_UUID",
    "TEXT_UUID",
    "AuthMode",
    "CommandRecord",
    "Corpus",
    "CorpusError",
    "CorpusFrame",
    "CorpusMeta",
    "ExpectedEvent",
    "FakeClient",
    "FakeMiniserver",
    "FakeMiniserverConfig",
    "FakeMiniserverFactory",
    "EchoRule",
    "Fault",
    "LlCode401",
    "MiniserverHarness",
    "SentCommand",
    "UserAccount",
    "decode_frames",
    "default_states",
    "default_structure",
    "load_all_corpora",
    "load_corpus",
    "run_fake_miniserver",
    "run_harness",
    "to_expected",
]
