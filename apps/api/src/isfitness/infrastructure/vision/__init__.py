"""Adaptadores de visión: Gemini real o Fake determinista sin key."""
from isfitness.infrastructure.vision.fake_extractor import FakeGeminiExtractor
from isfitness.infrastructure.vision.gemini_client import GeminiVisionClient

__all__ = ["FakeGeminiExtractor", "GeminiVisionClient"]
