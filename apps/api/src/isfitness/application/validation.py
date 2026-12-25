"""Validaciones de aplicación compartidas entre casos de uso y schemas."""
from __future__ import annotations

from isfitness.application.errors import BusinessValidationError

# bcrypt solo procesa los primeros 72 bytes de la contraseña; aceptar más
# provocaría truncamientos silenciosos.
MAX_PASSWORD_BYTES = 72


def ensure_password_within_bcrypt_limit(password: str) -> None:
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise BusinessValidationError(
            "La contraseña no puede superar los 72 bytes UTF-8"
        )


def normalize_email(email: str) -> str:
    return email.strip().lower()
