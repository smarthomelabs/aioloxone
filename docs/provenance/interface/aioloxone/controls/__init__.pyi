from _typeshed import Incomplete
from aioloxone.structure.model import Control
from collections.abc import Iterable
from types import MappingProxyType
from typing import Final

__all__ = ['AREA_MODULES', 'build_registry', 'CONTROL_TYPES']

AREA_MODULES: Final[Incomplete]

def build_registry(modules: Iterable[object]) -> dict[str, type[Control]]: ...

CONTROL_TYPES: Final[MappingProxyType[str, type[Control]]]
