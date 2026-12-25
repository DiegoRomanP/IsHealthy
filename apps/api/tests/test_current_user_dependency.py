"""Dependencia get_current_user: lookup ligero (id + username), sin SELECT *."""
from __future__ import annotations

import pytest

from isfitness.application.errors import UnauthorizedError
from isfitness.domain.entities.user import UserRef
from isfitness.presentation.dependencies import get_current_user
from tests.conftest import make_user
from tests.fakes import FakeUserRepository


async def test_get_current_user_devuelve_referencia_ligera():
    users = FakeUserRepository()
    user = await users.add(make_user())
    result = await get_current_user(user.id, users)
    assert result == UserRef(id=user.id, username=user.username)


async def test_get_current_user_inexistente_401():
    users = FakeUserRepository()
    with pytest.raises(UnauthorizedError):
        await get_current_user("no-existe", users)
