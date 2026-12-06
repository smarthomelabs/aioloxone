"""Server-side encoders as the kit has always exposed them (``docs/spec/testing.md`` §2).

The encoders themselves moved to :mod:`aioloxone.protocol.encoding` (review
P.0, finding m30): the fake Miniserver, the anonymiser and tests all need
them, and two of those three must not import the kit. This module keeps the
kit's public names and their behaviour identical — it binds the protocol
module's objects, it does not wrap them, so ``aioloxone.testing.encoding.
encode_header is aioloxone.protocol.encoding.encode_header`` and every
docstring is the protocol module's own.

New code imports :mod:`aioloxone.protocol.encoding`; this path stays for what
already imports it (the kit, the integration's tests) and changes no
signature. The package's ``__init__`` also imports this module, so
``import aioloxone.testing as kit`` keeps binding ``kit.encoding`` exactly as
it did when the encoders lived here.
"""

from __future__ import annotations

from aioloxone.protocol.encoding import (
    encode_daytimer_table,
    encode_header,
    encode_text_table,
    encode_value_table,
    encode_weather_table,
    uuid_to_bytes_le,
)

__all__ = [
    "encode_daytimer_table",
    "encode_header",
    "encode_text_table",
    "encode_value_table",
    "encode_weather_table",
    "uuid_to_bytes_le",
]
