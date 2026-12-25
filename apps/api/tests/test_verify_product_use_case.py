from __future__ import annotations

from datetime import datetime, timezone

import pytest

from isfitness.application.errors import BusinessValidationError, NotFoundError
from isfitness.application.use_cases.verify_product import VerifyProduct
from isfitness.domain.entities.product import Product
from tests.fakes import FakeClock, FakeProductRepository, FakeProductVerificationRepository


def _product(product_id: str = "p1") -> Product:
    return Product(
        id=product_id,
        name="Barrita",
        brand="Brand",
        fingerprint="fp-p1",
        created_at=datetime(2026, 12, 25, 3, 0, 0, tzinfo=timezone.utc),
        score=50,
        classification="moderado",
    )


async def test_verify_product_unknown_product_raises_404():
    use_case = VerifyProduct(
        FakeProductRepository(), FakeProductVerificationRepository(), FakeClock()
    )
    with pytest.raises(NotFoundError):
        await use_case.execute("u1", "missing", verdict="confirm")


async def test_verify_product_invalid_verdict_rejected():
    use_case = VerifyProduct(
        FakeProductRepository([_product()]),
        FakeProductVerificationRepository(),
        FakeClock(),
    )
    with pytest.raises(BusinessValidationError):
        await use_case.execute("u1", "p1", verdict="invalid_verdict")


async def test_verify_product_single_confirm_stays_unverified():
    products = FakeProductRepository([_product()])
    use_case = VerifyProduct(products, FakeProductVerificationRepository(), FakeClock())

    summary = await use_case.execute("u1", "p1", verdict="confirm")

    assert summary.status == "unverified"
    assert summary.confirms_count == 1
    assert summary.disputes_count == 0
    assert summary.user_verdict == "confirm"
    assert (await products.get("p1")).verification_status == "unverified"


async def test_verify_product_three_confirms_becomes_community_verified():
    products = FakeProductRepository([_product()])
    use_case = VerifyProduct(products, FakeProductVerificationRepository(), FakeClock())

    await use_case.execute("u1", "p1", verdict="confirm")
    await use_case.execute("u2", "p1", verdict="confirm")
    summary = await use_case.execute("u3", "p1", verdict="confirm")

    assert summary.status == "community_verified"
    assert summary.confirms_count == 3
    assert summary.disputes_count == 0
    assert (await products.get("p1")).verification_status == "community_verified"


async def test_verify_product_two_disputes_becomes_disputed_even_with_three_confirms():
    products = FakeProductRepository([_product()])
    use_case = VerifyProduct(products, FakeProductVerificationRepository(), FakeClock())

    for uid in ("u1", "u2", "u3"):
        await use_case.execute(uid, "p1", verdict="confirm")
    await use_case.execute("u4", "p1", verdict="dispute_ocr", notes="wrong sugar")
    summary = await use_case.execute("u5", "p1", verdict="dispute_formula_changed")

    assert summary.status == "disputed"
    assert summary.confirms_count == 3
    assert summary.disputes_count == 2
    assert summary.user_verdict == "dispute_formula_changed"
    assert (await products.get("p1")).verification_status == "disputed"
