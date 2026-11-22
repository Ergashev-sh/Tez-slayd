"""PowerPoint generation package — Gemini + python-pptx."""

from src.generator.builder import build_presentation
from src.generator.gemini import generate_outline

__all__ = ["build_presentation", "generate_outline"]
