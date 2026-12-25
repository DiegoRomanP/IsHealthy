"""Entidad pura User — sin dependencias de framework."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class User:
    id: str
    email: str
    username: str
    password_hash: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class UserRef:
    """Referencia ligera para mutaciones que solo necesitan id y username."""

    id: str
    username: str
