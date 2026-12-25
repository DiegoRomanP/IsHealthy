"""Schemas de auth (.docs/backend/api.md §4)."""
from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from isfitness.application.validation import MAX_PASSWORD_BYTES

from isfitness.presentation.schemas.common import UserSchema

_USERNAME_PATTERN = re.compile(r"^[a-z0-9_]{3,20}$")


def _validate_password_bytes(value: str) -> str:
    if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError("La contraseña no puede superar los 72 bytes UTF-8")
    return value


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)
    username: str = Field(pattern=_USERNAME_PATTERN)

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("password")
    @classmethod
    def _password_limit(cls, value: str) -> str:
        return _validate_password_bytes(value)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("password")
    @classmethod
    def _password_limit(cls, value: str) -> str:
        return _validate_password_bytes(value)


class AuthResponse(BaseModel):
    user: UserSchema
    token: str


class MeResponse(BaseModel):
    user: UserSchema
