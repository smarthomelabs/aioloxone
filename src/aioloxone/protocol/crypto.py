# Interface stub written by scripts/r3/build-lane-repo.sh (WP-H.2). The
# implementation is absent by design: this repository never held a derived
# body (WP-R R.3, red-team A-1/A-2). Signatures are the committed snapshot
# bytes; module-level constants bind a placeholder sentinel of their type
# (values the snapshot carries are kept verbatim) so package imports
# resolve; every function body raises so a stale cross-lane import fails
# loudly instead of answering None. Imports the snapshot needs only for
# annotations may sit under TYPE_CHECKING to keep the stub import graph
# acyclic (round 2: the snapshot import set is a superset of what the
# real modules execute at runtime, and that superset cycles). ruff: noqa

from __future__ import annotations

import random
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

__all__ = ['HashAlg', 'user_password_hash', 'hmac_hex', 'load_miniserver_public_key', 'rsa_encrypt_session_key', 'strip_reply_padding', 'SessionKey', 'Salt', 'encrypt_command', 'decrypt_control', 'strip_salt_prefix']

class HashAlg(StrEnum):
    SHA1 = 'SHA1'
    SHA256 = 'SHA256'
    @classmethod
    def parse(cls, value: str | None) -> HashAlg: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def user_password_hash(alg: HashAlg, password: str, salt: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def hmac_hex(alg: HashAlg, key_hex: str, message: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def load_miniserver_public_key(pem: str) -> RSAPublicKey: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def rsa_encrypt_session_key(public_key: RSAPublicKey, session: SessionKey) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def strip_reply_padding(data: bytes) -> bytes: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class SessionKey:
    key: bytes
    iv: bytes
    def __post_init__(self) -> None: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    @classmethod
    def generate(cls, *, rng: random.Random | None = None) -> SessionKey: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def aes_encrypt(self, text: str) -> bytes: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def aes_decrypt(self, data: bytes) -> bytes: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

@dataclass(frozen=True, slots=True, kw_only=True)
class Salt:
    hex: str
    created: datetime
    uses: int = ...
    @classmethod
    def generate(cls, now: datetime, *, rng: random.Random | None = None) -> Salt: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def needs_rotation(self, now: datetime) -> bool: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
    def record_use(self) -> Salt: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')

def encrypt_command(cmd: str, salt: Salt, session: SessionKey, *, rotate_to: Salt | None = None, fenc: bool = False) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def decrypt_control(session: SessionKey, control: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
def strip_salt_prefix(control: str) -> str: raise NotImplementedError('lane stub: implementation absent by design (WP-H.2)')
