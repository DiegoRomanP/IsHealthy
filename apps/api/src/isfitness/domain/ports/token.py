"""Puerto TokenService — emisión/validación de tokens de acceso (JWT HS256,
`sub` = user id, exp 7 días según .docs/backend/api.md §1)."""
from __future__ import annotations

from typing import Protocol


class TokenService(Protocol):
    def create_access_token(self, user_id: str) -> str: ...

    def decode_user_id(self, token: str) -> str | None:
        """None si el token es inválido o expirado."""
        ...
