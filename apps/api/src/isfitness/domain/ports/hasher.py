"""Puerto PasswordHasher — hash/verificación de contraseñas.

Async: bcrypt es CPU-intensivo (~100 ms por hash); el adaptador real lo
despacha a un thread para no bloquear el event loop (.docs/architecture/overview.md §6).
"""
from __future__ import annotations

from typing import Protocol


class PasswordHasher(Protocol):
    async def hash(self, password: str) -> str: ...

    async def verify(self, password: str, hashed: str) -> bool: ...
