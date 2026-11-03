import pytest
from .server import FakeMiniserver, FakeMiniserverConfig, FakeMiniserverFactory as FakeMiniserverFactory
from collections.abc import AsyncIterator

__all__ = ['FakeMiniserverFactory', 'fake_miniserver_config', 'fake_miniserver_factory', 'fake_miniserver']

@pytest.fixture
def fake_miniserver_config() -> FakeMiniserverConfig: ...
@pytest.fixture
async def fake_miniserver_factory() -> AsyncIterator[FakeMiniserverFactory]: ...
@pytest.fixture
async def fake_miniserver(request: pytest.FixtureRequest) -> AsyncIterator[FakeMiniserver]: ...
