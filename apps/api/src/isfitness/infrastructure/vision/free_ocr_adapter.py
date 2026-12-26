from __future__ import annotations

from dataclasses import replace
from typing import Any

from isfitness.application.errors import ExtractionFailedError
from isfitness.domain.ports.extractor import ExtractedProductData
from isfitness.domain.scoring.label_parser import parse_ocr_label


class FreeOcrProductExtractor:
    def __init__(
        self,
        *,
        pipeline: Any | None = None,
        vlm_endpoint: str = "",
        vlm_model: str = "paddleocr-vl",
        vlm_api_key: str = "",
        detector_model_path: str = "",
        embedder_model_path: str = "",
        ocr_confidence_threshold: float = 0.75,
    ) -> None:
        self._pipeline = pipeline
        self._vlm_endpoint = vlm_endpoint.strip()
        self._vlm_model = vlm_model
        self._vlm_api_key = vlm_api_key
        self._detector_model_path = detector_model_path
        self._embedder_model_path = embedder_model_path
        self._ocr_confidence_threshold = ocr_confidence_threshold

    def _ensure_pipeline(self) -> Any:
        if self._pipeline is not None:
            return self._pipeline
        try:
            from ocr_worker.barcode import ZxingBarcodeReader
            from ocr_worker.circuit_breaker import CircuitBreaker
            from ocr_worker.detector_onnx import OnnxRegionDetector
            from ocr_worker.pipeline import FreeOcrPipeline
            from ocr_worker.rapidocr_engine import RapidOcrEngine
            from ocr_worker.siglip2_embedder import SigLip2OnnxEmbedder
            from ocr_worker.vlm_fallback import FrontierVlmClient
        except ModuleNotFoundError as exc:
            raise ExtractionFailedError(
                "El motor OCR local no está instalado en la API. Ejecuta `uv sync --extra ocr` en apps/api o configura GEMINI_API_KEY / OCR_MODE=fake."
            ) from exc

        vlm_client = (
            FrontierVlmClient(
                endpoint=self._vlm_endpoint,
                model=self._vlm_model,
                api_key=self._vlm_api_key,
                breaker=CircuitBreaker(),
            )
            if self._vlm_endpoint
            else None
        )
        ocr_engine = RapidOcrEngine()
        if vlm_client is None and ocr_engine._ensure_engine() is None:
            raise ExtractionFailedError(
                "RapidOCR (ONNX) no está disponible en el entorno de la API. Ejecuta `uv sync --extra ocr` en apps/api o configura GEMINI_API_KEY / OCR_MODE=fake."
            )
        self._pipeline = FreeOcrPipeline(
            barcode_reader=ZxingBarcodeReader(),
            region_detector=OnnxRegionDetector(self._detector_model_path),
            ocr_engine=ocr_engine,
            embedder=SigLip2OnnxEmbedder(self._embedder_model_path),
            vlm_client=vlm_client,
            ocr_confidence_threshold=self._ocr_confidence_threshold,
            ocr_line_parser=parse_ocr_label,
        )
        return self._pipeline

    async def extract(self, image: bytes, content_type: str) -> ExtractedProductData:
        pipeline = self._ensure_pipeline()
        output = await pipeline.process(image, content_type=content_type)
        extracted = output.extracted
        if extracted is None or not extracted.name.strip():
            raise ExtractionFailedError(
                "No se pudo extraer información legible de la etiqueta"
            )
        if output.barcode and not extracted.barcode:
            extracted = replace(extracted, barcode=output.barcode)
        return extracted
