"""PasswordHasher con passlib[bcrypt] (puerto hasher).

bcrypt es CPU-intensivo (~100 ms): hash/verify corren en un thread vía
asyncio.to_thread para no bloquear el event loop.
"""
from __future__ import annotations

import asyncio

from passlib.context import CryptContext


class PasslibPasswordHasher:
    def __init__(self) -> None:
        self._context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    async def hash(self, password: str) -> str:
        return await asyncio.to_thread(self._context.hash, password)

    async def verify(self, password: str, hashed: str) -> bool:
        return await asyncio.to_thread(self._context.verify, password, hashed)
