from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass

from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.ports.extractor import ExtractedProductData
from isfitness.domain.ports.vision_pipeline import (
    BarcodeReader,
    DetectedRegion,
    OcrEngine,
    OcrLine,
    RegionDetector,
    VisualEmbedder,
)
from ocr_worker.circuit_breaker import CircuitOpenError
from ocr_worker.phash import compute_phash
from ocr_worker.preprocess import preprocess_for_ocr
from ocr_worker.vlm_fallback import FrontierVlmClient


@dataclass(frozen=True, slots=True)
class PipelineOutput:
    barcode: str | None
    phash: int
    embedding: tuple[float, ...]
    model_version: str
    regions: tuple[DetectedRegion, ...]
    ocr_lines: tuple[OcrLine, ...]
    extracted: ExtractedProductData | None
    provider_used: str
    mean_confidence: float


def _default_ocr_line_parser(lines: list[OcrLine]) -> ExtractedProductData:
    name = lines[0].text.strip() if lines else ""
    mean_conf = sum(line.confidence for line in lines) / len(lines) if lines else 0.0
    return ExtractedProductData(
        name=name,
        brand=None,
        ingredients=(),
        nutrition=NutritionPerServing(),
        ocr_confidence=mean_conf,
        recognition_source="ocr_fast",
    )


class FreeOcrPipeline:
    def __init__(
        self,
        barcode_reader: BarcodeReader,
        region_detector: RegionDetector,
        ocr_engine: OcrEngine,
        embedder: VisualEmbedder,
        vlm_client: FrontierVlmClient | None = None,
        ocr_confidence_threshold: float = 0.75,
        ocr_line_parser: Callable[[list[OcrLine]], ExtractedProductData] | None = None,
        hasher: Callable[[bytes], int] = compute_phash,
        preprocessor: Callable[
            [bytes, tuple[int, int, int, int] | None], bytes
        ] = preprocess_for_ocr,
    ) -> None:
        self._barcode_reader = barcode_reader
        self._region_detector = region_detector
        self._ocr_engine = ocr_engine
        self._embedder = embedder
        self._vlm_client = vlm_client
        self._ocr_confidence_threshold = ocr_confidence_threshold
        self._ocr_line_parser = ocr_line_parser or _default_ocr_line_parser
        self._hasher = hasher
        self._preprocessor = preprocessor

    async def process(
        self,
        image: bytes,
        content_type: str = "image/jpeg",
    ) -> PipelineOutput:
        barcode = await asyncio.to_thread(self._barcode_reader.read, image)
        phash = await asyncio.to_thread(self._hasher, image)
        embedding = await asyncio.to_thread(self._embedder.embed, image)
        model_version = self._embedder.model_version
        regions = await asyncio.to_thread(self._region_detector.detect, image)
        ocr_lines: list[OcrLine] = []
        ocr_regions = [region for region in regions if region.label != "barcode"]
        if not ocr_regions:
            processed = await asyncio.to_thread(self._preprocessor, image, None)
            lines = await asyncio.to_thread(self._ocr_engine.extract_lines, processed)
            ocr_lines.extend(lines)
        else:
            for region in ocr_regions:
                bbox = None if region.bbox == (0, 0, 0, 0) else region.bbox
                processed = await asyncio.to_thread(self._preprocessor, image, bbox)
                lines = await asyncio.to_thread(self._ocr_engine.extract_lines, processed)
                ocr_lines.extend(lines)
        mean_confidence = (
            sum(line.confidence for line in ocr_lines) / len(ocr_lines)
            if ocr_lines
            else 0.0
        )
        extracted: ExtractedProductData | None = None
        provider_used = "none"
        if ocr_lines and mean_confidence >= self._ocr_confidence_threshold:
            extracted = self._ocr_line_parser(ocr_lines)
            provider_used = "ocr_fast"
        elif self._vlm_client is not None:
            try:
                extracted = await self._vlm_client.extract(image, content_type)
                provider_used = "ocr_vlm"
            except CircuitOpenError:
                if ocr_lines:
                    extracted = self._ocr_line_parser(ocr_lines)
                    provider_used = "ocr_fast"
        elif ocr_lines:
            extracted = self._ocr_line_parser(ocr_lines)
            provider_used = "ocr_fast"
        return PipelineOutput(
            barcode=barcode,
            phash=phash,
            embedding=embedding,
            model_version=model_version,
            regions=tuple(regions),
            ocr_lines=tuple(ocr_lines),
            extracted=extracted,
            provider_used=provider_used,
            mean_confidence=mean_confidence,
        )
