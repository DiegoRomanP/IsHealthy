"""Auth: registro exitoso, duplicados 409, login ok / mala contraseña."""
from __future__ import annotations

import pytest

from isfitness.application.errors import AlreadyExistsError, UnauthorizedError
from tests.conftest import make_user


async def test_register_ok(register_user, users):
    result = await register_user.execute(
        email="ana@ejemplo.com", password="S3creta!2026", username="ana_fit"
    )
    assert result.user.email == "ana@ejemplo.com"
    assert result.user.username == "ana_fit"
    assert result.token  # token emitido
    saved = await users.get_by_id(result.user.id)
    assert saved is not None
    assert saved.password_hash == "hashed:S3creta!2026"  # nunca plaintext
    assert saved.created_at is not None


async def test_register_duplicate_email_conflict(register_user, users):
    await users.add(make_user(email="ana@ejemplo.com"))
    with pytest.raises(AlreadyExistsError):
        await register_user.execute(
            email="ana@ejemplo.com", password="Otra!2026", username="otra_user"
        )


async def test_register_duplicate_username_conflict(register_user, users):
    await users.add(make_user(username="ana_fit"))
    with pytest.raises(AlreadyExistsError):
        await register_user.execute(
            email="nueva@ejemplo.com", password="Otra!2026", username="ana_fit"
        )


async def test_login_ok(login_user, users):
    await users.add(make_user())
    result = await login_user.execute(email="ana@ejemplo.com", password="S3creta!2026")
    assert result.user.email == "ana@ejemplo.com"
    assert result.token


async def test_login_bad_password(login_user, users):
    await users.add(make_user())
    with pytest.raises(UnauthorizedError):
        await login_user.execute(email="ana@ejemplo.com", password="incorrecta!")


async def test_login_unknown_email(login_user):
    with pytest.raises(UnauthorizedError):
        await login_user.execute(email="nadie@ejemplo.com", password="S3creta!2026")
