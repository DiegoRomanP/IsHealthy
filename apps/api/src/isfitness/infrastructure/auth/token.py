"""TokenService con python-jose: JWT HS256, `sub` = user id, exp 7 días."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt

_ALGORITHM = "HS256"


class JoseTokenService:
    def __init__(self, secret: str, expire_days: int = 7) -> None:
        self._secret = secret
        self._expire_days = expire_days

    def create_access_token(self, user_id: str) -> str:
        now = datetime.now(timezone.utc)
        payload = {
            "sub": user_id,
            "iat": now,
            "exp": now + timedelta(days=self._expire_days),
        }
        return jwt.encode(payload, self._secret, algorithm=_ALGORITHM)

    def decode_user_id(self, token: str) -> str | None:
        try:
            claims = jwt.decode(token, self._secret, algorithms=[_ALGORITHM])
        except JWTError:
            return None
        user_id = claims.get("sub")
        return str(user_id) if user_id else None
