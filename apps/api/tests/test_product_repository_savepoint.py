from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from isfitness.application.errors import AlreadyExistsError
from isfitness.domain.entities.product import Product
from isfitness.domain.ids import new_id
from isfitness.infrastructure.persistence.repositories import SqlAlchemyProductRepository


class _FakeNestedTransaction:
    def __init__(self, session: _FakeSession) -> None:
        self._session = session

    async def __aenter__(self) -> _FakeNestedTransaction:
        self._session.events.append("begin_nested_enter")
        return self

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        self._session.events.append(
            "begin_nested_rollback" if exc_type is not None else "begin_nested_commit"
        )
        return False


class _FakeSession:
    def __init__(self, *, fail_flush: bool) -> None:
        self.fail_flush = fail_flush
        self.events: list[str] = []
        self.added: list[object] = []

    def begin_nested(self) -> _FakeNestedTransaction:
        return _FakeNestedTransaction(self)

    def add(self, obj: object) -> None:
        self.events.append("add")
        self.added.append(obj)

    async def flush(self) -> None:
        self.events.append("flush")
        if self.fail_flush:
            raise IntegrityError("INSERT INTO products ...", {}, Exception("duplicate key"))


def _make_product() -> Product:
    return Product(
        id=new_id(),
        name="Yogur Natural",
        brand="Marca",
        fingerprint="fp-123",
        created_at=datetime(2026, 12, 17, 2, 0, 0, tzinfo=timezone.utc),
        score=80,
        classification="bueno",
        nutrition=None,
        ingredients=(),
        warnings=(),
        analysis_count=1,
    )


async def test_product_add_uses_savepoint_on_integrity_error():
    session = _FakeSession(fail_flush=True)
    repo = SqlAlchemyProductRepository(session)
    product = _make_product()

    with pytest.raises(AlreadyExistsError):
        await repo.add(product)

    assert session.events == [
        "begin_nested_enter",
        "add",
        "flush",
        "begin_nested_rollback",
    ]


async def test_product_add_commits_savepoint_on_success():
    session = _FakeSession(fail_flush=False)
    repo = SqlAlchemyProductRepository(session)
    product = _make_product()

    saved = await repo.add(product)

    assert saved == product
    assert session.events == [
        "begin_nested_enter",
        "add",
        "flush",
        "begin_nested_commit",
    ]
