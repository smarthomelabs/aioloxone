"""Test kit shipped with the library.

Two things live here, and both ship *in the package* so the Home Assistant
integration can use them without a dev extra:

* the conformance-corpus loader (:mod:`aioloxone.testing.corpus`, format:
  ``docs/corpus.md``) and the frame replayer (:mod:`aioloxone.testing.replay`),
  added by work package A.2/A.3;
* the wire-level fake Miniserver (:mod:`aioloxone.testing.server`, added by
  work package A.5): a real aiohttp HTTP + ``/ws/rfc6455`` server that
  performs the key exchange, token auth, secured commands and binary framing,
  injects faults and replays a corpus entry.

Importing this package never imports ``pytest``: the fixtures
(``fake_miniserver``, ``fake_miniserver_factory``) live in
:mod:`aioloxone.testing.pytest_plugin` and arrive through the ``pytest11``
entry point, so a test run gets them by installing ``aioloxone`` and a library
import stays free of test dependencies.

Usage from the library and from the integration:

.. code-block:: python

    from aioloxone.testing import FakeMiniserverConfig, run_fake_miniserver

    async with run_fake_miniserver(FakeMiniserverConfig(seed=7)) as fake:
        await session.ws_connect(fake.ws_url)
        fake.push(SWITCH_STATE_UUID, 1.0)
        assert [command.command for command in fake.sent] == ["keepalive"]

See ``docs/testing/fake-miniserver.md`` for the fixtures, the fault list and
the table of modelled protocol behaviours with their evidence tags.
"""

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
    SentCommand,
    UserAccount,
    run_fake_miniserver,
)
from .structures import default_states, default_structure

__all__ = [  # noqa: RUF022 - grouped by layer, not alphabet
    "AuthMode",
    "CommandRecord",
    "Corpus",
    "CorpusError",
    "CorpusFrame",
    "CorpusMeta",
    "ExpectedEvent",
    "FakeMiniserver",
    "FakeMiniserverConfig",
    "FakeMiniserverFactory",
    "EchoRule",
    "Fault",
    "SentCommand",
    "UserAccount",
    "decode_frames",
    "default_states",
    "default_structure",
    "load_all_corpora",
    "load_corpus",
    "run_fake_miniserver",
    "to_expected",
]
