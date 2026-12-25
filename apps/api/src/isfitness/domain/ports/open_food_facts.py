from __future__ import annotations

from typing import Protocol

from isfitness.domain.ports.extractor import ExtractedProductData


class OpenFoodFactsClient(Protocol):
    async def fetch_by_barcode(self, barcode: str) -> ExtractedProductData | None: ...
