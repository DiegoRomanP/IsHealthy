"""RegisterUser: crea la cuenta y devuelve {user, token} (201).

Reglas: email único, username único; la contraseña llega ya validada por
el esquema de presentation (8..128). El hash nunca se expone en el DTO.
"""
from __future__ import annotations

from isfitness.application.dtos import AuthResult, UserDTO
from isfitness.application.errors import AlreadyExistsError
from isfitness.application.validation import (
    ensure_password_within_bcrypt_limit,
    normalize_email,
)
from isfitness.domain.entities.user import User
from isfitness.domain.ids import new_id
from isfitness.domain.ports.hasher import PasswordHasher
from isfitness.domain.ports.repositories import UserRepository
from isfitness.domain.ports.token import TokenService
from isfitness.domain.ports.clock import Clock


class RegisterUser:
    def __init__(
        self,
        users: UserRepository,
        hasher: PasswordHasher,
        tokens: TokenService,
        clock: Clock,
    ) -> None:
        self._users = users
        self._hasher = hasher
        self._tokens = tokens
        self._clock = clock

    async def execute(self, email: str, password: str, username: str) -> AuthResult:
        email = normalize_email(email)
        ensure_password_within_bcrypt_limit(password)
        if await self._users.get_by_email(email) is not None:
            raise AlreadyExistsError("El email ya está registrado")
        if await self._users.get_by_username(username) is not None:
            raise AlreadyExistsError("El username ya está tomado")
        user = User(
            id=new_id(),
            email=email,
            username=username,
            password_hash=await self._hasher.hash(password),
            created_at=self._clock.now(),
        )
        user = await self._users.add(user)
        return AuthResult(
            user=UserDTO(
                id=user.id,
                email=user.email,
                username=user.username,
                created_at=user.created_at,
            ),
            token=self._tokens.create_access_token(user.id),
        )
