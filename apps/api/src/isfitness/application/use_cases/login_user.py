"""LoginUser: credenciales correctas → {user, token} (200)."""
from __future__ import annotations

from isfitness.application.dtos import AuthResult, UserDTO
from isfitness.application.errors import UnauthorizedError
from isfitness.application.validation import (
    ensure_password_within_bcrypt_limit,
    normalize_email,
)
from isfitness.domain.ports.hasher import PasswordHasher
from isfitness.domain.ports.repositories import UserRepository
from isfitness.domain.ports.token import TokenService


class LoginUser:
    def __init__(
        self, users: UserRepository, hasher: PasswordHasher, tokens: TokenService
    ) -> None:
        self._users = users
        self._hasher = hasher
        self._tokens = tokens

    async def execute(self, email: str, password: str) -> AuthResult:
        email = normalize_email(email)
        ensure_password_within_bcrypt_limit(password)
        user = await self._users.get_by_email(email)
        if user is None or not await self._hasher.verify(
            password, user.password_hash
        ):
            raise UnauthorizedError("Credenciales incorrectas")
        return AuthResult(
            user=UserDTO(
                id=user.id,
                email=user.email,
                username=user.username,
                created_at=user.created_at,
            ),
            token=self._tokens.create_access_token(user.id),
        )
