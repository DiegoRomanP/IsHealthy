"""Generación de IDs del servidor, estilo cuid2 (25 caracteres, base36)."""

import secrets

_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyz"


def new_id(length: int = 25) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))
