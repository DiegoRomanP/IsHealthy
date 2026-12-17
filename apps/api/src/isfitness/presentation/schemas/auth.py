"""Schemas de auth (docs/api.md §4)."""
from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from isfitness.presentation.schemas.common import UserSchema

_USERNAME_PATTERN = re.compile(r"^[a-z0-9_]{3,20}$")


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)
    username: str = Field(pattern=_USERNAME_PATTERN)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)


class AuthResponse(BaseModel):
    user: UserSchema
    token: str


class MeResponse(BaseModel):
    user: UserSchema
