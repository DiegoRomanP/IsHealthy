"""GetMe: user_id del token → User; 401 si ya no existe."""
from __future__ import annotations

from isfitness.application.errors import UnauthorizedError
from isfitness.domain.entities.user import User
from isfitness.domain.ports.repositories import UserRepository


class GetMe:
    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def execute(self, user_id: str) -> User:
        user = await self._users.get_by_id(user_id)
        if user is None:
            raise UnauthorizedError("Token inválido o expirado")
        return user
